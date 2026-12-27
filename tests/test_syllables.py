"""D01 T02 section 13: the scripts that are written in syllables, against DirectWrite with the fonts of Windows, and their order in a font without tables."""
import collections
import re
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from writing_lab import FONTS, ON_WINDOWS, ROOT, WritingTest, characters, cmap_of, first_face, font_with, widths  # noqa: E402

WORDS = ROOT / "tests/fixtures/syllable_words.txt"
SHAPERS = ("ui/shape_script.c", "ui/shape_indic.c", "ui/shape_seasian.c", "ui/shape_universal.c")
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
    def compare(self, font, words, exe=None):
        """The words whose glyphs, or their places, are not those of DirectWrite."""
        left = unicodedata.bidirectional(words[0][0]) == "R"
        font = first_face(font, self.folder / f"{font.stem}.ttf")
        size, theirs = self.directwrite(font, words, left)
        found = characters(font)
        hidden = {0, 1, 2, 3, 65535} | {found[ord(char)] for char in UNSEEN if ord(char) in found}
        ours = self.shaped(font, words, f"{size}{'' if left else 'L'}", exe=exe)
        return self.differences(words, *([[g for g in glyphs if g[0] not in hidden] for glyphs in side] for side in (ours, theirs)))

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


if __name__ == "__main__":
    unittest.main()
