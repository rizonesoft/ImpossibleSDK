"""The second part of the set: a small sign inside a page, the clipboard, a ring, a square or a window, the nineteenth batch."""
import copy

import glyphs2
from core import Part, circle, poly
from cutback import _points
from glyphs2 import S, bx, il, iv, sq
from more import glyph, ground, mark, marks
from more_code import brackets, letter, sheet
from more_grounds import SAY6

RFA = ("regular", "filled", "accent")


def ink(parts):
    """The box that the parts cover, on whole pixels."""
    boxes = [(x - h, y - h, x + h, y + h) for p in parts for h in [0 if p.role == "solid" else p.w / 2] for x, y in _points(p.d)]
    a, b, c, d = zip(*boxes)
    return round(min(a)), round(min(b)), round(max(c)), round(max(d))


def inside(parts, x, y, plain=()):
    """The parts with their middle at x, y, or half a pixel before it: every one a detail of what it stands in, which takes the accent,
    save the plain ones."""
    a, b, c, d = ink(parts)
    out = []
    for p in glyphs2.moved(parts, int(x - (c - a) / 2) - a, int(y - (d - b) / 2) - b):
        p = copy.copy(p)
        p.acc, p.inner = not p.hole and p.name not in plain, not p.hole
        out.append(p)
    return out


def sign(kind):
    return lambda n: mark(n, kind)


# ---------------------------------------------------------------- signs of their own
def angle(n):
    k, w = S(n, (2, 7), (3, 11))
    return brackets(n, 0.5, w - 0.5, k + 0.5, k)


def pulse(n):
    """A heartbeat: it rises and falls back at 45 degrees and drops straight, so every pixel of it is whole."""
    return [Part(poly(S(n, [(0.5, 2.5), (1.5, 2.5), (3.5, 0.5), (3.5, 4.5), (5.5, 2.5), (6.5, 2.5)], [(0.5, 3.5), (1.5, 3.5), (4.5, 0.5), (4.5, 6.5), (7.5, 3.5), (8.5, 3.5)]), r=0), name="pulse")]


def bars(n):
    return [sq(b, f"b{i}") for i, b in enumerate(S(n, ((0, 3, 2, 7), (3, 0, 5, 7), (6, 4, 8, 7)), ((0, 4, 2, 9), (4, 0, 6, 9), (8, 5, 10, 9))))]


def text(word, h16, h20, w16, w20):
    def draw(n):
        out, x = [], 0.5
        for i, (ch, w) in enumerate(zip(word, S(n, w16, w20))):
            out += letter(ch, x, 0.5, w, S(n, h16, h20), f"{ch}{i}")
            x += w + 2
        return out
    return draw


def square(n):
    k = S(n, 6, 8)
    return [bx((0.5, 0.5, k - 0.5, k - 0.5), "square", 0.5)]


def one(n):
    k = S(n, 7.5, 9.5)
    return [iv(2.5, 0.5, k, "stem"), Part(poly([(0.5, 2.5), (1.5, 1.5)]), name="flag", join=("stem",))]


def low_bars(n):
    return [sq(b, f"b{i}") for i, b in enumerate(S(n, ((0, 3, 2, 6), (3, 0, 5, 6), (6, 4, 8, 6)), ((0, 4, 2, 8), (4, 0, 6, 8), (8, 5, 10, 8))))]


def tick(n):
    return [Part(poly(S(n, [(0.5, 2.5), (2.5, 4.5), (6.5, 0.5)], [(0.5, 3.5), (3.5, 6.5), (9.5, 0.5)]), r=0), name="tick")]


def month(n):
    s, k = S(n, (3, 2), (4, 2))
    return [sq((i * s, j * s, i * s + k, j * s + k), f"d{i}{j}") for i in range(3) for j in range(2)]


def day(n):
    """A leaf of a calendar."""
    w, h = S(n, (8, 6), (10, 8))
    return [bx((0.5, 0.5, w - 0.5, h - 0.5), "leaf", 0.5), sq((1, 1, w - 1, 2), "head")]


def forward(n):
    k = S(n, 3, 4)
    return [Part(poly([(i * (k + 1), 0), (i * (k + 1) + k, k), (i * (k + 1), 2 * k)], closed=True), role="solid", name=f"play{i}") for i in range(2)]


def chevrons(n):
    k = S(n, 2, 3)
    return [Part(poly([(0.5, y + 0.5), (k + 0.5, y + k + 0.5), (2 * k + 0.5, y + 0.5)], r=0), name=f"chevron{i}") for i, y in enumerate(S(n, (0, 3), (0, 4)))]


def underlined(n):
    k, y = S(n, (6, 6), (8, 8))
    return [Part(poly(S(n, [(1.5, 2.5), (2.5, 3.5), (5.5, 0.5)], [(1.5, 3.5), (3.5, 5.5), (8.5, 0.5)]), r=0), name="tick"), il(0.5, k + 0.5, y + 0.5, "line")]


def plus_minus(n):
    c, y = S(n, (2.5, 6.5), (3.5, 8.5))
    e = 2 * c - 0.5
    return [Part(poly([(c, 0.5), (c, e)]), name="stem", join=("across",)), Part(poly([(0.5, c), (e, c)]), name="across", join=("stem",)), il(0.5, e, y, "minus")]


def folder(n):
    w, h, k = S(n, (8, 6, 3), (10, 8, 4))
    return [Part(poly([(0.5, 0.5), (k - 0.5, 0.5), (k + 0.5, 1.5), (w - 0.5, 1.5), (w - 0.5, h - 0.5), (0.5, h - 0.5)], closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="folder", closed=True)]


# ---------------------------------------------------------------- what they stand in
def in_page(draw):
    return lambda n: sheet(n, *inside(draw(n), n / 2, n / 2))


def in_clipboard(draw, down=0):
    """The clip has air below it, so what is as tall as the paper stands lower."""
    return lambda n: [*ground("Clipboard", n), *inside(draw(n), n / 2, S(n, 9.5, 12) + down)]


def in_clipboard_low(draw):
    return in_clipboard(draw, 1)


def in_clipboard_mid(draw):
    """Lower at 16 px alone, where the clip is nearer."""
    return lambda n: in_clipboard(draw, S(n, 1, 0))(n)


def in_ring(draw, down=0):
    return lambda n: [Part(circle(n / 2, n / 2, (n - 3) / 2), name="ring", fill=True, closed=True), *inside(draw(n), n / 2, n / 2 + down, ("line",))]


def in_ring_low(draw):
    return in_ring(draw, 1)


def in_square(draw):
    return lambda n: [bx((1.5, 1.5, n - 1.5, n - 1.5), "square", 1.0), *inside(draw(n), n / 2, n / 2)]


INSIDE = (
    (in_page, (("DocumentData", "a document with data", bars), ("DocumentFolder", "a document with a folder", folder), ("DocumentSquare", "a document with a square", square), ("DocumentPulse", "", pulse),
               ("DocumentNumber1", "the first document", one), ("DocumentChevronDouble", "more of the document, below", chevrons), ("DocumentTask", "", tick))),
    (in_clipboard, (("ClipboardCode", "code on the clipboard", angle), ("ClipboardTask", "a task on the clipboard", tick), ("ClipboardPulse", "a health record on the clipboard", pulse),
                    ("ClipboardMonth", "a month on the clipboard", month), ("ClipboardNumber123", "numbers on the clipboard", text("123", 4, 6, (0, 1, 1), (1, 2, 2))))),
    (in_clipboard_mid, (("ClipboardDay", "a day on the clipboard", day),)),
    (in_clipboard_low, (("Clipboard3Day", "three days on the clipboard", text("3", 5, 7, (3,), (4,))), ("ClipboardDataBar", "a chart on the clipboard", low_bars),
                        ("ClipboardChatEmpty", "a chat on the clipboard", sign("chat")))),
    (in_ring_low, (("HeartCircle", "a heart in a ring", sign("heart")),)),
    (in_ring, (("CodeCircle", "code, in a ring", angle), ("ErrorCircle", "an error, in a ring", sign("bang")), ("SparkleCircle", "made by an assistant, in a ring", sign("sparkle")),
               ("ArrowSyncCircle", "keep in sync, in a ring", sign("sync")), ("FastForwardCircle", "fast forward, in a ring", forward),
               ("CheckmarkUnderlineCircle", "checked and underlined, in a ring", underlined), ("AddSubtractCircle", "add or take away, in a ring", plus_minus))),
    (in_square, (("SearchSquare", "a search, in a square", sign("search")), ("LinkSquare", "a link, in a square", sign("link")), ("PulseSquare", "a pulse, in a square", pulse),
                 ("ArrowSquare", "an arrow, in a square", sign("right")))))
for _put, _rows in INSIDE:
    for _name, _say, _draw in _rows:
        if _say:
            glyph(_name, _say, styles=RFA, mirror=_name in ("ArrowSquare", "FastForwardCircle"))(_put(_draw))


# ---------------------------------------------------------------- the marks of the set on more symbols
SAY19 = {**SAY6, **{head: (head, say) for head, say in (("PanelLeftHeader", "the panel at the left"), ("CardUI", "a card"), ("LineHorizontal5", "lines"))}}
marks((("Home", "Database"), ("Receipt", "Money"), ("Filmstrip", "Image"), ("Notepad", "Sparkle"), ("Slide", "ArrowRight"), ("PanelLeftHeader", "Key"), ("CardUI", "Info"), ("LineHorizontal5", "Error"),
       ("Table", "Image"), ("Navigation", "Briefcase")), SAY19)
