"""Impossible Symbols, Phase A: glyph definitions on the 16-unit grid.

Keys are Segoe Fluent Icons names, so each glyph takes the codepoint Windows
programs already ask for. Every drawing here is original: it shares a metaphor
and a bounding box with the glyph it replaces, never its outline.
"""
import math
from dsl import L, P, PC, R, C, A, DOT, Poly

G = {}


def g(name, *prims, surface=""):
    G[name] = {"prims": list(prims), "surface": surface}


# ---------------------------------------------------------------- parts
def chev(dirn, w=13, h=6.5, **f):
    """A chevron pointing dirn, w wide across its open side, h deep, centred."""
    a, b = w / 2, h / 2
    if dirn == "down":
        pts = [(8 - a, 8 - b), (8, 8 + b), (8 + a, 8 - b)]
    elif dirn == "up":
        pts = [(8 - a, 8 + b), (8, 8 - b), (8 + a, 8 + b)]
    elif dirn == "right":
        pts = [(8 - b, 8 - a), (8 + b, 8), (8 - b, 8 + a)]
    else:
        pts = [(8 + b, 8 - a), (8 - b, 8), (8 + b, 8 + a)]
    return P(pts, free=True, **f)


def caret(dirn, **f):
    """Solid triangle caret (the *Solid8 family), 8 units across."""
    if dirn == "down":
        pts = [(4, 6), (12, 6), (8, 10.5)]
    elif dirn == "up":
        pts = [(4, 10), (12, 10), (8, 5.5)]
    elif dirn == "right":
        pts = [(6, 4), (6, 12), (10.5, 8)]
    else:
        pts = [(10, 4), (10, 12), (5.5, 8)]
    return Poly(pts, closed=True, free=True, solid=True, **f)


def arrow(dirn, **f):
    """Full-size arrow: a 13-unit shaft and a 6-unit head."""
    if dirn == "left":
        return [L(1.5, 8, 14.5, 8, **f), P([(7.5, 2), (1.5, 8), (7.5, 14)], free=True, **f)]
    if dirn == "right":
        return [L(1.5, 8, 14.5, 8, **f), P([(8.5, 2), (14.5, 8), (8.5, 14)], free=True, **f)]
    if dirn == "up":
        return [L(8, 1.5, 8, 14.5, **f), P([(2, 7.5), (8, 1.5), (14, 7.5)], free=True, **f)]
    return [L(8, 1.5, 8, 14.5, **f), P([(2, 8.5), (8, 14.5), (14, 8.5)], free=True, **f)]


def page(x=2.5, y=1.5, w=11, h=13, fold=4, **f):
    """A page with a folded top-right corner; 1-unit outside corners elsewhere."""
    pts = [(x, y), (x + w - fold, y), (x + w, y + fold), (x + w, y + h), (x, y + h)]
    return PC(pts, rc=(0, 3, 4), **f)


def page_fold(x=2.5, y=1.5, w=11, fold=4, **f):
    return P([(x + w - fold, y), (x + w - fold, y + fold), (x + w, y + fold)], **f)


def folder(**f):
    pts = [(1.5, 2.5), (6, 2.5), (7.5, 4), (14.5, 4), (14.5, 13.5), (1.5, 13.5)]
    return PC(pts, rc=(0, 3, 4, 5), **f)


def monitor(**f):
    return [R(1.5, 2.5, 13, 8.5, **f), L(8, 11, 8, 14.5, inner=False), L(4.5, 14.5, 11.5, 14.5)]


def person(cx=8, scale=1.0, **f):
    r = 3 * scale
    return [C(cx, 1.5 + r, r, fill=True, **f), A(cx, 14.5, 6 * scale, 180, 360, close=True, fill=True, **f)]


def gear_pts(cx=8, cy=8, ro=6.5, ri=5.0, teeth=8):
    pts = []
    for i in range(teeth * 2):
        a = math.pi * 2 * i / (teeth * 2) + math.pi / (teeth * 2)
        r = ro if i % 2 == 0 else ri
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def arcpts(cx, cy, r, a0, a1, steps=None):
    """Points along a circle from a0 to a1 degrees, clockwise (screen y down)."""
    sweep = (a1 - a0) if a1 > a0 else (a1 - a0 + 360)
    steps = steps or max(6, int(sweep / 12))
    return [(cx + r * math.cos(math.radians(a0 + sweep * i / steps)),
             cy + r * math.sin(math.radians(a0 + sweep * i / steps))) for i in range(steps + 1)]


def crescent():
    pts = []
    for a in range(0, 361, 6):
        x, y = 8 + 6.5 * math.cos(math.radians(a)), 8 + 6.5 * math.sin(math.radians(a))
        if (x - 11.5) ** 2 + (y - 4.5) ** 2 >= 5.2 ** 2:
            pts.append((a, x, y))
    # rotate the run so it is contiguous, then add the inner arc back
    gaps = [i for i in range(1, len(pts)) if pts[i][0] - pts[i - 1][0] > 6]
    if gaps:
        pts = pts[gaps[0]:] + pts[:gaps[0]]
    outer = [(x, y) for _, x, y in pts]
    x0, y0 = outer[-1]
    x1, y1 = outer[0]
    b0 = math.degrees(math.atan2(y0 - 4.5, x0 - 11.5))
    b1 = math.degrees(math.atan2(y1 - 4.5, x1 - 11.5))
    inner = arcpts(11.5, 4.5, 5.2, b0 % 360, b1 % 360)
    inner = list(reversed(arcpts(11.5, 4.5, 5.2, b1 % 360, b0 % 360)))
    return outer + inner[1:-1]


def badge_cut(cx=12, cy=12, r=3.5):
    """A disc that clears a 1-unit gap in what came before; the badge sits on it."""
    return C(cx, cy, r, gap=True, w=0.001)


def speaker(**f):
    return PC([(1.5, 5.5), (4.5, 5.5), (8.5, 2), (8.5, 14), (4.5, 10.5), (1.5, 10.5)], rc=(0, 5), **f)


def bell(**f):
    return [P([(2.5, 12), (3.5, 10.5), (3.5, 7), ], free=True, **f),
            A(8, 7, 4.5, 180, 360, **f),
            P([(12.5, 7), (12.5, 10.5), (13.5, 12)], free=True, **f),
            L(2.5, 12, 13.5, 12, **f),
            A(8, 12.5, 2, 0, 180, **f)]


def clock_face(**f):
    return C(8, 8, 6.5, **f)


def cal(**f):
    return [R(1.5, 2.5, 13, 12, fill=True, **f), L(1.5, 6, 14.5, 6, inner=True),
            L(5, 1.5, 5, 3.5), L(11, 1.5, 11, 3.5)]


# ----------------------------------------------------- template glyphs (WinUI)
g("GlobalNavButton", L(1.5, 3.5, 14.5, 3.5), L(1.5, 8, 14.5, 8), L(1.5, 12.5, 14.5, 12.5), surface="template")
g("ChevronDown", chev("down"), surface="template")
g("ChevronUp", chev("up"), surface="template")
g("ChevronLeft", chev("left"), surface="template")
g("ChevronRight", chev("right"), surface="template")
g("ChevronDownMed", chev("down", 10, 5), surface="template")
g("ChevronUpMed", chev("up", 10, 5), surface="template")
g("ChevronLeftMed", chev("left", 10, 5), surface="template")
g("ChevronRightMed", chev("right", 10, 5), surface="template")
g("ChevronDownSmall", chev("down", 8, 4), surface="template")
g("ChevronUpSmall", chev("up", 8, 4), surface="template")
g("ChevronLeftSmall", chev("left", 8, 4), surface="template")
g("ChevronRightSmall", chev("right", 8, 4), surface="template")
g("CaretDownSolid8", caret("down"), surface="template")
g("CaretUpSolid8", caret("up"), surface="template")
g("CaretLeftSolid8", caret("left"), surface="template")
g("CaretRightSolid8", caret("right"), surface="template")
g("Add", L(8, 1.5, 8, 14.5), L(1.5, 8, 14.5, 8), surface="template")
g("Cancel", L(2, 2, 14, 14), L(14, 2, 2, 14), surface="template")
g("Clear", L(3, 3, 13, 13), L(13, 3, 3, 13), surface="template")
g("More", DOT(2.5, 8, 1.25), DOT(8, 8, 1.25), DOT(13.5, 8, 1.25), surface="template")
g("Back", *arrow("left"), surface="template")
g("Forward", *arrow("right"), surface="template")
g("Up", *arrow("up"), surface="template")
g("Down", *arrow("down"), surface="template")
g("CheckMark", P([(1.5, 8.5), (5.5, 12.5), (14.5, 3.5)], free=True), surface="template")
g("Accept", P([(1.5, 8.5), (5.5, 12.5), (14.5, 3.5)], free=True), surface="template")
g("CheckboxIndeterminate", R(2.5, 6.5, 11, 3, r=1, solid=True), surface="template")
g("RadioBullet", C(8, 8, 4, solid=True), surface="template")
g("CircleFill", C(8, 8, 6.5, solid=True), surface="template")
g("DashKey", L(2.5, 8, 13.5, 8), surface="template")
g("Asterisk", L(8, 2, 8, 14), L(2.8, 5, 13.2, 11), L(13.2, 5, 2.8, 11), surface="template")
g("Search", C(6.5, 6.5, 5, fill=True), L(10.2, 10.2, 14.5, 14.5), surface="template")
g("Settings", PC(gear_pts(), free=True, fill=True),
  C(8, 8, 2.5, inner=True, acc=True), surface="template")
g("People", *person(5.5, 0.8), C(11.5, 4.5, 2, fill=True), A(11.5, 13.5, 3.5, 200, 360), surface="template")
g("Contact", *person(), surface="template")
g("FavoriteStar", PC([(8, 1.5), (10, 6), (14.5, 6.3), (11.1, 9.3), (12.1, 14), (8, 11.5), (3.9, 14),
                      (4.9, 9.3), (1.5, 6.3), (6, 6)], free=True, fill=True), surface="template")
g("FavoriteStarFill", PC([(8, 1.5), (10, 6), (14.5, 6.3), (11.1, 9.3), (12.1, 14), (8, 11.5), (3.9, 14),
                          (4.9, 9.3), (1.5, 6.3), (6, 6)], free=True, solid=True), surface="template")
g("Calendar", *cal(), L(4.5, 9, 4.5, 9.01, w=1.5, inner=True), L(8, 9, 8, 9.01, w=1.5, inner=True),
  L(11.5, 9, 11.5, 9.01, w=1.5, inner=True), L(4.5, 12, 4.5, 12.01, w=1.5, inner=True),
  L(8, 12, 8, 12.01, w=1.5, inner=True), surface="template")
g("AspectRatio", R(1.5, 3.5, 13, 9, fill=True), P([(4, 8), (4, 6), (6, 6)], inner=True, acc=True),
  P([(10, 10), (12, 10), (12, 8)], inner=True, acc=True), surface="template")
g("Previous", L(2, 1.5, 2, 14.5), PC([(14, 1.5), (14, 14.5), (5, 8)], free=True, fill=True, rc=True),
  surface="template")
g("Next", L(14, 1.5, 14, 14.5), PC([(2, 1.5), (2, 14.5), (11, 8)], free=True, fill=True, rc=True),
  surface="template")
g("Picture", R(1.5, 2.5, 13, 11, fill=True), C(10.5, 6, 1.5, inner=True, acc=True),
  P([(1.5, 11.5), (5.5, 7.5), (10.5, 12.5)], free=True, inner=True), surface="template")
g("Characters", P([(1.5, 13.5), (5.5, 2.5), (9.5, 13.5)], free=True), L(3, 9.5, 8, 9.5),
  C(12, 10.5, 2.5, acc=True), L(14.5, 8, 14.5, 13.5, acc=True), surface="template")
g("Info", C(8, 8, 6.5, fill=True), L(8, 7, 8, 11.5, inner=True), C(8, 4.8, 0.8, solid=True, inner=True), surface="template")
g("Unknown", C(8, 8, 6.5, fill=True), A(8, 6, 2.5, 180, 450, inner=True), L(8, 8.5, 8, 9.5, inner=True), C(8, 11.8, 0.8, solid=True, inner=True), surface="template")
g("FastForward", PC([(1.5, 3), (8, 8), (1.5, 13)], free=True, fill=True, rc=True),
  PC([(8, 3), (14.5, 8), (8, 13)], free=True, fill=True, rc=True), surface="template")
g("Rewind", PC([(14.5, 3), (8, 8), (14.5, 13)], free=True, fill=True, rc=True),
  PC([(8, 3), (1.5, 8), (8, 13)], free=True, fill=True, rc=True), surface="template")
g("MiracastLogoSmall", R(1.5, 2.5, 13, 9, fill=True), A(1.5, 14.5, 2, 270, 360, acc=True),
  A(1.5, 14.5, 5, 270, 360, acc=True), DOT(1.5, 14.5, 0.75, acc=True), surface="template")
g("PlaybackRate1x", C(8, 8, 6.5), P([(4.5, 6), (5.5, 5), (5.5, 11)], free=True), L(8, 7, 11.5, 11),
  L(11.5, 7, 8, 11), surface="template")
g("ScrollUpDown", P([(4, 5), (8, 1.5), (12, 5)], free=True), P([(4, 11), (8, 14.5), (12, 11)], free=True),
  L(8, 1.5, 8, 14.5), surface="template")
g("Subtitles", R(1.5, 2.5, 13, 11, fill=True), L(4, 7.5, 7, 7.5, inner=True), L(9, 7.5, 12, 7.5, inner=True),
  L(4, 10.5, 9, 10.5, inner=True), L(11, 10.5, 12, 10.5, inner=True), surface="template")
g("SubtitlesAudio", R(1.5, 2.5, 13, 11, fill=True), L(4, 10.5, 9, 10.5, inner=True),
  A(5, 7, 1.5, 270, 450, inner=True, acc=True), A(5, 7, 3.5, 300, 420, inner=True, acc=True),
  surface="template")
g("SkipBack10", A(8, 8.5, 6, 200, 500), P([(1.5, 4), (2.4, 6.4), (5, 6)], free=True),
  L(5.5, 6.5, 5.5, 11.5, acc=True), C(9.5, 9, 2, acc=True), surface="template")
g("SkipForward30", A(8, 8.5, 6, 40, 340), P([(14.5, 4), (13.6, 6.4), (11, 6)], free=True),
  P([(4, 6.5), (6.5, 6.5), (5, 8.5), (6.5, 9.5), (6.3, 11), (4, 11.5)], free=True, acc=True),
  C(10, 9, 2, acc=True), surface="template")
g("StatusCircleOuter", C(8, 8, 6.5, solid=True), surface="template")
g("StatusCircleExclamation", C(8, 8, 6.5, solid=True), L(8, 4.5, 8, 9, hole=True, w=1.5),
  C(8, 11.5, 0.9, hole=True, solid=True), surface="template")
g("StatusCircleErrorX", C(8, 8, 6.5, solid=True), L(5.5, 5.5, 10.5, 10.5, hole=True, w=1.5),
  L(10.5, 5.5, 5.5, 10.5, hole=True, w=1.5), surface="template")
g("StatusCircleCheckmark", C(8, 8, 6.5, solid=True),
  P([(4.8, 8.2), (7, 10.4), (11.2, 6)], free=True, hole=True, w=1.5), surface="template")
g("StatusCircleInfo", C(8, 8, 6.5, solid=True), L(8, 7, 8, 11.5, hole=True, w=1.5),
  C(8, 4.8, 0.9, hole=True, solid=True), surface="template")
g("PlaySolid", PC([(3.5, 1.5), (14, 8), (3.5, 14.5)], free=True, solid=True, rc=True), surface="template")
g("PauseBold", R(3, 2, 3, 12, r=1, solid=True), R(10, 2, 3, 12, r=1, solid=True), surface="template")
g("BackSolidBold", P([(7.5, 2), (1.5, 8), (7.5, 14)], free=True, w=2), L(2, 8, 14.5, 8, w=2), surface="template")
g("ForwardSolidBold", P([(8.5, 2), (14.5, 8), (8.5, 14)], free=True, w=2), L(1.5, 8, 14, 8, w=2),
  surface="template")
g("RevealPasswordMedium", A(8, 13, 7.5, 210, 330), A(8, 3, 7.5, 30, 150), C(8, 8, 2.5, fill=True, acc=True),
  surface="template")

# ---------------------------------------------------------------- window chrome
g("ChromeClose", L(2.5, 2.5, 13.5, 13.5), L(13.5, 2.5, 2.5, 13.5), surface="chrome")
g("ChromeMinimize", L(2.5, 8.5, 13.5, 8.5), surface="chrome")
g("ChromeMaximize", R(2.5, 2.5, 11, 11), surface="chrome")
g("ChromeRestore", R(2.5, 4.5, 9, 9), P([(4.5, 2.5), (12.5, 2.5), (13.5, 3.5), (13.5, 11.5)], rc=(1, 2)),
  surface="chrome")
g("ChromeBack", *arrow("left"), surface="chrome")
g("FullScreen", P([(1.5, 5.5), (1.5, 1.5), (5.5, 1.5)]), P([(10.5, 1.5), (14.5, 1.5), (14.5, 5.5)]),
  P([(14.5, 10.5), (14.5, 14.5), (10.5, 14.5)]), P([(5.5, 14.5), (1.5, 14.5), (1.5, 10.5)]), surface="chrome")
g("BackToWindow", P([(1.5, 5.5), (5.5, 5.5), (5.5, 1.5)]), P([(10.5, 1.5), (10.5, 5.5), (14.5, 5.5)]),
  P([(14.5, 10.5), (10.5, 10.5), (10.5, 14.5)]), P([(5.5, 14.5), (5.5, 10.5), (1.5, 10.5)]), surface="chrome")
g("Pin", PC([(5.5, 1.5), (10.5, 1.5), (9.8, 6.5), (12, 9), (4, 9), (6.2, 6.5)], free=True, fill=True, acc=True),
  L(8, 9, 8, 14.5, acc=True), surface="chrome")
g("Unpin", PC([(5.5, 1.5), (10.5, 1.5), (9.8, 6.5), (12, 9), (4, 9), (6.2, 6.5)], free=True, fill=True),
  L(8, 9, 8, 14.5), L(1.5, 1.5, 14.5, 14.5, gap=True, acc=True), surface="chrome")
g("NewWindow", R(1.5, 3.5, 11, 11, fill=True), L(12.5, 0.5, 12.5, 6.5, gap=True, acc=True),
  L(9.5, 3.5, 15.5, 3.5, acc=True), surface="chrome")
g("OpenInNewWindow", P([(7.5, 2.5), (2.5, 2.5), (1.5, 3.5), (1.5, 13.5), (2.5, 14.5), (12.5, 14.5),
                        (13.5, 13.5), (13.5, 8.5)], rc=()), P([(9.5, 1.5), (14.5, 1.5), (14.5, 6.5)], acc=True),
  L(14.5, 1.5, 7.5, 8.5, acc=True), surface="chrome")
g("TaskView", R(1.5, 3.5, 6, 9, fill=True), R(8.5, 3.5, 6, 9, fill=True), surface="chrome")

# ---------------------------------------------------------------- actions
g("Remove", L(1.5, 8, 14.5, 8), surface="action")
g("Delete", L(1.5, 3.5, 14.5, 3.5), P([(5.5, 3.5), (5.5, 1.5), (10.5, 1.5), (10.5, 3.5)]),
  PC([(3, 3.5), (13, 3.5), (12.3, 13.5), (11.3, 14.5), (4.7, 14.5), (3.7, 13.5)], free=True, fill=True),
  L(6.5, 6.5, 6.5, 11.5, inner=True), L(9.5, 6.5, 9.5, 11.5, inner=True), surface="action")
g("Edit", PC([(11, 1.5), (14.5, 5), (5, 14.5), (1.5, 14.5), (1.5, 11)], free=True, fill=True),
  L(9, 3.5, 12.5, 7, inner=True, acc=True), surface="action")
g("Save", PC([(1.5, 1.5), (11.5, 1.5), (14.5, 4.5), (14.5, 14.5), (1.5, 14.5)], rc=(0, 3, 4), fill=True),
  P([(4.5, 1.5), (4.5, 5.5), (10.5, 5.5), (10.5, 1.5)], inner=True), R(4.5, 9.5, 7, 5, r=0, inner=True, acc=True),
  surface="action")
g("SaveAs", PC([(1.5, 1.5), (11.5, 1.5), (14.5, 4.5), (14.5, 7.5)], rc=(0,)), L(1.5, 1.5, 1.5, 14.5),
  L(1.5, 14.5, 7.5, 14.5), P([(4.5, 1.5), (4.5, 5.5), (10.5, 5.5), (10.5, 1.5)]),
  PC([(13, 8.5), (15, 10.5), (10, 15.5), (8, 15.5), (8, 13.5)], free=True, gap=True, acc=True), surface="action")
g("Copy", P([(1.5, 11.5), (1.5, 1.5), (11.5, 1.5)], rc=(1,)), R(4.5, 4.5, 10, 10, fill=True, gap=True, acc=True),
  surface="action")
g("Cut", C(4, 12.5, 2), C(12, 12.5, 2), L(5.4, 11, 11.5, 1.5, acc=True), L(10.6, 11, 4.5, 1.5, acc=True),
  surface="action")
g("Paste", R(1.5, 3.5, 13, 11, fill=True), R(5.5, 1.5, 5, 3.5, r=1, fill=True, gap=True, acc=True),
  surface="action")
g("Undo", P([(5, 1.5), (1.5, 5), (5, 8.5)], free=True), A(9.5, 9.5, 4.5, 270, 450),
  L(1.5, 5, 9.5, 5), L(9.5, 14, 5, 14), surface="action")
g("Redo", P([(11, 1.5), (14.5, 5), (11, 8.5)], free=True), A(6.5, 9.5, 4.5, 90, 270),
  L(14.5, 5, 6.5, 5), L(6.5, 14, 11, 14), surface="action")
g("Rename", P([(9.5, 4.5), (2.5, 4.5), (1.5, 5.5), (1.5, 10.5), (2.5, 11.5), (9.5, 11.5)], free=True),
  L(12.5, 1.5, 12.5, 14.5, acc=True), L(10.5, 1.5, 14.5, 1.5, acc=True), L(10.5, 14.5, 14.5, 14.5, acc=True),
  surface="action")
g("Share", P([(1.5, 8.5), (1.5, 13.5), (2.5, 14.5), (13.5, 14.5), (14.5, 13.5), (14.5, 8.5)], free=True),
  L(8, 1.5, 8, 10.5, acc=True), P([(4, 5.5), (8, 1.5), (12, 5.5)], free=True, acc=True), surface="action")
g("Sync", A(8, 8, 6, 200, 340), A(8, 8, 6, 20, 160), P([(14.5, 2), (13.6, 5.9), (9.8, 5)], free=True, acc=True),
  P([(1.5, 14), (2.4, 10.1), (6.2, 11)], free=True, acc=True), surface="action")
g("Refresh", A(8, 8.5, 6, 315, 675 - 45), P([(14, 1.5), (14, 5), (10.5, 5)], free=True, acc=True),
  surface="action")
g("Download", L(8, 1.5, 8, 10.5, acc=True), P([(4, 6.5), (8, 10.5), (12, 6.5)], free=True, acc=True),
  L(1.5, 14.5, 14.5, 14.5), surface="action")
g("Upload", L(8, 14.5, 8, 5.5, acc=True), P([(4, 5.5), (8, 1.5), (12, 5.5)], free=True, acc=True),
  L(1.5, 14.5, 14.5, 14.5), surface="action")
g("Filter", PC([(1.5, 2.5), (14.5, 2.5), (9.5, 8.5), (9.5, 14.5), (6.5, 12.5), (6.5, 8.5)], free=True, fill=True,
               rc=(0, 1)), surface="action")
g("Sort", L(4.5, 1.5, 4.5, 14.5), P([(1.5, 4.5), (4.5, 1.5), (7.5, 4.5)], free=True), L(11.5, 1.5, 11.5, 14.5),
  P([(8.5, 11.5), (11.5, 14.5), (14.5, 11.5)], free=True), surface="action")
g("ZoomIn", C(6.5, 6.5, 5, fill=True), L(10.2, 10.2, 14.5, 14.5), L(6.5, 4.5, 6.5, 8.5, inner=True, acc=True),
  L(4.5, 6.5, 8.5, 6.5, inner=True, acc=True), surface="action")
g("ZoomOut", C(6.5, 6.5, 5, fill=True), L(10.2, 10.2, 14.5, 14.5), L(4.5, 6.5, 8.5, 6.5, inner=True, acc=True),
  surface="action")
g("Print", P([(3.5, 5.5), (3.5, 1.5), (12.5, 1.5), (12.5, 5.5)]),
  P([(3.5, 11.5), (2.5, 11.5), (1.5, 10.5), (1.5, 6.5), (2.5, 5.5), (13.5, 5.5), (14.5, 6.5), (14.5, 10.5),
     (13.5, 11.5), (12.5, 11.5)], free=True), R(3.5, 9.5, 9, 5, r=0, fill=True, acc=True), surface="action")
g("Send", PC([(1.5, 2), (14.5, 8), (1.5, 14), (3.5, 8)], free=True, fill=True), L(3.5, 8, 8, 8, inner=True, acc=True),
  surface="action")
g("Link", A(5, 8, 3.5, 90, 270), L(5, 4.5, 7.5, 4.5), L(5, 11.5, 7.5, 11.5), A(11, 8, 3.5, 270, 450),
  L(8.5, 4.5, 11, 4.5), L(8.5, 11.5, 11, 11.5), L(5, 8, 11, 8, acc=True), surface="action")
g("Attach", L(4.5, 4.5, 4.5, 11.5), A(7, 11.5, 2.5, 0, 180), L(9.5, 11.5, 9.5, 4.5),
  A(11, 4.5, 1.5, 180, 360), L(12.5, 4.5, 12.5, 12), A(8.5, 12, 4, 0, 180), L(4.5, 12, 4.5, 11.5),
  surface="action")
g("Tag", PC([(1.5, 1.5), (8, 1.5), (14.5, 8), (8, 14.5), (1.5, 8)], free=True, fill=True, rc=(0,)),
  C(5, 5, 1.25, inner=True, acc=True), surface="action")
g("Flag", L(2.5, 1.5, 2.5, 14.5), PC([(2.5, 2), (13.5, 2), (10.5, 5.5), (13.5, 9), (2.5, 9)], free=True,
                                     fill=True, acc=True), surface="action")
g("Heart", PC([(8, 14), (2.2, 8.3), (1.6, 5.2), (2.8, 2.8), (5.4, 1.9), (8, 3.6), (10.6, 1.9), (13.2, 2.8),
               (14.4, 5.2), (13.8, 8.3)], free=True, fill=True), surface="action")
g("HeartFill", PC([(8, 14), (2.2, 8.3), (1.6, 5.2), (2.8, 2.8), (5.4, 1.9), (8, 3.6), (10.6, 1.9), (13.2, 2.8),
                   (14.4, 5.2), (13.8, 8.3)], free=True, solid=True), surface="action")
g("Like", PC([(5.5, 7), (8, 1.5), (9.5, 2.5), (9, 6), (13.5, 6), (14.5, 7.5), (13, 14.5), (5.5, 14.5)], free=True,
             fill=True), R(1.5, 7, 2, 7.5, r=0, fill=True), surface="action")
g("View", A(8, 13, 7.5, 210, 330), A(8, 3, 7.5, 30, 150), C(8, 8, 2.5, fill=True, acc=True), surface="action")
g("Hide", A(8, 13, 7.5, 210, 330), A(8, 3, 7.5, 30, 150), C(8, 8, 2.5, fill=True),
  L(2, 2, 14, 14, gap=True, acc=True), surface="action")
g("SelectAll", P([(1.5, 4.5), (1.5, 1.5), (4.5, 1.5)]), P([(11.5, 1.5), (14.5, 1.5), (14.5, 4.5)]),
  P([(14.5, 11.5), (14.5, 14.5), (11.5, 14.5)]), P([(4.5, 14.5), (1.5, 14.5), (1.5, 11.5)]),
  L(7, 1.5, 9, 1.5), L(7, 14.5, 9, 14.5), L(1.5, 7, 1.5, 9), L(14.5, 7, 14.5, 9),
  P([(4.5, 8), (7, 10.5), (11.5, 5.5)], free=True, acc=True), surface="action")
g("ClearSelection", P([(1.5, 4.5), (1.5, 1.5), (4.5, 1.5)]), P([(11.5, 1.5), (14.5, 1.5), (14.5, 4.5)]),
  P([(14.5, 11.5), (14.5, 14.5), (11.5, 14.5)]), P([(4.5, 14.5), (1.5, 14.5), (1.5, 11.5)]),
  L(5.5, 5.5, 10.5, 10.5, acc=True), L(10.5, 5.5, 5.5, 10.5, acc=True), surface="action")
g("Lock", R(2.5, 7.5, 11, 7, fill=True), A(8, 5, 3, 180, 360), L(5, 5, 5, 7.5), L(11, 5, 11, 7.5),
  L(8, 10, 8, 12, inner=True, acc=True), surface="action")
g("Unlock", R(2.5, 7.5, 11, 7, fill=True), A(8, 5, 3, 180, 360), L(5, 5, 5, 7.5), L(11, 5, 11, 5.5),
  L(8, 10, 8, 12, inner=True, acc=True), surface="action")
g("Shield", PC([(8, 1.5), (14, 3.5), (14, 7.5), (12.5, 11.5), (8, 14.5), (3.5, 11.5), (2, 7.5), (2, 3.5)],
               free=True, fill=True), surface="action")
g("Permissions", C(5.5, 10.5, 4, fill=True), C(5.5, 10.5, 1.25, inner=True, acc=True),
  P([(8.3, 7.7), (14.5, 1.5)], free=True), L(12, 4, 14, 6), L(10, 6, 11.5, 7.5), surface="action")
g("Help", C(8, 8, 6.5, fill=True), A(8, 6, 2.5, 180, 450, inner=True, acc=True), L(8, 8.5, 8, 9.5, inner=True, acc=True),
  C(8, 11.8, 0.8, solid=True, inner=True, acc=True), surface="action")
g("Warning", PC([(8, 1.5), (14.8, 14), (1.2, 14)], free=True, rc=True, fill=True), L(8, 6, 8, 9.5, inner=True),
  C(8, 11.8, 0.7, solid=True, inner=True), surface="status")
g("Error", C(8, 8, 6.5, fill=True), L(5.5, 5.5, 10.5, 10.5, inner=True), L(10.5, 5.5, 5.5, 10.5, inner=True),
  surface="status")
g("Completed", C(8, 8, 6.5, fill=True), P([(5, 8.3), (7, 10.3), (11, 6)], free=True, inner=True, acc=True),
  surface="status")
g("Important", L(8, 1.5, 8, 10.5, w=1.5), C(8, 13.8, 0.9, solid=True), surface="status")
g("Clock", clock_face(fill=True), P([(8, 4), (8, 8), (11, 10)], free=True, inner=True, acc=True), surface="status")
g("History", A(8, 8, 6.5, 200, 520 - 20 + 20), P([(1.5, 3), (1.9, 6.1), (5, 5.7)], free=True),
  P([(8, 4.5), (8, 8), (10.5, 9.5)], free=True, acc=True), surface="status")

# ---------------------------------------------------------------- Settings navigation and system
g("System", *monitor(fill=True), surface="settings")
g("TVMonitor", *monitor(fill=True), surface="settings")
g("Devices", R(1.5, 3.5, 8, 11, fill=True), R(11.5, 6.5, 3, 8, r=1, fill=True, gap=True), surface="settings")
g("Personalize", PC([(8, 1.5), (11.8, 2.4), (14.1, 5), (14.5, 8.2), (12.6, 10.1), (10.2, 10), (9.3, 11.4), (9.6, 13.4),
  (8, 14.5), (4.6, 13.8), (2.2, 11.4), (1.5, 8), (2.6, 4.4), (5, 2.2)], free=True, fill=True),
  C(5.2, 6.8, 1, solid=True, inner=True, acc=True), C(8.2, 4.6, 1, solid=True, inner=True, acc=True),
  C(11.2, 6, 1, solid=True, inner=True, acc=True), C(4.8, 10.4, 1, solid=True, inner=True, acc=True), surface="settings")
g("AllApps", R(1.5, 1.5, 5, 5, fill=True), R(9.5, 1.5, 5, 5, fill=True), R(1.5, 9.5, 5, 5, fill=True),
  R(9.5, 9.5, 5, 5, fill=True, acc=True), surface="settings")
g("TimeLanguage", C(6.5, 6.5, 5, fill=True), L(1.5, 6.5, 11.5, 6.5, inner=True), A(13.4, 6.5, 6.9, 136, 224, inner=True),
  A(-0.4, 6.5, 6.9, 316, 404, inner=True), C(11.5, 11.5, 3, gap=True, fill=True, acc=True),
  P([(11.5, 10), (11.5, 11.5), (12.7, 12.3)], free=True, inner=True, acc=True), surface="settings")
g("Game", PC([(4.5, 3.5), (11.5, 3.5), (14.5, 11.5), (12.5, 13.5), (10, 11), (6, 11), (3.5, 13.5), (1.5, 11.5)],
             free=True, rc=(0, 1, 2, 3, 5, 6, 7), fill=True),
  L(4.5, 7.5, 6.5, 7.5, inner=True), L(5.5, 6.5, 5.5, 8.5, inner=True), C(10.5, 7.5, 0.7, solid=True, inner=True, acc=True),
  surface="settings")
g("EaseOfAccess", C(8, 2.5, 1.25, solid=True), L(2, 5.5, 14, 5.5), P([(8, 5.5), (8, 9.5), (4.5, 14.5)], free=True),
  L(8, 9.5, 11.5, 14.5), surface="settings")
g("UpdateRestore", A(8, 8, 6.5, 210, 520), P([(1.5, 2.5), (1.9, 6.1), (5.5, 5.5)], free=True, acc=True),
  L(8, 4.5, 8, 10, acc=True), P([(5.5, 7.5), (8, 10), (10.5, 7.5)], free=True, acc=True), surface="settings")
g("Bluetooth", P([(3.5, 4.5), (12, 11.5), (8, 14.5), (8, 1.5), (12, 4.5), (3.5, 11.5)], free=True), surface="settings")
g("Wifi", A(8, 14, 12.5, 225, 315), A(8, 14, 8.5, 225, 315), A(8, 14, 4.5, 225, 315, acc=True),
  DOT(8, 13.5, 1.25, acc=True), surface="settings")
g("Battery10", R(1.5, 4.5, 12, 7, fill=True), R(14.5, 6.5, 0.01, 3, r=0) if False else L(14.5, 6.5, 14.5, 9.5, w=1),
  R(3.5, 6.5, 2, 3, r=0, solid=True, inner=True, acc=True), surface="settings")
g("BatteryCharging9", R(1.5, 4.5, 12, 7, fill=True), L(14.5, 6.5, 14.5, 9.5),
  P([(8, 5.5), (5.5, 8.5), (9, 8), (6.5, 10.5)], free=True, inner=True, acc=True), surface="settings")
g("PowerButton", A(8, 8.5, 6, 300, 600), L(8, 1.5, 8, 7.5, acc=True), surface="settings")
g("Brightness", C(8, 8, 3, fill=True, acc=True), *[L(8 + 4.8 * math.cos(math.radians(a)), 8 + 4.8 * math.sin(math.radians(a)),
                                                   8 + 6.5 * math.cos(math.radians(a)), 8 + 6.5 * math.sin(math.radians(a)))
                                                 for a in range(0, 360, 45)], surface="settings")
g("Volume", speaker(fill=True), A(8.5, 8, 3, 300, 420, acc=True), A(8.5, 8, 6, 300, 420, acc=True), surface="settings")
g("Volume0", speaker(fill=True), surface="settings")
g("Volume1", speaker(fill=True), A(8.5, 8, 3, 300, 420, acc=True), surface="settings")
g("Mute", speaker(fill=True), L(10.5, 5.5, 14.5, 10.5, acc=True), L(14.5, 5.5, 10.5, 10.5, acc=True), surface="settings")
g("Airplane", PC([(8, 1.5), (9.2, 2.8), (9.2, 6.5), (14.5, 9.5), (14.5, 11), (9.2, 9.5), (9.2, 12.5), (11, 14),
                  (11, 14.8), (8, 14), (5, 14.8), (5, 14), (6.8, 12.5), (6.8, 9.5), (1.5, 11), (1.5, 9.5), (6.8, 6.5),
                  (6.8, 2.8)], free=True, fill=True), surface="settings")
g("QuietHours", PC(crescent(), free=True, fill=True), surface="settings")
g("MapPin", PC([(8, 14.5), (3.6, 9.1), (2.6, 5.5), (4.2, 2.6), (8, 1.5), (11.8, 2.6), (13.4, 5.5), (12.4, 9.1)],
               free=True, fill=True), C(8, 6.2, 2, inner=True, acc=True), surface="settings")
g("Microphone", R(5.5, 1.5, 5, 8, r=2.5, fill=True), A(8, 7, 5, 0, 180), L(8, 12, 8, 14.5), L(5, 14.5, 11, 14.5),
  surface="settings")
g("Camera", PC([(1.5, 4.5), (4.5, 4.5), (6, 2.5), (10, 2.5), (11.5, 4.5), (14.5, 4.5), (14.5, 13.5), (1.5, 13.5)],
               rc=(0, 5, 6, 7), fill=True), C(8, 8.5, 2.75, inner=True, acc=True), surface="settings")
g("Speakers", R(3.5, 1.5, 9, 13, fill=True), C(8, 10, 2.5, inner=True, acc=True), C(8, 4.8, 0.8, solid=True, inner=True),
  surface="settings")
g("Headphone", A(8, 9, 6.5, 180, 360), R(1.5, 9, 3, 5.5, r=1, fill=True), R(11.5, 9, 3, 5.5, r=1, fill=True),
  surface="settings")
g("KeyboardClassic", R(1.5, 3.5, 13, 9, fill=True), *[L(x, 6.5, x + 0.01, 6.5, w=1.25, inner=True) for x in (4, 6.5, 9.5, 12)],
  *[L(x, 8.5, x + 0.01, 8.5, w=1.25, inner=True) for x in (4, 6.5, 9.5, 12)], L(5.5, 10.5, 10.5, 10.5, inner=True, acc=True),
  surface="settings")
g("Mouse", R(3.5, 1.5, 9, 13, r=4.5, fill=True), L(8, 1.5, 8, 6.5, inner=True), L(3.5, 6.5, 12.5, 6.5, inner=True, acc=True),
  surface="settings")
g("Project", R(1.5, 3.5, 13, 8, fill=True), C(5.5, 7.5, 2, inner=True, acc=True), L(9.5, 6.5, 12, 6.5, inner=True),
  L(4.5, 14.5, 4.5, 11.5), L(11.5, 14.5, 11.5, 11.5), surface="settings")
g("Ringer", *bell(), surface="settings")
g("ActionCenter", PC([(1.5, 2.5), (14.5, 2.5), (14.5, 11.5), (6, 11.5), (2.5, 14.5), (2.5, 11.5), (1.5, 11.5)],
                     rc=(0, 1, 2, 6), fill=True), L(4.5, 5.5, 11.5, 5.5, inner=True, acc=True),
  L(4.5, 8.5, 9.5, 8.5, inner=True, acc=True), surface="settings")
g("Lightbulb", PC(arcpts(8, 6.5, 5, 140, 400) + [(10.5, 11), (5.5, 11)], free=True, fill=True),
  L(5.5, 13, 10.5, 13), L(6.5, 14.8, 9.5, 14.8), surface="settings")
g("Color", PC([(8, 1.2)] + arcpts(8, 9.5, 5, 330, 210), free=True, fill=True, acc=True), surface="settings")
g("Font", P([(1.5, 14.5), (6, 1.5), (10.5, 14.5)], free=True), L(3.3, 9.5, 8.7, 9.5),
  L(14.5, 8.5, 14.5, 14.5, acc=True), C(12.3, 11.5, 2.2, acc=True), surface="settings")
g("Emoji", C(8, 8, 6.5, fill=True), C(5.7, 6.5, 0.8, solid=True, inner=True), C(10.3, 6.5, 0.8, solid=True, inner=True),
  A(8, 8.5, 3.5, 30, 150, inner=True, acc=True), surface="settings")
g("LocaleLanguage", P([(1.5, 3.5), (8.5, 3.5)]), L(5, 1.5, 5, 3.5), P([(7, 3.5), (5, 8.5), (2, 10.5)], free=True),
  P([(3.5, 6), (6, 9), (8, 9.5)], free=True), P([(8.5, 14.5), (11.5, 6.5), (14.5, 14.5)], free=True, acc=True),
  L(9.6, 11.8, 13.4, 11.8, acc=True), surface="settings")
g("Globe", C(8, 8, 6.5, fill=True), L(1.5, 8, 14.5, 8, inner=True), A(13.54, 8, 8.54, 130.4, 229.6, inner=True),
  A(2.46, 8, 8.54, 310.4, 409.6, inner=True), surface="settings")
g("DeveloperTools", R(1.5, 2.5, 13, 11, fill=True), P([(4.5, 6), (6.5, 8), (4.5, 10)], free=True, inner=True, acc=True),
  L(8, 10.5, 11.5, 10.5, inner=True), surface="settings")
g("Feedback", PC([(1.5, 2.5), (14.5, 2.5), (14.5, 11.5), (6, 11.5), (2.5, 14.5), (2.5, 11.5), (1.5, 11.5)],
                 rc=(0, 1, 2, 6), fill=True), L(8, 4.5, 8, 7.5, inner=True, acc=True),
  C(8, 9.3, 0.6, solid=True, inner=True, acc=True), surface="settings")
g("Shop", PC([(1.5, 5.5), (14.5, 5.5), (14.5, 14.5), (1.5, 14.5)], rc=(2, 3), fill=True),
  A(8, 5.5, 3.5, 180, 360), surface="settings")
g("SignOut", P([(7.5, 2.5), (2.5, 2.5), (1.5, 3.5), (1.5, 12.5), (2.5, 13.5), (7.5, 13.5)], free=True),
  L(5.5, 8, 14.5, 8, acc=True), P([(11, 4.5), (14.5, 8), (11, 11.5)], free=True, acc=True), surface="settings")
g("Diagnostic", R(1.5, 2.5, 13, 11, fill=True), P([(1.5, 8.5), (4.5, 8.5), (6, 5.5), (8.5, 11), (10, 8.5), (14.5, 8.5)],
                                                   free=True, inner=True, acc=True), surface="settings")
g("Calculator", R(2.5, 1.5, 11, 13, fill=True), R(4.5, 3.5, 7, 3, r=0, inner=True, acc=True),
  *[L(x, y, x + 0.01, y, w=1.5, inner=True) for x in (5, 8, 11) for y in (9.5, 12)], surface="settings")
g("Repair", A(10.5, 5.5, 4, 20, 300), PC([(7.3, 7.6), (8.4, 8.7), (3, 14.6), (1.4, 13)], free=True, fill=True, rc=(2, 3)),
  surface="settings")

# ---------------------------------------------------------------- File Explorer
g("Folder", folder(fill=True), L(1.5, 6.5, 14.5, 6.5, inner=True), surface="explorer")
g("OpenFolderHorizontal", P([(1.5, 13.5), (1.5, 3.5), (2.5, 2.5), (6, 2.5), (7.5, 4), (12.5, 4), (13.5, 5), (13.5, 7)],
                            free=True), PC([(1.5, 13.5), (4, 7.5), (15, 7.5), (12.5, 13.5)], free=True, fill=True, acc=True),
  surface="explorer")
g("NewFolder", PC([(1.5, 2.5), (6, 2.5), (7.5, 4), (14.5, 4), (14.5, 7.5)], free=True) if False else
  P([(8.5, 13.5), (2.5, 13.5), (1.5, 12.5), (1.5, 3.5), (2.5, 2.5), (6, 2.5), (7.5, 4), (13.5, 4), (14.5, 5), (14.5, 8.5)],
    free=True), badge_cut(12, 12, 3.6), L(12, 9.5, 12, 14.5, acc=True), L(9.5, 12, 14.5, 12, acc=True), surface="explorer")
g("Document", page(fill=True), page_fold(inner=True), L(5, 8.5, 11, 8.5, inner=True), L(5, 11.5, 11, 11.5, inner=True),
  surface="explorer")
g("Page", page(fill=True), page_fold(inner=True), surface="explorer")
g("Video", R(1.5, 3.5, 9, 9, fill=True), PC([(10.5, 7), (14.5, 4.5), (14.5, 11.5), (10.5, 9)], free=True, fill=True, acc=True),
  surface="explorer")
g("MusicNote", C(4.5, 12, 2.5, fill=True), C(12, 10.5, 2.5, fill=True), P([(7, 12), (7, 3), (14.5, 1.5), (14.5, 10.5)],
                                                                            free=True), L(7, 6, 14.5, 4.5, acc=True), surface="explorer")
g("Library", R(1.5, 1.5, 3, 13, r=0.5, fill=True), R(6, 1.5, 3, 13, r=0.5, fill=True),
  PC([(10.5, 2.8), (13.2, 2.1), (14.6, 14.1), (11.9, 14.8)], free=True, fill=True, acc=True), surface="explorer")
g("HardDrive", R(1.5, 4.5, 13, 7, fill=True), L(4, 8, 7, 8, inner=True), C(11.5, 8, 0.8, solid=True, inner=True, acc=True),
  surface="explorer")
g("USB", R(4.5, 6.5, 7, 8, r=1, fill=True), R(6, 1.5, 4, 5, r=0), L(7, 3.5, 7, 4.5, inner=True), L(9, 3.5, 9, 4.5),
  surface="explorer")
g("Network", R(5.5, 1.5, 5, 4, fill=True), R(1.5, 10.5, 5, 4, fill=True), R(9.5, 10.5, 5, 4, fill=True),
  P([(8, 5.5), (8, 8), (4, 8), (4, 10.5)], acc=True), P([(8, 8), (12, 8), (12, 10.5)], acc=True), surface="explorer")
g("Cloud", PC(arcpts(4.5, 10.5, 3, 90, 250) + arcpts(8.5, 7.5, 4.5, 200, 330) + arcpts(12, 10.3, 3.2, 290, 90),
  free=True, fill=True), surface="explorer")
g("Mail", R(1.5, 3.5, 13, 9, fill=True), P([(1.5, 4.5), (8, 9), (14.5, 4.5)], free=True, inner=True, acc=True),
  surface="explorer")
g("CellPhone", R(4.5, 1.5, 7, 13, r=1.5, fill=True), L(7, 12.5, 9, 12.5, inner=True, acc=True), surface="explorer")
g("ZipFolder", page(fill=True), page_fold(inner=True), L(7.5, 1.5, 7.5, 3, inner=True), L(7.5, 4.5, 7.5, 6, inner=True),
  R(6.5, 8.5, 2, 3, r=0, inner=True, acc=True), surface="explorer")
g("MoveToFolder", folder(fill=True), badge_cut(11.5, 11.5, 4), L(8.5, 11.5, 14.5, 11.5, acc=True),
  P([(12, 9), (14.5, 11.5), (12, 14)], free=True, acc=True), surface="explorer")
g("List", *[L(x, y, x + 0.01, y, w=1.75) for x in (2.5,) for y in (3.5, 8, 12.5)],
  *[L(5.5, y, 14.5, y) for y in (3.5, 8, 12.5)], surface="explorer")
g("BulletedList", *[DOT(2.5, y, 1) for y in (3.5, 8, 12.5)], *[L(5.5, y, 14.5, y) for y in (3.5, 8, 12.5)], surface="explorer")
g("ViewAll", R(1.5, 1.5, 5, 5, fill=True), R(9.5, 1.5, 5, 5, fill=True), R(1.5, 9.5, 5, 5, fill=True),
  R(9.5, 9.5, 5, 5, fill=True), surface="explorer")
g("GridView", *[R(x, y, 3, 3, r=0.5, fill=True) for x in (1.5, 6.5, 11.5) for y in (1.5, 6.5, 11.5)], surface="explorer")
g("Tiles", R(1.5, 1.5, 6, 6, fill=True), R(9.5, 1.5, 5, 3, fill=True), R(9.5, 6.5, 5, 1, r=0.5, fill=True),
  R(1.5, 9.5, 13, 5, fill=True), surface="explorer")
g("PreviewLink", R(1.5, 1.5, 13, 13, fill=True), L(1.5, 5.5, 14.5, 5.5, inner=True), R(8.5, 7.5, 4, 5, r=0, inner=True, acc=True),
  surface="explorer")
g("OpenWith", R(1.5, 1.5, 5, 5, fill=True), R(9.5, 1.5, 5, 5, fill=True), R(1.5, 9.5, 5, 5, fill=True),
  L(12, 9.5, 12, 14.5, acc=True), L(9.5, 12, 14.5, 12, acc=True), surface="explorer")
g("Recent", clock_face(fill=True), P([(8, 4.5), (8, 8), (10.5, 9.5)], free=True, inner=True, acc=True), surface="explorer")
g("Home", PC([(1.5, 7.5), (8, 1.5), (14.5, 7.5)], free=True) if False else
  P([(1.5, 7.5), (8, 1.5), (14.5, 7.5)], free=True),
  PC([(3, 6.2), (3, 14.5), (6.5, 14.5), (6.5, 10.5), (9.5, 10.5), (9.5, 14.5), (13, 14.5), (13, 6.2)], free=True, fill=True,
     rc=(1, 7)), surface="explorer")

# ---------------------------------------------------------------- media
g("Play", PC([(3.5, 1.5), (14, 8), (3.5, 14.5)], free=True, rc=True, fill=True), surface="media")
g("Pause", R(3.5, 2, 2.5, 12, r=1, fill=True), R(10, 2, 2.5, 12, r=1, fill=True), surface="media")
g("Stop", R(2.5, 2.5, 11, 11, fill=True), surface="media")
g("RepeatAll", P([(2.5, 9), (2.5, 6), (3.5, 5), (14, 5)], free=True), P([(11.5, 2.5), (14, 5), (11.5, 7.5)], free=True),
  P([(13.5, 7), (13.5, 10), (12.5, 11), (2, 11)], free=True), P([(4.5, 8.5), (2, 11), (4.5, 13.5)], free=True), surface="media")
g("Shuffle", P([(1.5, 4), (4.5, 4), (11, 12), (14.5, 12)], free=True), P([(1.5, 12), (4.5, 12), (6.3, 9.8)], free=True),
  P([(9.2, 6.2), (11, 4), (14.5, 4)], free=True), P([(12.5, 2), (14.5, 4), (12.5, 6)], free=True, acc=True),
  P([(12.5, 10), (14.5, 12), (12.5, 14)], free=True, acc=True), surface="media")

# ---------------------------------------------------------------- text editing
g("Bold", L(3.5, 1.5, 3.5, 14.5, w=1.5), L(3.5, 1.5, 8.5, 1.5, w=1.5), A(8.5, 4.5, 3, 270, 450, w=1.5),
  L(3.5, 7.5, 9.5, 7.5, w=1.5), A(9.5, 11, 3.5, 270, 450, w=1.5), L(9.5, 14.5, 3.5, 14.5, w=1.5), surface="text")
g("Italic", L(6.5, 1.5, 13.5, 1.5), L(2.5, 14.5, 9.5, 14.5), L(10, 1.5, 6, 14.5), surface="text")
g("Underline", P([(3.5, 1.5), (3.5, 7.5), (4.8, 10.4), (8, 11.5), (11.2, 10.4), (12.5, 7.5), (12.5, 1.5)], free=True),
  L(2.5, 14.5, 13.5, 14.5, acc=True), surface="text")
g("AlignLeft", L(1.5, 2.5, 14.5, 2.5), L(1.5, 6, 10.5, 6), L(1.5, 9.5, 14.5, 9.5), L(1.5, 13, 10.5, 13), surface="text")
g("AlignCenter", L(1.5, 2.5, 14.5, 2.5), L(3.5, 6, 12.5, 6), L(1.5, 9.5, 14.5, 9.5), L(3.5, 13, 12.5, 13), surface="text")
g("AlignRight", L(1.5, 2.5, 14.5, 2.5), L(5.5, 6, 14.5, 6), L(1.5, 9.5, 14.5, 9.5), L(5.5, 13, 14.5, 13), surface="text")
g("FontSize", P([(1.5, 14.5), (5, 4.5), (8.5, 14.5)], free=True), L(2.8, 10.8, 7.2, 10.8),
  P([(9.5, 14.5), (12, 7.5), (14.5, 14.5)], free=True, acc=True), L(10.4, 12, 13.6, 12, acc=True), surface="text")
g("Highlight", PC([(9, 1.5), (14.5, 7), (8.5, 13), (3, 7.5)], free=True, fill=True), P([(3, 7.5), (1.5, 9), (1.5, 11.5)],
                                                                                         free=True), L(1.5, 14.5, 14.5, 14.5, acc=True),
  surface="text")
