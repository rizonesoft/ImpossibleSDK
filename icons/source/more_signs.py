"""The second part of the set: tools and things as marks for the lower right corner, and the symbols that carry them, the thirty-sixth batch."""
from core import Part, Path, arc, circle, poly
from glyphs2 import S
from more import GROUNDS, KINDS2, glyph, ground, with_mark
from more_marks import block, box, line, mark_kind

RFA, RA = ("regular", "filled", "accent"), ("regular", "accent")


@mark_kind("rosette", "Ribbon", "{} with an award")
def _(n, b):
    w, h = S(n, (5, 9), (7, 11))
    c, y = b - w / 2, b - h + w
    return [line(circle(c, y - w / 2, w / 2 - 0.5), "award", "tail0", "tail1", closed=True), *[line(poly([(p, y - 0.5), (p, b - 0.5)]), f"tail{i}", "award") for i, p in enumerate((c - 1, c + 1))]]


@mark_kind("flask", "Beaker", "an experiment with {}")
def _(n, b):
    w, h, k = S(n, (8, 8, 2), (10, 10, 3))
    c, t, x0, x1, y = b - w / 2, b - h + 0.5, b - w + 0.5, b - 0.5, b - 2.5
    return [line(poly([(c - 1.5, t), (c - 1.5, y - k), (x0, y), (x0, b - 0.5), (x1, b - 0.5), (x1, y), (c + 1.5, y - k), (c + 1.5, t)]), "flask", "lip"), line(poly([(c - 2.5, t), (c + 2.5, t)]), "lip", "flask")]


@mark_kind("sums", "Calculator", "{} and what it comes to")
def _(n, b):
    w, h = S(n, (7, 9), (8, 11))
    x, y = b - w, b - h
    dots = [(x + 2 + 2 * i, y + S(n, 5, 6) + 2 * j) for i in range(2) for j in range(S(n, 1, 2))]
    return [line(box(x + 0.5, y + 0.5, b - 0.5, b - 0.5, 0.5), "case", closed=True), block(box(x + 2, y + 2, b - 2, y + S(n, 3, 4)), "display"), *[block(box(p, q, p + 1, q + 1), f"key{i}") for i, (p, q) in enumerate(dots)]]


@mark_kind("rubber", "Eraser", "rub out {}")
def _(n, b):
    """At 45 degrees, its worn half solid."""
    k, w = S(n, (4, 3), (6, 4))
    x, y = b - 0.5 - k - w, b - 0.5
    pts = [(x, y - w), (x + k, y - w - k), (x + k + w, y - k), (x + w, y)]
    mid = [((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2), ((pts[2][0] + pts[3][0]) / 2, (pts[2][1] + pts[3][1]) / 2)]
    return [line(poly(pts, closed=True), "rubber", "worn", closed=True), block(poly([pts[0], mid[0], mid[1], pts[3]], closed=True), "worn", "rubber")]


@mark_kind("toggle", "Switch", "turn {} on or off")
def _(n, b):
    w, h, r = S(n, (9, 5, 1), (12, 7, 2))
    return [block(box(b - w, b - h, b, b, h / 2), "cut round"), block(box(b - h + 1, b - h + 1, b - 1, b - 1, r), "knob", hole=True)]


@mark_kind("mic", "Microphone", "speak to {}")
def _(n, b):
    w, h, k = S(n, (7, 9, 2), (7, 11, 2))
    c, x = b - w / 2, b - w + 0.5
    return [block(box(c - 1.5, b - h, c + 1.5, b - S(n, 4, 5), 1.5), "capsule"), line(poly([(x, b - S(n, 5.5, 6.5)), (x, b - S(n, 4.5, 5.5)), (x + k, b - S(n, 2.5, 3.5)), (b - 0.5 - k, b - S(n, 2.5, 3.5)), (b - 0.5, b - S(n, 4.5, 5.5)), (b - 0.5, b - S(n, 5.5, 6.5))]), "cup", "stem"),
            line(poly([(c, b - S(n, 2.5, 3.5)), (c, b - 0.5)]), "stem", "cup")]


@mark_kind("horn", "Speaker", "the sound of {}")
def _(n, b):
    k, m = S(n, (3, b - 4.5), (4, b - 5.5))
    x = b - S(n, 8, 10)
    s = S(n, 1.5, 2.5)
    return [block(poly([(x, m - s), (x + 2, m - s), (x + 2 + k - 1, m - s - k + 1), (x + 2 + k - 1, m + s + k - 1), (x + 2, m + s), (x, m + s)], closed=True), "horn"),
            line(Path().M(x + k + 3.5, m - S(n, 2, 3)).A(S(n, 2.5, 4), x + k + 3.5, m + S(n, 2, 3)), "wave")]


@mark_kind("cloudlet", "Cloud", "{} in the cloud")
def _(n, b):
    w, h, r, q = S(n, (9, 6, 1.5, 2.5), (11, 8, 2, 3.5))
    x = b - w
    return [block(Path().M(x + r, b).A(r, x + r, b - 2 * r).H(x + r + 0.5).A(q, x + r + 0.5 + 2 * q, b - 2 * r).H(b - r).A(r, b - r, b).Z(), "cut round")]


def turned_round(n, b, left):
    """Three quarters of a ring that end in a short level run with an open head."""
    r, k, d = S(n, 3, 4), 2, -1 if left else 1
    m = b - 0.5 - r
    y, tip = m - r, m + d * S(n, 2, 3)
    return [line(arc(m, m, r, *((-90, 180) if left else (0, 270))), "round", "run", "head"), line(poly([(m, y), (tip, y)]), "run", "round", "head"),
            line(poly([(tip - d * k, y - k), (tip, y), (tip - d * k, y + k)], r=0), "head", "run", "round")]


mark_kind("again", "ArrowClockwise", "{}, once more")(lambda n, b: turned_round(n, b, False))
mark_kind("undo", "ArrowCounterclockwise", "{}, as it was")(lambda n, b: turned_round(n, b, True))


@mark_kind("window", "Window", "{} in a window")
def _(n, b):
    w, h = S(n, (9, 7), (11, 9))
    return [line(box(b - w + 0.5, b - h + 0.5, b - 0.5, b - 0.5, 0.5), "window", "title", closed=True), block(box(b - w + 1, b - h + 1, b - 1, b - h + S(n, 2, 3)), "title", "window")]


# ---------------------------------------------------------------- the symbols that carry them
GROUND = {head: (base, say) for head, base, say in (
    ("Document", "Document", "a document"), ("DocumentOnePage", "PagePlain", "one page"), ("DocumentQueue", "DocumentQueue", "waiting pages"), ("Person", "Contact", "a person"),
    ("ContactCard", "ContactInfo", "a contact"), ("Cloud", "Cloud", "the cloud"), ("Table", "Table", "a table"), ("Money", "Money", "money"), ("Video", "Video", "a video"),
    ("Slide", "SlideText", "a slide"), ("Square", "Square", "a square"), ("Circle", "CircleRing", "a circle"), ("Database", "Database", "a database"),
    ("Book", "Dictionary", "a book"), ("Tablet", "Tablet", "a tablet"), ("Building", "Building", "a building"),
    ("Calculator", "Calculator", "the calculator"), ("Calendar", "Calendar", "the calendar"), ("Image", "Picture", "a picture"),
    ("TextColumnOneWide", "TextColumnOneWide", "one wide column"))}
SAYS = dict(KINDS2.values())
GROUNDS["Document/rosette"] = lambda n: [p for p in ground("Document", n) if p.name != "fold"]        # the award leaves no more than a splinter of the fold
for _tail, _kind, _text, _heads in (
        ("Ribbon", "rosette", "", "Document Person ContactCard"), ("Beaker", "flask", "", "Cloud DocumentOnePage"), ("Calculator", "sums", "", "Money"),
        ("Eraser", "rubber", "", "Slide Square Circle"), ("Switch", "toggle", "", "Table Database Video"), ("Microphone", "mic", "", "Slide"),
        ("Speaker", "horn", "", "Tablet"), ("Window", "window", "", "Database"), ("Cloud", "cloudlet", "", "Building"), ("ArrowClockwise", "again", "", "Book Calculator"),
        ("ArrowCounterclockwise", "undo", "", "Calendar Image"), ("Coins", "money", "{} about money", "Book"), ("Recording", "record", "record {}", "Video"), ("Add", "plus", "add to {}", "DocumentQueue"),
        ("Lightning", "bolt", "{}, made at once", "TextColumnOneWide"), ("Group", "person", "{} of a group", "ContactCard")):
    for _head in _heads.split():
        _base, _say = GROUND[_head]
        glyph(_head + _tail, (_text or SAYS[_kind]).format(_say), styles=RFA if _head != "Circle" else RA, offcentre=True)(with_mark(_base, _kind))
