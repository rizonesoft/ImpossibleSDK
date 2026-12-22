"""The second part of the set: weather, faces, food and drink, sport, the kitchen and other things in a house."""
import math
from core import Part, Path, arc, circle, poly, rrect
from cutback import cut_back
from glyphs2 import S, bx, il, iv, px, sq
from more import GROUNDS, glyph, joined, marks
from more_shapes import dot

R, RA, RF, RFA = ("regular",), ("regular", "accent"), ("regular", "filled"), ("regular", "filled", "accent")


def ln(pts, name, *join, r=0.0, **kw):
    return Part(poly(pts, r=r), name=name, join=join, **kw)


def meet(a, b, high=True):
    """Where two circles (x, y, r) cross: the higher or the lower of the two points."""
    (x0, y0, r0), (x1, y1, r1) = a, b
    d = math.hypot(x1 - x0, y1 - y0)
    q = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h = math.sqrt(r0 * r0 - q * q)
    mx, my, ux, uy = x0 + q * (x1 - x0) / d, y0 + q * (y1 - y0) / d, (x1 - x0) / d, (y1 - y0) / d
    return sorted(((mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)), key=lambda p: p[1])[0 if high else 1]


# ---------------------------------------------------------------- batch 14: weather
def cloud(x0, x1, b, r, top, name="cloud"):
    """A cloud: a round end at each side on a flat foot, and a larger round top."""
    left, right = (x0 + r, b - r, r), (x1 - r, b - r, r)
    p, q = meet(left, top), meet(right, top)
    return Part(Path().M(x0 + r, b).A(r, *p).A(top[2], *q).A(r, x1 - r, b).Z().s(), name=name, fill=True, closed=True)


def sky(n):
    return cloud(*S(n, (1.5, 14.5, 9.5, 2.5, (8, 5.5, 4)), (1.5, 18.5, 12.5, 3, (10, 6.5, 5))))


def flake(x, y, i):
    return [Part(Path().M(x - 1, y).H(x + 1).s(), name=f"across{i}", acc=True, join=(f"down{i}",)), Part(Path().M(x, y - 1).V(y + 1).s(), name=f"down{i}", acc=True, join=(f"across{i}",))]


def streak(x, y, k, i):
    return ln([(x, y), (x - k, y + k)], f"rain{i}", acc=True)


for _name, _say, _draw in (
        ("Rain", "rain", lambda n: [streak(x, S(n, 11.5, 14.5), S(n, 2, 3), i) for i, x in enumerate(S(n, (5.5, 8.5, 11.5), (7.5, 11.5, 15.5)))]),
        ("Drizzle", "light rain", lambda n: [sq((x, y, x + 1, y + 2), f"d{i}", inner=False, acc=True) for i, (x, y) in enumerate(S(n, ((4, 11), (7, 12), (10, 11)), ((4, 14), (7, 16), (11, 14), (14, 16))))]),
        ("Snow", "snow", lambda n: [p for i, (x, y) in enumerate(S(n, ((4.5, 12.5), (10.5, 12.5)), ((4.5, 15.5), (9.5, 16.5), (14.5, 15.5)))) for p in flake(x, y, i)]),
        ("RainSnow", "rain and snow", lambda n: [streak(*S(n, (6.5, 11.5, 2), (7.5, 14.5, 3)), 0), *flake(*S(n, (10.5, 12.5), (13.5, 16.5)), 0)]),
        ("Fog", "fog", lambda n: [ln([(a, y), (b, y)], f"f{i}", acc=True) for i, (a, b, y) in enumerate(S(n, ((1.5, 14.5, 11.5), (3.5, 12.5, 13.5)), ((1.5, 18.5, 14.5), (4.5, 15.5, 17.5))))])):
    glyph("Weather" + _name, _say, styles=RFA, offcentre=True)(lambda n, d=_draw: [sky(n), *d(n)])


@glyph("WeatherThunderstorm", "a thunderstorm", styles=RFA, offcentre=True)
def _(n):
    return cut_back([sky(n)], [ln(S(n, [(8.5, 7.5), (5.5, 10.5), (9.5, 10.5), (6.5, 13.5)], [(10.5, 9.5), (6.5, 13.5), (12.5, 13.5), (8.5, 17.5)]), "cut round", acc=True)], tidy=True)


@glyph("WeatherCloudy", "clouds", styles=RF, offcentre=True)
def _(n):
    front = cloud(*S(n, (1.5, 11.5, 13.5, 2.5, (6.5, 9.5, 3)), (1.5, 14.5, 17.5, 3, (8, 12.5, 4))), name="cut round")
    x, y, r, x1, b, q = S(n, (9.5, 5.5, 3, 14.5, 9.5, 2.5), (12, 7.5, 4, 18.5, 12.5, 3))
    p = meet((x1 - q, b - q, q), (x, y, r))              # the far cloud shows no round end at its left, where the near one stands
    back = Part(Path().M(x - r, y).A(r, *p).A(q, x1 - q, b).H(x - r).Z().s(), name="back", fill=True, closed=True)
    return cut_back([back], [front], tidy=True)


def sun(c, r, near, far, only=range(8)):
    """A sun by its middle: c on a pixel, so that its rays stand on whole pixels. near, far: where a ray starts and ends."""
    out = [Part(circle(*c, r), name="sun", fill=True, closed=True)]
    for i in only:
        a = i * math.pi / 4
        ux, uy = round(math.cos(a) * 1.2), round(math.sin(a) * 1.2)
        p, q = (near, far) if 0 in (ux, uy) else near_diagonal(near, far)
        ends = [(c[0] + ux * p, c[1] + uy * p), (c[0] + ux * q, c[1] + uy * q)]
        out.append(ln(ends, f"ray{i}", acc=True) if p != q else px(*ends[0], name=f"ray{i}", acc=True))         # one pixel is all there is room for
    return out


def near_diagonal(near, far):
    return math.ceil(near * 0.75), round(far * 0.75)


@glyph("WeatherPartlyCloudyDay", "sun and clouds", styles=RFA, offcentre=True)
def _(n):
    front = cloud(*S(n, (4.5, 14.5, 14.5, 2.5, (9.5, 10.5, 3)), (5.5, 18.5, 18.5, 3, (12, 13.5, 4))), name="cut round")
    back = sun(*S(n, ((5.5, 5.5), 2, 4, 4, (4, 5, 6)), ((7.5, 7.5), 3, 5, 6, (4, 5, 6))))
    return cut_back(back, [front], tidy=True)


@glyph("WeatherSunnyHigh", "the sun high in the sky", styles=RFA, offcentre=True)
def _(n):
    c, r, a, b, y = S(n, ((7.5, 6.5), 2, 4, 5, 14.5), ((9.5, 8.5), 3, 5, 7, 18.5))
    return [*sun(c, r, a, b), ln([(1.5, y), (S(n, 13.5, 17.5), y)], "ground")]


@glyph("WeatherSunnyLow", "the sun low in the sky", styles=RFA, offcentre=True)
def _(n):
    (x, y), r, a, b = S(n, ((7.5, 10.5), 3, 5, 7), ((9.5, 13.5), 4, 6, 9))
    rays = [p for p in sun((x, y), r, a, b, (5, 6, 7))[1:]]
    return [Part(Path().M(x - r, y).A(r, x + r, y).s(), name="sun", fill=False, join=("ground",), only="outline"), Part(Path().M(x - r, y).A(r, x + r, y).Z().s(), name="sun2", fill=True, closed=True, join=("ground",), only="filled"),
            *rays, ln([(1.5, y), (2 * x - 1.5, y)], "ground", "sun", "sun2"), ln([(x - r - 1, y + 3), (x + r + 1, y + 3)], "ground2")]


def gust(x0, x1, y, r, up, name):
    """A line of wind that rolls up at its end."""
    s = 1 if not up else 0
    v = r if not up else -r
    return Part(Path().M(x0, y).H(x1).A(r, x1 + r, y + v, sweep=s).A(r, x1, y + 2 * v, sweep=s).A(r, x1 - r, y + v, sweep=s).s(), name=name)


@glyph("WeatherSqualls", "strong wind", styles=R, offcentre=True, mirror=True)
def _(n):
    return [gust(*q, f"g{i}") for i, q in enumerate(S(n, ((1.5, 7.5, 5.5, 2, True), (1.5, 11.5, 8.5, 2, False)), ((1.5, 9.5, 7.5, 3, True), (1.5, 15.5, 10.5, 3, False)))) ] + [
        ln(S(n, [(1.5, 11.5), (6.5, 11.5)], [(1.5, 13.5), (9.5, 13.5)]), "g2")]


# ---------------------------------------------------------------- faces
def face(n, *parts):
    c = n / 2
    for p in parts:
        p.inner = True
    return [Part(circle(c, c, c - 1.5), name="face", fill=True, closed=True), *parts]


def eyes(n):
    return [sq(b, m) for b, m in zip(S(n, ((5, 5, 7, 7), (9, 5, 11, 7)), ((6, 6, 8, 8), (12, 6, 14, 8))), ("eyeL", "eyeR"))]


def mouth(n, g16, g20):
    y, r, a, b = S(n, g16, g20)
    return Part(arc(n / 2, y, r, a, b), name="mouth")


_FROWN = ((13, 3.5, 210, 330), (17, 4.5, 210, 330))
for _name, _say, _parts in (
        ("Sad", "a sad face", lambda n: [*eyes(n), mouth(n, (13, 3.5, 218, 322), (17, 4.5, 210, 330))]), ("SadSlight", "a face that is a little sad", lambda n: [*eyes(n), mouth(n, (15.5, 5, 240, 300), (19, 6.5, 240, 300))]),
        ("SmileSlight", "a face with a small smile", lambda n: [*eyes(n), mouth(n, (5.5, 5, 60, 120), (6, 6.5, 60, 120))]),
        ("Meh", "a face that does not care", lambda n: [*eyes(n), ln(S(n, [(5.5, 10.5), (10.5, 10.5)], [(6.5, 13.5), (13.5, 13.5)]), "mouth")]),
        ("Surprise", "a surprised face", lambda n: [*eyes(n), Part(circle(n / 2, *S(n, (11, 1.5), (13, 1.5))), name="mouth", closed=True)]),
        ("Angry", "an angry face", lambda n: [ln(S(n, [(4.5, 5.5), (6.5, 7.5)], [(5.5, 6.5), (7.5, 8.5)]), "browL"), ln(S(n, [(11.5, 5.5), (9.5, 7.5)], [(14.5, 6.5), (12.5, 8.5)]), "browR"), mouth(n, *_FROWN)])):
    glyph("Emoji" + _name, _say, styles=RF)(lambda n, d=_parts: face(n, *d(n)))


# ---------------------------------------------------------------- food and drink
@glyph("FoodEgg", "an egg", styles=RF)
def _(n):
    x0, x1, y, r, h = S(n, (2.5, 13.5, 9, 5.5, 7.5), (3.5, 16.5, 12, 6.5, 10.5))
    return [Part(Path().M(x0, y).A(r, x1, y, ry=h).A(r, x0, y).Z().s(), name="egg", fill=True, closed=True), Part(arc(n / 2, y, r - 3, 90, 180), name="shine", inner=True)]


@glyph("FoodToast", "a slice of bread", styles=RF)
def _(n):
    r, x, b = S(n, (3, 3.5, 13.5), (4, 3.5, 17.5))
    c, y = 1.5 + r, 2.5 + r
    low = y + math.sqrt(r * r - (c - x) ** 2)            # where the round crust meets the straight side
    return [Part(Path().M(x, b).V(low).A(r, c, 2.5).H(n - c).A(r, n - x, low).V(b).Z().s(), name="slice", fill=True, closed=True)]


@glyph("FoodCake", "a cake with candles", styles=RF, offcentre=True)
def _(n):
    e, y0, y1, y2, c, t, k = S(n, (13.5, 6.5, 10.5, 14.5, 7.5, 1.5, 3), (17.5, 8.5, 13.5, 18.5, 9.5, 1.5, 4))
    return [bx((1.5, y0, e, y2), "cake", 1.0, join=("layer", "candle0", "candle1", "candle2")), Part(Path().M(1.5, y1).H(e).s(), name="layer", inner=True, join=("cake",), knock_d=Path().M(2.5, y1).H(e - 1).s()), *(ln([(x, t), (x, y0)], f"candle{i}", "cake") for i, x in enumerate((c - k, c, c + k)))]


@glyph("FoodFish", "a fish", styles=RF, offcentre=True, mirror=True)
def _(n):
    y, r, x, k = S(n, (7.5, 5.5, 10.5, 4), (9.5, 7, 13.5, 5))
    return [Part(Path().M(1.5, y).A(r, x, y).L(x + k, y - k).V(y + k).L(x, y).A(r, 1.5, y).Z().s(), name="fish", fill=True, closed=True), sq(S(n, (5, 7, 6, 8), (6, 8, 8, 10)), "eye")]


def stemmed(n, bowl, low):
    c, x, b = S(n, (7.5, 3, 14.5), (9.5, 4, 18.5))
    return [*bowl, ln([(c, low), (c, b)], "stem", "bowl", "foot"), ln([(c - x, b), (c + x, b)], "foot", "stem")]


@glyph("DrinkWine", "a glass of wine", styles=RF, offcentre=True, small=True)
def _(n):
    x0, x1, r, y, w = S(n, (3.5, 11.5, 4, 5.5, 4.5), (4.5, 14.5, 5, 7.5, 6.5))
    low = y + r
    return stemmed(n, [Part(Path().M(x0, 1.5).H(x1).V(y).A(r, x0, y).Z().s(), name="bowl", fill=True, closed=True, join=("stem", "wine")), ln([(x0, w), (x1, w)], "wine", "bowl", inner=True)], low)


@glyph("DrinkMargarita", "a cocktail", styles=RF, offcentre=True)
def _(n):
    c, y, e = S(n, (7.5, 1.5, 13.5), (9.5, 1.5, 17.5))
    k = c - 1.5
    return stemmed(n, [Part(poly([(1.5, y), (e, y), (c, y + k)], closed=True), name="bowl", fill=True, closed=True, join=("stem", "level")), ln([(1.5 + 3, y + 3), (e - 3, y + 3)], "level", "bowl", inner=True, knock_d=poly([(1.5 + 4.5, y + 3), (e - 4.5, y + 3)]))], y + k)


@glyph("DrinkBeer", "a mug of beer", styles=RF, offcentre=True, mirror=True)
def _(n):
    b, h, xs, y = S(n, ((1.5, 1.5, 10.5, 14.5), (5.5, 11.5, 14.5), (4.5, 7.5), 4.5), ((1.5, 1.5, 13.5, 18.5), (6.5, 14.5, 18.5), (5.5, 9.5), 5.5))
    return [bx(b, "mug", 1.0, join=("handle", "foam")), ln([(b[2], h[0]), (h[2], h[0]), (h[2], h[1]), (b[2], h[1])], "handle", "mug", r=1.0), Part(Path().M(b[0], y).H(b[2]).s(), name="foam", inner=True, join=("mug",), knock_d=Path().M(b[0] + 1, y).H(b[2] - 1).s()),
            *(iv(x, y + 3, S(n, 11.5, 15.5), f"v{i}") for i, x in enumerate(xs))]


@glyph("DrinkToGo", "a drink to take away", styles=RF)
def _(n):
    a, y, k, b = S(n, (2.5, 4.5, 2, 14.5), (3.5, 5.5, 2, 18.5))
    x0, x1 = S(n, (4.5, 11.5), (5.5, 14.5))
    return [Part(poly([(a + 1, y), (n - a - 1, y), (n - a - 1 - 1, b), (a + 1 + 1, b)], closed=True, r={2: 0.5, 3: 0.5}), name="cup", fill=True, closed=True, join=("lid", "cap")), ln([(a - 1, y), (n - a + 1, y)], "lid", "cup", "cap"),
            ln([(x0, y), (x0, 1.5), (x1, 1.5), (x1, y)], "cap", "lid", "cup", r=0.5), il(*S(n, (6.5, 9.5, 9.5), (7.5, 12.5, 11.5)), "sleeve")]


@glyph("DrinkBottle", "a bottle", styles=RF, small=True)
def _(n):
    a, c, y0, y1, b = S(n, (4.5, 6.5, 5.5, 7.5, 14.5), (5.5, 7.5, 6.5, 8.5, 18.5))
    e, d = n - a, n - c
    return [Part(poly([(c, 1.5), (d, 1.5), (d, y0), (e, y1), (e, b), (a, b), (a, y1), (c, y0)], closed=True, r={4: 1.0, 5: 1.0}), name="bottle", fill=True, closed=True), il(*S(n, (6.5, 9.5, 10.5), (7.5, 12.5, 12.5)), "label")]


# ---------------------------------------------------------------- sport
@glyph("SportBasketball", "a basketball", styles=RF, offcentre=True)
def _(n):
    c, r, q = S(n, (7.5, 6, 3), (9.5, 8, 4))

    def half(s, y):                                      # a seam up to y above and below the middle: its circle has its own middle outside the ball
        x = c - s * (1.2 * r - math.sqrt((0.72 * r) ** 2 - y * y))
        return Path().M(x, c - y).A(r * 0.72, x, c + y, sweep=1 if s > 0 else 0).s()
    parts = [Part(circle(c, c, r), name="ball", fill=True, closed=True), Part(Path().M(c - r, c).H(c + r).s(), name="across", inner=True, knock_d=Path().M(c - r + 1, c).H(c + r - 1).s()), Part(Path().M(c, c - r).V(c + r).s(), name="down", inner=True, knock_d=Path().M(c, c - r + 1).V(c + r - 1).s()),
             *(Part(half(s, 0.6 * r), name=m, inner=True, knock_d=half(s, 0.6 * r - 1.4)) for s, m in ((1, "seamL"), (-1, "seamR")))]
    return joined(parts, *(p.name for p in parts))


@glyph("SportBaseball", "a baseball", styles=RF)
def _(n):
    c, r = n / 2, n / 2 - 1.5
    half = lambda s: Path().M(c - s * (r * 0.8), c - r * 0.6).A(r * 0.72, c - s * (r * 0.8), c + r * 0.6, sweep=1 if s > 0 else 0).s()
    return [Part(circle(c, c, r), name="ball", fill=True, closed=True, join=("seamL", "seamR")), Part(half(1), name="seamL", inner=True, join=("ball",)), Part(half(-1), name="seamR", inner=True, join=("ball",))]


@glyph("Dumbbell", "a dumbbell", styles=RF, offcentre=True)
def _(n):
    c, (a0, a1), (x0, x1), h, k = S(n, (7.5, (3.5, 6.5), (1.5, 14.5), 5, 2), (9.5, (3.5, 6.5), (1.5, 18.5), 7, 3))
    return [bx((a0, c - h, a1, c + h), "left", join=("bar",)), bx((n - a1, c - h, n - a0, c + h), "right", join=("bar",)), ln([(a1, c), (n - a1, c)], "bar", "left", "right"), ln([(x0, c - k), (x0, c + k)], "endL"), ln([(x1, c - k), (x1, c + k)], "endR")]


# ---------------------------------------------------------------- the kitchen and the laundry
def tall(n):
    return S(n, (3.5, 1.5, 12.5, 14.5), (3.5, 1.5, 16.5, 18.5))


def across(b, y, name, frame):
    return Part(Path().M(b[0], y).H(b[2]).s(), name=name, inner=True, join=(frame,), knock_d=Path().M(b[0] + 1, y).H(b[2] - 1).s())


@glyph("Refrigerator", "a refrigerator", styles=RF)
def _(n):
    b = tall(n)
    y = S(n, 6.5, 7.5)
    return [bx(b, "case", 1.0), across(b, y, "door", "case"), iv(*S(n, (5.5, 3.5, 4.5), (6.5, 3.5, 5.5)), "grip0"), iv(*S(n, (5.5, 8.5, 10.5), (6.5, 9.5, 12.5)), "grip1")]


@glyph("Oven", "an oven", styles=RF)
def _(n):
    e, y = n - 1.5, 5.5
    b = (1.5, 1.5, e, e)
    return [bx(b, "case", 1.0), across(b, y, "top", "case"), Part(rrect(*S(n, (4.5, 7.5, 11.5, 11.5), (4.5, 8.5, 15.5, 15.5)), 0.5), name="glass", inner=True, closed=True), *(sq((x, 3, x + 1, 4), f"k{i}") for i, x in enumerate(S(n, (4, 11), (5, 14))))]


@glyph("Microwave", "a microwave oven", styles=RF)
def _(n):
    b, x, g, ks = S(n, ((1.5, 3.5, 14.5, 12.5), 10.5, (3.5, 5.5, 8.5, 10.5), ((12, 6), (12, 9))), ((1.5, 4.5, 18.5, 15.5), 13.5, (3.5, 6.5, 11.5, 13.5), ((15, 7), (15, 11))))
    return [bx(b, "case", 1.0), Part(Path().M(x, b[1]).V(b[3]).s(), name="side", inner=True, join=("case",), knock_d=Path().M(x, b[1] + 1).V(b[3] - 1).s()), Part(rrect(*g, 0.5), name="glass", inner=True, closed=True), *(sq((p, q, p + S(n, 1, 2), q + S(n, 1, 2)), f"k{i}") for i, (p, q) in enumerate(ks))]


@glyph("Washer", "a washing machine", styles=RF)
def _(n):
    b = (1.5, 1.5, n - 1.5, n - 1.5)
    return [bx(b, "case", 1.0), Part(circle(n / 2, *S(n, (9, 3.5), (12, 4.5))), name="drum", inner=True, closed=True), *(sq(q, f"k{i}") for i, q in enumerate(S(n, ((3, 3, 5, 5), (11, 3, 13, 5)), ((4, 4, 6, 6), (14, 4, 16, 6)))))]


# ---------------------------------------------------------------- furniture and other things
@glyph("Couch", "a couch", styles=R, offcentre=True)
def _(n):
    x, y0, y1, y2, b, k, c = S(n, (3.5, 3.5, 5.5, 7.5, 10.5, 2, 7.5), (4.5, 4.5, 7.5, 10.5, 13.5, 2, 9.5))
    e, z = 2 * c - 1.5, 2 * c - x
    return [Part(poly([(x, y1), (x, y0), (z, y0), (z, y1)], r={1: 1.0, 2: 1.0}), name="back", join=("arms", "seam")), ln([(c, y0), (c, y2)], "seam", "back", "arms"),
            Part(poly([(1.5, y1), (x, y1), (x, y2), (z, y2), (z, y1), (e, y1), (e, b), (1.5, b)], closed=True, r={0: 0.5, 5: 0.5, 6: 0.5, 7: 0.5}), name="arms", closed=True, join=("back", "seam", "l0", "l1")),
            ln([(x, b), (x, b + k)], "l0", "arms"), ln([(z, b), (z, b + k)], "l1", "arms")]


@glyph("Bed", "a bed", styles=R, mirror=True)
def _(n):
    top, foot, y, x, h, pillow = S(n, (2.5, 13.5, 11.5, 8.5, 5.5, (5, 8, 1.5)), (2.5, 17.5, 14.5, 10.5, 6.5, (6.5, 10.5, 2)))
    e = n - 1.5
    return [ln([(1.5, top), (1.5, foot)], "post", "mattress"), ln([(1.5, y), (e, y)], "mattress", "post", "cover"), ln([(x, y), (x, h), (e, h), (e, foot)], "cover", "mattress", r=1.0), Part(circle(*pillow), name="pillow", closed=True)]


@glyph("Desk", "a desk", styles=RF)
def _(n):
    y, b, x, d = S(n, (3.5, 13.5, 9.5, 8.5), (4.5, 16.5, 11.5, 10.5))
    e = n - 1.5
    return [ln([(1.5, y), (e, y)], "top", "leg", "case"), ln([(S(n, 2.5, 3.5), y), (S(n, 2.5, 3.5), b)], "leg", "top"), bx((x, y, S(n, 13.5, 16.5), b), "case", 0, join=("top", "drawer")), across((x, y, S(n, 13.5, 16.5), b), d, "drawer", "case")]


def hourglass(n, sand=""):
    """An hourglass: its waist is in the middle of a pixel. sand: which half is full."""
    c, e, y0 = S(n, (7.5, 13.5, 3.5), (9.5, 17.5, 4.5))
    m = (1.5 + e) / 2
    k = m - y0
    pts = [(c - k, 1.5), (c + k, 1.5), (c + k, y0), (c, m), (c + k, e - y0 + 1.5), (c + k, e), (c - k, e), (c - k, e - y0 + 1.5), (c, m), (c - k, y0)]
    out = [Part(poly(pts, closed=True), name="glass", fill=not sand, closed=True, join=("top", "foot")), ln([(c - k - 2, 1.5), (c + k + 2, 1.5)], "top", "glass"), ln([(c - k - 2, e), (c + k + 2, e)], "foot", "glass")]
    if sand:
        y = S(n, 4, 5) if sand == "top" else S(n, 11, 14)
        w = k - 0.5
        tri = [(c - w, y), (c + w, y), (c, m)] if sand == "top" else [(c - w, y), (c + w, y), (c + w, e), (c - w, e)]
        out[0].join += ("sand",)
        out[2].join += ("sand",)
        rest = [(c - 2, e), (c, e - 2), (c + 2, e)] if sand == "top" else [(c - 2.5, m - 2.5), (c + 2.5, m - 2.5), (c, m)]      # what has run through, or is left
        out.insert(0, Part(poly(tri, closed=True) + poly(rest, closed=True), role="solid", name="sand", acc=True, join=("glass", "foot")))      # behind the glass, which keeps its colour
    return out


glyph("Hourglass", "time that passes", styles=RF, offcentre=True, small=True)(hourglass)
glyph("HourglassOneQuarter", "most of the time is left", styles=RA, offcentre=True, small=True)(lambda n: hourglass(n, "top"))
glyph("HourglassThreeQuarter", "most of the time has passed", styles=RA, offcentre=True, small=True)(lambda n: hourglass(n, "low"))


@glyph("Umbrella", "an umbrella", styles=RF, offcentre=True)
def _(n):
    c, r, y, b = S(n, (7.5, 6, 7.5, 13), (9.5, 8, 9.5, 16.5))
    q = S(n, 1.5, 2)
    return [Part(Path().M(c - r, y).A(r, c + r, y).Z().s(), name="dome", fill=True, closed=True, join=("stem",)), Part(Path().M(c, y).V(b).A(q, c + 2 * q, b, sweep=0).s(), name="stem", join=("dome",))]


@glyph("Balloon", "a balloon", styles=RF, offcentre=True, small=True)
def _(n):
    c, r, h, y = S(n, (7.5, 4, 5, 6.5), (9.5, 5, 6, 7.5))
    return [Part(Path().M(c - r, y).A(r, c + r, y, ry=h).A(r, c - r, y, ry=h).Z().s(), name="balloon", fill=True, closed=True, join=("string", "knot")), ln([(c - 1, y + h + 1), (c + 1, y + h + 1)], "knot", "balloon", "string"), ln([(c, y + h), (c, n - 1.5)], "string", "balloon", "knot")]


@glyph("Tent", "a tent", styles=RF, offcentre=True)
def _(n):
    c, t, k, b, q = S(n, (7.5, 1.5, 6, 14.5, 3), (9.5, 1.5, 8, 18.5, 4))
    y = b
    return [Part(poly([(c, t), (c + k, y), (c - k, y)], closed=True), name="tent", fill=True, closed=True, join=("door",)), Part(poly([(c - q, y), (c, y - 2 * q), (c + q, y)]), name="door", inner=True, join=("tent",), knock_d=poly([(c - q, y - 1), (c, y - 2 * q), (c + q, y - 1)]))]


@glyph("Shirt", "a shirt", styles=RF)
def _(n):
    a, y, k, s, x, b = S(n, (1.5, 2.5, 2, 6.5, 3.5, 13.5), (1.5, 2.5, 3, 8.5, 4.5, 17.5))
    e, z = n - a, n - x
    p, q = S(n, (5.5, 10.5), (6.5, 13.5))
    return [Part(Path().M(p, y).A((q - p) / 2, q, y, sweep=0).L(e, y + k + 1).L(e - 1, y + k + S(n, 4, 5)).H(z).V(b).H(x).V(y + k + S(n, 4, 5)).H(a + 1).L(a, y + k + 1).Z().s(), name="shirt", fill=True, closed=True)]


@glyph("BowTie", "a bow tie", styles=RF)
def _(n):
    c, k = n / 2, S(n, 4.5, 5.5)
    z, e = 1.5, n - 1.5
    pts = [(1.5, c - k), (c - z, c - z), (c + z, c - z), (e, c - k), (e, c + k), (c + z, c + z), (c - z, c + z), (1.5, c + k)]
    return [Part(poly(pts, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 7: 0.5}), name="tie", fill=True, closed=True, join=("k0", "k1")), *(Part(poly([(x, c - z), (x, c + z)]), name=f"k{i}", inner=True, join=("tie",)) for i, x in enumerate((c - z, c + z)))]


@glyph("TreeEvergreen", "a fir tree", styles=RF, offcentre=True)
def _(n):
    c, b, rows = S(n, (7.5, 14.5, ((4, 2), (5, 3), (6, 0))), (9.5, 18.5, ((5, 2), (7, 4), (8, 0))))
    side, x, y = [(0, 1.5)], 0, 1.5                      # three rows of branches: out at 45 degrees, and back in to where the next one starts
    for out, back in rows:
        y += out - x
        side += [(out, y), (back, y)]
        x = back
    pts = [(c + p, q) for p, q in side[:-1]] + [(c - p, q) for p, q in side[-2:0:-1]]
    return [Part(poly(pts, closed=True), name="tree", fill=True, closed=True, join=("trunk",)), ln([(c, y), (c, b)], "trunk", "tree")]


@glyph("TreeDeciduous", "a tree with leaves", styles=RF, offcentre=True)
def _(n):
    c, r, b, y = S(n, (7.5, 5, 14.5, 8.5), (9.5, 6, 18.5, 9.5))
    return [Part(circle(c, 1.5 + r, r), name="crown", fill=True, closed=True, join=("trunk", "limb")), Part(Path().M(c, y - 2).V(b).s(), name="trunk", inner=False, join=("crown", "limb"), only="outline"), ln([(c, 1.5 + 2 * r), (c, b)], "trunk2", "crown", only="filled"),
            ln([(c, y), (c + 2, y - 2)], "limb", "crown", "trunk", inner=True, knock_d=poly([(c, y - 2), (c, 0.5 + 2 * r)]) + poly([(c + 1, y - 1), (c + 2, y - 2)]))]


@glyph("Luggage", "a suitcase on wheels", styles=RF)
def _(n):
    x, y, b, h = S(n, (3.5, 4.5, 12.5, (6.5, 9.5)), (4.5, 5.5, 16.5, (7.5, 12.5)))
    e = n - x
    return [bx((x, y, e, b), "case", 1.0, join=("handle", "w0", "w1")), ln([(h[0], y), (h[0], 1.5), (h[1], 1.5), (h[1], y)], "handle", "case", r=0.5), *(iv(v, y + 2, b - 2, f"r{i}") for i, v in enumerate(S(n, (6.5, 9.5), (7.5, 12.5)))),
            ln([(x + 1, b), (x + 1, b + 2)], "w0", "case"), ln([(e - 1, b), (e - 1, b + 2)], "w1", "case")]


@glyph("Elevator", "an elevator", styles=RF, offcentre=True)
def _(n):
    c, k, a, b = S(n, (7.5, 2, 5.5, 9.5), (9.5, 3, 7.5, 11.5))
    return [bx((1.5, 1.5, 2 * c - 1.5, 2 * c - 1.5), "frame", 1.0), ln([(c - k, a), (c, a - k), (c + k, a)], "up", inner=True), ln([(c - k, b), (c, b + k), (c + k, b)], "down", inner=True)]


@glyph("Pill", "a pill", styles=RF)
def _(n):
    # A capsule at 45 degrees: its middle, half the length of its straight sides and its radius.
    c, g = S(n, (8, 3), (10, 4))                        # whole numbers, so that the long sides run through the middles of pixels
    r = g * math.sqrt(2)
    h = n - 1.5 - c - r
    a, b = (c + h, c - h), (c - h, c + h)
    d = Path().M(a[0] - g, a[1] - g).A(r, a[0] + g, a[1] + g).L(b[0] + g, b[1] + g).A(r, b[0] - g, b[1] - g).Z().s()
    return [Part(d, name="pill", fill=True, closed=True, join=("seam",)), Part(poly([(c - g, c - g), (c + g, c + g)]), name="seam", inner=True, join=("pill",), knock_d=poly([(c - g + 1.5, c - g + 1.5), (c + g - 1.5, c + g - 1.5)]))]
