"""The second part of the set: dials, signs and small scenes, the fifty-eighth batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_clear import cross, tick
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_sparks import someone, sparkle


def rune(n, x):
    """The Bluetooth sign about the pixel that begins at x."""
    c, t, k = S(n, (x + 0.5, 1.5, 3), (x + 0.5, 1.5, 4))
    names = ("spine", "upper", "lower")
    return [wire("spine", (c, t), (c, t + 4 * k), join=names), Part(poly([(c - k, t + k), (c + k, t + 3 * k), (c, t + 4 * k)]), name="lower", join=names), Part(poly([(c - k, t + 3 * k), (c + k, t + k), (c, t)]), name="upper", join=names)]


@glyph("BluetoothConnected", "joined by Bluetooth", styles=RA)
def btjoined(n):
    x = S(n, 7, 9)
    y = S(n, 7, 9)
    return [*rune(n, x), wire("left", (x - S(n, 5.5, 7.5), y + 0.5), (x - S(n, 4.5, 6.5), y + 0.5), acc=True), wire("right", (x + S(n, 5.5, 7.5), y + 0.5), (x + S(n, 6.5, 8.5), y + 0.5), acc=True)]


def dial(n):
    c = n / 2
    return c, ring(c, c, c - 1.5, "dial")


@glyph("GaugeRotate0", "a dial that points up", styles=RA)
def dialup(n):
    c, r = dial(n)
    return [r, wire("pointer", (c - 0.5, 3.5), (c - 0.5, S(n, 7.5, 9.5)), acc=True)]


@glyph("GaugeRotate315", "a dial that points to the upper left", styles=RA)
def dialleft(n):
    c, r = dial(n)
    a, b = S(n, (5.5, 9.5), (6.5, 11.5))
    return [r, wire("pointer", (a, a), (b, b), acc=True)]


@glyph("Mold", "mold in a dish", styles=RA)
def mold(n):
    c, r = dial(n)
    spots = S(n, ((6, 6, 2), (11, 8, 1), (7, 11, 1)), ((7.5, 7.5, 2.5), (13.5, 10.5, 1.5), (8.5, 13.5, 1.5)))
    return [r, *[dot(x, y, k, f"spot{i}", acc=True) for i, (x, y, k) in enumerate(spots)]]


@glyph("Help2", "help on a card", styles=RA)
def help2(n):
    e = n - 1.5
    x = S(n, 7.5, 9.5)
    q = S(n, "M5.5 6A2 2 0 1 1 8.7 7.6C7.8 8.2 7.5 8.6 7.5 9.5", "M6.5 7A3 3 0 1 1 11.2 9.5C10 10.3 9.5 10.8 9.5 11.5")
    return [bx((1.5, 1.5, e, e), "card", 1.0), Part(q, name="hook", acc=True), sq((x - 0.5, S(n, 11, 13), x + 0.5, S(n, 12, 14)), "dot", acc=True)]


@glyph("UninstallApp", "take a program away", styles=RA)
def uninstall(n):
    e = n - 1.5
    g = S(n, 7.5, 9.5)
    return [Part(poly([(g, e), (1.5, e), (1.5, 1.5), (e, 1.5), (e, g)], r=1.0), name="app")] + cross(n, S(n, 12.5, 15.5), S(n, 12.5, 15.5), S(n, 2, 3))


@glyph("ClearFormatting", "plain letters again", styles=RA)
def clearformat(n):
    x0, x1, y0, y1, m = S(n, (1.5, 7.5, 1.5, 11.5, 6.5), (1.5, 9.5, 1.5, 14.5, 8.5))
    return [Part(poly([(x0, y1), (x0, y0), (x1, y0), (x1, S(n, 7.5, 9.5))], r=S(n, 2, 3)), name="a", join=("bar",)), wire("bar", (x0, m), (x1, m), join=("a",))] + cross(n, S(n, 12.5, 15.5), S(n, 12.5, 15.5), S(n, 2, 3))


@glyph("CalendarCheckmarkSparkle", "a day that was planned for you", styles=RA)
def daysparkle(n):
    e = n - 1.5
    g = S(n, 6.5, 8.5)
    pts = S(n, [(3.5, 8.5), (4.5, 9.5), (6.5, 7.5)], [(4.5, 9.5), (6.5, 11.5), (9.5, 8.5)])
    return [Part(poly([(g, e), (1.5, e), (1.5, 1.5), (e, 1.5), (e, S(n, 6.5, 8.5))], r=1.0), name="calendar", join=("bar",)), wire("bar", (1.5, S(n, 4.5, 5.5)), (e, S(n, 4.5, 5.5)), join=("calendar",)), Part(poly(pts), name="tick"), sparkle(n, S(n, 11, 14), S(n, 11, 14))]


@glyph("MailAllRead", "every mail was read", styles=RA)
def allread(n):
    e = n - 1.5
    c = S(n, 7.5, 9.5)
    y = S(n, 6.5, 7.5)
    k = c - 1.5
    h = S(n, 5, 6)
    return [Part(poly([(S(n, 6.5, 8.5), e), (1.5, e), (1.5, y), (c, y - h), (e - 1, y), *S(n, (), ((e - 1, 9.5),))], r={1: 1.0, 2: 0.5, **S(n, {}, {4: 0.5})}), name="letter", join=("flap",)), Part(poly([(1.5, y), (1.5 + S(n, 4, 5), y + S(n, 4, 5)), (S(n, 7.5, 9.5), y + S(n, 2, 2))]), name="flap", join=("letter",))] + tick(n)


@glyph("DeviceEQChevronDown", "more of the sound settings", styles=RA)
def eqdown(n):
    bars = S(n, ((1.5, 5.5, 10.5), (4.5, 2.5, 13.5), (7.5, 4.5, 11.5), (10.5, 3.5, 7.5), (13.5, 5.5, 7.5)), ((1.5, 6.5, 12.5), (5.5, 2.5, 16.5), (9.5, 5.5, 13.5), (13.5, 3.5, 10.5), (17.5, 6.5, 10.5)))
    x, y, k = S(n, (12.5, 13.5, 2), (15.5, 16.5, 3))
    return [wire(f"bar{i}", (u, a), (u, b)) for i, (u, a, b) in enumerate(bars)] + [Part(poly([(x - k, y - k), (x, y), (x + k, y - k)]), name="chevron", acc=True)]


# Small scenes.

@glyph("Patient", "someone in a bed", styles=RA)
def patient(n):
    e = n - 1.5
    y = S(n, 10.5, 13.5)
    return [wire("post", (1.5, S(n, 3.5, 4.5)), (1.5, S(n, 13.5, 16.5)), join=("bed",)), wire("bed", (1.5, y), (e, y), (e, S(n, 13.5, 16.5)), join=("post",)), dot(S(n, 4.5, 5), S(n, 7.5, 10), S(n, 1.5, 2), "face", acc=True), sq((S(n, 7, 8), S(n, 6, 8), n - 2 + 0, y - 1.5), "blanket", acc=True, r=1.0)]


@glyph("MountainTrail", "a path along the mountains", styles=RA)
def trail(n):
    pts = S(n, [(1.5, 9.5), (6.5, 4.5), (9.5, 7.5), (11.5, 5.5), (14.5, 8.5)], [(1.5, 11.5), (8.5, 4.5), (12.5, 8.5), (14.5, 6.5), (18.5, 10.5)])
    y = S(n, 12, 15)
    dashes_ = S(n, ((1, 4), (6, 10), (12, 15)), ((1, 5), (8, 12), (15, 19)))
    return [Part(poly(pts), name="mountains"), *[wire(f"step{i}", (a + 0.5, y + 0.5), (b - 0.5, y + 0.5), acc=True) for i, (a, b) in enumerate(dashes_)]]


@glyph("ChartPerson", "the figures of someone", styles=RA)
def chartperson(n):
    e = n - 1
    return [wire("axis", (1.5, 1.5), (1.5, n - 1.5), (S(n, 6.5, 7.5), n - 1.5)), sq(S(n, (4, 8, 6, 12), (4, 10, 6, 16)), "bar0"), sq(S(n, (8, 3, 10, 6), (8, 5, 10, 11)) if n == 20 else (7, 4, 9, 8), "bar1")] + someone(n, S(n, 11.5, 15), S(n, 7, 9), S(n, 7, 8), e)
