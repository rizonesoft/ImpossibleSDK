"""Automated gates for a glyph at one grid size. Each returns a list of defect strings."""
import copy
import math
import re

from PIL import ImageChops

from core import _cmds, flip
from render import svg, raster

HEAD = re.compile(r"^(head|tiphead|dhead|h\d|uh|lh|ah|bh|up|dn|rh)$")
TOK = re.compile(r"[MLHVACZ]|-?\d*\.?\d+(?:e-?\d+)?")


def segments(d):
    """Yield (cmd, x0, y0, x1, y1) for every drawn segment, absolute commands only."""
    t = TOK.findall(d)
    i, x, y, sx, sy, cmd = 0, 0.0, 0.0, 0.0, 0.0, None

    def num():
        nonlocal i
        v = float(t[i]); i += 1
        return v
    while i < len(t):
        if t[i] in "MLHVACZ":
            cmd = t[i]; i += 1
        if cmd == "Z":
            yield ("Z", x, y, sx, sy); x, y = sx, sy; cmd = None; continue
        if cmd == "M":
            x, y = num(), num(); sx, sy = x, y; cmd = "L"; continue
        if cmd == "L":
            nx, ny = num(), num(); yield ("L", x, y, nx, ny); x, y = nx, ny
        elif cmd == "H":
            nx = num(); yield ("L", x, y, nx, y); x = nx
        elif cmd == "V":
            ny = num(); yield ("L", x, y, x, ny); y = ny
        elif cmd == "A":
            r, ry, rot, la, sw, nx, ny = [num() for _ in range(7)]
            yield ("A", x, y, nx, ny); x, y = nx, ny
        elif cmd == "C":
            v = [num() for _ in range(6)]
            yield ("C", x, y, v[4], v[5]); x, y = v[4], v[5]
        else:
            break


def _unit(x, y):
    k = math.hypot(x, y) or 1
    return x / k, y / k


def stroke_ends(d):
    """(x, y, direction in which the stroke runs out) for both ends of every open run of a path."""
    out, run, at = [], [], (0, 0)
    for c, a in [*_cmds(d), ("M", [0, 0])]:
        if c == "M":
            if run:
                out += [(*run[0][0], (-run[0][1][0], -run[0][1][1])), (*run[-1][2], run[-1][3])]
            run, at = [], (a[0], a[1])
        elif c == "Z":
            run = []
        else:
            to = (a[0], at[1]) if c == "H" else (at[0], a[0]) if c == "V" else (a[-2], a[-1])
            if to == at:
                continue
            go = come = _unit(to[0] - at[0], to[1] - at[1])
            if c == "C":
                go = _unit(a[0] - at[0], a[1] - at[1]) if (a[0], a[1]) != at else go
                come = _unit(to[0] - a[2], to[1] - a[3]) if (a[2], a[3]) != to else come
            elif c == "A":
                half = math.asin(min(1, math.hypot(to[0] - at[0], to[1] - at[1]) / 2 / a[0]))
                turn = (math.pi - half if a[3] else half) * (1 if a[4] else -1)
                rot = lambda v, w: (v[0] * math.cos(w) - v[1] * math.sin(w), v[0] * math.sin(w) + v[1] * math.cos(w))
                go, come = rot(go, -turn), rot(come, turn)
            run.append((at, go, to, come))
            at = to
    return out


def head_way(p):
    """The tip of an arrowhead and the way it points, or (None, None) for any other part."""
    if not HEAD.match(p.name or "") or p.role != "stroke" or re.search(r"[ACZ]", p.d):
        return None, None
    arms = [s for s in segments(p.d) if s[0] == "L" and math.hypot(s[3] - s[1], s[4] - s[2]) >= 0.5]
    if len(arms) != 2:
        return None, None
    (_, ax, ay, tx, ty), (_, _, _, bx, by) = arms
    return (tx, ty), _unit(tx - (ax + bx) / 2, ty - (ay + by) / 2)


def ink_pieces(im):
    """The size in dots of each separate piece of ink in a black and white picture."""
    w, h = im.size
    left = {i for i, v in enumerate(im.tobytes()) if v}
    out = []
    while left:
        todo, size = [left.pop()], 0
        while todo:
            i = todo.pop()
            size += 1
            x = i % w
            for j in ((i - 1 if x else -1), (i + 1 if x < w - 1 else -1), i - w, i + w):
                if j in left:
                    left.remove(j)
                    todo.append(j)
        out.append(size)
    return out


def check(name, parts, n, small=False, offcentre=False):
    defects = []
    parts = [p for p in parts if p.only != "filled"]    # Filled-only cut-outs are judged on the card, not by the stroke rules
    # 1. Curves are curves: no run of 3+ short straight segments that turn (a faceted curve).
    for p in parts:
        run = 0
        prev_dir = None
        for s in segments(p.d):
            if s[0] == "L":
                ln = math.hypot(s[3] - s[1], s[4] - s[2])
                dirn = math.atan2(s[4] - s[2], s[3] - s[1]) if ln else prev_dir
                turning = prev_dir is not None and dirn is not None and 0.05 < abs((dirn - prev_dir + math.pi) % (2 * math.pi) - math.pi) < 0.9
                run = run + 1 if (ln < 2.2 and turning) else 0
                prev_dir = dirn
                if run >= 2:
                    defects.append(f"{p.name or 'part'}: a curve drawn as short straight segments")
                    break
            else:
                run, prev_dir = 0, None
    # 2. Straight horizontal/vertical stroke edges land on whole pixels.
    for p in parts:
        if p.role != "stroke":
            continue
        half = (p.w % 2) == 1
        for s in segments(p.d):
            if s[0] != "L":
                continue
            if abs(s[2] - s[4]) < 1e-6 and abs(s[1] - s[3]) >= 1:  # horizontal
                v = s[2]
            elif abs(s[1] - s[3]) < 1e-6 and abs(s[2] - s[4]) >= 1:  # vertical
                v = s[1]
            else:
                continue
            frac = v % 1
            ok = abs(frac - 0.5) < 1e-6 if half else frac < 1e-6
            if not ok:
                defects.append(f"{p.name or 'part'}: straight edge at {v:g} is off the pixel grid")
                break
    # 2a. A 45-degree stroke is crisp only along pixel centres (odd width) or pixel edges (even width).
    for p in parts:
        if p.role != "stroke":
            continue
        odd = (p.w % 2) == 1
        for s in segments(p.d):
            if s[0] != "L":
                continue
            dx, dy = abs(s[3] - s[1]), abs(s[4] - s[2])
            if dx >= 1 and abs(dx - dy) < 1e-6:
                # the line, not its ends, must run through pixel centres (odd width) or corners (even):
                # free ends are carried a little past the last centre by core.crisp_ends
                want = 0.5 if odd else 0.0
                sgn = (1 if (s[3] - s[1]) * (s[4] - s[2]) > 0 else -1)
                xr = math.floor(s[1] - want) + want
                yr = s[2] + sgn * (xr - s[1])
                ok = abs((yr % 1) - want) < 1e-6 or abs((yr % 1) - want) > 1 - 1e-6
                if not ok:
                    defects.append(f"{p.name or 'part'}: 45-degree line {s[1:5]} runs between pixel centres")
                    break
    # 2c. Arrowheads: two equal arms meeting at the tip, each at 45 degrees or on an axis. A head set at the
    # tangent angle of a curve, or with arms of unequal length, renders lopsided and blurred at 16 px.
    for p in parts:
        if not HEAD.match(p.name or "") or re.search(r"[ACZ]", p.d):
            continue                                    # a person's head, a pin head or a note head is not an arrowhead
        segs = [s for s in segments(p.d) if s[0] == "L" and math.hypot(s[3] - s[1], s[4] - s[2]) >= 0.5]   # not the apex dab
        ok = len(segs) == 2
        if ok:
            lens = [math.hypot(s[3] - s[1], s[4] - s[2]) for s in segs]
            ok = abs(lens[0] - lens[1]) < 0.3 and all(
                abs(abs(s[3] - s[1]) - abs(s[4] - s[2])) < 1e-6 or abs(s[3] - s[1]) < 1e-6 or abs(s[4] - s[2]) < 1e-6
                for s in segs)
        if not ok:
            defects.append(f"{p.name}: an arrowhead must be two equal arms at 45 degrees or on an axis")
    # 2d. A head points the way its shaft runs into the tip, also where the shaft is a curve.
    ends = [(p, e) for p in parts if p.role == "stroke" and not p.closed for e in stroke_ends(p.d)]
    for p in parts:
        tip, way = head_way(p)
        if tip is None:
            continue
        runs = [d for q, (x, y, d) in ends if q is not p and math.hypot(x - tip[0], y - tip[1]) < 0.6]
        if runs and all(way[0] * d[0] + way[1] * d[1] < math.cos(math.radians(20)) for d in runs):
            defects.append(f"{p.name}: the arrowhead does not point the way its shaft runs")
    # 2e. A handle joined to a ring starts on the ring; it never pokes through into the opening.
    ring = re.compile(r"^M(-?[\d.]+) (-?[\d.]+)A([\d.]+) \3 0 0 1 (-?[\d.]+) \2A")
    for r in parts:
        m = ring.match(r.d)
        if not m or r.role != "stroke" or r.hole:
            continue
        cx, cy, rad = (float(m[1]) + float(m[4])) / 2, float(m[2]), float(m[3])
        for q, (x, y, d) in ends:
            far = math.hypot(x - cx, y - cy)
            inward = (cx - x) * d[0] + (cy - y) * d[1] > 0.7 * far
            if q is not r and (r.name in q.join or q.name in r.join) and inward and rad - 1.5 < far < rad - 0.15:
                defects.append(f"{q.name or 'stroke'} pokes through {r.name or 'the ring'} into its opening")
    # 2b. Circles: their top, bottom, left and right ink extremes land on whole pixels.
    circ = re.compile(r"^M(-?[\d.]+) (-?[\d.]+)A([\d.]+) ([\d.]+) 0 0 1 (-?[\d.]+) (-?[\d.]+)A")
    for p in parts:
        m = circ.match(p.d)
        if not m:
            continue
        x0, y, r, ry, x1, y1 = map(float, m.groups())
        if abs(r - ry) > 1e-6 or abs(y - y1) > 1e-6 or abs((x1 - x0) / 2 - r) > 1e-6:
            continue
        cx, hw = (x0 + x1) / 2, (0 if p.role == "solid" else p.w / 2)
        ext = [cx - r - hw, cx + r + hw, y - r - hw, y + r + hw]
        if any(abs(v - round(v)) > 1e-6 for v in ext):
            defects.append(f"{p.name or 'circle'}: circle extremes {ext} fall between pixels")
    # 3. Parts do not collide unless joined.
    masks = []
    parts = [p for p in parts if p.only != "filled"]
    for p in parts:
        from render import svg as s1
        if p.hole:                                      # what a hole takes away can no longer overlap a later part
            solid = copy.copy(p)
            solid.hole = False
            cut = raster(s1([solid], n, "regular", {"fg": "#000000", "acc": "#000000", "bg": "#fff"}), n * 8).split()[3]
            masks = [m and ImageChops.subtract(m, cut) for m in masks]
        if p.hole or p.role == "cutout" or (p.gap and p.role != "stroke"):
            masks.append(None); continue
        one = s1([p], n, "regular", {"fg": "#000000", "acc": "#000000", "bg": "#fff"})
        im = raster(one, n * 8).split()[3]
        masks.append(im)
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            a, b = parts[i], parts[j]
            if masks[i] is None or masks[j] is None:
                continue
            if b.name and b.name in a.join or a.name and a.name in b.join:
                continue
            if b.gap or a.gap:
                continue
            ov = sum(1 for x, y in zip(masks[i].getdata(), masks[j].getdata()) if x > 60 and y > 60)
            if ov > 12:
                defects.append(f"{a.name or i} and {b.name or j} overlap with no gap")
    # 3b. No loose specks: what a cut-back leaves behind is a shape or nothing.
    big = raster(svg(parts, n, "regular", {"fg": "#000000", "acc": "#000000", "bg": "#fff"}), n * 8).split()[3].point(lambda v: 255 if v > 100 else 0)
    for size in ink_pieces(big):
        if 2 < size < 32:                               # one or two dots are rounding; half a pixel, at 8 x 8 dots to the pixel
            defects.append(f"a loose speck of {size / 64:.2f} px")
    # 4/5. Ink box: centred and filling the box.
    im = raster(svg(parts, n, "regular", {"fg": "#000000", "acc": "#000000", "bg": "#fff"}), n).split()[3]
    bbox = im.point(lambda v: 255 if v > 40 else 0).getbbox()
    if bbox:
        l, t, r, b = bbox
        w, h = r - l, b - t
        if not offcentre and (abs(l - (n - r)) > 1 or abs(t - (n - b)) > 1):
            defects.append(f"ink box {bbox} is off centre on the {n} grid")
        if not small and max(w, h) < n - 3:
            defects.append(f"ink spans {max(w, h)} of {n} px; the longer side must reach {n - 2}")
    return defects


def gate(name, glyphs):
    """Every defect of one glyph at 16 and 20. A Mirrored glyph is its base flipped, so it is held to exactly that."""
    g, out = glyphs[name], []
    base = g.get("mirror_of")
    for n in (16, 20):
        if "accent" in g["styles"] and not any(p.acc and not p.hole for p in g["fn"](n)):
            out.append(f"{n}px: its Accent style has no part in the accent colour")
        if base is None:
            out += [f"{n}px: {d}" for d in check(name, g["fn"](n), n, g["small"], g["offcentre"])]
            continue
        want = flip(glyphs[base]["fn"](n), n)
        if g["styles"] != glyphs[base]["styles"]:
            out.append(f"{n}px: its styles are not those of {base}")
        out += [f"{n}px: {st} is not {base} flipped" for st in g["styles"] if svg(g["fn"](n), n, st) != svg(want, n, st)]
    return out
