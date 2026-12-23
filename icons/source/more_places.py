"""The second part of the set: rooms with a screen, two screens, parts of a page, and marks on what stands already, the thirty-second batch."""
from core import Part, Path, circle, poly, rrect
from glyphs2 import S, bx, sq
from more import glyph, marks
from more_arrows import RA, RFA, arrow
from more_nodes import wire
from more_ways import tip

RF = ("regular", "filled")


# ---------------------------------------------------------------- marks on what stands already
SAY32 = {"Text": ("Text", "text"), "DualScreen": ("DualScreen", "two screens"), "ArrowCounterclockwise": ("ArrowCounterclockwise", "the way back")}
marks((("Text", "Percent"), ("DualScreen", "Desktop"), ("ArrowCounterclockwise", "Info")), SAY32)


# ---------------------------------------------------------------- a room to meet in, by its screen
def wall(n, y0, y1, *more):
    return [bx((1.5, y0, n - 1.5, y1), "screen", 1.0), *more]


@glyph("DeviceMeetingRoom", "a room to meet in, with its screen", styles=RFA)
def room(n):
    a, b, y, x = S(n, (1.5, 9.5, 12.5, 2.5), (1.5, 12.5, 15.5, 2.5))
    e = n - 1.5
    return wall(n, a, b, Part(poly([(x, e), (x, y), (n - x, y), (n - x, e)], r=1.0), name="table", acc=True))


@glyph("DeviceMeetingRoomBar", "a room to meet in, with a sound bar", styles=RFA)
def room_bar(n):
    a, b, y, x, k = S(n, (1.5, 8.5, 11.5, 2.5, 4), (2.5, 11.5, 14.5, 3.5, 5))
    m = n / 2
    return wall(n, a, b, Part(rrect(x - 0.5, y - 0.5, n - x + 0.5, y + 3.5, 1.0), role="solid", name="bar", acc=True), *[Part(rrect(q - 1, y + 0.5, q + 1, y + 2.5, 0), role="solid", hole=True, name=f"speaker{i}") for i, q in enumerate((m - k + 1, m + k - 1))])


@glyph("DeviceMeetingRoomRemote", "a room to meet in, and what controls it", styles=RFA, offcentre=True)
def room_remote(n):
    x, y, b, c = S(n, (9.5, 6.5, 11.5, 7.5), (13.5, 8.5, 14.5, 11.5))
    e = n - 1.5
    return [Part(poly([(c, b), (1.5, b), (1.5, 1.5), (e, 1.5), (e, y - 2)], r=1.0), name="screen"), bx((x, y, e, e), "remote", 1.0, acc=True), sq((x + 1.5, y + 1.5, e - 1.5, y + 3.5), "button", acc=True)]


# ---------------------------------------------------------------- two screens side by side
def pair(n, *more):
    y, m = S(n, 2.5, 3.5), n / 2
    return [bx((1.5, y, n - 1.5, n - y), "case", 1.0, join=("fold",)), *more]


@glyph("DualScreenSpan", "one thing over both screens", styles=RA)
def span(n):
    y, a, m = S(n, (2.5, 4, 7.5), (3.5, 4, 9.5))
    return [bx((1.5, y, n - 1.5, n - y), "case", 1.0, join=("fold0", "fold1")), wire("fold0", (m, y), (m, m - S(n, 4, 3)), join=("case",)), wire("fold1", (m, m + S(n, 4, 3)), (m, n - y), join=("case",)), *arrow([(a + 0.5, m), (n - a - 0.5, m)], S(n, 2, 3), True, acc=True)]


@glyph("DualScreenMirror", "the same on both screens", styles=RA)
def mirror(n):
    y, m, k = S(n, (2.5, 8, 2), (3.5, 10, 3))
    a = S(n, 3, 4)
    return [bx((1.5, y, m - 1.5, n - y), "left", 1.0), bx((m + 1.5, y, n - 1.5, n - y), "right", 1.0), sq((a, y + 1.5, a + 2, y + 3.5), "same0", acc=True), sq((n - a - 2, y + 1.5, n - a, y + 3.5), "same1", acc=True)]


@glyph("DualScreenGroup", "two screens as one group", styles=RA)
def group(n):
    y, m, k = S(n, (4.5, 8, 3), (5.5, 10, 4))
    e = n - 1.5
    corners = [wire(f"c{i}", (x, a + s * k), (x, a), (x + d * k, a), acc=True) for i, (x, a, d, s) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (1.5, e, 1, -1), (e, e, -1, -1)))]
    return [*corners, bx((4.5, y, m - 0.5, n - y), "left", 0.5, join=("right",)), Part(poly([(m - 0.5, y), (n - 4.5, y), (n - 4.5, n - y), (m - 0.5, n - y)], r=0.5), name="right", join=("left",))]


@glyph("DualScreenVibrate", "two screens that shake", styles=RFA)
def shake(n):
    y, x, m, a = S(n, (3.5, 4.5, 8, 5.5), (4.5, 5.5, 10, 6.5))
    return [bx((x, y, n - x, n - y), "case", 1.0, join=("fold",)), wire("fold", (m - 0.5, y), (m - 0.5, n - y), inner=True, join=("case",)),
            wire("shake0", (1.5, a), (1.5, n - a), acc=True), wire("shake1", (n - 1.5, a), (n - 1.5, n - a), acc=True)]


# ---------------------------------------------------------------- computers and windows
@glyph("ViewDesktop", "as on the computer", styles=RFA)
def as_desktop(n):
    y, f, k = S(n, (10.5, 14.5, 3), (13.5, 18.5, 4))
    m = n / 2
    return [bx((1.5, 1.5, n - 1.5, y), "screen", 1.0, join=("neck",)), wire("foot", (m - k + 0.5, f), (m + k - 0.5, f), join=("neck",)), sq((m - 1, y, m + 1, f), "neck", inner=False, join=("foot", "screen")),
            *[wire(f"line{q}", (4.5, q), (x, q), inner=True, acc=True) for q, x in S(n, ((4.5, 11.5), (7.5, 8.5)), ((5.5, 15.5), (9.5, 10.5)))]]


@glyph("ViewDesktopMobile", "as on the computer and on the phone", styles=RFA, offcentre=True)
def as_both(n):
    x, y, b, c, f = S(n, (9.5, 5.5, 10.5, 7.5, 3.5), (12.5, 6.5, 13.5, 10.5, 4.5))
    e = n - 1.5
    return [Part(poly([(c, b), (1.5, b), (1.5, 1.5), (e, 1.5), (e, y - 2)], r=1.0), name="screen", join=("stem",)), wire("foot", (f, e), (c, e), join=("stem",)), wire("stem", ((f + c) / 2, b), ((f + c) / 2, e), join=("screen", "foot")), bx((x, y, e, e), "phone", 1.0, acc=True)]


@glyph("WindowColumnOneFourthLeftFocusTop", "a window with a narrow column at the left, its top chosen", styles=RA, mirror=True, offcentre=True)
def quarter(n):
    x, y = S(n, (5.5, 7.5), (6.5, 9.5))
    e = n - 1.5
    return [bx((1.5, 1.5, e, e), "frame", 1.0, join=("col", "row")), wire("col", (x, 1.5), (x, e), join=("frame", "row")), wire("row", (1.5, y), (x, y), join=("frame", "col")), sq((3, 3, x - 1.5, y - 1.5), "chosen", acc=True)]


# ---------------------------------------------------------------- tasks, pictures, playing
@glyph("TaskListRectangle", "tasks on a card", styles=RFA, mirror=True)
def tasks(n):
    y, ys, x = S(n, (2.5, (5, 9), 7.5), (3.5, (6, 12), 8.5))
    return [bx((1.5, y, n - 1.5, n - y), "card", 1.0), *[q for i, a in enumerate(ys) for q in (sq((4, a, 6, a + 2), f"dot{i}", acc=True), wire(f"line{i}", (x, a + 0.5), (n - 4.5, a + 0.5), inner=True))]]


@glyph("VideoPlayPause", "play or pause", styles=RFA, offcentre=True)
def play_pause(n):
    m, x, a, b, y = S(n, (7.5, 7.5, 9, 13, 3.5), (9.5, 9.5, 13, 17, 3.5))
    k = m - y
    return [Part(poly([(1.5, y), (1.5 + k, m), (1.5, m + k)], closed=True, r=0.5), name="play", fill=True, closed=True), sq((a, y - 0.5, a + 2, 2 * m - y + 0.5), "pause0", inner=False, acc=True), sq((b, y - 0.5, b + 2, 2 * m - y + 0.5), "pause1", inner=False, acc=True)]


@glyph("SquareWidthHeight", "how wide and how high", styles=RA)
def sizes(n):
    x, k = S(n, (6.5, 2), (7.5, 2))
    e = n - 1.5
    return [bx((x, 1.5, e, n - x), "square", 0.5), *[wire(name, *pts, acc=True, join=("end0", "end1", "end2", "end3")) for name, pts in (("high", ((2.5, 1.5), (2.5, n - x))), ("wide", ((x, n - 2.5), (e, n - 2.5))))],
            *[wire(f"end{i}", *p, acc=True, join=("high", "wide")) for i, p in enumerate((((1.5, 1.5), (3.5, 1.5)), ((1.5, n - x), (3.5, n - x)), ((x, n - 3.5), (x, e)), ((e, n - 3.5), (e, e))))]]


@glyph("TextDensity", "how close the lines stand", styles=RA)
def density(n):
    e, m = n - 1.5, n / 2
    a = S(n, (1.5, 3.5, 5.5, 7.5, 9.5, 11.5, 13.5), (1.5, 3.5, 5.5, 7.5, 9.5, 11.5, 13.5, 15.5, 17.5))
    b = S(n, (1.5, 5.5, 9.5, 13.5), (1.5, 5.5, 9.5, 13.5, 17.5))
    return [*[wire(f"wide{y}", (1.5, y), (m - 1.5, y)) for y in b], *[wire(f"close{y}", (m + 1.5, y), (e, y), acc=True) for y in a]]


# ---------------------------------------------------------------- buildings
@glyph("BuildingTownhouse", "two houses wall to wall", styles=RA, offcentre=True)
def townhouse(n):
    k, y, e, d = S(n, (3, 4.5, 14.5, 10.5), (4, 5.5, 18.5, 13.5))
    a = 1.5
    pts = [(a, e), (a, y), (a + k, y - k), (a + 2 * k, y), (a + 3 * k, y - k), (a + 4 * k, y), (a + 4 * k, e)]
    return [Part(poly(pts, closed=True, r={0: 0.5, 6: 0.5}), name="houses", fill=True, closed=True, join=("peak0", "peak1", "eave0", "eave1", "wall")), tip((a + k, y - k), "peak0", "houses"), tip((a + 3 * k, y - k), "peak1", "houses"), tip((a, y), "eave0", "houses"), tip((a + 4 * k, y), "eave1", "houses"),
            wire("wall", (a + 2 * k, y), (a + 2 * k, e), inner=True, join=("houses",)), *[wire(f"door{i}", (a + q * k, d), (a + q * k, e - 1), inner=True, acc=True, join=("houses",)) for i, q in enumerate((1, 3))]]


# ---------------------------------------------------------------- at the table, in the house
@glyph("BoardGames", "a game on a board", styles=RA)
def draughts(n):
    k = S(n, 3, 4)
    a = 2
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "board", 0.5), *[sq((a + x * k, a + y * k, a + x * k + k, a + y * k + k), f"p{x}{y}", acc=True) for y in range(4) for x in range(4) if (x + y) % 2 == 0]]


@glyph("SwimmingPool", "a swimming pool", styles=RA)
def pool(n):
    x0, x1, y, w = S(n, (4.5, 9.5, 9.5, (11.5, 14.5)), (5.5, 11.5, 12.5, (15.5, 18.5)))
    r = S(n, 2, 2)
    h = lambda x, name: Part(Path().M(x, y).V(1.5 + r).A(r, x + r, 1.5, sweep=1).H(x + r + 1).s(), name=name, join=("rung0", "rung1"))
    return [h(x0, "rail0"), h(x1, "rail1"), *[wire(f"rung{i}", (x0, q), (x1, q), join=("rail0", "rail1")) for i, q in enumerate(S(n, (5.5, 8.5), (6.5, 10.5)))], *[wire(f"water{i}", (1.5, q), (n - 1.5, q), acc=True) for i, q in enumerate(w)]]


# ---------------------------------------------------------------- arrows, slides, lists
@glyph("ArrowSortDown", "in order, downwards", styles=RA)
def sort_down(n):
    return sort(n, False)


@glyph("ArrowSortUp", "in order, upwards", styles=RA)
def sort_up(n):
    return sort(n, True)


def sort(n, up):
    x, k = S(n, (4.5, 3), (5.5, 4))
    e = n - 1.5
    s = S(n, 5, 6)                                          # the way that is not meant is the shorter one
    return [*arrow([(x, 1.5 + s * up), (x, e)], k, i="0", acc=not up), *arrow([(n - x, e - s * (not up)), (n - x, 1.5)], k, i="1", acc=up)]


@glyph("StreamInputOutput", "a stream comes in and goes out", styles=RFA, mirror=True, offcentre=True)
def in_and_out(n):
    a, b, c, k, m = S(n, (3.5, 6.5, 9.5, 2, 7.5), (5.5, 8.5, 11.5, 3, 9.5))
    e = n - 1.5
    return [*arrow([(1.5, m), (a, m)], k, i="0", acc=True), bx((b, 1.5, c, 2 * m - 1.5), "box", 0.5), *arrow([(c + 3, m), (e, m)], k, i="1", acc=True)]


@glyph("SlideSize", "how large a slide is", styles=RFA)
def slide_size(n):
    y, a, k = S(n, (2.5, 5.5, 3), (3.5, 6.5, 4))
    out = [bx((1.5, y, n - 1.5, n - y), "slide", 1.0)]
    for x, q, d, name in ((a - 1, n - a, 1, "low"), (n - a + 1, a, -1, "high")):
        square = poly([(x - 0.5, q - 0.5), (x + 0.5, q - 0.5), (x + 0.5, q + 0.5), (x - 0.5, q + 0.5)], closed=True)
        out += [Part(poly([(x + d * k, q), (x, q), (x, q - d * k)]), name=name, inner=True, acc=True, join=(name + "tip",)), Part(square, role="solid", name=name + "tip", inner=True, acc=True, join=(name,))]
    return out


@glyph("SlideTransition", "from one slide to the next", styles=RA, mirror=True, offcentre=True)
def transition(n):
    y, a, m, k = S(n, (2.5, 9.5, 7.5, 3), (3.5, 12.5, 9.5, 4))
    e = n - 1.5
    return [Part(poly([(a - 3, 2 * m - y), (1.5, 2 * m - y), (1.5, y), (a - 3, y)], r=1.0), name="old"), Part(poly([(a, y), (e, y), (e, 2 * m - y), (a, 2 * m - y)], r=1.0), name="new"), *arrow([(4.5, m), (e - 2, m)], k, acc=True)]


@glyph("TextListRomanNumeralLowercase", "a list with small Roman numerals", styles=RA, mirror=True, offcentre=True)
def roman(n):
    d, h = S(n, (5, 4), (6, 5))
    x = S(n, 8.5, 9.5)
    e = n - 1.5
    out = []
    for i in range(3):
        y = 1 + i * d
        out.append(wire(f"line{i}", (x, y + 2.5), (e, y + 2.5)))
        for j in range(i + 1):
            out += [sq((1 + 2 * j, y, 2 + 2 * j, y + 1), f"dot{i}{j}", inner=False, acc=True), sq((1 + 2 * j, y + 2, 2 + 2 * j, y + h), f"stem{i}{j}", inner=False, acc=True)]
    return out


@glyph("FlowDot", "from one point to the next", styles=RFA, mirror=True, offcentre=True)
def flow_dot(n):
    r, m = S(n, (2, 7.5), (3, 9.5))
    e = n - 1.5
    return [Part(circle(1.5 + r, m, r), name="start", closed=True, fill=True, join=("way",)), wire("way", (1.5 + 2 * r, m), (e - 4, m), join=("start",)), Part(circle(e - 1, m, 1.5), role="solid", name="end", acc=True)]


# ---------------------------------------------------------------- windows, screens and frames in parts
@glyph("PanelSeparateWindow", "take a panel out into its own window", styles=RFA, mirror=True, offcentre=True)
def own_window(n):
    x, y, c = S(n, (7.5, 7.5, 5.5), (9.5, 9.5, 7.5))
    e = n - 1.5
    return [Part(poly([(c, S(n, 11.5, 14.5)), (1.5, S(n, 11.5, 14.5)), (1.5, 1.5), (e - 1, 1.5), (e - 1, y - 2)], r=1.0), name="window"), bx((x, y, e, e), "panel", 1.0, acc=True, join=("title",)), wire("title", (x, y + 3), (e, y + 3), acc=True, inner=True, join=("panel",), knock_d=poly([(x + 1, y + 3), (e - 1, y + 3)]))]


def dashes(name, x, y0, y1, step, size, **kw):
    out, y = [], y0
    while y + size <= y1 + 0.01:
        out.append(wire(f"{name}{y:g}", (x, y + 0.5), (x, y + size - 0.5), **kw))
        y += step
    return out


@glyph("LayoutColumnOneThirdRightHint", "where a narrow column at the right would stand", styles=RA, mirror=True, offcentre=True)
def right_third(n):
    x = S(n, 10.5, 12.5)
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), *dashes("cut", x, 3, n - 3, S(n, 4, 4), 2, acc=True)]


@glyph("SplitHint", "where a window would be split", styles=RA)
def split_hint(n):
    m = S(n, 7.5, 9.5)
    y = S(n, 2.5, 3.5)
    e = 2 * m - 1.5
    side = lambda x, d, name: Part(poly([(m + d * 2, y), (x, y), (x, 2 * m - y), (m + d * 2, 2 * m - y)], r=1.0), name=name)      # noqa: E731
    return [side(1.5, -1, "left"), side(e, 1, "right"), *dashes("cut", m, y - 0.5, 2 * m - y + 0.5, S(n, 4, 5), 3, acc=True)]


@glyph("TabGroup", "tabs that belong together", styles=RFA, mirror=True, offcentre=True)
def tab_group(n):
    y, w = S(n, (6.5, 4), (7.5, 5))
    e = n - 1.5
    tabs = [Part(poly([(x, y - 2), (x, 1.5), (x + w - 1, 1.5), (x + w - 1, y - 2)], r=1.0), name=f"tab{i}", acc=True) for i, x in enumerate((1.5, 1.5 + w + 1))]
    return [bx((1.5, y, e, e), "page", 1.0), *tabs]


@glyph("GroupFrame", "a frame round a group", styles=RA)
def group_frame(n):
    a, k = 2.5, 1.5
    e = n - a
    at = [(x, y) for x in (a, e) for y in (a, e)]
    names = tuple(f"grip{i}" for i in range(4))
    return [*[wire(f"side{i}", p, q, join=names + ("side0", "side1", "side2", "side3")) for i, (p, q) in enumerate((((a, a), (e, a)), ((e, a), (e, e)), ((e, e), (a, e)), ((a, e), (a, a))))],
            *[sq((x - k, y - k, x + k, y + k), names[i], inner=False, acc=True, join=("side0", "side1", "side2", "side3")) for i, (x, y) in enumerate(at)]]


@glyph("RectangleLandscapeHintCopy", "a copy of a wide frame", styles=RFA, offcentre=True)
def wide_copy(n):
    a, y, h = S(n, (4.5, 6.5, 13.5), (5.5, 7.5, 16.5))
    e = n - 1.5
    return [bx((a, y, e, h), "front", 1.0), Part(poly([(1.5, y - 1), (1.5, y - 3), (3.5, y - 3)], r=1.0), name="corner", acc=True), *[wire(f"top{x}", (x, y - 3), (x + 1, y - 3), acc=True) for x in S(n, (6.5, 10.5), (7.5, 11.5, 15.5))], wire("left", (1.5, y + 2), (1.5, y + 3), acc=True)]


@glyph("DesktopKeyboard", "a screen and its keyboard", styles=RFA)
def with_keys(n):
    b, k, e = S(n, (8.5, 10.5, 14.5), (11.5, 14.5, 18.5))
    return [bx((1.5 + S(n, 1, 1), 1.5, n - 2.5, b), "screen", 1.0), bx((1.5, k, n - 1.5, e), "keys", 1.0, acc=True), wire("space", (n / 2 - S(n, 2.5, 3.5), (k + e) / 2), (n / 2 + S(n, 2.5, 3.5), (k + e) / 2), acc=True, inner=True)]


@glyph("ReadingModeMobile", "read on the phone", styles=RFA)
def read_mobile(n):
    x, ys = S(n, (3.5, (4.5, 6.5, 8.5)), (4.5, (5.5, 8.5, 11.5)))
    return [bx((x, 1.5, n - x, n - 1.5), "phone", 1.0), *[wire(f"line{y}", (x + 2, y), (n - x - 2 - (y == ys[-1]) * S(n, 2, 3), y), inner=True, acc=True) for y in ys], sq((n / 2 - 1, n - S(n, 4, 5), n / 2 + 1, n - S(n, 3, 4)), "home")]


@glyph("PhoneShake", "shake the phone", styles=RFA)
def phone_shake(n):
    x, a, b = S(n, (5.5, 4.5, 6.5), (6.5, 5.5, 7.5))
    out = [bx((x, 1.5, n - x, n - 1.5), "phone", 1.0)]
    for i, (q, y) in enumerate(((x - 2, a), (x - 4, b))):
        out += [wire(f"l{i}", (q, y), (q, n - y), acc=True), wire(f"r{i}", (n - q, y), (n - q, n - y), acc=True)]
    return out


@glyph("HapticWeak", "a light touch that can be felt", styles=RFA)
def haptic(n):
    r, x, y = S(n, (3.5, 1.5, 5.5), (4.5, 1.5, 6.5))
    m = n / 2
    return [Part(circle(m, m, r), name="touch", closed=True, fill=True), wire("left", (x, y), (x, n - y), acc=True), wire("right", (n - x, y), (n - x, n - y), acc=True)]


@glyph("DarkTheme", "dark or light", styles=("regular",))
def dark(n):
    m, r = n / 2, n / 2 - 1.5
    return [Part(circle(m, m, r), name="ring", closed=True, join=("half",)), Part(Path().M(m, m - r).A(r, m, m + r, large=0, sweep=1).Z().s(), role="solid", name="half", join=("ring",))]


@glyph("Highway", "a wide road", styles=RA)
def highway(n):
    m, x = n / 2, S(n, 2.5, 3.5)
    return [wire("left", (x, 1.5), (x, n - 1.5)), wire("right", (n - x, 1.5), (n - x, n - 1.5)), *[sq((m - 1, y, m + 1, z), f"lane{y}", inner=False, acc=True) for y, z in S(n, ((1, 4), (6, 10), (12, 15)), ((1, 5), (8, 12), (15, 19)))]]


# ---------------------------------------------------------------- gestures, sharing, scanning
def tapped(n, up):
    m, c, r, y0, k = S(n, (7.5, 4.5, 3, 9.5, 2), (9.5, 5.5, 4, 11.5, 3))
    e = n - 1.5
    f = (lambda y: y) if not up else (lambda y: n - y)
    return [Part(circle(m, f(c), r), name="ring", closed=True), Part(circle(m, f(c), S(n, 0.5, 1.5)), role="solid", name="tap", inner=True), *arrow([(m, f(y0)), (m, f(e))], k, acc=True)]


@glyph("DoubleTapSwipeDown", "tap twice, then swipe down", styles=RA, offcentre=True)
def tap_down(n):
    return tapped(n, False)


@glyph("DoubleTapSwipeUp", "tap twice, then swipe up", styles=RA, offcentre=True)
def tap_up(n):
    return tapped(n, True)


def screen_with(n, *inside):
    y, f, k = S(n, (11.5, 14.5, 3), (14.5, 18.5, 4))
    return [bx((1.5, 1.5, n - 1.5, y), "screen", 1.0), wire("foot", (n / 2 - k + 0.5, f), (n / 2 + k - 0.5, f)), *inside]


@glyph("ShareScreenStart", "start to show the screen", styles=RFA, offcentre=True)
def share_start(n):
    m, a, b, k = S(n, (7.5, 9.5, 3.5, 3), (9.5, 11.5, 4.5, 3))
    return screen_with(n, *arrow([(m, a), (m, b)], k, acc=True, inner=True))


@glyph("ShareScreenStop", "stop showing the screen", styles=RFA)
def share_stop(n):
    m, y, k = S(n, (8, 6, 2.5), (10, 8, 2.5))
    return screen_with(n, *[wire(f"x{i}", (m - k, y - d * k), (m + k, y + d * k), acc=True, inner=True, join=(f"x{1 - i}",)) for i, d in enumerate((1, -1))])


@glyph("ShareCloseTray", "close the tray", styles=RA)
def close_tray(n):
    t, m, y, k = S(n, (10.5, 8, 5, 3.5), (13.5, 10, 6, 4.5))
    e = n - 1.5
    return [wire("tray", (1.5, t), (1.5, e), (e, e), (e, t), r=1.0), *[wire(f"x{i}", (m - k, y - d * k), (m + k, y + d * k), acc=True, join=(f"x{1 - i}",)) for i, d in enumerate((1, -1))]]


@glyph("PointScan", "scan one point", styles=RA)
def point_scan(n):
    e, k, m, r = n - 1.5, S(n, 3, 4), n / 2, S(n, 2, 3)
    return [*[wire(f"c{i}", (x, a + s * k), (x, a), (x + d * k, a)) for i, (x, a, d, s) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (1.5, e, 1, -1), (e, e, -1, -1)))], Part(circle(m, m, r), role="solid", name="point", acc=True)]


# ---------------------------------------------------------------- larger and smaller, lists
def corner_way(n, right, inwards):
    m, a, k = S(n, (7.5, 9.5, 4), (9.5, 11.5, 5))
    e = n - 1.5
    f = (lambda x: n - x) if right else (lambda x: x)
    pts = [(f(m), m), (f(1.5), 1.5)]
    return [wire("frame", (f(1.5), a), (f(1.5), e), (f(e), e), (f(e), 1.5), (f(a), 1.5), r=1.0), *arrow(pts[::-1] if inwards else pts, k, acc=True)]


@glyph("ExpandUpLeft", "larger, to the upper left", styles=RA)
def expand(n):
    return corner_way(n, False, False)


@glyph("ContractUpRight", "smaller, from the upper right", styles=RA)
def contract(n):
    return corner_way(n, True, True)


@glyph("TextBulletListTree", "a list with steps", styles=RA, mirror=True, offcentre=True)
def tree(n):
    e, s = n - 1.5, S(n, 3, 4)
    return [q for i, y in enumerate(S(n, (1, 5, 9, 13), (1, 6, 12, 17))) for q in (sq((1 + s * (i % 2), y, 3 + s * (i % 2), y + 2), f"dot{i}", inner=False, acc=True), wire(f"line{i}", (4.5 + s * (i % 2) + 1, y + 0.5), (e, y + 0.5)))]


# ---------------------------------------------------------------- text and a picture, another order
def lines_and_square(n, behind):
    e, ys = n - 1.5, S(n, (1.5, 5.5, 8.5, 14.5), (1.5, 6.5, 11.5, 18.5))
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    y0, y1 = S(n, (4.5, 11.5), (5.5, 14.5))
    out = [bx((a, y0, b, y1), "picture", 0.5, acc=True, join=() if behind else ("in0", "in1"))]
    out += [wire(f"line{y}", (1.5, y), (e, y)) for y in (ys[0], ys[-1])]
    for i, y in enumerate(S(n, (6.5, 9.5), (7.5, 12.5))):
        if behind:
            out += [wire(f"l{i}", (1.5, y), (a - 2, y)), wire(f"r{i}", (b + 2, y), (e, y))]
        else:
            out.append(wire(f"in{i}", (1.5, y), (e, y), join=("picture",)))
    return out


@glyph("TextPositionBehind", "the text goes on behind a picture", styles=RA)
def text_behind(n):
    return lines_and_square(n, True)


@glyph("TextPositionThrough", "the text goes on through a picture", styles=RA)
def text_through(n):
    return lines_and_square(n, False)


def reorder(n, turned):
    e, x, c, k = S(n, (14.5, 7.5, 12.5, 2), (18.5, 10.5, 15.5, 3))
    f = (lambda p: (p[1], p[0])) if turned else (lambda p: p)
    rows = S(n, (2.5, 6.5, 9.5, 13.5), (2.5, 7.5, 12.5, 17.5))
    return [*[wire(f"row{i}", f((1.5, y)), f((x, y))) for i, y in enumerate(rows)], *arrow([f((c, 1.5)), f((c, e))], k, True, acc=True)]


@glyph("ReOrder", "change the order of the rows", styles=RA, mirror=True)
def reorder_rows(n):
    return reorder(n, False)


@glyph("ReOrderVertical", "change the order of the columns", styles=RA)
def reorder_columns(n):
    return reorder(n, True)


@glyph("ShareUp", "send it up and out", styles=RA)
def share_up(n):
    m, a, x, y, k = S(n, (7.5, 9.5, 2.5, 6.5, 3), (9.5, 12.5, 3.5, 8.5, 4))
    e = n - 1.5
    return [wire("tray", (m - 3, y), (x, y), (x, e), (2 * m - x, e), (2 * m - x, y), (m + 3, y), r=1.0), *arrow([(m, a), (m, 1.5)], k, acc=True)]
