"""The cases of reference/cases/text_box.json in every theme and scale, and what a TextBox's dump and frame have to say."""
import struct

from scroll_window import places as standing, walk

STATES = ("Normal", "Disabled", "PointerOver", "Focused", "ButtonVisible", "ButtonCollapsed")
VIEWS = ("placeholder-Disabled", "placeholder-Focused", "placeholder-Normal", "placeholder-PointerOver", "lines", "rtl", "wrap")
PARTS = ("HeaderContentPresenter", "BorderElement", "ContentElement", "DeleteButton", "DescriptionPresenter")
DUMP = 24 * 4
EDIT, VALUE_AND_TEXT = 5, 1 << 2 | 1 << 19  # IM_ROLE_EDIT, IM_PAT_VALUE | IM_PAT_TEXT


def state_matrix(specs):
    if sorted(specs) != sorted("text_box-" + name for name in STATES + VIEWS):
        raise AssertionError("Expected one text box case per template state and view")
    for spec in specs.values():
        for theme in ("Light", "Dark", "Contrast"):
            for pct in (100, 150, 200, 300):
                yield {**spec, "id": f'{spec["id"]}-{theme}-{pct}', "theme": theme, "scale": pct / 100}


def check_text_dump(spec, data, record):
    """The places of the parts and the automation peer, against WinUI's own element and peer trees. Returns the places."""
    cid = spec["id"]
    if len(data) != DUMP:
        raise AssertionError(f"{cid}: {len(data)} bytes of dump")
    numbers = struct.unpack("<24i", data)
    layout = standing(spec, record)
    places = {}
    for i, part in enumerate(PARTS):
        own = [n / 65536 for n in numbers[4 * i:4 * i + 4]]
        there = own[2] > own[0]
        real = layout.get(part)
        if there != bool(real and real["Width"] > 0 and real["Height"] > 0):
            raise AssertionError(f"{cid}: {part} is at {own}, WinUI's at {real}")
        if there:
            want = [real["X"], real["Y"], real["X"] + real["Width"], real["Y"] + real["Height"]]
            if any(abs(a - b) > 0.51 for a, b in zip(own, want)):
                raise AssertionError(f"{cid}: {part} is at {own}, WinUI's at {want}")
            places[part] = own
    # The dump is taken inside of WinUI's process. Value and Text are given to a client of another one by the text service of Windows, which
    # reference/text_trace.json recorded. A case named Disabled only looks so: the state is set and not the property.
    peers = [n for n in walk(record["automation"]) if n["ControlType"] == "Edit"]
    named = spec["properties"].get("Header") or spec["properties"].get("PlaceholderText", "")
    if len(peers) != 1 or peers[0]["Name"] != named or not peers[0]["IsEnabled"] or numbers[21:23] != (EDIT, VALUE_AND_TEXT):
        raise AssertionError(f"{cid}: peer {numbers[21:]} differs from WinUI's {peers}")
    return places


def check_text_frame(spec, places, width, real, own):
    """Outside of the texts the frame is WinUI's. Inside, where only the antialiasing of the glyphs may differ, there is as much ink
    and it begins and ends at the same places."""
    cid, scale = spec["id"], spec["scale"]
    if len(real) != len(own) or not real:
        raise AssertionError(f"{cid}: {len(own)} bytes, WinUI has {len(real)}")
    height = len(real) // 4 // width
    texts = {}
    for part, inset in (("HeaderContentPresenter", 0), ("ContentElement", 2), ("DescriptionPresenter", 0)):
        if part in places:
            left, top, right, bottom = places[part]
            texts[part] = [round(n * scale) for n in (left + inset, top + inset, right - inset, bottom - inset)]
    inside = [bytearray(width) for _ in range(height)]
    for left, top, right, bottom in texts.values():
        for y in range(max(top, 0), min(bottom, height)):
            inside[y][max(left, 0):min(right, width)] = b"\1" * (min(right, width) - max(left, 0))
    wrong = sum(1 for y in range(height) for x in range(width) if not inside[y][x]
                and max(abs(real[(y * width + x) * 4 + c] - own[(y * width + x) * 4 + c]) for c in range(3)) > 10)
    if wrong > max(24, width * height // 500):
        raise AssertionError(f"{cid}: {wrong} of {width * height} pixels around the texts differ from WinUI")

    def ink(frame, box):
        left, top, right, bottom = box
        ground = frame[(top * width + left) * 4:][:3]
        total, columns, rows = 0, [], []
        for y in range(top, bottom):
            for x in range(left, right):
                far = max(abs(frame[(y * width + x) * 4 + c] - ground[c]) for c in range(3))
                total += far
                if far > 24:
                    columns.append(x)
                    rows.append(y)
        if not columns:
            raise AssertionError(f"{cid}: no text in {box}")
        return ground, total, (min(columns), min(rows), max(columns), max(rows))

    for part, box in texts.items():
        (ground, much, at), (own_ground, own_much, own_at) = ink(real, box), ink(own, box)
        if max(abs(a - b) for a, b in zip(ground, own_ground)) > 4:
            raise AssertionError(f"{cid}: {part} lies on {tuple(own_ground)}, WinUI's on {tuple(ground)}")
        if abs(much - own_much) > much * 0.15:
            raise AssertionError(f"{cid}: {part} has {own_much} of ink, WinUI {much}")
        if any(abs(a - b) > 1 + scale for a, b in zip(at, own_at)):
            raise AssertionError(f"{cid}: {part} is inked at {own_at}, WinUI's at {at}")
