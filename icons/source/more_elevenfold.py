"""The second part of the set: off once more, bags and boxes, the eighty-ninth batch."""
from core import Part, poly
from glyphs2 import S, bx
from more_fair import ring
from more_nodes import wire
from more_silent import quiet


@quiet("BookmarkOff", "no bookmark")
def nomark(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    e = n - 1.5
    return [Part(poly([(a, e), (a, 1.5), (b, 1.5), (b, e)], r={1: 1.0, 2: 1.0}), name="ribbon", join=("notch",)), Part(poly([(a, e), (a + S(n, 4, 5), e - S(n, 4, 5))]), name="notch", join=("ribbon",))]


@quiet("Video360Off", "all round: off")
def no360(n):
    c = n / 2
    return [ring(c, c, c - 1.5, "ring"), Part(poly(S(n, [(8.5, 5.5), (10.5, 5.5), (10.5, 7.5)], [(11.5, 5.5), (14.5, 5.5), (14.5, 8.5)]), r=0.5), name="p0"), Part(poly(S(n, [(5.5, 8.5), (5.5, 10.5), (7.5, 10.5)], [(5.5, 11.5), (5.5, 14.5), (8.5, 14.5)]), r=0.5), name="p1")]


@quiet("MidiOff", "instruments: off")
def nomidi(n):
    e = n - 1.5
    a, b = S(n, (6.5, 10.5), (7.5, 12.5))
    return [bx((1.5, S(n, 2.5, 3.5), e, S(n, 13.5, 16.5)), "keys", 1.0, join=("k0", "k1")), wire("k0", (S(n, 9.5, 12.5), S(n, 2.5, 3.5)), (S(n, 9.5, 12.5), S(n, 6.5, 8.5)), join=("keys",)), wire("k1", (S(n, 5.5, 6.5), S(n, 9.5, 11.5)), (S(n, 5.5, 6.5), S(n, 13.5, 16.5)), join=("keys",))]
