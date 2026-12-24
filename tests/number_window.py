"""The cases of reference/cases/number_box.json in every theme and scale, and what a NumberBox's dump and frame have to say."""
import struct

from scroll_window import places as standing, walk
from text_window import EDIT, VALUE_AND_TEXT, check_text_frame, same_place

STATES = ("Normal", "Disabled", "SpinButtonsCollapsed", "SpinButtonsVisible", "SpinButtonsPopup", "UpSpinButtonEnabled", "UpSpinButtonDisabled",
          "DownSpinButtonEnabled", "DownSpinButtonDisabled")
VIEWS = ("placeholder", "clear", "popup", "popup-last", "popup-rtl", "rtl")
CASES = len(STATES) + len(VIEWS)
PARTS = ("HeaderContentPresenter", "BorderElement", "ContentElement", "DeleteButton", "DescriptionPresenter", "UpSpinButton", "DownSpinButton",
         "PopupIndicator", "PopupContentRoot")
DUMP = 48 * 4
SPINNER, RANGE = 17, 1 << 3  # IM_ROLE_SPINNER, IM_PAT_RANGE_VALUE
DARKEST = 0.4  # no pixel of a shadow is darker by more


def state_matrix(specs):
    if sorted(specs) != sorted("number_box-" + name for name in STATES + VIEWS):
        raise AssertionError("Expected one number box case per template state and view")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def check_number_dump(spec, data, record):
    """The places of the parts and the automation peers, against WinUI's own element and peer trees. Returns ours and WinUI's places."""
    cid = spec["id"]
    if len(data) != DUMP:
        raise AssertionError(f"{cid}: {len(data)} bytes of dump")
    numbers = struct.unpack("<48i", data)
    layout = standing(spec, record)
    if "PopupInPlace" in spec["properties"]:
        layout = {**layout, "UpSpinButton": layout["PopupUpSpinButton"], "DownSpinButton": layout["PopupDownSpinButton"]}
    places = {}
    for i, part in enumerate(PARTS):
        own = [n / 65536 for n in numbers[4 * i:4 * i + 4]]
        there = own[2] > own[0]
        real = layout.get(part)
        if part == "PopupIndicator" and there and real:
            # A glyph of 12 in a line of its font: the place of the element is that of the line, and the glyph is centred in it.
            middle = real["Y"] + real["Height"] / 2
            real = {**real, "Y": middle - 6, "Height": 12}
        if there != bool(real and real["Width"] > 0 and real["Height"] > 0):
            raise AssertionError(f"{cid}: {part} is at {own}, WinUI's at {real}")
        if there:
            want = [real["X"], real["Y"], real["X"] + real["Width"], real["Y"] + real["Height"]]
            if not all(same_place(a, b, spec["scale"]) for a, b in zip(own, want)):
                raise AssertionError(f"{cid}: {part} is at {own}, WinUI's at {want}")
            places[part] = own, want
    named, on = spec["properties"].get("Header", ""), spec["properties"].get("IsEnabled", True)
    peers = [n for n in walk(record["automation"]) if n["ControlType"] in ("Spinner", "Edit")]
    if [(p["ControlType"], p["IsEnabled"]) for p in peers] != [("Spinner", on), ("Edit", on)] or peers[0]["Name"] != named or "RangeValue" not in peers[0]["Patterns"]:
        raise AssertionError(f"{cid}: WinUI's peers are {peers}")
    if numbers[38:44] != (SPINNER, RANGE, EDIT, VALUE_AND_TEXT, on, on):
        raise AssertionError(f"{cid}: peers {numbers[38:44]} differ from WinUI's")
    # Which button can be pressed is seen in the frame; here only that a disabled box has none.
    if not on and any(numbers[36:38]):
        raise AssertionError(f"{cid}: a button of a disabled box can be pressed")
    if "PopupContentRoot" in places:
        places["shadow"] = [n / 65536 for n in numbers[44:48]], None
    return places


def without_shadow(spec, places, width, real, own):
    """RenderTargetBitmap leaves the shadow of the pop-up out. Around the pop-up, as far as ours has one, a pixel that is WinUI's under a black
    shadow counts as WinUI's; any other one stays as it is and is compared."""
    if "shadow" not in places:
        return own
    scale, height, mixed = spec["scale"], len(real) // 4 // width, bytearray(own)
    outer, inner = [[round(n * scale) for n in places[part][0]] for part in ("shadow", "PopupContentRoot")]
    for y in range(max(outer[1], 0), min(outer[3], height)):
        for x in range(max(outer[0], 0), min(outer[2], width)):
            if inner[0] <= x < inner[2] and inner[1] <= y < inner[3]:
                continue
            at = (y * width + x) * 4
            there, here = real[at:at + 3], own[at:at + 3]
            most = max(there)
            dark = 1 - here[there.index(most)] / most if most else 0
            if 0 <= dark <= DARKEST and all(abs(a * (1 - dark) - b) <= 4 for a, b in zip(there, here)):
                mixed[at:at + 4] = real[at:at + 4]
    return bytes(mixed)


def check_number_frame(spec, places, width, real, own):
    check_text_frame(spec, {part: at for part, at in places.items() if part != "shadow"}, width, real, without_shadow(spec, places, width, real, own))
