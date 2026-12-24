"""The second part of the set: more grounds for the mark that stands on them, the sixty-ninth batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, sq
from more import glyph, ground
from more_arrows import RA
from more_clear import chats
from more_fair import ring
from more_nodes import wire
from more_pairings import under


@under("PasswordReset", "undo", "a new password")
def password(n):
    y0, y1, d = S(n, (3.5, 10.5, 1), (4.5, 13.5, 2))
    return [bx((1.5, y0, n - 1.5, y1), "field", 1.0)] + [sq((x, S(n, 6, 8), x + S(n, 2, 2), S(n, 8, 10)), f"sign{i}") for i, x in enumerate(S(n, (4, 7, 10), (4, 8, 12)))]


@under("TagReset", "undo", "set a tag back to what it was")
def tag(n):
    c, e = S(n, (7.5, 13.5), (9.5, 17.5))
    x = S(n, 4, 5)
    return [Part(poly([(1.5, 1.5), (c, 1.5), (e, c), (c, e), (1.5, c)], closed=True, r={0: 1.0, 2: 1.0, 3: 1.0}), name="tag"), sq((x, x, x + S(n, 1, 2), x + S(n, 1, 2)), "hole")]


@under("AttachText", "clip", "words that go with it")
def words(n):
    e = n - 1.5
    return [wire(f"line{i}", (1.5, y), (x, y)) for i, (y, x) in enumerate(S(n, ((2.5, e), (6.5, 7.5), (10.5, 5.5)), ((2.5, e), (7.5, 10.5), (12.5, 7.5))))]


@under("BranchForkLink", "link", "a link to a branch")
def branch(n):
    x, y0, y1, r = S(n, (3.5, 3.5, 12.5, 2), (4.5, 4.5, 15.5, 2))
    u = S(n, 11.5, 14.5)
    m = S(n, 7.5, 9.5)
    return [ring(x, y0, r, "start", join=("trunk",)), ring(x, y1, r, "end", join=("trunk",)), wire("trunk", (x, y0 + r), (x, y1 - r), join=("start", "end", "way")), ring(u, y0, r, "side", join=("way",)),
            wire("way", (x, m), (u, m), (u, y0 + r), join=("trunk", "side"))]


@under("ChatMultiplePerson", "person", "talks with someone")
def chatsperson(n):
    return chats(n)


@under("HardDriveCall", "ringer", "a drive that is called")
def drive(n):
    y0, y1, x = S(n, (3.5, 12.5, 4), (4.5, 15.5, 5))
    m = S(n, 8.5, 10.5)
    return [bx((1.5, y0, n - 1.5, y1), "drive", 1.0, join=("line",)), wire("line", (1.5, m), (n - 1.5, m), join=("drive",)), sq((x, m + S(n, 1.5, 1.5), x + S(n, 1, 2), m + S(n, 2.5, 3.5)), "light")]


@under("IoTAlert", "bell", "a device that needs attention")
def chip(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    p = S(n, (5.5, 10.5), (7.5, 12.5))
    out = [bx((a, a, b, b), "chip", 1.0)]
    for i, q in enumerate(p):
        out += [sq((q - 0.5, 1, q + 0.5, a - 0.5), f"top{i}"), sq((1, q - 0.5, a - 0.5, q + 0.5), f"left{i}"), sq((q - 0.5, b + 0.5, q + 0.5, n - 1), f"bottom{i}"), sq((b + 0.5, q - 0.5, n - 1, q + 0.5), f"right{i}")]
    return out


@under("CameraSparkles", "sparkle", "a picture made better for you")
def camera(n):
    e, y0, y1, c, r = S(n, (14.5, 3.5, 12.5, 8, 2.5), (18.5, 4.5, 16.5, 10, 3.5))
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    return [Part(poly([(1.5, y0), (a, y0), (a, 1.5), (b, 1.5), (b, y0), (e, y0), (e, y1), (1.5, y1)], closed=True, r={0: 1.0, 5: 1.0, 6: 1.0, 7: 1.0}), name="camera"), ring(S(n, 6, 7), S(n, 8, 10), S(n, 1.5, 2.5), "lens")]


@under("CrownSubtract", "minus", "take the best away")
def crown(n):
    e, c, y, b = S(n, (13.5, 7.5, 3.5, 11.5), (17.5, 9.5, 4.5, 14.5))
    k = S(n, 3, 4)
    return [Part(poly([(1.5, y), (1.5 + k, y + k), (c, y - 2 + k - k), (e - k, y + k), (e, y), (e, b), (1.5, b)], closed=True, r=0.5), name="crown")]


@under("SparkleInfo", "info", "about the assistant")
def sparkleinfo(n):
    c, k, w = S(n, (6.5, 5, 1.5), (8.5, 7, 2))
    p = Path().M(c, c - k)
    pts = [(c + k, c), (c, c + k), (c - k, c), (c, c - k)]
    for (x, y), (u, v) in zip(pts, ((1, -1), (1, 1), (-1, 1), (-1, -1))):
        p = p.L(c + u * w, c + v * w).L(x, y)
    return [Part(p.Z().s(), name="sparkle")]


@glyph("CallChevronDown", "more for the call", styles=RA)
def callmore(n):
    x, y, k = S(n, (11.5, 5.5, 2), (14.5, 6.5, 3))
    return ground("Phone", n) + [wire("chevron", (x - k, y - k), (x, y), (x + k, y - k), acc=True)]


@under("DrawImage", "pencil", "draw a picture")
def drawimage(n):
    e, b = S(n, (14.5, 13.5), (18.5, 17.5))
    x = S(n, 9, 11)
    return [bx((1.5, 1.5, e, b), "frame", 1.0, join=("hill",)), wire("hill", (1.5, S(n, 10.5, 12.5)), (S(n, 5.5, 6.5), S(n, 6.5, 7.5)), (S(n, 8.5, 10.5), S(n, 9.5, 11.5)), join=("frame",)), sq((x + S(n, 1, 2), 4, x + S(n, 3, 4), 6), "sun")]


@under("QuizNew", "plus", "a new test")
def quiz(n):
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "sheet", 1.0), Part(poly(S(n, [(3.5, 5.5), (5.5, 7.5), (9.5, 3.5)], [(4.5, 7.5), (6.5, 9.5), (11.5, 4.5)])), name="tick")]


@under("HighlightLink", "link", "a link to the marked words")
def marked(n):
    e = n - 1.5
    return [sq((1, S(n, 5, 6), S(n, 10, 13), S(n, 8, 10)), "band", r=0.5), wire("line0", (1.5, 2.5), (e, 2.5)), wire("line1", (1.5, S(n, 10.5, 13.5)), (S(n, 4.5, 5.5), S(n, 10.5, 13.5)))]


@under("VirtualNetworkToolbox", "kit", "tools for the network")
def network(n):
    y, k = S(n, (4.5, 3), (5.5, 4))
    a, b = 1.5 + k, n - 1.5 - k
    return [Part(poly([(a, y - k), (1.5, y), (a, y + k)]), name="less"), Part(poly([(b, y - k), (b + k, y), (b, y + k)]), name="more")] + [sq((x - S(n, 0.5, 0), y - 0.5, x + S(n, 0.5, 2), y + S(n, 0.5, 1.5)), f"dot{i}") for i, x in enumerate(S(n, (5.5, 7.5, 9.5), (6, 9, 12)))]


@under("RemixAdd", "plus", "a new mix")
def remix(n):
    e = n - 1.5
    a, b = S(n, (5.5, 9.5), (6.5, 11.5))
    return [bx((1.5, 1.5, a, a), "one", 1.0), ring(S(n, 12, 15), S(n, 4, 4.5) - S(n, 0, 0.5), S(n, 2.5, 2.5), "two"), Part(poly([(1.5, e - S(n, 1, 1)), (S(n, 3.5, 4), b), (a, e - 1)], closed=True), name="three")]
