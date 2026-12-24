"""ui/controls/number_box.c on the kit's engine: first the steps that reference/NumberTrace.cs took with a real NumberBox, from reference/number_trace.json,
then what the recording does not show: fingers, places, a language from the right, a program that destroys it, and too little memory."""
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
from native_fixture import built
from test_control_text_box import CTRL, KEYS, SHIFT, hexed
from test_number import FORMS, LOOKS, OTHERWISE, TRACE, parts

HIDDEN, COMPACT, INLINE = 0, 1, 2
FAR = {"-1.7976931348623157E+308", "1.7976931348623157E+308"}  # what a real one has for no limit


def written(value):
    if value is None or value in FAR:
        return "none"
    digits, power = parts(value)
    return f"{digits}e{power}"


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
        first = self("key", KEYS[name], mods)
        if not first["used"] and name == "Tab":
            self("focus", 0)
            return self.is_
        self("keyup", KEYS[name], mods)
        self.is_["events"] = first["events"] + self.is_["events"]
        return self.is_

    def enter(self, text):
        self.typed(text)
        self("select", len(text.encode()), len(text.encode()))
        return self.key("Enter")

    def mouse(self, word, x, y):
        return self(word, round(x * 64), round(y * 64))

    def hold(self, up, ms, finger=""):
        """Hold a button of its two so long."""
        left, top, right, bottom = self.is_["up_at" if up else "down_at"]
        x, y = (left + right) / 2, (top + bottom) / 2
        if not finger:
            self.mouse("move", x, y)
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


# What the recorder set before the first step of a case, where it changed it later.
AT_FIRST = {"keeps_what_is_wrong": {"keep": False}, "limits_change": {"min": "0", "max": "10", "small": "1"}, "buttons_inline": {"wrap": False}, "buttons_compact": {"wrap": False},
            "told": {"min": "0", "max": "10"}}


class NumberTrace(Built):
    def same(self, step, box):
        """The box against the real one after the same step. Times come from two clocks and are compared on their own."""
        ours = {k: box.is_[k] for k in ("text", "at", "length")} | {k: bool(box.is_[k]) for k in ("up", "down", "open")}
        self.assertEqual(ours, {k: step[k] for k in ours})
        # A binary 0.30000000000000004 becomes 0.3 before the next step, and a real one tells of it: a decimal number has nothing to tell.
        told = [e for e in step["events"] if None in (e["from"], e["to"]) or abs(Decimal(e["from"]) - Decimal(e["to"])) > Decimal("1e-12")]
        for real, own in [(step["value"], box.is_["value"]), *((a, b) for one, two in zip(told, box.is_["events"]) for a, b in ((one["from"], two[0]), (one["to"], two[1])))]:
            self.assertEqual(real is None, own is None)
            if real is not None:
                self.assertLessEqual(abs(Decimal(real) - own), max(abs(own), 1) * Decimal("1e-13"))
        self.assertEqual(len(told), len(box.is_["events"]))

    def step(self, box, step, rules):
        """Do what the recorder did."""
        what, _, more = step["what"].partition(" ")
        if what == "Enter" and step["more"]:
            return box.enter(step["more"]["typed"])
        if what == "typed":
            box.typed(more)
            if more == "9":
                box("select", 0, 0)
            return box.is_
        if what == "value":
            return box("value", written(None if more == "none" else more))
        if what in ("max", "min"):  # in WinUI the other limit gives way
            rules[what] = more
            other = "min" if what == "max" else "max"
            if Decimal(rules["min"]) > Decimal(rules["max"]):
                rules[other] = more
            return box("limits", written(rules["min"]), written(rules["max"]))
        if what == "Text":
            box.typed(more.removeprefix("= "))
            return box("validate")
        if what == "wheel":
            return box("wheel", 60 * 64, 56 * 64, more)
        if what.endswith("SpinButton"):
            # Its owner let it go a little later than asked: so long as the last step that it did, then.
            return box.hold("Up" in what, round(step["events"][-1]["ms"]) + 5 if int(more) > 1000 else int(more))
        *mods, key = what.split("+")
        return box.key(key, sum({"Ctrl": CTRL, "Shift": SHIFT}[m] for m in mods))

    def test_the_steps_of_a_real_one(self):
        with NumberBox(self.exe) as box:
            for name in ("keys", "wraps", "keeps_what_is_wrong", "limits_change", "wheel", "buttons_inline", "buttons_compact"):
                case = TRACE[name]
                rules = case["rules"] | AT_FIRST.get(name, {})
                box("new")
                box("value", written(case["steps"][0]["value"]))
                box.rules(rules)
                for n, step in enumerate(case["steps"]):
                    what = step["what"]
                    with self.subTest(case=name, step=n, what=what):
                        if what in ("focus", "back"):
                            box("focus", 1)
                        elif what == "Escape" and name.startswith("keeps"):  # the recorder gave it the focus first
                            box("focus", 1), box.key("Escape")
                        elif what in ("start", "shown", "gone"):
                            box("select", box.is_["at"], box.is_["at"] + box.is_["length"])
                        elif what == "off":
                            box("on", 0)
                        elif what == "wraps":
                            box("on", 1), box("rules", 1, 0, 0)
                        elif what == "overwrites":
                            box("rules", 0, 0, 0)
                        elif what in ("A", "Left"):  # a letter is not taken by the number, and the caret is the text box's own
                            box("char", ord("a")) if what == "A" else box.key(what)
                        else:
                            if name == "limits_change" and what == "value 0":
                                box("steps", "1e-1", "10e0")
                            self.step(box, step, rules)
                        self.same(step, box)

    def test_a_held_button_repeats_when_a_real_one_does(self):
        for name in ("buttons_inline", "buttons_compact"):
            with NumberBox(self.exe) as box:
                box("value", "5e0"), box.rules(TRACE[name]["rules"] | {"wrap": False}), box("focus", 1)
                for step in TRACE[name]["steps"]:
                    if not step["what"].endswith("000"):
                        continue
                    real = [event["ms"] for event in step["events"]]
                    box.number("value", step["events"][0]["from"])
                    own = [event[2] for event in box.hold("Up" in step["what"], round(real[-1]) + 5)["events"]]
                    with self.subTest(case=name, what=step["what"]):
                        self.assertEqual(len(own), len(real))
                        self.assertLessEqual(max(abs(a - b) for a, b in zip(own, real)), 60)

    def test_what_was_typed_and_written_in_eight_languages(self):
        with NumberBox(self.exe) as box:
            for name, case in TRACE.items():
                first, _, rest = name.partition(" ")
                if first not in ("reads", "sums", "sums_off", "writes") or rest == "fa-IR":  # its minus stands behind, which im_host does not tell
                    continue
                language, _, look = rest.partition(" ")
                box("new")
                point, group, minus, ten, one, two = FORMS[language or "en-US"]
                box("form", *map(hexed, (point, group, minus, ten)), one, two)
                whole, part, grouped, digits, power = LOOKS[look or ("" if not language or language == "en-US" else "2" if language == "de-DE" else "grouped")]
                box("look", whole, part, grouped, f"{digits}e{power}")
                box("rules", 0, int(first == "sums"), 0)
                box("focus", 1)
                for step in case["steps"][2:]:
                    typed = step["more"]["typed"] if step["what"] == "Enter" else step["what"].removeprefix("value ")
                    if typed in OTHERWISE or len(typed) > 24:
                        box("value", "42e0")
                        continue
                    if typed == "42":  # before each text, whatever the last one gave
                        box("value", "42e0")
                        self.assertEqual(box.is_["text"], step["text"])
                        continue
                    with self.subTest(case=name, typed=typed):
                        box.enter(typed) if step["what"] == "Enter" else box("value", written(typed))
                        self.same(step, box)

    def test_what_a_screen_reader_is_told(self):
        steps = {step["what"]: step for step in TRACE["told"]["steps"]}
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("rules", 0, 0, 0), box("limits", "0e0", "10e0"), box("steps", "2e0", "4e0"), box("buttons", INLINE)
            box("labels", hexed("Width"), hexed("Empty"), "-")
            box("focus", 1)

            def same(what):
                real, own = steps[what]["more"], box("peer")
                # WinUI's inner names are "Minimum0" without a space, which a screen reader runs together: ours has one. Its texts of
                # the header and the eater of the presses have no peer of their own here.
                children = [c.replace("mum", "mum ") for c in real["box"]["children"] if c != "Button " and not c.startswith("Text ")]
                self.assertEqual([f"{role} {name}" for role, name, *_ in own["peers"][1:]], children)
                self.assertEqual(own["peers"][0][:5], [real["box"]["type"], real["box"]["name"], real["box"]["cls"], real["box"]["enabled"], real["box"]["focusable"]])
                for peer, part in zip(own["peers"][1:], ("text", "up", "down")):
                    self.assertEqual(peer[0:1] + peer[2:4], [real[part]["type"], real[part]["cls"], real[part]["enabled"]])
                    if part != "text":
                        self.assertFalse(peer[4])
                told = real["box"]["range"]
                self.assertEqual([read(v) for v in own["range"]], [None if told[k] in FAR or told[k] is None else Decimal(told[k]) for k in ("value", "min", "max", "small", "large")])

            same("5")
            box("peer", "set", "7e0")
            self.assertEqual((box.is_["done"], box.is_["heard"], box.is_["events"][0][:2]), (0, [["5e0", "7e0"]], (5, 7)))
            for value in ("50e0", "-50e0", "none"):  # a real one takes the nearest limit, or empties; the pattern asks for a refusal
                self.assertNotEqual(box("peer", "set", value)["done"], 0)
                self.assertEqual(read(box.is_["range"][0]), 7)
            box("value", "none")
            same("none")
            box("value", "3e0")
            self.assertEqual(box("peer")["heard"][-1], [None, "3e0"])
            box("on", 0)
            same("off")
            self.assertNotEqual(box("peer", "set", "4e0")["done"], 0)  # a real one changes even while it is disabled
            box("on", 1), box("value", "4e0"), box("labels", "-", hexed("Empty"), "-"), box("name", hexed("Named")), box("limits", "none", "none")
            same("named, no limits")
            box("value", "3e0")
            self.assertEqual((box("peer", "press", 1)["done"], read(box.is_["range"][0])), (0, 5))
            self.assertEqual((box("peer", "press", 2)["done"], read(box.is_["range"][0])), (0, 3))
            box("buttons", COMPACT)
            self.assertEqual([p[0] for p in box("peer")["peers"]], ["Spinner", "Edit"])
            box("buttons", INLINE)
            self.assertEqual([p[1] for p in box("peer")["peers"][2:]], ["Increase", "Decrease"])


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
            self.assertEqual(is_["popup"], [60 + 21 - 50, 13, 60 + 21, 103])
            is_ = box("rtl", 0)
            self.assertEqual((is_["sign_at"], is_["popup"]), ([240, 50, 252, 62], [240 - 21, 13, 240 - 21 + 50, 103]))
            self.assertEqual((is_["up_at"], is_["down_at"]), ([226, 20, 262, 56], [226, 60, 262, 96]))
            out = is_["popup_ink"]
            self.assertTrue(out[0] < 219 and out[1] < 13 and out[2] > 269 and out[3] > 103)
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
            self.assertEqual(box.mouse("move", 60, 56)["states"], ["Normal", "Normal", "Normal"])  # held outside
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
            for x, y, value in ((220, 14, 6), (268, 57, 7), (220, 59, 6), (268, 102, 5)):
                box.mouse("@down", x, y)
                self.assertEqual(box.mouse("@up", x, y)["value"], value)
            box.mouse("@down", 240, 30), box("@cancel", 240 * 64, 30 * 64)
            self.assertEqual(box("time", 1200)["events"], [])

    def test_the_popup_is_there_with_the_focus_and_takes_all_presses(self):
        with NumberBox(self.exe) as box:
            box("value", "5e0"), box("buttons", COMPACT)
            self.assertFalse(box.is_["open"])
            self.assertTrue(box("focus", 1)["open"])
            box.mouse("down", 222, 16)  # its edge, beyond both buttons
            self.assertEqual((box.is_["used"], box.is_["value"]), (1, 5))
            box.mouse("up", 222, 16)
            self.assertEqual(box("wheel", 240 * 64, 90 * 64, 120)["value"], 6)
            self.assertEqual(box("wheel", 300 * 64, 200 * 64, 120)["value"], 6)
            box.mouse("move", 240, 30), box.mouse("down", 240, 30)
            is_ = box("focus", 0)  # a held button does not go on without it
            self.assertEqual((is_["open"], is_["popup_ink"], box("time", 1200)["events"]), (False, [0, 0, 0, 0], []))

    def test_limits(self):
        with NumberBox(self.exe) as box:
            box.number("value", 50)
            is_ = box.number("limits", 0, 10)
            self.assertEqual((is_["value"], is_["text"], len(is_["events"]), is_["up"], is_["down"]), (10, "10", 1, 0, 1))
            box.number("limits", 8, 3)  # the maximum gives way
            self.assertEqual(box.is_["value"], 8)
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
            box("value", "5e0"), box("focus", 1), box("compose", hexed("\u4e09"))
            self.assertEqual((box("key", KEYS["Up"])["used"], box("keyup", KEYS["Enter"])["value"]), (0, 5))

    def test_the_user_writes_numbers_in_another_way_now(self):
        with NumberBox(self.exe) as box:
            box.number("value", "1.5")
            box("form", *map(hexed, FORMS["de-DE"][:4]), 3, 3)
            self.assertEqual(box("appearance")["text"], "1,5")
            box("focus", 1), box.typed("2,"), box("appearance")
            self.assertEqual(box.is_["text"], "2,")  # not while it is typed
            self.assertEqual(box("focus", 0)["value"], 2)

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

    def test_too_little_memory_changes_nothing_or_all(self):
        with NumberBox(self.exe) as box:
            for room in range(1, 40):
                box("new"), box("value", "5e0"), box("buttons", INLINE), box("focus", 1)
                box("fail", room)
                box("key", KEYS["Up"]), box("labels", hexed("Width"), "-", "-"), box("paint")
                box("fail", 0)
                self.assertIn(box.key("Escape")["text"], ("5", "6"))

    def test_template(self):
        with NumberBox(self.exe) as box:
            is_ = box("template")
            self.assertTrue(is_["there"])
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


if __name__ == "__main__":
    unittest.main()
