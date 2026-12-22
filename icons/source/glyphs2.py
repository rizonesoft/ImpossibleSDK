"""Impossible Symbols v2 glyph definitions. Each glyph is drawn for the grid it is given.

Conventions (16 grid; the 20 grid follows the same intent with its own numbers):
  - A 1-unit stroke whose edge must be crisp sits on a pixel centre (x.5).
  - A glyph built on one straight centre line (Add, arrows) uses the pixel row/column
    just above/left of the true centre (7.5 at 16, 9.5 at 20) and is symmetric about it.
  - Circles are placed so their extremes land on pixel edges (centre +- (r + 0.5) whole).
"""
from copy import copy as copy_part
import functools
import math
import re

from cutback import cut_back
from core import _cmds, fmt, Part, Path, Grid, circle, rrect, arc, poly, finish, flip

GLYPHS = {}


def glyph(name, meaning, small=False, offcentre=False, styles=("regular", "filled"), approved="", into=GLYPHS, mirror=False):
    """approved: who approved this exact drawing and when. Its geometry is the specification (source/approved/), so
    finish() leaves it alone. into: the part of the set it belongs to, GLYPHS here or MORE in more.py. mirror: whether a
    symbol of MORE flips right to left (export.mirrors() says it for GLYPHS)."""
    def deco(fn):
        kept = functools.cache(fn if approved else (lambda n: finish(fn(n), n)))    # drawn once per grid

        def draw(n):
            return [copy_part(p) for p in kept(n)]
        into[name] = {"fn": draw, "raw": fn, "meaning": meaning, "small": small, "offcentre": offcentre, "styles": styles,
                      "approved": approved, "mirror": mirror}
        return fn
    return deco


def mirrored(name, base):
    """The Mirrored symbol of a base that is defined already: the base drawing flipped, exactly."""
    b = GLYPHS[base]
    GLYPHS[name] = {**b, "fn": lambda n: flip(b["fn"](n), n), "mirror_of": base, "approved": "",
                    "meaning": f"the right-to-left form of {base} ({b['meaning']}): its exact mirror image, so what sits "
                               f"left of centre there sits right of centre here"}


def mid(n):
    return n / 2 - 0.5          # 7.5 at 16, 9.5 at 20


@glyph("Add", "add a new item", styles=("regular",))
def add(n):
    m, a, b = mid(n), 1.5, n - 2.5   # equal arms, symmetric about the m pixel row and column
    return [Part(Path().M(m, a).V(b).s(), name="v", join=("h",)),
            Part(Path().M(a, m).H(b).s(), name="h", join=("v",))]


@glyph("Cancel", "cancel, close a dialog", styles=("regular",))
def cancel(n):
    a, b = 1.5, n - 1.5
    return [Part(Path().M(a, a).L(b, b).s(), name="d1", join=("d2",)),
            Part(Path().M(b, a).L(a, b).s(), name="d2", join=("d1",))]


@glyph("ChevronDown", "expand, open a drop-down", styles=("regular",))
def chevron_down(n):
    return chevron(n, "down", 6 if n == 16 else 8)


@glyph("Back", "go back", styles=("regular",))
def back(n):
    m = mid(n)
    tip, tail = 1.5, n - 1.5
    head = m - 1.5                    # head arms reach 1.5 and 2m - 1.5
    return [Part(Path().M(tail, m).H(tip).s(), name="shaft", join=("head",)),
            Part(Path().M(tip + head, m - head).L(tip, m).L(tip + head, m + head).s(), name="head",
                 join=("shaft",))]


@glyph("Search", "search", styles=("regular", "filled"))
def search(n):
    if n == 16:
        cx = cy = 6.5; r = 5.0; end = 14.5
    else:
        cx = cy = 8.0; r = 6.5; end = 18.5
    start = cx + r * math.sqrt(0.5)          # on the ring itself, so nothing shows inside the lens
    return [Part(circle(cx, cy, r), name="lens", fill=True, closed=True, join=("handle",)),
            Part(Path().M(start, start).L(end, end).s(), name="handle", join=("lens",))]


def gear(cx, cy, ro, ri, teeth, half_tooth):
    """A gear from true arcs: each tooth has parallel flanks half_tooth either side of its axis
    (so the top and bottom teeth have straight sides on pixel centres), its top on ro, valleys on ri."""
    p = Path()
    step = 360 / teeth

    def at(ang, r_, side):
        ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        vx, vy = -uy, ux
        t = math.sqrt(r_ * r_ - half_tooth * half_tooth)
        return (cx + ux * t + vx * side * half_tooth, cy + uy * t + vy * side * half_tooth)
    for i in range(teeth):
        a = -90 + i * step
        r0, t0, t1, r1 = at(a, ri, -1), at(a, ro, -1), at(a, ro, 1), at(a, ri, 1)
        if i == 0:
            p.M(*r0)
        p.L(*t0).A(ro, *t1).L(*r1)
        p.A(ri, *at(a + step, ri, -1))
    return p.Z().s()


@glyph("Settings", "settings", styles=("regular", "filled", "accent"))
def settings(n):
    c = n / 2
    ro, ri, ht = (6.5, 4.6, 1.5) if n == 16 else (8.5, 6.2, 2.5)
    hub = 2.5 if n == 16 else 3.5      # ring extremes on whole pixels
    return [Part(gear(c, c, ro, ri, 6, ht), name="gear", fill=True, closed=True),
            Part(circle(c, c, hub), name="hub", inner=True, acc=True, closed=True, knock_solid=True)]


@glyph("Folder", "a folder", styles=("regular", "filled"))
def folder(n):
    if n == 16:
        x0, x1, ytab, ybody, y1, tab_end, slope = 1.5, 14.5, 2.5, 4.5, 13.5, 6.5, 2.0
    else:
        x0, x1, ytab, ybody, y1, tab_end, slope = 1.5, 18.5, 3.5, 5.5, 16.5, 7.5, 2.0
    pts = [(x0, ytab), (tab_end, ytab), (tab_end + slope, ybody), (x1, ybody), (x1, y1), (x0, y1)]
    return [Part(poly(pts, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="folder", fill=True, closed=True)]


@glyph("Copy", "copy", styles=("regular", "filled", "accent"))
def copy(n):
    # back sheet: top and left edges with short returns that stop 1 px clear of the front sheet
    if n == 16:
        f0, f1, b0, e = 4.5, 14.5, 1.5, 11.5
    else:
        f0, f1, b0, e = 5.5, 18.5, 1.5, 14.5
    back = Path().M(f0 - 2, e).H(b0 + 0.5).A(0.5, b0, e - 0.5).V(b0 + 0.5).A(0.5, b0 + 0.5, b0).H(e - 0.5).A(0.5, e, b0 + 0.5).V(f0 - 2).s()
    return [Part(back, name="back"),
            Part(rrect(f0, f0, f1, f1, 0.5), name="front", fill=True, closed=True, acc=True)]


# ---- direction transforms about the grid centre (exact: x.5 stays x.5 on an even grid) ----
def turn(pts, n, d):
    """Map points drawn pointing LEFT to direction d (left, right, up, down)."""
    if d == "left":
        return pts
    if d == "right":
        return [(n - x, y) for x, y in pts]
    if d == "up":
        return [(y, x) for x, y in pts]
    return [(y, n - x) for x, y in pts]


def lines(*pts_lists, **kw):
    return [Part(poly(p), **kw) for p in pts_lists]


def chevron(n, d, half_w):
    """45-degree arms, every point on a pixel centre; every direction has the same box, centred on m."""
    m = mid(n)
    h = int(round(half_w))
    a = n / 2 - h / 2 if h % 2 else n / 2 - h / 2 - 0.5   # odd depth: truly centred; even: above-left
    if d == "left":
        pts = [(a + h, m - h), (a, m), (a + h, m + h)]
    elif d == "right":
        pts = [(a, m - h), (a + h, m), (a, m + h)]
    elif d == "up":
        pts = [(m - h, a + h), (m, a), (m + h, a + h)]
    else:
        pts = [(m - h, a), (m, a + h), (m + h, a)]
    return [Part(poly(pts), name="chev")]


for _d in ("Up", "Left", "Right"):
    glyph(f"Chevron{_d}", f"chevron pointing {_d.lower()}", styles=("regular",))(
        lambda n, _d=_d: chevron(n, _d.lower(), 6 if n == 16 else 8))
for _size, _hw in (("Med", 5.0), ("Small", 4.0)):
    for _d in ("Down", "Up", "Left", "Right"):
        glyph(f"Chevron{_d}{_size}", f"{_size.lower()} chevron pointing {_d.lower()}; deliberately smaller than the full chevron: it spans {int(_hw*2)} of 16 px", small=True, styles=("regular",))(
            lambda n, _d=_d, _hw=_hw: chevron(n, _d.lower(), _hw if n == 16 else _hw + 1))


def caret(n, d):
    if n == 16:
        pts = [(10, 4), (10, 12), (6, 8)]
    else:
        pts = [(12, 5), (12, 15), (7, 10)]
    pts = turn(pts, n, d)
    return [Part(poly(pts, closed=True), role="solid", name="caret")]


for _d in ("Left", "Right", "Up", "Down"):
    glyph(f"Caret{_d}Solid8", f"small solid caret pointing {_d.lower()}", small=True, styles=("regular",))(
        lambda n, _d=_d: caret(n, _d.lower()))


def arrow(n, d):
    m = mid(n)
    tip, tail = 1.5, n - 1.5
    head = m - 1.5
    shaft = [(tail, m), (tip, m)]
    hd = [(tip + head, m - head), (tip, m), (tip + head, m + head)]
    if d in ("up", "down"):
        # rotate about (m, m) so the shaft stays on the m pixel column
        rot = (lambda p: (p[1], p[0])) if d == "up" else (lambda p: (p[1], 2 * m - p[0] + 0))
        shaft, hd = [rot(p) for p in shaft], [rot(p) for p in hd]
        if d == "down":
            shaft = [(x, y + (n - 1.5 - 13.5 if n == 16 else n - 1.5 - 17.5)) for x, y in shaft]
            hd = [(x, y + (n - 1.5 - 13.5 if n == 16 else n - 1.5 - 17.5)) for x, y in hd]
    elif d == "right":
        shaft = [(n - x, y) for x, y in shaft]
        hd = [(n - x, y) for x, y in hd]
    return [Part(poly(shaft), name="shaft", join=("head",)), Part(poly(hd), name="head", join=("shaft",))]


glyph("Forward", "go forward", styles=("regular",))(lambda n: arrow(n, "right"))
glyph("Up", "up, go to the parent", styles=("regular",))(lambda n: arrow(n, "up"))
glyph("Down", "down", styles=("regular",))(lambda n: arrow(n, "down"))


@glyph("GlobalNavButton", "open the navigation menu (hamburger)", styles=("regular",))
def nav(n):
    m = mid(n)
    gap = 5 if n == 16 else 6
    return [Part(Path().M(1.5, y).H(n - 1.5).s(), name=f"l{i}") for i, y in enumerate((m - gap, m, m + gap))]


@glyph("More", "more options (ellipsis)", small=True, styles=("regular",))
def more(n):
    c = n / 2
    dx = 5 if n == 16 else 6
    return [Part(circle(c + k * dx, c, 1.0), role="solid", name=f"dot{k}") for k in (-1, 0, 1)]


@glyph("CheckMark", "a check mark: done, selected", styles=("regular",))
def checkmark(n):
    if n == 16:
        pts = [(1.5, 8.5), (5.5, 12.5), (14.5, 3.5)]
    else:
        pts = [(1.5, 10.5), (6.5, 15.5), (18.5, 3.5)]
    return [Part(poly(pts), name="check")]


glyph("Accept", "accept", styles=("regular",))(checkmark)


@glyph("CheckboxIndeterminate", "the mark of a checkbox in the mixed state: a bar. Brand gives a mark that must outweigh its checkbox frame a 2-unit weight, as the check is, so the bar is 2 px thick by rule", small=True, styles=("regular",))
def indeterminate(n):
    if n == 16:
        return [Part(rrect(3, 7, 13, 9, 0.25), role="solid", name="bar")]
    return [Part(rrect(4, 9, 16, 11, 0.25), role="solid", name="bar")]


@glyph("RadioBullet", "the dot of a selected radio button", small=True, styles=("regular",))
def radio(n):
    return [Part(circle(n / 2, n / 2, 4.0 if n == 16 else 5.0), role="solid", name="dot")]


@glyph("CircleFill", "a filled circle", styles=("regular",))
def circlefill(n):
    return [Part(circle(n / 2, n / 2, n / 2 - 1), role="solid", name="disc")]


@glyph("DashKey", "a dash", small=True, styles=("regular",))
def dash(n):
    m = mid(n)
    return [Part(Path().M(2.5, m).H(n - 3.5).s(), name="dash")]


@glyph("Asterisk", "an asterisk: required field", styles=("regular",))
def asterisk(n):
    m = mid(n)
    L = m - 1.5
    dx, dy = L * math.cos(math.radians(30)), L * math.sin(math.radians(30))
    return [Part(Path().M(m, 1.5).V(2 * m - 1.5).s(), name="v", join=("a", "b")),
            Part(Path().M(m - dx, m - dy).L(m + dx, m + dy).s(), name="a", join=("v", "b")),
            Part(Path().M(m + dx, m - dy).L(m - dx, m + dy).s(), name="b", join=("v", "a"))]


@glyph("Clear", "clear a text box (small x)", small=True, styles=("regular",))
def clear(n):
    a, b = (3.5, 12.5) if n == 16 else (4.5, 15.5)
    return [Part(Path().M(a, a).L(b, b).s(), name="d1", join=("d2",)),
            Part(Path().M(b, a).L(a, b).s(), name="d2", join=("d1",))]


# ---------------------------------------------------------------- batch 3: template glyphs
def px(x, y, **kw):
    """One whole pixel, by its centre: the tip of a chevron or the corner of a zigzag, which a round join inks only in part."""
    return Part(rrect(x - 0.5, y - 0.5, x + 0.5, y + 0.5, 0), role="solid", name=kw.pop("name", f"px{x:g}{y:g}"), **kw)


def flipx(pts, n):
    return [(n - x, y) for x, y in pts]


def head(tip, dirn, size, spread=135):
    """Two arrowhead arms of length size, (180 - spread) degrees either side of the travel direction."""
    dx, dy = dirn
    ln = math.hypot(dx, dy); dx, dy = dx / ln, dy / ln
    out = []
    for s in (1, -1):
        c, si = math.cos(math.radians(spread * s)), math.sin(math.radians(spread * s))
        rx, ry = dx * c - dy * si, dx * si + dy * c
        out.append((tip[0] + rx * size, tip[1] + ry * size))
    return [out[0], tip, out[1]]


def body(x0, yt, x1, y1, R):
    """A person's body: flat top on a pixel centre with shoulder radius R, square base corners rounded 0.5."""
    return (Path().M(x0, y1 - 0.5).V(yt + R).A(R, x0 + R, yt).H(x1 - R).A(R, x1, yt + R).V(y1 - 0.5)
            .A(0.5, x1 - 0.5, y1).H(x0 + 0.5).A(0.5, x0, y1 - 0.5).Z().s())


@glyph("Contact", "a person: account, contact")
def contact(n):
    if n == 16:
        head, b = (8, 4, 2.5), (2.5, 9.5, 13.5, 14.5, 3.0)
    else:
        head, b = (10, 5, 3.5), (3.5, 11.5, 16.5, 18.5, 4.0)
    return [Part(circle(*head), name="head", fill=True, closed=True),
            Part(body(*b), name="body", fill=True, closed=True)]


@glyph("People", "people: a group, contacts")
def people(n):
    if n == 16:
        bh, bb, fh, fb = (5, 4, 1.5), (1.5, 8.5, 8.5, 12.5, 2.5), (11, 5, 2.5), (6.5, 10.5, 14.5, 14.5, 3.0)
    else:
        bh, bb, fh, fb = (6, 5, 2.5), (1.5, 10.5, 10.5, 15.5, 3.0), (13.5, 6.5, 3.0), (8.5, 12.5, 18.5, 18.5, 4.0)
    return [Part(circle(*bh), name="bhead", fill=True, closed=True),
            Part(body(*bb), name="bbody", fill=True, closed=True),
            Part(circle(*fh), name="fhead", fill=True, closed=True, gap=True),
            Part(body(*fb), name="fbody", fill=True, closed=True, gap=True)]


def star_pts(n, solid=False):
    R = (7.85 if n == 16 else 9.85) if solid else (7.15 if n == 16 else 9.3)
    ri = R * 0.47
    cy = n / 2 + 0.0955 * R          # vertically centres the star's extremes
    pts = []
    for i in range(10):
        a = math.radians(-90 + i * 36)
        r = R if i % 2 == 0 else ri
        pts.append((n / 2 + r * math.cos(a), cy + r * math.sin(a)))
    return pts


@glyph("FavoriteStar", "favourite (outline star)")
def star(n):
    return [Part(poly(star_pts(n), closed=True, r=0.3), name="star", fill=True, closed=True)]


@glyph("FavoriteStarFill", "favourite, set (filled star)", styles=("regular",))
def star_fill(n):
    return [Part(poly(star_pts(n, solid=True), closed=True, r=0.3), role="solid", name="star")]


@glyph("Calendar", "a calendar, a date")
def calendar(n):
    if n == 16:
        frame, hdr, dots = (1.5, 1.5, 14.5, 14.5), 4.5, [(4, 7), (7, 7), (10, 7), (4, 10), (7, 10)]
    else:
        frame, hdr, dots = (1.5, 1.5, 18.5, 18.5), 5.5, [(5, 9), (9, 9), (13, 9), (5, 13), (9, 13)]
    x0, y0, x1, y1 = frame
    out = [Part(rrect(x0, y0, x1, y1, 0.5), name="frame", fill=True, closed=True),
           Part(Path().M(x0, hdr).H(x1).s(), name="header", inner=True, join=("frame",),
                # Filled: the header opening matches Regular's, from under the frame top down to the header line
                knock_d=Path().M(x0 + 0.5, y0 + 0.5).H(x1 - 0.5).V(hdr - 0.5).H(x0 + 0.5).Z().s(), knock_solid=True)]
    for i, (x, y) in enumerate(dots):
        out.append(Part(rrect(x, y, x + 2, y + 2, 0), role="solid", inner=True, name=f"d{i}"))
    return out


@glyph("AspectRatio", "aspect ratio", styles=("regular", "filled", "accent"))
def aspect(n):
    if n == 16:
        f, a, b = (1.5, 3.5, 14.5, 12.5), [(4.5, 7.5), (4.5, 5.5), (6.5, 5.5)], [(11.5, 8.5), (11.5, 10.5), (9.5, 10.5)]
    else:
        f, a, b = (1.5, 4.5, 18.5, 15.5), [(4.5, 9.5), (4.5, 7.5), (6.5, 7.5)], [(15.5, 10.5), (15.5, 12.5), (13.5, 12.5)]
    return [Part(rrect(*f, 0.5), name="frame", fill=True, closed=True),
            Part(poly(a), name="ca", inner=True, acc=True), Part(poly(b), name="cb", inner=True, acc=True)]


def prevnext(n, nxt):
    if n == 16:
        bar, tri = [(1.5, 1.5), (1.5, 14.5)], [(14.5, 1.5), (14.5, 14.5), (3.5, 8)]
    else:
        bar, tri = [(1.5, 1.5), (1.5, 18.5)], [(18.5, 1.5), (18.5, 18.5), (4.5, 10)]
    if nxt:
        bar, tri = flipx(bar, n), flipx(tri, n)
    return [Part(poly(bar), name="bar"), Part(poly(tri, closed=True, r=0.5), name="tri", fill=True, closed=True)]


glyph("Previous", "previous track")(lambda n: prevnext(n, False))
glyph("Next", "next track")(lambda n: prevnext(n, True))


@glyph("Picture", "a picture, an image", styles=("regular", "filled", "accent"))
def picture(n):
    if n == 16:
        f, sun, mtn, kmtn = (1.5, 2.5, 14.5, 13.5), (10.5, 6.5, 2.0), [(1.5, 11.5), (5.5, 7.5), (11.5, 13.5)], [(2.5, 10.5), (5.5, 7.5), (10.5, 12.5)]
    else:
        f, sun, mtn, kmtn = (1.5, 3.5, 18.5, 16.5), (13.5, 7.5, 2.0), [(1.5, 14.5), (6.5, 9.5), (13.5, 16.5)], [(2.5, 13.5), (6.5, 9.5), (12.5, 15.5)]
    return [Part(rrect(*f, 0.5), name="frame", fill=True, closed=True, join=("mtn",)),
            Part(circle(*sun), name="sun", inner=True, acc=True, closed=True, knock_solid=True),
            Part(poly(mtn), name="mtn", inner=True, join=("frame",), knock_d=poly(kmtn))]


@glyph("Characters", "characters, fonts (A and a)", styles=("regular", "accent"))
def characters(n):
    if n == 16:
        # the a is about half the capital's height; the A's apex sits on a pixel centre
        A, bar, cx, cy, r, stem = [(1.5, 14.5), (4.5, 1.5), (7.5, 14.5)], 10.5, 12, 12, 2.5, (14.5, 9.5, 14.5)
    else:
        A, bar, cx, cy, r, stem = [(1.5, 18.5), (5.5, 1.5), (9.5, 18.5)], 13.5, 15, 15, 3.5, (18.5, 11.5, 18.5)
    (ax0, ay0), (ax1, ay1), (ax2, ay2) = A
    t = (ay0 - bar) / (ay0 - ay1)
    xl, xr = ax0 + (ax1 - ax0) * t, ax2 - (ax2 - ax1) * t
    return [Part(poly(A), name="A", join=("bar",)), Part(Path().M(xl, bar).H(xr).s(), name="bar", join=("A",)),
            Part(circle(cx, cy, r), name="bowl", acc=True, closed=True, join=("stem",)),
            Part(Path().M(stem[0], stem[1]).V(stem[2]).s(), name="stem", acc=True, join=("bowl",))]


def ring_glyph(n):
    # a circle centred on the stem column, so a 1 px stem is centred in it
    return (7.5, 7.5, 6.0) if n == 16 else (9.5, 9.5, 8.0)


@glyph("Info", "information: an i in a circle. The i is a 2 px solid stem and dot so it is both crisp and exactly centred in a circle that fills the box")
def info(n):
    if n == 16:
        ring, stem, dot = (8, 8, 6.5), (7, 7, 9, 12), (8, 4.5 + 0.5, 1)
    else:
        ring, stem, dot = (10, 10, 8.5), (9, 9, 11, 15), (10, 6, 1)
    return [Part(circle(*ring), name="ring", fill=True, closed=True),
            Part(rrect(*stem, 1), role="solid", inner=True, name="stem"),
            Part(circle(*dot), role="solid", inner=True, name="dot")]


@glyph("Unknown", "unknown, a question")
def unknown(n):
    # the question mark is a 1-unit stroke on one pixel column (the above-left rule) with a 1 px dot under it,
    # its hook a half circle whose ends and top land on pixel centres
    if n == 16:
        ring, (hx, hy, ar), (sy0, sy1), dot = (8, 8, 6.5), (7.5, 6.5, 2.0), (9.5, 10.5), (7, 12, 8, 13)
    else:
        ring, (hx, hy, ar), (sy0, sy1), dot = (10, 10, 8.5), (9.5, 7.5, 3.0), (11.5, 13.5), (9, 15, 10, 16)
    q = (Path().M(hx - ar, hy).A(ar, hx + ar, hy)
         .C(hx + ar, hy + ar * 0.9, hx, hy + ar * 0.6, hx, sy0).V(sy1).s())
    return [Part(circle(*ring), name="ring", fill=True, closed=True),
            Part(q, name="q", inner=True),
            Part(rrect(*dot, 0), role="solid", inner=True, name="dot")]


def ff(n, rew):
    if n == 16:
        t1, t2 = [(1.5, 1.5), (8.5, 7.5), (1.5, 13.5)], [(7.5, 1.5), (14.5, 7.5), (7.5, 13.5)]
    else:
        t1, t2 = [(1.5, 1.5), (10.5, 9.5), (1.5, 17.5)], [(9.5, 1.5), (18.5, 9.5), (9.5, 17.5)]
    if rew:
        t1, t2 = flipx(t1, n), flipx(t2, n)
    return [Part(poly(t1, closed=True), name="t1", fill=True, closed=True),
            Part(poly(t2, closed=True), name="t2", fill=True, closed=True, gap=True)]


glyph("FastForward", "fast forward")(lambda n: ff(n, False))
glyph("Rewind", "rewind")(lambda n: ff(n, True))


@glyph("MiracastLogoSmall", "cast to a screen; it has no selected state, so no Filled style", styles=("regular", "accent"))
def cast(n):
    if n == 16:
        frame = [(1.5, 5.5), (1.5, 2.5), (14.5, 2.5), (14.5, 13.5), (10.5, 13.5)]
        o, r1, r2, dot = (1.5, 14.5), 3.5, 6.5, (2, 14)
    else:
        frame = [(1.5, 6.5), (1.5, 1.5), (18.5, 1.5), (18.5, 16.5), (12.5, 16.5)]
        o, r1, r2, dot = (1.5, 18.5), 4.5, 8.5, (2, 18)
    return [Part(poly(frame, r=0.5), name="frame"),
            Part(arc(o[0], o[1], r1, 270, 360), name="w1", acc=True),
            Part(arc(o[0], o[1], r2, 270, 360), name="w2", acc=True),
            Part(circle(dot[0], dot[1], 1.0), role="solid", name="dot", acc=True)]


@glyph("PlaybackRate1x", "playback speed, 1x")
def rate(n):
    if n == 16:
        c, r, one, flag, x = (8, 8), 6.5, (5.5, 5.5, 10.5), [(4.5, 6.5), (5.5, 5.5)], (7.5, 6.5, 11.5, 10.5)
    else:
        c, r, one, flag, x = (10, 10), 8.5, (7.5, 6.5, 13.5), [(6.5, 7.5), (7.5, 6.5)], (9.5, 8.5, 14.5, 13.5)
    x0, y0, x1, y1 = x
    return [Part(circle(*c, r), name="ring", fill=True, closed=True),
            Part(Path().M(one[0], one[1]).V(one[2]).s(), name="one", inner=True, join=("flag",)),
            Part(poly(flag), name="flag", inner=True, join=("one",)),
            Part(Path().M(x0, y0).L(x1, y1).s(), name="x1", inner=True, join=("x2",)),
            Part(Path().M(x1, y0).L(x0, y1).s(), name="x2", inner=True, join=("x1",))]


@glyph("ScrollUpDown", "scroll up or down", styles=("regular",))
def scroll(n):
    m = mid(n)
    if n == 16:
        up, dn, h = [(4.5, 4.5), (m, 1.5), (10.5, 4.5)], [(4.5, 11.5), (m, 14.5), (10.5, 11.5)], (1.5, 14.5)
    else:
        up, dn, h = [(5.5, 5.5), (m, 1.5), (13.5, 5.5)], [(5.5, 14.5), (m, 18.5), (13.5, 14.5)], (1.5, 18.5)
    return [Part(Path().M(m, h[0]).V(h[1]).s(), name="shaft", join=("up", "dn")),
            Part(poly(up), name="up", join=("shaft",)), Part(poly(dn), name="dn", join=("shaft",))]


@glyph("Subtitles", "subtitles, captions")
def subtitles(n):
    if n == 16:
        f, rows = (1.5, 2.5, 14.5, 13.5), [(8.5, [(4.5, 6.5), (8.5, 11.5)]), (10.5, [(4.5, 8.5), (10.5, 11.5)])]
    else:
        f, rows = (1.5, 3.5, 18.5, 16.5), [(10.5, [(4.5, 8.5), (10.5, 15.5)]), (12.5, [(4.5, 10.5), (12.5, 15.5)])]
    out = [Part(rrect(*f, 0.5), name="frame", fill=True, closed=True)]
    for y, segs in rows:
        for i, (a, b) in enumerate(segs):
            out.append(Part(Path().M(a, y).H(b).s(), name=f"t{y}{i}", inner=True))
    return out


@glyph("SubtitlesAudio", "audio subtitles, described captions", styles=("regular", "filled", "accent"))
def subtitles_audio(n):
    if n == 16:
        f, bars, row = (1.5, 2.5, 14.5, 13.5), [(5.5, 6.5, 7.5), (7.5, 5.5, 8.5), (9.5, 6.5, 7.5)], (10.5, 4.5, 11.5)
    else:
        f, bars, row = (1.5, 3.5, 18.5, 16.5), [(7.5, 7.5, 9.5), (9.5, 6.5, 10.5), (11.5, 7.5, 9.5)], (13.5, 5.5, 14.5)
    out = [Part(rrect(*f, 0.5), name="frame", fill=True, closed=True)]
    for i, (x, a, b) in enumerate(bars):
        out.append(Part(Path().M(x, a).V(b).s(), name=f"bar{i}", inner=True, acc=True))
    out.append(Part(Path().M(row[1], row[0]).H(row[2]).s(), name="row", inner=True))
    return out


def skip(n, fwd, digits):
    # a ring around the digits, ending at the top in a straight run and a head: left for back, right for forward.
    # The centre is on a whole pixel so the ring's sides and its free end are solid pixel columns; the run is
    # then k + 0.5 long, which puts the head back on pixel centres.
    (cx, cy), r, k, run = S(n, ((8, 9), 5.5, 2, 2.5), ((10, 11), 7.5, 2, 2.5))
    return ring_arrow(cx, cy, r, 3, fwd, k, run=run, name="ring", acc=True, hacc=True) + digits(n)


def digits_10(n):
    if n == 16:
        return [Part(Path().M(5.5, 7.5).V(11.5).s(), name="one"),
                Part(rrect(7.5, 7.5, 10.5, 11.5, 1.5), name="zero", closed=True)]
    return [Part(Path().M(6.5, 8.5).V(14.5).s(), name="one"),
            Part(rrect(9.5, 8.5, 13.5, 14.5, 1.5), name="zero", closed=True)]


def digits_30(n):
    if n == 16:
        three = Path().M(5.5, 7.5).H(7.5).L(6.5, 9.5).A(1, 6.5, 11.5).H(5.5).s()
        return [Part(three, name="three"),
                Part(rrect(9.5, 7.5, 11.5, 11.5, 1.0), name="zero", closed=True)]
    three = Path().M(5.5, 8.5).H(8.5).L(6.5, 11).A(1.75, 6.75, 14.5).H(5.5).s()
    return [Part(three, name="three"),
            Part(rrect(11.5, 8.5, 14.5, 14.5, 1.5), name="zero", closed=True)]

glyph("SkipBack10", "skip back 10 seconds; it has no selected state, so no Filled style", styles=("regular", "accent"))(lambda n: skip(n, False, digits_10))
glyph("SkipForward30", "skip forward 30 seconds; it has no selected state, so no Filled style", styles=("regular", "accent"))(lambda n: skip(n, True, digits_30))


def status(n, symbol):
    c = n / 2
    return [Part(circle(c, c, c - 1), role="solid", name="disc")] + symbol(n)


def s_excl(n):
    if n == 16:
        return [Part(rrect(7, 4, 9, 10, 0.25), role="solid", hole=True, name="stem"),
                Part(circle(8, 12, 1), role="solid", hole=True, name="dot")]
    return [Part(rrect(9, 5, 11, 12, 0.25), role="solid", hole=True, name="stem"),
            Part(circle(10, 15, 1), role="solid", hole=True, name="dot")]


def s_x(n):
    a, b = (5, 11) if n == 16 else (6, 14)
    return [Part(Path().M(a, a).L(b, b).s(), w=2, hole=True, name="x1"),
            Part(Path().M(b, a).L(a, b).s(), w=2, hole=True, name="x2")]


def s_check(n):
    pts = [(4, 8), (7, 11), (12, 6)] if n == 16 else [(5, 10), (8, 13), (15, 6)]
    return [Part(poly(pts), w=2, hole=True, name="check")]


def s_info(n):
    if n == 16:
        return [Part(rrect(7, 7, 9, 12, 0.25), role="solid", hole=True, name="stem"),
                Part(circle(8, 5, 1), role="solid", hole=True, name="dot")]
    return [Part(rrect(9, 9, 11, 15, 0.25), role="solid", hole=True, name="stem"),
            Part(circle(10, 6, 1), role="solid", hole=True, name="dot")]


glyph("StatusCircleOuter", "the status disc behind a status symbol. By Brand's rule a status glyph is always a filled shape with its symbol knocked out, in every state, and its symbol may be 2 px", styles=("regular",))(lambda n: status(n, lambda n: []))
glyph("StatusCircleExclamation", "status: warning. By Brand's rule a status glyph is always a filled disc with its symbol knocked out (2 px), never an outline", styles=("regular",))(lambda n: status(n, s_excl))
glyph("StatusCircleErrorX", "status: error. By Brand's rule a status glyph is always a filled disc with its symbol knocked out (2 px), never an outline", styles=("regular",))(lambda n: status(n, s_x))
glyph("StatusCircleCheckmark", "status: success. By Brand's rule a status glyph is always a filled disc with its symbol knocked out (2 px), never an outline", styles=("regular",))(lambda n: status(n, s_check))
glyph("StatusCircleInfo", "status: information. By Brand's rule a status glyph is always a filled disc with its symbol knocked out (2 px), never an outline", styles=("regular",))(lambda n: status(n, s_info))


@glyph("PlaySolid", "play (solid)", styles=("regular",))
def play_solid(n):
    pts = [(2, 0.4), (15.6, 8), (2, 15.6)] if n == 16 else [(2, 0.4), (19.6, 10), (2, 19.6)]
    return [Part(poly(pts, closed=True, r=1.0), role="solid", name="tri")]


@glyph("PauseBold", "pause (bold)", styles=("regular",))
def pause_bold(n):
    if n == 16:
        return [Part(rrect(3, 1, 6, 15, 1), role="solid", name="l"), Part(rrect(10, 1, 13, 15, 1), role="solid", name="r")]
    return [Part(rrect(4, 1, 8, 19, 1), role="solid", name="l"), Part(rrect(12, 1, 16, 19, 1), role="solid", name="r")]


def bold_arrow(n, fwd):
    if n == 16:
        shaft, hd = [(2, 8), (14, 8)], [(8, 2), (2, 8), (8, 14)]
    else:
        shaft, hd = [(2, 10), (18, 10)], [(9, 3), (2, 10), (9, 17)]
    if fwd:
        shaft, hd = flipx(shaft, n), flipx(hd, n)
    return [Part(poly(shaft), w=2, name="shaft", join=("head",)), Part(poly(hd), w=2, name="head", join=("shaft",))]


glyph("BackSolidBold", "back, bold: the Bold variant is drawn with 2 px strokes by definition", styles=("regular",))(lambda n: bold_arrow(n, False))
glyph("ForwardSolidBold", "forward, bold: the Bold variant is drawn with 2 px strokes by definition", styles=("regular",))(lambda n: bold_arrow(n, True))


def eye(n, slash=False):
    if n == 16:
        x0, x1, cy, sag, pr = 1.5, 14.5, 8, 4.5, 2.5
    else:
        x0, x1, cy, sag, pr = 1.5, 18.5, 10, 5.5, 3.5
    half = (x1 - x0) / 2
    R = (half ** 2 + sag ** 2) / (2 * sag)
    lid = Path().M(x0, cy).A(R, x1, cy).A(R, x0, cy).Z().s()
    return [Part(lid, name="lid", fill=True, closed=True),
            Part(circle((x0 + x1) / 2, cy, pr), name="pupil", inner=True, acc=not slash, closed=True, knock_solid=slash)]


glyph("RevealPasswordMedium", "show the password (an eye)", styles=("regular", "filled", "accent"))(lambda n: eye(n))


# ---------------------------------------------------------------- batch 4: chrome and actions
def S(n, a16, a20):
    return a16 if n == 16 else a20


@glyph("ChromeClose", "close the window (caption button)", small=True, styles=("regular",))
def chrome_close(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    return [Part(Path().M(a, a).L(b, b).s(), name="d1", join=("d2",)), Part(Path().M(b, a).L(a, b).s(), name="d2", join=("d1",))]


@glyph("ChromeMinimize", "minimise the window (caption button)", small=True, styles=("regular",))
def chrome_min(n):
    y, a, b = S(n, (7.5, 3.5, 12.5), (9.5, 4.5, 15.5))
    return [Part(Path().M(a, y).H(b).s(), name="bar")]


@glyph("ChromeMaximize", "maximise the window (caption button)", small=True, styles=("regular",))
def chrome_max(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    return [Part(rrect(a, a, b, b, 0.5), name="box", closed=True)]


@glyph("ChromeRestore", "restore the window (caption button)", small=True, styles=("regular",))
def chrome_restore(n):
    if n == 16:
        front, back = (3.5, 5.5, 10.5, 12.5), Path().M(5.5, 3.5).H(12).A(0.5, 12.5, 4).V(10.5).s()
    else:
        front, back = (4.5, 6.5, 13.5, 15.5), Path().M(6.5, 4.5).H(15).A(0.5, 15.5, 5).V(13.5).s()
    return [Part(rrect(*front, 0.5), name="front", closed=True), Part(back, name="back")]


glyph("ChromeBack", "go back (caption bar)", styles=("regular",))(lambda n: back(n))


def corners(n, inward):
    e, a = (1.5, n - 1.5), (5.5 if n == 16 else 6.5)
    lo, hi = e
    out = []
    for cx, cy, sx, sy in ((lo, lo, 1, 1), (hi, lo, -1, 1), (hi, hi, -1, -1), (lo, hi, 1, -1)):
        k = a - 1.5
        if inward:
            px, py = cx + sx * k, cy + sy * k
            pts = [(cx, py), (px, py), (px, cy)]
        else:
            pts = [(cx, cy + sy * k), (cx, cy), (cx + sx * k, cy)]
        out.append(Part(poly(pts), name=f"c{len(out)}"))
    return out


glyph("FullScreen", "full screen", styles=("regular",))(lambda n: corners(n, False))
glyph("BackToWindow", "leave full screen", styles=("regular",))(lambda n: corners(n, True))


def pin_parts(n, acc):
    if n == 16:
        pts, needle = [(3.5, 1.5), (11.5, 1.5), (11.5, 2.5), (9.5, 4.5), (9.5, 7.5), (12.5, 10.5), (2.5, 10.5), (5.5, 7.5), (5.5, 4.5), (3.5, 2.5)], (7.5, 10.5, 14.5)
    else:
        pts, needle = [(4.5, 1.5), (14.5, 1.5), (14.5, 2.5), (12.5, 4.5), (12.5, 9.5), (16.5, 13.5), (2.5, 13.5), (6.5, 9.5), (6.5, 4.5), (4.5, 2.5)], (9.5, 13.5, 18.5)
    return [Part(poly(pts, closed=True), name="head", fill=True, closed=True, join=("needle",)),
            Part(Path().M(needle[0], needle[1]).V(needle[2]).s(), name="needle", acc=acc, join=("head",))]


glyph("Pin", "pin", styles=("regular", "filled", "accent"))(lambda n: pin_parts(n, True))


@glyph("Unpin", "unpin", styles=("regular", "filled", "accent"))
def unpin(n):
    e = n - 1.5
    return pin_parts(n, False) + [Part(Path().M(1.5, 1.5).L(e, e).s(), name="slash", gap=True, acc=True)]


@glyph("NewWindow", "open a new window", styles=("regular", "filled", "accent"))
def new_window(n):
    if n == 16:
        win, c, k = (1.5, 4.5, 11.5, 14.5), (12.5, 3.5), 2
    else:
        win, c, k = (1.5, 5.5, 14.5, 18.5), (15.5, 4.5), 3
    plus = Path().M(c[0], c[1] - k).V(c[1] + k).M(c[0] - k, c[1]).H(c[0] + k).s()
    bar = win[1] + 3
    return [Part(rrect(*win, 0.5), name="win", fill=True, closed=True),
            Part(Path().M(win[0], bar).H(win[2]).s(), name="bar", inner=True, join=("win",),
                 knock_d=Path().M(win[0] + 0.5, bar - 1.5).H(win[2] - 0.5).V(bar + 0.5).H(win[0] + 0.5).Z().s(), knock_solid=True),
            Part(plus, name="plus", gap=True, acc=True)]


@glyph("OpenInNewWindow", "open in a new window", styles=("regular", "accent"))
def open_new(n):
    if n == 16:
        frame = poly([(6.5, 1.5), (1.5, 1.5), (1.5, 14.5), (14.5, 14.5), (14.5, 9.5)], r=0.5)
        shaft, hd = ((7.5, 8.5), (14.5, 1.5)), [(9.5, 1.5), (14.5, 1.5), (14.5, 6.5)]
    else:
        frame = poly([(8.5, 1.5), (1.5, 1.5), (1.5, 18.5), (18.5, 18.5), (18.5, 11.5)], r=0.5)
        shaft, hd = ((9.5, 10.5), (18.5, 1.5)), [(12.5, 1.5), (18.5, 1.5), (18.5, 7.5)]
    return [Part(frame, name="frame"), Part(poly(list(shaft)), name="shaft", acc=True, join=("head",)),
            Part(poly(hd), name="head", acc=True, join=("shaft",))]


@glyph("TaskView", "task view: an overview of open windows")
def task_view(n):
    back, front = S(n, ((1.5, 2.5, 10.5, 9.5), (5.5, 6.5, 14.5, 13.5)), ((1.5, 2.5, 13.5, 11.5), (6.5, 8.5, 18.5, 17.5)))
    return [Part(rrect(*back, 0.5), name="back", fill=True, closed=True),
            Part(rrect(*front, 0.5), name="front", fill=True, closed=True, gap=True)]


@glyph("Remove", "remove (minus)", styles=("regular",))
def remove(n):
    m = mid(n)
    return [Part(Path().M(1.5, m).H(n - 2.5).s(), name="bar")]


@glyph("Delete", "delete (a bin)")
def delete(n):
    if n == 16:
        lid, hnd, bx, by, ribs = (4.5, 1.5, 14.5), [(5.5, 4.5), (5.5, 1.5), (10.5, 1.5), (10.5, 4.5)], (3.5, 12.5), 14.5, ((6.5, 9.5), 7.5, 11.5)
    else:
        lid, hnd, bx, by, ribs = (5.5, 1.5, 18.5), [(6.5, 5.5), (6.5, 1.5), (13.5, 1.5), (13.5, 5.5)], (4.5, 15.5), 18.5, ((8.5, 11.5), 8.5, 15.5)
    y, a, b = lid
    binp = poly([(bx[0], y), (bx[0], by), (bx[1], by), (bx[1], y)], r=0.5)
    out = [Part(Path().M(a, y).H(b).s(), name="lid", join=("bin", "handle")),
           Part(poly(hnd, r=0.5), name="handle", join=("lid",)),
           Part(binp, name="bin", fill=True, join=("lid",))]
    for i, x in enumerate(ribs[0]):
        kx = x - 0.5 if i == 0 else x + 0.5
        out.append(Part(Path().M(x, ribs[1]).V(ribs[2]).s(), name=f"rib{i}", inner=True, knock_w=2,
                        knock_d=Path().M(kx, ribs[1]).V(ribs[2]).s()))
    return out


def _inset(a, b, k):
    """The segment a-b shortened by k at each end."""
    d = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    return [(a[0] + ux * k, a[1] + uy * k), (b[0] - ux * k, b[1] - uy * k)]


# The point of the pencil is cut to one whole pixel, so it inks fully.
@glyph("Edit", "edit (a pencil)", styles=("regular", "filled", "accent"))
def edit(n):
    if n == 16:
        barrel, nib, fer = [(4.5, 8.5), (11.5, 1.5), (14.5, 4.5), (7.5, 11.5)], [(4.5, 8.5), (7.5, 11.5), (2, 15), (1, 15), (1, 14)], ((9.5, 3.5), (12.5, 6.5))
    else:
        barrel, nib, fer = [(4.5, 11.5), (14.5, 1.5), (18.5, 5.5), (8.5, 15.5)], [(4.5, 11.5), (8.5, 15.5), (2, 19), (1, 19), (1, 18)], ((11.5, 4.5), (15.5, 8.5))
    return [Part(poly(barrel, closed=True), name="barrel", fill=True, closed=True, join=("nib", "ferrule")),
            Part(poly(nib, closed=True), role="solid", name="nib", acc=True, join=("barrel",)),
            Part(poly(list(fer)), name="ferrule", inner=True, w=1.0, join=("barrel",), knock_w=1.5,
                 knock_d=poly([(fer[0][0] - 1, fer[0][1] - 1), (fer[1][0] + 1, fer[1][1] + 1)])),       # Filled: the gap runs clean through both edges
            ]


def floppy(n, label_acc=True):
    if n == 16:
        pts, shut, kshut, label = [(1.5, 1.5), (11.5, 1.5), (14.5, 4.5), (14.5, 14.5), (1.5, 14.5)], [(4.5, 1.5), (4.5, 4.5), (10.5, 4.5), (10.5, 1.5)], [(4, 3), (11, 3), (11, 5), (4, 5)], (4.5, 8.5, 11.5, 12.5)
    else:
        pts, shut, kshut, label = [(1.5, 1.5), (14.5, 1.5), (18.5, 5.5), (18.5, 18.5), (1.5, 18.5)], [(5.5, 1.5), (5.5, 6.5), (13.5, 6.5), (13.5, 1.5)], [(5, 3), (14, 3), (14, 7), (5, 7)], (5.5, 10.5, 14.5, 16.5)
    return [Part(poly(pts, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5}), name="body", fill=True, closed=True, join=("shutter",)),
            Part(poly(shut), name="shutter", inner=True, join=("body",), knock_d=poly(kshut, closed=True), knock_solid=True),
            Part(rrect(*label, 0.5), name="label", inner=True, acc=label_acc, closed=True)]


glyph("Save", "save", styles=("regular", "filled", "accent"))(lambda n: floppy(n))


@glyph("SaveAs", "save as", styles=("regular", "filled", "accent"))
def save_as(n):
    pen, nib = S(n, ([(8.5, 14.5), (9.5, 11.5), (12.5, 8.5), (14.5, 10.5), (11.5, 13.5)], [(9.5, 11.5), (11.5, 13.5), (8.5, 14.5)]),
                 ([(10.5, 18.5), (11.5, 14.5), (15.5, 10.5), (18.5, 13.5), (14.5, 17.5)], [(11.5, 14.5), (14.5, 17.5), (10.5, 18.5)]))
    return floppy(n, label_acc=False) + [
        Part(poly(pen, closed=True), name="pen", fill=True, closed=True, gap=True, acc=True, join=("nib",)),
        Part(poly(nib, closed=True), role="solid", name="nib", acc=True, join=("body", "label")),
        Part(poly([nib[0], nib[1]]), name="seam", hole=True, only="filled")]


@glyph("Cut", "cut (scissors)", styles=("regular", "accent"))
def cut(n):
    if n == 16:
        r1, r2, e1, e2 = (4.5, 12.5, 2.0), (11.5, 12.5, 2.0), (11.5, 1.5), (4.5, 1.5)
    else:
        r1, r2, e1, e2 = (5, 16, 2.5), (15, 16, 2.5), (14, 1.5), (6, 1.5)
    s1 = (r1[0] + r1[2] * math.cos(math.radians(-70)), r1[1] + r1[2] * math.sin(math.radians(-70)))
    s2 = (r2[0] + r2[2] * math.cos(math.radians(-110)), r2[1] + r2[2] * math.sin(math.radians(-110)))
    return [Part(poly([s1, e1]), name="b1", acc=True, join=("r1",)),
            Part(poly([s2, e2]), name="b2", acc=True, gap=True, gap_w=1.5, join=("r2",)),
            Part(circle(*r1), name="r1", closed=True, join=("b1",)), Part(circle(*r2), name="r2", closed=True, join=("b2",))]


@glyph("Paste", "paste (clipboard)", styles=("regular", "filled", "accent"))
def paste(n):
    board, clip = S(n, ((1.5, 3.5, 14.5, 14.5), (5.5, 1.5, 10.5, 4.5)), ((1.5, 3.5, 18.5, 18.5), (6.5, 1.5, 13.5, 5.5)))
    return [Part(rrect(*board, 0.5), name="board", fill=True, closed=True),
            Part(rrect(*clip, 0.5), name="clip", fill=True, closed=True, gap=True, acc=True)]


def undo_parts(n, redo):
    if n == 16:
        top, cx, r, bot, hd = 5.5, 10, 4.5, (14.5, 5.5), [(4.5, 2.5), (1.5, 5.5), (4.5, 8.5)]
    else:
        top, cx, r, bot, hd = 6.5, 12.5, 6.0, (18.5, 6.5), [(5.5, 2.5), (1.5, 6.5), (5.5, 10.5)]
    p = Path().M(1.5, top).H(cx).A(r, cx, bot[0]).H(bot[1]).s()
    parts = [Part(p, name="hook", join=("head",)), Part(poly(hd), name="head", join=("hook",))]
    if redo:
        pr = Path().M(n - 1.5, top).H(n - cx).A(r, n - cx, bot[0], sweep=0).H(n - bot[1]).s()
        parts = [Part(pr, name="hook", join=("head",)), Part(poly(flipx(hd, n)), name="head", join=("hook",))]
    return parts


glyph("Undo", "undo", styles=("regular",))(lambda n: undo_parts(n, False))
glyph("Redo", "redo", styles=("regular",))(lambda n: undo_parts(n, True))


@glyph("Rename", "rename", styles=("regular", "accent"))
def rename(n):
    if n == 16:
        field = poly([(9.5, 4.5), (1.5, 4.5), (1.5, 11.5), (9.5, 11.5)], r=0.5)
        x, y0, y1, a, b = 12.5, 1.5, 14.5, 10.5, 14.5
    else:
        field = poly([(11.5, 5.5), (1.5, 5.5), (1.5, 14.5), (11.5, 14.5)], r=0.5)
        x, y0, y1, a, b = 15.5, 1.5, 18.5, 13.5, 17.5
    beam = Path().M(x, y0).V(y1).M(a, y0).H(b).M(a, y1).H(b).s()
    return [Part(field, name="field"), Part(beam, name="beam", acc=True)]


@glyph("Share", "share", styles=("regular", "accent"))
def share(n):
    m = mid(n)
    if n == 16:
        tray = poly([(1.5, 8.5), (1.5, 14.5), (13.5, 14.5), (13.5, 8.5)], r=0.5)
        shaft, hd = (2.5, 10.5), [(4.5, 4.5), (m, 1.5), (10.5, 4.5)]
    else:
        tray = poly([(1.5, 10.5), (1.5, 18.5), (17.5, 18.5), (17.5, 10.5)], r=0.5)
        shaft, hd = (2.5, 13.5), [(5.5, 5.5), (m, 1.5), (13.5, 5.5)]
    return [Part(tray, name="tray"), Part(Path().M(m, shaft[0]).V(shaft[1]).s(), name="shaft", acc=True, join=("head",)),
            Part(poly(hd), name="head", acc=True, join=("shaft",))]


def circ_arrow(cx, cy, r, a0, a1, size, at_end=True):
    """An arc from a0 clockwise to a1 with an arrowhead at its end, pointing along the travel."""
    th = math.radians(a1 if at_end else a0)
    tip = (cx + r * math.cos(th), cy + r * math.sin(th))
    d = (-math.sin(th), math.cos(th)) if at_end else (math.sin(th), -math.cos(th))
    return arc(cx, cy, r, a0, a1), head(tip, d, size)


def ring_arrow(cx, cy, r, quarters, cw, k, top=True, run=None, stub=0.0, name="arc", hname="head", acc=False, hacc=False):
    """An open ring that ends at its top (or bottom) point, runs straight on for run units (default k), and
    ends in a standard 45-degree head of k pixels. The run keeps the head clear of the curve, and the head
    stays on pixel centres because it points along an axis: a head set on the curve itself, at whatever angle
    the tangent has there, blurs into the ring at 16 px. The ring starts quarters x 90 degrees back, at a
    side point where its tangent is vertical, so its free end is a solid pixel column too (cx +- r must be a
    pixel centre); stub adds a straight vertical lead-in there. cw: the ring travels clockwise on screen."""
    run = k if run is None else run
    end_a = 270 if top else 90
    sgn = (1 if cw else -1) * (1 if top else -1)        # +1: the head points right, -1: left
    a0 = (end_a - 90 * quarters if cw else end_a + 90 * quarters) % 360
    p0 = (cx + r * round(math.cos(math.radians(a0))), cy + r * round(math.sin(math.radians(a0))))
    ey = cy - r if top else cy + r
    tip = (cx + sgn * run, ey)
    ring = Path()
    if stub:
        # the lead-in comes from the side away from the head end, along the vertical tangent
        ring.M(p0[0], p0[1] + (stub if top else -stub)).V(p0[1])
    else:
        ring.M(*p0)
    # the run stops one pixel short of the tip: the head alone draws the tip, so in Accent it is pure accent
    ring.A(r, cx, ey, large=1 if quarters > 2 else 0, sweep=1 if cw else 0).H(tip[0] - sgn)
    hd = [(tip[0] - sgn * k, ey - k), tip, (tip[0] - sgn * k, ey + k)]
    return [Part(ring.s(), name=name, acc=acc, join=(hname,)), Part(poly(hd), name=hname, acc=hacc, join=(name,))]


@glyph("Sync", "sync", styles=("regular", "accent"))
def sync(n):
    # two half rings, each ending in a straight run and a head: top one pointing right, bottom one left
    # centre on a whole pixel so the ring sides are pixel columns; the k + 0.5 run puts the heads on pixel centres
    c, r, k = S(n, (8, 4.5, 2), (10, 5.5, 3))
    return (ring_arrow(c, c, r, 1, True, k, top=True, run=k + 0.5, stub=1.5, name="a1", hname="h1", hacc=True)
            + ring_arrow(c, c, r, 1, True, k, top=False, run=k + 0.5, stub=1.5, name="a2", hname="h2"))


@glyph("Refresh", "refresh: a clockwise ring whose head points right at the top", styles=("regular", "accent"))
def refresh(n):
    (cx, cy), r, k, run = S(n, ((7.5, 9.5), 5.0, 3, 3), ((10, 12), 6.5, 4, 4.5))
    return ring_arrow(cx, cy, r, 3, True, k, run=run, hacc=True)


def updown(n, up):
    m = mid(n)
    if n == 16:
        base_y, sh, hd = (1.5 if up else 14.5), ((5.5, 14.5) if up else (1.5, 10.5)), ([(3.5, 9.5), (m, 5.5), (11.5, 9.5)] if up else [(3.5, 6.5), (m, 10.5), (11.5, 6.5)])
    else:
        base_y, sh, hd = (1.5 if up else 18.5), ((6.5, 18.5) if up else (1.5, 13.5)), ([(4.5, 11.5), (m, 6.5), (14.5, 11.5)] if up else [(4.5, 8.5), (m, 13.5), (14.5, 8.5)])
    return [Part(Path().M(1.5, base_y).H(n - 2.5).s(), name="base"),
            Part(Path().M(m, sh[0]).V(sh[1]).s(), name="shaft", acc=True, join=("head",)),
            Part(poly(hd), name="head", acc=True, join=("shaft",))]


glyph("Download", "download", styles=("regular", "accent"))(lambda n: updown(n, False))
glyph("Upload", "upload", styles=("regular", "accent"))(lambda n: updown(n, True))


@glyph("Filter", "filter (funnel)")
def filt(n):
    pts = S(n, [(1.5, 1.5), (14.5, 1.5), (9.5, 8.5), (9.5, 14.5), (6.5, 12.5), (6.5, 8.5)],
            [(1.5, 1.5), (18.5, 1.5), (11.5, 10.5), (11.5, 18.5), (8.5, 16.5), (8.5, 10.5)])
    return [Part(poly(pts, closed=True, r={0: 0.5, 1: 0.5}), name="funnel", fill=True, closed=True)]


@glyph("Sort", "sort", styles=("regular",))
def sort(n):
    if n == 16:
        l, lh, r_, rh = (4.5, 1.5, 14.5), [(1.5, 4.5), (4.5, 1.5), (7.5, 4.5)], (11.5, 1.5, 14.5), [(8.5, 11.5), (11.5, 14.5), (14.5, 11.5)]
    else:
        l, lh, r_, rh = (5.5, 1.5, 18.5), [(1.5, 5.5), (5.5, 1.5), (9.5, 5.5)], (14.5, 1.5, 18.5), [(10.5, 14.5), (14.5, 18.5), (18.5, 14.5)]
    return [Part(Path().M(l[0], l[1]).V(l[2]).s(), name="ls", join=("lh",)), Part(poly(lh), name="lh", join=("ls",)),
            Part(Path().M(r_[0], r_[1]).V(r_[2]).s(), name="rs", join=("rh",)), Part(poly(rh), name="rh", join=("rs",))]


def zoom(n, plus):
    if n == 16:
        c, r, he, k = 6.5, 5.0, 14.5, 2
    else:
        c, r, he, k = 7.5, 6.0, 18.5, 2
    hs = c + r * math.sqrt(0.5)          # on the ring itself, so nothing shows inside the lens
    out = [Part(circle(c, c, r), name="lens", fill=True, closed=True, join=("handle",)),
           Part(Path().M(hs, hs).L(he, he).s(), name="handle", join=("lens",)),
           Part(Path().M(c - k, c).H(c + k).s(), name="h", inner=True, acc=True, join=("v",))]
    if plus:
        out.append(Part(Path().M(c, c - k).V(c + k).s(), name="v", inner=True, acc=True, join=("h",)))
    return out


glyph("ZoomIn", "zoom in", styles=("regular", "filled", "accent"))(lambda n: zoom(n, True))
glyph("ZoomOut", "zoom out", styles=("regular", "filled", "accent"))(lambda n: zoom(n, False))


@glyph("Print", "print", styles=("regular", "filled", "accent"))
def prnt(n):
    if n == 16:
        top, body, paper = [(3.5, 4.5), (3.5, 1.5), (12.5, 1.5), (12.5, 4.5)], [(2.5, 11.5), (1.5, 11.5), (1.5, 4.5), (14.5, 4.5), (14.5, 11.5), (13.5, 11.5)], (4.5, 8.5, 11.5, 14.5)
    else:
        top, body, paper = [(4.5, 5.5), (4.5, 1.5), (15.5, 1.5), (15.5, 5.5)], [(3.5, 14.5), (1.5, 14.5), (1.5, 5.5), (18.5, 5.5), (18.5, 14.5), (16.5, 14.5)], (5.5, 10.5, 14.5, 18.5)
    return [Part(poly(top), name="top", join=("body",)), Part(poly(body, r=0.5), name="body", join=("top",)),
            Part(rrect(*paper, 0.5), name="paper", fill=True, closed=True, acc=True)]


@glyph("Send", "send (a paper plane)", styles=("regular", "filled", "accent"))
def send(n):
    m = mid(n)
    pts, k = S(n, ([(1.1, 1.1), (15.3, m), (1.1, 13.9), (3.5, m)], 8.5), ([(1.1, 1.1), (19.3, m), (1.1, 17.9), (4.5, m)], 10.5))
    return [Part(poly(pts, closed=True, r=0.5), name="plane", fill=True, closed=True, join=("keel",)),
            Part(Path().M(pts[3][0], m).H(k).s(), name="keel", inner=True, acc=True, join=("plane",),
                 knock_d=Path().M(pts[3][0] - 1, m).H(k).s())]


@glyph("Link", "link", styles=("regular", "accent"))
def link(n):
    m = mid(n)
    if n == 16:
        y0, y1, r, a, b, bar = 4.5, 10.5, 3.0, 6.5, 9.5, (5.5, 10.5)
    else:
        y0, y1, r, a, b, bar = 5.5, 13.5, 4.0, 8.5, 11.5, (6.5, 13.5)
    left = Path().M(a, y0).H(1.5 + r).A(r, 1.5 + r, y1, sweep=0).H(a).s()
    right = Path().M(b, y0).H(n - 1.5 - r).A(r, n - 1.5 - r, y1).H(b).s()
    return [Part(left, name="l"), Part(right, name="r"), Part(Path().M(bar[0], m).H(bar[1]).s(), name="bar", acc=True)]


@glyph("Attach", "attach (paper clip)", styles=("regular",))
def attach(n):
    if n == 16:
        p = Path().M(4.5, 6.5).V(11.5).A(3, 10.5, 11.5, sweep=0).V(3.5).A(2, 6.5, 3.5, sweep=0).V(10.5).A(1, 8.5, 10.5, sweep=0).V(5.5).s()
    else:
        p = Path().M(5.5, 8.5).V(14.5).A(4, 13.5, 14.5, sweep=0).V(4.5).A(2.5, 8.5, 4.5, sweep=0).V(13.5).A(1.5, 10.5, 13.5, sweep=0).V(6.5).s()
    return [Part(p, name="clip")]


@glyph("Tag", "a tag, a label", styles=("regular", "filled", "accent"))
def tag(n):
    pts, hole = S(n, ([(1.5, 1.5), (8.5, 1.5), (14.5, 7.5), (7.5, 14.5), (1.5, 8.5)], (5.5, 5.5, 2.0)),
                  ([(1.5, 1.5), (10.5, 1.5), (18.5, 9.5), (9.5, 18.5), (1.5, 10.5)], (6.5, 6.5, 2.0)))
    return [Part(poly(pts, closed=True, r={0: 0.5}), name="tag", fill=True, closed=True),
            Part(circle(*hole), name="hole", inner=True, acc=True, closed=True, knock_solid=True)]


@glyph("Flag", "a flag", styles=("regular", "filled", "accent"))
def flag(n):
    if n == 16:
        pole, pts = (2.5, 1.5, 14.5), [(2.5, 1.5), (13.5, 1.5), (10.5, 5.5), (13.5, 9.5), (2.5, 9.5)]
    else:
        pole, pts = (2.5, 1.5, 18.5), [(2.5, 1.5), (17.5, 1.5), (13.5, 6.5), (17.5, 11.5), (2.5, 11.5)]
    # the pole starts under the flag: the flag's own left edge is the pole above that, so Accent is pure accent
    return [Part(Path().M(pole[0], pts[-1][1]).V(pole[2]).s(), name="pole", join=("flag",)),
            Part(poly(pts, closed=True, r={1: 0.5, 3: 0.5}), name="flag", fill=True, closed=True, acc=True, join=("pole",))]


def heart_path(n, solid=False):
    if n == 16:
        cl, cr, r, tipy = ((4.6, 5.4), (11.4, 5.4), 3.6, 15.0) if solid else ((5, 5.5), (11, 5.5), 3.5, 14.5)
    else:
        cl, cr, r, tipy = ((5.6, 6.4), (14.4, 6.4), 4.6, 19.0) if solid else ((6, 6.5), (14, 6.5), 4.5, 18.5)
    P = (n / 2, tipy)

    def tangent(C, side):
        dx, dy = P[0] - C[0], P[1] - C[1]
        d = math.hypot(dx, dy)
        base = math.atan2(dy, dx)
        off = math.acos(r / d)
        a = base - off * side
        return (C[0] + r * math.cos(a), C[1] + r * math.sin(a))
    tl, tr = tangent(cl, -1), tangent(cr, 1)
    h = (cr[0] - cl[0]) / 2
    cusp = (n / 2, cl[1] - math.sqrt(max(r * r - h * h, 0)))
    return Path().M(*P).L(*tl).A(r, *cusp, large=1).A(r, *tr, large=1).Z().s()


glyph("Heart", "a heart: like, love")(lambda n: [Part(heart_path(n), name="heart", fill=True, closed=True)])
glyph("HeartFill", "a filled heart", styles=("regular",))(lambda n: [Part(heart_path(n, solid=True), role="solid", name="heart")])


@glyph("Like", "like (thumbs up)")
def like(n):
    if n == 16:
        cuff, hand = (1.5, 6.5, 4.5, 14.5), [(6.5, 6.5), (8.5, 1.5), (10.5, 1.5), (10.5, 5.5), (13.5, 5.5), (14.5, 7.5), (12.5, 14.5), (6.5, 14.5)]
    else:
        cuff, hand = (1.5, 8.5, 4.5, 18.5), [(6.5, 8.5), (9.5, 1.5), (11.5, 1.5), (11.5, 6.5), (16.5, 6.5), (18.5, 9.5), (15.5, 18.5), (6.5, 18.5)]
    return [Part(rrect(*cuff, 0.5), name="cuff", fill=True, closed=True),
            Part(poly(hand, closed=True, r={1: 0.5, 2: 0.5, 4: 0.5, 5: 0.5, 6: 0.5}), name="hand", fill=True, closed=True)]


glyph("View", "view (an eye)", styles=("regular", "filled", "accent"))(lambda n: eye(n))


@glyph("Hide", "hide (an eye struck through)", styles=("regular", "filled", "accent"))
def hide(n):
    e = n - 1.5
    return eye(n, slash=True) + [Part(Path().M(1.5, 1.5).L(e, e).s(), name="slash", gap=True, acc=True)]


def sel_frame(n):
    e0, e1 = 1.5, n - 1.5
    k = 3 if n == 16 else 4
    out = []
    for cx, cy, sx, sy in ((e0, e0, 1, 1), (e1, e0, -1, 1), (e1, e1, -1, -1), (e0, e1, 1, -1)):
        out.append(Part(poly([(cx, cy + sy * k), (cx, cy), (cx + sx * k, cy)]), name=f"c{len(out)}"))
    a, b = (6.5, 9.5) if n == 16 else (8.5, 11.5)
    for i, (x0, y0, x1, y1) in enumerate(((a, e0, b, e0), (a, e1, b, e1), (e0, a, e0, b), (e1, a, e1, b))):
        out.append(Part(Path().M(x0, y0).L(x1, y1).s(), name=f"dash{i}"))
    return out


@glyph("SelectAll", "select all", styles=("regular", "accent"))
def select_all(n):
    pts = S(n, [(4.5, 8.5), (6.5, 10.5), (11.5, 5.5)], [(5.5, 10.5), (8.5, 13.5), (14.5, 7.5)])
    return sel_frame(n) + [Part(poly(pts), name="check", acc=True)]


@glyph("ClearSelection", "clear the selection", styles=("regular", "accent"))
def clear_sel(n):
    a, b = S(n, (5.5, 10.5), (6.5, 13.5))
    return sel_frame(n) + [Part(Path().M(a, a).L(b, b).s(), name="x1", acc=True, join=("x2",)),
                           Part(Path().M(b, a).L(a, b).s(), name="x2", acc=True, join=("x1",))]


def lock_parts(n, open_):
    if n == 16:
        bodyr, sx, top, r, hole = (2.5, 7.5, 13.5, 14.5), (4.5, 11.5), 5.0, 3.5, (7, 10, 9, 12)
    else:
        bodyr, sx, top, r, hole = (2.5, 9.5, 17.5, 18.5), (5.5, 14.5), 6.0, 4.5, (9, 13, 11, 15)
    y_end = bodyr[1] if not open_ else top + 0.5
    shackle = Path().M(sx[0], bodyr[1]).V(top).A(r, sx[1], top).V(y_end).s()
    return [Part(rrect(*bodyr, 0.5), name="body", fill=True, closed=True, join=("shackle",)),
            Part(shackle, name="shackle", acc=open_, join=("body",)),
            Part(rrect(*hole, 0.5), role="solid", inner=True, acc=not open_, name="keyhole")]


glyph("Lock", "locked", styles=("regular", "filled", "accent"))(lambda n: lock_parts(n, False))
glyph("Unlock", "unlocked", styles=("regular", "filled", "accent"))(lambda n: lock_parts(n, True))


@glyph("Shield", "a shield: security, protection")
def shield(n):
    if n == 16:
        p = Path().M(8, 1.5).L(13.5, 3.5).V(8).C(13.5, 11.5, 11, 13.5, 8, 14.5).C(5, 13.5, 2.5, 11.5, 2.5, 8).V(3.5).Z().s()
    else:
        p = Path().M(10, 1.5).L(17.5, 4.5).V(10).C(17.5, 14.5, 14, 17, 10, 18.5).C(6, 17, 2.5, 14.5, 2.5, 10).V(4.5).Z().s()
    return [Part(p, name="shield", fill=True, closed=True)]


@glyph("Permissions", "permissions (a key)", styles=("regular", "accent"))
def permissions(n):
    if n == 16:
        bow, blade, t1, t2 = (5, 11, 3.5), ((7.5, 8.5), (14.5, 1.5)), ((11.5, 4.5), (13.5, 6.5)), ((9.5, 6.5), (11.5, 8.5))
    else:
        bow, blade, t1, t2 = (6, 14, 4.5), ((9.5, 10.5), (18.5, 1.5)), ((14.5, 5.5), (16.5, 7.5)), ((12.5, 7.5), (14.5, 9.5))
    return [Part(circle(*bow), name="bow", closed=True, join=("blade",)),
            Part(poly(list(blade)), name="blade", acc=True, join=("bow", "t1", "t2")),
            Part(poly(list(t1)), name="t1", acc=True, join=("blade",)), Part(poly(list(t2)), name="t2", acc=True, join=("blade",))]


@glyph("Help", "help (a question in a circle)", styles=("regular", "filled", "accent"))
def help_(n):
    parts = unknown(n)
    for p in parts[1:]:
        p.acc = True
    return parts


@glyph("Warning", "warning. A status glyph: by Brand's rule its symbol may be 2 px")
def warning(n):
    if n == 16:
        tri, stem, dot = [(8, 1.5), (14.75, 14.5), (1.25, 14.5)], (7, 6, 9, 10), (8, 12, 1)
    else:
        tri, stem, dot = [(10, 1.5), (18.75, 18.5), (1.25, 18.5)], (9, 7, 11, 13), (10, 16, 1)
    return [Part(poly(tri, closed=True, r=0.5), name="tri", fill=True, closed=True),
            Part(rrect(*stem, 0.25), role="solid", inner=True, name="stem"),
            Part(circle(*dot), role="solid", inner=True, name="dot")]


@glyph("Error", "error")
def error(n):
    c, r = (8, 6.5) if n == 16 else (10, 8.5)
    a, b = (5.5, 10.5) if n == 16 else (6.5, 13.5)
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True),
            Part(Path().M(a, a).L(b, b).s(), name="x1", inner=True, join=("x2",)),
            Part(Path().M(b, a).L(a, b).s(), name="x2", inner=True, join=("x1",))]


@glyph("Completed", "completed, success", styles=("regular", "filled", "accent"))
def completed(n):
    c, r = (8, 6.5) if n == 16 else (10, 8.5)
    pts = [(4.5, 8.5), (6.5, 10.5), (11.5, 5.5)] if n == 16 else [(5.5, 10.5), (8.5, 13.5), (14.5, 7.5)]
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True), Part(poly(pts), name="check", inner=True, acc=True)]


@glyph("Important", "important (exclamation)", styles=("regular",))
def important(n):
    # two pixels wide, as in Warning: a dot of one pixel is lost beside other marks (Impossible Fonts, 2026-12-17)
    stem, dot = S(n, ((7, 1, 9, 11), (7, 13, 9, 15)), ((9, 1, 11, 14), (9, 17, 11, 19)))
    return [Part(rrect(*stem, 0), role="solid", name="stem"), Part(rrect(*dot, 0), role="solid", name="dot")]


@glyph("Clock", "a clock, time", styles=("regular", "filled", "accent"))
def clock(n):
    c, r = (8, 6.5) if n == 16 else (10, 8.5)
    hands = [(7.5, 4.5), (7.5, 8.5), (10.5, 8.5)] if n == 16 else [(9.5, 5.5), (9.5, 10.5), (13.5, 10.5)]
    return [Part(circle(c, c, r), name="face", fill=True, closed=True), Part(poly(hands), name="hands", inner=True, acc=True)]


@glyph("History", "history (a clock turning back)", styles=("regular", "accent"))
def history(n):
    # anticlockwise ring whose head points left at the top; the hands sit at the ring centre
    (cx, cy), r, k, run = S(n, ((8, 9), 5.5, 2, 2.5), ((10.5, 11.5), 7.0, 3, 3))
    hands = S(n, [(7.5, 7.5), (7.5, 9.5), (10.5, 9.5)], [(10.5, 10.5), (10.5, 12.5), (13.5, 12.5)])
    return ring_arrow(cx, cy, r, 3, False, k, run=run, hacc=True) + [Part(poly(hands), name="hands")]


# ---------------------------------------------------------------- batch 5: Settings and system
from core import ellipse


def tangent_pts(P, C, r):
    """The two tangent points from P to the circle (C, r), as (left, right) seen from P."""
    dx, dy = P[0] - C[0], P[1] - C[1]
    d = math.hypot(dx, dy)
    base = math.atan2(dy, dx)
    off = math.acos(r / d)
    a1, a2 = base + off, base - off
    return (C[0] + r * math.cos(a1), C[1] + r * math.sin(a1)), (C[0] + r * math.cos(a2), C[1] + r * math.sin(a2))


def monitor_glyph(n, base_half):
    scr, by = S(n, ((1.5, 2.5, 14.5, 11.5), 13.5), ((1.5, 2.5, 18.5, 14.5), 17.5))
    c = n / 2
    return [Part(rrect(*scr, 0.5), name="screen", fill=True, closed=True),
            # ends on pixel centres either side of the whole-pixel centre, so the stand is symmetric and crisp
            Part(Path().M(c - base_half + 0.5, by).H(c + base_half - 0.5).s(), name="base")]


glyph("System", "the system: a monitor")(lambda n: monitor_glyph(n, 3 if n == 16 else 4))
glyph("TVMonitor", "a display, a TV")(lambda n: monitor_glyph(n, 5 if n == 16 else 6))


@glyph("Devices", "devices: a screen and a phone")
def devices(n):
    a, b = S(n, ((1.5, 2.5, 10.5, 12.5), (11.5, 5.5, 14.5, 14.5)), ((1.5, 1.5, 13.5, 13.5), (14.5, 7.5, 18.5, 18.5)))
    return [Part(rrect(*a, 0.5), name="screen", fill=True, closed=True), Part(rrect(*b, 0.5), name="phone", fill=True, closed=True, gap=True)]


@glyph("Personalize", "personalise (a paint palette)", styles=("regular", "filled", "accent"))
def personalize(n):
    if n == 16:
        C, R, B, rb, wells = (8, 8), 6.5, (13, 13), 3.5, [(5, 6), (8, 4), (11, 6), (5, 10)]
    else:
        C, R, B, rb, wells = (10, 10), 8.5, (16, 16), 4.5, [(6, 7), (10, 5), (14, 7), (6, 12)]
    p1 = circle_isect(C, R, B, rb, upper=True)
    p2 = circle_isect(C, R, B, rb, upper=False)
    if p1[0] < p2[0]:
        p1, p2 = p2, p1
    palette = Path().M(*p1).A(R, *p2, large=1, sweep=0).A(rb, *p1, sweep=1).Z().s()
    out = [Part(palette, name="palette", fill=True, closed=True)]
    out += [Part(circle(x, y, 1.0), role="solid", inner=True, acc=True, name=f"well{i}") for i, (x, y) in enumerate(wells)]
    return out


@glyph("AllApps", "all apps", styles=("regular", "filled", "accent"))
def all_apps(n):
    k = S(n, ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5)))
    out = []
    for i, (x0, x1) in enumerate(k):
        for j, (y0, y1) in enumerate(k):
            out.append(Part(rrect(x0, y0, x1, y1, 0.5), name=f"t{i}{j}", fill=True, closed=True, acc=(i == 1 and j == 1)))
    return out


@glyph("TimeLanguage", "time and language: a globe with a clock", styles=("regular", "filled", "accent"))
def time_language(n):
    if n == 16:
        g, eq, mer, badge, hands = (6.5, 6.5, 5.0), (1.5, 11.5), (2.5, 5.0), (11.5, 11.5, 3.0), [(11.5, 10.5), (11.5, 11.5), (12.5, 11.5)]
    else:
        g, eq, mer, badge, hands = (8.5, 8.5, 7.0), (1.5, 15.5), (3.0, 7.0), (15, 15, 3.5), [(14.5, 13.5), (14.5, 15.5), (16.5, 15.5)]
    return [Part(circle(*g), name="globe", fill=True, closed=True, join=("equator", "meridian")),
            Part(Path().M(eq[0], g[1]).H(eq[1]).s(), name="equator", inner=True, join=("globe", "meridian"),
                 knock_d=Path().M(eq[0] + 1, g[1]).H(eq[1] - 1).s()),
            Part(ellipse(g[0], g[1], *mer), name="meridian", inner=True, closed=True, join=("globe", "equator"),
                 knock_d=ellipse(g[0], g[1], mer[0], mer[1] - 1.5)),   # Filled: the cut stays inside the rim, as on Globe
            Part(circle(*badge), name="clock", fill=True, closed=True, gap=True, gap_w=1.5, acc=True),
            Part(poly(hands), name="hands", inner=True, acc=True)]


@glyph("Game", "games (a controller)", styles=("regular", "filled", "accent"))
def game(n):
    if n == 16:
        body, dpad, btn = [(4.5, 2.5), (11.5, 2.5), (14.5, 10.5), (12.5, 12.5), (10.5, 10.5), (5.5, 10.5), (3.5, 12.5), (1.5, 10.5)], (6.5, 6.5, 1), (9, 5, 11, 7)
    else:
        body, dpad, btn = [(5.5, 3.5), (14.5, 3.5), (18.5, 13.5), (15.5, 15.5), (12.5, 12.5), (7.5, 12.5), (4.5, 15.5), (1.5, 13.5)], (7.5, 8.5, 1), (11, 7, 14, 10)
    cx, cy, k = dpad
    return [Part(poly(body, closed=True, r={0: 1.0, 1: 1.0}), name="body", fill=True, closed=True),
            Part(Path().M(cx, cy - k).V(cy + k).M(cx - k, cy).H(cx + k).s(), name="dpad", inner=True),
            Part(rrect(*btn, 0), role="solid", inner=True, acc=True, name="button")]


@glyph("EaseOfAccess", "accessibility", styles=("regular",))
def ease(n):
    if n == 16:
        head, arms, body, legs = (7.5, 2.5, 1.5), (6.5, 1.5, 13.5), (6.5, 9.5), [(4.5, 14.5), (10.5, 14.5)]
    else:
        head, arms, body, legs = (9.5, 2.5, 1.5), (7.5, 1.5, 17.5), (7.5, 11.5), [(5.5, 18.5), (13.5, 18.5)]
    x = head[0]
    return [Part(circle(*head), role="solid", name="head"),
            Part(Path().M(arms[1], arms[0]).H(arms[2]).s(), name="arms", join=("body",)),
            Part(Path().M(x, body[0]).V(body[1]).s(), name="body", join=("arms", "legs")),
            Part(Path().M(*legs[0]).L(x, body[1]).L(*legs[1]).s(), name="legs", join=("body",))]


@glyph("UpdateRestore", "update and restore", styles=("regular", "accent"))
def update_restore(n):
    # the Refresh ring, with the composite head size, and a down arrow (the update arriving) at its centre
    (cx, cy), r, k, run = S(n, ((8, 9), 5.5, 2, 2.5), ((9.5, 11.5), 7.0, 3, 3))
    if n == 16:
        shaft, hd = (7.5, 12.5), [(5.5, 10.5), (7.5, 12.5), (9.5, 10.5)]
    else:
        shaft, hd = (10.5, 15.5), [(7.5, 13.5), (9.5, 15.5), (11.5, 13.5)]
    ax = 7.5 if n == 16 else cx                      # the down arrow keeps a pixel column (just left of a whole-pixel centre)
    return ring_arrow(cx, cy, r, 3, True, k, run=run) + [
        Part(Path().M(ax, shaft[0]).V(shaft[1]).s(), name="shaft", acc=True, join=("dhead",)),
        Part(poly(hd), name="dhead", acc=True, join=("shaft",))]


@glyph("Bluetooth", "Bluetooth", styles=("regular",))
def bluetooth(n):
    # every arm at exactly 45 degrees, so each diagonal is a clean pixel staircase
    pts = S(n, [(4.5, 3.5), (11.5, 10.5), (7.5, 14.5), (7.5, 1.5), (11.5, 5.5), (4.5, 12.5)],
            [(5.5, 4.5), (14.5, 13.5), (9.5, 18.5), (9.5, 1.5), (14.5, 6.5), (5.5, 15.5)])
    return [Part(poly(pts), name="rune")]


@glyph("Wifi", "Wi-Fi", styles=("regular", "accent"))
def wifi(n):
    c, rs, dot = S(n, ((8, 13), (3.5, 7.0, 10.5), (8, 13, 1)), ((10, 17), (4.5, 9.0, 13.5), (10, 17, 1)))
    out = [Part(arc(c[0], c[1], r, 232, 308), name=f"w{i}") for i, r in enumerate(rs)]
    return out + [Part(circle(*dot), role="solid", name="dot", acc=True)]


# ---- batteries. A level runs from 0 to 10. A bolt or leaf sits on the lower edge of the case (the right edge of a standing one)
# and clears 1 px around itself, so the rest of the charge still shows its full length. A battery is a state and is never
# selected, so the family has no Filled style.
BOLT = (((11.5, 8.5), (8.5, 11.5), (11.5, 11.5), (8.5, 14.5)), ((14.5, 10.5), (10.5, 14.5), (14.5, 14.5), (10.5, 18.5)))
BOLT_UP = (((13.5, 5.5), (10.5, 8.5), (13.5, 8.5), (10.5, 11.5)), ((17.5, 6.5), (13.5, 10.5), (17.5, 10.5), (13.5, 14.5)))


def room(pts):
    """A hole that keeps one whole pixel clear around a line of pixel centres (45-degree and straight runs only)."""
    d = ""
    for (x, y), (u, v) in zip(pts, pts[1:]):
        k = int(max(abs(u - x), abs(v - y)))
        d += "".join(rrect(x + (u - x) * i / k - 1.5, y + (v - y) * i / k - 1.5, x + (u - x) * i / k + 1.5, y + (v - y) * i / k + 1.5, 0) for i in range(k + 1))
    return Part(d, role="solid", hole=True, name="room")


def leaf(x0, y0, x1, y1, r):
    """A solid leaf in a box, its tips at the bottom left and top right."""
    k = r * 0.44772
    return (Path().M(x0, y1).V(y0 + r).C(x0, y0 + k, x0 + k, y0, x0 + r, y0).H(x1)
            .V(y1 - r).C(x1, y1 - k, x1 - k, y1, x1 - r, y1).Z().s())


def battery(n, level=0, sign=None, up=False):
    """level 0..10 of charge; sign: None, "bolt", "leaf", "ask" or "ask-bolt"; up: standing instead of lying."""
    ch = S(n, (0, 1, 2, 3, 4, 5, 5, 6, 7, 8, 9), (0, 1, 3, 4, 5, 6, 8, 9, 10, 12, 13))[level]
    turn_ = (lambda x0, y0, x1, y1: (y0, n - x1, y1, n - x0)) if up else (lambda *b: b)
    a, b = S(n, (5, 11), (6, 14))                             # the charge starts at 3 along the battery; this is across it
    if up and sign == "bolt":
        b = S(n, 9, 12)                                       # a standing battery is narrow: its charge keeps clear of the bolt over its whole height
    out = [Part(rrect(*turn_(*S(n, (1.5, 3.5, 13.5, 12.5), (1.5, 4.5, 17.5, 15.5))), 0.5), name="body", closed=True),
           Part(rrect(*turn_(*S(n, (14, 6, 15, 10), (18, 8, 19, 12))), 0), role="solid", name="cap", join=("body",))]
    if ch:
        out.append(Part(rrect(*turn_(3, a, 3 + ch, b), 0), role="solid", acc=sign is None, name="level"))

    if n == 16 and not up and sign in ("bolt", "leaf"):         # the sign would leave one rounded pixel of the lower right corner
        out.append(Part(rrect(12, 12, 14, 13, 0), role="solid", hole=True, name="corner"))

    def bolt(pts):
        names = ("bolt", "end0", "end1", "end2", "end3")
        return [Part(poly(list(pts)), acc=True, name="bolt", join=names)] + [px(x, y, acc=True, name=f"end{i}", join=names) for i, (x, y) in enumerate(pts) if 0 < i < 3]
    if sign == "bolt":
        pts = S(n, *(BOLT_UP if up else BOLT))
        out.append(room(pts))
        if not up:                                            # no crumb of charge in the crook of the bolt
            out.append(Part(rrect(*S(n, (10, 10, 12, 11), (13, 12, 16, 14)), 0), role="solid", hole=True, name="crook"))
        out += bolt(pts)
    elif sign == "leaf":
        x0, y0, x1, y1, r = S(n, *(((10, 6, 14, 11, 3), (13, 8, 18, 14, 4)) if up else ((8, 9, 12, 14, 3), (10, 11, 15, 17, 4))))
        out += [Part(rrect(x0 - 1, y0 - 1, x1 + 1, y1 + 1, 0), role="solid", hole=True, name="room"),
                Part(leaf(x0, y0, x1, y1, r), role="solid", acc=True, name="leaf")]
    elif sign:
        cx, cy, r0, y0, dot = S(n, (7.5, 6.5, 1, 8.5, 10), (9.5, 8.5, 2, 10.5, 13))
        cx += 0 if sign == "ask" else S(n, -3, -4)
        if n == 16:
            ask = Path().M(cx - 1, 7).A(1.5, cx + 2, 7).C(cx + 2, 8, cx, 7.7, cx, y0).s()
        else:
            ask = Path().M(cx - r0, cy).A(r0, cx + r0, cy).C(cx + r0, cy + r0 * 0.9, cx, cy + r0 * 0.6, cx, y0).V(y0 + 1).s()
        out += [Part(ask, acc=sign == "ask", name="ask"), px(cx, dot + 0.5, acc=sign == "ask", name="dot")]
        if sign == "ask-bolt":
            pts = S(n, *BOLT)
            out += [room(pts)] + bolt(pts)
    return out


def battery_glyph(name, meaning, level=0, sign=None, up=False):
    styles = ("regular", "accent") if level or sign else ("regular",)       # an empty battery has nothing to accent
    glyph(name, meaning, styles=styles, offcentre=True)(lambda n: battery(n, level, sign, up))


battery_glyph("Battery10", "battery, full (level 10 of 10)", 10)
battery_glyph("BatteryCharging9", "battery, charging (level 9 of 10)", 9, "bolt")


@glyph("PowerButton", "power", styles=("regular", "accent"))
def power(n):
    (cx, cy), r, line = S(n, ((7.5, 9.0), 5.5, (1.5, 7.5)), ((9.5, 11.0), 7.5, (1.5, 9.5)))
    return [Part(arc(cx, cy, r, 300, 240), name="ring"), Part(Path().M(cx, line[0]).V(line[1]).s(), name="line", acc=True)]


@glyph("Brightness", "brightness (a sun). Its rays meet on a single pixel column and row, so it follows the above-left centring rule", styles=("regular", "filled", "accent"))
def brightness(n):
    if n == 16:
        c, r, ax, dg = 7.5, 2.0, (1.5, 3.5, 11.5, 13.5), ((4.5, 2.5), (10.5, 12.5))
    else:
        c, r, ax, dg = 9.5, 3.0, (1.5, 4.5, 14.5, 17.5), ((5.5, 3.5), (13.5, 15.5))
    out = [Part(circle(c, c, r), name="sun", fill=True, closed=True, acc=True)]
    a0, a1, b0, b1 = ax
    out += [Part(Path().M(c, a0).V(a1).s(), name="rt"), Part(Path().M(c, b0).V(b1).s(), name="rb"),
            Part(Path().M(a0, c).H(a1).s(), name="rl"), Part(Path().M(b0, c).H(b1).s(), name="rr")]
    (i0, o0), (i1, o1) = dg
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1))):
        p0 = (i0 if sx > 0 else i1, i0 if sy > 0 else i1)
        p1 = (o0 if sx > 0 else o1, o0 if sy > 0 else o1)
        out.append(Part(Path().M(*p0).L(*p1).s(), name=f"d{k}"))
    return out


def speaker_parts(n, waves=0, mute=False):
    if n == 16:
        spk, wc, wr, x = [(1.5, 5.5), (4.5, 5.5), (8.5, 1.5), (8.5, 14.5), (4.5, 10.5), (1.5, 10.5)], (9.5, 8), (3.0, 5.0), ((10.5, 5.5), (14.5, 9.5))
    else:
        spk, wc, wr, x = [(1.5, 7.5), (5.5, 7.5), (11.5, 1.5), (11.5, 18.5), (5.5, 12.5), (1.5, 12.5)], (12.5, 10), (3.0, 6.0), ((13.5, 7.5), (18.5, 12.5))
    out = [Part(poly(spk, closed=True, r={0: 0.5, 5: 0.5}), name="speaker", fill=True, closed=True)]
    for i in range(waves):
        # 300..60 degrees: the waves' finished ends keep a full pixel clear of the speaker
        out.append(Part(arc(wc[0], wc[1], wr[i], 300, 60), name=f"wave{i}", acc=True))
    if mute:
        (a, b), (c, d) = x
        out.append(Part(Path().M(a, b).L(c, d).M(c, b).L(a, d).s(), name="x", acc=True))
    return out


glyph("Volume", "volume; left-aligned like the rest of the volume family", offcentre=True, styles=("regular", "filled", "accent"))(lambda n: speaker_parts(n, 2))
glyph("Volume0", "volume, off (a speaker with no waves); the speaker keeps its place in the volume family, so it is left-aligned by design", offcentre=True)(lambda n: speaker_parts(n, 0))
glyph("Volume1", "volume, medium (one wave); left-aligned like the rest of the volume family", offcentre=True, styles=("regular", "filled", "accent"))(lambda n: speaker_parts(n, 1))
glyph("Mute", "mute", offcentre=True, styles=("regular", "filled", "accent"))(lambda n: speaker_parts(n, 0, mute=True))


@glyph("Airplane", "airplane mode")
def airplane(n):
    if n == 16:
        pts = [(8, 1.5), (9.5, 2.5), (9.5, 6.5), (14.5, 9.5), (14.5, 10.5), (9.5, 9.5), (9.5, 12), (11.5, 13.5), (11.5, 14.5),
               (8, 13.5), (4.5, 14.5), (4.5, 13.5), (6.5, 12), (6.5, 9.5), (1.5, 10.5), (1.5, 9.5), (6.5, 6.5), (6.5, 2.5)]
    else:
        pts = [(10, 1.5), (11.5, 2.5), (11.5, 7.5), (18.5, 11.5), (18.5, 12.5), (11.5, 11.5), (11.5, 15.5), (13.5, 17.5), (13.5, 18.5),
               (10, 17.5), (6.5, 18.5), (6.5, 17.5), (8.5, 15.5), (8.5, 11.5), (1.5, 12.5), (1.5, 11.5), (8.5, 7.5), (8.5, 2.5)]
    return [Part(poly(pts, closed=True), name="plane", fill=True, closed=True)]


def crescent_path(C1, r1, C2, r2):
    d = math.dist(C1, C2)
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(r1 * r1 - a * a)
    ux, uy = (C2[0] - C1[0]) / d, (C2[1] - C1[1]) / d
    mx, my = C1[0] + a * ux, C1[1] + a * uy
    p1 = (mx + h * uy, my - h * ux)
    p2 = (mx - h * uy, my + h * ux)
    return Path().M(*p1).A(r1, *p2, large=1, sweep=0).A(r2, *p1, large=0, sweep=1).Z().s()


@glyph("QuietHours", "quiet hours, night (a moon)")
def quiet(n):
    c1, r1, c2, r2 = S(n, ((8, 8), 6.5, (11.5, 4.5), 5.0), ((10, 10), 8.5, (14.5, 5.5), 6.5))
    return [Part(crescent_path(c1, r1, c2, r2), name="moon", fill=True, closed=True)]


@glyph("MapPin", "location (a map pin)", styles=("regular", "filled", "accent"))
def map_pin(n):
    (cx, cy), r, tip, hole = S(n, ((7.5, 6.5), 5.0, 14.5, 2.0), ((9.5, 8.5), 7.0, 18.5, 2.0))
    lt, rt = tangent_pts((cx, tip), (cx, cy), r)
    pin = Path().M(cx, tip).L(*rt).A(r, *lt, large=1, sweep=0).Z().s()
    return [Part(pin, name="pin", fill=True, closed=True),
            Part(circle(cx, cy, hole), name="hole", inner=True, acc=True, closed=True, knock_solid=True)]


@glyph("Microphone", "microphone", styles=("regular", "filled", "accent"))
def microphone(n):
    if n == 16:
        cap, cr, stand, base = (5.5, 1.5, 9.5, 9.5), ((7.5, 7.5), 5.0), (12.5, 14.5), (4.5, 10.5)
    else:
        cap, cr, stand, base = (7.5, 1.5, 11.5, 11.5), ((9.5, 9.5), 6.0), (15.5, 18.5), (5.5, 13.5)
    (cx, cy), r = cr
    return [Part(rrect(*cap, 2.0), name="capsule", fill=True, closed=True, acc=True),
            Part(arc(cx, cy, r, 0, 180), name="cradle", join=("stand",)),
            Part(Path().M(cx, stand[0]).V(stand[1]).s(), name="stand", join=("base", "cradle")),
            Part(Path().M(base[0], stand[1]).H(base[1]).s(), name="base", join=("stand",))]


@glyph("Camera", "camera", styles=("regular", "filled", "accent"))
def camera(n):
    if n == 16:
        body, lens = [(1.5, 4.5), (4.5, 4.5), (5.5, 2.5), (10.5, 2.5), (11.5, 4.5), (14.5, 4.5), (14.5, 13.5), (1.5, 13.5)], (8, 9, 2.5)
    else:
        body, lens = [(1.5, 5.5), (5.5, 5.5), (7, 2.5), (13, 2.5), (14.5, 5.5), (18.5, 5.5), (18.5, 17.5), (1.5, 17.5)], (10, 11, 3.5)
    return [Part(poly(body, closed=True, r={0: 0.5, 5: 0.5, 6: 0.5, 7: 0.5}), name="body", fill=True, closed=True),
            Part(circle(*lens), name="lens", inner=True, acc=True, closed=True)]


@glyph("Speakers", "speakers", styles=("regular", "filled", "accent"))
def speakers(n):
    box, woof, tw = S(n, ((3.5, 1.5, 12.5, 14.5), (8, 10, 2.5), (8, 5, 1)), ((4.5, 1.5, 15.5, 18.5), (10, 12, 3.5), (10, 5, 1)))
    return [Part(rrect(*box, 0.5), name="box", fill=True, closed=True),
            Part(circle(*woof), name="woofer", inner=True, acc=True, closed=True),
            Part(circle(*tw), role="solid", inner=True, name="tweeter")]


@glyph("Headphone", "headphones")
def headphone(n):
    if n == 16:
        c, r, cups = (8, 8.0), 6.5, ((1.5, 8.5, 4.5, 14.5), (11.5, 8.5, 14.5, 14.5))
    else:
        c, r, cups = (10, 10.0), 8.5, ((1.5, 10.5, 5.5, 18.5), (14.5, 10.5, 18.5, 18.5))
    band = Path().M(c[0] - r, cups[0][1] + 1).V(c[1]).A(r, c[0] + r, c[1]).V(cups[1][1] + 1).s()
    return [Part(band, name="band", join=("l", "r")),
            Part(rrect(*cups[0], 0.5), name="l", fill=True, closed=True, join=("band",)),
            Part(rrect(*cups[1], 0.5), name="r", fill=True, closed=True, join=("band",))]


@glyph("KeyboardClassic", "keyboard", styles=("regular", "filled", "accent"))
def keyboard(n):
    if n == 16:
        frame, keys, space = (1.5, 3.5, 14.5, 12.5), [(x, 5) for x in (4, 7, 10)], (4, 9, 12, 11)
    else:
        frame, keys, space = (1.5, 4.5, 18.5, 15.5), [(x, 7) for x in (3, 6, 9, 12, 15)], (6, 11, 14, 13)
    out = [Part(rrect(*frame, 0.5), name="frame", fill=True, closed=True)]
    out += [Part(rrect(x, y, x + 2, y + 2, 0), role="solid", inner=True, name=f"k{x}") for x, y in keys]
    out.append(Part(rrect(*space, 0), role="solid", inner=True, acc=True, name="space"))
    return out


@glyph("Mouse", "a mouse", styles=("regular", "filled", "accent"))
def mouse(n):
    body, r, split = S(n, ((3.5, 1.5, 11.5, 14.5), 4.0, (7.5, 6.5)), ((4.5, 1.5, 14.5, 18.5), 5.0, (9.5, 8.5)))
    x, y = split
    return [Part(rrect(*body, r), name="body", fill=True, closed=True, join=("split", "wheel")),
            Part(Path().M(x, body[1]).V(y).s(), name="split", inner=True, acc=True, join=("body", "wheel"),
                 knock_d=Path().M(x, body[1] + 1).V(y - 1).s()),   # ends inside the wheel cut: no bump below it
            Part(Path().M(body[0], y).H(body[2]).s(), name="wheel", inner=True, join=("body", "split"),
                 knock_d=Path().M(body[0] + 1, y).H(body[2] - 1).s())]


@glyph("Project", "project to a screen (a projector)", styles=("regular", "filled", "accent"))
def project(n):
    if n == 16:
        body, lens, vents, feet = (1.5, 2.5, 14.5, 10.5), (10.5, 6.5, 2.0), ((4.5, 3.5, 6.5), (7.5, 3.5, 6.5)), ((3.5, 11.5, 13.5), (12.5, 11.5, 13.5))
    else:
        body, lens, vents, feet = (1.5, 3.5, 18.5, 13.5), (13.5, 8.5, 3.0), ((6.5, 4.5, 8.5), (9.5, 4.5, 8.5)), ((4.5, 14.5, 16.5), (15.5, 14.5, 16.5))
    out = [Part(rrect(*body, 0.5), name="body", fill=True, closed=True),
           Part(circle(*lens), name="lens", inner=True, acc=True, closed=True, knock_solid=True)]
    out += [Part(Path().M(a, y).H(b).s(), name=f"vent{i}", inner=True) for i, (y, a, b) in enumerate(vents)]
    out += [Part(Path().M(x, a).V(b).s(), name=f"foot{i}") for i, (x, a, b) in enumerate(feet)]
    return out


@glyph("Ringer", "notifications (a bell)", styles=("regular", "filled", "accent"))
def ringer(n):
    if n == 16:
        x0, x1, top, by, base, clap = 3.5, 12.5, 1.5, 11.5, (2.5, 13.5), (7, 13, 9, 15)
    else:
        x0, x1, top, by, base, clap = 3.5, 16.5, 1.5, 15.5, (1.5, 18.5), (9, 17, 11, 19)
    r = (x1 - x0) / 2
    bell = Path().M(x0, by).V(top + r).A(r, x1, top + r).V(by).s()
    return [Part(bell, name="bell", fill=True, join=("base",)),
            Part(Path().M(base[0], by).H(base[1]).s(), name="base", join=("bell",)),
            Part(rrect(*clap, 1), role="solid", name="clapper", acc=True)]


def bubble(n, wide=True):
    if n == 16:
        x1 = 14.5 if wide else 13.5
        pts = [(1.5, 1.5 if not wide else 2.5), (x1, 1.5 if not wide else 2.5), (x1, 11.5), (6.5, 11.5), (3.5, 14.5), (3.5, 11.5), (1.5, 11.5)]
    else:
        x1 = 18.5 if wide else 17.5
        pts = [(1.5, 1.5 if not wide else 2.5), (x1, 1.5 if not wide else 2.5), (x1, 14.5), (8.5, 14.5), (4.5, 18.5), (4.5, 14.5), (1.5, 14.5)]
    return Part(poly(pts, closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="bubble", fill=True, closed=True)


@glyph("ActionCenter", "the action centre (a message)", styles=("regular", "filled", "accent"))
def action_center(n):
    rows = S(n, ((5.5, 4.5, 11.5), (8.5, 4.5, 9.5)), ((6.5, 5.5, 14.5), (10.5, 5.5, 11.5)))
    return [bubble(n)] + [Part(Path().M(a, y).H(b).s(), name=f"line{i}", inner=True, acc=True) for i, (y, a, b) in enumerate(rows)]


@glyph("Feedback", "give feedback (a smiling speech bubble)", styles=("regular", "filled", "accent"))
def feedback(n):
    eyes, (cx, cy), r = S(n, (((4, 4, 6, 6), (9, 4, 11, 6)), (7.5, 6.0), 3.0), (((5, 5, 7, 7), (12, 5, 14, 7)), (9.5, 7.0), 4.0))
    return [bubble(n, wide=False),
            Part(rrect(*eyes[0], 0), role="solid", inner=True, name="eyeL"), Part(rrect(*eyes[1], 0), role="solid", inner=True, name="eyeR"),
            Part(arc(cx, cy, r, 30, 150), name="smile", inner=True, acc=True)]


@glyph("Lightbulb", "an idea (a light bulb)", styles=("regular", "filled", "accent"))
def lightbulb(n):
    if n == 16:
        c, r, neck_y, n0, n1, l1, l2 = (8, 6.0), 4.5, 10.5, 5.5, 10.5, (12.5, 5.5, 10.5), (14.5, 6.5, 9.5)
    else:
        c, r, neck_y, n0, n1, l1, l2 = (10, 7.5), 6.0, 14.5, 7.5, 12.5, (16.5, 6.5, 13.5), (18.5, 7.5, 12.5)
    a = math.radians(135)
    p0 = (c[0] + r * math.cos(a), c[1] + r * math.sin(a))
    p1 = (c[0] - r * math.cos(a), p0[1])
    bulb = Path().M(n0, neck_y).L(*p0).A(r, *p1, large=1).L(n1, neck_y).Z().s()
    return [Part(bulb, name="bulb", fill=True, closed=True),
            Part(Path().M(l1[1], l1[0]).H(l1[2]).s(), name="base1", acc=True),
            Part(Path().M(l2[1], l2[0]).H(l2[2]).s(), name="base2", acc=True)]


@glyph("Color", "colour (a drop)", styles=("regular", "filled", "accent"))
def color(n):
    top, (cx, cy), r = S(n, (1.5, (8, 10.0), 4.5), (1.5, (10, 12.5), 6.0))
    lt, rt = tangent_pts((cx, top), (cx, cy), r)
    drop = Path().M(cx, top).L(*rt).A(r, *lt, large=1, sweep=0).Z().s()
    y, w = S(n, (10, 2.5), (12, 4))                                        # the paint in it: an empty drop is water (Impossible Fonts, 2026-12-17)
    paint = Path().M(cx - w, y).H(cx + w).A(w, cx - w, y, sweep=1).Z().s()
    return [Part(drop, name="drop", fill=True, closed=True), Part(paint, role="solid", inner=True, acc=True, name="paint")]


@glyph("Font", "fonts (a letter A)", styles=("regular", "accent"))
def font(n):
    A, bar = S(n, ([(2.5, 14.5), (7.5, 1.5), (12.5, 14.5)], 10.5), ([(2.5, 18.5), (9.5, 1.5), (16.5, 18.5)], 13.5))
    (x0, y0), (x1, y1), (x2, y2) = A
    t = (y0 - bar) / (y0 - y1)
    return [Part(poly(A), name="A", join=("bar",)),
            Part(Path().M(x0 + (x1 - x0) * t, bar).H(x2 - (x2 - x1) * t).s(), name="bar", acc=True, join=("A",))]


@glyph("Emoji", "emoji (a smiling face)", styles=("regular", "filled", "accent"))
def emoji(n):
    face, eyes, smile = S(n, ((8, 8, 6.5), ((5, 5, 7, 7), (9, 5, 11, 7)), ((8, 8), 3.5)),
                          ((10, 10, 8.5), ((6, 6, 8, 8), (12, 6, 14, 8)), ((10, 10), 4.5)))
    return [Part(circle(*face), name="face", fill=True, closed=True),
            Part(rrect(*eyes[0], 0), role="solid", inner=True, name="eyeL"), Part(rrect(*eyes[1], 0), role="solid", inner=True, name="eyeR"),
            Part(arc(smile[0][0], smile[0][1], smile[1], 30, 150), name="smile", inner=True, acc=True)]


@glyph("LocaleLanguage", "language (a letter A beside a script character)", styles=("regular", "accent"))
def locale(n):
    if n == 16:
        top, tick, d1, d2, A, bar = (2.5, 1.5, 7.5), (4.5, 1.5, 2.5), ((6.5, 2.5), (2.5, 8.5)), ((3.5, 4.5), (7.5, 8.5)), [(8.5, 14.5), (11.5, 6.5), (14.5, 14.5)], 11.5
    else:
        top, tick, d1, d2, A, bar = (3.5, 1.5, 9.5), (5.5, 1.5, 3.5), ((8.5, 3.5), (2.5, 10.5)), ((4.5, 5.5), (9.5, 10.5)), [(10.5, 18.5), (14.5, 7.5), (18.5, 18.5)], 14.5
    (x0, y0), (x1, y1), (x2, y2) = A
    t = (y0 - bar) / (y0 - y1)
    return [Part(Path().M(top[1], top[0]).H(top[2]).s(), name="top", join=("tick", "d1")),
            Part(Path().M(tick[0], tick[1]).V(tick[2]).s(), name="tick", join=("top",)),
            Part(poly(list(d1)), name="d1", join=("top", "d2")), Part(poly(list(d2)), name="d2", join=("d1",)),
            Part(poly(A), name="A", acc=True, join=("bar",)),
            Part(Path().M(x0 + (x1 - x0) * t, bar).H(x2 - (x2 - x1) * t).s(), name="bar", acc=True, join=("A",))]


@glyph("Globe", "the internet, a globe")
def globe(n):
    c, r, eqy, rx = S(n, (8, 6.5, 7.5, 2.5), (10, 8.5, 9.5, 3.5))
    return [Part(circle(c, c, r), name="globe", fill=True, closed=True, join=("equator", "meridian")),
            Part(Path().M(c - r, eqy).H(c + r).s(), name="equator", inner=True, join=("globe", "meridian"),
                 knock_d=Path().M(c - r + 1, eqy).H(c + r - 1).s()),
            Part(ellipse(c, c, rx, r), name="meridian", inner=True, closed=True, join=("globe", "equator"),
                 knock_d=ellipse(c, c, rx, r - 1.5))]


@glyph("DeveloperTools", "developer tools (a terminal prompt)", styles=("regular", "filled", "accent"))
def dev_tools(n):
    frame, prompt, cursor = S(n, ((1.5, 2.5, 14.5, 13.5), [(4.5, 5.5), (6.5, 7.5), (4.5, 9.5)], (9.5, 8.5, 11.5)),
                              ((1.5, 3.5, 18.5, 16.5), [(5.5, 6.5), (8.5, 9.5), (5.5, 12.5)], (12.5, 10.5, 14.5)))
    return [Part(rrect(*frame, 0.5), name="frame", fill=True, closed=True),
            Part(poly(prompt), name="prompt", inner=True, acc=True),
            Part(Path().M(cursor[1], cursor[0]).H(cursor[2]).s(), name="cursor", inner=True)]


@glyph("Shop", "the store (a shopping bag)")
def shop(n):
    body, (hx, hy), hr = S(n, ((1.5, 4.5, 14.5, 14.5), (8, 4.5), 3.0), ((1.5, 5.5, 18.5, 18.5), (10, 5.5), 4.0))
    return [Part(rrect(*body, 0.5), name="bag", fill=True, closed=True, join=("handle",)),
            Part(arc(hx, hy, hr, 180, 360), name="handle", join=("bag",))]


@glyph("SignOut", "sign out", styles=("regular", "accent"))
def sign_out(n):
    if n == 16:
        frame, y, a, hd = [(7.5, 1.5), (1.5, 1.5), (1.5, 13.5), (7.5, 13.5)], 7.5, (5.5, 14.5), [(11.5, 4.5), (14.5, 7.5), (11.5, 10.5)]
    else:
        frame, y, a, hd = [(9.5, 1.5), (1.5, 1.5), (1.5, 17.5), (9.5, 17.5)], 9.5, (6.5, 18.5), [(14.5, 5.5), (18.5, 9.5), (14.5, 13.5)]
    return [Part(poly(frame, r=0.5), name="door"),
            Part(Path().M(a[0], y).H(a[1]).s(), name="shaft", acc=True, join=("head",)),
            Part(poly(hd), name="head", acc=True, join=("shaft",))]


@glyph("Diagnostic", "diagnostics (a pulse)", styles=("regular", "filled", "accent"))
def diagnostic(n):
    if n == 16:
        frame, pulse, kp = (1.5, 2.5, 14.5, 13.5), [(3.5, 8.5), (4.5, 8.5), (6, 5.5), (8.5, 11), (10, 8.5), (12.5, 8.5)], [(3.5, 8.5), (4.5, 8.5), (6, 5.5), (8.5, 11), (10, 8.5), (12.5, 8.5)]
    else:
        frame, pulse, kp = (1.5, 3.5, 18.5, 16.5), [(3.5, 10.5), (5.5, 10.5), (7.5, 6.5), (10.5, 14), (12.5, 10.5), (16.5, 10.5)], [(3.5, 10.5), (5.5, 10.5), (7.5, 6.5), (10.5, 14), (12.5, 10.5), (16.5, 10.5)]
    return [Part(rrect(*frame, 0.5), name="frame", fill=True, closed=True),
            Part(poly(pulse), name="pulse", inner=True, acc=True, knock_d=poly(kp))]


@glyph("Calculator", "calculator", styles=("regular", "filled", "accent"))
def calculator(n):
    if n == 16:
        body, disp, keys = (2.5, 1.5, 13.5, 14.5), (4.5, 3.5, 11.5, 6.5), [(4, 8), (7, 8), (10, 8), (4, 11), (7, 11), (10, 11)]
    else:
        body, disp, keys = (3.5, 1.5, 16.5, 18.5), (5.5, 3.5, 14.5, 6.5), [(5, 9), (9, 9), (13, 9), (5, 14), (9, 14), (13, 14)]
    out = [Part(rrect(*body, 0.5), name="body", fill=True, closed=True),
           Part(rrect(*disp, 0), name="display", inner=True, acc=True, closed=True, knock_solid=True)]
    out += [Part(rrect(x, y, x + 2, y + 2, 0), role="solid", inner=True, name=f"key{i}") for i, (x, y) in enumerate(keys)]
    return out


@glyph("Repair", "repair (a wrench)", styles=("regular", "filled"))
def repair(n):
    if n == 16:
        c, l1, l2, half, depth = (10.25, 5.75), ((6.5, 7.5), (2.5, 11.5)), ((8.5, 9.5), (4.5, 13.5)), 1.4, 3.0
    else:
        c, l1, l2, half, depth = (13, 7), ((8.5, 9.5), (2.5, 15.5)), ((10.5, 11.5), (4.5, 17.5)), 1.8, 3.6
    r = math.dist(c, l1[0])
    cap = math.dist(l1[1], l2[1]) / 2
    u = (math.cos(math.radians(305)), math.sin(math.radians(305)))      # the jaw axis, up and to the right (off 45 degrees, so its flats need no pixel-centre fit)
    v = (-u[1], u[0])
    def on(s, t):
        return (c[0] + v[0] * s + u[0] * t, c[1] + v[1] * s + u[1] * t)
    t_out = math.sqrt(r * r - half * half)
    jaws = sorted([(on(s, t_out), on(s, t_out - depth)) for s in (-half, half)],
                  key=lambda j: math.degrees(math.atan2(j[0][1] - c[1], j[0][0] - c[0])) % 360)
    ang = lambda p: math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) % 360
    lg = lambda a, b: 1 if ((b - a) % 360) > 180 else 0
    (o1, i1), (o2, i2) = jaws
    p = (Path().M(*l1[0]).A(r, *o1, large=lg(ang(l1[0]), ang(o1))).L(*i1).L(*i2).L(*o2)
         .A(r, *l2[0], large=lg(ang(o2), ang(l2[0]))).L(*l2[1]).A(cap, *l1[1]).Z().s())
    return [Part(p, name="wrench", fill=True, closed=True)]


# ---------------------------------------------------------------- batch 6: File Explorer, media, text
def circle_isect(C1, r1, C2, r2, upper=True):
    d = math.dist(C1, C2)
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0))
    ux, uy = (C2[0] - C1[0]) / d, (C2[1] - C1[1]) / d
    mx, my = C1[0] + a * ux, C1[1] + a * uy
    p1, p2 = (mx + h * uy, my - h * ux), (mx - h * uy, my + h * ux)
    return min(p1, p2, key=lambda p: p[1]) if upper else max(p1, p2, key=lambda p: p[1])


def page_parts(n, lines=()):
    if n == 16:
        pts, fold = [(2.5, 1.5), (9.5, 1.5), (13.5, 5.5), (13.5, 14.5), (2.5, 14.5)], [(9.5, 1.5), (9.5, 5.5), (13.5, 5.5)]
    else:
        pts, fold = [(3.5, 1.5), (11.5, 1.5), (16.5, 6.5), (16.5, 18.5), (3.5, 18.5)], [(11.5, 1.5), (11.5, 6.5), (16.5, 6.5)]
    # the cut stops 1 unit inside the outline: its ends land on pixel centres, so they clear fully, and a 1 px rim stays
    kfold = [(fold[0][0], fold[0][1] + 1), fold[1], (fold[2][0] - 1, fold[2][1])]
    out = [Part(poly(pts, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5}), name="page", fill=True, closed=True, join=("fold",)),
           Part(poly(fold), name="fold", inner=True, join=("page",), knock_d=poly(kfold))]
    for i, (y, a, b) in enumerate(lines):
        out.append(Part(Path().M(a, y).H(b).s(), name=f"line{i}", inner=True))
    return out


glyph("Document", "a document", styles=("regular", "filled"))(lambda n: page_parts(n, S(n, ((8.5, 4.5, 11.5), (11.5, 4.5, 11.5)), ((10.5, 6.5, 13.5), (14.5, 6.5, 13.5)))))
glyph("Page", "a page")(lambda n: page_parts(n))


def folder_pts(n):
    return S(n, [(1.5, 2.5), (6.5, 2.5), (8.5, 4.5), (14.5, 4.5), (14.5, 13.5), (1.5, 13.5)],
             [(1.5, 3.5), (7.5, 3.5), (9.5, 5.5), (18.5, 5.5), (18.5, 16.5), (1.5, 16.5)])


def folder_part():
    return lambda n: Part(poly(folder_pts(n), closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="folder", fill=True, closed=True)


@glyph("OpenFolderHorizontal", "an open folder", styles=("regular", "filled", "accent"))
def open_folder(n):
    back, front = S(n, ([(12.5, 5.5), (12.5, 4.5), (8.5, 4.5), (6.5, 2.5), (1.5, 2.5), (1.5, 13.5)], [(1.5, 13.5), (4.5, 7.5), (14.5, 7.5), (11.5, 13.5)]),
                    ([(15.5, 6.5), (15.5, 5.5), (9.5, 5.5), (7.5, 3.5), (1.5, 3.5), (1.5, 17.5)], [(1.5, 17.5), (5.5, 8.5), (18.5, 8.5), (14.5, 17.5)]))
    return [Part(poly(back, r={1: 0.5, 4: 0.5}), name="back"),
            Part(poly(front, closed=True, r={2: 0.5}), name="front", fill=True, closed=True, acc=True, gap=True)]


@glyph("NewFolder", "a new folder", styles=("regular", "filled", "accent"))
def new_folder(n):
    if n == 16:
        c, k, outline = (12.5, 11.5), 2, [(14.5, 7.5), (14.5, 4.5), (8.5, 4.5), (6.5, 2.5), (1.5, 2.5), (1.5, 13.5), (8.5, 13.5)]
        notch = [(1.5, 2.5), (6.5, 2.5), (8.5, 4.5), (14.5, 4.5), (14.5, 7.5), (8.5, 7.5), (8.5, 13.5), (1.5, 13.5)]
    else:
        c, k, outline = (15.5, 13.5), 3, [(18.5, 8.5), (18.5, 5.5), (9.5, 5.5), (7.5, 3.5), (1.5, 3.5), (1.5, 16.5), (10.5, 16.5)]
        notch = [(1.5, 3.5), (7.5, 3.5), (9.5, 5.5), (18.5, 5.5), (18.5, 8.5), (10.5, 8.5), (10.5, 16.5), (1.5, 16.5)]
    plus = Path().M(c[0], c[1] - k).V(c[1] + k).M(c[0] - k, c[1]).H(c[0] + k).s()
    return [Part(poly(outline, r={1: 0.5, 4: 0.5, 5: 0.5}), name="folder", only="outline"),
            Part(poly(notch, closed=True, r={0: 0.5, 3: 0.5, 7: 0.5}), name="folderfill", fill=True, closed=True, only="filled"),
            Part(plus, name="plus", acc=True)]


@glyph("MoveToFolder", "move into a folder", styles=("regular", "filled", "accent"))
def move_to(n):
    if n == 16:
        arrow, outline = Path().M(1.5, 11.5).H(6.5).M(4.5, 9.5).L(6.5, 11.5).L(4.5, 13.5).s(), [(8.5, 13.5), (14.5, 13.5), (14.5, 4.5), (8.5, 4.5), (6.5, 2.5), (1.5, 2.5), (1.5, 7.5)]
        notch = [(1.5, 2.5), (6.5, 2.5), (8.5, 4.5), (14.5, 4.5), (14.5, 13.5), (8.5, 13.5), (8.5, 7.5), (1.5, 7.5)]
    else:
        arrow, outline = Path().M(1.5, 13.5).H(8.5).M(5.5, 10.5).L(8.5, 13.5).L(5.5, 16.5).s(), [(10.5, 16.5), (18.5, 16.5), (18.5, 5.5), (9.5, 5.5), (7.5, 3.5), (1.5, 3.5), (1.5, 8.5)]
        notch = [(1.5, 3.5), (7.5, 3.5), (9.5, 5.5), (18.5, 5.5), (18.5, 16.5), (10.5, 16.5), (10.5, 8.5), (1.5, 8.5)]
    return [Part(poly(outline, r={1: 0.5, 2: 0.5, 5: 0.5}), name="folder", only="outline"),
            Part(poly(notch, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5}), name="folderfill", fill=True, closed=True, only="filled"),
            Part(arrow, name="arrow", acc=True)]


@glyph("ZipFolder", "a compressed (zip) file", styles=("regular", "filled", "accent"))
def zip_file(n):
    if n == 16:
        teeth, pull = [(3.5, 6.5, 7.5), (5.5, 5.5, 6.5), (7.5, 6.5, 7.5)], (5.5, 9.5, 8.5, 12.5)
    else:
        # one pixel left of the 20 px fold, which is a pixel larger than at 16
        teeth, pull = [(3.5, 8.5, 9.5), (5.5, 7.5, 8.5), (7.5, 8.5, 9.5), (9.5, 7.5, 8.5)], (6.5, 11.5, 10.5, 15.5)
    out = page_parts(n)
    out += [Part(Path().M(a, y).H(b).s(), name=f"tooth{i}", inner=True, acc=True) for i, (y, a, b) in enumerate(teeth)]
    out.append(Part(rrect(*pull, 0.5), name="pull", inner=True, acc=True, closed=True))
    return out


@glyph("Video", "a video", styles=("regular", "filled", "accent"))
def video(n):
    body, tri = S(n, ((1.5, 3.5, 9.5, 12.5), [(11.5, 6.5), (14.5, 4.5), (14.5, 11.5), (11.5, 9.5)]),
                  ((1.5, 4.5, 12.5, 15.5), [(14.5, 8.5), (18.5, 5.5), (18.5, 14.5), (14.5, 11.5)]))
    return [Part(rrect(*body, 0.5), name="body", fill=True, closed=True),
            Part(poly(tri, closed=True, r={1: 0.5, 2: 0.5}), name="lens", fill=True, closed=True, acc=True)]


@glyph("MusicNote", "music (notes)", styles=("regular", "filled", "accent"))
def music(n):
    if n == 16:
        h1, h2, beam = (4.5, 12.5, 2.0), (11.5, 10.5, 2.0), ((6.5, 3.5), (13.5, 1.5))
    else:
        h1, h2, beam = (5, 16, 2.5), (14, 13, 2.5), ((7.5, 4.5), (16.5, 1.5))
    s1 = (h1[0] + h1[2], h1[1]); s2 = (h2[0] + h2[2], h2[1])
    return [Part(circle(*h1), name="h1", fill=True, closed=True, join=("s1",)),
            Part(circle(*h2), name="h2", fill=True, closed=True, join=("s2",)),
            Part(Path().M(*s1).V(beam[0][1]).s(), name="s1", join=("h1", "beam")),
            Part(Path().M(*s2).V(beam[1][1]).s(), name="s2", join=("h2", "beam")),
            Part(poly(list(beam)), name="beam", acc=True, join=("s1", "s2"))]


@glyph("Library", "a library (books)", styles=("regular", "filled", "accent"))
def library(n):
    books, bands = S(n, (((1.5, 1.5, 4.5, 14.5), (6.5, 1.5, 9.5, 14.5), (11.5, 4.5, 14.5, 14.5)), (4.5, 4.5, 7.5)),
                     (((1.5, 1.5, 5.5, 18.5), (7.5, 1.5, 11.5, 18.5), (13.5, 5.5, 17.5, 18.5)), (5.5, 5.5, 9.5)))
    out = []
    for i, (b, y) in enumerate(zip(books, bands)):
        out.append(Part(rrect(*b, 0.5), name=f"b{i}", fill=True, closed=True, acc=(i == 2), join=(f"band{i}",)))
        out.append(Part(Path().M(b[0], y).H(b[2]).s(), name=f"band{i}", inner=True, acc=(i == 2), join=(f"b{i}",),
                        knock_d=Path().M(b[0] + 0.5, y - 1.5).H(b[2] - 0.5).V(y + 0.5).H(b[0] + 0.5).Z().s(), knock_solid=True))
    return out


@glyph("HardDrive", "a drive", styles=("regular", "filled", "accent"))
def drive(n):
    # seen from above the front: the top plane is what tells a drive from a socket (Impossible Fonts, 2026-12-17)
    (l, back, top, edge, r, bottom), slot, led = S(n, ((1.5, 3.5, 2.5, 6.5, 14.5, 13.5), (3, 9, 9, 11), (11, 9, 13, 11)),
                                                   ((1.5, 4.5, 3.5, 9.5, 18.5, 16.5), (4, 12, 11, 14), (14, 12, 16, 14)))
    return [Part(Path().M(l, edge).L(back, top).H(l + r - back).L(r, edge).V(bottom - 1).A(1, r - 1, bottom).H(l + 1).A(1, l, bottom - 1).Z().s(), name="frame", fill=True, closed=True),
            Part(Path().M(l, edge).H(r).s(), inner=True, name="edge", join=("frame",)),
            Part(rrect(*slot, 0), role="solid", inner=True, name="slot"),
            Part(rrect(*led, 0), role="solid", inner=True, acc=True, name="led")]


@glyph("USB", "a USB device (a USB-A plug)", styles=("regular", "filled", "accent"))
def usb(n):
    shell, holes, body = S(n, ((3.5, 1.5, 12.5, 6.5), ((5, 3, 7, 5), (9, 3, 11, 5)), (2.5, 6.5, 13.5, 14.5)),
                           ((4.5, 1.5, 15.5, 7.5), ((6, 3, 8, 5), (12, 3, 14, 5)), (3.5, 7.5, 16.5, 18.5)))
    return [Part(rrect(*shell, 0.5), name="shell", fill=True, closed=True, acc=True, join=("body",)),
            Part(rrect(*holes[0], 0), role="solid", inner=True, name="h0"), Part(rrect(*holes[1], 0), role="solid", inner=True, name="h1"),
            Part(rrect(*body, 0.5), name="body", fill=True, closed=True, join=("shell",))]


@glyph("Network", "a network", styles=("regular", "filled", "accent"))
def network(n):
    if n == 16:
        top, l, r_, bus, drops = (5.5, 1.5, 9.5, 5.5), (1.5, 10.5, 5.5, 14.5), (9.5, 10.5, 13.5, 14.5), 7.5, (3.5, 11.5)
    else:
        top, l, r_, bus, drops = (6.5, 1.5, 12.5, 7.5), (1.5, 12.5, 7.5, 18.5), (11.5, 12.5, 17.5, 18.5), 9.5, (4.5, 14.5)
    cx = (top[0] + top[2]) / 2
    wires = (Path().M(cx, top[3] + 1).V(bus).M(drops[0], l[1] - 1).V(bus).H(drops[1]).V(r_[1] - 1).s())
    return [Part(rrect(*top, 0.5), name="hub", fill=True, closed=True, join=("wires",)),
            Part(rrect(*l, 0.5), name="left", fill=True, closed=True, join=("wires",)),
            Part(rrect(*r_, 0.5), name="right", fill=True, closed=True, join=("wires",)),
            Part(wires, name="wires", acc=True, join=("hub", "left", "right"))]


@glyph("Cloud", "the cloud")
def cloud(n):
    if n == 16:
        c1, r1, c2, r2, c3, r3 = (4.5, 9.5), 3.0, (8.5, 7.5), 4.5, (11.5, 9.5), 3.0
    else:
        c1, r1, c2, r2, c3, r3 = (5, 13), 3.5, (10, 9.5), 5.5, (15, 13), 3.5
    p12 = circle_isect(c1, r1, c2, r2)
    p23 = circle_isect(c2, r2, c3, r3)
    b1, b3 = (c1[0], c1[1] + r1), (c3[0], c3[1] + r3)
    def large(C, p, q):
        a0 = math.degrees(math.atan2(p[1] - C[1], p[0] - C[0]))
        a1 = math.degrees(math.atan2(q[1] - C[1], q[0] - C[0]))
        return 1 if (a1 - a0) % 360 > 180 else 0
    p = (Path().M(*b1).A(r1, *p12, large=large(c1, b1, p12)).A(r2, *p23, large=large(c2, p12, p23))
         .A(r3, *b3, large=large(c3, p23, b3)).Z().s())
    return [Part(p, name="cloud", fill=True, closed=True)]


@glyph("Mail", "mail", styles=("regular", "filled", "accent"))
def mail(n):
    frame, flap, kflap = S(n, ((1.5, 3.5, 14.5, 12.5), [(1.5, 4.5), (8, 9.5), (14.5, 4.5)], [(3, 5.5), (8, 9.5), (13, 5.5)]),
                           ((1.5, 4.5, 18.5, 15.5), [(1.5, 5.5), (10, 11.5), (18.5, 5.5)], [(3, 6.5), (10, 11.5), (17, 6.5)]))
    return [Part(rrect(*frame, 0.5), name="frame", fill=True, closed=True, join=("flap",)),
            Part(poly(flap), name="flap", inner=True, acc=True, join=("frame",), knock_d=poly(kflap))]


@glyph("CellPhone", "a phone", styles=("regular", "filled", "accent"))
def phone(n):
    body, spk = S(n, ((4.5, 1.5, 11.5, 14.5), (12.5, 6.5, 9.5)), ((5.5, 1.5, 14.5, 18.5), (16.5, 8.5, 11.5)))
    return [Part(rrect(*body, 0.5), name="body", fill=True, closed=True),
            Part(Path().M(spk[1], spk[0]).H(spk[2]).s(), name="bar", inner=True, acc=True)]


@glyph("List", "a list", styles=("regular",))
def list_(n):
    rows, x = S(n, ((2.5, 7.5, 12.5), (1.5, 2.5, 5.5, 14.5)), ((3.5, 9.5, 15.5), (1.5, 3.5, 6.5, 18.5)))
    out = []
    for i, y in enumerate(rows):
        out.append(Part(Path().M(x[0], y).H(x[1]).s(), name=f"m{i}"))
        out.append(Part(Path().M(x[2], y).H(x[3]).s(), name=f"l{i}"))
    return out


@glyph("BulletedList", "a bulleted list", styles=("regular", "accent"))
def bulleted(n):
    rows, x0 = S(n, ((2.5, 7.5, 12.5), (6.5, 14.5)), ((3.5, 9.5, 15.5), (6.5, 18.5)))
    out = []
    for i, y in enumerate(rows):
        out.append(Part(circle(2.5, y, 1.5), role="solid", name=f"dot{i}", acc=True))
        out.append(Part(Path().M(x0[0], y).H(x0[1]).s(), name=f"l{i}"))
    return out


def tiles4(n, acc=False):
    k = S(n, ((1.5, 6.5), (9.5, 14.5)), ((1.5, 8.5), (11.5, 18.5)))
    return [Part(rrect(x0, y0, x1, y1, 0.5), name=f"t{i}{j}", fill=True, closed=True, acc=acc and i == 1 and j == 1)
            for i, (x0, x1) in enumerate(k) for j, (y0, y1) in enumerate(k)]


glyph("ViewAll", "view all")(lambda n: tiles4(n))


@glyph("GridView", "grid view. Three equal squares with 1 px gaps cannot divide the 20 px box evenly, so at 20 px the grid sits 1 px above-left of centre")
def grid_view(n):
    starts, w = S(n, ((1.5, 6.5, 11.5), 3), ((1.5, 7.5, 13.5), 4))
    return [Part(rrect(x, y, x + w, y + w, 0.5), name=f"g{x}{y}", fill=True, closed=True) for x in starts for y in starts]


@glyph("Tiles", "tiles view")
def tiles(n):
    blocks = S(n, ((1.5, 1.5, 8.5, 8.5), (10.5, 1.5, 14.5, 8.5), (1.5, 10.5, 14.5, 14.5)),
               ((1.5, 1.5, 10.5, 10.5), (12.5, 1.5, 18.5, 10.5), (1.5, 12.5, 18.5, 18.5)))
    return [Part(rrect(*b, 0.5), name=f"b{i}", fill=True, closed=True) for i, b in enumerate(blocks)]


@glyph("PreviewLink", "the preview pane", styles=("regular", "filled", "accent"))
def preview(n):
    frame, div, rows = S(n, ((1.5, 2.5, 14.5, 13.5), 9.5, ((6.5, 3.5, 7.5), (9.5, 3.5, 7.5))),
                         ((1.5, 2.5, 18.5, 17.5), 11.5, ((7.5, 4.5, 9.5), (11.5, 4.5, 9.5))))
    out = [Part(rrect(*frame, 0.5), name="frame", fill=True, closed=True, join=("divider",)),
           Part(Path().M(div, frame[1]).V(frame[3]).s(), name="divider", inner=True, acc=True, join=("frame",),
                knock_d=Path().M(div, frame[1] + 1).V(frame[3] - 1).s())]
    out += [Part(Path().M(a, y).H(b).s(), name=f"r{i}", inner=True) for i, (y, a, b) in enumerate(rows)]
    return out


@glyph("OpenWith", "open with another app", styles=("regular", "filled", "accent"))
def open_with(n):
    t = tiles4(n)[:3]
    shaft, hd = S(n, (((9.5, 14.5), (14.5, 9.5)), [(11.5, 9.5), (14.5, 9.5), (14.5, 12.5)]),
                  (((11.5, 18.5), (18.5, 11.5)), [(14.5, 11.5), (18.5, 11.5), (18.5, 15.5)]))
    return t + [Part(poly(list(shaft)), name="shaft", acc=True, join=("head",)), Part(poly(hd), name="head", acc=True, join=("shaft",))]


@glyph("Recent", "recent (a clock)", styles=("regular", "filled", "accent"))
def recent(n):
    return clock(n)


def house(n, door=False):
    """The one house of the set: wider than high, with short eaves. A mark would cut its door, so only Home has one.
    Its width is odd, because only then the roof ends in a point: one whole pixel in the middle of the house."""
    (x, eaves), (a, wall), b, (d, lintel), m = S(n, ((1.5, 7.5), (2.5, 6.5), 13.5, (5.5, 9.5), 7.5), ((1.5, 10.5), (3.5, 8.5), 17.5, (7.5, 12.5), 9.5))
    peak, w = (m, eaves - m + x), 2 * m
    way = [(w - d, b), (w - d, lintel), (d, lintel), (d, b)] if door else []      # round the door, from the right
    k = len(way)
    return [Part(poly([peak, (w - a, wall), (w - a, b), *way, (a, b), (a, wall)], closed=True, r={2: 0.5, 3 + k: 0.5}),
                 name="house", fill=True, closed=True, join=("left", "right")),
            Part(poly([(a, wall), (x, eaves)]), name="left", join=("house",)), Part(poly([(w - a, wall), (w - x, eaves)]), name="right", join=("house",)),
            # A round join would blunt the point: this is the corner of the two lines, sharp at every size.
            Part(poly([(m, peak[1] - 0.7), (m + 0.7, peak[1]), (m, peak[1] + 0.7), (m - 0.7, peak[1])], closed=True), role="solid", name="peak", join=("house",))]


glyph("Home", "home")(lambda n: house(n, door=True))


@glyph("Play", "play")
def play(n):
    pts = S(n, [(2.5, 1.2), (14, 8), (2.5, 14.8)], [(3.5, 1.2), (18, 10), (3.5, 18.8)])
    return [Part(poly(pts, closed=True, r=0.5), name="tri", fill=True, closed=True)]


@glyph("Pause", "pause")
def pause(n):
    bars = S(n, ((3.5, 1.5, 6.5, 14.5), (9.5, 1.5, 12.5, 14.5)), ((4.5, 1.5, 8.5, 18.5), (11.5, 1.5, 15.5, 18.5)))
    return [Part(rrect(*b, 0.5), name=f"bar{i}", fill=True, closed=True) for i, b in enumerate(bars)]


@glyph("Stop", "stop")
def stop(n):
    return [Part(rrect(*S(n, (1.5, 1.5, 14.5, 14.5), (1.5, 1.5, 18.5, 18.5)), 0.5), name="square", fill=True, closed=True)]


@glyph("RepeatAll", "repeat all", styles=("regular", "accent"))
def repeat_all(n):
    if n == 16:
        up, uh, lo, lh = [(1.5, 6.5), (1.5, 4.5), (14.5, 4.5)], [(12.5, 2.5), (14.5, 4.5), (12.5, 6.5)], [(14.5, 9.5), (14.5, 11.5), (1.5, 11.5)], [(3.5, 9.5), (1.5, 11.5), (3.5, 13.5)]
    else:
        up, uh, lo, lh = [(1.5, 8.5), (1.5, 5.5), (18.5, 5.5)], [(15.5, 2.5), (18.5, 5.5), (15.5, 8.5)], [(18.5, 11.5), (18.5, 14.5), (1.5, 14.5)], [(4.5, 11.5), (1.5, 14.5), (4.5, 17.5)]
    return [Part(poly(up, r=0.5), name="top", join=("uh",)), Part(poly(uh), name="uh", acc=True, join=("top",)),
            Part(poly(lo, r=0.5), name="low", join=("lh",)), Part(poly(lh), name="lh", join=("low",))]


@glyph("Shuffle", "shuffle", styles=("regular", "accent"))
def shuffle(n):
    if n == 16:
        # 45-degree crossings, and a straight run of more than the head size before each head
        a, ah, b, bh = [(1.5, 4.5), (4.5, 4.5), (10.5, 10.5), (14.5, 10.5)], [(12.5, 8.5), (14.5, 10.5), (12.5, 12.5)], [(1.5, 10.5), (4.5, 10.5), (10.5, 4.5), (14.5, 4.5)], [(12.5, 2.5), (14.5, 4.5), (12.5, 6.5)]
    else:
        a, ah, b, bh = [(1.5, 5.5), (5.5, 5.5), (13.5, 13.5), (18.5, 13.5)], [(15.5, 10.5), (18.5, 13.5), (15.5, 16.5)], [(1.5, 13.5), (5.5, 13.5), (13.5, 5.5), (18.5, 5.5)], [(15.5, 2.5), (18.5, 5.5), (15.5, 8.5)]
    return [Part(poly(a), name="a", join=("ah",)), Part(poly(ah), name="ah", join=("a",)),
            Part(poly(b), name="b", gap=True, gap_w=1.75, acc=True, join=("bh",)), Part(poly(bh), name="bh", acc=True, join=("b",))]


@glyph("Bold", "bold text. The Bold glyph is drawn with 2 px strokes by definition", styles=("regular",))
def bold(n):
    if n == 16:
        x, top, midy, bot, r1, r2, b1, b2 = 4, 2, 8, 14, 3.0, 3.0, 8.5, 9.5
    else:
        x, top, midy, bot, r1, r2, b1, b2 = 5, 2, 10, 18, 4.0, 4.0, 10, 11
    p = (Path().M(x, top).V(bot).H(b2).A(r2, b2, midy, sweep=0).H(x).M(x, top).H(b1).A(r1, b1, midy).s())
    return [Part(p, name="B", w=2)]


@glyph("Italic", "italic text", styles=("regular",))
def italic(n):
    if n == 16:
        top, bot, slant = (1.5, 7.5, 13.5), (14.5, 2.5, 8.5), ((10.5, 1.5), (5.5, 14.5))
    else:
        top, bot, slant = (1.5, 9.5, 17.5), (18.5, 2.5, 10.5), ((13.5, 1.5), (6.5, 18.5))
    return [Part(Path().M(top[1], top[0]).H(top[2]).s(), name="top", join=("slant",)),
            Part(Path().M(bot[1], bot[0]).H(bot[2]).s(), name="bot", join=("slant",)),
            Part(poly(list(slant)), name="slant", join=("top", "bot"))]


@glyph("Underline", "underlined text", styles=("regular", "accent"))
def underline(n):
    if n == 16:
        x0, x1, y0, y1, ul = 4.5, 11.5, 1.5, 7.5, (14.5, 3.5, 12.5)
    else:
        x0, x1, y0, y1, ul = 5.5, 14.5, 1.5, 9.5, (18.5, 4.5, 15.5)
    r = (x1 - x0) / 2
    u = Path().M(x0, y0).V(y1).A(r, x1, y1, sweep=0).V(y0).s()
    return [Part(u, name="U"), Part(Path().M(ul[1], ul[0]).H(ul[2]).s(), name="rule", acc=True)]


def align(n, mode):
    ys, full, short = S(n, ((1.5, 5.5, 9.5, 13.5), (1.5, 14.5), 9), ((2.5, 7.5, 12.5, 17.5), (1.5, 18.5), 11))
    out = []
    for i, y in enumerate(ys):
        a, b = full
        if i % 2:
            if mode == "left":
                b = a + short
            elif mode == "right":
                a = b - short
            else:
                pad = (b - a - short) / 2
                a, b = a + pad, b - pad
        out.append(Part(Path().M(a, y).H(b).s(), name=f"l{i}"))
    return out


glyph("AlignLeft", "align left", styles=("regular",))(lambda n: align(n, "left"))
glyph("AlignCenter", "align centre", styles=("regular",))(lambda n: align(n, "center"))
glyph("AlignRight", "align right", styles=("regular",))(lambda n: align(n, "right"))


@glyph("FontSize", "font size (a large and a small A)", styles=("regular", "accent"))
def font_size(n):
    if n == 16:
        big, bbar, small, sbar = [(1.5, 14.5), (4.5, 2.5), (7.5, 14.5)], 10.5, [(9.5, 14.5), (12, 7.5), (14.5, 14.5)], 13.5
    else:
        big, bbar, small, sbar = [(1.5, 18.5), (6, 2.5), (10.5, 18.5)], 13.5, [(12.5, 18.5), (15.5, 9.5), (18.5, 18.5)], 15.5

    def bar(A, y):
        (x0, y0), (x1, y1), (x2, y2) = A
        t = (y0 - y) / (y0 - y1)
        return Path().M(x0 + (x1 - x0) * t, y).H(x2 - (x2 - x1) * t).s()
    return [Part(poly(big), name="A", join=("Abar",)), Part(bar(big, bbar), name="Abar", join=("A",)),
            Part(poly(small), name="a", acc=True, join=("abar",)), Part(bar(small, sbar), name="abar", acc=True, join=("a",))]


@glyph("Highlight", "highlight (a marker)", styles=("regular", "filled", "accent"))
def highlight(n):
    if n == 16:
        body, tip, seam, ul = [(6.5, 6.5), (11.5, 1.5), (14.5, 4.5), (9.5, 9.5)], [(6.5, 6.5), (9.5, 9.5), (6.5, 11.5), (5.5, 8.5)], ((6.5, 6.5), (9.5, 9.5)), (13.5, 1.5, 14.5)
    else:
        body, tip, seam, ul = [(7.5, 8.5), (14.5, 1.5), (18.5, 5.5), (11.5, 12.5)], [(7.5, 8.5), (11.5, 12.5), (7.5, 15.5), (6, 11)], ((7.5, 8.5), (11.5, 12.5)), (17.5, 1.5, 18.5)
    return [Part(poly(body + [], closed=True), name="body", fill=True, closed=True, join=("tip", "seam")),
            Part(poly(tip, closed=True), name="tip", fill=True, closed=True, join=("body", "seam")),
            Part(poly(list(seam)), name="seam", inner=True, join=("body", "tip")),
            Part(Path().M(ul[1], ul[0]).H(ul[2]).s(), name="ink", acc=True)]


@glyph("CalculatorBackspace", "backspace, delete the last digit", styles=("regular",), approved="the operator, 2026-12-16")
def calculator_backspace(n):
    # Design B1, Rounded. The approved quadratic curves are written as the same curves in cubic form.
    if n == 16:
        body = "M2 7L5.5 3.5C6.166667 2.833333 7 2.5 8 2.5H12A2.5 2.5 0 0 1 14.5 5V11A2.5 2.5 0 0 1 12 13.5H8C7 13.5 6.166667 13.166667 5.5 12.5L2 9C1.333333 8.333333 1.333333 7.666667 2 7Z"
        cross = "M7.25 6.25L10.75 9.75M10.75 6.25L7.25 9.75"
    else:
        body = "M2 9L6.5 4.5C7.166667 3.833333 8 3.5 9 3.5H15.5A3 3 0 0 1 18.5 6.5V13.5A3 3 0 0 1 15.5 16.5H9C8 16.5 7.166667 16.166667 6.5 15.5L2 11C1.333333 10.333333 1.333333 9.666667 2 9Z"
        cross = "M9.25 7.25L14.75 12.75M14.75 7.25L9.25 12.75"
    return [Part(body, name="body", closed=True), Part(cross, name="cross")]


# ==== Phase B, batch 1 (2026-12-22)
R, RF, RA, RFA = ("regular",), ("regular", "filled"), ("regular", "accent"), ("regular", "filled", "accent")


def solid(parts):
    """The Filled drawing of a symbol, for a name that is solid in every state: filled areas become solid
    shapes with their outline, and inner details are cut out."""
    def grown(d):
        """A circle grown by half a stroke, so its edge lies where the outline's outer edge was; None for another shape."""
        m = re.fullmatch(r"M(\S+) (\S+)A(\S+) \3 0 0 1 (\S+) \2A\3 \3 0 0 1 \1 \2Z", d)
        return m and circle((float(m[1]) + float(m[4])) / 2, float(m[2]), float(m[3]) + 0.5)
    out = []
    for p in parts:
        p.join = tuple(q for j in p.join for q in (j, j + "s", j + "o"))
        if p.role == "cutout" or p.only == "outline":
            continue
        if p.fill and grown(p.d):
            out.append(Part(grown(p.d), role="solid", name=(p.name or "f") + "s", gap=p.gap, gap_w=p.gap_w, join=p.join))
        elif p.inner and p.knock_solid and not p.knock_d and grown(p.d):
            out.append(Part(grown(p.d), role="solid", hole=True, name=p.name))
        elif p.fill:
            nm = p.name or "f"
            out.append(Part(p.d, role="solid", name=nm + "s", gap=p.gap, gap_w=p.gap_w + 0.5, join=(nm + "o",) + p.join))
            out.append(Part(p.d, w=p.w, name=nm + "o", join=(nm + "s",) + p.join))
        elif p.inner:
            out.append(Part(p.knock_d or p.d, role="solid" if (p.role == "solid" or p.knock_solid) else "stroke",
                            w=p.knock_w, hole=True, name=p.name))
        else:
            out.append(p)
    return out


def line(name, *pts, **kw):
    return Part(poly(list(pts)), name=name, **kw)


# ---- check boxes, radio buttons, toggles
def box(n):
    return rrect(1.5, 1.5, n - 1.5, n - 1.5, 0.5)


def tick(n):
    return S(n, [(4.5, 8.5), (6.5, 10.5), (11.5, 5.5)], [(5.5, 10.5), (8.5, 13.5), (14.5, 7.5)])


glyph("Checkbox", "an empty check box", styles=R)(lambda n: [Part(box(n), name="box", closed=True)])
glyph("CheckboxComposite", "a checked box", styles=RFA)(lambda n: [
    Part(box(n), name="box", fill=True, closed=True), line("tick", *tick(n), inner=True, acc=True)])
glyph("CheckboxFill", "the filled square behind a check mark", styles=R)(
    lambda n: [Part(rrect(1, 1, n - 1, n - 1, 1), role="solid", name="box")])
glyph("CheckboxCompositeReversed", "a filled check box with its check mark cut out; its symbol is 2 px like the status glyphs", styles=R)(
    lambda n: [Part(rrect(1, 1, n - 1, n - 1, 1), role="solid", name="box"),
               Part(poly(S(n, [(4, 8), (7, 11), (12, 6)], [(5, 10), (8, 13), (15, 6)])), w=2, hole=True, name="tick")])
glyph("RadioBtnOff", "a radio button that is not chosen", styles=R)(
    lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True)])
glyph("RadioBtnOn", "a chosen radio button", styles=RA)(
    lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True),
               Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", name="dot", acc=True)])


def toggle(n, on):
    pill, r, k = S(n, ((1.5, 4.5, 14.5, 11.5), 3.5, (5, 8, 2)), ((1.5, 5.5, 18.5, 14.5), 4.5, (6, 10, 3)))
    return [Part(rrect(*pill, r), name="track", fill=True, closed=True),
            Part(circle(n - k[0] if on else k[0], k[1], k[2]), role="solid", inner=True, acc=True, name="knob")]


glyph("ToggleLeft", "a switch with its knob at the left", styles=RFA)(lambda n: toggle(n, False))
glyph("ToggleRight", "a switch with its knob at the right", styles=RFA)(lambda n: toggle(n, True))


# ---- people and messages
def handset(n):
    # symmetric about the falling diagonal; the two straight necks lie on pixel-centre diagonals
    k = S(n, 1.0, 17 / 13)
    f = lambda x, y: (1.5 + (x - 1.5) * k, 1.5 + (y - 1.5) * k)
    a, b = S(n, ((6.3, 5.7), (5.2, 6.8)), ((7.9, 7.1), (6.6, 8.4)))      # the ear end's neck
    c, d = (n - b[1], n - b[0]), (n - a[1], n - a[0])                    # the mouth end's neck, reflected
    p = Path().M(*f(4.6, 1.5)).L(*f(6.6, 4.4)).C(*f(6.9, 4.9), *f(6.8, 5.3), *a).L(*b)
    p.C(*f(6.1, 8.3), *f(7.7, 9.9), *c).L(*d).C(*f(10.7, 9.2), *f(11.1, 9.1), *f(11.6, 9.4))
    p.L(*f(14.5, 11.4)).C(*f(14.5, 13.3), *f(13.3, 14.5), *f(11.5, 14.5)).C(*f(6.0, 14.5), *f(1.5, 10.0), *f(1.5, 4.5))
    p.C(*f(1.5, 2.7), *f(2.7, 1.5), *f(4.6, 1.5)).Z()
    return p.s()


glyph("Phone", "a phone handset: call")(lambda n: [Part(handset(n), name="handset", fill=True, closed=True)])
glyph("Comment", "a comment (an empty speech bubble)")(lambda n: [bubble(n), tip(n)])


@glyph("Message", "a message being written (a speech bubble with three dots)", styles=RFA)
def message(n):
    y, xs = S(n, (7, (5, 8, 11)), (8, (6, 10, 14)))
    return [bubble(n), tip(n)] + [Part(rrect(x - 1, y - 1, x + 1, y + 1, 0), role="solid", inner=True, acc=True, name=f"d{x}") for x in xs]


def tip(n):
    """The solid last pixel of bubble()'s tail, whose acute corner alone would ink it only in part."""
    x, y = S(n, (3, 14), (4, 18))
    return Part(rrect(x, y, x + 1, y + 1, 0), role="solid", name="tip", join=("bubble",))


def reply(n, all_=False):
    if n == 16:
        t, k, y, e, r, yb = 1.5, 4, 6.5, 14.5, 3, 12.5
    else:
        t, k, y, e, r, yb = 1.5, 5, 8.5, 18.5, 4, 16.5
    x = t + (4 if all_ else 0)
    out = [Part(Path().M(x, y).H(e - r).A(r, e, y + r).V(yb).s(), name="shaft", join=("head",)),
           line("head", (x + k, y - k), (x, y), (x + k, y + k), acc=True, join=("shaft",))]
    if all_:
        out.append(line("ah", (t + k, y - k), (t, y), (t + k, y + k), acc=True))
    return out


glyph("MailReply", "reply to the sender", styles=RA)(lambda n: reply(n))
glyph("Reply", "reply", styles=RA)(lambda n: reply(n))
glyph("MailReplyAll", "reply to everyone", styles=RA)(lambda n: reply(n, True))
glyph("MailForward", "forward a message", styles=RA)(lambda n: flip(reply(n), n))
glyph("Dislike", "dislike (thumb down)")(lambda n: flip(like(n), n, rows=True))
glyph("SendFill", "send, solid", styles=R)(lambda n: solid(send(n)))


@glyph("MailFill", "mail, solid", styles=R)
def mail_fill(n):
    fold = S(n, [(3.5, 5.5), (7.5, 9.5), (11.5, 5.5)], [(3.5, 6.5), (9.5, 12.5), (15.5, 6.5)])
    return [Part(rrect(*S(n, (1, 3, 15, 13), (1, 4, 19, 16)), 1), role="solid", name="env"), Part(poly(fold), hole=True, name="fold")]



glyph("FolderFill", "a folder, solid", styles=R)(lambda n: solid([folder_part()(n)]))
glyph("PinFill", "pin, solid", styles=R)(lambda n: solid(pin_parts(n, False)))


@glyph("Read", "a message that was read (an open envelope)")
def read(n):
    env, flap, k = S(n, ([(1.5, 5.5), (8, 1.4), (14.5, 5.5), (14.5, 14.5), (1.5, 14.5)], [(1.5, 5.5), (6.5, 10.5), (9.5, 10.5), (14.5, 5.5)], [(3.5, 7.5), (6.5, 10.5), (9.5, 10.5), (12.5, 7.5)]),
                     ([(1.5, 6.5), (10, 1.4), (18.5, 6.5), (18.5, 18.5), (1.5, 18.5)], [(1.5, 6.5), (8.5, 13.5), (11.5, 13.5), (18.5, 6.5)], [(3.5, 8.5), (8.5, 13.5), (11.5, 13.5), (16.5, 8.5)]))
    return [Part(poly(env, closed=True, r=0.5), name="env", fill=True, closed=True, join=("flap",)),
            Part(poly(flap), name="flap", inner=True, join=("env",), knock_d=poly(k))]


@glyph("AddFriend", "add a person", styles=RFA)
def add_friend(n):
    h, b, (px, py, k) = S(n, ((6, 5, 2.5), (1.5, 10.5, 10.5, 14.5, 3.0), (12.5, 4.5, 2)), ((8, 6, 3.5), (1.5, 12.5, 14.5, 18.5, 4.0), (16.5, 5.5, 2)))
    return [Part(circle(*h), name="head", fill=True, closed=True), Part(body(*b), name="body", fill=True, closed=True),
            Part(Path().M(px, py - k).V(py + k).s(), name="v", acc=True, join=("h",)),
            Part(Path().M(px - k, py).H(px + k).s(), name="h", acc=True, join=("v",))]


# ---- files, windows and panes
@glyph("CommandPrompt", "a command prompt: a window with a title bar and a prompt", styles=RFA)
def command_prompt(n):
    fr, bar, pr, cur = S(n, ((1.5, 1.5, 14.5, 14.5), 4.5, [(4.5, 7.5), (6.5, 9.5), (4.5, 11.5)], (11.5, 8.5, 11.5)),
                         ((1.5, 1.5, 18.5, 18.5), 5.5, [(5.5, 9.5), (8.5, 12.5), (5.5, 15.5)], (15.5, 10.5, 14.5)))
    x0, y0, x1, y1 = fr
    return [Part(rrect(*fr, 0.5), name="frame", fill=True, closed=True),
            Part(Path().M(x0, bar).H(x1).s(), name="bar", inner=True, join=("frame",), knock_d=Path().M(x0 + 2, bar).H(x1 - 2).s()),
            line("prompt", *pr, inner=True, acc=True, join=("tip",)), px(*pr[1], inner=True, acc=True, name="tip"), Part(Path().M(cur[1], cur[0]).H(cur[2]).s(), name="cur", inner=True, acc=True)]


def pane(n, close):
    fr, x, m, (a, b), k = S(n, ((1.5, 2.5, 14.5, 12.5), 5.5, 7.5, (8.5, 11.5), 2), ((1.5, 3.5, 18.5, 15.5), 6.5, 9.5, (9.5, 15.5), 3))
    hd = [(a + k, m - k), (a, m), (a + k, m + k)] if close else [(b - k, m - k), (b, m), (b - k, m + k)]
    return [Part(rrect(*fr, 0.5), name="frame", fill=True, closed=True),
            Part(Path().M(x, fr[1]).V(fr[3]).s(), name="side", inner=True, join=("frame",), knock_d=Path().M(x, fr[1] + 2).V(fr[3] - 2).s()),
            Part(Path().M(a, m).H(b).s(), name="shaft", inner=True, acc=True, join=("head",)),
            line("head", *hd, inner=True, acc=True, join=("shaft",))]


glyph("ClosePane", "close the side pane", styles=RFA)(lambda n: pane(n, True))
glyph("OpenPane", "open the side pane", styles=RFA)(lambda n: pane(n, False))


def dock(n, side):
    fr = S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5))
    x0, y0, x1, y1 = fr[0] + 1.5, fr[1] + 1.5, fr[2] - 1.5, fr[3] - 1.5
    w = S(n, 3, 4)
    b = {"left": (x0, y0, x0 + w, y1), "right": (x1 - w, y0, x1, y1), "bottom": (x0, y1 - w, x1, y1)}[side]
    return [Part(rrect(*fr, 0.5), name="frame", fill=True, closed=True),
            Part(rrect(*b, 0), role="solid", inner=True, acc=True, name="band")]


for _s in ("Left", "Right", "Bottom"):
    glyph(f"Dock{_s}", f"dock a panel to the {_s.lower()}", styles=RFA)(lambda n, _s=_s: dock(n, _s.lower()))


@glyph("Slideshow", "play a slide show", styles=RFA)
def slideshow(n):
    fr, tri, base = S(n, ((1.5, 1.5, 14.5, 11.5), [(6, 4), (11, 6.5), (6, 9)], (14.5, 4.5, 11.5)),
                      ((1.5, 1.5, 18.5, 14.5), [(8, 5), (14, 8), (8, 11)], (18.5, 5.5, 14.5)))
    return [Part(rrect(*fr, 0.5), name="frame", fill=True, closed=True),
            Part(poly(tri, closed=True), role="solid", inner=True, acc=True, name="tri"),
            Part(Path().M(base[1], base[0]).H(base[2]).s(), name="base")]


@glyph("ToolTip", "a tip (a label that points down)")
def tooltip(n):
    pts, rows = S(n, ([(1.5, 2.5), (14.5, 2.5), (14.5, 11.5), (10.5, 11.5), (8, 14), (5.5, 11.5), (1.5, 11.5)], ((5.5, 4.5, 11.5), (8.5, 4.5, 9.5))),
                  ([(1.5, 2.5), (18.5, 2.5), (18.5, 13.5), (13.5, 13.5), (10, 17), (6.5, 13.5), (1.5, 13.5)], ((6.5, 5.5, 14.5), (9.5, 5.5, 11.5))))
    return [Part(poly(pts, closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="tip", fill=True, closed=True)] + \
        [Part(Path().M(a, y).H(b).s(), name=f"l{y:g}", inner=True) for y, a, b in rows]


@glyph("Bookmarks", "a bookmark")
def bookmark(n):
    pts = S(n, [(3.5, 1.5), (12.5, 1.5), (12.5, 14.5), (8, 10), (3.5, 14.5)], [(4.5, 1.5), (15.5, 1.5), (15.5, 18.5), (10, 13), (4.5, 18.5)])
    ends = [Part(rrect(x - 0.5, y - 0.5, x + 0.5, y + 0.5, 0), role="solid", name=f"end{x:g}", join=("mark",)) for x, y in (pts[2], pts[4])]
    return [Part(poly(pts, closed=True, r={0: 0.5, 1: 0.5}), name="mark", fill=True, closed=True)] + ends


@glyph("Dictionary", "a dictionary: a book with a letter A on its cover", styles=RFA)
def dictionary(n):
    a = S(n, ((5.5, 9.5), (7.5, 3.5), (8.5, 3.5), (10.5, 9.5)), ((6.5, 12.5), (9.5, 4.5), (10.5, 4.5), (13.5, 12.5)))
    return book(n)[:2] + letter_a(a, S(n, 7.5, 9.5), acc=True)


def letter_a(pts, bar, inner=True, acc=False):
    """A capital A for a small space: two legs that lean from the foot to the top, and a bar between them."""
    (x0, y0), (x1, y1), *_ = pts
    k = (x1 - x0) * (y0 - bar) / (y0 - y1)
    return [Part(poly(pts), name="a", inner=inner, acc=acc, join=("abar",)), Part(Path().M(x0 + k, bar).H(pts[-1][0] - k).s(), name="abar", inner=inner, acc=acc, join=("a",))]


def book(n):
    """A closed book with a title. It is also what a mark is laid on: a mark would cut the letter of the dictionary."""
    x0, x1, y0, y1, r, yl, (ty, ta, tb) = S(n, (2.5, 13.5, 1.5, 14.5, 1.5, 11.5, (4.5, 5.5, 10.5)), (3.5, 16.5, 1.5, 18.5, 2.0, 14.5, (5.5, 6.5, 13.5)))
    cover = Path().M(x1, y1 - 0.5).A(0.5, x1 - 0.5, y1).H(x0 + r).A(r, x0, y1 - r).V(y0 + r).A(r, x0 + r, y0).H(x1 - 0.5).A(0.5, x1, y0 + 0.5).Z().s()
    return [Part(cover, name="cover", fill=True, closed=True, join=("page",)),
            Part(Path().M(x0, y1 - r).A(y1 - r - yl, x0 + y1 - r - yl, yl).H(x1).s(), name="page", inner=True, join=("cover",),
                 knock_d=Path().M(x0 + 2, yl).H(x1 - 2).s()),
            Part(Path().M(ta, ty).H(tb).s(), name="title", inner=True, acc=True)]


def cal_frame(n):
    return calendar(n)[:2]


glyph("CalendarDay", "one day in a calendar", styles=RFA)(lambda n: cal_frame(n) + [
    Part(rrect(*S(n, (6, 7, 10, 11), (7, 9, 13, 15)), 0), role="solid", inner=True, acc=True, name="day")])
glyph("CalendarWeek", "one week in a calendar", styles=RFA)(lambda n: cal_frame(n) + [
    Part(rrect(*S(n, (4, 8, 12, 11), (4, 10, 16, 14)), 0), role="solid", inner=True, acc=True, name="week")])


# ---- objects
@glyph("Work", "work (a briefcase)")
def work(n):
    b, h, y = S(n, ((1.5, 4.5, 14.5, 13.5), [(5.5, 4.5), (5.5, 1.5), (10.5, 1.5), (10.5, 4.5)], 8.5),
                ((1.5, 5.5, 18.5, 17.5), [(6.5, 5.5), (6.5, 1.5), (13.5, 1.5), (13.5, 5.5)], 10.5))
    x0, y0, x1, y1 = b
    c = n / 2
    return [Part(rrect(*b, 0.5), name="case", fill=True, closed=True, join=("handle", "belt")),
            Part(poly(h, r=0.5), name="handle", join=("case",)),
            Part(Path().M(x0, y).H(x1).s(), name="belt", inner=True, join=("case", "clasp"), knock_d=Path().M(x0 + 2, y).H(x1 - 2).s()),
            Part(rrect(c - 1, y - 0.5, c + 1, y + 2.5, 0), role="solid", inner=True, name="clasp", join=("belt",))]


@glyph("Bank", "a bank")
def bank(n):
    roof, cols, (ya, yb), base = S(n, ([(1.5, 6.5), (8, 1.4), (14.5, 6.5)], (3.5, 6.5, 9.5, 12.5), (8.5, 11.5), (14.5, 1.5, 14.5)),
                                   ([(1.5, 7.5), (10, 1.4), (18.5, 7.5)], (3.5, 7.5, 12.5, 16.5), (9.5, 15.5), (18.5, 1.5, 18.5)))
    return [Part(poly(roof, closed=True, r=0.5), name="roof", fill=True, closed=True)] + \
        [Part(Path().M(x, ya).V(yb).s(), name=f"c{x:g}") for x in cols] + [Part(Path().M(base[1], base[0]).H(base[2]).s(), name="base")]


@glyph("Package", "a package (a box). Its middle edge is one pixel column, so it follows the above-left centring rule")
def package(n):
    hexa, top, stem = S(n, ([(7.5, 1.4), (13.5, 4.5), (13.5, 11.5), (7.5, 14.6), (1.5, 11.5), (1.5, 4.5)], [(1.5, 4.5), (7.5, 7.5), (13.5, 4.5)], (7.5, 7.5, 14.5)),
                        ([(9.5, 1.4), (17.5, 5.5), (17.5, 14.5), (9.5, 18.6), (1.5, 14.5), (1.5, 5.5)], [(1.5, 5.5), (9.5, 9.5), (17.5, 5.5)], (9.5, 9.5, 18.5)))
    kt = S(n, [(3.5, 5.5), (7.5, 7.5), (11.5, 5.5)], [(3.5, 6.5), (9.5, 9.5), (15.5, 6.5)])
    return [Part(poly(hexa, closed=True, r=0.5), name="box", fill=True, closed=True, join=("top", "stem")),
            Part(poly(top), name="top", inner=True, join=("box", "stem"), knock_d=poly(kt)),
            Part(Path().M(stem[0], stem[1]).V(stem[2]).s(), name="stem", inner=True, join=("box", "top"), knock_d=Path().M(stem[0], stem[1]).V(stem[2] - 2).s())]


@glyph("Education", "education (a graduation cap)")
def education(n):
    cap, (x0, x1, yt, ys, yb), (tx, ta, tb) = S(n, ([(8, 2.4), (14.5, 5.5), (8, 8.6), (0.9, 5.5)], (4.5, 11.5, 7.5, 11.5, 13.5), (14.5, 5.5, 10.5)),
                                               ([(10, 3.4), (18.5, 7.5), (10, 11.6), (0.9, 7.5)], (5.5, 14.5, 9.5, 14.5, 16.5), (18.5, 7.5, 13.5)))
    bowl = Path().M(x0, yt).V(ys).C(x0 + 1.5, yb, x1 - 1.5, yb, x1, ys).V(yt).s()
    return [Part(bowl, name="bowl", fill=True, closed=False, join=("cap",)),
            # Filled: the crown stops 1 px short of the board, so the board keeps its lower V
            Part(poly([(cap[0][0], cap[0][1] - 1.7), (cap[1][0] + 3, cap[1][1]), (cap[2][0], cap[2][1] + 1.7), (cap[3][0] - 3, cap[3][1])], closed=True),
                 role="cutout", name="shade"),
            Part(poly(cap, closed=True, r=0.5), name="cap", fill=True, closed=True, join=("bowl", "tassel")),
            Part(Path().M(tx, ta).V(tb).s(), name="tassel", join=("cap",))]


@glyph("ShoppingCart", "a shopping cart")
def cart(n):
    pts, wh = S(n, ([(1.5, 2.5), (3.5, 2.5), (5.5, 10.5), (12.5, 10.5), (14.5, 4.5), (4.0, 4.5)], ((6, 13, 1), (12, 13, 1))),
                ([(1.5, 2.5), (3.7, 2.5), (6.5, 13.5), (15.5, 13.5), (18.5, 5.5), (4.5, 5.5)], ((7.5, 16.5, 1.5), (14.5, 16.5, 1.5))))
    return [Part(poly(pts[1:], closed=True, r={0: 0, 1: 0.5, 2: 0.5, 3: 0.5}), name="basket", only="filled", fill=True, closed=True),
            Part(poly(pts, r={1: 0.5, 2: 0.5, 3: 0.5, 4: 0.5}), name="cart")] + \
        [Part(circle(*w) if n == 20 else rrect(w[0] - 1, w[1] - 1, w[0] + 1, w[1] + 1, 0), role="solid", name=f"w{w[0]:g}") for w in wh]


@glyph("Megaphone", "an announcement (a megaphone)", styles=RFA)
def megaphone(n):
    horn, h = S(n, ([(1.5, 6.5), (14.5, 1.5), (14.5, 12.5), (1.5, 9.5)], ((4.5, 10.19), (4.5, 14.5), (9.5, 14.5), (9.5, 11.35))),
                ([(1.5, 8.5), (18.5, 1.5), (18.5, 15.5), (1.5, 11.5)], ((5.5, 12.44), (5.5, 17.5), (11.5, 17.5), (11.5, 13.85))))
    # the horn is drawn over the grip, whose ends lie on the horn's lower edge, so its stroke runs on unbroken
    return [Part(poly(list(h), r=0.5), name="grip", join=("horn",)),
            Part(poly(horn, closed=True, r=0.5), name="horn", fill=True, closed=True, acc=True, join=("grip",))]


@glyph("LightningBolt", "power, quick (a lightning bolt)")
def bolt(n):
    pts = S(n, [(9.8, 0.7), (3.0, 9.5), (7.5, 9.5), (6.2, 15.3), (13.0, 6.5), (8.5, 6.5)], [(12.0, 0.7), (3.8, 11.5), (9.5, 11.5), (8.0, 19.3), (16.2, 8.5), (10.5, 8.5)])
    return [Part(poly(pts, closed=True, r=0.3), name="bolt", fill=True, closed=True)]


@glyph("Ethernet", "a wired network (a network socket)")
def ethernet(n):
    j = S(n, [(4.5, 11.5), (4.5, 6.5), (6.5, 6.5), (6.5, 4.5), (9.5, 4.5), (9.5, 6.5), (11.5, 6.5), (11.5, 11.5)],
          [(5.5, 14.5), (5.5, 8.5), (7.5, 8.5), (7.5, 5.5), (12.5, 5.5), (12.5, 8.5), (14.5, 8.5), (14.5, 14.5)])
    return [Part(box(n), name="plate", fill=True, closed=True), Part(poly(j, closed=True), name="jack", inner=True, closed=True, knock_solid=True)]


@glyph("Audio", "audio (a single note)")
def audio(n):
    (cx, cy, r), top, flag = S(n, ((5, 12, 2.5), 1.5, (7.5, 1.5, 3.6, 12.5, 4.4, 12.5, 7.5)), ((7, 15, 3.5), 1.5, (10.5, 1.5, 4.4, 16.5, 5.4, 16.5, 9.5)))
    x = cx + r
    return [Part(circle(cx, cy, r), name="note", fill=True, closed=True, join=("stem",)),
            Part(Path().M(x, cy).V(top).C(x, flag[2], flag[3], flag[4], flag[5], flag[6]).s(), name="stem", join=("note",)),
            Part(rrect(x - 0.5, 1, x + 0.5, 2, 0), role="solid", name="top", join=("stem",))]


# ---- actions
@glyph("Blocked", "blocked, not allowed", styles=RF)
def blocked(n):
    c, a = n / 2, S(n, 3.5, 4.5)
    k = a + 1.5
    return [Part(circle(c, c, c - 1.5), name="ring", fill=True, closed=True, join=("bar",)),
            Part(Path().M(a, a).L(n - a, n - a).s(), name="bar", inner=True, join=("ring",), knock_d=Path().M(k - 0.5, k - 0.5).L(n - k + 0.5, n - k + 0.5).s())]


@glyph("ReturnKey", "the Enter key", styles=RA)
def return_key(n):
    y0, y, k, e = S(n, (3.5, 9.5, 3, 14.5), (4.5, 11.5, 4, 18.5))
    return [Part(poly([(e, y0), (e, y), (1.5, y)], r=0.5), name="shaft", join=("head",)),
            line("head", (1.5 + k, y - k), (1.5, y), (1.5 + k, y + k), acc=True, join=("shaft",))]


@glyph("Dialpad", "a dial pad", styles=R)
def dialpad(n):
    xs, ys, r = S(n, ((4, 8, 12), (2, 6, 10), 1), ((4.5, 9.5, 14.5), (2.5, 7.5, 12.5), 1.5))
    last = S(n, 14, 17.5)
    dot = lambda x, y: rrect(x - r, y - r, x + r, y + r, 0)     # a circle this small is mostly grey pixels
    return [Part(dot(x, y), role="solid", name=f"d{x:g}{y:g}") for y in ys for x in xs] + [Part(dot(xs[1], last), role="solid", name="zero")]


@glyph("MultiSelect", "choose several items (a list with ticks)", styles=RA)
def multi_select(n):
    ys, pts, (a, b) = S(n, ((3.5, 8.5, 13.5), [(0, 0), (1, 1), (4, -2)], (8.5, 14.5)), ((3.5, 9.5, 15.5), [(0, 0), (2, 2), (6, -2)], (10.5, 18.5)))
    out = []
    for i, y in enumerate(ys):
        out += [line(f"t{i}", *[(1.5 + x, y + d) for x, d in pts], acc=True), Part(Path().M(a, y).H(b).s(), name=f"l{i}")]
    return out


@glyph("Contrast", "contrast", styles=R)
def contrast(n):
    c = n / 2
    r = c - 1.5
    half = Path().M(c, 1.5).A(r, c, n - 1.5, sweep=1).Z().s()
    return [Part(circle(c, c, r), name="ring", closed=True, fill=False, join=("half",)), Part(half, role="solid", name="half", join=("ring",))]


@glyph("Crop", "crop a picture", styles=R)
def crop(n):
    a, b, e = S(n, (4.5, 11.5, 14.5), (5.5, 14.5, 18.5))
    return [line("l1", (a, 1.5), (a, b), (e, b), join=("l2",)), line("l2", (1.5, a), (b, a), (b, e), acc=True, join=("l1",))]


@glyph("Rotate", "turn a picture to the right", styles=RFA)
def rotate(n):
    sq, (x0, y, xc, x, ym), k = S(n, ((1.5, 7.5, 8.5, 14.5), (5.5, 1.5, 9.5, 12.5, 9.5), 2), ((1.5, 9.5, 10.5, 18.5), (7.5, 1.5, 12.5, 15.5, 11.5), 3))
    r = x - xc
    return [Part(rrect(*sq, 0.5), name="pic", fill=True, closed=True),
            Part(Path().M(x0, y).H(xc).A(r, x, y + r).V(ym).s(), name="turn", acc=True, join=("head",)),
            line("head", (x - k, ym - k), (x, ym), (x + k, ym - k), acc=True, join=("turn",))]


@glyph("Move", "move in any direction. Its arms meet on one pixel row and column, so it follows the above-left centring rule", styles=R)
def move(n):
    m, a, b, k = mid(n), 1.5, n - 2.5, 2
    return [Part(Path().M(m, a).V(b).s(), name="v", join=("hz", "h1", "h2", "h3", "h4")), Part(Path().M(a, m).H(b).s(), name="hz", join=("v", "h1", "h2", "h3", "h4")),
            line("h1", (m - k, a + k), (m, a), (m + k, a + k)), line("h2", (m - k, b - k), (m, b), (m + k, b - k)),
            line("h3", (a + k, m - k), (a, m), (a + k, m + k)), line("h4", (b - k, m - k), (b, m), (b - k, m + k))]


@glyph("Location", "my location (a sight). It is built on one pixel row and column, so it follows the above-left centring rule", styles=RFA)
def location(n):
    c, r, a, t, dr = S(n, (7.5, 4, 1.5, 3.5, 1.5), (9.5, 6, 1.5, 3.5, 2.5))
    b, u = 2 * c - a, 2 * c - t
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True, join=("t", "b", "l", "r")),
            Part(circle(c, c, dr), role="solid", name="dot", inner=True, acc=True),
            Part(Path().M(c, a).V(t).s(), name="t", join=("ring",)), Part(Path().M(c, u).V(b).s(), name="b", join=("ring",)),
            Part(Path().M(a, c).H(t).s(), name="l", join=("ring",)), Part(Path().M(u, c).H(b).s(), name="r", join=("ring",))]


@glyph("Switch", "swap two things", styles=RA)
def switch(n):
    e, y1, y2, k = S(n, (14.5, 4.5, 11.5, 2), (18.5, 5.5, 14.5, 3))
    return [Part(Path().M(1.5, y1).H(e).s(), name="s1", join=("h1",)), line("h1", (e - k, y1 - k), (e, y1), (e - k, y1 + k), acc=True, join=("s1",)),
            Part(Path().M(e, y2).H(1.5).s(), name="s2", join=("h2",)), line("h2", (1.5 + k, y2 - k), (1.5, y2), (1.5 + k, y2 + k), join=("s2",))]


@glyph("Go", "go (an arrow in a circle). The arrow lies on one pixel row, so it follows the above-left centring rule", styles=RFA)
def go(n):
    m, a, b, k = S(n, (7.5, 4.5, 10.5, 3), (9.5, 5.5, 13.5, 4))
    return [Part(circle(m, m, m - 1.5), name="ring", fill=True, closed=True),
            Part(Path().M(a, m).H(b).s(), name="shaft", inner=True, acc=True, join=("head",)),
            line("head", (b - k, m - k), (b, m), (b - k, m + k), inner=True, acc=True, join=("shaft",))]


@glyph("Scan", "scan. The scan line lies on one pixel row", styles=RA)
def scan(n):
    m = mid(n)
    return corners(n, False) + [Part(Path().M(1.5, m).H(n - 1.5).s(), name="ray", acc=True)]


@glyph("Stopwatch", "a stopwatch. Its button and hand share one pixel column, so it follows the above-left centring rule", styles=RFA)
def stopwatch(n):
    c, cy, r, (bx0, bx1), hand = S(n, (7.5, 9.0, 5.0 + 0.0, (5.5, 9.5), 6.5), (9.5, 11.0, 7.0, (7.5, 11.5), 7.5))
    cy = S(n, 8.5, 10.5)
    r = S(n, 5, 7)
    return [Part(circle(c, cy, r), name="ring", fill=True, closed=True, join=("stem",)),
            Part(Path().M(bx0, 1.5).H(bx1).s(), name="button", acc=True, join=("stem",)),
            Part(Path().M(c, 2.5).V(cy - r).s(), name="stem", join=("ring", "button")),
            Part(Path().M(c, cy - S(n, 3, 4)).V(cy).s(), name="hand", inner=True)]


@glyph("Code", "code", styles=RA)
def code(n):
    k, m, e, sl = S(n, (3, 7.5, 14.5, ((9.5, 2.5), (6.5, 12.5))), (4, 9.5, 18.5, ((11.5, 2.5), (7.5, 16.5))))
    return [line("lt", (1.5 + k, m - k), (1.5, m), (1.5 + k, m + k)), line("gt", (e - k, m - k), (e, m), (e - k, m + k)), line("slash", *sl, acc=True)]


@glyph("RepeatOne", "repeat this one", styles=RA)
def repeat_one(n):
    one = S(n, [(7.5, 7.5), (8.5, 6.5), (8.5, 9.5)], [(9.5, 8.5), (10.5, 7.5), (10.5, 12.5)])
    arrows = repeat_all(n)
    for p in arrows:
        p.acc = False                   # the accent names what differs from repeat all: the 1
    return arrows + [line("one", *one, acc=True, join=("tip",)), px(*one[1], acc=True, name="tip")]


# ---- calculator keys: one family on the pixel row and column just above and left of the centre
CALC = " (a calculator key). The family is built on one pixel row and column, so it follows the above-left centring rule"
glyph("CalculatorAddition", "add" + CALC, styles=R)(lambda n: add(n))
glyph("CalculatorSubtract", "subtract" + CALC, styles=R)(lambda n: [Part(Path().M(1.5, mid(n)).H(n - 2.5).s(), name="bar")])
glyph("CalculatorMultiply", "multiply" + CALC + ". Its diagonals look longer than straight strokes, so it is a little smaller than the plus", small=True, styles=R)(
    lambda n: [line("d1", (2.5, 2.5), (n - 3.5, n - 3.5), join=("d2",)), line("d2", (n - 3.5, 2.5), (2.5, n - 3.5), join=("d1",))])


def calc_divide(n):
    m, r, d = mid(n), 1.5, S(n, 4, 5)
    return [Part(Path().M(1.5, m).H(n - 2.5).s(), name="bar"), Part(circle(m, m - d, r), role="solid", name="top"), Part(circle(m, m + d, r), role="solid", name="low")]


glyph("CalculatorDivide", "divide" + CALC, styles=R)(calc_divide)
glyph("CalculatorEqualTo", "equals" + CALC, styles=R)(
    lambda n: [Part(Path().M(1.5, mid(n) + s * S(n, 2, 3)).H(n - 2.5).s(), name=f"b{s}") for s in (-1, 1)])


@glyph("CalculatorPercentage", "percent" + CALC, styles=R)
def percent(n):
    e, r = n - 2.5, S(n, 2, 3)
    return [line("slash", (1.5, e), (e, 1.5)), Part(circle(1.5 + r, 1.5 + r, r), name="o1", closed=True), Part(circle(e - r, e - r, r), name="o2", closed=True)]


@glyph("CalculatorNegate", "change the sign" + CALC, styles=R)
def negate(n):
    m, y0, y1, w, yb = S(n, (7.5, 1.5, 9.5, 4, 13.5), (9.5, 1.5, 13.5, 6, 17.5))
    my = (y0 + y1) / 2
    return [Part(Path().M(m, y0).V(y1).s(), name="v", join=("h",)), Part(Path().M(m - w, my).H(m + w).s(), name="h", join=("v",)), Part(Path().M(m - w, yb).H(m + w).s(), name="low")]


@glyph("CalculatorSquareroot", "square root (a calculator key)", styles=R)
def sqroot(n):
    return [line("root", *S(n, [(1.5, 8.5), (3.5, 8.5), (6.5, 13.8), (9.5, 2.5), (14.5, 2.5)], [(1.5, 10.5), (4.5, 10.5), (8.5, 17.2), (12.5, 3.5), (18.5, 3.5)]))]


for _name, _meaning in (("BackSpaceQWERTY", "the Backspace key"), ("BackSpaceQWERTYSm", "the Backspace key on a small keyboard"),
                        ("BackSpaceQWERTYMd", "the Backspace key on a medium keyboard"), ("BackSpaceQWERTYLg", "the Backspace key on a large keyboard")):
    glyph(_name, _meaning, styles=("regular",), approved="the operator, 2026-12-22, the CalculatorBackspace drawing")(calculator_backspace)

for _name in """AllApps Bookmarks BulletedList ChromeBack ClearSelection ClosePane DockRight DockLeft Go Help List MailForward MailReply MailReplyAll
             OpenPane OpenWith Send SendFill MultiSelect Edit ActionCenter Calendar Reply Back Forward Unknown Page""".split():
    mirrored(f"{_name}Mirrored", _name)


# ==== Phase B, batch 2 (2026-12-22): the batteries
def _batteries():
    for head, what, up in (("", "battery", False), ("Mob", "a phone's battery", False), ("Vertical", "battery, standing", True)):
        for k in range(11):
            level = f"level {k} of 10" + {0: ", empty", 10: ", full"}.get(k, "")
            for tail, state, sign in (("", "", None), ("Charging", ", charging", "bolt"), ("Saver", ", saving power", "leaf")):
                name = f"{head}Battery{tail}{k}"
                if name in GLYPHS or (up and tail == "Saver"):
                    continue
                how = {"bolt": "", "leaf": "; the charge is cut back around the leaf"}.get(sign, "")
                battery_glyph(name, f"{what}{state} ({level}){how}", k, sign, up)
        battery_glyph(f"{head}BatteryUnknown", f"{what}, charge not known", 0, "ask", up)
        if not up:
            battery_glyph(f"{head}BatteryUnknownCharging", f"{what}, charging, charge not known", 0, "ask-bolt")


_batteries()
battery_glyph("BatterySaver", "battery saver (a battery with a leaf)", 0, "leaf")

# ==== Phase B, batch 3 (2026-12-22): signal, Wi-Fi, networks and status shapes
def badge(n, kind, at="br"):
    """A small mark for a corner of a symbol. cut_back keeps the symbol 1 px clear of it."""
    e, m = S(n, 4, 5), S(n, 5, 7) + {"clock": 2, "lock": S(n, 1, 0), "sync": S(n, 4, 2), "search": S(n, 2, 0)}.get(kind, 0)
    x0, y0 = {"br": (n - 1 - m, n - 1 - m), "tl": (1, 1), "bl": (1, n - 1 - m)}[at]
    x1, y1 = x0 + m, y0 + m
    a, b = (x1 - 0.5 - e, y1 - 0.5 - e), (x1 - 0.5, y1 - 0.5)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def line_(d, name, *join):
        return Part(d if isinstance(d, str) else d.s(), name=name, acc=True, join=join)

    def solid_(d, name, *join):
        return Part(d, role="solid", name=name, acc=True, join=join)
    if kind == "x":
        return [line_(Path().M(*a).L(*b).M(b[0], a[1]).L(a[0], b[1]), "x")]
    if kind == "bang":
        return [line_(Path().M(cx, y0 + 0.5).V(y1 - 2.5), "bang", "point"), solid_(rrect(cx - 0.5, y1 - 1, cx + 0.5, y1, 0), "point", "bang")]
    if kind == "check":
        k = S(n, 1, 2)
        return [line_(poly([(x0 + 0.5, y1 - 0.5 - k), (x0 + 0.5 + k, y1 - 0.5), (x1 - 0.5, y1 - 0.5 - (m - 1 - k))]), "check")]
    if kind == "plus":
        return [line_(Path().M(cx, y0 + 0.5).V(y1 - 0.5).M(x0 + 0.5, cy).H(x1 - 0.5), "plus")]
    if kind == "minus":
        return [line_(Path().M(x0 + 0.5, cy).H(x1 - 0.5), "h")]
    if kind == "asterisk":
        k = S(n, 2, 3)
        return [line_(Path().M(cx, y0 + 0.5).V(y1 - 0.5).M(cx - k, cy - k).L(cx + k, cy + k).M(cx + k, cy - k).L(cx - k, cy + k), "asterisk")]
    if kind == "shield":
        return [solid_(Path().M(x0, y0).H(x1).V(cy).C(x1, cy + m * 0.28, cx + m * 0.2, y1 - m * 0.08, cx, y1).C(cx - m * 0.2, y1 - m * 0.08, x0, cy + m * 0.28, x0, cy).Z().s(), "shield")]
    if kind == "roam":
        if n == 16:                                     # one row more, so the opening of the R is 2 px high
            y0, y1 = (y0, y1 + 1) if at == "tl" else (y0 - 1, y1)
        x, xr = S(n, (cx - 1, cx + 2), (cx - 2, cx + 2))
        t, f = y0 + 0.5, y1 - 0.5
        dots_ = [(x, f), (xr, f)]
        return [line_(poly([(x, f), (x, t), (xr, t), (xr, t + 3), (x + 0.4, t + 3)], r={2: 1.0, 3: 1.0}), "r", "leg", "ends"),
                line_(poly([(xr - (f - t - 3), t + 3), (xr, f)]), "leg", "r", "ends"), solid_("".join(rrect(a - 0.5, b - 0.5, a + 0.5, b + 0.5, 0) for a, b in dots_), "ends", "r", "leg")]
    if kind in ("up", "down", "left", "right"):
        k, ends = S(n, 2, 3), ((x0 + 0.5, cy), (x1 - 0.5, cy)) if kind in ("left", "right") else ((cx, y0 + 0.5), (cx, y1 - 0.5))
        (ax, ay), (bx, by) = ends if kind in ("right", "down") else ends[::-1]
        s = 1 if kind in ("right", "down") else -1
        head = [(bx - s * k, by - k), (bx, by), (bx - s * k, by + k)] if ay == by else [(bx - k, by - s * k), (bx, by), (bx + k, by - s * k)]
        return [line_(poly([(ax, ay), (bx, by)]), "shaft", "tiphead"), line_(poly(head), "tiphead", "shaft")]
    if kind == "search":
        q = 2
        c = x0 + 0.5 + q, y0 + 0.5 + q
        g = q * math.sqrt(0.5)
        return [Part(circle(*c, q), name="lens", closed=True, join=("grip",), acc=True), line_(poly([(c[0] + g, c[1] + g), b]), "grip", "lens")]
    if kind == "lock":
        w = S(n, 1.5, 2)                                # the opening of the bow is at least 2 px each way
        top = y0 + 0.5 + w
        return [solid_(rrect(x0, y0 + 3, x1, y1, 0.5), "case", "bow"), line_(Path().M(cx - w, y0 + 3.5).V(top).A(w, cx + w, top).V(y0 + 3.5), "bow", "case")]
    if kind == "clock":
        k = S(n, 1, 2)
        return [Part(circle(cx, cy, m / 2 - 0.5), name="face", closed=True, acc=True, join=("hands",)), line_(Path().M(cx, cy - k).V(cy).H(cx + k), "hands", "face")]
    if kind == "sync":                                  # one arrow up and one down, each with its whole head; they stand 1 px apart
        k, y0 = 2, n - 1 - S(n, 7, 8)
        l, h, a, b = x0 + 0.5 + k, x1 - 0.5 - k, y0 + 0.5, y1 - 0.5
        return [line_(Path().M(l, b).V(a), "upshaft", "h1"), line_(poly([(l - k, a + k), (l, a), (l + k, a + k)]), "h1", "upshaft"),
                line_(Path().M(h, a).V(b), "downshaft", "h2"), line_(poly([(h - k, b - k), (h, b), (h + k, b - k)]), "h2", "downshaft")]
    if kind == "net":                                   # a small network tree
        return [line_(Path().M(cx, y0 + 0.5).V(cy).M(x0 + 0.5, y1 - 0.5).V(cy).H(x1 - 0.5).V(y1 - 0.5), "tree")]
    if kind == "disc":
        return [solid_(circle(cx, cy, m / 2), "disc")]
    if kind == "z":
        return [line_(poly([(x0 + 0.5, y0 + 0.5), (x1 - 0.5, y0 + 0.5), (x0 + 0.5, y1 - 0.5), (x1 - 0.5, y1 - 0.5)]), "z", "c0", "c1")] + [
            solid_(rrect(x, y, x + 1, y + 1, 0), f"c{i}", "z") for i, (x, y) in enumerate(((x1 - 1, y0), (x0, y1 - 1)))]
    raise ValueError(kind)


def nodes(n):
    """A small network for the lower right corner: three solid nodes and the lines that join them."""
    x, y = S(n, (8, 8), (10, 10))
    a, b, c, bus = S(n, ((x + 2, y, x + 5, y + 2), (x, y + 5, x + 3, y + 7), (x + 4, y + 5, x + 7, y + 7), y + 3.5), ((x + 3, y, x + 6, y + 3), (x, y + 6, x + 3, y + 9), (x + 6, y + 6, x + 9, y + 9), y + 4.5))
    mid_ = lambda q: (q[0] + q[2]) / 2
    return [Part(rrect(*q, 0), role="solid", name=f"node{i}", acc=True, join=("wire",)) for i, q in enumerate((a, b, c))] + [
        Part(Path().M(mid_(a), a[3]).V(bus).M(mid_(b), b[1]).V(bus).H(mid_(c)).V(c[1]).s(), name="wire", acc=True, join=("node0", "node1", "node2"))]


def raw(name, n, acc=False):
    """The parts of another symbol, before they are finished, as the ground for a variant. acc keeps its accent."""
    parts = [copy_part(p) for p in (book if name == "Dictionary" else GLYPHS[name]["raw"])(n)]
    for p in parts:
        p.acc = p.acc and acc
    return parts


def moved(parts, dx, dy=0):
    """The same parts, dx and dy further along, with what each cuts out in Filled."""
    def shifted(d):
        out = []
        for c, a in _cmds(d):
            a = list(a)
            if c == "H":
                a[0] += dx
            elif c == "V":
                a[0] += dy
            elif c == "A":
                a[5], a[6] = a[5] + dx, a[6] + dy
            else:
                a = [v + (dy if i % 2 else dx) for i, v in enumerate(a)]
            out.append(c + " ".join(fmt(v) for v in a))
        return "".join(out)
    for p in parts:
        p.d = shifted(p.d)
        if p.knock_d:
            p.knock_d = shifted(p.knock_d)
    return parts


def marked_base(b, k, n):
    """The ground for a mark at the lower right: the symbol, with its own details where the mark leaves them room."""
    parts = raw(b, n)
    if b == "Camera":                                                   # the lens stands to the left, whole
        return [p for p in parts if p.name != "lens"] + [Part(circle(*S(n, (5, 8, 1.5), (7, 10, 2.5))), inner=True, name="lens", closed=True)]
    if b == "HardDrive":
        # higher, so that the edge of its front runs whole above the mark
        return moved(parts[:2] + [Part(rrect(*S(n, (4, 9, 6, 11), (4, 12, 6, 14)), 0), role="solid", inner=True, name="led")], 0, S(n, -1, -2))
    if b == "Calendar":
        return parts[:2] + moved(parts[2:], 0, -1)
    if b == "Microphone":
        return moved(parts, -1)
    if b == "Picture" and n == 16:
        [p for p in parts if p.name == "sun"][0].d = circle(11, 6, 1.5)      # clear of the frame above and of the mark below
    if b == "Ringer" and n == 20:                                       # 1 px of brim on each side, as at 16
        [p for p in parts if p.name == "base"][0].d = Path().M(2.5, 15.5).H(17.5).s()
    return parts


def marked(b, k, n):
    """A symbol with a mark at the lower right."""
    mark = moved(badge(n, k), 1) if b == "Ringer" and n == 20 else badge(n, k)
    parts = cut_back(marked_base(b, k, n), mark, scrap={"Sync": 2.0, "Cloud": 1.0}.get(b, 3.0) if n == 16 else 3.0)
    if b == "Microphone":                                               # the foot stays centred under the stand
        foot, stand = (next(p for p in parts if p.name == name) for name in ("base", "stand"))
        if "L" in foot.d:                                               # it was cut
            x, y = float(stand.d[1:].split()[0]), float(stand.d.split("V")[1])
            reach = math.floor(float(foot.d.split("L")[1].split()[0]) - x + 0.01)
            foot.d = Path().M(x - reach, y).H(x + reach).s()
    return parts


def struck(parts, n, one_side=False):
    """A symbol struck through by a line from corner to corner. one_side: a solid keeps only what stands above the line, where
    the rest of it would be a crumb."""
    for p in parts:
        if p.name == "bar" and p.inner and n == 16:
            p.d = Path().M(7.5, 12.5).H(8.5).s()                # as long as the line leaves room for on both sides of the middle
    parts = cut_back(parts, [Part(Path().M(1.5, 1.5).L(n - 1.5, n - 1.5).s(), name="slash", acc=True)], scrap=1.0)
    if one_side:
        at = next(i for i, p in enumerate(parts) if p.name == "ground")
        parts.insert(at, Part(poly([(0, 0), (n, n), (0, n)], closed=True), role="solid", hole=True, name="lower", only="filled"))
    return parts


def bars(n, level, total=5, acc=True):
    """Signal bars. An empty bar keeps a 1 px stub on the ground, so every level shows how many there could be."""
    if total == 5:
        w, step, hs = S(n, (2, 3, (3, 6, 8, 11, 14)), (2, 4, (4, 7, 11, 14, 18)))
    else:
        w, step, hs = S(n, (2, 4, (4, 7, 11, 14)), (3, 5, (4, 9, 13, 18)))
    return [Part(rrect(1 + i * step, n - 1 - (h if i < level else 1), 1 + i * step + w, n - 1, 0), role="solid", acc=acc and i < level, name=f"bar{i}")
            for i, h in enumerate(hs)]


for _k in range(1, 6):
    _m = f"signal strength, {_k} of 5 bars; an empty bar keeps a short stub"
    glyph(f"SignalBars{_k}", _m, styles=R, offcentre=True)(lambda n, k=_k: bars(n, k))
    glyph(f"MobSignal{_k}", "a phone's " + _m, styles=R, offcentre=True)(lambda n, k=_k: bars(n, k))
for _k, _name in enumerate(("ZeroBars", "OneBar", "TwoBars", "ThreeBars", "FourBars")):
    glyph(_name, f"signal strength, {_k} of 4 bars; an empty bar keeps a short stub", styles=R, offcentre=True, small=not _k)(lambda n, k=_k: bars(n, k, 4))
for _k in range(1, 4):
    glyph(f"SignalBarsAni{_k}", f"looking for a signal, step {_k} of 3: one bar at a time", styles=R, offcentre=True)(
        lambda n, k=_k: [b for i, b in enumerate(bars(n, 5)) if i == k + 1] + [b for i, b in enumerate(bars(n, 0)) if i != k + 1])
glyph("VolumeBars", "a level meter (four equal steps up)", styles=R, offcentre=True)(lambda n: bars(n, 4, 4))
glyph("SignalNotConnected", "no signal (empty bars with a cross)", styles=RA, offcentre=True)(lambda n: cut_back(bars(n, 0), badge(n, "x", "tl")))
glyph("SignalError", "a fault with the signal (bars with an exclamation mark)", styles=RA, offcentre=True)(lambda n: cut_back(bars(n, 5, acc=False), badge(n, "bang", "tl")))
glyph("SignalRoaming", "roaming (bars with an R)", styles=RA, offcentre=True)(lambda n: cut_back(bars(n, 5, acc=False), badge(n, "roam", "tl")))
for _k in range(2, 6):
    glyph(f"SignalBarsVPN{_k}", f"signal strength, {_k} of 5 bars, over a VPN (a small solid shield)", styles=RA, offcentre=True)(
        lambda n, k=_k: cut_back(bars(n, k, acc=False), badge(n, "shield", "tl")))


def waves(n, level):
    """Wi-Fi at a level of 0 to 4, in register with the full Wi-Fi symbol: the point, then three waves. Level 0 is a dash."""
    parts = wifi(n)
    y = S(n, 13, 17)
    out = [parts[3]] + parts[:max(level - 1, 0)] if level else [Part(rrect(n / 2 - 1, y, n / 2 + 1, y + 1, 0), role="solid", name="dot")]
    for p in out:
        p.acc = False
    return out


for _k in range(1, 5):
    _m = f"Wi-Fi strength, {_k} of 4, drawn to lie on a dimmed full Wi-Fi symbol, so only the waves that are reached are here"
    if _k < 4:
        glyph(f"Wifi{_k}", _m, styles=R, offcentre=True, small=_k < 4)(lambda n, k=_k: waves(n, k))
        glyph(f"WifiAni{_k}", f"looking for Wi-Fi, step {_k}: the waves grow outwards", styles=R, offcentre=True, small=True)(lambda n, k=_k: waves(n, k)) if _k < 3 else None
    glyph(f"MobWifi{_k}", "a phone's " + _m, styles=R, offcentre=True, small=_k < 4)(lambda n, k=_k: waves(n, k))
for _k in range(5):
    glyph(f"WifiError{_k}", f"Wi-Fi with a fault, strength {_k} of 4 (a cross)", styles=RA, offcentre=True, small=True)(lambda n, k=_k: marked_wifi(n, k, small_x(n)))
    glyph(f"WifiWarning{_k}", f"Wi-Fi without internet, strength {_k} of 4 (an exclamation mark)", styles=RA, offcentre=True, small=True)(lambda n, k=_k: marked_wifi(n, k, badge(n, "bang", "tl")))
    if _k:
        glyph(f"MobWifiWarning{_k}", f"a phone's Wi-Fi without internet, strength {_k} of 4 (an exclamation mark)", styles=RA, offcentre=True, small=True)(lambda n, k=_k: marked_wifi(n, k, badge(n, "bang", "tl")))
    if _k > 1:
        glyph(f"WifiVPN{_k + 1}", f"Wi-Fi over a VPN, strength {_k} of 4 (a small solid shield)", styles=RA, offcentre=True, small=True)(lambda n, k=_k: marked_wifi(n, k, badge(n, "shield", "tl")))
glyph("WifiAttentionOverlay", "the exclamation mark laid over a Wi-Fi symbol", styles=RA, offcentre=True, small=True)(lambda n: badge(n, "bang", "tl"))
glyph("VPNOverlay", "the small solid shield of WifiVPN3 to WifiVPN5 by itself, laid over a network symbol that runs over a VPN", styles=RA, offcentre=True, small=True)(lambda n: badge(n, "shield", "tl"))
glyph("VPNRoamingOverly", "the small R laid over a network symbol that is roaming over a VPN", styles=RA, offcentre=True, small=True)(lambda n: badge(n, "roam", "tl"))


def small_x(n):
    """The cross at the upper left of a Wi-Fi symbol: a pixel smaller than the badge, so the second wave stays whole."""
    a, b = 1.5, S(n, 4.5, 5.5)
    return [Part(Path().M(a, a).L(b, b).M(b, a).L(a, b).s(), name="x", acc=True)]


def marked_waves(n, level):
    """The ground for a fault or warning mark, which sits at the upper left, clear of the low waves. The two lowest levels keep
    a wave, so they still read as Wi-Fi: level 0 has a dash in place of the point, level 1 the point under a wave that has just started."""
    c, q = S(n, ((8, 12.5), 3), ((10, 17), 3.5))
    if level == 0:
        y = S(n, 13, 17)
        return [Part(rrect(n / 2 - 1, y, n / 2 + 1, y + 1, 0), role="solid", name="dash")] + waves(n, 2)[1:]
    return waves(n, level) + ([Part(arc(*c, q, 232, 308), name="start")] if level == 1 else [])


def marked_wifi(n, level, mark):
    """Wi-Fi with a mark at the upper left. The waves stand on the lowest row. The low levels leave the top empty: there the
    mark stands in the middle, over the wave, so the two read as one symbol."""
    if level < 3:
        c = n / 2
        if mark[0].name == "bang":
            a, b = S(n, (5, 6), (7, 8))
            mark = [Part(rrect(c - 1, 1, c + 1, a, 0), role="solid", name="bang", acc=True, join=("point",)), Part(rrect(c - 1, b, c + 1, b + 2, 0), role="solid", name="point", acc=True, join=("bang",))]
        elif mark[0].name == "x":
            k = S(n, 2.5, 3.5)
            mark = [Part(Path().M(c - k, 1.5).L(c + k, 1.5 + 2 * k).M(c + k, 1.5).L(c - k, 1.5 + 2 * k).s(), name="x", acc=True)]
        else:
            mark = [Part(Path().M(c - S(n, 3, 4), 1).H(c + S(n, 3, 4)).V(S(n, 4, 5)).C(c + S(n, 3, 4), S(n, 5.5, 7.5), c + 1, S(n, 6.5, 8.5), c, S(n, 7, 9)).C(c - 1, S(n, 6.5, 8.5), c - S(n, 3, 4), S(n, 5.5, 7.5), c - S(n, 3, 4), S(n, 4, 5)).Z().s(), role="solid", name="shield", acc=True)]
    return cut_back(moved(marked_waves(n, level), 0, 1), mark, scrap=2.0)


def hotspot(n, cx=None, cy=None, rs=None):
    cx, cy = cx or n / 2, cy or n / 2
    rs = rs or S(n, (3.5, 6.5), (4.5, 8.5))
    out = [Part(circle(cx, cy, S(n, 1, 1)), role="solid", name="dot", acc=True)]
    for i, r in enumerate(rs):
        out += [Part(arc(cx, cy, r, 315, 45), name=f"r{i}"), Part(arc(cx, cy, r, 135, 225), name=f"l{i}")]
    return out


glyph("WifiHotspot", "a Wi-Fi hotspot (a point sending both ways)", styles=RA)(lambda n: hotspot(n))


@glyph("MobWifiHotspot", "a phone that shares its connection (a phone sending waves)", styles=RA)
def phone_hotspot(n):
    b, cx, rs = S(n, ((1.5, 1.5, 8.5, 14.5), 9, (2.5, 5.5)), ((1.5, 1.5, 10.5, 18.5), 10.5, (4.0, 8.0)))
    return [Part(rrect(*b, 0.5), name="phone", fill=True, closed=True),
            Part(Path().M(*S(n, (4.5, 12.5), (5.5, 15.5))).H(S(n, 5.5, 6.5)).s(), name="bar", inner=True)] + [
            Part(arc(cx, n / 2, r, *S(n, (325, 35), (315, 45))), name=f"w{i}", acc=True) for i, r in enumerate(rs)]


glyph("EthernetError", "a wired network with a fault (a cross)", styles=RFA)(lambda n: cut_back(ethernet(n), badge(n, "x")))
glyph("EthernetWarning", "a wired network without internet (an exclamation mark)", styles=RFA)(lambda n: cut_back(ethernet(n), badge(n, "bang")))
glyph("EthernetVPN", "a wired network over a VPN (a small solid shield)", styles=RFA)(
    lambda n: cut_back(ethernet(n), badge(n, "shield")))
glyph("NetworkOffline", "no internet (a globe with a cross)", styles=RFA)(lambda n: cut_back(globe(n), badge(n, "x"), curve=S(n, 1.0, 2.0)))
glyph("NetworkConnectedCheckmark", "the internet is reached (a globe with a tick)", styles=RFA)(lambda n: cut_back(globe(n), badge(n, "check")))


@glyph("EthernetAni1", "connecting to a wired network (a socket with moving points)", styles=RA)
def ethernet_ani(n):
    y, xs = S(n, (10, (5, 8, 11)), (12, (6, 10, 14)))
    pts = S(n, [(1.5, 6.5), (4.5, 6.5), (4.5, 3.5), (11.5, 3.5), (11.5, 6.5), (14.5, 6.5), (14.5, 13.5), (1.5, 13.5)],
            [(1.5, 7.5), (5.5, 7.5), (5.5, 3.5), (14.5, 3.5), (14.5, 7.5), (18.5, 7.5), (18.5, 16.5), (1.5, 16.5)])
    return [Part(poly(pts, closed=True, r=0.5), name="socket", closed=True)] + [Part(rrect(x - 1, y - 1, x + 1, y + 1, 0), role="solid", name=f"d{x}", acc=True) for x in xs]


@glyph("NetworkConnected", "connected to a network (three computers on one line)", styles=RFA)
def network_tree(n):
    top, l, r, my, m = S(n, ((5.5, 1.5, 9.5, 5.5), (1.5, 10.5, 5.5, 14.5), (9.5, 10.5, 13.5, 14.5), 8.5, 7.5),
                         ((7.5, 1.5, 11.5, 5.5), (1.5, 14.5, 5.5, 18.5), (13.5, 14.5, 17.5, 18.5), 10.5, 9.5))
    a, b = (l[0] + l[2]) / 2, (r[0] + r[2]) / 2
    return [Part(rrect(*q, 0.5), name=f"n{i}", fill=True, closed=True, join=("line",)) for i, q in enumerate((top, l, r))] + [
            Part(Path().M(a, l[1]).V(my).H(b).V(r[1]).M(m, top[3]).V(my).s(), name="line", acc=True, join=("n0", "n1", "n2"))]


@glyph("NetworkTower", "a mobile network (a mast)", styles=RA)
def tower(n):
    c, cy, rs, foot, y = S(n, (8, 5, (2.5, 5.0), 3.5, 14.5), (10, 6, (3.5, 6.5), 4.5, 18.5))
    out = [Part(circle(c, cy, 1), role="solid", name="dot", acc=True),
           Part(poly([(c - foot, y), (c, cy + 2.5), (c + foot, y)]), name="legs", join=("bar",))]
    t = S(n, 11.5, 14.5)
    k = foot * (t - cy - 2.5) / (y - cy - 2.5)
    out.append(Part(Path().M(c - k, t).H(c + k).s(), name="bar", join=("legs",)))
    for i, r in enumerate(rs):
        a = 40 if i else S(n, 22, 32)                         # the inner waves stop short of the mast
        out += [Part(arc(c, cy, r, 360 - a, a), name=f"r{i}", acc=True), Part(arc(c, cy, r, 180 - a, 180 + a), name=f"l{i}", acc=True)]
    return out


@glyph("WifiEthernet", "Wi-Fi and a wired network together", styles=RA, offcentre=True)
def wifi_ethernet(n):
    x, y, w, h, k, q, slots = S(n, (1, 1, 7, 6, 2, 2, (2, 4)), (1, 1, 9, 7, 3, 3, (2, 4, 6)))
    pts = [(x, y + k), (x + q, y + k), (x + q, y), (x + w - q, y), (x + w - q, y + k), (x + w, y + k), (x + w, y + h)]      # a socket, its contacts cut in from below
    for s in slots[::-1]:
        pts += [(x + s + 1, y + h), (x + s + 1, y + h - 2), (x + s, y + h - 2), (x + s, y + h)]
    return marked_wifi(n, 4, [Part(poly(pts + [(x, y + h)], closed=True), role="solid", name="socket", acc=True)])


@glyph("VPN", "a VPN (a shield with a key line through it)", styles=RFA)
def vpn(n):
    y, b = S(n, (7.5, 10.5), (9.5, 13.5))
    (cx, cy), r = S(n, ((6, 8), 1.5), ((8.5, 9.5), 2))
    return shield(n) + [Part(circle(cx, cy, r), name="bow", closed=True, inner=True, acc=True, join=("key",)),
                        Part(Path().M(cx + r, y).H(b).V(y + S(n, 1, 2)).s(), name="key", inner=True, acc=True, join=("bow",))]


glyph("StatusVPN", "connected over a VPN (a shield with a key)", styles=RFA)(vpn)
glyph("StatusSecured", "the connection is secure (a closed lock)", styles=RFA)(lambda n: lock_parts(n, False))
glyph("StatusUnsecure", "the connection is not secure (an open lock)", styles=RFA)(lambda n: lock_parts(n, True))


# ---- status shapes. A shape and a symbol are separate names, drawn to be laid over each other.
def ink(parts):
    """The symbol of a status glyph as ink, in the place where the disc would have it cut out."""
    for p in parts:
        p.hole = False
        p.join = tuple(q.name for q in parts)
    return parts


def bang2(n, x=None, y0=None, y1=None, hole=True):
    x = x or n / 2
    return [Part(rrect(x - 1, y0, x + 1, y1 - 3, 0.25), role="solid", hole=hole, name="stem"), Part(circle(x, y1 - 1, 1), role="solid", hole=hole, name="dot")]


def triangle(n, k=0):
    """The solid warning triangle; k makes it smaller."""
    x, y0, y1, w = n / 2, 1 + 1.6 * k, n - 1 - k, n / 2 - 1 - k * 1.5
    return Part(poly([(x, y0), (x + w, y1), (x - w, y1)], closed=True, r=0.5), role="solid", name="tri")


STATUS = ". Part of a status mark, laid over or under another; by Brand's rule status marks are solid shapes and their symbols may be 2 px"
OVER = dict(styles=("regular",), small=True, offcentre=True)
glyph("StatusCircle", "the disc of a status mark" + STATUS, styles=R)(lambda n: status(n, lambda n: []))
glyph("StatusCircleInner", "the inner disc of a status mark, 1 px inside the outer one" + STATUS, **OVER)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 2), role="solid", name="disc")])
glyph("StatusCircleRing", "the ring of a status mark" + STATUS, styles=R)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True)])
glyph("StatusTriangle", "the triangle of a status mark" + STATUS, styles=R)(lambda n: [triangle(n)])
glyph("StatusTriangleOuter", "the outer triangle of a warning mark" + STATUS, styles=R)(lambda n: [triangle(n)])
glyph("StatusTriangleInner", "the inner triangle of a warning mark, 1 px inside the outer one" + STATUS, **OVER)(lambda n: [triangle(n, 1)])
glyph("StatusTriangleExclamation", "the exclamation mark that sits in the warning triangle" + STATUS, **OVER)(lambda n: bang2(n, None, *S(n, (6, 13), (7, 17)), hole=False))
glyph("StatusWarning", "the exclamation mark that sits in the status disc" + STATUS, **OVER)(lambda n: ink(s_excl(n)))
glyph("StatusError", "the cross that sits in the status disc" + STATUS, **OVER)(lambda n: ink(s_x(n)))
glyph("StatusCheckmark", "the tick that sits in the status disc" + STATUS, **OVER)(lambda n: ink(s_check(n)))
glyph("StatusInfo", "the letter i that sits in the status disc" + STATUS, **OVER)(lambda n: ink(s_info(n)))
glyph("StatusErrorFull", "an error mark (a disc with a cross)" + STATUS, styles=R)(lambda n: status(n, s_x))


def s_block(n):
    return [Part(rrect(*S(n, (4, 7, 12, 9), (5, 9, 15, 11)), 0.25), role="solid", hole=True, name="bar")]


def s_block2(n):
    a, b = S(n, (5, 11), (6, 14))
    return [Part(poly([(a, b), (b, a)]), w=2, hole=True, name="bar")]


def s_question(n):
    x = n / 2
    r, y, y1, dot = S(n, (2, 6, 9.25, 12), (3, 7.5, 12, 15))
    return [Part(Path().M(x - r, y).A(r, x + r, y).C(x + r, y + r, x, y + r * 0.8, x, y1).s(), w=S(n, 1.5, 2), hole=True, name="ask"),
            Part(circle(x, dot, 1), role="solid", hole=True, name="dot")]


def s_sync(n):
    """Two turning arrows with a stroke of 2 px and solid heads, so that they stay clear at 16 px."""
    (x, y), q, end, (u, v, w) = S(n, ((4, 8), 3, 9, (9, 3, 12)), ((5, 10), 4, 11, (11, 3, 15)))
    top = y - q
    out = []
    for i, f in enumerate((lambda a, b: (a, b), lambda a, b: (n - a, n - b))):
        (a, b), (c, d), (e, g) = f(x, y), f(x + q, top), f(end, top)
        out += [Part(Path().M(a, b).A(q, c, d).L(e, g).s(), w=2, hole=True, name=f"turn{i}"), Part(poly([f(u, top - v), f(w, top), f(u, top + v)], closed=True), role="solid", hole=True, name=f"h{i + 1}")]
    return out


glyph("StatusCircleBlock", "status: not allowed (a disc with a bar)" + STATUS, styles=R)(lambda n: status(n, s_block))
glyph("StatusCircleBlock2", "status: blocked (a disc with a slanting bar)" + STATUS, styles=R)(lambda n: status(n, s_block2))
glyph("StatusCircleQuestionMark", "status: a question (a disc with a question mark)" + STATUS, styles=R)(lambda n: status(n, s_question))
glyph("StatusCircleSync", "status: working on it (a disc with turning arrows)" + STATUS, styles=R)(lambda n: status(n, s_sync))


def left(n, shape, sym):
    """A status mark at the left edge, 12 of 16 or 14 of 20 px, for a row that has text to its right."""
    d = S(n, 12, 14)
    x, y = 1 + d / 2, n / 2
    a = S(n, 2, 3)
    out = []
    if shape == "disc":
        out.append(Part(circle(x, y, d / 2), role="solid", name="shape"))
    elif shape == "tri":
        out.append(Part(poly([(x, y - d / 2), (x + d / 2, y + d / 2 - 1), (x - d / 2, y + d / 2 - 1)], closed=True, r=0.5), role="solid", name="shape"))
    kw = dict(hole=bool(shape))
    if sym == "x":
        out += [Part(poly([(x - a, y - a), (x + a, y + a)]), w=2, name="x1", join=("x2",), **kw), Part(poly([(x + a, y - a), (x - a, y + a)]), w=2, name="x2", join=("x1",), **kw)]
    elif sym == "check":
        out.append(Part(poly(S(n, [(x - 3, y), (x - 1, y + 2), (x + 3, y - 2)], [(x - 4, y), (x - 1, y + 3), (x + 4, y - 2)])), w=2, name="check", **kw))
    elif sym:
        up = sym == "bang"
        lo, hi = y - S(n, 4, 5), y + S(n, 4, 5)
        stem, dot = ((lo, hi - 3), hi - 1) if up else ((lo + 3, hi), lo + 1)
        out += [Part(rrect(x - 1, stem[0], x + 1, stem[1], 0.25), role="solid", name="stem", **kw), Part(circle(x, dot, 1), role="solid", name="dot", **kw)]
    return out


for _name, _what, _shape, _sym in (("StatusCircleLeft", "the disc", "disc", None), ("StatusTriangleLeft", "the triangle", "tri", None), ("StatusErrorLeft", "the cross", None, "x"),
                                   ("StatusWarningLeft", "the exclamation mark", None, "bang"), ("StatusCheckmarkLeft", "the tick", None, "check"), ("StatusInfoLeft", "the letter i", None, "info")):
    glyph(_name, (f"{_what} of a status mark at the left edge, with room for text on its right" if _shape else f"{_what} laid over StatusCircleLeft: it stands in the middle of that disc, not at the edge") + STATUS, **OVER)(lambda n, a=_shape, b=_sym: left(n, a, b))


def tiny(n, sym):
    """A status mark for 7 px places: a disc of 8 of 16 or 10 of 20 px in the middle."""
    c, r, a = n / 2, S(n, 4, 5), S(n, 1.5, 1.5)
    out = [Part(circle(c, c, r), role="solid", name="disc")]
    if sym == "x":
        out += [Part(poly([(c - a, c - a), (c + a, c + a)]), hole=True, name="x1"), Part(poly([(c + a, c - a), (c - a, c + a)]), hole=True, name="x2")]
    elif sym == "check":
        out.append(Part(poly(S(n, [(6.5, 8.5), (7.5, 9.5), (9.5, 7.5)], [(7.5, 10.5), (8.5, 11.5), (11.5, 8.5)])), hole=True, name="check"))
    elif sym == "bang":
        out += [Part(rrect(c - 1, c - S(n, 3, 4), c + 1, c + S(n, 0, 1), 0), role="solid", hole=True, name="stem"), Part(rrect(c - 1, c + S(n, 1, 2), c + 1, c + S(n, 3, 4), 0), role="solid", hole=True, name="dot")]
    elif sym == "pause":
        out += [Part(rrect(x, c - 2, x + 1, c + 2, 0), role="solid", hole=True, name=f"p{x:g}") for x in (c - 2, c + 1)]
    return out


for _name, _what, _sym in (("StatusCircle7", "a disc", None), ("StatusCheckmark7", "done (a tick)", "check"), ("StatusErrorCircle7", "an error (a cross)", "x"),
                           ("StatusExclamationCircle7", "a warning (an exclamation mark)", "bang"), ("StatusPause7", "paused (two bars)", "pause")):
    glyph(_name, f"a small status mark, half the usual size by design: {_what}", **OVER)(lambda n, s=_sym: tiny(n, s))


def diamond(n, r):
    c = n / 2
    return Part(poly([(c, c - r), (c + r, c), (c, c + r), (c - r, c)], closed=True, r=0.5), role="solid", name="shape")


glyph("StatusDiamondOuter", "the diamond of a status mark" + STATUS, styles=R)(lambda n: [diamond(n, n / 2 - 0.8)])
glyph("StatusDiamondInner", "the inner diamond of a status mark, inside the outer one" + STATUS, **OVER)(lambda n: [diamond(n, n / 2 - 2.2)])
glyph("StatusSquareOuter", "the square of a status mark" + STATUS, styles=R)(lambda n: [Part(rrect(1, 1, n - 1, n - 1, 1), role="solid", name="shape")])
glyph("StatusSquarePause", "the two pause bars that sit in the status square" + STATUS, **OVER)(
    lambda n: [Part(rrect(x, *S(n, (4,), (5,)), x + S(n, 2, 3), S(n, 12, 15), 0), role="solid", name=f"p{x}") for x in S(n, (5, 9), (6, 11))])

# ==== Phase B, batch 4 (2026-12-22): solid, struck through, part filled and marked variants of symbols already in the set
for _name, _base, _meaning in (
        ("PageSolid", "Page", "a page"), ("PinnedFill", "Pin", "pinned"), ("VideoSolid", "Video", "a video"), ("CalendarSolid", "Calendar", "a calendar"),
        ("HomeSolid", "Home", "home"), ("ContactSolid", "Contact", "a person"), ("AirplaneSolid", "Airplane", "aeroplane mode"), ("WorkSolid", "Work", "work"),
        ("CompletedSolid", "Completed", "done"), ("SettingsSolid", "Settings", "settings"), ("LikeSolid", "Like", "like"), ("DislikeSolid", "Dislike", "do not like"),
        ("InfoSolid", "Info", "information"), ("WarningSolid", "Warning", "a warning"), ("ColorSolid", "Color", "colour")):
    glyph(_name, f"{_meaning}, solid in every state", styles=R, offcentre=GLYPHS[_base]["offcentre"])(lambda n, b=_base: solid(raw(b, n)))
@glyph("MicrophoneSolidBold", "a microphone, solid in every state, with a stroke of 2 px", styles=R)
def microphone_bold(n):
    cap, (cx, cy), r, base, k = S(n, (rrect(6, 1, 10, 9, 2), (8, 7), 4, 14, 2), (rrect(7, 1, 13, 12, 3), (10, 9), 5, 18, 3))
    return [Part(cap, role="solid", name="capsule"), Part(Path().M(cx - r, cy).A(r, cx + r, cy, sweep=0).s(), w=2, name="cradle", join=("stem",)),
            Part(Path().M(cx, cy + r).V(base).s(), w=2, name="stem", join=("cradle", "base")), Part(Path().M(cx - k, base).H(cx + k).s(), w=2, name="base", join=("stem",))]


glyph("Pinned", "pinned", styles=RFA)(lambda n: pin_parts(n, True))
glyph("StopSolid", "stop, solid", styles=R, small=True)(lambda n: [Part(rrect(*S(n, (2, 2, 14, 14), (2, 2, 18, 18)), 1), role="solid", name="stop")])
glyph("CircleShapeSolid", "a circle, solid", styles=R)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1), role="solid", name="disc")])
glyph("Info2", "information (in a square)", styles=RFA)(lambda n: [Part(box(n), name="box", fill=True, closed=True)] + [
    Part(rrect(*b, 0), role="solid", inner=True, acc=True, name=k) for k, b in S(n, (("stem", (7, 7, 9, 12)), ("dot", (7, 4, 9, 6))), (("stem", (9, 9, 11, 15)), ("dot", (9, 5, 11, 7))))])

# ---- part stars. The left or right share of a star; the outline ones are the same share of the outline star
for _head, _base in (("", "FavoriteStarFill"), ("Outline", "FavoriteStar")):
    for _share, _q in (("Quarter", 0.25), ("Half", 0.5), ("ThreeQuarter", 0.75)):
        for _side in ("Left", "Right"):
            def _part_star(n, base=_base, q=_q, side=_side):
                w = round(n * q)
                keep = (0, 0, w, n) if side == "Left" else (n - w, 0, n, n)
                gone = (keep[2], 0, n, n) if side == "Left" else (0, 0, keep[0], n)
                return raw(base, n) + [Part(rrect(*gone, 0), role="solid", hole=True, name="gone")]
            _m = f"the {_side.lower()} {_share.lower().replace('threequarter', 'three quarters').replace('quarter', 'quarter')} of a rating star" + (" in outline" if _head else "") + ", to lie on a whole star"
            glyph(f"{_head}{_share}Star{_side}", _m, styles=R, offcentre=True, small=True)(_part_star)
            if _head and _share == "Half":
                glyph(f"OutlineStar{_side}Half", _m, styles=R, offcentre=True, small=True)(_part_star)
glyph("UnfavoriteStarSolid", "take away from the favourites (a solid star struck through)", styles=R)(lambda n: struck(raw("FavoriteStarFill", n), n))

# ---- struck through: off
for _name, _base, _meaning in (("MicOff", "Microphone", "the microphone is off"), ("MicOff2", "Microphone", "the microphone is off"), ("RingerSilent", "Ringer", "notifications are silent"),
                               ("RepeatOff", "RepeatAll", "repeat is off"), ("ColorOff", "Color", "colour is off"), ("PhoneSoundOff", "CellPhone", "the phone's sound is off"),
                               ("CloudNotSynced", "Cloud", "not synced to the cloud")):
    glyph(_name, f"{_meaning} (struck through)", styles=RFA if "filled" in GLYPHS[_base]["styles"] else RA, offcentre=GLYPHS[_base]["offcentre"])(
        lambda n, b=_base: struck(raw(b, n), n, b == "Microphone"))


@glyph("DisableUpdates", "updates are off (the two arrows of a sync, their heads clear of the line that strikes them through)", styles=RA)
def disable_updates(n):
    c, q, k = n / 2, S(n, 4.5, 6.5), S(n, 2.5, 4)
    turn = lambda x, y, s: (c + s * x, c + s * y)
    out = []
    for name, s in (("a", 1), ("b", -1)):
        tip = turn(q, 0.5, s)
        out += [Part(Path().M(*turn(-1.5, -q, s)).L(*turn(q - k, -q, s)).A(k, *turn(q, k - q, s)).L(*tip).s(), name=f"arc_{name}", acc=False, join=(f"{name}h",)),
                Part(poly([turn(q - 2, -1.5, s), tip, turn(q + 2, -1.5, s)]), name=f"{name}h", join=(f"arc_{name}",))]
    return struck(out, n)


glyph("VolumeDisabled", "the sound is off (a loudspeaker struck through)", styles=RFA)(lambda n: struck(speaker_parts(n, 0), n))

# ---- marked: a symbol with a small mark in the corner that names the action or the state
for _name, _base, _kind, _meaning in (
        ("DictionaryAdd", "Dictionary", "plus", "add to the dictionary"), ("PageAdd", "Page", "plus", "add a page"), ("SubscriptionAdd", "Calendar", "plus", "add a subscription"),
        ("ChatAdd", "Comment", "plus", "a new conversation"), ("SaveCopy", "Save", "plus", "save a copy"), ("SaveLocal", "Save", "down", "save on this device"),
        ("CloudDownload", "Cloud", "down", "download from the cloud"), ("CloudSearch", "Cloud", "search", "search the cloud"), ("FolderSearch", "Folder", "search", "search in a folder"),
        ("FolderSelect", "Folder", "check", "choose a folder"), ("SyncFolder", "Folder", "sync", "keep a folder in sync"), ("UnsyncFolder", "Folder", "x", "stop syncing a folder"),
        ("BlockContact", "Contact", "x", "block a person"), ("UserRemove", "Contact", "minus", "remove a person"), ("SyncError", "Sync", "bang", "syncing failed"),
        ("PrintDefault", "Print", "check", "the default printer"), ("ShieldLock", "Shield", "lock", "protected and locked"), ("ShieldTask", "Shield", "check", "protection is on"),
        ("MicError", "Microphone", "x", "the microphone has a fault"), ("MicSleep", "Microphone", "z", "the microphone is asleep"), ("MicClipping", "Microphone", "bang", "the microphone is too loud"),
        ("MicOn", "Microphone", "check", "the microphone is on"), ("DateTime", "Calendar", "clock", "date and time"), ("CalendarReply", "Calendar", "left", "answer an invitation"),
        ("AttachCamera", "Camera", "plus", "add a photo from the camera"), ("CameraArrowUp", "Camera", "up", "upload a photo"), ("DisconnectDrive", "HardDrive", "x", "disconnect a network drive"),
        ("MapDrive", "HardDrive", "plus", "connect a network drive"), ("ResetDrive", "HardDrive", "sync", "reset a drive"), ("ReportDocument", "Document", "bang", "report a document"),
        ("DocumentApproval", "Document", "check", "approve a document"), ("ProtectedDocument", "Document", "lock", "a protected document"), ("OpenFile", "Document", "right", "open a file"),
        ("ImageExport", "Picture", "right", "export a picture"), ("NetworkPrinter", "Print", "net", "a network printer"), ("MobileLocked", "CellPhone", "lock", "the phone is locked"),
        ("LaptopSecure", "System", "shield", "the computer is secure"), ("OpenLocal", "System", "right", "open on this device"), ("CloudPrinter", "Cloud", "left", "send to a printer in the cloud"),
        ("AlertUrgent", "Ringer", "bang", "an urgent notification"), ("ActionCenterAsterisk", "ActionCenter", "asterisk", "new notifications"),
        ("ActionCenterNotification", "ActionCenter", "disc", "notifications are waiting")):
    if _base:
        glyph(_name, _meaning + f" ({_kind if _kind not in ('x', 'z', 'bang') else dict(x='a cross', z='a small z', bang='an exclamation mark')[_kind]} in the corner)", styles=RFA if "filled" in GLYPHS[_base]["styles"] else RA, offcentre=True)(
            lambda n, b=_base, k=_kind: marked(b, k, n))


# ---- volume steps and small arrows
@glyph("Volume2", "volume, step 2 of 3 (one wave and the start of the next); left-aligned like the rest of the volume family", offcentre=True, styles=RFA)
def volume2(n):
    parts = speaker_parts(n, 2)
    parts[2].d = arc(*S(n, (9.5, 8, 5), (12.5, 10, 6)), 335, 25)
    return parts


glyph("Volume3", "volume, step 3 of 3; left-aligned like the rest of the volume family", offcentre=True, styles=RFA)(lambda n: speaker_parts(n, 2))
for _d in ("left", "right", "up", "down"):
    _D = _d.title()
    glyph(f"CaretSolid{_D}", f"a solid caret pointing {_d}", styles=R, small=True)(lambda n, d=_d: caret(n, d))
    glyph(f"Caret{_D}8", f"a small caret in outline pointing {_d}", styles=R, small=True, offcentre=True)(
        lambda n, d=_d: [Part(poly(turn(S(n, [(9.5, 3.5), (9.5, 11.5), (5.5, 7.5)], [(12.5, 4.5), (12.5, 14.5), (7.5, 9.5)]), n, d), closed=True), name="caret", closed=True)] + [      # its three corners are solid pixels
            Part(rrect(x - 0.5, y - 0.5, x + 0.5, y + 0.5, 0), role="solid", name=f"c{i}", join=("caret",)) for i, (x, y) in enumerate(turn(S(n, [(9.5, 3.5), (9.5, 11.5), (5.5, 7.5)], [(12.5, 4.5), (12.5, 14.5), (7.5, 9.5)]), n, d))])

    def _small_arrow(n, d=_d):
        m, a, b, k = S(n, (7.5, 4.5, 10.5, 3), (9.5, 5.5, 13.5, 4))
        s = 1 if d in ("right", "down") else -1
        tip, tail = (b, a) if s > 0 else (a, b)
        if d in ("left", "right"):
            return [Part(Path().M(tail, m).H(tip).s(), name="shaft", join=("head",)), Part(poly([(tip - s * k, m - k), (tip, m), (tip - s * k, m + k)]), name="head", join=("shaft",))]
        return [Part(Path().M(m, tail).V(tip).s(), name="shaft", join=("head",)), Part(poly([(m - k, tip - s * k), (m, tip), (m + k, tip - s * k)]), name="head", join=("shaft",))]
    glyph(f"Arrow{_D}8", f"a small arrow pointing {_d}", styles=R, small=True)(_small_arrow)
for _name, _d, _h in (("ChevronLeft20", "left", (5, 6)), ("ChevronRight20", "right", (5, 6)), ("ChevronLeft32", "left", (6, 8)), ("ChevronRight32", "right", (6, 8))):
    glyph(_name, f"a chevron pointing {_d} for {_name[-2:]} px places, the {'smaller' if _h[0] < 6 else 'larger'} of its two sizes", styles=R, small=_h[0] < 6)(lambda n, d=_d, h=_h: chevron(n, d, S(n, *h)))


@glyph("CancelMedium", "cancel, medium size", styles=R, small=True)
def cancel_medium(n):
    a, b = S(n, (2.5, 13.5), (3.5, 16.5))
    return [Part(Path().M(a, a).L(b, b).M(b, a).L(a, b).s(), name="x")]


glyph("AcceptMedium", "accept, medium size", styles=R, small=True, offcentre=True)(lambda n: [Part(poly(S(n, [(2.5, 8.5), (5.5, 11.5), (12.5, 4.5)], [(3.5, 10.5), (7.5, 14.5), (16.5, 5.5)])), name="tick")])


@glyph("SearchMedium", "search, medium size", styles=RF, small=True)
def search_medium(n):
    c, q, e = S(n, (6.5, 4.0, 13.5), (8.0, 5.5, 16.5))
    s = c + q * math.sqrt(0.5)          # on the ring itself, so nothing shows inside the lens
    return [Part(circle(c, c, q), name="lens", fill=True, closed=True, join=("handle",)), Part(poly([(s, s), (e, e)]), name="handle", join=("lens",))]


# ---- caption buttons for the high contrast themes: 2 px strokes
HC = ", for high contrast themes (2 px strokes by design)"


def thick(pts, name, **kw):
    """A 2 px line that runs along the axes, through whole-pixel edges: its ends and corners are square, so every pixel is solid."""
    return Part("".join(rrect(min(x, u) - 1, min(y, v) - 1, max(x, u) + 1, max(y, v) + 1, 0) for (x, y), (u, v) in zip(pts, pts[1:])), role="solid", name=name, **kw)


def frame2(x0, y0, x1, y1, name):
    """A square frame with 2 px sides on whole pixels, by its outer edges."""
    return Part(Path().M(x0 + 1, y0 + 1).H(x1 - 1).V(y1 - 1).H(x0 + 1).Z().s(), w=2, name=name, closed=True)


glyph("ChromeCloseContrast", "close the window" + HC, styles=R, small=True)(lambda n: [Part(Path().M(*S(n, (4, 4), (5, 5))).L(*S(n, (12, 12), (15, 15))).M(*S(n, (12, 4), (15, 5))).L(*S(n, (4, 12), (5, 15))).s(), w=2, name="x")])
glyph("ChromeMinimizeContrast", "minimise the window" + HC, styles=R, small=True)(lambda n: [Part(rrect(*S(n, (3, 7, 13, 9), (4, 9, 16, 11)), 0), role="solid", name="bar")])
glyph("ChromeMaximizeContrast", "maximise the window" + HC, styles=R, small=True)(lambda n: [frame2(*S(n, (3, 3, 13, 13), (4, 4, 16, 16)), "box")])
glyph("ChromeRestoreContrast", "restore the window" + HC, styles=R, small=True)(lambda n: [
    frame2(*S(n, (2, 6, 10, 14), (3, 7, 13, 17)), "front"), thick(S(n, [(6, 3), (13, 3), (13, 10)], [(7, 4), (16, 4), (16, 13)]), "back")])
glyph("ChromeBackContrast", "go back" + HC, styles=R, offcentre=True)(lambda n: [thick(S(n, [(4, 8), (14, 8)], [(4, 10), (18, 10)]), "shaft", join=("chev",)),
    Part(poly(S(n, [(7, 3), (2, 8), (7, 13)], [(8, 4), (2, 10), (8, 16)])), w=2, name="chev", join=("shaft",))])
mirrored("ChromeBackContrastMirrored", "ChromeBackContrast")


def corners2(n, inward):
    lo, hi, k = S(n, (2, 14, 4), (2, 18, 5))
    out = []
    for i, (cx, cy, sx, sy) in enumerate(((lo, lo, 1, 1), (hi, lo, -1, 1), (hi, hi, -1, -1), (lo, hi, 1, -1))):
        qx, qy = cx + sx * k, cy + sy * k
        out.append(thick([(cx, qy), (qx, qy), (qx, cy)] if inward else [(cx, qy), (cx, cy), (qx, cy)], f"c{i}"))
    return out


glyph("ChromeFullScreen", "full screen (caption button)", styles=R)(lambda n: corners(n, False))
glyph("ChromeBackToWindow", "leave full screen (caption button)", styles=R)(lambda n: corners(n, True) + [        # each elbow is one solid pixel
    Part(rrect(x, y, x + 1, y + 1, 0), role="solid", name=f"elbow{x}{y}", join=("c0", "c1", "c2", "c3")) for x in S(n, (5, 10), (6, 13)) for y in S(n, (5, 10), (6, 13))])
glyph("ChromeFullScreenContrast", "full screen" + HC, styles=R)(lambda n: corners2(n, False))
glyph("ChromeBackToWindowContrast", "leave full screen" + HC, styles=R)(lambda n: corners2(n, True))
glyph("RestartUpdate", "restart to update (a turning arrow with an arrow down in the corner)", styles=RA, offcentre=True)(
    lambda n: cut_back(raw("Refresh", n), badge(n, "down")))




# ---------------------------------------------------------------- batch: print layouts, hole punching and stapling
# One sheet serves them all: a plain page, standing (Portrait) or lying (Landscape). What the printer does to it is the accent.
def sheet_box(n, wide):
    """The inside of the sheet, in whole pixels."""
    x0, y0, x1, y1 = S(n, (3, 2, 13, 14), (4, 2, 16, 18))
    return (y0, x0, y1, x1) if wide else (x0, y0, x1, y1)


def sheet(n, wide):
    x0, y0, x1, y1 = sheet_box(n, wide)
    return Part(rrect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, 0.5), name="sheet", closed=True)


def text_lines(x0, y0, x1, y1, short=0, acc=True):
    """Lines of text in a box of whole pixels, one every second row; the last is shorter by `short`."""
    out = []
    for i, y in enumerate(range(y0, y1, 2)):
        end = x1 - (short if y + 2 >= y1 and x1 - x0 > short else 0)
        dot = end - x0 == 1                                      # a line of one pixel is that pixel, not a round cap
        out.append(Part(rrect(x0, y, end, y + 1, 0) if dot else Path().M(x0 + 0.5, y + 0.5).H(end - 0.5).s(), role="solid" if dot else "stroke", acc=acc, name=f"text{i}"))
    return out


def page_margin(n, wide, side, top):
    x0, y0, x1, y1 = sheet_box(n, wide)
    return [sheet(n, wide)] + text_lines(x0 + side, y0 + top, x1 - side, y1 - top)


for _way in ("Portrait", "Landscape"):
    for _kind, _say, _in in (("Narrow", "narrow", ((1, 1), (1, 1))), ("Normal", "normal", ((2, 2), (3, 3))), ("Moderate", "moderate", ((2, 3), (2, 4))), ("Wide", "wide", ((3, 3), (4, 4)))):
        glyph(f"PageMargin{_way}{_kind}", f"{_say} page margins on a {_way.lower()} page: the lines of text show how much of it is left", styles=RA, offcentre=True)(
            lambda n, w=_way == "Landscape", m=_in: page_margin(n, w, *S(n, *m)))


def pages_per_sheet(n, wide, count):
    x0, y0, x1, y1 = sheet_box(n, wide)
    split = lambda a, b, two: [(a + 1, (a + b) // 2 - 1), ((a + b) // 2 + 1, b - 1)] if two else [(a + 1, b - 1)]
    cols, rows = split(x0, x1, count == 4 or (count == 2 and wide)), split(y0, y1, count == 4 or (count == 2 and not wide))
    return [sheet(n, wide)] + [Part(rrect(a, c, b, d, 0), role="solid", acc=True, name=f"page{a}{c}") for a, b in cols for c, d in rows]


for _name, _count in (("One", 1), ("Two", 2), ("Four", 4)):
    for _way in ("Portrait", "Landscape"):
        glyph(f"PPS{_name}{_way}", f"{_name.lower()} page{'s' if _count > 1 else ''} on each {_way.lower()} sheet", styles=RA, offcentre=True)(
            lambda n, w=_way == "Landscape", c=_count: pages_per_sheet(n, w, c))


def along(n, wide, edge, inset):
    """Two points along an edge of the sheet, `inset` in from it, a quarter and three quarters of the way."""
    x0, y0, x1, y1 = sheet_box(n, wide)
    if edge in ("Left", "Right"):
        x, q = (x0 + inset if edge == "Left" else x1 - inset), S(n, 3, 4)
        return [(x, y0 + q), (x, y1 - q)]
    y, q = (y0 + inset if edge == "Top" else y1 - inset), S(n, 3, 4)
    return [(x0 + q, y), (x1 - q, y)]


def punched(n, wide, edge):
    return [sheet(n, wide)] + [Part(circle(x, y, 1), role="solid", acc=True, name=f"hole{i}") for i, (x, y) in enumerate(along(n, wide, edge, 2))]


def stapled(n, wide, where):
    """where: a corner (one slanted staple), an edge (two staples along it) or BookBinding (two staples on the fold)."""
    x0, y0, x1, y1 = sheet_box(n, wide)
    if where == "BookBinding":
        x, q = (x0 + x1) // 2 - 0.5, S(n, 3, 4)
        return [sheet(n, wide), Part(Path().M(x, y0 - 0.5).V(y1 + 0.5).s(), name="fold", join=("sheet",))] + [
            y for i, v in enumerate((y0 + q + 0.5, y1 - q - 0.5)) for y in (
                Part(rrect(x - 2.5, v - 1.5, x + 2.5, v + 1.5, 0), role="solid", hole=True, name=f"room{i}"),
                Part(rrect(x - 1.5, v - 0.5, x + 1.5, v + 0.5, 0), role="solid", acc=True, name=f"staple{i}"))]
    if where in ("Left", "Right", "Top", "Bottom"):
        stands = where in ("Left", "Right")
        (a, b), at = ((y0, y1), x0 + 1.5 if where == "Left" else x1 - 1.5) if stands else ((x0, x1), y0 + 1.5 if where == "Top" else y1 - 1.5)
        q = {10: 1, 12: 2, 16: 3}[b - a]                       # each staple is 3 px long
        out = [Part((Path().M(at, u + 0.5).V(u + 2.5) if stands else Path().M(u + 0.5, at).H(u + 2.5)).s(), acc=True, name=f"staple{i}")
               for i, u in enumerate((a + q, b - q - 3))]
        return [sheet(n, wide)] + out
    k = S(n, 3.5, 4.5)
    x, sx = (x0, 1) if "Left" in where else (x1, -1)
    y, sy = (y0, 1) if "Top" in where else (y1, -1)
    return [sheet(n, wide), Part(Path().M(x + sx * 1.5, y + sy * k).L(x + sx * k, y + sy * 1.5).s(), acc=True, name="staple")]


for _way in ("Portrait", "Landscape"):
    for _edge in ("Left", "Right", "Top", "Bottom"):
        glyph(f"HolePunch{_way}{_edge}", f"punch holes along the {_edge.lower()} of a {_way.lower()} page", styles=RA, offcentre=True)(
            lambda n, w=_way == "Landscape", e=_edge: punched(n, w, e))
        glyph(f"Stapling{_way}Two{_edge}", f"two staples along the {_edge.lower()} of a {_way.lower()} page", styles=RA, offcentre=True)(
            lambda n, w=_way == "Landscape", e=_edge: stapled(n, w, e))
    for _corner in ("TopLeft", "TopRight", "BottomLeft", "BottomRight"):
        glyph(f"Stapling{_way}{_corner}", f"one staple in the {'top' if 'Top' in _corner else 'bottom'} {'left' if 'Left' in _corner else 'right'} corner of a {_way.lower()} page", styles=RA, offcentre=True)(
            lambda n, w=_way == "Landscape", c=_corner: stapled(n, w, c))
    glyph(f"Stapling{_way}BookBinding", f"staple a {_way.lower()} sheet on its fold, as a booklet", styles=RA, offcentre=True)(
        lambda n, w=_way == "Landscape": stapled(n, w, "BookBinding"))
glyph("HolePunchOff", "do not punch holes", styles=RA, offcentre=True)(
    lambda n: struck([sheet(n, False)] + [Part(circle(*p, 1), role="solid", name=f"hole{i}") for i, p in enumerate(S(n, ((5, 9), (5, 12)), ((6, 12), (6, 16))))], n))
glyph("StaplingOff", "do not staple", styles=RA, offcentre=True)(lambda n: struck([Part(p.d, name=p.name, closed=p.closed) for p in stapled(n, False, "BottomLeft")], n))


def one_sided(n, wide):
    x0, y0, x1, y1 = sheet_box(n, wide)
    k = S(n, 2, 3)
    return [sheet(n, wide)] + text_lines(x0 + 2, y0 + k, x1 - 2, y1 - k, short=S(n, 3, 4))


def two_sided(n, wide, side_by_side):
    """The front and the back of a sheet, open along the edge it turns on: the edge is the accent."""
    m, e = mid(n) - 0.5, n - 1
    lo, hi = {(False, True): S(n, (2, 14), (3, 17)), (False, False): S(n, (3, 13), (4, 16)),
              (True, True): S(n, (5, 11), (6, 14)), (True, False): (1, e)}[wide, side_by_side]
    m = int(m)
    turn = (lambda u, v: (u, v)) if side_by_side else (lambda u, v: (v, u))
    box = lambda a, b, c, d, r: rrect(*turn(a, b), *turn(c, d), r)
    out = [Part(box(1.5, lo + 0.5, e - 0.5, hi - 0.5, 0.5), name="sheets", closed=True, join=("edge",)),
           Part(box(m, lo + 1, m + 1, hi - 1, 0), role="solid", acc=True, name="edge", join=("sheets",))]
    for name, a, b in (("front", 3, m - 1), ("back", m + 2, e - 2)):
        (x0, y0), (x1, y1) = turn(a, lo + 2), turn(b, hi - 2)
        out += [Part(p.d, role=p.role, name=f"{name}{p.name}") for p in text_lines(x0, y0, x1, y1, short=1, acc=False)]
    return out


for _way, _wide in (("Landscape", True), ("Portrait", False)):
    glyph(f"Duplex{_way}OneSided", f"print one side of each {_way.lower()} page", styles=RA, offcentre=True)(lambda n, w=_wide: one_sided(n, w))
    mirrored(f"Duplex{_way}OneSidedMirrored", f"Duplex{_way}OneSided")
    for _edge in ("Long", "Short"):
        glyph(f"Duplex{_way}TwoSided{_edge}Edge", f"print both sides of a {_way.lower()} page, turned on its {_edge.lower()} edge: the front and the back lie open along that edge", styles=RA, offcentre=True)(
            lambda n, w=_wide, s=(_edge == "Long") != _wide: two_sided(n, w, s))
        mirrored(f"Duplex{_way}TwoSided{_edge}EdgeMirrored", f"Duplex{_way}TwoSided{_edge}Edge")


def collated(n, wide):
    """Three sheets in order, the first in front."""
    x0, y0, x1, y1 = S(n, (2.5, 5.5, 9.5, 14.5), (3.5, 5.5, 12.5, 18.5)) if not wide else S(n, (1.5, 6.5, 10.5, 13.5), (1.5, 7.5, 14.5, 16.5))
    return [Part(rrect(x0, y0, x1, y1, 0.5), name="front", closed=True, acc=True)] + [
        Part(poly([(x0 + 2 * i, y0 - 2 * i), (x1 + 2 * i, y0 - 2 * i), (x1 + 2 * i, y1 - 2 * i)]), name=f"back{i}") for i in (1, 2)]


def separated(n, wide):
    """Two sets of sheets, side by side or one above the other."""
    out = []
    for i in (0, 1):
        if wide:
            x0, y0, x1, y1 = S(n, (1.5, 3.5, 12.5, 6.5), (1.5, 3.5, 16.5, 8.5))
            y0, y1 = y0 + n // 2 * i, y1 + n // 2 * i
        else:
            x0, y0, x1, y1 = S(n, (1.5, 4.5, 4.5, 13.5), (1.5, 4.5, 6.5, 17.5))
            x0, x1 = x0 + n // 2 * i, x1 + n // 2 * i
        out += [Part(rrect(x0, y0, x1, y1, 0.5), name=f"front{i}", closed=True, acc=True),
                Part(poly([(x0 + 2, y0 - 2), (x1 + 2, y0 - 2), (x1 + 2, y1 - 2)]), name=f"back{i}")]
    return out


for _way, _wide in (("Landscape", True), ("Portrait", False)):
    glyph(f"Collate{_way}", f"print {_way.lower()} pages in order, one full set after another", styles=RA, offcentre=True)(lambda n, w=_wide: collated(n, w))
    glyph(f"Collate{_way}Separated", f"print the copies of each {_way.lower()} page together, in separate sets", styles=RA, offcentre=True)(lambda n, w=_wide: separated(n, w))


def page_row(n, printed):
    """Three pages in a row, a pixel apart; the ones that are printed are solid."""
    y0, y1 = S(n, (5, 11), (6, 14))
    out = []
    for i, (a, b) in enumerate(S(n, ((1, 5), (6, 10), (11, 15)), ((1, 6), (7, 12), (13, 18)) if len(printed) == 3 else ((1, 6), (7, 13), (14, 19)))):
        out.append(Part(rrect(a, y0, b, y1, 1), role="solid", acc=True, name=f"page{i}") if i in printed
                   else Part(rrect(a + 0.5, y0 + 0.5, b - 0.5, y1 - 0.5, 0.5), name=f"page{i}", closed=True))
    return out


glyph("PrintAllPages", "print all pages (three pages, each of them solid)", styles=RA, offcentre=True)(lambda n: page_row(n, (0, 1, 2)))
glyph("PrintCustomRange", "print some of the pages (three pages, the middle one solid)", styles=RA, offcentre=True)(lambda n: page_row(n, (1,)))




# ---------------------------------------------------------------- batch: dials, snapped windows, keyboards, game controller, Wi-Fi calling
def dial(n, step):
    """A knob whose pointer goes round from the lower left (1) to the lower right (16) over the top."""
    c = n / 2
    # both ends of the pointer lie on pixel centres, and a clear pixel stays between its tip and the rim; the 16 steps are
    # 18 degrees apart, so each is one of three directions, turned by quarters and mirrored
    far, near = S(n, ((2.5, 2.5), (3.5, 1.5), (3.5, 0.5)), ((4.5, 4.5), (5.5, 2.5), (5.5, 0.5))), 0.5
    a = 135 + 270 * (step - 1) / 15
    u, v = math.cos(math.radians(a)), math.sin(math.radians(a))
    p, q = min(far, key=lambda k: abs(math.atan2(min(abs(u), abs(v)), max(abs(u), abs(v))) - math.atan2(k[1], k[0])))
    x, y = (p, q) if abs(u) >= abs(v) else (q, p)
    sx, sy = math.copysign(1, u), math.copysign(1, v)
    a, b = near, near
    if q == 0.5:                                               # beside an axis: across it, so that it leans
        a, b = (0.5, -0.5) if abs(u) >= abs(v) else (-0.5, 0.5)
    return [Part(circle(c, c, c - 1.5), name="knob", closed=True), Part(poly([(c + sx * a, c + sy * b), (c + sx * x, c + sy * y)]), acc=True, name="pointer")]


for _i in range(1, 17):
    glyph(f"Dial{_i}", f"a dial, set to position {_i} of 16 (from the lower left round over the top)", styles=RA, offcentre=True)(lambda n, i=_i: dial(n, i))


def dial_shape(n, k):
    c, e = n / 2, n - 1.5
    q = S(n, 4, 5)
    if k == 1:
        rim = circle(c, c, c - 1.5)
    elif k == 2:
        rim = rrect(1.5, 1.5, e, e, S(n, 3, 4))
    elif k == 3:
        rim = poly([(1.5 + q, 1.5), (e - q, 1.5), (e, 1.5 + q), (e, e - q), (e - q, e), (1.5 + q, e), (1.5, e - q), (1.5, 1.5 + q)], closed=True)
    else:
        rim = poly([(c - 0.5, 1.5), (c + 0.5, 1.5), (e, c - 0.5), (e, c + 0.5), (c + 0.5, e), (c - 0.5, e), (1.5, c + 0.5), (1.5, c - 0.5)], closed=True)
    return [Part(rim, name="rim", closed=True, fill=True), Part(rrect(c - 1, c - 1, c + 1, c + 1, 0), role="solid", acc=True, inner=True, name="axis")]


for _i, _say in enumerate(("round", "square with round corners", "eight-sided", "diamond"), 1):
    glyph(f"DialShape{_i}", f"a dial with a {_say} rim (shape {_i} of 4)", styles=RA, offcentre=True)(lambda n, k=_i: dial_shape(n, k))


def snapped(n, x=(0, 2), y=(0, 2), panes=()):
    """A screen with a window snapped to some of its halves; panes: the dividing lines of a layout."""
    x0, y0, x1, y1 = S(n, (2, 3, 14, 13), (2, 4, 18, 16))
    k = 1 if panes else 0                                       # room for the dividing line; without one a half reaches the middle
    cut = lambda a, b, s: ((a + 1) if s[0] == 0 else (a + b) // 2 + k, (b - 1) if s[1] == 2 else (a + b) // 2 - k)
    (l, r), (t, b) = cut(x0, x1, x), cut(y0, y1, y)
    cx, cy = (x0 + x1) // 2 - 0.5, (y0 + y1) // 2 - 0.5
    out = [Part(rrect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, 0.5), name="screen", closed=True, join=("v", "h"))]
    if "v" in panes:
        out.append(Part(Path().M(cx, y0 - 0.5).V(y1 + 0.5).s(), name="v", join=("screen", "h")))
        r -= 1
    if panes:
        out.append(Part(Path().M(x0 - 0.5 if "h" in panes else cx, cy).H(x1 + 0.5).s(), name="h", join=("screen", "v")))
        b -= 1 if y == (0, 1) else 0
    return out + [Part(rrect(l, t, r, b, 0), role="solid", acc=True, name="window")]


for _name, _say, _x, _y in (("left", "left half", (0, 1), (0, 2)), ("right", "right half", (1, 2), (0, 2)), ("top", "top half", (0, 2), (0, 1)), ("bottom", "bottom half", (0, 2), (1, 2)),
                            ("topleft", "top left quarter", (0, 1), (0, 1)), ("topright", "top right quarter", (1, 2), (0, 1)),
                            ("bottomleft", "bottom left quarter", (0, 1), (1, 2)), ("bottomright", "bottom right quarter", (1, 2), (1, 2))):
    glyph(f"Snap{_name}", f"snap the window to the {_say} of the screen", styles=RA, offcentre=True)(lambda n, x=_x, y=_y: snapped(n, x, y))
glyph("Snap3Left", "a snap layout of three windows, the large one on the left", styles=RA, offcentre=True)(lambda n: snapped(n, (0, 1), (0, 2), ("v", "r")))
glyph("Snap4", "a snap layout of four windows", styles=RA, offcentre=True)(lambda n: snapped(n, (0, 1), (0, 1), ("v", "h")))


def key_cells(a, b, size):
    """The starts of a row of keys of `size` px that fills a to b exactly, both margins alike, and None when none does."""
    for gap in (1, 2) if size == 1 else (1,):
        count, rest = divmod(b - a + gap, size + gap)
        if rest == 0 and count > 1:
            return [a + i * (size + gap) for i in range(count)]
    return None


def keys_in(n, x0, y0, x1, y1, acc=True, name="case", small=False):
    """The keys of a keyboard in a box of whole pixels: rows of keys from the top, and the space bar at the bottom."""
    size, cells = next((s, key_cells(x0, x1, s)) for s in ((1, 2) if small or n == 16 else (2, 1)) if key_cells(x0, x1, s))
    out, y = [], y0
    while y + size < y1 - 1:
        out += [Part(rrect(x, y, x + size, y + size, 0), role="solid", name=f"{name}key{x}{y}") for x in cells]
        y += size + 1
    k = (x1 - x0) // 7
    return out + [Part(rrect(x0 + k, y1 - 1, x1 - k, y1, 0), role="solid", acc=acc, name=f"{name}space")]


def kb(n, x0=None, x1=None, y0=None, y1=None, acc=True, name="case"):
    """A keyboard in whole pixels: its case, rows of keys and the space bar."""
    dx0, dy0, dx1, dy1 = S(n, (1, 4, 15, 13), (1, 5, 19, 16))
    x0, x1, y0, y1 = dx0 if x0 is None else x0, dx1 if x1 is None else x1, dy0 if y0 is None else y0, dy1 if y1 is None else y1
    return [Part(rrect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, 0.5), name=name, closed=True)] + keys_in(n, x0 + 2, y0 + 2, x1 - 2, y1 - 2, acc, name)


def kb_one_hand(n):
    """A narrow keyboard at the left, and the arrow that sends it to the other side."""
    k, m = S(n, 10, 12), mid(n)
    q = S(n, 2, 3)
    x = n - 1.5
    return kb(n, x1=k, y0=S(n, 3, 4), y1=S(n, 12, 15), acc=False) + [Part(poly([(x - q, m - q), (x, m), (x - q, m + q)]), acc=True, name="head"), px(x, m, acc=True, name="tip", join=("head",))]


def kb_screen(n, where):
    """A keyboard on the screen: docked along the bottom or in a corner, or floating."""
    a, b, c, d = S(n, (1, 1, 15, 14), (1, 1, 19, 18))
    screen = Part(rrect(a + 0.5, b + 0.5, c - 0.5, d - 0.5, 0.5), name="screen", closed=True, join=("line",))
    if where == "bottom":
        y = S(n, 7, 9)
        keys = keys_in(n, a + 2, y + 2, c - 2, d - 2, name="board", small=True)
        for key in keys:
            key.acc = True
        return [screen, Part(rrect(a + 1, y, c - 1, y + 1, 0), role="solid", acc=True, name="line", join=("screen",))] + keys
    w, h = S(n, (9, 7), (11, 9))
    x, y = {"left": (a, d - h), "float": S(n, (3, 4), (4, 5))}[where]
    board = kb(n, x0=x, y0=y, x1=x + w, y1=y + h, name="board")
    for part in board:
        part.acc = True
    return [screen] + board if where == "float" else cut_back([screen], board)


def kb_split(n):
    """The two halves of a keyboard, open to the gap between them."""
    y0, y1, w = S(n, (3.5, 11.5, 7), (4.5, 14.5, 9))
    half = [Part(poly([(w - 0.5, y0), (1.5, y0), (1.5, y1), (w - 0.5, y1)], r={1: 0.5, 2: 0.5}), name="case")]
    half += keys_in(n, 3, int(y0) + 2, S(n, 6, 8), int(y1) - 1, name="case")
    return half + [Part(p.d, role=p.role, acc=p.acc, name=f"right{p.name}") for p in flip(half, n)]


def kb_full(n):
    """The whole keyboard: the letters, and the number pad apart from them."""
    x0, y0, x1, y1 = S(n, (1, 4, 15, 13), (1, 5, 19, 16))
    pad = x1 - 5
    out = [Part(rrect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, 0.5), name="case", closed=True)]
    out += keys_in(n, x0 + 2, y0 + 2, pad - 2, y1 - 2, acc=False, small=True)
    return out + [Part(rrect(x, y, x + 1, y + 1, 0), role="solid", acc=True, name=f"pad{x}{y}") for x in (pad, pad + 2) for y in range(y0 + 2, y1 - 2, 2)]


def kb_12(n):
    x0, y0, x1, y1 = S(n, (3.5, 1.5, 12.5, 14.5), (4.5, 1.5, 15.5, 18.5))
    w = S(n, 1, 2)
    xs, ys = S(n, ((5, 7.5, 10), (3, 6, 9, 12)), ((6, 9, 12), (4, 7, 10, 13)))
    if n == 16:
        x0, x1, xs = 2.5, 12.5, (4, 7, 10)
    return [Part(rrect(x0, y0, x1, y1, 0.5), name="case", closed=True)] + [
        Part(rrect(x, y, x + w, y + w, 0), role="solid", acc=y == ys[-1] and x == xs[1], name=f"key{x}{y}") for x in xs for y in ys]


def kb_light(n, high):
    """Light above the keys: long rays when it is bright, dots when it is dim."""
    y, h = S(n, 6, 8) if high else S(n, 5, 6), S(n, 9, 11)
    out = kb(n, y0=y, y1=y + h, acc=False)
    m, q, top = mid(n), S(n, 3, 4), 1.5
    low = y - 1.5
    if high:
        k = low - top - S(n, 0, 1)                             # the slanted rays stay on the grid
        return out + [Part(Path().M(m, top).V(low).s(), acc=True, name="ray1"), Part(Path().M(m - q - k, low - k).L(m - q, low).s(), acc=True, name="ray0"),
                      Part(Path().M(m + q + k, low - k).L(m + q, low).s(), acc=True, name="ray2")]
    return out + [px(m + d, low, acc=True, name=f"ray{i}") for i, d in enumerate((-q, 0, q))]


def gear_badge(n):
    """A small cog in the lower right corner: a round ring with eight teeth, on whole pixels."""
    m = S(n, 7, 9)
    x, y = n - 1 - m, n - 1 - m
    c, k = m / 2, 0.5
    out = [Part(circle(x + c, y + c, c - 1.5), acc=True, name="cog", closed=True)]
    e = S(n, 2, 2.8)                                      # the slanting teeth reach into the ring
    teeth = [(c - k, 0, c + k, 1), (c - k, m - 1, c + k, m), (0, c - k, 1, c + k), (m - 1, c - k, m, c + k), (1, 1, e, e), (m - e, 1, m - 1, e), (1, m - e, e, m - 1), (m - e, m - e, m - 1, m - 1)]
    return out + [Part(rrect(x + a, y + b, x + d, y + e, 0), role="solid", acc=True, name=f"tooth{i}", join=("cog",)) for i, (a, b, d, e) in enumerate(teeth)]


def kb_aligned(n):
    y0, y1 = S(n, (2.5, 14.5), (3.5, 17.5))
    return [Part(Path().M(1.5, y0).V(y1).s(), acc=True, name="edge")] + kb(n, x0=4, x1=n - 1, acc=False)


def flipped(fn):
    return lambda n: flip(fn(n), n)


glyph("KeyboardStandard", "the standard on-screen keyboard", styles=RA, offcentre=True)(lambda n: kb(n, y0=S(n, 3, 4)))
glyph("KeyboardDismiss", "put the on-screen keyboard away (a keyboard over an arrow down)", styles=RA, offcentre=True)(
    lambda n: kb(n, y0=1, y1=S(n, 10, 12), acc=False) + [Part(poly([(mid(n) - k, S(n, 11.5, 14.5)), (mid(n), S(n, 11.5, 14.5) + k), (mid(n) + k, S(n, 11.5, 14.5))]), acc=True, name="head") for k in S(n, (3,), (4,))])
glyph("KeyboardSplit", "the split on-screen keyboard: a half for each thumb", styles=RA, offcentre=True)(kb_split)
glyph("KeyboardLeftHanded", "the keyboard for the left hand: a narrow keyboard at the left", styles=RA, offcentre=True)(kb_one_hand)
glyph("KeyboardRightHanded", "the keyboard for the right hand: a narrow keyboard at the right", styles=RA, offcentre=True)(flipped(kb_one_hand))
glyph("KeyboardOneHanded", "the one-handed keyboard: a narrow keyboard, and a line for the side it leaves free", styles=RA, offcentre=True)(
    lambda n: kb(n, x1=S(n, 10, 13), acc=False) + [Part(Path().M(n - 1.5, S(n, 4.5, 5.5)).V(S(n, 11.5, 14.5)).s(), acc=True, name="edge")])
glyph("KeyboardFull", "the full keyboard, with its number pad", styles=RA, offcentre=True)(kb_full)
glyph("KeyboardNarrow", "the narrow keyboard", styles=RA, offcentre=True)(lambda n: kb(n, x0=S(n, 3, 4), x1=S(n, 12, 15), y0=1, y1=n - 1))
glyph("Keyboard12Key", "the 12-key keyboard (three columns of four keys)", styles=RA, offcentre=True)(kb_12)
glyph("KeyboardDock", "dock the keyboard to the bottom of the screen", styles=RA, offcentre=True)(lambda n: kb_screen(n, "bottom"))
glyph("KeyboardUndock", "let the keyboard float on the screen", styles=RA, offcentre=True)(lambda n: kb_screen(n, "float"))
glyph("KeyboardLeftDock", "dock the keyboard at the lower left of the screen", styles=RA, offcentre=True)(lambda n: kb_screen(n, "left"))
glyph("KeyboardRightDock", "dock the keyboard at the lower right of the screen", styles=RA, offcentre=True)(flipped(lambda n: kb_screen(n, "left")))
glyph("KeyboardLeftAligned", "align the keyboard to the left", styles=RA, offcentre=True)(kb_aligned)
glyph("KeyboardRightAligned", "align the keyboard to the right", styles=RA, offcentre=True)(flipped(kb_aligned))
glyph("KeyboardSettings", "keyboard settings", styles=RA, offcentre=True)(lambda n: cut_back(kb(n, y0=S(n, 2, 2), y1=S(n, 11, 13), acc=False), gear_badge(n)))
glyph("KeyboardShortcut", "a keyboard shortcut (a keyboard with an arrow)", styles=RA, offcentre=True)(lambda n: cut_back(kb(n, y0=S(n, 2, 2), y1=S(n, 11, 13), acc=False), badge(n, "right")))
glyph("KeyboardBrightnessHigh", "the light of the keyboard, bright", styles=RA, offcentre=True)(lambda n: kb_light(n, True))
glyph("KeyboardBrightnessLow", "the light of the keyboard, dim", styles=RA, offcentre=True)(lambda n: kb_light(n, False))
for _name, _base, _say in (("Keyboardsettings20", "KeyboardSettings", "keyboard settings"), ("OneHandedRight20", "KeyboardRightHanded", "the keyboard for the right hand"),
                           ("OneHandedLeft20", "KeyboardLeftHanded", "the keyboard for the left hand"), ("Split20", "KeyboardSplit", "the split keyboard"), ("Full20", "KeyboardFull", "the full keyboard")):
    glyph(_name, f"{_say}, on the keyboard's own toolbar", styles=RA, offcentre=True)(lambda n, b=_base: raw(b, n, acc=True))


def letter(n, ch, x, y, h, **kw):
    """A capital 4 px wide and h + 1 px high, by the pixel centre of its top left corner."""
    w = 2 if h < 4 else 3
    s = {"L": lambda: [poly([(x, y), (x, y + h), (x + w, y + h)])],
         "R": lambda: [poly([(x, y + h), (x, y), (x + w, y), (x + w, y + 3), (x + 0.5, y + 3)], r={2: 0.5, 3: 0 if h == 4 else 0.5}),
                      poly([(x + w, y + 3), (x + w + 1, y + 4)] if h == 4 else [(x + w - 2, y + h - 2), (x + w, y + h)])]}[ch]()      # with one row for the leg, it steps out
    return [Part(d, name=f"{ch}{i}", join=(f"{ch}0", f"{ch}1"), **kw) for i, d in enumerate(s)]


def pad_button(n, ch):
    c, k, h = n / 2, S(n, 2.5, 3.5), S(n, 3, 4)                # an even box, so that the letter stands in the middle of the ring
    l, rr, t, b = c - k, c + k, c - h - 0.5, c + h - 0.5
    s = {"A": [poly([(l, b), (l, t + k - 0.5), (c - 0.5, t), (c + 0.5, t), (rr, t + k - 0.5), (rr, b)]), poly([(l, c + 0.5), (rr, c + 0.5)])],
         "B": [poly([(l, t), (rr - 1, t), (rr - 1, c - 0.5), (l, c - 0.5)], closed=True, r={1: S(n, 0.5, 1), 2: S(n, 0.5, 1)}), poly([(l, c - 0.5), (rr, c - 0.5), (rr, b), (l, b)], closed=True, r={1: S(n, 0.5, 1), 2: S(n, 0.5, 1)})],
         "X": [poly([(c - k, c - k), (c + k, c + k)]), poly([(c + k, c - k), (c - k, c + k)])],
         "Y": [poly([(c - 0.5 - S(n, 2, 3), t), (c - 0.5, t + S(n, 2, 3)), (c - 0.5 + S(n, 2, 3), t)]), poly([(c - 0.5, t + S(n, 2, 3)), (c - 0.5, b)])]}[ch]
    return [Part(circle(c, c, c - 1.5), name="button", closed=True)] + [Part(d, acc=True, name=f"{ch}{i}", join=(f"{ch}0", f"{ch}1")) for i, d in enumerate(s)]


for _ch in "ABXY":
    glyph(f"Button{_ch}", f"the {_ch} button of a game controller", styles=RA, offcentre=True)(lambda n, ch=_ch: pad_button(n, ch))


def stick(n, ch):
    c, r, h, e = n / 2, S(n, 4.5, 6.5), S(n, *((5, 6) if ch == "R" else (3, 5))), n - 1
    ways = ((c - 1, 1, c + 1, 2), (e - 1, c - 1, e, c + 1), (c - 1, e - 1, c + 1, e), (1, c - 1, 2, c + 1))
    return [Part(circle(c, c, r), name="stick", closed=True)] + letter(n, ch, c - 1.5, c - h // 2 - 0.5, h, acc=True) + [
        Part(rrect(*box, 0), role="solid", name=f"way{i}") for i, box in enumerate(ways)]


def shoulder(n, ch, tall):
    x0, y0, x1, y1, r = S(n, (3.5, 1.5, 12.5, 14.5, 5), (4.5, 1.5, 15.5, 18.5, 7)) if tall else S(n, (1.5, 3.5, 14.5, 12.5, 5), (1.5, 4.5, 18.5, 15.5, 7))
    left = ch == "L"
    pts = [(x0, y1), (x0, y0), (x1, y0), (x1, y1)]
    h = S(n, 5 if ch == "R" else 4, 6)
    x = math.floor((x0 + x1) / 2) - 1.5 + (1 if left else 0)
    y = y1 - h - S(n, 3, 5) if tall else math.floor((y0 + y1) / 2) - (h + 1) // 2 + 0.5
    return [Part(poly(pts, closed=True, r={0: 0.5, 1: r if left else 1, 2: 1 if left else r, 3: 0.5}), name="key", closed=True)] + letter(n, ch, x, y, h, acc=True)


for _side, _ch in (("Left", "L"), ("Right", "R")):
    glyph(f"{_side}Stick", f"the {_side.lower()} stick of a game controller", styles=RA, offcentre=True)(lambda n, ch=_ch: stick(n, ch))
    glyph(f"Trigger{_side}", f"the {_side.lower()} trigger of a game controller", styles=RA, offcentre=True)(lambda n, ch=_ch: shoulder(n, ch, True))
    glyph(f"Bumper{_side}", f"the {_side.lower()} bumper of a game controller", styles=RA, offcentre=True)(lambda n, ch=_ch: shoulder(n, ch, False))


@glyph("Dpad", "the direction pad of a game controller", styles=("regular", "filled", "accent"), offcentre=True)
def dpad(n):
    a, b, c, d = S(n, (1.5, 5.5, 10.5, 14.5), (1.5, 6.5, 13.5, 18.5))
    pts = [(b, a), (c, a), (c, b), (d, b), (d, c), (c, c), (c, d), (b, d), (b, c), (a, c), (a, b), (b, b)]
    m, k = n / 2, 1
    return [Part(poly(pts, closed=True, r={i: 0.5 for i in (0, 1, 3, 4, 6, 7, 9, 10)}), name="pad", fill=True, closed=True),
            Part(rrect(m - k, m - k, m + k, m + k, 0), role="solid", inner=True, acc=True, name="centre")]


def receiver(x0, y0, m, room=True):
    """A telephone receiver in a box of m px, open to the upper right: a grip whose two ends turn inwards."""
    e, s = {6: (3, 3), 8: (3, 3), 10: (4, 4)}[m]               # the size of an end, and where the back of the grip leaves it
    q = e - 1.5
    p = Path().M(x0, y0 + s).V(y0 + 1).A(1, x0 + 1, y0).H(x0 + e - 1).A(1, x0 + e, y0 + 1).V(y0 + q).A(1.5, x0 + q, y0 + e).L(x0 + m - e, y0 + m - q)
    p.A(1.5, x0 + m - q, y0 + m - e).H(x0 + m - 1).A(1, x0 + m, y0 + m - e + 1).V(y0 + m - 1).A(1, x0 + m - 1, y0 + m).H(x0 + m - s).Z()
    clear = [Part(rrect(x0 - 1, y0 - 1, x0 + m + 1, y0 + m + 1, 0), role="solid", hole=True, name="clear")] if room else []
    return clear + [Part(p.s(), role="solid", acc=True, name="receiver")]


def wifi_call(n, level):
    """A receiver at the lower left and the waves of a Wi-Fi signal that go out from it, one for each step of the signal."""
    m, x, y, waves = S(n, (8, 7, 9, (3.5, 5.5, 7.5)), (10, 10, 10, (4.5, 6.5, 8.5)))
    out = receiver(1, n - 1 - m, m, room=False)
    source = rrect(x - 1, y - 1, x + 1, y, 0) if level == 0 else circle(x, y, 1)      # the middle of the waves; a dash at level 0, as in the Wi-Fi symbols
    return out + [Part(source, role="solid", name="source")] + [Part(Path().M(x, y - w).A(w, x + w, y).s(), name=f"wave{i}") for i, w in enumerate(waves[:max(level - 1, 0)])]


for _mob in ("", "Mob"):
    _where = ", on a phone" if _mob else ""
    if _mob:
        glyph("MobWifiCallBars", "the signal of the network that Wi-Fi calls use, as bars, with a telephone receiver, on a phone", styles=RA, offcentre=True)(lambda n: raw("WifiCallBars", n, acc=True))
    else:
        glyph("WifiCallBars", "the signal of the network that Wi-Fi calls use, as bars, with a telephone receiver", styles=RA, offcentre=True)(lambda n: receiver(1, 1, S(n, 6, 8), room=False) + [
            Part(rrect(1 + i * S(n, 3, 4), n - 1 - h, 3 + i * S(n, 3, 4), n - 1, 0), role="solid", name=f"bar{i}") for i, h in enumerate(S(n, (3, 5, 7, 11, 14), (4, 6, 9, 14, 18)))])
    for _i in range(5):
        if _mob:
            glyph(f"MobWifiCall{_i}", f"calls over Wi-Fi, signal {_i} of 4: a receiver and only the waves that are reached, in register with level 4, a dash at level 0 (the same drawing in the status area of a phone)", styles=RA, offcentre=True, small=_i < 4)(lambda n, i=_i: raw(f"WifiCall{i}", n, acc=True))
        else:
            glyph(f"WifiCall{_i}", f"calls over Wi-Fi, signal {_i} of 4: a receiver and only the waves that are reached, in register with level 4, a dash at level 0", styles=RA, offcentre=True, small=_i < 4)(lambda n, i=_i: wifi_call(n, i))




# ---------------------------------------------------------------- batch: 12 px badges, resizing, SIM cards, calls, word editing
def small_mark(n, kind):
    """A mark for a badge of 12 px, in the middle of the grid."""
    m = mid(n)
    k = S(n, 3, 4)
    if kind == "sync":
        return [Part(poly([(m - k - 1, m - 1), (m - k - 1, m - 3), (m + k, m - 3)]), name="over", join=("h1",)), Part(poly([(m + k - 2, m - 5), (m + k, m - 3), (m + k - 2, m - 1)]), name="h1", join=("over",)),
                Part(poly([(m + k + 1, m + 1), (m + k + 1, m + 3), (m - k, m + 3)]), name="under", join=("h2",)), Part(poly([(m - k + 2, m + 1), (m - k, m + 3), (m - k + 2, m + 5)]), name="h2", join=("under",))]
    if kind == "bell":
        return [Part(Path().M(m - k, m + k - 1).V(m - 1).A(k, m + k, m - 1).V(m + k - 1).s(), name="bell", join=("rim",)),
                Part(Path().M(m - k - 1, m + k - 1).H(m + k + 1).s(), name="rim", join=("bell",)), Part(rrect(m - 1.5, m + k + 0.5, m + 1.5, m + k + 1.5, 0.5), role="solid", name="clapper")]
    if kind == "asterisk":
        return [Part(Path().M(m, m - k - 1).V(m + k + 1).s(), name="v", join=("d1", "d2")), Part(poly([(m - k, m - S(n, 2, 2)), (m + k, m + S(n, 2, 2))]), name="d1", join=("v", "d2")),
                Part(poly([(m + k, m - S(n, 2, 2)), (m - k, m + S(n, 2, 2))]), name="d2", join=("v", "d1"))]
    if kind == "x":
        return [Part(poly([(m - k, m - k), (m + k, m + k)]), name="d1", join=("d2",)), Part(poly([(m + k, m - k), (m - k, m + k)]), name="d2", join=("d1",))]
    c, q = n / 2, S(n, 5, 6)
    if kind == "ring":
        return [Part(circle(c, c, q - 0.5), name="ring", closed=True)]
    if kind == "disc":
        return [Part(circle(c, c, q), role="solid", name="disc")]
    if kind == "bang":
        return [Part(Path().M(m, c - q + 0.5).V(c + q - 2.5).s(), name="bang"), px(m, c + q - 0.5, name="point")]
    if kind == "mail":
        h = q - 1.5
        return [Part(rrect(m - q, c - h, m + q, c + h, 0.5), name="body", closed=True, join=("flap",)),
                Part(poly([(m - q + 1, c - h + 1), (m, c - h + q), (m + q - 1, c - h + 1)]), name="flap", join=("body",))]
    if kind == "pause":
        return [Part(rrect(c - S(n, 4, 5), c - q, c - S(n, 1, 1), c + q, 0), role="solid", name="p0"), Part(rrect(c + S(n, 1, 1), c - q, c + S(n, 4, 5), c + q, 0), role="solid", name="p1")]
    if kind == "play":
        return [Part(poly([(c - q + 2, c - q), (c + q - 0.5, c), (c - q + 2, c + q)], closed=True), role="solid", name="play")]
    if kind == "minus":
        return [Part(circle(c, c, q), role="solid", name="disc"), Part(rrect(c - S(n, 3, 4), c - 1, c + S(n, 3, 4), c + 1, 0), role="solid", hole=True, name="bar")]
    x0, x1, y0, y1 = c - q + 0.5, c + q - 0.5, c - q + 0.5, c + q - 0.5      # shield
    return [Part(Path().M(x0, y0).H(x1).V(c + 0.5).C(x1, c + q * 0.6, c + q * 0.45, c + q * 0.85, c, y1).C(c - q * 0.45, c + q * 0.85, x0, c + q * 0.6, x0, c + 0.5).Z().s(), name="shield", closed=True)]


for _name, _kind, _say in (("SyncBadge12", "sync", "syncing"), ("RingerBadge12", "bell", "an alarm"), ("AsteriskBadge12", "asterisk", "something new"), ("ErrorBadge12", "x", "an error"),
                           ("CircleRingBadge12", "ring", "a ring"), ("CircleFillBadge12", "disc", "a disc"), ("ImportantBadge12", "bang", "important"), ("MailBadge12", "mail", "new mail"),
                           ("PauseBadge12", "pause", "paused"), ("PlayBadge12", "play", "playing"), ("QuietHoursBadge12", "minus", "do not disturb"), ("DefenderBadge12", "shield", "protected")):
    glyph(_name, f"a badge of 12 px: {_say}", styles=R, small=True, offcentre=True)(lambda n, k=_kind: small_mark(n, k))


# ---- resizing. A tile in the frame of the largest size, and the arrow of the finger that resizes it.
def tile_size(n, w, h):
    a, b = S(n, (3, 13), (3, 17))
    span = S(n, {1: 3, 2: 5, 3: 10}, {1: 4, 2: 7, 3: 14})
    return [Part(rrect(a - 1.5, a - 1.5, b + 1.5, b + 1.5, 0.5), name="frame", closed=True), Part(rrect(a, a, a + span[w], a + span[h], 0), role="solid", acc=True, name="tile")]


for _name, _w, _h in (("Small", 1, 1), ("Medium", 2, 2), ("Wide", 3, 2), ("Tall", 2, 3), ("Large", 3, 3)):
    glyph(f"ResizeMouse{_name}", f"make the tile {_name.lower()}", styles=RA, offcentre=True)(lambda n, w=_w, h=_h: tile_size(n, w, h))


def pointer(ax, ay, bx, by, k, i=0):
    """An arrow from a to b along an axis or a 45-degree line; its head has arms of k."""
    dx, dy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)
    if dx and dy:
        pts = [(bx - dx * k, by), (bx, by), (bx, by - dy * k)]
    elif dx:
        pts = [(bx - dx * k, by - k), (bx, by), (bx - dx * k, by + k)]
    else:
        pts = [(bx - k, by - dy * k), (bx, by), (bx + k, by - dy * k)]
    s, h = f"arrow{i}", f"head{i}"
    return [Part(poly([(ax, ay), (bx, by)]), acc=True, name=s, join=(h,)), Part(poly(pts), acc=True, name=h, join=(s,))]


def touch_size(n, kind):
    e, k = n - 1.5, S(n, 3, 4)
    if kind == "larger":
        q = S(n, 6.5, 8.5)
        return [Part(rrect(1.5, 1.5, q, q, 0.5), name="tile", closed=True)] + pointer(q + 2, q + 2, e, e, k) + [px(e, e, acc=True, name="tip", join=("arrow0", "head0"))]
    if kind == "smaller":
        q = S(n, 6.5, 8.5)
        return [Part(rrect(1.5, 1.5, q, q, 0.5), name="tile", closed=True)] + pointer(e, e, q + 2, q + 2, k)
    q = S(n, 5.5, 7.5)
    if kind == "narrower":
        return [Part(rrect(1.5, 1.5, q, e, 0.5), name="tile", closed=True)] + pointer(e, mid(n), q + 2, mid(n), k)
    return [Part(rrect(1.5, 1.5, e, q, 0.5), name="tile", closed=True)] + pointer(mid(n), e, mid(n), q + 2, k)


for _name, _say in (("Larger", "make the tile larger with a finger"), ("Smaller", "make the tile smaller with a finger"), ("Narrower", "make the tile narrower with a finger"), ("Shorter", "make the tile shorter with a finger")):
    glyph(f"ResizeTouch{_name}", _say, styles=RA, offcentre=True)(lambda n, k=_name.lower(): touch_size(n, k))


def dots(pts, w=2):
    return [Part(rrect(x, y, x + w, y + w, 0), role="solid", name=f"dot{i}") for i, (x, y) in enumerate(pts)]


glyph("GripperTool", "a grip to drag a toolbar by (two columns of dots)", styles=R, offcentre=True)(
    lambda n: dots([(x, y) for x in S(n, (5, 9), (6, 12)) for y in S(n, (1, 5, 9, 13), (1, 6, 12, 17))]))
glyph("GripperBarHorizontal", "a grip between two panes, one over the other", styles=R, offcentre=True)(lambda n: [Part(Path().M(1.5, y).H(n - 1.5).s(), name=f"bar{y}") for y in S(n, (6.5, 9.5), (8.5, 11.5))])
glyph("GripperBarVertical", "a grip between two panes, side by side", styles=R, offcentre=True)(lambda n: [Part(Path().M(x, 1.5).V(n - 1.5).s(), name=f"bar{x}") for x in S(n, (6.5, 9.5), (8.5, 11.5))])
glyph("GripperResize", "the grip in the corner of a window", styles=R, offcentre=True)(
    lambda n: dots([(x, y) for i, x in enumerate(S(n, (1, 5, 9, 13), (1, 6, 11, 16))) for j, y in enumerate(S(n, (1, 5, 9, 13), (1, 6, 11, 16))) if i + j >= 3], S(n, 2, 3)))
for _base in ("GripperResize", "ResizeMouseMedium", "ResizeMouseSmall", "ResizeMouseTall", "ResizeTouchNarrower"):
    mirrored(f"{_base}Mirrored", _base)


# ---- SIM cards
def sim(n, inside="chip", dx=0, dy=0):
    x0, y0, x1, y1, q = S(n, (3.5, 1.5, 12.5, 14.5, 3), (4.5, 1.5, 15.5, 18.5, 4))
    x0, x1, y0, y1 = x0 + dx, x1 + dx, y0 + dy, y1 + dy
    out = [Part(poly([(x0, y0), (x1 - q, y0), (x1, y0 + q), (x1, y1), (x0, y1)], closed=True, r={0: 0.5, 3: 0.5, 4: 0.5}), name="card", fill=True, closed=True)]
    if inside == "chip":
        a, b, c, d = S(n, (6, 8, 10, 12), (7, 10, 13, 16))
        return out + [Part(rrect(a + dx, b + dy, c + dx, d + dy, 0), role="solid", inner=True, acc=True, name="chip")]
    cx = (x0 + x1) / 2
    if inside == "e":                                         # a square letter, so that its opening stays clear
        (a, b), w, h, k = S(n, ((6.5, 6.5), 3, 5, 3), ((7.5, 7.5), 5, 6, 3))
        a, b = a + dx, b + dy
        return out + [Part(poly([(a, b), (a + w, b), (a + w, b + k), (a, b + k)], closed=True, r={0: 0.5, 1: 0.5}), inner=True, acc=True, name="e", closed=True, join=("lip",)),
                      Part(poly([(a, b + k), (a, b + h), (a + w, b + h)], r={1: 0.5}), inner=True, acc=True, name="lip", join=("e",))]
    x, y, h = math.floor(cx) - 0.5, S(n, 5.5, 6.5) + dy, S(n, 6, 8)
    if inside == "1":
        return out + [Part(poly([(x - 1, y + 2), (x + 1, y), (x + 1, y + h)]), acc=True, name="one", join=("tip",)), px(x + 1, y, acc=True, name="tip", join=("one",))]
    return out + [Part(poly([(x - 1, y), (x + 2, y), (x + 2, y + h // 2), (x - 1, y + h // 2), (x - 1, y + h), (x + 2, y + h)]), acc=True, name="two")]


def plain(parts):
    """The same parts off the accent layer: the mark that is added to them carries the colour."""
    for p in parts:
        p.acc = False
    return parts


def dual_sim(n, which):
    """The card in use in front, with its number, and the other one behind it."""
    q = S(n, 2, 2)
    x0, y0, x1, y1 = S(n, (3.5, 1.5, 12.5, 14.5), (4.5, 1.5, 15.5, 18.5))
    front = sim(n, str(which), dx=-q)
    k = S(n, 3, 4)
    return front + [Part(poly([(x1 - k + 1, y0), (x1 + 1, y0 + k), (x1 + 1, y1)]), name="behind")]


for _head in ("SIM", "MobSIM"):
    _where = " in the phone" if _head != "SIM" else ""
    if _where:
        for _k in ("Error", "Missing", "Lock"):
            glyph(f"MobSIM{_k}", {"Error": "a fault of the SIM card in the phone", "Missing": "no SIM card in the phone", "Lock": "the SIM card in the phone is locked"}[_k], styles=RA, offcentre=True)(
                lambda n, k=_k: raw(f"SIM{k}", n, acc=True))
    else:
        glyph("SIMError", "a fault of the SIM card", styles=RA, offcentre=True)(lambda n: cut_back(plain(sim(n)), badge(n, "bang")))
        glyph("SIMMissing", "no SIM card", styles=RA, offcentre=True)(lambda n: struck(sim(n, "none")[:1], n))
        glyph("SIMLock", "the SIM card is locked", styles=RA, offcentre=True)(lambda n: cut_back(sim(n), badge(n, "lock")))
glyph("eSIM", "an eSIM (a SIM card with the letter e)", styles=RA, offcentre=True)(lambda n: sim(n, "e"))
glyph("eSIMNoProfile", "an eSIM with no profile", styles=RA, offcentre=True)(lambda n: cut_back(sim(n, "e")[:1] + [Part(p.d, name="dash" + p.name) for p in e_dashes(n)], badge(n, "x")))
glyph("eSIMLocked", "an eSIM that is locked", styles=RA, offcentre=True)(lambda n: cut_back(e_small(n), badge(n, "lock")))
glyph("eSIMBusy", "an eSIM that is at work", styles=RA, offcentre=True)(lambda n: cut_back(e_small(n), badge(n, "clock")))


def e_small(n):
    """The eSIM with its letter higher, clear of a badge."""
    return sim(n, "none")[:1] + [Part(p.d, name=p.name, closed=p.closed, join=p.join) for p in sim(n, "e", dx=-1, dy=-3)[1:]]


def e_dashes(n):
    return [Part(Path().M(S(n, 6.5, 7.5), S(n, 6.5, 7.5)).H(S(n, 9.5, 12.5)).s(), name="line")]


for _k, _say in (("", "an eSIM"), ("NoProfile", "an eSIM with no profile"), ("Locked", "an eSIM that is locked"), ("Busy", "an eSIM that is at work")):
    glyph(f"MobeSIM{_k}", f"{_say}, in the phone", styles=RA, offcentre=True)(lambda n, k=_k: raw(f"eSIM{k}", n, acc=True))
for _i in (1, 2):
    glyph(f"StatusDualSIM{_i}", f"two SIM cards, card {_i} in use", styles=RA, offcentre=True)(lambda n, i=_i: dual_sim(n, i))
    glyph(f"StatusDualSIM{_i}VPN", f"two SIM cards, card {_i} in use, with a virtual private network", styles=RA, offcentre=True)(
        lambda n, i=_i: cut_back(plain(dual_sim(n, i)), badge(n, "shield")))


# ---- calls: the receiver at the lower left, what happens to the call at the upper right
def call(n, *more, m=0):
    m = m or S(n, 8, 10)
    p = receiver(1, n - 1 - m, m, room=False)
    for part in p:
        part.acc = False
    return p + [q for part in more for q in part]


def call_arrow(n, way):
    a, b, k = S(n, (9.5, 14.5, 3), (11.5, 18.5, 4))
    t = 1.5
    lo = t + (b - a)
    m = S(n, 4.5, 5.5)
    tip = lambda x, y: [px(x, y, acc=True, name="tip", join=("arrow0", "head0"))]
    return {"in": pointer(b, t, a, lo, k) + tip(a, lo), "out": pointer(a, lo, b, t, k) + tip(b, t), "right": pointer(S(n, 5.5, 7.5), m, n - 1.5, m, S(n, 3, 4)), "left": pointer(n - 1.5, m, S(n, 5.5, 7.5), m, S(n, 3, 4))}[way]


def globe_badge(n):
    """A globe: a ring, its equator and one meridian, each on whole pixels."""
    m = S(n, 7, 9)
    a, b = n - 1 - m, n - 1
    c = (a + b) / 2
    return [Part(circle(c, c, m / 2 - 0.5), name="globe", closed=True, join=("lines",)), Part(Path().M(a + 0.5, c).H(b - 0.5).M(c, a + 0.5).V(b - 0.5).s(), name="lines", join=("globe",))]


def roaming_mark(n):
    """The triangle that a phone shows while it roams; it is its own mirror image, as a letter is not."""
    m = S(n, 5, 7)
    a, b = n - 1 - m, n - 1
    return [Part(poly([((a + b) / 2, a), (b, b), (a, b)], closed=True), role="solid", name="roaming")]


def resting(n, y, acc=True):
    """The receiver lying down: a call that has ended."""
    x0, x1 = 1, n - 1
    q, h = S(n, 4, 5), S(n, 5, 6)
    t = S(n, 2, 2)
    return [Part(Path().M(x0, y + h).V(y + 2).C(x0 + q, y - t + 1, x1 - q, y - t + 1, x1, y + 2).V(y + h).H(x1 - q).V(y + h - 2).C(x1 - q - 1, y + h - 3, x0 + q + 1, y + h - 3, x0 + q, y + h - 2).V(y + h).Z().s(), role="solid", acc=acc, name="receiver")]


glyph("HangUp", "end the call (the receiver laid down)", styles=RA, offcentre=True)(
    lambda n: [Part(S(n, Path().M(1.5, 11).V(8.5).A(8.54, 14.5, 8.5).V(11).A(0.5, 14, 11.5).H(11.5).A(1, 10.5, 10.5).V(9.5).H(5.5).V(10.5).A(1, 4.5, 11.5).H(2).A(0.5, 1.5, 11).Z().s(),
                      Path().M(1.5, 14).V(10.5).A(11.03, 18.5, 10.5).V(14).A(0.5, 18, 14.5).H(14.5).A(1, 13.5, 13.5).V(11.5).H(6.5).V(13.5).A(1, 5.5, 14.5).H(2).A(0.5, 1.5, 14).Z().s()), acc=True, name="receiver", closed=True)])
glyph("DeclineCall", "decline the call (the receiver laid down, under a cross)", styles=RA, offcentre=True)(
    lambda n: resting(n, S(n, 10, 13), acc=False) + [Part(Path().M(a, 1.5).L(b, 1.5 + b - a).M(b, 1.5).L(a, 1.5 + b - a).s(), acc=True, name="x") for a, b in [S(n, (5.5, 10.5), (6.5, 13.5))]])
glyph("IncomingCall", "a call that comes in", styles=RA, offcentre=True)(lambda n: call(n, call_arrow(n, "in")))
glyph("ForwardCall", "pass the call on", styles=RA, offcentre=True)(lambda n: call(n, call_arrow(n, "out")))
glyph("CallForwarding", "calls are passed on", styles=RA, offcentre=True)(lambda n: call(n, call_arrow(n, "right")))
glyph("CallForwardInternational", "calls are passed on abroad", styles=RA, offcentre=True)(lambda n: call(n, pointer(S(n, 5.5, 7.5), S(n, 3.5, 4.5), n - 1.5, S(n, 3.5, 4.5), S(n, 2, 3)), globe_badge(n), m=S(n, 6, 8)))
glyph("CallForwardRoaming", "calls are passed on while roaming", styles=RA, offcentre=True)(lambda n: cut_back(call(n, call_arrow(n, "right")), roaming_mark(n)))
glyph("MobCallForwarding", "calls to the phone are passed on", styles=RA, offcentre=True)(lambda n: raw("CallForwarding", n, acc=True))
for _base in ("CallForwarding", "CallForwardInternational", "CallForwardRoaming", "MobCallForwarding"):
    mirrored(f"{_base}Mirrored", _base)
glyph("ReturnToCall", "go back to the call", styles=RA, offcentre=True)(lambda n: call(n, call_arrow(n, "left")))
glyph("VoiceCall", "a voice call (a receiver and sound)", styles=RA, offcentre=True)(
    lambda n: call(n, [Part(Path().M(x, a).V(b).s(), acc=True, name=f"sound{x}") for x, a, b in S(n, ((8.5, 4.5, 5.5), (10.5, 2.5, 7.5), (12.5, 1.5, 8.5), (14.5, 3.5, 6.5)), ((12.5, 5.5, 7.5), (14.5, 2.5, 10.5), (16.5, 1.5, 11.5), (18.5, 4.5, 8.5)))]))
glyph("PrivateCall", "a private call", styles=RA, offcentre=True)(lambda n: call(n, lock_at(n)))
glyph("CallControl", "the controls of a call (a receiver and keys)", styles=RA, offcentre=True)(
    lambda n: call(n, [Part(rrect(x, y, x + S(n, 1, 2), y + S(n, 1, 2), 0), role="solid", acc=True, name=f"key{x}{y}") for x in S(n, (10, 12, 14), (11, 14, 17)) for y in S(n, (1, 3, 5), (1, 4, 7))]))


def lock_at(n):
    x0, y0, x1, y1 = S(n, (9.5, 4.5, 14.5, 8.5), (12.5, 5.5, 18.5, 10.5))
    c, w = (x0 + x1) / 2, S(n, 1.5, 2)
    return [Part(rrect(x0, y0, x1, y1, 0.5), acc=True, name="case", closed=True, join=("bow",)), Part(Path().M(c - w, y0).V(1.5 + w).A(w, c + w, 1.5 + w).V(y0).s(), acc=True, name="bow", join=("case",))]


@glyph("MergeCall", "join two calls into one", styles=RA, offcentre=True)
def merge_call(n):
    a, c, d, k = S(n, (1.5, 7.5, 13.5, 3), (1.5, 9.5, 17.5, 4))
    y = S(n, 8.5, 10.5)
    q = c - a
    return [Part(poly([(a, y + q), (c, y), (c, 1.5)]), acc=True, name="one", join=("two", "head")), Part(poly([(d, y + q), (c, y)]), acc=False, name="two", join=("one",)),
            Part(poly([(c - k, 1.5 + k), (c, 1.5), (c + k, 1.5 + k)]), acc=True, name="head", join=("one",))]


glyph("PhoneBook", "the phone book (a book with a receiver)", styles=RA, offcentre=True)(
    lambda n: [Part(rrect(*S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), 0.5), name="book", closed=True)] + receiver(*S(n, (5, 5, 6), (6, 6, 8)), room=False)
    + [Part(rrect(S(n, 1, 2), y, S(n, 2, 3), y + 1, 0), role="solid", name=f"ring{y}", join=("book",)) for y in S(n, (4, 8, 11), (5, 10, 14))])
glyph("VideoChat", "a video chat (a camera in a speech bubble)", styles=RA, offcentre=True)(
    lambda n: raw("Comment", n) + [Part(rrect(*S(n, (4, 5, 9, 9), (5, 6, 11, 11)), 0), role="solid", acc=True, name="camera"),
                                   Part(poly(S(n, [(10, 7), (12, 5), (12, 9)], [(12, 8.5), (15, 5.5), (15, 11.5)]), closed=True), role="solid", acc=True, name="lens")])


# ---- words. A word is a box, solid in the Fill symbols; what is done to it is the accent.
def word(x0, y0, x1, y1, full, name="word"):
    return Part(rrect(x0, y0, x1, y1, 0), role="solid", name=name) if full else Part(rrect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, 0.5), name=name, closed=True)


def ab(n, x, base):
    """The letters a and b, small, on a base line: a word."""
    q, up = S(n, 1.5, 2), S(n, 6.5, 7.5)
    w, cy = 2 * q + 1, base - q - 0.5
    b = x + w + 1
    return [Part(rrect(x + 0.5, cy - q, x + w - 0.5, cy + q, 0.5), name="a", closed=True, join=("astem",)), Part(rrect(x + w - 1, base - w, x + w, base, 0), role="solid", name="astem", join=("a",)),
            Part(rrect(b + 0.5, cy - q, b + w - 0.5, cy + q, 0.5), name="b", closed=True, join=("bstem",)), Part(rrect(b, base - up - 0.5, b + 1, base, 0), role="solid", name="bstem", join=("b",))]


def cross(a, b, c, d):
    return [Part(Path().M(a, b).L(c, d).M(c, b).L(a, d).s(), acc=True, name="x")]


def words(n, what, full):
    k = S(n, 2, 3)
    m = mid(n)
    if what == "delete" and not full:
        return ab(n, *S(n, (1, 11), (1, 13))) + cross(*S(n, (11.5, 7.5, 14.5, 10.5), (14.5, 8.5, 18.5, 12.5)))
    if what == "delete":
        return [word(*S(n, (1, 6, 8, 9), (1, 8, 12, 12)), full)] + cross(*S(n, (10.5, 5.5, 14.5, 9.5), (14.5, 7.5, 18.5, 11.5)))
    if what == "over" and not full:                            # the arrow passes over the word and comes down on its place
        a, b, y, h, k = S(n, (2.5, 12.5, 1.5, 6.5, 2), (1.5, 16.5, 1.5, 7.5, 2))
        return ab(n, *S(n, (3, 15), (4, 18))) + [Part(poly([(a, h), (a, y), (b, y), (b, h)], r={1: 1, 2: 1}), acc=True, name="over", join=("head",)), Part(poly([(b - k, h - k), (b, h), (b + k, h - k)]), acc=True, name="head", join=("over",))]
    if what == "lines":
        return [word(1, y, S(n, 8, 10), y + S(n, 4, 5), full, f"line{y}") for y in S(n, (1, 6, 11), (1, 7, 14))] + cross(*S(n, (10.5, 5.5, 14.5, 9.5), (12.5, 6.5, 18.5, 12.5)))
    if what == "insert":
        a, b = S(n, (6, 9), (8, 11))
        y0, y1 = S(n, (2, 8), (2, 9))
        return [word(1, y0, a, y1, full, "w0"), word(b, y0, n - 1, y1, full, "w1")] + pointer(m, n - 1.5, m, y1 + 1.5, S(n, 2, 3))
    if what == "join":
        a, b, y0, y1 = S(n, (6, 10, 3, 7 - full), (8, 12, 3, 7))
        y, k = S(n, 10.5, 12.5), S(n, 2, 3)                    # the two words, and an arrow from each to the other
        return [word(1, y0, a, y1, full, "w0"), word(b, y0, n - 1, y1, full, "w1")] + pointer(1.5, y, a + 0.5, y, k, 0) + pointer(n - 1.5, y, b - 0.5, y, k, 1)
    if what in ("over", "korean"):
        if what == "over":                                      # the letters are cut out of the word
            letters = ab(n, *S(n, (3, 14), (4, 18)))
            for p in letters:
                p.hole = True
            y0 = S(n, 6, 9)
            return [word(1, y0, n - 1, n - 1, full)] + letters + pointer(m, 1.5, m, y0 - 1.5, S(n, 2, 3))
        y0, y1 = S(n, (9, 15), (12, 19))
        out = [word(1, y0, n - 1, y1, full)]
        r = S(n, 1.5, 2.5)                                      # a round Korean letter and its upright, coming down on the word
        return out + pointer(S(n, 4.5, 5.5), 1.5, S(n, 4.5, 5.5), y0 - 1.5, S(n, 2, 3)) + [Part(circle(12, 4, r) if n == 20 else rrect(8.5, 2.5, 11.5, 5.5, 1), name="ieung", closed=True),
                                                                                    Part(Path().M(S(n, 13.5, 17.5), 1.5).V(S(n, 7.5, 9.5)).s(), name="i")]
    y = S(n, 11.5, 14.5)                                      # a new line under the word
    return [word(1, 1, n - 1, S(n, 6, 7), full), Part(poly([(n - 1.5, S(n, 8.5, 9.5)), (n - 1.5, y), (S(n, 3.5, 4.5), y)]), acc=True, name="turn", join=("head",)),
            Part(poly([(S(n, 6.5, 8.5), y - S(n, 3, 4)), (S(n, 3.5, 4.5), y), (S(n, 6.5, 8.5), y + S(n, 3, 4))]), acc=True, name="head", join=("turn",))]


for _name, _what, _say in (("DeleteWord", "delete", "delete the word"), ("DeleteLines", "lines", "delete the lines"), ("InstertWords", "insert", "put words in between"), ("JoinWords", "join", "join the words"),
                           ("OverwriteWords", "over", "write over the word"), ("AddNewLine", "new", "start a new line"), ("OverwriteWordsKorean", "korean", "write over the word, in Korean")):
    glyph(_name, _say, styles=RA, offcentre=True)(lambda n, w=_what: words(n, w, False))
    glyph("OverwriteWordsFillKorean" if _what == "korean" else f"{_name}Fill", f"{_say}, solid", styles=RA, offcentre=True)(lambda n, w=_what: words(n, w, True))


# ---- handwriting: the stroke of the pen over a line of text
def gesture(n, what):
    y = {"join": S(n, 10.5, 12.5), "insert": S(n, 6.5, 7.5), "split": S(n, 7.5, 9.5)}.get(what, S(n, 8.5, 10.5))
    m, e = mid(n), n - 1.5
    a, b = S(n, (5.5, 9.5), (7.5, 11.5))
    line = lambda u, v, i=0: Part(Path().M(u, y).H(v).s(), name=f"text{i}")
    if what == "join":
        return [line(1.5, a - 1), line(b + 1, e, 1), Part(arc(m, y - S(n, 1, 1), S(n, 4, 5), 180, 360), acc=True, name="pen")]
    if what == "insert":
        k = S(n, 4, 5)
        return [line(1.5, a - 2), line(b + 2, e, 1), Part(poly([(m - k + 1, y + k), (m, y + 1), (m + k - 1, y + k)]), acc=True, name="pen")]
    if what == "strike":
        a, k, v = S(n, (4.5, 3, 3), (4.5, 5, 5))               # a letter, open where the stroke goes through it
        hi, lo = m - 2, m + 2
        return [Part(poly([(a, hi), (a, hi - v), (a + k, hi - v + k), (a + 2 * k, hi - v), (a + 2 * k, hi)]), name="top", join=("c0", "c1")), px(a, hi - v, name="c0", join=("top",)), px(a + 2 * k, hi - v, name="c1", join=("top",)),
                Part(Path().M(a, lo).V(lo + v).M(a + 2 * k, lo).V(lo + v).s(), name="legs"), Part(Path().M(1.5, m).H(e).s(), acc=True, name="pen")]
    if what == "scratch":
        x, y, k, ends = S(n, (4.5, 8.5, 2, ((1, 3), (12, 15))), (5.5, 10.5, 3, ((1, 4), (16, 19))))      # to and fro over the text
        more = [Part(Path().M(1.5, v).H(w).s(), name=f"line{v}") for v, w in S(n, ((3.5, e), (12.5, 9.5)), ((4.5, e), (15.5, 11.5)))]
        return more + [Part(Path().M(u + 0.5, m).H(v - 0.5).s(), name=f"text{u}") for u, v in ends] + [Part(poly([(x + k * i, y - k * (i % 2)) for i in range(4)]), acc=True, name="pen")]
    if what == "split":
        return [line(1.5, m - 3), line(m + 3, 2 * m - 1.5, 1), Part(Path().M(m, S(n, 2.5, 3.5)).V(S(n, 12.5, 15.5)).s(), acc=True, name="pen")]
    if what == "newline":
        q = S(n, 5.5, 7.5)
        return [Part(Path().M(1.5, 2.5).H(e).s(), name="text"), Part(poly([(e - 1, S(n, 5.5, 6.5)), (e - 1, S(n, 10.5, 13.5)), (S(n, 2.5, 3.5), S(n, 10.5, 13.5))]), acc=True, name="turn", join=("head",)),
                Part(poly([(S(n, 5.5, 7.5), S(n, 7.5, 9.5)), (S(n, 2.5, 3.5), S(n, 10.5, 13.5)), (S(n, 5.5, 7.5), S(n, 13.5, 17.5))]), acc=True, name="head", join=("turn",))]
    a, b = S(n, (4.5, 11.5), (5.5, 14.5))                      # overwrite: the pen goes over a letter
    k, u, v = S(n, (5, 6, 11), (6, 8, 13))
    return [Part(Path().M(m - k, 1.5).H(m + k).s(), name="top", join=("s0",)), Part(Path().M(m, 1.5).V(u - 0.5).s(), name="s0", join=("top",)), Part(Path().M(m, v + 0.5).V(e).s(), name="s1"),
            *pointer(b, a, a - 1, b + 1, S(n, 2, 3)), px(a - 1, b + 1, acc=True, name="tip", join=("arrow0", "head0"))]


for _name, _what, _say in (("Join", "join", "join two words"), ("Insert", "insert", "put a word in"), ("StrikeThrough", "strike", "strike a word through"), ("ScratchOut", "scratch", "scratch a word out"),
                           ("Split", "split", "split a word"), ("NewLine", "newline", "start a new line"), ("Overwrite", "overwrite", "write over a letter")):
    glyph(f"HWP{_name}", f"handwriting: {_say} (the pen stroke over the text)", styles=RA, offcentre=True)(lambda n, w=_what: gesture(n, w))




# ---------------------------------------------------------------- batch: keys, punctuation, toggles and marks, media, text
def bar_h(x0, x1, y, name, acc=False, **kw):
    return Part(Path().M(x0, y).H(x1).s(), name=name, acc=acc, **kw)


def bar_v(x, y0, y1, name, acc=False, **kw):
    return Part(Path().M(x, y0).V(y1).s(), name=name, acc=acc, **kw)


def arrow_time(n, step):
    """The arrow key held down: the arrow, and a dot under it for each step."""
    m, k = S(n, 5.5, 7.5) if step else mid(n), S(n, 4, 5)
    out = pointer(1.5, m, n - 1.5, m, k)
    y, w = S(n, 12, 15), 2
    return out + [Part(rrect(x, y, x + w, y + w, 0), role="solid", name=f"step{i}") for i, x in enumerate(S(n, (1, 5, 9, 13), (1, 6, 12, 17))[:step])]


for _i in range(5):
    glyph(f"RightArrowKeyTime{_i}", f"the right arrow key, held for step {_i} of 4", styles=RA, offcentre=True)(lambda n, i=_i: arrow_time(n, i))
glyph("LeftArrowKeyTime0", "the left arrow key, held for step 0 of 4", styles=RA, offcentre=True)(flipped(lambda n: arrow_time(n, 0)))


def shift_arrow(n, bar=False, down=False):
    """The outlined arrow of a shift key."""
    m, a = mid(n), 1.5
    s, h, e = S(n, (2, 6, 13.5), (3, 8, 17.5))
    e += down - S(n, 3, 3) * bar
    f = (lambda x, y: (x, n - y)) if down else (lambda x, y: (x, y))
    pts = [f(*p) for p in ((m, a), (m + h, a + h), (m + s, a + h), (m + s, e), (m - s, e), (m - s, a + h), (m - h, a + h))]
    out = [Part(poly(pts, closed=True), name="arrow", closed=True, fill=True)] + [px(*pts[i], name=f"tip{i}", join=("arrow",)) for i in (0, 1, 6)]
    return out + ([Part(poly([f(m - s, e + 3), f(m + s, e + 3)]), acc=True, name="lock")] if bar else [])


glyph("UpShiftKey", "the shift key", styles=("regular", "filled"), offcentre=True)(lambda n: shift_arrow(n))
glyph("DownShiftKey", "the shift key, pointing down", styles=("regular", "filled"), offcentre=True)(lambda n: shift_arrow(n, down=True))
glyph("UpArrowShiftKey", "the shift key, locked (caps lock)", styles=RFA, offcentre=True)(lambda n: shift_arrow(n, bar=True))
glyph("HorizontalTabKey", "the tab key (two arrows, each to a stop)", styles=RA, offcentre=True)(
    lambda n: [bar_v(1.5, 1.5, S(n, 7.5, 9.5), "stop0")] + pointer(n - 1.5, S(n, 4.5, 5.5), 3.5, S(n, 4.5, 5.5), S(n, 2, 3), 0)
    + [bar_v(n - 1.5, S(n, 8.5, 10.5), n - 1.5, "stop1")] + pointer(1.5, S(n, 11.5, 14.5), n - 3.5, S(n, 11.5, 14.5), S(n, 2, 3), 1))
glyph("RevToggleKey", "the key that turns the last letter round (an arrow that turns over a line)", styles=RA, offcentre=True)(
    lambda n: [Part(poly([(1.5, S(n, 8.5, 10.5)), (1.5, S(n, 4.5, 5.5)), (n - 2.5, S(n, 4.5, 5.5))], r={1: 1}), name="over", join=("h1",)),
               Part(poly([(n - 2.5 - S(n, 3, 4), S(n, 1.5, 1.5)), (n - 2.5, S(n, 4.5, 5.5)), (n - 2.5 - S(n, 3, 4), S(n, 7.5, 9.5))]), acc=True, name="h1", join=("over",)), bar_h(S(n, 4.5, 5.5), n - 1.5, S(n, 12.5, 15.5), "letter")])


def enter_key(n, size):
    y, x0, x1, top, k = {"sm": S(n, (9.5, 3.5, 12.5, 5.5, 3), (11.5, 4.5, 15.5, 6.5, 4)), "lg": S(n, (9.5, 1.5, 14.5, 2.5, 5), (11.5, 1.5, 18.5, 2.5, 6))}[size]
    return [Part(poly([(x1, top), (x1, y), (x0, y)]), name="turn", join=("head",)), Part(poly([(x0 + k, y - k), (x0, y), (x0 + k, y + k)]), acc=True, name="head", join=("turn",))]


glyph("ReturnKeySm", "the enter key, small", styles=RA, small=True, offcentre=True)(lambda n: enter_key(n, "sm"))
glyph("ReturnKeyLg", "the enter key, large", styles=RA, offcentre=True)(lambda n: enter_key(n, "lg"))
glyph("ForwardSm", "forward, small", styles=RA, small=True, offcentre=True)(lambda n: pointer(S(n, 3.5, 4.5), mid(n), S(n, 11.5, 14.5), mid(n), S(n, 3, 4)))
glyph("UnderscoreSpace", "the space key", styles=R, offcentre=True)(lambda n: [Part(poly([(1.5, S(n, 6.5, 7.5)), (1.5, S(n, 9.5, 12.5)), (n - 1.5, S(n, 9.5, 12.5)), (n - 1.5, S(n, 6.5, 7.5))]), name="space")])


# ---- punctuation, drawn on a line of text: the capitals of the text stand from y 2 to 13 of 16, or 3 to 16 of 20
def pdot(n, x, y, name="dot"):
    return Part(rrect(x - 1, y - 1, x + 1, y + 1, 0), role="solid", name=name)


def pcomma(n, x, y, name="comma"):
    return [Part(poly([(x - 1, y - 1), (x + 1, y - 1), (x + 1, y + 1), (x - 1, y + 3), (x - 1, y + 1)], closed=True), role="solid", name=name, join=("tip",)), px(x - 0.5, y + 2.5, name="tip", join=(name,))]


def punct(n, k):
    c, t, b = n / 2, S(n, 2, 3), S(n, 13, 16)
    m = c - 0.5
    dot = pdot(n, c, b - 1)
    if k == ".":
        return [dot]
    if k == ",":
        return pcomma(n, c, b - 1)
    if k == ":":
        return [pdot(n, c, t + 4), pdot(n, c, b - 3)]
    if k == ";":
        return [pdot(n, c, t + 5)] + pcomma(n, c, b - 1)
    if k == "!":
        return [bar_v(m, t + 0.5, b - 3.5, "stem"), px(m, b - 0.5, name="dot")]
    if k == "?":
        r, t, b = S(n, (3, 1, 15), (4, 1, 19))
        return [Part(Path().M(m - r, t + 0.5 + r).A(r, m + r, t + 0.5 + r).C(m + r, t + 2.5 + 1.6 * r, m, t + 1.5 + 1.7 * r, m, b - 3.5).s(), name="hook"), px(m, b - 0.5, name="dot")]
    if k == "-":
        return [bar_h(m - S(n, 3, 4), m + S(n, 3, 4), c - 0.5, "dash")]
    if k == "/":
        q = S(n, 5, 6)
        return [Part(poly([(m - q, m + q), (m + q, m - q)]), name="slash")]
    if k == "\\":
        q = S(n, 5, 6)
        return [Part(poly([(m - q, m - q), (m + q, m + q)]), name="slash")]
    if k == "()":
        r, d = S(n, 5.5, 7.5), S(n, 3, 4)
        return [Part(arc(m + 0.5 + S(n, 1, 1.5), c, r, 135, 225), name="open"), Part(arc(m + 0.5 - S(n, 1, 1.5), c, r, 315, 45), name="close")]
    if k == "[]":
        q, w = S(n, 5, 6), S(n, 2, 3)
        return [Part(poly([(m - 1, t + 0.5), (m - 1 - w, t + 0.5), (m - 1 - w, b + 0.5), (m - 1, b + 0.5)]), name="open"), Part(poly([(m + 2, t + 0.5), (m + 2 + w, t + 0.5), (m + 2 + w, b + 0.5), (m + 2, b + 0.5)]), name="close")]
    if k == "@":
        r = S(n, 5.5, 7.5)
        q = S(n, 2, 3)
        return [Part(arc(c, c, r + 1, 60, 0), name="outer", join=("tail",)), Part(circle(c, c, q + 0.5), name="inner", closed=True, join=("tail",)),
                Part(Path().M(c + q + 0.5, c).A((r + 0.5 - q) / 2, c + r + 1, c, sweep=0).s(), name="tail", join=("outer", "inner"))]
    if k == "'":
        return [Part(rrect(c - 1, t, c + 1, t + S(n, 4, 5), 0), role="solid", name="mark")]
    if k == "...":
        return [pdot(n, x, b - 1, f"dot{x}") for x in S(n, (3, 8, 13), (4, 10, 16))]
    raise ValueError(k)


for _name, _k, _say in (("PeriodKey", ".", "the full stop key"), ("CommaKey", ",", "the comma key"), ("PuncKey", "...", "the punctuation key (three dots)"), ("PuncKey0", ":", "the colon key"), ("PuncKey1", ";", "the semicolon key"),
                        ("PuncKey2", "!", "the exclamation mark key"), ("PuncKey3", "?", "the question mark key"), ("PuncKey4", "-", "the hyphen key"), ("PuncKey5", "/", "the slash key"), ("PuncKey6", "\\", "the backslash key"),
                        ("PuncKey7", "()", "the brackets key"), ("PuncKey8", "[]", "the square brackets key"), ("PuncKey9", "'", "the apostrophe key")):
    glyph(_name, _say, styles=R, small=True, offcentre=True)(lambda n, k=_k: punct(n, k))
glyph("PuncKeyLeftBottom", "the punctuation key at the lower left (a comma in the corner of a key)", styles=RA, offcentre=True)(
    lambda n: [Part(rrect(1.5, 1.5, n - 1.5, n - 1.5, 0.5), name="key", closed=True)] + [acc_(p) for p in pcomma(n, S(n, 5, 6), S(n, 10, 13))])
glyph("PuncKeyRightBottom", "the punctuation key at the lower right (a full stop in the corner of a key)", styles=RA, offcentre=True)(
    lambda n: [Part(rrect(1.5, 1.5, n - 1.5, n - 1.5, 0.5), name="key", closed=True)] + [acc_(pdot(n, S(n, 11, 14), S(n, 11, 14)))])


def acc_(p):
    p.acc = True
    return p


def quote(n, left, double):
    """Curly quotation marks: a dot with a tail, the left one turned round."""
    w, h = S(n, 4, 5), S(n, 8, 10)
    xs = S(n, (2, 9), (3, 12)) if double else ((n - w) // 2,)
    y = S(n, 3, 4) + (double and not left)
    f = (lambda x, v: (x, v)) if not left else (lambda x, v: (n - x, 2 * y + h - v))
    return [Part(poly([f(x, y), f(x + w, y), f(x + w, y + h - w), f(x, y + h), f(x, y + h - 2), f(x + 2, y + w), f(x, y + w)], closed=True), role="solid", name=f"mark{x}", join=(f"tip{x}",)) for x in xs] + [px(*f(x + 0.5, y + h - 0.5), name=f"tip{x}", join=(f"mark{x}",)) for x in xs]


for _side in ("Left", "Right"):
    glyph(f"{_side}Quote", f"a {_side.lower()} quotation mark", styles=R, small=True, offcentre=True)(lambda n, l=_side == "Left": quote(n, l, False))
    glyph(f"{_side}DoubleQuote", f"a {_side.lower()} double quotation mark", styles=R, small=True, offcentre=True)(lambda n, l=_side == "Left": quote(n, l, True))


def dakuten(n, half):
    """The two strokes that make a Japanese sound dull, or the ring that makes it half dull."""
    if half:
        c = S(n, 8, 10)
        r = S(n, 2.5, 3.5)
        return [Part(circle(c, c, r), name="ring", closed=True)]
    a, b, k, g = S(n, (3.5, 5.5, 4, 5), (4.5, 7.5, 5, 6))
    return [Part(poly([(x, b), (x + k, b + k)]), name=f"stroke{i}") for i, x in enumerate((a, a + g))]


glyph("DullSound", "the dull sound mark of Japanese (two short strokes)", styles=R, small=True, offcentre=True)(lambda n: dakuten(n, False))
glyph("HalfDullSound", "the half dull sound mark of Japanese (a small ring)", styles=R, small=True, offcentre=True)(lambda n: dakuten(n, True))
glyph("DullSoundKey", "the key for the dull and the half dull sound marks", styles=RA, offcentre=True)(
    lambda n: [Part(poly([(x, S(n, 4.5, 5.5)), (x + S(n, 2, 3), S(n, 6.5, 8.5))]), name=f"stroke{i}") for i, x in enumerate(S(n, (1.5, 5.5), (1.5, 6.5)))] + [Part(circle(*S(n, (12, 9), (15, 12)), S(n, 2.5, 3.5)), acc=True, name="ring", closed=True)])


def punct_mode(n, chinese):
    """A full stop and a comma: small and solid in English, a ring and a slanting stroke in Chinese."""
    if not chinese:
        return [pdot(n, *S(n, (5, 11), (6, 14)))] + [acc_(p) for p in pcomma(n, *S(n, (11, 11), (14, 14)))]
    return [Part(circle(*S(n, (4, 10), (5, 13)), S(n, 2.5, 3.5)), name="stop", closed=True), Part(poly(S(n, [(10.5, 8.5), (14.5, 12.5)], [(13.5, 11.5), (18.5, 16.5)])), acc=True, name="comma")]


glyph("EnglishPunctuation", "English punctuation (a full stop and a comma)", styles=RA, small=True, offcentre=True)(lambda n: punct_mode(n, False))
glyph("ChinesePunctuation", "Chinese punctuation (a round full stop and a slanting comma)", styles=RA, small=True, offcentre=True)(lambda n: punct_mode(n, True))


# ---- the battery of a fitness band: 0 to 5 bars, and 6 while it charges
def band_battery(n, k):
    x0, y0, x1, y1 = S(n, (1.5, 4.5, 13.5, 11.5), (1.5, 5.5, 17.5, 14.5))
    out = [Part(rrect(x0, y0, x1, y1, 1), name="band", closed=True, join=("terminal",)), Part(rrect(x1 + 0.5, n / 2 - S(n, 1, 2), x1 + 1.5, n / 2 + S(n, 1, 2), 0), role="solid", name="terminal", join=("band",))]
    w, step, a = S(n, (1, 2, 3), (1, 3, 3))
    if k == 6:
        return out + [Part(rrect(*S(n, (3, 6, 12, 10), (3, 7, 16, 13)), 0), role="solid", acc=True, name="full")]
    return out + [Part(rrect(a + step * i, y0 + 1.5, a + step * i + w, y1 - 1.5, 0), role="solid", acc=True, name=f"bar{i}") for i in range(k)]


for _i in range(7):
    glyph(f"BandBattery{_i}", f"the battery of a fitness band, {'full' if _i == 6 else f'{_i} of 5 bars'}", styles=RA if _i else R, offcentre=True)(lambda n, i=_i: band_battery(n, i))


# ---- the pieces of controls
def pill(n, solid_):
    a, b, c, d = S(n, (1, 4, 15, 12), (1, 5, 19, 15))
    return [Part(rrect(a, b, c, d, (d - b) / 2), role="solid", name="track")] if solid_ else [Part(rrect(a + 0.5, b + 0.5, c - 0.5, d - 0.5, (d - b - 1) / 2), name="track", closed=True)]


glyph("ToggleFilled", "the track of a switch that is on", styles=R)(lambda n: pill(n, True))
glyph("ToggleBorder", "the track of a switch that is off", styles=R)(lambda n: pill(n, False))
glyph("ToggleThumb", "the thumb of a switch", styles=R, small=True)(lambda n: [Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", name="thumb")])
glyph("SliderThumb", "the thumb of a slider (a disc in a ring)", styles=RA)(
    lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True), Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", acc=True, name="thumb")])
glyph("RadioBullet2", "the mark of a chosen option", styles=R, small=True)(lambda n: [Part(circle(n / 2, n / 2, S(n, 4, 5)), role="solid", name="bullet")])
glyph("CircleRing", "a ring", styles=R)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True)])
glyph("PaginationDotOutline10", "a page that is not shown (a small ring)", styles=R, small=True)(lambda n: [Part(circle(n / 2, n / 2, S(n, 2.5, 3.5)), name="ring", closed=True)])
glyph("PaginationDotSolid10", "the page that is shown (a small disc)", styles=R, small=True)(lambda n: [Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", name="disc")])
glyph("UpdateStatusDot", "an update is ready (a dot at the upper right)", styles=R, small=True, offcentre=True)(lambda n: [Part(circle(n - S(n, 4, 5), S(n, 4, 5), S(n, 3, 4)), role="solid", name="dot")])
glyph("UpdateStatusDot2", "an update needs you (a ring at the upper right)", styles=R, small=True, offcentre=True)(lambda n: [Part(circle(n - S(n, 4, 5), S(n, 4, 5), S(n, 2.5, 3.5)), name="ring", closed=True)])
glyph("ErrorBadge", "a fault (a solid disc with a cross)", styles=R)(
    lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1), role="solid", name="disc")] + [Part(poly(p), hole=True, name=f"x{i}") for i, p in enumerate(([(n / 2 - 2.5, n / 2 - 2.5), (n / 2 + 2.5, n / 2 + 2.5)], [(n / 2 + 2.5, n / 2 - 2.5), (n / 2 - 2.5, n / 2 + 2.5)]))])


def check14(n, what):
    a = S(n, 2.5, 3.5) if what.endswith("14") else 1.5
    out = [Part(rrect(a, a, n - a, n - a, 0.5), name="box", closed=True)]
    if "Composite" in what:
        out.append(Part(poly(S(n, [(4.5, 7.5), (6.5, 9.5), (11.5, 4.5)], [(6.5, 9.5), (8.5, 11.5), (13.5, 6.5)])), acc=True, name="check"))
    elif "Combo" in what:
        q = a + S(n, 2.5, 3.5) if a > 1.5 else S(n, 5, 6)
        out.append(Part(rrect(q, q, n - q, n - q, 0), role="solid", acc=True, name="some"))
    return out


for _name, _say, _st in (("Checkbox14", "an empty check box, 14 px", R), ("CheckboxComposite14", "a ticked check box, 14 px", RA), ("CheckboxIndeterminateCombo14", "a check box that stands for some, 14 px", RA), ("CheckboxIndeterminateCombo", "a check box that stands for some", RA)):
    glyph(_name, _say, styles=_st, small=True)(lambda n, w=_name: check14(n, w))


def ring_dots(n):
    """Eight dots round a ring, clockwise from the top left, each a little larger than the last."""
    c, sizes, out = n / 2, S(n, (1, 1, 1, 2, 2, 2, 3, 3), (1, 1, 2, 2, 3, 3, 4, 4)), []
    for i, w in enumerate(sizes):
        a = math.radians(i * 45 + 225)
        x, y = (round(c + (c - 1 - w / 2) * f(a) - w / 2 + 1e-6) for f in (math.cos, math.sin))
        y -= i == 7 and n == 16                                # clear of its neighbour
        out.append(Part(rrect(x, y, x + w, y + w, 0), role="solid", name=f"dot{i}"))
    return out


glyph("ProgressRingDots", "work goes on (dots in a ring, growing)", styles=R, offcentre=True)(ring_dots)
glyph("CaretBottomRightSolidCenter8", "a small solid corner at the lower right", styles=R, small=True, offcentre=True)(lambda n: [Part(poly([(n / 2 + k, n / 2 - k), (n / 2 + k, n / 2 + k), (n / 2 - k, n / 2 + k)], closed=True), role="solid", name="corner") for k in S(n, (4,), (5,))])


# ---- sound and media
def spatial(n, k):
    """A listener in the middle and the sound around: 0 to 3 waves on each side."""
    c = n / 2
    if k == 0:                                                 # silent: short pieces of the outer waves, 2 px strong
        r = S(n, 6, 8)
        return [Part(circle(c, c, 2), role="solid", name="head")] + [Part(arc(c, c, r, a - w, a + w), w=2, name=f"off{a}") for w in S(n, (6,), (8,)) for a in (0, 45, 135, 180, 225, 315)]
    out = [Part(circle(c, c, S(n, 1, 2)), role="solid", name="head")]
    for i in range(3):
        r = S(n, (2.5, 4.5, 6.5), (3.5, 5.5, 8.5))[i]
        if i < k:
            out += [Part(arc(c, c, r, 320, 40), acc=True, name=f"r{i}"), Part(arc(c, c, r, 140, 220), acc=True, name=f"l{i}")]
    return out


for _i in range(4):
    glyph(f"SpatialVolume{_i}", f"sound from all sides, volume {_i} of 3", styles=RA if _i else R, small=_i < 3)(lambda n, i=_i: spatial(n, i))


def headphone_level(n, k):
    """Headphones, and the volume as bars between the cups."""
    y, e = S(n, 7.5, 9.5), n - 1.5
    out = [Part(Path().M(1.5, S(n, 10.5, 13.5)).V(S(n, 8, 10)).A(n / 2 - 1.5, e, S(n, 8, 10)).V(S(n, 10.5, 13.5)).s(), name="band", join=("l", "r")),
           Part(rrect(1, S(n, 10, 13), S(n, 4, 5), n - 1, 0), role="solid", name="l", join=("band",)), Part(rrect(n - S(n, 4, 5), S(n, 10, 13), n - 1, n - 1, 0), role="solid", name="r", join=("band",))]
    b = n - 1
    return out + [Part(rrect(x, b - h, x + 1, b, 0), role="solid", acc=True, name=f"bar{x}") for x, h in S(n, ((5, 3), (7, 5), (9, 7)), ((6, 4), (9, 6), (12, 9)))[:k]]


for _i in range(4):
    glyph(f"Headphone{_i}", f"headphones, volume {_i} of 3", styles=RA if _i else R, offcentre=True)(lambda n, i=_i: headphone_level(n, i))
glyph("Eject", "eject", styles=RFA, offcentre=True)(lambda n: [Part(poly([(n / 2 - 0.5, S(n, 3.5, 4.5)), (n / 2 + 0.5, S(n, 3.5, 4.5)), (n - 1.5, S(n, 9.5, 12.5)), (1.5, S(n, 9.5, 12.5))], closed=True), name="up", fill=True, closed=True), Part(Path().M(1.5, S(n, 12.5, 15.5)).H(n - 1.5).s(), acc=True, name="bar")])
glyph("Record", "record (a ring round a disc)", styles=RA)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True), Part(circle(n / 2, n / 2, S(n, 4, 5)), role="solid", acc=True, name="disc")])
glyph("Record2", "record (a solid disc)", styles=R)(lambda n: [Part(circle(n / 2, n / 2, S(n, 7, 9)), role="solid", name="disc")])
glyph("RecordStop", "stop the recording (a ring round a square)", styles=RA)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True), Part(rrect(*S(n, (5, 5, 11, 11), (6, 6, 14, 14)), 0), role="solid", acc=True, name="stop")])
glyph("CirclePause", "pause (two bars in a ring)", styles=RA)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="ring", closed=True)] + [Part(rrect(x, *S(n, (5,), (6,)), x + 2, *S(n, (11,), (14,)), 0), role="solid", acc=True, name=f"bar{x}") for x in S(n, (5, 9), (7, 11))])
glyph("Play36", "play, large", styles=("regular", "filled"), offcentre=True)(lambda n: [Part(poly(S(n, [(2.5, 1.15), (14, 8), (2.5, 14.85)], [(3.5, 1.5), (18, 10), (3.5, 18.5)]), closed=True, r=0.5), name="play", fill=True, closed=True)])


def dial_speed(n, k):
    """A speedometer: 0 is off (struck through), then slow, medium, high and highest."""
    c, r = n / 2, n / 2 - 1.5
    cy = S(n, 9, 11)
    out = [Part(arc(c, cy, r, 150, 30), name="gauge")]
    if k == 0:
        return struck(out, n)
    dx, dy = {1: (-1, -1), 2: (0, -1), 3: (1, -1), 4: (1, 0)}[k]
    m = c - 0.5
    y = cy - 0.5
    if k == 2:                                                 # an upright needle stands on the middle of a round hub
        return out + [Part(circle(m, y, 1.5), role="solid", acc=True, name="hub", join=("needle",)), Part(poly([(m, y), (m, y - S(n, 4, 5))]), acc=True, name="needle", join=("hub",))]
    if k == 4:                                                 # a level one leaves it at half its height
        return out + [Part(circle(m, y, 1.5), role="solid", acc=True, name="hub", join=("needle",)), Part(poly([(m, y), (m + S(n, 4, 5), y)]), acc=True, name="needle", join=("hub",))]
    q = S(n, 2, 4)
    return out + [Part(rrect(c - 1, cy - 1, c + 1, cy + 1, 0), role="solid", acc=True, name="hub", join=("needle",)),
                  Part(poly([(m, y), (m + dx * q, y + dy * q)]) if dx <= 0 else poly([(m + 1, y + (0 if dy else 1)), (m + 1 + dx * q, y + (0 if dy else 1) + dy * q)]), acc=True, name="needle", join=("hub",))]


for _name, _k, _say in (("SpeedOff", 0, "off"), ("SpeedMedium", 2, "medium"), ("SpeedHigh", 3, "high"), ("SpeedHigh2", 4, "highest"), ("PlaybackRateOther", 1, "a speed of your own")):
    glyph(_name, f"speed: {_say} (a gauge)", styles=RA, offcentre=True)(lambda n, k=_k: dial_speed(n, k))


# ---- text
def slant_a(pts, *bar):
    """A capital A: its two slanting legs, and the bar between them."""
    return [Part(poly(pts), name="a", join=("bar",)), bar_h(*bar, "bar", join=("a",))]


glyph("FontIncrease", "make the text larger (an A and an arrow up)", styles=RA, offcentre=True)(
    lambda n: slant_a(S(n, [(1.5, 13.5), (5.5, 3.5), (9.5, 13.5)], [(1.5, 16.5), (6.5, 3.5), (11.5, 16.5)]), *S(n, (3, 8, 10.5), (3.5, 9.5, 12.5))) + [Part(poly(S(n, [(10.5, 5.5), (12.5, 3.5), (14.5, 5.5)], [(12.5, 6.5), (15.5, 3.5), (18.5, 6.5)])), acc=True, name="head")])
glyph("FontDecrease", "make the text smaller (an A and an arrow down)", styles=RA, offcentre=True)(
    lambda n: slant_a(S(n, [(1.5, 13.5), (5.5, 3.5), (9.5, 13.5)], [(1.5, 16.5), (6.5, 3.5), (11.5, 16.5)]), *S(n, (3, 8, 10.5), (3.5, 9.5, 12.5))) + [Part(poly(S(n, [(10.5, 3.5), (12.5, 5.5), (14.5, 3.5)], [(12.5, 3.5), (15.5, 6.5), (18.5, 3.5)])), acc=True, name="head")])
glyph("FontColor", "the colour of the text (an A over a bar of colour)", styles=RA, offcentre=True)(
    lambda n: slant_a(S(n, [(3.5, 9.5), (7.5, 1.5), (11.5, 9.5)], [(4.5, 12.5), (9.5, 2.5), (14.5, 12.5)]), *S(n, (5, 10, 6.5), (6.5, 12.5, 8.5))) + [Part(rrect(1, n - S(n, 4, 5), n - 1, n - 1, 0), role="solid", acc=True, name="colour")])
glyph("Strikethrough", "strike the text through", styles=RA, offcentre=True)(
    lambda n: [Part(S(n, Path().M(11.5, 4.5).A(3, 8.5, 1.5, sweep=0).H(6.5).A(2, 4.5, 3.5, sweep=0).A(2, 6.5, 5.5, sweep=0).H(7.5).s(),
                      Path().M(14.5, 5.5).A(4, 10.5, 1.5, sweep=0).H(8.5).A(3, 5.5, 4.5, sweep=0).A(3, 8.5, 7.5, sweep=0).H(9.5).s()), name="over"),
               Part(S(n, Path().M(8.5, 9.5).H(9.5).A(2, 11.5, 11.5).A(3, 8.5, 14.5).H(7.5).A(3, 4.5, 11.5).s(), Path().M(10.5, 11.5).H(11.5).A(3, 14.5, 14.5).A(4, 10.5, 18.5).H(9.5).A(4, 5.5, 14.5).s()), name="under"),
               bar_h(1.5, n - 1.5, mid(n), "line", acc=True)])
glyph("AddBold", "add, bold", styles=R)(lambda n: 
    [Part(poly([(n / 2 - 1, 1), (n / 2 + 1, 1), (n / 2 + 1, n / 2 - 1), (n - 1, n / 2 - 1), (n - 1, n / 2 + 1), (n / 2 + 1, n / 2 + 1), (n / 2 + 1, n - 1), (n / 2 - 1, n - 1), (n / 2 - 1, n / 2 + 1), (1, n / 2 + 1), (1, n / 2 - 1), (n / 2 - 1, n / 2 - 1)], closed=True), role="solid", name="plus")])
glyph("SubtractBold", "take away, bold", styles=R)(lambda n: [Part(rrect(1, n / 2 - 1, n - 1, n / 2 + 1, 0), role="solid", name="minus")])


def bidi(n):
    """The text of a paragraph with the direction it runs in."""
    ys = S(n, (2.5, 5.5), (2.5, 6.5))
    return [bar_h(1.5, n - 1.5, ys[0], "t0"), bar_h(1.5, S(n, 9.5, 12.5), ys[1], "t1")] + pointer(1.5, S(n, 11.5, 14.5), n - 1.5, S(n, 11.5, 14.5), S(n, 3, 4))


glyph("BidiLtr", "text that runs from left to right", styles=RA, offcentre=True)(bidi)
glyph("BidiRtl", "text that runs from right to left", styles=RA, offcentre=True)(flipped(bidi))
glyph("TextBulletListSquare", "a list in a box", styles=RFA, offcentre=True)(
    lambda n: [Part(rrect(1.5, 1.5, n - 1.5, n - 1.5, 0.5), name="box", closed=True, fill=True)] + [Part(rrect(S(n, 4, 5), y - 1, S(n, 6, 7), y + 1, 0), role="solid", inner=True, acc=True, name=f"b{y}") for y in S(n, (6, 10), (7, 13))]
    + [Part(rrect(S(n, 7, 9), y, n - S(n, 4, 5), y + 1, 0), role="solid", inner=True, name=f"t{y}") for y in S(n, (6, 10), (7, 13))])


def checklist(n):
    k = S(n, 2, 3)
    out = []
    for i, y in enumerate(S(n, (4.5, 11.5), (6.5, 15.5))):
        out += [Part(poly([(1.5, y), (2.5, y + 1), (2.5 + S(n, 3, 4), y + 1 - S(n, 3, 4))]), acc=True, name=f"tick{i}"), bar_h(S(n, 8.5, 10.5), n - 1.5, y, f"line{i}")]
    return out


glyph("CheckList", "a list to tick off", styles=RA, offcentre=True)(checklist)
mirrored("ChecklistMirrored", "CheckList")
glyph("BulletedList2", "a list with round points", styles=RA, offcentre=True)(
    lambda n: [Part(circle(2.5, y + 0.5, 1.5), role="solid", acc=True, name=f"b{y}") for y in S(n, (3, 7, 11), (3, 9, 15))] + [Part(rrect(S(n, 5, 6), y, n - 1, y + 1, 0), role="solid", name=f"l{y}") for y in S(n, (3, 7, 11), (3, 9, 15))])
mirrored("BulletedList2Mirrored", "BulletedList2")


# ---------------------------------------------------------------- batch: devices, travel, files, people, everyday things
RF = ("regular", "filled")
RO = ("regular",)


def bx(b, name, r=0.5, **kw):
    """An outlined box by its stroke centres, filled in the Filled style."""
    return Part(rrect(*b, r), name=name, closed=True, fill=kw.pop("fill", True), **kw)


def sq(b, name, inner=True, r=0, **kw):
    """A solid box by its pixel edges; inside a filled shape it is cut out."""
    return Part(rrect(*b, r), role="solid", name=name, inner=inner, **kw)


def rule(x0, x1, y, name, frame, k=1):
    """A line from side to side of a frame. In Filled its cut leaves a rim of 1 px."""
    return Part(Path().M(x0, y).H(x1).s(), name=name, inner=True, join=(frame,), knock_d=Path().M(x0 + k, y).H(x1 - k).s())


def post(x, y0, y1, name, frame, k0=1, k1=1):
    """The same from top to bottom."""
    return Part(Path().M(x, y0).V(y1).s(), name=name, inner=True, join=(frame,), knock_d=Path().M(x, y0 + k0).V(y1 - k1).s())


def il(x0, x1, y, name):
    return bar_h(x0, x1, y, name, inner=True)


def iv(x, y0, y1, name):
    return bar_v(x, y0, y1, name, inner=True)


@glyph("Tablet", "a tablet", styles=RF)
def tablet(n):
    b, y, x0, x1 = S(n, ((1.5, 2.5, 14.5, 13.5), 11.5, 6.5, 9.5), ((1.5, 3.5, 18.5, 16.5), 14.5, 8.5, 11.5))
    return [bx(b, "body", 1.0), il(x0, x1, y, "bar")]


@glyph("MobileTablet", "a tablet and a phone", styles=RF)
def mobile_tablet(n):
    a, b = S(n, ((1.5, 1.5, 10.5, 13.5), (9.5, 6.5, 14.5, 14.5)), ((1.5, 1.5, 12.5, 16.5), (11.5, 8.5, 17.5, 18.5)))
    return [bx(a, "tablet"), bx(b, "phone", gap=True)]


def laptop(n, picture=False):
    b, y = S(n, ((3.5, 3.5, 12.5, 10.5), 12.5), ((3.5, 4.5, 16.5, 13.5), 15.5))
    p = [bx(b, "screen", join=("hill",)), bar_h(1.5, n - 1.5, y, "base")]
    if picture:
        hill, cut, sun = S(n, ([(3.5, 9.5), (5.5, 7.5), (8.5, 10.5)], [(4.5, 8.5), (5.5, 7.5), (7.5, 9.5)], (9, 5, 11, 7)),
                           ([(3.5, 11.5), (6.5, 8.5), (11.5, 13.5)], [(4.5, 10.5), (6.5, 8.5), (10.5, 12.5)], (12, 6, 14, 8)))
        p += [Part(poly(hill), name="hill", inner=True, join=("screen",), knock_d=poly(cut)), sq(sun, "sun")]
    return p


glyph("DeviceLaptopNoPic", "a laptop", styles=RF)(lambda n: laptop(n))
glyph("DeviceLaptopPic", "a laptop that shows a picture", styles=RF)(lambda n: laptop(n, True))


def desk_monitor(n, side=0):
    """A monitor on its foot. side -1 or 1: the picture is on that half of the screen."""
    b, foot, neck = S(n, ((1.5, 1.5, 14.5, 10.5), (4.5, 11.5, 14.5), (7, 11, 9, 14)), ((1.5, 2.5, 18.5, 13.5), (5.5, 14.5, 17.5), (9, 14, 11, 17)))
    p = [bx(b, "screen"), bar_h(foot[0], foot[1], foot[2], "foot", join=("neck",)), sq(neck, "neck", inner=False, join=("foot", "screen"))]
    if side:
        a, w = S(n, ((3, 3, 7, 9), 6), ((3, 4, 9, 12), 8))
        p.append(sq(a if side < 0 else (n - a[2], a[1], n - a[0], a[3]), "picture"))
    return p


glyph("DeviceMonitorNoPic", "a monitor on its foot", styles=RF)(lambda n: desk_monitor(n))
glyph("DeviceMonitorLeftPic", "a monitor with the picture on its left half", styles=RF)(lambda n: desk_monitor(n, -1))
glyph("DeviceMonitorRightPic", "a monitor with the picture on its right half", styles=RF)(lambda n: desk_monitor(n, 1))


@glyph("ThisPC", "this computer: an all-in-one with its keyboard", styles=RF)
def this_pc(n):
    b, y, k = S(n, ((1.5, 1.5, 14.5, 9.5), 6.5, (3.5, 11.5, 12.5, 14.5)), ((1.5, 1.5, 18.5, 13.5), 10.5, (4.5, 15.5, 15.5, 18.5)))
    return [bx(b, "screen", join=("chin",)), rule(b[0], b[2], y, "chin", "screen"), bx(k, "keyboard")]


@glyph("PC1", "a computer: a tower and its screen", styles=RF)
def pc1(n):
    t, s, y, x0, x1, hi, lo = S(n, ((1.5, 1.5, 6.5, 14.5), (8.5, 4.5, 14.5, 9.5), 11.5, 10.5, 12.5, 4, 10), ((1.5, 1.5, 8.5, 18.5), (10.5, 5.5, 18.5, 12.5), 14.5, 12.5, 16.5, 4, 14))
    return [bx(t, "tower"), sq((S(n, 3, 4), hi, S(n, 5, 6), hi + 2), "drive"), sq((S(n, 3, 4), lo, S(n, 5, 6), lo + 2), "lamp"), bx(s, "screen"), bar_h(x0, x1, y, "foot")]


@glyph("Webcam", "a webcam on its foot", styles=RF)
def webcam(n):
    c, r, i, foot, y = S(n, ((8, 6), 4.5, 1.5, (4.5, 11.5), 14.5), ((10, 7), 5.5, 2.5, (5.5, 14.5), 18.5))
    neck = S(n, (7, 11, 9, 14), (9, 13, 11, 18))
    return [Part(circle(*c, r), name="body", fill=True, closed=True, join=("neck",)), Part(circle(*c, i), name="lens", inner=True, closed=True),
            sq(neck, "neck", inner=False, join=("body", "foot")), bar_h(*foot, y, "foot", join=("neck",))]


@glyph("Webcam2", "a webcam clipped to the top of a screen", styles=RF)
def webcam2(n):
    b, c, clip, y = S(n, ((1.5, 1.5, 14.5, 8.5), (8, 5), [(5.5, 8.5), (5.5, 11.5), (10.5, 11.5), (10.5, 8.5)], 14.5), ((1.5, 2.5, 18.5, 11.5), (10, 7), [(6.5, 11.5), (6.5, 14.5), (13.5, 14.5), (13.5, 11.5)], 17.5))
    return [bx(b, "body", join=("clip",)), Part(circle(*c, 2), role="solid", name="lens", inner=True), Part(poly(clip, r=0.5), name="clip", join=("body",)), bar_h(1.5, n - 1.5, y, "screen")]


@glyph("Projector", "a projector", styles=RF)
def projector(n):
    b, c, r, f0, f1, y = S(n, ((1.5, 3.5, 14.5, 10.5), (10, 7), 1.5, (3.5, 4.5), (11.5, 12.5), 12.5), ((1.5, 4.5, 18.5, 13.5), (13, 9), 2.5, (4.5, 5.5), (14.5, 15.5), 15.5))
    return [bx(b, "body"), Part(rrect(c[0] - r, c[1] - r, c[0] + r, c[1] + r, S(n, 1.0, r)), name="lens", inner=True, closed=True), il(S(n, 3.5, 4.5), S(n, 5.5, 7.5), S(n, 5.5, 7.5), "vent0"), il(S(n, 3.5, 4.5), S(n, 5.5, 7.5), S(n, 8.5, 10.5), "vent1"),
            bar_h(*f0, y, "foot0"), bar_h(*f1, y, "foot1")]


@glyph("Printer3D", "a 3D printer: a nozzle builds a block", styles=RF)
def printer3d(n):
    x1, y1, a, b, y, tip, blk = S(n, (13.5, 14.5, 5.5, 9.5, 4.5, 6.5, (4.5, 9.5, 10.5, 12.5)), (17.5, 18.5, 6.5, 12.5, 5.5, 8.5, (5.5, 12.5, 13.5, 16.5)))
    m = (a + b) / 2
    return [Part(rrect(1.5, 1.5, x1, y1, 0.5), name="frame", closed=True, join=("nozzle",)),
            Part(poly([(a, 1.5), (a, y), (m, tip), (b, y), (b, 1.5)], closed=True), name="nozzle", fill=True, closed=True, join=("frame", "thread")),
            sq((m - 0.5, tip - 0.5, m + 0.5, tip + 1.5), "thread", inner=False, join=("nozzle",)), bx(blk, "block", 0)]


@glyph("Headset", "a headset with a microphone", styles=RF)
def headset(n):
    if n == 16:
        c, r, cups, boom = (8, 7.0), 5.5, ((1.5, 7.5, 4.5, 11.5), (11.5, 7.5, 14.5, 11.5)), [(13.5, 11.5), (13.5, 14.5), (8.5, 14.5)]
    else:
        c, r, cups, boom = (10, 9.0), 7.5, ((1.5, 9.5, 5.5, 14.5), (14.5, 9.5, 18.5, 14.5)), [(16.5, 14.5), (16.5, 18.5), (10.5, 18.5)]
    return [Part(Path().M(c[0] - r, cups[0][1]).V(c[1]).A(r, c[0] + r, c[1]).V(cups[1][1]).s(), name="band", join=("l", "r")),
            bx(cups[0], "l", join=("band",)), bx(cups[1], "r", join=("band", "boom")), Part(poly(boom, r=0.5), name="boom", join=("r",))]


@glyph("Flashlight", "a flashlight", styles=RF)
def flashlight(n):
    p, y, s = S(n, ([(3.5, 1.5), (12.5, 1.5), (12.5, 5.5), (10.5, 7.5), (10.5, 14.5), (5.5, 14.5), (5.5, 7.5), (3.5, 5.5)], 4.5, (7, 9, 9, 11)),
                ([(4.5, 1.5), (15.5, 1.5), (15.5, 6.5), (12.5, 9.5), (12.5, 18.5), (7.5, 18.5), (7.5, 9.5), (4.5, 6.5)], 5.5, (9, 11, 11, 14)))
    return [Part(poly(p, closed=True, r={0: 0.5, 1: 0.5, 4: 0.5, 5: 0.5}), name="case", fill=True, closed=True, join=("ring",)),
            Part(Path().M(p[0][0], y).H(p[1][0]).s(), name="ring", inner=True, join=("case",), knock_d=Path().M(p[0][0] + 2.5, y - 0.5).H(p[1][0] - 2.5).s(), knock_w=2), sq(s, "switch")]


@glyph("SDCard", "a memory card", styles=RF)
def sd_card(n):
    p, xs, y0, y1 = S(n, ([(6.5, 1.5), (13.5, 1.5), (13.5, 14.5), (2.5, 14.5), (2.5, 5.5)], (4, 7, 10), 6, 9),
                      ([(7.5, 1.5), (16.5, 1.5), (16.5, 18.5), (3.5, 18.5), (3.5, 5.5)], (6, 9, 12), 5, 9))
    return [Part(poly(p, closed=True, r={1: 0.5, 2: 0.5, 3: 0.5}), name="card", fill=True, closed=True)] + [sq((x, y0, x + 2, y1), f"pin{i}") for i, x in enumerate(xs)]


def card_box(n):
    return S(n, (1.5, 3.5, 14.5, 12.5), (1.5, 4.5, 18.5, 15.5))


@glyph("Smartcard", "a smart card, with its chip", styles=RF)
def smartcard(n):
    return [bx(card_box(n), "card"), sq(S(n, (4, 6, 7, 9), (4, 7, 8, 11)), "chip"), il(S(n, 9.5, 10.5), S(n, 11.5, 15.5), S(n, 9.5, 12.5), "name")]


@glyph("SmartcardVirtual", "a virtual smart card: the card is only dashes", styles=RO)
def smartcard_virtual(n):
    x0, y0, x1, y1 = card_box(n)
    k, h = S(n, (2, 2), (3, 3))
    out = [Part(poly([(x, y + sy * h), (x, y), (x + sx * k, y)], r=0.5), name=f"c{x:g}{y:g}") for x, y, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1))]
    a, b = S(n, (6.5, 9.5), (7.5, 12.5))
    return out + [bar_h(a, b, y0, "top"), bar_h(a, b, y1, "bottom"), sq(S(n, (4, 6, 7, 9), (4, 7, 8, 11)), "chip", inner=False)]


@glyph("PaymentCard", "a payment card, with its stripe", styles=RF)
def payment_card(n):
    b = card_box(n)
    y0, y1 = S(n, (6, 8), (7, 9))
    return [bx(b, "card", join=("stripe",)), Part(rrect(b[0], y0, b[2], y1, 0), role="solid", name="stripe", inner=True, join=("card",), knock_d=rrect(b[0] + 0.5, y0, b[2] - 0.5, y1, 0), knock_solid=True),
            il(S(n, 3.5, 4.5), S(n, 6.5, 8.5), S(n, 10.5, 12.5), "number")]


@glyph("StorageOptical", "a disc", styles=RF)
def storage_optical(n):
    c, r, h, s = S(n, (8, 6.5, 1.5, 4), (10, 8.5, 1.5, 5))
    return [Part(circle(c, c, r), name="disc", fill=True, closed=True), Part(circle(c, c, h), name="hub", inner=True, closed=True, knock_solid=True),
            Part(arc(c, c, s, 180, 270), name="shine", inner=True)]


@glyph("GameConsole", "a handheld game console", styles=RF)
def game_console(n):
    b, scr, (px_, py), k, d = S(n, ((3.5, 1.5, 12.5, 14.5), (5.5, 3.5, 10.5, 7.5), (6.5, 11.5), 1, (9, 11, 11, 13)), ((3.5, 1.5, 16.5, 18.5), (5.5, 3.5, 14.5, 9.5), (7.5, 14.5), 2, (12, 14, 14, 16)))
    return [bx(b, "case"), Part(rrect(*scr, 0), name="screen", inner=True, closed=True, knock_solid=True), sq((px_ - 0.5, py - k - 0.5, px_ + 0.5, py + k + 0.5), "up", join=("across",)),
            sq((px_ - k - 0.5, py - 0.5, px_ + k + 0.5, py + 0.5), "across", join=("up",)), sq(d, "button")]


@glyph("CPU", "a processor", styles=RF)
def cpu(n):
    a, b, i, j, xs = S(n, (3.5, 12.5, 6, 10, (6.5, 9.5)), (4.5, 15.5, 8, 12, (7.5, 12.5)))
    out = [bx((a, a, b, b), "chip", join=tuple(f"p{k}" for k in range(8))), sq((i, i, j, j), "core")]
    k = 0
    for x in xs:
        for d in (Path().M(x, 1.5).V(a), Path().M(x, b).V(n - 1.5), Path().M(1.5, x).H(a), Path().M(b, x).H(n - 1.5)):
            out.append(Part(d.s(), name=f"p{k}", join=("chip",)))
            k += 1
    return out


@glyph("RAM", "memory", styles=RF)
def ram(n):
    b, chips, pins, y = S(n, ((1.5, 3.5, 14.5, 10.5), ((4, 6, 6, 8), (7, 6, 9, 8), (10, 6, 12, 8)), (3.5, 6.5, 9.5, 12.5), 12.5),
                          ((1.5, 4.5, 18.5, 13.5), ((5, 8, 7, 10), (9, 8, 11, 10), (13, 8, 15, 10)), (3.5, 7.5, 12.5, 16.5), 16.5))
    return [bx(b, "stick", join=tuple(f"pin{i}" for i in range(4)))] + [sq(c, f"chip{i}") for i, c in enumerate(chips)] + \
           [bar_v(x, b[3], y, f"pin{i}", join=("stick",)) for i, x in enumerate(pins)]


@glyph("MediaStorageTower", "a storage tower", styles=RF)
def storage_tower(n):
    b, a, ys, lamp = S(n, ((3.5, 1.5, 12.5, 14.5), (5.5, 10.5), (4.5, 6.5), (7, 10, 9, 12)), ((4.5, 1.5, 15.5, 18.5), (6.5, 13.5), (4.5, 7.5), (9, 13, 11, 15)))
    return [bx(b, "tower")] + [il(*a, y, f"bay{i}") for i, y in enumerate(ys)] + [sq(lamp, "lamp")]


@glyph("Touchpad", "a touchpad with its two buttons", styles=RF)
def touchpad(n):
    b, y, x = S(n, ((1.5, 2.5, 13.5, 12.5), 9.5, 7.5), ((1.5, 3.5, 17.5, 15.5), 11.5, 9.5))
    return [bx(b, "pad", join=("buttons", "split")), Part(Path().M(b[0], y).H(b[2]).s(), name="buttons", inner=True, join=("pad", "split"), knock_d=Path().M(b[0] + 1, y).H(b[2] - 1).s()),
            Part(Path().M(x, y).V(b[3]).s(), name="split", inner=True, join=("pad", "buttons"), knock_d=Path().M(x, y + 0.5).V(b[3] - 1).s())]


@glyph("DualScreen2", "a device with two screens on a hinge", styles=RF)
def dual_screen2(n):
    a, b, h = S(n, ((1.5, 2.5, 6.5, 13.5), (9.5, 2.5, 14.5, 13.5), (4.5, 11.5)), ((1.5, 2.5, 8.5, 17.5), (11.5, 2.5, 18.5, 17.5), (5.5, 14.5)))
    return [bx(a, "left"), bx(b, "right")] + [sq((a[2] + 0.5, y - 0.5, b[0] - 0.5, y + 0.5), f"hinge{i}", inner=False, join=("left", "right")) for i, y in enumerate(h)]


@glyph("Dock", "a device in its dock", styles=("regular", "filled", "accent"))
def dock_device(n):
    d, c = S(n, ((4.5, 1.5, 11.5, 9.5), [(1.5, 8.5), (1.5, 14.5), (14.5, 14.5), (14.5, 8.5)]), ((5.5, 1.5, 14.5, 12.5), [(1.5, 11.5), (1.5, 18.5), (18.5, 18.5), (18.5, 11.5)]))
    y = S(n, 12, 15.5)
    return [bx(d, "device", acc=True), Part(poly(c, r=0.5), name="dock"), bar_h(d[0], d[2], S(n, 11.5, 15.5), "slot")]


@glyph("Robot", "a robot", styles=RF)
def robot(n):
    b, e0, e1, m, top, ear = S(n, ((3.5, 5.5, 12.5, 13.5), (5, 7, 7, 9), (9, 7, 11, 9), (6.5, 9.5, 11.5), (7, 1, 9, 3), (8.5, 10.5)),
                               ((4.5, 6.5, 15.5, 17.5), (7, 9, 9, 11), (11, 9, 13, 11), (8.5, 11.5, 14.5), (9, 1, 11, 3), (10.5, 13.5)))
    neck = S(n, (7, 3, 9, 5), (9, 3, 11, 6))
    return [bx(b, "head", 1.0, join=("mast",)), sq(e0, "eye0"), sq(e1, "eye1"), il(*m, "mouth"), sq((top[0], top[1], top[2], neck[3]), "mast", inner=False, join=("head",)),
            bar_v(1.5, *ear, "ear0"), bar_v(n - 1.5, *ear, "ear1")]


# ---- travel
def wheels(n, xs, y, r):
    return [Part(circle(x, y, r), name=f"wheel{i}", closed=True, fill=True, gap=True) for i, x in enumerate(xs)]


@glyph("Car", "a car, driving", styles=RF)
def car(n):
    p, y, x, w = S(n, ([(1.5, 11.5), (1.5, 7.5), (5.5, 3.5), (10.5, 3.5), (14.5, 7.5), (14.5, 11.5)], 7.5, 7.5, ((4, 12), 12, 1.5)),
                   ([(1.5, 14.5), (1.5, 9.5), (6.5, 4.5), (13.5, 4.5), (18.5, 9.5), (18.5, 14.5)], 9.5, 9.5, ((5, 15), 15, 1.5)))
    return [Part(poly(p, closed=True, r={0: 0.5, 5: 0.5}), name="body", fill=True, closed=True, join=("belt", "pillar")), rule(p[1][0], p[4][0], y, "belt", "body", 2),
            Part(Path().M(x, p[2][1]).V(y).s(), name="pillar", inner=True, join=("body", "belt"), knock_d=Path().M(x, p[2][1] + 1).V(y - 0.5).s())] + wheels(n, *w)


def front(n, b, r, belt, lamps):
    """The front of a bus or a train: its windscreen above the belt, two lamps below."""
    return [bx(b, "body", r, join=("belt",)), rule(b[0], b[2], belt, "belt", "body")] + [sq(q, f"lamp{i}") for i, q in enumerate(lamps)]


def bus(n, full=False):
    """full: the solid bus, whose windscreen is cut out."""
    b, belt, lamps, xs, y0, y1, sign = S(n, ((2.5, 1.5, 13.5, 12.5), 8.5, ((4, 10, 6, 11), (10, 10, 12, 11)), (4.5, 11.5), 12.5, 14.5, (6.5, 9.5, 3.5)),
                                         ((2.5, 1.5, 17.5, 15.5), 10.5, ((5, 12, 7, 14), (13, 12, 15, 14)), (5.5, 14.5), 15.5, 18.5, (7.5, 12.5, 4.5)))
    feet = [bar_v(x, y0, y1, f"wheel{i}", join=("body",)) for i, x in enumerate(xs)]
    if full:
        holes = S(n, ((6, 3, 10, 5), (3, 6, 13, 9), (4, 10, 6, 12), (10, 10, 12, 12)), ((7, 3, 13, 5), (4, 6, 16, 11), (5, 12, 7, 14), (13, 12, 15, 14)))
        return [bx(b, "body")] + [sq(q, f"hole{i}") for i, q in enumerate(holes)] + feet
    return front(n, b, 0.5, belt, lamps) + [il(sign[0], sign[1], sign[2], "sign")] + feet


def train(n, full=False):
    b, belt, lamps, rails = S(n, ((3.5, 1.5, 12.5, 11.5), 6.5, ((5, 8, 7, 10), (9, 8, 11, 10)), (((3.5, 13.5), (2.5, 14.5)), ((12.5, 13.5), (13.5, 14.5)))),
                              ((4.5, 1.5, 15.5, 14.5), 8.5, ((6, 11, 8, 13), (12, 11, 14, 13)), (((5.5, 16.5), (3.5, 18.5)), ((14.5, 16.5), (16.5, 18.5)))))
    way = [Part(poly(list(q)), name=f"rail{i}") for i, q in enumerate(rails)] + [bar_h(*S(n, (6.5, 9.5, 13.5), (7.5, 12.5, 17.5)), "sleeper")]
    if full:
        return [bx(b, "body", 1.5), sq(S(n, (5, 3, 11, 6), (6, 4, 14, 9)), "window", r=0.5)] + [sq(q, f"lamp{i}") for i, q in enumerate(lamps)] + way
    return front(n, b, 1.5, belt, lamps) + way


def ferry(n):
    hull, cab, mast, w = S(n, ([(1.5, 7.5), (14.5, 7.5), (11.5, 11.5), (4.5, 11.5)], (4.5, 4.5, 11.5, 7.5), (7, 1, 9, 4), ((1.5, 3.5), (6.5, 9.5), (12.5, 14.5), 14.5)),
                           ([(1.5, 9.5), (18.5, 9.5), (14.5, 14.5), (5.5, 14.5)], (5.5, 5.5, 14.5, 9.5), (9, 1, 11, 5), ((1.5, 4.5), (8.5, 11.5), (15.5, 18.5), 17.5)))
    k = hull[1][0] - hull[2][0]
    hull = [hull[0], hull[1], (hull[1][0], hull[1][1] + 0), (hull[1][0] - (hull[2][1] - hull[1][1]), hull[2][1]), (hull[0][0] + (hull[2][1] - hull[0][1]), hull[2][1])]
    hull = [hull[0], hull[1], hull[3], hull[4]]
    return [Part(poly(hull, closed=True), name="hull", fill=True, closed=True, join=("cabin",)), bx(cab, "cabin", 0.5, join=("hull", "funnel")), sq(mast, "funnel", inner=False, join=("cabin",))] + \
           [bar_h(*w[i], w[3], f"wave{i}") for i in range(3)]


def walker(n, bold=False):
    """Bold: strokes of 2 px, which stand on pixel edges."""
    if bold:
        head, limbs = S(n, ((10, 3, 2), ([(10, 7), (8, 9), (8, 10), (4, 14)], [(8, 9), (11, 12), (11, 14), (13, 14)], [(13, 10), (10, 7), (7, 7), (5, 9)])),
                        ((13, 4, 3), ([(12, 9), (10, 11), (10, 13), (5, 18)], [(10, 11), (13, 14), (13, 18), (15, 18)], [(16, 13), (12, 9), (8, 9), (5, 12)])))
    else:
        head, limbs = S(n, ((10, 3, 1.5), ([(9.5, 6.5), (7.5, 8.5), (7.5, 10.5), (3.5, 14.5)], [(7.5, 8.5), (10.5, 11.5), (10.5, 14.5)], [(12.5, 9.5), (9.5, 6.5), (6.5, 6.5), (4.5, 8.5)])),
                        ((13, 4, 2.5), ([(12.5, 8.5), (9.5, 11.5), (9.5, 13.5), (4.5, 18.5)], [(9.5, 11.5), (12.5, 14.5), (12.5, 18.5)], [(16.5, 12.5), (12.5, 8.5), (8.5, 8.5), (5.5, 11.5)])))
    names = ("back", "front", "arms")
    top = Part(circle(*head), role="solid" if bold else "stroke", name="head", closed=True)
    if n == 16 and not bold:
        top.d = rrect(8.5, 1.5, 11.5, 4.5, 1.0)                          # a ring this small is clear only with whole pixels
    return [top] + [Part(poly(q), name=m, w=2.0 if bold else 1.0, join=names) for m, q in zip(names, limbs)]


glyph("Bus", "a bus", styles=RO)(bus)
glyph("BusSolid", "a bus, solid", styles=RO)(lambda n: solid(bus(n, True)))
glyph("Train", "a train", styles=RO)(train)
glyph("TrainSolid", "a train, solid", styles=RO)(lambda n: solid(train(n, True)))
glyph("Ferry", "a ferry", styles=RO)(ferry)
glyph("FerrySolid", "a ferry, solid", styles=RO)(lambda n: solid(ferry(n)))
glyph("Walk", "walking", styles=RO, offcentre=True)(lambda n: walker(n))
glyph("WalkSolid", "walking, in heavy strokes", styles=RO, offcentre=True)(lambda n: walker(n, True))


@glyph("TrafficLight", "a traffic light", styles=RF)
def traffic_light(n):
    b, d, f, ys = S(n, ((4.5, 1.5, 11.5, 14.5), 7, (1.5, 2.5), (3, 7, 11)), ((5.5, 1.5, 14.5, 18.5), 9, (1.5, 3.5), (4, 9, 14)))
    out = [bx(b, "case")] + [sq((d, y, d + 2, y + 2), f"lamp{i}") for i, y in enumerate(ys)]
    for i, y in enumerate(ys):
        out += [bar_h(f[0], f[1], y + 0.5, f"l{i}"), bar_h(n - f[1], n - f[0], y + 0.5, f"r{i}")]
    return out


# ---- files
@glyph("FolderOpen", "an open folder: a sheet stands out of its pocket", styles=RF)
def folder_open(n):
    pocket, sheet_, l0 = S(n, ([(1.5, 6.5), (5.5, 6.5), (7.5, 8.5), (14.5, 8.5), (14.5, 14.5), (1.5, 14.5)], [(3.5, 4.5), (3.5, 1.5), (12.5, 1.5), (12.5, 6.5)], (5.5, 10.5, 4.5)),
                           ([(1.5, 8.5), (7.5, 8.5), (9.5, 10.5), (18.5, 10.5), (18.5, 18.5), (1.5, 18.5)], [(4.5, 6.5), (4.5, 1.5), (15.5, 1.5), (15.5, 8.5)], (7.5, 12.5, 5.5)))
    return [Part(poly(pocket, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="pocket", fill=True, closed=True), Part(poly(sheet_, r=0.5), name="sheet"), bar_h(*l0, "text")]


@glyph("PersonalFolder", "a folder of your own: a person on it", styles=RF)
def personal_folder(n):
    c, r, b = S(n, ((8, 7), 1, (5, 9, 11, 12, 2.0)), ((10, 9), 1, (6, 11, 14, 15, 2.5)))
    return [folder_part()(n), sq((c[0] - 1, c[1] - 1, c[0] + 1, c[1] + 1), "head", r=0.5), Part(body(*b), role="solid", name="person", inner=True)]


@glyph("FolderHorizontal", "a folder with its front flap", styles=RF)
def folder_horizontal(n):
    y = S(n, 7.5, 8.5)
    return [folder_part()(n), rule(1.5, n - 1.5, y, "flap", "folder")]


@glyph("FolderList", "a folder with a list", styles=RF)
def folder_list(n):
    ys, a, b, c = S(n, ((7.5, 10.5), 4, 7.5, 11.5), ((9.5, 12.5), 5, 8.5, 14.5))
    out = [folder_part()(n)]
    for i, y in enumerate(ys):
        out += [sq((a, y - 0.5, a + 1, y + 0.5), f"dot{i}"), il(b, c, y, f"line{i}")]
    return out


def tray(n, double=False):
    """A box, open on the left, and the arrow or the two arrows that go into it."""
    if double:
        x0, x1, y1, rows, tip = S(n, (11.5, 14.5, 13.5, (4.5, 10.5), 11.5), (14.5, 18.5, 17.5, (6.5, 12.5), 14.5))
        return [Part(poly([(x0, 1.5), (x1, 1.5), (x1, y1), (x0, y1)], r=0.5), name="box")] + [p for i, y in enumerate(rows) for p in pointer(1.5, y, tip, y, 2, i)]
    x0, x1, y1, k, tip = S(n, (5.5, 14.5, 13.5, 3, 10.5), (7.5, 18.5, 17.5, 4, 14.5))
    m = (1.5 + y1) / 2
    return [Part(poly([(x0, m - k), (x0, 1.5), (x1, 1.5), (x1, y1), (x0, y1), (x0, m + k)], r=0.5), name="box")] + pointer(1.5, m, tip, m, k)


glyph("Import", "import: an arrow into a box", styles=("regular", "accent"))(lambda n: tray(n))
glyph("ImportAll", "import everything: two arrows into a box", styles=("regular", "accent"))(lambda n: tray(n, double=True))
mirrored("ImportMirrored", "Import")
mirrored("ImportAllMirrored", "ImportAll")


@glyph("Export", "export: an arrow out of a page", styles=("regular", "accent"))
def export_(n):
    m, x1, hi, f, k, a, tip = S(n, (9.5, 9.5, 14.5, 3, 3, 5.5, 14.5), (11.5, 12.5, 18.5, 4, 4, 6.5, 18.5))
    page = Path().M(x1, m + 2).V(hi - 0.5).A(0.5, x1 - 0.5, hi).H(2).A(0.5, 1.5, hi - 0.5).V(2).A(0.5, 2, 1.5).H(x1 - f).L(x1, 1.5 + f).V(m - 2).s()
    return [Part(page, name="page")] + pointer(a, m, tip, m, k)


mirrored("ExportMirrored", "Export")


def page_turn(n, right):
    b, m, k = S(n, ((5.5, 1.5, 14.5, 13.5), 7.5, 2), ((6.5, 1.5, 18.5, 17.5), 9.5, 3))
    parts = [bx(b, "page"), Part(poly([(1.5 + k, m - k), (1.5, m), (1.5 + k, m + k)]), name="arrow", acc=True)] + [il(b[0] + S(n, 2, 3), b[2] - S(n, 2, 3), y, f"text{i}") for i, y in enumerate(S(n, (4.5, 7.5, 10.5), (5.5, 9.5, 13.5)))]
    return flip(parts, n) if right else parts


glyph("PageLeft", "the page before", styles=("regular", "filled", "accent"))(lambda n: page_turn(n, False))
glyph("PageRight", "the page after", styles=("regular", "filled", "accent"))(lambda n: page_turn(n, True))


@glyph("TwoPage", "two pages side by side", styles=RF)
def two_page(n):
    b, x, ys, a0, a1, b0, b1 = S(n, ((1.5, 2.5, 13.5, 13.5), 7.5, (5.5, 8.5), 3.5, 5.5, 9.5, 11.5), ((1.5, 3.5, 17.5, 16.5), 9.5, (6.5, 9.5, 12.5), 3.5, 7.5, 11.5, 15.5))
    out = [bx(b, "pages", join=("spine",)), post(x, b[1], b[3], "spine", "pages")]
    for i, y in enumerate(ys):
        out += [il(a0, a1, y, f"l{i}"), il(b0, b1, y, f"r{i}")]
    return out


@glyph("Preview", "a preview: an eye looks at the page", styles=RF)
def preview_page(n):
    c, w, s = S(n, ((8, 10), 3.5, 2.5), ((10, 12), 4.5, 2.5))
    R = (w * w + s * s) / (2 * s)
    lid = Path().M(c[0] - w, c[1]).A(R, c[0] + w, c[1]).A(R, c[0] - w, c[1]).Z().s()
    return page_parts(n) + [Part(lid, name="lid", inner=True, closed=True), sq((c[0] - 1, c[1] - 1, c[0] + 1, c[1] + 1), "pupil")]


@glyph("QuickNote", "a quick note: a sheet with a turned corner", styles=RF)
def quick_note(n):
    a, b, f, l = S(n, (1.5, 14.5, 9.5, ((4.5, 11.5, 5.5), (4.5, 7.5, 8.5))), (1.5, 18.5, 12.5, ((5.5, 14.5, 6.5), (5.5, 10.5, 10.5))))
    return [Part(poly([(a, a), (b, a), (b, f), (f, b), (a, b)], closed=True, r={0: 0.5, 1: 0.5, 4: 0.5}), name="note", fill=True, closed=True, join=("fold",)),
            Part(poly([(b, f), (f, f), (f, b)]), name="fold", inner=True, join=("note",), knock_d=poly([(b - 1, f), (f, f), (f, b - 1)]))] + [il(*q, f"text{i}") for i, q in enumerate(l)]


@glyph("Memo", "a memo pad, bound at the top", styles=RF)
def memo(n):
    b, h, l = S(n, ((2.5, 1.5, 13.5, 14.5), 4, ((4.5, 11.5, 7.5), (4.5, 8.5, 10.5))), ((2.5, 1.5, 17.5, 18.5), 5, ((5.5, 14.5, 8.5), (5.5, 14.5, 11.5), (5.5, 10.5, 14.5))))
    return [bx(b, "pad", join=("band",)), Part(rrect(b[0] - 0.5, b[1] - 0.5, b[2] + 0.5, h, 1), role="solid", name="band", join=("pad",)),
            Part(Path().M(b[0] - 1, h + 0.5).H(b[2] + 1).s(), name="tear", inner=True, only="filled", join=("pad", "band"))] + [il(*q, f"text{i}") for i, q in enumerate(l)]


@glyph("ClipboardList", "a list on a clipboard", styles=RF)
def clipboard_list(n):
    board, clip, ys, d, x0, x1 = S(n, ((2.5, 3.5, 13.5, 14.5), (5.5, 1.5, 10.5, 4.5), (7.5, 10.5), 5, 8.5, 11.5), ((2.5, 3.5, 17.5, 18.5), (6.5, 1.5, 13.5, 5.5), (9.5, 12.5, 15.5), 5, 9.5, 14.5))
    out = [bx(board, "board"), bx(clip, "clip", gap=True)]
    for i, y in enumerate(ys):
        out += [sq((d, y - 0.5, d + S(n, 1, 2), y + 0.5), f"dot{i}"), il(x0, x1, y, f"line{i}")]
    return out


mirrored("ClipboardListMirrored", "ClipboardList")


@glyph("QRCode", "a code for the camera", styles=RO)
def qr_code(n):
    k, dot, blocks = S(n, (4, (3, 4), ((10, 10, 12, 12), (13, 13, 15, 15), (13, 10, 15, 12))),
                       (6, (3, 6), ((12, 12, 15, 15), (16, 16, 19, 19), (16, 12, 19, 15))))
    far, out = n - 1.5 - k, []
    for i, (x, y) in enumerate(((1.5, 1.5), (far, 1.5), (1.5, far))):
        out += [bx((x, y, x + k, y + k), f"eye{i}", 0, fill=False), sq((x + dot[0] - 1.5, y + dot[0] - 1.5, x + dot[1] - 1.5, y + dot[1] - 1.5), f"dot{i}", inner=False)]
    return out + [sq(q, f"m{i}", inner=False, join=tuple(f"m{j}" for j in range(len(blocks)))) for i, q in enumerate(blocks)]


# ---- people
def small_person(c, r, b, name="", **kw):
    return [Part(circle(*c, r), name=f"head{name}", closed=True, **kw), Part(body(*b), name=f"body{name}", closed=True, **kw)]


@glyph("Admin", "an administrator: a person with a shield", styles=RF, offcentre=True)
def admin(n):
    return cut_back(raw("Contact", n), badge(n, "shield"))


@glyph("GuestUser", "a guest: a person for a limited time", styles=RF, offcentre=True)
def guest_user(n):
    parts = cut_back(raw("Contact", n), badge(n, "clock"))
    for p in parts:
        p.d = p.d.replace("M7.6 14.5", "M7.5 14.5")                     # the foot of the body ends on a pixel, a full pixel from the clock
    return parts


@glyph("SwitchUser", "switch to another user", styles=RF)
def switch_user(n):
    a, b, y0, y1, k = S(n, (10.5, 14.5, 3.5, 9.5, 2), (13.5, 18.5, 4.5, 9.5, 2))
    return [p for p in raw("AddFriend", n) if p.fill] + pointer(a, y0, b, y0, k, 0) + pointer(b, y1, a, y1, k, 1)


@glyph("OtherUser", "another user: one person behind another", styles=RF)
def other_user(n):
    c, r, b, x, b2 = S(n, ((6, 5), 2.5, (1.5, 9.5, 10.5, 14.5, 3.0), 10, [(11.5, 9.5), (14.5, 9.5), (14.5, 14.5), (12.5, 14.5)]), ((7, 6), 3.5, (1.5, 11.5, 12.5, 18.5, 4.0), 12, [(14.5, 11.5), (18.5, 11.5), (18.5, 18.5), (14.5, 18.5)]))
    return small_person(c, r, b, fill=True) + [Part(arc(x, c[1], r, 270, 90), name="head2"), Part(poly(b2, r={1: S(n, 2.5, 3.5), 2: 0.5}), name="body2")]


@glyph("Contact2", "an account picture: a person in a ring", styles=RF)
def contact2(n):
    c, r, h, hr, b = S(n, (8, 6.5, (8, 6), 1.5, (4.5, 9.5, 11.5, 2.0)), (10, 8.5, (10, 7), 2.5, (5.5, 12.5, 14.5, 3.0)))
    x0, y, x1, R = b
    foot = c + math.sqrt(r * r - (c - x0) ** 2)
    chest = Path().M(x0, foot).V(y + R).A(R, x0 + R, y).H(x1 - R).A(R, x1, y + R).V(foot).s()
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True, join=("chest",)), Part(circle(*h, hr), name="head", inner=True, closed=True, knock_solid=True),
            Part(chest, name="chest", inner=True, join=("ring",), knock_solid=True, knock_d=Path().M(x0 - 0.5, math.floor(foot - 0.5)).V(y + R).A(R + 0.5, x0 + R, y - 0.5).H(x1 - R).A(R + 0.5, x1 + 0.5, y + R).V(math.floor(foot - 0.5)).Z().s())]


def id_card(n, upright=False):
    if upright:
        b, slot, c, r, p = S(n, ((3.5, 2.5, 12.5, 14.5), (6.5, 9.5, 4.5), (8, 8), 1, (5, 10, 11, 13, 2.0)), ((3.5, 2.5, 16.5, 18.5), (8.5, 11.5, 4.5), (10, 9), 2, (6, 12, 14, 17, 2.5)))
        head_ = [sq((c[0] - 1, c[1] - 1, c[0] + 1, c[1] + 1), "head", r=0.5)] if n == 16 else [Part(circle(*c, r), role="solid", name="head", inner=True)]
        band = S(n, (7, 0.0, 9, 2), (9, 0.0, 11, 2))
        return [bx(b, "card", join=("band",)), il(*slot, "slot")] + head_ + [Part(body(*p), role="solid", name="person", inner=True), sq((band[0], 1, band[2], 2), "band", inner=False, join=("card",))]
    b, h, p, l = S(n, ((1.5, 3.5, 14.5, 12.5), (4, 5, 6, 7), (3, 8, 7, 11, 1.5), ((9.5, 12.5, 6.5), (9.5, 12.5, 9.5))), ((1.5, 4.5, 18.5, 15.5), (5, 7, 7, 9), (3, 10, 9, 13, 2.0), ((11.5, 15.5, 8.5), (11.5, 15.5, 11.5))))
    return [bx(b, "card"), sq(h, "head", r=0.5), Part(body(*p), role="solid", name="person", inner=True)] + [il(*q, f"text{i}") for i, q in enumerate(l)]


glyph("ContactInfo", "a contact card", styles=RF)(lambda n: id_card(n))
glyph("IDBadge", "an identity badge", styles=RF)(lambda n: id_card(n, True))
mirrored("ContactInfoMirrored", "ContactInfo")


@glyph("Group", "a group of three people", styles=RF)
def group(n):
    c, r, b, h, side = S(n, ((8, 4), 1.5, (5.5, 8.5, 10.5, 14.5, 2.0), (3, 5, 1.5), [(3.5, 13.5), (1.5, 13.5), (1.5, 9.5), (3.5, 9.5)]), ((10, 4), 2.5, (6.5, 9.5, 13.5, 18.5, 3.0), (3.5, 7.5, 2), [(4.5, 16.5), (1.5, 16.5), (1.5, 11.5), (4.5, 11.5)]))
    left_ = [Part(circle(*h), name="h", closed=True, fill=True), Part(poly(side, r={1: 0.5, 2: S(n, 1.5, 2)}), name="b")]
    right_ = [copy_part(p) for p in flip(left_, n)]
    for p in right_:
        p.name += "r"
    return small_person(c, r, b, fill=True) + left_ + right_


@glyph("Accounts", "accounts: an at sign", styles=RO)
def accounts(n):
    c, r, i, x = S(n, (8, 6.5, 2.5, 10.5), (10, 8.5, 3.5, 13.5))
    t = S(n, 2, 2.5)
    end = (c + r * math.cos(math.radians(50)), c + r * math.sin(math.radians(50)))
    ring = Path().M(*end).A(r, c + r, c, large=1).V(c + S(n, 0.5, 1)).A(t, x, c + S(n, 0.5, 1)).V(c - i).s()
    return [Part(ring, name="ring", join=("a",)), Part(circle(c, c, i), name="a", closed=True, join=("ring",))]


# ---- everyday things
@glyph("Leaf", "a leaf: saves energy", styles=RF)
def leaf_glyph(n):
    a, b, r, v = S(n, (3.5, 1.5, 7, ((1.5, 14.5), (9.5, 6.5))), (4.5, 1.5, 9, ((1.5, 18.5), (12.5, 7.5))))
    x1 = n - 1.5
    y1 = S(n, 12.5, 15.5)
    return [Part(leaf(a, b, x1, y1, r), name="leaf", fill=True, closed=True, join=("vein",)),
            Part(poly([(a, y1), v[1]]), name="vein", inner=True, join=("leaf", "stalk"), knock_d=poly([(a + 1, y1 - 1), v[1]])),
            Part(poly([v[0], (a, y1)]), name="stalk", join=("leaf", "vein"))]


@glyph("LeafTwo", "two leaves on a stem: saves more energy", styles=RF)
def leaf_two(n):
    big, small, stem, y = S(n, ((8.5, 1.5, 14.5, 7.5, 4), (1.5, 5.5, 5.5, 9.5, 3), 7.5, 14.5), ((10.5, 1.5, 18.5, 9.5, 5), (1.5, 6.5, 7.5, 12.5, 4), 9.5, 18.5))
    left_ = leaf(n - small[2], small[1], n - small[0], small[3], small[4])
    p = Part(left_, name="small", fill=True, closed=True, join=("twig",))
    p = flip([p], n)[0]
    return [Part(leaf(*big), name="big", fill=True, closed=True, join=("stem",)), p,
            Part(poly([(big[0], big[3]), (stem, big[3] + 1), (stem, y)]), name="stem", join=("big", "twig")), Part(poly([(small[2], small[3]), (stem, small[3] + stem - small[2])]), name="twig", join=("small", "stem"))]


@glyph("Cafe", "a cafe: a hot cup", styles=RF)
def cafe(n):
    x0, x1, y0, y1, r, ear, steam, s0, s1, y = S(n, (2.5, 10.5, 5.5, 11.5, 3, (13.5, 6.5, 9.5), (4.5, 6.5, 8.5), 1.5, 3.5, 14.5), (2.5, 13.5, 6.5, 14.5, 4, (17.5, 8.5, 12.5), (5.5, 8, 10.5), 1.5, 4.5, 18.5))
    cup = Path().M(x0, y0).H(x1).V(y1 - r).A(r, x1 - r, y1).H(x0 + r).A(r, x0, y1 - r).Z().s()
    k = (ear[2] - ear[1]) / 2
    handle = Path().M(x1, ear[1]).H(ear[0] - k).A(k, ear[0] - k, ear[2]).H(x1).s()
    return [Part(cup, name="cup", fill=True, closed=True, join=("handle",)), Part(handle, name="handle", join=("cup",)), bar_h(x0, x1, y, "saucer")] + \
           [bar_v(x, s0, s1, f"steam{i}") for i, x in enumerate((steam[0], steam[2]))]


@glyph("Bug", "a fault in a program: a beetle", styles=RF)
def bug(n):
    b, r, h, ys, k, ant = S(n, ((4.5, 4.5, 11.5, 14.5), 3.5, 7.5, (7.5, 10.5, 13.5), 3, 2), ((5.5, 5.5, 14.5, 18.5), 4.5, 9.5, (9.5, 12.5, 16.5), 4, 3))
    c = n / 2
    out = [bx(b, "body", r, join=("neck", "wings") + tuple(f"{s}{i}" for s in "lr" for i in range(4))), Part(Path().M(b[0], h).H(b[2]).s(), name="neck", inner=True, join=("body", "l0", "r0"), knock_d=Path().M(b[0] + 1.5, h + 0.5).H(b[2] - 1.5).s(), knock_w=2)]
    a = b[0]
    low = b[0] - 2.5
    legs = [[(1.5, h - S(n, 1, 2)), (1.5 + S(n, 1, 2), h), (b[0], h)], [(1.5, ys[1]), (b[0], ys[1])], [(2.5, n - 1.5), (b[0], n - 1.5 - low)], [(a, 1.5), (a + ant + 0.5, 2 + ant)]]
    left_ = [Part(poly(q), name=f"l{i}", join=("body", "neck", "lb")) for i, q in enumerate(legs)] + [px(*legs[0][1], name="lb", join=("l0", "r0"))]
    right_ = [copy_part(p) for p in flip(left_, n)]
    for p in right_:
        p.name = "r" + p.name[1:]
    return out + [sq((c - 1, h + S(n, 2.5, 3.5), c + 1, h + S(n, 4.5, 5.5)), "spot")] + left_ + right_


@glyph("Puzzle", "a piece of a puzzle: an add-in", styles=RF)
def puzzle(n):
    x0, y0, x1, y1, r = S(n, (1.5, 4.5, 11.5, 14.5, 2), (1.5, 5.5, 14.5, 18.5, 2.5))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    p = Path().M(x0, y0).H(cx - r).V(y0 - 1).A(r, cx + r, y0 - 1).V(y0).H(x1).V(cy - r).H(x1 + 1).A(r, x1 + 1, cy + r).H(x1).V(y1).H(x0).V(cy + r).H(x0 + 1).A(r, x0 + 1, cy - r, sweep=0).H(x0).Z().s()
    return [Part(p, name="piece", fill=True, closed=True)]


@glyph("HeartBroken", "a broken heart: no longer liked", styles=RF)
def heart_broken(n):
    crack = S(n, [(7.5, 5.5), (6.5, 6.5), (9.5, 9.5), (8.5, 10.5)], [(9.5, 6.5), (7.5, 8.5), (11.5, 12.5), (10.5, 13.5)])
    return [Part(heart_path(n), name="heart", fill=True, closed=True), Part(poly(crack), name="crack", inner=True)]


@glyph("Health", "health: a heart with a cross", styles=RF)
def health(n):
    a, b = S(n, ((7, 5, 9, 11), (5, 7, 11, 9)), ((9, 6, 11, 14), (6, 9, 14, 11)))
    return [Part(heart_path(n), name="heart", fill=True, closed=True), sq(a, "up", join=("across",)), sq(b, "across", join=("up",))]


@glyph("PieSingle", "a pie chart with one slice set apart", styles=RF)
def pie_single(n):
    c, d, r = S(n, ((7.5, 8.5), (9.5, 6.5), 6), ((9.5, 10.5), (11.5, 8.5), 8))
    r2 = S(n, 5, 7)
    pie = Path().M(*c).H(c[0] + r).A(r, c[0], c[1] - r, large=1).Z().s()
    cut = Path().M(*d).V(d[1] - r2).A(r2, d[0] + r2, d[1]).Z().s()
    return [Part(pie, name="pie", fill=True, closed=True), Part(cut, name="slice", fill=True, closed=True)]


@glyph("AreaChart", "an area chart", styles=RF)
def area_chart(n):
    ax, a = S(n, ([(1.5, 1.5), (1.5, 14.5), (14.5, 14.5)], [(4.5, 11.5), (4.5, 8.5), (7.5, 5.5), (9.5, 7.5), (14.5, 2.5), (14.5, 11.5)]),
              ([(1.5, 1.5), (1.5, 18.5), (18.5, 18.5)], [(4.5, 15.5), (4.5, 10.5), (8.5, 6.5), (11.5, 9.5), (18.5, 2.5), (18.5, 15.5)]))
    return [Part(poly(ax, r=0.5), name="axes"), Part(poly(a, closed=True), name="area", fill=True, closed=True)]


def stock(n):
    line_, (x, y), k = S(n, ([(1.5, 11.5), (5.5, 7.5), (8.5, 10.5)], (14.5, 4.5), 4), ([(1.5, 14.5), (6.5, 9.5), (10.5, 13.5)], (18.5, 5.5), 5))
    hd = [(x - k, y), (x, y), (x, y + k)]
    ends = [px(*line_[0], name="start", join=("line",))] + [px(*q, name=f"end{i}", acc=True, join=("head", "line")) for i, q in enumerate(hd)]
    return [Part(poly(line_ + [(x - 1, y + 1)]), name="line", join=("head", "start", "end1")), Part(poly(hd), name="head", acc=True, join=("line", "end0", "end1", "end2"))] + ends


glyph("StockUp", "the price goes up", styles=("regular", "accent"))(stock)
glyph("StockDown", "the price goes down", styles=("regular", "accent"))(lambda n: flip(stock(n), n, rows=True))


@glyph("Bullseye", "a target", styles=RF)
def bullseye(n):
    c, r, i = S(n, (8, 6.5, 3.5), (10, 8.5, 4.5))
    return [Part(circle(c, c, r), name="ring", fill=True, closed=True), Part(circle(c, c, i), name="inner", inner=True, closed=True), Part(circle(c, c, S(n, 1, 2)), role="solid", name="centre", inner=True)]


@glyph("Equalizer", "an equalizer: three sliders", styles=("regular", "accent"))
def equalizer(n):
    xs, ys = S(n, ((2.5, 7.5, 12.5), (9, 4, 7)), ((2.5, 9.5, 16.5), (12, 5, 9)))
    out = []
    for i, (x, y) in enumerate(zip(xs, ys)):
        out += [sq((x - 1.5, y, x + 1.5, y + 3), f"knob{i}", inner=False, acc=True, r=0.5), bar_v(x, 1.5, y - 1.5, f"up{i}"), bar_v(x, y + 4.5, n - 1.5, f"down{i}")]
    return out


@glyph("Drop", "a drop of liquid", styles=RF)
def drop(n):
    c, r, tip = S(n, ((7.5, 9.5), 5.0, 1.5), ((9.5, 12.5), 6.0, 1.5))
    a, b = tangent_pts((c[0], tip), c, r)
    lo, hi = sorted((a, b))
    return [Part(Path().M(c[0], tip).L(*hi).A(r, *lo, large=1).Z().s(), name="drop", fill=True, closed=True),
            Part(arc(c[0], c[1], S(n, 2, 3), 90, 180), name="shine", inner=True)]


@glyph("Safe", "a safe", styles=RF)
def safe(n):
    b, c, r, f, hinge = S(n, ((1.5, 1.5, 14.5, 12.5), (8, 7), 2.5, (13.5, 14.5), (3.5, 12.5)), ((1.5, 1.5, 18.5, 16.5), (10, 9), 3.5, (17.5, 18.5), (4.5, 15.5)))
    return [bx(b, "body"), Part(circle(*c, r), name="dial", inner=True, closed=True), sq((c[0] - 1, c[1] - 1, c[0] + 1, c[1] + 1), "knob")] + \
           [bar_v(x, b[3], f[1], f"foot{i}", join=("body",)) for i, x in enumerate(hinge)]


def alarm(n):
    c, r, hands, bell, foot = S(n, ((8, 8), 5.5, [(7.5, 5.5), (7.5, 8.5), (9.5, 8.5)], [(1.5, 3.5), (3.5, 1.5)], [(3.5, 12.5), (1.5, 14.5)]), ((10, 10), 7.5, [(9.5, 5.5), (9.5, 10.5), (12.5, 10.5)], [(1.5, 4.5), (4.5, 1.5)], [(4.5, 15.5), (2.5, 17.5)]))
    left_ = [Part(poly(bell), name="bell0"), Part(poly(foot), name="foot0", join=("face",))]
    right_ = [copy_part(p) for p in flip(left_, n)]
    for p in right_:
        p.name = p.name[:-1] + "1"
    return [Part(circle(*c, r), name="face", fill=True, closed=True, join=("foot0", "foot1")), Part(poly(hands), name="hands", inner=True)] + left_ + right_


glyph("Reminder", "a reminder: an alarm clock", styles=RO)(alarm)
glyph("ReminderFill", "a reminder, solid", styles=RO)(lambda n: solid(alarm(n)))


# ---------------------------------------------------------------- batch: ink, emoji, clipping, sparkles
def corner_ink(x, y, name):
    """The outer point of a corner whose two sides run diagonally: it inks the pixel that a round join leaves grey, and does not stand out."""
    return Part(poly([(x, y - 0.7), (x + 0.7, y), (x, y + 0.7), (x - 0.7, y)], closed=True, r=0.15), role="solid", name=name, join=("barrel", "nib"))


def pen_shape(x, y, w, h, tip=True):
    """A pen that points down and to the left: its nib in the pixel (x, y), its barrel w across and h long (45 degrees)."""
    a, b = (x + 2, y - 2 - w), (x + 2 + w, y - 2)
    out = [Part(poly([a, (a[0] + h, a[1] - h), (b[0] + h, b[1] - h), b], closed=True), name="barrel", fill=True, closed=True, join=("nib", "end0", "end1", "end2", "end3"))] + [corner_ink(*q, f"end{i}") for i, q in enumerate(((a[0] + h, a[1] - h), (b[0] + h, b[1] - h), a, b))]
    if tip:
        out.append(Part(poly([a, b, (x + 1, y + 0.5), (x - 0.5, y + 0.5), (x - 0.5, y - 1)], closed=True), role="solid", name="nib", acc=True, join=("barrel", "end2", "end3")))
    return out


def wide_rule(x0, x1, y, name, frame, up=False, k=2):
    """A line across a frame, whose cut in Filled is k px high, below its upper edge or (up) above its lower one."""
    return Part(Path().M(x0, y).H(x1).s(), name=name, inner=True, join=(frame,), knock_d=rrect(x0 + 0.5, y + 0.5 - k if up else y - 0.5, x1 - 0.5, y + 0.5 if up else y - 0.5 + k, 0), knock_solid=True)


def upright(n, kind):
    """A writing tool that stands on its tip."""
    m = mid(n)
    if kind == "nib":
        p, hole, slit = S(n, ([(5.5, 1.5), (9.5, 1.5), (9.5, 4.5), (12.5, 7.5), (12.5, 9.5), (7.5, 14.5), (2.5, 9.5), (2.5, 7.5), (5.5, 4.5)], (6, 7, 9, 9), 13.5),
                          ([(6.5, 1.5), (12.5, 1.5), (12.5, 5.5), (16.5, 9.5), (16.5, 11.5), (9.5, 18.5), (2.5, 11.5), (2.5, 9.5), (6.5, 5.5)], (8, 9, 11, 12), 17.5))
        return [Part(poly(p, closed=True), name="nib", fill=True, closed=True, join=("slit", "collar", "point")), sq(hole, "hole", r=0.5, join=("slit",)),
                Part(Path().M(m, hole[3]).V(slit).s(), name="slit", inner=True, join=("nib", "hole", "point"), knock_d=Path().M(m, hole[3]).V(slit - 1).s()), px(m, p[5][1], name="point", join=("nib", "slit"))]
    if kind == "marker":
        p, cap, tip = S(n, ([(4.5, 1.5), (10.5, 1.5), (10.5, 7.5), (8.5, 9.5), (6.5, 9.5), (4.5, 7.5)], 4.5, [(6, 11), (9, 11), (9, 13), (6, 15)]),
                        ([(5.5, 1.5), (13.5, 1.5), (13.5, 9.5), (11.5, 11.5), (7.5, 11.5), (5.5, 9.5)], 5.5, [(7, 13), (12, 13), (12, 16), (7, 19)]))
        return [Part(poly(p, closed=True, r={0: 0.5, 1: 0.5}), name="body", fill=True, closed=True, join=("cap",)), wide_rule(p[0][0], p[1][0], cap, "cap", "body"), Part(poly(tip, closed=True), role="solid", name="tip", acc=True)]
    h, y0, y1, d = {"pencil": S(n, (3, 4.5, 9.5, 4), (4, 5.5, 12.5, 5)), "pen": S(n, (2, 7.5, 11.5, 2), (3, 9.5, 14.5, 3))}[kind]
    x0, x1, a = m - h, m + h, y1 + d
    out = [Part(poly([(x0, 1.5), (x1, 1.5), (x1, y1), (m, a), (x0, y1)], closed=True, r={0: 0.5} if kind == "pen" else {0: 0.5, 1: 0.5}), name="body", fill=True, closed=True, join=("point", "band", "wood", "clip")),
           sq((m - 0.5, a - 0.5, m + 0.5, n - 1), "point", inner=False, acc=True, join=("body",)), wide_rule(x0, x1, y0, "band", "body", k=S(n, 2, 3) if kind == "pencil" else 2)]
    if kind == "pencil":
        return out + [wide_rule(x0, x1, y1, "wood", "body", up=True, k=S(n, 2, 3))]
    return out + [bar_v(x1 + 2, 1.5, S(n, 6.5, 8.5), "clip"), sq((x1, 1, x1 + 2, 2), "hook", inner=False, join=("clip", "body"))]


glyph("Pencil", "a pencil, to write with ink", styles=("regular", "accent"))(lambda n: upright(n, "pencil"))
glyph("PencilFill", "a pencil, solid", styles=RO)(lambda n: solid(upright(n, "pencil")))
glyph("Pen", "a pen with a clip", styles=("regular", "filled", "accent"), offcentre=True)(lambda n: upright(n, "pen"))
glyph("Marker", "a marker", styles=("regular", "filled", "accent"))(lambda n: upright(n, "marker"))
glyph("CalligraphyPen", "a calligraphy pen: its nib", styles=RO)(lambda n: upright(n, "nib"))
glyph("CalligraphyFill", "a calligraphy pen, solid", styles=RO)(lambda n: solid(upright(n, "nib")))


def squiggle(n, x1=None):
    y, k = S(n, (14.5, 2), (18.5, 3))
    pts = [(1.5, y), (1.5 + k, y - k), (1.5 + 2 * k, y), (1.5 + 3 * k, y - k), (1.5 + 4 * k, y)]
    return Part(poly(pts + ([(x1, y)] if x1 else [])), name="ink", acc=True, join=("knee",))


def written(n):
    """The squiggle and the line it runs out in; the pixel where they meet is inked whole."""
    y, k = S(n, (14.5, 2), (18.5, 3))
    return [squiggle(n, n - 1.5), px(1.5 + 4 * k, y, name="knee", acc=True, join=("ink",))]


def ink_pen(n):
    return plain(pen_shape(*S(n, (4.5, 10.5, 3, 4), (5.5, 13.5, 4, 6)))) + written(n)


def takes_colour(parts, *names):
    """Only the parts that take the colour of the ink, where they stand in the whole symbol."""
    keep = [p for p in parts if p.name in names]
    for p in keep:
        p.join, p.acc, p.inner = tuple(q for q in p.join if q in names), False, False
    return keep


glyph("InkingTool", "write with a pen", styles=("regular", "accent"))(ink_pen)
glyph("InkingToolFill", "write with a pen, solid", styles=RO)(lambda n: solid(ink_pen(n)))
glyph("InkingToolFill2", "the part of the pen that takes the ink colour", styles=RO, offcentre=True, small=True)(lambda n: takes_colour(ink_pen(n), "nib", "ink", "knee"))
glyph("HighlightFill", "highlight, solid", styles=RO)(lambda n: solid(raw("Highlight", n)))
glyph("HighlightFill2", "the part of the highlighter that takes the ink colour", styles=RO, offcentre=True, small=True)(lambda n: solid([p for p in raw("Highlight", n) if p.name in ("tip", "ink")]))


def eraser(n, big=False):
    """An eraser that lies on its corner, its sleeve above the seam."""
    p, seam = S(n, ([(1.5, 8.5), (8.5, 1.5), (13.5, 6.5), (6.5, 13.5)], ((4.5, 5.5), (9.5, 10.5))), ([(1.5, 11.5), (11.5, 1.5), (17.5, 7.5), (7.5, 17.5)], ((5.5, 7.5), (11.5, 13.5)))) if big else \
        S(n, ([(3.5, 6.5), (8.5, 1.5), (12.5, 5.5), (7.5, 10.5)], ((5.5, 4.5), (9.5, 8.5))), ([(4.5, 8.5), (11.5, 1.5), (16.5, 6.5), (9.5, 13.5)], ((7.5, 5.5), (12.5, 10.5))))
    k = [(seam[0][0] + 1, seam[0][1] + 1), (seam[1][0] - 1, seam[1][1] - 1)]
    return [Part(poly(p, closed=True), name="eraser", fill=True, closed=True, join=("seam",)), Part(poly(list(seam)), name="seam", inner=True, join=("eraser",), knock_d=poly(k))]


def erase_tool(n):
    return eraser(n, True) + [bar_h(*S(n, (10.5, 14.5, 14.5), (12.5, 18.5, 18.5)), "floor")]


def rubber(n):
    """The part of the eraser below its seam."""
    (e, s, _), _ = (erase_tool(n), 0)
    p = S(n, [(1.5, 8.5), (4.5, 5.5), (9.5, 10.5), (6.5, 13.5)], [(1.5, 11.5), (5.5, 7.5), (11.5, 13.5), (7.5, 17.5)])
    return [Part(poly(p, closed=True), name="rubber", role="solid", join=("edge",)), Part(poly(p, closed=True), name="edge", closed=True, join=("rubber",))]


glyph("EraseTool", "erase", styles=RO)(erase_tool)
glyph("EraseToolFill", "erase, solid", styles=RO)(lambda n: solid(erase_tool(n)))
glyph("EraseToolFill2", "the part of the eraser that takes the colour", styles=RO, offcentre=True, small=True)(rubber)

_FLOOR = (14.5, 18.5)
for _name, _say, _what in (
        ("StrokeErase", "erase whole strokes: the line under the eraser goes", lambda n, y: [bar_h(1.5, S(n, 4.5, 6.5), y, "ink")] + [px(x, y, name=f"gone{i}") for i, x in enumerate(S(n, (7.5, 10.5, 13.5), (9.5, 13.5, 17.5)))]),
        ("StrokeErase2", "erase a stroke: a wave under the eraser", lambda n, y: written(n)),
        ("PointErase", "erase a point: a gap in the line under the eraser", lambda n, y: [bar_h(1.5, S(n, 4.5, 6.5), y, "ink0"), bar_h(S(n, 10.5, 13.5), n - 1.5, y, "ink1")]),
        ("SmallErase", "a small eraser", lambda n, y: [sq(S(n, (1, 13, 3, 15), (1, 17, 3, 19)), "size", inner=False)]),
        ("LargeErase", "a large eraser", lambda n, y: [Part(circle(*S(n, (3, 13, 2), (4, 16, 3))), role="solid", name="size")]),
        ("ClearAllInk", "erase everything: a cross under the eraser", lambda n, y: [Part(poly(list(q)), name=f"x{i}", join=("x0", "x1")) for i, q in enumerate(S(n, (((1.5, 11.5), (4.5, 14.5)), ((4.5, 11.5), (1.5, 14.5))), (((1.5, 14.5), (5.5, 18.5)), ((5.5, 14.5), (1.5, 18.5)))))] + [bar_h(S(n, 7.5, 9.5), n - 1.5, y, "floor")])):
    glyph(_name, _say, styles=RF, offcentre=True)(lambda n, w=_what: [p for q in (moved(eraser(n), *S(n, (2, 0), (2, 0))), w(n, S(n, *_FLOOR))) for p in q])
for _name in ("StrokeErase", "PointErase", "ClearAllInk"):
    mirrored(f"{_name}Mirrored", _name)


@glyph("PenWorkspace", "the ink workspace: a pen on the screen", styles=("regular", "accent"), offcentre=True)
def pen_workspace(n):
    s, pen = S(n, ([(4.5, 11.5), (1.5, 11.5), (1.5, 1.5), (14.5, 1.5), (14.5, 3.5)], (6.5, 14.5, 2, 4)), ([(5.5, 14.5), (1.5, 14.5), (1.5, 1.5), (18.5, 1.5), (18.5, 4.5)], (8.5, 18.5, 3, 5)))
    return [Part(poly(s, r=0.5), name="screen")] + pen_shape(*pen)


@glyph("PenPalette", "a pen and its colours", styles=("regular", "filled", "accent"))
def pen_palette(n):
    b, ds, x0, x1, y = S(n, ((1.5, 1.5, 6.5, 14.5), (3, 7, 11), 9.5, 13.5, 11.5), ((1.5, 1.5, 7.5, 18.5), (4, 9, 14), 11.5, 17.5, 14.5))
    m, h = (x0 + x1) / 2, (x1 - x0) / 2
    d = S(n, 3, 4)
    return [bx(b, "palette")] + [sq((d, v, d + S(n, 2, 1), v + S(n, 2, 2)) if n == 16 else (3, v, 6, v + 3), f"dot{i}") for i, v in enumerate(S(n, (3, 7, 11), (3, 8, 14)))] + \
           [Part(poly([(x0, 1.5), (x1, 1.5), (x1, y), (m, y + h), (x0, y)], closed=True, r={0: 0.5, 1: 0.5}), name="pen", fill=True, closed=True, join=("point",)), sq((m - 0.5, y + h - 0.5, m + 0.5, n - 1), "point", inner=False, acc=True, join=("pen",))]


@glyph("PenTips", "pen tips, from fine to broad: a pen and the lines it writes", styles=RFA)
def pen_tips(n):
    (x0, x1, y, a), rows = S(n, ((1.5, 5.5, 11.5, 13.5), ((8, 2, 15, 3), (8, 6, 15, 8), (8, 11, 15, 14))), ((1.5, 7.5, 14.5, 17.5), ((10, 2, 19, 3), (10, 7, 19, 9), (10, 13, 19, 17))))
    m = (x0 + x1) / 2
    return [Part(poly([(x0, 1.5), (x1, 1.5), (x1, y), (m, a), (x0, y)], closed=True, r={0: 0.5, 1: 0.5}), name="pen", fill=True, closed=True, join=("point",)), sq((m - 0.5, a - 0.5, m + 0.5, n - 1), "point", inner=False, join=("pen",))] + \
           [sq(q, f"line{i}", inner=False, acc=True, r=(q[3] - q[1]) / 2 if q[3] - q[1] > 1 else 0) for i, q in enumerate(rows)]


mirrored("PenWorkspaceMirrored", "PenWorkspace")
mirrored("PenPaletteMirrored", "PenPalette")
mirrored("PenTipsMirrored", "PenTips")


@glyph("Ruler", "a ruler", styles=RF)
def ruler(n):
    b, marks = S(n, ((1.5, 3.5, 14.5, 11.5), ((4.5, 5.5), (7.5, 7.5), (10.5, 5.5))), ((1.5, 5.5, 18.5, 14.5), ((5.5, 8.5), (9.5, 10.5), (13.5, 8.5))))
    return [bx(b, "ruler", join=("t0", "t1", "t2"))] + [Part(Path().M(x, b[1]).V(y).s(), name=f"t{i}", inner=True, join=("ruler",), knock_d=Path().M(x, b[1] - 1).V(y).s()) for i, (x, y) in enumerate(marks)]


@glyph("Protractor", "a protractor", styles=RF)
def protractor(n):
    c, y, R, k, up, diag = S(n, (8, 11.5, 6.5, 1.5, (4.5, 6.5), 1), (10, 14.5, 8.5, 2.5, (5.5, 8.5), 1))
    y0 = y - 1
    w0 = y - S(n, 1.5, 1)
    a, m = S(n, (3.5, 6.5), (4.5, 8.5)), mid(n)
    marks = [((m, up[0]), (m, up[1])), (a, (a[0] + diag, a[1] + diag)), ((n - a[0], a[1]), (n - a[0] - diag, a[1] + diag))]
    return [Part(Path().M(c - R, y).V(y0).A(R, c + R, y0).V(y).Z().s(), name="body", fill=True, closed=True, join=("window", "m0", "m1", "m2")),
            Part(Path().M(c - k, y).V(w0).A(k, c + k, w0).V(y).s(), name="window", inner=True, join=("body",), knock_solid=True, knock_d=Path().M(c - k - 0.5, y - 0.5).V(w0 + S(n, 1, 0.5)).A(k + 0.5, c + k + 0.5, w0 + S(n, 1, 0.5)).V(y - 0.5).Z().s())] + \
           [Part(poly(list(q)), name=f"m{i}", inner=True, join=("body",), knock_solid=i > 0, knock_d=poly([(q[0][0], q[0][1] + 1), q[1]]) if i == 0 else "".join(rrect(x - 0.5, y - 0.5, x + 0.5, y + 0.5, 0) for x, y in (q[1], (2 * q[1][0] - q[0][0], 2 * q[1][1] - q[0][1])))) for i, q in enumerate(marks)]


def low_hand(n):
    """The same hand lower down, with room above its fingertip."""
    if n == 16:
        d = Path().M(5.5, 11.5).V(6).A(1.5, 8.5, 6).V(9.5).H(11.5).A(2, 13.5, 11.5).V(14.5).H(4.5).L(1.5, 11.5).L(3.5, 9.5).Z()
    else:
        d = Path().M(7.5, 14.5).V(7.5).A(2, 11.5, 7.5).V(11.5).H(14.5).A(3, 17.5, 14.5).V(18.5).H(7.5).L(2.5, 13.5).L(4.5, 11.5).Z()
    return Part(d.s(), name="hand", fill=True, closed=True)


def turned(p, n):
    """The same part upside down."""
    out = []
    for c, a in _cmds(p.d):
        a = list(a)
        if c == "V":
            a = [n - a[0]]
        elif c == "A":
            a[4], a[6] = 1 - a[4], n - a[6]
        elif c != "H":
            a = [n - v if i % 2 else v for i, v in enumerate(a)]
        out.append(c + " ".join(fmt(v) for v in a))
    p.d = "".join(out)
    return p


@glyph("FingerInking", "write with a finger", styles=("regular", "accent"))
def finger_inking(n):
    return [turned(low_hand(n), n), bar_h(1.5, n - 1.5, n - 1.5, "ink", acc=True)]


@glyph("InkingCaret", "write at the caret", styles=("regular", "accent"), offcentre=True)
def inking_caret(n):
    x, k, pen = S(n, (3.5, 2, (7.5, 14.5, 2, 3)), (4.5, 3, (9.5, 18.5, 3, 4)))
    return [bar_h(x - k, x + k, 1.5, "top", join=("stem",)), bar_v(x, 1.5, n - 1.5, "stem", join=("top", "foot")), bar_h(x - k, x + k, n - 1.5, "foot", join=("stem",))] + pen_shape(*pen)


def ribbon(n):
    top, h = S(n, ([(1.5, 5.5), (5.5, 1.5), (10.5, 6.5), (14.5, 2.5)], 8), ([(1.5, 6.5), (6.5, 1.5), (13.5, 8.5), (18.5, 3.5)], 10))
    pts = top + [(x, y + h) for x, y in reversed(top)]
    return [Part(poly(pts, closed=True), name="ribbon", fill=True, closed=True, join=tuple(f"v{i}" for i in range(8)))] + [px(*q, name=f"v{i}", join=("ribbon",)) for i, q in enumerate(pts)]


glyph("InkingColorOutline", "the colour of the ink: a band of ink, its edge", styles=RO)(ribbon)
glyph("InkingColorFill", "the colour of the ink: a band of ink, its fill", styles=RO)(lambda n: solid(ribbon(n)))


@glyph("BrushSize", "the size of the brush: three dots that grow", styles=RO)
def brush_size(n):
    return [Part(circle(x, n / 2, k), role="solid", name=f"dot{i}") for i, (x, k) in enumerate(S(n, ((2, 1), (6, 2), (12, 3)), ((2, 1), (7, 2), (15, 4))))]


@glyph("Eyedropper", "pick a colour", styles=("regular", "filled", "accent"))
def eyedropper(n):
    tube, collar, grip, tip = S(n, ([(3.5, 8.5), (7.5, 4.5), (11.5, 8.5), (7.5, 12.5)], ((6.5, 3.5), (12.5, 9.5)), [(8.5, 5.5), (12.5, 1.5), (14.5, 3.5), (10.5, 7.5)], [(2.5, 11.5), (4.5, 13.5), (3.5, 14.5), (1.5, 14.5), (1.5, 12.5)]),
                                ([(5.5, 10.5), (10.5, 5.5), (14.5, 9.5), (9.5, 14.5)], ((8.5, 3.5), (16.5, 11.5)), [(11.5, 6.5), (16.5, 1.5), (18.5, 3.5), (13.5, 8.5)], [(4.5, 13.5), (6.5, 15.5), (3.5, 18.5), (1.5, 18.5), (1.5, 16.5)]))
    ink = lambda pts, name, acc, *join: [Part(poly(pts, closed=True), role="solid", name=name, acc=acc, join=(name + "o",) + join), Part(poly(pts, closed=True), name=name + "o", acc=acc, closed=True, join=(name,) + join)]
    return [Part(poly(tube, closed=True), name="tube", fill=True, closed=True, join=("collar", "grip", "gripo")), Part(poly(list(collar)), name="collar", join=("tube", "grip", "gripo"))] + ink(grip, "grip", False, "tube", "collar") + ink(tip, "tip", True)


@glyph("Lasso", "select with a lasso", styles=RO)
def lasso(n):
    from core import ellipse
    c, y, rx, ry, x, r, x1 = S(n, (8, 6, 6.5, 4.5, 4.5, 3, 10.5), (10, 7, 8.5, 5.5, 5.5, 4, 13.5))
    at = y + ry * math.sqrt(1 - ((x - c) / rx) ** 2)
    return [Part(ellipse(c, y, rx, ry), name="loop", closed=True, join=("rope",)), Part(Path().M(x, at).V(n - 1.5 - r).A(r, x + r, n - 1.5, sweep=0).H(x1).s(), name="rope", join=("loop",))]


def draw_line(n):
    return raw("Edit", n) + [bar_h(*S(n, (8.5, 14.5, 14.5), (10.5, 18.5, 18.5)), "ink", acc=True)]


glyph("Draw", "draw", styles=RO)(draw_line)
glyph("DrawSolid", "draw, solid", styles=RO)(lambda n: solid(draw_line(n)))


def humps(n, x, y, k, r, name="script"):
    p = Path().M(x, y)
    for i in range(k):
        p.V(y - S(n, 1, 2)).A(r, x + 2 * r * (i + 1), y - S(n, 1, 2)).V(y)
    return Part(p.s(), name=name, join=("foot",))


@glyph("Handwriting", "handwriting: a pen writes a word", styles=("regular", "accent"), offcentre=True)
def handwriting(n):
    pen, k, y = S(n, (8.5, 9.5, 2, 2), (10.5, 11.5, 3, 3)), S(n, 2, 2.5), n - 1.5
    return [humps(n, 1.5, y, 2, k), px(1.5 + 2 * k, y, name="foot", join=("script",))] + pen_shape(*pen)


@glyph("Handwriting20", "handwriting on a line", styles=("regular", "accent"))
def handwriting20(n):
    """A tall loop and a low one, in one stroke, as in joined-up writing."""
    if n == 16:
        p = Path().M(1.5, 10.5).C(7, 10.5, 11, 1.5, 7, 1.5).C(3, 1.5, 3, 11.5, 7, 10.5).C(9.5, 9.8, 9, 6.5, 10.5, 6.5).C(12.5, 6.5, 9.5, 10.5, 14.5, 10.5)
    else:
        p = Path().M(1.5, 13.5).C(8, 13.5, 12.5, 1.5, 8, 1.5).C(3.5, 1.5, 3.5, 14.5, 8.5, 13.5).C(11.5, 12.5, 11, 8.5, 13, 8.5).C(16, 8.5, 12.5, 13.5, 18.5, 13.5)
    return [Part(p.s(), name="script", acc=True), bar_h(1.5, n - 1.5, S(n, 13.5, 17.5), "line")]


@glyph("SignatureCapture", "sign on a pad", styles=RF)
def signature_capture(n):
    b, w, y = S(n, ((1.5, 2.5, 14.5, 13.5), [(3.5, 8.5), (6.5, 5.5), (6.5, 8.5), (9.5, 5.5), (9.5, 8.5), (12.5, 8.5)], 10.5), ((1.5, 3.5, 18.5, 16.5), [(3.5, 10.5), (7.5, 6.5), (7.5, 10.5), (11.5, 6.5), (11.5, 10.5), (16.5, 10.5)], 13.5))
    return [bx(b, "pad"), Part(poly(w), name="signature", inner=True), il(w[0][0], w[-1][0], y + S(n, 0, 0), "line")]


@glyph("Annotation", "a note in the text", styles=("regular", "accent"), offcentre=True)
def annotation(n):
    l, pen = S(n, ((1.5, 14.5, 2.5), (1.5, 6.5, 6.5), (1.5, 3.5, 10.5)), ((1.5, 18.5, 2.5), (1.5, 8.5, 7.5), (1.5, 5.5, 12.5))), S(n, (6.5, 14.5, 2, 4), (8.5, 18.5, 3, 5))
    return [bar_h(*q, f"text{i}") for i, q in enumerate(l)] + pen_shape(*pen)


glyph("ChromeAnnotate", "write on the page (caption button)", small=True, styles=RO)(lambda n: pen_shape(*S(n, (3.5, 12.5, 3, 4), (4.5, 15.5, 4, 5))))
glyph("ChromeAnnotateContrast", "write on the page (caption button), for high contrast", small=True, styles=RO)(lambda n: solid(pen_shape(*S(n, (3.5, 12.5, 3, 4), (4.5, 15.5, 4, 5)))) + [Part(poly(S(n, [(4.5, 6.5), (9.5, 11.5)], [(5.5, 8.5), (11.5, 14.5)])), name="seam", hole=True, w=1.5)])


@glyph("FormatText", "format the text", styles=("regular", "accent"))
def format_text(n):
    a, y, k, x, ys = S(n, ([(1.5, 12.5), (4.5, 3.5), (7.5, 12.5)], 9.5, 2.5, 10.5, (3.5, 6.5, 9.5, 12.5)), ([(1.5, 15.5), (5.5, 4.5), (9.5, 15.5)], 11.5, 2.95, 12.5, (5.5, 8.5, 11.5, 14.5)))
    return [Part(poly(a), name="a", join=("bar",)), bar_h(k, 2 * a[1][0] - k, y, "bar", join=("a",))] + [bar_h(x, n - 1.5, v, f"text{i}", acc=True) for i, v in enumerate(ys)]


@glyph("Trim", "trim a clip: a handle at each end", styles=("regular", "accent"))
def trim(n):
    y0, y1, x0, x1 = S(n, (4.5, 11.5, 3, 13), (5.5, 14.5, 3, 17))
    ends = ("top", "bottom")
    return [sq((x0 - 2, 2, x0, n - 2), "grip0", inner=False, acc=True, join=ends), sq((x1, 2, x1 + 2, n - 2), "grip1", inner=False, acc=True, join=ends)] + \
           [sq((x0, y - 0.5, x1, y + 0.5), m, inner=False, join=("grip0", "grip1")) for m, y in zip(ends, (y0, y1))]


@glyph("Design", "design: a pair of compasses", styles=RO)
def design(n):
    c, r, left_, right_, tip, brace = S(n, ((8, 3), 1.5, ((7.4, 4.4), (3.5, 14.5)), ((8.6, 4.4), (11.7, 12.5)), (11, 12, 13, 15), (7.5, 62, 118)), ((10, 4), 2.5, ((9.1, 6.4), (4.5, 18.5)), ((10.9, 6.4), (14.6, 16)), (14, 15, 16, 19), (10, 64, 116)))
    legs = ("leg0", "leg1")
    return [Part(circle(*c, r), name="joint", closed=True, join=legs), Part(poly(list(left_)), name="leg0", join=("joint", "brace")), Part(poly(list(right_)), name="leg1", join=("joint", "brace", "tip")),
            sq(tip, "tip", inner=False, join=("leg1", "brace")), Part(arc(*c, *brace), name="brace", join=legs + ("tip",))]


# ---- emoji
def face_ring(n):
    return Part(circle(n / 2, n / 2, n / 2 - 1.5), name="face", fill=True, closed=True)


def eyes(n, left_="dot", right_="dot"):
    """Two eyes: a dot, a wink or a laughing arch each."""
    (a, b), y, w = S(n, ((5, 9), 5, 2), ((6, 12), 6, 2))
    out = []
    for i, (x, k) in enumerate(((a, left_), (b, right_))):
        if k == "dot":
            out.append(sq((x, y, x + w, y + w), f"eye{i}"))
        elif k == "wink":
            out.append(il(x + S(n, -0.5, 0.5) + (0 if i == 0 else 0), x + S(n, 1.5, 2.5), y + 1.5, f"eye{i}"))
        else:
            x0 = x - S(n, 0.5, 0.5) if i == 0 else x + 0.5
            out.append(Part(poly([(x0, y + 1.5), (x0 + 1, y + 0.5), (x0 + 2, y + 1.5)]), name=f"eye{i}", inner=True))
    return out


def open_mouth(n):
    c, y, r = S(n, (8, 9, 3), (10, 11, 4))
    return Part(Path().M(c - r, y).H(c + r).A(r, c - r, y).Z().s(), role="solid", name="mouth", inner=True)


def smile(n):
    return Part(arc(n / 2, n / 2, S(n, 3.5, 4.5), 30, 150), name="smile", inner=True)


glyph("Emoji2", "emoji: an open smile", styles=RF)(lambda n: [face_ring(n)] + eyes(n) + [open_mouth(n)])
glyph("Emoji3", "emoji: a wink", styles=RF)(lambda n: [face_ring(n)] + eyes(n, "dot", "wink") + [smile(n)])
glyph("Emoji4", "emoji: laughing with closed eyes", styles=RF)(lambda n: [face_ring(n)] + eyes(n, "arch", "arch") + [open_mouth(n)])


def face_with(n, mark):
    """A smaller face in the upper left, whole, with its tool at the lower right."""
    c, r, e, m = S(n, ((6, 6), 4.5, ((4, 4, 5, 6), (7, 4, 8, 6)), None), ((8, 8), 6.5, ((5, 5, 7, 8), (9, 5, 11, 8)), [(5.5, 9.5), (6.5, 10.5), (9.5, 10.5), (10.5, 9.5)]))
    face = [Part(circle(*c, r), name="face", fill=True, closed=True), sq(e[0], "eye0"), sq(e[1], "eye1"), Part(poly(m) if m else poly([(4.5, 7.5), (5.5, 8.5), (6.5, 8.5), (7.5, 7.5)], r=0.4), name="smile", inner=True)]
    return cut_back(face[:1], mark) + face[1:]


def edit_mark(n):
    """A small solid pencil: its point is one whole pixel, its cap a stroke through pixel centres."""
    body_, a, b, tip_ = S(n, ([(9, 15), (9.8, 12.1), (11.4, 10.5), (13.5, 12.6), (11.9, 14.2)], (12.5, 9.5), (14.5, 11.5), (9.5, 14.5)), ([(12, 19), (13, 15.6), (15.2, 13.4), (17.6, 15.8), (15.4, 18)], (16.5, 12.5), (18.5, 14.5), (12.5, 18.5)))
    return [Part(poly(body_, closed=True), role="solid", name="pencil", join=("point",)), px(*tip_, name="point", join=("pencil",)), Part(poly([a, b]), name="cap", join=("cap0", "cap1")), px(*a, name="cap0", join=("cap",)), px(*b, name="cap1", join=("cap",))]


glyph("EmojiEdit", "edit an emoji", styles=RF, offcentre=True)(lambda n: face_with(n, edit_mark(n)))
glyph("Emojiplay", "an emoji that moves", styles=RF, offcentre=True)(lambda n: face_with(n, [Part(poly(S(n, [(10, 9), (15, 12), (10, 15)], [(12, 12), (19, 15.5), (12, 19)]), closed=True), role="solid", name="play")]))


@glyph("EmojiSwatch", "the skin tones of an emoji", styles=RF)
def emoji_swatch(n):
    c, rad, e, y = S(n, ((8, 5), 3.5, ((6, 3, 7, 5), (9, 3, 10, 5)), 10), ((10, 7), 5.5, ((8, 5, 9, 8), (11, 5, 12, 8)), 14))
    smile = il(*S(n, (6.5, 9.5, 6.5), (7.5, 12.5, 9.5)), "smile")
    tones = [bx((x + 0.5, y + 0.5, x + 3.5, y + 4.5), f"tone{i}", fill=False, join=("half", "full")) for i, x in enumerate(S(n, (1, 6, 11), (1, 8, 15)))]
    xs = S(n, (6, 11), (8, 15))
    return [Part(circle(*c, rad), name="face", fill=True, closed=True), sq(e[0], "eye0"), sq(e[1], "eye1"), smile] + tones + \
           [sq((xs[0] + 1, y + 3, xs[0] + 3, y + 4), "half", inner=False, join=("tone1",)), sq((xs[1] + 1, y + 1, xs[1] + 3, y + 4), "full", inner=False, join=("tone2",))]


@glyph("EmojiBrush", "paint an emoji", styles=RF, offcentre=True)
def emoji_brush(n):
    h, b = S(n, (((14.5, 9.5), (12.5, 11.5)), [(9, 15), (9.5, 12.5), (11, 11.5), (12.5, 13), (11.5, 14.5)]), (((18.5, 10.5), (15.5, 13.5)), [(11, 19), (12, 15.5), (14, 14), (16, 16), (14.5, 18)]))
    return face_with(n, [Part(poly(list(h)), name="handle", join=("bristles",)), Part(poly(b, closed=True), role="solid", name="bristles", join=("handle",))])


@glyph("EmojiTabPeople", "emoji of people: a person who waves", styles=RF, offcentre=True)
def emoji_people(n):
    c, r, b, arm = S(n, ((6, 5), 2.5, (1.5, 9.5, 10.5, 14.5, 3.0), [(11.5, 8.5), (13.5, 6.5), (13.5, 2.5)]), ((8, 6), 3.5, (1.5, 11.5, 14.5, 18.5, 4.0), [(14.5, 9.5), (17.5, 6.5), (17.5, 2.5)]))
    return small_person(c, r, b, fill=True) + [Part(poly(arm), name="arm")]


@glyph("EmojiTabSmilesAnimals", "emoji of smiles and animals: a cat", styles=RF)
def emoji_cat(n):
    x0, x1, y0, k, y, r, e, nose = S(n, (1.5, 14.5, 1.5, 3, 8, 6.0, ((5, 6, 7, 8), (9, 6, 11, 8)), (7, 10, 9, 12)), (1.5, 18.5, 1.5, 4, 10.5, 8.0, ((6, 8, 8, 10), (12, 8, 14, 10)), (9, 12, 11, 14)))
    p = Path().M(x0, y0).L(x0 + k, y0 + k).H(x1 - k).L(x1, y0).V(n - 1.5 - S(n, 5, 7)).A(S(n, 5, 7), x1 - S(n, 5, 7), n - 1.5).H(x0 + S(n, 5, 7)).A(S(n, 5, 7), x0, n - 1.5 - S(n, 5, 7)).Z().s()
    return [Part(p, name="face", fill=True, closed=True), sq(e[0], "eye0"), sq(e[1], "eye1"), sq(nose, "nose")]


@glyph("EmojiTabCelebrationObjects", "emoji of parties and things: a present", styles=RF)
def emoji_present(n):
    lid, box, m, loop = S(n, ((1.5, 4.5, 14.5, 7.5), (2.5, 7.5, 13.5, 14.5), (7, 9), (3.5, 1.5, 7.5, 4.5)), ((1.5, 5.5, 18.5, 9.5), (2.5, 9.5, 17.5, 18.5), (9, 11), (4.5, 1.5, 9.5, 5.5)))
    y, loops = lid[1], ("bow0", "bow1")
    return [bx(lid, "lid", join=("box", "ribbon", "knot") + loops), bx(box, "box", join=("lid", "ribbon")),
            Part(rrect(m[0], y, m[1], box[3], 0), role="solid", name="ribbon", inner=True, join=("lid", "box") + loops, knock_d=rrect(m[0], y + 0.5, m[1], box[3] - 0.5, 0))] + \
           [sq((m[0], y - S(n, 2, 2.5), m[1], y), "knot", inner=False, join=("lid", "ribbon") + loops)] + \
           [Part(rrect(*b, 1.5), name=k, closed=True, join=("lid", "ribbon", "knot") + loops) for k, b in zip(loops, (loop, (n - loop[2], loop[1], n - loop[0], loop[3])))]


@glyph("EmojiTabFoodPlants", "emoji of food and plants: cherries", styles=RF)
def emoji_food(n):
    a, b, r, top = S(n, ((4, 12), (12, 11), 2.5, (9.5, 1.5)), ((5, 15), (15, 14), 3.5, (11.5, 1.5)))
    x, y = top
    return [Part(circle(*a, r), name="c0", fill=True, closed=True, join=("s0",)), Part(circle(*b, r), name="c1", fill=True, closed=True, join=("s1",)),
            Part(poly([(a[0] + 0.5, a[1] - r), (a[0] + 0.5, y + (x - a[0] - 0.5)), (x, y)]), name="s0", join=("c0", "s1", "leaf")), Part(poly([(x, y), (b[0] - 0.5, y + (b[0] - 0.5 - x)), (b[0] - 0.5, b[1] - r)]), name="s1", join=("c1", "s0", "leaf")),
            Part(leaf(x, y - 0.5, n - 1, y + S(n, 2.5, 3.5), S(n, 2, 3)), role="solid", name="leaf", join=("s0", "s1"))][:4]


@glyph("EmojiTabTransitPlaces", "emoji of travel and places: a city", styles=RF)
def emoji_places(n):
    a, b, wa, wb = S(n, ((1.5, 5.5, 7.5, 14.5), (8.5, 1.5, 14.5, 14.5), ((4, 8, 6, 9), (4, 11, 6, 12)), ((11, 4, 13, 5), (11, 7, 13, 8), (11, 10, 13, 11))), ((1.5, 6.5, 8.5, 18.5), (10.5, 1.5, 18.5, 18.5), ((4, 9, 6, 11), (4, 14, 6, 16)), ((13, 4, 16, 6), (13, 9, 16, 11), (13, 14, 16, 16))))
    if n == 16:
        a, b = (1.5, 5.5, 6.5, 14.5), (8.5, 1.5, 14.5, 14.5)
        wa, wb = ((3, 7, 5, 9), (3, 11, 5, 13)), ((10, 3, 13, 5), (10, 7, 13, 9), (10, 11, 13, 13))
    return [bx(a, "low"), bx(b, "high")] + [sq(q, f"a{i}") for i, q in enumerate(wa)] + [sq(q, f"b{i}") for i, q in enumerate(wb)]


@glyph("EmojiTabSymbols", "emoji of symbols: a cross, a ring, a triangle and a square", styles=RF)
def emoji_symbols(n):
    k, lo, hi = S(n, (5, 1.5, 9.5), (6, 1.5, 12.5))
    c = hi + k / 2
    return [Part(poly([(lo, lo), (lo + k, lo + k)]), name="x0", join=("x1",)), Part(poly([(lo + k, lo), (lo, lo + k)]), name="x1", join=("x0",)),
            Part(circle(c, lo + k / 2, k / 2), name="ring", fill=True, closed=True), bx((lo, hi, lo + k, hi + k), "square"),
            Part(poly([(c, hi), (hi + k, hi + k), (hi, hi + k)], closed=True), name="triangle", fill=True, closed=True)]


@glyph("EmojiTabTextSmiles", "smiles made of text", styles=RO)
def emoji_text(n):
    d, dash, m, r = S(n, (((1, 5, 3, 7), (1, 9, 3, 11)), (5.5, 7.5), (10.5, 8), 5.5), (((1, 6, 3, 8), (1, 12, 3, 14)), (6.5, 9.5), (12.5, 10), 7.5))
    y = S(n, (2.5, 13.5), (2.5, 17.5))
    h = (y[1] - y[0]) / 2
    x = S(n, 10.5, 12.5)
    k = S(n, 4, 6)
    p = Path().M(x, y[0]).A((h * h + (k - 0) ** 2) / (2 * k), x, y[1]).s()
    return [sq(d[0], "eye0", inner=False), sq(d[1], "eye1", inner=False), sq((dash[0] - 0.5, m[1] - 1, dash[1] + 0.5, m[1] + 1) if False else (dash[0] - 0.5, m[1] - 1, dash[1] + 0.5, m[1]), "nose", inner=False), Part(p, name="mouth")]


@glyph("EmojiTabFavorites", "favourite emoji: a heart that smiles", styles=RF)
def emoji_favorites(n):
    e, c, r = S(n, (((5, 5, 7, 7), (9, 5, 11, 7)), (8, 8), 2.5), (((6, 6, 8, 8), (12, 6, 14, 8)), (10, 9), 3.5))
    return [Part(heart_path(n), name="heart", fill=True, closed=True), sq(e[0], "eye0"), sq(e[1], "eye1"), Part(arc(*c, r, S(n, 38, 20), S(n, 142, 160)), name="smile", inner=True)]


@glyph("EmojiTabMoreSymbols", "more symbols: plus, minus, times and divide", styles=RO)
def emoji_more(n):
    a, b, k = S(n, (3.5, 11.5, 2), (4.5, 14.5, 3))
    return [bar_h(a - k, a + k, a, "ph", join=("pv",)), bar_v(a, a - k, a + k, "pv", join=("ph",)), bar_h(b - k, b + k, a, "minus"),
            Part(poly([(a - k, b - k), (a + k, b + k)]), name="t0", join=("t1",)), Part(poly([(a + k, b - k), (a - k, b + k)]), name="t1", join=("t0",)),
            bar_h(b - k, b + k, b, "divide"), sq((b - 0.5, b - k - 0.5, b + 0.5, b - k + 0.5), "d0", inner=False), sq((b - 0.5, b + k - 0.5, b + 0.5, b + k + 0.5), "d1", inner=False)]


# ---- clipping
def cross_mark(n):
    c, k = S(n, (12.5, 2), (15.5, 3))
    return [bar_h(c - k, c + k, c, "ch", acc=True, join=("cv",)), bar_v(c, c - k, c + k, "cv", acc=True, join=("ch",))]


@glyph("RectangularClipping", "clip a rectangle of the screen", styles=("regular", "accent"))
def rectangular_clipping(n):
    lo, hi, k, a, b = S(n, (1.5, 12.5, 2, 5.5, 8.5), (1.5, 15.5, 3, 7.5, 9.5))
    return [Part(poly(q, r=0.5), name=f"c{i}") for i, q in enumerate(([(lo, lo + k), (lo, lo), (lo + k, lo)], [(hi - k, lo), (hi, lo), (hi, lo + k)], [(lo + k, hi), (lo, hi), (lo, hi - k)]))] + \
           [bar_h(a, b, lo, "top"), bar_h(a, b, hi, "bottom"), bar_v(lo, a, b, "left"), bar_v(hi, a, b, "right")] + cross_mark(n)


@glyph("FreeFormClipping", "clip a free shape of the screen", styles=("regular", "accent"))
def free_form(n):
    if n == 16:
        p = Path().M(8.5, 12.5).C(4.5, 13.5, 1.5, 11.5, 1.5, 8.5).C(1.5, 6.5, 4, 6.5, 4, 4.5).C(4, 2.5, 6, 1.5, 8.5, 1.5).C(11.5, 1.5, 12.5, 3, 12.5, 5.5).V(8.5)
    else:
        p = Path().M(10.5, 15.5).C(5, 17, 1.5, 14.5, 1.5, 10.5).C(1.5, 7.5, 5, 8, 5, 5.5).C(5, 3, 7.5, 1.5, 10.5, 1.5).C(14.5, 1.5, 15.5, 4, 15.5, 7).V(10.5)
    return [Part(p.s(), name="contour")] + cross_mark(n)


@glyph("WindowSnipping", "clip a window", styles=("regular", "accent"))
def window_snipping(n):
    lo, hi, y, e, cut = S(n, (1.5, 14.5, 5.5, 7.5, ([(9.5, 11.5), (9.5, 9.5), (11.5, 9.5)], [(14.5, 12.5), (14.5, 14.5), (12.5, 14.5)])), (1.5, 18.5, 5.5, 9.5, ([(11.5, 14.5), (11.5, 11.5), (14.5, 11.5)], [(18.5, 15.5), (18.5, 18.5), (15.5, 18.5)])))
    return [Part(Path().M(e, hi - 1).H(lo + 0.5).A(0.5, lo, hi - 1.5).V(lo + 1.5).A(0.5, lo + 0.5, lo + 1).H(hi - 0.5).A(0.5, hi, lo + 1.5).V(e).s(), name="window", join=("title",)), bar_h(lo, hi, y, "title", join=("window",))] + \
           [Part(poly(q), name=f"cut{i}", acc=True) for i, q in enumerate(cut)]


def in_corners(n, parts):
    return corners(n, False) + parts


@glyph("VideoCapture", "record the screen as a video", styles=("regular", "accent"))
def video_capture(n):
    b, l = S(n, ((4.5, 5.5, 8.5, 10.5), [(10, 7), (12, 5), (12, 11), (10, 9)]), ((4.5, 6.5, 10.5, 13.5), [(12, 9), (15, 6), (15, 14), (12, 11)]))
    return in_corners(n, [bx(b, "camera", fill=False, acc=True), Part(poly(l, closed=True), role="solid", name="lens", acc=True)])


@glyph("CaptureRecord", "record what is on the screen", styles=("regular", "accent"))
def capture_record(n):
    return in_corners(n, [Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", name="dot", acc=True)])


# ---- sparkles: something made or found by an assistant
def sparkle(cx, cy, r, name="sparkle", waist=None, **kw):
    """A star with four points; each point is one whole pixel wide."""
    k, w = r + 0.5, 0.5
    q = waist or {2: 1.25, 3: 1.25}.get(r, r * 0.34)    # a small star keeps some body, or it reads as a plus sign
    p = Path().M(cx - w, cy - k).H(cx + w)
    p.C(cx + w, cy - q, cx + q, cy - w, cx + k, cy - w).V(cy + w).C(cx + q, cy + w, cx + w, cy + q, cx + w, cy + k)
    p.H(cx - w).C(cx - w, cy + q, cx - q, cy + w, cx - k, cy + w).V(cy - w).C(cx - q, cy - w, cx - w, cy - q, cx - w, cy - k).Z()
    return Part(p.s(), role="solid", name=name, acc=True, **kw)


SPARK = ("regular", "accent")


@glyph("SearchSparkle", "search with the assistant", styles=SPARK)
def search_sparkle(n):
    c, r, k = S(n, (6.5, 5, 3), (7.5, 6, 4))
    s = c + r * math.sqrt(0.5)
    return [Part(circle(c, c, r), name="lens", closed=True, join=("handle",)), Part(poly([(s, s), (n - 1.5, n - 1.5)]), name="handle", join=("lens",)), sparkle(c, c, k, waist=S(n, 0.9, None))]


@glyph("PasteSparkle", "paste, and let the assistant change it", styles=SPARK)
def paste_sparkle(n):
    return [p for p in raw("Paste", n)][:1] + [Part(rrect(*S(n, (5.5, 1.5, 10.5, 4.5), (6.5, 1.5, 13.5, 5.5)), 0.5), name="clip", closed=True, gap=True), sparkle(*S(n, (7.5, 9.5, 3), (9.5, 12.5, 4)))]


glyph("ChatSparkle", "chat with the assistant", styles=SPARK)(lambda n: [bubble(n, n == 20), sparkle(*S(n, (7.5, 6.5, 3), (9.5, 8.5, 4)), waist=S(n, 0.9, None))])
glyph("SquareSparkle", "made by the assistant", styles=SPARK)(lambda n: [bx((1.5, 1.5, n - 1.5, n - 1.5), "box", fill=False), sparkle(mid(n), mid(n), S(n, 4, 5))])
glyph("PenSparkle", "write with the assistant", styles=SPARK, offcentre=True)(lambda n: plain(pen_shape(*S(n, (1.5, 14.5, 3, 8), (1.5, 18.5, 4, 11)))) + [sparkle(*S(n, (12.5, 12.5, 2), (15.5, 15.5, 3)))])


@glyph("LassoSparkle", "select, and let the assistant look", styles=SPARK)
def lasso_sparkle(n):
    return raw("Lasso", n) + [sparkle(*S(n, (7.5, 5.5, 2), (9.5, 6.5, 3)))]


def text_spark(n, *rows):
    """Lines of text around a star in the upper right corner."""
    return [bar_h(*q, f"text{i}") for i, q in enumerate(rows)] + [sparkle(*S(n, (11.5, 4.5, 3), (14.5, 5.5, 4)))]


glyph("RefineSparkle", "let the assistant improve the text", styles=SPARK)(lambda n: text_spark(n, *S(n, ((1.5, 5.5, 2.5), (1.5, 5.5, 6.5), (1.5, 14.5, 10.5), (1.5, 9.5, 14.5)), ((1.5, 7.5, 2.5), (1.5, 7.5, 7.5), (1.5, 18.5, 12.5), (1.5, 12.5, 17.5)))))
glyph("ReformatSparkle", "let the assistant lay out the text again", styles=SPARK)(lambda n: text_spark(n, *S(n, ((1.5, 5.5, 2.5), (3.5, 5.5, 6.5), (3.5, 14.5, 10.5), (1.5, 14.5, 14.5)), ((1.5, 7.5, 2.5), (4.5, 7.5, 7.5), (4.5, 18.5, 12.5), (1.5, 18.5, 17.5)))))


@glyph("SummarizeSparkle", "let the assistant sum up a page", styles=SPARK)
def summarize_sparkle(n):
    p, rows = S(n, ([(7.5, 1.5), (1.5, 1.5), (1.5, 14.5), (12.5, 14.5), (12.5, 9.5)], ((4.5, 6.5, 8.5), (4.5, 9.5, 11.5))), ([(8.5, 1.5), (1.5, 1.5), (1.5, 18.5), (15.5, 18.5), (15.5, 11.5)], ((4.5, 7.5, 6.5), (4.5, 12.5, 10.5), (4.5, 12.5, 14.5))))
    if n == 16:
        p = [(6.5, 1.5)] + p[1:]
    return [Part(poly(p, r=0.5), name="page")] + text_spark(n, *rows)


@glyph("TranslateSparkle", "let the assistant translate", styles=SPARK)
def translate_sparkle(n):
    a, y, k, low = S(n, ([(6.5, 14.5), (10.5, 7.5), (14.5, 14.5)], 12.5, 7.6, ((1.5, 7.5, 3.5), (4, 1.5))), ([(9.5, 18.5), (13.5, 10.5), (17.5, 18.5)], 15.5, 11.0, ((1.5, 9.5, 4.5), (5, 1.5))))
    x0, x1, ly = low[0]
    m = (x0 + x1) / 2
    m = math.floor(m) + 0.5
    d = S(n, 3, 4)
    return [Part(poly(a), name="a", join=("bar",)), bar_h(k, 2 * a[1][0] - k, y, "bar", join=("a",)), bar_h(x0, x1, ly, "roof", join=("mast",)), bar_v(m, low[1][1], ly, "mast", join=("roof",)),
            Part(poly([(m + d - 1, ly + 2), (m + d - 1 - d - 1, ly + 2 + d + 1)]), name="foot0", join=("foot1",)), Part(poly([(m - d + 1, ly + 2), (m + 2, ly + 2 + d + 1)]), name="foot1", join=("foot0",)), sparkle(*S(n, (12.5, 3.5, 2), (15.5, 4.5, 3)))]


@glyph("TextBulletListSquareSparkle", "let the assistant make a list", styles=SPARK, offcentre=True)
def list_sparkle(n):
    star, low = S(n, ((12.5, 12.5, 2), ((7.5, 11.5, 6.5), (7.5, 8.5, 10.5))), ((15.5, 15.5, 3), ((9.5, 14.5, 7.5), (9.5, 10.5, 13.5))))
    parts = raw("TextBulletListSquare", n)
    return cut_back(parts[:1], [sparkle(*star)]) + parts[1:3] + [il(*q, f"line{i}") for i, q in enumerate(low)]


@glyph("LiveCaptionsSparkle", "captions that the assistant writes as people speak", styles=SPARK, offcentre=True)
def captions_sparkle(n):
    return cut_back(raw("Subtitles", n), [sparkle(*S(n, (11.5, 4.5, 3), (14.5, 5.5, 4)))])


# ---------------------------------------------------------------- batch: maps, places, touch
def pin(n, *inside):
    """A map pin with something in it."""
    (cx, cy), r, tip = S(n, ((7.5, 6.5), 5.0, 14.5), ((9.5, 8.5), 7.0, 18.5))
    lt, rt = tangent_pts((cx, tip), (cx, cy), r)
    return [Part(Path().M(cx, tip).L(*rt).A(r, *lt, large=1, sweep=0).Z().s(), name="pin", fill=True, closed=True)] + list(inside)


def in_pin(n, kind):
    c, y = S(n, (7.5, 6.5), (9.5, 8.5))
    if kind == "play":
        return Part(poly(S(n, [(6, 4), (10, 6.5), (6, 9)], [(8, 5), (13, 8.5), (8, 12)]), closed=True), role="solid", name="mark", inner=True)
    if kind == "stop":
        k = S(n, 1.5, 2.5)
        return sq((c - k, y - k, c + k, y + k), "mark")
    k = S(n, 2.5, 3.5)
    return Part(poly([(c, y - k), (c + k, y), (c, y + k), (c - k, y)], closed=True), role="solid", name="mark", inner=True)


for _name, _kind, _say in (("StartPoint", "play", "where the route starts"), ("StopPoint", "stop", "a stop on the route"), ("EndPoint", "end", "where the route ends")):
    glyph(_name, f"{_say} (a pin)", styles=RO)(lambda n, k=_kind: pin(n, in_pin(n, k)))
    glyph(f"{_name}Solid", f"{_say} (a pin), solid", styles=RO)(lambda n, k=_kind: solid(pin(n, in_pin(n, k))))


@glyph("MapPin2", "a place on the map: a pin and the ground under it", styles=RF)
def map_pin2(n):
    (cx, cy), r, tip, g = S(n, ((7.5, 5.5), 4.0, 12.5, [(4.5, 11.5), (2.5, 11.5), (2.5, 14.5)]), ((9.5, 6.5), 5.0, 15.5, [(5.5, 14.5), (2.5, 14.5), (2.5, 18.5)]))
    lt, rt = tangent_pts((cx, tip), (cx, cy), r)
    far = 2 * cx
    return [Part(Path().M(cx, tip).L(*rt).A(r, *lt, large=1, sweep=0).Z().s(), name="pin", fill=True, closed=True), sq((cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5), "hole", r=1),
            Part(poly(g + [(far - x, y) for x, y in reversed(g)]), name="ground")]


def fold_map(n):
    p, a, b = S(n, ([(1.5, 3.5), (5.5, 1.5), (10.5, 1.5), (14.5, 3.5), (14.5, 14.5), (10.5, 12.5), (5.5, 12.5), (1.5, 14.5)], 5.5, 10.5), ([(1.5, 4.5), (6.5, 2.5), (13.5, 2.5), (18.5, 4.5), (18.5, 17.5), (13.5, 15.5), (6.5, 15.5), (1.5, 17.5)], 6.5, 13.5))
    return [Part(poly(p, closed=True), name="map", fill=True, closed=True, join=("f0", "f1")), post(a, p[1][1], p[6][1], "f0", "map"), post(b, p[2][1], p[5][1], "f1", "map")]


glyph("DownloadMap", "keep a map for use offline", styles=RFA, offcentre=True)(lambda n: cut_back(fold_map(n), badge(n, "down")))
def place(n):
    (cx, cy), k, tip = S(n, ((5.5, 5.5), 4, 13.5), ((6.5, 6.5), 5, 16.5))
    lt, rt = tangent_pts((cx, tip), (cx, cy), k)
    return [Part(Path().M(cx, tip).L(*rt).A(k, *lt, large=1, sweep=0).Z().s(), name="pin", fill=True, closed=True), sq((cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5), "hole", r=1)]


def small_pin(n):
    (cx, cy), k, tip = S(n, ((12, 10), 3, 15), ((15, 13), 4, 19))
    lt, rt = tangent_pts((cx, tip), (cx, cy), k)
    return [Part(Path().M(cx, tip).L(*rt).A(k, *lt, large=1, sweep=0).Z().s(), role="solid", name="mark", acc=True), sq((cx - 1, cy - 1, cx + 1, cy + 1), "eye", inner=False, hole=True)]


glyph("POI", "a point of interest on the map", styles=RFA, offcentre=True)(lambda n: cut_back(fold_map(n), small_pin(n)))
glyph("POILocationFound", "the place was found", styles=RFA, offcentre=True)(lambda n: cut_back(place(n), badge(n, "check")))


@glyph("MapLayers", "the layers of a map", styles=RF)
def map_layers(n):
    m, a, x, y, h, k = S(n, (7.5, 1.5, 6, 3, 3, 3), (9.5, 1.5, 8, 4, 4, 4))
    top = [(m, a), (m + x, a + y), (m, a + 2 * y), (m - x, a + y)]
    return [Part(poly(top, closed=True), name="top", fill=True, closed=True)] + [Part(poly([(m - x, a + y + k * i), (m, a + 2 * y + k * i), (m + x, a + y + k * i)]), name=f"layer{i}") for i in (1, 2)] + ([bar_h(m - 2, m + 2, 18.5, "ground")] if False else [])


@glyph("MapDirections", "the way on the map, from a start to a pin", styles=RF)
def map_directions(n):
    (cx, cy), r, tip, start, way = S(n, ((11.5, 4.5), 3.0, 9.5, (3.5, 12.5, 2), [(5.5, 12.5), (11.5, 12.5)]), ((14.5, 5.5), 4.0, 12.5, (4.5, 15.5, 3), [(7.5, 15.5), (14.5, 15.5)]))
    lt, rt = tangent_pts((cx, tip), (cx, cy), r)
    return [Part(Path().M(cx, tip).L(*rt).A(r, *lt, large=1, sweep=0).Z().s(), name="pin", fill=True, closed=True), sq((cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5), "hole", r=1),
            Part(circle(*start), name="start", fill=True, closed=True, join=("way",)), Part(poly(way), name="way", join=("start",))]


@glyph("Directions", "directions: a road sign with a turn", styles=("regular", "filled", "accent"))
def directions(n):
    m, k, p, hd = S(n, (7.5, 6, [(6.5, 9.5), (6.5, 7.5), (10.5, 7.5)], [(8.5, 5.5), (10.5, 7.5), (8.5, 9.5)]), (9.5, 8, [(7.5, 12.5), (7.5, 8.5), (13.5, 8.5)], [(10.5, 5.5), (13.5, 8.5), (10.5, 11.5)]))
    return [Part(poly([(m, m - k), (m + k, m), (m, m + k), (m - k, m)], closed=True, r=0.5), name="sign", fill=True, closed=True),
            Part(poly(p), name="way", inner=True, acc=True, join=("head",)), Part(poly(hd), name="head", inner=True, acc=True, join=("way",))]


@glyph("Nav2DMapView", "the map from straight above", styles=RF)
def nav_2d(n):
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "map"), Part(poly(S(n, [(8, 3.5), (12, 12), (8, 10.5), (4, 12)], [(10, 4), (15, 15), (10, 13), (5, 15)]), closed=True), role="solid", name="needle", inner=True)]


for _name, _say, _dir in (("TiltUp", "tilt the map up", "up"), ("TiltDown", "tilt the map down", "down")):
    glyph(_name, _say, styles=RFA)(lambda n, d=_dir: (
        [Part(poly(S(n, [(3.5, 9.5), (11.5, 9.5), (13.5, 14.5), (1.5, 14.5)], [(4.5, 12.5), (14.5, 12.5), (17.5, 18.5), (1.5, 18.5)]), closed=True, r=0.5), name="map", fill=True, closed=True)] +
        pointer(*(S(n, (7.5, 7.5, 7.5, 1.5), (9.5, 10.5, 9.5, 1.5)) if d == "up" else S(n, (7.5, 1.5, 7.5, 7.5), (9.5, 1.5, 9.5, 10.5))), S(n, 3, 4))))


@glyph("RotateMapRight", "turn the map to the right", styles=RA)
def rotate_map(n):
    r, c, k = S(n, (5.5, (8, 9), 2), (7, (9.5, 11.5), 3))
    nd = S(n, [(8, 7.5), (10, 12), (8, 11), (6, 12)], [(9.5, 9.5), (12.5, 16.5), (9.5, 15), (6.5, 16.5)])
    return ring_arrow(*c, r, 3, True, k, run=S(n, 2.5, 3), acc=True, hacc=True) + [Part(poly(nd, closed=True), role="solid", name="needle")]


mirrored("RotateMapLeft", "RotateMapRight")
GLYPHS["RotateMapLeft"]["meaning"] = "turn the map to the left"
GLYPHS["RotateMapLeft"].pop("mirror_of")


glyph("MapCompassTop", "the half of the map's compass needle that points north", small=True, styles=RO, offcentre=True)(lambda n: [Part(poly(S(n, [(8, 1), (12, 8), (4, 8)], [(10, 1), (15, 10), (5, 10)]), closed=True), role="solid", name="north")])
glyph("MapCompassBottom", "the half of the map's compass needle that points south", small=True, styles=RO, offcentre=True)(lambda n: [Part(poly(S(n, [(4.5, 8.5), (11.5, 8.5), (8, 14.5)], [(5.5, 10.5), (14.5, 10.5), (10, 18.5)]), closed=True), name="south", closed=True)])


def split_view(n, up):
    b, y, a, c = S(n, ((1.5, 1.5, 14.5, 14.5), 5.5 if up else 9.5, 12.5, 7.5), ((1.5, 1.5, 18.5, 18.5), 6.5 if up else 12.5, 15.5, 9.5))
    lo, hi = S(n, (7.5, 12.5), (8.5, 16.5)) if up else S(n, (3.5, 7.5), (3.5, 10.5))
    m, k = mid(n), S(n, 2, 3)
    p = pointer(m, hi, m, lo, k) if up else pointer(m, lo, m, hi, k)
    for q in p:
        q.inner = True
    return [bx(b, "view"), rule(b[0], b[2], y, "split", "view")] + p


glyph("StreetsideSplitMinimize", "make the street view smaller", styles=RFA)(lambda n: split_view(n, False))
glyph("StreetsideSplitExpand", "make the street view larger", styles=RFA)(lambda n: split_view(n, True))


def parking(n, corner=1.0, bowl=0):
    x, y0, y1, w, h, r = S(n, (6.5, 4.5, 11.5, 3, 3, 1.0), (7.5, 5.5, 14.5, 5, 4, 2.0))
    r = bowl or r
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "sign", corner), iv(x, y0, y1, "stem"), Part(Path().M(x, y0).H(x + w - r).A(r, x + w, y0 + r).V(y0 + h - r).A(r, x + w - r, y0 + h).H(x).s(), name="bowl", inner=True, join=("stem",))]


glyph("ParkingLocation", "a place to park", styles=RF)(lambda n: [p for p in parking(n) if not (p.join and False)])
glyph("ParkingLocationSolid", "a place to park, solid", styles=RO)(lambda n: solid(parking(n, 0.5, S(n, 0.5, 1.0))))
mirrored("ParkingLocationMirrored", "ParkingLocation")


@glyph("IncidentTriangle", "something happened on the road: a warning triangle", styles=RO)
def incident_triangle(n):
    p, q = S(n, ([(8, 1.5), (14.8, 14.5), (1.2, 14.5)], [(8, 6), (11, 12), (5, 12)]), ([(10, 1.5), (18.5, 18.5), (1.5, 18.5)], [(10, 7), (14, 15), (6, 15)]))
    return [Part(poly(p, closed=True, r=0.5), name="triangle", closed=True), Part(poly(q, closed=True), role="solid", name="core")]


def crashed(n):
    p, wheels = S(n, ([(1.5, 12.5), (1.5, 9.5), (6.5, 9.5), (9.5, 6.5), (13.5, 6.5), (14.5, 7.5), (14.5, 12.5)], ((3, 13, 6, 15), (10, 13, 13, 15))),
                  ([(1.5, 15.5), (1.5, 11.5), (7.5, 11.5), (11.5, 7.5), (16.5, 7.5), (18.5, 9.5), (18.5, 15.5)], ((4, 16, 7, 19), (13, 16, 16, 19))))
    return [Part(poly(p, closed=True), name="car", fill=True, closed=True, join=("wheel0", "wheel1"))] + [Part(circle((q[0] + q[2]) / 2, q[3] - 1.5, 1.5), role="solid", name=f"wheel{i}", join=("car",)) for i, q in enumerate(wheels)]


def windscreen(n):
    return sq(S(n, (11, 8, 13, 10), (13, 9, 17, 12)), "glass", inner=False, hole=True)


glyph("Accident", "an accident on the road: a car and a cross", styles=RO, offcentre=True)(lambda n: crashed(n) + badge(n, "x", at="tl"))
glyph("AccidentSolid", "an accident on the road: a car and a cross, solid", styles=RO, offcentre=True)(lambda n: solid(crashed(n)) + [windscreen(n)] + badge(n, "x", at="tl"))


def barrier(n, low=0):
    b, bars_, legs, foot = S(n, ((1.5, 3.5, 14.5, 9.5), (((4.5, 8.5), (8.5, 4.5)), ((7.5, 8.5), (11.5, 4.5))), (4.5, 11.5), (9.5, 14.5)), ((1.5, 3.5, 18.5, 11.5), (((4.5, 10.5), (10.5, 4.5)), ((9.5, 10.5), (15.5, 4.5))), (5.5, 14.5), (11.5, 18.5)))
    return [bx(b, "board", join=("leg0", "leg1", "stripe0", "stripe1"))] + [Part(poly([(q[0][0] - 1, q[0][1] + 1), (q[1][0] + 1, q[1][1] - 1)]), name=f"stripe{i}", inner=True, join=("board",), knock_d=poly(list(q))) for i, q in enumerate(bars_)] + \
           [bar_v(x, foot[0], foot[1], f"leg{i}", join=("board",)) if not low else sq((x - 0.5, b[3], x + 0.5, foot[1] + 0.5), f"leg{i}", inner=False, join=("board",)) for i, x in enumerate(legs)] + \
           [bar_v(x, 1.5, b[1], f"lamp{i}", join=("board",)) if not low else sq((x - 0.5, 1, x + 0.5, b[1]), f"lamp{i}", inner=False, join=("board",)) for i, x in enumerate(legs)]


glyph("Construction", "work on the road: a barrier", styles=RO)(barrier)
glyph("ConstructionSolid", "work on the road: a barrier, solid", styles=RO)(lambda n: solid(barrier(n, 1)))


@glyph("ConstructionCone", "work in progress: a traffic cone", styles=RF)
def cone(n):
    c, (y0, y1), t, w, ys, base = S(n, (8, (1.5, 14), 1.5, 4.5, (6.5, 9.5), (1.5, 14.5, 14.5)), (10, (1.5, 18), 1.5, 6.0, (8.5, 11.5), (1.5, 18.5, 18.5)))
    k = (w - t) / (y1 - y0)
    side = lambda y: t + k * (y - y0)
    end = base[2]
    p = [(c - t, y0), (c + t, y0), (c + side(end), end), (c - side(end), end)]
    top, low = ys[0] + 0.5, ys[1] - 0.5    # solid: one band that follows the taper, 2 px high, with a rim of 1 px
    band = poly([(c - side(top) + 0.5, top), (c + side(top) - 0.5, top), (c + side(low) - 0.5, low), (c - side(low) + 0.5, low)], closed=True)
    return [Part(poly(p, closed=True), name="cone", fill=True, closed=True, join=("base", "s0", "s1"))] + \
           [Part(Path().M(c - side(y), y).H(c + side(y)).s(), name=f"s{i}", inner=True, join=("cone",), only="outline" if i else None, knock_solid=not i, knock_d=band) for i, y in enumerate(ys)] + [bar_h(*base, "base", join=("cone",))]


@glyph("TollSolid", "a toll road: a gate with its arm up", styles=RO)
def toll(n):
    b, arm, foot = S(n, ((1, 7, 6, 14), [(6, 8), (13, 1), (15, 3), (8, 10), (6, 10)], (1.5, 14.5, 14.5)), ((2, 9, 8, 18), [(8, 10), (17, 1), (19, 3), (10, 12), (8, 12)], (1.5, 18.5, 18.5)))
    return [sq(b, "booth", inner=False, r=1.0, join=("arm", "road")), sq(S(n, (3, 9, 5, 11), (4, 11, 6, 13)), "window", inner=False, hole=True), Part(poly(arm, closed=True), role="solid", name="arm", join=("booth",)), bar_h(*foot, "road", join=("booth",))]


@glyph("TrafficCongestionSolid", "a traffic jam: cars in a row, solid", styles=RO)
def congestion(n):
    """Two lanes, a car in each, from the side."""
    body, wheels, glass, lanes = S(n, ([(1, 3.5), (3.5, 3), (5.5, 1), (11, 1), (13, 3), (15, 3.5), (15, 6), (1, 6)], (4.5, 11.5), ((6, 2, 8, 4), (9, 2, 11, 4)), (0, 8)),
                                   ([(1, 4.5), (4.5, 4), (7, 1), (14, 1), (16.5, 4), (19, 4.5), (19, 8), (1, 8)], (5.5, 14.5), ((7, 2, 10, 5), (11, 2, 14, 5)), (0, 10)))
    foot = S(n, 5.5, 7.5)
    return [p for i, y in enumerate(lanes) for p in [Part(poly([(a, b + y) for a, b in body], closed=True), role="solid", name=f"car{i}", join=(f"w{i}0", f"w{i}1"))] +
            [Part(circle(x, foot + y, 1.5), role="solid", name=f"w{i}{k}", join=(f"car{i}",)) for k, x in enumerate(wheels)] + [sq((g[0], g[1] + y, g[2], g[3] + y), f"glass{i}{k}", hole=True, inner=False) for k, g in enumerate(glass)]]


glyph("PoliceCar", "a police car: a car with a light on its roof", styles=RF)(lambda n: moved(raw("Car", n), 0, 1) + [sq(S(n, (6, 1, 9, 3), (8, 2, 11, 4)), "light", inner=False)])


def steering_wheel(n):
    c, r, h, y = S(n, (8, 6.5, 1.5, 8), (10, 8.5, 2.5, 10))
    q = math.sqrt(r * r - 0.25)
    return [Part(circle(c, c, r), name="rim", closed=True, join=("l", "r", "d")), Part(circle(c, c, h), name="hub", closed=True, join=("l", "r", "d")),
            Part(Path().M(1.5, c - 0.5).H(c - h).s(), name="l", join=("rim", "hub")), Part(Path().M(c + h, c - 0.5).H(n - 1.5).s(), name="r", join=("rim", "hub")), Part(Path().M(c - 0.5, c + h).V(n - 1.5).s(), name="d", join=("rim", "hub"))]


glyph("DrivingMode", "driving: a steering wheel", styles=RO)(steering_wheel)


@glyph("WindDirection", "the direction of the wind", styles=("regular", "accent"))
def wind(n):
    a, r, rows, tip = S(n, ((1.5, 8.5, 5.5), 2, (9.5, 13.5), 14.5), ((1.5, 11.5, 6.5), 2.5, (11.5, 17.5), 18.5))
    x0, x1, y = a
    return [Part(Path().M(x0, y).H(x1).A(r, x1, y - 2 * r, sweep=0).H(x1 - 1).s(), name="gust")] + pointer(x0, rows[0], tip, rows[0], S(n, 2, 3)) + [bar_h(x0, S(n, 7.5, 9.5), rows[1], "breeze")]


@glyph("CityNext", "a city", styles=RF)
def city(n):
    a, b, c, w = S(n, ((1.5, 7.5, 5.5, 14.5), (5.5, 1.5, 10.5, 14.5), (10.5, 5.5, 14.5, 14.5), ((7, 4, 9, 6), (7, 8, 9, 10))), ((1.5, 9.5, 6.5, 18.5), (6.5, 1.5, 13.5, 18.5), (13.5, 6.5, 18.5, 18.5), ((9, 5, 11, 7), (9, 9, 11, 11))))
    k = S(n, 1, 1)
    low, high = Path().M(b[0], a[3]).H(a[0] + 0.5).A(0.5, a[0], a[3] - 0.5).V(a[1] + 0.5).A(0.5, a[0] + 0.5, a[1]).H(b[0]).s(), Path().M(b[2], c[3]).H(c[2] - 0.5).A(0.5, c[2], c[3] - 0.5, sweep=0).V(c[1] + 0.5).A(0.5, c[2] - 0.5, c[1], sweep=0).H(b[2]).s()
    return [Part(poly([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], closed=True, r={0: 0.5, 1: 0.5}), name="tower", fill=True, closed=True, join=("low", "high")), Part(low, name="low", join=("tower",)), Part(high, name="high", join=("tower",))] + [sq(q, f"w{i}") for i, q in enumerate(w)]


@glyph("CityNext2", "a city, with its towers side by side", styles=RF)
def city2(n):
    a, b, y, w = S(n, ([(1.5, 12.5), (1.5, 6.5), (6.5, 1.5), (6.5, 12.5)], (9.5, 4.5, 14.5, 12.5), 14.5, ((3, 8, 5, 10), (11, 7, 13, 9))), ([(1.5, 15.5), (1.5, 8.5), (8.5, 1.5), (8.5, 15.5)], (11.5, 5.5, 18.5, 15.5), 18.5, ((4, 10, 6, 12), (14, 9, 16, 11))))
    return [Part(poly(a, closed=True, r={0: 0.5, 3: 0.5}), name="spire", fill=True, closed=True), bx(b, "block"), bar_h(1.5, n - 1.5, y, "street")] + [sq(q, f"w{i}") for i, q in enumerate(w)]


@glyph("Courthouse", "a courthouse: a dome on columns", styles=RF)
def courthouse(n):
    c, r, y, xs, y1, base = S(n, (8, 4.5, 6.5, (3.5, 6.5, 9.5, 12.5), (8.5, 11.5), 14.5), (10, 5.5, 8.5, (4.5, 7.5, 12.5, 15.5), (10.5, 15.5), 18.5))
    return [Part(Path().M(c - r, y).A(r, c + r, y).s() + "Z", name="dome", fill=True, closed=True, join=("beam",)), bar_h(1.5, n - 1.5, y, "beam", join=("dome",))] + [bar_v(x, *y1, f"col{i}") for i, x in enumerate(xs)] + [bar_h(1.5, n - 1.5, base, "base")]


@glyph("Groceries", "groceries: a basket", styles=RF)
def basket(n):
    p, h, xs, ys = S(n, ([(1.5, 6.5), (14.5, 6.5), (12.5, 14.5), (3.5, 14.5)], ((4.5, 6.5), (8, 0.76), (11.5, 6.5)), (6, 9), (9, 12)), ([(1.5, 8.5), (18.5, 8.5), (15.5, 18.5), (4.5, 18.5)], ((5.5, 8.5), (10, 0.65), (14.5, 8.5)), (7, 9, 12), (11, 16)))
    slots = S(n, ((5, 9, 7, 12), (9, 9, 11, 12)), ((6, 11, 8, 16), (12, 11, 14, 16)))
    return [Part(poly(p, closed=True, r=0.5), name="basket", fill=True, closed=True, join=("handle",)), Part(poly(list(h), r={1: 1.0}), name="handle", join=("basket",))] + [sq(q, f"slot{i}") for i, q in enumerate(slots)]


@glyph("Sustainable", "sustainable: a leaf in a ring that goes round", styles=RO)
def sustainable(n):
    c, r, k, lf = S(n, ((8, 9), 5.5, 2, (6, 7, 10, 11, 2)), ((9.5, 11.5), 7, 3, (7, 9, 13, 15, 4)))
    return ring_arrow(*c, r, 3, True, k, run=S(n, 2.5, 3)) + [Part(leaf(*lf), role="solid", name="leaf")]


@glyph("BuildingEnergy", "the energy that a building uses", styles=("regular", "filled", "accent"))
def building_energy(n):
    b, w, bolt = S(n, ((1.5, 1.5, 6.5, 14.5), ((3, 4, 5, 6), (3, 7, 5, 9), (3, 10, 5, 12)), [(12, 3), (10, 9), (12, 9), (11, 13), (11, 14), (12, 14), (15, 7), (13, 7), (14, 3)]),
                   ((1.5, 1.5, 9.5, 18.5), ((4, 5, 7, 7), (4, 9, 7, 11), (4, 13, 7, 15)), [(14, 4), (12, 11), (14, 11), (13, 16), (13, 17), (14, 17), (19, 8), (16, 8), (18, 4)]))
    return [bx(b, "building")] + [sq(q, f"w{i}") for i, q in enumerate(w)] + [Part(poly(bolt, closed=True), role="solid", name="bolt", acc=True)]


@glyph("Radar", "radar: a sweep that finds something", styles=("regular", "accent"))
def radar(n):
    c, r, r2, dot, a, b = S(n, (8, 6.5, 3.5, (10, 9, 12, 11), (8.5, 7.5), (12.6, 3.4)), (10, 8.5, 4.5, (12, 12, 14, 14), (10.5, 9.5), (16, 4)))
    return [Part(circle(c, c, r), name="ring", closed=True, join=("sweep",)), Part(poly([a, b]), name="sweep", join=("ring",)), Part(arc(c, c, r2, 100, 275), name="inner"), sq(dot, "found", inner=False, acc=True, r=0.5)]


@glyph("World", "the world: a globe on its stand", styles=RF)
def world(n):
    c, r, R, foot = S(n, ((7.5, 5.5), 4, 6, (4.5, 10.5, 14.5)), ((9.5, 7.5), 6, 8, (5.5, 13.5, 18.5)))
    return [Part(circle(*c, r), name="globe", fill=True, closed=True), Part(arc(*c, R, S(n, 321, 315), 90), name="arm", join=("stem",)), bar_v(c[0], c[1] + R, foot[2], "stem", join=("arm", "foot")), bar_h(*foot, "foot", join=("stem",))]


@glyph("Globe2", "a globe with its circles of latitude", styles=RF)
def globe2(n):
    c, r, m, ys = S(n, (8, 6.5, 7.5, (5.5, 10.5)), (10, 8.5, 9.5, (6.5, 13.5)))
    x = lambda y: c - math.sqrt(r * r - (c - y) ** 2)
    return [Part(circle(c, c, r), name="globe", fill=True, closed=True, join=("lat0", "lat1", "meridian"))] + \
           [Part(Path().M(x(y), y).H(2 * c - x(y)).s(), name=f"lat{i}", inner=True, join=("globe", "meridian"), knock_d=Path().M(math.ceil(x(y)) + 1.5, y).H(2 * c - math.ceil(x(y)) - 1.5).s()) for i, y in enumerate(ys)] + \
           [Part(Path().M(m, 1.5).V(n - 1.5).s(), name="meridian", inner=True, join=("globe", "lat0", "lat1"), knock_d=Path().M(m, 3.5).V(n - 3.5).s())]


# ---- the phone's own symbols, as the desktop draws them
for _name, _base, _say in (("MobAirplane", "Airplane", "flight mode on the phone"), ("MobActionCenter", "ActionCenter", "the notifications of the phone"), ("MobLocation", "Location", "the phone's location is in use"),
                           ("MobQuietHours", "QuietHours", "the phone does not disturb"), ("MobNotificationBell", "Ringer", "the phone notifies")):
    glyph(_name, _say, styles=RF)(lambda n, b=_base: raw(b, n))


@glyph("MobBluetooth", "Bluetooth on the phone", styles=RO, offcentre=True)
def mob_bluetooth(n):
    p = S(n, [(4.5, 4.5), (10.5, 10.5), (7.5, 13.5), (7.5, 1.5), (10.5, 4.5), (4.5, 10.5)], [(5.5, 5.5), (13.5, 13.5), (9.5, 17.5), (9.5, 1.5), (13.5, 5.5), (5.5, 13.5)])
    return [Part(poly(p), name="rune", join=("top", "foot"))] + [px(*q, name=m, join=("rune",)) for q, m in ((p[3], "top"), (p[2], "foot"))]



glyph("MobDrivingMode", "the phone is in driving mode", styles=RO)(steering_wheel)
glyph("MobQuietHoursSolid", "the phone does not disturb, solid", styles=RO)(lambda n: solid(raw("QuietHours", n)))
glyph("MobNotificationBellFilled", "the phone notifies, solid", styles=RO)(lambda n: solid(raw("Ringer", n)))


def snooze(n):
    c, r, z = S(n, (8, 6.5, [(5.5, 5.5), (10.5, 5.5), (5.5, 10.5), (10.5, 10.5)]), (10, 8.5, [(6.5, 6.5), (13.5, 6.5), (6.5, 13.5), (13.5, 13.5)]))
    return [Part(circle(c, c, r), name="clock", fill=True, closed=True), Part(poly(z), name="z", inner=True, join=("z1", "z2"))] + [sq((x - 0.5, y - 0.5, x + 0.5, y + 0.5), f"z{i}", join=("z",)) for i, (x, y) in enumerate(z[1:3], 1)]


glyph("Snooze", "remind me again later", styles=RF)(snooze)
glyph("MobSnooze", "the phone reminds again later", styles=RF)(snooze)
glyph("MobSnoozeFilled", "the phone reminds again later, solid", styles=RO)(lambda n: solid(snooze(n)))


# ---- hands and gestures
def hand(n):
    """A hand that points up with one finger."""
    if n == 16:
        d = Path().M(5.5, 9.5).V(3).A(1.5, 8.5, 3).V(6.5).H(11.5).A(2, 13.5, 8.5).V(11.5).A(3, 10.5, 14.5).H(6.5).L(1.5, 9.5).L(3.5, 7.5).Z()
    else:
        d = Path().M(7.5, 13.5).V(3.5).A(2, 11.5, 3.5).V(8.5).H(15).A(2.5, 17.5, 11).V(14.5).A(4, 13.5, 18.5).H(8.5).L(2.5, 12.5).L(4.5, 10.5).Z()
    return Part(d.s(), name="hand", fill=True, closed=True)


glyph("PointerHand", "the pointer over a link: a hand", styles=RF)(lambda n: [hand(n)])
glyph("Touch", "touch the screen", styles=RFA)(lambda n: [low_hand(n), Part(arc(*S(n, (7, 6, 4.5), (9.5, 7.5, 6)), 180, 0), name="wave", acc=True)])
glyph("Swipe", "swipe across the screen", styles=RFA)(lambda n: [low_hand(n)] + pointer(*S(n, (9.5, 3.5, 14.5, 3.5), (12.5, 4.5, 18.5, 4.5)), S(n, 2, 3)))
for _name, _say, _ends in (("FlickDown", "flick down", (0, 1)), ("FlickUp", "flick up", (0, -1)), ("FlickLeft", "flick left", (-1, 0)), ("FlickRight", "flick right", (1, 0))):
    def _flick(n, e=_ends):
        c, k, h, m = S(n, (3.5, 2, 3, 7.5), (4.5, 3, 4, 9.5))
        far = n - 1.5
        place = lambda v: v if e[0] + e[1] > 0 else n - v
        a, r0, t = place(c), place(c + k + 2), place(far)
        return [Part(circle(a, m, k) if e[0] else circle(m, a, k), name="finger", fill=True, closed=True)] + (pointer(r0, m, t, m, h) if e[0] else pointer(m, r0, m, t, h))
    glyph(_name, f"{_say} with one finger", styles=RFA)(_flick)


@glyph("TouchPointer", "the pointer that shows where the finger is", styles=RA)
def touch_pointer(n):
    c, r, k = S(n, (8, 6.5, 2), (10, 8.5, 3))
    return [Part(arc(c, c, r, a + 18, a + 72), name=f"ring{a}") for a in (0, 90, 180, 270)] + [Part(circle(c, c, k + 1), role="solid", name="touch", acc=True)]


def arrow_cursor(n):
    p = S(n, [(6.5, 6.5), (14.5, 9.5), (10.5, 10.5), (9.5, 14.5)], [(8.5, 8.5), (18.5, 12.5), (13.5, 13.5), (12.5, 18.5)])
    return Part(poly(p, closed=True), name="cursor", fill=True, closed=True)


def rays(n):
    q = S(n, (((6.5, 1.5), (6.5, 3.5)), ((1.5, 6.5), (3.5, 6.5)), ((2.5, 2.5), (3.5, 3.5)), ((10.5, 2.5), (9.5, 3.5)), ((2.5, 10.5), (3.5, 9.5))), (((8.5, 1.5), (8.5, 4.5)), ((1.5, 8.5), (4.5, 8.5)), ((3.5, 3.5), (5.5, 5.5)), ((13.5, 3.5), (11.5, 5.5)), ((3.5, 13.5), (5.5, 11.5))))
    return [Part(poly(list(s)), name=f"ray{i}", acc=True) for i, s in enumerate(q)]


glyph("Click", "click with the pointer", styles=RFA)(lambda n: [arrow_cursor(n)] + rays(n))
glyph("ClickSolid", "click with the pointer, solid", styles=RO)(lambda n: solid([arrow_cursor(n)] + rays(n)))


@glyph("ClickedOutLoudSolidBold", "what is clicked is read aloud, solid", styles=RO)
def clicked_out_loud(n):
    p, c, rs = S(n, ([(1, 1), (9, 6), (5.5, 7), (4, 11)], (8, 8), (3, 6)), ([(1, 1), (12, 7), (7, 9), (5, 14)], (10, 10), (4, 8)))
    return [Part(poly(p, closed=True), role="solid", name="cursor")] + [Part(arc(*c, r, 0, 90), w=2, name=f"wave{i}") for i, r in enumerate(rs)]


@glyph("SwipeRevealArt", "swipe the picture aside to see what is behind it", styles=RFA)
def swipe_reveal(n):
    b, hill, cut, sun, a = S(n, ((1.5, 1.5, 14.5, 8.5), [(3.5, 8.5), (6.5, 5.5), (9.5, 8.5)], [(4.5, 7.5), (6.5, 5.5), (8.5, 7.5)], (10, 3, 12, 5), (13.5, 12.5, 2.5, 12.5)),
                             ((1.5, 1.5, 18.5, 10.5), [(3.5, 10.5), (7.5, 6.5), (11.5, 10.5)], [(4.5, 9.5), (7.5, 6.5), (10.5, 9.5)], (13, 4, 15, 6), (17.5, 15.5, 2.5, 15.5)))
    return [bx(b, "picture", join=("hill",)), Part(poly(hill), name="hill", inner=True, join=("picture",), knock_d=poly(cut)), sq(sun, "sun")] + pointer(*a, S(n, 2, 3))


def mini_hand(n):
    """A small solid hand for the lower right corner: a finger, the thumb and the knuckles."""
    p = S(n, [(10, 6), (12, 6), (12, 9), (14, 9), (15, 10), (15, 13), (13, 15), (10, 15), (7, 12), (8, 11), (10, 12)], [(13, 7), (15, 7), (15, 12), (18, 12), (19, 13), (19, 17), (17, 19), (13, 19), (9, 15), (10, 14), (13, 15)])
    return [Part(poly(p, closed=True, r=0.4), role="solid", name="hand", acc=True)]


def touch_screen(n):
    frame = raw("Tablet", n)[:1]
    whole = [Part(p.d, role="stroke", name="screen", fill=True, closed=True, only="filled") for p in frame]
    lines = [setattr(p, "only", "outline") or p for p in cut_back(frame, mini_hand(n)) if p.name != "hand" and p.only != "filled"]
    return lines + whole + [setattr(p, "gap", True) or p for p in mini_hand(n)]


glyph("Touchscreen", "a screen that takes touch", styles=RFA, offcentre=True)(touch_screen)


def finger_and(n, ways):
    c, k, h = mid(n), S(n, 1.5, 2.5), S(n, 2, 2)
    e = n - 1.5 if False else n - 2.5
    out = [sq((c - k, c - k, c + k, c + k), "finger", inner=False, r=S(n, 1, 2))]
    for i, (dx, dy) in enumerate(ways):
        tip = (c + dx * (c - 1.5), c + dy * (c - 1.5))
        a = S(n, 2, 3)
        out.append(Part(poly([(tip[0] - dx * a - dy * a, tip[1] - dy * a - dx * a), tip, (tip[0] - dx * a + dy * a, tip[1] - dy * a + dx * a)]), name=f"way{i}", acc=True))
    return out


glyph("PanMode", "move the page in every direction with a finger", styles=RA)(lambda n: finger_and(n, ((1, 0), (-1, 0), (0, 1), (0, -1))))
glyph("ScrollMode", "scroll the page with a finger", styles=RA)(lambda n: finger_and(n, ((0, 1), (0, -1))))


@glyph("ZoomMode", "zoom with two fingers", styles=RA)
def zoom_mode(n):
    (a, b), k = S(n, ((4.5, 9.5), 4), ((5.5, 12.5), 5))
    lo, hi = 1.5, n - 1.5
    out = []
    for i, (c, s) in enumerate((((lo, hi), 1), ((hi, lo), -1))):
        x, y = c
        out += [Part(poly([(x, y - s * k), (x, y), (x + s * k, y)]), name=f"head{i}", acc=True, join=(f"shaft{i}",)), Part(poly([(x, y), (x + s * S(n, 5, 7), y - s * S(n, 5, 7))]), name=f"shaft{i}", acc=True, join=(f"head{i}",))]
    return out


@glyph("Zoom", "zoom in and out", styles=RF)
def zoom_both(n):
    c, r, m, k, (y, y2) = S(n, (6.5, 5.0, 6.5, 1, (4.5, 8.5)), (8.0, 6.5, 7.5, 2, (5.5, 10.5)))
    s = c + r * math.sqrt(0.5)
    return [Part(circle(c, c, r), name="lens", fill=True, closed=True, join=("handle",)), Part(poly([(s, s), (n - 1.5, n - 1.5)]), name="handle", join=("lens",)),
            Part(Path().M(m - k, y).H(m + k).s(), name="ph", inner=True, join=("pv",)), Part(Path().M(m, y - k).V(y + k).s(), name="pv", inner=True, join=("ph",)), il(m - k, m + k, y2, "minus")]


@glyph("SemanticZoom", "zoom out from the items to their groups", styles=RFA)
def semantic_zoom(n):
    b, small_, a = S(n, ((1.5, 1.5, 8.5, 8.5), ((11, 1, 13, 3), (11, 5, 13, 7), (1, 11, 3, 13), (5, 11, 7, 13)), (10.5, 10.5, 14.5, 14.5)), ((1.5, 1.5, 10.5, 10.5), ((13, 1, 16, 4), (13, 7, 16, 10), (1, 13, 4, 16), (7, 13, 10, 16)), (12.5, 12.5, 18.5, 18.5)))
    return [bx(b, "group")] + [sq(q, f"item{i}", inner=False) for i, q in enumerate(small_)] + pointer(*a, S(n, 3, 4)) + [px(n - 1.5, n - 1.5, name="tip", acc=True, join=("arrow0", "head0"))]


# ---- folders of a tree
def tree_folder(n, open_=False):
    p, o = S(n, ([(1.5, 2.5), (6.5, 2.5), (8.5, 4.5), (14.5, 4.5), (14.5, 13.5), (1.5, 13.5)], [(1.5, 13.5), (3.5, 7.5), (14.5, 7.5), (12.5, 13.5)]), ([(1.5, 3.5), (7.5, 3.5), (9.5, 5.5), (18.5, 5.5), (18.5, 16.5), (1.5, 16.5)], [(1.5, 16.5), (4.5, 9.5), (18.5, 9.5), (15.5, 16.5)]))
    if not open_:
        return [Part(poly(p, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="folder", fill=True, closed=True)]
    back = [(p[5][0], p[5][1]), p[0], p[1], p[2], (p[3][0] - 1, p[3][1]), (p[3][0] - 1, o[1][1])]
    return [Part(poly(back, r={1: 0.5, 4: 0.5}), name="back", join=("front",)), Part(poly(o, closed=True, r={0: 0.5, 2: 0.7, 3: 0.7}), name="front", fill=True, closed=True, join=("back",))]


def solid_folder(n, open_):
    """The solid folder of a tree. Open, its flap stands clear of the folder behind it."""
    parts = solid(tree_folder(n, open_))
    if open_:
        parts[0] = Part(poly(S(n, [(1.5, 5.5), (1.5, 2.5), (6.5, 2.5), (8.5, 4.5), (13.5, 4.5), (13.5, 5.5)], [(1.5, 7.5), (1.5, 3.5), (7.5, 3.5), (9.5, 5.5), (17.5, 5.5), (17.5, 7.5)]), r={1: 0.5, 4: 0.5}), name="back")
    return parts


for _name, _say, _open in (("TreeFolderFolder", "a folder in a tree", False), ("TreeFolderFolderOpen", "an open folder in a tree", True)):
    glyph(_name, _say, small=True, styles=RO, offcentre=_open)(lambda n, o=_open: tree_folder(n, o))
    glyph(f"{_name}Fill", f"{_say}, solid", small=True, styles=RO, offcentre=_open)(lambda n, o=_open: solid_folder(n, o))


# ---------------------------------------------------------------- batch: writing, languages, text
def script(ch, x0, y0, x1, y1, inner=True, **kw):
    """One written character in a box of pixel centres. Its joints land on pixel centres."""
    def p(*uv):
        return [(math.floor(x0 + u * (x1 - x0) - 1e-6) + 0.5, math.floor(y0 + v * (y1 - y0) - 1e-6) + 0.5) for u, v in uv]
    free = lambda u, v: (x0 + u * (x1 - x0), y0 + v * (y1 - y0))
    left, right, top, foot = (math.floor(v) + 0.5 for v in (x0, x1, y0, y1))
    if ch == "A" and right - left < 7:                    # too narrow for legs that lean: its counter would close
        ch = "narrow"
    full = lambda *q: "".join(rrect(x - 0.5, y - 0.5, x + 0.5, y + 0.5, 0) for x, y in q)           # joints in whole pixels
    side = lambda a, b, c, d: rrect(a - 0.5, b - 0.5, c + 0.5, d + 0.5, 0)
    ring = lambda a, b, c, d: side(a, b, c, b) + side(a, d, c, d) + side(a, b, a, d) + side(c, b, c, d)   # a box of straight strokes
    whole = ()                                            # the strokes that are drawn as whole pixels
    if ch == "no":                                        # the Japanese no: one stroke, open enough for a small cell
        c = [free(*q) for q in ((0.56, 0.06), (0.52, 0.5), (0.38, 0.94), (0.2, 0.94), (-0.1, 0.94), (-0.08, 0.0), (0.56, 0.0), (1.16, 0.0), (1.14, 0.94), (0.62, 1.0))]
        ds = [Path().M(*c[0]).C(*c[1], *c[2], *c[3]).C(*c[4], *c[5], *c[6]).C(*c[7], *c[8], *c[9]).s()]
    elif ch == "ka":                                      # its long stroke runs at 45 degrees
        m, k = p((0.45, 0))[0][0], 2 if x1 - x0 > 8 else 1
        bar_ = p((0, 0.28))[0][1]
        ds = [poly([(left, bar_), (right, bar_), (right, foot - k), (right - k, foot)]), poly([(m, top), (m, foot - (m - left)), (left, foot)]), full((right, bar_), (right, foot - k), (right - k, foot), (m, foot - (m - left)), (left, foot))]
        whole = (2,)
    elif ch == "ga":
        (m, bar_), (_, end) = p((0.45, 0.12), (0, 0.95))
        ds = [poly([(left, bar_), (m, bar_), (m, end - (m - left)), (left, end)])] + [poly(p(*q)) for q in (((0.75, 0), (0.75, 1)), ((0.75, 0.5), (1, 0.5)))] + [full((m, bar_), (m, end - (m - left)), (left, end))]
        whole = (3,)
    elif ch == "bo":
        (a, mid_), (b, _) = p((0.05, 0.42), (0.95, 0))
        ds = [poly([(a + mid_ - top, top), (a, mid_), (b, mid_), (b, foot - 2), (b - 2, foot)])]
    elif ch == "narrow":                                  # shoulders at 45 degrees, an apex of one or two pixels
        k = 2 if right - left < 6 else 3
        bar_ = top + max(k + 1, math.floor((foot - top) * 0.6))
        ds = [poly([(left, foot), (left, top + k), (left + k, top), (right - k, top), (right, top + k), (right, foot)]), poly([(left, bar_), (right, bar_)]), full((left, top + k), (left + k, top), (right - k, top), (right, top + k), (left, foot), (right, foot))]
        whole = (2,)
    elif ch == "A":                                       # an even letter has a top of two pixels, so that both legs lean alike
        c, y = (left + right) / 2, p((0, 0.65))[0][1]
        t = 0.5 if (right - left) % 2 else 0
        k = t + (c - t - left) * (y - top) / (foot - top) - 0.3      # the bar ends inside the legs
        ds = [poly([(left, foot), (c - t, top), (c + t, top), (right, foot)] if t else [(left, foot), (c, top), (right, foot)]), poly([(c - k, y), (c + k, y)])] + ([] if t else [full((c, top))])
        whole = (2,)
    elif ch == "men":                                     # the traditional sign for a gate: two doors
        k = round((right - left) / 3)
        ds = [ring(a, top, a + k, top + k) + side(leg, top, leg, foot) for a, leg in ((left, left), (right - k, right))]
        whole = (0, 1)
    elif ch == "a_":                                        # the Japanese a
        c = [free(*q) for q in ((0.82, 0.38), (0.72, 0.82), (0.24, 1.06), (0.1, 0.84), (0.0, 0.6), (0.42, 0.44), (0.7, 0.46), (1.08, 0.5), (1.1, 0.96), (0.62, 1.0))]
        loop = Path().M(*c[0]).C(*c[1], *c[2], *c[3]).C(*c[4], *c[5], *c[6]).C(*c[7], *c[8], *c[9]).s()
        ds = [poly(p((0.05, 0.2), (0.95, 0.2))), poly(p((0.45, 0), (0.45, 0.8))), loop]
    else:
        lines, shut = {
            "zhong": ([((0.5, 0), (0.5, 1))], [((0, 0.25), (1, 0.25), (1, 0.75), (0, 0.75))]),
            "ri": ([((0.13, 0.5), (0.87, 0.5))], [((0.13, 0), (0.87, 0), (0.87, 1), (0.13, 1))]),
            "zhe": ([((0.5, 0), (0.5, 1)), ((0, 0), (1, 1)), ((1, 0), (0, 1))], []),
            "T": ([((0, 0.15), (0, 0), (1, 0), (1, 0.15)), ((0.5, 0), (0.5, 1))], []),
        }[ch]
        ds = [poly(p(*q)) for q in lines] + [ring(*p(q[0])[0], *p(q[2])[0]) for q in shut]
        whole = range(len(lines), len(ds))
    names = tuple(f"{ch}{i}" for i in range(len(ds)))
    return [Part(d, role="solid" if i in whole else "stroke", name=m, inner=inner, join=names, **kw) for i, (m, d) in enumerate(zip(names, ds))]


def toned(n, x, y, k, tone="bar"):
    """A small a with its tone above it: Pinyin. x is its left edge, y its foot, k its width."""
    r = k / 2
    out = [Part(circle(x + r, y - r, r), name=f"ring{x}", closed=True, inner=True, join=(f"stem{x}",)), iv(x + k, y - k, y, f"stem{x}")]
    out[1].join = (f"ring{x}",)
    return out + [il(x, x + k, y - k - 2, f"tone{x}")]


def cell(n, half=False):
    return bx(S(n, (3.5, 1.5, 12.5, 14.5), (5.5, 1.5, 14.5, 18.5)) if half else (1.5, 1.5, n - 1.5, n - 1.5), "cell")


def in_cell(n, ch, half):
    return [cell(n, half)] + script(ch, *(S(n, (5.5, 4.5, 10.5, 11.5), (7.5, 5.5, 12.5, 14.5)) if half else S(n, (3.5, 3.5, 12.5, 12.5), (4.5, 4.5, 15.5, 15.5))))


for _name, _ch, _half, _say in (("FullHiragana", "no", False, "full-width Hiragana"), ("FullKatakana", "ka", False, "full-width Katakana"), ("HalfKatakana", "ka", True, "half-width Katakana"),
                                ("FullAlpha", "A", False, "full-width Latin letters"), ("HalfAlpha", "A", True, "half-width Latin letters")):
    glyph(_name, f"write in {_say}: the letter in its cell", styles=RO)(lambda n, c=_ch, h=_half: in_cell(n, c, h))
    glyph(f"{_name}PrivateMode", f"write in {_say}, and learn nothing from it: the cell is solid", styles=RO)(lambda n, c=_ch, h=_half: solid(in_cell(n, c, h)))


def big(n, ch):
    return script(ch, *S(n, (1.5, 1.5, 14.5, 14.5), (1.5, 1.5, 18.5, 18.5)), inner=False)


for _name, _ch, _say in (("Japanese", "a_", "write in Japanese"), ("Korean", "ga", "write in Korean"), ("ChineseChangjie", "ri", "write Chinese with Changjie"), ("ChineseBoPoMoFo", "bo", "write Chinese with Bopomofo")):
    glyph(_name, _say, styles=RO)(lambda n, c=_ch: big(n, c))


def in_bubble(n, ch):
    return [bubble(n), px(*S(n, (3.5, 14.5), (4.5, 18.5)), name="tip", join=("bubble",))] + script(ch, *(S(n, (3.5, 4.5, 12.5, 9.5), (4.5, 4.5, 15.5, 12.5)) if ch == "men" else S(n, (4.5, 4.5, 10.5, 9.5), (6.5, 4.5, 12.5, 12.5)) if ch == "zhong" else S(n, (4.5, 4.5, 11.5, 9.5), (6.5, 4.5, 13.5, 12.5))))


for _name, _ch, _say in (("LanguageJpn", "ka", "Japanese"), ("LanguageKor", "ga", "Korean"), ("LanguageChs", "zhong", "Chinese, in simplified characters"), ("LanguageCht", "men", "Chinese, in traditional characters")):
    glyph(_name, f"the language: {_say}", styles=RF)(lambda n, c=_ch: in_bubble(n, c))


@glyph("LangJPN", "the input language is Japanese", styles=RA)
def lang_jpn(n):
    return script("no", *S(n, (3.5, 1.5, 12.5, 10.5), (4.5, 1.5, 15.5, 13.5)), inner=False) + [bar_h(1.5, n - 1.5, n - 1.5, "line", acc=True)]


@glyph("CHTLanguageBar", "the bar for writing Chinese", styles=RFA)
def cht_bar(n):
    b, c, xs, y = S(n, ((1.5, 1.5, 14.5, 10.5), (4.5, 3.5, 11.5, 8.5), (1, 5, 9, 13), 13), ((1.5, 1.5, 18.5, 13.5), (5.5, 3.5, 14.5, 11.5), (1, 6, 12, 17), 16))
    return [bx(b, "case")] + script("zhong", *S(n, (4.5, 3.5, 10.5, 8.5), (5.5, 3.5, 13.5, 11.5))) + [sq((x, y, x + 2, y + 2), f"key{i}", inner=False, acc=True) for i, x in enumerate(xs)]


@glyph("ChineseQuick", "write Chinese with Quick", styles=RA)
def chinese_quick(n):
    return script("ri", *S(n, (5.5, 1.5, 15.5, 14.5), (7.5, 1.5, 19.5, 18.5)), inner=False) + [bar_h(a, b, y, f"dash{i}", acc=True) for i, (a, b, y) in enumerate(S(n, ((2.5, 4.5, 3.5), (1.5, 4.5, 7.5), (2.5, 4.5, 11.5)), ((2.5, 6.5, 4.5), (1.5, 6.5, 9.5), (2.5, 6.5, 14.5))))]


glyph("ChinesePinyin", "write Chinese with Pinyin", styles=RO, small=True)(lambda n: [p for p in toned(n, *S(n, (2.5, 14.5, 11), (2.5, 18.5, 15)))])
glyph("DoublePinyin", "write Pinyin with two keys for each syllable", styles=RO)(lambda n: toned(n, *S(n, (1.5, 11.5, 5), (1.5, 14.5, 7))) + toned(n, *S(n, (9.5, 11.5, 5), (11.5, 14.5, 7))))
glyph("PinyinIMELogo", "the Pinyin keyboard", styles=RO)(lambda n: [cell(n)] + toned(n, *S(n, (5.5, 11.5, 5), (6.5, 14.5, 7))))
glyph("PinyinIMELogo2", "the Pinyin keyboard, solid", styles=RO)(lambda n: solid([cell(n)] + toned(n, *S(n, (5.5, 11.5, 5), (6.5, 14.5, 7)))))
glyph("FuzzyReading", "accept a syllable that sounds alike", styles=RA)(lambda n: [q for q in toned(n, *S(n, (3.5, 9.5, 7), (4.5, 11.5, 9))) if not q.name.startswith("tone")] + [
    Part(poly(S(n, [(1.5, 14.5), (4.5, 11.5), (7.5, 14.5), (8.5, 14.5), (11.5, 11.5), (14.5, 14.5)], [(1.5, 18.5), (5.5, 14.5), (9.5, 18.5), (10.5, 18.5), (14.5, 14.5), (18.5, 18.5)])), name="wave", acc=True, join=("trough",)), sq(S(n, (7, 14, 9, 15), (9, 18, 11, 19)), "trough", inner=False, acc=True, join=("wave",))])


# ---- Romanji: the letter R, then what the key does
def big_r(n):
    x, y0, y1, w, h = S(n, (1.5, 1.5, 14.5, 5, 6), (1.5, 1.5, 18.5, 7, 8))
    r = h / 2
    return [Part(Path().M(x, y1).V(y0).H(x + w - r).A(r, x + w - r, y0 + h).H(x + 0.4).s(), name="r0", join=("r1",)), Part(poly([(x + w - r - S(n, 0.5, 0.5), y0 + h), (x + w, y1)]), name="r1", join=("r0",))]


def romanji(n, kind):
    c = S(n, 12.5, 15.5)
    k = S(n, 2, 3)
    lock = badge(n, "lock")
    up = pointer(c, n - 1.5 if kind == "shift" else n - 4.5, c, S(n, 5.5, 6.5), S(n, 2, 3))
    if kind == "o":
        return big_r(n) + [Part(circle(c, S(n, 12.5, 15.5), k), name="o", closed=True, acc=True), bar_h(c - k, c + k, S(n, 7.5, 9.5), "tone", acc=True)]
    if kind == "lock":
        return big_r(n) + lock
    if kind == "shift":
        return big_r(n) + up
    return big_r(n) + up + [bar_h(c - k, c + k, n - 1.5, "bar", acc=True)]


for _name, _kind, _say in (("JpnRomanji", "o", "write Japanese in Latin letters"), ("JpnRomanjiLock", "lock", "Latin letters stay on"), ("JpnRomanjiShift", "shift", "Latin letters while Shift is held"), ("JpnRomanjiShiftLock", "both", "Latin capital letters stay on")):
    glyph(_name, _say, styles=RA, offcentre=True)(lambda n, k=_kind: romanji(n, k))


def small_keys(n, kind):
    """A keyboard with a mark: the space bar is as long as the mark leaves room for."""
    return cut_back([p for p in raw("KeyboardClassic", n) if p.name != "space"], badge(n, kind)) + [Part(rrect(*S(n, (4, 9, 7, 11), (3, 11, 8, 13)), 0), role="solid", inner=True, name="space")]


glyph("QWERTYOn", "the letter keyboard is on", styles=RA, offcentre=True)(lambda n: small_keys(n, "check"))
glyph("QWERTYOff", "the letter keyboard is off", styles=RA, offcentre=True)(lambda n: small_keys(n, "x"))
glyph("Key12On", "the keyboard with twelve keys is on", styles=RA, offcentre=True)(lambda n: cut_back([bx((1.5, 1.5, S(n, 10.5, 13.5), n - 1.5), "case")], badge(n, "check")) +
    [sq((x, y, x + S(n, 1, 2), y + S(n, 1, 2)), f"key{i}{j}") for i, x in enumerate(S(n, (3, 5, 7), (3, 6, 9))) for j, y in enumerate(S(n, (3, 5, 7, 9), (3, 6, 9, 12)))])


# ---- spelling: a letter of the language and a check mark
def spelt(n, ch):
    a, t = S(n, ((1.5, 1.5, 9.5, 8.5), [(5.5, 11.5), (8.5, 14.5), (14.5, 8.5)]), ((1.5, 1.5, 11.5, 11.5), [(7.5, 14.5), (11.5, 18.5), (18.5, 11.5)]))
    if ch == "zhe" and n == 16:
        a = (1.5, 1.5, 9.5, 9.5)                          # its diagonals run at 45 degrees
    return script(ch, *a, inner=False) + [Part(poly(t), name="tick", acc=True)]


for _name, _ch, _say in (("Spelling", "A", "check the spelling"), ("SpellingKorean", "ga", "check the spelling of Korean"), ("SpellingSerbian", "zhe", "check the spelling of Serbian"), ("SpellingChinese", "zhong", "check the spelling of Chinese")):
    glyph(_name, _say, styles=RA)(lambda n, c=_ch: spelt(n, c))


# ---- the text cursor
def ibeam(x, y0, y1, k, name="beam", **kw):
    return [bar_v(x, y0, y1, name, join=(f"{name}t", f"{name}b"), **kw), bar_h(x - k, x + k, y0, f"{name}t", join=(name,), **kw), bar_h(x - k, x + k, y1, f"{name}b", join=(name,), **kw)]


glyph("IBeam", "the pointer over text", styles=RO)(lambda n: ibeam(mid(n), 1.5, n - 1.5, S(n, 2, 3)))


@glyph("IBeamOutline", "the pointer over text, its outline", styles=RO)
def ibeam_outline(n):
    a, b, k = S(n, (6.5, 9.5, 4.5), (8.5, 11.5, 5.5))
    lo, hi, t = 1.5, n - 1.5, S(n, 3, 3)
    x0, x1 = n / 2 - k, n / 2 + k
    return [Part(poly([(x0, lo), (x1, lo), (x1, lo + t), (b, lo + t), (b, hi - t), (x1, hi - t), (x1, hi), (x0, hi), (x0, hi - t), (a, hi - t), (a, lo + t), (x0, lo + t)], closed=True, r=0.5), name="beam", closed=True)]


@glyph("Type", "type text", styles=RA)
def type_(n):
    return script("T", *S(n, (1.5, 2.5, 8.5, 13.5), (1.5, 3.5, 11.5, 16.5)), inner=False) + ibeam(*S(n, (12.5, 1.5, 14.5, 2), (15.5, 1.5, 18.5, 3)), acc=True)


@glyph("TextCursor2", "where the text goes on", styles=RA)
def text_cursor2(n):
    return [bar_h(*q, f"text{i}") for i, q in enumerate(S(n, ((1.5, 14.5, 1.5), (1.5, 7.5, 5.5), (1.5, 7.5, 9.5), (1.5, 7.5, 13.5)), ((1.5, 18.5, 1.5), (1.5, 10.5, 6.5), (1.5, 10.5, 11.5), (1.5, 10.5, 16.5))))] + ibeam(*S(n, (12.5, 4.5, 14.5, 2), (15.5, 5.5, 18.5, 3)), acc=True)


@glyph("TextSelect", "select text", styles=RFA)
def text_select(n):
    b, rows, x = S(n, ((1.5, 3.5, 9.5, 12.5), ((3.5, 7.5, 6.5), (3.5, 6.5, 9.5)), 12.5), ((1.5, 4.5, 12.5, 15.5), ((4.5, 9.5, 8.5), (4.5, 7.5, 11.5)), 15.5))
    return [bx(b, "selection")] + [il(*q, f"text{i}") for i, q in enumerate(rows)] + ibeam(*S(n, (12.5, 1.5, 14.5, 2), (16.5, 1.5, 18.5, 2)), acc=True)


@glyph("TextNavigate", "move through text", styles=RA)
def text_navigate(n):
    m, k, a = mid(n), S(n, 2, 3), S(n, 4.5, 5.5)
    hi = n - S(n, 2.5, 2.5)
    return ibeam(m, 1.5, n - 1.5, S(n, 1, 2)) + [Part(poly([(1.5 + k, m - k), (1.5, m), (1.5 + k, m + k)]), name="left", acc=True), Part(poly([(hi + 1 - k - 1, m - k), (hi, m), (hi - k, m + k)]), name="right", acc=True)]


@glyph("TextEdit", "edit a field of text", styles=RA)
def text_edit(n):
    f, x, t = S(n, ([(8.5, 3.5), (1.5, 3.5), (1.5, 12.5), (8.5, 12.5)], 12.5, (4.5, 5.5, 8.5, 10.5)), ([(11.5, 4.5), (1.5, 4.5), (1.5, 15.5), (11.5, 15.5)], 15.5, (4.5, 7.5, 10.5, 12.5)))
    return [Part(poly(f, r=0.5), name="field")] + letter_a(*S(n, (((3.5, 10.5), (5.5, 5.5), (6.5, 5.5), (8.5, 10.5)), 8.5), (((4.5, 13.5), (7.5, 6.5), (10.5, 13.5)), 11.5)), inner=False) + ibeam(*S(n, (12.5, 1.5, 14.5, 2), (15.5, 1.5, 18.5, 3)), acc=True)


glyph("GrammarOptions", "the settings of the grammar check", styles=RA, offcentre=True)(lambda n: (script("A", *S(n, (1.5, 1.5, 7.5, 8.5), (1.5, 1.5, 9.5, 10.5)), inner=False) if n == 20 else
    [Part(poly([(1.5, 8.5), (4.5, 1.5), (7.5, 8.5)]), name="legs", join=("bar",)), Part(poly([(2.4, 6.5), (6.6, 6.5)]), name="bar", join=("legs",))]) + gear_badge(n))


@glyph("Lexicon", "a word list", styles=RF)
def lexicon(n):
    b, x, ch = S(n, ((2.5, 1.5, 13.5, 14.5), 4.5, (((6.5, 11.5), (8.5, 4.5), (9.5, 4.5), (11.5, 11.5)), 9.5)), ((3.5, 1.5, 16.5, 18.5), 6.5, (((8.5, 13.5), (11.5, 5.5), (14.5, 13.5)), 10.5)))
    return [bx(b, "book", join=("spine",)), post(x, b[1], b[3], "spine", "book")] + letter_a(*ch)


@glyph("ComposeMode", "the word that is being composed: it is underlined", styles=RA)
def compose_mode(n):
    a, x, ys, ds = S(n, ((1.5, 2.5, 9.5, 10.5), 13.5, (1.5, 11.5), ((1, 4), (6, 9), (11, 15))), ((1.5, 2.5, 11.5, 13.5), 16.5, (1.5, 14.5), ((1, 5), (7, 12), (14, 19))))
    return script("A", *a, inner=False) + [bar_v(x, *ys, "caret")] + [sq((p, n - 2, q, n - 1), f"dash{i}", inner=False, acc=True) for i, (p, q) in enumerate(ds)]


@glyph("ExpressiveInputEntry", "put in emoji, pictures and symbols", styles=RFA)
def expressive(n):
    c, r, e, s, x = S(n, ((6, 8), 4.5, ((4, 6, 5, 8), (7, 6, 8, 8)), (3, 55, 125), 13.5), ((7, 10), 5.5, ((4, 7, 6, 10), (8, 7, 10, 10)), (3.5, 40, 140), 16.5))
    return [Part(circle(*c, r), name="face", fill=True, closed=True), sq(e[0], "eye0"), sq(e[1], "eye1"), Part(arc(c[0], c[1] + S(n, -0.5, 0), *s), name="smile", inner=True)] + ibeam(x, 1.5, n - 1.5, S(n, 1, 2), acc=True)


@glyph("CharacterAppearance", "how the letters of captions look", styles=RFA)
def character_appearance(n):
    b, a, xs, y = S(n, ((1.5, 1.5, 14.5, 10.5), (5.5, 3.5, 10.5, 8.5), (3, 7, 11), 13), ((1.5, 1.5, 18.5, 13.5), (6.5, 3.5, 13.5, 11.5), (4, 9, 14), 17))
    return [bx(b, "case")] + script("A", *a, acc=True) + [sq((x, y, x + 2, y + 2), f"dot{i}", inner=False) for i, x in enumerate(xs)]


# ---- short words, in letters
def spell_out(word, x, y, w=2, h=4, m=2, gap=1, wide=None, inner=True):
    """Capitals w + 1 pixels wide and h + 1 high, whose middle stroke is m below the top; wide gives a letter another width."""
    out = []
    for i, ch in enumerate(word):
        k = 0 if ch == "I" else (wide or {}).get(ch, w)
        shapes = {"P": [[(0, h), (0, 0), (k, 0), (k, m), (0.4, m)]], "D": [[(0, m), (0, 0), (k, 0), (k, h), (0, h), (0, m)]], "F": [[(k, 0), (0, 0), (0, h)], [(0.4, m), (k - 1, m)]],
                  "G": [[(k, 0), (0, 0), (0, h), (k, h), (k, m), (k - 1, m)]], "I": [[(0, 0), (0, h)]], "C": [[(k, 0), (0, 0), (0, h), (k, h)]], "T": [[(0, 0), (k, 0)], [(k / 2, 0.4), (k / 2, h)]],
                  "R": [[(0, h), (0, 0), (k, 0), (k, m), (0.4, m)], [(k - h + m, m), (k, h)]]}[ch]
        names = tuple(f"{ch}{i}{j}" for j in range(len(shapes)))
        out += [Part(poly([(x + a, y + b) for a, b in q], r={2: 1.0, 3: 1.0} if ch == "D" else 0), name=m_, inner=inner, join=names) for m_, q in zip(names, shapes)]
        x += k + 1 + gap
    return out


glyph("CC", "closed captions", styles=RF)(lambda n: [bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "case")] + spell_out("CC", *S(n, (4.5, 5.5), (5.5, 6.5)), w=S(n, 2, 3), h=S(n, 5, 7), gap=2))
glyph("GIF", "a moving picture (GIF)", styles=RF)(lambda n: [bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "case")] + spell_out("GIF", *S(n, (3.5, 5.5), (4.5, 6.5)), w=S(n, 2, 3), h=S(n, 4, 6), m=S(n, 2, 3), wide={"G": S(n, 3, 4)}))


@glyph("PDF", "a PDF document", styles=RO)
def pdf(n):
    b = S(n, [(3.5, 6.5), (3.5, 1.5), (9.5, 1.5), (12.5, 4.5), (12.5, 6.5)], [(3.5, 8.5), (3.5, 1.5), (12.5, 1.5), (16.5, 5.5), (16.5, 8.5)])
    return [Part(poly(b, r={1: 0.5}), name="page")] + spell_out("PDF", *S(n, (1.5, 8.5), (1.5, 10.5)), w=S(n, 3, 4), h=S(n, 6, 8), m=S(n, 3, 4), inner=False)


@glyph("RTTLogo", "text while you talk on the phone", styles=RA)
def rtt(n):
    return spell_out("RTT", 1.5, 1.5, w=S(n, 2, 4), h=S(n, 5, 7), m=S(n, 3, 4), wide={"R": S(n, 4, 5)}, inner=False) + [bar_h(1.5, b, y, f"text{i}", acc=True) for i, (b, y) in enumerate(S(n, ((14.5, 10.5), (9.5, 13.5)), ((18.5, 13.5), (11.5, 17.5))))]


@glyph("Beta", "a trial version (beta)", styles=RO)
def beta(n):
    x, y0, y1, w1, w2, h1 = S(n, (4.5, 1.5, 14.5, 5, 6, 4), (5.5, 1.5, 18.5, 7, 8, 6))
    ym, yb = y0 + h1, y0 + h1 + S(n, 6, 8)
    r1, r2 = h1 / 2, (yb - ym) / 2
    return [Part(Path().M(x, y1).V(y0 + r1).A(r1, x + r1, y0).H(x + w1 - r1).A(r1, x + w1 - r1, ym).H(x + 2).s(), name="top", join=("low",)), Part(Path().M(x + w1 - r1, ym).H(x + w2 - r2).A(r2, x + w2 - r2, yb).H(x).s(), name="low", join=("top",))]


@glyph("Unit", "the unit of measure", styles=RA)
def unit(n):
    y, k, h, r, xs = S(n, (4.5, 2, 3, (9.5, 14.5), (1.5, 4.5, 7.5, 10.5, 13.5)), (5.5, 3, 4, (12.5, 18.5), (1.5, 5.5, 9.5, 13.5, 17.5)))
    lo, hi = xs[0], xs[-1]
    out = [Part(poly([(lo, y), (hi, y)]), name="shaft", acc=True, join=("h0", "h1")), Part(poly([(lo + k, y - k), (lo, y), (lo + k, y + k)]), name="h0", acc=True, join=("shaft",)), Part(poly([(hi - k, y - k), (hi, y), (hi - k, y + k)]), name="h1", acc=True, join=("shaft",))]
    return out + [bar_h(lo, hi, r[1], "rule", join=tuple(f"t{i}" for i in range(5)))] + [bar_v(x, r[0] if i % 2 == 0 else r[0] + 2, r[1], f"t{i}", join=("rule",)) for i, x in enumerate(xs)]


@glyph("Caption", "a picture with a line of text", styles=RF)
def caption(n):
    b, hill, cut, sun, ls = S(n, ((1.5, 1.5, 14.5, 9.5), [(3.5, 9.5), (6.5, 6.5), (9.5, 9.5)], [(4.5, 8.5), (6.5, 6.5), (8.5, 8.5)], (10, 3, 12, 5), ((1.5, 14.5, 12.5), (1.5, 8.5, 14.5))),
                              ((1.5, 1.5, 18.5, 12.5), [(3.5, 12.5), (7.5, 8.5), (11.5, 12.5)], [(4.5, 11.5), (7.5, 8.5), (10.5, 11.5)], (13, 4, 15, 6), ((1.5, 18.5, 15.5), (1.5, 11.5, 18.5))))
    return [bx(b, "picture", join=("hill",)), Part(poly(hill), name="hill", inner=True, join=("picture",), knock_d=poly(cut)), sq(sun, "sun")] + [bar_h(*q, f"text{i}") for i, q in enumerate(ls)]


def spoken(n):
    xs = S(n, ((4, 6, 6, 8), (7, 4, 9, 10), (10, 5, 12, 9)), ((5, 7, 7, 10), (9, 5, 11, 12), (13, 6, 15, 11)))
    return [bubble(n)] + [sq(q, f"wave{i}") for i, q in enumerate(xs)]


glyph("Speech", "speech", styles=RF)(spoken)
glyph("SpeechSolidBold", "speech, solid", styles=RO)(lambda n: solid(spoken(n)))
@glyph("ClosedCaptionsInternational", "captions in another language: a globe and its captions", styles=RFA)
def captions_abroad(n):
    c, y, q, k, rows = S(n, (7.5, 6.5, 5, 2, ((1.5, 9.5, 14.5), (12.5, 14.5, 14.5))), (9.5, 8.5, 7, 3, ((1.5, 12.5, 18.5), (15.5, 18.5, 18.5))))
    oval = lambda v: Path().M(c - k, y).A(k, c + k, y, ry=v).A(k, c - k, y, ry=v).Z().s()
    names = ("globe", "equator", "meridians")
    return [Part(circle(c, y, q), name="globe", fill=True, closed=True, join=names), Part(poly([(c - q, y), (c + q, y)]), name="equator", inner=True, join=names, knock_d=poly([(c - q + 1, y), (c + q - 1, y)])),
            Part(oval(q), name="meridians", inner=True, closed=True, join=names, knock_d=oval(q - 1.5))] + \
           [bar_h(*w, f"line{i}", acc=True) for i, w in enumerate(rows)]



@glyph("Label", "a label", styles=RF)
def label(n):
    p, hole, ls = S(n, ([(1.5, 8), (4.5, 3.5), (14.5, 3.5), (14.5, 12.5), (4.5, 12.5)], (4, 7, 6, 9), ((8.5, 12.5, 6.5), (8.5, 11.5, 9.5))), ([(1.5, 10), (5.5, 4.5), (18.5, 4.5), (18.5, 15.5), (5.5, 15.5)], (5, 9, 7, 11), ((9.5, 15.5, 8.5), (9.5, 13.5, 11.5))))
    return [Part(poly(p, closed=True, r=0.5), name="label", fill=True, closed=True), sq(hole, "hole")] + [il(*q, f"text{i}") for i, q in enumerate(ls)]


glyph("AdvancedPaste", "paste in another form", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Paste", n), [
    Part(poly(S(n, [(8.5, 10.5), (8.5, 8.5), (14.5, 8.5), (14.5, 10.5)], [(10.5, 12.5), (10.5, 10.5), (18.5, 10.5), (18.5, 12.5)])), name="cap", acc=True, join=("stem",)), bar_v(*S(n, (11.5, 8.5, 14.5), (14.5, 10.5, 18.5)), "stem", acc=True, join=("cap",))]))


def access_point(n):
    """A mast that sends to both sides, in the upper left."""
    x, y, rs, k = S(n, (6.5, 5.5, (3, 5), 1), (7.5, 6.5, (3, 6), 2))
    return [bar_v(x, y, n - 1.5, "mast", join=("foot", "top")), bar_h(x - k, x + k, n - 1.5, "foot", join=("mast",)), sq((x - 1.5, y - 1.5, x + 1.5, y + 1.5), "top", inner=False, r=1.5, join=("mast",))] + \
           [Part(arc(x, y, q, *a), name=f"wave{i}{j}") for i, q in enumerate(rs) for j, a in enumerate(((328, 32), (148, 212)) if i == 0 else ((328, 32), (148, 212)))]


glyph("DefaultAPN", "the access point that the phone uses by itself", styles=RA, offcentre=True)(lambda n: cut_back(access_point(n), badge(n, "check")))
glyph("UserAPN", "an access point that the user added", styles=RA, offcentre=True)(lambda n: cut_back([p for p in access_point(n) if p.name != "wave10"], [
    sq(S(n, (11, 8, 13, 10), (14, 10, 17, 13)), "head", inner=False, acc=True, r=0.5), Part(Path().M(*S(n, (9, 15), (12, 19))).V(S(n, 13, 17)).A(S(n, 2, 3), *S(n, (11, 11), (15, 14))).H(S(n, 13, 16)).A(S(n, 2, 3), *S(n, (15, 13), (19, 17))).V(S(n, 15, 19)).Z().s(), role="solid", name="body", acc=True)]))


# ---------------------------------------------------------------- batch: devices, status, sharing
def frame_(n, name="frame", **kw):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), name, **kw)


def with_badge(base, kind, at="br"):
    return lambda n: cut_back(raw(base, n), badge(n, kind, at))


for _name, _base, _kind, _say in (("RememberedDevice", "CellPhone", "check", "a device that is remembered"), 
                                  ("Uninstall", "Package", "x", "remove a program"), ("DisconnectDisplay", "DeviceMonitorNoPic", "x", "disconnect a display"),
                                  
                                  ("DirectAccess", "Work", "net", "a direct link to the network of the workplace"), 
                                  
                                  ("USBSafeConnect", "USB", "shield", "a USB connection that is safe"),
                                  ("ClearClipboard", "Paste", "x", "empty the clipboard"), ("ResetDevice", "CellPhone", "sync", "set the device back to new"),
                                  ("QuarentinedItems", "Folder", "shield", "items that are held in quarantine"), ("PhoneResumeAlert", "CellPhone", "bang", "go on from the phone: something needs you"),
                                  ("GiftboxOpen", "EmojiTabCelebrationObjects", "check", "a gift that was opened"))[:6]:
    glyph(_name, _say, styles=RFA, offcentre=True)(with_badge(_base, _kind))
glyph("RoamingDomestic", "roaming in the home country", styles=RFA, offcentre=True)(lambda n: cut_back(house(n), badge(n, "roam")))
glyph("HomeGroup", "the network at home", styles=RFA, offcentre=True)(lambda n: cut_back(house(n), badge(n, "net")))
glyph("AddRemoteDevice", "add a device that is elsewhere: the remote sign on its screen", styles=RFA, offcentre=True)(lambda n: cut_back(raw("DeviceMonitorNoPic", n) +
    [Part(poly(q), name=f"way{i}", inner=True) for i, q in enumerate(S(n, ([(4.5, 3.5), (6.5, 5.5), (4.5, 7.5)], [(11.5, 3.5), (9.5, 5.5), (11.5, 7.5)]), ([(5.5, 5.5), (7.5, 7.5), (5.5, 9.5)], [(14.5, 5.5), (12.5, 7.5), (14.5, 9.5)])))], badge(n, "plus")))
glyph("ReportHacked", "report that an account was taken over", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Contact", n), badge(n, "bang"), curve=0.1))
glyph("RoamingInternational", "roaming in another country", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Globe", n), badge(n, "roam")) + ([Part(rrect(11, 10, 20, 12, 0), role="solid", hole=True, name="corner", only="filled")] if n == 20 else []))
glyph("StreamingEnterprise", "streaming inside the workplace", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Work", n), sent_out(n, True)))
glyph("SettingsBattery", "the settings of the battery", styles=RA, offcentre=True)(lambda n: cut_back(raw("Battery6", n), gear_badge(n)))


@glyph("BrowsePhotos", "look through the pictures", styles=RFA, offcentre=True)
def browse_photos(n):
    parts = cut_back(raw("Picture", n), badge(n, "search"))
    if n == 20:
        return parts
    hill = Part(poly([(1.5, 11.5), (4.5, 8.5), (5.5, 9.5)]), name="hill", inner=True, join=("frame",), knock_d=poly([(3.5, 9.5), (4.5, 8.5), (5.5, 9.5)]))      # the whole peak, beside the glass
    return [p for p in parts if p.name not in ("mtn", "sun")] + [hill, sq((10, 4, 12, 6), "sun")]


glyph("PostUpdate", "post an update", styles=RFA, offcentre=True)(lambda n: cut_back(raw("ActionCenter", n), badge(n, "up")) + [px(*q, name=f"tail{i}", join=("bubble",)) for i, q in enumerate(S(n, ((3.5, 14.5), (6.5, 11.5)), ((4.5, 18.5), (8.5, 14.5))))])
glyph("DictionaryCloud", "the word list that is kept in the cloud", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Dictionary", n), small_cloud(n)))
glyph("ProvisioningPackage", "a package that sets a device up", styles=RFA, offcentre=True)(lambda n: cut_back([frame_(n, "parcel", join=("lid",)), rule(1.5, n - 1.5, S(n, 5.5, 6.5), "lid", "parcel"), sq(S(n, (7, 3, 9, 5), (9, 3, 11, 6)), "tape")], gear_badge(n)))
def sent_out(n, two=False):
    """A dot in the corner and a wave or two that leave it."""
    c, w = S(n, ((8.5, 14.5), (3, 6)), ((10.5, 18.5), (4, 8))) if two else S(n, ((10.5, 14.5), (4,)), ((12.5, 18.5), (6,)))
    return [sq((c[0] - 0.5, c[1] - 0.5 - S(n, 0, 1), c[0] + S(n, 0.5, 1.5), c[1] + 0.5), "dot", inner=False, acc=True)] + [Part(arc(*c, q, 270, 360), name=f"wave{i}", acc=True) for i, q in enumerate(w)]


def small_cloud(n):
    """A solid cloud for the lower right corner."""
    x, y = S(n, (8, 15), (10, 19))
    return [Part(S(n, rrect(x, y - 3, x + 7, y, 1.5) + circle(x + 4.25, y - 3.25, 1.75) + circle(x + 2.25, y - 2.75, 1.25), rrect(x, y - 4, x + 9, y, 2) + circle(x + 5.5, y - 4.5, 2.5) + circle(x + 2.75, y - 3.75, 1.75)), role="solid", name="cloud", acc=True)]


def padlock(n, x0, y0, x1, y1, w, top, **kw):
    """A lock with an open body: its case and its bow, w either side of the middle."""
    c = (x0 + x1) / 2
    return [bx((x0, y0, x1, y1), "case", acc=True, join=("bow",), **kw), Part(Path().M(c - w, y0 - 0.5).V(top + w).A(w, c + w, top + w).V(y0 - 0.5).s(), name="bow", acc=True, join=("case",), **kw)]


glyph("InternetSharing", "share the internet connection", styles=RA, offcentre=True)(lambda n: cut_back(raw("Globe", n), sent_out(n)))


@glyph("Connect", "connect: a plug in front of its socket", styles=RFA)
def connect(n):
    a, b, m, pins, w = S(n, ((3.5, 4.5, 6.5, 11.5), (10.5, 4.5, 13.5, 11.5), 7.5, (6, 9), 1.5), ((4.5, 5.5, 8.5, 13.5), (12.5, 5.5, 15.5, 13.5), 9.5, (7, 11), 1.5))
    return [Part(Path().M(a[2], a[1]).H(a[0] + 1).A(1, a[0], a[1] + 1, sweep=0).V(a[3] - 1).A(1, a[0] + 1, a[3], sweep=0).H(a[2]).Z().s(), name="plug", fill=True, closed=True, join=("cord", "p0", "p1")), bar_h(1.5, a[0], m, "cord", join=("plug",))] + \
           [bar_h(a[2], a[2] + 2, y + 0.5, f"p{i}", join=("plug",)) for i, y in enumerate(pins)] + \
           [Part(poly([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], closed=True, r=0.5), name="socket", fill=True, closed=True, acc=True, join=("wire",)), bar_h(b[2], n - 1.5, m, "wire", acc=True, join=("socket",))]


@glyph("InPrivate", "browse in private: a mask", styles=RF)
def in_private(n):
    d, e = S(n, (Path().M(1.5, 4.5).H(14.5).V(8).A(3.5, 11, 11.5).C(9.5, 11.5, 9.5, 9.5, 8, 9.5).C(6.5, 9.5, 6.5, 11.5, 5, 11.5).A(3.5, 1.5, 8).Z(), ((4, 6, 6, 8), (10, 6, 12, 8))),
             (Path().M(1.5, 5.5).H(18.5).V(10).A(4.5, 14, 14.5).C(12, 14.5, 12, 11.5, 10, 11.5).C(8, 11.5, 8, 14.5, 6, 14.5).A(4.5, 1.5, 10).Z(), ((5, 8, 8, 10), (12, 8, 15, 10))))
    return [Part(d.s(), name="mask", fill=True, closed=True)] + [sq(q, f"eye{i}") for i, q in enumerate(e)]


def private_window(n):
    y, d, e = S(n, (4.5, Path().M(4, 7).H(12).V(9).A(2, 10, 11).C(9, 11, 9, 10, 8, 10).C(7, 10, 7, 11, 6, 11).A(2, 4, 9).Z(), ()), (5.5, Path().M(5, 8).H(15).V(11.5).A(2.5, 12.5, 14).C(11, 14, 11, 12.5, 10, 12.5).C(9, 12.5, 9, 14, 7.5, 14).A(2.5, 5, 11.5).Z(), ()))
    mask = moved([Part(d.s(), role="solid", name="mask", inner=True)] + [Part(rrect(*q, 0), role="solid", hole=True, name=f"eye{i}") for i, q in enumerate(S(n, ((5, 8, 7, 10), (9, 8, 11, 10)), ((6, 9, 9, 12), (11, 9, 14, 12))))], 0, S(n, 0, 1))
    return [bx((1.5, 1.5, n - 1.5, n - 1.5), "window"), rule(1.5, n - 1.5, y, "title", "window")] + mask


glyph("SystemInPrivate", "a window that browses in private", styles=RO)(private_window)
glyph("SystemInPrivateFilled", "a window that browses in private, solid", styles=RO)(lambda n: solid(private_window(n)))


@glyph("FavoriteList", "a list of favourites", styles=RA)
def favorite_list(n):
    rows, c, r = S(n, ((1.5, 14.5, 2.5), (1.5, 6.5, 6.5), (1.5, 6.5, 10.5)), None, None) if False else (S(n, ((1.5, 14.5, 2.5), (1.5, 6.5, 6.5), (1.5, 5.5, 10.5)), ((1.5, 18.5, 2.5), (1.5, 8.5, 7.5), (1.5, 6.5, 12.5))), S(n, (11, 11.3), (13.5, 14)), S(n, 4.4, 5.6))
    p = [(c[0] + (r if i % 2 == 0 else r * 0.45) * math.cos(math.radians(-90 + 36 * i)), c[1] + (r if i % 2 == 0 else r * 0.45) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]
    return [bar_h(*q, f"row{i}") for i, q in enumerate(rows)] + [Part(poly(p, closed=True), role="solid", name="star", acc=True)]


@glyph("EMI", "electromagnetic waves", styles=RA)
def emi(n):
    m, q, xs, k = S(n, (7.5, 1.5, (3.5, 6.5, 9.5, 12.5), 4.5), (9.5, 2.5, (2.5, 7.5, 12.5, 17.5), 5.5))
    p = Path().M(1.5, m).H(xs[0])
    for i, x in enumerate(xs[1:]):
        s = 1 if i % 2 else -1
        e = m + s * (k - (s > 0))                             # the trough keeps clear of the axis
        p = p.V(e).A(q, x, e, sweep=1 if s < 0 else 0)
    return [Part(p.V(m).H(n - 1.5).s(), name="wave", acc=True)] + [bar_h(1.5, n - 1.5, n - 1.5, "axis")]



def open_book(n):
    b, m = S(n, ((1.5, 3.5, 14.5, 12.5), 8), ((1.5, 4.5, 18.5, 15.5), 10))
    d = Path().M(b[0], b[1]).H(m - 1.5).L(m, b[1] + 1.5).L(m + 1.5, b[1]).H(b[2]).V(b[3]).H(m + 1.5).L(m, b[3] + 1.5).L(m - 1.5, b[3]).H(b[0]).Z()
    return b, m, Part(d.s(), name="book", fill=True, closed=True)


@glyph("ReadingMode", "read without distraction: an open book", styles=RF)
def reading_mode(n):
    b, m, book = open_book(n)
    ys, k = S(n, ((7, 9), 2), ((8, 10, 12), 4)) if False else S(n, ((6.5, 9.5), 2), ((8.5, 11.5), 3))
    return [book] + [il(b[0] + 2, b[0] + 2 + k, y, f"l{i}") for i, y in enumerate(ys)] + [il(b[2] - 2 - k, b[2] - 2, y, f"r{i}") for i, y in enumerate(ys)]


@glyph("ReadingList", "things to read later: an open book and its list", styles=RFA)
def reading_list(n):
    d, rows = S(n, (Path().M(1.5, 1.5).H(6).L(8, 3).L(10, 1.5).H(14.5).V(8.5).H(10).L(8, 10).L(6, 8.5).H(1.5).Z(), ((1.5, 14.5, 12.5), (1.5, 9.5, 14.5))), (Path().M(1.5, 1.5).H(7.5).L(10, 3.5).L(12.5, 1.5).H(18.5).V(11.5).H(12.5).L(10, 13.5).L(7.5, 11.5).H(1.5).Z(), ((1.5, 18.5, 15.5), (1.5, 11.5, 18.5))))
    return [Part(d.s(), name="book", fill=True, closed=True)] + [bar_h(*q, f"row{i}", acc=True) for i, q in enumerate(rows)]


def tab_of(n):
    """A tab of a browser, wide and low, on the edge of the page below it."""
    d = S(n, Path().M(1.5, 11.5).A(1, 2.5, 10.5, sweep=0).V(5.5).A(1, 3.5, 4.5).H(12.5).A(1, 13.5, 5.5).V(10.5).A(1, 14.5, 11.5, sweep=0).Z(), Path().M(1.5, 14.5).A(1, 2.5, 13.5, sweep=0).V(6.5).A(1, 3.5, 5.5).H(16.5).A(1, 17.5, 6.5).V(13.5).A(1, 18.5, 14.5, sweep=0).Z())
    return [Part(d.s(), name="tab", fill=True, closed=True, join=("foot0", "foot1")), px(1.5, S(n, 11.5, 14.5), name="foot0", join=("tab",)), px(n - 1.5, S(n, 11.5, 14.5), name="foot1", join=("tab",)), il(*S(n, (9.5, 11.5, 7.5), (11.5, 14.5, 9.5)), "title")]


glyph("Favicon", "the small picture of a page: a tab with its mark", styles=RFA)(lambda n: tab_of(n) + [Part(circle(*S(n, (6, 8, 2), (7, 10, 2))), role="solid", name="mark", inner=True, acc=True)])
glyph("Favicon2", "the small picture of a page: a tab with a square mark", styles=RF)(lambda n: tab_of(n) + [sq(S(n, (4, 6, 8, 10), (5, 8, 9, 12)), "mark")])


@glyph("OEM", "the maker of the device: a factory", styles=RF)
def oem(n):
    p, w = S(n, ([(1.5, 13.5), (1.5, 1.5), (4.5, 1.5), (4.5, 7.5), (8.5, 4.5), (8.5, 7.5), (12.5, 4.5), (14.5, 4.5), (14.5, 13.5)], ((4, 9, 6, 11), (7, 9, 9, 11), (10, 9, 12, 11))), ([(1.5, 17.5), (1.5, 2.5), (5.5, 2.5), (5.5, 9.5), (10.5, 5.5), (10.5, 9.5), (15.5, 5.5), (18.5, 5.5), (18.5, 17.5)], ((5, 12, 7, 15), (9, 12, 11, 15), (13, 12, 15, 15))))
    return [Part(poly(p, closed=True, r={0: 0.5, 8: 0.5}), name="factory", fill=True, closed=True)] + [sq(q, f"w{i}") for i, q in enumerate(w)]


glyph("RotationLock", "the screen does not turn: a turning arrow and a lock", styles=RA, offcentre=True)(lambda n: cut_back(raw("Refresh", n), padlock(n, *S(n, (9.5, 11.5, 14.5, 14.5, 1.5, 8.5), (11.5, 14.5, 18.5, 18.5, 2.5, 10.5)))))



def key_panel(n, y0, y1):
    """A small keyboard in whole pixels: a case with one row of keys and the space bar."""
    xs = S(n, (4, 7, 10), (5, 9, 13))
    return [bx((1.5, y0, n - 1.5, y1), "panel")] + [sq((x, y0 + 1.5, x + 2, y0 + 3.5), f"key{i}") for i, x in enumerate(xs)]


glyph("SIPMove", "move the keyboard on the screen", styles=RFA)(lambda n: key_panel(n, *S(n, (8.5, 13.5), (11.5, 16.5))) + [
    Part(poly(S(n, [(3.5, 1.5), (1.5, 3.5), (3.5, 5.5)], [(4.5, 2.5), (1.5, 5.5), (4.5, 8.5)])), name="l", acc=True, join=("bar",)), Part(poly(S(n, [(12.5, 1.5), (14.5, 3.5), (12.5, 5.5)], [(15.5, 2.5), (18.5, 5.5), (15.5, 8.5)])), name="r", acc=True, join=("bar",)), bar_h(1.5, n - 1.5, S(n, 3.5, 5.5), "bar", acc=True, join=("l", "r"))])
glyph("SIPUndock", "take the keyboard off the edge of the screen", styles=RFA)(lambda n: key_panel(n, *S(n, (9.5, 14.5), (13.5, 18.5))) + pointer(*S(n, (7.5, 7.5, 7.5, 1.5), (9.5, 11.5, 9.5, 1.5)), S(n, 3, 4)))
glyph("SIPRedock", "put the keyboard back on the edge of the screen", styles=RFA)(lambda n: key_panel(n, *S(n, (9.5, 14.5), (13.5, 18.5))) + pointer(*S(n, (7.5, 1.5, 7.5, 7.5), (9.5, 1.5, 9.5, 11.5)), S(n, 3, 4)))


@glyph("SearchAndApps", "search the programs", styles=RFA, offcentre=True)
def search_and_apps(n):
    a, k = S(n, (((1, 1, 6, 6), (8, 1, 13, 6), (1, 8, 6, 13)), 0.5), (((1, 1, 8, 8), (10, 1, 17, 8), (1, 10, 8, 17)), 0.5))
    lens, r, end = S(n, ((10.5, 10.5), 2, 14.5), ((13.5, 13.5), 3, 18.5))
    s = lens[0] + r * math.sqrt(0.5)
    return [bx((q[0] + 0.5, q[1] + 0.5, q[2] - 0.5, q[3] - 0.5), f"tile{i}") for i, q in enumerate(a)] + [Part(circle(*lens, r), name="lens", closed=True, acc=True, join=("grip",)), Part(poly([(s, s), (end, end)]), name="grip", acc=True, join=("lens",))]


@glyph("LEDLight", "a light (LED) on the device", styles=RFA)
def led_light(n):
    d, y, legs, r = S(n, (Path().M(5.5, 9.5).V(6.5).A(2.5, 10.5, 6.5).V(9.5), (3.5, 12.5, 9.5), ((6, 11, 7, 15), (9, 11, 10, 15)), (((8, 1.5), None),)), (Path().M(6.5, 12.5).V(8.5).A(3.5, 13.5, 8.5).V(12.5), (4.5, 15.5, 12.5), ((7, 14, 8, 19), (12, 14, 13, 19)), ()))
    q = S(n, (((2.5, 6.5), (1.5, 6.5)), ((13.5, 6.5), (14.5, 6.5)), ((4.5, 2.5), (3.5, 1.5)), ((11.5, 2.5), (12.5, 1.5))), (((3.5, 8.5), (1.5, 8.5)), ((16.5, 8.5), (18.5, 8.5)), ((5.5, 3.5), (3.5, 1.5)), ((14.5, 3.5), (16.5, 1.5))))
    return [Part(d.s() + "Z", name="dome", fill=True, closed=True, join=("rim",)), bar_h(*y, "rim", join=("dome",))] + [sq(p, f"leg{i}", inner=False) for i, p in enumerate(legs)] + [Part(poly(list(p)), name=f"ray{i}", acc=True) for i, p in enumerate(q)]


@glyph("DataSense", "how much data was used", styles=RA)
def data_sense(n):
    c, r = S(n, (8, 6.5), (10, 8.5))
    return [Part(arc(c, c, r, 5, 265), name="rest"), Part(Path().M(c + 1, c - 1).V(1).A(r - 0.5, n - 1, c - 1).Z().s(), role="solid", name="used", acc=True)]


@glyph("DataSenseBar", "how much data was used, as a bar", styles=RFA)
def data_sense_bar(n):
    b, f = S(n, ((1.5, 5.5, 14.5, 10.5), (3, 7, 9, 9)), ((1.5, 6.5, 18.5, 13.5), (3, 8, 11, 12)))
    return [bx(b, "bar"), sq(f, "used", acc=True)]


@glyph("Light", "light: a lamp that shines down", styles=RFA)
def light(n):
    m, d, base, q = S(n, (8, [(5.5, 4.5), (9.5, 4.5), (13.5, 8.5), (1.5, 8.5)], 1.5, (((8, 11), (8, 14.5)), ((4.5, 11.5), (3.5, 13.5)), ((11.5, 11.5), (12.5, 13.5)))), (10, [(6.5, 5.5), (12.5, 5.5), (17.5, 11.5), (1.5, 11.5)], 1.5, (((10, 14), (10, 18.5)), ((5.5, 14.5), (4.5, 17.5)), ((14.5, 14.5), (15.5, 17.5)))))
    rays_ = S(n, ((7.5, 10.5, 14.5), (3.5, 10.5, 12.5), (11.5, 10.5, 12.5)), ((9.5, 13.5, 18.5), (4.5, 13.5, 16.5), (14.5, 13.5, 16.5)))
    return [Part(poly(d, closed=True, r=0.5), name="shade", fill=True, closed=True, join=("cord",)), bar_v(math.floor(m) - 0.5, base, d[0][1], "cord", join=("shade",))] + [bar_v(*p, f"ray{i}", acc=True) for i, p in enumerate(rays_)]


@glyph("Effects", "effects: three sparkles", styles=RO)
def effects(n):
    return [Part(sparkle(*q), role="solid", name=f"s{i}") if isinstance(sparkle(*q), str) else sparkle(*q, name=f"s{i}") for i, q in enumerate(S(n, ((6.5, 8.5, 5), (12.5, 3.5, 2), (12.5, 12.5, 2)), ((7.5, 11.5, 6), (15.5, 4.5, 3), (15.5, 15.5, 3))))]


@glyph("PhotoCollection", "a collection of pictures", styles=RF)
def photo_collection(n):
    b, back, hill, cut, sun = S(n, ((1.5, 4.5, 11.5, 14.5), [(4.5, 1.5), (14.5, 1.5), (14.5, 11.5)], [(1.5, 12.5), (5.5, 8.5), (10.5, 13.5)], [(2.5, 11.5), (5.5, 8.5), (10.5, 13.5)], (8, 6, 10, 8)), ((1.5, 5.5, 14.5, 18.5), [(5.5, 1.5), (18.5, 1.5), (18.5, 14.5)], [(1.5, 15.5), (6.5, 10.5), (13.5, 17.5)], [(2.5, 14.5), (6.5, 10.5), (13.5, 17.5)], (10, 8, 12, 10)))
    return [Part(poly(back, r={1: 0.5}), name="back"), bx(b, "front", join=("hill",)), Part(poly(hill), name="hill", inner=True, join=("front",), knock_d=poly(cut)), sq(sun, "sun")]


glyph("RedEye", "take the red out of an eye", styles=RFA, offcentre=True)(lambda n: cut_back(small_eye(n, *S(n, (6, 1.5, 14.5, 4.5, 2), (7, 1.5, 18.5, 5.5, 3))), badge(n, "x")))


def screen_foot(n, *inside):
    return desk_monitor(n) + list(inside)


@glyph("SetlockScreen", "choose the picture of the lock screen", styles=RF)
def setlock_screen(n):
    case, w, top = S(n, ((5, 6, 11, 9), 1.5, 5.5), ((7, 8, 13, 12), 1.5, 6.5))
    c = n / 2
    return desk_monitor(n) + [sq(case, "case", join=("bow",)), Part(Path().M(c - w, case[1] + 0.5).V(top - 0.5).A(w, c + w, top - 0.5).V(case[1] + 0.5).s(), name="bow", inner=True, join=("case",))]


@glyph("SettingsDisplaySound", "the settings of the display and the sound", styles=RFA, offcentre=True)
def settings_display_sound(n):
    p, wv = S(n, ([(7, 11), (9, 11), (11, 9), (11, 15), (9, 13), (7, 13)], (12, 12, 2)), ([(9, 14), (11, 14), (14, 11), (14, 19), (11, 16), (9, 16)], (15, 15, 3)))
    m = [Part(poly(p, closed=True), role="solid", name="speaker", acc=True), Part(arc(p[2][0], (p[2][1] + p[3][1]) / 2, S(n, 3.0, 4.0), 315, 45), name="wave", acc=True)]
    return cut_back([bx((1.5, 1.5, n - 1.5, S(n, 11.5, 14.5)), "screen")], m)


@glyph("ShareBroadband", "share the mobile connection", styles=RO, offcentre=True)
def share_broadband(n):
    hs, xs, w = S(n, ((3, 6, 9), (1, 4, 7), 2), ((4, 8, 12), (1, 5, 9), 3))
    top = n - 1
    r = S(n, (3.5, 6.5), (4.5, 8.5))
    c = S(n, (8.5, 7.5), (10.5, 9.5))
    return [Part(rrect(x, top - h, x + w, top, 0), role="solid", name=f"bar{i}") for i, (x, h) in enumerate(zip(xs, hs))] + pointer(*S(n, (9.5, 2.5, 14.5, 2.5), (12.5, 3.5, 18.5, 3.5)), S(n, 1, 2)) if False else \
           [Part(rrect(x, top - h, x + w, top, 0), role="solid", name=f"bar{i}") for i, (x, h) in enumerate(zip(xs, hs))] + [Part(arc(S(n, 9.5, 12.5), S(n, 5.5, 7.5), q, 270, 360), name=f"wave{i}") for i, q in enumerate(S(n, (2, 4), (3, 6)))]


@glyph("DialUp", "a connection over the telephone line", styles=RFA)
def dial_up(n):
    b, leds, r = S(n, ((1.5, 9.5, 14.5, 14.5), ((4, 11, 6, 13), (8, 11, 12, 13)), None), ((1.5, 12.5, 18.5, 18.5), ((4, 14, 6, 17), (9, 14, 15, 17)), None))
    k = S(n, 7.5, 9.5)
    a = S(n, Path().M(2.5, 6.5).V(5.5).A(3, 5.5, 2.5).H(10.5).A(3, 13.5, 5.5).V(6.5), Path().M(3.5, 8.5).V(6.5).A(4, 7.5, 2.5).H(12.5).A(4, 16.5, 6.5).V(8.5))
    ends = S(n, ((2, 5, 5, 7), (11, 5, 14, 7)), ((2, 7, 6, 10), (14, 7, 18, 10)))
    return [bx(b, "modem")] + [sq(q, f"led{i}") for i, q in enumerate(leds)] + [Part(a.s(), name="grip", acc=True, join=("e0", "e1"))] + [sq(q, f"e{i}", inner=False, acc=True, r=0.5, join=("grip",)) for i, q in enumerate(ends)]


@glyph("Vibrate", "the phone vibrates", styles=RFA)
def vibrate(n):
    b, foot, l_, r_ = S(n, ((5.5, 1.5, 10.5, 14.5), (7, 11, 9, 12), [(3.5, 4.5), (1.5, 6.5), (3.5, 8.5), (1.5, 10.5)], None), ((6.5, 1.5, 13.5, 18.5), (9, 15, 11, 16), [(4.5, 5.5), (1.5, 8.5), (4.5, 11.5), (1.5, 14.5)], None))
    return [bx(b, "phone"), sq(S(n, (7, 11, 9, 13), (9, 14, 11, 16)), "button"), Part(poly(l_), name="left", acc=True), Part(poly([(n - x, y) for x, y in l_]), name="right", acc=True)]


# ---- what the status row of a phone shows
def transfer(n, x=None):
    """An arrow up and an arrow down, side by side."""
    a, b, k = S(n, (4.5, 11.5, 3), (5.5, 14.5, 4))
    return [q for i, (x, y0, y1) in enumerate(((a, n - 1.5, 1.5), (b, 1.5, n - 1.5))) for q in pointer(x, y0, x, y1, k, i)]


def small_transfer(n):
    return badge(n, "sync")


glyph("StatusDataTransfer", "data goes to and fro", styles=RO)(lambda n: transfer(n))
glyph("StatusDataTransferVPN", "data goes to and fro through a VPN", styles=RO, offcentre=True)(lambda n: moved_up(n) + shield_low(n))


def moved_up(n):
    a, b, y, k = S(n, (3.5, 8.5, (1.5, 9.5), 2), (4.5, 11.5, (1.5, 9.5), 3))
    return [q for i, (x, y0, y1) in enumerate(((a, y[1], y[0]), (b, y[0], y[1]))) for q in pointer(x, y0, x, y1, k, i)]


def shield_low(n):
    return badge(n, "shield")


glyph("StatusDataTransferRoaming", "data goes to and fro while roaming", styles=RO, offcentre=True)(lambda n: moved_up(n) + roaming_mark(n))


def sglte(n, *more):
    """Two networks at once: two sets of bars, one above the other."""
    xs, hs, w, y = S(n, ((1, 4, 7), (2, 4, 6), 2, (7, 15)), ((1, 5, 9), (3, 5, 8), 3, (9, 19)))
    return [Part(rrect(x, base - h, x + w, base, 0), role="solid", name=f"bar{j}{i}") for j, base in enumerate(y) for i, (x, h) in enumerate(zip(xs, hs))] + list(more)


glyph("StatusSGLTE", "two mobile networks at once", styles=RO, offcentre=True)(lambda n: moved(sglte(n), 3))
glyph("StatusSGLTECell", "two mobile networks at once, with the cell tower", styles=RO, offcentre=True)(lambda n: sglte(n, Part(poly(S(n, [(10.5, 1.5), (12.5, 3.5), (14.5, 1.5)], [(14.5, 1.5), (16.5, 3.5), (18.5, 1.5)])), name="arms", join=("mast", "a0", "a1")), bar_v(S(n, 12.5, 16.5), S(n, 3.5, 3.5), S(n, 6.5, 8.5), "mast", join=("arms",)), px(S(n, 10.5, 14.5), 1.5, name="a0", join=("arms",)), px(S(n, 14.5, 18.5), 1.5, name="a1", join=("arms",))))
glyph("StatusSGLTEDataVPN", "two mobile networks at once, through a VPN", styles=RO, offcentre=True)(lambda n: sglte(n) + small_shield(n))


def small_shield(n):
    x, y, m, h = S(n, (10, 1, 5, 5), (13, 1, 6, 7))
    c = x + m / 2
    return [Part(Path().M(x, y).H(x + m).V(y + h / 2).C(x + m, y + h * 0.78, c + m * 0.2, y + h * 0.92, c, y + h).C(c - m * 0.2, y + h * 0.92, x, y + h * 0.78, x, y + h / 2).Z().s(), role="solid", name="shield")]


# ---------------------------------------------------------------- batch: devices at the counter, on the head and in the ear
for _name, _base, _kind, _say in (("PhoneResumeAlert", "CellPhone", "bang", "go on from the phone: something needs you"), 
                                  ("FindMyPhone", "CellPhone", "search", "find the phone"), ("WebSearch", "Globe", "search", "search the web"), ("LeaveChat", "Comment", "right", "leave the chat"),
                                  ("DevUpdate", "Code", "down", "an update for developers"),
                                  ("NetworkSharing", "Network", "up", "share on the network")):
    glyph(_name, _say, styles=RFA, offcentre=True)(with_badge(_base, _kind))
@glyph("ResetDevice", "set the device back to new", styles=RFA)
def reset_device(n):
    c, q, k = S(n, ((8, 9), 3.5, 2), ((10, 11), 4.5, 3))
    return [frame_(n, "device")] + [setattr(p, "inner", True) or p for p in ring_arrow(*c, q, 3, True, k, run=S(n, 2.5, 2.5), hacc=True, acc=True)]



glyph("LockFeedback", "feedback that is locked", styles=RFA)(lambda n: [bubble(n, wide=False), sq(S(n, (4, 6, 11, 10), (6, 8, 13, 13)), "case", acc=True, r=0.5, join=("bow",)),
    Part(S(n, Path().M(5.5, 6.5).V(5.5).A(2, 9.5, 5.5).V(6.5), Path().M(7.5, 8.5).V(6.5).A(2, 11.5, 6.5).V(8.5)).s(), name="bow", inner=True, acc=True, join=("case",))])


@glyph("DynamicLock", "lock when the phone goes away", styles=RFA, offcentre=True)
def dynamic_lock(n):
    q = S(n, [(1.5, 4.5), (7.5, 10.5), (4.5, 13.5), (4.5, 1.5), (7.5, 4.5), (1.5, 10.5)], [(1.5, 5.5), (9.5, 13.5), (5.5, 17.5), (5.5, 1.5), (9.5, 5.5), (1.5, 13.5)])
    return [Part(poly(q), name="rune", join=("top", "foot")), px(*q[3], name="top", join=("rune",)), px(*q[2], name="foot", join=("rune",))] + padlock(n, *S(n, (9.5, 11.5, 14.5, 14.5, 1.5, 7.5), (11.5, 14.5, 18.5, 18.5, 2.5, 9.5)))


@glyph("MyNetwork", "my network", styles=RFA, offcentre=True)
def my_network(n):
    b = n - 1                                                  # one of the computers is a person: you
    x, y, w, s, q = S(n, (11.5, 10.5, 5, 2, 1.5), (14.5, 12.5, 7, 4, 3))
    u, v = x - w / 2, x + w / 2
    parts = [p for p in raw("Network", n) if p.name != "right"]
    parts[-1].d = S(n, Path().M(7.5, 6.5).V(7.5).M(3.5, 9.5).V(7.5).H(11.5), Path().M(9.5, 8.5).V(9.5).M(4.5, 11.5).V(9.5).H(14.5)).s()
    return parts + [Part(circle(x, y, 1.5), role="solid", acc=True, name="head"), Part(Path().M(u, b).V(b - s + q).A(q, u + q, b - s).H(v - q).A(q, v, b - s + q).V(b).Z().s(), role="solid", acc=True, name="body")]


def quarantine(n):
    mark = badge(n, "shield")
    mark[0].name = "guard"                                # the folder is cut square, so no bridge is left under the shield
    return cut_back(raw("Folder", n), mark)


glyph("QuarentinedItems", "items that are held in quarantine", styles=RFA, offcentre=True)(quarantine)
glyph("GoToMessage", "go to the message", styles=RFA, offcentre=True)(lambda n: cut_back(moved(raw("Mail", n), 0, -2), badge(n, "right")))
glyph("DocumentManagement", "manage documents", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Document", n), gear_badge(n)))
mirrored("QuarentinedItemsMirrored", "QuarentinedItems")
mirrored("LeaveChatMirrored", "LeaveChat")
mirrored("SubscriptionAddMirrored", "SubscriptionAdd")
mirrored("DateTimeMirrored", "DateTime")
mirrored("ActionCenterNotificationMirrored", "ActionCenterNotification")


def tick_in(n, x, y, big_=False):
    """A check mark inside a body, its lowest pixel at (x, y)."""
    k, m = S(n, *big_) if isinstance(big_, tuple) else (S(n, 2, 3), S(n, 4, 5)) if big_ else (1, S(n, 2, 3))
    return Part(poly([(x - k, y - k), (x, y), (x + m, y - m)]), name="tick", inner=True)


for _name, _base, _at, _big in (("TabletSelected", "Tablet", ((6.5, 9.5), (8.5, 11.5)), True), ("MobileSelected", "CellPhone", ((7.5, 8.5), (8.5, 10.5)), False), ("LaptopSelected", "DeviceLaptopNoPic", ((6.5, 8.5), (9.5, 10.5)), ((1, 3), (3, 4))), ("TVMonitorSelected", "DeviceMonitorNoPic", ((6.5, 7.5), (8.5, 9.5)), True)):
    glyph(_name, "the device that was chosen", styles=RF)(lambda n, b=_base, q=_at, g=_big: raw(b, n) + [tick_in(n, *S(n, *q), g)])


def wall_screen(n):
    b, y, legs = S(n, ((1.5, 1.5, 14.5, 9.5), 10, ((5.5, 3.5), (10.5, 12.5))), ((1.5, 1.5, 18.5, 12.5), 13, ((6.5, 3.5), (13.5, 16.5))))
    return [bx(b, "screen", join=("leg0", "leg1"))] + [Part(poly([(a, b[3]), (c, n - 1.5)]), name=f"leg{i}", join=("screen",)) for i, (a, c) in enumerate(legs)]


glyph("SurfaceHub", "a large touch screen for a room, on its stand", styles=RF)(lambda n: wall_screen(n) + [Part(poly(S(n, [(4.5, 6.5), (6.5, 4.5), (8.5, 6.5), (10.5, 4.5)], [(5.5, 8.5), (8.5, 5.5), (11.5, 8.5), (14.5, 5.5)])), name="ink", inner=True)])
glyph("SurfaceHubSelected", "the room's touch screen, chosen", styles=RF)(lambda n: wall_screen(n) + [tick_in(n, *S(n, (6.5, 7.5), (8.5, 9.5)), True)])
glyph("AddSurfaceHub", "add a large touch screen", styles=RFA, offcentre=True)(lambda n: cut_back(wall_screen(n), badge(n, "plus")))


@glyph("HMD", "a headset for mixed reality: goggles with their strap", styles=RF)
def hmd(n):
    d, s = S(n, (Path().M(3, 7.5).H(13).A(1.5, 14.5, 9).V(12).A(1.5, 13, 13.5).H(10.5).L(9.5, 11.5).H(6.5).L(5.5, 13.5).H(3).A(1.5, 1.5, 12).V(9).A(1.5, 3, 7.5).Z(), Path().M(3.5, 5.5).A(3, 6.5, 2.5).H(9.5).A(3, 12.5, 5.5)),
             (Path().M(3.5, 9.5).H(16.5).A(2, 18.5, 11.5).V(15.5).A(2, 16.5, 17.5).H(13.5).L(11.5, 14.5).H(8.5).L(6.5, 17.5).H(3.5).A(2, 1.5, 15.5).V(11.5).A(2, 3.5, 9.5).Z(), Path().M(4.5, 7.5).A(5, 9.5, 2.5).H(10.5).A(5, 15.5, 7.5)))
    return [Part(d.s(), name="goggles", fill=True, closed=True, join=("strap",)), Part(s.s(), name="strap", join=("goggles",))]


def visor(n):
    """A wide visor with room for the nose, and a low band that stands clear behind it."""
    band, glass = S(n, (Path().M(1.5, 5.5).A(2, 3.5, 3.5).H(12.5).A(2, 14.5, 5.5), Path().M(3, 7.5).H(13).A(1.5, 14.5, 9).V(11).A(2.5, 12, 13.5).H(10).A(2, 6, 13.5, sweep=0).H(4).A(2.5, 1.5, 11).V(9).A(1.5, 3, 7.5).Z()),
                    (Path().M(1.5, 7.5).A(3, 4.5, 4.5).H(15.5).A(3, 18.5, 7.5), Path().M(3.5, 9.5).H(16.5).A(2, 18.5, 11.5).V(14.5).A(3, 15.5, 17.5).H(12.5).A(2.5, 7.5, 17.5, sweep=0).H(4.5).A(3, 1.5, 14.5).V(11.5).A(2, 3.5, 9.5).Z()))
    return moved([Part(band.s(), name="band"), Part(glass.s(), name="glass", fill=True, closed=True)], 0, -S(n, 0, 1))



glyph("HoloLens", "a holographic headset: a visor on a band", styles=RF)(visor)
glyph("HoloLensSelected", "the holographic headset, chosen", styles=RO, offcentre=True)(lambda n: cut_back(solid(visor(n)), badge(n, "check")))


@glyph("Glasses2", "glasses", styles=RF)
def glasses2(n):
    r, xs, y, br, arms = S(n, (2.5, (4, 12), 10, (6.5, 9.5, 9.5), (((1.5, 9.5), (1.5, 5.5), (3.5, 3.5)), ((14.5, 9.5), (14.5, 5.5), (12.5, 3.5)))), (3.5, (5, 15), 12, (8.5, 11.5, 11.5), (((1.5, 11.5), (1.5, 6.5), (4.5, 3.5)), ((18.5, 11.5), (18.5, 6.5), (15.5, 3.5)))))
    return [Part(circle(x, y, r), name=f"lens{i}", fill=True, closed=True, join=("bridge", f"arm{i}")) for i, x in enumerate(xs)] + [bar_h(*br, "bridge", join=("lens0", "lens1"))] + [Part(poly(list(q)), name=f"arm{i}", join=(f"lens{i}",)) for i, q in enumerate(arms)]


def with_small(base, box_, foot=None):
    """A device with a smaller one in front of it, at the lower right."""
    def draw(n):
        x0, y0 = S(n, *box_)
        e = n - 1.5
        front = [Part(rrect(x0, y0, e, e, 0.5), name="front", fill=True, closed=True), Part(rrect((x0 + e) / 2 - 1, e - 3.5, (x0 + e) / 2 + 1, e - 1.5, 0) if (e - x0) % 2 else rrect((x0 + e) / 2 - 0.5, e - 2.5, (x0 + e) / 2 + 0.5, e - 1.5, 0), role="solid", name="key", inner=True)]
        return cut_back(raw(base, n), front[:1]) + front[1:]
    return draw


glyph("Devices2", "a computer and a phone", styles=RF, offcentre=True)(lambda n: moved(with_small("DeviceLaptopNoPic", ((9.5, 6.5), (13.5, 8.5)))(n), 0, -1))
glyph("Devices3", "a display and a tablet", styles=RF, offcentre=True)(lambda n: [p for p in with_small("DeviceMonitorNoPic", ((8.5, 6.5), (10.5, 8.5)))(n) if p.name not in ("foot", "neck")])
glyph("PhoneDesktop", "a phone beside a display", styles=RF, offcentre=True)(with_small("DeviceMonitorNoPic", ((9.5, 6.5), (13.5, 8.5))))


@glyph("Devices4", "a tablet and a watch", styles=RF, offcentre=True)
def devices4(n):
    a, w, s = S(n, ((1.5, 1.5, 9.5, 14.5), (11.5, 6.5, 14.5, 10.5), ((12, 3, 14, 5), (12, 12, 14, 14))), ((1.5, 1.5, 11.5, 18.5), (13.5, 7.5, 18.5, 12.5), ((14, 4, 18, 6), (14, 14, 18, 16))))
    return [bx(a, "tablet"), il(*S(n, (4.5, 6.5, 12.5), (5.5, 7.5, 15.5)), "key"), bx(w, "watch")] + [sq(q, f"strap{i}", inner=False) for i, q in enumerate(s)]


@glyph("GatewayRouter", "a router: a box with two aerials", styles=RF)
def gateway_router(n):
    b, xs, y, led = S(n, ((1.5, 8.5, 14.5, 13.5), (3.5, 12.5), 1.5, ((4, 10, 6, 12), (8, 10, 12, 12))), ((1.5, 11.5, 18.5, 17.5), (4.5, 15.5), 2.5, ((4, 13, 7, 16), (10, 13, 16, 16))))
    return [bx(b, "box", join=("a0", "a1"))] + [bar_v(x, y, b[1], f"a{i}", join=("box",)) for i, x in enumerate(xs)] + [sq(q, f"led{i}") for i, q in enumerate(led)]


@glyph("NetworkAdapter", "a network adapter: a card with its plug", styles=RF)
def network_adapter(n):
    b, pins, port, br = S(n, ((3.5, 3.5, 14.5, 10.5), ((6, 11, 8, 14), (10, 11, 12, 14)), (7, 5, 11, 9), (1.5, 1.5, 14.5)), ((4.5, 4.5, 18.5, 14.5), ((7, 15, 10, 18), (13, 15, 16, 18)), (9, 7, 14, 12), (1.5, 1.5, 18.5)))
    return [Part(poly([(br[0], br[1]), (b[0], br[1]), (b[0], br[2])]), name="bracket", join=("card",)), bx(b, "card", join=("bracket", "pin0", "pin1")), sq(port, "chip")] + [sq(q, f"pin{i}", inner=False, join=("card",)) for i, q in enumerate(pins)]


@glyph("NetworkPhysical", "a network of machines", styles=RF)
def network_physical(n):
    t, k, y, m = S(n, ((5.5, 1.5, 9.5, 5.5), ((1.5, 10.5, 5.5, 14.5), (9.5, 10.5, 13.5, 14.5)), 8.5, 7.5), ((7.5, 1.5, 12.5, 6.5), ((1.5, 13.5, 6.5, 18.5), (13.5, 13.5, 18.5, 18.5)), 10.5, 10.5))
    xs = [math.ceil((q[0] + q[2]) / 2) - 0.5 for q in k]
    m = math.ceil((t[0] + t[2]) / 2) - 0.5
    return [bx(t, "top", join=("tree",))] + [bx(q, f"m{i}", join=("tree",)) for i, q in enumerate(k)] + [Part(Path().M(m, t[3]).V(y).M(xs[0], k[0][1]).V(y).H(xs[1]).V(k[1][1]).s(), name="tree", join=("top", "m0", "m1"))]


@glyph("IOT", "connected things: a chip and what it reaches", styles=RFA)
def iot(n):
    a, b, d = S(n, (5.5, 9.5, ((7, 1, 8, 1),)), (6.5, 12.5, None))
    m = mid(n)
    ends = S(n, ((6, 1, 9, 3), (6, 12, 9, 14), (1, 6, 3, 9), (12, 6, 14, 9)), ((8, 1, 11, 4), (8, 15, 11, 18), (1, 8, 4, 11), (15, 8, 18, 11)))
    links = ((m, ends[0][3], a), (m, b, ends[1][1]))
    out = [bx((a, a, b, b), "chip", join=("v0", "v1", "x0", "x1"))]
    out += [bar_v(m, math.floor(p) + 0.5, q, f"v{i}", join=("chip", f"e{i}")) for i, (p, q) in enumerate(((ends[0][3] - 1, a), (b, ends[1][1] + 1)))]
    out += [bar_h(math.floor(p) + 0.5, q, m, f"x{i}", join=("chip", f"e{i + 2}")) for i, (p, q) in enumerate(((ends[2][2] - 1, a), (b, ends[3][0] + 1)))]
    return out + [sq(q, f"e{i}", inner=False, acc=True, r=0.5, join=(("v0", "v1", "x0", "x1")[i],)) for i, q in enumerate(ends)]


@glyph("StorageTape", "tape storage: a cassette", styles=RF)
def storage_tape(n):
    b, reels, q, foot, kf = S(n, ((1.5, 2.5, 14.5, 13.5), ((5, 7), (11, 7)), 1.5, [(3.5, 13.5), (5.5, 11.5), (10.5, 11.5), (12.5, 13.5)], [(4.5, 12.5), (5.5, 11.5), (10.5, 11.5), (11.5, 12.5)]),
                              ((1.5, 3.5, 18.5, 16.5), ((6, 9), (14, 9)), 2.5, [(4.5, 16.5), (6.5, 14.5), (13.5, 14.5), (15.5, 16.5)], [(5.5, 15.5), (6.5, 14.5), (13.5, 14.5), (14.5, 15.5)]))
    return [bx(b, "case", join=("foot",))] + [Part(circle(*c, q), name=f"reel{i}", inner=True, closed=True) for i, c in enumerate(reels)] + [Part(poly(foot), name="foot", inner=True, join=("case",), knock_d=poly(kf))]


glyph("StorageNetworkWireless", "storage on the wireless network", styles=RFA)(lambda n: [bx(S(n, (1.5, 9.5, 14.5, 14.5), (1.5, 12.5, 18.5, 18.5)), "drive"), sq(S(n, (10, 11, 12, 13), (13, 14, 16, 17)), "led"), il(*S(n, (4.5, 6.5, 12.5), (4.5, 8.5, 15.5)), "slot")] +
                                                                                       [Part(arc(n / 2, S(n, 8, 10), q, 225, 315), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (3, 6.5), (4, 8.5)))])


@glyph("Sensor", "a sensor that feels what comes near", styles=RA)
def sensor(n):
    c, rs = n / 2, S(n, (3.5, 6.5), (4.5, 8.5))
    return [Part(circle(c, c, 2), name="point", role="solid")] + [Part(arc(c, c, r, a, b), name=f"w{i}{k}", acc=True) for i, r in enumerate(rs) for k, (a, b) in enumerate(((294, 336), (24, 66), (114, 156), (204, 246)))][:4] + \
           [Part(arc(c, c, rs[1], a, b), name=f"f{k}", acc=True) for k, (a, b) in enumerate(((282, 348), (12, 78), (102, 168), (192, 258)))]


@glyph("WiredUSB", "a USB cable", styles=RF)
def wired_usb(n):
    plug, body_, m, pins = S(n, ((4.5, 1.5, 10.5, 5.5), (3.5, 5.5, 11.5, 10.5), 7.5, ((6, 3, 7, 4), (8, 3, 9, 4))), ((5.5, 1.5, 13.5, 6.5), (4.5, 6.5, 14.5, 13.5), 9.5, ((7, 3, 9, 5), (10, 3, 12, 5))))
    return [Part(poly([(plug[0], plug[3]), (plug[0], plug[1]), (plug[2], plug[1]), (plug[2], plug[3])]), name="plug", join=("body",)), bx(body_, "body", r=1, join=("plug", "cord")), bar_v(m, body_[3], n - 1.5, "cord", join=("body",))] + [sq(q, f"pin{i}", inner=False) for i, q in enumerate(pins)]



glyph("WirelessUSB", "USB without a cable", styles=RFA, offcentre=True)(lambda n: moved([p for p in raw("WiredUSB", n) if p.name != "cord"], -S(n, 2, 3), 2) + [Part(arc(*S(n, (8.5, 10), (9.5, 12)), q, *(S(n, (338, 22), (328, 32)) if i == 0 else (320, 40))), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (4, 6), (5, 9)))])



@glyph("ReceiptPrinter", "a printer for receipts", styles=RF)
def receipt_printer(n):
    b, pap, rows = S(n, ((1.5, 1.5, 14.5, 6.5), [(3.5, 4.5), (3.5, 14.5), (5.5, 12.5), (7.5, 14.5), (8.5, 14.5), (10.5, 12.5), (12.5, 14.5), (12.5, 4.5)], ((6.5, 9.5, 8.5), (6.5, 9.5, 10.5))),
                     ((1.5, 1.5, 18.5, 7.5), [(4.5, 5.5), (4.5, 18.5), (7.5, 15.5), (9.5, 17.5), (10.5, 17.5), (12.5, 15.5), (15.5, 18.5), (15.5, 5.5)], ((7.5, 12.5, 10.5), (7.5, 12.5, 12.5))))
    return [Part(poly([(b[0], b[3]), (b[0], b[1]), (b[2], b[1]), (b[2], b[3])], r={1: 0.5, 2: 0.5}), name="printer"), Part(poly(pap, closed=True), name="paper", fill=True, closed=True)] + [il(*q, f"row{i}") for i, q in enumerate(rows)]


@glyph("PrintfaxPrinterFile", "print to a file", styles=RFA, offcentre=True)
def print_to_file(n):
    return cut_back(raw("Print", n), pointer(*S(n, (12.5, 8.5, 12.5, 14.5), (15.5, 10.5, 15.5, 18.5)), S(n, 2, 3)))


@glyph("MagStripeReader", "a reader for the stripe of a card", styles=RFA)
def mag_stripe(n):
    card, stripe, base, slot = S(n, ((1.5, 1.5, 14.5, 8.5), (2, 4, 14, 6), (3.5, 8.5, 12.5, 14.5), (6.5, 11.5, 9.5)), ((1.5, 1.5, 18.5, 10.5), (2, 4, 18, 6), (4.5, 10.5, 15.5, 18.5), (7.5, 14.5, 12.5)))
    return [Part(poly([(card[0], card[3] - 2), (card[0], card[1]), (card[2], card[1]), (card[2], card[3] - 2)], r={1: 0.5, 2: 0.5}), name="card", acc=True, join=("stripe",)), sq(stripe, "stripe", inner=False, acc=True, join=("card",)), bx(base, "reader"), il(slot[0], slot[2], slot[1], "slot")]


@glyph("ChipCardCreditCardReader", "a reader for the chip of a card", styles=RFA)
def chip_reader(n):
    card, chip, base, keys = S(n, ((2.5, 1.5, 13.5, 7.5), (4, 3, 7, 5), (1.5, 7.5, 14.5, 14.5), ((4, 10, 6, 12), (7, 10, 9, 12), (10, 10, 12, 12))), ((3.5, 1.5, 16.5, 9.5), (5, 3, 9, 6), (1.5, 9.5, 18.5, 18.5), ((4, 13, 6, 15), (9, 13, 11, 15), (14, 13, 16, 15))))
    return [Part(poly([(card[0], card[3] - 2), (card[0], card[1]), (card[2], card[1]), (card[2], card[3] - 2)], r={1: 0.5, 2: 0.5}), name="card", acc=True), sq(chip, "chip", inner=False, acc=True), bx(base, "reader")] + [sq(q, f"key{i}") for i, q in enumerate(keys)]


@glyph("BarcodeScanner", "scan a bar code", styles=RA)
def barcode_scanner(n):
    xs, y = S(n, (((4, 5), (6, 8), (9, 10), (11, 12)), (4, 12)), (((5, 6), (7, 9), (11, 12), (13, 15)), (5, 15)))
    return [setattr(p, "acc", True) or p for p in corners(n, False)] + [sq((a, y[0], b, y[1]), f"bar{i}", inner=False) for i, (a, b) in enumerate(xs)]


@glyph("CashDrawer", "a cash drawer", styles=RF)
def cash_drawer(n):
    top, d, h = S(n, ([(3.5, 6.5), (3.5, 2.5), (12.5, 2.5), (12.5, 6.5)], (1.5, 8.5, 14.5, 13.5), (6.5, 9.5, 11.5)), ([(4.5, 8.5), (4.5, 3.5), (15.5, 3.5), (15.5, 8.5)], (1.5, 10.5, 18.5, 16.5), (7.5, 12.5, 13.5)))
    return [Part(poly(top, r={1: 0.5, 2: 0.5}), name="case"), Part(S(n, rrect(7, 4, 9, 6, 0.5), rrect(9, 6, 11, 8, 0.5)), role="solid", name="coin"), bx(d, "drawer"), il(*h, "handle")]


@glyph("PINPad", "a pad to type a PIN", styles=RF)
def pin_pad(n):
    b, s, xs, ys = S(n, ((2.5, 1.5, 13.5, 14.5), (4, 3, 12, 5), (4, 7, 10), (7, 11)), ((3.5, 1.5, 16.5, 18.5), (6, 4, 14, 7), (6, 9, 12), (9, 13)))
    return [bx(b, "pad"), sq(s, "screen")] + [sq((x, y, x + 2, y + 2), f"key{j}{i}") for j, y in enumerate(ys) for i, x in enumerate(xs)]


@glyph("LineDisplay", "the display that faces the customer", styles=RF)
def line_display(n):
    b, m, t = S(n, ((1.5, 1.5, 14.5, 7.5), 8, (4.5, 11.5, 4.5)), ((1.5, 1.5, 18.5, 9.5), 10, (4.5, 15.5, 5.5)))
    return [bx(b, "display", join=("pole",)), il(*t, "text"), sq((m - 1, b[3] + 0.5, m + 1, n - 2), "pole", inner=False, join=("display", "foot")), bar_h(m - S(n, 3.5, 4.5), m + S(n, 3.5, 4.5), n - 1.5, "foot", join=("pole",))]


@glyph("GenericScan", "scan", styles=RA)
def generic_scan(n):
    return corners(n, False) + [bar_h(1.5, n - 1.5, mid(n), "line", acc=True)]


@glyph("Kiosk", "a stand with a screen for visitors", styles=RF)
def kiosk(n):
    p, b, k = S(n, ((3.5, 1.5, 12.5, 9.5), (6, 10, 10, 14), (3.5, 12.5)), ((4.5, 1.5, 15.5, 12.5), (8, 13, 12, 18), (4.5, 15.5)))
    return [bx(p, "screen", join=("post",)), sq(b, "post", inner=False, join=("screen", "foot")), bar_h(*k, n - 1.5, "foot", join=("post",)), il(*S(n, (6.5, 9.5, 4.5), (7.5, 12.5, 5.5)), "l0"), il(*S(n, (6.5, 9.5, 6.5), (7.5, 12.5, 8.5)), "l1")]


@glyph("BodyCam", "a camera that is worn", styles=RF)
def body_cam(n):
    b, c, r, clip, led = S(n, ((3.5, 3.5, 12.5, 14.5), (8, 10), 2.5, (6, 1, 10, 3), (5, 5, 7, 6)), ((3.5, 3.5, 16.5, 18.5), (10, 12), 3.5, (7, 1, 13, 3), (6, 6, 8, 7)))
    return [bx(b, "case", join=("clip",)), Part(circle(*c, r), name="lens", inner=True, closed=True), sq(clip, "clip", inner=False, join=("case",)), sq(led, "led")]


def ear_piece(n):
    """An earphone from the side: its nozzle, its round head and its narrow stem."""
    return Part(S(n, Path().M(5.5, 3.5).A(2, 7.5, 1.5).H(9.5).A(2, 11.5, 3.5).V(13.5).A(1, 10.5, 14.5).H(9.5).A(1, 8.5, 13.5).V(8.5).H(7.5).A(2, 5.5, 6.5).H(3.5).A(1, 2.5, 5.5).V(4.5).A(1, 3.5, 3.5).Z(),
                  Path().M(6.5, 4.5).A(3, 9.5, 1.5).H(12.5).A(3, 15.5, 4.5).V(17.5).A(1, 14.5, 18.5).H(12.5).A(1, 11.5, 17.5).V(10.5).H(9.5).A(3, 6.5, 7.5).H(3.5).A(1, 2.5, 6.5).V(5.5).A(1, 3.5, 4.5).Z()).s(), name="bud", fill=True, closed=True)


glyph("Earbudsingle", "one earphone", styles=RF, offcentre=True)(lambda n: [ear_piece(n)])


@glyph("Earbud", "a pair of earphones", styles=RF)
def earbuds(n):
    a = S(n, Path().M(1.5, 6.5).V(4.5).A(2.5, 6.5, 4.5).V(13.5).A(1, 5.5, 14.5).H(4.5).A(1, 3.5, 13.5).V(7.5).H(2.5).A(1, 1.5, 6.5).Z(), Path().M(1.5, 8.5).V(5.5).A(3.5, 8.5, 5.5).V(17.5).A(1, 7.5, 18.5).H(6.5).A(1, 5.5, 17.5).V(9.5).H(2.5).A(1, 1.5, 8.5).Z())
    b = S(n, Path().M(14.5, 6.5).V(4.5).A(2.5, 9.5, 4.5, sweep=0).V(13.5).A(1, 10.5, 14.5, sweep=0).H(11.5).A(1, 12.5, 13.5, sweep=0).V(7.5).H(13.5).A(1, 14.5, 6.5, sweep=0).Z(), Path().M(18.5, 8.5).V(5.5).A(3.5, 11.5, 5.5, sweep=0).V(17.5).A(1, 12.5, 18.5, sweep=0).H(13.5).A(1, 14.5, 17.5, sweep=0).V(9.5).H(17.5).A(1, 18.5, 8.5, sweep=0).Z())
    return [Part(a.s(), name="left", fill=True, closed=True), Part(b.s(), name="right", fill=True, closed=True)]


@glyph("Ear", "an ear", styles=RF)
def ear(n):
    d, i = S(n, (Path().M(3.5, 6).A(4.5, 12.5, 6).C(12.5, 9, 9.5, 9, 9.5, 12).A(2.5, 5, 13.5), Path().M(6.5, 6.5).A(1.5, 9.5, 6.5).C(9.5, 8.5, 7, 8.5, 7, 10.5)), (Path().M(3.5, 7.5).A(6, 15.5, 7.5).C(15.5, 11.5, 11.5, 11.5, 11.5, 15).A(3.5, 5, 17), Path().M(6.5, 7.5).A(3, 12.5, 7.5).C(12.5, 10.5, 8.5, 10, 8.5, 13.5)))
    whole = S(n, Path().M(3.5, 6).A(4.5, 12.5, 6).C(12.5, 9, 9.5, 9, 9.5, 12).A(2.5, 5, 13.5).C(4, 12.5, 3.5, 9, 3.5, 6).Z(), Path().M(3.5, 7.5).A(6, 15.5, 7.5).C(15.5, 11.5, 11.5, 11.5, 11.5, 15).A(3.5, 5, 17).C(4, 15.5, 3.5, 11, 3.5, 7.5).Z())
    return [Part(d.s(), name="shell", only="outline"), Part(whole.s(), name="whole", fill=True, closed=True, only="filled"), Part(i.s(), name="canal", inner=True)]


@glyph("HearingAid", "a hearing aid", styles=RF, offcentre=True)
def hearing_aid(n):
    d, t, tip = S(n, (Path().M(8.5, 1.5).H(10).A(4.5, 14.5, 6).V(11.5).A(3, 8.5, 11.5).Z(), Path().M(8.5, 2.5).H(7).A(3.5, 3.5, 6).V(10.5), (2, 10, 5, 14)), (Path().M(10.5, 1.5).H(12.5).A(6, 18.5, 7.5).V(14.5).A(4, 10.5, 14.5).Z(), Path().M(10.5, 3.5).H(8.5).A(4, 4.5, 7.5).V(12.5), (3, 12, 6, 17)))
    return [Part(d.s(), name="case", fill=True, closed=True, join=("tube",)), Part(t.s(), name="tube", join=("case", "tip")), sq(tip, "tip", inner=False, r=1, join=("tube",)), sq(S(n, (10, 8, 13, 11), (13, 11, 16, 14)), "switch")]


@glyph("Wheel", "a wheel", styles=RF)
def wheel(n):
    """Tyre, hub and four spokes at 45 degrees, through pixel centres. Filled keeps them and opens what lies between."""
    c, q, hub, a, b, rim = S(n, (8, 6.5, 2.5, 5.5, 3.5, 5), (10, 8.5, 2.5, 7.5, 4.5, 7))
    ends = [((c - (c - a) * s, c - (c - a) * t), (c - (c - b) * s, c - (c - b) * t)) for s in (1, -1) for t in (1, -1)]
    at = lambda ang, d: (c + d * math.cos(math.radians(ang)), c + d * math.sin(math.radians(ang)))
    holes = []
    for k in range(4):
        w, v = (math.degrees(math.asin(1.0 / d)) for d in (rim, hub + 0.5))
        lo, hi = 90 * k - 45, 90 * k + 45
        holes.append(Part(Path().M(*at(lo + v, hub + 0.5)).L(*at(lo + w, rim)).A(rim, *at(hi - w, rim)).L(*at(hi - v, hub + 0.5)).A(hub + 0.5, *at(lo + v, hub + 0.5), sweep=0).Z().s(), role="solid", name=f"hole{k}", hole=True, only="filled"))
    return [Part(circle(c, c, q), name="tyre", fill=True, closed=True, join=tuple(f"spoke{i}" for i in range(4)))] + holes + \
           [Part(circle(c, c, hub), name="hub", closed=True, only="outline", join=tuple(f"spoke{i}" for i in range(4)))] + [Part(poly(e), name=f"spoke{i}", only="outline", join=("tyre", "hub")) for i, e in enumerate(ends)]


@glyph("XboxOneConsole", "a game console: a flat box with a slot for discs", styles=RF)
def flat_console(n):
    b, slot, led, feet, y = S(n, ((1.5, 5.5, 14.5, 10.5), (4.5, 8.5, 7.5), (11, 7, 13, 9), (3.5, 12.5), 12.5), ((1.5, 6.5, 18.5, 13.5), (4.5, 11.5, 9.5), (14, 9, 16, 11), (4.5, 15.5), 15.5))
    return moved([bx(b, "box")] + [Part(poly([(slot[0], slot[2]), (slot[1], slot[2])]), name="slot", inner=True, knock_d=rrect(slot[0] - 0.5, led[1], slot[1] + 0.5, led[3], 1), knock_solid=True), sq(led, "power")] + [bar_h(1.5, n - 1.5, y, "shelf")], 0, -1)


@glyph("Remote", "a remote control", styles=RF)
def remote(n):
    b, c, ys = S(n, ((4.5, 1.5, 11.5, 14.5), ((8, 5), 2.0), ((7, 8, 9, 10), (7, 11, 9, 13))), ((5.5, 1.5, 14.5, 18.5), ((10, 6), 2.0), ((8, 10, 9, 12), (8, 14, 9, 16))))
    x = S(n, (7, 9), (9, 11))
    return [bx(b, "case", r=0.5), Part(circle(c[0][0], c[0][1], c[1]), role="solid", name="wheel", inner=True)] + [sq((x[0], q[1], x[1], q[3]), f"key{i}") for i, q in enumerate(ys)]


@glyph("Movies", "films: a strip of film", styles=RF)
def movies(n):
    b, xs, ys, k = S(n, ((1.5, 2.5, 14.5, 13.5), (4.5, 11.5), (5.5, 10.5), 8), ((1.5, 3.5, 18.5, 16.5), (5.5, 14.5), (7.5, 12.5), 10))
    return [bx(b, "film", join=("v0", "v1", "x0", "x1", "x2", "x3"))] + [Part(Path().M(x, b[1]).V(b[3]).s(), name=f"v{i}", inner=True, join=("film", "x0", "x1", "x2", "x3"), knock_d=Path().M(x, b[1] + 1).V(b[3] - 1).s()) for i, x in enumerate(xs)] + \
           [Part(Path().M(p, y).H(q).s(), name=f"x{j * 2 + i}", inner=True, join=("film", f"v{i}"), knock_d=Path().M(min(p, q) + (1 if i == 0 else 0.4), y).H(max(p, q) - (1 if i else 0.4)).s()) for j, y in enumerate(ys) for i, (p, q) in enumerate(((b[0], xs[0]), (xs[1], b[2])))]


glyph("TapAndSend", "hold two devices together to send", styles=RFA)(lambda n: [bx(q, f"phone{i}") for i, q in enumerate(S(n, ((1.5, 1.5, 6.5, 14.5), (11.5, 1.5, 14.5, 14.5)), ((1.5, 1.5, 7.5, 18.5), (14.5, 1.5, 18.5, 18.5))))] + [Part(arc(S(n, 4, 5), mid(n), S(n, 5.5, 6.5), 330, 30), name="wave", acc=True)])
glyph("NFCBadge", "touch to connect (a mark on another symbol)", small=True, styles=RO)(lambda n: [Part(arc(S(n, 2.5, 2.5), n / 2, q, 318, 42), name=f"wave{i}") for i, q in enumerate(S(n, (3.5, 6.5, 9.5), (4.5, 8.5, 12.5)))])
glyph("SpeakerShare", "share the sound of the computer", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Volume1", n), badge(n, "up") if n == 16 else pointer(16.5, 18.5, 16.5, 12.5, 2), scrap=1.0))
glyph("MicrophoneListening", "the microphone listens", styles=RFA)(lambda n: raw("Microphone", n) + [Part(arc(n / 2 - 0.5, S(n, 6.5, 7.5), S(n, 6, 8), *q), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, ((317, 350), (190, 223)), ((315, 3), (177, 225))))])


# ---------------------------------------------------------------- batch: windows, tiles, presenting and updates
def window(n):
    return [frame_(n, "window", join=("title",)), rule(1.5, n - 1.5, S(n, 4.5, 5.5), "title", "window")]


def corner_window(n):
    return bx(S(n, (1.5, 7.5, 8.5, 14.5), (1.5, 9.5, 10.5, 18.5)), "window")


glyph("MiniExpand", "make the small window large", styles=RFA)(lambda n: [corner_window(n)] + pointer(*S(n, (10.5, 5.5, 14.5, 1.5), (12.5, 7.5, 18.5, 1.5)), S(n, 3, 4)))
glyph("ReturnToWindow", "go back to the window", styles=RFA)(lambda n: [corner_window(n)] + pointer(*S(n, (14.5, 1.5, 10.5, 5.5), (18.5, 1.5, 12.5, 7.5)), S(n, 3, 4)))
glyph("ArrowExpand", "larger: two arrows that part", styles=RO)(lambda n: pointer(*S(n, (9.5, 6.5, 14.5, 1.5), (11.5, 8.5, 18.5, 1.5)), S(n, 4, 5)) + pointer(*S(n, (6.5, 9.5, 1.5, 14.5), (8.5, 11.5, 1.5, 18.5)), S(n, 4, 5), 1))
mirrored("MiniExpand2Mirrored", "MiniExpand")
mirrored("MiniContract2Mirrored", "ReturnToWindow")
glyph("ExpandTile", "make the tile larger", styles=RA)(lambda n: [frame_(n, "tile", fill=False)] + pointer(*S(n, (4.5, 11.5, 11.5, 4.5), (5.5, 14.5, 14.5, 5.5)), S(n, 4, 5)))
mirrored("ExpandTileMirrored", "ExpandTile")
TILES = lambda n: S(n, ((1.5, 1.5, 6.5, 6.5), (9.5, 1.5, 14.5, 6.5), (1.5, 9.5, 6.5, 14.5)), ((1.5, 1.5, 8.5, 8.5), (11.5, 1.5, 18.5, 8.5), (1.5, 11.5, 8.5, 18.5)))
glyph("SetTile", "put a tile in its place", styles=RFA)(lambda n: [bx(q, f"tile{i}") for i, q in enumerate(TILES(n))] + [bar_h(*S(n, (9.5, 13.5, 11.5), (11.5, 17.5, 14.5)), "h", acc=True, join=("v",)), bar_v(*S(n, (11.5, 9.5, 13.5), (14.5, 11.5, 17.5)), "v", acc=True, join=("h",))])


def widgets(n, *last):
    t = TILES(n)
    q = t[1]
    return [bx(t[0], "w0"), Part(circle((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, (q[2] - q[0]) / 2), name="w1", fill=True, closed=True), bx(t[2], "w2")] + list(last)


glyph("Widget", "widgets: small programs on a board", styles=RF)(lambda n: widgets(n, bx(S(n, (9.5, 9.5, 14.5, 14.5), (11.5, 11.5, 18.5, 18.5)), "w3")))
glyph("WidgetAdd", "add a widget", styles=RFA)(lambda n: widgets(n, *[bar_h(*S(n, (9.5, 13.5, 11.5), (11.5, 17.5, 14.5)), "h", acc=True, join=("v",)), bar_v(*S(n, (11.5, 9.5, 13.5), (14.5, 11.5, 17.5)), "v", acc=True, join=("h",))]))
glyph("WidgetGear", "the settings of the widgets", styles=RFA, offcentre=True)(lambda n: widgets(n) + gear_badge(n))
glyph("SidePanelOpen", "open the panel at the side", styles=RFA)(lambda n: [frame_(n, "window"), sq(S(n, (10, 3, 13, 13), (13, 3, 17, 17)), "panel", acc=True), Part(poly(S(n, [(7.5, 5.5), (5.5, 7.5), (7.5, 9.5)], [(9.5, 6.5), (6.5, 9.5), (9.5, 12.5)])), name="way", inner=True)])
def fit_page(n):
    x, y0, y1, k = S(n, (7.5, 4.5, 11.5, 2), (9.5, 4.5, 15.5, 3))
    return [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "page"), bar_v(x, y0, y1, "shaft", inner=True, acc=True, join=("head0", "head1"))] + \
           [Part(poly([(x - k, y + s * k), (x, y), (x + k, y + s * k)]), name=f"head{i}", inner=True, acc=True, join=("shaft",)) for i, (y, s) in enumerate(((y0, 1), (y1, -1)))]


glyph("FitPage", "show the whole page", styles=RFA)(fit_page)
glyph("TaskViewExpanded", "every open window, and those of before", styles=RFA)(lambda n: [bx(S(n, (1.5, 1.5, 14.5, 8.5), (1.5, 1.5, 18.5, 11.5)), "now")] + [sq(q, f"then{i}", inner=False, acc=True) for i, q in enumerate(S(n, ((1, 11, 5, 15), (6, 11, 10, 15), (11, 11, 15, 15)), ((1, 14, 6, 19), (7.0, 14, 13, 19), (14, 14, 19, 19))))])
glyph("Taskview2", "every open window, side by side", styles=RF)(lambda n: [bx(q, f"w{i}") for i, q in enumerate(S(n, ((1.5, 3.5, 9.5, 12.5),), ((1.5, 4.5, 12.5, 15.5),)))] + [Part(poly(q, r=0.5), name=f"behind{i}") for i, q in enumerate(S(n, ([(11.5, 4.5), (12.5, 4.5), (12.5, 11.5), (11.5, 11.5)], [(14.5, 5.5), (14.5, 10.5)]), ([(14.5, 5.5), (16.5, 5.5), (16.5, 14.5), (14.5, 14.5)], [(18.5, 7.5), (18.5, 12.5)])))])
glyph("TaskViewSettings", "the settings of the task view", styles=RFA, offcentre=True)(lambda n: cut_back([Part(poly(S(n, [(4.5, 1.5), (14.5, 1.5), (14.5, 6.5)], [(5.5, 1.5), (18.5, 1.5), (18.5, 7.5)]), r={1: 0.5}), name="back"), bx(S(n, (1.5, 4.5, 11.5, 14.5), (1.5, 5.5, 14.5, 18.5)), "front")], gear_badge(n)))
glyph("MaximizeForeground", "make the window large (the coloured part)", small=True, styles=RO)(lambda n: raw("ChromeMaximize", n))
glyph("MinimizeForeground", "put the window away (the coloured part)", small=True, styles=RO)(lambda n: raw("ChromeMinimize", n))
glyph("CloseForeground", "close the window (the coloured part)", small=True, styles=RO)(lambda n: raw("ChromeClose", n))
glyph("ButtonMenu", "the menu button of a game controller", styles=RF)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="button", fill=True, closed=True)] + [il(*q, f"line{i}") for i, q in enumerate(S(n, ((5.5, 10.5, 5.5), (5.5, 10.5, 7.5), (5.5, 10.5, 9.5)), ((6.5, 13.5, 6.5), (6.5, 13.5, 9.5), (6.5, 13.5, 12.5))))])
glyph("ButtonView2", "the view button of a game controller", styles=RF)(lambda n: [Part(circle(n / 2, n / 2, n / 2 - 1.5), name="button", fill=True, closed=True), Part(poly(S(n, [(4.5, 8.5), (4.5, 5.5), (8.5, 5.5)], [(5.5, 10.5), (5.5, 6.5), (10.5, 6.5)])), name="back", inner=True), sq(S(n, (6, 7, 11, 11), (8, 9, 14, 14)), "front", r=1)])
glyph("BackgroundToggle", "a switch, only its ground", styles=RO, small=True)(lambda n: [Part(rrect(*S(n, (1, 4, 15, 12, 4), (1, 5, 19, 15, 5))), role="solid", name="ground")])
glyph("GridviewGroup", "a grid in groups", styles=RF, offcentre=True)(lambda n: [bar_h(1.5, S(n, 7.5, 9.5), y, f"head{i}") for i, y in enumerate(S(n, (1.5, 9.5), (1.5, 12.5)))] + [bx((x + 0.5, y + 0.5, x + w - 0.5, y + 3.5), f"t{i}{j}", r=0) for i, y in enumerate(S(n, (3, 11), (4, 15))) for j, (x, w) in enumerate(S(n, ((1, 4), (6, 4), (11, 4)), ((1, 4), (8, 4), (15, 4))))])
glyph("GridViewSmall", "a grid of small tiles", styles=RO)(lambda n: [sq((x, y, x + S(n, 2, 3), y + S(n, 2, 3)), f"t{i}{j}", inner=False) for i, y in enumerate(S(n, (1, 5, 9, 13), (1, 6, 11, 16))) for j, x in enumerate(S(n, (1, 5, 9, 13), (1, 6, 11, 16)))])
glyph("ViewDashboard", "a dashboard", styles=RF)(lambda n: [bx(q, f"p{i}") for i, q in enumerate(S(n, ((1.5, 1.5, 6.5, 8.5), (9.5, 1.5, 14.5, 4.5), (1.5, 11.5, 6.5, 14.5), (9.5, 7.5, 14.5, 14.5)), ((1.5, 1.5, 8.5, 10.5), (11.5, 1.5, 18.5, 6.5), (1.5, 13.5, 8.5, 18.5), (11.5, 9.5, 18.5, 18.5))))])


@glyph("InteractiveDashboard", "a dashboard that answers to the pointer", styles=RFA, offcentre=True)
def interactive_dashboard(n):
    arrow = Part(poly(S(n, [(8, 7), (15, 10), (12, 11.5), (10.5, 15)], [(10, 9), (19, 13), (15, 14.5), (13.5, 19)]), closed=True), role="solid", name="arrow", acc=True)
    return [bx(q, f"p{i}") for i, q in enumerate(S(n, ((1.5, 1.5, 5.5, 8.5), (8.5, 1.5, 14.5, 4.5), (1.5, 11.5, 5.5, 14.5)), ((1.5, 1.5, 7.5, 10.5), (10.5, 1.5, 18.5, 5.5), (1.5, 13.5, 7.5, 18.5))))] + [arrow]


glyph("GroupList", "a list in groups", styles=RO)(lambda n: [bar_h(a, b, y, f"row{i}") for i, (a, b, y) in enumerate(S(n, ((1.5, 9.5, 1.5), (4.5, 14.5, 4.5), (1.5, 9.5, 8.5), (4.5, 14.5, 11.5), (4.5, 14.5, 14.5)), ((1.5, 11.5, 1.5), (5.5, 18.5, 4.5), (5.5, 18.5, 7.5), (1.5, 11.5, 12.5), (5.5, 18.5, 15.5), (5.5, 18.5, 18.5))))])
glyph("PageList", "a list of pages", styles=RF)(lambda n: [bx(q, f"page{i}") for i, q in enumerate(S(n, ((1.5, 1.5, 5.5, 6.5), (1.5, 9.5, 5.5, 14.5)), ((1.5, 1.5, 7.5, 8.5), (1.5, 11.5, 7.5, 18.5))))] + [bar_h(*q, f"row{i}") for i, q in enumerate(S(n, ((8.5, 14.5, 2.5), (8.5, 11.5, 5.5), (8.5, 14.5, 10.5), (8.5, 11.5, 13.5)), ((10.5, 18.5, 3.5), (10.5, 14.5, 6.5), (10.5, 18.5, 13.5), (10.5, 14.5, 16.5))))])
glyph("FullView", "show it over the whole screen", styles=RF)(lambda n: [bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "screen")] + [Part(poly([(a + t * S(n, 2, 3), y0), (a, y0), (a, y1), (a + t * S(n, 2, 3), y1)]), name=f"mark{i}", inner=True) for i, (a, y0, y1, t) in enumerate(S(n, ((4.5, 5.5, 10.5, 1), (11.5, 5.5, 10.5, -1)), ((4.5, 6.5, 13.5, 1), (15.5, 6.5, 13.5, -1))))])


@glyph("Orientation", "turn the page upright or on its side", styles=RF)
def orientation(n):
    a, b = S(n, ((1.5, 1.5, 8.5, 11.5), [(10.5, 7.5), (14.5, 7.5), (14.5, 14.5), (4.5, 14.5), (4.5, 13.5)]), ((1.5, 1.5, 10.5, 14.5), [(12.5, 9.5), (18.5, 9.5), (18.5, 18.5), (5.5, 18.5), (5.5, 16.5)]))
    return [bx(a, "upright"), Part(poly(b, r={1: 0.5, 2: 0.5, 3: 0.5}), name="side")]


def sheets(n, count, upright):
    """One blank sheet, or two side by side: turned by a quarter, the upright drawing is the wide one."""
    boxes = {1: S(n, [(3.5, 1.5, 12.5, 14.5)], [(4.5, 1.5, 15.5, 18.5)]),
             2: S(n, [(1.5, 3.5, 6.5, 12.5), (9.5, 3.5, 14.5, 12.5)], [(1.5, 4.5, 8.5, 15.5), (11.5, 4.5, 18.5, 15.5)])}[count]
    return [Part(rrect(*(b if upright else (b[1], b[0], b[3], b[2])), 0.5), name=f"sheet{i}", fill=True, closed=True) for i, b in enumerate(boxes)]


for _count, _what in ((1, "one page"), (2, "two pages")):
    for _way, _how in (("Portrait", "upright"), ("Landscape", "on the side")):
        glyph(("", "Single", "Double")[_count] + _way, f"{_what}, {_how}", styles=("regular",))(lambda n, count=_count, upright=_way == "Portrait": sheets(n, count, upright))


@glyph("LandscapeOrientation", "a page on its side", styles=RF)
def landscape_orientation(n):
    p, f, ls = S(n, ([(1.5, 3.5), (10.5, 3.5), (14.5, 7.5), (14.5, 12.5), (1.5, 12.5)], [(10.5, 3.5), (10.5, 7.5), (14.5, 7.5)], ((3.5, 7.5, 7.5), (3.5, 11.5, 9.5 + 0.0))), ([(1.5, 3.5), (13.5, 3.5), (18.5, 8.5), (18.5, 16.5), (1.5, 16.5)], [(13.5, 3.5), (13.5, 8.5), (18.5, 8.5)], ((4.5, 10.5, 9.5), (4.5, 15.5, 12.5))))
    return [Part(poly(p, closed=True, r={0: 0.5, 3: 0.5, 4: 0.5}), name="page", fill=True, closed=True, join=("fold",)), Part(poly(f), name="fold", inner=True, join=("page",))] + [il(*q, f"text{i}") for i, q in enumerate(ls)]


mirrored("LandscapeOrientationMirrored", "LandscapeOrientation")


def apart(n, out, one=False):
    """Arrows that part from a line, or meet at it."""
    m, k = mid(n), S(n, 2, 3)
    e = n - 1.5 - (0 if out else 0)
    up = (m, m - 2, m, 1.5) if out else (m, 1.5, m, m - 2)
    dn = (m, m + 2, m, 2 * m - 1.5) if out else (m, 2 * m - 1.5, m, m + 2)
    return [bar_h(1.5, n - 1.5, m, "line")] + [setattr(p, "acc", True) or p for i, q in enumerate((dn,) if one else (up, dn)) for p in pointer(*q, k, i)]


glyph("ExploreContent", "show more, above and below", styles=RA, offcentre=True)(lambda n: apart(n, True))
glyph("CollapseContent", "show less, above and below", styles=RA, offcentre=True)(lambda n: apart(n, False))
glyph("ExploreContentSingle", "show more below", styles=RA)(lambda n: moved(apart(n, True, True), 0, -S(n, 3, 4)))
glyph("CollapseContentSingle", "show less below", styles=RA)(lambda n: moved(apart(n, False, True), 0, -S(n, 3, 4)))
glyph("ShowResults", "show the results", styles=RA)(lambda n: [bar_h(*q, f"row{i}") for i, q in enumerate(S(n, ((1.5, 14.5, 2.5), (1.5, 6.5, 6.5), (1.5, 6.5, 9.5), (1.5, 14.5, 13.5)), ((1.5, 18.5, 2.5), (1.5, 8.5, 7.5), (1.5, 8.5, 12.5), (1.5, 18.5, 17.5))))] + pointer(*S(n, (9.5, 8.0 - 0.5, 14.5, 7.5), (11.5, 9.5, 18.5, 9.5)), S(n, 2, 3)))
mirrored("ShowResultsMirrored", "ShowResults")


def bcc(n, plus):
    """The line of a message that names who gets it, and below it the hidden one, dashed. Its mark stands beside its middle."""
    b, ys, dashes, m = S(n, ((1.5, 1.5, 14.5, 5.5), (8.5, 14.5), ((1.5, 2.5), (4.5, 7.5)), (10.5, 14.5, 11.5)), ((1.5, 1.5, 18.5, 6.5), (10.5, 18.5), ((1.5, 3.5), (6.5, 9.5)), (12.5, 18.5, 14.5)))
    hidden = [bar_h(*x, y, f"dash{i}{j}") for i, y in enumerate(ys) for j, x in enumerate(dashes)] + [bar_v(1.5, S(n, 10.5, 12.5), S(n, 12.5, 16.5), "side")]
    mark = [bar_h(*m, "minus", acc=True, join=("stem",))] + ([bar_v((m[0] + m[1]) / 2, m[2] - (m[1] - m[0]) / 2, m[2] + (m[1] - m[0]) / 2, "stem", acc=True, join=("minus",))] if plus else [])
    return [bx(b, "to"), il(*S(n, (3.5, 8.5, 3.5), (4.5, 10.5, 4.5)), "name")] + hidden + mark


glyph("ShowBcc", "show the line for blind copies", styles=RFA, offcentre=True)(lambda n: bcc(n, True))
glyph("HideBcc", "hide the line for blind copies", styles=RFA, offcentre=True)(lambda n: bcc(n, False))
glyph("GenericApp", "a program", styles=RF)(lambda n: window(n) + [sq(S(n, (6, 7, 10, 11), (7, 9, 13, 15)), "app")])
glyph("Apps", "programs, in a window", styles=RF)(lambda n: window(n) + [sq((x, y, x + S(n, 2, 3), y + S(n, 2, 3)), f"app{i}{j}") for i, y in enumerate(S(n, (7, 10), (8, 13))) for j, x in enumerate(S(n, (5, 9), (6, 11)))])
glyph("AppIconDefault", "a program without a symbol of its own", styles=RF)(lambda n: [frame_(n, "tile", r=1), Part(poly(S(n, [(8, 4), (12, 8), (8, 12), (4, 8)], [(10, 5), (15, 10), (10, 15), (5, 10)]), closed=True), role="solid", inner=True, name="mark")])
def web_globe(n):
    """A small globe in the corner: a ring, its equator and two curved meridians."""
    m = S(n, 8, 10)
    a, b = n - 1 - m, n - 1
    c, q, y = (a + b) / 2, m / 2 - 0.5, S(n, 10.5, 13.5)
    side = lambda s: Path().M(c, a + 0.5).A(m, c, b - 0.5, sweep=s).s()
    names = ("globe", "equator", "west", "east")
    return [Part(circle(c, c, q), name="globe", closed=True, acc=True, join=names)] + [Part(d, name=k, acc=True, join=names) for k, d in zip(names[1:], (poly([(a + 0.5, y), (b - 0.5, y)]), side(0), side(1)))]


glyph("Website", "a web site: a window and a globe", styles=RFA, offcentre=True)(lambda n: cut_back(window(n), [with_acc(p) for p in globe_badge(n)]))


def tab_set(n):
    y, x, d = S(n, (5.5, 7.5, 3), (6.5, 9.5, 4))
    return [Part(poly([(1.5, 1.5), (x, 1.5), (x, y), (n - 1.5, y), (n - 1.5, n - 1.5), (1.5, n - 1.5)], closed=True, r={0: 0.5, 1: 0.5, 3: 0.5, 4: 0.5, 5: 0.5}), name="set", fill=True, closed=True, join=("tab",)), Part(poly([(x + 2, 1.5), (n - 1.5, 1.5), (n - 1.5, y - 2)], r={1: 0.5}), name="tab")]


glyph("Set", "a window with tabs", styles=RO)(tab_set)
glyph("SetSolid", "a window with tabs, solid", styles=RO)(lambda n: solid(tab_set(n)))
glyph("SwitchApps", "go to another program", styles=RFA)(lambda n: [bx(q, f"app{i}") for i, q in enumerate(S(n, ((1.5, 1.5, 6.5, 6.5), (9.5, 9.5, 14.5, 14.5)), ((1.5, 1.5, 8.5, 8.5), (11.5, 11.5, 18.5, 18.5))))] + [Part(poly(q), name=f"head{i}", acc=True, join=(f"way{i}",)) for i, q in enumerate(S(n, ([(9.5, 4.5), (11.5, 6.5), (13.5, 4.5)], [(6.5, 11.5), (4.5, 9.5), (2.5, 11.5)]), ([(11.5, 5.5), (14.5, 8.5), (17.5, 5.5)], [(8.5, 14.5), (5.5, 11.5), (2.5, 14.5)])))] +
                                                                    [Part(poly(q), name=f"way{i}", acc=True, join=(f"head{i}",)) for i, q in enumerate(S(n, ([(8.5, 1.5), (11.5, 1.5), (11.5, 6.5)], [(7.5, 14.5), (4.5, 14.5), (4.5, 9.5)]), ([(10.5, 1.5), (14.5, 1.5), (14.5, 8.5)], [(9.5, 18.5), (5.5, 18.5), (5.5, 11.5)])))])
for _name, _base, _kind, _say in (("LockscreenDesktop", "DeviceMonitorNoPic", "lock", "the lock screen of the desktop"), ("LockScreenGlance", "CellPhone", "clock", "the time on the locked screen"), ("CopyTo", "Copy", "right", "copy to another place"),
                                  ("ProjectToDevice", "DeviceMonitorNoPic", "right", "send the picture to another screen"), ("DeviceDiscovery", "DeviceMonitorNoPic", "search", "look for devices"), 
                                  ("PowerButtonUpdate", "PowerButton", "disc", "shut down, and update first"), ("RestartUpdate2", "Refresh", "disc", "restart, and update first"),
                                  ("SetHistoryStatus", "History", "check", "the history is kept"), ("SetHistoryStatus2", "History", "x", "the history is not kept")):
    glyph(_name, _say, styles=RFA if "filled" in GLYPHS[_base]["styles"] else RA, offcentre=True)(with_badge(_base, _kind))
def bold_bang(n):
    """An exclamation mark of 2 px, whose dot stands 2 px clear at 20 px."""
    x, a, b, c, d = S(n, (13, 7, 11, 13, 15), (17, 8, 14, 16, 19))
    return [Part(rrect(x - 1, a, x + 1, b, 0), role="solid", acc=True, name="bang"), Part(rrect(x - 1, c, x + 1, d, 0), role="solid", acc=True, name="point")]


glyph("PowerButtonUpdate2", "shut down: an update is waiting", styles=RA, offcentre=True)(lambda n: cut_back(raw("PowerButton", n), bold_bang(n)))
glyph("GotoToday", "go to today: a calendar with one day marked", styles=RFA)(lambda n: cal_frame(n) + [
    sq((x, y, x + 2, y + 2), f"d{i}") for i, (x, y) in enumerate(S(n, ((4, 6), (7, 6), (10, 6), (4, 9)), ((5, 8), (9, 8), (13, 8), (5, 12))))] + [
    Part(rrect(*S(n, (8, 9, 12, 13), (10, 12, 15, 17)), 0), role="solid", inner=True, acc=True, name="today")])
glyph("ProjectToDeviceSettings", "the settings for sending the picture to another screen", styles=RFA, offcentre=True)(lambda n: cut_back([p for p in raw("DeviceMonitorNoPic", n) if p.name not in ("foot", "neck")], gear_badge(n)))
glyph("CompanionDeviceFramework", "devices that belong together: a phone and a watch", styles=RFA, offcentre=True)(lambda n: cut_back(raw("CellPhone", n), [bx(S(n, (9.5, 9.5, 14.5, 12.5), (12.5, 11.5, 18.5, 15.5)), "watch", acc=True, join=("strap0", "strap1"))] + [sq(q, f"strap{i}", inner=False, acc=True, join=("watch",)) for i, q in enumerate(S(n, ((11, 7, 13, 9), (11, 13, 13, 15)), ((14, 9, 17, 11), (14, 16, 17, 19))))]))
glyph("WindowsUpdate", "updates of the system: a window and two arrows", styles=RFA, offcentre=True)(lambda n: cut_back(window(n), badge(n, "sync")))
glyph("ConnectApp", "a program that connects", styles=RFA, offcentre=True)(lambda n: cut_back(window(n), nodes(n)))
glyph("TaskbarPhone", "the bar at the foot of a phone", styles=RFA)(lambda n: [bx(S(n, (3.5, 1.5, 12.5, 14.5), (4.5, 1.5, 15.5, 18.5)), "phone"), sq(S(n, (5, 11, 11, 13), (6, 14, 14, 17)), "bar", acc=True)])
glyph("PhoneScreen", "the screen of a phone", styles=RFA)(lambda n: [bx(S(n, (3.5, 1.5, 12.5, 14.5), (4.5, 1.5, 15.5, 18.5)), "phone"), sq(S(n, (5, 3, 11, 10), (6, 3, 14, 13)), "screen", acc=True), il(*S(n, (6.5, 9.5, 12.5), (8.5, 11.5, 15.5)), "key")])
glyph("TabletMode", "use the computer as a tablet", styles=RF)(lambda n: [bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "tablet")] + [sq((x, y, x + S(n, 3, 5), y + S(n, 2, 3)), f"tile{i}{j}") for i, y in enumerate(S(n, (5, 9), (6, 11))) for j, x in enumerate(S(n, (4, 9), (4, 11)))])
glyph("Marquee", "select an area: a dashed frame", styles=RO)(lambda n: corners(n, False) + [Part(poly([a, b]), name=f"dash{i}") for i, (a, b) in enumerate(((p, e), (q, e)) if h else ((e, p), (e, q)) for p, q in [S(n, (7.5, 8.5), (9.5, 10.5))] for e in (1.5, n - 1.5) for h in (0, 1))])


def on_tray(n, plus):
    d = S(n, [(1.5, 9.5), (1.5, 14.5), (14.5, 14.5), (14.5, 9.5)], [(1.5, 12.5), (1.5, 18.5), (18.5, 18.5), (18.5, 12.5)])
    if not plus:
        d = [(x, y - S(n, 2, 3)) for x, y in d]
    m, y, k = S(n, (7.5, 6.5, 4), (9.5, 7.5, 5))
    y -= 0 if plus else S(n, 2, 3)
    return [Part(poly(d, r={1: 0.5, 2: 0.5}), name="tray"), bar_h(m - k, m + k + (0 if plus else 1), y, "h", acc=True, join=("v",))] + ([bar_v(m, y - k, y + k, "v", acc=True, join=("h",))] if plus else [])


glyph("AddTo", "add to the collection", styles=RA)(lambda n: on_tray(n, True))
glyph("RemoveFrom", "take from the collection", styles=RA, offcentre=True)(lambda n: on_tray(n, False))
glyph("GoToStart", "go to the start", styles=RO)(lambda n: [bar_v(1.5, 1.5, n - 1.5, "start")] + pointer(*S(n, (14.5, 7.5, 4.5, 7.5), (18.5, 9.5, 4.5, 9.5)), S(n, 4, 5)))


@glyph("Event12", "a calendar that opens at the twelfth", styles=RF)
def event12(n):
    x, y, k = S(n, (5.5, 6.5, 2), (7.5, 7.5, 3))
    two = [(x + 2, y), (x + 2 + k, y), (x + 2 + k, y + S(n, 2, 4)), (x + 2, y + S(n, 2, 4)), (x + 2, y + S(n, 5, 8)), (x + 2 + k, y + S(n, 5, 8))]
    return [frame_(n, "sheet", join=("top",)), rule(1.5, n - 1.5, S(n, 4.5, 5.5), "top", "sheet"), iv(x - 1, y, y + S(n, 5, 8), "one"), Part(poly([(a + 1, b) for a, b in two]), name="two", inner=True)]


glyph("Task", "a task: a tick on a sheet", styles=RFA)(lambda n: [bx(S(n, (2.5, 1.5, 13.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "sheet"), Part(poly(S(n, [(4.5, 7.5), (6.5, 9.5), (11.5, 4.5)], [(6.5, 9.5), (8.5, 11.5), (13.5, 6.5)])), name="tick", inner=True, acc=True), il(*S(n, (5.5, 10.5, 12.5), (6.5, 13.5, 15.5)), "line")])
glyph("ProductivityMode", "work without interruption: a rising chart on the screen", styles=RFA)(lambda n: desk_monitor(n) + [sq(q, f"bar{i}", acc=True) for i, q in enumerate(S(n, ((4, 7, 6, 9), (7, 5, 9, 9), (10, 4, 12, 9)), ((5, 9, 7, 12), (9, 7, 11, 12), (13, 5, 15, 12))))])
glyph("StartPresenting", "start to present", styles=RFA)(lambda n: desk_monitor(n) + [Part(poly(S(n, [(6, 4), (11, 6.5), (6, 9)], [(7, 5), (14, 8.5), (7, 12)]), closed=True), role="solid", inner=True, acc=True, name="go")])
glyph("StopPresenting", "stop presenting", styles=RFA)(lambda n: desk_monitor(n) + [sq(S(n, (6, 4, 10, 8), (7, 5, 13, 11)), "stop", acc=True)])
glyph("CompanionApp", "a program that goes with one on the phone", styles=RF, offcentre=True)(lambda n: (lambda f: cut_back(window(n), f))([bx(S(n, (9.5, 6.5, 14.5, 14.5), (12.5, 8.5, 18.5, 18.5)), "phone")]))
glyph("DetachablePC", "a computer whose screen comes off", styles=RF)(lambda n: [bx(S(n, (2.5, 1.5, 13.5, 8.5), (3.5, 1.5, 16.5, 10.5)), "screen"), Part(poly(S(n, [(1.5, 14.5), (3.5, 11.5), (12.5, 11.5), (14.5, 14.5)], [(1.5, 18.5), (4.5, 13.5), (15.5, 13.5), (18.5, 18.5)]), closed=True), name="keys", fill=True, closed=True)])
glyph("HeadlessDevice", "a device without a screen", styles=RF)(lambda n: [bx(S(n, (1.5, 5.5, 14.5, 10.5), (1.5, 6.5, 18.5, 13.5)), "box"), Part(poly(S(n, [(4, 8), (8, 8)], [(4.5, 10), (10.5, 10)])), name="slot", w=2, inner=True), sq(S(n, (10, 7, 12, 9), (14, 9, 16, 11)), "led")])
glyph("MiracastLogoLarge", "send the picture without a cable", styles=RA)(lambda n: [Part(poly(S(n, [(1.5, 5.5), (1.5, 2.5), (14.5, 2.5), (14.5, 13.5), (9.5, 13.5)], [(1.5, 6.5), (1.5, 3.5), (18.5, 3.5), (18.5, 16.5), (12.5, 16.5)]), r={1: 0.5, 2: 0.5, 3: 0.5}), name="screen"), sq(S(n, (1, 12, 3, 14), (1, 15, 3, 17)), "dot", inner=False, acc=True)] + [Part(arc(S(n, 1.5, 1.5), S(n, 13.5, 16.5), q, 270, 360), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (3, 5), (4, 7)))])


def drawer_folder(n):
    p, y = folder_pts(n), S(n, 9.5, 11.5)
    return [folder_part()(n), rule(1.5, n - 1.5, y, "strip", "folder"), il(*S(n, (5.5, 10.5, 11.5), (6.5, 13.5, 14.5)), "handle")]


glyph("FileExplorer", "look through files: a folder with its drawer", styles=RO)(drawer_folder)
glyph("FileExplorerApp", "look through files, solid", styles=RO)(lambda n: solid(drawer_folder(n)))
glyph("WindowsInsider", "try the system before others do: a person in a window", styles=RF)(lambda n: [frame_(n, "window")] + [Part(circle(n / 2, S(n, 6, 7), S(n, 2, 2)), role="solid", inner=True, name="head"), Part(Path().M(*S(n, (4, 13), (5, 16))).V(S(n, 11.5, 14)).A(S(n, 2.5, 3), *S(n, (6.5, 9), (8, 11))).H(S(n, 9.5, 12)).A(S(n, 2.5, 3), *S(n, (12, 11.5), (15, 14))).V(S(n, 13, 16)).Z().s(), role="solid", inner=True, name="body")])
glyph("InsiderHubApp", "what those who try the system say", styles=RF)(lambda n: [bubble(n), Part(S(n, "M8 10L5 7V5.5A1.5 1.5 0 0 1 8 5.5A1.5 1.5 0 0 1 11 5.5V7Z", "M10 13L5 8V6.5A2.5 2.5 0 0 1 10 6.5A2.5 2.5 0 0 1 15 6.5V8Z"), role="solid", inner=True, name="heart")])
glyph("Restart3", "restart", styles=RO)(lambda n: ring_arrow(*S(n, (8, 9), (9.5, 11.5)), S(n, 5.5, 7), 3, True, S(n, 2, 3), run=S(n, 2.5, 3)) + [bar_v(S(n, 7.5, 9.5), *S(n, (7.5, 10.5), (10.5, 13.5)), "power")])


def two_windows(n, w):
    a, b = S(n, ((4.5, 1.5, 11.5), (1.5, 4.5, 11.5, 14.5)), ((5.5, 1.5, 14.5), (1.5, 5.5, 14.5, 18.5)))
    e = n - 1.5
    return [Part(poly([(a[0], a[1]), (e, a[1]), (e, a[2])]), w=w, name="back"), Part(poly([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], closed=True), w=w, name="front", closed=True)]


glyph("ChromeSwitch", "go to the other window (caption button)", styles=RO)(lambda n: two_windows(n, 1))
glyph("ChromeSwitchContast", "go to the other window (caption button), for high contrast", styles=RO)(lambda n: [thick(S(n, [(6, 2), (14, 2), (14, 10)], [(7, 2), (18, 2), (18, 13)]), "back"), frame2(*S(n, (1, 5, 11, 15), (1, 6, 14, 19)), "front")])
glyph("SurfaceTypecover", "a tablet and the keyboard that covers it", styles=RF)(lambda n: [bx(S(n, (2.5, 1.5, 13.5, 7.5), (2.5, 1.5, 17.5, 11.5)), "tablet"), bx(S(n, (1.5, 9.5, 14.5, 14.5), (1.5, 13.5, 18.5, 18.5)), "cover")] + [sq((x, S(n, 11, 15), x + 2, S(n, 13, 17)), f"key{i}") for i, x in enumerate(S(n, (3, 7, 11), (3, 6, 9, 12, 15)))])


# batch 16: media, people, eyes and signs of work

def with_acc(p):
    """The same part, in the accent colour."""
    p.acc = True
    return p


@glyph("DefenderApp", "the protection of the system: a shield, half of it solid", styles=RF)
def defender_app(n):
    half = S(n, Path().M(8, 3.5).L(12, 5).V(8).C(12, 10.5, 10.5, 12, 8, 13).Z(), Path().M(10, 3.5).L(16, 6).V(10).C(16, 13.5, 13.5, 15.8, 10, 17).Z())
    return raw("Shield", n) + [Part(half.s(), role="solid", inner=True, name="half")]


glyph("RotateCamera", "turn to the other camera: its lens is an arrow that turns", styles=RFA)(lambda n: [raw("Camera", n)[0]] + [setattr(p, "inner", True) or p for p in ring_arrow(*S(n, (8, 9, 2.5), (10, 11, 3.5)), 3, True, 2, run=S(n, 2.5, 3.5), name="turn", hname="tip", acc=True, hacc=True)])
glyph("ContactPresence", "a person who is there", styles=RFA, offcentre=True)(with_badge("Contact", "disc"))
glyph("Priority", "how urgent it is: up, with an exclamation mark", styles=RA)(lambda n: [setattr(p, "acc", False) or p for p in pointer(*S(n, (5.5, 14.5, 5.5, 1.5, 3), (7.5, 18.5, 7.5, 1.5, 4)), 0)] + [bar_v(*S(n, (12.5, 1.5, 11.5), (15.5, 1.5, 15.5)), "mark", acc=True, join=("dot",)), sq(S(n, (12, 14, 13, 15), (15, 18, 16, 19)), "dot", inner=False, acc=True, join=("mark",))])


@glyph("LikeDislike", "like it or not", styles=RO)
def like_dislike(n):
    cuff, palm = S(n, ((1, 4, 2, 8), [(3, 4), (5, 1), (6, 1), (6, 3), (8, 3), (8, 5), (7, 8), (3, 8)]), ((1, 5, 2, 11), [(3, 5), (5, 1), (7, 1), (7, 4), (9, 4), (9, 7), (8, 11), (3, 11)]))
    turn = lambda p: (n - p[0], n - p[1])
    return [sq(cuff, "cuff0", inner=False), Part(poly(palm, closed=True, r=0.5), role="solid", name="palm0"),
            sq((n - cuff[2], n - cuff[3], n - cuff[0], n - cuff[1]), "cuff1", inner=False), Part(poly([turn(p) for p in palm], closed=True, r=0.5), role="solid", name="palm1")]


@glyph("Reshare", "share again: it goes round", styles=RO)
def reshare(n):
    a, k = S(n, ([(9.5, 12.5), (3.5, 12.5), (3.5, 3.5)], 2), ([(11.5, 15.5), (4.5, 15.5), (4.5, 4.5)], 3))
    turn = lambda pts: [(n - x, n - y) for x, y in pts]
    tip = a[2]
    h = [(tip[0] - k, tip[1] + k), tip, (tip[0] + k, tip[1] + k)]
    return [Part(poly(a, r={1: 0.5}), name="way0", join=("head0",)), Part(poly(h), name="head0", join=("way0",)), Part(poly(turn(a), r={1: 0.5}), name="way1", join=("head1",)), Part(poly(turn(h)), name="head1", join=("way1",))]


@glyph("ChatBubbles", "a conversation: two bubbles", styles=RF, offcentre=True)
def chat_bubbles(n):
    back, front = S(n, ([(1.5, 1.5), (10.5, 1.5), (10.5, 8.5), (5.5, 8.5), (3.5, 10.5), (3.5, 8.5), (1.5, 8.5)], [(6.5, 5.5), (14.5, 5.5), (14.5, 12.5), (12.5, 12.5), (12.5, 14.5), (10.5, 12.5), (6.5, 12.5)]),
                    ([(1.5, 1.5), (13.5, 1.5), (13.5, 10.5), (6.5, 10.5), (3.5, 13.5), (3.5, 10.5), (1.5, 10.5)], [(8.5, 6.5), (18.5, 6.5), (18.5, 15.5), (16.5, 15.5), (16.5, 18.5), (13.5, 15.5), (8.5, 15.5)]))
    a = Part(poly(back, closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="back", fill=True, closed=True)
    b = Part(poly(front, closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="front", fill=True, closed=True)
    return cut_back([a], [b])


glyph("MusicInfo", "about this music", styles=RA)(lambda n: [Part(circle(*S(n, (4, 13, 2), (5, 15, 3))), role="solid", name="note", join=("stem",)), Part(poly(S(n, [(5.5, 13), (5.5, 1.5), (8.5, 4.5)], [(7.5, 15), (7.5, 1.5), (11.5, 5.5)])), name="stem", join=("note", "tip")), sq(S(n, (5, 1, 6, 2), (7, 1, 8, 2)), "tip", inner=False, join=("stem",)),
    sq(S(n, (12, 6, 14, 8), (15, 8, 17, 10)), "dot", inner=False, acc=True), sq(S(n, (12, 9, 14, 15), (15, 11, 17, 19)), "info", inner=False, acc=True)])
glyph("Manage", "set up what is on the list", styles=RA)(lambda n: [bar_h(1.5, b, y, f"row{i}") for i, (y, b) in enumerate(S(n, ((1.5, 14.5), (5.5, 14.5), (9.5, 5.5), (13.5, 5.5)), ((2.5, 18.5), (7.5, 18.5), (12.5, 7.5), (17.5, 7.5))))] + gear_badge(n))
glyph("Street", "a street that runs away from you", styles=RF)(lambda n: [Part(poly(S(n, [(5.5, 1.5), (10.5, 1.5), (14.5, 14.5), (1.5, 14.5)], [(7.5, 1.5), (12.5, 1.5), (18.5, 18.5), (1.5, 18.5)]), closed=True, r=0.5), name="road", fill=True, closed=True)] +
    [sq(q, f"dash{i}") for i, q in enumerate(S(n, ((7, 3, 9, 5), (7, 6, 9, 9), (7, 10, 9, 13)), ((9, 3, 11, 6), (9, 8, 11, 11), (9, 13, 11, 17))))])
glyph("Photo", "a printed photo with a white edge", styles=RF)(lambda n: [bx(S(n, (2.5, 1.5, 13.5, 14.5), (2.5, 1.5, 17.5, 18.5)), "print"), Part(poly(S(n, [(5, 4), (11, 4), (11, 10), (5, 10)], [(5, 4), (15, 4), (15, 14), (5, 14)]), closed=True), role="solid", inner=True, name="picture")])
glyph("Photo2", "a photo: two hills and the sun", styles=RFA)(lambda n: [bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "frame", join=("hills",)), sq(S(n, (7, 4, 9, 6), (9, 6, 11, 8)), "sun", acc=True),
    Part(poly(S(n, [(1.5, 11.5), (4.5, 8.5), (7.5, 11.5), (10.5, 8.5), (14.5, 12.5)], [(1.5, 14.5), (5.5, 10.5), (9.5, 14.5), (13.5, 10.5), (18.5, 15.5)])), name="hills", inner=True, join=("frame",), knock_d=poly(S(n, [(2.5, 10.5), (4.5, 8.5), (7.5, 11.5), (10.5, 8.5), (13.5, 11.5)], [(2.5, 13.5), (5.5, 10.5), (9.5, 14.5), (13.5, 10.5), (17.5, 14.5)])))])
glyph("FullCircleMask", "a mask that shows a full circle", styles=RO)(lambda n: [Part(rrect(1, 1, n - 1, n - 1, 1), role="solid", name="mask"), Part(circle(n / 2, n / 2, S(n, 5, 7)), role="solid", hole=True, name="opening")])


@glyph("Fingerprint", "a fingerprint", styles=RO, offcentre=True)
def fingerprint(n):
    if n == 16:
        return [Part(Path().M(1.5, 10.5).V(7.5).A(6, 13.5, 7.5).V(12.5).s(), name="ridge0"), Part(Path().M(4.5, 13.5).V(7.5).A(3, 10.5, 7.5).V(14.5).s(), name="ridge1"), bar_v(7.5, 7.5, 14.5, "ridge2")]
    return [Part(Path().M(1.5, 13.5).V(9.5).A(8, 17.5, 9.5).V(15.5).s(), name="ridge0"), Part(Path().M(4.5, 16.5).V(9.5).A(5, 14.5, 9.5).V(17.5).s(), name="ridge1"), Part(Path().M(7.5, 18.5).V(9.5).A(2, 11.5, 9.5).V(18.5).s(), name="ridge2")]


glyph("FeedbackApp", "say what you think of a program", styles=RF)(lambda n: [bubble(n)] + [sq(q, f"eye{i}") for i, q in enumerate(S(n, ((4, 4, 6, 6), (10, 4, 12, 6)), ((6, 4, 8, 6), (12, 4, 14, 6))))] +
    [Part(poly(S(n, [(4.5, 7.5), (5.5, 8.5), (10.5, 8.5), (11.5, 7.5)], [(5.5, 9.5), (7.5, 11.5), (12.5, 11.5), (14.5, 9.5)])), name="smile", inner=True)])
glyph("MusicAlbum", "a music album: a note on its cover", styles=RF)(lambda n: [frame_(n, "cover"), Part(circle(*S(n, (6, 11, 2), (7.5, 13.5, 2.5))), role="solid", inner=True, name="note", join=("stem",)), Part(poly(S(n, [(7.5, 10.5), (7.5, 4.5), (10.5, 4.5)], [(9.5, 13.5), (9.5, 5.5), (13.5, 5.5)])), name="stem", inner=True, join=("note",))])
glyph("Streaming", "it plays while it arrives", styles=RA)(lambda n: [Part(poly(S(n, [(6, 4), (11, 8), (6, 12)], [(7, 5), (14, 10), (7, 15)]), closed=True, r=0.4), role="solid", name="play")] + [Part(arc(n / 2, n / 2, S(n, 6.5, 8.5), a, b), name=f"wave{i}", acc=True) for i, (a, b) in enumerate(((322, 38), (142, 218)))])
@glyph("Component", "a part that others plug into: a piece of a puzzle", styles=RO)
def component(n):
    x0, y0, x1, y1, r = S(n, (4.5, 1.5, 14.5, 11.5, 2), (5.5, 1.5, 18.5, 14.5, 2.5))    # a knob to the left and below, a socket to the right
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [Part(Path().M(x0, y0).H(x1).V(cy - r).H(x1 - 1).A(r, x1 - 1, cy + r, sweep=0).H(x1).V(y1).H(cx + r).V(y1 + 1).A(r, cx - r, y1 + 1).V(y1).H(x0).V(cy + r).H(x0 - 1).A(r, x0 - 1, cy - r).H(x0).Z().s(), name="piece", closed=True)]


play_ = lambda pts, **kw: Part(poly(pts, closed=True), role="solid", inner=True, name="play", **kw)
glyph("DMC", "control what plays on another device", styles=RFA)(lambda n: [bx(S(n, (2.5, 1.5, 8.5, 14.5), (2.5, 1.5, 10.5, 18.5)), "phone"), play_(S(n, [(4, 5), (7, 8), (4, 11)], [(5, 6), (9, 10), (5, 14)]))] + [Part(arc(*S(n, (7.5, 7.5), (8.5, 9.5)), q, *(S(n, (325, 35), (322, 38)) if i == 0 else (315, 45))), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (4, 7), (5, 9)))])
glyph("MultimediaDMS", "a server that shares media", styles=RF)(lambda n: [bx(S(n, (3.5, 1.5, 12.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "tower", join=("bay",)), play_(S(n, [(6, 3), (9, 5.5), (6, 8)], [(8, 4), (12, 7), (8, 10)])), Part(poly(S(n, [(3.5, 9.5), (12.5, 9.5)], [(3.5, 12.5), (16.5, 12.5)])), name="bay", inner=True, join=("tower",), knock_d=poly(S(n, [(4.5, 9.5), (11.5, 9.5)], [(4.5, 12.5), (15.5, 12.5)]))), sq(S(n, (9, 11, 11, 13), (13, 14, 15, 16)), "lamp")])
glyph("MultimediaDVR", "a recorder for television", styles=RFA)(lambda n: raw("TVMonitor", n) + [Part(circle(*S(n, (8, 7, 2), (10, 8, 3))), role="solid", inner=True, acc=True, name="record")])
glyph("MultimediaPMP", "a player for the pocket", styles=RF)(lambda n: [bx(S(n, (3.5, 1.5, 12.5, 14.5), (3.5, 1.5, 16.5, 18.5)), "body"), sq(S(n, (5, 3, 11, 6), (5, 3, 15, 8)), "screen"), Part(circle(*S(n, (8, 11, 1.5), (10, 14, 2.5))), inner=True, closed=True, name="wheel")])
glyph("MultimediaDMP", "a player for the television", styles=RF, offcentre=True)(lambda n: [bx(S(n, (1.5, 3.5, 14.5, 10.5), (1.5, 4.5, 18.5, 14.5)), "box", join=("foot0", "foot1")), play_(S(n, [(4, 5), (7, 7), (4, 9)], [(4, 6), (8, 9.5), (4, 13)])), sq(S(n, (10, 6, 12, 8), (13, 8, 16, 11)), "light")] +
    [bar_v(x, *S(n, (10.5, 12.5), (14.5, 16.5)), f"foot{i}", join=("box",)) for i, x in enumerate(S(n, (3.5, 12.5), (4.5, 15.5)))])


@glyph("Communications", "mail and messages", styles=RF, offcentre=True)
def communications(n):
    b, flap, k, mail = S(n, ([(1.5, 1.5), (11.5, 1.5), (11.5, 7.5), (6.5, 7.5), (3.5, 10.5), (3.5, 7.5), (1.5, 7.5)], [(6.5, 7.5), (10.5, 11.5), (14.5, 7.5)], [(7.5, 8.5), (10.5, 11.5), (13.5, 8.5)], (6.5, 6.5, 14.5, 14.5)),
                             ([(1.5, 1.5), (14.5, 1.5), (14.5, 10.5), (6.5, 10.5), (3.5, 13.5), (3.5, 10.5), (1.5, 10.5)], [(7.5, 9.5), (12.5, 14.5), (17.5, 9.5)], [(8.5, 10.5), (12.5, 14.5), (16.5, 10.5)], (7.5, 8.5, 17.5, 18.5)))
    return cut_back([Part(poly(b, closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="talk", fill=True, closed=True)], [bx(mail, "mail", join=("flap",)), Part(poly(flap), name="flap", inner=True, join=("mail",), knock_d=poly(k))])


glyph("Wire", "a cable with a plug at each end", styles=RO, offcentre=True)(lambda n: [sq(S(n, (1, 1, 4, 5), (2, 1, 5, 6)), "plug0", inner=False, join=("wire",)), sq(S(n, (11, 11, 14, 15), (14, 14, 17, 19)), "plug1", inner=False, join=("wire",)),
    Part(S(n, Path().M(2.5, 5).V(12).A(2.5, 7.5, 12, sweep=0).V(4).A(2.5, 12.5, 4).V(11), Path().M(3.5, 6).V(15.5).A(3, 9.5, 15.5, sweep=0).V(4.5).A(3, 15.5, 4.5).V(14)).s(), name="wire", join=("plug0", "plug1"))])
glyph("Input", "a keyboard and a mouse", styles=RF)(lambda n: cut_back([bx(S(n, (1.5, 2.5, 14.5, 10.5), (1.5, 2.5, 18.5, 12.5)), "keyboard")] + [sq((x, y, x + 2, y + 2), f"key{i}") for i, (x, y) in enumerate(S(n, ((3, 4), (6, 4), (9, 4)), ((3, 4), (6, 4), (9, 4), (12, 4))))] + [sq(S(n, (3, 7, 8, 9), (4, 8, 10, 10)), "space")],
    [Part(rrect(*S(n, (10.5, 7.5, 14.5, 14.5), (13.5, 8.5, 18.5, 17.5)), S(n, 2, 2.5)), name="mouse", fill=True, closed=True), sq(S(n, (12, 9, 13, 11), (15, 10, 17, 13)), "wheel")]))
tile_ = lambda n: Part(rrect(1.5, 1.5, n - 1.5, n - 1.5, 0.5), name="tile", fill=True, closed=True)
glyph("PresenceChicklet", "a tile with a light: is the person there", styles=RFA)(lambda n: [tile_(n), Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", inner=True, acc=True, name="light")])
glyph("PresenceChickletVideo", "a tile with a camera: the person is on video", styles=RFA)(lambda n: [tile_(n), sq(S(n, (4, 6, 9, 10), (4, 7, 11, 13)), "camera", acc=True), Part(poly(S(n, [(10, 8), (12, 6), (12, 10)], [(12, 10), (15, 7), (15, 13)]), closed=True), role="solid", inner=True, acc=True, name="lens")])


def password_dots(n):
    return [sq(q, f"dot{i}", inner=False) for i, q in enumerate(S(n, ((2, 13, 4, 15), (7, 13, 9, 15), (12, 13, 14, 15)), ((3, 17, 5, 19), (9, 17, 11, 19), (15, 17, 17, 19))))]


@glyph("PasswordKeyShow", "show the password", styles=RFA, offcentre=True)
def password_show(n):
    cy, sag, pr = S(n, (6, 4.5, 2), (8, 5.5, 3))
    half = n / 2 - 1.5
    R = (half ** 2 + sag ** 2) / (2 * sag)
    return [Part(Path().M(1.5, cy).A(R, n - 1.5, cy).A(R, 1.5, cy).Z().s(), name="lid", fill=True, closed=True), Part(circle(n / 2, cy, pr), role="solid", name="pupil", inner=True, acc=True)] + password_dots(n)


@glyph("PasswordKeyHide", "hide the password", styles=RA, offcentre=True)
def password_hide(n):
    y, sag, lashes = S(n, (4.5, 4, (((3.5, 7.5), (2.5, 8.5)), ((12.5, 7.5), (13.5, 8.5)))), (5.5, 5, (((4.5, 9.5), (3.5, 10.5)), ((15.5, 9.5), (16.5, 10.5)))))
    half = n / 2 - 1.5
    R = (half ** 2 + sag ** 2) / (2 * sag)
    mid_ = S(n, (7.5, 8.5, 10.5), (9.5, 10.5, 13.5))
    return moved([Part(Path().M(1.5, y).A(R, n - 1.5, y, sweep=0).s(), name="lid", acc=True, join=("lash0", "lash1", "lash2"))] + [Part(poly(list(q)), name=f"lash{i}", acc=True, join=("lid",)) for i, q in enumerate(lashes)] + [bar_v(*mid_, "lash2", acc=True, join=("lid",))] + password_dots(n), 0, -S(n, 1, 2))


@glyph("Frigid", "very cold: a snow crystal", styles=RO, offcentre=True)
def frigid(n):
    c, e, k, d = S(n, (7.5, 6, 2, 3), (9.5, 8, 3, 4))
    out = [Part(Path().M(c, c - e).V(c + e).M(c - e, c).H(c + e).s(), name="cross", join=("slant", "t0", "t1", "t2", "t3")), Part(Path().M(c - d, c - d).L(c + d, c + d).M(c + d, c - d).L(c - d, c + d).s(), name="slant", join=("cross",))]
    for i, (x, y) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
        far, near = e, e - k
        out.append(Part(poly([(c + x * far - y * k, c + y * far + x * k), (c + x * near, c + y * near), (c + x * far + y * k, c + y * far - x * k)]), name=f"t{i}", join=("cross",)))
    return out


glyph("Process", "one step after the other", styles=RFA)(lambda n: [Part(poly(S(n, [(1.5, 3.5), (4.5, 3.5), (8.5, 7.5), (4.5, 11.5), (1.5, 11.5)], [(1.5, 4.5), (6.5, 4.5), (11.5, 9.5), (6.5, 14.5), (1.5, 14.5)]), closed=True), name="step0", fill=True, closed=True),
    Part(poly(S(n, [(10.5, 3.5), (14.5, 7.5), (10.5, 11.5)], [(13.5, 4.5), (18.5, 9.5), (13.5, 14.5)])), name="step1", acc=True)])
glyph("Processing", "it is being worked on: two arrows go round the work", styles=RA)(lambda n: [setattr(p, "acc", False) or p for p in raw("Sync", n)] + [sq(S(n, (7, 7, 9, 9), (9, 9, 11, 11)), "work", inner=False, acc=True)])


def tiny_person(n, x, y, **kw):
    """A solid person: the head and shoulders, on whole pixels. (x, y): the middle of the top of the head."""
    q, w, h = S(n, (2, 3, 3), (3, 4, 4))
    return [Part(circle(x, y + q, q), role="solid", name="person", **kw), Part(Path().M(x - w, y + 2 * q + 1 + h).V(y + 2 * q + 3).A(2, x - w + 2, y + 2 * q + 1).H(x + w - 2).A(2, x + w, y + 2 * q + 3).V(y + 2 * q + 1 + h).Z().s(), role="solid", name="chest", **kw)]


glyph("CinematicFraming", "the camera keeps you in the picture", styles=RA)(lambda n: [with_acc(p) for p in corners(n, False)] + tiny_person(n, n / 2, S(n, 4, 5)))
glyph("MixedMediaBadge", "a picture that also plays", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Picture", n), [Part(poly(S(n, [(10, 8), (15, 11.5), (10, 15)], [(12, 10), (19, 14.5), (12, 19)]), closed=True), role="solid", name="go", acc=True)]))
glyph("Media", "things to watch and hear", styles=RFA)(lambda n: [bx(S(n, (1.5, 5.5, 14.5, 14.5), (1.5, 6.5, 18.5, 18.5)), "front"), bar_h(*S(n, (2.5, 13.5, 3.5), (3.5, 16.5, 4.5)), "back0"), bar_h(*S(n, (4.5, 11.5, 1.5), (5.5, 14.5, 2.5)), "back1"), play_(S(n, [(6, 7), (11, 10), (6, 13)], [(8, 9), (13, 12.5), (8, 16)]), acc=True)])
glyph("GetHelpApp", "ask for help", styles=RFA)(lambda n: [bubble(n)] + [Part(S(n, Path().M(6.5, 4.5).H(9.5).V(6.5).H(7.5).V(7.5), Path().M(7.5, 4.5).H(12.5).V(7.5).H(9.5).V(9.5)).s(), name="ask", inner=True, acc=True), sq(S(n, (7, 9, 8, 10), (9, 11, 10, 12)), "point", acc=True)])
glyph("SlowMotionOn", "slow motion", styles=RA)(lambda n: [Part(arc(n / 2, n / 2, S(n, 6.5, 8.5), 45 * i + 8, 45 * i + S(n, 27, 30)), name=f"tick{i}") for i in range(8)] + [Part(poly(S(n, [(6, 5), (11, 8), (6, 11)], [(8, 6), (14, 10), (8, 14)]), closed=True, r=0.4), role="solid", name="play", acc=True)])
glyph("ThoughtBubble", "a thought", styles=RF)(lambda n: [Part(rrect(*S(n, (1.5, 1.5, 14.5, 9.5, 4), (1.5, 1.5, 18.5, 12.5, 5.5))), name="cloud", fill=True, closed=True), Part(circle(*S(n, (5, 12, 1), (6, 16, 2))), role="solid", name="puff0"), sq(S(n, (2, 14, 3, 15), (2, 18, 3, 19)), "puff1", inner=False)])


@glyph("Broom", "sweep clean", styles=RF)
def broom(n):
    h, b = S(n, ([(14.5, 1.5), (8.5, 7.5)], [(6.5, 5.5), (10.5, 9.5), (8.5, 14.5), (1.5, 7.5)]), ([(18.5, 1.5), (10.5, 9.5)], [(8.5, 7.5), (12.5, 11.5), (10.5, 18.5), (1.5, 9.5)]))
    return [Part(poly(b, closed=True, r=0.5), name="brush", fill=True, closed=True, join=("stick",)), Part(poly(h), name="stick", join=("brush",))]


glyph("CellFlowVertical", "fill the cells from top to bottom", styles=RFA)(lambda n: [bx(q, f"cell{i}") for i, q in enumerate(S(n, ((1.5, 1.5, 8.5, 4.5), (1.5, 6.5, 8.5, 9.5), (1.5, 11.5, 8.5, 14.5)), ((1.5, 1.5, 10.5, 5.5), (1.5, 7.5, 10.5, 11.5), (1.5, 13.5, 10.5, 17.5))))] + pointer(*S(n, (12.5, 1.5, 12.5, 14.5, 2), (15.5, 1.5, 15.5, 17.5, 3))))
glyph("WindowsStudioEffects", "effects for the camera: a person in the picture, and a sparkle", styles=RFA, offcentre=True)(lambda n: cut_back([frame_(n, "picture")] + [setattr(p, "inner", True) or p for p in tiny_person(n, *S(n, (6, 4), (7, 6)))], [sparkle(*S(n, (12.5, 3.5, 2), (15.5, 4.5, 3)))]))
glyph("PortraitBlur", "blur what is behind the person", styles=RA)(lambda n: tiny_person(n, n / 2, S(n, 6, 8)) + [sq((x, y, x + 1, y + 1), f"dot{i}{j}", inner=False, acc=True) for i, (y, a) in enumerate(
    S(n, ((1, (1, 5)), (3, (3, 7)), (5, (1,)), (7, (3,)), (9, (1,)), (11, (3,)), (13, (1,))), ((1, (1, 6)), (3, (4, 8)), (5, (1, 6)), (7, (4,)), (9, (1,)), (11, (4,)), (13, (1,)), (15, (4,)), (17, (1,))))) for j, x in enumerate([q for q in a if q != 7] + [n - 1 - q for q in a if q != 7])])
glyph("DesktopLeafTwo", "a computer that saves energy", styles=RFA)(lambda n: desk_monitor(n) + [Part(leaf(*S(n, (8, 4, 12, 8, 2.5), (10, 5, 15, 10, 3.5))), role="solid", inner=True, acc=True, name="leaf0"), flip([Part(leaf(*S(n, (9, 5, 12, 8, 2), (11, 7, 14, 10, 2.5))), role="solid", inner=True, acc=True, name="leaf1")], n)[0]])


def short_corners(n):
    """Four corner marks with arms of 2 or 3 pixels, for a frame around something."""
    a, b, k = 1.5, n - 1.5, S(n, 2, 3)
    return [Part(poly([(x, y + t * k), (x, y), (x + s * k, y)]), name=f"c{i}") for i, (x, y, s, t) in enumerate(((a, a, 1, 1), (b, a, -1, 1), (b, b, -1, -1), (a, b, 1, -1)))]


def small_eye(n, cy, x0, x1, sag, pr):
    half = (x1 - x0) / 2
    R = (half ** 2 + sag ** 2) / (2 * sag)
    return [Part(Path().M(x0, cy).A(R, x1, cy).A(R, x0, cy).Z().s(), name="lid", fill=True, closed=True), Part(circle((x0 + x1) / 2, cy, pr), role="solid", name="pupil", inner=True)]


glyph("EyeTracking", "follow where you look", styles=RFA)(lambda n: [with_acc(p) for p in short_corners(n)] + small_eye(n, *S(n, (8, 3.5, 12.5, 3.5, 2), (10, 3.5, 16.5, 4.5, 2))))
glyph("EyeTrackingText", "read with your eyes", styles=RFA)(lambda n: small_eye(n, *S(n, (5, 1.5, 14.5, 3.5, 2), (6, 1.5, 18.5, 4.5, 2))) + [bar_h(1.5, b, y, f"line{i}", acc=True) for i, (y, b) in enumerate(S(n, ((11.5, 14.5), (14.5, 9.5)), ((14.5, 18.5), (18.5, 11.5))))])
glyph("Trackers", "how far each of them is", styles=RO)(lambda n: [bar_v(1.5, 1.5, n - 1.5, "start")] + [sq((4, y, x, y + h), f"bar{i}", inner=False) for i, (x, y, h) in enumerate(S(n, ((12, 1, 3), (15, 6, 3), (9, 11, 3)), ((14, 2, 4), (19, 8, 4), (10, 14, 4))))])
mirrored("TrackersMirrored", "Trackers")


def market(n, up):
    bars, line, hd = S(n, (((1, 12, 4, 15), (6, 9, 9, 15), (11, 6, 14, 15)), ((1.5, 8.5), (8.5, 1.5)), 3), (((1, 15, 5, 19), (7, 11, 11, 19), (13, 7, 17, 19)), ((1.5, 10.5), (10.5, 1.5)), 4))
    e = bars[2][2]
    if not up:
        bars, line = [(e + S(n, 1, 2) - b[2], b[1], e + S(n, 1, 2) - b[0], b[3]) for b in bars], S(n, ((7.5, 1.5), (13.5, 7.5)), ((9.5, 1.5), (17.5, 9.5)))
    (ax, ay), (bx_, by) = line
    s = -1 if up else 1
    return [sq(b, f"bar{i}", inner=False) for i, b in enumerate(bars)] + [Part(poly([(ax, ay), (bx_, by)]), name="trend", acc=True, join=("tip",)), Part(poly([(bx_ - hd, by), (bx_, by), (bx_, by - s * hd)]), name="tip", acc=True, join=("trend",))]


glyph("Market", "the market goes up", styles=RA, offcentre=True)(lambda n: market(n, True))
glyph("MarketDown", "the market goes down", styles=RA, offcentre=True)(lambda n: market(n, False))
glyph("ClicktoDo", "point at something and act on it", styles=RFA)(lambda n: [arrow_cursor(n), sparkle(*S(n, (3.5, 3.5, 2), (5.5, 5.5, 4)))])
glyph("ClicktoDoOff", "pointing at something does nothing", styles=RFA)(lambda n: [arrow_cursor(n), Part(poly(S(n, [(1.5, 1.5), (4.5, 4.5)], [(1.5, 1.5), (6.5, 6.5)])), name="x0", acc=True, join=("x1",)), Part(poly(S(n, [(4.5, 1.5), (1.5, 4.5)], [(6.5, 1.5), (1.5, 6.5)])), name="x1", acc=True, join=("x0",))])


def three_dots(n, on):
    """Three dots in a row: the first ones are large, the others wait."""
    y = n // 2
    return [Part(circle(x, y, 2), role="solid", name=f"dot{i}") if i < on else sq((x - 1, y - 1, x + 1, y + 1), f"dot{i}", inner=False) for i, x in enumerate(S(n, (3, 8, 13), (3, 10, 17)))]


glyph("StatusConnecting1", "making the connection, first step", styles=RO)(lambda n: three_dots(n, 1))
glyph("StatusConnecting2", "making the connection, second step", styles=RO)(lambda n: three_dots(n, 2))


# The last names of the set: recognition, Narrator, sharing and the tools of the system

def flags(parts, **kw):
    """The same parts with these fields set."""
    for p in parts:
        for k, v in kw.items():
            setattr(p, k, v)
    return parts


glyph("NUIIris", "know a person by the iris of the eye", styles=RFA)(lambda n: [p for p in small_eye(n, *S(n, (8, 1.5, 14.5, 5.5, 1), (10, 1.5, 18.5, 6.5, 2))) if p.name == "lid"] + [Part(circle(n / 2, n / 2, S(n, 2.5, 3.5)), name="iris", inner=True, closed=True, acc=True), Part(circle(n / 2, n / 2, S(n, 1, 2)), role="solid", inner=True, name="pupil")])
glyph("NUIFace", "know a person by the face", styles=RA)(lambda n: [with_acc(p) for p in short_corners(n)] + [sq(q, f"eye{i}", inner=False) for i, q in enumerate(S(n, ((4, 5, 6, 7), (10, 5, 12, 7)), ((5, 6, 7, 8), (13, 6, 15, 8))))] +
    [Part(poly(S(n, [(4.5, 9.5), (6.5, 11.5), (9.5, 11.5), (11.5, 9.5)], [(5.5, 11.5), (8.5, 14.5), (11.5, 14.5), (14.5, 11.5)])), name="mouth")])


def finger(n, y, up=True):
    """A finger with its nail, cut off by the edge of the picture. y: the middle of the line at its tip."""
    x, w, k, h = n / 2, *S(n, (3.5, 2, 2), (4.5, 3, 2))
    turn, s, tip = (lambda v: v) if up else (lambda v: n - v), int(up), y if up else n - y
    skin = lambda foot, o: Path().M(x - w - o, turn(foot)).V(turn(tip + w)).A(w + o, x + w + o, turn(tip + w), sweep=s).V(turn(foot))
    nail = Path().M(x - k, turn(tip + 1.5 + k + h)).V(turn(tip + 1.5 + k)).A(k, x + k, turn(tip + 1.5 + k), sweep=s).V(turn(tip + 1.5 + k + h)).Z()
    return [Part(skin(n - 1.5, 0).s(), name="finger", only="outline"), Part(skin(n - 1, 0.5).Z().s(), role="solid", name="finger", only="filled"), Part(nail.s(), role="solid", name="nail", inner=True)]


def lying(n):
    """A finger that comes from the lower left and rolls over."""
    skin, whole, nail = S(n, ("M1.5 8.5L6.5 3.5A4.2426 4.2426 0 0 1 12.5 9.5L7.5 14.5", "M1 8.29L6.15 3.15A4.7426 4.7426 0 0 1 12.85 9.85L7.71 15H7L1 9Z", "M7 6L8 5A2.1213 2.1213 0 0 1 11 8L10 9Z"),
                             ("M1.5 11.5L9.5 3.5A4.9497 4.9497 0 0 1 16.5 10.5L8.5 18.5", "M1 11.29L9.15 3.15A5.4497 5.4497 0 0 1 16.85 10.85L8.71 19H8L1 12Z", "M9 7L11 5A2.8284 2.8284 0 0 1 15 9L13 11Z"))
    return [Part(skin, name="finger", only="outline"), Part(whole, role="solid", name="finger", only="filled"), Part(nail, role="solid", name="nail", inner=True)]


_reader = lambda n, y: bar_h(1.5, n - 1.5, y, "reader")
glyph("NUIFPStartSlideHand", "put a finger below the reader, to slide it over", styles=RF)(lambda n: [_reader(n, 1.5)] + finger(n, S(n, 4.5, 5.5)))
glyph("NUIFPContinueSlideHand", "slide the finger on, over the reader", styles=RF)(lambda n: finger(n, 1.5) + [bar_h(*q, S(n, 8.5, 10.5), f"reader{i}") for i, q in enumerate(S(n, ((1.5, 2.5), (13.5, 14.5)), ((1.5, 3.5), (16.5, 18.5))))])
glyph("NUIFPRollRightHand", "roll the finger to the right", styles=RF, offcentre=True)(lying)
glyph("NUIFPRollLeftHand", "roll the finger to the left", styles=RF, offcentre=True)(lambda n: flip(lying(n), n))
glyph("NUIFPPressHand", "press a finger on the reader", styles=RF)(lambda n: finger(n, S(n, 12.5, 16.5), up=False) + [_reader(n, n - 1.5)])
glyph("NUIFPPressRepeatHand", "lift the finger and press it again", styles=RF)(lambda n: finger(n, S(n, 9.5, 12.5), up=False) + [_reader(n, n - 1.5)] + [bar_v(x, *S(n, (8.5, 11.5), (11.5, 15.5)), f"lift{i}") for i, x in enumerate((2.5, n - 2.5))])
glyph("NUIFPStartSlideAction", "slide from here: up from a point", styles=RA)(lambda n: flags(pointer(*S(n, (7.5, 9.5, 7.5, 1.5, 4), (9.5, 12.5, 9.5, 1.5, 5)), 0), acc=False) + [sq(S(n, (6, 12, 9, 15), (8, 16, 11, 19)), "start", inner=False, acc=True)])
glyph("NUIFPContinueSlideAction", "slide on: up, and further up", styles=RA)(lambda n: [Part(poly([(1.5, y + k), (n / 2 - 0.5, y), (n - 2.5, y + k)]), name=f"up{i}", acc=not i) for i, (y, k) in enumerate((y, S(n, 6, 8)) for y in S(n, (1.5, 8.5), (1.5, 10.5)))])
glyph("NUIFPRollRightHandAction", "roll to the right", styles=RA, offcentre=True)(lambda n: [Part(S(n, Path().M(1.5, 12.5).V(10).A(5.5, 12.5, 10).V(12.5), Path().M(1.5, 15.5).V(12).A(7, 15.5, 12).V(15.5)).s(), name="arc", join=("tip",)),
    Part(poly(S(n, [(10.5, 10.5), (12.5, 12.5), (14.5, 10.5)], [(12.5, 12.5), (15.5, 15.5), (18.5, 12.5)])), name="tip", acc=True, join=("arc",))])
mirrored("NUIFPRollLeftAction", "NUIFPRollRightHandAction")
glyph("NUIFPPressAction", "press here", styles=RA)(lambda n: [Part(arc(n / 2, n / 2, n / 2 - 1.5, a + 20, a + 70), name=f"ring{a}") for a in (0, 90, 180, 270)] + [Part(circle(n / 2, n / 2, S(n, 3, 4)), role="solid", name="spot", acc=True)])
glyph("NUIFPPressRepeatAction", "press here again", styles=RA)(lambda n: ring_arrow(*S(n, (8, 9, 5.5), (10, 11, 7.5)), 3, True, S(n, 2, 2), run=S(n, 2.5, 3.5)) + [Part(circle(*S(n, (8, 9, 2), (10, 11, 3))), role="solid", name="spot", acc=True)])

glyph("Certificate", "a certificate: a paper with a seal", styles=RFA, offcentre=True)(lambda n: cut_back([bx(S(n, (1.5, 2.5, 14.5, 12.5), (1.5, 2.5, 18.5, 15.5)), "paper"), il(*S(n, (4.5, 11.5, 5.5), (4.5, 15.5, 6.5)), "line0"), il(*S(n, (4.5, 6.5, 8.5), (4.5, 8.5, 10.5)), "line1")],
    [Part(circle(*S(n, (12, 10, 2), (15, 12, 3))), role="solid", name="seal", acc=True, join=("tail0", "tail1")), *(sq(q, f"tail{i}", inner=False, acc=True, join=("seal",)) for i, q in enumerate(S(n, ((10, 11, 11, 15), (13, 11, 14, 15)), ((13, 14, 14, 19), (16, 14, 17, 19)))))]))


def cube(x, y, a, d, **kw):
    """A cube seen from the front, above and the right. (x, y): the top left corner of its front, a: its side, d: its depth."""
    names = ("front", "back", "edge")
    return [Part(poly([(x, y), (x + a, y), (x + a, y + a), (x, y + a)], closed=True), name="front", fill=True, closed=True, join=names, **kw),
            Part(poly([(x, y), (x + d, y - d), (x + a + d, y - d), (x + a + d, y + a - d), (x + a, y + a)]), name="back", join=names, **kw), Part(poly([(x + a, y), (x + a + d, y - d)]), name="edge", join=names, **kw)]


glyph("AdjustHologram", "change a hologram: a cube and its handles", styles=RFA)(lambda n: cube(*S(n, (3.5, 6.5, 6, 3), (4.5, 8.5, 7, 4))) + [sq(q, f"handle{i}", inner=False, acc=True) for i, q in enumerate(S(n, ((1, 1, 3, 3), (13, 13, 15, 15)), ((1, 1, 4, 4), (16, 16, 19, 19))))])
glyph("CubeWithDashedOutline", "a cube in the place that was kept for it", styles=RFA)(lambda n: cube(*S(n, (3.5, 6.5, 6, 3), (4.5, 8.5, 7, 4)), acc=True) + [sq(q, f"dash{i}", inner=False, join=tuple(f"dash{j}" for j in range(16))) for i, q in enumerate(
    b for a in S(n, ((1, 3), (5, 7), (9, 11), (13, 15)), ((1, 4), (6, 9), (11, 14), (16, 19))) for b in ((a[0], 1, a[1], 2), (a[0], n - 2, a[1], n - 1), (1, a[0], 2, a[1]), (n - 2, a[0], n - 1, a[1])))])
glyph("Family", "a family: two adults and a child", styles=RA)(lambda n: [Part(circle(*q), role="solid", name=f"head{i}") for i, q in enumerate(S(n, ((4, 3, 2), (12, 3, 2)), ((5, 4, 3), (15, 4, 3))))] +
    [Part(d.s(), role="solid", name=f"adult{i}") for i, d in enumerate(S(n, (Path().M(1, 13).V(8).A(2, 3, 6).H(4).V(13).Z(), Path().M(15, 13).V(8).A(2, 13, 6, sweep=0).H(12).V(13).Z()), (Path().M(1, 16).V(11).A(3, 4, 8).H(5).V(16).Z(), Path().M(19, 16).V(11).A(3, 16, 8, sweep=0).H(15).V(16).Z())))] +
    [Part(circle(*S(n, (8, 8, 2), (10, 10, 2))), role="solid", name="child", acc=True), Part(S(n, Path().M(5, 15).V(13).A(2, 7, 11).H(9).A(2, 11, 13).V(15).Z(), Path().M(6, 19).V(16).A(3, 9, 13).H(11).A(3, 14, 16).V(19).Z()).s(), role="solid", name="small", acc=True)])
glyph("PLAP", "join the network before you sign in", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Contact", n), nodes(n)))
glyph("Badge", "a badge that was earned", styles=RFA)(lambda n: [Part(circle(*S(n, (8, 5, 3.5), (10, 6, 4.5))), name="medal", fill=True, closed=True), sq(S(n, (7, 4, 9, 6), (9, 5, 11, 7)), "mark"),
    Part(poly(S(n, [(4, 10), (4, 15), (8, 11), (12, 15), (12, 10)], [(5, 12), (5, 19), (10, 14), (15, 19), (15, 12)]), closed=True), role="solid", name="ribbon", acc=True)])
glyph("LowerBrightness", "less light: a sun with short rays", styles=RF)(lambda n: [Part(circle(n / 2, n / 2, S(n, 2.5, 3.5)), name="sun", fill=True, closed=True)] +
    [sq((x, y, x + 2, y + 2), f"ray{i}", inner=False) for i, (x, y) in enumerate(S(n, ((7, 1), (7, 13), (1, 7), (13, 7), (3, 3), (11, 3), (3, 11), (11, 11)), ((9, 1), (9, 17), (1, 9), (17, 9), (3, 3), (15, 3), (3, 15), (15, 15))))])
glyph("PartyLeader", "who leads the party: a person with a crown", styles=RFA)(lambda n: [Part(poly(S(n, [(4, 1), (6, 3), (8, 1), (10, 3), (12, 1), (12, 5), (4, 5)], [(5, 1), (7, 3), (10, 1), (13, 3), (15, 1), (15, 5), (5, 5)]), closed=True), role="solid", name="crown", acc=True),
    Part(circle(*S(n, (8, 8, 1.5), (10, 9, 2.5))), name="head", fill=True, closed=True), Part(S(n, Path().M(2.5, 14.5).A(3, 5.5, 11.5).H(10.5).A(3, 13.5, 14.5).Z(), Path().M(2.5, 18.5).V(17.5).A(4, 6.5, 13.5).H(13.5).A(4, 17.5, 17.5).V(18.5).Z()).s(), name="body", fill=True, closed=True)])
glyph("Calories", "calories: a flame", styles=RFA)(lambda n: [Part(S(n, "M8.5 1.5C8.5 4.5 13.5 5.5 13.5 9.5A5 5 0 0 1 8.5 14.5H7.5A5 5 0 0 1 2.5 9.5C2.5 7.5 3.5 6.5 4.5 5.5C4.5 7 5.5 7.5 6.5 7.5C7.5 5.5 6.5 3.5 8.5 1.5Z", "M10.5 1.5C10.5 5.5 16.5 7.5 16.5 12.5A6 6 0 0 1 10.5 18.5H9.5A6 6 0 0 1 3.5 12.5C3.5 10 4.5 8.5 5.5 7.5C5.5 9 6.5 9.5 7.5 9.5C8.5 7 7.5 4 10.5 1.5Z"), name="flame", fill=True, closed=True),
    Part(S(n, "M8 9L10 11A2 2 0 0 1 8 13A2 2 0 0 1 6 11Z", "M10 11L13 14A3 3 0 0 1 7 14Z"), role="solid", inner=True, acc=True, name="core")])
glyph("Blocked2", "it is stopped: an eight-sided sign", styles=RF)(lambda n: [Part(poly(S(n, [(5.5, 1.5), (10.5, 1.5), (14.5, 5.5), (14.5, 10.5), (10.5, 14.5), (5.5, 14.5), (1.5, 10.5), (1.5, 5.5)], [(6.5, 1.5), (13.5, 1.5), (18.5, 6.5), (18.5, 13.5), (13.5, 18.5), (6.5, 18.5), (1.5, 13.5), (1.5, 6.5)]), closed=True), name="sign", fill=True, closed=True), sq(S(n, (4, 7, 12, 9), (5, 9, 15, 11)), "bar")])


def voice(n, xs, hs, **kw):
    """The bars of a voice: xs, and how far each goes to both sides of the middle."""
    return [bar_v(x, n / 2 - h, n / 2 + h, f"voice{i}", **kw) for i, (x, h) in enumerate(zip(xs, hs))]


def narrator(n, tall=1):
    """A screen that speaks: the picture on it is a voice. tall: how much more room the voice has at 20 px."""
    b, m, xs, hs = S(n, ((1.5, 1.5, 14.5, 10.5), 6, (4.5, 6.5, 9.5, 11.5), (1, 2, 2, 1)), ((1.5, 1.5, 18.5, 13.5), 7.5, (5.5, 8.5, 11.5, 14.5), (1.5 + tall, 2.5 + tall, 2.5 + tall, 1.5 + tall)))
    return [bx(b, "screen", join=("stem",)), sq((n / 2 - 1, b[3], n / 2 + 1, n - 2), "stem", inner=False, join=("screen", "foot")), bar_h(*S(n, (4.5, 11.5), (5.5, 14.5)), n - 1.5, "foot", join=("stem",))] + \
           [Part(Path().M(x, m - h + 0.5).V(m + h - 0.5).s(), name=f"voice{i}", inner=True, acc=True) for i, (x, h) in enumerate(zip(xs, hs))]


glyph("Narrator", "the screen is read aloud", styles=RFA)(narrator)
glyph("NarratorForward", "read on", styles=RFA, offcentre=True)(lambda n: cut_back([p for p in flags(narrator(n, 0), acc=False) if p.name not in ("stem", "foot")], badge(n, "right")))
mirrored("NarratorForwardMirrored", "NarratorForward")
glyph("NarratorApp", "the program that reads the screen aloud", styles=RFA)(lambda n: [frame_(n, "tile")] + flags(voice(n, *S(n, ((4.5, 6.5, 9.5, 11.5), (1.5, 3.5, 3.5, 1.5)), ((5.5, 8.5, 11.5, 14.5), (2.5, 4.5, 4.5, 2.5)))), inner=True, acc=True))
glyph("ActionCenterQuiet", "messages do not disturb", styles=RFA, offcentre=True)(with_badge("ActionCenter", "z"))
glyph("ActionCenterQuietNotification", "a message came, and did not disturb", styles=RFA, offcentre=True)(lambda n: cut_back(flags([bubble(n)], acc=False) + [sq(S(n, (4, 5, 6, 7), (5, 6, 8, 9)), "new")], badge(n, "z")))
glyph("FIDOPasskey", "a passkey: a person and a key", styles=RA, offcentre=True)(lambda n: tiny_person(n, *S(n, (4, 4), (5, 5))) + [Part(circle(*S(n, (12, 5, 2.5), (15, 6, 3.5))), name="bow", closed=True, acc=True, join=("shaft",)), sq(S(n, (11, 7, 13, 15), (14, 9, 16, 19)), "shaft", inner=False, acc=True, join=("bow", "bit0", "bit1"))] +
    [sq(q, f"bit{i}", inner=False, acc=True, join=("shaft",)) for i, q in enumerate(S(n, ((13, 10, 15, 11), (13, 13, 15, 14)), ((16, 12, 19, 13), (16, 16, 19, 17))))])
glyph("VirtualMachineGroup", "a group of virtual computers", styles=RFA)(lambda n: cut_back([bx(S(n, (5.5, 1.5, 14.5, 9.5), (6.5, 1.5, 18.5, 11.5)), "back")], [bx(S(n, (1.5, 5.5, 10.5, 12.5), (1.5, 6.5, 13.5, 15.5)), "front"), play_(S(n, [(5, 7), (8, 9), (5, 11)], [(6, 8), (10, 11), (6, 14)]), acc=True)]) + [bar_h(*S(n, (3.5, 8.5), (4.5, 10.5)), n - 1.5, "foot")])
glyph("Replay", "play it again", styles=RA)(lambda n: ring_arrow(*S(n, (8, 9, 5.5), (10, 11, 7.5)), 3, False, S(n, 2, 2), run=S(n, 2.5, 3.5)) + [flags([play_(S(n, [(7, 7), (10, 9.5), (7, 12)], [(8, 8), (12, 12), (8, 16)]), acc=True)], inner=False)[0]])
glyph("PlayerSettings", "the settings of a player: a controller and a gear", styles=RFA, offcentre=True)(lambda n: cut_back([q for p in raw("Game", n) for q in moved([p], 0, -(2 if p.inner else S(n, 1, 2)))], gear_badge(n)))
glyph("Flow", "work goes from one to the other and back", styles=RFA)(lambda n: [bx(S(n, (1.5, 1.5, 6.5, 6.5), (1.5, 1.5, 7.5, 7.5)), "first", join=("on",)), bx(S(n, (9.5, 9.5, 14.5, 14.5), (12.5, 12.5, 18.5, 18.5)), "second", join=("back",))] +
    [Part(poly(q), name=k, acc=True, join=j) for k, j, q in zip(("on", "back", "head_on", "head_back"), (("first", "head_on"), ("second", "head_back"), ("on",), ("back",)),
        S(n, ([(6.5, 3.5), (12.5, 3.5), (12.5, 7.5)], [(9.5, 12.5), (3.5, 12.5), (3.5, 8.5)], [(10.5, 5.5), (12.5, 7.5), (14.5, 5.5)], [(1.5, 10.5), (3.5, 8.5), (5.5, 10.5)]),
          ([(7.5, 4.5), (15.5, 4.5), (15.5, 10.5)], [(12.5, 15.5), (4.5, 15.5), (4.5, 9.5)], [(12.5, 7.5), (15.5, 10.5), (18.5, 7.5)], [(1.5, 12.5), (4.5, 9.5), (7.5, 12.5)])))])
glyph("PauseDurationVoice", "how long the voice pauses", styles=RA)(lambda n: [bar_v(x, S(n, 7.5, 9.5) - h, S(n, 7.5, 9.5) + h, f"voice{i}") for i, (x, h) in enumerate(S(n, ((1.5, 2), (3.5, 6), (12.5, 6), (14.5, 2)), ((1.5, 3), (4.5, 8), (15.5, 8), (18.5, 3))))] + [bar_h(*S(n, (6.5, 9.5, 7.5), (7.5, 12.5, 9.5)), "rest", acc=True)])
glyph("CRMScheduleReports", "make the reports at a set time", styles=RFA, offcentre=True)(with_badge("AreaChart", "clock"))
glyph("KnowledgeArticle", "an article that explains: a page with a light bulb", styles=RFA)(lambda n: page_parts(n) + [Part(S(n, "M7 11V9.73A2 2 0 1 1 9 9.73V11Z", "M9 14V12.83A3 3 0 1 1 11 12.83V14Z"), role="solid", inner=True, acc=True, name="bulb"), sq(S(n, (7, 12, 9, 13), (9, 15, 11, 16)), "base", acc=True)])
glyph("Relationship", "how two people belong together", styles=RA)(lambda n: flags(tiny_person(n, *S(n, (4, 1), (5, 1))), name="one") + flags(tiny_person(n, *S(n, (12, 1), (15, 1))), name="other") + [Part(poly(S(n, [(3.5, 11.5), (3.5, 14.5), (12.5, 14.5), (12.5, 11.5)], [(4.5, 14.5), (4.5, 18.5), (15.5, 18.5), (15.5, 14.5)]), r={1: 0.5, 2: 0.5}), name="bond", acc=True)])
glyph("PortraitLight", "light on the person in the picture", styles=RA, offcentre=True)(lambda n: tiny_person(n, *S(n, (11, 6), (14, 8))) + [Part(circle(*S(n, (3, 3, 2), (4, 4, 3))), role="solid", name="lamp", acc=True)] +
    [Part(poly(q), name=f"ray{i}", acc=True) for i, q in enumerate(S(n, ([(7.5, 2.5), (9.5, 2.5)], [(2.5, 7.5), (2.5, 9.5)], [(6.5, 6.5), (7.5, 7.5)]), ([(9.5, 3.5), (12.5, 3.5)], [(3.5, 9.5), (3.5, 12.5)], [(7.5, 7.5), (9.5, 9.5)])))])
glyph("BlueLight", "less blue light at night: a sun, half of it dark", styles=RA, offcentre=True)(lambda n: flags(raw("Brightness", n), acc=False) + [Part(S(n, "M8 5.051V9.949A2.5 2.5 0 0 0 8 5.051Z", "M10 6.036V12.964A3.5 3.5 0 0 0 10 6.036Z"), role="solid", name="dark", acc=True, join=("sun",))])
glyph("Connected", "the two are connected: a plug in its socket", styles=RFA, offcentre=True)(lambda n: [bx(S(n, (3.5, 4.5, 7.5, 10.5), (4.5, 5.5, 9.5, 13.5)), "plug", 1.0, join=("cord", "socket")), bx(S(n, (7.5, 2.5, 11.5, 12.5), (9.5, 3.5, 14.5, 15.5)), "socket", acc=True, join=("wire", "plug")), bar_h(1.5, S(n, 3.5, 4.5), S(n, 7.5, 9.5), "cord", join=("plug",)), bar_h(S(n, 11.5, 14.5), n - 1.5, S(n, 7.5, 9.5), "wire", acc=True, join=("socket",)), Part(S(n, "M7.5 4.5V10.5", "M9.5 5.5V13.5"), name="seam", inner=True, join=("plug", "socket"), knock_d=S(n, "M7.5 3.5V11.5", "M9.5 4.5V14.5"))])
glyph("ApplicationGuard", "a program that runs behind a shield", styles=RFA, offcentre=True)(lambda n: cut_back(window(n), badge(n, "shield")))
glyph("ReadOutLoud", "read the text aloud", styles=RA, offcentre=True)(lambda n: [Part(poly(S(n, [(1.5, 14.5), (4.5, 6.5), (7.5, 14.5)], [(1.5, 18.5), (5.5, 7.5), (9.5, 18.5)])), name="legs", join=("bar",)), bar_h(*S(n, (2.6, 6.4, 11.5), (2.9, 8.1, 14.5)), "bar", join=("legs",))] +
    [Part(arc(*S(n, (7.5, 6.5), (9.5, 7.5)), q, -45, 30), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (3, 6), (4, 8)))])
glyph("CtrlSpatialRight", "the control key and to the right", styles=RFA)(lambda n: [frame_(n, "key"), Part(poly(S(n, [(4.5, 5.5), (6.5, 3.5), (8.5, 5.5)], [(5.5, 6.5), (7.5, 4.5), (9.5, 6.5)])), name="ctrl", inner=True)] + flags(pointer(*S(n, (4.5, 10.5, 11.5, 10.5, 2), (5.5, 13.5, 14.5, 13.5, 3)), 0), inner=True))
glyph("CtrlSpatialLeft", "the control key and to the left", styles=RFA)(lambda n: [frame_(n, "key"), Part(poly(S(n, [(7.5, 5.5), (9.5, 3.5), (11.5, 5.5)], [(10.5, 6.5), (12.5, 4.5), (14.5, 6.5)])), name="ctrl", inner=True)] + flags(pointer(*S(n, (11.5, 10.5, 4.5, 10.5, 2), (14.5, 13.5, 5.5, 13.5, 3)), 0), inner=True))
glyph("TaskManagerApp", "the task manager: how busy the computer is", styles=RFA)(lambda n: window(n) + [Part(poly(S(n, [(3.5, 11.5), (6.5, 8.5), (8.5, 10.5), (12.5, 6.5)], [(4.5, 14.5), (8.5, 10.5), (11.5, 13.5), (15.5, 9.5)])), name="load", inner=True, acc=True)])
@glyph("Video360", "a video that looks all around", styles=RA)
def video360(n):
    a, m, b, y, k = S(n, (1.5, 4.5, 7.5, 12.5, 2), (1.5, 5.5, 9.5, 15.5, 3))
    x = S(n, (1.5, 4.5, 6.5, 9.5, 11.5, 14.5), (1.5, 5.5, 7.5, 12.5, 14.5, 18.5))
    e = x[5]
    return [Part(poly([(x[0], a), (x[1], a), (x[1], b), (x[0], b)]), name="three", join=("middle",)), bar_h(x[0] + 1, x[1], m, "middle", join=("three",)), Part(poly([(x[3], a), (x[2], a), (x[2], b), (x[3], b), (x[3], m), (x[2] + 0.5, m)]), name="six"),
            bx((x[4], a, e, b), "nought", fill=False), bar_h(1.5, e, y, "around", acc=True, join=("left", "right"))] + \
           [Part(poly([(p + s * k, y - k), (p, y), (p + s * k, y + k)]), name=q, acc=True, join=("around",)) for q, p, s in (("left", 1.5, 1), ("right", e, -1))]


glyph("GiftboxOpen", "a present that is opened", styles=RFA)(lambda n: [bx(S(n, (2.5, 9.5, 13.5, 14.5), (2.5, 11.5, 17.5, 18.5)), "box"), sq(S(n, (1, 6, 15, 8), (1, 8, 19, 10)), "lid", inner=False, r=0.5, acc=True), sq(S(n, (7, 10, 9, 14), (9, 12, 11, 18)), "ribbon")] +
    [Part(d, role="solid", name=f"bow{i}", join=("bow0", "bow1", "knot")) for i, d in enumerate(S(n, ("M7 2L6 1H4A1 1 0 0 0 3 2V4A1 1 0 0 0 4 5H6L7 4Z", "M9 2L10 1H12A1 1 0 0 1 13 2V4A1 1 0 0 1 12 5H10L9 4Z"), ("M9 3L7 1H5A1 1 0 0 0 4 2V6A1 1 0 0 0 5 7H7L9 5Z", "M11 3L13 1H15A1 1 0 0 1 16 2V6A1 1 0 0 1 15 7H13L11 5Z")))] +
    [sq(S(n, (7, 2, 9, 4), (9, 3, 11, 5)), "knot", inner=False, join=("bow0", "bow1"))])
glyph("ScreenTime", "how long the screen is used: an hourglass on it", styles=RFA)(lambda n: narrator(n)[:3] + [Part(poly(S(n, [(6, 3), (10, 3), (8, 6), (10, 9), (6, 9), (8, 6)], [(7, 4), (13, 4), (10, 7.5), (13, 11), (7, 11), (10, 7.5)]), closed=True), role="solid", inner=True, acc=True, name="glass")])
glyph("Beaker", "a flask: an experiment", styles=RFA)(lambda n: [Part(poly(S(n, [(6.5, 1.5), (6.5, 5.5), (2.5, 12.5), (2.5, 14.5), (13.5, 14.5), (13.5, 12.5), (9.5, 5.5), (9.5, 1.5)], [(7.5, 1.5), (7.5, 7.5), (2.5, 16.5), (2.5, 18.5), (17.5, 18.5), (17.5, 16.5), (12.5, 7.5), (12.5, 1.5)]), r={2: 1, 3: 0.5, 4: 0.5, 5: 1}), name="flask", fill=True, join=("rim",)), bar_h(*S(n, (5.5, 10.5), (6.5, 13.5)), 1.5, "rim", join=("flask",)),
    Part(poly(S(n, [(6, 10), (10, 10), (12, 13), (4, 13)], [(7, 12), (13, 12), (16, 17), (4, 17)]), closed=True), role="solid", inner=True, acc=True, name="liquid")])
glyph("EyeGaze", "point with your eyes: an eye and the pointer", styles=RFA, offcentre=True)(lambda n: cut_back(small_eye(n, *S(n, (6, 1.5, 14.5, 4.5, 2), (7, 1.5, 18.5, 5.5, 3))), [Part(poly(S(n, [(10, 10), (15, 12), (13, 13), (12, 15)], [(12, 12), (19, 14), (16, 16), (14, 19)]), closed=True), role="solid", name="cursor", acc=True)]))
glyph("ExploitProtection", "keep a fault from being used against you", styles=RFA, offcentre=True)(lambda n: cut_back([p for p in flags(raw("Bug", n), acc=False) if p.name != "neck"], badge(n, "shield")))
glyph("ExploitProtectionSettings", "the settings that keep a fault from being used", styles=RFA, offcentre=True)(lambda n: cut_back(raw("Shield", n), gear_badge(n)))
glyph("ActionFramework", "what programs can do for each other: an action in its frame", styles=RA)(lambda n: short_corners(n) + [Part(poly(S(n, [(9, 3), (4, 9), (7, 9), (7, 13), (12, 7), (9, 7)], [(11, 4), (5, 11), (9, 11), (9, 16), (15, 9), (11, 9)]), closed=True), role="solid", name="bolt", acc=True)])
glyph("PassiveAuthentication", "you are known without doing anything", styles=RA, offcentre=True)(lambda n: tiny_person(n, *S(n, (4, 4), (5, 5))) + [Part(arc(*S(n, (5.5, 8), (6.5, 10)), q, -40, 40), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (6, 9), (6, 9, 12)))])
glyph("NearbySharing", "share with a device that is near", styles=RA)(lambda n: flags(pointer(*S(n, (7.5, 14.5, 7.5, 1.5, 2), (9.5, 18.5, 9.5, 1.5, 2)), 0), acc=False) + [Part(arc(n / 2 - 0.5, S(n, 8, 9.5), q, *a), name=f"wave{i}{j}", acc=True) for i, q in enumerate(S(n, (6,), (5, 8))) for j, a in enumerate(((140, 220), (-40, 40)))])
glyph("ClippingTool", "cut a piece out of the screen", styles=RA)(lambda n: [p for p in short_corners(n) if p.name != "c2"] + [bar_h(*S(n, (6.5, 9.5), (7.5, 12.5)), 1.5, "top"), bar_v(1.5, *S(n, (6.5, 9.5), (7.5, 12.5)), "side")] +
    [bar_h(*S(n, (6.5, 14.5, 10.5), (6.5, 18.5, 12.5)), "across", acc=True, join=("down",)), bar_v(*S(n, (10.5, 6.5, 14.5), (12.5, 6.5, 18.5)), "down", acc=True, join=("across",))])
glyph("MicLocationCombo", "the microphone and your location are in use", styles=RFA, offcentre=True)(lambda n: [bx(S(n, (3.5, 1.5, 6.5, 6.5), (4.5, 1.5, 8.5, 9.5)), "capsule", S(n, 1.5, 2)), Part(S(n, Path().M(1.5, 5.5).A(3.5, 8.5, 5.5, sweep=0), Path().M(2, 8.5).A(4.5, 11, 8.5, sweep=0)).s(), name="cradle", join=("stand",))] + [S(n, sq((4, 9, 6, 15), "stand", inner=False, join=("cradle",)), bar_v(6.5, 13.5, 18.5, "stand", join=("cradle",)))] +
    [Part(S(n, "M12 15L9.6 11.8A3 3 0 1 1 14.4 11.8Z", "M15.5 19L12.7 14.6A3.5 3.5 0 1 1 18.3 14.6Z"), role="solid", name="place", acc=True), Part(circle(*S(n, (12, 10, 1), (15.5, 12.5, 1.5))), role="solid", hole=True, name="hole")])
glyph("SpecialEffectSize", "how large the effect is", styles=RA)(lambda n: [flags([sparkle(*S(n, (5.5, 7.5, 4), (6.5, 9.5, 5)))], acc=False)[0]] + [bar_v(S(n, 12.5, 15.5), 1.5, n - 2.5, "size", acc=True, join=("top", "low"))] +
    [Part(poly([(S(n, 12.5, 15.5) - k, y + s * k), (S(n, 12.5, 15.5), y), (S(n, 12.5, 15.5) + k, y + s * k)]), name=m, acc=True, join=("size",)) for m, y, s, k in (("top", 1.5, 1, S(n, 2, 3)), ("low", n - 2.5, -1, S(n, 2, 3)))])
glyph("Sticker2", "a sticker: its corner comes off", styles=RFA)(lambda n: [Part(poly(S(n, [(1.5, 1.5), (14.5, 1.5), (14.5, 9.5), (9.5, 14.5), (1.5, 14.5)], [(1.5, 1.5), (18.5, 1.5), (18.5, 12.5), (12.5, 18.5), (1.5, 18.5)]), closed=True, r={0: 0.5, 1: 0.5, 4: 0.5}), name="paper", fill=True, closed=True, join=("peel",)),
    Part(poly(S(n, [(14.5, 9.5), (9.5, 9.5), (9.5, 14.5)], [(18.5, 12.5), (12.5, 12.5), (12.5, 18.5)])), name="peel", inner=True, acc=True, join=("paper",), knock_d=poly(S(n, [(13.5, 9.5), (9.5, 9.5), (9.5, 13.5)], [(17.5, 12.5), (12.5, 12.5), (12.5, 17.5)])))] + [sq(q, f"eye{i}") for i, q in enumerate(S(n, ((4, 4, 6, 6), (10, 4, 12, 6)), ((5, 5, 7, 7), (13, 5, 15, 7))))])
glyph("MixVolumes", "how loud each program is", styles=RA, offcentre=True)(lambda n: flags(raw("Volume0", n), acc=False) + [bar_v(*S(n, (12.5, 2.5, 13.5), (15.5, 2.5, 17.5)), "way", join=("knob",)), sq(S(n, (11, 5, 14, 7), (14, 6, 17, 9)), "knob", inner=False, acc=True, join=("way",))])
glyph("Agents", "agents that work for you", styles=RFA, offcentre=True)(lambda n: [bx(S(n, (1.5, 7.5, 13.5, 14.5), (1.5, 9.5, 17.5, 18.5)), "head", 1.0), sparkle(*S(n, (7.5, 3.5, 2), (9.5, 4.5, 3)))] + [sq(q, f"eye{i}") for i, q in enumerate(S(n, ((4, 10, 6, 12), (9, 10, 11, 12)), ((4, 12, 7, 15), (12, 12, 15, 15))))])
glyph("Chess", "chess: a rook", styles=RF)(lambda n: [Part(poly(S(n, [(3.5, 1.5), (5.5, 1.5), (5.5, 3.5), (7.5, 3.5), (7.5, 1.5), (8.5, 1.5), (8.5, 3.5), (10.5, 3.5), (10.5, 1.5), (12.5, 1.5), (12.5, 5.5), (10.5, 7.5), (10.5, 11.5), (5.5, 11.5), (5.5, 7.5), (3.5, 5.5)],
    [(3.5, 1.5), (6.5, 1.5), (6.5, 4.5), (8.5, 4.5), (8.5, 1.5), (11.5, 1.5), (11.5, 4.5), (13.5, 4.5), (13.5, 1.5), (16.5, 1.5), (16.5, 6.5), (13.5, 9.5), (13.5, 14.5), (6.5, 14.5), (6.5, 9.5), (3.5, 6.5)]), closed=True), name="rook", fill=True, closed=True, join=("foot",)), Part(poly(S(n, [(3.5, 11.5), (12.5, 11.5), (12.5, 14.5), (3.5, 14.5)], [(3.5, 14.5), (16.5, 14.5), (16.5, 18.5), (3.5, 18.5)]), closed=True, r={2: 0.5, 3: 0.5}), name="foot", fill=True, closed=True, join=("rook",))])
glyph("NoiseCancelation", "noise is taken out: a loud wave becomes a quiet line", styles=RA)(lambda n: [bar_v(x, S(n, 7.5, 9.5) - h, S(n, 7.5, 9.5) + h, f"voice{i}") for i, (x, h) in enumerate(S(n, ((1.5, 2), (3.5, 6), (5.5, 3)), ((1.5, 3), (4.5, 8), (7.5, 4))))] + [bar_h(*S(n, (7.5, 14.5, 7.5), (9.5, 18.5, 9.5)), "quiet", acc=True)])
glyph("NoiseCancelationOff", "noise is not taken out", styles=RA, offcentre=True)(lambda n: cut_back(voice(n, *S(n, ((1.5, 3.5, 5.5, 7.5), (2.5, 6.5, 3.5, 5.5)), ((1.5, 4.5, 7.5, 10.5), (3.5, 8.5, 4.5, 6.5)))), badge(n, "x")))


def one_note(n):
    """One note at the left, solid."""
    return [Part(circle(*S(n, (4, 13, 2), (5, 15, 3))), role="solid", name="note", join=("stem",)), Part(poly(S(n, [(5.5, 13), (5.5, 1.5), (8.5, 4.5)], [(7.5, 15), (7.5, 1.5), (11.5, 5.5)])), name="stem", join=("note", "tip")), sq(S(n, (5, 1, 6, 2), (7, 1, 8, 2)), "tip", inner=False, join=("stem",))]


def note_waves(n):
    return [Part(arc(*S(n, (5.5, 9.5), (7.5, 11.5)), q, -32, 32), name=f"wave{i}", acc=True) for i, q in enumerate(S(n, (5, 8), (6, 10)))]


glyph("MusicSharing", "hear the music together", styles=RA, offcentre=True)(lambda n: one_note(n) + note_waves(n))
glyph("MusicSharingOff", "the music is not shared", styles=RA, offcentre=True)(lambda n: cut_back(one_note(n) + [Part(arc(*S(n, (5.5, 8, 9), (7.5, 10, 11)), -40, 0), name="wave")], badge(n, "x")))
glyph("DeliveryOptimization", "updates also come from computers near you", styles=RFA)(lambda n: [setattr(p, "acc", True) or p for p in pointer(*S(n, (7.5, 1.5, 7.5, 8.5, 3), (9.5, 1.5, 9.5, 11.5, 4)), 0)] + [bx(q, f"pc{i}", join=("net",)) for i, q in enumerate(S(n, ((1.5, 11.5, 4.5, 14.5), (11.5, 11.5, 14.5, 14.5)), ((1.5, 13.5, 6.5, 18.5), (13.5, 13.5, 18.5, 18.5))))] + [bar_h(*S(n, (4.5, 11.5, 12.5), (6.5, 13.5, 15.5)), "net", join=("pc0", "pc1"))])
glyph("EducationIcon", "education, solid in every state", styles=RO)(lambda n: solid(raw("Education", n)))
glyph("LearningTools", "tools that help you read: a book that speaks", styles=RFA)(lambda n: [bx(S(n, (1.5, 2.5, 14.5, 13.5), (1.5, 3.5, 18.5, 16.5)), "book", join=("spine",)), sq(S(n, (7, 3, 9, 13), (9, 4, 11, 16)), "spine", join=("book",))] + [il(*S(n, (3.5, 5.5, y), (4.5, 7.5, y)), f"line{i}") for i, y in enumerate(S(n, (5.5, 7.5, 9.5), (6.5, 9.5, 12.5)))] +
    [Part(Path().M(x, a).V(b).s(), name=f"voice{i}", inner=True, acc=True) for i, (x, a, b) in enumerate(S(n, ((10.5, 6.5, 8.5), (12.5, 5.5, 9.5)), ((13.5, 8.5, 10.5), (15.5, 6.5, 12.5))))])
glyph("SmartScreen", "SmartScreen: the screen is guarded", styles=RFA)(lambda n: narrator(n)[:3] + [Part(S(n, "M5 3H11V6C11 7.5 9.8 8.3 8 9C6.2 8.3 5 7.5 5 6Z", "M6 4H14V7.5C14 9.9 12.4 11.2 10 12C7.6 11.2 6 9.9 6 7.5Z"), role="solid", inner=True, acc=True, name="shield")])
glyph("CopilotVoice", "talk with Copilot", styles=RA, offcentre=True)(lambda n: [bar_v(x, n / 2 - 0.5 - h, n / 2 - 0.5 + h, f"voice{i}") for i, (x, h) in enumerate(S(n, ((1.5, 1), (3.5, 4), (11.5, 4), (13.5, 1)), ((1.5, 2), (3.5, 6), (15.5, 6), (17.5, 2))))] + [sparkle(n / 2 - 0.5, n / 2 - 0.5, S(n, 2, 4))])


def vpn_roaming(n, k):
    """The shield of a VPN and the R of roaming, over five bars that stay below them."""
    xs, hs, stub = S(n, ((1, 4, 7, 10, 13), (2, 3, 4, 5, 6), 1), ((1, 5, 9, 13, 17), (2, 4, 5, 7, 8), 1))
    return [sq((x, n - 1 - (h if i < k else stub), x + 2, n - 1), f"bar{i}", inner=False) for i, (x, h) in enumerate(zip(xs, hs))] + badge(n, "shield", "tl") + flags(moved(badge(n, "roam", "tl"), S(n, 6, 8)), acc=False)


for _k in range(3, 6):
    glyph(f"SignalBarsVPNRoaming{_k}", f"signal strength, {_k} of 5 bars, roaming, over a VPN", styles=RA, offcentre=True)(lambda n, k=_k: vpn_roaming(n, k))
