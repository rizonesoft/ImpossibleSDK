"""The info badge against the pinned WinUI template, and its behaviour without a window."""
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/winui"), str(ROOT / "tools"), str(ROOT / "tests")]
import badge_window
import templates


class BadgeTemplate(unittest.TestCase):
    def test_pinned_badge(self):
        checkout = Path(os.environ.get("IMPOSSIBLE_WINUI", Path.home() / ".cache/impossible-sdk/winui"))
        compiler = templates.compile_checkout(checkout)
        style = next(t for t in compiler.templates if t["enum_id"] == "IM_TEMPLATE_INFO_BADGE")
        elements = compiler.elements[style["elem_start"]:style["elem_start"] + style["elem_count"]]
        self.assertEqual([e["name"] for e in elements], ["RootGrid", "ValueTextBlock", "IconPresenter", None])
        groups = compiler.groups[style["group_start"]:style["group_start"] + style["group_count"]]
        self.assertEqual([g["name"] for g in groups], ["DisplayKindStates"])
        states = compiler.states[groups[0]["state_start"]:groups[0]["state_start"] + groups[0]["state_count"]]
        self.assertEqual([s["name"] for s in states], ["Dot", "Icon", "FontIcon", "Value"])
        for filename, data in templates.emit(compiler).items():
            self.assertEqual((ROOT / "ui" / filename).read_text(encoding="utf-8"), data)

    def test_reject_unknown_property(self):
        xaml = '<Style TargetType="controls:InfoBadge"><Setter Property="Bogus" Value="0"/></Style>'
        root = templates.parse_xaml(xaml, "badge.xaml")
        with self.assertRaisesRegex(templates.TemplateError, "unknown property"):
            templates.Compiler().compile_style(root)

    def test_a_style_with_an_icon_source_is_read_and_not_compiled(self):
        xaml = ('<Style xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" '
                'xmlns:controls="using:Microsoft.UI.Xaml.Controls" TargetType="controls:InfoBadge"><Setter Property="IconSource"><Setter.Value>'
                '<controls:{} /></Setter.Value></Setter></Style>')
        root = templates.parse_xaml(xaml.format('SymbolIconSource Symbol="Accept"'), "badge.xaml")
        with self.assertRaises(templates.TemplateError):
            templates.Compiler().compile_style(root)
        with self.assertRaisesRegex(templates.TemplateError, "unsupported element namespace"):
            templates.parse_xaml(xaml.format("OtherSource"), "badge.xaml")


class BadgeBehaviour(unittest.TestCase):
    def test_badge(self):
        import private_desktop

        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc)
        sources = json.loads((ROOT / "ui/sources.json").read_text(encoding="utf-8"))["portable"]
        unicode_dir = ROOT / "parts/unicode"
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / ("badge.exe" if os.name == "nt" else "badge")
            command = [cc, "-std=c23", "-I", str(ROOT), "-I", str(ROOT / "ui"), "-I", str(unicode_dir),
                       *(str(ROOT / "ui" / path) for path in sources),
                       str(unicode_dir / "unicode.c"), str(unicode_dir / "unicode_data.c"),
                       str(ROOT / "samples/gallery/info_badge.c"), str(ROOT / "tests/fixtures/info_badge.c"), "-o", str(exe)]
            for cmd in (command, [str(exe), str(ROOT / "fonts/selawk.ttf")]):
                result = private_desktop.run(cmd, capture_output=True, text=True, timeout=300)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)



class BadgeContrastCompare(unittest.TestCase):
    @staticmethod
    def _buf(w, h, bg=(32, 32, 32)):
        return bytearray([bg[2], bg[1], bg[0], 255] * (w * h))

    @staticmethod
    def _put(buf, w, x, y, rgb):
        i = 4 * (y * w + x)
        buf[i:i + 4] = bytes([rgb[2], rgb[1], rgb[0], 255])

    @staticmethod
    def _dump(bounds_dip, content_dip):
        vals = [round(v * 65536) for v in (*bounds_dip, *content_dip)]
        return struct.pack("<8i", *vals) + bytes(badge_window.DUMP - 32)

    def _fill_dot(self, buf, w, ox, oy, rows):
        for dy, row in enumerate(rows):
            for dx, v in enumerate(row):
                if v != 0x20:
                    self._put(buf, w, ox + dx, oy + dy, (v, v, v))

    def test_contrast_dot_matches_without_outer_corner_aa_and_catches_faults(self):
        # 6x6 dot (150% scale) modeled directly on WinUI vs SDK captures.
        w, h = 24, 24
        win_rows = [
            [0x20, 0x20, 0xE7, 0xE7, 0x20, 0x20],
            [0x20, 0xFF, 0xFF, 0xFF, 0xFF, 0x20],
            [0xE7, 0xFF, 0xFF, 0xFF, 0xFF, 0xE7],
            [0xE7, 0xFF, 0xFF, 0xFF, 0xFF, 0xE7],
            [0x20, 0xFF, 0xFF, 0xFF, 0xFF, 0x20],
            [0x20, 0x20, 0xE7, 0xE7, 0x20, 0x20],
        ]
        sdk_rows = [
            [0x25, 0x97, 0xE8, 0xE8, 0x97, 0x25],
            [0x97, 0xFF, 0xFF, 0xFF, 0xFF, 0x97],
            [0xE8, 0xFF, 0xFF, 0xFF, 0xFF, 0xE8],
            [0xE8, 0xFF, 0xFF, 0xFF, 0xFF, 0xE8],
            [0x97, 0xFF, 0xFF, 0xFF, 0xFF, 0x97],
            [0x25, 0x97, 0xE8, 0xE8, 0x97, 0x25],
        ]
        win, sdk = self._buf(w, h), self._buf(w, h)
        self._fill_dot(win, w, 6, 6, win_rows)
        self._fill_dot(sdk, w, 6, 6, sdk_rows)
        spec = {"id": "dot-150", "control": "InfoBadge", "theme": "Contrast", "scale": 1.5, "state": "Dot", "properties": {}}
        dump = self._dump((4, 4, 8, 8), (0, 0, 0, 0))
        badge_window.check_frame(spec, bytes(win), bytes(sdk), w, h, dump)

        # Negative control 1: shifted dot fails spread check.
        shifted = self._buf(w, h)
        self._fill_dot(shifted, w, 8, 6, sdk_rows)
        with self.assertRaises(AssertionError):
            badge_window.check_frame(spec, bytes(win), bytes(shifted), w, h, dump)

        # Negative control 2: wrong core color fails core_mean check.
        bad_core = self._buf(w, h)
        self._fill_dot(bad_core, w, 6, 6, sdk_rows)
        self._put(bad_core, w, 8, 8, (180, 180, 180))
        self._put(bad_core, w, 9, 8, (180, 180, 180))
        with self.assertRaisesRegex(AssertionError, "dot core"):
            badge_window.check_frame(spec, bytes(win), bytes(bad_core), w, h, dump)

        # Negative control 3: solid square corners (> 0.8 * contrast) are NOT excluded.
        square = self._buf(w, h)
        self._fill_dot(square, w, 6, 6, sdk_rows)
        for cx, cy in ((6, 6), (11, 6), (6, 11), (11, 11)):
            self._put(square, w, cx, cy, (255, 255, 255))
        with self.assertRaises(AssertionError):
            badge_window.check_frame(spec, bytes(win), bytes(square), w, h, dump)

        # Negative control 4: bright 6x6 outer corners (RGB 200 on RGB 32) fail dot corners limit 20.
        bright_corners = self._buf(w, h)
        self._fill_dot(bright_corners, w, 6, 6, sdk_rows)
        for cx, cy in ((6, 6), (11, 6), (6, 11), (11, 11)):
            self._put(bright_corners, w, cx, cy, (200, 200, 200))
        with self.assertRaisesRegex(AssertionError, "dot corners"):
            badge_window.check_frame(spec, bytes(win), bytes(bright_corners), w, h, dump)

        # 8x8 dot (200% scale) also passes.
        w8_rows = [
            [0x20, 0x20, 0xEE, 0xE7, 0xE7, 0xEE, 0x20, 0x20],
            [0x20, 0xEE, 0xFF, 0xFF, 0xFF, 0xFF, 0xEE, 0x20],
            [0xEE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xEE],
            [0xE7, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xE7],
            [0xE7, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xE7],
            [0xEE, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xEE],
            [0x20, 0xEE, 0xFF, 0xFF, 0xFF, 0xFF, 0xEE, 0x20],
            [0x20, 0x20, 0xEE, 0xE7, 0xE7, 0xEE, 0x20, 0x20],
        ]
        s8_rows = [
            [0x38, 0xB1, 0xE8, 0xE8, 0xE8, 0xE8, 0xB1, 0x38],
            [0xB1, 0xEE, 0xFF, 0xFF, 0xFF, 0xFF, 0xEE, 0xB1],
            [0xE8, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xE8],
            [0xE8, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xE8],
            [0xE8, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xE8],
            [0xE8, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xE8],
            [0xB1, 0xEE, 0xFF, 0xFF, 0xFF, 0xFF, 0xEE, 0xB1],
            [0x38, 0xB1, 0xE8, 0xE8, 0xE8, 0xE8, 0xB1, 0x38],
        ]
        win8, sdk8 = self._buf(w, h), self._buf(w, h)
        self._fill_dot(win8, w, 6, 6, w8_rows)
        self._fill_dot(sdk8, w, 6, 6, s8_rows)
        spec8 = {"id": "dot-200", "control": "InfoBadge", "theme": "Contrast", "scale": 2.0, "state": "Dot", "properties": {}}
        badge_window.check_frame(spec8, bytes(win8), bytes(sdk8), w, h, self._dump((3, 3, 7, 7), (0, 0, 0, 0)))

    def test_contrast_plate_checks_outer_pill_plate_and_ink(self):
        w, h = 64, 64
        bg, pill, fg = (32, 32, 32), (255, 255, 255), (255, 255, 255)
        def make_value_badge(top_cap=True, has_plate=True, has_ink=True, pill_col=pill):
            buf = self._buf(w, h, bg)
            for y in range(10, 58):
                for x in range(10, 58):
                    if not top_cap and y < 12 and 24 <= x < 44:
                        continue
                    dx, dy = x - 33.5, y - 33.5
                    if dx * dx + dy * dy <= 23.5 * 23.5:
                        self._put(buf, w, x, y, pill_col)
            if has_plate:
                for y in range(12, 54):
                    for x in range(25, 43):
                        self._put(buf, w, x, y, bg)
            if has_ink:
                for y in range(20, 44):
                    for x in range(30, 38):
                        self._put(buf, w, x, y, fg)
            return buf

        spec = {"id": "val-300", "control": "InfoBadge", "theme": "Contrast", "scale": 3.0, "state": "Value", "properties": {"Value": 7}}
        dump = self._dump((10 / 3, 10 / 3, 58 / 3, 58 / 3), (15 / 3, 0, 33 / 3, 42 / 3))
        good = make_value_badge()
        badge_window.check_frame(spec, bytes(good), bytes(good), w, h, dump)

        # Negative controls: erased top cap (y=10..11), missing plate, missing ink, wrong pill color.
        with self.assertRaisesRegex(AssertionError, "ink SDK"):
            badge_window.check_frame(spec, bytes(good), bytes(make_value_badge(top_cap=False)), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "no contrast plate"):
            badge_window.check_frame(spec, bytes(good), bytes(make_value_badge(has_plate=False)), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "no ink on contrast plate"):
            badge_window.check_frame(spec, bytes(good), bytes(make_value_badge(has_ink=False)), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "pill outside plate"):
            badge_window.check_frame(spec, bytes(good), bytes(make_value_badge(pill_col=(180, 180, 180))), w, h, dump)

        # Negative control 5: discolored plate background (RGB 100 except 1 pixel of RGB 32 inside inner) is caught.
        discolored = bytearray(good)
        kept_one = False
        for y in range(13, 53):
            for x in range(26, 42):
                i = 4 * (y * w + x)
                if discolored[i] == 32 and discolored[i + 1] == 32 and discolored[i + 2] == 32:
                    if not kept_one:
                        kept_one = True
                    else:
                        self._put(discolored, w, x, y, (100, 100, 100))
        with self.assertRaisesRegex(AssertionError, "plate ground"):
            badge_window.check_frame(spec, bytes(good), bytes(discolored), w, h, dump)

    def test_contrast_foreign_symbol_rejects_tiny_corner_pixel(self):
        w, h = 96, 56
        bg, pill, fg = (32, 32, 32), (240, 240, 240), (240, 240, 240)
        def make_sym_badge(single_corner=False, plate_col=bg, ink_col=fg, dense=False):
            buf = self._buf(w, h, bg)
            for y in range(20, 36):
                for x in range(40, 56):
                    dx, dy = x - 47.5, y - 27.5
                    if dx * dx + dy * dy <= 7.5 * 7.5:
                        self._put(buf, w, x, y, pill)
            for y in range(24, 32):
                for x in range(44, 52):
                    self._put(buf, w, x, y, bg if (plate_col != bg and x == 44 and y == 24) else plate_col)
            if single_corner:
                self._put(buf, w, 44, 24, ink_col)
            elif dense:
                # >50% filled centered symbol (42 of 64 pixels) must NOT invert ground/ink.
                for y in range(25, 31):
                    for x in range(44, 51):
                        self._put(buf, w, x, y, ink_col)
            else:
                for y in range(26, 30):
                    for x in range(46, 50):
                        self._put(buf, w, x, y, ink_col)
            return buf

        spec = {"id": "sym-100", "control": "InfoBadge", "theme": "Contrast", "scale": 1.0,
                "style": "SuccessIconInfoBadgeStyle", "state": "Icon", "properties": {}}
        dump = self._dump((40, 20, 56, 36), (4, 4, 12, 12))
        good = make_sym_badge()
        badge_window.check_frame(spec, bytes(good), bytes(good), w, h, dump)
        badge_window.check_frame(spec, bytes(good), bytes(make_sym_badge(dense=True)), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "foreign symbol ink"):
            badge_window.check_frame(spec, bytes(good), bytes(make_sym_badge(single_corner=True)), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "plate ground"):
            badge_window.check_frame(spec, bytes(good), bytes(make_sym_badge(plate_col=(100, 100, 100))), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "off ground-to-ink|ink hue"):
            badge_window.check_frame(spec, bytes(good), bytes(make_sym_badge(ink_col=(255, 32, 32))), w, h, dump)
        # Round 2 negative control 1: off-axis discolored plate background (56, 8, 8).
        off_axis_bg = make_sym_badge(plate_col=(56, 8, 8))
        for y in range(24, 32):
            for x in range(44, 52):
                if not (26 <= x < 30 or (46 <= x < 50 and 26 <= y < 30)):
                    self._put(off_axis_bg, w, x, y, (56, 8, 8))
        with self.assertRaisesRegex(AssertionError, "off ground-to-ink"):
            badge_window.check_frame(spec, bytes(good), bytes(off_axis_bg), w, h, dump)
        # Round 2 negative control 2: mid-tone flooded plate (180, 180, 180) keeping only top row y=24 as ground.
        mid_flood = make_sym_badge()
        for y in range(25, 32):
            for x in range(44, 52):
                if not (46 <= x < 50 and 26 <= y < 30):
                    self._put(mid_flood, w, x, y, (180, 180, 180))
        with self.assertRaisesRegex(AssertionError, "mid-tone|floods|inset on"):
            badge_window.check_frame(spec, bytes(good), bytes(mid_flood), w, h, dump)
        # Round 2 negative control 3: missing WinUI reference symbol (blank 8x8 inner plate).
        blank_win = bytearray(good)
        for y in range(24, 32):
            for x in range(44, 52):
                self._put(blank_win, w, x, y, bg)
        with self.assertRaisesRegex(AssertionError, "WinUI reference symbol"):
            badge_window.check_frame(spec, bytes(blank_win), bytes(good), w, h, dump)
        # Round 3 negative control 1: equal-frequency tie (24 ground, 24 mid-tone, 16 ink) must deterministically fail.
        tied = make_sym_badge()
        changed = 0
        for y in range(25, 32):
            for x in range(44, 52):
                if (x, y) in ((44, 31), (51, 31), (44, 25), (51, 25)):
                    continue
                if not (46 <= x < 50 and 26 <= y < 30) and changed < 24:
                    self._put(tied, w, x, y, (180, 180, 180))
                    changed += 1
        with self.assertRaisesRegex(AssertionError, "mid-tone"):
            badge_window.check_frame(spec, bytes(good), bytes(tied), w, h, dump)
        # Round 3 negative control 2: inset 6x6 plate (perimeter replaced with pill color) must fail.
        inset = make_sym_badge()
        for y in range(24, 32):
            for x in range(44, 52):
                if x in (44, 51) or y in (24, 31):
                    self._put(inset, w, x, y, pill)
        with self.assertRaisesRegex(AssertionError, "inset on"):
            badge_window.check_frame(spec, bytes(good), bytes(inset), w, h, dump)
        # Round 3 negative control 3: tinted SDK ink (240, 128, 128) against reference (240, 240, 240) must fail.
        tinted = make_sym_badge(ink_col=(240, 128, 128))
        with self.assertRaisesRegex(AssertionError, "off ground-to-ink|ink hue"):
            badge_window.check_frame(spec, bytes(good), bytes(tinted), w, h, dump)

    def test_contrast_letter_300_narrow_plate_without_empty_window(self):
        # 300% FontIcon ("!") badge: 3 DIP wide = 9 px plate == _unlike's 3-DIP window (side = 9).
        w, h = 288, 168
        bg, pill, fg = (32, 32, 32), (240, 240, 240), (220, 220, 220)
        def make_letter_badge(has_ink=True, ink_dy=0):
            buf = self._buf(w, h, bg)
            # 16 DIP pill at (40, 20)..(56, 36) -> px (120, 60)..(168, 108)
            for y in range(60, 108):
                for x in range(120, 168):
                    dx, dy = x - 143.5, y - 83.5
                    if dx * dx + dy * dy <= 23.5 * 23.5:
                        self._put(buf, w, x, y, pill)
            # 3x14 DIP content plate at (47, 20)..(50, 34) -> px (141, 60)..(150, 102)
            for y in range(60, 102):
                for x in range(141, 150):
                    self._put(buf, w, x, y, bg)
            if has_ink:
                for y in range(70 + ink_dy, 96 + ink_dy):
                    for x in range(144, 147):
                        self._put(buf, w, x, y, fg)
            return buf

        spec = {"id": "letter-300", "control": "InfoBadge", "theme": "Contrast", "scale": 3.0,
                "state": "FontIcon", "properties": {"GlyphSource": "!"}}
        dump = self._dump((40, 20, 56, 36), (7, 0, 10, 14))
        good = make_letter_badge()
        badge_window.check_frame(spec, bytes(good), bytes(good), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "no ink on contrast plate"):
            badge_window.check_frame(spec, bytes(good), bytes(make_letter_badge(has_ink=False)), w, h, dump)
        with self.assertRaisesRegex(AssertionError, "plate ink box differs"):
            badge_window.check_frame(spec, bytes(good), bytes(make_letter_badge(ink_dy=5)), w, h, dump)


if __name__ == "__main__":
    unittest.main()
