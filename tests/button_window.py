"""The cases of reference/cases/buttons.json in every theme and scale, and what the picture and the peer of each have to say."""
import re
from pathlib import Path

from scroll_window import walk

ROOT = Path(__file__).resolve().parent.parent
COMMON = ("Normal", "PointerOver", "Pressed", "Disabled")
CHECKED = tuple(kind + state for kind in ("Checked", "Indeterminate") for state in ("", "PointerOver", "Pressed", "Disabled"))
STATES = {"RepeatButton": COMMON, "ToggleButton": COMMON + CHECKED, "HyperlinkButton": COMMON}
LOOKS = ("button-Symbol", "button-SymbolLabel", "button-SymbolLabelRtl", "repeat_button-Focus", "toggle_button-Focus", "hyperlink_button-Focus")
PEERS = {"Button": ("Button", "Invoke", "controls:Button", "Button"), "RepeatButton": ("Button", "Invoke", "controls:RepeatButton", "RepeatButton"),
         "ToggleButton": ("Button", "Toggle", "controls:ToggleButton", "ToggleButton"),
         "HyperlinkButton": ("Hyperlink", "Invoke", "controls:HyperlinkButton", "Hyperlink")}
SYMBOL = "CaretSolidLeft"


def symbol(scale):
    """The size of the drawing that the kit takes at a scale, and its path."""
    side = 20 if scale * 16 > 18 else 16
    text = (ROOT / "icons/regular" / (SYMBOL + (".20.svg" if side == 20 else ".svg"))).read_text(encoding="utf-8")
    return side, re.search(r' d="([^"]+)"', text).group(1)


def _at_scale(node, scale):
    if node["control"] == "PathIcon":
        side, data = symbol(scale)
        return {**node, "properties": {"Data": data, "Width": side, "Height": side}}
    if not node.get("children"):
        return node
    return {**node, "children": [_at_scale(child, scale) for child in node["children"]]}


def state_matrix(specs):
    drawn = [s for s in specs.values() if not s["id"].startswith("buttons-script-")]
    states = [s for s in drawn if s.get("state")]
    if sorted((s["control"], s["state"]) for s in states) != sorted((kind, state) for kind, names in STATES.items() for state in names):
        raise AssertionError("Expected one case for each state of each kind of button")
    if sorted(s["id"] for s in drawn if not s.get("state")) != sorted(LOOKS):
        raise AssertionError("Missing or duplicate look of a button")
    for spec in drawn:
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**_at_scale(spec, pct / 100), "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def lines(spec, link="000000"):
    """What control-shots needs to draw the same. link is the colour that Windows gives links in a contrast theme."""
    inside = [node["properties"] for node in _nodes(spec)]
    label = spec["properties"].get("Content") or next((p["Text"] for p in inside if "Text" in p), "")
    return [f"button_label={label}", f"button_symbol={int(any('Data' in p for p in inside))}",
            f"button_name={spec['properties'].get('AutomationProperties.Name', '')}",
            f"button_focus={int(bool(spec.get('script')))}", f"button_link={link}", "button_dump=1"]


KEYS = {"Space": 32, "Enter": 13, "Escape": 27, "A": 65}
STEPS = {"pointer_click": "P", "pointer_down": "p", "pointer_up": "u", "focus": "F", "touch_tap": "T", "pen_tap": "N", "pen_barrel_tap": "B",
         "key_press": "K", "key_down": "D", "key_up": "U"}


def script_lines(spec):
    """The script of a case for control-shots, a letter for each step and the key of a step of the keyboard."""
    done = []
    for step in spec["script"]:
        letter = ("m" if "x" in step else "M") if step["action"] == "pointer_move" else STEPS[step["action"]]
        done.append(f"button_step={letter}{KEYS[step['key']] if 'key' in step else ''}")
    return done


def check_script(spec, data, record):
    """What a program is told in each step, in order, and the state and the focus at the end, against WinUI's own record."""
    log, told = record["script_log"], {"Click", "Checked", "Unchecked", "Indeterminate"}
    want = [f"{event['Step'].split(':')[0]} {event['Event']}" for event in log["Events"] if event["Event"] in told]
    checked = record.get("is_checked") if spec["control"] == "ToggleButton" else False
    want.append(f"{'Indeterminate' if checked is None else 'On' if checked else 'Off'} {int(log['FinalState']['focused'] != 'none')}")
    own = data.decode("ascii").splitlines()
    if len(want) < 6:
        raise AssertionError(f"{spec['id']}: WinUI told {want}")
    if own != want:
        raise AssertionError(f"{spec['id']}: told {own}, WinUI told {want}")


def _nodes(spec):
    yield spec
    for child in spec.get("children") or []:
        yield from _nodes(child)


def check_button_dump(spec, data, record):
    """The peer, against WinUI's own."""
    kind, pattern, inventory, class_name = PEERS[spec["control"]]
    peers = [n for n in walk(record["automation"]) if n["ControlType"] == kind and pattern in n["Patterns"]]
    if len(peers) != 1:
        raise AssertionError(f"{spec['id']}: WinUI has {len(peers)} peers of type {kind} with {pattern}")
    real = peers[0]
    if spec["control"] != "Button" and record["peer_class"] != class_name:
        raise AssertionError(f"{spec['id']}: WinUI's peer is a {record['peer_class']}")
    want = [kind, pattern, real["Name"], str(int(real["IsEnabled"])), real.get("ToggleState") or "", inventory, class_name]
    own = data.decode("utf-8").rstrip("\0").split("\0")
    own += [""] * (len(want) - len(own))
    if own != want:
        raise AssertionError(f"{spec['id']}: peer {own}, WinUI's {want}")


def _box(rect, scale, width, height, grow):
    return (max(0, int(rect["X"] * scale) - grow), max(0, int(rect["Y"] * scale) - grow),
            min(width, round((rect["X"] + rect["Width"]) * scale) + grow), min(height, round((rect["Y"] + rect["Height"]) * scale) + grow))


def _far(a, b):
    return max(abs(a[c] - b[c]) for c in range(3))


def content(spec, record):
    """Where WinUI put the symbol and the text of the button, from the left of the frame."""
    found = []
    for node in walk(record["layout"]):
        if node["Type"].rsplit(".", 1)[-1] == "TextBlock" or node["Name"] == "Symbol":
            at = node["Rect"]
            if spec["flow_direction"] == "RightToLeft":
                at = {**at, "X": spec["frame"]["width"] - at["X"] - at["Width"]}
            found.append(("symbol" if node["Name"] == "Symbol" else "text", at))
    return found


def _ink(pixels, width, box):
    """The ground of a part of a picture, its ink (the colour that is farthest from it) and where that ink is."""
    left, top, right, bottom = box
    seen = {(x, y): pixels[(y * width + x) * 4:(y * width + x) * 4 + 3] for y in range(top, bottom) for x in range(left, right)}
    ground = max(set(seen.values()), key=list(seen.values()).count)
    ink = max(seen.values(), key=lambda p: _far(p, ground))
    far = _far(ink, ground)
    marks = [at for at, p in seen.items() if far and _far(p, ground) * 2 > far]
    place = (min(x for x, _ in marks), min(y for _, y in marks), max(x for x, _ in marks), max(y for _, y in marks)) if marks else None
    return ground, ink, place


def check_pixels(spec, real, own, record):
    """A button under the pointer is five levels from one at rest, so these limits are narrower than that.
    Around the content all but the round corners is WinUI's, and the symbol and the text have its ink, its ground and its place."""
    cid, scale = spec["id"], spec["scale"]
    width, height = (round(spec["frame"][k] * scale) for k in ("width", "height"))
    if len(real) != len(own) or len(real) != width * height * 4:
        raise AssertionError(f"{cid}: {len(own)} bytes, WinUI has {len(real)}")
    parts, inside = content(spec, record), set()
    if not parts:
        raise AssertionError(f"{cid}: WinUI shows neither a symbol nor a text")
    for name, rect in parts:
        box = _box(rect, scale, width, height, 2)
        inside.update((x, y) for y in range(box[1], box[3]) for x in range(box[0], box[2]))
        theirs, ours = _ink(real, width, box), _ink(own, width, box)
        if theirs[2] is None or ours[2] is None or _far(theirs[1], theirs[0]) < 24:
            raise AssertionError(f"{cid}: no ink in the {name}: WinUI {theirs}, own {ours}")
        if _far(theirs[0], ours[0]) > 2:
            raise AssertionError(f"{cid}: the ground of the {name} is {tuple(ours[0])}, WinUI's {tuple(theirs[0])}")
        if _far(theirs[1], ours[1]) > 40:
            raise AssertionError(f"{cid}: the ink of the {name} is {tuple(ours[1])}, WinUI's {tuple(theirs[1])}")
        if max(abs(a - b) for a, b in zip(theirs[2], ours[2])) > max(1, scale):
            raise AssertionError(f"{cid}: the {name} is at {ours[2]}, WinUI's at {theirs[2]}")
    check_around(spec, real, own, inside)


def check_around(spec, real, own, inside=frozenset()):
    """All but the content. The reference enlarges a layout of 100 %, so at 150 % its border is a pixel and a half, and a focus visual
    ends on half pixels. The kit draws whole pixels there, as WinUI does on a screen of 150 % (native-dpi.json): the pixel of the border
    that is half covered is not compared, nor is a focus visual, which the other scales show. The outermost pixel may be the half covered one
    as well (the enlarged edge falls on either side of it): then two to three fifths of it
    are what lies outside, the rest is the border, and it has no other colour."""
    cid, scale = spec["id"], spec["scale"]
    width, height = (round(spec["frame"][k] * scale) for k in ("width", "height"))
    limits = [3] * (width * height)
    outside = {}
    if scale != int(scale):
        left, top = (round((spec["frame"][k] - spec["properties"][k.title()]) / 2 * scale) for k in ("width", "height"))
        reach = 7 if spec["properties"].get("IsTabStop", True) else 0
        for y in range(top - reach, height - top + reach):
            for x in range(left - reach, width - left + reach):
                edge = min(x - left, width - left - 1 - x, y - top, height - top - 1 - y)
                if edge < 2:
                    limits[y * width + x] = 24 if edge == 0 else 255
                if edge == 0:
                    outside[x, y] = (x + (x == width - left - 1) - (x == left), y + (y == height - top - 1) - (y == top))
    def pixel(picture, x, y):
        return picture[(y * width + x) * 4:(y * width + x) * 4 + 3]

    def half_covered(x, y):
        if (x, y) not in outside:
            return False
        border, beyond = pixel(own, x, y), pixel(own, *outside[x, y])
        return any(_far(pixel(real, x, y), [a + (b - a) * share / 50 for a, b in zip(border, beyond)]) <= 8 for share in range(20, 31))

    wrong = [(x, y) for y in range(height) for x in range(width) if (x, y) not in inside and
             _far(pixel(real, x, y), pixel(own, x, y)) > limits[y * width + x] and not half_covered(x, y)]
    # Each of the four corners, of the button and of a focus visual, is an arc of a few pixels that two rasterizers smooth differently.
    if len(wrong) > (80 if spec.get("script") else 40) * scale:
        rows = {}
        for x, y in wrong:
            rows.setdefault(y, []).append(x)
        most = sorted(rows, key=lambda y: -len(rows[y]))[:4]
        told = "; ".join(f"row {y}: {len(rows[y])} from {rows[y][0]}, in the middle WinUI {tuple(real[at:at + 3])} and SDK {tuple(own[at:at + 3])}"
                         for y in most for at in [(y * width + rows[y][len(rows[y]) // 2]) * 4])
        raise AssertionError(f"{cid}: {len(wrong)} pixels around the content differ from WinUI (blue, green, red): {told}")
