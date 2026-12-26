"""ui/controls/text_box.c against a real TextBox: each of the 60 runs of reference/text_trace.json, recorded by reference/TextTrace.cs, is
played by keys, mouse, wheel, finger, menu and program, and what the box holds, tells and shows is compared after each step."""
import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_control_text_box import CTRL, INSIDE, KEYS, ROOT, SHIFT, Box
from test_control_scroll_view import built

RUNS = json.loads((ROOT / "reference/text_trace.json").read_text(encoding="utf-8"))["runs"]
MENU = ("Cut", "Copy", "Paste", "Undo", "Redo", "Select All")

# Steps where the box is meant to differ from WinUI: what it holds, shows or tells there instead, and why. The test fails when one of them
# is equal, and when it differs by anything else.
MENU_OPEN = "The menu is a pop-up that takes no focus here: the box keeps its caret, its choice and its button, and the menu gives nothing back."
BY_A_HAIR = "The column of the caret lies in the middle of a letter to less than a tenth of a unit, and the two engines round it apart."
AIMED = "The recorder went to a whole pixel of the screen, so that a press in the middle of a letter now and then met its other half."
SAMPLED = "How far a held mouse has come, and past which letters, hangs on when the timer of the scrolling falls."
ONCE = "WinUI makes a refused edit, takes it back and then puts the choice back, and tells of a choice for each; here it is told once, where it ends."
AGAIN = "WinUI tells of the same choice again at each move of a held mouse and at a fourth click; here it is told when it is another one."
UNSAID = "WinUI writes the clipboard with Shift too, which the paste after it shows, but raises its event only without."
def typed(text):
    """What is told when a letter comes in after the other: each is asked, chosen behind, and told."""
    return [one for n in range(1, len(text) + 1) for one in (":" + text[:n], f"s {n}:0", "t")]


BURST = "The keys come in one burst: WinUI asks for each letter at once and tells in its next turn, so that two or three are asked before the first is told."
LATER = "WinUI tells of the choice in its next turn, when the menu is announced already; here it is told before."
OTHER_FONTS = "The end of the text lies behind seven letters of other fonts, whose widths in WIDER come from whole numbers: together they are 1.4 off."
DIFFERENT = {
    **{(run, n): ({"offset": [320.6, 0.0]}, OTHER_FONTS) for run, steps in (("focus and the place", (1, 3, 4)), ("words selected", range(11, 18))) for n in steps},
    ("focus and the place", 2): ({"offset": [288.6, 0.0]}, OTHER_FONTS), ("words away", 8): ({"offset": [164.8, 0.0]}, OTHER_FONTS),
    **{("casing changed", n): ({"from": [32.4, 0.0, 18.6], "to": [32.4, 0.0, 18.6]}, "The two letters `ab` take 14 whole units there, and 15.4 as the font has them.") for n in (4, 5)},
    ("others", 6): ({"told": []}, "WinUI raises its event for a cut with nothing chosen; nothing is written, here or there."),
    ("others", 32): ({"told": ["copy"]}, UNSAID), ("others", 33): ({"told": ["copy", ":", "s 0:0", "t"]}, UNSAID),
    ("clicks", 40): ({"told": ["s 13:0", "s 11:6", "s 0:71", "s 11:6"]}, AGAIN),
    ("drags", 7): ({"told": ["s 24:0", "s 22:6", "s 20:8", "s 17:11", "s 11:17"]}, AGAIN), ("drags", 11): ({"told": ["s 7:0", "s 4:7", "s 0:71"]}, AGAIN),
    ("clicks in lines", 7): ({"told": ["s 31:0", "s 29:2", "s 23:56", "s 29:2"]}, AGAIN),
    ("clicks in lines", 9): ({"told": ["s 3:0", "s 0:6", "s 0:23", "s 0:79"]}, AGAIN),
    ("the menu", 1): ({"told": []}, "WinUI announces a menu that then has no entry and is not shown; here nothing is announced."),
    ("a finger", 4): ({"told": ["s 4:3"]}, "WinUI shows a bar of commands over a word that a finger chose; here the menu comes when the finger holds or lets go of a handle."),
    ("lines", 4): ({"start": 69, "from": [122.8, 37.2, 18.6], "to": [122.8, 37.2, 18.6], "told": ["s 69:0"]}, BY_A_HAIR),
    ("lines", 11): ({"start": 69, "from": [122.8, 37.2, 18.6], "to": [122.8, 37.2, 18.6], "told": ["s 69:0"]}, "It goes back up in the column of the step before."),
    ("clicks", 2): ({"told": ["s 1:0", "s 0:4"]}, AIMED), ("clicks", 20): ({"told": ["s 36:0", "s 35:3"]}, AIMED),
    ("clicks", 32): ({"told": ["s 57:0", "s 56:2"]}, AIMED), ("clicks", 34): ({"told": ["s 60:0", "s 58:3"]}, AIMED),
    ("drags", 5): ({"told": ["s 13:0", "s 11:6", "s 11:9", "s 11:11", "s 11:17"]}, AIMED), ("drags", 9): ({"told": ["s 13:0", "s 11:6"]}, AIMED),
    **{("drags", n): ({"start": 9, "length": 12, "from": [59.4, 0.0, 18.6], "told": ["s 21:0", "s 19:2", "s 18:3", "s 16:5", "s 15:6", "s 14:7", "s 12:9", "s 11:10", "s 9:12"]},
                      AIMED) for n in (13, 14)},
    ("clicks in lines", 3): ({"length": 0, "offset": [0.0, 16.1], "to": [40.5, 74.5, 18.6], "told": ["s 86:0"]},
                             "A click on the last line brings it into sight. The text moves under the mouse, and WinUI takes that for a drag."),
    ("clicks in lines", 8): ({"told": ["s 3:0", "s 3:1", "s 3:2", "s 3:3", "s 3:25", "s 3:26", "s 3:28"]}, SAMPLED),
    ("clicks in lines", 10): ({"told": ["s 6:0", "s 6:21", "s 6:49", "s 6:73", "s 6:80", "s 6:90"]}, SAMPLED),
    ("clicks in lines", 11): ({"told": ["s 84:0", "s 84:1", "s 79:5", "s 55:29", "s 56:28", "s 29:55", "s 9:75", "s 10:74"]}, SAMPLED),
    ("drag out of a line, held", 2): ({"length": 51, "offset": [159.2, 0.0], "to": [378.1, 0.0, 18.6], "told": [
        "s 7:0", "s 7:4", "s 7:7", "s 7:11", "s 7:14", "s 7:17", "s 7:22", "s 7:25", "s 7:27", "s 7:31", "s 7:34", "s 7:38", "s 7:41", "s 7:44", "s 7:47", "s 7:49", "s 7:51"]}, SAMPLED),
    ("drag out of a line, held", 3): ({"start": 34, "length": 37, "offset": [320.6, 0.0], "from": [210.8, 0.0, 18.6], "told": [
        "s 34:0", "s 34:4", "s 34:7", "s 34:12", "s 34:16", "s 34:20", "s 34:22", "s 34:25", "s 34:27", "s 34:29", "s 34:35", "s 34:37"]}, "It begins where the step before had scrolled to."),
    ("drag out of a line, held", 4): ({"told": ["s 61:0", "s 59:2", "s 57:4", "s 55:6", "s 53:8", "s 50:11", "s 47:14", "s 44:17", "s 41:20", "s 38:23", "s 35:26", "s 31:30", "s 27:34", "s 24:37",
                                                "s 20:41", "s 16:45", "s 14:47", "s 10:51", "s 6:55", "s 3:58", "s 0:61"]}, SAMPLED),
    ("digits only", 1): ({"told": [":1", "s 1:0", "t", ":12", "s 2:0", "t", ":12a", "s 2:0", ":123", "s 3:0", "t"]}, ONCE), ("digits only", 4): ({"told": [":1x", "s 1:1"]}, ONCE),
    ("digits only", 5): ({"told": ["paste", ":145b", "s 1:1"]}, ONCE), ("digits only", 7): ({"told": [":9z", "s 3:0"]}, ONCE),
    ("a new edit after an undo", 10): ({"told": [":onYe", "t"]}, "Redo tells of a choice when it is another one at the end; WinUI also tells of one on the way."),
    **{("the menu", n): ({"clear": True, "focus": True}, MENU_OPEN) for n in (9, 12, 24, 26, 28, 29)},
    **{("the menu", n): ({"focus": True}, MENU_OPEN) for n in (3, 15, 21)},
    ("the menu", 6): ({"clear": True, "focus": True, "told": ["s 4:0", "menu"]}, MENU_OPEN + " " + LATER), ("the menu", 18): ({"focus": True, "told": ["s 4:0", "menu"]}, MENU_OPEN + " " + LATER),
    **{key: ({"told": typed(text)}, BURST) for key, text in ((("most 5", 1), "abcde"), (("undo words", 1), "hello world, again"), (("the menu", 5), "one two"), (("size header", 5), "ab"))},
    ("a finger", 5): ({"menu": []}, "WinUI shows a bar of commands over a word that a finger chose; here the menu comes when the finger holds or lets go of a handle."),
    ("a finger", 6): ({"length": 3, "to": [50.3, 0.0, 18.6], "told": ["s 4:0", "s 4:3"]}, "The menu that is open over the choice there takes the first of the two taps."),
    ("a finger", 10): ({"clear": True, "focus": True}, MENU_OPEN),
    ("a finger", 15): ({"start": 13, "from": [86.4, 0.0, 18.6], "to": [86.4, 0.0, 18.6], "told": ["s 6:0", "s 7:0", "s 9:0", "s 10:0", "s 11:0", "s 12:0", "s 13:0"]},
                       "A handle keeps its distance to the finger that drags it, so that the caret is not under it."),
}


# How much wider a letter is there, where it comes from another font than here: the recording's own widths, which add up at each place.
WIDER = {"\u65e5": 1.2, "\u672c": 1.1, "\u8a9e": .4, "\u30ab": -2.1, "\u30ca": -2.8, "\U0001f600": 2.3, "\ufb01": -3.9,
         "\u05e9": -1.8, "\u05dc": -5.2, "\u05d5": -10, "\u05dd": -2.5, "\u05e2": -5.1}
NEAR = 1


def units(text):
    return len(text.encode("utf-16-le")) // 2


def happened(told):
    """What the real box told and asked, in its one order: `s 4:7` for the choice that it had announced before, `t` for the text, and before
    anything is done `:` with the text that the edit would make, `menu`, and `paste` and `copy` for the clipboard, which a cut writes as well. It
    announces a new text (`changing`) and tells of it (`changed`); each has the other, and the box here tells once, where it is changed."""
    announced, events, texts = [], [], 0
    for kind, _, rest in (one.partition(":") for one in told):
        if kind == "selecting":
            announced.append(rest)
        elif kind == "selected":
            events.append("s " + announced.pop(0))
        elif kind == "changing":
            texts += 1
        elif kind == "changed":
            events.append("t")
            texts -= 1
            assert texts >= 0, told
        else:
            assert kind in ("before", "paste", "copy", "cut", "menu"), told
            events.append({"before": ":" + rest.replace("\r", "\n"), "cut": "copy"}.get(kind, kind))
    assert not announced and not texts, told
    return events


def noted(line):
    """The same of the box here."""
    return [":" + bytes.fromhex(one[1:]).decode() if one[0] == ":" else "s " + one[1:] if one[0] == "s" else one for one in line.split()]


class Player:
    """One run. `now` is the state of the real box before the step that is played."""

    def __init__(self, box, run):
        self.box, self.run, self.now = box, run, run["steps"][0]["state"]
        self.clip, self.other, self.open = "clip", False, False
        self.mirrored = run["mirrored"]
        name = run["name"]
        box("lines", run["returns"], run["wrapping"] != "NoWrap")("most", run["most"])
        box("case", ("Normal", "Upper", "Lower").index(run["casing"]))("rtl", self.mirrored)
        if name.startswith("aligned "):
            box("align", ("Left", "Center", "Right", "Justify").index(name[8:]))
        if name == "digits only":
            box("digits", 1)
        if name == "size large":
            box("font", 28)
        if name.startswith("size "):
            box("name", "header" in name, "placeholder" in name, "description" in name)
        self.set(self.now["text"])
        if run["name"] == "a finger":
            box("clip", text="x")
        if run["only_read"]:
            box("read_only", 1)
        self.place()
        box("time", 400).ask("notes")

    def place(self):
        width = self.run["width"] or self.box("natural").done / 65536
        self.high = self.run["height"] or self.box("measure", width, 0, 100).done / 65536
        self.box("place", width, self.run["height"], 100)
        self.width = width

    def set(self, text):
        return self.box("set", text=text)

    def at(self, index):
        """The byte of a UTF-16 unit."""
        return len(self.box.text.encode("utf-16-le")[:2 * index].decode("utf-16-le", "ignore").encode())

    def choose(self, at, length):
        return self.box("select", self.at(at), self.at(at + length))

    def where(self, byte):
        return tuple(map(float, self.box.ask("where", byte).split(" ")))

    def middle(self, index):
        """The middle of a character as the box shows it, from the box's corner."""
        whole = self.box.text.encode("utf-16-le")
        if 0x300 <= int.from_bytes(whole[2 * index:2 * index + 2], "little") < 0x370:  # a mark over a letter: the recorder got the end of both
            a = self.where(self.at(index + 1))
            return a[0] + INSIDE - self.box.across, a[1] + a[2] / 2 + 6 - self.box.down
        after = index + (2 if 0xD800 <= int.from_bytes(whole[2 * index:2 * index + 2], "little") < 0xDC00 else 1)
        a, b = self.where(self.at(index)), self.where(self.at(after))
        # The recorder went to the middle between two whole numbers and to a whole pixel from there: now and then that is the second half.
        middle = (round(a[0]) + round(b[0])) / 2
        return (a[0] + b[0]) / 2 + (.7 if int(middle + .5) > middle else -.7) + INSIDE - self.box.across, a[1] + a[2] / 2 + 6 - self.box.down

    def click(self, x, y, times=1, shift=False, right=False):
        for i in range(times):
            self.box.at("move", x, y)
            if right:
                self.box.at("right", x, y)
                self.menu = self.box.menu
            else:
                self.box.at("down", x, y, SHIFT * shift)("time", 32).at("up", x, y)
            if i + 1 < times:
                self.box("time", 48)

    def drag(self, x, y, to_x, to_y, times=1, held=0):
        if times > 1:
            self.click(x, y, times - 1)
            self.box("time", 48)
        self.box.at("move", x, y).at("down", x, y)
        for i in range(1, 9):
            self.box("time", 16).at("move", x + (to_x - x) * i / 8, y + (to_y - y) * i / 8)
        self.box("time", 40 + held).at("up", to_x, to_y)

    def finger(self, x, y, to_x, to_y, held=32):
        self.box.at("@down", x, y)
        for _ in range(held // 16):
            self.box("time", 16)
            self.menu = self.box.menu or self.menu
        for i in range(1, 9 if (x, y) != (to_x, to_y) else 1):
            self.box.at("@move", x + (to_x - x) * i / 8, y + (to_y - y) * i / 8)("time", 16)
        self.box.at("@up", to_x, to_y)
        self.menu = self.box.menu or self.menu

    def key(self, act):
        *mods, name = act.split("-")
        mods = CTRL * ("Ctrl" in mods) + SHIFT * ("Shift" in mods)
        if self.open:
            return  # an open menu has the keys
        if self.other:  # another control has the focus
            if name == "Tab" and mods == SHIFT:
                self.box("focus", 1)
                self.other = False
            return
        self.box("key", KEYS.get(name) or {"Application": 93}.get(name) or ord(name), mods)
        self.menu = self.box.menu or self.menu
        self.open = name == "Application"  # the recorder closes each other menu itself
        if not self.box.done and name == "Tab":
            self.box("focus", 0)
            self.other = True

    def type(self, text):
        for one in text:
            if self.other:
                return
            self.box("char", ord(one))("time", 32)

    def play(self, act):
        """One act of the recording. An act without a line here fails the test."""
        box, run = self.box, self.run["name"]
        self.menu = 0
        word, _, rest = act.partition(" ")
        numbers = [int(n) for n in re.findall(r"-?\d+", act)]
        if word == "type":
            self.type(" " * 10 if not rest.strip() and run == "typed at the edge" else rest + " " * (run == "typed at the edge"))
        elif word == "paste":
            if run == "edits in lines":  # the recorder gives the focus back first
                box("focus", 1)
                self.other = False
            self.clip = {("undo the clipboard", "more"): "more", ("edits in lines", "lines"): "one\r\ntwo\nthree\rfour",
                         ("wrap without returns", "lines"): "one\r\ntwo"}.get((run, rest), rest)
            box("clip", text=self.clip)
            self.key("Ctrl-V")
        elif act == "wait":
            box("time", 2500)
        elif re.fullmatch(r"click \d+( x\d)?", act):
            x, y = self.middle(numbers[0])
            times = numbers[1] if len(numbers) > 1 else 1
            self.click(x - (run == "clicks" and times == 1 and self.number < 40), y, times)
        elif word == "Shift-click":
            self.click(*self.middle(abs(numbers[-1])), shift=True)
        elif act == "click in selected 6":
            self.click(*self.middle(6))
        elif act == "click right of the first":
            self.click(190, self.middle(3)[1])
        elif act == "click below":
            self.click(60, 88)
        elif re.fullmatch(r"drag (selected )?\d+ \d+( x\d)?", act):
            self.drag(*self.middle(numbers[0]), *self.middle(numbers[1]), *numbers[2:])
        elif act in ("drag above", "drag below"):
            self.drag(*self.middle(20), self.middle(8)[0], -20 if act == "drag above" else 60)
        elif act == "drag out below, held":
            self.drag(40, 20, 60, 130, 1, 1200)
        elif act == "drag out above, held":
            self.drag(40, 60, 60, -40, 1, 1200)
        elif word == "drag":
            self.drag(*{"right 400": (60, 16, 230, 16, 1, 400), "right 1200": (60, 16, 260, 16, 1, 1200), "left 1200": (100, 16, -60, 16, 1, 1200)}[rest])
        elif word == "wheel":
            box("time", 64)
            y = (self.run["height"] or 32) / 2
            box.at("wheel", self.width / 2, y, numbers[0])("time", 304)
        elif act == "finger along":
            x, y = self.middle(5)
            self.finger(x, y, x + 60, y)
        elif word == "finger":
            self.finger(*((100, 70, 100, 30) if "up" in act else (100, 30, 100, 70)))
        elif word in ("tap", "hold"):
            for i in range(2 if act.endswith("x2") else 1):
                x, y = self.middle(numbers[0] if numbers else 5)
                self.finger(x, y, x, y, 1300 if word == "hold" else 32)
                box("time", 80)
        elif word == "menu":
            self.click(90 if "beside" in act else 40, 16, right=True)
        elif act == "clear":
            self.click(184, 16)
        elif act == "150 edits":
            for i in range(150):
                self.type("ab"[i % 2])
                self.key("Left")
                self.key("Right")
        elif act.startswith("set undone"):
            for count in range(200):
                if not box.undo:
                    break
                box("do", 3)
            self.undone = count
            box.ask("notes")  # the recorder stepped back before this act and noted only its end
        elif act.startswith("set selected text"):
            if run == "read only":
                self.choose(0, 1)
            box("replace", text={"most": "Inserted Text", "upper": "Inserted Text", "lower": "Inserted Text", "read": "T"}.get(run.split(" ")[0], "program"))
        elif act == "set text by the program":
            self.set("three" if run == "read only" else "Longer Than It May Be")
        elif act == "set text one\\r\\ntwo\\nthree":
            self.set("one\r\ntwo\nthree")
        elif act.startswith("set text "):
            if run == "the menu":
                box("read_only", 1)
            self.set(act[9:])
        elif act.startswith("set selection "):
            self.choose(*numbers)
        elif act == "set all selected":
            box("select", 0, len(box.text.encode()))
        elif act == "set start":
            box("select", 0, 0)
        elif act == "set same text":
            self.set(box.text)
        elif act == "set undo history away":
            box("forget")
        elif act in ("set upper", "set lower", "set normal"):
            box("case", ("set normal", "set upper", "set lower").index(act))
        elif act == "set long":
            self.set(next(one for one in RUNS if one["name"] == "words right")["steps"][0]["state"]["text"])
        elif act in ("set focus by the program", "set focus"):
            if run == "the menu":
                box("read_only", 0)
            box("focus", 1)
            self.other = False
        elif re.fullmatch(r"((Ctrl|Shift)-)*[A-Z]\w*", act):
            self.key(act)
        else:
            raise AssertionError(f"no line here plays {act!r}")
        self.last = act
        if not self.run["height"]:
            self.place()
        box("time", 704)  # past a double click

    def other_things(self, step):
        """What was recorded beside the state: the entries of the menu that is open, the place of a part, or the clipboard."""
        word, _, rest = step["act"].partition(" ")
        if step["act"] == "menus empty, nothing to paste":
            self.box("clip", text="x")  # the recorder puts something there for all that comes after
        if word == "clipboard":
            return bytes.fromhex(self.box.ask("clipped")).decode(), step["held"]
        if word == "part":
            numbers = [float(n) for n in self.box.ask("parts").split()]
            parts = dict(zip(("HeaderContentPresenter", "BorderElement", "ContentElement", "DescriptionPresenter"), zip(*[iter(numbers)] * 4)))
            parts["PlaceholderTextContentPresenter"] = parts["ContentElement"]
            mine, want = parts[rest], step["at"]
            if rest == "DescriptionPresenter" and not want[3]:
                mine = (0, parts["BorderElement"][1] + parts["BorderElement"][3], want[2], mine[3])  # one without a text is empty here
            return True, all(abs(a - b) <= 1 for a, b in zip(mine, want)) or (mine, want)
        shown = [part for bar in ("context", "selection") if step[bar]["open"] for part in step[bar]["primary"] + step[bar]["secondary"]]
        want = ["|".join((label, key, hint)) for label, on, _, key, hint in (one.split("|") for one in shown)]
        return [one for one in self.box.ask("entries").split("\t") if one], want

    def cells(self):
        """First byte, left edge, right edge and top of each letter that is shown."""
        numbers = [float(n) for n in self.box.ask("cells").split()]
        return sorted(zip(map(int, numbers[::4]), numbers[1::4], numbers[2::4], numbers[3::4]))

    def cell(self, byte):
        """Where the recorder saw a place: the left edge of its letter, and at the end of the text the right edge of the last one, or the line
        end that is the last one, on the line before."""
        raw = self.box.text.encode()
        if byte == len(raw) and raw.endswith(b"\n"):
            x, y, tall = self.where(byte - 1)
            return x + 3.8, y, tall  # which is as wide as a space there
        x, y, tall = self.where(byte)
        shown = [one for one in self.cells() if one[0] <= byte]
        if self.mirrored and shown and (shown[-1][0] == byte or byte == len(raw)):
            x = shown[-1][2 if byte == len(raw) else 1]
        return x, y, tall

    def wider(self, x, y):
        """How far the letters of other fonts before a place in its line move it there."""
        raw, all_of, more = self.box.text.encode(), self.cells() if set(self.box.text) & set(WIDER) else [], 0
        for one, after in zip(all_of, [*all_of[1:], (len(raw),)]):
            if abs(one[3] - y) < 1 and (one[1] >= x - .01 if self.mirrored else one[2] <= x + .01):
                more += sum(WIDER.get(letter, 0) for letter in raw[one[0]:after[0]].decode(errors="ignore"))
        return -more if self.mirrored else more

    def state(self, real):
        box, raw = self.box, self.box.text.encode()
        _ = None if getattr(self, "menu", 0) else box.ask("entries")  # of an earlier menu
        high = self.high
        start, end = sorted((box.anchor, box.active))
        mine = {"text": box.text, "start": units(raw[:start].decode()), "length": units(raw[start:end].decode()), "undo": bool(box.undo), "redo": bool(box.redo),
                "clear": box.clear, "focus": not self.other, "size": [round(self.width), round(high)]}
        want = {"text": real["text"].replace("\r", "\n"), **{key: real[key] for key in ("start", "length", "undo", "redo", "clear", "focus")},
                "size": [round(n) for n in real["size"]]}
        across, wide = box.across, real["viewport"][0]
        shifts = [self.wider(across, 0), self.wider(across + wide, 0)]  # the text was scrolled to one of its edges
        if min(abs(across + more - real["offset"][0]) for more in shifts) > NEAR or abs(box.down - real["offset"][1]) > NEAR:
            mine["offset"], want["offset"] = [round(across, 1), round(box.down, 1)], real["offset"]
        for key, byte in ("from", start), ("to", end):
            x, y, tall = self.cell(byte)
            x += self.wider(x, y)
            if real[key] and any(abs(a - b) > NEAR for a, b in zip((x, y, tall), real[key])):
                mine[key], want[key] = [round(n, 1) for n in (x, y, tall)], real[key]
        return mine, want


class TextTraceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("text_box", folder.name)

    def test_what_a_real_box_did(self):
        wrong, seen = [], set()
        for run in RUNS:
            with self.subTest(run["name"]), Box(self.exe) as box:
                player = Player(box, run)
                for number, step in enumerate(run["steps"]):
                    act = step["act"]
                    if "state" not in step:
                        mine, want = player.other_things(step)
                        if mine != want:
                            if {"menu": mine} == DIFFERENT.get((run["name"], number), (None,))[0]:
                                seen.add((run["name"], number))
                            else:
                                wrong.append((run["name"], number, act, (mine, want)))
                        continue
                    player.number = number
                    if number:
                        player.play(act)
                    mine, want = player.state(step["state"])
                    mine["told"], want["told"] = noted(box.ask("notes")), happened(step["told"])
                    different = {key: (mine[key], want[key]) for key in mine if mine[key] != want[key]}
                    if different:
                        if {key: ours for key, (ours, _) in different.items()} == DIFFERENT.get((run["name"], number), (None,))[0]:
                            seen.add((run["name"], number))
                        else:
                            wrong.append((run["name"], number, act, different))
                    player.now = step["state"]
        self.assertEqual(wrong, [], "\n" + "\n".join(map(str, wrong)))
        self.assertEqual(seen, set(DIFFERENT), "a step that is meant to differ is equal: take it out of the table")
