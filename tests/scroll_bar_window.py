"""Real WinUI scroll bars against the SDK's: the case matrix, the places of the parts, and the pictures."""
import struct

DUMP = 24 * 4 + 4 + 32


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
             "bar_value": props["Value"], "bar_mode": MODES.index(props["IndicatorMode"]), "bar_width": props["Width"],
             "bar_height": props["Height"], "bar_enabled": int(props.get("IsEnabled", True))}
    return "".join(f"{key}={value}\n" for key, value in lines.items())


def check_dump(spec, data, record):
    """Each part that WinUI lays out has the SDK's place, to half a device pixel, and the peer its role and name."""
    if len(data) != DUMP:
        raise AssertionError(f"{spec['id']}: the dump has {len(data)} bytes")
    values = [v / 65536 for v in struct.unpack_from("<24i", data)]
    role, = struct.unpack_from("<i", data, 96)
    way = spec["properties"]["Orientation"]
    nodes = {n["Name"]: n["Rect"] for n in walk(record["layout"]) if n.get("Name")}
    # A frame of another scale than the capture's computer is WinUI's layout at 100 percent, enlarged: whole units.
    slack = 0.5 / (1 if record["scale_mode"] == "viewbox-vector" else spec["scale"]) + 0.01
    mirrored = spec["flow_direction"] == "RightToLeft" and way == "Horizontal"
    along = ("X", "Width") if way == "Horizontal" else ("Y", "Height")
    first = 0 if way == "Horizontal" else 1
    for i, part in enumerate(PARTS):
        rect = nodes.get(way + part)
        ours = values[4 * i:4 * i + 4]
        if rect is None or rect[along[1]] <= 0:
            continue
        start = rect[along[0]]
        if mirrored:  # WinUI counts from the right edge there, and the SDK from the left
            start = record["layout"]["Rect"]["Width"] - start - rect[along[1]]
        got, want = (ours[first], ours[first + 2]), (start, start + rect[along[1]])
        if any(abs(a - b) > slack for a, b in zip(got, want)):
            raise AssertionError(f"{spec['id']}: {part} SDK {got}, WinUI {want}")
    # What a screen reader finds inside: tests/fixtures/scroll_bar.c holds the SDK's bar to the same five.
    inside = [n["Name"] for n in record["automation"].get("Children") or ()]
    want = [f"{way} {part}" for part in ("Small Decrease", "Large Decrease", "Thumb", "Large Increase", "Small Increase")
            if part != "Thumb" or spec["properties"]["Maximum"] > 0]
    if inside != (want if spec["properties"]["IndicatorMode"] == "MouseIndicator" else []):
        raise AssertionError(f"{spec['id']}: WinUI has {inside} inside")
    name = data[100:].split(b"\0", 1)[0].decode()
    if name != way or role <= 0:
        raise AssertionError(f"{spec['id']}: the peer is {name!r} with role {role}")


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
