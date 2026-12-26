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
DIFFERENT = {
    ("lines", 4): ({"start": 69, "from": [122.8, 37.2, 18.6], "to": [122.8, 37.2, 18.6]}, BY_A_HAIR),
    ("lines", 12): ({"start": 42, "from": [114.0, 18.6, 18.6], "to": [114.0, 18.6, 18.6]}, BY_A_HAIR),
    ("clicks in lines", 3): ({"length": 0, "offset": [0.0, 16.1], "to": [40.5, 74.5, 18.6]},
                             "A click on the last line brings it into sight. The text moves under the mouse, and WinUI takes that for a drag."),
    ("drag out of a line, held", 2): ({"length": 51}, "How far a held mouse gets in 0.4 s hangs on when the first step of its timer falls: 48 there."),
    ("drags", 13): ({"start": 9, "length": 12}, BY_A_HAIR), ("drags", 14): ({"start": 9, "length": 12}, BY_A_HAIR),
    ("a new edit after an undo", 10): ({"told": "t"}, "Redo tells of a choice when it is another one at the end; WinUI also tells of one on the way."),
    **{("the menu", n): ({"clear": True, "focus": True}, MENU_OPEN) for n in (6, 9, 12, 24, 26, 28, 29)},
    **{("the menu", n): ({"focus": True}, MENU_OPEN) for n in (3, 15, 18, 21)},
    ("a finger", 5): ({"menu": []}, "WinUI shows a bar of commands over a word that a finger chose; here the menu comes when the finger holds or lets go of a handle."),
    ("a finger", 6): ({"length": 3, "to": [50.3, 0.0, 18.6]}, "The menu that is open over the choice there takes the first of the two taps."),
    ("a finger", 10): ({"clear": True, "focus": True}, MENU_OPEN),
    ("a finger", 15): ({"start": 13, "from": [86.4, 0.0, 18.6], "to": [86.4, 0.0, 18.6]}, "A handle keeps its distance to the finger that drags it, so that the caret is not under it."),
}


def units(text):
    return len(text.encode("utf-16-le")) // 2


def once(told):
    """The same thing told several times is told once: a drag is looked at more often there, and a paste of the same text says so again."""
    return re.sub(r"(.)\1+", r"\1", told.lower())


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
        box("time", 400).ask("told")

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
            box.ask("told")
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

    def state(self, real):
        box, raw = self.box, self.box.text.encode()
        _ = None if getattr(self, "menu", 0) else box.ask("entries")  # of an earlier menu
        high = self.high
        start, end = sorted((box.anchor, box.active))
        mine = {"text": box.text, "start": units(raw[:start].decode()), "length": units(raw[start:end].decode()), "undo": bool(box.undo), "redo": bool(box.redo),
                "clear": box.clear, "focus": not self.other, "size": [round(self.width), round(high)]}
        want = {"text": real["text"].replace("\r", "\n"), **{key: real[key] for key in ("start", "length", "undo", "redo", "clear", "focus")},
                "size": [round(n) for n in real["size"]]}
        # The recorder asked for the place of the end of the text by the last character, which stands on the line before when it is a line end.
        last = {key: at == len(raw) and raw.endswith(b"\n") for key, at in (("from", start), ("to", end))}
        for key, value in {"offset": [box.across, box.down], "from": self.where(start), "to": self.where(end)}.items():
            # A character of another script comes from another font than there, which is up to 8 units wider or narrower.
            far = sum(one >= "\u0300" and not 0xDC00 <= ord(one) < 0xE000 for one in box.text)
            if real[key] and not last.get(key) and (abs(value[0] - real[key][0]) > 1.5 + 8 * far or any(abs(a - b) > 1.5 for a, b in zip(value[1:], real[key][1:]))):
                mine[key], want[key] = [round(n, 1) for n in value], real[key]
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
                    told = box.ask("told").strip("[]").replace("m", "").replace("a", "")
                    there = "".join({"selected": "s", "text": "t", "changed": "t"}.get(one.split(":")[0], "") for one in step["told"])
                    mine["told"], want["told"] = once(told), once(there)
                    different = {key: (mine[key], want[key]) for key in mine if mine[key] != want[key]}
                    if different:
                        if {key: ours for key, (ours, _) in different.items()} == DIFFERENT.get((run["name"], number), (None,))[0]:
                            seen.add((run["name"], number))
                        else:
                            wrong.append((run["name"], number, act, different))
                        if mine["text"] == want["text"] and {"start", "length"} & set(different):
                            player.choose(want["start"], want["length"])
                            box.ask("told")
                    player.now = step["state"]
        self.assertEqual(wrong, [], "\n" + "\n".join(map(str, wrong)))
        self.assertEqual(seen, set(DIFFERENT), "a step that is meant to differ is equal: take it out of the table")
