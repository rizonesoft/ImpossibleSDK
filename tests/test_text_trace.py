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
from native_fixture import ALT, CTRL, KEYS, SHIFT
from test_control_text_box import LEFT, Box
from test_edit import PASTED, ours, units

# Windows looks Thai words up in a dictionary, parts Hangul by the syllable or its letters and a flag into its letters, and keeps a euro
# sign with its number. Ours goes by the characters and words of Unicode, which tests/test_edit.py holds against these recordings.
BY_WINDOWS = re.compile(r"words_(back_)?\d|clusters_")
MENU = ("Cut", "Copy", "Paste", "Undo", "Redo", "Select All")
ON_THE_CLIPBOARD = {"other_keys": "CLIP", "menu_text_on_the_clipboard": "CLIP"}  # when the case began

INSET = 11  # of the text in the box: the recorder noted the places of the characters from there

# Steps where the real one is not the measure, and why. The replay goes on from where it stood.
ASIDE = {
    ("ends", 65): "from the same place its first PageDown went one character further",
    ("ends", 68): "as above",
    ("pages", 32): "from the end of a line to a shorter one it lands behind the line end, on the next line",
    **{("rtl_latin", n): "it sets text of another direction at the far side, so that these are clicks into its margin" for n in range(16, 28)},
    ("tap", 21): "Windows takes signs of Chinese and Japanese together by a dictionary, which ui/ does not have",
} | {("tap_twice", n): "the menu that it shows over the selection of the step before takes one of the two taps" for n in range(2, 12, 2)}

NAMES = """
undo_words undo_erased undo_moved undo_waited undo_replaced undo_pasted undo_cut undo_deleted undo_then_type undo_lines
undo_after_text_is_set undo_cleared most_5 most_5_pairs most_5_lines most_5_set most_4 most_4_pairs most_4_lines most_4_set case_Upper
case_Lower ends_one ends_many refused read_only words_right words_left steps_right erase_words delete_words collapse lines other_keys
click_words click_places click_lines click_beside drag drag_selected menu_nothing_on_the_clipboard menu_text_on_the_clipboard menu_chosen
click_right told edits_1 edits_2 edits_3 words_0 words_back_0 words_1 words_back_1 words_2 words_back_2 words_3 words_back_3 words_4
words_back_4 words_5 words_back_5 words_6 words_back_6 clusters_Right clusters_Left clusters_Delete clusters_Back ends pages overtype
overtype_lines reveal rtl_latin rtl_hebrew tap tap_twice tap_held tap_lines
"""


class Replay:
    """One recorded case. `real` is the state after the step that was played last, for the places of the characters."""

    def __init__(self, box, case):
        self.box, self.case, self.begun = box, case, None
        self.places = case.get("places") or []
        self.same = False
        rules = case["rules"]
        box("most", rules["most"])("case", {0: 0, 1: 2, 2: 1}[rules["casing"]])("rtl", rules["rtl"])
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
        self.grows = height == 32  # one that was given no height
        box("place", width, 0 if self.grows else height, 100)
        self.units = memoryview(start["text"].encode("utf-16-le")).cast("H")
        self.content = {}
        if self.places:
            for at in range(len(ours(start["text"])) + 1):  # where our characters stand in the text, whatever the view shows of it
                at = len(ours(start["text"])[:at].encode())
                box("select", at, at)
                self.content[at] = box.x - LEFT + box.across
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
        there += (self.real["off"] or [0])[0] - INSET
        row = [(left, at) for at, (left, top, _, height) in enumerate(self.places)
               if top <= y - 6 < top + height and not 0xDC00 <= self.units[at] < 0xE000]
        for (left, at), (right, after) in zip(row, row[1:]):
            if left <= there < right:
                a, b = (self.content[self.bytes_at(n)] for n in (at, after))
                here = left + INSET, right + INSET
                if max(abs(a - here[0]), abs(b - here[1])) > .6:  # a character of another font, which is wider or narrower there
                    return a + (b - a) * (there - left) / (right - left) - .1 - self.box.across
                return there + INSET - .1 - self.box.across  # its middle is there a trace further on
        return there + INSET - self.box.across

    def from_the_right(self, way):
        """The same of a box that reads from the right, where the recorder counted from the edge at which the text begins."""
        there = max(left for left, *_ in self.places) + 23 - way  # the text begins 15 from that edge, and its first letter is 8 wide
        for at, (left, *_) in enumerate(self.places):
            right = min((other for other, *_ in self.places if other > left), default=left + 8)
            if left <= there < right:
                a, b = sorted(self.content[self.bytes_at(n)] for n in (at, at + 1))
                return a + (b - a) * (there - left) / (right - left)
        return max(self.content.values()) - 1 if there > 0 and way < 15 else min(self.content.values()) - 20

    def pointer(self, what):
        """The mouse and the finger as the recorder moved them. False when the step is none of these."""
        box, words = self.box, what.split(" ")
        if words[0] in ("click", "double", "right"):
            x = self.x(float(words[1]))
            if self.case["rules"]["rtl"]:
                x = self.from_the_right(float(words[1]))
            if words[0] == "right":
                self.asked = bool(box.at("move", x, 16).at("right", x, 16).menu)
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
        elif words[0] == "held" or words[1:2] == ["drag"] and words[0] != "beside":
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
        elif what == "SelectAll":
            box("select", 0, len(box.text.encode()))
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
                self.same = True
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
        if self.grows:
            box("place", self.case["size"][0], 0, 100)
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
            replay.real, late, heard, before = case["steps"][0], False, set(), case["steps"][0]
            for number, step in enumerate(case["steps"][1:], 1):
                texts, selections = box.texts, box.selections
                replay.step(step["what"])
                if (case["name"], number) in ASIDE:
                    replay.select(step["at"], step["length"])
                    replay.real, late, heard, before = step, False, set(), step
                    continue
                want = (ours(step["text"]), step["at"], step["length"], step["undo"], step["redo"])
                if step["what"].startswith("menu "):
                    entries = [entry.split(" [")[0] for entry in step["more"]["primary"] + step["more"]["secondary"]]
                    if replay.menu != entries:
                        wrong.append(f"{number} {step['what']!r}: {replay.menu} instead of {entries}")
                if step["what"].startswith("choose ") and replay.told != step["more"]:
                    wrong.append(f"{number} {step['what']!r}: {replay.told} instead of {step['more']}")
                if step["what"].startswith("right ") and replay.asked != step["more"]["open"]:
                    wrong.append(f"{number} {step['what']!r}: menu {replay.asked}, there {step['more']}")
                heard |= {name for name, more in (("text", box.texts > texts), ("selection", box.selections > selections)) if more}
                there = (there if late else set()) | set(step["events"])
                if replay.same and late:
                    there.discard("text")
                    replay.same = False
                # What the program itself does, a real TextBox tells after the program is done: with the next step of the recording.
                same = all(step[key] == before[key] for key in ("text", "at", "length"))
                late = not (same or step["events"]) or "changing" in step["events"] and "text" not in step["events"] or step["what"].startswith(("select ", "Text = ", "SelectedText = ", "SelectAll", "ClearUndo", "choose "))
                if not late:
                    stayed = all(step[key] == before[key] for key in ("at", "length"))
                    if stayed and step["what"] in ("Ctrl+Z", "Ctrl+Y"):  # a step back of several parts may have moved in between
                        heard, there = heard - {"selection"}, there - {"selection"}
                    if heard != there & {"text", "selection"} and (heard or not same):  # it tells now and then of what stayed
                        wrong.append(f"{number} {step['what']!r}: told of {sorted(heard)}, there {sorted(there)}")
                    heard, before = set(), step
                if step["off"] and abs(box.across - step["off"][0]) > 8 * max(1, step["text"].count("日")):  # two fonts, of which one has wider signs
                    wrong.append(f"{number} {step['what']!r}: scrolled across to {box.across} instead of {step['off'][0]}")
                if step["off"] and abs(box.down - step["off"][1]) > 1:
                    wrong.append(f"{number} {step['what']!r}: scrolled down to {box.down} instead of {step['off'][1]}")
                if replay.state() != want:
                    wrong.append(f"{number} {step['what']!r}: {replay.state()} instead of {want}")
                    if replay.state()[0] == want[0]:
                        replay.select(step["at"], step["length"])  # so that the steps after it say something of their own
                replay.real = step
            return wrong

    def test_it_does_what_the_real_one_did(self):
        self.assertEqual(NAMES.split(), list(self.cases))  # none is left out of the recording
        steps = 0
        for name, case in self.cases.items():
            if BY_WINDOWS.match(name) or name == "told":
                continue
            with self.subTest(case=name):
                self.assertEqual(self.play(case), [])
                steps += len(case["steps"]) - 1
        self.assertGreater(steps, 700)

    def test_a_client_of_automation_gets_what_the_real_one_gave(self):
        """The element, its value and its selection, and every refusal: the peer answers for the case that the recorder played through UI Automation."""
        case = self.cases["told"]
        steps = {step["what"]: step for step in case["steps"]}
        self.assertEqual(len(steps), len(case["steps"]))
        with Box(self.exe) as box:
            replay = Replay(box, case)
            replay.step("select 6 4")
            there, seen = steps["element"]["more"], box("labels", 1, 0, 0).peer()
            self.assertEqual((there["type"], there["enabled"]), ("ControlType.Edit", True))
            self.assertEqual((seen["is_edit"], seen["on"], bool(seen["name"])), (True, True, bool(there["name"])))
            self.assertLessEqual({"TextPatternIdentifiers.Pattern", "ValuePatternIdentifiers.Pattern"}, set(there["patterns"]))
            self.assertEqual({"value": seen["value"], "read_only": seen["fixed"]}, steps["value"]["more"])
            self.assertEqual([seen["value"].encode()[slice(*seen["chosen"])].decode()], steps["ranges"]["more"]["selected"])

            step = steps["select a range"]
            self.assertEqual(box.peer(2, step["at"], step["at"] + step["length"])["result"], 0)
            box("time", 16)
            self.assertEqual(replay.state()[1:3], (step["at"], step["length"]))

            def stands(step, seen, refused):
                self.assertEqual((seen["result"] != 0, bool(step["error"]) or isinstance(step["more"], list)), (refused, refused), step["what"])
                box("time", 16)
                self.assertEqual(replay.state(), (ours(step["text"]), step["at"], step["length"], step["undo"], step["redo"]), step["what"])

            stands(steps["set"], box.peer(1, text=steps["set"]["text"]), False)
            box.key("Z", CTRL)
            stands(steps["Ctrl+Z"], {"result": 0}, False)
            stands(steps["set too long"], box.peer(1, text="x" * 250), True)
            box("read_only", 1)
            stands(steps["set read-only"], box.peer(1, text="no"), True)
            box("read_only", 0)("on", 0)
            stands(steps["set off"], box.peer(1, text="no"), True)


if __name__ == "__main__":
    unittest.main()
