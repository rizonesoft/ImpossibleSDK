"""The second part of the set: symbols that carry a mark at the lower right and have a drawing of their own for it."""
import glyphs2
from core import Part, Path, circle, poly, rrect
from glyphs2 import S, bx, il, iv, sq
from more import GROUNDS, SAY2, SAY3, SAY4, glyph, marks
from more_shapes import dot

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


def frame(n, x=0, y=0, up=0, r=1.0):
    return bx((1.5 + x, 1.5 + y, n - 1.5 - x, n - 1.5 - up), "frame", r)


def ground_of(base, own="", styles=RF, **kw):
    """The ground under this name; own: what it means, when it is a symbol by itself as well."""
    def keep(draw):
        GROUNDS[base] = draw
        if own:
            glyph(base, own, styles=styles, offcentre=True, **kw)(draw)
        return draw
    return keep


def words(n, *rows):
    """Lines of text by their ends and heights, for 16 px and 20 px."""
    return [il(a, b, y, f"line{i}") for i, (a, b, y) in enumerate(S(n, *rows))]


@ground_of("Slide")
def _(n):
    return [frame(n, y=1, up=2)] + words(n, ((4.5, 8.5, 5.5),), ((4.5, 11.5, 6.5),))


@ground_of("SlideText", "a slide with text")
def _(n):
    return [frame(n, y=1, up=2)] + words(n, ((4.5, 11.5, 5.5), (4.5, 9.5, 8.5)), ((4.5, 15.5, 6.5), (4.5, 12.5, 9.5), (4.5, 9.5, 12.5)))


@ground_of("SlideTextTitle", "a slide with a title and text")
def _(n):
    return [frame(n, y=1, up=2), sq(S(n, (4, 5, 12, 7), (4, 5, 16, 8)), "title")] + words(n, ((4.5, 7.5, 9.5),), ((4.5, 9.5, 11.5),))


@ground_of("Channel", "a channel: a list at the side of what is said")
def _(n):
    x = S(n, 5.5, 6.5)
    return [frame(n, r=1.0), iv(x, 3.5, n - 3.5, "rail")] + words(n, ((8.5, 11.5, 4.5), (8.5, 10.5, 7.5)), ((9.5, 15.5, 5.5), (9.5, 13.5, 8.5)))


@ground_of("Drawer", "a chest of drawers")
def _(n):
    y, c = S(n, 7.5, 9.5), n / 2
    return [frame(n, r=1.0), Part(poly([(1.5, y), (n - 1.5, y)]), name="shelf", inner=True, join=("frame",), knock_d=Path().M(2.5, y).H(n - 2.5).s())] + words(n, ((6.5, 9.5, 4.5), (6.5, 9.5, 10.5)), ((8.5, 11.5, 5.5), (8.5, 11.5, 13.5)))


def door(n, dx=0):
    return glyphs2.moved([bx(S(n, (3.5, 1.5, 12.5, 14.5), (4.5, 1.5, 15.5, 18.5)), "door", 0.5), Part(dot(*S(n, (6, 8), (7, 10))), role="solid", name="knob", inner=True)], dx)


glyph("Door", "a door", styles=RF)(door)
GROUNDS["Door"] = lambda n: door(n, S(n, -2, -3))


def tape(n, y):
    a, q = S(n, (4, 2.5), (5, 3.5))
    b = n - a
    return [Part(circle(x, y, q), name=f"reel{x}", fill=True, closed=True, join=("tape",)) for x in (a, b)] + [Part(poly([(a, y + q), (b, y + q)]), name="tape", join=(f"reel{a}", f"reel{b}"))] + \
           [Part(dot(x, y), role="solid", name=f"hub{x}", inner=True) for x in (a, b)]


glyph("Voicemail", "voice mail: a tape with two reels", styles=RF)(lambda n: tape(n, n / 2))
GROUNDS["Voicemail"] = lambda n: tape(n, S(n, 6, 7))


@ground_of("GiftCard", "a gift card")
def _(n):
    y, x = S(n, 8.5, 10.5), S(n, 5.5, 6.5)
    return [frame(n, y=1, up=2, r=1.0), Part(poly([(1.5, y), (n - 1.5, y)]), name="band", inner=True, join=("frame", "tie", "bow"), knock_d=Path().M(2.5, y).H(n - 2.5).s()),
            Part(poly([(x, 2.5), (x, n - 3.5)]), name="tie", inner=True, join=("frame", "band", "bow"), knock_d=Path().M(x, 3.5).V(n - 4.5).s()), Part(poly([(x - 2, y - 2), (x, y), (x + 2, y - 2)]), name="bow", inner=True, join=("band", "tie"))]


@ground_of("TextBox")
def _(n):
    m = S(n, 7.5, 9.5)
    a, z, t, e = S(n, (4.5, 10.5, 4.5, 10.5), (5.5, 13.5, 5.5, 13.5))
    return [frame(n, r=0.5), Part(poly([(a, t + 1), (a, t), (z, t), (z, t + 1)]), name="bar", inner=True, join=("stem",)), Part(poly([(m, t), (m, e)]), name="stem", inner=True, join=("bar",))]


@ground_of("TaskListSquare", "a list of tasks in a square")
def _(n):
    ticks = S(n, ([(4.5, 5.5), (5.5, 6.5), (7.5, 4.5)], [(4.5, 10.5), (5.5, 11.5), (7.5, 9.5)]), ([(4.5, 6.5), (5.5, 7.5), (7.5, 5.5)], [(4.5, 13.5), (5.5, 14.5), (7.5, 12.5)]))
    return [frame(n)] + [Part(poly(t), name=f"tick{i}", inner=True) for i, t in enumerate(ticks)] + words(n, ((9.5, 11.5, 5.5), (9.5, 11.5, 10.5)), ((10.5, 15.5, 6.5), (10.5, 15.5, 13.5)))


@ground_of("TextBulletListSquare")
def _(n):
    ys = S(n, (4.5, 7.5, 10.5), (5.5, 9.5, 13.5))
    return [frame(n)] + [sq((4, y - 0.5, 5, y + 0.5), f"p{y}") for y in ys] + [il(7.5, n - 4.5, y, f"l{y}") for y in ys]


@ground_of("MailInbox", "the inbox: a tray for mail")
def _(n):
    y, x, k = S(n, (8.5, 4.5, 2), (11.5, 5.5, 2))
    e = n - 1.5
    pts = [(1.5, y), (x, y), (x + k, y + k), (n - x - k, y + k), (n - x, y), (e, y)]
    return [frame(n), Part(poly(pts), name="tray", inner=True, join=("frame",), knock_d=poly([(2.5, y)] + pts[1:-1] + [(e - 1, y)]))]


@ground_of("Flash")
def _(n):
    pts = S(n, [(4.5, 1.5), (9.5, 1.5), (8.5, 5.5), (11.5, 5.5), (4.5, 14.5), (5.5, 9.5), (2.5, 9.5)], [(5.5, 1.5), (11.5, 1.5), (10.5, 7.5), (14.5, 7.5), (5.5, 18.5), (6.5, 12.5), (2.5, 12.5)])
    return [Part(poly(pts, closed=True, r=0.5), name="bolt", fill=True, closed=True)]


@ground_of("Square", "a square", styles=RF)
def _(n):
    return [frame(n)]


@ground_of("Stack", "a stack: sheets one above the other")
def _(n):
    c, k, h, t, g = S(n, (7.5, 6, 3, 2.5, 3), (9.5, 8, 4, 2.5, 4))
    return [Part(poly([(c, t), (c + k, t + h), (c, t + 2 * h), (c - k, t + h)], closed=True), name="sheet", fill=True, closed=True)] + [Part(poly([(c - k, t + h + g * i), (c, t + 2 * h + g * i), (c + k, t + h + g * i)]), name=f"under{i}") for i in (1, 2)]


@ground_of("DualScreen")
def _(n):
    m = n / 2 - 0.5
    return [bx((1.5, 2.5, n - 2.5, n - 2.5), "frame", 1.0, join=("hinge",)), Part(poly([(m, 2.5), (m, n - 2.5)]), name="hinge", inner=True, join=("frame",), knock_d=Path().M(m, 3.5).V(n - 3.5).s())]


@ground_of("BankCard")
def _(n):
    return [frame(n, y=1, up=S(n, 2, 3)), sq((2, S(n, 4, 6), n - 2, S(n, 6, 8)), "stripe")] + words(n, ((4.5, 5.5, 9.5),), ((4.5, 7.5, 11.5),))


@ground_of("Shifts", "shifts: a clock in a square")
def _(n):
    c, t = S(n, (7.5, 4.5), (9.5, 5.5))
    return [frame(n), Part(poly([(c, t), (c, c), (c + S(n, 3, 4), c)]), name="hands", inner=True)]


@ground_of("Braces", "braces, as in code", styles=R)
def _(n):
    m, a, b, k = S(n, (7.5, 1.5, 5.5, 1), (9.5, 1.5, 6.5, 1))
    e = 2 * m - 1.5
    left = [(b, 1.5), (a + 2, 1.5), (a + 2, m - 1), (a, m), (a + 2, m + 1), (a + 2, e), (b, e)]
    side = lambda f: poly([(f(x), y) for x, y in left], r={1: 1.0, 5: 1.0})
    return [Part(side(lambda x: x), name="left"), Part(side(lambda x: n - x), name="right")]


@ground_of("Album", "an album: a cover with a picture")
def _(n):
    x = S(n, 4.5, 5.5)
    return [frame(n), Part(poly([(x, 1.5), (x, n - 1.5)]), name="spine", inner=True, join=("frame",), knock_d=Path().M(x, 2.5).V(n - 2.5).s()), Part(poly(S(n, [(7.5, 10.5), (9.5, 8.5), (11.5, 10.5)], [(7.5, 13.5), (11.5, 9.5), (15.5, 13.5)])), name="hill", inner=True), Part(dot(*S(n, (11, 5), (12, 6))), role="solid", name="sun", inner=True)]


@ground_of("Crown", "a crown")
def _(n):
    pts, y = S(n, ([(1.5, 3.5), (4.5, 6.5), (8, 2.5), (11.5, 6.5), (14.5, 3.5), (13.5, 12.5), (2.5, 12.5)], 12.5), ([(1.5, 4.5), (5.5, 8.5), (10, 3.5), (14.5, 8.5), (18.5, 4.5), (17.5, 16.5), (2.5, 16.5)], 16.5))
    return [Part(poly(pts, closed=True, r={5: 0.5, 6: 0.5}), name="crown", fill=True, closed=True)]


@ground_of("Organization", "how an organization is made up")
def _(n):
    a, m, z = S(n, (1.5, 7.5, 13.5), (1.5, 9.5, 17.5))
    w, h = S(n, (4, 4), (6, 6))
    y = S(n, 7.5, 9.5)
    return [bx((m - w / 2, 1.5, m + w / 2, 1.5 + h), "top", join=("stem",)), bx((a, z - h, a + w, z), "left", join=("tree",)), bx((z - w, z - h, z, z), "right", join=("tree",)),
            Part(poly([(m, 1.5 + h), (m, y)]), name="stem", join=("top", "tree")), Part(poly([(a + w / 2, z - h), (a + w / 2, y), (z - w / 2, y), (z - w / 2, z - h)]), name="tree", join=("stem", "left", "right"))]


@ground_of("Form", "a form to fill in")
def _(n):
    return [frame(n)] + words(n, ((4.5, 8.5, 4.5), (8.5, 11.5, 11.5)), ((4.5, 9.5, 4.5), (4.5, 9.5, 11.5))) + [Part(rrect(4.5, y, n - 4.5, y + 3, 0), name=f"field{y}", inner=True, closed=True) for y in S(n, (6.5,), (6.5, 13.5))]


@ground_of("PersonSquare", "a person in a square")
def _(n):
    c, y, q, s, w = S(n, (8, 6, 1.5, 12.5, 3.5), (10, 7, 2.5, 15.5, 4.5))
    return [frame(n), Part(circle(c, y, q), name="face", inner=True, closed=True), Part(Path().M(c - w, s).V(s - 1).A(2, c - w + 2, s - 3).H(c + w - 2).A(2, c + w, s - 1).V(s).Z().s(), name="body", inner=True, closed=True)]


@ground_of("SoundWaveCircle", "a sound wave in a ring")
def _(n):
    c = n / 2
    return [Part(circle(c, c, c - 1.5), name="ring", fill=True, closed=True)] + [iv(x, a, b, f"bar{x}") for x, a, b in S(n, ((4.5, 7.5, 8.5), (6.5, 5.5, 10.5), (8.5, 4.5, 11.5), (10.5, 6.5, 9.5)), ((5.5, 8.5, 11.5), (7.5, 6.5, 13.5), (9.5, 5.5, 14.5), (11.5, 7.5, 12.5), (13.5, 8.5, 11.5)))]


def code(n, y):
    k, a, b = S(n, (2, 6.5, 9.5), (3, 7.5, 12.5))
    return [frame(n), Part(poly([(a, y - k), (a - k, y), (a, y + k)]), name="open", inner=True), Part(poly([(b, y - k), (b + k, y), (b, y + k)]), name="close", inner=True)]


glyph("CodeBlock", "a block of code", styles=RF, offcentre=True)(lambda n: code(n, n / 2 - 0.5))
GROUNDS["CodeBlock"] = lambda n: code(n, S(n, 6.5, 8.5))


@ground_of("ProjectionScreen", "a screen to project on")
def _(n):
    c, y, e = S(n, (7.5, 10.5, 14.5), (9.5, 13.5, 18.5))
    return [Part(poly([(1.5, 1.5), (n - 1.5, 1.5)]), name="roll", join=("screen",)), Part(poly([(2.5, 1.5), (2.5, y), (n - 2.5, y), (n - 2.5, 1.5)]), name="screen", fill=True, closed=True, join=("roll", "pull")), Part(poly([(c, y), (c, e)]), name="pull", join=("screen",))]


@ground_of("LayerDiagonal", "layers, one behind the other")
def _(n):
    k, w = S(n, (3, 7), (4, 9))
    a = 1.5
    return [bx((a, a, a + w, a + w), "front")] + [Part(poly([(a + w + k * i, a + k * i), (a + w + k * i, a + w + k * i), (a + k * i, a + w + k * i)], r=0.5), name=f"layer{i}") for i in (1, 2)]


@ground_of("Trophy", "a trophy")
def _(n):
    a, b, y, e = S(n, (4.5, 11.5, 8.5, 14.5), (5.5, 14.5, 11.5, 18.5))
    m, r = (a + b) / 2, (b - a) / 2
    return [Part(Path().M(a, 1.5).H(b).V(y - r + 1).A(r, a, y - r + 1).Z().s(), name="cup", fill=True, closed=True, join=("left", "right", "stem")),
            Part(poly([(a, 3.5), (1.5, 3.5), (1.5, S(n, 5.5, 6.5)), (a, S(n, 7.5, 9.5))], r={1: 0.5, 2: 1}), name="left", join=("cup",)), Part(poly([(b, 3.5), (n - 1.5, 3.5), (n - 1.5, S(n, 5.5, 6.5)), (b, S(n, 7.5, 9.5))], r={1: 0.5, 2: 1}), name="right", join=("cup",)),
            Part(rrect(m - 1, y + 0.5, m + 1, e, 0), role="solid", name="stem", join=("cup", "foot")), Part(poly([(a + S(n, 0, 1), e), (b - S(n, 0, 1), e)]), name="foot", join=("stem",))]


SAY6 = {**SAY4, **SAY3, **SAY2, **{h: (h, s) for h, s in (
    ("Slide", "a slide"), ("SlideText", "a slide with text"), ("SlideTextTitle", "a title on a slide"), ("Channel", "a channel"), ("Drawer", "a drawer"), ("Door", "a door"), ("Voicemail", "voice mail"), ("GiftCard", "a gift card"),
    ("TextBox", "a text box"), ("TaskListSquare", "the tasks"), ("TextBulletListSquare", "a list"), ("MailInbox", "the inbox"), ("Flash", "the flash"), ("Square", "a square"), ("Stack", "a stack"),
    ("DualScreen", "a device with two screens"), ("Shifts", "shifts"), ("Braces", "code"), ("Album", "an album"), ("Crown", "a crown"), ("Organization", "the organization"), ("Form", "a form"), ("PersonSquare", "a person"),
    ("SoundWaveCircle", "a sound"), ("CodeBlock", "a block of code"), ("ProjectionScreen", "the projection screen"), ("LayerDiagonal", "a layer"), ("Trophy", "a trophy"), ("RectangleLandscape", "a wide rectangle"))},
    "TabDesktop": ("TabPage", "a tab"), "ShoppingBag": ("Shop", "the shopping bag"), "CreditCard": ("BankCard", "a bank card"), "BuildingRetail": ("Shop", "the shop")}
marks((("Slide", "Add Search Settings Link Record ArrowForward"), ("SlideText", "Edit Person Sparkle"), ("SlideTextTitle", "Add Checkmark"), ("Channel", "Add Dismiss Subtract Alert ArrowLeft ArrowRight"),
       ("Drawer", "Add Dismiss Subtract Play"), ("Door", "Add Search Tag ArrowLeft ArrowRight"), ("Voicemail", "Subtract"), ("GiftCard", "Add ArrowRight"), ("TextBox", "Checkmark More"),
       ("TaskListSquare", "Add Person Settings Sparkle"), ("TextBulletListSquare", "Clock Search Shield Warning Toolbox"), ("MailInbox", "Add Checkmark Dismiss Person ArrowDown"),
       ("Flash", "Add Checkmark Play"), ("Square", "Add Dismiss ArrowForward"), ("Stack", "Add ArrowForward"), ("DualScreen", "Add Dismiss Clock Settings ArrowRight ArrowUp"),
       ("Shifts", "Add Checkmark"), ("Braces", "Checkmark Dismiss"), ("Album", "Subtract"), ("Organization", "Add"), ("PersonSquare", "Add Checkmark"),
       ("SoundWaveCircle", "Subtract"), ("CodeBlock", "Edit"), ("ProjectionScreen", "Dismiss"), ("TabDesktop", "Clock Copy Image Link Search"),
       ("RectangleLandscape", "Clock Sync Sparkle"), ("ShoppingBag", "Add Checkmark Dismiss Pause Play Percent Tag ArrowLeft"), ("CreditCard", "Clock Person"),
       ("BuildingRetail", "Money More Shield Toolbox")), SAY6)
