"""The second part of the set: things by themselves and more grounds under a mark, the seventieth batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_clear import chats
from more_fair import head
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


@under("ChatBubblesQuestion", "question", "a question to all")
def chatsask(n):
    return chats(n)


def folder(n):
    """An open folder that leaves its lower right corner to a mark."""
    e, y, a, b = S(n, (13.5, 2.5, 5.5, 12.5), (17.5, 3.5, 7.5, 16.5))
    k = S(n, 2, 2)
    m = S(n, 7.5, 9.5)
    return [Part(poly([(1.5, b), (1.5, y), (a, y), (a + k, y + k), (e, y + k), (e, m)], r={1: 1.0, 4: 1.0}), name="folder", join=("front",)), Part(poly([(1.5, b), (4.5, m), (n - 1.5, m), (n - 4.5, b)], closed=True, r=0.5), name="front", join=("folder",))]


@under("FolderOpenPeople", "person", "an open folder for other people")
def folderpeople(n):
    return folder(n)


@under("FolderOpenDown", "down", "put it into the open folder")
def folderdown(n):
    return folder(n)


@glyph("XboxController", "play with a controller", styles=RA)
def controller(n):
    x, u, y = S(n, (5.5, 10, 7.5), (6.5, 13, 9.5))
    k = 1
    y0, y1, e = S(n, (3.5, 12.5, 14.5), (4.5, 15.5, 18.5))
    return [bx((1.5, y0, e, y1), "pad", S(n, 4.0, 5.0)), wire("way0", (x - k, y), (x + k, y), join=("way1",)), wire("way1", (x, y - k), (x, y + k), join=("way0",)),
            sq((u, y - S(n, 1.5, 1.5), u + 1, y - 0.5), "button0", acc=True), sq((u + 2, y + 0.5, u + 3, y + 1.5), "button1", acc=True)]


@under("PhoneDesktopAdd", "plus", "add another phone to this computer")
def phonescreen(n):
    a, b, y0, y1 = S(n, (1.5, 6.5, 5.5, 14.5), (1.5, 7.5, 6.5, 18.5))
    e, z = S(n, (14.5, 11.5), (18.5, 14.5))
    return [Part(poly([(1.5 + S(n, 2, 2), 2.5), (1.5 + S(n, 2, 2), 1.5), (e, 1.5), (e, z), (S(n, 8.5, 9.5), z)], r={1: 0.5, 2: 1.0, 3: 1.0}), name="screen"), bx((a, y0, b, y1), "phone", 1.0)]


@glyph("CoinStack", "coins on each other", styles=RA)
def coins(n):
    ys, h, w = S(n, ((1.5, 6.5, 11.5), 3, 10), ((1.5, 7.5, 13.5), 4, 13))
    return [bx((x, y, x + w, y + h), f"coin{i}", 1.0, acc=not i) for i, (x, y) in enumerate(zip(S(n, (1.5, 4.5, 2.5), (1.5, 5.5, 2.5)), ys))]


@glyph("BinFull", "the bin has something in it", styles=RA)
def binfull(n):
    a, b, y, e = S(n, (3.5, 12.5, 4.5, 14.5), (4.5, 15.5, 4.5, 18.5))
    u, v = S(n, (6.5, 9.5), (7.5, 12.5))
    return [wire("rim", (1.5, y), (n - 1.5, y), join=("bin", "grip")), Part(poly([(a, y), (a, e), (b, e), (b, y)], r=1.0), name="bin", join=("rim",)), Part(poly([(u, y), (u, 1.5), (v, 1.5), (v, y)], r=1.0), name="grip", join=("rim",)),
            sq(S(n, (5, 9, 11, 13), (6, 11, 14, 17)), "waste0", acc=True), sq(S(n, (7, 8, 11, 9), (8, 10, 14, 11)), "waste1", acc=True, join=("waste0",))]


@glyph("SquareHintHexagon", "a place for a shape", styles=RA)
def hinthexagon(n):
    e, k = n - 1.5, S(n, 2, 3)
    c, r, h, q = S(n, (8, 4, 3.5, 2), (10, 5, 4.5, 2.5))
    out = [Part(poly([(x, y + dy * k), (x, y), (x + dx * k, y)], r=1.0), name=f"corner{i}") for i, (x, y, dx, dy) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (1.5, e, 1, -1), (e, e, -1, -1)))]
    return out + [Part(poly([(c - q, c - h), (c + q, c - h), (c + r, c), (c + q, c + h), (c - q, c + h), (c - r, c)], closed=True), name="shape", acc=True)]


@glyph("DocumentCatchUp", "go to the newest page", styles=RA)
def catchup(n):
    a, b = S(n, (1.5, 9.5), (2.5, 12.5))
    x, y, k = S(n, (9.5, 10.5, 2), (11.5, 13.5, 3))
    d = S(n, 3, 4)
    return [Part(poly([(S(n, 6.5, 8.5), n - 1.5), (a, n - 1.5), (a, 1.5), (b + 1, 1.5), (b + 1, S(n, 5.5, 7.5))], r=1.0), name="page"), wire("line", (a + 3, S(n, 5.5, 6.5)), (b - 2, S(n, 5.5, 6.5)))] + [
        wire(f"way{i}", (x + i * (d + 0) - S(n, 0, 0), y - k), (x + i * d + k, y), (x + i * d, y + k), acc=True) for i in range(2)]


@glyph("Counter", "count something", styles=RA)
def counter(n):
    y0, y1, a, b = S(n, (3.5, 12.5, 6.5, 9.5), (4.5, 15.5, 7.5, 12.5))
    m, x, u, v = S(n, (7.5, 4.5, 9.5, 12.5), (9.5, 5.5, 12.5, 15.5))
    return [bx((1.5, y0, n - 1.5, y1), "field", 1.0, join=("middle",)), wire("middle", (m, y0), (m, y1), join=("field",)), wire("one", (x, a), (x, b)), Part(poly([(u, a), (v, a), (v, b), (u, b)], closed=True), name="nought", acc=True)]


@glyph("VehicleTruckProfile", "a truck from the side", styles=RA)
def truck(n):
    y0, y1, a, e, m = S(n, (2.5, 10.5, 9.5, 14.5, 5.5), (3.5, 13.5, 12.5, 18.5, 6.5))
    r, wx = S(n, (1.5, (5.5, 12.5)), (1.5, (5.5, 15.5)))
    y = y1 + S(n, 1, 1)
    d = r + 1.5
    u = wx[0]
    return [Part(poly([(u - d, y1), (1.5, y1), (1.5, y0), (a, y0), (a, y1), (u + d, y1)], r={2: 1.0, 3: 1.0}), name="load", join=("cab",)), Part(poly([(a, m), (S(n, 12.5, 15.5), m), (e, S(n, 7.5, 9.5)), (e, y1 - S(n, 2, 1))], r=0.5), name="cab", join=("load",)),
            *[dot(x, y, r, f"wheel{i}", acc=True) for i, x in enumerate(wx)]]


@glyph("ArrowSyncHorizontalDismiss", "stop keeping it the same", styles=RA)
def stopsync(n):
    e, y0, y1, k = S(n, (14.5, 3.5, 7.5, 2), (18.5, 4.5, 9.5, 3))
    x = S(n, 9.5, 12.5)
    d = S(n, 4, 5)
    z = n - 1.5
    return [wire("shaft0", (1.5, y0), (e, y0), join=("tip0",)), head("tip0", e, y0, k, 1, 0, "shaft0"), wire("shaft1", (1.5, y0 + S(n, 6, 7)), (S(n, 7.5, 9.5), y0 + S(n, 6, 7)), join=("tip1",)), head("tip1", 1.5, y0 + S(n, 6, 7), k, -1, 0, "shaft1"),
            wire("cross0", (z - d, z - d), (z, z), acc=True, join=("cross1",)), wire("cross1", (z, z - d), (z - d, z), acc=True, join=("cross0",))]
