"""The second part of the set: devices, calls and small scenes, the sixty-sixth batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph, ground
from more_arrows import RA
from more_nodes import wire
from more_pairings import frame, under


@under("WindowMultipleSwap", "swap", "change to the other window")
def windows(n):
    a, t = S(n, (12.5, 5.5), (15.5, 6.5))
    return [bx((1.5, 1.5, a, S(n, 11.5, 14.5)), "window", 1.0, join=("bar",)), wire("bar", (1.5, S(n, 4.5, 5.5)), (a, S(n, 4.5, 5.5)), join=("window",))]


@under("TaskListSquareDatabase", "drum", "the tasks of a database")
def tasks(n):
    x = S(n, 3.5, 4.5)
    ys = S(n, (4.5, 7.5), (5.5, 9.5))
    return [frame(n)] + [p for i, y in enumerate(ys) for p in (sq((x + 0.5, y - 0.5, x + 1.5, y + 0.5), f"bullet{i}"), wire(f"line{i}", (x + 3, y), (S(n, 11.5, 14.5), y)))]


@glyph("CallConnecting", "the call is being made", styles=RA)
def connecting(n):
    y = S(n, 3, 4)
    return ground("Phone", n) + [sq((x, y, x + S(n, 1, 2), y + S(n, 1, 2)), f"dot{i}", acc=True) for i, x in enumerate(S(n, (9, 11, 13), (11, 14, 17)))]


@glyph("CallOutbound", "a call that goes out", styles=RA)
def outbound(n):
    e = n - 1.5
    a = S(n, 9.5, 12.5)
    k = S(n, 3, 4)
    return ground("Phone", n) + [wire("shaft", (a, 1.5 + e - a), (e, 1.5), acc=True, join=("tip",)), wire("tip", (e - k, 1.5), (e, 1.5), (e, 1.5 + k), acc=True, join=("shaft",))]


@under("DrawShape", "pencil", "draw a shape")
def drawshape(n):
    a = S(n, 9.5, 12.5)
    return [bx((1.5, 1.5, a, a), "square", 1.0)]


@glyph("FlashAuto", "the flash when it is needed", styles=RA)
def flashauto(n):
    pts = S(n, [(5, 1), (9, 1), (7, 6), (9.5, 6), (3, 15), (4.5, 9), (1.5, 9)], [(6, 1), (11, 1), (9, 7), (12, 7), (4, 19), (6, 11), (2, 11)])
    x0, x1, y0, y1, m = S(n, (10.5, 14.5, 8.5, 14.5, 12.5), (13.5, 18.5, 11.5, 18.5, 15.5))
    return [Part(poly(pts, closed=True), role="solid", name="bolt"), Part(poly([(x0, y1), (x0, y0), (x1, y0), (x1, y1)], r={1: 1.0, 2: 1.0}), name="a", acc=True, join=("bar",)), wire("bar", (x0, m), (x1, m), acc=True, join=("a",))]


@under("BookOpenMicrophone", "mic", "read a book aloud")
def bookmic(n):
    c = S(n, 6.5, 9.5)
    y0, y1 = S(n, (2.5, 12.5), (3.5, 15.5))
    return [bx((1.5, y0, n - 1.5, y1), "book", 1.0, join=("spine",)), wire("spine", (c, y0), (c, y1), join=("book",))]


@under("LockClosedRibbon", "rosette", "a lock with a certificate")
def lockribbon(n):
    y = S(n, 6.5, 8.5)
    x1 = S(n, 12.5, 15.5)
    a, b = S(n, (3.5, 7.5), (4.5, 9.5))
    return [bx((1.5, y, x1, n - 1.5), "lock", 1.0, join=("shackle",)), Part(poly([(a, y), (a, 1.5), (b, 1.5), (b, y)], r=S(n, 2, 2.5)), name="shackle", join=("lock",))]


@under("ConferenceRoomSparkle", "sparkle", "a room that was found for you")
def roomsparkle(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    s = S(n, (6, 9), (7, 11))
    return [bx((a, a, b, b), "table", 1.0)] + [sq((x, 1, x + S(n, 1, 2), 2), f"seat{i}") for i, x in enumerate(s)] + [sq((1, y, 2, y + S(n, 1, 2)), f"side{i}") for i, y in enumerate(s)]
