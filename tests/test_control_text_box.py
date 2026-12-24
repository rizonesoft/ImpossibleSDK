"""ui/controls/text_box.c on the kit's engine: what the keys, the mouse, a finger, an input method and a screen reader do to it."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from native_fixture import built

SHIFT, CTRL, ALT = 1, 2, 4
KEYS = {"Back": 8, "Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "PageUp": 33, "PageDown": 34, "End": 35, "Home": 36,
        "Left": 37, "Up": 38, "Right": 39, "Down": 40, "Insert": 45, "Delete": 46}
WORDS = "one two three four"
LINES = "\n".join(f"line {n}" for n in range(40))
LEFT, TOP = 40, 40  # where the box stands in its window
INSIDE = 11         # from its edge to its text


def hexed(text):
    return text.encode("utf-8", "surrogatepass").hex() if isinstance(text, str) else bytes(text).hex()


class Box:
    """One box in tests/fixtures/text_box.c. After each command it holds what the box holds; selections are bytes."""

    def __init__(self, exe, *more):
        self.pipe = subprocess.Popen([str(exe), str(ROOT / "fonts" / "selawk.ttf"), *map(str, more)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self("new")

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        self.pipe.stdin.close()
        code = self.pipe.wait(60)
        self.pipe.stdout.close()
        if kind is None and code:
            raise AssertionError(f"the driver ended with {code}")  # 2: memory was not given back

    def ask(self, word, a=0, b=0, c=0, text=""):
        try:
            self.pipe.stdin.write(f"{word} {int(a)} {int(b)} {int(c)} {hexed(text)}\n")
            self.pipe.stdin.flush()
            line = self.pipe.stdout.readline()
        except BrokenPipeError:
            line = ""
        if not line:
            raise AssertionError(f"the driver ended with {self.pipe.wait(60)} at {word} {a} {b} {c}")
        return line.rstrip("\n")

    def __call__(self, word, a=0, b=0, c=0, text=""):
        found = self.ask(word, a, b, c, text).split(" ")
        if found[0] == "gone":
            self.left = int(found[1])
            return self
        whole = list(map(int, found[:9]))
        self.done, self.paint, self.anchor, self.active, self.undo, self.redo, self.texts, self.selections, self.menu = whole
        self.x, self.top, self.bottom, self.across, self.down, self.shown = map(float, found[9:15])
        self.clear, self.text = found[15] == "1", bytes.fromhex(found[16]).decode()
        return self

    def key(self, name, mods=0):
        """A key as Windows sends it: what the box does not take comes back as a character."""
        self("key", KEYS.get(name) or ord(name), mods)
        if not self.done and len(name) == 1 and not mods & (CTRL | ALT):
            self("char", ord(name if mods else name.lower()))
        return self

    def type(self, text):
        for one in text:
            self("char", ord(one))
        return self

    def at(self, word, x, y, mods=0):
        return self(word, round((LEFT + x) * 64), round((TOP + y) * 64), mods)

    def click(self, x, y=16, times=1, finger=""):
        for _ in range(times):
            if not finger:
                self.at("move", x, y)
            self.at(finger + "down", x, y)
            self("time", 48)
            self.at(finger + "up", x, y)
            self("time", 48)
        return self

    @property
    def chosen(self):
        start, end = sorted((self.anchor, self.active))
        return self.text.encode()[start:end].decode()

    def x_of(self, at):
        """Where a caret at this byte would stand, from the box's left edge; the selection stays what it is."""
        was = self.anchor, self.active
        x = self("select", at, at).x - LEFT
        self("select", *was)
        return x

    def peer(self, what=0, a=0, b=0, text=""):
        result, edit, patterns, on, fixed, start, end, rest = self.ask("peer", what, a, b, text).split(" ", 7)
        name, heard, value = rest[1:].split("] [", 1)[0], rest.split("] [", 1)[1].split("] ")[0], rest.rsplit(" ", 1)[1]
        return {"result": int(result), "is_edit": edit == patterns == "1", "on": on == "1", "fixed": fixed == "1",
                "chosen": (int(start), int(end)), "name": name, "heard": heard, "value": bytes.fromhex(value).decode()}


class TestControlTextBox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("text_box", folder.name)

    def box(self, text="", width=420, height=0, lines=None):
        box = Box(self.exe)
        if lines is not None:
            box("lines", 1, lines)
        if text:
            box("set", text=text)
        return box("place", width, height, 100)

    def test_a_click_a_double_click_and_a_drag(self):
        with self.box(WORDS) as box:
            box.click(box.x_of(5))
            self.assertEqual((box.anchor, box.active), (5, 5))
            box("time", 700)
            box.click(box.x_of(5), times=2)
            self.assertEqual(box.chosen, "two ")
            box("time", 700)
            box.click(box.x_of(5), times=3)
            self.assertEqual(box.chosen, WORDS)
            box("time", 700)
            start, end = box.x_of(2), box.x_of(9)
            box.at("move", start, 16).at("down", start, 16)
            box.at("move", end, 16)
            self.assertEqual((box.anchor, box.active), (2, 9))
            box.at("move", start - 5, 200)  # beyond the box it follows still
            self.assertLess(box.active, 3)
            box.at("up", end, 16)
            box.at("move", end, 16)
            self.assertLess(box.active, 3)
            box("time", 700)
            box.at("down", end, 16, SHIFT)
            self.assertEqual((box.anchor, box.active), (2, 9))
            box.at("up", end, 16)

    def test_a_drag_by_words(self):
        with self.box(WORDS) as box:
            x, further, back = box.x_of(5), box.x_of(9), box.x_of(1)
            box.click(x)
            box.at("down", x, 16).at("move", further, 16)
            self.assertEqual(box.chosen, "two three ")
            box.at("move", back, 16)
            self.assertEqual((box.chosen, box.active), ("one two ", 0))
            box.at("cancel", back, 16)
            box.at("move", further, 16)
            self.assertEqual(box.active, 0)

    def test_a_drag_beyond_the_edge_scrolls(self):
        with self.box(WORDS * 8, 120) as box:
            box.at("move", 20, 16).at("down", 20, 16)
            box.at("move", 400, 16)
            before = box.across
            box("time", 600)
            self.assertGreater(box.across, before)
            box.at("up", 400, 16)
            stood = box.across
            box("time", 600)
            self.assertAlmostEqual(box.across, stood, delta=60)  # it stops with the button

    def test_the_button_that_clears(self):
        with self.box(WORDS) as box:
            self.assertTrue(box.clear)
            box.click(420 - 16)
            self.assertEqual((box.text, box.clear), ("", False))
            box.key("Z", CTRL)
            self.assertEqual(box.text, WORDS)
            box.at("move", 404, 16).at("down", 404, 16).at("move", 100, 16)
            box.at("up", 100, 16)
            self.assertEqual(box.text, WORDS)
            self.assertFalse(box("read_only", 1).clear)
            self.assertTrue(box("read_only", 0).clear)
            self.assertFalse(box("focus", 0).clear)
            self.assertFalse(box("focus", 1)("place", 70, 0, 100).clear)

    def test_what_a_disabled_and_a_read_only_one_take(self):
        with self.box(WORDS) as box:
            box("on", 0)
            for word in ("down", "@down", "wheel"):
                self.assertEqual(box.at(word, 60, 16).done, 0, word)
            for key in ("A", "Delete", "End", "V"):
                self.assertEqual(box("key", KEYS.get(key) or ord(key), CTRL).done, 0, key)
            self.assertEqual((box.type("x").text, box.done, box.active), (WORDS, 0, 0))
            box("on", 1)("focus", 1)("read_only", 1)("clip", text="new")
            box.key("A", CTRL).key("C", CTRL)
            self.assertEqual(bytes.fromhex(box.ask("clipped")).decode(), WORDS)
            for key in ("X", "V", "Z"):
                box.key(key, CTRL)
            for key in ("Back", "Delete", "Enter"):
                box.key(key)
            self.assertEqual((box.type("x").text, box.texts), (WORDS, 1))

    def test_the_keys_that_are_for_others(self):
        """What a box has nothing to do with goes on to the window: Tab, Escape, access keys, and up and down in one line."""
        with self.box(WORDS) as box:
            for key, mods in (("Tab", 0), ("Tab", SHIFT), ("Escape", 0), ("F", ALT), ("S", CTRL), ("Enter", 0)):
                self.assertEqual(box("key", KEYS.get(key) or ord(key), mods).done, 0, key)
                self.assertEqual(box.text, WORDS)

    def test_the_clipboard(self):
        with self.box(WORDS) as box:
            box("select", 4, 7).key("X", CTRL)
            self.assertEqual((box.text, bytes.fromhex(box.ask("clipped")).decode()), ("one  three four", "two"))
            box.key("X", CTRL)  # with nothing selected the clipboard stays
            self.assertEqual(bytes.fromhex(box.ask("clipped")).decode(), "two")
            box.key("End").key("V", CTRL)
            self.assertEqual(box.text, "one  three fourtwo")
            box("clip", text="a\r\nb\tc")
            box.key("A", CTRL).key("V", CTRL)
            self.assertEqual(box.text, "a")  # one line takes the first
            box("clip", text=b"\xff\xfe").key("V", CTRL)
            self.assertEqual(box.text, "a")

    def test_the_wheel(self):
        with self.box(LINES, 200, 100, lines=0) as box:
            box("time", 500)
            self.assertEqual(box.down, 0)
            self.assertEqual(box.at("wheel", 60, 50, -120).done, 1)
            box("time", 1000)
            self.assertAlmostEqual(box.down, 48, delta=1)
            box.at("wheel", 60, 50, 120)("time", 1000)
            self.assertAlmostEqual(box.down, 0, delta=1)
            self.assertEqual(box.at("wheel", 60, 50, 120).done, 0)  # at its start it is for what is around
            box.key("End", CTRL)("time", 1000)
            self.assertAlmostEqual(box.down + box.shown, 40 * (box.bottom - box.top), delta=3)
            self.assertEqual(box.at("wheel", 60, 50, -120).done, 0)

    def test_a_finger(self):
        with self.box(WORDS) as box:
            x = box.x_of(5)
            box.at("@down", x, 16)
            self.assertEqual(box.active, 0)  # it may still become a drag
            box("time", 48).at("@up", x, 16)
            self.assertIn(box.active, (4, 5, 7))
            self.assertEqual(box.anchor, box.active)
            box("time", 700)
            box.click(x, times=2, finger="@")
            self.assertEqual(box.chosen, "two ")
            end = box.x_of(8)
            box("time", 700)
            box.at("@down", end, 40)  # the disc under the end of the selection
            for step in range(1, 9):
                box("time", 16).at("@move", end + step * 5, 40)
            self.assertEqual(box.anchor, 4)
            self.assertGreater(box.active, 10)
            box.at("@up", end + 40, 40)
            box("time", 700)("select", 0, 0)
            box.at("@down", box.x_of(16), 16)("time", 1200)
            self.assertEqual(box.chosen, "four")
            self.assertTrue(box.at("@up", box.x_of(16), 16).menu)

    def test_a_finger_scrolls(self):
        with self.box(LINES, 200, 100, lines=0) as box:
            box.at("@down", 60, 80)
            for step in range(1, 11):
                box("time", 16).at("@move", 60, 80 - 5 * step)
            self.assertGreater(box.down, 30)
            box("time", 300).at("@up", 60, 30)
            self.assertEqual((box.anchor, box.active, box.selections), (0, 0, 0))
            box("time", 1500)
            self.assertAlmostEqual(box.down, 42, delta=9)

    def test_the_states_are_of_the_compiled_template(self):
        with self.box() as box:
            there, states = box.ask("template").split(" ")
            self.assertEqual(there, "1", "IM_TEXT_BOX_TEMPLATE_KEY is no key of im_templates")
            self.assertCountEqual(states.strip(",").split(","), ["Disabled", "Normal", "PointerOver", "Focused", "ButtonVisible", "ButtonCollapsed"])

    def test_a_client_can_give_it_the_focus(self):
        with self.box() as box:
            box("focus", 0)
            self.assertEqual(box("activate").done, 1)
            self.assertEqual(box.ask("host").split()[0], "0")
            box("on", 0)
            self.assertEqual(box("activate").done, 0)

    def test_an_input_method(self):
        with self.box(WORDS) as box:
            box("select", 4, 7)
            texts = box.texts
            box("compose", 6, 0, 6, "\u306b\u307b")
            self.assertEqual((box.text, box.texts), (WORDS, texts))  # nothing of it is in the text yet
            box("compose")
            self.assertEqual((box.text, box.chosen), (WORDS, "two"))
            box("compose", 6, 0, 6, "\u306b\u307b")("commit", text="\u65e5\u672c")
            self.assertEqual((box.text, box.active), ("one \u65e5\u672c three four", 10))
            box.key("Z", CTRL)
            self.assertEqual((box.text, box.chosen), (WORDS, "two"))
            box("compose", 3, 0, 3, "\u306b").click(12)  # a click keeps what was shown
            self.assertEqual(box.text, "one \u306b three four")
            box("compose", 1, 0, 1, "x")("focus", 0)
            self.assertEqual(box.text.count("x"), 1)
            box("focus", 1)("read_only", 1)
            self.assertEqual(box("compose", 1, 0, 1, "y").done, 0)
            self.assertEqual(box("read_only", 0)("compose", 1, 0, 1, b"\xff").done, 0)

    def test_the_host_knows_what_is_wanted_and_where(self):
        """The keyboard on the screen and the window of an input method: only for a box with the focus that can be written in."""
        def told(box):
            scope, times, *caret = box.ask("host").split()
            return int(scope), int(times), tuple(map(float, caret))

        with self.box() as box:
            scope, times, caret = told(box)
            self.assertEqual((scope, caret), (0, (box.x, box.top, box.bottom)))
            box("time", 2000)
            self.assertEqual(told(box)[1], times)  # nothing moved, so nothing is said
            box.type("ab")
            self.assertEqual(told(box)[2], (box.x, box.top, box.bottom))
            self.assertGreater(box.x, caret[0])
            before = told(box)[2][0]
            box("compose", 3, 0, 3, "\u306b")
            self.assertGreater(told(box)[2][0], before)  # at the caret of what is composed
            box("compose")("scope", 2).type("c")
            self.assertEqual(told(box)[0], 2)
            for word in ("read_only", "on", "focus"):
                off = word == "read_only"
                box(word, off)
                self.assertEqual(told(box)[0], -1, word)
                box(word, not off)("focus", 1)
                self.assertEqual(told(box)[0], 2, word)
            box("end_it", 1).type("d")
            self.assertEqual(told(box)[0], -1)  # a box that is destroyed takes its wish back

    def test_the_limit_and_the_letters(self):
        with self.box() as box:
            box("most", 3).type("abcd")
            self.assertEqual(box.text, "abc")
            box("most", 0)("case", 1).type("de")
            self.assertEqual(box.text, "abcDE")
            box("case", 0)("no_digit", 1).type("f1g")
            self.assertEqual(box.text, "abcDEfg")
            box("clip", text="a1").key("V", CTRL)
            self.assertEqual(box.text, "abcDEfg")

    def test_what_a_screen_reader_gets(self):
        with self.box() as box:
            self.assertEqual(box.peer()["name"], "")
            box("labels", 1, 1, 1)
            box.type("ab")
            seen = box.peer()
            self.assertEqual({key: seen[key] for key in ("is_edit", "on", "fixed", "name", "value", "chosen")},
                             {"is_edit": True, "on": True, "fixed": False, "name": "Header", "value": "ab", "chosen": (2, 2)})
            self.assertEqual(seen["heard"].replace("p", ""), "vtsvts")
            texts = box("time", 16).texts
            seen = box.peer(1, text="one two")
            self.assertEqual((seen["result"], seen["value"]), (0, "one two"))
            self.assertEqual(seen["heard"].count("v"), 1)
            self.assertEqual(box("time", 16).texts, texts + 1)
            seen = box.peer(2, 4, 7)
            self.assertEqual((seen["result"], seen["chosen"]), (0, (4, 7)))
            self.assertEqual((box.peer(2, 4, 8)["result"] != 0, box.peer()["chosen"]), (True, (4, 7)))
            box("read_only", 1)
            seen = box.peer(1, text="no")
            self.assertEqual((seen["result"] != 0, seen["fixed"], seen["value"]), (True, True, "one two"))
            box("read_only", 0)("on", 0)
            seen = box.peer(1, text="no")
            self.assertEqual((seen["result"] != 0, seen["on"], seen["value"]), (True, False, "one two"))
            box("on", 1)("most", 3)
            self.assertNotEqual(box.peer(1, text="four")["result"], 0)
            self.assertNotEqual(box.peer(1, text=b"\xff")["result"], 0)
            self.assertEqual(box.peer(1, text="abc")["result"], 0)
            box("focus", 1).key("End").type("d")
            self.assertIn("n", box.peer()["heard"])  # it is told why nothing came
            box("lines", 1, 0)("most", 0)
            self.assertEqual(box.peer(1, text="a\nb")["value"], "a\rb")

    def test_from_right_to_left(self):
        with self.box("abc") as box:
            box("rtl", 1)("place", 420, 0, 100)
            self.assertGreater(box.x, LEFT + 300)
            first = box.x
            box.key("End")
            self.assertGreater(first + 60, box.x)
            box.click(16)  # the button that clears stands at the left now
            self.assertEqual(box.text, "")

    def test_it_ends_in_its_own_answer(self):
        """A program may destroy the box when its text changes, whatever changed it."""
        for change in (lambda box: box("char", 97), lambda box: box("clip", text="x")("key", ord("V"), CTRL), lambda box: box("key", 8),
                       lambda box: box("set", text="other"), lambda box: box("commit", text="x"), lambda box: box("do", 0),
                       lambda box: box("compose", 1, 0, 1, "x")("focus", 0), lambda box: box.at("down", 404, 16).at("up", 404, 16)):
            with self.box(WORDS) as box:
                box("select", 0, 3)("end_it", 1)
                box.left = None
                change(box)
                self.assertEqual(box.left, 0)

    def test_without_memory(self):
        """Whichever allocation fails, the text is the old or the new one, and it goes on afterwards."""
        refused = set()
        for change, new in ((lambda box: box("char", 97), "a two three four"), (lambda box: box("key", ord("V"), CTRL), "clip two three four"),
                            (lambda box: box("set", text="other"), "other"), (lambda box: box("commit", text="xy"), "xy two three four"),
                            (lambda box: box("key", 8), " two three four")):
            for room in range(1, 40):
                with self.box(WORDS) as box:
                    box("clip", text="clip")("select", 0, 3)("fail", room)
                    change(box)
                    self.assertIn(box.text, (WORDS, new), room)
                    if box.text == WORDS:
                        refused.add(new)
                    box("time", 32)("fail", 0)("time", 32)
                    box.key("End").type("!")
                    self.assertIn(box.text, (WORDS + "!", new + "!"), room)
                    self.assertTrue(TOP <= box.top < box.bottom, room)
        self.assertTrue(refused, "no allocation failed that a change needs")

    def test_a_long_text(self):
        """A place in a text of many thousand lines is shown and found as in a short one, beyond what a coordinate can hold."""
        text = "\n".join(f"row {n}" for n in range(6000))
        with self.box(text, 200, 100, lines=0) as box:
            high = box.bottom - box.top
            box.key("End", CTRL)("time", 1000)
            self.assertAlmostEqual(box.down + box.shown, 6000 * high, delta=6000 * .05 + 3)
            self.assertTrue(TOP <= box.top < box.bottom <= TOP + 100, (box.top, box.bottom))
            box.type("!").click(20, 50)
            row = box.text.encode()[:box.active].count(b"\n")
            self.assertIn(row, range(5994, 6000))
            box.key("Home", CTRL)("time", 1000)
            self.assertEqual((box.active, box.down), (0, 0))
            middle = text.index("row 3000")
            box("select", middle, middle)
            for _ in range(20):
                box.key("Down")
            self.assertEqual(box.active, text.index("row 3020"))
            self.assertTrue(TOP <= box.top < box.bottom <= TOP + 100, (box.top, box.bottom))


if __name__ == "__main__":
    unittest.main()
