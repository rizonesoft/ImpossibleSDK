"""tools/program_limits.py finds a program that is slow, that works while nothing happens, or that keeps what it uses."""
import concurrent.futures
import os
import subprocess
import sys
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
TIMES = ("hover_ms", "press_ms", "key_ms", "first_picture_ms")


def only(names):
    return {name: limits.LIMITS[name] for name in names}


def together(arguments):
    """The resources of some windows, four at a time: cycles, memory and counts are of one process, whatever else runs."""
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return list(pool.map(lambda each: limits.measure(FIXTURE, each, only="resources"), arguments))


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

    def test_what_a_program_uses_counts_only_while_it_still_answers(self):
        program = limits.Program.__new__(limits.Program)
        with mock.patch.object(limits.Program, "uses", return_value=(1, 2, 3, 4)), \
                mock.patch.object(limits.Program, "frames", side_effect=limits.NotMeasured("the program has not answered for 5 s")), \
                self.assertRaises(limits.NotMeasured):
            program.sample()

    def test_growth_that_stops_is_no_loss_and_growth_that_goes_on_is(self):
        kb = 1024
        for memory, kept, asked in (([0, 100 * kb], 100, 1), ([0, 900 * kb, 950 * kb], 50, 2), ([0, 900 * kb, 1800 * kb, 2600 * kb], 800, 3)):
            program = mock.Mock(sample=mock.Mock(side_effect=[(size, 5, 6, 7) for size in memory]))
            self.assertEqual(limits.growth(program, limits.LIMITS), {"memory_growth_kb": kept, "handle_growth": 0, "gdi_growth": 0, "user_growth": 0})
            self.assertEqual(program.act.call_args_list, [mock.call(900)] * asked)

    @unittest.skipUnless(RUNS_WINDOWS, "starts a Windows program")
    def test_the_inner_part_refuses_to_start_a_program_on_the_desktop_of_a_person(self):
        python = [sys.executable] if os.name == "nt" else private_desktop.find_windows_python()
        name = str if os.name == "nt" else private_desktop._wsl_to_win
        clean = {key: value for key, value in os.environ.items() if not key.startswith("IMPOSSIBLE_PRIVATE_DESKTOP")}
        done = subprocess.run([*python, "-B", name(ROOT / "tools/program_limits.py"), "--inside", "no-such-program.exe", "--limits", "{}"],
                              env=clean, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("a verified private Windows desktop is required", done.stderr)

    def test_a_busy_moment_is_measured_again_and_a_slow_program_is_not_excused(self):
        rounds = iter([[80, 90, 100], [10, 20, 90], [1, 1, 1]])
        self.assertEqual(limits.best_round(lambda: next(rounds), 50), [10, 20, 90])
        rounds = iter([[80, 90, 100], [60, 70, 90], [75, 80, 90]])
        self.assertEqual(limits.best_round(lambda: next(rounds), 50), [60, 70, 90])

    def test_a_program_without_a_result_is_never_a_pass(self):
        for done in (subprocess.CompletedProcess([], 2, "", "x.exe: the program has not answered for 5 s"), subprocess.CompletedProcess([], 0, "", "")):
            with mock.patch("private_desktop.run", return_value=done), mock.patch("private_desktop.find_windows_python", return_value=["python"]), \
                    self.assertRaises(limits.NotMeasured):
                limits.measure(FIXTURE)


@unittest.skipUnless(FIXTURE.exists() and RUNS_WINDOWS, "needs the built fixture and Windows")
class RealWindow(unittest.TestCase):
    def test_time_from_input_to_picture(self):
        plain = limits.measure(FIXTURE, only="time")
        self.assertEqual(words(plain, TIMES), [], plain)
        for kind in ("hover", "press", "key"):
            self.assertGreaterEqual(plain[f"{kind}_answers"], limits.EACH, plain)
        slow = limits.measure(FIXTURE, ["--wait", "60"], only="time")
        for name in ("hover_ms", "press_ms", "key_ms"):
            self.assertGreaterEqual(slow[name], 60, slow)
        self.assertEqual(len(words(slow, ("hover_ms", "press_ms", "key_ms"))), 3, slow)
        late = limits.measure(FIXTURE, ["--event-wait", "60"], only="time")
        self.assertEqual(len(words(late, ("hover_ms", "press_ms", "key_ms"))), 3, late)
        later = limits.measure(FIXTURE, ["--defer", "200"], only="time")  # it answers at once, and draws long after
        self.assertEqual(len(words(later, ("hover_ms", "press_ms", "key_ms"))), 3, later)
        for fault in ("--start-wait", "--first-wait"):
            with self.subTest(fault):
                self.assertIn("first picture", words(limits.measure(FIXTURE, [fault, "600"], only="time"), TIMES)[-1])

    def test_time_ignores_pictures_that_no_input_asked_for(self):
        found = limits.measure(FIXTURE, ["--timer", "--event-wait", "60"], only="time")
        self.assertEqual(len(words(found, ("hover_ms", "press_ms", "key_ms"))), 3, found)

    def test_time_of_a_kind_of_input_that_is_not_answered_is_said(self):
        still = limits.measure(FIXTURE, ["--still"], only="time")
        self.assertEqual([still[f"{kind}_answers"] for kind in ("hover", "press", "key")], [0, 0, 0], still)

    def test_time_without_a_first_picture_is_never_a_pass(self):
        with self.assertRaisesRegex(limits.NotMeasured, "within 30 s"):
            limits.measure(FIXTURE, ["--start-wait", "60000"], only="time")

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

    def test_resources_of_the_plain_window_stay_and_each_planted_loss_is_found_alone(self):
        names = [name for name in limits.LIMITS if name not in TIMES]
        plain = limits.measure(FIXTURE, only="resources")
        self.assertEqual(words(plain, names), [], plain)
        self.assertEqual(plain["file_kb"], -(-FIXTURE.stat().st_size // 1024))
        self.assertGreater(plain["private_kb"], 100)
        faults = (("--timer", "idle_ms", 0), ("--work", "idle_ms", 0), ("--lose-memory", "memory_growth_kb", 3600),
                  ("--lose-handle", "handle_growth", 900), ("--lose-bitmap", "gdi_growth", 900),
                  ("--lose-window", "user_growth", 900), ("--late", "handle_growth", 400))
        for (fault, name, each), found in zip(faults, together([fault] for fault, _, _ in faults)):
            with self.subTest(fault):
                said = ["it draws without end while nothing happens" if line.startswith("it draws") else line.split(":")[0] for line in words(found, names)]
                self.assertEqual(said, [limits.SAID[name]], found)
                if each:  # one for each action from 101 to 1,000, and from 601 on for --late
                    self.assertAlmostEqual(found[name], each, delta=each * 0.05, msg=found)

    def test_resources_kept_only_at_the_start_pass_and_do_not_change_the_memory_of_the_first_picture(self):
        warm, plain = together((["--warm"], []))
        self.assertEqual(words(warm, [name for name in limits.LIMITS if name not in TIMES]), [], warm)
        self.assertLess(abs(warm["private_kb"] - plain["private_kb"]), 150, (warm, plain))  # it keeps 200 KB from its first 50 keys

    def test_resources_and_time_of_a_program_that_hangs_or_ends_are_never_a_pass(self):
        for fault, said in (("--hang", "has not answered for 5 s"), ("--end", "ended with 7")):
            for part, key in (("time", "10"), ("resources", "10"), ("resources", "1000")):
                with self.subTest(fault, part=part, key=key), self.assertRaisesRegex(limits.NotMeasured, said):
                    limits.measure(FIXTURE, [fault, key], only=part)


@unittest.skipUnless(os.name == "nt", "calls Windows")
class Refusals(unittest.TestCase):
    def test_resources_that_windows_does_not_give_are_not_zero(self):
        program = limits.Program([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(program.close)
        self.assertGreater(program.uses()[0], 0)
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
