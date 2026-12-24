"""The second part of the set: rest of the marks that go on what the set has, the ninety-fourth batch."""
from core import Part, poly
from glyphs2 import S, bx, cut_back, sq
from more import glyph, mark
from more_arrows import RA
from more_fair import ring
from more_nodes import wire


@glyph("ErrorCircleSettings", "what to do with an error", styles=RA, offcentre=True)
def errorset(n):
    c, r = S(n, (6, 4.5), (8, 6.5))

    return cut_back([ring(c, c, r, "ring"), wire("bang", (c - 0.5, S(n, 3.5, 4.5)), (c - 0.5, S(n, 6.5, 8.5))), sq((c - 1, S(n, 8, 10), c, S(n, 9, 11)), "point")], mark(n, "gear"), tidy=True)


@glyph("Shortpick", "a short pick", styles=RA)
def shortpick(n):
    e = n - 1.5
    c = S(n, 7.5, 9.5)
    k = S(n, 2, 3)
    return [Part(poly([(1.5, S(n, 6.5, 8.5)), (1.5, e), (e, e), (e, S(n, 6.5, 8.5))], r=1.0), name="bin"), wire("shaft", (c, 1.5), (c, S(n, 8.5, 11.5)), acc=True, join=("tip",)), Part(poly([(c - k, S(n, 8.5, 11.5) - k), (c, S(n, 8.5, 11.5)), (c + k, S(n, 8.5, 11.5) - k)]), name="tip", acc=True, join=("shaft",)), wire("low", (S(n, 4.5, 5.5), S(n, 11.5, 15.5)), (S(n, 10.5, 13.5), S(n, 11.5, 15.5)))]


@glyph("FolderHolder", "a holder for folders", styles=RA)
def holder(n):
    e = n - 1.5
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    return [Part(poly([(1.5, S(n, 7.5, 9.5)), (1.5, e), (e, e), (e, S(n, 7.5, 9.5))], r=1.0), name="holder"), Part(poly([(a, S(n, 11.5, 15.5)), (a, 1.5), (S(n, 6.5, 8.5), 1.5), (S(n, 8.5, 10.5), 3.5), (b, 3.5), (b, S(n, 11.5, 15.5))], closed=True, r=0.5), name="folder", closed=True, acc=True)]


@glyph("PlugPuzzle", "a part that plugs in", styles=RA)
def plugpiece(n):
    e = n - 1.5
    y = S(n, 6.5, 8.5)
    a, b = S(n, (4.5, 11.5), (6.5, 13.5))
    return [bx((1.5, y, e, e), "piece", 1.0, join=("p0", "p1")), wire("p0", (a, 1.5), (a, y), acc=True, join=("piece",)), wire("p1", (b, 1.5), (b, y), acc=True, join=("piece",))]


@glyph("TextProofingToolsGaNaDa", "check the spelling of Korean", styles=RA, offcentre=True)
def ganada(n):
    x0, x1, y1 = S(n, (1.5, 6.5, 9.5), (1.5, 8.5, 12.5))
    z = S(n, 9.5, 12.5)
    m = S(n, 5.5, 6.5)
    return cut_back([wire("top", (x0, 1.5), (x1, 1.5), join=("fall",)), wire("fall", (x1, 1.5), (x1, S(n, 4.5, 5.5)), join=("top", "sweep")), wire("sweep", (x1, S(n, 4.5, 5.5)), (x0, y1), join=("fall",)), wire("post", (z, 1.5), (z, S(n, 11.5, 14.5)), join=("arm",)), wire("arm", (z, m), (S(n, 12.5, 15.5), m), join=("post",))], mark(n, "check"), tidy=True)


@glyph("TextEditStyleCharacterGa", "the style of a Korean letter", styles=RA, offcentre=True)
def stylega(n):
    x0, x1, y1 = S(n, (1.5, 6.5, 9.5), (1.5, 8.5, 12.5))
    z = S(n, 9.5, 12.5)
    m = S(n, 5.5, 6.5)
    return cut_back([wire("top", (x0, 1.5), (x1, 1.5), join=("fall",)), Part(poly([(x1, 1.5), (x1, S(n, 4.5, 5.5)), (x0, y1)]), name="fall", join=("top",)), wire("post", (z, 1.5), (z, S(n, 11.5, 14.5)), join=("arm",)), wire("arm", (z, m), (S(n, 12.5, 15.5), m), join=("post",))], mark(n, "pencil"), tidy=True)
