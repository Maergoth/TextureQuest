"""Isolated setup status, secondary window, failure and HTTPS coverage."""
import queue
import ssl
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from urllib.error import URLError
from unittest.mock import patch

import texturequest_activity as activity
import texturequest_app as app
import texturequest_network as network
from texture_swapper import core


class Progress(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2])
        self.addCleanup(scratch.cleanup)
        self.state = Path(scratch.name)
        self.events = []

    def test_owner_lock_and_shared_read_only_progress(self):
        with core._lock(self.state / 'upgrade.lock'), activity.Session(self.state,self.events.append) as s:
            self.assertEqual(activity.read(self.state)['task'], 'Checking the texture release')
            s.overall('Checking saved textures', 400, 1000, 400, 1000)
            s.overall('Downloading custom channels', 3000000, 9000000, 250, 1000)
            s.emit(True)
            phase, label, percent, note = activity.render(activity.read(self.state))
            self.assertEqual((phase,percent),(1,40))
            self.assertIn('400 / 1,000',label)
            self.assertIn('3.0 of 9.0 MB',note)
            with self.assertRaisesRegex(RuntimeError, 'operation is active'):
                with core._lock(self.state/'upgrade.lock'):
                    self.fail('second writer acquired lock')
            s.overall('Matching game textures', 22, 88, 22, 88)
            self.assertEqual(activity.render(activity.read(self.state))[2],25)
            s.overall('Checking final files', 32, 100, 32, 100)
            self.assertEqual(activity.render(activity.read(self.state))[0],3)
        self.assertIsNone(activity.read(self.state))

    def test_work_failure_stale_process_and_malformed_snapshot(self):
        with self.assertRaisesRegex(ValueError,'fixture'):
            with activity.Session(self.state,self.events.append):
                raise ValueError('fixture')
        self.assertIsNone(activity.read(self.state))
        for fields in [dict(birth=0), dict(done=-1), dict(task='untrusted'), dict(total=None)]:
            core._atomic(self.state/activity.NAME, dict(self.events[0],**fields))
            self.assertIsNone(activity.read(self.state))
        (self.state/activity.NAME).write_bytes(b'bad')
        self.assertIsNone(activity.read(self.state))

    def test_windows_trust_keeps_hostname_and_chain_verification(self):
        with patch.object(network.sys,'platform','win32'), patch.object(network.urllib.request,'install_opener') as install:
            network.configure_https()
        handler, = [h for h in install.call_args.args[0].handlers if isinstance(h,network.urllib.request.HTTPSHandler)]
        self.assertTrue(handler._context.check_hostname)
        self.assertEqual(handler._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertIn('certificate',app.error_message(URLError(ssl.SSLCertVerificationError('expired'))))
        self.assertIn('too long',app.error_message(URLError(TimeoutError())))

    def window(self):
        window = tk.Tk()
        window.withdraw()
        def close():
            for callback in window.tk.call('after', 'info'):
                window.after_cancel(callback)
            window.destroy()
        self.addCleanup(close)
        return app.TextureQuestApp(window,self.state,self.state/'game',startup_check=False)

    def test_other_window_can_watch_but_cannot_pause_or_rewrite(self):
        ui = self.window()
        with activity.Session(self.state,self.events.append) as session:
            session.overall('Checking saved textures',2400,3000,2400,3000)
            self.assertTrue(ui.follow_setup())
            self.assertEqual(ui.busy,'watch')
            self.assertEqual(ui.install_button.cget('state'),'disabled')
            self.assertEqual(ui.primary_action.key, '')
            self.assertEqual(ui.menu.entrycget(ui.menu_actions['repair'],'state'), 'disabled')
            self.assertTrue(ui.progress_panel.winfo_manager())
            self.assertFalse(ui.pause_button.winfo_manager())
            self.assertEqual(float(ui.progress.cget('value')),80)
            self.assertIn('80.0%', ui.overall_label.cget('text'))
            self.assertIn('another window',ui.message.get('1.0','end'))
            self.assertEqual(ui.stage_labels[1].cget('bg'),app.GREEN)
        ui.setup_tick = -10
        with patch.object(ui,'check_updates') as refresh:
            ui.poll()
            refresh.assert_called_once()
        self.assertIsNone(ui.busy)
        self.assertFalse(ui.stage_strip.winfo_manager())

    def test_busy_and_connection_errors_clear_starting_message(self):
        ui = self.window()
        for error, phrase in [(RuntimeError('Another Texture Swapper operation is active'),'Another texture'),
                              (URLError(ssl.SSLCertVerificationError('expired')),'Update stopped')]:
            ui.busy = 'update'
            ui.overall_label.configure(text='Texture setup: preparing…')
            ui.events.put(('error','update',error))
            ui.poll()
            self.assertIn(phrase,ui.overall_label.cget('text'))
            self.assertIsNone(ui.busy)
            self.assertFalse(ui.pause_button.winfo_manager())
        self.assertIn('certificate',ui.message.get('1.0','end'))

    def test_owner_visual_progress_and_terminal_state(self):
        ui = self.window()
        ui.busy = 'update'
        with activity.Session(self.state,lambda doc:ui.events.put(('setup-progress',doc))) as session:
            ui.poll()
            self.assertEqual(str(ui.progress.cget('mode')),'indeterminate')
            session.overall('Compressing saved material maps',90,200,90,200)
            ui.poll()
            self.assertEqual(float(ui.progress.cget('value')),45)
            self.assertIn('elapsed',ui.overall_label.cget('text'))
            session.overall('Matching game textures',42,84,42,84)
            ui.poll()
            self.assertEqual(ui.stage_labels[2].cget('bg'),app.GREEN)
            self.assertEqual(float(ui.progress.cget('value')),50)
        ui.events.put(('error','update',app.Paused('Paused')))
        ui.poll()
        self.assertEqual(ui.overall_label.cget('text'),'Paused')
        self.assertFalse(ui.stage_strip.winfo_manager())
