"""The info badge against the pinned WinUI template, and its behaviour without a window."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winui"), str(ROOT / "tools")]
import templates


class BadgeTemplate(unittest.TestCase):
    def test_pinned_badge(self):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        compiler = templates.compile_checkout(checkout)
        style = next(t for t in compiler.templates if t["enum_id"] == "IM_TEMPLATE_INFO_BADGE")
        elements = compiler.elements[style["elem_start"]:style["elem_start"] + style["elem_count"]]
        self.assertEqual([e["name"] for e in elements], ["RootGrid", "ValueTextBlock", "IconPresenter", None])
        groups = compiler.groups[style["group_start"]:style["group_start"] + style["group_count"]]
        self.assertEqual([g["name"] for g in groups], ["DisplayKindStates"])
        states = compiler.states[groups[0]["state_start"]:groups[0]["state_start"] + groups[0]["state_count"]]
        self.assertEqual([s["name"] for s in states], ["Dot", "Icon", "FontIcon", "Value"])
        for filename, data in templates.emit(compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_reject_unknown_property(self):
        xaml = '<Style TargetType="controls:InfoBadge"><Setter Property="Bogus" Value="0"/></Style>'
        root = templates.parse_xaml(xaml, "badge.xaml")
        with self.assertRaisesRegex(templates.TemplateError, "unknown property"):
            templates.Compiler().compile_style(root)

    def test_a_style_with_an_icon_source_is_read_and_not_compiled(self):
        xaml = ('<Style xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" '
                'xmlns:controls="using:Microsoft.UI.Xaml.Controls" TargetType="controls:InfoBadge"><Setter Property="IconSource"><Setter.Value>'
                '<controls:{} /></Setter.Value></Setter></Style>')
        root = templates.parse_xaml(xaml.format('SymbolIconSource Symbol="Accept"'), "badge.xaml")
        with self.assertRaises(templates.TemplateError):
            templates.Compiler().compile_style(root)
        with self.assertRaisesRegex(templates.TemplateError, "unsupported element namespace"):
            templates.parse_xaml(xaml.format("OtherSource"), "badge.xaml")


class BadgeBehaviour(unittest.TestCase):
    def test_badge(self):
        import private_desktop

        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc)
        sources = json.loads((ROOT / "ui/sources.json").read_text(encoding="utf-8"))["portable"]
        calendar_dir = ROOT / "parts/calendar"
        unicode_dir = ROOT / "parts/unicode"
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / ("badge.exe" if os.name == "nt" else "badge")
            command = [cc, "-std=c23", "-I", str(ROOT), "-I", str(ROOT / "ui"), "-I", str(calendar_dir), "-I", str(unicode_dir),
                       *(str(ROOT / "ui" / path) for path in sources),
                       str(calendar_dir / "calendar.c"),
                       str(unicode_dir / "unicode.c"), str(unicode_dir / "unicode_data.c"),
                       str(ROOT / "samples/gallery/info_badge.c"), str(ROOT / "tests/fixtures/info_badge.c"), "-o", str(exe)]
            for cmd in (command, [str(exe), str(ROOT / "fonts/selawk.ttf")]):
                result = private_desktop.run(cmd, capture_output=True, text=True, timeout=300)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
