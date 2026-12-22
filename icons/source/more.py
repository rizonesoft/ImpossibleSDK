"""Impossible Symbols, the second part: symbols with a name and no code point (more-symbols.csv).

One definition per symbol and grid, built from the same parts and held to the same gates as glyphs2.py."""
import functools
import math
import sys
from pathlib import Path as FilePath

sys.path.insert(0, str(FilePath(__file__).resolve().parent))
import glyphs2
from core import Part, Path, circle, poly, rrect
from cutback import cut_back
from glyphs2 import S, badge, bx, gear_badge, il, post, px, raw, rule, sq

MORE = {}
glyph = functools.partial(glyphs2.glyph, into=MORE)
R, RF, RA, RFA = ("regular",), ("regular", "filled"), ("regular", "accent"), ("regular", "filled", "accent")


# ---- marks
def mark(n, kind):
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
        w = 8
        x0, y0, r = b - w, b - S(n, 7, 8), w / 4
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
        shape.corner = poly([(b - k, b), (b, b - k), (29, b - k), (29, 29), (b - k, 29)], closed=True)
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
        w, h, k = S(n, (9, 7, 2), (11, 10, 3))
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
    return lambda n: cut_back(GROUNDS[base](n) if base in GROUNDS else raw(base, n), mark(n, kind), tidy=True)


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
