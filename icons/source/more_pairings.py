"""The second part of the set: simple grounds under a mark of the set, the sixty-fourth batch."""
from core import Part, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark, with_mark
from more_arrows import RA
from more_nodes import wire


def under(name, kind, say):
    """A drawing that is cut back round a mark at the lower right."""
    return lambda draw: glyph(name, say, styles=RA, offcentre=True)(lambda n: cut_back(draw(n), mark(n, kind), tidy=True))


glyph("FilterSync", "a filter kept the same", styles=RA, offcentre=True)(with_mark("Filter", "sync"))


def frame(n, *join):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, join=join)


def parcel(n):
    y, c = S(n, (5.5, 7.5), (6.5, 9.5))
    return [frame(n, "lid", "tape"), wire("lid", (1.5, y), (n - 1.5, y), join=("frame", "tape")), wire("tape", (c, 1.5), (c, y), join=("frame", "lid"))]


@under("BoxToolbox", "kit", "tools for parcels")
def box(n):
    return parcel(n)


def page(n):
    x0, x1 = S(n, (1.5, 12.5), (2.5, 15.5))
    return bx((x0, 1.5, x1, n - 1.5), "page", 1.0)


@under("DocumentTableCube", "cube", "the table of a parcel")
def tablecube(n):
    x0, x1, x = S(n, (1.5, 12.5, 4.5), (2.5, 15.5, 6.5))
    y = S(n, 4.5, 5.5)
    return [bx((x0, 1.5, x1, n - 1.5), "page", 1.0, join=("row", "column")), wire("row", (x0, y), (x1, y), join=("page", "column")), wire("column", (x, y), (x, n - 1.5), join=("page", "row"))]


@glyph("BuildingSwap", "change to another building", styles=RA, offcentre=True)
def building(n):
    y, xs = S(n, (3, (4, 7)), (4, (5, 9)))
    house = cut_back([bx((1.5, 1.5, S(n, 11.5, 14.5), n - 1.5), "building", 1.0)], mark(n, "swap"), tidy=True)
    return house + [sq((x, y, x + 2, y + 2), f"window{i}") for i, x in enumerate(xs)]


@under("GiftCardMoney", "money", "money on a gift card")
def gift(n):
    x, y = S(n, (5.5, 5.5), (6.5, 6.5))
    return [bx((1.5, 1.5, n - 1.5, S(n, 13.5, 16.5)), "card", 1.0, join=("across", "down")), wire("across", (1.5, y), (n - 1.5, y), join=("card", "down")), wire("down", (x, 1.5), (x, S(n, 13.5, 16.5)), join=("card", "across"))]


@under("SquareTextArrowRepeatAll", "sync", "text kept the same")
def textsync(n):
    x = S(n, 4.5, 5.5)
    return [frame(n), wire("line0", (x, x), (n - x, x)), wire("line1", (x, x + S(n, 2, 3)), (S(n, 6.5, 8.5), x + S(n, 2, 3)))]
