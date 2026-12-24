"""The second part of the set: things with one large sparkle, cards with their content and things from the side, the fifty-sixth batch."""
import math

from core import Part, Path, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_clear import plus
from more_fair import head, ring
from more_mixed import dot
from more_nodes import wire


def sparkle(n, x, y, name="sparkle"):
    """A star of four points on whole pixels, 7 of 16 and 9 of 20 wide; x and y are the corner of its middle pixel."""
    if n == 16:
        u, v, a, b, k = x + 0.5, y + 0.5, 3.5, 0.5, 1.1
        o = Path().M(u + b, v - a).C(u + 0.7, v - k, u + k, v - 0.7, u + a, v - b).L(u + a, v + b).C(u + k, v + 0.7, u + 0.7, v + k, u + b, v + a)
        o = o.L(u - b, v + a).C(u - 0.7, v + k, u - k, v + 0.7, u - a, v + b).L(u - a, v - b).C(u - k, v - 0.7, u - 0.7, v - k, u - b, v - a).Z()
        return Part(o.s(), role="solid", name=name, acc=True)
    q = [(x + 1, y - 4), (x + 1, y - 2), (x + 2, y - 2), (x + 2, y - 1), (x + 3, y - 1), (x + 3, y), (x + 5, y)]
    c = 2 * x + 1
    d = 2 * y + 1
    lower = [(u, d - v) for u, v in reversed(q)]
    left = [(c - u, d - v) for u, v in q]
    upper = [(c - u, v) for u, v in reversed(q)]
    return Part(poly(q + lower + left + upper, closed=True), role="solid", name=name, acc=True)


def star(n, cx, cy, big, name="star"):
    pts = [(cx + (big if i % 2 == 0 else big * 0.45) * math.cos(math.radians(-90 + 36 * i)), cy + (big if i % 2 == 0 else big * 0.45) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]
    return Part(poly(pts, closed=True), role="solid", name=name, acc=True)


def open_ring(n, name="ring"):
    """A ring that leaves its upper right corner to a sparkle."""
    r = S(n, 5.5, 7.5)
    c = S(n, 7, 9)
    y = n - 1.5 - r
    return c, y, Part(arc(c, y, r, S(n, 5, 0), S(n, 265, 270)), name=name)


# A sparkle beside a thing.

@glyph("CheckmarkCircleSparkle", "done, and well", styles=RA)
def checksparkle(n):
    c, y, r = open_ring(n)
    pts = S(n, [(4.5, 9.5), (6.5, 11.5), (9.5, 8.5)], [(5.5, 11.5), (8.5, 14.5), (12.5, 10.5)])
    return [r, Part(poly(pts), name="check"), sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("PlayCircleSparkle", "play what was made for you", styles=RA)
def playsparkle(n):
    c, y, r = open_ring(n)
    pts = S(n, [(5, 6.5), (5, 11.5), (9.5, 9)], [(7, 7.5), (7, 14.5), (13, 11)])
    return [r, Part(poly(pts, closed=True, r=0.5), role="solid", name="play"), sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("ArrowCircleUpSparkle", "a better version", styles=RA)
def upsparkle(n):
    c, y, r = open_ring(n)
    x = S(n, 6.5, 8.5)
    a, b = S(n, (7.5, 12.5), (8.5, 15.5))
    return [r, wire("shaft", (x, b), (x, a), join=("head",)), head("head", x, a, S(n, 2, 3), 0, -1, "shaft"), sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("EmojiSparkle", "a happy face with a sparkle", styles=RA)
def emojisparkle(n):
    c, y, r = open_ring(n)
    eyes = S(n, ((4, 7, 5, 9), (8, 7, 9, 9)), ((6, 8, 7, 11), (11, 8, 12, 11)))
    return [r, *[sq(e, f"eye{i}") for i, e in enumerate(eyes)], *([sq((5, 11, 8, 12), "mouth", join=("left", "right")), sq((4, 10, 5, 11), "left", inner=False, join=("mouth",)), sq((8, 10, 9, 11), "right", inner=False, join=("mouth",))] if n == 16 else [Part(poly([(5.5, 13.5), (7.5, 15.5), (10.5, 15.5), (12.5, 13.5)]), name="mouth")]), sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("LayerDiagonalSparkle", "a new layer", styles=RA)
def layersparkle(n):
    e = n - 1.5
    return [wire("back", (1.5, S(n, 4.5, 5.5)), (1.5, e), (S(n, 11.5, 14.5), e), r=1.0), bx((4.5, 1.5, e, S(n, 11.5, 15.5)), "layer", 1.0), sparkle(n, S(n, 9, 11), S(n, 6, 8))]


@glyph("TargetSparkle", "a goal with a sparkle", styles=RA)
def targetsparkle(n):
    c, y, r = open_ring(n)
    return [r, Part(arc(c, y, S(n, 2.5, 4), S(n, 20, 5), S(n, 250, 265)), name="inner") if n == 20 else dot(c, y, 1, "inner"), *([dot(c, y, 1, "eye")] if n == 20 else []), sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("FlashSparkle", "a clever flash", styles=RA)
def flashsparkle(n):
    pts = S(n, [(4.5, 1.5), (1.5, 8.5), (4.5, 8.5), (3.5, 14.5), (9.5, 6.5), (6.5, 6.5), (7.5, 1.5)], [(5.5, 1.5), (1.5, 10.5), (5.5, 10.5), (4.5, 18.5), (12.5, 8.5), (8.5, 8.5), (9.5, 1.5)])
    return [Part(poly(pts, closed=True, r=0.4), name="bolt", closed=True), sparkle(n, S(n, 11, 14), S(n, 11, 14))]


# Cards, one before the other, with their content.

@glyph("VideoMultiple", "several videos", styles=RA)
def videos(n):
    e = n - 1.5
    y = S(n, 10.5, 13.5)
    return [wire("back", (1.5, S(n, 5.5, 6.5)), (1.5, S(n, 13.5, 16.5)), (S(n, 11.5, 14.5), S(n, 13.5, 16.5)), r=1.0), bx((4.5, S(n, 2.5, 3.5), e, y), "front", 1.0), Part(poly(S(n, [(8, 4.5), (8, 8.5), (11.5, 6.5)], [(10, 6), (10, 11), (14, 8.5)]), closed=True, r=0.3), role="solid", name="play", acc=True)]


@glyph("VideoShortMultiple", "several short videos", styles=RA)
def shorts(n):
    e = S(n, 13.5, 16.5)
    x0, x1 = S(n, (2.5, 5.5), (3.5, 6.5))
    return [wire("back", (x0, S(n, 4.5, 5.5)), (x0, n - 1.5), (S(n, 10.5, 13.5), n - 1.5), r=1.0), bx((x1, 1.5, e, S(n, 11.5, 15.5)), "front", 1.0), Part(poly(S(n, [(8, 4.5), (8, 8.5), (11.5, 6.5)], [(10, 6), (10, 11), (14, 8.5)]), closed=True, r=0.3), role="solid", name="play", acc=True)]


@glyph("StackStar", "the best of a stack", styles=RA)
def stackstar(n):
    e = n - 1.5
    return [wire("top", S(n, (5.5, 1.5), (6.5, 1.5)), S(n, (10.5, 1.5), (13.5, 1.5))), wire("middle", S(n, (3.5, 3.5), (4.5, 4.5)), S(n, (12.5, 3.5), (15.5, 4.5))), bx((1.5, S(n, 5.5, 7.5), e, e), "card", 1.0), star(n, n / 2, S(n, 10.2, 13.3), S(n, 3.4, 4.4))]


@glyph("PhoneKey", "a telephone as the key", styles=RA)
def phonekey(n):
    a = S(n, 2.5, 3.5)
    return [bx((a, 1.5, n - a, n - 1.5), "phone", S(n, 1.0, 1.5)), sq(S(n, (6, 3, 10, 4), (8, 3, 12, 4)), "earpiece"), sq(S(n, (4, 6, 7, 9), (5, 8, 8, 11)), "bow", acc=True, r=0.5, join=("blade",)), sq(S(n, (7, 7, 12, 8), (8, 9, 15, 10)), "blade", acc=True, join=("bow", "bit")), sq(S(n, (10, 8, 11, 10), (12, 10, 13, 12)), "bit", acc=True, join=("blade",))]


@glyph("PersonMail", "write to someone", styles=RA)
def personmail(n):
    r, x, y = S(n, (2.5, 6, 4), (3.5, 8, 5))
    e = n - 1.5
    t = S(n, 9.5, 11.5)
    x0, y0 = S(n, (7.5, 8.5), (9.5, 11.5))
    b = S(n, 5.5, 7.5)
    k = S(n, 2, 3)
    m = (x0 + e) / 2
    return [ring(x, y, r, "head"), Part(poly([(b, e), (1.5, e), (1.5, t), (b, t)], r={1: 0.75, 2: S(n, 2, 3)}), name="body"), bx((x0, y0, e, e), "letter", 0.5, acc=True, join=("flap",)), Part(poly([(x0 + 0.5, y0 + 0.5), (m, y0 + S(n, 3, 4)), (e - 0.5, y0 + 0.5)]), name="flap", acc=True, join=("letter",))]


@glyph("ClipboardTaskAdd", "add a task to the list", styles=RA, offcentre=True)
def cliptask(n):
    a = S(n, 2.5, 3.5)
    b = n - a
    c = n / 2
    k = S(n, 2, 3)
    pts = S(n, [(4.5, 7.5), (5.5, 8.5), (7.5, 6.5)], [(5.5, 9.5), (7.5, 11.5), (10.5, 8.5)])
    return [Part(poly([(S(n, 6.5, 8.5), n - 1.5), (a, n - 1.5), (a, 2.5), (b, 2.5), (b, S(n, 6.5, 8.5))], r=1.0), name="board", join=("clip",)), sq((c - k, 1, c + k, 4), "clip", r=0.5, join=("board",)), Part(poly(pts), name="tick")] + plus(n)


# Vehicles from the side.

def truck(n, wheels=False):
    """A truck whose box is large enough for a mark."""
    y0, y1 = S(n, (3.5, 11.5), (4.5, 14.5))
    b, e = S(n, (9.5, 14.5), (12.5, 18.5))
    r = S(n, 1.5, 2.0)
    w0, w1 = S(n, (4, 12), (5.5, 14.5))
    g = r + S(n, 0.5, 0.5)
    m = S(n, 6.5, 8.5)
    f = S(n, 9.5, 11.5)
    return [Part(poly([(w0 - g - 0.0, y1), (1.5, y1), (1.5, y0), (b, y0), (b, y1)], r={1: 0.5, 2: 0.5, 3: 0.5}), name="box", join=("cab", "floor")), wire("floor", (w0 + g, y1), (w1 - g, y1), join=("box",)), Part(poly([(b, m), (S(n, 12.5, 15.5), m), (e, f), (e, y1), (w1 + g, y1)], r=0.4), name="cab", join=("box",)), *[dot(w, S(n, 12, 14.5), S(n, 2, 2.5), f"wheel{i}", acc=wheels, join=("box", "floor", "cab")) for i, w in enumerate((w0, w1))]]


@glyph("VehicleTruckCheckmark", "it was delivered", styles=RA)
def truckcheck(n):
    return truck(n) + [Part(poly(S(n, [(3.5, 7.5), (4.5, 8.5), (7.5, 5.5)], [(4.5, 8.5), (6.5, 10.5), (10.5, 6.5)])), name="tick", acc=True)]


@glyph("VehicleCarProfile", "a car from the side", styles=RA)
def carside(n):
    y1 = S(n, 11.5, 13.5)
    e = n - 1.5
    r = S(n, 1.5, 2.0)
    w0, w1 = S(n, (4, 12), (5.5, 14.5))
    g = r + S(n, 0.5, 0.5)
    pts = S(n, [(2.5, 11.5), (1.5, 11.5), (1.5, 7.5), (3.5, 7.5), (5.5, 3.5), (10.5, 3.5), (12.5, 7.5), (14.5, 8.5), (14.5, 11.5), (13.5, 11.5)], [(3.0, 13.5), (1.5, 13.5), (1.5, 9.5), (4.5, 9.5), (6.5, 4.5), (12.5, 4.5), (15.5, 9.5), (18.5, 10.5), (18.5, 13.5), (17.0, 13.5)])
    return [Part(poly(pts, r=0.5), name="body", join=("belt",)), wire("floor", (w0 + g, y1), (w1 - g, y1)), ring(w0, y1 + S(n, 0.5, 0), r, "wheel0", acc=True, join=("body", "floor")), ring(w1, y1 + S(n, 0.5, 0), r, "wheel1", acc=True, join=("body", "floor")), wire("belt", S(n, (3.5, 7.5), (4.5, 9.5)), S(n, (12.5, 7.5), (15.5, 9.5)), join=("body", "post")), wire("post", S(n, (8.5, 3.5), (9.5, 4.5)), S(n, (8.5, 7.5), (9.5, 9.5)), join=("body", "belt"))]


# Things.

@glyph("Pipeline", "a pipe between two flanges", styles=RA)
def pipe(n):
    e = n - 1.5
    c = S(n, 7.5, 9.5)
    k, w, h = S(n, (4, 6, 2), (5, 8, 3))
    a, b = 4.5, n - 4.5
    names = ("flange0", "flange1")
    return [bx((1.5, c - w, a, c + w), "flange0", 0.5, join=("top", "bottom")), bx((b, c - w, e, c + w), "flange1", 0.5, join=("top", "bottom")), wire("top", (a, c - k), (b, c - k), join=names), wire("bottom", (a, c + k), (b, c + k), join=names),
            wire("flow", (6.5, c), (b - 2, c), acc=True, join=("arrow",)), head("arrow", b - 2, c, h, 1, 0, "flow", acc=True)]


# Rooms and screens.

def someone(n, x, y0, w, e):
    """A solid person: a round head of 3 or 4 pixels over a body w wide that stands on e."""
    h = S(n, 3, 4)
    return [dot(x, y0 + h / 2, h / 2, "face", acc=True), Part(Path().M(x - w / 2, e).C(x - w / 2, y0 + h + 1.4, x - w / 4, y0 + h + 1, x, y0 + h + 1).C(x + w / 4, y0 + h + 1, x + w / 2, y0 + h + 1.4, x + w / 2, e).Z().s(), role="solid", name="body", acc=True)]


@glyph("ShareScreenPersonOverlay", "someone in front of a screen", styles=RA)
def overlay(n):
    e = n - 1.5
    y1 = S(n, 10.5, 13.5)
    x = S(n, 11.5, 14)
    return [Part(poly([(S(n, 5.5, 7.5), y1), (1.5, y1), (1.5, S(n, 2.5, 2.5)), (e, S(n, 2.5, 2.5)), (e, S(n, 5.5, 6.5))], r=1.0), name="screen")] + someone(n, x, S(n, 7, 8), S(n, 7, 10), n - S(n, 1, 1))


@glyph("ShareScreenPersonOverlayInside", "someone within a shared screen", styles=RA)
def inside(n):
    y0, y1 = S(n, (2.5, 13.5), (2.5, 17.5))
    x = S(n, 10.5, 13)
    return [bx((1.5, y0, n - 1.5, y1), "screen", 1.0)] + someone(n, x, S(n, 5, 6), S(n, 5, 8), S(n, 12, 16))


# More with a sparkle or a star.

@glyph("TabDesktopMultipleSparkle", "new windows, made for you", styles=RA)
def tabsparkle(n):
    e = n - 1.5
    y0, b = S(n, (3.5, 6.5), (4.5, 7.5))
    g = S(n, 6.5, 8.5)
    return [wire("behind", (3.5, 1.5), (n - 3.5, 1.5)), Part(poly([(g, e), (1.5, e), (1.5, y0), (e, y0), (e, b)], r={1: 1.0, 2: 1.0, 3: 1.0}), name="window", join=("bar",)), wire("bar", (1.5, b), (S(n, 9.5, 12.5), b), join=("window",)), sparkle(n, S(n, 11, 14), S(n, 11, 14))]


def caller(n):
    """A video of someone that leaves its upper right corner to a mark."""
    e = n - 1.5
    y0, y1 = S(n, (2.5, 13.5), (3.5, 17.5))
    x, h, t, w, f = S(n, (5.5, 3, 5, 5, 12), (7, 4, 7, 8, 16))
    return [Part(poly([(S(n, 6.5, 8.5), y0), (1.5, y0), (1.5, y1), (e, y1), (e, S(n, 9.5, 11.5))], r=1.0), name="video"), dot(x, t + h / 2, h / 2, "face"), Part(Path().M(x - w / 2, f).C(x - w / 2, t + h + 1.4, x - w / 4, t + h + 1, x, t + h + 1).C(x + w / 4, t + h + 1, x + w / 2, t + h + 1.4, x + w / 2, f).Z().s(), role="solid", name="body")]


@glyph("VideoPersonSparkle", "look your best on a video", styles=RA)
def callersparkle(n):
    return caller(n) + [sparkle(n, S(n, 11, 14), S(n, 4, 5))]


@glyph("VideoPersonStar", "the star of a video", styles=RA)
def callerstar(n):
    return caller(n) + [star(n, S(n, 11.5, 14.5), S(n, 4.9, 6.0), S(n, 3.7, 4.8))]


def corners(n):
    """The four corners of a square."""
    e = n - 1.5
    k = S(n, 3, 3)
    return [Part(poly([(a, c + v * k), (a, c), (a + u * k, c)], r=0.5), name=f"corner{i}") for i, (a, c, u, v) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (e, e, -1, -1), (1.5, e, 1, -1)))]


@glyph("SquareHintSparkles", "something new belongs here", styles=RA)
def hintsparkle(n):
    return corners(n) + [sparkle(n, S(n, 7, 9), S(n, 7, 9))]
