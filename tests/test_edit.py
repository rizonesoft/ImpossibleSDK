"""ui/edit.c against reference/edit_trace.json, what a real WinUI TextBox did with the same keys, clipboard and calls."""
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built

SAME, CHANGED, REFUSED, NO_MEMORY, BROKEN = range(5)
PASTED = "clip board"  # what stood on the clipboard for the Ctrl+V of the three long runs


def ours(text):
    """A real TextBox ends a line with a carriage return, ours with a line feed."""
    return text.replace("\r", "\n")


def units(text):
    return len(text.encode("utf-16-le")) // 2


class Model:
    """What ui/edit.c is, in plain words: each step holds the whole text before and after it. Positions are characters."""

    def __init__(self, most, casing, many, picky):
        self.most, self.casing, self.many, self.picky, self.read_only = most, casing, many, picky, False
        self.text, self.anchor, self.active, self.steps, self.done, self.open, self.last = "", 0, 0, [], 0, False, ""

    def bytes_at(self, at, before=False):
        return len((self.last if before else self.text)[:at].encode())

    def state(self):
        return self.text, self.bytes_at(self.anchor), self.bytes_at(self.active), self.done > 0, self.done < len(self.steps)

    def arrived(self, text, casing, room=1 << 40):
        if not self.many:
            text = text.replace("\r", "\n").split("\n")[0]
        text = text.replace("\r\r\n", "").replace("\r\n", "\n").replace("\r", "\n")  # the first is where an editor only broke a long line
        text = "".join([str, str.upper, str.lower][casing](one) for one in text)
        while units(text) > room:
            text = text[:-1]
        return text

    def change(self, start, end, text, join, anchor, active, dropped=False):
        if start == end and not text:
            return SAME
        whole = self.text[:start] + text + self.text[end:]
        if self.picky and any(one in "0123456789" for one in whole):
            if not dropped:  # what is typed and pasted was in the text, and its going takes the steps along
                self.steps, self.done, self.open = [], 0, False
            return REFUSED
        del self.steps[self.done:]
        if not (join and self.open and self.steps):
            self.steps = self.steps[-99:] + [{"before": self.text, "chosen": (anchor, active)}]
        self.text, self.anchor, self.active = whole, start + len(text), start + len(text)
        self.steps[-1].update(after=whole, at=self.active)
        self.done, self.open = len(self.steps), join
        return CHANGED

    def bring(self, a, b, text, join, dropped=False):
        if self.read_only:
            return SAME
        start, end = sorted((a, b))
        if end > start and self.text[end - 1] == "\n" and text not in ("\n", "\r"):
            end -= 1
        room = max(0, self.most - units(self.text) + units(self.text[start:end])) if self.most else 1 << 40
        came, plain = self.arrived(text, self.casing, room), self.arrived(text, 0, room)
        if not came and (join or start == end):
            return SAME
        done = self.change(start, end, came, join, *((a, b) if join else (start, end)), dropped)
        if done == CHANGED and not join and came != plain:
            self.anchor = self.active = start
        return done

    def type(self, text):
        return self.bring(self.anchor, self.active, text, True)

    def paste(self, text):
        return self.bring(self.anchor, self.active, text, False)

    def drop(self, at, _, text):
        self.last = self.text
        chosen = self.anchor, self.active
        done = self.bring(at, at, text, False, True)
        if done == CHANGED:
            self.steps[-1]["chosen"] = chosen
            self.anchor, self.active = at, self.steps[-1]["at"]
        return done

    def put(self, text):
        start, end = sorted((self.anchor, self.active))
        done = self.change(start, end, self.arrived(text, 0), False, self.anchor, self.active)
        if done == CHANGED:
            self.anchor = start
        return done

    def set(self, text):
        if text == self.text:
            return SAME
        done = self.change(0, len(self.text), self.arrived(text, 0), False, 0, 0)
        if done != REFUSED:
            self.steps, self.done, self.open, self.anchor, self.active = [], 0, False, 0, 0
        return done

    def back(self, word, to):
        return self.erase(to if word else self.active - 1, self.active, not word, self.active, self.active)

    def delete(self, word, to):
        to = to if word else self.active + 1
        if self.active == len(self.text) and self.anchor == self.active:
            self.open = self.open and self.read_only
        return self.erase(self.active, min(to, len(self.text)), False, self.active, to if word else self.active)

    def erase(self, start, end, join, anchor, active):
        if self.read_only:
            return SAME
        if self.anchor != self.active:
            start, end = sorted((self.anchor, self.active))
            return self.change(start, end, "", False, self.anchor, self.active)
        return self.change(start, end, "", join, anchor, active) if start >= 0 else SAME

    def undo(self):
        if self.read_only or not self.done:
            return SAME
        self.done -= 1
        self.text, (self.anchor, self.active), self.open = self.steps[self.done]["before"], self.steps[self.done]["chosen"], False
        return CHANGED

    def redo(self):
        if self.read_only or self.done == len(self.steps):
            return SAME
        step = self.steps[self.done]
        self.done += 1
        self.text, self.anchor, self.active, self.open = step["after"], step["at"], step["at"], False
        return CHANGED

    def select(self, a, b):
        self.anchor, self.active = a, b
        return SAME

    def move(self, a, b):
        self.open = False
        return self.select(a, b)


class Edit:
    def __init__(self, exe):
        self.pipe = private_desktop.popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.text, self.anchor, self.active, self.undo, self.redo = "", 0, 0, False, False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.pipe.stdin.close()
        code = self.pipe.wait(20)
        self.pipe.stdout.close()
        assert code == 0, f"the driver ended with {code}"  # 2: memory was not given back

    def say(self, word, a=0, b=0, text=""):
        self.pipe.stdin.write(f"{word} {int(a)} {int(b)} {text.encode('utf-8', 'surrogatepass').hex()}\n")
        self.pipe.stdin.flush()
        done, anchor, active, undo, redo, *text = self.pipe.stdout.readline().rstrip("\n").split(" ")
        self.raw = bytes.fromhex(text[0])
        self.text = self.raw.decode()
        self.anchor, self.active = int(anchor), int(active)
        self.undo, self.redo = undo == "1", redo == "1"
        return int(done)

    def type(self, text):
        for c in text:
            self.say("type", text=c)

    def bytes_at(self, unit):
        return len(self.text.encode("utf-16-le")[:2 * unit].decode("utf-16-le").encode())

    def state(self):
        start, end = sorted((self.anchor, self.active))
        at = units(self.raw[:start].decode())
        return self.text, at, units(self.raw[:end].decode()) - at, self.undo, self.redo

    def step(self, what, after):
        """Do what the recorder did. A key that only moves goes where it went there: which place that is belongs to the control."""
        word, _, rest = what.partition(" ")
        keys = what.split("+")
        if word == "type":
            self.type(rest)
        elif word == "select":
            at, length = map(int, rest.split())
            self.say("select", self.bytes_at(at), self.bytes_at(at + length))
        elif word == "paste" or what == "Ctrl+V":
            self.say("paste", text=rest or PASTED)
        elif what.startswith("Text = "):
            text = what[7:] if "\n" in what else ours(what[7:])
            if self.say("set", text=text) == SAME and what[7:] != after["text"]:
                # The same text to us and another one to a real TextBox, whose own line end is a carriage return.
                self.say("forget")
                self.say("select")
        elif what.startswith("SelectedText = "):
            self.say("put", text=what[15:])
        elif what == "ClearUndoRedoHistory":
            self.say("forget")
        elif keys[-1] in ("Back", "Delete"):
            self.say(keys[-1].lower(), keys[0] == "Ctrl")
        elif what == "Ctrl+X":
            if self.anchor != self.active:
                self.say("back")
        elif keys[-1] == "Enter":
            self.say("type", text="\n")
        elif what in ("Ctrl+Z", "Ctrl+Y"):
            self.say("undo" if what == "Ctrl+Z" else "redo")
        elif what == "SelectAll" or keys[-1] in ("Left", "Right", "Up", "Down", "Home", "End", "A", "Tab"):
            self.say("move", self.bytes_at(after["at"]), self.bytes_at(after["at"] + after["length"]))
        else:
            raise AssertionError(what)


class EditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        checked = [] if os.name == "nt" else ["-g", "-fsanitize=address"]
        cls.exe = built("edit_driver", folder.name, flags=checked)
        cls.cases = json.loads((ROOT / "reference/edit_trace.json").read_text(encoding="utf-8"))["cases"]

    def test_it_edits_as_the_real_one(self):
        """Text, selection and what Ctrl+Z and Ctrl+Y could do, after each of its steps."""
        steps = 0
        for case in self.cases:
            if not case["name"].startswith(("undo_", "most_", "case_", "ends_", "edits_")):
                continue  # what belongs to the control plays in tests/test_edit_trace.py
            with self.subTest(case=case["name"]), Edit(self.exe) as edit:
                edit.say("most", case["rules"]["most"])
                edit.say("case", {0: 0, 1: 2, 2: 1}[case["rules"]["casing"]])
                edit.say("many", case["rules"]["many"])
                start = case["steps"][0]
                edit.say("set", text=start["text"])
                edit.say("select", edit.bytes_at(start["at"]), edit.bytes_at(start["at"] + start["length"]))
                for number, step in enumerate(case["steps"][1:], 1):
                    edit.step(step["what"], step)
                    self.assertEqual(edit.state(), (ours(step["text"]), step["at"], step["length"], step["undo"], step["redo"]), f"{number}: {step['what']!r}")
                    steps += 1
        self.assertGreater(steps, 700)

    def test_words_and_characters(self):
        """Where Ctrl with an arrow and an arrow alone stop, and what Delete and Backspace take, in many scripts and among signs."""
        # Windows looks Thai words up in a dictionary (D01 T02 §13), and parts a flag, and a syllable of Hangul that is written as its
        # letters, into the letters (D01 T02 §14).
        otherwise = {"words_3": ({27, 28, 30}, set()), "clusters": (set(), {15, 27, 28})}
        for case in self.cases:
            kind, _, way = case["name"].partition("_")
            if kind not in ("words", "clusters"):
                continue
            text, seen = case["steps"][0]["text"], case["steps"][1:]
            with self.subTest(case=case["name"]), Edit(self.exe) as edit:
                edit.say("set", text=text)
                if way in ("Delete", "Back"):
                    edit.say("move", *(2 * [len(edit.raw) if way == "Back" else 0]))
                    ours, real = [], []
                    while edit.text:
                        edit.say(way.lower())
                        ours.append(edit.text)
                    for step in seen:
                        if not real or real[-1] != step["text"]:
                            real.append(step["text"])
                    real = real[real[0] == text:]
                    if way == "Delete":
                        real = [left for left in real if units(text) - units(left) not in otherwise["clusters"][1]]
                    self.assertEqual(ours, real)
                    continue
                back = "back" in way or way == "Left"
                end = len(edit.raw)
                at, ours = end if back else 0, set()
                while at != (0 if back else end):
                    ahead = edit.say(("prev" if back else "next") + ("_word" if kind == "words" else ""), at)
                    self.assertTrue(0 <= ahead < at if back else at < ahead <= end)
                    at = ahead
                    ours.add(units(edit.raw[:at].decode()))
                real = {step["at"] for step in seen if not step["length"]} - {units(text) if back else 0}
                more, less = otherwise.get(f"words_{way[-1]}" if kind == "words" else kind, (set(), set()))
                self.assertEqual((ours - real, real - ours), (more, less))

    def test_every_step_comes_back(self):
        """Thousands of edits by chance, then all undone and all done again, one step at a time."""
        chance = random.Random(3)
        for turn in range(6):
            with self.subTest(turn=turn), Edit(self.exe) as edit:
                edit.say("many", 1)
                edit.say("most", chance.choice((0, 40, 300)))
                for _ in range(600):
                    ends = [0] + [i + 1 for i in range(len(edit.raw)) if i + 1 == len(edit.raw) or edit.raw[i + 1] & 0xC0 != 0x80] if edit.text else [0]
                    what = chance.randrange(9)
                    before = edit.state()[:3]
                    could = edit.undo, edit.redo
                    if what < 3:
                        done = edit.say(("paste", "paste", "put")[what], text="".join(chance.choice("ab c\n\r\u00e9\u4e16\U0001f600") for _ in range(chance.randrange(12))))
                    elif what < 5:
                        done = edit.say(("back", "delete")[what - 3], chance.randrange(2))
                    elif what == 5:
                        done = edit.say(chance.choice(("undo", "redo")))
                        self.assertEqual(done, SAME if could == (False, False) else done)
                        continue
                    else:
                        edit.say("move", chance.choice(ends), chance.choice(ends))
                        continue
                    self.assertEqual(done == SAME, edit.state()[0] == before[0] and done != CHANGED)
                states = []
                while edit.redo:
                    edit.say("redo")
                last = edit.text
                while edit.undo:
                    states.append(edit.text)
                    self.assertEqual(edit.say("undo"), CHANGED)
                self.assertLessEqual(len(states), 100)
                while edit.redo:
                    edit.say("redo")
                    self.assertEqual(edit.text, states.pop())
                self.assertEqual((edit.text, states), (last, []))

    def test_a_hundred_thousand_edits_agree_with_a_plain_model(self):
        """Text, choice and history after each of them. The model keeps the whole text of each step; only where a word ends is asked of the kit."""
        chance, edits = random.Random(9), 0
        letters = "ab c\t.\n\r\u00e9\u0416\u4e16\U0001f600"
        while edits < 100_000:
            with Edit(self.exe) as edit:
                model = Model(chance.choice((0, 0, 30, 80)), chance.choice((0, 0, 1, 2)), chance.random() < .8, chance.random() < .2)
                edit.say("most", model.most), edit.say("case", model.casing), edit.say("many", model.many), edit.say("no_digit", model.picky)
                for _ in range(4000):
                    edits += 1
                    what = chance.choices(("type", "paste", "put", "set", "back", "delete", "undo", "redo", "move", "select", "drop", "read_only"), (40, 6, 3, .3, 14, 6, 9, 7, 10, 3, 3, .2))[0]
                    a, b = chance.randrange(len(model.text) + 1), chance.randrange(len(model.text) + 1)
                    if chance.random() < .6:
                        b = a
                    word, was = chance.random() < .2, model.state()
                    text = "".join(chance.choice(letters) for _ in range(1 if what == "type" else chance.randrange(9))) + ("7" if chance.random() < .03 else "")
                    text = text[-1:] if what == "type" else text
                    if what in ("back", "delete"):
                        ahead = 0
                        if word:
                            ahead = len(edit.raw[:edit.say("prev_word" if what == "back" else "next_word", edit.active)].decode())
                        want, done = getattr(model, what)(word, ahead), edit.say(what, word)
                    elif what in ("move", "select", "drop"):
                        want = getattr(model, what)(a, b, text) if what == "drop" else getattr(model, what)(a, b)
                        done = edit.say(what, model.bytes_at(a, before=what == "drop"), model.bytes_at(b, before=what == "drop"), text if what == "drop" else "")
                    elif what == "read_only":
                        model.read_only = not model.read_only
                        want, done = SAME, edit.say("read_only", model.read_only)
                    elif what in ("undo", "redo"):
                        want, done = getattr(model, what)(), edit.say(what)
                    else:
                        want, done = getattr(model, what)(text), edit.say(what, text=text)
                    self.assertEqual((done, edit.text, edit.anchor, edit.active, edit.undo, edit.redo), (want, *model.state()), (edits, what, a, b, word, text, was))

    def test_two_hundred_edits_go_back_and_forth(self):
        with Edit(self.exe) as edit:
            states, chance = [], random.Random(2)
            edit.say("many", 1)
            for number in range(200):
                at = edit.bytes_at(chance.randrange(units(edit.text) + 1))
                edit.say("move", at, at)
                states.append((edit.text, edit.anchor))
                edit.say(*(("paste", 0, 0, "a\u4e16 b") if number % 3 or not at else ("back",)))
            last = edit.text, edit.anchor
            for _ in range(3):
                for state in reversed(states[-100:]):
                    self.assertEqual((edit.say("undo"), edit.text, edit.anchor), (CHANGED, *state))
                self.assertFalse(edit.undo)
                for state in states[-99:]:
                    self.assertEqual((edit.say("redo"), edit.text), (CHANGED, state[0]))
                self.assertEqual((edit.say("redo"), edit.text, edit.anchor), (CHANGED, *last))

    def test_the_history_takes_what_was_typed_and_no_more(self):
        """In a text of 1 MiB, 100 steps take what they typed and erased and 64 KiB; and what is forgotten is given back."""
        def size():
            edit.pipe.stdin.write("size\n")
            edit.pipe.stdin.flush()
            return int(edit.pipe.stdout.readline().split()[0])
        with Edit(self.exe) as edit:
            edit.say("brief", 1)  # not the text after each step: it is long
            edit.say("long", 1 << 20, 2)
            self.assertLess(size(), 1 << 16)
            for number in range(100):
                edit.say("paste", text="p" * 50)
                edit.say("move", number * 7000, number * 7000)
            self.assertLess(size(), 5000 + (1 << 16))
            for number in range(150):  # each of one step: letters, typed and erased again, and letters that were there before
                edit.say("move", 5000, 5000)
                edit.type("abc")
                for _ in range(6):
                    edit.say("back")
            self.assertLess(size(), 1000 + (1 << 16))
            edit.say("select", 0, 900_000)
            edit.say("delete")
            self.assertGreater(size(), 900_000)
            self.assertLess(size(), 900_000 + (1 << 16))
            for number in range(100):
                edit.say("move", number, number)
                edit.type("x")
            self.assertLess(size(), 1000 + (1 << 16))
            edit.say("undo")
            self.assertEqual(edit.say("redo"), CHANGED)

    def test_typing_erasing_and_typing_over_come_back_as_one_step(self):
        with Edit(self.exe) as edit:
            edit.say("set", text="one two")
            edit.say("move", 3, 3)
            for what in ("x", "y", "", "", "", "", "Z", "\u00e9"):
                edit.say("type", text=what) if what else edit.say("back")
            self.assertEqual((edit.text, edit.active), ("oZ\u00e9 two", 4))
            self.assertEqual((edit.say("undo"), edit.text, edit.active, edit.undo), (CHANGED, "one two", 3, False))
            self.assertEqual((edit.say("redo"), edit.text, edit.active), (CHANGED, "oZ\u00e9 two", 4))

    def test_what_is_no_text_or_too_long_changes_nothing(self):
        most = 16 << 20
        with Edit(self.exe) as edit:
            edit.type("ab")
            before = edit.state()
            for word in ("type", "paste", "put", "set", "drop"):
                for bad in ("ff", "61c3", "eda080", "f8888080", "c080"):
                    edit.pipe.stdin.write(f"{word} 0 0 {bad}\n")
                    edit.pipe.stdin.flush()
                    self.assertEqual(int(edit.pipe.stdout.readline().split(" ")[0]), BROKEN, (word, bad))
                self.assertEqual((edit.say("no_digit"), edit.state()), (SAME, before), word)
            for way in (0, 1, 2):
                self.assertEqual((edit.say("long", most + 1, way), edit.state()), (NO_MEMORY, before), way)
            for way in (0, 1):
                self.assertEqual((edit.say("long", most - 1, way), edit.state()), (NO_MEMORY, before), way)
            self.assertEqual((edit.say("paste", text="c\0d"), edit.text), (CHANGED, "abc"))  # a real TextBox ends a text at a NUL
            for _ in range(12):  # a piece of the text itself, while the text finds a larger place
                was = edit.text
                edit.say("move", 0, 0)
                self.assertEqual((edit.say("again", 1, len(was) - 1), edit.text), (CHANGED, was[1:] + was))
        with Edit(self.exe) as edit:
            edit.say("set", text="ab")
            edit.say("case", 1)
            for _ in range(8):  # one that comes in in another case is looked at before the text moves
                was = edit.text
                edit.say("move", 0, 0)
                self.assertEqual((edit.say("paste_own", 0, len(was)), edit.text), (CHANGED, was.upper() + was))
                self.assertEqual(edit.active, 0)

    def test_a_refused_drop_leaves_the_steps(self):
        with Edit(self.exe) as edit:
            edit.type("ab")
            edit.say("undo")
            edit.type("cd")
            edit.say("no_digit", 1)
            was = edit.state()
            self.assertTrue(was[3])
            self.assertEqual((edit.say("drop", 1, text="7"), edit.state()), (REFUSED, was))
            self.assertEqual((edit.say("type", text="7"), edit.state()), (REFUSED, (*was[:3], False, False)))

    def test_a_step_back_or_on_asks_the_rule(self):
        """The rule may be another one than when the step was made: one that it refuses leaves the text and forgets the steps, as any other edit."""
        for back in (True, False):
            for refuses in (False, True):
                with self.subTest(back=back, refuses=refuses), Edit(self.exe) as edit:
                    edit.say("set", text="7" if back and refuses else "ab")
                    edit.say("select", 0, len(edit.text))
                    edit.type("8" if refuses and not back else "cde")
                    if not back:
                        edit.say("undo")
                    was = edit.state()
                    edit.say("no_digit", 1)
                    edit.say("fail", 1)
                    self.assertEqual((edit.say("undo" if back else "redo"), edit.state()), (NO_MEMORY, was))
                    edit.say("fail")
                    done = edit.say("undo" if back else "redo")
                    if refuses:
                        self.assertEqual((done, edit.state()), (REFUSED, (*was[:3], False, False)))
                    else:
                        self.assertEqual((done, edit.text, edit.state()[3:]), (CHANGED, "ab" if back else "cde", (not back, back)))

    def test_the_oldest_step_goes(self):
        with Edit(self.exe) as edit:
            for number in range(130):
                edit.say("paste", text=chr(97 + number % 26))
            for _ in range(100):
                self.assertEqual(edit.say("undo"), CHANGED)
            self.assertEqual((edit.say("undo"), len(edit.text)), (SAME, 30))
            for _ in range(100):
                self.assertEqual(edit.say("redo"), CHANGED)
            self.assertEqual((edit.say("redo"), len(edit.text)), (SAME, 130))

    def test_without_memory_nothing_changes(self):
        """Each allocation of an edit fails once."""
        for word, a, text in (("type", 0, "x"), ("paste", 0, "p" * 900), ("put", 0, "q" * 900), ("set", 0, "s" * 900), ("back", 1, ""), ("delete", 0, ""), ("drop", 0, "d" * 900)):
            with self.subTest(word=word), Edit(self.exe) as edit:
                edit.say("set", text="alpha beta gamma")
                edit.say("no_digit", 1)
                edit.say("select", 6, 10)
                before, failed = edit.state(), 0
                while True:
                    edit.say("fail", failed + 1)
                    done = edit.say(word, a, 0, text)
                    if done != NO_MEMORY:
                        break
                    self.assertEqual(edit.state(), before)
                    failed += 1
                self.assertEqual(done, CHANGED)
                self.assertGreater(failed, 0)
                edit.say("fail")

    def test_a_position_inside_a_character(self):
        with Edit(self.exe) as edit:
            edit.say("set", text="a\u4e16\U0001f600b")
            for asked, given in ((1, 1), (2, 1), (3, 1), (4, 4), (7, 4), (8, 8), (9, 9), (4000000000, 9)):
                edit.say("move", asked, asked)
                self.assertEqual((edit.anchor, edit.active), (given, given))


if __name__ == "__main__":
    unittest.main()
