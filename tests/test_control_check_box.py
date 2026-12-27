"""ui/controls/check_box.c on the kit's engine: its template, states, moving mark, room, family, input, command, peer and callbacks."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "winui"), str(ROOT / "tests")]
import private_desktop
import templates
from test_control_scroll_view import built


class CheckBoxTemplate(unittest.TestCase):
    def test_pinned_style(self):
        checkout = pathlib.Path(os.environ.get("IMPOSSIBLE_WINUI", pathlib.Path.home() / ".cache/impossible-sdk/winui"))
        compiler = templates.compile_checkout(checkout)
        style = next(t for t in compiler.templates if t["enum_id"] == "IM_TEMPLATE_CHECK_BOX")
        i, n = style["elem_start"], style["elem_count"]
        self.assertEqual([e["name"] for e in compiler.elements[i:i + n] if e["name"]], ["RootGrid", "NormalRectangle", "CheckGlyph", "ContentPresenter"])
        i, n = style["group_start"], style["group_count"]
        groups = compiler.groups[i:i + n]
        self.assertEqual([g["name"] for g in groups], ["CombinedStates"])
        i, n = groups[0]["state_start"], groups[0]["state_count"]
        self.assertEqual([s["name"] for s in compiler.states[i:i + n]],
                         [kind + state for kind in ("Unchecked", "Checked", "Indeterminate") for state in ("Normal", "PointerOver", "Pressed", "Disabled")])
        for filename, data in templates.emit(compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_an_unknown_property_or_drawing_is_refused(self):
        setter = '<Style TargetType="CheckBox"><Setter Property="Bogus" Value="0"/></Style>'
        with self.assertRaisesRegex(templates.TemplateError, "unknown property"):
            templates.Compiler().compile_style(templates.parse_xaml(setter, "check_box.xaml"))
        drawing = ('<Style TargetType="CheckBox" xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"'
                   ' xmlns:animatedvisuals="using:Microsoft.UI.Xaml.Controls.AnimatedVisuals"><Setter Property="Template"><Setter.Value><ControlTemplate TargetType="CheckBox">'
                   '<Grid x:Name="RootGrid"><AnimatedIcon x:Name="CheckGlyph"><animatedvisuals:{0} /></AnimatedIcon></Grid>'
                   '</ControlTemplate></Setter.Value></Setter></Style>')
        templates.Compiler().compile_style(templates.parse_xaml(drawing.format("AnimatedAcceptVisualSource"), "check_box.xaml"))
        with self.assertRaisesRegex(templates.TemplateError, "AnimatedBogusVisualSource"):
            templates.Compiler().compile_style(templates.parse_xaml(drawing.format("AnimatedBogusVisualSource"), "check_box.xaml"))


class TestControlCheckBox(unittest.TestCase):
    def works(self, program, *arguments, flags=()):
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built(program, folder, flags=flags)), *arguments], capture_output=True, text=True, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)

    def test_states_mark_room_family_input_command_callbacks_and_peer(self):
        # A callback may destroy a box: where the compiler has an address sanitizer, a look at freed memory ends the program.
        cc = os.environ.get("CC") or "clang"
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(folder) / "probe.c"
            source.write_text("int main(void) { return 0; }\n", encoding="utf-8")
            try:
                asan = subprocess.run([cc, "-fsanitize=address", str(source), "-o", str(pathlib.Path(folder) / "probe")], capture_output=True, timeout=300).returncode == 0
            except OSError:
                asan = False
        self.works("check_box", str(ROOT / "fonts/selawk.ttf"), flags=("-g", "-O1", "-fsanitize=address") if asan and os.name != "nt" else ())

    def test_page_of_the_gallery(self):
        self.works("gallery_check_box", str(ROOT / "fonts/selawk.ttf"))


if __name__ == "__main__":
    unittest.main()
