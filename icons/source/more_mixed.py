"""The second part of the set: houses, cars, the sky and small signs, the forty-eighth batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_nodes import wire


def dot(x, y, r, name, **kw):
    return Part(circle(x, y, r), role="solid", name=name, **kw)


@glyph("HomeGarage", "a garage", styles=RA)
def garage(n):
    c, y, e = n / 2, S(n, 6.5, 7.5), n - 1.5
    a = S(n, 4.5, 5.5)
    return [Part(poly([(1.5, e), (1.5, y), (c, 1.5), (e, y), (e, e)], r=0.5), name="house"), Part(poly([(a, e), (a, S(n, 9.5, 11.5)), (n - a, S(n, 9.5, 11.5)), (n - a, e)], r=0.25), name="door", acc=True, join=("slat",)),
            wire("slat", (a, S(n, 12.5, 14.5)), (n - a, S(n, 12.5, 14.5)), acc=True, join=("door",))]


@glyph("BuildingLighthouse", "a lighthouse", styles=RA)
def lighthouse(n):
    c, y, b = n / 2, S(n, 5.5, 7.5), n - 1.5
    return [bx((c - 1.5, 1.5, c + 1.5, y), "lamp", 0.5, join=("tower",)), Part(poly([(c - 2.5, y), (c + 2.5, y), (c + 3.5, b), (c - 3.5, b)], closed=True, r=0.25), name="tower", join=("lamp",)),
            *[wire(f"light{i}", (c + s * S(n, 3.5, 4.5), S(n, 3.5, 4.5)), (c + s * S(n, 6.5, 8.5), S(n, 3.5, 4.5)), acc=True) for i, s in enumerate((-1, 1))]]


@glyph("VehicleTrailer", "a trailer", styles=RA, offcentre=True)
def trailer(n):
    y, b, e = S(n, (3.5, 11.5, 12.5), (4.5, 14.5, 16.5))
    c, q = S(n, (7, 2), (9, 2))
    return [Part(Path().M(c - q - 1.5, b).L(1.5, b).L(1.5, y).L(e, y).L(e, b).L(c + q + 1.5, b).s(), name="box", join=("hook",)), dot(c, b + 0.5, q, "wheel", acc=True), wire("hook", (e, b), (n - 1.5, b), join=("box",))]


@glyph("EyeLines", "what is read", styles=RA)
def eyelines(n):
    c, y, w, k = n / 2, S(n, 5, 6), S(n, 6.5, 8.5), S(n, 7.5, 10.0)
    return [Part(Path().M(c - w, y).A(k, c + w, y, sweep=1).A(k, c - w, y, sweep=1).Z().s(), name="eye"), dot(c, y, S(n, 1, 2), "pupil", acc=True), wire("line0", (1.5, n - S(n, 4.5, 5.5)), (n - 1.5, n - S(n, 4.5, 5.5))), wire("line1", (1.5, n - 1.5), (S(n, 9.5, 12.5), n - 1.5))]


@glyph("NumberRow", "a row of numbers", styles=RA)
def numbers(n):
    y, b = S(n, (3.5, 11.5), (4.5, 14.5))
    m = S(n, 7.5, 9.5)
    w = S(n, 3, 4)
    out = [Part(poly([(1.5, y + 1), (2.5, y), (2.5, b)], r=0), name="one")]
    x = S(n, 5.5, 6.5)
    out.append(Part(poly([(x, y), (x + w, y), (x + w, m), (x, m), (x, b), (x + w, b)], r=0.25), name="two"))
    x = S(n, 11.5, 14.5)
    return out + [Part(poly([(x, y), (x + w, y), (x + w, b), (x, b)], r=0.25), name="three", acc=True, join=("bar",)), wire("bar", (x + 1, m), (x + w, m), acc=True, join=("three",))]


@glyph("TetrisApp", "a game of falling blocks", styles=RA)
def blocks(n):
    ys = xs = S(n, (1.5, 5.5, 10.5, 14.5), (1.5, 7.5, 12.5, 18.5))
    out = [Part(poly([(xs[1], ys[0]), (xs[2], ys[0]), (xs[2], ys[1]), (xs[3], ys[1]), (xs[3], ys[2]), (xs[0], ys[2]), (xs[0], ys[1]), (xs[1], ys[1])], closed=True, r=0.25), name="block", acc=True)]
    return out + [wire("ground", (1.5, n - 1.5), (n - 1.5, n - 1.5))]


@glyph("ScreenPerson", "a person on the screen", styles=RA)
def screenperson(n):
    b, e = S(n, (11.5, 14.5), (14.5, 18.5))
    c = n / 2
    return [bx((1.5, 1.5, n - 1.5, b), "screen", 1.0), wire("foot", (c - S(n, 3.5, 4.5), e), (c + S(n, 3.5, 4.5), e)), dot(c, S(n, 5, 6), 2, "face", acc=True),
            Part(poly([(c - S(n, 3, 4), S(n, 10, 12)), (c - S(n, 3, 4), S(n, 8, 9)), (c + S(n, 3, 4), S(n, 8, 9)), (c + S(n, 3, 4), S(n, 10, 12))], closed=True, r=S(n, 1.0, 1.5)), role="solid", name="body", acc=True)]


@glyph("ScreenSearch", "look for what is on the screen", styles=RA)
def screensearch(n):
    b, e = S(n, (11.5, 14.5), (14.5, 18.5))
    c, q = n / 2, S(n, 2, 3)
    y = S(n, 5.5, 7.5)
    k = q * 0.7071
    return [bx((1.5, 1.5, n - 1.5, b), "screen", 1.0), wire("foot", (c - S(n, 3.5, 4.5), e), (c + S(n, 3.5, 4.5), e)), Part(circle(c - 0.5, y, q), name="lens", acc=True, join=("grip",)), wire("grip", (c - 0.5 + k, y + k), S(n, (10.5, 8.5), (13.5, 11.5)), acc=True, join=("lens",))]


@glyph("Health2", "health", styles=RA)
def health(n):
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    e = n - 1.5
    c = n / 2
    return [Part(poly([(a, 1.5), (b, 1.5), (b, a), (e, a), (e, b), (b, b), (b, e), (a, e), (a, b), (1.5, b), (1.5, a), (a, a)], closed=True, r=0.5), name="cross"), sq((c - 1, c - 1, c + 1, c + 1), "heart", acc=True)]


@glyph("TapDouble", "tap twice", styles=RA)
def tap(n):
    c = n / 2
    q, r, s = S(n, (1, 3.5, 6.5), (2, 5.5, 8.5))
    return [dot(c, c, q, "finger", acc=True), Part(circle(c, c, r), name="ring0"), Part(circle(c, c, s), name="ring1")]


@glyph("Script", "a script for a play", styles=RA, offcentre=True)
def script(n):
    a, e, b = S(n, (5.5, 13.5, 14.5), (6.5, 17.5, 18.5))
    k = 3
    return [Part(poly([(a, b - k), (a, 1.5), (e, 1.5), (e, b), (e - k, b)], r=1.0), name="page", join=("roll",)), Part(poly([(2.5, b - k), (e - k, b - k), (e - k, b), (2.5, b)], closed=True, r=1.0), name="roll", join=("page",)),
            *[wire(f"line{i}", (a + 2, y), (e - 2, y), acc=True) for i, y in enumerate(S(n, (4.5, 7.5), (5.5, 8.5, 11.5)))]]
