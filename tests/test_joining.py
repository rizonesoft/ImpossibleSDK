"""D01 T02 section 12: the letters of Arabic, Syriac, N'Ko and the other scripts whose letters join, against DirectWrite with the fonts of Windows."""
import collections
import json
import os
import platform
import random
import re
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
# Then the byte, the affinity, the line and the place from the first caret, which are right here.
CARET_DIFFERS = {
    (8, 16, "U"): (0, 0, 0, 0),  # Up on the first line: the text box itself stays there (text_box.c), the paragraph's own step goes to the start
    (12, 0, "E"): (21, 1, 0, -126.17), (12, 1, "D"): (32, 0, 1, -72.44), (12, 2, "U"): (21, 1, 0, -126.17),  # the box cuts the caret off at its edge; and
    (14, 3, "U"): (9, 2, 0, -73.36),  # after End WinUI goes up and down to the START of a line that reads from the right, on its other side, where here the
    #                                   caret stays below or above the place it left
    (15, 5, "E"): (24, 1, 2, 62.98),  # one word more on that line in WinUI: "ij kl mn" is as wide as the box, but for the fraction of a pixel that decides
    (22, 4, "L"): (9, 2, 0, -72.38),  # before "a1": WinUI takes the letter for a part of the number
}
# (font, width of the lines, text) in justified_lines.json where the room is not WinUI's, on purpose, with the strokes that are right here: line, byte, 1/64 px.
# A word of nothing but Lam and Alef has no place for one: its line, with no space either, stays as short as it is. And where a word goes on in the next
# line after a Seen, WinUI puts the room behind that letter, at the end of the line, which then looks too short.
STROKES_DIFFER = {
    ("segoeui.ttf", 260, LONG_WORD): [(0, 52, 395)],
    ("segoeui.ttf", 170, "\u0644\u0627\u0644\u0627 " + "\u0627\u0644\u0645\u0633\u062a\u0642\u0628\u0644\u064a\u0629" * 3): [(1, 35, 406)],
}
VOWELLED_LINE = "\u0628\u064e\u0651\u062a \u0633\u0644\u0627\u0645 \u0643\u062a\u0627\u0628 \u0627\u0644\u0644\u0647 \u0645\u0633\u062a\u0642\u0628\u0644 \u0644\u0627 \u0642\u0627\u0644"
ON_WINDOWS = os.name == "nt" or "microsoft" in platform.release().lower()
FONTS = Path(r"C:\Windows\Fonts") if os.name == "nt" else Path("/mnt/c/Windows/Fonts")
LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهويةىءآأؤإئ"
VOWELS = "\u064b\u064c\u064d\u064e\u064f\u0650\u0652\u0670"
SHADDA = "\u0651"
# How good a place for a stroke is, before each letter: inside a word, and when the letter ends it. After a Seen or a Sad it is 7, after a Tatweel 8.
STROKE_BEFORE = {letter: rank for letters, rank in (("دذةۀ", (6, 6)), ("ه", (2, 6)), ("اأإآٱ", (5, 5)), ("كل", (2, 5)), ("بتث", (1, 5)), ("رز", (4, 4)),
                                                     ("يىئ", (1, 4)), ("ؤو", (3, 3)), ("عغفق", (2, 3)), ("ن", (1, 2))) for letter in letters}
JOINS_NOTHING_AFTER = "اأإآٱدذرزوؤةء"
LAM_ALEF = tuple("\u0644" + alef for alef in "\u0627\u0623\u0625\u0622")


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


def tables(font):
    """The tables of a font file."""
    data = font.read_bytes()
    return {data[at:at + 4].decode(): data[slice(*(lambda off, size: (off, off + size))(*struct.unpack_from(">II", data, at + 8)))]
            for at in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}


def font_with(font, out, **changes):
    """The font with other tables, or without one that is None."""
    kept = {name: data for name, data in sorted({**tables(font), **changes}.items()) if data is not None}
    head, body, at = struct.pack(">IHHHH", 0x00010000, len(kept), 0, 0, 0), b"", 12 + 16 * len(kept)
    for name, data in kept.items():
        head += name.encode() + struct.pack(">III", 0, at + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    out.write_bytes(head + body)
    return out


def characters(font):
    """The glyph of each character of the Basic Multilingual Plane, from the table that Windows reads."""
    cmap, found = tables(font)["cmap"], {}
    at = next(off for platform_id, encoding, off in struct.iter_unpack(">HHI", cmap[4:4 + 8 * struct.unpack_from(">H", cmap, 2)[0]]) if (platform_id, encoding) == (3, 1))
    count = struct.unpack_from(">H", cmap, at + 6)[0] // 2
    ends, starts, deltas, offsets = (struct.unpack_from(f">{count}H", cmap, at + 14 + 2 * count * n + 2 * (n > 0)) for n in range(4))
    for n in range(count):
        for char in range(starts[n], min(ends[n], 0xFFFE) + 1):
            glyph = char
            if offsets[n]:
                glyph = struct.unpack_from(">H", cmap, at + 16 + 6 * count + 2 * n + offsets[n] + 2 * (char - starts[n]))[0]
            if glyph or not offsets[n]:
                found[char] = (glyph + deltas[n]) & 0xFFFF
    return found


def cmap_of(found):
    groups = b"".join(struct.pack(">III", char, char, glyph) for char, glyph in sorted(found.items()))
    return struct.pack(">HHHHI", 0, 1, 3, 10, 12) + struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(groups) // 12) + groups


def table_of(features, kind, subtable, required=False):
    """A table of Arabic with one lookup of one kind, which all the features ask for. required says that the first of them is on whatever a program asks."""
    script = b"arab" + struct.pack(">H", 8) + struct.pack(">HH", 4, 0)
    listed = range(1 if required else 0, len(features))
    script += struct.pack(">HHH", 0, 0 if required else 0xFFFF, len(listed)) + struct.pack(f">{len(listed)}H", *listed)
    scripts = struct.pack(">H", 1) + script
    first = 2 + 6 * len(features)
    listed = struct.pack(">H", len(features)) + b"".join(tag.encode() + struct.pack(">H", first + 6 * n) for n, tag in enumerate(features)) + struct.pack(">HHH", 0, 1, 0) * len(features)
    lookups = struct.pack(">HH", 1, 4) + struct.pack(">HHHH", kind, 0, 1, 8) + subtable
    return struct.pack(">HHHHH", 1, 0, 10, 10 + len(scripts), 10 + len(scripts) + len(listed)) + scripts + listed + lookups


def in_a_circle(kind, features, glyphs):
    """A table whose one lookup, of the kind that looks at what stands around, calls itself at each glyph."""
    return table_of(features, kind, struct.pack(">HHHHHH", 3, 1, 1, 12, 0, 0) + struct.pack(">HHHHH", 2, 1, 0, glyphs - 1, 0))


def put_for(kind, glyph, other):
    """What a lookup of a kind needs to put another glyph for one, for two of them (4), or before and after a second time (2)."""
    at = struct.pack(">HHH", 1, 1, glyph)
    return {1: struct.pack(">HHHH", 2, 8, 1, other) + at,
            2: struct.pack(">HHHH", 1, 8, 1, 14) + at + struct.pack(">HHH", 2, glyph, other),
            3: struct.pack(">HHHH", 1, 8, 1, 14) + at + struct.pack(">HH", 1, other),
            4: struct.pack(">HHHH", 1, 8, 1, 14) + at + struct.pack(">HHHHH", 1, 4, other, 2, glyph),
            8: struct.pack(">HHHHHH", 1, 12, 0, 0, 1, other) + at}[kind]


def stroke_byte(piece, starts):
    """Where the stroke of a part of a word goes, by the rule that WinUI's lines follow: the byte of what stands before it, or None. Written from the rule and
    not from the code. starts are the bytes at which a glyph begins: nothing parts the letters of one sign."""
    letters = [(len(piece[:n].encode()), letter) for n, letter in enumerate(piece) if not unicodedata.combining(letter)]
    best = (0, None)
    for n, ((_at, before), (at, letter)) in enumerate(zip(letters, letters[1:])):
        if before in JOINS_NOTHING_AFTER or letter == "\u0621" or at not in starts or (before == "\u0644" and letter in "\u0627\u0623\u0625\u0622"):
            continue
        ends = n + 2 == len(letters) or letter in JOINS_NOTHING_AFTER or letters[n + 2][1] == "\u0621"
        rank = 8 if before == "\u0640" else 7 if before in "\u0633\u0634\u0635\u0636" else STROKE_BEFORE.get(letter, (2, 2))[ends]
        best = max(best, (rank, at), key=lambda one: (one[0], one[1] or 0))
    if best[1] is None:
        return None
    before = piece.encode()[:best[1]].decode()
    return len(before[:-1].encode())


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
        made = private_desktop.run([cls.compiler, *cls.flags, *defines, str(fixture), *map(str, objects), "-o", str(exe)], capture_output=True, text=True, timeout=600)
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
        done = private_desktop.run([self.compiler, *self.flags, "-Wno-error", *defines, "-I", str((ROOT / source).parent), "-c", str(copy), "-o", str(made)], capture_output=True, text=True, timeout=300)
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

    def filled(self, font, texts, width, size=20, other="-", exe=None, picture=()):
        """The filled lines of each text: line, byte, advance and stroke of each glyph, the last two in 1/64 px. other is a second font for each second letter,
        or for what the first one lacks when "+" stands before it. picture is the file for a picture of the first text."""
        batch = self.folder / "lines.txt"
        batch.write_text("\n".join(texts) + "\n", encoding="utf-8", newline="\n")
        done = private_desktop.run([str(exe or self.exe), str(font), str(batch), str(size), str(other), str(width), *map(str, picture)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        lines = [[tuple(map(int, one.split(","))) for one in line.split(";")] for line in done.stdout.splitlines()]
        self.assertEqual(len(lines), len(texts))
        return lines

    def justified(self, exe=None, change=None):
        """The justified lines that WinUI wrote (tests/fixtures/justified_lines.json: font, width of the lines, text, and for each line the place of the caret
        before each letter, recorded in the runs 52099718961 and 52101227237) whose letters do not take the same room here, with the strokes that they have. WinUI
        leaves a gap where a letter is drawn out and here it is a stroke, but the room is the same. It parts a Lam from its Alef too, and the letters of Allah: here
        they stay one sign and the room goes to the best place that is left. Of such a word only the letters at the two places may be of another width, and the word
        as a whole may not. Where no place is left in it, its room goes to the other strokes of the line in equal parts, or to the spaces when there are none. Marks take
        no room of their own: they count with the letter that carries them. And nobody is excused from this: without its stroke each letter, also one of a sign, is
        as wide as in the same text in one line that is not filled, and a word has one stroke at most. change gets the font, the width and the text, and the glyphs, and may give others."""
        groups, bad, parted = collections.defaultdict(list), {}, 0
        for font, width, text, lines in json.loads((ROOT / "tests/fixtures/justified_lines.json").read_text(encoding="utf-8")):
            groups[font, width].append((text, lines))
        for (font, width), rows in groups.items():
            texts = [text for text, _lines in rows]
            for (text, lines), glyphs, loose in zip(rows, self.filled(FONTS / font, texts, width, exe=exe), self.filled(FONTS / font, texts, 30000), strict=True):
                self.assertFalse(any(at or stroke for at, _byte, _advance, stroke in loose), text)
                glyphs = change((font, width, text), glyphs) if change else glyphs
                room, starts, strokes = collections.Counter(), {}, [(at, byte, stroke) for at, byte, _advance, stroke in glyphs if stroke]
                for at, byte, advance, _stroke in glyphs:
                    room[byte] += advance / 64
                    starts[at] = min(byte, starts.get(at, byte))
                self.assertEqual(sorted(starts), list(range(len(lines))), text)
                plain, spaces = collections.Counter(), {len(text[:n].encode()) for n, letter in enumerate(text) if letter == " "}
                for _at, byte, advance, stroke in glyphs:
                    plain[byte] += advance - stroke
                for _at, byte, advance, _stroke in loose:
                    plain[byte] -= advance
                wrong = any(abs(more) > 2 for byte, more in plain.items() if byte not in spaces)
                for word in re.finditer(r"\S+", text):
                    begin, end = len(text[:word.start()].encode()), len(text[:word.end()].encode())
                    each = collections.Counter(on for on, byte, _stroke in strokes if begin <= byte < end)
                    wrong |= any(count > 1 for count in each.values())
                for at, places in enumerate(lines):
                    first, letters = len(text.encode()[:starts[at]].decode()), []
                    for n, (one, other) in enumerate(zip(places, places[1:])):
                        byte, letter = len(text[:first + n].encode()), text[first + n]
                        more = room[byte] - (other - one)
                        if letters and unicodedata.combining(letter):
                            letters[-1] = (letters[-1][0], letters[-1][1] + more)
                        else:
                            letters.append((first + n, more))
                    part = text[first:first + len(places) - 1]
                    signs = [(first + m, first + m + len(sign)) for sign in (*LAM_ALEF, "\u0644\u0644\u0647") for m in range(len(part)) if part.startswith(sign, m)]
                    # A font may draw what stands before it with it, as the Alef of Allah: a letter without a glyph is part of the one before.
                    signs = [(max(n for n in range(first, a + 1) if n == first or len(text[:n].encode()) in room), b) for a, b in signs]
                    mixed = [range(first + m.start(), first + m.end()) for m in re.finditer(r"\S+", part) if any(first + m.start() <= a < first + m.end() for a, _b in signs)]
                    parted += bool(signs)
                    for a, b in signs:  # one glyph, or two that touch: nothing between them
                        wrong |= any(stroke for on, byte, stroke in strokes if on == at and len(text[:a].encode()) <= byte < len(text[:b - 1].encode()))
                    wrong |= abs(sum(more for _n, more in letters)) > 0.15 * max(1, len(letters) ** 0.5)
                    drawn = {max(n for n, _more in letters if len(text[:n].encode()) <= byte) for on, byte, _stroke in strokes if on == at}
                    free = {n for a, b in signs for n in range(a, b)}
                    left = [word for word in mixed if any(a in word and sum(more for n, more in letters if a <= n < b) < -0.15 for a, b in signs)]  # WinUI put room into a sign
                    homeless = any(not drawn & set(word) for word in left)
                    for word in left:
                        inside = [more for n, more in letters if n in word]
                        wrong |= not homeless and abs(sum(inside)) > 0.15 * max(1, len(inside) ** 0.5)
                        free |= drawn & set(word)
                    share = drawn - free if drawn else {n for n, _more in letters if text[n] == " "}
                    given = [more for n, more in letters if n in share]
                    if homeless and given:
                        wrong |= min(given) < 0.15 or max(given) - min(given) > 0.3
                        free |= share
                    wrong |= any(abs(more) > 0.15 for n, more in letters if n not in free)
                if wrong:
                    bad[font, width, text] = strokes
        self.assertEqual(len(groups), 12)
        self.assertGreater(parted, 20)
        return bad

    def caret_walks(self, exe):
        """The steps of the caret, each with where it went, that are not those of WinUI's text box (tests/fixtures/caret_walks.json: direction, width of the box, text, keys, and after each key the
        byte, the place from the first one and the line, read from the screen in run 52101227237). The box keeps 19 of its width for itself."""
        cases, bad = json.loads((ROOT / "tests/fixtures/caret_walks.json").read_text(encoding="utf-8")), {}
        batch = self.folder / "carets.txt"
        batch.write_text("".join(f"BIDI_CARET {flow} {width and width - 19} 20 {text.encode().hex()} {','.join(keys)}\n" for flow, width, text, keys, _steps in cases), encoding="utf-8", newline="\n")
        done = private_desktop.run([str(exe), "--bidi-batch", str(FONTS / "segoeui.ttf"), str(batch)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        for case, ((_flow, _width, _text, keys, theirs), line) in enumerate(zip(cases, done.stdout.splitlines(), strict=True)):
            told = dict(one.split("=", 1) for one in line.split()[1:])
            for step, (key, one, (byte, place, on)) in enumerate(zip(keys, told["steps"].split(","), theirs, strict=True)):
                at, side, mine, x = map(int, one.split(":"))
                x = (x - int(told["start_x"])) / 65536
                if (at, mine) != (byte, on) or abs(x - place) > 2:
                    right = CARET_DIFFERS.get((case, step, key))
                    bad[case, step, key] = right if right and (at, side, mine) == right[:3] and abs(x - right[3]) < 0.5 else (at, side, mine, x)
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
            seen += 1
            with self.subTest(font=name, first=text[0]):
                size, theirs = self.directwrite(FONTS / name, text)
                bad = self.differences(text, self.shaped(FONTS / name, text, size), theirs)
                self.assertEqual(bad[:3], [], f"{len(bad)} of {len(text)} words differ from DirectWrite")
        self.assertEqual(seen, 7)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_change_of_style_parts_no_word(self):
        """Sixty words with marks, each second sign in bold in a run of its own: each letter has the form that it has in the word of one font. Arial has no other
        forms for certain neighbours, as Segoe UI has for a Dad before a Reh: those are a matter within one font. A Shadda with its vowel is one glyph of
        Arial, and no glyph can be in two fonts: those stand below."""
        plain, bold = FONTS / "arial.ttf", FONTS / "arialbd.ttf"
        words = [re.sub("[\u0653\u0654\u0655]", "", re.sub(f"{SHADDA}|\u0644(?=[\u064b-\u0655\u0670]*[\u0627\u0622\u0623\u0625])| ", "", word)) for word in vowelled_words(80)]
        words = [word for word in words if sum(not unicodedata.combining(c) for c in word) > 2][:60]
        self.assertEqual(len(words), 60)
        self.assertGreater(sum(any(map(unicodedata.combining, word)) for word in words), 30)
        mixed = self.shaped(plain, words, 2048, bold)
        whole = {False: self.shaped(plain, words, 2048), True: self.shaped(bold, words, 2048)}
        for n, word in enumerate(words):
            self.assertEqual({g[4] for g in mixed[n]}, {0, 1}, word)
            for glyph, _x, _y, byte, is_bold, _wide in mixed[n]:
                self.assertEqual(glyph, next(g[0] for g in whole[bool(is_bold)][n] if g[3] == byte), (word, byte, is_bold))
        # Lam in one font and Alef in the other are two letters, each in the form it has beside another letter: joined, and not one sign.
        (lam, alef), = self.shaped(plain, ["\u0644\u0627"], 2048, bold)
        (first, _last), = self.shaped(plain, ["\u0644\u0628"], 2048)
        (_first, last), = self.shaped(bold, ["\u0628\u0627"], 2048)
        self.assertEqual((lam[0], alef[0]), (first[0], last[0]))
        self.assertEqual(len(self.shaped(plain, ["\u0644\u0627"], 2048)[0]), 1)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_what_shows_nothing_is_not_drawn(self):
        """The fonts of Windows have a bar for U+200C and no glyph for others: none of them is drawn or takes room, whether or not the font has tables that join,
        and they still decide what the letters beside them look like."""
        beh, teh = "\u0628", "\u062a"
        marks = "\u200c\u180e\u2068\u200d\u034f\u2060\u2061\u2064\ufe00\ufe0f\u200b\ufeff\u180b\u200f\U000e0100"  # the first three part letters, as Unicode says of them
        for name in ("segoeui.ttf", "arial.ttf"):
            for font in (FONTS / name, font_with(FONTS / name, self.folder / f"bare-{name}", GSUB=None, GPOS=None, GDEF=None, kern=None)):
                every = self.shaped(font, [beh + mark + teh for mark in marks], 2048)
                alone = [self.shaped(font, [word], 2048)[0] for word in (beh, teh, beh + teh)]
                for one in every[:3]:
                    self.assertEqual([(g[0], g[5]) for g in one], [(alone[0][0][0], alone[0][0][5]), (65535, 0), (alone[1][0][0], alone[1][0][5])])
                for mark, one in zip(marks[3:], every[3:], strict=True):
                    self.assertEqual([g[:3] for g in one if g[0] != 65535], [g[:3] for g in alone[2]], hex(ord(mark)))
                    self.assertEqual([g[5] for g in one if g[0] == 65535], [0], hex(ord(mark)))
                bare = self.picture(font, beh + teh, 100, 30)[1:]
                for mark in marks[3:]:
                    self.assertEqual(self.picture(font, beh + mark + teh, 100, 30)[1:], bare, hex(ord(mark)))
        # What is not hidden is seen: the bar of U+200C, which Arial has.
        shown = self.with_fault("nothing is hidden", "ui/paragraph.c", [("if (!im_unicode_default_ignorable(cp)) continue;", "continue;")])
        self.assertNotIn(65535, [g[0] for g in self.shaped(FONTS / "arial.ttf", [beh + "\u200c" + teh], 2048, exe=shown)[0]], "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_what_stands_for_something_is_kept(self):
        """The fillers of Hangul stand for a letter and have its room. A soft hyphen is where a word may be broken: inside a line it shows nothing."""
        arial, soft = FONTS / "arial.ttf", "\u00ad"
        self.assertEqual(self.picture(arial, f"mmmm{soft}mmmm", 300, 20)[1:], self.picture(arial, "mmmmmmmm", 300, 20)[1:])
        self.assertEqual({g[0] for g in self.filled(arial, [f"mmmm{soft}mmmm"], 90)[0] if g[1] > 4}, {1})
        malgun = FONTS / "malgun.ttf"
        size, advance = widths(malgun)
        filler, = self.shaped(malgun, ["\u3164"], size)[0]
        self.assertEqual((filler[0], filler[5]), (characters(malgun)[0x3164], advance(filler[0])))

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_justified_lines_match_winui(self):
        """258 words of Arabic, Syriac and N'Ko in lines that are filled, and texts in three fonts and three widths: the stroke is drawn where WinUI makes the
        room, and as long. Where the room is not WinUI's, it is what is written down above."""
        self.assertEqual(self.justified(), STROKES_DIFFER)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_each_word_has_its_stroke_in_the_place_of_the_rule(self):
        """The same lines against the rule, which stroke_byte says in other words than ui/shape_joining.c: with Lam and Alef in one sign, one stroke in each word
        that has a place, all of one length."""
        groups, seen = collections.defaultdict(list), 0
        for font, width, text, _lines in json.loads((ROOT / "tests/fixtures/justified_lines.json").read_text(encoding="utf-8")):
            if font in ("segoeui.ttf", "arial.ttf", "times.ttf") and all(0x620 <= ord(c) < 0x700 or c == " " for c in text):
                groups[font, width].append(text)
        for (font, width), texts in groups.items():
            for text, glyphs in zip(texts, self.filled(FONTS / font, texts, width)):
                for line in sorted({g[0] for g in glyphs}):
                    strokes = {byte: stroke for on, byte, _advance, stroke in glyphs if on == line and stroke}
                    if not strokes:
                        continue  # the last line, or one whose room is less than a stroke
                    starts = {byte for on, byte, *_rest in glyphs if on == line}
                    begin, end = min(starts), max(starts)
                    end += len(text.encode()[end:].decode()[0].encode())
                    want = set()
                    for word in re.finditer(rb"[^ ]+", text.encode()[begin:end]):
                        place = stroke_byte(word[0].decode(), {byte - begin - word.start() for byte in starts})
                        want |= set() if place is None else {begin + word.start() + place}
                    self.assertEqual(set(strokes), want, (font, width, text, line))
                    self.assertLessEqual(max(strokes.values()) - min(strokes.values()), 1, text)
                    seen += len(strokes)
        self.assertGreater(seen, 250)

    def picture(self, font, text, width, size, other="-", exe=None):
        """The text as it is drawn: its glyphs as filled says them, the first row of each line, the width, and the pixels."""
        out = self.folder / "picture.pgm"
        glyphs, = self.filled(font, [text], width, size, other, exe, [out])
        tops, measures, pixels = out.read_bytes().split(b"\n", 2)
        across, down, _most = map(int, measures.split())
        pixels = pixels[-across * down:]
        self.assertEqual(len(pixels), across * down)
        return glyphs, [*map(int, tops.split()[2:]), down], across, pixels

    def loose_joints(self, font, text, width, size, other="-", exe=None):
        """Draw a text and follow the ink from each letter to the one it joins, over the stroke when there is one: how many joints, how many strokes among them, and
        the letters at which the ink ends or jumps. Only the rows of the line itself count."""
        glyphs, tops, across, pixels = self.picture(font, text, width, size, other, exe)
        where, pen, line, joints, strokes, loose = {}, across * 64, 0, 0, 0, []
        for on, byte, advance, stroke in glyphs:
            if on != line:
                pen, line = across * 64, on
            pen -= advance
            where[byte] = on, pen, stroke
        letters = [(len(text[:n].encode()), letter) for n, letter in enumerate(text)]
        for (byte, letter), (after, other_letter) in zip(letters, letters[1:]):
            if " " in (letter, other_letter) or letter in JOINS_NOTHING_AFTER or where[byte][0] != where[after][0]:
                continue
            line, pen, stroke = where[byte]
            joints += 1
            strokes += stroke > 0
            rows, reached = range(tops[line], tops[line + 1]), None
            for x in range(min((pen + stroke) // 64 + 1, across - 1), max(pen // 64 - 2, -1), -1):
                ink = {y for y in rows if pixels[x + across * y] < 200}
                near = ink if reached is None else {y for y in ink if {y - 1, y, y + 1} & reached}
                while more := {y for y in ink - near if {y - 1, y + 1} & near}:
                    near |= more
                reached = near
                if not reached:
                    loose.append((letter, byte, x))
                    break
        return joints, strokes, loose

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_the_ink_goes_from_letter_to_letter(self):
        """WinUI parts the letters of a word where it makes room. Here the font's own stroke fills it and touches the letter on each side, at the size of text and
        larger, and also where the letters are bold by turns."""
        text = "في المستقبل سيكون من الممكن كتابة النص بشكل جميل"
        cases = [("segoeui.ttf", 26, "-"), ("segoeui.ttf", 14, "-"), ("times.ttf", 26, "-"), ("arial.ttf", 16, "-"), ("segoeui.ttf", 20, "segoeuib.ttf"), ("arial.ttf", 26, "arialbd.ttf")]
        for font, size, bold in cases:
            with self.subTest(font=font, size=size, bold=bold):
                joints, strokes, loose = self.loose_joints(FONTS / font, text, size * 13, size, bold if bold == "-" else FONTS / bold)
                self.assertGreater(joints, 20)
                self.assertGreater(strokes, 3)
                self.assertEqual(loose, [])
        for name, source, changes in (("no stroke", "ui/paragraph.c", [("            if (g->stretch > 0) {", "            if (false) {")]),
                                      ("as long as the font has it", "ui/font.c", [("own / 2, sat_fx((int64_t)width - own), argb)", "0, 0, argb)")]),
                                      ("too high a stroke", "ui/paragraph.c", [("stroke, clamp_fx(sx), (im_fixed)(g->y + origin_y),", "stroke, clamp_fx(sx), (im_fixed)(g->y + origin_y - 5 * IM_ONE),")]),
                                      ("a stroke beside its place", "ui/paragraph.c", [("int64_t sx = g->x + origin_x +", "int64_t sx = g->x + 4 * IM_ONE + origin_x +")])):
            with self.subTest(fault=name):
                self.assertTrue(self.loose_joints(FONTS / "segoeui.ttf", text, 338, 26, exe=self.with_fault(name, source, changes))[2], "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_the_pointer_and_broken_text(self):
        """In a line with strokes the pointer, the arrow keys and the selection find the letters and no more, marks are in order however many there are, and
        bytes that are no UTF-8 stay letters of their own."""
        for font in ("segoeui.ttf", "arial.ttf", "times.ttf", "tahoma.ttf"):
            with self.subTest(font=font):
                done = private_desktop.run([str(self.exe), "--text", str(FONTS / font)], capture_output=True, text=True, timeout=300)
                self.assertEqual((done.returncode, done.stdout.strip()), (0, "TEST_JOINING_ALL_OK"), done.stderr[-2000:])
        for name, source, changes in (
                ("marks by chance", "ui/paragraph.c", [("items[to] = from == i ? first : items[from];", "items[to] = items[from];")]),
                ("room that no letter has", "ui/paragraph.c", [("        g->advance = clamp_fx((int64_t)g->advance + add);\n", "")])):
            with self.subTest(fault=name):
                done = private_desktop.run([str(self.with_fault(name, source, changes)), "--text", str(FONTS / "segoeui.ttf")], capture_output=True, text=True, timeout=300)
                self.assertNotEqual(done.returncode, 0, "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_long_text_takes_its_time_and_no_more(self):
        """Two hundred thousand marks, a hundred thousand joiners, letters of one word or broken bytes, and twenty thousand words, in filled lines: eight times the text takes eight
        times as long and not sixty-four. In a font with strokes, and in one without, where a line looks for room between its letters."""
        arial = FONTS / "arial.ttf"
        bare = font_with(arial, self.folder / "no_stroke.ttf", cmap=cmap_of({char: glyph for char, glyph in characters(arial).items() if char != 0x640}))
        for font in (FONTS / "segoeui.ttf", bare):
            done = private_desktop.run([str(self.exe), "--long", str(font)], capture_output=True, text=True, timeout=300)
            self.assertEqual((done.returncode, done.stdout.splitlines()[-1:]), (0, ["TEST_JOINING_ALL_OK"]), done.stdout + done.stderr[-2000:])
        slow = self.with_fault("each line from the first letter", "ui/paragraph.c", [("            gap_scan_begin(&scan, glyphs[ln->glyph_start].byte_offset);\n", "            gap_scan_begin(&scan, 0u);\n")])
        done = private_desktop.run([str(slow), "--long", str(bare), "words of two letters"], capture_output=True, text=True, timeout=300)
        self.assertNotEqual(done.returncode, 0, "the fault passes: " + done.stdout)
        self.assertIn("for an eighth", done.stdout + done.stderr)  # it is the growth that is refused, however fast the machine is

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_font_that_lacks_or_breaks_something_still_shows_the_letters(self):
        """Arial without its Tatweel, without the tables that join, with tables that lead in a circle and with 40 that are damaged by chance, and with letters from
        another font: each text has all its letters, each of a width that a letter has, and what cannot be drawn out leaves the room to the spaces."""
        arial, made = FONTS / "arial.ttf", self.folder / "made.ttf"
        whole, glyphs = tables(arial), struct.unpack_from(">H", tables(arial)["maxp"], 4)[0]
        texts = [VOWELLED_LINE, "\u0643\u062a\u0628 \u0633\u064a\u0643\u0648\u0646 \u0645\u0646 \u0643\u062a\u0627\u0628\u0629 \u062c\u0645\u064a\u0644 \u0645\u0633\u062a\u0642\u0628\u0644"]

        def lines_of(font, other="-", signs=True, exe=None):
            """Whether there are strokes, after a look at each text: signs says that letters may stand together in one glyph."""
            strokes, natural = False, collections.defaultdict(lambda: collections.defaultdict(list))
            for text, line in zip(texts, self.filled(font, texts, 5000, other=other, exe=exe)):  # in one line, which is the last and stays as it is
                for _on, byte, advance, _stroke in line:
                    natural[text][byte].append(advance)
            for text, line in zip(texts, self.filled(font, texts, 100, other=other, exe=exe)):
                found = {byte for _on, byte, _advance, _stroke in line}
                missing = [c for n, c in enumerate(text) if len(text[:n].encode()) not in found and not unicodedata.combining(c)]
                self.assertLess(len(missing), 6 if signs else 1, missing)
                for on in range(line[-1][0]):
                    glyphs_of = [g for g in line if g[0] == on]
                    self.assertTrue(all(0 <= advance < 100 * 64 for _on, _byte, advance, _stroke in glyphs_of))
                    ends = glyphs_of[-1]
                    room = sum(g[2] for g in glyphs_of) - (ends[2] if text.encode()[ends[1]:ends[1] + 1] == b" " else 0)
                    for _on, byte, advance, stroke in glyphs_of:  # the room goes to the strokes and the spaces, and never between two letters
                        self.assertTrue(stroke or text.encode()[byte:byte + 1] == b" " or abs(advance - natural[text][byte].pop(0)) < 2, (text, on, byte))
                    if any(text.encode()[g[1]:g[1] + 1] == b" " for g in glyphs_of[1:-1]) or any(g[3] for g in glyphs_of):  # a word alone has nothing to fill the line with
                        self.assertLess(abs(room - 100 * 64), 8, (text, on))
                strokes |= any(g[3] for g in line)
            return strokes

        self.assertTrue(lines_of(arial))
        without = {char: glyph for char, glyph in characters(arial).items() if char != 0x640}
        self.assertEqual(len(characters(arial)) - 1, len(without))
        self.assertFalse(lines_of(font_with(arial, made, cmap=cmap_of(without))))
        self.assertTrue(lines_of(font_with(arial, made, cmap=cmap_of(characters(arial)))))
        self.assertFalse(lines_of(font_with(arial, made, GSUB=None), signs=False))
        self.assertFalse(lines_of(font_with(arial, made, GSUB=None, GPOS=None, GDEF=None), signs=False))
        self.assertTrue(lines_of(font_with(arial, made, GPOS=None)))
        forms = in_a_circle(5, ["fina", "init", "isol", "medi", "rlig"], glyphs)
        self.assertFalse(lines_of(font_with(arial, made, GSUB=forms, GPOS=in_a_circle(7, ["kern", "mark", "mkmk"], glyphs)), signs=False))
        draw = random.Random(5)
        for n in range(40):
            changed = {}
            for name in ("GSUB", "GPOS", "GDEF"):
                data = bytearray(whole[name])
                for _ in range(draw.choice((1, 4, 40))):
                    data[draw.randrange(len(data) if draw.random() < .5 else 400)] = draw.choice((0, 1, 255, draw.randrange(256)))
                changed[name] = bytes(data[:draw.randrange(4, len(data))] if n % 4 == 3 else data)
            with self.subTest(damaged=n):
                for text, line in zip(texts, self.filled(font_with(arial, made, **changed), texts, 100)):
                    self.assertTrue(all(0 <= byte < len(text.encode()) and advance < 1 << 21 for _on, byte, advance, _stroke in line))
        # A table that puts a glyph which the font does not have: that one change is left out, whatever kind of lookup asks for it, and the letters stay.
        beh = characters(arial)[0x628]
        plain, = self.shaped(font_with(arial, made, GSUB=None), ["\u0628\u0628"], 2048)
        for kind in (1, 2, 3, 4, 8):
            for other in (glyphs, 0xFFFF):
                with self.subTest(kind=kind, other=other):
                    self.assertEqual(self.shaped(font_with(arial, made, GSUB=table_of(["ccmp"], kind, put_for(kind, beh, other))), ["\u0628\u0628"], 2048)[0], plain)
            changed, = self.shaped(font_with(arial, made, GSUB=table_of(["ccmp"], kind, put_for(kind, beh, beh + 1))), ["\u0628\u0628"], 2048)
            self.assertNotEqual(changed, plain, "the table of the test does nothing")
        # A feature that is always on is for its own form all the same: the first letter here, and not the last.
        for required in (False, True):
            forms = self.shaped(font_with(arial, made, GSUB=table_of(["init"], 1, put_for(1, beh, beh + 1), required)), ["\u0628\u0628\u0628"], 2048)[0]
            self.assertEqual([g[0] for g in forms], [beh + 1, beh, beh], required)
        # Two letters in two fonts, of which the second does not join: a stroke would end in the air.
        bare = font_with(arial, self.folder / "alone.ttf", GSUB=None)
        pairs = ["\u0628\u0628 " * 20]
        self.assertTrue(any(g[3] for g in self.filled(arial, pairs, 60, other=FONTS / "arialbd.ttf")[0]))
        self.assertFalse(any(g[3] for g in self.filled(arial, pairs, 60, other=bare)[0]))
        # A font of Latin letters with Arial for the others, and one that has the letters but not all of them.
        self.assertTrue(lines_of(ROOT / "fonts/selawk.ttf", f"+{arial}"))
        few = {char: glyph for char, glyph in characters(arial).items() if char not in (0x633, 0x62a)}
        lines_of(font_with(arial, made, cmap=cmap_of(few)), f"+{FONTS / 'times.ttf'}")
        fault = self.with_fault("a stroke between letters apart", "ui/paragraph.c", [("if (!is_drawn_joined(g, text, text_len)) return false;", "")])
        self.assertTrue(lines_of(font_with(arial, made, GSUB=None), signs=False, exe=fault), "the fault passes")
        fault = self.with_fault("a stroke that ends in the air", "ui/paragraph.c", [("&& !im_gsub_joins(after->font)) return false;", "&& !after->font) return false;")])
        self.assertTrue(any(g[3] for g in self.filled(arial, pairs, 60, other=bare, exe=fault)[0]), "the fault passes")
        fault = self.with_fault("room behind a vowel", "ui/paragraph.c", [("if (type != IM_JOINING_TRANSPARENT) s->joined = type != IM_JOINING_NONE;", "s->joined = type != IM_JOINING_NONE && type != IM_JOINING_TRANSPARENT;")])
        with self.assertRaises(AssertionError, msg="the fault passes"):
            lines_of(font_with(arial, made, GSUB=None), signs=False, exe=fault)
        fault = self.with_fault("any number is a glyph", "ui/gsub.c", [("return gid < ctx->font->metrics.num_glyphs;", "(void)ctx; return gid <= 0xFFFFu;")])
        with self.assertRaises(AssertionError, msg="the fault passes"):
            self.shaped(font_with(arial, made, GSUB=table_of(["ccmp"], 1, put_for(1, beh, 0xFFFF))), ["\u0628\u0628"], 2048, exe=fault)

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_planted_fault_is_seen_in_filled_lines(self):
        for name, source, changes in (
                ("the first of two", "ui/shape_joining.c", [("rank >= scan->rank", "rank > scan->rank")]),
                ("a seen like others", "ui/shape_joining.c", [("if (b == 's') return 7u;", "")]),
                ("too short a stroke", "ui/paragraph.c", [("extra / (int64_t)words >= least", "extra >= 0")]),
                ("spaces keep one width", "ui/paragraph.c", [("add = cap_i + over / (int64_t)gaps + ((int64_t)gap_idx < over % (int64_t)gaps ? 1 : 0);", "add = cap_i; (void)over;")])):
            with self.subTest(fault=name):
                self.assertNotEqual(self.justified(self.with_fault(name, source, changes)), STROKES_DIFFER, "the fault passes")

    @unittest.skipUnless(ON_WINDOWS, "needs the fonts of Windows")
    def test_a_sign_hides_no_other_fault(self):
        """Half a pixel goes from any glyph of a line to any other one in each text that has a sign of two letters: from one sign to another too, and from a letter
        with a stroke, once in its width and once in its stroke as well. And each kind of pair is among them."""
        draw, moved, kinds, long = random.Random(12), set(), collections.Counter(), False

        def change(case, glyphs):
            text = case[2]
            whole = [range(len(text[:m].encode()), len(text[:m + len(sign)].encode())) for sign in (*LAM_ALEF, "\u0627\u0644\u0644\u0647", "\u0644\u0644\u0647") for m in range(len(text)) if text.startswith(sign, m)]
            wide = [n for n, (_at, _byte, advance, _stroke) in enumerate(glyphs) if advance > 64]
            kind = {n: "stroke" if glyphs[n][3] else "sign" if any(glyphs[n][1] in one for one in whole) else "other" for n in wide}
            pairs = collections.defaultdict(list)
            for a in wide:
                for b in wide:
                    if a != b and glyphs[a][0] == glyphs[b][0] and (not long or kind[a] == "stroke"):
                        pairs[kind[a], kind[b]].append((a, b))
            if not whole or not pairs:
                return glyphs
            which = min(sorted(pairs), key=lambda one: kinds[one])  # the kind that was seen least
            a, b = draw.choice(pairs[which])
            kinds[which] += 1
            moved.add(case)
            return [(at, byte, advance - 32 * (n == a) + 32 * (n == b), stroke - 32 * (long and n == a) + 32 * (long and n == b)) for n, (at, byte, advance, stroke) in enumerate(glyphs)]
        for long in (False, True):
            for turn in range(4):
                with self.subTest(stroke=long, turn=turn):
                    moved.clear()
                    seen = set(self.justified(change=change))  # fills moved
                    self.assertEqual(moved - seen, set())
                    self.assertGreaterEqual(len(moved), 15 if long else 21)  # fifteen of the texts have a stroke beside a sign
        self.assertGreater(min(kinds[a, b] for a in ("sign", "stroke", "other") for b in ("sign", "stroke", "other")), 3, kinds)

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
                ("a hamza always first", "ui/shape_joining.c", [("if (!*other && is_of_the_letter(cp))", "if (is_of_the_letter(cp))")]),
                ("no alaph", "ui/shape_joining.c", [("return cp == 0x0710u;", "return cp == 0u;")]),
                ("marks as typed", "ui/shape_joining.c", [("} else if (arabic) {", "} else if (arabic && end == i) {")]),
                ("many marks as typed", "ui/shape_joining.c", [("if (arabic && end - i > 30u) {", "if (arabic && end == i) {"), ("} else if (arabic) {", "} else if (arabic && end - i <= 30u) {")])):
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
                ("marks as typed", "ui/paragraph.c", [("if (any_marks) ok = order_marks(", "if (any_marks && !raw_count) ok = order_marks(")]),
                ("left to right", "ui/gpos.c", [("ctx.rtl = rtl;", "ctx.rtl = false;")]),
                ("nudge and anchor", "ui/gpos.c", [("ctx->work[pos].x_place = 0;", ""), ("ctx->work[pos].y_place = 0;", "")]),
                ("script lost", "ui/paragraph.c", [("sv.items[sv.count].script_tag = script_tag;", "sv.items[sv.count].script_tag = im_gsub_detect_script(cp_out);")])):
            with self.subTest(fault=name):
                font = "tahoma.ttf" if name == "script lost" else "segoeui.ttf"
                size, theirs = known[font]
                self.assertTrue(self.differences(words, self.shaped(FONTS / font, words, size, exe=self.with_fault(name, source, changes)), theirs), "the fault passes")


if __name__ == "__main__":
    unittest.main()
