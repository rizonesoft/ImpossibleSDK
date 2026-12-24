"""The cases of reference/cases/number_box.json in every theme and scale, and what a NumberBox's dump and frame have to say."""
import struct

from scroll_window import places as standing, walk
from text_window import check_text_frame

STATES = ("Normal", "Disabled", "SpinButtonsCollapsed", "SpinButtonsVisible", "SpinButtonsPopup", "UpSpinButtonEnabled", "UpSpinButtonDisabled",
          "DownSpinButtonEnabled", "DownSpinButtonDisabled")
VIEWS = ("placeholder", "clear", "popup", "popup-last", "popup-rtl", "rtl")
CASES = len(STATES) + len(VIEWS)
PARTS = ("HeaderContentPresenter", "BorderElement", "ContentElement", "DeleteButton", "DescriptionPresenter", "UpSpinButton", "DownSpinButton",
         "PopupIndicator", "PopupContentRoot")
DUMP = 44 * 4
SPINNER, RANGE = 17, 1 << 3  # IM_ROLE_SPINNER, IM_PAT_RANGE_VALUE


def state_matrix(specs):
    if sorted(specs) != sorted("number_box-" + name for name in STATES + VIEWS):
        raise AssertionError("Expected one number box case per template state and view")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def check_number_dump(spec, data, record):
    """The places of the parts and the automation peers, against WinUI's own element and peer trees. Returns the places."""
    cid = spec["id"]
    if len(data) != DUMP:
        raise AssertionError(f"{cid}: {len(data)} bytes of dump")
    numbers = struct.unpack("<44i", data)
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
            if any(abs(a - b) > 0.51 for a, b in zip(own, want)):
                raise AssertionError(f"{cid}: {part} is at {own}, WinUI's at {want}")
            places[part] = own
    peers = [n for n in walk(record["automation"]) if n["ControlType"] == "Spinner"]
    named = spec["properties"].get("Header", "")
    if len(peers) != 1 or peers[0]["Name"] != named or "RangeValue" not in peers[0]["Patterns"] or numbers[38] != SPINNER or not numbers[39] & RANGE:
        raise AssertionError(f"{cid}: peer {numbers[38:42]} differs from WinUI's {peers}")
    return places


def without_shadow(spec, places, width, real, own):
    """RenderTargetBitmap leaves the shadow of the pop-up out: around it, but not on the box, our frame takes WinUI's pixels."""
    if "PopupContentRoot" not in places:
        return own
    scale, height, mixed = spec["scale"], len(real) // 4 // width, bytearray(own)
    kept = [[round(n * scale) for n in places[part]] for part in ("PopupContentRoot", "ContentElement")]
    for y in range(height):
        for x in range(width):
            if not any(left <= x < right and top <= y < bottom for left, top, right, bottom in kept):
                at = (y * width + x) * 4
                mixed[at:at + 4] = real[at:at + 4]
    return bytes(mixed)


def check_number_frame(spec, places, width, real, own):
    check_text_frame(spec, places, width, real, without_shadow(spec, places, width, real, own))
