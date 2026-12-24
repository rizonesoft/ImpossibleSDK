"""The second part of the set: people beside things, taps and steps, the sixty-third batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_backs import beside
from more_clear import cross
from more_fair import head, ring
from more_nodes import wire
from more_sparks import someone, sparkle


@glyph("PersonLightbulb", "someone has an idea", styles=RA)
def personbulb(n):
    x, y, r = S(n, (11.5, 10, 2.5), (14.5, 14, 3.5))
    k = S(n, 1, 1)
    return beside(n) + [Part(arc(x, y, r, 135, 405), name="bulb", acc=True), wire("foot", (x - k, n - 1.5), (x + k, n - 1.5), acc=True)]


@glyph("PersonSoundSpatial", "sound from all around someone", styles=RA)
def personsound(n):
    c = n / 2
    r, y, w = S(n, (2.5, 5, 3.5), (3.5, 6, 4.5))
    e, t = n - 1.5, S(n, 10.5, 12.5)
    out = [ring(c, y, r, "head"), Part(poly([(c - w, e), (c - w, t), (c + w, t), (c + w, e)], closed=True, r={1: S(n, 2, 3), 2: S(n, 2, 3), 0: 0.5, 3: 0.5}), name="body")]
    for i, k in enumerate(S(n, (6.5,), (8.5,))):
        out += [Part(arc(c, y, k, -30, 30), name=f"right{i}", acc=True), Part(arc(c, y, k, 150, 210), name=f"left{i}", acc=True)]
    return out


@glyph("MailOpenPerson", "mail that someone read", styles=RA)
def mailperson(n):
    e = n - 1.5
    c = S(n, 7.5, 9.5)
    y = S(n, 7.5, 9.5)
    h = S(n, 6, 8)
    x = S(n, 11.5, 15.5)
    g = S(n, 5.5, 7.5)
    k = S(n, 4, 4)
    return [Part(poly([(g, e), (1.5, e), (1.5, y), (c, y - h), (x, y - h + x - c)], r={1: 1.0, 2: 0.5, 3: 0.5}), name="letter", join=("flap",)), Part(poly([(1.5, y), (1.5 + k, y + k)]), name="flap", join=("letter",))] + someone(n, S(n, 11.5, 14), S(n, 7, 9), S(n, 7, 8), n - 1)


@glyph("GlanceHorizontalSparkle", "cards that were made for you", styles=RA)
def glancesparkle(n):
    e = n - 1.5
    a, b, g = S(n, (5.5, 9.5, 6.5), (7.5, 11.5, 8.5))
    return [bx((1.5, 1.5, e, a), "card0", 1.0), bx((1.5, b - S(n, 1, 1), S(n, 6.5, 8.5), e), "card1", 1.0), sparkle(n, S(n, 11, 14), S(n, 11, 14))]


@glyph("SelectObjectSkewDismiss", "no longer lean the shape", styles=RA)
def skewdismiss(n):
    k = S(n, 3, 4)
    e = n - 1.5
    y0, y1 = S(n, (2.5, 11.5), (2.5, 14.5))
    a = S(n, 5.5, 6.5)
    return [wire("top", (a, y0), (e, y0), join=("side",)), wire("side", (a, y0), (1.5, y1), join=("top", "foot")), wire("foot", (1.5, y1), (S(n, 6.5, 8.5), y1), join=("side",))] + cross(n)


@glyph("DesktopFlow", "steps that the computer does for you", styles=RA)
def desktopflow(n):
    e = n - 1.5
    y1 = S(n, 9.5, 13.5)
    c = n / 2
    a, b, y = S(n, (3, 10, 4), (4, 13, 6))
    k = 3
    return [bx((1.5, 1.5, e, y1), "screen", 1.0), sq((c - 1, y1 + 0.5, c + 1, e - 0.5), "stem"), wire("foot", (S(n, 5.5, 6.5), e), (S(n, 10.5, 13.5), e)), sq((a, y, a + k, y + k), "step0", acc=True), sq((b, y, b + k, y + k), "step1", acc=True),
            sq((a + k + 1, y + 1, b - 1, y + 2), "path", acc=True)]


def twice(n, down):
    """Two rings for two taps, and the way of the finger after them."""
    x, y, r0, r1, a, b, k = S(n, (7.5, 5.5, 4, 2, 11.5, 14.5, 2), (9.5, 6.5, 5, 2, 13.5, 18.5, 3))
    if not down:
        y, a, b = n - y, n - a, n - b
    return [ring(x, y, r0, "tap0"), ring(x, y, r1, "tap1"), wire("shaft", (x, a), (x, b), acc=True, join=("tip",)), head("tip", x, b, k, 0, 1 if down else -1, "shaft", acc=True)]


@glyph("Component2DoubleTapSwipeDown", "tap twice, then swipe down", styles=RA)
def tapdown(n):
    return twice(n, True)


@glyph("Component2DoubleTapSwipeUp", "tap twice, then swipe up", styles=RA)
def tapup(n):
    return twice(n, False)
