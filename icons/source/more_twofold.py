"""The second part of the set: food, places and what goes on a cable, the seventy-eighth batch."""
from core import Part, poly
from glyphs2 import S, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire


@glyph("FoodGrains", "grain", styles=RA)
def grain(n):
    c = n / 2 - 0.5
    k = S(n, 3, 4)
    ys = S(n, (5.5, 8.5, 11.5), (7.5, 11.5, 15.5))
    return [wire(f"stalk{i}", (c, y + 1), (c, (ys + (n - 0.5,))[i + 1] - 1), join=(f"ear{i}", f"ear{i + 1}")) for i, y in enumerate(ys)] + [Part(poly([(c - k, y - k), (c, y), (c + k, y - k)]), name=f"ear{i}", acc=True, join=(f"stalk{i}", f"stalk{i - 1}")) for i, y in enumerate(ys)] + [wire("top", (c, 1.5), (c, S(n, 2.5, 3.5)), acc=True)]


@glyph("SendBeaker", "send the test", styles=RA, offcentre=True, mirror=True)
def sendtest(n):
    a, b, e, y = S(n, (5.5, 9.5, 14.5, 6.5), (6.5, 11.5, 18.5, 8.5))
    return cut_back([Part(poly([(a, 1.5), (a, y), (1.5, e), (S(n, 13.5, 16.5), e), (b, y), (b, 1.5)], r={2: 1.0, 3: 1.0}), name="flask", join=("rim",)), wire("rim", (a - 1, 1.5), (b + 1, 1.5), join=("flask",))], mark(n, "right"), tidy=True)


@glyph("ThreatActor", "someone who means harm", styles=RA)
def threat(n):
    c = n / 2
    e = n - 1.5
    y = S(n, 6.5, 8.5)
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))
    w = S(n, 2, 3)
    return [Part(poly([(a, y), (a + 1, 1.5), (b - 1, 1.5), (b, y)], r={1: 1.0, 2: 1.0}), name="hat", join=("brim",)), wire("brim", (1.5, y), (e, y), join=("hat",)), ring(S(n, 4.5, 5.5), S(n, 11.5, 14.5), w, "eye0", acc=True, join=("bridge",)), ring(S(n, 11.5, 14.5), S(n, 11.5, 14.5), w, "eye1", acc=True, join=("bridge",)),
            wire("bridge", (S(n, 6.5, 8.5), S(n, 11.5, 14.5)), (S(n, 9.5, 11.5), S(n, 11.5, 14.5)), acc=True, join=("eye0", "eye1"))]


@glyph("MountainLocationBottom", "at the foot of the mountain", styles=RA)
def foot(n):
    e = n - 1.5
    c = n / 2
    pts = S(n, [(1.5, 8.5), (5.5, 2.5), (8.5, 6.5), (10.5, 4.5), (14.5, 8.5)], [(1.5, 10.5), (7.5, 2.5), (10.5, 6.5), (12.5, 4.5), (18.5, 10.5)])
    y = S(n, 11, 14)
    return [Part(poly(pts, r={1: 0.5, 3: 0.5}), name="mountain"), dot(c, y, 2, "place", acc=True, join=("tip",)), sq((c - 1, y, c + 1, n - 1), "tip", acc=True, join=("place",))]
