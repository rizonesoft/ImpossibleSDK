"""The second part of the set: pages in a row, vehicles that fetch and rooms, the ninety-first batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


@under("VehicleTrailerArrowDown", "down", "leave the trailer")
def trailer(n):
    e = n - 1.5
    y0, y1 = S(n, (2.5, 9.5), (3.5, 12.5))
    return [bx((1.5, y0, S(n, 12.5, 15.5), y1), "trailer", 1.0, join=("bar",)), wire("bar", (S(n, 12.5, 15.5), S(n, 8.5, 10.5)), (e, S(n, 8.5, 10.5)), join=("trailer",)), dot(S(n, 5, 6), S(n, 12, 16), S(n, 1, 2), "wheel")]


@glyph("AlignStraighten", "make it straight", styles=RA)
def straighten(n):
    e = n - 1.5
    return [Part(poly(S(n, [(3.5, 3.5), (10.5, 1.5), (12.5, 8.5), (5.5, 10.5)], [(4.5, 4), (13, 1.5), (15.5, 10), (7, 12.5)]), closed=True), name="shape", closed=True), wire("line", (1.5, e), (e, e), acc=True)]


@glyph("AutopilotFace", "a face that drives itself", styles=RA)
def driverface(n):
    e = n - 1.5
    y0, y1 = S(n, (4.5, 13.5), (5.5, 17.5))
    return [bx((1.5, y0, e, y1), "face", 1.0, join=("rod",)), wire("rod", (S(n, 7.5, 9.5), 1.5), (S(n, 7.5, 9.5), y0), join=("face",)), sq(S(n, (4, 7, 6, 9), (5, 9, 7, 11)), "eye0", acc=True), sq(S(n, (10, 7, 12, 9), (13, 9, 15, 11)), "eye1", acc=True), wire("mouth", (S(n, 6.5, 7.5), S(n, 11.5, 14.5)), (S(n, 9.5, 12.5), S(n, 11.5, 14.5)))]


@glyph("Diversity", "all kinds together", styles=RA)
def diversity(n):
    r = S(n, 2.5, 3.5)
    e = n - 1.5
    a = 1.5 + r
    b = e - r
    c = n / 2
    return [ring(a, b, r, "round"), bx((b - r, b - r, e, e), "square", 0.5, acc=True), Part(poly([(c - S(n, 3.5, 4.5), S(n, 6.5, 8.5)), (c, S(n, 1.5, 1.5)), (c + S(n, 3.5, 4.5), S(n, 6.5, 8.5))], closed=True, r=0.5), name="corner", closed=True)]


@glyph("ArrowCircleDownSplit", "down, and further on", styles=RA)
def splitdown(n):
    e = n - 1.5
    y0, y1 = S(n, (1.5, 11.5), (1.5, 15.5))
    c, r = S(n, 6.5, 8.5), S(n, 5, 7)
    k = S(n, 2, 3)
    x = S(n, 13.5, 17.5)
    m = 1.5 + r
    return [ring(c, m, r, "ring"), wire("shaft", (c, m - k), (c, m + k), acc=True, join=("tip",)), Part(poly([(c - k, m), (c, m + k), (c + k, m)]), name="tip", acc=True, join=("shaft",)), wire("rest", (x, S(n, 2.5, 3.5)), (x, S(n, 10.5, 13.5))), wire("base", (1.5, e), (e, e))]
