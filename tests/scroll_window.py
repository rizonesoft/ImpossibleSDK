"""The cases of reference/cases/scroll_view.json in every theme and scale, and what a ScrollView's dump has to say."""
import struct

STATES = ("NoIndicator", "TouchIndicator", "MouseIndicator", "ScrollBarsSeparatorCollapsed", "ScrollBarsSeparatorCollapsedDisabled",
          "ScrollBarsSeparatorExpanded", "ScrollBarsSeparatorDisplayedWithoutAnimation", "ScrollBarsSeparatorExpandedWithoutAnimation",
          "ScrollBarsSeparatorCollapsedWithoutAnimation", "ContentClipped", "ContentNotClipped")
# The pinned source has these and the released package does not. Its own picture of each comes another way: see real().
NOT_IN_PACKAGE = {"ContentClipped": "visual state 'ContentClipped' not found on ScrollView",
                  "ContentNotClipped": "unknown property 'CanContentRenderOutsideBounds' on ScrollView"}
VIEWS = ("end", "offset", "rtl", "zoom")
DUMP = 14 * 4


def state_matrix(specs):
    states = [s for s in specs.values() if s.get("state")]
    views = [s for s in specs.values() if not s.get("state")]
    if sorted(s["state"] for s in states) != sorted(STATES):
        raise AssertionError("Expected one scroll view case per template state")
    if sorted(s["id"] for s in views) != ["scroll_view-" + v for v in VIEWS]:
        raise AssertionError("Missing or duplicate scroll view offset")
    for spec in states + views:
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def real(spec):
    """What the released WinUI is asked for, to show what this case shows. Its ScrollView always clips, so without a state it shows
    ContentClipped. ContentNotClipped shows the content as if no view were around it, and so the content alone is asked for, at its place."""
    if spec.get("state") not in NOT_IN_PACKAGE:
        return spec
    alone = {key: value for key, value in spec.items() if key != "state"}
    if spec["state"] == "ContentNotClipped":
        size, view, content = spec["frame"], spec["properties"], spec["children"][0]
        left, top = (size["width"] - view["Width"]) / 2, (size["height"] - view["Height"]) / 2
        alone = {key: value for key, value in alone.items() if key != "children"}
        alone |= {"control": content["control"], "properties": {**content["properties"], "HorizontalAlignment": "Left", "VerticalAlignment": "Top", "Margin": [left, top, 0, 0]}}
    return alone


def walk(node):
    yield node
    for child in node["Children"]:
        yield from walk(child)


def places(spec, record):
    """Where WinUI's named elements stand from the left of the frame. A frame that is read from right to left counts from its right."""
    found = {node["Name"]: node["Rect"] for node in walk(record["layout"]) if node["Name"]}
    if spec["flow_direction"] != "RightToLeft":
        return found
    return {name: {**at, "X": spec["frame"]["width"] - at["X"] - at["Width"]} for name, at in found.items()}


def check_scroll_dump(spec, data, record):
    """The place, the content's place and the automation peer, against WinUI's own element and peer trees."""
    cid = spec["id"]
    if len(data) != DUMP:
        raise AssertionError(f"{cid}: {len(data)} bytes of dump")
    numbers = struct.unpack("<14i", data)
    place, origin, zoom = [n / 65536 for n in numbers[:4]], [n / 65536 for n in numbers[4:6]], numbers[6] / 65536
    layout = places(spec, record)
    board = layout["Board"]
    if any(abs(a - b) > 0.51 for a, b in zip(origin, (board["X"], board["Y"]))):
        raise AssertionError(f"{cid}: the content stands at {origin}, WinUI's at {board}")
    size = spec["children"][0]["properties"]
    if abs(board["Width"] - size["Width"] * zoom) > 0.51:
        raise AssertionError(f"{cid}: zoom {zoom}, WinUI's content is {board['Width']} wide")
    if spec.get("state") == "ContentNotClipped":
        return  # WinUI's picture has no view in it
    outer = layout["PART_ScrollPresenter"]
    want = [outer["X"], outer["Y"], outer["X"] + outer["Width"], outer["Y"] + outer["Height"]]
    if any(abs(a - b) > 0.01 for a, b in zip(place, want)):
        raise AssertionError(f"{cid}: the viewport is {place}, WinUI's {want}")
    peers = [n for n in walk(record["automation"]) if "Scroll" in n["Patterns"]]
    if len(peers) != 1:
        raise AssertionError(f"{cid}: WinUI has {len(peers)} peers that scroll")
    if peers[0]["ControlType"] != "Pane" or not numbers[11] or not numbers[12] or bool(numbers[13]) != peers[0]["IsEnabled"]:
        raise AssertionError(f"{cid}: peer {numbers[11:]} differs from WinUI's {peers[0]}")


def check_pixels(cid, real, own):
    """Flat colours and straight edges: only the round corners may differ, by their antialiasing."""
    if len(real) != len(own) or not real:
        raise AssertionError(f"{cid}: {len(own)} bytes, WinUI has {len(real)}")
    count = len(real) // 4
    wrong = sum(1 for i in range(0, len(real), 4) if max(abs(real[i + c] - own[i + c]) for c in range(3)) > 8)
    if wrong > max(24, count // 500):
        raise AssertionError(f"{cid}: {wrong} of {count} pixels differ from WinUI")
    if real == real[:4] * count:
        raise AssertionError(f"{cid}: WinUI's frame is empty")
