"""ui/controls/button.c on the kit's engine: the four kinds, their input, clicks, commands, scopes and peers."""
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "winui"), str(ROOT)]
import private_desktop
import templates
from tests.test_control_scroll_view import built


class ButtonTemplates(unittest.TestCase):
    def test_pinned_styles(self):
        common = ["Normal", "PointerOver", "Pressed", "Disabled"]
        checked = [kind + state for kind in ("Checked", "Indeterminate") for state in ("", "PointerOver", "Pressed", "Disabled")]
        checkout = pathlib.Path(os.environ.get("IMPOSSIBLE_WINUI", pathlib.Path.home() / ".cache/impossible-sdk/winui"))
        compiler = templates.compile_checkout(checkout)
        for name, states in (("REPEAT", common), ("TOGGLE", common + checked), ("HYPERLINK", common)):
            with self.subTest(name=name):
                style = next(t for t in compiler.templates if t["enum_id"] == f"IM_TEMPLATE_{name}_BUTTON")
                i, n = style["elem_start"], style["elem_count"]
                self.assertEqual([e["name"] for e in compiler.elements[i:i + n] if e["name"]], ["ContentPresenter"])
                i, n = style["group_start"], style["group_count"]
                groups = compiler.groups[i:i + n]
                self.assertEqual([g["name"] for g in groups], ["CommonStates"])
                i, n = groups[0]["state_start"], groups[0]["state_count"]
                self.assertEqual([s["name"] for s in compiler.states[i:i + n]], states)
        for filename, data in templates.emit(compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_an_unknown_property_is_refused(self):
        for kind in ("RepeatButton", "ToggleButton", "HyperlinkButton"):
            root = templates.parse_xaml(f'<Style TargetType="{kind}"><Setter Property="Bogus" Value="0"/></Style>', "button.xaml")
            with self.subTest(kind=kind), self.assertRaisesRegex(templates.TemplateError, "unknown property"):
                templates.Compiler().compile_style(root)


class TestControlButton(unittest.TestCase):
    def works(self, program, *arguments, language=()):
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built(program, folder, *language)), *arguments], capture_output=True, text=True, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_kinds(self):
        self.works("button_kinds", str(ROOT / "fonts/selawk.ttf"))

    def test_callers_in_c23_and_cxx23(self):
        for language in (("-std=c23",), ("-x", "c++", "-std=c++23")):
            with self.subTest(language=language[-1]):
                self.works("button_callers", language=(*language, "-Wall", "-Wextra", "-Werror"))

    def test_page_of_the_gallery(self):
        self.works("gallery_buttons", str(ROOT / "fonts/selawk.ttf"))

    def test_keyboard_pointer_touch_and_pen_of_the_first_four_controls(self):
        self.works("input_points", str(ROOT / "fonts/selawk.ttf"))


if __name__ == "__main__":
    unittest.main()
