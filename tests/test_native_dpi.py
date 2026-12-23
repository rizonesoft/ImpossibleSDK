"""The capture on a display with another scale: its arithmetic, and that nothing starts by accident."""
import contextlib
import datetime
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
import native_dpi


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

    def capture(self, inputs, shut=lambda: False, runs=3):
        """What becomes of a capture that takes `runs` looks, when the last input is at these ticks, one for each look."""
        at, ended = [0.0], []
        ticks = iter(inputs)
        kept = [0]

        def seen():
            kept[0] = next(ticks, kept[0])
            return kept[0], int(at[0] * 1000) + 1000
        job = mock.Mock(returncode=0)
        job.poll.side_effect = [None] * runs + [0]
        start = mock.Mock(return_value=job)
        code = native_dpi.undisturbed(start, ended.append, 1000, clock=lambda: at[0], sleep=lambda s: at.__setitem__(0, at[0] + s), seen=seen, shut=shut)
        return code, start.call_count, len(ended), at[0]

    def test_a_desktop_is_taken_after_five_quiet_minutes_and_left_at_the_first_input(self):
        code, starts, ends, seconds = self.capture([500])
        self.assertEqual((code, starts, ends), (0, 1, 0))
        self.assertGreaterEqual(seconds, 299)
        quiet = [500] * 302
        self.assertEqual(self.capture(quiet + [500, 299000])[:3], (None, 1, 1))  # somebody came back
        self.assertEqual(self.capture([n * 1000 for n in range(2000)])[:3], (None, 0, 0))  # somebody works all the time
        looks = []
        self.assertEqual(self.capture([500], shut=lambda: looks.append(1) or len(looks) > 303)[:3], (None, 1, 1))  # it locked meanwhile

    def test_no_setting_of_a_desktop_is_changed(self):
        with mock.patch.object(native_dpi, "read_scale", lambda: SimpleNamespace(least=-2, now=-2, most=3)), mock.patch.object(native_dpi, "undisturbed") as run, \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(native_dpi.on_desktop([], 60), 2)
        run.assert_not_called()
        self.assertIn("stands at 100 %, and no setting of a desktop is changed", said.getvalue())

    def test_what_the_capture_says_is_heard(self):
        # It has no console, so without the streams of its parent its first word ends it, and nobody hears why.
        with mock.patch.object(native_dpi, "read_scale", lambda: SimpleNamespace(least=-2, now=0, most=3)), mock.patch.object(native_dpi, "undisturbed", lambda start, stop, until: start()), \
                mock.patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True), mock.patch.object(native_dpi, "__file__", "-c"), tempfile.TemporaryFile("w+") as said, \
                contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            native_dpi.on_desktop(["print('a word')"], 60).wait(60)
            said.seek(0)
            self.assertEqual(said.read().strip(), "a word")

    def test_the_reference_program_is_shown_at_the_scale_of_its_display(self):
        self.assertIn("<ApplicationManifest>app.manifest</ApplicationManifest>", (ROOT / "reference/Reference.csproj").read_text(encoding="utf-8"))
        self.assertIn(">PerMonitorV2</dpiAwareness>", (ROOT / "reference/app.manifest").read_text(encoding="utf-8"))

    def test_a_capture_that_windows_enlarged_is_refused(self):
        case = {"id": "a-s150", "scale": 1.5, "effective_rasterization_scale": 1}
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            root = Path(folder) / "repo"
            (root.parent / "exe").mkdir()
            (root.parent / "exe/Reference.exe").touch()
            out = Path(folder) / "native-dpi.json"
            with mock.patch.multiple(native_dpi, ROOT=root, read_scale=lambda: SimpleNamespace(least=-2, now=0, most=3), capture=lambda *_: [case]), \
                    mock.patch.object(native_dpi.os, "name", "nt"), mock.patch.dict(sys.modules, run=mock.Mock()), mock.patch.dict(native_dpi.os.environ):
                self.assertEqual(native_dpi.main(["--display", "desktop", "--now", "--out", str(out)]), 1)
            self.assertFalse(out.exists())
        self.assertIn("a-s150: WinUI worked at 1, not at 1.5", said.getvalue())

    def test_nothing_starts_without_the_name_of_a_display(self):
        done = subprocess.run([sys.executable, str(ROOT / "reference/native_dpi.py")], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("--display", done.stdout)


if __name__ == "__main__":
    unittest.main()
