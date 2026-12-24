"""The second part of the set: ways back, numbers of people and more with a sparkle, the fifty-ninth batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_clear import back
from more_fair import head, ring
from more_nodes import wire
from more_sparks import caller, sparkle


@glyph("VoicemailArrowBack", "answer a voicemail", styles=RA, mirror=True)
def voiceback(n):
    r, y, a, b = S(n, (2.5, 4, 4, 12), (3.5, 5, 5, 15))
    return [ring(a, y, r, "reel0", join=("tape",)), ring(b, y, r, "reel1", join=("tape",)), sq((a, y + r - 0.5, b, y + r + 0.5), "tape", join=("reel0", "reel1"))] + back(n, S(n, 7.5, 9.5), S(n, 11.5, 14.5))


@glyph("SubtractCircleArrowBack", "take out and go back", styles=RA, mirror=True)
def minusback(n):
    c = S(n, 6.5, 8.5)
    return [Part(arc(c, c, c - 1.5, 90, 345), name="ring"), wire("minus", (S(n, 4.5, 5.5), c - S(n, 0, 0)), (S(n, 8.5, 11.5), c)), *back(n, S(n, 11.5, 14.5), S(n, 12.5, 15.5))]


def beside(n):
    """A person that leaves the lower right corner free."""
    r, x, y = S(n, (2.5, 6, 4), (3.5, 8, 5))
    e, t, b = n - 1.5, S(n, 9.5, 11.5), S(n, 5.5, 7.5)
    return [ring(x, y, r, "head"), Part(poly([(b, e), (1.5, e), (1.5, t), (b, t)], r={1: 0.75, 2: S(n, 2, 3)}), name="body")]


@glyph("PersonGuest", "someone with the card of a guest", styles=RA)
def personguest(n):
    e = n - 1.5
    x, y = S(n, (8.5, 8.5), (10.5, 10.5))
    return beside(n) + [bx((x, y, e, e), "card", 0.5, acc=True), sq(S(n, (11, 10, 12, 11), (13, 12, 16, 15)), "face", acc=True), wire("name", S(n, (10.5, 12.5), (12.5, 16.5)), S(n, (12.5, 12.5), (16.5, 16.5)), acc=True)]


def digit(n, pts, closed=False):
    x, y, w, h = S(n, (9.5, 8.5, 4, 3), (12.5, 10.5, 5, 4))
    return Part(poly([(x + u * w, y + v * h) for u, v in pts], closed=closed), name="number", acc=True)


@glyph("Person5", "five people", styles=RA)
def person5(n):
    return beside(n) + [digit(n, [(1, 0), (0, 0), (0, 1), (1, 1), (1, 2), (0, 2)])]


@glyph("Person6", "six people", styles=RA)
def person6(n):
    return beside(n) + [digit(n, [(1, 0), (0, 0), (0, 2), (1, 2), (1, 1), (0.5 / S(n, 4, 5), 1)])]


@glyph("VideoPersonClock", "when someone's video begins", styles=RA)
def callerclock(n):
    x, y, r, a, b = S(n, (11.5, 4.5, 3, 1.5, 1), (14.5, 5.5, 4, 2, 2))
    return caller(n) + [ring(x, y, r, "clock", acc=True), Part(poly([(x, y - a), (x, y), (x + b, y)]), name="hands", acc=True)]


@glyph("TextFontInfo", "about a typeface", styles=RA)
def fontinfo(n):
    x0, x1, y0, y1, m = S(n, (1.5, 8.5, 1.5, 14.5, 8.5), (1.5, 11.5, 1.5, 18.5, 10.5))
    x = S(n, 13.5, 17.5)
    return [Part(poly([(x0, y1), (x0, y0), (x1, y0), (x1, y1)], r=S(n, 2.5, 3.5)), name="a", join=("bar",)), wire("bar", (x0, m), (x1, m), join=("a",)), sq((x - 0.5, S(n, 6, 7), x + 0.5, S(n, 7, 8)), "dot", acc=True), wire("stem", (x, S(n, 9.5, 10.5)), (x, y1), acc=True)]


@glyph("LayoutInfographicTwoSparkle", "a picture of two facts, made for you", styles=RA)
def factsparkle(n):
    e = n - 1.5
    a = S(n, 5.5, 6.5)
    b = S(n, 8.5, 10.5)
    return [bx((1.5, 1.5, a, a), "fact0", 1.0), bx((1.5, b, a, b + a - 1.5), "fact1", 1.0), wire("line0", (S(n, 8.5, 9.5), 2.5), (e, 2.5)), wire("line1", (S(n, 8.5, 9.5), S(n, 4.5, 5.5)), (S(n, 11.5, 14.5), S(n, 4.5, 5.5))), sparkle(n, S(n, 11, 14), S(n, 11, 14))]


@glyph("InkStrokeArrowUpDown", "a thicker or a thinner stroke", styles=RA)
def inkstroke(n):
    c = S(n, 7.5, 9.5)
    x = S(n, 12.5, 15.5)
    k = S(n, 2, 3)
    e = S(n, 13.5, 17.5)
    return [sq((1, c - 1.5, S(n, 9, 11), c + 1.5), "stroke", r=1.0), wire("shaft", (x, 1.5), (x, e), acc=True, join=("up", "down")), head("up", x, 1.5, k, 0, -1, "shaft", acc=True), head("down", x, e, k, 0, 1, "shaft", acc=True)]
