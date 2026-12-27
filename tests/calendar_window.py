"""A real CalendarView against the SDK's: the case matrix, the peers of each zoom with their places, and the pictures."""
STATES = {"Normal", "Disabled", "ViewChanged", "ViewChanging", "Month", "Year", "Decade"}
THREE = {"Light", "Dark", "Contrast"}
# The look of samples/gallery/calendar_view.c for a case that has no state of the template.
LOOKS = {"calendar_view-day-hovered": "PointerOver", "calendar_view-day-focus": "Focus", "calendar_view-header-hovered": "HeaderPointerOver",
         "calendar_view-today": "Today"}
ROLES = {"Button": 1, "Calendar": 2, "Text": 21, "DataItem": 30}
PATTERNS = {"Invoke": 1, "Value": 4, "Selection": 32, "SelectionItem": 64, "Scroll": 128, "ScrollItem": 256, "Grid": 512, "GridItem": 1024,
            "Table": 2048, "TableItem": 4096}
ENABLED = 1


def state_matrix(specs):
    """Each case in the light, dark and contrast themes at four scales."""
    if {s["state"] for s in specs.values() if s.get("state")} != STATES or {i for i, s in specs.items() if not s.get("state")} != set(LOOKS):
        raise AssertionError("A calendar case is missing")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def look(spec):
    return spec.get("state") or LOOKS[spec["id"].rsplit("-", 2)[0]]


def control_file(spec, width, height, colors, today, fonts, link="8080FF"):
    lines = {"kind": "CalendarView", "theme": spec["theme"], "scale_pct": round(spec["scale"] * 100), "flow": spec["flow_direction"],
             "frame_w": width, "frame_h": height, "ctrl_w": spec["frame"]["width"] - 16, "ctrl_h": spec["frame"]["height"] - 16,
             "accents": ",".join(colors), "calendar_look": look(spec), "calendar_today": today, "font": fonts[0], "semibold": fonts[1]}
    if spec["theme"] == "Contrast":
        lines["button_link"] = link  # the colour of links, which WinUI gives the days of other months
    return "".join(f"{key}={value}\n" for key, value in lines.items())


def walk(program, run):
    """Works the window of gallery --calendar with tests/fixtures/calendar_walk.c, and refuses it with each step that went wrong."""
    done = run([str(program), "--calendar"], capture_output=True, text=True, timeout=300)
    if (done.returncode, done.stdout) != (0, "gallery --calendar was worked to its end\n"):
        raise AssertionError(f"gallery --calendar, {done.returncode}: {done.stdout}{done.stderr}")


def peers(data):
    """What control-shots wrote: depth, role, state, patterns, the place in units and the name of each peer."""
    found = []
    for line in data.decode("utf-8").splitlines():
        *numbers, name = line.split(" ", 8)
        depth, role, state, patterns, *place = map(int, numbers)
        found.append((depth, role, bool(state & ENABLED), patterns, tuple(v / 65536 for v in place), name))
    return found


def check_dump(spec, data, record):
    """The same peers in the same order, each with WinUI's kind, name, patterns and place, to half a device pixel. WinUI's raw ones, which
    are no part of the tree that a screen reader reads, are left out: the texts in a button or a day. So is the pane without a name that its days
    scroll in: here the days are the calendar's own, and Previous, Next and each day's ScrollItem scroll them."""
    own = peers(data)
    slack = 0.5 / (1 if record["scale_mode"] == "render-target" else spec["scale"]) + 0.01
    real = []

    def add(node, depth):
        at, kind = node["Rect"], node["ControlType"]
        if node.get("IsRaw") or kind == "Pane":
            for child in node["Children"]:
                add(child, depth)
            return
        if depth and not (at["Width"] and at["Height"]):  # WinUI keeps items beyond the view, which have no place on the screen
            return
        patterns = sum(PATTERNS[p] for p in node["Patterns"] if p in PATTERNS)
        real.append((depth, ROLES.get(kind, kind), node["IsEnabled"], patterns, (at["X"], at["Y"], at["X"] + at["Width"], at["Y"] + at["Height"]),
                     node["Name"].replace("\u200e", "").replace("\u200f", "")))  # marks of direction, which nobody hears
        for child in node["Children"]:
            add(child, depth + 1)

    add(record["automation"], 0)
    if len(own) != len(real):
        raise AssertionError(f"{spec['id']}: {len(own)} peers, WinUI has {len(real)}: {[(p[1], p[5]) for p in own]}, {[(p[1], p[5]) for p in real]}")
    for ours, theirs in zip(own, real):
        if ours[1] == ROLES["Text"] and not spec["properties"].get("IsEnabled", True):
            theirs = (*theirs[:2], False, *theirs[3:])  # WinUI calls a text enabled whatever it stands in; here what a disabled view holds is disabled
        if ours[:4] != theirs[:4] or ours[5] != theirs[5]:
            raise AssertionError(f"{spec['id']}: peer {ours}, WinUI's {theirs}")
        at, there = ours[4], theirs[4]
        if ours[1] == ROLES["Text"]:  # a weekday's name stands over its days: WinUI's share the row by their widths, and lie up to five units beside them
            if abs(at[0] + at[2] - there[0] - there[2]) > 10:
                raise AssertionError(f"{spec['id']}: {ours[5]!r} at {at}, WinUI's at {there}")
            at, there = at[1::2], there[1::2]
        if any(abs(a - b) > slack for a, b in zip(at, there)):
            raise AssertionError(f"{spec['id']}: {ours[5]!r} at {ours[4]}, WinUI's at {theirs[4]}")


def places(node, kind, names=None, raw=False):
    """The rectangles of the peers of a kind in WinUI's tree, those with one of these names. A raw one is no part of what a screen reader reads."""
    if node["ControlType"] == kind and bool(node.get("IsRaw")) == raw and node["Rect"]["Width"] and (names is None or node["Name"] in names):
        yield tuple(node["Rect"][k] for k in ("X", "Y", "Width", "Height"))
    for child in node["Children"]:
        yield from places(child, kind, names, raw)


def apart(windows, sdk, width, height, scale, skipped=()):
    """Two numbers for a pair of pictures: the largest difference of a colour where both are flat, and the largest one between the means of
    three by three units anywhere, which leaves out where in a pixel two rasterizers put the edge of a letter. `skipped` are rectangles in units."""
    side = max(2, round(3 * scale))
    flat, mean = (0, None), (0, None)
    for channel in range(3):
        a, b = windows[channel::4], sdk[channel::4]
        for top in range(0, height - side + 1, side):
            if a[top * width:(top + side) * width] == b[top * width:(top + side) * width]:
                continue
            for left in range(0, width - side + 1, side):
                x, y = bytearray(), bytearray()
                for row in range(top, top + side):
                    x += a[row * width + left:row * width + left + side]
                    y += b[row * width + left:row * width + left + side]
                if x == y or any(left < (l + w) * scale and left + side > l * scale and top < (t + h) * scale and top + side > t * scale for l, t, w, h in skipped):
                    continue
                off = abs(sum(x) - sum(y)) / (side * side)
                if off > mean[0]:
                    mean = (off, (left, top))
                if off > flat[0] and max(x) - min(x) <= 2 and max(y) - min(y) <= 2:
                    flat = (off, (left, top))
    return flat, mean


FLAT = 3   # levels of 255, where neither picture has an edge
MEAN = 60  # a text of the same letters gives 53 at most, another digit 70 to 140, and the same digit one unit to the right 85 to 108
MEAN_BETWEEN = 90  # and 86 at most where a text begins between two pixels, or in the years, whose names WinUI itself puts one unit up or down
SHAPE = .05  # .04 at most, and .08 for each bar that is missing
SHAPE_BETWEEN = .15  # .125 at most where a bar begins between two pixels


def shape_apart(windows, sdk, width, scale, place, plate=None):
    """The part of the pixels inside of the ring of a day that has colour in one picture and only the ground in the other. A day's corner is ground.
    The plate under the text of a contrast theme ends on whole pixels of the screen. The reference draws in a window of 100 % and enlarges that, so
    there it ends on whole units, and the unit at its edge is left out."""
    left, top, right, bottom = (round(v * scale) for v in (place[0], place[1], place[0] + place[2], place[1] + place[3]))
    ground = [picture[4 * (top * width + left):][:3] for picture in (windows, sdk)]
    other = pixels = 0
    radius = (right - left) / 2 - 3 * scale
    for y in range(top, bottom):
        for x in range(left, right):
            if (x + .5 - (left + right) / 2) ** 2 + (y + .5 - (top + bottom) / 2) ** 2 > radius ** 2:
                continue
            if plate and any(plate[0] - 1 <= x / scale < plate[2] + 1 and abs(y / scale - edge) <= 1 for edge in plate[1::2]):
                continue
            if plate and any(plate[1] - 1 <= y / scale < plate[3] + 1 and abs(x / scale - edge) <= 1 for edge in plate[::2]):
                continue
            pixels += 1
            at = 4 * (y * width + x)
            other += (max(abs(a - b) for a, b in zip(windows[at:at + 3], ground[0])) > 40) != (max(abs(a - b) for a, b in zip(sdk[at:at + 3], ground[1])) > 24)
    return other / pixels


def check_frame(spec, windows, sdk, width, height, record):
    """WinUI's picture and the SDK's. The names of the weekdays are left to check_dump, which knows where they stand. Of a busy day only the
    shape counts: WinUI lays its bars over themselves each time it draws the day again, two times in one run and three in the next."""
    if len(windows) != 4 * width * height or len(sdk) != len(windows):
        raise AssertionError(f"{spec['id']}: {len(windows)} and {len(sdk)} bytes")
    tree = record["automation"]
    busy = {str(int(day[-2:])) for day in spec["properties"].get("Calendar", {}).get("busy", ())}
    days = [place for place in places(tree, "DataItem", busy)] if busy else []
    plates = list(places(tree, "Text", busy, raw=True)) if spec["theme"] == "Contrast" and record["scale_mode"] == "render-target" else []
    for place in days:
        plate = next(((x, y, x + w, y + h) for x, y, w, h in plates if place[0] <= x < place[0] + place[2] and place[1] <= y < place[1] + place[3]), None)
        if (off := shape_apart(windows, sdk, width, spec["scale"], place, plate)) > (SHAPE_BETWEEN if spec["scale"] % 1 else SHAPE):
            raise AssertionError(f"{spec['id']}: {off:.0%} of the busy day at {place} has colour in one picture only")
    flat, mean = apart(windows, sdk, width, height, spec["scale"], [*places(tree, "Text"), *days])
    between = spec["scale"] % 1 or spec["properties"].get("Calendar", {}).get("mode", "Month") != "Month"
    if flat[0] > FLAT or mean[0] > (MEAN_BETWEEN if between else MEAN):
        raise AssertionError(f"{spec['id']}: a colour differs by {flat[0]:.0f} at {flat[1]}, a square of three units by {mean[0]:.0f} at {mean[1]}")
    return flat[0], mean[0]
