"""The second part of the set: hands, plants, trucks and texts, the eighty-third batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire
from more_sparks import sparkle


@glyph("DeviceMeetingRoomMicrophoneBelow", "a screen with its microphone below", styles=RA)
def roombelow(n):
    c, w, y = n / 2, S(n, 5.5, 6.5), n - 5.5
    return [bx((1.5, 1.5, n - 1.5, n - 7.5), "screen", 1.0), bx((c - w, y, c + w, y + 4), "mic", 2.0, acc=True)] + [sq((x, y + 0.5, x + 1, y + 1.5), f"hole{i}", acc=True) for i, x in enumerate(S(n, (4, 6, 9, 11), (5, 8, 11, 14)))]


@glyph("ColorFillAccent", "the colour of the fill", styles=RA)
def fillcolour(n):
    y0 = S(n, 5, 6)
    return [sq((1, y0, n - 1, n - y0), "colour", acc=True, r=0.5), wire("line", (1.5, 1.5), (n - 1.5, 1.5)), wire("line1", (1.5, n - 1.5), (n - 1.5, n - 1.5))]


@glyph("InkingToolAccent", "the colour of the ink", styles=RA)
def ink(n):
    return [sq((1, S(n, 11, 14), n - 1, n - 1), "colour", acc=True, r=0.5), Part(poly(S(n, [(1.5, 7.5), (4.5, 4.5), (7.5, 7.5), (13.5, 1.5)], [(1.5, 9.5), (5.5, 5.5), (9.5, 9.5), (17.5, 1.5)])), name="stroke")]


@glyph("DesignIdeas", "ideas for the look", styles=RA)
def designideas(n):
    e = n - 1.5
    x, y = S(n, (6.5, 5.5), (7.5, 6.5))
    return [Part(poly([(S(n, 9.5, 11.5), e), (1.5, e), (1.5, 1.5), (S(n, 6.5, 8.5), 1.5)], r=1.0), name="frame"), Part(poly([(S(n, 9.5, 11.5), e), (e, e), (e, S(n, 9.5, 12.5))], r=1.0), name="frame1", join=("frame",)), sparkle(n, S(n, 11, 14), S(n, 4, 5)), wire("line0", (S(n, 4.5, 5.5), S(n, 7.5, 9.5)), (S(n, 6.5, 8.5), S(n, 7.5, 9.5))), wire("line1", (S(n, 4.5, 5.5), S(n, 10.5, 13.5)), (S(n, 10.5, 13.5), S(n, 10.5, 13.5)))]


@glyph("LaserTool", "a pointer of light", styles=RA, offcentre=True)
def laser(n):
    e = n - 1.5
    x, y = S(n, (4.5, 4.5), (5.5, 5.5))
    k = S(n, 3, 4)
    a = S(n, 8.5, 10.5)
    return [wire("ray0", (x, y - k), (x, y - k + 1), acc=True), wire("ray1", (x - k, y), (x - k + 1, y), acc=True), dot(x + 0.5, y + 0.5, 1, "spot", acc=True), wire("pen", (a, a), (e, e), join=())]


@glyph("VideoBackgroundEffectHorizontal", "another view behind you", styles=RA)
def behind(n):
    e = n - 1.5
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    x, y, k = S(n, (6, 8, 2), (7, 10, 3))
    a, b = S(n, (9.5, 9.5), (11.5, 11.5))
    return [bx((1.5, y0, e, y1), "frame", 1.0), dot(x, y - 1, S(n, 1, 2), "face"), sq((x - S(n, 2, 3), S(n, 9, 12), x + S(n, 2, 3), S(n, 12, 15)), "body", r=1.0),
            Part(poly(S(n, [(8.5, 7.5), (10.5, 5.5), (12.5, 7.5)], [(10.5, 9.5), (13.5, 6.5), (16.5, 9.5)])), name="hill", acc=True)]
