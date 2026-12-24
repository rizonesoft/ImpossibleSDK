"""The cases of reference/cases/text_box.json in every theme and scale, and what a TextBox's dump and frame have to say."""
import struct

from scroll_window import places as standing, walk

STATES = ("Normal", "Disabled", "PointerOver", "Focused", "ButtonVisible", "ButtonCollapsed")
VIEWS = ("placeholder-Disabled", "placeholder-Focused", "placeholder-Normal", "placeholder-PointerOver", "lines", "ltr-other", "rtl", "rtl-own", "wrap")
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


def as_directwrite(amount, light):
    """How much of a glyph's pixel DirectWrite covers where its outline covers `amount` of it: gamma 1.8 and an enhanced contrast of 1 for
    gray antialiasing, less of it for a light text (`light` is 0 for black and 1 for white). Text of ui/ does not have this yet, which makes
    white text a fifth thinner; D01 T02 §18 owns it and takes this function out."""
    contrast = min(max(3 - 4 * light, 0), 1)
    amount = amount * (contrast + 1) / (amount * contrast + 1)
    return amount + amount * (1 - amount) * ((.148 * light - .8946) * amount + 1.4759 * light - .3247)


def same_place(own, want, scale):
    """The reference stands on a display of 100 percent and enlarges what it laid out in whole units. A box of its own at 150 and 300 percent
    begins and ends at whole pixels, which is up to a unit before that."""
    return abs(own - want) <= 0.51 or (scale in (1.5, 3) and 0 <= want - own < 1)


def check_text_dump(spec, data, record):
    """The places of the parts and the automation peer, against WinUI's own element and peer trees. Returns ours and WinUI's places."""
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
            if not all(same_place(a, b, spec["scale"]) for a, b in zip(own, want)):
                raise AssertionError(f"{cid}: {part} is at {own}, WinUI's at {want}")
            places[part] = own, want
    # The dump is taken inside of WinUI's process. Value and Text are given to a client of another one by the text service of Windows, which
    # reference/text_trace.json recorded.
    peers = [n for n in walk(record["automation"]) if n["ControlType"] == "Edit"]
    named = spec["properties"].get("Header") or spec["properties"].get("PlaceholderText", "")
    on = spec["properties"].get("IsEnabled", True)
    if len(peers) != 1 or (peers[0]["Name"], peers[0]["IsEnabled"]) != (named, on) or numbers[21:] != (EDIT, VALUE_AND_TEXT, on):
        raise AssertionError(f"{cid}: peer {numbers[21:]} differs from WinUI's {peers}")
    return places


def check_text_frame(spec, places, width, real, own):
    """Outside of the texts the frame is WinUI's. Inside, where only the antialiasing of the glyphs may differ, there is as much ink
    and it begins and ends at the same places."""
    cid, scale = spec["id"], spec["scale"]
    if len(real) != len(own) or not real:
        raise AssertionError(f"{cid}: {len(own)} bytes, WinUI has {len(real)}")
    height = len(real) // 4 // width
    skipped = [bytearray(width) for _ in range(height)]

    def skip(left, top, right, bottom):
        for y in range(max(top, 0), min(bottom, height)):
            if right > left:
                skipped[y][max(left, 0):min(right, width)] = b"\1" * (min(right, width) - max(left, 0))

    texts = {}
    for part, inset in (("HeaderContentPresenter", 0), ("ContentElement", 2), ("DeleteButton", 8), ("DescriptionPresenter", 0)):
        if part in places:
            texts[part] = [[round(n * scale) for n in (left + inset, top + inset, right - inset, bottom - inset)]
                           for left, top, right, bottom in places[part]]
            for box in texts[part]:
                skip(*box)
    if scale in (1.5, 3):  # the edges of the box, from the one place to the other: see same_place
        (a, b, c, d), (e, f, g, h) = [[round(n * scale) for n in place] for place in places["BorderElement"]]
        line = round(2 * scale) + 1
        for x0, x1 in ((min(a, e) - 1, max(a, e) + line), (min(c, g) - line, max(c, g) + 1)):
            skip(x0, min(b, f) - 1, x1, max(d, h) + 1)
        for y0, y1 in ((min(b, f) - 1, max(b, f) + line), (min(d, h) - line, max(d, h) + 1)):
            skip(min(a, e) - 1, y0, max(c, g) + 1, y1)
    wrong = sum(1 for y in range(height) for x in range(width) if not skipped[y][x]
                and max(abs(real[(y * width + x) * 4 + c] - own[(y * width + x) * 4 + c]) for c in range(3)) > 10)
    if wrong > max(24, width * height // 500):
        raise AssertionError(f"{cid}: {wrong} of {width * height} pixels around the texts differ from WinUI")

    def ink(frame, box, drawn_by_ui):
        left, top, right, bottom = box
        ground = frame[(top * width + left) * 4:][:3]
        columns, rows, far = [], [], {}
        for y in range(top, bottom):
            for x in range(left, right):
                pixel = frame[(y * width + x) * 4:][:3]
                far[x, y] = max(abs(a - b) for a, b in zip(pixel, ground)), pixel
                if far[x, y][0] > 24:
                    columns.append(x - left)
                    rows.append(y - top)
        if not columns:
            raise AssertionError(f"{cid}: no text in {box}")
        most, color = max(far.values())
        if drawn_by_ui:
            light = max(color) / 255 if spec["theme"] == "Contrast" else sum(color) > sum(ground)
            total = sum(most * as_directwrite(n / most, light) for n, _ in far.values())
        else:
            total = sum(n for n, _ in far.values())
        return ground, total, (min(columns), min(rows), max(columns), max(rows))

    for part, (own_box, box) in texts.items():
        (ground, much, at), (own_ground, own_much, own_at) = ink(real, box, False), ink(own, own_box, True)
        if max(abs(a - b) for a, b in zip(ground, own_ground)) > 4:
            raise AssertionError(f"{cid}: {part} lies on {tuple(own_ground)}, WinUI's on {tuple(ground)}")
        if abs(much - own_much) > much * 0.05:
            raise AssertionError(f"{cid}: {part} has {own_much:.0f} of ink, WinUI {much}")
        if any(abs(a - b) > 1 + scale for a, b in zip(at, own_at)):
            raise AssertionError(f"{cid}: {part} is inked at {own_at}, WinUI's at {at}")
