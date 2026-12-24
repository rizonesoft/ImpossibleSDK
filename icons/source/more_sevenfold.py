"""The second part of the set: what goes round, what is on a wire and who is there, the eighty-fifth batch."""
from core import Part, poly
from glyphs2 import S, bx, cut_back
from more import glyph, mark
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire


@glyph("DualScreenUpdate", "renew both screens", styles=RA, offcentre=True)
def dual(n):
    e = n - 1.5
    y0, y1 = S(n, (2.5, 12.5), (3.5, 15.5))
    c = S(n, 7.5, 9.5)
    return cut_back([bx((1.5, y0, e, y1), "screens", 1.0, join=("hinge",)), wire("hinge", (c, y0), (c, y1), join=("screens",))], mark(n, "sync"), tidy=True)


@glyph("MoneyHand", "give money", styles=RA)
def give(n):
    e = n - 1.5
    c, m = S(n, (8, 4), (10, 6))
    k = S(n, 2.5, 3.5)
    return [bx((c - S(n, 4.5, 5.5), m - k, c + S(n, 4.5, 5.5), m + k), "note", 1.0, acc=True), dot(c, m, 1, "coin", acc=True), Part(poly(S(n, [(1.5, 9.5), (3.5, 9.5), (5.5, 11.5), (e, 11.5), (e, e), (1.5, e)], [(1.5, 12.5), (4.5, 12.5), (6.5, 14.5), (e, 14.5), (e, e), (1.5, e)]), r={3: 1.0, 4: 1.0}), name="hand")]
