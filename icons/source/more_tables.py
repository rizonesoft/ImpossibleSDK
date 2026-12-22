"""The second part of the set: what is done to a table, its rows and columns, more layouts, panes and objects spread out."""
import glyphs2
from core import Part, Path, circle, poly, rrect
from glyphs2 import S, bx, iv, sq
from more import GROUNDS, KINDS2, glyph, joined, marks, table, with_mark
from more_arrows import arrow, head, turned
from more_grounds import frame, words
from more_layout import HALVES, divider
from more_text import marked, text, rows

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


# ---------------------------------------------------------------- batch 12: cells of a table that stand out
def lit(n, *boxes):
    """The table with solid cells: (first column, first row, last column, last row) of each."""
    at = (1.5, *S(n, (5.5, 10.5), (7.5, 12.5)), n - 1.5)
    solid = [sq((at[a], at[b], at[c + 1], at[d + 1]), f"lit{i}", inner=False, acc=True) for i, (a, b, c, d) in enumerate(boxes)]
    parts = solid + table(n)
    return joined(parts, *(p.name for p in parts))


for _name, _say, _boxes, _flip in (
        ("SelectRange", "cells of a table that are chosen", ((1, 1, 2, 2),), True), ("CellCenter", "the cell in the middle of a table", ((1, 1, 1, 1),), False),
        ("ColumnTopBottom", "the top and the bottom row of a table", ((0, 0, 2, 0), (0, 2, 2, 2)), False),
        ("Checker", "a table with every other cell shaded", ((0, 0, 0, 0), (2, 0, 2, 0), (1, 1, 1, 1), (0, 2, 0, 2), (2, 2, 2, 2)), False)):
    glyph("Table" + _name, _say, styles=RA, mirror=_flip)(lambda n, b=_boxes: lit(n, *b))


def quarters(n):
    """A table of two by two. Its width is odd, so that the lines between the cells stand in the middle."""
    c, e = S(n, 7.5, 9.5), S(n, 13.5, 17.5)
    return joined([bx((1.5, 1.5, e, e), "frame"), divider((1.5, c), (e, c), "across", ("frame",)), divider((c, 1.5), (c, e), "down", ("frame",))], "across", "down")


glyph("TableSimple", "a table of two by two", styles=RF, offcentre=True)(quarters)


@glyph("TableOffset", "a table whose rows are shifted", styles=RF, offcentre=True)
def bricks(n):
    e, a, b, c = S(n, (13.5, 5.5, 9.5, 7.5), (17.5, 6.5, 12.5, 9.5))
    return [bx((1.5, 1.5, e, e), "frame", join=("r0", "r1"))] + [divider((1.5, y), (e, y), f"r{i}", ("frame", *(f"p{j}" for j in range(5)))) for i, y in enumerate((a, b))] + [
        divider((x, y0), (x, y1), f"p{i}", ("frame", "r0", "r1")) for i, (x, y0, y1) in enumerate(((a, 1.5, a), (b, 1.5, a), (c, a, b), (a, b, e), (b, b, e)))]


# ---------------------------------------------------------------- a row or a column by itself, and what happens to it
def strip(n, b, turn=False):
    """A row of three cells by its box; turn: a column."""
    x0, y0, x1, y1 = b
    k = S(n, 4, 5)
    at = (lambda p: p[::-1]) if turn else (lambda p: p)
    box = (*at((x0, y0)), *at((x1, y1)))
    return [bx(box, "strip", join=("c0", "c1"))] + [divider(at((x, y0)), at((x, y1)), f"c{i}", ("strip",)) for i, x in enumerate((x0 + k, x1 - k))]


def plus(c, y, k):
    return [Part(Path().M(c - k, y).H(c + k).s(), name="h", acc=True, join=("v",)), Part(Path().M(c, y - k).V(y + k).s(), name="v", acc=True, join=("h",))]


def cross(c, y, k):
    return [Part(poly([(c - k, y - k), (c + k, y + k)]), name="h", acc=True, join=("v",)), Part(poly([(c - k, y + k), (c + k, y - k)]), name="v", acc=True, join=("h",))]


def beside(n, what, turn=False, after=True):
    """A strip and what happens beside it: a plus, a cross or an arrow. after: the strip comes first."""
    e, h, c, y = S(n, (13.5, 6.5, 7.5, 11.5), (17.5, 7.5, 9.5, 14.5))
    at = (lambda p: p[::-1]) if turn else (lambda p: p)
    if not after:
        far = n - 1 if what == "arrow" else n - 0
        at = (lambda p: (far - p[1], p[0])) if turn else (lambda p: (p[0], far - p[1]))
    parts = strip(n, (1.5, 1.5, e, h))
    if not after or turn:
        parts = strip(n, (1.5, n - 1.5 - h + 0.5, e, n - 1.5) if not after else (1.5, 1.5, e, h), turn)
    if what == "arrow":
        pts = [(c, h + 2), (c, n - 1.5)]
        if not after:
            pts = [(c, n - 1.5 - h - 1.5 + 0), (c, 1.5)]
        return parts + arrow([p[::-1] if turn else p for p in pts], S(n, 3, 4), acc=True)
    k = S(n, 3, 4)
    p = (c, y) if after else (c, S(n, 4.5, 5.5))
    return parts + (plus if what == "plus" else cross)(*(p[::-1] if turn else p), k if what == "plus" else k)


for _name, _say, _what, _turn, _after in (
        ("InsertRow", "a new row in a table", "plus", False, True), ("InsertColumn", "a new column in a table", "plus", True, True), ("DeleteRow", "take a row out of a table", "x", False, True),
        ("DeleteColumn", "take a column out of a table", "x", True, True), ("MoveBelow", "move a row down", "arrow", False, True), ("MoveAbove", "move a row up", "arrow", False, False),
        ("MoveRight", "move a column to the right", "arrow", True, True), ("MoveLeft", "move a column to the left", "arrow", True, False)):
    glyph("Table" + _name, _say, styles=RFA, offcentre=True, mirror=_turn)(lambda n, w=_what, t=_turn, a=_after: beside(n, w, t, a))


def stacked(n, turn, first):
    """A new strip, solid, laid against a table."""
    a, b, e = S(n, (4, 6.5, 13.5), (5, 7.5, 17.5))
    f = S(n, 14.5, 18.5)
    if first:
        new, old, c = (1, 1, e + 0.5, a), (1.5, b, e, f), (b + f) / 2
    else:
        new, old, c = (1, n - a, e + 0.5, n - 1), (1.5, 1.5, e, n - b), (1.5 + n - b) / 2
    at = (lambda q: (q[1], q[0], q[3], q[2])) if turn else (lambda q: q)
    x = S(n, 7.5, 9.5)
    line = ((x, old[1]), (x, old[3]))
    return [sq(at(new), "new", inner=False, acc=True, r=1), bx(at(old), "old", join=("mid",)), divider(*(p[::-1] if turn else p for p in line), "mid", ("old",))]


for _name, _say, _turn, _first in (("Above", "put rows above a table", False, True), ("Below", "put rows below a table", False, False), ("Left", "put columns to the left of a table", True, True),
                                   ("Right", "put columns to the right of a table", True, False)):
    glyph("TableStack" + _name, _say, styles=RFA, offcentre=True, mirror=_turn)(lambda n, t=_turn, f=_first: stacked(n, t, f))


def resized(n, turn):
    e, h, y = S(n, (13.5, 6.5, 11.5), (17.5, 8.5, 14.5))
    pts = [(1.5, y), (e, y)]
    return strip(n, (1.5, 1.5, e, h), turn) + arrow([p[::-1] if turn else p for p in pts], S(n, 3, 4), both=True, acc=True)


for _name, _say, _turn in (("Column", "make a column of a table wider", False), ("Row", "make a row of a table higher", True)):
    glyph("TableResize" + _name, _say, styles=RFA, offcentre=True)(lambda n, t=_turn: resized(n, t))


def cells_(n, out):
    """The cells at both sides of a line and two arrows: towards the line, or away from it."""
    e, c, k = S(n, (13.5, 7.5, 1), (17.5, 9.5, 2))
    a, b, t = S(n, (3.5, 5.5, 3.5), (3.5, 7.5, 5.5))
    left, right = ((b, c), (a, c)), ((2 * c - b, c), (2 * c - a, c))
    if not out:
        left, right = left[::-1], right[::-1]
    parts = [bx((1.5, 1.5, e, e), "frame", join=("t", "b"))] + [Part(Path().M(c, y0).V(y1).s(), name=m, inner=True, join=("frame",), knock_d=Path().M(c, k0).V(k1).s())
                                                               for m, y0, y1, k0, k1 in (("t", 1.5, t, 2.5, t), ("b", 2 * c - t, e, 2 * c - t, e - 1))]
    if n == 16:                                         # there is room for the heads of the arrows alone
        for i, s in enumerate((1, -1)):
            x0, x1 = ((3.5, 5.5) if not out else (5.5, 3.5)) if s > 0 else ((11.5, 9.5) if not out else (9.5, 11.5))
            parts.append(Part(poly([(x0, c - 2), (x1, c), (x0, c + 2)]), name=f"head{i}", inner=True, acc=True))
        return parts
    for i, p in enumerate((left, right)):
        parts += [Part(q.d, name=q.name, inner=True, acc=True, join=q.join) for q in arrow(list(p), k, i=str(i))]
    return parts


glyph("TableCellsMerge", "make one cell of two", styles=RFA, offcentre=True)(lambda n: cells_(n, False))
glyph("TableCellsSplit", "make two cells of one", styles=RFA, offcentre=True)(lambda n: cells_(n, True))


@glyph("TableSplit", "one table made into two", styles=RF, offcentre=True)
def _(n):
    e = S(n, 13.5, 17.5)
    out = []
    for i, (y0, y1) in enumerate(S(n, *HALVES)):
        out += [Part(p.d, name=p.name + str(i), closed=p.closed, fill=p.fill, inner=p.inner, knock_d=p.knock_d, knock_solid=p.knock_solid, join=tuple(q + str(i) for q in p.join)) for p in strip(n, (1.5, y0, e, y1))]
    return out


def plain(parts):
    """The parts without their accent: beside a mark only the mark names what is done."""
    for p in parts:
        p.acc = False
    return parts


GROUNDS["TableFrozenRow"] = lambda n: plain(marked(n, "row0"))
GROUNDS["TableFrozenColumn"] = lambda n: plain(marked(n, "col0"))
GROUNDS["TableFrozenBoth"] = lambda n: plain(marked(n, "row0", "col0"))
GROUNDS["TableCorner"] = lambda n: plain(lit(n, (0, 0, 0, 0)))
SAY12 = {"TableFreezeRow": ("TableFrozenRow", "the top row that stays in sight"), "TableFreezeColumn": ("TableFrozenColumn", "the first column that stays in sight"),
         "TableFreezeColumnAndRow": ("TableFrozenBoth", "the row and the column that stay in sight"), "TableCell": ("TableCorner", "a cell of a table"), "TableColumn": ("TableFrozenColumn", "a column of a table"),
         "TableSimple": ("TableSimple", "a table"), "TableOffset": ("TableOffset", "a table with shifted rows")}
for _head, _tails in (("TableFreezeRow", "Dismiss"), ("TableFreezeColumn", "Dismiss"), ("TableFreezeColumnAndRow", "Dismiss"), ("TableCell", "Add Edit"), ("TableColumn", "Add")):
    for _tail in _tails.split():                        # what is solid in Regular could not be told from the rest in Filled
        glyph(_head + _tail, KINDS2[_tail][1].format(SAY12[_head][1]), styles=RA, offcentre=True)(with_mark(SAY12[_head][0], KINDS2[_tail][0]))
marks((("TableSimple", "Checkmark"), ("TableOffset", "Add Settings")), SAY12)


# ---------------------------------------------------------------- four columns and four rows
def four(n, turn, chosen=None):
    p, e = S(n, ((1.5, 4.5, 7.5, 10.5, 13.5), 13.5), ((1.5, 5.5, 9.5, 13.5, 17.5), 17.5))
    f = n - 1.5                                         # a middle line needs an odd width; the other way the page fills the grid
    at = (lambda q: q[::-1]) if turn else (lambda q: q)
    parts = [bx((1.5, 1.5, *at((e, f))), "frame", join=("d0", "d1", "d2"))] + [divider(at((x, 1.5)), at((x, f)), f"d{i}", ("frame",)) for i, x in enumerate(p[1:4])]
    if chosen is None:
        return parts
    parts.insert(0, sq((*at((p[chosen], 1.5)), *at((p[chosen + 1], f))), "chosen", inner=False, acc=True))
    return joined(parts, *(q.name for q in parts))


for _kind, _word, _turn, _places in (("Column", "columns", False, ("Left", "CenterLeft", "CenterRight", "Right")), ("Row", "rows", True, ("Top", "CenterTop", "CenterBottom", "Bottom"))):
    glyph(f"Layout{_kind}Four", f"a page in four {_word}", styles=RF, offcentre=True)(lambda n, t=_turn: four(n, t))
    for _i, _place in enumerate(_places):
        glyph(f"Layout{_kind}FourFocus{_place}", f"a page in four {_word}, the {('first', 'second', 'third', 'fourth')[_i]} one chosen", styles=RA, offcentre=True, mirror=not _turn)(lambda n, t=_turn, i=_i: four(n, t, i))
for _name, _say, _after in (("LayoutAddBelow", "add a part below", True), ("LayoutAddAbove", "add a part above", False)):
    @glyph(_name, _say, styles=RFA, offcentre=True)
    def _(n, after=_after):
        e, h, c, y, k = S(n, (13.5, 6.5, 7.5, 11.5, 3), (17.5, 7.5, 9.5, 14.5, 4))
        return [bx((1.5, 1.5, e, h) if after else (1.5, n - h, e, n - 1.5), "part")] + plus(c, y if after else n - y, k)


# ---------------------------------------------------------------- windows with a pane
def paned(n, at, side="left", *more):
    e = n - 1.5
    v = at if side in ("left", "top") else n - at
    line = ((v, 1.5), (v, e)) if side in ("left", "right") else ((1.5, v), (e, v))
    return [bx((1.5, 1.5, e, e), "frame", join=("side",)), divider(*line, "side", ("frame",)), *more]


@glyph("PanelLeftText", "a pane with text on the left", styles=RF, mirror=True)
def _(n):
    return paned(n, S(n, 9.5, 11.5), "left", *words(n, ((3.5, 7.5, 4.5), (3.5, 7.5, 7.5), (3.5, 5.5, 10.5)), ((4.5, 8.5, 5.5), (4.5, 8.5, 9.5), (4.5, 6.5, 13.5))))


@glyph("PanelLeftHeader", "a pane on the left and a head beside it", styles=RF, mirror=True)
def _(n):
    x, y, e = S(n, (5.5, 4.5), (6.5, 5.5)) + (n - 1.5,)
    return joined([*paned(n, x), divider((x, y), (e, y), "top", ("frame",))], "side", "top")


@glyph("PanelLeftFocusRight", "a pane on the left, the rest chosen", styles=RA, mirror=True)
def _(n):
    x, e = S(n, 5.5, 6.5), n - 1.5
    parts = [sq((x + 0.5, 2, e - 0.5, e - 0.5), "lit", inner=False, acc=True), *paned(n, x)]
    return joined(parts, *(p.name for p in parts))


@glyph("PanelRightGallery", "pictures in a pane on the right", styles=RF, mirror=True)
def _(n):
    return paned(n, S(n, 6.5, 7.5), "right", *(sq(b, f"g{i}") for i, b in enumerate(S(n, ((11, 4, 13, 6), (11, 7, 13, 9), (11, 10, 13, 12)), ((14, 4, 17, 7), (14, 8, 17, 11), (14, 12, 17, 15))))))


@glyph("PanelTopGallery", "pictures in a pane at the top", styles=RF)
def _(n):
    return paned(n, S(n, 6.5, 7.5), "top", *(sq(b, f"g{i}") for i, b in enumerate(S(n, ((4, 3, 6, 5), (7, 3, 9, 5), (10, 3, 12, 5)), ((4, 3, 7, 6), (8, 3, 11, 6), (12, 3, 15, 6))))))


GROUNDS["PaneLeft"] = lambda n: paned(n, S(n, 5.5, 6.5))
GROUNDS["PaneRight"] = lambda n: paned(n, S(n, 5.5, 6.5), "right")
marks((("PanelLeft", "Add"), ("PanelRight", "Add Cursor"), ("PanelLeftText", "Add Dismiss"), ("PanelLeftHeader", "Add")),
      {"PanelLeft": ("PaneLeft", "a pane on the left"), "PanelRight": ("PaneRight", "a pane on the right"), "PanelLeftText": ("PanelLeftText", "a pane with text"), "PanelLeftHeader": ("PanelLeftHeader", "a pane and a head")})


# ---------------------------------------------------------------- objects spread out
def distributed(n, side):
    """Three objects whose edges on one side stand at equal distances, with a line along each of these edges."""
    at, w, hs = S(n, ((1.5, 6.5, 11.5), (3, 3, 3), (3.5, 5.5, 4.5)), ((1.5, 8.5, 15.5), (5, 4, 3), (4.5, 7.5, 5.5)))
    f = {"Left": lambda x, y: (x, y), "Right": lambda x, y: (n - x, y), "Top": lambda x, y: (y, x), "Bottom": lambda x, y: (y, n - x)}[side]
    out = []
    for i, (x, k, h) in enumerate(zip(at, w, hs)):
        (a, b), (c, d) = f(x, h), f(x + k, n - h)
        out.append(bx((min(a, c), min(b, d), max(a, c), max(b, d)), f"object{i}", 0.5, join=(f"edge{i}",)))
    return out + [Part(poly([f(x, 1.5), f(x, n - 1.5)]), name=f"edge{i}", acc=True, join=(f"object{i}",)) for i, x in enumerate(at)]


for _side, _say in (("Left", "left"), ("Right", "right"), ("Top", "top"), ("Bottom", "bottom")):
    glyph("AlignDistribute" + _side, f"the same room between {_say} edges", styles=RFA, mirror=_side in ("Left", "Right"))(lambda n, s=_side: distributed(n, s))


def even(n, turn):
    """Two objects between two lines, with the same room at each side of both."""
    turned_ = (lambda b: (b[1], b[0], b[3], b[2])) if turn else (lambda b: b)
    y0, xs = S(n, (3, ((4, 7), (9, 12))), (4, ((4, 9), (11, 16))))
    ends = [((x, 1.5), (x, n - 1.5)) for x in (1.5, n - 1.5)]
    return [sq(turned_((a, y0, b, n - y0)), f"object{i}", inner=False, r=1) for i, (a, b) in enumerate(xs)] + [Part(poly([p[::-1] if turn else p for p in e]), name=f"edge{i}", acc=True) for i, e in enumerate(ends)]


for _name, _way, _t in (("Horizontal", "from left to right", False), ("Vertical", "from top to bottom", True)):
    glyph("AlignSpaceEvenly" + _name, f"objects with the same room round each, {_way}", styles=RA)(lambda n, t=_t: even(n, t))


# ---------------------------------------------------------------- lines of text and the room round them
def _para(name, say, spans, mirror=True, extra=None, styles=R):
    glyph(name, say, styles=styles, offcentre=True, mirror=mirror)(lambda n: text(n, S(n, *spans)) + (extra(n) if extra else []))


_para("TextFirstLine", "the first line starts further in", (((6.5, 14.5), (1.5, 14.5), (1.5, 14.5), (1.5, 9.5)), ((7.5, 18.5), (1.5, 18.5), (1.5, 18.5), (1.5, 12.5))))
_para("TextHanging", "every line but the first starts further in", (((1.5, 14.5), (6.5, 14.5), (6.5, 14.5), (6.5, 11.5)), ((1.5, 18.5), (7.5, 18.5), (7.5, 18.5), (7.5, 14.5))))


@glyph("TextLineSpacing", "the room between lines of text", styles=RA, offcentre=True, mirror=True)
def _(n):
    x, k, a = S(n, (3.5, 2, 8.5), (4.5, 3, 10.5))
    return text(n, [(a, n - 1.5)] * 3, "", S(n, (2.5, 7.5, 12.5), (3.5, 9.5, 15.5))) + arrow([(x, 1.5), (x, S(n, 13.5, 17.5))], k, both=True, acc=True)


for _name, _say, _low in (("After", "more room after the text", True), ("Before", "more room before the text", False)):
    @glyph("TextAddSpace" + _name, _say, styles=RA, offcentre=True)
    def _(n, low=_low):
        ys, c, a, b, k = S(n, ((1.5, 4.5), 7.5, 7.5, 14.5, 3), ((1.5, 5.5), 9.5, 8.5, 18.5, 4))
        f = (lambda v: v) if low else (lambda v: n - v)
        return text(n, [(1.5, S(n, 13.5, 17.5)), (1.5, S(n, 13.5, 17.5))], "", [f(y) for y in ys]) + arrow([(c, f(a)), (c, f(b))], k, acc=True)
