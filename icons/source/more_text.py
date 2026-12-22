"""The second part of the set: lines of text, how they stand and where."""
from core import Part, circle, poly, rrect
from glyphs2 import S, bx, page_parts, sq
from more import glyph, table
from more_arrows import arrow, head, turned

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")

# ---------------------------------------------------------------- batch 7: lines of text
QUARTER = {"": ("", ""), "90": ("yt", ", turned a quarter to the right"), "270": ("xt", ", turned a quarter to the left")}


def rows(n):
    return S(n, (1.5, 5.5, 9.5, 13.5), (2.5, 7.5, 12.5, 17.5))


def upright(way, n, ys):
    """Where a point goes when lines at ys are turned: they stay on the same pixels, counted from the other side."""
    at = turned(n, way.replace("y", ""))
    return (lambda p: at((p[0], ys[0] + ys[-1] - p[1]))) if "y" in way else at


def text(n, spans, way="", ys=None, **kw):
    """Lines of text: spans has the start and the end of each."""
    ys = ys or rows(n)
    at = upright(way, n, ys)
    return [Part(poly([at((a, y)), at((b, y))]), name=f"l{i}", **kw) for i, ((a, b), y) in enumerate(zip(spans, ys))]


def widths(n, *short):
    """Full lines, but for those in short: line -> which side they keep to."""
    a, b, w = 1.5, n - 1.5, S(n, 9, 11)
    pick = {"left": (a, a + w), "right": (b - w, b), "center": ((a + b - w) / 2, (a + b + w) / 2), "": (a, b)}
    return [pick[s] for s in short]


for _turn, (_way, _said) in QUARTER.items():
    for _name, _say, _short in (("Left", "to the left", ("", "left") * 2), ("Right", "to the right", ("", "right") * 2), ("Center", "to the middle", ("", "center") * 2), ("Justify", "to both sides", ("",) * 4),
                                ("JustifyLow", "to both sides, but for the last line", ("",) * 3 + ("left",))):
        if _turn or _name.startswith("Justify"):
            glyph(f"TextAlign{_name}{_turn}", f"align text {_say}{_said}", styles=R, offcentre=True, mirror=_name == "JustifyLow" and not _turn)(lambda n, s=_short, w=_way: text(n, widths(n, *s), w))
    for _name, _in in (("Increase", True), ("Decrease", False)):
        def _indent(n, w=_way, inward=_in):
            y, (a, b), x, k = S(n, 7.5, 9.5), S(n, (1.5, 5.5), (1.5, 6.5)), S(n, 8.5, 10.5), S(n, 2, 3)
            ys = S(n, (1.5, 5.5, 9.5, 13.5), (1.5, 6.5, 12.5, 17.5))
            at, pts = upright(w, n, ys), [(a, y), (b, y)] if inward else [(b, y), (a, y)]
            return text(n, [(1.5, n - 1.5), (x, n - 1.5), (x, n - 1.5), (1.5, n - 1.5)], w, ys) + arrow([at(p) for p in pts], k, acc=True)
        glyph(f"TextIndent{_name}{_turn}", f"{'more' if _in else 'less'} room before the text{_said}", styles=RA, offcentre=True, mirror=not _turn)(_indent)
    if _turn:
        def _list(n, w=_way):
            ys, a = S(n, (2.5, 7.5, 12.5), (3.5, 9.5, 15.5)), 6.5
            at = upright(w, n, ys)
            return [Part(circle(*at((2.5, y)), 1.5), role="solid", name=f"dot{i}", acc=True) for i, y in enumerate(ys)] + text(n, [(a, n - 1.5)] * 3, w, ys)
        glyph(f"TextBulletList{_turn}", f"a list with points{_said}", styles=RA, offcentre=True)(_list)


# ---------------------------------------------------------------- columns of text
def columns(n, *spans):
    ys = rows(n)
    return [Part(poly([(a, y), (b, y)]), name=f"c{i}{j}") for i, (a, b) in enumerate(spans) for j, y in enumerate(ys)]


for _name, _say, _g16, _g20 in (
        ("Two", "text in two columns", ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5))), ("Three", "text in three columns", ((1.5, 4.5), (6.5, 9.5), (11.5, 14.5)), ((1.5, 5.5), (7.5, 12.5), (14.5, 18.5))),
        ("TwoLeft", "text in two columns, the left one narrow", ((1.5, 4.5), (7.5, 14.5)), ((1.5, 5.5), (8.5, 18.5))), ("TwoRight", "text in two columns, the right one narrow", ((1.5, 8.5), (11.5, 14.5)), ((1.5, 11.5), (14.5, 18.5))),
        ("OneNarrow", "text in one narrow column", ((4.5, 10.5),), ((5.5, 13.5),))):
    glyph("TextColumn" + _name, _say, styles=R, offcentre=True, small=_name == "OneNarrow", mirror=_name in ("TwoLeft", "TwoRight"))(lambda n, a=_g16, b=_g20: columns(n, *S(n, a, b)))


# ---------------------------------------------------------------- where an object stands in the text
def _placed(name, say, box16, box20, spans16, spans20, solid=False, mirror=False):
    def draw(n):
        b, sp = S(n, box16, box20), S(n, spans16, spans20)
        ys = rows(n)
        thing = sq((b[0] - 0.5, b[1] - 0.5, b[2] + 0.5, b[3] + 0.5), "thing", inner=False, acc=True) if solid else bx(b, "thing", acc=True)
        return [Part(poly([(a, ys[i]), (c, ys[i])]), name=f"t{i}{j}") for i, r in enumerate(sp) for j, (a, c) in enumerate(r)] + [thing]
    glyph(name, say, styles=RFA if not solid else RA, offcentre=True, mirror=mirror)(draw)


_F16, _F20 = ((1.5, 14.5),), ((1.5, 18.5),)
_placed("TextPositionSquareLeft", "text to the right of an object", (1.5, 5.5, 6.5, 10.5), (1.5, 6.5, 8.5, 13.5), (_F16, ((9.5, 14.5),), ((9.5, 14.5),), _F16), (_F20, ((11.5, 18.5),), ((11.5, 18.5),), _F20), mirror=True)
_placed("TextPositionSquareRight", "text to the left of an object", (9.5, 5.5, 14.5, 10.5), (11.5, 6.5, 18.5, 13.5), (_F16, ((1.5, 6.5),), ((1.5, 6.5),), _F16), (_F20, ((1.5, 8.5),), ((1.5, 8.5),), _F20), mirror=True)
_placed("TextPositionSquare", "text on both sides of an object", (5.5, 4.5, 10.5, 10.5), (6.5, 5.5, 13.5, 14.5), (_F16, ((1.5, 2.5), (13.5, 14.5)), ((1.5, 2.5), (13.5, 14.5)), _F16), (_F20, ((1.5, 3.5), (16.5, 18.5)), ((1.5, 3.5), (16.5, 18.5)), _F20))
_placed("TextPositionTopBottom", "text above and below an object", (4.5, 4.5, 11.5, 10.5), (5.5, 5.5, 14.5, 14.5), (_F16, (), (), _F16), (_F20, (), (), _F20))
_placed("TextPositionFront", "an object in front of the text", (4.5, 4.5, 11.5, 10.5), (5.5, 5.5, 14.5, 14.5), (_F16, ((1.5, 2.5), (13.5, 14.5)), ((1.5, 2.5), (13.5, 14.5)), _F16), (_F20, ((1.5, 3.5), (16.5, 18.5)), ((1.5, 3.5), (16.5, 18.5)), _F20), solid=True)
_placed("TextPositionLine", "an object in a line of text", (4.5, 1.5, 11.5, 9.5), (5.5, 2.5, 14.5, 12.5), ((), (), ((1.5, 2.5), (13.5, 14.5)), _F16), ((), (), ((1.5, 3.5), (16.5, 18.5)), _F20))


# ---------------------------------------------------------------- text in a box
def boxed(n, ys, span, way="", short=0, end=0):
    """short: how much the second line is shorter at each end, or two lines in the middle read as an equals sign. end: how much it is
    shorter at its end alone, or two upright lines read as a pause."""
    at, e = turned(n, way), n - 1.5
    return [bx((1.5, 1.5, e, e), "box", 1.0)] + [Part(poly([at((span[0] + i * short, y)), at((span[1] - i * (short + end), y))]), name=f"l{i}", inner=True, acc=True) for i, y in enumerate(ys)]


for _v, _ys in (("Top", ((4.5, 7.5), (4.5, 8.5))), ("Middle", ((6.5, 9.5), (8.5, 11.5))), ("Bottom", ((8.5, 11.5), (11.5, 15.5)))):
    for _h, _span in (("Left", ((4.5, 8.5), (4.5, 10.5))), ("Center", ((5.5, 10.5), (6.5, 13.5))), ("Right", ((7.5, 11.5), (9.5, 15.5)))):
        _name = "Center" if (_v, _h) == ("Middle", "Center") else _v + _h
        glyph("TextBoxAlign" + _name, f"text at the {_v.lower()} {_h.lower()} of a box" if _name != "Center" else "text in the middle of a box", styles=RFA, mirror=_h != "Center")(
            lambda n, ys=_ys, sp=_span, k=int(_h == "Center"): boxed(n, S(n, *ys), S(n, *sp), short=k))
    for _turn in ("", "90"):
        glyph(f"TextBoxAlign{_v}{_turn}", f"text at the {_v.lower()} of a box{QUARTER[_turn][1]}", styles=RFA)(lambda n, ys=_ys, w=QUARTER[_turn][0]: boxed(n, S(n, *ys), S(n, (4.5, 11.5), (4.5, 15.5)), w, end=S(n, 2, 3) if w else 0))


# ---------------------------------------------------------------- the number of a page
def page_number(n, x, y):
    """A page with a 1 on it, its stem at x from y down."""
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "page"), Part(poly([(x - 1, y + 1), (x, y), (x, y + S(n, 3, 4))]), name="number", inner=True, acc=True)]


for _v, _ys in (("Top", (3.5, 4.5)), ("Bottom", (9.5, 11.5))):
    for _h, _xs in (("Left", (5.5, 7.5)), ("Center", (8.5, 10.5)), ("Right", (11.5, 13.5))):
        glyph(f"DocumentPage{_v}{_h}", f"the number of the page at the {_v.lower()} {_h.lower()}", styles=RFA, mirror=_h != "Center")(lambda n, xs=_xs, ys=_ys: page_number(n, S(n, *xs), S(n, *ys)))


# ---------------------------------------------------------------- rows and columns of a table that stand out
def marked(n, *which):
    """The table with a row or a column in solid, under the lines, so that no colour mixes with them."""
    a, b, e = *S(n, (5.5, 10.5), (7.5, 12.5)), n - 1.5
    boxes = {"row0": (1.5, 1.5, e, a), "row2": (1.5, b, e, e), "col0": (1.5, 1.5, a, e)}
    parts = [p for p in table(n)]
    which_names = [f"solid{w}" for w in which]
    names = [p.name for p in parts] + which_names
    for p in parts:
        p.join = tuple(x for x in names if x != p.name)
    return [sq(boxes[w], f"solid{w}", inner=False, acc=True, join=tuple(x for x in names if x != f"solid{w}")) for w in which] + parts


for _name, _say, _which in (("FreezeRow", "keep the top row in sight", ("row0",)), ("FreezeColumn", "keep the first column in sight", ("col0",)), ("FreezeColumnAndRow", "keep the top row and the first column in sight", ("row0", "col0")),
                            ("BottomRow", "the bottom row of a table", ("row2",))):
    glyph("Table" + _name, _say, styles=RA, mirror="Column" in _name)(lambda n, w=_which: marked(n, *w))
