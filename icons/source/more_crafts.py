"""The second part of the set: a handset, a brush and other tools as marks, flags and machines, the fortieth batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, sq
from more import glyph, ground, with_mark
from more_arrows import RA, RFA, arrow
from more_inside import inside, text
from more_marks import block, box, line, mark_kind
from more_nodes import wire


@mark_kind("ringer", "Call", "call {}")
def _(n, b):
    """The two ends of a receiver and the curved grip between them, in one solid."""
    w, k = S(n, (8, 3), (10, 4))
    x, y, q = b - w, b - w, w - k
    return [block(Path().M(x, y).H(x + k).V(y + k).H(x + 2).A(q - 2, b - k, b - 2, sweep=0).V(b - k).H(b).V(b).H(b - k).A(q, x, y + k).Z(), "cut round")]


@mark_kind("brush", "Brush", "the style of {}")
def _(n, b):
    k, w = S(n, (4, 3), (6, 4))
    x, y = b - 0.5, b - S(n, 7.5, 10.5)
    return [line(poly([(x, y), (x - k, y + k)]), "handle", "hair"), block(Path().M(x - k + 1, y + k + 0.5).L(x - k - 1 + 0.5, y + k - 1).L(x - k - w + 0.5, y + k + 1).L(x - k - w - 0.5, b).L(x - k - 0.5, b).Z(), "hair", "handle")]


@mark_kind("backs", "ArrowDoubleBack", "all the way back from {}")
def _(n, b):
    k = S(n, 3, 4)
    y = b - 0.5 - k
    return [line(poly([(x + k, y - k), (x, y), (x + k, y + k)]), f"chevron{i}") for i, x in enumerate((b - 0.5 - 2 * k - 1, b - 0.5 - k))]


for _name, _base, _kind, _say in (

        ("PersonCall", "Contact", "ringer", "call a person"), ("PeopleCall", "People", "ringer", "call more than one person"),
        ("ClipboardBrush", "Clipboard", "brush", "the style of what was copied"), ("WindowBrush", "GenericApp", "brush", "the style of a window"),

        ("MailArrowDoubleBack", "Mail", "backs", "answer everybody"), ("ChatArrowDoubleBack", "Message", "backs", "answer everybody in the chat")):
    glyph(_name, _say, styles=RA if _name in ("ClipboardBrush", "WindowBrush") else RFA, offcentre=True)(with_mark(_base, _kind))


# ---------------------------------------------------------------- flags
@glyph("FlagPride", "the flag with stripes", styles=RA, offcentre=True)
def flag(n):
    y0, y1, e = S(n, (1.5, 10.5, 14.5), (1.5, 13.5, 18.5))
    d = (y1 - y0) / 3
    return [wire("pole", (1.5, y0), (1.5, n - 1.5), join=("cloth",)), bx((1.5, y0, e, y1), "cloth", 0.5, join=("pole",)),
            *[wire(f"stripe{i}", (1.5, y), (e, y), inner=True, acc=True, join=("cloth", "pole")) for i, y in enumerate((y0 + d, y0 + 2 * d))]]


# ---------------------------------------------------------------- machines
@glyph("DriveTrain", "the wheels and what turns them", styles=RA, offcentre=True)
def drive(n):
    e, c = S(n, (14, 7.5), (18, 9.5))
    ys = (3.5, n - 3.5)
    return [*[sq((x, y - 2.5, x + 3, y + 2.5), f"wheel{i}{j}", inner=False, join=(f"axle{j}",)) for i, x in enumerate((1, e - 3)) for j, y in enumerate(ys)],
            *[wire(f"axle{j}", (3.5, y), (e - 2.5, y), join=(f"wheel0{j}", f"wheel1{j}", "shaft")) for j, y in enumerate(ys)], wire("shaft", (c, 4.5), (c, n - 4.5), acc=True, join=("axle0", "axle1"))]


@glyph("Transmission", "the gears of a car", styles=RA, offcentre=True)
def gears(n):
    a, m, b = S(n, (2.5, 7.5, 12.5), (2.5, 9.5, 16.5))
    balls = ((a, a), (a, b), (m, a), (m, b), (b, a))
    return [*[sq((x - 1.5, y - 1.5, x + 1.5, y + 1.5), f"gear{i}", inner=False, acc=i == 0, join=("lever0", "lever1", "lever2")) for i, (x, y) in enumerate(balls)],
            *[wire(f"lever{i}", (x, a + 2), (x, b - 2), join=("across", *[f"gear{j}" for j in range(5)])) for i, x in enumerate((a, m))], wire("lever2", (a, m), (b, m), (b, a + 2), r=1.0, join=("lever0", "lever1", "gear4"))]


@glyph("LocationArrow", "the way that you look", styles=("regular", "filled"), mirror=True)
def pointer(n):
    a, b, c, m = S(n, (1.5, 14.5, 9.5, 6.5), (1.5, 18.5, 12.5, 7.5))
    return [Part(poly([(b, a), (c, b), (m + S(n, 0.5, 1), n - m - S(n, 0.5, 1)), (a, n - c)], closed=True), name="arrow", fill=True, closed=True)]


# ---------------------------------------------------------------- letters in things
glyph("ClipboardLetter", "a letter that was copied", styles=RA)(lambda n: [*ground("Clipboard", n), *inside(text("A", 6, 8, (5,), (7,))(n), n / 2, S(n, 10, 12))])
glyph("RatingMature", "for grown-ups", styles=RFA)(lambda n: [bx((1.5, 1.5, n - 1.5, n - 1.5), "square", 1.0), *inside(text("M", 6, 8, (6,), (8,))(n), n / 2, n / 2)])


@glyph("InkStrokeArrowDown", "a stroke, and down from there", styles=RA, offcentre=True)
def stroke_down(n):
    y, e, c = S(n, (2.5, 13.5, 7.5), (3.5, 17.5, 9.5))
    d = [(1.5 + 2 * i, y + (0 if i % 2 else 2)) for i in range(S(n, 7, 9))]
    return [wire("stroke", *d), *arrow([(c, S(n, 7.5, 9.5)), (c, e)], S(n, 3, 3), acc=True)]
