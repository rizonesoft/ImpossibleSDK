"""The second part of the set: more than one of a thing. The first stands in front at the lower right, and the edge of the next shows behind it."""
import glyphs2
from core import Part, Path, circle, poly, rrect
from glyphs2 import S, bx, il, iv, sq
from more import glyph
from more_shapes import dot, sign

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


def area(n, x=0, y=0, up=0):
    """The box of the one in front by its stroke centres: 3 px from the edge that shows behind it. x, y: how much smaller it starts; up: how much earlier it ends."""
    e = n - 1.5
    return 4.5 + x, 4.5 + y, e, e - up


def behind(b, r=0.5, k=3, acc=True):
    x0, y0, x1, y1 = b
    return Part(poly([(x0 - k, y1 - k), (x0 - k, y0 - k), (x1 - k, y0 - k)], r=r), name="behind", acc=acc)


def multiple(name, say, x=0, y=0, up=0, styles=RFA, r=0.5, sign=False, **kw):
    """x, y, up: how much less room the front takes at 16 px and 20 px. The function draws it in that box. sign: the front has a sign that takes the accent."""
    def keep(draw):
        def both(n):
            b = area(n, *(S(n, *v) if isinstance(v, tuple) else v for v in (x, y, up)))
            dx, dy = -((b[0] - 4.5) // 2), (n - 0.5 - b[3]) // 2                # what is narrow or low stands in the middle
            return glyphs2.moved(draw(n, *b) + [behind(b, r, acc=not sign)], dx, dy)
        glyph(name, say, styles=styles, offcentre=True, **kw)(both)
        return draw
    return keep


def page(x0, y0, x1, y1, k):
    """A page with its corner folded."""
    return [Part(poly([(x0, y0), (x1 - k, y0), (x1, y0 + k), (x1, y1), (x0, y1)], closed=True, r={3: 0.5, 4: 0.5, 0: 0.5}), name="page", fill=True, closed=True, join=("fold",)),
            Part(poly([(x1 - k, y0), (x1 - k, y0 + k), (x1, y0 + k)]), name="fold", inner=True, join=("page",))]


@multiple("DocumentMultiple", "more documents", x=(1, 2))
def _(n, *b):
    return page(*b, S(n, 4, 5))


@multiple("DocumentBulletListMultiple", "more documents with lists", x=(1, 2))
def _(n, *b):
    x0, y0, x1, y1 = b
    return page(*b, S(n, 4, 5)) + [il(x0 + S(n, 4, 5), x1 - 2, y, f"line{y}") for y in S(n, (10.5, 12.5), (11.5, 14.5))] + [sq((x0 + 1.5, y - 0.5, x0 + 2.5, y + 0.5), f"point{y}") for y in S(n, (10.5, 12.5), (11.5, 14.5))]


@multiple("DocumentOnePageMultiple", "more pages", x=(1, 2))
def _(n, *b):
    x0, y0, x1, y1 = b
    return [bx(b, "page")] + [il(x0 + 2, x1 - 2, y, f"line{y}") for y in S(n, (7.5, 9.5, 11.5), (8.5, 11.5, 14.5))]


@multiple("MailMultiple", "more mail", up=(2, 3))
def _(n, *b):
    x0, y0, x1, y1 = b
    m, k = (x0 + x1) / 2, S(n, 5, 7)
    return [bx(b, "letter", join=("flap",)), Part(poly([(x0 + 1, y0 + 1), (m, y0 + k), (x1 - 1, y0 + 1)]), name="flap", inner=True, join=("letter",), knock_d=poly([(x0 + 1, y0 + 1), (m, y0 + k), (x1 - 1, y0 + 1)]))]


@multiple("CalendarMultiple", "more calendars")
def _(n, *b):
    x0, y0, x1, y1 = b
    y = y0 + S(n, 3, 4)
    return [bx(b, "frame", 1.0, join=("band",)), Part(poly([(x0, y), (x1, y)]), name="band", inner=True, join=("frame",), knock_d=Path().M(x0 + 1, y).H(x1 - 1).s())] + \
           [Part(dot(x, z), role="solid", name=f"day{x}{z}", inner=True) for x in S(n, (8, 11), (9, 14)) for z in S(n, (11,), (12, 15))]


def grid(n, b, columns, rows, head=False):
    x0, y0, x1, y1 = b
    names = [f"v{x}" for x in columns] + [f"h{y}" for y in rows]
    return [bx(b, "frame", join=tuple(names))] + [Part(poly([(x, y0), (x, y1)]), name=f"v{x}", inner=True, join=("frame", *names), knock_d=Path().M(x, y0 + 1).V(y1 - 1).s()) for x in columns] + \
           [Part(poly([(x0, y), (x1, y)]), name=f"h{y}", inner=True, join=("frame", *names), knock_d=Path().M(x0 + 1, y).H(x1 - 1).s()) for y in rows]


multiple("TableSimpleMultiple", "more tables of two by two")(lambda n, *b: grid(n, b, [(b[0] + b[2]) / 2], [(b[1] + b[3]) / 2]))
multiple("TableMultiple", "more tables")(lambda n, *b: grid(n, b, *S(n, ([7.5, 11.5], [7.5, 11.5]), ([8.5, 14.5], [8.5, 14.5]))))


@multiple("TabDesktopMultiple", "more tabs")
def _(n, *b):
    x0, y0, x1, y1 = b
    y, x = y0 + S(n, 3, 4), x0 + S(n, 5, 7)
    return [bx(b, "frame", 1.0, join=("tab", )), Part(poly([(x, y0), (x, y), (x1, y)]), name="tab", inner=True, join=("frame",), knock_d=Path().M(x, y0 + 1).V(y).H(x1 - 1).s())]


@multiple("CalculatorMultiple", "more calculators", x=(1, 2))
def _(n, *b):
    x0, y0, x1, y1 = b
    return [bx(b, "case", 1.0), il(x0 + 2, x1 - 2, y0 + 2 + S(n, 0, 1), "screen")] + [Part(dot(x, y), role="solid", name=f"key{x}{y}", inner=True) for x in S(n, (8, 12), (10, 15)) for y in S(n, (9, 12), (11, 15))]


@multiple("FormMultiple", "more forms")
def _(n, *b):
    x0, y0, x1, y1 = b
    return [bx(b, "frame", 1.0), il(x0 + 2, x1 - 2, y0 + 3, "label"), Part(rrect(x0 + 2, y0 + S(n, 5, 6), x1 - 2, y1 - S(n, 2, 3), 0), name="field", inner=True, closed=True)]


@multiple("ChartMultiple", "more charts")
def _(n, *b):
    x0, y0, x1, y1 = b
    e = y1 - 2
    return [bx(b, "frame", 1.0)] + [iv(x, t, e, f"bar{x}") for x, t in S(n, ((7.5, 9.5), (9.5, 7.5), (11.5, 10.5)), ((8.5, 12.5), (11.5, 8.5), (14.5, 10.5)))]


@multiple("SlideMultiple", "more slides", up=(2, 3))
def _(n, *b):
    x0, y0, x1, y1 = b
    return [bx(b, "slide", 1.0), il(x0 + 2, x1 - 2, y0 + S(n, 4, 5), "title")]


@multiple("SlideTextMultiple", "more slides with text", up=(2, 3))
def _(n, *b):
    x0, y0, x1, y1 = b
    return [bx(b, "slide", 1.0), il(x0 + 2, x1 - 2, y0 + 3, "l0"), il(x0 + 2, x1 - 2 - S(n, 2, 3), y0 + S(n, 5, 6), "l1")] + ([il(x0 + 2, x1 - 2, y0 + 9, "l2")] if n == 20 else [])


@multiple("VideoClipMultiple", "more clips")
def _(n, *b):
    return [bx(b, "frame", 1.0), Part(poly(S(n, [(8, 6.5), (12, 9.5), (8, 12.5)], [(10, 7.5), (15, 11.5), (10, 15.5)]), closed=True), role="solid", name="run", inner=True)]


@multiple("GiftCardMultiple", "more gift cards", up=(2, 3))
def _(n, *b):
    x0, y0, x1, y1 = b
    y, x = y0 + S(n, 4, 5), x0 + S(n, 4, 5)
    return [bx(b, "card", 1.0, join=("band", "tie")), Part(poly([(x0, y), (x1, y)]), name="band", inner=True, join=("card", "tie"), knock_d=Path().M(x0 + 1, y).H(x1 - 1).s()),
            Part(poly([(x, y0), (x, y1)]), name="tie", inner=True, join=("card", "band"), knock_d=Path().M(x, y0 + 1).V(y1 - 1).s())]


@multiple("RectanglePortraitSlashMultiple", "more tall pages, struck through", x=(1, 2), sign=True)
def _(n, *b):
    x0, y0, x1, y1 = b
    return [bx(b, "page"), Part(poly(S(n, [(7.5, 12.5), (12.5, 7.5)], [(8.5, 15.5), (16.5, 7.5)])), name="slash", inner=True, acc=True)]


for _name, _say, _kind in (("AddSquareMultiple", "add to all", "plus"), ("SubtractSquareMultiple", "take away from all", "minus"), ("DismissSquareMultiple", "dismiss them all", "x")):
    def _signs(n, *b, k=_kind):
        c, q = S(n, (9.5, 3), (11.5, 4))
        arms = {"plus": [((c - q, c), (c + q, c)), ((c, c - q), (c, c + q))], "minus": [((c - q, c), (c + q, c))], "x": [((c - q, c - q), (c + q, c + q)), ((c - q, c + q), (c + q, c - q))]}[k]
        return [bx(b, "frame", 1.0)] + [Part(poly(list(a)), name=f"arm{i}", inner=True, acc=True, join=(f"arm{1 - i}",)) for i, a in enumerate(arms)]
    multiple(_name, _say, sign=True)(_signs)


@multiple("FolderMultiple", "more folders", up=(1, 2))
def _(n, *b):
    x0, y0, x1, y1 = b
    k, t = 2, S(n, 3, 4)
    return [Part(poly([(x0, y0), (x0 + t, y0), (x0 + t + k, y0 + k), (x1, y0 + k), (x1, y1), (x0, y1)], closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="folder", fill=True, closed=True)]


@multiple("ArchiveMultiple", "more archives")
def _(n, *b):
    x0, y0, x1, y1 = b
    y = y0 + S(n, 3, 4)
    m = (x0 + x1) / 2
    return [bx((x0, y0, x1, y), "lid", join=("box",)), Part(poly([(x0 + 1, y), (x0 + 1, y1), (x1 - 1, y1), (x1 - 1, y)], r={1: 0.5, 2: 0.5}), name="box", join=("lid",), only="outline"),
            Part(rrect(x0 + 0.5, y, x1 - 0.5, y1 + 0.5, 1), role="solid", name="body", only="filled", join=("lid",)), Part(rrect(x0 + 1.5, y - 0.5, x1 - 1.5, y + 0.5, 0), role="solid", hole=True, name="edge", only="filled"), il(m - S(n, 1, 2), m + S(n, 1, 2), y + S(n, 3, 4), "slot")]


@multiple("CommentMultiple", "more comments")
def _(n, *b):
    x0, y0, x1, y1 = b
    k, x = S(n, 3, 4), x0 + 2
    return [Part(poly([(x0, y0), (x1, y0), (x1, y1 - k), (x + k, y1 - k), (x, y1), (x, y1 - k), (x0, y1 - k)], closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="bubble", fill=True, closed=True)]


@multiple("PhoneMultiple", "more phones", x=(2, 4))
def _(n, *b):
    x0, y0, x1, y1 = b
    m = (x0 + x1) / 2
    return [bx(b, "phone", 1.0), il(m - 1, m + 1, y1 - 2, "button")]


@multiple("BookmarkMultiple", "more bookmarks", x=(2, 4))
def _(n, *b):
    x0, y0, x1, y1 = b
    m = (x0 + x1) / 2
    return [Part(poly([(x0, y0), (x1, y0), (x1, y1), (m, y1 - (x1 - m)), (x0, y1)], closed=True, r={0: 0.5, 1: 0.5}), name="mark", fill=True, closed=True)]


@multiple("ClipboardMultiple", "more clipboards", x=(1, 2))
def _(n, *b):
    x0, y0, x1, y1 = b
    m = (x0 + x1) / 2
    k = S(n, 1.5, 2)
    return [bx(b, "board", 1.0, join=("clip",)), Part(rrect(m - k - 0.5, y0 + 0.5, m + k + 0.5, y0 + 2.5, 0), role="solid", name="clip", inner=True, join=("board",))]


@multiple("RadarRectangleMultiple", "more views with a radar")
def _(n, *b):
    x0, y0, x1, y1 = b
    q = S(n, 5, 7)
    return [bx(b, "frame", 1.0), Part(Path().M(x0 + 2, y1 - 2 - q).A(q, x0 + 2 + q, y1 - 2, sweep=1).s(), name="wave", inner=True), Part(dot(x0 + 2.5, y1 - 2.5), role="solid", name="point", inner=True)]


# ---------------------------------------------------------------- round ones, and those with an edge of their own
def rounds(name, say, draw, styles=RFA):
    def both(n):
        c, r = S(n, (9, 5.5), (11.5, 7))
        k = c - 3
        return [Part(circle(c, c, r), name="front", fill=True, closed=True)] + draw(n, c, r) + [Part(Path().M(1.5, k).A(k - 1.5, k, 1.5).s(), name="behind", acc=True)]
    glyph(name, say, styles=styles, offcentre=True)(both)


rounds("CoinMultiple", "more coins", lambda n, c, r: [iv(S(n, 8.5, 11.5), S(n, 6.5, 8.5), S(n, 11.5, 14.5), "one")])
rounds("EmojiMultiple", "more emoji", lambda n, c, r: [Part(dot(x, S(n, 8, 10)), role="solid", name=f"eye{x}", inner=True) for x in S(n, (7, 11), (9, 14))] + [Part(Path().M(c - S(n, 2.5, 3), c + S(n, 1.5, 2)).A(S(n, 3, 3.6), c + S(n, 2.5, 3), c + S(n, 1.5, 2), sweep=0).s(), name="smile", inner=True)])
rounds("ProhibitedMultiple", "more that may not be used", lambda n, c, r: [Part(poly([(c - r * 0.70710678, c - r * 0.70710678), (c + r * 0.70710678, c + r * 0.70710678)]), name="bar", inner=True, join=("front",), knock_d=poly([(c - r * 0.45, c - r * 0.45), (c + r * 0.45, c + r * 0.45)]))])


@glyph("PlayMultiple", "play them all", styles=RFA, offcentre=True)
def play_all(n):
    return [Part(poly(S(n, [(6.5, 1.5), (14.5, 8), (6.5, 14.5)], [(7.5, 1.5), (18.5, 10), (7.5, 18.5)]), closed=True), name="front", fill=True, closed=True, acc=True), Part(poly(S(n, [(3.5, 3.5), (3.5, 12.5)], [(4.5, 4.5), (4.5, 15.5)])), name="behind"),
            Part(poly(S(n, [(1.5, 5.5), (1.5, 10.5)], [(1.5, 6.5), (1.5, 13.5)])), name="behind2")]


@glyph("DatabaseMultiple", "more databases", styles=RFA, offcentre=True)
def databases(n):
    x0, x1, t, b, q = S(n, (4.5, 14.5, 6, 13, 1.5), (4.5, 18.5, 6.5, 16.5, 2))
    m, r = (x0 + x1) / 2, (x1 - x0) / 2
    ring = lambda y: Path().M(x0, y).A(r, x1, y, sweep=0, ry=q).s()
    body = Path().M(x0, t).A(r, x1, t, sweep=1, ry=q).V(b).A(r, x0, b, sweep=1, ry=q).Z().s()
    return [Part(body, name="drum", fill=True, closed=True, join=("ring",)), Part(ring(t), name="ring", inner=True, join=("drum",)), Part(Path().M(x0 - 3, S(n, 10.5, 13.5)).V(t - 3).A(r, x0 - 3 + r, t - 3 - q, sweep=1, ry=q).s(), name="behind", acc=True)]


@glyph("LaptopMultiple", "more laptops", styles=RFA, offcentre=True)
def laptops(n):
    b, y, x = S(n, ((4.5, 5.5, 13.5, 11.5), 14.5, 3.5), ((4.5, 5.5, 16.5, 14.5), 17.5, 2.5))
    return [bx(b, "screen"), Part(poly([(x, y), (n - 1.5, y)]), name="base"), behind(b)]


@glyph("CubeMultiple", "more cubes", styles=RFA, offcentre=True)
def cubes(n):
    c, t, k, h = S(n, (9.5, 4.5, 5, 5), (11.5, 4.5, 7, 7))
    a, s = S(n, 2.5, 3.5), S(n, 5, 7)
    top, left, right, mid = (c, t), (c - k, t + a), (c + k, t + a), (c, t + 2 * a)
    return [Part(poly([top, right, (c + k, t + a + s), (c, t + 2 * a + s), (c - k, t + a + s), left], closed=True, r=0.3), name="cube", fill=True, closed=True, join=("edges", "stem")),
            Part(poly([left, mid, right]), name="edges", inner=True, join=("cube", "stem"), knock_d=poly([(c - k + 1.5, t + a + 0.75), mid, (c + k - 1.5, t + a + 0.75)])), Part(poly([mid, (c, t + 2 * a + s)]), name="stem", inner=True, join=("cube", "edges"), knock_d=Path().M(c, mid[1]).V(t + 2 * a + s - 1.5).s()),
            Part(poly([(1.5, S(n, 9.5, 11.5)), (1.5, S(n, 3.5, 4.5)), S(n, (5.5, 1.5), (7.5, 1.5))]), name="behind", acc=True)]
