"""ui/paragraph.c: an edit leaves what a layout from nothing would, measures only the paragraphs it touched, and changes nothing without memory."""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
sys.path.insert(0, str(ROOT / "tests"))
from native_fixture import built


class TestParagraphEdits(unittest.TestCase):
    def test_edits_by_chance(self):
        """Five parts that do not depend on each other, two at a time."""
        with tempfile.TemporaryDirectory() as folder:
            exe = built("paragraph_edits", folder, "-O1")

            def ran(part):
                done = subprocess.run([str(exe), str(FONTS / "selawk.ttf"), str(FONTS / "Lato-Regular.ttf"), str(part)], capture_output=True, text=True, timeout=300)
                return part, done.returncode, done.stdout

            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(list(pool.map(ran, range(5))), [(part, 0, "") for part in range(5)])


if __name__ == "__main__":
    unittest.main()
