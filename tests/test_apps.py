"""A program in its own folder is built only with the SDK it pins."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import app_build


def git(folder, *arguments):
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True).stdout.strip()


class Pin(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sdk, self.program = Path(self.temp.name, "sdk"), Path(self.temp.name, "program")
        self.sdk.mkdir(), self.program.mkdir()
        git(self.sdk, "init", "-q")
        git(self.sdk, "config", "core.hooksPath", os.devnull)
        (self.sdk / "file").write_text("one")
        git(self.sdk, "add", "file")
        git(self.sdk, "commit", "-qm", "one")
        self.pin(git(self.sdk, "rev-parse", "HEAD"))

    def pin(self, commit):
        (self.program / "sdk.json").write_text(json.dumps({"commit": commit}))

    def sdk_used(self):
        return app_build.sdk_at(app_build.pinned(self.program), self.sdk, Path(self.temp.name, "cache"))

    def test_an_edit_git_was_told_not_to_see_is_not_used(self):
        git(self.sdk, "update-index", "--assume-unchanged", "file")
        (self.sdk / "file").write_text("two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")

    def test_the_pinned_commit_is_used_after_the_sdk_moves_on_or_is_edited(self):
        (self.sdk / "file").write_text("two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")
        git(self.sdk, "commit", "-qam", "two")
        self.assertEqual((self.sdk_used() / "file").read_text(), "one")

    def test_a_copy_that_was_changed_is_refused(self):
        (self.sdk / "file").write_text("two")
        for name in ("file", "extra"):
            copy = self.sdk_used()
            (copy / name).write_text("changed")
            self.assertRaisesRegex(SystemExit, "is not the SDK at that commit", self.sdk_used)
            (copy / name).write_text("one") if name == "file" else None

    def test_an_unknown_commit_a_short_or_a_missing_pin_is_refused(self):
        self.pin("0" * 40)
        self.assertRaisesRegex(SystemExit, "does not have the pinned commit", self.sdk_used)
        self.pin("abc")
        self.assertRaisesRegex(SystemExit, "not a full hash", self.sdk_used)
        (self.program / "sdk.json").unlink()
        self.assertRaisesRegex(SystemExit, "does not name a commit", self.sdk_used)

    def test_two_consecutive_pinned_snapshot_builds_keep_snapshot_immutable(self):
        # Running sdk_at twice consecutively after a --no-checkout bootstrap against the snapshot
        # must leave zero extra files inside the immutable sdk-<commit> directory.
        import shutil
        import tarfile

        # Put a minimal bootstrap + synthetic source pin into the test SDK repo and commit it.
        (self.sdk / "tools").mkdir(exist_ok=True)
        shutil.copy2(ROOT / "tools/bootstrap.py", self.sdk / "tools/bootstrap.py")
        src_root = Path(self.temp.name, "synth_src")
        (src_root / "llvm-test/libcxx").mkdir(parents=True)
        (src_root / "llvm-test/libcxx/CMakeLists.txt").write_text("# test\n", encoding="utf-8")
        arc_dir = Path(self.temp.name, "archives")
        arc_dir.mkdir()
        arc = arc_dir / "llvm-test.tar.xz"
        with tarfile.open(arc, "w:xz") as tf:
            tf.add(src_root / "llvm-test", arcname="llvm-test")
        import hashlib
        arc_sha = hashlib.sha256(arc.read_bytes()).hexdigest()
        sys.path.insert(0, str(ROOT / "tools"))
        import bootstrap as boot
        tree_sha = boot.tree_sha256(src_root / "llvm-test")
        manifest = {
            "windows": [],
            "linux": [],
            "sources": [{
                "name": "llvm-runtimes",
                "version": "23.1.2",
                "probe": "libcxx/CMakeLists.txt",
                "extract": ["libcxx"],
                "tree_sha256": tree_sha,
                "url": "http://127.0.0.1:1/llvm-test.tar.xz",
                "sha256": arc_sha,
            }],
        }
        (self.sdk / "toolchain.json").write_text(json.dumps(manifest), encoding="utf-8")
        git(self.sdk, "add", "tools/bootstrap.py", "toolchain.json")
        git(self.sdk, "commit", "-qm", "add bootstrap")
        self.pin(git(self.sdk, "rev-parse", "HEAD"))

        tools_cache = Path(self.temp.name, "tools_cache")
        env = {**os.environ, "IMPOSSIBLE_TOOLS": str(tools_cache)}
        for _ in range(2):
            snap = self.sdk_used()
            res = subprocess.run(
                [sys.executable, str(snap / "tools/bootstrap.py"), "--no-checkout", "--archives", str(arc_dir)],
                env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            chk = subprocess.run(
                [sys.executable, str(snap / "tools/bootstrap.py"), "--check", "--no-checkout"],
                env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)
            self.assertFalse((snap / "build").exists(), "bootstrap must never write into immutable sdk-<commit> snapshot")
        # Snapshot still verifies cleanly on a subsequent sdk_at() call.
        self.sdk_used()


if __name__ == "__main__":
    unittest.main()
