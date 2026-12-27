"""Heavy work takes a place in the computer's shared queue, once."""
import argparse
import contextlib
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
        done = subprocess.run([sys.executable, *map(str, command)], capture_output=True, text=True, timeout=300,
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

    def program(self, files):
        program = self.queue.parent / "Program"
        (program / "tests").mkdir(parents=True)
        for n in range(files):
            (program / f"tests/test_{n}.py").write_text("", encoding="utf-8")
        return program

    def test_a_long_suite_never_holds_one_place(self):
        """The build asks for a place without the tests. Inside of a place the same command is refused, before anything is built, with the one to give instead."""
        program = self.program(app_build.FEW + 1)
        whole = [ROOT / "tools/app_build.py", program, "--any-sdk"]
        done, asked = self.run_it(*whole)
        self.assertEqual((done.returncode, len(asked)), (7, 1), done.stdout + done.stderr)
        self.assertTrue(asked[0].endswith("--any-sdk --no-test"), asked)
        done, asked = self.run_it(*whole, BOSUN_SLOT="1")
        self.assertEqual((done.returncode, asked), (1, []))
        self.assertRegex(done.stderr, rf"\n    bosun run -- \S+ -B {re.escape(str(ROOT / 'tools/app_build.py'))} {re.escape(str(program))} --any-sdk --no-test\n")
        self.assertRegex(done.stderr, r"\n    IMPOSSIBLE_BUILD=\S+ IMPOSSIBLE_SDK_DIR=\S+ bosun run -- \S+ -B -m unittest discover -s \S+ -p test_0\.py\n")
        done, asked = self.run_it(*whole, "--in-one-place", "a release")
        self.assertEqual((done.returncode, len(asked)), (7, 1))
        self.assertTrue(asked[0].endswith("--in-one-place a release"), asked)
        done, asked = self.run_it(*whole, "--in-one-place", " ")
        self.assertEqual((done.returncode, asked), (1, []))
        (program / "tests/test_0.py").unlink()
        done, asked = self.run_it(*whole)
        self.assertEqual((done.returncode, [one.endswith("--any-sdk") for one in asked]), (7, [True]))  # a short suite stays with its build

    def test_each_test_file_has_a_place_and_one_that_fails_stops_no_other(self):
        program = self.program(3)
        files = sorted((program / "tests").glob("test_*.py"))
        args = argparse.Namespace(any_sdk=True, out=None)
        for bad, last in ((None, "--after-tests"), ("test_1.py", "-v")):
            asked = []

            def run(command, **how):
                asked.append([str(part) for part in command])
                return subprocess.CompletedProcess(command, 1 if bad in command else 0)
            with self.subTest(bad), mock.patch.dict(os.environ, BOSUN_SLOT="", GITHUB_ACTIONS=""), mock.patch.object(workers.shutil, "which", return_value="bosun"), \
                    mock.patch.object(app_build.subprocess, "run", run), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(app_build.in_short_places(program, program / "build", ROOT, files, args), int(bad is not None))
            self.assertEqual((asked[0][-1], asked[-1][-1]), ("--no-test", last))
            tests = [one for one in asked if "unittest" in one]
            self.assertEqual([(one[:3], next(part for part in one if part.endswith(".py"))) for one in tests], [(["bosun", "run", "--"], file.name) for file in files])
            self.assertEqual("test_1.py" in said.getvalue(), bad is not None)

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
