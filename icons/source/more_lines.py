"""The second part of the set: lines of text, columns, ports, steps and tickets, the twenty-second batch."""
from core import Part, poly
from glyphs2 import S, bx, il, sq
from more import glyph
from more_arrows import RA, RFA, R, arrow, turned
from more_code import letter
from more_inside import inside, text

RF = ("regular", "filled")


def ys(n):
    return S(n, (3.5, 7.5, 11.5), (4.5, 9.5, 14.5))


def rows(spec, at=None):
    """Lines (x0, x1, y), turned when at is given."""
    at = at or (lambda p: p)
    return [Part(poly([at((a, y)), at((b, y))]), name=f"l{i}") for i, (a, b, y) in enumerate(spec)]


# ---------------------------------------------------------------- how words stand on their lines
def spread(n, at=None, even=False):
    y0, y1, y2 = ys(n)
    e = n - 1.5
    two_ = S(n, ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5)))
    three = S(n, ((1.5, 3.5), (6.5, 9.5), (12.5, 14.5)), ((1.5, 4.5), (8.5, 11.5), (15.5, 18.5)))
    return rows([(a, b, y) for y, words in ((y0, three if even else ((1.5, e),)), (y1, three if even else two_), (y2, three)) for a, b in words], at)


glyph("TextAlignDistributed", "words spread over the line", styles=R)(spread)
glyph("TextAlignDistributedEvenly", "words spread evenly over each line", styles=R)(lambda n: spread(n, even=True))
glyph("TextAlignDistributedVertical", "words spread over a line that stands", styles=R)(lambda n: spread(n, turned(n, "t")))


@glyph("TextDescription", "a title with its text", styles=RA, offcentre=True, mirror=True)
def described(n):
    a, b, c = S(n, (4, 8.5, 12.5), (5, 10.5, 15.5))
    return [sq((1, a - 2, S(n, 9, 11), a + 1), "title", inner=False, acc=True), *rows([(1.5, n - 1.5, b), (1.5, n - S(n, 4.5, 5.5), c)])]


@glyph("TextParagraph", "a paragraph with its first line moved in", styles=RA, offcentre=True, mirror=True)
def paragraph(n):
    a, b, c = ys(n)
    out = rows([(S(n, 5.5, 6.5), n - 1.5, a), (1.5, n - 1.5, b), (1.5, S(n, 9.5, 12.5), c)])
    out[0].acc = True
    return out


@glyph("TextFootnote", "a note at the foot of the page", styles=RA, offcentre=True)
def footnote(n):
    x, h = S(n, (11.5, 4), (14.5, 6))
    return rows([(1.5, x - 3, S(n, 3.5, 4.5)), (1.5, n - 1.5, S(n, 9.5, 11.5)), (1.5, n - 1.5, S(n, 13.5, 16.5))]) + letter("1", x, 1.5, 2, h, "one", acc=True)


@glyph("TextWordCount", "how many words there are", styles=RA, offcentre=True)
def counted(n):
    return rows([(1.5, n - 1.5, 2.5), (1.5, S(n, 9.5, 12.5), S(n, 5.5, 6.5))]) + inside(text("123", 4, 6, (1, 3, 3), (1, 4, 4))(n), n / 2, S(n, 12, 15))


@glyph("TextWrap", "a long line goes on below", styles=RA, offcentre=True, mirror=True)
def wrapped(n):
    a, b, c = S(n, (2.5, 6.5, 12.5), (3.5, 8.5, 14.5))
    return rows([(1.5, n - 1.5, a), (1.5, S(n, 4.5, 5.5), c)]) + arrow([(1.5, b), (n - 1.5, b), (n - 1.5, c), (S(n, 7.5, 8.5), c)], S(n, 2, 3), r=1.0, acc=True)


@glyph("TextBaseline", "the line that letters stand on", styles=RA, offcentre=True)
def baseline(n):
    w, h = S(n, (6, 8), (8, 12))
    return letter("A", (n - w - 1) / 2, 1.5, w, h, "a") + [Part(poly([(1.5, n - 3.5), (n - 1.5, n - 3.5)]), name="base", acc=True)]


@glyph("TextChangeCase", "capitals or small letters", styles=RA, offcentre=True)
def case(n):
    w, h, k, j = S(n, (5, 10, 4, 6), (6, 12, 6, 8))
    y = S(n, 2.5, 3.5)
    return letter("A", 1.5, y, w, h, "big") + letter("a", n - 1.5 - k, y + h - j, k, j, "small", acc=True)


@glyph("TextWholeWord", "only the whole word", styles=RA, offcentre=True)
def whole(n):
    w, j, y = S(n, (4, 6, 2.5), (6, 8, 2.5))
    f = n - 2.5
    x = 2.5
    return letter("a", x, y, w, j, "a") + letter("b", n - x - w, y, w, j, "b") + [Part(poly([(1.5, f - 2), (1.5, f), (n - 1.5, f), (n - 1.5, f - 2)]), name="hold", acc=True)]


def boxed_t(n, quarter=False):
    w, h = S(n, (6, 6), (8, 8))
    t = letter("T", 0.5, 0.5, w, h, "t") if not quarter else [Part(poly([(w + 0.5, 0.5), (w + 0.5, w + 0.5)]), name="t0", join=("t1",)), Part(poly([(w + 0.5, w / 2 + 0.5), (0.5, w / 2 + 0.5)]), name="t1", join=("t0",))]
    k = S(n, 7, 9)
    return [bx((1.5, 1.5, 1.5 + 2 * k - 2, 1.5 + 2 * k - 2), "box", 1.0), *inside(t, k + 0.5, k + 0.5)]


glyph("TextBox", "a box with text", styles=RFA, offcentre=True)(boxed_t)
glyph("TextBox90", "a box with text that is turned", styles=RFA, offcentre=True)(lambda n: boxed_t(n, True))


# ---------------------------------------------------------------- columns on a page
def page(n, *parts):
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "page", 1.0), *parts]


def lines_of(n, cols):
    return [il(a, b, y, f"l{i}{j}") for i, y in enumerate(S(n, (4.5, 7.5, 10.5), (5.5, 9.5, 13.5))) for j, (a, b) in enumerate(cols)]


glyph("TextColumnOne", "one column of text", styles=RF, offcentre=True)(lambda n: page(n, *lines_of(n, [S(n, (5.5, 10.5), (6.5, 13.5))])))
glyph("TextColumnOneWide", "one wide column of text", styles=RF, offcentre=True)(lambda n: page(n, *lines_of(n, [S(n, (4.5, 11.5), (5.5, 14.5))])))


# ---------------------------------------------------------------- ports
@glyph("PortUSBC", "a USB-C port", styles=RFA)
def usb_c(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    return [bx((1.5, a, n - 1.5, b), "port", S(n, 3.0, 4.0)), sq((S(n, 5, 6), n / 2 - 1, n - S(n, 5, 6), n / 2 + 1), "tongue", acc=True)]


@glyph("PortUSBA", "a USB-A port", styles=RFA)
def usb_a(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    return [bx((1.5, a, n - 1.5, b), "port", 0.5), sq((4, a + 2.5, n - 4, a + S(n, 4.5, 6.5)), "tongue", acc=True)]


def sloped(n, x, a, b, c, k=None):
    """A plug's mouth: wide at the top and narrower at its foot."""
    k = b - c if k is None else k
    return Part(poly([(x, a), (n - x, a), (n - x, c), (n - x - k, b), (x + k, b), (x, c)], closed=True, r=0.5), name="port", fill=True, closed=True)


glyph("PortHDMI", "an HDMI port", styles=RFA)(lambda n: [sloped(n, 1.5, *S(n, (4.5, 11.5, 8.5), (5.5, 14.5, 10.5))), sq((S(n, 5, 6), S(n, 7, 8), n - S(n, 5, 6), S(n, 9, 10)), "tongue", acc=True)])
glyph("PortMicroUSB", "a Micro USB port", styles=RFA)(lambda n: [sloped(n, 1.5, *S(n, (5.5, 10.5, 8.5), (6.5, 13.5, 10.5))), sq((S(n, 5, 6), S(n, 7, 9), n - S(n, 5, 6), S(n, 9, 11)), "tongue", acc=True)])


# ---------------------------------------------------------------- steps, polls, tickets, tabs
@glyph("Steps", "steps that go up", styles=RF, offcentre=True, mirror=True)
def steps(n):
    k = S(n, 4, 5)
    e = n - 1.5
    a = e - 3 * k
    return [Part(poly([(a - S(n, 1, 2), e), (a - S(n, 1, 2), e - k), (a + k, e - k), (a + k, e - 2 * k), (a + 2 * k, e - 2 * k), (a + 2 * k, e - 3 * k), (e, e - 3 * k), (e, e)], closed=True), name="steps", fill=True, closed=True)]


@glyph("Step", "one step up", styles=RF, offcentre=True, mirror=True)
def step(n):
    e, m = n - 1.5, S(n, 7.5, 9.5)
    a, b = S(n, (3.5, 8.5), (4.5, 10.5))
    return [Part(poly([(1.5, S(n, 12.5, 15.5)), (1.5, b), (m, b), (m, a), (e, a), (e, S(n, 12.5, 15.5))], closed=True), name="step", fill=True, closed=True)]


def poll(n, at=None):
    """Three outlined bars, each on its own."""
    at = at or (lambda p: p)
    w, s = S(n, (3, 5), (3, 7))
    e = n - 1.5
    out = []
    for i, h in enumerate(S(n, (7, 13, 10), (9, 17, 13))):
        x = 1.5 + i * s
        out.append(Part(poly([at((x, e - h)), at((x + w, e - h)), at((x + w, e)), at((x, e))], closed=True, r=0.5), name=f"b{i}", fill=True, closed=True, acc=i == 1))
    return out


glyph("Poll", "the result of a vote", styles=RFA)(poll)
glyph("PollHorizontal", "the result of a vote, in bars that lie", styles=RFA, mirror=True)(lambda n: poll(n, lambda p: (n - p[1], p[0])))


def ticket(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    m, e = n / 2, n - 1.5
    k = S(n, 1.5, 2.5)
    pts = [(1.5, a), (e, a), (e, m - k), (e - 2, m - k), (e - 2, m + k), (e, m + k), (e, b), (1.5, b), (1.5, m + k), (3.5, m + k), (3.5, m - k), (1.5, m - k)]
    x = S(n, 10, 12)
    return [Part(poly(pts, closed=True, r={0: 1.0, 1: 1.0, 6: 1.0, 7: 1.0}), name="ticket", fill=True, closed=True), *[sq((x - 1, y, x + 1, y + 2), f"tear{i}", acc=True) for i, y in enumerate(S(n, (5, 9), (6, 9, 12)))]]


glyph("TicketHorizontal", "a ticket", styles=RFA, offcentre=True)(ticket)


@glyph("TabDesktopBottom", "a window with its tabs at the bottom", styles=RFA)
def tabs_low(n):
    y, x, e = n - S(n, 4.5, 5.5), S(n, 6.5, 7.5), n - 2.5                                   # the lines stop beside the frame, so that the accent ends on whole pixels
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, join=("bar", "tab")), Part(poly([(2.5, y), (e, y)]), name="bar", inner=True, acc=True, join=("frame", "tab")),
            Part(poly([(x, y), (x, e)]), name="tab", inner=True, acc=True, join=("bar", "frame"), knock_d=poly([(x, y + 1), (x, e)]))]


@glyph("Frame", "a frame", styles=R)
def frame(n):
    a = S(n, 4.5, 5.5)
    names = ("post0", "post1", "beam0", "beam1")
    return [Part(poly(p), name=m, join=tuple(o for o in names if o != m)) for m, p in zip(names, ([(a, 1.5), (a, n - 1.5)], [(n - a, 1.5), (n - a, n - 1.5)], [(1.5, a), (n - 1.5, a)], [(1.5, n - a), (n - 1.5, n - a)]))]


@glyph("Spacebar", "the space bar", styles=R, small=True)
def space(n):
    a, b = S(n, (6.5, 9.5), (8.5, 11.5))
    return [Part(poly([(1.5, a), (1.5, b), (n - 1.5, b), (n - 1.5, a)]), name="bar")]


@glyph("SubtractParentheses", "a minus in brackets", styles=RA)
def minus_in(n):
    k, d = S(n, (3, 3), (4, 4))
    y = n / 2 - 0.5
    left = [(1.5 + k, 1.5), (1.5, 1.5 + d), (1.5, n - 1.5 - d), (1.5 + k, n - 1.5)]
    return [Part(poly(left, r=1.0), name="open"), Part(poly([(n - x, y_) for x, y_ in left], r=1.0), name="close"), Part(poly([(S(n, 5.5, 6.5), y), (n - S(n, 5.5, 6.5), y)]), name="minus", acc=True)]
