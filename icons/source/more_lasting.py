"""The second part of the set: plugs, boards, bulbs and what turns, the ninety-seventh batch."""
import math

from core import Part, Path, arc, poly
from glyphs2 import S, bx, cut_back
from more import MORE, glyph, mark
from more_arrows import RA
from more_nodes import wire


@glyph("BookOpenLightbulb", "a book of ideas", styles=RA, offcentre=True)
def bookidea(n):
    c, y0, y1 = S(n, (7.5, 8.5, 14.5), (9.5, 11.5, 18.5))
    e = 2 * c - 1.5
    x, y, r = S(n, (7.5, 3.5, 2), (9.5, 4.5, 3))
    book = [Part(poly([(c, y0 + 1), (c - 1, y0), (1.5, y0), (1.5, y1 - 1), (c - 1, y1 - 1), (c, y1)], r={2: 0.5, 3: 0.5}), name="left", join=("fold", "right")), Part(poly([(c, y0 + 1), (c + 1, y0), (e, y0), (e, y1 - 1), (c + 1, y1 - 1), (c, y1)], r={2: 0.5, 3: 0.5}), name="right", join=("fold", "left")), wire("fold", (c, y0 + 1), (c, y1), join=("left", "right"))]
    return book + [Part(arc(x, y, r, 150, 390), name="bulb", acc=True), wire("base", (x - 1, y + r + 1), (x + 1, y + r + 1), acc=True)]


@glyph("DeveloperBoardLightningToolbox", "tools for a board under power", styles=RA, offcentre=True)
def boardtools(n):
    a, b = S(n, (3.5, 12.5), (3.5, 15.5))
    pins = [wire(f"p{i}", *q, join=("board",)) for i, q in enumerate((((S(n, 6.5, 7.5), 1.5), (S(n, 6.5, 7.5), a)), ((S(n, 9.5, 11.5), 1.5), (S(n, 9.5, 11.5), a)), ((1.5, S(n, 6.5, 7.5)), (a, S(n, 6.5, 7.5))), ((1.5, S(n, 9.5, 11.5)), (a, S(n, 9.5, 11.5)))))]
    q = S(n, [(7.5, 5.5), (5.5, 7.5), (7.5, 7.5), (5.5, 9.5)], [(9.5, 5.5), (6.5, 8.5), (9.5, 8.5), (6.5, 11.5)])
    bolt = [wire(f"bolt{i}", q[i], q[i + 1], join=tuple(f"bolt{k}" for k in range(3) if k != i)) for i in range(3)]
    return cut_back([bx((a, a, b, b), "board", 1.0, join=("p0", "p1", "p2", "p3")), *bolt] + pins, mark(n, "kit"), tidy=True)


@glyph("EarthLeaf", "care for the world", styles=RA, offcentre=True)
def green(n):
    a, e = S(n, (9, 15), (12, 19))
    m, k = (a + e) / 2, S(n, 1.5, 2)
    leaf = [Part(Path().M(e, a).V(m).C(e, e - k, e - k, e, m, e).H(a).V(m).C(a, a + k, a + k, a, m, a).Z().s(), role="solid", name="leaf", acc=True),
            Part(Path().M(a + 1.5, e - 1.5).L(e - S(n, 2.5, 2.5), a + S(n, 2.5, 2.5)).s(), name="vein", hole=True)]
    globe = MORE["Earth"]["fn"](n)
    for p in globe:
        p.acc = False                                   # the leaf has the accent
    return cut_back(globe, leaf, tidy=True)


@glyph("StarEmphasis", "a star that shines", styles=RA)
def shine(n):
    c, r = n / 2, S(n, 5, 6.5)
    pts = [(c + q * math.sin(k * math.pi / 5), c + 0.3 - q * math.cos(k * math.pi / 5)) for k in range(10) for q in [r * (1 if k % 2 == 0 else 0.5)]]
    k = S(n, 1, 2)
    e = n - 1.5
    return [Part(poly(pts, closed=True), name="star", closed=True)] + [wire(f"ray{i}", p, q, acc=True) for i, (p, q) in enumerate((((1.5, 1.5), (1.5 + k, 1.5 + k)), ((e, 1.5), (e - k, 1.5 + k)), ((1.5, e), (1.5 + k, e - k)), ((e, e), (e - k, e - k))))]


@glyph("MailFishHook", "mail that is a trap", styles=RA, offcentre=True)
def bait(n):
    e = n - 1.5
    c, k = S(n, (7.5, 3), (9.5, 4))
    y0, y1, f = S(n, (1.5, 10.5, 3.5), (2.5, 13.5, 4.5))
    x, w = S(n, (14.5, 5), (18.5, 6))
    hook = [Part(poly([(x, S(n, 7.5, 9.5)), (x, e), (x - w, e), (x - w, e - S(n, 4, 5))], r=S(n, 2.0, 2.5)), name="hook", acc=True, join=("barb",)), wire("barb", (x - w, e - S(n, 4, 5)), (x - w + 2, e - S(n, 2, 3)), acc=True, join=("hook",))]
    return cut_back([bx((1.5, y0, e, y1), "letter", 1.0), Part(poly([(c - k, f), (c, f + k), (c + k, f)]), name="flap")], hook, tidy=True)


@glyph("PipelineArrowCurveDown", "down the pipeline", styles=RA, offcentre=True)
def pipedown(n):
    a, y0, y1 = S(n, (4.5, 3.5, 7.5), (5.5, 4.5, 9.5))
    b, e = S(n, (10.5, 14.5), (13.5, 17.5))
    z = y0 + y1 - 1.5
    return cut_back([bx((1.5, 1.5, a, z), "flange0", 0.5, join=("top", "low")), bx((b, 1.5, e, z), "flange1", 0.5, join=("top", "low")), wire("top", (a, y0), (b, y0), join=("flange0", "flange1")), wire("low", (a, y1), (b, y1), join=("flange0", "flange1"))], mark(n, "down"), tidy=True)
