"""The second part of the set: layouts, devices and plain signs, the forty-ninth batch."""
from core import Part, circle, poly
from glyphs2 import S, bx, sq
from more import glyph, with_mark
from more_arrows import RA, RFA
from more_nodes import wire

glyph("FormSparkle", "a suggested form", styles=RFA, offcentre=True)(with_mark("Form", "sparkle"))


@glyph("LayoutDynamic", "a layout that fits itself", styles=RA)
def dynamic(n):
    e, a, b = n - 1.5, *S(n, (8.5, 5.5), (10.5, 7.5))
    return [bx((1.5, 1.5, a - 2, e), "tall", 1.0, acc=True), bx((a, 1.5, e, b), "low", 1.0), bx((a, b + 2, e, e), "rest", 1.0)]


@glyph("LayoutInfographic", "a layout with a picture and words", styles=RA)
def infographic(n):
    e, a = n - 1.5, S(n, 6.5, 8.5)
    out = [bx((1.5, 1.5, a, a), "one", 1.0, acc=True), bx((1.5, n - a, a, e), "two", 1.0, acc=True)]
    for i, y in enumerate((2.5, a - 1, n - a + 1, n - 2.5)):
        out.append(wire(f"row{i}", (a + 3, y), (e if i % 2 == 0 else e - 2, y)))
    return out


@glyph("Cone", "a cone", styles=RA)
def cone(n):
    c, e, w = n / 2, n - 1.5, S(n, 2.5, 3.5)
    y = S(n, 5.5, 7.5)
    return [bx((1.5, e - 3, n - 1.5, e), "foot", 0.5, join=("body",)), Part(poly([(c - w - 2, e - 3), (c - 1.5, 1.5), (c + 1.5, 1.5), (c + w + 2, e - 3)], r=0.5), name="body", join=("foot", "band")), wire("band", (c - w, y + 1), (c + w, y + 1), acc=True, join=("body",))]


@glyph("PositionToBack", "put behind the others", styles=RA)
def toback(n):
    e, a, b = n - 1.5, *S(n, (6.5, 9.5), (8.5, 11.5))
    return [bx((1.5, 1.5, a, a), "one", 1.0), bx((b, b, e, e), "two", 1.0), Part(poly([(b - 1, 3.5), (n - 3.5, 3.5), (n - 3.5, a + 1)], r=0.5), name="up", acc=True), Part(poly([(3.5, b - 1), (3.5, n - 3.5), (a + 1, n - 3.5)], r=0.5), name="low", acc=True)]


@glyph("PhonePagination", "pages on a phone", styles=RA)
def pagination(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    c, y = n / 2, n - 4
    return [bx((a, 1.5, b, n - 1.5), "phone", 1.0), *[sq((x - 1, y - 1, x + 1, y + 1), f"dot{i}", acc=True) for i, x in enumerate((c - 2, c + 2))]]


@glyph("BreakoutRoom", "smaller rooms beside the big one", styles=RA)
def breakout(n):
    e = n - 1.5
    a, b = S(n, (8.5, 6.5), (10.5, 8.5))
    w = S(n, 5.5, 7.5)
    return [bx((1.5, 1.5, e, b), "big", 1.0), bx((1.5, n - w, S(n, 6.5, 8.5), e), "left", 1.0, acc=True), bx((n - S(n, 6.5, 8.5), n - w, e, e), "right", 1.0, acc=True)]


@glyph("ExtendedDock", "a dock along the screen", styles=RA)
def dock(n):
    a, b = S(n, (2.5, 13.5), (2.5, 17.5))
    c, y = n / 2, S(n, 10, 14)
    k = S(n, 3, 4)
    return [bx((1.5, a, n - 1.5, b), "screen", 1.0), *[sq((x - 1, y - 1, x + 1, y + 1), f"app{i}", acc=True) for i, x in enumerate((c - k, c, c + k))]]


@glyph("TabDesktopNewPage", "a new page in a tab", styles=RA)
def newpage(n):
    e, t = n - 1.5, S(n, 5.5, 6.5)
    m, y, k = S(n, 7.5, 9.5), S(n, 9.5, 12.5), S(n, 2, 3)
    return [bx((1.5, 1.5, e, e), "frame", 1.0, join=("bar",)), wire("bar", (1.5, t), (e, t), join=("frame",)), wire("across", (m - k, y), (m + k, y), acc=True, join=("down",)), wire("down", (m, y - k), (m, y + k), acc=True, join=("across",))]


@glyph("ArrowCircleDownDouble", "down two steps", styles=RA)
def double(n):
    c = n / 2
    k, a, b = S(n, (3, 6, 9), (4, 7, 11))
    out = [Part(circle(c, c, c - 1.5), name="ring")]
    for i, y in enumerate((a, b)):
        out.append(Part(poly([(c - 0.5 - k, y - 0.5), (c - 0.5, y - 0.5 + k), (c - 0.5 + k, y - 0.5)]), name=f"chevron{i}", acc=True))
    return out


@glyph("MatchAppLayout", "windows of one size", styles=RA)
def match(n):
    e = n - 1.5
    a, b, y = S(n, (6.5, 9.5, 4.5), (8.5, 11.5, 5.5))
    t, u = S(n, (2.5, 13.5), (3.5, 16.5))
    return [bx((1.5, t, a, u), "one", 1.0, join=("bar0",)), bx((b, t, e, u), "two", 1.0, acc=True, join=("bar1",)), wire("bar0", (1.5, t + 3), (a, t + 3), join=("one",)), wire("bar1", (b, t + 3), (e, t + 3), acc=True, join=("two",))]


@glyph("DualScreenTablet", "a tablet and a device of two screens", styles=RA)
def tablet(n):
    e = n - 1.5
    a, b, h = S(n, (5.5, 8.5, 4.5), (7.5, 10.5, 5.5))
    m = (b + e) / 2
    return [bx((1.5, h, a, n - h), "tablet", 1.0, acc=True), bx((b, 2.5, e, n - 2.5), "pair", 1.0, join=("fold",)), wire("fold", (m, 2.5), (m, n - 2.5), join=("pair",))]
