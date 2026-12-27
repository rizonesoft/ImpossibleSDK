"""The cases of reference/cases/buttons.json in every theme and scale, and what the picture and the peer of each have to say."""
import math
import re
from pathlib import Path

from scroll_window import walk

ROOT = Path(__file__).resolve().parent.parent
COMMON = ("Normal", "PointerOver", "Pressed", "Disabled")
CHECKED = tuple(kind + state for kind in ("Checked", "Indeterminate") for state in ("", "PointerOver", "Pressed", "Disabled"))
STATES = {"RepeatButton": COMMON, "ToggleButton": COMMON + CHECKED, "HyperlinkButton": COMMON}
LOOKS = ("button-Symbol", "button-SymbolLabel", "button-SymbolLabelRtl", "button-LongLabel", "button-LongLabelRtl",
         "repeat_button-Focus", "toggle_button-Focus", "hyperlink_button-Focus")
PEERS = {"Button": ("Button", "Invoke", "controls:Button", "Button"), "RepeatButton": ("Button", "Invoke", "controls:RepeatButton", "RepeatButton"),
         "ToggleButton": ("Button", "Toggle", "controls:ToggleButton", "ToggleButton"),
         "HyperlinkButton": ("Hyperlink", "Invoke", "controls:HyperlinkButton", "Hyperlink"), "CheckBox": ("CheckBox", "Toggle", "controls:CheckBox", "CheckBox")}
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


KEYS = {"Space": 32, "Enter": 13, "Escape": 27, "A": 65, "Add": 107, "Subtract": 109}
STEPS = {"pointer_click": "P", "pointer_down": "p", "pointer_up": "u", "pointer_move": "M", "focus": "F", "touch_tap": "T", "pen_tap": "N", "pen_barrel_tap": "B",
         "key_press": "K", "key_down": "D", "key_up": "U"}


def script_lines(spec):
    """The script of a case for control-shots, a letter for each step with the key of a step of the keyboard or the place of the mouse."""
    done = [] if spec["control"] != "CheckBox" or spec["properties"].get("IsThreeState") else ["button_two_states=1"]
    for step in spec["script"]:
        done.append(f"button_step={STEPS[step['action']]}{KEYS[step['key']] if 'key' in step else ''}{'{x},{y}'.format(**step) if 'x' in step else ''}")
    return done


def check_script(spec, data, record):
    """What a program is told in each step, in order, and the state and the focus at the end, against WinUI's own record."""
    log, told = record["script_log"], {"Click", "Checked", "Unchecked", "Indeterminate"}
    want = [f"{event['Step'].split(':')[0]} {event['Event']}" for event in log["Events"] if event["Event"] in told]
    checked = record.get("is_checked") if spec["control"] in ("ToggleButton", "CheckBox") else False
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


def _plate(rect, scale):
    """The plate that Windows puts behind a text under a contrast theme: the pixels that are all on it, for the letters, and those that it
    touches. It ends on whole pixels, which are whole units in the enlarged reference, so at 300 % the kit's may be a pixel smaller."""
    ends = [math.floor(rect["X"]) * scale, math.floor(rect["Y"]) * scale,
            math.ceil(rect["X"] + rect["Width"]) * scale, math.ceil(rect["Y"] + rect["Height"]) * scale]
    low, high, less = [math.floor(e) for e in ends], [math.ceil(e) for e in ends], int(scale >= 3)
    return (high[0] + less, high[1] + less, low[2] - less, low[3] - less), (*low[:2], *high[2:])


# What _unlike may find at a scale. Measured on 144 pictures of WinUI on 2026-12-25, the worst was 0.23, 0.20, 0.12 and 0.09. A letter that is not
# there came to 0.37 and more, and a stroke across the letters at 200 and 300 % to 0.21 and more.
UNLIKE = {1.0: 0.30, 1.5: 0.26, 2.0: 0.17, 3.0: 0.13}
STRAIGHT = 1  # EDGE_LIMIT of tests/test_ui.py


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
    """The ground of a part of a picture, its ink (the colour that is farthest from it) and where that ink is: four sevenths of it, so that
    the line under a link, a third of a pixel at 100 %, a half at 150 % and more above that, counts in both pictures or in neither."""
    left, top, right, bottom = box
    seen = {(x, y): pixels[(y * width + x) * 4:(y * width + x) * 4 + 3] for y in range(top, bottom) for x in range(left, right)}
    ground = max(set(seen.values()), key=list(seen.values()).count)
    ink = max(seen.values(), key=lambda p: _far(p, ground))
    far = _far(ink, ground)
    marks = [at for at, p in seen.items() if far and _far(p, ground) * 7 > far * 4]
    place = (min(x for x, _ in marks), min(y for _, y in marks), max(x for x, _ in marks), max(y for _, y in marks)) if marks else None
    return ground, ink, place


def _unlike(real, theirs, own, ours, width, box, scale, enough):
    """The largest difference of ink in any square of three units, from 0 (the same) to 1 (full in one picture and empty in the other). Each
    pixel counts by how far it is on the way from the ground to the ink. The own picture is laid over WinUI's where the ink begins, or a
    pixel beside that when this is more than enough: two rasterizers put the same edge on another part of a pixel, which leaves the ink of a square nearly as it is."""
    left, top, right, bottom = box
    wide, high, side = right - left, bottom - top, max(2, round(3 * scale))

    def shares(pixels, ground, ink):
        way = [ink[c] - ground[c] for c in range(3)]
        length = sum(w * w for w in way)
        return {(x, y): min(1.0, max(0.0, sum((pixels[((y + top) * width + x + left) * 4 + c] - ground[c]) * way[c] for c in range(3)) / length))
                for y in range(high) for x in range(wide)}

    def worst(right_by, down_by):
        sums = [[0.0] * (wide + 1)]
        for y in range(high):
            row, line = 0.0, [0.0]
            for x in range(wide):
                row += one[x, y] - two.get((x + right_by, y + down_by), 0.0)
                line.append(sums[y][x + 1] + row)
            sums.append(line)
        return max(abs(sums[y + side][x + side] - sums[y][x + side] - sums[y + side][x] + sums[y][x])
                   for y in range(high - side + 1) for x in range(wide - side + 1)) / side ** 2
    one, two = shares(real, *theirs[:2]), shares(own, *ours[:2])
    across, down = ours[2][0] - theirs[2][0], ours[2][1] - theirs[2][1]
    least = worst(across, down)
    for x, y in ((x, y) for x in (0, -1, 1) for y in (0, -1, 1) if x or y):
        if least <= enough:
            break
        least = min(least, worst(across + x, down + y))
    return least


def check_ink(spec, real, own, name, rect):
    """A symbol, a mark or a text at a place has WinUI's ink, its ground and its place. Returns the pixels that are its."""
    cid, scale = spec["id"], spec["scale"]
    width, height = (round(spec["frame"][k] * scale) for k in ("width", "height"))
    box = around = _box(rect, scale, width, height, 2)
    if spec["theme"] == "Contrast" and name == "text":
        plate, touched = _plate(rect, scale)
        if _far(*(real[(y * width + x) * 4:][:3] for x, y in ((touched[0] - 2, plate[1]), plate[:2]))) > 2:
            box, around = plate, touched  # what is beside the plate is no letter: it is compared where it stands
    theirs, ours = _ink(real, width, box), _ink(own, width, box)
    if theirs[2] is None or ours[2] is None or _far(theirs[1], theirs[0]) < 24:
        raise AssertionError(f"{cid}: no ink in the {name}: WinUI {theirs}, own {ours}")
    if _far(theirs[0], ours[0]) > 2:
        raise AssertionError(f"{cid}: the ground of the {name} is {tuple(ours[0])}, WinUI's {tuple(theirs[0])}")
    if _far(theirs[1], ours[1]) > 40:
        raise AssertionError(f"{cid}: the ink of the {name} is {tuple(ours[1])}, WinUI's {tuple(theirs[1])}")
    check_strokes(cid, scale, name, real, theirs, own, ours, width, box)
    return {(x, y) for y in range(around[1], around[3]) for x in range(around[0], around[2])}


def check_strokes(cid, scale, name, real, theirs, own, ours, width, box):
    """The place and the strokes of an ink, whatever its colours are."""
    if max(abs(a - b) for a, b in zip(theirs[2], ours[2])) > max(1, scale):
        rows = [[sum(_far(p, ground) * 7 > _far(ink, ground) * 4 for x in range(box[0], box[2]) for p in [pixels[(y * width + x) * 4:][:3]])
                 for y in range(box[1], box[3])] for pixels, (ground, ink, _) in ((own, ours), (real, theirs))]
        raise AssertionError(f"{cid}: the {name} is at {ours[2]}, WinUI's at {theirs[2]} (ink by row from {box[1]}: {rows[0]}, WinUI {rows[1]})")
    unlike = _unlike(real, theirs, own, ours, width, box, scale, UNLIKE[scale])
    if unlike > UNLIKE[scale]:
        raise AssertionError(f"{cid}: the {name} has other strokes than WinUI's: {unlike:.2f} of a square of three units, at most {UNLIKE[scale]}")


def check_size(spec, real, own):
    size = [round(spec["frame"][k] * spec["scale"]) for k in ("width", "height")]
    if len(real) != len(own) or len(real) != size[0] * size[1] * 4:
        raise AssertionError(f"{spec['id']}: {len(own)} bytes, WinUI has {len(real)}")


def check_pixels(spec, real, own, record):
    """A button under the pointer is five levels from one at rest, so these limits are narrower than that.
    Around the content all but the round corners is WinUI's, and the symbol and the text have its ink, its ground and its place."""
    check_size(spec, real, own)
    parts = content(spec, record)
    if not parts:
        raise AssertionError(f"{spec['id']}: WinUI shows neither a symbol nor a text")
    check_around(spec, real, own, set().union(*(check_ink(spec, real, own, name, rect) for name, rect in parts)))


def check_around(spec, real, own, inside=frozenset(), place=None, bend=5):
    """All but the content of a button, or of what stands at a place in units, pixel by pixel, within the limits that tests/test_ui.py has for a button: a level on the straight sides, the
    ground and the fill, and more only where one of the four corners, of the button or of a focus visual, is an arc of a few pixels that
    two rasterizers smooth differently. The reference enlarges a layout of 100 %, so at 150 % its border is a pixel and a half, and a focus
    visual ends on half pixels. The kit draws whole pixels there, as WinUI does on a screen of 150 % (native-dpi.json), so a focus visual is
    not compared at that scale (the others show it), and the two pixels of the border have a mix of what the kit has there and in the pixel
    on either side: the enlarged edge falls on another part of a pixel in each picture, but it brings no other colour. bend is how far an arc reaches from its corner, in units: the radius and what a focus visual adds to it."""
    cid, scale = spec["id"], spec["scale"]
    width, height = (round(spec["frame"][k] * scale) for k in ("width", "height"))
    if place is None:
        left, top = (round((spec["frame"][k] - spec["properties"][k.title()]) / 2 * scale) for k in ("width", "height"))
        right, bottom = width - left, height - top
    else:
        left, top, right, bottom = (round(at * scale) for at in (place["X"], place["Y"], place["X"] + place["Width"], place["Y"] + place["Height"]))
    enlarged = scale != int(scale)
    reach = 7 if enlarged and spec["properties"].get("IsTabStop", True) else 0
    arc = round(bend * scale)

    def pixel(picture, x, y):
        return picture[(y * width + x) * 4:(y * width + x) * 4 + 3]

    def mixed(x, y):
        """Whether WinUI's border here is the kit's, moved by a part of a pixel: each of its two pixels lies between colours that the kit
        has beside each other, and one of the two is mostly border."""
        across, down = min(x - left, right - 1 - x), min(y - top, bottom - 1 - y)
        step = (0, 1 if y - top == down else -1) if down <= across else (1 if x - left == across else -1, 0)
        outer = (x - step[0] * min(across, down), y - step[1] * min(across, down))
        out, border, inner, further = (pixel(own, outer[0] + step[0] * n, outer[1] + step[1] * n) for n in (-1, 0, 1, 2))
        both = [pixel(real, outer[0] + step[0] * n, outer[1] + step[1] * n) for n in (0, 1)]

        def between(here, one, other, most=1.0):
            return any(_far(here, [a + (b - a) * share / 20 for a, b in zip(one, other)]) <= 8 for share in range(int(20 * most) + 1))
        beside = (out, border, inner, further)
        return (all(any(between(here, one, other) for one in beside for other in beside) for here in both) and
                any(between(here, border, other, 0.6) for here, other in ((both[0], out), (both[0], inner), (both[1], inner))))
    wrong, bent = [], []
    for y in range(height):
        for x in range(width):
            if (x, y) in inside:
                continue
            across, down = min(x - left, right - 1 - x), min(y - top, bottom - 1 - y)
            edge = min(across, down)
            far = _far(pixel(real, x, y), pixel(own, x, y))
            if far <= STRAIGHT or enlarged and (-reach <= edge < 0 or edge in (0, 1) and mixed(x, y)):
                continue
            if across >= arc or down >= arc:
                wrong.append((x, y))
            elif far > 3:
                bent.append((x, y))
    # A pixel of an arc is a mix of what is on both sides of it. With no fill and in no contrast theme these are close: 34 levels at most were
    # measured. Beside a fill of the accent it was up to 0.58 of the way from the ground to the fill.
    ground = pixel(own, 0, 0)
    contrast = max(_far(pixel(own, x, y), ground) for y in range(top, bottom) for x in range(left, left + arc))
    filled = _far(pixel(own, left + arc, (top + bottom) // 2 if place is None else top + arc), ground) > 60
    # Under a contrast theme WinUI leaves out the faintest pixels of an arc: up to 0.73 of the way, and 0.76 where a border is a pixel and a half.
    share = 0.8 if spec.get("theme") == "Contrast" else 0.65 if filled else 0
    most_bent = max(40, share * contrast)
    broken = [(x, y) for x, y in bent if _far(pixel(real, x, y), pixel(own, x, y)) > most_bent]
    if broken and not wrong:
        x, y = broken[0]
        raise AssertionError(f"{cid}: a corner is broken at {broken[:4]}: WinUI {tuple(pixel(real, x, y))}, SDK {tuple(pixel(own, x, y))}, at most {most_bent:.0f} apart")
    if wrong or len(bent) > (80 if spec.get("script") else 50) * scale:
        rows = {}
        for x, y in wrong or bent:
            rows.setdefault(y, []).append(x)
        most = sorted(rows, key=lambda y: -len(rows[y]))[:4]
        told = "; ".join(f"row {y}: {len(rows[y])} from {rows[y][0]}, in the middle WinUI {tuple(real[at:at + 3])} and SDK {tuple(own[at:at + 3])}"
                         for y in most for at in [(y * width + rows[y][len(rows[y]) // 2]) * 4])
        raise AssertionError(f"{cid}: {len(wrong or bent)} pixels around the content{'' if wrong else ', in the corners,'} differ from WinUI (blue, green, red): {told}")
