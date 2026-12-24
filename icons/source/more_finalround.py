"""The second part of the set: settings of a turn, flags, wands and what is left over, the hundred and third batch."""
import math

from core import Part, Path, arc, poly
from glyphs2 import S, cut_back, struck
from more import glyph, ground, mark
from more_arrows import RA
from more_fair import ring
from more_hundredth import bluetooth
from more_mixed import dot
from more_nodes import wire
from more_sparks import sparkle


@glyph("ArrowClockwiseDashesSettings", "set how it turns", styles=RA, offcentre=True)
def dashset(n):
    y, k, c, r = S(n, (5.5, 3, 8.056, 6.444), (6.5, 4, 10.006, 8.494))
    e, x = n - 1.5, n - c
    q = r * 0.70711
    out = [Part(Path().M(e, y).L(x + q, c - q).A(r, x + r * math.cos(math.radians(285)), c + r * math.sin(math.radians(285)), sweep=0).s(), name="way", join=("rise", "dash")), wire("rise", (e, y - k), (e, y), join=("way", "dash")), wire("dash", (e - k, y), (e, y), join=("way", "rise"))]
    out += [Part(arc(x, c, r, a, a + 28), name=f"bow{i}") for i, a in enumerate(S(n, (226, 172, 118), (232, 184, 136)))]
    return cut_back(out, mark(n, "gear"), tidy=True)


@glyph("TextGrammarWand", "make the text better", styles=RA, offcentre=True)
def grammarwand(n):
    return cut_back(ground("TextGrammar", n), [sparkle(n, S(n, 11, 14), S(n, 11, 14))], tidy=True)


@glyph("MegaphoneCircle", "news, in a ring", styles=RA)
def newsring(n):
    c = n / 2
    a, m, b, k = S(n, (4, 6, 11, 3), (5, 8, 14, 4))
    return [ring(c, c, c - 1.5, "ring"), Part(poly([(a, c - 1), (m, c - 1), (b, c - k), (b, c + k), (m, c + 1), (m, c + k), (m - S(n, 1, 2), c + k), (m - S(n, 1, 2), c + 1), (a, c + 1)], closed=True), role="solid", name="horn", acc=True)]


@glyph("VideoBluetooth", "a camera on Bluetooth", styles=RA, offcentre=True)
def bluecam(n):
    c, y, r = S(n, (4, 7, 2.5), (5, 8, 3.5))
    return [ring(c, y, r, "camera"), dot(c, y, 1, "lens"), wire("foot", (1.5, S(n, 12.5, 14.5)), (S(n, 6.5, 8.5), S(n, 12.5, 14.5)))] + bluetooth(*S(n, (11.5, 2.5, 3), (14.5, 1.5, 4)), acc=True)


@glyph("PersonCircleOff", "the account is off", styles=RA, offcentre=True)
def noaccount(n):
    c = n / 2
    return struck([ring(c, c, c - 1.5, "ring"), dot(c, S(n, 6, 7), 2, "head"), Part(Path().M(S(n, 4, 5), S(n, 12, 15)).C(S(n, 4.5, 5.5), S(n, 9, 11), S(n, 11.5, 14.5), S(n, 9, 11), S(n, 12, 15), S(n, 12, 15)).Z().s(), role="solid", name="body")], n)


@glyph("Brain", "a brain", styles=RA)
def brain(n):
    return lobe(n, 1, False) + lobe(n, -1, True)


def lobe(n, u, acc):
    """One half of a brain, seen from above: three folds outside, a straight side inside, and one furrow."""
    def x(v):
        return v if u > 0 else n - v
    s = n / 16
    m = n / 2 - 1.5
    pts = [(m, 2.0), (m - 1.5 * s, 0.9), (m - 3.0 * s, 1.6), (m - 3.0 * s, 3.4 * s), (1.7, 3.6 * s), (1.3, 6.2 * s), (2.5, 7.4 * s), (1.2, 8.6 * s), (1.3, 11.4 * s), (2.8, 11.8 * s), (2.8, n - 2.2), (m - 1.2, n - 0.6), (m, n - 2.6)]
    d = Path().M(x(pts[0][0]), pts[0][1])
    for i in range(1, 13, 3):
        d = d.C(*(q for a, b in pts[i:i + 3] for q in (x(a), b)))
    return [Part(d.Z().s(), name=f"lobe{u}", closed=True, acc=acc, join=(f"furrow{u}",)), Part(poly([(x(m), S(n, 7.5, 9.5)), (x(m - S(n, 2, 3)), S(n, 7.5, 9.5))]), name=f"furrow{u}", acc=acc, join=(f"lobe{u}",))]


@glyph("BrainSparkle", "a brain that finds ideas", styles=RA, offcentre=True)
def brainspark(n):
    return cut_back(lobe(n, 1, False) + lobe(n, -1, False), [sparkle(n, S(n, 11, 14), S(n, 11, 14))], tidy=True)
