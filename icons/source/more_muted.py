"""The second part of the set: more of what is off, the sixty-seventh batch. What a symbol is stands in the two corners beside the line."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more_arrows import RA  # noqa: F401
from more_fair import head, ring
from more_mixed import dot
from more_nodes import wire
from more_silent import frame, quiet, viewer
from more_sparks import sparkle


def page(n):
    a = S(n, 1.5, 2.5)
    return bx((a, 1.5, n - a, n - 1.5), "page", 1.0)


def down(n, x, y0, y1):
    k = S(n, 2, 2)
    return [wire("shaft", (x, y0), (x, y1), join=("tip",)), head("tip", x, y1, k, 0, 1, "shaft")]


@quiet("DocumentArrowDownOff", "fetching of documents: off")
def pagedown(n):
    return [page(n)] + down(n, *S(n, (5.5, 8.5, 12.5), (6.5, 9.5, 15.5)))


@quiet("DocumentBulletListOff", "lists: off")
def pagelist(n):
    x = S(n, 4, 5)
    return [page(n), wire("line0", (S(n, 8.5, 10.5), 4.5), (S(n, 11.5, 14.5), 4.5))] + [sq((x, y, x + S(n, 1, 2), y + S(n, 1, 2)), f"bullet{i}") for i, y in enumerate(S(n, (8, 11), (10, 14)))] + [wire("line1", (S(n, 6.5, 9.5), S(n, 11.5, 14.5)), (S(n, 9.5, 12.5), S(n, 11.5, 14.5)))]


@quiet("CircleImageOff", "round pictures: off")
def roundpicture(n):
    c = n / 2
    x, y, r = S(n, (10.5, 5.5, 1.5), (13, 7, 2))
    return [ring(c, c, c - 1.5, "ring", join=("hill",)), dot(x, y, r, "sun"), Part(poly(S(n, [(2.5, 10.5), (5.5, 7.5), (9.5, 11.5)], [(3.5, 13.5), (7.5, 9.5), (12.5, 14.5)])), name="hill", join=("ring",))]


@quiet("HDOff", "high definition: off")
def definition(n):
    w, h = S(n, (4, 5), (5, 7))
    e = n - 1.5
    m = e - h / 2 if n == 20 else e - 3
    m = round(m - 0.5) + 0.5
    x = e - w
    return [wire("post0", (1.5, e - h), (1.5, e), join=("bar",)), wire("post1", (1.5 + w, e - h), (1.5 + w, e), join=("bar",)), wire("bar", (1.5, m), (1.5 + w, m), join=("post0", "post1")),
            Part(poly([(x, 1.5), (e, 1.5), (e, 1.5 + h), (x, 1.5 + h)], closed=True, r={1: 2.0, 2: 2.0}), name="d")]


@quiet("NotepadPersonOff", "notes about someone: off")
def notesperson(n):
    y = S(n, 2.5, 3.5)
    xs = S(n, (8.5, 11.5), (10.5, 14.5))
    x0, y0, h, w, z = S(n, (5, 9, 1, 2, 13), (5.5, 11.5, 1.5, 2.5, 17))
    return [bx((1.5, y, n - 1.5, n - 1.5), "pad", 1.0, join=("ring0", "ring1"))] + [wire(f"ring{i}", (x, 1.5), (x, y + S(n, 2, 2)), join=("pad",)) for i, x in enumerate(xs)] + [dot(x0, y0, h, "face"), sq((x0 - w, y0 + h + 1, x0 + w, z), "body", r=S(n, 0.5, 1.0))]


@quiet("KeyboardMouseOff", "keyboard and mouse: off")
def keysmouse(n):
    e = n - 1.5
    a, b = S(n, (9.5, 8.5), (11.5, 10.5))
    x0, x1, y1 = S(n, (10.5, 14.5, 7.5), (12.5, 18.5, 9.5))
    m = (x0 + x1) / 2
    return [bx((1.5, b, a, e), "keys", 1.0), wire("space", (4.5, e - S(n, 2, 3)), (S(n, 6.5, 8.5), e - S(n, 2, 3))), Part(poly([(x0, 1.5), (x1, 1.5), (x1, y1), (x0, y1)], closed=True, r=2.0), name="mouse"),
            sq((m - S(n, 0.5, 0.5), 3, m + 0.5, S(n, 5, 6)), "wheel")]


@quiet("SoundWaveCircleSparkleOff", "the clearer sound: off")
def wavesparkle(n):
    c = S(n, 7.5, 9.5)
    s = sparkle(n, *S(n, (11, 4), (14, 5)))
    s.acc = False
    xs, tops = S(n, ((4.5, 6.5), ((7.5, 9.5), (8.5, 11.5))), ((5.5, 7.5), ((8.5, 11.5), (10.5, 14.5))))
    return [Part(arc(c, c, c - 1.5, 0, 270), name="ring"), s] + [wire(f"wave{i}", (x, a), (x, b)) for i, (x, (a, b)) in enumerate(zip(xs, tops))]
