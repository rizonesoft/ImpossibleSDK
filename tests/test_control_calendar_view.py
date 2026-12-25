"""The calendar view: what the template compiler takes from the pinned WinUI, and the control without a window."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winui"), str(ROOT / "tools")]
import templates

XMLNS = 'xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"'


class CalendarTemplates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        cls.compiler = templates.compile_checkout(checkout)

    def of(self, name):
        """The names of the elements and the states of each group of one template, by its number or, inside another one, by its key."""
        c = self.compiler
        style = next(t for t in c.templates if name in (t["enum_id"], t["key"]))
        groups = c.groups[style["group_start"]:style["group_start"] + style["group_count"]]
        return ({e["name"] for e in c.elements[style["elem_start"]:style["elem_start"] + style["elem_count"]]} - {None, ""},
                {g["name"]: [s["name"] for s in c.states[g["state_start"]:g["state_start"] + g["state_count"]]] for g in groups})

    def test_pinned_calendar_view(self):
        names, states = self.of("IM_TEMPLATE_CALENDAR_VIEW")
        self.assertEqual(names, {"HeaderButton", "PreviousButton", "NextButton", "Views", "BackgroundLayer", "BackgroundTransform", "MonthView", "MonthViewTransform", "WeekDayNames",
                                 *(f"WeekDay{i}" for i in range(1, 8)), *(f"{view}View{part}" for view in ("Month", "Year", "Decade") for part in ("ScrollViewer", "Panel")),
                                 "YearViewTransform", "DecadeViewTransform"})
        self.assertEqual(states, {"CommonStates": ["Normal", "Disabled"], "HeaderButtonStates": ["ViewChanged", "ViewChanging"], "DisplayModeStates": ["Month", "Year", "Decade"]})
        self.assertEqual(self.of("IM_TEMPLATE_CALENDAR_DAY")[1], {})

    def test_the_buttons_of_the_header_have_states_of_their_own(self):
        for style in ("HeaderNavigationButtonStyle", "NavigationButtonStyle"):
            with self.subTest(style=style):
                self.assertEqual(self.of(style)[1], {"CommonStates": ["Normal", "PointerOver", "Pressed", "Disabled"]})

    def test_the_files_are_those_of_the_pinned_source(self):
        for filename, data in templates.emit(self.compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_what_the_view_does_not_have_is_refused(self):
        style = f'<Style {XMLNS} TargetType="CalendarView"><Setter Property="{{}}" Value="1"/><Setter Property="Template"><Setter.Value><ControlTemplate TargetType="CalendarView">{{}}</ControlTemplate></Setter.Value></Setter></Style>'
        templates.Compiler().compile_style(templates.parse_xaml(style.format("NumberOfWeeksInView", "<Grid/>"), "calendar.xaml"))
        for setter, body in (("NumberOfWeeks", "<Grid/>"), ("NumberOfWeeksInView", '<CalendarPanel Weeks="6"/>'), ("NumberOfWeeksInView", '<CalendarPanell/>')):
            with self.subTest(setter=setter, body=body), self.assertRaises(templates.TemplateError):
                templates.Compiler().compile_style(templates.parse_xaml(style.format(setter, body), "calendar.xaml"))


if __name__ == "__main__":
    unittest.main()
