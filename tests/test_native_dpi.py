"""The capture on a display with another scale: its arithmetic, and that nothing starts by accident."""
import contextlib
import datetime
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "reference"), str(ROOT / "tools")]
import native_dpi
import private_desktop


class Scale(unittest.TestCase):
    def test_windows_counts_its_steps_from_the_one_it_recommends(self):
        # a display that recommends 150 %, stands at 100 % and offers up to 225 %
        scale = SimpleNamespace(least=-2, now=-2, most=3)
        self.assertEqual(native_dpi.percent(scale), 100)
        self.assertEqual(native_dpi.step_for(scale, 150), 0)
        self.assertEqual(native_dpi.step_for(scale, 225), 3)
        with self.assertRaises(ValueError):
            native_dpi.step_for(scale, 250)

    def test_the_last_time_is_the_next_one_on_the_clock(self):
        now = datetime.datetime(2026, 12, 23, 6, 0)
        self.assertEqual(native_dpi.seconds_until("08:30", now), 9000)
        self.assertEqual(native_dpi.seconds_until("05:00", now), 23 * 3600)

    def capture(self, inputs, shut=lambda: False, runs=9, until=1000):
        """What becomes of a capture that takes `runs` looks, when the last input is at these ticks, one for each look."""
        at, ended = [0.0], []
        ticks = iter(inputs)
        kept = [0]

        def seen():
            kept[0] = next(ticks, kept[0])
            return kept[0], int(at[0] * 1000) + 1000
        job = mock.Mock(returncode=0)
        polls = iter([None] * runs)
        job.poll.side_effect = lambda: next(polls, 0)
        start = mock.Mock(return_value=job)
        code = native_dpi.undisturbed(start, ended.append, until, clock=lambda: at[0], sleep=lambda s: at.__setitem__(0, at[0] + s), seen=seen, shut=shut)
        return code, start.call_count, len(ended), at[0]

    def test_a_desktop_is_taken_after_five_quiet_minutes_and_left_at_the_first_input(self):
        code, starts, ends, seconds = self.capture([500])
        self.assertEqual((code, starts, ends), (0, 1, 0))
        self.assertGreaterEqual(seconds, 299)
        quiet = [500] * 302
        self.assertEqual(self.capture(quiet + [500, 299000])[:3], (None, 1, 1))  # somebody came back
        self.assertEqual(self.capture([500] * 301 + [299500] * 9, until=400)[:3], (None, 1, 1))  # in the moment in which it began
        self.assertEqual(self.capture([500] * 301 + [299500], runs=0)[:3], (None, 1, 0))  # in the moment in which it ended: it is over, and not kept
        self.assertEqual(self.capture([500], until=298.5)[:3], (None, 0, 0))  # quiet at last, and the time is up
        self.assertEqual(self.capture([n * 1000 for n in range(2000)])[:3], (None, 0, 0))  # somebody works all the time
        looks = []
        self.assertEqual(self.capture([500], shut=lambda: looks.append(1) or len(looks) > 303)[:3], (None, 1, 1))  # it locked meanwhile

    def test_the_capture_never_outlives_the_one_that_watches_it(self):
        job, stop = mock.Mock(), mock.Mock()
        job.poll.return_value = None
        for trouble in (OSError("the last input cannot be read"), KeyboardInterrupt()):
            stop.reset_mock()
            with self.subTest(trouble=trouble), self.assertRaises(type(trouble)):
                native_dpi.undisturbed(lambda: job, stop, 1000, sleep=lambda _: None, seen=mock.Mock(side_effect=[(0, 400000), trouble]), shut=lambda: False)
            stop.assert_called_once_with(job)
        job.wait.side_effect = subprocess.TimeoutExpired("x", 10)
        with mock.patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True), mock.patch.object(subprocess, "run", return_value=mock.Mock(stderr="Access denied")), \
                self.assertRaisesRegex(RuntimeError, "could not be ended.*Access denied"):
            native_dpi.end_tree(job)

    def test_only_a_capture_that_nobody_disturbed_takes_the_place_of_the_last_one(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), mock.patch.object(native_dpi, "set_scale") as changed, \
                mock.patch.object(native_dpi, "read_scale", lambda: SimpleNamespace(least=-2, now=0, most=3)):
            out = Path(folder) / "native-dpi.json"
            out.write_text("old")
            for code, gives, kept in ((None, 75, "old"), (1, 1, "old"), (0, 0, "new")):
                def child(start, stop, until):
                    Path(folder, "native-dpi.json.new").write_text("new")  # it wrote before it was disturbed
                    return code
                with self.subTest(code=code), mock.patch.object(native_dpi, "undisturbed", child):
                    self.assertEqual(native_dpi.on_desktop(out, 60), gives)
                    self.assertEqual((out.read_text(), [path.name for path in Path(folder).iterdir()]), (kept, [out.name]))
            changed.assert_not_called()

    def test_no_setting_of_a_desktop_is_changed(self):
        with mock.patch.object(native_dpi, "read_scale", lambda: SimpleNamespace(least=-2, now=-2, most=3)), mock.patch.object(native_dpi, "undisturbed") as run, \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(native_dpi.on_desktop(Path("x"), 60), 2)
        run.assert_not_called()
        self.assertIn("stands at 100 %, and no setting of a desktop is changed", said.getvalue())

    def test_what_the_capture_says_is_heard(self):
        # It has no console, so without the streams of its parent its first word ends it, and nobody hears why.
        with mock.patch.object(native_dpi, "read_scale", lambda: SimpleNamespace(least=-2, now=0, most=3)), mock.patch.object(native_dpi, "undisturbed", lambda start, stop, until: start().wait(60)), \
                mock.patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True), tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile("w+") as said, \
                contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            program = Path(folder) / "child.py"
            program.write_text("print('a word')\nraise SystemExit(1)\n")
            with mock.patch.object(native_dpi, "__file__", str(program)):
                native_dpi.on_desktop(Path(folder) / "out.json", 60)
            said.seek(0)
            self.assertEqual(said.read().strip(), "a word")

    def test_the_reference_program_is_shown_at_the_scale_of_its_display(self):
        self.assertIn("<ApplicationManifest>app.manifest</ApplicationManifest>", (ROOT / "reference/Reference.csproj").read_text(encoding="utf-8"))
        found = ElementTree.parse(ROOT / "reference/app.manifest").findall(".//{http://schemas.microsoft.com/SMI/2016/WindowsSettings}dpiAwareness")
        self.assertEqual([entry.text for entry in found], ["PerMonitorV2"])

    def test_a_capture_at_another_scale_is_refused(self):
        good = {"id": "a-s150", "scale": 1.5, "host_rasterization_scale": 1.5, "effective_rasterization_scale": 1.5, "scale_mode": "native-dpi"}
        cases = [(good, 0, 0, ""), ({**good, "effective_rasterization_scale": 1}, 0, 1, "a-s150: WinUI worked at 1 on"), ({**good, "host_rasterization_scale": 1}, 0, 1, "on a window at 1,"),
                 ({**good, "scale_mode": "viewbox-vector"}, 0, 1, "drawn as viewbox-vector"),
                 ({**good, "id": "a-s100", "scale": 1, "host_rasterization_scale": 1, "effective_rasterization_scale": 1, "scale_mode": "native-1x"}, 0, 0, ""),  # what App.xaml.cs calls 100 %
                 ({**good, "scale_mode": "native-1x"}, 0, 1, "drawn as native-1x"),
                 (good, (-2, -2), 1, "changed while the capture waited"),  # the display stands at 100 % by now
                 (good, (0, -2), 1, "changed while the capture ran")]
        for case, stands, code, words in cases:
            stands = stands or (0, 0)
            now = iter(stands)
            with self.subTest(case=case, stands=stands), tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
                root = Path(folder) / "repo"
                (root.parent / "exe").mkdir()
                (root.parent / "exe/Reference.exe").touch()
                out = Path(folder) / "native-dpi.json"
                capture = mock.Mock(return_value=[case])
                system = SimpleNamespace(name="nt", environ={}, replace=os.replace, getpid=os.getpid)
                with mock.patch.multiple(native_dpi, ROOT=root, os=system, read_scale=lambda: SimpleNamespace(least=-2, now=next(now), most=3), capture=capture), \
                        mock.patch.dict(sys.modules, run=mock.Mock()):
                    self.assertEqual(native_dpi.main(["--display", "desktop", "--now", "--out", str(out)]), code)
                    self.assertEqual(system.environ["IMPOSSIBLE_REFERENCE_FONTS"], "machine")
                self.assertEqual((out.exists(), capture.call_count), (code == 0, 0 if stands[0] else 1))
                self.assertIn(words, said.getvalue())

    def test_nothing_starts_without_the_name_of_a_display(self):
        done = private_desktop.run([sys.executable, str(ROOT / "reference/native_dpi.py")], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("--display", done.stdout)


if __name__ == "__main__":
    unittest.main()
