"""Impossible Symbols drawing library.

A glyph is a list of primitives in 16-unit coordinates, stroke centres on the
half unit. Each primitive renders at any grid N (16 or 20): its parameters are
mapped to the N grid and snapped there, so straight edges land on whole
pixels at both sizes (the 20 px drawing is not a scaled 16 px one).

Flags on a primitive:
  acc    drawn in the accent colour in the Accent style
  fill   filled in the Filled style (its closed area)
  inner  a detail inside a fill shape: a stroke in Regular, cut out in Filled
  hole   always cut out of the shapes before it (status symbols)
  solid  always filled (dots, status discs, carets)
  gap    clears a 1-unit gap around itself in everything drawn before it
"""
import math

GRID = {16: 16, 20: 20}


def _map(v, n):
    return n / 2 + (v - 8) * n / 16


def _half(v):
    return math.floor(v) + 0.5


def _whole(v):
    return float(round(v))


def _fmt(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class Prim:
    def __init__(self, **f):
        self.acc = f.get("acc", False)
        self.fill = f.get("fill", False)
        self.inner = f.get("inner", False)
        self.hole = f.get("hole", False)
        self.solid = f.get("solid", False)
        self.gap = f.get("gap", False)
        self.w = f.get("w", 1)

    def closed(self):
        return False


class Line(Prim):
    def __init__(self, x1, y1, x2, y2, **f):
        super().__init__(**f)
        self.p = (x1, y1, x2, y2)

    def d(self, n):
        x1, y1, x2, y2 = self.p
        sx = _half if (x1 == x2 or y1 == y2) else (lambda v: round(v * 2) / 2)
        a, b = sx(_map(x1, n)), sx(_map(y1, n))
        c, e = sx(_map(x2, n)), sx(_map(y2, n))
        if x1 == x2:
            c = a
        if y1 == y2:
            e = b
        return f"M{_fmt(a)} {_fmt(b)}L{_fmt(c)} {_fmt(e)}"


class Poly(Prim):
    def __init__(self, pts, closed=False, rc=(), free=False, **f):
        super().__init__(**f)
        self.pts, self.cl, self.rc, self.free = pts, closed, rc, free

    def closed(self):
        return self.cl

    def d(self, n):
        out = []
        for x, y in self.pts:
            if self.free:
                out.append((round(_map(x, n) * 4) / 4, round(_map(y, n) * 4) / 4))
            else:
                out.append((_half(_map(x, n)) if x % 1 == 0.5 else round(_map(x, n) * 2) / 2,
                            _half(_map(y, n)) if y % 1 == 0.5 else round(_map(y, n) * 2) / 2))
        rc = range(len(out)) if self.rc is True else self.rc
        if not rc:
            s = "M" + "L".join(f"{_fmt(x)} {_fmt(y)}" for x, y in out)
            return s + ("Z" if self.cl else "")
        m = len(out)
        segs = []
        for i, (x, y) in enumerate(out):
            if i in rc and (self.cl or 0 < i < m - 1):
                px, py = out[i - 1]
                nx, ny = out[(i + 1) % m]
                def unit(ax, ay):
                    ln = math.hypot(ax, ay) or 1
                    return ax / ln, ay / ln
                u1 = unit(px - x, py - y)
                u2 = unit(nx - x, ny - y)
                segs.append(("L", x + u1[0], y + u1[1]))
                segs.append(("Q", x, y, x + u2[0], y + u2[1]))
            else:
                segs.append(("L", x, y))
        first = segs[0]
        s = f"M{_fmt(first[1])} {_fmt(first[2])}"
        for sg in segs[1:] + ([segs[0]] if self.cl and segs[0][0] == "L" else []):
            if sg[0] == "L":
                s += f"L{_fmt(sg[1])} {_fmt(sg[2])}"
            else:
                s += f"Q{_fmt(sg[1])} {_fmt(sg[2])} {_fmt(sg[3])} {_fmt(sg[4])}"
        if self.cl and 0 in rc:
            s += f"L{_fmt(first[1])} {_fmt(first[2])}"
        return s + ("Z" if self.cl else "")


class Rect(Prim):
    """x, y: top-left stroke centre; w, h: centre-to-centre size; r: corner radius."""

    def __init__(self, x, y, w, h, r=1, **f):
        super().__init__(**f)
        self.p = (x, y, w, h, r)

    def closed(self):
        return True

    def d(self, n):
        x, y, w, h, r = self.p
        x0, y0 = _half(_map(x, n)), _half(_map(y, n))
        x1, y1 = _half(_map(x + w, n)), _half(_map(y + h, n))
        r = min(r * (n / 16 if r > 1.5 else 1), (x1 - x0) / 2, (y1 - y0) / 2)
        if r <= 0:
            return f"M{_fmt(x0)} {_fmt(y0)}H{_fmt(x1)}V{_fmt(y1)}H{_fmt(x0)}Z"
        r = _fmt(r)
        rv = float(r)
        return (f"M{_fmt(x0 + rv)} {_fmt(y0)}H{_fmt(x1 - rv)}A{r} {r} 0 0 1 {_fmt(x1)} {_fmt(y0 + rv)}"
                f"V{_fmt(y1 - rv)}A{r} {r} 0 0 1 {_fmt(x1 - rv)} {_fmt(y1)}H{_fmt(x0 + rv)}"
                f"A{r} {r} 0 0 1 {_fmt(x0)} {_fmt(y1 - rv)}V{_fmt(y0 + rv)}A{r} {r} 0 0 1 {_fmt(x0 + rv)} {_fmt(y0)}Z")


class Circle(Prim):
    def __init__(self, cx, cy, r, **f):
        super().__init__(**f)
        self.p = (cx, cy, r)

    def closed(self):
        return True

    def d(self, n):
        cx, cy, r = self.p
        snap = (lambda v: round(v * 2) / 2)
        c, e = snap(_map(cx, n)), snap(_map(cy, n))
        rr = round(r * n / 16 * 2) / 2 if r >= 1.5 else r
        return (f"M{_fmt(c - rr)} {_fmt(e)}A{_fmt(rr)} {_fmt(rr)} 0 1 0 {_fmt(c + rr)} {_fmt(e)}"
                f"A{_fmt(rr)} {_fmt(rr)} 0 1 0 {_fmt(c - rr)} {_fmt(e)}Z")


class Arc(Prim):
    """Angles in degrees, 0 = east, clockwise (screen y down), from a0 to a1."""

    def __init__(self, cx, cy, r, a0, a1, close=False, **f):
        super().__init__(**f)
        self.p = (cx, cy, r, a0, a1)
        self.cl = close

    def closed(self):
        return self.cl

    def d(self, n):
        cx, cy, r, a0, a1 = self.p
        snap = (lambda v: round(v * 2) / 2)
        c, e = snap(_map(cx, n)), snap(_map(cy, n))
        rr = round(r * n / 16 * 2) / 2
        p0 = (c + rr * math.cos(math.radians(a0)), e + rr * math.sin(math.radians(a0)))
        p1 = (c + rr * math.cos(math.radians(a1)), e + rr * math.sin(math.radians(a1)))
        sweep = (a1 - a0) % 360
        large = 1 if sweep > 180 else 0
        return (f"M{_fmt(p0[0])} {_fmt(p0[1])}A{_fmt(rr)} {_fmt(rr)} 0 {large} 1 "
                f"{_fmt(p1[0])} {_fmt(p1[1])}" + ("Z" if self.cl else ""))


class Raw(Prim):
    """A raw 16-unit path in absolute M/L/C/Q/Z commands; scaled and point-snapped."""

    def __init__(self, d, closed=False, **f):
        super().__init__(**f)
        self.src, self.cl = d, closed

    def closed(self):
        return self.cl

    def d(self, n):
        import re
        toks = re.findall(r"[MLCQZ]|-?\d*\.?\d+", self.src)
        out, i, k = [], 0, 0
        for t in toks:
            if t in "MLCQZ":
                out.append(t)
                k = 0
                continue
            v = _map(float(t), n)
            out.append(_fmt(round(v * 4) / 4))
            out.append(" " if k % 2 == 0 else " ")
            k += 1
        return "".join(out).replace(" M", "M").replace(" L", "L").replace(" C", "C").replace(" Q", "Q").replace(" Z", "Z").strip()


# Short constructors -------------------------------------------------------
def L(*a, **f): return Line(*a, **f)
def P(pts, **f): return Poly(pts, **f)
def PC(pts, **f): return Poly(pts, closed=True, **f)
def R(*a, **f): return Rect(*a, **f)
def C(*a, **f): return Circle(*a, **f)
def A(*a, **f): return Arc(*a, **f)
def W(d, **f): return Raw(d, **f)
def DOT(cx, cy, r=1, **f): return Circle(cx, cy, r, solid=True, **f)


# Rendering ----------------------------------------------------------------
LIGHT = {"fg": "#1B1B1B", "acc": "#005FB8", "bg": "#F3F3F3"}
DARK = {"fg": "#FFFFFF", "acc": "#60CDFF", "bg": "#202020"}


def render(prims, n, style, palette=None, ident="g"):
    """SVG markup for one glyph. style: regular | filled | accent.
    With palette None, colours are currentColor and accent layers are marked
    data-layer="accent" (the source form); with a palette, they are painted."""
    fg = palette["fg"] if palette else "currentColor"
    ac = palette["acc"] if palette else "currentColor"
    defs, body = [], []
    groups = [[]]  # elements accumulate; a gap or hole wraps what came before in a mask
    mcount = 0

    def emit(p, extra=""):
        d = p.d(n)
        layer = ' data-layer="accent"' if (style == "accent" and p.acc and not palette) else ""
        col = ac if (style == "accent" and p.acc) else fg
        filled = p.solid or (style == "filled" and p.fill)
        if filled:
            s = f'<path{layer} d="{d}" fill="{col}" stroke="{col}" stroke-width="{p.w}" stroke-linejoin="round"{extra}/>'
        else:
            s = (f'<path{layer} d="{d}" fill="none" stroke="{col}" stroke-width="{p.w}" '
                 f'stroke-linecap="round" stroke-linejoin="round"{extra}/>')
        return s

    for p in prims:
        knock = p.hole or (style == "filled" and p.inner)
        if knock or p.gap:
            mcount += 1
            mid = f"{ident}{n}{style[0]}m{mcount}"
            if knock:
                cut = (f'<path d="{p.d(n)}" fill="none" stroke="#000" stroke-width="{p.w}" '
                       f'stroke-linecap="round" stroke-linejoin="round"/>')
                if p.solid:
                    cut = f'<path d="{p.d(n)}" fill="#000" stroke="#000" stroke-width="{p.w}"/>'
            else:
                fillc = "#000" if (p.closed() or p.solid) else "none"
                cut = (f'<path d="{p.d(n)}" fill="{fillc}" stroke="#000" stroke-width="{p.w + 2}" '
                       f'stroke-linecap="round" stroke-linejoin="round"/>')
            defs.append(f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n}" height="{n}">'
                        f'<rect width="{n}" height="{n}" fill="#fff"/>{cut}</mask>')
            inner = "".join(groups[-1])
            groups[-1] = [f'<g mask="url(#{mid})">{inner}</g>'] if inner else []
            if knock:
                continue
        groups[-1].append(emit(p))
    body = "".join(groups[-1])
    d = f"<defs>{''.join(defs)}</defs>" if defs else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n}" height="{n}">'
            f"{d}{body}</svg>")


def ink_box(prims, n=16):
    """Approximate ink extent from primitive parameters (for the size check)."""
    xs, ys = [], []
    for p in prims:
        if p.hole or p.inner and False:
            continue
        hw = p.w / 2
        if isinstance(p, Line):
            x1, y1, x2, y2 = p.p
            xs += [x1, x2]; ys += [y1, y2]
        elif isinstance(p, Poly):
            xs += [x for x, _ in p.pts]; ys += [y for _, y in p.pts]
        elif isinstance(p, Rect):
            x, y, w, h, _ = p.p
            xs += [x, x + w]; ys += [y, y + h]
        elif isinstance(p, (Circle, Arc)):
            cx, cy, r = p.p[:3]
            xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
        else:
            continue
    if not xs:
        return None
    return min(xs) - 0.5, min(ys) - 0.5, max(xs) + 0.5, max(ys) + 0.5
