"""The second part of the set: paint, gears, stamps of hands and lists that are turned, the hundred and first batch."""
import math

from core import Part, Path, poly
from glyphs2 import S, _cmds, bx, cut_back, fmt, moved, sq
from more import glyph, ground, mark
from more_arrows import RA
from more_clear import cross
from more_fair import ring
from more_letters import listed
from more_nodes import wire
from more_pairings import under


def stamp(n, x, y, u=1, name="hand", acc=False):
    """A small open hand on whole pixels, 7 of 16 and 9 of 20 wide: four fingers over a palm, the thumb at the left (u=1) or at the right."""
    w, h, top, low = S(n, (7, 8, 4, 8), (9, 10, 5, 10))
    f = S(n, ((2, 3, 1), (4, 5, 0), (6, 7, 1)), ((2, 3, 1), (4, 5, 0), (6, 7, 0), (8, 9, 1)))
    pts = []
    for i, (a, b, t) in enumerate(f):
        pts += [(a, t), (b, t), (b, top)] + ([(f[i + 1][0], top)] if i + 1 < len(f) else [])
    pts = [(0, top), (1, top), (1, top + 1), (2, top + 1)] + pts
    pts[-1] = (w, low - 1)
    pts += [(w - 1, low - 1), (w - 1, low), (2, low), (2, low - 1), (1, low - 1), (1, low - 2), (0, low - 2)]
    return Part(poly([(x + (p if u > 0 else w - p), y + q) for p, q in pts], closed=True), role="solid", name=name, acc=acc)


@glyph("EmojiHand", "a face with its hand up", styles=RA, offcentre=True)
def facehand(n):
    c, r = S(n, (6.5, 5), (8, 6.5))
    w, h = S(n, (7, 8), (9, 10))
    return cut_back([ring(c, c, r, "face"), sq(S(n, (4, 4, 5, 5), (5, 6, 6, 7)), "eye0"), sq(S(n, (8, 4, 9, 5), (10, 6, 11, 7)), "eye1"), Part(poly(S(n, [(3.5, 7.5), (4.5, 8.5), (6.5, 8.5)], [(4.5, 9.5), (5.5, 10.5), (7.5, 10.5)])), name="mouth")],
                    [stamp(n, n - 1 - w, n - 1 - h, -1, "hand", True)], tidy=True)


def bucket(n, small=False):
    """A bucket on its side, seen as a square on its corner, half full, with the end of its handle, and its drop."""
    c, y, k = S(n, (5.5, 5.5, 4), (7.5, 7.5, 6)) if small else S(n, (6.5, 7.5, 5), (8.5, 9.5, 7))
    x, z = S(n, (11.5, 6), (16, 7)) if small else S(n, (13, 9), (16.5, 11))
    q = S(n, 1.5, 2)
    m = (c + y - k) / 2                                 # where the handle comes out of the side
    return [Part(poly([(c, y - k), (c + k, y), (c, y + k), (c - k, y)], closed=True), name="bucket", closed=True, join=("level", "handle")), wire("level", (c - k, y), (c + k, y), join=("bucket",)), wire("handle", (m - 2, m - 2), (m, m), join=("bucket",))], \
        Part(Path().M(x, z).C(x + q, z + q * 1.6, x + q + 0.5, z + q * 2, x + q, z + q * 2.6).C(x + q * 0.6, z + q * 3.4, x - q * 0.6, z + q * 3.4, x - q, z + q * 2.6).C(x - q - 0.5, z + q * 2, x - q, z + q * 1.6, x, z).Z().s(), role="solid", name="drop", acc=True)


@glyph("PaintBucket", "fill with paint", styles=RA)
def paint(n):
    b, drop = bucket(n)
    return b + [drop]


@glyph("ColorFill", "the colour of the fill", styles=RA)
def fillcolour(n):
    b, drop = bucket(n, True)
    drop.acc = False
    return b + [drop, sq((1, n - S(n, 3, 4), n - 1, n - 1), "colour", acc=True)]


@under("PaintBucketBrush", "brush", "paint with a brush")
def bucketbrush(n):
    return bucket(n, True)[0]


@under("HeartPulseWarning", "warn", "look at this beat")
def beatwarn(n):
    return [Part(poly(S(n, [(1.5, 6.5), (2.5, 6.5), (3.5, 2.5), (5.5, 10.5), (8.5, 4.5), (14.5, 4.5)], [(1.5, 8.5), (3.5, 8.5), (5.5, 2.5), (7.5, 13.5), (11.5, 5.5), (18.5, 5.5)])), name="beat")]


@glyph("UnfavoriteStar", "no longer a favourite", styles=RA, offcentre=True)
def unstar(n):
    c, y, r = S(n, (6.5, 9.7, 5), (8.5, 12, 7))
    pts = [(c + q * math.sin(k * math.pi / 5), y - q * math.cos(k * math.pi / 5)) for k in range(10) for q in [r * (1 if k % 2 == 0 else 0.5)]]
    return [Part(poly(pts, closed=True), name="star", closed=True)] + cross(n, x=S(n, 12.5, 15.5), y=S(n, 3.5, 4.5))


@glyph("StarArrowBack", "back to the favourites", styles=RA, mirror=True, offcentre=True)
def starback(n):
    c, y, r = S(n, (7.5, 5.4, 4.2), (9.5, 6.6, 5.4))
    pts = [(c + q * math.sin(k * math.pi / 5), y - q * math.cos(k * math.pi / 5)) for k in range(10) for q in [r * (1 if k % 2 == 0 else 0.5)]]
    z, a, k = S(n, (12.5, 1.5, 2), (15.5, 1.5, 3))
    return [Part(poly(pts, closed=True), name="star", closed=True), wire("way", (a, z), (n - 1.5, z), acc=True, join=("tip",)), Part(poly([(a + k, z - k), (a, z), (a + k, z + k)]), name="tip", acc=True, join=("way",))]


@glyph("SettingsCogMultiple", "several settings", styles=RA)
def cogs(n):
    first = mark(n, "gear")
    k = S(n, 7, 9)
    second = moved(mark(n, "gear"), -k, -k)
    for p in second:
        p.name, p.acc, p.join = "first " + p.name, False, tuple("first " + j for j in p.join)
    return second + first


@glyph("BowlSalad", "a bowl of salad", styles=RA)
def salad(n):
    e = n - 1.5
    y = S(n, 8.5, 10.5)
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    k = S(n, 5, 7)
    x0, x1 = S(n, (2, 9), (2, 11))
    z = y - 1.5
    def leaf(x, u, name, acc):
        k = S(n, 5, 7) - (u < 0) * S(n, 1, 2)
        return Part(Path().M(x if u > 0 else x + k, z - k).H(x + k / 2).C(x + k, z - k, x + k, z - k / 2, x + k, z - k / 2).V(z).H(x + k / 2).C(x, z, x, z - k / 2, x, z - k / 2).Z().s() if u > 0 else
                    Path().M(x + k, z - k).V(z - k / 2).C(x + k, z, x + k / 2, z, x + k / 2, z).H(x).V(z - k / 2).C(x, z - k, x + k / 2, z - k, x + k / 2, z - k).Z().s(), role="solid", name=name, acc=acc)
    return [Part(Path().M(1.5, y).H(e).C(e, y + S(n, 4, 5), b, e, b - 1, e).H(a + 1).C(a, e, 1.5, y + S(n, 4, 5), 1.5, y).Z().s(), name="bowl", closed=True), leaf(S(n, 3, 3), 1, "leaf0", True), leaf(S(n, 9, 11), -1, "leaf1", False)]


@glyph("New", "new", styles=RA, offcentre=True)
def newseal(n):
    c, a, b = S(n, (7.5, 4, 2), (9.5, 5, 3))             # a square with a point on each side
    side = [(-a, -a), (-b, -a), (0, -a - b), (b, -a)]
    pts = []
    for _ in range(4):
        pts += side
        side = [(-y, x) for x, y in side]
    return [Part(poly([(c + x, c + y) for x, y in pts], closed=True), name="seal", closed=True), wire("across", (c - b, c), (c + b, c), acc=True, join=("rise",)), wire("rise", (c, c - b), (c, c + b), acc=True, join=("across",))]


@glyph("PuzzleCubePiece", "one piece of the cube", styles=RA)
def cubepiece(n):
    w, g = S(n, (3, 5), (3, 7))
    out = []
    for i in range(3):
        for j in range(3):
            x, y = 1.5 + j * g, 1.5 + i * g
            out.append(sq((x - 0.5, y - 0.5, x + w + 0.5, y + w + 0.5), "piece", r=0.5, acc=True) if (i, j) == (1, 1) else bx((x, y, x + w, y + w), f"cell{i}{j}", 0.5))
    return out


@glyph("CallChevronDownCircle", "more for the call, in a ring", styles=RA, offcentre=True)
def callmore(n):
    c, r, k = S(n, (11.5, 3.5, 1), (14.5, 4.5, 2))
    y = c + 1
    return cut_back(ground("Phone", n), [Part(Path().M(c - r, c).A(r, c, c - r).A(r, c + r, c).A(r, c, c + r).A(r, c - r, c).Z().s(), role="solid", name="disc", acc=True)], tidy=True) + [Part(poly([(c - k, y - k), (c, y), (c + k, y - k)]), name="chevron", hole=True)]


@glyph("MailReadBriefcase", "mail from work that is read", styles=RA, offcentre=True)
def workread(n):
    a, b, y, e = S(n, (1.5, 13.5, 4.5, 13.5), (1.5, 17.5, 6.5, 17.5))
    c = (a + b) / 2
    k = c - a
    h = S(n, 3, 5)
    out = [Part(poly([(a, y), (c, y - h), (b, y), (b, e), (a, e)], closed=True, r={3: 1.0, 4: 1.0}), name="letter", closed=True, join=("flap",)), Part(poly([(a, y), (c, y + k), (b, y)]), name="flap", join=("letter",))]
    return cut_back(out, mark(n, "case"), tidy=True) + ([wire("side", (b, y), (b, y + 1), join=("letter",))] if n == 16 else [])


@glyph("ShieldPersonAdd", "protect one more person", styles=RA, offcentre=True)
def shieldmore(n):
    c, m, e = S(n, (7, 8.5, 14.5), (8, 10.5, 18.5))
    b = 2 * c - 1.5
    face = S(n, 5, 6)
    return cut_back([Part(Path().M(1.5, 3.5).L(c, 1.5).L(b, 3.5).V(m).C(b, m + 3, c + 2, e - 1, c, e).C(c - 2, e - 1, 1.5, m + 3, 1.5, m).Z().s(), name="shield", closed=True)], mark(n, "plus"), tidy=True) + \
        [sq((c - 1, face - 1, c + 1, face + 1), "head", r=0.5), sq((c - 2, face + 2, c + 2, face + S(n, 4, 5)), "body", r=0.5)]


def quarter(parts, n, right=True):
    """The same parts, turned a quarter about the middle of the grid."""
    at = (lambda x, y: (n - y, x)) if right else (lambda x, y: (y, n - x))
    for p in parts:
        out, x, y, first = [], 0, 0, (0, 0)
        for c, a in _cmds(p.d):
            if c == "Z":
                (x, y), new = first, "Z"
            elif c in "HV":
                x, y = (a[0], y) if c == "H" else (x, a[0])
                new = "L" + " ".join(fmt(v) for v in at(x, y))
            elif c == "A":
                x, y = a[5], a[6]
                new = "A" + " ".join(fmt(v) for v in (a[1], a[0], a[2], a[3], a[4], *at(x, y)))
            else:
                x, y = a[-2], a[-1]
                new = c + " ".join(fmt(v) for i in range(0, len(a), 2) for v in at(a[i], a[i + 1]))
            first = (x, y) if c == "M" else first
            out.append(new)
        p.d = "".join(out)
    return parts


@glyph("TextNumberList90", "a list with numbers, turned to the right", styles=RA, mirror=True, offcentre=True)
def list90(n):
    return quarter(listed(n, "12"), n)


@glyph("TextNumberList270", "a list with numbers, turned to the left", styles=RA, mirror=True, offcentre=True)
def list270(n):
    return quarter(listed(n, "12"), n, right=False)


@glyph("TrophyLock", "a prize that is not yours yet", styles=RA)
def locked(n):
    a, b, y, e = S(n, (4.5, 11.5, 9.5, 14.5), (5.5, 14.5, 12.5, 18.5))
    c = n / 2
    cup = Part(poly([(a, 1.5), (b, 1.5), (b, y), (a, y)], closed=True, r={2: 1.5, 3: 1.5}), name="cup", closed=True, join=("left", "right", "stem"))
    sides = [Part(poly([(x, 3.5), (z, 3.5), (z, y - 3), (x, y - 3)], r=1.0), name=name, join=("cup",)) for name, x, z in (("left", a, 1.5), ("right", b, n - 1.5))]
    bow = Part(poly(S(n, [(6.5, 6), (6.5, 3.5), (9.5, 3.5), (9.5, 6)], [(8.5, 7), (8.5, 3.5), (11.5, 3.5), (11.5, 7)]), r=1.0), name="bow", acc=True, join=("body",))
    return [cup, *sides, sq((c - 1, y, c + 1, e), "stem", join=("cup", "foot")), wire("foot", (a, e), (b, e), join=("stem",)), sq(S(n, (6, 6, 10, 8), (7, 7, 13, 11)), "body", acc=True, join=("bow",)), bow]
