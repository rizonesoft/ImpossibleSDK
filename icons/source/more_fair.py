"""The second part of the set: letters on pages, calls, food, light and small tools, the fifty-fourth batch."""
import glyphs2
from core import Part, Path, arc, circle, poly, rrect
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire


def ring(x, y, r, name, **kw):
    return Part(circle(x, y, r), name=name, closed=True, **kw)


def frame(n, *join):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, join=join)


def page(n, *join):
    a = S(n, 2.5, 3.5)
    return bx((a, 1.5, n - a, n - 1.5), "page", 1.0, join=join)


def head(name, x, y, k, dx, dy, *join, **kw):
    """An arrowhead whose tip is at x, y and that points along dx, dy (an axis or a diagonal)."""
    if dx and dy:
        pts = [(x - dx * k, y), (x, y), (x, y - dy * k)]
    elif dx:
        pts = [(x - dx * k, y - k), (x, y), (x - dx * k, y + k)]
    else:
        pts = [(x - k, y - dy * k), (x, y), (x + k, y - dy * k)]
    return Part(poly(pts), name=name, join=join, **kw)


@glyph("KeyboardShiftUppercase", "the Shift key held for capitals", styles=RA, offcentre=True)
def capitals(n):
    c, y, w, b = S(n, (7.5, 8.5, 2, 11.5), (9.5, 10.5, 3, 14.5))
    k = S(n, 6, 8)
    return [Part(poly([(c - w, b), (c - w, y - 1), (c - k, y - 1), (c, y - 1 - k), (c + k, y - 1), (c + w, y - 1), (c + w, b)], closed=True, r={2: 0.4, 3: 0.4, 4: 0.4}), name="arrow", closed=True, join=("tip",)), sq((c - 0.5, y - 1.5 - k, c + 0.5, y - 0.5 - k), "tip", inner=False, join=("arrow",)), wire("lock", (c - w, n - 1.5), (c + w, n - 1.5), acc=True)]


@glyph("Teddy", "a teddy bear", styles=RA)
def teddy(n):
    c = n / 2
    y, r, u, q = S(n, (9, 5.5, 3, 2), (11, 7.5, 4, 3))
    return [dot(u, u, q, "ear0"), dot(n - u, u, q, "ear1"), Part(circle(c, y, r), name="head", closed=True, gap=True), *[sq(b, f"eye{i}") for i, b in enumerate(S(n, ((5, 7, 6, 8), (10, 7, 11, 8)), ((6, 9, 7, 10), (13, 9, 14, 10))))],
            Part(poly([(c - S(n, 2, 2.5), y + 1), (c + S(n, 2, 2.5), y + 1), (c, y + S(n, 3, 4))], closed=True, r=0.5), role="solid", name="nose", acc=True)]


def summit(n, x, y, tip):
    return [dot(x, y, 2.5, "pin", acc=True, join=("tip",)), Part(poly([(x - 2.3, y + 1), (x + 2.3, y + 1), (x, tip)], closed=True), role="solid", name="tip", acc=True, join=("pin",))]


@glyph("MountainLocationTop", "the top of a mountain", styles=RA, offcentre=True)
def top(n):
    c, y, e = S(n, (7.5, 8.5, 14.5), (9.5, 10.5, 18.5))
    k = e - y
    return summit(n, c, 3.5, S(n, 7, 7.5)) + [Part(poly([(c - k - 0.5, e), (c, y), (c + k + 0.5, e)], closed=True, r={0: 0.4, 2: 0.4}), name="mountain", closed=True)]


@glyph("Quiz", "a quiz", styles=RA)
def quiz(n):
    e = n - 1.5
    q = S(n, "M7.5 6A2 2 0 1 1 10.4 7.6C9.8 7.8 9.5 8 9.5 8.5", "M9 6A2.5 2.5 0 1 1 13 8C11.9 8.7 11.5 9.2 11.5 10.5")
    return [wire("back", (1.5, S(n, 4.5, 5.5)), (1.5, e), (S(n, 11.5, 14.5), e), r=1.0), bx((4.5, 1.5, e, S(n, 12.5, 15.5)), "card", 1.0), Part(q, name="hook", acc=True), sq(S(n, (9, 10, 10, 11), (11, 12, 12, 13)), "dot", acc=True)]


@glyph("HeadphonesMonoaural", "a headset for one ear", styles=RA, offcentre=True)
def oneear(n):
    e = n - 1.5
    y, w, r, t = S(n, (8, 3, 6.5, 10), (10, 4, 8.5, 13))
    r = t - 1.5
    return [Part(Path().M(1.5, y).A(n / 2 - 1.5, n - 1.5, y).V(r).s(), name="band", join=("cup", "rest")), sq((n - 1 - w, t, n - 1, n - 1), "cup", acc=True, r=0.75, join=("band",)), sq((1, y, 3, y + 3), "rest", join=("band",))]


@glyph("BookTheta", "a book of mathematics", styles=RA)
def theta(n):
    parts = [glyphs2.copy_part(p) for p in glyphs2.GLYPHS["Dictionary"]["raw"](n) if p.name in ("cover", "page")]
    b = S(n, (5.5, 3.5, 9.5, 9.5), (7.5, 4.5, 11.5, 12.5))
    y = (b[1] + b[3]) / 2
    return parts + [bx(b, "theta", S(n, 2, 2.5), acc=True, join=("bar",)), wire("bar", (b[0], y), (b[2], y), acc=True, join=("theta",))]


@glyph("CallMissed", "a missed call", styles=RA)
def missed(n):
    e = n - 1.5
    a, y, m = S(n, (3.5, 2.5, 6.5), (4.5, 3.5, 8.5))
    c = S(n, 7.5, 9.5)
    k = m - y
    return [Part(poly([(a, y), (a + k, m), (a + k + k + S(n, 1, 1), y - S(n, 1, 1))]), name="bounce", acc=True, join=("head",)), head("head", a, y, S(n, 3, 4), -1, -1, "bounce", acc=True),
            Part(S(n, "M1 14V12.5C1 10 4 9 8 9C12 9 15 10 15 12.5V14H11V12H5V14Z", "M1 18V15.5C1 12.5 5 11 10 11C15 11 19 12.5 19 15.5V18H14V15H6V18Z"), role="solid", name="handset")]


@glyph("CloudWords", "words in the cloud", styles=RA)
def cloudwords(n):
    parts = [glyphs2.copy_part(p) for p in glyphs2.GLYPHS["Cloud"]["raw"](n)]
    a = S(n, ((4.5, 8.5, 8.5), (10.5, 11.5, 8.5), (5.5, 10.5, 10.5)), ((5.5, 10.5, 10.5), (12.5, 14.5, 10.5), (6.5, 13.5, 13.5)))
    return parts + [wire(f"word{i}", (x0, y), (x1, y), acc=True) for i, (x0, x1, y) in enumerate(a)]


@glyph("AlertOn", "alerts are on", styles=RA)
def alerton(n):
    c, e = n / 2, n - 1.5
    b, w, t = S(n, (11.5, 4, 2.5), (14.5, 5, 2.5))
    k = S(n, 2.5, 3.5)
    return [Part(Path().M(c - w, b).L(c - k, b - S(n, 3, 4)).V(t + k).A(k, c + k, t + k).V(b - S(n, 3, 4)).L(c + w, b).Z().s(), name="bell", closed=True), Part(rrect(c - 1.5, b + 1.5, c + 1.5, n - 1, 0.75), role="solid", name="clapper"),
            *[Part(Path().M(c + s * (c - S(n, 3.0, 4.0)), 2).A(S(n, 6, 8), c + s * (c - 1.5), S(n, 6.5, 8.5), sweep=1 if s > 0 else 0).s(), name=f"wave{i}", acc=True) for i, s in enumerate((-1, 1))]]


@glyph("CameraDome", "a security camera in a dome", styles=RA)
def dome(n):
    e, c = n - 1.5, n / 2
    y = S(n, 5.5, 6.5)
    r = S(n, 5.5, 7.5)
    return [bx((1.5, S(n, 2.5, 2.5), e, y), "base", 0.75, join=("dome",)), Part(Path().M(c - r, y).V(y + S(n, 2, 3)).A(r, c + r, y + S(n, 2, 3), sweep=0).V(y).s(), name="dome", join=("base",)), ring(c, y + S(n, 3.5, 4.5), S(n, 1.5, 2.5), "lens", acc=True)]


@glyph("EraserMedium", "a medium eraser", styles=RA)
def erasermedium(n):
    e = n - 1.5
    pts = S(n, [(8.5, 1.5), (12.5, 5.5), (6.5, 11.5), (4.5, 11.5), (1.5, 8.5)], [(10.5, 1.5), (16.5, 7.5), (8.5, 15.5), (6.5, 15.5), (1.5, 10.5)])
    a, b = S(n, ((5.0, 5.0), (9.0, 9.0)), ((6.0, 6.0), (12.0, 12.0)))
    return [Part(poly(pts, closed=True, r=0.75), name="rubber", closed=True, join=("band",)), wire("band", a, b, join=("rubber",)), dot(n - 3, n - 3, 2, "size", acc=True)]


@glyph("EmojiMeme", "a face with dark glasses", styles=RA)
def meme(n):
    c = n / 2
    y, k, w, h = S(n, (6, 3, 4, 2), (7, 4, 5, 3))
    return [ring(c, c, c - 1.5, "face"), *[Part(poly([(c + s, y), (c + s * w, y), (c + s * w, y + h), (c + s, y + h)], closed=True, r={2: 0.75, 3: 0.75}), role="solid", name=f"glass{i}", acc=True, join=("bridge",)) for i, s in enumerate((-1, 1))],
            sq((c - 1, y, c + 1, y + 1), "bridge", acc=True, join=("glass0", "glass1")), Part(Path().M(c - k + 0.5, S(n, 10.5, 13)).A(k + 0.3, c + k - 0.5, S(n, 10.5, 13), sweep=0).s(), name="smile")]


@glyph("Reward", "a reward", styles=RA)
def reward(n):
    c, e = n / 2, n - 1.5
    y, r, k, t = S(n, (5, 3.5, 2.5, 10.5), (6, 4.5, 3.5, 12.5))
    return [ring(c, y, r, "medal"), Part(poly([(c - k, t), (c - k, e), (c, e - k), (c + k, e), (c + k, t)]), name="ribbon", join=("end0", "end1")), *[sq((c + s * k - 0.5, e - 0.5, c + s * k + 0.5, e + 0.5), f"end{i}", inner=False, join=("ribbon",)) for i, s in enumerate((-1, 1))], dot(c, y, S(n, 1, 2), "star", acc=True)]


@glyph("Savings", "savings", styles=RA)
def savings(n):
    e, c = n - 1.5, n / 2
    r, y = S(n, (2.5, 4), (3.5, 5))
    t = S(n, 9.5, 11.5)
    return [ring(c, y, r, "coin", acc=True), dot(c, y, S(n, 1, 1.5) if n == 16 else 1, "middle", acc=True), bx((1.5, t, e, e), "box", 1.0, join=("slot",)), sq((c - 3, t - 0.5, c + 3, t + 1.5), "slot", join=("box",))]


@glyph("FormNew", "a new form", styles=RA)
def formnew(n):
    e = n - 1.5
    m = S(n, 11, 14)
    k = S(n, 2, 3)
    pts = S(n, [(6.5, 14.5), (1.5, 14.5), (1.5, 1.5), (14.5, 1.5), (14.5, 6.5)], [(8.5, 18.5), (1.5, 18.5), (1.5, 1.5), (18.5, 1.5), (18.5, 8.5)])
    q = S(n, 11.5, 14.5)
    return [Part(poly(pts, r=1.0), name="form"), wire("field0", (4.5, 4.5), (n - 4.5, 4.5)), wire("field1", (4.5, S(n, 7.5, 8.5)), (S(n, 7.5, 9.5), S(n, 7.5, 8.5))), wire("plus0", (q - S(n, 3, 4), q), (q + S(n, 3, 4), q), acc=True, join=("plus1",)), wire("plus1", (q, q - S(n, 3, 4)), (q, q + S(n, 3, 4)), acc=True, join=("plus0",))]


@glyph("MegaphoneLoud", "a loud announcement", styles=RA, offcentre=True)
def loud(n):
    pts = S(n, [(1.5, 5.5), (8.5, 2.5), (8.5, 11.5), (1.5, 8.5)], [(1.5, 7.5), (10.5, 3.5), (10.5, 15.5), (1.5, 11.5)])
    y = S(n, 7, 9.5)
    r = S(n, 2.5, 3)
    return [Part(poly(pts, closed=True, r=0.75), name="horn", closed=True, join=("grip",)), Part(poly(S(n, [(3.5, 9.5), (3.5, 13.5), (6.5, 13.5), (6.5, 10.75)], [(3.5, 12.5), (3.5, 17.5), (7.5, 17.5), (7.5, 14.25)]), r=0.4), name="grip", join=("horn",)),
            wire("ray0", (S(n, 11.5, 13.5), y - 0.5 if n == 16 else y), (n - 1.5, y - 0.5 if n == 16 else y), acc=True), wire("ray1", *S(n, ((11.5, 3.5), (13.5, 1.5)), ((13.5, 5.5), (16.5, 2.5))), acc=True), wire("ray2", *S(n, ((11.5, 9.5), (13.5, 11.5)), ((13.5, 13.5), (16.5, 16.5))), acc=True)]


@glyph("MobileOptimized", "made for the phone", styles=RA)
def mobile(n):
    e = n - 1.5
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    x, y, k = S(n, (7.5, 9.5, 2), (9.5, 11.5, 2))
    return [bx((a, 1.5, b, e), "phone", 1.0), Part(poly(S(n, [(5.5, 7.5), (7.5, 9.5), (10.5, 6.5)], [(7.5, 9.5), (9.5, 11.5), (13.5, 7.5)])), name="check", acc=True)]


@glyph("OpenDialog", "open a dialog", styles=RA)
def opendialog(n):
    e = n - 1.5
    b = S(n, (6.5, 7.5, 14.5, 14.5), (7.5, 9.5, 18.5, 18.5))
    x = S(n, 4.5, 5.5)
    return [Part(poly([(S(n, 4.5, 5.5), S(n, 10.5, 13.5)), (1.5, S(n, 10.5, 13.5)), (1.5, 1.5), (S(n, 12.5, 15.5), 1.5), (S(n, 12.5, 15.5), S(n, 5.5, 7.5))], r=1.0), name="window", join=("bar",)), wire("bar", (1.5, S(n, 4.5, 4.5)), (S(n, 12.5, 15.5), S(n, 4.5, 4.5)), join=("window",)), bx(b, "dialog", 1.0, acc=True), wire("button", (S(n, 10.5, 13.5), S(n, 11.5, 15.5)), (S(n, 12.5, 16.5), S(n, 11.5, 15.5)), acc=True)]


@glyph("TextDirection90", "text turned a quarter to the right", styles=RA)
def text90(n):
    e = n - 1.5
    a, b = S(n, (6.5, 10.5), (8.5, 13.5))
    x0, x1 = 1.5, S(n, 7.5, 9.5)
    m = S(n, 11.5, 14.5)
    k = S(n, 3, 4)
    y0, ym, y1 = S(n, (1.5, 5.5, 9.5), (3.5, 7.5, 11.5))
    d = S(n, 3.5, 3.5)
    return [Part(poly([(x0, y0), (x1, ym), (x0, y1)]), name="a", join=("abar",)), wire("abar", (d, S(n, 3.5, 4.5)), (d, S(n, 7.5, 10.5)), join=("a",)), wire("shaft", (m, 1.5), (m, e), acc=True, join=("head",)), head("head", m, e, k, 0, 1, "shaft", acc=True)]


@glyph("TagCircle", "a tag, in a circle", styles=RA)
def tagcircle(n):
    c = n / 2
    a, b = S(n, (4.5, 11), (5.5, 14))
    return [ring(c, c, c - 1.5, "ring"), Part(poly(S(n, [(5, 5), (8.5, 5), (11.5, 8), (8, 11.5), (5, 8.5)], [(6, 6), (10.5, 6), (14.5, 10), (10, 14.5), (6, 10.5)]), closed=True), role="solid", name="tag", acc=True), Part(S(n, "M6 6H8V8H6Z", "M7 7H9V9H7Z"), role="solid", hole=True, name="eyelet")]


def handset(n):
    return Part(S(n, "M5 4H7L8 6.5L6.8 7.6C7.3 8.6 7.9 9.2 8.8 9.6L9.8 8.4L12 9.4V11.2C12 11.8 11.4 12.2 10.8 12.1C7.2 11.6 4.5 8.8 4 5.2C3.9 4.6 4.4 4 5 4Z", "M6 5H8.5L9.8 8.2L8.3 9.6C9 10.9 9.8 11.7 11.1 12.3L12.4 10.8L15 12V14C15 14.7 14.3 15.2 13.6 15.1C9.1 14.4 5.6 11 5 6.4C4.9 5.7 5.3 5 6 5Z"), role="solid", name="handset", acc=True)


@glyph("CallSquare", "a call, in a square", styles=RA)
def callsquare(n):
    return [frame(n), handset(n)]


@glyph("HexagonThree", "three cells", styles=RA)
def hexagons(n):
    c = n / 2
    k, m, t = S(n, (2.5, 1.5, 5), (3.5, 2, 6))
    e = n - 1.5
    out = []
    for i, (x, y) in enumerate(((c, 1.5), (1.5 + k, e - t - (0 if n == 16 else 1)), (n - 1.5 - k, e - t - (0 if n == 16 else 1)))):
        b = y + t + (0 if n == 16 else 1)
        out.append(Part(poly([(x, y), (x + k, y + m), (x + k, b - m), (x, b), (x - k, b - m), (x - k, y + m)], closed=True, r=0.4), name=f"cell{i}", closed=True, acc=i == 0))
    return out


@glyph("LocationLive", "where it is now", styles=RA)
def locationlive(n):
    c = n / 2
    r = S(n, 2, 2)
    return [dot(c, c, r, "here", acc=True), *[Part(arc(c, c, k, a, b), name=f"wave{i}{j}") for i, k in enumerate((S(n, 4.5, 5.5), c - 1.5)) for j, (a, b) in enumerate(((315, 45), (135, 225)))]]


@glyph("CheckmarkCircleSquare", "done, in a circle and a square", styles=RA)
def checksquare(n):
    c = n / 2
    r = S(n, 4.5, 6.5)
    pts = S(n, [(5.5, 8.5), (6.5, 9.5), (9.5, 6.5)], [(7.5, 10.5), (9.5, 12.5), (13.5, 8.5)])
    return [frame(n), ring(c, c, r, "ring"), Part(poly(pts), name="check", acc=True)]


@glyph("MailInboxAll", "every inbox", styles=RA)
def inboxall(n):
    e = n - 1.5
    t = 5.5
    m, k = S(n, (9.5, 1.5), (11.5, 2))
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    k = 2
    return [bx((1.5, t, e, e), "tray", 1.0, join=("lip",)), Part(poly([(1.5, m), (a, m), (a + k, m + k), (b - k, m + k), (b, m), (e, m)], r=0.5), name="lip", join=("tray",)), wire("behind0", (3.5, 3.5), (n - 3.5, 3.5), acc=True), wire("behind1", (5.5, 1.5), (n - 5.5, 1.5), acc=True)]


@glyph("PersonRunning", "someone who runs", styles=RA, offcentre=True)
def running(n):
    names = ("body", "arms", "leg0", "leg1")
    x, y, k, h, q = S(n, (9.5, 5.5, 3, 3, 3), (12.5, 6.5, 4, 4, 3))
    u, v = x - k, y + k
    return [dot(x + 1, 2.5, 1.5, "head"), Part(poly([(x, y), (u, v)]), name="body", join=names), Part(poly([(x - 4 - S(n, 2, 2), y + S(n, 2, 2)), (x - 4, y), (x, y), (x + 2, y + 2), (x + 2 + S(n, 2, 3), y + 2)]), name="arms", acc=True, join=names),
            Part(poly([(u, v), (u + h, v + h), (u + h, S(n, 14.5, 18.5))]), name="leg0", join=names), Part(poly([(u, v), (u - q, v + q), (u - q - S(n, 2, 3), v + q)]), name="leg1", join=names)]


@glyph("NavigationLocationTarget", "the way to a target", styles=RA, offcentre=True)
def navtarget(n):
    x, y = S(n, (12, 4), (15, 5))
    t, w, k = S(n, (7.5, 4.5, 2), (9.5, 4.5, 3))
    e = S(n, 12.5, 15.5)
    return [ring(x, y, S(n, 2.5, 3.5), "target", acc=True), dot(x, y, 1, "bull", acc=True), Part(poly([(n - S(n, 3.5, 4.5), e), (1.5, e), (1.5, w), (t, w)], r=2.0), name="way", join=("head",)), head("head", t, w, k, 1, 0, "way")]


def taken(name, n, *keep):
    """Copies of the parts that a symbol of the first set has under these names, or of all."""
    return [glyphs2.copy_part(p) for p in glyphs2.GLYPHS[name]["raw"](n) if not keep or p.name in keep]


def dual(n, *left, **kw):
    """Two screens side by side; the marks stand on the left or the right one."""
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    c = n / 2
    return [bx((1.5, y0, n - 1.5, y1), "screens", 1.0, join=("fold",)), wire("fold", (c - 0.5, y0), (c - 0.5, y1), join=("screens",))]


@glyph("DualScreenLock", "two screens that are locked", styles=RA)
def duallock(n):
    x, y, w, h = S(n, (11, 8, 1.5, 2), (14, 10, 2, 3))
    return dual(n) + [sq((x - w - 0.5 + (0.5 if n == 20 else 0), y - (0 if n == 16 else 0), x + w + 0.5 - (0.5 if n == 20 else 0), y + h + 1), "body", acc=True, r=0.4, join=("shackle",)), Part(poly([(x - 1, y), (x - 1, y - 2), (x + 1, y - 2), (x + 1, y)]) if False else Path().M(x - 1.5 + 0.0, y + 0.2).V(y - 1).A(1.5, x + 1.5, y - 1).V(y + 0.2).s(), name="shackle", acc=True, join=("body",))]


@glyph("DualScreenVerticalScroll", "two screens that scroll", styles=RA)
def dualscroll(n):
    x, y0, y1, k = S(n, (11.0, 5, 11, 2), (14.0, 6, 14, 2))
    x, k, a, b = S(n, (10.5, 1, 5.5, 10.5), (14.5, 2, 6.5, 13.5))
    tip = lambda name, y, *join: sq((x - 0.5, y - 0.5, x + 0.5, y + 0.5), name, inner=False, acc=True, join=join)  # noqa: E731
    return dual(n) + [head("up", x, a, k, 0, -1, "tip0", acc=True), tip("tip0", a, "up"), head("down", x, b, k, 0, 1, "tip1", acc=True), tip("tip1", b, "down")]


@glyph("DualScreenSpeaker", "two screens and the sound", styles=RA)
def dualspeaker(n):
    pts = S(n, [(9, 7), (11, 7), (12, 6), (12, 10), (11, 9), (9, 9)], [(12, 9), (14, 9), (16, 7), (16, 13), (14, 11), (12, 11)])
    return dual(n) + [Part(poly(pts, closed=True), role="solid", name="speaker", acc=True, join=("rim",)), sq(S(n, (12, 5, 13, 11), (16, 6, 17, 14)), "rim", acc=True, join=("speaker",))]


@glyph("BookOpenText", "a book with its text", styles=RA)
def booktext(n):
    rows = S(n, (6.5, 8.5), (7.5, 9.5, 11.5))
    a, b = S(n, (3.5, 5.5), (4.5, 7.5))
    y0, y1 = S(n, (2.5, 12.5), (3.5, 15.5))
    c = n / 2
    lines = [wire(f"line{i}{j}", (u, y), (v, y), acc=True) for i, y in enumerate(rows) for j, (u, v) in enumerate(((a, b), (n - 1 - b + S(n, 0, 1), n - 1 - a + S(n, 0, 1))))]
    return [bx((1.5, y0, n - 1.5, y1), "book", 1.0, join=("spine",)), wire("spine", (c - 0.5, y0), (c - 0.5, y1 + 1), join=("book",))] + lines


def bubble(n):
    y1 = S(n, 11.5, 14.5)
    a = S(n, 3.5, 4.5)
    e = n - 1.5
    k = S(n, 3, 4)
    return [Part(poly([(1.5, 1.5), (e, 1.5), (e, y1), (a + k, y1), (a, y1 + S(n, 3, 4)), (a, y1), (1.5, y1)], closed=True, r={0: 1.0, 1: 1.0, 2: 1.0, 6: 1.0}), name="bubble", closed=True, join=("tail",)), sq((a - 0.5, y1 + S(n, 2.5, 3.5), a + 0.5, y1 + S(n, 3.5, 4.5)), "tail", inner=False, join=("bubble",))]


@glyph("ChatMore", "more of a chat", styles=RA)
def chatmore(n):
    y = S(n, 6, 7)
    return bubble(n) + [sq((x, y, x + S(n, 1, 2) + S(n, 1, 0), y + S(n, 2, 2) - 0.0), f"dot{i}", acc=True) for i, x in enumerate(S(n, (4, 7, 10), (5, 9, 13)))]


@glyph("CallRectangleLandscape", "a call on a wide screen", styles=RA)
def callwide(n):
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    return [bx((1.5, y0, n - 1.5, y1), "screen", 1.0)] + [handset(n)]


@glyph("Sport", "a ball", styles=RA)
def sport(n):
    c = n / 2
    r = c - 1.5
    names = ("ball", "side0", "side1")
    k = S(n, 3, 4)
    d = S(n, 5, 6.5)
    return [ring(c, c, r, "ball", join=names)] + [Part(Path().M(c + s * d, c - (r * r - d * d) ** 0.5).C(c + s * (d - k - 1), c - 2, c + s * (d - k - 1), c + 2, c + s * d, c + (r * r - d * d) ** 0.5).s(), name=f"side{i}", acc=True, join=names) for i, s in enumerate((-1, 1))]


@glyph("LinkMultiple", "links", styles=RA)
def linkmultiple(n):
    c = n / 2
    out = []
    for i, y in enumerate(S(n, (2.5, 9.5), (2.5, 11.5))):
        b = y + S(n, 4, 6)
        m = S(n, 4, 5.5)
        q = S(n, 4.5, 5.5)
        r = S(n, 2, 3)
        g = S(n, 6.5, 8.5)
        out += [Part(Path().M(g, y).H(1.5 + r).A(r, 1.5 + r, b, sweep=0).H(g).s(), name=f"left{i}", acc=i == 0), Part(Path().M(n - g, y).H(n - 1.5 - r).A(r, n - 1.5 - r, b).H(n - g).s(), name=f"right{i}", acc=i == 0)]
        out += [wire(f"bar{i}", (S(n, 5.5, 6.5), (y + b) / 2), (S(n, 10.5, 13.5), (y + b) / 2), acc=i == 0)]
    return out


@glyph("LearningApp", "an app to learn with", styles=RA)
def learning(n):
    c = n / 2
    a, w, h = S(n, (5, 5, 2.5), (6.5, 6.5, 3))
    y = S(n, 6.5, 8)
    k = S(n, 3, 4)
    return [frame(n), Part(poly([(c, y - h), (c + w, y), (c, y + h), (c - w, y)], closed=True), role="solid", name="cap", acc=True), Part(S(n, "M5 9L8 10.5L11 9V11C10.2 11.8 9.2 12.2 8 12.2C6.8 12.2 5.8 11.8 5 11Z", "M6 11L10 13L14 11V13.8C13 14.8 11.6 15.3 10 15.3C8.4 15.3 7 14.8 6 13.8Z"), role="solid", name="hood", acc=True)]


@glyph("ComposePage", "write a page", styles=RA)
def compose(n):
    a, e = S(n, 2.5, 3.5), n - 1.5
    b = n - a
    rows = S(n, (4.5, 6.5), (5.5, 7.5, 9.5))
    y = S(n, 10.5, 13.5)
    return [page(n)] + [wire(f"line{i}", (S(n, 5.5, 6.5), r), (S(n, 10.5, 13.5), r)) for i, r in enumerate(rows)] + [wire("typed", (S(n, 5.5, 6.5), y), (S(n, 7.5, 9.5), y)), wire("cursor", (S(n, 9.5, 11.5), y - 1), (S(n, 9.5, 11.5), y + 1), acc=True)]


@glyph("DocumentBorderPrint", "the border of a page, printed", styles=RA)
def borderprint(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    y0, y1 = S(n, (3.5, 12.5), (3.5, 16.5))
    return [page(n)] + [sq(q, f"dash{i}", acc=True) for i, q in enumerate(S(n, ((5, 4, 7, 5), (9, 4, 11, 5), (5, 11, 7, 12), (9, 11, 11, 12), (5, 7, 6, 9), (10, 7, 11, 9)), ((6, 4, 9, 5), (11, 4, 14, 5), (6, 15, 9, 16), (11, 15, 14, 16), (6, 7, 7, 9), (6, 11, 7, 13), (13, 7, 14, 9), (13, 11, 14, 13))))]


@glyph("ClockBill", "a bill that is due", styles=RA, offcentre=True)
def clockbill(n):
    x, y, r = S(n, (11, 11, 3.5), (14, 14, 4.5))
    k = S(n, 10.5, 13.5)
    pts = S(n, [(5.5, 14.5), (2.5, 14.5), (2.5, 1.5), (12.5, 1.5), (12.5, 5.5)], [(7.5, 18.5), (3.5, 18.5), (3.5, 1.5), (15.5, 1.5), (15.5, 7.5)])
    h = S(n, (10.5, 9.5, 11.5), (13.5, 11.5, 14.5))
    return [Part(poly(pts, r=1.0), name="bill"), wire("line0", (S(n, 5.5, 6.5), 4.5), (S(n, 9.5, 12.5), 4.5)), wire("line1", (S(n, 5.5, 6.5), S(n, 6.5, 7.5)), (S(n, 6.5, 9.5), S(n, 6.5, 7.5))), ring(x, y, r, "clock", acc=True), Part(poly([(h[0], h[1]), (h[0], h[2]), (h[0] + 2, h[2])]), name="hands", acc=True)]


@glyph("SlideTextCursor", "a slide in which text is typed", styles=RA)
def slidecursor(n):
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    x = S(n, 11.5, 14.5)
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    return [bx((1.5, y0, n - 1.5, y1), "slide", 1.0), wire("line0", (4.5, a), (S(n, 7.5, 10.5), a)), wire("line1", (4.5, S(n, 8.5, 9.5)), (S(n, 7.5, 10.5), S(n, 8.5, 9.5))), wire("bar", (x, a), (x, b), acc=True, join=("cap0", "cap1")), wire("cap0", (x - 1, a), (x + 1, a), acc=True, join=("bar",)), wire("cap1", (x - 1, b), (x + 1, b), acc=True, join=("bar",))]


@glyph("CallPark", "a call that is parked", styles=RA)
def callpark(n):
    x, y0, y1 = S(n, (10.5, 2.5, 8.5), (12.5, 2.5, 10.5))
    w, r = S(n, (4, 1.5), (6, 2))
    return [Part(S(n, "M2 3H4.5L5.8 6L4.6 7.2C5.3 8.6 6.4 9.7 7.8 10.4L9 9.2L12 10.5V13C12 13.6 11.5 14 10.9 13.9C5.8 13.2 2 9.3 1.1 4.1C1 3.5 1.4 3 2 3Z", "M2 4H5.2L6.8 7.8L5.3 9.3C6.2 11.2 7.7 12.7 9.6 13.6L11.1 12.1L15 13.7V17C15 17.7 14.4 18.1 13.7 18C7.2 17.2 2 12.2 1.1 5.3C1 4.6 1.4 4 2 4Z"), role="solid", name="handset"),
            wire("stem", (x, y0), (x, y1 - 1), acc=True, join=("bowl",)), Part(poly([(x, y0), (x + w, y0), (x + w, y0 + 2 * r), (x, y0 + 2 * r)], closed=True, r={1: r - 0.25, 2: r - 0.25}), name="bowl", closed=True, acc=True, join=("stem",))]


@glyph("PersonTentative", "someone who may come", styles=RA)
def tentative(n):
    c = n / 2
    r = c - 1.5
    return [Part(arc(c, c, r, a + S(n, 14, 11), a + S(n, 46, 49)), name=f"dash{i}", acc=True) for i, a in enumerate(range(0, 360, 60))] + [dot(c, S(n, 6, 7), 2, "head"), Part(S(n, "M4.5 11.5C5 9.8 6.3 9 8 9C9.7 9 11 9.8 11.5 11.5C10.6 11.8 9.4 12 8 12C6.6 12 5.4 11.8 4.5 11.5Z", "M5.5 14.3C6 12.2 7.8 11 10 11C12.2 11 14 12.2 14.5 14.3C13.4 15.4 11.8 16 10 16C8.2 16 6.6 15.4 5.5 14.3Z"), role="solid", name="body")]


@glyph("CropInterim", "a crop that is not final", styles=RA)
def cropinterim(n):
    a, b = S(n, (4.5, 11.5), (4.5, 15.5))
    e = n - 1
    d = S(n, ((1, 3), (6, 8), (9, 10)), ((1, 3), (7, 9), (11, 13)))
    return [Part(poly([(a, 1.5), (a, b), (n - 1.5, b)]), name="near"), Part(poly([(1.5, a), (b, a), (b, n - 1.5)]), name="far", join=("near",))][:1] + [sq(q, f"dash{i}", acc=True) for i, q in enumerate(S(n, ((1, 4, 3, 5), (6, 4, 8, 5), (10, 4, 12, 5), (11, 7, 12, 9), (11, 13, 12, 15)), ((1, 4, 3, 5), (7, 4, 9, 5), (11, 4, 13, 5), (15, 4, 16, 6), (15, 8, 16, 10), (15, 12, 16, 14), (15, 17, 16, 19))))]


@glyph("MathFormula", "a formula", styles=RA)
def formula(n):
    x0, x1, y0, y1 = S(n, (9.5, 13.5, 7.5, 11.5), (11.5, 17.5, 9.5, 15.5))
    f = S(n, "M7.5 2.5H6.5A2 2 0 0 0 4.5 4.5V13.5", "M9.5 2.5H8.5A2.5 2.5 0 0 0 6 5V17.5")
    a = S(n, 4.5, 5.5)
    return [Part(Path().M(S(n, 7.5, 9.5), 1.5).H(a + 2).A(2, a, 3.5, sweep=0).V(n - 1.5).s(), name="f", join=("bar",)), wire("bar", (1.5, S(n, 6.5, 7.5)), (S(n, 7.5, 9.5), S(n, 6.5, 7.5)), join=("f",)), wire("x0", (x0, y0 + S(n, 1, 1)), (x1, y1 + S(n, 1, 1)), acc=True, join=("x1",)), wire("x1", (x1, y0 + 1), (x0, y1 + 1), acc=True, join=("x0",))]


@glyph("ProductionCheckmark", "a production that is right", styles=RA)
def production(n):
    e = n - 1.5
    y0, y1 = S(n, (10.5, 14.5), (12.5, 18.5))
    r = (y1 - y0) / 2
    m = (y0 + y1) / 2
    pts = S(n, [(4.5, 4.5), (7.5, 7.5), (12.5, 2.5)], [(5.5, 5.5), (8.5, 8.5), (15.5, 1.5)])
    return [Part(rrect(1.5, y0, e, y1, r), name="belt", closed=True), *[sq((x, m - 0.5, x + 1, m + 0.5), f"wheel{i}") for i, x in enumerate(S(n, (4, 11), (5, 14)))], Part(poly(pts), name="check", acc=True)]


@glyph("DocumentMultiplePercent", "a share of the pages", styles=RA)
def percent(n):
    e = n - 1.5
    b = S(n, (4.5, 1.5, 14.5, 12.5), (4.5, 1.5, 18.5, 15.5))
    x0, y0, x1, y1 = S(n, (7.5, 9.5, 11.5, 5.5), (8.5, 11.5, 14.5, 5.5))
    return [wire("back", (1.5, S(n, 4.5, 5.5)), (1.5, e), (S(n, 11.5, 14.5), e), r=1.0), bx(b, "page", 1.0), wire("slash", (x0, y0), (x1, y1), acc=True), sq((7, 4, 9, 6) if n == 20 else (7, 4, 8, 5), "ring0", acc=True), sq((14, 11, 16, 13) if n == 20 else (11, 10, 12, 11), "ring1", acc=True)]


@glyph("NotePin", "a note that is pinned", styles=RA)
def notepin(n):
    e = n - 1.5
    c = n / 2
    y = S(n, 4.5, 5.5)
    k = S(n, 4, 5)
    q = S(n, 9.5, 12.5)
    return [Part(poly([(c - 3.5, y), (1.5, y), (1.5, e), (e - k, e), (e, e - k), (e, y), (c + 3.5, y)], r={1: 1.0, 2: 1.0, 5: 1.0}), name="note"), dot(c, S(n, 3, 3), 2, "pin", acc=True, join=("needle",)), sq((c - 1, 4, c + 1, S(n, 8, 10)), "needle", acc=True, join=("pin",))]


@glyph("TextAddT", "add text", styles=RA)
def addt(n):
    x = S(n, 5.5, 6.5)
    e = n - 1.5
    w = S(n, 4, 5)
    q = S(n, 11.5, 14.5)
    k = S(n, 3, 4)
    return [Part(poly([(x - w, S(n, 3.5, 3.5)), (x - w, 1.5), (x + w, 1.5), (x + w, S(n, 3.5, 3.5))]), name="top", join=("stem",)), wire("stem", (x, 1.5), (x, e), join=("top",)), wire("plus0", (q - k, q), (q + k, q), acc=True, join=("plus1",)), wire("plus1", (q, q - k), (q, q + k), acc=True, join=("plus0",))]


@glyph("Icons", "symbols of every kind", styles=RA)
def icons(n):
    e = n - 1.5
    a = S(n, 5.5, 7.5)
    b = n - a
    r = (a - 1.5) / 2
    q = 1.5 + r
    return [ring(q, q, r, "circle"), bx((b, 1.5, e, a), "square", 0.5), Part(poly([(1, n - 1), (q, b - 0.5), (a + 0.5, n - 1)], closed=True), role="solid", name="triangle"), wire("plus0", (b, n - q), (e, n - q), acc=True, join=("plus1",)), wire("plus1", (n - q, b), (n - q, e), acc=True, join=("plus0",))]


@glyph("ChatHistory", "earlier chats", styles=RA)
def chathistory(n):
    x, y, k = S(n, (7.5, 3.5, 3), (9.5, 4.5, 4))
    return bubble(n) + [Part(poly([(x, y), (x, y + k), (x + k, y + k)]), name="hands", acc=True)]


@glyph("ImageAltText", "what a picture shows, in words", styles=RA)
def alttext(n):
    e = n - 1.5
    b = S(n, 9.5, 11.5)
    x, y = S(n, (5, 4), (6, 5))
    k = S(n, 4, 5)
    return [bx((1.5, 1.5, e, b), "picture", 1.0, join=("hill",)), sq((x - 1, y, x + 1, y + 2), "sun"), Part(poly([(e - 2 * k, b), (e - k, b - k), (e - 1, b - 1)]), name="hill", join=("picture",)), wire("line0", (1.5, b + S(n, 3, 4)), (e, b + S(n, 3, 4)), acc=True), wire("line1", (1.5, b + S(n, 5, 7)), (S(n, 9.5, 11.5), b + S(n, 5, 7)), acc=True)]


@glyph("CursorHover", "a pointer over a thing", styles=RA)
def cursorhover(n):
    e = n - 1.5
    y = S(n, 8.5, 10.5)
    pts = S(n, [(8, 7), (14, 11), (11, 11.5), (9.5, 14.5)], [(10, 8.5), (18, 14), (14, 14.5), (12, 18.5)])
    x = S(n, 5.5, 6.5)
    return [Part(poly([(x, y), (1.5, y), (1.5, 1.5), (e, 1.5), (e, S(n, 7.5, 9.5))], r=1.0), name="thing"), Part(poly(pts, closed=True), role="solid", name="pointer", acc=True)]
