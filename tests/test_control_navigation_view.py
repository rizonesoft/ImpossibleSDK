"""The navigation view: what the template compiler takes from the pinned WinUI, and the control without a window."""
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winui"), str(ROOT / "tools"), str(ROOT / "tests")]
import templates

XMLNS = ('xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" '
         'xmlns:local="using:Microsoft.UI.Xaml.Controls" xmlns:primitives="using:Microsoft.UI.Xaml.Controls.Primitives" '
         'xmlns:animatedvisuals="using:Microsoft.UI.Xaml.Controls.AnimatedVisuals"')

POINTER = ["Normal", "PointerOver", "Pressed", "Selected", "PointerOverSelected", "PressedSelected"]
CHEVRON = ["ChevronHidden", "ChevronVisibleOpen", "ChevronVisibleClosed"]
ITEM = {"PointerStates": POINTER, "DisabledStates": ["Enabled", "Disabled"], "InfoBadgeStates": ["InfoBadgeVisible", "InfoBadgeCollapsed"],
        "ChevronStates": CHEVRON, "PointerChevronStates": [pointer + state for pointer in ("Normal", "PointerOver", "Pressed") for state in CHEVRON]}
AT_THE_TOP = {**ITEM, "NavigationViewIconPositionStates": ["IconOnLeft", "IconOnly", "ContentOnly"]}
BUTTON = {"CommonStates": ["Normal", "PointerOver", "Pressed", "Disabled"]}
ITEM_PARTS = {"LayoutRoot", "ContentGrid", "SelectionIndicator", "IconBox", "Icon", "ContentPresenter", "ExpandCollapseChevron", "ExpandCollapseChevronIcon", "InfoBadgePresenter"}


class NavigationTemplates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        cls.compiler = templates.compile_checkout(checkout)

    def style(self, name):
        return next(t for t in self.compiler.templates if t["enum_id"] == name)

    def parts(self, name):
        c, style = self.compiler, self.style(name)
        return c.elements[style["elem_start"]:style["elem_start"] + style["elem_count"]]

    def states(self, name):
        c, style = self.compiler, self.style(name)
        return {g["name"]: [s["name"] for s in c.states[g["state_start"]:g["state_start"] + g["state_count"]]]
                for g in c.groups[style["group_start"]:style["group_start"] + style["group_count"]]}

    def value(self, name, part, prop):
        """The values that one part of a template gives to a property, in their order."""
        found = next(e for e in self.parts(name) if e["name"] == part)
        return [p["value"] for p in self.compiler.props[found["prop_start"]:found["prop_start"] + found["prop_count"]] if p["name"] == prop]

    def test_every_state_and_part_of_the_pinned_view(self):
        self.assertEqual(self.states("IM_TEMPLATE_NAV_VIEW"), {
            "DisplayModeGroup": ["Compact", "Expanded", "Minimal", "TopNavigationMinimal", "MinimalWithBackButton"],
            "TogglePaneGroup": ["TogglePaneButtonCollapsed", "TogglePaneButtonVisible"],
            "HeaderGroup": ["HeaderVisible", "HeaderCollapsed"],
            "AutoSuggestGroup": ["AutoSuggestBoxVisible", "AutoSuggestBoxCollapsed"],
            "PaneStateGroup": ["NotClosedCompact", "ClosedCompact"],
            "PaneStateListSizeGroup": ["ListSizeFull", "ListSizeCompact"],
            "PaneOverlayGroup": ["PaneOverlaying", "PaneNotOverlaying"],
            "TitleBarVisibilityGroup": ["TitleBarVisible", "TitleBarCollapsed"],
            "OverflowLabelGroup": ["OverflowButtonWithLabel", "OverflowButtonNoLabel"],
            "BackButtonGroup": ["BackButtonVisible", "BackButtonCollapsed"],
            "PaneVisibilityGroup": ["PaneVisible", "PaneCollapsed"],
            "PaneSeparatorStates": ["SeparatorCollapsed", "SeparatorVisible"],
        })
        self.assertEqual({e["name"] for e in self.parts("IM_TEMPLATE_NAV_VIEW")} - {None, ""}, VIEW_PARTS)

    def test_every_state_and_part_of_an_item(self):
        self.assertEqual(self.states("IM_TEMPLATE_NAV_ITEM_LEFT"), {
            **ITEM, "IconStates": ["IconVisible", "IconCollapsed"], "PaneAndTopLevelItemStates": ["NotClosedCompactAndTopLevelItem", "ClosedCompactAndTopLevelItem"]})
        for name in ("IM_TEMPLATE_NAV_ITEM_TOP", "IM_TEMPLATE_NAV_ITEM_OVERFLOW"):
            with self.subTest(name=name):
                self.assertEqual(self.states(name), AT_THE_TOP)
        for name in ("IM_TEMPLATE_NAV_ITEM_LEFT", "IM_TEMPLATE_NAV_ITEM_TOP", "IM_TEMPLATE_NAV_ITEM_OVERFLOW"):
            with self.subTest(name=name):
                self.assertLessEqual(ITEM_PARTS, {e["name"] for e in self.parts(name)})
        self.assertEqual(self.states("IM_TEMPLATE_NAV_SETTINGS_TOP"), {"PointerStates": POINTER, "DisabledStates": ["Enabled", "Disabled"]})
        self.assertEqual(self.states("IM_TEMPLATE_NAV_ITEM"), {"ItemOnNavigationViewListPositionStates": ["OnLeftNavigation", "OnTopNavigationPrimary", "OnTopNavigationOverflow"]})
        self.assertEqual({e["name"] for e in self.parts("IM_TEMPLATE_NAV_ITEM")} - {None, ""},
                         {"NVIRootGrid", "NavigationViewItemPresenter", "NavigationViewItemMenuItemsHost", "ChildrenFlyout", "FlyoutRootGrid", "FlyoutContentGrid"})

    def test_every_state_of_the_header_the_separator_and_the_buttons(self):
        self.assertEqual(self.states("IM_TEMPLATE_NAV_ITEM_HEADER"), {"PaneStates": ["HeaderTextVisible", "HeaderTextCollapsed"], "DisplayModeStates": ["LeftMode", "TopMode"]})
        self.assertEqual(self.states("IM_TEMPLATE_NAV_ITEM_SEPARATOR"), {"NavigationSeparatorLineStates": ["HorizontalLine", "HorizontalLineCompact", "VerticalLine"]})
        for name in ("PANE_SEARCH", "OVERFLOW", "OVERFLOW_NO_LABEL", "BACK"):
            with self.subTest(name=name):
                self.assertEqual(self.states(f"IM_TEMPLATE_NAV_{name}"), BUTTON)
        self.assertLessEqual(set(BUTTON["CommonStates"]), set(self.states("IM_TEMPLATE_NAV_PANE_TOGGLE")["CommonStates"]))

    def test_what_the_template_takes_from_elsewhere(self):
        """A radius of the theme with two of its corners, a property of another part, the drawing of an icon and brushes of one button alone."""
        one = 1 << 16
        view = "IM_TEMPLATE_NAV_VIEW"
        bound = {key["value"]["text"] for key in self.compiler.keyframes if key["value"]["kind"] == "IM_TVAL_BINDING"}
        self.assertIn("RootSplitView.TemplateSettings.NegativeOpenPaneLengthMinusCompactLength", bound)
        corners = [[p["value"][k] for k in "abcd"] for e in self.parts(view) for p in self.compiler.props[e["prop_start"]:e["prop_start"] + e["prop_count"]]
                   if p["name"] == "CornerRadius" and p["value"]["kind"] == "IM_TVAL_QUAD"]
        self.assertIn([0, 8 * one, 8 * one, 0], corners)
        self.assertEqual([v["text"] for v in self.value("IM_TEMPLATE_NAV_ITEM_LEFT", "ExpandCollapseChevronIcon", "Source")], ["AnimatedChevronUpDownSmallVisualSource"])
        self.assertEqual([v["text"] for v in self.value("IM_TEMPLATE_NAV_BACK", "Content", "Source")], ["AnimatedBackVisualSource"])

    def test_the_files_are_those_of_the_pinned_source(self):
        for filename, data in templates.emit(self.compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_a_value_stands_once(self):
        """The tables point to their values: a program carries each distinct one a single time."""
        text = templates.emit(self.compiler)["template_data.c"]
        values = re.search(r"im_template_values\[\] = \{\n(.*?)\n\};", text, re.S).group(1).splitlines()
        self.assertEqual(len(values), len(set(values)))
        self.assertGreater(text.count("&im_template_values["), 4 * len(values))

    def compiled(self, setter="", body="<Grid/>", kind="local:NavigationView"):
        compiler = templates.Compiler()
        compiler.res_dict = self.compiler.res_dict
        compiler.corner_filters = {"RightOnly": "Right"}
        compiler.compile_style(templates.parse_xaml(
            f'<Style {XMLNS} TargetType="{kind}">{setter}<Setter Property="Template"><Setter.Value><ControlTemplate TargetType="{kind}">{body}</ControlTemplate></Setter.Value></Setter></Style>', "nav.xaml"))
        return compiler

    def test_what_the_view_does_not_have_is_refused(self):
        good = {
            "setter": dict(setter='<Setter Property="IsPaneOpen" Value="True"/>'),
            "bound part": dict(body='<Grid Name="A"><Border Width="{Binding ElementName=A, Path=Width}"/></Grid>'),
            "corners": dict(body='<Grid CornerRadius="{Binding Source={ThemeResource OverlayCornerRadius}, Converter={StaticResource RightOnly}}"/>'),
            "split view": dict(body='<SplitView OpenPaneLength="320"/>'),
        }
        bad = {
            "setter": dict(setter='<Setter Property="IsPaneAjar" Value="True"/>'),
            "bound part": dict(body='<Grid Name="A"><Border Width="{Binding ElementName=B, Path=Width}"/></Grid>'),
            "corners": dict(body='<Grid CornerRadius="{Binding Source={ThemeResource OverlayCornerRadius}, Converter={StaticResource LeftOnly}}"/>'),
            "split view": dict(body='<SplitView PaneLength="320"/>'),
        }
        for name in good:
            with self.subTest(name=name):
                self.compiled(**good[name])
                with self.assertRaises(templates.TemplateError):
                    self.compiled(**bad[name])


VIEW_PARTS = {
    "AutoSuggestArea", "BackButtonPlaceholderOnTopNav", "ButtonHolderGrid", "ContentGrid", "ContentLeftPadding", "ContentPaneTopPadding",
    "ContentPresenter", "ContentTopPadding", "FooterContentBorder", "FooterItemsScrollViewer", "FooterMenuItemsHost", "HeaderContent",
    "ItemsContainerGrid", "ItemsContainerRow", "MenuItemsHost", "MenuItemsScrollViewer", "NavigationViewBackButton", "NavigationViewBackButtonToolTip",
    "NavigationViewCloseButton", "NavigationViewCloseButtonToolTip", "PaneAutoSuggestBoxPresenter", "PaneAutoSuggestButton", "PaneContentGrid",
    "PaneContentGridToggleButtonRow", "PaneCustomContentBorder", "PaneCustomContentOnTopPane", "PaneFooterOnTopPane", "PaneHeaderCloseButtonColumn",
    "PaneHeaderContentBorder", "PaneHeaderContentBorderRow", "PaneHeaderOnTopPane", "PaneHeaderToggleButtonColumn", "PaneTitleHolder",
    "PaneTitleOnTopPane", "PaneTitlePresenter", "PaneTitleTextBlock", "PaneToggleButtonGrid", "RootGrid", "RootSplitView", "ShadowCaster",
    "ShadowCasterTransform", "TogglePaneButton", "TogglePaneTopPadding", "TopFooterMenuItemsHost", "TopNavArea", "TopNavContentOverlayAreaGrid",
    "TopNavGrid", "TopNavLeftPadding", "TopNavMenuItemsHost", "TopNavMenuItemsOverflowHost", "TopNavOverflowButton", "TopNavTopPadding",
    "TopPaneAutoSuggestArea", "TopPaneAutoSuggestBoxPresenter", "VisualItemsSeparator",
}


if __name__ == "__main__":
    unittest.main()
