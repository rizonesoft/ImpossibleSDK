"""The second part of the set: four more marks and what carries them, the seventy-fifth batch."""
import math

from core import Part, Path, arc, poly
from glyphs2 import S, sq, struck
from more import MARKS, glyph
from more_arrows import RA
from more_fair import ring
from more_nodes import wire
from more_pairings import frame, under


def spanner(n):
    """A spanner as a mark: a head that is open at the top and a handle to the lower left."""
    b = n - 1
    w = S(n, 8, 10)
    x, y = b - S(n, 2.5, 3.5), b - w + S(n, 2.5, 3.5)
    r = S(n, 2, 3)
    q = r * 0.707
    k = b - 1.5 - (y + q)
    return [Part(arc(x, y, r, 0, 270), name="jaw", acc=True, join=("grip",)), Part(poly([(x - q, y + q), (x - q - k, y + q + k)]), name="grip", acc=True, join=("jaw",))]


def rune(n, c, **kw):
    """The sign of Bluetooth over the whole height, its spine at c."""
    k, e = S(n, 3, 4), n - 1.5
    return [wire("spine", (c, 1.5), (c, e), join=("zig", "zag"), **kw), Part(poly([(c, 1.5), (c + k, 1.5 + k), (c - k, 1.5 + 3 * k)]), name="zig", join=("spine", "zag"), **kw), Part(poly([(c, e), (c + k, e - k), (c - k, e - 3 * k)]), name="zag", join=("spine", "zig"), **kw)]


MARKS.update(spanner=spanner)


@under("WindowWrench", "spanner", "repair the window")
def winrepair(n):
    e, y = n - 1.5, S(n, 4.5, 5.5)
    return [frame(n, "bar"), wire("bar", (1.5, y), (e, y), join=("frame",))]


@under("PersonWrench", "spanner", "someone who repairs")
def mender(n):
    c, r = S(n, (6.5, 2), (8.5, 3))
    return [ring(c, S(n, 3.5, 4.5), r, "face"), Part(Path().M(1.5, n - 1.5).V(S(n, 10.5, 13.5)).A(2, 3.5, S(n, 8.5, 11.5)).H(S(n, 9.5, 13.5)).s(), name="shoulders")]


@under("ArrowTrendingWrench", "spanner", "repair what goes up")
def trend(n):
    e = n - 1.5
    a, b, c = S(n, ((5.5, 6.5), (7.5, 8.5), 3), ((7.5, 7.5), (9.5, 9.5), 4))
    y0 = a[1] + (a[0] - 1.5)
    top = 1.5
    d = b[1] - top
    x = b[0] + d
    return [Part(poly([(1.5, y0), a, b, (x, top)]), name="line", join=("tip",)), Part(poly([(x - c, top), (x, top), (x, top + c)]), name="tip", join=("line",))]


@glyph("SpeakerBluetooth", "sound without a cable", styles=RA)
def soundblue(n):
    a, b, y0, y1, y2, y3 = S(n, (3.5, 6.5, 3.5, 6.5, 9.5, 12.5), (4.5, 8.5, 3.5, 7.5, 12.5, 16.5))
    return [Part(poly([(1.5, y1), (a, y1), (b, y0), (b, y3), (a, y2), (1.5, y2)], closed=True, r=0.5), name="horn")] + rune(n, S(n, 11.5, 14.5), acc=True)


@glyph("BluetoothSearching", "looking for a Bluetooth device", styles=RA)
def seeking(n):
    x = S(n, 8.5, 10.5)
    return rune(n, S(n, 4.5, 5.5)) + [Part(arc(x, n / 2, r, 320, 400), name=f"wave{i}", acc=True) for i, r in enumerate(S(n, (3, 6), (4, 8)))]


@glyph("PenOff", "the pen: off", styles=RA, offcentre=True)
def penoff(n):
    e = n - 1.5
    k = S(n, 3, 3)
    return struck([Part(poly([(1.5, e), (1.5, e - k), (e - k, 1.5), (e, 1.5 + k), (1.5 + k, e)], closed=True, r={3: 0.5, 2: 0.5}), name="pen")], n)


@glyph("ProhibitedSmoking", "no smoking", styles=RA)
def nosmoke(n):
    c = n / 2
    r = c - 1.5
    q = r * math.sqrt(0.5)
    return [sq(S(n, (4, 8, 7, 10), (5, 10, 9, 12)), "smoke"), sq(S(n, (11, 8, 13, 10), (13, 10, 16, 12)), "ash"), wire("smoke2", *S(n, ((11.5, 4.5), (11.5, 6.5)), ((14.5, 5.5), (14.5, 8.5)))), ring(c, c, r, "ring", acc=True, join=("bar",)), Part(poly([(c - q, c - q), (c + q, c + q)]), name="bar", acc=True, join=("ring",))]


@glyph("Fluid", "liquid", styles=RA)
def fluid(n):
    e = n - 1.5
    c = n / 2
    q = S(n, 3.25, 4.25)
    out = []
    for i, y in enumerate(S(n, (3.5, 8, 12.5), (4.5, 10, 15.5))):
        h = S(n, 2, 2.6)
        out.append(Part(Path().M(1.5, y).C(1.5 + q * 0.7, y - h, c - q * 0.7, y - h, c, y).C(c + q * 0.7, y + h, e - q * 0.7, y + h, e, y).s(), name=f"wave{i}", acc=i == 1))
    return out


@glyph("TextColorAccent", "the colour of the text", styles=RA)
def textcolour(n):
    c, w, y, m = S(n, (8, 4, 9.5, 7.5), (10, 5, 12.5, 9.5))
    return [Part(poly([(c - w - 0.5, y), (c - 0.5, 1.5), (c + 0.5, 1.5), (c + w + 0.5, y)]), name="a", join=("bar",)), wire("bar", (c - S(n, 3, 3.5), m), (c + S(n, 3, 3.5), m), join=("a",)), sq((1, S(n, 12, 15), n - 1, n - 1), "colour", acc=True, r=0.5)]
