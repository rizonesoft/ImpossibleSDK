"""The second part of the set: ways and nodes, sizes, numbers at a corner, and the night."""
import math

from core import Part, Path, circle, poly
from cutback import cut_back
from glyphs2 import S, bx, px, sq
from more import glyph, raw
from more_arrows import RA, RFA, arrow
from more_nodes import wire
from more_things import cloud
from more_ways import tip

R = ("regular",)


# ---------------------------------------------------------------- ways between points
@glyph("Pair", "two that belong together", styles=RA)
def pair(n):
    """Two rings, each through the other: each is open where the other runs over it."""
    m, r, d = n / 2, S(n, 4, 5), S(n, 2.5, 3.5)
    c, up, gap = n / 2, math.atan2(math.sqrt(r * r - d * d), d), 2.4 / r

    def ring(x, at, name, **kw):
        a, b = at + gap, at - gap
        return Part(Path().M(x + r * math.cos(a), c + r * math.sin(a)).A(r, x + r * math.cos(b), c + r * math.sin(b), large=1, sweep=1).s(), name=name, **kw)
    return [ring(m - d, up, "one"), ring(m + d, math.pi + up, "other", acc=True)]


@glyph("Diagram", "boxes and how they hang together", styles=RFA, offcentre=True, mirror=True)
def diagram(n):
    m, x, v = S(n, (7.5, 10.5, 8.5), (9.5, 14.5, 11.5))
    e = 2 * m - 1.5
    top, foot = 3.5, e - 2
    boxes = [bx((a, y - 2, a + 4, y + 2), name, 0.5, join=("way", "ways")) for a, y, name in ((1.5, m, "root"), (x, top, "top"), (x, foot, "foot"))]
    return [*boxes, wire("way", (5.5, m), (v, m), join=("root", "ways"), acc=True), wire("ways", (x, top), (v, top), (v, foot), (x, foot), join=("way", "top", "foot"), acc=True)]


@glyph("FlowArrow", "from here onwards", styles=RFA, mirror=True)
def flow_arrow(n):
    m, w, k = S(n, (7.5, 4, 3), (9.5, 5, 4))
    e = n - 1.5
    return [bx((1.5, m - w / 2, 1.5 + w, m + w / 2), "start", w / 2), *arrow([(1.5 + w + 2, m), (e, m)], k, acc=True)]


@glyph("ArrowRouting", "the way round", styles=RFA, mirror=True, offcentre=True)
def routing(n):
    y, x, k, w, z = S(n, (3.5, 8.5, 2, 4, 11.5), (5.5, 9.5, 3, 4, 14.5))
    e = n - 1.5
    return [bx((1.5, z - w / 2, 1.5 + w, z + w / 2), "start", w / 2, join=()), *arrow([(1.5 + w + 2, z), (x + 1, z), (x + 1, y), (e, y)], k, acc=True)]


def flow_up(n, *way, w=None):
    e, k = n - 1.5, S(n, 3, 4)
    w = w or 4
    return [bx((1.5, e - w, 1.5 + w, e), "start", w / 2), *arrow(list(way), k, acc=True)]


@glyph("ArrowFlowUpRight", "from here up and to the right", styles=RFA, mirror=True, offcentre=True)
def flow_up_right(n):
    e, y = S(n, (14.5, 4.5), (18.5, 5.5))
    q = 3.5
    return flow_up(n, (q, e - 6), (q, y), (e, y))


@glyph("ArrowFlowDiagonalUpRight", "from here straight up to the right", styles=RFA, mirror=True, offcentre=True)
def flow_diagonal(n):
    e, a = S(n, (14.5, 7.5), (18.5, 7.5))
    return flow_up(n, (a, n - a), (e, 1.5))


@glyph("LineFlowDiagonalUpRight", "a line from here to there", styles=RA, mirror=True, offcentre=True)
def line_diagonal(n):
    a, e = 5.5, n - 1
    return [sq((1, e - 3, 4, e), "start", inner=False), sq((e - 3, 1, e, 4), "end", inner=False), wire("line", (a, n - a), (n - a, a), acc=True)]


@glyph("BranchFork", "one line becomes two", styles=RFA, offcentre=True)
def fork(n):
    r, m, a, b, y, z = S(n, (2, 7.5, 3.5, 11.5, 3.5, 12.5), (2, 9.5, 3.5, 15.5, 3.5, 16.5))
    v = S(n, 8.5, 10.5)
    return [Part(circle(a, y, r), name="left", fill=True, closed=True, join=("arms",)), Part(circle(b, y, r), name="right", fill=True, closed=True, join=("arms",)),
            Part(circle(m, z, r), name="foot", fill=True, closed=True, acc=True, join=("stem",)), Part(poly([(a, y + r), (a, v), (b, v), (b, y + r)], r=1.0), name="arms", join=("left", "right", "stem")),
            wire("stem", (m, v), (m, z - r - 1), join=("arms", "foot"))]


@glyph("BranchRequest", "ask to bring a branch in", styles=RFA, offcentre=True, mirror=True)
def request(n):
    r, a, b, y, z = S(n, (2, 3.5, 12.5, 3.5, 12.5), (2, 3.5, 16.5, 3.5, 16.5))
    return [Part(circle(a, y, r), name="top", fill=True, closed=True, join=("stem",)), Part(circle(a, z, r), name="foot", fill=True, closed=True, join=("stem",)), wire("stem", (a, y + r), (a, z - r), join=("top", "foot")),
            Part(circle(b, z, r), name="other", fill=True, closed=True), *arrow([(b, z - r - 1), (b, y), (S(n, 7.5, 8.5), y)], 2, acc=True)]


@glyph("BranchCompare", "compare two branches", styles=RFA, offcentre=True, mirror=True)
def compare(n):
    r, a, b, y, z = S(n, (2, 3.5, 12.5, 3.5, 12.5), (2, 3.5, 16.5, 3.5, 16.5))
    q = S(n, 8.5, 11.5)
    return [Part(circle(a, y, r), name="top", fill=True, closed=True), *arrow([(a, y + r + 1.0), (a, z), (n - q, z)], 2, i="0", acc=True),
            Part(circle(b, z, r), name="other", fill=True, closed=True), *arrow([(b, z - r - 1.0), (b, y), (q, y)], 2, i="1", acc=True)]


# ---------------------------------------------------------------- arrows
@glyph("ArrowFit", "as wide as there is room", styles=RA)
def fit(n):
    m, k = S(n, (7.5, 3), (9.5, 4))
    a, e = S(n, (3.5, 12.5), (3.5, 16.5))
    return [wire("wall0", (1.5, m - k - 1), (1.5, m + k + 1)), wire("wall1", (n - 1.5, m - k - 1), (n - 1.5, m + k + 1)), *arrow([(a, m), (e, m)], S(n, 2, 3), True, acc=True)]


@glyph("ArrowFitIn", "as narrow as it can be", styles=RA)
def fit_in(n):
    m, k, q = S(n, (7.5, 3, 5.5), (9.5, 4, 7.5))
    y = S(n, 2, 3)
    return [sq((n / 2 - 1, m - k - 1.5, n / 2 + 1, m + k + 1.5), "wall", inner=False), *arrow([(1.5, m), (q, m)], y, i="0", acc=True), *arrow([(n - 1.5, m), (n - q, m)], y, i="1", acc=True)]


@glyph("ArrowUpRightDashes", "a dashed way up and to the right", styles=RA, mirror=True, offcentre=True)
def dashed_up(n):
    e, k = n - 1.5, S(n, 7, 9)
    d = [(1.5, 2.5), (4.5, 6.5), (8.5, 9.5)] if n == 16 else [(1.5, 3.5), (5.5, 8.5), (10.5, 13.5)]
    return [wire("head", (e - k, 1.5), (e, 1.5), (e, 1.5 + k), join=("tip",)), tip((e, 1.5), "tip", "head"), *[wire(f"dash{i}", (a, n - a), (b, n - b), acc=True) for i, (a, b) in enumerate(d)]]


@glyph("ArrowWrapUpToDown", "up, over and down again", styles=RA, mirror=True, offcentre=True)
def over(n):
    a, b, k, y = S(n, (3.5, 10.5, 4, 1.5), (4.5, 13.5, 5, 1.5))
    e = n - 1.5
    r = (b - a) / 2
    return [Part(Path().M(a, e).V(y + r).A(r, a + r, y).A(r, b, y + r).s(), name="bend", join=("shaft",)), *arrow([(b, y + r), (b, e)], k, acc=True)]


def in_circle(n, *inside):
    c = n / 2
    for p in inside:
        p.inner = True
    return [Part(circle(c, c, c - 1.5), name="ring", fill=True, closed=True), *inside]


@glyph("ArrowCircleDownUp", "down and up", styles=RFA)
def down_up(n):
    a, y, k = S(n, (5.5, 4.5, 2), (6.5, 5.5, 2))
    return in_circle(n, *arrow([(a, y), (a, n - y)], k, i="0", acc=True), *arrow([(n - a, n - y), (n - a, y)], k, i="1", acc=True))


@glyph("SkipForwardTab", "on to the next tab", styles=RA, mirror=True, offcentre=True)
def skip_tab(n):
    m, k = S(n, (7.5, 3), (9.5, 4))
    e = n - 1.5
    return [bx((1.5, m - 2, 5.5, m + 2), "tab", 0.5), *arrow([(7.5, m), (e - 2, m)], k, acc=True), wire("stop", (e, m - k - 1), (e, m + k + 1), acc=True)]


@glyph("ArrowTrendingLines", "bars and where they are going", styles=RA, offcentre=True)
def trending(n):
    xs, tops, way = S(n, ((3, 7, 11), (12, 10, 9), [(2.5, 8.5), (6.5, 4.5), (8.5, 6.5), (13.5, 1.5)]), ((4, 9, 14), (15, 12, 10), [(2.5, 10.5), (7.5, 5.5), (10.5, 8.5), (17.5, 1.5)]))
    return [*[sq((x, y, x + 2, n - 1), f"bar{i}", inner=False) for i, (x, y) in enumerate(zip(xs, tops))], *arrow(way, S(n, 3, 4), acc=True)]


# ---------------------------------------------------------------- larger and smaller, tables
def resize(n, large):
    e, w = n - 1.5, S(n, 7, 9)
    out = [bx((1.5, e - w, 1.5 + w, e), "small", 0.5, acc=not large)]
    out += [Part(poly([(1.5, e - w - 2), (1.5, 1.5), (e, 1.5), (e, e), (1.5 + w + 2, e)], r=1.0), name="large", acc=large)]
    return out


glyph("ResizeLarge", "make it larger", styles=RA, mirror=True)(lambda n: resize(n, True))
glyph("ResizeSmall", "make it smaller", styles=RA, mirror=True)(lambda n: resize(n, False))


def simple_table(n, *cell):
    m, e = S(n, 7.5, 9.5), n - 1.5
    return [bx((1.5, 1.5, e, e), "frame", 1.0, join=("row", "column")), wire("row", (1.5, m), (e, m), join=("frame", "column")), wire("column", (m, 1.5), (m, e), join=("frame", "row")), *cell]


@glyph("TableSimpleInclude", "this cell too", styles=RA, offcentre=True)
def cell_in(n):
    a, b = S(n, (9, 13), (11, 17))
    return simple_table(n, sq((a, a, b, b), "cell", acc=True))


@glyph("TableSimpleExclude", "not this cell", styles=RA, offcentre=True)
def cell_out(n):
    m, e = S(n, 7.5, 9.5), n - 1.5
    a, b = S(n, (10.5, 14.5), (13.5, 18.5))
    return [Part(poly([(a - 2, e), (1.5, e), (1.5, 1.5), (e, 1.5), (e, a - 2)], r=1.0), name="frame", join=("row", "column")), wire("row", (1.5, m), (e, m), join=("frame", "column")), wire("column", (m, 1.5), (m, e), join=("frame", "row")),
            wire("x0", (a, a), (b, b), acc=True, join=("x1",)), wire("x1", (a, b), (b, a), acc=True, join=("x0",))]


@glyph("TabDesktopMultipleBottom", "more tabs, at the lower edge", styles=RFA, offcentre=True)
def tabs_below(n):
    e, a = n - 1.5, S(n, 4.5, 5.5)
    y, x = S(n, (11.5, 9.5), (14.5, 12.5))
    return [bx((a, 1.5, e, y), "front", 1.0, join=("bar", "tab")), wire("bar", (a, y - 3), (e, y - 3), inner=True, join=("front", "tab"), knock_d=poly([(a + 1, y - 3), (e - 1, y - 3)])), wire("tab", (x, y - 3), (x, y), inner=True, join=("front", "bar"), knock_d=poly([(x, y - 2), (x, y - 1)])),
            Part(poly([(1.5, S(n, 4.5, 5.5)), (1.5, e), (S(n, 11.5, 14.5), e)], r=1.0), name="back", acc=True)]


# ---------------------------------------------------------------- servers, notebooks, films
@glyph("ServerSurface", "a server", styles=RFA)
def server(n):
    a, y, z = S(n, (3.5, 5.5, 11), (4.5, 6.5, 14))
    return [bx((a, 1.5, n - a, n - 1.5), "case", 1.0), wire("slot0", (a + 3, 4.5), (n - a - 3, 4.5), inner=True), wire("slot1", (a + 3, 7.5), (n - a - 3, 7.5), inner=True), sq((n / 2 - 1, z, n / 2 + 1, z + 2), "light", acc=True)]


@glyph("ServerSurfaceMultiple", "servers side by side", styles=RFA)
def servers(n):
    b, z = S(n, (6.5, 10), (8.5, 13))
    out = []
    for i, (x, w) in enumerate(((1.5, b), (n - b, n - 1.5))):
        out += [bx((x, 1.5, w, n - 1.5), f"case{i}", 0.5), wire(f"slot{i}", (x + 2, 4.5), (w - 2, 4.5), inner=True), sq(((x + w) / 2 - 1, z, (x + w) / 2 + 1, z + 2), f"light{i}", acc=True)]
    return out


def tabbed_book(n, tabs):
    x, w = S(n, (11.5, 3), (14.5, 4))
    e = n - 1.5
    return [bx((1.5, 1.5, x, e), "cover", 1.0), *[sq((x + 1.5, y, x + 1.5 + S(n, 2, 3), y + h), f"tab{i}", inner=False, acc=on) for i, (y, h, on) in enumerate(tabs)]]


@glyph("NotebookSection", "a part of a notebook", styles=RFA, mirror=True, offcentre=True)
def section(n):
    return tabbed_book(n, S(n, ((2, 5, True), (9, 2, False), (12, 2, False)), ((2, 7, True), (11, 3, False), (16, 2, False))))


@glyph("NotebookSubsection", "a part within a part", styles=RFA, mirror=True, offcentre=True)
def subsection(n):
    x = S(n, 11.5, 14.5)
    e = n - 1.5
    return [bx((1.5, 1.5, x, e), "cover", 1.0), sq((x + 1.5, 2, n - 1, S(n, 5, 7)), "tab0", inner=False), wire("line", (4.5, 5.5), (x - 3, 5.5), inner=True), wire("line2", (6.5, 8.5), (x - 3, 8.5), inner=True, acc=True),
            sq((x + 1.5, S(n, 7, 9), n - 2, S(n, 9, 12)), "tab1", inner=False)]


@glyph("DocumentSplitHint", "where a page would be split", styles=RFA, offcentre=True)
def split_page(n):
    a, c, y = S(n, (3.5, 3, 7.5), (3.5, 4, 9.5))
    b, e = n - a, n - 1.5
    top, foot = [(a, y - 2), (a, 1.5), (b - c, 1.5), (b, 1.5 + c), (b, y - 2)], [(a, y + 2), (a, e), (b, e), (b, y + 2)]
    halves = [Part(poly(way, r=round_, closed=only == "filled"), name=name + only, only=only, fill=only == "filled", closed=only == "filled") for only in ("outline", "filled") for name, way, round_ in (("top", top, {1: 1.0}), ("foot", foot, {1: 1.0, 2: 1.0}))]
    return [*halves,
            *[wire(f"cut{x}", (x, y), (x + 1, y), acc=True) for x in S(n, (1.5, 5.5, 9.5, 13.5), (1.5, 5.5, 9.5, 13.5, 17.5))]]


@glyph("FilmstripSplit", "where a film is cut in two", styles=RA)
def cut_film(n):
    y, m = S(n, 2.5, 3.5), S(n, 7.5, 9.5)
    e = 2 * m - 1.5
    out = []
    for i, (x, d) in enumerate(((1.5, 1), (e, -1))):
        out += [Part(poly([(m - d * 2, y), (x, y), (x, 2 * m - y), (m - d * 2, 2 * m - y)], r=0.5), name=f"half{i}")]
        out += [sq((min(x + d * 1.5, x + d * 3.5), q, max(x + d * 1.5, x + d * 3.5), q + 2), f"hole{i}{q}") for q in S(n, (4, 9), (6, 11))]
    return [*out, wire("cut", (m, 1.5), (m, 2 * m - 1.5), acc=True)]


# ---------------------------------------------------------------- letters, numbers, curves
def spacing(n, apart):
    """Two bars, as the stems of letters, and the way they go."""
    h, k = S(n, 7.5, 9.5), 2
    y = S(n, 12.5, 16.5)
    left, right = ((S(n, 6.5, 8.5), y), (1.5, y)) if apart else ((1.5, y), (S(n, 6.5, 8.5), y))
    rows = [*arrow([left, right], k, i="0", acc=True), *arrow([(n - left[0], y), (n - right[0], y)], k, i="1", acc=True)]
    letters = [p for i, c in enumerate(S(n, (4.5, 11.5), (5.5, 14.5))) for p in (wire(f"bar{i}", (c - S(n, 2, 3), 1.5), (c + S(n, 2, 3), 1.5), join=(f"stem{i}",)), wire(f"stem{i}", (c, 1.5), (c, h), join=(f"bar{i}",)))]
    return letters + rows


glyph("FontSpaceTrackingIn", "letters closer together", styles=RA, offcentre=True)(lambda n: spacing(n, False))
glyph("FontSpaceTrackingOut", "letters further apart", styles=RA, offcentre=True)(lambda n: spacing(n, True))


@glyph("MathFormatLinear", "a fraction on one line", styles=RA)
def linear(n):
    w = 5
    m = n / 2
    k = S(n, 2.5, 3.5)
    return [bx((1.5, m - w / 2, 1.5 + S(n, 3, 4), m + w / 2), "over", 0.5), bx((n - 1.5 - S(n, 3, 4), m - w / 2, n - 1.5, m + w / 2), "under", 0.5), wire("bar", (m - k + 1, m + k - 1), (m + k - 1, m - k + 1), acc=True)]


@glyph("MathFormatProfessional", "a fraction, one above the other", styles=RA)
def stacked(n):
    m, w, a = n / 2, S(n, 5, 7), 1.5
    y = S(n, 7.5, 9.5)
    return [bx((m - w / 2, 1.5, m + w / 2, 1.5 + S(n, 3, 5)), "over", 0.5), wire("bar", (a, y), (n - a, y), acc=True), bx((m - w / 2, 2 * y - 1.5 - S(n, 3, 5), m + w / 2, 2 * y - 1.5), "under", 0.5)]


@glyph("Omega", "the letter omega", styles=R)
def omega(n):
    m, r, y, e = n / 2, S(n, 5.5, 7.5), S(n, 7, 9), n - 1.5
    k = S(n, 2.5, 3.5)
    d = (r * r - k * k) ** 0.5
    return [Part(Path().M(1.5, e).H(m - k).V(y + d).A(r, m + k, y + d, large=1, sweep=1).V(e).H(n - 1.5).s(), name="omega")]


@glyph("KeyCommand", "the command key", styles=R)
def command(n):
    """A square whose sides run on in a loop at each corner."""
    r, a = S(n, (2, 5.5), (2.5, 6.5))
    b, e = n - a, n - 1.5
    q = 1.5 + r
    loops = [Part(Path().M(x, y).H(x + s * r).A(r, x, y + v * r, large=1, sweep=w).Z().s(), name=f"loop{i}", closed=True, join=("box",) + tuple(f"loop{k}" for k in range(4) if k != i))
             for i, (x, y, s, v, w) in enumerate(((a, a, -1, -1, 1), (b, a, 1, -1, 0), (b, b, 1, 1, 1), (a, b, -1, 1, 0)))]
    return [Part(poly([(a, a), (b, a), (b, b), (a, b)], closed=True), name="box", closed=True, join=tuple(f"loop{k}" for k in range(4))), *loops]


@glyph("ColumnSingleCompare", "one column beside another", styles=RFA)
def beside(n):
    w = S(n, 4, 5)
    e = z = n - 1.5
    return [bx((1.5, 1.5, 1.5 + w, z), "one", 0.5), bx((e - w, 1.5, e, z), "other", 0.5, acc=True), *[sq((n / 2 - 1, y, n / 2 + 1, y + 2), f"dot{y}", inner=False) for y in S(n, (4, 10), (5, 13))]]


@glyph("SineWaveDots", "a wave of points", styles=R)
def wave_dots(n):
    at = S(n, ((1, 7), (4, 3), (7, 7), (10, 11), (13, 7)), ((1, 9), (3, 5), (6, 3), (9, 9), (12, 15), (15, 13), (17, 9)))
    return [sq((x, y, x + 2, y + 2), f"d{x}", inner=False) for x, y in at]


@glyph("BezierCurveSquare", "a curve and its handles", styles=RA)
def bezier(n):
    e = n - 1
    a, b = S(n, (2.5, 13.5), (2.5, 17.5))
    return [Part(Path().M(a, b - 2).C(a, S(n, 5.5, 6.5), n - a, S(n, 10.5, 13.5), n - a, a + 2).s(), name="curve", acc=True), sq((1, e - 3, 4, e), "foot", inner=False), sq((e - 3, 1, e, 4), "top", inner=False)]


@glyph("Space3D", "the three directions of space", styles=RA)
def space(n):
    m, y, k = S(n, (7.5, 8.5, 2), (9.5, 11.5, 3))
    d, q = S(n, (6, 3), (7, 4))
    return [*arrow([(m, y - 1), (m, 1.5)], k, i="0", acc=True), wire("left", (m - d, y + d), (m - 1, y + 1), join=("mid",)), wire("right", (m + d, y + d), (m + 1, y + 1), join=("mid",)), px(m, y, name="mid", join=("left", "right")),
            wire("lt", (m - d, y + d - q), (m - d, y + d), (m - d + q, y + d), join=("left",)), wire("rt", (m + d, y + d - q), (m + d, y + d), (m + d - q, y + d), join=("right",))]


@glyph("TeardropBottomRight", "a round shape with one corner", styles=("regular", "filled"))
def teardrop(n):
    m, r = n / 2, n / 2 - 1.5
    e = n - 1.5
    return [Part(Path().M(e, e).H(m).A(r, m, 1.5, large=1, sweep=1).A(r, e, m, large=0, sweep=1).Z().s(), name="drop", fill=True, closed=True)]


@glyph("ListBarTreeOffset", "bars in steps", styles=RA, mirror=True, offcentre=True)
def steps(n):
    e = n - 1
    rows = S(n, ((1, 1, 3), (4, 6, 9), (4, 12, 15)), ((1, 1, 4), (5, 8, 11), (5, 15, 18)))
    x, y = S(n, (2.5, 13.5), (2.5, 16.5))
    return [sq((rows[0][0], rows[0][1], e, rows[0][2]), "bar0", inner=False), wire("stem", (1.5, S(n, 5.5, 6.5)), (1.5, y)), *[sq((a, b, e, c), f"bar{i + 1}", inner=False, acc=True) for i, (a, b, c) in enumerate(rows[1:])]]


# ---------------------------------------------------------------- something new: a point at the corner
def badge(base, say, name, styles=RFA):
    """The symbol with a point at its upper right, cut back by a pixel."""
    @glyph(name, say, styles=styles, offcentre=True)
    def draw(n):
        parts = raw(base, n)
        for p in parts:
            p.acc = False
        c, r = S(n, ((13, 3), 2), ((16, 4), 3))
        point = Part(circle(c[0], c[1], r), role="solid", name="cut round", acc=True)
        return cut_back(parts, [point])
    return draw


badge("Ringer", "something new to know", "AlertBadge")
badge("Comment", "a comment not read yet", "CommentBadge")
badge("Shield", "a shield with something new", "ShieldBadge")
badge("Mail", "mail not read yet", "MailUnread")


@glyph("NavigationUnread", "a menu with something new", styles=RA, offcentre=True)
def menu_new(n):
    ys, e = S(n, (3.5, 7.5, 11.5), (4.5, 9.5, 14.5)), n - 1.5
    r = 2
    return [wire("top", (1.5, ys[0]), (S(n, 8.5, 11.5), ys[0])), *[wire(f"line{i}", (1.5, y), (e, y)) for i, y in enumerate(ys[1:])], Part(circle(n - 3, ys[0] - 0.5, r), role="solid", name="point", acc=True)]


# ---------------------------------------------------------------- the night
def crescent(x, y, r, name="moon", **kw):
    """A moon by the middle and size of its round, open to the upper right."""
    q, d = r * 0.8, r * 0.64
    a = (r * r - q * q + 2 * d * d) / (2 * d * math.sqrt(2))
    h = math.sqrt(r * r - a * a)
    u = math.sqrt(0.5)
    p0, p1 = (x + (a - h) * u, y - (a + h) * u), (x + (a + h) * u, y - (a - h) * u)
    return Part(Path().M(*p0).A(r, *p1, large=1, sweep=0).A(q, *p0, large=0, sweep=1).Z().s(), name=name, fill=True, closed=True, **kw)


@glyph("WeatherPartlyCloudyNight", "moon and clouds", styles=RFA, offcentre=True)
def night(n):
    front = cloud(*S(n, (4.5, 14.5, 14.5, 2.5, (9.5, 10.5, 3)), (5.5, 18.5, 18.5, 3, (12, 13.5, 4))), name="cut round")
    return cut_back([crescent(*S(n, (5, 5, 3.5), (6.5, 6.5, 5)), acc=True)], [front], tidy=True)


@glyph("WeatherHaze", "haze before the sun", styles=RFA, offcentre=True)
def haze(n):
    m, r, y = S(n, (8, 3.5, 8.5), (10, 4.5, 10.5))
    return [Part(Path().M(m - r, y - 2).V(y - 3).A(r, m + r, y - 3).V(y - 2).Z().s(), name="sun", fill=True, closed=True, acc=True),
            wire("near", (1.5, y), (n - 1.5, y)), *[wire(f"haze{i}", (p, y + d), (z, y + d)) for i, (p, z, d) in enumerate(S(n, ((3.5, 12.5, 2), (1.5, 9.5, 4)), ((3.5, 16.5, 3), (1.5, 11.5, 6))))]]


# ---------------------------------------------------------------- pages and lines
def turned(n, left):
    """A capital T on its side, and the way its line is read."""
    x, k = S(n, (8.5, 2), (10.5, 3))
    e, c = n - 1.5, S(n, 12.5, 15.5)
    f = (lambda p: (n - p[0], p[1])) if left else (lambda p: p)
    ys = (e, 1.5) if left else (1.5, e)
    m = S(n, 7.5, 9.5)
    d = S(n, 4, 5)
    return [wire("bar", f((x, m - d)), f((x, m + d)), join=("stem",)), wire("stem", f((x, m)), f((1.5, m)), join=("bar",)), *arrow([f((c, ys[0])), f((c, ys[1]))], k, acc=True)]


glyph("TextDirectionRotate90Right", "text that is read downwards", styles=RA)(lambda n: turned(n, False))
glyph("TextDirectionRotate90Left", "text that is read upwards", styles=RA)(lambda n: turned(n, True))


@glyph("DocumentPageNumber", "the number of a page", styles=RFA)
def page_number(n):
    a, c, y = S(n, (3.5, 3, 7), (3.5, 4, 9))
    b, e = n - a, n - 1.5
    m = n / 2
    return [Part(poly([(a, 1.5), (b - c, 1.5), (b, 1.5 + c), (b, e), (a, e)], closed=True, r={0: 1.0, 3: 1.0, 4: 1.0}), name="page", fill=True, closed=True),
            sq((m - 1, y, m + 1, n - S(n, 3, 4)), "one", acc=True), sq((m - 2, y, m - 1, y + 2), "flag", acc=True, join=("one",))]


@glyph("BroadActivityFeed", "what has happened, the newest first", styles=RFA, mirror=True, offcentre=True)
def feed(n):
    x, w = S(n, (6.5, 4), (7.5, 4))
    e = n - 1.5
    out = []
    for i, y in enumerate(S(n, (2.5, 10.5), (3.5, 13.5))):
        out += [bx((1.5, y, 1.5 + w - 1, y + 3), f"who{i}", 0.5, acc=i == 0), wire(f"what{i}", (x + 1, y), (e, y)), wire(f"when{i}", (x + 1, y + 3), (e - 3, y + 3))]
    return out


@glyph("Scratchpad", "a pad for quick notes", styles=RFA)
def pad(n):
    a, y = S(n, (2.5, 3.5), (3.5, 3.5))
    e = n - 1.5
    lines = S(n, ((5.5, 8.5, 7.5), (7.5, 10.5, 10.5)), ((6.5, 10.5, 7.5), (9.5, 13.5, 10.5), (6.5, 9.5, 13.5)))
    return [bx((a, y, n - a, e), "pad", 1.0), *[sq((q, 1, q + 1, y), f"ring{q}", inner=False, join=("pad",)) for q in S(n, (4, 6, 9, 11), (5, 8, 11, 14))],
            *[wire(f"ink{i}", (p, h), (q, h), inner=True, acc=True) for i, (p, q, h) in enumerate(lines)]]
