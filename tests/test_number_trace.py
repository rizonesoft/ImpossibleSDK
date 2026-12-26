"""The steps that reference/NumberTrace.cs took with a real NumberBox, from reference/number_trace.json, taken again with ui/controls/number_box.c."""
import pathlib
import sys
import unittest
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
from test_control_text_box import CTRL, SHIFT, hexed
from test_control_number_box import COMPACT, FAR, INLINE, Built, NumberBox, read, written
from test_number import FORMS, LOOKS, TRACE, otherwise

# What the recorder set before the first step of a case, where it changed it later.
AT_FIRST = {"keeps_what_is_wrong": {"keep": False}, "limits_change": {"min": "0", "max": "10", "small": "1"}, "buttons_inline": {"wrap": False}, "buttons_compact": {"wrap": False},
            "told": {"min": "0", "max": "10"}}

PATTERNS = {"Invoke": 1 << 0, "Value": 1 << 2, "RangeValue": 1 << 3, "Text": 1 << 19}  # IM_PAT_* of ui/peer.h


def held(step):
    """How long the recorder held a button. So long as it was asked to, less the last millisecond, on which a tick of the clock may
    fall; and longer where it saw a step later than that. It saw each step as late as the first one, which comes with the press."""
    asked, seen = int(step["what"].split(" ")[1]), [event["ms"] for event in step["events"]]
    return max(asked - 1, round(seen[-1] - seen[0]) + 5) if asked > 1000 else asked


class NumberTrace(Built):
    def same(self, step, box):
        """The box against the real one after the same step. Times come from two clocks and are compared on their own."""
        ours = {k: box.is_[k] for k in ("text", "at", "length")} | {k: bool(box.is_[k]) for k in ("up", "down", "open")}
        self.assertEqual(ours, {k: step[k] for k in ours})
        if step["more"] and "focused" in step["more"]:
            self.assertEqual(bool(box.is_["focused"]), step["more"]["focused"])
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
            return box("clear") if more == "none" else box("value", written(more))
        if what in ("max", "min"):  # as a program does it: the other limit as it is now
            own = dict(zip(("min", "max"), box.is_["limits"])) | {what: written(more)}
            return box("limits", own["min"], own["max"])
        if what == "Text":
            box.typed(more.removeprefix("= "))
            return box("validate")
        if what == "wheel":
            return box("wheel", 60 * 64, 56 * 64, more)
        if what.endswith("SpinButton"):
            return box.hold("Up" in what, held(step))
        *mods, key = what.split("+")
        return box.key(key, sum({"Ctrl": CTRL, "Shift": SHIFT}[m] for m in mods))

    def test_the_steps_of_a_real_one(self):
        with NumberBox(self.exe) as box:
            for name in ("keys", "wraps", "keeps_what_is_wrong", "limits_change", "wheel", "buttons_inline", "buttons_compact", "clicks"):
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
                        elif name == "clicks" and what in ("Tab", "gone"):
                            box("focus", 0)
                        elif name == "clicks" and what[:5] in ("press", "click"):
                            box("time", 600)  # as far apart as two clicks that are no double one
                            box.mouse("down" if what[:5] == "press" else "up", 40 + int(what[6:]), 40 + 16)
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
                    own = [event[2] for event in box.hold("Up" in step["what"], held(step))["events"]]
                    with self.subTest(case=name, what=step["what"]):
                        self.assertEqual(len(own), len(real))
                        self.assertLessEqual(max(abs(a - b) for a, b in zip(own, real)), 60)

    def test_what_was_typed_and_written_in_nine_languages(self):
        with NumberBox(self.exe) as box:
            for name, case in TRACE.items():
                first, _, rest = name.partition(" ")
                if first not in ("reads", "sums", "sums_off", "writes") :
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
                    if typed == "42":  # before each text, whatever the last one gave
                        box("value", "42e0")
                        self.assertEqual(box.is_["text"], step["text"])
                        continue
                    before = box.is_["value"]
                    with self.subTest(case=name, typed=typed):
                        box.enter(typed) if step["what"] == "Enter" else box("value", written(typed))
                        wanted = otherwise(name, step, typed)
                        if not wanted:
                            self.same(step, box)
                            continue
                        value, text = wanted if wanted[1] else (42, "42")  # what is refused leaves the number that was
                        self.assertEqual((box.is_["value"], box.is_["text"]), (value, text))
                        self.assertEqual([e[:2] for e in box.is_["events"]], [(before, value)] if value != before else [])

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
                self.assertEqual(len(own["peers"]), 4)
                for peer, part in zip(own["peers"], ("box", "text", "up", "down")):
                    there = real[part]
                    name = there["name"].replace("mum", "mum ")
                    self.assertEqual([peer[0], peer[1], peer[2], *map(bool, peer[3:5]), *map(bool, peer[7:9])],
                                     [there["type"], name, there["cls"], there["enabled"], there["focusable"], there["content"], there["control"]], part)
                    # The patterns of a text are given by the text service of Windows outside of WinUI's own peer: reference/text_trace.json.
                    self.assertEqual({p for p, bit in PATTERNS.items() if peer[9] & bit}, {"Value", "Text"} if part == "text" else set(there["patterns"]), part)
                    self.assertEqual(peer[10], {"box": "controls:NumberBox", "text": "controls:TextBox"}.get(part, "controls:RepeatButton"), part)
                self.assertFalse(real["box"]["range"]["read_only"])
                told = real["box"]["range"]
                self.assertEqual([read(v) for v in own["range"]], [None if told[k] in FAR or told[k] is None else Decimal(told[k]) for k in ("value", "min", "max", "small", "large")])

            same("5")
            box("peer", "set", "7e0")
            self.assertEqual((box.is_["done"], box.is_["heard"], box.is_["events"][0][:2]), (0, [["5e0", "7e0"]], (5, 7)))
            for value in ("50e0", "-50e0", "none"):  # a real one takes the nearest limit, or empties; the pattern asks for a refusal
                self.assertNotEqual(box("peer", "set", value)["done"], 0)
                self.assertEqual(read(box.is_["range"][0]), 7)
            box("clear")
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


if __name__ == "__main__":
    unittest.main()
