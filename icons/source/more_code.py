"""The second part of the set: letters drawn on whole pixels, the names of code languages, and the parts of a page."""
from core import Part, Path, poly
from glyphs2 import S, bx, il, sq
from more import GROUNDS, SAY2, glyph, marks
from more_arrows import arrow
from more_grounds import words
from more_tables import plain

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


# ---------------------------------------------------------------- batch 13: letters
def letter(ch, x, y, w, h, name, mid=None, **kw):
    """A capital by the middle of its strokes: h is even, and so is the width of a letter with a stem in its middle, so every stem and
    bar stands on a pixel and every slant is at 45 degrees. The corners are only just round: a larger arc turns grey at this size. mid: the row of the middle bar, when
    the middle of the letter would close one of its counters."""
    m, c, q = h // 2 if mid is None else mid, w // 2, 0.5
    y1 = m if m - c > 1 else c                          # where the arms of the Y meet: one pixel of stem above them would read as a hook
    lines = {"B": [([(0, 0), (w - 1, 0), (w - 1, m), (w, m), (w, h), (0, h)], {1: q, 3: q, 4: q}, True), ([(q, m), (w - 1, m)], {}, False)],
             "C": [([(w, 0), (0, 0), (0, h), (w, h)], {1: q, 2: q}, False)], "F": [([(w, 0), (0, 0), (0, h)], {}, False), ([(0, m), (w - (w > 2), m)], {}, False)],
             "J": [([(w, 0), (w, h), (0, h), (0, h - 1)], {1: q, 2: q}, False)], "L": [([(0, 0), (0, h), (w, h)], {}, False)], "M": [([(0, h), (0, 0), (c, c), (w, 0), (w, h)], {}, False)],
             "P": [([(0, h), (0, 0), (w, 0), (w, m), (q, m)], {2: q, 3: q}, False)], "R": [([(0, h), (0, 0), (w, 0), (w, m), (q, m)], {2: q, 3: q}, False), ([(w - h + m, m), (w, h)], {}, False)],
             "S": [([(w, 0), (0, 0), (0, m), (w, m), (w, h), (0, h)], {1: q, 2: q, 3: q, 4: q}, False)], "T": [([(0, 0), (w, 0)], {}, False), ([(c, 0), (c, h)], {}, False)],
             "A": [([(0, h), (0, 0), (w, 0), (w, h)], {1: q, 2: q}, False), ([(0, m), (w, m)], {}, False)], "D": [([(0, 0), (w, 0), (w, h), (0, h)], {1: 1.5, 2: 1.5}, True)],
             "G": [([(w, 0), (0, 0), (0, h), (w, h), (w, m), (w - 1, m)], {1: q, 2: q, 3: q}, False)], "H": [([(0, 0), (0, h)], {}, False), ([(w, 0), (w, h)], {}, False), ([(0, m), (w, m)], {}, False)],
             "I": [([(0, 0), (0, h)], {}, False)], "U": [([(0, 0), (0, h), (w, h), (w, 0)], {1: q, 2: q}, False)], "X": [([(0, 0), (w, h)], {}, False), ([(w, 0), (0, h)], {}, False)],
             "a": [([(0, 0), (w, 0), (w, h), (0, h), (0, m), (w - q, m)], {1: q, 3: q, 4: q}, False)], "b": [([(0, 0), (0, h), (w, h), (w, m), (q, m)], {2: q, 3: q}, False)],
             "i": [([(0, 2), (0, h)], {}, False)],
             "0": [([(0, 0), (w, 0), (w, h), (0, h)], {i: q for i in range(4)}, True)], "1": [([(w, 0), (w, h)], {}, False), *([([(0, 1), (1, 0)], {}, False)] if w else [])],
             "2": [([(0, 0), (w, 0), (w, m), (0, m), (0, h), (w, h)], {1: q, 2: q, 3: q}, False)], "3": [([(0, 0), (w, 0), (w, h), (0, h)], {1: q, 2: q}, False), ([(min(1, w - 1), m), (w, m)], {}, False)],
             "4": [([(0, 0), (0, m)], {}, False), ([(0, m), (w, m)], {}, False), ([(w, 0), (w, h)], {}, False)], "5": [([(w, 0), (0, 0), (0, m), (w, m), (w, h), (0, h)], {3: q, 4: q}, False)],
             "6": [([(w, 0), (0, 0), (0, h), (w, h), (w, m), (q, m)], {1: q, 2: q, 3: q, 4: q}, False)], "7": [([(0, 0), (w, 0), (w, h)], {}, False)],
             "8": [([(0, 0), (w, 0), (w, h), (0, h)], {i: q for i in range(4)}, True), ([(0, m), (w, m)], {}, False)], "9": [([(0, h), (w, h), (w, 0), (0, 0), (0, m), (w - q, m)], {1: q, 2: q, 3: q, 4: q}, False)],
             "V": [([(0, 0), (0, h - c), (c, h), (w, h - c), (w, 0)], {}, False)], "Y": [([(0, 0), (0, y1 - c), (c, y1), (w, y1 - c), (w, 0)] if y1 > c else [(0, 0), (c, c), (w, 0)], {}, False), ([(c, y1), (c, h)], {}, False)]}[ch]
    names = [f"{name}{i}" for i in range(len(lines))]
    return [Part(poly([(x + a, y + b) for a, b in pts], closed=shut, r=rs), name=name_, closed=shut, join=tuple(o for o in names if o != name_), **kw) for name_, (pts, rs, shut) in zip(names, lines)]


def word(w, x, y, h, widths, gap, mids=None, **kw):
    """Letters side by side. x, y: the first; widths: of each letter between the middles of its outer strokes; mids: the middle bar of a letter, where not the middle."""
    out = []
    for i, (ch, lw) in enumerate(zip(w, widths)):
        out += letter(ch, x, y, lw, h, f"{ch}{i}", mid=(mids or {}).get(ch), **kw)
        x += lw + 1 + gap
    return out


def in_the_middle(w, n, y, h, widths, **kw):
    """The word in the middle of the grid, with one or two pixels between its letters."""
    ink = sum(widths) + len(w)
    gap = 2 if len(w) == 2 and (n - ink) % 2 == 0 else 1
    return word(w, (n - ink - gap * (len(w) - 1)) // 2 + 0.5, y, h, widths, gap, **kw)


def widths_of(w, odd, even):
    return [even if ch in "TVYM" else odd for ch in w]


LANGUAGES = {"CS": "C sharp", "CSS": "CSS", "CSV": "CSV", "FS": "F sharp", "JS": "JavaScript", "PY": "Python", "RB": "Ruby", "TS": "TypeScript", "VB": "Visual Basic", "YML": "YAML"}


def brackets(n, x0, x1, y, k, **kw):
    return [Part(poly([(x0 + k, y - k), (x0, y), (x0 + k, y + k)]), name="open", **kw), Part(poly([(x1 - k, y - k), (x1, y), (x1 - k, y + k)]), name="close", **kw)]


def page_top(n):
    """The upper part of a page, with its fold: the word stands below it."""
    x0, x1, k, b = S(n, (2.5, 13.5, 4, 8.5), (3.5, 16.5, 5, 10.5))
    f = x1 - k
    return [Part(poly([(x0, b), (x0, 1.5), (f, 1.5), (x1, 1.5 + k), (x1, b)], r={1: 0.5}), name="page", only="outline", join=("fold", "body")),
            Part(poly([(x0, b), (x0, 1.5), (f, 1.5), (x1, 1.5 + k), (x1, b)], closed=True, r={1: 0.5}), name="body", fill=True, closed=True, only="filled", join=("fold", "page")),
            Part(poly([(f, 1.5), (f, 1.5 + k), (x1, 1.5 + k)]), name="fold", inner=True, join=("page", "body"), knock_d=poly([(f, 2.5), (f, 1.5 + k), (x1 - 1, 1.5 + k)]))]


for _word, _say in LANGUAGES.items():
    if len(_word) == 2:
        glyph("Code" + _word, f"code in {_say}", styles=RA)(lambda n, w=_word: brackets(n, *S(n, (4.5, 11.5, 3.5, 2), (5.5, 14.5, 4.5, 3))) + in_the_middle(w, n, *S(n, (8.5, 6), (10.5, 8)), [S(n, 4, 6)] * 2, acc=True))
        glyph("Code" + _word + "Rectangle", f"a file with code in {_say}", styles=RF)(
            lambda n, w=_word: [bx(S(n, (1.5, 3.5, 14.5, 11.5), (1.5, 4.5, 18.5, 14.5)), "frame", 1.0)] + in_the_middle(w, n, *S(n, (5.5, 4), (6.5, 6)), widths_of(w, *S(n, (3, 4), (4, 4))), inner=True))
        glyph("Document" + _word, f"a document in {_say}", styles=RFA, offcentre=True)(lambda n, w=_word: page_top(n) + in_the_middle(w, n, *S(n, (10.5, 4), (12.5, 6)), [4, 4], acc=True))
    else:
        glyph("Document" + _word, f"a document in {_say}", styles=RFA, offcentre=True)(
            lambda n, w=_word: page_top(n) + in_the_middle(w, n, *S(n, (10.5, 4), (12.5, 6)), S(n, [{"M": 4, "V": 2, "Y": 2}.get(ch, 3) for ch in w], [4, 4, 4]), acc=True))


@glyph("DocumentCode", "a document with code", styles=RF)
def _(n):
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "page", 1.0)] + brackets(n, *S(n, (4.5, 11.5, 7.5, 2), (5.5, 14.5, 9.5, 3)), inner=True)


# ---------------------------------------------------------------- the parts of a page
def sheet(n, *parts):
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "page", 1.0), *parts]


def band(n, low):
    b = S(n, (5, 11, 11, 13) if low else (5, 3, 11, 5), (6, 14, 14, 17) if low else (6, 3, 14, 6))
    return sq(b, "foot" if low else "top", acc=True)


glyph("DocumentHeader", "the head of a page", styles=RFA)(lambda n: sheet(n, band(n, False)))
glyph("DocumentFooter", "the foot of a page", styles=RFA)(lambda n: sheet(n, band(n, True)))
glyph("DocumentHeaderFooter", "the head and the foot of a page", styles=RFA)(lambda n: sheet(n, band(n, False), band(n, True)))


@glyph("DocumentBorder", "a border round a page", styles=RFA)
def _(n):
    return sheet(n, Part(bx(S(n, (5.5, 4.5, 10.5, 11.5), (6.5, 4.5, 13.5, 15.5)), "border", 0).d, name="border", inner=True, closed=True, acc=True))


@glyph("DocumentMargins", "the margins of a page", styles=RFA)
def _(n):
    (x0, x1), (y0, y1), (a, b), (t, e) = S(n, ((5.5, 10.5), (4.5, 11.5), (2.5, 13.5), (1.5, 14.5)), ((6.5, 13.5), (4.5, 15.5), (3.5, 16.5), (1.5, 18.5)))
    from more import joined
    from more_layout import divider
    parts = [divider((x0, t), (x0, e), "l", ("page",)), divider((x1, t), (x1, e), "r", ("page",)), divider((a, y0), (b, y0), "t", ("page",)), divider((a, y1), (b, y1), "b", ("page",))]
    for p in parts:
        p.acc = True
    return joined(sheet(n, *parts), "l", "r", "t", "b", "page")


@glyph("DocumentWidth", "as wide as the page", styles=RFA)
def _(n):
    parts = arrow(S(n, [(4.5, 7.5), (11.5, 7.5)], [(5.5, 9.5), (14.5, 9.5)]), S(n, 2, 3), both=True, acc=True, inner=True)
    return sheet(n, *parts)


@glyph("DocumentOnePageColumns", "a page in two columns", styles=RF)
def _(n):
    return sheet(n, *(il(a, b, y, f"c{i}{j}") for i, (a, b) in enumerate(S(n, ((4.5, 6.5), (9.5, 11.5)), ((5.5, 8.5), (11.5, 14.5)))) for j, y in enumerate(S(n, (4.5, 7.5, 10.5), (5.5, 8.5, 11.5, 14.5)))))


@glyph("DocumentPageBreak", "where a page ends and the next begins", styles=RFA)
def _(n):
    x0, x1, a, b, c = S(n, (3.5, 12.5, 4.5, 11.5, 8), (4.5, 15.5, 6.5, 13.5, 10))
    dash = S(n, ((1, 3), (5, 7), (9, 11), (13, 15)), ((1, 4), (6, 9), (11, 14), (16, 19)))
    y = S(n, 7.5, 9.5)
    return [Part(poly([(x0, 1.5), (x0, a), (x1, a), (x1, 1.5)], r={1: 0.5, 2: 0.5}), name="above", only="outline"), Part(poly([(x0, 1.5), (x0, a), (x1, a), (x1, 1.5)], closed=True, r={1: 0.5, 2: 0.5}), name="above2", fill=True, closed=True, only="filled"),
            Part(poly([(x0, n - 1.5), (x0, n - a), (x1, n - a), (x1, n - 1.5)], r={1: 0.5, 2: 0.5}), name="below", only="outline"), Part(poly([(x0, n - 1.5), (x0, n - a), (x1, n - a), (x1, n - 1.5)], closed=True, r={1: 0.5, 2: 0.5}), name="below2", fill=True, closed=True, only="filled"),
            *(Part(Path().M(p + 0.5, y).H(q - 0.5).s(), name=f"dash{i}", acc=True) for i, (p, q) in enumerate(dash))]


@glyph("DocumentBulletList", "a document with a list", styles=RF)
def listed(n):
    ys = S(n, (4, 7, 10), (5, 9, 13))
    return sheet(n, *(sq((S(n, 5, 6), y, S(n, 6, 7), y + 1), f"dot{i}") for i, y in enumerate(ys)), *(il(S(n, 8.5, 9.5), S(n, 10.5, 13.5), y + 0.5, f"l{i}") for i, y in enumerate(ys)))


GROUNDS["PageHead"] = lambda n: plain(sheet(n, band(n, False)))
GROUNDS["PagePlain"] = lambda n: sheet(n, *words(n, ((5.5, 10.5, 4.5), (5.5, 8.5, 7.5)), ((6.5, 13.5, 5.5), (6.5, 10.5, 8.5))))
marks((("DocumentHeader", "Dismiss ArrowDown"), ("DocumentOnePage", "Add ArrowDown Link Sparkle"), ("DocumentBulletList", "Clock ArrowLeft")),
      {"DocumentHeader": ("PageHead", "the head of a page"), "DocumentOnePage": ("PagePlain", "one page"), "DocumentBulletList": ("DocumentBulletList", "a document with a list")})
