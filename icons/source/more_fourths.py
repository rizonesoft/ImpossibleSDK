"""The second part of the set: marks and strokes on symbols that the set has, the eighty-first batch."""
import glyphs2
from core import Part, poly
from glyphs2 import S, bx, cut_back, sq, struck
from more import MORE, glyph, mark
from more_arrows import RA
from more_clear import cross
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


def of(name, n):
    """The parts of a symbol of the set, without the accent, which its new mark takes."""
    parts = {**glyphs2.GLYPHS, **MORE}[name]["fn"](n)
    for p in parts:
        p.acc = False
    return parts


def put(name, base, kind, say):
    glyph(name, say, styles=RA, offcentre=True)(lambda n: cut_back(of(base, n), mark(n, kind), tidy=True))


def off(name, base, say):
    glyph(name, say, styles=RA, offcentre=True)(lambda n: struck(of(base, n), n))


off("RadioButtonOff", "RadioBtnOn", "a choice: off")
put("CubeArrowCurveDown", "Cube", "down", "bring the cube down")


@glyph("SelectObjectSkewEdit", "change how the shape leans", styles=RA, offcentre=True)
def skewedit(n):
    a, e, y0, y1 = S(n, (6.5, 14.5, 2.5, 11.5), (7.5, 18.5, 2.5, 14.5))
    return cut_back([Part(poly([(a, y0), (e, y0), (e - (a - 1.5), y1), (1.5, y1)], closed=True), name="shape")], mark(n, "pencil"), tidy=True)


@glyph("XboxControllerError", "the controller does not work", styles=RA, offcentre=True)
def padwrong(n):
    x, y = S(n, (5.5, 6.5), (6.5, 8.5))
    y0, y1 = S(n, (2.5, 10.5), (3.5, 13.5))
    return cut_back([bx((1.5, y0, n - 1.5, y1), "pad", S(n, 4.0, 5.0)), wire("way0", (x - 1, y), (x + 1, y), join=("way1",)), wire("way1", (x, y - 1), (x, y + 1), join=("way0",)), sq(S(n, (10, 6, 11, 7), (13, 8, 14, 9)), "button")], cross(n), tidy=True)


@under("WindowAdPerson", "person", "an advert made for you")
def advert(n):
    e = n - 1.5
    a, b, c = S(n, (4.5, 7.5, 6), (4.5, 8.5, 6.5))
    y0, y1 = S(n, (4.5, 10.5), (4.5, 12.5))
    x = S(n, 10.5, 12.5)
    return [bx((1.5, 1.5, e, e), "frame", 1.0), wire("line0", (S(n, 4.5, 4.5), S(n, 4.5, 5.5)), (S(n, 11.5, 15.5), S(n, 4.5, 5.5))), sq(S(n, (4, 7, 7, 10), (4, 8, 8, 12)), "picture")]


@glyph("DeviceMeetingRoomAllInOne", "a screen with all in it", styles=RA)
def roomall(n):
    e = n - 1.5
    c = n / 2
    y = S(n, 11.5, 14.5)
    return [bx((1.5, 1.5, e, y), "screen", 1.0), dot(c, S(n, 5, 6), 1, "camera", acc=True), wire("sound", (S(n, 4.5, 5.5), S(n, 8.5, 11.5)), (S(n, 11.5, 14.5), S(n, 8.5, 11.5))), wire("foot", (S(n, 4.5, 5.5), e), (S(n, 11.5, 14.5), e))]


def medal(n, c, r):
    """A medal on the tails of its ribbon, which end in a notch."""
    e = n - 1.5
    k = S(n, 2, 3)
    y = c + (r * r - k * k) ** 0.5
    return [ring(c, c, r, "ring", join=("side0", "side1")), wire("side0", (c - k, y), (c - k, e), join=("notch", "ring")), wire("side1", (c + k, y), (c + k, e), join=("notch", "ring")), Part(poly([(c - k, e), (c, e - k), (c + k, e)]), name="notch", join=("side0", "side1"))]


@glyph("RibbonAdd", "give a prize", styles=RA, offcentre=True)
def addribbon(n):
    x, y = S(n, (12.5, 11.5), (15.5, 14.5))
    k = S(n, 2, 3)
    return medal(n, S(n, 4.5, 5.5), S(n, 3, 4)) + [wire("across", (x - k, y), (x + k, y), acc=True, join=("rise",)), wire("rise", (x, y - k), (x, y + k), acc=True, join=("across",))]


@under("ShiftsTeam", "person", "the hours of the team")
def teamhours(n):
    e = n - 1.5
    x, y = S(n, (5.5, 7.5), (6.5, 9.5))
    return [bx((1.5, 1.5, e, e), "frame", 1.0), Part(poly([(x, y - 3), (x, y), (x + S(n, 3, 3), y)]) if n == 16 else poly([(x, y - 4), (x, y), (x + 3, y)]), name="hands")]


def capsule(n, y):
    """A microphone that lies: a capsule with the holes of its grille."""
    c, w, h = n / 2, S(n, 5.5, 6.5), 4
    return [bx((c - w, y, c + w, y + h), "mic", 2.0, acc=True)] + [sq((x, y + 0.5, x + 1, y + 1.5), f"hole{i}", acc=True) for i, x in enumerate(S(n, (4, 7, 10), (5, 9, 13)))]


@glyph("DeviceMeetingRoomMicrophoneAbove", "a screen with its microphone above", styles=RA)
def roomabove(n):
    return [bx((1.5, 7.5, n - 1.5, n - 1.5), "screen", 1.0)] + capsule(n, 1.5)
