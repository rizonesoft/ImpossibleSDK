"""D01 T02 section 12: the letters of Arabic, Syriac, N'Ko and the other scripts whose letters join, against DirectWrite with the fonts of Windows."""
import collections
import json
import os
import platform
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import bootstrap  # noqa: E402
import kit_objects  # noqa: E402
import private_desktop  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/test_joining.c"
BIDI = ROOT / "tests/fixtures/test_bidi.c"
LONG_WORD = "المستقبليةالاستراتيجيةوالمستشفيات"
# (case, key, name of the key) in caret_walks.json where the caret is not WinUI's, each on purpose:
CARET_DIFFERS = [
    (8, 16, "U"),  # Up on the first line: the text box itself stays there (text_box.c), the paragraph's own step goes to the start
    (12, 0, "E"), (12, 1, "D"), (12, 2, "U"),  # the box cuts the caret off at its edge; and after End WinUI goes up and down to the START of a line that
    (14, 3, "U"),                              # reads from the right, on its other side, where here the caret stays below or above the place it left
    (15, 5, "E"),  # one word more on that line in WinUI
    (22, 4, "L"),  # before "a1": WinUI takes the letter for a part of the number
]
ON_WINDOWS = os.name == "nt" or "microsoft" in platform.release().lower()
FONTS = Path(r"C:\Windows\Fonts") if os.name == "nt" else Path("/mnt/c/Windows/Fonts")
LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهويةىءآأؤإئ"
VOWELS = "\u064b\u064c\u064d\u064e\u064f\u0650\u0652\u0670"
SHADDA = "\u0651"
LAM_ALEF = tuple("\u0644" + alef for alef in "\u0627\u0623\u0625\u0622\u0649")


def win_path(path):
    return str(path) if os.name == "nt" else subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()


def vowelled_words(count):
    """Words of two to seven letters, with vowels, with a Shadda before or after its vowel as people type it, and with a Hamza of its own."""
    draw, words = random.Random(12), []
    for _ in range(count):
        word = ""
        for _ in range(draw.randint(2, 7)):
            word += draw.choice(LETTERS)
            kind = draw.random()
            if kind < .25:
                word += draw.choice(VOWELS)
            elif kind < .4:
                word += SHADDA + draw.choice(VOWELS)
            elif kind < .5:
                word += draw.choice(VOWELS) + SHADDA
            elif kind < .55:
                word += draw.choice("\u0653\u0654\u0655") + draw.choice(VOWELS)
        words.append(word)
    return words + ["بِسْمِ اللَّهِ", "مُحَمَّدٌ", "السَّلَامُ", "لاَ", "لاَب", "لآٰ"]


def words_of(letters, marks, count, seed):
    draw = random.Random(seed)
    return ["".join(draw.choice(letters) + (draw.choice(marks) if draw.random() < .3 else "") for _ in range(draw.randint(2, 6))) for _ in range(count)]


def widths(font):
    """The units of an em and the advance of each glyph, read from the file itself."""
    data = font.read_bytes()
    table = {data[at:at + 4]: struct.unpack_from(">I", data, at + 8)[0] for at in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}
    count = struct.unpack_from(">H", data, table[b"hhea"] + 34)[0]
    advances = [struct.unpack_from(">H", data, table[b"hmtx"] + 4 * n)[0] for n in range(count)]
    return struct.unpack_from(">H", data, table[b"head"] + 18)[0], lambda glyph: advances[min(glyph, count - 1)]


class JoiningScripts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="joining-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.folder = Path(cls.temp.name)
        if os.name == "nt":
            part = next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")
            cls.compiler = str(bootstrap.home(part) / "bin/clang.exe")
        else:
            cls.compiler = shutil.which("clang") or shutil.which("cc")
        cls.address = kit_objects.address_flags(cls.compiler, cls.folder, private_desktop.run)
        cls.flags = ["-O1", "-g", "-Wall", "-Wextra", "-Werror", *cls.address, *kit_objects.includes(ROOT)]
        cls.kit = kit_objects.kit(ROOT)
        cls.objects = kit_objects.compiled(cls.compiler, ROOT, cls.kit, cls.folder, cls.flags)
        cls.exe = cls.link("joining", cls.objects)

    @classmethod
    def link(cls, name, objects, fixture=FIXTURE, *defines):
        exe = cls.folder / (name + (".exe" if os.name == "nt" else ""))
        made = subprocess.run([cls.compiler, *cls.flags, *defines, str(fixture), *map(str, objects), "-o", str(exe)], capture_output=True, text=True, timeout=600)
        if made.returncode:
            raise AssertionError(made.stderr[-4000:])
        return exe

    def with_fault(self, name, source, changes, fixture=FIXTURE, *defines):
        text = (ROOT / source).read_text(encoding="utf-8")
        for old, new in changes:
            self.assertGreaterEqual(text.count(old), 1, f"{source} no longer has {old!r}")
            text = text.replace(old, new)
        copy = self.folder / f"{name.replace(' ', '_')}.c"
        copy.write_text(text, encoding="utf-8")
        made = copy.with_suffix(".o")
        done = subprocess.run([self.compiler, *self.flags, "-Wno-error", *defines, "-I", str((ROOT / source).parent), "-c", str(copy), "-o", str(made)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        at = next(n for n, path in enumerate(self.kit) if Path(path) == ROOT / source)
        return self.link(name.replace(" ", "_"), [*self.objects[:at], made, *self.objects[at + 1:]], fixture, *defines)

    def shaped(self, font, words, size, other=None, exe=None):
        """The glyphs of each word: glyph, place, height, byte, and whether the second font drew it. What shows nothing is 65535."""
        batch = self.folder / "words.txt"
        batch.write_text("\n".join(words) + "\n", encoding="utf-8", newline="\n")
        done = private_desktop.run([str(exe or self.exe), str(font), str(batch), str(size), *([str(other)] if other else [])], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout[-500:] + done.stderr[-2000:])
        lines = [[tuple(map(int, one.split(","))) for one in line.split(";")] for line in done.stdout.splitlines()]
        self.assertEqual(len(lines), len(words))
        return lines

    def directwrite(self, font, words):
        """The glyphs of DirectWrite for each word with the place of each: it draws a glyph that runs to the left from the pen, less the advance that
        the font says, whatever kerning did to the pen."""
        size, advance = widths(font)
        batch = self.folder / "dwrite.txt"
        batch.write_text("\n".join(words) + "\n", encoding="utf-8", newline="\n")
        script = self.folder / "dwrite_places.ps1"
        shutil.copyfile(ROOT / "tests/fixtures/dwrite_places.ps1", script)
        done = private_desktop.run(["powershell" if os.name == "nt" else "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win_path(script), "-FontPath", win_path(font),
                                    "-BatchPath", win_path(batch), "-EmSize", str(size), "-RightToLeft"], capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        lines = []
        for line in filter(None, map(str.strip, done.stdout.splitlines())):
            glyphs = [tuple(map(int, one.split(","))) for one in line.split(";")]
            pen, placed = sum(g[1] for g in glyphs), []
            for glyph, width, along, up in glyphs:
                placed.append((glyph, pen - advance(glyph) - along, up))
                pen -= width
            lines.append(placed)
        self.assertEqual(len(lines), len(words))
        return size, lines

    def differences(self, words, ours, theirs):
        """The words whose glyphs, or the places of whose glyphs, are not DirectWrite's. A unit of rounding is allowed for each of the two."""
        bad = []
        for word, mine, other in zip(words, ours, theirs):
            mine, other = sorted(g[:3] for g in mine), sorted(other)
            if [g[0] for g in mine] != [g[0] for g in other] or any(abs(a[1] - b[1]) > 2 or abs(a[2] - b[2]) > 2 for a, b in zip(mine, other)):
                bad.append((word, mine, other))
        return bad

    def justified(self, exe=None):
        """The justified lines that WinUI wrote (tests/fixtures/justified_lines.json: font, width of the lines, text, and for each line the place of the caret
        before each letter, recorded in the runs 52099718961 and 52101227237) whose letters do not take the same room here. WinUI leaves a gap where a letter is drawn out and here
        it is a stroke, but the room is the same. It parts a Lam from its Alef too, and here the two stay one letter and the room goes to the best place that is
        left: of those words only the whole line is compared. Marks take no room of their own: they count with the letter that carries them."""
        groups, bad, parted = collections.defaultdict(list), [], 0
        for font, width, text, lines in json.loads((ROOT / "tests/fixtures/justified_lines.json").read_text(encoding="utf-8")):
            groups[font, width].append((text, lines))
        for (font, width), rows in groups.items():
            batch = self.folder / "lines.txt"
            batch.write_text("\n".join(text for text, _lines in rows) + "\n", encoding="utf-8", newline="\n")
            done = private_desktop.run([str(exe or self.exe), str(FONTS / font), str(batch), "20", "-", str(width)], capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            for (text, lines), line in zip(rows, done.stdout.splitlines(), strict=True):
                room, starts = collections.Counter(), {}
                for at, byte, advance, _stroke in (tuple(map(int, one.split(","))) for one in line.split(";")):
                    room[byte] += advance / 64
                    starts[at] = min(byte, starts.get(at, byte))
                self.assertEqual(sorted(starts), list(range(len(lines))), text)
                for at, places in enumerate(lines):
                    first, letters = len(text.encode()[:starts[at]].decode()), []
                    for n, (one, other) in enumerate(zip(places, places[1:])):
                        byte, letter = len(text[:first + n].encode()), text[first + n]
                        more = room[byte] - (other - one)
                        if letters and unicodedata.combining(letter):
                            letters[-1] += more
                        else:
                            letters.append(more)
                    part = text[first:first + len(places) - 1]
                    whole = any(pair in part for pair in LAM_ALEF) or "\u0644\u0644\u0647" in part
                    parted += whole
                    if abs(sum(letters)) > 0.15 * max(1, len(letters) ** 0.5) or (not whole and any(abs(more) > 0.15 for more in letters)):
                        bad.append((font, text, [round(more, 2) for more in letters]))
        self.assertGreaterEqual(len(groups), 3)
        self.assertLess(parted, 60)
        return bad

    def caret_walks(self, exe):
        """The steps of the caret that are not those of WinUI's text box (tests/fixtures/caret_walks.json: direction, width of the box, text, keys, and after each key the
        byte, the place from the first one and the line, read from the screen in run 52101227237). The box keeps 19 of its width for itself."""
        cases, bad = json.loads((ROOT / "tests/fixtures/caret_walks.json").read_text(encoding="utf-8")), []
        batch = self.folder / "carets.txt"
        batch.write_text("".join(f"BIDI_CARET {flow} {width and width - 19} 20 {text.encode().hex()} {','.join(keys)}\n" for flow, width, text, keys, _steps in cases), encoding="utf-8", newline="\n")
        done = private_desktop.run([str(exe), "--bidi-batch", str(FONTS / "segoeui.ttf"), str(batch)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        for case, ((_flow, _width, _text, keys, theirs), line) in enumerate(zip(cases, done.stdout.splitlines(), strict=True)):
            told = dict(one.split("=", 1) for one in line.split()[1:])
            for step, (key, one, (byte, place, on)) in enumerate(zip(keys, told["steps"].split(","), theirs, strict=True)):
                at, _side, mine, x = map(int, one.split(":"))
                if (at, mine) != (byte, on) or abs((x - int(told["start_x"])) / 65536 - place) > 2:
                    bad.append((case, step, key))
        return bad

    def test_forms_and_mark_order(self):
        done = private_desktop.run([str(self.exe)], capture_output=True, text=True, timeout=300)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "TEST_JOINING_ALL_OK"), done.stderr[-2000:])

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows and DirectWrite")
    def test_vowelled_words_match_directwrite(self):
        """406 vowelled words in five fonts, and N'Ko and Adlam: the same glyphs in the same places."""
        words = vowelled_words(400)
        self.assertGreater(sum(SHADDA in w for w in words), 100)
        corpora = [(name, words) for name in ("segoeui.ttf", "tahoma.ttf", "times.ttf", "arial.ttf", "cour.ttf")]
        corpora += [("ebrima.ttf", words_of([chr(c) for c in range(0x7CA, 0x7E8)], "\u07eb\u07ec\u07ed\u07ee\u07ef\u07f0\u07f1\u07f2\u07f3", 80, 1)),
                    ("ebrima.ttf", words_of([chr(c) for c in range(0x1E922, 0x1E944)], "\U0001E944\U0001E945\U0001E946\U0001E947\U0001E94A", 80, 2))]
        seen = 0
        for name, text in corpora:
            if not (FONTS / name).is_file():
                continue  # a Windows without this font: the count below says how many are asked for
            seen += 1
            with self.subTest(font=name, first=text[0]):
                size, theirs = self.directwrite(FONTS / name, text)
                bad = self.differences(text, self.shaped(FONTS / name, text, size), theirs)
                self.assertEqual(bad[:3], [], f"{len(bad)} of {len(text)} words differ from DirectWrite")
        self.assertGreaterEqual(seen, 4)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_change_of_style_parts_no_word(self):
        """Each second letter in bold, in a run of its own: each letter has the form that it has in the word of one font. Arial has no other forms for
        certain neighbours, as Segoe UI has for a Dad before a Reh: those are a matter within one font."""
        plain, bold = FONTS / "arial.ttf", FONTS / "arialbd.ttf"
        # Without Lam and Alef together, which are one glyph in one font and cannot be in two.
        words = ["".join(c for c in word if c not in "لاآأإ " + VOWELS + SHADDA + "\u0653\u0654\u0655") for word in vowelled_words(60)]
        words = [word for word in words if len(word) > 2]
        self.assertGreater(len(words), 30)
        mixed = self.shaped(plain, words, 2048, bold)
        whole = {False: self.shaped(plain, words, 2048), True: self.shaped(bold, words, 2048)}
        for n, word in enumerate(words):
            self.assertEqual({g[4] for g in mixed[n]}, {0, 1}, word)
            for glyph, _x, _y, byte, is_bold in mixed[n]:
                self.assertEqual(glyph, next(g[0] for g in whole[bool(is_bold)][n] if g[3] == byte), (word, byte, is_bold))

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_what_shows_nothing_is_not_drawn(self):
        """The fonts of Windows have a bar for U+200C and no glyph for others: none of them is drawn or takes room, and the letters beside the first stay apart."""
        beh, teh = "\u0628", "\u062a"
        for name in ("segoeui.ttf", "arial.ttf"):
            apart, joined, *others = self.shaped(FONTS / name, [beh + mark + teh for mark in ("\u200c", "\u200d", "\u034f", "\u2060", "\ufe0f", "\u200b")], 2048)
            alone = [self.shaped(FONTS / name, [word], 2048)[0] for word in (beh, teh, beh + teh)]
            self.assertEqual([g[0] for g in apart], [alone[0][0][0], 65535, alone[1][0][0]] if apart[0][3] == 0 else [alone[1][0][0], 65535, alone[0][0][0]])
            for one in (joined, *others):
                self.assertEqual(sorted(g[:3] for g in one if g[0] != 65535), sorted(g[:3] for g in alone[2]))
                self.assertEqual(sum(g[0] == 65535 for g in one), 1)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_justified_lines_match_winui(self):
        """258 words of Arabic, Syriac and N'Ko in lines that are filled: the stroke is drawn where WinUI makes the room, and as long."""
        differs = self.justified()
        # A word of nothing but Lam and Alef has no place for a stroke here: its line, with no space either, stays as short as it is.
        # And where a word goes on in the next line after a Seen, WinUI puts the room behind that letter, at the end of the line, which then looks too short.
        self.assertEqual([(font, text.split()[0]) for font, text, _letters in differs], [("segoeui.ttf", "\u0644\u0627\u0644\u0627"), ("segoeui.ttf", LONG_WORD)], differs[:5])

    def bare_columns(self, exe=None):
        """Draw a filled line and count the columns of its strokes that have no ink: how many columns, and how many bare ones."""
        batch, picture = self.folder / "picture.txt", self.folder / "picture.pgm"
        batch.write_text("في المستقبل سيكون من الممكن كتابة النصوص العربية بشكل جميل\n", encoding="utf-8", newline="\n")
        seen = bare = 0
        for font in ("segoeui.ttf", "times.ttf"):
            done = private_desktop.run([str(exe or self.exe), str(FONTS / font), str(batch), "26", "-", "330", str(picture)], capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            head, pixels = picture.read_bytes().split(b" 255\n", 1)
            width, height = map(int, head.split()[1:])
            self.assertEqual(len(pixels), width * height)
            pen, line = width * 64, 0
            for on, _byte, advance, stroke in (tuple(map(int, one.split(","))) for one in done.stdout.split(";")):
                if on != line:
                    pen, line = width * 64, on
                pen -= advance
                if line < 2:  # the last lines are not filled, or only their spaces
                    for x in range(pen // 64 + 1, (pen + stroke) // 64):
                        seen += 1
                        bare += min(pixels[x + width * y] for y in range(height * line // 4 if font == "segoeui.ttf" else 28 * line, height)) > 150
        return seen, bare

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_stroke_leaves_no_gap(self):
        """WinUI parts the letters of a word where it makes room. Here the font's own stroke fills it, from letter to letter."""
        seen, bare = self.bare_columns()
        self.assertGreater(seen, 60)
        self.assertEqual(bare, 0)
        for name, source, changes in (("no stroke", "ui/paragraph.c", [("            if (g->stretch > 0) {", "            if (false) {")]),
                                      ("as long as the font has it", "ui/font.c", [("own / 2, sat_fx((int64_t)width - own), argb)", "0, 0, argb)")])):
            with self.subTest(fault=name):
                self.assertGreater(self.bare_columns(self.with_fault(name, source, changes))[1], 0, "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_planted_fault_is_seen_in_filled_lines(self):
        for name, source, changes in (
                ("the first of two", "ui/shape_joining.c", [("rank >= scan->rank", "rank > scan->rank")]),
                ("a seen like others", "ui/shape_joining.c", [("if (b == 's') return 7u;", "")]),
                ("too short a stroke", "ui/paragraph.c", [("extra / (int64_t)words >= least", "extra >= 0")]),
                ("spaces keep one width", "ui/paragraph.c", [("add = cap_i + over / (int64_t)gaps + ((int64_t)gap_idx < over % (int64_t)gaps ? 1 : 0);", "add = cap_i; (void)over;")])):
            with self.subTest(fault=name):
                self.assertGreater(len(self.justified(self.with_fault(name, source, changes))), 2, "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_word_on_two_lines_keeps_its_forms(self):
        """A word of twenty Heh is longer than a line. In Arial that letter has another width at the beginning and at the end of a word than inside it."""
        def inside(exe):
            batch = self.folder / "long.txt"
            batch.write_text("\u0647" * 20 + "\n", encoding="utf-8", newline="\n")
            done = private_desktop.run([str(exe), str(FONTS / "arial.ttf"), str(batch), "20", "-", "60"], capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            glyphs = [tuple(map(int, one.split(","))) for one in done.stdout.split(";")]
            self.assertGreater(glyphs[-1][0], 1)
            widths = [advance - stroke for _line, _byte, advance, stroke in glyphs]
            self.assertNotEqual(widths[0], widths[1])
            self.assertNotEqual(widths[-1], widths[1])
            return {(line != before, line != after) for (before, *_a), (line, *_b), (after, *_c), width in zip(glyphs, glyphs[1:], glyphs[2:], widths[1:]) if abs(width - widths[1]) > 1}

        self.assertEqual(inside(self.exe), set())
        for name, place, seen in (("nothing before", "slice_start, false", (True, False)), ("nothing after", "slice_end, true", (False, True))):
            with self.subTest(fault=name):
                call = f"letter_beside(text, text_len, {place})"
                self.assertIn(seen, inside(self.with_fault(name, "ui/paragraph.c", [(call, "0u")])))

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_the_caret_goes_where_winuis_goes(self):
        exe = self.with_fault("caret", "ui/caret.c", [], BIDI, "-DIM_HOST_TEST")
        self.assertEqual(self.caret_walks(exe), CARET_DIFFERS)
        for name, source, changes in (
                ("the letter after it", "ui/caret.c", [("bool stays = !before_rtl;", "bool stays = false;")]),
                ("a number draws it", "ui/caret.c", [("stays = kind == IM_BIDI_EN || kind == IM_BIDI_AN;", "stays = false;")]),
                ("home at the letter", "ui/caret.c", [("next.affinity = IM_CARET_LINE_START;", "next.affinity = IM_CARET_LEADING;")]),
                ("down at the letter", "ui/caret.c", [("if (ln->base_level == 0u && target_x <= left)", "if (false)")]),
                ("never the line above", "ui/caret.c", [("const uint32_t above = find_line_for_pos(para, pos);\n    pos.affinity = IM_CARET_LEADING;", "pos.affinity = IM_CARET_LEADING;\n    const uint32_t above = find_line_for_pos(para, pos);")])):
            with self.subTest(fault=name):
                self.assertNotEqual(self.caret_walks(self.with_fault(name, source, changes, BIDI, "-DIM_HOST_TEST")), CARET_DIFFERS, "the fault passes")

    def test_a_planted_fault_is_seen_by_the_rules(self):
        for name, source, changes in (
                ("alef joins on", "ui/shape_joining.c", [("t == IM_JOINING_DUAL || t == IM_JOINING_LEFT ||", "t != IM_JOINING_NONE ||")]),
                ("marks part letters", "ui/shape_joining.c", [("if (t == IM_JOINING_TRANSPARENT) continue;", "")]),
                ("no alaph", "ui/shape_joining.c", [("return cp == 0x0710u;", "return cp == 0u;")]),
                ("marks as typed", "ui/shape_joining.c", [("if (arabic && end - i <= 30u)", "if (arabic && end == i)")])):
            with self.subTest(fault=name):
                done = private_desktop.run([str(self.with_fault(name, source, changes))], capture_output=True, text=True, timeout=300)
                self.assertNotEqual(done.returncode, 0, "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows and DirectWrite")
    def test_a_planted_fault_is_seen_beside_directwrite(self):
        words, known = vowelled_words(200), {}
        for name in ("segoeui.ttf", "tahoma.ttf"):
            size, theirs = known[name] = self.directwrite(FONTS / name, words)
            self.assertEqual(self.differences(words, self.shaped(FONTS / name, words, size), theirs), [])
        for name, source, changes in (
                ("isolated forms", "ui/paragraph.c", [("in_glyphs[k].forms = forms[pos + k];", "in_glyphs[k].forms = 0u;")]),
                ("marks as typed", "ui/paragraph.c", [("if (any_forms) ok = order_marks(", "if (any_forms && !raw_count) ok = order_marks(")]),
                ("left to right", "ui/gpos.c", [("ctx.rtl = rtl;", "ctx.rtl = false;")]),
                ("nudge and anchor", "ui/gpos.c", [("ctx->work[pos].x_place = 0;", ""), ("ctx->work[pos].y_place = 0;", "")]),
                ("script lost", "ui/paragraph.c", [("sv.items[sv.count].script_tag = script_tag;", "sv.items[sv.count].script_tag = im_gsub_detect_script(cp_out);")])):
            with self.subTest(fault=name):
                font = "tahoma.ttf" if name == "script lost" else "segoeui.ttf"
                size, theirs = known[font]
                self.assertTrue(self.differences(words, self.shaped(FONTS / font, words, size, exe=self.with_fault(name, source, changes)), theirs), "the fault passes")


if __name__ == "__main__":
    unittest.main()
