"""ui/controls/navigation_view.c against what a real NavigationView did: every step of reference/nav_trace.json, done again. Where a thing
stands, what is told and in which order, what is chosen and what has the focus have to be the same, except for the differences in MEANT."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built

MODES = ["Minimal", "Compact", "Expanded"]
PANES = {"Auto": 0, "Left": 1, "Top": 2, "LeftCompact": 3, "LeftMinimal": 4}
WAYS = ["EntranceNavigationTransitionInfo", "FromLeft", "FromRight"]
KINDS = {"item": 0, "header": 1, "separator": 2}
SETTINGS = 2 ** 32 - 1
BACK, TOGGLE, SEARCH_BUTTON, ITEM, OVERFLOW, SEARCH, CUSTOM, FOOT, PAGE = range(1, 10)
KEYS = {"Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "PageUp": 33, "PageDown": 34, "End": 35, "Home": 36, "Left": 37, "Up": 38, "Right": 39, "Down": 40, "F6": 117, "GoBack": 166}
SHIFT, CTRL, ALT = 1, 2, 4
# The recording's name of what has the focus, for each part of the view.
FOCUS = {BACK: "NavigationViewBackButton", TOGGLE: "TogglePaneButton", SEARCH_BUTTON: "PaneAutoSuggestButton", OVERFLOW: "TopNavOverflowButton", SEARCH: "TextBox", PAGE: "Inside"}
AT = (40, 40)


def entry(name, text, letter=None, *children, kind="item", badge=None, disabled=False, footer=False):
    return {"name": name, "text": text, "letter": letter, "children": list(children), "kind": kind, "badge": badge, "disabled": disabled, "footer": footer}


def filled():
    return [entry("Home", "Home", "H"), entry("Group", "Places", kind="header"),
            entry("Mail", "Mail", "M", entry("Inbox", "Inbox", "I"), entry("Sent", "Sent", None, entry("Archive", "Archive", "A"), entry("Older", "Older mail")), badge=5),
            entry("Line", "", kind="separator"), entry("Off", "Not now", "N", disabled=True), entry("Plain", "Without a picture"), entry("Help", "Help", "?", footer=True)]


def counted():
    return [entry(f"Item{k}", f"Entry {'n' * k}", "X" if k % 2 == 0 else None) for k in range(1, 9)]


def long():
    return [entry(f"M{k}", f"Entry {k}", "X", badge=k if k in (3, 28) else None) for k in range(1, 31)] + [entry(f"F{k}", f"Foot {k}", "Y", footer=True) for k in range(1, 15)]


class View:
    """The real thing's stand-in: tests/fixtures/navigation_view.c, set up as the recorder set up its view."""

    def __init__(self, exe):
        self.pipe = private_desktop.popen([str(exe), str(ROOT / "fonts" / "selawk.ttf"), str(ROOT / "fonts" / "selawksb.ttf")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.pipe.stdout.reconfigure(encoding="utf-8")  # Windows reads a pipe in the code page of the user
        self.numbers, self.names = {"SettingsItem": SETTINGS}, {SETTINGS: "SettingsItem"}

    def close(self):
        self.pipe.stdin.close()
        code = self.pipe.wait(60)
        self.pipe.stdout.close()
        return code

    def say(self, *words):
        self.pipe.stdin.write(" ".join(map(str, words)) + "\n")

    def __call__(self, *words):
        self.say(*words)
        self.pipe.stdin.flush()
        line = self.pipe.stdout.readline()
        if not line:
            raise AssertionError(f"the driver ended with {self.pipe.wait(60)} at {words}")
        self.is_ = json.loads(line)
        self.events += self.is_["events"]
        self.heard += self.is_.get("heard", [])
        return self.is_

    def start(self, name):
        self.events, self.heard, self.name = [], [], name
        self("new")
        self.entries = counted() if name.startswith("overflow") else long() if name.startswith("long") else filled()
        self.rich = "rich" in name or name.startswith(("keys Left", "keys LeftCompact", "keys Top", "keys minimal", "mouse", "told", "right to left"))
        self.width = {"widths": 1200, "widths rich": 300, "widths opened": 500}.get(name, 890 if name in ("mouse Top",) or name.startswith(("told", "right to left")) else 1100 if name.startswith("overflow") else 700)
        self.height = 300 if name.startswith("overflow") else 500 if name.startswith("long") else 560
        mode = {"keys minimal": "LeftMinimal", "keys in a top list": "Top", "refused": "LeftMinimal", "moves the pane": "LeftCompact", "moves the items": "Left", "ends elsewhere": "Left",
                "widths": "Auto", "widths rich": "Auto", "widths opened": "Auto", "modes": "Auto"}.get(name)
        mode = mode or ("Top" if name.startswith("overflow") else "LeftCompact" if name.startswith("long") else re.search(r"(LeftCompact|LeftMinimal|Left|Top)", name)[1])
        self.compact = 48
        self("room", 0, 0, 1600, 1000)
        self.back, self.toggle, self.settings, self.header, self.always = self.rich, True, not name.startswith("long"), 38 if self.rich else 0, True
        self("rtl", int(name.startswith("right to left")))
        self.fill()
        self("pane", PANES[mode])
        self.buttons()
        self.places()
        self.place()
        self.wait(700)
        if name == "refused":
            self("listen", 6, 2, 0)

    def fill(self):
        self("clear")

        def add(one, depth, footer):
            number = self.numbers.setdefault(one["name"], len(self.numbers) + 1)
            self.names[number] = one["name"]
            self.say("add", number, KINDS[one["kind"]], depth, int(footer), int(one["disabled"]), int(one.get("not_chosen", False)), ord(one["letter"]) if one["letter"] else 0,
                     -1 if one["badge"] is None else one["badge"], one["text"].encode().hex() or "-", one["name"].encode().hex())
            for child in one["children"]:
                add(child, depth + 1, footer)
        for one in self.entries:
            add(one, 0, one["footer"])
        self("set")

    def buttons(self):
        self("buttons", 1, int(self.back), int(self.toggle), int(self.settings))

    def places(self):
        self("places", self.header, int(self.rich), *((60, 24, 80, 30) if self.rich else (0, 0, 0, 0)), 0, 0, int(not self.always), b"Files".hex() if self.rich else "-")

    def place(self):
        self("place", *AT, self.width, self.height)

    def wait(self, ms):
        return self("time", ms)

    def find(self, name):
        def within(entries):
            for one in entries:
                yield one
                yield from within(one["children"])
        return next(one for one in within(self.entries) if one["name"] == name)

    def of(self, name):
        """Where a thing of the recording is now, from the corner of the view."""
        parts = {"NavigationViewBackButton": "back", "TogglePaneButton": "toggle", "PaneAutoSuggestButton": "search_button", "TopNavOverflowButton": "overflow", "Page": "page",
                 "MenuItemsScrollViewer": "menu", "FooterItemsScrollViewer": "footer"}
        return self.is_["parts"][parts[name]] if name in parts else self.is_["items"][str(self.numbers[name])]["row"]

    def pointer(self, what, x, y, *more):
        return self(what, round((AT[0] + x) * 64), round((AT[1] + y) * 64), *more)

    def press(self, chord, wait=450):
        *mods, key = chord.split("+")
        bits = sum({"Shift": SHIFT, "Ctrl": CTRL, "Alt": ALT}[m] for m in mods)
        if self.is_["focus"][0] == -1 and key == "Tab":  # from the button after the view, or the one before
            self("focus", 1, 0, int("Shift" in mods), 1)
            return self.wait(wait)
        used = self("key", KEYS[key], bits)["used"]
        if key == "Tab" and not used:  # out of the view: to the button after it, and from there to its other end
            self("focus", 0)
        else:
            self("keyup", KEYS[key], bits)
        self.wait(wait)

    def do(self, what):
        """One step of the recording. A word that is not known here is an error."""
        self.events, self.heard, self.before, self.earlier = [], [], getattr(self, "step", None), getattr(self, "before", None)
        self.step = what
        if what in ("start", "always"):
            if what == "always":
                self.always = False
                self.places()
            return self.wait(750)
        words = what.split()
        first = words[0]
        keyed = self.name.startswith(("keys", "right to left", "long"))
        if keyed and what in ("Mail", "Home", "M1", "toggle button", "overflow", "other") and self.focuses(what):
            return self.wait(80)
        if what == "F6":  # a key of our own, which WinUI has not
            return self.wait(700)
        if keyed and words[-1].split("+")[-1] in KEYS:
            return self.press(what, 150 if "Tab" in what else 700)
        if m := re.fullmatch(r"(width|height) (\d+)", what):
            setattr(self, m[1], int(m[2]))
            self.place()
        elif what in ("toggle", "pane", "compact opens", "compact closes", "left closes", "left opens", "minimal opens", "minimal closes"):
            if self.name.startswith("long"):
                self("open", int(self.name == "long open"))
            else:
                self("open", int(self.before != "height 560" and (self.before == "toggle" and self.earlier == "height 560" or not self.is_["open"])))
        elif what in ("open", "close"):
            self("open", int(what == "open"))
            if self.name == "refused":
                self("listen", -1, 0, 0)
                if what == "open" and not self.find("Home").get("not_chosen"):
                    self.find("Home")["not_chosen"] = True
                    self.fill()
        elif first == "expand" or first == "collapse":
            self("expand", self.numbers[words[1]], int(first == "expand"))
        elif m := re.fullmatch(r"(\w+) (expands|collapses|expanded)", what):
            self("expand", self.numbers[m[1]], int(m[2] != "collapses"))
        elif what in PANES or what == "Minimal":
            self("pane", PANES[{"Minimal": "LeftMinimal"}.get(what, what)])
        elif what == "minimal":
            self("pane", PANES["LeftMinimal"])
        elif what == "no settings":
            self.settings = False
            self.buttons()
        elif what == "no toggle button":
            self.toggle = False
            self.buttons()
        elif what in ("visible", "not visible"):
            self("shown", int(what == "visible"))
        elif what == "back":
            self("buttons", 1, 0, 1, 1)
        elif what == "lengths":
            self.compact = 60
            self("lengths", 641, 1008, 240, 60)
        elif what == "thresholds":
            self("lengths", 1150, 1300, 320, 48)
        elif what == "header":
            self.header = 38
            self.places()
        elif first == "click" or first == "touch":
            x, y, w, h = self.of(words[1])
            self.before_open, self.flown = self.is_["open"], False
            at = x + float(words[2]) if self.name[:5] != "right" else x + w - float(words[2]), y + float(words[3])
            if first == "touch":
                self.pointer("@down", *at)
                self.wait(80)
                self.pointer("@up", *at)
            else:
                self.pointer("move", *at)
                self.wait(80)
                self.pointer("down", *at)
                self.wait(60)
                self.pointer("up", *at)
                if words[1] == "Page" and self.is_["focus"][0] != -1 and self.before_open == self.is_["open"] and not self.flown:  # the program gives it the focus
                    self("focus", 0)
        elif first == "press":
            m = re.fullmatch(r"press (\w+) (\d+), release (\w+) (\d+)", what)
            a, b = self.of(m[1]), self.of(m[3])
            self.pointer("move", a[0] + int(m[2]), a[1] + 18)
            self.wait(80)
            self.pointer("down", a[0] + int(m[2]), a[1] + 18)
            self.wait(80)
            self.pointer("move", b[0] + int(m[4]), b[1] + 18)
            self.wait(80)
            self.pointer("up", b[0] + int(m[4]), b[1] + 18)
        elif first == "wheel":
            x, y, w, h = self.of(words[1])
            self.pointer("move", x + 30, y + 18)
            self.wait(80)
            for _ in range(abs(int(words[2]))):
                self.pointer("wheel", x + 30, y + 18, 120 if int(words[2]) > 0 else -120)
                self.wait(60)
        elif what == "remove the selected":
            self.entries.remove(self.find("Plain"))
            self.fill()
        elif first == "select" or what in self.numbers or what in ("select by program", "none", "IsSelected", "another IsSelected", "not") or " to " in what or what.endswith(("selected", "removed")):
            to = {"select settings": "SettingsItem", "select by program": "Help", "none": None, "IsSelected": "Plain", "another IsSelected": "Mail", "not": None, "Mail removed": None}.get(what, what)
            if to and " to " in to:
                to = to.split(" to ")[1].split(",")[0]
            to = to and to.removeprefix("select ").removesuffix(" selected")
            if self.name.startswith("told") and what.endswith("selected"):  # through automation, which invokes too
                self("activate", ITEM, self.numbers[to])
            else:
                self("choose", self.numbers[to] if to else 0)
        elif what == "longer":
            self.find("Item1")["text"] = "A much longer entry than before"
            self.fill()
        elif what == "remove":
            del self.entries[1 if self.name.startswith("overflow") else 0]
            self.fill()
        elif what == "insert":
            self.entries.insert(0, entry("New", "New one", "N"))
            self.fill()
        elif what == "fewer":
            self.entries = [one for one in self.entries if not one["footer"] or one["name"] in ("F1", "F2")]
            self.fill()
        else:
            raise AssertionError(f"{self.name}: nothing here does {what!r}")
        return self.wait(750)

    def focuses(self, what):
        """Give the focus to an entry, as the recorder did by name. The step has the name of what it gives it to."""
        if what == "Home" and self.before not in ("Escape", "open"):  # else the key
            return False
        if what == "other":
            self("focus", 0)
            return True
        part = {"toggle button": TOGGLE, "overflow": OVERFLOW}.get(what, ITEM)
        self("give", part, self.numbers.get(what, 0))
        return True

    def below(self, number):
        """The height of the entries inside an open one: there they are in it, here under it."""
        items = self.is_["items"]
        if number == SETTINGS or not items[str(number)]["expanded"]:
            return 0
        inside = [self.numbers[one["name"]] for one in self.find(self.names[number])["children"]]
        return sum(items[str(n)]["row"][3] + self.below(n) for n in inside if str(n) in items and items[str(n)]["list"] == items[str(number)]["list"])

    def around(self, look):
        """The panels of WinUI that hold the parts and draw nothing, or only a shadow: each has the place that the parts of the view give it."""
        def at(name):
            return tuple(map(float, look[name].split()[:4])) if look.get(name, "away") != "away" else None
        is_, out = self.is_, {}
        pane, toggle, title, back = at("PaneRoot"), at("TogglePaneButton"), at("PaneTitleTextBlock"), at("NavigationViewCloseButton")
        narrow = 0 if is_["mode"] == 0 else self.compact
        if is_["top"]:
            if bar := at("TopNavArea"):
                out["TopNavGrid"] = bar[0] + 4, bar[1], bar[2] - 8, bar[3]
        elif pane and (is_["open"] or narrow):
            x, y, wide, h = pane
            wide = wide if is_["open"] else narrow
            out["PaneContentGrid"] = x, y + 4, wide, h - 8
            if is_["open"]:  # beside the buttons, or below them
                left, up, high = (toggle[0] + 40, toggle[1], 40) if toggle else (title[0] - 16, title[1], 40) if title else (back[2], back[1] - 2, back[3]) if back else (None, 0, 0)
                if left is not None:
                    out["PaneHeaderContentBorder"] = left, up, wide - left, high
            if title and not toggle:
                out["PaneTitleHolder"] = title[0] - 16, title[1], wide - title[0] + 16, 40
            if search := at("PaneAutoSuggestBoxPresenter"):
                out["AutoSuggestArea"] = x, search[1], wide, 40
            elif search := at("PaneAutoSuggestButton"):
                out["AutoSuggestArea"] = x, search[1] - 2, wide, 40
            if is_["open"] and is_["mode"] != 2:
                out["ShadowCaster"] = pane
                out["LightDismissLayer"] = narrow, y, self.width - narrow, h
        if popup := at("FlyoutRootGrid"):
            out["FlyoutContentGrid"] = popup[0] + 1, popup[1] + 3, popup[2] - 2, popup[3] - 6
        look |= {name: place(where) for name, where in out.items()}
        # The inside of each entry has this name there, and all that is beside the pane: whose place the recorder kept, its other lines tell.
        self.insides = {name: place((x, y, w - 14 * bool(is_["open"]), h)) for name in look if name.endswith(".LayoutRoot") for x, y, w, h in [at(name)]} | {None: look.get("ContentRoot")}

    # What the recording says of each thing, in its words.
    def look(self):
        is_, look = self.is_, {}
        part, number = is_["focus"]
        look["mode"], look["open"] = MODES[is_["mode"]], "yes" if is_["open"] else "no"
        look["selected"] = self.names.get(is_["selected"], "none")
        look["focus"] = "Other" if part == -1 else self.names[number] if part == ITEM else FOCUS.get(part, "?")
        look["size"] = f"{self.width} {self.height}"
        for number, name in self.names.items():
            row = is_["items"].get(str(number))
            if not row:
                look[name] = "away"
                continue
            kind = self.find(name)["kind"] if number != SETTINGS else "item"
            row["row"][3] += self.below(number)
            look[name] = place(row["row"]) + (" selected" if number == is_["selected"] else "") + (" expanded" if row["expanded"] else "")
            for own, there in (("plate", "LayoutRoot"), ("mark", "SelectionIndicator"), ("icon", "IconBox"), ("text", "ContentPresenter"), ("chevron", "ExpandCollapseChevron"), ("badge", "InfoBadgePresenter")):
                if own in row:
                    there = {"header": "HeaderText", "separator": "SeparatorLine"}.get(kind, there)
                    look[f"{name}.{there}"] = place(row[own])
                    if own == "chevron":  # the picture stands in the middle of it
                        x, y, w, h = row[own]
                        look[f"{name}.ExpandCollapseChevronIcon"] = place([x + w / 2 - 6, y + h / 2 - 6, 12, 12])
            if f"{name}.SelectionIndicator" in look and number != is_["mark"]:
                look[f"{name}.SelectionIndicator"] += " opacity 0"
            if number != SETTINGS and self.find(name)["disabled"] and not is_["top"] and f"{name}.LayoutRoot" in look:
                look[f"{name}.LayoutRoot"] += " opacity 0.3"
        for own, there in (PARTS | (TOP if is_["top"] else LEFT)).items():
            if own in is_["parts"]:
                if own == "back" and is_["mode"] == 0 and is_["open"]:
                    there = "NavigationViewCloseButton"  # another button in the same place there
                look[there] = place(is_["parts"][own])
                if own == "line":  # it is drawn in the middle of its room
                    x, y, w, h = is_["parts"][own]
                    look[f"{there}.SeparatorLine"] = place([x, y + 3, w, 1])
        if self.name.startswith("right"):  # the recording counts from the right edge there
            for thing, what in look.items():
                at = what.split()
                if len(at) > 3:
                    at[0] = f"{round(self.width - float(at[0]) - float(at[2]), 2):g}"
                    look[thing] = " ".join(at)
        self.around(look)
        return look


PARTS = {"back": "NavigationViewBackButton", "toggle": "TogglePaneButton", "title": "PaneTitleTextBlock", "search_button": "PaneAutoSuggestButton", "overflow": "TopNavOverflowButton", "page": "Page",
         "line": "VisualItemsSeparator", "content": "ContentRoot", "header": "HeaderContent", "popup": "FlyoutRootGrid"}
# WinUI has two of these, one for a pane at the side and one for a pane at the top; the one that is not used keeps the place that it had last.
LEFT = {"menu": "MenuItemsScrollViewer", "footer": "FooterItemsScrollViewer", "items": "ItemsContainerGrid", "pane": "PaneRoot", "search": "PaneAutoSuggestBoxPresenter", "custom": "PaneCustomContentBorder", "foot": "FooterContentBorder"}
TOP = {"menu": "TopNavMenuItemsHost", "footer": "TopFooterMenuItemsHost", "pane": "TopNavArea", "search": "TopPaneAutoSuggestBoxPresenter", "custom": "PaneCustomContentOnTopPane", "foot": "PaneFooterOnTopPane"}


def place(r):
    return " ".join(f"{round(n, 2):g}" for n in r)


def agrees(name, own, real, far=.02):
    """Whether two descriptions of one thing are the same. WinUI rounds the places of texts to whole units, and an icon is as wide there as its
    letter: ours stands in the middle of the same 16 units."""
    if name == "ShadowCaster" and real and real.endswith("opacity 0"):  # it throws no shadow, and stands where it was
        real = "away"
    if own == real or (own or "away") == "away" and (real or "away") == "away":
        return True
    if not own or not real:
        return False
    p, q = own.split(), real.replace(" child-selected", "").split()
    if len(p) != len(q):
        return False
    part = name.partition(".")[2]
    room = far + .48 if part in ("ContentPresenter", "HeaderText", "SelectionIndicator") else far
    if part == "IconBox":
        middle = [float(at[0]) + float(at[2]) / 2 for at in (p, q)]
        p[0::2], q[0::2] = [p[3]] * 2, [q[3]] * 2
        if abs(middle[0] - middle[1]) > 1:
            return False
        room = 1
    if part == "HeaderText":
        p[2] = q[2]
    return all(a == b or a[0] in "-.0123456789" and abs(float(a) - float(b)) <= room for a, b in zip(p, q))


def told(events, names):
    """The events of a step in the words of the recording."""
    lines = []
    for kind, number, _before, way, mode, _part in events:
        name = "settings" if number == SETTINGS else names.get(number, "none")
        if kind in ("ItemInvoked", "SelectionChanged"):
            lines.append(f"{kind} {name} {WAYS[way]}")
        elif kind in ("Expanding", "Collapsed"):
            lines.append(f"{kind} {name}")
        elif kind == "DisplayModeChanged":
            lines.append(f"{kind} {MODES[mode]}")
        elif kind != "Focus":
            lines.append(kind)
    return lines


# What the recorder was told to do: each case with its steps, the first of them the start. A recording that lacks one is refused.
CASES = {"places Left": 18, "places Left rich": 18, "places LeftCompact": 19, "places LeftCompact rich": 19, "places LeftMinimal": 19, "places LeftMinimal rich": 19, "places Top": 8,
         "places Top rich": 8, "widths": 14, "widths rich": 14, "widths opened": 14, "modes": 17, "keys Left": 47, "keys LeftCompact": 47, "keys Top": 47, "keys minimal": 14, "keys in a top list": 9,
         "mouse Left": 19, "mouse LeftCompact": 15, "mouse Top": 9, "refused": 21, "overflow none": 34, "overflow Item6": 35, "moves Left": 14, "moves the pane": 9, "moves Top": 8,
         "moves out of the rest at the Top": 5, "moves the items": 3, "told Left": 8, "told LeftCompact": 8, "told Top": 7, "long open": 21, "long closed": 21, "widths Left": 7, "widths LeftCompact": 7, "widths LeftMinimal": 7,
         "widths Top": 7, "right to left Left": 12, "right to left LeftCompact": 12, "right to left LeftMinimal": 12, "right to left Top": 12, "ends elsewhere": 6}

# Where the view does something else, and means to: cases, steps (None for all), things, what stands there, why. A rule that nothing needs any more fails the test.
# Each value of ours that a rule lets through stands in tests/fixtures/nav_meant.json, by case, step and thing: another one, one more and one that is
# gone fail the test. After a change that is meant, NAV_MEANT=write writes them anew, and the change of that file is read like any other.
MEANT = [
    (".*", (0, 0), "EVENTS", "DisplayModeChanged .*|", "a new view tells how it stands, and not that a pane closed which was never open"),
    (".*", None, "focus", "Other", "a view that the program opens or fills takes the focus from nobody"),
    (".*", None, "MenuItemsScrollViewer", r"0 \d+ 320 2[78]6", "the heights are shared out again as soon as a list opens or closes; WinUI waits for another reason, and has no line until then"),
    (".*", None, r"VisualItemsSeparator(\.SeparatorLine)?", "0 432 320 8|0 435 320 1|away", "the same"),
    (".*", None, "PaneCustomContentOnTopPane", "away", "the program has nothing there, and WinUI measures the room that is free"),
    ("keys in a top list|overflow .*|moves out of the rest at the Top", None, "Flyout(Root|Content)Grid", r"\d+ (48|51) \d+ \d+", "the list of the rest is another flyout in WinUI, of which the recorder has only the entries"),
    ("(places|told) LeftCompact.*", (7, 18), "Flyout(Root|Content)Grid", "away", "the flyout of a closed pane goes when the pane opens; WinUI leaves an empty one there"),
    ("places .*", (16, 17), "PaneRoot", "away", "a pane that is not to be seen has no place"),
    ("places LeftCompact rich", (18, 18), "PaneTitleHolder", "away", "a closed pane has no title; WinUI keeps the empty room of it"),
    ("widths opened", (4, 4), "ShadowCaster", "away", "a pane that is beside the page from now on throws no shadow on it; WinUI's does until it closes"),
    (".*", None, "TopNavGrid", r"4 0 (112|192|252|292) 48", "the bar ends with the view; WinUI lets it be as wide as what is in it, and cuts it off"),
    ("modes", (16, 16), "HeaderContent", "68 45 632 38", "the header stands still while the pane opens over it; WinUI moves it by 12 units, for it forgets how wide the closed pane is"),
    (".*(Left|Minimal).*", (13, 13), r"Sent\.SelectionIndicator", "35 .* 3 16", "the mark stands at the closed list that holds the chosen entry, where WinUI loses it"),
    (".*Minimal.*", (14, 18), r"Mail\.SelectionIndicator", "4 .* 3 16", "the same"),
    ("mouse LeftCompact", (13, 14), r"(Home|Mail)\.SelectionIndicator", ".*", "the mark goes to the entry that a click chose in a pane that closes with it; WinUI leaves it behind"),
    (".*Minimal.*", (6, 8), "EVENTS", "(Expanding|Collapsed) Sent", "a list that opens or closes is told, shown or not"),
    (".*Top rich", (2, 3), "EVENTS", "(Expanding|Collapsed) Mail", "the same"),
    (".*Minimal.*", (15, 18), "EVENTS|selected", "Archive|", "the choice of another entry stays when the settings go"),
    ("places Top rich", (5, 18), ".*", ".*", "no room stays free at the top for a button that is not there"),
    ("widths", (0, 2), "TogglePaneButton", "0 44 48 40", "the button is as wide from the start as it is after the first change of the width"),
    ("modes", (2, 5), "EVENTS", "", "a mode that stays as it was is not told again"),
    ("modes", (5, 9), ".*", ".*", "the header is as wide at the top as its text from the start; WinUI holds 72 units until it is measured again"),
    ("modes", (10, 10), ".*", ".*", "a closed list is as wide as the pane that holds it; WinUI leaves the entries at 48 of 60 units"),
    (".*", None, "Page|ContentRoot", r"0 4[89] [123]\d0 \d+", "the page is as wide as the view, and not 320 at least with its end cut off"),
    ("keys Top", (19, 99), ".*", ".*", "the chosen entry always comes out of the list of the rest when it has room at the top, chosen by the program too. All that the keys do afterwards follows from it: tests/test_control_navigation_view.py has it"),
    ("keys minimal", (10, 11), ".*", ".*", "Escape closes the pane from the search box too, which keeps it for itself in WinUI"),
    ("keys in a top list", (6, 8), ".*", ".*", "an entry that is wider than all of the room stays in the list of the rest, where WinUI pushes the settings out of the view"),
    ("overflow Item6", (11, 15), "(Item1|Item6|SettingsItem|TopNavOverflowButton|TopNavMenuItemsHost|TopFooterMenuItemsHost|ContentGrid).*", ".*", "the same"),
    ("overflow .*", (27, 31), "focus", "Item[78]", "the entry that was chosen in the list of the rest has the focus at the top, and not the button"),
    ("overflow .*", (32, 34), "focus", "TopNavOverflowButton", "the focus goes to what is nearest when an entry is taken away"),
    ("moves out of the rest at the Top", (3, 4), "TopNavOverflowButton", "459 4 40 40", "an entry is left in the list of the rest, so its button stays; WinUI shows none until it measures again"),
    ("moves out of the rest at the Top", (3, 3), "focus", "Plain", "the entry that was chosen in the list of the rest has the focus at the top, and not another one"),
    ("moves Top", (4, 9), "EVENTS|(Off|Plain|TopNavOverflowButton|TopNavMenuItemsHost).*", ".*", "an entry that the program chooses comes out of the list of the rest, and its page from the side where it stands"),
    ("mouse Left", (8, 9), "focus", "Mail", "a list that closes over the focus gives it to the entry it hangs from, and not to the next one"),
    ("mouse Left", (10, 11), "focus", "Mail", "an entry that is off takes the focus from nobody"),
    ("mouse LeftCompact", (9, 13), "focus", "Mail|Home", "a pane that closes leaves the focus at the entry when that can still be seen, and not at the button"),
    ("right to left LeftCompact", (11, 11), "focus", "Mail", "the same, and not at the entry that happens to stand there now"),
    ("refused", None, "focus", "TogglePaneButton", "a pane that closes with the focus in it gives it to the button that opens it, and not to the page"),
    ("right to left LeftMinimal", (11, 11), "focus", "TogglePaneButton", "the same"),
    ("refused", (11, 11), "EVENTS", "SelectionChanged Help .*", "a choice of the program is no use of an entry, whatever was used before"),
    ("ends elsewhere", None, "focus", "Home", "a press that ends elsewhere takes the focus from nobody"),
    ("long .*", (20, 20), "focus", "F1", "the focus goes to the nearest entry that is left"),
    ("right to left Top", None, ".*", ".*", "there is no pane at the top that could be open: the entries stay where they are, and Left and Right go on as at any time"),
]


def ordered(events):
    """What happened, in its order. When the pane has arrived is no part of it: WinUI tells that with the next thing that happens."""
    return "; ".join(e for e in events if e not in ("PaneOpened", "PaneClosed"))


# What a client reads of a thing when nothing else is said, and the patterns of ours by their bits.
PLAIN = {"enabled": True, "focusable": False, "at": -1, "of": -1, "level": -1, "landmark": "None", "selected": None, "expand": None}
OURS = {1 << 0: "Invoke", 1 << 4: "ExpandCollapse", 1 << 5: "Selection", 1 << 6: "SelectionItem", 1 << 7: "Scroll"}


def outline(node, depth=0):
    """The tree of a client, a line for each thing. Left out are what the program has in the view, and what is there only because WinUI is made of
    panels: a group around the entries inside an entry, the viewport of a row at the top, the bars, which the scroll view tests, and the light-dismiss
    layer of SplitView, for which the button of the pane does the same."""
    if node is None or node["id"] in ("Search", "Inside", "LightDismiss") or node["type"] == "ScrollBar" or node["type"] == "Text" and not node["id"]:
        return []
    through = node["id"] == "NavigationViewItemMenuItemsHost" or node["type"] == "Pane" and not node["id"]
    patterns = node["patterns"]
    if isinstance(patterns, int):
        patterns = [word for bit, word in OURS.items() if patterns & bit]
    patterns = "+".join(sorted(set(patterns) - {"Text", "Window", "ScrollItem"}))
    said = dict(node, landmark={0: "None", 4: "Navigation"}.get(node["landmark"], node["landmark"]))
    more = " ".join(f"{key}={said[key]}" for key, plain in PLAIN.items() if said.get(key, plain) != plain)
    name = "" if node["type"] == "Pane" else node["name"]
    kind = node["cls"].rpartition(".")[2].replace("ScrollViewer", "ScrollView")  # ours is the newer one of the two
    lines = [] if through else [f"{'  ' * depth}{node['type']} {name!r} #{node['id']} .{kind} {patterns} {more}".rstrip()]
    for child in node["children"] or []:
        lines += outline(child, depth + (not through))
    return lines


# How long the recorder had filmed before something began to move: the same for all pictures of a film.
BEGAN = {("moves Left", 3): 74, ("moves Left", 4): 80, ("moves Left", 5): 74, ("moves Left", 6): 70, ("moves Left", 7): 78, ("moves Left", 8): 72, ("moves Left", 10): 60, ("moves Left", 12): 74,
         ("moves Left", 13): 60, ("moves the pane", 1): 116, ("moves the pane", 2): 92, ("moves the pane", 4): 106, ("moves the pane", 5): 76, ("moves the pane", 7): 80, ("moves the pane", 8): 80,
         ("moves Top", 2): 74, ("moves Top", 3): 94, ("moves Top", 6): 66, ("moves Top", 7): 74, ("moves out of the rest at the Top", 3): 304, ("moves out of the rest at the Top", 4): 300, ("moves the items", 1): 60, ("moves the items", 2): 60}
# An entry in the list of the rest that the program chooses stays there in WinUI: the mark shrinks where it is, and grows there again on the way back. Ours comes
# out of it, as one that the user chooses does in both, and the mark goes to it by the law of WinUI's own way between two entries, which the films of
# "moves out of the rest at the Top" show. So for these two movements the ends of our mark stand here, every 48 ms from the choice on.
OWN_WAY = {
    ("moves Top", 4): [(83, 99), (83, 108), (83, 120), (83, 134), (84, 134), (323, 396), (327, 397), (355, 397), (368, 397), (375, 397), (379, 397), (380, 397), (381, 397), (381, 397), (381, 397)],
    ("moves Top", 5): [(381, 397), (372, 397), (360, 397), (336, 397), (323, 396), (84, 134), (83, 134), (83, 125), (83, 112), (83, 105), (83, 101), (83, 100), (83, 99), (83, 99), (83, 99)]}
FRAME, STEP = 16, 4  # a picture of the recorder is as old as one frame of its display at most, in ms
# How long each film is, in ms. The recorder looked every ms and kept what was new: while there is nothing new, all stood still. Its display had a picture
# each 48 ms, so what stands longer than two of them is looked at every 48 ms too, or closer when that is not enough.
FILMED, STILL = {"moves the pane": (0, 700, 500, 0, 500, 500, 0, 700, 500), "moves out of the rest at the Top": (1100,) * 5}, 48


def instants(film, began, length):
    """Ten instants of a film or more from when something began to move: which picture stood there, and how many ms after the beginning."""
    frames = film["frames"]
    for pace in (STILL, STILL // 2, FRAME):
        out = []
        for k, one in enumerate(frames):
            end = frames[k + 1]["ms"] if k + 1 < len(frames) else length
            still = range(round(one["ms"]) + STILL, round(end) - STILL, pace) if end - one["ms"] > 2 * STILL else []
            out += [(k, at - began) for at in (round(one["ms"]), *still) if at >= began]
        if len(out) >= 10:
            break
    return out


def without_text(line):
    """A line of the pane or the page without the letters in it, which the recorder's page has and ours not."""
    line = list(line)
    dark = [i for i, p in enumerate(line) if p >> 16 == p >> 8 & 255 == p & 255 and p & 255 < 0xe0]
    for i in sorted({j for i in dark for j in range(i - 2, i + 3)}):
        if 0 < i < len(line):
            line[i] = line[i - 1]
    return line


def alone(line, other, levels, far=2):
    """The pixels of a line that are neither lighter nor darker than all that stands within 2 units of them in the other one: none, when each edge is
    within 2 units of its place there."""
    found = 0
    for i, p in enumerate(line):
        near = other[max(0, i - far):i + far + 1]
        found += p != other[i] and any(not min(q >> s & 255 for q in near) - levels <= p >> s & 255 <= max(q >> s & 255 for q in near) + levels for s in (0, 8, 16))
    return found


def page_edge(line):
    """Where the page of the recorder begins, whose text begins 12 units after its line, or where ours does, which has none."""
    white = 0
    for i, p in enumerate(line):
        if p == 0xffffff:
            white += 1
            continue
        if 10 <= white <= 13 and i > white:
            return i - white - 1
        white = 0
    return line.index(0xf0f0f0)


def pane_edge(line):
    """Where the pane over the page ends: after the last three pixels in a row of its colour, for the shadow may have one of it."""
    return max((i + 3 for i in range(len(line) - 2) if line[i:i + 3] == [0xf9f9f9] * 3), default=0)


def mark_ends(line):
    """Both ends of each mark on a white strip: where it has half of its strength. WinUI stretches the round ends along with the mark, so their shades say nothing."""
    ends, i = [], 0
    ink = [255 - (p >> 16) for p in line] + [0]
    while i < len(line):
        n = i
        while ink[n]:
            n += 1
        most = max(ink[i:n], default=0)
        if most > 40:  # else it has all but faded away
            strong = [k for k in range(i, n) if 2 * ink[k] >= most]
            ends += [strong[0], strong[-1] + 1]
        i = max(n, i + 1)
    return ends


def off(real, pictures):
    """How far the places in a picture of the recorder are from those in ours, which are a few ms apart: nothing when they lie between two of ours."""
    return min((max((max(min(a, b) - r, r - max(a, b), 0) for r, a, b in zip(real, one, other)), default=0)
                for one, other in zip(pictures, pictures[1:] or pictures) if len(one) == len(other) == len(real)), default=999)


class NavigationTraceTests(unittest.TestCase):
    alone = "it plays an hour of recorded steps"

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.exe = built("navigation_view", pathlib.Path(cls.folder.name), flags=["-O2"])
        cls.trace = json.loads((ROOT / "reference" / "nav_trace.json").read_text(encoding="utf-8"))

    def differences(self, view, step, real, first):
        """Each thing that is not as it was recorded, with what stands here and there, and why where that is worked out and not looked up in MEANT."""
        own, found = view.look(), {}
        events, there = told(view.events, view.names), ordered(step["events"])
        # WinUI tells that a pane beside the page is open or closed with the next thing that happens, or before it has moved. Here it is when it stands still.
        self.assertEqual([e for e in events if e in ("PaneOpened", "PaneClosed")], [{"PaneOpening": "PaneOpened", "PaneClosing": "PaneClosed"}[e] for e in events if e in ("PaneOpening", "PaneClosing")][:9]
                         if step["what"] != "click Page 500 200" or view.is_["mode"] or not view.is_["open"] else [], (step["what"], events))
        events = ordered(events)
        if events != there:
            found["EVENTS"] = events, there, None
        top, narrow = view.is_["top"], not view.is_["open"]
        unused = set((LEFT if top else TOP).values())
        names = set(real) | set(own) | set(PARTS.values()) | set((TOP if top else LEFT).values())
        view.lowered = (first is False and view.lowered) or bool(own.get("VisualItemsSeparator") and real.get("VisualItemsSeparator", "away") == "away")
        lowered = view.lowered and own.get("VisualItemsSeparator")
        far = .5 if view.name.startswith("long") else .02  # a list stands at whole units there, and its wheel goes to where the time says here
        if inside := real.get("ContentGrid"):
            x, y, _, h = inside.split()
            whose = next((name for name, at in real.items() if name.endswith(".LayoutRoot") and at.split()[:2] + at.split()[3:4] == [x, y, h]), None)
            own["ContentGrid"] = view.insides.get(whose)
        for name in sorted(names - unused):
            a, b, why = own.get(name), real.get(name), None
            if name == "FlyoutRootGrid" and b and b != "away":  # the edge of the flyout is around it
                x, y, w, h, *more = b.split()
                b = " ".join([f"{float(x) - 1:g}", f"{float(y) - 3:g}", f"{float(w) + 2:g}", f"{float(h) + 6:g}", *more])
            if agrees(name, a, b, far) or name == "focus" and {a, b} == {"Other", "none"}:
                continue
            if name in ("PaneTitleTextBlock", "PaneTitleHolder") and a and b:
                why = "the place of the title is all of the room there, with the text in the middle of it"
                x, y, w, h = map(float, a.split())
                left, up, wide, high = map(float, b.split()[:4])
                if x != left or wide > w or abs(y + h / 2 - up - high / 2) > 1:
                    why = None
            elif narrow and not top and name in ("Group", "PaneTitleTextBlock"):
                why = "there in WinUI, and not to be seen, or only here"
            elif name.endswith("SelectionIndicator") and b and b.split()[2:4] not in (["3", "16"], ["16", "3"], ["2", "24"]):
                why = "recorded on its way; the films look at that"
            elif lowered and a and b and len(a.split()) > 3 and name not in ("MenuItemsScrollViewer", "VisualItemsSeparator"):
                at = a.split()
                at[1] = f"{float(at[1]) + 10:g}"
                if agrees(name, " ".join(at), b):
                    why = "the room of the line, by which a list at its end stands higher"
            found[name] = a, b, why
        return found

    def test_every_recorded_step_is_as_it_was_or_as_it_is_meant(self):
        self.assertEqual(self.trace["failed"], [])
        self.assertEqual({case["name"]: len(case["steps"]) for case in self.trace["cases"]}, CASES)
        self.assertEqual(len(self.trace["cases"]), len(CASES), "a name stands there once")
        view, used, wrong, steps, meant = View(self.exe), set(), [], 0, {}
        self.addCleanup(view.pipe.kill)
        for case in self.trace["cases"]:
            view.start(case["name"])
            real = {}
            for n, step in enumerate(case["steps"]):
                for name, what in step["changed"].items():
                    if what is None:
                        real.pop(name, None)
                    else:
                        real[name] = what
                if n:
                    view.do(step["what"])
                steps += 1
                for name, (own, there, why) in self.differences(view, step, real, n == 0).items():
                    rule = next((k for k, (cases, at, names, meant, _why) in enumerate(MEANT) if re.fullmatch(cases, case["name"]) and (at is None or at[0] <= n <= at[1])
                                 and re.fullmatch(names, name) and re.fullmatch(meant, "away" if own is None else own)), None)
                    if rule is None and why is None:
                        wrong.append(f"{case['name']}:{n} {step['what']}: {name} is {own}, and was {there}")
                    else:
                        used |= {rule} - {None}
                        meant.setdefault(case["name"], {}).setdefault(str(n), {})[name] = own
        self.assertEqual(view.close(), 0)
        self.assertEqual(wrong[:40], [], f"{len(wrong)} differences in {steps} steps")
        self.assertEqual([MEANT[k] for k in range(len(MEANT)) if k not in used], [], "nothing needs these any more")
        self.assertEqual(steps, sum(CASES.values()))
        file = ROOT / "tests" / "fixtures" / "nav_meant.json"
        if os.environ.get("NAV_MEANT") == "write":
            lines = [f' "{case}": {{\n' + ",\n".join(f'  "{n}": {json.dumps(what, sort_keys=True)}' for n, what in at.items()) + "\n }" for case, at in meant.items()]
            file.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
        want = json.loads(file.read_text(encoding="utf-8"))
        flat = [{(case, n, name): value for case, at in one.items() for n, what in at.items() for name, value in what.items()} for one in (meant, want)]
        self.assertEqual([(key, flat[0].get(key, "as WinUI"), flat[1].get(key, "as WinUI")) for key in sorted(flat[0].keys() | flat[1].keys()) if flat[0].get(key, "as WinUI") != flat[1].get(key, "as WinUI")][:40], [])

    def test_a_client_reads_the_tree_that_winui_told(self):
        cases = [case for case in self.trace["cases"] if case["name"].startswith("told")]
        self.assertEqual(len(cases), 3)
        for case in cases:
            view = View(self.exe)
            view.start(case["name"])
            self.assertTrue(view("peers")["done"])
            for number, step in enumerate(case["steps"]):
                if number:
                    view.do(step["what"])
                if not step.get("more"):
                    continue
                view.say("tell")
                view.pipe.stdin.flush()
                own = json.loads(view.pipe.stdout.readline())
                if own["children"] and own["children"][-1]["type"] == "Pane":
                    own["children"].pop()  # the flyout, which the recorder did not look into: it is another window there
                self.assertEqual(outline(own), outline(step["more"]), f"{case['name']}, step {number}: {step['what']}")
            self.assertEqual(view.close(), 0)

    def our_own_way(self, view, what, film, want, file):
        """A movement that is another one than in the film: where it is at each instant, and that the film is still another one."""
        theirs = [mark_ends([int(color, 16) for count, color in frame["runs"] for _ in range(count)]) for frame in film["frames"]]
        self.assertGreaterEqual(len(theirs), 10, what)
        self.assertLessEqual(max(max(ends, default=0) for ends in theirs), 99, f"{what}: the mark of WinUI stays at its entry")
        plain, own = view.wait, []

        def wait(ms):
            if ms != 750:
                return plain(ms)
            for _ in want:
                file.unlink(missing_ok=True)
                self.assertTrue(view("film", file, AT[0] + film["x"], AT[1] + film["y"], film["width"], film["height"])["done"])
                own.append(tuple(mark_ends([p & 0xffffff for p in memoryview(file.read_bytes()).cast("I")])))
                plain(STILL)
            plain(max(750 - STILL * len(want), 1))
        view.wait = wait
        view.do(what)
        view.wait = plain
        self.assertEqual([len(ends) for ends in own], [2] * len(want), what)
        self.assertLessEqual(max(abs(a - b) for one, there in zip(own, want) for a, b in zip(one, there)), 1, (what, own))

    def test_what_moves_is_where_it_was_in_the_films(self):
        """The mark of the chosen entry, the pane with its shadow, the page and the entries, at each instant that the recorder saw."""
        seen = set()
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder, "film")
            for case in (case for case in self.trace["cases"] if case["name"].startswith("moves")):
                view = View(self.exe)
                view.start(case["name"])
                for n, step in enumerate(case["steps"]):
                    film, key = step.get("more") or {}, (case["name"], n)
                    if not n:
                        continue
                    if "frames" not in film:
                        view.do(step["what"])
                        continue
                    seen.add(key)
                    if key in OWN_WAY:
                        self.our_own_way(view, step["what"], film, OWN_WAY[key], file)
                        continue
                    at_all = instants(film, BEGAN[key], FILMED.get(case["name"], (800,) * 99)[n])
                    self.assertGreaterEqual(len(at_all), 10, key)
                    shots = [(i, when + d) for i, (_, when) in enumerate(at_all) for d in range(-FRAME, FRAME + 1, STEP)]
                    own, plain = {}, view.wait

                    def wait(ms):
                        if ms != 750:
                            return plain(ms)
                        at = 0
                        for i, when in sorted(shots, key=lambda one: one[1]):
                            if when > at:
                                plain(when - at)
                                at = when
                            file.unlink(missing_ok=True)
                            self.assertTrue(view("film", file, AT[0] + film["x"], AT[1] + film["y"], film["width"], film["height"])["done"])
                            own.setdefault(i, []).append([p & 0xffffff for p in memoryview(file.read_bytes()).cast("I")])
                        plain(max(750 - at, 1))
                    view.wait = wait
                    view.do(step["what"])
                    view.wait = plain
                    pane = case["name"] == "moves the pane"
                    for i, pictures in own.items():
                        k, when = at_all[i]
                        real = [int(color, 16) for count, color in film["frames"][k]["runs"] for _ in range(count)]
                        if pane and "left" in step["what"]:
                            far = off([page_edge(real)], [[page_edge(one)] for one in pictures])
                        elif pane and "minimal" in step["what"]:
                            far = off([pane_edge(real)], [[pane_edge(one)] for one in pictures])
                        elif pane:
                            real = without_text(real)
                            far = min(alone(real, one, 3) + alone(one, real, 3) for one in map(without_text, pictures))
                        elif "Top" in case["name"]:
                            ends = mark_ends(real)
                            # What is a unit or two wide as it leaves the end of its entry has both ends within two units of there, where ours may have gone.
                            whole = [e for a, b in zip(ends[::2], ends[1::2]) if b - a > 2 for e in (a, b)]
                            far = min(off(one, [mark_ends(own) for own in pictures]) for one in (ends, whole))
                        else:
                            far = min(alone(real, one, 40) + alone(one, real, 40) for one in pictures)
                        with self.subTest(case=case["name"], step=step["what"], ms=when + BEGAN[key]):
                            self.assertLessEqual(far, 2)
                self.assertEqual(view.close(), 0)
        self.assertEqual(seen, set(BEGAN) | set(OWN_WAY), "every film of the recording")


if __name__ == "__main__":
    unittest.main()
