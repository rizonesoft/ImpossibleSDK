"""tools/program_limits.py finds a program that is slow, that works while nothing happens, or that keeps what it uses."""
import _thread
import concurrent.futures
import contextlib
import ctypes
import os
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import program_limits as limits  # noqa: E402

import private_desktop  # noqa: E402

BUILD = Path(os.environ.get("IMPOSSIBLE_BUILD") or ROOT / "build" / ("windows" if os.name == "nt" else "linux"))
FIXTURE = BUILD / "test" / "test-input-time.exe"
RUNS_WINDOWS = os.name == "nt" or private_desktop._is_wsl()
CMD = Path(os.environ.get("SystemRoot", "/mnt/c/Windows"), "System32/cmd.exe")
TICK = 16  # a timer of Windows may be so many milliseconds early
TIMES = ("hover_ms", "press_ms", "key_ms", "first_picture_ms")


def only(names):
    return {name: limits.LIMITS[name] for name in names}


def together(arguments):
    """What some windows keep, four at a time: cycles, memory and counts are of one process, whatever else runs."""
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return list(pool.map(lambda given: limits.measure(FIXTURE, given, only="resources"), arguments))


def one_by_one(arguments, **more):
    """The times of some windows, each measured while no other is."""
    return [limits.measure(FIXTURE, given, only="time", **more) for given in arguments]


def windows(code, *arguments):
    """What this code prints in Windows' own Python."""
    python = [sys.executable] if os.name == "nt" else private_desktop.find_windows_python()
    return private_desktop.run([*python, "-B", "-c", code, *arguments], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, check=True).stdout.strip()


def words(result, names):
    return limits.judge(result, only(names))


class Verdict(unittest.TestCase):
    def test_a_missing_number_and_one_above_its_limit_are_faults(self):
        good = {name: 0 for name in limits.LIMITS}
        self.assertEqual(limits.judge(good), [])
        for name, limit in limits.LIMITS.items():
            self.assertEqual(limits.judge(good | {name: limit}), [], name)
            fault = limits.judge(good | {name: limit + 1})
            self.assertEqual(len(fault), 1)
            self.assertIn(f"the limit is {limit}", fault[0])
            self.assertIn(limits.SAID[name], fault[0])
            gone = {key: value for key, value in good.items() if key != name}
            self.assertEqual(limits.judge(gone | {"stopped_after_times": True}), [])
            self.assertEqual(limits.judge(gone), [f"{limits.SAID[name]}: no number"])
        self.assertEqual(limits.judge(good | {"restless": True}), ["it draws without end while nothing happens"])

    def test_a_limit_far_above_what_the_program_takes_is_a_fault_and_says_what_to_write(self):
        for name, value, most in (("file_kb", 100, 712), ("private_kb", 6000, 20192)):
            self.assertEqual(limits.judge({name: value}, {name: most}), [])
            self.assertEqual(limits.judge({name: value}, {name: most + 1}),
                             [f"{limits.SAID[name]}: {value} KB, and the limit of {most + 1} KB is far above it: write {-(-value * 11 // 10)}"])
            # With Direct3D the memory of the driver depends on the computer, and the size of the file does not.
            self.assertEqual(bool(limits.judge({name: value, "direct3d": True}, {name: most + 1})), name == "file_kb")
            self.assertEqual(len(limits.judge({name: value, "direct3d": True}, {name: value - 1})), 1)

    def test_a_package_in_wsl_is_copied_to_a_disk_of_windows_for_as_long_as_it_is_measured(self):
        with tempfile.TemporaryDirectory() as temp:
            build, disk = Path(temp, "build"), Path(temp, "disk")
            build.mkdir(), disk.mkdir()
            for name in ("one.exe", "made.exe", "libone.a"):
                (build / name).write_text(name)
            package = {"one.exe": build / "one.exe", "two.exe": build / "made.exe"}  # the names are those of app.json

            @contextlib.contextmanager
            def way(files=package, wsl=True, there="\\\\wsl.localhost\\Linux\\one.exe", root=disk):
                with mock.patch("private_desktop._is_wsl", return_value=wsl), \
                        mock.patch("private_desktop._wsl_to_win", side_effect=there if isinstance(there, Exception) else lambda _: there), \
                        mock.patch("windows_capture._scratch_base_dir", side_effect=root if isinstance(root, Exception) else lambda _: root), \
                        limits.on_windows(files) as there:
                    yield there
            for end in (None, limits.NotMeasured("no end"), KeyboardInterrupt()):  # however a run ends, its folder goes
                looked = 0
                with contextlib.suppress(limits.NotMeasured, KeyboardInterrupt), way() as copies:
                    folder, = disk.iterdir()
                    self.assertEqual({file.name: file.read_text() for file in folder.iterdir()}, {"one.exe": "one.exe", "two.exe": "made.exe"})
                    self.assertEqual(copies, {name: folder / name for name in package})
                    looked += 1
                    if end:
                        raise end
                self.assertEqual(looked, 1)
                self.assertEqual(list(disk.iterdir()), [])
            for elsewhere in ({"wsl": False}, {"there": "C:\\build\\one.exe"}):
                with way(**elsewhere) as same:
                    self.assertEqual(same, package)
                    self.assertEqual(list(disk.iterdir()), [])
            stalled = subprocess.TimeoutExpired("wslpath", 30)
            for fault in ({"files": {**package, "gone.exe": build / "gone.exe"}}, {"there": stalled}, {"root": stalled}, {"root": RuntimeError("no writable")}):
                with self.subTest(fault), self.assertRaisesRegex(limits.NotMeasured, "no copy on a disk of Windows"), way(**fault):
                    self.fail("measured")
                self.assertEqual(list(disk.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "Windows needs no other path")
    def test_a_path_that_windows_cannot_be_told_is_no_measurement(self):
        for fault in (subprocess.TimeoutExpired("wslpath", 30), subprocess.CalledProcessError(1, "wslpath"), FileNotFoundError("wslpath")):
            with self.subTest(fault), mock.patch("private_desktop.find_windows_python", return_value=["python"]), \
                    mock.patch("private_desktop._wsl_to_win", side_effect=fault), self.assertRaisesRegex(limits.NotMeasured, "no way to Windows"):
                limits.measure(FIXTURE)
            with self.subTest(fault), mock.patch("private_desktop.find_windows_python", side_effect=fault), \
                    self.assertRaisesRegex(limits.NotMeasured, "no way to Windows"):
                limits.measure(FIXTURE)
            with self.subTest(fault), mock.patch("private_desktop.find_windows_python", return_value=["python"]), \
                    mock.patch("private_desktop._wsl_to_win", side_effect=str), mock.patch("private_desktop.run", side_effect=fault), \
                    self.assertRaisesRegex(limits.NotMeasured, "no start: .*wslpath"):  # the private desktop has paths of its own
                limits.measure(FIXTURE)

    def test_a_program_that_says_it_opens_no_window_opens_none_and_ends_well(self):
        own = {"no_window": "Windows starts it with arguments", "file_kb": 110}
        for numbers, said in (({"file_kb": 100, "opened": False, "ended": 0}, []),
                              ({"file_kb": 111, "opened": False, "ended": 0}, ["the limit is 110 KB"]),
                              ({"file_kb": 100, "opened": False, "ended": 3}, ["ends with 3"]),
                              ({"file_kb": 100, "opened": True, "ended": None}, ["a plain start opens a window"])):
            with mock.patch.object(limits, "measure", return_value=numbers):
                faults, _ = limits.hold("Demo.exe", own)
            self.assertEqual(len(faults), len(said))
            self.assertTrue(all(part in fault for part, fault in zip(said, faults)), faults)

    @unittest.skipUnless(RUNS_WINDOWS, "needs Windows")
    def test_what_the_program_writes_does_not_reach_the_result(self):
        found = limits.measure(CMD, ["/c", "echo|set /p=ready& exit 0"], only="start")
        self.assertEqual((found["opened"], found["ended"]), (False, 0))

    def test_only_a_build_asks_about_the_start(self):
        with mock.patch.object(limits, "measure") as measure, mock.patch("sys.stderr"), self.assertRaises(SystemExit) as stop:
            limits.main(["Demo.exe", "--only", "start", "--suggest"])
        self.assertEqual((stop.exception.code, measure.called), (2, False))

    @unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built fixture and Windows")
    def test_a_real_start_with_and_without_a_window(self):
        own = {"no_window": "it ends at once", "file_kb": 1000}
        self.assertTrue(limits.hold(FIXTURE, own)[1]["opened"])
        # Its windows are gone again after a moment and it ends with 0.
        self.assertTrue(limits.hold(BUILD / "reopen.exe", own)[1]["opened"])
        # Another program that it starts shows them.
        name = str if os.name == "nt" else private_desktop._wsl_to_win
        self.assertTrue(limits.hold(CMD, own, ["/c", name(BUILD / "reopen.exe")])[1]["opened"])
        self.assertEqual(limits.hold(FIXTURE.with_name("test-transform.exe"), own)[1] | {"file_kb": 0}, {"file_kb": 0, "opened": False, "ended": 0})

    def test_what_a_program_uses_counts_only_while_it_still_answers(self):
        program = limits.Program.__new__(limits.Program)
        with mock.patch.object(limits.Program, "uses", return_value=(1, 2, 3, 4)), \
                mock.patch.object(limits.Program, "frames", side_effect=limits.NotMeasured("the program has not answered for 5 s")), \
                self.assertRaises(limits.NotMeasured):
            program.sample()

    def test_growth_that_stops_is_no_loss_and_growth_that_goes_on_is(self):
        kb = 1024
        for memory, kept, asked in (([0, 100 * kb], 100, 1), ([0, 900 * kb, 950 * kb], 50, 2), ([0, 388 * kb, 1064 * kb, 1068 * kb], 4, 3),
                                    ([0, 900 * kb, 1700 * kb, 2550 * kb], 800, 3)):
            program = mock.Mock(sample=mock.Mock(side_effect=[(size, 5, 6, 7) for size in memory]))
            found = limits.growth(program, limits.LIMITS)
            self.assertEqual(found.pop("from_100_to_1000"), {"memory_growth_kb": memory[1] // kb, "handle_growth": 0, "gdi_growth": 0, "user_growth": 0})
            spans = [(after - before) // kb for before, after in zip(memory, memory[1:])]
            self.assertEqual(found, {"memory_growth_kb": kept, "handle_growth": 0, "gdi_growth": 0, "user_growth": 0, "memory_of_spans_kb": spans})
            self.assertEqual(program.act.call_args_list, [mock.call(900)] * asked)
        program = mock.Mock(sample=mock.Mock(side_effect=[(size * kb, 5, 6, 7) for size in (0, 100, 800, 700)]))
        self.assertEqual(limits.growth(program, limits.LIMITS, whole=True)["memory_of_spans_kb"], [100, 700, -100])  # all of them, however good the first is

    def test_growth_of_what_is_counted_by_the_piece_counts_after_three_spans_whatever_comes_then(self):
        for which, name in enumerate(("handle_growth", "gdi_growth", "user_growth"), 1):
            for counts, kept in (([0, 9, 18, 27, 27], 9), ([0, 9, 18, 18, 18], 0)):
                program = mock.Mock(sample=mock.Mock(side_effect=[tuple(count if i == which else 7 for i in range(4)) for count in counts]))
                with self.subTest(name, counts=counts):
                    found = limits.growth(program, limits.LIMITS)
                    self.assertEqual((found[name], found["from_100_to_1000"][name]), (kept, 9))
                    self.assertEqual(program.act.call_args_list, [mock.call(900)] * 3)

    @unittest.skipUnless(RUNS_WINDOWS, "starts a Windows program")
    def test_the_inner_part_refuses_to_start_a_program_on_the_desktop_of_a_person(self):
        python = [sys.executable] if os.name == "nt" else private_desktop.find_windows_python()
        name = str if os.name == "nt" else private_desktop._wsl_to_win
        clean = {key: value for key, value in os.environ.items() if not key.startswith("IMPOSSIBLE_PRIVATE_DESKTOP")}
        done = subprocess.run([*python, "-B", name(ROOT / "tools/program_limits.py"), "--inside", "no-such-program.exe", "--limits", "{}"],
                              env=clean, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("a verified private Windows desktop is required", done.stderr)

    def test_a_busy_moment_is_measured_again_and_a_slow_program_is_not_excused(self):
        rounds = iter([[80, 90, 100], [10, 20, 90], [1, 1, 1]])
        self.assertEqual(limits.best_round(lambda: next(rounds), 50), [10, 20, 90])
        rounds = iter([[80, 90, 100], [60, 70, 90], [75, 80, 90]])
        self.assertEqual(limits.best_round(lambda: next(rounds), 50, each=3), [60, 70, 90])
        self.assertEqual(limits.best_round(lambda: [], 50), [])
        rounds = iter([[205] * 5, [10] * 40])  # a busy moment at the start, however bad, is no verdict
        self.assertEqual(limits.best_round(lambda: next(rounds), 50), [10] * 40)
        rounds = iter([[205] * 40, [300] * 40, [204] * 40, [10] * 40])
        self.assertEqual(limits.best_round(lambda: next(rounds), 50), [204] * 40)

    def test_every_round_has_its_40_answers_whatever_the_first_of_them_say(self):
        def round_of(answers, kind):
            program = limits.Program.__new__(limits.Program)
            program.turn, said, taken = 0, iter(answers), []
            with mock.patch.multiple(limits.Program, spot=mock.Mock(return_value=0), settle=mock.Mock(), send=mock.Mock(), release=mock.Mock(),
                                     answer=lambda *_: (next(said), 0.1)):
                times = limits.best_round(lambda: taken.append(program.times(kind)[0]) or taken[-1], 50)
            self.assertEqual([len(each) for each in taken], [40] * len(taken))
            return len(taken), statistics.median(times)
        for kind in ("hover", "press", "key"):
            with self.subTest(kind):
                self.assertEqual(round_of(([205] * 15 + [10] * 25) * 3, kind), (1, 10))
                self.assertEqual(round_of([60] * 63 + [10] * 57, kind), (3, 10))  # a busy moment of 63 answers, which leaves the third round whole
                self.assertEqual(round_of([60] * 120, kind), (3, 60))

    def test_too_few_answers_never_make_a_program_too_slow(self):
        def judged(answers):
            program = limits.Program.__new__(limits.Program)
            program.turn, said = 0, iter(answers)
            with mock.patch.multiple(limits.Program, spot=mock.Mock(return_value=0), settle=mock.Mock(), send=mock.Mock(), release=mock.Mock(),
                                     late=lambda _: None, answer=lambda *_: (lambda ms: ms and (ms, 0.1))(next(said))):
                return limits.best_round(lambda: program.times("hover")[0], 50)
        silent = [None] * 119
        for name, answers, whole in (("one slow answer a round", ([60] + silent) * 3, 0), ("a slow round, then silence", [60] * 40 + [None] * 240, 1),
                                     ("two slow rounds, and 39 answers", [60] * 80 + [60] * 39 + [None] * 81, 2)):
            with self.subTest(name), self.assertRaisesRegex(limits.NotMeasured, rf"60.0 ms.* {whole} of 3 rounds have 40 answers"):
                judged(answers)
        self.assertEqual(judged([10] + silent), [10])  # what it answers it answers in time
        self.assertEqual(judged([60] * 40 + [None] * 120 + [10] + silent), [10])
        self.assertEqual(judged([None] * 120), [])

    def test_a_time_above_its_limit_is_no_verdict_on_a_computer_that_is_too_busy(self):
        limits.too_busy([])
        limits.too_busy([1, 10, 90])
        with self.assertRaisesRegex(limits.NotMeasured, "too busy .* waits 10.1 ms"):
            limits.too_busy([1, 10.04, 90])

    def test_a_number_just_above_its_limit_does_not_become_the_limit(self):
        self.assertEqual([limits.up(value) for value in (50, 50.04, 49.91, 0.3)], [50, 50.1, 50, 0.3])

    def test_the_spots_reach_every_field_of_the_window_and_none_is_beside_the_one_before(self):
        program = limits.Program.__new__(limits.Program)
        program.width, program.height = 240, 160
        spots = [program.spot(i) for i in range(97)]
        self.assertEqual(len(set(spots[:96])), 96)
        for a, b in zip(spots, spots[1:]):
            self.assertGreater(abs((a & 0xFFFF) - (b & 0xFFFF)), 40)
        # On a 100%-DPI runner enlarged to 150%, a centered board and toolbar occupy only part of the 12x8 grid.
        program.width, program.height = 649, 864
        enlarged = [program.spot(i) for i in range(96)]
        left = (649 - 399) / 2

        def inside_board(spot):
            x, y = spot & 0xFFFF, spot >> 16
            if 34 <= y < 70 and (6 <= x < 98 or 516 <= x < 556 or 600 <= x < 640):
                return True
            if 76 <= y < 120 and 302.5 <= x < 346.5:
                return True
            return left <= x < left + 399 and 134 <= y < 533

        for start in range(96):
            hits = sum(inside_board(enlarged[(start + step) % 96]) for step in range(120))
            self.assertGreaterEqual(hits, 40, f"start={start} hits={hits}")
        for bx in range(5):
            for by in range(4):
                hits = [bx <= ((spots[i] & 0xFFFF) // 20) < bx + 8 and by <= ((spots[i] >> 16) // 20) < by + 5 for i in range(96)]
                for start in range(96):
                    self.assertGreaterEqual(sum(hits[(start + step) % 96] for step in range(120)), 49)

    def test_a_window_that_windows_does_not_enlarge_is_not_measured(self):
        for call in ("GetWindowRect", "GetDpiForWindow", "SetWindowPos", "GetClientRect"):
            program = limits.Program.__new__(limits.Program)
            program.window, program.w, program.c = 1, mock.MagicMock(), mock.Mock()
            program.w.RECT.return_value = mock.Mock(left=0, top=0, right=480, bottom=320)
            program.user = mock.Mock(**{"GetWindowRect.return_value": 1, "GetDpiForWindow.return_value": 96, "SetWindowPos.return_value": 1,
                                        "GetClientRect.return_value": 1, f"{call}.return_value": 0})
            with self.subTest(call), mock.patch.object(limits.Program, "settle"), self.assertRaises(limits.NotMeasured):
                program.enlarge()

    @unittest.skipIf(os.name == "nt", "a file cannot be called like a share there")
    def test_what_is_started_is_the_copy_and_it_is_told_its_own_path(self):
        made, started = r"\\wsl.localhost\Ubuntu\made\Game.exe", []

        def start(command, **how):
            room, = Path(folder).glob("impossible-limits-*")  # held open as long as it is in use, or another run may sweep it
            self.assertIn(str(room / "in-use"), [os.path.realpath(f"/proc/self/fd/{one}") for one in os.listdir("/proc/self/fd")])
            started.append((command, how["executable"], Path(how["executable"]).read_bytes(), Path(how["env"]["LOCALAPPDATA"]).is_dir()))
            raise limits.NotMeasured("enough")

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tempfile, "tempdir", folder), \
                mock.patch.object(limits, "on_a_share", side_effect=lambda path: path == made), \
                mock.patch.object(limits, "copy", side_effect=lambda source, _: str(shutil.copyfile(source, next(Path(folder).glob("impossible-limits-*")) / "Game.exe"))), \
                mock.patch.object(limits.subprocess, "Popen", start), mock.patch.object(private_desktop, "require_private_job"), \
                mock.patch.object(ctypes, "WinDLL", create=True), mock.patch.object(limits.Program, "now", return_value=0), mock.patch("sys.stderr"):
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(folder)  # a file of that very name stands for the share
            Path(made).write_bytes(b"program")
            self.assertEqual(limits.inside([made, "--open"], None, limits.LIMITS, 600), 2)
            self.assertEqual(os.listdir(folder), [made])
            os.chdir("/")
        (command, image, held, home), = started
        self.assertEqual(command, [made, "--open"])
        self.assertTrue(image.startswith(folder) and image.endswith("Game.exe"), image)
        self.assertEqual(held, b"program")
        self.assertTrue(home)

    def test_what_a_stopped_run_left_is_gone_a_day_later(self):
        with tempfile.TemporaryDirectory() as folder:
            rooms = [Path(folder, f"impossible-limits-{name}") for name in ("mine", "old", "going")] + [Path(folder, "other")]
            for room in rooms:
                room.mkdir()
                (room / "Game.exe").write_bytes(b"program")
                (room / "in-use").touch()
                os.utime(room, (1, 1) if room.name != "impossible-limits-going" else None)
            with mock.patch.object(Path, "unlink", side_effect=PermissionError):  # Windows, while its run has it open
                limits.sweep(rooms[0])
            self.assertTrue(rooms[1].exists())
            limits.sweep(rooms[0])
            self.assertEqual([room.exists() for room in rooms], [True, False, True, True])
            notes = Path(folder, "impossible-limits-results")  # a person's own, whatever its name
            notes.mkdir()
            os.utime(notes, (1, 1))
            limits.sweep(rooms[0])
            self.assertTrue(notes.exists())
            rooms[1].mkdir()
            (rooms[1] / "in-use").touch()
            os.utime(rooms[1], (1, 1))
            (rooms[1] / "Game.exe").write_bytes(b"program")
            os.utime(rooms[1], (1, 1))
            real = Path.unlink

            def held(path, **how):  # Windows still holds the program
                if path.name == "Game.exe":
                    self.assertTrue((rooms[1] / "in-use").exists())  # whoever ends this run now leaves a folder that has its mark
                    raise PermissionError
                real(path, **how)
            with mock.patch.object(Path, "unlink", held), mock.patch("sys.stderr"):
                limits.sweep(rooms[0])
            self.assertEqual(sorted(one.name for one in rooms[1].iterdir()), ["Game.exe", "in-use"])
            os.utime(rooms[1], (1, 1))
            limits.sweep(rooms[0])
            self.assertFalse(rooms[1].exists())

    def test_a_program_on_a_share_is_started_from_a_disk_and_one_on_a_disk_where_it_is(self):
        kernel = mock.Mock(**{"GetDriveTypeW.side_effect": {"C:\\": 3, "Z:\\": 4}.get})
        links = {r"C:\linked\near": r"\\server\temp\near", r"C:\linked\far": r"\\?\UNC\server\temp\near"}
        with mock.patch("ctypes.windll", mock.Mock(kernel32=kernel), create=True), \
                mock.patch.object(limits.os.path, "realpath", side_effect=lambda path: links.get(path, path)), \
                mock.patch.object(limits, "copy", side_effect=lambda source, to: to) as copied, \
                mock.patch.multiple(limits.os.path, join=lambda *parts: "\\".join(parts), basename=lambda path: path.rsplit("\\", 1)[1]):
            self.assertFalse(limits.on_a_share(r"C:\built\x.exe"))
            for source in (r"\\wsl.localhost\Ubuntu\home\x.exe", r"Z:\built\x.exe"):
                self.assertTrue(limits.on_a_share(source))
                self.assertEqual(limits.on_a_disk(source, r"C:\near"), r"C:\near\x.exe")
                for near in (r"\\server\temp\near", r"Z:\near", r"C:\linked\near", r"C:\linked\far", r"\\?\Z:\near"):
                    with self.subTest(source=source, near=near), self.assertRaisesRegex(limits.NotMeasured, "both on a network share"):
                        limits.on_a_disk(source, near)
            self.assertEqual(copied.call_count, 2)
            self.assertFalse(limits.on_a_share(r"\\?\C:\near"))

    def test_a_copy_of_a_program_that_can_only_be_read_can_be_taken_away(self):
        with tempfile.TemporaryDirectory() as at, tempfile.TemporaryDirectory() as near:
            program = Path(at) / "x.exe"
            program.write_bytes(b"MZ")
            program.chmod(0o444)
            with mock.patch.object(limits, "on_a_share", side_effect=lambda path: Path(path) == program):
                copied = limits.on_a_disk(program, near)
            self.assertEqual(Path(copied).read_bytes(), b"MZ")
            self.assertTrue(os.access(copied, os.W_OK) and Path(copied).stat().st_mode & 0o200)
            program.chmod(0o644)

    def test_each_start_has_user_folders_of_its_own_and_none_of_them_stays(self):
        homes, times = [], iter((900, 900, 100))

        def started(command, home, image):
            self.assertEqual(list(Path(home).iterdir()), [])
            (Path(home) / "cache").write_text("warm")
            homes.append(Path(home))
            return mock.Mock(waits=[], **{"open.side_effect": lambda: next(times), "first_memory.side_effect": limits.NotMeasured("enough")})
        with mock.patch("private_desktop.require_private_job"), mock.patch("ctypes.WinDLL", create=True), mock.patch.object(limits, "on_a_share", return_value=False), \
                mock.patch.object(limits, "Program", side_effect=started), mock.patch.object(limits.time, "sleep"), mock.patch("sys.stderr"):
            self.assertEqual(limits.inside([str(ROOT / "README.md")], "time", limits.LIMITS, 600), 2)
        self.assertEqual(len(set(homes)), 3)
        self.assertEqual([home for home in homes if home.exists()], [])

    def test_a_program_that_does_not_end_keeps_no_folder(self):
        program, homes = mock.Mock(waits=[], **{"open.side_effect": limits.NotMeasured("enough"), "close.side_effect": subprocess.TimeoutExpired("x", 10)}), []
        with mock.patch("private_desktop.require_private_job"), mock.patch("ctypes.WinDLL", create=True), mock.patch.object(limits, "on_a_share", return_value=False), \
                mock.patch.object(limits, "Program", side_effect=lambda command, home, image: homes.append(Path(home)) or program), mock.patch("sys.stderr"), \
                self.assertRaises(subprocess.TimeoutExpired):
            limits.inside([str(ROOT / "README.md")], "time", limits.LIMITS, 600)
        self.assertFalse(homes[0].parent.exists())

    def test_a_copy_that_does_not_end_is_given_up_in_time_and_leaves_no_folder(self):
        hangs = "import sys, time; held = open(sys.argv[2], 'wb'); held.write(b'MZ'); held.flush(); time.sleep(20)"
        folder = Path(tempfile.mkdtemp())
        target, held = folder / "x", []

        over = threading.Event()

        def runs_out():
            while not over.wait(0.01):
                if target.exists() and target.stat().st_size:
                    held.append(True)
                    return _thread.interrupt_main()
        # A shell that starts a job in its background has it ignore the interrupt, and this one is needed.
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        with mock.patch.object(limits, "COPY", hangs):
            waiting = threading.Thread(target=runs_out, daemon=True)
            waiting.start()
            try:
                with self.assertRaises(KeyboardInterrupt):
                    limits.copy(ROOT / "README.md", target)
            finally:
                over.set()
                waiting.join()
        self.assertEqual(held, [True])
        limits.take_away(folder)
        self.assertFalse(folder.exists())

    def test_a_copy_takes_no_module_from_the_folder_where_the_tool_was_started(self):
        with tempfile.TemporaryDirectory() as at:
            (Path(at) / "shutil.py").write_text("raise SystemExit('the wrong one')")
            with contextlib.chdir(at):
                limits.copy(ROOT / "README.md", Path(at) / "x")
            self.assertEqual((Path(at) / "x").read_bytes(), (ROOT / "README.md").read_bytes())

    def test_a_copy_that_fails_says_why(self):
        with tempfile.TemporaryDirectory() as at, self.assertRaisesRegex(limits.NotMeasured, "FileNotFoundError"):
            limits.copy(Path(at) / "none", Path(at) / "x")
        with mock.patch.object(limits, "COPY", "import sys; sys.exit('much ' * 40000 + 'to say')"), self.assertRaisesRegex(limits.NotMeasured, "to say"):
            limits.copy("a", "b")  # more than a pipe holds

    def test_what_stays_behind_is_said_with_the_numbers_too(self):
        done = limits.subprocess.CompletedProcess("x", 0, 'RESULT {"a": 1}\n', "x stays: another program holds a file in it\n")
        with mock.patch("private_desktop.run", return_value=done), mock.patch("private_desktop.find_windows_python", return_value=["python"]), \
                mock.patch("private_desktop._wsl_to_win", side_effect=str), mock.patch("sys.stderr") as said:
            self.assertEqual(limits.measure(ROOT / "README.md"), {"a": 1})
        self.assertIn("stays", said.write.call_args_list[0].args[0])

    def test_a_folder_that_another_program_holds_is_taken_away_when_it_lets_go(self):
        with tempfile.TemporaryDirectory() as at, mock.patch.object(limits.time, "sleep"), mock.patch("sys.stderr") as said:
            folder, real, tries = Path(at) / "x", limits.shutil.rmtree, []
            folder.mkdir()
            with mock.patch.object(limits.shutil, "rmtree", side_effect=lambda where, **_: tries.append(where) or (len(tries) > 3 and real(where))):
                limits.take_away(folder)
            self.assertEqual((len(tries), folder.exists(), said.write.call_count), (4, False, 0))
            folder.mkdir()
            with mock.patch.object(limits.shutil, "rmtree"):
                limits.take_away(folder)
            self.assertIn("stays", said.write.call_args_list[0].args[0])  # and never without a word

    def test_a_program_without_a_result_is_never_a_pass(self):
        for done in (subprocess.CompletedProcess([], 2, "", "x.exe: the program has not answered for 5 s"), subprocess.CompletedProcess([], 0, "", "")):
            with mock.patch("private_desktop.run", return_value=done), mock.patch("private_desktop.find_windows_python", return_value=["python"]), \
                    mock.patch("private_desktop._wsl_to_win", str), self.assertRaises(limits.NotMeasured):
                limits.measure(FIXTURE)


class VerdictTime(unittest.TestCase):
    alone = "it measures how soon a program is ended"

    def test_time_that_runs_out_while_a_program_starts_still_ends_it(self):
        def wait():
            for _ in range(500):
                time.sleep(0.01)
        program = mock.Mock(waits=[], **{"open.side_effect": wait})
        begun = time.monotonic()

        def started(command, home, image):
            end = time.monotonic() + 1  # the time runs out in here
            while time.monotonic() < end:
                time.sleep(0.01)
            return program
        with mock.patch("private_desktop.require_private_job"), mock.patch("ctypes.WinDLL", create=True), mock.patch.object(limits, "on_a_share", return_value=False), \
                mock.patch.object(limits, "Program", side_effect=started), mock.patch("sys.stderr"):
            self.assertEqual(limits.inside([str(ROOT / "README.md")], "time", limits.LIMITS, 0.2), 2)
        program.close.assert_called_once_with()
        self.assertLess(time.monotonic() - begun, 4)


@unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built fixture and Windows")
class RealWindow(unittest.TestCase):
    alone = "it measures that a window answers fast"

    def test_time_from_input_to_picture(self):
        plain = limits.measure(FIXTURE, only="time")
        self.assertEqual(words(plain, TIMES), [], plain)
        for kind in ("hover", "press", "key"):
            self.assertGreaterEqual(plain[f"{kind}_answers"], limits.EACH, plain)

    def test_time_of_a_clock_is_not_the_time_of_an_input(self):
        found = limits.measure(FIXTURE, ["--clock"], only="time")
        self.assertEqual(words(found, ("hover_ms", "press_ms", "key_ms")), [], found)

    def test_time_of_a_kind_of_input_that_is_not_answered_is_said(self):
        start = time.monotonic()
        still = limits.measure(FIXTURE, ["--still"], only="time")
        self.assertLess(time.monotonic() - start, 60)  # 2 s for each kind, and the start
        self.assertEqual([still[f"{kind}_answers"] for kind in ("hover", "press", "key")], [0, 0, 0], still)

    def test_time_is_measured_without_the_settings_of_a_person_and_nothing_stays_where_the_tool_was_started(self):
        with tempfile.TemporaryDirectory(dir=BUILD) as at:
            found = private_desktop.run([sys.executable, "-B", ROOT / "tools/program_limits.py", FIXTURE, "--only", "time", "--", "--write"], cwd=at,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
            self.assertEqual(found.returncode, 0, found.stderr)
            self.assertEqual(list(Path(at).iterdir()), [])
        written = FIXTURE.with_name("input-time.txt")
        self.addCleanup(written.unlink)
        settings, started = written.read_text(encoding="utf-16-le").splitlines()
        self.assertRegex(settings, r"\\impossible-limits-[^\\]+\\[^\\]+$")
        # Built in WSL the fixture mostly stands on a share, and the time to load it from there is not the program's.
        built = str(FIXTURE) if os.name == "nt" else private_desktop._wsl_to_win(FIXTURE)
        share = windows("import ctypes, os, re, sys; at = re.sub(r'^\\\\\\\\[?]\\\\(?=.:)', '', os.path.realpath(sys.argv[1])); "
                        "print(at[0] == chr(92) or ctypes.windll.kernel32.GetDriveTypeW(at[:3]) == 4)", built)
        if share == "True":
            self.assertRegex(started, r"\\impossible-limits-[^\\]+\\test-input-time\.exe$")
        else:
            self.assertEqual(started.lower(), built.lower())
        self.assertNotEqual(started.rpartition("\\")[0], settings)  # the user folders stay empty

    def test_time_that_runs_out_leaves_no_folder_behind(self):
        temporary = windows("import tempfile; print(tempfile.mkdtemp())")
        self.addCleanup(windows, "import shutil, sys; shutil.rmtree(sys.argv[1])", temporary)
        with mock.patch.dict(os.environ, TMPDIR=temporary, TEMP=temporary, TMP=temporary, WSLENV=":".join(filter(None, (os.environ.get("WSLENV"), "TMPDIR", "TEMP", "TMP")))), \
                self.assertRaisesRegex(limits.NotMeasured, "no end within 8 s"):
            limits.measure(FIXTURE, ["--start-wait", "60000"], only="time", timeout=8)
        self.assertEqual(windows("import os, sys; print([name for name in os.listdir(sys.argv[1]) if name.startswith('impossible-limits-')])", temporary), "[]")

    def test_a_start_that_nothing_interrupts_is_ended_and_leaves_no_folder_behind(self):
        with tempfile.TemporaryDirectory(dir=BUILD) as at:  # a call into a share that does not answer comes back to nobody
            hangs, folder = Path(at) / "program_limits.py", str(ROOT / "tools") if os.name == "nt" else private_desktop._wsl_to_win(ROOT / "tools")
            hangs.write_text(f'''import ctypes, sys
sys.path.insert(0, {folder!r})
import program_limits
program_limits.Program = lambda *_, **__: ctypes.windll.kernel32.Sleep(120000)
sys.exit(program_limits.main())
''', encoding="utf-8")
            temporary = windows("import tempfile; print(tempfile.mkdtemp())")
            self.addCleanup(windows, "import shutil, sys; shutil.rmtree(sys.argv[1])", temporary)
            with mock.patch.dict(os.environ, TMPDIR=temporary, TEMP=temporary, TMP=temporary, WSLENV=":".join(filter(None, (os.environ.get("WSLENV"), "TMPDIR", "TEMP", "TMP")))), \
                    mock.patch.object(limits, "__file__", str(hangs)), mock.patch.object(limits, "LONGER", 6), self.assertRaisesRegex(limits.NotMeasured, "no end within 2 s"):
                limits.measure(FIXTURE, only="time", timeout=2)
            self.assertEqual(windows("import os, sys; print([name for name in os.listdir(sys.argv[1]) if name.startswith('impossible-limits-')])", temporary), "[]")

    def test_time_does_not_blur_the_share_of_the_window_that_one_hover_draws(self):
        busy = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(6)]
        try:
            loaded = limits.measure(FIXTURE, only="time")
            whole = limits.measure(FIXTURE, ["--full"], only="time")
            slow = limits.measure(FIXTURE, ["--wait", "60"], only="time")
        finally:
            for child in busy:
                child.kill()
                child.wait(10)
        self.assertEqual(words(loaded, TIMES), [], loaded)
        self.assertEqual(len(words(slow, ("hover_ms", "press_ms", "key_ms"))), 3, slow)
        self.assertLess(loaded["hover_share"], 0.6, loaded)
        self.assertGreaterEqual(whole["hover_share"], 1.0, whole)


ENDS = (("--hang", "has not answered for 5 s"), ("--end", "ended with 7"))  # how a program stops to answer, and what is said of it


@unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built fixture and Windows")
class LateWindow(unittest.TestCase):
    """Each wait that a window has in it is found, and a window that never answers is no pass."""
    alone = "it measures how long a window takes to answer"

    def test_time_of_each_planted_wait_is_measured_whole(self):
        # --defer answers at once and draws long after; with 1500 each new input would put the picture off again. Ten answers for
        # each input say so as well as forty.
        faults = (("--wait", 60), ("--event-wait", 60), ("--defer", 200), ("--defer", 1500))
        for (fault, wait), times in zip(faults, one_by_one(([fault, str(wait)] for fault, wait in faults), each=10)):
            with self.subTest(fault, wait=wait):
                for name in ("hover_ms", "press_ms", "key_ms"):
                    self.assertGreaterEqual(times[name], wait - TICK, times)
                self.assertEqual(len(words(times, ("hover_ms", "press_ms", "key_ms"))), 3, times)

    def test_time_of_each_planted_wait_before_the_first_picture_is_measured_whole(self):
        for fault, times in zip(("--start-wait", "--first-wait"), one_by_one((["--start-wait", "600"], ["--first-wait", "600"]))):
            with self.subTest(fault):
                self.assertGreaterEqual(times["first_picture_ms"], 600, times)
                self.assertIn("first picture", words(times, TIMES)[-1])

    def test_time_ignores_pictures_that_no_input_asked_for(self):
        found = limits.measure(FIXTURE, ["--timer", "--event-wait", "60"], only="time")
        for name in ("hover_ms", "press_ms", "key_ms"):
            self.assertGreaterEqual(found[name], 60, found)
        self.assertEqual(len(words(found, ("hover_ms", "press_ms", "key_ms"))), 3, found)
        # A picture of its own may come before the late answer to an input, but such a window never rests, and fails for that.
        self.assertIn("it draws without end while nothing happens", " ".join(limits.judge(limits.measure(FIXTURE, ["--timer", "--defer", "200"], only="resources"),
                                                                                       {**limits.LIMITS, "idle_ms": 100000})))

    def test_time_without_a_first_picture_is_never_a_pass(self):
        with self.assertRaisesRegex(limits.NotMeasured, "within 30 s"):
            limits.measure(FIXTURE, ["--start-wait", "60000"], only="time")

    def test_time_of_a_program_that_hangs_or_ends_is_never_a_pass(self):
        for fault, said in ENDS:
            with self.subTest(fault), self.assertRaisesRegex(limits.NotMeasured, said):
                limits.measure(FIXTURE, [fault, "10"], only="time")


@unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built fixture and Windows")
class LosingWindow(unittest.TestCase):
    """What a window keeps or works for is found whatever else runs: cycles, memory and counts are of one process."""

    def test_resources_of_the_plain_window_stay_and_each_planted_loss_is_found_alone(self):
        names = [name for name in limits.LIMITS if name not in TIMES]
        plain = limits.measure(FIXTURE, only="resources")
        self.assertEqual(words(plain, names), [], plain)
        self.assertEqual(plain["file_kb"], -(-FIXTURE.stat().st_size // 1024))
        self.assertGreater(plain["private_kb"], 100)
        self.assertEqual(plain["own_idle_ms"], 0, plain)  # none, not little: what is left of idle_ms is Windows' own
        faults = (("--timer", "idle_ms", 0), ("--work", "idle_ms", 0), ("--lose-memory", "memory_growth_kb", 3600),
                  ("--lose-handle", "handle_growth", 900), ("--lose-bitmap", "gdi_growth", 900),
                  ("--lose-window", "user_growth", 900), ("--late", "handle_growth", 400), ("--stop", "handle_growth", 0),
                  ("--fill", "memory_growth_kb", 528))
        for (fault, name, each), found in zip(faults, together([fault] for fault, _, _ in faults)):
            with self.subTest(fault):
                said = ["it draws without end while nothing happens" if line.startswith("it draws") else line.split(":")[0] for line in words(found, names)]
                self.assertEqual(said, [limits.SAID[name]], found)
                if each:  # one for each action from 101 to 1,000, and from 601 on for --late
                    # A heap gives out the room that it already has before it asks Windows for more: 80 KB of it on one computer of GitHub.
                    self.assertAlmostEqual(found[name], each, delta=max(each * 0.05, 128 if name == "memory_growth_kb" else 0), msg=found)

    def test_resources_a_little_work_while_nothing_happens_is_seen_below_the_limit_too(self):
        for how in ("--murmur", "--brief"):  # 1 ms in each of the 10 seconds, by one thread or by one after the other that ends
            found = limits.measure(FIXTURE, [how], only="resources")
            with self.subTest(how):
                self.assertGreater(found["own_idle_ms"], 5, found)
                self.assertLess(found["own_idle_ms"], 30, found)

    def test_resources_private_memory_after_the_first_picture_is_what_windows_says(self):
        # The number of the result, taken as the tool takes it, between two readings of PowerShell that are the same.
        code = ("import subprocess, sys; sys.path.insert(0, sys.argv[1]); import program_limits as limits, private_desktop\n"
                "private_desktop.require_private_job(); program = limits.Program(sys.argv[2:]); program.open()\n"
                "def windows(): return subprocess.run(['powershell', '-NoProfile', '-Command', f'(Get-Process -Id {program.child.pid}).PrivateMemorySize64'], "
                "capture_output=True, text=True, timeout=60).stdout.strip()\n"
                "for _ in range(20):\n"
                "    before, mine, after = windows(), program.first_memory(), windows()\n"
                "    if before == after: break\n"
                "program.close(); print('SAID', before, mine, after)")
        name = str if os.name == "nt" else private_desktop._wsl_to_win
        python = [sys.executable] if os.name == "nt" else private_desktop.find_windows_python()
        done = private_desktop.run([*python, "-B", "-c", code, name(ROOT / "tools"), name(FIXTURE)], capture_output=True, text=True, timeout=300, force_private=True)
        said = [line.split()[1:] for line in done.stdout.splitlines() if line.startswith("SAID ")]
        self.assertTrue(said and len(said[0]) == 3, done.stdout[-500:] + done.stderr[-1500:])
        before, mine, after = map(int, said[0])
        self.assertEqual(before, after)
        self.assertEqual(mine, -(-before // 1024))

    def test_resources_kept_only_at_the_start_pass_and_do_not_change_the_memory_of_the_first_picture(self):
        warm, plain = together((["--warm"], []))
        self.assertEqual(words(warm, [name for name in limits.LIMITS if name not in TIMES]), [], warm)
        self.assertLess(abs(warm["private_kb"] - plain["private_kb"]), 1000, (warm, plain))  # it keeps 2,000 KB from its first 50 keys, and two starts of one program differ by up to 180

    def test_resources_a_painter_that_asks_for_another_size_in_each_picture_keeps_no_memory(self):
        # The heap of Windows opens a store for each size it meets often: 1.3 MB in the first 2,800 actions of hello-window. Which span
        # opens one is chance, so the spans after the first are taken together: 280 KB each time, and a painter that loses goes on.
        found = limits.measure(FIXTURE, ["--paint"], only="resources", whole=True)  # it may fill its few sizes once, with 20 blocks of each
        self.assertLess(sum(max(0, kept) for kept in found["memory_of_spans_kb"][1:]), 512, found)  # what one gives back hides nothing
        found = limits.measure(BUILD / "hello-window.exe", only="resources", whole=True)
        self.assertEqual(len(found["memory_of_spans_kb"]), limits.SPANS, found)
        self.assertLess(max(found["memory_of_spans_kb"]), 256, found)  # each by itself: the least of them hides one that brings a megabyte

    def test_resources_of_a_program_that_hangs_or_ends_are_never_a_pass(self):
        for fault, said in ENDS:
            for key in ("10", "1000"):
                with self.subTest(fault, key=key), self.assertRaisesRegex(limits.NotMeasured, said):
                    limits.measure(FIXTURE, [fault, key], only="resources")


@unittest.skipUnless(os.name == "nt", "calls Windows")
class Refusals(unittest.TestCase):
    def test_resources_that_windows_does_not_give_are_not_zero(self):
        # Windows counts window objects only for a process that has asked it for messages, as every program with a window does.
        program = limits.Program([sys.executable, "-c", "import ctypes, time; ctypes.windll.user32.PeekMessageW(ctypes.byref((ctypes.c_byte * 64)()), None, 0, 0, 0); time.sleep(600)"])
        self.addCleanup(program.close)
        end = time.monotonic() + 60
        while time.monotonic() < end:  # until it has asked
            try:
                program.uses()
                break
            except limits.NotMeasured:
                time.sleep(0.05)
        for _ in range(20):  # PowerShell reads the same numbers its own way; the program is asleep
            private, handles = program.uses()[:2]
            seen = private_desktop.run(["powershell", "-NoProfile", "-Command", f"$p = Get-Process -Id {program.child.pid}; $p.PrivateMemorySize64; $p.HandleCount"],
                                  capture_output=True, text=True, timeout=300).stdout.split()
            if [str(private), str(handles)] == seen:
                break
        self.assertEqual([str(private), str(handles)], seen)
        real, program.handle = program.handle, program.w.HANDLE(0)
        for read in (program.uses, program.cycles):
            with self.assertRaises(limits.NotMeasured):
                read()
        program.handle = real
        for library, call, read in ((program.kernel, "GetProcessHandleCount", program.uses), (program.user, "GetGuiResources", program.uses),
                                    (program.kernel, "K32GetProcessMemoryInfo", program.uses), (program.kernel, "QueryThreadCycleTime", program.cycles_per_ms)):
            def refuse(*_):
                program.c.set_last_error(5)
                return 0
            with self.subTest(call), mock.patch.object(library, call, refuse), self.assertRaises(limits.NotMeasured):
                read()
        self.assertGreater(program.cycles(), 0)


if __name__ == "__main__":
    unittest.main()
