"""The second part of the set: more plain drawings of one idea each, the fifty-first batch."""
from core import Part, circle, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_nodes import wire


def frame(n, *join):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, join=join)


@glyph("WindowAd", "a window with a price tag", styles=RA)
def windowad(n):
    e, t = n - 1.5, S(n, 4.5, 5.5)
    (a, k, b), (y0, y1) = S(n, ((3, 6, 13), (6, 12)), ((4, 8, 16), (8, 16)))
    y = (y0 + y1) / 2
    return [frame(n, "bar"), wire("bar", (1.5, t), (e, t), join=("frame",)), Part(poly([(a, y), (k, y0), (b, y0), (b, y1), (k, y1)], closed=True), role="solid", name="tag", acc=True),
            Part(S(n, "M6 8H8V10H6Z", "M8 11H10V13H8Z"), role="solid", hole=True, name="eyelet")]


@glyph("TableCellCross", "a cell where a row and a column meet", styles=RA)
def cross(n):
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    e = n - 1.5
    return [Part(poly([(a, 1.5), (b, 1.5), (b, a), (e, a), (e, b), (b, b), (b, e), (a, e), (a, b), (1.5, b), (1.5, a), (a, a)], closed=True, r=0), name="cross", join=("cell",)), bx((a, a, b, b), "cell", 0, acc=True, fill=False, join=("cross",))]


@glyph("FormMultipleCollection", "a set of forms", styles=RA)
def forms(n):
    e, t = n - 1.5, 5.5
    k = S(n, 4.5, 5.5)
    return [bx((1.5, t, e, e), "form", 1.0), wire("behind0", (3.5, t - 2), (n - 3.5, t - 2), acc=True), wire("behind1", (5.5, t - 4), (n - 5.5, t - 4), acc=True),
            wire("field0", (k, t + S(n, 3, 4)), (n - k, t + S(n, 3, 4))), wire("field1", (k, e - S(n, 3, 4)), (n - k, e - S(n, 3, 4)))]


@glyph("ShareMultiple", "share several things", styles=RA)
def share(n):
    e, c = n - 1.5, S(n, 9.5, 11.5)
    t, k = S(n, 6.5, 8.5), S(n, 2, 3)
    return [Part(poly([(1.5, S(n, 4.5, 5.5)), (1.5, e), (S(n, 11.5, 14.5), e)], r=1.0), name="behind"), Part(poly([(6.5, t), (4.5, t), (4.5, n - 4.5), (e, n - 4.5), (e, t), (n - 3.5, t)], r=1.0), name="box"),
            wire("shaft", (c, 1.5), (c, S(n, 7.5, 9.5)), acc=True, join=("head",)), Part(poly([(c - k, 1.5 + k), (c, 1.5), (c + k, 1.5 + k)]), name="head", acc=True, join=("shaft",))]


@glyph("ShiftsOpen", "a shift that is free", styles=RA)
def shiftsopen(n):
    e, t = n - 1.5, S(n, 5.5, 6.5)
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    return [bx((1.5, 2.5, e, e), "sheet", 1.0, join=("bar", "ring0", "ring1")), wire("bar", (1.5, t), (e, t), join=("sheet",)), wire("ring0", (a, 1.5), (a, 3.5), join=("sheet",)), wire("ring1", (b, 1.5), (b, 3.5), join=("sheet",)),
            bx((a, t + S(n, 2, 3), b, e - S(n, 2, 3)), "free", 0.5, acc=True)]


@glyph("CastMultiple", "show on several screens", styles=RA)
def cast(n):
    a, b = S(n, (10.5, 12.5), (14.5, 16.5))
    return [bx((1.5, 5.5, a, b), "screen", 1.0), *[Part(poly([(3.5 + 2 * i, 3.5 - 2 * i), (a + 2 + 2 * i, 3.5 - 2 * i), (a + 2 + 2 * i, b - 2 - 2 * i)], r=1.0), name=f"next{i}", acc=True) for i in range(2)],
            wire("foot", (S(n, 4.5, 5.5), b + 2), (S(n, 7.5, 10.5), b + 2))]


@glyph("CatchUp", "what you missed: from the last message you read to now", styles=RA)
def catchup(n):
    e, c, k = n - 1.5, n / 2, S(n, 3, 4)
    out = [wire("now", (1.5, e), (e, e))]
    for i, y in enumerate(S(n, (2.5, 6.5), (2.5, 7.5))):
        out.append(Part(poly([(c - 0.5 - k, y), (c - 0.5, y + k), (c - 0.5 + k, y)]), name=f"down{i}", acc=True))
    return out


@glyph("StyleGuide", "colours, letters and shapes of a style", styles=RA)
def styleguide(n):
    e, a, b = n - 1.5, *S(n, (4, 7), (4, 8))
    x, y, k, q = n - S(n, 5.5, 6.5), S(n, 4.5, 5.5), S(n, 1, 2), S(n, 1.5, 2.5)
    z = n - S(n, 5, 6)
    return [frame(n), sq((a, a, b, b), "colour", acc=True), wire("top", (x - k, y), (x + k, y), join=("stem",)), wire("stem", (x, y), (x, y + S(n, 2, 3)), join=("top",)),
            Part(circle(S(n, 5, 6), z, q), name="ring"), *[wire(f"row{i}", (x - k, v), (x + k, v)) for i, v in enumerate(S(n, (9.5, 11.5), (12.5, 15.5)))]]


@glyph("Production", "a line where things are made", styles=RA)
def production(n):
    e = n - 1.5
    y, z, q = S(n, (8.5, 11.5, 1), (11.5, 15, 1.5))
    x0, x1, t = S(n, (4.5, 11.5, 1.5), (5.5, 14.5, 2.5))
    c = n / 2
    return [bx((x0, t, x1, y - 2), "parcel", 0.5, acc=True, join=("tape",)), sq((c - 1, t + 0.5, c + 1, S(n, 4, 6)), "tape", acc=True, join=("parcel",)), bx((1.5, y, e, e), "belt", S(n, 3.0, 3.5)),
            *[Part(circle(x, z, 1.5), name=f"wheel{i}", **({"role": "solid"} if n == 16 else {})) for i, x in enumerate(S(n, (4.5, 11.5), (5, 10, 15)))]]