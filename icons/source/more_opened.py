"""The second part of the set: what is struck out, tools and signs, the seventy-sixth batch."""
from core import Part, Path, poly
from glyphs2 import S, sq, struck
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


def cross(name, say):
    """A drawing struck out that has its parts on both sides of the line."""
    return lambda draw: glyph(name, say, styles=RA, offcentre=True)(lambda n: struck(draw(n), n))


@cross("CameraOff", "the camera: off")
def nocamera(n):
    e = n - 1.5
    y0, y1, a, b = S(n, (4.5, 13.5, 5.5, 10.5), (5.5, 16.5, 6.5, 13.5))
    c, r = n / 2, S(n, 2.5, 3.5)
    return [Part(poly([(1.5, y0), (a - 1, y0), (a, y0 - 2), (b, y0 - 2), (b + 1, y0), (e, y0), (e, y1), (1.5, y1)], closed=True, r=0.75), name="body"), ring(c, (y0 + y1) / 2 + S(n, 0, 0), r, "lens")]


@cross("FlashlightOff", "the torch: off")
def notorch(n):
    a, b, y0, y1, w = S(n, (4.5, 11.5, 1.5, 5.5, 1.5), (5.5, 14.5, 1.5, 6.5, 2))
    c = n / 2
    e = n - 1.5
    return [Part(poly([(a, y0), (b, y0), (b, y0 + 2), (c + w + 0.5 if n == 20 else 10.5, y1 + 1), (c + w + 0.5 if n == 20 else 10.5, e), (c - w - 0.5 if n == 20 else 5.5, e), (c - w - 0.5 if n == 20 else 5.5, y1 + 1), (a, y0 + 2)], closed=True, r=0.5), name="torch"), wire("rim", (a, y0 + 2), (b, y0 + 2), join=("torch",))]


@glyph("FStop", "how far the lens is open", styles=RA)
def fstop(n):
    e = n - 1.5
    x = S(n, 5.5, 7.5)
    k = S(n, 3, 4)
    y = S(n, 6.5, 7.5)
    return [Part(poly([(x + k, 1.5), (x + 1, 1.5), (x, 2.5), (x, e)], r={1: 0.5}), name="stem", join=("bar",)), wire("bar", (x - k + 1, y), (x + k - 1, y), join=("stem",)), wire("slash", (S(n, 8.5, 10.5), e), (S(n, 13.5, 16.5), S(n, 9.5, 12.5)), acc=True)]


@glyph("Midi", "a plug for music", styles=RA)
def midi(n):
    c = n / 2
    r = S(n, 3.5, 5)
    out = [ring(c, c, c - 1.5, "plug")]
    pts = S(n, ((4, 8), (5, 5), (8, 4), (11, 5), (12, 8)), ((5, 10), (6, 6), (10, 5), (14, 6), (15, 10)))
    return out + [sq((x - S(n, 0.5, 1), y - S(n, 0.5, 1), x + S(n, 0.5, 1), y + S(n, 0.5, 1)), f"pin{i}", acc=True) if n == 20 else sq((x - 1 if x > 8 else x if x < 8 else x - 1, y, x if x > 8 else x + 1 if x < 8 else x + 1, y + 1), f"pin{i}", acc=True) for i, (x, y) in enumerate(pts)] + [sq((c - 1, n - S(n, 4, 5), c + 1, n - 2), "key")]


@under("PeopleCommunityAdd", "plus", "one more in the group")
def community(n):
    return [ring(S(n, 7.5, 9.5), S(n, 3.5, 4.5), S(n, 2, 3), "face"), Part(Path().M(S(n, 3.5, 4.5), S(n, 13.5, 17.5)).V(S(n, 10.5, 12.5)).A(2, S(n, 5.5, 6.5), S(n, 8.5, 10.5)).H(S(n, 10.5, 13.5)).s(), name="shoulders"), dot(S(n, 2.5, 3), S(n, 5.5, 7), S(n, 1.5, 2), "left"), dot(S(n, 12.5, 16), S(n, 5.5, 7), S(n, 1.5, 2), "right")]


@glyph("Earth", "the earth", styles=RA)
def earth(n):
    c = n / 2
    r = c - 1.5
    e = n - 1.5
    a = S(n, ((2.5, 5.5), (6.5, 5.5), (6.5, 9.5), (5.5, 10.5), (5.5, 13.5)), ((2.5, 6.5), (7.5, 6.5), (9.5, 8.5), (9.5, 10.5), (6.5, 13.5), (6.5, 17.5)))
    b = S(n, ((9.5, 2.5), (9.5, 6.5), (13.5, 6.5)), ((12.5, 2.5), (12.5, 5.5), (13.5, 6.5), (17.5, 6.5)))
    return [ring(c, c, r, "globe", join=("land0", "land1")), Part(poly(a), name="land0", acc=True, join=("globe",)), Part(poly(b), name="land1", acc=True, join=("globe",))]


@glyph("EraserTool", "rub it out", styles=RA)
def rubber(n):
    e = n - 1.5
    k, w = S(n, (5, 4), (7, 5))
    x0, y0 = S(n, (8.5, 1.5), (10.5, 1.5))
    a = (x0, y0)
    b = (x0 + w, y0 + w)
    d = (x0 - k, y0 + k)
    f = (b[0] - k, b[1] + k)
    m = S(n, 3, 4)
    return [Part(poly([a, b, f, d], closed=True, r=0.5), name="rubber", join=("band",)), wire("band", (d[0] + k - m, d[1] - k + m), (f[0] + k - m, f[1] - k + m), join=("rubber",)), wire("line", (1.5, e), (e, e), acc=True)]
