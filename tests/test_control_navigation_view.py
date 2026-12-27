"""ui/controls/navigation_view.c by itself: what a recording of the real one can not hold, because the program takes part, memory runs out, or
ours goes further than WinUI. What the real one did is in tests/test_nav_trace.py."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
import test_nav_trace as trace
from test_nav_trace import AT, BACK, ITEM, PAGE, PANES, SEARCH, SEARCH_BUTTON, SETTINGS, TOGGLE, entry
from test_control_scroll_view import built

INVOKED, CHOSEN, EXPANDING, COLLAPSED, OPENING, OPENED, CLOSING, CLOSED, DISPLAY, BACK_ASKED, FOCUS_GIVEN = range(11)
NAMES = ["ItemInvoked", "SelectionChanged", "Expanding", "Collapsed", "PaneOpening", "PaneOpened", "PaneClosing", "PaneClosed", "DisplayModeChanged", "BackRequested", "Focus"]
END, REFUSE, CHOOSE, ENTRIES, TURN, PANE = range(1, 7)
LIGHT, DARK, CONTRAST = 1, 0, 2


def setUpModule():
    global FOLDER, EXE
    FOLDER = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(FOLDER.cleanup)
    EXE = built("navigation_view", pathlib.Path(FOLDER.name))


class View(trace.View):
    """The view of the recordings, with short words for what the tests here do."""

    listened, every = (), []  # the acts of the listener, and all that was told, where `events` is what the last step told

    def __call__(self, *words):
        """Nothing is asked of a view that has ended."""
        if words[0] not in ("new", "words") and hasattr(self, "is_") and not self.is_["alive"]:
            return self.is_
        super().__call__(*words)
        self.every += self.is_["events"]
        return self.is_

    def at(self, name, dx=20, dy=18):
        x, y, *_ = self.of(name)
        return x + dx, y + dy

    def click(self, name, dx=20, dy=18, pre=""):
        at = self.at(name, dx, dy)
        self.events = []
        if pre != "@":
            self.pointer(pre + "move", *at)
        self.pointer(pre + "down", *at)
        return self.pointer(pre + "up", *at)

    def key(self, chord):
        *mods, key = chord.split("+")
        bits = sum({"Shift": 1, "Ctrl": 2, "Alt": 4}[m] for m in mods)
        self.events = []
        used = self("key", trace.KEYS[key], bits)["used"]
        self("keyup", trace.KEYS[key], bits)
        return used

    def again(self):
        """Listen as before, from the first act on."""
        self.listen(*self.listened)

    def listen(self, *acts):
        self.listened = acts
        for n, (kind, act, *of) in enumerate(acts):
            self("also" if n else "listen", kind, act, *of or [0])

    def n(self, name):
        return self.numbers[name]

    def told(self):
        """The events by their names and those of their entries."""
        return [(kind, self.names.get(of, of)) for kind, of, *_ in self.events]

    def chosen(self):
        return self.names.get(self.is_["selected"])

    def focused(self):
        part, of = self.is_["focus"]
        return self.names[of] if part == ITEM else part

    def picture(self, folder, scale=100, ground=None):
        file = pathlib.Path(folder, "picture")
        if not self("paint", file, *([ground] if ground else []))["done"]:
            raise AssertionError("not all of it was drawn")
        return Picture(memoryview(file.read_bytes()).cast("I"), 960 * scale // 100, scale / 100)

    def tree(self):
        self.say("tell")
        self.pipe.stdin.flush()
        return json.loads(self.pipe.stdout.readline())


class Picture:
    def __init__(self, pixels, width, scale):
        self.pixels, self.width, self.scale = pixels, width, scale

    def part(self, x, y, w, h):
        """The rows of a rectangle of the view, given in DIPs from its corner."""
        left, top, right, bottom = (round(v * self.scale) for v in (AT[0] + x, AT[1] + y, AT[0] + x + w, AT[1] + y + h))
        return [[p & 0xffffff for p in self.pixels[row * self.width + left:row * self.width + right]] for row in range(top, bottom)]


def state(view):
    """What stands, without what one call told."""
    return {k: v for k, v in view.is_.items() if k not in ("used", "done", "events", "heard", "now", "refused", "left")}


class Navigation(unittest.TestCase):
    maxDiff = 2000

    def view(self, name="keys Left", peers=False):
        """The recorder's view of that name: those of the keys have a header, a search box, a back button and something of the program."""
        view = View(EXE)

        def end():
            code = view.close()
            self.assertEqual(code, 0, "the view left memory or went where it should not")
        self.addCleanup(end)
        view.start(name)
        if peers:
            self.assertTrue(view("peers")["done"])
        return view


# Something that raises an event of each kind, by a pointer, a key, a call of the program and a client. The names are those of the recorder's views.
def acts():
    return [
        (INVOKED, "keys Left", lambda v: v.click("Home")),
        (INVOKED, "keys Left", lambda v: (v("give", ITEM, v.n("Home")), v.key("Enter"))),
        (INVOKED, "keys Left", lambda v: v("activate", ITEM, v.n("Home"))),
        (INVOKED, "keys Left", lambda v: v("ask", "select", b"Home".hex())),
        (INVOKED, "mouse Top", lambda v: (v.click("Mail"), v("time", 400), v.click("Inbox"))),
        (CHOSEN, "keys Left", lambda v: v.click("Home")),
        (CHOSEN, "keys Left", lambda v: v("choose", v.n("Home"))),
        (CHOSEN, "keys Left", lambda v: (v("listen", -1, 0), v("choose", v.n("Home")), v.again(), v("set", 0))),
        (CHOSEN, "keys Left", lambda v: v("ask", "select", b"Home".hex())),
        (CHOSEN, "overflow", lambda v: (v("place", *AT, 400, 300), v.click("TopNavOverflowButton"), v("time", 400), v.click("Item8"))),
        (EXPANDING, "keys Left", lambda v: v.click("Mail")),
        (EXPANDING, "keys Left", lambda v: v("expand", v.n("Mail"), 1)),
        (EXPANDING, "keys Left", lambda v: (v("give", ITEM, v.n("Mail")), v.key("Enter"))),
        (EXPANDING, "keys Left", lambda v: v("ask", "expand", b"Mail".hex())),
        (EXPANDING, "mouse Top", lambda v: v.click("Mail")),
        (COLLAPSED, "keys Left", lambda v: (v("expand", v.n("Mail"), 1), v("expand", v.n("Mail"), 0))),
        (COLLAPSED, "keys Left", lambda v: (v("expand", v.n("Mail"), 1), v("give", ITEM, v.n("Mail")), v.key("Enter"))),
        (COLLAPSED, "mouse Top", lambda v: (v.click("Mail"), v("time", 400), v.key("Escape"))),
        (COLLAPSED, "mouse Top", lambda v: (v.click("Mail"), v("time", 400), v.click("Page", 300, 200))),
        (COLLAPSED, "keys Left", lambda v: (v("expand", v.n("Mail"), 1), v("open", 0))),
        (COLLAPSED, "keys Left", lambda v: (v("expand", v.n("Mail"), 1), v("ask", "collapse", b"Mail".hex()))),
        *((kind, "keys LeftCompact", act) for kind in (OPENING, OPENED) for act in (lambda v: (v.click("TogglePaneButton"), v("time", 700)), lambda v: (v("open", 1), v("time", 700)),
                                                                                  lambda v: (v("activate", SEARCH_BUTTON), v("time", 700)))),
        *((kind, "keys LeftCompact", act) for kind in (CLOSING, CLOSED) for act in (lambda v: (v("open", 1), v("time", 700), v.click("Page", 500, 300), v("time", 700)),
                                                                                  lambda v: (v("open", 1), v("time", 700), v("give", ITEM, v.n("Home")), v.key("Escape"), v("time", 700)),
                                                                                  lambda v: (v("open", 1), v("time", 700), v.click("Home"), v("time", 700)),
                                                                                  lambda v: (v("open", 1), v("time", 700), v("open", 0), v("time", 700)))),
        (DISPLAY, "widths", lambda v: v("place", *AT, 700, 560)),
        (DISPLAY, "widths", lambda v: v("pane", PANES["LeftMinimal"])),
        (DISPLAY, "widths", lambda v: v("lengths", 1300, 1400, 320, 48)),
        (BACK_ASKED, "keys Left", lambda v: v.click("NavigationViewBackButton")),
        (BACK_ASKED, "keys Left", lambda v: (v("give", BACK, 0), v.key("Enter"))),
        (BACK_ASKED, "keys Left", lambda v: v("ask", "invoke", b"NavigationViewBackButton".hex())),
        (FOCUS_GIVEN, "keys LeftCompact", lambda v: (v.click("PaneAutoSuggestButton"), v("time", 700))),
        (FOCUS_GIVEN, "keys Left", lambda v: (v("focus", 1, 0, 0, 1), *(v.key("Tab") for _ in range(6)))),
        (FOCUS_GIVEN, "keys Left", lambda v: (v("give", ITEM, v.n("Home")), v.key("F6"))),
    ]


class Listeners(Navigation):
    """The program may do anything in an event, and may end the view in it."""

    def to_the_end(self, view, act):
        try:
            act(view)
        except KeyError as gone:  # the view is no more, so the rest of the act has nothing to stand on
            self.assertFalse(view.is_["alive"], gone)

    def test_the_view_can_end_in_every_event_and_is_not_touched_after(self):
        seen = set()
        for n, (kind, name, act) in enumerate(acts()):
            with self.subTest(NAMES[kind], act=n):
                view = self.view(name, peers=True)
                view.listen((kind, END))
                self.to_the_end(view, act)
                self.assertFalse(view.is_["alive"], view.events)
                self.assertEqual(view.is_["events"][-1][0], NAMES[kind], "nothing is told after the end")
                self.assertTrue(view("new")["done"], "all of it was given back")
                seen.add(kind)
        self.assertEqual(seen, set(range(11)))

    def holds(self, view):
        """What the events told, one after the other, leads to what stands now."""
        chosen, open_, listed = None, None, {}
        for kind, of, before, *_ in view.every:
            if kind == "SelectionChanged":
                if chosen is not None:
                    self.assertEqual(before, chosen, "each choice goes on from the one before it")
                self.assertNotEqual(of, before)
                chosen = of
            elif kind in ("Expanding", "Collapsed"):
                self.assertNotEqual(listed.get(of), kind, "an entry does not open twice")
                listed[of] = kind
            elif kind in ("PaneOpened", "PaneClosed"):
                self.assertEqual(open_, {"PaneOpened": "PaneOpening", "PaneClosed": "PaneClosing"}[kind], "a pane has begun what it ends")
                open_ = kind
            elif kind == "PaneOpening":
                self.assertNotEqual(open_, kind)
                open_ = kind
            elif kind == "PaneClosing":  # again when the first one was given up
                open_ = kind
        if chosen is not None:
            self.assertEqual(view.is_["selected"], chosen)
        if open_ and not view.is_["top"]:
            self.assertIn(open_, ("PaneOpened", "PaneClosing") if view.is_["open"] else ("PaneClosed",), "a pane that stays has only been about to close")
        for of, kind in listed.items():
            if str(of) in view.is_["items"]:
                self.assertEqual(view.is_["items"][str(of)]["expanded"], int(kind == "Expanding"), view.names[of])
        self.assertEqual(sum(one.get("selected") is True for one in self.all_of(view.tree())), int(view.chosen() is not None and str(view.is_["selected"]) in view.is_["items"]))

    def all_of(self, node):
        yield node
        for child in node["children"] or []:
            yield from self.all_of(child)

    def test_each_event_can_change_the_view_and_the_event_of_that_change_too(self):
        """Other entries, another choice, a pane that opens, closes or stands elsewhere: in an event of each kind, and in the event that this raises.
        Each of them has to be made in each kind of event, and afterwards that stands which was done last."""
        view, ran = self.view(peers=True), set()
        LEFT, TOP, MINIMAL = PANES["Left"], PANES["Top"], PANES["LeftMinimal"]

        def changes(plain):
            """Each change with the ways to it. Where a pane stands already as the change wants it, nothing would be told, so the other way first takes it elsewhere."""
            def nested(first, other, then):
                return [[first, then], [other[0], (other[1], *first), then]]
            return {
                "entries": [[(ENTRIES, 1)]], "choice": [[(CHOOSE, plain)]], "opens": [[(TURN, 1)]], "closes": [[(TURN, 0)]], "top": [[(PANE, TOP)]], "minimal": [[(PANE, MINIMAL)]],
                "choice, entries": [[(CHOOSE, plain), (CHOSEN, ENTRIES, 1)]], "choice, top": [[(CHOOSE, plain), (CHOSEN, PANE, TOP)]],
                "opens, choice": nested((TURN, 1), ((TURN, 0), CLOSED), (OPENING, CHOOSE, plain)),
                **{f"closes, {what}": [*nested((TURN, 0), ((TURN, 1), OPENED), then), [(PANE, LEFT), (DISPLAY, TURN, 0), then]] for what, then in (("choice", (CLOSING, CHOOSE, plain)), ("entries", (CLOSING, ENTRIES, 1)))},
                "minimal, entries": nested((PANE, MINIMAL), ((PANE, LEFT), DISPLAY), (DISPLAY, ENTRIES, 1)), "minimal, choice": nested((PANE, MINIMAL), ((PANE, LEFT), DISPLAY), (DISPLAY, CHOOSE, plain)),
                "expanded, closes": nested((PANE, LEFT), ((PANE, MINIMAL), DISPLAY), (DISPLAY, TURN, 0))}

        def stands(change, home, plain):
            """What a change that was made to its end leaves behind."""
            last = change.split(", ")[-1]
            if "entries" in change:
                self.assertLessEqual(set(view.is_["items"]), {str(view.n(home)), str(SETTINGS)})
                self.assertIn(view.chosen(), (None, home, "SettingsItem"))
                self.assertLessEqual({one["id"] for one in items(view.tree())}, {home, "SettingsItem"})
            elif "choice" in change:
                self.assertEqual(view.chosen(), plain)
            if "top" in change:
                self.assertEqual(view.is_["top"], 1)
            if "minimal" in change:
                self.assertEqual((view.is_["top"], trace.MODES[view.is_["mode"]]), (0, "Minimal"))
            if "expanded" in change:
                self.assertEqual(view.is_["top"], 0)
            if change == "opens":
                self.assertEqual(view.is_["open"], 1 - view.is_["top"], "at the top there is no pane that opens")
            if change == "opens, choice":  # a pane over the page closes with a choice, the program's too, as in WinUI
                self.assertEqual((view.is_["top"], view.is_["open"]), (0, int(trace.MODES[view.is_["mode"]] == "Expanded")))
            if last == "closes" or change.startswith("closes"):
                self.assertEqual(view.is_["open"], 0)

        names = list(changes(0))
        first_of = {}
        for number, (kind, name, act) in enumerate(acts()):
            whole = first_of.setdefault(kind, number) == number or number in (4, 9)  # every change for one act of a kind, and for the lists at the top; one for each other
            for change in names if whole else [names[number % len(names)]]:
                done = False
                for way in range(len(changes(0)[change])):
                    with self.subTest(NAMES[kind], act=number, change=change, way=way):
                        self.assertTrue(view("new")["done"], "all of it was given back")
                        view.start(name)
                        view("peers")
                        home, plain = ("Item1", "Item3") if name == "overflow" else ("Home", "Plain")
                        first, *then = changes(view.n(plain))[change][way]
                        view.listen((kind, *first), *then)
                        view.events, view.every = [], []
                        try:
                            act(view)
                        except KeyError:  # the change took away what the act goes on with
                            pass
                        view("time", 1400)
                        self.assertTrue(view.is_["alive"])
                        if view.is_["left"] == 0:
                            ran.add((kind, change))
                            stands(change, home, plain)
                        elif view.is_["left"] == len(then) and "choice" == change.split(", ")[0] and str(view.n(plain)) in view.is_["items"]:  # of the two only the first was made
                            stands("choice", home, plain)
                        self.holds(view)
                        done = view.is_["left"] == 0
                    if done:
                        break
        self.assertEqual({(NAMES[kind], change) for kind in range(11) for change in names} - {(NAMES[kind], change) for kind, change in ran}, set(), "each change was made in each event")

    def test_the_view_can_end_when_a_client_hears_of_it(self):
        for n, (_, name, act) in enumerate(acts()):
            with self.subTest(act=n):
                view = self.view(name, peers=True)
                view("deaf")
                self.to_the_end(view, act)
                self.assertTrue(view("new")["done"])

    def test_what_the_listener_did_last_is_what_stands(self):
        view = self.view()
        home, plain, mail = view.n("Home"), view.n("Plain"), view.n("Mail")
        view.listen((CHOSEN, CHOOSE, plain))
        view.click("Home")
        self.assertEqual((view.chosen(), view.told()), ("Plain", [("ItemInvoked", "Home"), ("SelectionChanged", "Home"), ("SelectionChanged", "Plain")]))
        view.listen((INVOKED, CHOOSE, mail))
        view.click("Home")
        self.assertEqual(view.chosen(), "Mail", "the entry that was pressed does not take the choice of the program away")
        self.assertEqual([one for one in view.told() if one[0] == "SelectionChanged"], [("SelectionChanged", "Mail")])
        view("choose", home)
        view.listen((CHOSEN, CHOOSE, mail), (CHOSEN, CHOOSE, home))
        view.click("Plain")
        self.assertEqual((view.chosen(), [one[1] for one in view.told() if one[0] == "SelectionChanged"]), ("Home", ["Plain", "Mail", "Home"]))

    def test_a_listener_may_take_the_entries_away(self):
        for kind, act in ((INVOKED, lambda v: v.click("Plain")), (CHOSEN, lambda v: v.click("Plain")), (EXPANDING, lambda v: v.click("Mail")), (CHOSEN, lambda v: v("ask", "select", b"Plain".hex())),
                          (EXPANDING, lambda v: v("ask", "expand", b"Mail".hex()))):
            with self.subTest(NAMES[kind]):
                view = self.view(peers=True)
                view.listen((kind, ENTRIES, 1))
                act(view)
                self.assertTrue(view.is_["alive"])
                view("time", 700)
                self.assertEqual(sorted(view.is_["items"], key=int), [str(view.n("Home")), str(SETTINGS)])
                self.assertIsNone(view.chosen())
                self.assertEqual([one["id"] for one in items(view.tree())], ["Home", "SettingsItem"])

    def test_a_second_event_inside_of_the_first_counts_too(self):
        view = self.view()
        view.listen((CHOSEN, CHOOSE, view.n("Plain")), (CHOSEN, ENTRIES, 1))
        view.click("Home")
        self.assertIsNone(view.chosen())
        self.assertEqual([one for one in view.told() if one[0] == "SelectionChanged"], [("SelectionChanged", "Home"), ("SelectionChanged", "Plain"), ("SelectionChanged", 0)])
        view = self.view("keys LeftCompact")
        view.listen((OPENING, TURN, 0), (CLOSING, PANE, PANES["Top"]))
        view("open", 1)
        view("time", 700)
        self.assertEqual((view.is_["top"], view.is_["open"]), (1, 0))
        self.assertLessEqual(sum(one[0] == "PaneOpening" for one in view.told()), 1)

    def test_the_pane_can_be_turned_and_moved_in_an_event(self):
        for kind, act, want in ((OPENING, lambda v: v("open", 1), 0), (CLOSING, lambda v: v("open", 0), 1), (OPENED, lambda v: v("open", 1), 0), (CLOSED, lambda v: v("open", 0), 1)):
            with self.subTest(NAMES[kind]):
                view = self.view("keys LeftCompact")
                view("open", int(not want))
                view("open", want)
                view("time", 700)
                view.listen((kind, TURN, want))
                act(view)
                view("time", 1400)
                self.assertEqual(view.is_["open"], want)
                self.assertIn(view.told()[-1][0], ("PaneOpened", "PaneClosing") if want else ("PaneClosed",), "a pane that stays has only been about to close")
        view = self.view("widths")
        view.listen((DISPLAY, PANE, PANES["Left"]))
        view("place", *AT, 700, 560)
        self.assertEqual(trace.MODES[view.is_["mode"]], "Expanded")

    def test_only_a_pane_that_is_put_away_in_passing_can_be_kept(self):
        for name, act in (("Escape", lambda v: (v("give", ITEM, v.n("Home")), v.key("Escape"))), ("beside it", lambda v: v.click("Page", 500, 300)),
                          ("Alt with Left", lambda v: (v("give", ITEM, v.n("Home")), v.key("Alt+Left")))):
            with self.subTest(name):
                view = self.view("keys LeftCompact")
                view("open", 1)
                view("time", 700)
                view.listen((CLOSING, REFUSE))
                act(view)
                view("time", 700)
                self.assertTrue(view.is_["open"])
                self.assertEqual([one[0] for one in view.told() if one[0].startswith("Pane")], ["PaneClosing"])
        for name, act in (("button", lambda v: v.click("TogglePaneButton")), ("program", lambda v: v("open", 0))):
            with self.subTest(name):
                view = self.view("keys LeftCompact")
                view("open", 1)
                view("time", 700)
                view.listen((CLOSING, REFUSE))
                act(view)
                view("time", 700)
                self.assertFalse(view.is_["open"])


    def test_a_choice_in_an_event_of_the_pane_stops_nothing(self):
        """A listener that chooses an entry while the pane closes or opens leaves the pane its way, this time and the next."""
        for kind, name, act in ((CLOSING, "keys LeftCompact", lambda v: (v("give", ITEM, v.n("Home")), v.key("Escape"))), (CLOSING, "keys LeftCompact", lambda v: v.click("Page", 500, 300)),
                                (CLOSING, "keys Left", lambda v: v.click("TogglePaneButton")), (COLLAPSED, "keys Left", lambda v: v("open", 0)), (CLOSED, "keys Left", lambda v: v("open", 0))):
            with self.subTest(NAMES[kind], view=name):
                view = self.view(name)
                view("open", 1)
                view("expand", view.n("Mail"), 1)
                view("time", 700)
                view.listen((kind, CHOOSE, view.n("Plain")))
                view.events = []
                act(view)
                view("time", 700)
                self.assertEqual((view.is_["open"], view.chosen()), (0, "Plain"))
                self.assertEqual(sorted(one[0] for one in view.told() if one[0].startswith(("Pane", "Coll"))), ["Collapsed", "PaneClosed", "PaneClosing"])
                for want in (1, 0, 1):
                    view.click("TogglePaneButton")
                    view("time", 700)
                    self.assertEqual(view.is_["open"], want)
        view = self.view("keys Left")
        view("open", 0)
        view("time", 700)
        view.listen((OPENING, CHOOSE, view.n("Plain")))
        view.click("TogglePaneButton")
        view("time", 700)
        self.assertEqual((view.is_["open"], view.chosen(), [one[0] for one in view.told() if one[0].startswith("Pane")]), (1, "Plain", ["PaneOpening", "PaneOpened"]))
        view = self.view("mouse Top")
        view.click("Mail")
        view.listen((COLLAPSED, CHOOSE, view.n("Home")))
        view("pane", PANES["Left"])
        view("time", 700)
        self.assertEqual((view.is_["top"], view.chosen()), (0, "Home"), "what the program asked for is done")


class Rows(Navigation):
    """What the program gives as the entries."""

    def test_a_row_that_is_wrong_is_refused_whole(self):
        good = [(1, 0, 0, 0), (2, 0, 1, 0), (3, 1, 0, 0), (4, 2, 0, 0), (5, 0, 0, 1)]  # number, kind, depth, footer
        wrong = {"0 as a number": [(0, 0, 0, 0)], "the number of the settings": [(SETTINGS, 0, 0, 0)], "a number twice": [(1, 0, 0, 0), (1, 0, 0, 0)], "it begins inside": [(1, 0, 1, 0)],
                 "two steps in": [(1, 0, 0, 0), (2, 0, 2, 0)], "inside a header": [(1, 1, 0, 0), (2, 0, 1, 0)], "inside a separator": [(1, 2, 0, 0), (2, 0, 1, 0)],
                 "more after the footer": [(1, 0, 0, 1), (2, 0, 0, 0)], "a depth below 0": [(1, 0, -1, 0)]}
        view = self.view()

        def give(row):
            view("clear")
            for number, kind, depth, footer in row:
                view.say("add", number, kind, depth, footer, 0, 0, 65, -1, b"Name".hex(), b"id".hex())
            return view("set")["done"]
        self.assertTrue(give(good))
        view("choose", 1)
        view("expand", 1, 1)
        view("give", ITEM, 2)
        before = state(view)
        for what, row in wrong.items():
            with self.subTest(what):
                self.assertFalse(give(row))
                self.assertEqual(state(view), before)
                self.assertEqual(view.is_["events"], [])
        self.assertTrue(give([]))
        self.assertEqual(sorted(view.is_["items"]), [str(SETTINGS)])

    def test_a_new_row_keeps_what_stays_and_tells_what_goes(self):
        view = self.view()
        view("choose", view.n("Inbox"))
        view("expand", view.n("Mail"), 1)
        view("give", ITEM, view.n("Inbox"))
        view.entries.insert(0, entry("New", "New"))
        view.events = []
        view.fill()
        self.assertEqual((view.chosen(), view.focused(), view.events), ("Inbox", "Inbox", []))
        self.assertIn(str(view.n("Sent")), view.is_["items"])
        view.entries.remove(view.find("Home"))
        mail = view.find("Mail")
        mail["children"] = mail["children"][1:]
        view.fill()
        self.assertEqual(view.told(), [("SelectionChanged", 0)])
        self.assertEqual((view.chosen(), view.focused()), (None, "Sent"), "the focus goes to the next one")
        view.settings = False
        view.buttons()
        view.entries = [one for one in view.entries if one["name"] in ("New", "Group")]
        view.fill()
        self.assertEqual(view.focused(), "New", "or to the one before")
        view.entries = []
        view.fill()
        self.assertEqual(view.focused(), TOGGLE)

    def test_every_text_has_a_place(self):
        view = self.view()
        long = "Wide " * 200
        view.entries = [entry("Empty", ""), entry("Long", long, "L"), entry("Right", "\u05e9\u05dc\u05d5\u05dd", "R")]
        view.fill()
        view.say("add", 900, 0, 0, 0, 0, 0, 65, -1, b"broken \xff\xc3 end".hex(), b"broken".hex())
        self.assertTrue(view("set")["done"])
        with tempfile.TemporaryDirectory() as folder:
            for mode in PANES.values():
                view("pane", mode)
                view("open", 1)
                view("time", 700)
                view.picture(folder)
                for one in view.is_["items"].values():
                    if "text" in one:
                        self.assertLessEqual(one["text"][0] + one["text"][2], one["row"][0] + one["row"][2] + .01)


    def test_an_entry_as_deep_as_there_is_has_a_place(self):
        """1,100 entries, each inside the one before: 31 units for each are more than a fixed-point number of the kit holds."""
        view = self.view()
        view("brief", 1)
        view("clear")
        for k in range(1100):
            view.say("add", k + 1, 0, k, 0, 0, 0, 65 if k % 2 else 0, -1, b"Deep".hex(), b"deep".hex())
        self.assertTrue(view("set")["done"])
        for k in range(1099):  # one at a time: a pipe of Windows holds few answers that nobody has read
            self.assertTrue(view("expand", k + 1, 1)["done"])
        for mode, scale in (("Left", 100), ("LeftCompact", 300), ("Top", 200), ("Left", 300)):
            with self.subTest(mode, scale=scale):
                view("place", *AT, 700, 560, scale)
                view("pane", PANES[mode])
                view("time", 700)
                view("expand", 1, 1)
                view("choose", 1100)
                view("time", 700)
                self.assertTrue(view("give", ITEM, 1100)["done"])
                view("time", 700)
                one = view.is_["items"]["1100"]
                self.assertTrue(all(one["row"][0] <= one[part][0] <= one["row"][0] + one["row"][2] + 48 for part in ("icon", "mark")), one)
                self.assertTrue(view.picture(FOLDER.name, scale) if scale < 200 else True)

    def test_a_long_footer_at_the_top_has_a_place(self):
        view = self.view("mouse Top", peers=True)
        view("clear")
        view.say("add", 1, 0, 0, 0, 0, 0, 65, -1, b"First".hex(), b"first".hex())
        for k in range(3000):
            view.say("add", k + 2, 0, 0, 1, 0, 0, 65, -1, (b"A long name " * 8).hex(), b"foot".hex())
        self.assertTrue(view("set")["done"])
        for places in ((0, 0, 0, 0), (16000, 16000, 16000, 16000)):
            view("places", 0, 1, *places, 1, 1, 0, "-")
            for rtl in (0, 1):
                view("rtl", rtl)
                view("time", 700)
                rows = [one["row"] for one in view.is_["items"].values() if one["list"] == 1 and "row" in one]  # those that are too far away have no width
                self.assertGreater(len(rows), 10)
                self.assertTrue(all(w >= 0 and abs(x) <= 32768 for x, _y, w, _h in rows))
                self.assertEqual([one[0] for one in rows], sorted((one[0] for one in rows), reverse=bool(rtl)))
                self.assertGreater(rows[0][2], 300, "the first ones have their width")
                view.tree()

    def test_the_focus_is_never_on_what_cannot_have_it(self):
        for what in ("disabled", "header"):
            for name in ("mouse Left", "mouse Top"):
                with self.subTest(what, view=name):
                    view = self.view(name)
                    view("choose", view.n("Home"))
                    view("give", ITEM, view.n("Home"))
                    home = view.find("Home")
                    home.update({"disabled": True} if what == "disabled" else {"kind": "header"})
                    view.events = []
                    view.fill()
                    self.assertEqual(view.focused(), "Mail", "the next one has it")
                    self.assertEqual((view.chosen(), view.told()), ("Home", []) if what == "disabled" else (None, [("SelectionChanged", 0)]), "what is off stays chosen, and a header never is")
                    view.events = []
                    self.assertFalse(view("activate", ITEM, view.n("Home"))["done"])
                    self.assertEqual(view.events, [])
        view = self.view("mouse LeftCompact")
        view.click("Mail")
        view.find("Mail")["disabled"] = True
        view.fill()
        self.assertNotIn("popup", view.is_["parts"], "an entry that is off has no open list")

    def test_the_settings_are_gone_for_every_call(self):
        view = self.view("mouse Left", peers=True)
        view("choose", SETTINGS)
        view.settings = False
        view.buttons()
        self.assertIsNone(view.chosen())
        view.events = []
        for words in (("activate", ITEM, SETTINGS), ("choose", SETTINGS), ("give", ITEM, SETTINGS)):
            with self.subTest(words[0]):
                self.assertFalse(view(*words)["done"])
                self.assertEqual((view.chosen(), view.events), (None, []))


class Keys(Navigation):
    """Keys that WinUI has not, or leaves to the program."""

    def test_f6_goes_between_the_pane_and_the_page(self):
        view = self.view()
        view("give", ITEM, view.n("Plain"))
        self.assertTrue(view.key("F6"))
        self.assertEqual((view.focused(), view.told()), (PAGE, [("Focus", 0)]))
        self.assertTrue(view.key("F6"))
        self.assertEqual(view.focused(), "Plain", "back to where it was")
        view.key("F6")
        view.entries.remove(view.find("Plain"))
        view.fill()
        view("pane", PANES["LeftCompact"])
        view("time", 700)
        self.assertTrue(view.key("F6"))
        self.assertNotIn(view.focused(), (PAGE, -1, 0), "the entry is gone, and still there is a way back into the pane")

    def test_the_search_button_opens_the_pane_and_escape_gives_the_focus_back(self):
        view = self.view("keys LeftCompact")
        view("give", SEARCH_BUTTON, 0)
        view.key("Enter")
        view("time", 700)
        self.assertEqual((view.is_["open"], view.focused()), (1, SEARCH))
        self.assertIn(("Focus", 0), view.told())
        view.key("Escape")
        view("time", 700)
        self.assertEqual((view.is_["open"], view.focused()), (0, SEARCH_BUTTON))

    def test_a_key_that_is_not_used_goes_on(self):
        view = self.view()
        view("give", ITEM, view.n("Home"))
        for key in ("Ctrl+Home", "Alt+Down", "GoBack", "Escape", "Alt+Left", "Ctrl+Enter"):
            with self.subTest(key):
                before = state(view)
                self.assertFalse(view.key(key))
                self.assertEqual((state(view), view.events), (before, []))
        view("focus", 0)
        for key in trace.KEYS:
            with self.subTest(key, focus="elsewhere"):
                self.assertFalse(view.key(key))

    def test_a_flyout_goes_with_what_it_hangs_from(self):
        """The button for the rest can go with another width, and an entry with an open list can go behind it."""
        view = self.view("overflow none")
        view("place", *AT, 500, 300)
        view.click("TopNavOverflowButton")
        view("time", 400)
        self.assertGreater(view.is_["parts"]["popup"][2], 0)
        view("place", *AT, 1600, 300)
        self.assertTrue(view.key("F6"), "nothing invisible keeps the keys")
        view.click("Item3")
        self.assertEqual(view.chosen(), "Item3", "nor a click")
        view = self.view("mouse Top", peers=True)
        view("give", ITEM, view.n("Mail"))
        view.key("Enter")
        view("time", 400)
        view.events = []
        view("place", *AT, 260, 560)
        view("time", 700)
        self.assertEqual(view.told(), [("Collapsed", "Mail")])
        self.assertEqual(view.focused(), trace.OVERFLOW)
        self.assertNotIn("popup", view.is_["parts"])
        view.click("TopNavOverflowButton")
        view("time", 400)
        self.assertGreater(view.is_["parts"]["popup"][2], 0)

    def test_an_entry_out_of_the_rest_takes_the_focus_along(self):
        view = self.view("overflow none")
        view("place", *AT, 500, 300)
        view.click("TopNavOverflowButton")
        view("time", 400)
        inside = [view.names[int(k)] for k, one in view.is_["items"].items() if one["list"] == 2]
        self.assertGreater(len(inside), 1)
        view("give", ITEM, view.n(inside[-1]))
        view.key("Enter")
        view("time", 700)
        self.assertEqual(view.chosen(), inside[-1])
        self.assertEqual(view.is_["items"][str(view.n(inside[-1]))]["list"], 0)
        self.assertTrue(view.key("Left"))
        self.assertNotEqual(view.focused(), inside[-1])
        self.assertTrue(view.key("Right"))
        self.assertEqual(view.focused(), inside[-1])

    def test_an_entry_that_the_program_chooses_in_the_rest_stays_there_until_the_room_changes(self):
        """As in WinUI: the mark of the entry before it shrinks to its left end, the page comes from the left, and the way back is the other way round."""
        view = self.view("overflow none")
        view("place", *AT, 500, 300)
        view("choose", view.n("Item1"))
        view("time", 700)
        shown = [name for name, one in ((view.names[int(k)], one) for k, one in view.is_["items"].items()) if one["list"] == 0]
        self.assertNotIn("Item8", shown)
        view.events = []
        view("choose", view.n("Item8"))
        self.assertEqual([(kind, view.names[of], trace.WAYS[way]) for kind, of, _was, way, *_ in view.events], [("SelectionChanged", "Item8", "FromLeft")])
        self.assertEqual(view.chosen(), "Item8")
        view("time", 700)
        self.assertEqual([view.names[int(k)] for k, one in view.is_["items"].items() if one["list"] == 0], shown, "the row stands as it stood")
        view.events = []
        view("choose", view.n("Item1"))
        self.assertEqual([(kind, view.names[of], trace.WAYS[way]) for kind, of, _was, way, *_ in view.events], [("SelectionChanged", "Item1", "FromRight")])
        view("choose", view.n("Item8"))
        view("place", *AT, 490, 300)
        self.assertEqual(view.is_["items"][str(view.n("Item8"))]["list"], 0, "another room is measured, and the chosen entry gets its place in it")


class Memory(Navigation):
    """When memory runs out a call changes nothing, or does all of it and a screen reader gets the rest with the next step. Each allocation fails in
    its turn, first that one alone and then with all after it, until a call asks for none that fails."""

    def view(self, name="keys Left", peers=False):
        """The program of the test starts its view again, and refuses to when the one before kept memory: a new program for each allocation costs minutes."""
        if not hasattr(self, "only"):
            self.only = super().view(name, peers)
            return self.only
        self.only.start(name)
        if peers:
            self.assertTrue(self.only("peers")["done"])
        return self.only

    def each(self, make, *words):
        """`make` gives a view that is ready for the call. How many calls were refused, and how many went on without something."""
        clean = make()
        self.assertTrue(clean(*words)["done"])
        events, heard = clean.is_["events"], "heard" in clean.is_
        clean("time", 32)
        want, tree = state(clean), clean.tree()
        refused = went_on = 0
        for once in (1, 0):
            view = make()
            before, peers = state(view), view.tree()
            for n in range(1, 2000):
                view("fail", n, once)
                view(*words)
                done, failed, told = view.is_["done"], view.is_["refused"], view.is_["events"]
                said = view.is_.get("heard", [])
                view("fail", 0)
                with self.subTest(words=words, allocation=n, once=once):
                    if not done:
                        self.assertGreater(failed, 0)
                        self.assertEqual((told, said, state(view), view.tree()), ([], [], before, peers))
                        refused += 1
                        continue
                    view("time", 32)
                    self.assertEqual((told, state(view), view.tree()), (events, want, tree))
                if not failed:
                    break
                went_on += 1
                view = make()
            else:
                self.fail("it never came to an end")
        self.assertTrue(went_on or not heard)
        return refused, went_on

    def test_a_new_row(self):
        for peers in (False, True):
            for name in ("mouse Left", "mouse Top", "mouse LeftCompact"):
                def make():
                    view = self.view(name, peers)
                    view("choose", view.n("Inbox"))
                    view("give", ITEM, view.n("Mail"))
                    view("expand", view.n("Mail"), 1)
                    view("time", 700)
                    view("clear")
                    view.say("add", view.n("Mail"), 0, 0, 0, 0, 0, 65, 3, b"Mail".hex(), b"Mail".hex())
                    view.say("add", 900, 0, 1, 0, 0, 0, 65, -1, b"Inside".hex(), b"inside".hex())
                    for k in range(12):
                        view.say("add", 1000 + k, 0, 0, 0, 0, 0, 65, -1, b"Another".hex(), f"other{k}".encode().hex())
                    return view
                with self.subTest(name, peers=peers):
                    refused, _ = self.each(make, "set")
                    self.assertGreaterEqual(refused, 4 if "Top" in name else 2, "the texts that are seen at once are measured before anything changes")

    def test_the_peers(self):
        full = self.view(peers=True).tree()
        for once in (1, 0):
            for n in range(1, 400):
                view = self.view()
                view("fail", n, once)
                view("peers")
                made, failed = view.is_["done"], view.is_["refused"]
                view("fail", 0)
                with self.subTest(allocation=n, once=once):
                    if made:
                        view("time", 32)
                        self.assertEqual(view.tree(), full, "the next step brings what had no memory")
                    else:
                        self.assertTrue(view("unpeer")["done"])
                        self.assertTrue(view("peers")["done"])
                        self.assertEqual(view.tree(), full)
                if not failed:
                    break
            self.assertGreater(n, 2)

    def test_a_list_that_opens(self):
        for name, act in (("mouse Top", lambda v: ("expand", v.n("Mail"), 1)), ("mouse LeftCompact", lambda v: ("expand", v.n("Mail"), 1)), ("mouse Left", lambda v: ("expand", v.n("Mail"), 1))):
            def make():
                view = self.view(name, True)
                view("time", 700)
                return view
            with self.subTest(name):
                self.each(make, *act(make()))


class Contract(Navigation):
    def test_the_template_and_its_states(self):
        view = self.view()
        view.say("template")
        view.pipe.stdin.flush()
        is_ = json.loads(view.pipe.stdout.readline())
        self.assertTrue(is_["there"], "IM_NAVIGATION_VIEW_TEMPLATE_KEY is no key of im_templates")
        self.assertEqual(is_["states"], ["Expanded", "Compact", "MinimalWithBackButton", "TopNavigationMinimal"])


class Peers(Navigation):
    """What a client of the automation does and reads."""

    def test_a_client_does_what_a_user_does(self):
        view = self.view(peers=True)

        def ask(what, who):
            view.events = []
            return view("ask", what, who.encode().hex())["done"]
        self.assertTrue(ask("select", "Home"))
        self.assertEqual((view.chosen(), view.told()), ("Home", [("ItemInvoked", "Home"), ("SelectionChanged", "Home")]))
        self.assertTrue(ask("select", "Home"))
        self.assertEqual([one for one in view.told() if one[0] == "SelectionChanged"], [])
        self.assertTrue(ask("expand", "Mail"))
        self.assertTrue(ask("expand", "Mail"))
        self.assertEqual(view.told(), [], "it is open already")
        self.assertIn("Inbox", [one["id"] for one in items(view.tree())])
        self.assertTrue(ask("collapse", "Mail"))
        self.assertNotIn("Inbox", [one["id"] for one in items(view.tree())])
        for what, who in (("select", "Off"), ("expand", "Home"), ("invoke", "Home")):
            with self.subTest(what, of=who):
                before = state(view)
                self.assertFalse(ask(what, who))
                self.assertEqual(state(view), before)
        self.assertTrue(ask("remove", "Home"))
        self.assertEqual((view.chosen(), view.told()), (None, [("SelectionChanged", 0)]))
        self.assertTrue(ask("focus", "Plain"))
        self.assertEqual(view.focused(), "Plain")
        self.assertIn("focus Without a picture", view.is_["heard"])

    def test_the_id_of_an_entry_stays_with_it(self):
        view = self.view(peers=True)
        before = [one["id"] for one in items(view.tree())]
        self.assertEqual(before, ["Home", "Mail", "Off", "Plain", "Help", "SettingsItem"])
        view.entries.insert(0, entry("New", "Home"))
        view.fill()
        self.assertEqual([one["id"] for one in items(view.tree())], ["New", *before])
        self.assertEqual([(one["at"], one["of"]) for one in items(view.tree())][:2], [(1, 2), (2, 2)], "a header ends a set")

    def test_places_in_a_set_follow_the_mode(self):
        """At the top the entries in sight and those behind the button are two sets, and at the left there is one."""
        view = self.view("overflow none", peers=True)
        want = [(one["at"], one["of"]) for one in items(view.tree())]
        view("place", *AT, 500, 300)
        view("time", 400)
        narrow = [(one["at"], one["of"]) for one in items(view.tree())]
        self.assertLess(narrow[0][1], want[0][1])
        view("pane", PANES["Left"])
        view("place", *AT, 1100, 800)
        view("time", 700)
        self.assertEqual([(one["at"], one["of"]) for one in items(view.tree())], want)

    def test_the_words_are_the_programs(self):
        view = self.view(peers=True)
        mine = ["Einstellungen", "Zurück", "Navigation öffnen", "Navigation schließen", "Suchen", "Mehr"]
        view("words", *(one.encode().hex() for one in mine))
        said = json.dumps(view.tree(), ensure_ascii=False)
        for word in (mine[0], mine[1], mine[3]):
            self.assertIn(f'"name": "{word}"', said)
        self.assertGreater(view.is_["items"][str(SETTINGS)]["text"][2], 60)
        view("open", 0)
        view("time", 700)
        self.assertIn(f'"name": "{mine[2]}"', json.dumps(view.tree(), ensure_ascii=False))
        view("words")
        self.assertIn('"name": "Settings"', json.dumps(view.tree()))


class Touch(Navigation):
    BUTTONS = {"NavigationViewBackButton": BACK, "TogglePaneButton": TOGGLE, "PaneAutoSuggestButton": SEARCH_BUTTON, "TopNavOverflowButton": trace.OVERFLOW}

    def targets(self, view):
        """Every button, entry and chevron that is on: what a finger presses there, and its place."""
        for name, part in self.BUTTONS.items():
            if place := view.is_["parts"].get({"NavigationViewBackButton": "back", "TogglePaneButton": "toggle", "PaneAutoSuggestButton": "search_button", "TopNavOverflowButton": "overflow"}[name]):
                yield name, (part, 0, 0), place
        for number, one in view.is_["items"].items():
            name = view.names[int(number)]
            x, y, w, h = one["row"]
            place = view.is_["parts"][("menu", "footer", "flyout")[one["list"]]]
            if name in ("Off", "Group") or not ("text" in one or "icon" in one) or y < place[1] or y + h > place[1] + place[3]:
                continue
            yield name, (ITEM, int(number), 0), one["row"]
            if "chevron" in one and not view.is_["top"]:
                yield f"the chevron of {name}", (ITEM, int(number), 1), one["chevron"]

    def test_a_finger_has_40_units_everywhere(self):
        """At each corner of 40 x 40 units around its middle a finger presses that very thing, and does what it does in the middle, in both densities."""
        def does(view, at, what="@"):
            view.pointer(what + "down", *at)
            view.events = []
            view.pointer(what + "up", *at)
            view("time", 700)
            return view.told(), view.chosen(), view.is_["open"], sorted((number, one["expanded"]) for number, one in view.is_["items"].items())

        view, seen = self.view(), set()

        def fresh(name, density):
            self.assertTrue(view("new")["done"])
            view.start(name)
            self.assertTrue(view("density", density)["done"])
            view("expand", view.n("Mail"), int(name != "mouse LeftCompact" and "Top" not in name))
            view("time", 700)

        for density in (0, 1):
            for name in ("mouse Left", "mouse LeftCompact", "mouse Top", "keys minimal"):
                fresh(name, density)
                targets, shapes, middles = list(self.targets(view)), {}, {}
                for thing, want, (x, y, w, h) in targets:
                    middle, half_w = (x + w / 2, y + h / 2), max(w, 40) / 2 - .5
                    if chevron := next((place for _, other, place in targets if other == (*want[:2], 1) != want), None):  # it has the far end of the row
                        middle, half_w = ((x + chevron[0]) / 2, y + h / 2), (chevron[0] - x) / 2 - .5
                    shapes[want] = middle, [(middle[0] + dx * half_w, middle[1] + dy * (max(h, 40) / 2 - .5)) for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1))]
                    fresh(name, density)
                    middles[want] = does(view, middle)
                fresh(name, density)
                nothing = does(view, (690, 550))
                for thing, want, _ in targets:
                    seen.add(want[0] * 10 + want[2])
                    middle, corners = shapes[want]
                    with self.subTest(name, thing=thing, density=density):
                        self.assertNotEqual(middles[want], nothing, "a finger does something there")
                        for at in (middle, *corners):
                            fresh(name, density)
                            view.pointer("@down", *at)
                            pressed = view.is_["pressed"], *view.is_["under"]
                            view.pointer("@cancel", *at)
                            # Where the targets of two buttons meet, each has all of its own place.
                            there = next((other for _, other, (a, b, c, d) in targets if other[0] != ITEM and a <= at[0] < a + c and b <= at[1] < b + d), want)
                            self.assertEqual(pressed, there, at)
                            self.assertEqual(does(view, at), middles[there], at)
        self.assertEqual(seen, {BACK * 10, TOGGLE * 10, SEARCH_BUTTON * 10, trace.OVERFLOW * 10, ITEM * 10, ITEM * 10 + 1})

    def test_what_is_not_a_click_presses_nothing(self):
        view = self.view()
        home = view.at("Home")
        for what, does in {
            "a press that is taken away": lambda: (view.pointer("move", *home), view.pointer("down", *home), view.pointer("cancel", *home), view.pointer("up", *home)),
            "a second finger": lambda: (view.pointer("@down", *home), view("second", *(round((AT[k] + home[k] + 9) * 64) for k in (0, 1))), view.pointer("@up", *home), view.pointer("@cancel", *home)),
            "a pen that leaves": lambda: (view.pointer("^move", *home), view.pointer("^down", *home), view.pointer("^leave", *home), view.pointer("^up", 500, 400)),
            "the side button of a pen": lambda: (view.pointer("^move", *home), view.pointer("^down", *home, 1), view.pointer("^up", *home, 1)),
            "the focus of the window goes": lambda: (view.pointer("move", *home), view.pointer("down", *home), view("lost"), view.pointer("up", *home)),
        }.items():
            with self.subTest(what):
                before = view.is_["selected"]
                view.events = []
                does()
                self.assertEqual((view.is_["selected"], view.events, view.is_["pressed"]), (before, [], 0))
        view.click("Home", pre="@")
        self.assertEqual(view.chosen(), "Home")
        view.click("Plain", pre="^")
        self.assertEqual(view.chosen(), "Plain")

    def test_a_finger_and_the_bar_move_a_long_list(self):
        view = self.view("long open")
        view("open", 1)
        view("time", 700)
        x, y, w, h = view.of("MenuItemsScrollViewer")
        top = view.of("M1")[1]
        for k in range(8):
            view.pointer("@down" if not k else "@move", x + 60, y + h - 20 - 15 * k)
            view("time", 16)
        self.assertLess(view.of("M1")[1], top - 60)
        view.pointer("@up", x + 60, y + h - 20 - 105)
        self.assertEqual((view.is_["selected"], view.is_["pressed"]), (0, 0), "a finger that moves the list presses no entry")
        view("time", 3000)
        view.press("Tab")
        shown = next(view.names[int(k)] for k, one in view.is_["items"].items() if y + 5 < one["row"][1] < y + h - 45 and one["list"] == 0)
        view.click(shown)
        self.assertEqual(view.chosen(), shown, "a press hits what is seen")

    def test_the_bar_moves_the_list_and_presses_no_entry(self):
        view = self.view("long open")
        view("open", 1)
        view("time", 700)
        x, y, w, h = view.of("MenuItemsScrollViewer")
        view.pointer("move", x + w - 8, y + h / 2)
        view("time", 200)
        for word, where in (("move", h / 2), ("down", h - 30), ("up", h - 30)):  # the track goes on by what is seen
            view.pointer(word, x + w - 8, y + where)
        view("time", 1500)
        self.assertLess(view.of("M1")[1], y - h / 2)
        self.assertEqual((view.is_["selected"], view.is_["pressed"]), (0, 0))


class Many(Navigation):
    """5,000 entries of 40 units are 200,000, which is more than a fixed-point number of the kit holds. What they cost is in tests/test_navigation_view_cost.py."""

    def many(self, count=5000, first=1, peers=False):
        view = self.view("places Left", peers)
        view("clear")
        view("brief", 1)
        view("many", count, first)
        self.assertTrue(view("set")["done"])
        for n in range(first, first + count, 10):
            self.assertTrue(view("expand", n, 1)["done"])
        view("time", 1000)
        return view

    def rows(self, view):
        return {int(k): one["row"] for k, one in view.is_["items"].items() if one["list"] == 0}

    def test_every_entry_can_be_reached_and_pressed(self):
        view = self.many(peers=True)
        x, y, w, h = view.is_["parts"]["menu"]
        for at in (1, 799, 800, 820, 2500, 4999, 5000, 3):
            with self.subTest(entry=at):
                self.assertTrue(view("give", ITEM, at)["done"])
                view("time", 700)
                shown = self.rows(view)
                self.assertIn(at, shown)
                self.assertTrue(y <= shown[at][1] and shown[at][1] + shown[at][3] <= y + h, shown[at])
                self.assertEqual(sorted(shown), list(range(min(shown), max(shown) + 1)))
                other = min((k for k in shown if k % 10 != 1 and y <= shown[k][1] <= y + h - 40), key=lambda k: abs(k - at) if k != at else 99)
                view.pointer("move", x + 60, shown[other][1] + 20)
                view.pointer("down", x + 60, shown[other][1] + 20)
                view.pointer("up", x + 60, shown[other][1] + 20)
                view("time", 700)
                self.assertEqual((view.is_["selected"], view.is_["mark"]), (other, other))
                mark = view.is_["items"][str(other)]["mark"]
                rows = view.picture(FOLDER.name).part(*mark)
                self.assertEqual({p for row in rows[4:-4] for p in row[1:2]}, {0x0067c0}, "the mark stands on its entry")

    def test_keys_and_the_bar_go_from_end_to_end(self):
        view = self.many()
        x, y, w, h = view.is_["parts"]["menu"]
        view("give", ITEM, 1)
        for key, at in (("End", 5000), ("Up", 4999), ("Down", 5000), ("Home", 1), ("Down", 2)):
            view.key(key)
            view("time", 700)
            self.assertEqual(view.is_["focus"], [ITEM, at], key)
            self.assertIn(at, self.rows(view))
        view.pointer("move", x + w - 8, y + 80)
        view("time", 200)
        view.pointer("move", x + w - 8, y + 26)
        view.pointer("down", x + w - 8, y + 26)
        for step in range(1, 40):
            view.pointer("move", x + w - 8, y + 26 + step * h / 20)
        self.assertIn(5000, self.rows(view))
        view.pointer("up", x + w - 8, y + 26 + 2 * h)
        view("time", 1000)
        self.assertEqual(max(self.rows(view)), 5000)

    def test_a_new_long_list_keeps_what_stays(self):
        view = self.many()
        view("choose", 4444)
        view("give", ITEM, 4445)
        view("expand", 11, 0)
        view("time", 700)
        view("clear")
        view("many", 4990, 11)  # ten less at the beginning, so that all others stand elsewhere
        view.events = []
        self.assertTrue(view("set")["done"])
        view("time", 700)
        self.assertEqual((view.is_["selected"], view.is_["focus"], view.events), (4444, [ITEM, 4445], []))
        view.key("Down")  # the list stands where it stood, as a real one does, and the next key brings the focus into view
        view("time", 700)
        self.assertEqual(view.is_["focus"], [ITEM, 4446])
        self.assertIn(4446, self.rows(view))
        view("give", ITEM, 11)
        shown = self.rows(view)
        self.assertEqual((sorted(shown)[:2], view.is_["items"]["11"]["expanded"], view.is_["items"]["21"]["expanded"]), ([11, 21], 0, 1))

    def test_a_badge_stays_on_its_entry(self):
        """When the list scrolls, and when the pane opens, closes, gets another width or goes to the top: where the pixels of the badge are, too."""
        view = self.view("long open")
        view("open", 1)
        view("time", 700)
        steps = [("wheel down", lambda: view.pointer("wheel", 60, 200, -120)), ("the end", lambda: view("give", ITEM, view.n("M30"))), ("closed", lambda: view("open", 0)), ("open", lambda: view("open", 1)),
                 ("wide", lambda: view("lengths", 641, 1008, 400, 60)), ("the end again", lambda: view("give", ITEM, view.n("M30"))), ("top", lambda: view("pane", PANES["Top"])), ("left", lambda: view("pane", PANES["Left"]))]
        seen = 0
        for what, act in steps:
            act()
            view("time", 1500)
            for name in ("M3", "M28"):
                one = view.is_["items"].get(str(view.n(name)))
                box = view.is_["parts"]["popup" if one and one["list"] == 2 else "items"] if not view.is_["top"] else [0, 0, 700, 48]
                if not one or one["row"][1] < box[1] or one["row"][1] + one["row"][3] > box[1] + box[3] or "badge" not in one:
                    continue
                (x, y, w, h), row = one["badge"], one["row"]
                with self.subTest(step=what, entry=name):
                    self.assertTrue(row[0] <= x and x + w <= row[0] + row[2] and row[1] <= y and y + h <= row[1] + row[3], (row, one["badge"]))
                    if what != "closed" or y + h < box[1] + view.is_["parts"]["menu"][3]:
                        ring = view.picture(FOLDER.name).part(x + w / 2 - 1, y + 1, 2, 2)
                        self.assertEqual({p for line in ring for p in line}, {0x0067c0})
                        seen += 1
        self.assertGreaterEqual(seen, 5)


class Tooltip(Navigation):
    """The names, where the pane shows only pictures."""

    def rest(self, view, name, ms=1200):
        view.pointer("move", *view.at(name))
        view("time", ms)
        return view.is_["tip"]

    def test_the_pointer_and_the_focus_show_a_name(self):
        view = self.view("mouse LeftCompact")
        view("tips")
        for name, said in (("Home", "Home"), ("Mail", "Mail"), ("NavigationViewBackButton", "Back"), ("TogglePaneButton", "Open Navigation"), ("PaneAutoSuggestButton", "Click to search"), ("SettingsItem", "Settings")):
            with self.subTest(name):
                self.assertEqual(self.rest(view, name), [said, 1])
        view.pointer("leave", 500, 500)
        view("time", 1000)
        self.assertEqual(view.is_["tip"][1], 0)
        view("focus", 1, 0, 0, 1)
        view("give", ITEM, view.n("Plain"))
        view("time", 1200)
        self.assertEqual(view.is_["tip"], ["Without a picture", 1])
        self.assertFalse(view.is_["open"], "the pane does not open by itself")

    def test_a_press_or_a_key_puts_it_away(self):
        view = self.view("mouse LeftCompact")
        view("tips")
        self.assertEqual(self.rest(view, "Home"), ["Home", 1])
        view.click("Home")
        view("time", 1500)
        self.assertEqual(view.is_["tip"][1], 0)
        self.assertEqual(self.rest(view, "Plain"), ["Without a picture", 1])
        view("give", ITEM, view.n("Home"))
        view.key("Escape")
        view("time", 1500)
        self.assertEqual(view.is_["tip"][1], 0)

    def test_an_open_pane_has_names_enough(self):
        view = self.view("mouse Left")
        view("tips")
        self.assertEqual(self.rest(view, "Home"), ["", 0])
        self.assertEqual(self.rest(view, "TogglePaneButton"), ["Close Navigation", 1])

    def test_it_has_no_text_of_a_row_that_is_gone(self):
        view = self.view("mouse LeftCompact")
        view("tips")
        self.rest(view, "Home")
        view("clear")
        view("set")
        self.assertNotEqual(view.is_["tip"][0], "Home")
        self.rest(view, "SettingsItem")
        view("words", *(b"Other".hex() for _ in range(6)))
        view("time", 1200)
        self.assertIn(view.is_["tip"][0], ("Other", ""))


class Look(Navigation):
    """What the pictures of WinUI do not have, or what went wrong once."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = folder.name

    def test_a_contrast_theme_keeps_every_sign_readable(self):
        view = self.view("mouse Left")
        view("theme", CONTRAST)
        view("choose", view.n("Home"))
        view.pointer("move", *view.at("Mail"))
        view("time", 700)
        picture = view.picture(self.folder)
        mail = view.is_["items"][str(view.n("Mail"))]
        text = [p for row in picture.part(*mail["text"]) for p in row]
        self.assertGreater(text.count(0x202020), 250, "the text stands on a plate of the window's colour")
        self.assertIn(0xffffff, text)
        chevron = [p for row in picture.part(*mail["chevron"]) for p in row]
        self.assertGreater(chevron.count(0x8ee3f0), len(chevron) // 2, "a moving symbol has nothing behind it")
        self.assertNotIn(0xffffff, chevron)
        self.assertLess(min(p >> 16 for p in chevron), 0x60, "and has the colour of its state")

    def test_a_contrast_theme_has_an_edge_and_quiet_headings(self):
        """What WinUI's pictures showed: a line along an open pane, headings in the colour of what is disabled."""
        for name, shown in (("mouse Left", True), ("mouse LeftCompact", False)):
            for theme in (CONTRAST, LIGHT):
                with self.subTest(name=name, theme=theme):
                    view = self.view(name)
                    view("theme", theme)
                    view("time", 700)
                    high = view.height
                    column = [row[0] for row in view.picture(self.folder).part(318, 0, 1, high)]
                    self.assertEqual([k for k, p in enumerate(column) if p == 0xffffff], list(range(4, high - 4)) if shown and theme == CONTRAST else [])
        view = self.view("mouse Left")
        view("theme", CONTRAST)
        view("time", 700)
        x, y, w, h = view.is_["items"][str(view.n("Group"))]["row"]
        inks = {p >> 16 for row in view.picture(self.folder).part(x, y, 200, h) for p in row}
        self.assertLess(max(inks), 0xc0)
        self.assertGreater(max(inks), 0x90)

    def test_the_border_of_an_open_list_is_whole(self):
        """The ground of an entry lies on all of its width, but not over a round corner; and in a contrast theme the border is twice as thick."""
        for theme, thick in ((CONTRAST, 2), (LIGHT, 1), (DARK, 1)):
            with self.subTest(theme=theme):
                view = self.view("mouse Top")
                view("theme", theme)
                view.click("Mail")
                view("time", 700)
                x, y, w, h = view.is_["parts"]["popup"]
                rows = view.picture(self.folder).part(x, y, w, h)
                middle = rows[len(rows) // 2]
                self.assertEqual([middle[k] == middle[0] for k in range(4)], [k < thick for k in range(4)])
                if theme == CONTRAST:
                    for row in rows[:8] + rows[-8:]:
                        self.assertGreater(max(p >> 16 for p in row[:8]), 0x80, "a corner has no gap")
                        self.assertGreater(max(p >> 16 for p in row[-8:]), 0x80, "a corner has no gap")

    def test_a_chevron_stands_in_the_middle_of_its_box(self):
        """The recording says so for each list; in the one of a pane at the top it stood 4 units too far to the left."""
        for name in ("mouse Left", "mouse Top"):
            with self.subTest(name):
                view = self.view(name)
                view.find("Mail")["children"].append(dict(entry("More", "More"), children=[entry("Last", "Last")]))
                view.fill()
                view("expand", view.n("Mail"), 1)
                view("time", 700)
                rows = view.picture(self.folder).part(*view.is_["items"][str(view.n("More"))]["chevron"])
                inked = [k for k in range(len(rows[0])) if min(row[k] >> 16 for row in rows) < 0x90]
                self.assertAlmostEqual((inked[0] + inked[-1] + 1) / 2, 20, delta=.6)

    def test_the_title_of_a_pane_over_the_page_is_seen(self):
        for theme in (LIGHT, DARK, CONTRAST):
            with self.subTest(theme=theme):
                view = self.view("mouse LeftCompact")
                view("theme", theme)
                view("open", 1)
                view("time", 700)
                inks = {p for row in view.picture(self.folder).part(*view.is_["parts"]["title"]) for p in row}
                self.assertGreater(len(inks), 8, "letters with soft edges")

    def test_the_search_button_under_the_pointer_looks_as_an_entry_does(self):
        """NavigationView gives this one button the brushes of its entries: with those of a common button it was too light."""
        for theme in (LIGHT, DARK):
            for press in (False, True):
                with self.subTest(theme=theme, press=press):
                    corner = []
                    for name in ("PaneAutoSuggestButton", "Home"):
                        view = self.view("keys LeftCompact")
                        view("theme", theme)
                        view.pointer("move", *view.at(name))
                        if press:
                            view.pointer("down", *view.at(name))
                        view("time", 700)
                        x, y, w, h = view.is_["parts"]["search_button"] if name != "Home" else view.is_["items"][str(view.n("Home"))]["plate"]
                        corner.append(view.picture(self.folder).part(x + 6, y + 4, 1, 1)[0][0])
                    self.assertEqual(corner[0], corner[1])

    def test_a_heading_stands_where_winui_has_it(self):
        """WinUI gives the line of a heading the height of the font's hhea table: 17 units in a row of 40, with the baseline 13 below its top."""
        for scale, base in ((100, 25), (200, 51)):
            with self.subTest(scale=scale):
                view = self.view("keys Left")
                view("place", *AT, view.width, view.height, scale)
                view("time", 700)
                x, y, w, h = view.is_["items"][str(view.n("Group"))]["row"]
                rows = view.picture(self.folder, scale).part(x, y, w, h)
                inked = [k for k, line in enumerate(rows) if min(p >> 16 for p in line) < 0xc8]
                self.assertEqual(inked[-1] + 1, base)

    def test_symbols_grow_with_the_scale(self):
        size = {}
        for scale in (100, 150, 200):
            view = self.view("mouse Left")
            view("place", *AT, view.width, view.height, scale)
            view("time", 700)
            x, y, w, h = view.is_["parts"]["toggle"]
            rows = view.picture(self.folder, scale).part(x, y, w, h)
            inked = [k for k, row in enumerate(rows) if min(p >> 16 for p in row) < 0x80]
            across = [k for k in range(len(rows[0])) if min(row[k] >> 16 for row in rows) < 0x80]
            size[scale] = (inked[-1] - inked[0] + 1, across[-1] - across[0] + 1)
            self.assertAlmostEqual((inked[0] + inked[-1] + 1) / 2, len(rows) / 2, delta=1.5 * scale / 100)
        for scale in (150, 200):
            for k in (0, 1):
                self.assertAlmostEqual(size[scale][k], size[100][k] * scale / 100, delta=2)

    def test_the_ring_of_the_focus_is_whole(self):
        view = self.view("mouse Left")
        view("choose", view.n("Home"))
        view("give", ITEM, view.n("Home"))
        view("time", 700)
        x, y, w, h = view.is_["items"][str(view.n("Home"))]["plate"]
        column = [row[0] for row in view.picture(self.folder).part(x - 1, y + 8, 1, h - 16)]
        self.assertEqual(len(set(column)), 1, "the mark does not cut it")

    def test_with_reduced_motion_all_of_it_is_there_at_once(self):
        view = self.view("mouse LeftCompact")
        view("still", 1)
        view.events = []
        view("open", 1)
        self.assertEqual((view.is_["pane"], view.told()), (320, [("PaneOpening", 0), ("PaneOpened", 0)]))
        view("choose", view.n("Home"))
        first = bytes(view.picture(self.folder).pixels)
        view("time", 700)
        self.assertEqual(first, bytes(view.picture(self.folder).pixels))


def items(peer):
    """The entries below a peer, in the order in which a client reads them."""
    out = [peer] if peer["type"] in ("ListItem", "TabItem") and "in" in peer else []
    return out + [one for child in peer["children"] for one in items(child)]


class Guide(unittest.TestCase):
    def test_the_example_of_the_guide(self):
        """tools/site/build.py --check holds the page to this file."""
        self.assertIn("```c from=tests/fixtures/nav_guide.c\n", (ROOT / "docs/guide/drawing.md").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            ran = private_desktop.run([str(built("nav_guide", folder)), str(ROOT / "fonts" / "selawk.ttf")], capture_output=True, text=True, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


class GalleryPage(unittest.TestCase):
    def test_the_page_of_the_gallery(self):
        """gallery --navigation without its window. Then with one step left out, which the program has to notice each time."""
        with tempfile.TemporaryDirectory() as folder:
            command = [str(built("navigation_page", folder, flags=["-O2"])), str(ROOT / "fonts" / "selawk.ttf"), str(ROOT / "fonts" / "selawksb.ttf")]
            whole = private_desktop.run([*command, "0"], capture_output=True, text=True, timeout=300)
            self.assertEqual(whole.returncode, 0, whole.stdout + whole.stderr)
            steps = int(whole.stdout)
            self.assertGreaterEqual(steps, 26)
            for fault in range(1, steps + 1):
                ran = private_desktop.run([*command, str(fault)], capture_output=True, text=True, timeout=300)
                self.assertEqual(ran.returncode, 1, f"without step {fault}: {ran.stdout}{ran.stderr}")


if __name__ == "__main__":
    unittest.main()
