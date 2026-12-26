"""The live pass: CI's live job is its proof, and tools/winvm/live.py runs it in the test machine on request."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winvm"), str(ROOT / "scripts")]
import build_scope
import live

SETTINGS = {"name": "machine", "path": "D:\\machine", "avoid": ["other"]}


class LivePass(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repo"
        (self.root / "reference").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "reference/App.xaml.cs").write_text("one")
        (self.root / "tests/test_live.py").write_text("one")
        (self.root / "other.txt").write_text("one")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, timeout=300)
        self.work = Path(folder.name) / "work"
        self.work.mkdir()
        patch = mock.patch.object(live, "there", str)
        patch.start()
        self.addCleanup(patch.stop)
        self.commands = []

    def machine(self, code, result):
        def run(command, out):
            self.commands.append(command)
            out.mkdir()
            return code, result
        return run

    def attempt(self, code, result, floor=live.FLOOR_MB):
        return live.attempt(self.root, SETTINGS, floor, machine=self.machine(code, result), now=lambda: 1000.0,
                            packer=lambda root: self.work)

    def test_the_live_job_is_the_proof_and_a_failure_in_it_is_red(self):
        workflow = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        job = workflow[workflow.index("\n  live:\n"):]
        self.assertIn("run: python reference/live_job.py\n", job)
        self.assertNotIn("continue-on-error", job)
        parts = ", ".join(f'"{i}/{build_scope.LIVE}"' for i in range(1, build_scope.LIVE + 1))
        self.assertIn(f"part: [{parts}]\n", job)
        self.assertIn("IMPOSSIBLE_LIVE_PART: ${{ matrix.part }}\n", job)

    def test_each_trace_can_be_asked_for_and_is_explained(self):
        """An option that is missing for one of them stops every use of the program."""
        for name in live.PARTS:
            self.assertIn(f"live.py --{name}-trace FILE", live.__doc__)
            with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as ended:
                live.main([f"--{name}-trace", "a file", "--no-such-option"])
            self.assertEqual(ended.exception.code, 2)
            self.assertIn("unrecognized arguments: --no-such-option\n", said.getvalue())

    def test_every_live_test_is_in_one_part_and_the_parts_are_alike(self):
        sys.path[:0] = [str(ROOT / "reference"), str(ROOT / "tests")]
        import live_job
        import test_live
        suite = unittest.defaultTestLoader.loadTestsFromModule(test_live)
        whole = [test.id() for test in live_job.dealt(suite, "1/1")]
        parts = [[test.id() for test in live_job.dealt(suite, f"{part}/3")] for part in (1, 2, 3)]
        self.assertEqual(sorted(whole), sorted(name for part in parts for name in part))
        known = live_job.took()
        self.assertGreater(len(known), 40)
        loads = [sum(known.get(name.rpartition(".")[2], live_job.NEW) for name in part) for part in parts]
        loads[0] += live_job.CAPTURE
        self.assertLess(max(loads), min(loads) * 1.25)
        with self.assertRaises(ValueError):
            live_job.dealt(suite, "3/2")

    def test_a_pass_outside_the_test_machine_is_refused_unless_asked_for(self):
        sys.path.insert(0, str(ROOT / "reference"))
        import live_job
        env = {k: v for k, v in os.environ.items() if k not in ("IMPOSSIBLE_DISPLAY", "IMPOSSIBLE_REFERENCE_EXE")}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(live_job, "live_pass") as started:
            self.assertEqual(live_job.main(), 1)
        started.assert_not_called()

    def test_a_skipped_live_test_fails_the_pass(self):
        sys.path.insert(0, str(ROOT / "reference"))
        import live_job

        class Passes(unittest.TestCase):
            def test_it(self):
                pass

        class Skips(unittest.TestCase):
            @unittest.skip("not here")
            def test_it(self):
                pass
        with mock.patch.object(live_job, "differences", return_value=[]), \
                mock.patch.dict(os.environ, {"CI": "true", "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}), \
                mock.patch.dict(sys.modules, {"test_live": mock.Mock(), "test_ci_input": mock.Mock()}), \
                mock.patch("sys.stdout", io.StringIO()) as said:
            for case, want in ((Passes, 0), (Skips, 1)):
                suite = unittest.TestSuite([case("test_it")])
                with mock.patch.object(unittest.defaultTestLoader, "loadTestsFromModule", return_value=suite):
                    self.assertEqual(live_job.live_pass(mock.Mock(), "Reference.exe"), want)
            self.assertIn("time: test_it 0\n", said.getvalue())
            old = mock.Mock(spec=["testsRun", "skipped", "wasSuccessful"], testsRun=1, skipped=[], wasSuccessful=lambda: True)  # of Python 3.11, which times nothing
            with mock.patch.object(unittest.TextTestRunner, "run", return_value=old), \
                    mock.patch.object(unittest.defaultTestLoader, "loadTestsFromModule", return_value=unittest.TestSuite([Passes("test_it")])):
                self.assertEqual(live_job.live_pass(mock.Mock(), "Reference.exe"), 0)
            suite, run = unittest.TestSuite([Passes("test_it")]), mock.Mock()
            with mock.patch.object(unittest.defaultTestLoader, "loadTestsFromModule", return_value=suite), mock.patch.dict(os.environ, IMPOSSIBLE_LIVE_PART="2/3"):
                self.assertEqual(live_job.live_pass(run, "Reference.exe"), 0)
            run.run_reference.assert_not_called()  # the first machine captures the store

    def test_one_named_test_runs_alone_and_a_wrong_name_is_refused(self):
        sys.path.insert(0, str(ROOT / "reference"))
        import live_job
        import test_live
        suite = unittest.defaultTestLoader.loadTestsFromModule(test_live)
        self.assertEqual([t.id().rpartition(".")[2] for t in live_job.named(suite, ["test_live_menu_keys"])], ["test_live_menu_keys"])
        with self.assertRaisesRegex(ValueError, "no live test is named test_nothing"):
            live_job.named(suite, ["test_live_menu_keys", "test_nothing"])
        live.attempt(self.root, SETTINGS, machine=self.machine(0, {}), packer=lambda root: self.work, only=["test_live_menu_keys"])
        command = self.commands[-1]
        self.assertEqual(command[command.index("-Command") + 1], live.LIVE_JOB + " test_live_menu_keys")

    def test_a_pass_that_the_machine_cut_off_says_so(self):
        for limit, said in ((0, True), (270, False)):
            with mock.patch.object(live, "HARD_SECONDS", limit), mock.patch("sys.stdout", io.StringIO()) as out:
                self.assertEqual(self.attempt(3, {}), 1)
            self.assertEqual("name one test with --only" in out.getvalue(), said)

    def test_not_now_is_neither_passed_nor_failed(self):
        for code, result in ((75, {}), (75, {"outcome": "not-now", "reason": "other is Running"}), (4, {})):
            self.assertEqual(self.attempt(code, result), 75)
        self.assertEqual(live.attempt(self.root, {}, machine=None, packer=None), 75)

    def test_nothing_but_a_run_that_exits_0_is_a_pass(self):
        for code, result in ((0, {}), (3, {}), (1, {"outcome": "ran", "exit": 1}), (0, {"outcome": "ran"}),
                             (75, {"outcome": "ran", "exit": 75}), (4, {"outcome": "ran", "exit": 4}), (0, {"outcome": "ran", "exit": 1})):
            self.assertEqual(self.attempt(code, result), 1, (code, result))
        self.assertEqual(self.attempt(0, {"outcome": "ran", "exit": 0}), 0)

    def test_the_memory_target_holds_for_the_first_30_minutes_of_a_wait(self):
        self.assertEqual([live.floor_mb(t) for t in (0, 1799, 1800)], [5120, 5120, 0])
        with mock.patch.object(live.shutil, "which", return_value="bosun"):
            self.attempt(75, {}, floor=0)
        command = self.commands[-1]
        self.assertEqual(command[command.index("--min-avail-mb") + 1], "0")

    @unittest.skipIf(os.name == "nt", "the machine is started from WSL")
    def test_the_line_for_a_slot_does_not_use_up_the_time_of_the_build(self):
        tools = self.root / "tools-of-the-test"
        tools.mkdir()
        for name, text in (("bosun", "sleep 2\nshift 2\nexec \"$@\"\n"), ("dotnet.exe", "exec sleep $(cat slow)\n")):
            (tools / name).write_text("#!/bin/sh\n" + text)
            (tools / name).chmod(0o755)
        with mock.patch.dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}"):
            (self.root / "slow").write_text("0")
            live.publish(self.root, "out", seconds=1)
            (self.root / "slow").write_text("30")
            with self.assertRaises(subprocess.CalledProcessError):
                live.publish(self.root, "out", seconds=1)

    def test_the_packed_program_is_rebuilt_only_when_the_reference_changes(self):
        before = live.reference_digest(self.root, live.files(self.root))
        (self.root / "other.txt").write_text("two")
        self.assertEqual(live.reference_digest(self.root, live.files(self.root)), before)
        for name in ("selawk.ttf", "selawksb.ttf"):
            font = self.root / "fonts" / name
            font.parent.mkdir(exist_ok=True)
            font.write_bytes(b"font")
            self.assertNotEqual(live.reference_digest(self.root, live.files(self.root)), before)
            before = live.reference_digest(self.root, live.files(self.root))
        icon = self.root / "icons/regular/Search.svg"
        icon.parent.mkdir(parents=True)
        icon.write_text("icon")
        sources = self.work / "source"
        live.copy_reference_sources(self.root, sources, live.files(self.root))
        self.assertEqual((sources / "icons/regular/Search.svg").read_text(), "icon")
        self.assertTrue((sources / "reference/App.xaml.cs").is_file())
        self.assertFalse((sources / "other.txt").exists())
        self.assertNotEqual(live.reference_digest(self.root, live.files(self.root)), before)
        before = live.reference_digest(self.root, live.files(self.root))
        (self.root / "reference/App.xaml.cs").write_text("two")
        self.assertNotEqual(live.reference_digest(self.root, live.files(self.root)), before)

    def test_the_turn_is_taken_in_bosun_where_it_is_and_directly_where_it_is_not(self):
        with mock.patch.object(live.shutil, "which", return_value="bosun"):
            self.attempt(75, {})
        with mock.patch.object(live.shutil, "which", return_value=None):
            self.attempt(75, {})
        queued, direct = self.commands
        self.assertEqual(queued[:6], ["bosun", "run", "--ns", "Bosun.VM", "--slots", "1"])
        self.assertIn("--or-skip", queued)
        self.assertEqual(direct[0], "powershell.exe")
        for command in self.commands:
            self.assertEqual(command[command.index("-Avoid") + 1], "other")
        self.assertLess(live.HARD_SECONDS, 300)
        self.assertLess(live.TURN_SECONDS, 360)

    def test_a_new_run_never_reads_an_old_result(self):
        def silent(command, out):
            return live.run_machine([sys.executable, "-c", "pass"], out)
        code = live.attempt(self.root, SETTINGS, machine=silent, packer=lambda root: self.work)
        self.assertEqual(code, 1)

    @unittest.skipUnless(live.fcntl, "a pass runs from WSL")
    def test_one_attempt_of_a_checkout_at_a_time(self):
        with live.alone(self.root) as first, live.alone(self.root) as second:
            self.assertTrue(first)
            self.assertFalse(second)
        with live.alone(self.root) as again:
            self.assertTrue(again)

    def test_live_job_reports_first_changed_script_event_without_dropping_it(self):
        sys.path.insert(0, str(ROOT / "reference"))
        import live_job
        with tempfile.TemporaryDirectory() as tmp:
            event = {"Step": "0:pointer_click", "Event": "PointerEntered", "PointerType": "Mouse"}
            for name, events in (("fresh", [event, event]), ("store", [event])):
                (Path(tmp) / name).mkdir()
                case = {"id": "a", "script_log": {"Events": events}}
                (Path(tmp) / name / "cases.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
            self.assertEqual(live_job.differences(Path(tmp) / "fresh", Path(tmp) / "store"),
                             ["a: script_log differs at Events[1] (expected end, got 0:pointer_click PointerEntered Mouse)"])

            case["script_log"] = {"Events": [event], "CaptionTrace": [], "SearchDrag": None}
            (Path(tmp) / "fresh/cases.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
            self.assertEqual(live_job.differences(Path(tmp) / "fresh", Path(tmp) / "store"),
                             ["a: script_log differs in CaptionTrace, SearchDrag"])

    def test_live_job_differences_catches_a_capture_that_stopped_waiting_for_its_transition(self):
        sys.path.insert(0, str(ROOT / "reference"))
        import live_job
        with tempfile.TemporaryDirectory() as tmp:
            for name, awaited in (("fresh", False), ("store", True)):
                (Path(tmp) / name).mkdir()
                case = {"id": "a", "control": "Button", "storyboard_awaited": awaited}
                (Path(tmp) / name / "cases.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
            self.assertEqual(live_job.differences(Path(tmp) / "fresh", Path(tmp) / "store"), ["a: storyboard_awaited differs"])

    def test_live_job_differences_catches_extra_captured_case(self):
        sys.path.insert(0, str(ROOT / "reference"))
        import live_job, zlib
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "fresh"
            store = Path(tmp) / "store"
            fresh.mkdir()
            store.mkdir()
            (store / "cases.json").write_text(json.dumps({"cases": []}), encoding="utf-8")
            (fresh / "cases.json").write_text(json.dumps({"cases": [{"id": "new-unstored-case"}]}), encoding="utf-8")
            found = live_job.differences(fresh, store)
            self.assertIn("new-unstored-case: not in store", found)

            # Accent frames: accept different guest accent color in the same silhouette, reject a blank frame.
            w, h = 8, 6
            bg = bytes([32, 32, 32, 255])
            def make_box(color):
                buf = bytearray(bg * (w * h))
                for y in range(1, 5):
                    for x in range(2, 6):
                        buf[(y * w + x) * 4 : (y * w + x) * 4 + 4] = color
                return bytes(buf)
            want_px = make_box(bytes([200, 100, 50, 255]))
            alt_color_px = make_box(bytes([50, 120, 220, 255]))
            blank_px = bg * (w * h)
            case = {"id": "accent-Normal-Dark", "control": "accent", "width": w, "height": h, "file": "acc.bgra"}
            (store / "cases.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
            (store / "acc.bgra.z").write_bytes(zlib.compress(want_px))
            (fresh / "cases.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
            (fresh / "acc.bgra").write_bytes(alt_color_px)
            self.assertEqual(live_job.differences(fresh, store), [])
            (fresh / "acc.bgra").write_bytes(blank_px)
            blank_found = live_job.differences(fresh, store)
            self.assertTrue(any("accent frame is blank" in m for m in blank_found), blank_found)
            # Zero-alpha accent frame must be rejected.
            zero_alpha = bytearray(want_px)
            for k in range(3, len(zero_alpha), 4):
                zero_alpha[k] = 0
            (fresh / "acc.bgra").write_bytes(bytes(zero_alpha))
            alpha_found = live_job.differences(fresh, store)
            self.assertTrue(any("accent alpha differs" in m for m in alpha_found), alpha_found)
            # An ordinary control whose ID starts with "accent-" must NOT receive the accent exception.
            non_accent = {"id": "accent-label", "control": "Button", "case_group": "button", "width": w, "height": h, "file": "acc.bgra"}
            (store / "cases.json").write_text(json.dumps({"cases": [non_accent]}), encoding="utf-8")
            (fresh / "cases.json").write_text(json.dumps({"cases": [non_accent]}), encoding="utf-8")
            (fresh / "acc.bgra").write_bytes(alt_color_px)
            non_acc_found = live_job.differences(fresh, store)
            self.assertTrue(any("pixels differ" in m for m in non_acc_found), non_acc_found)

    @unittest.skipUnless(os.name != "nt", "POSIX process-group teardown test")
    def test_timeout_kills_whole_process_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "child.pid"
            script = (
                "import subprocess, sys, time; "
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)']); "
                f"open({str(pid_file)!r}, 'w').write(str(p.pid)); "
                "time.sleep(600)"
            )
            with self.assertRaises(subprocess.TimeoutExpired):
                live._run_with_tree_kill([sys.executable, "-c", script], cwd=tmp, timeout=1.0, check=True)
            if pid_file.is_file():
                child_pid = int(pid_file.read_text().strip())
                deadline = time.monotonic() + 60
                gone = False
                while time.monotonic() < deadline:
                    stat_path = Path(f"/proc/{child_pid}/stat")
                    if stat_path.parent.is_dir():
                        try:
                            stat = stat_path.read_text(encoding="utf-8")
                            rparen = stat.rfind(")")
                            if rparen != -1 and stat[rparen + 2 : rparen + 3] == "Z":
                                gone = True
                                break
                        except (FileNotFoundError, ProcessLookupError):
                            # The child can exit between opening and reading /proc/PID/stat.
                            gone = True
                            break
                    try:
                        os.kill(child_pid, 0)
                    except ProcessLookupError:
                        gone = True
                        break
                    time.sleep(0.02)
                self.assertTrue(gone, f"grandchild pid {child_pid} still alive after process-group kill")

    def test_the_pack_leaves_the_symbols_out_that_the_program_does_not_show(self):
        """Copied one by one to a Windows disk, they kept a pass from starting for minutes (2026-12-22)."""
        names = ["icons/regular/Calculator.svg", "icons/regular/Search.20.svg", "icons/more/Cube.svg", "icons/final-filled.png", "icons/source/core.py",
                 "reference/run.py", "docs/a.svg"]
        self.assertEqual(live.packed(names), ["icons/regular/Calculator.svg", "icons/regular/Search.20.svg", "icons/source/core.py", "reference/run.py", "docs/a.svg"])

    def test_the_pack_holds_the_symbols_that_a_live_test_reads(self):
        """The button tests read theirs from the tree, and stopped in the test machine before they compared a thing (2026-12-25)."""
        import button_window
        listed = live.files(live.ROOT)
        names = live.packed(listed, live.symbols_said(live.ROOT, listed))
        for ending in (".svg", ".20.svg"):
            self.assertIn(f"icons/regular/{button_window.SYMBOL}{ending}", names)
        self.assertLess(sum(name.startswith("icons/") and name.endswith(".svg") for name in names), 200)

    def test_the_other_job_brings_its_file_back(self):
        def ran(command, out):
            self.commands.append(command)
            out.mkdir(parents=True)
            (out / "native-dpi.json").write_text("{}")
            return 0, {"outcome": "ran", "exit": 0}
        wanted = self.root / "got.json"
        self.assertEqual(live.attempt(self.root, SETTINGS, machine=ran, packer=lambda root: self.work, native_dpi=wanted), 0)
        self.assertIn(live.NATIVE_DPI, self.commands[-1])
        self.assertEqual(wanted.read_text(), "{}")

    def test_a_recording_is_made_in_parts(self):
        """The first part begins the file and each other one adds to it; what a failed one leaves goes beside it. It is packed without the tests."""
        packed, wanted = [], self.root / "trace.json"
        beside = self.root / "trace.json.failed"

        def record(part, code, said):
            def ran(command, out):
                self.commands.append(command)
                out.mkdir(parents=True)
                if said is not None:
                    (out / "scroll-trace.json").write_text(json.dumps(said))
                return code, {"outcome": "ran", "exit": code}
            got = live.attempt(self.root, SETTINGS, machine=ran, packer=lambda root, tests=True: packed.append(tests) or self.work, trace=("scroll", part, wanted))
            self.assertIn(live.TRACE.format("scroll", part), self.commands[-1])
            return got
        self.assertEqual(record(1, 1, None), 1)
        self.assertFalse(wanted.exists() or beside.exists())
        self.assertEqual(record(1, 0, {"scale": 1, "runs": [1, 2], "states": []}), 0)
        self.assertEqual(record(2, 1, {"scale": 1, "runs": [9], "states": []}), 1)
        self.assertEqual(json.loads(beside.read_text())["runs"], [9])
        self.assertEqual(json.loads(wanted.read_text())["runs"], [1, 2])
        self.assertEqual(record(2, 0, {"scale": 1, "runs": [3], "states": ["on"]}), 0)
        self.assertEqual(json.loads(wanted.read_text()), {"scale": 1, "runs": [1, 2, 3], "states": ["on"]})
        with self.assertRaisesRegex(RuntimeError, "scale is 1, and 2 in part 2"):
            record(2, 0, {"scale": 2, "runs": [4], "states": []})
        self.assertEqual(json.loads(wanted.read_text())["runs"], [1, 2, 3])
        wanted.unlink()
        self.assertEqual(record(3, 0, {"scale": 1, "runs": [7], "states": []}), 0)  # one part, alone
        self.assertEqual(json.loads(wanted.read_text())["runs"], [7])
        self.assertEqual(set(packed), {False})

    def test_the_parts_come_one_after_the_other(self):
        done = []

        def turns(given, trace=None):
            done.append(trace)
            return live.NOT_NOW if len(done) == 2 else 0
        with mock.patch.object(live, "turns", turns), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(live.main(["--scroll-trace", "x.json"]), live.NOT_NOW)
            self.assertIn("--from-part 2", said.getvalue())
            file = self.root / "x.json"
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):  # refused before the machine has worked for nothing
                live.main(["--scroll-trace", str(file), "--from-part", "2"])
            file.write_text("{}")
            self.assertEqual(live.main(["--scroll-trace", str(file), "--from-part", "2"]), 0)
            self.assertEqual(live.main(["--scroll-trace", "alone.json", "--part", "3"]), 0)
        self.assertEqual([trace[:2] for trace in done], [("scroll", 1), *(("scroll", part) for part in (2, *range(2, live.PARTS["scroll"] + 1), 3))])

    def test_pack_carries_every_binary_the_live_tests_ask_for(self):
        """A live test that asks for a binary the pack leaves out fails on the machine (2026-12-09: test-text.exe and
        test-input-focus.exe were missing), so the pack list is read from tests/test_live.py, not kept by hand."""
        root = Path(__file__).resolve().parents[1]
        wanted = live.live_test_binaries(root)
        for name in ("control-shots.exe", "test-controls.exe", "test-panels.exe", "test-resources.exe", "test-text.exe",
                     "test-input-focus.exe", "test-window-input.exe"):
            self.assertIn(name, wanted)
        self.assertIn("gallery.exe", live.live_sample_binaries(root))
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "tests").mkdir()
            (Path(td) / "tests" / "test_live.py").write_text(
                'a = _test_binary("brand-new.exe")\nb = _test_binary( "other-one.exe", root=x)\n', encoding="utf-8")
            self.assertEqual(live.live_test_binaries(td), ["brand-new.exe", "other-one.exe"])


if __name__ == "__main__":
    unittest.main()
