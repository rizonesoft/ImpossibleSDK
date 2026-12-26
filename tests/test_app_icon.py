#!/usr/bin/env python3
"""The icon of a program's executable: tools/app_icon.py, and tools/app_build.py that puts it there."""
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import app_icon
import workers

ALL = (16, 20, 24, 32, 48, 64, 256)
MAIN = '#include <impossible/base.h>\nint im_main(void) { return im_print("here\\n") ? 0 : 1; }\n'
CMAKE = """cmake_minimum_required(VERSION 4.0)
project(Pair LANGUAGES C)
include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")
impossible_add_program(Plain CONSOLE TIER 0 SOURCES main.c)
impossible_add_program(renamed CONSOLE TIER 0 SOURCES main.c)
set_target_properties(renamed PROPERTIES OUTPUT_NAME_RELEASE Named)
impossible_add_program(Own CONSOLE TIER 0 SOURCES main.c)
target_sources(Own PRIVATE "$<$<CONFIG:Release>:${CMAKE_SOURCE_DIR}/own.rc>")
add_executable(Off main.c)
target_link_libraries(Off PRIVATE ImpossibleSDK)
target_link_options(Off PRIVATE -nostdlib -Wl,--entry=impossible_start -Wl,--subsystem,console -Wl,--gc-sections)
impossible_add_program(aid CONSOLE NOT_SHIPPED TIER 0 SOURCES main.c)
"""


def png(size, shade=0, way=0, cut=0, woven=0):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    def rows(wide, high):
        return (bytes([way]) + bytes([shade, size % 256, 90, 255]) * wide) * high
    # The seven passes of an interlaced picture whose side is a multiple of eight.
    picture = b"".join(rows(size // x, size // y) for x, y in ((8, 8), (8, 8), (4, 8), (4, 4), (2, 4), (2, 2), (1, 2))) if woven else rows(size, size)
    packed = zlib.compress(picture)
    return app_icon.PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, woven)) + chunk(b"IDAT", packed[:len(packed) - cut]) + chunk(b"IEND", b"")


def bitmap(size, planes=1, packed=0, tall=0, mask=True):
    header = struct.pack("<IiiHHIIiiII", 40, size, 2 * size + tall, planes, 32, packed, 0, 0, 0, 0, 0)
    return header + bytes(size * (size * 4 + (size + 31) // 32 * 4 * mask))


def few(size, used, colours=2, bits=8):
    """A PNG and a bitmap that name the colour `used` in the last pixel of each row, of `colours` that they have."""
    row = bytearray(size * bits // 8)
    row[-1] = used
    flat = struct.pack("<IiiHHIIiiII", 40, size, 2 * size, 1, bits, 0, 0, 0, 0, colours, 0) + bytes(4 * colours)
    flat += (bytes(row) + bytes(-len(row) % 4)) * size + bytes((size + 31) // 32 * 4 * size)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    shown = zlib.compress(b"".join(b"\2" + (bytes(row) if y == 0 else bytes(len(row))) for y in range(size)))  # each row as the one above it
    return app_icon.PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, bits, 3, 0, 0, 0)) + chunk(b"PLTE", bytes(3 * colours)) + chunk(b"IDAT", shown) + chunk(b"IEND", b""), flat


def ico(pictures):
    at, entries = 6 + 16 * len(pictures), b""
    for size, data in pictures.items():
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    return struct.pack("<HHH", 0, 1, len(pictures)) + entries + b"".join(pictures.values())


class Frames(unittest.TestCase):
    def test_a_whole_file_gives_each_picture_png_or_bitmap(self):
        pictures = {size: bitmap(size) if size < 64 else png(size) for size in ALL}
        self.assertEqual(app_icon.frames(ico(pictures), "it"), pictures)
        pictures |= {48: png(48, woven=1), 32: bitmap(32, mask=False)}  # as an interlaced export and Pillow's bitmaps are
        self.assertEqual(app_icon.frames(ico(pictures), "it"), pictures)

    def test_a_picture_of_few_colours_names_only_those_it_has(self):
        for bits in (1, 4, 8):
            for picture in few(48, 1, bits=bits):
                self.assertEqual(app_icon.frames(ico({s: picture if s == 48 else png(s) for s in ALL}), "it")[48], picture)
        for picture in (*few(48, 2), *few(48, 1, colours=1), *few(48, 3, bits=4), *few(48, 1, colours=1, bits=1)):
            with self.assertRaisesRegex(ValueError, "^it: the frame of 48: its .* names a colour that it does not have"):
                app_icon.frames(ico({s: picture if s == 48 else png(s) for s in ALL}), "it")

    def test_a_filtered_row_is_read_as_a_viewer_reads_it(self):
        # Each way to filter, over the same two rows of two pixels with one byte each.
        rows = [bytes([10, 30]), bytes([20, 60])]
        for way, second in ((0, (20, 60)), (1, (20, 40)), (2, (10, 30)), (3, (15, 35)), (4, (10, 30))):
            with self.subTest(way):
                self.assertEqual(app_icon._unfilter(b"\0" + rows[0] + bytes([way, *second]), 2, 1), rows)
        # The last way takes the nearest of left, up and corner: here up, left, corner and corner.
        self.assertEqual(app_icon._unfilter(bytes([0, 50, 52, 40, 24, 4, 10, 1, 1, 1]), 4, 1), [bytes([50, 52, 40, 24]), bytes([60, 61, 53, 41])])

    def test_each_size_that_is_needed_is_missed_by_name(self):
        for size in app_icon.NEEDED:
            with self.subTest(size), self.assertRaisesRegex(ValueError, f"^it has no frame of {size}: it needs 16, 24, 32, 48, 64, 256$"):
                app_icon.frames(ico({s: png(s) for s in ALL if s != size}), "it")

    def test_a_damaged_frame_is_refused_by_name(self):
        whole, flat = png(48), bitmap(48)
        flipped = bytearray(whole)
        flipped[len(whole) // 2] ^= 1
        short = app_icon.PNG + whole[8:33] + png(24)[33:]  # the header of 48 with the rows of 24
        for what, picture in (("cut", whole[:-20]), ("flipped", bytes(flipped)), ("short", short), ("other size", png(32)), ("no picture", b""),
                              ("flat cut", flat[:-1]), ("flat header", b"\x29" + flat[1:]), ("flat other", bitmap(32)), ("end of the stream", png(48, cut=4)),
                              ("filter", png(48, way=5)), ("planes", bitmap(48, planes=0)), ("packed", bitmap(48, packed=255)), ("odd", bitmap(48, tall=1)), ("text", b"no picture at all" * 9)):
            with self.subTest(what), self.assertRaisesRegex(ValueError, "^it: the frame of 48"):
                app_icon.frames(ico({s: picture if s == 48 else png(s) for s in ALL}), "it")

    def test_every_rule_for_the_chunks_of_a_png_is_held(self):
        def chunk(kind, body=b""):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        true, few_colours = png(48), few(48, 1)[0]
        parts = {name: [chunk(*part) for part in app_icon._chunks(whole)] for name, whole in (("true", true), ("few", few_colours))}
        (head, body, end), (head3, colours, body3, end3) = parts["true"], parts["few"]
        half = [chunk(b"IDAT", part) for part in (body[8:-4][:9], body[8:-4][9:])]
        good = ([head, chunk(b"tEXt", b"by"), *half, chunk(b"tIME"), end], [head, chunk(b"PLTE", bytes(3)), body, end, b"after it"],
                [head3, colours, chunk(b"tRNS", bytes(2)), body3, end3], [head, chunk(b"IDAT"), body, chunk(b"IDAT", b"rest"), end])
        bad = ([head, head, body, end], [head, chunk(b"ABCD"), body, end], [body, head, end], [head, end], [head, body], [head, body, chunk(b"IEND", b"x")],
               [head, half[0], chunk(b"tEXt"), half[1], end], [head, body, chunk(b"PLTE", bytes(3)), end], [head, chunk(b"PLTE", bytes(4)), body, end],
               [head, chunk(b"tRNS", bytes(6)), body, end], [head, chunk(b"ID T"), body, end], [head3, body3, end3], [head3, body3, colours, end3],
               [head3, colours, colours, body3, end3], [head3, chunk(b"tRNS", bytes(1)), colours, body3, end3], [head3, colours, chunk(b"tRNS", bytes(3)), body3, end3],
               [head3, chunk(b"PLTE", bytes(3 * 257)), body3, end3], [head3, colours, chunk(b"tRNS"), body3, end3])
        for chunks in good:
            with self.subTest([part[4:8] for part in chunks]):
                self.assertEqual(app_icon._png(app_icon.PNG + b"".join(chunks)), (48, 48))
        for chunks in bad:
            with self.subTest([part[4:8] for part in chunks]), self.assertRaisesRegex(ValueError, "^it: the frame of 48"):
                app_icon.frames(ico({s: app_icon.PNG + b"".join(chunks) if s == 48 else png(s) for s in ALL}), "it")

    def test_a_file_that_is_no_icon_or_is_cut_off_is_refused(self):
        whole = ico({s: png(s) for s in ALL})
        for what, data in (("empty", b""), ("png", png(256)), ("cursor", b"\0\0\2\0" + whole[4:]), ("directory", whole[:40]), ("last picture", whole[:-1]),
                           ("none", b"\0\0\1\0\0\0"), ("257", ico({s: png(s) for s in ALL})[:4] + b"\1\1" + bytes(16 * 257)),
                           ("twice the same picture", whole[:22 + 12] + whole[6 + 12:22] + whole[38:])):
            with self.subTest(what), self.assertRaisesRegex(ValueError, "^it"):
                app_icon.frames(data, "it")


class Resources(unittest.TestCase):
    def test_a_program_whose_resources_go_in_a_circle_is_refused(self):
        data = bytearray(1024)
        data[:2], data[0x3C] = b"MZ", 64
        struct.pack_into("<HHIIIH", data, 64 + 4, 0, 1, 0, 0, 0, 240)
        struct.pack_into("<II", data, 64 + 24 + 112 + 16, 0x1000, 512)
        struct.pack_into("<IIII", data, 64 + 24 + 240 + 8, 512, 0x1000, 512, 512)
        struct.pack_into("<HHII", data, 512 + 12, 0, 1, 14, 0x80000000)  # its icon group is the directory itself
        with self.assertRaisesRegex(ValueError, "damaged"):
            app_icon.in_program(bytes(data))


class Program(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.program, self.out = Path(temp.name, "a program"), Path(temp.name, "out")
        (self.program / "identity").mkdir(parents=True)
        self.usual, self.named, self.own = ({s: png(s, shade) for s in ALL} for shade in (10, 20, 30))
        (self.program / "identity/icon.ico").write_bytes(ico(self.usual))
        (self.program / "named.ico").write_bytes(ico(self.named))
        (self.program / "own.ico").write_bytes(ico(self.own))
        (self.program / "bad.ico").write_bytes(ico({s: png(s) for s in ALL if s != 64}))
        (self.program / "own.rc").write_text('7 ICON "own.ico"\n', encoding="utf-8")
        (self.program / "main.c").write_text(MAIN, encoding="utf-8")
        (self.program / "CMakeLists.txt").write_text(CMAKE, encoding="utf-8")
        entries = ",".join(f'{{"name": "{name}", "entry": "{entry}.exe", "tier": 0{more}}}' for name, entry, more in
                           (("Plain", "Plain", ', "icon": "identity/icon-256.png"'), ("Named", "named", ', "icon": "named.ico"'), ("Own", "Own", ', "icon": "bad.ico"'), ("Off", "Off", "")))
        (self.program / "app.json").write_text(f'{{"name": "Pair", "label": "Pair", "version": "1.0.0", "opens": [], "needs": [], "programs": [{entries}]}}', encoding="utf-8")

    def lay(self, name="plain"):
        folder = self.out / "generated/icons" / name
        self.out.mkdir(exist_ok=True)
        app_icon.lay(self.program, name, folder)
        return folder

    def test_each_program_has_the_icon_it_names_or_the_usual_one(self):
        self.assertEqual(app_icon.of(self.program), {"plain": ("Plain", "identity/icon.ico"), "named": ("Named", "named.ico"), "own": ("Own", "bad.ico"), "off": ("Off", "identity/icon.ico")})
        (self.program / "identity/icon.ico").unlink()
        self.assertEqual(sorted(app_icon.of(self.program)), ["named", "own"])

    def test_an_icon_that_lacks_a_frame_or_is_not_there_is_refused_by_name(self):
        with self.assertRaisesRegex(ValueError, "^Own: bad.ico has no frame of 64: .*[.] Put an .ico with 16, 24, 32, 48, 64, 256 pixels there"):
            self.lay("own")
        (self.program / "bad.ico").unlink()
        with self.assertRaisesRegex(ValueError, "^Own: bad.ico cannot be read"):
            self.lay("own")

    def test_a_write_that_breaks_off_leaves_the_old_file_and_nothing_else(self):
        folder = self.lay()
        before = {path.name: path.read_bytes() for path in folder.iterdir()}
        (self.program / "identity/icon.ico").write_bytes(ico({s: png(s, way=1) for s in ALL}))
        with mock.patch("os.replace", side_effect=PermissionError(13, "in use")), self.assertRaises(PermissionError):
            self.lay()
        self.assertEqual({path.name: path.read_bytes() for path in folder.iterdir()}, before)

    def test_an_icon_that_did_not_change_is_judged_again_and_not_written_again(self):
        files = sorted(self.lay().iterdir())
        before = [path.stat().st_mtime_ns for path in files]
        self.lay()
        self.assertEqual(([path.name for path in files], [path.stat().st_mtime_ns for path in files]), (["app.rc", "icon.ico"], before))

        with mock.patch.object(app_icon, "frames", side_effect=ValueError("a newer rule")), self.assertRaisesRegex(ValueError, "a newer rule"):
            self.lay()

    def test_a_script_that_was_cut_off_is_written_again(self):
        script = self.lay() / "app.rc"
        whole = script.read_bytes()
        script.write_bytes(b"")
        self.lay()
        self.assertEqual(script.read_bytes(), whole)

    @unittest.skipIf(os.name == "nt", "a link needs a right of its own on Windows")
    def test_nothing_is_written_through_a_link(self):
        folder, other = self.lay(), Path(self.program.parent, "other")
        other.write_bytes(b"mine")
        (folder / "app.rc").unlink()
        (folder / "app.rc").symlink_to(other)
        with self.assertRaisesRegex(ValueError, "app.rc is a link"):
            self.lay()
        self.assertEqual(other.read_bytes(), b"mine")
        folder.rename(self.program.parent / "elsewhere")
        folder.symlink_to(self.program.parent / "elsewhere")
        with self.assertRaisesRegex(ValueError, "is a link"):
            self.lay()

    def test_a_built_program_shows_its_icon_and_the_others_stay_as_they_are(self):
        import bootstrap
        for part in bootstrap.components() + bootstrap.sources():
            if not bootstrap.home(part).is_dir():
                self.skipTest(f"needs bootstrapped {part['name']}")
        with_icons = self.build()
        self.assertEqual([app_icon.in_program(with_icons[name]) for name in ("Plain", "Named", "Own", "Off", "aid")], [self.usual, self.named, self.own, self.usual, {}])
        self.assertNotIn(str(self.program.parent).encode(), with_icons["Plain"])
        (self.program / "identity/icon.ico").unlink()
        (self.program / "app.json").write_text((self.program / "app.json").read_text(encoding="utf-8").replace(', "icon": "named.ico"', ""), encoding="utf-8")
        without = self.build()
        self.assertEqual([app_icon.in_program(without[name]) for name in ("Plain", "Named", "Off")], [{}, {}, {}])
        self.assertEqual([without[name] == with_icons[name] for name in ("Own", "aid", "Plain")], [True, True, False])
        self.assertEqual(without["Plain"], without["aid"])  # the same source without an icon, in app.json and not
        (self.program / "identity/icon.ico").write_bytes(ico({s: png(s) for s in ALL if s != 16}))
        self.assertIn("error: Plain: identity/icon.ico has no frame of 16", self.build(1))
        # Another icon in the same folder, after one that was refused: the next build has it.
        (self.program / "identity/icon.ico").write_bytes(ico({s: png(s, way=2) for s in ALL}))
        self.assertEqual(app_icon.in_program(self.build()["Plain"]), app_icon.frames((self.program / "identity/icon.ico").read_bytes(), "new"))

    def build(self, code=0):
        command, timeout = workers.limited([sys.executable, str(ROOT / "tools/app_build.py"), str(self.program), "--any-sdk", "--no-test", "--out", str(self.out)], 1800)
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            said = process.communicate(timeout=timeout)[0]
        finally:
            workers.end(process)
        self.assertEqual(process.returncode, code, said[-3000:])
        if code:
            return said
        return {name: (self.out / f"{name}.exe").read_bytes() for name in ("Plain", "Named", "Own", "Off", "aid")}


if __name__ == "__main__":
    unittest.main()
