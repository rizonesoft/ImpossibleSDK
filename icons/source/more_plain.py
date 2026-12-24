"""The second part of the set: bursts, screens with something in them, chevrons and new pairs, the thirty-eighth batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph, with_mark
from more_arrows import RA, RFA, arrow
from more_inside import inside
from more_nodes import wire

# ---------------------------------------------------------------- a base of the set with a mark
for _name, _base, _kind, _say, _styles in (
        ("PlugConnectedAdd", "Connected", "plus", "connect one more", RFA),
        ("PlugConnectedCheckmark", "Connected", "check", "connected, and it works", RFA), ("PlugConnectedSettings", "Connected", "gear", "settings of a connection", RA),
        ("NotebookSectionArrowRight", "NotebookSection", "right", "on to the section", RFA), ("TagPercent", "Tag", "percent", "a price cut", RFA)):
    glyph(_name, _say, styles=_styles, offcentre=True, mirror=_kind == "right")(with_mark(_base, _kind))


# ---------------------------------------------------------------- bursts
def cross(n):
    c = S(n, 2.5, 3.5)
    return [Part(poly([(c, 0.5), (c, 2 * c - 0.5)]), name="stem", join=("across",)), Part(poly([(0.5, c), (2 * c - 0.5, c)]), name="across", join=("stem",))]


def small_tick(n):
    return [Part(poly(S(n, [(0.5, 2.5), (1.5, 3.5), (4.5, 0.5)], [(0.5, 2.5), (3.5, 5.5), (7.5, 1.5)]), r=0), name="tick")]


def burst(n):
    """Two squares on each other, one of them standing on its corner: the outline of both."""
    c, h, r = S(n, (7.5, 4, 6), (9.5, 5, 8))
    q = r - h
    side = [(-h, -q), (-h, -h), (-q, -h), (0, -r)]
    pts = []
    for _ in range(4):
        pts += [(c + x, c + y) for x, y in side]
        side = [(-y, x) for x, y in side]
    return Part(poly(pts, closed=True), name="burst", fill=True, closed=True)


glyph("AddStarburst", "something new", styles=RFA, offcentre=True)(lambda n: [burst(n), *inside(cross(n), S(n, 8, 10), S(n, 8, 10))])
glyph("CheckmarkStarburst", "proved to be right", styles=RFA, offcentre=True)(lambda n: [burst(n), *inside(small_tick(n), S(n, 8, 10), S(n, 8, 10))])


@glyph("Premium", "worth more", styles=RFA)
def gem(n):
    x0, x1, y0, y1, y2, d = S(n, (1.5, 14.5, 2.5, 6.5, 13.5, 3), (1.5, 18.5, 3.5, 8.5, 16.5, 4))
    c = n / 2
    return [Part(poly([(x0 + d, y0), (x1 - d, y0), (x1, y1), (c, y2), (x0, y1)], closed=True, r=0.5), name="stone", fill=True, closed=True, join=("girdle",)), wire("girdle", (x0, y1), (x1, y1), inner=True, acc=True, join=("stone",))]


# ---------------------------------------------------------------- pages and screens
@glyph("News", "a newspaper", styles=RFA, offcentre=True, mirror=True)
def paper(n):
    y0, y1, x, e = S(n, (2.5, 13.5, 11.5, 14.5), (2.5, 17.5, 15.5, 18.5))
    k = S(n, 4, 5)
    return [bx((1.5, y0, x, y1), "page", 1.0, join=("fold",)), wire("fold", (x, y0 + 3), (e, y0 + 3), (e, y1), (x, y1), r=1.0, join=("page",)), sq((k, y0 + 2.5, x - 2.5, y0 + S(n, 4.5, 6.5)), "headline", acc=True),
            *[wire(f"line{i}", (k + 0.5, y), (x - 3, y), inner=True) for i, y in enumerate(S(n, (8.5, 10.5), (11.5, 14.5)))]]


@glyph("AppFolder", "programs in one place", styles=RFA)
def app_folder(n):
    k, a, b = S(n, (2, 5, 9), (3, 5, 12))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "case", 1.0), *[sq((x, y, x + k, y + k), f"app{x}{y}", acc=(x, y) == (b, b)) for x in (a, b) for y in (a, b)]]


@glyph("ShiftsActivity", "what happened in a shift", styles=RFA)
def activity(n):
    m, k = S(n, (8.5, 3), (9.5, 4))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "square", 1.0), wire("pulse", (3.5, m), (S(n, 5.5, 6.5), m), (S(n, 6.5, 8.5), m - k), (S(n, 9.5, 11.5), m + k - 1), (S(n, 10.5, 13.5), m), (n - 3.5, m), inner=True, acc=True)]


@glyph("DocumentHeartPulse", "a report on health", styles=RFA)
def doc_pulse(n):
    a, b, m = S(n, (2.5, 13.5, 8.5), (2.5, 17.5, 10.5))
    return [bx((a, 1.5, b, n - 1.5), "page", 1.0), wire("pulse", (a + 2, m), (S(n, 5.5, 6.5), m), (S(n, 6.5, 8.5), m - S(n, 3, 4)), (S(n, 9.5, 11.5), m + S(n, 2, 3)), (S(n, 10.5, 13.5), m), (b - 2, m), inner=True, acc=True)]


# ---------------------------------------------------------------- with a chevron
def chevron(n, x, y, k):
    return wire("chevron", (x - k, y - k), (x, y), (x + k, y - k), acc=True)


@glyph("VideoChevronDown", "more for the picture", styles=RFA, offcentre=True, mirror=True)
def video_more(n):
    y0, y1, a = S(n, (2.5, 9.5, 8.5), (3.5, 12.5, 12.5))
    e, m = n - 1.5, (y0 + y1) / 2
    return [bx((1.5, y0, a, y1), "case", 1.0), Part(poly([(a + 2, m - 0.5), (e, y0 + 1), (e, y1 - 1), (a + 2, m + 0.5)], closed=True, r=0.5), name="cone", fill=True, closed=True), chevron(n, S(n, 7.5, 9.5), S(n, 14.5, 18.5), S(n, 2, 3))]


# ---------------------------------------------------------------- text and arrows
@glyph("ArrowTrendingText", "what the rise says", styles=RA)
def trend_text(n):
    e = n - 1.5
    way = S(n, [(1.5, 8.5), (5.5, 4.5), (8.5, 7.5), (14.5, 1.5)], [(1.5, 11.5), (7.5, 5.5), (10.5, 8.5), (17.5, 1.5)])
    return [*arrow(way, S(n, 3, 4), acc=True), *[wire(f"line{i}", (1.5, y), (x, y)) for i, (x, y) in enumerate(((e, n - S(n, 4.5, 5.5)), (S(n, 9.5, 12.5), n - 1.5)))]]


@glyph("TextArrowDownRightColumn", "the text goes on in the next column", styles=RA, offcentre=True, mirror=True)
def next_column(n):
    b, e = S(n, 6.5, 8.5), n - 1.5
    ys = S(n, (2.5, 5.5, 8.5), (2.5, 6.5, 10.5))
    x = S(n, 3.5, 4.5)
    return [*[wire(f"line{i}", (1.5, y), (b, y)) for i, y in enumerate(ys)], *[wire(f"next{i}", (b + 3, y), (e, y)) for i, y in enumerate(ys[:2])],
            *arrow([(x, ys[2] + 2), (x, n - 3.5), (S(n, 13.5, 17.5), n - 3.5)], 2, r=1.0, acc=True)]


@glyph("KeyboardLayoutResize", "a wider keyboard", styles=RA)
def keys_wider(n):
    y1, y, e, k = S(n, (8.5, 12.5, 14.5, 2), (11.5, 15.5, 18.5, 2))
    return [bx((1.5, 1.5, e, y1), "case", 1.0), *[sq((q, 4, q + 1, 5), f"key{i}") for i, q in enumerate(S(n, (4, 6, 9, 11), (4, 7, 12, 15)))], wire("space", (S(n, 5.5, 6.5), y1 - 2), (n - S(n, 5.5, 6.5), y1 - 2), inner=True),
            wire("line", (1.5, y), (e, y), acc=True, join=("a", "b")), wire("a", (1.5 + k, y - k), (1.5, y), (1.5 + k, y + k), acc=True, join=("line",)), wire("b", (e - k, y - k), (e, y), (e - k, y + k), acc=True, join=("line",))]
