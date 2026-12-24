"""The second part of the set: calls, windows, heartbeats and rows with one more thing, the sixty-second batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more import glyph, ground
from more_arrows import RA
from more_backs import beside
from more_clear import cross, tick
from more_fair import head
from more_nodes import wire
from more_sparks import caller, someone


@glyph("VideoPersonCall", "call someone with video", styles=RA)
def personcall(n):
    x, y = S(n, (9.5, 1.5), (12.5, 2.5))
    k = S(n, 5, 6)
    return caller(n) + [Part(arc(x, y + k, S(n, 2, 2), -90, 0), name="near", acc=True), Part(arc(x, y + k, S(n, 5, 6), -90, 0), name="far", acc=True)]


@glyph("PersonStarburst", "someone who is new", styles=RA)
def personburst(n):
    x, y = S(n, (11.5, 11.5), (14.5, 14.5))
    a, b = S(n, (3, 2), (4, 3))
    return beside(n) + [wire("ray0", (x - a, y), (x + a, y), acc=True, join=("ray1", "ray2", "ray3")), wire("ray1", (x, y - a), (x, y + a), acc=True, join=("ray0", "ray2", "ray3")),
                        wire("ray2", (x - b, y - b), (x + b, y + b), acc=True, join=("ray0", "ray1", "ray3")), wire("ray3", (x - b, y + b), (x + b, y - b), acc=True, join=("ray0", "ray1", "ray2"))]


@glyph("RowThreeFocusTopPerson", "the first row is about someone", styles=RA)
def rowperson(n):
    e = n - 1.5
    a, b, c = S(n, (4, 8.5, 12.5), (5, 10.5, 15.5))
    x = S(n, 5.5, 7.5)
    return [sq((1, 1, n - 1, a), "row0", r=1.0), wire("row1", (1.5, S(n, 6.5, 8.5)), (S(n, 5.5, 7.5), S(n, 6.5, 8.5))), wire("row2", (1.5, S(n, 9.5, 12.5)), (S(n, 5.5, 7.5), S(n, 9.5, 12.5))), wire("row3", (1.5, S(n, 12.5, 16.5)), (S(n, 5.5, 7.5), S(n, 12.5, 16.5)))] + someone(n, S(n, 11.5, 14), S(n, 6, 8), S(n, 7, 10), n - 1)


@glyph("HeartPulseCheckmark", "a healthy heart", styles=RA)
def pulsecheck(n):
    return pulse(n) + tick(n, y=S(n, 12.5, 15.5))


def pulse(n):
    """A heartbeat that leaves the lower right corner free."""
    y = S(n, 6.5, 7.5)
    k = S(n, 5, 6)
    a = S(n, 3.5, 4.5)
    return [Part(poly([(1.5, y), (a, y), (a + S(n, 2, 3), y - k), (a + S(n, 4, 5), y + S(n, 3, 5)), (a + S(n, 6, 7), y - S(n, 2, 2)), (a + S(n, 7, 9), y), (n - 1.5, y)]), name="beat")]


@glyph("HeartPulseError", "the heartbeat was lost", styles=RA)
def pulseerror(n):
    return pulse(n) + cross(n, y=S(n, 12.5, 15.5))


@glyph("CallExclamation", "something is wrong with the call", styles=RA)
def callbang(n):
    x = S(n, 12.5, 15.5)
    return handset(n) + [wire("mark", (x, 1.5), (x, S(n, 4.5, 6.5)), acc=True), sq((x - 0.5, S(n, 6, 8), x + 0.5, S(n, 7, 9)), "dot", acc=True)]


def handset(n):
    """The handset of a phone in the lower left corner."""
    return ground("Phone", n)


@glyph("RowThreeFocusBottomPerson", "the last row is about someone", styles=RA)
def lastrow(n):
    x = S(n, 5.5, 7.5)
    return [*[wire(f"row{i}", (1.5, y), (x, y)) for i, y in enumerate(S(n, (2.5, 5.5, 8.5), (3.5, 7.5, 11.5)))], sq((1, n - 4, n - 1, n - 1), "row3", r=1.0)] + someone(n, S(n, 11.5, 14), S(n, 1, 2), S(n, 7, 10), S(n, 10, 13))
