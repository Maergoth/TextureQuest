"""Test compact storage admission, post-upgrade order and progress feedback."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from texture_swapper import core
import texturequest_activity as activity
from texturequest_app import TextureQuestApp
from texturequest_graphics_proxy import GraphicsManager, APP_VERSION, RECORD_SCHEMA
from texturequest_setup import prepare_graphics
from texturequest_sideload import LoaderError


class CompactSetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = self.root / 'game'
        self.game.mkdir()
        self.state = self.root / 'data'
        self.state.mkdir()

    def test_reader_admission_checks_every_game_and_custom_folder(self):
        manager = GraphicsManager(self.state)
        name = 'TextureQuest.addon64'
        addon = b'compatible'
        pin = dict(bytes=len(addon), sha256=hashlib.sha256(addon).hexdigest())
        runtime = dict(addon=name, compact_cache=1, files=[dict(pin, name=name)])
        manager._runtime = lambda: runtime
        ready = manager.compact_cache_ready
        self.assertTrue(ready())
        for game, relative in ((self.game, True), (self.root/'other', False)):
            game.mkdir(exist_ok=True)
            folder = game/'Addons' if relative else self.root/'shared'
            folder.mkdir()
            (game/'ReShade.ini').write_text('[ADDON]\nAddonPath=' + ('Addons' if relative else str(folder)))
            target = folder/name
            target.write_bytes(addon)
            doc = dict(schema=RECORD_SCHEMA, game=str(game), phase='installed', app_version='1.13.39',
                       files=[dict(pin, path=str(target))])
            manager._save(game, doc)
            self.assertFalse(ready())
            doc['app_version'] = APP_VERSION
            manager._save(game, doc)
            self.assertTrue(ready())
            target.write_bytes(b'wrong')
            with self.assertRaises(LoaderError):
                ready()
            target.unlink()
            self.assertFalse(ready())
            target.write_bytes(addon)

    def test_upgrade_handoff_precedes_local_conversion(self):
        graphics, upgrade, store = MagicMock(), MagicMock(state=self.state), MagicMock()
        graphics.status.return_value = dict(installed=True, installed_app_version='1.13.39')
        graphics.compact_cache_ready.return_value = False
        saved = dict(distribution='generated-channels-only')
        core._save(self.state/'dds-prepared.json', saved)
        calls = []
        def install(*args, **kwargs):
            calls.append('install')
            graphics.compact_cache_ready.return_value = True
        graphics.install.side_effect = install
        upgrade.complete.side_effect = lambda *args, **kwargs: calls.append('complete')
        def compact(value, **options):
            self.assertIs(value, saved)
            calls.append('compact')
            return dict(value,compact_cache=1)
        store.compact_saved.side_effect = compact
        with patch('texturequest_setup.ensure_closed'), patch('texturequest_setup._saved_runtime_refresh', return_value=saved):
            _, result = prepare_graphics(self.game, lambda **kw: dict(material_chunks=[{}]), {}, store, graphics, upgrade,
                minimum='1.3.6', binding={}, in_use=lambda:False, upgrading=True)
        self.assertEqual(calls, ['install','complete','compact'])
        self.assertEqual(result['compact_cache'], 1)
        store.prepare.assert_not_called()

    def test_fresh_install_and_shared_upgrade(self):
        for compatible in (True, False):
            graphics, upgrade, store = MagicMock(), MagicMock(state=self.state), MagicMock()
            upgrade.needed.return_value = False
            graphics.status.return_value = dict(installed=False)
            graphics.compact_cache_ready.return_value = compatible
            saved = dict(distribution='generated-channels-only', compact_cache=int(compatible))
            core._save(self.state/'dds-prepared.json', saved)
            store.prepare.return_value = saved
            with patch('texturequest_setup.ensure_closed'):
                prepare_graphics(self.game, lambda **kw: dict(material_chunks=[{}]), {}, store, graphics, upgrade,
                    minimum='1.3.6', binding={}, in_use=lambda:False, auto_install=True)
            self.assertEqual(store.prepare.call_args.kwargs.get('compact_cache',False), compatible)
            store.compact_saved.assert_not_called()

    def test_display_resumes_pause_after_short_handoff(self):
        app = MagicMock(busy='update')
        app.pause.is_set.return_value = False
        with activity.Session(self.state, lambda d: None) as session:
            session.overall('Applying textures',0,0,0,0)
            TextureQuestApp.show_setup(app, session.doc)
            app.pause_button.configure.assert_called_with(text='Finishing…',state='disabled')
            session.overall('Compressing saved textures',4000,8000,4000,8000)
            TextureQuestApp.show_setup(app, session.doc)
            app.pause_button.configure.assert_called_with(text='Pause setup',state='normal')
            stage, title, percent, note = activity.render(session.doc)
            self.assertEqual((stage,percent),(3,50))
            self.assertIn('4,000 / 8,000', title)
            self.assertIn('pause',note)
