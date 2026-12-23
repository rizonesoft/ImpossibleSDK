"""The second part of the set: things that people build, drive and sit on, the thirty-first batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA, RFA, arrow
from more_nodes import wire
from more_ways import tip

RF = ("regular", "filled")


# ---------------------------------------------------------------- on wheels
@glyph("VehicleCableCar", "a cable car", styles=RFA)
def cable_car(n):
    y, e, m = S(n, 6.5, 8.5), n - 1.5, n / 2
    return [wire("cable", (1.5, 1.5), (e, 1.5)), wire("hanger", (m - 0.5, 1.5), (m - 0.5, y), join=("cable", "car")), bx((2.5, y, n - 2.5, e), "car", 1.0, join=("hanger",)),
            *[sq((x, y + 2.5, x + S(n, 3, 4), y + S(n, 4.5, 6.5)), f"window{x}", acc=True) for x in S(n, (4, 9), (5, 11))]]


# ---------------------------------------------------------------- houses
def front(n, *held):
    m, a, y, e = S(n, (7.5, 1.5, 7.5, 14.5), (9.5, 1.5, 9.5, 18.5))
    f = 2 * m
    return [Part(poly([(m, y - (m - a)), (f - a, y), (f - a, e), (a, e), (a, y)], closed=True, r={2: 0.5, 3: 0.5}), name="house", fill=True, closed=True, join=("peak",)), tip((m, y - (m - a)), "peak", ("house",)), *held]


@glyph("HomeSplit", "a house in two parts", styles=RFA)
def two_homes(n):
    m, y, e = S(n, (7.5, 4.5, 12.5), (9.5, 5.5, 16.5))
    return front(n, Part(poly([(m, y), (m, e)]), name="wall", inner=True, acc=True))


# ---------------------------------------------------------------- to sit on, to hang up, to keep
@glyph("Seat", "a seat", styles=RF, mirror=True)
def seat(n):
    x, y, b = S(n, (3.5, 8.5, 11.5), (4.5, 10.5, 14.5))
    e = n - 1.5
    return [bx((x, 1.5, x + S(n, 3, 4), y), "back", 1.0, join=("seat",)), bx((x, y, n - x, b), "seat", 1.0, join=("back",)), wire("foot", (x + 1, e), (n - x - 1, e))]


@glyph("Storage", "where things are kept", styles=RFA)
def storage(n):
    ys = S(n, ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5)))
    return [q for i, (a, b) in enumerate(ys) for q in (bx((1.5, a, n - 1.5, b), f"drawer{i}", 1.0), sq((n - S(n, 5, 6), (a + b) / 2 - 1, n - S(n, 3, 4), (a + b) / 2 + 1), f"light{i}", acc=True))]


@glyph("WalkieTalkie", "a two-way radio", styles=RFA)
def radio(n):
    a, y, m = S(n, (3.5, 5.5, 9.5), (4.5, 6.5, 11.5))
    e = n - 1.5
    return [bx((a, y, n - a, e), "body", 1.0, join=("aerial",)), wire("aerial", (a + 1, 1.5), (a + 1, y), join=("body",)), sq((a + 2.5, y + 2.5, n - a - 2.5, m + 0.5), "screen", acc=True), *[sq((a + 2.5, q, n - a - 2.5, q + 1), f"slot{q}") for q in S(n, (11, 12), (13, 15))][n == 16:]]


@glyph("ServiceBell", "a bell that calls for service", styles=RF)
def service_bell(n):
    r, y, b = S(n, (5.5, 10.5, 13.5), (7.5, 13.5, 16.5))
    m = n / 2
    t = y - r
    return [Part(Path().M(m - r, y).A(r, m + r, y, large=0, sweep=1).Z().s(), name="dome", fill=True, closed=True, join=("knob",)), sq((m - 1, t - 2, m + 1, t + 0.5), "knob", inner=False, join=("dome",)), wire("base", (1.5, b), (n - 1.5, b))]


@glyph("BriefcaseMedical", "a doctor's bag", styles=RFA)
def doctor_bag(n):
    y, h, x, b = S(n, (4.5, 1.5, 5.5, 13.5), (5.5, 2.5, 6.5, 16.5))
    m, c, k = n / 2, S(n, 9, 11), S(n, 3, 4)
    return [bx((1.5, y, n - 1.5, b), "case", 1.0, join=("grip",)), wire("grip", (x, y), (x, h), (n - x, h), (n - x, y), r=1.0, join=("case",)),
            sq((m - 1, c - k, m + 1, c + k), "stem", acc=True, join=("across",)), sq((m - k, c - 1, m + k, c + 1), "across", acc=True, join=("stem",))]


# ---------------------------------------------------------------- at work
@glyph("VirtualNetwork", "a virtual network", styles=RA)
def network(n):
    k, y, a = S(n, 4, 5), n / 2 - 0.5, 1.5
    return [Part(poly([(a + k, y - k), (a, y), (a + k, y + k)], r=0), name="left"), Part(poly([(n - a - k, y - k), (n - a, y), (n - a - k, y + k)], r=0), name="right"), *[sq((x, y - 0.5, x + 1, y + 0.5), f"dot{x}", inner=False, acc=True) for x in S(n, (5, 7, 9), (6, 9, 12))]]


@glyph("WebAsset", "a page of the web", styles=RFA)
def web_page(n):
    y = S(n, 2.5, 3.5)
    return [bx((1.5, y, n - 1.5, n - y), "frame", 1.0), sq((3, y + 1.5, n - 3, y + S(n, 3.5, 4.5)), "bar", acc=True)]


@glyph("TrayItemAdd", "put one more on the tray", styles=RA, offcentre=True)
def tray_add(n):
    return tray(n, True)


@glyph("TrayItemRemove", "take one from the tray", styles=RA, offcentre=True)
def tray_remove(n):
    return tray(n, False)


def tray(n, add):
    m, k = S(n, (7.5, 4), (9.5, 5))
    y, t, e = S(n, (5.5, 11.5, 14.5), (6.5, 14.5, 18.5)) if add else S(n, (4.5, 9.5, 12.5), (4.5, 11.5, 15.5))
    x = 2 * m - 1.5 if add else n - 1.5
    return [wire("tray", (1.5, t), (1.5, e), (x, e), (x, t), r=1.0), wire("across", (m - k, y), (m + k + (not add), y), acc=True, join=("stem",)), *([wire("stem", (m, y - k), (m, y + k), acc=True, join=("across",))] if add else [])]


@glyph("StreamInput", "a stream comes in", styles=RFA, mirror=True)
def stream_in(n):
    return stream(n, False)


@glyph("StreamOutput", "a stream goes out", styles=RFA, mirror=True)
def stream_out(n):
    return stream(n, True)


def stream(n, out):
    a, m, k, y = S(n, (9.5, 7.5, 3, 3.5), (12.5, 9.5, 4, 4.5))
    e = n - 1.5
    if out:
        return [bx((1.5, y - 1, n - a, 2 * m - y + 1), "box", 1.0), *arrow([(n - a + 2, m), (e, m)], k, acc=True)]
    return [bx((a, y - 1, e, 2 * m - y + 1), "box", 1.0), *arrow([(1.5, m), (a - 2, m)], k, acc=True)]


@glyph("ControlButton", "a button to press", styles=RFA)
def button(n):
    r = S(n, 2.5, 3.5)
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "plate", 1.0), Part(circle(n / 2, n / 2, r), name="button", inner=True, closed=True, acc=True)]


@glyph("Joystick", "a joystick", styles=RFA, offcentre=True)
def joystick(n):
    """Its axis stands on a pixel."""
    m, r, y, c = S(n, (7.5, 2, 10.5, 3.5), (9.5, 3, 13.5, 4.5))
    return [Part(circle(m, c, r), name="ball", closed=True, fill=True, acc=True), wire("stick", (m, c + r), (m, y), join=("ball", "base")), bx((2.5, y, 2 * m - 2.5, n - 1.5), "base", 1.0, join=("stick",))]
