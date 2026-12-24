"""The second part of the set: things of the house, the lab and the desk, the forty-fifth batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx, sq
from more import R, glyph
from more_arrows import RA
from more_nodes import wire


@glyph("UsbStick", "a memory stick", styles=RA)
def stick(n):
    x, y = S(n, (3.5, 6.5), (4.5, 7.5))
    m, e = x + 1, n - 1.5
    pins = S(n, ((6, 7), (9, 10)), ((7, 9), (11, 13)))
    return [bx((x, y, n - x, e), "case", 1.0, join=("plug",)), Part(poly([(m, y), (m, 1.5), (n - m, 1.5), (n - m, y)], r=0.25), name="plug", join=("case",)),
            *[sq((a, 3, b, 5), f"pin{i}", acc=True, inner=True) for i, (a, b) in enumerate(pins)]]


@glyph("Molecule", "a molecule, atoms that hold together", styles=RA)
def molecule(n):
    c, r, q = n / 2, S(n, 2.5, 3.5), 1.5
    a, b = S(n, (3, 13), (3, 17))
    k = r * 0.7071
    out = [Part(circle(c, c, r), name="atom", join=("bond0", "bond1", "bond2"))]
    for i, (x, y, u, v) in enumerate(((a, a, -1, -1), (b, a, 1, -1), (a, b, -1, 1))):
        d = q * 0.7071
        out += [Part(circle(x, y, q), name=f"small{i}", acc=True, join=(f"bond{i}",)), wire(f"bond{i}", (c + u * k, c + v * k), (x - u * d, y - v * d), join=("atom", f"small{i}"))]
    return out


@glyph("Timeline", "a line of time with what happened", styles=RA)
def timeline(n):
    y, r = S(n, 8, 10), 2
    xs = S(n, (3, 13), (4, 16))
    c = n / 2
    return [*[Part(circle(x, y, r), role="solid", name=f"stop{i}", acc=True) for i, x in enumerate(xs)], wire("line", (xs[0] + 3.5, y - 0.5), (xs[1] - 3.5, y - 0.5)),
            wire("note0", (1.5, S(n, 3.5, 4.5)), (S(n, 6.5, 8.5), S(n, 3.5, 4.5))), wire("note1", (n - S(n, 6.5, 8.5), S(n, 12.5, 15.5)), (n - 1.5, S(n, 12.5, 15.5)))]


@glyph("BeakerEmpty", "an empty flask", styles=R)
def flask(n):
    c, y, b = S(n, (8, 6.5, 14.5), (10, 7.5, 18.5))
    m = 2.5
    w = S(n, 5.5, 7.5)
    return [wire("rim", (c - m - 1, 1.5), (c + m + 1, 1.5), join=("glass",)), Part(poly([(c - m, 1.5), (c - m, y), (c - w, b), (c + w, b), (c + m, y), (c + m, 1.5)], r=1.0), name="glass", join=("rim",))]


@glyph("Fax", "send a page over the phone line", styles=RA)
def fax(n):
    y, b, x = S(n, (5.5, 13.5, 4.5), (7.5, 17.5, 5.5))
    e = n - 1.5
    return [bx((1.5, y, e, b), "machine", 1.0, join=("page",)), Part(poly([(x + 3, y), (x + 3, 1.5), (e - 2, 1.5), (e - 2, y)], r=0.25), name="page", join=("machine",)), wire("print", *S(n, ((9.5, 3.5), (10.5, 3.5)), ((11.5, 3.5), (13.5, 3.5)))),
            wire("receiver", (x, y), (x, b), join=("machine",)), *[sq((u, v, u + 2, v + 2), f"key{u}{v}", acc=True, inner=True) for u in S(n, (7, 10), (9, 13)) for v in S(n, (7, 10), (10, 13))]]
