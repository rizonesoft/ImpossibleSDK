"""Look at the pixels of a PNG that a program of this kit wrote: 1 to 8 bits a sample, not interlaced. Stdlib only."""
import functools
import struct
import zlib

_MOST = 64_000_000  # pixels


class PngError(ValueError):
    pass


def _chunks(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PngError("is not a PNG")
    at, last = 8, b""
    while last != b"IEND":
        if at + 12 > len(data):
            raise PngError("ends too early")
        size, = struct.unpack_from(">I", data, at)
        last, body = data[at + 4:at + 8], data[at + 8:at + 8 + size]
        if len(body) != size or data[at + 8 + size:at + 12 + size] != struct.pack(">I", zlib.crc32(last + body)):
            raise PngError("is cut short or damaged")
        yield last, body
        at += 12 + size


def _unfilter(kind, line, above, step):
    if kind == 0:
        return
    if kind > 4:
        raise PngError("has a filter that does not exist")
    for i in range(len(line)):
        left = line[i - step] if i >= step else 0
        up = above[i]
        if kind == 1:
            guess = left
        elif kind == 2:
            guess = up
        elif kind == 3:
            guess = (left + up) >> 1
        else:
            corner = above[i - step] if i >= step else 0
            a, b, c = abs(up - corner), abs(left - corner), abs(left + up - 2 * corner)
            guess = left if a <= b and a <= c else up if b <= c else corner
        line[i] = (line[i] + guess) & 255


def said(data):
    """The kinds of words and dates that a picture carries beside its pixels: they may name a person or a computer."""
    return sorted({name.decode() for name, _ in _chunks(data)} & {"tEXt", "zTXt", "iTXt", "eXIf", "tIME"})


def read(data):
    """(width, height, rows), each row a list of (r, g, b, a)."""
    chunks = list(_chunks(data))
    if chunks[0][0] != b"IHDR" or len(chunks[0][1]) != 13:
        raise PngError("does not begin with its size")
    width, height, bits, colour, packing, filters, interlaced = struct.unpack(">IIBBBBB", chunks[0][1])
    samples = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colour)
    if not samples or packing or filters or interlaced or bits not in ((1, 2, 4, 8) if colour in (0, 3) else (8,)):
        raise PngError("is of a kind that no program of this kit writes")
    if not width or not height or width * height > _MOST:
        raise PngError(f"is {width} by {height} pixels")
    of = {name: body for name, body in chunks if name in (b"PLTE", b"tRNS")}
    row = (width * bits * samples + 7) // 8
    unpack = zlib.decompressobj()
    try:
        raw = unpack.decompress(b"".join(body for name, body in chunks if name == b"IDAT"), (row + 1) * height)
    except zlib.error:
        raise PngError("is damaged") from None
    if len(raw) != (row + 1) * height:
        raise PngError("holds fewer rows than it says")
    if colour == 3:
        plain, clear = of.get(b"PLTE", b""), of.get(b"tRNS", b"")
        table = [(*plain[i * 3:i * 3 + 3], clear[i] if i < len(clear) else 255) for i in range(len(plain) // 3)]
    elif colour == 0:
        most = (1 << bits) - 1
        table = [(v * 255 // most,) * 3 + (255,) for v in range(most + 1)]
    step, above, rows = max(1, bits * samples // 8), bytearray(row), []
    for y in range(height):
        line = bytearray(raw[y * (row + 1) + 1:(y + 1) * (row + 1)])
        _unfilter(raw[y * (row + 1)], line, above, step)
        above = line
        if samples == 1:
            values = line if bits == 8 else [line[x * bits // 8] >> (8 - bits - x * bits % 8) & ((1 << bits) - 1) for x in range(width)]
            try:
                rows.append([table[v] for v in values])
            except IndexError:
                raise PngError("uses a colour that it does not have") from None
        elif colour == 2:
            rows.append([(*line[i:i + 3], 255) for i in range(0, row, 3)])
        elif colour == 4:
            rows.append([(line[i], line[i], line[i], line[i + 1]) for i in range(0, row, 2)])
        else:
            rows.append([tuple(line[i:i + 4]) for i in range(0, row, 4)])
    return width, height, rows


def size(data):
    """(width, height) of a PNG, from its first chunk alone."""
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR" or len(data) < 24:
        raise PngError("is not a PNG")
    return struct.unpack_from(">II", data, 16)


def _far(a, b):
    return max(abs(x - y) for x, y in zip(a, b)) > 48


@functools.lru_cache(maxsize=64)  # a picture stands on several pages, and several checks look at it
def fault(data):
    """What is wrong with a picture of a whole window, or None."""
    try:
        width, height, rows = read(data)
    except PngError as error:
        return str(error)
    if said(data):
        return f"carries words beside its pixels ({', '.join(said(data))})"
    if min(width, height) < 200:
        return f"is only {width} by {height} pixels"
    if not any(p[3] for row in rows for p in row):
        return "is empty"
    colours = set()
    for row in rows:
        colours.update(row)
        if len(colours) > 7:
            break
    else:
        return "is of one colour" if len(colours) == 1 else f"has only {len(colours)} colours"
    inward = {"top": (width, height, lambda at, deep: rows[deep][at]), "bottom": (width, height, lambda at, deep: rows[-1 - deep][at]),
              "left": (height, width, lambda at, deep: rows[at][deep]), "right": (height, width, lambda at, deep: rows[at][-1 - deep])}
    for side, (long, far, pixel) in inward.items():
        # A bar or a pane may end at the edge of a window. What stands on a ground there, with the same ground on both sides,
        # is a control or text that is cut, unless it is a pane or a line. Those end nowhere on the ground: both borders go
        # straight on to the other side of the window, or past its middle to a bar that crosses the ground on both sides. One
        # step where the ground lies open across the whole of it is an end, and so is the last step before the other side.
        def ends_nowhere(start, end):
            def goes_on(rim, beside, deep):  # where something of its own colour joins it from the side, there is no border
                own = pixel(rim, deep)
                return _far(own, pixel(beside, deep)) or not _far(own, pixel(rim, 0)) and _far(own, pixel(beside, 0))
            good = 0
            for deep in range(far):
                if deep > far // 2 and good >= deep * 0.9 and all(_far(pixel(at, deep), pixel(at, deep - 1)) for at in (start - 1, end)):
                    return True
                if deep and not any(_far(pixel(at, deep), pixel(start - 1, deep)) for at in range(start, end + 1)):
                    return False
                good += goes_on(start, start - 1, deep) and goes_on(end - 1, end, deep)
            return good >= far * 0.9
        runs = [[pixel(0, 0), 0, pixel(0, 0), 0]]  # its first colour, its length, its last colour, where it begins
        for at in range(long):
            colour = pixel(at, 0)
            if _far(colour, runs[-1][2]):
                runs.append([colour, 0, colour, at])
            runs[-1][1] += 1
            runs[-1][2] = colour
        for before, (_, size, _, start), after in zip(runs, runs[1:], runs[2:]):
            if not _far(before[2], after[0]) and not ends_nowhere(start, start + size):
                return f"is cut at its {side} edge"
    return None
