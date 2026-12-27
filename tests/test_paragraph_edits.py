"""ui/paragraph.c: an edit leaves what a layout from nothing would, measures only the paragraphs it touched, and changes nothing without memory."""
import os
import pathlib
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
SEGOE = pathlib.Path("C:/Windows/Fonts/segoeui.ttf" if os.name == "nt" else "/mnt/c/Windows/Fonts/segoeui.ttf")
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built


class TestParagraphEdits(unittest.TestCase):
    def test_edits_by_chance(self):
        """Five parts that do not depend on each other, two at a time."""
        with tempfile.TemporaryDirectory() as folder:
            exe = built("paragraph_edits", folder, flags=["-O1"])

            def ran(part):
                done = private_desktop.run([str(exe), str(FONTS / "selawk.ttf"), str(FONTS / "Lato-Regular.ttf"), str(part)], capture_output=True, text=True, timeout=300)
                return part, done.returncode, done.stdout

            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(list(pool.map(ran, range(5))), [(part, 0, "") for part in range(5)])

    @unittest.skipUnless(SEGOE.is_file(), "needs the fonts of Windows")
    def test_edits_of_arabic_in_filled_lines(self):
        """The letters beside an edit take other forms, also across the end of a line, and the strokes of a filled line move."""
        with tempfile.TemporaryDirectory() as folder:
            exe = built("paragraph_edits", folder, flags=["-O1"])
            for part in "5", "6":  # 6 refuses each piece of memory in turn
                done = private_desktop.run([str(exe), str(SEGOE), str(FONTS / "Lato-Regular.ttf"), part], capture_output=True, text=True, timeout=300)
                self.assertEqual((done.returncode, done.stdout), (0, ""), part)

    def test_edits_of_text_in_syllables_and_without_spaces(self):
        """A letter more can move the ones before it and part the words of a whole run anew, lines above it. In the fonts of Windows and in one that has
        none of these letters."""
        fonts = [(FONTS / "selawk.ttf", FONTS / "Lato-Regular.ttf")]
        if SEGOE.is_file():
            fonts.append((SEGOE.with_name("LeelawUI.ttf"), SEGOE.with_name("Nirmala.ttc" if SEGOE.with_name("Nirmala.ttc").is_file() else "Nirmala.ttf")))
        with tempfile.TemporaryDirectory() as folder:
            exe = built("paragraph_edits", folder, flags=["-O1"])
            for first, second in fonts:
                for part in "7", "8":  # 8 refuses each piece of memory in turn
                    done = private_desktop.run([str(exe), str(first), str(second), part], capture_output=True, text=True, timeout=300)
                    self.assertEqual((done.returncode, done.stdout), (0, ""), (first.name, part))


if __name__ == "__main__":
    unittest.main()
