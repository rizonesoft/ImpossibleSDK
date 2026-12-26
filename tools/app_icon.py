#!/usr/bin/env python3
"""The icon of a program's executable. Stdlib only.

    python3 tools/app_icon.py <icon.ico or program.exe>       names the frames in it
    python3 tools/app_icon.py lay <program> <name> <folder>   what cmake/ImpossibleSDK.cmake runs for a program with an icon

`tools/app_build.py` puts the .ico that app.json names, or `identity/icon.ico` without one, into each program of app.json.
A program with a resource script of its own among its SOURCES keeps that and gets nothing from here, and its icon is not read.
"""
import os
import struct
import sys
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
        if way > 4:
            raise ValueError("its PNG is damaged")
        for i in range(length) if way else ():
            left, up, corner = row[i - step] if i >= step else 0, above[i], above[i - step] if i >= step else 0
            near = min((abs(up - corner), 0, left), (abs(left - corner), 1, up), (abs(left + up - 2 * corner), 2, corner))[2]
            row[i] = row[i] + (left, up, (left + up) // 2, near)[way - 1] & 255
        whole.append(bytes(row))
        above = row
    return whole


def _highest(row, wide, bits):
    """The highest number among the pixels of a row of 8 bits or fewer each."""
    return max(row[i * bits // 8] >> (8 - bits - i * bits % 8) & (1 << bits) - 1 for i in range(wide))


def _png(data):
    """The width and height of a whole PNG: every chunk has its checksum, and the picture ends with its last row."""
    at, chunks, packed, colours = len(PNG), [], b"", 0
    while not chunks or chunks[-1] != b"IEND":
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if len(body) != length or struct.unpack_from(">I", data, at + 8 + length)[0] != zlib.crc32(kind + body):
            raise ValueError("its PNG is damaged")
        if not chunks:
            width, height, bits, colour, method, filters, woven = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            packed += body
        elif kind == b"PLTE":
            colours = length // 3
        chunks.append(kind)
        at += 12 + length
    channels, allowed = DEPTHS[colour]
    if chunks[0] != b"IHDR" or bits not in allowed or (method, filters) != (0, 0) or woven > 1 \
            or not 0 < width <= 256 or not 0 < height <= 256:
        raise ValueError("its PNG is damaged")
    passes = [((width - left + right - 1) // right, (height - top + down - 1) // down) for left, top, right, down in ADAM7] if woven else [(width, height)]
    passes = [(wide, high, (wide * channels * bits + 7) // 8) for wide, high in passes if wide > 0 and high > 0]
    size = sum(high * (1 + length) for _, high, length in passes)
    stream = zlib.decompressobj()
    rows, at = stream.decompress(packed, size + 1), 0
    if len(rows) != size or not stream.eof:
        raise ValueError("its PNG is damaged")
    for wide, high, length in passes:
        for row in _unfilter(rows[at:at + high * (1 + length)], length, max(1, channels * bits // 8)):
            if colour == 3 and _highest(row, wide, bits) >= colours:
                raise ValueError("its PNG names a colour that it does not have")
        at += high * (1 + length)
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
        end = 6 + 16 * count
        for *_, length, at in sorted(entries, key=lambda entry: entry[-1]):
            if at < end:  # in the directory, or in the picture before it
                raise ValueError
            end = at + length
    except (struct.error, ValueError):
        raise ValueError(f"{name} is not a whole .ico file") from None
    found = {}
    for width, height, *_, length, at in entries:
        width, height = width or 256, height or 256
        picture = data[at:at + length]
        try:
            if len(picture) != length:
                raise ValueError("it is not in the file")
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
    if path.is_symlink() or not path.is_file() or path.read_bytes() != data:  # an unchanged file is not compiled again
        half = path.with_name(path.name + ".half")
        half.unlink(missing_ok=True)
        half.write_bytes(data)
        os.replace(half, path)  # a link that stands there goes, and what it names stays


def lay(program, name, folder):
    """Write app.rc and the icon beside it into a folder of the build, for the program whose executable has that name."""
    said, icon = of(program)[name.lower()]
    try:
        data = (Path(program) / icon).read_bytes()
    except OSError as why:
        raise ValueError(f"{said}: {icon} cannot be read ({why.strerror})") from None
    frames(data, f"{said}: {icon}")
    folder = Path(folder)
    for made in (folder.parents[1], folder.parent, folder):  # generated, icons and the program's own, in the build folder
        if made.is_symlink() or made.is_junction():
            raise ValueError(f"{made} is a link, so nothing is written there")
        made.mkdir(exist_ok=True)
    _write(folder / "icon.ico", data)
    _write(folder / "app.rc", b'1 ICON "icon.ico"\n')  # beside it, so that no path of this computer comes near the program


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
        if len(sys.argv) == 5 and sys.argv[1] == "lay":
            return lay(*sys.argv[2:])
        if len(sys.argv) != 2:
            raise SystemExit(__doc__)
        data = Path(sys.argv[1]).read_bytes()
        found = in_program(data) if data[:2] == b"MZ" else frames(data, sys.argv[1])
    except ValueError as why:
        raise SystemExit(f"error: {why}") from None
    print(", ".join(map(str, sorted(found))) or "no icon")


if __name__ == "__main__":
    main()
