"""The page of text boxes in the gallery without its window, and the example of the guide."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built


class TextGuideTest(unittest.TestCase):
    def test_the_example_of_the_guide(self):
        """tools/site/build.py --check holds the page to this file."""
        self.assertIn("```c from=tests/fixtures/text_guide.c\n", (ROOT / "docs/guide/drawing.md").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built("text_guide", folder)), str(ROOT / "fonts" / "selawk.ttf")], capture_output=True, text=True, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


class TextPageTest(unittest.TestCase):
    def test_the_page_of_the_gallery(self):
        """gallery --text-box without its window. Then with one step left out, or not drawn, which the program has to notice each time."""
        with tempfile.TemporaryDirectory() as folder:
            exe = built("text_page", folder)
            for fault in range(7):
                ran = private_desktop.run([str(exe), str(ROOT / "fonts" / "selawk.ttf"), str(fault)], capture_output=True, text=True, timeout=300)
                self.assertEqual(ran.returncode, int(fault > 0), f"fault {fault}: {ran.stdout}{ran.stderr}")


if __name__ == "__main__":
    unittest.main()
