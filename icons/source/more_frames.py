"""The second part of the set: frames, squares and rings, what is arranged in them, and lines of text, the eighteenth batch."""
from core import Part, Path, arc, circle, poly
from glyphs2 import S, bx, il, iv, rule, sq
from more import glyph
from more_arrows import arrow

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


def ln(pts, name, *join, r=0.0, **kw):
    return Part(poly(pts, r=r), name=name, join=join, **kw)


def full(n, r=1.0, **kw):
    """The square frame that fills the grid."""
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", r, **kw)


def wide(n, r=1.0, **kw):
    return bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "frame", r, **kw)


def down(x, y0, y1, name, frame="frame"):
    """A line from the top to the foot of a frame. In Filled its cut leaves a rim of 1 px."""
    return Part(Path().M(x, y0).V(y1).s(), name=name, inner=True, join=(frame,), knock_d=Path().M(x, y0 + 1).V(y1 - 1).s())


def hinted(n, a=1.5, b=None):
    """A square of short lines: its corners and the middle of each side."""
    b = n - a if b is None else b
    k = S(n, 2, 3)
    m = (a + b) / 2
    out = [ln([(x, y + sy * k), (x, y), (x + sx * k, y)], f"corner{i}", r=1.0) for i, (x, y, sx, sy) in enumerate(((a, a, 1, 1), (b, a, -1, 1), (b, b, -1, -1), (a, b, 1, -1)))]
    out += [ln([(m - 1.5, y), (m + 1.5, y)], f"side{i}") for i, y in enumerate((a, b))] + [ln([(x, m - 1.5), (x, m + 1.5)], f"side{i + 2}") for i, x in enumerate((a, b))]
    return out


# ---- squares and rings
glyph("SquareHint", "the place of a square", styles=R)(hinted)


@glyph("SquareShadow", "a square with a shadow", styles=RFA, offcentre=True)
def _(n):
    b = n - 4.5
    return [bx((1.5, 1.5, b, b), "square", 1.0), sq((4, n - 3, n - 1, n - 1), "shade0", inner=False, acc=True), sq((n - 3, 4, n - 1, n - 3), "shade1", inner=False, acc=True, join=("shade0",))]


@glyph("CircleShadow", "a circle with a shadow", styles=RFA, offcentre=True)
def _(n):
    c, r = S(n, (6.5, 5), (8.5, 7))
    return [Part(circle(c, c, r), name="ring", closed=True, fill=True), Part(arc(*S(n, (8, 8, 6.5), (10, 10, 8.5)), 0, 90), name="shade", acc=True)]


@glyph("SquaresNested", "a square in a square", styles=RF)
def _(n):
    a = S(n, 5.5, 6.5)
    return [full(n), bx((a, a, n - a, n - a), "inner", 0.5, fill=False, inner=True)]


@glyph("TransparencySquare", "how much shines through", styles=R)
def _(n):
    k = S(n, 3, 4)
    a = 2
    return [full(n, fill=False)] + [sq((a + k * i, a + k * j, a + k * (i + 1), a + k * (j + 1)), f"q{i}{j}", inner=False, join=("frame", *(f"q{i + p}{j + q}" for p in (-1, 1) for q in (-1, 1)))) for i in range(4) for j in range(4) if (i + j) % 2 == 0]


@glyph("CircleHalfFill", "a ring with one half solid", styles=R)
def _(n):
    c, r = n / 2, n / 2 - 1.5
    return [Part(circle(c, c, r), name="ring", closed=True, join=("half",)), Part(Path().M(c, c - r).A(r, c, c + r, sweep=1).Z().s(), role="solid", name="half", join=("ring",))]


@glyph("CircleMultipleConcentric", "a ring in a ring", styles=RF)
def _(n):
    c = n / 2
    return [Part(circle(c, c, n / 2 - 1.5), name="ring", closed=True, fill=True), Part(circle(c, c, S(n, 3.5, 4.5)), name="inner", closed=True, inner=True)]


@glyph("Triangle", "a triangle", styles=RF)
def _(n):
    k, y0, y1 = S(n, (6.5, 1.5, 14.5), (8.5, 2.5, 17.5))
    return [Part(poly([(n / 2, y0), (n / 2 + k, y1), (n / 2 - k, y1)], closed=True, r=0.5), name="tri", closed=True, fill=True)]


# ---- order in depth
@glyph("PositionForward", "one step to the front", styles=RA)
def _(n):
    k = S(n, 7, 9)
    b = n - 1.5 - k
    return [sq((1, 1, 2 + k, 2 + k), "moves", inner=False, r=1, acc=True), ln([(k + 3.5, b), (b + k, b), (b + k, b + k), (b, b + k), (b, k + 3.5)], "behind", r=0.5)]


@glyph("PositionBackward", "one step to the back", styles=RA)
def _(n):
    k = S(n, 7, 9)
    b = n - 1.5 - k
    e = b - 1.5
    return [Part(poly([(1, 1), (2 + k, 1), (2 + k, e), (e, e), (e, 2 + k), (1, 2 + k)], closed=True, r={0: 1, 1: 1, 5: 1}), role="solid", name="moves", acc=True), bx((b, b, b + k, b + k), "front", 0.5, fill=False)]


@glyph("PositionToFront", "to the front of all", styles=RA)
def _(n):
    a, b = S(n, (4, 12), (5, 15))
    c, k = S(n, (1.5, 4), (1.5, 5))
    return [sq((a, a, b, b), "moves", inner=False, r=1, acc=True), ln([(c, c + k + 1), (c, c), (c + k + 1, c)], "behind0", r=0.5), ln([(n - c, n - c - k - 1), (n - c, n - c), (n - c - k - 1, n - c)], "behind1", r=0.5)]


# ---- pictures in pictures, and sizes
def small_picture(n, extra, hot=True):
    b, i = S(n, ((1.5, 2.5, 14.5, 13.5), (8, 8, 13, 12)), ((1.5, 3.5, 18.5, 16.5), (10, 10, 17, 15)))
    return [bx(b, "frame", 1.0), sq(i, "small", r=0.5, acc=hot), *extra]


glyph("PictureInPicture", "a small picture over a large one", styles=RFA)(lambda n: small_picture(n, []))


def in_out(n, inward):
    k, a, b = S(n, (2, (3.5, 4.5), (6.5, 7.5)), (3, (4.5, 6.5), (7.5, 9.5)))
    pts = [a, b] if inward else [b, a]
    return arrow(pts, k, inner=True, acc=not inward)


glyph("PictureInPictureEnter", "make the picture small", styles=RFA)(lambda n: small_picture(n, in_out(n, True)))
glyph("PictureInPictureExit", "make the small picture large", styles=RFA)(lambda n: small_picture(n, in_out(n, False), False))


def corners(n, k, a=1.5, name="c"):
    b = n - a
    return [ln([(x, y + sy * k), (x, y), (x + sx * k, y)], f"{name}{i}", r=0.5) for i, (x, y, sx, sy) in enumerate(((a, a, 1, 1), (b, a, -1, 1), (b, b, -1, -1), (a, b, 1, -1)))]


@glyph("ZoomFit", "as large as fits", styles=RFA)
def _(n):
    a, y = S(n, (4.5, 5.5), (5.5, 6.5))
    return [*corners(n, S(n, 3, 4)), bx((a, y, n - a, n - y), "page", 0.5, acc=True)]


@glyph("ScaleFit", "the whole picture in the frame", styles=RFA)
def _(n):
    a = S(n, 5, 6)
    return [wide(n), sq((a, S(n, 5, 6), n - a, n - S(n, 5, 6)), "picture", r=0.5, acc=True)]


@glyph("ScaleFill", "the picture fills the frame", styles=RFA)
def _(n):
    (x0, y0, x1, y1) = S(n, (3, 4, 13, 12), (3, 5, 17, 15))
    return [wide(n), sq((x0, y0, x1, y1), "picture", acc=True)]


@glyph("FixedWidth", "a width that stays", styles=RA)
def _(n):
    c = n / 2 - 0.5
    k = S(n, 2, 3)
    return [ln([(1.5, 2.5), (1.5, n - 2.5)], "wall0"), ln([(n - 1.5, 2.5), (n - 1.5, n - 2.5)], "wall1"), *arrow([(4.5, c), (n - 4.5, c)], k, both=True, acc=True)]


# ---- rows and columns
@glyph("StackVertical", "one on the other", styles=RFA)
def _(n):
    a, h = S(n, (2.5, 5), (2.5, 6))
    return [bx((a, 1.5, n - a, 1.5 + h), "top", 0.5), bx((a, n - 1.5 - h, n - a, n - 1.5), "low", 0.5, acc=True)]


@glyph("RowTriple", "three rows", styles=RF)
def _(n):
    h, ys = S(n, (3, (1.5, 6.5, 11.5)), (3, (2.5, 8.5, 14.5)))
    return [bx((1.5, y, n - 1.5, y + h), f"row{i}", 0.5) for i, y in enumerate(ys)]


@glyph("ColumnTriple", "three columns", styles=RF)
def _(n):
    w, xs = S(n, (3, (1.5, 6.5, 11.5)), (3, (2.5, 8.5, 14.5)))
    return [bx((x, 1.5, x + w, n - 1.5), f"col{i}", 0.5) for i, x in enumerate(xs)]


@glyph("RowChild", "a row under a row", styles=RFA, offcentre=True)
def _(n):
    h, y0, y1, x = S(n, (4, 1.5, 10.5, 6.5), (5, 2.5, 12.5, 7.5))
    m = y1 + S(n, 2, 2)
    return [bx((1.5, y0, n - 1.5, y0 + h), "row", 0.5), bx((x, y1, n - 1.5, y1 + h), "child", 0.5, acc=True), ln([(2.5, y0 + h + 2), (2.5, m), (x - 2, m)], "tie", r=0.5)]


@glyph("ColumnSingle", "one column", styles=RF, offcentre=True)
def _(n):
    a = S(n, 4.5, 5.5)
    return [bx((a, 1.5, n - a, n - 1.5), "col", 1.0)]


def compared(n, both):
    w = S(n, 5, 6)
    left, right = (1.5, 1.5, 1.5 + w, n - 1.5), (n - 1.5 - w, 1.5, n - 1.5, n - 1.5)
    ys = S(n, (5.5, 8.5), (6.5, 9.5))
    out = [bx(left, "left", 0.5, fill=both), bx(right, "right", 0.5, acc=True)]
    for i, y in enumerate(ys):
        out.append(il(right[0] + 2, right[2] - 2, y, f"r{i}"))
        out.append(il(left[0] + 2, left[2] - 2, y, f"l{i}"))
    return out


glyph("ColumnDoubleCompare", "two columns side by side to compare", styles=RFA)(lambda n: compared(n, True))


@glyph("SplitHorizontal", "one above and one below", styles=RA)
def _(n):
    c, h = S(n, (7.5, 4), (9.5, 5))
    return [ln([(1.5, c), (n - 1.5, c)], "line", acc=True), ln([(2.5, c - 2), (2.5, c - 2 - h), (n - 2.5, c - 2 - h), (n - 2.5, c - 2)], "top", r=0.5), ln([(2.5, c + 2), (2.5, c + 2 + h), (n - 2.5, c + 2 + h), (n - 2.5, c + 2)], "low", r=0.5)]


@glyph("SplitVertical", "one beside the other", styles=RA)
def _(n):
    c, h = S(n, (7.5, 4), (9.5, 5))
    return [ln([(c, 1.5), (c, n - 1.5)], "line", acc=True), ln([(c - 2, 2.5), (c - 2 - h, 2.5), (c - 2 - h, n - 2.5), (c - 2, n - 2.5)], "left", r=0.5), ln([(c + 2, 2.5), (c + 2 + h, 2.5), (c + 2 + h, n - 2.5), (c + 2, n - 2.5)], "right", r=0.5)]


@glyph("DockRow", "a row at the foot of the window", styles=RFA)
def _(n):
    y = S(n, 9, 12)
    f = wide(n)
    return [f, sq(S(n, (4, y, 12, 11), (4, y, 16, 14)), "row", r=0.5, acc=True)]


@glyph("BoardSplit", "a board in parts", styles=RF)
def _(n):
    c, y = S(n, (6.5, 6.5), (8.5, 8.5))
    return [full(n), down(c, 1.5, n - 1.5, "col"), Part(Path().M(c, y).H(n - 1.5).s(), name="row", inner=True, join=("frame", "col"), knock_d=Path().M(c + 0.5, y).H(n - 2.5).s())]


@glyph("GridKanban", "a board of tasks", styles=RFA)
def _(n):
    return [full(n)] + [sq(b, f"t{i}", acc=True) for i, b in enumerate(S(n, ((4, 4, 6, 11), (7, 4, 9, 8), (10, 4, 12, 10)), ((4, 4, 6, 15), (9, 4, 11, 10), (14, 4, 16, 13))))]


@glyph("GridCircles", "a grid of rings", styles=RF)
def _(n):
    r, a = S(n, (2.5, 4), (3, 4.5))
    return [Part(circle(x, y, r), name=f"o{i}{j}", closed=True, fill=True) for i, x in enumerate((a, n - a)) for j, y in enumerate((a, n - a))]


@glyph("SubGrid", "a grid in a cell of a grid", styles=RFA)
def _(n):
    k = S(n, 5, 6)
    b = n - 1.5 - k
    cells = [bx((x, y, x + k, y + k), f"cell{i}", 0.5) for i, (x, y) in enumerate(((1.5, 1.5), (b, 1.5), (1.5, b)))]
    q = S(n, 2, 3)
    lo, hi = b - 0.5, n - 1
    return cells + [sq(b_, f"part{i}", inner=False, acc=True) for i, b_ in enumerate(((lo, lo, lo + q, lo + q), (hi - q, lo, hi, lo + q), (lo, hi - q, lo + q, hi), (hi - q, hi - q, hi, hi)))]


# ---- charts
@glyph("DataTreemap", "a chart of areas", styles=RF)
def _(n):
    c, y, x = S(n, (7.5, 8.5, 11.5), (9.5, 10.5, 14.5))
    return [full(n), down(c, 1.5, n - 1.5, "col"), Part(Path().M(c, y).H(n - 1.5).s(), name="row", inner=True, join=("frame", "col", "cell"), knock_d=Path().M(c + 0.5, y).H(n - 2.5).s()),
            Part(Path().M(x, y).V(n - 1.5).s(), name="cell", inner=True, join=("frame", "row"), knock_d=Path().M(x, y + 0.5).V(n - 2.5).s())]


@glyph("DataWhisker", "a chart of boxes and their reach", styles=RF, offcentre=True)
def _(n):
    out = []
    for i, (x, y0, a, b, y1) in enumerate(S(n, ((4.5, 1.5, 4.5, 9.5, 12.5), (11.5, 3.5, 6.5, 11.5, 14.5)), ((5.5, 1.5, 5.5, 11.5, 15.5), (14.5, 4.5, 8.5, 14.5, 18.5)))):
        out += [bx((x - 2, a, x + 2, b), f"box{i}", 0.5, join=(f"up{i}", f"low{i}")), ln([(x, y0), (x, a)], f"up{i}", f"box{i}"), ln([(x, b), (x, y1)], f"low{i}", f"box{i}")]
    return out


# ---- windows and panels
def window(n, *more):
    b = S(n, (1.5, 1.5, 14.5, 14.5), (1.5, 1.5, 18.5, 18.5))
    return [bx(b, "frame", 1.0), *more]


glyph("WindowHeaderHorizontal", "a window with its header at the top", styles=RFA)(lambda n: window(n, sq(S(n, (4, 4, 12, 6), (4, 4, 16, 7)), "header", acc=True)))
glyph("WindowHeaderVertical", "a window with its header at the side", styles=RFA)(lambda n: window(n, sq(S(n, (4, 4, 6, 12), (4, 4, 7, 16)), "header", acc=True)))


@glyph("WindowColumnOneFourthLeft", "a window with a narrow column at the left", styles=RF)
def _(n):
    y, x = S(n, (4.5, 5.5), (5.5, 6.5))
    return window(n, rule(1.5, n - 1.5, y, "bar", "frame"), Part(Path().M(x, y).V(n - 1.5).s(), name="col", inner=True, join=("frame", "bar"), knock_d=Path().M(x, y + 0.5).V(n - 2.5).s()))


glyph("WindowColumnOneFourthLeftFocusLeft", "a window, its narrow column at the left chosen", styles=RFA)(
    lambda n: window(n, rule(1.5, n - 1.5, S(n, 4.5, 5.5), "bar", "frame"), sq(S(n, (4, 7, 6, 12), (4, 8, 7, 16)), "lit", acc=True)))


@glyph("WindowBulletList", "a window with a list", styles=RF)
def _(n):
    out = window(n, rule(1.5, n - 1.5, S(n, 4.5, 5.5), "bar", "frame"))
    for i, y in enumerate(S(n, (7, 10), (8, 12))):
        out += [sq((4, y, 6, y + 2), f"b{i}"), sq((S(n, 7, 8), y, S(n, 12, 16), y + 2), f"l{i}")]
    return out


@glyph("PanelLeftTall", "a tall panel at the left", styles=RF)
def _(n):
    a, x = S(n, (3.5, 6.5), (4.5, 8.5))
    return [bx((a, 1.5, n - a, n - 1.5), "frame", 1.0), down(x, 1.5, n - 1.5, "pane")]


@glyph("PanelSquareRightText", "a panel at the right with text", styles=RF)
def _(n):
    x = S(n, 7.5, 9.5)
    return [full(n), down(x, 1.5, n - 1.5, "pane")] + [il(x + 2, n - 3.5, y, f"t{i}") for i, y in enumerate(S(n, (4.5, 7.5, 10.5), (5.5, 9.5, 13.5)))]


# ---- slides and cards
def slide(n, *more):
    return [wide(n), *more]


glyph("SlideContent", "a slide with its content", styles=RFA)(lambda n: slide(n, sq(S(n, (4, 5, 12, 7), (4, 6, 16, 8)), "title"), sq(S(n, (4, 8, 12, 11), (4, 10, 16, 14)), "body", acc=True)))
glyph("SlideLayout", "the layout of a slide", styles=RFA)(lambda n: slide(n, sq(S(n, (4, 5, 12, 7), (4, 6, 16, 8)), "title"), sq(S(n, (4, 9, 7, 11), (4, 10, 9, 14)), "one", acc=True), sq(S(n, (9, 9, 12, 11), (11, 10, 16, 14)), "two", acc=True)))


@glyph("SlideGrid", "slides in a grid", styles=RF)
def _(n):
    w, h, y0 = S(n, (5, 4, 2.5), (7, 5, 3.5))
    return [bx((x, y, x + w, y + h), f"s{i}{j}", 0.5) for i, x in enumerate((1.5, n - 1.5 - w)) for j, y in enumerate((y0, n - y0 - h))]


@glyph("CardUI", "a card", styles=RFA)
def _(n):
    a = S(n, 2.5, 3.5)
    return [bx((a, 1.5, n - a, n - 1.5), "frame", 1.0), sq(S(n, (5, 4, 11, 8), (6, 4, 14, 10)), "picture", acc=True), sq(S(n, (5, 10, 9, 12), (6, 12, 12, 14)), "text")]


# ---- lines
glyph("LineHorizontal3", "three lines", styles=R, offcentre=True, small=True)(lambda n: [ln([(1.5, y), (n - 1.5, y)], f"l{i}") for i, y in enumerate(S(n, (3.5, 7.5, 11.5), (4.5, 9.5, 14.5)))])
glyph("LineHorizontal4", "four lines", styles=R)(lambda n: [ln([(1.5, y), (n - 1.5, y)], f"l{i}") for i, y in enumerate(S(n, (3.5, 6.5, 9.5, 12.5), (2.5, 7.5, 12.5, 17.5)))])


@glyph("LineDashes", "dashed lines", styles=R, offcentre=True, small=True)
def _(n):
    out = []
    for j, (y, spans) in enumerate(S(n, ((3.5, ((1.5, 14.5),)), (7.5, ((1.5, 4.5), (6.5, 9.5), (11.5, 14.5))), (11.5, ((1.5, 2.5), (4.5, 5.5), (7.5, 8.5), (10.5, 11.5), (13.5, 14.5)))),
                                     ((4.5, ((1.5, 18.5),)), (9.5, ((1.5, 5.5), (8.5, 11.5), (14.5, 18.5))), (14.5, ((1.5, 2.5), (5.5, 6.5), (9.5, 10.5), (13.5, 14.5), (17.5, 18.5)))))):
        out += [ln([(a, y), (b, y)], f"d{j}{i}") for i, (a, b) in enumerate(spans)]
    return out


def tree(n, offset):
    """A list whose lower rows hang from the first."""
    h, (y0, y1, y2), a, x = S(n, (2, (1, 7, 12), 2.5, 6), (3, (1, 8, 15), 2.5, 7))
    m1, m2 = y1 + S(n, 1.5, 1.5), y2 + S(n, 1.5, 1.5)
    return [sq((1, y0, n - 1, y0 + h), "head", inner=False), sq((x, y1, n - 1, y1 + h), "one", inner=False, acc=True), sq((x, y2, n - 1, y2 + h), "two", inner=False, acc=True),
            ln([(a, y0 + h + 1.5), (a, m2), (x - 1.5, m2)], "tie", "twig"), ln([(a, m1), (x - 1.5, m1)], "twig", "tie")]


glyph("ListBarTree", "a list whose rows hang from the first", styles=RA)(lambda n: [p if p.name != "head" else sq((1, 1, n - 1, S(n, 3, 4)), "first", inner=False) for p in tree(n, False)])


@glyph("DividerHorizontalText", "a line between two texts", styles=RA)
def _(n):
    c = S(n, 7.5, 9.5)
    out = [ln([(1.5, c), (n - 1.5, c)], "line", acc=True)]
    for i, (y, e) in enumerate(S(n, ((1.5, 14.5), (3.5, 9.5), (11.5, 14.5), (13.5, 9.5)), ((2.5, 18.5), (5.5, 12.5), (13.5, 18.5), (16.5, 12.5)))):
        out.append(ln([(1.5, y), (e, y)], f"t{i}"))
    return out


# ---- text and its place
def text(n, spans, ys, *more, **kw):
    return [ln([(a, y), (b, y)], f"t{i}", **kw) for i, ((a, b), y) in enumerate(zip(spans, ys))] + list(more)


@glyph("TextDropCap", "a large first letter", styles=RA)
def _(n):
    k, y, x, ys = S(n, (6, 2.5, 10.5, (2.5, 5.5, 8.5, 12.5)), (8, 2.5, 12.5, (2.5, 6.5, 10.5, 16.5)))
    out = [ln([(1.5, y + 1), (1.5, y), (1.5 + k, y), (1.5 + k, y + 1)], "bar", "stem", acc=True), ln([(1.5 + k / 2, y), (1.5 + k / 2, y + k)], "stem", "bar", acc=True)]
    return out + text(n, [(x, n - 1.5)] * 3 + [(1.5, n - 1.5)], ys)


def wrapped(n, kind):
    """A square and lines of text: behind it, over it, or close around it."""
    ys = S(n, (1.5, 4.5, 7.5, 10.5, 13.5), (1.5, 5.5, 9.5, 13.5, 17.5))
    a, b = S(n, (5.5, 9.5), (6.5, 12.5))
    box = bx((a, ys[1], b, ys[3]), "box", 0.5, acc=True, fill=kind != "behind")
    if kind == "tight":
        rows = [[(1.5, n - 1.5)], [(1.5, a - 2), (b + 2, n - 1.5)], [(1.5, a - 2), (b + 2, n - 1.5)], [(1.5, a - 2), (b + 2, n - 1.5)], [(1.5, n - 1.5)]]
    else:
        rows = [[(1.5, n - 1.5)]] * 5
    return [box] + [ln([(p, y), (q, y)], f"t{i}{j}") for i, (y, spans) in enumerate(zip(ys, rows)) for j, (p, q) in enumerate(spans)]


glyph("TextPositionTight", "text close around a picture", styles=RFA)(lambda n: wrapped(n, "tight"))
glyph("TextColumnOneSemiNarrow", "one narrow column of text", styles=R)(lambda n: text(n, [S(n, (4.5, 11.5), (5.5, 14.5))] * 5, S(n, (1.5, 4.5, 7.5, 10.5, 13.5), (1.5, 5.5, 9.5, 13.5, 17.5))) + [ln([(x, 1.5), (x, n - 1.5)], f"edge{x:g}") for x in (1.5, n - 1.5)])


def folded(n, out):
    c, k = S(n, (7.5, 2), (9.5, 3))
    up, low = S(n, ((4.5, 1.5), (10.5, 13.5)), ((5.5, 1.5), (13.5, 17.5)))
    a, b = up if out else up[::-1]
    p, q = low if out else low[::-1]
    return [ln([(1.5, c), (n - 1.5, c)], "line"), *arrow([(c, a), (c, b)], k, i="0", acc=True), *arrow([(c, p), (c, q)], k, i="1", acc=True)]


glyph("TextExpand", "show the folded text", styles=RA, offcentre=True)(lambda n: folded(n, True))
glyph("TextCollapse", "fold the text", styles=RA, offcentre=True)(lambda n: folded(n, False))
