"""The calendar view: what the template compiler takes from the pinned WinUI, and the control without a window."""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winui"), str(ROOT / "tools"), str(ROOT / "tests")]
import calendar_replay as replay
import calendar_window
import templates
from test_control_scroll_view import built

ONE = replay.ONE
TODAY = replay.day(2016, 5, 20)  # a Friday
FONTS = ROOT / "fonts/selawk.ttf", ROOT / "fonts/selawksb.ttf"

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

class Calendar(unittest.TestCase):
    """The control without a window: tests/fixtures/calendar_view.c does what a script says and tells where the view stands."""
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        cls.program = replay.Program(built("calendar_view", folder.name), (FONTS[0], replay.with_lines_of_segoe(FONTS[1], folder.name)))
        cls.addClassCleanup(cls.program.close)

    def view(self, today=TODAY, room=600, calendar=0, layout=True):
        v = replay.View(self.program).say("make", calendar, today, room)
        return v.say("fit", 1) if layout else v

    def last(self, view):
        """The state at the end."""
        return view.say("state").run()[-1]

    @staticmethod
    def told(said, kind="selected"):
        return [(one["added"], one["removed"]) if kind == "selected" else one for one in said if one.get("told") == kind]


class AsWinUIDid(Calendar):
    """reference/calendar_trace.json holds what a real CalendarView did, step by step."""
    # Where ours differs on purpose, with what WinUI shows and what ours does, so that nothing else of these steps can go wrong unseen.
    KEPT = {
        # WinUI measures one year and lets a longer name run over its circle. Ours gives ten years room, of which three fit here.
        ("place Hebrew", 2): [("offset", 148, 222.0), ("extent", 592, 814.0), ("places", 16, 12)],
        # A view that is too low for its weeks shows the week of the day in ours and the first week of the month in WinUI, where the day can not be seen.
        ("place small", 0): [("offset", 35826, 35910.0), ("viewport", 252, 100.0), ("first", "16922", "16936"), ("last", "16935", "16956"), ("places", 14, 21)],
        # An arrow or the header that goes off while it has the focus gives it to the days that are in view. WinUI gives it to the first item
        # that happens to exist, which can be out of view, or to nothing.
        **{("scroll Decade", n): [("focus", real, "2016")] for n, real in ((2, "2000"), (3, ""), (4, ""), (7, "2000"), (8, "2000"))},
        ("ends Month", 7): [("focus", "21787", "21955")], ("ends Year", 5): [("focus", "July", "February")], ("ends Decade", 2): [("focus", "2009", "2020")],
        ("ends Decade", 3): [("focus", "2009", "2030")], ("zoom between limits", 2): [("focus", "2009", "2010")],
        # A second click right after the first keeps the focus on its day, and WinUI loses it.
        **{(f"choose {mode}", 3): [("focus", "", "16933")] for mode in ("None", "Single", "Multiple")},
    }
    # This throw ended as far from one year as from the next. A finger that goes 1 % less far lands ours in the year of the real one, which is
    # 1.6 ms of its 160.
    BETWEEN = "throws Year", 15, "drag 20 x10", "drag 19.8 x10"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.runs = json.loads((ROOT / "reference/calendar_trace.json").read_text(encoding="utf-8"))["runs"]
        name, at, act, nearer = cls.BETWEEN
        step = next(run for run in cls.runs if run["name"] == name)["steps"][at]
        if step["act"] != act:
            raise AssertionError(f"{name} {at} is {step['act']}")
        step["act"] = nearer

    def test_every_step_ends_where_the_real_one_did(self):
        steps = 0
        for run in self.runs:
            if run["name"] == "choose by the program":
                continue
            said = replay.steps_said(replay.replay(self.program, run))
            self.assertEqual(len(said), len(run["steps"]), run["name"])
            for n, (step, (ours, told, _)) in enumerate(zip(run["steps"], said)):
                where = run["name"], n
                found = replay.apart(run, step, ours, told)
                if where in self.KEPT:
                    self.assertEqual([one for one in found if one[0] != "place"], self.KEPT[where], where)
                    continue
                with self.subTest(run["name"], step=n, act=step["act"]):
                    self.assertEqual(found, [])
                steps += 1
        self.assertGreater(steps, 350)

    def test_pages_and_zooms_move_as_the_real_ones(self):
        moved = dragged = 0
        for run in self.runs:
            if not run["name"].startswith(("scroll", "throws", "weeks", "zoom", "keys from 31 January")):
                continue
            for n, (step, (_, _, samples)) in enumerate(zip(run["steps"], replay.steps_said(replay.replay(self.program, run, True)))):
                if not step["frames"]:
                    continue
                drag = step["act"].startswith("drag")
                for what, (away, way) in replay.motion_apart(step, samples).items():
                    moved += not drag
                    dragged += drag
                    with self.subTest(run["name"], step=n, act=step["act"], what=what):
                        self.assertLessEqual(away, replay.FINGER if drag else 2 + .03 * way if "offset" in what else .06 * max(way, 1))
        self.assertGreater(moved, 120)
        self.assertEqual(dragged, 84)

    def test_choices_of_the_program(self):
        """What the recorder set, one call after the other. Ours takes a whole list, so each step gives the days that are to be there."""
        run = next(run for run in self.runs if run["name"] == "choose by the program")
        v = self.view()
        v.say("select", 10, 2).say("limits", 11, 10957, 22279).say("show", 12, TODAY)
        chosen, real, count = [], [], 0
        for n, step in enumerate(run["steps"][1:14], 1):
            words, at = step["act"].split(" "), 1000 * n
            if words[:2] == ["set", "add"] and not step["error"]:
                chosen += [int(words[2])] * (int(words[2]) not in chosen)
                v.say("choose", at, *(d for one in chosen for d in (one, one)))
            elif words[:2] == ["set", "add"]:
                v.say("choose", at, *(d for one in [*chosen, int(words[2])] for d in (one, one)))
            elif step["act"] == "Right":
                v.say("key", at, replay.KEYS["Right"], 0, 0)
            elif words[1] == "block":
                v.say("block", at, 0, int(words[2]), int(words[2]))
                chosen.remove(int(words[2]))
            elif words[0] == "choose":
                v.say("tapday", at, int(words[1]))
            elif words[1] == "limits":
                v.say("limits", at, *map(int, words[2:]))
                chosen = [one for one in chosen if one >= int(words[2])]  # WinUI keeps a day that nobody can see or take away any more
            else:
                self.assertEqual(step["act"], "set selection Single")
                v.say("select", at, 1)
            v.say("state")
            count += 1
            real.append(step)
        said = replay.steps_said(v.run())
        self.assertEqual(len(said), count)
        least = 0
        for step, (ours, told, _) in zip(real, said):
            if "limits" in step["act"]:
                least = int(step["act"].split(" ")[2])
                self.assertEqual([(replay.days(t["added"]), replay.days(t["removed"])) for t in told if t["told"] == "selected"], [([], [16925])])
                self.assertEqual((ours["offset"], ours["extent"], ours["previous"]), (0, 546, 0))
                continue
            if "selection Single" in step["act"]:
                # Of several the first that was chosen stays. Of those that are left in ours that is 17 May, and in WinUI the day before the limits.
                self.assertEqual(replay.days(ours["chosen"]), [16938])
                break
            with self.subTest(step["act"]):
                self.assertEqual(replay.days(ours["chosen"]), sorted({one for one in step["state"]["chosen"] if one >= least}))
                self.assertEqual([(replay.days(t["added"]), replay.days(t["removed"])) for t in told if t["told"] == "selected"], [(t["added"], t["removed"]) for t in step["told"]])


class Layout(Calendar):
    def test_every_month_stands_in_its_week_and_column(self):
        """The first and the last day of all months from 1601, where Windows' calendar begins, to 9999, with each day of the week as the first."""
        first, last = replay.day(1601, 1, 1), replay.day(9999, 12, 31)
        years = [1601 + 1200 * n for n in range(7)] + [9999]
        for week, (a, b) in enumerate(zip(years, years[1:])):
            begins = datetime.date(a, 1, 1)
            v = self.view().say("limits", 1, first, last).say("first", 1, week)
            v.say("every", replay.day(a, 1, 1), replay.day(b, 12 if b == 9999 else 1, 1) - 1, a, 1, begins.isoweekday() % 7)
            said = v.run()[-1]
            with self.subTest(week=week):
                self.assertEqual((said["wrong"], said["months"]), (0, 12 * (b - a) + (11 if b == 9999 else 0)))
        # The last one has no weeks after it, so its page ends with its last day.
        end = self.last(self.view().say("limits", 1, first, last).say("show", 1, last))
        self.assertEqual((end["header"], end["items"][-1][0], end["next"]), ("December 9999", last, 0))
        # 1600 is before the first year that any calendar of Windows has.
        self.assertEqual(self.last(self.view().say("limits", 1, replay.day(1600, 1, 1), last))["least"], first)

    def test_a_changed_view_is_as_a_new_one(self):
        """Settings one after the other, and in the other order, give the view that has them from the start, and the same picture."""
        settings = [("weeks", 1, 4), ("first", 1, 3), ("text", 98304), ("density", 1), ("names", 1, 0, 1), ("marks", 1, 1), ("limits", 1, replay.day(2015, 3, 9), replay.day(2017, 2, 2))]
        pictures = []
        for order in (settings, settings[::-1]):
            for before in (True, False):
                v = self.view(layout=not before)
                if not before:
                    v.say("zoom", 2, 1).say("at", 1500).say("zoom", 1600, 0).say("at", 3000)
                for one in order:
                    v.say(*one)
                v.say("layout", 4000, 0, 0, 400 * ONE, 420 * ONE, ONE).say("show", 4000, TODAY).say("at", 9000)
                file = self.folder / f"changed{len(pictures)}"
                said = v.say("state").say("draw", 9000, 1, ONE, str(file)).run()
                state = next(one for one in said if "mode" in one)
                self.assertEqual((state["weeks"], state["first_weekday"], state["header"]), (4, 3, "June 2016"))  # the week of 20 May at the top, and then more of June
                pictures.append((state, file.read_bytes()))
        for one in pictures[1:]:
            self.assertEqual(one[0], pictures[0][0])
            self.assertTrue(one[1] == pictures[0][1], "another picture")

    def test_text_scale_is_apart_from_the_display(self):
        plain, large = self.last(self.view()), self.last(self.view(layout=False).say("text", 3 * ONE).say("fit", 1))
        self.assertGreater(large["least_size"][0], plain["least_size"][0])
        self.assertGreater(large["least_size"][1], plain["least_size"][1])
        self.assertEqual(plain["least_size"], [300, 352])
        for bad in (0, ONE - 1, 3 * ONE + 1, -ONE):
            self.assertEqual(self.view().say("text", bad).run()[-1], {"text": 0})

    def test_nothing_is_drawn_outside_of_a_small_view(self):
        for wide, high in ((1, 1), (40, 40), (180, 200), (299, 351), (300, 60)):
            for theme in (0, 1, 2):
                for zoom in (0, 1, 2):
                    v = self.view(layout=False).say("layout", 1, 8 * ONE, 8 * ONE, wide * ONE, high * ONE, ONE * 3 // 2).say("select", 2, 3).say("choose", 3, TODAY - 9, TODAY + 9)
                    v.say("zoom", 4, zoom).say("focus", 5, 1, 1, 1).say("at", 2000).say("draw", 2000, theme, ONE * 3 // 2, str(self.folder / "small"))
                    said = v.run()[-1]
                    with self.subTest(size=(wide, high), theme=theme, zoom=zoom):
                        self.assertEqual((said["drawn"], said["outside"], said["level"]), (1, 0, 1))

    def test_refused_settings_change_nothing(self):
        plain = self.last(self.view())
        for bad in (("weeks", 1, 1), ("weeks", 1, 9), ("first", 1, 7), ("first", 1, -2), ("density", 2), ("select", 1, 4), ("zoom", 1, 3), ("limits", 1, 10, 9), ("limits", 1, 2**31 - 2, 2**31 - 1),
                    ("block", 1, 0, 9, 8), ("block", 1, 0, 5, 9, 9, 12), ("busy", 5, 4)):
            with self.subTest(bad):
                said = self.view().say(*bad).say("state").run()
                self.assertEqual((list(said[-2].values())[0], said[-1]), (0, plain))


class Choosing(Calendar):
    MOUSE, TOUCH, PEN = 0, 1, 2

    def ranged(self, **k):
        return self.view(**k).say("select", 2, 3)

    def pick(self, v, how, at, day_, shift=False):
        """Choose a day with a mouse, a finger, a pen, or with the arrows from the day that has the focus."""
        if how == "keys":
            here = getattr(v, "here", TODAY)
            key = replay.KEYS["Right" if day_ > here else "Left"]
            for n in range(abs(day_ - here)):
                v.say("key", at - 100 + n, key, replay.SHIFT if shift else 0, 0)
            if not shift:
                v.say("key", at, replay.KEYS["Space"], 0, 0).say("keyup", at, replay.KEYS["Space"], 0)
            v.here = day_
        else:
            v.say("tapday", at, day_, {"mouse": 0, "touch": 1, "pen": 2}[how], replay.SHIFT if shift else 0)
        return v

    def test_a_range_by_each_way_of_input(self):
        for how in ("mouse", "touch", "pen", "keys"):
            for a, b in ((TODAY - 8, TODAY + 3), (TODAY + 3, TODAY - 8), (TODAY + 1, TODAY + 1)):
                first, last = min(a, b), max(a, b)
                with self.subTest(how, a=a - TODAY, b=b - TODAY):
                    v = self.ranged().say("focus", 3, 1, 1, 1)
                    self.pick(v, how, 1000, a).say("state")
                    self.pick(v, how, 2000, b).say("state")
                    self.pick(v, how, 3000, TODAY + 5).say("state")
                    one, two, three = replay.steps_said(v.run())
                    self.assertEqual((one[0]["chosen"], one[0]["open"], one[0]["count"], self.told(one[1])), ([[a, a]], 1, 1, [([[a, a]], [])]))
                    self.assertEqual((two[0]["chosen"], two[0]["open"], two[0]["count"]), ([[first, last]], 0, last - first + 1))
                    came = [[first, last]] if a == b else [[a + 1, b]] if b > a else [[b, a - 1]]
                    self.assertEqual(self.told(two[1]), [] if a == b else [(came, [])])
                    # A third choice begins again.
                    self.assertEqual((three[0]["chosen"], three[0]["open"]), ([[TODAY + 5] * 2], 1))
                    self.assertEqual(self.told(three[1]), [([[TODAY + 5] * 2], [[first, last]])])

    def test_shift_moves_the_other_end(self):
        for how in ("mouse", "touch", "pen", "keys"):
            for to in (TODAY + 9, TODAY - 9):
                with self.subTest(how, to=to - TODAY):
                    v = self.ranged().say("focus", 3, 1, 1, 1)
                    self.pick(v, how, 1000, TODAY - 2)
                    self.pick(v, how, 2000, TODAY + 2)
                    self.pick(v, how, 3000, to, True)
                    end = self.last(v)
                    self.assertEqual((end["chosen"], end["open"]), ([sorted((TODAY - 2, to))], 0))

    def test_the_days_up_to_the_pointer_and_the_focus_are_shown(self):
        v = self.ranged().say("tapday", 1000, TODAY - 4).say("state").say("point", 1100, 0, 0, 0, 0, 0, 0, 0)
        v.say("focus", 1200, 1, 1, 1)
        for n in range(3):
            v.say("key", 1300 + n, replay.KEYS["Left"], 0, 0)
        v.say("state")
        first, moved = (one for one, _, _ in replay.steps_said(v.run()))
        self.assertEqual((first["ahead"], moved["ahead"]), ([TODAY - 4] * 2, [TODAY - 7, TODAY - 4]))
        self.assertEqual(moved["chosen"], [[TODAY - 4] * 2])
        at = replay.steps_said(self.view().say("state").run())[0][0]["items"]
        left, top, wide, high = next(place for day_, place in at if day_ == TODAY + 6)
        v = self.ranged().say("tapday", 1000, TODAY - 4).say("point", 1100, 0, 0, (left + wide / 2) * ONE, (top + high / 2) * ONE, 0, 0, 0)
        self.assertEqual(self.last(v)["ahead"], [TODAY - 4, TODAY + 6])

    def test_escape_brings_back_what_was_chosen(self):
        v = self.ranged().say("tapday", 1000, TODAY).say("tapday", 2000, TODAY + 3).say("tapday", 3000, TODAY - 9).say("state").say("key", 3100, replay.KEYS["Escape"], 0, 0).say("state")
        v.say("key", 3200, replay.KEYS["Escape"], 0, 0)
        said = v.run()
        begun, back = replay.steps_said(said)
        self.assertEqual((begun[0]["chosen"], back[0]["chosen"], back[0]["open"]), ([[TODAY - 9] * 2], [[TODAY, TODAY + 3]], 0))
        self.assertEqual(self.told(back[1]), [([[TODAY, TODAY + 3]], [[TODAY - 9] * 2])])
        self.assertEqual(said[-1], {"used": 0})  # with nothing open Escape is the window's
        # Before the first choice nothing was chosen.
        none = self.ranged().say("tapday", 1000, TODAY).say("key", 1100, replay.KEYS["Escape"], 0, 0)
        self.assertEqual((self.last(none)["chosen"], self.last(none)["open"]), ([], 0))

    def test_what_escape_brings_back_is_still_allowed(self):
        """A day of the range from before is blocked, or outside of the limits, by the time of Escape."""
        for change in (("block", 3500, 0, TODAY - 6, TODAY - 6), ("limits", 3500, TODAY - 6, TODAY + 90)):
            v = self.ranged().say("tapday", 1000, TODAY - 8).say("tapday", 2000, TODAY - 3).say("tapday", 3000, TODAY + 2).say(*change).say("key", 4000, replay.KEYS["Escape"], 0, 0)
            with self.subTest(change[0]):
                self.assertEqual((self.last(v)["chosen"], self.last(v)["open"]), ([], 0))

    def test_escape_brings_back_the_end_that_was_first(self):
        for a, b in ((TODAY + 2, TODAY - 8), (TODAY - 8, TODAY + 2)):
            v = self.ranged().say("tapday", 1000, a).say("tapday", 2000, b).say("tapday", 3000, TODAY + 7).say("key", 4000, replay.KEYS["Escape"], 0, 0)
            self.pick(v, "mouse", 5000, TODAY - 3, True)
            self.assertEqual(self.last(v)["chosen"], [sorted((a, TODAY - 3))])

    def test_a_range_becomes_the_day_that_began_it(self):
        """Also when the program chose another range before."""
        for a, b in ((TODAY + 2, TODAY + 4), (TODAY + 4, TODAY + 2)):
            v = self.ranged().say("choose", 500, TODAY - 8, TODAY - 6).say("tapday", 1000, a).say("tapday", 2000, b).say("select", 3000, 1)
            self.assertEqual(self.last(v)["chosen"], [[a, a]])

    def test_a_blocked_day_stops_a_range(self):
        for a, b in ((TODAY - 5, TODAY + 5), (TODAY + 5, TODAY - 5)):
            v = self.ranged().say("block", 3, 0, TODAY - 1, TODAY - 1, TODAY + 2, TODAY + 3).say("tapday", 1000, a).say("state").say("tapday", 2000, b).say("state").say("tapday", 3000, TODAY)
            begun, refused, after = replay.steps_said(v.say("state").run())
            self.assertEqual((refused[0]["chosen"], refused[0]["open"], self.told(refused[1])), (begun[0]["chosen"], 1, []))
            self.assertEqual([one["day"] for one in self.told(refused[1], "blocked")], [TODAY - 1])
            free = [sorted((a, TODAY))] if a > TODAY + 3 else begun[0]["chosen"]
            self.assertEqual(after[0]["chosen"], begun[0]["chosen"], free)
            # A program can allow it, and then the blocked days count.
            v = self.ranged().say("block", 3, 1, TODAY - 1, TODAY - 1).say("tapday", 1000, a).say("tapday", 2000, b)
            self.assertEqual((self.last(v)["chosen"], self.last(v)["count"]), ([sorted((a, b))], 11))
        blocked = self.ranged().say("block", 3, 0, TODAY, TODAY).say("tapday", 1000, TODAY)
        self.assertEqual(self.last(blocked)["chosen"], [])

    def test_from_several_to_one_and_to_none(self):
        v = self.view().say("select", 2, 2)
        for n, one in enumerate((TODAY + 4, TODAY - 6, TODAY + 1)):
            v.say("tapday", 1000 * (n + 1), one)
        v.say("state").say("select", 5000, 1).say("state").say("select", 6000, 0).say("state")
        several, one, none = replay.steps_said(v.run())
        self.assertEqual(replay.days(several[0]["chosen"]), [TODAY - 6, TODAY + 1, TODAY + 4])
        self.assertEqual((one[0]["chosen"], self.told(one[1])), ([[TODAY + 4] * 2], [([], [[TODAY - 6] * 2, [TODAY + 1] * 2])]))
        self.assertEqual((none[0]["chosen"], self.told(none[1])), ([], [([], [[TODAY + 4] * 2])]))

    def test_the_days_keep_the_order_in_which_they_were_chosen(self):
        """What is left when the first one goes, in each way that there is, is the one that was chosen after it."""
        a, b, c = TODAY + 4, TODAY + 2, TODAY - 6
        goes = {"click": ("tapday", 5000, a), "blocked": ("block", 5000, 0, a, a), "limits": ("limits", 5000, TODAY - 90, a - 1), "peer": ("peer", "remove 24")}
        for how, way in goes.items():
            for chosen in ("clicks", "program"):
                v = self.view().say("peers").say("select", 2, 2)
                if chosen == "clicks":
                    for n, one in enumerate((a, b, c)):
                        v.say("tapday", 1000 * (n + 1), one)
                else:
                    v.say("choose", 3000, a, a, b, b, c, c)
                with self.subTest(how, by=chosen):
                    several, one = replay.steps_said(v.say(*way).say("state").say("select", 6000, 1).say("state").run())
                    self.assertEqual((several[0]["chosen"], one[0]["chosen"]), ([[c, c], [b, b]], [[b, b]]))
        # Days that touch are one run to the listener, and still have their order. A run that is cut keeps it too.
        v = self.view().say("select", 1, 2).say("tapday", 1000, TODAY).say("tapday", 2000, TODAY + 2).say("tapday", 3000, TODAY + 1).say("state").say("tapday", 4000, TODAY).say("select", 5000, 1).say("state")
        self.assertEqual([one["chosen"] for one, _, _ in replay.steps_said(v.run())], [[[TODAY, TODAY + 2]], [[TODAY + 2] * 2]])
        v = self.view().say("select", 1, 2).say("choose", 2, TODAY + 3, TODAY + 9, TODAY - 9, TODAY - 3).say("block", 3, 0, TODAY - 6, TODAY - 6, TODAY + 3, TODAY + 4, TODAY + 6, TODAY + 6).say("state")
        v.say("tapday", 1000, TODAY + 5).say("select", 2000, 1).say("state")
        self.assertEqual([one["chosen"] for one, _, _ in replay.steps_said(v.run())], [[[TODAY - 9, TODAY - 7], [TODAY - 5, TODAY - 3], [TODAY + 5] * 2, [TODAY + 7, TODAY + 9]], [[TODAY + 7] * 2]])

    def test_a_change_that_leaves_more_runs_than_there_is_room_for(self):
        """One run of room, and a range over a blocked day becomes two runs when several days are chosen."""
        for room, fits in ((7, 0), (14, 1)):
            v = self.view(room=room).say("select", 1, 3).say("block", 2, 1, TODAY, TODAY).say("choose", 3, TODAY - 2, TODAY + 3).say("state").say("select", 4, 2).say("state").say("block", 5, 0).say("tapday", 1000, TODAY + 6).say("state")
            before, after, range_ = replay.steps_said(v.run())
            with self.subTest(room=room):
                self.assertEqual([one["select"] for one in v.run() if "select" in one][-1], fits)
                self.assertEqual(after[0]["chosen"], [[TODAY - 2, TODAY - 1], [TODAY + 1, TODAY + 3]] if fits else before[0]["chosen"])
                self.assertEqual(range_[0]["open"], 1 - fits)  # it is a range still where the change was refused

    def test_a_long_list_in_any_order(self):
        """Each day alone, backwards and mixed up, and none that is there twice."""
        many = [TODAY + 2 * n for n in range(-40, 40)]
        mixed = sorted(many, key=lambda day: hashlib.sha256(str(day).encode()).digest())
        for days in (many[::-1], mixed):
            v = self.view().say("select", 1, 2).say("choose", 2, *(d for one in days for d in (one, one))).say("state").say("select", 3, 1)
            self.assertEqual(replay.days(replay.steps_said(v.run())[0][0]["chosen"]), many)
            self.assertEqual(self.last(v)["chosen"], [[days[0]] * 2])
            twice = self.view().say("select", 1, 2).say("choose", 2, TODAY, TODAY).say("choose", 3, *(d for one in [*days[:20], days[7]] for d in (one, one)))
            self.assertEqual((twice.run()[-1], self.last(twice)["chosen"]), ({"choose": 0}, [[TODAY] * 2]))

    def test_days_that_can_not_be_chosen(self):
        v = self.view().say("limits", 2, TODAY - 10, TODAY + 10).say("block", 3, 0, TODAY + 1, TODAY + 2)
        for bad in ((TODAY + 1, TODAY + 1), (TODAY - 11, TODAY - 11), (TODAY + 11, TODAY + 11), (TODAY, TODAY - 1), (TODAY, TODAY, TODAY + 5, TODAY + 5), (-2**31, 2**31 - 1)):
            v.say("choose", 10, *bad)
        v.say("tapday", 1000, TODAY + 1).say("state")
        said = v.run()
        self.assertEqual([one["choose"] for one in said if "choose" in one], [0] * 6)
        self.assertEqual((said[-1]["chosen"], self.told(said)), ([], []))
        # A day that becomes blocked is taken away and told once.
        v = self.view().say("tapday", 1000, TODAY).say("state").say("block", 2000, 0, TODAY, TODAY).say("state")
        self.assertEqual(self.told(replay.steps_said(v.run())[1][1]), [([], [[TODAY] * 2])])

    def test_the_program_does_what_a_click_does(self):
        header, following, item = 0, 2, 3
        v = self.view().say("template", 1).say("activate", 2, item, TODAY + 1).say("state").say("activate", 1000, following, 0).say("at", 3000).say("state").say("activate", 4000, header, 0).say("state")
        v.say("activate", 5000, item, replay.day(2016, 3, 9)).say("state").say("activate", 6000, item, 2**31 - 1).say("activate", 6001, 4, TODAY).say("activate", 6002, -1, TODAY)
        v.say("enable", 7000, 0).say("activate", 7001, item, TODAY)
        said = v.run()
        self.assertEqual([one["template"] for one in said if "template" in one], [1])
        self.assertEqual([one["activate"] for one in said if "activate" in one], [1, 1, 1, 1, 0, 0, 0, 0])
        day, page, year, month = (one[0] for one in replay.steps_said(said)[:4])
        self.assertEqual((day["chosen"], page["header"], year["mode"], month["mode"], month["header"]), ([[TODAY + 1] * 2], "June 2016", 1, 0, "March 2016"))

    def test_limits(self):
        v = self.view().say("focus", 2, 1, 1, 1).say("select", 2, 2).say("tapday", 1000, TODAY).say("tapday", 2000, TODAY + 9).say("state")
        v.say("limits", 3000, TODAY + 5, TODAY + 40).say("state").say("limits", 4000, TODAY + 30, TODAY + 30).say("state").say("limits", 5000, TODAY + 31, TODAY + 30).say("state")
        v.say("limits", 6000, TODAY - 400, TODAY + 400).say("state")
        _, narrow, one, refused, wide = replay.steps_said(v.run())
        self.assertEqual((narrow[0]["day"], narrow[0]["chosen"], self.told(narrow[1])), (TODAY + 9, [[TODAY + 9] * 2], [([], [[TODAY] * 2])]))
        self.assertEqual((one[0]["day"], one[0]["least"], one[0]["most"], len(one[0]["items"]), one[0]["previous"], one[0]["next"], one[0]["chosen"]), (TODAY + 30, TODAY + 30, TODAY + 30, 1, 0, 0, []))
        self.assertEqual(refused[0], one[0])
        self.assertEqual((wide[0]["least"], wide[0]["most"], wide[0]["day"]), (TODAY - 400, TODAY + 400, TODAY + 30))
        # Another calendar has other ends: Um al-Qura ends in 2077.
        far = replay.day(2090, 1, 1)
        v = self.view().say("select", 1, 2).say("limits", 2, TODAY, far).say("choose", 3, TODAY + 3, TODAY + 3, far, far).say("show", 4, far).say("state").say("names", 5, 8, 0).say("state")
        before, after = replay.steps_said(v.run())
        self.assertEqual((before[0]["most"], before[0]["chosen"][-1]), (far, [far, far]))
        self.assertEqual((after[0]["most"], after[0]["shown"], after[0]["chosen"]), (replay.day(2077, 11, 16), replay.day(2077, 11, 16), [[TODAY + 3] * 2]))
        self.assertEqual(self.told(after[1]), [([], [[far, far]])])

    def test_what_does_not_fit_is_refused_whole(self):
        """Seven runs of room for each run that can be chosen."""
        for room in (7, 14, 21):
            fits = room // 7
            v = self.view(room=room).say("select", 2, 2)
            for n in range(fits + 1):
                v.say("tapday", 1000 * (n + 1), TODAY - 8 + 2 * n)
            v.say("state").say("tapday", 9000, TODAY - 8).say("tapday", 10000, TODAY - 8 + 2 * fits).say("state")
            full, after = replay.steps_said(v.run())
            with self.subTest(room=room):
                self.assertEqual(replay.days(full[0]["chosen"]), [TODAY - 8 + 2 * n for n in range(fits)])
                self.assertEqual(len(self.told(full[1])), fits)
                self.assertEqual(replay.days(after[0]["chosen"]), [TODAY - 8 + 2 * n for n in range(1, fits + 1)])
                too_many = [x for n in range(fits + 1) for x in (TODAY + 2 * n, TODAY + 2 * n)]
                self.assertEqual(self.view(room=room).say("select", 2, 2).say("choose", 3, *too_many).run()[-1], {"choose": 0})
        self.assertEqual(replay.View(self.program).say("make", 0, TODAY, 6).run(), [{"make": 0}])
        # Every day that there is, in one run.
        v = self.view().say("limits", 1, replay.day(1601, 1, 1), replay.day(9999, 12, 31)).say("select", 2, 2).say("choose", 3, replay.day(1601, 1, 1), replay.day(9999, 12, 31))
        self.assertEqual(self.last(v)["count"], replay.day(9999, 12, 31) - replay.day(1601, 1, 1) + 1)

    def test_what_the_program_sets_reads_back(self):
        plain = self.last(self.view())
        self.assertEqual((plain["weeks"], plain["first_weekday"], plain["mode"], plain["shown"], plain["chosen"]), (6, 0, 0, TODAY, []))
        self.assertEqual((plain["least"], plain["most"]), (replay.day(1916, 1, 1), replay.day(2116, 12, 31)))
        far = self.last(self.view().say("show", 2, replay.day(2040, 2, 29)))
        self.assertEqual((far["shown"], far["header"], far["chosen"]), (replay.day(2040, 2, 29), "February 2040", []))
        self.assertEqual(self.last(self.view().say("show", 2, 2**31 - 1))["shown"], plain["most"])

    def test_each_mark_is_seen(self):
        """Every setting that is drawn changes the next picture, and the same setting again does not."""
        def drawn(*commands, theme=1, zoom=0):
            v = self.view().say("zoom", 2, zoom).say("at", 1000)
            for one in commands:
                v.say(*one)
            v.say("at", 9000).say("draw", 9000, theme, ONE, str(self.folder / "mark")).run()
            return (self.folder / "mark").read_bytes()
        for theme in (0, 1, 2):
            plain = drawn(theme=theme)
            self.assertEqual(plain, drawn(("marks", 1, 0), theme=theme))
            for one in (("marks", 0, 0), ("marks", 1, 1), ("today", TODAY, 0), ("today", TODAY + 1, 1), ("busy", TODAY - 3), ("block", 3, 0, TODAY - 3, TODAY - 3), ("choose", 3, TODAY - 3, TODAY - 3), ("enable", 3, 0)):
                with self.subTest(one, theme=theme):
                    # Text has one colour in a contrast theme, as in WinUI, and so the days of other months look like the rest.
                    (self.assertEqual if theme == 2 and one == ("marks", 0, 0) else self.assertNotEqual)(plain, drawn(one, theme=theme))
            year = drawn(theme=theme, zoom=1)
            self.assertNotEqual(year, drawn(("marks", 1, 1), theme=theme, zoom=1))
            self.assertNotEqual(year, drawn(("today", TODAY + 40, 1), theme=theme, zoom=1))
        # A name of 80 letters is cut on the screen.
        v = self.view(layout=False)
        v.lines.insert(0, "name 4 " + "Maaaaaaa" * 10)
        v.say("fit", 1).say("at", 10).say("draw", 10, 1, ONE, str(self.folder / "long"))
        said = v.say("state").run()
        self.assertEqual((said[-2]["outside"], said[-1]["least_size"], len(said[-1]["header"])), (0, [300, 352], 85))

    def test_text_can_be_read_on_any_ground_in_a_contrast_theme(self):
        """As Windows adjusts it: text in the colour of text on a plate of the window's colour, and nothing that is half there."""
        window, text, highlight, grey = (0x20, 0x20, 0x20), (255, 255, 255), (0xF0, 0xE3, 0x8E), (0xA6, 0xA6, 0xA6)  # blue, green, red
        link, chosen_text = (0xFC, 0xE9, 0x75), (0x50, 0x3B, 0x26)

        def drawn(*commands, at=9000, theme=2):
            v = self.view()
            for one in commands:
                v.say(*one)
            said = v.say("draw", at, theme, ONE, str(self.folder / "contrast")).run()[-1]
            data, wide = (self.folder / "contrast").read_bytes(), said["width"]
            return {(n % wide, n // wide): tuple(data[4 * n:4 * n + 3]) for n in range(len(data) // 4)}

        plain = drawn(("at", 9000))
        ground = [at for at, one in plain.items() if one == highlight]  # of today
        left, top = min(x for x, _ in ground), min(y for _, y in ground)
        self.assertEqual((max(x for x, _ in ground) - left, max(y for _, y in ground) - top), (37, 37))  # 40 with its soft edge
        plate = [(x, y) for y in range(top + 10, top + 26) for x in range(left + 12, left + 26)]
        off = drawn(("enable", 3, 0), ("at", 9000))
        for name, picture, ink in (("enabled", plain, text), ("disabled", off, grey)):
            with self.subTest(name):
                self.assertFalse({link, chosen_text} & set(picture.values()))
                inside = [picture[at] for at in plate]
                self.assertGreater(inside.count(window), 60)
                self.assertIn(ink, inside)
                self.assertNotIn(highlight, inside)
        self.assertNotIn(text, [off[at] for at in plate])
        # The line through a blocked day goes over its text and the plate of it.
        blocked = drawn(("block", 3, 0, TODAY - 3, TODAY - 3), ("at", 9000))
        apart = [at for at in plain if plain[at] != blocked[at]]
        x, y = (sum(at[k] for at in apart) // len(apart) for k in (0, 1))
        self.assertGreater(sum(abs(at[0] - x) < 7 and abs(at[1] - y) < 7 for at in apart), 5)
        # A zoom that fades in shows its text in full at once.
        for theme, whole in ((0, False), (2, True)):
            half = drawn(("at", 900), ("draw", 900, theme, ONE, str(self.folder / "before")), ("zoom", 1000, 1), at=1200, theme=theme)
            with self.subTest("a zoom on its way", theme=theme):
                self.assertEqual(max(min(one) for (x, y), one in half.items() if 2 < x < 290 and top < y < top + 100) > 250, whole)


class Using(Calendar):
    def center(self, state, part):
        left, top, wide, high = state["parts"][part]
        return left + wide / 2, top + high / 2

    def test_tab_goes_through_and_out(self):
        v = self.view().say("focus", 1, 1, 0, 1)
        for n in range(4):
            v.say("state").say("key", 10 + n, replay.KEYS["Tab"], 0, 0)
        for n in range(4):
            v.say("state").say("key", 20 + n, replay.KEYS["Tab"], replay.SHIFT, 0)
        said = v.run()
        self.assertEqual([one["focus"] for one in said if "mode" in one], [0, 1, 2, 3, 3, 2, 1, 0])
        self.assertEqual([one["used"] for one in said if "used" in one], [1, 1, 1, 0, 1, 1, 1, 0])
        self.assertEqual(self.last(self.view().say("enable", 1, 0).say("focus", 2, 1, 0, 1).say("key", 3, replay.KEYS["Tab"], 0, 0))["seen_focus"], 1)

    def test_a_press_that_is_cancelled_does_nothing(self):
        plain = self.last(self.view())
        x, y = self.center(plain, 2)
        for kind in (3, 10, 14):  # cancel, focus lost, leave
            for device in (0, 1, 2):
                v = self.view().say("point", 10, 0, device, x * ONE, y * ONE, 0, 0, 0).say("point", 10, 1, device, x * ONE, y * ONE, 0, 0, 0).say("point", 20, kind, device, x * ONE, y * ONE, 0, 0, 0)
                v.say("point", 30, 2, device, 200 * ONE, 200 * ONE, 0, 0, 0).say("at", 2000)
                with self.subTest(kind=kind, device=device):
                    end = self.last(v)
                    self.assertEqual((end["header"], end["offset"], end["chosen"]), (plain["header"], plain["offset"], []))
        # Let go elsewhere, and Space that is let go after another key.
        v = self.view().say("point", 10, 1, 0, x * ONE, y * ONE, 0, 0, 0).say("point", 20, 2, 0, 5 * ONE, 300 * ONE, 0, 0, 0).say("at", 2000)
        self.assertEqual(self.last(v)["header"], "May 2016")
        v = self.view().say("focus", 1, 1, 0, 1).say("key", 10, replay.KEYS["Space"], 0, 0).say("key", 11, replay.KEYS["Tab"], 0, 0).say("keyup", 12, replay.KEYS["Space"], 0).say("at", 2000)
        self.assertEqual(self.last(v)["mode"], 0)

    def test_a_finger_reaches_forty_units(self):
        plain = self.last(self.view())
        left, top, wide, high = plain["parts"][2]
        self.assertEqual((wide, high), (34, 36))
        x, y = left + wide / 2, top + high / 2
        for dx, dy, hit in ((19.5, 0, 1), (-19.5, 0, 1), (0, 19.5, 1), (0, -19.5, 1), (0, 21.5, 0)):
            v = self.view().say("point", 10, 1, 1, (x + dx) * ONE, (y + dy) * ONE, 0, 7, 0).say("point", 40, 2, 1, (x + dx) * ONE, (y + dy) * ONE, 0, 7, 0).say("at", 2000)
            with self.subTest(dx=dx, dy=dy):
                self.assertEqual(self.last(v)["header"], "June 2016" if hit else "May 2016")
        for _, (left, top, wide, high) in plain["items"]:
            self.assertGreaterEqual(min(wide, high), 40)

    def test_the_mirrored_day_under_a_mirrored_point(self):
        """With names that run right to left the days do, and Right goes to the day that stands at the right."""
        def arabic():
            v = self.view(layout=False)
            v.lines.insert(0, "name 0 \u064a\u0646\u0627\u064a\u0631")
            return v.say("rtl", 1).say("fit", 1).say("focus", 2, 1, 1, 1)
        plain, mirrored = self.last(self.view()), self.last(arabic())
        self.assertEqual([one[0] for one in plain["items"]], [one[0] for one in mirrored["items"]])
        for (_, a), (day_, b) in zip(plain["items"], mirrored["items"]):
            self.assertAlmostEqual(300 - a[0] - a[2], b[0], 3)
            if day_ in (TODAY, TODAY + 1, TODAY - 5):
                x, y = (b[0] + b[2] / 2) * ONE, (b[1] + b[3] / 2) * ONE
                v = arabic().say("point", 10, 1, 1, x, y, 0, 7, 0).say("point", 40, 2, 1, x, y, 0, 7, 0)
                self.assertEqual(self.last(v)["chosen"], [[day_, day_]])
        for part in range(3):
            self.assertAlmostEqual(300 - plain["parts"][part][0] - plain["parts"][part][2], mirrored["parts"][part][0], 3)
        self.assertEqual(self.last(arabic().say("key", 10, replay.KEYS["Right"], 0, 0))["day"], TODAY - 1)
        self.assertEqual(self.last(arabic().say("key", 10, replay.KEYS["Left"], 0, 0))["day"], TODAY + 1)

    def test_right_on_the_last_day_goes_to_the_first(self):
        v = self.view(today=replay.day(2016, 5, 31)).say("focus", 1, 1, 1, 1).say("key", 2, replay.KEYS["Right"], 0, 0).say("at", 2000)
        end = self.last(v)
        self.assertEqual((end["day"], end["header"]), (replay.day(2016, 6, 1), "June 2016"))

    def test_reduced_animation_is_there_at_once(self):
        for act in (("tap", 100, 0), ("tap", 100, 2)):
            still = self.view().say("reduce", 1, 1).say(*act).say("sample", 100).run()[-1]
            end = self.view().say(*act).say("sample", 5000).run()[-1]
            moving = self.view().say(*act).say("sample", 116).run()[-1]
            self.assertEqual(still, end)
            self.assertNotEqual(moving, end)

    def test_a_disabled_view_takes_nothing(self):
        plain = self.last(self.view())
        v = self.view().say("enable", 1, 0).say("tapday", 100, TODAY).say("tap", 200, 0).say("tap", 300, 2).say("inview", 400, 4, 0, 0, 0, -120).say("focus", 500, 1, 1, 1).say("key", 600, replay.KEYS["Right"], 0, 0)
        v.say("key", 700, replay.KEYS["Space"], 0, 0).say("at", 3000)
        end = self.last(v)
        self.assertEqual((end["header"], end["offset"], end["chosen"], end["shown"], end["up"]), (plain["header"], plain["offset"], [], TODAY, 0))


class Listeners(Calendar):
    # Ways that choose, scroll or zoom, by the kind of the event that each brings about.
    WAYS = {0: [("tapday", 1000, TODAY + 2), ("choose", 1000, TODAY + 2, TODAY + 2), ("select", 1000, 0), ("block", 1000, 0, TODAY - 3, TODAY - 3), ("limits", 1000, TODAY, TODAY + 90), ("key", 1000, 0x20, 0, 0),
                ("peer", "select 22")],
            1: [("tap", 1000, 0), ("tap", 1000, 2), ("show", 1000, TODAY + 90), ("zoom", 1000, 2), ("key", 1000, 0x22, 0, 0), ("key", 1000, 0x26, 2, 0), ("limits", 1000, TODAY + 60, TODAY + 90), ("names", 1000, 6, 0),
                ("peer", "invoke May 2016"), ("peer", "invoke Next")]}

    def begun(self, way):
        v = self.view().say("peers").say("choose", 5, TODAY - 3, TODAY - 3).say("focus", 6, 1, 1, 1)
        if way == ("peer", "select 22"):
            v.say("select", 7, 1)
        return v

    def test_a_listener_ends_the_view(self):
        """The fixture fills the memory of the ended view and leaves with an error when a byte of it is another."""
        for kind, ways in self.WAYS.items():
            for way in ways:
                with self.subTest(kind=kind, way=way):
                    said = self.begun(way).say("on", kind, 1, "end").say(*way).say("at", 1500).say("tapday", 2000, TODAY).run()
                    self.assertEqual([one["told"] == ("selected", "shown")[kind] for one in said if "told" in one][-1:], [True], said)
                    ends = max(n for n, one in enumerate(said) if "told" in one)
                    self.assertFalse([one for one in said[ends + 1:] if "heard" in one or "told" in one])

    def test_the_last_word_is_the_listeners(self):
        for kind, ways in self.WAYS.items():
            for way in ways:
                v = self.begun(way).say("quiet").say("on", kind, 1, f"limits 1001 {TODAY - 40} {TODAY + 200}").say("on", kind, 1, "select 1001 2").say("on", kind, 1, f"choose 1001 {TODAY + 7} {TODAY + 8}")
                v.say("on", kind, 1, f"show 1001 {TODAY + 33}").say(*way).say("at", 5000).say("state")
                said = v.run()
                with self.subTest(kind=kind, way=way):
                    end = said[-1]
                    self.assertEqual((end["chosen"], end["least"], end["most"], end["shown"]), ([[TODAY + 7, TODAY + 8]], TODAY - 40, TODAY + 200, TODAY + 33))
                    # What came and went, one event after the other, leads from nothing to what is chosen now.
                    days = set()
                    for came, went in self.told(said):
                        self.assertFalse(days & set(replay.days(came)))
                        self.assertLessEqual(set(replay.days(went)), days)
                        days = days - set(replay.days(went)) | set(replay.days(came))
                    self.assertEqual(days, {TODAY + 7, TODAY + 8})

    def test_two_that_answer_each_other_come_to_an_end(self):
        """Each event takes the day out or puts it back in, 99 times over. After the sixteenth the view takes nothing more until the listener is through."""
        v = self.view().say("select", 1, 2).say("on", 0, 99, f"activate 1001 3 {TODAY + 1}")
        said = v.say("tapday", 1000, TODAY + 3).say("state").say("quiet").say("tapday", 3000, TODAY - 5).run()
        step = replay.steps_said(said)[0][1]
        self.assertEqual(len(self.told(step)), 16)
        self.assertEqual([one["activate"] for one in said if "activate" in one], [1] * 15 + [0])
        self.assertEqual(self.last(v)["chosen"], [[TODAY - 5] * 2, [TODAY + 1] * 2, [TODAY + 3] * 2])

    def test_a_blocked_range_can_be_answered(self):
        v = self.view().say("select", 1, 3).say("block", 2, 0, TODAY + 1, TODAY + 1).say("on", 2, 1, f"choose 1001 {TODAY - 9} {TODAY - 8}").say("tapday", 1000, TODAY).say("tapday", 2000, TODAY + 3)
        self.assertEqual((self.last(v)["chosen"], self.last(v)["open"]), ([[TODAY - 9, TODAY - 8]], 0))
        said = self.view().say("select", 1, 3).say("block", 2, 0, TODAY + 1, TODAY + 1).say("on", 2, 1, "end").say("tapday", 1000, TODAY).say("tapday", 2000, TODAY + 3).run()
        self.assertEqual(said[-1], {"told": "blocked", "day": TODAY + 1})


class Peers(Calendar):
    """What a screen reader finds and does. tests/calendar_window.py holds the same tree against WinUI's."""
    ON, FOCUSABLE = 1, 4  # IM_PEER_STATE_ENABLED and IM_PEER_STATE_KEYBOARD_FOCUSABLE
    GONE = 2  # IM_PEER_ERR_REMOVED

    def heard(self, said, *kinds):
        return [(one["heard"], one.get("name", one.get("text"))) for one in said if one.get("heard") in kinds]

    def tree(self, view):
        return view.say("dump").run()[-1]

    def test_the_tree_in_each_zoom(self):
        month = self.tree(self.view().say("peers").say("choose", 3, TODAY - 1, TODAY - 1))
        self.assertEqual({key: month[key] for key in ("class", "id", "rows", "columns", "several", "required", "selected", "value", "readonly", "headers")},
                         {"class": "CalendarView", "id": "controls:CalendarView", "rows": 6, "columns": 7, "several": 0, "required": 0, "selected": 1, "value": "May 19, 2016", "readonly": 1, "headers": 7})
        names = [one["name"] for one in month["children"]]
        self.assertEqual(names[:11], ["May 2016", "Previous", "Next", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "1"])
        self.assertEqual((names[29], len(names)), ("20, today", 10 + 42))
        for n, one in enumerate(month["children"][10:]):
            self.assertEqual((one["class"], one["cell"], one["over"], one["same"], one["chosen"]), ("CalendarViewDayItem", [n // 7, n % 7, 1, 1], names[3 + n % 7], 1, int(n == 18)))
        for zoom, header, first in ((1, "2016", "January"), (2, "2010 - 2019", "2008")):
            view = self.tree(self.view().say("peers").say("zoom", 3, zoom).say("at", 2000))
            names = [one["name"] for one in view["children"]]
            self.assertEqual((names[:4], len(names), view["rows"], view["columns"], view["headers"], view["value"]), ([header, "Previous", "Next", first], 19, 4, 4, 0, header))
            for n, one in enumerate(view["children"][3:]):
                self.assertEqual((one["class"], one["cell"], one["over"], one["same"]), ("CalendarViewItem", [n // 4, n % 4, 1, 1], "", 1))
        self.assertFalse(view["children"][0]["flags"] & self.ON)

    def test_a_screen_reader_moves_the_focus(self):
        names = {"May 2016": 0, "Previous": 1, "Next": 2, "22": 3}
        for name, part in names.items():
            end = self.last(self.view().say("peers").say("peer", f"focus {name}"))
            self.assertEqual((end["focus"], end["seen_focus"], end["shown"]), (part, 1, TODAY + 2 if part == 3 else TODAY), name)
        year = self.last(self.view().say("peers").say("zoom", 2, 1).say("at", 2000).say("peer", "focus March").say("key", 2001, replay.KEYS["Enter"], 0, 0).say("at", 4000))
        self.assertEqual((year["mode"], year["header"]), (0, "March 2016"))
        # Not to what is off: a blocked day, an arrow at the end, a view that is off, a name of the week.
        off = (("22", ("block", 3, 0, TODAY + 2, TODAY + 2)), ("Next", ("limits", 3, TODAY - 90, TODAY)), ("22", ("enable", 3, 0)), ("Monday", ("at", 3)))
        for name, change in off:
            v = self.view().say("peers").say(*change).say("peer", f"focus {name}")
            self.assertNotEqual(v.run()[-1]["result"], 0, name)
            self.assertEqual(self.last(v)["focus"], -1, name)

    def test_the_next_day_begins(self):
        names = lambda v: [one["name"] for one in self.tree(v)["children"]]
        plain = names(self.view().say("peers"))
        self.assertTrue([name for name in plain if "20" in name and name != "20"], plain)
        self.assertEqual(names(self.view().say("peers").say("today", TODAY + 1, 1)), names(self.view(today=TODAY + 1).say("limits", 1, replay.day(1916, 1, 1), replay.day(2116, 12, 31)).say("peers")))
        self.assertNotEqual(plain, names(self.view().say("peers").say("today", TODAY + 1, 1)))
        self.assertNotEqual(plain, names(self.view().say("peers").say("today", TODAY, 0)))

    def test_all_that_there_is_to_do_through_peers(self):
        v = self.view().say("select", 1, 2).say("peers")
        steps = (("invoke May 2016", "2016"), ("invoke 2016", "2010 - 2019"), ("invoke Next", "2020 - 2029"), ("invoke 2024", "2024"), ("invoke March", "March 2024"), ("invoke Previous", "February 2024"))
        for n, (act, _) in enumerate(steps):
            v.say("at", 2000 * (n + 1)).say("peer", act).say("at", 2000 * (n + 1) + 1500).say("state")
        said = v.run()
        self.assertEqual([one["header"] for one in said if "mode" in one], [header for _, header in steps])
        self.assertEqual([one["result"] for one in said if "peer" in one], [0, 0, 0, self.GONE, self.GONE, 0])  # a chosen year and month go with their zoom
        self.assertEqual(self.heard(said, "say"), [("say", "2020 - 2029"), ("say", "February 2024")])  # an arrow tells its page; a zoom moves the focus, which is heard anyway
        for act, chosen in (("select 14", [14]), ("add 16", [14, 16]), ("remove 14", [16]), ("select 29", [29])):
            v.say("peer", act).say("state")
        said = v.run()
        first = replay.day(2024, 2, 1) - 1
        self.assertEqual([[one - first for one in replay.days(state["chosen"])] for state in said if "mode" in state][-4:], [[14], [14, 16], [16], [29]])
        self.assertEqual(self.heard(said, "selected", "added", "removed"), [("selected", "14"), ("added", "16"), ("removed", "14"), ("removed", "16"), ("selected", "29")])

    def test_a_day_is_brought_into_view(self):
        v = self.view().say("weeks", 1, 2).say("fit", 1).say("peers").say("peer", "show 28").say("at", 3000).say("state")
        state = v.run()[-1]
        self.assertEqual(state["items"][0][0], replay.day(2016, 5, 22))

    def test_what_a_peer_refuses(self):
        blocked = self.view().say("block", 1, 0, TODAY + 1, TODAY + 1).say("peers").say("peer", "select 21").say("peer", "add 21").say("dump").say("state").run()
        self.assertEqual([one["result"] == 0 for one in blocked if "peer" in one], [False, False])
        self.assertEqual(blocked[-1]["chosen"], [])
        day_ = next(one for one in blocked[-2]["children"] if one["name"] == "21")
        self.assertFalse(day_["flags"] & (self.ON | self.FOCUSABLE))
        off = self.view().say("peers").say("enable", 1, 0)
        for act in ("invoke May 2016", "invoke Next", "select 19", "add 19", "show 30"):
            off.say("peer", act)
        said = off.say("at", 2000).say("dump").say("state").run()
        self.assertEqual([one["result"] == 0 for one in said if "peer" in one], [False] * 4 + [False])
        self.assertEqual((said[-1]["header"], said[-1]["chosen"]), ("May 2016", []))
        self.assertFalse(any(one["flags"] & (self.ON | self.FOCUSABLE) for one in said[-2]["children"]))
        # One day of one may go, several days are refused where one is allowed.
        said = self.view().say("peers").say("peer", "select 19").say("peer", "add 20, today").say("peer", "remove 19").say("state").run()
        self.assertEqual([one["result"] == 0 for one in said if "peer" in one], [True, False, True])
        self.assertEqual(said[-1]["chosen"], [])

    def test_what_is_said(self):
        v = self.view().say("select", 1, 3).say("block", 2, 0, TODAY + 3, TODAY + 3).say("peers")
        v.say("tapday", 1000, TODAY - 4).say("tapday", 2000, TODAY).say("tapday", 3000, TODAY + 1).say("tapday", 4000, TODAY + 6)
        self.assertEqual(self.heard(v.run(), "say"), [("say", "Days chosen: 5"), ("say", "Not available: May 23, 2016")])
        # A name of 80 letters is cut on the screen and whole here.
        long_ = "Maaaaaaa" * 10
        v = self.view(layout=False)
        v.lines.insert(0, "name 4 " + long_)
        self.assertEqual(self.tree(v.say("fit", 1).say("peers"))["children"][0]["name"], long_ + " 2016")

    def test_a_reader_that_leaves_or_ends_the_view(self):
        for act in ("peer invoke Next", "tapday 1000 16940", "zoom 1000 1", "limits 1000 16941 16950"):
            words = act.split(" ")
            said = self.view().say("peers").say("on", 0, 1, "end").say("on", 1, 1, "end").say(*words).say("at", 3000).run()
            ends = max((n for n, one in enumerate(said) if "told" in one), default=-1)
            self.assertGreaterEqual(ends, 0, act)
            self.assertFalse([one for one in said[ends + 1:] if "heard" in one or "told" in one], act)

    def test_with_little_memory_a_peer_is_missing_and_nothing_breaks(self):
        whole = len(self.tree(self.view().say("peers"))["children"])
        few = []
        for allowed in (0, 1, 2, 3, 5, 8, 13, 40):
            v = self.view().say("heap", allowed).say("peers").say("tap", 100, 2).say("at", 1400).say("tapday", 1500, TODAY + 20).say("heap", -1).say("tap", 3000, 1).say("at", 5000).say("state")
            said = v.run()
            self.assertEqual((said[-1]["header"], said[-1]["chosen"]), ("May 2016", [[TODAY + 20] * 2]), allowed)
            if next(one["peers"] for one in said if "peers" in one):
                few.append(len(self.tree(v)["children"]))
        self.assertTrue(few and set(few) == {whole}, few)  # once there is memory all are there





class Page(unittest.TestCase):
    """The page of the gallery, worked without a window by tests/fixtures/calendar_page.c."""
    def test_the_page_works_and_every_look_is_drawn(self):
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([str(built("calendar_page", folder)), str(FONTS[0])], capture_output=True, text=True, timeout=300)
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout[-2000:])
        self.assertRegex(done.stdout, r"[1-9][0-9]{3} allocations")  # each of them failed once in the run of one page


class Comparison(unittest.TestCase):
    """What tests/calendar_window.py refuses in a pair of pictures. test_live.py gives it those of real WinUI, on Windows alone."""
    WIDTH, HEIGHT = 96, 48
    BUSY = 48, 4, 40, 40

    def picture(self, *marks):
        """White, with rectangles (left, top, right, bottom, level) on it."""
        out = bytearray(b"\xff" * (4 * self.WIDTH * self.HEIGHT))
        for left, top, right, bottom, level in marks:
            for y in range(top, bottom):
                out[4 * (y * self.WIDTH + left):4 * (y * self.WIDTH + right)] = bytes((level, level, level, 255)) * (right - left)
        return bytes(out)

    def compare(self, windows, sdk, scale=1, mode="Month", theme="Light", drawn="render-target", text=()):
        spec = {"id": "planted", "theme": theme, "scale": scale, "properties": {"Calendar": {"busy": {"2016-05-17": []}, "mode": mode}}}
        left, top, width, height = self.BUSY
        day = {"ControlType": "DataItem", "Name": "17", "Rect": {"X": left / scale, "Y": top / scale, "Width": width / scale, "Height": height / scale},
               "Children": [{"ControlType": "Text", "Name": "17", "IsRaw": True, "Rect": dict(zip(("X", "Y", "Width", "Height"), at)), "Children": []} for at in text]}
        return calendar_window.check_frame(spec, windows, sdk, self.WIDTH, self.HEIGHT, {"automation": day, "scale_mode": drawn})

    def test_what_differs_is_refused(self):
        letter, bar = (9, 9, 12, 21, 0), (56, 32, 80, 36, 0)
        real = self.picture(letter, bar)
        self.assertEqual(self.compare(real, real), (0, 0))
        self.assertEqual(self.compare(real, self.picture(letter, (*bar[:4], 60)))[0], 0)  # how dark a bar is does not count
        for what, sdk in (("the letter is one unit to the right", self.picture((10, 9, 13, 21, 0), bar)), ("a ground of another colour", self.picture((0, 0, 40, 48, 251), letter, bar)),
                          ("no letter", self.picture(bar)), ("no bar", self.picture(letter)), ("a bar at another place", self.picture(letter, (56, 12, 80, 16, 0)))):
            with self.subTest(what), self.assertRaises(AssertionError):
                self.compare(real, sdk)
        with self.assertRaises(AssertionError):
            self.compare(real, real[:-4])

    def test_the_plate_of_a_contrast_theme_may_end_a_unit_aside_in_an_enlarged_picture(self):
        ground, text = (48, 4, 88, 44, 0), [(30, 8, 6, 8)]  # in units, at 200 %: 60 to 72 across and 16 to 32 down
        real, ours = self.picture(ground, (60, 16, 72, 32, 255)), self.picture(ground, (61, 17, 71, 31, 255))
        self.compare(real, ours, 2, theme="Contrast", text=text)
        for what, sdk, how in (("no plate", self.picture(ground), {}), ("a plate at another place", self.picture(ground, (60, 26, 72, 42, 255)), {}),
                               ("a window of that scale", ours, {"drawn": "native-dpi"}), ("another theme", ours, {"theme": "Dark"})):
            with self.subTest(what), self.assertRaises(AssertionError):
                self.compare(real, sdk, 2, text=text, **{"theme": "Contrast", **how})

    def test_the_years_and_a_scale_that_is_not_whole_have_more_room(self):
        real, soft = self.picture((10, 9, 12, 21, 0)), self.picture((10, 9, 12, 21, 125))
        for scale, mode in (1.5, "Month"), (1, "Year"):
            with self.subTest(scale=scale, mode=mode):
                self.assertGreater(self.compare(real, soft, scale, mode)[1], calendar_window.MEAN)
        with self.assertRaises(AssertionError):
            self.compare(real, soft)


if __name__ == "__main__":
    unittest.main()
