"""The second part of the set: globes behind things, words on lines and what is shared, the eighty-seventh batch."""
from core import Part, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_nodes import wire


@glyph("ChannelShare", "share the channel", styles=RA, offcentre=True, mirror=False)
def sharechannel(n):
    e = n - 1.5
    y = S(n, 5.5, 6.5)
    a = S(n, 4.5, 5.5)
    return cut_back([bx((1.5, 1.5, e, e), "frame", 1.0), wire("line0", (a, y), (S(n, 11.5, 14.5), y)), wire("line1", (a, S(n, 8.5, 10.5)), (S(n, 8.5, 10.5), S(n, 8.5, 10.5)))], mark(n, "link"), tidy=True)


@glyph("TableOffsetLessThanOrEqualTo", "rows up to this one", styles=RA)
def upto(n):
    e = n - 1.5
    k = S(n, 4, 5)
    x, c = S(n, (9.5, 5.5), (13.5, 7.5))
    b = S(n, 5.5, 6.5)
    return [bx((1.5, 1.5, b, e), "column", 1.0, join=("r0", "r1")), wire("r0", (1.5, S(n, 5.5, 7.5)), (b, S(n, 5.5, 7.5)), join=("column",)), wire("r1", (1.5, S(n, 10.5, 12.5)), (b, S(n, 10.5, 12.5)), join=("column",)),
            Part(poly([(x + k, c - k), (x, c), (x + k, c + k)]), name="less", acc=True), wire("equal", (x, S(n, 12.5, 15.5)), (x + S(n, 4, 5), S(n, 12.5, 15.5)), acc=True)]


@glyph("ClipboardMathFormula", "a formula to paste", styles=RA, offcentre=True)
def formula(n):
    return cut_back(board(n), sums(n), tidy=True)


def board(n):
    a, b = S(n, (2.5, 13.5), (3.5, 16.5))
    c = n / 2
    k = S(n, 2, 3)
    return [Part(poly([(c - k - 1.5, 2.5), (a, 2.5), (a, n - 1.5), (b, n - 1.5), (b, 2.5), (c + k + 1.5, 2.5)], r={1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0}), name="board"), sq((c - k, 1, c + k, 4), "clip", r=0.5)]


def sums(n):
    a, b, y0, y1, k = S(n, (5.5, 10.5, 6.5, 12.5, 3), (6.5, 13.5, 7.5, 15.5, 4))
    m = y0 + k
    return [wire("top", (a, y0), (b, y0), acc=True, join=("bend",)), Part(poly([(a, y0), (a + k, m), (a, y1)]), name="bend", acc=True, join=("top", "floor")), wire("floor", (a, y1), (b, y1), acc=True, join=("bend",))]


@glyph("ClipboardMarkdown", "text with marks to paste", styles=RA)
def markdownboard(n):
    y0, y1, a, b, k = S(n, (6.5, 12.5, 4.5, 10.5, 3), (7.5, 14.5, 5.5, 13.5, 4))
    return board(n) + [wire("stem0", (a, y0), (a, y1), acc=True, join=("in",)), wire("in", (a, y0), (a + k, y0 + k), acc=True, join=("stem0", "out")), wire("out", (a + k, y0 + k), (b, y0), acc=True, join=("in", "stem1")), wire("stem1", (b, y0), (b, y1), acc=True, join=("out",))]


@glyph("DocumentJAVA", "a page of code", styles=RA, offcentre=True)
def java(n):
    e = n - 1.5
    a, b = S(n, (1.5, 13.5), (2.5, 16.5))
    x, y0, y1 = S(n, (13.5, 9.5, 14.5), (17.5, 12.5, 18.5))
    k = S(n, 3, 4)
    return cut_back([bx((a, 1.5, b, e), "page", 1.0), Part(poly(S(n, [(5.5, 4.5), (3.5, 6.5), (5.5, 8.5)], [(7.5, 5.5), (5.5, 7.5), (7.5, 9.5)])), name="less"), Part(poly(S(n, [(8.5, 4.5), (10.5, 6.5), (8.5, 8.5)], [(11.5, 5.5), (13.5, 7.5), (11.5, 9.5)])), name="more")], [wire("top", (x - k, y0), (x + 1, y0), acc=True, join=("stem",)), Part(poly([(x, y0), (x, y1), (x - k - 1, y1), (x - k - 1, y1 - 2)], r={1: 1.0, 2: 1.0}), name="stem", acc=True, join=("top",))], tidy=True)
