#!/usr/bin/env python3
"""Compile Impossible Symbols (icons/source/glyphs2.py + manifest.json + legacy-aliases.json)
into freestanding portable C tables ui/icon_data.h and ui/icon_data.c.

Usage:
  python3 tools/winui/icons.py          # regenerate ui/icon_data.{h,c}, and ui/icon_more_data.{h,c} from icons/source/more.py
  python3 tools/winui/icons.py --check  # exit non-zero if ui/icon_data.{h,c} or manifest mirror flags drifted
"""
from __future__ import annotations

import math
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ICONS_DIR = ROOT / "icons"
ICONS_SRC = ICONS_DIR / "source"
OUT_H = ROOT / "ui" / "icon_data.h"
OUT_C = ROOT / "ui" / "icon_data.c"
OUT_MORE_H = ROOT / "ui" / "icon_more_data.h"
OUT_MORE_C = ROOT / "ui" / "icon_more_data.c"

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ICONS_SRC))

import export as icon_export
import fluent as icon_fluent
import glyphs2 as icon_glyphs
import more as icon_more
import segoe
import templates as tpl_mod
from icon_names import PINNED_ENUM_SLOTS, enum_name, upper_snake
from publish import PublishError, publish


STYLE_ORDER = ("regular", "filled", "accent")
GRID_ORDER = (16, 20)

OP_FILL = 0
OP_STROKE = 1
OP_FILL_STROKE = 2
OP_CUT_FILL = 3
OP_CUT_STROKE = 4
OP_CUT_FILL_STROKE = 5

FLAG_ACCENT = 0x10
FLAG_CLOSED = 0x20

# Path operations the decoder in ui/icon.c knows (im_path_cmd values), and the coordinates each one stores.
SEG_FIELDS = {0: ("x1", "y1"), 1: ("x1", "y1"), 2: ("x1", "y1", "x2", "y2"),
              3: ("x1", "y1", "x2", "y2", "x3", "y3"), 5: ()}
MAX_INDEX = 0x10000
MAX_COORDS = 0x8000     # what a reference of one or two bytes can name
ID_LIMIT = 0xFFFF       # IM_ICON_ID_LIMIT, which no symbol has


class PathPool:
    """The compiled paths, stored once each: one byte per operation and an index per coordinate into a pool of exact 16.16
    values. pack() sorts the pool by use, so that the 128 values which stand in half of all places take one byte there and
    the others two. Nothing is rounded, so decode() returns the segments that went in. Few shapes differ in their
    operations, so paths share those too: a sequence that already stands somewhere is not stored again."""

    def __init__(self) -> None:
        self.ops: list[int] = []
        self.refs: list[int] = []
        self.coords: list[int] = []
        self.paths: list[tuple[int, int, int]] = []     # ref_start, op_start, seg_count
        self.packed = False     # refs holds indexes, one for each coordinate; after pack() it holds bytes
        self._coord_index: dict[int, int] = {}
        self._path_index: dict[tuple, int] = {}
        self._ops_index: dict[tuple, int] = {}

    def _ops_at(self, ops: tuple, where: str) -> int:
        at = self._ops_index.get(ops)
        if at is None:
            at = bytes(self.ops).find(bytes(ops))
            if at < 0:
                at = len(self.ops)
                self.ops.extend(ops)
            if at >= MAX_INDEX:
                raise RuntimeError(f"{where}: more than {MAX_INDEX} operations; 16 bits cannot say where one stands")
            self._ops_index[ops] = at
        return at

    def _coord(self, value: int, where: str) -> int:
        i = self._coord_index.get(value)
        if i is None:
            i = len(self.coords)
            if i >= MAX_COORDS:
                raise RuntimeError(f"{where}: more than {MAX_COORDS} different coordinates; the 15 bits of a reference cannot name them")
            self.coords.append(value)
            self._coord_index[value] = i
        return i

    def add(self, segs: list[dict], where: str) -> int:
        ops, values = [], []
        for seg in segs:
            if seg["cmd"] not in SEG_FIELDS:
                raise RuntimeError(f"{where}: path operation {seg['cmd']} is not one ui/icon.c can decode")
            ops.append(seg["cmd"])
            values.extend(seg[f] for f in SEG_FIELDS[seg["cmd"]])
        key = (tuple(ops), tuple(values))
        i = self._path_index.get(key)
        if i is None:
            i = len(self.paths)
            if i >= MAX_INDEX:
                raise RuntimeError(f"{where}: more than {MAX_INDEX} different paths; a 16-bit index cannot name them")
            if len(ops) >= MAX_INDEX:
                raise RuntimeError(f"{where}: a path of {len(ops)} segments is too long")
            self.paths.append((len(self.refs), self._ops_at(key[0], where), len(ops)))
            self.refs.extend(self._coord(v, where) for v in values)
            self._path_index[key] = i
        return i

    def pack(self) -> None:
        """Sorts the coordinates by how often they are used, the first met first among equals, and writes each reference as
        one byte below 0x80, or as two, the first of them with the high bit and the upper seven bits of the index."""
        used = Counter(self.refs)
        order = sorted(range(len(self.coords)), key=lambda i: (-used[i], i))
        place = {old: new for new, old in enumerate(order)}
        packed, at = [], {}
        for n, ref in enumerate(self.refs):
            at[n] = len(packed)
            new = place[ref]
            packed.extend((new,) if new < 0x80 else (0x80 | new >> 8, new & 0xFF))
        at[len(self.refs)] = len(packed)
        self.paths = [(at[ref], op, count) for ref, op, count in self.paths]
        self.coords, self.refs, self.packed = [self.coords[i] for i in order], packed, True

    def decode(self, i: int) -> list[tuple]:
        """The segments of one path as (operation, coordinate, ...), read as ui/icon.c reads them."""
        ref, op, count = self.paths[i]
        out = []
        for cmd in self.ops[op:op + count]:
            values = []
            for _ in SEG_FIELDS[cmd]:
                index = self.refs[ref]
                ref += 1
                if self.packed and index >= 0x80:
                    index = (index & 0x7F) << 8 | self.refs[ref]
                    ref += 1
                values.append(self.coords[index])
            out.append((cmd, *values))
        return out


def _rows(values, per_line: int = 16) -> list[str]:
    return ["    " + ", ".join(str(v) for v in values[i:i + per_line]) + "," for i in range(0, len(values), per_line)]


def _fx16(val: float) -> int:
    return int(round(val * 65536.0))


def build_icon_mapping(manifest: list[dict]) -> tuple[list[tuple[str, str, int, dict]], dict[str, str], dict[str, str]]:
    by_name = {entry["name"]: entry for entry in manifest}
    ordered: list[tuple[str, str, int, dict]] = []
    seen: set[str] = set()
    aliases_c: dict[str, str] = {}

    for glyph_name, primary_enum, intrinsic_dip in PINNED_ENUM_SLOTS:
        if glyph_name not in by_name:
            raise RuntimeError(f"pinned glyph {glyph_name!r} missing from icons/manifest.json")
        ordered.append((glyph_name, primary_enum, intrinsic_dip, by_name[glyph_name]))
        seen.add(glyph_name)
        canonical_alias = upper_snake(glyph_name)
        if canonical_alias != primary_enum:
            aliases_c[canonical_alias] = primary_enum

    for entry in manifest:
        name = entry["name"]
        if name in seen:
            continue
        ordered.append((name, enum_name(name), 16, entry))
        seen.add(name)

    name_to_enum = {gname: ename for gname, ename, _, _ in ordered}
    return ordered, name_to_enum, aliases_c


def _arc_to_cubics(x0: float, y0: float, rx: float, ry: float, angle_deg: float,
                   large_arc: bool, sweep: bool, x1: float, y1: float) -> list[dict]:
    """Convert an SVG endpoint-parameterized elliptical arc into <= 45-degree IM_PATH_CUBIC segments (W3C SVG F.6.5/F.6.6)."""
    if abs(x0 - x1) < 1e-9 and abs(y0 - y1) < 1e-9:
        return []
    rx = abs(rx)
    ry = abs(ry)
    if rx < 1e-9 or ry < 1e-9:
        return [{"cmd": 1, "x1": _fx16(x1), "y1": _fx16(y1), "x2": 0, "y2": 0, "x3": 0, "y3": 0,
                 "angle_deg": 0, "large_arc": False, "sweep": False}]
    phi = math.radians(angle_deg)
    cosphi, sinphi = math.cos(phi), math.sin(phi)
    dx2, dy2 = (x0 - x1) * 0.5, (y0 - y1) * 0.5
    x1p = cosphi * dx2 + sinphi * dy2
    y1p = -sinphi * dx2 + cosphi * dy2
    rx2, ry2 = rx * rx, ry * ry
    x1p2, y1p2 = x1p * x1p, y1p * y1p
    lam = x1p2 / rx2 + y1p2 / ry2
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
        rx2, ry2 = rx * rx, ry * ry
    num = max(0.0, rx2 * ry2 - rx2 * y1p2 - ry2 * x1p2)
    den = rx2 * y1p2 + ry2 * x1p2
    coef = math.sqrt(num / den) if den > 1e-18 else 0.0
    if large_arc == sweep:
        coef = -coef
    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)
    cx = cosphi * cxp - sinphi * cyp + (x0 + x1) * 0.5
    cy = sinphi * cxp + cosphi * cyp + (y0 + y1) * 0.5

    def vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        ang = math.acos(max(-1.0, min(1.0, dot / mag))) if mag > 1e-18 else 0.0
        if ux * vy - uy * vx < 0.0:
            ang = -ang
        return ang

    vx0, vy0 = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx1, vy1 = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = vec_angle(1.0, 0.0, vx0, vy0)
    dtheta = vec_angle(vx0, vy0, vx1, vy1)
    if not sweep and dtheta > 0.0:
        dtheta -= 2.0 * math.pi
    elif sweep and dtheta < 0.0:
        dtheta += 2.0 * math.pi

    n_segs = max(1, int(math.ceil(abs(dtheta) / (math.pi / 4.0))))
    step = dtheta / n_segs
    alpha = (4.0 / 3.0) * math.tan(step / 4.0)

    def map_pt(ex: float, ey: float) -> tuple[float, float]:
        px = cx + cosphi * (rx * ex) - sinphi * (ry * ey)
        py = cy + sinphi * (rx * ex) + cosphi * (ry * ey)
        return px, py

    out = []
    t = theta1
    for i in range(n_segs):
        t_next = theta1 + step * (i + 1)
        ct0, st0 = math.cos(t), math.sin(t)
        ct1, st1 = math.cos(t_next), math.sin(t_next)
        c1x, c1y = map_pt(ct0 - alpha * st0, st0 + alpha * ct0)
        c2x, c2y = map_pt(ct1 + alpha * st1, st1 - alpha * ct1)
        ex, ey = (x1, y1) if i == n_segs - 1 else map_pt(ct1, st1)
        out.append({
            "cmd": 3,
            "x1": _fx16(c1x), "y1": _fx16(c1y),
            "x2": _fx16(c2x), "y2": _fx16(c2y),
            "x3": _fx16(ex), "y3": _fx16(ey),
            "angle_deg": 0, "large_arc": False, "sweep": False,
        })
        t = t_next
    return out


def _compile_part_ops(parts, style: str, pool: PathPool, where: str) -> list[tuple[int, int, int, int]]:
    """Convert icons/source/core.py Parts into flat (op, flags, stroke_w_fx, path) commands,
    matching icons/source/render.py semantics 1:1. Elliptical arcs are lowered to cubics at generation time."""
    cmds: list[tuple[int, int, int, int]] = []
    has_drawn = False

    def emit_path(d_str: str) -> int:
        try:
            parsed = tpl_mod.parse_path_markup(d_str, "icons/source", 1)
        except tpl_mod.TemplateError as e:
            raise RuntimeError(f"{where}: {e}") from e
        segs_out: list[dict] = []
        cur_x, cur_y = 0.0, 0.0
        sub_x, sub_y = 0.0, 0.0
        for seg in parsed["segs"]:
            cmd = seg["cmd"]
            if cmd == 0:
                cur_x, cur_y = seg["x1"] / 65536.0, seg["y1"] / 65536.0
                sub_x, sub_y = cur_x, cur_y
                segs_out.append(seg)
            elif cmd == 1:
                cur_x, cur_y = seg["x1"] / 65536.0, seg["y1"] / 65536.0
                segs_out.append(seg)
            elif cmd == 2:
                cur_x, cur_y = seg["x2"] / 65536.0, seg["y2"] / 65536.0
                segs_out.append(seg)
            elif cmd == 3:
                cur_x, cur_y = seg["x3"] / 65536.0, seg["y3"] / 65536.0
                segs_out.append(seg)
            elif cmd == 4:
                ex, ey = seg["x2"] / 65536.0, seg["y2"] / 65536.0
                cubics = _arc_to_cubics(
                    cur_x, cur_y,
                    seg["x1"] / 65536.0, seg["y1"] / 65536.0,
                    seg["angle_deg"] / 65536.0,
                    bool(seg["large_arc"]), bool(seg["sweep"]),
                    ex, ey,
                )
                segs_out.extend(cubics)
                cur_x, cur_y = ex, ey
            elif cmd == 5:
                cur_x, cur_y = sub_x, sub_y
                segs_out.append(seg)
            else:
                raise RuntimeError(f"{where}: path operation {cmd} is not one ui/icon.c can decode")
        return pool.add(segs_out, where)

    for p in parts:
        if p.role == "cutout" and style != "filled":
            continue
        if (p.only == "filled" and style != "filled") or (p.only == "outline" and style == "filled"):
            continue

        knock = bool(p.hole or (style == "filled" and (p.inner or p.role == "cutout")))
        if knock or p.gap:
            if has_drawn:
                if knock:
                    if p.role == "solid":
                        path = emit_path(p.d)
                        cmds.append((OP_CUT_FILL, 0, 0, path))
                    elif p.knock_solid or p.role == "cutout":
                        kd = p.knock_d or p.d
                        sw = 0.0 if (p.role == "cutout" or p.knock_d) else float(p.w)
                        path = emit_path(kd)
                        if sw > 0.0:
                            cmds.append((OP_CUT_FILL_STROKE, FLAG_CLOSED if kd.rstrip().endswith("Z") else 0, _fx16(sw), path))
                        else:
                            cmds.append((OP_CUT_FILL, 0, 0, path))
                    else:
                        kd = p.knock_d if (p.knock_d and not p.hole) else p.d
                        sw = float(p.knock_w if style == "filled" else p.w)
                        path = emit_path(kd)
                        cmds.append((OP_CUT_STROKE, 0, _fx16(sw), path))
                else:
                    sw = float(p.w + 2.0 * p.gap_w)
                    path = emit_path(p.d)
                    if p.closed or p.role == "solid":
                        cmds.append((OP_CUT_FILL_STROKE, 0, _fx16(sw), path))
                    else:
                        cmds.append((OP_CUT_STROKE, 0, _fx16(sw), path))
            if knock:
                continue

        flags = FLAG_ACCENT if (style == "accent" and p.acc) else 0
        path = emit_path(p.d)
        if p.role == "solid":
            cmds.append((OP_FILL, flags, 0, path))
        elif style == "filled" and p.fill:
            cmds.append((OP_FILL_STROKE, flags | FLAG_CLOSED, _fx16(float(p.w)), path))
        else:
            if p.d.rstrip().endswith("Z"):
                flags |= FLAG_CLOSED
            cmds.append((OP_STROKE, flags, _fx16(float(p.w)), path))
        has_drawn = True

    return cmds


def compile_set(ordered, glyphs, source: str):
    """The paths, commands and entries of a list of (name, identifier, size, entry), drawn from the glyphs."""
    pool = PathPool()
    all_cmds: list[tuple[int, int, int, int]] = []
    descs: list[dict] = []
    authored_variants = 0
    for gname, ename, intrinsic_dip, entry in ordered:
        if gname not in glyphs:
            raise RuntimeError(f"glyph {gname!r} in manifest.json not found in icons/source/{source}")
        gdef = glyphs[gname]
        styles_set = set(entry["styles"])
        style_mask = 0
        drawn = {grid: gdef["fn"](grid) for grid in GRID_ORDER}
        variants = []  # 3 styles x 2 grids = 6 entries
        for si, st in enumerate(STYLE_ORDER):
            if st in styles_set:
                style_mask |= (1 << si)
            for grid in GRID_ORDER:
                if st in styles_set:
                    cmds = _compile_part_ops(drawn[grid], st, pool, f"{gname} {st} {grid} px")
                    if len(cmds) >= 1 << 8 or len(all_cmds) >= 1 << 24:
                        raise RuntimeError(f"{gname} {st} {grid} px: {len(cmds)} commands from {len(all_cmds)}; a variant holds 255 of them, from 2^24 at most")
                    variants.append((len(all_cmds), len(cmds)))
                    all_cmds.extend(cmds)
                    authored_variants += 1
                else:
                    variants.append((0, 0))
        codepoint = entry["codepoint"]
        descs.append({"name": gname, "enum": ename, "codepoint": int(codepoint[2:], 16) if codepoint else 0,
                      "intrinsic_dip": intrinsic_dip, "mirror": bool(entry["mirror"]), "style_mask": style_mask, "variants": variants})
    pool.pack()
    return pool, all_cmds, descs, authored_variants


def stroke_widths(all_cmds) -> list[int]:
    """The different stroke widths of a set, which a command names by a byte."""
    widths = sorted({width for _, _, width, _ in all_cmds})
    if len(widths) > 256:
        raise RuntimeError(f"{len(widths)} different stroke widths; a byte cannot name them")
    return widths


def table_lines(pool, all_cmds, descs, prefix: str, storage: str) -> list[str]:
    """The arrays of a compiled set, named with the prefix."""
    out = [f"{storage}im_fixed {prefix}_widths[] = {{", *_rows(stroke_widths(all_cmds), 12), "};", "",
           f"{storage}im_fixed {prefix}_coords[] = {{", *_rows(pool.coords, 12), "};", "",
           f"{storage}uint8_t {prefix}_path_refs[] = {{", *_rows(pool.refs, 32), "};", "",
           f"{storage}uint8_t {prefix}_path_ops[] = {{", *_rows(pool.ops, 32), "};", "",
           f"{storage}im_icon_path {prefix}_paths[] = {{", *(f"    {{{ref}u, {op}u, {count}u}}," for ref, op, count in pool.paths), "};", ""]
    return out


def cmd_lines(all_cmds) -> list[str]:
    at = {width: i for i, width in enumerate(stroke_widths(all_cmds))}
    return [f"    {{{op | fl}u, {at[width]}u, {path}u}}," for op, fl, width, path in all_cmds]


def desc_line(d) -> str:
    vstr = ", ".join(f"{{{cs}u, {cc}u}}" for cs, cc in d["variants"])
    return (f"    {{\"{d['name']}\", 0x{d['codepoint']:04X}u, {d['intrinsic_dip']}u, {1 if d['mirror'] else 0}u, "
            f"{d['style_mask']}u, {{{vstr}}}}},")


def generate_more(first: int) -> tuple[str, str]:
    """ui/icon_more_data.{h,c}: the symbols of icons/source/more.py, numbered from first on in the order of the list."""
    _, listed, _ = icon_fluent.load()
    undrawn = [n for n in icon_more.MORE if n not in listed]
    if undrawn:
        raise RuntimeError(f"{', '.join(undrawn)}: not in icons/source/more-symbols.csv")
    entries = [{"name": n, "styles": icon_more.MORE[n]["styles"], "mirror": icon_more.MORE[n]["mirror"], "codepoint": None}
               for n in listed if n in icon_more.MORE]
    if first + len(entries) > ID_LIMIT:
        raise RuntimeError(f"{entries[ID_LIMIT - first]['name']}: identifier {ID_LIMIT} is the end of im_icon_id")
    pool, all_cmds, descs, variants = compile_set([(e["name"], enum_name(e["name"]), 16, e) for e in entries], icon_more.MORE, "more.py")
    note = "/* Generated by tools/winui/icons.py from icons/source/more.py and icons/source/more-symbols.csv. Do not edit by hand. */"
    h = [note, "#pragma once", "#include \"icon.h\"", "", "#ifdef __cplusplus", "extern \"C\" {", "#endif", "",
         "/* The second part of Impossible Symbols: symbols that have a name and no codepoint. A program that uses one calls",
         "   im_icon_add_more() first (icon.h). The numbers follow those of im_icon_id in the order of the list; a program that",
         "   is compiled with this header is linked with the table of the same SDK, so they need not stay the same. */"]
    h += [f"#define {d['enum']} ((im_icon_id)(IM_ICON_COUNT + {i}))" for i, d in enumerate(descs)]
    h += ["", "/* One past the last identifier of the second part. */", f"#define IM_ICON_MORE_END ((im_icon_id)(IM_ICON_COUNT + {len(descs)}))", "",
          "#ifdef __cplusplus", "}", "#endif", ""]
    c = [note, f"/* {len(descs)} symbols, {variants} authored (symbol, style, grid) variants. */", "#include \"icon_more_data.h\"", "",
         *table_lines(pool, all_cmds, descs, "more", "static const "),
         "static const im_icon_cmd more_cmds[] = {", *cmd_lines(all_cmds), "};", "",
         "static const im_icon_desc more_descs[] = {", *(desc_line(d) for d in descs), "};", "",
         "static const im_icon_table more_table = {",
         f"    more_descs, more_cmds, more_paths, more_path_ops, more_path_refs, more_coords, more_widths, (uint32_t)IM_ICON_COUNT, {len(descs)}u", "};", "",
         "void im_icon_add_more(void) {", "    im_icon_set_more(&more_table);", "}", ""]
    return "\n".join(h), "\n".join(c)


def generate(icons_dir: Path = ICONS_DIR) -> tuple[str, str]:
    manifest, aliases = segoe.load_repository(icons_dir)
    # Verify manifest mirror flags match icons/source/export.py.
    for entry in manifest:
        if "mirror" not in entry or not isinstance(entry["mirror"], bool):
            raise RuntimeError(f"icons/manifest.json entry {entry['name']!r} missing boolean 'mirror'")
        expected_mirror = icon_export.mirrors(entry["name"])
        if entry["mirror"] != expected_mirror:
            raise RuntimeError(
                f"icons/manifest.json mirror mismatch for {entry['name']!r}: "
                f"manifest={entry['mirror']} export.py={expected_mirror}"
            )

    ordered, name_to_enum, aliases_c = build_icon_mapping(manifest)

    pool, all_cmds, descs, authored_variants = compile_set(ordered, icon_glyphs.GLYPHS, "glyphs2.py")

    # Sorted code point -> im_icon_id table: the manifest and the aliases, which segoe.load_repository() checked.
    cp_map = {d["codepoint"]: d["enum"] for d in descs}
    for cp, target_name in aliases.items():
        if target_name not in name_to_enum:
            raise RuntimeError(f"alias {cp}: {target_name} is not in the manifest")
        cp_map[int(cp[2:], 16)] = name_to_enum[target_name]
    cp_entries = sorted(cp_map.items())

    # Emit ui/icon_data.h
    h_lines = [
        "/* Generated by tools/winui/icons.py from icons/source/glyphs2.py and icons/manifest.json. Do not edit by hand. */",
        "#pragma once",
        "#include <stdbool.h>",
        "#include <stdint.h>",
        "#include \"theme.h\"",
        "",
        "#ifdef __cplusplus",
        "extern \"C\" {",
        "#endif",
        "",
        "/* Portable SDK icon identifiers covering all Impossible Symbols Phase A glyphs and WinUI template icons.",
        "   Values 0..4 preserve the original ABI order (NONE, DISMISS/CLEAR, CHECKMARK, WINDOW_MAXIMIZE, WINDOW_RESTORE). */",
        "typedef enum im_icon_id {",
        "    IM_ICON_NONE = 0,",
    ]
    for idx, d in enumerate(descs, start=1):
        h_lines.append(f"    {d['enum']} = {idx},")
    h_lines.append(f"    IM_ICON_COUNT = {len(descs) + 1},")
    for alias_name, target_enum in sorted(aliases_c.items()):
        h_lines.append(f"    {alias_name} = {target_enum},")
    h_lines += [
        f"    IM_ICON_ID_LIMIT = {ID_LIMIT} /* no symbol: it makes the type wide enough, in C++ too, for the numbers of icon_more_data.h */",
        "} im_icon_id;",
        "",
        "/* Icon visual styles authored in Impossible Symbols (Regular is always present). */",
        "typedef enum im_icon_style {",
        "    IM_ICON_REGULAR = 0,",
        "    IM_ICON_FILLED = 1,",
        "    IM_ICON_ACCENT = 2,",
        "    IM_ICON_STYLE_COUNT = 3",
        "} im_icon_style;",
        "",
        "/* Compiled icon draw/mask operations (matching icons/source/render.py). */",
        "typedef enum im_icon_op {",
        "    IM_ICON_OP_FILL = 0,",
        "    IM_ICON_OP_STROKE = 1,",
        "    IM_ICON_OP_FILL_STROKE = 2,",
        "    IM_ICON_OP_CUT_FILL = 3,",
        "    IM_ICON_OP_CUT_STROKE = 4,",
        "    IM_ICON_OP_CUT_FILL_STROKE = 5",
        "} im_icon_op;",
        "",
        "/* Icon command flag: command belongs to the accent layer (drawn in accent colour in IM_ICON_ACCENT style). */",
        f"#define IM_ICON_F_ACCENT {FLAG_ACCENT}u",
        "/* Icon command flag: path is closed (uses flat caps instead of round caps when stroked). */",
        f"#define IM_ICON_F_CLOSED {FLAG_CLOSED}u",
        "/* What of im_icon_cmd.look is the operation; the rest are the flags. */",
        "#define IM_ICON_OP_MASK 0x0Fu",
        "",
        "/* One compiled path: seg_count operations in im_icon_path_ops from op_start, and their coordinates as references in",
        "   im_icon_path_refs from the byte ref_start (move and line 2, quadratic 4, cubic 6, close 0). A reference below 0x80 is",
        "   one byte, an index in the coordinates; a larger one is the upper seven bits of the index, and a second byte the lower",
        "   eight. Equal paths are stored once, and equal rows of operations too. */",
        "typedef struct im_icon_path {",
        "    uint32_t ref_start;",
        "    uint16_t op_start;",
        "    uint16_t seg_count;",
        "} im_icon_path;",
        "",
        "/* One compiled icon draw/mask command drawing im_icon_paths[path]. */",
        "typedef struct im_icon_cmd {",
        "    uint8_t look;  /* an im_icon_op and its IM_ICON_F_ flags */",
        "    uint8_t width; /* of its stroke, as an index in the widths of the table */",
        "    uint16_t path;",
        "} im_icon_cmd;",
        "",
        "/* Command slice for one (style, grid) variant of an icon. */",
        "typedef struct im_icon_variant {",
        "    uint32_t cmd_start : 24;",
        "    uint32_t cmd_count : 8;",
        "} im_icon_variant;",
        "",
        "/* Compiled metadata and variant table for one icon (indexed by im_icon_id, 0 = none). */",
        "typedef struct im_icon_desc {",
        "    const char *name;",
        "    uint32_t codepoint;",
        "    uint8_t intrinsic_dip;",
        "    uint8_t mirror;",
        "    uint8_t style_mask;",
        "    im_icon_variant variants[6]; /* [style * 2 + grid_idx], grid_idx: 0=16px, 1=20px */",
        "} im_icon_desc;",
        "",
        "/* A set of compiled icons and what it is made of. descs[0] is the icon with the identifier first. */",
        "typedef struct im_icon_table {",
        "    const im_icon_desc *descs;",
        "    const im_icon_cmd *cmds;",
        "    const im_icon_path *paths;",
        "    const uint8_t *ops;",
        "    const uint8_t *refs;",
        "    const im_fixed *coords;",
        "    const im_fixed *widths;",
        "    uint32_t first;",
        "    uint32_t count;",
        "} im_icon_table;",
        "",
        "/* Sorted Segoe Fluent / legacy alias codepoint lookup entry. */",
        "typedef struct im_icon_codepoint_entry {",
        "    uint32_t codepoint;",
        "    uint16_t icon_id;",
        "} im_icon_codepoint_entry;",
        "",
        "/* Total number of Segoe Fluent and legacy alias codepoints in im_icon_codepoints. */",
        f"#define IM_ICON_CODEPOINT_COUNT {len(cp_entries)}u",
        "",
        "/* Every different stroke width of the drawings, in exact 16.16 units. */",
        f"extern const im_fixed im_icon_widths[];",
        "/* Every different coordinate of the drawings, in exact 16.16 units. */",
        f"extern const im_fixed im_icon_coords[];",
        "/* References of one or two bytes to the coordinates of every path, in im_icon_coords. */",
        f"extern const uint8_t im_icon_path_refs[];",
        "/* Operations of every path (im_path_cmd values; arcs are compiled to cubics). */",
        f"extern const uint8_t im_icon_path_ops[];",
        "/* Compiled paths indexed by im_icon_cmd. */",
        f"extern const im_icon_path im_icon_paths[];",
        "/* Number of compiled draw/mask commands in im_icon_cmds. */",
        f"extern const uint32_t im_icon_cmd_count;",
        "/* Compiled draw and mask commands indexed by im_icon_variant. */",
        f"extern const im_icon_cmd im_icon_cmds[];",
        "/* Per-icon metadata and variant table indexed by im_icon_id. */",
        f"extern const im_icon_desc im_icon_descs[IM_ICON_COUNT];",
        "/* Number of sorted codepoint lookup entries in im_icon_codepoints. */",
        f"extern const uint32_t im_icon_codepoint_count;",
        "/* Sorted Segoe Fluent Icons and legacy alias codepoint lookup table. */",
        f"extern const im_icon_codepoint_entry im_icon_codepoints[IM_ICON_CODEPOINT_COUNT];",
        "",
        "#ifdef __cplusplus",
        "}",
        "#endif",
        "",
    ]

    # Emit ui/icon_data.c
    c_lines = [
        "/* Generated by tools/winui/icons.py from icons/source/glyphs2.py and icons/manifest.json. Do not edit by hand. */",
        f"/* {len(descs)} glyphs, {authored_variants} authored (glyph, style, grid) variants, {len(cp_entries)} codepoints. */",
        "#include \"icon.h\"",
        "",
        *table_lines(pool, all_cmds, descs, "im_icon", "const "),
        f"const uint32_t im_icon_cmd_count = {len(all_cmds)}u;",
        "const im_icon_cmd im_icon_cmds[] = {",
    ]
    c_lines += cmd_lines(all_cmds)
    c_lines += [
        "};",
        "",
        "const im_icon_desc im_icon_descs[IM_ICON_COUNT] = {",
        "    {\"None\", 0u, 16u, 0u, 0u, {{0u, 0u}, {0u, 0u}, {0u, 0u}, {0u, 0u}, {0u, 0u}, {0u, 0u}}},",
    ]
    c_lines += [desc_line(d) for d in descs]
    c_lines += [
        "};",
        "",
        f"const uint32_t im_icon_codepoint_count = {len(cp_entries)}u;",
        "const im_icon_codepoint_entry im_icon_codepoints[] = {",
    ]
    for cp, ename in cp_entries:
        c_lines.append(f"    {{0x{cp:04X}u, (uint16_t){ename}}},")
    c_lines += [
        "};",
        "",
    ]

    return "\n".join(h_lines), "\n".join(c_lines)


def main() -> int:
    args = sys.argv[1:]
    outs = {"--h": OUT_H, "--c": OUT_C, "--more-h": OUT_MORE_H, "--more-c": OUT_MORE_C}
    icons_dir = ICONS_DIR
    for i, a in enumerate(args[:-1]):
        if a in outs:
            outs[a] = Path(args[i + 1])
        elif a == "--icons":
            icons_dir = Path(args[i + 1])       # another manifest and alias file, for tests
    try:
        h_text, c_text = generate(icons_dir)
        texts = (h_text, c_text, *generate_more(int(re.search(r"IM_ICON_COUNT = (\d+),", h_text)[1])))
    except (RuntimeError, segoe.ListError, icon_fluent.NameListError) as e:
        print(f"icons: {e}", file=sys.stderr)
        return 1
    if "--check" in args:
        drifted = [(want.name, path) for want, path, text in zip((OUT_H, OUT_C, OUT_MORE_H, OUT_MORE_C), outs.values(), texts)
                   if not path.exists() or path.read_text(encoding="utf-8") != text]
        for name, _ in drifted:
            print(f"{name} has drifted; run python3 tools/winui/icons.py", file=sys.stderr)
        if drifted:
            return 1
        print("icons: ui/icon_data.{h,c} and ui/icon_more_data.{h,c} up to date")
        return 0

    try:
        publish(dict(zip(outs.values(), texts)))
    except PublishError as e:
        print(f"icons: {e}", file=sys.stderr)
        return 1
    print("wrote " + ", ".join(str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p) for p in outs.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
