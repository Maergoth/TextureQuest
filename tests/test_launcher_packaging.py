"""The frozen launcher must see the same art beside its entry point."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("launcher_build", ROOT / "build_installer.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class LauncherPackaging(unittest.TestCase):
    def setUp(self):
        base = ROOT / "build" / "tmp"
        base.mkdir(parents=True, exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=base, prefix="launcher-art-")
        self.addCleanup(folder.cleanup)
        self.stage = Path(folder.name)

    def test_frozen_asset_preserves_relative_path_and_source_hash(self):
        hashes = {}
        option = builder.stage_banner(self.stage, hashes)
        source, folder = option.rsplit(":", 1)
        path = Path(source)
        self.assertEqual(Path(folder) / path.name, Path("assets/texturequest-banner.png"))
        self.assertEqual(path, self.stage / "assets/texturequest-banner.png")
        original = (ROOT / "src/assets/texturequest-banner.png").read_bytes()
        self.assertTrue(original.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(hashes["src/assets/texturequest-banner.png"], hashlib.sha256(original).hexdigest())

    def test_local_movie_hash_and_staging(self):
        hashes = {}
        option = builder.stage_banner(self.stage, hashes, builder.MOVIE)
        source, folder = option.rsplit(":", 1)
        self.assertEqual(Path(folder) / Path(source).name, builder.MOVIE)
        self.assertEqual(builder.sha(Path(source)), builder.sha(ROOT / "src" / builder.MOVIE))
        self.assertEqual(hashes["src/assets/texturequest-banner.mp4"], builder.sha(Path(source)))

    def test_missing_asset_refuses_build(self):
        with patch.object(builder, "SRC", self.stage / "empty"):
            with self.assertRaises(FileNotFoundError):
                builder.stage_banner(self.stage, {})
