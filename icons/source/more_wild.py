"""The second part of the set: showers by day and by night, animals, food, sport, plants, tools and more things."""
import math

from core import Part, Path, circle, poly
from cutback import cut_back
from glyphs2 import S, bx, px, sq
from more import glyph, raw
from more_arrows import RA, RFA, arrow
from more_day import crescent
from more_nodes import wire
from more_things import cloud, flake, gust, streak, sun

RF = ("regular", "filled")


def ring(x, y, r, name, **kw):
    return Part(circle(x, y, r), name=name, fill=kw.pop("fill", True), closed=True, **kw)


def ball(x, y, r, name, **kw):
    return Part(circle(x, y, r), role="solid", name=name, **kw)


def shape(name, d, **kw):
    return Part(d.Z().s(), name=name, fill=True, closed=True, **kw)


def arc(name, x0, y0, r, x1, y1, sweep=1, large=0, **kw):
    return Part(Path().M(x0, y0).A(r, x1, y1, large=large, sweep=sweep).s(), name=name, **kw)


# ---------------------------------------------------------------- what falls by day and by night
def hail(n):
    return [sq((x, y, x + 2, y + 2), f"hail{i}", inner=False, acc=True) for i, (x, y) in enumerate(S(n, ((5, 12), (8, 13), (11, 12)), ((7, 15), (11, 17), (15, 15))))]


def showers(n):
    return [streak(x, S(n, 12.5, 16.5), 2, i) for i, x in enumerate(S(n, (7.5, 10.5, 13.5), (8.5, 12.5, 16.5)))]


def snowing(n):
    return [p for i, (x, y) in enumerate(S(n, ((6.5, 13.5), (12.5, 13.5)), ((9.5, 16.5), (15.5, 16.5)))) for p in flake(x, y, i)]


for _what, _say, _fall in (("Hail{}", "hail", hail), ("RainShowers{}", "showers", showers), ("SnowShower{}", "a snow shower", snowing)):
    for _when, _light in (("Day", lambda n: sun(*S(n, ((5.5, 5.5), 2, 4, 4, (4, 5, 6)), ((6.5, 6.5), 2, 4, 5, (4, 5, 6))))), ("Night", lambda n: [crescent(*S(n, (5, 5, 3.5), (6, 6, 4.5)))])):
        @glyph("Weather" + _what.format(_when), f"{_say} by {_when.lower()}", styles=RFA, offcentre=True)
        def _(n, fall=_fall, light=_light):
            front = cloud(*S(n, (4.5, 14.5, 10.5, 2, (9.5, 7, 2.5)), (6.5, 18.5, 13.5, 2.5, (12.5, 9.5, 3.5))), name="cut round")
            back = light(n)
            for p in back:
                p.acc = False
            return [*cut_back(back, [front], tidy=True), *fall(n)]


@glyph("WeatherHumidity", "how damp the air is", styles=RFA)
def humidity(n):
    m, r, y = n / 2, S(n, 4.5, 6), S(n, 10, 12.5)
    k = r * 0.8
    drop = Path().M(m, 1.5).L(m + k, y - r * 0.6).A(r, m - k, y - r * 0.6, large=1, sweep=1)
    return [shape("drop", drop), *[wire(f"level{i}", (m - S(n, 1.5, 2.5), v), (m + S(n, 1.5, 2.5), v), inner=True, acc=True) for i, v in enumerate(S(n, (8.5, 10.5), (11.5, 13.5)))]]


# ---------------------------------------------------------------- animals
@glyph("AnimalCat", "a cat", styles=RFA)
def cat(n):
    a, t, y, r = S(n, (1.5, 2.5, 6.5, 5), (1.5, 2.5, 8.5, 6))
    e, b, k = n - a, n - 1.5, S(n, 3, 4)
    d = Path().M(a, t).L(a + k, t + k).H(e - k).L(e, t).V(b - r).A(r, e - r, b).H(a + r).A(r, a, b - r)
    return [shape("head", d), *[sq((x, y + 0.5, x + 2, y + 2.5), f"eye{x}", acc=True) for x in S(n, (4, 10), (5, 13))]]


@glyph("AnimalPawPrint", "the print of a paw", styles=RF)
def paw(n):
    m = n / 2
    toes = S(n, ((2.5, 6.5), (5.5, 2.5), (10.5, 2.5), (13.5, 6.5)), ((3, 8), (7, 3), (13, 3), (17, 8)))
    y, w, h = S(n, (14.5, 4, 5), (18.5, 5, 7))
    pad = Path().M(m, y - h - 1).C(m + w * 0.6, y - h - 1, m + w, y - h * 0.5, m + w, y - 1.5).C(m + w, y, m + w * 0.5, y, m, y - 0.5).C(m - w * 0.5, y, m - w, y, m - w, y - 1.5).C(m - w, y - h * 0.5, m - w * 0.6, y - h - 1, m, y - h - 1)
    return [shape("pad", pad), *[ball(x, yy, S(n, 1.5, 2), f"toe{i}") for i, (x, yy) in enumerate(toes)]]


# ---------------------------------------------------------------- food
@glyph("FoodPizza", "a slice of pizza", styles=RFA)
def pizza(n):
    m, a, y = n / 2, 1.5, S(n, 4.5, 5.5)
    e = n - 1.5
    d = Path().M(a, y).C(m - S(n, 3, 4), 1.2, m + S(n, 3, 4), 1.2, e, y).L(m, e)
    return [shape("slice", d), *[sq((x, yy, x + 2, yy + 2), f"top{x}{yy}", acc=True) for x, yy in S(n, ((5, 5), (9, 5), (7, 8)), ((6, 6), (12, 6), (9, 11)))]]


@glyph("FoodApple", "an apple", styles=RFA, offcentre=True)
def apple(n):
    m, t, e, w = n / 2, S(n, 6.5, 7.5), n - 1.5, S(n, 5.5, 7)
    d = Path().M(m, t).C(m + 2, t - 1.6, m + w, t - 1.6, m + w, t + S(n, 3.5, 4.5)).C(m + w, e - 2, m + w * 0.5, e + 1.2, m, e - 0.8).C(m - w * 0.5, e + 1.2, m - w, e - 2, m - w, t + S(n, 3.5, 4.5)).C(m - w, t - 1.6, m - 2, t - 1.6, m, t)
    return [shape("apple", d), wire("stem", (m - 0.5, S(n, 3.5, 4.5)), (m + S(n, 1.5, 2.5), 1.5), acc=True)]


@glyph("Cookies", "a biscuit with a bite taken", styles=RFA, offcentre=True)
def cookie(n):
    c, r = n / 2, n / 2 - 1.5
    q = S(n, 3.5, 4.5)
    d = Path().M(c, 1.5).A(r, n - 1.5, c, large=1, sweep=0).A(q, c + S(n, 2.5, 3.5), c - S(n, 2.5, 3.5), sweep=1).A(q, c, 1.5, sweep=1)
    return [shape("biscuit", d), *[sq((x, y, x + 2, y + 2), f"chip{x}{y}", acc=True) for x, y in S(n, ((4, 6), (6, 10), (10, 9)), ((5, 7), (7, 13), (12, 12)))]]


@glyph("BowlChopsticks", "a bowl and chopsticks", styles=RFA, offcentre=True, mirror=True)
def noodles(n):
    m, y, e = n / 2, S(n, 7.5, 9.5), n - 1.5
    r = m - 1.5
    b = S(n, 13.5, 16.5)
    d = Path().M(1.5, y).H(e).C(e, y + (b - y) * 0.6, m + r * 0.6, b, m + r * 0.4, b).H(m - r * 0.4).C(m - r * 0.6, b, 1.5, y + (b - y) * 0.6, 1.5, y)
    return [shape("bowl", d), wire("stick0", (n / 2 - 2.5, y - 2), (n / 2 + y - 6, 1.5), acc=True), wire("stick1", (n / 2 + 1.5, y - 2), (n / 2 + y - 2, 1.5), acc=True)]


# ---------------------------------------------------------------- sport
@glyph("SportAmericanFootball", "an American football", styles=RFA)
def egg(n):
    a, e, k = S(n, (2, 14, 2.5), (2, 18, 3.5))
    d = Path().M(a, e).C(a - S(n, 1.5, 2), a + k, a + k, a - S(n, 1.5, 2), e, a).C(e + S(n, 1.5, 2), e - k, e - k, e + S(n, 1.5, 2), a, e)
    u, v = S(n, (5.5, 10.5), (6.5, 13.5))
    seam = wire("lace", (u, v), (v, u), inner=True, acc=True, join=("stitch0", "stitch1"))
    return [shape("ball", d), seam, *[wire(f"stitch{i}", (x - 1, n - x - 1), (x + 1, n - x + 1), inner=True, acc=True, join=("lace",)) for i, x in enumerate(S(n, (6.5, 9.5), (8.5, 11.5)))]]


@glyph("SportCricketBall", "a cricket ball", styles=RFA)
def cricket(n):
    """The seam is two arcs about the lower left, each ending well inside the ball."""
    c, r = n / 2, n / 2 - 1.5
    out, q = [ring(c, c, r, "ball")], 1.5
    for i, k in enumerate(S(n, (7.5, 10), (9.5, 12.5))):
        far = math.hypot(c - q, c - q)
        turn = math.acos((k * k + far * far - (r - 2.5) ** 2) / (2 * k * far))
        ends = [(q + k * math.cos(a), n - q + k * math.sin(a)) for a in (-math.pi / 4 - turn, -math.pi / 4 + turn)]
        out.append(arc(f"seam{i}", *ends[0], k, *ends[1], inner=True, acc=True))
    return out


@glyph("SportCricketBat", "a cricket bat", styles=RFA, mirror=True, offcentre=True)
def bat(n):
    a, w = S(n, (1.5, 3), (1.5, 4))
    q = S(n, 10.5, 13.5)
    d = Path().M(a, n - a - w).L(q - w, n - q).L(q, n - q + w).L(a + w, n - a)
    return [shape("blade", d), wire("handle", (S(n, 10.5, 13.5), S(n, 5.5, 6.5)), (n - 1.5, 1.5), acc=True)]


# ---------------------------------------------------------------- tools and things
@glyph("Rocket", "a rocket", styles=RFA, mirror=True, offcentre=True)
def rocket(n):
    m = n / 2
    a, b, y, w = S(n, (1.5, 10.5, 6, 2.5), (1.5, 13.5, 8, 3.5))
    d = Path().M(m, a).C(m + w * 0.9, a + 2, m + w, y - 2, m + w, y).V(b).H(m - w).V(y).C(m - w, y - 2, m - w * 0.9, a + 2, m, a)
    return [shape("body", d, join=("fin0", "fin1")), sq((m - 1, S(n, 5, 6), m + 1, S(n, 7, 8)), "window"),
            *[wire(f"fin{i}", (m + s * w, b - 3), (m + s * (w + 3), b), (m + s * (w + 3), b + 1), join=("body",)) for i, s in enumerate((-1, 1))],
            sq((m - 1, b + 2.5, m + 1, n - 1), "flame", inner=False, acc=True)]


@glyph("Gavel", "a judge's hammer", styles=RFA, mirror=True)
def gavel(n):
    """The hammer is lifted, one end over the block."""
    head, grip, block = S(n, ([(8.5, 1.5), (14.5, 7.5), (11.5, 10.5), (5.5, 4.5)], (8.5, 7.5), 9.5), ([(11.5, 1.5), (18.5, 8.5), (14.5, 12.5), (7.5, 5.5)], (10.5, 9.5), 11.5))
    e = n - 1.5
    return [Part(poly(head, closed=True), name="hammer", fill=True, closed=True, join=("handle",)), wire("handle", grip, (1.5, e), join=("hammer",)), wire("block", (block, e), (e, e), acc=True)]


@glyph("Syringe", "a syringe", styles=RFA, mirror=True)
def syringe(n):
    barrel, needle, flange, rod, push = S(n, (
        [(3.5, 9.5), (7.5, 5.5), (10.5, 8.5), (6.5, 12.5)], ((1.5, 14.5), (4.5, 11.5)), ((6.5, 4.5), (11.5, 9.5)), ((9.5, 6.5), (12.5, 3.5)), ((10.5, 1.5), (14.5, 5.5))), (
        [(4.5, 11.5), (9.5, 6.5), (13.5, 10.5), (8.5, 15.5)], ((1.5, 18.5), (6.5, 13.5)), ((8.5, 5.5), (14.5, 11.5)), ((11.5, 8.5), (16.5, 3.5)), ((14.5, 1.5), (18.5, 5.5))))
    return [Part(poly(barrel, closed=True), name="barrel", fill=True, closed=True, join=("needle", "flange", "rod")), wire("needle", *needle, acc=True, join=("barrel",)), wire("flange", *flange, join=("barrel", "rod")),
            wire("rod", *rod, join=("barrel", "flange", "push")), wire("push", *push, join=("rod",))]


@glyph("Showerhead", "a shower", styles=RFA, offcentre=True)
def shower(n):
    m, y, w = n / 2, S(n, 7.5, 9.5), S(n, 5.5, 7.5)
    k = 0.45 * w
    d = Path().M(m - w, y).C(m - w, y - 0.55 * (y - 1.5), m - w + k, 1.5, m, 1.5).C(m + w - k, 1.5, m + w, y - 0.55 * (y - 1.5), m + w, y)
    drops = S(n, ((4, 10), (7, 10), (10, 10), (4, 13), (7, 13), (10, 13)), ((4, 13), (9, 13), (14, 13), (4, 17), (9, 17), (14, 17)))
    return [shape("head", d), *[sq((x, yy, x + 2, yy + 2), f"drop{i}", inner=False, acc=True) for i, (x, yy) in enumerate(drops)]]


@glyph("Toilet", "a toilet", styles=RFA, offcentre=True, mirror=True)
def toilet(n):
    a, b, y, z, e = S(n, (2.5, 6.5, 7.5, 11.5, 13.5), (3.5, 7.5, 9.5, 14.5, 16.5))
    g = n - 1.5
    bowl = Path().M(a, y).H(e).C(e, y + 3, e - 2, z, e - 4, z).V(g).H(a + 2).V(z).C(a + 1, z - 1, a, y + 2, a, y)
    return [bx((a, 1.5, b, y), "tank", 0.5, join=("bowl",)), shape("bowl", bowl, join=("tank",)), wire("seat", (b + 2, y - 2), (e, y - 2), acc=True)]


@glyph("SprayCan", "a spray can", styles=RFA, offcentre=True, mirror=True)
def spray(n):
    a, b, y = S(n, (5.5, 12.5, 7.5), (7.5, 15.5, 8.5))
    e = n - 1.5
    m = (a + b) / 2
    d = Path().M(a, e - 1).V(y).C(a, y - 2, m - 1.5, y - 1.5, m - 1.5, y - 3).H(m + 1.5).C(m + 1.5, y - 1.5, b, y - 2, b, y).V(e - 1).A(1, b - 1, e).H(a + 1).A(1, a, e - 1)
    return [shape("can", d), sq((m - S(n, 1, 1.5), 1, m + S(n, 1, 1.5), S(n, 3, 4)), "cap", inner=False), *[sq((x, yy, x + 1, yy + 1), f"mist{x}{yy}", inner=False, acc=True) for x, yy in S(n, ((5, 2), (3, 1), (3, 3), (1, 2), (1, 4)), ((7, 2), (5, 1), (5, 3), (3, 2), (3, 4), (1, 1), (1, 5)))]]


@glyph("SpatulaSpoon", "a spatula and a spoon", styles=RF)
def cook(n):
    e = n - 1.5
    w, x, y = S(n, (4, 1.5, 6.5), (4, 2.5, 8.5))
    m0, m1 = x + w / 2, n - x - w / 2
    return [bx((x, 1.5, x + w, y), "blade", 0.5, join=("grip0",)), sq((m0 - 0.5, y + 0.5, m0 + 0.5, n - 1), "grip0", inner=False, join=("blade",)),
            bx((n - x - w, 1.5, n - x, y), "bowl", w / 2, join=("grip1",)), sq((m1 - 0.5, y + 0.5, m1 + 0.5, n - 1), "grip1", inner=False, join=("bowl",))]


@glyph("Wand", "a magic wand", styles=RFA, mirror=True, offcentre=True)
def wand(n):
    a, b = S(n, (1.5, 9.5), (1.5, 11.5))
    x, y, k = S(n, (11.5, 4.5, 3), (14.5, 5.5, 4))
    star = Path().M(x, y - k).L(x + 1, y - 1).L(x + k, y).L(x + 1, y + 1).L(x, y + k).L(x - 1, y + 1).L(x - k, y).L(x - 1, y - 1)
    return [wire("stick", (a, n - a), (S(n, 7.5, 9.5), n - S(n, 7.5, 9.5))), shape("star", star, acc=True)]


@glyph("Dust", "dust", styles=RA, offcentre=True)
def dust(n):
    at = S(n, ((2, 3, 1), (7, 1, 2), (12, 4, 1), (4, 7, 2), (10, 8, 2), (1, 11, 1), (7, 12, 2), (13, 13, 1), (14, 1, 1)), ((2, 5, 1), (8, 2, 2), (15, 6, 1), (5, 9, 2), (12, 11, 2), (1, 15, 1), (8, 16, 2), (16, 17, 1), (18, 2, 1)))
    return [sq((x, y, x + k, y + k), f"d{i}", inner=False, acc=k == 1) for i, (x, y, k) in enumerate(at)]


@glyph("Gas", "gas", styles=RA, offcentre=True)
def gas(n):
    """Three wisps that rise."""
    w, out = S(n, 3.25, 4.25), []
    for i, x in enumerate(S(n, (3.5, 7.5, 11.5), (5.5, 10.5, 15.5))):
        out.append(Part(Path().M(x, 1.5).C(x - 2, 1.5 + w * 0.5, x - 2, 1.5 + w, x, 1.5 + w * 1.5).C(x + 2, 1.5 + w * 2.2, x + 2, 1.5 + w * 3.2, x, n - 1.5).s(), name=f"wisp{i}", acc=i == 1))
    return out


# ---------------------------------------------------------------- shapes
@glyph("SquareDovetailJoint", "two pieces that hold each other", styles=RA)
def dovetail(n):
    e, m, a, b, c, d = S(n, (14.5, 7.5, 5.5, 10.5, 4.5, 11.5), (18.5, 9.5, 6.5, 13.5, 5.5, 14.5))
    k = S(n, 2, 3)
    return [bx((1.5, 1.5, e, e), "frame", 1.0, fill=False, join=("joint",)), wire("joint", (1.5, S(n, 9.5, 12.5)), (a, S(n, 9.5, 12.5)), (c, S(n, 5.5, 6.5)), (d, S(n, 5.5, 6.5)), (b, S(n, 9.5, 12.5)), (e, S(n, 9.5, 12.5)), acc=True, join=("frame",))]


@glyph("ShapeOrganic", "a free shape", styles=RF)
def blob(n):
    f = n / 20
    d = Path().M(6 * f, 2.2 * f).C(10 * f, 0.8 * f, 12 * f, 3.6 * f, 14.6 * f, 4.4 * f).C(19 * f, 6 * f, 19.4 * f, 11 * f, 17 * f, 14.4 * f).C(14.6 * f, 18.4 * f, 9 * f, 19.4 * f, 5.4 * f, 17 * f).C(1.6 * f, 14.6 * f, 3.4 * f, 11.6 * f, 2.2 * f, 8.4 * f).C(1.2 * f, 5.4 * f, 3 * f, 3 * f, 6 * f, 2.2 * f)
    return [shape("blob", d)]


@glyph("TicketDiagonal", "a ticket", styles=RFA)
def ticket(n):
    """A stub is torn off along the marks, and each edge has a notch there."""
    q = math.sqrt(2)
    p, tear = S(n, (((1.5, 9.5), (6.5, 4.5), (8.5, 2.5), (9.5, 1.5), (14.5, 6.5), (13.5, 7.5), (11.5, 9.5), (6.5, 14.5)), ((9.5, 5.5), (10.5, 6.5))),
                (((1.5, 11.5), (7.5, 5.5), (9.5, 3.5), (11.5, 1.5), (18.5, 8.5), (16.5, 10.5), (14.5, 12.5), (8.5, 18.5)), ((10.5, 6.5), (12.5, 8.5))))
    d = Path().M(*p[0]).L(*p[1]).A(q, *p[2], sweep=0).L(*p[3]).L(*p[4]).L(*p[5]).A(q, *p[6], sweep=0).L(*p[7])
    return [shape("ticket", d), wire("tear", *tear, inner=True, acc=True)]


@glyph("TagMultiple", "tags", styles=RFA, mirror=True, offcentre=True)
def tags(n):
    e, k = S(n, (11.5, 5), (14.5, 6))
    a = 1.5
    front = [(a, 1.5), (S(n, 6.5, 8.5), 1.5), (S(n, 12.5, 15.5), S(n, 7.5, 8.5)), (S(n, 7.5, 8.5), S(n, 12.5, 15.5)), (a, S(n, 6.5, 8.5))]
    return [Part(poly(front, closed=True, r=0.5), name="tag", fill=True, closed=True), sq((4, 4, 6, 6), "hole"), wire("back", (S(n, 14.5, 18.5), S(n, 8.5, 9.5)), (S(n, 8.5, 9.5), S(n, 14.5, 18.5)), acc=True)]


@glyph("VideoSecurity", "a camera that watches", styles=RFA, offcentre=True, mirror=True)
def watch(n):
    e = n - 1.5
    y, z, a, b, foot = S(n, (4.5, 9.5, 4.5, 9.5, 12.5), (4.5, 10.5, 5.5, 12.5, 14.5))
    m = S(n, 7.5, 9.5)
    return [wire("wall", (1.5, y - 2), (1.5, foot + S(n, 1, 2))), bx((a, y, b, z), "case", 0.5, join=("arm",)), Part(poly([(b + 2, y + 1.5), (e, y), (e, z), (b + 2, z - 1.5)], closed=True, r=0.5), name="lens", fill=True, closed=True, acc=True), wire("arm", (1.5, foot), (m, foot), (m, z), join=("wall", "case"))]


@glyph("CollectionsEmpty", "a collection with nothing in it", styles=RFA, offcentre=True)
def empty(n):
    e, a = n - 1.5, S(n, 4.5, 5.5)
    return [bx((a, a, e, e), "front", 1.0), Part(poly([(1.5, S(n, 11.5, 14.5)), (1.5, 1.5), (S(n, 11.5, 14.5), 1.5)], r=1.0), name="back", acc=True)]


@glyph("LeafThree", "three leaves", styles=RFA, offcentre=True)
def three(n):
    m, e = n / 2, n - 1.5
    k = S(n, 5, 6)
    top = Path().M(m, 1.5).C(m + 3, 3.5, m + 3, 6, m, S(n, 7.5, 9.5)).C(m - 3, 6, m - 3, 3.5, m, 1.5)
    y = S(n, 7.5, 9.5)
    left = Path().M(1.5, y).H(S(n, 3.5, 4.5)).A(S(n, 3, 4), S(n, 6.5, 8.5), S(n, 10.5, 13.5)).V(S(n, 12.5, 15.5)).H(S(n, 4.5, 5.5)).A(S(n, 3, 4), 1.5, S(n, 9.5, 11.5))
    x = lambda v: n - v     # noqa: E731
    right = Path().M(x(1.5), y).H(x(S(n, 3.5, 4.5))).A(S(n, 3, 4), x(S(n, 6.5, 8.5)), S(n, 10.5, 13.5), sweep=0).V(S(n, 12.5, 15.5)).H(x(S(n, 4.5, 5.5))).A(S(n, 3, 4), x(1.5), S(n, 9.5, 11.5), sweep=0)
    return [shape("top", top, acc=True), shape("left", left), shape("right", right)]


@glyph("BuildingHome", "a tall building and a house", styles=RFA, offcentre=True, mirror=True)
def town(n):
    e = n - 1.5
    b, x, y = S(n, (6.5, 8.5, 9.5), (9.5, 11.5, 11.5))
    m = (x + e) / 2
    house = Path().M(x, y).L(m, y - (m - x)).L(e, y).V(e - 1).A(1, e - 1, e).H(x + 1).A(1, x, e - 1)
    return [bx((1.5, 1.5, b, e), "tower", 1.0), shape("house", house, acc=True), *[sq((u, v, u + 2, v + 2), f"w{u}{v}") for u in S(n, (3,), (3, 6)) for v in S(n, (4, 7, 10), (5, 9, 13))]]


@glyph("BuildingYurt", "a round tent", styles=RFA)
def yurt(n):
    m, y, e = n / 2, S(n, 6.5, 8.5), n - S(n, 1.5, 2.5)
    a = 1.5
    d = Path().M(a, y).C(a + S(n, 1, 0.5), y - S(n, 3, 4.5), m - S(n, 3, 4.5), 2.5, m, 2.5).C(m + S(n, 3, 4.5), 2.5, n - a - S(n, 1, 0.5), y - S(n, 3, 4.5), n - a, y).V(e - 1).A(1, n - a - 1, e).H(a + 1).A(1, a, e - 1)
    return [shape("tent", d), wire("eaves", (a, y), (n - a, y), inner=True, join=("tent",), knock_d=poly([(a + 1, y), (n - a - 1, y)])), sq((m - 1, y + 2.5, m + 1, e + 0.5), "door", acc=True, join=("tent",))]


@glyph("Drafts", "drafts", styles=RFA, offcentre=True, mirror=True)
def drafts(n):
    e = n - 1.5
    ys = S(n, (3.5, 6.5, 9.5), (4.5, 8.5, 12.5))
    pen = [(S(n, 6.5, 8.5), e), (S(n, 6.5, 8.5), e - 2), (e - 2, S(n, 6.5, 8.5)), (e, S(n, 8.5, 10.5)), (S(n, 8.5, 10.5), e)]
    return [*[wire(f"l{i}", (1.5, y), (x, y)) for i, (y, x) in enumerate(zip(ys, S(n, (10.5, 7.5, 4.5), (13.5, 9.5, 5.5))))], Part(poly(pen, closed=True), name="pen", fill=True, closed=True, acc=True)]


@glyph("BubbleMultiple", "bubbles", styles=RFA, offcentre=True)
def bubbles(n):
    return [ring(x, y, r, f"bubble{i}", acc=i == 2) for i, (x, y, r) in enumerate(S(n, ((5, 5, 3.5), (11.5, 10.5, 3), (4.5, 12.5, 2)), ((6, 6, 4.5), (14.5, 13.5, 4), (5.5, 15.5, 3))))]


@glyph("Blur", "blur", styles=RA)
def blur(n):
    """Points that grow smaller from the middle outwards."""
    at, few = S(n, ((4, 7, 10), (5, 10)), ((3, 6, 9, 12, 15), (6, 9, 10, 13)))
    dots = [(x, y) for x in at for y in at if n == 16 or (x, y) not in ((3, 3), (3, 15), (15, 3), (15, 15))]
    edge = [p for q in few for p in ((1, q), (n - 2, q), (q, 1), (q, n - 2))]
    return [*[sq((x, y, x + 2, y + 2), f"d{x}{y}", inner=False, acc=True) for x, y in dots], *[sq((x, y, x + 1, y + 1), f"e{x}{y}", inner=False) for x, y in edge]]


@glyph("VehicleBicycle", "a bicycle", styles=RFA, offcentre=True, mirror=True)
def bicycle(n):
    r, a, b, y = S(n, (2.5, 4, 12, 11), (3.5, 5, 15, 13))
    return [ring(a, y, r, "back", join=("frame",)), ring(b, y, r, "front", join=("fork",)),
            wire("frame", *S(n, ((4.5, 8.5), (6.5, 5.5), (10.5, 5.5)), ((5.5, 9.5), (8.5, 6.5), (13.5, 6.5))), acc=True, join=("back", "fork")), wire("fork", *S(n, ((9.5, 2.5), (10.5, 2.5), (12.5, 8.5)), ((11.5, 3.5), (12.5, 3.5), (15.5, 9.5))), acc=True, join=("front", "frame")),
            wire("saddle", (S(n, 5.5, 7.5), S(n, 3.5, 4.5)), (S(n, 7.5, 9.5), S(n, 3.5, 4.5)))]


@glyph("CalendarMonth", "a month", styles=RFA)
def month(n):
    e, y = n - 1.5, S(n, 5.5, 6.5)
    return [bx((1.5, 1.5, e, e), "page", 1.0, join=("rule",)), wire("rule", (1.5, y), (e, y), inner=True, join=("page",), knock_d=poly([(2.5, y), (e - 1, y)])),
            *[sq((x, z, x + 2, z + 2), f"day{x}{z}", acc=True) for x in S(n, (4, 7, 10), (5, 9, 13)) for z in S(n, (7, 11), (9, 13))]]


@glyph("RealEstate", "a sign for a house", styles=RFA, offcentre=True, mirror=True)
def sign(n):
    e = n - 1.5
    a, y, z = S(n, (5.5, 5.5, 10.5), (7.5, 6.5, 13.5))
    m = (a + e) / 2
    return [wire("post", (2.5, 1.5), (2.5, e), join=("arm",)), wire("arm", (2.5, 3.5), (e, 3.5), join=("post",)), bx((a, y, e, z), "board", 0.5, acc=True), sq((m - 1, (y + z) / 2 - 1, m + 1, (y + z) / 2 + 1), "mark")]


@glyph("WeatherBlowingSnow", "blowing snow", styles=RA, offcentre=True, mirror=True)
def blizzard(n):
    return [gust(*g, name=f"wind{i}") for i, g in enumerate(S(n, ((1.5, 10.5, 5.5, 2, True), (1.5, 8.5, 7.5, 2, False)), ((1.5, 14.5, 6.5, 2.5, True), (1.5, 9.5, 9.5, 2.5, False))))] + [p for i, (x, y) in enumerate(S(n, ((3.5, 11.5), (13.5, 11.5)), ((4.5, 15.5), (17.5, 15.5)))) for p in flake(x, y, i)]


@glyph("WeatherDuststorm", "a dust storm", styles=RA, offcentre=True, mirror=True)
def duststorm(n):
    dots = S(n, ((2, 11), (5, 13), (12, 10), (13, 13)), ((3, 14), (7, 17), (15, 12), (17, 16)))
    return [gust(*g, name=f"wind{i}") for i, g in enumerate(S(n, ((1.5, 10.5, 5.5, 2, True), (1.5, 8.5, 7.5, 2, False)), ((1.5, 14.5, 6.5, 2.5, True), (1.5, 9.5, 9.5, 2.5, False))))] + [sq((x, y, x + 2, y + 2), f"dust{x}", inner=False, acc=True) for x, y in dots]


# ---------------------------------------------------------------- rings and squares with something in them
@glyph("CircleHighlight", "a ring with light on it", styles=RFA)
def lit(n):
    c, r, q = n / 2, n / 2 - 1.5, S(n, 3.5, 5)
    return [ring(c, c, r, "ring"), arc("light", c - q, c, q, c, c - q, inner=True, acc=True)]


@glyph("SoundSource", "where a sound comes from", styles=RFA)
def source(n):
    c = n / 2
    out = [ring(c, c, S(n, 1.5, 2.5), "source", acc=True)]
    for i, r in enumerate(S(n, (4.5, 6.5), (6, 8.5))):
        k = r * math.sqrt(0.5)
        out += [arc(f"left{i}", c - k, c + k, r, c - k, c - k), arc(f"right{i}", c + k, c - k, r, c + k, c + k)]
    return out


def target(n, x0, y0, x1, y1):
    """A frame with a stroke through the middle of each side, and the place itself."""
    c, m, k = (x0 + x1) / 2, (y0 + y1) / 2, 2
    return [bx((x0, y0, x1, y1), "frame", 1.0, join=("t0", "t1", "t2", "t3")), *[sq(b, f"t{i}", inner=False, join=("frame",)) for i, b in enumerate((
        (c - 0.5, y0 - k - 0.5, c + 0.5, y0), (c - 0.5, y1, c + 0.5, y1 + k + 0.5), (x0 - k - 0.5, m - 0.5, x0, m + 0.5), (x1, m - 0.5, x1 + k + 0.5, m + 0.5)))], sq((c - 1.5, m - 1.5, c + 1.5, m + 1.5), "place", acc=True)]


glyph("LocationTargetSquare", "a place in the sights, in a square", styles=RFA, offcentre=True)(lambda n: target(n, *S(n, (3.5, 3.5, 11.5, 11.5), (3.5, 3.5, 15.5, 15.5))))
glyph("RectanglePortraitLocationTarget", "a place in the sights, in an upright page", styles=RFA, offcentre=True)(lambda n: target(n, *S(n, (4.5, 3.5, 10.5, 11.5), (4.5, 3.5, 14.5, 15.5))))


@glyph("LightbulbFilament", "a light bulb and its wire", styles=RFA)
def filament(n):
    parts = [p for p in raw("Lightbulb", n)]
    a, y, z = S(n, (6.5, 5.5, 8.5), (7.5, 6.5, 10.5))
    for p in parts:
        p.acc = False
    return [*parts, wire("wire", (a, z), (a, y), (n - a, y), (n - a, z), inner=True, acc=True)]


@glyph("TextAsterisk", "text with a star that points to a note", styles=RA, offcentre=True, mirror=True)
def asterisk(n):
    x, y, k = S(n, (11.5, 5.5, 3), (15.5, 6.5, 3))
    ys, e = S(n, (4.5, 8.5, 12.5), (6.5, 11.5, 16.5)), n - 1.5
    return [wire("stem", (x, y - k), (x, y + k), acc=True, join=("rise", "fall")), wire("rise", (x - 2, y + 2), (x + 2, y - 2), acc=True, join=("stem", "fall")), wire("fall", (x - 2, y - 2), (x + 2, y + 2), acc=True, join=("stem", "rise")),
            *[wire(f"line{i}", (1.5, v), (w, v)) for i, (v, w) in enumerate(zip(ys, (x - 4, x - 4, e)))]]


@glyph("TextParagraphDirection", "the way a paragraph is read", styles=RA, offcentre=True, mirror=True)
def reading(n):
    e = n - 1.5
    ys, z = S(n, ((1.5, 4.5, 7.5), 12.5), ((2.5, 6.5, 10.5), 15.5))
    return [*[wire(f"line{i}", (1.5, y), (w, y)) for i, (y, w) in enumerate(zip(ys, (e, e, S(n, 9.5, 12.5))))], *arrow([(1.5, z), (e, z)], S(n, 2, 3), acc=True)]
