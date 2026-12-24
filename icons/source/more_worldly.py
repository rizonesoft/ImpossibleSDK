"""The second part of the set: what comes from the web, what is off and what is new, the ninety-eighth batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq, struck
from more import glyph, ground
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under
from more_sparks import sparkle
from more_thirds import plus


def world(n):
    """The globe that the web stands for: a ring, its equator and one meridian that bends."""
    c, r, q = S(n, (7, 5.5, 3), (9, 7.5, 4))
    m = c - 0.5
    return [ring(c, c, r, "globe", join=("way", "line")), wire("line", (c - r, m), (c + r, m), join=("globe", "way")),
            Part(Path().M(m, c - r).C(m - q, c - r / 2, m - q, c + r / 4, m - q / 2 - 0.5, c + r - 2.5).s(), name="way", join=("globe", "line"))]


def of_web(name, say):
    return lambda draw: glyph(name, say, styles=RA, offcentre=True)(lambda n: cut_back(world(n), draw(n), tidy=True))


@of_web("ImageGlobe", "a picture from the web")
def webimage(n):
    a, y, e = S(n, (6.5, 8.5, 14.5), (8.5, 10.5, 18.5))
    k = S(n, 3, 4)
    return [bx((a, y, e, e), "frame", 1.0, acc=True, join=("hill",)), wire("hill", (a, e - 1), (a + k, e - 1 - k), (a + 2 * k, e - 1), acc=True, join=("frame",))]


@of_web("FilmstripGlobe", "a film strip from the web")
def webstrip(n):
    x0, x1, x2, x3, y, e, m = S(n, (5.5, 8.5, 11.5, 14.5, 8.5, 14.5, 11.5), (8.5, 11.5, 15.5, 18.5, 10.5, 18.5, 14.5))
    return [bx((x0, y, x3, e), "strip", 0.5, acc=True, join=("rail0", "rail1", "bar0", "bar1")), wire("rail0", (x1, y), (x1, e), acc=True, join=("strip", "bar0")), wire("rail1", (x2, y), (x2, e), acc=True, join=("strip", "bar1")),
            wire("bar0", (x0, m), (x1, m), acc=True, join=("strip", "rail0")), wire("bar1", (x2, m), (x3, m), acc=True, join=("strip", "rail1"))]


@of_web("BookOpenGlobe", "a book from the web")
def webbook(n):
    a, y, e = S(n, (6.5, 8.5, 14.5), (8.5, 11.5, 18.5))
    c = (a + e) / 2
    return [bx((a, y, e, e - 1), "book", 0.5, acc=True, join=("fold",)), wire("fold", (c, y), (c, e), acc=True, join=("book",))]


@glyph("PinGlobe", "a place in the world that you keep", styles=RA, offcentre=True)
def webpin(n):
    x, y, r, e = S(n, (11.5, 9.5, 3.5, 15), (14.5, 11.5, 4.5, 19))
    c, q, m = S(n, (7, 5.5, 6.5), (9, 7.5, 8.5))
    k = S(n, 3, 4)
    globe = [ring(c, c, q, "globe", join=("way", "line")), wire("line", (c - q, m), (c + q, m), join=("globe", "way")), Part(Path().M(m, c - q).C(m - k, c - q / 2, m - k, c + q / 2, m, c + q).s(), name="way", join=("globe", "line"))]
    return cut_back(globe, [Part(Path().M(x - 0.5, e).V(e - 1).C(x - 1, e - 2, x - r, y + r / 2, x - r, y).A(r, x, y - r).A(r, x + r, y).C(x + r, y + r / 2, x + 1, e - 2, x + 0.5, e - 1).V(e).Z().s(), role="solid", name="pin", acc=True)], tidy=True)


@under("DocumentBulletListCube", "cube", "the list of a parcel")
def listcube(n):
    b = S(n, 11.5, 14.5)
    e = n - 1.5
    out = [bx((S(n, 1.5, 2.5), 1.5, b, e), "page", 1.0)]
    for i, y in enumerate(S(n, (4, 7), (5, 8, 11))):
        x = S(n, 3, 5)
        out += [sq((x, y, x + 1, y + 1), f"dot{i}"), wire(f"line{i}", (x + 2.5, y + 0.5), (b - 2, y + 0.5))]
    return out


@glyph("DocumentTableTruck", "the table of a delivery", styles=RA, offcentre=True)
def tabletruck(n):
    b, e = S(n, (12.5, 14.5), (15.5, 18.5))
    y0, x = S(n, (4.5, 5.5), (5.5, 6.5))
    a, t, m = S(n, (6, 9, 13), (8, 12, 17))
    truck = [sq((a, t, a + S(n, 5, 6), m), "load", acc=True, join=("cab",)), sq((a + S(n, 5, 6), t + S(n, 1, 2), n - 1, m), "cab", r=0.5, acc=True, join=("load",)),
             dot(a + 2, m + S(n, 1, 1), 1, "wheel0", acc=True), dot(n - 3, m + 1, 1, "wheel1", acc=True)]
    return cut_back([bx((1.5, 1.5, b, e), "page", 1.0, join=("row", "col")), wire("row", (1.5, y0), (b, y0), join=("page", "col")), wire("col", (x, y0), (x, e), join=("page", "row"))], truck, tidy=True)


@glyph("HatGraduationSparkle", "a course by an assistant", styles=RA)
def hatspark(n):
    c, y, w, h = S(n, (7.5, 4.5, 6, 3), (9.5, 5.5, 8, 4))
    return cut_back([Part(poly([(c, y - h), (c + w, y), (c, y + h), (c - w, y)], closed=True, r=0.4), name="cap", closed=True), Part(poly(S(n, [(3.5, 8.5), (3.5, 11.5), (5.5, 11.5)], [(4.5, 9.5), (4.5, 14.5), (7.5, 14.5)]), r=0.5), name="hood")], [sparkle(n, *S(n, (11, 11), (14, 14)))], tidy=True)


@glyph("LocationAddUp", "a new place above", styles=RA, offcentre=True)
def pinup(n):
    x, y, r = S(n, (6, 9, 3.5), (7, 11, 4.5))
    e = n - 1.5
    return cut_back([Part(Path().M(x, e).C(x - 1, e - 1, x - r, y + 3, x - r, y).A(r, x, y - r).A(r, x + r, y).C(x + r, y + 3, x + 1, e - 1, x, e).Z().s(), name="pin", closed=True), dot(x, y, 1, "eye")], plus(n, *S(n, (12.5, 3.5, 2), (15.5, 4.5, 3))), tidy=True)


@glyph("TabletPhoneDesktop", "a tablet, a phone and a desktop", styles=RA)
def devices(n):
    e = n - 1.5
    c = n / 2
    y, f, m = S(n, (6.5, 8.5, 10.5), (7.5, 10.5, 12.5))
    a, b = S(n, (8.5, 11.5), (11.5, 14.5))
    return [bx((1.5, 1.5, e, y), "desktop", 1.0, join=("stem",)), sq((c - 1, y, c + 1, f), "stem", join=("desktop", "foot")), wire("foot", (S(n, 4.5, 6.5), f), (S(n, 11.5, 13.5), f), join=("stem",)), bx((1.5, m, a, e), "tablet", 1.0, acc=True), bx((b, m, e, e), "phone", S(n, 0.5, 1.0))]


@glyph("CurrencyDollarRupee", "dollars and rupees", styles=RA)
def dollarrupee(n):
    e = n - 1.5
    a, b = S(n, (1.5, 5.5), (1.5, 7.5))
    y0, m, y1 = S(n, (3.5, 7.5, 11.5), (4.5, 9.5, 14.5))
    c = (a + b) / 2
    x = S(n, 8.5, 10.5)
    z = S(n, 9.5, 11.5)
    return [Part(poly([(b, y0), (a, y0), (a, m), (b, m), (b, y1), (a, y1)], r=1.0), name="s", join=("top", "low")), wire("top", (c, y0 - 2), (c, y0), join=("s",)), wire("low", (c, y1), (c, y1 + 2), join=("s",)),
            wire("bar0", (x, y0), (e, y0), acc=True, join=("bowl",)), wire("bar1", (x, S(n, 6.5, 7.5)), (e, S(n, 6.5, 7.5)), acc=True, join=("bowl",)),
            Part(Path().M(x + 1, y0).C(e - 1, y0, e - 1, z, x + 1, z).H(x).s(), name="bowl", acc=True, join=("bar0", "bar1", "leg")), wire("leg", (x, z), (x + S(n, 4, 6), z + S(n, 4, 6)), acc=True, join=("bowl",))]


@glyph("SerialPortOff", "the serial port is off", styles=RA, offcentre=True)
def noserial(n):
    e = n - 1.5
    left, right = S(n, ([(1.5, 4.5), (1.5, 5.5), (3.5, 12.5), (9.5, 12.5)], [(6.5, 3.5), (e, 3.5), (e, 5.5), (13.5, 9.5)]), ([(1.5, 5.5), (1.5, 7.5), (4.5, 14.5), (11.5, 14.5)], [(8.5, 5.5), (e, 5.5), (e, 7.5), (16.5, 12.5)]))
    return [Part(poly(left, r={2: 1.0}), name="left"), Part(poly(right, r={1: 1.0}), name="right"), wire("slash", (1.5, 1.5), (e, e), acc=True)] + [sq((x, y, x + 1, y + 1), f"pin{i}") for i, (x, y) in enumerate(S(n, ((8, 5), (10, 5), (12, 5), (11, 7)), ((10, 7), (12, 7), (14, 7), (13, 9))))]


@glyph("WeatherMoonOff", "no moon tonight", styles=RA, offcentre=True)
def nomoon(n):
    x, c = S(n, (9.5, 8), (11.5, 10))
    return struck([Part(Path().M(x, 1.5).C(S(n, 5, 6), 1.5, 1.5, S(n, 4.5, 5.5), 1.5, c).C(1.5, n - S(n, 4.5, 5.5), S(n, 5, 6), n - 1.5, x, n - 1.5).C(S(n, 7.5, 9), n - S(n, 3, 4), S(n, 6.5, 7.5), n - S(n, 5, 7), S(n, 6.5, 7.5), c).C(S(n, 6.5, 7.5), S(n, 5, 7), S(n, 7.5, 9), S(n, 3, 4), x, 1.5).Z().s(), name="moon", closed=True)], n)


@glyph("CropInterimOff", "the crop is final", styles=RA, offcentre=True)
def nointerim(n):
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    q = S(n, 3, 4)
    return struck([wire("low", (a, a + q), (a, b), (b - q, b), r=0.5)], n) + [wire("top", (a + q, a), (a + q + 1, a)), wire("turn", (b - 1, a), (b, a), (b, a + 1), r=0.5), wire("side", (b, b - q - 1), (b, b - q)),
            *(sq(q, f"t{i}") for i, q in enumerate(S(n, ((4, 1, 5, 2), (1, 4, 2, 5), (11, 14, 12, 15), (14, 11, 15, 12)), ((5, 1, 6, 3), (1, 5, 3, 6), (14, 17, 15, 19), (17, 14, 19, 15)))))]


@glyph("DocumentSplitHintOff", "no split is shown", styles=RA, offcentre=True)
def nosplit(n):
    return struck([p for p in ground("DocumentSplitHint", n) if not p.name.endswith("filled")], n)


@glyph("DesktopArrowDownOff", "nothing comes down to the desktop", styles=RA, offcentre=True)
def nodown(n):
    e, y = S(n, (14.5, 10.5), (18.5, 13.5))
    x, t, k = S(n, (10.5, 6.5, 2), (13.5, 8.5, 3))
    return struck([bx((1.5, 1.5, e, y), "screen", 1.0), wire("foot", (S(n, 4.5, 5.5), e), (S(n, 11.5, 14.5), e))], n) + [wire("shaft", (x, 3.5), (x, t), join=("tip",)), Part(poly([(x - k, t - k), (x, t), (x + k, t - k)]), name="tip", join=("shaft",))]
