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


def _png(data):
    """The width and height of a whole PNG: every chunk has its checksum, and the picture ends with its last row."""
    at, chunks, packed = len(PNG), [], b""
    while not chunks or chunks[-1] != b"IEND":
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if len(body) != length or struct.unpack_from(">I", data, at + 8 + length)[0] != zlib.crc32(kind + body):
            raise ValueError("its PNG is damaged")
        if not chunks:
            width, height, bits, colour, method, filters, woven = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            packed += body
        chunks.append(kind)
        at += 12 + length
    channels, allowed = DEPTHS[colour]
    if chunks[0] != b"IHDR" or bits not in allowed or (method, filters) != (0, 0) or woven > 1 or (colour == 3 and b"PLTE" not in chunks) \
            or not 0 < width <= 256 or not 0 < height <= 256:
        raise ValueError("its PNG is damaged")
    passes = [((width - left + right - 1) // right, (height - top + down - 1) // down) for left, top, right, down in ADAM7] if woven else [(width, height)]
    lengths = [1 + (wide * channels * bits + 7) // 8 for wide, high in passes if wide > 0 for _ in range(high)]
    stream = zlib.decompressobj()
    rows = stream.decompress(packed, sum(lengths) + 1)
    if len(rows) != sum(lengths) or not stream.eof:
        raise ValueError("its PNG is damaged")
    at = 0
    for length in lengths:
        if rows[at] > 4:  # the five ways to filter a row
            raise ValueError("its PNG is damaged")
        at += length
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
    end = header + 4 * colours + height * ((width * bits + 31) // 32 * 4)
    if len(data) < end + height * ((width + 31) // 32 * 4) and not (bits == 32 and len(data) == end):
        raise ValueError("its bitmap is cut off")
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
        if made.is_symlink():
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
