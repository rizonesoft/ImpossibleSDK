"""Tests for tools/windows_capture.py (D08 T01 section 14)."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SDK = Path(__file__).resolve().parents[1]
TOOLS = SDK / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import private_desktop
import windows_capture


def _pid_alive_posix(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _wait_pid_dead_posix(pid: int, timeout: float = 60.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive_posix(pid):
            return True
        time.sleep(0.05)
    return not _pid_alive_posix(pid)


def _win_pid_alive(win_python: list[str], pid: int) -> bool:
    code = (
        "import ctypes, sys\n"
        "k = ctypes.WinDLL('kernel32', use_last_error=True)\n"
        "h = k.OpenProcess(0x1000, False, int(sys.argv[1]))\n"
        "if not h:\n"
        "    err = ctypes.get_last_error()\n"
        "    sys.exit(41 if err == 87 else 2)\n"
        "ec = ctypes.c_ulong(0)\n"
        "ok = bool(k.GetExitCodeProcess(h, ctypes.byref(ec)))\n"
        "k.CloseHandle(h)\n"
        "if not ok:\n"
        "    sys.exit(2)\n"
        "sys.exit(40 if ec.value == 259 else 41)\n"
    )
    # Its own codes, so that a failed start of the interpreter is no answer.
    for attempt in range(4):
        time.sleep(attempt)
        res = private_desktop.run(
            [*win_python, "-c", code, str(pid)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=300,
        )
        if res.returncode in (40, 41):
            return res.returncode == 40
    raise RuntimeError(f"no answer about process {pid}: {res.returncode} {res.stderr!r}")


def _win_kill_pid(win_python: list[str], pid: int) -> None:
    code = (
        "import ctypes, sys\n"
        "k = ctypes.WinDLL('kernel32', use_last_error=True)\n"
        "h = k.OpenProcess(0x0001, False, int(sys.argv[1]))\n"
        "if h:\n"
        "    k.TerminateProcess(h, 1)\n"
        "    k.CloseHandle(h)\n"
    )
    res = private_desktop.run(
        [*win_python, "-c", code, str(pid)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if res.returncode != 0:
        raise AssertionError(f"_win_kill_pid probe failed rc={res.returncode}: {res.stderr}")


class WindowsCaptureUnitTests(unittest.TestCase):
    def test_timeout_and_path_validation(self):
        for bad in (0, -1, -0.1, float("nan"), float("inf"), float("-inf"), True, False, "5"):
            with self.assertRaises(ValueError):
                windows_capture.run_windows_capture("dummy.exe", timeout=bad)
            with self.assertRaises(ValueError):
                windows_capture.run_tree(["true"], timeout=bad)
        for bad_path in ("", "   ", "foo\x00bar"):
            with self.assertRaises(ValueError):
                windows_capture.to_windows_path(bad_path)
        with self.assertRaises(ValueError):
            windows_capture.run_tree([])

    def test_to_windows_path_passthrough_and_wsl_conversion(self):
        self.assertEqual(windows_capture.to_windows_path(r"C:\Temp\out dir"), r"C:\Temp\out dir")
        self.assertEqual(windows_capture.to_windows_path(r"\\server\share\out"), r"\\server\share\out")
        if windows_capture.is_wsl():
            with windows_capture.capture_temp_dir(prefix="im-wc-path-") as tmp:
                spaced = tmp / "sub dir with spaces"
                spaced.mkdir()
                nonexistent_leaf = spaced / "not yet created" / "frame.png"
                win_existing = windows_capture.to_windows_path(spaced)
                win_leaf = windows_capture.to_windows_path(nonexistent_leaf)
                self.assertTrue(windows_capture.is_windows_path(win_existing), win_existing)
                self.assertFalse(win_existing.startswith("\\\\wsl"), f"expected local drive path, got {win_existing}")
                self.assertTrue(win_leaf.endswith(r"\not yet created\frame.png"), win_leaf)
                self.assertTrue(win_leaf.startswith(win_existing), f"{win_leaf} vs {win_existing}")

    def test_a_temporary_folder_whose_file_is_let_go_late_is_removed_and_one_that_stays_is_named(self):
        real, tries = shutil.rmtree, []

        def late(folder, **_):
            tries.append(folder)
            if len(tries) == 3:
                real(folder)
        with tempfile.TemporaryDirectory() as disk, mock.patch.object(windows_capture, "_scratch_base_dir", return_value=Path(disk)), \
                mock.patch.object(windows_capture.time, "sleep"), contextlib.redirect_stderr(io.StringIO()) as said:
            with mock.patch.object(windows_capture.shutil, "rmtree", side_effect=late):
                with windows_capture.capture_temp_dir():
                    pass
            self.assertEqual((len(tries), said.getvalue(), list(Path(disk).iterdir())), (3, "", []))
            with mock.patch.object(windows_capture.shutil, "rmtree"), windows_capture.capture_temp_dir() as held:
                pass
            self.assertEqual(said.getvalue(), f"{held} is still in use, and is left there\n")

    @unittest.skipIf(os.name == "nt", "every folder of Windows is on a drive of Windows")
    def test_a_folder_of_wsl_is_on_no_drive_of_windows(self):
        with tempfile.TemporaryDirectory() as place, mock.patch.object(windows_capture, "is_wsl", return_value=True):
            for told, right in (("C:\\scratch", True), ("\\\\wsl.localhost\\Linux\\mnt\\r\\scratch", False), ("\\\\server\\share", False)):
                with self.subTest(told), mock.patch.object(private_desktop, "_wsl_to_win", return_value=told):
                    self.assertEqual(windows_capture.is_local_windows_drive_dir(Path(place)), right)
            with mock.patch.object(private_desktop, "_wsl_to_win", return_value="C:\\scratch"):
                self.assertFalse(windows_capture.is_local_windows_drive_dir(Path(place, "gone")))

    @unittest.skipIf(os.name == "nt", "Windows takes its own temporary folder")
    def test_the_first_scratch_place_on_a_disk_of_windows_is_taken_and_nothing_is_made_on_another(self):
        stalled = subprocess.TimeoutExpired("wslpath", 15)
        with tempfile.TemporaryDirectory() as temp:
            sdk, app, linux, r, c = (Path(temp, name) for name in ("sdk", "app", "linux", "r", "c"))
            for folder in (sdk / ".conclave", app / ".conclave", linux, r, c):
                folder.mkdir(parents=True)

            def found(ours="", its="", drives=(c,), answer=None, wsl=True):
                """The place for these settings of the SDK and of the application, when Windows has these drives."""
                (sdk / ".conclave/local.toml").write_text(ours, encoding="utf-8")
                (app / ".conclave/local.toml").write_text(its, encoding="utf-8")

                def drive(place):
                    if any(place.is_relative_to(each) for each in drives):
                        return True
                    if answer:
                        raise answer
                    return False
                with mock.patch.object(windows_capture, "SDK_ROOT", sdk), mock.patch.object(windows_capture, "is_wsl", return_value=wsl), \
                        mock.patch.object(windows_capture, "SCRATCH", (str(r / "scratch"), str(c / "Temp"))), \
                        mock.patch.object(windows_capture.subprocess, "run", side_effect=answer or stalled), \
                        mock.patch.object(windows_capture, "is_local_windows_drive_dir", side_effect=drive):
                    return windows_capture._scratch_base_dir(app)

            def setting(place):
                return f'[paths]\nscratch = "{place}"\n'
            for broken in ("", setting("R:/scratch"), setting(linux / "scratch"), 'paths = "C:/Temp"\n', "[paths\n", "[paths]\nscratch = 3\n"):
                for answer in (None, stalled, subprocess.CalledProcessError(1, "wslpath"), FileNotFoundError("wslpath")):
                    with self.subTest(broken=broken, answer=answer):
                        self.assertEqual(found(broken, broken, answer=answer), c / "Temp")
            self.assertIsNone(found(setting(linux / "scratch"), drives=()))
            self.assertEqual(([*linux.iterdir()], [*r.iterdir()]), ([], []))  # a drive that is not mounted gets no folder
            self.assertEqual(found(drives=(r, c)), r / "scratch")
            self.assertTrue((r / "scratch").is_dir())
            self.assertEqual(found(setting(c / "ours"), drives=(r, c)), c / "ours")
            self.assertEqual(found(setting(c / "ours"), setting(c / "its"), drives=(r, c)), c / "its")
            before = [*c.iterdir()]
            for ours in ("", setting(c / "none"), setting("R:/scratch")):
                with self.subTest(linux=ours):
                    self.assertIsNone(found(ours, wsl=False))
            self.assertEqual([*c.iterdir()], before)  # a Linux without Windows makes no folder for it

    def test_find_windows_python_precedence_and_missing_error(self):
        # Explicit WINDOWS_PYTHON with spaces takes highest precedence (and is validated as Windows Python 3.10+).
        if os.name == "nt":
            res = windows_capture.find_windows_python({"WINDOWS_PYTHON": sys.executable})
            self.assertEqual(res, [sys.executable])
        else:
            with mock.patch.object(private_desktop, "_probe_windows_python", return_value=True):
                res = windows_capture.find_windows_python({"WINDOWS_PYTHON": "/mnt/c/Program Files/Python312/python.exe"})
                self.assertEqual(res, ["/mnt/c/Program Files/Python312/python.exe"])
        if os.name != "nt":
            with mock.patch.object(shutil, "which", side_effect=lambda name: "/mnt/c/Windows/py.exe" if name == "py.exe" else None), \
                 mock.patch.object(private_desktop, "_probe_windows_python", return_value=True):
                self.assertEqual(windows_capture.find_windows_python({}), ["/mnt/c/Windows/py.exe", "-3"])
            with mock.patch.object(shutil, "which", return_value=None), \
                 mock.patch.object(Path, "is_file", return_value=False):
                with self.assertRaises(FileNotFoundError):
                    windows_capture.find_windows_python({})


@unittest.skipIf(os.name == "nt", "POSIX run_tree process-group tests run on Linux/WSL")
class PosixRunTreeTests(unittest.TestCase):
    def test_normal_exit_and_timeout_kill_grandchildren_and_mutation_catches_leak(self):
        with tempfile.TemporaryDirectory(prefix="im-rt-") as td:
            pid_file = Path(td) / "grandchild.pid"
            # Child spawns a sleeping grandchild and exits 0 immediately.
            spawn_script = (
                "import subprocess, sys, time\n"
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
                "open(sys.argv[1], 'w').write(str(p.pid))\n"
            )
            res = windows_capture.run_tree(
                [sys.executable, "-c", spawn_script, str(pid_file)],
                timeout=10.0,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0)
            gc_pid = int(pid_file.read_text(encoding="utf-8").strip())
            self.assertTrue(_wait_pid_dead_posix(gc_pid), f"grandchild {gc_pid} survived normal exit")

            # Timeout must kill both child and grandchild.
            pid_file2 = Path(td) / "grandchild_to.pid"
            timeout_script = (
                "import subprocess, sys, time\n"
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
                "open(sys.argv[1], 'w').write(str(p.pid))\n"
                "time.sleep(600)\n"
            )
            with self.assertRaises(subprocess.TimeoutExpired):
                windows_capture.run_tree([sys.executable, "-c", timeout_script, str(pid_file2)], timeout=4.0)
            gc_pid2 = int(pid_file2.read_text(encoding="utf-8").strip())
            self.assertTrue(_wait_pid_dead_posix(gc_pid2), f"grandchild {gc_pid2} survived timeout")

            # Planted-fault mutation: disabling os.killpg in the supervisor lets the grandchild survive normal exit.
            pid_file3 = Path(td) / "grandchild_mut.pid"
            with mock.patch.object(private_desktop.os, "killpg", side_effect=lambda *a, **kw: None):
                private_desktop._run_linux_pgid_exec(os.getppid(), -1, [sys.executable, "-c", spawn_script, str(pid_file3)])
            gc_pid3 = int(pid_file3.read_text(encoding="utf-8").strip())
            try:
                self.assertTrue(_pid_alive_posix(gc_pid3), "planted mutation should leave grandchild alive")
            finally:
                try:
                    os.kill(gc_pid3, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_abrupt_parent_sigkill_kills_descendant_via_pdeathsig(self):
        with tempfile.TemporaryDirectory(prefix="im-rt-sigkill-") as td:
            child_pid_file = Path(td) / "child.pid"
            child_code = f"import os, time; open({str(child_pid_file)!r}, 'w').write(str(os.getpid())); time.sleep(600)"
            runner_code = (
                f"import sys; sys.path.insert(0, {str(TOOLS)!r}); import windows_capture\n"
                f"windows_capture.run_tree([sys.executable, '-c', {child_code!r}], timeout=600.0)\n"
            )
            parent = subprocess.Popen([sys.executable, "-c", runner_code], stdin=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline and (not child_pid_file.is_file() or not child_pid_file.read_text().strip()):
                    time.sleep(0.05)
                self.assertTrue(child_pid_file.is_file(), "child never wrote pid")
                child_pid = int(child_pid_file.read_text(encoding="utf-8").strip())
                self.assertTrue(_pid_alive_posix(child_pid))
                os.kill(parent.pid, signal.SIGKILL)
                parent.wait(timeout=60)
                self.assertTrue(_wait_pid_dead_posix(child_pid), f"child {child_pid} survived parent SIGKILL")
            finally:
                try:
                    os.kill(parent.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_bounded_stderr_flood_capped_cleanly(self):
        flood_script = "import sys; chunk = b'E' * 65536\nfor _ in range(32): sys.stderr.buffer.write(chunk)\nsys.stderr.buffer.flush()\n"
        res = windows_capture.run_tree(
            [sys.executable, "-c", flood_script],
            timeout=10.0,
            capture_output=True,
            text=False,
            max_output_bytes=4096,
        )
        self.assertEqual(res.returncode, 0)
        self.assertEqual(len(res.stderr), 4096)
        self.assertEqual(res.stderr, b"E" * 4096)

    def test_posix_abrupt_sigkill_runner_kills_grandchild(self):
        with tempfile.TemporaryDirectory(prefix="im_wc_sigkill_") as td:
            pid_file = Path(td) / "gc.pid"
            child_code = (
                "import pathlib, subprocess, sys, time\n"
                "gc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
                "pathlib.Path(sys.argv[1]).write_text(str(gc.pid), encoding='utf-8')\n"
                "time.sleep(600)\n"
            )
            runner_code = (
                f"import sys; sys.path.insert(0, {str(TOOLS)!r}); import windows_capture\n"
                f"windows_capture.run_tree([sys.executable, '-c', {child_code!r}, {str(pid_file)!r}], timeout=30)\n"
            )
            runner = subprocess.Popen(
                [sys.executable, "-c", runner_code],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            gc_pid = 0
            try:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline and (not pid_file.is_file() or not pid_file.read_text(encoding="utf-8").strip()):
                    time.sleep(0.05)
                self.assertTrue(pid_file.is_file(), "grandchild PID file was not created")
                gc_pid = int(pid_file.read_text(encoding="utf-8").strip())
                self.assertTrue(_pid_alive_posix(gc_pid), f"grandchild {gc_pid} not alive before runner killpg")
                os.killpg(runner.pid, signal.SIGKILL)
                runner.wait(timeout=60)
                self.assertTrue(_wait_pid_dead_posix(gc_pid), f"grandchild {gc_pid} survived runner killpg")
            finally:
                if runner.poll() is None:
                    runner.kill()
                    runner.wait(timeout=60)
                if gc_pid and _pid_alive_posix(gc_pid):
                    try:
                        os.kill(gc_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_multibyte_utf8_text_capture_respects_byte_limit(self):
        import io
        dest: list = []
        private_desktop._drain_stream_bounded(io.StringIO("é" * 50), dest, 10, True)
        joined = "".join(dest)
        self.assertLessEqual(len(joined.encode("utf-8")), 10)
        self.assertEqual(joined, "é" * 5)

    def test_posix_signal_exit_status_and_launch_error_preserved(self):
        r_sig = windows_capture.run_tree(["/bin/sh", "-c", "kill -TERM $$"], check=False, capture_output=True)
        self.assertEqual(r_sig.returncode, -signal.SIGTERM)
        r_241 = windows_capture.run_tree(["/bin/sh", "-c", "exit 241"], check=False, capture_output=True)
        self.assertEqual(r_241.returncode, 241)
        with self.assertRaises(FileNotFoundError):
            windows_capture.run_tree(["/no/such/impossible/command"], check=False, capture_output=True)
        # Missing cwd must not leak status_r file descriptors across repeated failed launches.
        if Path("/proc/self/fd").is_dir():
            fd_before = len(os.listdir("/proc/self/fd"))
            for _ in range(4):
                with self.assertRaises(FileNotFoundError):
                    windows_capture.run_tree(["/bin/true"], cwd="/no/such/impossible/cwd", check=False, capture_output=True)
            self.assertEqual(len(os.listdir("/proc/self/fd")), fd_before, "failed run_tree leaked file descriptors")
        # Oversized invalid path must raise OSError cleanly without deadlocking the status pipe.
        with self.assertRaises(OSError):
            windows_capture.run_tree(["/" + "a" * 100000], timeout=3.0, check=False, capture_output=True)


@unittest.skipIf(os.name == "nt", "POSIX run_tree process-group tests run on Linux/WSL")
class PosixTimeoutTests(unittest.TestCase):
    alone = "it measures how soon a time limit ends a program"

    def test_blocking_stdin_respects_posix_timeout(self):
        t0 = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            private_desktop.run(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                input=b"X" * (2 * 1024 * 1024),
                timeout=0.5,
                capture_output=True,
                force_private=False,
            )
        self.assertLess(time.monotonic() - t0, 5.0, "blocking stdin write defeated POSIX timeout")


@unittest.skipUnless(os.name == "nt" or windows_capture.is_wsl(), "Windows execution tests run on Windows and WSL")
class WindowsCaptureExecutionTests(unittest.TestCase):
    def test_exact_exit_codes_private_desktop_env_isolation_and_output_capture(self):
        win_py = windows_capture.find_windows_python()
        prog = win_py[0]
        prefix_args = win_py[1:]

        # 1. Exact exit codes 0, 124 (not TimeoutExpired!), 125, and 256 (no WSL 256->0 truncation!).
        for expected_rc in (0, 124, 125, 256):
            res = windows_capture.run_windows_capture(
                prog,
                [*prefix_args, "-c", f"import sys; sys.exit({expected_rc})"],
                timeout=20.0,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, expected_rc, f"expected exact exit code {expected_rc}, got {res.returncode}")

        # 2. Private desktop identity + explicit env override isolation + real output file in capture_temp_dir().
        with windows_capture.capture_temp_dir(prefix="im-wc-exec-") as out_dir:
            extra_file = out_dir / "nested" / "extra.txt"
            probe_code = (
                "import ctypes, json, os, pathlib, sys\n"
                "u = ctypes.WinDLL('user32', use_last_error=True)\n"
                "k = ctypes.WinDLL('kernel32', use_last_error=True)\n"
                "hd = u.GetThreadDesktop(k.GetCurrentThreadId())\n"
                "buf = ctypes.create_unicode_buffer(256)\n"
                "need = ctypes.c_ulong(0)\n"
                "u.GetUserObjectInformationW(hd, 2, buf, ctypes.sizeof(buf), ctypes.byref(need))\n"
                "out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n"
                "ext = pathlib.Path(sys.argv[sys.argv.index('--extra') + 1])\n"
                "ext.parent.mkdir(parents=True, exist_ok=True)\n"
                "ext.write_text('extra-ok', encoding='utf-8')\n"
                "(out / 'layout.json').write_text(json.dumps({\n"
                "  'desktop': buf.value,\n"
                "  'token': os.environ.get('IM_CAPTURE_TEST_TOKEN', ''),\n"
                "  'secret': os.environ.get('IM_CAPTURE_HOST_ONLY_SECRET', ''),\n"
                "}), encoding='utf-8')\n"
            )
            with mock.patch.dict(os.environ, {"IM_CAPTURE_HOST_ONLY_SECRET": "do-not-leak"}):
                env = dict(os.environ)
                env["IM_CAPTURE_TEST_TOKEN"] = "hello-capture"
                res = windows_capture.run_windows_capture(
                    prog,
                    [*prefix_args, "-c", probe_code, "--extra", extra_file],
                    out_dir=out_dir,
                    path_flags=("--extra",),
                    env=env,
                    timeout=30.0,
                    force_private=True,
                    capture_output=True,
                    text=True,
                )
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads((out_dir / "layout.json").read_text(encoding="utf-8"))
            self.assertTrue(payload["desktop"].startswith("im-test-"), payload)
            self.assertEqual(payload["token"], "hello-capture")
            if windows_capture.is_wsl():
                self.assertEqual(payload["secret"], "", "unrelated host env var leaked across WSL")
            self.assertEqual(extra_file.read_text(encoding="utf-8"), "extra-ok")

    def test_windows_timeout_kills_grandchild_and_uncontained_mutation_detects_survivor(self):
        win_py = windows_capture.find_windows_python()
        prog = win_py[0]
        prefix_args = win_py[1:]
        with windows_capture.capture_temp_dir(prefix="im-wc-gc-") as out_dir:
            pid_file = out_dir / "win_gc.pid"
            spawn_code = (
                "import pathlib, subprocess, sys, time\n"
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'], creationflags=0x08000000)\n"
                "pathlib.Path(sys.argv[1]).write_text(str(p.pid), encoding='utf-8')\n"
                "time.sleep(600)\n"
            )
            win_pid_file = windows_capture.to_windows_path(pid_file)
            with self.assertRaises(subprocess.TimeoutExpired):
                windows_capture.run_windows_capture(
                    prog,
                    [*prefix_args, "-c", spawn_code, win_pid_file],
                    timeout=1.5,
                    capture_output=True,
                    text=True,
                )
            self.assertTrue(pid_file.is_file(), "Windows child did not spawn grandchild before timeout")
            gc_pid = int(pid_file.read_text(encoding="utf-8").strip())
            deadline = time.monotonic() + 60
            alive = True
            while time.monotonic() < deadline:
                alive = _win_pid_alive(win_py, gc_pid)
                if not alive:
                    break
                time.sleep(0.1)
            self.assertFalse(alive, f"Windows grandchild {gc_pid} survived timeout teardown")

            # Planted-fault mutation: inside Windows without a Job Object, killing only the direct child leaves grandchild alive.
            mut_check_code = (
                "import ctypes, pathlib, subprocess, sys, time\n"
                "pid_file = pathlib.Path(sys.argv[1])\n"
                "spawn = (\n"
                "  'import pathlib, subprocess, sys, time; '\n"
                "  'p = subprocess.Popen([sys.executable, \"-c\", \"import time; time.sleep(600)\"], creationflags=0x08000000); '\n"
                "  'pathlib.Path(sys.argv[1]).write_text(str(p.pid), encoding=\"utf-8\"); '\n"
                "  'time.sleep(600)'\n"
                ")\n"
                "k = ctypes.WinDLL('kernel32', use_last_error=True)\n"
                "parent = subprocess.Popen([sys.executable, '-c', spawn, str(pid_file)], creationflags=0x08000000)\n"
                "gc_pid = 0\n"
                "try:\n"
                "  deadline = time.monotonic() + 60\n"
                "  while time.monotonic() < deadline and (not pid_file.is_file() or not pid_file.read_text().strip()):\n"
                "    time.sleep(0.05)\n"
                "  gc_pid = int(pid_file.read_text(encoding='utf-8').strip())\n"
                "  parent.kill()\n"
                "  parent.wait(timeout=60)\n"
                "  h = k.OpenProcess(0x1000, False, gc_pid)\n"
                "  ec = ctypes.c_ulong(0)\n"
                "  alive = bool(h and k.GetExitCodeProcess(h, ctypes.byref(ec)) and ec.value == 259)\n"
                "  if h: k.CloseHandle(h)\n"
                "  sys.exit(0 if alive else 3)\n"
                "finally:\n"
                "  if gc_pid:\n"
                "    hk = k.OpenProcess(0x0001, False, gc_pid)\n"
                "    if hk: k.TerminateProcess(hk, 1); k.CloseHandle(hk)\n"
            )
            mut_pid_file = out_dir / "win_gc_mut.pid"
            res_mut = private_desktop.run(
                [*win_py, "-c", mut_check_code, windows_capture.to_windows_path(mut_pid_file)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=300,
            )
            self.assertEqual(res_mut.returncode, 0, f"uncontained direct kill should leave grandchild alive: rc={res_mut.returncode} {res_mut.stderr}")

    def test_cli_exit_codes_and_timeout_lossless(self):
        if not windows_capture.is_wsl() and os.name != "nt":
            self.skipTest("Windows CLI exit-code test requires WSL or Windows")
        win_py = windows_capture.find_windows_python()
        prog, prefix_args = win_py[0], win_py[1:]
        with windows_capture.capture_temp_dir(prefix="im_wc_cli_") as out_dir:
            for code, expected_cli in [(124, 124), (125, 125), (256, 1)]:
                ec_file = out_dir / f"ec_{code}.txt"
                rc = windows_capture.main([
                    "--timeout", "15",
                    "--exit-code-file", str(ec_file),
                    "--",
                    prog, *prefix_args, "-c", f"import sys; sys.exit({code})",
                ])
                self.assertEqual(rc, expected_cli, f"CLI exit mismatch for child code {code}")
                self.assertEqual(int(ec_file.read_text(encoding="utf-8").strip()), code)
            reused_ec = out_dir / "ec_124.txt"
            self.assertTrue(reused_ec.is_file())
            rc_to = windows_capture.main([
                "--timeout", "0.8",
                "--exit-code-file", str(reused_ec),
                "--",
                prog, *prefix_args, "-c", "import time; time.sleep(10)",
            ])
            self.assertEqual(rc_to, 124)
            self.assertFalse(reused_ec.exists(), "stale --exit-code-file survived genuine timeout")

    def test_find_windows_python_rejects_unsuitable_or_missing(self):
        with self.assertRaises(FileNotFoundError):
            windows_capture.find_windows_python({"WINDOWS_PYTHON": "/nonexistent/impossible/python.exe"})
        if os.name != "nt":
            # Must reject Linux python3 and non-Python /bin/true that exit 0 without Windows marker.
            with self.assertRaises(FileNotFoundError):
                windows_capture.find_windows_python({"WINDOWS_PYTHON": sys.executable})
            true_bin = shutil.which("true")
            if true_bin:
                with self.assertRaises(FileNotFoundError):
                    windows_capture.find_windows_python({"WINDOWS_PYTHON": true_bin})
            with tempfile.TemporaryDirectory(prefix="im_wc_badpy_") as td:
                fake = Path(td) / "fake_py.sh"
                fake.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
                fake.chmod(0o755)
                with self.assertRaises(FileNotFoundError):
                    windows_capture.find_windows_python({"WINDOWS_PYTHON": str(fake)})

    def test_a_failed_start_does_not_condemn_the_interpreter(self):
        good = subprocess.CompletedProcess([], 0, b"IMPOSSIBLE_WIN_PY_OK\r\n", b"")
        bad = subprocess.CompletedProcess([], 2, b"IMPOSSIBLE_WIN_PY_BAD\r\n", b"")
        silent = subprocess.CompletedProcess([], 1, b"", b"UtilAcceptVsock: accept4 failed")
        slow = subprocess.TimeoutExpired("python.exe", 15)

        def probe(*answers):
            with mock.patch.object(private_desktop, "_run_probe", side_effect=list(answers)) as run:
                return private_desktop._probe_windows_python(["probe.exe"]), run.call_count

        with mock.patch.dict(private_desktop._VERIFIED_WIN_PY, clear=True), \
                mock.patch.object(private_desktop, "time", mock.Mock(wraps=time, sleep=mock.Mock())):
            # No answer is tried again, and is not remembered once the tries are used up.
            self.assertEqual(probe(silent, RuntimeError("can't start new thread"), OSError("busy")), (False, 3))
            # One that stalls is not started again, nor remembered.
            self.assertEqual(probe(slow), (False, 1))
            # A program that prints its arguments, both answers among them, has given none.
            code = "print('IMPOSSIBLE_WIN_PY_OK' if ok else 'IMPOSSIBLE_WIN_PY_BAD')"
            echo = subprocess.CompletedProcess([], 0, f"-c {code}\n".encode(), b"")
            self.assertEqual(probe(echo, echo, echo), (False, 3))
            self.assertEqual(private_desktop._VERIFIED_WIN_PY, {})
            self.assertEqual(probe(silent, good), (True, 2))
            self.assertEqual(probe(), (True, 0))
            for around in (b"launcher ready\r\n%s\r\n", b"%s\r\nlauncher finished\r\n", b"ready\r\n%s\r\nfinished"):
                private_desktop._VERIFIED_WIN_PY.clear()
                notice = subprocess.CompletedProcess([], 0, around % b"IMPOSSIBLE_WIN_PY_OK", b"")
                self.assertEqual(probe(notice), (True, 1))
            private_desktop._VERIFIED_WIN_PY.clear()
            for code, line in ((1, b"IMPOSSIBLE_WIN_PY_OK\n"), (2, b"IMPOSSIBLE_WIN_PY_OK\n"), (0, b"IMPOSSIBLE_WIN_PY_BAD\n")):
                wrong = subprocess.CompletedProcess([], code, line, b"")
                self.assertEqual(probe(wrong, wrong, wrong), (False, 3))
                self.assertEqual(private_desktop._VERIFIED_WIN_PY, {})
            both = subprocess.CompletedProcess([], 0, b"IMPOSSIBLE_WIN_PY_BAD\nIMPOSSIBLE_WIN_PY_OK\n", b"")
            self.assertEqual(probe(both, both, both), (False, 3))
            # A launcher's message in a Windows code page is no answer either, and no error.
            private_desktop._VERIFIED_WIN_PY.clear()
            self.assertFalse(private_desktop._probe_windows_python(
                [sys.executable, "-c", "import sys; sys.stderr.buffer.write(bytes([233])); sys.exit(1)"]))
            # A launcher that PATH and the fallback both name is tried once.
            if os.name != "nt":
                with mock.patch.object(private_desktop.shutil, "which",
                                       side_effect=lambda n: "/mnt/c/Windows/py.exe" if n == "py.exe" else None), \
                        mock.patch.object(private_desktop.Path, "is_file", return_value=True), \
                        mock.patch.object(private_desktop, "_is_wsl", return_value=True), \
                        mock.patch.object(private_desktop, "_run_probe", side_effect=OSError("busy")) as run:
                    with self.assertRaises(FileNotFoundError):
                        private_desktop.find_windows_python({})
                    self.assertEqual(run.call_count, 3)
            # The interpreter's own refusal and a missing file are final at once.
            private_desktop._VERIFIED_WIN_PY.clear()
            self.assertEqual(probe(FileNotFoundError("probe.exe")), (False, 1))
            self.assertEqual(probe(bad), (False, 1))
            self.assertEqual(probe(), (False, 0))

    @unittest.skipIf(os.name == "nt", "a job object holds the tree there")
    def test_a_probe_that_takes_too_long_leaves_nothing_running(self):
        with tempfile.TemporaryDirectory(prefix="im-probe-") as td:
            pids = Path(td) / "pids"
            launcher = Path(td) / "python.exe"
            launcher.write_text(f'#!/bin/sh\nsleep 600 &\necho $! >> "{pids}"\nwait\n', encoding="utf-8")
            launcher.chmod(0o755)
            with mock.patch.object(private_desktop, "_PROBE_SECONDS", 2):
                self.assertFalse(private_desktop._probe_windows_python([str(launcher)]))
            started = [int(line) for line in pids.read_text(encoding="utf-8").split()]
            self.assertEqual(len(started), 1)
            self.assertTrue(_wait_pid_dead_posix(started[0]), f"{started[0]} outlived its probe")

    @unittest.skipUnless(private_desktop._is_wsl(), "the path from WSL")
    def test_a_probe_that_takes_too_long_ends_launcher_and_interpreter_in_windows(self):
        win_python = windows_capture.find_windows_python()
        fallback = Path("/mnt/c/Windows/py.exe")
        launcher = private_desktop.shutil.which("py.exe") or (str(fallback) if fallback.is_file() else None)
        started = [[launcher, "-3"]] if launcher else []
        if Path(win_python[0].replace("\\", "/")).name.lower() != "py.exe":
            started.append(win_python)
        for candidate in started or [win_python]:
            with self.subTest(candidate=candidate), tempfile.TemporaryDirectory(prefix="im-probe-") as td:
                self._stopped_probe(win_python, candidate, Path(td) / "pids")

    def _stopped_probe(self, win_python, candidate, seen):
        # Only py.exe is a parent of its own. A direct interpreter's belongs to somebody else.
        parent = ", os.getppid()" if Path(candidate[0].replace("\\", "/")).name.lower() == "py.exe" else ""
        ended = seen.with_name("ended")
        # It ends itself, so nothing is left if this test is stopped, but not before the checks do.
        code = ("import os, time; "
                f"open({private_desktop._wsl_to_win(seen)!r}, 'w').write(repr([os.getpid(){parent}])); time.sleep(600); "
                f"open({private_desktop._wsl_to_win(ended)!r}, 'w').close()")
        pids, alive = [], []

        def wait(proc, timeout=None):
            """The deadline passes once Windows runs the interpreter, however long that takes."""
            if timeout == private_desktop._PROBE_SECONDS:
                for _ in range(300):
                    text = seen.read_text(encoding="utf-8") if seen.exists() else ""
                    if text.endswith("]"):
                        pids.extend(json.loads(text))
                        break
                    time.sleep(0.1)
                alive.extend(_win_pid_alive(win_python, pid) for pid in pids)
                raise subprocess.TimeoutExpired("probe", timeout)
            return real(proc, timeout)

        real = subprocess.Popen.wait
        try:
            with mock.patch.object(private_desktop.subprocess.Popen, "wait", wait):
                with self.assertRaises(subprocess.TimeoutExpired):
                    private_desktop._run_probe([*candidate, "-c", code])
            self.assertEqual(alive, [True]*(2 if parent else 1))
            for pid in pids:
                for _ in range(240):
                    if not _win_pid_alive(win_python, pid):
                        break
                    time.sleep(0.25)
                else:
                    self.fail(f"{pid} outlived its probe in Windows")
            self.assertFalse(ended.exists(), "it ended by itself, before the probe did it")
        except BaseException:
            for pid in pids:
                for _ in range(4):
                    try:
                        _win_kill_pid(win_python, pid)
                        break
                    except (AssertionError, OSError, subprocess.TimeoutExpired):
                        time.sleep(1)
            raise

    @unittest.skipIf(os.name == "nt", "the path from WSL")
    def test_owner_server_starts_after_the_interpreter_is_found(self):
        order = []
        child = mock.Mock(pid=2**31 - 1)  # above every pid_max, so no process or group ever has it
        # A made-up pid stays out of prove.py's pipe, which kills each group written there: on 2026-12-22 a 1 here was kill(-1).
        self.enterContext(mock.patch.dict(os.environ))
        os.environ.pop("IMPOSSIBLE_TREE_PGID_FD", None)
        with mock.patch.object(private_desktop, "is_windows_exe", return_value=True), \
                mock.patch.object(private_desktop, "_is_wsl", return_value=True), \
                mock.patch.object(private_desktop, "_wsl_to_win", side_effect=lambda p: order.append("path") or str(p)), \
                mock.patch.object(private_desktop.Path, "is_dir",
                                  side_effect=lambda *a: order.append("folder") or True), \
                mock.patch.object(private_desktop, "find_windows_python",
                                  side_effect=lambda env: order.append("python") or ["py.exe"]), \
                mock.patch.object(private_desktop, "_start_owner_liveness_server",
                                  side_effect=lambda: order.append("server") or ("1", "token", [])), \
                mock.patch.object(private_desktop.subprocess, "Popen",
                                  side_effect=lambda *a, **k: order.append("child") or child):
            private_desktop.popen(["/mnt/c/program.exe"], cwd="/tmp")
        self.assertEqual(order[-2:], ["server", "child"])
        self.assertLessEqual({"path", "python", "folder"}, set(order[:-2]))


if __name__ == "__main__":
    unittest.main()
