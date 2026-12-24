"""The second part of the set: arrows with company, goods and signs, the eighty-sixth batch."""
from core import Part, poly
from glyphs2 import S, bx, cut_back, struck
from more import glyph, mark
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire


@glyph("ArrowDownloadOff", "fetch nothing", styles=RA, offcentre=True)
def nofetch(n):
    x = S(n, 10.5, 13.5)
    e = n - 1.5
    return struck([wire("shaft", (x, 1.5), (x, S(n, 7.5, 9.5)), join=("tip",)), Part(poly([(x - 3, S(n, 4.5, 6.5)), (x, S(n, 7.5, 9.5)), (x + 3, S(n, 4.5, 6.5))]), name="tip", join=("shaft",)), wire("floor", (1.5, e), (S(n, 11.5, 15.5), e))], n)


@glyph("ArrowForwardDownLightning", "on and down at once", styles=RA, offcentre=True, mirror=True)
def downbolt(n):
    a, y0, y1, x = S(n, (3.5, 1.5, 11.5, 9.5), (4.5, 1.5, 15.5, 12.5))
    k = S(n, 2, 3)
    return cut_back([Part(poly([(x, y0), (a, y0), (a, y1)], r=S(n, 2, 3)), name="way", join=("tip",)), Part(poly([(a - k, y1 - k), (a, y1), (a + k, y1 - k)]), name="tip", join=("way",))], mark(n, "bolt"), tidy=True)


@glyph("ArrowForwardDownPerson", "on and down to someone", styles=RA, offcentre=True, mirror=True)
def downperson(n):
    a, y0, y1, x = S(n, (3.5, 1.5, 11.5, 11.5), (4.5, 1.5, 15.5, 14.5))
    k = S(n, 2, 3)
    return cut_back([Part(poly([(x, y0), (a, y0), (a, y1)], r=S(n, 2, 3)), name="way", join=("tip",)), Part(poly([(a - k, y1 - k), (a, y1), (a + k, y1 - k)]), name="tip", join=("way",))], mark(n, "person"), tidy=True)


@glyph("ShiftsAvailability", "when someone is free", styles=RA, offcentre=True)
def free(n):
    e = n - 1.5
    x, y = S(n, (5.5, 7.5), (6.5, 9.5))
    return cut_back([bx((1.5, 1.5, e, e), "frame", 1.0), Part(poly([(x, y - S(n, 3, 4)), (x, y), (x + 3, y)]), name="hands")], mark(n, "check"), tidy=True)


@glyph("ArrowSyncCheckmark", "all is in sync", styles=RA, offcentre=True)
def syncdone(n):
    a, b, y0, y1 = S(n, (4.5, 8.5, 1.5, 10.5), (5.5, 10.5, 1.5, 13.5))
    k = S(n, 2, 3)
    return cut_back([wire("s0", (a, y0), (a, y1), join=("t0",)), Part(poly([(a - k, y0 + k), (a, y0), (a + k, y0 + k)]), name="t0", join=("s0",)), wire("s1", (b + S(n, 1, 2), y0), (b + S(n, 1, 2), S(n, 7.5, 9.5)), join=("t1",)), Part(poly([(b + S(n, 1, 2) - k, S(n, 7.5, 9.5) - k), (b + S(n, 1, 2), S(n, 7.5, 9.5)), (b + S(n, 1, 2) + k, S(n, 7.5, 9.5) - k)]), name="t1", join=("s1",))], mark(n, "check"), tidy=True)


@glyph("TabDesktopArrowClockwise", "load the tab again", styles=RA, offcentre=True)
def tabagain(n):
    e = n - 1.5
    y = S(n, 4.5, 5.5)
    x = S(n, 6.5, 8.5)
    a = S(n, 6.5, 8.5)
    return cut_back([Part(poly([(a, e), (1.5, e), (1.5, 1.5), (e, 1.5), (e, y), (x, y), (x, 1.5)], r={1: 1.0, 2: 1.0, 3: 1.0}), name="frame")], mark(n, "again"), tidy=True)


@glyph("VehicleTruckCube", "a truck with goods", styles=RA, offcentre=True)
def truckcube(n):
    a, y0, y1 = S(n, (8.5, 1.5, 8.5), (10.5, 2.5, 11.5))
    e = n - 1.5
    return cut_back([bx((1.5, y0, a, y1), "load", 1.0, join=("cab",)), Part(poly([(a, y0 + 2), (e - 2, y0 + 2), (e, y0 + 4), (e, y1), (a, y1)]), name="cab", join=("load",)), dot(S(n, 4, 5), S(n, 12, 15), S(n, 1, 2), "wheel")], mark(n, "cube"), tidy=True)
