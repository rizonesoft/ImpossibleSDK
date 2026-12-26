"""The cases of reference/cases/text_box.json in every theme and scale, and what a TextBox's dump and frame have to say."""
import math
import struct

from scroll_window import places as standing, walk

STATES = ("Normal", "Disabled", "PointerOver", "Focused", "ButtonVisible", "ButtonCollapsed")
VIEWS = ("placeholder-Disabled", "placeholder-Focused", "placeholder-Normal", "placeholder-PointerOver", "lines", "ltr-other", "rtl", "rtl-own", "wrap")
PARTS = ("HeaderContentPresenter", "BorderElement", "ContentElement", "DeleteButton", "DescriptionPresenter")
DUMP = 24 * 4 + 2 * 32
EDIT, VALUE_AND_TEXT = 5, 1 << 2 | 1 << 19  # IM_ROLE_EDIT, IM_PAT_VALUE | IM_PAT_TEXT


BORDER, CELL, SPARE, SYMBOL = {1: .05, 1.5: .25, 2: .05, 3: .05}, .1, .08, .35  # how far a line of the border and a cell of a text may be from WinUI's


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
    *numbers, name, inventory = struct.unpack("<24i32s32s", data)
    numbers, name, inventory = tuple(numbers), name.rstrip(b"\0").decode(), inventory.rstrip(b"\0").decode()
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
    # reference/edit_trace.json recorded.
    peers = [n for n in walk(record["automation"]) if n["ControlType"] == "Edit"]
    named = spec["properties"].get("Header") or spec["properties"].get("PlaceholderText", "")
    on = spec["properties"].get("IsEnabled", True)
    if len(peers) != 1 or (peers[0]["Name"], peers[0]["IsEnabled"]) != (named, on) or (name, inventory) != (named, "controls:TextBox") or \
            numbers[21:] != (EDIT, VALUE_AND_TEXT, on):
        raise AssertionError(f"{cid}: peer {name!r} {inventory!r} {numbers[21:]} differs from WinUI's {peers}")
    return places


def border(frame, width, box, scale):
    """How much each line of the border has, where it is crossed in its middle: how far its pixels are from the two colours on its sides, added
    up. That is the thickness times the contrast, however many pixels an enlarged line is spread over. With it how far those two colours are
    from each other, which is what the sum changes by when the line stands a pixel aside."""
    left, top, right, bottom = [round(n * scale) for n in box]
    reach, lines = round(3 * scale) + 1, {}
    x, y = left + (right - left) * 3 // 4, (top + bottom) // 2  # no text and no button stands there
    for name, points in {"top": [(x, top + i) for i in range(-reach, reach)], "bottom": [(x, bottom - 1 - i) for i in range(-reach, reach)],
                         "left": [(left + i, y) for i in range(-reach, reach)], "right": [(right - 1 - i, y) for i in range(-reach, reach)]}.items():
        colors = [sum(frame[(b * width + a) * 4:][:3]) / 3 for a, b in points]
        lines[name] = sum(colors) - reach * (colors[0] + colors[-1]), abs(colors[0] - colors[-1])
    return lines


def cells(ink, size, side, aside):
    """The ink of each cell of side by side pixels, and the least and the most that it has when it is moved by so many pixels any way."""
    width, height = size
    sums = [[0] * (width + 1) for _ in range(height + 1)]
    for y in range(height):
        for x in range(width):
            sums[y + 1][x + 1] = ink.get((x, y), 0) + sums[y][x + 1] + sums[y + 1][x] - sums[y][x]

    def of(x, y):
        a, b, c, d = (min(max(n, 0), most) for n, most in ((x, width), (y, height), (x + side, width), (y + side, height)))
        return sums[d][c] - sums[b][c] - sums[d][a] + sums[b][a]
    for y in range(0, height, side):
        for x in range(0, width, side):
            near = [of(x + i, y + j) for i in range(-aside, aside + 1) for j in range(-aside, aside + 1)]
            yield (x, y), of(x, y), min(near), max(near)


def beside(frame, other, width, x, y):
    """Whether a pixel of one frame lies between those that touch its place in the other. What stands there is at most a pixel aside then."""
    height = len(other) // 4 // width
    at = (y * width + x) * 4
    near = [other[(b * width + a) * 4:][:3] for b in range(max(y - 1, 0), min(y + 2, height)) for a in range(max(x - 1, 0), min(x + 2, width))]
    return all(min(p[c] for p in near) - 10 <= frame[at + c] <= max(p[c] for p in near) + 10 for c in range(3))


def check_text_frame(spec, places, width, real, own):
    """Outside of the texts the frame is WinUI's. Inside, where only the antialiasing of the glyphs may differ, there is as much ink
    and it begins and ends at the same places, and so it is in each cell of 4 by 4 units, moved by a pixel at most, or by 2 where
    WinUI's frame is enlarged and its texts begin at whole units; one that ends at the right begins up to a whole unit before ours there. Each
    line of the border is as strong as there; at 150 and 300 percent it stands a little aside. In the frame that is enlarged to 150 percent what
    begins at an odd unit begins in the middle of a pixel, and on a screen, as here, at a whole one."""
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
    focus = spec.get("state") == "Focused" or spec["properties"].get("InnerState", "").startswith("Focused")
    edge = 3 if focus and spec["theme"] == "Contrast" else 2  # there the line of the focus is thick on every side
    for part, inset, below in (("HeaderContentPresenter", 0, 0), ("ContentElement", edge, edge), ("DeleteButton", 8, 8), ("DescriptionPresenter", 0, 1),
                               ("UpSpinButton", 5, 4), ("DownSpinButton", 5, 4), ("PopupIndicator", 0, 0)):
        if part in places:  # the line of the border reaches into the first unit of the description
            texts[part] = [[round(n * scale) for n in (left + inset, top + below, right - inset, bottom - inset)]
                           for left, top, right, bottom in places[part]]
            for box in texts[part]:
                skip(*box)
    for part in ("BorderElement", "PopupContentRoot"):  # the box, and the pop-up of a number box
        if part not in places:
            continue
        lines, there = (border(frame, width, places[part][i], scale) for i, frame in enumerate((own, real)))
        focused = part == "BorderElement" and focus
        for side in lines:
            # WinUI's frame of 150 percent is enlarged, with lines of 1.5 pixels. On a screen, as here, they have whole ones: 2.
            thick = (2 if side == "bottom" and focused else 1) * scale
            (seen, step), want = lines[side], there[side][0] * int(thick + .5) / thick
            if abs(seen - want) > step + 3 + abs(want) * BORDER[scale]:
                raise AssertionError(f"{cid}: the {side} line of {part} has {seen:.0f}, WinUI's {want:.0f}")
        if scale in (1.5, 3):  # the edges, from the one place to the other: see same_place
            (a, b, c, d), (e, f, g, h) = [[round(n * scale) for n in place] for place in places[part]]
            line = round(2 * scale) + 1
            for x0, x1 in ((min(a, e) - 1, max(a, e) + line), (min(c, g) - line, max(c, g) + 1)):
                skip(x0, min(b, f) - 1, x1, max(d, h) + 1)
            for y0, y1 in ((min(b, f) - 1, max(b, f) + line), (min(d, h) - line, max(d, h) + 1)):
                skip(min(a, e) - 1, y0, max(c, g) + 1, y1)
    wrong = 0
    for y in range(height):
        row, own_row = real[y * width * 4:(y + 1) * width * 4], own[y * width * 4:(y + 1) * width * 4]
        if row != own_row:
            wrong += sum(1 for x in range(width) if not skipped[y][x] and row[x * 4:x * 4 + 3] != own_row[x * 4:x * 4 + 3]
                         and max(abs(row[x * 4 + c] - own_row[x * 4 + c]) for c in range(3)) > 10
                         and not (scale == 1.5 and beside(real, own, width, x, y) and beside(own, real, width, x, y)))
    if wrong > max(24, width * height // 500):
        raise AssertionError(f"{cid}: {wrong} of {width * height} pixels around the texts differ from WinUI")

    def ink(frame, box, drawn_by_ui):
        left, top, right, bottom = box
        ground = frame[(top * width + left) * 4:(top * width + left) * 4 + 3]
        columns, rows, far = [], [], {}
        for y in range(top, bottom):
            for x in range(left, right):
                pixel = frame[(y * width + x) * 4:(y * width + x) * 4 + 3]
                if pixel == ground:
                    continue
                far[x, y] = max(abs(a - b) for a, b in zip(pixel, ground)), pixel
                if far[x, y][0] > 24:
                    columns.append(x - left)
                    rows.append(y - top)
        if not columns:
            raise AssertionError(f"{cid}: no text in {box}")
        most, color = max(far.values())
        if drawn_by_ui:
            light = max(color) / 255 if spec["theme"] == "Contrast" else sum(color) > sum(ground)
            amounts = {at: most * as_directwrite(n / most, light) for at, (n, _) in far.items()}
        else:
            amounts = {at: n for at, (n, _) in far.items()}
        inks.append({(x - left, y - top): n for (x, y), n in amounts.items()})
        return ground, sum(amounts.values()), (min(columns), min(rows), max(columns), max(rows))

    for part, (own_box, box) in texts.items():
        inks = []
        (ground, much, at), (own_ground, own_much, own_at) = ink(real, box, False), ink(own, own_box, True)
        if max(abs(a - b) for a, b in zip(ground, own_ground)) > 4:
            raise AssertionError(f"{cid}: {part} lies on {tuple(own_ground)}, WinUI's on {tuple(ground)}")
        # The sign on a button is a letter of Microsoft's symbol font there, and our own drawing of the same size here.
        symbol = part in ("DeleteButton", "UpSpinButton", "DownSpinButton", "PopupIndicator")
        if part in ("DeleteButton", "UpSpinButton", "DownSpinButton") and (own_at[0] == 0 or own_at[2] == own_box[2] - own_box[0] - 1):
            raise AssertionError(f"{cid}: the sign of {part} is cut off by the box {own_box} it is measured in")
        if abs(much - own_much) > much * (SYMBOL if symbol else 0.05):
            raise AssertionError(f"{cid}: {part} has {own_much:.0f} of ink, WinUI {much}")
        # Our drawing of a sign has arms a little longer than Microsoft's, by a share of its size: at 21 units it is 10 high, theirs 9.
        aside = 1 + scale * (max(spec["properties"].get("FontSize", 14) / 14, 1) if symbol else 1)
        if any(abs(a - b) > aside for a, b in zip(at, own_at)):
            raise AssertionError(f"{cid}: {part} is inked at {own_at}, WinUI's at {at}")
        if symbol:
            continue
        side, full = round(4 * scale), 0
        size = [min(box[i + 2] - box[i], own_box[i + 2] - own_box[i]) for i in (0, 1)]
        aside = math.ceil(scale if scale in (1.5, 3) and spec["flow_direction"] == "RightToLeft" else scale / 2 + .5)
        grids = [list(cells(one, size, side, aside)) for one in inks]
        full = max(max(n for _, n, _, _ in grid) for grid in grids)
        for (where, _, least, most), (_, seen, _, _) in zip(*grids):
            if not least * (1 - CELL) - full * SPARE <= seen <= most * (1 + CELL) + full * SPARE:
                raise AssertionError(f"{cid}: {part} has {seen:.0f} of ink in the cell at {where}, WinUI {least} to {most} of {full:.0f}")
