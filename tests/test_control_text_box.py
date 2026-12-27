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

# What the box tells when the program sets a text, takes a step back, commits, switches it off or selects in its rule, at a choice and at a text,
# for each way to change the text: a rule asked, s a choice, t a text, large where that is as it was told last, and whether undo and redo are left.
TOLD = {
    "type": ("aast00 aast01 aast10 ast10 as10", "asastT00 asastT01 asastT10 ast10 asst10", "astast00 astast01 astast10 ast10 asts10"),
    "over": ("aast00 aast01 aast10 ast10 as10", "asastT00 asastT01 asastT10 ast10 asst10", "astast00 astast01 astast10 ast10 asts10"),
    "paste": ("aast00 aast01 aast10 ast10 as10", "asastT00 asasTT11 asastT10 ast10 asst10", "astast00 astast11 astast10 ast10 asts10"),
    "back": ("aast00 aast01 aast10 ast10 as10", "asatT00 asasTT11 asastT10 ast10 ast10", "astat00 astast11 astast10 ast10 ast10"),
    "cut": ("aast00 aast01 aast10 ast10 as10", "asatT00 asasTT11 asastT10 ast10 ast10", "astat00 astast11 astast10 ast10 ast10"),
    "set": ("aast00 aast01 aast10 ast00 as10", "asatT00 ast00 asastT10 ast00 ast00", "astat00 ast00 astast10 ast00 ast00"),
    "commit": ("aast00 aast01 aast10 ast10 as10", "asastT00 asasTT11 asastT10 ast10 asst10", "astast00 astast11 astast10 ast10 asts10"),
    "leave": ("aast00 aast01 aast10 ast10 as10", "asastT00 asasTT11 asastT10 ast10 asst10", "astast00 astast11 astast10 ast10 asts10"),
    "drop": ("aast00 aast01 aast10 ast10 as10", "asastT00 asasTT11 asastT10 ast10 asst10", "astast00 astast11 astast10 ast10 asts10"),
    "clear": ("aast00 aast01 aast10 ast00 as10", "asatT00 ast00 asastT10 ast00 ast00", "astat00 ast00 astast10 ast00 ast00"),
    "undo": ("aast00 aast01 aast10 ast01 as10", "asastT00 ast01 asastT10 ast01 asst01", "astast00 ast01 astast10 ast01 asts01"),
    "redo": ("aast00 ast10 aast10 ast10 as01", "asastT00 asasTT01 asastT10 ast10 asst10", "astast00 astast01 astast10 ast10 asts10"),
}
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

    def test_a_contrast_theme_has_a_plate_under_the_sign_that_clears(self):
        """As WinUI has it under every letter: here the sign, 12 units large, of a button that is held and so has the colour of what is chosen."""
        with self.box(WORDS) as box:
            box.at("move", 404, 16), box.at("down", 404, 16), box("time", 400)
            rows = [[p & 0xFFFFFF for p in row] for row in box.picture(self.file, 2)]
            self.assertEqual(rows[TOP + 16][LEFT + 390], 0x8EE3F0)
            sign = [p for row in rows[TOP + 10:TOP + 22] for p in row[LEFT + 396:LEFT + 408]]
            self.assertEqual({p for p in sign if p & 255 != p >> 8 & 255}, set())
            self.assertGreater(sign.count(0x202020), 40)
            self.assertGreater(max(sign), 0xD0D0D0)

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
            for trouble in (1, 3, 4, 5, 8):
                before = box("trouble", trouble).stands
                box.key("V", CTRL)
                self.assertEqual(box.stands, before, trouble)
                self.assertEqual(bool(box("key", KEYS["F10"], SHIFT).menu & 4), trouble in (3, 4, 8), trouble)  # Paste is in the menu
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
            for other_end in (2, 4):  # as Windows says it: the pen is turned round, and it is the rubber
                self.assertEqual((box.at("!down", box.x_of(1), 16, other_end).at("!up", box.x_of(1), 16).menu, box.stands[:5]), (0, before[:5]))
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

    def test_larger_text_on_each_display(self):
        """The size that the user gave the text, beside the scale of the display, from the left and from the right: each letter is where a
        press finds it, and the box is as high as its text wants it, whichever display shows it."""
        for rtl, text in ((0, "wide ill"), (1, "\u05e9\u05dc\u05d5\u05dd \u05d0\u05d1")):
            places = {}
            for percent in (100, 150, 225):
                for display in (100, 200):
                    with self.subTest(rtl=rtl, text=percent, display=display), self.box(text) as box:
                        box("rtl", rtl)("look", percent)("place", 420, 0, display)
                        edge = box.seen()["edge"]
                        ends = [0, *(len(text[:n + 1].encode()) for n in range(len(text)))]
                        x = [box.x_of(at) for at in ends]
                        self.assertEqual(x, sorted(x, reverse=bool(rtl)))
                        self.assertTrue(x[0] > 300 if rtl else x[0] < 60)
                        for n, at in enumerate(ends[:-1]):
                            for part, to in ((.2, at), (.8, ends[n + 1])):
                                box("time", 700).click(x[n] + (x[n + 1] - x[n]) * part, (edge[1] - edge[0]) / 2)
                                self.assertEqual((box.anchor, box.active), (to, to), (n, part))
                        places[percent, display] = edge[1] - edge[0], abs(x[-1] - x[0])
            self.assertEqual(len(places), 6)
            for percent in (100, 150, 225):
                (high, wide), (high_2, wide_2) = places[percent, 100], places[percent, 200]
                self.assertAlmostEqual(high, high_2, delta=1.01)
                if rtl:
                    continue  # the font has no Hebrew: the box that stands for a letter is never narrower than its four digits
                self.assertAlmostEqual(wide, wide_2, delta=len(text))
                self.assertAlmostEqual(wide, places[100, 200][1] * percent / 100, delta=len(text))
            self.assertLess(places[100, 100][0], places[150, 100][0])
            self.assertLess(places[150, 100][0], places[225, 100][0])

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
            box("commit", text="cdgh")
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

    def test_a_handle_that_passes_the_other(self):
        """It is the other one from there, on the way back too, and each is taken by a finger up to 20 units beside its disc."""
        with self.box(WORDS) as box:  # one two three four
            x = [box.x_of(at) for at in range(len(WORDS) + 1)]
            for beside in (0, 18, -18):
                box("select", 0, 0)("time", 700).click(x[5], times=2, finger="@")("time", 700)
                self.assertEqual(box.chosen, "two")
                reach = min(abs(beside), (x[7] - x[4]) / 2 - 1) * (1 if beside > 0 else -1)
                box.at("@down", x[7] + reach, 40)
                for to, chosen in ((13, "two three"), (5, "t"), (1, "ne "), (0, "one "), (5, "t"), (13, "two three")):
                    box("time", 300).at("@move", x[to] + reach, 40)
                    self.assertEqual(box.chosen, chosen, (beside, to))
                    self.assertEqual(box.anchor, 4)  # the end that nobody drags
                box.at("@up", x[13] + reach, 40)
            box("time", 700).at("@down", x[4], 40)  # and the first one
            for to, chosen in ((0, "one two three"), (18, " four"), (5, "wo three"), (0, "one two three")):
                box("time", 300).at("@move", x[to], 40)
                self.assertEqual((box.chosen, box.anchor), (chosen, 13), to)
            box.at("@up", x[0], 40)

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
        wants = {"undo": ("abc", ""), "redo": ("abcxy", ""), "cut": ("axy", ""), "paste": ("abcxyP", ""), "all": ("abcxy", "abcxy"),
                 "select": ("abcxy", "b"), "client": ("abcxy", "b"), "menu": ("abcxy", ""), "held": ("abcxy", "")}
        for name, do in what.items():
            with self.subTest(name), self.box() as box:
                box.type("abc")("compose", 1, 0, 1, "xy")
                self.assertEqual(box.text, "abc")
                do(box)
                self.assertEqual((box.text, box.chosen), wants[name])
                box.type("z")
                self.assertIn("z", box.text)
        keys = {"Left": (0, 4), "Home": (0, 0), "End": (0, 5), "Right": (0, 5), "Up": (0, 5), "PageDown": (0, 5), "A": (CTRL, 5), "V": (CTRL, 6), "Z": (CTRL, 3), "Y": (CTRL, 5),
                "C": (CTRL, 5), "X": (CTRL, 5), "Insert": (SHIFT, 6)}
        for key, (mods, stands) in keys.items():
            with self.subTest(key=key), self.box() as box:
                box("clip", text="P").type("abc")("compose", 1, 0, 1, "xy").key(key, mods)
                self.assertEqual((box.text, box.active), ({"V": "abcxyP", "Insert": "abcxyP", "Z": "abc"}.get(key, "abcxy"), stands))
        for key, mods in (("Back", 0), ("Delete", 0), ("Enter", 0), ("Q", 0)):  # these are the input method's own
            with self.subTest(key=key), self.box() as box:
                was = box.type("abc")("compose", 1, 0, 1, "xy").stands
                self.assertEqual((box("key", KEYS.get(key) or ord(key), mods).done, box.stands), (0, was))

    def test_an_input_method_from_its_first_letter_to_its_last(self):
        """Over a choice and at a caret: it changes, is committed as one step or taken back, and the limit cuts it only then."""
        for start, end, before in ((4, 7, "two"), (4, 4, "")):
            with self.subTest(start=start, end=end), self.box(WORDS) as box:
                box("select", start, start).type("xy").key("Back").key("Back")("set", text=WORDS)("select", start, end)
                was = box.stands
                rest = WORDS[:start], WORDS[end:]
                for shown in ("a", "ab", "\u3042\u3044"):
                    box("compose", len(shown.encode()), 0, len(shown.encode()), shown)
                    self.assertEqual((box.done, box.stands), (1, was), "nothing of it is in the text yet")
                for how in (lambda: box("commit", 1), lambda: box("compose"), lambda: box("compose", 0, 0, 0, b"\xff"), lambda: box("fail", 1)("compose", 0, 0, 1, "q"),
                            lambda: box("read_only", 1)("read_only"), lambda: box("on")("on", 1)("focus", 1)):
                    box("fail")("compose", 1, 0, 1, "n")
                    how()
                    self.assertEqual((box("fail").stands, box.chosen), (was, before))
                    box.key("End").key("Home")("select", start, end)
                    was = box.stands
                box.type("p")("compose", 1, 0, 1, "n")("commit", text="new")
                self.assertEqual((box.done, box.text), (1, rest[0] + "pnew" + rest[1]))
                box.type("q").key("Z", CTRL)
                self.assertEqual(box.text, rest[0] + "pnew" + rest[1])
                box.key("Z", CTRL)
                self.assertEqual(box.text, rest[0] + "p" + rest[1], "it is one step, and what was typed before it is another")
                box.key("Z", CTRL)
                self.assertEqual((box.text, box.chosen), (WORDS, before))
        with self.box("ab") as box:
            box.key("End")("most", 4)("compose", 6, 0, 6, "uvwxyz")
            self.assertGreater(box.x, LEFT + INSIDE + 50, "all of it is shown")
            box("commit", text="uvwxyz")
            self.assertEqual(box.text, "abuv")
        with self.box("abc") as box:  # the program does not want it
            box.key("End")("no_digit", 1)("compose", 1, 0, 1, "1")
            box("commit", text="1")
            self.assertEqual((box.text, box.anchor, box.undo), ("abc", 3, 0))
        for start, end in ((1, 1), (1, 3)):  # with steps from before: the refused commit leaves what a refused letter leaves, as in WinUI
            for steps_back in (0, 1):
                with self.subTest(refused=(start, end), steps_back=steps_back), self.box("abc") as box, self.box("abc") as other:
                    for one in (box, other):
                        one.key("End").type("d").key("Left").type("e")
                        for _ in range(steps_back):
                            one("do", 3)
                        self.assertEqual((one.undo, one.redo), (1, steps_back))
                        one("select", start, end)("no_digit", 1)
                    text = box.text
                    box("compose", 1, 0, 1, "1")
                    self.assertEqual((box.text, box.anchor, box.active, box.undo, box.redo), (text, start, end, 1, steps_back), "what is only shown takes no step away")
                    box("compose")
                    self.assertEqual((box.text, box.anchor, box.active, box.undo, box.redo), (text, start, end, 1, steps_back), "and a cancel none either")
                    box("compose", 1, 0, 1, "1")("commit", text="1")
                    other.type("1")
                    self.assertEqual((box.text, box.anchor, box.active, box.undo, box.redo), (text, start, end, 0, 0))
                    self.assertEqual(box.stands[:5], other.stands[:5])

    def test_a_letter_whose_other_case_is_longer_or_shorter(self):
        """It is drawn in that case, and what is copied and where the caret stands are still those of the text itself."""
        for casing, text, other in ((1, "\u0131b", "IB"), (2, "\u212ab", "kb")):
            with self.subTest(text), self.box() as box:
                self.assertNotEqual(len(text.encode()), len(other.encode()))
                want = box("set", text=other)("focus").picture(self.file)
                width = box.x_of(len(other.encode()))
                box("case", casing)("set", text=text)
                self.assertEqual(box.picture(self.file), want)
                self.assertEqual((box.text, box.x_of(len(text.encode()))), (text, width))

    def test_each_clause_has_its_line(self):
        with self.box() as box:
            box("commit", text="aabbcc")
            plain = box.picture(self.file)
            box("set")("compose", 6, 2, 4, "aabbcc")
            shown = box.picture(self.file)
            rows = {x: sum(row[x] != other[x] for row, other in zip(shown, plain)) for x in range(LEFT + INSIDE, LEFT + 60)}
            edges = [LEFT + box("set", text="aabbcc").x_of(at) for at in (0, 2, 4, 6)]
            for clause, (a, b) in enumerate(zip(edges, edges[1:])):
                self.assertEqual({rows[x] for x in range(round(a) + 3, round(b) - 2)}, {2 if clause == 1 else 1}, clause)
            for edge in edges[1:3]:
                self.assertEqual(min(rows[x] for x in range(round(edge) - 2, round(edge) + 3)), 0, "a gap between two")

    def test_a_text_is_dropped_at_a_place(self):
        """Before, in and after a choice: it goes in where the pointer is, is chosen then, and is one step to undo."""
        for at, want in ((0, "NEWone two three four"), (5, "one tNEWwo three four"), (13, "one two threeNEW four")):
            with self.subTest(at=at), self.box(WORDS) as box:
                box("select", 4, 7)
                box.at("drop", box.x_of(at) + .5, 16)
                self.assertEqual((box.done, box.text), (0, WORDS), "nothing was dropped")
                x = box.x_of(at) + .5
                self.assertEqual(self.drop(box, x, "NEW").done, 1)
                self.assertEqual((box.text, box.chosen, box.anchor), (want, "NEW", at))
                box.key("Z", CTRL)
                self.assertEqual((box.text, box.chosen, box.undo), (WORDS, "two", 0))
                box.key("Y", CTRL)
                self.assertEqual(box.text, want)
        with self.box(WORDS) as box:
            box("select", 4, 7).type("2")
            for name, set_up, text, back in (("read only", ("read_only", 1), "x", ("read_only", 0)), ("disabled", ("on", 0), "x", ("on", 1)), ("full", ("most", 5), "x", ("most", 0)),
                                             ("broken", ("time", 0), b"a\xc3", ("time", 0)), ("no memory", ("fail", 1), "x" * 900, ("fail", 0)), ("beside", ("time", 0), "x", ("time", 0))):
                was = box(*set_up).stands
                self.assertEqual(self.drop(box, 30, text, 200 if name == "beside" else 16).done, 0, name)
                self.assertEqual(box(*back).stands, was, name)
            was = box("no_digit", 1).stands
            self.assertEqual((self.drop(box, 30, "7").done, box.stands), (0, was), "a refused one leaves the history too")
            self.assertEqual(was[3], 1)
            self.assertEqual((self.drop(box("no_digit")("most", 18), box.x_of(0) + .5, "abcdef").done, box.text), (1, "abone 2 three four"))

    def drop(self, box, x, text, y=16):
        return box("drop", round((LEFT + x) * 64), round((TOP + y) * 64), 0, text)

    def test_the_commands_are_there_for_a_tool_bar(self):
        """Each can be done, and says so, as soon as text, choice, clipboard or history are others, and does what its key does."""
        def bar(*more):
            return [(one[0] == "1", int(one[1:])) for one in box.ask("tool_bar", *more).split()]
        with self.box() as box:
            self.assertEqual([on for on, _ in bar(1)], [False] * 6)
            box.type("ab")
            self.assertEqual(bar(), [(False, 0), (False, 0), (False, 0), (True, 1), (False, 0), (True, 1)])
            box("select", 0, 1)
            self.assertEqual(bar(), [(True, 1), (True, 1), (False, 0), (True, 0), (False, 0), (True, 0)])
            self.assertEqual(box("command", 1).done, 1)
            self.assertEqual(bar()[2], (True, 1), "its own copy")
            box("clip")("clip_changed")
            self.assertEqual(bar()[2], (False, 1), "another program emptied the clipboard")
            box("clip", text="P")("clip_changed")
            self.assertEqual(bar()[2], (True, 1))
            box("command", 2)
            self.assertEqual((box.text, box.anchor), ("Pb", 1))
            box("command", 3)
            self.assertEqual((box.text, box.chosen, [on for on, _ in bar()]), ("ab", "a", [True] * 6))
            box("command", 4)("command", 5)
            self.assertEqual((box.text, box.chosen), ("Pb", "Pb"))
            box("command", 0)
            self.assertEqual((box.text, bytes.fromhex(box.ask("clipped")).decode(), box("command", 0).done), ("", "Pb", 0))
            bar()
            box.type("c")("read_only", 1)
            self.assertEqual([on for on, _ in bar()], [False, False, False, False, False, True])
            box("on")
            self.assertEqual([on for on, _ in bar()], [False] * 6)

    def test_the_scroll_bars(self):
        """None until the program asks; then each is shown, dragged, paged by its track to both ends, held in range and hidden again."""
        long = "\n".join("a line that is much wider than the box that it stands in " * 3 for _ in range(60))
        with self.box(long, 200, 100, lines=0) as box:
            self.assertEqual(box.ask("thumb", 1).split()[2:4], ["0.00", "0.00"])
            box("bars")
            box.at("move", 60, 50)("time", 300)
            for axis, along, offset in ((1, 1, lambda: box.down), (0, 0, lambda: box.across)):
                bar = [float(n) for n in box.ask("parts").split()][20 + 4 * axis:][:4]
                self.assertGreater(bar[2 + along], 60, "it has room along the box")
                box.at("move", bar[0] + bar[2] / 2, bar[1] + bar[3] / 2)("time", 1200)
                box.at("move", bar[0] + bar[2] / 2, bar[1] + bar[3] / 2)("time", 600)
                x, y, w, h, shown = map(float, box.ask("thumb", axis).split())
                self.assertEqual(shown, 2)
                was = box.stands
                middle, start = [x + w / 2, y + h / 2], offset()
                box.at("move", *middle).at("down", *middle)
                middle[along] += 400
                box.at("move", *middle)
                end = offset()
                self.assertGreater(end, start + 100)
                box.at("up", *middle)
                far = [bar[0] + bar[2] / 2, bar[1] + bar[3] / 2]
                for name, track, arrow, last in (("start", bar[along] + 13, bar[along] + 5, 0), ("end", bar[along] + bar[2 + along] - 13, bar[along] + bar[2 + along] - 5, end)):
                    for what, place, most in (("track", track, 200), ("arrow", arrow, 12)):
                        far[along] = place
                        box.at("move", *far)
                        for _ in range(most):
                            before = offset()
                            box.at("down", *far)("time", 32).at("up", *far)("time", 32)
                            if offset() == before:
                                break
                        if what == "track":
                            self.assertLess(abs(offset() - last), 45, "its track pages to the " + name)
                    self.assertAlmostEqual(offset(), last, delta=1, msg="its arrow goes on to the " + name)
                self.assertEqual(box.stands, was, "the text is as it was, and nothing was chosen")
            box("set", text="short")
            self.assertEqual((box.down, box.across), (0, 0))
            box("set", text=long).at("move", 60, 50)("time", 300)
            self.assertNotEqual(box.ask("thumb", 1).split()[3], "0.00")
            box("bars", 2, 2)
            self.assertEqual({float(n) for n in box.ask("parts").split()[22:24]}, {0})
        with self.box("x\n" * 60000, 200, 100, lines=0) as box:  # longer than a bar can count
            box("bars", 2, 0)("select", 0, 0).at("move", 60, 50)("time", 300)
            top = float(box.ask("thumb", 1).split()[1])
            box.key("End", CTRL)("time", 500)
            self.assertGreater(box.down, 1000000)
            self.assertGreater(float(box.ask("thumb", 1).split()[1]), top + 20)

    def test_with_reduced_animation_all_is_there_at_once(self):
        with self.box(LINES, 200, 100, lines=0) as box:
            box("look", 100, 1).at("wheel", 60, 50, -120)("time", 16)
            self.assertAlmostEqual(box.down, 48, delta=1)
            high = box("measure", 200, 0, 100).done
            self.assertGreater(box("look", 150, 1)("measure", 200, 0, 100).done, high)

    def test_a_pen_a_finger_and_a_mouse_in_turn(self):
        with self.box(WORDS) as box:
            x = [box.x_of(at) for at in range(len(WORDS) + 1)]
            box.at("!down", x[4], 16).at("!move", x[7], 16).at("!up", x[7], 16)("time", 700)
            self.assertEqual(box.chosen, "two")
            box.click(x[10], finger="@")("time", 700).click(x[10], finger="@")("time", 700)
            self.assertEqual(box.chosen, "three")
            box.click(x[1])("time", 700)
            self.assertEqual((box.chosen, box.anchor), ("", 1))
            box.at("!move", x[15], 16).at("!down", x[15], 16).at("!up", x[15], 16)("time", 48).at("!down", x[15], 16).at("!up", x[15], 16)("time", 700)
            self.assertEqual(box.chosen, "four")
            was = box.stands
            box.at("!down", x[2], 16, 4).at("!up", x[2], 16, 4)("time", 700)
            self.assertEqual(box.stands, was, "its eraser does nothing")
            box.click(x[5], finger="@")("time", 700)
            self.assertEqual((box.chosen, box.anchor in (4, 7)), ("", True))

    def test_the_clipboard_is_read_again_while_it_grows(self):
        with self.box() as box:
            box("clip", text="grows")("trouble", 7).key("V", CTRL)
            self.assertEqual(box.text, "grows++")
            for text in (b"a\xc3", b"\xff"):
                was = box("trouble")("clip", text=text).stands
                self.assertEqual(box.key("V", CTRL).stands, was)

    def test_a_client_walks_through_the_text(self):
        """By line, by place and by what is seen; it chooses in a read-only box, and not in a disabled one."""
        def reads(at, end=None):
            keys = "line_is rects_are start end count x y wide from seen seen_end at active runs run_end size side rtl".split()
            return dict(zip(keys, map(float, box.ask("reads", at, at + 1 if end is None else end).split())))
        with self.box("\n".join(f"line {n}" for n in range(20)), 200, 100, lines=1) as box:
            box.peer()
            at, lines = 0, []
            while at < len(box.text):
                found = reads(at)
                lines.append(box.text[int(found["start"]):int(found["end"])])
                at = int(found["end"])
            self.assertEqual("".join(lines), box.text)
            self.assertEqual(lines[3], "line 3\n")
            for byte in (0, 3, 8):
                found = reads(byte)
                self.assertEqual((found["count"], found["from"]), (1, byte))
                self.assertAlmostEqual(found["x"], box("select", byte, byte).x - LEFT, delta=.1)
            self.assertEqual(reads(0, 9)["count"], 2)
            self.assertEqual((reads(0)["runs"], reads(0)["run_end"], reads(0)["size"], reads(0)["active"]), (1, len(box.text), 14, 1))
            self.assertEqual(reads(0)["seen"], 0)
            self.assertTrue(20 < reads(0)["seen_end"] < 50)
            self.assertEqual(reads(140)["count"], 0, "what is scrolled away is nowhere")
            last = box.text.index("line 19")
            self.assertEqual(box("show", last, last + 7).done, 1)
            self.assertEqual((reads(last)["count"], reads(0)["count"]), (1, 0))
            self.assertEqual(reads(0)["seen_end"], len(box.text))
            box("show", 7, 8, 1)
            self.assertEqual(reads(0)["seen"], 7)
            for lines, end in (("line 00\nline 01\nline 02", 8), ("line 00\r\nline 01\r\nline 02", 8), ("\nline 01\nline 02", 1)):
                box("set", text=lines)("place", 200, 32, 100)("show", len(box.text), len(box.text))
                self.assertGreater(box.down, 15)
                box("show", 0, end)
                self.assertEqual(box.down, 0, "a line end belongs to the line that it ends")
            self.assertEqual(reads(len(box.text) + 1)["line_is"] != 0, True)
            box("read_only", 1)
            self.assertEqual((box.peer(2, 2, 5)["result"], box.peer()["chosen"], box.peer(1, text="x")["result"] != 0), (0, (2, 5), True))
            box("on")
            self.assertEqual((box.peer(2, 0, 1)["result"] != 0, box.peer()["chosen"]), (True, (2, 5)))

    def test_a_client_is_told_at_which_side_the_lines_stand_and_how_they_are_read(self):
        """At the side where they are painted: left, centre and right are 0, 1 and 2 for UI Automation, and both sides 3. A paragraph at another side is another run."""
        hebrew = "\u05e9\u05dc"
        for rtl, text, sides in ((0, "ab", (0, 1, 2, 3)), (0, hebrew, (2, 1, 2, 3)), (1, "ab", (0, 1, 0, 3)), (1, hebrew, (2, 1, 0, 3))):
            for align, side in enumerate(sides):  # left, centre, right and both, as the program says it
                with self.subTest(rtl=rtl, text=text, align=align), self.box("", 200) as box:
                    box("rtl", rtl)("align", align)("set", text=text)("place", 200, 0, 100).peer()
                    seen = box.ask("reads", 0, len(text.encode())).split()
                    self.assertEqual((int(seen[-2]), int(seen[-5]), int(seen[-1])), (side, 1, text == hebrew))
                    if side < 3:  # and there they are
                        left = float(seen[5])
                        self.assertEqual([left < 40, 40 < left < 120, left > 120].index(True), side)
        for align in (0, 1):  # in the middle all stand alike, but the one of Hebrew is read the other way
            with self.box("", 200, 100, lines=0) as box:
                box("align", align)("set", text=f"ab\ncd\n{hebrew}\nef")("place", 200, 100, 100).peer()
                seen = box.ask("reads", 0, 1).split()
                self.assertEqual((int(seen[-5]), int(seen[-4])), (3, 6))

    def test_what_a_client_selects_is_what_it_saw(self):
        """Its places are of the text with what is composed. Less of that can go in than was shown: what stands behind it is selected still."""
        for places, wants in (((6, 8), "cd"), ((7, 8), "d"), ((0, 2), "ab"), ((1, 7), "bwc"), ((2, 6), "w"), ((4, 5), ""), ((8, 8), "")):
            with self.subTest(places), self.box("abcd") as box:
                box("most", 5)("select", 2, 2)("compose", 4, 0, 1, "wxyz")
                self.assertEqual(box.peer(2, *places)["result"], 0)
                box("time", 0)
                self.assertEqual((box.text, box.chosen), ("abwcd", wants))

    def test_what_is_composed_is_not_lost_without_memory(self):
        """Whatever interrupts it: nothing has happened, it is shown still, the client hears that there was no memory, and the next time it goes in."""
        def client(box):
            said = box.peer(2, 0, 1)["result"]
            box("time", 0)
            return said
        for name, do in (("client", client), ("program", lambda box: box("select", 0, 1)), ("key", lambda box: box.key("Home")), ("all", lambda box: box("do", 5))):
            failed = 0
            for room in range(1, 20):
                with self.subTest(name, room=room), self.box("abcd") as box:
                    box("select", 2, 2)("compose", 200, 0, 1, 200 * "x").peer()
                    shown = box.peer()["value"]
                    box("fail", room)
                    said = do(box)
                    box("fail", 0)
                    if box.text != "abcd":
                        self.assertEqual(box.text, "ab" + 200 * "x" + "cd")
                        break
                    failed += 1
                    self.assertEqual(box.peer()["value"], shown)
                    if name == "client":
                        self.assertNotEqual(said, 0)
                    do(box)
                    self.assertEqual(box.text, "ab" + 200 * "x" + "cd")
            self.assertTrue(failed, name)

    def test_a_refused_edit_is_told_once_with_its_reason(self):
        with self.box("abc") as box:
            box.peer()
            box("most", 3).type("d")
            self.assertEqual(box.peer()["heard"], "n")
            box("most", 5)("clip", text="de").key("End").key("V", CTRL)
            self.assertNotIn("n", box.peer()["heard"], "all of it went in")
            box("clip", text="f").key("V", CTRL)
            self.assertEqual(box.peer()["heard"].count("n"), 1)
            box("most")("no_digit", 1).type("1")
            self.assertEqual((box.text, box.peer()["heard"]), ("abcde", "ns"))  # the choice is put back, as a real one says
            box("no_digit")("clip", text=b"\xff").key("V", CTRL)
            self.assertEqual(box.peer()["heard"], "n")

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

    def test_the_caret_comes_back_into_sight_with_the_focus(self):
        """From behind the button that comes with it and from wherever the wheel took it, but a press leaves the text under it where it is."""
        with self.box("wide words " * 8, width=200) as box:
            box("focus", 1).key("End")
            seen = box.across
            box("focus", 0)
            self.assertLess(box.across, seen - 20)  # the room of the button is the text's
            self.assertEqual(box("focus", 1).across, seen)
        with self.box("\n".join(map(str, range(40))), height=90, lines=1) as box:
            box("focus", 1)("focus", 0).at("wheel", 60, 40, -360)("time", 400)
            down = box.down
            self.assertGreater(down, 40)
            box.at("move", 20, 40).at("down", 20, 40).at("up", 20, 40)
            self.assertEqual((box.down, box.anchor > 5), (down, True))
            box("select", 0, 0)("focus", 0).at("wheel", 60, 40, -360)("time", 400)
            self.assertGreater(box.down, 0)
            self.assertEqual(box("focus", 1)("time", 400).down, 0)

    def test_what_a_screen_reader_gets(self):
        with self.box() as box:
            self.assertEqual(box.peer()["name"], "")
            box("labels", 1, 1, 1)
            box.type("ab")
            seen = box.peer()
            self.assertEqual({key: seen[key] for key in ("is_edit", "on", "fixed", "name", "value", "chosen")},
                             {"is_edit": True, "on": True, "fixed": False, "name": "Header", "value": "ab", "chosen": (2, 2)})
            self.assertEqual(seen["heard"].replace("p", ""), "stvstv")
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

    def test_a_client_is_told_which_way_each_word_is_read(self):
        """A run for each way: a Latin word in Hebrew, a number, and a line of each. The line end goes with its line."""
        shalom = "\u05e9\u05dc\u05d5\u05dd"  # 8 bytes
        for rtl, text, runs in ((0, "one two", "0-7:0"), (0, shalom, "0-8:1"), (1, "", "0-0:1"), (1, shalom + " abc", "0-9:1 9-12:0"), (0, f"a {shalom} b", "0-2:0 2-10:1 10-12:0"),
                                (1, f"{shalom} 12 {shalom}", "0-9:1 9-11:0 11-20:1"), (0, f"ab\n{shalom}\ncd", "0-3:0 3-12:1 12-14:0"), (0, f"a {shalom} 12 b", "0-2:0 2-11:1 11-15:0")):
            with self.subTest(text=text, rtl=rtl), self.box("", 420, 100, lines=1) as box:
                box("rtl", rtl)("set", text=text)("place", 420, 100, 100).peer()
                counted, told, _version, *seen = box.ask("ways").split()
                self.assertEqual((counted, told, " ".join(seen)), ("0", "0", runs))

    def test_a_text_that_has_no_memory_for_its_place_makes_no_answer_up(self):
        """After an edit that could not be laid out a client hears that memory is missing, at each question about places, and all is right again
        with memory. A box that was never laid out has a look and no place."""
        shalom = "\u05e9\u05dc\u05d5\u05dd"
        new, runs, no_memory = f"{shalom} abc {shalom}", "0-9:1 9-12:0 12-21:1", 7
        places = lambda box: [int(result) for result in box.ask("places").split()]
        refused = 0
        with self.box("", 420, 100, lines=1) as box:
            box.peer()
            for room in range(1, 60):
                box("fail", 0)("set", text="one")("place", 420, 100, 100)
                box("fail", room)("set", text=new)
                stale = places(box)
                counted, told, _version, *seen = box.ask("ways").split()
                self.assertIn((told, " ".join(seen)), (("0", runs), ("0", "0-3:0"), (str(no_memory), "")), room)
                if stale[0]:  # not laid out: no question gets an answer
                    refused += 1
                    self.assertEqual((stale, told), ([no_memory] * 5, str(no_memory)), room)
                box("fail", 0)("set", text=new)
                self.assertEqual((places(box), box.ask("ways").split()[3:]), ([0] * 5, runs.split()), room)
            self.assertGreater(refused, 3)
            # What is composed is put into the text for its place, and that needs memory before any line is made.
            box("set", text="one two")("focus", 1)("compose", 1, 0, 1, "yy")
            self.assertEqual(places(box), [0] * 5)
            box("fail", 1)("place", 60, 100, 100)
            self.assertEqual(places(box), [no_memory] * 5)
            box("fail", 0)
            self.assertEqual(places(box), [0] * 5)

    def test_the_number_of_the_text_changes_with_it(self):
        """And with nothing else: not with the caret, a choice, the focus or the size."""
        with self.box("one two", 420) as box:
            box("focus", 1).peer()
            number = lambda: box.ask("ways").split()[2]
            seen = [number()]
            for change in (lambda: box.key("End").type("x"), lambda: box.key("Back"), lambda: box("compose", 1, 0, 1, "y"), lambda: box("compose", 1, 0, 1, "z"), lambda: box("compose"),
                           lambda: box("compose", 1, 0, 1, "y")("commit", text="y"), lambda: box("set", text="four"), lambda: box.peer(1, text="five")):
                change()
                seen.append(number())
                self.assertEqual(len(set(seen)), len(seen))
            for rest in (lambda: box.key("Home"), lambda: box("select", 1, 3), lambda: box("place", 300, 0, 100), lambda: box("focus", 0)):
                rest()
                self.assertEqual(number(), seen[-1])

    def test_what_a_client_selects_is_seen(self):
        """A selection that a client makes is painted as the user's own: in one line, over several, scrolled, and from the right. Without one nothing of it is left."""
        hebrew = "\u05e9\u05dc\u05d5\u05dd ab \u05e2\u05d5\u05dc\u05dd"
        for name, text, more, ranges in (("a line", "one two three", {}, ((4, 7), (0, 13))), ("lines", "one two three four five six seven", {"width": 120, "height": 60, "lines": 1}, ((4, 18), (20, 33))),
                                         ("from the right", hebrew, {"rtl": True}, ((4, 11), (0, 8)))):
            with self.subTest(name), self.box("", more.get("width", 420), more.get("height", 0), more.get("lines")) as box:
                if more.get("rtl"):
                    box("rtl", 1)("place", 420, 0, 100)
                box("set", text=text)("focus", 1)("time", 600)
                seen = []
                for a, b in ranges:
                    box("select", a, b)("time", 600)
                    own, down = box.picture(self.file), box.down
                    box("select", 0, 0)("time", 600)
                    none = box.picture(self.file)
                    self.assertEqual(box.peer(2, a, b)["result"], 0)
                    box("time", 600)
                    self.assertEqual((box.peer()["chosen"], box.down), ((a, b), down))
                    self.assertTrue(box.picture(self.file) == own != none)
                    self.assertEqual(box.peer(2, 0, 0)["result"], 0)
                    self.assertTrue(box("time", 600).picture(self.file) == none)
                    seen.append(own)
                self.assertNotEqual(*seen)

    def test_a_client_hears_of_each_change_once(self):
        """A choice, a text and a value, in that order as WinUI tells them, for a new text; a choice alone for another one; the focus when it comes; and nothing
        for what an input method only shows."""
        what = {"a letter": (lambda box: box.type("y"), "stv"), "Back": (lambda box: box.key("Back"), "stv"), "Left": (lambda box: box.key("Left"), "s"),
                "Shift and Home": (lambda box: box.key("Home", SHIFT), "s"), "a click": (lambda box: box.at("down", 40, 16).at("up", 40, 16), "s"),
                "a drag": (lambda box: box.at("down", 30, 16).at("move", 60, 16).at("up", 60, 16), "ss"), "a finger": (lambda box: box.at("@down", 40, 16)("time", 32).at("@up", 40, 16), "s"),
                "the clear button": (lambda box: box.at("down", 404, 16).at("up", 404, 16), "stv"), "a drop": (lambda box: box("drop", 100 * 64, 56 * 64, 0, "dd"), "stv"),
                "what is composed": (lambda box: box("compose", 1, 0, 1, "y"), "c"), "a cancel": (lambda box: box("compose", 1, 0, 1, "y")("compose"), "cc"),
                "a commit": (lambda box: box("compose", 1, 0, 1, "y")("commit", text="y"), "csdv"), "a commit by leaving": (lambda box: box("compose", 1, 0, 1, "y")("focus", 0), "csdv"),
                "leaving": (lambda box: box("focus", 0), ""), "coming back": (lambda box: box("focus", 0)("focus", 1), "f"),
                "the text of the program": (lambda box: box("set", text="new"), "stv"), "the choice of the program": (lambda box: box("select", 0, 1), "s"),
                "the same choice": (lambda box: box("select", 8, 8), ""), "a refused letter": (lambda box: box("no_digit", 1).type("1"), "ns")}
        entries = {"Paste": ("stv", 0), "Undo": ("stv", 0), "Select All": ("s", 0), "Cut": ("stv", 1), "Copy": ("", 1), "Redo": ("stv", 2)}
        for name, (do, hears) in what.items():
            with self.subTest(name), self.box("abc def") as box:
                box("focus", 1).key("End").type("x").peer()
                do(box)
                self.assertEqual((box.peer()["heard"], box("time", 600).peer()["heard"]), (hears, ""))
        for name, (hears, state) in entries.items():
            for by_menu in (0, 1):
                with self.subTest(name, by_menu=by_menu), self.box("abc def") as box:
                    box("focus", 1)("clip", text="P").key("End").type("x")
                    if state:
                        box("do", 5 if state == 1 else 3)
                    if by_menu:
                        box("shows_menu", 1).key("F10", SHIFT)
                    box.peer()
                    if by_menu:
                        box("in_menu", 0, box.seen()["menu"].index(name))
                    else:
                        box("do", ("Cut", "Copy", "Paste", "Undo", "Redo", "Select All").index(name))
                    self.assertEqual(box.peer()["heard"], hears)

    def test_a_client_is_given_what_an_input_method_makes(self):
        with self.box("abc", 200) as box:
            box("focus", 1).key("End")
            box.peer()
            for do, told in (lambda: box("compose", 1, 0, 1, "ka"), "ka"), (lambda: box("compose", 1, 0, 1, "kan"), "kan"), (lambda: box("commit", text="KAN"), "KAN"), \
                    (lambda: box("compose", 1, 0, 1, "x"), "x"), (lambda: box("compose"), ""):
                do()
                self.assertEqual(box.ask("composed_told"), f"[{told}]")
            self.assertEqual(box.text, "abcKAN")
            box("most", 8)
            box("commit", text="12345")
            self.assertEqual((box.text, box.ask("composed_told")), ("abcKAN12", "[12]"))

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

    def test_a_client_ends_the_box_or_its_peer_when_it_hears_something(self):
        """Whatever the box says of itself, whoever hears it may destroy it or take its peer away."""
        for name, letter, change in (("off", "p", lambda box: box("on")), ("off, not focused", "p", lambda box: box("focus")("on")), ("moved", "p", lambda box: box("place", 380, 0, 100)), ("renamed", "p", lambda box: box("labels", 1, 1, 1)),
                                     ("focus", "f", lambda box: box("focus", 1)), ("typed", "t", lambda box: box("char", 97)), ("chosen", "s", lambda box: box("select", 0, 3))):
            for ends in (True, False):
                with self.subTest(name, ends=ends), self.box(WORDS) as box:
                    if letter == "f":
                        box("focus")
                    box.peer()
                    box("hears", ord(letter), not ends)
                    box.left = None
                    change(box)
                    self.assertEqual(box.left is not None, ends)
                    if not ends:
                        self.assertIn("z", box("on", 1)("focus", 1).type("z").text, "the box goes on without it")

    def test_the_program_does_something_in_its_own_answer(self):
        """In each of its answers (its rule, a selection, a text, the menu) and with each way to change the text, the program may close the box,
        set another text, take a step back, commit, switch the box off or select. What it did stands: the edit that it was asked about does
        not come on top of it, and nothing is read or written that is gone."""
        END, SET, UNDO, COMMIT, OFF, SELECT = range(6)
        nothing = lambda box: box
        changes = {  # what comes before it, the change, and what the box holds after it when nobody interferes
            "type": (nothing, lambda box: box("char", 97), ("a1 two three four", 1, 1)),
            "over": (lambda box: box("key", KEYS["Insert"])("select", 1, 1), lambda box: box("char", 97), ("oae1 two three four", 2, 2)),
            "paste": (nothing, lambda box: box("key", ord("V"), CTRL), ("PP1 two three four", 2, 2)),
            "back": (nothing, lambda box: box("key", 8), ("1 two three four", 0, 0)),
            "cut": (nothing, lambda box: box("do", 0), ("1 two three four", 0, 0)),
            "set": (nothing, lambda box: box("set", text="other"), ("other", 0, 0)),
            "commit": (nothing, lambda box: box("commit", text="x"), ("x1 two three four", 1, 1)),
            "leave": (lambda box: box("compose", 1, 0, 1, "x"), lambda box: box("focus", 0), ("x1 two three four", 1, 1)),
            "drop": (nothing, lambda box: box("drop", 100 * 64, 56 * 64, 0, "dd"), ("one1 twddo three four", 7, 9)),
            "clear": (lambda box: box.at("move", 404, 16).at("down", 404, 16), lambda box: box.at("up", 404, 16), ("", 0, 0)),
            "undo": (nothing, lambda box: box("do", 3), (WORDS, 3, 3)),
            "redo": (lambda box: box("do", 3), lambda box: box("do", 4), ("one1 two three four", 4, 4))}
        for name, (before, change, (text, anchor, active)) in changes.items():
            for where in "ast":
                for what in (END, SET, UNDO, COMMIT, OFF, SELECT):
                    with self.subTest(change=name, where=where, what=what), self.box(WORDS) as box:
                        box("clip", text="PP")("focus", 1)("select", 3, 3)("char", 49)("select", 0, 3)
                        before(box).ask("told")
                        had, start, end = box.text, box.anchor, box.active
                        box("answers", ord(where), what)
                        box.left = None
                        change(box)
                        told = box.ask("told").strip("[]")
                        self.assertEqual(box.left, 0 if what == END else None)
                        if what == END:
                            self.assertEqual(told[told.index(where):], where, "an ended box tells nothing more")
                            continue
                        stood = (had, start, end) if where == "a" else (text, anchor, active)
                        now, low, high = stood
                        if what == SET:
                            want = "nested", 0, 0
                        elif what == SELECT:
                            want = now, 0, 0
                        elif what == COMMIT:
                            want = now[:low] + "zz" + now[high:], low + 2, low + 2
                        elif what == OFF:
                            want = text, anchor, active
                        elif name == "redo" and where == "a":
                            want = text, anchor, active  # there is nothing to take back yet, and so the step goes on
                        elif where == "a" or name in ("type", "over"):
                            want = WORDS, 3, 3
                        elif name in ("set", "clear", "undo"):
                            want = stood  # there is no step to take back
                        elif name == "redo":
                            want = WORDS, 3, 3
                        else:
                            want = had, start, end
                        self.assertEqual((box.text, box.anchor, box.active), want)
                        self.assertEqual(f"{told}{box.undo}{box.redo}", TOLD[name]["ast".index(where)].split()[what - 1])
                        self.assertEqual(box("time", 16).ask("told"), "[]", "nothing comes later")
                        self.assertEqual(box.seen()["state"] == "Disabled", what == OFF)
        for what in (END, SET, UNDO, COMMIT, OFF, SELECT):
            with self.subTest(menu=what), self.box(WORDS) as box:
                box("select", 0, 3).ask("told")
                box("answers", ord("m"), what)
                box.left = None
                box.key("F10", SHIFT)
                self.assertEqual(box.left, 0 if what == END else None)
                self.assertEqual(box.ask("told"), {END: "[m]", SET: "[mast]", COMMIT: "[mast]", SELECT: "[ms]"}.get(what, "[m]"))
                if what != END:  # the menu is asked for before anything changes, so that what it did is all there is
                    self.assertEqual((box.undo, box.redo, box.seen()["state"] == "Disabled"), (what == COMMIT, 0, what == OFF))
                    self.assertEqual((box.text, box.anchor, box.active), {SET: ("nested", 0, 0), COMMIT: ("zz" + WORDS[3:], 2, 2), SELECT: (WORDS, 0, 0)}.get(what, (WORDS, 0, 3)))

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
