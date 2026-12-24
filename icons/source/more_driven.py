"""The second part of the set: vehicles, hands and rooms, the seventy-seventh batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_sparks import sparkle


@glyph("VehicleRV", "a home on wheels", styles=RA)
def camper(n):
    e = n - 1.5
    y0, y1, r = S(n, (2.5, 11.5, 1.5), (3.5, 14.5, 2))
    a, b = S(n, (4.5, 11.5), (5, 15))
    m = S(n, 8.5, 9.5)
    return [Part(poly([(1.5, y1), (1.5, y0), (S(n, 11.5, 14.5), y0), (S(n, 11.5, 14.5), S(n, 5.5, 6.5)), (S(n, 13.5, 17.5), m), (e, m), (e, y1)], r={1: 1.0, 2: 1.0}), name="body"), bx(S(n, (4.5, 5.5, 8.5, 8.5), (4.5, 6.5, 9.5, 10.5)), "window", 0.5, acc=True),
            dot(a, S(n, 12.5, 16), S(n, 1.5, 2), "wheel0"), dot(b, S(n, 12.5, 16), S(n, 1.5, 2), "wheel1")]


@glyph("GasPropane", "a bottle of gas", styles=RA)
def gas(n):
    a, b, y0 = S(n, (3.5, 12.5, 5.5), (4.5, 15.5, 7.5))
    e = n - 1.5
    c0, c1 = S(n, (4.5, 11.5), (5.5, 14.5))
    m = S(n, 9.5, 12.5)
    return [bx((a, y0, b, e), "bottle", S(n, 2.5, 3.0), join=("cap", "valve")), Part(poly([(c0, y0), (c0, 1.5), (c1, 1.5), (c1, y0)], r={1: 1.0, 2: 1.0}), name="cap", join=("bottle",)), sq((n / 2 - 1, S(n, 4, 5), n / 2 + 1, y0), "valve", join=("bottle",)), wire("band", (a + 2, m), (b - 2, m), acc=True)]


@glyph("TextEffects", "letters that shine", styles=RA)
def shining(n):
    c, w, y, m = S(n, (5, 3, 14.5, 11.5), (6, 4, 18.5, 14.5))
    q = S(n, 1.9, 2.7)
    return [Part(poly([(c - w - 0.5, y), (c - 0.5, S(n, 4.5, 5.5)), (c + 0.5, S(n, 4.5, 5.5)), (c + w + 0.5, y)]), name="a", join=("bar",)), wire("bar", (c - q, m), (c + q, m), join=("a",))] + [sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("Lottery", "a game of numbers", styles=RA)
def lottery(n):
    c = n / 2
    y = S(n, 6, 7.5) if n == 16 else 8
    r = S(n, 4.5, 6.5)
    e = n - 1.5
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    return [ring(c, y, r, "drum"), dot(S(n, 7, 8), S(n, 7, 10), 1, "ball0", acc=True), dot(S(n, 10, 12), S(n, 6, 9), 1, "ball1", acc=True), dot(S(n, 7, 9), S(n, 4, 6), 1, "ball2", acc=True), Part(poly([(a, e), (a + 2, e - S(n, 2, 2)), (b - 2, e - S(n, 2, 2)), (b, e)]), name="stand")]
