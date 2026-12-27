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
import run_tests  # noqa: E402
import private_desktop  # noqa: E402

WAIT = 60  # seconds for something that another process does soon; what it is waited for sleeps much longer, so that it cannot end by itself
HANG = 300  # seconds for a tool or a program that answers a test

NOTE = """
import json, os, sys, time, unittest
from pathlib import Path
def note(name, seconds):
    began = time.time()
    time.sleep(seconds)
    Path(name + ".note").write_text(json.dumps([began, time.time()]))
"""


CLOCK = re.compile(r"\btime\.(time|monotonic|perf_counter)(_ns)?\(\)")


def measures_time(text):
    """The classes of a test file that compare how long something took with anything, or wait less than WAIT seconds for something to happen, and
    have no mark to run alone. The time can stand in the comparison itself or in a name that was given it, on either side."""
    found = []
    for kind in (node for node in ast.parse(text).body if isinstance(node, ast.ClassDef)):
        if any(isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "alone" for node in kind.body):
            continue
        for test in (node for node in ast.walk(kind) if isinstance(node, ast.FunctionDef)):
            nodes = list(ast.walk(test))
            took = {ast.unparse(name) for node in nodes if isinstance(node, ast.Assign) for name in node.targets
                    if any(isinstance(part, ast.BinOp) and isinstance(part.op, ast.Sub) and CLOCK.search(ast.unparse(part)) for part in ast.walk(node.value))}
            soon = {ast.unparse(name) for node in nodes if isinstance(node, ast.Assign) and isinstance(node.value, ast.BinOp) and isinstance(node.value.op, ast.Add)
                    and CLOCK.fullmatch(ast.unparse(node.value.left)) and isinstance(node.value.right, ast.Constant) and node.value.right.value < WAIT for name in node.targets}
            for node in nodes:
                sides = (node.args[:2] if isinstance(node, ast.Call) and re.fullmatch(r"self\.assert(Less|Greater|AlmostEqual).*", ast.unparse(node.func)) else
                         [node.left, *node.comparators] if isinstance(node, ast.Compare) else [])
                elapsed = any(ast.unparse(part) in took or isinstance(part, ast.BinOp) and isinstance(part.op, ast.Sub) and CLOCK.search(ast.unparse(part))
                              for side in sides for part in ast.walk(side))
                if elapsed or any(ast.unparse(side) in soon for side in sides):
                    found.append(kind.name)
    return found


def short_limits(source):
    """Lines that give a tool or a program less than HANG seconds, where to run out of time is not what is tested."""
    tree, expected = ast.parse(source), set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.With) and any("Raises" in ast.unparse(item) for item in node.items) or
                isinstance(node, ast.Try) and any(h.type and "TimeoutExpired" in ast.unparse(h.type) for h in node.handlers)):
            expected |= {id(inner) for inner in ast.walk(node)}
        elif isinstance(node, ast.FunctionDef) and any(isinstance(c, ast.Constant) and c.value == 124 for c in ast.walk(node)):
            expected |= {id(inner) for inner in ast.walk(node) if isinstance(inner, ast.Call) and ast.unparse(inner.func) == "private_station.run"}
    given = [(word.value, word.arg) for call in ast.walk(tree) if isinstance(call, ast.Call) and id(call) not in expected and
             (ast.unparse(call.func) in ("subprocess.run", "private_desktop.run", "private_station.run", "_pd.run") or ast.unparse(call.func).endswith(("run_kill_tree", "_run_tree")))
             for word in call.keywords]
    for made in ast.walk(tree):                                     # and what such a helper takes where the call says nothing
        if isinstance(made, ast.FunctionDef) and made.name.endswith("run_kill_tree"):
            a = made.args
            given += [(value, name.arg) for name, value in [*zip(a.args[::-1], a.defaults[::-1]), *zip(a.kwonlyargs, a.kw_defaults)]]
    return sorted(value.lineno for value, name in given if name == "timeout" and isinstance(value, ast.Constant) and value.value is not None and value.value < HANG)


# What may be started with subprocess.run: programs that start nothing themselves. By their own word, and by the names that the tests give to
# programs which they built, to the tools that read an object file, to node and to PowerShell.
QUIET_WORDS = ("git", "taskkill", "tasklist", "wslpath", "powershell", "powershell.exe", "nm", "rm", "cmd")
QUIET_NAMES = ("exe", "shots", "shots_exe", "panels_exe", "res_exe", "trans_exe", "obs_exe", "cxx_exe", "test_bidi_exe", "tc_bin", "gallery_bin", "san_bin", "p_bin",
               "planted_bin", "c_bin", "init_bin", "cxx_kit", "cxx_alt", "test_wi", "test_breaks", "test_para", "test_caret", "test_gsub", "test_ptr", "test_text",
               "test_if", "built('calendar_page', folder)", "_sample_binary('gallery.exe')", "nm", "nm_tool", "llvm_nm", "LLVM / f'llvm-nm{EXE}'", "node_bin", "pwsh")
# The one test that must start a tool without the runner: it proves that the tool refuses to work outside it.
BARE = ("test_the_inner_part_refuses_to_start_a_program_on_the_desktop_of_a_person",)
STARTS = ("subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output")


def plain_starts(source):
    """Lines that start something with subprocess which may start more: a compiler, a build tool, a shell, a tool of this repository. When its
    time is up only the first process ends, and what it started goes on. Python code in the line itself (-c) is read with the test."""
    tree, given = ast.parse(source), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    given.setdefault(target.id, []).append(node.value)

    def commands(node, seen=()):
        """The words of each command that the expression may be."""
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
            yield node.elts
        elif isinstance(node, ast.BinOp):
            yield from commands(node.left, seen)
        elif isinstance(node, ast.IfExp):
            yield from commands(node.body, seen)
            yield from commands(node.orelse, seen)
        elif isinstance(node, ast.Name) and node.id in given and node.id not in seen:
            for value in given[node.id]:
                yield from commands(value, (*seen, node.id))
        else:
            yield [node]

    def quiet(words):
        first = words[0].value if isinstance(words[0], ast.Starred) else words[0]
        if isinstance(first, ast.Constant):
            return first.value in QUIET_WORDS or (first.value == "python.exe" and ast.unparse(words[1]) == "'-c'")
        said = ast.unparse(first.args[0] if isinstance(first, ast.Call) and ast.unparse(first.func) == "str" else first)
        if "python" in said or said in ("sys.executable", "win_py"):
            more = [ast.unparse(word) for word in words[1:] if ast.unparse(word) not in ("'-B'", "'-I'", "'-S'")]
            return more[:1] == ["'-c'"]
        return said in QUIET_NAMES

    bare = {id(node) for test in ast.walk(tree) if isinstance(test, ast.FunctionDef) and test.name in BARE for node in ast.walk(test)}
    return sorted({call.lineno for call in ast.walk(tree) if isinstance(call, ast.Call) and id(call) not in bare and call.args and ast.unparse(call.func) in STARTS
                   and not all(quiet(words) for words in commands(call.args[0]))})


class Limits(unittest.TestCase):
    ALONE = {"test_live.py", "test_ci_input.py"}  # nothing runs beside them

    def test_a_limit_that_is_meant_for_a_hang_does_not_meet_a_busy_machine(self):
        # 30 and 60 s ended good tests in three Builds, each time somewhere else.
        found = [f"{path.name}:{line}" for path in sorted((ROOT / "tests").glob("test_*.py")) if path.name not in self.ALONE
                 for line in short_limits(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], f"write timeout={HANG}: other classes run beside this one")

    def test_what_may_start_more_goes_with_all_that_it_started(self):
        # clang waits for the compiler proper or the linker, cmake for both, and a tool of this repository for all of them. Three reviews of
        # D05 T01 §7 found each time other tests that left those running. test_private_desktop.py proves the runner, so it goes without it.
        found = [f"{path.name}:{line}" for path in sorted((ROOT / "tests").glob("*.py")) if path.name != "test_private_desktop.py"
                 for line in plain_starts(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], "start it with private_desktop.run, or name it in QUIET_NAMES if it starts nothing")
        for source, lines in (
                ('subprocess.run([cc, "-c", str(a), "-o", str(b)], timeout=300)', [1]),
                ('subprocess.run([str(cmake), "-S", str(ROOT)], timeout=300)', [1]),
                ('def f():\n    cmd = [str(ninja), "-C", str(out)]\n    return subprocess.check_output(cmd)\n', [3]),
                ('def f():\n    cmd = ["git", "log"] if a else [cc, str(b)]\n    return subprocess.run(cmd)\n', [3]),
                ('subprocess.run([sys.executable, "-B", str(ROOT / "tools/check_control.py")])', [1]),
                ('subprocess.run(["bash", "-c", script])', [1]),
                ('subprocess.run(compile_args(cc, a))', [1]),
                ('subprocess.run(command)', [1]),
                ('private_desktop.run([cc, "-c", str(a), "-o", str(b)], timeout=300)', []),
                ('subprocess.run([sys.executable, "-B", "-c", "pass"])', []), ('subprocess.run([*find_windows_python(), "-c", "pass"])', []),
                ('subprocess.run(["git", "-c", "user.name=a", "log"])', []), ('subprocess.run([str(exe), "--walk"])', []),
                ('def f():\n    cmd = [str(exe)] + more\n    return subprocess.run(cmd)\n', [])):
            self.assertEqual(plain_starts(source), lines, source)

    def test_a_class_that_measures_time_runs_alone(self):
        found = [f"{path.name}: {name}" for path in sorted((ROOT / "tests").glob("test_*.py")) if path.name not in self.ALONE
                 for name in measures_time(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], 'give the class an alone = "it measures ..."')
        elapsed = "self.assertLess(time.monotonic() - began, {})"
        for line, says in ((elapsed.format(5), ["T"]), (elapsed.format("5.0"), ["T"]), (elapsed.format(60), ["T"]), (elapsed.format(HANG), ["T"]), (elapsed.format("limit"), ["T"]),
                           ("took = time.perf_counter() - began; self.assertLess(took, 60)", ["T"]), ("took = round(time.time() - began, 1); self.assertTrue(took < 9)", ["T"]),
                           ("self.assertGreater(20, time.monotonic() - began)", ["T"]), ("self.assertLess(abs(said - time.time()), 60.0)", ["T"]),
                           ("assert time.monotonic() - began < 8", ["T"]), ("self.assertLess(count, 5)", []), ("deadline = time.monotonic() + 5", []), ("end = time.monotonic() + 5; self.assertLess(time.monotonic(), end)", ["T"]),
                           ("end = time.monotonic() + 60; self.assertLess(time.monotonic(), end)", [])):
            self.assertEqual(measures_time(f"class T:\n    def test_it(self):\n        {line}\n"), says, line)
            self.assertEqual(measures_time(f'class T:\n    alone = "it measures time"\n    def test_it(self):\n        {line}\n'), [], line)

    def test_a_limit_that_is_the_subject_of_a_test_may_be_short(self):
        self.assertEqual(short_limits("subprocess.run(x, timeout=30)\nprivate_desktop.run(x, timeout=300)\n"), [1])
        self.assertEqual(short_limits("def _run_kill_tree(x, *, timeout=60): pass\nA._run_kill_tree(x, timeout=30)\nprove._run_tree(x, timeout=1800)\n"), [1, 2])
        self.assertEqual(short_limits("with self.assertRaises(subprocess.TimeoutExpired):\n    subprocess.run(x, timeout=3)\n"), [])
        self.assertEqual(short_limits("try:\n    subprocess.run(x, timeout=3)\nexcept subprocess.TimeoutExpired:\n    pass\n"), [])
        self.assertEqual(short_limits("private_station.run(x, timeout=90)\n"), [1])
        self.assertEqual(short_limits("def test_t(self):\n    r = private_station.run(x, timeout=4)\n    self.assertEqual(r.returncode, 124)\n"), [])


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

    def test_a_quick_one_that_fails_is_told_before_a_long_one_beside_it_ends(self):
        self.module("test_long", """
            class T(unittest.TestCase):
                def test_it(self): note("long", 3)
        """)
        self.module("test_quick", """
            class T(unittest.TestCase):
                def test_it(self): self.fail("planted")
        """)
        told = {}

        class Said(io.StringIO):
            def write(self, text):
                for name in ("test_quick", "test_long"):
                    if f"==== {name}" in text:
                        told[name] = (time.time(), text)
                return super().write(text)

        with contextlib.redirect_stdout(Said()):
            self.assertFalse(run_tests.run(self.at, ["test_long", "test_quick"], most=2, took={"test_long.T": 60, "test_quick.T": 1}))
        self.assertIn("planted", told["test_quick"][1])
        self.assertLess(told["test_quick"][0], self.when()["long"][1])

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
        said = private_desktop.run([sys.executable, str(ROOT / "tools/run_tests.py"), "test_says"], cwd=self.at, capture_output=True, timeout=300,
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
                    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(900)"])
                    Path("pid").write_text(str(child.pid)); time.sleep(900)
        """)
        with mock.patch.object(run_tests, "LIMIT", 8):
            good, said = self.run_all("test_hangs")
        self.assertFalse(good)
        self.assertIn("was stopped after 8 s and gave no result", said)
        self.gone(int((self.at / "pid").read_text()))

    def gone(self, pid):
        for _ in range(600):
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
        self.assertRegex(said, r"(?m)^time: test_slow\.T [1-9]\d*$")  # a second, or more where the machine is busy

        def job(name, compiled, *lines):
            """The log of one computer, which compiled the SDK in so many seconds."""
            steps = [f"2026-12-24T10:00:00.1234567Z [1/2] Linking a tool", "2026-12-24T10:00:01.1234567Z [1/467] Building", f"2026-12-24T10:{(1 + compiled) // 60:02}:{(1 + compiled) % 60:02}.1Z [467/467] Linking"]
            return "".join(f"{name}\tBuild and test\t{line}\n" for line in [*(steps if compiled else []), *(f"2026-12-24T11:00:00.1Z {line}" for line in lines)])
        live = job("live (1/3)", 0, "time: test_live_one 5") + job("live (2/3)", 0, "time: test_live_it 99") + job("live (3/3)", 0, "time: test_live_so 0")
        logs = {"7": job("scope", 0, "nothing") + job("build (ubuntu-latest, ~/x, 1/2)", 40, "time: test_slow.T 12") + job("build (ubuntu-latest, ~/x, 2/2)", 80, "time: test_other.T 100")
                + job("build (windows-latest, ~/x, 1/1)", 100, "time: test_slow.T 34", "nothing") + live}
        done = lambda command, **_: mock.Mock(stdout=f"https://example.invalid/{command[3]}\n" if "--json" in command else logs[command[3]])  # noqa: E731
        with mock.patch.object(run_tests, "TIMES", self.at / "times.json"), mock.patch.object(run_tests.subprocess, "run", done):
            run_tests.learn(["7"])
            # One Linux computer was twice as fast as the other, so what it took counts for more: 60 s is the middle of 40 and 80.
            self.assertEqual((run_tests.times("linux"), run_tests.times("windows")), ({"test_other.T": 75, "test_slow.T": 18}, {"test_slow.T": 34}))
            self.assertEqual(run_tests.times("live"), {"test_live_it": 99, "test_live_one": 5, "test_live_so": 0})
            logs["8"] = (job("build (ubuntu-latest, ~/x, 1/2)", 60, "time: test_slow.T 20") + job("build (ubuntu-latest, ~/x, 2/2)", 60, "time: test_other.T 75")
                         + job("build (windows-latest, ~/x, 1/1)", 100, "time: test_slow.T 90") + live)
            logs["9"] = logs["8"].replace("test_slow.T 90", "test_slow.T 36")
            run_tests.learn(["7", "8", "9"])
            self.assertEqual((run_tests.times("linux"), run_tests.times("windows")), ({"test_other.T": 75, "test_slow.T": 20}, {"test_slow.T": 36}))
            self.assertEqual(json.loads((self.at / "times.json").read_text(encoding="utf-8"))["from"], [f"https://example.invalid/{n}" for n in (7, 8, 9)])
            before, whole = (self.at / "times.json").read_bytes(), logs["7"]
            for wrong, says in ((whole.replace("time: test_live", "test_live"), "no full Build"), *((whole.replace(f"time: {name}", name), "no full Build") for name in ("test_live_one", "test_live_so", "test_other", "test_slow.T 12")),
                                ("".join(line for line in whole.splitlines(True) if not line.startswith("build (ubuntu-latest, ~/x, 1/2)")), "no full Build"), (whole.replace("/467]", "/x]").replace("[1/2]", "[x]"), "how long the SDK took to compile")):
                logs["7"] = wrong  # live tests that say no times, and a computer whose speed nobody knows
                with self.subTest(says), self.assertRaisesRegex(SystemExit, says):
                    run_tests.learn(["7"])
                self.assertEqual((self.at / "times.json").read_bytes(), before)


class Dealt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """All that a Build finds, as its shards list it."""
        names = sorted(path.stem for path in (ROOT / "tests").glob("test_*.py"))
        done = private_desktop.run([sys.executable, "-B", str(ROOT / "tools/run_tests.py"), "--list", *names], cwd=ROOT / "tests", capture_output=True, text=True, timeout=300, check=True)
        cls.rows = json.loads(done.stdout.splitlines()[-1])

    def test_every_part_is_in_one_shard_and_a_new_one_too(self):
        for host in ("windows", "linux"):
            whole = run_tests.parts([*self.rows, ["test_new.T", ["test_new.T.test"], None, None]], run_tests.times(host))
            for count in (1, 2, 4, 5, 6):
                got = [part.name for k in range(1, count + 1) for part in run_tests.dealt(whole, f"{k}/{count}")]
                self.assertEqual(sorted(got), sorted(part.name for part in whole))
        for bad in ("0/4", "5/4", "1/0", "bad", "1/2/3"):
            with self.subTest(bad), self.assertRaises(ValueError):
                run_tests.dealt([], bad)

    def test_the_longest_shard_is_at_most_a_tenth_longer_than_the_shortest(self):
        workflow = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        for host, machine in (("windows", "windows-latest"), ("linux", "ubuntu-latest")):
            shards = re.findall(rf"- os: {machine}\n(?:(?!\s*- os:).*\n)*?\s*shard: \"(\d+)/(\d+)\"", workflow)
            count = len(shards)
            self.assertEqual(shards, [(str(k), str(count)) for k in range(1, count + 1)])
            self.assertGreater(count, 1)
            whole = run_tests.parts(self.rows, run_tests.times(host))
            loads = [run_tests.ends(run_tests.dealt(whole, f"{k}/{count}")) for k in range(1, count + 1)]
            self.assertLessEqual(max(loads), 1.1 * min(loads), (host, loads))

    def test_a_part_longer_than_its_share_is_weighed_whole(self):
        # One class cannot be divided over the places of a computer: 1,000 s of it are 1,000 s. In Build 51901558717 it counted as 250,
        # and that computer got as much besides as any other.
        took = {"a.Long": 1000, "b.Alone": 300, "c.Alone": 300, **{f"d.Beside{n}": 200 for n in range(12)}}
        rows = [[name, [f"{name}.test"], "it measures" if "Alone" in name else None, None] for name in took]
        whole = run_tests.parts(rows, took)
        hands = [run_tests.dealt(whole, f"{k}/3") for k in (1, 2, 3)]
        self.assertEqual(sorted(name for hand in hands for part in hand for name in part.names), sorted(took))
        self.assertEqual(max(run_tests.ends(hand) for hand in hands), 1000)
        with_long = next(hand for hand in hands if any(part.name == "a.Long" for part in hand))
        self.assertFalse(any(part.alone for part in with_long))
        self.assertEqual(run_tests.ends([]), 0)

    def test_the_shards_of_a_run_hold_all_of_its_tests(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("test_a", "test_b", "test_c"):
                Path(folder, f"{name}.py").write_text(f"import unittest\nclass T(unittest.TestCase):\n    def test_it(self): print('ran {name}')\n", encoding="utf-8")
            said = [io.StringIO(), io.StringIO()]
            for k, out in enumerate(said, 1):
                with contextlib.redirect_stdout(out):
                    self.assertTrue(run_tests.run(Path(folder), ["test_a", "test_b", "test_c"], took={}, shard=f"{k}/2"))
        ran = [re.findall(r"ran (test_\w)", out.getvalue()) for out in said]
        self.assertEqual(sorted(sum(ran, [])), ["test_a", "test_b", "test_c"])
        self.assertTrue(all(ran), ran)


if __name__ == "__main__":
    unittest.main()
