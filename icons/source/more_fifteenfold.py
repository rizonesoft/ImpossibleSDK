"""The second part of the set: the last hands, brains and flags that read small, the ninety-third batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_sparks import sparkle


@glyph("PeopleGameController", "play together", styles=RA)
def playtogether(n):
    e = n - 1.5
    a, b = S(n, (4, 12), (5, 15))
    y0, y1 = S(n, (8.5, 14.5), (11.5, 18.5))
    return [dot(a, S(n, 2, 3), S(n, 1, 2), "face0"), sq((a - S(n, 2, 3), S(n, 4, 6), a + S(n, 2, 3), S(n, 7, 10)), "body0", r=1.0), dot(b, S(n, 2, 3), S(n, 1, 2), "face1"), sq((b - S(n, 2, 3), S(n, 4, 6), b + S(n, 2, 3), S(n, 7, 10)), "body1", r=1.0),
            bx((1.5, y0, e, y1), "pad", 1.0, acc=True), sq(S(n, (4, 11, 7, 12), (4, 15, 7, 16)), "way0", acc=True, join=("way1",)), sq(S(n, (5, 10, 6, 13), (5, 14, 6, 17)), "way1", acc=True, join=("way0",)),
            sq(S(n, (12, 10, 13, 11), (15, 14, 16, 15)), "button0", acc=True), sq(S(n, (10, 12, 11, 13), (13, 16, 14, 17)), "button1", acc=True)]


@glyph("PeopleTeam", "a team", styles=RA)
def team(n):
    c = n / 2
    r = S(n, 1.5, 2.5)
    out = [ring(c, 1.5 + r, r, "face", acc=True), Part(poly([(c - S(n, 2.5, 3.5), S(n, 13.5, 17.5)), (c - S(n, 2.5, 3.5), S(n, 7.5, 9.5)), (c + S(n, 2.5, 3.5), S(n, 7.5, 9.5)), (c + S(n, 2.5, 3.5), S(n, 13.5, 17.5))], closed=True, r=1.0), name="body", acc=True)]
    for i, u in enumerate((-1, 1)):
        out += [dot(c + u * S(n, 5, 6), S(n, 5, 6), 1, f"face{i}"), Part(poly([(c + u * S(n, 4.5, 5.5), S(n, 8.5, 10.5)), (c + u * (c - 1.5), S(n, 8.5, 10.5)), (c + u * (c - 1.5), S(n, 13.5, 17.5)), (c + u * S(n, 4.5, 5.5), S(n, 13.5, 17.5))], r=1.0), name=f"body{i}")]
    return out


@glyph("DatabasePlugConnected", "data on a cable", styles=RA, offcentre=True)
def dataplug(n):
    a, b = S(n, (1.5, 9.5), (1.5, 12.5))
    k = 2
    y0, y1 = S(n, (3.5, 10.5), (3.5, 12.5))
    x = S(n, 13, 17)
    d = Path().M(a, y0).C(a, y0 - 2 * k / 1.5, b, y0 - 2 * k / 1.5, b, y0).V(y1 - 1).C(b, y1 + k, a, y1 + k, a, y1 - 1).Z()
    return [Part(d.s(), name="data", closed=True, join=("lid",)), Part(Path().M(a, y0).C(a, y0 + 2 * k / 1.5, b, y0 + 2 * k / 1.5, b, y0).s(), name="lid", join=("data",)), sq((x - S(n, 1.5, 1.5) - 0.5, S(n, 7, 9), x + 1, S(n, 10, 12)), "plug", acc=True, r=0.5, join=("cable",)),
            Part(poly([(x - 0.5, S(n, 10, 12)), (x - 0.5, n - 1.5), (S(n, 5.5, 6.5), n - 1.5)], r=1.0), name="cable", acc=True, join=("plug",))]


@glyph("VideoClipWand", "make the clip better", styles=RA, offcentre=True)
def clipwand(n):
    y0, y1 = S(n, (4.5, 13.5), (5.5, 16.5))
    s = sparkle(n, S(n, 11, 14), S(n, 4, 5))
    return cut_back([bx((1.5, y0, S(n, 12.5, 16.5), y1), "film", 1.0), Part(poly(S(n, [(4, 7), (8, 9), (4, 11)], [(5, 8), (10, 11), (5, 14)]), closed=True), role="solid", name="play")], [s], tidy=True)
