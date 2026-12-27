"""What the tests of writing share: a program of the kit that says which glyphs a paragraph has and where they stand, DirectWrite's answer to the same
words, and fonts that are made from others."""
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap  # noqa: E402
import kit_objects  # noqa: E402
import private_desktop  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/test_joining.c"
ON_WINDOWS = os.name == "nt" or "microsoft" in platform.release().lower()
FONTS = Path(r"C:\Windows\Fonts") if os.name == "nt" else Path("/mnt/c/Windows/Fonts")


def win_path(path):
    return str(path) if os.name == "nt" else subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()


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


def first_face(collection, out):
    """The first font of a collection in a file of its own, or the font itself when it is one."""
    data = collection.read_bytes()
    if data[:4] != b"ttcf":
        return collection
    at = struct.unpack_from(">I", data, 12)[0]
    records = [struct.unpack_from(">4sIII", data, at + 12 + 16 * n) for n in range(struct.unpack_from(">H", data, at + 4)[0])]
    return font_of({tag.decode(): data[start:start + size] for tag, _sum, start, size in records}, out)


def font_with(font, out, **changes):
    """The font with other tables, or without one that is None."""
    return font_of({**tables(font), **changes}, out)


def font_of(found, out):
    """A font file of these tables."""
    kept = {name: data for name, data in sorted(found.items()) if data is not None}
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



class WritingTest(unittest.TestCase):
    also = ()  # objects that a fixture needs beside the kit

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
        return self.link(name.replace(" ", "_"), [*self.objects[:at], made, *self.objects[at + 1:], *self.also], fixture, *defines)

    def shaped(self, font, words, size, other=None, exe=None):
        """The glyphs of each word: glyph, place, height, byte, and whether the second font drew it. What shows nothing is 65535."""
        batch = self.folder / "words.txt"
        batch.write_text("\n".join(words) + "\n", encoding="utf-8", newline="\n")
        done = private_desktop.run([str(exe or self.exe), str(font), str(batch), str(size), *([str(other)] if other else [])], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout[-500:] + done.stderr[-2000:])
        lines = [[tuple(map(int, one.split(","))) for one in line.split(";")] for line in done.stdout.splitlines()]
        self.assertEqual(len(lines), len(words))
        return lines

    def directwrite(self, font, words, to_the_left=True):
        """The glyphs of DirectWrite for each word with the place of each: it draws a glyph that runs to the left from the pen, less the advance that
        the font says, whatever kerning did to the pen."""
        size, advance = widths(font)
        batch = self.folder / "dwrite.txt"
        batch.write_text("\n".join(words) + "\n", encoding="utf-8", newline="\n")
        script = self.folder / "dwrite_places.ps1"
        shutil.copyfile(ROOT / "tests/fixtures/dwrite_places.ps1", script)
        done = private_desktop.run(["powershell" if os.name == "nt" else "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win_path(script), "-FontPath", win_path(font),
                                    "-BatchPath", win_path(batch), "-EmSize", str(size), *(["-RightToLeft"] if to_the_left else [])], capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        lines = []
        for line in filter(None, map(str.strip, done.stdout.splitlines())):
            glyphs = [tuple(map(int, one.split(","))) for one in line.split(";")]
            pen, placed = sum(g[1] for g in glyphs) if to_the_left else 0, []
            for glyph, width, along, up in glyphs:
                placed.append((glyph, pen - advance(glyph) - along if to_the_left else pen + along, up))
                pen += -width if to_the_left else width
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
