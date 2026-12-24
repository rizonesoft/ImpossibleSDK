"""The second part of the set: brackets of a team, forks and boards, the ninety-ninth batch."""
from core import Part, Path, poly
from glyphs2 import S, bx, sq, struck
from more import glyph
from more_arrows import RA
from more_fair import ring
from more_mixed import dot
from more_nodes import wire
from more_pairings import under


@glyph("ArrowRotateCounterclockwise", "turn it to the left", styles=RA)
def turnleft(n):
    y, k, c, r = S(n, (6.5, 4, 8.349, 6.151), (8.5, 5, 10.592, 7.908))
    b = c - r * 0.70711                                  # where the way leaves its ring on a line of 45 degrees to the tip
    return [Part(Path().M(1.5, y).L(b, b).A(r, c + r, c).A(r, c, c + r).A(r, b, 2 * c - b).s(), name="way", join=("rise", "dash")), sq(S(n, (7, 7, 9, 9), (9, 9, 12, 12)), "axis", r=0.5),
            wire("rise", (1.5, y - k), (1.5, y), acc=True, join=("dash", "way")), wire("dash", (1.5, y), (1.5 + k, y), acc=True, join=("rise", "way"))]


@under("WarningLockOpen", "warn", "the lock is open")
def openlock(n):
    a, b, y, e = S(n, (1.5, 10.5, 6.5, 13.5), (1.5, 13.5, 8.5, 17.5))
    x0, x1 = S(n, (3.5, 8.5), (4.5, 10.5))
    r = (x1 - x0) / 2
    return [bx((a, y, b, e), "body", 1.0, join=("bow",)), Part(Path().M(x0, y).V(1.5 + r).A(r, x1, 1.5 + r).V(S(n, 4.5, 5.5)).s(), name="bow", join=("body",))]


@glyph("BranchForkHint", "where a line could split", styles=RA, offcentre=True)
def forkhint(n):
    m, a, b, v, z = S(n, (7.5, 2.5, 12.5, 7.5, 13.5), (9.5, 2.5, 16.5, 9.5, 17.5))
    w = S(n, 1, 2)
    nodes = [sq((x - 1.5, y - 1.5, x + 1.5, y + 1.5), name, r=0.5) for name, x, y in (("left", a, 2.5), ("right", b, 2.5), ("foot", m, z))]
    return nodes + [wire("arm0", (a, 5.5), (a, v), (a + w, v), acc=True, r=0.5), wire("arm1", (b, 5.5), (b, v), (b - w, v), acc=True, r=0.5),
                    wire("mid", (m - w, v), (m + w, v), acc=True, join=("stem",)), wire("stem", (m, v), (m, z - 4), acc=True, join=("mid",))]


@glyph("DesktopSpeakerOff", "the speaker at the desk is off", styles=RA, offcentre=True)
def nospeaker(n):
    a, b, e = S(n, (1.5, 8.5, 11.5), (1.5, 11.5, 14.5))
    x0, x1 = S(n, (10.5, 14.5), (13.5, 18.5))
    return struck([Part(poly([(x0 - 2, 2.5), (a, 2.5), (a, e), (x0 - 2, e)], r=1.0), name="screen"), bx((x0, 1.5, x1, n - 1.5), "box", 1.0)], n) + [sq(S(n, (12, 4, 13, 6), (15, 5, 17, 7)), "cone")]


@glyph("SeatMultipleStadium", "seats in a stadium", styles=RA)
def stadium(n):
    out = []
    w, h = S(n, (5, 3), (7, 5))
    for i, y in enumerate(S(n, (1.5, 9.5), (1.5, 11.5))):
        for j, x in enumerate(S(n, (1.5, 9.5), (1.5, 11.5))):
            out += [bx((x + 1, y, x + w - 1, y + h), f"back{i}{j}", S(n, 0.5, 1.0), acc=(i, j) == (1, 1)), wire(f"seat{i}{j}", (x, y + h + 2), (x + w, y + h + 2), acc=(i, j) == (1, 1))]
    return out


@glyph("Guardian", "someone who looks after a child", styles=RA)
def guardian(n):
    e = n - 1.5
    a, r, b = S(n, (5, 2.5, 8.5), (6, 3.5, 10.5))
    y = S(n, 8.5, 10.5)
    x, v = S(n, (12, 5), (15, 7))
    return [ring(a, 1.5 + r, r, "face0"), Part(poly([(1.5, e), (1.5, y), (b, y), (b, e)], closed=True, r={1: 2.0, 2: 2.0, 0: 0.5, 3: 0.5}), name="body0", closed=True),
            dot(x, v + 2, 2, "face1", acc=True), sq((x - S(n, 2, 3), v + 5, x + S(n, 2, 3), n - 1), "body1", acc=True, r=1.0)]


@glyph("GlobeSurface", "the net on the ground of the world", styles=RA)
def surface(n):
    c, e, y = n / 2, n - 1.5, S(n, 8.5, 10.5)
    r, q = c - 1.5, S(n, 2.5, 3.5)
    ways = [Part(Path().M(c + u * 0.5, y - r).C(c + u * q, y - r * 0.8, c + u * q, y - r * 0.4, c + u * q, y - 1).s(), name=f"way{i}", join=("dome",)) for i, u in enumerate((-1, 1))]
    return [Part(Path().M(1.5, y).A(r, c, y - r).A(r, e, y).s(), name="dome", join=("line0", "way0", "way1")), wire("line0", (1.5, y), (e, y), acc=True, join=("dome",)), *ways,
            wire("line1", (S(n, 3.5, 4.5), y + S(n, 3, 4)), (n - S(n, 3.5, 4.5), y + S(n, 3, 4)), acc=True), wire("line2", (S(n, 5.5, 7.5), e), (n - S(n, 5.5, 7.5), e), acc=True)]
