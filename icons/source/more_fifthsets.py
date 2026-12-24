"""The second part of the set: turning arrows, letters in a frame and what a device does, the eighty-second batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_nodes import wire
from more_pairings import under


def plain(parts):
    """A mark without the accent, which the symbol gives to another part."""
    for p in parts:
        p.acc = False
    return parts


@under("MailArrowClockwise", "again", "send the mail again")
def mailagain(n):
    e = n - 1.5
    y0, y1 = S(n, (2.5, 12.5), (3.5, 15.5))
    c, m = S(n, (7.5, 7.5), (9.5, 9.5))
    k = S(n, 3, 4)
    return [bx((1.5, y0, e, y1), "letter", 1.0), Part(poly([(c - k, S(n, 4.5, 5.5)), (c, S(n, 4.5, 5.5) + k), (c + k, S(n, 4.5, 5.5))]), name="flap")]


@under("MailBriefcase", "case", "mail for work")
def workmail(n):
    return mailagain_ground(n)


def mailagain_ground(n):
    e = n - 1.5
    y0, y1 = S(n, (1.5, 10.5), (2.5, 13.5))
    c = S(n, 7.5, 9.5)
    k = S(n, 3, 4)
    y = S(n, 3.5, 4.5)
    return [bx((1.5, y0, e, y1), "letter", 1.0), Part(poly([(c - k, y), (c, y + k), (c + k, y)]), name="flap")]


@under("KeyReset", "again", "a new key")
def newkey(n):
    r = S(n, 2.5, 3.5)
    c = 1.5 + r
    y = c - 0.5
    return [ring(c, c, r, "bow", join=("shaft",)), wire("shaft", (c + r, y), (n - 1.5, y), join=("bow", "bit0", "bit1")), wire("bit0", (n - 1.5, y), (n - 1.5, y + S(n, 2, 3)), join=("shaft",)), wire("bit1", (n - S(n, 4.5, 5.5), y), (n - S(n, 4.5, 5.5), y + 2), join=("shaft",))]


@glyph("Document100", "a page at its full size", styles=RA)
def fullsize(n):
    e = n - 1.5
    y0, y1 = S(n, (5.5, 10.5), (6.5, 13.5))
    out = [wire("one", (S(n, 2.5, 4.5), y0), (S(n, 2.5, 4.5), y1), acc=True)]
    for i, x in enumerate(S(n, (4.5, 9.5), (6.5, 11.5))):
        out.append(bx((x, y0, x + 3, y1), f"o{i}", 1.0, acc=True))
    return [Part(poly([(1.5, S(n, 3.5, 4.5)), (1.5, 1.5), (e, 1.5), (e, S(n, 3.5, 4.5))], r=1.0), name="top"), Part(poly([(1.5, S(n, 12.5, 15.5)), (1.5, e), (e, e), (e, S(n, 12.5, 15.5))], r=1.0), name="low")] + out


@glyph("Doctor", "a doctor", styles=RA)
def doctor(n):
    c = n / 2
    e = n - 1.5
    r = S(n, 2.5, 3.5)
    y = S(n, 8.5, 10.5)
    a, b = S(n, (2.5, 13.5), (3.5, 16.5))
    m = S(n, 12, 15)
    k = S(n, 2, 3)
    return [ring(c, 1.5 + r, r, "face"), Part(poly([(a, e), (a, y), (b, y), (b, e)], r=S(n, 2.0, 3.0)), name="coat"), sq((c - k, m - 1, c + k, m + 1), "aid0", acc=True, join=("aid1",)), sq((c - 1, m - k, c + 1, m + k), "aid1", acc=True, join=("aid0",))]


@glyph("CloudFlow", "from the cloud to its places", styles=RA)
def cloudflow(n):
    c = S(n, 7.5, 9.5)
    a, b = S(n, (2.5, 12.5), (3.5, 15.5))
    y, z = S(n, (10.5, 13), (12.5, 16))
    r = S(n, 2, 2)
    x0, y0, x1, y1 = S(n, (2.5, 0.833, 12.5, 7.5), (3.5, 0.5, 15.5, 8.5))
    return [Part(Path().M(x0 + 2, y1).A(2, x0 + 2, y1 - 4).C(x0 + 2.5, y0, x1 - 2.5, y0, x1 - 2, y1 - 4).A(2, x1 - 2, y1).Z().s(), name="cloud", closed=True, join=("trunk",)), wire("trunk", (c, y1 + 1), (c, y), acc=True, join=("branch",)),
            Part(poly([(a, S(n, 12.5, 15.5)), (a, y), (b, y), (b, S(n, 12.5, 15.5))], r=1.0), name="branch", acc=True, join=("trunk", "n0", "n1")), sq((a - 1.5, z, a + 1.5, n - 1), "n0", acc=True, join=("branch",)), sq((b - 1.5, z, b + 1.5, n - 1), "n1", acc=True, join=("branch",))]


@glyph("TabShieldDismiss", "no guard on this tab", styles=RA, offcentre=True)
def tabguard(n):
    e = n - 1.5
    y = S(n, 4.5, 5.5)
    x = S(n, 7.5, 9.5)
    c, k = S(n, (5.5, 1), (6.5, 2))
    m = S(n, 9.5, 12.5)
    return cut_back([Part(poly([(1.5, e), (1.5, 1.5), (x, 1.5), (x, y), (e, y), (e, e), (1.5, e)], r={1: 1.0, 2: 1.0, 4: 1.0, 5: 1.0}), name="tab"), wire("x0", (c - k, m - k), (c + k, m + k), acc=True, join=("x1",)), wire("x1", (c + k, m - k), (c - k, m + k), acc=True, join=("x0",))], plain(mark(n, "shield")), tidy=True)
