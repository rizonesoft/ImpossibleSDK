"""What an edit and a step of the wheel cost in a long text. It builds its own program without the checks that slow it down."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_control_scroll_view import built
from test_control_text_box import Box


FRAME = 16000  # microseconds


def takewhile_over(limit, tries):
    """The tries up to the first one within the limit."""
    for one in tries:
        yield one
        if one < limit:
            return


class TextBoxCostTest(unittest.TestCase):
    def test_a_long_text_costs_little_more_than_a_short_one(self):
        """An edit and a step of the wheel, each with its frame: the visible lines are what costs, not the 10,000. Both are measured in one
        run, one after the other, so that a computer that is busy slows both. And both stay within a frame of 60 in a second: the middle of
        60 edits and of 60 steps, in time of the processor, of the optimized program, in the best of ten tries, because other programs on
        the same cores take their caches away. Something that costs more by itself has no such try."""
        def took(box):
            edit, wheel, more, moved = map(int, box.ask("cost", 60).split())
            self.assertTrue(edit > 0 and wheel > 0)
            self.assertEqual(more, 60)  # every letter came in
            self.assertGreaterEqual(moved, 30)  # and the wheel scrolled: every turn, or every other one where the text ends
            return edit, wheel

        with tempfile.TemporaryDirectory() as folder:
            exe, picture = built("text_box", folder, flags=["-O2", "-fno-sanitize=all"]), pathlib.Path(folder) / "picture"
            with Box(exe, picture) as short, Box(exe, picture) as long:
                for box, rows in ((short, 40), (long, 10000)):
                    box("brief", 1)("lines", 1, 1)("set", text="\n".join(f"row {n} of a text that is long" for n in range(rows)))
                    box("place", 300, 200, 100)
                for part in (0.0, 0.5, 0.97):
                    for box, size in ((short, 1200), (long, 300000)):
                        box("select", int(size * part), int(size * part))
                    more = [slow - fast for slow, fast in zip(took(long), took(short))]
                    self.assertLess(max(more), 8000, (part, more))
                    best = min(takewhile_over(FRAME, (max(took(long)) for _ in range(10))))
                    self.assertLess(best, FRAME, part)


if __name__ == "__main__":
    unittest.main()
