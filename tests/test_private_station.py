"""Tests for tools/private_station.py: a station with a clipboard that is not the person's, for a program and all it starts."""
import concurrent.futures
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import private_desktop
import private_station

ON_WINDOWS_OR_WSL = os.name == "nt" or private_desktop._is_wsl()
SAY = ("import ctypes,sys;u=ctypes.WinDLL('user32');u.GetProcessWindowStation.restype=ctypes.c_void_p;f=(ctypes.c_uint*3)();"
       "u.GetUserObjectInformationW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_uint,ctypes.c_void_p];"
       "h=u.GetProcessWindowStation();ok=u.GetUserObjectInformationW(h,1,f,12,None);n=ctypes.create_unicode_buffer(256);"
       "u.GetUserObjectInformationW(h,2,n,512,None);print(f[2]&1 if ok else '?',n.value,flush=True);")


class Station(unittest.TestCase):
    def test_nothing_starts_without_a_station(self):
        with (mock.patch.object(private_station, "make_station", side_effect=OSError(5, "refused")),
              mock.patch.object(private_desktop, "_run_windows_private") as started,
              mock.patch.object(sys, "stderr")):
            self.assertEqual(private_station.main(["--inside", "--", "program.exe"]), private_station.FAILED)
        started.assert_not_called()

    def test_nothing_else_that_fails_before_the_start_is_a_crash(self):
        for error in (OSError(5, "no desktop"), RuntimeError("no launcher")):
            with (self.subTest(error), mock.patch.object(private_station, "make_station", return_value="station"),
                  mock.patch.object(private_desktop, "_run_windows_private", side_effect=error),
                  mock.patch.object(private_station, "run", side_effect=error), mock.patch.object(sys, "stderr")):
                for inside in (["--inside"], []):
                    self.assertEqual(private_station.main([*inside, "--", "program.exe"]), private_station.FAILED)

    def test_a_path_that_cannot_be_told_is_no_timeout_of_the_program(self):
        for error in (subprocess.TimeoutExpired(["wslpath"], 30), subprocess.CalledProcessError(1, ["wslpath"])):
            with (self.subTest(error), mock.patch.object(private_desktop, "_wsl_to_win", side_effect=error),
                  mock.patch.object(private_desktop, "find_windows_python", return_value=["python"]),
                  mock.patch.object(sys, "stderr")):
                self.assertEqual(private_station.main(["--", "./program.exe"]), private_station.FAILED)

    def test_a_step_that_fails_later_is_no_timeout_of_the_program_either(self):
        for error in (subprocess.TimeoutExpired(["wslpath"], 30), subprocess.CalledProcessError(1, ["wslpath"])):
            with (self.subTest(error), mock.patch.object(private_desktop, "run", side_effect=error),
                  mock.patch.object(private_desktop, "find_windows_python", return_value=["python"]),
                  mock.patch.object(sys, "stderr")):
                self.assertEqual(private_station.main(["--", "program.exe"]), private_station.FAILED)

    def test_a_launcher_that_hangs_is_125_and_a_program_that_does_is_124(self):
        def slow(cmd, **_):
            raise subprocess.TimeoutExpired(cmd, 1)
        with (mock.patch.object(private_desktop, "run", slow), mock.patch.object(sys, "stderr"),
              mock.patch.object(private_desktop, "find_windows_python", return_value=["python"]),
              mock.patch.object(private_station, "make_station", return_value="station"),
              mock.patch.object(private_desktop, "_run_windows_private", slow)):
            self.assertEqual(private_station.main(["--", "program.exe"]), private_station.FAILED)
            self.assertEqual(private_station.main(["--inside", "--", "program.exe"]), 124)

    def test_a_program_is_needed(self):
        with self.assertRaises(SystemExit), mock.patch.object(sys, "stderr"):
            private_station.main([])

    def test_a_plain_name_stays_a_name(self):
        with (mock.patch.object(private_desktop, "run") as run,
              mock.patch.object(private_desktop, "_wsl_to_win", side_effect=lambda path: f"W:{path}"),
              mock.patch.object(private_desktop, "find_windows_python", return_value=["python"])):
            private_station.run(["program.exe", "/an/argument"])
        self.assertEqual(run.call_args.args[0][-3:], ["--", "program.exe", "/an/argument"])

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_the_program_and_what_it_starts_are_on_it(self):
        python = private_desktop.find_windows_python()
        code = SAY + "import subprocess;sys.exit(subprocess.run([sys.executable,'-c',sys.argv[1]]).returncode+1)"
        done = private_station.run([*python, "-c", code, SAY + "sys.exit(6)"], capture_output=True, text=True)
        lines = done.stdout.splitlines()
        self.assertEqual((done.returncode, len(lines), len(set(lines))), (7, 2, 1), done.stdout + done.stderr)
        self.assertRegex(lines[0], r"^0 .")

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_it_reads_what_it_is_given(self):
        python = private_desktop.find_windows_python()
        done = private_station.run([*python, "-c", "import sys;print(sys.stdin.read()[::-1])"], input=b"abc",
                                   capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "cba"), done.stderr)

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_two_runs_at_the_same_time_have_two_stations(self):
        python = private_desktop.find_windows_python()
        meet = ("import pathlib,sys,time;a,b=map(pathlib.Path,sys.argv[1:]);a.touch();end=time.monotonic()+30\n"
                "while not b.exists():\n if time.monotonic()>end:sys.exit(9)\n time.sleep(.05)\n")
        with tempfile.TemporaryDirectory() as folder, concurrent.futures.ThreadPoolExecutor() as both:
            a, b = (private_desktop._wsl_to_win(Path(folder)) + os.sep.replace("/", "\\") + name for name in "ab")
            runs = list(both.map(lambda files: private_station.run([*python, "-c", meet + SAY, *files], capture_output=True,
                                                                   text=True), ((a, b), (b, a))))
        self.assertEqual([one.returncode for one in runs], [0, 0], runs)
        self.assertEqual(len({one.stdout for one in runs}), 2, runs)

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_the_timeout_ends_all_that_was_started(self):
        python = private_desktop.find_windows_python()
        with tempfile.TemporaryDirectory() as folder:
            mark = Path(folder, "mark.txt")
            tick = "import sys,time\nfor i in range(200):\n open(sys.argv[1],'a').write('.');time.sleep(.1)"
            code = "import subprocess,sys;subprocess.run([sys.executable,'-c',sys.argv[1],sys.argv[2]])"
            done = private_station.run([*python, "-c", code, tick, private_desktop._wsl_to_win(mark)], timeout=4,
                                       capture_output=True, text=True)
            self.assertEqual(done.returncode, 124, done.stdout + done.stderr)
            self.assertTrue(mark.is_file(), "the program that it started ran")
            size = mark.stat().st_size
            time.sleep(1)
            self.assertEqual(mark.stat().st_size, size, "and it ended with it")

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_what_outlives_the_program_ends_with_the_run(self):
        python = private_desktop.find_windows_python()
        with tempfile.TemporaryDirectory() as folder:
            mark = Path(folder, "mark.txt")
            tick = "import sys,time\nfor i in range(300):\n open(sys.argv[1],'a').write('.');time.sleep(.1)"
            code = ("import os,subprocess,sys,time;quiet=subprocess.DEVNULL\n"
                    "subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2]],stdin=quiet,stdout=quiet,stderr=quiet)\n"
                    "while not os.path.exists(sys.argv[2]):time.sleep(.05)\n")
            done = private_station.run([*python, "-c", code, tick, private_desktop._wsl_to_win(mark)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            size = mark.stat().st_size
            time.sleep(1)
            self.assertEqual(mark.stat().st_size, size, "the program that it left behind has ended")

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_runs_one_after_another_leave_no_station_and_no_handle(self):
        code = '''import ctypes, sys
sys.path.insert(0, sys.argv[1])
import private_station
kernel, user = (ctypes.WinDLL(name, use_last_error=True) for name in ("kernel32", "user32"))
kernel.GetCurrentProcess.restype = user.OpenWindowStationW.restype = ctypes.c_void_p
def want(ok, *said):  # not assert, which python -O leaves out
    if not ok:
        sys.exit(repr(said))
def handles():
    count = ctypes.c_ulong()
    want(kernel.GetProcessHandleCount(ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(count)), 'no count')
    return count.value
def run():
    done = private_station.run([sys.executable, "-c", "import os;print(os.environ['IMPOSSIBLE_PRIVATE_STATION'])"], capture_output=True, text=True)
    want(done.returncode == 0, done)
    name = done.stdout.strip()
    want(name and not user.OpenWindowStationW(name, False, 2) and ctypes.get_last_error() == 2, name, ctypes.get_last_error())
run(); run()
before = handles()
for _ in range(4): run()
want(handles() <= before, before, handles())
print("clean")
'''
        done = private_desktop.run([*private_desktop.find_windows_python(), "-c", code, private_desktop._wsl_to_win(ROOT / "tools")],
                                   capture_output=True, text=True, timeout=300)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "clean"), done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
