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

        for folder in ("tools", "cmake", "abi", "include", "src", "ui", "parts"):
            shutil.copytree(ROOT / folder, self.sdk / folder, dirs_exist_ok=True)
        for rel in ("toolchain.json", "parts.json"):
            shutil.copy2(ROOT / rel, self.sdk / rel)
        git(self.sdk, "add", "tools", "cmake", "abi", "include", "src", "ui", "parts", "toolchain.json", "parts.json")
        git(self.sdk, "commit", "-qm", "add sdk build tools and cxx part")
        commit = git(self.sdk, "rev-parse", "HEAD")
        self.pin(commit)
        (self.program / "main.cpp").write_text(
            '#include <impossible/base.h>\n#include <vector>\n'
            'extern "C" int im_main(void) { std::vector<int> v{1, 2, 3}; return v.size() == 3 ? 0 : 1; }\n',
            encoding="utf-8",
            newline="\n",
        )
        (self.program / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.28)\n"
            "project(pin_smoke LANGUAGES C CXX)\n"
            'include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")\n'
            "add_executable(pin_smoke main.cpp)\n"
            "target_link_libraries(pin_smoke PRIVATE ImpossibleCxx kernel32)\n"
            "target_link_options(pin_smoke PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)\n",
            encoding="utf-8",
            newline="\n",
        )
        snap = boot.tools_root() / f"sdk-{commit}"
        self.addCleanup(shutil.rmtree, snap, True)
        out = Path(self.temp.name, "app_out")
        def run_kill_tree(cmd, timeout):
            import errno as _errno
            import signal
            kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}
            if os.name == "nt":
                kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                kw["start_new_session"] = True
            proc = subprocess.Popen(cmd, **kw)
            try:
                out_s, err_s = proc.communicate(timeout=timeout)
                return proc.returncode, out_s, err_s
            except BaseException:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError as exc:
                        if exc.errno != _errno.ESRCH:
                            raise
                proc.wait(timeout=10)
                raise

        import hashlib

        def snap_digest(root_dir):
            return {
                p.relative_to(root_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root_dir.rglob("*")) if p.is_file()
            }

        expected_snap = None
        for _ in range(2):
            rc, out_s, err_s = run_kill_tree(
                [sys.executable, str(self.sdk / "tools/app_build.py"), str(self.program), "--no-test", "--out", str(out)],
                timeout=300,
            )
            self.assertEqual(rc, 0, err_s + out_s)
            self.assertTrue(snap.is_dir(), f"expected snapshot {snap}")
            self.assertTrue((out / "pin_smoke.exe").is_file(), "expected pin_smoke.exe built against ImpossibleCxx")
            self.assertFalse((snap / "build").exists(), "app_build must never write into immutable sdk-<commit> snapshot")
            # Verify the entire snapshot tree matches the pinned commit byte-for-byte after every build.
            app_build.sdk_at(commit, self.sdk, boot.tools_root())
            cur_snap = snap_digest(snap)
            if expected_snap is None:
                expected_snap = cur_snap
            else:
                self.assertEqual(cur_snap, expected_snap, "pinned snapshot files changed between consecutive builds")


if __name__ == "__main__":
    unittest.main()
