"""The cases of reference/cases/navigation_view.json in every theme and scale, and a real NavigationView's picture against the SDK's.
Where its parts stand, what a screen reader hears and how it moves is held in tests/test_nav_trace.py, step by step."""
import calendar_window

CASES = 31
PANES = {"Left": 1, "Top": 2, "LeftCompact": 3, "LeftMinimal": 4}  # IM_NAV_PANE_*
ENTRIES = {name: i + 1 for i, name in enumerate(("Home", "Group", "Mail", "Inbox", "Sent", "Archive", "Older", "Line", "Off", "Plain", "Help"))}  # GALLERY_LOOK_*
ITEM = 4
PARTS = {"NavigationViewBackButton": 1, "TogglePaneButton": 2, "PaneAutoSuggestButton": 3, "TopNavOverflowButton": 5}  # IM_NAV_PART_*


def state_matrix(specs):
    if len(specs) != CASES:
        raise AssertionError(f"Expected {CASES} looks of a navigation view, got {len(specs)}")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def control_file(spec, width, height, colors, fonts):
    look = spec["properties"]["Navigation"]
    part = look.get("part")
    lines = {"kind": "NavigationView", "theme": spec["theme"], "scale_pct": round(spec["scale"] * 100), "flow": spec["flow_direction"],
             "frame_w": width, "frame_h": height, "ctrl_w": spec["frame"]["width"], "ctrl_h": spec["frame"]["height"], "accents": ",".join(colors),
             "font": fonts[0], "semibold": fonts[1], "text_percent": look.get("text", 100),
             "nav_pane": PANES[look["pane"]], "nav_open": int(look.get("open", False)), "nav_full": int(look.get("full", False)),
             "nav_back": int(look.get("full", False) and look.get("back", True)), "nav_more": int(look.get("more", False)),
             "nav_chosen": ENTRIES[look["chosen"]] if "chosen" in look else 0, "nav_expanded": sum(1 << ENTRIES[name] for name in look.get("expanded", ()) if name not in look.get("closed", ())),
             "nav_part": 0 if part is None else PARTS.get(part, ITEM), "nav_item": ENTRIES.get(part, 0), "nav_pressed": int(look.get("state", "").startswith("Pressed"))}
    return "".join(f"{key}={value}\n" for key, value in lines.items())


peers = calendar_window.peers
FLAT = 3  # levels of 255, where neither picture has an edge
MEAN = 72  # a letter as a symbol gives 69 at most beside its plate in a contrast theme; a heading one pixel too low gave 72 to 116
MEAN_ENLARGED = 95  # WinUI's picture of another scale is that of 100 % enlarged, so a baseline or a mark there is up to one and a half pixels off: 90 at most


def signs(record, larger=False):
    """Where WinUI draws a sign of its own font or a moving picture, in units. The SDK has other drawings of them, so there only the ink counts.
    So it is with a badge beside a larger text: WinUI cuts the digit off at 16 units, and the SDK's badge grows with it."""
    found = []

    def walk(node, x, y, ours):
        at = node["Rect"]
        ours = ours or node["Name"] in ENTRIES and node["Type"].endswith("NavigationViewItem")
        if node["Visibility"] != "Visible":
            return
        search = node["Name"] == "PaneAutoSuggestButton"  # its sign is a text there
        if at["Width"] and at["Height"] and (node["Type"].endswith("AnimatedIcon") or node["IsIcon"] and not ours or search and at["Width"] > 16 or larger and node["Type"].endswith("InfoBadge")):
            if search:
                at = {"X": at["X"] + at["Width"] / 2 - 8, "Y": at["Y"] + at["Height"] / 2 - 8, "Width": 16, "Height": 16}
            if node["Type"].endswith("InfoBadge"):
                at = {"X": at["X"] - 6, "Y": at["Y"] - 4, "Width": at["Width"] + 8, "Height": at["Height"] + 8}
            found.append((at["X"] + x, at["Y"] + y, at["Width"], at["Height"]))
        for child in node["Children"]:
            walk(child, x, y, ours)

    walk(record["layout"], 0, 0, False)
    if "list" in record:
        walk(record["list"], record["list_at"]["X"], record["list_at"]["Y"], False)
    return found


def around(record):
    """Beside a list that pops up there is its shadow, which is no part of the picture that WinUI gives of a window of its own."""
    if "list_at" not in record:
        return []
    x, y, w, h = (record["list_at"][k] for k in ("X", "Y", "Width", "Height"))
    far = 40
    return [(x - far, y - far, w + 2 * far, far), (x - far, y + h, w + 2 * far, far), (x - far, y, far, h), (x + w, y, far, h)]


def ink(picture, width, height, scale, place):
    """Whether anything stands out in the middle of a place."""
    left, top, right, bottom = (round(v * scale) for v in (place[0], place[1], place[0] + place[2], place[1] + place[3]))
    seen = [picture[4 * (y * width + x):][:3] for y in range(max(top, 0), min(bottom, height)) for x in range(max(left, 0), min(right, width))]
    return len(seen) > 0 and max(max(p[k] for p in seen) - min(p[k] for p in seen) for k in range(3)) > 24


def check_frame(spec, windows, sdk, width, height, record):
    if len(windows) != 4 * width * height or len(sdk) != len(windows):
        raise AssertionError(f"{spec['id']}: {len(windows)} and {len(sdk)} bytes")
    places = signs(record, spec["properties"]["Navigation"].get("text", 100) > 100)
    for place in places:
        there, here = (ink(picture, width, height, spec["scale"], place) for picture in (windows, sdk))
        if there != here:
            raise AssertionError(f"{spec['id']}: the sign at {place} is drawn by {'WinUI' if there else 'the SDK'} only")
    flat, mean = calendar_window.apart(windows, sdk, width, height, spec["scale"], [(x - 2, y - 2, w + 4, h + 4) for x, y, w, h in places] + around(record))
    if flat[0] > FLAT or mean[0] > (MEAN if spec["scale"] == 1 else MEAN_ENLARGED):
        raise AssertionError(f"{spec['id']}: a colour differs by {flat[0]:.0f} at {flat[1]}, a square of three units by {mean[0]:.0f} at {mean[1]}")
    return flat[0], mean[0]
