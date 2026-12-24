"""The second part of the set: people at work, dashed rings and ideas, the eighty-eighth batch."""
from core import Part, Path, poly
from glyphs2 import S, cut_back
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_nodes import wire
from more_sparks import sparkle


@glyph("LightbulbPulse", "an idea that lives", styles=RA)
def livebulb(n):
    c = n / 2
    e = n - 1.5
    r = S(n, 4.5, 6)
    y = 1.5 + r
    w = S(n, 2.5, 3.5)
    y1 = S(n, 11.5, 14.5)
    return [Part(Path().M(c - w, y1).V(y + r * 0.8).C(c - r, y + r * 0.5, c - r, y + 0.4, c - r, y).A(r, c, 1.5).A(r, c + r, y).C(c + r, y + 0.4, c + r, y + r * 0.5, c + w, y + r * 0.8).V(y1).Z().s(), name="bulb", closed=True), wire("base", (c - S(n, 1.5, 2.5), e), (c + S(n, 1.5, 2.5), e)),
            Part(poly(S(n, [(5.5, 6.5), (6.5, 6.5), (7.5, 5.5), (8.5, 6.5), (10.5, 6.5)], [(6.5, 8.5), (7.5, 8.5), (9.5, 6.5), (11.5, 8.5), (13.5, 8.5)])), name="beat", acc=True)]


@glyph("PeopleTeamToolbox", "tools of a team", styles=RA, offcentre=True)
def teamtools(n):
    a, b = S(n, (4.5, 10.5), (5.5, 13.5))
    q = S(n, 2, 3)
    return cut_back([ring(a, 1.5 + q, q, "face0"), ring(b, 1.5 + q, q, "face1"), Part(poly([(1.5, S(n, 11.5, 14.5)), (1.5, S(n, 8.5, 10.5)), (S(n, 12.5, 16.5), S(n, 8.5, 10.5)), (S(n, 12.5, 16.5), S(n, 11.5, 14.5))], r=2.0), name="bodies")], mark(n, "kit"), tidy=True)


@glyph("CalligraphyPenQuestionMark", "which pen", styles=RA, offcentre=True)
def whichpen(n):
    return cut_back([Part(poly(S(n, [(1.5, 11.5), (2.5, 7.5), (8.5, 1.5), (11.5, 4.5), (5.5, 10.5)], [(1.5, 16.5), (2.5, 10.5), (11.5, 1.5), (15.5, 5.5), (5.5, 15.5)]), closed=True, r=0.5), name="pen", closed=True)], mark(n, "question"), tidy=True)


@glyph("BroomSparkle", "sweep it clean", styles=RA)
def sweep(n):
    e = n - 1.5
    a, b, y = S(n, (1.5, 7.5, 8.5), (1.5, 9.5, 11.5))
    c = (a + b) / 2
    return [wire("handle", (c, 1.5), (c, y), join=("head",)), Part(poly([(a + 1, y), (b - 1, y), (b, e), (a, e)], closed=True), name="head", closed=True, join=("handle",)), sparkle(n, S(n, 11, 14), S(n, 5, 6))]
