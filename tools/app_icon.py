#!/usr/bin/env python3
"""The icon of a program's executable. Stdlib only.

    python3 tools/app_icon.py <icon.ico or program.exe>    names the frames in it

`tools/app_build.py` puts the .ico that app.json names, or `identity/icon.ico` without one, into each program of app.json.
A program with a resource script of its own among its SOURCES keeps that and gets nothing from here, and its icon is not read.
"""
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
import app_json

NEEDED = (16, 24, 32, 48, 64, 256)  # what Explorer, the taskbar and Alt+Tab ask for at 100 to 400 percent
USUAL = "identity/icon.ico"
PNG = b"\x89PNG\r\n\x1a\n"
MOST = 256  # frames in a file, as in parts/ico/ico.h; the rules for the directory and for a bitmap are those of parts/ico/read.c
DEPTHS = {0: (1, (1, 2, 4, 8, 16)), 2: (3, (8, 16)), 3: (1, (1, 2, 4, 8)), 4: (2, (8, 16)), 6: (4, (8, 16))}  # of a PNG: channels, bits
ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


def _unfilter(rows, length, step):
    """The rows of one pass of a PNG as they were before they were filtered."""
    above, whole = bytes(length), []
    for at in range(0, len(rows), length + 1):
        way, row = rows[at], bytearray(rows[at + 1:at + 1 + length])
        for i in range(length) if way else ():
            left, up, corner = row[i - step] if i >= step else 0, above[i], above[i - step] if i >= step else 0
            if way == 4:
                left = min((abs(up - corner), 0, left), (abs(left - corner), 1, up), (abs(left + up - 2 * corner), 2, corner))[2]
            row[i] = row[i] + (left, up, (left + up) // 2, left)[way - 1] & 255
        whole.append(bytes(row))
        above = row
    return whole


def _highest(row, wide, bits):
    """The highest number among the pixels of a row of 8 bits or fewer each."""
    return max(row[i * bits // 8] >> (8 - bits - i * bits % 8) & (1 << bits) - 1 for i in range(wide))


def _chunks(data):
    """The chunks of a PNG in their order. After the last one nothing counts, as for every reader."""
    at = len(PNG)
    while True:
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if not kind.isalpha() or len(body) != length or struct.unpack_from(">I", data, at + 8 + length)[0] != zlib.crc32(kind + body):
            raise ValueError("its PNG is damaged")
        yield kind, body
        if kind == b"IEND":
            return
        at += 12 + length


def _png(data):
    """The width and height of a PNG that is whole by every rule of parts/png/png.c: the order and the size of its chunks, their checksums,
    each row of the picture, and each colour that a pixel names."""
    first, *chunks = _chunks(data)
    width, height, bits, colour, method, filters, woven = struct.unpack(">IIBBBBB", first[1])
    channels, allowed = DEPTHS[colour]
    kinds = [kind for kind, _ in chunks]
    size = {kind: len(body) for kind, body in chunks}
    named = size.get(b"PLTE", 0) // 3
    pictures = [i for i, kind in enumerate(kinds) if kind == b"IDAT"]
    early = [kind for kind in kinds[:pictures[0]] if kind in (b"PLTE", b"tRNS")] if pictures else []
    clear = {0: size.get(b"tRNS") == 2, 2: size.get(b"tRNS") == 6, 3: 0 < size.get(b"tRNS", 0) <= named}.get(colour, False)
    if (first[0] != b"IHDR" or bits not in allowed or (method, filters) != (0, 0) or woven > 1 or not 0 < width <= 256 or not 0 < height <= 256
            or any(kind[:1].isupper() and kind not in (b"PLTE", b"IDAT", b"IEND") for kind in kinds)  # one that a reader has to know
            or not pictures or pictures[-1] - pictures[0] >= len(pictures) or size[b"IEND"]
            or early not in ([], [b"PLTE"], [b"tRNS"], [b"PLTE", b"tRNS"]) or len(early) != kinds.count(b"PLTE") + kinds.count(b"tRNS")
            or (b"PLTE" in early and (colour in (0, 4) or size[b"PLTE"] % 3 or not 0 < named <= (1 << bits if colour == 3 else 256)))
            or (colour == 3 and b"PLTE" not in early) or (b"tRNS" in early and not clear)):
        raise ValueError("its PNG is damaged")
    passes = [((width - left + right - 1) // right, (height - top + down - 1) // down) for left, top, right, down in ADAM7] if woven else [(width, height)]
    passes = [(wide, high, (wide * channels * bits + 7) // 8) for wide, high in passes if wide > 0 and high > 0]
    whole = sum(high * (1 + length) for _, high, length in passes)
    stream = zlib.decompressobj()
    rows, at = stream.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"), whole + 1), 0
    if len(rows) != whole or not stream.eof:
        raise ValueError("its PNG is damaged")
    for wide, high, length in passes:
        part = rows[at:at + high * (1 + length)]
        if max(part[::1 + length]) > 4:  # the five ways to filter a row
            raise ValueError("its PNG is damaged")
        if colour == 3 and any(_highest(row, wide, bits) >= named for row in _unfilter(part, length, 1)):
            raise ValueError("its PNG names a colour that it does not have")
        at += len(part)
    return width, height


def _bitmap(data):
    """The width and height of a whole bitmap frame: a header, its colours, the picture, and the mask, which one of 32 bits may lack."""
    header, width, height, planes, bits, packed = struct.unpack_from("<IiiHHI", data)
    colours = struct.unpack_from("<I", data, 32)[0]
    if header not in (40, 108, 124) or planes != 1 or packed or bits not in (1, 4, 8, 16, 24, 32) or height % 2 \
            or not 0 < width <= 256 or not 0 < height <= 512 or (bits <= 8 and colours > 1 << bits):
        raise ValueError("its bitmap is damaged")
    height //= 2
    if bits <= 8:
        colours = colours or 1 << bits
    start, length = header + 4 * colours, (width * bits + 31) // 32 * 4
    end = start + height * length
    if len(data) < end + height * ((width + 31) // 32 * 4) and not (bits == 32 and len(data) == end):
        raise ValueError("its bitmap is cut off")
    if bits <= 8 and any(_highest(data[at:at + length], width, bits) >= colours for at in range(start, end, length)):
        raise ValueError("its bitmap names a colour that it does not have")
    return width, height


def frames(data, name):
    """{size: picture} of an .ico, or a ValueError that names the file and the frame."""
    try:
        zero, kind, count = struct.unpack_from("<HHH", data)
        if (zero, kind) != (0, 1) or not 0 < count <= MOST:
            raise ValueError
        entries = [struct.unpack_from("<BBBBHHII", data, 6 + 16 * i) for i in range(count)]
    except (struct.error, ValueError):
        raise ValueError(f"{name} is not a whole .ico file") from None
    found, end = {}, 6 + 16 * count
    for width, height, *_, length, at in sorted(entries, key=lambda entry: entry[-1]):  # as they lie in the file
        width, height = width or 256, height or 256
        picture = data[at:at + length]
        try:
            if at < end or not length or len(picture) != length:
                raise ValueError("its picture lies in another one or outside the file")
            end = at + length
            if (_png if picture.startswith(PNG) else _bitmap)(picture) != (width, height):
                raise ValueError("its picture has another size")
        except (struct.error, KeyError, zlib.error):
            raise ValueError(f"{name}: the frame of {width} is damaged") from None
        except ValueError as why:
            raise ValueError(f"{name}: the frame of {width}: {why}") from None
        if width == height:
            found.setdefault(width, picture)
    missing = [str(size) for size in NEEDED if size not in found]
    if missing:
        raise ValueError(f"{name} has no frame of {', '.join(missing)}: it needs {', '.join(map(str, NEEDED))}")
    return found


def of(program):
    """{executable without .exe, in small letters: (program, path of its .ico)} of app.json. A .png or .bmp there is for the pages, so it is no answer."""
    usual = USUAL if (Path(program) / USUAL).is_file() else None
    found = {}
    for entry in app_json.program_entries(app_json.load_file(Path(program) / "app.json")):
        icon = entry["icon"] if entry.get("icon", "").endswith(".ico") else usual
        if icon:
            found[entry["entry"][:-len(".exe")].lower()] = entry["name"], icon
    return found


def _write(path, data):
    file, half = tempfile.mkstemp(prefix=path.name, dir=path.parent)  # new and its own, so that no link can stand there
    try:
        with os.fdopen(file, "wb") as open_file:
            open_file.write(data)
        os.replace(half, path)
    except OSError:  # a full disk, or a file that somebody holds open: the old one stays whole
        os.unlink(half)
        raise


def lay(program, name, folder):
    """Write app.rc and the icon beside it into a folder of the build, for the program whose executable has that name."""
    said, icon = of(program)[name.lower()]
    try:
        data = (Path(program) / icon).read_bytes()
    except OSError as why:
        raise ValueError(f"{said}: {icon} cannot be read ({why.strerror})") from None
    folder = Path(folder)
    for made in (folder.parents[1], folder.parent, folder):  # generated, icons and the program's own, in the build folder
        if made.is_symlink() or made.is_junction():
            raise ValueError(f"{made} is a link, so nothing is written there")
        made.mkdir(exist_ok=True)
    try:
        frames(data, f"{said}: {icon}")  # each time, because a newer SDK may refuse what an older one took
    except ValueError as why:
        raise ValueError(f"{why}. Put an .ico with {', '.join(map(str, NEEDED))} pixels there, for example from https://icons.impossibleos.co") from None
    for path, holds in ((folder / "icon.ico", data), (folder / "app.rc", b'1 ICON "icon.ico"\n')):  # beside it, so that no path of this computer comes near the program
        if path.is_symlink():
            raise ValueError(f"{path} is a link, so nothing is written there")
        if not path.is_file() or path.read_bytes() != holds:  # an unchanged file is not compiled again
            _write(path, holds)


def in_program(data):
    """{size: picture} of the icon that Explorer shows for an executable: the first group in its resources. Empty without one."""
    try:
        return _in_program(data)
    except (struct.error, StopIteration, KeyError, IndexError):
        raise ValueError("the resources of this program are damaged") from None


def _in_program(data):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    sections, optional = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    base = struct.unpack_from("<I", data, pe + 24 + 112 + 2 * 8)[0]  # the third directory of a 64-bit program
    if not base:
        return {}
    table = [struct.unpack_from("<IIII", data, pe + 24 + optional + 40 * i + 8) for i in range(sections)]

    def place(address):
        return next(raw + address - start for size, start, length, raw in table if start <= address < start + max(size, length))

    root = place(base)

    def children(at):
        named, numbered = struct.unpack_from("<HH", data, root + at + 12)
        return [struct.unpack_from("<II", data, root + at + 16 + 8 * i) for i in range(named + numbered)]

    def first(at):
        for _ in range(3):  # kind, name and language: deeper than that no program goes
            if at & 0x80000000:
                at = children(at & 0x7FFFFFFF)[0][1]
        address, size = struct.unpack_from("<II", data, root + at)
        return data[place(address):place(address) + size]

    kinds = dict(children(0))
    if 14 not in kinds:
        return {}
    group = first(kinds[14])
    pictures = {number: first(at) for number, at in children(kinds[3] & 0x7FFFFFFF)}
    entries = [struct.unpack_from("<BBBBHHIH", group, 6 + 14 * i) for i in range(struct.unpack_from("<H", group, 4)[0])]
    return {entry[0] or 256: pictures[entry[7]] for entry in entries}


def main():
    try:
        if len(sys.argv) != 2:
            raise SystemExit(__doc__)
        data = Path(sys.argv[1]).read_bytes()
        found = in_program(data) if data[:2] == b"MZ" else frames(data, sys.argv[1])
    except ValueError as why:
        raise SystemExit(f"error: {why}") from None
    print(", ".join(map(str, sorted(found))) or "no icon")


if __name__ == "__main__":
    main()
