"""The second part of the set: what is off, turned text, flows into more than one frame, compasses and layouts, the thirty-seventh batch."""
import math

from core import Part, arc, circle, poly
from glyphs2 import S, bx, sq
from more import glyph, ground, with_mark
from more_arrows import RA, RFA, arrow
from more_inside import inside, text, tick
from more_nodes import wire
from more_struck import off

# ---------------------------------------------------------------- struck through
for _name, _base, _say in (("PollOff", "Poll", "the poll: off"), ("WhiteboardOff", "ProjectionScreen", "the board: off"), ("ImageOff", "Picture", "pictures: off"),
                           ("SlideHide", "SlideText", "hide a slide")):
    glyph(_name, _say, styles=RFA if _name == "SlideHide" else RA, offcentre=True)(off(_base))

glyph("CloudBidirectional", "to the cloud and back", styles=RFA, offcentre=True)(with_mark("Cloud", "swap"))


# ---------------------------------------------------------------- turned text
@glyph("TextDirectionRotate270Right", "text that is read upwards, its lines one after the other to the right", styles=RA, offcentre=True)
def turned_left(n):
    e, x, m, d = n - 1.5, 1.5, S(n, 5.5, 6.5), S(n, 4, 5)
    y = S(n, 12.5, 16.5)
    return [wire("bar", (x, m - d), (x, m + d), join=("stem",)), wire("stem", (x, m), (S(n, 9.5, 11.5), m), join=("bar",)), *arrow([(x, y), (e, y)], 2, acc=True)]


def slanted(n, up):
    """A capital T at 45 degrees, and the way that its line runs."""
    f = (lambda p: (p[0], n - p[1])) if up else (lambda p: p)
    bar, stem = S(n, (((3.5, 1.5), (11.5, 9.5)), ((7.5, 5.5), (3.5, 9.5))), (((3.5, 1.5), (13.5, 11.5)), ((8.5, 6.5), (3.5, 11.5))))
    q = S(n, ((6.5, 10.5), (10.5, 14.5)), ((8.5, 12.5), (14.5, 18.5)))
    return [wire("bar", *map(f, bar), join=("stem",)), wire("stem", *map(f, stem), join=("bar",)), *arrow([f(q[0]), f(q[1])], S(n, 2, 3), acc=True)]


glyph("TextDirectionRotate45Right", "text that falls to the right", styles=RA, offcentre=True)(lambda n: slanted(n, False))
glyph("TextDirectionRotate315Right", "text that rises to the right", styles=RA, offcentre=True)(lambda n: slanted(n, True))


@glyph("TextColumnWide", "two wide columns", styles=RA)
def wide(n):
    ys, e, m = S(n, (3.5, 6.5, 9.5, 12.5), (3.5, 7.5, 12.5, 16.5)), n - 1.5, n / 2
    return [*[wire(f"line{i}{j}", (a, y), (b, y)) for i, y in enumerate(ys) for j, (a, b) in enumerate(((1.5, m - 2.5), (m + 2.5, e)))],
            *[sq((m - 1, y, m + 1, y + 2), f"dot{i}", acc=True, inner=False) for i, y in enumerate(S(n, (3, 11), (3, 15)))]]


# ---------------------------------------------------------------- in a calendar
@glyph("CalendarWeekStart", "the day on which the week starts", styles=RFA, offcentre=True, mirror=True)
def week_start(n):
    y, e = 5.5, n - 1.5
    a, b = S(n, (7, 13), (8, 16))
    return [bx((1.5, 1.5, e, e), "case", 1.0, join=("rule",)), wire("rule", (1.5, y), (e, y), inner=True, join=("case",)), sq((S(n, 4, 5), a, S(n, 6, 7), b), "first", acc=True), *[sq((x, v, x + 2, v + 2), f"d{x}{v}") for x in S(n, (7, 10), (9, 13)) for v in (a, b - 2)]]


@glyph("CalendarToDo", "a day with something to do", styles=RFA)
def to_do(n):
    y, e = 5.5, n - 1.5
    return [bx((1.5, 1.5, e, e), "case", 1.0, join=("rule",)), wire("rule", (1.5, y), (e, y), inner=True, join=("case",)), *inside(tick(n), n / 2, S(n, 10.5, 12.5))]


# ---------------------------------------------------------------- a star, before and after
def small_star(x, y, r):
    pts = [(x + q * math.sin(k * math.pi / 5), y + 0.35 - q * math.cos(k * math.pi / 5)) for k in range(10) for q in [r * (1 if k % 2 == 0 else 0.45)]]
    return Part(poly(pts, closed=True), role="solid", name="star")


@glyph("StarArrowRightStart", "on from the favourite", styles=RA, mirror=True)
def from_star(n):
    m, e, r = S(n, 7.5, 9.5), n - 1.5, S(n, 3.5, 4.5)
    return [small_star(1 + r, m, r), *arrow([(2 * r + 2.5, m), (e, m)], S(n, 3, 4), acc=True)]


@glyph("StarArrowRightEnd", "on to the favourite", styles=RA, mirror=True)
def to_star(n):
    m, r = S(n, 7.5, 9.5), S(n, 3.5, 4.5)
    return [small_star(n - 1 - r, m, r), *arrow([(1.5, m), (n - 2.5 - 2 * r, m)], S(n, 3, 4), acc=True)]


# ---------------------------------------------------------------- flows into more than one frame
def frames(n, x):
    """Two frames, the second behind the first."""
    e = n - 1.5
    return [bx((x, S(n, 7.5, 9.5), e - 3, e), "front", 0.5), wire("back", (x + 3, S(n, 4.5, 6.5)), (e, S(n, 4.5, 6.5)), (e, e - 3), r=0.5)]


@glyph("ArrowFlowSquareMultiple", "on to more than one", styles=RFA, offcentre=True, mirror=True)
def flow_more(n):
    a, m = S(n, (7.5, 10.5), (9.5, 13.5))
    return [*frames(n, a), *arrow([(1.5, m), (a - 2, m)], 2, acc=True)]


@glyph("ArrowFlowUpRightRectangleMultiple", "up and on to more than one", styles=RFA, offcentre=True, mirror=True)
def flow_up_more(n):
    a, y, z = S(n, (7.5, 7.5, 10.5), (9.5, 9.5, 13.5))
    e = n - 1.5
    return [wire("back", (a + 3, 1.5), (e, 1.5), (e, z - 3), r=0.5), bx((a, 4.5, e - 3, z), "front", 0.5), *arrow([(S(n, 1.5, 2.5), e), (S(n, 1.5, 2.5), y), (a - 2, y)], 2, r=1.0, acc=True)]


# ---------------------------------------------------------------- charts and nodes
@glyph("FlowchartCircle", "steps, one after two", styles=RFA, offcentre=True)
def steps(n):
    r, a, y, z, c, b = 2, 3.5, 3.5, n - 3.5, S(n, 7.5, 9.5), S(n, 11.5, 15.5)
    v = 7.5
    return [Part(circle(a, z, r), name="left", fill=True, closed=True, join=("arms",)), Part(circle(b, z, r), name="right", fill=True, closed=True, join=("arms",)), Part(circle(c, y, r), name="top", fill=True, closed=True, acc=True),
            wire("arms", (a, z - r), (a, v), (b, v), (b, z - r), r=1.0, join=("left", "right"))]


@glyph("CubeTree", "how the things hang together", styles=RFA, offcentre=True)
def tree(n):
    k, e, m, b = S(n, (4, 14.5, 7.5, 11.5), (4, 18.5, 9.5, 15.5))
    return [bx((m - 2, 1.5, m + 2, 5.5), "root", 0.5, acc=True, join=("stem",)), wire("stem", (m, 6.5), (m, m), join=("root", "arms")),
            wire("arms", (3.5, e - k), (3.5, m), (b, m), (b, e - k), r=1.0, join=("stem", "left", "right")), bx((1.5, e - k, 5.5, e), "left", 0.5, join=("arms",)), bx((b - 2, e - k, b + 2, e), "right", 0.5, join=("arms",))]


# ---------------------------------------------------------------- compasses and a target
def compass(n):
    c, r, k, d = n / 2, n / 2 - 1.5, S(n, 4, 5.5), S(n, 1, 1.5)
    needle = [(c, c - k), (c + k - 1, c + k - d), (c, c + 1), (c - k + 1, c + k - d)]
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True), Part(poly(needle, closed=True), role="solid", name="needle", inner=True, acc=True)]


glyph("CompassTrueNorth", "to the north", styles=RFA)(compass)


@glyph("TargetArrow", "right on target", styles=RA, offcentre=True, mirror=True)
def on_target(n):
    c, r, q = S(n, (7.5, 6, 3), (9.5, 8, 4))
    return [Part(arc(c, c, r, 0, 270), name="outer"), Part(arc(c, c, q, 45, 225), name="inner"), *arrow([(n - 2.5, 1.5), (c, c)], S(n, 2, 3), acc=True)]


# ---------------------------------------------------------------- a square, a selection, a layout
@glyph("GroupReturn", "back into the group", styles=RFA, mirror=True)
def back_in(n):
    a, b, y, z, k = S(n, (4.5, 11.5, 5.5, 9.5, 2), (4.5, 15.5, 6.5, 12.5, 3))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "square", 1.0), *[_in(p) for p in arrow([(b, y), (b, z), (a, z)], k, r=1.0, acc=True)]]


def _in(p):
    p.inner = True
    return p


@glyph("CopySelect", "copy what is chosen", styles=RFA, offcentre=True)
def copy_select(n):
    e, k = n - 1.5, S(n, 6.5, 8.5)
    f = S(n, 10.5, 12.5)
    return [bx((k, k, e, e), "front", 1.0, acc=True), Part(poly([(1.5, 3.5), (1.5, 1.5), (3.5, 1.5)], r=0.5), name="corner0"), Part(poly([(f - 2, 1.5), (f, 1.5), (f, k - 2)], r=0.5), name="corner1"),
            Part(poly([(1.5, f - 2), (1.5, f), (k - 2, f)], r=0.5), name="corner2"), wire("top", (S(n, 5.5, 6.5), 1.5), (S(n, 6.5, 7.5), 1.5)), wire("side", (1.5, S(n, 5.5, 6.5)), (1.5, S(n, 6.5, 7.5)))]


@glyph("DocumentTheme", "the colours of a document", styles=RFA)
def theme(n):
    y = S(n, 10, 13)
    xs = S(n, (4, 7, 10), (5, 9, 13))
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (2.5, 1.5, 17.5, 18.5)), "page", 1.0), *[wire(f"line{i}", (S(n, 4.5, 5.5), v), (n - S(n, 4.5, 5.5), v), inner=True) for i, v in enumerate(S(n, (4.5, 7.5), (5.5, 9.5)))],
            *[sq((x, y, x + 2, y + 2), f"colour{i}", acc=True) for i, x in enumerate(xs)]]


# ---------------------------------------------------------------- code, and a clock of half an hour
@glyph("CodeText", "code with a word about it", styles=RA, offcentre=True)
def code_text(n):
    k, y = S(n, 3, 4), S(n, 4.5, 5.5)
    e = n - 1.5
    return [wire("open", (1.5 + k, y - k), (1.5, y), (1.5 + k, y + k), acc=True), wire("close", (e - k, y - k), (e, y), (e - k, y + k), acc=True), wire("line0", (1.5, S(n, 10.5, 13.5)), (e, S(n, 10.5, 13.5))), wire("line1", (1.5, S(n, 13.5, 17.5)), (S(n, 9.5, 12.5), S(n, 13.5, 17.5)))]


@glyph("BracesVariable", "a value with a name, in braces", styles=RA)
def variable(n):
    c, k = n / 2, S(n, 1.5, 2.5)
    return [*ground("Braces", n), wire("rise", (c - k, c + k), (c + k, c - k), acc=True, join=("fall",)), wire("fall", (c - k, c - k), (c + k, c + k), acc=True, join=("rise",))]


@glyph("Gather", "everything to one place", styles=RA)
def gather(n):
    e, k, c = n - 1.5, S(n, 2, 3), n / 2
    out = []
    for i, (x, y, dx, dy) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (e, e, -1, -1), (1.5, e, 1, -1))):
        q = S(n, 3, 4)
        out += arrow([(x, y), (x + dx * q, y + dy * q)], k, i=str(i))
    return [*out, sq((c - 1, c - 1, c + 1, c + 1), "place", inner=False, acc=True)]


glyph("Shifts30Minutes", "a shift of half an hour", styles=RFA)(lambda n: [bx((1.5, 1.5, n - 1.5, n - 1.5), "square", 1.0), *inside(text("30", 6, 8, (3, 3), (4, 4))(n), n / 2, n / 2)])


@glyph("ClipboardTaskList", "tasks on the clipboard", styles=RFA)
def tasks(n):
    a, b = S(n, (4, 11.5), (5, 14.5))
    return [*ground("Clipboard", n), *[q for i, y in enumerate(S(n, (7, 11), (8, 13))) for q in (sq((a, y, a + 2, y + 2), f"box{i}", acc=True), wire(f"line{i}", (a + 4.5, y + 0.5), (b, y + 0.5), inner=True))]]
