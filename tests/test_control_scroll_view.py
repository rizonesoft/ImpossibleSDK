"""ui/controls/scroll_view.c on the kit's engine; the movement itself is held in test_scroller.py."""
import json
import os
import pathlib
import shutil
import sys
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import private_desktop
import scroll_replay

WAYS = 4  # so many compilers and replays at a time
RUNS = {*scroll_replay.WHEEL, *scroll_replay.TOUCH, "zoom_2", "scroll_400", "scroll_1900", "velocity_1000", "velocity_edge", "snap_scroll_Default", "snap_scroll_Ignore", "snap_key_page",
        *(f"key_{ctrl}{key}" for ctrl in ("", "ctrl_") for key in scroll_replay.KEYS),
        *(f"nest_{mode}_{act}" for mode in scroll_replay.CHAINS for act in ("wheel_at_end", "wheel_near_end", "drag_at_end", "drag_near_end", "fling_to_end")),
        "nest_disabled_wheel", "nest_disabled_drag"}


def setUpModule():
    """The control and the kit are compiled once for both programs."""
    global folder, programs
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise AssertionError("C compiler required to execute the scroll view control test")
    held = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(held.cleanup)
    folder, parts, fixtures = pathlib.Path(held.name), ROOT / "parts" / "unicode", ROOT / "tests" / "fixtures"
    # Arithmetic that C leaves open ends the program, where the compiler can see to that without a library.
    watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined"]
    if subprocess.run([cc, *watch, "-x", "c", "-c", os.devnull, "-o", os.devnull], capture_output=True).returncode:
        watch = []
    kit = [ROOT / "ui" / name for name in json.loads((ROOT / "ui" / "sources.json").read_text(encoding="utf-8"))["portable"]]
    kit += [parts / "unicode.c", parts / "unicode_data.c"]
    mains = [fixtures / "scroll_view.c", fixtures / "scroll_replay.c"]

    def compiled(source):
        made = folder / ("_".join(source.relative_to(ROOT).with_suffix(".o").parts))
        done = subprocess.run([cc, "-O1", *watch, "-I", ROOT, "-I", ROOT / "ui", "-I", parts, "-c", source, "-o", made], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])
        return made

    with ThreadPoolExecutor(WAYS) as pool:
        made = dict(zip([*kit, *mains], pool.map(compiled, [*kit, *mains])))
    programs = {}
    for main in mains:
        programs[main.stem] = folder / (main.stem + (".exe" if os.name == "nt" else ""))
        done = subprocess.run([cc, *watch, made[main], *(made[source] for source in kit), "-o", programs[main.stem]], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])


class TestControlScrollView(unittest.TestCase):
    def test_scroll_view_states_input_painting_and_peer(self):
        ran = private_desktop.run([str(programs["scroll_view"])], capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stdout)


class TestAsWinUIMoved(unittest.TestCase):
    """reference/scroll_trace.json holds what a real ScrollView did; `python3 tools/winvm/live.py --scroll-trace <file>` records it again."""

    @classmethod
    def setUpClass(cls):
        cls.trace = json.loads((ROOT / "reference" / "scroll_trace.json").read_text(encoding="utf-8"))
        cls.runs = {run["name"]: run for run in cls.trace["runs"]}

    def test_every_run_is_there(self):
        self.assertEqual(RUNS - set(self.runs), set())
        for name, run in self.runs.items():
            self.assertGreater(len(run["frames"]), 15, name)

    def test_each_movement(self):
        with ThreadPoolExecutor(WAYS) as pool:
            found = pool.map(lambda run: scroll_replay.compare(programs["scroll_replay"], self.trace, run), self.runs.values())
            for run, (away, late, where) in zip(self.runs.values(), found):
                with self.subTest(run["name"]):
                    self.assertLessEqual(away, scroll_replay.allowed(run), f"{late} ms late, WinUI and ours: {where}")

    def test_a_movement_that_is_another_one_is_told(self):
        """Each kind of run, played as if something else had been done."""
        for name, other in (("wheel_down", "wheel_half"), ("touch_fast", "touch_faster"), ("key_PageDown", "key_Down"), ("snap_touch", "touch_fast"), ("zoom_2", "scroll_400")):
            run = {**self.runs[name], "name": other}
            self.assertGreater(scroll_replay.compare(programs["scroll_replay"], self.trace, run)[0], scroll_replay.allowed(run), name)


if __name__ == "__main__":
    unittest.main()
