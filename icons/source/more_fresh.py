"""The second part of the set: things of the house, food, sport and signs, the fifty-second batch."""
import glyphs2
from core import Part, Path, arc, circle, poly, rrect
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire


def ring(x, y, r, name, **kw):
    return Part(circle(x, y, r), name=name, closed=True, **kw)


def frame(n, *join):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, join=join)


@glyph("EyeCircle", "what is seen, in a circle", styles=RA)
def eyecircle(n):
    c, w, k = n / 2, S(n, 4.0, 5.5), S(n, 4.35, 6.6)
    return [ring(c, c, c - 1.5, "ring"), Part(Path().M(c - w, c).A(k, c + w, c).A(k, c - w, c).Z().s(), name="eye", acc=True, closed=True), dot(c, c, 1, "pupil", acc=True)]


@glyph("PlantGrass", "grass", styles=RA)
def grass(n):
    e = n - 1.5
    names = ("left", "right", "blade0", "blade1", "ground")
    (o, oy, ob), (i, ib) = S(n, ((1.5, 8.5, 4.5), (4.5, 6.5)), ((1.5, 10.5, 5.5), (5.5, 8.5)))
    r, q = S(n, 8, 10), S(n, 30, 40)
    return [wire("ground", (1.5, e), (e, e), join=names), Part(Path().M(o, oy).A(r, ob, e).s(), name="left", join=names), Part(Path().M(n - o, oy).A(r, n - ob, e, sweep=0).s(), name="right", join=names),
            Part(Path().M(i, 1.5).A(q, ib, e).s(), name="blade0", acc=True, join=names), Part(Path().M(n - i, 1.5).A(q, n - ib, e, sweep=0).s(), name="blade1", acc=True, join=names)]


@glyph("ClothesHanger", "a clothes hanger", styles=RA, offcentre=True)
def hanger(n):
    c, y, b, r = S(n, (7.5, 8.5, 14.5, 2), (9.5, 10.5, 18.5, 3))
    return [Part(Path().M(c - r, 1.5 + r).A(r, c, 1.5 + r + r, large=1).V(y).s(), name="hook", acc=True, join=("bar",)),
            Part(poly([(c, y), (n - 2.5, b), (1.5, b)], closed=True, r={1: 0.5, 2: 0.5}), name="bar", closed=True, join=("hook",))]


@glyph("Fireplace", "a fireplace", styles=RA)
def fireplace(n):
    e, c = n - 1.5, n / 2
    y, x = 2.5, 2.5
    a, t = S(n, (4.5, 6.5), (5.5, 7.5))
    f, q = S(n, (8, 2), (10, 2.5))
    b = e
    return [wire("shelf", (1.5, y), (e, y), join=("left", "right")), wire("left", (x, y), (x, e), join=("shelf", "foot0")), wire("right", (n - x, y), (n - x, e), join=("shelf", "foot1")),
            Part(poly([(a, e), (a, t), (n - a, t), (n - a, e)], r=0.5), name="mouth", join=("foot0", "foot1")), wire("foot0", (x, e), (a, e), join=("left", "mouth")), wire("foot1", (n - a, e), (n - x, e), join=("right", "mouth")),
            Part(S(n, "M8.5 8C8.5 9.7 10 10.6 10 13A2 2 0 0 1 8 15A2 2 0 0 1 6 13C6 11.9 6.2 11.2 6.6 10.6C6.7 11.5 7 11.9 7.5 11.9C8.1 10.8 7.6 9.4 8.5 8Z", "M10.5 9C10.5 11.2 13 12.4 13 16A3 3 0 0 1 10 19A3 3 0 0 1 7 16C7 14.4 7.3 13.4 7.9 12.6C8 13.8 8.5 14.4 9.2 14.4C10.1 13 9.3 11 10.5 9Z"), role="solid", name="flame", acc=True)]


@glyph("Dishwasher", "a dishwasher", styles=RA)
def dishwasher(n):
    e, t = n - 1.5, 5.5
    y0, y1 = S(n, (7.5, 11.5), (8.5, 14.5))
    return [frame(n, "bar"), wire("bar", (1.5, t), (e, t), join=("frame",)), sq((3, 3, 5, 4) if n == 16 else (4, 3, 6, 4), "knob"),
            *[wire(f"plate{i}", (x, y0), (x, y1), acc=True, join=("rack",)) for i, x in enumerate(S(n, (4.5, 7.5, 10.5), (5.5, 8.5, 11.5, 14.5)))], wire("rack", (S(n, 3.5, 4.5), y1), (S(n, 11.5, 15.5), y1), acc=True, join=tuple(f"plate{i}" for i in range(4)))]


@glyph("Balcony", "a balcony", styles=RA)
def balcony(n):
    e = n - 1.5
    a, y = S(n, (4.5, 9.5), (5.5, 11.5))
    posts = S(n, (5.5, 10.5), (6.5, 13.5))
    return [Part(poly([(a, y - 2), (a, 1.5), (n - a, 1.5), (n - a, y - 2)], r=0.5), name="door"), bx((1.5, y, e, e), "rail", 1.0, acc=True, fill=False, join=("post0", "post1")), *[wire(f"post{i}", (x, y), (x, e), acc=True, join=("rail",)) for i, x in enumerate(posts)]]


@glyph("SerialPort", "a serial port", styles=RA)
def serial(n):
    y0, y1, k = S(n, (3.5, 12.5, 2), (5.5, 14.5, 3))
    e = n - 1.5
    top, low = S(n, ((5, 8, 11), (6.5, 9.5)), ((6, 10, 14), (8, 12)))
    low = S(n, (6, 10), (8, 12))
    r0, r1 = S(n, (6, 10), (8, 12))
    m = y0 + S(n, 2, 2)
    return [Part(poly([(1.5, y0), (e, y0), (e, m), (e - k, y1), (1.5 + k, y1), (1.5, m)], closed=True, r={0: 1.0, 1: 1.0, 3: 1.0, 4: 1.0}), name="case", closed=True), *[sq((x - 1, r0 - 1, x + 1, r0 + 1), f"top{i}", acc=True) for i, x in enumerate(top)],
            *[sq((x - 1, r1 - 1, x + 1, r1 + 1), f"low{i}", acc=True) for i, x in enumerate(low)]]


@glyph("DataSunburst", "a sunburst chart", styles=RA)
def sunburst(n):
    c, a, b = n / 2, S(n, 3.5, 4.5), n / 2 - 1.5
    g, h = S(n, (20, 11), (16, 9))
    inner = ((270, 90), (90, 200), (200, 270))
    outer = ((270, 320), (320, 30), (30, 90), (90, 160))
    return [dot(c, c, 1, "middle"), *[Part(arc(c, c, a, u + g, (v - g) % 360), name=f"inner{i}") for i, (u, v) in enumerate(inner)], *[Part(arc(c, c, b, u + h, (v - h) % 360), name=f"outer{i}", acc=True) for i, (u, v) in enumerate(outer)]]


@glyph("Scales", "scales", styles=RA, offcentre=True)
def scales(n):
    c, k, y, w, r = S(n, (7.5, 4, 9.5, 2, 2), (9.5, 5, 11.5, 3, 3))
    e = n - 1.5
    names = ("post", "beam", "foot", "cords0", "cords1", "pan0", "pan1")
    out = [wire("post", (c, 1.5), (c, e), join=names), wire("beam", (c - k, 3.5), (c + k, 3.5), join=names), wire("foot", (c - 3, e), (c + 3, e), join=names)]
    for i, x in enumerate((c - k, c + k)):
        out += [Part(poly([(x - w, y), (x, 3.5), (x + w, y)]), name=f"cords{i}", acc=True, join=names), Part(Path().M(x - w, y).A(r, x + w, y, sweep=0, ry=r + 1).Z().s(), name=f"pan{i}", acc=True, closed=True, join=names)]
    return out


@glyph("Classification", "things sorted by kind", styles=RA)
def classes(n):
    c, e = n / 2, n - 1.5
    q, m = S(n, (2.5, 7.5), (3.5, 10))
    a = S(n, 4, 5)
    r = S(n, 2.5, 3.5)
    y = e - r
    m = S(n, 7.5, 9.5)
    return [bx((c - r, 1.5, c + r, 1.5 + S(n, 4, 5)), "top", 0.5, join=("stem",)), wire("stem", (c - 0.5, 1.5 + S(n, 4, 5)), (c - 0.5, m), join=("top", "arms")),
            wire("arms", (1.5 + S(n, 2, 3), m), (e - S(n, 2, 3), m), join=("stem",)), ring(1.5 + r, y, r, "ball", acc=True), bx((e - 2 * r, y - r, e, e), "wedge", 0, acc=True)]


@glyph("Stethoscope", "a stethoscope", styles=RA)
def stethoscope(n):
    a, b, y, q = S(n, (1.5, 7.5, 5.5, 3), (1.5, 9.5, 6.5, 4))
    x, z, r = S(n, (12.5, 5.5, 2), (15.5, 6.5, 3))
    m, e = (a + b) / 2, n - 1.5
    k = (x - m) / 2
    return [Part(Path().M(a + 1, 1.5).H(a).V(y).A(q, b, y, sweep=0).V(1.5).H(b - 1).s(), name="ears", join=("tube",)), Part(Path().M(m, y + q).V(e - k).A(k, x, e - k, sweep=0).V(z + r).s(), name="tube", join=("ears", "bell")), ring(x, z, r, "bell", acc=True, join=("tube",))]


@glyph("Patch", "a plaster", styles=RA)
def patch(n):
    e, a, t, u = n - 1.5, *S(n, (6.5, 2, 6), (8.5, 3, 7))
    q = n - a
    c = n / 2
    k = e - q
    return [Part(poly([(q, 1.5), (e, 1.5 + k), (1.5 + k, e), (1.5, q)], closed=True, r=2.0), name="strip", closed=True, join=("edge0", "edge1")), wire("edge0", (q - t, 1.5 + t), (e - t, 1.5 + k + t), join=("strip",)), wire("edge1", (q - u, 1.5 + u), (e - u, 1.5 + k + u), join=("strip",)),
            sq((c - 1, c - 1, c + 1, c + 1), "pad", acc=True)]


@glyph("Whiteboard", "a whiteboard", styles=RA)
def whiteboard(n):
    e, b = n - 1.5, S(n, 10.5, 13.5)
    m, k = S(n, (6.5, 2), (8, 2.5))
    pts = S(n, [(4.5, 7.5), (6.5, 5.5), (8.5, 7.5), (10.5, 5.5)], [(5.5, 9.5), (8.5, 6.5), (11.5, 9.5), (14.5, 6.5)])
    d = e - b
    return [bx((1.5, 1.5, e, b), "board", 1.0, join=("leg0", "leg1")), wire("leg0", (S(n, 6.5, 7.5), b), (S(n, 6.5, 7.5) - d, e), join=("board",)), wire("leg1", (n - S(n, 6.5, 7.5), b), (n - S(n, 6.5, 7.5) + d, e), join=("board",)), Part(poly(pts), name="drawing", acc=True)]


@glyph("Beach", "a sunshade on the beach", styles=RA, offcentre=True)
def beach(n):
    c, r, (a, w, h), p = S(n, (6, 4.5, (6.5, 4, 3), 11.2), (7, 5.5, (8.5, 5, 4), 14.9))
    g = r * 0.7071
    return [Part(Path().M(c - g, c + g).A(r, c + g, c - g).Z().s(), name="shade", acc=True, closed=True, join=("pole",)), wire("pole", (c, c), (p, p), join=("shade", "sand")), Part(Path().M(a, n - 1.5).A(w, n - 1.5, n - 1.5, ry=h).Z().s(), name="sand", closed=True, join=("pole",))]


@glyph("Paw", "a paw", styles=RA)
def paw(n):
    c, r = n / 2, S(n, 1.5, 2)
    toes = S(n, ((2.5, 7.5), (5.5, 2.5), (10.5, 2.5), (13.5, 7.5)), ((3, 8), (7, 3), (13, 3), (17, 8)))
    x, y, b = S(n, (3.5, 11, 14.5), (4.5, 13.5, 18.5))
    return [*[dot(u, v, r, f"toe{i}") for i, (u, v) in enumerate(toes)], Part(Path().M(c - x, S(n, 12, 15.5)).C(c - x, S(n, 10.5, 13.5), c - 1.5, S(n, 7.5, 9), c, S(n, 7.5, 9)).C(c + 1.5, S(n, 7.5, 9), c + x, S(n, 10.5, 13.5), c + x, S(n, 12, 15.5)).A(S(n, 2.5, 3), c + x - S(n, 2.5, 3), b).H(c - x + S(n, 2.5, 3)).A(S(n, 2.5, 3), c - x, S(n, 12, 15.5)).Z().s(), name="pad", acc=True, closed=True)]


@glyph("SelectObjectSkew", "slant an object", styles=RA)
def skew(n):
    e, k, y = n - 2.5, S(n, 4, 5), 2.5
    pts = [(2.5 + k, y), (e, y), (e - k, n - y), (2.5, n - y)]
    names = tuple(f"grip{i}" for i in range(4))
    return [Part(poly(pts, closed=True), name="shape", closed=True, join=names), *[sq((x - 1.5, v - 1.5, x + 1.5, v + 1.5), f"grip{i}", acc=True, join=("shape",)) for i, (x, v) in enumerate(pts)]]


@glyph("LineStyleSketch", "lines of several kinds, one drawn by hand", styles=RA)
def sketch(n):
    e = n - 1.5
    a, b, c = S(n, (2.5, 6.5, 12.5), (3.5, 8.5, 15.5))
    pts = S(n, [(1.5, 12.5), (3.5, 10.5), (6.5, 13.5), (9.5, 10.5), (12.5, 13.5), (14.5, 11.5)], [(1.5, 15.5), (4.5, 12.5), (8.5, 16.5), (12.5, 12.5), (16.5, 16.5), (18.5, 14.5)])
    return [wire("whole", (1.5, a), (e, a)), *[wire(f"dash{i}", (x, b), (x + S(n, 2, 3), b)) for i, x in enumerate(S(n, (1.5, 6.5, 12.5)[:2] + (12.5,), (1.5, 8.5, 15.5)))], Part(poly(pts, r=1.0), name="hand", acc=True)]


@glyph("TablePicnic", "a picnic table", styles=RA)
def picnic(n):
    e, y, m, b = n - 1.5, *S(n, (3.5, 8.5, 13.5), (4.5, 10.5, 16.5))
    a, k = S(n, (6.5, 4), (7.5, 4))
    d = S(n, 3, 4)
    return [wire("top", (S(n, 3.5, 4.5), y), (n - S(n, 3.5, 4.5), y), join=("leg0", "leg1")), wire("seat", (1.5, m), (e, m), acc=True, join=("leg0", "leg1")), wire("leg0", (a, y), (a - d, b), join=("top", "seat")), wire("leg1", (n - a, y), (n - a + d, b), join=("top", "seat"))]


@glyph("LocationRipple", "a place that sends out waves", styles=RA)
def ripple(n):
    c, cy, r, tip = S(n, (8, 5, 3.5, 11.5), (10, 6, 4.5, 14.5))
    lt, rt = glyphs2.tangent_pts((c, tip), (c, cy), r)
    e, y, h = n - 1.5, S(n, 11.5, 14.5), S(n, 3, 4)
    return [Part(Path().M(*lt).A(r, *rt, large=1).L(c, tip).Z().s(), name="pin", closed=True), dot(c, cy, 1, "hole"),
            Part(Path().M(S(n, 3.5, 4.5), S(n, 9.5, 12)).C(1.5, S(n, 10, 12.8), 1.5, S(n, 11, 14), 1.5, y).A(c - 1.5, e, y, sweep=0, ry=h).C(e, S(n, 11, 14), e, S(n, 10, 12.8), n - S(n, 3.5, 4.5), S(n, 9.5, 12)).s(), name="wave", acc=True)]


@glyph("VehicleTractor", "a tractor", styles=RA, offcentre=True)
def tractor(n):
    e = n - 1.5
    x, y, r = S(n, (5, 11, 3.5), (6.5, 13.5, 5))
    u, v, q = S(n, (12.5, 12.5, 2), (16, 16, 2.5))
    a, b, h = S(n, (3.5, 8.5, 5.5), (4.5, 10.5, 6.5))
    return [ring(x, y, r, "big", acc=True, join=("body",)), dot(x, y, 1 if n == 16 else 1.5, "hub", acc=True), ring(u, v, q, "small", acc=True, join=("body",)),
            Part(poly([(a, y - r - 2), (a, 1.5), (b, 1.5), (b, h), (e - 1, h), (e - 1, v - q - 2)], r=0.5), name="body")]


@glyph("BuildingMosque", "a mosque", styles=RA)
def mosque(n):
    e = n - 1.5
    a, y = S(n, (6.5, 8.5), (6.5, 10.5))
    c = (a + e) / 2
    r = S(n, 3, 5)
    t = S(n, 4.5, 5.5)
    return [bx((a, y, e, e), "hall", 0, join=("dome", "door")), Part(Path().M(c - r, y).A(r, c + r, y).s(), name="dome", join=("hall", "tip")), wire("tip", (c, 1.5), (c, y - r), join=("dome",)),
            Part(poly([(1.5, e), (1.5, t), (3, t - 1.5), (4.5, t), (4.5, e)]), name="tower", join=("sill",)), wire("sill", (1.5, e), (4.5, e), join=("tower",)),
            Part(Path().M(c - S(n, 1.5, 2.5), n - 1).V(n - S(n, 3, 5)).A(S(n, 1.5, 2.5), c + S(n, 1.5, 2.5), n - S(n, 3, 5)).V(n - 1).Z().s(), role="solid", name="door", acc=True, join=("hall",))]


@glyph("AnimalTurtle", "a turtle", styles=RA, offcentre=True)
def turtle(n):
    y, a, b, h = S(n, (11.5, 1.5, 9.5, 7), (14.5, 1.5, 11.5, 9))
    w, q = (b - a) / 2, S(n, 1.5, 2)
    x, v = S(n, (13, 6), (16.5, 7.5))
    return [Part(Path().M(a, y).A(w, b, y, ry=h).Z().s(), name="shell", acc=True, closed=True, join=("neck", "leg0", "leg1")), ring(x, v, q, "head", join=("neck",)),
            Part(poly([(b, y), S(n, (12.5, 11.5), (15.5, 14.5)), S(n, (12.5, 7.5), (15.5, 9.5))], r=S(n, 1.5, 2)), name="neck", join=("shell", "head")),
            *[sq((u - 1, y + 0.5, u + 1, y + S(n, 2.5, 3.5)), f"leg{i}", join=("shell", "neck")) for i, u in enumerate(S(n, (4, 8), (4, 9)))]]


@glyph("SportHockey", "a hockey stick and a puck", styles=RA)
def hockey(n):
    e = n - 1.5
    x, y = S(n, (11.5, 11.5), (14.5, 14.5))
    k = S(n, 9, 12)
    return [Part(poly([(e, 1.5), (S(n, 5.5, 6.5), S(n, 10.5, 13.5)), (1.5, S(n, 10.5, 13.5)), (1.5, e), (S(n, 6.5, 8.5), e), (S(n, 8.5, 10.5), e - 2)], r={1: 0.5}), name="stick"), Part(rrect(S(n, 10, 13), S(n, 12, 15), n - 1, n - 1, 0.5), role="solid", name="puck", acc=True)]


@glyph("FoodCarrot", "a carrot", styles=RA)
def carrot(n):
    x, y = S(n, (10.5, 5.5), (13.5, 6.5))
    k = S(n, 4, 5)
    a, b = (x - k, y), (x, y + k)
    names = ("leaf0", "leaf1", "root")
    return [Part(Path().M(1.5, n - 1.5).L(*a).A(S(n, 2.9, 3.6), *b).Z().s(), name="root", closed=True, join=names),
            Part(poly([(x, y - S(n, 4, 5)), (x, y), (x + S(n, 4, 5), y)]), name="leaf0", acc=True, join=names), wire("leaf1", (x, y), (x + S(n, 3, 4), y - S(n, 3, 4)), acc=True, join=names)]


@glyph("Gesture", "a movement of the hand", styles=RA)
def gesture(n):
    e, r = n - 1.5, S(n, 2.5, 3.5)
    y0 = S(n, 3, 3.5)
    y = [2.5, 2.5 + 2 * r, 2.5 + 4 * r]
    x0, x1 = 1.5 + r, e - r
    q = S(n, 1.5, 1.5)
    return [Part(Path().M(2.5, y[0]).H(x1).A(r, x1, y[1]).H(x0).A(r, x0, y[2], sweep=0).H(e - 4).s(), name="path"), dot(e - 1, y[2], q, "end", acc=True)]


@glyph("Signature", "a signature", styles=RA)
def signature(n):
    e = n - 1.5
    pts = S(n, [(6.5, 10.5), (8.5, 1.5), (9.5, 1.5), (9.5, 10.5), (12.5, 7.5), (12.5, 10.5), (14.5, 10.5)], [(7.5, 13.5), (10.5, 1.5), (11.5, 1.5), (11.5, 13.5), (15.5, 9.5), (15.5, 13.5), (18.5, 13.5)])
    a, b, u, v = S(n, (1.5, 4.5, 7.5, 10.5), (1.5, 5.5, 9.5, 13.5))
    return [wire("rule", (1.5, e), (e, e)), wire("x0", (a, u), (b, v), join=("x1",)), wire("x1", (b, u), (a, v), join=("x0",)), Part(poly(pts, r=0.5), name="ink", acc=True)]


def rune(n, dx=0):
    parts = [glyphs2.copy_part(p) for p in glyphs2.GLYPHS["Bluetooth"]["raw"](n)]
    return glyphs2.moved(parts, dx) if dx else parts


@glyph("Dentist", "a tooth", styles=RA)
def tooth(n):
    pts = S(n, [(1.5, 1.5), (5.5, 1.5), (8, 3.0), (10.5, 1.5), (14.5, 1.5), (14.5, 6.5), (12.0, 14.5), (10.0, 14.5), (9.5, 9.5), (6.5, 9.5), (6.0, 14.5), (4.0, 14.5), (1.5, 6.5)],
            [(1.5, 1.5), (7.0, 1.5), (10, 3.2), (13.0, 1.5), (18.5, 1.5), (18.5, 8.5), (15.5, 18.5), (12.5, 18.5), (12.0, 12.5), (8.0, 12.5), (7.5, 18.5), (4.5, 18.5), (1.5, 8.5)])
    return [Part(poly(pts, closed=True, r={0: 2.5, 1: 0.5, 2: 0.5, 3: 0.5, 4: 2.5, 5: 1.0, 6: 0.75, 7: 0.75, 8: 1.0, 9: 1.0, 10: 0.75, 11: 0.75, 12: 1.0}), name="tooth", closed=True),
            Part(arc(S(n, 5.5, 6.5), S(n, 5.5, 6.5), S(n, 2, 2.5), 180, 270), name="shine", acc=True)]


@glyph("Feed", "a news feed", styles=RA)
def feed(n):
    a, e = 1.5, n - 1.5
    r0, r1 = S(n, (7, 13), (9, 17))
    q = S(n, 2, 2.5)
    return [Part(circle(1 + q, n - 1 - q, q), role="solid", name="source", acc=True), Part(Path().M(a, e - r0).A(r0, a + r0, e).s(), name="wave0"), Part(Path().M(a, e - r1).A(r1, a + r1, e).s(), name="wave1")]


@glyph("SearchVisual", "search with a picture", styles=RA)
def visual(n):
    e, k = n - 1.5, S(n, 3, 4)
    x, r = S(n, (7.5, 2), (9.5, 3))
    out = [Part(poly([(u, v + s * k), (u, v), (u + t * k, v)], r=1.0), name=f"corner{i}") for i, (u, v, t, s) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (1.5, e, 1, -1), (e, e, -1, -1)))]
    g = r * 0.7071
    return out + [ring(x, x, r, "lens", acc=True, join=("grip",)), wire("grip", (x + g, x + g), (S(n, 11.5, 14.5),) * 2, acc=True, join=("lens",))]


@glyph("PlantCattail", "reeds", styles=RA)
def reeds(n):
    e, w = n - 1.5, 1.5
    a, b = S(n, (4.5, 9.5), (5.5, 11.5))
    names = ("stem0", "stem1", "leaf", "water")
    return [wire("water", (1.5, e), (e, e), join=names), *[wire(f"stem{i}", (x, y), (x, e), join=(*names, f"head{i}")) for i, (x, y) in enumerate(((a, S(n, 3.5, 4.5)), (b, 1.5)))],
            *[Part(rrect(x - w, y, x + w, y + S(n, 5, 6), 1.5), role="solid", name=f"head{i}", acc=True, join=(f"stem{i}",)) for i, (x, y) in enumerate(((a, S(n, 5, 6)), (b, S(n, 3, 3))))], Part(Path().M(e, S(n, 7.5, 9.5)).A(S(n, 8, 10), b + S(n, 2, 3), e, sweep=0).s(), name="leaf", join=names)]


@glyph("Insert", "put a line in between", styles=RA)
def insert(n):
    e, c = n - 1.5, S(n, 7.5, 9.5)
    k, x = S(n, (2, 6.5), (3, 8.5))
    return [*[wire(f"row{i}", (1.5, y), (e, y)) for i, y in enumerate(S(n, (1.5, 13.5), (2.5, 16.5)))], wire("shaft", (1.5, c), (x, c), acc=True, join=("head",)), Part(poly([(x - k, c - k), (x, c), (x - k, c + k)]), name="head", acc=True, join=("shaft",)), wire("new", (x + 3, c), (e, c))]


@glyph("Pivot", "turn a table round", styles=RA)
def pivot(n):
    e, w = n - 1.5, S(n, 3, 4)
    a, k = 1.5 + w + 2, S(n, 2, 2)
    p, q = S(n, (6.5, 12.5), (9.5, 15.5))
    names = ("turn", "head0", "head1")
    return [bx((a, 1.5, e, 1.5 + w), "columns", 0.5), bx((1.5, a, 1.5 + w, e), "rows", 0.5), Part(poly([(p, q), (q, q), (q, p)], r=1.0), name="turn", acc=True, join=names),
            Part(poly([(p + k, q - k), (p, q), (p + k, q + k)]), name="head0", acc=True, join=names), Part(poly([(q - k, p + k), (q, p), (q + k, p + k)]), name="head1", acc=True, join=names)]


@glyph("PeopleAudience", "people who watch a stage", styles=RA, offcentre=True)
def audience(n):
    e = n - 1.5
    r, y, h = S(n, (1.5, 8, 3), (2, 10.5, 4))
    out = [bx((3.5, 1.5, S(n, 12.5, 15.5), S(n, 4.5, 6.5)), "stage", 0.5, acc=True)]
    for i, x in enumerate(S(n, (3, 8, 13), (3.5, 9.5, 15.5))):
        w = S(n, 1.5, 2)
        out += [ring(x, y, r, f"head{i}"), Part(Path().M(x - w, e).V(e - S(n, 1, 1.5)).A(w, x + w, e - S(n, 1, 1.5)).V(e).s(), name=f"back{i}")]
    return out


@glyph("DocumentBroken", "a document that is damaged", styles=RA)
def broken(n):
    a, b, y, k = S(n, (3.5, 12.5, 5.5, 3), (3.5, 16.5, 6.5, 4))
    b = S(n, 12.5, 15.5)
    e, q = n - 1.5, 3
    edge = [(b, y), (b - k, y + k), (b - 2 * k, y), (a, y + k)]
    return [Part(poly([(a, 1.5), (b, 1.5), *edge], closed=True, r={0: 0.5, 1: 0.5}), name="upper", closed=True), Part(poly([(a, e), (b, e), *[(x, v + q) for x, v in edge]], closed=True, r={0: 0.5, 1: 0.5}), name="lower", acc=True, closed=True)]
