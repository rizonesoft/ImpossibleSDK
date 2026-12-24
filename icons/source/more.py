"""Impossible Symbols, the second part: symbols with a name and no code point (more-symbols.csv).

One definition per symbol and grid, built from the same parts and held to the same gates as glyphs2.py."""
import functools
import math
import re
import sys
from pathlib import Path as FilePath

sys.path.insert(0, str(FilePath(__file__).resolve().parent))
import glyphs2
from core import Part, Path, _cmds, arc, circle, fmt, poly, rrect
from cutback import _points, cut_back
from glyphs2 import S, badge, bx, gear_badge, il, post, px, raw, rule, sq

MORE = {}
MARKS = {}                 # the marks of the later batches: how to draw each, by its kind
glyph = functools.partial(glyphs2.glyph, into=MORE)
R, RF, RA, RFA = ("regular",), ("regular", "filled"), ("regular", "accent"), ("regular", "filled", "accent")


# ---- marks
def mark(n, kind, small=False):
    """A small mark for the lower right corner, on whole pixels: the kinds of glyphs2.badge, and more."""
    m = S(n, 5, 7)
    a = n - 1 - m                                       # the first pixel of the box; b is the edge after its last one
    b, c = n - 1, n - 1 - m / 2

    def line(d, name, *join, **kw):
        return Part(d if isinstance(d, str) else d.s(), name=name, acc=True, join=join, **kw)

    def block(d, name, *join):
        return Part(d if isinstance(d, str) else d.s(), role="solid", name=name, acc=True, join=join)
    if kind == "gear":
        return gear_badge(n)
    if kind == "heart":                                 # two round tops on one point
        w = S(n, 8, 10)
        x0, y0, r = b - w, b - S(n, 7, 9), w / 4
        return [block(Path().M(x0, y0 + r).A(r, x0 + 2 * r, y0 + r).A(r, b, y0 + r).C(b, y0 + 2.2 * r, b - r, y0 + 2.6 * r, x0 + 2 * r, b)
                      .C(x0 + r, y0 + 2.6 * r, x0, y0 + 2.2 * r, x0, y0 + r).Z(), "cut round")]
    if kind == "star":
        w = S(n, 7, 9)
        r = w / 2
        pts = [(b - r + q * math.sin(k * math.pi / 5), b - r + 0.35 - q * math.cos(k * math.pi / 5)) for k in range(10) for q in [r * (1 if k % 2 == 0 else 0.45)]]
        return [block(poly(pts, closed=True), "star")]
    if kind == "pencil":                                # solid, at 45 degrees, its point at the lower left
        k = S(n, 7, 9)
        shape = block(poly([(b - k, b), (b - k, b - 1), (b - k + 1, b - 3), (b - 2, b - k), (b, b - k + 2), (b - k + 3, b - 1), (b - k + 1, b)], closed=True), "cut round")
        shape.corner = poly([(b - k, b), (b - k, b - 1), (b - k + 1, b - 3), (b - 2, b - k), (29, b - k), (29, 29), (b - k, 29)], closed=True)
        return [shape]
    if kind == "ban":
        w = S(n, 7, 9)
        r = w / 2 - 0.5
        g = r * math.sqrt(0.5)
        q = b - w / 2
        return [line(circle(q, q, r), "face", "bar", closed=True), line(Path().M(q - g, q - g).L(q + g, q + g), "bar", "face")]
    if kind == "person":
        w = S(n, 7, 8)
        return [block(circle(b - w / 2, b - S(n, 5.5, 7), S(n, 1.5, 2)), "cut round"),
                block(Path().M(b - w, b).V(b - S(n, 1, 2)).A(2, b - w + 2, b - S(n, 3, 4)).H(b - 2).A(2, b, b - S(n, 1, 2)).V(b).Z(), "cut round")]
    if kind == "link":                                  # two open links and the bar that joins them
        w = S(n, 9, 11)
        y0, y1, r, q, d = b - 4.5, b - 0.5, 2, b - w / 2, S(n, 1, 2)
        return [line(Path().M(q - d, y0).H(b - w + 0.5 + r).A(r, b - w + 0.5, y0 + r, sweep=0).A(r, b - w + 0.5 + r, y1, sweep=0).H(q - d), "left"),
                line(Path().M(q + d, y0).H(b - 0.5 - r).A(r, b - 0.5, y0 + r).A(r, b - 0.5 - r, y1).H(q + d), "right"),
                line(Path().M(q - 2, b - 2.5).H(q + 2), "bar")]
    if kind == "warn":                                  # a triangle with an exclamation mark cut out of it
        w, h, k = S(n, (7, 7, 2), (9, 9, 3)) if small else S(n, (9, 7, 2), (11, 10, 3))
        q = b - w / 2
        return [block(poly([(q, b - h), (b, b), (b - w, b)], closed=True), "cut round"),
                Part(rrect(q - 0.5, b - 3 - k, q + 0.5, b - 3, 0) + rrect(q - 0.5, b - 2, q + 0.5, b - 1, 0), role="solid", hole=True, name="bang")]
    if kind == "info":
        return [block(rrect(c - 0.5, a, c + 0.5, a + 1, 0), "point"), line(Path().M(c, a + 2.5).V(b - 0.5), "stem")]
    if kind == "play":
        return [block(Path().M(a, a - 1).L(b, c - 0.5).L(a, b).Z(), "play")]
    if kind == "pause":
        return [block(rrect(b - S(n, 5, 6), a, b - S(n, 3, 4), b, 0), "p0"), block(rrect(b - 2, a, b, b, 0), "p1")]
    if kind == "bolt":
        x, t, y = S(n, (b - 5, b - 7, b - 4), (b - 6, b - 9, b - 5))        # each end is a whole pixel or more
        k = S(n, 0, 1)
        return [block(poly([(x + 2, t), (x + 4 + k, t), (x + 3 + k, y), (x + 5 + k, y), (x + 5 + k, y + 1), (x + 2, b), (x + 1, b), (x + 2, y + 1), (x, y + 1), (x, y)], closed=True), "bolt")]
    if kind == "copy":
        k = S(n, 3, 4)
        return [line(rrect(b - 0.5 - k, b - 0.5 - k, b - 0.5, b - 0.5, 0), "front", "back", closed=True), line(poly([(a - 0.5 + S(n, 0, 0), b - 2.5), (a - 0.5, a - 0.5), (b - 2.5, a - 0.5)]), "back", "front")]
    if kind == "list":
        return [line(Path().M(a + S(n, 0.5, 0.5), y).H(b - 0.5), f"l{i}") for i, y in enumerate(S(n, (a + 0.5, a + 2.5, a + 4.5), (a + 0.5, a + 3.5, a + 6.5)))]
    if kind in MARKS:
        return MARKS[kind](n)
    return badge(n, kind)


def mail_high(n):
    """The letter for a mark: it stands higher and its flap is flatter, so that the flap stays whole on both sides."""
    y0, y1, f, v, k = S(n, (1.5, 11.5, 2.5, 5, 3.5), (2.5, 14.5, 3.5, 7, 4.5))
    c = n / 2
    return [bx((1.5, y0, n - 1.5, y1), "frame", join=("flap",)), Part(poly([(1.5, f), (c, v), (n - 1.5, f)]), name="flap", inner=True, join=("frame",),
            knock_d=poly([(2.5, k), (3.5, k), (c, v), (n - 3.5, k), (n - 2.5, k)]))]       # its ends are whole pixels


GROUNDS = {"Mail": mail_high}


def with_mark(base, kind):
    """A symbol of the set, or the ground made for marks, with a mark at the lower right."""
    def draw(n):
        m = mark(n, kind)
        if (base, kind) == ("Cloud", "pencil"):         # the round shoulder of the cloud would end in a point above the pencil
            b, k = n - 1, S(n, 7, 9)
            m[0].corner = poly([(b - k, b), (b - k, b - 1), (b - k + 1, b - 3), (b - 2, b - k), (b - 0.5, 0), (29, 0), (29, 29), (b - k, 29)], closed=True)
        return cut_back(ground(base + "/" + kind if base + "/" + kind in GROUNDS else base, n), m, tidy=True)
    return draw


def ground(base, n):
    """The parts of a symbol of either part, without its accent, unless it has a drawing of its own for marks."""
    if base in GROUNDS:
        return GROUNDS[base](n)
    if base not in MORE:
        return raw(base, n)
    parts = [glyphs2.copy_part(p) for p in MORE[base]["raw"](n)]
    for p in parts:
        p.acc = False
    return parts


# ---------------------------------------------------------------- batch 1: tables, windows, data, documents, folders, mail
def table(n):
    a, b = S(n, (5.5, 10.5), (7.5, 12.5))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame")] + [rule(1.5, n - 1.5, y, f"row{i}", "frame") for i, y in enumerate((a, b))] + [post(x, 1.5, n - 1.5, f"col{i}", "frame") for i, x in enumerate((a, b))]


def joined(parts, *names):
    """Lets the named parts cross each other."""
    for p in parts:
        if p.name in names:
            p.join = tuple(p.join) + tuple(x for x in names if x != p.name)
    return parts


@glyph("Table", "a table: three rows and three columns", styles=RF)
def table_(n):
    return joined(table(n), "row0", "row1", "col0", "col1")


@glyph("Text", "text: a capital T", styles=R)
def text_(n):
    a, t, b = S(n, (2.5, 1.5, 14.5), (2.5, 1.5, 18.5))
    c = S(n, 7.5, 9.5)
    a2 = 2 * c - a
    return [Part(poly([(a, t + 2), (a, t), (a2, t), (a2, t + 2)]), name="bar", join=("stem",)), Part(Path().M(c, t).V(b).s(), name="stem", join=("bar", "foot")),
            Part(Path().M(c - 2, b).H(c + 2).s(), name="foot", join=("stem",))]


def window(n):
    y = S(n, 4.5, 5.5)
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame"), rule(1.5, n - 1.5, y, "title", "frame")]


glyph("WindowPlain", "a window", styles=RF)(window)


@glyph("TabPage", "a tab: a page with its tab at the upper left", styles=RF)
def tab_page(n):
    x, y = S(n, (7.5, 4.5), (9.5, 5.5))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame"), Part(poly([(x, 1.5), (x, y), (n - 1.5, y)]), name="tab", inner=True, join=("frame",), knock_d=poly([(x, 2.5), (x, y), (n - 2.5, y)]))]


def cylinder(n, rings=1):
    """An upright drum: its lid, its sides and the rings around it."""
    x0, x1, t, b, r = S(n, (2.5, 13.5, 3.5, 12.5, 2), (3.5, 16.5, 4.5, 15.5, 3))
    c, w = (x0 + x1) / 2, (x1 - x0) / 2
    out = [Part(Path().M(x0, t).A(w, x1, t, ry=r).V(b).A(w, x0, b, ry=r).Z().s(), name="drum", fill=True, closed=True, join=("lid",))]
    out.append(Part(Path().M(x0, t).A(w, x1, t, sweep=0, ry=r).s(), name="lid", inner=True, join=("drum",)))
    return out


glyph("Database", "a database: a drum", styles=RF)(lambda n: cylinder(n))


@glyph("Archive", "an archive: a box with its lid", styles=RF)
def archive(n):
    y0, y1, x, b = S(n, (2.5, 5.5, 2.5, 13.5), (2.5, 6.5, 2.5, 17.5))
    k = S(n, 1.5, 2.5)
    return [bx((1.5, y0, n - 1.5, y1), "lid", join=("case",)), Part(poly([(x, y1), (x, b), (n - x, b), (n - x, y1)], closed=True, r={1: 0.5, 2: 0.5}), name="case", fill=True, closed=True, join=("lid",)),
            il(n / 2 - k, n / 2 + k, S(n, 8.5, 9.5), "handle")]


def board(n):
    b, c = S(n, ((2.5, 3.5, 13.5, 14.5), (5.5, 1.5, 10.5, 4.5)), ((2.5, 3.5, 17.5, 18.5), (6.5, 1.5, 13.5, 5.5)))
    return [bx(b, "board"), bx(c, "clip", gap=True)]


glyph("Clipboard", "a clipboard", styles=RF)(board)


@glyph("Notebook", "a notebook: a cover with tabs at its edge", styles=RF)
def notebook(n):
    x0, x1, s = S(n, (2.5, 11.5, 5.5), (2.5, 15.5, 6.5))
    out = [bx((x0, 1.5, x1, n - 1.5), "cover"), Part(Path().M(s, 1.5).V(n - 1.5).s(), name="spine", inner=True, join=("cover",), knock_d=Path().M(s + 0.5, 3).V(n - 3).s(), knock_w=2)]
    return out + [Part(Path().M(x1 + 2, y).V(y + S(n, 1, 2)).s(), name=f"tab{i}") for i, y in enumerate(S(n, (3.5, 7.5, 11.5), (3.5, 8.5, 13.5)))]


@glyph("Branch", "a branch: a line that leaves the main line", styles=RF)
def branch(n):
    x0, x1, y0, y1, r = S(n, (4.5, 11.5, 3.5, 12.5, 2), (5.5, 14.5, 3.5, 16.5, 2))
    k = r
    return [Part(circle(x0, y0, r), name="top", fill=True, closed=True, join=("stem",)), Part(circle(x0, y1, r), name="foot", fill=True, closed=True, join=("stem", "arm")),
            Part(circle(x1, y0, r), name="side", fill=True, closed=True, join=("arm",)), Part(Path().M(x0, y0 + k).V(y1 - k).s(), name="stem", join=("top", "foot", "arm")),
            Part(Path().M(x1, y0 + k).V(S(n, 6.5, 8.5)).A(2, x1 - 2, S(n, 8.5, 10.5)).H(x0).s(), name="arm", join=("side", "stem", "foot"))]


@glyph("Cube", "a cube", styles=RF)
def cube(n):
    c, k = n / 2 - 0.5, S(n, 6, 8)
    h = S(n, 3, 4)
    t, m, b = 1.5, 1.5 + h, n - S(n, 2.5, 1.5)
    top = [(c, t), (c + k, m), (c + k, b - h), (c, b), (c - k, b - h), (c - k, m)]
    return [Part(poly(top, closed=True), name="case", fill=True, closed=True, join=("lid", "edge")),
            Part(poly([(c - k, m), (c, m + h), (c + k, m)]), name="lid", inner=True, join=("case", "edge"), knock_d=poly([(c - k + 2, m + 1), (c, m + h), (c + k - 2, m + 1)])),
            Part(Path().M(c, m + h).V(b).s(), name="edge", inner=True, join=("case", "lid"), knock_d=Path().M(c, m + h).V(b - 1).s())]


@glyph("Building", "a building: windows and a door", styles=RF)
def building(n):
    x0, x1 = S(n, (2.5, 13.5), (3.5, 16.5))
    dots_ = [(x, y) for y in S(n, (4, 7), (4, 8)) for x in S(n, (5, 9), (6, 12))]
    d = S(n, (6.5, 9.5, 10.5), (8.5, 11.5, 13.5))
    return [bx((x0, 1.5, x1, n - 1.5), "case")] + [sq((x, y, x + 2, y + 2), f"w{i}") for i, (x, y) in enumerate(dots_)] + [
        Part(poly([(d[0], n - 1.5), (d[0], d[2]), (d[1], d[2]), (d[1], n - 1.5)]), name="door", inner=True, join=("case",), knock_d=poly([(d[0], n - 1.5), (d[0], d[2]), (d[1], d[2]), (d[1], n - 1.5)]))]


@glyph("Shapes", "shapes: a circle and a square", styles=RF)
def shapes(n):
    r = S(n, 4, 5)
    return [Part(circle(1.5 + r, 1.5 + r, r), name="disc", fill=True, closed=True), bx(S(n, (7.5, 7.5, 14.5, 14.5), (9.5, 9.5, 18.5, 18.5)), "box", gap=True)]


@glyph("Column", "columns: the middle one of three stands out", styles=RA)
def column(n):
    x, w = S(n, (1.5, 5.5, 10.5, 14.5), (1.5, 6.5, 13.5, 18.5)), n - 1.5
    return [bx((x[0], 1.5, w, w), "frame", fill=False), Part(rrect(x[1] + 0.5, 1, x[2] - 0.5, n - 1, 0), role="solid", acc=True, name="mid", join=("frame",))]


@glyph("Money", "money: a bank note", styles=RF)
def money(n):
    y0, y1, r = S(n, (3.5, 12.5, 2.5), (4.5, 15.5, 2.5))
    return [bx((1.5, y0, n - 1.5, y1), "note"), Part(circle(n / 2, n / 2, r), name="coin", inner=True, closed=True)] + [
        sq((x, n / 2 - 1, x + 1, n / 2 + 1), f"p{i}") for i, x in enumerate(S(n, (3, 12), (4, 15)))]


@glyph("Receipt", "a receipt: a strip with a torn edge", styles=RF)
def receipt(n):
    x0, x1, k, b = S(n, (3.5, 11.5, 2, 14.5), (3.5, 15.5, 3, 18.5))
    edge = [(x1 - i * k, b - (k if i % 2 else 0)) for i in range(5)]
    return [Part(poly([(x1, 1.5), *edge, (x0, 1.5)], closed=True, r={0: 0.5, 6: 0.5}), name="strip", fill=True, closed=True)] + [
        il(a, z, y, f"l{i}") for i, (a, z, y) in enumerate(S(n, ((5.5, 9.5, 4.5), (5.5, 7.5, 7.5)), ((6.5, 12.5, 5.5), (6.5, 12.5, 8.5), (6.5, 9.5, 11.5))))]


@glyph("Wallet", "a wallet", styles=RF)
def wallet(n):
    y0, y1, y2 = S(n, (2.5, 5.5, 13.5), (3.5, 6.5, 16.5))
    q = n - 1.5
    return [Part(poly([(1.5, y0), (q - 2, y0), (q - 2, y1), (q, y1), (q, y2), (1.5, y2)], closed=True, r={0: 0.5, 1: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="case", fill=True, closed=True, join=("mouth",)),
            Part(Path().M(1.5, y1).H(q - 2).s(), name="mouth", inner=True, join=("case",), knock_d=Path().M(2.5, y1).H(q - 1).s()),
            sq(S(n, (10, 9, 12, 11), (13, 11, 15, 13)), "stud")]


@glyph("Food", "food: a fork and a knife", styles=R)
def food(n):
    x, y1, y2, k, xk = S(n, (4.5, 5.5, 14.5, 2, 12.5), (6.5, 7.5, 18.5, 3, 16.5))
    return [Part(poly([(x - k, 1.5), (x - k, y1), (x + k, y1), (x + k, 1.5)], r={1: 1.5, 2: 1.5}), name="fork", join=("handle",)), Part(Path().M(x, 1.5).V(y2).s(), name="handle", join=("fork",)),
            Part(poly([(xk, y2), (xk, 1.5), (xk - 3, 4.5), (xk - 3, S(n, 9.5, 11.5)), (xk - 0.4, S(n, 9.5, 11.5))]), name="knife", join=("tip",)), px(xk, 1.5, name="tip", join=("knife",))]


for _name, _base, _kind, _say in (
        ("DocumentEdit", "Page", "pencil", "edit a document"), ("DocumentDismiss", "Page", "x", "a document that is taken away"), ("DocumentSearch", "Page", "search", "search in a document"),
        ("DocumentSettings", "Page", "gear", "the settings of a document"), ("DocumentSync", "Page", "sync", "a document that is kept in sync"), ("DocumentLink", "Page", "link", "a link to a document"),
        ("DocumentPerson", "Page", "person", "a document of a person"), ("DocumentHeart", "Page", "heart", "a favourite document"), ("DocumentProhibited", "Page", "ban", "a document that may not be used"),
        ("DocumentLightning", "Page", "bolt", "a document made at once"), ("DocumentCopy", "Page", "copy", "copy a document"),
        ("FolderDismiss", "Folder", "x", "take a folder away"), ("FolderLink", "Folder", "link", "a link to a folder"), ("FolderPeople", "Folder", "person", "a folder for other people"),
        ("FolderWarning", "Folder", "warn", "a folder that needs attention"), ("FolderLightning", "Folder", "bolt", "a folder that fills itself"), ("FolderArrowLeft", "Folder", "left", "move out of a folder"),
        ("FolderArrowUp", "Folder", "up", "go to the folder above"), ("MailAdd", "Mail", "plus", "a new mail"), ("MailEdit", "Mail", "pencil", "write a mail"), ("MailDismiss", "Mail", "x", "throw a mail away"),
        ("MailCheckmark", "Mail", "check", "a mail that is dealt with"), ("MailSettings", "Mail", "gear", "the settings of mail"), ("MailLink", "Mail", "link", "a link to a mail"),
        ("MailClock", "Mail", "clock", "a mail for later"), ("MailError", "Mail", "bang", "a mail that was not sent"), ("MailWarning", "Mail", "warn", "a mail that needs attention"),
        ("MailProhibited", "Mail", "ban", "mail is blocked"), ("MailShield", "Mail", "shield", "mail that is protected"), ("MailCopy", "Mail", "copy", "copy a mail"), ("MailPause", "Mail", "pause", "mail is held back"),
        ("MailArrowDown", "Mail", "down", "fetch mail"), ("MailArrowUp", "Mail", "up", "send mail"), ("MailArrowForward", "Mail", "right", "forward a mail"),
        ("CalendarAdd", "Calendar", "plus", "a new appointment"), ("CalendarEdit", "Calendar", "pencil", "change an appointment"), ("CalendarCheckmark", "Calendar", "check", "an appointment that is accepted"),
        ("CalendarSearch", "Calendar", "search", "search the calendar"), ("CalendarSettings", "Calendar", "gear", "the settings of the calendar"), ("CalendarLock", "Calendar", "lock", "a private calendar"),
        ("CalendarSync", "Calendar", "sync", "keep the calendar in sync"), ("CalendarLink", "Calendar", "link", "a link to an appointment"), ("CalendarClock", "Calendar", "clock", "a time in the calendar"),
        ("CalendarPerson", "Calendar", "person", "the calendar of a person"), ("CalendarError", "Calendar", "bang", "a clash in the calendar"), ("CalendarStar", "Calendar", "star", "a special day"),
        ("CalendarInfo", "Calendar", "info", "about an appointment"), ("CalendarShield", "Calendar", "shield", "a protected calendar"), ("CalendarCancel", "Calendar", "x", "an appointment that is called off"),
        ("CalendarPlay", "Calendar", "play", "start at a set time")):
    # An arrow along the line of text flips. A tick, a clock or a pencil turned over would be wrong, so nothing else does.
    glyph(_name, _say, styles=RFA, offcentre=True, mirror=_kind in ("left", "right"))(with_mark(_base, _kind))


# ---------------------------------------------------------------- batch 2: marks on people, pictures, tables, data, clouds, boards and windows
def picture_high(n, round_mark=False):
    """The picture for a mark: the hill stands to the left, so its top is whole, and the sun is above the mark. round_mark: beside
    a lens or a ring, which reach further to the left."""
    sun = S(n, rrect(9, 4, 11, 6, 0), rrect(11, 5, 14, 8, 0))
    hill = S(n, [(1.5, 8.5), (3.5, 6.5), (9.5, 12.5)] if round_mark else [(1.5, 9.5), (4.5, 6.5), (10.5, 12.5)], [(1.5, 13.5), (6.5, 8.5), (13.5, 15.5)])
    (x, y), *rest = hill
    line = Part(poly(hill), name="hill", inner=True, join=("frame",), knock_d=poly([(x + 1, y - 1), *rest]))      # Filled keeps its edge
    line.short = True
    return [bx((1.5, 2.5, n - 1.5, S(n, 12.5, 15.5)), "frame"), Part(sun, role="solid", inner=True, name="sun"), line]


def person_left(n, slim=False):
    """The person for a mark: to the left, so that the head stays whole. slim: beside the pencil, whose slope would end a wide shoulder in its curve."""
    head, b = S(n, ((6, 4, 2.5), (1.5, 9.5, 10.5, 14.5, 3.0)), ((8, 5, 3.5), (1.5, 11.5, 14.5, 18.5, 3.0 if slim else 4.0)))
    return [Part(circle(*head), name="head", fill=True, closed=True), Part(glyphs2.body(*b), name="body", fill=True, closed=True)]


def people_left(n, slim=False, high=False):
    """The group for a mark: one person whole at the left, and the head and shoulders of another above the mark. slim: clear of a wide mark."""
    h, b, h2, (x, y, x1, r) = S(n, ((4.5, 4.5, 2), (1.5, 8.5, 7.5, 14.5, 2.0), (11, 3, 1.5), (9.5, 6.5, 14.5, 2)), ((6, 5, 2.5), (1.5, 10.5, 10.5, 18.5, 3.0), (13.5, 4.5, 2), (11.5, 8.5, 18.5, 3)))
    if slim:                                            # the head stays above the middle of the body
        h, b = (h[0] - 1, *h[1:]), (b[0], b[1], b[2] - 2, *b[3:])
    if high and n == 20:                                # the other person stands clear of the cog
        h2, y, x1, r = (h2[0], h2[1] - 1, h2[2]), y - 1, 15.5, 0
    return [Part(circle(*h), name="head", fill=True, closed=True), Part(glyphs2.body(*b), name="body", fill=True, closed=True), Part(circle(*h2), name="head2", fill=True, closed=True),
            Part((Path().M(x, y).H(x1 - r).A(r, x1, y + r) if r else Path().M(x, y).H(x1)).s(), name="shoulders")]


def drum_low(n):
    """The drum for a mark: a flatter lid, whole above the mark."""
    x0, x1, t, b, r = S(n, (2.5, 13.5, 3, 13, 1.5), (3.5, 16.5, 3.5, 16.5, 2))
    w = (x1 - x0) / 2
    return [Part(Path().M(x0, t).A(w, x1, t, ry=r).V(b).A(w, x0, b, ry=r).Z().s(), name="drum", fill=True, closed=True, join=("lid",)),
            Part(Path().M(x0, t).A(w, x1, t, sweep=0, ry=r).s(), name="lid", inner=True, join=("drum",))]


def notebook_high(n, wide=False, narrow=False):
    """The notebook for a mark: only the tab above the mark. wide: beside the arrows, which leave room for the spine but not
    for a tab; narrow: clear of the exclamation mark, which would stand in its edge."""
    parts = [glyphs2.copy_part(q) for q in MORE["Notebook"]["raw"](n) if q.name in ("cover", "spine") + (() if wide else ("tab0",))]
    if wide and n == 16:
        parts[0].d = rrect(1.5, 1.5, 11.5, 14.5, 0.5)
        parts[1].d, parts[1].knock_d = Path().M(3.5, 1.5).V(14.5).s(), Path().M(3.5, 3).V(13).s()
        parts[1].knock_w = 1
    if narrow and n == 20:
        parts[0].d = rrect(2.5, 1.5, 13.5, 18.5, 0.5)
        glyphs2.moved(parts[2:], -1)
    return parts


GROUNDS.update(Picture=picture_high, Contact=person_left, People=people_left, Database=drum_low, Notebook=notebook_high)
GROUNDS.update({f"Picture/{_kind}": lambda n: picture_high(n, True) for _kind in ("search", "ban")})
GROUNDS.update({"Contact/pencil": lambda n: person_left(n, True), "Contact/info": lambda n: glyphs2.moved(person_left(n), 1), "People/lock": lambda n: people_left(n, True),
                "People/search": lambda n: people_left(n, True), "People/gear": lambda n: people_left(n, high=True), "Notebook/sync": lambda n: notebook_high(n, wide=True), "Notebook/bang": lambda n: notebook_high(n, narrow=True)})
SAY2 = {"Person": ("Contact", "a person"), "People": ("People", "a group"), "Image": ("Picture", "a picture"), "Table": ("Table", "a table"), "Database": ("Database", "a database"),
        "Cloud": ("Cloud", "the cloud"), "Clipboard": ("Clipboard", "the clipboard"), "Window": ("WindowPlain", "a window"), "Archive": ("Archive", "an archive"),
        "Notebook": ("Notebook", "a notebook"), "Tab": ("TabPage", "a tab"), "Shield": ("Shield", "protection")}
KINDS2 = {"Add": ("plus", "add {}"), "Edit": ("pencil", "change {}"), "Dismiss": ("x", "take {} away"), "Checkmark": ("check", "{}, checked"), "Search": ("search", "search in {}"),
          "Settings": ("gear", "the settings of {}"), "Lock": ("lock", "{}, locked"), "Sync": ("sync", "{}, kept in sync"), "Link": ("link", "a link to {}"), "Clock": ("clock", "{}, for later"),
          "Error": ("bang", "{}: something is wrong"), "Warning": ("warn", "{}: needs attention"), "Heart": ("heart", "{}, a favourite"), "Star": ("star", "{}, marked"),
          "Subtract": ("minus", "remove {}"), "Info": ("info", "about {}"), "Person": ("person", "{} of a person"), "People": ("person", "{} for other people"),
          "Prohibited": ("ban", "{} may not be used"), "Play": ("play", "run {}"), "Lightning": ("bolt", "{}, made at once"), "Copy": ("copy", "copy {}"), "List": ("list", "{} as a list"),
          "ArrowUp": ("up", "send {} up"), "ArrowDown": ("down", "fetch {}"), "ArrowRight": ("right", "move {} on"), "ArrowLeft": ("left", "move {} back"), "ArrowForward": ("right", "pass {} on")}
for _head, _tails in (
        ("Person", "Edit Search Settings Lock Sync Link Clock Error Warning Heart Subtract Info Lightning ArrowLeft ArrowRight"),
        ("People", "Add Edit Checkmark Search Settings Lock Sync Link Error Star Prohibited Subtract List"),
        ("Image", "Add Edit Dismiss Search Prohibited Copy ArrowForward"),
        ("Table", "Add Edit Dismiss Search Settings Lock Link Copy Lightning ArrowUp"),
        ("Database", "Checkmark Search Settings Link Person Warning Lightning ArrowDown ArrowRight ArrowUp"),
        ("Cloud", "Add Edit Dismiss Checkmark Sync Link Error ArrowRight ArrowUp"),
        ("Clipboard", "Edit Checkmark Search Settings Link Clock People Error Heart ArrowRight"),
        ("Window", "Edit Settings Play ArrowUp"), ("Archive", "Settings Clock"), ("Notebook", "Add Sync People Error Lightning"), ("Tab", "Add Prohibited ArrowLeft")):
    for _tail in _tails.split():
        _kind, _say = KINDS2[_tail]
        glyph(_head + _tail, _say.format(SAY2[_head][1]), styles=RFA, offcentre=True, mirror=_kind in ("left", "right"))(with_mark(SAY2[_head][0], _kind))


# ---------------------------------------------------------------- batch 3: marks on symbols of the first part
SAY3 = {"Server": ("MediaStorageTower", "a server"), "Settings": ("Settings", "settings"), "Search": ("Search", "a search"), "Shield": ("Shield", "protection"), "Note": ("QuickNote", "a note"),
        "Book": ("Dictionary", "a book"), "Bookmark": ("Bookmarks", "a bookmark"), "Tag": ("Tag", "a tag"), "Link": ("Link", "a link"), "Chat": ("Message", "a chat"), "Comment": ("Comment", "a comment"),
        "Call": ("Phone", "a call"), "Phone": ("CellPhone", "a phone"), "Globe": ("Globe", "the web"), "Location": ("MapPin", "a place"), "Home": ("Home", "home"), "Star": ("FavoriteStar", "a favourite"),
        "Calendar": ("Calendar", "the calendar"), "Mail": ("Mail", "mail")}
KINDS2.update(Information=KINDS2["Info"], Pause=("pause", "{}, on hold"), Shield=("shield", "{}, protected"))


def marks(rows, say, put=with_mark):
    for head, tails in rows:
        for tail in tails.split():
            kind, text = KINDS2[tail]
            styles = RFA if "filled" in {**glyphs2.GLYPHS, **MORE}.get(say[head][0], {"styles": RFA})["styles"] else RA      # a ground of lines alone cannot be filled
            glyph(head + tail, text.format(say[head][1]), styles=styles, offcentre=True, mirror=kind in ("left", "right"))(put(say[head][0], kind))


def lens_high(n, small=False):
    """The search for a mark: the glass above the mark and its grip to the lower left, so that both stay whole. small: beside the gear, which stands higher."""
    (x, y, q), e = S(n, ((8, 4, 2.5), 1.5), ((10, 5, 3.5), 1.5)) if small else S(n, ((8.5, 4.5, 3), 1.5), ((10.5, 5.5, 4), 1.5))
    g = q * math.sqrt(0.5)
    return [Part(circle(x, y, q), name="lens", fill=True, closed=True, join=("grip",)), Part(poly([(x - g, y + g), (e, y + x - e)]), name="grip", join=("lens",))]


def pin_left(n, small=False):
    """The pin for a mark: to the left, with its opening whole. small: beside the gear."""
    (cx, cy), r, tip, hole = S(n, ((5, 5), 3.5, 13.5, 1.5), ((6.5, 6.5), 5.0, 17.5, 2.0)) if small else S(n, ((6, 6), 4.5, 14.5, 1.5), ((7.5, 7.5), 6.0, 18.5, 2.0))
    lt, rt = glyphs2.tangent_pts((cx, tip), (cx, cy), r)
    return [Part(Path().M(cx, tip).L(*rt).A(r, *lt, large=1, sweep=0).Z().s(), name="pin", fill=True, closed=True),
            Part(circle(cx, cy, hole), name="hole", inner=True, closed=True, knock_solid=True)]


def globe_high(n, kind=""):
    """The globe for a mark: its meridians are two lines, so that what a mark leaves of one is not a hook on the other."""
    c, r, y, rx = S(n, (8, 6.5, 7.5, 3.5 if kind == "star" else 2.5), (10, 8.5, 9.5, 3.5))
    end = c + r if kind != "sync" or n == 20 else 3.5    # beside the arrows only the start of the equator has room
    xs, ys = zip(*(q for m in mark(n, kind) for q in _points(m.d))) if kind else ((0,), (0,))
    left, top = math.floor(min(xs)), math.floor(min(ys))
    out = [Part(circle(c, c, r), name="globe", fill=True, closed=True, join=("equator", "west", "east")),
           Part(Path().M(c - r, y).H(end).s(), name="equator", inner=True, join=("globe", "west", "east"), knock_d=Path().M(c - r + 1, y).H(c + r - 1).s())]
    half = lambda q, way: Path().M(c, c - q).A(rx, c, c + q, sweep=way, ry=q).s()
    if kind and y < top <= y + 3:                         # no thin strip of the ground between the equator and the cut
        out.append(Part(rrect(left - 1, y, 29, top, 0), role="solid", hole=True, name="strip", only="filled"))
    return out + [Part(half(r, way), name=name, inner=True, join=("globe", "equator", *{"west", "east"} - {name}), knock_d=half(r - 1.5, way)) for name, way in (("west", 0), ("east", 1))]


def star_high(n):
    """The star for a mark: a little smaller and higher, so that its right point stays."""
    q, x, y = S(n, (6.4, 7.6, 7.9), (8.6, 9.6, 10.1))
    pts = [(x + k * math.sin(i * math.pi / 5), y - k * math.cos(i * math.pi / 5)) for i in range(10) for k in [q * (0.47 if i % 2 else 1)]]
    return [Part(poly(pts, closed=True, r=0.3), name="star", fill=True, closed=True)]


def handset_low(n):
    """The handset for the warning triangle: a little smaller, so that its lower end stays whole below the mark."""
    kx, ky, b = S(n, 0.9, 1), S(n, 0.9, 0.92), n - 1.5
    parts = raw("Phone", n)
    parts[0].d = "".join(c + " ".join(fmt(1.5 + (v - 1.5) * kx if i % 2 == 0 else b - (b - v) * ky) for i, v in enumerate(a)) for c, a in _cmds(parts[0].d))
    return parts


def raised(base, dy, *names):
    """A symbol of the first part whose named parts, or all of them, stand dy pixels higher."""
    def draw(n):
        parts = raw(base, n)
        glyphs2.moved([q for q in parts if not names or q.name.startswith(names)], 0, -S(n, *dy))
        return parts
    return draw


def with_mark_above(base, kind):
    """A symbol whose room is at the upper right, such as the handset, with its mark there."""
    def draw(n):
        m = mark(n, kind, small=True)
        h = {"warn": S(n, 7, 9)}.get(kind, S(n, 5, 7))
        glyphs2.moved(m, 0, h + 2 - n)
        for q in m:
            if q.name == "cut round":
                q.corner = rrect(S(n, 12, 15), -9, 29, h, 0)
        return cut_back(ground(f"{base}/{kind}" if f"{base}/{kind}" in GROUNDS else base, n), m, tidy=True, **({"curve": 0} if kind == "warn" else {}))
    return draw


GROUNDS.update(Search=lens_high, MapPin=pin_left, Home=glyphs2.house, Message=raised("Message", (2, 2), "d"), Link=raised("Link", (2, 3)))
GROUNDS.update({"Globe": globe_high, "FavoriteStar": star_high, "Phone/warn": handset_low})
GROUNDS.update({f"Globe/{_kind}": functools.partial(globe_high, kind=_kind) for _kind in ("plus", "bang", "star", "sync", "right", "up")})
GROUNDS["Link/plus"] = raised("Link", (3, 3))
GROUNDS["Message/warn"] = raised("Message", (2, 3), "d")
GROUNDS.update({"Search/gear": lambda n: lens_high(n, True), "MapPin/gear": lambda n: pin_left(n, True)})
marks((("Server", "Link Play"), ("Settings", "Sync"), ("Search", "Settings Info Shield"), ("Shield", "Add Dismiss Settings Person Error Prohibited ArrowRight"), ("Note", "Add Edit People"),
       ("Book", "Dismiss Search Clock Star Information"), ("Bookmark", "Add Search"), ("Tag", "Add Edit Dismiss Search Lock Error"), ("Link", "Add Edit Settings Person"),
       ("Chat", "Checkmark Settings Lock Warning"), ("Comment", "Add Edit Dismiss Checkmark Link Error Lightning ArrowLeft ArrowRight"), 
       ("Phone", "Add Edit Dismiss Person Subtract ArrowRight"), ("Globe", "Add Sync Person Error Warning Star Prohibited Shield ArrowForward ArrowUp"),
       ("Location", "Add Dismiss Settings ArrowLeft ArrowRight ArrowUp"), ("Home", "Add Checkmark Person Heart"), ("Star", "Add Edit Dismiss Checkmark Settings Prohibited ArrowRight"),
       ("Calendar", "ArrowDown ArrowRight"), ("Mail", "List")), SAY3)
marks((("Call", "Add Dismiss Checkmark Warning Pause"),), SAY3, with_mark_above)


# ---------------------------------------------------------------- batch 4: marks on common objects
def bell_high(n):
    """The bell for a mark: above and to the left of it, so that the clapper stays whole."""
    x0, x1, by, clap = S(n, (2.5, 9.5, 9.5, (5, 11, 7, 13)), (2.5, 11.5, 12.5, (6, 14, 8, 16)))
    r = (x1 - x0) / 2
    return [Part(Path().M(x0, by).V(1.5 + r).A(r, x1, 1.5 + r).V(by).s(), name="bell", fill=True, join=("base",)), glyphs2.bar_h(x0 - 1, x1 + 1, by, "base", join=("bell",)),
            Part(rrect(*clap, 1), role="solid", name="clapper")]


def screen_high(n):
    """The monitor for a mark: its foot stands to the left, beside the mark."""
    b, foot, neck = S(n, ((1.5, 1.5, 14.5, 9.5), (3.5, 6.5, 14.5), (4, 10, 6, 14)), ((1.5, 1.5, 18.5, 12.5), (3.5, 8.5, 18.5), (5, 13, 7, 18)))
    return [bx(b, "screen", join=("neck",)), glyphs2.bar_h(*foot, "foot", join=("neck",)), sq(neck, "neck", inner=False, join=("foot", "screen"))]


def video_high(n):
    """The video camera for a mark: the lens stands above it."""
    b, lens = S(n, ((1.5, 1.5, 9.5, 10.5), [(11.5, 2.5), (14.5, 1.5), (14.5, 6.5), (11.5, 5.5)]), ((1.5, 1.5, 11.5, 13.5), [(13.5, 3.5), (18.5, 1.5), (18.5, 8.5), (13.5, 6.5)]))
    return [bx(b, "body"), Part(poly(lens, closed=True, r={1: 0.5, 2: 0.5}), name="lens", fill=True, closed=True)]


def microphone_left(n):
    cap, (cx, cy, r), stand, base = S(n, ((3.5, 1.5, 7.5, 8.5), (5.5, 6.5, 4), (10.5, 14.5), (3.5, 7.5)), ((4.5, 1.5, 8.5, 11.5), (6.5, 8.5, 5), (13.5, 18.5), (3.5, 9.5)))
    return [bx(cap, "capsule", 2.0), Part(arc(cx, cy, r, 0, 180), name="cradle", join=("stand",)), glyphs2.bar_v(cx, *stand, "stand", join=("base", "cradle")), glyphs2.bar_h(*base, stand[1], "base", join=("stand",))]


def funnel_left(n):
    pts = S(n, [(1.5, 1.5), (10.5, 1.5), (7.5, 5.5), (7.5, 13.5), (4.5, 11.5), (4.5, 5.5)], [(1.5, 1.5), (16.5, 1.5), (10.5, 8.5), (10.5, 17.5), (7.5, 15.5), (7.5, 8.5)])
    return [Part(poly(pts, closed=True, r={0: 0.5, 1: 0.5}), name="funnel", fill=True, closed=True)]


def beaker_left(n):
    """The beaker for a mark: a narrower one to the left, so that some of its right shoulder stays."""
    (a, b), neck, (x0, x1), side, (r0, r1) = S(n, ((4.5, 7.5), 5.5, (1.5, 10.5), 12, (3.5, 8.5)), ((5.5, 9.5), 6.5, (1.5, 13.5), 15, (4.5, 10.5)))
    e = n - 1.5
    return [Part(poly([(a, 1.5), (a, neck), (x0, side), (x0, e), (x1, e), (x1, side), (b, neck), (b, 1.5)], r={2: 1, 3: 0.5, 4: 0.5, 5: 1}), name="flask", fill=True, join=("rim",)), glyphs2.bar_h(r0, r1, 1.5, "rim", join=("flask",))]


def nine(n, small=False):
    """The clock for a mark: at nine, so that both hands stand clear of the mark."""
    r = (n - 3) / 2
    return [Part(circle(n / 2, n / 2, r), name="face", fill=True, closed=True), Part(poly(S(n, [(7.5, 3.5), (7.5, 6.5 if small else 7.5), (4.5, 6.5 if small else 7.5)], [(9.5, 4.5), (9.5, 9.5), (5.5, 9.5)])), name="hands", inner=True)]


def info_left(n):
    r, stem, dot = (n - 3) / 2, *S(n, ((5, 7, 7, 12), (6, 5, 1)), ((7, 9, 9, 15), (8, 6, 1)))
    return [Part(circle(n / 2, n / 2, r), name="ring", fill=True, closed=True), Part(rrect(*stem, 1), role="solid", inner=True, name="stem"), Part(circle(*dot), role="solid", inner=True, name="dot")]


def warning_left(n):
    tri, stem, dot = S(n, ([(6.5, 1.5), (11.5, 13.5), (1.5, 13.5)], (6, 7, 7, 9), (6, 11, 7, 12)), ([(8, 1.5), (14.5, 17.5), (1.5, 17.5)], (7, 8, 9, 12), (7, 14, 9, 16)))
    return [Part(poly(tri, closed=True, r=0.5), name="tri", fill=True, closed=True), sq(stem, "stem"), sq(dot, "dot")]


def robot_high(n):
    """The robot for a mark: both eyes above it."""
    b, e0, e1, m, mast, ear = S(n, ((3.5, 3.5, 12.5, 12.5), (5, 5, 7, 7), (9, 5, 11, 7), (5.5, 6.5, 9.5), (7, 1, 9, 3), (6.5, 9.5)), ((3.5, 4.5, 15.5, 16.5), (6, 7, 8, 9), (11, 7, 13, 9), (6.5, 8.5, 12.5), (9, 1, 10, 4), (8.5, 12.5)))
    return [bx(b, "head", 1.0, join=("mast",)), sq(e0, "eye0"), sq(e1, "eye1"), glyphs2.il(*m, "mouth"), sq(mast, "mast", inner=False, join=("head",)), glyphs2.bar_v(1.5, *ear, "ear")]


def target_high(n):
    """The target for a mark: above and to the left of it, a disc in a ring."""
    c, r = S(n, (5.5, 4), (7.5, 6))
    middle = Part(circle(c, c, S(n, 1.5, 2.5)), role="solid", name="centre", inner=True)
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True), middle]


def flag_high(n):
    """The flag for a mark: the cloth above it."""
    x, y, k, e = S(n, (13.5, 5.5, 11.5, 14.5), (17.5, 7.5, 14.5, 18.5))
    return [Part(Path().M(2.5, y).V(e).s(), name="pole", join=("flag",)), Part(poly([(2.5, 1.5), (x, 1.5), (k, (1.5 + y) / 2), (x, y), (2.5, y)], closed=True), name="flag", fill=True, closed=True, join=("pole",))]


def camera_left(n):
    parts = ground("Camera", n)
    parts[1].d = circle(*S(n, (6, 8, 1.5), (7.5, 10.5, 2)))
    return parts


def smile_left(n):
    parts = [p for p in raw("Emoji", n) if p.name != "smile"]
    return parts + [Part(arc(*S(n, (8, 8, 3.5), (10, 10, 4.5)), 110, 170), name="smile", inner=True)]


def without(base, *names):
    return lambda n: [p for p in raw(base, n) if p.name not in names]


GROUNDS.update(Ringer=bell_high, DeviceMonitorNoPic=screen_high, Video=video_high, Microphone=microphone_left, Filter=funnel_left, Beaker=beaker_left, Clock=nine, Info=info_left, Warning=warning_left, Robot=robot_high,
               Bullseye=target_high, Flag=flag_high, Emoji=smile_left, AllApps=without("AllApps", "t11"), ViewDashboard=without("ViewDashboard", "p3"))
GROUNDS["AllApps/gear"] = lambda n: [bx(b, f"t{i}") for i, b in enumerate(S(n, ((1.5, 1.5, 6.5, 6.5), (9.5, 1.5, 14.5, 6.5), (1.5, 9.5, 6.5, 14.5)), ((1.5, 1.5, 7.5, 7.5), (12.5, 1.5, 18.5, 7.5), (1.5, 12.5, 7.5, 18.5))))]
GROUNDS["Building/person"] = lambda n: [p for p in ground("Building", n) if p.name != "door"]
GROUNDS["Pause/gear"] = lambda n: [bx(b, f"bar{i}") for i, b in enumerate(S(n, ((2.5, 1.5, 5.5, 14.5), (9.5, 1.5, 12.5, 14.5)), ((2.5, 1.5, 6.5, 18.5), (12.5, 1.5, 16.5, 18.5))))]
GROUNDS["Play/gear"] = lambda n: [Part(poly(S(n, [(1.5, 1.5), (7.5, 7.5), (1.5, 13.5)], [(1.5, 1.5), (9.5, 9.5), (1.5, 17.5)]), closed=True, r=0.5), name="tri", fill=True, closed=True)]
GROUNDS["Lightbulb/person"] = lambda n: glyphs2.moved(raw("Lightbulb", n), S(n, -2, 0))
GROUNDS.update({"Camera/pencil": camera_left, "Clock/lock": lambda n: nine(n, True)})
SAY4 = {_h: (_b, _s) for _h, _b, _s in (
    ("Text", "Text", "text"), ("Flag", "Flag", "a flag"), ("Alert", "Ringer", "an alert"), ("Checkbox", "Checkbox", "a check box"), ("Checkmark", "CheckMark", "a tick"), ("Circle", "CircleRing", "a circle"),
    ("Desktop", "DeviceMonitorNoPic", "the computer"), ("Laptop", "DeviceLaptopNoPic", "a laptop"), ("Cube", "Cube", "a cube"), ("Box", "Package", "a box"), ("Building", "Building", "a building"),
    ("Clock", "Clock", "the clock"), ("Video", "Video", "a video"), ("Mic", "Microphone", "the microphone"), ("Camera", "Camera", "the camera"), ("Save", "Save", "a saved file"), ("Print", "Print", "a printer"),
    ("Filter", "Filter", "a filter"), ("Money", "Money", "money"), ("Receipt", "Receipt", "a receipt"), ("Emoji", "Emoji", "an emoji"), ("Agents", "Agents", "an agent"),
    ("Apps", "AllApps", "the apps"), ("Beaker", "Beaker", "an experiment"), ("Board", "ViewDashboard", "a board"), ("Bot", "Robot", "a bot"), ("Briefcase", "Work", "work"),
    ("Copy", "Copy", "a copy"), ("Delete", "Delete", "the bin"), ("Filmstrip", "Movies", "a film"), ("Lightbulb", "Lightbulb", "an idea"), ("Notepad", "Memo", "a notepad"),
    ("Navigation", "GlobalNavButton", "the menu"), ("Send", "Send", "a message to send"), ("Sticker", "Sticker2", "a sticker"), ("Target", "Bullseye", "a target"), ("Document", "Document", "a document"), ("TV", "TVMonitor", "the television"),
    ("Play", "Play", "playing"), ("Pause", "Pause", "a pause"), ("Info", "Info", "information"), ("History", "History", "the history"), ("Radar", "Radar", "the radar"), ("Warning", "Warning", "a warning"))}
marks((("Text", "Add"), ("Flag", "Clock"), ("Alert", "Settings"), ("Checkbox", "Person Warning ArrowRight"), ("Checkmark", "Lock"), ("Circle", "Edit"), ("Desktop", "Edit ArrowDown ArrowRight"),
       ("Laptop", "Dismiss Settings Person"), ("Cube", "Add Checkmark"), ("Box", "Edit ArrowLeft ArrowUp"), ("Building", "Checkmark People"), ("Clock", "Dismiss Lock Warning Pause"),
       ("Video", "Add Settings Sync Link People Prohibited"), ("Mic", "Settings Link"), ("Camera", "Edit"), ("Save", "Search Sync ArrowRight"), ("Print", "Add"), ("Filter", "Add Dismiss"),
       ("Receipt", "Add Search Play"), ("Emoji", "Add"), ("Apps", "Settings Shield"), ("Beaker", "Add Dismiss Edit Settings"),
       ("Board", "Heart"), ("Bot", "Add"), ("Briefcase", "Person Search"), ("Copy", "Add ArrowRight"), ("Delete", "Dismiss"), ("Filmstrip", "Play ArrowUp"), ("Lightbulb", "Checkmark Person"),
       ("Notepad", "Edit Person"), ("Navigation", "Person Play"), ("Send", "Clock Copy Person"), ("Target", "Add Dismiss Edit"), ("Document", "ArrowDown ArrowLeft ArrowRight ArrowUp"), ("TV", "ArrowRight"),
       ("Play", "Settings"), ("Pause", "Settings"), ("Info", "Shield"), ("History", "Dismiss"), ("Radar", "Checkmark"), ("Warning", "Shield")), SAY4)


import more_layout  # noqa: E402,F401  the symbols of the later batches, which use what stands above
import more_struck  # noqa: E402,F401
import more_arrows  # noqa: E402,F401
import more_text  # noqa: E402,F401
import more_shapes  # noqa: E402,F401
import more_marks  # noqa: E402,F401
import more_multiple  # noqa: E402,F401
import more_grounds  # noqa: E402,F401
import more_tables  # noqa: E402,F401
import more_code  # noqa: E402,F401
import more_things  # noqa: E402,F401
import more_pairs  # noqa: E402,F401
import more_letters  # noqa: E402,F401
import more_off  # noqa: E402,F401
import more_frames  # noqa: E402,F401
import more_known  # noqa: E402,F401
import more_inside  # noqa: E402,F401
import more_ways  # noqa: E402,F401
import more_rooms  # noqa: E402,F401
import more_lines  # noqa: E402,F401
import more_kits  # noqa: E402,F401
import more_nodes  # noqa: E402,F401
import more_hints  # noqa: E402,F401
import more_house  # noqa: E402,F401
import more_states  # noqa: E402,F401
import more_again  # noqa: E402,F401
import more_words  # noqa: E402,F401
import more_objects  # noqa: E402,F401
import more_places  # noqa: E402,F401
import more_day  # noqa: E402,F401
import more_wild  # noqa: E402,F401
import more_sorts  # noqa: E402,F401
import more_signs  # noqa: E402,F401
import more_turns  # noqa: E402,F401
import more_plain  # noqa: E402,F401
import more_kinds  # noqa: E402,F401
import more_crafts  # noqa: E402,F401
import more_desk  # noqa: E402,F401
import more_teams  # noqa: E402,F401
import more_twins  # noqa: E402,F401
import more_roads  # noqa: E402,F401
import more_goods  # noqa: E402,F401
import more_mute  # noqa: E402,F401
import more_simple  # noqa: E402,F401
import more_mixed  # noqa: E402,F401
import more_joined  # noqa: E402,F401
import more_simpler  # noqa: E402,F401
import more_simplest  # noqa: E402,F401
import more_fresh  # noqa: E402,F401
import more_dark  # noqa: E402,F401
import more_spare  # noqa: E402,F401
import more_fair  # noqa: E402,F401
import more_clear  # noqa: E402,F401
import more_sparks  # noqa: E402,F401
import more_cards  # noqa: E402,F401
import more_dials  # noqa: E402,F401
import more_backs  # noqa: E402,F401
import more_silent  # noqa: E402,F401
import more_loads  # noqa: E402,F401
import more_halves  # noqa: E402,F401
import more_rests  # noqa: E402,F401
import more_pairings  # noqa: E402,F401
import more_grounded  # noqa: E402,F401
import more_scenes  # noqa: E402,F401
import more_muted  # noqa: E402,F401
import more_kept  # noqa: E402,F401
import more_marked  # noqa: E402,F401
import more_footed  # noqa: E402,F401
import more_worded  # noqa: E402,F401
import more_plained  # noqa: E402,F401
import more_topped  # noqa: E402,F401
import more_whole  # noqa: E402,F401
import more_handy  # noqa: E402,F401
import more_opened  # noqa: E402,F401
import more_driven  # noqa: E402,F401
import more_twofold  # noqa: E402,F401
import more_thirds  # noqa: E402,F401
import more_ninths  # noqa: E402,F401
import more_fourths  # noqa: E402,F401
import more_fifthsets  # noqa: E402,F401
import more_openings  # noqa: E402,F401
import more_sixfold  # noqa: E402,F401
import more_sevenfold  # noqa: E402,F401
import more_eightfold  # noqa: E402,F401
import more_ninefold  # noqa: E402,F401
import more_tenfold  # noqa: E402,F401
import more_elevenfold  # noqa: E402,F401
import more_twelvefold  # noqa: E402,F401
import more_thirteenfold  # noqa: E402,F401
import more_fourteenfold  # noqa: E402,F401
import more_fifteenfold  # noqa: E402,F401
import more_sixteenfold  # noqa: E402,F401
import more_raised  # noqa: E402,F401
import more_ending  # noqa: E402,F401
import more_lasting  # noqa: E402,F401
import more_worldly  # noqa: E402,F401
import more_remaining  # noqa: E402,F401
import more_hundredth  # noqa: E402,F401
import more_secondround  # noqa: E402,F401
import more_lastones  # noqa: E402,F401
import more_finalround  # noqa: E402,F401
import more_wayhome  # noqa: E402,F401
import more_atlast  # noqa: E402,F401


# ---------------------------------------------------------------- direction
# A family flips as one, as in the first part (export.py): lists, the parts of a page or a window at its left or right side,
# answers, what is sent, and a mark on a symbol that flips. A symbol drawn with mirror=True says so itself. What is turned on
# its side (90, 270) runs from top to bottom, so it stays, and so does a symbol with a mark that reads one way only: a tick, a
# clock, a pencil, a lens or the arrows of a sync would be wrong in the mirror, and a list is a list from either side.
READING_ORDER = re.compile(r"(?!.*(90|270)|.*(Checkmark|Clock|Edit|Search|Sync)$)(.*List(?!en)|Panel(Left|Right|SquareRight)|WindowColumnOneFourth|TableFreezeColumn|LocationAdd(Left|Right)|"
                           r"Send|(Mail|Chat)ArrowDoubleBack|DocumentQueue|SeatAdd|OpenOff)")
for _name, _entry in MORE.items():
    _entry["mirror"] = _entry["mirror"] or bool(READING_ORDER.match(_name))
