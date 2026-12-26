"""The cases of reference/cases/number_box.json in every theme and scale, and what a NumberBox's dump and frame have to say."""
import struct
from decimal import Decimal

from scroll_window import places as standing, walk
from text_window import EDIT, VALUE_AND_TEXT, check_text_frame, same_place

STATES = ("Normal", "Disabled", "SpinButtonsCollapsed", "SpinButtonsVisible", "SpinButtonsPopup", "UpSpinButtonEnabled", "UpSpinButtonDisabled",
          "DownSpinButtonEnabled", "DownSpinButtonDisabled")
VIEWS = ("placeholder", "clear", "popup", "popup-last", "popup-rtl", "rtl",
         "focused", "hovered", "button-hovered", "button-pressed", "popup-hovered", "popup-pressed", "large-text")
CASES = len(STATES) + len(VIEWS)
PARTS = ("HeaderContentPresenter", "BorderElement", "ContentElement", "DeleteButton", "DescriptionPresenter", "UpSpinButton", "DownSpinButton",
         "PopupIndicator", "PopupContentRoot")
PEER = struct.Struct("<4iq52s32s44s")  # role, actions, enabled, the number as a power of 10 and its digits, name, inventory id, text
NONE = 1000  # the power of a number that is none
DUMP = 42 * 4 + 4 * PEER.size
BUTTON = 1
# By WinUI's control type: IM_ROLE_*, IM_PAT_* and the id in inventory.json.
PEERS = {"Spinner": (17, 1 << 3, "controls:NumberBox"), "Edit": (EDIT, VALUE_AND_TEXT, "controls:TextBox"), "Button": (BUTTON, 1 << 0, "controls:RepeatButton")}
DARKEST = 0.4  # no pixel of a shadow is darker by more
CORNER = 0.15, 6  # nor one of the round, translucent edge of the pop-up in its corners: by this part, or by so many of 255


def state_matrix(specs):
    if sorted(specs) != sorted("number_box-" + name for name in STATES + VIEWS):
        raise AssertionError("Expected one number box case per template state and view")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def check_peers(spec, said, theirs, text):
    """The box, its text and, beside the text, its two buttons as a screen reader hears of them. Those of the pop-up are in no tree of WinUI,
    and its text box gives its text through Windows and not by its peer: `text` is the one that it drew."""
    cid, on, beside = spec["id"], spec["properties"].get("IsEnabled", True), spec["properties"].get("SpinButtonPlacementMode") == "Inline"
    told = [(kind, *PEERS[kind], on) for kind in ("Spinner", "Edit")] + [("Button", *PEERS["Button"], on)] * (2 * beside)
    # WinUI's own button to empty the text is in its tree while it is shown, and so is a cover without a name that takes the presses between
    # the two buttons and does nothing.
    theirs = [n for n in theirs if (n["ControlType"], n["Name"]) != ("Button", "Delete") and n["AutomationId"] != "InputEater"]
    if [n["ControlType"] for n in theirs] != [t[0] for t in told] or any(n["IsEnabled"] != on for n in theirs[:2]) or "RangeValue" not in theirs[0]["Patterns"] or \
            any("Invoke" not in n["Patterns"] for n in theirs[2:]) or [n["Name"] for n in theirs[2:]] != ["Increase", "Decrease"][:len(theirs) - 2] or \
            theirs[0]["Name"] != spec["properties"].get("Header", ""):
        raise AssertionError(f"{cid}: WinUI's peers are {theirs}")
    value = {"Spinner": lambda n: None if n["Value"] == "NaN" else Decimal(n["Value"]), "Edit": lambda n: text, "Button": lambda n: ""}
    want = [(role, actions, there["IsEnabled"], there["Name"], inventory, value[kind](there)) for (kind, role, actions, inventory, _), there in zip(told, theirs)]
    ours = []
    for role, actions, enabled, power, digits, *texts in PEER.iter_unpack(said):
        name, inventory, own = (t.split(b"\0")[0].decode() for t in texts)
        number = None if power == NONE else Decimal(digits).scaleb(power)
        ours.append((role, actions, bool(enabled), name, inventory, number if role == PEERS["Spinner"][0] else own))
    if ours != want + [(0, 0, False, "", "", "")] * (4 - len(want)):
        raise AssertionError(f"{cid}: the peers are {ours}, WinUI's are {want}")


def check_number_dump(spec, data, record):
    """The places of the parts and the automation peers, against WinUI's own element and peer trees. Returns ours and WinUI's places."""
    cid = spec["id"]
    if len(data) != DUMP:
        raise AssertionError(f"{cid}: {len(data)} bytes of dump")
    numbers = struct.unpack("<42i", data[:42 * 4])
    layout = standing(spec, record)
    # The text box inside has parts of the same names, which it does not use. The box's own is the outermost one, and that comes first.
    for node in reversed(list(walk(record["layout"]))):
        if node["Name"] in ("HeaderContentPresenter", "DescriptionPresenter") and node["Rect"]["Width"] and node["Rect"]["Height"]:
            layout[node["Name"]] = standing(spec, {"layout": {**node, "Children": []}})[node["Name"]]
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
    text = next((t["text"] for t in record["rendered_text"] if t["element"] == "TextBox:InputBox"), "")
    check_peers(spec, data[42 * 4:], [n for n in walk(record["automation"]) if n["ControlType"] in PEERS], text)
    on = spec["properties"].get("IsEnabled", True)
    # Which button can be pressed is seen in the frame; here only that a disabled box has none.
    if not on and any(numbers[36:38]):
        raise AssertionError(f"{cid}: a button of a disabled box can be pressed")
    if "PopupContentRoot" in places:
        places["shadow"] = [n / 65536 for n in numbers[38:42]], None
    return places


def without_shadow(spec, places, width, real, own):
    """RenderTargetBitmap leaves the shadow of the pop-up out. Around the pop-up, as far as ours has one, a pixel that is WinUI's under a black
    shadow counts as WinUI's; any other one stays as it is and is compared. The outermost line of the pop-up is translucent and lies over the
    shadow: each of its pixels is made as much lighter as the shadow beside it is dark. In the round corners, the first 8 units, a pixel of the
    edge may be a little darker."""
    if "shadow" not in places:
        return own
    scale, height, mixed = spec["scale"], len(real) // 4 // width, bytearray(own)
    outer, inner = [[int(n * scale + .5) for n in places[part][0]] for part in ("shadow", "PopupContentRoot")]
    round_part = 8 * scale

    def darker(at, most, aside=0):
        """By how much ours is darker there, when it is WinUI's under black, and else None. WinUI's is read so many pixels aside."""
        there, here = real[at + aside * 4:at + aside * 4 + 3], own[at:at + 3]
        light = max(there)
        dark = 1 - here[there.index(light)] / light if light else 0
        near = 0 <= dark <= most[0] or 0 <= light - here[there.index(light)] <= most[1]
        return dark if near and all(abs(a * (1 - dark) - b) <= 4 for a, b in zip(there, here)) else None
    for y in range(max(outer[1], 0), min(outer[3], height)):
        for x in range(max(outer[0], 0), min(outer[2], width)):
            deep, at = (min(x - inner[0], inner[2] - 1 - x), min(y - inner[1], inner[3] - 1 - y)), (y * width + x) * 4
            if min(deep) < 0:
                out = (-1 if x < inner[0] else 1) if deep[0] < 0 else (-width if y < inner[1] else width)
                # WinUI's line of 1.5 pixels reaches into the pixel beside the pop-up: what lies there is seen two pixels further out.
                aside = 2 * out if scale == 1.5 and min(deep) == -1 and max(deep) >= round_part else 0
                if darker(at, (DARKEST, 0), aside) is not None:
                    mixed[at:at + 4] = real[at + aside * 4:at + aside * 4 + 4]
            elif max(deep) < round_part and sum((round_part - n) ** 2 for n in deep) >= (round_part - 2) ** 2:
                if darker(at, CORNER) is not None:
                    mixed[at:at + 4] = real[at:at + 4]
            elif min(deep) == 0:
                out = (-1 if x == inner[0] else 1) if deep[0] == 0 else (-width if y == inner[1] else width)
                dark = darker(at + 4 * out, (DARKEST, 0), 2 * out if scale == 1.5 else 0)
                if dark:
                    mixed[at:at + 3] = bytes(min(round(n / (1 - dark)), 255) for n in own[at:at + 3])
    return bytes(mixed)


def check_number_frame(spec, places, width, real, own):
    own = without_shadow(spec, places, width, real, own)
    # An open pop-up lies over the sign that says there is one.
    left_out = ("shadow", "PopupIndicator") if "PopupContentRoot" in places else ()
    check_text_frame(spec, {part: at for part, at in places.items() if part not in left_out}, width, real, own)
