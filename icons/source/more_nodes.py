"""The second part of the set: things joined by lines, and small things of the house and the computer, the twenty-fourth batch."""
import math

from core import Part, Path, arc, circle, poly
from glyphs2 import S, bx, il, sq
from more import glyph
from more_arrows import RA, RFA
from more_struck import off
from more_ways import tip

RF = ("regular", "filled")


# ---------------------------------------------------------------- nodes and the lines between them
def wire(name, *pts, r=0.0, **kw):
    return Part(poly(list(pts), r=r), name=name, **kw)


def org(n, at):
    """One above two."""
    k, w = 2, 2.5
    m, e = n / 2, n - 1.5
    t, u, mid = S(n, (1.5, 10.5, 7.5), (1.5, 14.5, 10.5))

    def box(x, y, name, w=k):
        return Part(poly([at((x - w, y)), at((x + w, y)), at((x + w, y + 2 * k)), at((x - w, y + 2 * k))], closed=True, r=0.5), name=name, fill=True, closed=True)
    x0, x1 = 1.5 + k, e - k
    return [box(m, t, "top", w), box(x0, u, "b0"), box(x1, u, "b1"), Part(poly([at((x0, u)), at((x0, mid)), at((x1, mid)), at((x1, u))]), name="ways", join=("b0", "b1", "stem")),
            Part(poly([at((m - 0.5, t + 2 * k)), at((m - 0.5, mid))]), name="stem", join=("top", "ways"))]


glyph("Org", "who works for whom", styles=RF, offcentre=True)(lambda n: org(n, lambda p: p))
glyph("OrganizationHorizontal", "who works for whom, from the left", styles=RF, offcentre=True, mirror=True)(lambda n: org(n, lambda p: (p[1], p[0])))


@glyph("ShareNodes", "share with others", styles=RF, offcentre=True, mirror=True)
def shared(n):
    a, b = 3, n - 3
    m = n / 2
    k = S(n, 5, 7)
    d = S(n, 3, 6)
    return [*[bx((x - 1.5, y - 1.5, x + 1.5, y + 1.5), f"n{i}", 0.5) for i, (x, y) in enumerate(((a, m), (b, m - k), (b, m + k)))], wire("w1", (a + 3.5, m - 1.5), (a + 3.5 + d, m - 1.5 - d)), wire("w2", (a + 3.5, m + 0.5), (a + 3.5 + d, m + 0.5 + d))]


# ---------------------------------------------------------------- boxes with lights
def server(n, y0, y1, name):
    m = (y0 + y1) / 2
    return [bx((1.5, y0, n - 1.5, y1), name, 0.5), sq((n - 6, m - 1, n - 4, m + 1), name + "light", acc=True), sq((4, m - 1, S(n, 7, 8), m + 1), name + "slot")]


glyph("ServerMultiple", "servers", styles=RFA)(lambda n: [p for i, (a, b) in enumerate(S(n, ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5)))) for p in server(n, a, b, f"s{i}")])


@glyph("ToggleMultiple", "switches", styles=RFA)
def switches(n):
    out = []
    for i, (a, b) in enumerate(S(n, ((1.5, 6.5), (9.5, 14.5)), ((2.5, 7.5), (12.5, 17.5)))):
        m, r = (a + b) / 2, (b - a) / 2
        x = n - 1.5 - r if i == 0 else 1.5 + r
        out += [bx((1.5, a, n - 1.5, b), f"case{i}", r), sq((x - 1, m - 1, x + 1, m + 1), f"knob{i}", acc=i == 0)]
    return out


@glyph("Password", "a password", styles=RFA)
def password(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    return [bx((1.5, a, n - 1.5, b), "box", 1.0), *[sq((x, n / 2 - 1, x + 2, n / 2 + 1), f"d{x}", acc=True) for x in S(n, (4, 7, 10), (4, 9, 14))]]


@glyph("SelectObject", "choose the thing", styles=RA)
def select(n):
    e = n - 1
    return [sq((x, y, x + 3, y + 3), f"h{x}{y}", inner=False, acc=True) for x in (1, e - 3) for y in (1, e - 3)] + \
        [wire(name, a, b) for name, a, b in (("t", (5.5, 2.5), (n - 5.5, 2.5)), ("b", (5.5, n - 2.5), (n - 5.5, n - 2.5)), ("l", (2.5, 5.5), (2.5, n - 5.5)), ("r", (n - 2.5, 5.5), (n - 2.5, n - 5.5)))]


# ---------------------------------------------------------------- things
@glyph("RSS", "news from a site", styles=RA, offcentre=True)
def feed(n):
    e = n - 1.5
    out = [sq((1, n - 4, 4, n - 1), "dot", inner=False, r=1)]
    for i, r in enumerate(S(n, (7, 13), (9, 17))):
        out.append(Part(arc(1.5, e, r, -90, 0), name=f"wave{i}", acc=True))
    return out


@glyph("MusicNoteOne", "a note of music", styles=RF, offcentre=True)
def note_(n):
    x, r = S(n, (8.5, 2.5), (10.5, 3.0))
    cy = n - 1.5 - r
    cx = x - r
    return [Part(circle(cx, cy, r), name="head_", fill=True, closed=True, join=("stem",)), Part(poly([(x, cy), (x, 1.5), (x + S(n, 4, 5), 1.5 + S(n, 4, 5))]), name="stem", join=("head_", "tip")), tip((x, 1.5), "tip", "stem")]


def watch(n, *face):
    a, b, c, d = S(n, (3.5, 12.5, 5.5, 10.5), (4.5, 15.5, 6.5, 13.5))
    return [bx((a, 4.5, b, n - 4.5), "case", 1.0, join=("s0", "s1")), Part(poly([(c, 4.5), (c, 1.5), (d, 1.5), (d, 4.5)]), name="s0", join=("case",)), Part(poly([(c, n - 4.5), (c, n - 1.5), (d, n - 1.5), (d, n - 4.5)]), name="s1", join=("case",)), *face]


glyph("Smartwatch", "a watch", styles=RF)(lambda n: watch(n))
glyph("SmartwatchDot", "a watch with news", styles=RFA)(lambda n: watch(n, sq((n / 2 - 1, n / 2 - 1, n / 2 + 1, n / 2 + 1), "dot", acc=True)))


def play(n, x, y, k):
    return Part(poly([(x, y - k), (x + k, y), (x, y + k)], closed=True), role="solid", name="play", inner=True, acc=True)


glyph("VideoClip", "a piece of film", styles=RFA)(lambda n: [bx((1.5, S(n, 2.5, 3.5), n - 1.5, n - S(n, 2.5, 3.5)), "film", 1.0), play(n, S(n, 7, 8), n / 2, S(n, 3, 4))])


@glyph("StreetSign", "signs to streets", styles=RF, offcentre=True)
def street(n):
    a = 2.5
    m, k = n / 2 - 0.5, S(n, 2, 3)
    e = n - 1.5
    return [Part(poly([(1.5, a), (e - k, a), (e, a + k), (e - k, a + 2 * k), (1.5, a + 2 * k)], closed=True), name="sign", fill=True, closed=True, join=("post", "tip")), tip((e, a + k), "tip", "sign"), wire("post", (m, a + 2 * k), (m, e), join=("sign",)), wire("foot", (m - 3, e), (m + 3, e), join=("post",))]


@glyph("Vote", "put in a vote", styles=RFA, offcentre=True)
def vote(n):
    y, a, k = S(n, (8.5, 3.5, 5), (10.5, 4.5, 6))
    return [bx((1.5, y, n - 1.5, n - 1.5), "box", 0.5), wire("slip", (a, y - 2), (a, 1.5), (n - a, 1.5), (n - a, y - 2)), wire("tick", *S(n, [(5.5, 5.5), (6.5, 6.5), (9.5, 3.5)], [(6.5, 5.5), (8.5, 7.5), (12.5, 3.5)]), acc=True)]


@glyph("Road", "a road", styles=RA)
def road(n):
    a, b = S(n, (5.5, 1.5), (6.5, 1.5))
    return [wire("l", (a, 1.5), (b, n - 1.5)), wire("r", (n - a, 1.5), (n - b, n - 1.5)), *[sq((n / 2 - 1, y, n / 2 + 1, y + S(n, 2, 3)), f"d{y}", inner=False, acc=True) for y in S(n, (2, 7, 12), (2, 8, 14))]]


@glyph("Moon", "the moon", styles=RF, offcentre=True)
def moon(n):
    r = n / 2 - 1.5
    c, q = n / 2, r * 0.8
    d = S(n, 4, 5)
    x, y = c + d * 0.75, c - d * 0.75
    dist = math.hypot(x - c, y - c)
    a = (r * r - q * q + dist * dist) / (2 * dist)
    h = math.sqrt(r * r - a * a)
    ux, uy = (x - c) / dist, (y - c) / dist
    p0, p1 = (c + a * ux + h * uy, c + a * uy - h * ux), (c + a * ux - h * uy, c + a * uy + h * ux)
    return [Part(Path().M(*p0).A(r, *p1, large=1, sweep=0).A(q, *p0, large=0, sweep=1).Z().s(), name="moon", fill=True, closed=True)]


@glyph("Cursor", "the pointer", styles=RF, offcentre=True)
def cursor(n):
    h, k = S(n, (13, 4), (17, 5))
    x, y = S(n, (3.5, 1.5), (4.5, 1.5))
    pts = [(x, y), (x + h - k, y + h - k), (x + k, y + h - k), (x, y + h)]
    return [Part(poly(pts, closed=True), name="arrow", fill=True, closed=True, join=("tip0", "tip1", "tip2")), *[tip(pts[i], f"tip{i // 2 + i % 2}", "arrow") for i in (0, 1, 3)]]


glyph("MusicNoteOff1", "no music", styles=RFA)(off("MusicNoteOne"))
