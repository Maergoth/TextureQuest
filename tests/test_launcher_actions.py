"""The launcher has one primary action. Removal must never be a fallback."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import texturequest_app as launcher
import texturequest_components as components
from test_app_self_update_ui import fake_app


class LauncherActions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(self.temp.cleanup)
        self.app = fake_app(Path(self.temp.name))
        self.app.game.get = lambda: self.temp.name
        self.app.load_quality = lambda: None
        self.app.update_check = {}
        self.app.quality_snapshot = dict(choice=None, record_sha256=None)
        self.app.prepared = dict(texture_version="1.3.6", named_textures=40978)
        self.app.selected_components = lambda **kw: components.normalize()
        self.graphics = self.app.graphics_manager.status.return_value
        self.graphics.update(installed=True, components=components.normalize(),
                             effects_available=True, renderer_available=True, dlss_available=True)
        game = patch.object(launcher, "game_executable", return_value=Path(self.temp.name)/"EverQuest2.exe")
        game.start()
        self.addCleanup(game.stop)

    def test_folder_install_play_and_apply(self):
        app = self.app
        self.graphics.update(installed=False)
        with patch.object(launcher, "game_executable", side_effect=ValueError):
            app.refresh_controls()
            self.assertEqual(app.primary_action.key, "folder")
        app.refresh_controls()
        self.assertEqual(app.primary_action.label, "Install TextureQuest")
        with patch.object(app, "manage_graphics") as install:
            app.run_primary()
            install.assert_called_once()
        self.graphics.update(installed=True)
        app.refresh_controls()
        self.assertEqual(app.primary_action.label, "Play EQ2")
        with patch.object(app, "launch_game") as play:
            app.run_primary()
            play.assert_called_once()
        self.graphics.update(components=dict(components.normalize(), effects=True))
        app.refresh_controls()
        self.assertEqual(app.primary_action.label, "Apply changes")
        app.graphics_manager.uninstall.assert_not_called()

    def test_single_update_button_with_app_first_then_upgrade_then_pack(self):
        app = self.app
        app.update_check = dict(installer=dict(status="verified", version="9.0.0", update_available=True),
                                dds_source=dict(texture_version="1.3.10"))
        app.upgrade.needed.return_value = True
        for key, operation in (("app","open_app_update"), ("upgrade","manage_graphics"), ("textures","_download_latest")):
            app.refresh_controls()
            self.assertEqual(app.primary_action.label, "Update TextureQuest")
            self.assertEqual(app.primary_action.key, key)
            with patch.object(app, operation) as call:
                app.run_primary()
                call.assert_called_once()
            if key=="app":
                del app.update_check["installer"]
            else:
                app.upgrade.needed.return_value = False
        app.prepared["texture_version"]="1.3.10"
        app.refresh_controls()
        self.assertEqual(app.primary_action.key,"play")

    def test_delayed_click_and_cancelled_uninstall_are_inert(self):
        app = self.app
        app.refresh_controls()
        self.graphics.update(installed=False)
        with patch.object(app,"manage_graphics") as install:
            self.assertFalse(app.run_primary())
            install.assert_not_called()
        self.graphics.update(installed=True)
        with patch.object(launcher.messagebox,"askyesno",return_value=False), patch.object(app,"begin") as begin:
            self.assertFalse(app.confirm_remove())
            begin.assert_not_called()
        with patch.object(app,"save_components"), patch.object(app,"begin") as begin:
            self.assertFalse(app.manage_graphics())
            begin.assert_not_called()
        app.graphics_manager.uninstall.assert_not_called()

    def test_confirmation_is_bound_to_the_same_install(self):
        app = self.app
        self.graphics.update(installation_revision="one")
        def begin(kind, message, worker):
            self.graphics.update(installation_revision="two")
            worker()
        with patch.object(launcher.messagebox,"askyesno",return_value=True), patch.object(app,"begin",side_effect=begin):
            with self.assertRaisesRegex(RuntimeError,"installation changed"):
                app.confirm_remove()
        app.graphics_manager.uninstall.assert_not_called()

    def test_offline_and_unverified_offers_cannot_trigger_updates(self):
        app = self.app
        app.update_check=dict(installer=dict(status="unavailable",update_available=True))
        app.refresh_controls()
        self.assertEqual(app.primary_action.key,"play")
        app.paused_setup=True
        app.refresh_controls()
        self.assertEqual(app.primary_action.label,"Resume setup")
        app.busy="watch"
        app.refresh_controls()
        self.assertFalse(app.primary_action.key)
        self.assertFalse(app.run_primary())

    def test_newer_install_and_active_sessions(self):
        app = self.app
        self.graphics.update(installed_newer_app=True)
        app.refresh_controls()
        self.assertEqual(app.primary_action.key,"check")
        self.graphics.update(installed_newer_app=False,active_sessions=3)
        app.refresh_controls()
        self.assertEqual(app.primary_action.key,"")
        self.assertFalse(app.run_primary())

