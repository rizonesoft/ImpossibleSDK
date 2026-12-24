"""The second part of the set: rooms, letters and places with a mark, the seventy-ninth batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


def pin(n, cx):
    r = S(n, 3.5, 4.5)
    y = 1.5 + r
    e = S(n, 14.5, 18.5)
    return [Part(Path().M(cx, e).C(cx - 1, e - S(n, 2, 3), cx - r, y + S(n, 4, 5), cx - r, y).A(r, cx, y - r).A(r, cx + r, y).C(cx + r, y + S(n, 4, 5), cx + 1, e - S(n, 2, 3), cx, e).Z().s(), name="pin", closed=True), dot(cx, y, 1, "eye")]


def plus(n, x, y, k):
    return [wire("across", (x - k, y), (x + k, y), acc=True, join=("rise",)), wire("rise", (x, y - k), (x, y + k), acc=True, join=("across",))]


@glyph("LocationAddRight", "a new place to the right", styles=RA, offcentre=True)
def pinright(n):
    return pin(n, S(n, 5, 6)) + plus(n, S(n, 12.5, 15.5), S(n, 7.5, 9.5), S(n, 2, 3))


@glyph("LocationAddLeft", "a new place to the left", styles=RA, offcentre=True)
def pinleft(n):
    return pin(n, S(n, 11, 14)) + plus(n, S(n, 3.5, 4.5), S(n, 7.5, 9.5), S(n, 2, 3))


@under("InPrivateAccount", "person", "an account that leaves no trace")
def private(n):
    e = n - 1.5
    a, b, y = S(n, (4.5, 11.5, 5.5), (5.5, 14.5, 7.5))
    r = S(n, 2, 2.5) if n == 16 else 2.5
    return [Part(poly([(a, y), (a + 1, 1.5), (b - 1, 1.5), (b, y)], r={1: 1.0, 2: 1.0}), name="hat", join=("brim",)), wire("brim", (1.5, y), (e, y), join=("hat",)), ring(S(n, 4, 5), S(n, 11, 14), S(n, 2.5, 2.5), "glass")]


@under("WindowInPrivateAccount", "person", "a window that leaves no trace")
def privatewin(n):
    e = n - 1.5
    y = S(n, 9.5, 10.5)
    return [bx((1.5, 1.5, e, e), "frame", 1.0), wire("brim", (S(n, 3.5, 4.5), S(n, 6.5, 9.5)), (S(n, 9.5, 13.5), S(n, 6.5, 9.5)), join=("hat",)), sq(S(n, (5, 3, 9, 6), (7, 5, 11, 10)), "hat", join=("brim",), r=0.5)]


@glyph("TabInPrivateAccount", "a tab that leaves no trace", styles=RA, offcentre=True)
def privatetab(n):
    e = n - 1.5
    y = S(n, 4.5, 5.5)
    x = S(n, 7.5, 9.5)
    return cut_back([Part(poly([(1.5, e), (1.5, 1.5), (x, 1.5), (x, y), (e, y), (e, e), (1.5, e)], r={1: 1.0, 2: 1.0, 4: 1.0, 5: 1.0}), name="tab"), wire("brim", (S(n, 3.5, 4.5), S(n, 10.5, 12.5)), (S(n, 8.5, 10.5), S(n, 10.5, 12.5)), join=("hat",)), sq(S(n, (4, 7, 7, 11), (6, 8, 9, 13)), "hat", join=("brim",))], mark(n, "person"), tidy=True)


@glyph("ShieldDismissShield", "a guard after a guard", styles=RA, offcentre=True)
def twoguards(n):
    c, w = S(n, (5.5, 4), (7.5, 6))
    y0, y1, y2 = S(n, (1.5, 6.5, 11.5), (1.5, 8.5, 14.5))
    k = S(n, 1, 2)
    return cut_back([Part(Path().M(c, y0).L(c + w, y0 + 1.5).V(y1).C(c + w, y1 + 3, c + 2, y2 - 1, c, y2).C(c - 2, y2 - 1, c - w, y1 + 3, c - w, y1).V(y0 + 1.5).Z().s(), name="guard", closed=True), wire("x0", (c - k, y1 - S(n, 1, 1) - k), (c + k, y1 - 1 + k), join=("x1",)), wire("x1", (c + k, y1 - 1 - k), (c - k, y1 - 1 + k), join=("x0",))], mark(n, "shield"), tidy=True)


@glyph("DrawText", "write by hand", styles=RA, offcentre=True)
def drawtext(n):
    c = S(n, 5.5, 7.5)
    k = S(n, 4, 5)
    return cut_back([wire("top", (c - k, 1.5), (c + k, 1.5), join=("stem", "s0", "s1")), wire("stem", (c, 1.5), (c, S(n, 11.5, 14.5)), join=("top",)), wire("s0", (c - k, 1.5), (c - k, 3.5), join=("top",)), wire("s1", (c + k, 1.5), (c + k, 3.5), join=("top",))], mark(n, "pencil"), tidy=True)


@glyph("ChatEmpty", "a talk without a word", styles=RA)
def chatempty(n):
    e = n - 1.5
    y = S(n, 11.5, 14.5)
    x, k = S(n, (7.5, 3), (9.5, 4))
    return [Part(poly([(x - k, y), (1.5, y), (1.5, 1.5), (e, 1.5), (e, y), (x, y)], r={1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0}), name="talk", join=("tail0", "tail1")), wire("tail0", (x - k, y), (x - k, y + k), acc=True, join=("talk", "tail1")), wire("tail1", (x - k, y + k), (x, y), acc=True, join=("talk", "tail0"))]


@glyph("SportSoccer", "football", styles=RA)
def soccer(n):
    c = n / 2
    a, b = S(n, (6, 10), (7, 13))
    y0, y1, y2 = S(n, (6.0, 8.0, 10.0), (7.0, 10.0, 13.0))
    e = n - 1.5
    return [ring(c, c, c - 1.5, "ball", join=("s0", "s1", "s2", "s3", "s4")), Part(poly([(c, y0), (b, y1 - 0.5), (b - 1, y2), (a + 1, y2), (a, y1 - 0.5)], closed=True), role="solid", name="patch", acc=True), wire("s0", (c - 0.5, 1.5), (c - 0.5, S(n, 3.5, 4.5)), join=("ball",)),
            wire("s1", (S(n, 2.5, 3.0) if n == 16 else 2.5, S(n, 6.5, 8.5)), (S(n, 3.5, 4.5), S(n, 7.5, 9.5)), join=("ball",)), wire("s2", (S(n, 13.5, 17.5), S(n, 6.5, 8.5)), (S(n, 12.5, 15.5), S(n, 7.5, 9.5)), join=("ball",)),
            wire("s3", (S(n, 4.5, 5.5), S(n, 13.5, 16.5)), (S(n, 5.5, 6.5), S(n, 11.5, 14.5)), join=("ball",)), wire("s4", (S(n, 11.5, 14.5), S(n, 13.5, 16.5)), (S(n, 10.5, 13.5), S(n, 11.5, 14.5)), join=("ball",))]
