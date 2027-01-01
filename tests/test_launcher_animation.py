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

    def test_animation_reuses_item_and_pauses_for_game_and_background(self):
        banner = self.make_banner(True)
        self.until(lambda: banner.elapsed > .08)
        self.assertEqual(len(banner.find_all()), 1)
        banner.game_active = True
        self.until(lambda: banner.last_tick is None)
        paused = banner.elapsed
        banner.foreground = lambda: False
        banner.game_active = False
        timer = banner.pending
        self.until(lambda: timer != banner.pending)
        self.assertEqual(paused, banner.elapsed)
        banner.foreground = lambda: True
        self.until(lambda: banner.elapsed > paused)
        with patch.object(banner, "winfo_width", return_value=720), \
                patch.object(banner, "winfo_height", return_value=240):
            banner.schedule(None)
            self.until(lambda: banner.photo.width() == 720)
            resized = banner.photo
            self.until(lambda: banner.photo is not resized)
            self.assertEqual((banner.photo.width(), banner.photo.height()), (720, 240))
        banner.destroy()
        self.assertIsNone(banner.worker)
        self.assertIsNone(banner.pending)

    def test_reduced_motion_and_failed_renderer_keep_static_banner(self):
        banner = self.make_banner(False)
        self.assertIsNone(banner.pending)
        self.assertIsNone(banner.worker)
        self.assertEqual(len(banner.find_all()), 1)
        with patch.object(style, "paint_frame", side_effect=ValueError("mismatched art")):
            banner = self.make_banner(True)
            self.until(lambda: not banner.motion)
            self.assertIsNone(banner.worker)
            self.assertEqual(len(banner.find_all()), 1)

