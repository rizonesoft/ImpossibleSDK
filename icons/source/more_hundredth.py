"""The second part of the set: a camera on Bluetooth, medals, food and vehicles, the hundredth batch."""

from core import Part, Path, poly
from glyphs2 import S, bx, sq, struck
from more import glyph
from more_arrows import RA
from more_clear import cross
from more_nodes import wire
from more_pairings import under


def bluetooth(c, y0, k, acc=False):
    """The rune of Bluetooth: a stem, and two lines that cross on it. It is 4k high."""
    y1 = y0 + 4 * k
    names = ("stem", "high", "low")
    return [wire("stem", (c, y0), (c, y1), acc=acc, join=names[1:]), Part(poly([(c, y0), (c + k, y0 + k), (c - k, y0 + 3 * k)]), name="high", acc=acc, join=("stem", "low")), Part(poly([(c - k, y0 + k), (c + k, y0 + 3 * k), (c, y1)]), name="low", acc=acc, join=("stem", "high"))]


@glyph("BluetoothDisabled", "Bluetooth is off", styles=RA, offcentre=True)
def nobluetooth(n):
    return bluetooth(*S(n, (4.5, 1.5, 3), (5.5, 1.5, 4))) + cross(n, x=S(n, 12.5, 15.5), y=S(n, 12.5, 15.5))


@under("SparkleAction", "bolt", "do it with the assistant")
def sparkact(n):
    c, r, k = S(n, (6.5, 5, 1.2), (8.5, 7, 1.6))
    return [Part(Path().M(c, c - r).C(c + k * 0.6, c - k, c + k, c - k * 0.6, c + r, c).C(c + k, c + k * 0.6, c + k * 0.6, c + k, c, c + r).C(c - k * 0.6, c + k, c - k, c + k * 0.6, c - r, c).C(c - k, c - k * 0.6, c - k * 0.6, c - k, c, c - r).Z().s(), role="solid", name="sparkle")]


@under("ConvertRange", "swap", "make something else of the range")
def convert(n):
    e = n - 1.5
    y, x = S(n, (4.5, 5.5), (7.5, 7.5))
    return [bx((1.5, 1.5, e, e), "range", 1.0, join=("row", "col")), wire("row", (1.5, y), (e, y), join=("range", "col")), wire("col", (x, 1.5), (x, e), join=("range", "row"))]


@glyph("ArrowRoutingRectangleMultiple", "one way to several", styles=RA, mirror=True)
def routes(n):
    e = n - 1.5
    m, a, b = S(n, (7.5, 1.5, 4.5), (9.5, 1.5, 5.5))
    x = S(n, 10.5, 13.5)
    y0, y1 = S(n, (1.5, 5.5), (1.5, 6.5))
    t, k = S(n, 8.5, 11.5), 2
    return [bx((a, m - 2, b, m + 2), "from", 0.5, join=("way",)), wire("way", (b, m), (t, m), acc=True, join=("tip", "from")), Part(poly([(t - 2, m - 2), (t, m), (t - 2, m + 2)]), name="tip", acc=True, join=("way",)),
            bx((x, y0, e, y1), "to0", 0.5), bx((x, n - 1.5 - (y1 - y0), e, e), "to1", 0.5)]


@under("TextEditStyleCharacterA", "pencil", "change the style of the letters")
def stylea(n):
    c, k, h = S(n, (6.5, 5, 11), (7.5, 6, 14))
    y = S(n, 8.5, 10.5)
    return [Part(poly([(c - k, 1.5 + h), (c, 1.5), (c + k, 1.5 + h)]), name="legs", join=("bar",)), wire("bar", (c - k * (y - 1.5) / h, y), (c + k * (y - 1.5) / h, y), join=("legs",))]


@glyph("HeadsetVROff", "the headset for virtual reality is off", styles=RA, offcentre=True)
def novr(n):
    e = n - 1.5
    a, b = S(n, (4.5, 12.5), (5.5, 15.5))
    c = n / 2
    return struck([Part(poly([(1.5, a), (e, a), (e, b), (c + S(n, 2.5, 3.5), b), (c + S(n, 1, 1.5), b - S(n, 2, 3)), (c - S(n, 1, 1.5), b - S(n, 2, 3)), (c - S(n, 2.5, 3.5), b), (1.5, b)], closed=True, r=1.0), name="visor", closed=True)], n) + [sq(S(n, (11, 7, 13, 9), (14, 8, 16, 11)), "eye", r=0.5)]


@glyph("VideoClipOff", "the clip does not play", styles=RA, offcentre=True)
def noclip(n):
    e = n - 1.5
    x, y, k = S(n, (10, 3, 3), (12, 3, 4))
    steps = [q for i in range(k) for q in ((x + i, y + i), (x + i + 1, y + i))] + [q for i in reversed(range(k)) for q in ((x + i + 1, y + 2 * k - 1 - i), (x + i, y + 2 * k - 1 - i))]
    return struck([bx((1.5, 1.5, e, e), "clip", 1.0)], n) + [Part(poly(steps, closed=True), role="solid", name="play")]


@glyph("PlantRagweed", "a weed that makes you sneeze", styles=RA)
def weed(n):
    e, c = n - 1.5, S(n, 7.5, 9.5)
    k = S(n, 4, 5)
    out = [wire("stalk", (c, S(n, 5.5, 5.5)), (c, e), join=("leaf0", "leaf1"))]
    for i, y in enumerate(S(n, (8.5, 12.5), (9.5, 15.5))):
        out.append(Part(poly([(c - k, y - k), (c, y), (c + k, y - k)]), name=f"leaf{i}", join=("stalk",)))
    return out + [sq((x - 0.5, y - 0.5, x + 0.5, y + 0.5), f"pollen{i}", acc=True) for i, (x, y) in enumerate(((c, 2.5), (c - 3, 1.5), (c + 3, 1.5)))]
