"""The scroll bar: what the template compiler takes from the pinned WinUI, and the control without a window."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winui"), str(ROOT / "tools")]
import templates

GRID = '<Grid x:Name="Root"><VisualStateManager.VisualStateGroups><VisualStateGroup x:Name="CommonStates">' \
       '<VisualState x:Name="Normal"><Storyboard>{}</Storyboard></VisualState></VisualStateGroup>' \
       '</VisualStateManager.VisualStateGroups></Grid>'
STYLE = '<Style xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" ' \
        'xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" TargetType="ScrollBar"><Setter Property="Template"><Setter.Value>' \
        '<ControlTemplate TargetType="ScrollBar">{}</ControlTemplate></Setter.Value></Setter></Style>'
FADE = '<DoubleAnimation Storyboard.TargetName="Root" Storyboard.TargetProperty="Opacity" To="0" Duration="0" {}/>'


def compiled(body):
    compiler = templates.Compiler()
    compiler.compile_style(templates.parse_xaml(STYLE.format(body), "bar.xaml"))
    return compiler


class ScrollBarTemplate(unittest.TestCase):
    def test_pinned_scroll_bar(self):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        compiler = templates.compile_checkout(checkout)
        style = next(t for t in compiler.templates if t["enum_id"] == "IM_TEMPLATE_SCROLL_BAR")
        elements = compiler.elements[style["elem_start"]:style["elem_start"] + style["elem_count"]]
        names = {e["name"] for e in elements}
        for way in ("Horizontal", "Vertical"):
            parts = ("Root", "TrackRect", "SmallDecrease", "LargeDecrease", "Thumb", "ThumbTransform", "LargeIncrease",
                     "SmallIncrease", "PanningRoot", "PanningThumb")
            self.assertLessEqual({way + part for part in parts}, names)
        groups = compiler.groups[style["group_start"]:style["group_start"] + style["group_count"]]
        states = {g["name"]: [s["name"] for s in compiler.states[g["state_start"]:g["state_start"] + g["state_count"]]]
                  for g in groups}
        self.assertEqual(states, {
            "CommonStates": ["Normal", "Disabled"],
            "ScrollingIndicatorStates": ["TouchIndicator", "MouseIndicator", "NoIndicator"],
            "ConsciousStates": ["Collapsed", "Expanded", "ExpandedWithoutAnimation", "CollapsedWithoutAnimation"]})
        for filename, data in templates.emit(compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_a_held_button_repeats_at_the_interval_of_the_template(self):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        xaml = (checkout / "controls/dev/CommonStyles/ScrollBar_themeresources.xaml").read_text(encoding="utf-8-sig")
        buttons = re.findall(r"<RepeatButton\b[^>]*>", xaml)
        self.assertEqual(len(buttons), 8)
        ours = re.search(r"IM_SCROLL_BAR_INTERVAL_MS\W+(\d+)", (ROOT / "ui/controls/scroll_bar.h").read_text(encoding="utf-8"))[1]
        self.assertEqual({re.search(r'\bInterval="(\d+)"', button)[1] for button in buttons}, {ours})
        self.assertFalse([button for button in buttons if re.search(r"\bDelay=", button)], "so the delay is the one that a RepeatButton comes with")

    def test_a_begin_time_is_kept(self):
        self.assertEqual(compiled(GRID.format(FADE.format('BeginTime="00:00:00.40"'))).anims[0]["begin_ms"], 400)
        self.assertEqual(compiled(GRID.format(FADE.format(""))).anims[0]["begin_ms"], 0)

    def test_what_cannot_be_shown_is_refused(self):
        for body, message in ((GRID.format(FADE.format('BeginTime="soon"')), "."),
                              (GRID.format(FADE.format('RepeatBehavior="Forever"')), "."),
                              ('<RepeatButton Bogus="1"/>', "unknown property"),
                              ('<Thumb CornerRadius="{Binding CornerRadius, Converter={StaticResource Unknown}}"/>', ".")):
            with self.subTest(body=body), self.assertRaisesRegex(templates.TemplateError, message):
                compiled(body)


class ScrollBarBehaviour(unittest.TestCase):
    def test_scroll_bar(self):
        import kit_objects
        import private_desktop

        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc)
        sources = json.loads((ROOT / "ui/sources.json").read_text(encoding="utf-8"))["portable"]
        unicode_dir = ROOT / "parts/unicode"
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / ("bar.exe" if os.name == "nt" else "bar")
            kit = [*(ROOT / "ui" / path for path in sources), unicode_dir / "unicode.c", unicode_dir / "unicode_data.c"]
            command = [cc, "-std=c23", *kit_objects.includes(ROOT), *kit_objects.compiled(cc, ROOT, kit, td, ["-std=c23"]),
                       str(ROOT / "samples/gallery/scroll_bar.c"), str(ROOT / "tests/fixtures/scroll_bar.c"),
                       *(() if os.name == "nt" else ("-lm",)), "-o", str(exe)]
            for cmd in (command, [str(exe)]):
                result = private_desktop.run(cmd, capture_output=True, text=True, timeout=300)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
