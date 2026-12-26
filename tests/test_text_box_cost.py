"""What an edit and a step of the wheel cost in a long text. It builds its own program without the checks that slow it down."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_control_scroll_view import built
from test_control_text_box import CTRL, Box


MIDDLE, WORST = 8000, 16000  # microseconds: of 100, the median and the 99th


class TextBoxCostTest(unittest.TestCase):
    alone = "it measures how long an edit takes"

    def test_a_long_text_costs_little_more_than_a_short_one(self):
        """A letter, a step of the wheel and a page, each with its frame, in 10,000 lines of 50 letters: within half a frame of 60 in a second
        at the median of 100 and within a whole one at the 99th, in time of the processor, of the optimized program. The best of ten tries
        counts, because other programs on the same cores take their caches away; something that costs more by itself has no such try."""
        def took(box):
            *times, more, moved, paged = map(int, box.ask("cost", 100).split())
            self.assertTrue(min(times) > 0)
            self.assertEqual(more, 100)  # every letter came in
            self.assertGreaterEqual(moved, 30)  # and the wheel scrolled
            self.assertGreaterEqual(paged, 90)  # and each page took the caret along
            return max(times[:3]), max(times[3:])

        with tempfile.TemporaryDirectory() as folder:
            exe, picture = built("text_box", folder, flags=["-O2", "-fno-sanitize=all"]), pathlib.Path(folder) / "picture"
            with Box(exe, picture) as short, Box(exe, picture) as long:
                for box, rows in ((short, 40), (long, 10000)):
                    box("brief", 1)("lines", 1, 1)("set", text="\n".join(f"row {n:5} of a text with fifty letters in each line"[:50] for n in range(rows)))
                    box("place", 500, 300, 100)
                for part in (0.0, 0.5, 0.97):
                    for box, size in ((short, 2000), (long, 500000)):
                        box("select", int(size * part), int(size * part))
                    seen = []
                    for _ in range(10):
                        seen.append(took(long))
                        if seen[-1][0] < MIDDLE and seen[-1][1] < WORST:
                            break
                    else:
                        self.fail(f"at {part}: median and 99th {seen}, and in a short text {took(short)}")

    def test_a_paste_of_a_million_letters_and_the_way_back(self):
        """The caret is in sight after the paste and after each of 100 steps back."""
        with tempfile.TemporaryDirectory() as folder:
            exe = built("text_box", folder, flags=["-O2", "-fno-sanitize=all"])
            with Box(exe, pathlib.Path(folder) / "picture") as box:
                box("brief", 1)("lines", 1, 1)("place", 500, 300, 100)
                for n in range(99):
                    box("char", ord("a")).key("Home", CTRL)  # a key that moves ends a step
                box("long_paste", 1 << 20)
                self.assertTrue(box.done and 40 <= box.top < box.bottom <= 340, (box.top, box.bottom))
                for step in range(100):
                    self.assertTrue(box.undo, step)
                    box("do", 3)
                    self.assertTrue(40 <= box.top < box.bottom <= 340, (step, box.top, box.bottom))
                self.assertFalse(box.undo)


if __name__ == "__main__":
    unittest.main()
