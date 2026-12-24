"""The second part of the set: settings, receipts and devices under a mark of the set, the sixty-fifth batch."""
from core import Part, poly
from glyphs2 import S, bx, sq
from more_fair import head
from more_nodes import wire
from more_pairings import frame, under


@under("LayoutRowTwoSettings", "gear", "the settings of a page in two rows")
def rows(n):
    c = S(n, 6.5, 8.5)
    return [frame(n, "row"), wire("row", (1.5, c), (n - 1.5, c), join=("frame",))]


@under("LayoutRowTwoFocusTopSettings", "gear", "the settings of the upper row")
def toprow(n):
    return [frame(n), sq((3, 3, n - 3, S(n, 5, 7)), "top")]


@under("TextBoxSettings", "gear", "the settings of a text box")
def textbox(n):
    a, b, y, h = S(n, (4.5, 8.5, 4.5, 8.5), (4.5, 10.5, 5.5, 11.5))
    m = (a + b) / 2
    return [frame(n), wire("top", (a, y), (b, y), join=("stem",)), wire("stem", (m, y), (m, h), join=("top",))]


@under("ArrowUpSquareSettings", "gear", "the settings of what goes up")
def upsquare(n):
    x, y, h = S(n, (6.5, 4.5, 9.5), (7.5, 5.5, 12.5))
    return [frame(n), wire("shaft", (x, y), (x, h), join=("tip",)), head("tip", x, y, S(n, 2, 3), 0, -1, "shaft")]


@under("LauncherSettings", "gear", "the settings of the launcher")
def launcher(n):
    a, b = S(n, (6.5, 9.5), (7.5, 12.5))
    e = n - 1.5
    return [bx((1.5, 1.5, a, a), "app0", 0.5), bx((b, 1.5, e, a), "app1", 0.5), bx((1.5, b, a, e), "app2", 0.5)]


@under("PhoneLinkSetup", "gear", "set up the link to a phone")
def phone(n):
    x0, x1 = S(n, (2.5, 11.5), (3.5, 14.5))
    return [bx((x0, 1.5, x1, n - 1.5), "phone", 1.0), wire("top", (S(n, 6.5, 7.5), 3.5), (S(n, 7.5, 10.5), 3.5))]


def receipt(n):
    x0, x1, e = S(n, (1.5, 12.5, 13.5), (2.5, 15.5, 17.5))
    k = S(n, 2, 3)
    return [Part(poly([(x0 + k, e - k), (x0, e), (x0, 1.5), (x1, 1.5), (x1, e)], r={2: 0.5, 3: 0.5}), name="receipt"), wire("line0", (x0 + 2.5 + S(n, 0.5, 0.5), S(n, 4.5, 5.5)), (x1 - 3, S(n, 4.5, 5.5)))]


@under("ReceiptCube", "cube", "the receipt of a parcel")
def receiptcube(n):
    return receipt(n)


@under("DocumentDataLink", "link", "a link to the figures of the document")
def datalink(n):
    x0, x1 = S(n, (1.5, 12.5), (2.5, 15.5))
    y = S(n, 8, 11)
    xs = S(n, (4, 7), (5, 9))
    hs = S(n, (2, 4), (3, 6))
    return [bx((x0, 1.5, x1, n - 1.5), "page", 1.0)] + [sq((x, y - h, x + 2, y), f"bar{i}") for i, (x, h) in enumerate(zip(xs, hs))]


@under("ClipboardTextEdit", "pencil", "change the text of the clipboard")
def clipboard(n):
    x0, x1 = S(n, (2.5, 13.5), (3.5, 16.5))
    a, b = S(n, (5, 11), (7, 13))
    x = S(n, 5, 6)
    return [bx((x0, 2.5, x1, n - 1.5), "board", 1.0, join=("clip",)), sq((a, 1, b, 4), "clip", join=("board",), r=0.5), wire("line0", (x + 0.5, S(n, 6.5, 7.5)), (S(n, 10.5, 13.5), S(n, 6.5, 7.5))), wire("line1", (x + 0.5, S(n, 8.5, 10.5)), (S(n, 7.5, 9.5), S(n, 8.5, 10.5)))]


@under("BotSparkle", "sparkle", "the assistant that helps")
def bot(n):
    y, x = S(n, (4.5, 7.5), (5.5, 9.5))
    a, b = S(n, (4, 9), (5, 12))
    return [bx((1.5, y, S(n, 13.5, 17.5), S(n, 13.5, 17.5)), "face", 1.0, join=("antenna",)), wire("antenna", (x, 1.5), (x, y), join=("face",)), *[sq((u, y + 2.5, u + 2, y + 4.5), f"eye{i}") for i, u in enumerate((a, b))]]


@under("DualScreenClosedAlert", "bell", "news on the closed screens")
def dualalert(n):
    x0, x1 = S(n, (1.5, 11.5), (3.5, 14.5))
    x = S(n, 4.5, 6.5)
    return [bx((x0, 1.5, x1, n - 1.5), "screen", 1.0, join=("edge",)), wire("edge", (x, 1.5), (x, n - 1.5), join=("screen",))]


def ends(n):
    """A table whose first column shows its top and its bottom."""
    x, (a, b) = S(n, (5.5, (5.5, 10.5)), (7.5, (6.5, 13.5)))
    names = ("column", "row0", "row1")
    return [frame(n, *names), wire("column", (x, 1.5), (x, n - 1.5), join=("frame", "row0", "row1")), wire("row0", (1.5, a), (x, a), join=("frame", "column")), wire("row1", (1.5, b), (x, b), join=("frame", "column"))]


@under("TableColumnTopBottomLink", "link", "a link to the top and the bottom of a column")
def endslink(n):
    return ends(n)


@under("TableColumnTopBottomEdit", "pencil", "change the top and the bottom of a column")
def endsedit(n):
    return ends(n)


@under("CheckboxCheckedSync", "sync", "a tick kept the same")
def checksync(n):
    return [frame(n), Part(poly(S(n, [(3.5, 5.5), (5.5, 7.5), (9.5, 3.5)], [(4.5, 7.5), (6.5, 9.5), (11.5, 4.5)])), name="tick")]


@under("BookContactsPeople", "person", "the people in the address book")
def contacts(n):
    x0, x = S(n, (3.5, 6.5), (3.5, 7.5))
    ys = S(n, (4.5, 11.5), (5.5, 14.5))
    return [bx((x0, 1.5, n - 1.5, n - 1.5), "book", 1.0, join=("ring0", "ring1", "spine")), *[wire(f"ring{i}", (1.5, y), (x0, y), join=("book",)) for i, y in enumerate(ys)], wire("spine", (x, 1.5), (x, n - 1.5), join=("book",))]


@under("SpeakerSettings", "gear", "the settings of the sound")
def sound(n):
    a, b, c, h, x = S(n, (1.5, 4.5, 6.5, 2, 7.5), (1.5, 5.5, 8.5, 3, 9.5))
    k = x - b
    return [Part(poly([(b, c - h), (x, c - h - k), (x, c + h + k), (b, c + h), (a, c + h), (a, c - h)], closed=True), name="speaker")]
