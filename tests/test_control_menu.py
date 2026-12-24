"""WinUI menu flyout contract."""
import os
import tempfile
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/winui"))
import templates
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import private_desktop
from native_fixture import built


class MenuTemplates(unittest.TestCase):
    def test_control_spacing_replaces_older_themed_defaults(self):
        import io
        resources = templates.res_mod.Dictionary()
        start = '<ResourceDictionary xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml">'
        resources.add(io.StringIO(start + '<ResourceDictionary.ThemeDictionaries>'
            '<ResourceDictionary x:Key="Light"><Thickness x:Key="Padding">1</Thickness></ResourceDictionary>'
            '</ResourceDictionary.ThemeDictionaries></ResourceDictionary>'))
        resources.add(io.StringIO(start + '<Thickness x:Key="Padding">0,2,0,2</Thickness></ResourceDictionary>'))
        self.assertEqual(resources.find("Light", "Padding").text, "0,2,0,2")

    def test_pinned_styles(self):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        compiler = templates.compile_checkout(checkout)
        styles = {t["target_type"]: t for t in compiler.templates if t["enum_id"]}
        self.assertEqual(compiler.templates[13]["enum_id"], "IM_TEMPLATE_TITLE_BAR")
        for kind, count in (("MenuFlyoutItem", 12), ("ToggleMenuFlyoutItem", 12),
                            ("MenuFlyoutSubItem", 11), ("SplitMenuFlyoutItem", 13),
                            ("MenuFlyoutSeparator", 0), ("MenuFlyoutPresenter", 0),
                            ("controls:RadioMenuFlyoutItem", 12)):
            with self.subTest(kind=kind):
                style = styles[kind]
                i = style["group_start"]
                groups = compiler.groups[i:i + style["group_count"]]
                self.assertEqual(sum(g["state_count"] for g in groups), count)
        split = styles["SplitMenuFlyoutItem"]
        i = split["style_setter_start"]
        setters = compiler.style_setters[i:i + split["style_setter_count"]]
        self.assertIn("Padding", {v["property"] for v in setters})
        i = split["elem_start"]
        elements = compiler.elements[i:i + split["elem_count"]]
        for name in ("PrimaryButton", "SecondaryButton"):
            button = next(e for e in elements if e["name"] == name)
            j = button["prop_start"]
            props = compiler.props[j:j + button["prop_count"]]
            value = next(entry["value"] for entry in props if entry["name"] == "Style")
            self.assertEqual(value["kind"], "IM_TVAL_NESTED_TEMPLATE")
            nested = compiler.templates[value["a"]]
            self.assertEqual((nested["target_type"], nested["enum_id"]), ("Button", None))
        presenter = styles["MenuFlyoutPresenter"]
        i = presenter["style_setter_start"]
        setters = compiler.style_setters[i:i + presenter["style_setter_count"]]
        backdrop = next(entry["value"] for entry in setters if entry["property"] == "SystemBackdrop")
        self.assertEqual(backdrop["text"], "DesktopAcrylicBackdrop")
        for filename, data in templates.emit(compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_reject_unknown_item_property(self):
        root = templates.parse_xaml('<Style TargetType="MenuFlyoutItem"><Setter Property="Bogus" Value="0"/></Style>', "menu.xaml")
        with self.assertRaisesRegex(templates.TemplateError, "unknown property"):
            templates.Compiler().compile_style(root)


class MenuBehaviour(unittest.TestCase):
    def test_menu(self):
        with tempfile.TemporaryDirectory() as td:
            result = private_desktop.run([str(built("menu", td)), str(ROOT / "fonts/selawk.ttf")], capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
