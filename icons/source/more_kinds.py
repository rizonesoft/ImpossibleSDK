"""The second part of the set: a cube, a frame to fill in, a disk, a pill and other things as marks for the lower right corner, the thirty-ninth batch."""
import math

from core import Path, poly
from glyphs2 import S
from more import glyph, with_mark
from more_marks import block, box, line, mark_kind

RFA, RA = ("regular", "filled", "accent"), ("regular", "accent")


@mark_kind("cube", "Cube", "a thing in {}")
def _(n, b):
    w, h, k = S(n, (9, 9, 2), (11, 11, 2))
    x0, x1, c, t, f = b - w + 0.5, b - 0.5, b - w / 2, b - h + 0.5, b - 0.5
    return [line(poly([(c, t), (x1, t + k), (x1, f - k), (c, f), (x0, f - k), (x0, t + k)], closed=True), "shield", "edges", "edge", closed=True),
            line(poly([(x0, t + k), (c, t + 2 * k), (x1, t + k)]), "edges", "shield", "edge"), line(poly([(c, t + 2 * k), (c, f)]), "edge", "shield", "edges")]


@mark_kind("dashed", "Template", "{} to fill in")
def _(n, b):
    w, h, k, q = S(n, (9, 7, 2, 2), (11, 9, 3, 2))
    x0, y0, x1, y1 = b - w + 0.5, b - h + 0.5, b - 0.5, b - 0.5
    c, m = (x0 + x1) / 2, (y0 + y1) / 2
    corners = [line(poly([(x, y + (q if y == y0 else -q)), (x, y), (x + (k if x == x0 else -k), y)], r=0.5), f"corner{i}") for i, (x, y) in enumerate(((x0, y0), (x1, y0), (x0, y1), (x1, y1)))]
    return [*corners, *[block(box(c - 0.5, y - 0.5, c + 0.5, y + 0.5), f"dash{y}") for y in (y0, y1)], *([] if n == 16 else [block(box(x - 0.5, m - 0.5, x + 0.5, m + 0.5), f"dash{x}") for x in (x0, x1)])]


@mark_kind("pill", "Pill", "medicine for {}")
def _(n, b):
    """At 45 degrees, one half solid."""
    k, w = S(n, (4, 3), (6, 4))
    x, y = b - 0.5 - k - w, b - 0.5
    pts = [(x, y - w), (x + k, y - w - k), (x + k + w, y - k), (x + w, y)]
    mid = [((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2), ((pts[2][0] + pts[3][0]) / 2, (pts[2][1] + pts[3][1]) / 2)]
    return [line(poly(pts, closed=True, r=S(n, 1.5, 2)), "shield", "half", closed=True), block(poly([mid[0], pts[1], pts[2], mid[1]], closed=True, r=0.5), "half", "shield")]


@mark_kind("disk", "Save", "save {}")
def _(n, b):
    w, q = S(n, (8, 2), (10, 3))
    x, y, c = b - w, b - w, b - w / 2
    return [line(poly([(x + 0.5, y + 0.5), (b - 2.5, y + 0.5), (b - 0.5, y + 2.5), (b - 0.5, b - 0.5), (x + 0.5, b - 0.5)], closed=True, r=1.0), "disk", "label", "slide", closed=True),
            block(box(c - q, b - S(n, 3, 4), c + q, b), "label", "disk"), block(box(c - q, y, c + q - 1, y + 3), "slide", "disk")]


@mark_kind("place", "Location", "a place in {}")
def _(n, b):
    r = S(n, 3, 4)
    c, h = b - r - 0.5, S(n, 9, 12)
    y = b - h + r + 0.5
    q = r * r / (b - 0.5 - y)      # where a line from the tip touches the crown
    p = math.sqrt(r * r - q * q)
    return [line(Path().M(c - p, y + q).A(r, c + p, y + q, large=1).L(c, b - 0.5).Z(), "shield", closed=True), block(box(c - 0.5, y - 0.5, c + 0.5, y + 0.5), "hole")]


@mark_kind("bars", "DataBar", "how much {}")
def _(n, b):
    hs = S(n, (3, 5, 7), (4, 6, 8))
    return [block(box(b - (3 - i) * 3 + 1, b - h, b - (3 - i) * 3 + 3, b), f"bar{i}") for i, h in enumerate(hs)]


@mark_kind("chest", "Archive", "put {} away")
def _(n, b):
    w, h, k = S(n, (9, 7, 2), (12, 9, 3))
    return [block(box(b - w, b - h, b, b - h + 2, 0.5), "lid", "case"), line(poly([(b - w + 1.5, b - h + 2), (b - w + 1.5, b - 0.5), (b - 1.5, b - 0.5), (b - 1.5, b - h + 2)], r=0.5), "case", "lid"),
            line(poly([(b - w / 2 - k / 2, b - h + S(n, 4.5, 5.5)), (b - w / 2 + k / 2, b - h + S(n, 4.5, 5.5))]), "grip")]


for _name, _base, _kind, _say in (
        ("DocumentCube", "Page", "cube", "a thing in a document"), ("CloudCube", "Cloud", "cube", "a thing in the cloud"),
        ("BookTemplate", "Dictionary", "dashed", "a book to fill in"), ("CalendarTemplate", "Calendar", "dashed", "a calendar to fill in"), ("MailTemplate", "Mail", "dashed", "a mail to fill in"),
        ("DocumentPill", "PagePlain", "pill", "a prescription"), ("PersonPill", "Contact", "pill", "medicine for a person"),
        ("DocumentSave", "PagePlain", "disk", "save a document"), ("GlobeLocation", "Globe", "place", "a place in the world"), ("MailDataBar", "Mail", "bars", "how much mail"),
        ("CloudArchive", "Cloud", "chest", "put away in the cloud"),
        ("DocumentTextClock", "PagePlain", "clock", "when a text was written"), ("DocumentTextLink", "PagePlain", "link", "a link to a text"), ("DocumentTextToolbox", "PagePlain", "kit", "tools for a text")):
    glyph(_name, _say, styles=RA if _name == "GlobeLocation" else RFA, offcentre=True)(with_mark(_base, _kind))
