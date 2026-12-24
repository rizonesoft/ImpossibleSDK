"""The second part of the set: vehicles, faces, places and tools, the fifty-third batch."""
import glyphs2
from core import Part, Path, arc, circle, poly, rrect
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_mixed import dot
from more_nodes import wire


def ring(x, y, r, name, **kw):
    return Part(circle(x, y, r), name=name, closed=True, **kw)


def frame(n, *join):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0, join=join)


def corners(n):
    e, k = n - 1.5, S(n, 3, 4)
    return [Part(poly([(u, v + s * k), (u, v), (u + t * k, v)], r=1.0), name=f"corner{i}", acc=True) for i, (u, v, t, s) in enumerate(((1.5, 1.5, 1, 1), (e, 1.5, -1, 1), (1.5, e, 1, -1), (e, e, -1, -1)))]


@glyph("ScanCamera", "scan with the camera", styles=RA)
def scancamera(n):
    a, t, b = S(n, (4.5, 6.5, 11.5), (4.5, 7.5, 14.5))
    c = n / 2
    k = S(n, 1, 1.5)
    return corners(n) + [Part(poly([(a, t), (c - 2 * k, t), (c - k, t - S(n, 1, 2)), (c + k, t - S(n, 1, 2)), (c + 2 * k, t), (n - a, t), (n - a, b), (a, b)], closed=True, r=0.5), name="body", closed=True), dot(c, (t + b) / 2, S(n, 1, 2), "lens")]


@glyph("VehicleCab", "a taxi", styles=RA)
def cab(n):
    c, e = n / 2, n - 1.5
    parts = [glyphs2.copy_part(p) for p in glyphs2.GLYPHS["Car"]["raw"](n)]
    return glyphs2.moved(parts, 0, 1) + [sq((c - 2, S(n, 1, 2), c + 2, S(n, 3, 4)), "sign", acc=True)]


@glyph("WheelchairAccess", "a way in for wheelchairs", styles=RA, offcentre=True)
def wheelchair(n):
    x = S(n, 6.5, 8.5)
    return [dot(x, 2.5, 1.5, "head"), Part(poly(S(n, [(x, 5.5), (x, 9.5), (10.5, 9.5), (12.5, 14.5), (14.5, 14.5)], [(x, 5.5), (x, 11.5), (13.5, 11.5), (16.0, 18.5), (18.5, 18.5)]), r=0.5), name="body"),
            Part(arc(x, S(n, 10.5, 12.5), S(n, 4, 6), S(n, 65, 60), S(n, 235, 240)), name="wheel", acc=True)]


@glyph("AnimalDog", "a dog", styles=RA)
def dog(n):
    c, e = n / 2, n - 1.5
    a = S(n, 4.5, 5.5)
    return [Part(poly([(a, S(n, 9.5, 12.5)), (a, S(n, 2.5, 3.5)), (n - a, S(n, 2.5, 3.5)), (n - a, S(n, 9.5, 12.5)), (n - a - S(n, 1.5, 2), e), (a + S(n, 1.5, 2), e)], closed=True, r=S(n, 1.5, 2)), name="head", closed=True, join=("ear0", "ear1")),
            *[Part(poly([(c + s * (c - a), S(n, 2.5, 3.5)), (c + s * (c - 2.5), S(n, 1.5, 2.5)), (c + s * (c - 1.5), S(n, 8.5, 10.5)), (c + s * (c - a), S(n, 8.5, 10.5))], r=0.75), name=f"ear{i}", acc=True, join=("head",)) for i, s in enumerate((-1, 1))],
            *[sq((c + s * 2 - (0 if s > 0 else 0) - (0 if s < 0 else 1) , S(n, 6, 7), c + s * 2 + (1 if s < 0 else 0), S(n, 7, 8)), f"eye{i}") for i, s in enumerate((-1, 1))], Part(rrect(c - 1, S(n, 10, 12), c + 1, S(n, 12, 14), 0.75), role="solid", name="nose")]


@glyph("AnimalRabbit", "a rabbit", styles=RA)
def rabbit(n):
    c = n / 2
    y, r = S(n, (10, 4.5), (13, 5.5))
    a, b, h = S(n, (2, 4, 6), (2, 5, 8))
    return [ring(c, y, r, "head", join=("ear0", "ear1")), *[Part(rrect(min(c + s * a, c + s * b), 1, max(c + s * a, c + s * b), h, 1.0), role="solid", name=f"ear{i}", acc=True, gap=True) for i, s in enumerate((-1, 1))],
            *[sq(b, f"eye{i}") for i, b in enumerate(S(n, ((6, 9, 7, 11), (9, 9, 10, 11)), ((7, 11, 8, 13), (12, 11, 13, 13))))]]


@glyph("DocumentFlowchart", "a page with a flow chart", styles=RA)
def flowpage(n):
    a = S(n, 2.5, 3.5)
    x, u, v, y0, y1, y2 = S(n, (7.5, 5.5, 9.5, 6, 8.5, 10), (9.5, 6.5, 12.5, 7, 9.5, 12))
    names = ("top", "stem", "post", "left", "right")
    return [bx((a, 1.5, n - a, n - 1.5), "page", 1.0), sq((x - 1.5, y0 - S(n, 2, 3), x + 1.5, y0), "top", acc=True, join=names), Part(poly([(u, y2), (u, y1), (v, y1), (v, y2)]), name="stem", acc=True, join=names),
            wire("post", (x, y0), (x, y1), acc=True, join=names), *[sq((k - 1.5, y2, k + 1.5, y2 + S(n, 2, 3)), name, acc=True, join=names) for k, name in ((u, "left"), (v, "right"))]]


@glyph("TimeAndWeather", "time and weather", styles=RA)
def timeweather(n):
    x, r = S(n, (6, 4.5), (7.5, 6))
    e = n - 1.5
    cloud = S(n, "M8.5 14.5A2 2 0 0 1 8.5 10.5A2.5 2.5 0 0 1 13 10.5A2 2 0 0 1 12.5 14.5Z", "M10.5 18.5A2.5 2.5 0 0 1 10.5 13.5A3.2 3.2 0 0 1 16.2 13.5A2.5 2.5 0 0 1 16 18.5Z")
    return [ring(x, x, r, "clock"), Part(poly(S(n, [(5.5, 3.5), (5.5, 6.5), (7.5, 6.5)], [(7.5, 4.5), (7.5, 7.5), (9.5, 7.5)])), name="hands"), Part(cloud, name="cloud", acc=True, closed=True, gap=True)]


@glyph("Engine", "an engine", styles=RA)
def engine(n):
    pts = S(n, [(4.5, 5.5), (10.5, 5.5), (11.5, 7.5), (14.5, 7.5), (14.5, 12.5), (11.5, 12.5), (10.5, 13.5), (6.5, 13.5), (4.5, 11.5)], [(5.5, 6.5), (13.5, 6.5), (15.5, 9.5), (18.5, 9.5), (18.5, 15.5), (15.5, 15.5), (14.5, 16.5), (8.5, 16.5), (5.5, 13.5)])
    top, x, y = S(n, ((5.5, 9.5, 2.5), 7.5, 5.5), ((6.5, 12.5, 3.5), 9.5, 6.5))
    names = ("block", "stem", "cap", "arm", "plate")
    m = S(n, 8.5, 10.5)
    return [Part(poly(pts, closed=True, r=0.5), name="block", closed=True, join=names), wire("cap", (top[0], top[2]), (top[1], top[2]), acc=True, join=names), wire("stem", (x, top[2]), (x, y), acc=True, join=names),
            wire("arm", (1.5, m), (S(n, 4.5, 5.5), m), join=names), wire("plate", (1.5, m - S(n, 2, 3)), (1.5, m + S(n, 2, 3)), join=names)]


@glyph("Microscope", "a microscope", styles=RA)
def microscope(n):
    e = n - 1.5
    names = ("foot", "arm", "stage", "tube", "eye")
    x0, x1, y0, y1 = S(n, (4.5, 7.5, 3.5, 9.5), (5.5, 9.5, 3.5, 12.5))
    r = S(n, 5, 6.5)
    m = S(n, 5.5, 5.5)
    return [wire("foot", (S(n, 2.5, 2.5), e), (e, e), join=names), Part(Path().M(x1, m).A(S(n, 4.5, 6.5), x1, e, ry=(e - m) / 2).s(), name="arm", join=names),
            bx((x0, S(n, 1.5, 1.5), x1, S(n, 8.5, 10.5)), "tube", 0.5, acc=True, join=names), wire("stage", (S(n, 2.5, 3.5), S(n, 11.5, 14.5)), (S(n, 8.5, 11.5), S(n, 11.5, 14.5)))]


@glyph("TableCalculator", "a table that calculates", styles=RA)
def tablecalc(n):
    e = n - 1.5
    a = S(n, 5.5, 6.5)
    names = ("frame", "col", "row")
    c = S(n, 10.5, 12.5)
    return [frame(n, *names), wire("row", (1.5, a), (e, a), join=names), wire("col", (a, 1.5), (a, e), join=names), wire("equals0", (c - 2, c - 1), (c + 2, c - 1), acc=True), wire("equals1", (c - 2, c + 1), (c + 2, c + 1), acc=True)]


@glyph("Teaching", "someone who teaches", styles=RA)
def teaching(n):
    e = n - 1.5
    x, y, r = S(n, (4, 8, 1.5), (5.5, 8.5, 2))
    return [Part(poly(S(n, [(3.5, 3.5), (3.5, 1.5), (14.5, 1.5), (14.5, 10.5), (10.5, 10.5)], [(4.5, 4.5), (4.5, 1.5), (18.5, 1.5), (18.5, 13.5), (12.5, 13.5)]), r=0.75), name="board", acc=True), wire("line0", *S(n, ((8.5, 4.5), (11.5, 4.5)), ((9.5, 5.5), (15.5, 5.5))), acc=True), wire("line1", *S(n, ((8.5, 7.5), (11.5, 7.5)), ((9.5, 9.5), (15.5, 9.5))), acc=True),
            ring(x, y, r, "head"), Part(S(n, "M1.5 14.5V13.5A2 2 0 0 1 3.5 11.5H4.5A2 2 0 0 1 6.5 13.5V14.5Z", "M1.5 18.5V15.5A3 3 0 0 1 4.5 12.5H6.5A3 3 0 0 1 9.5 15.5V18.5Z"), name="body", closed=True)]


@glyph("LockMultiple", "several locks", styles=RA)
def locks(n):
    e = n - 1.5
    b = S(n, (1.5, 7.5, 9.5, 14.5), (1.5, 8.5, 12.5, 18.5))
    c, r = (b[0] + b[2]) / 2, S(n, 2, 2.5)
    x = S(n, 5.5, 7)
    return [bx(b, "case", 1.0, join=("bow",)), Part(Path().M(c - r, b[1]).V(S(n, 5.5, 6)).A(r, c + r, S(n, 5.5, 6)).V(b[1]).s(), name="bow", join=("case",)), sq((S(n, 5, 6), S(n, 10, 12), S(n, 6, 8), S(n, 12, 15)), "keyhole"),
            Part(poly(S(n, [(9.5, 1.5), (11.5, 1.5), (11.5, 5.5), (12.5, 5.5), (12.5, 12.5)][2:], [(14.5, 6.5), (15.5, 6.5), (15.5, 16.5)]), r=0.0), name="behind", acc=True)][:3] + [Part(poly(S(n, [(11.5, 5.5), (14.5, 5.5), (14.5, 12.5), (11.5, 12.5)], [(14.5, 6.5), (18.5, 6.5), (18.5, 16.5), (14.5, 16.5)]), r=1.0), name="case2", acc=True, join=("bow2",)),
            Part(Path().M(S(n, 9.5, 11.5), S(n, 1.5, 1.5)).A(S(n, 3, 4), S(n, 12.5, 15.5), S(n, 4.5, 5.5)).V(S(n, 5.5, 6.5)).s(), name="bow2", acc=True, join=("case2",))]


@glyph("StreetHome", "a house on a street", styles=RA)
def streethome(n):
    e = n - 1.5
    x0, x1, t = S(n, (1.5, 9.5, 6.5), (1.5, 11.5, 8.5))
    c = (x0 + x1) / 2
    k = S(n, 4, 5)
    return [Part(poly([(x0, e - 3), (x0, t), (c, t - k), (x1, t), (x1, e - 3)], closed=True, r={0: 0.5, 4: 0.5}), name="house", closed=True), wire("street", (1.5, e), (e, e), join=("post",)),
            wire("post", (S(n, 13.5, 16.5), S(n, 5.5, 5.5)), (S(n, 13.5, 16.5), e), join=("street", "lamp")), dot(S(n, 13.5, 16.5), 3.5, 1.5, "lamp", acc=True, join=("post",))]


@glyph("PersonBoard", "someone in front of a board", styles=RA)
def personboard(n):
    e, c = n - 1.5, n / 2
    y, r = S(n, (7, 1.5), (9, 2.5))
    w = S(n, 3, 4)
    t = S(n, 10.5, 13.5)
    return [Part(poly([(S(n, 3.5, 4.5), S(n, 11.5, 14.5)), (1.5, S(n, 11.5, 14.5)), (1.5, 2.5), (e, 2.5), (e, S(n, 11.5, 14.5)), (n - S(n, 3.5, 4.5), S(n, 11.5, 14.5))], r=1.0), name="board", acc=True), ring(c, y, r, "head"),
            Part(Path().M(c - w + 0.5, e).V(t + 2).A(2, c - w + 2.5, t).H(c + w - 2.5).A(2, c + w - 0.5, t + 2).V(e).Z().s(), name="body", closed=True)]


@glyph("ColorBackground", "the colour behind", styles=RA)
def colourbehind(n):
    e, c = n - 1.5, n / 2
    k = S(n, 3, 4)
    return [frame(n), Part(Path().M(c, S(n, 3.5, 4)).C(c + 0.6, S(n, 5.5, 6.5), c + k, S(n, 7, 8.5), c + k, S(n, 9.5, 12)).A(k, c - k, S(n, 9.5, 12)).C(c - k, S(n, 7, 8.5), c - 0.6, S(n, 5.5, 6.5), c, S(n, 3.5, 4)).Z().s(), role="solid", name="drop", acc=True)]
