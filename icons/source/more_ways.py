"""The second part of the set: more arrows, and rings with a number or a break in them, the twentieth batch."""
import glyphs2
from core import Part, circle, flip, poly
from glyphs2 import S, bx, digits_10, il, skip, sq
from more import glyph
from more_arrows import RA, RFA, R, arrow, head, turned
from more_code import letter
from more_inside import inside, text

RF = ("regular", "filled")
SIDES = ("Left", "Right")


def ways(name, say, draw, table, styles=R, **kw):
    """One drawing turned to each of its ways."""
    for tail, way, where in table:
        glyph(name + tail, say.format(where), styles=styles, offcentre=True, mirror=any(s in tail for s in SIDES), **kw)(lambda n, w=way: draw(n, turned(n, w)))


CORNERS = (("DownLeft", "", "down to the left"), ("DownRight", "x", "down to the right"), ("UpLeft", "y", "up to the left"), ("UpRight", "xy", "up to the right"))


# ---------------------------------------------------------------- arrows that turn, split and spring
def hook(n, at):
    pts, k = S(n, ([(4.5, 2.5), (14.5, 2.5), (14.5, 9.5), (1.5, 9.5)], 4), ([(5.5, 3.5), (18.5, 3.5), (18.5, 11.5), (1.5, 11.5)], 5))
    return arrow([at(p) for p in pts], k, r=S(n, 3.5, 4.0))


ways("ArrowHook", "go round and {}", hook, CORNERS)
glyph("ArrowTurnRight", "turn right", styles=R, offcentre=True, mirror=True)(lambda n: arrow(*S(n, ([(3.5, 14.5), (3.5, 5.5), (14.5, 5.5)], 4), ([(4.5, 18.5), (4.5, 6.5), (18.5, 6.5)], 5)), r=1.0))


@glyph("ArrowSplit", "one way becomes two", styles=R, offcentre=True)
def split(n):
    m, a, b, k = S(n, (7.5, 14.5, 7.5, 4), (9.5, 18.5, 9.5, 5))
    d = b - 1.5
    out = [Part(poly([(m, a), (m, b)]), name="stem", join=("left", "right"))]
    for name, x in (("left", m - d), ("right", m + d)):
        out += [Part(poly([(m, b), (x, 1.5)]), name=name, join=("stem", "left", "right", "head" + name)), head((m, b), (x, 1.5), k, "head" + name, (name,))]
    return out


@glyph("ArrowBounce", "it springs off the ground", styles=RA, offcentre=True, mirror=True)
def bounce(n):
    pts, k, y = S(n, ([(1.5, 9.5), (4.5, 12.5), (14.5, 2.5)], 5, 14.5), ([(1.5, 13.5), (4.5, 16.5), (18.5, 2.5)], 7, 18.5))
    return arrow(pts, k, acc=True) + [Part(poly([(1.5, y), (n - 1.5, y)]), name="ground")]


@glyph("ArrowSprint", "go fast", styles=RA, offcentre=True, mirror=True)
def sprint(n):
    y, a, b, k, d, e = S(n, (7.5, 5.5, 14.5, 4, 4, 5.5), (9.5, 7.5, 18.5, 5, 5, 6.5))
    return arrow([(a, y), (b, y)], k, acc=True) + [il(1.5, e, y - d, "wind0"), il(1.5, a - 3, y, "wind1"), il(1.5, e, y + d, "wind2")]


def tip(p, name, joined):
    """The pixel at a sharp corner inked whole: a round join leaves its outer edge grey."""
    x, y = p
    return Part(poly([(x - 0.5, y - 0.5), (x + 0.5, y - 0.5), (x + 0.5, y + 0.5), (x - 0.5, y + 0.5)], closed=True), role="solid", name=name, join=(joined,))


def outline(n, at):
    pts = S(n, [(5.5, 1.5), (14.5, 1.5), (14.5, 10.5), (11.5, 7.5), (4.5, 14.5), (1.5, 11.5), (8.5, 4.5)], [(6.5, 1.5), (18.5, 1.5), (18.5, 13.5), (14.5, 9.5), (5.5, 18.5), (1.5, 14.5), (10.5, 5.5)])
    return [Part(poly([at(p) for p in pts], closed=True, r=0), name="arrow", fill=True, closed=True, join=("tip0", "tip1", "tip2")), *[tip(at(pts[i]), f"tip{j}", "arrow") for j, i in enumerate((0, 1, 2))]]


ways("ArrowOutline", "a wide arrow {}", outline, (("UpRight", "", "up to the right"), ("DownLeft", "xy", "down to the left")), styles=RF)


# ---------------------------------------------------------------- arrows and the edges they go to
def to_edge(n, at):
    m, a, b, k = S(n, (7.5, 14.5, 4.5, 4), (9.5, 18.5, 4.5, 5))
    return [Part(poly([at((1.5, 1.5)), at((n - 1.5, 1.5))]), name="edge")] + arrow([at((m, a)), at((m, b))], k, acc=True)


ways("ArrowEnter", "enter at the {}", to_edge, (("Up", "", "top"), ("Left", "t", "left")), styles=RA)


def between(n, at):
    m, a, b, k = S(n, (7.5, 4.5, 11.5, 3), (9.5, 4.5, 15.5, 4))
    return [Part(poly([at((1.5, y)), at((n - 1.5, y))]), name=f"edge{y:g}") for y in (1.5, n - 1.5)] + arrow([at((m, a)), at((m, b))], k, acc=True)


ways("ArrowBetween", "{} from one line to the next", between, (("Down", "", "down"), ("Up", "y", "up")), styles=RA)


def dotted(n, at):
    m, a, b, k = S(n, (7.5, 4.5, 11.5, 2), (9.5, 4.5, 15.5, 3))
    out = arrow([at((m, a)), at((m, b))], k, True, acc=True)
    for j, y in enumerate((1.5, n - 1.5)):
        for i in range(3):
            x = 1.5 + i * S(n, 5, 7)
            out.append(Part(poly([at((x, y)), at((x + S(n, 3, 3), y))]), name=f"dash{j}{i}"))
    return out


glyph("ArrowAutofitHeightDotted", "as high as the room, which may change", styles=RA, offcentre=True)(lambda n: dotted(n, turned(n, "")))
glyph("ArrowAutofitWidthDotted", "as wide as the room, which may change", styles=RA, offcentre=True)(lambda n: dotted(n, turned(n, "t")))


def two(n, inward, lines=False):
    """Two arrows up and down, away from the middle or towards it, there with the two lines that they meet."""
    m, k = S(n, (7.5, 3), (9.5, 4))
    e, o = n - 1.5, S(n, 4.5, 6.5) if lines else S(n, 6.5, 8.5)
    pairs = [[(m, 1.5), (m, o)], [(m, e), (m, n - o)]] if inward else [[(m, o), (m, 1.5)], [(m, n - o), (m, e)]]
    out = [p for i, pts in enumerate(pairs) for p in arrow(pts, k, i=str(i), acc=lines)]
    return out + [Part(poly([(1.5, y), (e, y)]), name=f"line{i}") for i, y in enumerate((o + 2, n - o - 2)) if lines]


glyph("ArrowMaximizeVertical", "make it higher", styles=R, offcentre=True)(lambda n: two(n, False))
glyph("ArrowMinimizeVertical", "make it lower", styles=R, offcentre=True)(lambda n: two(n, True))
glyph("ArrowAutofitHeightIn", "as high as what is in it", styles=RA, offcentre=True)(lambda n: two(n, True, True))


# ---------------------------------------------------------------- numbers in a ring
def digits_15(n):
    one = [q for q in digits_10(n) if q.name == "one"]
    x, y, w, h = S(n, (7.5, 7.5, 3, 4), (9.5, 8.5, 4, 6))
    return one + letter("5", x, y, w, h, "five")


glyph("SkipForward10", "skip forward 10 seconds", styles=RA, mirror=False)(lambda n: skip(n, True, digits_10))
glyph("SkipForward15", "skip forward 15 seconds", styles=RA)(lambda n: skip(n, True, digits_15))
glyph("SkipBack15", "skip back 15 seconds", styles=RA)(lambda n: skip(n, False, digits_15))


def timer(word, w16, w20):
    def draw(n):
        r, top = S(n, 5.5, 7.5), S(n, 2, 2)
        cy = n - 1.5 - r
        crown = [Part(poly([(n / 2 - top + 0.5, 1.5), (n / 2 + top - 0.5, 1.5)]), name="crown")]
        digits = text(word, 4, 6, w16, w20)(n)
        return crown + [Part(circle(n / 2, cy, r), name="ring", fill=True, closed=True), *inside(digits, n / 2, cy)]
    return draw


for _word, _w16, _w20 in (("2", (3,), (5,)), ("3", (3,), (5,)), ("10", (0, 3), (0, 5))):
    glyph("Timer" + _word, f"a timer of {_word} seconds", styles=RFA)(timer(_word, _w16, _w20))


@glyph("CircleLine", "a circle with a line across", styles=RFA)
def circle_line(n):
    y = n / 2 - 0.5
    return [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", fill=True, closed=True), Part(poly([(S(n, 4.5, 5.5), y), (n - S(n, 4.5, 5.5), y)]), name="line", inner=True, acc=True)]


# ---------------------------------------------------------------- numbers and keys
def one_two_three(h16, h20, w16, w20):
    """The digits 1, 2 and 3, the 2 with square turns: round ones beside each other leave a staircase of grey at this size."""
    def draw(n):
        w = S(n, w16, w20)[1]
        h, x = S(n, h16, h20), S(n, w16, w20)[0] + 2.5
        two_ = Part(poly([(x, 0.5), (x + w, 0.5), (x + w, 0.5 + h / 2), (x, 0.5 + h / 2), (x, 0.5 + h), (x + w, 0.5 + h)]), name="two")
        return [p for p in text("123", h16, h20, w16, w20)(n) if not p.name.startswith("2")] + [two_]
    return draw


@glyph("Keyboard123", "a keyboard with numbers", styles=RFA)
def numbers(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    return [bx((1.5, a, n - 1.5, b), "box", 1.0), *inside(one_two_three(4, 6, (0, 2, 2), (1, 3, 3))(n), n / 2, (a + b) / 2)]


@glyph("TextNumberFormat", "how a number is written", styles=RA, offcentre=True)
def number_format(n):
    return [*inside(text("123", 6, 8, (1, 3, 3), (1, 4, 4))(n), n / 2, S(n, 6, 8)), Part(poly([(1.5, n - 1.5), (n - 1.5, n - 1.5)]), name="line")]


@glyph("ArrowCounterclockwise", "turn it back", styles=R, offcentre=True, mirror=False)
def back_round(n):
    return flip([glyphs2.copy_part(p) for p in glyphs2.GLYPHS["Refresh"]["raw"](n)], n)


# ---------------------------------------------------------------- letters and numbers with an arrow
def decimal(n, right):
    y, k = S(n, 12.5, 15.5), S(n, 2, 3)
    pts = [(1.5, y), (n - 1.5, y)]
    h, w = S(n, (6, 4), (8, 5))
    a = S(n, 4.5, 6.5)
    return [sq((1, h, 3, h + 2), "point", inner=False), *letter("0", a, 1.5, w, h, "z0"), *letter("0", n - 1.5 - w, 1.5, w, h, "z1"), *arrow(pts if right else pts[::-1], k, acc=True)]


glyph("DecimalArrowRight", "one more decimal", styles=RA, offcentre=True)(lambda n: decimal(n, True))
glyph("DecimalArrowLeft", "one decimal fewer", styles=RA, offcentre=True)(lambda n: decimal(n, False))


def sorted_text(n, words):
    h, w, k = S(n, (5, 4, 3), (7, 6, 4))
    x, b = n - S(n, 4.5, 5.5), n - 1.5
    def slant(y, name):                                     # a Z: its slant at 45 degrees where the letter is as wide as it is high
        return [Part(poly([(1.5, y), (1.5 + w, y), (1.5 + w, y + h - w), (1.5, y + h), (1.5 + w, y + h)]), name=name)]
    out = []
    for ch, y in zip(words, (1.5, b - h)):
        out += slant(y, "z") if ch == "Z" else letter("A", 1.5, y, w, h, "a", mid=3)
    return out + arrow([(x, 1.5), (x, b)], k, acc=True)


glyph("TextSortAscending", "sorted from A to Z", styles=RA, offcentre=True)(lambda n: sorted_text(n, "AZ"))
glyph("TextSortDescending", "sorted from Z to A", styles=RA, offcentre=True)(lambda n: sorted_text(n, "ZA"))


# ---------------------------------------------------------------- pages that lie on their side, and phones
def lying(n, *parts):
    a, b = S(n, (2.5, 13.5), (3.5, 16.5))
    return [bx((1.5, a, n - 1.5, b), "page", 1.0), *parts]


def tall_bars(n):
    return [sq(b, f"b{i}") for i, b in enumerate(S(n, ((0, 3, 2, 6), (3, 0, 5, 6), (6, 2, 8, 6)), ((0, 4, 2, 8), (4, 0, 6, 8), (8, 3, 10, 8))))]


glyph("DocumentLandscapeData", "a wide page with a chart", styles=RFA)(lambda n: lying(n, *inside(tall_bars(n), n / 2, n / 2)))
def fold(n, rows_):
    x = S(n, 7.5, 9.5)
    return [Part(poly([(x, a), (x, b)]), name=f"fold{i}", inner=True, acc=True) for i, (a, b) in enumerate(rows_)]


glyph("DocumentLandscapeSplit", "a wide page in two parts", styles=RFA)(lambda n: lying(n, *fold(n, S(n, ((5.5, 10.5),), ((6.5, 13.5),)))))
glyph("DocumentLandscapeSplitHint", "where a wide page may be split", styles=RFA)(lambda n: lying(n, *fold(n, S(n, ((4.5, 6.5), (9.5, 11.5)), ((5.5, 8.5), (11.5, 14.5))))))


def in_phone(draw):
    def parts(n):
        held = inside(draw(n), n / 2, n / 2)
        for p in held:
            p.acc = not p.name.endswith("bar")                    # the edge that the arrow goes to is not what counts
        return [bx((S(n, 3.5, 4.5), 1.5, n - S(n, 3.5, 4.5), n - 1.5), "phone", 1.0), *held]
    return parts


def upright(n, up, both=False, high=(6, 9)):
    a, k = S(n, *high), S(n, 2, 3)
    pts = [(k + 0.5, a + 0.5), (k + 0.5, 0.5)]
    return arrow(pts if up else pts[::-1], k, both)


for _name, _say, _draw in (("PhoneUpdate", "an update for the phone", lambda n: upright(n, False)), ("PhoneUpdateCheckmark", "the phone is up to date", lambda n: [Part(poly(S(n, [(0.5, 2.5), (1.5, 3.5), (4.5, 0.5)], [(0.5, 3.5), (2.5, 5.5), (7.5, 0.5)]), r=0), name="tick")]),
                           ("PhoneVerticalScroll", "scroll up and down on the phone", lambda n: upright(n, True, True)),
                           ("PhoneHeaderArrowUp", "to the top of the page, on the phone", lambda n: [il(0.5, S(n, 4.5, 6.5), 0.5, "bar"), *glyphs2.moved(upright(n, True, high=(6, 9)), 0, S(n, 2, 3))]),
                           ("PhoneFooterArrowDown", "to the end of the page, on the phone", lambda n: [il(0.5, S(n, 4.5, 6.5), S(n, 8.5, 12.5), "bar"), *upright(n, False, high=(6, 9))])):
    glyph(_name, _say, styles=RFA)(in_phone(_draw))
