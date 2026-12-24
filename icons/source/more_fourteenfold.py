"""The second part of the set: words on pages, cars, buses and signs, the ninety-second batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_nodes import wire


@glyph("CalendarMention", "someone is named in the calendar", styles=RA, offcentre=True)
def calname(n):
    e = n - 1.5
    y = S(n, 4.5, 5.5)
    return cut_back([bx((1.5, 1.5, e, e), "frame", 1.0, join=("bar",)), wire("bar", (1.5, y), (e, y), join=("frame",)), sq(S(n, (4, 7, 6, 9), (4, 8, 6, 10)), "day")], mark(n, "person"), tidy=True)


@glyph("DocumentMention", "someone is named on the page", styles=RA, offcentre=True)
def docname(n):
    a, b = S(n, (1.5, 13.5), (2.5, 16.5))
    e = n - 1.5
    return cut_back([bx((a, 1.5, b, e), "page", 1.0), wire("line0", (S(n, 4.5, 5.5), S(n, 4.5, 5.5)), (S(n, 10.5, 13.5), S(n, 4.5, 5.5))), wire("line1", (S(n, 4.5, 5.5), S(n, 7.5, 8.5)), (S(n, 6.5, 9.5), S(n, 7.5, 8.5)))], mark(n, "person"), tidy=True)


@glyph("CommentMention", "someone is named in the comment", styles=RA, offcentre=True)
def talkname(n):
    e = n - 1.5
    y = S(n, 10.5, 13.5)
    k = 3
    return cut_back([Part(poly([(e, S(n, 7.5, 9.5)), (e, 1.5), (1.5, 1.5), (1.5, y), (3.5, y), (3.5, y + k), (3.5 + k, y), (e, y)], r={1: 1.0, 2: 1.0, 3: 1.0}), name="talk")], mark(n, "person"), tidy=True)


@glyph("CommentMultipleLink", "a link to the comments", styles=RA, offcentre=True)
def talkslink(n):
    e = n - 1.5
    a, y = S(n, (10.5, 7.5), (13.5, 9.5))
    return cut_back([bx((S(n, 4.5, 5.5), 1.5, e, y), "back", 1.0), Part(poly([(1.5, S(n, 4.5, 5.5)), (1.5, y + 3), (e, y + 3)], r=1.0), name="front")], mark(n, "link"), tidy=True)


@glyph("CommentMultipleMention", "someone is named in the comments", styles=RA, offcentre=True)
def talksname(n):
    e = n - 1.5
    y = S(n, 7.5, 10.5)
    a = S(n, 4.5, 5.5)
    return cut_back([Part(poly([(a, y), (a, 1.5), (e, 1.5), (e, y), (a, y)], r={1: 1.0, 2: 1.0, 3: 1.0, 0: 1.0}), name="back"), wire("side", (1.5, a), (1.5, n - 1.5), join=("tail",)), wire("tail", (1.5, n - 1.5), (4.5, n - 4.5), join=("side", "low")), wire("low", (4.5, n - 4.5), (e, n - 4.5), join=("tail",))], mark(n, "person"), tidy=True)


@glyph("DocumentSASS", "a page of styles", styles=RA)
def styles(n):
    a, b = S(n, (2.5, 13.5), (3.5, 16.5))
    x0, x1, y0, m, y1 = S(n, (5.5, 10.5, 4.5, 7.5, 11.5), (6.5, 13.5, 5.5, 9.5, 14.5))
    return [bx((a, 1.5, b, n - 1.5), "page", 1.0), Part(poly([(x1, y0), (x0, y0), (x0, m), (x1, m), (x1, y1), (x0, y1)], r=1.0), name="s", acc=True)]


@glyph("PhotoFilter", "a filter for a picture", styles=RA, offcentre=True)
def tint(n):
    c = S(n, 11, 14)
    r = S(n, 3.5, 4.5)
    return cut_back([bx((1.5, 1.5, S(n, 12.5, 16.5), S(n, 12.5, 16.5)), "frame", 1.0), Part(poly(S(n, [(1.5, 8.5), (4.5, 5.5), (6.5, 7.5)], [(1.5, 12.5), (6.5, 7.5), (8.5, 9.5)])), name="ridge", join=("frame",))], [ring(c, c, r, "lens", acc=True, join=("half",)), Part(Path().M(c, c - r).A(r, c + r, c).A(r, c, c + r).Z().s(), role="solid", name="half", acc=True, join=("lens",))], tidy=True)


@glyph("Sanitize", "clean the hands", styles=RA)
def soap(n):
    e = n - 1.5
    a, b, y = S(n, (1.5, 8.5, 6.5), (1.5, 10.5, 8.5))
    c = S(n, 4.5, 5.5)
    x = S(n, 13, 16)
    return [bx((a, y, b, e), "bottle", 1.0, join=("neck",)), Part(poly([(c, y), (c, 1.5), (S(n, 12.5, 15.5), 1.5), (S(n, 12.5, 15.5), S(n, 3.5, 4.5))], r={1: 0.5, 2: 1.0}), name="neck", join=("bottle",)),
            Part(Path().M(x - 0.5, S(n, 6, 7)).C(x + S(n, 0.9, 1.5), S(n, 8.5, 10.5), x + S(n, 1.5, 2), S(n, 9.5, 11.5), x + S(n, 1.3, 2), S(n, 10.5, 12.5)).C(x + S(n, 0.8, 1), S(n, 13, 15.5), x - S(n, 1.8, 2), S(n, 13, 15.5), x - S(n, 2.3, 3), S(n, 10.5, 12.5)).C(x - S(n, 2.5, 3), S(n, 9.5, 11.5), x - S(n, 1.9, 2.5), S(n, 8.5, 10.5), x - 0.5, S(n, 6, 7)).Z().s(), role="solid", name="drop", acc=True)]


@glyph("AirplaneTakeOff", "a plane leaves", styles=RA, mirror=True)
def leaving(n):
    e = n - 1.5
    d = S(n, "M1.5 7.5L3.5 6.5L5.5 7.5L8.5 5.5L4.5 2.5L6.5 1.5L11.5 3.5L13.5 2.5C14.5 2.5 15 3.5 14 4.5L5.5 9.5L3.5 9.5Z", "M1.5 9.5L3.5 8.5L6.5 9.5L10.5 7.5L5.5 3.5L7.5 2.5L14.5 5L16.5 4C18 3.5 19 5 17.5 6.5L7.5 12.5L4.5 12.5Z")
    return [Part(d, name="plane", closed=True), wire("ground", (1.5, e), (e, e), acc=True)]
