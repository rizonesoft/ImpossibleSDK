"""The second part of the set: plain shapes, lines, numbers, charts, and what is done with shapes."""
from core import Part, Path, circle, poly, rrect
from glyphs2 import S, bx, il, sq
from more import glyph
from more_arrows import turned

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


def dot(x, y):
    """A dot of 2 px that fills its pixels, which a circle of that size does not."""
    return rrect(x - 1, y - 1, x + 1, y + 1, 0.5)


def shape(name, say, g16, g20, r=0.5, way="", mirror=False, off=False):
    """One closed shape. way: turned to another side."""
    glyph(name, say, styles=RF, offcentre=off, mirror=mirror)(lambda n: [Part(poly([turned(n, way)(p) for p in S(n, g16, g20)], closed=True, r=r), name="shape", fill=True, closed=True)])


# ---------------------------------------------------------------- batch 8: shapes
_TRI = [(8, 1.5), (14.5, 13.5), (1.5, 13.5)], [(10, 1.5), (18.5, 17.5), (1.5, 17.5)]
for _name, _way in (("Up", ""), ("Down", "y"), ("Left", "t"), ("Right", "xt")):
    shape("Triangle" + _name, f"a triangle that points {'to the ' if _name in ('Left', 'Right') else ''}{_name.lower()}", *_TRI, way={"Right": "yt"}.get(_name, _way), mirror=_name in ("Left", "Right"), off=True, r=0.0)
shape("Hexagon", "a hexagon", [(8, 1.5), (14.5, 5), (14.5, 11), (8, 14.5), (1.5, 11), (1.5, 5)], [(10, 1.5), (18.5, 6), (18.5, 14), (10, 18.5), (1.5, 14), (1.5, 6)])
shape("Pentagon", "a pentagon", [(8, 1.5), (14.5, 6.5), (12, 14.5), (4, 14.5), (1.5, 6.5)], [(10, 1.5), (18.5, 8), (15.5, 18.5), (4.5, 18.5), (1.5, 8)])
shape("Rhombus", "a rhombus", [(7.5, 1.5), (8.5, 1.5), (14.5, 7.5), (14.5, 8.5), (8.5, 14.5), (7.5, 14.5), (1.5, 8.5), (1.5, 7.5)], [(9.5, 1.5), (10.5, 1.5), (18.5, 9.5), (18.5, 10.5), (10.5, 18.5), (9.5, 18.5), (1.5, 10.5), (1.5, 9.5)], r=0.0)
shape("RectangleLandscape", "a wide rectangle", [(1.5, 3.5), (14.5, 3.5), (14.5, 12.5), (1.5, 12.5)], [(1.5, 4.5), (18.5, 4.5), (18.5, 15.5), (1.5, 15.5)])
shape("RectanglePortrait", "a tall rectangle", [(3.5, 1.5), (12.5, 1.5), (12.5, 14.5), (3.5, 14.5)], [(4.5, 1.5), (15.5, 1.5), (15.5, 18.5), (4.5, 18.5)])


@glyph("Oval", "an oval", styles=RF)
def oval(n):
    a, b, y, r, q = S(n, (1.5, 14.5, 8, 6.5, 4.5), (1.5, 18.5, 10, 8.5, 6.5))
    return [Part(Path().M(a, y).A(r, b, y, ry=q).A(r, a, y, ry=q).Z().s(), name="shape", fill=True, closed=True)]


@glyph("Diamond", "a cut diamond", styles=RF)
def diamond(n):
    pts, y = S(n, ([(4.5, 2.5), (11.5, 2.5), (14.5, 6.5), (8, 14.5), (1.5, 6.5)], 6.5), ([(5.5, 2.5), (14.5, 2.5), (18.5, 7.5), (10, 18.5), (1.5, 7.5)], 7.5))
    return [Part(poly(pts, closed=True), name="stone", fill=True, closed=True, join=("edge",)), Part(poly([(1.5, y), (n - 1.5, y)]), name="edge", inner=True, join=("stone",), knock_d=Path().M(3.5, y).H(n - 3.5).s())]


# ---------------------------------------------------------------- lines
def dashes(n, y, *spans):
    return [Part(Path().M(a, y).H(b).s(), name=f"d{y}{i}") for i, (a, b) in enumerate(spans)]


_DASH, _DOTS = (((1.5, 4.5), (6.5, 9.5), (11.5, 14.5)), ((1.5, 5.5), (7.5, 12.5), (14.5, 18.5))), ((2, 5, 8, 11, 14), (2, 6, 10, 14, 18))


def dots(n, y):
    return [Part(dot(x, y + 0.5), role="solid", name=f"p{i}") for i, x in enumerate(S(n, *_DOTS))]


glyph("Line", "a line", styles=R)(lambda n: [Part(poly([(1.5, n - 1.5), (n - 1.5, 1.5)]), name="line")])
glyph("LineHorizontal1", "a line across", styles=R, offcentre=True, small=True)(lambda n: dashes(n, n / 2 - 0.5, (1.5, n - 1.5)))
glyph("LineHorizontal1Dashes", "a line of dashes", styles=R, offcentre=True, small=True)(lambda n: dashes(n, n / 2 - 0.5, *S(n, *_DASH)))
glyph("LineHorizontal1Dot", "a line of dots", styles=R, offcentre=True, small=True)(lambda n: dots(n, n / 2 - 0.5))
glyph("LineHorizontal1DashDotDash", "a line of dashes and dots", styles=R, offcentre=True, small=True)(
    lambda n: dashes(n, n / 2 - 0.5, *S(n, ((1.5, 5.5), (9.5, 13.5)), ((1.5, 6.5), (12.5, 17.5)))) + [Part(rrect(n / 2 - 1, n / 2 - 1, n / 2, n / 2, 0), role="solid", name="dot")])
glyph("LineHorizontal2DashesSolid", "a line of dashes over a full line", styles=R, offcentre=True, small=True)(lambda n: dashes(n, S(n, 5.5, 6.5), *S(n, *_DASH)) + dashes(n, S(n, 9.5, 12.5), (1.5, n - 1.5)))
glyph("LineHorizontal5", "five lines", styles=R, offcentre=True)(lambda n: [p for i in range(5) for p in dashes(n, 1.5 + i * S(n, 3, 4), (1.5, n - 1.5))])
glyph("LineStyle", "the kind of a line: full, dashes, dots", styles=R, offcentre=True, small=True)(lambda n: dashes(n, S(n, 2.5, 3.5), (1.5, n - 1.5)) + dashes(n, S(n, 7.5, 9.5), *S(n, *_DASH)) + dots(n, S(n, 12.5, 15.5)))
glyph("LineThickness", "the thickness of a line", styles=R, offcentre=True)(lambda n: [sq(b, f"w{i}", inner=False) for i, b in enumerate(S(n, ((1, 2, 15, 3), (1, 6, 15, 8), (1, 11, 15, 14)), ((1, 2, 19, 3), (1, 7, 19, 9), (1, 13, 19, 17))))])
glyph("DividerTall", "a tall divider", styles=R, offcentre=True, small=True)(lambda n: [Part(poly([(n / 2 - 0.5, 1.5), (n / 2 - 0.5, n - 1.5)]), name="line")])
glyph("DividerShort", "a short divider", styles=R, offcentre=True, small=True)(lambda n: [Part(poly([(n / 2 - 0.5, S(n, 4.5, 5.5)), (n / 2 - 0.5, S(n, 11.5, 14.5))]), name="line")])


# ---------------------------------------------------------------- dots
def dotted(xs, ys):
    return [Part(dot(x, y), role="solid", name=f"p{i}{j}") for i, x in enumerate(xs) for j, y in enumerate(ys)]


glyph("MoreVertical", "more, upright", styles=R, small=True)(lambda n: dotted((n / 2,), S(n, (3, 8, 13), (4, 10, 16))))
glyph("ReOrderDotsVertical", "drag to another place, upright", styles=R, small=True)(lambda n: dotted(S(n, (6, 10), (7, 13)), S(n, (3, 8, 13), (4, 10, 16))))
glyph("ReOrderDotsHorizontal", "drag to another place", styles=R, small=True)(lambda n: dotted(S(n, (3, 8, 13), (4, 10, 16)), S(n, (6, 10), (7, 13))))


# ---------------------------------------------------------------- a sign in a ring or a square
def framed(n, parts, square=False):
    f = bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0) if square else Part(circle(n / 2, n / 2, n / 2 - 1.5), name="frame", fill=True, closed=True)
    for p in parts:
        p.inner = p.acc = True
    return [f] + parts


def sign(n, kind):
    m, a, b = n / 2 - 0.5, S(n, 4.5, 5.5), S(n, 10.5, 13.5)
    flat, up = Part(poly([(a, m), (b, m)]), name="flat", join=("post",)), Part(poly([(m, a), (m, b)]), name="post", join=("flat",))
    if kind == "plus":
        return [flat, up]
    if kind == "minus":
        return [flat]
    if kind == "equal":
        return [Part(poly([(a + 1, y), (b, y)]), name=f"e{y}") for y in S(n, (6.5, 9.5), (8.5, 11.5))]
    if kind == "x":
        q = S(n, (5.5, 10.5), (6.5, 13.5))
        return [Part(poly([(q[0], q[i]), (q[1], q[1 - i])]), name=f"x{i}", join=(f"x{1 - i}",)) for i in (0, 1)]
    if kind == "more":
        return [Part(dot(x, n / 2), role="solid", name=f"p{x}") for x in S(n, (5, 8, 11), (6, 10, 14))]
    return [Part(poly(S(n, [(6, 4.5), (11, 8), (6, 11.5)], [(8, 6), (14, 10), (8, 14)]), closed=True, r=0.5), role="solid", name="play")]


for _name, _say, _kind, _square in (("AddCircle", "add, in a ring", "plus", False), ("SubtractCircle", "take away, in a ring", "minus", False), ("EqualCircle", "equal, in a ring", "equal", False), ("MoreCircle", "more, in a ring", "more", False),
                                    ("PlayCircle", "play, in a ring", "play", False), ("AddSquare", "add, in a square", "plus", True), ("SubtractSquare", "take away, in a square", "minus", True), ("DismissSquare", "dismiss, in a square", "x", True)):
    glyph(_name, _say, styles=RFA)(lambda n, k=_kind, s=_square: framed(n, sign(n, k), s))


# ---------------------------------------------------------------- numbers
def digit(d, box):
    """A digit in a box of pixel centres (left, top, right, bottom), its middle on a pixel as well."""
    a, t, b, u = box
    m = (t + u) // 2 + 0.5 if (t + u) % 2 else (t + u) / 2
    m = int(m) + 0.5
    c = int((a + b) / 2) + 0.5
    lines = {0: ([(a, t), (b, t), (b, u), (a, u)], True), 1: ([(c - 1, t + 1), (c, t), (c, u)], False), 2: ([(a, t), (b, t), (b, m), (a, m), (a, u), (b, u)], False), 3: ([(a, t), (b, t), (b, u), (a, u)], False),
             4: ([(a, t), (a, m), (b, m)], False), 5: ([(b, t), (a, t), (a, m), (b, m), (b, u), (a, u)], False), 6: ([(b, t), (a, t), (a, u), (b, u), (b, m), (a + 1, m)], False), 7: ([(a, t), (b, t), (a + 1, u)], False),
             8: ([(a, t), (b, t), (b, u), (a, u)], True), 9: ([(a, u), (b, u), (b, t), (a, t), (a, m), (b - 1, m)], False)}
    pts, closed = lines[d]
    out = [Part(poly(pts, closed=closed, r={1: 0.0, 5: {3: 1.0, 4: 1.0}, 7: 0.0}.get(d, 1.0)), name="digit", closed=closed, join=("more",))]
    more = {3: [(a + 1, m), (b, m)], 4: [(b, t), (b, u)], 8: [(a, m), (b, m)]}.get(d)
    return out + ([Part(poly(more), name="more", join=("digit",))] if more else [])


for _d, _word in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")):
    glyph(f"NumberCircle{_d}", f"{_word}, in a ring", styles=RFA)(lambda n, d=_d: framed(n, digit(d, S(n, (6.5, 4.5, 9.5, 10.5), (7.5, 5.5, 12.5, 13.5)))))


# ---------------------------------------------------------------- charts
def axes(n):
    return Part(poly([(1.5, 1.5), (1.5, n - 1.5), (n - 1.5, n - 1.5)], r=0.5), name="axes")


def blocks(name, say, g16, g20, axis=False, mirror=False, hot=None, **kw):
    """hot: the one bar that takes the accent; beside axes all do."""
    glyph(name, say, styles=RA, offcentre=True, mirror=mirror, **kw)(lambda n: ([axes(n)] if axis else []) + [sq(b, f"b{i}", inner=False, r=0.5, acc=hot in (None, i)) for i, b in enumerate(S(n, g16, g20))])


blocks("DataBarVertical", "a chart of upright bars", ((1, 6, 4, 15), (6, 1, 9, 15), (11, 9, 14, 15)), ((2, 7, 6, 19), (8, 1, 12, 19), (14, 11, 18, 19)), hot=1)
blocks("DataBarVerticalAscending", "a chart of bars that rise", ((1, 10, 4, 15), (6, 6, 9, 15), (11, 1, 14, 15)), ((2, 13, 6, 19), (8, 7, 12, 19), (14, 1, 18, 19)), mirror=True, hot=2)
blocks("DataBarHorizontal", "a chart of flat bars", ((1, 2, 10, 5), (1, 7, 15, 10), (1, 12, 7, 15)), ((1, 2, 13, 6), (1, 8, 19, 12), (1, 14, 9, 18)), mirror=True, hot=1)
blocks("DataBarHorizontalDescending", "a chart of bars that get shorter", ((1, 2, 15, 5), (1, 7, 10, 10), (1, 12, 6, 15)), ((1, 2, 19, 6), (1, 8, 13, 12), (1, 14, 7, 18)), mirror=True, hot=2)
glyph("DataFunnel", "a chart as a funnel", styles=RA, offcentre=True)(lambda n: [Part(poly(p, closed=True), role="solid", name=f"step{i}", acc=i == 2) for i, p in enumerate(S(
    n, ([(1, 2), (15, 2), (13, 5), (3, 5)], [(4, 7), (12, 7), (10, 10), (6, 10)], [(6, 12), (10, 12), (10, 15), (6, 15)]),
    ([(1, 2), (19, 2), (16, 6), (4, 6)], [(5, 8), (15, 8), (12, 12), (8, 12)], [(8, 14), (12, 14), (12, 18), (8, 18)])))])
blocks("GanttChart", "a plan with a bar for each task", ((4, 2, 10, 4), (6, 6, 13, 8), (9, 10, 15, 12)), ((4, 2, 12, 5), (7, 7, 16, 10), (11, 12, 19, 15)), axis=True, mirror=True)
blocks("DataHistogram", "a histogram", ((4, 9, 6, 12), (7, 3, 9, 12), (10, 6, 12, 12), (13, 10, 15, 12)), ((4, 11, 7, 16), (8, 3, 11, 16), (12, 7, 15, 16), (16, 13, 19, 16)), axis=True)
blocks("DataWaterfall", "a chart of steps up and down", ((4, 8, 6, 12), (7, 4, 9, 8), (10, 2, 12, 6), (13, 6, 15, 12)), ((4, 11, 7, 16), (8, 6, 11, 11), (12, 2, 15, 6), (16, 6, 19, 16)), axis=True)


@glyph("DataLine", "a chart with a line", styles=RA, offcentre=True)
def data_line(n):
    return [axes(n), Part(poly(S(n, [(4.5, 10.5), (7.5, 7.5), (9.5, 9.5), (14.5, 4.5)], [(4.5, 13.5), (8.5, 9.5), (11.5, 12.5), (18.5, 5.5)])), name="line", acc=True)]


@glyph("DataScatter", "a chart of points", styles=RA, offcentre=True)
def data_scatter(n):
    return [axes(n)] + [Part(dot(x, y), role="solid", name=f"p{i}", acc=True) for i, (x, y) in enumerate(S(n, ((5, 11), (6, 6), (9, 8), (10, 3), (13, 5)), ((5, 14), (7, 8), (11, 11), (12, 4), (16, 7))))]


# ---------------------------------------------------------------- where things stand
for _name, _way in (("Top", ""), ("Down", "y"), ("Left", "t"), ("Right", "yt")):
    def _padding(n, w=_way):
        at, (a, b, t, u) = turned(n, w), S(n, (4, 12, 4, 6), (5, 15, 4, 7))
        (x0, y0), (x1, y1) = at((a, t)), at((b, u))
        return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), sq((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), "band", acc=True)]
    glyph("Padding" + _name, f"room at the {'bottom' if _name == 'Down' else _name.lower()}", styles=RFA, mirror=_name in ("Left", "Right"))(_padding)


def centred(n, way):
    at, (a, b), (s, u) = turned(n, way), S(n, (3.5, 11.5), (4.5, 14.5)), S(n, (5.5, 9.5), (6.5, 12.5))
    (x0, y0), (x1, y1), m = at((a, s)), at((b, u)), n / 2 - 0.5
    box = bx((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), "box", acc=True)
    return [box] + [Part(poly([at((m, p)), at((m, q))]), name=f"line{p}") for p, q in ((1.5, s - 2), (u + 2, n - 1.5))]


glyph("CenterHorizontal", "in the middle from left to right", styles=RFA, offcentre=True)(lambda n: centred(n, ""))
glyph("CenterVertical", "in the middle from top to bottom", styles=RFA, offcentre=True)(lambda n: centred(n, "t"))


def flipped(n, way):
    """A triangle at one side of an axis, and its picture in outline at the other."""
    at, m = turned(n, way), n / 2 - 0.5
    if way:
        at = lambda p, turn=at: (turn(p)[0] - 1, turn(p)[1]) if p[0] != m else turn(p)      # the wide ends stand to the right, so both move left
    near, far = S(n, ([(5.5, 3.5), (5.5, 12.5), (1.5, 12.5)], [(9.5, 3.5), (9.5, 12.5), (13.5, 12.5)]), ([(7.5, 4.5), (7.5, 15.5), (1.5, 15.5)], [(11.5, 4.5), (11.5, 15.5), (17.5, 15.5)]))
    return [Part(poly([at(p) for p in near], closed=True, r=0.5), name="near", fill=True, closed=True), Part(poly([at(p) for p in far], closed=True, r=0.5), name="far", closed=True, acc=True)] + \
           [Part(poly([at((m, a)), at((m, b))]), name=f"axis{a}") for a, b in S(n, ((1.5, 2.5), (5.5, 6.5), (9.5, 10.5), (13.5, 14.5)), ((1.5, 2.5), (6.5, 7.5), (11.5, 12.5), (16.5, 17.5)))]


glyph("FlipHorizontal", "flip from left to right", styles=RFA, offcentre=True)(lambda n: flipped(n, ""))
glyph("FlipVertical", "flip from top to bottom", styles=RFA, offcentre=True)(lambda n: flipped(n, "t"))


# ---------------------------------------------------------------- two shapes made into one
def pair(n):
    return S(n, ((1.5, 1.5, 9.5, 9.5), (6.5, 6.5, 14.5, 14.5)), ((1.5, 1.5, 12.5, 12.5), (7.5, 7.5, 18.5, 18.5)))


@glyph("ShapeUnion", "two shapes made into one", styles=RFA)
def union(n):
    a, b = pair(n)
    return [Part(poly([(a[0], a[1]), (a[2], a[1]), (a[2], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]), (b[0], a[3]), (a[0], a[3])], closed=True, r=0.5), name="shape", fill=True, closed=True, acc=True)]


@glyph("ShapeIntersect", "what two shapes have in common", styles=RA)
def common(n):
    a, b = pair(n)
    return [bx(a, "a", join=("b", "both")), bx(b, "b", join=("a", "both")), Part(rrect(b[0] - 0.5, b[1] - 0.5, a[2] + 0.5, a[3] + 0.5, 0), role="solid", name="both", acc=True, join=("a", "b"))]


@glyph("ShapeExclude", "two shapes without what they have in common", styles=RFA)
def apart(n):
    a, b = pair(n)
    lo, hi, x, e = b[0] - 2, a[2], a[0], b[2]
    return [Part(poly([(x, x), (hi, x), (hi, lo), (lo, lo), (lo, hi), (x, hi)], closed=True), name="first", fill=True, closed=True),
            Part(poly([(e, e), (n - hi, e), (n - hi, n - lo), (n - lo, n - lo), (n - lo, n - hi), (e, n - hi)], closed=True), name="second", fill=True, closed=True, acc=True)]


@glyph("ShapeSubtract", "one shape without another", styles=RA)
def minus_shape(n):
    a, b = pair(n)
    lo, hi = b[0] - 0.5, a[2] + 0.5
    return [Part(poly([(1, 1), (hi, 1), (hi, lo - 1), (lo - 1, lo - 1), (lo - 1, hi), (1, hi)], closed=True), role="solid", name="left", acc=True), bx(b, "taken")]
