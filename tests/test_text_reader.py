"""D07 T01 s9: what a screen reader gets from the kit's text box is what it gets from a real TextBox.

tests/fixtures/text_reader.c is the screen reader: it follows tests/fixtures/text_reader.txt through the client's side of UI Automation, from a thread or a process
of its own, and writes one line for each question. reference/reader_trace.json holds what a real TextBox and PasswordBox answered to the same questions and keys
(reference/ReaderTrace.cs); tests/fixtures/text_reader_host.c shows the kit's boxes with the same texts in the same places."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import private_desktop  # noqa: E402
import test_uia  # noqa: E402

SCRIPT = ROOT / "tests/fixtures/text_reader.txt"

# Attributes that the kit answers in another way everywhere: the number of the attribute, WinUI's answer, ours, and why.
EVERY_ATTRIBUTE = list(range(40000, 40044))
ATTRIBUTES = {
    40004: ("1033|mixed", "unsupported", "the language of the text: WinUI says that of its own window, and a wrong one gives a reader the wrong voice. The kit does not know it and says so"),
    40005: ("'ms-appx:///fonts/selawk.ttf#Selawik'", "'Selawik'", "WinUI gives the address that the program wrote, where the name of the font belongs"),
    40010: ("-0.00", "0.00", "the same number"),
    40027: (r"\[\]", "unsupported", "tab stops: a text box has none to tell"),
    40028: ("0|mixed", "unsupported", "the way that each line runs is no property of the kit's text runs"),
    40031: ("unsupported", r"\[\]", "the kit can mark spelling faults, and none is marked here"),
}
# Answers that are meant to be other ones: the box, the question, which time it is asked there (0 is each time), our answer, and why.
FALLBACK = "the recorder's window has more fonts than the test's: what Selawik has no picture for is as wide there as in another font"
SEEN = "what can be seen: WinUI always says the whole text"
CUT = "what can be seen of a line that is cut off: WinUI counts the padding of the box in, where it draws none of it"
SECRET = "nobody gets anything of a secret, not even how long it is: WinUI gives a dot for each letter"
WHOLE = "the same characters in both, but WinUI counts the two halves of an emoji as two when it jumps over the whole text"
TWICE = object()  # the same answers, but the two that WinUI gives twice
MEANT = [
    ("words", "box words", 1, "text text2 edit value selects 1, 65 characters", WHOLE),
    ("words", "each (word|document)|hop word.*", 1, TWICE, WHOLE),
    ("words", "hop character 3", 1, (56, "3 62-62/3 57-62; 3 63-63/3 58-63; 3 64-64/3 60-64; 3 65-65/3 62-65; 3 66-66/3 63-66; 3 67-67/3 64-67; 2 67-67/2 65-67; 1 67-67/1 66-67; 0 67-67/0 67-67;"),
     "three characters on: WinUI counts the two halves of an emoji as two of them"),
    ("words", "walk format", 1, "0-67", "the text has one look. WinUI ends a run wherever it takes a letter from another font"),
    ("words", "rects", 1, "1: 11.0,6.0,402.0,19.0", FALLBACK),
    ("words", "points 30 11", 1, " ".join(["1-1 5-5 10-10 15-15 19-19 24-24 28-28 33-33 38-38 43-43 48-48 53-53 57-57 63-63"] * 3), FALLBACK),
    ("words", "visible", 1, "1: 0-64", SEEN),
    ("words", "value A new text", 2, "00000000", "the text that stands there already changes nothing, and nothing is told"),
    ("lines", "rects", 1, "5: 11.0,6.0,87.0,19.0 11.0,25.0,237.0,18.0 11.0,43.0,165.0,19.0 11.0,62.0,4.0,18.0 11.0,80.0,44.0,13.0", CUT),
    ("lines", "visible", 1, "1: 0-88", SEEN),
    ("lines", "visible", 2, "1: 16-99", SEEN),
    ("lines", "visible", 3, "1: 0-88", SEEN),
    ("lines", "visible", 4, "1: 55-100", SEEN),
    ("secret", "box secret", 1, "value", SECRET),
    ("secret", "(says|walk character|selection|caret|rects)", 0, "no text", SECRET),
    ("right", "rects", 1, "1: 127.0,6.0,62.0,19.0", FALLBACK),
    ("right", "rects 0 4", 1, "1: 153.0,6.0,36.0,19.0", FALLBACK),
    ("right", "rects 5 8", 1, "1: 127.0,6.0,22.0,19.0", "WinUI forgets the Latin word in a box that reads from the right"),
]

# All that a client may ever hear of a secret, whatever WinUI tells of its own: held before anything is compared, since equal answers could be equally open.
OF_A_SECRET = {"box secret": "value", "says": "no text", "walk character": "no text", "selection": "no text", "caret": "no text", "rects": "no text", "focus": "", "type a": "", "key Back": ""}

# Faults planted in the bridge: its name, the source, the line, what stands there instead, and the box whose answers have to tell of it.
FAULTS = [
    ("a word ends before its spaces", "uia_text.c", "*out_e = (uint32_t)im_breaks_next_word(s, len, pos);", "*out_e = (uint32_t)im_breaks_next_word(s, len, pos); while (*out_e > pos + 1u && s[*out_e - 1u] == ' ') --*out_e;", "words"),
    ("a paragraph without its line end", "uia_text.c", "*out_e = after_line_end(s, len, en);", "*out_e = en;", "lines"),
    ("letters counted in pixels", "uia_text.c", "return im_uia_fixed_to_double(size) * 0.75;", "return im_uia_fixed_to_double(size);", "words"),
    ("no word of a changed selection", "uia_events.c", "    case IM_PEER_EVENT_TEXT_SELECTION_CHANGED: {", "    case IM_PEER_EVENT_TEXT_SELECTION_CHANGED: { if (tree) break;", "words"),
]


def asked(answers):
    """The questions with their answers: the box, the question, which time it is asked there, and what came."""
    box, times = "", {}
    for line in answers:
        question, _, answer = (part.strip() for part in line.partition(" =>"))
        if question.startswith("box "):
            box, times = question[4:], {}
        times[question] = times.get(question, 0) + 1
        yield box, question, times[question], answer


def same_attributes(own, real, used):
    """Whether both give each of the 44 attributes once and in the same way, or in the one that ATTRIBUTES has for it, which goes into used."""
    own, real = (re.findall(r"(\d{5})=('[^']*'|\S+)", text) for text in (own, real))
    if [int(n) for n, _ in own] != EVERY_ATTRIBUTE or [int(n) for n, _ in real] != EVERY_ATTRIBUTE:
        return False
    other = [(int(n), ours, theirs) for (n, ours), (_, theirs) in zip(own, real) if ours != theirs]
    used |= {n for n, *_ in other}
    return all(n in ATTRIBUTES and re.fullmatch(ATTRIBUTES[n][0], theirs) and re.fullmatch(ATTRIBUTES[n][1], ours) for n, ours, theirs in other)


def given_twice(own, real):
    """Whether all that is missing from our list are two places that the other one gives twice, one after the other."""
    own, real = ([one.strip() for one in re.split("; |;$" if ";" in text else " ", text) if one.strip()] for text in (own, real))
    left = iter(real)
    return len(real) - len(own) == 2 and set(own) == set(real) and all(any(one == other for other in left) for one in own)


def is_meant(answer, own, real):
    """Whether ours is the answer that MEANT names: a whole one, TWICE, or (n, end) for the first n places as WinUI's, the next one too, and then the end."""
    if answer is TWICE:
        return given_twice(own, real)
    if isinstance(answer, str):
        return own == answer
    places, end = answer
    return own == " ".join([*(one + ";" for one in real.split("; ")[:places + 1]), end])


def differences(own, real):
    """What is not as it was recorded, and the reasons in MEANT and in ATTRIBUTES that something needed."""
    off, used, used_attributes = [], set(), set()
    own, real = list(asked(own)), list(asked(real))
    if [one[:3] for one in own] != [one[:3] for one in real]:
        return [f"{len(own)} answers to {len(real)} questions, other ones from {next((mine for mine, theirs in zip(own, real) if mine[:3] != theirs[:3]), 'the end')} on"], used, used_attributes
    for (box, question, time, mine), (*_, theirs) in zip(own, real):
        if mine == theirs or question.startswith("attributes") and same_attributes(mine, theirs, used_attributes):
            continue
        for n, (where, what, when, answer, _why) in enumerate(MEANT):
            if where == box and re.fullmatch(what, question) and when in (0, time) and is_meant(answer, mine, theirs):
                used.add(n)
                break
        else:
            off.append(f"{box}, {question} ({time}): {mine}\n    and in WinUI: {theirs}")
    return off, used, used_attributes


def windows(path):
    return private_desktop._wsl_to_win(Path(path)) if os.name != "nt" else str(path)


class TextReaderTests(unittest.TestCase):
    """One reader, one script, two text boxes."""

    @classmethod
    def setUpClass(cls):
        if not test_uia._windows_host_available():
            raise unittest.SkipTest("requires Windows host or WSL")
        folder = tempfile.TemporaryDirectory(prefix="im_reader_")
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        cls.real = [line for box in json.loads((ROOT / "reference/reader_trace.json").read_text(encoding="utf-8")).values() for line in box]

    def answers(self, name, sources=None):
        exe, out = self.folder / f"{name}.exe", self.folder / f"{name}.txt"
        run = test_uia.subprocess.run

        def with_our_window(cmd, *args, **how):
            own = [str(ROOT / "tests/fixtures/text_reader.c"), str(ROOT / "tests/fixtures/text_reader_host.c")]
            return run([part.replace("0x0A000002", "0x0A000008") for part in cmd if not part.endswith("test_uia.c")] + own, *args, **how)
        with mock.patch.object(test_uia.subprocess, "run", with_our_window):
            built = test_uia._compile_test_uia(exe, uia_sources=sources)
        self.assertEqual(built.returncode, 0, built.stderr)
        out.write_text("")
        ran = private_desktop.run([str(exe), windows(ROOT / "fonts/selawk.ttf"), windows(SCRIPT), windows(out)], capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        return out.read_text(encoding="utf-8").splitlines()

    def test_a_reader_gets_from_our_text_box_what_it_gets_from_a_real_one(self):
        ours = self.answers("ours")
        secret = [(question, answer) for box, question, _, answer in asked(ours) if box == "secret"]
        self.assertEqual(sorted(question for question, _ in secret), sorted(OF_A_SECRET))
        for question, answer in secret:
            with self.subTest(question):
                self.assertEqual(answer, OF_A_SECRET[question])
        off, used, used_attributes = differences(ours, self.real)
        self.assertEqual(off, [], "\n".join(["", *off]))
        self.assertEqual([MEANT[n][:3] for n in range(len(MEANT)) if n not in used], [], "a reason that nothing needs any more")
        self.assertEqual(sorted(used_attributes), sorted(ATTRIBUTES), "a reason for an attribute that nothing needs any more")

    def test_a_reader_that_gets_something_else_is_found(self):
        text, events = ((ROOT / "src" / name).read_text(encoding="utf-8") for name in ("uia_text.c", "uia_events.c"))
        for n, (name, source, was, now, box) in enumerate(FAULTS):
            whole = {"uia_text.c": text, "uia_events.c": events}[source]
            self.assertEqual(whole.count(was), 1, name)
            broken = self.folder / source
            broken.write_text(whole.replace(was, now), encoding="utf-8")
            sources = [str(broken) if Path(one).name == source else one for one in test_uia._sdk_uia_sources()]
            with self.subTest(name):
                off, *_ = differences(self.answers(f"fault{n}", sources), self.real)
                self.assertTrue([one for one in off if one.startswith(box)], off)


if __name__ == "__main__":
    unittest.main()
