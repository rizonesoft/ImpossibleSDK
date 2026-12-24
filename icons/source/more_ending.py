"""The second part of the set: more hands, rubbish that comes back and flags, the ninety-sixth batch."""

from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire


@glyph("BinRecycleFull", "a full bin for what is used again", styles=RA)
def fullbin(n):
    e = n - 1.5
    a, b, y = S(n, (2.5, 13.5, 5.5), (3.5, 16.5, 6.5))
    c = S(n, 7.5, 9.5)
    k = S(n, 2, 3)
    m = S(n, 8.5, 9.5)
    return [Part(poly([(a, y), (a + 1, e), (b - 1, e), (b, y)], r=0.5), name="bin", join=("rim",)), wire("rim", (1.5, y), (e, y), join=("bin",)), dot(S(n, 5, 6), S(n, 2, 3), S(n, 1, 2), "a"), sq(S(n, (8, 1, 11, 4), (10, 1, 14, 5)), "b", r=0.5),
            wire("shaft", (c, S(n, 8, 9) + 0.5), (c, S(n, 12.5, 16.5)), acc=True, join=("tip",)), Part(poly([(c - k, m + k), (c, m), (c + k, m + k)]), name="tip", acc=True, join=("shaft",))]


@glyph("FlagPrideProgress", "the progress pride flag", styles=RA)
def progress(n):
    e = n - 1.5
    a = S(n, 3.5, 4.5)
    k = S(n, 4, 6)
    m = S(n, 5.5, 7.5)
    ys = S(n, (1.5, 5.5, 9.5), (1.5, 5.5, 9.5, 13.5))
    out = [wire("pole", (1.5, 1.5), (1.5, e)), Part(poly([(a, m - k), (a + k, m), (a, m + k)]), name="fly", acc=True)]
    for i, y in enumerate(ys):
        x = a + k - abs(y - m) + S(n, 2.0, 2.0)
        out.append(wire(f"s{i}", (x, y), (e, y)))
    return out


@glyph("FlagPrideIntersexInclusiveProgress", "the pride flag that includes intersex people", styles=RA)
def inclusive(n):
    e = n - 1.5
    m, k = S(n, (7.5, 6), (9.5, 8))
    return [Part(poly([(3.5, m - k), (3.5 + k, m), (3.5, m + k)]), name="fly"), ring(S(n, 3.5, 4.5), m, 2, "ring", acc=True)] + [wire(f"s{i}", (3.5 + k - abs(y - m) + 3, y), (e, y), join=("edge",)) for i, y in enumerate((m - k, m, m + k))] + [wire("edge", (e, m - k), (e, m + k), join=("s0", "s1", "s2"))]


@glyph("HeadphonesConvertible", "headphones that change", styles=RA, offcentre=True)
def convertphones(n):
    y, x1 = S(n, (7.5, 12.5), (9.5, 15.5))
    r = (x1 - 1.5) / 2
    e = S(n, 12, 15)
    w = S(n, 3, 4)
    return cut_back([Part(Path().M(1.5, y).V(1.5 + r).A(r, x1, 1.5 + r).V(y).s(), name="band", join=("cup0", "cup1")), sq((1, y - 0.5, 1 + w, e), "cup0", r=0.5, join=("band",)), sq((x1 + 0.5 - w, y - 0.5, x1 + 0.5, e), "cup1", r=0.5, join=("band",))], mark(n, "swap"), tidy=True)


@glyph("GlobeVideo", "a film from the web", styles=RA, offcentre=True)
def webcam(n):
    c, r = S(n, 7, 9), S(n, 5.5, 7.5)
    y0, y1 = S(n, (10.5, 14.5), (13.5, 18.5))
    a, b = S(n, (6.5, 11.5), (8.5, 14.5))
    e = n - 1
    q = S(n, 3, 4)
    cam = [bx((a, y0, b, y1), "camera", 1.0, acc=True, join=("lens",)), Part(poly([(b + 1.5, (y0 + y1) / 2), (e, y0 + 0.5), (e, y1 - 0.5)], closed=True), role="solid", name="lens", acc=True, join=("camera",))]
    m = c - 0.5
    way = Path().M(m, c - r).C(m - q, c - r / 2, m - q, c + r / 4, m - q / 2 - 0.5, c + r - 2.5)
    return cut_back([ring(c, c, r, "globe", join=("way", "line")), wire("line", (c - r, m), (c + r, m), join=("globe", "way")), Part(way.s(), name="way", join=("globe", "line"))], cam, tidy=True)


@glyph("AttachArrowRight", "attach and send", styles=RA, offcentre=True, mirror=True)
def clipon(n):
    a, b, m, y = S(n, (1.5, 7.5, 5.5, 10.5), (2.5, 10.5, 7.5, 14.5))
    r, q = (b - a) / 2, (m - a) / 2
    return cut_back([Part(Path().M(a, y).V(1.5 + r).A(r, b, 1.5 + r).V(y - 1).s(), name="outer", join=("inner",)), Part(Path().M(m, S(n, 5.5, 6.5)).V(y).C(m, y + q * 1.33, a, y + q * 1.33, a, y).s(), name="inner", join=("outer",))], mark(n, "right"), tidy=True)


@glyph("ChatArrowBackDown", "answer below", styles=RA, offcentre=True, mirror=True)
def answer(n):
    y = S(n, 9.5, 12.5)
    x, z, k = S(n, (13.5, 12.5, 2), (17.5, 15.5, 3))
    w = S(n, 6.5, 8.5)
    arrow = [Part(poly([(x, S(n, 7.5, 9.5)), (x, z), (w, z)], r=1.0), name="way", acc=True, join=("tip",)), Part(poly([(w + k, z - k), (w, z), (w + k, z + k)]), name="tip", acc=True, join=("way",))]
    return cut_back([bx((1.5, 1.5, S(n, 13.5, 17.5), y), "talk", 1.0)], arrow, tidy=True)
