#!/usr/bin/env python3
"""The icon of a program's executable: tools/app_icon.py, and tools/app_build.py that puts it there."""
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import app_build
import app_icon
import workers

ALL = (16, 20, 24, 32, 48, 64, 256)
MAIN = '#include <impossible/base.h>\nint im_main(void) { return im_print("here\\n") ? 0 : 1; }\n'
CMAKE = """cmake_minimum_required(VERSION 4.0)
project(Pair LANGUAGES C)
include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")
impossible_add_program(Plain CONSOLE TIER 0 SOURCES main.c)
impossible_add_program(Named CONSOLE TIER 0 SOURCES main.c)
impossible_add_program(Own CONSOLE TIER 0 SOURCES main.c own.rc)
impossible_add_program(aid CONSOLE NOT_SHIPPED TIER 0 SOURCES main.c)
"""


def png(size, shade=0):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    row = b"\0" + bytes([shade, size % 256, 90, 255]) * size
    return app_icon.PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(row * size)) + chunk(b"IEND", b"")


def bitmap(size):
    return struct.pack("<IiiHHIIiiII", 40, size, 2 * size, 1, 32, 0, 0, 0, 0, 0, 0) + bytes(size * (size * 4 + (size + 31) // 32 * 4))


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
                              ("flat cut", flat[:-1]), ("flat header", b"\x29" + flat[1:]), ("flat other", bitmap(32)), ("text", b"no picture at all" * 9)):
            with self.subTest(what), self.assertRaisesRegex(ValueError, "^it: the frame of 48"):
                app_icon.frames(ico({s: picture if s == 48 else png(s) for s in ALL}), "it")

    def test_a_file_that_is_no_icon_or_is_cut_off_is_refused(self):
        whole = ico({s: png(s) for s in ALL})
        for what, data in (("empty", b""), ("png", png(256)), ("cursor", b"\0\0\2\0" + whole[4:]), ("directory", whole[:40]), ("last picture", whole[:-1])):
            with self.subTest(what), self.assertRaisesRegex(ValueError, "^it"):
                app_icon.frames(data, "it")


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
        (self.program / "own.rc").write_text('7 ICON "own.ico"\n', encoding="utf-8")
        (self.program / "main.c").write_text(MAIN, encoding="utf-8")
        (self.program / "CMakeLists.txt").write_text(CMAKE, encoding="utf-8")
        entries = ",".join(f'{{"name": "{name}", "entry": "{name}.exe", "tier": 0{more}}}' for name, more in
                           (("Plain", ', "icon": "identity/icon-256.png"'), ("Named", ', "icon": "named.ico"'), ("Own", "")))
        (self.program / "app.json").write_text(f'{{"name": "Pair", "label": "Pair", "version": "1.0.0", "opens": [], "needs": [], "programs": [{entries}]}}', encoding="utf-8")

    def test_an_icon_that_lacks_a_frame_or_is_not_there_stops_the_build_before_it_starts(self):
        (self.program / "named.ico").write_bytes(ico({s: png(s) for s in ALL if s != 64}))
        with self.assertRaisesRegex(SystemExit, "^error: Named: named.ico has no frame of 64"):
            app_build.give_icons(self.program, self.out)
        (self.program / "named.ico").unlink()
        with self.assertRaisesRegex(SystemExit, "^error: Named: named.ico cannot be read"):
            app_build.give_icons(self.program, self.out)

    def test_a_program_without_an_icon_or_without_app_json_gets_none(self):
        shutil.rmtree(self.program / "identity")
        self.assertEqual(app_build.give_icons(self.program, self.out), ["Named"])
        (self.program / "app.json").unlink()
        self.assertEqual(app_build.give_icons(self.program, self.out), [])

    def test_an_icon_that_did_not_change_is_not_written_again(self):
        self.assertEqual(app_build.give_icons(self.program, self.out), ["Plain", "Named", "Own"])
        files = sorted((self.out / "generated/icons").rglob("*.*"))
        before = [path.stat().st_mtime_ns for path in files]
        app_build.give_icons(self.program, self.out)
        self.assertEqual((len(files), [path.stat().st_mtime_ns for path in files]), (6, before))

    def test_a_built_program_shows_its_icon_and_the_others_stay_as_they_are(self):
        import bootstrap
        for part in bootstrap.components() + bootstrap.sources():
            if not bootstrap.home(part).is_dir():
                self.skipTest(f"needs bootstrapped {part['name']}")
        with_icons = self.build()
        self.assertEqual([app_icon.in_program(with_icons[name]) for name in ("Plain", "Named", "Own", "aid")], [self.usual, self.named, self.own, {}])
        self.assertNotIn(str(self.program.parent).encode(), with_icons["Plain"])
        (self.program / "identity/icon.ico").unlink()
        (self.program / "app.json").write_text((self.program / "app.json").read_text(encoding="utf-8").replace(', "icon": "named.ico"', ""), encoding="utf-8")
        without = self.build()
        self.assertEqual([app_icon.in_program(without[name]) for name in ("Plain", "Named")], [{}, {}])
        self.assertEqual([without[name] == with_icons[name] for name in ("Own", "aid", "Plain")], [True, True, False])

    def build(self):
        command, timeout = workers.limited([sys.executable, "-B", str(ROOT / "tools/app_build.py"), str(self.program), "--any-sdk", "--no-test", "--out", str(self.out)], 1800)
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            said = process.communicate(timeout=timeout)[0]
        finally:
            workers.end(process)
        self.assertEqual(process.returncode, 0, said[-3000:])
        return {name: (self.out / f"{name}.exe").read_bytes() for name in ("Plain", "Named", "Own", "aid")}


if __name__ == "__main__":
    unittest.main()
