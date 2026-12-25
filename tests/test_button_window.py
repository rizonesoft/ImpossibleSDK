"""The comparison of a button with real WinUI on pictures made here, where no window is needed."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from button_window import check_around, check_pixels, state_matrix  # noqa: E402

GROUND, BORDER, FILL = (32, 32, 32, 255), (210, 161, 67, 255), (120, 90, 40, 255)


def picture(bottom=BORDER, top=BORDER, side=300, high=96, second=FILL):
    """A button of 210 x 48 pixels, 140 x 32 at 150 %, in the middle of its frame, with a border of a pixel."""
    rows = []
    for y in range(high):
        for x in range(side):
            edge = min(x - 45, 254 - x, y - 24, 71 - y)
            rows.append(bytes(GROUND if edge < 0 else second if y in (25, 70) and edge == 1 else FILL if edge > 0 else bottom if y == 71 else top if y == 24 else BORDER))
    return b"".join(rows)


class ButtonBesideEnlargedWinUI(unittest.TestCase):
    spec = {"id": "one", "scale": 1.5, "frame": {"width": 200, "height": 64}, "properties": {"Width": 140, "Height": 32}}

    def test_the_outermost_pixel_is_whole_or_half_covered(self):
        check_around(self.spec, picture(), picture())
        for share in (0.4, 0.5, 0.6):
            colour = tuple(round(a + (b - a) * share) for a, b in zip(BORDER, GROUND))
            for side in ("bottom", "top"):
                with self.subTest(share=share, side=side):
                    check_around(self.spec, picture(**{side: colour}), picture())

    def test_a_border_that_begins_further_in_is_whole_in_the_next_pixel(self):
        quarter = tuple(round(b + (a - b) / 4) for a, b in zip(BORDER, GROUND))
        check_around(self.spec, picture(bottom=quarter, top=quarter, second=BORDER), picture())
        with self.assertRaisesRegex(AssertionError, "pixels around the content"):
            check_around(self.spec, picture(second=(67, 161, 210, 255)), picture())

    def test_a_border_that_is_not_there_or_has_another_colour_is_noticed(self):
        for name, colour in (("no border", GROUND), ("a quarter", (76, 64, 41, 255)), ("another colour", (67, 161, 210, 255))):
            for side in ("bottom", "top"):
                with self.subTest(name, side=side), self.assertRaisesRegex(AssertionError, "pixels around the content"):
                    check_around(self.spec, picture(**{side: colour}), picture())

    def test_a_level_too_much_is_noticed_wherever_it_is(self):
        real = bytearray(picture())
        at = (48 * 300 + 150) * 4
        real[at:at + 3] = bytes(c + 1 for c in real[at:at + 3])
        check_around(self.spec, bytes(real), picture())
        for x, y in ((150, 48), (150, 5), (52, 48)):  # the fill, the ground and the fill beside a border
            other = bytearray(picture())
            at = (y * 300 + x) * 4
            other[at] += 2
            with self.subTest(x=x, y=y), self.assertRaisesRegex(AssertionError, "1 pixels around the content"):
                check_around(self.spec, bytes(other), picture())

    def test_at_a_whole_scale_no_pixel_is_half_covered(self):
        spec = {**self.spec, "scale": 1, "frame": {"width": 300, "height": 96}, "properties": {"Width": 210, "Height": 48}}
        with self.assertRaisesRegex(AssertionError, "row 71"):
            check_around(spec, picture(bottom=(121, 96, 49, 255)), picture())

    def test_a_broken_corner_is_noticed(self):
        for x, y in ((45, 24), (47, 25), (254, 71)):
            real = bytearray(picture())
            at = (y * 300 + x) * 4
            real[at:at + 3] = b"\xff\xff\xff"
            with self.subTest(x=x, y=y), self.assertRaisesRegex(AssertionError, "a corner is broken"):
                check_around({**self.spec, "scale": 1, "frame": {"width": 300, "height": 96}, "properties": {"Width": 210, "Height": 48}},
                             bytes(real), picture())


class Matrix(unittest.TestCase):
    """What the `live` job compares: test_live_buttons takes the light and the dark frames, and
    test_live_first_four_controls_and_listview_selection_match_sdk those of a contrast theme."""
    cases = json.loads((Path(__file__).resolve().parents[1] / "reference/cases/buttons.json").read_text(encoding="utf-8"))["cases"]

    def test_28_cases_are_336_frames(self):
        frames = list(state_matrix({one["id"]: one for one in self.cases}))
        themes = [one["theme"] for one in frames]
        self.assertEqual((len(frames) // 12, len(themes) - themes.count("Contrast"), themes.count("Contrast")), (28, 224, 112))

    def test_a_missing_case_is_noticed(self):
        for gone in ("button-LongLabel", next(one["id"] for one in self.cases if one.get("state"))):
            with self.subTest(gone=gone), self.assertRaises(AssertionError):
                list(state_matrix({one["id"]: one for one in self.cases if one["id"] != gone}))


class ContentBesideWinUI(unittest.TestCase):
    """Three letters E at 200 %, 12 pixels wide and 20 high with strokes of 2 pixels, where WinUI's record says that its text is."""
    spec = {"id": "one", "scale": 2.0, "theme": "Dark", "flow_direction": "LeftToRight", "frame": {"width": 200, "height": 64},
            "properties": {"Width": 140, "Height": 32}}
    record = {"layout": {"Type": "Grid", "Name": "", "Rect": {}, "Children": [
        {"Type": "TextBlock", "Name": "", "Rect": {"X": 88, "Y": 24, "Width": 24, "Height": 16}, "Children": []}]}}

    @staticmethod
    def letters(keep=lambda letter, x, y: True, by=0):
        pixels = bytearray(bytes((32, 32, 32, 255)) * 400 * 128)
        for letter in range(3):
            for y in range(20):
                for x in range(12):
                    if (x < 2 or y < 2 or y > 17 or y in (9, 10)) and keep(letter, x, y):
                        at = ((54 + y) * 400 + 178 + letter * 16 + x + by) * 4
                        pixels[at:at + 3] = b"\xff\xff\xff"
        return bytes(pixels)

    def test_the_plate_of_a_contrast_theme_is_compared_where_it_stands(self):
        spec = {**self.spec, "theme": "Contrast"}

        def on_plate(by=0, wider=0):
            pixels = bytearray(self.letters(by=by))
            for y in range(36, 92):
                for x in range(100, 300):
                    if not (48 <= y < 80 and 176 - wider <= x < 224):
                        pixels[(y * 400 + x) * 4:(y * 400 + x) * 4 + 3] = b"\xe2\xe2\x8c"
            return bytes(pixels)
        check_pixels(spec, on_plate(), on_plate(), self.record)
        check_pixels(spec, on_plate(), on_plate(by=1), self.record)  # a letter a pixel to the side does not move the plate
        for wider in (4, -1):
            with self.subTest(wider=wider), self.assertRaises(AssertionError):
                check_pixels(spec, on_plate(), on_plate(wider=wider), self.record)

    def test_the_same_strokes_pass(self):
        check_pixels(self.spec, self.letters(), self.letters(), self.record)

    def test_a_stroke_that_is_not_there_is_noticed(self):
        for name, keep in (("the middle stroke of a letter", lambda letter, x, y: letter != 1 or y not in (9, 10) or x < 2),
                           ("a letter in the middle", lambda letter, x, y: letter != 1),
                           ("all but the outermost pixels", lambda letter, x, y: (letter, x, y) in ((0, 0, 0), (0, 0, 19), (2, 11, 0), (2, 11, 19)))):
            with self.subTest(name), self.assertRaisesRegex(AssertionError, "other strokes"):
                check_pixels(self.spec, self.letters(), self.letters(keep), self.record)


if __name__ == "__main__":
    unittest.main()
