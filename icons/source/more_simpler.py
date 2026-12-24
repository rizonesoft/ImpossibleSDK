"""The second part of the set: plain drawings of one idea each, the fiftieth batch."""
from core import Part, circle, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_nodes import wire


def dots(points, name, acc=True):
    return [sq((x - 1, y - 1, x + 1, y + 1), f"{name}{i}", acc=acc) for i, (x, y) in enumerate(points)]


def lines(rows, name, acc=False):
    return [wire(f"{name}{i}", (a, y), (b, y), acc=acc) for i, (a, b, y) in enumerate(rows)]


@glyph("TextPlain", "text without any style", styles=RA)
def textplain(n):
    e = n - 1.5
    return lines([(1.5, e, y) for y in S(n, (3.5, 6.5, 9.5), (3.5, 7.5, 11.5))], "row") + lines([(1.5, S(n, 8.5, 11.5), S(n, 12.5, 15.5))], "last", True)


@glyph("TextRich", "text with a picture in it", styles=RA)
def textrich(n):
    e, a = n - 1.5, S(n, 6.5, 8.5)
    m = a + 3
    return [bx((1.5, 2.5, a, a + 1), "picture", 1.0, acc=True)] + lines([(m, e, 2.5), (m, e, a + 1), (1.5, e, S(n, 10.5, 13.5)), (1.5, S(n, 10.5, 13.5), S(n, 13.5, 17.5))], "row")


@glyph("TextContinuous", "text that goes on", styles=RA)
def textcontinuous(n):
    e, t = n - 1.5, S(n, (2.5, 5.5, 8.5), (3.5, 7.5, 11.5))
    y = S(n, 13, 16)
    return lines([(1.5, e, v) for v in t], "row") + dots([(x, y) for x in S(n, (4, 8, 12), (5, 10, 15))], "more")


@glyph("ArrowParagraph", "to the next paragraph", styles=RA)
def arrowparagraph(n):
    e, m = n - 1.5, S(n, 10.5, 13.5)
    x, k = S(n, 7.5, 9.5), S(n, 2, 3)
    return lines([(1.5, e, 2.5), (1.5, S(n, 9.5, 12.5), S(n, 5.5, 6.5))], "row") + [
        Part(poly([(1.5, S(n, 8.5, 9.5)), (1.5, m), (x + k + 1, m)], r=1.0), name="shaft", acc=True, join=("head",)),
        Part(poly([(x + 1, m - k), (x + k + 1, m), (x + 1, m + k)]), name="head", acc=True, join=("shaft",))]


@glyph("KeyMultiple", "several keys", styles=RA)
def keys(n):
    q, y = S(n, 2, 3), S(n, 4.5, 5.5)
    z = n - y
    out = []
    for i, (v, acc) in enumerate(((y, False), (z, True))):
        out += [Part(circle(1.5 + q, v, q), name=f"bow{i}", acc=acc, join=(f"stem{i}",)), wire(f"stem{i}", (1.5 + 2 * q, v), (n - 1.5, v), acc=acc, join=(f"bow{i}", f"tooth{i}")),
                wire(f"tooth{i}", (n - 2.5, v), (n - 2.5, v + 2), acc=acc, join=(f"stem{i}",))]
    return out


@glyph("CardUIPortraitFlip", "turn a tall card", styles=RA)
def cardflip(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    return [bx((a, 1.5, b, n - 1.5), "card", 1.0), wire("left", (1.5, S(n, 4.5, 5.5)), (1.5, n - S(n, 4.5, 5.5)), acc=True), wire("right", (n - 1.5, S(n, 4.5, 5.5)), (n - 1.5, n - S(n, 4.5, 5.5)), acc=True)]


@glyph("DocumentQueueMultiple", "pages that wait their turn", styles=RA)
def queue(n):
    e = n - 1.5
    out = [bx((1.5, 1.5, S(n, 7.5, 9.5), e), "page", 1.0)]
    for i, x in enumerate(S(n, (10.5, 13.5), (13.5, 17.5))):
        k = 2 * (i + 1) - 1
        out.append(wire(f"next{i}", (x, 1.5 + k), (x, e - k), acc=True))
    return out


@glyph("Symbols", "signs of every kind", styles=RA)
def symbols(n):
    a, b, q = S(n, (4, 12, 2.5), (5, 15, 3.5))
    m = b - 0.5
    return [Part(circle(a, a, q), name="ring", acc=True), bx((b - q, b - q, b + q, b + q), "box", 0.5), wire("across", (b - q, a - 0.5), (b - 0.5 + (q - 0.5), a - 0.5), join=("down",)),
            wire("down", (m, a - 0.5 - (q - 0.5)), (m, a - 0.5 + (q - 0.5)), join=("across",)), Part(poly([(a - q, b + q), (a - q, b - q), (a + q, b + q)], closed=True, r=0), name="wedge")]
