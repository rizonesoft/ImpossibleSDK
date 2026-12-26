#!/usr/bin/env python3
"""The icon of a program's executable. Stdlib only.

    python3 tools/app_icon.py <icon.ico or program.exe>    names the frames in it

`tools/app_build.py` puts the .ico that app.json names, or `identity/icon.ico` without one, into each program of app.json.
A program with a resource script of its own among its SOURCES keeps that and gets nothing from here.
"""
import struct
import sys
import zlib
from pathlib import Path

NEEDED = (16, 24, 32, 48, 64, 256)  # what Explorer, the taskbar and Alt+Tab ask for at 100 to 400 percent
USUAL = "identity/icon.ico"
PNG = b"\x89PNG\r\n\x1a\n"


def _png(data):
    """The width and height of a whole PNG: every chunk has its checksum and the picture its rows."""
    at, size, rows = len(PNG), None, []
    while True:
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if len(body) != length or struct.unpack_from(">I", data, at + 8 + length)[0] != zlib.crc32(kind + body):
            raise ValueError("its PNG is damaged")
        if kind == b"IHDR":
            size = struct.unpack_from(">II", body)
            depth = body[8] * {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[body[9]]
        elif kind == b"IDAT":
            rows.append(body)
        elif kind == b"IEND":
            break
        at += 12 + length
    most = size[1] * (1 + (size[0] * depth + 7) // 8)
    if size[0] > 256 or size[1] > 256 or len(zlib.decompressobj().decompress(b"".join(rows), most + 1)) != most:
        raise ValueError("its PNG is damaged")
    return size


def _bitmap(data):
    """The width and height of a whole bitmap frame: a header, its colours, the picture and the mask of one bit."""
    header, width, height, _, bits = struct.unpack_from("<IiiHH", data)
    colours = struct.unpack_from("<I", data, 32)[0] or (1 << bits if bits <= 8 else 0)
    height //= 2
    if header != 40 or bits not in (1, 4, 8, 24, 32) or not 0 < width <= 256 or not 0 < height <= 256:
        raise ValueError("its bitmap is damaged")
    if len(data) < 40 + 4 * colours + height * ((width * bits + 31) // 32 * 4 + (width + 31) // 32 * 4):
        raise ValueError("its bitmap is cut off")
    return width, height


def frames(data, name):
    """{size: picture} of an .ico, or a ValueError that names the file and the frame."""
    try:
        zero, kind, count = struct.unpack_from("<HHH", data)
        if (zero, kind) != (0, 1):
            raise ValueError
        entries = [struct.unpack_from("<BBBBHHII", data, 6 + 16 * i) for i in range(count)]
    except (struct.error, ValueError):
        raise ValueError(f"{name} is not a whole .ico file") from None
    found = {}
    for width, height, *_, length, at in entries:
        width, height = width or 256, height or 256
        picture = data[at:at + length]
        try:
            if len(picture) != length or at < 6 + 16 * count:
                raise ValueError("it is not in the file")
            if (_png if picture.startswith(PNG) else _bitmap)(picture) != (width, height):
                raise ValueError("its picture has another size")
        except (struct.error, KeyError, TypeError, IndexError, zlib.error):
            raise ValueError(f"{name}: the frame of {width} is damaged") from None
        except ValueError as why:
            raise ValueError(f"{name}: the frame of {width}: {why}") from None
        if width == height:
            found.setdefault(width, picture)
    missing = [str(size) for size in NEEDED if size not in found]
    if missing:
        raise ValueError(f"{name} has no frame of {', '.join(missing)}: it needs {', '.join(map(str, NEEDED))}")
    return found


def of(program, entry):
    """The .ico of one program of app.json as a path in its folder, or None. A .png or .bmp there is for its pages, so it is no answer."""
    named = entry.get("icon", "")
    if named.endswith(".ico"):
        return named
    return USUAL if (Path(program) / USUAL).is_file() else None


def _write(path, data):
    if not path.is_file() or path.read_bytes() != data:  # an unchanged file is not compiled again
        path.write_bytes(data)


def prepare(program, out, entries):
    """Write generated/icons/<program>/app.rc into the build folder for every program that has an icon. The answer is for IMPOSSIBLE_ICONS."""
    names = []
    for entry in entries:
        icon = of(program, entry)
        if icon is None:
            continue
        try:
            data = (Path(program) / icon).read_bytes()
        except OSError as why:
            raise ValueError(f"{entry['name']}: {icon} cannot be read ({why.strerror})") from None
        frames(data, f"{entry['name']}: {icon}")
        name = entry["entry"][:-len(".exe")]
        folder = Path(out) / "generated" / "icons" / name
        folder.mkdir(parents=True, exist_ok=True)
        _write(folder / "icon.ico", data)
        _write(folder / "app.rc", b'1 ICON "icon.ico"\n')  # beside it, so that no path of this computer comes near the program
        names.append(name)
    return names


def in_program(data):
    """{size: picture} of the icon that Explorer shows for an executable: the first group in its resources. Empty without one."""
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
        while at & 0x80000000:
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
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    data = Path(sys.argv[1]).read_bytes()
    try:
        found = in_program(data) if data[:2] == b"MZ" else frames(data, sys.argv[1])
    except ValueError as why:
        raise SystemExit(f"error: {why}") from None
    print(", ".join(map(str, sorted(found))) or "no icon")


if __name__ == "__main__":
    main()
