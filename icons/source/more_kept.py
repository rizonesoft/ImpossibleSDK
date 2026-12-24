"""The second part of the set: grounds drawn for the mark that stands on them, the sixty-eighth batch."""
from core import Part, Path, arc, poly
from glyphs2 import S, bx, sq
from more_fair import ring
from more_nodes import wire
from more_pairings import frame, under


def bank(n):
    e, y, b = S(n, (13.5, 4.5, 13.5), (17.5, 6.5, 17.5))
    c = (1.5 + e) / 2
    return [Part(poly([(1.5, y), (c, 1.5), (e, y)], closed=True, r=0.5), name="roof")] + [wire(f"column{i}", (x, y + 2), (x, z)) for i, (x, z) in enumerate(S(n, ((3.5, 11.5), (7.5, 8.5), (11.5, 8.5)), ((3.5, 15.5), (9.5, 11.5), (15.5, 11.5))))] + [wire("base", (1.5, b), (S(n, 4.5, 6.5), b))]


@under("BuildingBankLink", "link", "a link to the bank")
def banklink(n):
    return bank(n)


@under("DataUsageSettings", "gear", "the settings of what is used")
def usage(n):
    c, k = S(n, (7.5, 4), (9.5, 5))
    x, y = c + 1.5, c - 1.5
    q = 0.5523 * k
    return [Part(arc(c - S(n, 0, 0), c, c - 1.5, 0, 270), name="round"), Part(Path().M(x, y).L(x, y - k).C(x + q, y - k, x + k, y - q, x + k, y).Z().s(), role="solid", name="part")]


@under("DataBarVerticalEdit", "pencil", "change the bars")
def bars(n):
    e = n - 1.5
    b = [bx((x, y, x + 3, e), f"bar{i}", 0.5) for i, (x, y) in enumerate(S(n, ((1.5, 8.5), (6.5, 1.5), (11.5, 5.5)), ((1.5, 10.5), (6.5, 1.5), (12.5, 6.5))))]
    if n == 20:
        b[1] = Part(poly([(6.5, e), (6.5, 1.5), (9.5, 1.5), (9.5, 12.5)], r=0.5), name="bar1")
    return b


@under("EditSettings", "gear", "the settings of what you write")
def edit(n):
    e = S(n, 13.5, 17.5)
    k = S(n, 3, 4)
    return [Part(poly([(1.5, e), (1.5, e - k), (e - k, 1.5), (e, 1.5 + k), (1.5 + k, e)], closed=True, r={2: 1.0, 3: 1.0}), name="pencil")]


@under("PhoneEraser", "rubber", "wipe the phone")
def phone(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    c = (a + b) / 2
    return [bx((a, 1.5, b, n - 1.5), "phone", 1.0), sq((c - 1, 3, c + 1, 4), "ear")]


def waves(n):
    c, y = S(n, (7.5, 9.5), (9.5, 12.5))
    return [Part(arc(c, y, r, 225, 315), name=f"wave{i}") for i, r in enumerate(S(n, (3, 5.5, 8), (4, 7.5, 11)))]


@under("WifiLock", "lock", "a wireless network with a password")
def wifilock(n):
    return waves(n)


@under("WifiSettings", "gear", "the settings of the wireless network")
def wifiset(n):
    return waves(n)


@under("TextBoxAlignTopArrowClockwise", "again", "set the words at the top again")
def boxtop(n):
    x = S(n, 4.5, 5.5)
    return [frame(n), wire("line0", (x, x), (n - x, x)), wire("line1", (x, x + S(n, 2, 3)), (S(n, 7.5, 9.5), x + S(n, 2, 3)))]


@under("MathFormulaSparkle", "sparkle", "a formula made for you")
def formula(n):
    x, a, b = S(n, (5.5, 9.5, 13.5), (6.5, 11.5, 16.5))
    e = n - 1.5
    m, y = S(n, (6.5, 2.5), (7.5, 2.5))
    return [Part(poly([(x + S(n, 2, 3), 1.5), (x, 1.5), (x, e), (x - S(n, 2, 3), e)], r=S(n, 1.5, 2)), name="f", join=("bar",)), wire("bar", (x - S(n, 2, 3), m), (x + S(n, 2, 3), m), join=("f",)),
            wire("x0", (a, y), (b, y + b - a), join=("x1",)), wire("x1", (b, y), (a, y + b - a), join=("x0",))]
