"""The cases of reference/cases/check_box.json in every theme and scale, and what the picture and the peer of each have to say."""
from button_window import _box, _ink, check_around, check_ink, check_size, check_strokes, content, lines  # noqa: F401
from scroll_window import walk

STATES = tuple(kind + state for kind in ("Unchecked", "Checked", "Indeterminate") for state in ("Normal", "PointerOver", "Pressed", "Disabled"))
LOOKS = ("Focus", "Lines", "NoLabel", "Rtl")
SCRIPTS = ("ThreeStates", "TwoStates", "Room")
# How long after its beginning each step of the mark is looked at, in ms. A frame of the drawing has 1000/60, and it has 160 of them.
MARKS = {"on": (50, 100, 150, 200, 250), "pressed": (50, 100), "off": (10, 30, 50)}
BEGINS = {"on": 0.0940625, "pressed": 0.6565625, "off": 0.0}  # NormalOffToNormalOn, PressedOffToPressedOn and NormalOnToNormalOff
MARK_CASES = sum(map(len, MARKS.values()))
FOCUS = {"X": -7, "Y": -3, "Width": 14, "Height": 6}  # FocusVisualMargin of the style


def state_matrix(specs):
    """Every look in every theme and scale. The scripts and the steps of the mark are apart: scripts(), marks()."""
    names = [f"check_box-{name}" for name in STATES + LOOKS]
    others = [f"check_box-script-{name}" for name in SCRIPTS] + [f"check_box-mark-{way}-{ms}" for way, times in MARKS.items() for ms in times]
    if sorted(specs) != sorted(names + others):
        raise AssertionError(f"Missing or unknown cases of a check box: {sorted(set(specs) ^ set(names + others))}")
    for name in names:
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**specs[name], "id": f"{name}-{theme}-{pct}", "theme": theme, "scale": pct / 100}


def scripts(specs):
    return {f"check_box-script-{name}": specs[f"check_box-script-{name}"] for name in SCRIPTS}


def marks(specs):
    """The steps of the mark, each with its way and its time. The progress of WinUI's drawing in the case has to be that of this time."""
    found = {}
    for way, times in MARKS.items():
        for ms in times:
            spec = specs[f"check_box-mark-{way}-{ms}"]
            if abs(spec["properties"]["Progress"] - (BEGINS[way] + ms * 60 / 1000 / 160)) > 1e-6:
                raise AssertionError(f"{spec['id']}: the drawing is not at {ms} ms")
            found[spec["id"]] = (spec, [f"mark_way={way}", f"mark_ms={ms}"])
    return found


def _square(spec, record):
    found = [node["Rect"] for node in walk(record["layout"]) if node["Name"] == "NormalRectangle"]
    if len(found) != 1:
        raise AssertionError(f"{spec['id']}: WinUI's record has {len(found)} boxes")
    at = found[0]
    if spec["flow_direction"] == "RightToLeft":
        at = {**at, "X": spec["frame"]["width"] - at["X"] - at["Width"]}
    return at


def check_pixels(spec, real, own, record):
    """The box is WinUI's pixel by pixel but for its round corners, the mark and the text have its ink, its ground and its place, and there is
    nothing else but the focus visual. That one ends on half pixels in the enlarged reference at 150 %, so it is compared at the other scales."""
    check_size(spec, real, own)
    square, texts = _square(spec, record), [rect for name, rect in content(spec, record) if name == "text"]
    if len(texts) != ("Content" in spec["properties"]):
        raise AssertionError(f"{spec['id']}: WinUI shows {len(texts)} texts")
    inside = set().union(*(check_ink(spec, real, own, "text", rect) for rect in texts))
    if "IsChecked" in spec["properties"]:
        inside |= check_ink(spec, real, own, "mark", _inner(square))
    width, height = (round(spec["frame"][k] * spec["scale"]) for k in ("width", "height"))
    if "script" not in spec:
        check_around(spec, real, own, inside, square)
        return
    all_of_it = {"X": (spec["frame"]["width"] - spec["properties"]["Width"]) / 2 + FOCUS["X"], "Y": (spec["frame"]["height"] - spec["properties"]["Height"]) / 2 + FOCUS["Y"],
                 "Width": spec["properties"]["Width"] + FOCUS["Width"], "Height": spec["properties"]["Height"] + FOCUS["Height"]}
    near = _box(square, spec["scale"], width, height, 1)
    by_box = {(x, y) for y in range(near[1], near[3]) for x in range(near[0], near[2])}
    everywhere = {(x, y) for y in range(height) for x in range(width)}
    check_around(spec, real, own, inside | (everywhere - by_box), square)
    if spec["scale"] == int(spec["scale"]):
        check_around(spec, real, own, inside | by_box, all_of_it, bend=4 - FOCUS["X"] + 1)  # ControlCornerRadius, the margin and a pixel


def _inner(square):
    """What is in the border, and in the two pixels that are looked at around a place."""
    return {"X": square["X"] + 4, "Y": square["Y"] + 4, "Width": square["Width"] - 8, "Height": square["Height"] - 8}


def check_mark(spec, real, own):
    """The line of the mark at a moment, in the ink of each picture: WinUI's drawing is alone on the ground of the page, the kit's is in its box."""
    check_size(spec, real, own)
    scale = spec["scale"]
    width, height = (round(spec["frame"][k] * scale) for k in ("width", "height"))
    box = _box({"X": 13, "Y": 12, "Width": 14, "Height": 14}, scale, width, height, 0)
    theirs, ours = _ink(real, width, box), _ink(own, width, box)
    if theirs[2] is None or ours[2] is None:
        raise AssertionError(f"{spec['id']}: no ink in the mark: WinUI {theirs}, own {ours}")
    check_strokes(spec["id"], scale, "mark", real, theirs, own, ours, width, box)
