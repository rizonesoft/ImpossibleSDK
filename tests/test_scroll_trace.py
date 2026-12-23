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
        "nest_disabled_wheel", "nest_disabled_drag"}



class TestAsWinUIMoved(unittest.TestCase):
    """reference/scroll_trace.json holds what a real ScrollView did; `python3 tools/winvm/live.py --scroll-trace <file>` records it again."""

    @classmethod
    def setUpClass(cls):
        cls.trace = json.loads((ROOT / "reference" / "scroll_trace.json").read_text(encoding="utf-8"))
        cls.runs = {run["name"]: run for run in cls.trace["runs"]}
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("scroll_replay", folder.name)

    def test_every_run_is_there(self):
        self.assertEqual(RUNS - set(self.runs), set())
        for name, run in self.runs.items():
            self.assertGreater(len(run["frames"]), 15, name)

    def test_each_movement(self):
        with ThreadPoolExecutor(4) as pool:
            found = pool.map(lambda run: scroll_replay.compare(self.exe, self.trace, run), self.runs.values())
            for run, (away, late, where) in zip(self.runs.values(), found):
                with self.subTest(run["name"]):
                    self.assertLessEqual(away, scroll_replay.allowed(run), f"{late} ms late, WinUI and ours: {where}")

    def test_a_movement_that_is_another_one_is_told(self):
        """Each kind of run, played as if something else had been done."""
        for name, other in (("wheel_down", "wheel_half"), ("touch_fast", "touch_faster"), ("key_PageDown", "key_Down"), ("snap_touch", "touch_fast"), ("zoom_2", "scroll_400")):
            run = {**self.runs[name], "name": other}
            self.assertGreater(scroll_replay.compare(self.exe, self.trace, run)[0], scroll_replay.allowed(run), name)


if __name__ == "__main__":
    unittest.main()
