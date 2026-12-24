"""ui/controls/scroll_view.c on the kit's engine; the movement itself is held in test_scroller.py and test_scroll_trace.py."""
import pathlib
import sys
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import private_desktop

sys.path.insert(0, str(ROOT / "tests"))
from native_fixture import built


class TestControlScrollView(unittest.TestCase):
    def test_scroll_view_states_input_painting_and_peer(self):
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built("scroll_view", folder))], capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stdout)


if __name__ == "__main__":
    unittest.main()
