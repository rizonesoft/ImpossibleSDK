"""The second part of the set: things that turn, bags, bones and a runner, the hundred and second batch."""
import math

from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_secondround import stamp


def palm(n, x, y, u=1, name="hand", acc=False):
    """The small hand with an open palm."""
    w = S(n, 7, 9)
    a, b, t, e = S(n, (3, 6, 5, 7), (3, 8, 6, 9))
    a, b = (a, b) if u > 0 else (w - b, w - a)
    return [stamp(n, x, y, u, name, acc), sq((x + a, y + t, x + b, y + e), name + " palm", hole=True)]


@glyph("HandMultiple", "several hands are up", styles=RA)
def hands(n):
    w, h = S(n, (7, 8), (9, 10))
    return cut_back([stamp(n, 1, 1, 1, "first")], [stamp(n, n - 1 - w, n - 1 - h, -1, "second", True)], tidy=True) + [sq(S(n, (4, 6, 7, 8), (4, 7, 9, 10)), "first palm", hole=True), palm(n, n - 1 - w, n - 1 - h, -1, "second", True)[1]]


def turning(n, both=True):
    """The way round that things are turned or kept the same on: one arrow, or two that follow each other. Each ends on a line of 45 degrees to its tip."""
    y, k, c, r = S(n, (5.5, 2, 8.056, 6.444), (6.5, 3, 10.006, 8.494))
    e, q = n - 1.5, r * 0.70711
    out = []
    for i, at in enumerate((lambda u, v: (u, v), lambda u, v: (n - u, n - v))[:2 if both else 1]):
        x0 = n - c                                      # the ring of the right arrow is as far left of the middle as low of it
        a = math.radians(212 if both else 60)
        way = Path().M(*at(e, y)).L(*at(x0 + q, c - q)).A(r, *at(x0 + r * math.cos(a), c + r * math.sin(a)), large=0 if both else 1, sweep=0)
        out += [Part(way.s(), name=f"way{i}", acc=True, join=(f"rise{i}", f"dash{i}")), wire(f"rise{i}", at(e, y - k), at(e, y), acc=True, join=(f"way{i}", f"dash{i}")), wire(f"dash{i}", at(e - k, y), at(e, y), acc=True, join=(f"way{i}", f"rise{i}"))]
    return out


def block(n):
    """A small solid cube, its edges cut out."""
    x, c, k, h = n / 2 - 0.5, n / 2, 3.5, 4
    return [Part(poly([(x, c - h), (x + k, c - h + 2), (x + k, c + h - 2), (x, c + h), (x - k, c + h - 2), (x - k, c - h + 2)], closed=True), role="solid", name="cube"), Part(poly([(x - k, c - h + 2), (x, c - h + 4), (x + k, c - h + 2)]), name="fold", hole=True), Part(poly([(x, c - h + 4), (x, c + h)]), name="edge", hole=True)]


@glyph("CubeRotate", "turn the cube", styles=RA)
def cuberotate(n):
    return turning(n, False) + block(n)


@glyph("MicSync", "the microphone, kept the same", styles=RA)
def micsync(n):
    c, a, y, z = S(n, (7.5, 3, 9.5, 11.5), (9.5, 4, 12.5, 14.5))
    return turning(n) + [sq(S(n, (6, 4, 9, 8), (8, 5, 11, 11)), "mic", r=1.0), Part(poly([(c - a, y - 2), (c - a, y), (c + a, y), (c + a, y - 2)], r=1.5), name="arm", join=("stem",)), wire("stem", (c, y), (c, z), join=("arm",))]


@glyph("PenSync", "the pen, kept the same", styles=RA)
def pensync(n):
    c, k = n / 2, S(n, 1.5, 2.5)
    return turning(n) + [Part(poly([(c - k - 1.5, c + k + 1.5), (c - k - 1, c + k - 1), (c + k - 1, c - k - 1), (c + k + 1, c - k + 1), (c - k + 1, c + k + 1)], closed=True), role="solid", name="pen")]


@glyph("Recycle", "use it again", styles=RA, offcentre=True)
def recycle(n):
    ways = S(n, ([(2.5, 11.5), (2.5, 9.5), (7.5, 4.5)], [(8.5, 1.5), (14.5, 7.5)], [(14.5, 10.5), (14.5, 12.5), (5.5, 12.5)]), ([(2.5, 14.5), (2.5, 12.5), (9.5, 5.5)], [(10.5, 1.5), (18.5, 9.5)], [(18.5, 13.5), (18.5, 15.5), (6.5, 15.5)]))
    tips = S(n, ((-3, 0, 0, 3), (-3, 0, 0, -3), (2, -2, 2, 2)), ((-4, 0, 0, 4), (-4, 0, 0, -4), (3, -3, 3, 3)))
    out = []
    for i, (way, (a, b, c, d)) in enumerate(zip(ways, tips)):
        x, y = way[-1]
        out += [Part(poly(way, r=0.5), name=f"way{i}", acc=i == 1, join=(f"barb{i}",)), Part(poly([(x + a, y + b), (x, y), (x + c, y + d)]), name=f"barb{i}", acc=i == 1, join=(f"way{i}",))]
    return out


@glyph("Run", "run", styles=RA)
def runner(n):
    p = S(n, [(4.5, 7.5), (6.5, 5.5), (9.5, 5.5), (11.5, 7.5), (13.5, 7.5)], [(4.5, 9.5), (7.5, 6.5), (11.5, 6.5), (14.5, 9.5), (17.5, 9.5)])
    hip = S(n, (7.5, 9.5), (9.5, 11.5))
    a = S(n, [(9.5, 11.5), (9.5, 14.5)], [(12.5, 14.5), (12.5, 18.5)])
    b = S(n, [(5.5, 11.5), (2.5, 11.5)], [(6.5, 14.5), (2.5, 14.5)])
    return [sq(S(n, (10, 1, 12, 3), (13, 1, 16, 4)), "head", r=1.0, acc=True), Part(poly(p), name="arms", join=("back",)), wire("back", p[2], hip, join=("arms", "leg0", "leg1")), Part(poly([hip, *a]), name="leg0", join=("back", "leg1")), Part(poly([hip, *b]), name="leg1", join=("back", "leg0"))]


@glyph("VehicleMotorcycle", "a motorcycle", styles=RA)
def motorcycle(n):
    y, r, a = S(n, (12, 2.5, 4), (15, 3.5, 5))
    b = n - a
    body = S(n, [(1, 6), (5, 6), (7, 4), (9, 4), (10, 6), (10, 8), (9, 8), (9, 9), (7, 9), (7, 8), (1, 8)], [(1, 7), (6, 7), (8, 5), (12, 5), (13, 7), (13, 10), (11, 10), (11, 12), (9, 12), (9, 10), (1, 10)])
    return [ring(a, y, r, "wheel0"), ring(b, y, r, "wheel1"), Part(poly(body, closed=True), role="solid", name="body", acc=True), Part(poly(S(n, [(9.5, 2.5), (11.5, 2.5), (12.5, 7.5)], [(12.5, 2.5), (14.5, 2.5), (15.5, 9.5)])), name="bar")]


@glyph("Guitar", "a guitar", styles=RA)
def guitar(n):
    (cx, cy, r), (dx, dy, q) = S(n, ((5, 11, 3.5), (8.3, 7.7, 2.3)), ((6, 14, 4.5), (10.2, 9.8, 3)))
    d = math.dist((cx, cy), (dx, dy))
    u = (d * d + r * r - q * q) / (2 * d)
    v = math.sqrt(r * r - u * u)
    s = 1 / math.sqrt(2)
    p0 = (cx + u * s - v * s, cy - u * s - v * s)
    p1 = (cx + u * s + v * s, cy - u * s + v * s)
    x = S(n, 9.5, 11.5)
    e = n - 1.5
    return [Part(Path().M(*p0).A(r, *p1, large=1, sweep=0).A(q, *p0, large=1, sweep=0).Z().s(), name="body", closed=True, join=("neck",)), dot(S(n, 6, 7), S(n, 10, 13), 1, "hole"), wire("neck", (x + 1, n - x - 1), (e - 1, 2.5), acc=True, join=("body", "head")), Part(poly([(e - 3, 1.5), (e, 4.5)]), name="peg", acc=True, join=("neck",))]


@glyph("Xray", "a look at the bones", styles=RA, offcentre=True)
def xray(n):
    c = S(n, 7.5, 9.5)
    e, b = n - 1.5, 2 * c - 1.5
    rows = S(n, ((3.5, 3), (6.5, 3), (9.5, 2)), ((4.5, 5), (8.5, 5), (12.5, 3)))
    names = [f"rib{i}{j}" for i in range(3) for j in range(2)]
    out = [bx((1.5, 1.5, b, e), "film", 1.0), wire("spine", (c, rows[0][0]), (c, S(n, 12.5, 16.5)), acc=True, join=tuple(names))]
    for i, (y, w) in enumerate(rows):
        for j, u in enumerate((-1, 1)):
            out.append(Part(Path().M(c, y).C(c + u * w * 0.7, y, c + u * w, y + 0.4, c + u * w, y + 2).s(), name=f"rib{i}{j}", acc=True, join=("spine", f"rib{i}{1 - j}")))
    return out


@glyph("Clover", "a clover", styles=RA)
def clover(n):
    c = n / 2
    k = S(n, 2.6, 3.5)
    def leaf(cx, cy, a, name):
        pts = [(0, 1), (-0.35, 0.65), (-1.05, 0.25), (-1.05, -0.35), (-1.05, -0.95), (-0.25, -1.05), (0, -0.45), (0.25, -1.05), (1.05, -0.95), (1.05, -0.35), (1.05, 0.25), (0.35, 0.65), (0, 1)]
        s, t = math.sin(a), math.cos(a)
        q = [(cx + k * (x * t - y * s), cy + k * (x * s + y * t)) for x, y in pts]
        o = Path().M(*q[0])
        for i in range(1, 13, 3):
            o = o.C(*q[i], *q[i + 1], *q[i + 2])
        return Part(o.Z().s(), name=name, closed=True)
    m = S(n, 9, 10.5)
    return [leaf(c, S(n, 3.9, 4.7), 0, "leaf0"), leaf(S(n, 3.9, 5), m, -math.pi / 2, "leaf1"), leaf(n - S(n, 3.9, 5), m, math.pi / 2, "leaf2"), wire("stem", (c - 0.5, S(n, 11.5, 12.5)), (c - 0.5, S(n, 12.5, 14.5)), acc=True, join=("root",)), wire("root", (c - 0.5, S(n, 12.5, 14.5)), (c + S(n, 1.5, 3.5), n - 1.5), acc=True, join=("stem",))]
