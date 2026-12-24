"""The second part of the set: what is off, bags, brains and the last of the names, the hundred and fourth batch."""

from core import Part, Path, poly
from glyphs2 import S, cut_back, sq
from more import glyph, ground
from more_arrows import RA
from more_fair import ring
from more_nodes import wire


def bag(n):
    """A shopping bag for the lower right corner: wider at the foot, with its handle standing up."""
    e, x, y = n - 1, S(n, 8, 10), S(n, 10, 13)
    a, b, t = S(n, (9.5, 13.5, 7.5), (12.5, 16.5, 9.5))
    return [Part(poly([(x + 1, y), (e - 1, y), (e, y + 1), (e, e), (x, e), (x, y + 1)], closed=True), role="solid", name="bag", acc=True, join=("bow",)), Part(poly([(a, y + 0.5), (a, t), (b, t), (b, y + 0.5)], r=1.0), name="bow", acc=True, join=("bag",))]


@glyph("ReceiptBag", "a bag with its receipt", styles=RA, offcentre=True)
def receiptbag(n):
    b, e = S(n, (9.5, 13.5), (13.5, 17.5))
    zig = [(1.5 + 2 * i, e - 2 * (i % 2)) for i in range(S(n, 5, 7))]
    return cut_back([Part(poly([(b, e), (b, 1.5), (1.5, 1.5), *zig]), name="slip")] + [wire(f"line{i}", (3.5, y), (b - 2, y)) for i, y in enumerate(S(n, (4.5,), (4.5, 7.5)))], bag(n), tidy=True)


@glyph("FlagPridePhiladelphia", "the Philadelphia pride flag, its two stripes on top", styles=RA)
def philadelphia(n):
    e = n - 1.5
    b, bands, y = S(n, (11.5, ((3, 5), (6, 8)), 9.5), (13.5, ((3, 6), (7, 10)), 11.5))
    return [wire("pole", (1.5, 1.5), (1.5, e), join=("cloth",)), Part(poly([(1.5, 1.5), (e, 1.5), (e, b), (1.5, b)]), name="cloth", join=("pole",))] + [sq((3, u, n - 3, v), f"band{i}", acc=True) for i, (u, v) in enumerate(bands)] + [wire("field", (3.5, y), (n - 3.5, y))]


@glyph("PeopleQueue", "people in a line", styles=RA, offcentre=True)
def queue(n):
    w, k, h, t, e = S(n, (5.5, 4, 1.5, 6.5, 14.5), (7.5, 5, 1.5, 7.5, 18.5))
    x = (1.5 + w) / 2
    out = [Part(Path().M(1.5, e).V(t + 2).C(1.5, t, 3.5, t, 3.5, t).H(w - 2).C(w, t, w, t + 2, w, t + 2).V(e).Z().s(), name="body0", closed=True, acc=True)]
    for i in range(3):
        out.append(sq((x + i * k - 1.5, h - 0.5, x + i * k + 1.5, h + 2.5), f"face{i}", r=1.0, acc=i == 0))
        if i:                                           # of who stands behind, the side shows
            b = w + i * k
            out.append(Part(Path().M(b - 2, t).C(b, t, b, t + 2, b, t + 2).V(e).H(b - 2).s(), name=f"body{i}"))
    return out


def crossed(n):
    """The cross for the lower right corner: what is off, where a line from corner to corner would leave only crumbs of it."""
    a, b = S(n, (10.5, 14.5), (13.5, 18.5))
    return [Part(Path().M(a, a).L(b, b).M(b, a).L(a, b).s(), name="cross", acc=True)]


def crossed_out(base):
    """A symbol of the set with the cross in its corner."""
    return lambda n: cut_back(ground(base, n), crossed(n), tidy=True)


glyph("AnimalRabbitOff", "not fast", styles=RA, offcentre=True)(crossed_out("AnimalRabbit"))
glyph("StackOff", "not in a pile", styles=RA, offcentre=True)(crossed_out("Stack"))
glyph("VideoPersonStarOff", "no favorite caller", styles=RA, offcentre=True)(crossed_out("VideoPersonStar"))
glyph("TrophyOff", "no prize", styles=RA, offcentre=True)(crossed_out("Trophy"))
glyph("MegaphoneOff", "no news", styles=RA, offcentre=True)(crossed_out("Megaphone"))
glyph("HandRightOff", "the hand is down", styles=RA, offcentre=True)(crossed_out("HandRight"))


@glyph("GlassesOff", "no glasses", styles=RA, offcentre=True)
def noglasses(n):
    a, y, r = S(n, (4, 7, 2.5), (5, 8, 3.5))
    return cut_back([ring(a, y, r, "left"), ring(n - a, y, r, "right"), wire("bridge", (a + r + 1, y - 0.5), (n - a - r - 1, y - 0.5))], crossed(n), tidy=True)
