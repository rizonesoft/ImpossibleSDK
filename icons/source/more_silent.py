"""The second part of the set: more of what is off, the sixtieth batch. Each is drawn for the line from corner to corner: what it is stands in the two corners beside it."""
from core import Part, poly
from glyphs2 import S, bx, sq, struck
from more import glyph
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire
from more_sparks import sparkle


def quiet(name, say):
    """A symbol of what is off, from the parts under the line."""
    return lambda draw: glyph(name, say, styles=RA, offcentre=True)(lambda n: struck(draw(n), n))


def frame(n, y0=1.5, y1=None):
    return bx((1.5, y0, n - 1.5, y1 or n - 1.5), "frame", 1.0)


@quiet("CodeOff", "code: off")
def code(n):
    a, k, c = S(n, (1.5, 4, 7.5), (1.5, 5, 9.5))
    e = n - 1.5
    return [Part(poly([(a + k, c - k), (a, c), (a + k, c + k)]), name="less"), Part(poly([(e - k, c - k), (e, c), (e - k, c + k)]), name="more")]


def viewer(n):
    """A frame of a call with someone in its lower left corner."""
    x, y, r, w, h = S(n, (5, 9, 1, 2, 13), (6, 11, 2, 3, 17))
    return [dot(x, y, r, "face"), sq((x - w, y + r + 1, x + w, h), "body", r=S(n, 0.5, 1.0))]


@quiet("VideoPersonOff", "someone's video: off")
def person(n):
    return [frame(n)] + viewer(n)


@quiet("VideoPersonSparkleOff", "the effects of the camera: off")
def personsparkle(n):
    e = n - 1.5
    g = S(n, 6.5, 8.5)
    s = sparkle(n, *S(n, (11, 4), (14, 5)))
    s.acc = False
    return [Part(poly([(g, 1.5), (1.5, 1.5), (1.5, e), (e, e), (e, S(n, 9.5, 12.5))], r=1.0), name="frame"), s] + viewer(n)


@quiet("ScanTypeOff", "reading of letters: off")
def scantype(n):
    e = n - 1.5
    k = S(n, 3, 4)
    a, b, y, h = S(n, (8.5, 12.5, 4.5, 7.5), (10.5, 14.5, 5.5, 9.5))
    m = (a + b) / 2
    return [Part(poly([(1.5, e - k), (1.5, e), (1.5 + k, e)]), name="corner0"), Part(poly([(e - k, 1.5), (e, 1.5), (e, 1.5 + k)]), name="corner1"),
            wire("top", (a, y), (b, y), join=("stem",)), wire("stem", (m, y), (m, h), join=("top",))]


@quiet("AppsAddInOff", "add-ins: off")
def addins(n):
    a, b = S(n, (5.5, 9.5), (7.5, 11.5))
    e = n - 1.5
    x, y, k = S(n, (11.5, 4.5, 3), (14.5, 5.5, 4))
    return [Part(poly([(a, 1.5), (1.5, 1.5), (1.5, a), (a, a)], closed=True, r=0.5), name="tile0"), bx((1.5, b, a + 1, e), "tile1", 0.5), Part(poly([(b, b), (e, b), (e, e), (b, e)], closed=True, r=0.5), name="tile2"),
            Part(poly([(x, y - k), (x + k, y), (x, y + k), (x - k, y)], closed=True), name="new")]


@quiet("MailOff", "mail: off")
def mail(n):
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    e = n - 1.5
    k = S(n, 5, 6)
    return [bx((1.5, y0, e, y1), "letter", 1.0, join=("flap",)), Part(poly([(e, y0 + S(n, 1, 1)), (e - k, y0 + k + 1)]), name="flap", join=("letter",))]


@quiet("ClosedCaptionOff", "captions: off")
def captions(n):
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    letters = S(n, ((3.5, 8.5, 2, 3), (10.5, 4.5, 2, 3)), ((4.5, 10.5, 3, 3), (12.5, 6.5, 3, 3)))
    return [bx((1.5, y0, n - 1.5, y1), "frame", 1.0)] + [Part(poly([(x + w, y), (x, y), (x, y + h), (x + w, y + h)]), name=f"c{i}") for i, (x, y, w, h) in enumerate(letters)]


@quiet("SparkleOff", "the assistant: off")
def nosparkle(n):
    big = sparkle(n, *S(n, (11, 4), (14, 5)))
    big.acc = False
    x, y = S(n, (3.5, 11.5), (4.5, 14.5))
    k = S(n, 2, 3)
    return [big, wire("small0", (x - k, y), (x + k, y), join=("small1",)), wire("small1", (x, y - k), (x, y + k), join=("small0",))]
