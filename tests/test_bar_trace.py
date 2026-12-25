"""ui/controls/scroll_bar.c does with a held button and with its thumb what a real ScrollBar did, by reference/bar_trace.json."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import private_desktop
from test_control_scroll_view import built

ONE = 65536
LATE = 45  # ms: the clock of Windows rounds the interval of 50 up to 62.5, and the recorded program answers a little later; a late click makes the next gap shorter
HELD = {"arrow_held", "arrow_left", "arrow_click", "arrow_left_early", "arrow_left_early_long", "track_held", "track_moving",
        *(f"arrow_away_{ms}" for ms in (30, 150, 250, 600, 900, 1400)), *(f"arrow_twice_{held}_{gone}" for held in (200, 800) for gone in (100, 900))}


def cut(run, press):
    """How many clicks a run may differ by: the one that the hand just missed or just caught as it left the button, for each time it did."""
    acts, n, away, times = run["acts"], -1, False, 0
    for act in acts:
        n += act["what"] == "down"
        left = act["what"] == "up" or act["x"] < 0
        times += n == press and left and not away
        away = left
    return times


class TestAsWinUIDid(unittest.TestCase):
    """`python3 tools/winvm/live.py --bar-trace <file>` records it again."""

    @classmethod
    def setUpClass(cls):
        cls.trace = json.loads((ROOT / "reference/bar_trace.json").read_text(encoding="utf-8"))
        cls.runs = {run["name"]: run for run in cls.trace["runs"]}
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("bar_replay", folder.name)

    def said(self, *lines):
        """The words of each line that the replay program answers."""
        ran = private_desktop.run([str(self.exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True, timeout=300)
        return [line.split() for line in ran.stdout.split("\n") if line.strip()]

    def play(self, run):
        """([(ms, value) that ours told], [(value, top and length of the thumb) at the start and after each act])."""
        acts = [f"act {round(act['at'])} {act['wait']} {act['what']} {round(act['x'] * ONE)} {round(act['y'] * ONE)}" for act in run["acts"]]
        rows = self.said(f"bar {run['value'] * ONE:.0f} {run['most'] * ONE:.0f} {run['viewport'] * ONE:.0f}", *acts)
        return ([(int(at), int(value) / ONE) for word, at, value in (row for row in rows if row[0] == "told")],
                [tuple(int(n) / ONE for n in row[1:]) for row in rows if row[0] == "stands"])

    def test_all_was_recorded(self):
        self.assertEqual((self.trace["scale"], self.trace["width"], self.trace["height"]), (1, 12, 200))
        self.assertEqual((HELD | {"thumb"}) - set(self.runs), set())
        self.assertEqual(sum(name.startswith("place_") for name in self.runs), 10)

    def test_where_the_thumb_stands(self):
        """WinUI puts it on whole pixels, and ours is within half of one."""
        for name, run in self.runs.items():
            with self.subTest(name):
                _, stands = self.play(run)
                self.assertAlmostEqual(stands[0][0], run["value"], delta=0.001)
                for ours, theirs in zip(stands[0][1:], run["thumb"]):
                    self.assertAlmostEqual(ours, theirs, delta=1)

    def test_where_1000_thumbs_stand(self):
        """Any height, value, range and visible part: seen or not, and to the pixel where and how long."""
        places = self.trace["places"]
        self.assertEqual(len(places), 1000)
        self.assertTrue(900 < sum(there for *_, there, _, _ in places) < 1000)
        ours = self.said(*(f"place {' '.join(str(round(n * ONE)) for n in row[:4])}" for row in places))
        for row, (_, there, top, length) in zip(places, ours, strict=True):
            with self.subTest(row):
                self.assertEqual(int(there), row[4])
                if row[4]:
                    self.assertAlmostEqual(int(top) / ONE, row[5], delta=1)
                    self.assertAlmostEqual(int(length) / ONE, row[6], delta=1)

    def test_it_grows_and_shrinks_frame_by_frame(self):
        """The width of the thumb and how much is seen of the track in every frame that WinUI drew. The clock of a recording starts up to
        two frames before WinUI hears of the pointer, so each movement has one shift of its own, and all of its frames keep to it."""
        for run in self.trace["grown"]:
            left = round(run["left"])
            ours = [(int(wide) / ONE, int(seen) / ONE) for _, _, wide, seen in self.said(f"grow {left} {left + 1100}")]
            for name, begin, end in (("grows", 0, left), ("shrinks", left, left + 1000)):
                theirs = [frame for frame in run["frames"] if begin <= frame[0] < end]
                moving = [at for at, _, seen in theirs if 0 < seen < 1]
                self.assertGreaterEqual(len(moving), 4)  # enough frames to see how it goes
                far = {shift: max(max(abs(ours[max(0, round(at) - shift)][1] - seen), abs(ours[max(0, round(at) - shift)][0] - wide) / 8) for at, wide, seen in theirs)
                       for shift in range(-4, 45)}
                shift = min(far, key=far.get)
                with self.subTest(name, left=left, shift=shift):
                    self.assertEqual((ours[begin][1], ours[end - 1][1]), (float(name == "shrinks"), float(name == "grows")))
                    for at, wide, seen in theirs:
                        our_wide, our_seen = ours[max(0, round(at) - shift)]
                        self.assertAlmostEqual(our_seen, seen, delta=0.06, msg=at)
                        self.assertAlmostEqual(our_wide, wide, delta=1, msg=at)  # WinUI lays it out on whole pixels

    def test_the_thumb_follows_the_pointer(self):
        """Along the bar, to its side, beyond an end and back: the same value after each step, and none after it was let go."""
        run = self.runs["thumb"]
        told, stands = self.play(run)
        for act, (value, top, length) in zip(run["acts"], stands[1:], strict=True):
            with self.subTest(what=act["what"], x=act["x"], y=act["y"]):
                self.assertAlmostEqual(value, act["value"], delta=0.01)
                self.assertAlmostEqual(top, act["thumb"][0], delta=1)
                self.assertAlmostEqual(length, act["thumb"][1], delta=1)
        self.assertEqual([round(value) for _, value in told], [round(value) for _, value, kind in run["told"] if kind == 5])

    def presses(self, clicks, run):
        """For each press of a run its clicks: (how far the value went, ms since the click or the act before it, whether that was an act)."""
        at_of = (lambda act: round(act["at"])) if all(isinstance(at, int) for at, _ in clicks) else (lambda act: act["at"])  # ours acts at whole milliseconds
        acts = [at_of(act) for act in run["acts"]]
        downs = [at_of(act) for act in run["acts"] if act["what"] == "down"]
        out = [[] for _ in downs]
        before = run["value"]
        for n, (at, value) in enumerate(clicks):
            act, click = max(a for a in acts if a <= at), clicks[n - 1][0] if n else -1
            out[sum(down <= at for down in downs) - 1].append((round(value - before), at - max(act, click), act > click))
            before = value
        return out

    def test_a_held_track_goes_as_far(self):
        """Past the pointer that lies still, until WinUI asks again what is under it, and then no further."""
        run = self.runs["track_held"]
        told, stands = self.play(run)
        self.assertEqual([value for _, value in told], [value for _, value, _ in run["told"]])
        self.assertEqual(stands[-1][0], run["acts"][-1]["value"])
        self.assertLess(run["told"][-1][0], run["acts"][-1]["at"] - 500)  # it ended before the hand let go

    def test_a_held_button(self):
        """The same steps, each as long after what came before it as WinUI took: at once for a press, the whole delay for its first
        repetition, an interval for the others, and no more than an interval after a pointer that comes back."""
        for name in sorted(HELD):
            run = self.runs[name]
            ours, theirs = self.presses(self.play(run)[0], run), self.presses([(at, value) for at, value, _ in run["told"]], run)
            for press, (our, their) in enumerate(zip(ours, theirs, strict=True)):
                with self.subTest(name, press=press):
                    self.assertLessEqual(abs(len(our) - len(their)), cut(run, press), (our, their))
                    for n, ((step, after, _), (their_step, their_after, act)) in enumerate(zip(our, their)):
                        self.assertEqual(step, their_step)
                        self.assertLessEqual(-50 if n and act else -20, their_after - after, (n, after, their_after))
                        self.assertLessEqual(their_after - after, LATE, (n, after, their_after))


if __name__ == "__main__":
    unittest.main()
