"""ui/scroller.c against the formulas of WinUI's ScrollPresenter and ScrollView, worked out here once more in floating point."""
import json
import math
import os
import pathlib
import random
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
ONE = 65536
AUTO = -2**31
UP, DOWN, LEFT, RIGHT, PAGE_UP, PAGE_DOWN, HOME, END = range(8)
DECAY = -math.log(0.0005)


def fixed(value):
    return AUTO if value is None else round(value * ONE)


def clamp(value, low, high):
    return max(low, min(high, value))


class View:
    """One of the two views of a driver."""

    def __init__(self, pipe, number=0):
        self.pipe, self.number = pipe, number
        self.say("init")

    def say(self, word, *numbers):
        self.pipe.stdin.write(" ".join(map(str, (word, self.number, *map(int, numbers)))) + "\n")
        self.pipe.stdin.flush()
        r, x, y, zoom, most_x, most_y, busy = map(int, self.pipe.stdout.readline().split())
        self.x, self.y, self.zoom, self.most_x, self.most_y = (v / ONE for v in (x, y, zoom, most_x, most_y))
        self.busy = bool(busy)
        return r

    def size(self, vw, vh, w, h):
        return self.say("size", *map(fixed, (vw, vh, w, h)))

    def to(self, x, y, animate=False, now=0):
        return self.say("to", fixed(x), fixed(y), animate, now)

    def view(self, left, top, right, bottom, rx=None, ry=None, ox=0, oy=0, animate=False, snap=True, now=0):
        return self.say("view", *map(fixed, (left, top, right, bottom, rx, ry, ox, oy)), animate, snap, now)


class Scroller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = pathlib.Path(folder.name) / ("driver.exe" if os.name == "nt" else "driver")
        done = subprocess.run([cc, "-std=c11", "-I", ROOT, "-I", ROOT / "ui", ROOT / "tests/fixtures/scroller_driver.c",
                               "-I", ROOT / "parts/unicode",
                               *sorted({ROOT / "ui" / name for name in json.loads((ROOT / "ui/sources.json").read_text(encoding="utf-8"))["portable"]}),
                               ROOT / "parts/unicode/unicode.c", ROOT / "parts/unicode/unicode_data.c", "-o", cls.exe],
                              capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    def setUp(self):
        self.pipe = subprocess.Popen([self.exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.pipe.stdout.close)
        self.addCleanup(self.pipe.wait, 10)
        self.addCleanup(self.pipe.stdin.close)
        self.outer, self.one = View(self.pipe, 1), View(self.pipe)
        self.one.size(200, 100, 1000, 2000)

    def near(self, got, wanted, within=0.01, said=None):
        self.assertLessEqual(abs(got - wanted), within, f"{got} and not {wanted} {said or ''}")

    def test_the_offset_stays_in_range(self):
        chance, s = random.Random(7), self.one
        for turn in range(3000):
            now = turn * 40
            what = chance.randrange(7)
            if what == 0:
                s.size(chance.uniform(0, 900), chance.uniform(0, 900), chance.uniform(0, 3000), chance.uniform(0, 3000))
            elif what == 1:
                s.to(chance.uniform(-500, 4000), chance.uniform(-500, 4000), chance.random() < 0.5, now)
            elif what == 2:
                s.say("zoom", fixed(chance.uniform(0, 12)), fixed(chance.uniform(0, 300)), fixed(chance.uniform(0, 300)), chance.random() < 0.5, now)
            elif what == 3:
                s.say("key", chance.randrange(8), now)
            elif what == 4:
                s.say("wheel", chance.randrange(-240, 240), chance.randrange(-240, 240), chance.randrange(2), 0, 0, 0, 0, now)
            elif what == 5:
                s.view(*(chance.uniform(0, 3000) for _ in range(4)), animate=True, now=now)
            else:
                s.say("step", now)
            self.assertTrue(0 <= s.x <= s.most_x + 1e-9 and 0 <= s.y <= s.most_y + 1e-9, (turn, what, vars(s)))
            self.assertTrue(0.0999 <= s.zoom <= 10, (turn, s.zoom))

    def test_zoom_keeps_the_point(self):
        chance, s = random.Random(8), self.one
        for _ in range(500):
            s.say("zoom", ONE, 0, 0, 0, 0)
            s.size(200, 100, 1000, 2000)
            s.to(chance.uniform(0, 800), chance.uniform(0, 1900))
            x, y, cx, cy, zoom = s.x, s.y, chance.uniform(0, 200), chance.uniform(0, 100), chance.uniform(0.1, 10)
            s.say("zoom", fixed(zoom), fixed(cx), fixed(cy), 0, 0)
            zoom = s.zoom
            self.near(s.x, clamp(zoom * (x + cx) - cx, 0, max(0, 1000 * zoom - 200)), 0.02)
            self.near(s.y, clamp(zoom * (y + cy) - cy, 0, max(0, 2000 * zoom - 100)), 0.02)
        s.say("zoom", ONE, 0, 0, 0, 0)
        s.to(400, 900)
        s.say("zoom", 3 * ONE, fixed(50), fixed(20), 1, 1000)
        for ms in range(0, 500, 50):  # at each moment, and not only at the end
            s.say("step", 1000 + ms)
            self.near(s.x, s.zoom * 450 - 50, 0.05, ms)
            self.near(s.y, s.zoom * 920 - 20, 0.05, ms)
        self.assertTrue(s.busy)
        self.assertEqual(s.say("step", 1500), 0)
        self.assertEqual(s.zoom, 3)

    def test_keys(self):
        for rtl in (0, 1):
            s = self.one
            s.say("set", rtl, 1, 0, 1, 1)
            for key, x, y in ((DOWN, 0, 15), (UP, 0, -15), (PAGE_DOWN, 0, 100), (PAGE_UP, 0, -100), (RIGHT, -30 if rtl else 30, 0), (LEFT, 30 if rtl else -30, 0)):
                s.to(400, 900)
                self.assertEqual(s.say("key", key, 0), 1)
                self.near(s.x, 400 + x)
                self.near(s.y, 900 + y)
            self.assertEqual((s.say("key", HOME, 0), s.y), (1, 0))
            for key in (HOME, UP, PAGE_UP):
                self.assertEqual(s.say("key", key, 0), 0, "at the edge the outer view gets it")
            self.assertEqual((s.say("key", END, 0), s.y), (1, 1900))
            self.assertEqual(s.say("key", PAGE_DOWN, 0), 0)
            s.say("set", rtl, 1, 0, 1, 0)  # only sideways: Home and End go there
            s.to(400, 900)
            self.assertEqual((s.say("key", HOME, 0), s.x, s.y), (1, 800 if rtl else 0, 900))
            self.assertEqual(s.say("key", DOWN, 0), 0)

    def test_a_key_dies_away(self):
        """AddScrollVelocity of ScrollView.cpp: 30 more than the way needs, 0.9995 lost a second, at rest at 30."""
        s = self.one
        s.say("key", PAGE_DOWN, 5000)
        whole = 100 + 30 / DECAY
        last = math.log(whole * DECAY / 30) / DECAY * 1000
        for ms in range(0, 900, 60):
            s.say("step", 5000 + ms)
            self.near(s.y, 100 if ms >= last else whole * (1 - math.exp(-DECAY * ms / 1000)), 0.02, ms)
            self.assertEqual(s.busy, ms < last, ms)
        s.say("key", PAGE_DOWN, 9000)
        s.say("key", PAGE_DOWN, 9050)  # the second adds to the first
        s.say("step", 12000)
        self.near(s.y, 300)

    def test_a_glide_has_its_time(self):
        s = self.one
        for x, y, lasts in ((3, 0, 50), (60, 0, 300), (30, 40, 250), (0, 1900, 1000)):
            s.to(0, 0)
            s.to(x, y, True, 100)
            s.say("step", 100 + lasts - 1)
            self.assertTrue(s.busy, lasts)
            s.say("step", 100 + lasts)
            self.assertEqual((s.busy, s.x, s.y), (False, x, y))
        s.say("set", 0, 1, 0, 1, 1)
        s.to(0, 0, True, 0)
        self.assertEqual((s.busy, s.y), (False, 0), "reduced animation jumps")

    def test_into_view(self):
        """200 requests against ComputeBringIntoViewTargetOffsets."""
        chance, s = random.Random(9), self.one

        def wanted(offset, viewport, content, zoom, start, end, ratio, shift):
            most = max(0, content * zoom - viewport)
            if ratio is not None:
                start += (end - start - viewport / zoom) * ratio
                end = start + viewport / zoom
            start, end = start * zoom, end * zoom
            above, below = start < offset and end < offset + viewport, end > offset + viewport and start > offset
            larger = end - start > viewport
            goal = start if above and not larger or below and larger else end - viewport if above or below else offset
            goal = clamp(goal, 0, most)
            return goal - (min(goal, shift) if shift > 0 else -min(most - goal, -shift))

        for turn in range(200):
            zoom = chance.choice((0.5, 1, 1, 2))
            s.say("zoom", fixed(zoom), 0, 0, 0, 0)
            s.to(chance.uniform(0, 800), chance.uniform(0, 1900))
            left, top = chance.uniform(0, 900), chance.uniform(0, 1800)
            right, bottom = left + chance.choice((20, 150, 600)), top + chance.choice((20, 80, 400))
            rx, ry = (chance.choice((None, None, 0, 0.5, 1)) for _ in range(2))
            ox, oy = (chance.choice((0, 0, 25, -40)) for _ in range(2))
            goal = (wanted(s.x, 200, 1000, zoom, left, right, rx, ox), wanted(s.y, 100, 2000, zoom, top, bottom, ry, oy))
            s.view(left, top, right, bottom, rx, ry, ox, oy)
            self.near(s.x, goal[0], 0.05, turn)
            self.near(s.y, goal[1], 0.05, turn)

    def nested(self):
        self.outer.size(300, 150, 300, 1000)
        self.one.say("outer", 0, fixed(400))  # 400 down in the outer content

    def test_into_view_goes_out(self):
        self.nested()
        s = self.one
        self.assertEqual(s.view(0, 500, 50, 520), 1)
        self.near(s.y, 420)  # its lower edge at the lower edge of the inner view
        self.outer.say("read")
        self.near(self.outer.y, 350)  # 80 to 100 of the inner one, 400 further down, at the lower edge of 150
        self.assertEqual(s.view(0, 500, 50, 520), 0)

    def test_the_wheel_chains(self):
        self.nested()
        s, notch = self.one, 48
        for view in (s, self.outer):
            view.say("set", 0, 1, 0, 1, 1)
        s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 0)
        self.outer.say("read")
        self.assertEqual((s.y, self.outer.y), (notch, 0))
        s.to(0, 1900)
        self.assertEqual(s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 0), 1)
        self.outer.say("read")
        self.assertEqual((s.y, self.outer.y), (1900, notch))
        s.say("chain", 1, 2)
        self.assertEqual(s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 0), 0)
        self.outer.say("read")
        self.assertEqual(self.outer.y, notch, "a view that never chains keeps it")
        s.to(0, 0)
        for _ in range(3):  # a third of a notch each: none is lost
            s.say("wheel", 0, -40, 0, 0, 0, 0, 0, 0)
        self.assertEqual(s.y, notch)
        s.say("wheel", 0, -120, 0, 1, 0, 0, 0, 0)
        self.assertEqual((s.x, s.y), (notch, notch), "Shift turns it on its side")

    def test_a_finger(self):
        self.nested()
        s = self.one
        s.to(100, 300)
        s.say("down", 0)
        s.say("drag", fixed(3), fixed(-20))
        self.assertEqual((s.x, s.y), (100, 320), "held to one direction")
        s.say("drag", fixed(-30), fixed(-5))
        self.assertEqual((s.x, s.y), (100, 325))
        s.say("up", 0, fixed(-800), 100)
        self.assertTrue(s.busy)
        s.say("step", 200)
        self.assertGreater(s.y, 380)
        s.say("step", 9000)
        self.assertFalse(s.busy)
        s.to(0, 1890)
        s.say("down", 10000)
        s.say("drag", 0, fixed(-30))
        self.outer.say("read")
        self.assertEqual((s.y, self.outer.y), (1900, 20), "the rest goes to the outer view")

    def test_snap_points(self):
        chance, s = random.Random(10), self.one
        points = sorted(chance.uniform(0, 1900) for _ in range(12))
        for align, lead in ((0, 0), (1, 50), (2, 100)):
            s.say("snap", 1, align, 0, 0, 0, 0, *map(fixed, points))
            for _ in range(100):
                at = chance.uniform(0, 1900)
                best = min(points, key=lambda p: abs(p - lead - at))
                self.near(s.say("snapped", 1, fixed(at)) / ONE, clamp(best - lead, 0, 1900), 0.01)
            s.say("snap", 1, align, fixed(10), fixed(70), fixed(80), fixed(1500))
            rows = [10 + 70 * k for k in range(1, 22) if 80 <= 10 + 70 * k <= 1500]
            for _ in range(100):
                at = chance.uniform(0, 1900)
                best = min(rows, key=lambda p: abs(p - lead - at))
                self.near(s.say("snapped", 1, fixed(at)) / ONE, clamp(best - lead, 0, 1900), 0.01)
        s.say("snap", 1, 0, 0, fixed(100), 0, fixed(1900))
        s.to(0, 150)
        self.assertEqual(s.y, 100, "of two as near, the one before")
        s.to(0, 151)
        self.assertEqual(s.y, 200)

    def test_a_chat_keeps_its_place(self):
        s = self.one
        s.say("ratio", 0, ONE)
        s.to(0, 1900)
        s.size(200, 100, 1000, 2300)
        self.assertEqual(s.y, 2200, "at the far edge it stays there")
        s.size(200, 60, 1000, 2300)
        self.assertEqual(s.y, 2240, "a keyboard that comes up")
        s.size(200, 100, 1000, 2000)
        s.to(0, 690)
        rows = [(0, 100 * i, 200, 100 * i + 100) for i in range(5, 10)]
        self.assertEqual(s.say("pick", *(fixed(v) for row in rows for v in row)), 2, "the row at the lower edge")
        s.size(200, 100, 1000, 2500)
        self.assertEqual(s.y, 690, "away from the edge the size alone moves nothing")
        s.say("keep", *map(fixed, rows[2]), *map(fixed, (0, 1200, 200, 1300)))
        self.assertEqual(s.y, 1190, "500 units came in above")
        s.to(0, 700)
        self.assertEqual(s.say("pick", *(fixed(v) for row in rows for v in row)), 3, "of two as near, the later one")
        s.say("ratio", 0, 0)
        s.to(0, 0)
        self.assertEqual(s.say("pick", *map(fixed, rows[0])), -1, "at the near edge what comes in above is seen")


if __name__ == "__main__":
    unittest.main()
