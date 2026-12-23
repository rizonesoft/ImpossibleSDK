"""ui/paragraph.c: an edit leaves what a layout from nothing would, measures only the paragraphs it touched, and changes nothing without memory."""
import pathlib
import subprocess
import tempfile
import unittest

from tests.test_control_scroll_view import built

FONTS = pathlib.Path(__file__).resolve().parent.parent / "fonts"


class TestParagraphEdits(unittest.TestCase):
    def test_edits_by_chance(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = built("paragraph_edits", folder)
            ran = subprocess.run([str(exe), str(FONTS / "selawk.ttf"), str(FONTS / "Lato-Regular.ttf")], capture_output=True, text=True, timeout=300)
        self.assertEqual((ran.returncode, ran.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
