"""The second part of the set: loads, parcels and things that travel, the sixty-first batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_backs import beside
from more_clear import cut
from more_fair import head, ring
from more_mixed import dot
from more_nodes import wire
from more_sparks import someone, truck


@glyph("BoxSearch", "find a parcel", styles=RA)
def boxsearch(n):
    y = S(n, 5.5, 6.5)
    e = n - 1.5
    c, r = S(n, (10.5, 2), (13.5, 3))
    q = S(n, 12.5, 16.5)
    return [cut(n, 1.5, e), wire("lid", (1.5, y), (e, y), join=("frame", "tape")), wire("tape", (S(n, 7.5, 9.5), 1.5), (S(n, 7.5, 9.5), y), join=("frame", "lid")), ring(c, c, r, "lens", acc=True, join=("grip",)), wire("grip", (q, q), (e, e), acc=True, join=("lens",))]


@glyph("PersonSwap", "change places with someone", styles=RA)
def personswap(n):
    a, b = S(n, (8.5, 14.5), (10.5, 18.5))
    y, z = S(n, (8.5, 12.5), (11.5, 16.5))
    k = S(n, 2, 2)
    return beside(n) + [wire("go", (a, y), (b, y), acc=True, join=("tip0",)), head("tip0", b, y, k, 1, 0, "go", acc=True), wire("come", (a, z), (b, z), acc=True, join=("tip1",)), head("tip1", a, z, k, -1, 0, "come", acc=True)]


@glyph("LightbulbCircle", "an idea in a circle", styles=RA)
def bulbcircle(n):
    c = n / 2
    r, y = S(n, (2.5, 7), (3.5, 8.5))
    return [ring(c, c, c - 1.5, "ring"), Part(arc(c, y, r, 135, 405), name="bulb", acc=True), wire("foot", (c - S(n, 0.5, 1.5), S(n, 11.5, 14.5)), (c + S(n, 0.5, 1.5), S(n, 11.5, 14.5)), acc=True)]


@glyph("VehicleSubwayClock", "when the next train goes", styles=RA)
def subwayclock(n):
    x0, y0, x1, y1 = S(n, (1.5, 1.5, 10.5, 12.5), (1.5, 1.5, 13.5, 15.5))
    y = S(n, 6.5, 8.5)
    cx, r, a, b = S(n, (11.5, 3, 1.5, 1), (14.5, 4, 2, 2))
    return [Part(poly([(S(n, 6.5, 8.5), y1), (x0, y1), (x0, y0), (x1, y0), (x1, S(n, 6.5, 8.5))], r=S(n, 2, 3)), name="train", join=("window",)), wire("window", (x0, y), (S(n, 7.5, 9.5), y), join=("train",)), sq(S(n, (4, 9, 5, 10), (4, 11, 6, 13)), "lamp"), wire("rail", (2.5, n - 1.5), (S(n, 5.5, 7.5), n - 1.5)),
            ring(cx, cx, r, "clock", acc=True), Part(poly([(cx, cx - a), (cx, cx), (cx + b, cx)]), name="hands", acc=True)]


@glyph("ShareScreenPersonP", "someone shows the screen of a program", styles=RA)
def sharep(n):
    e = n - 1.5
    y1 = S(n, 10.5, 13.5)
    x, a, b = S(n, (11.5, 5, 8.5), (14, 6.5, 10.5))
    return [Part(poly([(S(n, 6.5, 8.5), y1), (1.5, y1), (1.5, 2.5), (e, 2.5), (e, S(n, 5.5, 6.5))], r=1.0), name="screen"), bx(S(n, (4.5, 4.5, 7.5, 7.5), (4.5, 5.5, 8.5, 9.5)), "bowl", 0.5, join=("stem",)), wire("stem", (4.5, S(n, 5.5, 6.5)), (4.5, S(n, 8.5, 11.5)), join=("bowl",))] + someone(n, x, S(n, 7, 8), S(n, 7, 10), n - 1)
