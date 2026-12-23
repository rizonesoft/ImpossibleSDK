"""Tests for tools/private_station.py: a station with a clipboard that is not the person's, for a program and all it starts."""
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
        with (mock.patch.object(private_station, "join_station", side_effect=OSError(5, "refused")),
              mock.patch.object(private_desktop, "_run_windows_private") as started,
              mock.patch.object(sys, "stderr")):
            self.assertEqual(private_station.main(["--inside", "--", "program.exe"]), private_station.FAILED)
        started.assert_not_called()

    def test_a_desktop_that_cannot_be_made_is_said(self):
        with tempfile.TemporaryDirectory() as folder:
            ours = Path(folder, "ours")
            ours.touch()
            with (mock.patch.object(private_station, "join_station", return_value=("station", ours)),
                  mock.patch.object(private_station, "clear", return_value=True),
                  mock.patch.object(private_desktop, "_run_windows_private", side_effect=OSError(5, "no desktop")),
                  mock.patch.object(sys, "stderr")):
                self.assertEqual(private_station.main(["--inside", "--", "program.exe"]), private_station.FAILED)
            self.assertFalse(ours.exists(), "what the clipboard holds next is not of this run")

    def test_a_program_is_needed(self):
        with self.assertRaises(SystemExit), mock.patch.object(sys, "stderr"):
            private_station.main([])

    def test_a_plain_name_stays_a_name(self):
        with (mock.patch.object(private_desktop, "run") as run,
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
    def test_each_run_begins_and_ends_with_an_empty_clipboard(self):
        python = private_desktop.find_windows_python()
        code = ("import ctypes,sys;u=ctypes.WinDLL('user32');u.OpenClipboard.argtypes=[ctypes.c_void_p];"
                "n=u.CountClipboardFormats();k=ctypes.WinDLL('kernel32');k.GlobalAlloc.restype=ctypes.c_void_p;"
                "u.SetClipboardData.argtypes=[ctypes.c_uint,ctypes.c_void_p];u.OpenClipboard(None);u.EmptyClipboard();"
                "u.SetClipboardData(16,k.GlobalAlloc(0x42,4));u.CloseClipboard();print(n,u.CountClipboardFormats())")
        for _ in range(2):
            done = private_station.run([*python, "-c", code], capture_output=True, text=True)
            self.assertEqual((done.returncode, done.stdout.split()[:1]), (0, ["0"]), done.stderr)
            self.assertNotEqual(done.stdout.split()[1], "0", "the program put something there")

    @unittest.skipUnless(ON_WINDOWS_OR_WSL, "needs Windows")
    def test_the_timeout_ends_all_that_was_started(self):
        python = private_desktop.find_windows_python()
        with tempfile.TemporaryDirectory(dir=ROOT / "build" if (ROOT / "build").is_dir() else ROOT) as folder:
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


if __name__ == "__main__":
    unittest.main()
