"""The second part of the set: the names that took the longest, the hundred and fifth batch."""
import math

from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, moved, sq
from more import glyph, ground, mark
from more_arrows import RA
from more_fair import ring
from more_finalround import lobe
from more_mixed import dot
from more_nodes import wire
from more_pairings import under
from more_sparks import sparkle
from more_wayhome import crossed


def corner(n):
    """The cross for the upper right corner."""
    return moved(crossed(n), 0, 2 - S(n, 11, 14))


@glyph("FoodChickenLeg", "a chicken leg", styles=RA, offcentre=True)
def leg(n):
    d = S(n, Path().M(5.5, 8.5).C(6.2, 7.3, 6.3, 6, 6.8, 4.8).C(7.8, 2.5, 10, 1.5, 11.7, 1.5).C(13.5, 1.5, 14.5, 2.7, 14.5, 4.4).C(14.5, 6.5, 13.2, 8.4, 11.2, 9.2).C(10, 9.7, 8.7, 9.8, 7.5, 10.5).Z(),
          Path().M(6.5, 11.5).C(7.4, 9.8, 7.6, 8.2, 8.2, 6.5).C(9.4, 3.2, 12.4, 1.5, 14.8, 1.5).C(17.2, 1.5, 18.5, 3.1, 18.5, 5.4).C(18.5, 8.4, 16.6, 10.8, 13.8, 11.9).C(12, 12.6, 10.2, 12.6, 8.5, 13.5).Z())
    (a, b, r), (c, e, _), shaft = S(n, ((2.5, 11.5, 1.5), (4.5, 13.5, 1.5), [(2.5, 11.5), (4.2, 9.8), (6.2, 11.8), (4.5, 13.5)]), ((3, 14, 2), (6, 17, 2), [(3.5, 14.5), (5.3, 12.7), (7.3, 14.7), (5.5, 16.5)]))
    return [Part(d.s(), name="meat", closed=True), dot(a, b, r, "end0", acc=True, join=("shaft", "end1")), dot(c, e, r, "end1", acc=True, join=("shaft", "end0")), Part(poly(shaft, closed=True), role="solid", name="shaft", acc=True, join=("end0", "end1"))]


@glyph("PeopleInterwoven", "people who work as one", styles=RA)
def woven(n):
    a, b, c, d = S(n, (1.5, 9.5, 6.5, 14.5), (1.5, 11.5, 8.5, 18.5))
    p, q, u, v = S(n, (5.5, 12.5, 7.5, 14.5), (6.5, 15.5, 9.5, 18.5))
    # Each body goes over the other once: where one passes under, its line stops 1 px clear on both sides.
    left = Part(poly([(c + 2, q), (b, q), (b, p), (a, p), (a, q), (c - 2, q)], r=1.0), name="body0", acc=True)
    right = Part(poly([(b - 2, u), (c, u), (c, v), (d, v), (d, u), (b + 2, u)], r=1.0), name="body1")
    return [sq(((a + b) / 2 - 1.5, 1, (a + b) / 2 + 1.5, 4), "face0", r=1.0, acc=True), sq(((c + d) / 2 - 1.5, 1, (c + d) / 2 + 1.5, 4), "face1", r=1.0), left, right]


@glyph("BrainCircuit", "a brain with a circuit", styles=RA)
def circuit(n):
    x, y0, y1, k = S(n, (8.5, 6.5, 9.5, 2), (10.5, 7.5, 12.5, 3))
    out = lobe(n, 1, False)
    for i, (y, u) in enumerate(((y0, -1), (y1, 1))):
        t = [f"{w}{i}" for w in ("run", "slope", "node")]
        out += [wire(t[0], (x, y), (x + 1, y), acc=True, join=(t[1],)), wire(t[1], (x + 1, y), (x + 2 + k, y + u * (k + 1)), acc=True, join=(t[0], t[2])), dot(x + 2 + k, y + u * (k + 1), 1.5, t[2], acc=True, join=(t[1],))]
    return moved(out, 1, 0)


@glyph("RibbonStar", "a star with its ribbon", styles=RA, offcentre=True)
def starribbon(n):
    x, y, r = S(n, (7.5, 5.4, 4.2), (9.5, 6.6, 5.4))
    pts = [(x + p * math.sin(k * math.pi / 5), y - p * math.cos(k * math.pi / 5)) for k in range(10) for p in [r * (1 if k % 2 == 0 else 0.5)]]
    a, b, k = S(n, (11.5, 14.5, 3), (13.5, 18.5, 4))
    return [Part(poly(pts, closed=True), name="star", closed=True)] + tails(x, x, a, b, k, True)


@glyph("PaintBrushSparkle", "paint it better", styles=RA)
def paintbetter(n):
    brush = mark(n, "brush")
    for p in brush:
        p.acc = False
    star = sparkle(n, S(n, 4, 5), S(n, 4, 5))
    star.acc = True
    return brush + [star]


@glyph("HandWave", "wave", styles=RA, offcentre=True)
def wave(n):
    a, b, c, d = S(n, (12.5, 1.5, 14.5, 3.5), (15.5, 1.5, 18.5, 4.5))
    return moved(ground("HandRight", n), -1, 0) + [Part(Path().M(a, b).C((a + c) / 2, b, c, (b + d) / 2, c, d).s(), name="move0", acc=True)]


def tails(a, b, t, e, k, acc=False):
    """The two ends of a ribbon, from t down to e, notched up to the columns a and b in the middle."""
    names = ("side0", "slope0", "notch", "slope1", "side1")
    ends = [((a - k, t), (a - k, e)), ((a - k, e), (a, e - k)), ((a, e - k), (b, e - k)), ((b, e - k), (b + k, e)), ((b + k, e), (b + k, t))]
    return [wire(names[i], *ends[i], acc=acc, join=tuple(q for q in names if q != names[i])) for i in range(5) if ends[i][0] != ends[i][1]]


@under("BugArrowCounterclockwise", "undo", "the bug is back")
def bugback(n):
    x, r, t, e = S(n, (5.5, 3, 4.5, 12.5), (7.5, 4, 5.5, 16.5))
    ys = S(n, (6.5, 9.5), (8.5, 11.5, 14.5))
    out = [bx((x - r, t, x + r, e), "body", 2.0, join=("horn0", "horn1", *(f"leg{i}" for i in range(6)))), wire("horn0", (x - 1, t), (x - 1 - S(n, 2, 3), 1.5), join=("body",)), wire("horn1", (x + 1, t), (x + 1 + S(n, 2, 3), 1.5), join=("body",)), wire("back", (x, t + 2), (x, e - 2))]
    for i, y in enumerate(ys):
        out += [wire(f"leg{2 * i}", (1.5, y), (x - r, y), join=("body",)), wire(f"leg{2 * i + 1}", (x + r, y), (x + r + 2, y), join=("body",))]
    return out


@glyph("ArrowShuffleOff", "in order", styles=RA, offcentre=True)
def inorder(n):
    a, b, e, k = S(n, (3.5, 11.5, 14.5, 2), (4.5, 14.5, 18.5, 3))
    x = a + b
    return [wire("slash", (1.5, 1.5), (n - 1.5, n - 1.5), acc=True), wire("tail", (1.5, b), (x - b, b), join=("rise",)), wire("rise", (x - b, b), (x - S(n, 9.5, 11.5), S(n, 9.5, 11.5)), join=("tail",)), wire("climb", (x - S(n, 5.5, 7.5), S(n, 5.5, 7.5)), (x - a, a), join=("run",)), wire("run", (x - a, a), (e, a), join=("climb", "tip")), Part(poly([(e - k, a - k), (e, a), (e - k, a + k)]), name="tip", join=("run",))]


@glyph("RibbonOff", "no award", styles=RA, offcentre=True)
def noaward(n):
    c, y, r, t, e = S(n, (6, 5, 3.5, 10.5, 14.5), (7, 7, 5.5, 14.5, 18.5))
    return [ring(c, y, r, "ring")] + tails(c - 0.5, c + 0.5, t, e, S(n, 2, 3)) + crossed(n)


@glyph("CursorHoverOff", "nothing on hover", styles=RA, offcentre=True)
def nohover(n):
    pointer = mark(n, "cursor")
    for p in pointer:
        p.acc = False
    t, b, u, v, w = S(n, (2.5, 11.5, 8.5, 6.5, 8.5), (3.5, 14.5, 11.5, 9.5, 10.5))
    return [Part(poly([(u, t), (1.5, t), (1.5, b), (v, b)], r=1.0), name="frame"), wire("side", (n - 1.5, S(n, 7.5, 8.5)), (n - 1.5, w))] + pointer + corner(n)


@under("WrenchScrewdriver", "spanner", "tools")
def tools(n):
    g, a, t = S(n, (8.5, 9.5, 13), (10.5, 11.5, 17))
    return [bx((2.5, 1.5, 6.5, g), "grip", 1.0, join=("blade",)), wire("blade", (4.5, g), (4.5, t), join=("grip", "edge")), sq((3, t, 6, n - 1), "edge", join=("blade",))]


@glyph("RectangleLandscapeSyncOff", "the picture is not kept the same", styles=RA, offcentre=True)
def nosync(n):
    ways = mark(n, "again")
    a, b = S(n, (11.5, 14.5), (13.5, 18.5))
    off = [Part(Path().M(a, 1.5).L(b, 1.5 + b - a).M(b, 1.5).L(a, 1.5 + b - a).s(), name="cross", acc=True)]
    for p in ways:
        p.acc = False
    return cut_back([bx((1.5, S(n, 2.5, 3.5), n - 1.5, S(n, 12.5, 15.5)), "frame", 1.0)], off + ways, tidy=True)


@glyph("SparkleCircleOff", "no ideas", styles=RA, offcentre=True)
def noideas(n):
    c = n / 2
    star = sparkle(n, S(n, 7, 9), S(n, 7, 9))
    star.acc = False
    return cut_back([ring(c, c, c - 1.5, "ring")], crossed(n), tidy=True) + [star]


@glyph("PersonAlertOff", "no word on someone", styles=RA, offcentre=True)
def noword(n):
    x, y, r = S(n, (4, 5, 2), (5, 6, 3))
    w, t, e = S(n, (6.5, 9.5, 14.5), (8.5, 11.5, 18.5))
    bell = moved(mark(n, "bell"), 0, -S(n, 6, 8))
    for p in bell:
        p.acc = False
    return [dot(x, y, r, "face"), Part(Path().M(1.5, e).V(t + 2).C(1.5, t, 3.5, t, 3.5, t).H(w - 2).C(w, t, w, t + 2, w, t + 2).V(e).Z().s(), name="body", closed=True)] + bell + crossed(n)


@glyph("HDROff", "HDR is off", styles=RA, offcentre=True)
def nohdr(n):
    if n == 16:
        return moved(ground("HDR", n), 0, -3) + crossed(n)
    return [wire("post0", (1.5, 1.5), (1.5, 9.5), join=("rung",)), wire("post1", (5.5, 1.5), (5.5, 9.5), join=("rung",)), wire("rung", (1.5, 5.5), (5.5, 5.5), join=("post0", "post1")),
            Part(poly([(7.5, 1.5), (11.5, 1.5), (11.5, 9.5), (7.5, 9.5)], closed=True, r={1: 1.5, 2: 1.5}), name="d", closed=True),
            Part(poly([(13.5, 9.5), (13.5, 1.5), (17.5, 1.5), (17.5, 5.5), (13.5, 5.5)], r={2: 1.0, 3: 1.0}), name="r0", join=("r1",)), wire("r1", (13.5, 5.5), (17.5, 9.5), join=("r0",))] + crossed(n)


@glyph("ScanThumbUpOff", "no scan for a thumb", styles=RA, offcentre=True)
def nothumb(n):
    thumb = S(n, [(4.5, 11.5), (4.5, 7.5), (5.5, 7.5), (7.5, 5.5), (7.5, 4.5), (8.5, 4.5), (8.5, 7.5), (11.5, 7.5), (11.5, 11.5)], [(5.5, 14.5), (5.5, 9.5), (6.5, 9.5), (8.5, 7.5), (8.5, 5.5), (10.5, 5.5), (10.5, 9.5), (14.5, 9.5), (14.5, 14.5)])
    e, k = n - 1.5, S(n, 3, 4)
    corners = [Part(poly([(x + u * k, y), (x, y), (x, y + v * k)], r=1.0), name=f"corner{i}") for i, (x, y, u, v) in enumerate(((1.5, 1.5, 1, 1), (1.5, e, 1, -1), (e, e, -1, -1)))]
    return corners + [Part(poly(thumb, closed=True), name="thumb", closed=True)] + corner(n)


@glyph("FlashOff", "no flash", styles=RA, offcentre=True)
def noflash(n):
    return cut_back(moved(ground("Flash", n), -1, 0), crossed(n), tidy=True)


@under("CubeSync", "again", "a parcel kept the same")
def cubesync(n):
    a, b, c, k = S(n, (5.5, 9.5, 13.5, 4), (6.5, 13.5, 18.5, 5))
    return [Part(poly([(1.5, a), (1.5 + k, 1.5), (b + k, 1.5), (b, a)], closed=True), name="lid", closed=True, join=("front", "side")), Part(poly([(1.5, a), (1.5, c), (b, c), (b, a)]), name="front", join=("lid", "side")), Part(poly([(b, c), (b + k, c - k), (b + k, 1.5)]), name="side", join=("lid", "front"))]


@glyph("VehicleTruckBag", "a delivery from the shop", styles=RA)
def truckbag(n):
    m, t, y, z, w = S(n, (10.5, 1.5, 11.5, 5.5, (4, 12, 13)), (12.5, 2.5, 14.5, 7.5, (5, 15, 16)))
    e = n - 1.5
    van = [bx((1.5, t, m, y), "load", 1.0, join=("cab",)), Part(poly([(m, z), (e - 2, z), (e, z + 2), (e, y), (m, y)]), name="cab", join=("load",))]
    wheels = [dot(x, w[2], 2, f"wheel{i}") for i, x in enumerate(w[:2])]
    a, q, b, f, u, v, h = S(n, (3, 6, 9, 10, 4.5, 7.5, 3.5), (3, 7, 11, 13, 5.5, 8.5, 4.5))
    parcel = [sq((a, q, b, f), "bag", acc=True, join=("bow",)), Part(poly([(u, q + 0.5), (u, h), (v, h), (v, q + 0.5)], r=1.0), name="bow", acc=True, join=("bag",))]
    return cut_back(van, wheels, tidy=True) + parcel


@glyph("HandMultipleStack", "hands one behind the other", styles=RA)
def handstack(n):
    front, back = S(n, ([(4.5, 14.5), (4.5, 5.5), (6.5, 5.5), (6.5, 3.5), (10.5, 3.5), (10.5, 8.5), (13.5, 8.5), (13.5, 10.5), (9.5, 14.5)], [(1.5, 12.5), (1.5, 3.5), (3.5, 3.5), (3.5, 1.5), (8.5, 1.5)]),
                       ([(5.5, 18.5), (5.5, 7.5), (8.5, 7.5), (8.5, 4.5), (14.5, 4.5), (14.5, 11.5), (17.5, 11.5), (17.5, 13.5), (12.5, 18.5)], [(2.5, 15.5), (2.5, 4.5), (5.5, 4.5), (5.5, 1.5), (11.5, 1.5)]))
    a, b, c, d, e = S(n, (6.5, 8.5, 5.5, 3.5, 8.5), (8.5, 11.5, 7.5, 4.5, 11.5))
    return [Part(poly(front, closed=True, r={0: 1.5, 1: 1.0, 3: 1.0, 4: 1.0, 6: 1.0, 7: 0.5}), name="hand", closed=True, acc=True, join=("finger0", "finger1")), wire("finger0", (a, c), (a, e), acc=True, join=("hand",)), wire("finger1", (b, d), (b, e), acc=True, join=("hand",)), Part(poly(back, r={1: 1.0, 3: 1.0}), name="behind")]


@glyph("Handshake", "it is agreed", styles=RA)
def agreed(n):
    left = S(n, ([(5.5, 3.5), (1.5, 3.5), (1.5, 10.5), (3.5, 10.5), (6.5, 13.5), (8.5, 13.5)],), ([(7.5, 4.5), (1.5, 4.5), (1.5, 12.5), (4.5, 12.5), (8.5, 16.5), (10.5, 16.5)],))
    right = S(n, ([(14.5, 3.5), (8.5, 3.5), (5.5, 6.5), (7.5, 8.5), (8.5, 7.5), (11.5, 10.5), (14.5, 10.5)], [(11.5, 10.5), (10.5, 11.5)]), ([(18.5, 4.5), (10.5, 4.5), (6.5, 8.5), (8.5, 10.5), (9.5, 10.5), (11.5, 8.5), (15.5, 12.5), (18.5, 12.5)], [(15.5, 12.5), (12.5, 15.5)]))
    return [Part(poly(q), name=f"left{i}", acc=True) for i, q in enumerate(left)] + [Part(poly(q, closed=i == 0), name=f"right{i}", closed=i == 0, join=(f"right{1 - i}",)) for i, q in enumerate(right)]


@glyph("AirplaneLanding", "a plane arrives", styles=RA, mirror=True)
def arriving(n):
    e = n - 1.5
    d = S(n, "M1.5 3.5L3.5 4.5L5.5 3.5L8.5 5.5L4.5 8.5L6.5 9.5L11.5 7.5L13.5 8.5C14.5 8.5 15 7.5 14 6.5L5.5 1.5L3.5 1.5Z", "M1.5 4.5L3.5 5.5L6.5 4.5L10.5 6.5L5.5 10.5L7.5 11.5L14.5 9L16.5 10C18 10.5 19 9 17.5 7.5L7.5 1.5L4.5 1.5Z")
    return [Part(d, name="plane", closed=True), wire("ground", (1.5, e), (e, e), acc=True)]
