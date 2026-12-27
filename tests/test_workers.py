"""Heavy work takes a place in the computer's shared queue, once."""
import argparse
import contextlib
import functools
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import app_build
import private_desktop
import workers


class Count(unittest.TestCase):
    def test_two_beside_other_work_and_every_processor_alone(self):
        for cpus, shared, alone in ((None, 1, 1), (1, 1, 1), (6, 2, 6), (256, 2, 61)):
            with self.subTest(cpus=cpus), mock.patch.object(workers.os, "cpu_count", return_value=cpus):
                with mock.patch.dict(os.environ, BOSUN_SLOT="1", GITHUB_ACTIONS=""), mock.patch.object(workers.shutil, "which", return_value=None):
                    self.assertEqual(workers.count(), shared)
                with mock.patch.dict(os.environ, BOSUN_SLOT="", GITHUB_ACTIONS=""), mock.patch.object(workers.shutil, "which", return_value="bosun"):
                    self.assertEqual(workers.count(), shared)
                with mock.patch.dict(os.environ, BOSUN_SLOT="", GITHUB_ACTIONS=""), mock.patch.object(workers.shutil, "which", return_value=None):
                    self.assertEqual((workers.count(), workers.count(6)), (alone, min(alone, 6)))


@unittest.skipIf(os.name == "nt", "the stand-in for the queue is a shell script")
class Queue(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "log"
        self.queue = Path(folder.name) / "bosun"
        # Notes what it was given, and goes no further with a build: only a command of this test is started.
        self.queue.write_text('#!/bin/sh\n[ "$1 $2" = "run --" ] || exit 9\nshift 2\necho "$*" >> "$LOG"\n'
                              '[ -n "$GO_ON" ] || exit 7\nBOSUN_SLOT=1 exec "$@"\n', encoding="utf-8")
        self.queue.chmod(0o755)

    def run_it(self, *command, **env):
        base = {k: v for k, v in os.environ.items() if k not in ("BOSUN_SLOT", "BOSUN_NS", "GITHUB_ACTIONS")}
        done = private_desktop.run([sys.executable, *map(str, command)], capture_output=True, text=True, timeout=300,
                              env={**base, "PATH": f"{self.queue.parent}{os.pathsep}{base['PATH']}", "LOG": str(self.log), **env})
        asked = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return done, asked

    def test_each_build_command_asks_for_a_place_and_its_help_does_not(self):
        for tool in (["build.py", "--no-test"], ["app_build.py", "nowhere", "--no-test"], ["prove.py", "nowhere"]):
            tool = [ROOT / "tools" / tool[0], *tool[1:]]
            with self.subTest(tool=tool[0].name):
                done, asked = self.run_it("-B", *tool)
                self.assertEqual((done.returncode, len(asked)), (7, 1), done.stdout + done.stderr)
                self.assertTrue(asked[0].endswith(" ".join(["-B", *map(str, tool)])), asked[0])  # the whole command, as it was given
                done, asked = self.run_it(tool[0], "--help")
                self.assertEqual((done.returncode, asked), (0, []))

    def program(self, *files):
        program = self.queue.parent / "Program"
        for file in files:
            (program / "tests" / file).parent.mkdir(parents=True, exist_ok=True)
            (program / "tests" / file).write_text("", encoding="utf-8")
        return program

    def test_a_long_suite_never_holds_one_place(self):
        """The build asks for a place without the tests. Inside of a place the same command is refused, before anything is built, with those to give instead."""
        program = self.program("test_1.py", "test_2.py")
        whole = [ROOT / "tools/app_build.py", program, "--any-sdk"]
        done, asked = self.run_it(*whole)
        self.assertEqual((done.returncode, len(asked)), (7, 1), done.stdout + done.stderr)
        self.assertTrue(asked[0].endswith("--any-sdk --no-test"), asked)
        done, asked = self.run_it(*whole, BOSUN_SLOT="1")
        self.assertEqual((done.returncode, asked), (1, []))
        said = [line.split(" --any-sdk", 1)[1] for line in done.stderr.splitlines() if line.startswith("    bosun run -- ") and f"{ROOT / 'tools/app_build.py'} {program} --any-sdk" in line]
        self.assertEqual(said, [" --no-test", " --test-file test_1.py", " --test-file test_2.py", " --after-tests"])
        self.queue.rename(self.queue.with_name("away"))  # a place whose own program is not to be found is still one
        done, asked = self.run_it(*whole, BOSUN_SLOT="1", PATH=str(self.queue.parent))
        self.queue.with_name("away").rename(self.queue)
        self.assertEqual(done.returncode, 1)
        self.assertIn("would hold one place", done.stderr)
        self.assertEqual(app_build._typed(["C:\\Program Files\\python.exe", "R&D's", "-B"], windows=True), "& 'C:\\Program Files\\python.exe' 'R&D''s' -B")
        (program / "sdk.json").write_text(json.dumps({"commit": "1" * 40}), encoding="utf-8")
        for given, kept in (([], "1" * 40), (["--pin", "2" * 40], "2" * 40)):  # and all of them name one SDK
            done, asked = self.run_it(ROOT / "tools/app_build.py", program, *given, BOSUN_SLOT="1")
            self.assertEqual(done.stderr.count(f" --pin {kept} --"), 4, done.stderr)
        for part in (["--no-test"], ["--test-file", "test_1.py"], ["--after-tests"], ["--in-one-place", "a release"]):
            with self.subTest(part):  # each asks for its own
                done, asked = self.run_it(*whole, *part)
                self.assertEqual((done.returncode, len(asked)), (7, 1), done.stderr)
                self.assertTrue(asked[0].endswith(" ".join(part)), asked)
        done, asked = self.run_it(*whole, "--in-one-place", " ")
        self.assertEqual((done.returncode, asked), (1, []))
        (program / "tests/test_2.py").unlink()
        done, asked = self.run_it(*whole)
        self.assertEqual((done.returncode, [one.endswith("--any-sdk") for one in asked]), (7, [True]))  # one test file stays with its build

    def test_a_package_counts_by_its_files(self):
        """One part with many files is no small run, and each of its files can be asked for alone."""
        program = self.program("all/__init__.py", "all/test_1.py", "all/test_2.py")
        (program / "tests/all/__init__.py").write_text("NAME = 1\n", encoding="utf-8")
        with mock.patch.object(app_build.workers, "has_a_queue", return_value=True), mock.patch.object(app_build.workers, "take_a_place"), \
                mock.patch.object(app_build, "run_test_file", return_value=0) as ran, mock.patch.dict(os.environ, BOSUN_SLOT="1"):
            with mock.patch.object(sys, "argv", ["app_build.py", str(program), "--any-sdk"]), self.assertRaisesRegex(SystemExit, "the 2 test files .* would hold one place(?s:.*)--test-file all/__init__.py"):
                app_build.main()
            with mock.patch.object(sys, "argv", ["app_build.py", str(program), "--any-sdk", "--test-file", "all/test_2.py"]):
                self.assertEqual(app_build.main(), 0)
            self.assertEqual(ran.call_args.args[3], "all/test_2.py")
            with mock.patch.object(sys, "argv", ["app_build.py", str(program), "--any-sdk", "--test-file", "all/test_3.py"]), self.assertRaisesRegex(SystemExit, "has no test file"):
                app_build.main()
        # Tests that stand in the file of the package itself count as well.
        for n in (1, 2):
            (program / f"tests/more{n}").mkdir()
            (program / f"tests/more{n}/__init__.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n", encoding="utf-8")
        with mock.patch.object(app_build.workers, "has_a_queue", return_value=True), mock.patch.dict(os.environ, BOSUN_SLOT="1"), \
                mock.patch.object(sys, "argv", ["app_build.py", str(program), "--any-sdk"]), self.assertRaisesRegex(SystemExit, "the 4 test files .* would hold one place"):
            app_build.main()

    def test_a_program_with_an_older_sdk_is_split_too(self):
        """The pinned copy knows no short places: this one hands them out, and asks it for the build and for what it measures alone."""
        program, sdk = self.program("test_1.py", "test_2.py"), self.queue.parent / "sdk"
        (sdk / "tools").mkdir(parents=True)
        log = self.queue.parent / "old"
        (sdk / "tools/app_build.py").write_text(f"import sys\nif __name__ == '__main__':\n    open({str(log)!r}, 'a').write(' '.join(sys.argv[2:]) + chr(10))\n    '--only-limits' == \"--only-limits\"\n"
                                                f"def hold_pages(program, out):\n    open({str(log)!r}, 'a').write('pages' + chr(10))\n", encoding="utf-8")
        app_build.after_tests(program, program / "build", sdk)
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(), [f"--any-sdk --out {program / 'build'} --only-limits", "pages"])
        with mock.patch.object(app_build, "pinned", return_value="0" * 40), mock.patch.object(app_build, "sdk_at", return_value=sdk), mock.patch.object(app_build.workers, "has_a_queue", return_value=True), \
                mock.patch.dict(os.environ, BOSUN_SLOT=""), mock.patch.object(sys, "argv", ["app_build.py", str(program)]), mock.patch.object(app_build, "in_short_places", return_value=0) as split:
            self.assertEqual(app_build.main(), 0)
            self.assertEqual(split.call_args.args[2:4], (sdk, ["test_1.py", "test_2.py"]))
            with mock.patch.dict(os.environ, BOSUN_SLOT="1"), self.assertRaisesRegex(SystemExit, "would hold one place"):
                app_build.main()

    def test_every_test_that_a_whole_run_finds_has_a_part(self):
        program = self.program("test_1.py", "testOrders.py", "more/__init__.py", "more/test_1.py", "data/test_not_a_package.py", "helper.py", "test-not-a-name.py", "own/__init__.py", "own/test_2.py", "says/__init__.py", "says/test_3.py")
        (program / "tests/own/__init__.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n", encoding="utf-8")
        (program / "tests/says/__init__.py").write_text("def load_tests(loader, tests, pattern):\n    return tests\n", encoding="utf-8")
        self.assertEqual(list(app_build.test_parts(program)), ["more/test_1.py", "own/__init__.py", "says/__init__.py", "testOrders.py", "test_1.py"])
        with mock.patch.object(app_build.fnmatch, "fnmatch", lambda name, pattern: name.lower().startswith("test")):  # as Windows compares names
            (program / "tests/TestBig.PY").write_text("", encoding="utf-8")
            self.assertIn("TestBig.PY", list(app_build.test_parts(program)))
        (program / "tests/more/test_1.py").write_text("import os, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(os.environ['IMPOSSIBLE_BUILD'] + os.environ.get('IMPOSSIBLE_VISUAL_DUMP_RUN_ID', ''), 'otherone')\n", encoding="utf-8")
        other = self.queue.parent / "other"
        other.mkdir()
        with mock.patch.dict(os.environ, IMPOSSIBLE_VISUAL_DUMP="1"), mock.patch.object(app_build, "test_environment", lambda out, sdk: ({**os.environ, "IMPOSSIBLE_BUILD": out.name, "IMPOSSIBLE_VISUAL_DUMP_RUN_ID": "new"}, True)), \
                mock.patch.object(app_build.subprocess, "run", functools.partial(subprocess.run, stderr=subprocess.DEVNULL)):
            self.assertEqual(app_build.run_test_file(program, other, ROOT, "more/test_1.py"), 1)
            (other / app_build.PICTURES).write_text("one", encoding="utf-8")  # the list that the build began
            self.assertEqual(app_build.run_test_file(program, other, ROOT, "more/test_1.py"), 0)
            self.assertEqual(app_build.run_test_file(program, other, ROOT, "own/__init__.py"), 0)
            self.assertEqual(app_build.run_test_file(program, other, ROOT, "test_1.py"), app_build.NO_TESTS if sys.version_info >= (3, 12) else 0)  # and not the one of its name in the package

    def test_a_package_with_code_of_its_own_is_one_part_as_unittest_finds_it(self):
        """The parts together run each test once that unittest's own discovery runs, however a package comes to its tests."""
        case = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n"
        packages = {
            "comment": '"""No load_tests hook here, and no unittest."""\n# load_tests\n',
            "shares": "from shared import SharedCase\nclass T(SharedCase):\n    pass\n",
            "named": "import shared\nT = shared.SharedCase\n",
            "star": "from hooks import *\n",
            "maybe": "import os\nif os.name == 'none':\n    def load_tests(loader, tests, pattern):\n        return tests\n",
            "nothing": "load_tests = None\n",
            "plain": "import os\nimport os.path as place\n__all__ = []\n",
            "nested": "NAME = 1\n",
            "adds": "import os\ndef load_tests(loader, tests, pattern):\n    assert pattern == 'test*.py', pattern\n    tests.addTests(loader.discover(os.path.dirname(__file__), pattern))\n    return tests\n",
        }
        program = self.program("test_0.py", "shared.py", "hooks.py", *(f"{name}/{file}" for name in packages for file in ("__init__.py", "test_1.py")))
        tests = program / "tests"
        (tests / "shared.py").write_text(case.replace("class T", "class SharedCase"), encoding="utf-8")
        (tests / "hooks.py").write_text("def load_tests(loader, tests, pattern):\n    return tests\n", encoding="utf-8")
        (tests / "nested/inner").mkdir()
        (tests / "nested/inner/__init__.py").write_text("", encoding="utf-8")
        (tests / "nested/inner/test_2.py").write_text("", encoding="utf-8")
        for path in (tests / "test_0.py", tests / "nested/inner/test_2.py", *tests.glob("*/test_1.py")):
            path.write_text(case, encoding="utf-8")
        for name, text in packages.items():
            (tests / name / "__init__.py").write_text(text, encoding="utf-8")
        self.assertEqual(app_build.test_parts(program)["nested/__init__.py"], ["nested/test_1.py", "nested/inner/test_2.py"])
        parts = list(app_build.test_parts(program))
        self.assertEqual(parts, sorted(["test_0.py", "comment/test_1.py", "plain/test_1.py", *(f"{name}/__init__.py" for name in packages if name not in ("comment", "plain"))]))
        seen, run = [], subprocess.run
        with mock.patch.object(app_build, "test_environment", lambda out, sdk: (dict(os.environ), False)), \
                mock.patch.object(app_build.subprocess, "run", lambda *a, **k: seen.append(run(*a, **k, stderr=subprocess.PIPE, text=True)) or seen[-1]):
            for part in parts:
                self.assertIn(app_build.run_test_file(program, self.queue.parent, ROOT, part), (0, app_build.NO_TESTS), part)

        def ran(said):
            return sorted(re.findall(r"^test_\w+ \(([\w.]+)\)", said, re.M))
        whole = run([sys.executable, "-B", "-m", "unittest", "discover", "-s", str(tests), "-t", str(tests), "-v"], stderr=subprocess.PIPE, text=True)
        self.assertEqual(whole.returncode, 0, whole.stderr)
        self.assertEqual(sorted(name for one in seen for name in ran(one.stderr)), ran(whole.stderr))
        self.assertGreater(len(ran(whole.stderr)), 8)
        (tests / "broken").mkdir()
        (tests / "broken/__init__.py").write_text("class (:\n", encoding="utf-8")
        self.assertIn("broken/__init__.py", list(app_build.test_parts(program)))

    def test_a_test_file_that_fails_stops_no_other(self):
        program = self.program("test_1.py", "test_2.py", "test_3.py")
        args = argparse.Namespace(any_sdk=True, out=None, pin=None)
        for bad, last in ((None, ["--after-tests"]), ("test_2.py", ["--test-file", "test_3.py"])):
            asked = []

            def run(command, **how):
                asked.append([str(part) for part in command][5:])
                return subprocess.CompletedProcess(command, 1 if bad in command else app_build.NO_TESTS if "test_1.py" in command else 0)
            with self.subTest(bad), mock.patch.object(app_build.subprocess, "run", run), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(app_build.in_short_places(program, program / "build", ROOT, list(app_build.test_parts(program)), args), int(bad is not None))
            self.assertEqual(asked[:4], [["--no-test"], *(["--test-file", f"test_{n}.py"] for n in (1, 2, 3))])
            self.assertEqual(asked[-1], last)
            self.assertEqual("test_2.py" in said.getvalue(), bad is not None)

    def test_limits_are_measured_without_a_place(self):
        done, asked = self.run_it(ROOT / "tools/app_build.py", "nowhere", "--any-sdk", "--only-limits")
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(asked, [])

    def test_a_command_inside_a_command_waits_for_no_second_place(self):
        script = self.queue.parent / "work.py"
        script.write_text(f"import json, os, subprocess, sys\nsys.path.insert(0, {str(ROOT / 'tools')!r})\nimport workers\n"
                          "workers.take_a_place()\n"
                          "if len(sys.argv) == 1:\n    sys.exit(subprocess.run([sys.executable, __file__, 'inner']).returncode)\n"
                          "print(json.dumps([os.environ.get('BOSUN_SLOT'), sys.argv[1:]]))\nsys.exit(5)\n", encoding="utf-8")
        done, asked = self.run_it(script, GO_ON="1")
        self.assertEqual((done.returncode, len(asked)), (5, 1), done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout), ["1", ["inner"]])
        done, asked = self.run_it(script, GO_ON="1", GITHUB_ACTIONS="true")
        self.assertEqual((done.returncode, asked, json.loads(done.stdout)), (5, [], [None, ["inner"]]))

    def test_a_limit_counts_from_the_place_and_not_from_the_queue(self):
        """A wait longer than the limit is no hang, and a hang in the place is ended with everything it started."""
        self.queue.write_text(self.queue.read_text(encoding="utf-8").replace("BOSUN_SLOT=1", "sleep 3\nBOSUN_SLOT=1"), encoding="utf-8")
        build, child = self.queue.parent / "app_build.py", self.queue.parent / "child"
        build.write_text(f"import subprocess, sys, time\nif sys.argv[1] == 'quick':\n    print('built')\n    sys.exit(5)\n"
                         f"held = subprocess.Popen(['sleep', '600'])\nopen({str(child)!r}, 'w').write(str(held.pid))\ntime.sleep(600)\n", encoding="utf-8")
        with mock.patch.dict(os.environ, BOSUN_SLOT="", GITHUB_ACTIONS=""), mock.patch.object(workers.shutil, "which", return_value="bosun"):
            quick, slow = (workers.limited([sys.executable, str(build), how], 2) for how in ("quick", "slow"))
            self.assertEqual(workers.limited([sys.executable, str(build), "--only-limits"], 2), ([sys.executable, str(build), "--only-limits"], 2))
            self.assertEqual(workers.limited(["cmake", "--build", "x"], 2), (["cmake", "--build", "x"], 2))
        with mock.patch.dict(os.environ, BOSUN_SLOT="1"):
            self.assertEqual(workers.limited([sys.executable, str(build)], 2), ([sys.executable, str(build)], 2))
        self.assertEqual((quick[1], slow[1]), (None, None))
        done, asked = self.run_it(*quick[0][1:], GO_ON="1")
        self.assertEqual((done.returncode, done.stdout, len(asked)), (5, "built\n", 1), done.stderr)
        done, _ = self.run_it(*slow[0][1:], GO_ON="1")
        self.assertEqual(done.returncode, 124, done.stderr)
        self.assertIn("ended after 2 seconds in its place", done.stderr)
        self.assertFalse(Path("/proc", child.read_text(encoding="utf-8")).exists())

    def test_the_end_of_a_command_takes_its_request_back(self):
        """As the real queue has it: the request waits in a session of its own, and the command that made it takes it back."""
        self.queue.write_text('#!/bin/bash\nsetsid sleep 600 >/dev/null 2>&1 &\nasked=$!\necho $asked > "$LOG"\ntrap \'kill $asked; exit 143\' TERM\nwhile :; do read -t 1 < <(sleep 1); done\n', encoding="utf-8")
        held = subprocess.Popen([str(self.queue)], env={**os.environ, "LOG": str(self.log)}, start_new_session=True)
        try:
            until = time.monotonic() + 60
            request = None
            while time.monotonic() < until and not (request and (request / "cmdline").read_text(encoding="utf-8").startswith("sleep")):
                time.sleep(0.05)
                asked = self.log.read_text(encoding="utf-8").strip() if self.log.exists() else ""
                request = Path("/proc", asked) if asked else None
            self.assertTrue((request / "cmdline").read_text(encoding="utf-8").startswith("sleep"))
        finally:
            workers.end(held)
        until = time.monotonic() + 60
        while time.monotonic() < until and request.exists():
            time.sleep(0.05)
        self.assertFalse(request.exists())

    def test_the_end_of_a_command_that_does_not_listen(self):
        deaf = subprocess.Popen(["/bin/bash", "-c", "trap '' TERM; echo; while :; do sleep 1; done"], stdout=subprocess.PIPE, start_new_session=True)
        with deaf.stdout:
            deaf.stdout.readline()
            workers.end(deaf, patience=1)
        self.assertEqual(deaf.returncode, -9)


if __name__ == "__main__":
    unittest.main()
