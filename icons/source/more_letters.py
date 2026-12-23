"""The second part of the set: letters and figures, the sixteenth batch. The letters are those of more_code.letter()."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, il, sq
from more import glyph
from more_code import in_the_middle, letter, word

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


def centred(w, n, y, h, widths, gap=1, **kw):
    """A word in the middle of the grid, or half a pixel to the left of it."""
    ink = sum(widths) + len(w) + gap * (len(w) - 1)
    return word(w, (n - ink) // 2 + 0.5, y, h, widths, gap, **kw)


# ---- pictures and films
def hd(n):
    return [bx(S(n, (1.5, 2.5, 14.5, 12.5), (1.5, 3.5, 18.5, 15.5)), "frame", 1.0)] + in_the_middle("HD", n, *S(n, (4.5, 6), (6.5, 6)), S(n, [3, 3], [4, 4]), inner=True)


glyph("HD", "a picture in high definition", styles=RF)(hd)
glyph("HDR", "a picture with a high dynamic range", styles=R, offcentre=True, small=True)(lambda n: centred("HDR", n, *S(n, (4.5, 6), (4.5, 10)), S(n, [3, 3, 3], [4, 4, 5])))
glyph("VIP", "a very important person", styles=R, offcentre=True, small=True)(lambda n: centred("VIP", n, *S(n, (3.5, 8), (4.5, 10)), S(n, [4, 0, 4], [6, 0, 5]), S(n, 1, 2)))
for _f in ("30", "60", "120", "240", "960"):
    glyph("FPS" + _f, f"{_f} pictures a second", styles=RA, offcentre=True, small=True)(
        lambda n, f=_f: centred(f, n, *S(n, (1.5, 6), (2.5, 6)), [1 if c == "1" else S(n, 3, 5 if len(f) == 3 and i == 1 and f != "120" else 4) for i, c in enumerate(f)], 1 if len(f) == 3 and f != "120" else S(n, 1, 2), acc=True) + centred("FPS", n, *S(n, (10.5, 4), (11.5, 6)), S(n, [3, 3, 3], [4, 5, 4]), mids=S(n, {"P": 3}, {})))
for _g in "345":
    glyph(f"Cellular{_g}G", f"a mobile network of generation {_g}", styles=RA, offcentre=True, small=True)(lambda n, g=_g: letter(g, *S(n, (1.5, 3.5, 5, 8), (1.5, 4.5, 6, 10)), "figure", acc=True) + letter("G", *S(n, (9.5, 3.5, 5, 8), (11.5, 4.5, 7, 10)), "G"))
for _m in ("1", "2", "5", "1.2", "1.5", "1.8"):
    def _times(n, m=_m):
        k, t, (y, h) = S(n, (4, 2, (2.5, 10)), (6, 4, (3.5, 12))) if len(m) > 1 else S(n, (5, 4, (1.5, 13)), (7, 6, (1.5, 17)))
        w = [1 if c == "1" else 0 if c == "." else k for c in m] + [t]
        x, out = (n - sum(w) - 2 * len(w) + 1) // 2 + 0.5, []
        for i, (c, v) in enumerate(zip(m, w)):
            out += [sq((x - 0.5, y + h - 0.5, x + 0.5, y + h + 0.5), "point", inner=False)] if c == "." else letter(c, x, y, v, h, f"n{i}")
            x += v + 2
        return out + letter("X", x, y + h - w[-1], w[-1], w[-1], "times", acc=True)
    glyph(f"Multiplier{_m.replace('.', '')}x", f"{_m} times as fast", styles=RA, offcentre=True, small=True)(_times)


# ---- text
def heading(n, level, lines=False, caret=False):
    x, y, h, w, v = S(n, (1.5, 3.5, 8, 6, 4), (1.5, 4.5, 10, 8, 6)) if not lines else S(n, (1.5, 1.5, 6, 4, 3), (1.5, 1.5, 8, 6, 4))
    if level == 1 and not lines:                        # the figure is narrow, so the letter is wide
        w = S(n, 8, 11)
    out = letter("H", x, y, w, h, "H") + letter(str(level), n - 2.5 if level == 1 and not lines else x + w + 3, y, 1 if level == 1 else v, h, "level", acc=not caret)
    if lines:
        a, b = S(n, (10.5, 13.5), (13.5, 17.5))
        out += [il(1.5, S(n, 7.5, 10.5) if caret else n - 1.5, a, "line0"), il(1.5, S(n, 7.5, 10.5) if caret else S(n, 10.5, 12.5), b, "line1")]
        for p in out[-2:]:
            p.inner = False
        if caret:
            c, k = S(n, (12.5, 2), (15.5, 3))
            out.append(Part(poly([(c - k, a), (c, a + k), (c + k, a)]), name="more", acc=True))
    return out


for _l in range(1, 7):
    glyph(f"TextHeader{_l}", f"a heading of level {_l}", styles=RA, offcentre=True, small=True)(lambda n, v=_l: heading(n, v))
for _l in range(1, 4):
    glyph(f"TextHeader{_l}Lines", f"a heading of level {_l} and its text", styles=RA, offcentre=True)(lambda n, v=_l: heading(n, v, True))
for _l in range(1, 5):
    glyph(f"TextHeader{_l}LinesCaret", f"a heading of level {_l} that folds its text", styles=RA, offcentre=True)(lambda n, v=_l: heading(n, v, True, True))
for _name, _say, _a, _b in (("Uppercase", "capital letters", "A", "A"), ("Lowercase", "small letters", "a", "a"), ("Title", "a capital and small letters", "A", "a")):
    def _case(n, a=_a, b=_b):
        out = []
        for i, (c, x) in enumerate(((a, 1.5), (b, S(n, 9.5, 11.5)))):
            w, y, h = S(n, (5, 3.5, 8), (7, 4.5, 10)) if c == "A" else S(n, (5, 5.5 - (a == b), 6), (7, 6.5 - (a == b), 8))
            out += letter(c, x, y, w, h, f"{'first' if not i else 'next'}")
        return out
    glyph("TextCase" + _name, _say, styles=R, small=True, offcentre=True)(_case)


def script(n, up):
    (x, y, k), (a, b, w, h) = S(n, ((1.5, 5.5 if up else 2.5, 8), (12.5, 1.5 if up else 10.5, 2, 4)), ((1.5, 7.5 if up else 2.5, 10), (14.5, 1.5 if up else 12.5, 3, 6)))
    return letter("X", x, y, k, k, "base") + letter("2", a, b, w, h, "index", acc=True)


glyph("TextSuperscript", "raised text", styles=RA, offcentre=True)(lambda n: script(n, True))
glyph("TextSubscript", "lowered text", styles=RA, offcentre=True)(lambda n: script(n, False))


def underlined(n, what, twice):
    (y, h), ys = S(n, ((1.5, 8), (12.5, 14.5)), ((1.5, 11), (15.5, 17.5))) if twice else S(n, ((1.5, 9), (13.5,)), ((1.5, 12), (17.5,)))
    a, b = S(n, (3.5, 11.5), (4.5, 14.5))
    if what == "abc":
        out = [p for i, (c, x) in enumerate(zip("abc", S(n, (1.5, 6.5, 11.5), (1.5, 7.5, 13.5)))) for p in letter(c.upper() if c == "c" else c, x, S(n, 1.5, 2.5), S(n, 3, 5 if c == "c" else 4), S(n, 6, 8), f"abc{i}")]
        a, b, ys = 1.5, n - 1.5, S(n, (10.5, 13.5), (13.5, 16.5))
    else:
        out = [Part(Path().M(a, y).V(y + h - (b - a) / 2).A((b - a) / 2, b, y + h - (b - a) / 2, sweep=0).V(y).s(), name="u")]
    return out + [Part(poly([(a, v), (b, v)]), name=f"under{i}", acc=True) for i, v in enumerate(ys)]


glyph("TextUnderlineDouble", "text with two lines under it", styles=RA, offcentre=True)(lambda n: underlined(n, "u", True))
glyph("TextAbcUnderlineDouble", "words with two lines under them", styles=RA, offcentre=True, small=True)(lambda n: underlined(n, "abc", True))


@glyph("TextT", "the letter T, for text", styles=R, offcentre=True)
def _(n):
    c, a, e = S(n, (7.5, 1.5, 13.5), (9.5, 1.5, 17.5))
    return [Part(poly([(a, 4.5), (a, 1.5), (e, 1.5), (e, 4.5)]), name="bar", join=("stem",)), Part(poly([(c, 1.5), (c, n - 1.5)]), name="stem", join=("bar", "foot")), Part(poly([(c - 2, n - 1.5), (c + 2, n - 1.5)]), name="foot", join=("stem",))]


# ---- lists
def listed(n, marks):
    out = []
    abc = marks[0] in "Aa"                              # letters with counters: a row higher, and each has its middle bar where both stay open
    for i, (m, y) in enumerate(zip(marks, S(n, (1.5, 9.5), (1.5, 11.5)) if abc else S(n, (2.5, 9.5), (2.5, 11.5)))):
        h, x = S(n, 5, 7) if abc else S(n, 4, 6), 1.5
        for j, c in enumerate(m):
            out += letter(c, x + 2 * j, y, 0 if c in "Ii" else 1 if c == "1" else S(n, 3, 4), h, f"mark{i}{j}", mid=(h + (c == "A")) // 2 if abc else None, acc=True)
        out.append(Part(poly([(S(n, 7.5, 9.5), y + h // 2), (n - 1.5, y + h // 2)]), name=f"line{i}"))
    return out


for _name, _say, _marks in (("TextNumberList", "a list with numbers", "12"), ("TextListAbcUppercase", "a list with capital letters", "AB"), ("TextListAbcLowercase", "a list with small letters", "ab"),
                            ("TextListRomanNumeralUppercase", "a list with Roman numbers", ("I", "II"))):
    glyph(_name, _say, styles=RA, mirror=True, offcentre=True)(lambda n, m=_marks: listed(n, m))


# ---- signs
@glyph("AutoSum", "the sum", styles=R, offcentre=True)
def _(n):
    a, e, c, y, b = S(n, (2.5, 12.5, 7.5, 7.5, 13.5), (2.5, 16.5, 9.5, 9.5, 17.5))
    k = y - 1.5
    return [Part(poly([(e, 4.5), (e, 1.5), (a, 1.5), (a + k, y), (a, b), (e, b), (e, b - 3)]), name="sum")]


@glyph("NumberSymbol", "the number sign", styles=R)
def _(n):
    a, y = S(n, (5.5, 5.5), (6.5, 6.5))
    parts = [Part(poly([(1.5, v), (n - 1.5, v)]), name=f"row{i}") for i, v in enumerate((y, n - y))] + [Part(poly([(v, 1.5), (v, n - 1.5)]), name=f"col{i}") for i, v in enumerate((a, n - a))]
    for p in parts:
        p.join = tuple(q.name for q in parts if q is not p)
    return parts


@glyph("NumberSymbolSquare", "the number sign in a square", styles=RF)
def _(n):
    a, b = S(n, (6.5, 4.5), (7.5, 4.5))
    parts = [Part(poly([(b, v), (n - b, v)]), name=f"row{i}", inner=True) for i, v in enumerate((a, n - a))] + [Part(poly([(v, b), (v, n - b)]), name=f"col{i}", inner=True) for i, v in enumerate((a, n - a))]
    for p in parts:
        p.join = tuple(q.name for q in parts if q is not p)
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), *parts]


@glyph("Pi", "the number pi", styles=R)
def _(n):
    a, y = S(n, (5.5, 2.5), (6.5, 2.5))
    return [Part(poly([(1.5, y), (n - 1.5, y)]), name="bar", join=("left", "right")), Part(poly([(a, y), (a, n - 2.5), (a - 2, n - 2.5)], r={1: 1.5}), name="left", join=("bar",)),
            Part(poly([(n - a, y), (n - a, n - 2.5), (n - a + 2, n - 2.5)], r={1: 1.5}), name="right", join=("bar",))]


def open_c(n):
    """A large C: a round back, and two ends that turn in."""
    a, b, y0, y1, r = S(n, (8.5, 14.5, 1.5, 14.5, 3), (10.5, 18.5, 1.5, 18.5, 4))
    return Part(Path().M(b, y0 + r).A(r, b - r, y0, sweep=0).H(a + r).A(r, a, y0 + r, sweep=0).V(y1 - r).A(r, a + r, y1, sweep=0).H(b - r).A(r, b, y1 - r, sweep=0).s(), name="unit")


for _c, _say in (("C", "Celsius"), ("F", "Fahrenheit")):
    glyph("TemperatureDegree" + _say, f"degrees {_say}", styles=RA, offcentre=True)(
        lambda n, c=_c: [Part(circle(*S(n, (3.5, 3.5, 2), (4.5, 4.5, 3))), name="degree", closed=True, acc=True)] + (letter(c, *S(n, (8.5, 1.5, 6, 12), (10.5, 1.5, 8, 16)), "unit") if c == "F" else [open_c(n)]))
for _d in (1, 2):
    glyph(f"Checkbox{_d}", f"a check box with the number {_d}", styles=RF, offcentre=_d == 1)(
        lambda n, d=_d: [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0)] + letter(str(d), S(n, 7.5 if d == 1 else 6.5, 9.5 if d == 1 else 7.5), S(n, 4.5, 5.5), 1 if d == 1 else S(n, 3, 5), S(n, 6, 8), "figure", inner=True))


@glyph("RatioOneToOne", "a picture as wide as it is high", styles=RF)
def _(n):
    a, y, h, (p, q) = S(n, (4.5, 4.5, 7, (5, 9)), (5.5, 5.5, 9, (7, 11)))
    c = n // 2
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0)] + [Part(poly([(x, y), (x, y + h)]), name=f"one{i}", inner=True) for i, x in enumerate((a, n - a))] + [sq((c - 1, v, c + 1, v + 2), f"dot{i}") for i, v in enumerate((p, q))]
