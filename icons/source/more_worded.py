"""The second part of the set: words, tables, weather and more grounds under a mark, the seventy-first batch."""
from core import Part, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire
from more_pairings import frame, under
from more_silent import quiet
from more_sparks import someone, sparkle


@glyph("ShiftsDay", "work by day", styles=RA)
def day(n):
    c, r = S(n, (8, 2), (10, 2))
    e = n - 1.5
    out = [bx((1.5, 1.5, e, e), "frame", 1.0), dot(c, c, r, "sun", acc=True)]
    d0, d1 = S(n, (4, 5), (4, 5))
    for i, (u, v) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
        x0, x1 = (c - 1, c + 1) if v else sorted((c + u * d0, c + u * d1))
        y0, y1 = (c - 1, c + 1) if u else sorted((c + v * d0, c + v * d1))
        out.append(sq((x0, y0, x1, y1), f"ray{i}", acc=True))
    return out


@glyph("TextProofingToolsAbc", "check the words", styles=RA)
def proofing(n):
    y0, y1, m, a, b = S(n, (1.5, 7.5, 5.5, 2.5, 6.5), (1.5, 9.5, 6.5, 2.5, 7.5))
    x0, x1 = S(n, (9.5, 13.5), (11.5, 16.5))
    c, y = S(n, (7.5, 14.5), (8.5, 18.5))
    return [Part(poly([(a, y1), (a, y0), (b, y0), (b, y1)], r={1: 1.5, 2: 1.5}), name="a", join=("bar",)), wire("bar", (a, m), (b, m), join=("a",)),
            Part(poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], closed=True, r={1: 1.5, 2: 1.5}), name="b", join=("waist",)), wire("waist", (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2), join=("b",)),
            wire("tick", (c - S(n, 2, 3), y - S(n, 2, 3)), (c, y), (c + S(n, 4, 5), y - S(n, 4, 5)), acc=True)]


@glyph("TableCellCrossBrush", "take the look of a cell", styles=RA)
def crosscell(n):
    e = n - 1.5
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    return [wire("row0", (1.5, a), (e, a), join=("col0", "col1")), wire("row1", (1.5, b), (S(n, 6.5, 8.5), b), join=("col0",)), wire("col0", (a, 1.5), (a, e), join=("row0", "row1")), wire("col1", (b, 1.5), (b, S(n, 6.5, 8.5)), join=("row0",)),
            Part(poly(S(n, [(14.5, 8.5), (10.5, 12.5)], [(18.5, 10.5), (13.5, 15.5)])), name="stick", acc=True, join=("tip",)), sq(S(n, (8, 12, 11, 15), (10, 15, 14, 19)), "tip", acc=True, r=1.0, join=("stick",))]


@glyph("ColorLineAccent", "the colour of the line", styles=RA)
def colourline(n):
    e = S(n, 11.5, 14.5)
    k = S(n, 2, 3)
    x = S(n, 13.5, 17.5)
    y = S(n, 9.5, 12.5)
    return [Part(poly([(S(n, 3.5, 3.5), y), (S(n, 3.5, 3.5), y - k), (x - 1 - k, 1.5), (x - 1, 1.5 + k), (S(n, 3.5, 3.5) + k, y)], closed=True, r={2: 0.5, 3: 0.5}), name="pencil"), sq((1, n - S(n, 4, 5), n - 1, n - 1), "colour", acc=True, r=0.5)]


@glyph("ColorBackgroundAccent", "the colour behind", styles=RA)
def colourback(n):
    e = n - 1.5
    a, b, y0, y1, m = S(n, (5.5, 10.5, 3.5, 9.5, 7.5), (6.5, 13.5, 4.5, 11.5, 9.5))
    return [Part(poly([(a, y1), (a, y0), (b, y0), (b, y1)], r={1: 2.0, 2: 2.0}), name="a", join=("bar",)), wire("bar", (a, m), (b, m), join=("a",)), sq((1, S(n, 11, 14), n - 1, n - 1), "colour", acc=True, r=0.5),
            Part(poly([(1.5, y1), (1.5, 1.5), (S(n, 3.5, 4.5) - 0, 1.5)], r=1.0), name="edge0"), Part(poly([(e - S(n, 2, 3), 1.5), (e, 1.5), (e, y1)], r=1.0), name="edge1")]


@glyph("LiveOff", "live: off", styles=RA, offcentre=True)
def liveoff(n):
    from glyphs2 import struck
    c = n / 2
    r0, r1 = S(n, (3.5, 6.5), (4.5, 8.5))
    return struck([Part(arc(c, c, r1, 280, 350), name="far0"), Part(arc(c, c, r0, 280, 350), name="near0"), Part(arc(c, c, r1, 100, 170), name="far1"), Part(arc(c, c, r0, 100, 170), name="near1")], n)


@quiet("WindowAdOff", "advertisements: off")
def adoff(n):
    y = S(n, 4.5, 5.5)
    e = n - 1.5
    return [bx((1.5, 1.5, e, e), "window", 1.0), sq(S(n, (10, 4, 12, 7), (12, 5, 15, 9)), "picture"), wire("line0", (S(n, 4.5, 4.5), S(n, 9.5, 12.5)), (S(n, 6.5, 7.5), S(n, 9.5, 12.5))), wire("line1", (4.5, S(n, 11.5, 15.5)), (S(n, 8.5, 11.5), S(n, 11.5, 15.5)))]


@quiet("TranslateOff", "translation: off")
def translate(n):
    e = n - 1.5
    w, h = S(n, (4, 5), (5, 7))
    y = e - S(n, 2, 3)
    a, b, m = S(n, (8.5, 14.5, 11.5), (10.5, 18.5, 14.5))
    return [Part(poly([(1.5, e), (1.5, e - h), (1.5 + w, e - h), (1.5 + w, e)], r={1: 1.5, 2: 1.5}), name="a", join=("bar",)), wire("bar", (1.5, y), (1.5 + w, y), join=("a",)),
            wire("top", (a, 2.5), (b, 2.5), join=("stem",)), wire("stem", (m, 1.5), (m, 2.5), join=("top",)), wire("leg", (b - 1, 2.5), (b - S(n, 2, 3) - 1, S(n, 4.5, 5.5)), join=("top",))]


@glyph("PeopleCommunication", "people who talk", styles=RA)
def talkers(n):
    a, b, w, y = S(n, (4.5, 11.5, 5, 9), (5, 15, 8, 11))
    out = []
    for i, x in enumerate((a, b)):
        p = someone(n, x, y, w, n - 1)
        for q in p:
            q.name += str(i)
            q.acc = False
        out += p
    x0, x1, y1, t = S(n, (3.5, 12.5, 5.5, 7.5), (4.5, 15.5, 6.5, 9.5))
    return out + [Part(poly([(x0, 1.5), (x1, 1.5), (x1, y1), (t + S(n, 2, 2), y1), (t, y1 + S(n, 2, 2)), (t, y1), (x0, y1)], closed=True, r={0: 1.0, 1: 1.0, 2: 1.0, 6: 1.0}), name="talk", acc=True)]


@under("VideoClipOptimize", "sparkle", "make the clip better")
def optimize(n):
    y0, y1 = S(n, (1.5, 12.5), (2.5, 15.5))
    a, b, c, m = S(n, (5.5, 9, 4, 6.5), (6.5, 11, 5, 8.5))
    return [bx((1.5, y0, n - 1.5, y1), "film", 1.0), Part(poly([(a, c), (b + 0.5, m), (a, 2 * m - c)], closed=True), role="solid", name="play")]


@under("VehicleCarProfileClock", "clock", "when the car comes")
def car(n):
    e = S(n, 14.5, 18.5)
    y, t, b = S(n, (5.5, 1.5, 9.5), (7.5, 2.5, 12.5))
    r = S(n, 1.5, 1.5)
    return [Part(poly([(1.5, b), (1.5, y), (S(n, 3.5, 4.5), y), (S(n, 5.5, 7.5), t), (S(n, 10.5, 13.5), t), (S(n, 12.5, 16.5), y), (e, y + 1), (e, b)], r=0.75), name="car", join=("glass",)), wire("glass", (S(n, 3.5, 4.5), y), (S(n, 12.5, 16.5), y), join=("car",)), dot(S(n, 4.5, 5.5), b + S(n, 1, 1), r, "wheel")]


@under("ImageStyleGuide", "brush", "the look of the pictures")
def style(n):
    e = n - 1.5
    a, b, c = S(n, (6.5, 9.5, 10.5), (8.5, 11.5, 12.5))
    k = S(n, 3, 4)
    return [bx((1.5, 1.5, e, c), "picture", 1.0, join=("hill",)), Part(poly([(1.5, c - S(n, 1, 1)), (1.5 + k, c - S(n, 1, 1) - k), (1.5 + 2 * k, c - S(n, 1, 1))]), name="hill", join=("picture",)), dot(S(n, 11, 14), S(n, 5, 6), S(n, 1.0, 1.0), "sun"), wire("text", (1.5, e), (S(n, 5.5, 7.5), e))]


@under("GavelProhibited", "ban", "no judgement here")
def gavel(n):
    a, b, y0, y1 = S(n, (3.5, 8.5, 2.5, 5.5), (3.5, 11.5, 3.5, 7.5))
    c = S(n, 5.5, 7.5)
    return [bx((a, y0, b, y1), "hammer", 0.5, join=("face0", "face1", "grip")), wire("face0", (a - 1, 1.5), (a - 1, y1 + 1)), wire("face1", (b + 1, 1.5), (b + 1, y1 + 1)), wire("grip", (c, y1), (c, n - 1.5), join=("hammer",))]


@under("BugProhibited", "ban", "no faults here")
def bug(n):
    a, b, y0, y1 = S(n, (4.5, 10.5, 5.5, 13.5), (5.5, 13.5, 6.5, 17.5))
    c = (a + b) / 2
    ys = S(n, (7.5, 10.5), (9.5, 13.5))
    k, h = S(n, (2, 1), (2, 1))
    return [bx((a, y0, b, y1), "body", S(n, 2.5, 3.0), join=("back",)), wire("back", (c, y0), (c, y1), join=("body",)), wire("horn0", (c - k - h, 1.5), (c - k, 1.5 + h)), wire("horn1", (c + k + h, 1.5), (c + k, 1.5 + h))] + [
        sq((1, y - 0.5, a - 0.5, y + 0.5), f"left{i}") for i, y in enumerate(ys)] + [sq((b + 0.5, y - 0.5, n - S(n, 2, 3), y + 0.5), f"right{i}") for i, y in enumerate(ys)]


@under("CalligraphyPenCheckmark", "check", "a signature that is right")
def nib(n):
    c, e = S(n, (6.5, 13.5), (8.5, 17.5))
    y = S(n, 5.5, 7.5)
    k = S(n, 4, 5)
    return [Part(poly([(c - 2, 1.5), (c + 2, 1.5), (c + k, y), (c, e), (c - k, y)], closed=True, r=0.5), name="nib", join=("slit",)), dot(c, S(n, 6.5, 8.5), S(n, 1.5, 1.5), "eye", join=("slit",)), wire("slit", (c, S(n, 7.5, 9.5)), (c, e), join=("nib", "eye"))]
