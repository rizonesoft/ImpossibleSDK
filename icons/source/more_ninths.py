"""The second part of the set: cables, pages and signs, the eightieth batch."""
from core import Part, poly
from glyphs2 import S
from more import glyph
from more_arrows import RA


@glyph("FolderOpenVertical", "an open folder, upright", styles=RA)
def folderup(n):
    a, b = S(n, (2.5, 13.5), (3.5, 16.5))
    e = n - 1.5
    m = S(n, 6.5, 8.5)
    return [Part(poly([(m, e), (a, e), (a, 1.5), (m - 2, 1.5)], r=1.0), name="back", join=("front",)), Part(poly([(m, 1.5), (b, S(n, 3.5, 4.5)), (b, e), (m, S(n, 12.5, 16.5))], closed=True, r=0.5), name="front", acc=True, join=("back",))]


@glyph("BookCompass", "a book of ways", styles=RA)
def bookway(n):
    a, b, y = S(n, (2.5, 13.5, 11.5), (3.5, 16.5, 14.5))
    e = n - 1.5
    c = S(n, 8, 10)
    m = S(n, 6, 8)
    k = S(n, 2, 3)
    return [Part(poly([(b, y), (a, y), (a, 1.5), (b, 1.5), (b, y)], r={2: 1.0, 3: 1.0}), name="cover", join=("spine",)), Part(poly([(a, y), (a, e), (b, e)], r=1.0), name="spine", join=("cover",)), Part(poly([(c + k + 0.5, m - k - 0.5), (c + 1, m + 1), (c - k - 0.5, m + k + 0.5), (c - 1, m - 1)], closed=True), role="solid", name="needle", acc=True)]


@glyph("ScanThumbUp", "the scan is right", styles=RA)
def scangood(n):
    e = n - 1.5
    k = S(n, 4.5, 5.5)
    j = n - k
    out = [Part(poly([(1.5, k - 0.0), (1.5, 1.5), (k, 1.5)], r=1.0), name="c0"), Part(poly([(j, 1.5), (e, 1.5), (e, k)], r=1.0), name="c1"), Part(poly([(1.5, j), (1.5, e), (k, e)], r=1.0), name="c2"), Part(poly([(j, e), (e, e), (e, j)], r=1.0), name="c3")]
    return out + [Part(poly(S(n, [(4, 8), (6, 7), (7, 4), (9, 4), (9, 7), (12, 7), (12, 9), (11, 12), (4, 12)], [(5, 10), (8, 9), (9, 5), (11, 5), (11, 9), (15, 9), (15, 11), (14, 15), (5, 15)]), closed=True), role="solid", name="thumb", acc=True)]
