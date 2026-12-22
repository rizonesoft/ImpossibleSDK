"""The capture on a display with another scale: its arithmetic, and that nothing starts by accident."""
import datetime
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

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

    def test_nothing_starts_without_the_name_of_a_display(self):
        done = subprocess.run([sys.executable, str(ROOT / "reference/native_dpi.py")], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("--display", done.stdout)


if __name__ == "__main__":
    unittest.main()
