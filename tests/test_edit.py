"""ui/edit.c against reference/text_trace.json, what a real WinUI TextBox did with the same keys, clipboard and calls."""
import json
import os
import pathlib
import random
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAME, CHANGED, REFUSED, NO_MEMORY = range(4)
PASTED = "clip board"  # what stood on the clipboard for the Ctrl+V of the three long runs


def ours(text):
    """A real TextBox ends a line with a carriage return, ours with a line feed."""
    return text.replace("\r", "\n")


def units(text):
    return len(text.encode("utf-16-le")) // 2


class Edit:
    def __init__(self, exe):
        self.pipe = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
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
        elif keys[-1] in ("Left", "Right", "Up", "Down", "Home", "End", "A", "Tab"):
            self.say("move", self.bytes_at(after["at"]), self.bytes_at(after["at"] + after["length"]))
        else:
            raise AssertionError(what)


class EditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = pathlib.Path(folder.name) / ("driver.exe" if os.name == "nt" else "driver")
        portable = json.loads((ROOT / "ui/sources.json").read_text(encoding="utf-8"))["portable"]
        sources = ["tests/fixtures/edit_driver.c", *(f"ui/{name}" for name in portable), "parts/unicode/unicode.c", "parts/unicode/unicode_data.c"]
        checked = [] if os.name == "nt" else ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        done = subprocess.run([cc, "-std=c11", "-g", "-Wall", "-Wextra", *checked, "-I", ROOT / "ui", "-I", ROOT / "parts/unicode",
                               *(ROOT / source for source in sources), "-o", cls.exe], capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, done.stderr
        cls.cases = json.loads((ROOT / "reference/text_trace.json").read_text(encoding="utf-8"))["cases"]

    def test_it_edits_as_the_real_one(self):
        """Text, selection and what Ctrl+Z and Ctrl+Y could do, after each of its steps."""
        steps = 0
        for case in self.cases:
            if case["name"].startswith(("words_", "clusters_")):
                continue
            with self.subTest(case=case["name"]), Edit(self.exe) as edit:
                for word, value in case.get("set", {}).items():
                    edit.say(word, value)
                start = case["steps"][0]
                edit.say("set", text=start["text"])
                edit.say("select", edit.bytes_at(start["at"]), edit.bytes_at(start["at"] + start["length"]))
                for number, step in enumerate(case["steps"][1:], 1):
                    edit.step(step["what"], step)
                    # A real one leaves the caret before what it pasted when it changed the case. Ours goes behind it, as after each paste.
                    at = step.get("ours_at", step["at"])
                    self.assertEqual(edit.state(), (ours(step["text"]), at, step["length"], step["undo"], step["redo"]), f"{number}: {step['what']!r}")
                    steps += 1
        self.assertGreater(steps, 700)

    def test_words_and_characters(self):
        """Where Ctrl with an arrow and an arrow alone stop, and what Delete and Backspace take, in many scripts and among signs."""
        # Windows looks Thai words up in a dictionary, parts Hangul by the syllable or its letters and a flag into its letters,
        # and keeps a euro sign with its number. Ours goes by the characters and words of Unicode.
        otherwise = {"words_3": ({27, 28, 30}, {33, 34}), "words_6": ({38}, set()), "clusters": (set(), {15, 27, 28})}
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
        for word, a, text in (("type", 0, "x"), ("paste", 0, "p" * 900), ("put", 0, "q" * 900), ("set", 0, "s" * 900), ("back", 1, ""), ("delete", 0, "")):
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
