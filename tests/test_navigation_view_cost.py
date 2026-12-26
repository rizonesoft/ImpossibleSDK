"""What a list of 5,000 entries costs in ui/controls/navigation_view.c, against one of 50. It builds its own program without the checks that slow it down."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
from test_control_navigation_view import View
from test_control_scroll_view import built
from test_nav_trace import AT, PANES

MOST, TIMES = 16000, 3  # microseconds for one of them with its frame, and how much more than with a short list
WHAT = ["a key", "a step of the wheel", "another width", "the way to an entry out of sight", "a frame"]


class NavigationViewCost(unittest.TestCase):
    alone = "it measures how long a frame takes"

    def view(self, count):
        view = View(self.exe)
        self.addCleanup(lambda: self.assertEqual(view.close(), 0))
        view.events, view.heard = [], []
        view("new")
        view("brief", 1)
        self.assertTrue(view("peers")["done"])
        view("pane", PANES["Left"])
        view("place", *AT, 700, 560)
        view("many", count, 1)
        self.assertTrue(view("set")["done"])
        for n in range(1, count, 10):
            self.assertTrue(view("expand", n, 1)["done"])
        view("choose", 13)
        view("focus", 1, 0, 0, 1)
        view("time", 1000)
        return view

    def took(self, view, what):
        view.say("cost", what)
        view.pipe.stdin.flush()
        return int(view.pipe.stdout.readline())

    def test_a_long_list_costs_little_more_than_a_short_one(self):
        """The best of ten tries counts, because other programs on the same cores take their caches away; what costs more by itself has no such try."""
        with tempfile.TemporaryDirectory() as folder:
            self.exe = built("navigation_view", folder, flags=["-O2", "-fno-sanitize=all"])
            short, long = self.view(50), self.view(5000)
            for what, name in enumerate(WHAT):
                seen = []
                for _ in range(10):
                    seen.append((self.took(short, what), self.took(long, what)))
                    self.assertGreater(min(seen[-1]), 0, name)
                    if seen[-1][1] <= min(MOST, TIMES * seen[-1][0]):
                        break
                else:
                    self.fail(f"{name}, in microseconds with 50 and with 5,000 entries: {seen}")
            self.doCleanups()


if __name__ == "__main__":
    unittest.main()
