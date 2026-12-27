"""ui/scroller.c against the formulas of WinUI's ScrollPresenter and ScrollView, worked out here once more in floating point."""
import math
import os
import pathlib
import random
import shutil
import subprocess
import sys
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


sys.path.insert(0, str(ROOT / "tools"))
import kit_objects
import private_desktop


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
        done = private_desktop.run([cc, "-std=c11", "-I", ROOT, *kit_objects.includes(ROOT), ROOT / "tests/fixtures/scroller_driver.c", *kit_objects.kit(ROOT), "-o", cls.exe],
                              capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    def setUp(self):
        self.pipe = private_desktop.popen([self.exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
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
            self.near(s.zoom, zoom, 1 / ONE)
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

    def test_zoom_ends_at_its_limits_and_at_the_edges(self):
        """MinZoomFactor 0.1 and MaxZoomFactor 10 of ScrollView; where the content ends the point cannot stay in its place."""
        s = self.one
        for asked, given in ((0, 0.1), (-3, 0.1), (0.0999, 0.1), (10.001, 10), (32000, 10)):
            s.say("zoom", ONE, 0, 0, 0, 0)
            s.say("zoom", fixed(asked), fixed(100), fixed(50), 0, 0)
            self.near(s.zoom, given, 1 / ONE, asked)
        s.say("zoom", ONE, 0, 0, 0, 0)
        s.to(800, 1900)  # the far corner: half the size leaves 500 by 1000, of which 200 by 100 is seen
        s.say("zoom", fixed(0.5), 0, 0, 0, 0)
        self.assertEqual((s.x, s.y), (300, 900))
        s.say("zoom", fixed(0.1), fixed(100), fixed(50), 0, 0)
        self.assertEqual((s.x, s.most_x), (0, 0), "100 by 200 of content in 200 by 100")
        self.near(s.most_y, 100, 0.02)
        # Ctrl and the wheel: a tenth more or less each notch, up to the same limits, the way back the same as the way there.
        s.say("zoom", ONE, 0, 0, 0, 0)
        s.say("set", 0, 1, 1, 1, 1)
        for turn, notch in enumerate([120] * 3 + [-120] * 3 + [120] * 30 + [-120] * 60):
            before = s.zoom
            changed = s.say("wheel", 0, notch, 0, 0, 1, fixed(100), fixed(50), 0)
            self.near(s.zoom, clamp(before * 1.1 if notch > 0 else before / 1.1, 0.1, 10), 0.0002, turn)
            self.assertEqual(changed, before != s.zoom, turn)
        self.near(s.zoom, 0.1, 1 / ONE)

    def test_what_comes_between(self):
        """A movement that another one ends goes on from where the content stands, without a jump."""
        s = self.one
        s.to(0, 0)
        s.view(0, 1500, 50, 1520, animate=True, now=1000)
        seen = [0]
        for ms in range(16, 400, 16):
            s.say("step", 1000 + ms)
            seen.append(s.y)
        self.assertEqual(seen, sorted(seen))
        self.assertTrue(0 < seen[5] < seen[-1] < 1420 and s.busy, seen)
        stands = s.y
        s.view(0, 100, 50, 120, animate=True, now=1384)  # an element that lies above
        self.near(s.y, stands, 0.01)
        s.say("step", 1400)
        self.assertTrue(100 < s.y <= stands)
        s.say("step", 9000)
        self.assertEqual((s.y, s.busy), (100, False))
        s.say("zoom", 2 * ONE, 0, 0, 1, 10000)  # a zoom, ended by a wheel
        s.say("step", 10100)
        zoom = s.zoom
        self.assertTrue(1 < zoom < 2)
        s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 10100)
        s.say("step", 12000)
        self.assertEqual((s.zoom, s.busy), (zoom, False), "the zoom stays where it was ended")
        s.say("zoom", ONE, 0, 0, 0, 13000)
        s.to(0, 0)
        s.view(0, 1500, 50, 1520, animate=True, now=14000)
        s.say("down", 14100)  # a finger holds it
        held = s.y
        s.say("step", 16000)
        self.assertEqual((s.y, s.busy), (held, False))
        s.say("up", 0, 0, 16000)
        s.say("set", 0, 1, 0, 1, 1)
        s.view(0, 1500, 50, 1520, animate=True, now=17000)
        self.assertEqual((s.y, s.busy), (1420, False), "reduced animation is there at once")
        s.say("zoom", 2 * ONE, 0, 0, 1, 18000)
        self.assertEqual((s.zoom, s.busy), (2, False))

    def test_keys(self):
        for rtl in (0, 1):
            s = self.one
            s.say("set", rtl, 1, 0, 1, 1)
            on = -30 if rtl else 30  # from the right edge, Right goes back
            for key, x, y in ((DOWN, 0, 15), (UP, 0, -15), (PAGE_DOWN, 0, 100), (PAGE_UP, 0, -100), (RIGHT, on, 0), (LEFT, -on, 0)):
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

    def test_right_to_left_is_the_mirror_image(self):
        """The same content and the same input, both seen in a mirror: at every moment each view stands where the other is seen to stand."""
        def stands(view, width=200):
            left = view.say("place", 0, 0) / ONE
            return left, width - left - view.wide * view.zoom

        acts = {
            "to": lambda v, m: v.to(300, 500),
            "into view": lambda v, m: v.view(700, 0, 760, 20),
            "key": lambda v, m: v.say("key", RIGHT if m else LEFT, 1000),
            "wheel": lambda v, m: v.say("wheel", -120 if m else 120, 0, 0, 0, 0, 0, 0, 1000),
            "zoom": lambda v, m: v.say("zoom", 2 * ONE, fixed(170 if m else 30), 0, 1, 1000),
            "wheel with ctrl": lambda v, m: v.say("wheel", 0, 120, 0, 0, 1, fixed(170 if m else 30), 0, 1000),
            "finger": lambda v, m: (v.say("down", 1000), v.say("drag", fixed(25 if m else -25), 0), v.say("up", fixed(900 if m else -900), 0, 1000)),
            "beyond the edge": lambda v, m: (v.to(800, 0), v.say("down", 1000), v.say("drag", fixed(25 if m else -25), 0)),
        }
        for wide in (1000, 120):
            for name, act in acts.items():
                seen = []
                for m in (0, 1):
                    s = self.one
                    s.say("init")
                    s.wide = wide
                    s.size(200, 100, wide, 2000)
                    s.say("set", m, 0, 1, 1, 1)
                    s.to(400, 900)
                    act(s, m)
                    seen.append([stands(s)] + [(s.say("step", now), stands(s))[1] for now in (1040, 1200, 1800, 9000)])
                with self.subTest(name=name, wide=wide):
                    for (left, right), (its_left, its_right) in zip(*seen, strict=True):
                        self.near(its_left, right)
                        self.near(its_right, left)

    def test_a_view_of_the_other_direction_inside(self):
        """What an inner view leaves over goes the same way on the screen, and a place in it is found from the other side."""
        for inner, outer in ((1, 0), (0, 1)):
            with self.subTest(inner=inner):
                s, o = self.one, self.outer
                for view in (s, o):
                    view.say("init")
                s.size(200, 100, 600, 100)
                o.size(300, 150, 1000, 150)
                s.say("outer", fixed(500), 0)
                for view, rtl in ((s, inner), (o, outer)):
                    view.say("set", rtl, 1, 0, 1, 1)
                on = -1 if outer else 1
                s.to(0 if inner else 400, 0)  # at its right edge
                o.to(300, 0)
                self.assertEqual(s.say("wheel", 120, 0, 0, 0, 0, 0, 0, 0), 1)
                o.say("read")
                self.assertEqual(o.x, 300 + on * 48)
                o.to(300, 0)
                s.say("down", 0)
                s.say("drag", fixed(-20), 0)
                o.say("read")
                self.assertEqual(o.x, 300 + on * 20)
                s.say("up", 0, 0, 0)
                o.to(0, 0)
                s.to(0, 0)
                s.view(0, 0, 50, 20)  # at the side where the inner view begins, which is the far one of the outer view
                o.say("read")
                self.assertEqual((s.x, o.x), (0, 400))
                o.to(0, 0)
                s.view(0, 0, 50, 20, rx=0)
                o.say("read")
                self.assertEqual(o.x, 400, "its edge at the same side of the screen in both")
                o.to(0, 0)
                s.view(0, 0, 50, 20, ox=30)  # more than the inner view can give, so that the outer one does
                o.say("read")
                self.assertEqual((s.x, o.x), (0, 430), "the shift goes the same way on the screen in both")
                for view, rtl in ((s, inner), (o, outer)):
                    view.say("set", rtl, 0, 0, 1, 1)
                s.to(0 if inner else 400, 0)
                o.to(300, 0)
                s.say("down", 0)
                s.say("drag", fixed(-4), 0)
                s.say("up", fixed(-900), 0, 0)
                o.say("step", 9000)
                self.assertGreater(on * (o.x - 300), 100, "a throw goes on in the outer view")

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

    def test_animations_that_are_turned_off_on_the_way(self):
        s = self.one
        for way in (("to", 0, fixed(700), 1, 1000), ("wheel", 0, -120, 0, 0, 0, 0, 0, 1000), ("zoom", fixed(2), 0, 0, 1, 1000)):
            with self.subTest(way[0]):
                s.say("set", 0, 0, 0, 1, 1)
                s.say("zoom", ONE, 0, 0, 0, 0)
                s.to(0, 0)
                s.say(*way)
                s.say("step", 1050)
                self.assertTrue(s.busy)
                s.say("set", 0, 1, 0, 1, 1)
                s.say("step", 1066)
                self.assertEqual((s.busy, s.y, s.zoom), (False, {"to": 700, "wheel": 48, "zoom": 0}[way[0]], 2 if way[0] == "zoom" else 1))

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

    def test_the_time_of_a_wheel_at_the_edge(self):
        """Inside another view the edge cuts off the time with the way; a view of its own takes the whole time for what is left."""
        for nested in (False, True):
            if nested:
                self.nested()
            for way, down in ((48, 1), (24, 1), (24, -1), (12, 1)):
                with self.subTest(nested=nested, way=way, down=down):
                    lasts = 250 * way // 48 if nested else 250
                    s, end = self.one, 1900 if down > 0 else 0
                    s.to(0, end - down * way)
                    s.say("wheel", 0, -120 * down, 0, 0, 0, 0, 0, 1000)
                    s.say("step", 1000 + lasts // 2)
                    self.near(s.y, end - down * way * (1 - math.sin(math.pi / 4)), 0.4)
                    s.say("step", 1000 + lasts - 2)
                    self.assertTrue(s.busy)
                    s.say("step", 1000 + lasts + 1)
                    self.assertEqual((s.y, s.busy), (end, False))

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

    def test_a_finger_on_a_view_that_never_chains(self):
        self.nested()
        s = self.one
        s.say("chain", 1, 2)
        for reduced in (0, 1):
            s.say("set", 0, reduced, 0, 1, 1)
            s.to(0, 1890)
            s.say("down", 0)
            s.say("drag", 0, fixed(-30))
            s.say("drag", 0, fixed(-30))
            s.say("up", 0, fixed(-2000), 100)
            for ms in range(116, 3000, 16):
                s.say("step", ms)
                self.outer.say("step", ms)
            self.outer.say("read")
            self.assertEqual((s.y, self.outer.y, self.outer.busy), (1900, 0, False))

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

    def test_the_wheel_leaves_a_snap_point(self):
        """One notch from a point goes on to the next one, though it lies nearer to the one it leaves (SnapPoint.cpp, impulse)."""
        s = self.one
        s.say("set", 0, 1, 0, 1, 1)
        for name, how in (("repeated", (0, fixed(100), 0, fixed(1900))), ("single", (0, 0, 0, 0, *(fixed(100 * i) for i in range(20))))):
            s.say("snap", 1, 0, *how)
            for start, turned, ends in ((1000, -120, 1100), (1000, 120, 900), (1000, -240, 1100), (1000, -480, 1200), (1030, -120, 1100), (1030, 120, 1000), (1900, -120, 1900), (0, 120, 0)):
                s.say("snap", 1, 0, 0, 0, 0, 0)
                s.to(0, start)
                s.say("snap", 1, 0, *how)
                s.say("wheel", 0, turned, 0, 0, 0, 0, 0, 0)
                self.assertEqual(s.y, ends, (name, start, turned))
        s.say("set", 0, 0, 0, 1, 1)
        s.to(0, 1000)
        s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 1000)
        s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 1060)  # 1148 is nearer to 1100, which it has not left yet
        s.say("step", 5000)
        self.assertEqual(s.y, 1100)

    def test_a_throw_ends_at_a_snap_point(self):
        s = self.one
        for velocity, ends in ((-500, 1200), (-30, 1000), (0, 1000), (500, 800), (-9000, 1900), (9000, 0)):
            s.say("snap", 1, 0, 0, fixed(100), 0, fixed(1900))
            s.to(0, 1000)
            s.say("down", 1000)
            s.say("drag", 0, fixed(-20 if velocity < 0 else 20))
            s.say("up", 0, fixed(velocity), 1100)
            for ms in range(1100, 9000, 16):
                s.say("step", ms)
            self.assertEqual((s.y, s.busy), (ends, False), velocity)
        s.to(0, 1900)  # at the last point, with nothing to go to
        s.say("down", 10000)
        self.assertEqual((s.say("up", 0, 0, 10010), s.y, s.busy), (0, 1900, False))

    def test_a_change_as_in_the_older_view(self):
        """1.35 ms a unit and never less than 180, on the curve 0.1,0.5 0.2,1; tests/test_control_calendar_view.py holds it against real WinUI."""
        def curve(part):
            low, high = 0.0, 1.0
            for _ in range(60):
                t = (low + high) / 2
                low, high = (t, high) if 3 * (1 - t)**2 * t * .1 + 3 * (1 - t) * t * t * .2 + t**3 < part else (low, t)
            return 3 * (1 - low)**2 * low * .5 + 3 * (1 - low) * low * low + low**3
        s = self.one
        for start, to, lasts in ((1000, 1400, 540), (1000, 950, 180), (0, 5000, 2565)):
            s.to(0, start)
            ends = min(to, 1900)
            self.assertTrue(s.say("change", 1, fixed(to), 100))
            for ms in range(0, lasts, 7):
                s.say("step", 100 + ms)
                self.near(s.y, start + (ends - start) * curve(ms / lasts), .05 + abs(ends - start) / 500, (start, to, ms))
                self.assertTrue(s.busy)
            s.say("step", 100 + lasts)
            self.assertEqual((s.y, s.busy), (ends, False))
            self.assertFalse(s.say("change", 1, fixed(ends), 9000))
        s.say("set", 0, 1, 0, 1, 1)
        s.say("change", 1, fixed(30), 0)
        self.assertEqual((s.y, s.busy), (30, False))

    def test_a_notch_of_the_older_view_is_a_part_of_the_viewport(self):
        s = self.one
        s.say("older", fixed(.15), 0)
        s.to(0, 500)
        s.say("set", 0, 1, 0, 1, 1)
        for turned, ends in ((-120, 515), (120, 500), (-240, 530), (-60, 537.5)):
            s.say("wheel", 0, turned, 0, 0, 0, 0, 0, 0)
            self.near(s.y, ends, .01)

    def test_a_throw_of_the_older_view_slows_evenly(self):
        s = self.one
        s.say("older", 0, fixed(2100))

        def throw(start, velocity):
            s.to(0, start)
            s.say("down", 1000)
            s.say("drag", 0, 0)
            s.say("up", 0, fixed(velocity), 1000)
            seen = [s.y]
            for ms in range(1016, 5000, 16):
                s.say("step", ms)
                seen.append(s.y)
            self.assertFalse(s.busy)
            return seen

        for velocity in (-1050, 700, -21):
            way, lasts = velocity * abs(velocity) / 4200, abs(velocity) / 2.1
            for n, at in enumerate(throw(1000, velocity)):
                self.near(at, 1000 - way * (1 - max(0, 1 - 16 * n / lasts)**2), .6, (velocity, n))
        self.assertEqual((throw(1800, -2100)[-1], throw(100, 2100)[-1]), (1900, 0))  # the edge ends it
        # Points that are optional take a throw whose way they change by a third at most, and nothing else.
        s.say("snap", 1, 0, 0, fixed(100), 0, fixed(1900))
        s.say("reach", 1, fixed(1 / 3))
        self.near(throw(1000, -1050)[-1], 1300, .01)         # 262.5 on its own: 300 is 14 percent more
        self.near(throw(1000, -630)[-1], 1100, .01)          # 94.5
        self.near(throw(1000, -480)[-1], 1000 + 480**2 / 4200, .6)  # 54.9: neither 0 nor 100 is near enough
        s.to(0, 1040)
        self.assertEqual(s.y, 1040)
        s.say("wheel", 0, -120, 0, 0, 0, 0, 0, 9000)
        s.say("step", 12000)
        self.near(s.y, 1088, .01)
        s.say("set", 0, 1, 0, 1, 1)
        self.assertEqual(throw(1000, -1050)[-1], 1000)

    def test_content_that_is_counted_from_another_place(self):
        """What is under way goes on as if nothing had happened, with other numbers."""
        def seen(by):
            s = self.one
            s.say("init")
            s.size(200, 100, 1000, 9000)
            s.say("older", 0, fixed(2100))
            found = []
            for begin in (lambda: s.say("change", 1, fixed(s.y + 500), 100), lambda: s.say("wheel", 0, -240, 0, 0, 0, 0, 0, 100),
                          lambda: (s.say("down", 90), s.say("up", 0, fixed(-900), 100))):
                s.to(0, 4000)
                begin()
                s.say("step", 150)
                s.say("recount", 1, fixed(by))
                for ms in range(160, 3000, 20):
                    s.say("step", ms)
                    found.append(round(s.y - by, 3))
                self.assertFalse(s.busy)
            return found
        still = seen(0)
        self.assertGreater(len(set(still)), 40)
        for by in (-2500, 700):
            for a, b in zip(still, seen(by)):
                self.near(a, b, .01)

    def test_beyond_the_edge(self):
        s = self.one
        for sign, edge in ((1, 0), (-1, 1900)):
            s.to(0, edge + sign * 4)
            s.say("down", 1000)
            s.say("drag", 0, fixed(sign * 8))  # goes whole over the edge, and then a quarter of its way
            self.near(s.y, edge - sign * 4)
            s.say("drag", 0, fixed(sign * 40))
            self.near(s.y, edge - sign * 14)
            s.say("drag", 0, fixed(-sign * 6))  # but back again it goes as far as the finger
            self.near(s.y, edge - sign * 8)
            s.say("drag", 0, fixed(-sign * 20))
            self.near(s.y, edge + sign * 12)
            s.say("drag", 0, fixed(sign * 16))
            s.say("drag", 0, fixed(sign * 40))
            self.near(s.y, edge - sign * 14)
            s.say("up", 0, fixed(sign * 900), 1100)  # let go there it only comes back
            seen = []
            for ms in range(1116, 3000, 16):
                s.say("step", ms)
                seen.append((edge - s.y) * sign)
            self.assertEqual(seen, sorted(seen, reverse=True))
            self.assertTrue(0 < seen[5] < 14, seen[:9])
            self.assertEqual((s.y, s.busy), (edge, False))
            s.to(0, edge + sign * 60)  # a throw over the edge
            s.say("down", 5000)
            s.say("drag", 0, 0)
            s.say("up", 0, fixed(sign * 1000), 5000)
            seen = []
            for ms in range(5016, 8000, 16):
                s.say("step", ms)
                seen.append((edge - s.y) * sign)
            self.assertTrue(20 < max(seen) < 36, max(seen))
            self.assertEqual((s.y, s.busy), (edge, False))
            s.to(0, edge + sign * 4)
            s.say("down", 9000)
            s.say("drag", 0, fixed(sign * 60))
            s.say("set", 0, 1, 0, 1, 1)
            s.say("up", 0, 0, 9100)
            self.assertEqual((s.y, s.busy), (edge, False), "reduced animation is back at once")
            s.say("set", 0, 0, 0, 1, 1)
        s.size(200, 100, 200, 100)  # content that fits does not move
        s.say("down", 0)
        s.say("drag", fixed(50), fixed(50))
        self.assertEqual((s.x, s.y), (0, 0))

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
