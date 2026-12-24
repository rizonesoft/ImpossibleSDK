"""tools/run_tests.py runs every test once, side by side where it may, and says so when one did not run."""
import ast
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build as sdk_build  # noqa: E402
import run_tests  # noqa: E402

HANG = 300  # seconds for a tool or a program that answers a test

NOTE = """
import json, os, sys, time, unittest
from pathlib import Path
def note(name, seconds):
    began = time.time()
    time.sleep(seconds)
    Path(name + ".note").write_text(json.dumps([began, time.time()]))
"""


def short_limits(source):
    """Lines that give a tool or a program less than HANG seconds, where to run out of time is not what is tested."""
    tree, expected = ast.parse(source), set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.With) and any("Raises" in ast.unparse(item) for item in node.items) or
                isinstance(node, ast.Try) and any(h.type and "TimeoutExpired" in ast.unparse(h.type) for h in node.handlers)):
            expected |= {id(inner) for inner in ast.walk(node)}
    return [word.value.lineno for call in ast.walk(tree)
            if isinstance(call, ast.Call) and id(call) not in expected and ast.unparse(call.func) in ("subprocess.run", "private_desktop.run")
            for word in call.keywords if word.arg == "timeout" and isinstance(word.value, ast.Constant) and word.value.value < HANG]


class Limits(unittest.TestCase):
    ALONE = {"test_live.py", "test_ci_input.py"}  # nothing runs beside them

    def test_a_limit_that_is_meant_for_a_hang_does_not_meet_a_busy_machine(self):
        # 30 and 60 s ended good tests in three Builds, each time somewhere else.
        found = [f"{path.name}:{line}" for path in sorted((ROOT / "tests").glob("test_*.py")) if path.name not in self.ALONE
                 for line in short_limits(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], f"write timeout={HANG}: other classes run beside this one")

    def test_a_limit_that_is_the_subject_of_a_test_may_be_short(self):
        self.assertEqual(short_limits("subprocess.run(x, timeout=30)\nprivate_desktop.run(x, timeout=300)\n"), [1])
        self.assertEqual(short_limits("with self.assertRaises(subprocess.TimeoutExpired):\n    subprocess.run(x, timeout=3)\n"), [])
        self.assertEqual(short_limits("try:\n    subprocess.run(x, timeout=3)\nexcept subprocess.TimeoutExpired:\n    pass\n"), [])


class Runner(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.at = Path(self.folder.name)

    def module(self, name, text):
        (self.at / f"{name}.py").write_text(NOTE + textwrap.dedent(text), encoding="utf-8")

    def run_all(self, *modules, most=2, took=None):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            good = run_tests.run(self.at, list(modules), most=most, took=took or {})
        return good, said.getvalue()

    def when(self):
        return {path.stem: json.loads(path.read_text()) for path in self.at.glob("*.note")}

    def test_parts_go_side_by_side_except_those_that_must_not(self):
        for name in ("test_one", "test_two", "test_three"):
            self.module(name, f"""
                class T(unittest.TestCase):
                    def test_it(self): note("{name}", 1.5)
                class Shares(unittest.TestCase):
                    apart = "the build folder"
                    def test_it(self): note("{name}-shares", 0.5)
                class Alone(unittest.TestCase):
                    alone = "it measures time"
                    def test_it(self): note("{name}-alone", 0.3)
            """)
        good, said = self.run_all("test_one", "test_two", "test_three")
        self.assertTrue(good, said)
        found = self.when()
        self.assertEqual(len(found), 9)

        def together(one, other):
            return found[one][0] < found[other][1] and found[other][0] < found[one][1]

        names = sorted(found)
        pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if together(a, b)]
        self.assertTrue(pairs, "nothing ran side by side")
        self.assertEqual([pair for pair in pairs if any("alone" in name for name in pair)], [])
        self.assertEqual([pair for pair in pairs if all("shares" in name for name in pair)], [])
        for name in names:  # never more than two at a time
            self.assertLessEqual(sum(found[other][0] <= found[name][0] < found[other][1] for other in names), 2)
        self.assertGreaterEqual(min(found[name][0] for name in names if "alone" in name), max(found[name][1] for name in names if "alone" not in name))

    def test_the_short_ones_start_first_and_then_the_longest(self):
        rows = [[f"test_x.{name}", [name], None, None] for name in ("Long", "Longer", "Quick", "New")] + [["test_y.Alone", ["a"], "time", None], ["test_z.T", ["z"], None, None]]
        took = {"test_x.Long": 60, "test_x.Longer": 90, "test_x.Quick": 5, "test_y.Alone": 1, "test_z.T": 19}
        self.assertEqual([part.names for part in run_tests.parts(rows, took)],
                         [["test_x.Quick", "test_x.New"], ["test_z.T"], ["test_x.Longer"], ["test_x.Long"], ["test_y.Alone"]])

    def test_one_that_fails_does_not_load_or_ends_early_fails_the_run_and_all_it_wrote_is_shown(self):
        self.module("test_good", """
            class T(unittest.TestCase):
                def test_it(self): print("from the good one")
        """)
        for name, text, words in (
            ("test_fails", "class T(unittest.TestCase):\n    def test_it(self):\n        print('said before'); self.fail('planted')\n", ("said before", "planted", "test_fails.* failed")),
            ("test_broken", "import nothing_of_this_name\n", ("nothing_of_this_name", "test_broken.* failed")),
            ("test_ends", "class T(unittest.TestCase):\n    def test_it(self):\n        print('last words', flush=True); os._exit(0)\n", ("last words", "test_ends.* gave no result")),
            ("test_setup", "class T(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): raise RuntimeError('no ground')\n    def test_it(self): pass\n", ("no ground", "test_setup.* failed")),
            ("test_empty", "x = 1\n", ("test_empty has no test",)),
        ):
            with self.subTest(name):
                self.module(name, text)
                good, said = self.run_all("test_good", name)
                self.assertFalse(good, said)
                for word in ("from the good one", *words):
                    self.assertRegex(said, word)
                self.assertNotIn("none failed", said)

    def test_what_the_console_has_no_letter_for_does_not_end_the_run(self):
        self.module("test_says", """
            class T(unittest.TestCase):
                def test_it(self): sys.stdout.buffer.write("a menu \\u2630\\n".encode("utf-8")); sys.stdout.flush()
        """)
        said = subprocess.run([sys.executable, str(ROOT / "tools/run_tests.py"), "test_says"], cwd=self.at, capture_output=True, timeout=300,
                              env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"})
        self.assertEqual(said.returncode, 0, said.stdout[-2000:] + said.stderr[-2000:])
        self.assertIn(rb"a menu \u2630", said.stdout)

    def test_a_test_that_was_listed_and_never_ran_fails_the_run(self):
        self.module("test_some", """
            class T(unittest.TestCase):
                def test_one(self): pass
            if not Path("seen").exists():  # only whoever lists the tests finds the second one
                Path("seen").write_text("x")
                T.test_two = lambda self: None
        """)
        good, said = self.run_all("test_some")
        self.assertFalse(good, said)
        self.assertIn("1 of its tests never ran: test_some.T.test_two", said)

    def test_skipped_tests_and_classes_are_no_fault(self):
        self.module("test_skips", """
            class ByTest(unittest.TestCase):
                @unittest.skip("not here")
                def test_it(self): pass
            @unittest.skip("not here")
            class ByMark(unittest.TestCase):
                def test_it(self): pass
            class BySetUp(unittest.TestCase):
                @classmethod
                def setUpClass(cls): raise unittest.SkipTest("not here")
                def test_one(self): pass
                def test_two(self): pass
        """)
        good, said = self.run_all("test_skips")
        self.assertTrue(good, said)

    def test_one_that_hangs_is_ended_with_what_it_started(self):
        self.module("test_hangs", """
            import subprocess
            class T(unittest.TestCase):
                def test_it(self):
                    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
                    Path("pid").write_text(str(child.pid)); time.sleep(120)
        """)
        began = time.monotonic()
        with mock.patch.object(run_tests, "LIMIT", 8):
            good, said = self.run_all("test_hangs")
        self.assertFalse(good)
        self.assertIn("was stopped after 8 s and gave no result", said)
        self.assertLess(time.monotonic() - began, 60)
        self.gone(int((self.at / "pid").read_text()))

    def gone(self, pid):
        for _ in range(100):
            if os.name == "nt":
                listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=300).stdout
                if str(pid) not in listed:
                    return
            else:
                try:
                    if ") Z" in Path(f"/proc/{pid}/stat").read_text():
                        return
                except OSError:
                    return
            time.sleep(0.1)
        self.fail(f"process {pid} outlives its test")

    def test_the_class_times_that_the_log_names_are_what_the_shards_are_dealt_by(self):
        self.module("test_slow", """
            class T(unittest.TestCase):
                def test_it(self): time.sleep(1)
        """)
        _, said = self.run_all("test_slow")
        self.assertRegex(said, r"(?m)^time: test_slow\.T 1$")
        log = "\n".join(f"build ({system}, ~/x, 1/2)\tBuild and test\t2026-12-24T10:00:00.1Z {line}" for system, line in
                        (("ubuntu-latest", "time: test_slow.T 12"), ("windows-latest", "time: test_slow.T 34"), ("windows-latest", "nothing"))) + "\nlive\tx\t2026Z time: test_slow.T 99\n"
        done = lambda command, **_: mock.Mock(stdout="https://example.invalid/7\n" if "--json" in command else log)  # noqa: E731
        with mock.patch.object(run_tests, "TIMES", self.at / "times.json"), mock.patch.object(run_tests.subprocess, "run", done):
            run_tests.learn("7")
            self.assertEqual((run_tests.times("linux"), run_tests.times("windows")), ({"test_slow.T": 12}, {"test_slow.T": 34}))


class Dealt(unittest.TestCase):
    def test_every_mark_is_seen_without_loading_the_module(self):
        """The shards are dealt from the text of the tests: a class that runs alone costs its shard all of its time."""
        marks = {}
        for path in (ROOT / "tests").glob("test_*.py"):
            for name in re.findall(r"^    (?:alone|apart) = (.*)$", path.read_text(encoding="utf-8"), re.M):
                self.assertRegex(name, r'^"[^"]{8,}"$', path.name)
                marks[path.stem] = marks.get(path.stem, 0) + 1
        self.assertIn("test_program_limits", marks)
        self.assertEqual({name: len(sdk_build.alone_in(ROOT / "tests" / f"{name}.py")) for name in marks if sdk_build.alone_in(ROOT / "tests" / f"{name}.py")},
                         {name: count for name in marks if (count := len(re.findall(r"^    alone = ", (ROOT / "tests" / f"{name}.py").read_text(encoding="utf-8"), re.M)))})

    def test_the_longest_shard_is_at_most_a_quarter_longer_than_the_shortest(self):
        for host, count in (("windows", 4), ("linux", 2)):
            took = run_tests.times(host)
            with self.subTest(host), mock.patch.object(run_tests, "times", lambda took=took: took):
                loads = [sum(sdk_build.seconds_of(ROOT / "tests" / f"{name}.py", took) for name in sdk_build._shard_modules(ROOT / "tests", f"{k}/{count}")) for k in range(1, count + 1)]
                self.assertLessEqual(max(loads), 1.25 * min(loads), loads)


if __name__ == "__main__":
    unittest.main()
