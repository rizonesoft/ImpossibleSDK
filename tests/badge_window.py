"""How a badge of the SDK is held against the capture of a real one."""
import struct

STYLES = ("Default", "Attention", "Informational", "Success", "Caution", "Critical")
CORNERS = (("Top", "Right"), ("Top", "Left"), ("Bottom", "Right"), ("Bottom", "Left"))
DUMP = 4 * 8 + 4 + 32 + 4 + 32 + 32
IDS = 34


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
    if name != str(props.get("Value", props.get("GlyphSource", ""))):
        raise AssertionError(f"{spec['id']}: the peer is named {name!r}")
    if (role == 21) != bool(name):
        raise AssertionError(f"{spec['id']}: role {role} for {name!r}")
    if inv != "controls:InfoBadge":
        raise AssertionError(f"{spec['id']}: inventory id {inv!r}")
    if not (state_flags & 1) or bool(state_flags & (1 << 10)) != bool(name):
        raise AssertionError(f"{spec['id']}: state_flags {state_flags:#x} for {name!r}")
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
    bw, bh = right - left + 1, bottom - top + 1
    total = sum(abs(windows[4 * (y * width + x) + k] - sdk[4 * (y * width + x) + k])
                for y in range(top, bottom + 1) for x in range(left, right + 1) for k in range(3))
    mean = total / (3 * bw * bh)
    if bw == 6 and bh == 6 and not has_foreign_ink(spec):
        # WinUI's 3 px corner bevel leaves 0% coverage on the 8 inner-corner pixels of a 6x6 dot,
        # while the SDK's circular arc covers ~53% (22.8 levels at Light Success contrast).
        bevel = {(0, 1), (1, 0), (0, 4), (1, 5), (4, 0), (5, 1), (4, 5), (5, 4)}
        cardinal = {(0, 2), (0, 3), (5, 2), (5, 3), (2, 0), (3, 0), (2, 5), (3, 5)}
        corners = {(0, 0), (5, 0), (0, 5), (5, 5)}
        core_total = 0
        cardinal_total = 0
        corner_total = 0
        non_bevel_total = 0
        core_count = 0
        for dy in range(6):
            for dx in range(6):
                idx = 4 * ((top + dy) * width + (left + dx))
                diff = sum(abs(windows[idx + k] - sdk[idx + k]) for k in range(3))
                if (dx, dy) not in bevel:
                    non_bevel_total += diff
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
        non_bevel_mean = non_bevel_total / (3 * (36 - len(bevel)))
        if core_mean > 4:
            raise AssertionError(f"{spec['id']}: dot core differs by {core_mean:.1f} levels, limit 4")
        if cardinal_mean > 8:
            raise AssertionError(f"{spec['id']}: dot cardinal edges differ by {cardinal_mean:.1f} levels, limit 8")
        if corner_mean > 20:
            raise AssertionError(f"{spec['id']}: dot corners differ by {corner_mean:.1f} levels, limit 20")
        if non_bevel_mean > 20:
            raise AssertionError(f"{spec['id']}: dot non-bevel differs by {non_bevel_mean:.1f} levels, limit 20")
        limit = 25
    else:
        limit = 40 if has_foreign_ink(spec) else 20
    if mean > limit:
        raise AssertionError(f"{spec['id']}: the badge differs by {mean:.1f} levels, limit {limit}")
    return mean
