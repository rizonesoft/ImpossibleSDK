"""tools/program_limits.py finds a program that is slow, that works while nothing happens, or that keeps what it uses."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import program_limits as limits  # noqa: E402

HOST = "windows" if os.name == "nt" else "linux"
FIXTURE = ROOT / "build" / HOST / "test" / "test-input-time.exe"
TIMES = ("hover_ms", "press_ms", "key_ms", "first_picture_ms")


def only(names):
    return {name: limits.LIMITS[name] for name in names}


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


@unittest.skipUnless(FIXTURE.exists(), "needs the built fixture")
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
        for fault, name in (("--timer", "idle_ms"), ("--lose-memory", "memory_growth_kb"), ("--lose-handle", "handle_growth"), ("--lose-bitmap", "gdi_growth"),
                            ("--lose-window", "user_growth"), ("--work", "idle_ms"), ("--late", "handle_growth")):
            with self.subTest(fault):
                found = limits.measure(FIXTURE, [fault], only="resources")
                self.assertEqual([line.split(":")[0] for line in words(found, names)], [limits.SAID[name]], found)

    def test_resources_kept_only_at_the_start_pass_and_do_not_change_the_memory_of_the_first_picture(self):
        warm = limits.measure(FIXTURE, ["--warm"], only="resources")
        self.assertEqual(words(warm, [name for name in limits.LIMITS if name not in TIMES]), [], warm)

    def test_resources_and_time_of_a_program_that_hangs_or_ends_are_never_a_pass(self):
        for fault, said in (("--hang", "has not answered for 5 s"), ("--end", "ended with 7")):
            for part in ("time", "resources"):
                with self.subTest(fault, part=part), self.assertRaisesRegex(limits.NotMeasured, said):
                    limits.measure(FIXTURE, [fault], only=part)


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
        self.assertGreater(program.cycles(), 0)


if __name__ == "__main__":
    unittest.main()
