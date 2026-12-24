"""The second part of the set: money, places on the screen and marks on symbols, the ninetieth batch."""
from core import Part, poly
from glyphs2 import S, bx, cut_back
from more import glyph, mark
from more_arrows import RA
from more_nodes import wire
from more_sparks import sparkle


@glyph("DiamondLink", "a link to a diamond", styles=RA, offcentre=True)
def gemlink(n):
    return cut_back([Part(poly(S(n, [(3.5, 1.5), (8.5, 1.5), (10.5, 3.5), (6, 8), (1.5, 3.5)], [(4.5, 1.5), (11.5, 1.5), (14.5, 4.5), (8, 11), (1.5, 4.5)]), closed=True), name="gem", closed=True, join=("girdle",)), wire("girdle", (1.5, S(n, 3.5, 4.5)), (S(n, 10.5, 14.5), S(n, 3.5, 4.5)), join=("gem",))], mark(n, "link"), tidy=True)


@glyph("CurrencyDollarEuro", "dollars and euros", styles=RA)
def dollareuro(n):
    e = n - 1.5
    a, b = S(n, (1.5, 5.5), (1.5, 7.5))
    y0, m, y1 = S(n, (3.5, 7.5, 11.5), (4.5, 9.5, 14.5))
    c = (a + b) / 2
    x = S(n, 9.5, 11.5)
    return [Part(poly([(b, y0), (a, y0), (a, m), (b, m), (b, y1), (a, y1)], r=1.0), name="s", join=("bar",)), wire("top", (c, y0 - 2), (c, y0), join=("s",)), wire("low", (c, y1), (c, y1 + 2), join=("s",)),
            Part(poly([(e, y0), (x + 1, y0), (x + 1, y1), (e, y1)], r=S(n, 2.0, 3.0)), name="c", acc=True, join=("e0",)), wire("e0", (x - 0, m), (e - 1, m), acc=True, join=("c",))]


@glyph("GlanceHorizontalSparkles", "a quick look at what is new", styles=RA)
def glance(n):
    e = n - 1.5
    a = S(n, 6.5, 8.5)
    return [bx((1.5, S(n, 1.5, 1.5), a, n - 1.5), "card", 1.0), wire("line0", (S(n, 9.5, 11.5), S(n, 10.5, 12.5)), (e, S(n, 10.5, 12.5))), wire("line1", (S(n, 9.5, 11.5), S(n, 13.5, 16.5)), (S(n, 12.5, 15.5), S(n, 13.5, 16.5))), sparkle(n, S(n, 11, 14), S(n, 4, 5))]
