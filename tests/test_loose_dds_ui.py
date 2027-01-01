"""Graphics-only controls and real installer using invented DDS/game/DLL files."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import texturequest_app as app
import texturequest_graphics_proxy as proxy
from test_loose_dds import Fixture
from test_direct import fixture as legacy_manifest


class GraphicsOnlyUI(Fixture):
    def setUp(self):
        super().setUp()
        processes = patch('texturequest_processes.process_names', return_value=['test.exe'])
        processes.start()
        self.addCleanup(processes.stop)
        self.state = self.root / 'data'
        self.runtime = self.root / 'runtime'
        self.runtime.mkdir()
        files = []
        for name, raw in [('TextureQuest.addon64', b'not executed'), ('ReShade64.dll', b'not executed ReShadeRegisterAddon')]:
            (self.runtime / name).write_bytes(raw)
            files.append(dict(name=name, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        (self.runtime / 'RUNTIME.json').write_text(json.dumps(dict(schema=proxy.RUNTIME_SCHEMA,
            addon='TextureQuest.addon64', reshade='ReShade64.dll', reshade_build='addon', map_schema='TQMAP002', files=files)))
        self.manager = proxy.GraphicsManager(self.state, runtime_dir=self.runtime)
        self.tk = tk.Tk()
        self.tk.withdraw()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(app, 'load_manifest', return_value=legacy_manifest()[1]))
        self.stack.enter_context(patch.object(app, 'GraphicsManager', return_value=self.manager))
        loader = MagicMock()
        loader.status.return_value = dict(installed=False, running=False, active_sessions=0, available=False, message='')
        loader.cache_in_use.return_value = False
        self.stack.enter_context(patch.object(app, 'LoaderManager', return_value=loader))
        self.stack.enter_context(patch.object(proxy, 'ensure_closed'))
        self.stack.enter_context(patch.object(self.manager, '_games_open', return_value=0))
        self.stack.enter_context(patch('texturequest_upgrade.ensure_closed'))
        self.ui = app.TextureQuestApp(self.tk, self.state, self.game, startup_check=False)
        self.addCleanup(self.close_window)

    def close_window(self):
        self.ui.banner.cancel(None)
        for callback in self.tk.tk.call('after', 'info'):
            self.tk.after_cancel(callback)
        self.tk.destroy()

    def prepared(self):
        import texturequest_shared_textures as shared
        # This suite retains its historical full-DDS fixture to exercise the
        # unchanged local cache/native installer contract, not network routing.
        from texturequest_dds_source import DDSStore
        return DDSStore(self.state).prepare(self.source, self.game, shared.propose(self.index), opener=self.opener)

    def test_first_install_downloads_builds_and_installs_without_second_click(self):
        from test_channels import fixture
        game,source,index,examples,choices,opener,requests=fixture(self.root/'channel-input')
        self.ui.game.set(str(game))
        original=(game/'paks/test.vpk').read_bytes()
        real_prepare=self.ui.dds_store.prepare
        def prepare(*args,**kwargs):
            return real_prepare(*args,**kwargs,opener=opener)
        with patch.object(app,'fetch_dds_source',return_value=source), \
             patch.object(self.ui.dds_store,'prepare',side_effect=prepare), \
             patch.object(self.ui,'begin',side_effect=lambda kind,message,action:action()):
            self.assertTrue(self.ui.manage_graphics())
        self.assertTrue(self.manager.status(game)['installed'])
        self.assertEqual((game/'paks/test.vpk').read_bytes(),original)
        self.assertTrue(requests)
        self.assertFalse(any('/dds-' in url or '.vpk' in url for url in requests))
        self.manager.uninstall(game)

    def test_only_graphics_option_and_no_pak_install_handler(self):
        self.assertEqual([r[1] for r in app.INSTALL_MODE_INFO], ['graphics'])
        self.assertEqual(self.ui.install_mode.get(), 'graphics')
        self.assertFalse(hasattr(self.ui, 'mode_controls'))
        self.assertEqual(self.ui.primary_action.key, 'install')
        self.assertEqual(self.ui.install_button.cget('text'), 'Install TextureQuest')
        with patch.object(self.ui, 'manage_graphics', return_value='graphics') as run:
            self.assertEqual(self.ui.install(), 'graphics')
            self.assertEqual(self.ui.install_selected(), 'graphics')
        self.assertEqual(run.call_count, 2)

    def test_legacy_proxy_requires_explicit_removal_before_setup(self):
        from test_channels import fixture
        game, source, index, examples, choices, opener, requests = fixture(self.root/'upgrade-input')
        self.ui.game.set(str(game))
        core = proxy.core
        files = []
        for name, raw in [('d3d11.dll', b'old owned proxy'), ('TextureQuest.ini', b'old config')]:
            (game / name).write_bytes(raw)
            files.append(dict(path=str(game/name), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        doc = dict(schema='texturequest-graphics-proxy-installation-v1', game=str(game), phase='installed', files=files)
        doc['record_sha256'] = core._digest(doc)
        core._save(self.manager._proxy_170_path(game), doc)
        self.ui.refresh_controls()
        self.assertEqual(self.ui.primary_action.key, 'upgrade')
        self.assertEqual(self.ui.install_button.cget('text'), 'Update TextureQuest')
        real_prepare = self.ui.dds_store.prepare
        with patch.object(app, 'fetch_dds_source', return_value=source), \
             patch.object(self.ui.dds_store, 'prepare', side_effect=lambda *a, **kw: real_prepare(*a, **kw, opener=opener)), \
             patch.object(self.ui, 'begin', side_effect=lambda kind, message, action: action()):
            # The 1.7 proxy owns the download cache, even with no clients.
            # A generic update must never remove it implicitly.
            self.assertTrue(self.manager.legacy_in_use())
            with self.assertRaisesRegex(ValueError, 'hook was kept'):
                self.ui.run_primary()
            self.assertEqual((game/'d3d11.dll').read_bytes(), b'old owned proxy')
            self.assertEqual(requests, [])
            remove = self.ui.menu_actions['remove']
            self.assertEqual(self.ui.menu.entrycget(remove, 'state'), 'normal')
            with patch.object(app.messagebox, 'askyesno', return_value=False):
                self.ui.menu.invoke(remove)
            self.assertTrue(self.manager.legacy_in_use())
            with patch.object(app.messagebox, 'askyesno', return_value=True) as confirm:
                self.ui.menu.invoke(remove)
                confirm.assert_called_once()
            self.assertFalse(self.manager.legacy_in_use())
            self.ui.refresh_controls()
            self.assertEqual(self.ui.primary_action.key, 'install')
            self.assertTrue(self.ui.run_primary())
        self.assertFalse((game/'d3d11.dll').exists())
        self.assertTrue(self.manager.status(game)['installed'])
        self.assertFalse(self.ui.upgrade.needed(game))

    def test_real_install_uses_dds_root_and_preserves_game_archive(self):
        prepared = self.prepared()
        old = (self.game/'paks/test.vpk').read_bytes()
        self.manager.install(self.game, prepared)
        ini = (self.game/'TextureQuest.ini').read_text(encoding='utf-8')
        self.assertIn(str(self.state/'dds/objects'), ini)
        self.assertNotIn(str(self.state/'downloads'), ini)
        self.assertEqual((self.game/'paks/test.vpk').read_bytes(), old)
        self.assertEqual((self.state/'graphics/texturequest-map.bin').read_bytes()[:8], b'TQMAP002')
        record = self.manager._record(self.game)
        self.assertEqual(record['payload'], 'loose-dds')
        self.manager.uninstall(self.game)
        self.assertEqual((self.game/'paks/test.vpk').read_bytes(), old)
        self.assertTrue((Path(prepared['object_root'])/self.ui.dds_store.object_rows(prepared)[0]['entry']).exists())

    def test_preparation_for_different_game_refused(self):
        prepared = self.prepared()
        prepared['game'] = str(self.root/'different-game')
        with self.assertRaisesRegex(ValueError, 'different game folder'):
            self.manager.install(self.game, prepared)
        self.assertFalse((self.game/'TextureQuest.addon64').exists())

    def test_corrupt_dds_refuses_install_before_game_writes(self):
        prepared = self.prepared()
        path = Path(prepared['object_root']) / self.ui.dds_store.object_rows(prepared)[0]['entry']
        raw = path.read_bytes(); path.write_bytes(raw[:-1]+b'X')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.manager.install(self.game, prepared)
        self.assertFalse((self.game/'TextureQuest.addon64').exists())

    def test_failed_activation_keeps_previous_active_map(self):
        prepared = self.prepared()
        self.manager.install(self.game, prepared)
        active = self.state/'graphics/texturequest-map.bin'
        before = active.read_bytes()
        with patch.object(proxy.os, 'replace', side_effect=OSError('simulated commit failure')):
            with self.assertRaisesRegex(OSError, 'commit failure'):
                self.manager.activate_prepared(self.game, prepared)
        self.assertEqual(active.read_bytes(), before)
        self.ui.dds_store.verify(prepared)


if __name__ == '__main__':
    unittest.main()
