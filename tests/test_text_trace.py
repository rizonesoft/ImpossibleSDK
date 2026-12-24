"""What a real TextBox did (reference/text_trace.json, recorded by reference/TextTrace.cs) and what ui/controls/text_box.c does, given the
same keys, clicks and calls through its own input function: text, selection and what Ctrl+Z and Ctrl+Y could do, after each step."""
import json
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from native_fixture import built
from test_control_text_box import ALT, CTRL, KEYS, SHIFT, Box
from test_edit import PASTED, ours, units

# Windows looks Thai words up in a dictionary, parts Hangul by the syllable or its letters and a flag into its letters, and keeps a euro
# sign with its number. Ours goes by the characters and words of Unicode, which tests/test_edit.py holds against these recordings.
BY_WINDOWS = re.compile(r"words_(back_)?\d|clusters_")
MENU = ("Cut", "Copy", "Paste", "Undo", "Redo", "Select All")
ON_THE_CLIPBOARD = {"other_keys": "CLIP", "menu_text_on_the_clipboard": "CLIP"}  # when the case began


class Replay:
    """One recorded case. `real` is the state after the step that was played last, for the places of the characters."""

    def __init__(self, box, case):
        self.box, self.case, self.begun = box, case, None
        self.places = case.get("places") or []
        rules = case["rules"]
        box("most", rules["most"])("case", rules["casing"])("rtl", rules["rtl"])
        if rules["many"] or rules["wrap"]:
            box("lines", rules["many"], rules["wrap"])
        start = case["steps"][0]
        if start["text"]:
            box("set", text=start["text"])
        if case["name"] == "refused":
            box("no_digit", 1)
        if case["name"] == "read_only":
            box("read_only", 1)
        if case["name"] in ON_THE_CLIPBOARD or case["name"].startswith("edits_"):
            box("clip", text=ON_THE_CLIPBOARD.get(case["name"], PASTED))
        width, height = case["size"]
        box("place", width, height, 100)
        self.select(start["at"], start["length"])

    def bytes_at(self, unit):
        return len(self.box.text.encode("utf-16-le")[:2 * unit].decode("utf-16-le").encode())

    def select(self, at, length):
        self.box("select", self.bytes_at(at), self.bytes_at(at + length))

    def state(self):
        raw = self.box.text.encode()
        start, end = sorted((self.box.anchor, self.box.active))
        at = units(raw[:start].decode())
        return self.box.text, at, units(raw[:end].decode()) - at, bool(self.box.undo), bool(self.box.redo)

    def type(self, text):
        for one in text:
            name = {" ": "Space", "\r": "Enter"}.get(one)
            self.box("key", KEYS[name] if name else ord(one.upper()), SHIFT * one.isupper())
            if not self.box.done and one != "\r":
                self.box("char", ord(one))

    def x(self, there, y=16):
        """Our place of a place in the real text: as far into the same character. Two fonts do not give CJK and signs the same width."""
        here = [(left, width, at) for at, (left, top, width, height) in enumerate(self.places) if top <= y < top + height and width > 0]
        for left, width, at in here:
            if left <= there < left + width:
                a, b = (self.box.x_of(self.bytes_at(at + n)) for n in (0, 1))
                return a + (b - a) * (there - left) / width if b > a else there
        return there

    def pointer(self, what):
        """The mouse and the finger as the recorder moved them. False when the step is none of these."""
        box, words = self.box, what.split(" ")
        if words[0] in ("click", "double", "right"):
            x = self.x(float(words[1]))
            if words[0] == "right":
                box.at("move", x, 16).at("right", x, 16)
            else:
                box.click(x, times=2 if words[0] == "double" else 1)
        elif words[0] == "tap":
            at = self.x(float(words[-1])) if words[1] != "at" else 60
            box.click(at, 16 if words[1] != "at" else float(words[2]), 2 if words[1] == "twice" else 1, "@")
        elif words[0] == "hold":
            x = self.x(float(words[1]))
            box.at("@down", x, 16)("time", 1200).at("@up", x, 16)
        elif words[0] == "pan":
            box.at("@down", 60, 80)
            for n in range(1, 11):
                box("time", 16).at("@move", 60, 80 - 5 * n)
            box("time", 200).at("@up", 60, 30)("time", 900)
        elif len(words) > 2 and words[1] == "times":
            box.click(60, float(words[2]), int(words[0]))
        elif len(words) > 2 and words[1] == "press":
            self.begun = float(words[2])
            box.click(self.x(self.begun), times=int(words[0]) - 1)
            box.at("move", self.x(self.begun), 16).at("down", self.x(self.begun), 16)
        elif words[0] == "held" or words[1:2] == ["drag"]:
            if words[0] == "held" and self.begun is None:
                self.begun = 62
                box.at("move", 62, 16).at("down", 62, 16)("time", 700)
            self.last = self.x(self.begun + float(words[-1]))
            box.at("move", self.last, 16)("time", 48)
            return True
        elif words[0] == "beside":
            if words[1] in ("press", "drag"):
                self.beside = float(words[2]) if words[1] == "drag" else 36
                box.at("move", 6, self.beside)
                if words[1] == "press":
                    box.at("down", 6, 36)
                box("time", 48)
                return True
            if words[1] == "up":
                box.at("up", 6, self.beside)
            else:
                box.click(6, float(words[2]), int(words[1]))
        elif what == "let go":
            box.at("up", self.last, 16)
            self.begun = None
        else:
            return False
        if words[1:2] != ["press"]:
            box("time", 704)  # past a double click
        return True

    def step(self, what):
        box, (word, _, rest) = self.box, what.partition(" ")
        if word == "type":
            self.type(rest)
        elif word == "select":
            self.select(*map(int, rest.split()))
        elif word == "menu":
            if rest.startswith("read-only"):
                box("read_only", 1)
            box("key", KEYS["F10"], SHIFT)
            self.menu = [name for bit, name in enumerate(MENU) if box.menu >> bit & 1]
        elif word == "choose":
            box("shows_menu", 1).key("F10", SHIFT)
            there = box.seen()["menu"] or []
            if rest in there:
                box("in_menu", 0, there.index(rest))
            shown = box.seen()
            self.told = {"there": rest in there, "open": shown["menu"] is not None, "focused": shown["focused"]}
            if shown["menu"] is not None:
                box("in_menu", KEYS["Escape"])
        elif word == "paste":
            box("clip", text=rest).key("V", CTRL)
        elif what.startswith("Text = "):
            if ours(what[7:]) == box.text and what[7:] != self.real["text"]:
                box("forget")("select")  # the same text to us and another one to a real TextBox, whose own line end is a carriage return
            else:
                box("set", text=what[7:] if "\n" in what else ours(what[7:]))
        elif what.startswith("SelectedText = "):
            box("put", text=what[15:])
        elif what == "ClearUndoRedoHistory":
            box("forget")
        elif not self.pointer(what):
            *with_it, key = what.split("+")
            mods = sum({"Ctrl": CTRL, "Shift": SHIFT, "Alt": ALT}[one] for one in with_it)
            box("key", KEYS.get(key) or ord(key.removeprefix("Number")), mods)
            if not box.done and key == "Space" and not mods & ALT:  # Windows makes a character of Ctrl+Space too
                box("char", 32)
        box("time", 48)


class TextTraceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("text_box", folder.name)
        cls.cases = {case["name"]: case for case in json.loads((ROOT / "reference/text_trace.json").read_text(encoding="utf-8"))["cases"]}

    def play(self, case):
        """Every step that ended otherwise than it did there."""
        with Box(self.exe) as box:
            replay, wrong = Replay(box, case), []
            replay.real = case["steps"][0]
            for number, step in enumerate(case["steps"][1:], 1):
                texts, selections = box.texts, box.selections
                replay.step(step["what"])
                want = (ours(step["text"]), step["at"], step["length"], step["undo"], step["redo"])
                if step["what"].startswith("menu "):
                    there = [entry.split(" [")[0] for entry in step["more"]["primary"] + step["more"]["secondary"]]
                    if replay.menu != there:
                        wrong.append(f"{number} {step['what']!r}: {replay.menu} instead of {there}")
                if step["what"].startswith("choose ") and replay.told != step["more"]:
                    wrong.append(f"{number} {step['what']!r}: {replay.told} instead of {step['more']}")
                if step["what"].startswith("right ") and bool(box.menu) != step["more"]["open"]:
                    wrong.append(f"{number} {step['what']!r}: menu {box.menu}, there {step['more']}")
                heard = (box.texts > texts, box.selections > selections)
                if heard != tuple(one in step["events"] for one in ("text", "selection")):
                    wrong.append(f"{number} {step['what']!r}: told {heard} of text and selection, there {step['events']}")
                if step["off"] and max(abs(a - b) for a, b in zip((box.across, box.down), step["off"])) > 1:
                    wrong.append(f"{number} {step['what']!r}: scrolled to {(box.across, box.down)} instead of {step['off']}")
                if replay.state() != want:
                    wrong.append(f"{number} {step['what']!r}: {replay.state()} instead of {want}")
                    if replay.state()[0] == want[0]:
                        replay.select(step["at"], step["length"])  # so that the steps after it say something of their own
                replay.real = step
            return wrong

    def test_it_does_what_the_real_one_did(self):
        steps = 0
        for name, case in self.cases.items():
            if BY_WINDOWS.match(name) or name == "told":
                continue
            with self.subTest(case=name):
                self.assertEqual(self.play(case), [])
                steps += len(case["steps"]) - 1
        self.assertGreater(steps, 700)


if __name__ == "__main__":
    unittest.main()
