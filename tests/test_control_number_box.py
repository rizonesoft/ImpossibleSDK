"""ui/controls/number_box.c on the kit's engine: what the recording of a real one in tests/test_number_trace.py does not show. Fingers, places,
a language from the right, a program that destroys it, and too little memory."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built
from test_control_text_box import CTRL, KEYS, hexed

HIDDEN, COMPACT, INLINE = 0, 1, 2
FAR = {"-1.7976931348623157E+308", "1.7976931348623157E+308"}  # what a real one has for no limit


def written(value):
    if value is None or value in FAR:
        return "none"
    sign, number, power = Decimal(value).as_tuple()
    return f"{'-' if sign else ''}{''.join(map(str, number))}e{power}"


def read(value):
    return None if value is None else Decimal(value)


class NumberBox:
    """One box in tests/fixtures/number_box.c. Each command gives what the box holds after it."""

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

    def __call__(self, word, *values):
        try:
            self.pipe.stdin.write(" ".join([word, *map(str, values)]) + "\n")
            self.pipe.stdin.flush()
            line = self.pipe.stdout.readline()
        except BrokenPipeError:
            line = ""
        if not line:
            raise AssertionError(f"the driver ended with {self.pipe.wait(60)} at {word} {values}")
        self.is_ = json.loads(line)
        for name in ("text",):
            if name in self.is_:
                self.is_[name] = bytes.fromhex(self.is_[name]).decode()
        if "value" in self.is_:
            self.is_["value"] = read(self.is_["value"])
        self.is_["events"] = [(read(a), read(b), *rest) for a, b, *rest in self.is_.get("events", [])]
        return self.is_

    def typed(self, text):
        return self("typed", hexed(text) or "-")

    def number(self, word, *values):
        return self(word, *(written(None if v is None else str(v)) for v in values))

    def key(self, name, mods=0):
        """Down and up again; the events of both."""
        first = self("key", KEYS.get(name) or ord(name), mods)
        if not first["used"] and name == "Tab":
            self("focus", 0)
            return self.is_
        self("keyup", KEYS.get(name) or ord(name), mods)
        self.is_["events"] = first["events"] + self.is_["events"]
        return self.is_

    def enter(self, text):
        self.typed(text)
        self("select", len(text.encode()), len(text.encode()))
        return self.key("Enter")

    def mouse(self, word, x, y):
        return self(word, round(x * 64), round(y * 64))

    def hold(self, up, ms, finger=""):
        """Hold a button of its two so long, from a tick of Windows' clock on: every 125 ms one falls on a whole millisecond."""
        left, top, right, bottom = self.is_["up_at" if up else "down_at"]
        x, y = (left + right) / 2, (top + bottom) / 2
        if not finger:
            self.mouse("move", x, y)
        self("time", -self.is_["now"] % 125)
        events = self.mouse(finger + "down", x, y)["events"]
        since = self.is_["now"]
        events += self("time", ms)["events"]
        events += self.mouse(finger + "up", x, y)["events"]
        self.is_["events"] = [(a, b, at - since) for a, b, at in events]
        return self.is_

    def rules(self, rules):
        self("rules", int(rules["wrap"]), int(rules["sums"]), int(not rules["keep"]))
        self("limits", written(rules["min"]), written(rules["max"]))
        self("steps", written(rules["small"]), written(rules["large"]))
        return self("buttons", rules["buttons"])


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe, cls.picture = built("number_box", folder.name), pathlib.Path(folder.name) / "picture"


class Control(Built):
    def test_places(self):
        """NumberBox.xaml: a column of 72 with two buttons of 32 and margins of 4, a sign of 12 before a margin of 8, a pop-up of 50 by 90."""
        with NumberBox(self.exe) as box:
            is_ = box("buttons", INLINE)
            self.assertEqual((is_["up_at"], is_["down_at"]), ([188, 44, 220, 68], [224, 44, 256, 68]))
            self.assertEqual(is_["content"][2], 260 - 72 - 1)
            is_ = box("rtl", 1)
            self.assertEqual((is_["up_at"], is_["down_at"]), ([80, 44, 112, 68], [44, 44, 76, 68]))
            self.assertEqual(is_["content"][0], 40 + 72 + 1)
            is_ = box("buttons", COMPACT)
            self.assertEqual((is_["sign_at"], is_["popup"]), ([48, 50, 60, 62], [0, 0, 0, 0]))
            is_ = box("focus", 1)
            self.assertEqual(is_["popup"], [40 + 21 - 50, 13, 40 + 21, 103])
            is_ = box("rtl", 0)
            self.assertEqual((is_["sign_at"], is_["popup"]), ([240, 50, 252, 62], [260 - 21, 13, 260 - 21 + 50, 103]))
            self.assertEqual((is_["up_at"], is_["down_at"]), ([246, 20, 282, 56], [246, 60, 282, 96]))
            out = is_["popup_ink"]
            self.assertTrue(out[0] < 239 and out[1] < 13 and out[2] > 289 and out[3] > 103)
            is_ = box("room", 0, 30, 250, 100)
            self.assertEqual(is_["popup"], [200, 30, 250, 120])  # too high for it: the upper button stays in reach
            self.assertEqual(box("buttons", HIDDEN)["content"][2], 259)

    def test_the_clear_button_stands_left_of_the_buttons(self):
        with NumberBox(self.exe) as box:
            box("buttons", INLINE), box("value", "5e0")
            is_ = box("focus", 1)
            self.assertEqual((is_["clear"], is_["clear_at"]), (1, [188 - 40, 40, 188, 72]))
            box.mouse("down", 168, 56)
            is_ = box.mouse("up", 168, 56)
            self.assertEqual((is_["text"], is_["value"]), ("", 5))
            self.assertEqual(box.key("Enter")["value"], None)

    def test_the_pointer_over_the_buttons_is_not_over_the_text(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", INLINE)
            self.assertEqual(box.mouse("move", 60, 56)["states"], ["PointerOver", "Normal", "Normal"])
            self.assertEqual(box.mouse("move", 204, 56)["states"], ["Normal", "PointerOver", "Normal"])
            self.assertEqual(box.mouse("down", 204, 56)["states"], ["Normal", "Pressed", "Normal"])
            self.assertEqual((box.is_["value"], box.is_["focused"]), (6, 0))
            self.assertEqual(box.mouse("move", 60, 56)["states"], ["Normal", "Pressed", "Normal"])  # held outside, as RepeatButton::OnPointerMoved leaves it
            self.assertEqual(box("time", 900)["events"], [])
            self.assertEqual(box.mouse("up", 60, 56)["states"][1], "Normal")
            self.assertEqual(box.mouse("move", 240, 56)["states"], ["Normal", "Normal", "PointerOver"])
            self.assertEqual(box("leave")["states"], ["Normal", "Normal", "Normal"])
            # Between the buttons nothing is pressed, and the text does not get the caret.
            box.mouse("down", 222, 56)
            self.assertEqual((box.is_["value"], box.is_["focused"], box.is_["used"]), (6, 0, 1))
            box.mouse("up", 222, 56)

    def test_a_click_into_the_text_takes_all_of_it(self):
        with NumberBox(self.exe) as box:
            box("value", "1234e0"), box.mouse("move", 60, 56)
            is_ = box.mouse("down", 60, 56)
            self.assertEqual((is_["focused"], is_["at"], is_["length"]), (1, 0, 4))
            box.mouse("up", 60, 56)
            box("time", 600), box.mouse("down", 200, 56)
            self.assertEqual((box.is_["at"], box.is_["length"]), (4, 0))  # the second one places the caret
            box.mouse("up", 200, 56)

    def test_a_finger(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", INLINE)
            for x, y, value in ((181, 56, 6), (219, 37, 7), (221, 75, 6), (259, 56, 5)):  # 40 by 40 for each
                box.mouse("@down", x, y)
                is_ = box.mouse("@up", x, y)
                self.assertEqual((is_["value"], is_["states"], is_["focused"]), (value, ["Normal"] * 3, 0))
            self.assertEqual(len(box.hold(True, 1200, "@")["events"]), 16)
            box("buttons", COMPACT), box("focus", 1), box.number("value", 5)
            for x, y, value in ((240, 14, 6), (288, 57, 7), (240, 59, 6), (288, 102, 5)):
                box.mouse("@down", x, y)
                self.assertEqual(box.mouse("@up", x, y)["value"], value)
            box.mouse("@down", 260, 30), box("@cancel", 260 * 64, 30 * 64)
            self.assertEqual(box("time", 1200)["events"], [])

    def test_a_finger_on_the_button_that_empties_the_text(self):
        """It stands beside the two others, and each press goes to the one it is on."""
        for rtl in (0, 1):
            with NumberBox(self.exe) as box:
                box("rtl", rtl), box("buttons", INLINE), box("focus", 1)
                for x, text in ((149, ""), (184, ""), (187, ""), (189, "6"), (222, "6"), (225, "4"), (259, "4")):
                    box("value", "5e0"), box("time", 600)
                    self.assertEqual(box.is_["clear"], 1)
                    with self.subTest(rtl=rtl, x=x):
                        box.mouse("@down", 300 - x if rtl else x, 56)
                        self.assertEqual(box.mouse("@up", 300 - x if rtl else x, 56)["text"], text)

    def test_a_held_button_waits_while_the_pointer_is_away(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", INLINE), box.mouse("move", 200, 56), box.mouse("down", 200, 56)
            self.assertEqual(box("time", 700)["value"] > 7, True)
            was = box("leave", 0, 0)["value"]
            self.assertEqual((box("time", 2000)["value"], box.is_["states"][1]), (was, "Pressed"))
            box.mouse("move", 200, 56)
            self.assertGreater(box("time", 200)["value"], was)
            box.mouse("up", 200, 56)

    def test_what_is_being_composed_counts_before_a_step(self):
        for step in (lambda box: box("wheel", 60 * 64, 56 * 64, 120), lambda box: box.mouse("down", 200, 56), lambda box: box.mouse("@down", 200, 56)):
            with NumberBox(self.exe) as box:
                box("value", "5e0"), box("buttons", INLINE), box("focus", 1), box("select", 0, 1), box("compose", hexed("12"))
                step(box)
                self.assertEqual((box.is_["value"], box.is_["text"]), (13, "13"))

    def test_the_popup_is_there_with_the_focus_and_takes_all_presses(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", COMPACT)
            self.assertFalse(box.is_["open"])
            self.assertTrue(box("focus", 1)["open"])
            box.mouse("down", 242, 16)  # its edge, beyond both buttons
            self.assertEqual((box.is_["used"], box.is_["value"]), (1, 5))
            box.mouse("up", 242, 16)
            self.assertEqual(box("wheel", 260 * 64, 90 * 64, 120)["value"], 6)
            self.assertEqual(box("wheel", 300 * 64, 200 * 64, 120)["value"], 6)
            box.mouse("move", 260, 30), box.mouse("down", 260, 30)
            is_ = box("focus", 0)  # a held button does not go on without it
            self.assertEqual((is_["open"], is_["popup_ink"], box("time", 1200)["events"]), (False, [0, 0, 0, 0], []))

    def test_compact_density(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", INLINE)
            self.assertEqual((box("density", 2)["done"], box("density", 1)["done"]), (0, 1))
            is_ = box("place", 220, 0, 100)
            self.assertEqual((is_["box"], is_["up_at"]), ([40, 40, 260, 64], [188, 44, 220, 60]))
            for x, y, value in ((181, 33, 6), (259, 71, 5)):  # a finger still finds 40 by 40
                box.mouse("@down", x, y)
                self.assertEqual(box.mouse("@up", x, y)["value"], value)

    def test_a_finger_in_the_compact_popup_of_the_compact_density(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("density", 1), box("buttons", COMPACT), box("place", 220, 0, 100), box("focus", 1)
            left, top, right, bottom = box.is_["popup"]
            self.assertTrue(right - left >= 40 and bottom - top >= 80)
            middle = (box.is_["up_at"][3] + box.is_["down_at"][1]) / 2
            for x, y, value in ((left + 1, top + 1, 6), (right - 1, middle - 1, 7), (left + 1, middle + 1, 6), (right - 1, bottom - 1, 5)):
                box.mouse("@down", x, y)
                self.assertEqual(box.mouse("@up", x, y)["value"], value)

    def test_a_pen(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", INLINE), box.mouse("^down", 204, 56)
            self.assertEqual((box.mouse("^up", 204, 56)["value"], box.is_["focused"]), (6, 0))
            box.mouse("^down", 181, 56)  # it presses what it points at, and beside the button nothing
            self.assertEqual(box.mouse("^up", 181, 56)["value"], 6)
            self.assertEqual(box.mouse("^move", 204, 56)["states"], ["Focused", "PointerOver", "Normal"])
            self.assertEqual(box.mouse("^move", 60, 56)["states"], ["Focused", "Normal", "Normal"])
            box.mouse("^move", 240, 56)
            self.assertEqual(box("^leave")["states"], ["Focused", "Normal", "Normal"])
            box("new"), box("value", "5e0"), box("buttons", INLINE), box.mouse("^down", 240, 56), box("^cancel", 240 * 64, 56 * 64)
            self.assertEqual((box("time", 1200)["events"], box("^leave")["states"][2]), ([], "Normal"))
            before = box.is_["value"]
            for flags in (1, 4):  # with its button held, and with its other end, it presses nothing
                box("^down", 204 * 64, 56 * 64, flags), box("^up", 204 * 64, 56 * 64)
                self.assertEqual((before, box.is_["value"], box.is_["states"][1]), (4, 4, "Normal"))

    def test_limits(self):
        with NumberBox(self.exe) as box:
            box.number("value", 50)
            is_ = box.number("limits", 0, 10)
            self.assertEqual((is_["value"], is_["text"], len(is_["events"]), is_["up"], is_["down"]), (10, "10", 1, 0, 1))
            box.number("limits", 8, 3)  # both are others: the maximum gives way
            self.assertEqual((box.is_["value"], box.is_["limits"]), (8, ["8e0", "8e0"]))
            self.assertEqual(box.number("limits", 8, 3)["limits"], ["3e0", "3e0"])  # the minimum is as before, so it follows
            self.assertEqual(box.number("limits", 9, 3)["limits"], ["9e0", "9e0"])
            box.number("limits", None, 5)
            self.assertEqual((box.is_["value"], box.is_["down"]), (5, 1))
            box("focus", 1), box("rules", 1, 0, 0)
            self.assertEqual(box.key("Up")["value"], 5)  # it wraps around to no limit nowhere
            box("limits", "none", "none"), box.number("value", "9e39")
            self.assertEqual(box.number("step_by", "9e39")["value"], Decimal("9e39"))

    def test_a_text_that_is_still_typed_stays_while_the_limits_change(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("focus", 1), box.typed("7")
            self.assertEqual(box.number("limits", 0, 10)["text"], "7")
            self.assertEqual(box("focus", 0)["value"], 7)

    def test_an_input_method_keeps_the_keys(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("focus", 1), box("select", 0, 1), box("compose", hexed("12"))
            for key in ("Enter", "Escape"):
                box("key", KEYS[key])
                self.assertEqual((box("keyup", KEYS[key])["value"], box.is_["events"]), (5, []))
            self.assertEqual((box("key", KEYS["Up"])["value"], box.is_["used"], box.is_["text"]), (13, 1, "13"))  # as with the wheel

    def test_the_user_writes_numbers_in_another_way_now(self):
        german = "form", *map(hexed, (",", ".", "-", ",".join("0123456789"))), 3, 3
        english = "form", *map(hexed, (".", ",", "-", ",".join("0123456789"))), 3, 3
        with NumberBox(self.exe) as box:
            box.number("value", "1.5"), box.number("limits", "0.5", 10), box("labels", hexed("Width"), "-", "-"), box("peer")
            box(*german)
            self.assertEqual((box("format")["text"], box.is_["used"], box.is_["paint"], box.is_["events"]), ("1,5", 0, 1, []))
            self.assertEqual(box("peer")["peers"][1][1], "Width Minimum 0,5 Maximum 10")
            box("focus", 1), box(*english)
            self.assertEqual(box("format")["text"], "1.5")  # what nobody typed follows even while it has the focus
            box.typed("2,"), box(*german), box("format")
            self.assertEqual(box.is_["text"], "2,")  # what is being typed does not
            self.assertEqual((box("focus", 0)["value"], box.is_["text"]), (2, "2"))
            box("rules", 0, 0, 1), box("focus", 1), box.typed("abc"), box("focus", 0), box(*english)
            self.assertEqual((box("format")["text"], box.is_["value"]), ("abc", 2))

    def test_a_number_with_more_digits_than_are_shown_stays_the_same(self):
        """A real one reads its own text back, which makes 12345678900 of 12345678901 without any edit."""
        for value, text, up in (("12345678901", "12345678900", "12345678902"), ("0.123456789123", "0.1234567891", "1.123456789123")):
            for leave in (lambda b: b.key("Enter"), lambda b: b("focus", 0), lambda b: b("validate"), lambda b: b.key("Escape")):
                with NumberBox(self.exe) as box, self.subTest(value=value):
                    self.assertEqual(box.number("value", value)["text"], text)
                    box("focus", 1)
                    is_ = leave(box)
                    self.assertEqual((is_["value"], is_["text"], is_["events"]), (Decimal(value), text, []))
                    box("focus", 1)
                    is_ = box.key("Up")
                    self.assertEqual((is_["value"], [e[:2] for e in is_["events"]]), (Decimal(up), [(Decimal(value), Decimal(up))]))
                    box("focus", 1), box("select", 0, 1), box("char", ord("9"))  # an edit counts as it stands
                    self.assertEqual(box.key("Enter")["value"], Decimal("9" + box.is_["text"][1:]))

    def test_the_same_letters_typed_again_are_an_edit(self):
        """Who replaces the shown 12345678900 by just that wants that number, and not the 12345678901 that it was short for."""
        def paste(box):
            box("clip", hexed("12345678900")), box.key("V", CTRL)
        def keys(box):
            for digit in "12345678900":
                box("char", ord(digit))
        for replace in (keys, paste, lambda b: b.typed("12345678900")):
            for leave in (lambda b: b.key("Enter"), lambda b: b("focus", 0), lambda b: b("validate")):
                with NumberBox(self.exe) as box:
                    box.number("value", "12345678901"), box("focus", 1), box.key("A", CTRL), replace(box)
                    self.assertEqual((box.is_["text"], box.is_["value"]), ("12345678900", 12345678901))
                    is_ = leave(box)
                    self.assertEqual((is_["value"], is_["text"], [e[:2] for e in is_["events"]]), (12345678900, "12345678900", [(12345678901, 12345678900)]))

    def test_a_number_that_became_too_large_is_not_taken(self):
        with NumberBox(self.exe) as box:
            box("value", "7e0"), box("focus", 1), box.typed("5")
            for number in ("1e40", "9e40", "none"):
                is_ = box("value", number)
                self.assertEqual((is_["done"], is_["value"], is_["text"], is_["events"]), (0, 7, box.is_["text"], []))
            self.assertIn("5", box.is_["text"])
            is_ = box("clear")
            self.assertEqual((is_["value"], is_["text"], [e[:2] for e in is_["events"]]), (None, "", [(7, None)]))
            self.assertEqual((box("value", "8e0")["done"], box.is_["value"]), (1, 8))

    def test_the_clipboard_and_undo(self):
        with NumberBox(self.exe) as box:
            box("value", "1234e0"), box("focus", 1), box.key("C", CTRL), box.key("End"), box.key("V", CTRL)
            self.assertEqual((box.is_["text"], box.is_["value"], box.is_["events"]), ("12341234", 1234, []))  # not before Enter
            self.assertEqual((box.key("Z", CTRL)["text"], box.key("Y", CTRL)["text"]), ("1234", "12341234"))
            box.key("Z", CTRL)
            self.assertEqual((box.key("Enter")["value"], box.is_["events"]), (1234, []))
            box("clip", hexed("5+5")), box.key("A", CTRL), box.key("V", CTRL)
            self.assertEqual((box.key("Enter")["value"], box.is_["text"]), (1234, "1234"))  # no sum without its rule
            box("rules", 0, 1, 0), box.key("A", CTRL), box.key("V", CTRL)
            self.assertEqual((box.key("Enter")["value"], box.is_["text"], len(box.is_["events"])), (10, "10", 1))
            box("clip", hexed("9\r\n8")), box.key("A", CTRL), box.key("V", CTRL)
            self.assertEqual(box("focus", 0)["value"], 9)  # its text has one line
            box("focus", 1), box.key("A", CTRL), box.key("X", CTRL)
            self.assertEqual((box.is_["text"], box("focus", 0)["value"]), ("", None))

    def test_what_an_input_method_commits(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("focus", 1), box("compose", hexed("\uff17"))
            self.assertEqual((box.is_["text"], box.is_["value"]), ("5", 5))
            box("compose", "-")  # and gives it up
            self.assertEqual((box.is_["text"], box.key("Enter")["value"], box.is_["events"]), ("5", 5, []))
            box.key("A", CTRL), box("compose", hexed("7"))
            self.assertEqual(box("commit", hexed("78"))["text"], "78")
            self.assertEqual((box.key("Enter")["value"], len(box.is_["events"])), (78, 1))
            box.key("A", CTRL), box("compose", hexed("6"))
            self.assertEqual(box("focus", 0)["value"], 6)  # what was shown is kept with the focus gone

    def test_the_focus_comes_by_keys_and_there_is_one_stop(self):
        with NumberBox(self.exe) as box:
            for buttons in (HIDDEN, COMPACT, INLINE):
                box("buttons", buttons)
                for way in (0, 1, 2):
                    self.assertEqual(box("reach", way)["done"], 1, (buttons, way))  # Tab, Shift+Tab and the access key of its label

    def test_animations_that_the_user_turned_off(self):
        """The buttons fade to their colors in WinUI, and here. Without animations each is there at once; the text has none at any time."""
        with NumberBox(self.exe, self.picture) as box:
            box("value", "5e0")
            for still in (0, 1):
                faded = set()
                for buttons in (COMPACT, INLINE):
                    box("still", still), box("buttons", buttons)
                    for word, *values in (("focus", 1), ("move", 250 * 64, 56 * 64), ("leave",), ("move", 250 * 64, 35 * 64), ("leave",), ("focus", 0), ("on", 0), ("on", 1)):
                        box(word, *values), box("paint")
                        first = self.picture.read_bytes()
                        for wait in (40, 100):
                            box("time", wait), box("paint")
                            if first != self.picture.read_bytes():
                                faded.add((buttons, word))
                    box("focus", 0)
                self.assertEqual(faded, set() if still else {(COMPACT, "move"), (COMPACT, "leave"), (INLINE, "move"), (INLINE, "leave"), (INLINE, "on")})
            box("still", 1), box("move", 240 * 64, 56 * 64), box("still", 0), box("leave"), box("time", 20), box("still", 1)
            box("paint")  # turned off in the middle of one
            first = self.picture.read_bytes()
            box("time", 100), box("paint")
            self.assertEqual(first, self.picture.read_bytes())

    def test_disabled(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", COMPACT), box("focus", 1), box.typed("7")
            is_ = box("on", 0)
            self.assertEqual((is_["value"], is_["open"], is_["up"], is_["down"], is_["focused"], is_["states"]), (7, 0, 0, 0, 0, ["Disabled"] * 3))
            for word in (("key", KEYS["Up"]), ("keyup", KEYS["Enter"]), ("wheel", 60 * 64, 56 * 64, 120), ("down", 60 * 64, 56 * 64), ("up", 60 * 64, 56 * 64)):
                self.assertEqual((box(*word)["used"], box.is_["value"]), (0, 7))
            self.assertEqual(box("activate")["done"], 0)
            self.assertEqual(box("on", 1)["up"], 1)
            is_ = box("activate")
            self.assertEqual((is_["done"], is_["open"], is_["length"]), (1, 1, 1))

    def test_a_program_that_sets_or_destroys_it_in_its_own_callback(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("focus", 1), box("end_at", 1, 1)
            is_ = box.key("Up")
            self.assertEqual((is_["value"], is_["text"], [e[:2] for e in is_["events"]]), (3, "3", [(5, 6)]))
            moves = {"key": lambda: box("key", KEYS["Up"]), "enter": lambda: (box.typed("9"), box("keyup", KEYS["Enter"])),
                     "focus": lambda: (box.typed("9"), box("focus", 0)), "lost": lambda: (box.typed("9"), box("lost")), "wheel": lambda: box("wheel", 60 * 64, 56 * 64, 120),
                     "press": lambda: (box("buttons", INLINE), box.mouse("down", 204, 56)), "touch": lambda: (box("buttons", INLINE), box.mouse("@down", 204, 56)),
                     "off": lambda: (box.typed("9"), box("on", 0)), "value": lambda: box("value", "9e0"), "limits": lambda: box("limits", "6e0", "9e0"),
                     "held": lambda: (box("buttons", INLINE), box("end_at", 3), box.mouse("down", 204, 56), box("time", 700)),
                     "peer": lambda: (box("buttons", INLINE), box("value", "4e0"), box("end_at", 1), box("step_by", "1e0"))}
            for name, move in moves.items():
                with self.subTest(name):
                    box("new"), box("value", "5e0"), box("focus", 1), box("end_at", 1)
                    if name in ("held", "peer"):
                        box("end_at", 0)
                    move()
                    self.assertEqual(box.is_.get("gone"), 0)

    def test_a_client_of_automation_whose_press_destroys_it(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", INLINE), box("peer"), box("end_at", 1)
            self.assertEqual(len(box("peer", "press", 1)["events"]), 1)
            box("new"), box("value", "5e0"), box("peer"), box("end_at", 1)
            self.assertEqual(len(box("peer", "set", "9e0")["events"]), 1)

    def test_too_little_memory_leaves_a_number_and_its_text(self):
        with NumberBox(self.exe) as box:
            first, second = 8, 11  # with twenty places behind the point
            for room in range(1, 40):
                box("new"), box("value", "5e0"), box("buttons", INLINE), box("focus", 1)
                box("fail", room)  # and no room yet for a text this long
                box("look", 1, 20, 0, "0e0"), box("steps", "3e0", "1e0")
                told = box("key", KEYS["Up"])["events"] + box("key", KEYS["Up"])["events"]
                box("labels", hexed("Width"), "-", "-"), box("paint")
                self.assertEqual([e[:2] for e in told], [(5, first), (first, second)])  # a number needs no memory, its text does
                box("fail", 0)
                self.assertEqual((box.key("Enter")["text"], box.is_["value"], box.is_["events"]), (f"{second}.{0:020}", second, []))
                self.assertEqual((box.key("PageUp")["text"], box.is_["value"]), (f"{second + 1}.{0:020}", second + 1))

    def test_a_text_without_memory_follows_by_itself(self):
        with NumberBox(self.exe) as box:
            for edits in (False, True):
                box("new"), box("value", "5e0"), box("focus", 1), box("fail", 1), box("look", 1, 20, 0, "0e0"), box("value", "8e0")
                self.assertEqual((box.is_["value"], box.is_["text"]), (8, "5"))
                self.assertLessEqual(box.is_["waits"], 250)
                box("time", 250)
                self.assertEqual(box.is_["text"], "5")  # still none
                if edits:  # what the user types there is theirs, and is not written over
                    box("select", 1, 1), box("char", ord("6"))
                    self.assertEqual(box.is_["text"], "56")
                box("fail", 0)
                for _ in range(4):
                    box("time", 250)
                self.assertEqual((box.is_["text"], box.is_["value"]), ("56", 8) if edits else (f"8.{0:020}", 8))
                self.assertEqual(box.key("Enter")["value"], 56 if edits else 8)

    def test_template(self):
        with NumberBox(self.exe) as box:
            is_ = box("template")
            self.assertTrue(is_["there"], "IM_NUMBER_BOX_TEMPLATE_KEY is no key of im_templates")
            self.assertEqual(is_["states"], ["Normal", "Disabled", "SpinButtonsCollapsed", "SpinButtonsVisible", "SpinButtonsPopup", "UpSpinButtonEnabled", "UpSpinButtonDisabled",
                                             "DownSpinButtonEnabled", "DownSpinButtonDisabled"])

    def test_it_asks_for_digits_and_waits_for_nothing_at_rest(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0")
            self.assertEqual((box("time", 400)["scope"], box.is_["waits"]), (3, -1))
            box("buttons", INLINE), box.mouse("move", 204, 56)
            self.assertLessEqual(box.mouse("down", 204, 56)["waits"], 500)
            box.mouse("up", 204, 56), box("leave"), box("time", 400)
            self.assertEqual(box.is_["waits"], -1)

    def test_it_paints_inside_of_what_it_names(self):
        with NumberBox(self.exe, self.picture) as box:
            for theme in (0, 1, 2):
                for scale in (100, 150, 200):
                    for buttons in (HIDDEN, COMPACT, INLINE):
                        with self.subTest(theme=theme, scale=scale, buttons=buttons):
                            box("new"), box("theme", theme), box("place", 220, 32, scale), box("value", "5e0"), box("buttons", buttons)
                            is_ = box("focus", 1)
                            inks = [is_["ink"], is_["popup_ink"]]
                            width = box("paint")["done"]
                            raw = memoryview(self.picture.read_bytes()).cast("I")
                            behind, drawn = raw[0], [0, 0]
                            for at, one in enumerate(raw):
                                if one == behind:
                                    continue
                                x, y = (at % width + 0.5) * 100 / scale, (at // width + 0.5) * 100 / scale
                                inside = [r[0] - 1 <= x <= r[2] + 1 and r[1] - 1 <= y <= r[3] + 1 for r in inks]
                                self.assertTrue(any(inside), (x, y, inks))
                                drawn[inside[1]] += 1
                            self.assertGreater(drawn[0], 100)
                            self.assertEqual(drawn[1] > 1000, buttons == COMPACT)

    def test_a_contrast_theme_has_a_plate_under_the_signs(self):
        """What WinUI drew: on a pressed button the arrow is white on a square of the window's colour, as large as the sign is, and the rest of the
        button has the colour of what is chosen, in a pop-up right up to its edges."""
        WINDOW, CHOSEN = 0x202020, 0x8EE3F0
        with NumberBox(self.exe, self.picture) as box:
            for scale in (100, 150, 200, 300):
                for buttons, sign in (INLINE, 14), (COMPACT, 16):
                    with self.subTest(scale=scale, buttons=buttons):
                        box("new"), box("theme", 2), box("place", 220, 32, scale), box("value", "5e0"), box("buttons", buttons), box("focus", 1)
                        left, top, right, bottom = box.is_["up_at"]
                        box.mouse("move", (left + right) / 2, top + 5), box.mouse("down", (left + right) / 2, top + 5), box("time", 400)
                        width = box("paint")["done"]
                        raw = [p & 0xFFFFFF for p in memoryview(self.picture.read_bytes()).cast("I")]
                        x0, y0, x1, y1 = (round(n * scale / 100) for n in (left, top, right, bottom))
                        middle = [raw[y * width + x] for y in range(y0, y1) for x in range(x0, x1) if abs(2 * x + 1 - x0 - x1) < sign * scale / 100 - 1 and abs(2 * y + 1 - y0 - y1) < sign * scale / 100 - 1]
                        self.assertEqual({p for p in middle if p & 255 != p >> 8 & 255}, set())
                        self.assertGreater(middle.count(WINDOW), len(middle) * .6)
                        self.assertGreater(max(middle), 0xD0D0D0)
                        chosen = sum(raw[y * width + x] == CHOSEN for y in range(y0, y1) for x in range(x0, x1))
                        side = (scale + 50) // 100 if buttons == INLINE else 0
                        whole = (x1 - x0 - side) * (y1 - y0 - 2 * side) - round(sign * scale / 100) ** 2
                        self.assertAlmostEqual(chosen, whole, delta=44 * (scale / 100) ** 2)


if __name__ == "__main__":
    unittest.main()
