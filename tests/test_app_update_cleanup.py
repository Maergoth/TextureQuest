"""Exercise completed-update cleanup with isolated app bundles and fake processes."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import texturequest_self_update as update
from test_app_self_update_backend import Processes, bundle, make_bundle, make_zip


def snapshot(root):
    """Include empty directories and file identities so partial cleanup is visible."""
    return {path.relative_to(root): (path.stat().st_ino, path.read_bytes() if path.is_file() else None)
            for path in root.rglob("*")}


class CompletedUpdateCleanup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent, prefix="cleanup-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = self.root / "app"
        self.data = self.app / "data"
        make_bundle(self.app, bundle("1.3.5", b"O"))
        self.data.mkdir()
        (self.data / "personal.dds").write_bytes(b"user texture")
        (self.app / "my-notes.txt").write_bytes(b"user notes")
        archive = self.root / "installer.zip"
        self.new = bundle("1.3.6", b"N")
        installer = make_zip(archive, self.new)
        self.processes = Processes(self.app)
        self.request = update.stage_downloaded_update(
            installer, archive, app_dir=self.app, data_dir=self.data,
            current_version="1.3.5", processes=self.processes)
        self.stage = Path(self.request["request_path"]).parent

    def commit(self, helper_running=False):
        proc = self.processes
        proc.as_helper(self.request)
        with patch.object(update, "ACK_SECONDS", 2):
            self.assertEqual(update.apply_update(self.request["request_path"], self.request["nonce"],
                                                 processes=proc), 0)
        self.assertEqual(update._load(self.stage / "result.json")["status"], "committed")
        proc.current = proc.child
        proc.auto_ack = False  # A deliberately removed receipt must stay missing.
        if not helper_running:
            proc.living.pop(proc.helper["pid"])

    def cleanup(self, app=None, version="1.3.6", processes=None):
        app = app or self.app
        return update.cleanup_completed(app, app / "data", version, processes=processes or self.processes)

    def assert_refused(self, **kwargs):
        before = snapshot(self.root)
        self.assertEqual(self.cleanup(**kwargs), 0)
        self.assertEqual(snapshot(self.root), before)

    def test_only_verified_stage_removed_once_after_helper_exits(self):
        self.commit(helper_running=True)
        self.assert_refused()
        self.processes.living.pop(self.processes.helper["pid"])
        # Both a sibling and a user's subfolder could share the reserved prefix.
        for parent in (self.root, self.data):
            other = parent / (".TextureQuest-update-" + "0" * 32)
            other.mkdir()
            (other / "personal.txt").write_bytes(b"unrelated")
        before = snapshot(self.root)
        self.assertEqual(self.stage.parent, self.app)
        expected = {p: identity for p, identity in before.items()
                    if not (self.root / p).is_relative_to(self.stage)}
        self.assertEqual(self.cleanup(), 1)
        self.assertFalse(self.stage.exists())
        self.assertEqual(snapshot(self.root), expected)
        self.assert_refused()

    def test_identical_installation_at_another_path_is_not_the_owner(self):
        self.commit()
        other = self.root / "other"
        make_bundle(other, self.new)
        (other / "data").mkdir()
        self.assert_refused(app=other, processes=Processes(other))

    def test_legacy_sibling_after_ack_waits_for_real_helper_identity_to_exit(self):
        # Older versions launch the target's updater beside the portable root.
        sibling = self.root / self.stage.name
        self.stage.rename(sibling)
        self.stage = sibling
        self.request["request_path"] = str(sibling / "request.json")
        self.commit(helper_running=True)
        from threading import Event
        checked = Event()
        alive = self.processes.alive

        def checking(identity):
            was_alive = alive(identity)
            if identity == self.processes.helper and was_alive:
                checked.set()
            return was_alive

        with patch.object(update, "WindowsProcesses", return_value=self.processes), \
                patch.object(self.processes, "alive", side_effect=checking):
            worker = update.start_cleanup(self.app, self.data, "1.3.6",
                acknowledged=(self.request["request_path"], self.request["nonce"]))
            self.assertTrue(checked.wait(3))
            self.assertTrue(self.stage.is_dir())
            self.processes.living.pop(self.processes.helper["pid"])
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
        self.assertFalse(self.stage.exists())
        self.assertEqual((self.data / "personal.dds").read_bytes(), b"user texture")

    def test_later_startup_retries_a_file_locked_during_removal(self):
        self.commit()
        original = Path.unlink
        locked = self.stage / "payload/TextureQuest/_internal/runtime.dll"

        def busy(path, *args, **kwargs):
            if path == locked:
                raise PermissionError("Fixture scanner has this file open")
            original(path, *args, **kwargs)

        with patch.object(Path, "unlink", busy):
            self.assertEqual(self.cleanup(), 0)
        self.assertTrue(locked.is_file())
        self.assertTrue((self.stage / "cleanup-started.json").is_file())
        self.assertEqual(self.cleanup(), 1)
        self.assertFalse(self.stage.exists())

    def test_refuse_empty_unlisted_directory_and_hardlinked_file(self):
        self.commit()
        unknown = self.stage / "backup/licenses/empty"
        unknown.mkdir()
        self.assert_refused()
        unknown.rmdir()
        link = self.root / "unrelated"
        link.hardlink_to(self.stage / "backup/START-HERE.txt")
        self.assert_refused()
        link.unlink()
        self.assertEqual(self.cleanup(), 1)

    def test_staged_but_not_applied(self):
        self.assert_refused(version="1.3.5")

    def test_failed_restart_preserves_rollback_diagnostics(self):
        proc = self.processes
        proc.as_helper(self.request)
        proc.auto_ack = False
        with patch.object(update, "ACK_SECONDS", 0):
            self.assertEqual(update.apply_update(self.request["request_path"], self.request["nonce"],
                                                 processes=proc), 2)
        self.assertEqual(update._load(self.stage / "result.json")["status"], "failed")
        proc.living.pop(proc.helper["pid"])
        proc.current = proc.spawned[-1][0]
        self.assert_refused(version="1.3.5")

    def test_missing_commit_or_acknowledgement(self):
        self.commit()
        for name in ("result.json", "startup-ack.json"):
            with self.subTest(missing=name):
                receipt = self.stage / name
                saved = receipt.read_bytes()
                receipt.unlink()
                self.assert_refused()
                receipt.write_bytes(saved)

    def test_acknowledgement_from_a_different_child(self):
        self.commit()
        ack = self.stage / "startup-ack.json"
        receipt = update._load(ack)
        receipt.pop("record_sha256")
        receipt["child"]["birth"] += 1
        ack.unlink()
        update._write(ack, receipt)
        self.assert_refused()

    def test_same_size_changes_to_installed_or_retained_bundles(self):
        self.commit()
        for root in (self.app, self.stage / "backup", self.stage / "payload/TextureQuest"):
            with self.subTest(root=root):
                path = root / "_internal/runtime.dll"
                saved = path.read_bytes()
                path.write_bytes(b"X" * len(saved))
                self.assert_refused()
                path.write_bytes(saved)

    def test_unlisted_content_aborts_before_deleting_anything(self):
        self.commit()
        for directory in (".", "install", "failed-new", "payload", "payload/TextureQuest",
                          "backup", "backup/_internal", "payload/TextureQuest/licenses"):
            with self.subTest(directory=directory):
                note = self.stage / directory / "personal.txt"
                note.write_bytes(b"user content")
                self.assert_refused()
                note.unlink()
        self.assertEqual(self.cleanup(), 1)


if __name__ == "__main__":
    unittest.main()
