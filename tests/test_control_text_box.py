"""ui/controls/text_box.c on the kit's engine: what the keys, the mouse, a finger, an input method and a screen reader do to it."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built

SHIFT, CTRL, ALT = 1, 2, 4
KEYS = {"Back": 8, "Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "PageUp": 33, "PageDown": 34, "End": 35, "Home": 36,
        "Left": 37, "Up": 38, "Right": 39, "Down": 40, "Insert": 45, "Delete": 46, "F10": 121}
WORDS = "one two three four"
LINES = "\n".join(f"line {n}" for n in range(40))
LEFT, TOP = 40, 40  # where the box stands in its window
INSIDE = 11         # from its edge to its text


def hexed(text):
    return text.encode("utf-8", "surrogatepass").hex() if isinstance(text, str) else bytes(text).hex()


class Box:
    """One box in tests/fixtures/text_box.c. After each command it holds what the box holds; selections are bytes."""

    def __init__(self, exe, *more):
        self.pipe = private_desktop.popen([str(exe), str(ROOT / "fonts" / "selawk.ttf"), *map(str, more)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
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

    def seen(self):
        """What is seen: the entries of the open menu or None, the visual state, the button, the caret, the text's edges and the focus."""
        menu, rest = self.ask("shown").split("\t")
        state, clear, caret, left, right, top, bottom, focused = rest.split(" ")
        return {"menu": menu[2:].split("|") if menu[0] == "1" else None, "state": state, "clear": clear == "1", "caret": caret == "1",
                "text": (float(left), float(right)), "edge": (float(top), float(bottom)), "focused": focused == "1"}

    def picture(self, file, theme=0):
        """The window of 500 x 300 DIPs as rows of pixels."""
        width = self("paint", theme).done
        raw = memoryview(pathlib.Path(file).read_bytes()).cast("I")
        return [raw[at:at + width].tolist() for at in range(0, len(raw), width)]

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

    @property
    def stands(self):
        """All that an edit may change."""
        return self.text, self.anchor, self.active, self.undo, self.redo, self.texts, self.selections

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
        cls.file = pathlib.Path(folder.name) / "picture"
        cls.exe = built("text_box", folder.name)

    def box(self, text="", width=420, height=0, lines=None):
        box = Box(self.exe, self.file)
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

    def test_a_word_is_the_one_at_the_caret_place(self):
        """Over the right half of its last character a double click takes the word after it, as in a real TextBox; the last one stays itself."""
        for text, at, word in (("one,two", 2, ","), ("one,two", 6, "two"), ("one,two", 3, "two")):
            with self.subTest(at=at), self.box(text) as box:
                left, right = box.x_of(at), box.x_of(at + 1)
                box.click(left + (right - left) * .8, times=2)
                self.assertEqual(box.chosen, word)

    def test_a_row_is_scrolled_to_its_bottom_and_no_further(self):
        with self.box("\n".join("abcdefgh"), 200, 90, lines=0) as box:
            for _ in range(4):
                box.key("Down")
            self.assertAlmostEqual(box.down, 5 * 18.62 - 77, delta=.5)

    def test_a_menu_beside_the_selection_leaves_it(self):
        with self.box(WORDS) as box:
            box("select", 4, 7)
            x = box.x_of(12)
            self.assertTrue(box.at("right", x, 16).menu)
            self.assertEqual(box.chosen, "two")
            box("select", 2, 2)
            box.at("right", x, 16)
            self.assertEqual((box.anchor, box.active), (12, 12))

    def test_a_tap_goes_to_an_edge_and_another_one_takes_the_word(self):
        with self.box(WORDS) as box:
            near, far = box.x_of(5), box.x_of(7) - 1
            box.click(far, finger="@")
            self.assertEqual((box.anchor, box.active), (7, 7))
            box("time", 700)
            box.click(near, finger="@")  # the same word, long after
            self.assertEqual(box.chosen, "two")
            box("time", 700)
            box.click(box.x_of(9), finger="@")
            self.assertEqual((box.anchor, box.active), (8, 8))

    def test_pages_and_the_end_of_a_line(self):
        rows = "\n".join(f"row {n}" for n in range(10, 30))
        with self.box(rows, 200, 100, lines=0) as box:
            box("select", 4, 4)
            stops = [box.key("PageDown").active for _ in range(5)]
            self.assertEqual(stops, [7 * n + 4 for n in (5, 10, 15, 19, 19)])  # 4.7 lines are 5, and the last page stays where it is
            self.assertEqual([box.key("PageUp", CTRL).active for _ in range(5)], [7 * n + 4 for n in (14, 9, 4, 0, 0)])
            box.key("End", SHIFT)
            self.assertEqual((box.anchor, box.active), (4, 7))  # with the end of the line

    def test_typing_over_is_one_step(self):
        with self.box("abcdef") as box:
            box("select", 1, 1).key("Insert").type("xyz")
            self.assertEqual(box.text, "axyzef")
            box.key("Z", CTRL)
            self.assertEqual((box.text, box.active, box.undo), ("abcdef", 2, 0))
            box.key("Y", CTRL)
            self.assertEqual((box.text, box.active), ("axyzef", 4))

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
            self.assertEqual((box.text, box.undo), ("", 0))  # as there, what it cleared does not come back
            box("set", text=WORDS)
            box.at("move", 404, 16).at("down", 404, 16).at("move", 100, 16)
            box.at("up", 100, 16)
            self.assertEqual(box.text, WORDS)
            self.assertFalse(box("read_only", 1).clear)
            self.assertTrue(box("read_only", 0).clear)
            self.assertFalse(box("focus", 0).clear)
            self.assertFalse(box("focus", 1)("place", 70, 0, 100).clear)

    def test_a_press_that_brings_the_button_is_not_on_it(self):
        with self.box(WORDS) as box:
            for pen in ("", "!"):
                box("focus", 0).at(pen + "down", 404, 16).at(pen + "up", 404, 16)
                self.assertEqual((box.text, box.seen()["state"]), (WORDS, "Focused"))
            box("time", 1000).at("down", 404, 16).at("up", 404, 16)
            self.assertEqual(box.text, "")

    def test_in_high_contrast_each_text_of_a_disabled_box_has_the_colour_for_that(self):
        for theme in (0, 1, 2):
            with self.box() as box:
                box("labels", 1, 0, 1)("scale", 300)("place", 420, 90, 300)  # large enough for pixels that are all text
                strongest = []
                for on in (1, 0):
                    rows = box("on", on).picture(self.file, theme)
                    ground = rows[-1][-1]
                    far = lambda n: sum(abs((n >> at & 255) - (ground >> at & 255)) for at in (0, 8, 16))
                    strongest.append([max((n for row in part for n in row), key=far) for part in (rows[3 * TOP:3 * (TOP + 18)], rows[3 * (TOP + 74):3 * (TOP + 90)])])
                (header, description), (off_header, off_description) = strongest
                self.assertNotEqual(header, off_header, theme)
                if theme == 2:  # as real WinUI has it, where the description of the other two stays as it was
                    self.assertEqual((header, off_header), (description, off_description))
                else:
                    self.assertEqual(description, off_description, theme)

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

    def test_a_clipboard_that_fails(self):
        """A cut that cannot be written takes nothing out, a paste that cannot be read puts nothing in, and the next try works."""
        with self.box(WORDS) as box:
            box("clip", text="old")("select", 4, 7)
            for trouble in (2, 5):
                before = box("trouble", trouble).stands
                box.key("X", CTRL)
                self.assertEqual((box.stands, box("trouble").ask("clipped")), (before, hexed("old")), trouble)
                box("trouble", trouble).key("C", CTRL)
                self.assertEqual((box.stands, box("trouble").ask("clipped")), (before, hexed("old")), trouble)
            for trouble in (1, 3, 4, 5):
                before = box("trouble", trouble).stands
                box.key("V", CTRL)
                self.assertEqual(box.stands, before, trouble)
                self.assertEqual(bool(box("key", KEYS["F10"], SHIFT).menu & 4), trouble in (3, 4), trouble)  # Paste is in the menu
            before = box("trouble", 6).stands  # more than it takes: not in the menu, as nothing would come
            self.assertFalse(box("key", KEYS["F10"], SHIFT).menu & 4)
            self.assertEqual(box.key("V", CTRL).stands, before)
            box("trouble").key("V", CTRL)
            self.assertEqual(box.text, "one old three four")
            box.key("Z", CTRL)
            self.assertEqual((box.text, box.chosen), (WORDS, "two"))
            box.key("X", CTRL)
            self.assertEqual((box.text, box.ask("clipped")), ("one  three four", hexed("two")))

    def test_its_menu_is_shown_and_chosen_from(self):
        """Opened by a key, the mouse, a pen and a finger in a real menu, whose entries are chosen by a key and by the mouse."""
        def by_key(box):
            return box("key", KEYS["F10"], SHIFT)

        def by_mouse(box):
            x = box.x_of(5)
            return box.at("right", x, 16)

        def by_pen(box):
            x = box.x_of(5)
            box.at("!down", x, 16, 1)
            return box.at("!up", x, 16)

        def by_finger(box):
            x = box.x_of(5)
            box.at("@down", x, 16)("time", 1200)
            return box.at("@up", x, 16)

        for opened in (by_key, by_mouse, by_pen, by_finger):
            for chosen in ("key", "mouse"):
                with self.subTest(opened=opened.__name__, chosen=chosen), self.box("one two") as box:
                    box("shows_menu", 1)("clip", text="new")("select", 4, 7)

                    def choose(label):
                        opened(box)
                        entries = box.seen()["menu"]
                        self.assertIn(label, entries)
                        if chosen == "key":
                            for _ in range(entries.index(label)):
                                box("in_menu", KEYS["Down"])
                            box("in_menu", KEYS["Enter"])
                        else:
                            box("in_menu", 0, entries.index(label))
                        seen = box("time", 0).seen()
                        self.assertEqual((seen["menu"], seen["focused"], seen["state"]), (None, True, "Focused"))

                    choose("Paste")
                    self.assertEqual(box.text, "one new")
                    choose("Undo")
                    self.assertEqual((box.text, box.chosen), ("one two", "two"))
                    choose("Copy")
                    self.assertEqual(box.ask("clipped"), hexed("two"))
                    choose("Cut")
                    self.assertEqual(box.text, "one ")
                    box.key("Z", CTRL).key("Y", CTRL).key("Z", CTRL)
                    choose("Redo")
                    self.assertEqual(box.text, "one ")
                    box.key("Z", CTRL)
                    choose("Select All")
                    self.assertEqual(box.chosen, "one two")
                    before = opened(box).stands
                    box("in_menu", KEYS["Escape"])
                    self.assertEqual((box.seen()["menu"], box.seen()["focused"], box.stands), (None, True, before))

    def test_a_pen(self):
        """Its tip selects as the mouse does, its button asks for the menu, its other end does nothing, and it can go away."""
        with self.box(WORDS) as box:
            start, end = box.x_of(4), box.x_of(7)
            self.assertEqual(box.at("!move", start, 16).seen()["state"], "Focused")
            box.at("!down", start, 16).at("!move", end, 16).at("!up", end, 16)
            self.assertEqual(box.chosen, "two")
            self.assertTrue(box.at("!down", start + 3, 16, 1).done)
            self.assertFalse(box.menu)
            self.assertTrue(box.at("!move", start + 4, 16, 1).chosen == "two" and box.at("!up", start + 4, 16).menu)
            before = box.stands
            box.at("!down", box.x_of(1), 16, 4)
            self.assertEqual((box.at("!up", box.x_of(1), 16).menu, box.stands[:5]), (0, before[:5]))
            box.at("!down", start, 16, 1).at("!cancel", start, 16)
            self.assertFalse(box.at("!up", start, 16).menu)
            box("focus", 0).at("!move", start, 16)
            self.assertEqual(box.seen()["state"], "PointerOver")
            box.at("!leave", start, 16)
            self.assertEqual(box.seen()["state"], "Normal")

    def test_a_pointer_that_is_taken_away(self):
        with self.box(WORDS) as box:
            x, end = box.x_of(4), box.x_of(9)
            box.at("move", x, 16).at("down", x, 16).at("cancel", x, 16)
            self.assertEqual(box.at("move", end, 16).chosen, "")
            box.at("move", 404, 16).at("down", 404, 16).at("cancel", 404, 16).at("up", 404, 16)
            self.assertEqual(box.text, WORDS)
            box("focus", 0).at("move", x, 16)
            self.assertEqual(box.seen()["state"], "PointerOver")
            self.assertEqual(box.at("leave", x, 16).seen()["state"], "Normal")

    def test_the_focus_comes_by_keys(self):
        with self.box(WORDS) as box:
            for way in (0, 1, 2):
                self.assertEqual(box.ask("reach", way), "1", way)  # Tab, Shift+Tab and the access key of its label

    def test_what_the_user_does_gives_the_states(self):
        """The states that the gallery sets one by one, reached as a user reaches them."""
        with self.box(WORDS) as box:
            wide = box("focus", 0).seen()["text"]
            self.assertEqual(box.seen()["state"], "Normal")
            self.assertEqual(box.at("move", 60, 16).seen()["state"], "PointerOver")
            box.click(60)
            seen = box.seen()
            self.assertEqual((seen["state"], seen["clear"], seen["caret"], seen["focused"]), ("Focused", True, True, True))
            self.assertEqual(seen["text"][0], wide[0])
            self.assertLess(seen["text"][1], wide[1])  # the button takes its place from the text
            box("time", 700)
            self.assertFalse(box.seen()["caret"])
            self.assertTrue(box.type("x").seen()["caret"])
            box.click(404)
            seen = box.seen()
            self.assertEqual((box.text, seen["state"], seen["clear"], seen["text"]), ("", "Focused", False, wide))
            self.assertTrue(box.type("ab").seen()["clear"])
            self.assertFalse(box("read_only", 1).seen()["clear"])
            self.assertTrue(box("read_only", 0).seen()["clear"])
            seen = box("on", 0).seen()
            self.assertEqual((seen["state"], seen["clear"], seen["caret"], seen["text"]), ("Disabled", False, False, wide))
            box.at("leave", 60, 16)
            seen = box("on", 1)("focus", 0).seen()
            self.assertEqual((seen["state"], seen["clear"], seen["caret"], seen["text"]), ("Normal", False, False, wide))

    def test_nothing_of_it_is_animated(self):
        """Its states change at once in WinUI too, so reduced animation has nothing to leave out: only the caret changes with time."""
        with self.box("ab") as box:
            for word, value in (("on", 0), ("on", 1), ("focus", 0), ("focus", 1)):
                first = box(word, value).picture(self.file)
                for wait in (16, 100, 300):
                    later = box("time", wait).picture(self.file)
                    self.assertEqual(first, later, (word, value, wait))

    def test_sizes(self):
        """Compact, larger text up to three times, and a target for a finger that is 40 high."""
        with self.box(WORDS) as box:
            edge = box.seen()["edge"]
            self.assertEqual(edge[1] - edge[0], 32)
            line = box.bottom - box.top
            edge = box("density", 1)("place", 420, 0, 100).seen()["edge"]
            self.assertEqual(edge[1] - edge[0], 24)
            self.assertTrue(edge[0] <= box.top < box.bottom <= edge[1])
            box("density", 0)
            for percent in (150, 225, 300):
                box("scale", percent)("place", 420, 0, 100)
                edge = box.seen()["edge"]
                self.assertAlmostEqual(box.bottom - box.top, line * percent / 100, delta=1.01)
                self.assertTrue(edge[0] <= box.top < box.bottom <= edge[1], percent)

    def test_the_height_for_another_width_or_display(self):
        """It is asked for before a layout, and changes nothing of what is laid out."""
        with self.box(WORDS) as box:
            box("lines", 1, 1)("place", 420, 0, 100)
            before = box.picture(self.file)
            one, three = box("measure", 420, 0, 100).done / 65536, box("measure", 70, 0, 100).done / 65536
            self.assertEqual(one, 32)
            self.assertGreater(three, 60)
            self.assertEqual(box.picture(self.file), before)
            self.assertAlmostEqual(box("measure", 70, 0, 150).done / 65536, three, delta=2)
            self.assertEqual(box("place", 420, 32, 100).picture(self.file), before)

    def test_what_is_composed_is_underlined(self):
        """The text of an input method stands in the line with a line below it, a thicker one below the part that is being converted."""
        with self.box("ab  ef") as box:
            box("select", 3, 3)("time", 16)
            box("compose", 0, 0, 0, "cdgh")
            whole, plain = box.picture(self.file), None
            part = box("compose", 2, 0, 2, "cdgh").picture(self.file)
            box("compose")("commit", text="cdgh")
            plain = box.picture(self.file)
            left, right, top, bottom = (round(n) for n in (LEFT + box.x_of(3), LEFT + box.x_of(7), box.top, box.bottom))
            half = round(LEFT + box.x_of(5))

            def lines(picture, x):
                return [y for y in range(len(picture)) if picture[y][x] != plain[y][x]]
            for x in range(left + 3, right - 2):
                self.assertTrue(lines(whole, x) and min(lines(whole, x)) > (top + bottom) / 2 and max(lines(whole, x)) <= bottom, x)
            self.assertGreater(len(lines(part, half - 4)), len(lines(whole, half - 4)))
            self.assertEqual(len(lines(part, right - 4)), len(lines(whole, right - 4)))
            changed = {x for picture in (whole, part) for row, other in zip(picture, plain) for x in range(len(row)) if row[x] != other[x]}
            self.assertTrue(min(changed) >= left - 2 and max(changed) <= right + 2, (min(changed), max(changed)))
        with self.box("one two", 120, 60, lines=1) as box:  # it wraps and scrolls as the text does
            box.key("End", CTRL)
            composed = "abc def ghi jkl mno pqr stu vwx yz abc def ghi jkl mno"
            box("compose", len(composed), 0, len(composed), composed)("time", 500)
            self.assertEqual(box.text, "one two")
            self.assertGreater(box.down, 0)
            scope, times, *caret = box.ask("host").split()
            self.assertTrue(TOP <= float(caret[1]) < float(caret[2]) <= TOP + 60, caret)
            box("compose")("time", 500)
            self.assertEqual((box.text, box.down), ("one two", 0))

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
            self.assertEqual(box.chosen, "two")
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
            self.assertEqual((box.anchor, box.active), (0, 0))
            self.assertTrue(box.at("@up", box.x_of(16), 16).menu)

    def test_a_finger_that_held_leaves_nothing_behind(self):
        """After it, and after another one that came while it held, a finger scrolls as the first one of all does."""
        def drag(box):
            box("time", 700)("wheel", 640 * 5, 640 * 5, 1200)("time", 700).at("#down", 60, 80)
            for step in range(1, 11):
                box("time", 16).at("#move", 60, 80 - 5 * step)
            down = box.down
            box("time", 300).at("#up", 60, 30)
            return down
        with self.box(LINES, 200, 100, lines=0) as box:
            first = drag(box)
            self.assertGreater(first, 30)
            box.at("@down", 60, 40)("time", 1200)
            self.assertTrue(box.at("@up", 60, 40).menu)
            self.assertEqual(drag(box), first)
            box.at("@down", 60, 40)("time", 1200).at("#down", 90, 40).at("#up", 90, 40).at("@up", 60, 40)
            self.assertEqual(drag(box), first)

    def test_a_pointer_that_is_far_away(self):
        least, most = -2 ** 31, 2 ** 31 - 1
        with self.box(LINES, 200, 100, lines=0) as box:
            for x in (least, 0, most):
                for y in (least, 0, most):
                    box("select", 0, 0).at("down", 20, 20)("far", x, y)("time", 200)("far", y, x)("time", 200).at("up", 20, 20)
                    box.at("@down", 20, 20)("time", 16)("@far", x, y)("time", 200)("@far", y, x)("time", 16).at("@up", 20, 20)("time", 1200)

    def test_a_finger_scrolls(self):
        with self.box(LINES, 200, 100, lines=0) as box:
            told = box.selections
            box.at("@down", 60, 80)
            for step in range(1, 11):
                box("time", 16).at("@move", 60, 80 - 5 * step)
            self.assertGreater(box.down, 30)
            box("time", 300).at("@up", 60, 30)
            self.assertEqual((box.anchor, box.active, box.selections), (0, 0, told))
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

    def test_what_is_composed_goes_in_before_anything_else(self):
        """Whatever the user, the program or a client does meanwhile: what was shown stands in the text first."""
        what = {"undo": lambda box: box("do", 3), "redo": lambda box: box("do", 3)("do", 4), "cut": lambda box: box("compose")("select", 1, 3)("compose", 1, 0, 1, "xy")("do", 0),
                "paste": lambda box: box("clip", text="P")("do", 2), "all": lambda box: box("do", 5), "select": lambda box: box("select", 1, 2),
                "client": lambda box: box.peer(2, 1, 2) and box("time", 0), "menu": lambda box: box.at("right", 30, 16),
                "held": lambda box: box.at("@down", 30, 16)("time", 1200).at("@up", 30, 16)}
        wants = {"undo": ("", ""), "redo": ("abcxy", ""), "cut": ("axy", ""), "paste": ("abcxyP", ""), "all": ("abcxy", "abcxy"),
                 "select": ("abcxy", "b"), "client": ("abcxy", "b"), "menu": ("abcxy", ""), "held": ("abcxy", "")}
        for name, do in what.items():
            with self.subTest(name), self.box() as box:
                box.type("abc")("compose", 1, 0, 1, "xy")
                self.assertEqual(box.text, "abc")
                do(box)
                self.assertEqual((box.text, box.chosen), wants[name])
                box.type("z")
                self.assertIn("z", box.text)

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
            box("compose")
            for scope in range(6):  # as they are, a web address, an e-mail address, numbers, a telephone number, a search
                self.assertEqual(told(box("scope", scope).type("c"))[0], scope)
            box("scope", 2).type("c")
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

    def test_what_a_client_hears_later(self):
        """Another description, a rule that refuses, and a part of the window that is switched off with the box in it."""
        with self.box() as box:
            box("labels", 1, 1, 0).peer()
            self.assertEqual(box.ask("help"), "[]")
            box("labels", 1, 1, 1)
            self.assertEqual(box.ask("help"), "[Description]")
            box("labels", 1, 1, 0)
            self.assertEqual(box.ask("help"), "[]")
            self.assertEqual(box.ask("above"), "101")
            box("set", text="one")("no_digit", 1)
            seen = box.peer(1, text="1")
            self.assertEqual((seen["result"] != 0, seen["value"], box("set", text="2").done), (True, "one", 0))
            self.assertEqual(box.peer(1, text="two")["result"], 0)

    def test_more_than_a_text_can_be(self):
        with self.box("one") as box:
            box.peer()
            for client in (0, 1):
                self.assertEqual((box("huge", client).done, box.text), (0, "one"))

    def test_from_right_to_left(self):
        with self.box("\u05d0\u05d1\u05d2") as box:
            box("rtl", 1)("place", 420, 0, 100)
            self.assertGreater(box.x, LEFT + 300)
            first = box.x
            box.key("End")
            self.assertGreater(first + 60, box.x)
            box.click(16)  # the button that clears stands at the left now
            self.assertEqual(box.text, "")

    def test_a_paragraph_stands_where_it_begins(self):
        """TextReadingOrder is DetectFromContent: the text says on which side it stands, the box where it says nothing."""
        latin, hebrew = "abc", "\u05e9\u05dc\u05d5\u05dd"
        for rtl, many, text, far in ((1, 0, latin, False), (1, 0, hebrew, True), (1, 0, "12", True), (1, 0, "", True), (0, 0, latin, False),
                                     (0, 0, hebrew, True), (0, 0, "12", False), (0, 0, "", False), (1, 1, latin, False), (0, 1, hebrew, True)):
            with self.subTest(rtl=rtl, wraps=many, text=text), self.box("") as box:
                box("rtl", rtl)("lines", 1, many)("place", 420, 0, 100)
                for how in (lambda: box("set", text=text), lambda: box("set", text="")("commit", text=text)):  # laid out, and edited
                    how()
                    x = box("select", 0, 0).x
                    self.assertTrue(LEFT + 380 < x < LEFT + 420 if far else x < LEFT + 60, x)
        with self.box("") as box:  # both in one text, and what is on the right moves with the edge
            box("lines", 1, 0)("set", text=latin + "\n" + hebrew)
            self.assertLess(box("select", 0, 0).x, LEFT + 60)
            wide = box("select", 4, 4).x
            self.assertAlmostEqual(box("place", 300, 0, 100)("select", 4, 4).x, wide - 120, delta=1)
            box("set", text=latin)("select", 3, 3)
            self.assertLess(box.x, LEFT + 60)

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

    def test_the_program_does_something_in_its_own_answer(self):
        """In each of its answers (its rule, a selection, a text, the menu) and with each way to change the text, the program may close the box,
        set another text, take a step back, commit, switch the box off or select. What it did stands: the edit that it was asked about does
        not come on top of it, and nothing is read or written that is gone."""
        END, SET, UNDO, COMMIT, OFF, SELECT = range(6)
        changes = {"type": lambda box: box("char", 97), "over": lambda box: box("key", KEYS["Insert"])("select", 1, 1)("char", 97),
                   "paste": lambda box: box("key", ord("V"), CTRL), "back": lambda box: box("key", 8), "cut": lambda box: box("do", 0),
                   "set": lambda box: box("set", text="other"), "commit": lambda box: box("commit", text="x"),
                   "leave": lambda box: box("compose", 1, 0, 1, "x")("focus", 0), "undo": lambda box: box("do", 3), "redo": lambda box: box("do", 3)("do", 4)}
        for name, change in changes.items():
            for where in "ast":
                for what in (END, SET, UNDO, COMMIT, OFF, SELECT):
                    with self.subTest(change=name, where=where, what=what), self.box(WORDS) as box:
                        box("clip", text="PP")("select", 3, 3)("char", 49)("select", 0, 3).ask("told")
                        box("answers", ord(where), what)
                        box.left = None
                        had = box.text
                        change(box)
                        told = box.ask("told")
                        if where not in told:
                            self.assertIn(name, ("undo", "redo"))  # steps back and on ask nobody
                            continue
                        self.assertEqual(box.left, 0 if what == END else None)
                        if where == "a" and what == SET:
                            self.assertEqual((box.text, box.anchor, box.active, box.undo), ("nested", 0, 0, 0))
                            self.assertEqual(told.count("t"), 1)
                        if where == "a" and what == SELECT:
                            self.assertEqual((box.text, box.anchor, box.active, told), (had, 0, 0, "[sas]" if name == "over" else "[as]"))
                        if where == "a" and what == UNDO:
                            self.assertEqual((box.text, box.redo), (WORDS, 1))
                        if where == "a" and what == COMMIT:
                            self.assertEqual(box.text[:3 if name == "over" else 2], "ozzne1"[:3] if name == "over" else "zz")
                            self.assertNotIn("other", box.text)
        for what in (END, SET, UNDO, COMMIT, OFF, SELECT):
            with self.subTest(menu=what), self.box(WORDS) as box:
                box("select", 0, 3)("answers", ord("m"), what)
                box.left = None
                box.key("F10", SHIFT)
                self.assertEqual(box.left, 0 if what == END else None)

    def test_a_finger_has_40_units(self):
        """The box and its button, in both densities: a tap up to the edge of 40 by 40 does what one in the middle does, one beyond it does
        nothing, and beside the room of the button it is the text's."""
        for density, high in ((0, 32), (1, 24)):
            with self.subTest(density=density):
                over = (40 - high) / 2
                for y in (-over + .1, high / 2, high + over - .1):
                    with self.box(WORDS) as box:
                        box("density", density)("place", 420, high, 100)("focus", 0)("select", 0, 0)
                        box.click(200, y, finger="@")
                        self.assertTrue(box.seen()["focused"], y)
                        self.assertEqual(box.active, len(WORDS))
                        box("time", 700).click(420 - 39.5, y, finger="@")
                        self.assertEqual(box.text, "", y)
                    with self.box(WORDS) as box:
                        box("density", density)("place", 420, high, 100)
                        box.click(420 - 40.5, y, finger="@")
                        self.assertEqual((box.text, box.active), (WORDS, len(WORDS)), y)
                for y in (-over - .2, high + over + .2):
                    with self.box(WORDS) as box:
                        box("density", density)("place", 420, high, 100)
                        for x in (200, 410):
                            self.assertEqual(box.at("@down", x, y).done, 0)
                            self.assertEqual(box.at("@up", x, y).done, 0)
                        self.assertEqual((box.text, box.active), (WORDS, 0))
                        box.at("move", 410, y).at("down", 410, y).at("up", 410, y)  # a mouse has only what it sees
                        self.assertEqual(box.text, WORDS)

    def test_without_memory(self):
        """Whichever allocation fails, all of a change is made or nothing of it: text, selection, steps and what the program is told."""
        long = 300 * "xy"
        for change, new in ((lambda box: box("char", 97), "a two three four"), (lambda box: box("key", ord("V"), CTRL), long + " two three four"),
                            (lambda box: box("set", text=long), long), (lambda box: box("commit", text=long), long + " two three four"),
                            (lambda box: box("key", 8), " two three four")):
            refused = 0
            for edited in (False, True):  # with nothing to undo and a rule of the program, which gets a copy; and with steps to undo
                for room in range(1, 30):
                    with self.box(WORDS) as box:
                        box("no_digit", not edited)
                        if edited:
                            box("select", 0, 3)("commit", text="1").key("Z", CTRL).key("Y", CTRL)("select", 0, 1)("commit", text="one")
                        before = box("clip", text=long)("select", 0, 3).stands
                        box("fail", room)
                        change(box)
                        if box.text == WORDS:
                            refused += 1
                            self.assertEqual(box.stands, before, room)
                        else:
                            self.assertEqual((box.text, box.texts, box.anchor), (new, before[5] + 1, box.active), room)
                        box("time", 32)("fail", 0)("time", 32)
                        box.key("End").type("!")
                        self.assertIn(box.text, (WORDS + "!", new + "!"), room)
                        self.assertTrue(TOP <= box.top < box.bottom, room)
            self.assertTrue(refused, f"no allocation failed that is needed for {new!r}")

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
