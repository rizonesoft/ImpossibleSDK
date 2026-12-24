"""The second part of the set: more marks on symbols, dashes, columns and boxes of a diagram, the thirty-fifth batch."""
from core import Part, arc, circle, poly
from glyphs2 import S, bx, sq
from more import GROUNDS, glyph, ground, raw, with_mark
from more_arrows import RA, RFA, arrow
from more_hints import dashed_ring, one_play
from more_inside import inside
from more_nodes import wire

GROUNDS["Save/picture"] = lambda n: [p for p in raw("Save", n) if p.name != "label"]
GROUNDS["Archive/left"] = lambda n: [p for p in ground("Archive", n) if p.name != "handle"]


# ---------------------------------------------------------------- a mark at the corner, where the name does not follow the symbol's own
for _name, _base, _kind, _say in (
        ("SaveImage", "Save", "picture", "save a picture"), ("StarLineHorizontal3", "LineHorizontal3", "star", "lines, marked"), ("EditLineHorizontal3", "LineHorizontal3", "pencil", "change lines"),
        ("ClockArrowDownload", "Clock", "down", "fetch it later"), ("DrawerArrowDownload", "Drawer", "down", "fetch into the drawer"),
        ("CubeQuick", "Cube", "bolt", "a cube, made at once"), ("ContactCardLink", "ContactInfo", "link", "a link to a contact"), ("ImageArrowBack", "Picture", "left", "back to the picture"),
        ("SlideTextCall", "SlideText", "handset", "a slide in a call"),
        ("ReceiptSparkles", "Receipt", "sparkle", "a receipt, read by an assistant"),
        ("AppRecent", "AllApps", "clock", "programs used last"), ("ArchiveArrowBack", "Archive", "left", "back from the archive"), ("DeleteArrowBack", "Delete", "left", "back from the bin"), ("PhoneScreenTime", "CellPhone", "clock", "time at the phone"),
        ("ProhibitedNote", "QuickNote", "ban", "no notes"), ("EditArrowBack", "Edit", "left", "back to the change"),
        ("BatteryCheckmark", "Battery0", "check", "the battery is well"), ("BatteryWarning", "Battery0", "warn", "the battery needs attention"), ("ColumnEdit", "TextColumnTwo", "pencil", "change the columns")):
    glyph(_name, _say, styles=RA if _name in ("StarLineHorizontal3", "BatteryCheckmark", "BatteryWarning") else RFA, offcentre=True, mirror=_kind == "left")(with_mark(_base, _kind))


# ---------------------------------------------------------------- half there
@glyph("CircleHintHalfVertical", "a circle, half of it there", styles=("regular",))
def half(n):
    c, r = n / 2, n / 2 - 1.5
    return [Part(arc(c, c, r, 90, 270), name="half"), *[p for p in dashed_ring(n) if p.name in ("way45", "way315", "axis0")]]


glyph("PlayCircleHintHalf", "play what is half there", styles=RA)(lambda n: [*half(n), *inside(one_play(n), n / 2 + 1, n / 2)])


@glyph("CircleMultipleConcentricDashes", "a circle in a ring of dashes", styles=RFA)
def concentric(n):
    return [*dashed_ring(n), Part(circle(n / 2, n / 2, S(n, 2.5, 4.5)), name="ring", fill=True, closed=True, acc=True)]


@glyph("StatusRing", "a ring that says how it is", styles=RFA)
def status(n):
    c = n / 2
    return [Part(circle(c, c, c - 1.5), name="outer"), Part(circle(c, c, S(n, 3.5, 5.5)), name="ring", fill=True, closed=True, acc=True)]


# ---------------------------------------------------------------- branches
def branch(n, *more):
    r, a, y, z = S(n, (2, 3.5, 3.5, 12.5), (2, 3.5, 3.5, 16.5))
    b = n - 3.5
    return [Part(circle(a, y, r), name="top", fill=True, closed=True, join=("stem",)), Part(circle(a, z, r), name="foot", fill=True, closed=True, join=("stem",)), wire("stem", (a, y + r), (a, z - r), join=("top", "foot")),
            Part(circle(b, z, r), name="other", fill=True, closed=True), *more]


@glyph("BranchRequestClosed", "the branch was not taken in", styles=RFA, offcentre=True, mirror=True)
def closed(n):
    b, z, k = n - 3.5, S(n, 12.5, 16.5), 2
    return branch(n, wire("line", (b, S(n, 7.5, 8.5)), (b, z - 3)), wire("rise", (b - k, 3.5 + k), (b + k, 3.5 - k), acc=True, join=("fall",)), wire("fall", (b - k, 3.5 - k), (b + k, 3.5 + k), acc=True, join=("rise",)))


@glyph("BranchRequestDraft", "a branch to be brought in, not ready yet", styles=RFA, offcentre=True, mirror=True)
def draft(n):
    b = n - 3.5
    return branch(n, *[sq((b - 0.5, y, b + 0.5, y + 2), f"dot{y}", inner=False, acc=True) for y in S(n, (2, 6), (2, 6, 10))])


# ---------------------------------------------------------------- boxes of a diagram
@glyph("Class", "a class in a diagram", styles=RFA)
def klass(n):
    e, y, z = n - 1.5, S(n, 5.5, 6.5), S(n, 9.5, 12.5)
    return [bx((1.5, 1.5, e, e), "box", 1.0, join=("rule0", "rule1")), *[sq((2, v - 0.5, n - 2, v + 0.5), f"rule{i}", inner=True, acc=True, join=("box",)) for i, v in enumerate((y, z))]]


@glyph("Connector", "two things and the way between them", styles=RFA, offcentre=True, mirror=True)
def connector(n):
    k, m, e = S(n, 4, 5), n // 2 + 0.5, n - 1.5
    return [bx((1.5, 1.5, 1.5 + k, 1.5 + k), "one", 0.5), bx((e - k, e - k, e, e), "other", 0.5), wire("way", (3.5 + k, 1.5 + k / 2 - S(n, 0, 0.5)), (e - k / 2 + S(n, 0, 0.5), 1.5 + k / 2 - S(n, 0, 0.5)), (e - k / 2 + S(n, 0, 0.5), e - k - 2), acc=True)]


@glyph("Stream", "things that flow by", styles=RA, offcentre=True, mirror=True)
def stream(n):
    """Each with the way it has come behind it."""
    out = []
    for i, (y, a, w) in enumerate(S(n, ((3.5, 13.5, 7), (8.5, 9.5, 5), (12.5, 12.5, 8)), ((4.5, 17.5, 10), (10.5, 12.5, 7), (15.5, 15.5, 11)))):
        out += [wire(f"trail{i}", (a - 3 - w, y), (a - 3, y)), sq((a - 1.5, y - 1.5, a + 1.5, y + 1.5), f"drop{i}", inner=False, acc=True)]
    return out


@glyph("Prompt", "where a command is typed", styles=RFA, mirror=True)
def prompt(n):
    e, k, y = n - 1.5, S(n, 2, 3), S(n, 5.5, 6.5)
    return [bx((1.5, S(n, 2.5, 2.5), e, n - 2.5), "frame", 1.0), wire("chevron", (4.5, y), (4.5 + k, y + k), (4.5, y + 2 * k), inner=True, acc=True), wire("line", (S(n, 8.5, 10.5), y + 2 * k), (e - 3, y + 2 * k), inner=True)]


# ---------------------------------------------------------------- pictures
@glyph("ImageShadow", "a picture and its shadow", styles=RFA, offcentre=True)
def shadow(n):
    e, k = n - 1.5, n - 5.5
    return [bx((1.5, 1.5, k + 1, k + 1), "frame", 1.0), wire("shade", (e, 4.5), (e, e), (4.5, e), r=1.0, acc=True), wire("hills", *S(n, ((3.5, 8.5), (6.5, 5.5), (9.5, 8.5)), ((4.5, 11.5), (8.5, 7.5), (12.5, 11.5))), inner=True), sq(S(n, (8, 3, 10, 5), (11, 4, 13, 6)), "sun")]


@glyph("ImageReflection", "a picture and what the water shows of it", styles=RFA)
def reflection(n):
    e, y, w, z = n - 1.5, *S(n, (6.5, 8.5, 10.5), (8.5, 10.5, 12.5))
    return [bx((3.5, 1.5, n - 3.5, y), "frame", 1.0), wire("water", (1.5, w), (e, w)), Part(poly([(3.5, z), (3.5, e), (n - 3.5, e), (n - 3.5, z)], r=1.0), name="below", acc=True)]




def resized(n, *content):
    """The thing at the lower left, and the way it grows."""
    y, x = S(n, 6.5, 8.5), S(n, 9.5, 11.5)
    a = S(n, 11.5, 13.5)
    return [bx((1.5, y, x, n - 1.5), "frame", 1.0), *content, *arrow([(a, n - a), (n - 1.5, 1.5)], S(n, 2, 3), acc=True)]


# ---------------------------------------------------------------- lines and lists
@glyph("CheckmarkTextBullet", "a list of what is done", styles=RA, offcentre=True, mirror=True)
def done(n):
    out, e = [], n - 1.5
    for i, y in enumerate(S(n, (4.5, 11.5), (5.5, 14.5))):
        k = S(n, 3, 4)
        out += [wire(f"tick{i}", (1.5, y), (1.5 + k - 2, y + k - 2), (1.5 + k + 1, y + k - 5), acc=True), wire(f"line{i}", (S(n, 8.5, 9.5), y), (e, y))]
    return out


@glyph("AppsBulletList", "programs, one below the other", styles=RFA, offcentre=True, mirror=True)
def programs(n):
    k, e = S(n, 4, 5), n - 1.5
    out = []
    for i, y in enumerate(S(n, (2.5, 9.5), (2.5, 12.5))):
        out += [bx((1.5, y, 1.5 + k, y + k), f"app{i}", 0.5, acc=True), wire(f"line{i}", (k + 4.5, y + S(n, 0, 1)), (e, y + S(n, 0, 1))), wire(f"less{i}", (k + 4.5, y + S(n, 3, 4)), (e - S(n, 2, 3), y + S(n, 3, 4)))]
    return out


@glyph("ArrowWrap", "on to the next line", styles=("regular",), offcentre=True, mirror=True)
def wrap(n):
    e, y, z = n - 1.5, S(n, 3.5, 4.5), S(n, 10.5, 13.5)
    return arrow([(1.5, y), (e, y), (e, z), (S(n, 4.5, 5.5), z)], S(n, 3, 4), r=1.0)


@glyph("Predictions", "how it went, and how it may go on", styles=RA, offcentre=True, mirror=True)
def predictions(n):
    pts, dots = S(n, ([(1.5, 11.5), (3.5, 9.5), (5.5, 11.5)], ((7, 9), (10, 6), (13, 3))), ([(1.5, 14.5), (4.5, 11.5), (7.5, 14.5)], ((9, 12), (13, 8), (17, 4))))
    return [wire("known", *pts), *[sq((x, y, x + 2, y + 2), f"dot{x}", inner=False, acc=True) for x, y in dots]]


# ---------------------------------------------------------------- pages
def paper(n, *parts):
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "page", 1.0), *parts]


@glyph("DocumentEndnote", "a note at the end of a page", styles=RFA)
def endnote(n):
    a, e = S(n, (5.5, 10.5), (6.5, 13.5))
    ys, z = S(n, ((4.5,), 9.5), ((5.5, 8.5), 12.5))
    return paper(n, *[wire(f"line{i}", (a, y), (e, y), inner=True) for i, y in enumerate(ys)], sq((a - 0.5, z - 0.5, a + 1.5, z + 1.5), "sign", acc=True), wire("note", (a + 3, z + 0.5 - S(n, 0.5, 0.5) + S(n, 0, 0)), (e, z), inner=True, acc=True))


@glyph("DocumentQueue", "pages that wait their turn", styles=RFA, offcentre=True, mirror=True)
def queue(n):
    x = 5.5
    e = n - 1.5
    return [bx((x + 1, 1.5, e, e), "page", 1.0), wire("second", (x - 2, 3.5), (x - 2, n - 3.5), acc=True), wire("third", (x - 4, 5.5), (x - 4, n - 5.5), acc=True)]


# ---------------------------------------------------------------- things that are made larger
def rules(n):
    a, y, x, z = S(n, (5.5, 6.5, 9.5, 10.5), (6.5, 8.5, 11.5, 13.5))
    return wire("rule", (1.5, z), (x, z), inner=True, join=("frame", "post")), wire("post", (a, y), (a, n - 1.5), inner=True, join=("frame", "rule"))


glyph("ResizeImage", "make a picture larger", styles=RFA, offcentre=True, mirror=True)(lambda n: resized(n, wire("hill", *S(n, ((3.5, 11.5), (5.5, 9.5), (7.5, 11.5)), ((3.5, 15.5), (6.5, 12.5), (9.5, 15.5))), inner=True)))
glyph("ResizeTable", "make a table larger", styles=RFA, offcentre=True, mirror=True)(lambda n: resized(n, *rules(n)))
glyph("ResizeVideo", "make a video larger", styles=RFA, offcentre=True, mirror=True)(lambda n: resized(n, Part(poly(S(n, [(4, 8), (6.5, 10.5), (4, 13)], [(5, 10), (8.5, 13.5), (5, 17)]), closed=True), role="solid", name="play", inner=True)))
