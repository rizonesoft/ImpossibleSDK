"""The second part of the set: things of the house, the street and the desk, the twenty-seventh batch."""
from core import Part, Path, circle, poly, rrect
from glyphs2 import S, bx, il, sq
from more import glyph
from more_arrows import RA, RFA, R, arrow
from more_nodes import wire

RF = ("regular", "filled")


@glyph("ListBar", "a list beside a bar", styles=RA, offcentre=True, mirror=True)
def list_bar(n):
    x = S(n, 6.5, 7.5)
    return [sq((1, 1, S(n, 4, 5), n - 1), "bar", inner=False, acc=True), *[wire(f"l{i}", (x, y), (n - 1.5, y)) for i, y in enumerate(S(n, (2.5, 7.5, 12.5), (3.5, 9.5, 15.5)))]]


@glyph("SpeakerBox", "a loudspeaker", styles=RFA)
def loudspeaker(n):
    x, r, y = S(n, (3.5, 2.5, 10), (4.5, 3.5, 13))
    return [bx((x, 1.5, n - x, n - 1.5), "box", 0.5), Part(circle(n / 2, y, r), name="cone", inner=True, closed=True, acc=True), sq((n / 2 - 1, S(n, 4, 5), n / 2 + 1, S(n, 6, 7)), "tweeter")]


@glyph("Toolbox", "a box of tools", styles=RFA)
def toolbox(n):
    a, b, h, y = S(n, (4.5, 13.5, 1.5, 8.5), (5.5, 17.5, 2.5, 10.5))
    x = S(n, 5.5, 6.5)
    return [bx((1.5, a, n - 1.5, b), "case", 1.0, join=("grip",)), wire("grip", (x, a), (x, h), (n - x, h), (n - x, a), r=1.0, join=("case",)), Part(poly([(2.5, y), (n - 2.5, y)]), name="lid", inner=True, join=("latch0", "latch1")),
            *[sq((c - 1, y - 0.5, c + 1, y + 2.5), f"latch{i}", acc=True, join=("lid",)) for i, c in enumerate((S(n, 5, 6), n - S(n, 5, 6)))]]


@glyph("Medal", "a medal", styles=RFA)
def medal(n):
    """Its axis stands on a pixel, so the ribbon ends in one."""
    m, r = S(n, (7.5, 4), (9.5, 5))
    cy, y = n - 1.5 - r, S(n, 4.5, 6.5)
    return [Part(circle(m, cy, r), name="medal", fill=True, closed=True), sq((m - 1.5, cy - 1.5, m + 1.5, cy + 1.5), "middle", acc=True),
            Part(poly([(m - y + 1.5, 1.5), (m, y), (m + y - 1.5, 1.5)], r=0), name="ribbon")]


@glyph("Temperature", "how warm it is", styles=RFA)
def temperature(n):
    r, w = S(n, (3.5, 2.5), (4.5, 2.5))
    c, cy = n / 2, n - 1.5 - r
    k = (r * r - w * w) ** 0.5
    return [Part(Path().M(c - w, cy - k).V(1.5 + w).A(w, c + w, 1.5 + w, large=0, sweep=1).V(cy - k).A(r, c - w, cy - k, large=1, sweep=1).Z().s(), name="glass", fill=True, closed=True),
            sq((c - 1, S(n, 6, 7), c + 1, cy + 1), "warmth", acc=True)]


@glyph("Merge", "two ways become one", styles=R, offcentre=True)
def merge(n):
    m, a, k = S(n, (7.5, 6.5, 4), (9.5, 8.5, 5))
    d = S(n, 5, 7)
    return arrow([(m, a), (m, n - 1.5)], k) + [wire("left", (m - d, a - d), (m, a), join=("shaft", "right")), wire("right", (m + d, a - d), (m, a), join=("shaft", "left"))]


@glyph("SlashForward", "a slash", styles=R)
def slash(n):
    return [wire("slash", (1.5, n - 1.5), (n - 1.5, 1.5))]


@glyph("Stove", "a stove", styles=RFA)
def stove(n):
    y = S(n, 6.5, 6.5)
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "case", 0.5), il(2.5, n - 2.5, y, "top"), *[sq((x, 3, x + 2, 5), f"knob{x}", acc=True) for x in S(n, (4, 7, 10), (5, 9, 13))],
            Part(rrect(*S(n, (4.5, 8.5, 11.5, 11.5), (4.5, 9.5, 15.5, 15.5)), 0.5), name="door", inner=True, closed=True)]


@glyph("Bench", "a bench", styles=R, offcentre=True)
def bench(n):
    a, b, c, e = S(n, (3.5, 6.5, 9.5, 12.5), (4.5, 7.5, 11.5, 15.5))
    x = S(n, 3.5, 4.5)
    return [wire("back0", (1.5, a), (n - 1.5, a)), wire("back1", (1.5, b), (n - 1.5, b)), wire("seat", (1.5, c), (n - 1.5, c), join=("l", "r")), wire("l", (x, c), (x, e), join=("seat",)), wire("r", (n - x, c), (n - x, e), join=("seat",))]


@glyph("Backpack", "a backpack", styles=RFA)
def backpack(n):
    x, a, k, h = S(n, (2.5, 4.5, 4.0, 6.5), (3.5, 4.5, 5.0, 7.5))
    e = n - 1.5
    c, d = S(n, (5.5, 9.5), (6.5, 11.5))
    return [Part(Path().M(x, a + k).A(k, x + k, a, large=0, sweep=1).H(n - x - k).A(k, n - x, a + k, large=0, sweep=1).V(e - 0.5).A(0.5, n - x - 0.5, e, large=0, sweep=1).H(x + 0.5).A(0.5, x, e - 0.5, large=0, sweep=1).Z().s(), name="bag", fill=True, closed=True, join=("loop",)),
            wire("loop", (h, a), (h, 1.5), (n - h, 1.5), (n - h, a), join=("bag",)), Part(poly([(c, e - 2), (c, d), (n - c, d), (n - c, e - 2)]), name="pocket", inner=True, acc=True)]


@glyph("Stamp", "a stamp", styles=RF)
def stamp(n):
    x, a, w, b = S(n, (5.5, 7.5, 1.5, 10.5), (6.5, 9.5, 1.5, 13.5))
    e = n - 1.5
    m = S(n, 6.5, 8.5)
    return [Part(poly([(w, b), (w, a), (m, a), (x, 1.5), (n - x, 1.5), (n - m, a), (n - w, a), (n - w, b)], closed=True, r=0.5), name="stamp", fill=True, closed=True), wire("ink", (1.5, e), (e, e))]


@glyph("WindowRectanglePortrait", "a window with a tall part", styles=RFA)
def tall_part(n):
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), sq(S(n, (6, 4, 10, 12), (7, 4, 13, 16)), "part", acc=True)]


glyph("RectangleLandscapeLineHorizontal", "a wide box with a line", styles=RFA)(lambda n: [bx((1.5, S(n, 3.5, 4.5), n - 1.5, n - S(n, 3.5, 4.5)), "box", 1.0), Part(poly([(4.5, n / 2 - 0.5), (n - 4.5, n / 2 - 0.5)]), name="line", inner=True, acc=True)])


@glyph("RectanglePortraitSlash", "a tall box with a slash", styles=RF)
def tall_slash(n):
    x, k, y = S(n, (3.5, 5, 10.5), (4.5, 7, 13.5))
    a = (n - k - 1) / 2 + 0.5
    return [bx((x, 1.5, n - x, n - 1.5), "box", 1.0), Part(poly([(a, y), (a + k, y - k)]), name="slash", inner=True)]


@glyph("GlanceHorizontal", "news at a glance, side by side", styles=RF)
def glance(n):
    a, b = S(n, (6.5, 9.5), (8.5, 11.5))
    e = n - 1.5
    return [bx((1.5, 1.5, e, a), "wide", 0.5), bx((1.5, b, a, e), "left", 0.5), bx((b, b, e, e), "right", 0.5)]


@glyph("GlanceDefault", "news at a glance", styles=RF, mirror=True)
def glance_tall(n):
    a, b = S(n, (6.5, 9.5), (8.5, 11.5))
    e = n - 1.5
    return [bx((1.5, 1.5, a, e), "tall", 0.5), bx((b, 1.5, e, a), "top", 0.5), bx((b, b, e, e), "low", 0.5)]


@glyph("GasPump", "a petrol station", styles=RFA, offcentre=True, mirror=True)
def pump(n):
    a, b, y, x = S(n, (2.5, 8.5, 4, 11.5), (2.5, 11.5, 4, 14.5))
    e = n - 1.5
    return [bx((a, 1.5, b, e), "pump", 0.5, join=("hose",)), sq((a + 1.5, y, b - 1.5, y + S(n, 2, 4)), "screen", acc=True),
            wire("hose", (b, S(n, 8.5, 10.5)), (x, S(n, 8.5, 10.5)), (x, S(n, 12.5, 15.5)), (n - 1.5, S(n, 12.5, 15.5)), (n - 1.5, S(n, 5.5, 6.5)), (n - 4.5, S(n, 2.5, 3.5)), r=0, join=("pump",))]


@glyph("BuildingSkyscraper", "a tall building", styles=RFA)
def skyscraper(n):
    x, e, m = S(n, 3.5, 4.5), n - 1.5, n / 2
    k = S(n, 3, 4)
    return [bx((x, 1.5, n - x, e), "house", 0.5), *[sq((c - 1, y, c + 1, y + 2), f"w{c}{y}", acc=True) for c in (m - S(n, 1.5, 2) - 0.5 * (n == 16), m + S(n, 1.5, 2) + 0.5 * (n == 16)) for y in S(n, (4, 7, 10), (5, 5 + k, 5 + 2 * k))]]


@glyph("Sim", "a SIM card", styles=RFA)
def sim(n):
    x, k = S(n, (3.5, 3), (4.5, 4))
    e = n - 1.5
    return [Part(poly([(x, 1.5), (n - x - k, 1.5), (n - x, 1.5 + k), (n - x, e), (x, e)], closed=True, r={0: 0.5, 3: 0.5, 4: 0.5}), name="card", fill=True, closed=True), sq((S(n, 6, 7), S(n, 7, 9), n - S(n, 6, 7), S(n, 12, 15)), "chip", acc=True)]


@glyph("VideoShort", "a short film", styles=RFA)
def short(n):
    x, k = S(n, (3.5, 3), (4.5, 4))
    return [bx((x, 1.5, n - x, n - 1.5), "film", 1.0), Part(poly([(n / 2 - 1, n / 2 - k), (n / 2 - 1 + k, n / 2), (n / 2 - 1, n / 2 + k)], closed=True), role="solid", name="play", inner=True, acc=True)]
