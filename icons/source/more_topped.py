"""The second part of the set: what is shared, played and carried, the seventy-fourth batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


@glyph("OptionsSpeaker", "set the sound", styles=RA)
def options(n):
    e = n - 1.5
    b, y, r, x = S(n, (9.5, 9.5, 2, 13.5), (10.5, 13, 2.5, 16.5))
    c = (1.5 + b) / 2
    return [bx((1.5, 1.5, b, e), "speaker", 1.0), ring(c, y, r, "cone"), sq((c - S(n, 0.5, 1), S(n, 4, 5), c + S(n, 0.5, 1), S(n, 5, 7)), "tweeter"), wire("rail", (x, 1.5), (x, e), acc=True, join=("knob",)), sq((x - 1.5, S(n, 5, 6), x + 1.5, S(n, 8, 9)), "knob", acc=True, r=0.5, join=("rail",))]


@glyph("DatabaseStack", "data on data", styles=RA)
def datastack(n):
    a, b = 2.5 if n == 16 else 3.5, n - (2.5 if n == 16 else 3.5)
    out = [bx((a, 1.5, b, S(n, 4.5, 5.5)), "top", S(n, 1.5, 2.0), acc=True)]
    for i, y in enumerate(S(n, (6.5, 11.5), (8.5, 14.5))):
        out.append(Part(poly([(a, y), (a, y + S(n, 3, 4)), (b, y + S(n, 3, 4)), (b, y)], r={1: S(n, 1.5, 2.0), 2: S(n, 1.5, 2.0)}), name=f"ring{i}"))
    return out


def grid(n, *rows):
    e = n - 1.5
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    lines = {"r0": ((1.5, a), (e, a)), "r1": ((1.5, b), (e, b)), "c0": ((a, 1.5), (a, e)), "c1": ((b, 1.5), (b, e))}
    return [bx((1.5, 1.5, e, e), "table", 1.0, join=rows)] + [wire(r, *lines[r], join=("table",) + tuple(q for q in rows if q[0] != r[0])) for r in rows]


@under("TableArrowRepeatAll", "again", "do the table again")
def tablerepeat(n):
    return grid(n, "r0", "c0")


@under("TableCellCenterArrowRepeatAll", "again", "do the rows between again")
def cellrepeat(n):
    return grid(n, "r0", "r1")


@under("TableColumnTopBottomArrowRepeatAll", "again", "do the column again")
def columnrepeat(n):
    return grid(n, "c0", "c1")


@under("NotebookArrowCurveDown", "down", "take the notebook down")
def notebook(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    e = n - 1.5
    ys = S(n, (4.5, 7.5, 10.5), (5.5, 9.5, 13.5))
    return [bx((a, 1.5, b, e), "book", 1.0, join=("ring0", "ring1", "ring2"))] + [wire(f"ring{i}", (a - S(n, 2, 2), y), (a + S(n, 2, 2), y), join=("book",)) for i, y in enumerate(ys)] + [wire("title", (S(n, 7.5, 9.5), S(n, 4.5, 5.5)), (S(n, 9.5, 12.5), S(n, 4.5, 5.5)))]


@under("TagLockAccent", "lock", "a tag that stays as it is")
def taglock(n):
    c = S(n, 7.5, 9.5)
    e = n - 1.5
    return [Part(poly([(1.5, 1.5), (c, 1.5), (e, S(n, 8.5, 10.5)), (S(n, 8.5, 10.5), e), (1.5, c)], closed=True, r=1.0), name="tag"), dot(S(n, 5, 6), S(n, 5, 6), 1, "hole")]
