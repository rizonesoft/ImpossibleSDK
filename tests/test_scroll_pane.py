"""ui/scroll_pane.c, which joins a scroll view and its two bars, and the page of the gallery that shows a list with it."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import private_desktop
from test_control_scroll_view import built


class TestScrollPane(unittest.TestCase):
    def test_every_way_of_scrolling_moves_the_view_and_its_bars(self):
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built("scroll_pane", folder)), str(ROOT / "fonts/selawk.ttf")], capture_output=True, text=True, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


if __name__ == "__main__":
    unittest.main()
