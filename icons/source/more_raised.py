"""The second part of the set: hands, and marks on what is kept in sync, the ninety-fifth batch."""
from core import Part, Path, arc, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_sparks import sparkle


def hand(n, u=1, acc=True):
    """A raised hand, its thumb to the left (u=1) or to the right (u=-1): the round tips of the fingers, the lines between them, the palm and the thumb."""
    def x(v):
        return v if u > 0 else n - v
    xs, q, low = S(n, ((4.5, 7.5, 10.5, 13.5), 1.5, 7.5), ((5.5, 8.5, 11.5, 14.5, 17.5), 1.5, 9.5))
    tops = S(n, (2.5, 1.5, 3.5), (3.5, 1.5, 2.5, 4.5))
    gaps = tuple(f"gap{i}" for i in range(1, len(xs) - 1))
    e, w = n - 1.5, S(n, 2.0, 3.0)
    out = []
    for i, y in enumerate(tops):
        a, b = x(xs[i]), x(xs[i + 1])
        out.append(Part(arc((a + b) / 2, y + q, q, 180, 360), name=f"tip{i}", join=(*gaps, "side", "palm", *(f"tip{k}" for k in range(len(tops)) if k != i))))
    for i in range(1, len(xs) - 1):
        out.append(wire(f"gap{i}", (x(xs[i]), min(tops[i - 1], tops[i]) + q), (x(xs[i]), low), join=tuple(f"tip{k}" for k in range(len(tops)))))
    a, b, y = S(n, (4.5, 5.5, 9.5), (5.5, 7.5, 12.5))
    out.append(wire("side", (x(a), tops[0] + q), (x(a), y), join=("tip0", "thumb")))
    out.append(Part(poly([(x(xs[-1]), tops[-1] + q), (x(xs[-1]), e), (x(b), e)], r=w), name="palm", join=(f"tip{len(tops) - 1}", "thumb")))
    thumb = S(n, [(4.5, 9.5), (3.5, 8.5), (1.5, 10.5), (5.5, 14.5)], [(5.5, 12.5), (3.5, 10.5), (1.5, 12.5), (7.5, 18.5)])
    return out + [Part(poly([(x(p), v) for p, v in thumb]), name="thumb", acc=acc, join=("side", "palm"))]


@glyph("HandLeft", "a hand with its thumb to the left", styles=RA, offcentre=True)
def handleft(n):
    return hand(n)


@glyph("HandRight", "a hand with its thumb to the right", styles=RA, offcentre=True)
def handright(n):
    return hand(n, -1)


@glyph("HandLeftChat", "ask with your hand up", styles=RA, offcentre=True)
def handchat(n):
    out = cut_back(hand(n, acc=False), mark(n, "chat"), tidy=True)
    return out + [wire("side1", (13.5, 5), (13.5, 7.5), join=("tip2",))] if n == 16 else out


@glyph("HandOpenHeart", "a hand that gives its heart", styles=RA)
def handheart(n):
    e = n - 1.5
    x, q, z = S(n, (4, 2, 8), (5, 2.5, 10))
    y = 1 + q
    return [Part(Path().M(x, y).A(q, x + 2 * q, y).A(q, x + 4 * q, y).C(x + 4 * q, y + 1.2 * q, x + 3 * q, y + 1.6 * q, x + 2 * q, z).C(x + q, y + 1.6 * q, x, y + 1.2 * q, x, y).Z().s(), role="solid", name="heart", acc=True),
            Part(poly(S(n, [(1.5, 9.5), (3.5, 9.5), (5.5, 11.5), (e, 11.5), (e, e), (1.5, e)], [(1.5, 12.5), (4.5, 12.5), (6.5, 14.5), (e, 14.5), (e, e), (1.5, e)]), r={3: 1.0, 4: 1.0}), name="hand")]


def stick(n):
    """A USB stick for the lower right corner, its connector down, so that nobody takes it for a lock."""
    x, y = S(n, (12, 7), (16, 9))
    w = S(n, 3, 3)
    m = S(n, 11, 14)
    return [sq((x - w, y, x + w, m), "stick", acc=True, r=0.5, join=("tip",)), Part(poly([(x - 1.5, m), (x - 1.5, n - 1.5), (x + 1.5, n - 1.5), (x + 1.5, m)]), name="tip", acc=True, join=("stick",))]


@glyph("TVUSB", "a television with a stick", styles=RA, offcentre=True)
def tvstick(n):
    e = n - 1.5
    y = S(n, 11.5, 14.5)
    return cut_back([bx((1.5, 1.5, e, y), "screen", 1.0), wire("foot", (S(n, 4.5, 5.5), e), (S(n, 11.5, 14.5), e))], stick(n), tidy=True)


@glyph("VideoUSB", "a camera with a stick", styles=RA, offcentre=True)
def camstick(n):
    c, r = S(n, (6, 4.5), (7, 5.5))
    return cut_back([ring(c, c, r, "camera"), dot(c, c, S(n, 1, 2), "lens"), wire("foot", (S(n, 2.5, 3.5), S(n, 12.5, 15.5)), (S(n, 8.5, 10.5), S(n, 12.5, 15.5)))], stick(n), tidy=True)


@glyph("SpeakerUsb", "a speaker with a stick", styles=RA, offcentre=True)
def boxstick(n):
    a, b = S(n, (1.5, 10.5), (1.5, 14.5))
    c = (a + b) / 2
    return cut_back([bx((a, 1.5, b, n - 1.5), "box", 1.0), dot(c, S(n, 4, 5), 1, "top"), dot(c, S(n, 10, 13), S(n, 2, 3), "cone")], stick(n), tidy=True)


@glyph("ProtocolHandler", "what opens a link", styles=RA, offcentre=True)
def handler(n):
    e = n - 1.5
    y = S(n, 4.5, 5.5)
    return cut_back([bx((1.5, 1.5, e, e), "window", 1.0, join=("bar",)), wire("bar", (1.5, y), (e, y), join=("window",))], mark(n, "link"), tidy=True)


@glyph("WindowFingerprint", "open the window with your finger", styles=RA, offcentre=True)
def fingerwin(n):
    e = n - 1.5
    y = S(n, 4.5, 5.5)
    x, r = S(n, (11.5, 3), (14.5, 4))
    m = e - S(n, 4, 5)
    m = S(n, 10.5, 13.5)
    return cut_back([bx((1.5, 1.5, e, e), "window", 1.0, join=("bar",)), wire("bar", (1.5, y), (e, y), join=("window",))],
                    [Part(Path().M(x - r, e - S(n, 2, 2)).V(m).A(r, x + r, m).V(e).s(), name="ridge", acc=True), Part(Path().M(x - r + 2, e).V(m).A(r - 2, x + r - 2, m).V(e - 2).s(), name="core", acc=True)], tidy=True)


@glyph("Autopilot", "it drives itself", styles=RA, offcentre=True)
def selfdrive(n):
    c, r = S(n, (7, 5.5), (9, 7.5))
    return cut_back([ring(c, c, r, "wheel", join=("spoke0", "spoke1")), wire("spoke0", (c - r, c - 0.5), (c + r, c - 0.5), join=("wheel", "spoke1")), wire("spoke1", (c - 0.5, c - 0.5), (c - 0.5, c + r), join=("wheel", "spoke0"))], [sparkle(n, S(n, 11, 14), S(n, 11, 14))], tidy=True)
