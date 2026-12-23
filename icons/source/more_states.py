"""The second part of the set: who is there, rows and frames, gestures, and small things of their own, the twenty-eighth batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, il, sq
from more import glyph
from more_arrows import RA, RFA, R, arrow
from more_inside import inside
from more_nodes import wire
from more_rooms import question
from more_ways import tip

RF = ("regular", "filled")


# ---------------------------------------------------------------- who is there
def ring(n, *held, name="ring"):
    return [Part(circle(n / 2, n / 2, (n - 3) / 2), name=name, fill=True, closed=True), *held]


def seen(name, *pts, **kw):
    return Part(poly(pts, r=0), name=name, inner=True, acc=True, **kw)


@glyph("PresenceAway", "somebody is away", styles=RFA)
def away(n):
    x, a, y, e = S(n, (7.5, 4.5, 8.5, 10.5), (9.5, 5.5, 10.5, 13.5))
    return ring(n, seen("hands", (x, a), (x, y), (e, y)))


@glyph("PresenceDnd", "somebody wants no calls", styles=RFA)
def dnd(n):
    a, y = S(n, (4, 7), (5, 9))
    return ring(n, sq((a, y, n - a, y + 2), "bar", acc=True))


@glyph("PresenceOOF", "somebody is out of the office", styles=RFA, mirror=True)
def oof(n):
    a, k = S(n, (4.5, 3), (5.5, 4))
    y = n / 2 - 0.5
    return ring(n, *arrow([(n - a, y), (a, y)], k, acc=True, inner=True))


@glyph("PresenceUnknown", "nobody knows whether they are there", styles=RFA)
def unknown(n):
    return ring(n, *inside(question(n), n / 2, n / 2))


@glyph("PresenceTentative", "somebody may be there", styles=RFA)
def tentative(n):
    m, k = n / 2, S(n, 2.5, 3.5)
    return ring(n, seen("a", (m - k - 1, m + k - 1), (m + k - 1, m - k - 1)), seen("b", (m - k + 1, m + k + 1), (m + k + 1, m - k + 1)))


# ---------------------------------------------------------------- rows, frames and what fits them
def bars_between(n, turn, out):
    """Two bars with room round them, or that fill the room between the two edges."""
    y0, y1 = S(n, (4, 12), (5, 15))
    xs = (S(n, ((4, 6), (10, 12)), ((4, 8), (12, 16))) if turn else S(n, ((3, 7), (9, 13)), ((4, 8), (12, 16)))) if out else S(n, ((3, 7), (9, 13)), ((3, 9), (11, 17)))
    f = (lambda x, y: (y, x)) if turn else (lambda x, y: (x, y))
    edges = [Part(poly([f(x, 1.5), f(x, n - 1.5)]), name=f"edge{i}") for i, x in enumerate((1.5, n - 1.5))]
    return edges + [sq((*f(a, y0), *f(b, y1)), f"bar{i}", inner=False, acc=True) for i, (a, b) in enumerate(xs)]


glyph("AlignSpaceAroundHorizontal", "as much room round each, across", styles=RA)(lambda n: bars_between(n, False, True))
glyph("AlignSpaceAroundVertical", "as much room round each, down", styles=RA)(lambda n: bars_between(n, True, True))
glyph("AlignSpaceFitVertical", "fill the room, down", styles=RA)(lambda n: bars_between(n, True, False))


def film(n, on):
    """Three frames; the middle one of the view stands alone and the arrow says which is next."""
    a, k = S(n, (5.5, 3), (6.5, 4))
    e, m = n - 1.5, n / 2 - 0.5
    x = lambda v: v if on else n - v
    return [bx((min(x(1.5), x(a)), 1.5, max(x(1.5), x(a)), e), "frame", 0.5), *arrow([(x(a + 2.0), m), (x(e), m)], k, acc=True)]


glyph("NextFrame", "the next frame", styles=RFA, mirror=True)(lambda n: film(n, True))
glyph("PreviousFrame", "the frame before", styles=RFA, mirror=True)(lambda n: film(n, False))


@glyph("ContentView", "one large part and what goes with it", styles=RFA)
def content(n):
    a, y = S(n, (9, 8), (11, 10))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), sq((4, 4, a, y), "part", acc=True), *[il(4.5, n - 4.5, q, f"line{q}") for q in S(n, (11.5,), (12.5, 15.5))]]


@glyph("ContentViewGallery", "four parts of a view", styles=RFA)
def gallery(n):
    a, b = S(n, ((4, 7), (9, 12)), ((4, 9), (11, 16)))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), *[sq((x[0], y[0], x[1], y[1]), f"p{i}{j}", acc=i == j == 0) for i, x in enumerate((a, b)) for j, y in enumerate((a, b))]]


@glyph("ItemCompare", "two things beside each other", styles=RFA)
def compare(n):
    a, m, y = S(n, (5.5, 7.5, 3.5), (7.5, 9.5, 4.5))
    e = 2 * m - 1.5
    return [bx((1.5, y, a, n - y), "left", 0.5), bx((2 * m - a, y, e, n - y), "right", 0.5), wire("line", (m, 1.5), (m, n - 1.5), acc=True)]


@glyph("OrientationPortrait", "stand the page up", styles=RFA)
def portrait(n):
    a, y = S(n, (8.5, 6.5), (10.5, 8.5))
    e = n - 1.5
    k = 2
    return [bx((1.5, 1.5, a - 2, e), "page", 0.5), *arrow([(a, 3.5), (n - 3.5, 3.5), (n - 3.5, y + 1)], k, acc=True), Part(poly([(a, e), (e, e), (e, y + S(n, 4, 5))]), name="was")]


# ---------------------------------------------------------------- arrows that say where something goes
@glyph("ArrowExportUp", "send it out at the top", styles=RA)
def export_up(n):
    m, k, y = n / 2 - 0.5, S(n, 3, 4), S(n, 9.5, 11.5)
    e = S(n, 14.5, 18.5)
    return [*arrow([(m, y), (m, 1.5)], k, acc=True), Part(poly([(1.5, S(n, 6.5, 8.5)), (1.5, e), (2 * m - 1.5, e), (2 * m - 1.5, S(n, 6.5, 8.5))], r=1.0), name="tray")]


def in_edges(n, up):
    m, k, e = n / 2 - 0.5, S(n, 3, 4), n - 1.5
    f = (lambda y: n - y) if up else (lambda y: y)
    return [Part(poly([(1.5, f(1.5)), (2 * m - 1.5, f(1.5))]), name="edge"), *arrow([(m, f(4.5)), (m, f(e))], k, acc=True)]


glyph("ArrowAutofitDown", "grow down to fit", styles=RA)(lambda n: in_edges(n, False))
glyph("ArrowAutofitUp", "grow up to fit", styles=RA)(lambda n: in_edges(n, True))


@glyph("ArrowAutofitContent", "as wide as what it holds", styles=RA)
def autofit(n):
    y, a = S(n, (11.5, 1.5), (14.5, 2.5))
    e, k, h = n - 1.5, 2, S(n, 7.5, 10.5)
    return [*arrow([(1.5, y), (e, y)], k, both=True, acc=True), bx((1.5, a, e, h), "box", 0.5, fill=False)]


@glyph("ArrowReplyDown", "an answer, downwards", styles=R, offcentre=True, mirror=True)
def reply_down(n):
    a, y, k = S(n, (13.5, 10.5, 4), (16.5, 13.5, 5))
    return arrow([(a, 1.5), (a, y), (2.5, y)], k, r=S(n, 3, 4))


@glyph("ArrowExpandAll", "open all of them", styles=R)
def expand_all(n):
    k = S(n, 4, 5)
    m, a, b = n / 2 - 0.5, S(n, 5.5, 6.5), S(n, 9.5, 12.5)
    return [Part(poly([(m - k, a), (m, a - k), (m + k, a)], r=0), name="up"), Part(poly([(m - k, b), (m, b + k), (m + k, b)], r=0), name="down")]


@glyph("ArrowMoveInward", "both ways to the middle", styles=RA)
def inward(n):
    k, m = S(n, 3, 4), n / 2 - 0.5
    a = S(n, 5.5, 7.5)
    f = 2 * m
    return [*arrow([(1.5, m), (a, m)], k, i="0"), *arrow([(f - 1.5, m), (f - a, m)], k, i="1"), wire("middle", (m, 1.5), (m, f - 1.5), acc=True)]


# ---------------------------------------------------------------- small things of their own
@glyph("EqualOff", "not the same", styles=RA)
def unequal(n):
    a, b, x, m, k = S(n, (5.5, 10.5, 2.5, 8, 6.5), (6.5, 13.5, 3.5, 10, 8.5))
    f = 2 * m
    c = f - a                                              # where the slash crosses the upper line
    lines = [wire("top", (x, a), (c - 2, a)), wire("top1", (c + 2, a), (f - x, a)), wire("low", (x, b), (f - c - 2, b)), wire("low1", (f - c + 2, b), (f - x, b))]
    return [*lines, Part(poly([(m - k, m + k), (m + k, m - k)]), name="slash", acc=True)]


@glyph("FlagCheckered", "the end of a race", styles=RA, offcentre=True)
def checkered(n):
    k = S(n, 3, 4)
    e, b = 2.5 + 4 * k, 2.5 + 3 * k
    out = [wire("pole", (1.5, 1.5), (1.5, n - 1.5), join=("flag",)), Part(poly([(1.5, 1.5), (e, 1.5), (e, b), (1.5, b)], closed=True, r={1: 0.5, 2: 0.5}), name="flag", closed=True, join=("pole",))]
    return out + [sq((2 + i * k, 2 + j * k, 2 + i * k + k, 2 + j * k + k), f"c{i}{j}", inner=False, acc=True, join=("flag", "pole")) for i in range(4) for j in range(3) if (i + j) % 2 == 0]


@glyph("HomeEmpty", "a house", styles=RF)
def empty_house(n):
    m, a, y, e = S(n, (7.5, 2.5, 6.5, 13.5), (9.5, 2.5, 8.5, 17.5))
    f = 2 * m
    return [Part(poly([(m, y - (m - a)), (f - a, y), (f - a, e), (a, e), (a, y)], closed=True, r={2: 0.5, 3: 0.5}), name="house", fill=True, closed=True, join=("left", "right", "peak")), tip((m, y - (m - a)), "peak", ("house",)),
            wire("left", (a, y), (a - 1, y + 1), join=("house",)), wire("right", (f - a, y), (f - a + 1, y + 1), join=("house",))]


@glyph("PlayingCards", "a game of cards", styles=RFA)
def cards(n):
    a, b, k = S(n, (5.5, 14.5, 2), (5.5, 18.5, 3))
    x = (a + b) / 2
    return [bx((a, 1.5, b, n - 1.5), "card", 1.0), Part(poly([(a - 2, S(n, 3.5, 4.5)), (1.5, S(n, 3.5, 4.5)), (1.5, n - S(n, 3.5, 4.5)), (a - 2, n - S(n, 3.5, 4.5))], r=1.0), name="under"),
            Part(poly([(x, n / 2 - k), (x + k, n / 2), (x, n / 2 + k), (x - k, n / 2)], closed=True), role="solid", name="pip", inner=True, acc=True)]


@glyph("Mailbox", "a letter box", styles=RFA, mirror=True)
def letter_box(n):
    r, y, b = S(n, (3.5, 1.5, 10.5), (4.5, 2.5, 12.5))
    e = n - 1.5
    m = n / 2 - 0.5
    return [Part(Path().M(1.5, b - 0.5).V(y + r).A(r, 1.5 + r, y, large=0, sweep=1).H(e - r).A(r, e, y + r, large=0, sweep=1).V(b - 0.5).A(0.5, e - 0.5, b, large=0, sweep=1).H(2).A(0.5, 1.5, b - 0.5, large=0, sweep=1).Z().s(), name="box", fill=True, closed=True, join=("post",)),
            wire("post", (m, b), (m, e), join=("box",)), Part(poly([(S(n, 7.5, 9.5), y + 4), (S(n, 11.5, 14.5), y + 4), (S(n, 11.5, 14.5), y + 6)]), name="flag", inner=True, acc=True)]
