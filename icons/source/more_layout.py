"""The second part of the set: layouts, borders and alignment, drawn from one grid of cells."""
from core import Part, poly, rrect
from glyphs2 import S, bx, line, sq
from more import glyph

RF, RA, RFA = ("regular", "filled"), ("regular", "accent"), ("regular", "filled", "accent")

# ---------------------------------------------------------------- batch 5: layouts
HALVES = ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5))          # the edges of the panes on each grid
THIRDS = ((1.5, 4.5), (6.5, 9.5), (11.5, 14.5)), ((1.5, 5.5), (8.5, 11.5), (14.5, 18.5))
NARROW_FIRST = ((1.5, 4.5), (7.5, 14.5)), ((1.5, 5.5), (8.5, 18.5))
NARROW_LAST = ((1.5, 8.5), (11.5, 14.5)), ((1.5, 11.5), (14.5, 18.5))


def layout(n, lines, split=None, focus=None, turned=False):
    """A page in columns, each a pane of its own. split: the column that is cut in two. focus: (column, None, 0 or 1), the pane that is chosen
    and therefore solid: the whole column, or its upper or lower half. turned: rows in place of columns."""
    out = []
    for i, (x0, x1) in enumerate(S(n, *lines)):
        for j, (y0, y1) in enumerate(S(n, *HALVES) if i == split else ((1.5, n - 1.5),)):
            b = (y0, x0, y1, x1) if turned else (x0, y0, x1, y1)
            if focus == (i, j if i == split else None):
                out.append(Part(rrect(b[0] - 0.5, b[1] - 0.5, b[2] + 0.5, b[3] + 0.5, 1), role="solid", name="chosen", acc=True))
            else:
                out.append(bx(b, f"pane{i}{j}"))
    return out


def _page(name, say, mirror=False, **kw):
    glyph(name, say, styles=RA if kw.get("focus") else RF, mirror=mirror)(lambda n: layout(n, **kw))


for _kind, _word, _turn, _ends in (("Column", "columns", False, ("Left", "Right")), ("Row", "rows", True, ("Top", "Bottom"))):
    _first, _last = _ends
    for _count, _lines, _places in (("Two", HALVES, (_first, _last)), ("Three", THIRDS, (_first, "Center", _last))):
        _page(f"Layout{_kind}{_count}", f"a page in {_count.lower()} {_word}", lines=_lines, turned=_turn)
        for _i, _place in enumerate(_places):
            _page(f"Layout{_kind}{_count}Focus{_place}", f"a page in {_count.lower()} {_word}, the {'middle' if _place == 'Center' else _place.lower()} one chosen", mirror=not _turn and _place != "Center",
                  lines=_lines, focus=(_i, None), turned=_turn)
    for _i, _side in enumerate(_ends):
        _base, _other = f"Layout{_kind}TwoSplit{_side}", _ends[1 - _i]
        _page(_base, f"a page in two {_word}, the {_side.lower()} one cut in two", mirror=not _turn, lines=HALVES, split=_i, turned=_turn)
        _page(f"{_base}Focus{_other}", f"a page in two {_word}, the {_side.lower()} one cut in two and the {_other.lower()} one chosen", mirror=not _turn, lines=HALVES, split=_i, focus=(1 - _i, None), turned=_turn)
        for _j, _half in enumerate(("Left", "Right") if _turn else ("Top", "Bottom")):
            _page(f"{_base}Focus{_side + _half if _turn else _half + _side}", f"a page in two {_word}, the {_side.lower()} one cut in two and its {_half.lower()} half chosen", mirror=True, lines=HALVES, split=_i,
                  focus=(_i, _j), turned=_turn)
_page("LayoutColumnOneThirdLeft", "a page with a narrow column on the left", mirror=True, lines=NARROW_FIRST)
_page("LayoutColumnOneThirdRight", "a page with a narrow column on the right", mirror=True, lines=NARROW_LAST)


def cells(n, chosen):
    """A page in four equal cells, one of them chosen."""
    h = S(n, *HALVES)
    boxes = {(i, j): (x0, y0, x1, y1) for i, (x0, x1) in enumerate(h) for j, (y0, y1) in enumerate(h)}
    return [Part(rrect(b[0] - 0.5, b[1] - 0.5, b[2] + 0.5, b[3] + 0.5, 1), role="solid", name="chosen", acc=True) if at == chosen else bx(b, "cell%d%d" % at) for at, b in boxes.items()]


for _j, _v in enumerate(("Top", "Bottom")):
    for _i, _h in enumerate(("Left", "Right")):
        glyph(f"LayoutCellFourFocus{_v}{_h}", f"a page in four cells, the {_v.lower()} {_h.lower()} one chosen", styles=RA, mirror=True)(lambda n, f=(_i, _j): cells(n, f))


def divider(p, q, name, join):
    """A line from the middle of one line to the middle of another. In Filled its cut has square ends and leaves the rim."""
    (x0, y0), (x1, y1) = p, q
    ux, uy = (0.5, 0) if y0 == y1 else (0, 0.5)
    a, b = (x0 + ux, y0 + uy), (x1 - ux, y1 - uy)
    return Part(poly([a, b]), name=name, inner=True, join=join, knock_solid=True, knock_d=rrect(a[0] - uy, a[1] - ux, b[0] + uy, b[1] + ux, 0))


# ---------------------------------------------------------------- borders of a table
def border(n, solid, thick=(), double=()):
    """A table of four cells in dots, with the lines that are named drawn in full. l, r, t, b: the edges; v, h: the lines between the cells."""
    p = S(n, (1, 7, 13), (1, 9, 17))                        # the pixel of each line
    lines = {"l": ("v", p[0]), "v": ("v", p[1]), "r": ("v", p[2]), "t": ("h", p[0]), "h": ("h", p[1]), "b": ("h", p[2])}
    inked, parts = set(), []
    for k in solid:
        way, at = lines[k]
        rows = [at]
        if k in thick or k in double:
            rows = [at, at - 1 if k in "rb" else at + 1] if k in thick else [at, at - 2 if k in "rb" else at + 2]
        spans = [(min(rows), max(rows) + 1)] if k in thick else [(q, q + 1) for q in rows]
        for i, (q0, q1) in enumerate(spans):
            box = (q0, p[0], q1, p[2] + 1) if way == "v" else (p[0], q0, p[2] + 1, q1)
            parts.append(Part(rrect(*box, 0), role="solid", name=f"{k}{i}", acc=len(solid) < 6, join=tuple(f"{o}{j}" for o in solid for j in (0, 1) if o != k)))
            inked |= {(x, y) for x in range(box[0], box[2]) for y in range(box[1], box[3])}
    dots = {(x, y) for _, (way, at) in lines.items() for q in range(p[0], p[2] + 1, 2) for x, y in [(at, q) if way == "v" else (q, at)]}
    free = sorted(d for d in dots if not any((d[0] + i, d[1] + j) in inked for i in (-1, 0, 1) for j in (-1, 0, 1)))
    if free:
        parts.insert(0, Part("".join(rrect(x, y, x + 1, y + 1, 0) for x, y in free), role="solid", name="dots"))
    return parts


for _name, _say, _solid, _kw in (
        ("All", "all the borders of a table", "lrtbvh", {}), ("Outside", "the borders round a table", "lrtb", {}), ("OutsideThick", "thick borders round a table", "lrtb", {"thick": "lrtb"}),
        ("Inside", "the borders between the cells of a table", "vh", {}), ("None", "no borders", "", {}), ("Left", "a border on the left", "l", {}), ("Right", "a border on the right", "r", {}),
        ("Top", "a border at the top", "t", {}), ("Bottom", "a border at the bottom", "b", {}), ("LeftRight", "borders on the left and the right", "lr", {}), ("TopBottom", "borders at the top and the bottom", "tb", {}),
        ("BottomDouble", "a double border at the bottom", "b", {"double": "b"}), ("BottomThick", "a thick border at the bottom", "b", {"thick": "b"}),
        ("TopBottomDouble", "a border at the top and a double one at the bottom", "tb", {"double": "b"}), ("TopBottomThick", "a border at the top and a thick one at the bottom", "tb", {"thick": "b"})):
    glyph("Border" + _name, _say, styles=("regular",) if _name in ("All", "None") else RA, offcentre=True)(lambda n, s=_solid, kw=_kw: border(n, s, **kw))


# ---------------------------------------------------------------- objects lined up
def lined(n, guides, boxes, turned=False):
    """Guide lines and the objects that keep to them. guides: x of each upright line; boxes: (x0, y0, x1, y1) by stroke centres. turned: the same with x and y changed over."""
    turn = lambda b: (b[1], b[0], b[3], b[2]) if turned else b
    out = [Part(poly([(1.5, g), (n - 1.5, g)] if turned else [(g, 1.5), (g, n - 1.5)]), name=f"guide{i}", acc=True, join=tuple(f"b{j}" for j in range(4))) for i, g in enumerate(guides)]
    return out + [bx(turn(b), f"b{i}", join=tuple(f"guide{j}" for j in range(3))) for i, b in enumerate(boxes)]


def _lined(name, say, g16, b16, g20, b20, turned=False, mirror=False):
    glyph(name, say, styles=RFA, offcentre=True, mirror=mirror)(lambda n: lined(n, *S(n, (g16, b16), (g20, b20)), turned))


for _name, _say, _t in (("AlignTop", "line the objects up at the top", True),):
    _lined(_name, _say, [1.5], [(3.5, 2.5, 14.5, 6.5), (3.5, 9.5, 10.5, 13.5)], [1.5], [(3.5, 3.5, 18.5, 8.5), (3.5, 11.5, 13.5, 16.5)], _t)
_lined("AlignBottom", "line the objects up at the bottom", [14.5], [(1.5, 2.5, 12.5, 6.5), (5.5, 9.5, 12.5, 13.5)], [18.5], [(1.5, 3.5, 16.5, 8.5), (6.5, 11.5, 16.5, 16.5)], True)
for _name, _way, _t in (("Horizontal", "from left to right", False), ("Vertical", "from top to bottom", True)):
    _side = ("left", "right") if not _t else ("top", "bottom")
    _lined("AlignStart" + _name, f"objects packed at the {_side[0]}", [1.5], [(3.5, 3.5, 6.5, 12.5), (8.5, 3.5, 11.5, 12.5)], [1.5], [(3.5, 4.5, 7.5, 15.5), (9.5, 4.5, 13.5, 15.5)], _t, not _t)
    _lined("AlignEnd" + _name, f"objects packed at the {_side[1]}", [14.5], [(4.5, 3.5, 7.5, 12.5), (9.5, 3.5, 12.5, 12.5)], [18.5], [(6.5, 4.5, 10.5, 15.5), (12.5, 4.5, 16.5, 15.5)], _t, not _t)
    _lined("AlignCenter" + _name, f"objects packed round the middle, {_way}", [7.5], [(2.5, 3.5, 5.5, 12.5), (9.5, 3.5, 12.5, 12.5)], [9.5], [(3.5, 4.5, 7.5, 15.5), (11.5, 4.5, 15.5, 15.5)], _t)
    _lined("AlignSpaceBetween" + _name, f"objects apart from each other, {_way}", [1.5, 14.5], [(3.5, 3.5, 6.5, 12.5), (9.5, 3.5, 12.5, 12.5)], [1.5, 18.5], [(3.5, 4.5, 6.5, 15.5), (13.5, 4.5, 16.5, 15.5)], _t)
    _lined("AlignStretch" + _name, f"objects as wide as the room, {_way}" if not _t else f"objects as high as the room, {_way}", [1.5, 14.5], [(3.5, 3.5, 12.5, 6.5), (3.5, 9.5, 12.5, 12.5)], [1.5, 18.5], [(3.5, 4.5, 16.5, 8.5), (3.5, 11.5, 16.5, 15.5)], _t)


# ---------------------------------------------------------------- a pane that opens and closes
def pane(n, side, out):
    """A window with a pane at one side and an arrow in the rest of it. out: the arrow points away from the pane."""
    e, c, k = S(n, 14.5, 18.5), S(n, 7.5, 9.5), S(n, 2, 3)
    at, a, b = S(n, (5.5, 7.5, 12.5), (6.5, 9.5, 16.5))      # the line of the pane and the ends of the arrow
    flip = side in ("right", "bottom")
    m = (lambda v: n - v) if flip else (lambda v: v)
    pt = (lambda u, v: (m(u), v)) if side in ("left", "right") else (lambda u, v: (v, m(u)))
    tip, tail, s = (b, a, -1) if out else (a, b, 1)
    return [bx((1.5, 1.5, e, e), "frame", join=("side",)), divider(pt(at, 1.5), pt(at, e), "side", ("frame",)),
            Part(poly([pt(tail, c), pt(tip, c)]), name="shaft", inner=True, acc=True, join=("head",)), line("head", pt(tip + s * k, c - k), pt(tip, c), pt(tip + s * k, c + k), inner=True, acc=True, join=("shaft",))]


for _side in ("Right", "Bottom", "Top"):
    glyph(f"Panel{_side}Contract", f"close the {_side.lower()} pane", styles=RFA, offcentre=True, mirror=_side == "Right")(lambda n, s=_side.lower(): pane(n, s, False))
    if _side != "Right":
        glyph(f"Panel{_side}Expand", f"open the {_side.lower()} pane", styles=RFA, offcentre=True)(lambda n, s=_side.lower(): pane(n, s, True))
