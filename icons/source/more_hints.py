"""The second part of the set: places of dashes with a sign in them, phones and two screens, the twenty-sixth batch."""
import math

from core import Part, arc, poly
from glyphs2 import S, bx, il, sq
from more import glyph
from more_arrows import RA, RFA, arrow
from more_inside import inside, sign, tick


# ---------------------------------------------------------------- a ring and a square that are not there yet
def dashed_ring(n):
    """Eight dashes that are the same at each quarter of the ring; each quarter starts and ends on a whole pixel at its axis."""
    c, r = n / 2, n / 2 - 1.5
    w = S(n, 6, 11)
    half = math.degrees(math.asin(1.5 / r))
    return [Part(arc(c, c, r, a - half, a + half), name=f"axis{a}") for a in (0, 90, 180, 270)] + [Part(arc(c, c, r, a - w, a + w), name=f"way{a}") for a in (45, 135, 225, 315)]


def dashed_square(n, y0=1.5, y1=None):
    """Four corners, and a dash in the middle of each side."""
    e, y1, k = n - 1.5, y1 or n - 1.5, S(n, 2, 3)
    out = [Part(poly([(x, y + dy * k), (x, y), (x + dx * k, y)], r=0.5), name=f"corner{i}") for i, (x, y, dx, dy) in enumerate(((1.5, y0, 1, 1), (e, y0, -1, 1), (e, y1, -1, -1), (1.5, y1, 1, -1)))]
    m = n / 2
    return out + [Part(poly([(m - 1.5, y), (m + 1.5, y)]), name=f"level{y:g}") for y in (y0, y1)] + ([Part(poly([(x, m - 1.5), (x, m + 1.5)]), name=f"post{x:g}") for x in (1.5, e)] if y1 - y0 > 11 else [])


def in_dashes(draw, square=False):
    return lambda n: [*(dashed_square if square else dashed_ring)(n), *inside(draw(n), n / 2 + (draw is one_play), n / 2)]


def one_play(n):
    """A pixel right of the middle, where its weight is."""
    k = S(n, 3, 4)
    return [Part(poly([(0, 0), (k, k), (0, 2 * k)], closed=True), role="solid", name="play")]


def tiles(n):
    k, s = S(n, (2, 4), (3, 5))
    return [sq((i * s, j * s, i * s + k, j * s + k), f"tile{i}{j}") for i in range(2) for j in range(2)]


def back(n):
    w, k = S(n, (7, 2), (9, 3))
    return arrow([(w - 0.5, k + 0.5), (0.5, k + 0.5)], k)


def face(n):
    k, s, y = S(n, (2, 4, 4.5), (2, 6, 6.5))
    return [sq((0, 0, k, k), "eye0"), sq((s, 0, s + k, k), "eye1"), il(0.5, s + k - 0.5, y, "mouth")]


for _name, _say, _draw, _square in (("CircleHint", "a circle that is not there yet", None, False), ("CheckmarkCircleHint", "a check that may come", tick, False), ("ErrorCircleHint", "an error that may come", sign("bang"), False),
                                    ("HeartCircleHint", "a heart that may come", sign("heart"), False), ("PlayCircleHint", "play when it is there", one_play, False), ("EmojiHint", "a face that may come", face, False),
                                    ("CircleHintDismiss", "no circle here", sign("x"), False),
                                    ("SquareHintApps", "a place for programs", tiles, True), ("SquareHintArrowBack", "back to its place", back, True)):
    glyph(_name, _say, styles=RA if _draw else ("regular",), mirror=_name == "SquareHintArrowBack")(in_dashes(_draw, _square) if _draw else dashed_ring)


# ---------------------------------------------------------------- phones
def phone(n, *held, x=None):
    x = S(n, 3.5, 4.5) if x is None else x
    return [bx((x, 1.5, n - x, n - 1.5), "phone", 1.0), *held]


def shaken(n):
    """The phone, with a line at each side of it."""
    x, k = S(n, (4.5, 3), (5.5, 4))
    m = n / 2
    return phone(n, x=x) + [Part(poly([(a, m - k + 0.5), (a, m + k - 0.5)]), name=f"wave{i}", acc=True) for i, a in enumerate((1.5, n - 1.5))]


def span(n, out):
    """Wider or narrower than one phone: arrows at the sides."""
    m, k = n / 2 - 0.5, 2
    x, g = S(n, 5.5, 6.5), 1.5
    way = [[(4.5, m), (g, m)], [(n - 4.5, m), (n - g, m)]]
    return [bx((x + 1, 1.5, n - x - 1, n - 1.5), "phone", 1.0)] + [q for i, pts in enumerate(way) for q in arrow(pts if out else pts[::-1], k, i=str(i), acc=True)]


def speaker(n):
    h, w = S(n, (2, 3), (4, 3))
    return [Part(poly([(0, w), (2, w), (2 + w, 0), (2 + w, 2 * w + h), (2, w + h), (0, w + h)], closed=True), role="solid", name="speaker")]


glyph("PhoneVibrate", "the phone shakes for a call", styles=RFA)(shaken)
glyph("PhonePageHeader", "the top of a page on the phone", styles=RFA)(lambda n: phone(n, sq((S(n, 5, 6), 4, n - S(n, 5, 6), S(n, 6, 7)), "bar", acc=True)))
glyph("PhoneSpeaker", "the speaker of the phone", styles=RFA)(lambda n: phone(n, *inside(speaker(n), n / 2, n / 2)))


# ---------------------------------------------------------------- two screens beside each other
def screens(n, *held):
    a, b, m = S(n, (2.5, 13.5, 6.5), (3.5, 16.5, 8.5))
    return [bx((1.5, a, m, b), "left", 0.5), bx((n - m, a, n - 1.5, b), "right", 0.5), *held]


def ruled(n, y):
    """A rule from side to side of each screen."""
    m = S(n, 6.5, 8.5)
    return [Part(poly([(a, y), (b, y)]), name=f"rule{a}", inner=True, acc=True) for a, b in ((2.5, m - 1), (n - m + 1, n - 2.5))]


glyph("DualScreenHeader", "the top of a page on two screens", styles=RFA)(lambda n: screens(n, *ruled(n, S(n, 5.5, 6.5))))
glyph("DualScreenStatusBar", "the state at the foot of two screens", styles=RFA)(lambda n: screens(n, *ruled(n, S(n, 10.5, 13.5))))
glyph("DualScreenPagination", "pages on two screens", styles=RFA)(lambda n: [bx((1.5, 1.5, S(n, 6.5, 8.5), S(n, 9.5, 13.5)), "left", 0.5), bx((n - S(n, 6.5, 8.5), 1.5, n - 1.5, S(n, 9.5, 13.5)), "right", 0.5),
                                                                                *[sq((x, n - 3, x + 2, n - 1), f"dot{x}", inner=False, acc=i == 1) for i, x in enumerate(S(n, (3, 7, 11), (4, 9, 14)))]])


glyph("PhoneSpanOut", "wider than the phone", styles=RFA)(lambda n: span(n, True))
glyph("PhoneSpanIn", "as narrow as the phone", styles=RFA)(lambda n: span(n, False))
