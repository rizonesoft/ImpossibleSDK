"""D01 T02 section 13: the scripts that are written in syllables, against DirectWrite with the fonts of Windows, and their order in a font without tables."""
import collections
import random
import re
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from writing_lab import FONTS, ON_WINDOWS, ROOT, WritingTest, characters, cmap_of, first_face, font_with, widths  # noqa: E402

WORDS = ROOT / "tests/fixtures/syllable_words.txt"
SHAPERS = ("ui/shape_script.c", "ui/shape_indic.c", "ui/shape_seasian.c", "ui/shape_universal.c")
LATIN = ROOT / "fonts/Lato-Regular.ttf"
# Text, and the signs from left to right in a font that has them and no tables: Unicode's chapters on each script.
ORDERS = {
    "deva": [("\u0915\u093f", "\u093f\u0915"), ("\u0915\u094d\u0924\u093f", "\u0915\u094d\u093f\u0924"), ("\u0930\u094d\u0915", "\u0930\u094d\u0915")],
    "beng": [("\u0995\u09cb", "\u09c7\u0995\u09be"), ("\u0995\u09bf", "\u09bf\u0995")],
    "guru": [("\u0a15\u0a3f", "\u0a3f\u0a15")],
    "gujr": [("\u0a95\u0abf", "\u0abf\u0a95")],
    "orya": [("\u0b15\u0b4c", "\u0b47\u0b15\u0b57")],
    "taml": [("\u0b95\u0bca", "\u0bc6\u0b95\u0bbe"), ("\u0b95\u0bcd\u0b95\u0bc8", "\u0b95\u0bcd\u0bc8\u0b95")],
    "telu": [("\u0c15\u0c48", "\u0c15\u0c46\u0c56")],
    "knda": [("\u0c95\u0ccb", "\u0c95\u0cc6\u0cc2\u0cd5")],
    "mlym": [("\u0d15\u0d4a", "\u0d46\u0d15\u0d3e")],
    "sinh": [("\u0d9a\u0ddd", "\u0dd9\u0d9a\u0dcf\u0dca")],
    "thai": [("\u0e01\u0e33", "\u0e01\u0e4d\u0e32"), ("\u0e19\u0e49\u0e33", "\u0e19\u0e4d\u0e49\u0e32"), ("\u0e40\u0e01", "\u0e40\u0e01")],
    "lao": [("\u0e99\u0ec9\u0eb3", "\u0e99\u0ecd\u0ec9\u0eb2")],
    "khmr": [("\u1780\u17c4", "\u17c1\u1780\u17c4"), ("\u1781\u17d2\u1798\u17c2\u179a", "\u17c2\u1781\u17d2\u1798\u179a"), ("\u1780\u17d2\u179a", "\u17d2\u179a\u1780")],
    "mymr": [("\u1019\u1031", "\u1031\u1019"), ("\u1000\u103c\u1031", "\u1031\u103c\u1000")],
    "bali": [("\u1b13\u1b40", "\u1b3e\u1b13\u1b35")],
    "java": [("\ua98f\ua9ba", "\ua9ba\ua98f")],
    "bugi": [("\u1a00\u1a19", "\u1a19\u1a00")],
    "sund": [("\u1b8a\u1ba6", "\u1ba6\u1b8a")],
    "lana": [("\u1a20\u1a6e", "\u1a6e\u1a20")],
    "cham": [("\uaa06\uaa2f", "\uaa2f\uaa06")],
    "lepc": [("\u1c00\u1c27", "\u1c27\u1c00")],
    "cakm": [("\U00011107\U0001112c", "\U0001112c\U00011107")],
    "tirh": [("\U0001148f\U000114b1", "\U000114b1\U0001148f")],
    "sidd": [("\U0001158e\U000115b0", "\U000115b0\U0001158e")],
    "kthi": [("\U0001108d\U000110b1", "\U000110b1\U0001108d")],
    "kawi": [("\U00011f02\U00011f12", "\U00011f12\U00011f02")],
    "gran": [("\U00011315\U0001134b", "\U00011347\U00011315\U0001133e")],
}
# A change of a shaper and a script that shows it.
FAULTS = [
    ("nothing is sorted", "ui/shape_indic.c", "    sort_by_place(run->buf, start, end);\n", "", "deva"),
    ("a sign on the left stays", "ui/shape_indic.c", "case IM_POSITION_LEFT: *place = P_PRE_MATRA; break;", "case IM_POSITION_LEFT: *place = P_AFTER_SUB; break;", "gujr"),
    ("a virama that is seen is passed", "ui/shape_indic.c", "if (half || !is_virama(&g[to]) || g[to].place == P_PRE_MATRA) to = start;", "if (true) to = start;", "deva"),
    ("three parts are two", "ui/shape_script.c", "    while (count < 3u) {", "    while (count < 2u) {", "sinh"),
    ("a sign of two parts stays whole", "ui/shape_script.c", "        if (whole) {", "        if (split > 1u) {", "beng"),
    ("a Khmer sign on the left stays", "ui/shape_seasian.c", "} else if (g[i].kind == K_LEFT) {", "} else if (false) {", "khmr"),
    ("a Khmer Ro stays below", "ui/shape_seasian.c", "if (g[i + 1u].kind != K_RA) continue;", "continue;", "khmr"),
    ("the ring stays behind the tone mark", "ui/shape_seasian.c", "        if (to == i) continue;", "        if (to <= i) continue;", "thai"),
    ("a repha stays in front", "ui/shape_universal.c", "if (g[start].kind == K_REPHA && end - start > 1u) {", "if (false) {", "kawi"),
    ("the universal order stays as written", "ui/shape_universal.c", "        if (step == STEP_LETTERS) reorder(buf, start, end);\n", "", "java"),
]
# A change that needs the tables of a font to be seen, beside DirectWrite.
FAULTS_BESIDE = [
    ("a sign of the south goes past a virama", "ui/shape_indic.c", "if (!southern) {", "if (true) {", "taml"),
    ("a reph stays in front", "ui/shape_indic.c", "        im_script_move(run->buf, start, to);\n", "", "deva"),
    ("the older tables are asked", "ui/gpos.c", "if (newer_script != 0u) chosen_script = newer_script;", "", "deva"),
    ("a mark keeps its width", "ui/gpos.c", "const bool narrow = shaper && shaper->narrow_marks;", "const bool narrow = false && shaper;", "mymr"),
    ("a mark goes with the pen", "ui/gpos.c", "ctx->rtl ? pen_between(ctx, p, idx) : w->attach_pen", "pen_between(ctx, p, idx)", "mymr2"),
    ("Thai marks by the features of others", "ui/gpos.c", "->plain_marks)", "->plain_marks && false)", "thai2"),
    ("a lookup sees past its syllable", "ui/gsub.c", "if (ctx->in_syllable && ", "if (false && ", "mymr2"),
    ("a kinzi stays in front", "ui/shape_seasian.c", "        for (size_t i = start; i < letter; ++i) g[i].place = P_BEHIND;\n", "", "mymr"),
]
UNSEEN = "\u200c\u200d\u034f\u00a0 "  # what shows nothing: DirectWrite has a glyph without ink for it, here there is none


def corpora():
    """(name, font, words, the ones of them that are not DirectWrite's)"""
    found = []
    for line in WORDS.read_text(encoding="utf-8").splitlines():
        if line.startswith("="):
            _sign, name, font = line.split()
            found.append((name, font, [], set()))
        elif not line.startswith("#"):
            found[-1][2].append(line.removeprefix("!"))
            if line.startswith("!"):
                found[-1][3].add(line[1:])
    return found


class Syllables(WritingTest):
    answers = {}  # DirectWrite's, once for each script

    def compare(self, font, words, exe=None):
        """The words whose glyphs, or their places, are not those of DirectWrite."""
        left = unicodedata.bidirectional(words[0][0]) == "R"
        font = first_face(font, self.folder / f"{font.stem}.ttf")
        if (font, words[0]) not in self.answers:
            self.answers[font, words[0]] = self.directwrite(font, words, left)
        size, theirs = self.answers[font, words[0]]
        found = characters(font)
        hidden = {0, 1, 2, 3, 65535} | {found[ord(char)] for char in UNSEEN if ord(char) in found}
        ours = self.shaped(font, words, f"{size}{'' if left else 'L'}", exe=exe)
        return self.differences(words, *([[g for g in glyphs if g[0] not in hidden] for glyphs in side] for side in (ours, theirs)))

    def plain(self):
        """A font with a glyph for each sign of ORDERS and the circle, and no tables: (font, sign of each glyph)."""
        signs = sorted({sign for rows in ORDERS.values() for pair in rows for text in pair for sign in text} | {"\u25cc"})
        glyphs = {ord(sign): 100 + n for n, sign in enumerate(signs)}
        return font_with(LATIN, self.folder / "plain.ttf", cmap=cmap_of(glyphs), GSUB=None, GPOS=None, GDEF=None, kern=None), {glyph: chr(char) for char, glyph in glyphs.items()}

    def misplaced(self, exe=None):
        """The scripts whose words do not stand in the order of ORDERS."""
        font, sign = self.plain()
        rows = [(script, *row) for script, found in ORDERS.items() for row in found]
        lines = self.shaped(font, [text for _script, text, _order in rows], "20L", exe=exe)
        return {script: "".join(sign.get(g[0], "?") for g in line) for (script, _text, order), line in zip(rows, lines, strict=True) if "".join(sign.get(g[0], "?") for g in line) != order}

    def test_signs_stand_in_their_order_without_tables(self):
        self.assertEqual({script: ascii(got) for script, got in self.misplaced().items()}, {})

    def test_a_sign_without_a_letter_stands_on_a_circle(self):
        font, sign = self.plain()
        words = ["\u093f", "\u17c4", "\u1b3e", "\u103c"]
        self.assertEqual(["".join(sign[g[0]] for g in line) for line in self.shaped(font, words, "20L")], ["\u093f\u25cc", "\u17c1\u25cc\u17c4", "\u1b3e\u25cc", "\u103c\u25cc"])

    def test_the_split_signs_are_those_of_unicode(self):
        """Every mark of these scripts that Unicode writes as two others, and the five of Khmer that it describes in words alone. The letters below of
        Tibetan, and its two signs that Unicode only likens to others, stay whole in DirectWrite."""
        text = (ROOT / "ui/shape_script.c").read_text(encoding="utf-8")
        table = re.search(r"split_signs\[\] = \{(.*?)\n\};", text, re.S)[1]
        rows = [tuple(int(one, 16) for one in row) for row in re.findall(r"\{ 0x(\w+)u, 0x(\w+)u, 0x(\w+)u \}", table)]
        self.assertEqual(rows, sorted(rows))
        blocks = [(int(a, 16), int(b, 16)) for a, b in re.findall(r"\{ 0x(\w+)u, 0x(\w+)u, IM_OT_TAG", text)]
        self.assertGreater(len(blocks), 60)
        want = []
        for char in (char for first, last in blocks for char in range(first, last + 1) if not 0x0F90 <= char <= 0x0FBC and char not in (0x0F77, 0x0F79)):
            parts = unicodedata.decomposition(chr(char)).removeprefix("<compat> ").split()
            if len(parts) == 2 and unicodedata.category(chr(int(parts[1], 16))) in ("Mn", "Mc", "Lo") and (unicodedata.category(chr(char))[0] == "M" or char in (0x0E33, 0x0EB3) or char >= 0x16D00):
                want.append((char, *(int(one, 16) for one in parts)))
        own = {0x17BE, 0x17BF, 0x17C0, 0x17C4, 0x17C5}
        new = {char for char, _a, _b in rows if not unicodedata.name(chr(char), "")}  # younger than this Python
        self.assertLess(len(new), 16)
        self.assertEqual([row for row in rows if row[0] in own], [(char, 0x17C1, char) for char in sorted(own)])
        self.assertEqual([row for row in rows if row[0] not in own | new], sorted(want))

    def test_chance_text_ends_and_loses_nothing(self):
        """Signs of each script by chance, in a font without tables: each is drawn, a circle at most is added, and the bytes of each belong to the text."""
        draw = random.Random(13)
        starts = [0x0900, 0x0980, 0x0A00, 0x0A80, 0x0B00, 0x0B80, 0x0C00, 0x0C80, 0x0D00, 0x0D80, 0x0E00, 0x0E80, 0x0F00, 0x1000, 0x1780, 0x1A00, 0x1A20, 0x1B00, 0x1B80, 0x1C00, 0xA980,
                  0xAA00, 0x11000, 0x11080, 0x11100, 0x11180, 0x11300, 0x11480, 0x11580]
        blocks = [[chr(char) for char in range(first, first + 0x80) if unicodedata.category(chr(char)) in ("Lo", "Mn", "Mc", "Nd")] for first in starts]
        glyphs = {ord(char): 3 + n for n, char in enumerate(sorted({char for block in blocks for char in block} | {"\u25cc"}))}
        font = font_with(LATIN, self.folder / "chance.ttf", cmap=cmap_of({char: glyph % 2000 + 3 for char, glyph in glyphs.items()}), GSUB=None, GPOS=None, GDEF=None, kern=None)
        words = ["".join(draw.choice(draw.choice((block, block, block, "\u200c\u200d"))) for _ in range(draw.randrange(1, 40))) for block in blocks for _ in range(40)]
        for word, line in zip(words, self.shaped(font, words, "20L"), strict=True):
            size, places = len(word.encode()), {g[3] for g in line}
            self.assertGreaterEqual(len(line), sum(char not in "\u200c\u200d" for char in word), ascii(word))
            self.assertLessEqual(max(places), size - 1, ascii(word))
            self.assertIn(min(places), (0, 3), ascii(word))

    def test_a_planted_fault_is_seen_in_the_order(self):
        """Each change of a shaper puts a sign of these scripts elsewhere."""
        for name, source, old, new, script in FAULTS:
            with self.subTest(fault=name):
                self.assertIn(script, self.misplaced(self.with_fault(name, source, [(old, new)])))

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows and DirectWrite")
    def test_every_word_matches_directwrite(self):
        """The same glyphs in the same places, but for the words that are marked in the file."""
        seen = collections.Counter()
        for name, font, words, known in corpora():
            path = next((path for path in (FONTS / font, (FONTS / font).with_suffix(".ttf")) if path.exists()), None)
            if path is None:
                continue
            seen[font] += 1
            with self.subTest(script=name):
                bad = self.compare(path, words)
                self.assertEqual({word for word, _mine, _theirs in bad} ^ known, set(), next((one for one in bad if one[0] not in known), ""))
        self.assertGreaterEqual(len(seen), 4, seen)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows and DirectWrite")
    def test_a_planted_fault_is_seen_beside_directwrite(self):
        found = {name: (FONTS / font, words, known) for name, font, words, known in corpora()}
        for name, source, old, new, script in FAULTS_BESIDE:
            font, words, known = found[script]
            if not font.exists():
                continue
            with self.subTest(fault=name):
                bad = {word for word, _mine, _theirs in self.compare(font, words, self.with_fault(name, source, [(old, new)]))}
                self.assertNotEqual(bad, known)


if __name__ == "__main__":
    unittest.main()
