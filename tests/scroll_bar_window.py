"""Real WinUI scroll bars against the SDK's: the case matrix, the places of the parts, and the pictures."""
import struct

DUMP = 96 + 4 + 4 + 32 + 32 + 24 + 4 + 5 * 44
ROLE_BUTTON = 1
ROLE_SCROLLBAR = 15
ROLE_THUMB = 28
STATE_ENABLED = 1
STATE_CONTROL = 1 << 10
PAT_INVOKE = 1
PART_NAMES = ("Small Decrease", "Large Decrease", "Thumb", "Large Increase", "Small Increase")


def walk(node):
    yield node
    for child in node.get("Children") or ():
        yield from walk(child)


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
IDS = 26
PARTS = ("SmallDecrease", "LargeDecrease", "Thumb", "LargeIncrease", "SmallIncrease", "PanningThumb")
MODES = ("None", "TouchIndicator", "MouseIndicator")
STATES = {"Normal", "Disabled", "TouchIndicator", "MouseIndicator", "NoIndicator", "Collapsed", "Expanded",
          "ExpandedWithoutAnimation", "CollapsedWithoutAnimation"}


def state_matrix(specs):
    """Each case in the light, dark and contrast themes at four scales."""
    if len(specs) != IDS or {s["state"] for s in specs.values()} != STATES:
        raise AssertionError("A scroll bar case is missing")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def control_file(spec, width, height, colors):
    props = spec["properties"]
    lines = {"kind": "ScrollBar", "theme": spec["theme"], "scale_pct": round(spec["scale"] * 100), "flow": spec["flow_direction"],
             "state": spec["state"], "frame_w": width, "frame_h": height, "accents": ",".join(colors),
             "bar_lying": int(props["Orientation"] == "Horizontal"), "bar_most": props["Maximum"], "bar_view": props["ViewportSize"],
             "bar_value": props["Value"], "bar_small": props.get("SmallChange", 10), "bar_large": props.get("LargeChange", 100),
             "bar_mode": MODES.index(props["IndicatorMode"]), "bar_width": props["Width"],
             "bar_height": props["Height"], "bar_enabled": int(props.get("IsEnabled", True))}
    return "".join(f"{key}={value}\n" for key, value in lines.items())


def check_dump(spec, data, record):
    """Each part that WinUI lays out has the SDK's place (both axes), to half a device pixel, and root/child peers match."""
    if len(data) != DUMP:
        raise AssertionError(f"{spec['id']}: the dump has {len(data)} bytes, want {DUMP}")
    values = [v / 65536 for v in struct.unpack_from("<24i", data)]
    role, state_flags = struct.unpack_from("<iI", data, 96)
    name = data[104:136].split(b"\0", 1)[0].decode()
    inventory_id = data[136:168].split(b"\0", 1)[0].decode()
    range_vals = struct.unpack_from("<6i", data, 168)
    child_count, = struct.unpack_from("<i", data, 192)
    props = spec["properties"]
    way = props["Orientation"]
    mode = props["IndicatorMode"]
    enabled = bool(props.get("IsEnabled", True))
    has_range = props["Maximum"] > 0
    nodes = {n["Name"]: n["Rect"] for n in walk(record["layout"]) if n.get("Name")}
    layout_rect = record["layout"].get("Rect") or {}
    layout_w = layout_rect.get("Width", 0)
    # A frame of another scale than the capture's computer is WinUI's layout at 100 percent, enlarged: whole units.
    slack = 0.5 / (1 if record["scale_mode"] == "viewbox-vector" else spec["scale"]) + 0.01
    mirrored = spec["flow_direction"] == "RightToLeft"
    is_horiz = way == "Horizontal"
    along = ("X", "Width") if is_horiz else ("Y", "Height")
    cross = ("Y", "Height") if is_horiz else ("X", "Width")
    first, other = (0, 1) if is_horiz else (1, 0)

    def positive_ref(part_name):
        r = nodes.get(way + part_name)
        return r is not None and r[along[1]] > 0 and r[cross[1]] > 0

    if mode != "None" and not nodes:
        raise AssertionError(f"{spec['id']}: reference layout has no named parts")
    if mode == "MouseIndicator":
        for req in ("SmallDecrease", "SmallIncrease"):
            if not positive_ref(req):
                raise AssertionError(f"{spec['id']}: WinUI missing required part {way + req}")
        if positive_ref("Thumb") != has_range:
            raise AssertionError(f"{spec['id']}: WinUI Thumb presence mismatches Maximum={props['Maximum']}")
    elif mode == "TouchIndicator":
        if positive_ref("PanningThumb") != has_range:
            raise AssertionError(f"{spec['id']}: WinUI PanningThumb presence mismatches Maximum={props['Maximum']}")

    for i, part in enumerate(PARTS):
        rect = nodes.get(way + part)
        ours = values[4 * i:4 * i + 4]
        if rect is None or rect[along[1]] <= 0 or rect[cross[1]] <= 0:
            if ((mode == "MouseIndicator" and part != "PanningThumb") or (part == "PanningThumb" and not has_range)) and any(v != 0 for v in ours):
                raise AssertionError(f"{spec['id']}: SDK {part} non-zero when WinUI part is empty: {ours}")
            continue
        if ours[2] <= ours[0] or ours[3] <= ours[1]:
            raise AssertionError(f"{spec['id']}: SDK {part} rect is empty: {ours}")
        start = rect[along[0]]
        if mirrored and is_horiz:  # WinUI counts from the right edge there, and the SDK from the left
            start = layout_w - start - rect[along[1]]
        got, want = (ours[first], ours[first + 2]), (start, start + rect[along[1]])
        if any(abs(a - b) > slack for a, b in zip(got, want)):
            raise AssertionError(f"{spec['id']}: {part} SDK {got}, WinUI {want}")
        c_start = rect[cross[0]]
        if mirrored and not is_horiz:
            c_start = layout_w - c_start - rect[cross[1]]
        c_got, c_want = (ours[other], ours[other + 2]), (c_start, c_start + rect[cross[1]])
        if part == "Thumb":
            if c_want[0] < c_got[0] - slack or c_want[1] > c_got[1] + slack:
                raise AssertionError(f"{spec['id']}: {part} cross SDK {c_got}, WinUI {c_want}")
        elif any(abs(a - b) > slack for a, b in zip(c_got, c_want)):
            raise AssertionError(f"{spec['id']}: {part} cross SDK {c_got}, WinUI {c_want}")

    # Root peer checks (SDK and WinUI reference).
    want_root_flags = STATE_CONTROL | (STATE_ENABLED if enabled else 0)
    if name != way or role != ROLE_SCROLLBAR or state_flags != want_root_flags or inventory_id != "classic-controls:ScrollBar":
        raise AssertionError(f"{spec['id']}: root peer ({name!r}, role={role}, flags={state_flags:#x}, inv={inventory_id!r})")
    want_range = (
        props["Value"] * 65536, 0, props["Maximum"] * 65536,
        props.get("SmallChange", 10) * 65536, props.get("LargeChange", 100) * 65536,
        int(not enabled),
    )
    if range_vals != want_range:
        raise AssertionError(f"{spec['id']}: RangeValue {range_vals}, want {want_range}")
    auto = record["automation"]
    if auto.get("ControlType") != "ScrollBar":
        raise AssertionError(f"{spec['id']}: WinUI root ControlType is {auto.get('ControlType')!r}")
    if auto.get("Name") != way:
        raise AssertionError(f"{spec['id']}: WinUI root Name is {auto.get('Name')!r}")
    if auto.get("IsEnabled") is not enabled:
        raise AssertionError(f"{spec['id']}: WinUI root IsEnabled is {auto.get('IsEnabled')!r}")
    if "range_value" not in record or abs(float(record["range_value"]) - range_vals[0] / 65536) > 1e-4:
        raise AssertionError(f"{spec['id']}: WinUI range_value={record.get('range_value')!r}, SDK={range_vals[0] / 65536}")
    if "RangeValue" not in (auto.get("Patterns") or ()):
        raise AssertionError(f"{spec['id']}: WinUI root missing RangeValue pattern: {auto.get('Patterns')!r}")

    # Child peer checks: SDK exposes all 5 child slots with control-element and enabled flags matching WinUI.
    if child_count != 5:
        raise AssertionError(f"{spec['id']}: SDK child_count={child_count}, want 5")
    want_visible = [(f"{way} {p}", "Thumb" if p == "Thumb" else "Button")
                    for p in PART_NAMES if p != "Thumb" or has_range]
    if mode != "MouseIndicator":
        want_visible = []
    got_visible = []
    for i, part_label in enumerate(PART_NAMES):
        off = 196 + i * 44
        c_role, c_flags, c_pat = struct.unpack_from("<iII", data, off)
        c_name = data[off + 12:off + 44].split(b"\0", 1)[0].decode()
        want_name = f"{way} {part_label}"
        want_role = ROLE_THUMB if part_label == "Thumb" else ROLE_BUTTON
        want_pat = 0 if part_label == "Thumb" else PAT_INVOKE
        if c_name != want_name or c_role != want_role or c_pat != want_pat or bool(c_flags & STATE_ENABLED) != enabled:
            raise AssertionError(f"{spec['id']}: SDK child[{i}] ({c_name!r}, role={c_role}, pat={c_pat}, flags={c_flags:#x})")
        if c_flags & STATE_CONTROL:
            got_visible.append((c_name, "Thumb" if c_role == ROLE_THUMB else "Button"))
    raw_children = auto.get("Children") or ()
    ref_children = [(n["Name"], n["ControlType"]) for n in raw_children]
    if ref_children != want_visible or got_visible != want_visible:
        raise AssertionError(f"{spec['id']}: children SDK {got_visible}, WinUI {ref_children}, want {want_visible}")
    for child in raw_children:
        want_child_enabled = enabled or child["ControlType"] == "Thumb"
        if child.get("IsEnabled") is not want_child_enabled:
            raise AssertionError(f"{spec['id']}: WinUI child {child.get('Name')!r} IsEnabled={child.get('IsEnabled')!r}")
        if ("Invoke" in (child.get("Patterns") or ())) != (child["ControlType"] != "Thumb"):
            raise AssertionError(f"{spec['id']}: WinUI child {child.get('Name')!r} Patterns={child.get('Patterns')!r}")


def check_frame(spec, windows, sdk, width, height):
    """The same ink in the same place, and nothing where WinUI draws nothing."""
    if len(windows) != 4 * width * height or len(sdk) != len(windows):
        raise AssertionError(f"{spec['id']}: {len(windows)} and {len(sdk)} bytes")
    if max(abs(a - b) for a, b in zip(windows[:3], sdk[:3])) > 2:
        raise AssertionError(f"{spec['id']}: the ground is {list(windows[:3])} and {list(sdk[:3])}")
    whole = (0, 0, width, height)
    theirs, ours = spread(windows, whole, width), spread(sdk, whole, width)
    if (theirs[0] is None) != (ours[0] is None):
        raise AssertionError(f"{spec['id']}: ink SDK {ours}, WinUI {theirs}")
    if theirs[0] is None:
        return 0.0
    if any(abs(a - b) > 1 for a, b in zip(theirs[0], ours[0])):
        raise AssertionError(f"{spec['id']}: ink SDK {ours[0]}, WinUI {theirs[0]}")
    left, top, right, bottom = theirs[0]
    total = sum(abs(windows[4 * (y * width + x) + k] - sdk[4 * (y * width + x) + k])
                for y in range(top, bottom + 1) for x in range(left, right + 1) for k in range(3))
    mean = total / (3 * (right - left + 1) * (bottom - top + 1))
    if mean > 8:
        raise AssertionError(f"{spec['id']}: the bar differs by {mean:.1f} levels, limit 8")
    return mean
