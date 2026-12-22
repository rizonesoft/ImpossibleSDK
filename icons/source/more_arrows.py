"""The second part of the set: arrows. Each family is drawn once and turned to its other directions."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, sq
from more import glyph

R, RA, RFA = ("regular",), ("regular", "accent"), ("regular", "filled", "accent")

# ---------------------------------------------------------------- batch 6: arrows


def turned(n, way):
    """Where a point of the first drawing goes. way: letters done one after the other: x and y change sides, t changes x and y over."""
    def at(p):
        x, y = p
        for c in way:
            x, y = (n - x, y) if c == "x" else (x, n - y) if c == "y" else (y, x)
        return x, y
    return at


def head(q, p, k, name="head", join=("shaft",), **kw):
    """The head at p of a line that comes from q; its arms are k long."""
    (x, y), dx, dy = p, (p[0] > q[0]) - (p[0] < q[0]), (p[1] > q[1]) - (p[1] < q[1])
    if dx and dy:
        pts = [(x - dx * k, y), p, (x, y - dy * k)]
    elif dx:
        pts = [(x - dx * k, y - k), p, (x - dx * k, y + k)]
    else:
        pts = [(x - k, y - dy * k), p, (x + k, y - dy * k)]
    return Part(poly(pts), name=name, join=join, **kw)


def arrow(pts, k, both=False, r=0.0, i="", **kw):
    """An arrow along pts, with a head of k at its end, or at both ends."""
    s = "shaft" + i
    out = [Part(poly(pts, r=r), name=s, join=("head" + i, "tail" + i), **kw), head(pts[-2], pts[-1], k, "head" + i, (s,), **kw)]
    return out + ([head(pts[1], pts[0], k, "tail" + i, (s,), **kw)] if both else [])


def _arrow(name, say, g16, g20, way="", mirror=False, **kw):
    """g16, g20: (points, head) of the first drawing for each grid."""
    def draw(n):
        pts, k = S(n, g16, g20)
        return arrow([turned(n, way)(p) for p in pts], k, **kw)
    glyph(name, say, styles=R, offcentre=True, mirror=mirror)(draw)


for _name, _way in (("UpRight", ""), ("UpLeft", "x"), ("DownRight", "y"), ("DownLeft", "xy")):
    _arrow("Arrow" + _name, "an arrow to the " + {"UpRight": "upper right", "UpLeft": "upper left", "DownRight": "lower right", "DownLeft": "lower left"}[_name],
           ([(1.5, 14.5), (14.5, 1.5)], 9), ([(1.5, 18.5), (18.5, 1.5)], 12), _way, True)
_TURN = ([(14.5, 1.5), (14.5, 10.5), (1.5, 10.5)], 4), ([(18.5, 1.5), (18.5, 13.5), (1.5, 13.5)], 5)
_BACK = ([(1.5, 1.5), (1.5, 14.5), (10.5, 14.5), (10.5, 1.5)], 4), ([(1.5, 1.5), (1.5, 18.5), (13.5, 18.5), (13.5, 1.5)], 5)
for _name, _way in (("DownLeft", ""), ("DownRight", "x"), ("UpLeft", "y"), ("RightUp", "t"), ("RightDown", "xt"), ("LeftUp", "yt"), ("LeftDown", "xyt")):
    _a, _b = [w for w in ("Down", "Up", "Left", "Right") if _name.startswith(w)][0], [w for w in ("Down", "Up", "Left", "Right") if _name.endswith(w)][0]
    _arrow("ArrowTurn" + _name, f"go {_a.lower()}, then turn {_b.lower()}", *_TURN, _way, True, r=1.0)
for _name, _way in (("DownUp", ""), ("UpDown", "y"), ("RightLeft", "t"), ("LeftRight", "yt")):
    _a, _b = ("Down", "Up") if _name == "DownUp" else ("Up", "Down") if _name == "UpDown" else ("Right", "Left") if _name == "RightLeft" else ("Left", "Right")
    _arrow("ArrowTurn" + _name, f"go {_a.lower()}, then turn back {_b.lower()}", *_BACK, _way, True, r=2.0)
_ACROSS = ([(1.5, 7.5), (14.5, 7.5)], 4), ([(1.5, 9.5), (18.5, 9.5)], 5)
_arrow("ArrowBidirectionalLeftRight", "to the left and the right", *_ACROSS, both=True)
_arrow("ArrowBidirectionalUpDown", "up and down", *_ACROSS, way="t", both=True)
_arrow("ArrowTurnBidirectionalDownRight", "up from here, or on to the right", ([(4.5, 1.5), (4.5, 11.5), (14.5, 11.5)], 3), ([(5.5, 1.5), (5.5, 14.5), (18.5, 14.5)], 4), mirror=True, both=True)
_arrow("ArrowMaximizeTopLeftBottomRight", "make it larger, from corner to corner", ([(1.5, 1.5), (14.5, 14.5)], 6), ([(1.5, 1.5), (18.5, 18.5)], 8), both=True)


def curved(n, way):
    """A quarter of a circle, then a short way straight to the head."""
    at = turned(n, way)
    (x, y, r, tip), k = S(n, ((14.5, 1.5, 9, 1.5), 4), ((18.5, 1.5, 12, 1.5), 5))
    a, b, c = at((x, y)), at((x - r, y + r)), at((tip, y + r))
    sweep = 1 if way in ("", "xy") else 0
    return [Part(Path().M(*a).A(r, *b, sweep=sweep).L(*c).s(), name="shaft", join=("head",)), head(b, c, k)]


for _name, _way in (("DownLeft", ""), ("DownRight", "x"), ("UpLeft", "y"), ("UpRight", "xy")):
    _a, _b = _name[:2 if _name[0] == "U" else 4], _name[2 if _name[0] == "U" else 4:]
    glyph("ArrowCurve" + _name, f"go {_a.lower()} and round to the {_b.lower()}", styles=R, offcentre=True, mirror=True)(lambda n, w=_way: curved(n, w))


# ---------------------------------------------------------------- arrows and chevrons in a ring or a square
def ringed(n, parts, square=False):
    f = bx((1.5, 1.5, n - 1.5, n - 1.5), "ring") if square else Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", fill=True, closed=True)
    for p in parts:
        p.inner = p.acc = True
    return [f] + parts


_DOWN, _DIAG = (([(7.5, 4.5), (7.5, 11.5)], 3), ([(9.5, 5.5), (9.5, 14.5)], 4)), (([(5.5, 10.5), (10.5, 5.5)], 4), ([(6.5, 13.5), (13.5, 6.5)], 5))
for _name, _g, _way, _say in (("Down", _DOWN, "", "down"), ("Up", _DOWN, "y", "up"), ("Right", _DOWN, "t", "to the right"), ("Left", _DOWN, "yt", "to the left"),
                              ("UpRight", _DIAG, "", "to the upper right"), ("UpLeft", _DIAG, "x", "to the upper left"), ("DownRight", _DIAG, "y", "to the lower right")):
    glyph("ArrowCircle" + _name, f"an arrow {_say} in a ring", styles=RFA, mirror="Left" in _name or "Right" in _name)(
        lambda n, g=_g, w=_way: ringed(n, (lambda q: arrow([turned(n, w)(p) for p in q[0]], q[1]))(S(n, *g))))
glyph("ArrowSquareDown", "an arrow down in a square", styles=RFA, offcentre=True)(lambda n: ringed(n, arrow(*S(n, *_DOWN)), True))
glyph("ArrowSquareUpRight", "an arrow to the upper right in a square", styles=RFA, offcentre=True, mirror=True)(lambda n: ringed(n, arrow(*S(n, *_DIAG)), True))
for _name, _way in (("Down", ""), ("Up", "y"), ("Right", "t"), ("Left", "yt")):
    glyph("ChevronCircle" + _name, f"a chevron {_name.lower()} in a ring", styles=RFA, mirror=_name in ("Left", "Right"))(
        lambda n, w=_way: ringed(n, [Part(poly([turned(n, w)(p) for p in S(n, [(4.5, 6.5), (7.5, 9.5), (10.5, 6.5)], [(5.5, 7.5), (9.5, 11.5), (13.5, 7.5)])]), name="chevron")]))
    glyph("ChevronDouble" + _name, f"two chevrons {_name.lower()}", styles=R, offcentre=True, mirror=_name in ("Left", "Right"))(
        lambda n, w=_way: [Part(poly([turned(n, w)(p) for p in ((1.5, y), (1.5 + k, y + k), (1.5 + 2 * k, y))]), name=f"c{i}") for k in [S(n, 6, 8)] for i, y in enumerate((1.5, 1.5 + k))])


# ---------------------------------------------------------------- steps: an arrow and the place it goes to
def step(n, way, out=False):
    at = turned(n, way)
    (a, b), k = S(n, ((1.5, 9.5), 3), ((1.5, 12.5), 4))
    m = n / 2 - 0.5
    pts = [(m, b), (m, a)] if out else [(m, a), (m, b)]
    x, y = at((m, n - 2.5))
    return arrow([at(p) for p in pts], k, acc=True) + [Part(circle(x, y, 1.5), role="solid", name="place")]


for _name, _say, _way, _out in (("In", "step in", "", False), ("Out", "step out", "", True), ("InRight", "step in from the left", "t", False), ("InLeft", "step in from the right", "yt", False)):
    glyph("ArrowStep" + _name, _say, styles=RA, offcentre=True, mirror=_name.startswith("In") and _name != "In")(lambda n, w=_way, o=_out: step(n, w, o))


@glyph("ArrowStepInDiagonalDownLeft", "step in to the lower left", styles=RA, offcentre=True, mirror=True)
def step_diagonal(n):
    a, b, k, c = S(n, ((14.5, 1.5), (6.5, 9.5), 5, 2.5), ((18.5, 1.5), (7.5, 12.5), 7, 2.5))
    return arrow([a, b], k, acc=True) + [Part(circle(c, n - c, 1.5), role="solid", name="place")]


def over(n, way):
    at = turned(n, way)
    pts, k, c = S(n, ([(1.5, 9.5), (1.5, 3.5), (11.5, 3.5), (11.5, 9.5)], 3, (6.5, 12.5)), ([(1.5, 12.5), (1.5, 4.5), (14.5, 4.5), (14.5, 12.5)], 4, (8.5, 15.5)))
    return arrow([at(p) for p in pts], k, r=2.0, acc=True) + [Part(circle(*at(c), 1.5), role="solid", name="place")]


glyph("ArrowStepOver", "step over", styles=RA, offcentre=True, mirror=True)(lambda n: over(n, ""))
glyph("ArrowStepBack", "step back", styles=RA, offcentre=True, mirror=True)(lambda n: over(n, "x"))


# ---------------------------------------------------------------- arrows with other marks
def sorted_lines(n, up):
    (x, a, b, k), rows = S(n, ((4.5, 1.5, 14.5, 3), ((9.5, 14.5, 2.5), (9.5, 12.5, 6.5), (9.5, 11.5, 10.5))), ((5.5, 1.5, 18.5, 4), ((11.5, 18.5, 3.5), (11.5, 16.5, 8.5), (11.5, 14.5, 13.5))))
    pts = [(x, b), (x, a)] if up else [(x, a), (x, b)]
    return arrow(pts, k, acc=True) + [Part(Path().M(p, (n - y) if up else y).H(q).s(), name=f"row{i}") for i, (p, q, y) in enumerate(rows)]


glyph("ArrowSortDownLines", "sort lines downwards", styles=RA, offcentre=True, mirror=True)(lambda n: sorted_lines(n, False))
glyph("ArrowSortUpLines", "sort lines upwards", styles=RA, offcentre=True, mirror=True)(lambda n: sorted_lines(n, True))


def alarm(n, up):
    (x, a, b, k), stem, dot = S(n, ((5.5, 1.5, 14.5, 4), (12, 2, 14, 10), (12, 12, 14, 14)), ((6.5, 1.5, 18.5, 5), (15, 3, 17, 13), (15, 15, 17, 17)))
    return arrow([(x, b), (x, a)] if up else [(x, a), (x, b)], k) + [sq(stem, "stem", inner=False, r=0.5, acc=True), sq(dot, "dot", inner=False, r=0.5, acc=True)]


glyph("ArrowUpExclamation", "up, with a warning", styles=RA, offcentre=True)(lambda n: alarm(n, True))
glyph("ArrowDownExclamation", "down, with a warning", styles=RA, offcentre=True)(lambda n: alarm(n, False))


def fitted(n, way):
    at = turned(n, way)
    m, (a, b), k = n / 2 - 0.5, S(n, (4.5, 11.5), (4.5, 15.5)), S(n, 2, 3)
    return [Part(poly([at((x, 1.5)), at((x, n - 1.5))]), name=f"edge{i}") for i, x in enumerate((1.5, n - 1.5))] + arrow([at((a, m)), at((b, m))], k, True, acc=True)


glyph("ArrowAutofitWidth", "as wide as the room", styles=RA, offcentre=True)(lambda n: fitted(n, ""))
glyph("ArrowAutofitHeight", "as high as the room", styles=RA, offcentre=True)(lambda n: fitted(n, "t"))


@glyph("ArrowMinimizeTopLeftBottomRight", "make it smaller, from corner to corner", styles=R, offcentre=True)
def smaller(n):
    a, k = S(n, 6.5, 8.5), S(n, 4, 6)
    return arrow([(1.5, 1.5), (a, a)], k, i="0") + arrow([(n - 1.5, n - 1.5), (n - a, n - a)], k, i="1")


@glyph("CaretDownRight", "open to the lower right (a small corner)", styles=R, small=True)
def caret_corner(n):
    a, b = S(n, (4, 12), (5, 15))
    return [Part(poly([(b, a), (b, b), (a, b)], closed=True), role="solid", name="corner")]
