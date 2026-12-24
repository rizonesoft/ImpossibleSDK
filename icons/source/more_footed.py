"""The second part of the set: grounds that end above or beside their mark, the seventy-second batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, cut_back
from more import glyph, mark
from more_fair import head, ring
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


def body(n):
    """A figure with its arms wide, the sign of accessibility."""
    c = S(n, 6.5, 8.5)
    w = S(n, 5, 7)
    y0, y1, y2 = S(n, (5.5, 8.5, 14.5), (7.5, 11.5, 18.5))
    k = S(n, 4, 5)
    return [dot(c, S(n, 2.5, 2.5), 1.5, "head"), wire("arms", (c - w, y0), (c + w, y0), join=("spine",)), wire("spine", (c, y0), (c, y1), join=("arms", "leg0", "leg1")), wire("leg0", (c, y1), (c - k, y2 - S(n, 2, 2)), join=("spine", "leg1")),
            wire("leg1", (c, y1), (c + k, y2 - S(n, 2, 2)), join=("spine", "leg0"))]


@under("AccessibilityMore", "dots", "more for everyone")
def accmore(n):
    return body(n)


@under("AccessibilityQuestionMark", "question", "a question for everyone")
def accquestion(n):
    return body(n)


def bolt(n):
    return [Part(poly(S(n, [(4.5, 1.5), (8.5, 1.5), (6.5, 5.5), (9.5, 5.5), (3.5, 11.5), (4.5, 7.5), (1.5, 7.5)], [(5.5, 1.5), (10.5, 1.5), (8.5, 6.5), (12.5, 6.5), (4.5, 14.5), (5.5, 9.5), (1.5, 9.5)]), closed=True, r=0.25), name="bolt")]


@under("FlashSettings", "gear", "set the flash")
def flashset(n):
    return bolt(n)


@under("CircleMultipleHintCheckmark", "check", "these are right")
def hints(n):
    r = S(n, 4, 5)
    c = 1.5 + r
    d = S(n, 10.5, 13.5)
    return [ring(c, c, r, "one"), Part(arc(d, c, r, 285, 345), name="two0"), Part(arc(d, c, r, 15, 75), name="two1")]


@under("CircleMultipleSubtractCheckmark", "check", "what is left is right")
def subtract(n):
    r = S(n, 4, 5)
    c = 1.5 + r
    return [ring(c, c, r, "one"), wire("minus", (c - S(n, 2, 2), c), (c + S(n, 2, 2), c)), Part(arc(S(n, 10.5, 13.5), c, r, 285, 435), name="two")]


@glyph("FolderOpenArrowRight", "on to the next folder", styles=RA, offcentre=True, mirror=True)
def folderright(n):
    e = n - 1.5
    y0, y1, m = S(n, (2.5, 13.5, 6.5), (3.5, 16.5, 8.5))
    k = S(n, 3, 4)
    return cut_back([Part(poly([(1.5, y1), (1.5, y0), (S(n, 5.5, 7.5), y0), (S(n, 7.5, 9.5), y0 + S(n, 1, 2)), (e - k + 1, y0 + S(n, 1, 2)), (e - k + 1, m)], r={1: 1.0, 4: 1.0}), name="back", join=("front",)), Part(poly([(1.5, y1), (1.5 + k, m), (e, m), (e - k, y1)], closed=True, r={0: 0.75, 1: 0.75, 3: 0.75}), name="front", join=("back",))], mark(n, "right"), tidy=True)


@under("TableCellCenterLink", "link", "a link in a cell")
def celllink(n):
    e = n - 1.5
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    return [bx((1.5, 1.5, e, e), "table", 1.0, join=("r0", "r1")), wire("r0", (1.5, a), (e, a), join=("table",)), wire("r1", (1.5, b), (e, b), join=("table",))]


@under("TableColumnTopBottomSearch", "search", "find in the column")
def colsearch(n):
    e = n - 1.5
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    return [bx((1.5, 1.5, e, e), "table", 1.0, join=("c0", "c1")), wire("c0", (a, 1.5), (a, e), join=("table",)), wire("c1", (b, 1.5), (b, e), join=("table",))]


@under("CreditCardToolbox", "kit", "tools for cards")
def cardcase(n):
    e = n - 1.5
    y0, y1, m = S(n, (1.5, 11.5, 4.5), (2.5, 14.5, 6.5))
    return [bx((1.5, y0, e, y1), "card", 1.0, join=("band",)), wire("band", (1.5, m), (e, m), join=("card",)), wire("name", (4.5, S(n, 8.5, 10.5)), (S(n, 5.5, 6.5), S(n, 8.5, 10.5)))]


@under("BuildingBankToolbox", "kit", "tools for the bank")
def bankcase(n):
    e = n - 1.5
    y0, y1 = S(n, (4.5, 14.5), (5.5, 18.5))
    c = n / 2
    return [Part(poly([(1.5, y0), (1.5, y0 - 1), (c, 1.5), (e, y0 - 1), (e, y0)], closed=True, r=0.5), name="roof"), wire("post0", (2.5, y0 + 2), (2.5, S(n, 11.5, 15.5))), wire("post1", (5.5, y0 + 2), (5.5, S(n, 11.5, 15.5))), wire("floor", (1.5, y1), (S(n, 5.5, 6.5), y1))]
