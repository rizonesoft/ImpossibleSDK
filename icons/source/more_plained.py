"""The second part of the set: plain signs and what is switched off, the seventy-third batch."""
from core import Part, poly
from glyphs2 import S, bx
from more import glyph
from more_arrows import RA
from more_fair import head
from more_footed import bolt
from more_nodes import wire
from more_silent import quiet


@quiet("TextWrapOff", "do not turn the lines")
def wrapoff(n):
    e = n - 1.5
    y0, y1, y2 = S(n, (2.5, 7.5, 12.5), (3.5, 9.5, 15.5))
    return [wire("line0", (S(n, 6.5, 7.5), y0), (e, y0)), wire("line1", (S(n, 10.5, 12.5), y1), (e, y1)), wire("line2", (1.5, y1), (S(n, 4.5, 6.5), y1)), wire("line3", (1.5, y2), (S(n, 8.5, 11.5), y2))]


@quiet("CertificateOff", "the certificate: off")
def certoff(n):
    e = n - 1.5
    y0, y1 = S(n, (2.5, 12.5), (3.5, 15.5))
    return [bx((1.5, y0, e, y1), "paper", 1.0), wire("line0", (S(n, 8.5, 9.5), S(n, 5.5, 6.5)), (S(n, 11.5, 15.5), S(n, 5.5, 6.5))), wire("line1", (S(n, 4.5, 4.5), S(n, 9.5, 12.5)), (S(n, 6.5, 8.5), S(n, 9.5, 12.5)))]


@quiet("ArrowWrapOff", "do not turn back")
def turnoff(n):
    e = n - 1.5
    y0, y1 = S(n, (2.5, 11.5), (3.5, 14.5))
    return [Part(poly([(S(n, 6.5, 7.5), y0), (e, y0), (e, S(n, 10.5, 13.5))], r=1.5), name="line"), wire("back", (S(n, 8.5, 11.5), y1), (1.5, y1), join=("tip",)), head("tip", 1.5, y1, S(n, 2, 3), -1, 0, "back")]


@glyph("FlashFlow", "a flash that flows on", styles=RA)
def flashflow(n):
    parts = bolt(n)
    e = n - 1.5
    xs = S(n, ((12.5, 4.5), (10.5, 9.5), (7.5, 14.5)), ((15.5, 5.5), (12.5, 11.5), (8.5, 17.5)))
    return parts + [wire(f"flow{i}", (x, y), (e, y), acc=True) for i, (x, y) in enumerate(xs)]


@glyph("MeetNow", "meet now", styles=RA)
def meet(n):
    e, f = S(n, 9.5, 12.5), n - 1.5
    y0, y1 = S(n, (3.5, 11.5), (4.5, 14.5))
    c, m = (1.5 + e) / 2, (y0 + y1) / 2
    k = 2
    return [bx((1.5, y0, e, y1), "camera", 1.0), Part(poly([(f, y0), (f, y1), (e + 2, m + 2), (e + 2, m - 2)], closed=True, r=0.5), name="lens"), wire("a", (S(n, 5.5, 6.5), m - k), (S(n, 5.5, 6.5), m + k), acc=True, join=("b",)), wire("b", (S(n, 5.5, 6.5) - k, m), (S(n, 5.5, 6.5) + k, m), acc=True, join=("a",))]


@glyph("TextFontSizeOff", "one size of letters", styles=RA, offcentre=True)
def sizeoff(n):
    from glyphs2 import struck
    e = n - 1.5
    a, b, h = S(n, (6.5, 14.5, 8.5), (7.5, 18.5, 11.5))
    m = S(n, 11.5, 14.5)
    t = S(n, 10.5, 13.5)
    q = S(n, 3.5, 4.5)
    return struck([wire("top", (a, 1.5), (b, 1.5), join=("stem",)), wire("stem", (m, 1.5), (m, h), join=("top",)), wire("top1", (1.5, t), (2 * q - 1.5, t), join=("stem1",)), wire("stem1", (q, t), (q, e), join=("top1",))], n)
