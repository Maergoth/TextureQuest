"""Motion registration, playback, and suspension with an isolated Tk window."""
from pathlib import Path
import sys
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import texturequest_style as style
from texturequest_painting import Painting


class PaintingTests(unittest.TestCase):
    def test_loop_and_layer_registration(self):
        with Image.open(SRC / "assets" / "texturequest-banner.png") as source:
            original = source.convert("RGB")
        scene = Painting(original)
        first = scene.frame(0.)
        self.assertIsNone(ImageChops.difference(first, scene.frame(1.)).getbbox())
        change = ImageChops.difference(first, scene.frame(2.26 / 8))
        for box in ((905,650,1270,712), (30,180,149,337), (2070,180,2160,364),
                    (942,126,1080,204), (1165,100,1320,192), (460,50,519,121),
                    (638,20,820,216), (255,433,405,533), (1977,447,2107,557),
                    (1926,145,1970,175), (246,114,383,171)):
            self.assertIsNotNone(change.crop(box).getbbox(), box)
        # Architecture, gold lettering and the main body of the moon stay pinned.
        for i in range(16):
            change = ImageChops.difference(original, scene.frame(i/16))
            for box in ((1660,110,1770,310), (650,285,1490,405), (965,72,1000,100)):
                self.assertIsNone(change.crop(box).getbbox(), (box, i))


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def until(self, predicate):
        end = time.monotonic() + 6
        while not predicate() and time.monotonic() < end:
            self.root.update()
            time.sleep(.008)
        self.assertTrue(predicate())

    def make_banner(self, motion):
        with patch.object(style, "motion_allowed", return_value=motion):
            banner = style.Masthead(self.root)
        banner.foreground = lambda: True
        banner.render()
        return banner

    def test_video_plays_during_ui_stalls_and_pauses_in_background(self):
        banner = self.make_banner(True)
        self.until(lambda: banner.player is not None and banner.player.presented > 2)
        player = banner.player
        count = player.presented
        time.sleep(.22)  # Deliberately stop pumping Tk messages, as during a slow update.
        self.assertGreater(player.presented, count + 2)
        self.assertEqual(len(banner.find_all()), 1)
        banner.foreground = lambda: False
        self.until(lambda: player.target is None)
        paused = player.presented
        time.sleep(.08)
        self.assertEqual(paused, player.presented)
        banner.foreground = lambda: True
        with patch.object(banner, "winfo_width", return_value=720), \
                patch.object(banner, "winfo_height", return_value=240):
            banner.schedule(None)
            self.until(lambda: player.presented > paused)
            self.assertEqual(player.target[-2:], (720, 240))
            self.assertEqual((banner.photo.width(), banner.photo.height()), (720, 240))
        banner.destroy()
        self.assertFalse(player.thread.is_alive())
        self.assertFalse(player.decoder.is_alive())
        self.assertEqual(len(player.ready), 0)
        self.assertIsNone(banner.pending)

    def test_reduced_motion_and_failed_decoder_keep_static_banner(self):
        banner = self.make_banner(False)
        self.assertIsNone(banner.pending)
        self.assertIsNone(banner.player)
        self.assertEqual(len(banner.find_all()), 1)
        with patch("texturequest_video.Video", side_effect=ValueError("unavailable video")):
            banner = self.make_banner(True)
            self.until(lambda: not banner.motion)
            self.assertIsNone(banner.player)
            self.assertEqual(len(banner.find_all()), 1)


class MovieTests(unittest.TestCase):
    def test_full_clip_decodes_and_rewinds_without_repeating_end_point(self):
        from texturequest_video import Video, FRAME_COUNT, SIZE, FPS
        self.assertEqual((FPS, FRAME_COUNT, SIZE), (60, 480, (2172, 724)))
        with Video() as video:
            first = video.next()
            for _ in range(FRAME_COUNT - 1):
                last = video.next()
            self.assertFalse((first == last).all())
            self.assertTrue((video.next() == first).all())

    def test_progress_never_coalesces_completion_error_or_partial_versions(self):
        import queue
        from texturequest_app import display_events
        events = queue.Queue()
        for i in range(200):
            events.put(("app-update-progress", dict(done=i)))
        tail = [("done", "app-update", {}), ("version-progress", {"pack": 1}),
                ("version-progress", {"app": 1}), ("error", "check", "offline")]
        for event in tail:
            events.put(event)
        self.assertEqual(list(display_events(events)), [("app-update-progress", dict(done=199)), *tail])
