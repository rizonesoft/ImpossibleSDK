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
        # Running tools/app_build.py twice consecutively against a pinned SDK commit must
        # pass both times and leave zero generated files inside the immutable sdk-<commit> directory.
        import shutil
        sys.path.insert(0, str(ROOT / "tools"))
        import bootstrap as boot

        for part in boot.components() + boot.sources():
            if not boot.home(part).is_dir():
                self.skipTest(f"needs bootstrapped {part['name']} in {boot.tools_root()}")

        (self.sdk / "tools").mkdir(exist_ok=True)
        (self.sdk / "cmake").mkdir(exist_ok=True)
        for rel in ("tools/app_build.py", "tools/build.py", "tools/bootstrap.py", "cmake/toolchain.cmake", "toolchain.json"):
            shutil.copy2(ROOT / rel, self.sdk / rel)
        git(self.sdk, "add", "tools", "cmake", "toolchain.json")
        git(self.sdk, "commit", "-qm", "add sdk build tools")
        commit = git(self.sdk, "rev-parse", "HEAD")
        self.pin(commit)
        (self.program / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.20)\nproject(pin_smoke LANGUAGES NONE)\n",
            encoding="utf-8",
            newline="\n",
        )
        snap = boot.tools_root() / f"sdk-{commit}"
        self.addCleanup(shutil.rmtree, snap, True)
        out = Path(self.temp.name, "app_out")
        for _ in range(2):
            res = subprocess.run(
                [sys.executable, str(self.sdk / "tools/app_build.py"), str(self.program), "--no-test", "--out", str(out)],
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertTrue(snap.is_dir(), f"expected snapshot {snap}")
            self.assertFalse((snap / "build").exists(), "app_build must never write into immutable sdk-<commit> snapshot")


if __name__ == "__main__":
    unittest.main()
