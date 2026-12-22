"""Cut a symbol back beside a small mark or a strike-through line, so the two stand 1 px apart.

An outline is shortened along its own path and keeps its round end; a straight run stops on a pixel centre, so its last
pixel is solid. A solid ground is cut around the mark as a whole, so no sliver is left between its arms. Inner lines and dots keep a further whole pixel of
ground, so that in the Filled style none opens into the cut. What would be left as a scrap goes.
"""
import copy
import math

from core import Part, _cmds, circle, fmt, rrect

GAP = 1.0          # clear space between the ink of the symbol and the ink of the mark
CURVE = 0.4        # a curve ends this much further off: its last pixels are grey, and a whole pixel stays clear all the same
SLACK = 0.18       # a straight end on a pixel centre may stand this much nearer than the full gap: beside a diagonal it is 0.17
STEP = 0.1


def _prims(d):
    """The subpaths of a path: [(closed, [primitive])], each primitive a line, an upright arc or a cubic."""
    out, cur, start = [], (0.0, 0.0), (0.0, 0.0)
    for c, a in _cmds(d):
        if c == "M":
            cur = start = (a[0], a[1])
            out.append([False, []])
            continue
        if c == "Z":
            if math.dist(cur, start) > 1e-6:
                out[-1][1].append(("L", cur, start))
            out[-1][0], cur = True, start
            continue
        if c in "LHV":
            end = {"L": lambda: (a[0], a[1]), "H": lambda: (a[0], cur[1]), "V": lambda: (cur[0], a[0])}[c]()
            prim = ("L", cur, end)
        elif c == "A":
            if a[2]:
                raise ValueError("a turned ellipse cannot be cut back")
            end = (a[5], a[6])
            prim = ("A", cur, end, _centre(cur, a))
        else:
            end = (a[4], a[5])
            prim = ("C", cur, end, ((a[0], a[1]), (a[2], a[3])))
        if math.dist(cur, end) > 1e-9 or c == "C":
            out[-1][1].append(prim)
        cur = end
    return out


def _centre(p, a):
    """(cx, cy, r, start angle, sweep angle, height over width) of an upright SVG arc command from p."""
    flat = a[1] / a[0]
    p = p[0], p[1] / flat
    r, large, sweep, q = a[0], int(a[3]), int(a[4]), (a[5], a[6] / flat)
    mx, my, dx, dy = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (q[0] - p[0]) / 2, (q[1] - p[1]) / 2
    h2 = max(dx * dx + dy * dy, 1e-12)
    r = max(r, math.sqrt(h2))
    k = math.sqrt(max(r * r - h2, 0.0) / h2) * (-1 if large == sweep else 1)
    cx, cy = mx - k * dy, my + k * dx
    t0, t1 = math.atan2(p[1] - cy, p[0] - cx), math.atan2(q[1] - cy, q[0] - cx)
    turn = (t1 - t0) % (2 * math.pi) if sweep else -((t0 - t1) % (2 * math.pi))
    return cx, cy * flat, r, t0, turn, flat


def _at(prim, t):
    kind, p, q = prim[:3]
    if kind == "L":
        return p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
    if kind == "A":
        cx, cy, r, t0, turn, flat = prim[3]
        return cx + r * math.cos(t0 + turn * t), cy + flat * r * math.sin(t0 + turn * t)
    (a, b), u = prim[3], 1 - t
    return tuple(u ** 3 * p[i] + 3 * u * u * t * a[i] + 3 * u * t * t * b[i] + t ** 3 * q[i] for i in (0, 1))


def _length(prim):
    pts = [_at(prim, i / 16) for i in range(17)]
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _sub(prim, t0, t1):
    """The part of a primitive between two parameters."""
    a, b = _at(prim, t0), _at(prim, t1)
    if prim[0] == "L":
        return "L", a, b
    if prim[0] == "A":
        cx, cy, r, s, turn, flat = prim[3]
        return "A", a, b, (cx, cy, r, s + turn * t0, turn * (t1 - t0), flat)
    p0, (p1, p2), p3 = prim[1], prim[3], prim[2]

    def split(p0, p1, p2, p3, t):
        m = lambda u, v: (u[0] + (v[0] - u[0]) * t, u[1] + (v[1] - u[1]) * t)
        ab, bc, cd = m(p0, p1), m(p1, p2), m(p2, p3)
        abc, bcd = m(ab, bc), m(bc, cd)
        mid = m(abc, bcd)
        return (p0, ab, abc, mid), (mid, bcd, cd, p3)
    left = split(p0, p1, p2, p3, t1)[0]
    c = split(*left, t0 / t1)[1] if t0 > 0 else left
    return "C", c[0], c[3], (c[1], c[2])


def _path(run):
    x, y = run[0][1]
    out = [f"M{fmt(x)} {fmt(y)}"]
    for prim in run:
        end = f"{fmt(prim[2][0])} {fmt(prim[2][1])}"
        if prim[0] == "L":
            out.append("L" + end)
        elif prim[0] == "A":
            _, _, r, _, turn, flat = prim[3]
            out.append(f"A{fmt(r)} {fmt(r * flat)} 0 {int(abs(turn) > math.pi)} {int(turn > 0)} {end}")
        else:
            (a, b) = prim[3]
            out.append(f"C{fmt(a[0])} {fmt(a[1])} {fmt(b[0])} {fmt(b[1])} {end}")
    return "".join(out)


class Ink:
    """The ink of the marks, to measure a distance from."""

    def __init__(self, marks):
        self.dots, self.solid = [], []
        for p in marks:
            half = 0.0 if p.role == "solid" else p.w / 2
            for closed, run in _prims(p.d):
                pts = []
                for prim in run:
                    k = max(1, math.ceil(_length(prim) / STEP))
                    pts += [_at(prim, i / k) for i in range(k + 1)]
                self.dots += [(x, y, half) for x, y in pts]
                if p.role == "solid":
                    self.solid.append(pts)
        self.groups = []                            # neighbouring dots with the circle round them, so that away() measures only the near ones
        for i in range(0, len(self.dots), 12):
            dots = self.dots[i:i + 12]
            cx, cy = sum(d[0] for d in dots) / len(dots), sum(d[1] for d in dots) / len(dots)
            self.groups.append((cx, cy, max(math.hypot(px - cx, py - cy) + h for px, py, h in dots), dots))

    def away(self, x, y):
        for pts in self.solid:
            inside = False
            for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
                if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                    inside = not inside
            if inside:
                return -1.0
        best = math.inf
        for bound, dots in sorted((math.hypot(cx - x, cy - y) - reach, dots) for cx, cy, reach, dots in self.groups):
            if bound > best:
                break
            best = min(best, min(math.hypot(px - x, py - y) - h for px, py, h in dots))
        return best


class Box:
    """A box of whole pixels around the marks, open to the edge of the grid on the side where they stand. An outline cut
    back to it ends where the Filled ground ends, so the styles keep one silhouette."""

    def __init__(self, ink):
        self.lo, self.hi = [], []
        for i in (0, 1):
            a, b = min(d[i] - d[2] for d in ink.dots), max(d[i] + d[2] for d in ink.dots)
            late = (a + b) / 2 > 8
            self.lo.append(math.floor(a + 0.3) if late else -9)
            self.hi.append(29 if late else math.ceil(b - 0.3))

    def swallow(self, part):
        """Open the box over what would be left of a solid part as a ledge under 2 px high or wide."""
        for i, vs in enumerate(zip(*_points(part.d))):
            if self.lo[i] > 0 and self.lo[i] - GAP - (min(vs) - 0.5) < 2:
                self.lo[i] = -9

    def away(self, x, y):
        dx, dy = (max(lo - v, v - hi) for v, lo, hi in zip((x, y), self.lo, self.hi))
        return math.hypot(max(dx, 0.0), max(dy, 0.0)) if max(dx, dy) > 0 else max(dx, dy)

    def ground(self):
        return rrect(self.lo[0] - GAP, self.lo[1] - GAP, self.hi[0] + GAP, self.hi[1] + GAP, 0)


def _on_pixels(prim):
    """Whether a line runs along pixel centres, straight or at 45 degrees, so that its end can stand on one."""
    if prim[0] != "L":
        return False
    (x, y), (u, v) = prim[1:3]
    half = lambda w: abs(w % 1 - 0.5) < 1e-6
    if abs(x - u) < 1e-6 or abs(y - v) < 1e-6:
        return half(x if abs(x - u) < 1e-6 else y)
    return abs(abs(x - u) - abs(y - v)) < 1e-6 and abs((x - y) % 1) < 1e-6 or abs(abs(x - u) - abs(y - v)) < 1e-6 and abs((x + y) % 1) < 1e-6


def _kept(prim, ink, need, curve=CURVE, slack=SLACK):
    """The stretches of a primitive that stand at least `need` from the ink, as parameter pairs."""
    n = max(2, math.ceil(_length(prim) / STEP))
    if _on_pixels(prim):
        (x, y), (u, v) = prim[1:3]
        axis = 0 if abs(u - x) > 1e-6 else 1
        a, b = (x, u) if axis == 0 else (y, v)
        lo, hi = min(a, b), max(a, b)
        stops = sorted({a, b} | {i + 0.5 for i in range(math.floor(lo) - 1, math.ceil(hi) + 1) if lo < i + 0.5 < hi}, reverse=a > b)
        ts, need = [(s - a) / (b - a) for s in stops], need - slack
    else:
        ts, need = [i / n for i in range(n + 1)], need + curve
    ok = [ink.away(*_at(prim, t)) >= need - 1e-6 for t in ts]
    out, i = [], 0
    while i < len(ts):
        if not ok[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(ts) and ok[j + 1]:
            j += 1
        a, b = ts[i], ts[j]
        if not _on_pixels(prim):                    # refine a curve's end between two samples
            for side in (0, 1):
                good, bad = (a, ts[i - 1]) if side == 0 and i else (b, ts[j + 1]) if side and j + 1 < len(ts) else (None, None)
                if good is not None:
                    for _ in range(12):
                        m = (good + bad) / 2
                        good, bad = (m, bad) if ink.away(*_at(prim, m)) >= need else (good, m)
                    a, b = (good, b) if side == 0 else (a, good)
            if prim[0] == "L":
                b = _solid_end(prim, a, b) if j + 1 < len(ts) else b
                a = _solid_end(prim, b, a) if i else a
        if b > a:
            out.append((a, b))
        i = j + 1
    return out


def _solid_end(prim, a, b):
    """The end `b` of a cut slanting line drawn from `a`, moved back by two pixels at most to where its last pixel is inked
    best: where the line runs through a pixel centre, or closest to one."""
    (x, y), (u, v) = prim[1:3]
    axis = 0 if abs(u - x) >= abs(v - y) else 1
    p, q, s = _at(prim, a)[axis], _at(prim, b)[axis], prim[1][axis]
    way, run = (1 if q > p else -1), prim[2][axis] - prim[1][axis]
    first = (math.floor(q - 0.5) if way > 0 else math.ceil(q - 0.5)) + 0.5
    best = [(round(abs(_at(prim, t)[1 - axis] % 1 - 0.5), 2), i, t) for i in range(3) for t in [(first - way * i - s) / run] if (t - a) * (b - a) > 0]
    return min(best)[2] if best else b


def _square_off(run, ends=()):
    """A run without the stump of a corner at either end, where a straight stretch follows that can stop on a pixel centre.
    A straight stretch whose corner is gone altogether stops on one too; `ends` are the path's own ends, which stay."""
    for _ in (0, 1):
        if run[-1][0] == "L" and _length(run[-1]) > 1 and _on_pixels(run[-1]) and all(math.dist(run[-1][2], e) > 1e-6 for e in ends):
            (x, y), (u, v) = run[-1][1:3]
            back = lambda a, b: b if a == b else (math.floor(b - 0.5 + 1e-6) + 0.5 if b > a else math.ceil(b - 0.5 - 1e-6) + 0.5)
            run = run[:-1] + [("L", (x, y), (back(x, u), back(y, v)))]
        while len(run) > 1 and run[-1][0] != "L" and _length(run[-1]) < 1.5 and _on_pixels(run[-2]):
            (x, y), (u, v) = run[-2][1:3]
            snap = lambda a, b: b if a == b else (math.floor(b - 0.5) + 0.5 if b > a else math.ceil(b - 0.5) + 0.5)
            run = run[:-2] + [("L", (x, y), (snap(x, u), snap(y, v)))]
        run = [_back(p) for p in run[::-1]]
    return run


def _back(prim):
    """A primitive drawn the other way."""
    if prim[0] == "L":
        return "L", prim[2], prim[1]
    if prim[0] == "A":
        cx, cy, r, t0, turn, flat = prim[3]
        return "A", prim[2], prim[1], (cx, cy, r, t0 + turn, -turn, flat)
    return "C", prim[2], prim[1], prim[3][::-1]


def _no_stump(run, ends):
    """A run without what is left of a turn at either end: after a slanting line, the start of the next one reads as a hook.
    `ends` are the path's own ends, which stay."""
    for _ in (0, 1):
        last = max((i for i, q in enumerate(run) if q[0] == "L" and not _on_pixels(q) and _length(q) >= 2), default=len(run) - 1)
        if sum(map(_length, run[last + 1:])) < 2 and all(math.dist(run[-1][2], e) > 1e-6 for e in ends):
            run = run[:last + 1]
        run = [_back(p) for p in run[::-1]]
    return run


def _no_hook(run, ends):
    """A run without the short start of a slanting line at either end: up to 1.5 px of it after a corner reads as a hook.
    `ends` are the path's own ends, which stay."""
    for _ in (0, 1):
        q = run[-1]
        last = max((i for i, p in enumerate(run[:-1]) if p[0] == "L"), default=None)
        if q[0] == "L" and not _on_pixels(q) and _length(q) < 1.5 and last is not None and all(math.dist(q[2], e) > 1e-6 for e in ends):
            if sum(map(_length, run[last + 1:-1])) < 2:              # a corner, not a round side
                run = run[:last + 1]
        run = [_back(p) for p in run[::-1]]
    return run


def trim(d, ink, need, scrap, curve=CURVE, slack=SLACK, tidy=False):
    """The path without what stands nearer than `need` to the ink. Runs shorter than `scrap` go; an untouched one stays as it was."""
    out, touched = [], False
    for closed, prims in _prims(d):
        runs, whole = [], True
        for prim in prims:
            kept = _kept(prim, ink, need, curve, slack)
            if kept != [(0.0, 1.0)]:
                whole = False
            for a, b in kept:
                piece = _sub(prim, a, b) if (a, b) != (0.0, 1.0) else prim
                if a == 0.0 and runs and math.dist(runs[-1][-1][2], piece[1]) < 1e-6:
                    runs[-1].append(piece)
                else:
                    runs.append([piece])
        if whole:
            out.append(_path(prims) + ("Z" if closed else ""))
            continue
        touched = True
        if closed and len(runs) > 1 and math.dist(runs[-1][-1][2], runs[0][0][1]) < 1e-6:
            runs[0] = runs.pop() + runs[0]
        ends = () if closed else (prims[0][1], prims[-1][2])
        runs = [_square_off(r, ends) for r in runs]
        runs = [_no_stump(r, ends) for r in runs] if tidy else runs
        runs = [_no_hook(r, ends) for r in runs]
        out += [_path(r) for r in runs if sum(map(_length, r)) >= scrap - 1e-6]
    return "".join(out) if touched else d


def _points(d):
    return [_at(prim, i / 16) for _, run in _prims(d) for prim in run for i in range(17)]


def _small(d):
    """Whether a path is one closed shape too small to lose a piece."""
    xs, ys = zip(*_points(d))
    return d.rstrip().endswith("Z") and max(max(xs) - min(xs), max(ys) - min(ys)) <= 5


def _middle(p):
    pts = _points(p.d)
    return (sum(q[i] for q in pts) / len(pts) for i in (0, 1))


def cut_back(parts, marks, scrap=3.0, curve=CURVE, tidy=False):
    """The symbol made of `parts`, cut back beside `marks`, and then the marks themselves. A part that the marks do not
    touch stays whole. tidy: nothing of the ground is left in the corner beyond a mark that is cut along its outline, up to
    the edge of a pixel, in every style alike; a mark may then have several outlines, a cog is cut in a circle, and a line
    stops the whole gap away from the mark."""
    ink, slack = Ink(marks), 0.0 if tidy else SLACK
    ring = next((m for m in marks if m.name in ("disc", "shield", "face", "lens", "cut round")), None)      # cut along its outline
    line = next((m for m in marks if m.name == "slash"), None)                                 # cut along the line
    cog = next((m for m in marks if m.name == "cog"), None) if tidy else None
    if cog:                                                          # the circle that its teeth reach, the slanting ones too
        x, y = _middle(cog)
        ring = Part(circle(x, y, max(math.dist((x, y), q) for m in marks if m is not cog for q in _points(m.d)) - 0.05), role="solid", name="cog")
        ink = Ink([ring])
    if tidy and ring and not ring.corner:
        x, y = _middle(ring)
        k = 0 if ring.name == "cut round" else 1                     # a round mark keeps the ground up to its middle
        ring.corner = rrect(math.floor(x) + k, math.floor(y) + k, 29, 29, 0)
    if tidy and ring and ring.corner:                                # what stood beyond the mark goes in the outline as well
        ink = Ink([*([ring] if cog else marks), Part(ring.corner, role="solid")])
    edge = ink if ring or line else Box(ink)                         # anything else is cut square
    under, over, clear, grounds, solids = [], [], [], [], False
    last = under                                                # where the ground of an inner part stands
    for p in parts:
        p = copy.copy(p)
        if p.hole:
            last.append(p)
        elif p.inner and (p.role == "solid" or _small(p.d)):
            half = 0.0 if p.role == "solid" else p.w / 2
            if min(edge.away(x, y) for x, y in _points(p.d)) - half >= 2 * GAP - SLACK:
                last.append(p)                                  # a dot is whole or not there
        elif p.inner and p.knock_solid:                         # an opening in the Filled ground stays whole
            whole = copy.copy(p)
            whole.only, p.only, p.inner = "filled", "outline", False
            p.d = trim(p.d, edge, GAP + p.w / 2, scrap, curve, slack, tidy)
            last += [whole] + ([p] if p.d else [])
        elif p.inner:
            if p.short:                                         # its cut in the Filled ground ends as early
                p.knock_d = trim(p.knock_d, edge, 2 * GAP + p.knock_w / 2, 0, curve, slack, tidy)
            p.d = trim(p.d, edge, 2 * GAP + p.w / 2, scrap, curve, slack, tidy)
            last += [p] if p.d else []
        elif p.role == "solid":
            near = min(ink.away(x, y) for x, y in _points(p.d)) < GAP - 1e-6
            solids, last = solids or near, under if near else clear
            last.append(p)
        elif trim(p.d, ink, GAP + p.w / 2, scrap, curve, slack, tidy) == p.d:
            last = clear
            last.append(p)
        else:
            last, own = under, edge
            if p.fill:
                if isinstance(edge, Box):
                    own = copy.deepcopy(edge)
                    own.swallow(p)
                    grounds.append(Part(own.ground(), role="solid", hole=True, name="ground", only="filled"))
                ground = copy.copy(p)
                ground.only = "filled"
                under.append(ground)
                p.only, p.fill = "outline", False
            p.d, p.closed = trim(p.d, own, GAP + p.w / 2, scrap, curve, slack, tidy), False
            over += [p] if p.d else []
    only = None if solids else "filled"
    if line:
        w = line.w + 2 * GAP + 0.4
        grounds = [Part(line.d, w=w, knock_w=w, hole=True, name="ground", only=only)]
    elif ring:
        w = 2 * GAP + (ring.w if ring.role == "stroke" else 0)
        rings = [m for m in marks if m.name == ring.name] if tidy and not cog else [ring]
        grounds = [Part(r.d, w=w, knock_w=w, hole=True, knock_solid=True, closed=True, name="ground", only=only) for r in rings]
        x, y = _middle(ring)
        if tidy:                                                # a gap wider than the corner, as the outline stops there
            grounds.append(Part(ring.corner, w=2 * GAP, knock_w=2 * GAP, hole=True, knock_solid=True, closed=True, name="corner", only=only))
        elif x > 8 and y > 8:                                   # no sliver of ground in the corner beyond a round mark
            grounds.append(Part(rrect(x, y, 29, 29, 0), role="solid", hole=True, name="corner", only=only))
    elif solids or not grounds:
        grounds.append(Part(edge.ground(), role="solid", hole=True, name="ground", only=only))
    return under + grounds + over + clear + marks
