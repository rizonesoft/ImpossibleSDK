"""ui/controls/scroll_view.c moves as a real ScrollView did, by the recording in reference/scroll_trace.json."""
import json
import pathlib
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import scroll_replay
from test_control_scroll_view import built

RUNS = {*scroll_replay.WHEEL, *scroll_replay.TOUCH, "zoom_2", "scroll_400", "scroll_1900", "velocity_1000", "velocity_edge", "touch_over_and_back", "snap_wheel_after_rest", "snap_scroll_Default", "snap_scroll_Ignore", "snap_key_page",
        *(f"key_{ctrl}{key}" for ctrl in ("", "ctrl_") for key in scroll_replay.KEYS),
        *(f"nest_{mode}_{act}" for mode in scroll_replay.CHAINS for act in ("wheel_at_end", "wheel_near_end", "drag_at_end", "drag_near_end", "fling_to_end")),
        *(f"key_{way}_{ctrl}{key}" for way in ("rtl", "sideways", "rtl_sideways", "upright") for ctrl in ("", "ctrl_") for key in scroll_replay.KEYS),
        *(f"nest_key_{near}_{end}_{key}" for near in ("at", "near") for end, keys in (("end", ("Down", "PageDown", "End")), ("start", ("Up", "PageUp", "Home"))) for key in keys),
        "nest_disabled_wheel", "nest_disabled_drag", *(f"nest_edge_{end}_{way}" for end in ("first", "last") for way in (10, 20, 40))}


class TestAsWinUIMoved(unittest.TestCase):
    """reference/scroll_trace.json holds what a real ScrollView did; `python3 tools/winvm/live.py --scroll-trace <file>` records it again."""

    @classmethod
    def setUpClass(cls):
        cls.trace = json.loads((ROOT / "reference" / "scroll_trace.json").read_text(encoding="utf-8"))
        cls.runs = {run["name"]: run for run in cls.trace["runs"]}
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("scroll_replay", folder.name)
        cls.waits = scroll_replay.waits(cls.trace)

    def test_every_run_is_there(self):
        self.assertEqual(RUNS - set(self.runs), set())
        self.assertEqual([name for name, run in self.runs.items() if scroll_replay.held_up(run)], [], "the computer that recorded was held up")
        for name, run in self.runs.items():
            # A key for a direction that the view has not, and a chain that is forbidden: these move nothing.
            still = name == "nest_Never_wheel_at_end" or name.startswith("key_") and name.endswith(
                {"sideways": ("_Up", "_Down", "_PageUp", "_PageDown"), "upright": ("_Left", "_Right")}.get(
                    "sideways" if "sideways_" in name else name.split("_")[1], ()))
            if still:
                self.assertEqual({tuple(frame[1:]) for frame in run["frames"]}, {tuple(run["frames"][0][1:])}, name)
            else:
                self.assertGreater(len(run["frames"]), 3 if name.startswith("nest_") else 15, name)

    def test_each_movement(self):
        with ThreadPoolExecutor(2) as pool:
            found = pool.map(lambda run: scroll_replay.compare(self.exe, self.trace, run, self.waits[run["name"]]), self.runs.values())
            for run, (away, late, where) in zip(self.runs.values(), found):
                with self.subTest(run["name"]):
                    self.assertLessEqual(away, scroll_replay.allowed(run), f"{late} ms late, WinUI and ours: {where}")

    def test_ours_begins_at_once(self):
        """Ours is never later than its input: only the real view waits for the compositor of Windows, and by the recording for how long."""
        for run in self.runs.values():
            if len(run["frames"]) > 1:
                with self.subTest(run["name"]):
                    begins, contact = scroll_replay.begins(self.exe, self.trace, run), any(word in ("touch", "pen") for _, word, _ in scroll_replay.steps(run))
                    # A finger moves nothing before it is told from a tap, and then with the step that tells it.
                    causes = run["inputs"] if contact else run["inputs"][:1]
                    self.assertIsNotNone(begins, "ours never moves")
                    self.assertTrue(any(0 <= begins - at <= 4 for at in causes), f"{begins} ms, inputs {causes}")

    def test_a_frame_too_early_or_too_late_is_told(self):
        """One time counts for each run, and it comes from the recording: one frame beside it, ours no longer fits."""
        for name in ("wheel_down", "wheel_three", "key_PageDown", "key_ctrl_End", "scroll_1900", "zoom_2", "snap_key_page", "touch_slow", "touch_over_the_top"):
            run, waited, frame = self.runs[name], self.waits[name], 48 if name.startswith("touch") else 16  # a finger is allowed more, see allowed()
            for off in (-frame, frame):
                moved = [(first, late + off) for first, late in waited]
                self.assertGreater(scroll_replay.compare(self.exe, self.trace, run, moved)[0], scroll_replay.allowed(run), f"{name}, {off} ms off")

    def test_what_a_screen_reader_is_told(self):
        asked = list(scroll_replay.provider(self.exe, self.trace))
        self.assertEqual([what for what, _, _ in asked], list(scroll_replay.ASKED))
        stood = None
        for what, (*real_words, px, py, sx, sy, x, y), (*words, our_px, our_py, our_sx, our_sy, our_x, our_y) in asked:
            with self.subTest(what):
                self.assertEqual(words, real_words)
                if what == "scroll large both":
                    # Asked for both directions at once, WinUI works the second out from the place before the first and so loses it. Ours goes both ways.
                    self.assertEqual(x, stood, "WinUI's went that way too")
                    x += self.trace["width"]
                    px = 100 * x / (self.trace["content_width"] - self.trace["width"])
                for real, ours, most in ((px, our_px, .1), (py, our_py, .1), (sx, our_sx, .01), (sy, our_sy, .01), (x, our_x, 1), (y, our_y, 1)):
                    self.assertAlmostEqual(ours, real, delta=most)
            stood = x
        self.assertGreater(len({real[-2:] for _, real, _ in asked}), 3, "the recording holds a view that never moved")

    def test_which_bars_show(self):
        """The same bars in the same order. The real one is later by what its compositor and timers take, and ours at most by a frame."""
        real, ours, fades, square = scroll_replay.bars(self.exe, self.trace)
        self.assertEqual([what for _, what in ours], [what for _, what in real])
        self.assertEqual({"mouse", "touch", "none", "square between", "square whole", "square none"}, {what for _, what in real})
        for (at, what), (our_at, _) in zip(real, ours):
            self.assertTrue(-16 <= at - our_at <= scroll_replay.LATEST, f"{what}: WinUI at {at:.0f} ms, ours at {our_at}")
        self.assertEqual(len(fades), 4)
        for fade in fades:
            with self.subTest(fade=fade):
                self.assertLessEqual(scroll_replay.fades_apart(fade, square), .04)
                still = {at: .5 if 0 < one < 1 else one for at, one in square.items()}
                self.assertGreater(scroll_replay.fades_apart(fade, still), .1, "a fade that stops half way is told")

    def test_a_movement_that_is_another_one_is_told(self):
        """Each kind of run, played as if something else had been done."""
        for name, other in (("wheel_down", "wheel_half"), ("touch_fast", "touch_faster"), ("key_PageDown", "key_Down"), ("snap_touch", "touch_fast"), ("zoom_2", "scroll_400")):
            run = {**self.runs[name], "name": other}
            self.assertGreater(scroll_replay.compare(self.exe, self.trace, run, self.waits[name])[0], scroll_replay.allowed(run), name)


if __name__ == "__main__":
    unittest.main()
