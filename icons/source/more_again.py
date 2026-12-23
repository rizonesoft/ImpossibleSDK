"""The second part of the set: marks on what the latest batches drew, and the grounds that they needed, the twenty-ninth batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import GROUNDS, glyph, marks, raw
from more_arrows import RFA
from more_nodes import wire

RF = ("regular", "filled")


@glyph("BoxMultiple", "more than one box", styles=RF)
def boxes(n):
    a, y = S(n, (11.5, 4.5), (14.5, 5.5))
    e = n - 1.5
    return [bx((1.5, y, a, e), "box", 0.5), Part(poly([(2.5, y + 3), (a - 1, y + 3)]), name="lid", inner=True), wire("behind", (y, 1.5), (e, 1.5), (e, n - y), r=0.5)]


@glyph("HeartPulse", "the beat of a heart", styles=RFA)
def beating(n):
    y, x = S(n, (6.5, (4.5, 6.5, 8.5, 9.5, 11.5)), (8.5, (5.5, 8.5, 10.5, 12.5, 14.5)))
    k = S(n, 2, 3)
    return [*raw("Heart", n), Part(poly([(x[0], y), (x[1] - k + 1, y), (x[1], y - k), (x[1], y + k), (x[1] + k, y), (x[4], y)], r=0), name="pulse", inner=True, acc=True)]


def checked_text(n):
    """Lines of text; the last stands on the wave that a word with a mistake gets."""
    e = n - 1.5
    y = S(n, (2.5, 6.5), (3.5, 8.5))
    k, b = S(n, (2, 12.5), (2, 14.5))
    pts = [(1.5 + i * k, b - (i % 2) * k) for i in range(5)]
    return [wire("l0", (1.5, y[0]), (e, y[0])), wire("l1", (1.5, y[1]), (e, y[1])), Part(poly(pts, r=0), name="wave")]


GROUNDS["TextGrammar"] = checked_text


def two_bars(n):
    """The chart for a mark: its first two bars, slim enough to stay whole."""
    return [sq(b, f"b{i}", inner=False) for i, b in enumerate(S(n, ((1, 6, 4, 15), (5, 1, 8, 15)), ((1, 8, 5, 19), (6, 1, 10, 19))))]


GROUNDS.update({"DataBarVertical/plus": two_bars, "DataBarVertical/down": two_bars})


@glyph("Collections", "a collection", styles=RF)
def collection(n):
    e = n - 1.5
    return [bx((1.5, S(n, 6.5, 7.5), e, e), "front", 0.5), wire("l0", (3.5, 4.5), (n - 3.5, 4.5)), wire("l1", (4.5, 1.5), (n - 4.5, 1.5))]


@glyph("DeskMultiple", "more than one desk", styles=("regular",))
def desks(n):
    e, x = n - 1.5, S(n, 2.5, 3.5)
    ys = S(n, ((2.5, 6.5), (9.5, 13.5)), ((2.5, 7.5), (12.5, 17.5)))
    return [q for i, (a, b) in enumerate(ys) for q in (wire(f"top{i}", (1.5, a), (e, a), join=(f"l{i}", f"r{i}")), wire(f"l{i}", (x, a), (x, b), join=(f"top{i}",)), wire(f"r{i}", (n - x, a), (n - x, b), join=(f"top{i}",)))]


SAY29 = {h: (h, s) for h, s in (
    ("BoxMultiple", "the boxes"), ("DataBarVertical", "a chart"), ("TextGrammar", "the grammar of a text"), ("Backpack", "the backpack"), ("Collections", "a collection"),
    ("LayoutColumnTwo", "two columns"), ("Password", "a password"), ("TableCellCenter", "the middle cell"), ("MailInbox", "the inbox"), ("ProjectionScreenText", "the projection screen"),
    ("Document", "a document"), ("DeskMultiple", "the desks"), ("ColumnTriple", "three columns"), ("ContentViewGallery", "parts of a view"))}
ROWS29 = (("BoxMultiple", "Checkmark Search ArrowLeft ArrowRight"), ("DataBarVertical", "Add ArrowDown"), ("TextGrammar", "ArrowLeft ArrowRight Checkmark Dismiss Error Lightning"),
          ("Backpack", "Add"), ("Collections", "Add"), ("LayoutColumnTwo", "Edit"), ("Password", "Clock"),
          ("TableCellCenter", "Edit"), ("MailInbox", "ArrowRight ArrowUp"), ("ProjectionScreenText", "Sparkle"), ("Document", "Toolbox"),
          ("DeskMultiple", "Checkmark"), ("ColumnTriple", "Edit"), ("ContentViewGallery", "Lightning"))
marks(ROWS29, SAY29)
