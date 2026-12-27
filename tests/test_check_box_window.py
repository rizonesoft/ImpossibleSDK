"""tests/check_box_window.py and the kit's check box: every frame, mark and script of reference/cases/check_box.json, without a real WinUI."""
import concurrent.futures
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "reference"), str(ROOT / "tests")]
import check_box_window as cw
import private_desktop
import run as ref_run
from button_window import check_script, lines, script_lines
from test_text import _can_run_windows_exe as can_run_windows_exe
from test_ui import BUILD, Drawing


@unittest.skipUnless(can_run_windows_exe(), "control-shots.exe runs on Windows")
class CheckBoxFrames(unittest.TestCase):
    """All that the live comparison asks for, before a real check box has to be there, and what that comparison refuses."""
    COLORS = ["FF0078D4", "FF4CC2FF", "FF60CDFF", "FF99EBFF", "FF005FB8", "FF003E92", "FF001A68"]
    CONTRAST = ["FF000000", "FFFFFFFF", "FF000000", "FFFFFF00", "FF1AEBFF", "FF000000", "FF3FF23F"]

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ref_run.host_temp_root())
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.cases = ref_run.load_case_specs(ROOT / "reference/cases/check_box.json")

    def shot(self, spec, more, control=None):
        """What control-shots says and draws for a case."""
        width, height = (round(spec["frame"][k] * spec["scale"]) for k in ("width", "height"))
        kv = Drawing._spec_to_control_file_kv({**spec, "control": control or spec["control"]}, width, height, self.CONTRAST if spec["theme"] == "Contrast" else self.COLORS,
                                              ["font=" + ref_run.to_win_path(ROOT / "fonts/selawk.ttf")])
        path = self.folder / (spec["id"] + ".txt")
        path.write_text("\n".join([*kv, *more, ""]), encoding="utf-8")
        done = private_desktop.run([str(BUILD / "test/control-shots.exe"), "--control-file", ref_run.to_win_path(path)], capture_output=True, timeout=300)
        self.assertEqual(done.returncode, 0, spec["id"])
        return done.stdout

    @staticmethod
    def record(spec):
        """Where the box and the text stand, as WinUI's record of the layout says it: from the right where the case reads from there."""
        left, top = ((spec["frame"][k] - spec["properties"][k.title()]) / 2 for k in ("width", "height"))
        parts = [{"Type": "Rectangle", "Name": "NormalRectangle", "Rect": {"X": left, "Y": 22, "Width": 20, "Height": 20}, "Children": []}]
        if "Content" in spec["properties"]:
            several = "Lines" in spec["id"]
            parts.append({"Type": "TextBlock", "Name": "", "Rect": {"X": left + 28, "Y": top + 5, "Width": 110 if several else 56, "Height": 38 if several else 19}, "Children": []})
        return {"layout": {"Type": "Grid", "Name": "", "Rect": {}, "Children": parts}}

    def test_every_frame_is_drawn_and_a_wrong_one_is_noticed(self):
        rows = {row["id"]: row for row in cw.state_matrix(self.cases)}
        self.assertEqual(len(rows), 16 * 3 * 4)
        with self.assertRaisesRegex(AssertionError, "check_box-Rtl"):
            list(cw.state_matrix({name: spec for name, spec in self.cases.items() if name != "check_box-Rtl"}))
        rows = {name: row for name, row in rows.items() if row["scale"] in (1.5, 2)}
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            shown = dict(zip(rows, pool.map(lambda row: self.shot(row, lines(row, "8080FF")), rows.values())))
        for name, row in rows.items():
            size = round(200 * row["scale"]) * round(64 * row["scale"]) * 4
            said, shown[name] = shown[name][:-size].decode().split("\0"), shown[name][-size:]
            what = row["properties"]
            state = "Indeterminate" if what.get("IsThreeState") else "On" if what.get("IsChecked") else "Off"
            self.assertEqual(said[:7], ["CheckBox", "Toggle", what.get("Content", "Select the row"), str(int(what.get("IsEnabled", True))), state, "controls:CheckBox", "CheckBox"], name)
            cw.check_pixels(row, shown[name], shown[name], self.record(row))
        for theme in ("Dark", "Light", "Contrast"):
            for of, others in (("UncheckedNormal", ("UncheckedPointerOver", "UncheckedPressed", "UncheckedDisabled", "CheckedNormal", "Focus", "Rtl")),
                               ("CheckedNormal", ("CheckedPointerOver", "CheckedPressed", "CheckedDisabled", "IndeterminateNormal", "Rtl", "NoLabel")),
                               ("Focus", ("UncheckedNormal",)), ("Rtl", ("CheckedNormal",)), ("NoLabel", ("CheckedNormal",)), ("Lines", ("CheckedNormal",))):
                name = f"check_box-{of}-{theme}-200"
                for other in others:
                    with self.subTest(theme=theme, of=of, other=other), self.assertRaises(AssertionError):
                        cw.check_pixels(rows[name], shown[name], shown[f"check_box-{other}-{theme}-200"], self.record(rows[name]))

    def test_the_settled_drawing_has_the_box_and_the_mark_of_the_control(self):
        """im_draw_check_box and im_check_box_draw: one picture, but for the label."""
        for kind in ("Unchecked", "Checked"):
            for state in ("Normal", "PointerOver", "Pressed", "Disabled"):
                for theme in ("Dark", "Light"):
                    for flow in ("LeftToRight", "RightToLeft"):
                        case = self.cases[f"check_box-{kind}{state}"]
                        case = {**case, "theme": theme, "scale": 2.0, "flow_direction": flow, "properties": {k: v for k, v in case["properties"].items() if k != "Content"}}
                        with self.subTest(kind=kind, state=state, theme=theme, flow=flow):
                            self.assertEqual(self.shot(case, ["button_label="]), self.shot({**case, "state": state}, []))

    def test_the_mark_at_ten_moments(self):
        moments = cw.marks(self.cases)
        self.assertEqual(len(moments), 10)
        seen = {name: self.shot(spec, more, "CheckMark") for name, (spec, more) in moments.items()}
        for name, (spec, _) in moments.items():
            cw.check_mark(spec, seen[name], seen[name])
        for one, other in (("on-100", "on-150"), ("on-250", "off-30"), ("pressed-50", "on-50"), ("off-10", "off-50")):
            with self.subTest(one=one, other=other), self.assertRaises(AssertionError):
                cw.check_mark(moments["check_box-mark-" + one][0], seen["check_box-mark-" + one], seen["check_box-mark-" + other])

    def test_input_is_told_as_the_script_goes(self):
        """The scripts of the live comparison on the kit's check box, with what the pinned source says of each step."""
        on, off, some = "Checked", "Unchecked", "Indeterminate"
        want = {  # mouse, Space, finger, pen and the pointer that comes back click; Enter, the barrel button, another key, Escape and leaving do not
            "TwoStates": [(0, on, 1), (2, off, 1), (4, on, 0), (6, off, 0), (8, on, 1), (9, off, 1), (24, on, 1)],
            "ThreeStates": [(0, on, 1), (2, some, 1), (8, off, 1), (9, on, 1), (24, some, 1)],
            "Room": [(n, off if n % 2 else on, 1) for n in range(6)],
        }
        for name, spec in cw.scripts(self.cases).items():
            with self.subTest(name):
                said = self.shot(spec, script_lines(spec))
                told = want[name.rsplit("-", 1)[1]]
                events = [{"Step": f"{step}:x", "Event": event} for step, state, clicks in told for event in [state] + ["Click"] * clicks]
                record = {"is_checked": {on: True, off: False, some: None}[told[-1][1]], "script_log": {"Events": events, "FinalState": {"focused": "x"}}}
                check_script(spec, said, record)
                record["script_log"]["Events"] = events[:-1]
                with self.assertRaises(AssertionError):
                    check_script(spec, said, record)


if __name__ == "__main__":
    unittest.main()
