"""The second part of the set: letters and the way they run, words in a page or a window, gestures and small charts, the thirtieth batch."""
from core import Part, circle, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA, RFA, arrow
from more_code import letter
from more_inside import in_page, in_square
from more_nodes import wire


# ---------------------------------------------------------------- the way that letters run
@glyph("TextDirectionHorizontal", "the text runs across", styles=RA, mirror=True)
def across(n):
    w, h, y = S(n, (5, 7, 12.5), (6, 10, 16.5))
    e = n - 1.5
    return [*letter("A", 1.5, 1.5, w, h, "a"), *letter("A", e - w, 1.5, w, h, "b"), *arrow([(1.5, y), (e, y)], 2, acc=True)]


@glyph("TextDirectionVertical", "the text runs down", styles=RA)
def down(n):
    w, h, x = S(n, (7, 5, 12.5), (8, 7, 15.5))
    e = n - 1.5
    return [*letter("A", 1.5, 1.5, w, h, "a", 3), *letter("A", 1.5, e - h, w, h, "b", 3), *arrow([(x, 1.5), (x, e)], 2, acc=True)]


@glyph("TextUnderlineCharacterU", "underline, with the letter U", styles=RA)
def underlined(n):
    a, b, w = S(n, (4.5, 10.5, 2.5), (5.5, 14.5, 3.5))
    e = n - 1.5
    return [Part(poly([(a, 1.5), (a, b), (n - a, b), (n - a, 1.5)], r=S(n, 2, 3)), name="u"), wire("under", (w, e), (n - w, e), acc=True)]


@glyph("TextPeriodAsterisk", "a full stop and a star", styles=RA)
def stop_star(n):
    k, x, y = S(n, (3, 11.5, 4.5), (4, 14.5, 5.5))
    lines = {"tall": (0, k), "across": (k, 0), "fall": (k - 1, k - 1), "rise": (k - 1, 1 - k)}
    return [sq(S(n, (1, 12, 4, 15), (1, 15, 5, 19)), "stop", inner=False), *[wire(m, (x - dx, y - dy), (x + dx, y + dy), acc=True, join=tuple(set(lines) - {m})) for m, (dx, dy) in lines.items()]]


def paragraph(n, right):
    """The paragraph mark above an arrow."""
    a, b, c, y, r, e = S(n, (7.5, 10.5, 12.5, 8.5, 4, 12.5), (9.5, 13.5, 15.5, 11.5, 5, 16.5))
    pts = [(1.5, e), (n - 1.5, e)]
    return [Part(poly([(a + 0.5, 1), (a - r + 0.5, 1), (a - r - 0.5, 2), (a - r - 0.5, r + 1), (a - r + 0.5, r + 2), (a + 0.5, r + 2)], closed=True), role="solid", name="bowl", join=("stem", "top")),
            wire("top", (a, 1.5), (c, 1.5), join=("stem", "stem1", "bowl")), wire("stem", (a, 1.5), (a, y), join=("top", "bowl")), wire("stem1", (b, 1.5), (b, y), join=("top",)), *arrow(pts if right else pts[::-1], 2, acc=True)]


glyph("TextParagraphDirectionRight", "the paragraph runs to the right", styles=RA)(lambda n: paragraph(n, True))
glyph("TextParagraphDirectionLeft", "the paragraph runs to the left", styles=RA)(lambda n: paragraph(n, False))


# ---------------------------------------------------------------- words in a page, a square and a window
def written(word, w16, h16, w20, h20):
    """The word by its letters, one pixel between them; w: the width of each letter between the middles of its strokes."""
    def draw(n):
        ws, h = S(n, (w16, h16), (w20, h20))
        out, x = [], 0.5
        for i, (ch, w) in enumerate(zip(word, ws)):
            out += letter(ch, x, 0.5, w, h, f"{ch}{i}")
            x += w + 2
        return out
    return draw


glyph("DocumentJavascript", "a script", styles=RFA)(in_page(written("JS", (2, 2), 4, (2, 3), 6)))
glyph("JavaScript", "JavaScript", styles=RFA)(in_square(written("JS", (2, 3), 6, (3, 3), 6)))


def plate(n):
    y = S(n, 2.5, 3.5)
    return bx((1.5, y, n - 1.5, n - y), "plate", 1.0)


glyph("DocumentMarkdown", "a document in Markdown", styles=RFA)(in_page(lambda n: letter("M", 0.5, 0.5, 4, S(n, 5, 7), "m")))


@glyph("TextTTag", "a letter in a tag of code", styles=RFA)
def tagged(n):
    a, y, k = S(n, (4.5, 5.5, 5), (5.5, 6.5, 7))
    m = S(n, 7.5, 9.5)
    return [plate(n), Part(poly([(a, y), (2 * m - a, y)]), name="t", inner=True, acc=True, join=("stem",)), Part(poly([(m, y), (m, y + k)]), name="stem", inner=True, acc=True, join=("t",))]


# ---------------------------------------------------------------- charts
@glyph("Flowchart", "a chart of steps", styles=RFA, mirror=True)
def flowchart(n):
    k, e = S(n, 4, 6), n - 1.5
    y = 1.5 + k / 2
    x = e - k / 2
    return [bx((1.5, 1.5, 1.5 + k, 1.5 + k), "first", 0.5), bx((e - k, e - k, e, e), "last", 0.5), *arrow([(k + 3.5, y), (x, y), (x, e - k - 2)], 2, acc=True)]


@glyph("Likert", "agree or not", styles=RA)
def likert(n):
    r, x, e = S(n, (2, 3.5, 14.5), (2.5, 4, 18.5))
    out = []
    for i, c in enumerate(S(n, (3.5, 12.5), (4, 16))):
        y = c if n == 16 else c - 0.5
        out += [Part(circle(x, c, r), name=f"r{i}", closed=True, acc=i == 0), wire(f"l{i}", (S(n, 7.5, 8.5), y), (e, y))]
    return out


# ---------------------------------------------------------------- fingers on the glass
def swipe(n, up):
    """Two fingers put down, and the way they go."""
    m, k, d = S(n, (7.5, 4, 2), (9.5, 5, 3))
    f = (lambda y: 2 * m + 1 - y) if up else (lambda y: y)
    fingers = [wire(f"finger{x}", (x, f(1.5)), (x, f(3.5))) for x in (m - d, m + d)]
    return [*fingers, *arrow([(m, f(5.5)), (m, f(n - 1.5))], k, acc=True)]


glyph("DoubleSwipeDown", "two fingers go down", styles=RA)(lambda n: swipe(n, False))
glyph("DoubleSwipeUp", "two fingers go up", styles=RA)(lambda n: swipe(n, True))
