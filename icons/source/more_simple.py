"""The second part of the set: plain signs, stacks and screens, the forty-seventh batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, sq
from more import R, glyph
from more_arrows import RA
from more_nodes import wire


@glyph("Comma", "a comma", styles=R, offcentre=True)
def comma(n):
    x, y, q = S(n, (8.5, 5, 4), (10.5, 6, 5))
    return [Part(circle(x - 0.5, y, q), role="solid", name="dot", join=("tail",)), Part(Path().M(x + q - 1, y).A(S(n, 9, 11), x - q, n - 1.5, sweep=1).s(), name="tail", join=("dot",))]


@glyph("MentionBrackets", "a name in brackets", styles=RA)
def brackets(n):
    e, k, w, h = n - 1.5, S(n, 4.5, 5.5), S(n, 3, 4), S(n, 12, 14)
    y, b = 1.5, n - 1.5
    return [Part(poly([(k, y), (1.5, y), (1.5, b), (k, b)], r=0.5), name="left"), Part(poly([(n - k, y), (e, y), (e, b), (n - k, b)], r=0.5), name="right"), Part(circle(n / 2, S(n, 6, 7), 2), role="solid", name="face", acc=True),
            Part(poly([(n / 2 - w, h), (n / 2 - w, h - 3), (n / 2 + w, h - 3), (n / 2 + w, h)], closed=True, r=1.5), role="solid", name="body", acc=True)]


@glyph("ImageBorder", "a picture with a frame", styles=RA)
def border(n):
    k = S(n, 4.5, 4.5)
    h = S(n, (5, 11), (5, 15))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, acc=True), bx((k, k, n - k, n - k), "picture", 0.5, join=("hill",)),
            Part(poly([(h[0], n - 5), (n / 2, S(n, 7.5, 9.5)), (h[1], n - 5)], closed=True), role="solid", name="hill", join=("picture",))]


@glyph("ImageSplit", "a picture in two parts", styles=RA, offcentre=True)
def split(n):
    c, y = n / 2, S(n, 3.5, 3.5)
    d = 2
    out = [wire(f"cut{i}", (c - 0.5, a), (c - 0.5, b), acc=True) for i, (a, b) in enumerate(((1.5, n - 1.5),))]
    return out + [Part(poly([(c - 0.5 - d, y), (1.5, y), (1.5, n - y), (c - 0.5 - d, n - y)], r=1.0), name="left"), Part(poly([(c - 0.5 + d, y), (n - 2.5, y), (n - 2.5, n - y), (c - 0.5 + d, n - y)], r=1.0), name="right")]


@glyph("Markdown", "text with marks", styles=RA)
def markdown(n):
    y, b = S(n, (4.5, 11.5), (5.5, 14.5))
    x, m, z = S(n, (1.5, 4.5, 7.5), (1.5, 5.5, 9.5))
    a, d = S(n, (12.5, 2), (15.5, 3))
    k = m - x
    return [Part(poly([(x, b), (x, y), (m, y + k), (z, y), (z, b)], r=0), name="letter"), wire("shaft", (a, y), (a, b), acc=True, join=("head",)), Part(poly([(a - d, b - d), (a, b), (a + d, b - d)]), name="head", acc=True, join=("shaft",))]


@glyph("BinderTriangle", "a triangle to draw with", styles=RA, offcentre=True)
def triangle(n):
    e = n - 1.5
    a, b, f = S(n, (3.5, 6.5, 12.5), (4.5, 8.5, 15.5))
    return [Part(poly([(1.5, 1.5), (1.5, e), (e, e)], closed=True, r=0), name="edge"), Part(poly([(a, b), (a, f), (a + f - b, f)], closed=True, r=0), name="hole", acc=True)]


@glyph("PersonStanding", "a person who stands", styles=RA)
def standing(n):
    c, q = S(n, (8, 2), (10, 2))
    y, m, w = S(n, (6, 10.5, 3.5), (7, 12.5, 4.5))
    return [Part(circle(c, 3, q), role="solid", name="face", acc=True), Part(poly([(c - w, m), (c - w, y + 0.5), (c + w, y + 0.5), (c + w, m)], r=1.5), name="arms", join=("leg0", "leg1")),
            *[wire(f"leg{i}", (c + u, y + 0.5), (c + u, n - 1.5), join=("arms", "hip")) for i, u in enumerate((-1.5, 1.5))], wire("hip", (c - 1.5, m), (c + 1.5, m), join=("leg0", "leg1"))]


@glyph("ConferenceRoom", "a table to meet at", styles=RA)
def room(n):
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    out = [bx((4.5, a, n - 4.5, b), "table", 1.0)]
    for i, x in enumerate(S(n, (6, 10), (7, 13))):
        for j, y in enumerate((2, n - 2)):
            out.append(sq((x - 1, y - 1, x + 1, y + 1), f"seat{i}{j}", acc=True))
    return out + [sq((0.0 + 1, n / 2 - 1, 3, n / 2 + 1), "seatl", acc=True), sq((n - 3, n / 2 - 1, n - 1, n / 2 + 1), "seatr", acc=True)]


@glyph("TimePicker", "choose a time", styles=RA)
def picker(n):
    a, b, m = S(n, (5.5, 10.5, 8), (6.5, 13.5, 10))
    left, right = S(n, ((4.5, 6.5), (9.5, 11.5)), ((4.5, 8.5), (11.5, 15.5)))
    return [bx((1.5, a, n - 1.5, b), "field", 1.0, acc=True), *[sq((u - 0.5, m - 1, v + 0.5, m + 1), f"now{i}") for i, (u, v) in enumerate((left, right))],
            *[wire(f"row{i}{j}", (u, y), (v, y)) for i, (u, v) in enumerate((left, right)) for j, y in enumerate((2.5, n - 2.5))]]
