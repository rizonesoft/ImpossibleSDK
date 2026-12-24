"""The second part of the set: more marks for the lower right corner, and the symbols that carry them."""
from core import Part, Path, circle, poly, rrect
from glyphs2 import S
from more import MARKS, SAY2, SAY3, SAY4, KINDS2, marks

# Each mark is drawn from b, the edge after the last pixel of the live area, on whole pixels.


def mark_kind(kind, tail, say):
    """A mark: its kind, the end of the names that carry it, and what it says of the symbol."""
    if kind in MARKS or tail in KINDS2:  # the drawings that carry the first one would change without a word
        raise ValueError(f"the mark {kind} or the ending {tail} is there already")
    KINDS2[tail] = (kind, say)

    def keep(draw):
        MARKS[kind] = lambda n: draw(n, n - 1)
        return draw
    return keep


def line(d, name, *join, **kw):
    return Part(d if isinstance(d, str) else d.s(), name=name, acc=True, join=join, **kw)


def block(d, name="solid", *join, hole=False):
    return Part(d if isinstance(d, str) else d.s(), role="solid", name=name, acc=not hole, hole=hole, join=join)


def box(x0, y0, x1, y1, r=0):
    return rrect(x0, y0, x1, y1, r)


@mark_kind("sparkle", "Sparkle", "{}, made by an assistant")
def _(n, b):
    w = S(n, 7, 9)
    c, h, k = b - w / 2, w / 2, 1.0
    return [block(poly([(c - 0.5, b - w), (c + 0.5, b - w), (c + k + 0.5, c - k - 0.5), (b, c - 0.5), (b, c + 0.5), (c + k + 0.5, c + k + 0.5), (c + 0.5, b), (c - 0.5, b), (c - k - 0.5, c + k + 0.5), (b - w, c + 0.5), (b - w, c - 0.5), (c - k - 0.5, c - k - 0.5)], closed=True), "sparkle")]


@mark_kind("question", "QuestionMark", "a question about {}")
def _(n, b):
    t, m = S(n, (b - 7.5, b - 4.5), (b - 9.5, b - 5.5))
    return [line(poly([(b - 4.5, t + 1), (b - 4.5, t), (b - 0.5, t), (b - 0.5, m), (b - 2.5, m), (b - 2.5, b - 3.5)], r={1: 1.0, 2: 1.0, 3: 1.0}), "hook", "point"), block(box(b - 3, b - 1, b - 2, b), "point", "hook")]


def case(n, b, kit):
    w, h, k = S(n, (8, 5, 3), (10, 6, 5))
    x = b - w / 2
    out = [block(box(b - w, b - h, b, b, 1), "case", "handle"), line(poly([(x - k / 2, b - h + 0.5), (x - k / 2, b - h - 2.5), (x + k / 2, b - h - 2.5), (x + k / 2, b - h + 0.5)]), "handle", "case")]
    y = b - h + 2
    return out + ([block(box(b - w, y, x - 1, y + 1) + box(x + 1, y, b, y + 1), "lid", hole=True)] if kit else [])


mark_kind("case", "Briefcase", "{} for work")(lambda n, b: case(n, b, False))
mark_kind("kit", "Toolbox", "tools for {}")(lambda n, b: case(n, b, True))


@mark_kind("screen", "Desktop", "{} on the computer")
def _(n, b):
    w, h = S(n, (8, 4), (10, 6))
    return [line(box(b - w + 0.5, b - 2 - h + 0.5, b - 0.5, b - 2.5, 0.5), "screen", closed=True), line(poly([(b - w + 2.5, b - 0.5), (b - 2.5, b - 0.5)]), "foot")]


@mark_kind("picture", "Image", "{} with a picture")
def _(n, b):
    w, h = S(n, (9, 7), (11, 9))
    x, y = b - w, b - h
    k = S(n, 3, 4)
    return [line(box(x + 0.5, y + 0.5, b - 0.5, b - 0.5, 0.5), "frame", "hill", closed=True), block(poly([(b - 2 - 2 * k, b - 1), (b - 2 - k, b - 1 - k), (b - 2, b - 1)], closed=True), "hill", "frame"), block(box(b - 3, y + 2, b - 2, y + 3), "sun")]


@mark_kind("chat", "Chat", "a chat about {}")
def _(n, b):
    w, h, k = S(n, (7, 4, 2), (10, 6, 2))
    return [block(poly([(b - w, b - h - k), (b, b - h - k), (b, b - k), (b - w + 2 + k, b - k), (b - w + 2, b), (b - w + 2, b - k), (b - w, b - k)], closed=True, r={0: 1.0, 1: 1.0, 2: 1.0, 6: 1.0}), "bubble")]


@mark_kind("dots", "More", "more for {}")
def _(n, b):
    s = S(n, 3, 4)
    return [block(box(b - 2 - i * s, b - 2, b - i * s, b, 0.5), f"p{i}") for i in range(3)]


@mark_kind("drum", "Database", "{} with a database")
def _(n, b):
    w, h = S(n, (7, 8), (9, 10))
    y0, y1 = S(n, (b - 6, b - 3), (b - 7, b - 4))
    return [block(box(b - w, b - h, b, b, 1.5), "drum"), block(box(b - w, y0, b, y0 + 1) + box(b - w, y1, b, y1 + 1), "rings", hole=True)]


@mark_kind("key", "Key", "a key to {}")
def _(n, b):
    r, w = S(n, (1.5, 9), (2, 11))
    y = b - S(n, 3.5, 4.5)
    x = b - w + 0.5 + r
    return [line(circle(x, y, r) if n == 20 else box(b - 8.5, y - 1, b - 5.5, y + 2, 1), "bow", "shaft", closed=True), line(poly([(x + r + S(n, 1, 0), y), (b - 0.5, y), (b - 0.5, y + S(n, 2, 3))]), "shaft", "bow", "tooth"),
            line(poly([(b - S(n, 2.5, 3.5), y), (b - S(n, 2.5, 3.5), y + S(n, 2, 3))]), "tooth", "shaft")]


@mark_kind("note", "Note", "a note on {}")
def _(n, b):
    w, k = S(n, (7, 3), (9, 4))
    t, e = b - w + 0.5, b - 0.5
    return [line(poly([(t, t), (e, t), (e, e - k), (e - k, e), (t, e)], closed=True, r={0: 0.5, 1: 0.5, 4: 0.5}), "sheet", "fold", closed=True), block(poly([(e, e - k - 0.5), (e - k - 0.5, e - k - 0.5), (e - k - 0.5, e)], closed=True), "fold", "sheet")]


@mark_kind("money", "Money", "money for {}")
def _(n, b):
    w, h, k = S(n, (9, 6, 1), (11, 7, 1.5))
    return [line(box(b - w + 0.5, b - h + 0.5, b - 0.5, b - 0.5, 0.5), "bill", closed=True), block(box(b - w / 2 - k - S(n, 0.5, 0), b - h / 2 - k, b - w / 2 + k + S(n, 0.5, 0), b - h / 2 + k, 0.5), "coin")]


@mark_kind("cursor", "Cursor", "the pointer on {}")
def _(n, b):
    w, h = S(n, (6, 8), (7, 10))
    x, y = b - w, b - h
    return [block(poly([(x, y), (x, b), (x + h - w, y + w), (b, y + w)], closed=True), "cursor")]


@mark_kind("bell", "Alert", "an alert from {}")
def _(n, b):
    w, h, r = S(n, (7, 8, 2.5), (9, 10, 3.5))
    c = b - w / 2
    return [block(Path().M(b - w + 1, b - 3).V(b - h + r).A(r, b - w + 1 + r, b - h).H(b - 1 - r).A(r, b - 1, b - h + r).V(b - 3).H(b).V(b - 2).H(b - w).V(b - 3).Z(), "bell"), block(box(c - 1.5, b - 1, c + 1.5, b), "clapper")]


@mark_kind("percent", "Percent", "a share of {}")
def _(n, b):
    w, k = S(n, (7, 2), (9, 3))
    return [line(poly([(b - w + 0.5, b - 0.5), (b - 0.5, b - w + 0.5)]), "bar"), block(box(b - w, b - w, b - w + k, b - w + k, S(n, 0.5, 1)), "p0"), block(box(b - k, b - k, b, b, S(n, 0.5, 1)), "p1")]


@mark_kind("swap", "Swap", "exchange {}")
def _(n, b):
    w, y0, y1 = S(n, (8, b - 6.5, b - 2.5), (10, b - 7.5, b - 2.5))
    x, e = b - w + 0.5, b - 0.5
    out = []
    for i, (y, a, z, s) in enumerate(((y0, x, e, -1), (y1, e, x, 1))):
        out += [line(poly([(a, y), (z, y)]), f"shaft{i}", f"tiphead{i}"), line(poly([(z + 2 * s, y - 2), (z, y), (z + 2 * s, y + 2)]), f"tiphead{i}", f"shaft{i}")]
    return out


@mark_kind("handset", "Phone", "{} on the phone")
def _(n, b):
    w, h = S(n, (5, 8), (6, 10))
    return [line(box(b - w + 0.5, b - h + 0.5, b - 0.5, b - 0.5, 0.5), "phone", "button", closed=True), block(box(b - w + 2, b - 2, b - 2, b - 1), "button", "phone")]


@mark_kind("tag", "Tag", "a tag on {}")
def _(n, b):
    w, k = S(n, (7, 4), (8, 5))
    a = b - w
    return [block(poly([(a, a), (a + k, a), (b, b - k), (b - k, b), (a, a + k)], closed=True), "tag"), block(box(a + 1, a + 1, a + 3, a + 3), "hole", hole=True)]


@mark_kind("letter", "Mail", "mail for {}")
def _(n, b):
    w, h, k = S(n, (9, 7, 3), (11, 8, 4))
    x, y = b - w + 0.5, b - h + 0.5
    return [line(box(x, y, b - 0.5, b - 0.5, 0.5), "letter", "flap", closed=True), line(poly([(x + 1, y + 1), (x + k, y + k), (b - 0.5 - k, y + k), (b - 1.5, y + 1)]), "flap", "letter")]


@mark_kind("letters", "Text", "{} with text")
def _(n, b):
    w, h = S(n, (7, 7), (9, 9))
    return [line(poly([(b - w + 0.5, b - h + 1.5), (b - w + 0.5, b - h + 0.5), (b - 0.5, b - h + 0.5), (b - 0.5, b - h + 1.5)]), "bar", "stem"), line(poly([(b - w / 2, b - h + 0.5), (b - w / 2, b - 0.5)]), "stem", "bar")]


@mark_kind("film", "Video", "a video call from {}")
def _(n, b):
    w, h, k = S(n, (9, 6, 3), (11, 8, 4))
    return [block(box(b - w, b - h, b - k, b, 0.5), "camera"), block(poly([(b - k + 1, b - h / 2 - 0.5), (b, b - h / 2 - 0.5 - (k - 1)), (b, b - h / 2 + 0.5 + (k - 1)), (b - k + 1, b - h / 2 + 0.5)], closed=True), "front")]


@mark_kind("house", "Home", "{} at home")
def _(n, b):
    w, h = S(n, (9, 8), (11, 10))
    c, y = b - w / 2, b - h + w / 2 - 0.5
    return [block(poly([(c - 0.5, b - h), (c + 0.5, b - h), (b, y), (b, y + 1), (b - 1, y + 1), (b - 1, b), (b - w + 1, b), (b - w + 1, y + 1), (b - w, y + 1), (b - w, y)], closed=True), "house"), block(box(c - 0.5, b - S(n, 2, 3), c + 0.5, b), "door", hole=True)]


@mark_kind("record", "Record", "record {}")
def _(n, b):
    r = S(n, 3, 4)
    c = b - 0.5 - r
    return [line(circle(c, c, r), "face", "disc", closed=True), block(circle(c, c, S(n, 1.5, 2.5)), "disc", "face")]


@mark_kind("eye", "Eye", "show {}")
def _(n, b):
    w, h = S(n, (9, 7), (11, 7))
    x, y, e = b - w + 0.5, b - h / 2, b - 0.5
    c = (x + e) / 2
    return [line(Path().M(x, y).C(x + 1.5, y - 2, c - 2, y - 3, c, y - 3).C(c + 2, y - 3, e - 1.5, y - 2, e, y).C(e - 1.5, y + 2, c + 2, y + 3, c, y + 3).C(c - 2, y + 3, x + 1.5, y + 2, x, y).Z(), "eye", "pupil", closed=True), block(circle(c, y, 1.5), "pupil", "eye")]


@mark_kind("table", "Table", "a table in {}")
def _(n, b):
    w = S(n, 7, 9)
    c = b - w / 2
    a = b - w + 0.5
    return [line(box(a, a, b - 0.5, b - 0.5, 0.5), "frame", "row", "col", closed=True), line(poly([(a, c), (b - 0.5, c)]), "row", "frame", "col"), line(poly([(c, a), (c, b - 0.5)]), "col", "frame", "row")]


@mark_kind("ring", "Target", "{} with an aim")
def _(n, b):
    r = S(n, 3, 4)
    c = b - 0.5 - r
    return [line(circle(c, c, r), "face", "disc", closed=True), block(box(c - S(n, 0.5, 1.5), c - S(n, 0.5, 1.5), c + S(n, 0.5, 1.5), c + S(n, 0.5, 1.5), S(n, 0, 1)), "disc", "face")]


@mark_kind("web", "Globe", "{} on the web")
def _(n, b):
    r = S(n, 4, 5)
    c = b - 0.5 - r
    return [line(circle(c, c, r), "face", "equator", "meridian", closed=True), line(poly([(c - r, c), (c + r, c)]), "equator", "face", "meridian"),
            line(Path().M(c, c - r).A(2, c, c + r, sweep=1, ry=r).A(2, c, c - r, sweep=1, ry=r).Z(), "meridian", "face", "equator", closed=True)]


KINDS2["Question"] = KINDS2["QuestionMark"]
SAY5 = {**SAY4, **SAY3, **SAY2, "Folder": ("Folder", "a folder")}
marks((("Document", "Sparkle QuestionMark Briefcase Globe Image Database Key Percent Table Target"), ("Folder", "Briefcase Globe Mail Swap"),
       ("Calendar", "Sparkle QuestionMark Chat Note Phone Mail Video Record Eye"), ("Image", "Sparkle Desktop Table"), ("Table", "Sparkle Cursor"), ("Circle", "Sparkle Image"),
       ("Mic", "Sparkle"),
       ("Person", "QuestionMark Briefcase Desktop Chat Key Note Money Alert Phone Tag Home"), ("Notebook", "QuestionMark Eye"), ("Book", "QuestionMark Toolbox Globe Database"), ("Tag", "QuestionMark"),
       ("People", "Chat Money Home Eye"), ("Window", "Toolbox Database Text"), ("Desktop", "Cursor Tag"),
       ("Phone", "Briefcase Chat"), ("Laptop", "Briefcase"), ("Shield", "Globe Question"), ("Tab", "Desktop"),
       ("Cloud", "Desktop Database Swap"), ("Building", "Desktop"), ("Clipboard", "Image More Note Text"), ("Text", "More"),
       ("Chat", "Cursor Mail Video"), ("Home", "More Money"), ("Comment", "Note Text"), ("Checkmark", "Note")), SAY5)
