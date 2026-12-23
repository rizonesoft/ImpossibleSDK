"""The second part of the set: a paint brush, teams, a page with a table and more, each with a mark, the forty-second batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, sq
from more import GROUNDS, glyph, with_mark
from more_arrows import RA, RFA, arrow
from more_marks import block, box, mark_kind
from more_nodes import wire


@mark_kind("card", "Card", "a card in {}")
def _(n, b):
    w, h = S(n, (9, 6), (12, 8))
    return [block(box(b - w, b - h, b, b, 1.0), "case"), block(box(b - w, b - h + 2, b, b - h + S(n, 3, 4)), "stripe", hole=True)]


def paint_brush(n):
    """The handle to the upper right and the hair at the lower left, so that the mark has its corner."""
    a, b, c, d = S(n, (12.5, 1.5, 6.5, 7.5), (16.5, 1.5, 8.5, 9.5))
    e = n - S(n, 2, 3)
    return [wire("handle", (a, b), (c, d), join=("hair",)), Part(Path().M(c + 0.5, d + 1.5).L(c - 1.5, d - 0.5).L(1.5 + S(n, 0.5, 1), d + S(n, 2, 3)).L(1.5, e).L(c - 2, e).Z().s(), role="solid", name="hair", join=("handle",))]


def rising(n):
    """The rise in the upper part, with its arrowhead."""
    return arrow(S(n, [(1.5, 8.5), (5.5, 4.5), (7.5, 6.5), (12.5, 1.5)], [(1.5, 10.5), (6.5, 5.5), (9.5, 8.5), (16.5, 1.5)]), 3)


def table_page(n):
    x0, x1, y, m = S(n, (2.5, 13.5, 5.5, 5.5), (2.5, 17.5, 6.5, 7.5))
    z = S(n, 8.5, 11.5)
    return [bx((x0, 1.5, x1, n - 1.5), "page", 1.0, join=("row0", "row1", "column")), *[wire(f"row{i}", (x0, v), (x1, v), inner=True, join=("page", "column")) for i, v in enumerate((y, z))],
            wire("column", (m, y), (m, n - 1.5), inner=True, join=("page", "row0", "row1"))]


GROUNDS.update(PaintBrush=paint_brush, ArrowTrendingHigh=rising, PageTable=table_page)
for _name, _base, _kind, _say, _styles in (
        ("DocumentContract", "PagePlain", "signed", "a contract", RFA), ("PeopleTeamAdd", "Group", "plus", "add to the team", RFA), ("PeopleTeamDelete", "Group", "x", "take away the team", RFA),
        ("PaintBrushArrowDown", "PaintBrush", "down", "take the style", RA), ("PaintBrushArrowUp", "PaintBrush", "up", "give the style", RA), ("PaintBrushSubtract", "PaintBrush", "minus", "take the style away", RA), ("ArrowTrendingSettings", "ArrowTrendingHigh", "gear", "settings of a rise", RA),
        ("ArrowTrendingSparkle", "ArrowTrendingHigh", "sparkle", "a rise that was found for you", RA), ("DocumentTableCheckmark", "PageTable", "check", "a table that is right", RFA),
        ("DocumentTableSearch", "PageTable", "search", "search in a table", RFA), ("DocumentTableArrowRight", "PageTable", "right", "on to the table", RFA),
        ("WalletCreditCard", "Wallet", "card", "a card in the wallet", RFA)):
    glyph(_name, _say, styles=_styles, offcentre=True, mirror=_kind == "right")(with_mark(_base, _kind))


@glyph("AppFolderHint", "a place for programs", styles=RA)
def folder_hint(n):
    e, k, a, b = S(n, (14.5, 2, 5, 9), (18.5, 3, 5, 12))
    q, m = S(n, (4.5, 6.5), (5.5, 8.5))
    corners = [Part(poly([(x, y + (q - 1.5) * j), (x, y), (x + (q - 1.5) * i, y)], r=1.0), name=f"corner{x}{y}") for x, i in ((1.5, 1), (e, -1)) for y, j in ((1.5, 1), (e, -1))]
    sides = [wire(f"side{i}{v}", *((((m, v), (n - m, v)) if i else ((v, m), (v, n - m))))) for i in (0, 1) for v in (1.5, e)]
    return [*corners, *sides, *[sq((x, y, x + k, y + k), f"app{x}{y}", acc=True) for x in (a, b) for y in (a, b)]]
