"""The second part of the set: hands, heads and faces, the eighty-fourth batch."""
import math

from core import Part, Path, poly
from glyphs2 import S, cut_back
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_nodes import wire


@glyph("Planet", "a planet", styles=RA)
def planet(n):
    c, r = n / 2, S(n, 3.5, 4.5)
    a, b = S(n, (8.69, 3), (11.31, 4))                  # the ring is an ellipse at 45 degrees that fills the live area
    parts = [ring(c, c, r, "ball")]
    for i, u in enumerate((1, -1)):
        ts = [t for t in range(-90, 91) if math.hypot(a * math.cos(math.radians(t)), b * math.sin(math.radians(t))) >= r + 2.1]
        t0, t1 = math.radians(ts[0]), math.radians(ts[-1])
        q = (t1 - t0) / 4
        k = 4 / 3 * math.tan(q / 4)

        def at(x, y):
            return c + u * (x - y) * math.sqrt(0.5), c - u * (x + y) * math.sqrt(0.5)
        d = Path().M(*at(a * math.cos(t0), b * math.sin(t0)))
        for j in range(4):
            p, z = t0 + j * q, t0 + (j + 1) * q
            d.C(*at(a * (math.cos(p) - k * math.sin(p)), b * (math.sin(p) + k * math.cos(p))), *at(a * (math.cos(z) + k * math.sin(z)), b * (math.sin(z) - k * math.cos(z))), *at(a * math.cos(z), b * math.sin(z)))
        parts.append(Part(d.s(), name=f"ring{i}", acc=True))
    return parts


@glyph("PersonHeadHint", "someone may be here", styles=RA)
def hinted(n):
    c = n / 2
    r = S(n, 3.5, 4.5)
    y = S(n, 11.5, 14.5)
    e = n - 1.5
    return [ring(c, 1.5 + r, r, "face"), Part(poly([(1.5, e), (1.5, y), (S(n, 3.5, 4.5), y)], r=1.0), name="h0", acc=True), wire("dash", (S(n, 6.5, 7.5), y), (S(n, 9.5, 12.5), y), acc=True), Part(poly([(S(n, 12.5, 15.5), y), (e, y), (e, e)], r=1.0), name="h2", acc=True)]


@glyph("TextProofingToolsZi", "check the spelling of other scripts", styles=RA, offcentre=True)
def zi(n):
    c = S(n, 6.5, 8.5)
    e = S(n, 11.5, 15.5)
    return cut_back([wire("hat", (S(n, 3.5, 4.5), 1.5), (S(n, 9.5, 12.5), 1.5), join=("fall",)), wire("fall", (S(n, 9.5, 12.5), 1.5), (c, S(n, 4.5, 5.5)), join=("hat", "stem")), Part(poly([(c, S(n, 4.5, 5.5)), (c, S(n, 12.5, 15.5)), (c - 2, S(n, 12.5, 15.5))], r=1.0), name="stem", join=("fall", "bar")), wire("bar", (1.5, S(n, 7.5, 9.5)), (e, S(n, 7.5, 9.5)), join=("stem",))], mark(n, "check"), tidy=True)
