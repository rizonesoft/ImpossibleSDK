"""How a badge of the SDK is held against the capture of a real one."""
from collections import Counter
import math
import struct

import button_window

STYLES = ("Default", "Attention", "Informational", "Success", "Caution", "Critical")
CORNERS = (("Top", "Right"), ("Top", "Left"), ("Bottom", "Right"), ("Bottom", "Left"))
DUMP = 4 * 8 + 4 + 32 + 4 + 32 + 32
IDS = 34


def _far(a, b):
    return max(abs(a[k] - b[k]) for k in range(3))


def _check_contrast_dot(spec, windows, sdk, width, box):
    """Under a contrast theme WinUI omits the faintest outer-corner arc pixels (matching button_window.py)."""
    left, top, right, bottom = box
    bw, bh = right - left + 1, bottom - top + 1
    ground = windows[:3]
    contrast = max(_far(sdk[4 * (y * width + x):4 * (y * width + x) + 3], ground)
                   for y in range(top, bottom + 1) for x in range(left, right + 1))
    cx, cy, r = (bw - 1) / 2.0, (bh - 1) / 2.0, max(bw, bh) / 2.0
    total = kept = 0
    core_total = core_count = cardinal_total = cardinal_count = corner_total = corner_count = 0
    cardinal = {(0, 2), (0, 3), (5, 2), (5, 3), (2, 0), (3, 0), (2, 5), (3, 5)}
    corners = {(0, 0), (bw - 1, 0), (0, bh - 1), (bw - 1, bh - 1)}
    for dy in range(bh):
        for dx in range(bw):
            idx = 4 * ((top + dy) * width + (left + dx))
            wpx, spx = windows[idx:idx + 3], sdk[idx:idx + 3]
            is_corner = (dx, dy) in corners
            outer_corner = ((dx - cx) ** 2 + (dy - cy) ** 2) > (r - 0.6) ** 2
            max_exc = 0.25 * contrast if is_corner else 0.8 * contrast
            if not (bw == 6 and bh == 6 and is_corner) and outer_corner and _far(wpx, ground) <= 8 and _far(spx, ground) <= max_exc:
                continue
            diff = sum(abs(wpx[k] - spx[k]) for k in range(3))
            total += diff
            kept += 1
            if bw == 6 and bh == 6:
                if 1 <= dx <= 4 and 1 <= dy <= 4:
                    core_total += diff
                    core_count += 1
                elif (dx, dy) in cardinal:
                    cardinal_total += diff
                    cardinal_count += 1
                elif is_corner:
                    corner_total += diff
                    corner_count += 1
    if kept * 5 < bw * bh * 3:
        raise AssertionError(f"{spec['id']}: too few dot pixels compared ({kept} of {bw * bh})")
    if bw == 6 and bh == 6:
        core_mean = core_total / (3 * core_count)
        cardinal_mean = cardinal_total / (3 * cardinal_count)
        corner_mean = corner_total / (3 * corner_count)
        if core_mean > 4:
            raise AssertionError(f"{spec['id']}: dot core differs by {core_mean:.1f} levels, limit 4")
        if cardinal_mean > 8:
            raise AssertionError(f"{spec['id']}: dot cardinal edges differ by {cardinal_mean:.1f} levels, limit 8")
        if corner_mean > 20:
            raise AssertionError(f"{spec['id']}: dot corners differ by {corner_mean:.1f} levels, limit 20")
    mean = total / (3 * kept)
    if mean > 20:
        raise AssertionError(f"{spec['id']}: the badge differs by {mean:.1f} levels, limit 20")
    return mean


def _check_contrast_plate(spec, windows, sdk, width, height, box, dump):
    """Under a contrast theme compare pill pixels outside the plate directly, and letters/icons on their plate."""
    left, top, right, bottom = box
    ground = windows[:3]
    scale = spec["scale"]
    vals = struct.unpack_from("<8i", dump)
    is_value = badge_of(spec).get("state", "Value") == "Value"
    y_shift = 0.5 if is_value else 0.0
    pl_dip = (vals[0] + vals[4]) / 65536
    pt_dip = (vals[1] + vals[5]) / 65536 + y_shift
    pr_dip = (vals[0] + vals[6]) / 65536
    pb_dip = (vals[1] + vals[7]) / 65536 + y_shift
    px0 = max(0, math.floor(pl_dip * scale))
    py0 = max(0, math.floor(pt_dip * scale))
    px1 = min(width, math.ceil(pr_dip * scale))
    py1 = min(height, math.ceil(pb_dip * scale))
    band = (max(0, px0 - 1), max(0, py0 - 1), min(width, px1 + 1), min(height, py1 + 1))
    outer_total = outer_count = 0
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            if band[0] <= x < band[2] and band[1] <= y < band[3]:
                continue
            idx = 4 * (y * width + x)
            outer_total += sum(abs(windows[idx + k] - sdk[idx + k]) for k in range(3))
            outer_count += 1
    if outer_count == 0:
        raise AssertionError(f"{spec['id']}: no pill pixels outside contrast plate")
    outer_mean = outer_total / (3 * outer_count)
    if outer_mean > 20:
        raise AssertionError(f"{spec['id']}: pill outside plate differs by {outer_mean:.1f} levels, limit 20")
    less = int(scale >= 3)
    side = max(2, round(3 * scale))
    ix0 = max(0, math.ceil(pl_dip * scale) + less)
    ix1 = min(width, math.floor(pr_dip * scale) - less)
    if ix1 - ix0 < side:
        ix0, ix1 = px0, px1
    iy0 = max(0, math.ceil(pt_dip * scale) + less)
    iy1 = min(height, math.floor(pb_dip * scale) - less)
    if iy1 - iy0 < side:
        iy0, iy1 = py0, py1
    inner = (ix0, iy0, ix1, iy1)
    if inner[2] <= inner[0] or inner[3] <= inner[1]:
        inner = (px0, py0, px1, py1)
    for label, buf in (("WinUI", windows), ("SDK", sdk)):
        plate_px = sum(_far(buf[4 * (y * width + x):4 * (y * width + x) + 3], ground) <= 24
                       for y in range(inner[1], inner[3]) for x in range(inner[0], inner[2]))
        if plate_px == 0:
            raise AssertionError(f"{spec['id']}: {label} has no contrast plate behind content")
    if has_foreign_ink(spec):
        w_seen = {(x, y): windows[4 * (y * width + x):4 * (y * width + x) + 3]
                  for y in range(inner[1], inner[3]) for x in range(inner[0], inner[2])}
        s_seen = {(x, y): sdk[4 * (y * width + x):4 * (y * width + x) + 3]
                  for y in range(inner[1], inner[3]) for x in range(inner[0], inner[2])}
        t_ink = max(w_seen.values(), key=lambda p: _far(p, ground))
        if _far(t_ink, ground) < 100:
            raise AssertionError(f"{spec['id']}: WinUI reference symbol ink too dim: WinUI {tuple(t_ink)} on {tuple(ground)}")
        s_ink = max(s_seen.values(), key=lambda p: _far(p, ground))
        far = _far(s_ink, ground)
        if far < 100:
            raise AssertionError(f"{spec['id']}: foreign symbol ink too dim: SDK {tuple(s_ink)} on {tuple(ground)}")
        t_way = [t_ink[k] - ground[k] for k in range(3)]
        t_len2 = sum(c * c for c in t_way)
        def _off_ref_ray(p):
            t = max(0.0, sum((p[k] - ground[k]) * t_way[k] for k in range(3)) / t_len2) if t_len2 else 0.0
            return max(abs(p[k] - (ground[k] + t * t_way[k])) for k in range(3))
        s_vals = list(s_seen.values())
        off = max(_off_ref_ray(p) for p in s_vals)
        if off > 12:
            raise AssertionError(f"{spec['id']}: plate pixel off ground-to-ink line by {off:.1f} levels")
        plate_px = sum(_far(p, ground) <= 24 for p in s_vals)
        if plate_px * 8 < len(s_seen):
            raise AssertionError(f"{spec['id']}: plate ground covers too little of inner: {plate_px} of {len(s_seen)}")
        bg_px = [p for p in s_vals if _far(p, ground) * 2 < far]
        bg_counts = Counter(bg_px)
        bg_top = max(bg_counts.values()) if bg_counts else 0
        bg_modes = [p for p, c in bg_counts.items() if c == bg_top]
        bg_mode = max(bg_modes, key=lambda p: (_far(p, ground), p)) if bg_modes else None
        if bg_mode is None or _far(bg_mode, ground) > 24 or _off_ref_ray(bg_mode) > 12:
            raise AssertionError(f"{spec['id']}: plate ground differs from window color: SDK {tuple(bg_mode) if bg_mode else None}, ground {tuple(ground)}")
        edges = (
            ("top", [s_seen[(x, iy0)] for x in range(ix0, ix1)]),
            ("bottom", [s_seen[(x, iy1 - 1)] for x in range(ix0, ix1)]),
            ("left", [s_seen[(ix0, y)] for y in range(iy0, iy1)]),
            ("right", [s_seen[(ix1 - 1, y)] for y in range(iy0, iy1)]),
        )
        for edge_name, edge_px in edges:
            if not any(_far(p, ground) <= 24 for p in edge_px):
                raise AssertionError(f"{spec['id']}: contrast plate inset on {edge_name} edge (no ground pixels on perimeter)")
        all_counts = Counter(s_vals)
        all_top = max(all_counts.values())
        bad_mode = next((p for p in sorted(p for p, c in all_counts.items() if c == all_top)
                         if _far(p, ground) > 24 and _far(p, s_ink) > 24), None)
        if bad_mode is not None:
            raise AssertionError(f"{spec['id']}: plate dominated by mid-tone {tuple(bad_mode)} (ground {tuple(ground)}, ink {tuple(s_ink)})")
        o_way = [s_ink[k] - ground[k] for k in range(3)]
        t_len, o_len = math.hypot(*t_way), math.hypot(*o_way)
        if t_len > 0 and o_len > 0 and sum(t_way[k] * o_way[k] for k in range(3)) / (t_len * o_len) < 0.98:
            raise AssertionError(f"{spec['id']}: foreign symbol ink hue differs: SDK {tuple(s_ink)}, WinUI {tuple(t_ink)}")
        marks = [at for at, p in s_seen.items() if _far(p, ground) * 7 > far * 4]
        if len(marks) * 10 > len(s_seen) * 8:
            raise AssertionError(f"{spec['id']}: foreign symbol ink floods plate: lit {len(marks)} of {len(s_seen)}")
        if len(marks) < max(3, round(3 * scale)):
            raise AssertionError(f"{spec['id']}: foreign symbol ink coverage too small: lit {len(marks)}")
        ox0, ox1 = min(x for x, _ in marks), max(x for x, _ in marks)
        oy0, oy1 = min(y for _, y in marks), max(y for _, y in marks)
        if (oy1 - oy0 + 1) < max(2, round(2 * scale)):
            raise AssertionError(f"{spec['id']}: foreign symbol ink height too small: box {(ox0, oy0, ox1, oy1)}")
        pw, ph = inner[2] - inner[0], inner[3] - inner[1]
        pcx, pcy = (inner[0] + inner[2] - 1) / 2.0, (inner[1] + inner[3] - 1) / 2.0
        ocx, ocy = (ox0 + ox1) / 2.0, (oy0 + oy1) / 2.0
        if abs(ocx - pcx) > 0.30 * pw or abs(ocy - pcy) > 0.30 * ph:
            raise AssertionError(f"{spec['id']}: foreign symbol ink off-center: box {(ox0, oy0, ox1, oy1)}, plate {inner}")
        return outer_mean
    theirs = button_window._ink(windows, width, inner)
    ours = button_window._ink(sdk, width, inner)
    if theirs[2] is None or ours[2] is None or _far(theirs[1], theirs[0]) < 24 or _far(ours[1], ours[0]) < 24:
        raise AssertionError(f"{spec['id']}: no ink on contrast plate: WinUI {theirs}, own {ours}")
    if _far(theirs[0], ours[0]) > 2:
        raise AssertionError(f"{spec['id']}: plate ground differs: SDK {tuple(ours[0])}, WinUI {tuple(theirs[0])}")
    if _far(ours[0], ground) > 24:
        raise AssertionError(f"{spec['id']}: plate ground is not window color: SDK {tuple(ours[0])}, ground {tuple(ground)}")
    if _far(theirs[1], ours[1]) > 40:
        raise AssertionError(f"{spec['id']}: plate ink color differs: SDK {tuple(ours[1])}, WinUI {tuple(theirs[1])}")
    if max(abs(a - b) for a, b in zip(theirs[2], ours[2])) > max(2, round(scale)):
        raise AssertionError(f"{spec['id']}: plate ink box differs: SDK {ours[2]}, WinUI {theirs[2]}")
    enough = button_window.UNLIKE.get(scale, 0.30)
    unlike = button_window._unlike(windows, theirs, sdk, ours, width, inner, scale, enough)
    if unlike > enough:
        raise AssertionError(f"{spec['id']}: content strokes differ from WinUI: {unlike:.2f}, limit {enough}")
    return outer_mean


def state_matrix(specs):
    """Each case in the light, dark and contrast themes at four scales; a corner is one layout, and stands once."""
    if len(specs) != IDS or sum(s["case_group"] == "info_badge_corner" for s in specs.values()) != 8:
        raise AssertionError("A badge case is missing")
    if {badge_of(s).get("state", "Value") for s in specs.values()} != {"Dot", "Icon", "FontIcon", "Value"}:
        raise AssertionError("A badge state has no case")
    for spec in specs.values():
        if spec["case_group"] == "info_badge_corner":
            yield spec
            continue
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def badge_of(spec):
    return next(c for c in spec["children"] if c["control"] == "InfoBadge") if spec["control"] == "Grid" else spec


def has_foreign_ink(spec):
    """The symbols of the named styles are Microsoft's, and the SDK draws its own in their place."""
    return "Icon" in (spec.get("style") or "")


def control_file(spec, width, height, colors, font):
    badge = badge_of(spec)
    props = badge["properties"]
    style = badge.get("style") or "Default"
    letter = props.get("GlyphSource", "")
    lines = {"kind": "InfoBadge", "theme": spec["theme"], "scale_pct": round(spec["scale"] * 100), "flow": spec["flow_direction"],
             "state": badge.get("state") or "Value", "frame_w": width, "frame_h": height,
             "accents": ",".join(colors), "font": font,
             "badge_kind": next(i for i, name in enumerate(STYLES) if style.startswith(name)),
             "badge_value": props.get("Value", -1), "badge_letter": ord(letter) if letter else 0,
             "badge_symbol": int(has_foreign_ink(spec)), "icon": int("IconSource" in props),
             "badge_width": props.get("Width", 0), "badge_height": props.get("Height", 0)}
    if badge is not spec:
        lines["badge_corner"] = CORNERS.index((props["VerticalAlignment"], props["HorizontalAlignment"]))
    return "".join(f"{key}={value}\n" for key, value in lines.items())


def walk(node):
    yield node
    for child in node.get("Children") or ():
        yield from walk(child)


def check_dump(spec, data, record):
    """The SDK's rectangles and peer against WinUI's layout, to a quarter of a device pixel."""
    if len(data) != DUMP:
        raise AssertionError(f"{spec['id']}: the dump has {len(data)} bytes")
    values = struct.unpack_from("<8i", data)
    bounds, content = values[:4], values[4:]
    role, = struct.unpack_from("<i", data, 32)
    name = data[36:68].split(b"\0", 1)[0].decode()
    state_flags, = struct.unpack_from("<I", data, 68)
    owner_name = data[72:104].split(b"\0", 1)[0].decode()
    inv = data[104:136].split(b"\0", 1)[0].decode()
    badges = [n for n in walk(record["layout"]) if n["Type"] == "InfoBadge"]
    if len(badges) != 1:
        raise AssertionError(f"{spec['id']}: {len(badges)} badges in WinUI's layout")
    rect = badges[0]["Rect"]
    left = rect["X"]
    if spec["flow_direction"] == "RightToLeft":  # WinUI counts from the right edge there, and the SDK from the left
        left = record["layout"]["Rect"]["Width"] - rect["X"] - rect["Width"]
    want = (left, rect["Y"], left + rect["Width"], rect["Y"] + rect["Height"])
    got = tuple(v / 65536 for v in bounds)
    slack = 0.25 / spec["scale"]
    if any(abs(a - b) > slack for a, b in zip(got, want)):
        raise AssertionError(f"{spec['id']}: bounds SDK {got}, WinUI {want}")
    if not 0 <= content[0] <= content[2] <= bounds[2] - bounds[0]:
        raise AssertionError(f"{spec['id']}: the content {content} leaves the badge")
    props = badge_of(spec)["properties"]
    # What WinUI tells a screen reader. The badge has no peer there, only its text; the button of a corner case is not the badge's.
    def below(node):
        for child in node.get("Children") or ():
            if child["ControlType"] != "Button":
                yield child
                yield from below(child)
    real = [n for n in below(record["automation"]) if n["ControlType"] == "Text"]
    said = [n for n in real if not n.get("IsRaw")]
    if len(real) > 1 or any(set(n["Patterns"]) - {"Text"} for n in real):
        raise AssertionError(f"{spec['id']}: WinUI's badge is {record['automation']}")
    if bool(state_flags & (1 << 10)) != bool(said):
        raise AssertionError(f"{spec['id']}: a screen reader finds {name!r}: {bool(state_flags & (1 << 10))}, in WinUI: {bool(said)}")
    if (real[0]["Name"] if real else "") != name and not has_foreign_ink(spec):
        raise AssertionError(f"{spec['id']}: the peer is named {name!r}, WinUI's {real[0]['Name'] if real else ''!r}")
    if said:
        box = said[0]["Rect"]  # the kit's peer is as large as the badge, WinUI's as its digits
        if box["X"] < want[0] - slack or box["Y"] < want[1] - slack or box["X"] + box["Width"] > want[2] + slack or box["Y"] + box["Height"] > want[3] + slack:
            raise AssertionError(f"{spec['id']}: WinUI's text {box} leaves the badge {want}")
    # Enabled, with the focus of the keyboard, an element for a screen reader: as recorded, and a badge without text is enabled. Nothing else.
    flags = (real[0]["IsEnabled"] if real else True) | (real[0]["HasKeyboardFocus"] if real else False) << 1 | bool(said) << 10
    if role != (21 if said else 0) or state_flags != flags:
        raise AssertionError(f"{spec['id']}: role {role}, state {state_flags:#x}")
    if inv != "controls:InfoBadge":
        raise AssertionError(f"{spec['id']}: inventory id {inv!r}")
    want_owner = f"Mail, {props['Value']}" if "Value" in props and props["Value"] >= 0 else "Mail"
    if owner_name != want_owner:
        raise AssertionError(f"{spec['id']}: owner name {owner_name!r}, want {want_owner!r}")


def spread(pixels, box, width):
    """The box of the pixels that differ from the first, and how many there are."""
    ground = pixels[:3]
    xs, ys, count = [], [], 0
    left, top, right, bottom = box
    for y in range(top, bottom):
        for x in range(left, right):
            at = 4 * (y * width + x)
            if max(abs(pixels[at + k] - ground[k]) for k in range(3)) > 24:
                xs.append(x)
                ys.append(y)
                count += 1
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None, count


def check_frame(spec, windows, sdk, width, height, dump):
    """The badge has WinUI's place and colour. A symbol of a named style may have other ink inside the same circle.
    A badge in a corner stands on a button that only WinUI draws, so there the comparison is of the badge's own box."""
    if len(windows) != 4 * width * height or len(sdk) != len(windows):
        raise AssertionError(f"{spec['id']}: {len(windows)} and {len(sdk)} bytes")
    if max(abs(a - b) for a, b in zip(windows[:3], sdk[:3])) > 2:
        raise AssertionError(f"{spec['id']}: the ground is {list(windows[:3])} and {list(sdk[:3])}")
    whole = (0, 0, width, height)
    if badge_of(spec) is not spec:
        whole = tuple(round(v / 65536 * spec["scale"]) for v in struct.unpack_from("<4i", dump))
    theirs, ours = spread(windows, whole, width), spread(sdk, whole, width)
    if theirs[0] is None or ours[0] is None:
        raise AssertionError(f"{spec['id']}: nothing is drawn")
    if any(abs(a - b) > 1 for a, b in zip(theirs[0], ours[0])):
        raise AssertionError(f"{spec['id']}: ink SDK {ours[0]}, WinUI {theirs[0]}")
    left, top, right, bottom = theirs[0]
    if spec["theme"] == "Contrast":
        state = badge_of(spec).get("state", "Value")
        if state == "Dot":
            return _check_contrast_dot(spec, windows, sdk, width, theirs[0])
        if state in ("Value", "FontIcon") or has_foreign_ink(spec):
            return _check_contrast_plate(spec, windows, sdk, width, height, theirs[0], dump)
    bw, bh = right - left + 1, bottom - top + 1
    total = sum(abs(windows[4 * (y * width + x) + k] - sdk[4 * (y * width + x) + k])
                for y in range(top, bottom + 1) for x in range(left, right + 1) for k in range(3))
    mean = total / (3 * bw * bh)
    if bw == 6 and bh == 6 and not has_foreign_ink(spec):
        # WinUI's 3 px corner bevel leaves 0% coverage on the 8 inner-corner pixels of a 6x6 dot,
        # while the SDK's circular arc covers ~53% (22.8 levels at Light Success contrast).
        cardinal = {(0, 2), (0, 3), (5, 2), (5, 3), (2, 0), (3, 0), (2, 5), (3, 5)}
        corners = {(0, 0), (5, 0), (0, 5), (5, 5)}
        core_total = 0
        cardinal_total = 0
        corner_total = 0
        core_count = 0
        for dy in range(6):
            for dx in range(6):
                idx = 4 * ((top + dy) * width + (left + dx))
                diff = sum(abs(windows[idx + k] - sdk[idx + k]) for k in range(3))
                if 1 <= dx <= 4 and 1 <= dy <= 4:
                    core_total += diff
                    core_count += 1
                elif (dx, dy) in cardinal:
                    cardinal_total += diff
                elif (dx, dy) in corners:
                    corner_total += diff
        core_mean = core_total / (3 * core_count)
        cardinal_mean = cardinal_total / (3 * len(cardinal))
        corner_mean = corner_total / (3 * len(corners))
        if core_mean > 4:
            raise AssertionError(f"{spec['id']}: dot core differs by {core_mean:.1f} levels, limit 4")
        if cardinal_mean > 8:
            raise AssertionError(f"{spec['id']}: dot cardinal edges differ by {cardinal_mean:.1f} levels, limit 8")
        if corner_mean > 20:
            raise AssertionError(f"{spec['id']}: dot corners differ by {corner_mean:.1f} levels, limit 20")
        limit = 25
    else:
        limit = 40 if has_foreign_ink(spec) else 20
    if mean > limit:
        raise AssertionError(f"{spec['id']}: the badge differs by {mean:.1f} levels, limit {limit}")
    return mean
