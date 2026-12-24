"""The second part of the set: a headset, a printer, a paper clip, a signature and other things of a desk as marks, the forty-first batch."""
from core import Path, poly
from glyphs2 import S
from more import glyph, with_mark
from more_arrows import RA, RFA
from more_marks import block, box, line, mark_kind


@mark_kind("headset", "Support", "help with {}")
def _(n, b):
    w, h, k = S(n, (9, 7, 3), (11, 10, 5))
    x, y, r = b - w, b - h, w / 2 - 0.5
    return [line(Path().M(x + 0.5, b - k).L(x + 0.5, y + 0.5 + r).A(r, b - 0.5, y + 0.5 + r).L(b - 0.5, b - k), "band", "left", "right"), block(box(x, b - k, x + S(n, 2, 3), b, 0.5), "left", "band"),
            block(box(b - S(n, 2, 3), b - k, b, b, 0.5), "right", "band")]


@mark_kind("printer", "Print", "print {}")
def _(n, b):
    w, h, k, q = S(n, (9, 9, 3, 2), (12, 11, 3, 3))
    x, y = b - w, b - h
    m = y + S(n, 3, 4)
    return [line(poly([(x + q + 0.5, m), (x + q + 0.5, y + 0.5), (b - q - 0.5, y + 0.5), (b - q - 0.5, m)]), "paper", "case"), block(box(x, m, b, b - 2, 0.5), "case", "paper"),
            block(box(x + q + 0.5, b - k - 0.5, b - q - 0.5, b - 0.5), "sheet round", hole=True), line(box(x + q + 0.5, b - k - 0.5, b - q - 0.5, b - 0.5), "sheet", "case", closed=True)]


@mark_kind("clip", "Attach", "something attached to {}")
def _(n, b):
    """A bent wire that stands upright."""
    w, h = S(n, (6, 8), (7, 10))
    x, y = b - w + 0.5, b - h + 0.5
    r, q = (w - 1) / 2, (w - 3) / 2
    return [line(Path().M(b - 0.5, y + 2).L(b - 0.5, b - 0.5 - r).A(r, x, b - 0.5 - r).L(x, y + q).A(q, x + 2 * q, y + q).L(x + 2 * q, b - S(n, 2, 1.5) - r), "wire")]


@mark_kind("signed", "Signature", "the signature under {}")
def _(n, b):
    x, y = b - S(n, 8.5, 10.5), b - 3.5
    pts = [(x + p, y - q) for p, q in S(n, ((0, 0), (3, 3), (3, 0), (5, 2), (6, 1), (8, 1)), ((0, 0), (4, 4), (4, 0), (7, 3), (9, 1), (10, 1)))]
    return [line(poly(pts), "name"), line(poly([(x, b - 0.5), (b - 0.5, b - 0.5)]), "rule")]


for _name, _base, _kind, _say in (
        ("PersonSupport", "Contact", "headset", "a person who helps"), ("CalendarAssistant", "Calendar", "headset", "help with the calendar"), ("DocumentPrint", "PagePlain", "printer", "print a document"), ("MailAttach", "Mail", "clip", "a mail with something attached"), ("DocumentSignature", "Page", "signed", "sign a document")):
    glyph(_name, _say, styles=RA if _name in ("DocumentPrint", "CalendarAssistant") else RFA, offcentre=True)(with_mark(_base, _kind))
