"""Lines of Thai, Lao, Khmer and Burmese that break between words, and Ctrl with an arrow that stops at them: ui/breaks_dictionary.c with the
lists of parts/words. tests/fixtures/word_breaks.txt holds where the ICU of Windows breaks the same 511 lines."""
import hashlib
import random
import re
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import kit_objects
import private_desktop
import writing_lab

# What each packed list holds, as the digest of its sorted words.
WORDS = {
    "thai": "93024370698207553181a6e3d7ae008acb1c676eee87774b5effb9f5f2f0fe26",
    "lao": "b95a0240ba5e870bd1dbef83d6562f33674e0dd7c0f438660fec4d356b78f3af",
    "khmer": "d7b99452fed30db413e6001a5e7f7b382f506af99ed9dc0d32a67047d8b4d63a",
    "burmese": "f9cbc60446b31fb74cd64f8e9028d20d2b88125b3c218bf0e2332ddfb90812b2",
}


def unpacked(letters, nodes, first):
    """The words of a packed list, by the description in ui/breaks_dictionary.c."""
    found, todo = [], [(0, "")]
    while todo:
        at, word = todo.pop()
        last = False
        while not last:
            head = nodes[at]
            at += 1
            letter, last = head & 63, bool(head & 64)
            if letter == 63:
                letter += nodes[at]
                at += 1
            if not letter:
                found.append(word)
                continue
            if head & 128:
                goes = at
            else:
                size = 3 if nodes[at] & 128 else 2
                far = int.from_bytes(nodes[at:at + size]) & (0x7FFFFF if size == 3 else 0x7FFF)
                at += size
                goes = at + far
            todo.append((goes, word + chr(first + letters[letter])))
    return found


def stops(marked):
    """The places of the bars that stand between two letters of one of the four scripts."""
    own = "[\\u0e01-\\u0e3a\\u0e40-\\u0e4e\\u0e81-\\u0ece\\u0edc-\\u0edf\\u1000-\\u103f\\u1050-\\u108f\\u1780-\\u17d3]"
    return [m.start() - n for n, m in enumerate(re.finditer(r"\|", marked)) if m.start() and re.match(own, marked[m.start() - 1:]) and re.match(own, marked[m.start() + 1:])]


def sentences():
    """The lines of each language, with a bar at each break."""
    found, language = {}, None
    for line in (ROOT / "tests/fixtures/word_breaks.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("= "):
            language = found.setdefault(line[2:], [])
        elif not line.startswith("#"):
            language.append(line)
    return found


class WordsTests(writing_lab.WritingTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.flags += ["-I", str(ROOT / "parts/words")]
        cls.lists = kit_objects.compiled(cls.compiler, ROOT, sorted((ROOT / "parts/words").glob("*.c")), cls.folder, cls.flags)
        cls.also = cls.lists
        cls.words = cls.link("words", [*cls.objects, *cls.lists], ROOT / "tests/fixtures/test_words.c")

    def told(self, lines, exe=None, each=4):
        """What the program says of each line: where it may break, where words begin, and the same by steps from each side."""
        done = private_desktop.run([str(exe or self.words)], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=300)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        said = [line[2:] for line in done.stdout.splitlines()]
        return [said[at:at + each] for at in range(0, len(said), each)]

    def test_lines_break_where_windows_breaks_them(self):
        for language, lines in sentences().items():
            with self.subTest(language=language):
                told = self.told([line.replace("|", "") for line in lines])
                wrong = []
                for want, (got, *_) in zip(lines, told, strict=True):
                    if stops(want) != stops(got):
                        wrong.append((want, got))
                self.assertEqual(wrong[:3], [], f"{len(wrong)} of {len(lines)}")
                self.assertGreater(len(lines), 120)

    def test_a_planted_fault_is_seen(self):
        """Each change of the rules parts some line elsewhere."""
        source = "ui/breaks_dictionary.c"
        lines = [line.replace("|", "") for lines in sentences().values() for line in lines]
        lines += ["\u0e1a\u0e49\u0e32\u0e19\u0e42\u0e15\u0e4a\u0e30" + sign + "\u0e1a\u0e49\u0e32\u0e19" for sign in "\u0e46\u0e2f"]
        right = self.told(lines)
        for name, old, new in (
                ("the longest word is taken", "if (found->count == 1u || best >= end) return best;", "return best;"),
                ("one letter that no list has is a word", "if (may && begins && any_word(list, text, at, end)) break;", "break;"),
                ("marks stand alone", "while (at < end && is_mark(peek(text, at))) take(text, &at);", ""),
                ("the sign that repeats a word stands alone", "if (script->cut && ", "if (false && "),
                ("a word ends at a letter that needs another", "bool may = (before < script->leads[0] || before > script->leads[1]) && before != script->vowel", "bool may = true")):
            with self.subTest(fault=name):
                exe = self.with_fault(name, source, [(old, new)], ROOT / "tests/fixtures/test_words.c")
                self.assertNotEqual(self.told(lines, exe), right)

    def test_a_long_text_takes_its_time_and_no_more(self):
        """Eight times the letters take eight times as long: words of the list, and letters that no word begins with, in one run."""
        for piece in ("\u0e01\u0e32\u0e23", "\u0e30", "\u0e40", "\u1000\u1039", "\u17d2\u1780"):
            with self.subTest(piece=ascii(piece)):
                took = []
                for times in (5000, 40000):
                    begin = time.perf_counter()
                    self.told([piece * times], each=2)
                    took.append(time.perf_counter() - begin)
                self.assertLess(took[1], 24 * took[0] + 1, took)

    def test_ctrl_with_an_arrow_stops_at_the_same_words(self):
        """And at them alone in a run, from each side and in one pass, whatever stands beside it."""
        for language, lines in sentences().items():
            with self.subTest(language=language):
                for want, (_, starts, onward, back) in zip(lines, self.told([line.replace("|", "") for line in lines]), strict=True):
                    self.assertEqual(starts, onward)
                    self.assertEqual(starts, back)
                    self.assertEqual(stops(want), stops(starts))

    def test_what_stands_beside_and_between_words(self):
        for text, breaks, starts in (
                ("ไทยคำ", "ไทย|คำ", "|ไทย|คำ"),
                ("ab ไทยคำ, 12", "ab |ไทย|คำ, |12", "|ab |ไทย|คำ|, |12"),
                ("ไทย", "ไทย", "|ไทย"),
                ("ก", "ก", "|ก"),
                ("ไทยລາວ", None, "|ไทย|ລາວ"),
                ("it's ไทยคำ's", None, "|it's |ไทย|คำ|'|s"),
                ("", "", "")):
            with self.subTest(text=text):
                line, *ways = self.told([text])[0]
                if breaks is not None:
                    self.assertEqual(line, breaks)
                self.assertEqual(ways, [starts] * 3)

    def test_a_list_is_out_of_use_when_it_is_forgotten(self):
        text = "โดยที่รัฐสมาชิกต่าง"
        with_list = self.told([text])[0]
        without = private_desktop.run([str(self.words)], input=f"- 0E00\n{text}\n", capture_output=True, text=True, timeout=300).stdout.splitlines()
        self.assertIn("|", with_list[0])
        self.assertEqual(without[0], "L " + text)

    def test_chance_text_ends_and_loses_nothing(self):
        """Letters, marks, signs and damaged UTF-8 of the four scripts by chance: every step goes on, and each way tells the same."""
        chance = random.Random(5)
        blocks = [range(0x0E00, 0x0E80), range(0x0E80, 0x0F00), range(0x1000, 0x10A0), range(0x1780, 0x1800), range(0x20, 0x7F)]
        lines = []
        for _ in range(600):
            of = chance.sample(blocks, chance.choice((1, 1, 2)))
            lines.append("".join(chr(chance.choice(chance.choice(of))) for _ in range(chance.randrange(1, 60))).lstrip("-") or "x")
        for line, (breaks, starts, onward, back) in zip(lines, self.told(lines), strict=True):
            self.assertEqual(breaks.replace("|", ""), line.replace("|", ""))
            self.assertEqual((starts, starts), (onward, back), line)

    def test_the_lists_are_the_pinned_ones(self):
        """Each word is read back out of the packed list: with ICU's file at hand tools/gen_wordlists.py --check compares the bytes too."""
        for name, digest in WORDS.items():
            with self.subTest(language=name):
                source = (ROOT / f"parts/words/{name}.c").read_text(encoding="utf-8")
                letters, nodes = (bytes(map(int, re.findall(r"\d+", part))) for part in re.findall(r"\[\] = \{(.*?)\};", source, re.S))
                words = sorted(unpacked(letters, nodes, int(re.search(r"\{ 0x([0-9A-F]+)u", source)[1], 16)))
                self.assertEqual(f"{len(words):,}", re.search(r"([\d,]+) words\. Do", source)[1])
                self.assertEqual(hashlib.sha256("\n".join(words).encode()).hexdigest(), digest)
                self.assertIn(f"{len(words):,} words", (ROOT / "parts/words/words.h").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
