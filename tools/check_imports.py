#!/usr/bin/env python3
"""Fail when a program needs more of Windows than its tier allows. Stdlib only."""
import argparse
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers as tiers_mod

TIERS = Path(__file__).resolve().parents[1] / "abi" / "tiers.json"
IMPORT, TLS, BOUND_IMPORT, DELAY_IMPORT = 1, 9, 11, 13
ORDINAL, BOUND, NOTHING = "imported by ordinal", "has bound imports", "is loaded for nothing"
TEST_BUILD_SECTION = ".imtest"
TEST_BUILD_REASON = "marked as a test-only build (.imtest section)"


def allowed(tier, tiers_path=None):
    return tiers_mod.allowed_functions(tier, TIERS if tiers_path is None else tiers_path)


def _pe_header_layout(data):
    """Validate the PE64 header and return (pe, optional, count, opt_size)."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError("not a PE program")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE program")
    machine, count = struct.unpack_from("<HH", data, pe + 4)
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    optional = pe + 24
    if optional + max(opt_size, 2) > len(data):
        raise ValueError("not a PE program")
    if machine != 0x8664 or struct.unpack_from("<H", data, optional)[0] != 0x20B:
        raise ValueError("not a 64-bit x86 program")
    if optional + opt_size + 40 * count > len(data):
        raise ValueError("the file is shorter than its sections")
    return pe, optional, count, opt_size


def pe_section_names(data):
    """Read PE64 section names directly from section headers without mapping the image."""
    _, optional, count, opt_size = _pe_header_layout(data)
    base = optional + opt_size
    return [
        data[base + 40 * i:base + 40 * i + 8].split(b"\0", 1)[0].decode("ascii", errors="replace")
        for i in range(count)
    ]


def pe_section_names_from_file(path):
    """Read PE64 section names from disk using bounded header I/O (returns None for non-PE files)."""
    with open(path, "rb") as handle:
        dos = handle.read(0x40)
        if len(dos) < 0x40 or dos[:2] != b"MZ":
            return None
        pe = struct.unpack_from("<I", dos, 0x3C)[0]
        handle.seek(pe)
        coff = handle.read(24)
        if len(coff) < 24 or coff[:4] != b"PE\0\0":
            return None
        machine, count = struct.unpack_from("<HH", coff, 4)
        opt_size = struct.unpack_from("<H", coff, 20)[0]
        if machine != 0x8664 or opt_size < 2:
            return None
        magic_bytes = handle.read(2)
        if len(magic_bytes) < 2 or struct.unpack_from("<H", magic_bytes, 0)[0] != 0x20B:
            return None
        handle.seek(pe + 24 + opt_size)
        table = handle.read(40 * count)
        if len(table) < 40 * count:
            return None
        return [
            table[40 * i:40 * i + 8].split(b"\0", 1)[0].decode("ascii", errors="replace")
            for i in range(count)
        ]


class Image:
    """The program laid out in memory as the loader maps it, so every address is read the way Windows reads it."""

    def __init__(self, data):
        _, optional, count, size = _pe_header_layout(data)
        image_size, headers = struct.unpack_from("<II", data, optional + 56)
        entries = struct.unpack_from("<I", data, optional + 108)[0]
        self.directory = [struct.unpack_from("<II", data, optional + 112 + 8 * i) for i in range(entries)]
        self.memory = bytearray(image_size)
        self.sections = pe_section_names(data)
        self.place(0, data[:headers])
        for i in range(count):
            sec_off = optional + size + 40 * i
            virtual_size, address, raw_size, raw = struct.unpack_from("<IIII", data, sec_off + 8)
            if raw_size and raw + raw_size > len(data):
                raise ValueError("the file is shorter than its sections")
            pages = (virtual_size or raw_size) + 0xFFF & ~0xFFF
            self.place(address, data[raw:raw + min(raw_size, pages)])

    def place(self, address, part):
        if address + len(part) > len(self.memory):
            raise ValueError("a section lies outside the image")
        self.memory[address:address + len(part)] = part

    def text(self, rva):
        return self.memory[rva:self.memory.index(b"\0", rva)].decode("ascii")

    def rva(self, index):
        return self.directory[index][0] if index < len(self.directory) else 0

    def imports(self):
        """Yield (dll, name) pairs; the name is ORDINAL, BOUND or NOTHING when it is not a plain import by name."""
        table = self.rva(IMPORT)
        while table:
            lookup, bound, _, name, address = struct.unpack_from("<IIIII", self.memory, table)
            if not name:
                return
            dll = self.text(name).lower()
            if bound:
                yield dll, BOUND
            entry = lookup or address
            if not struct.unpack_from("<Q", self.memory, entry)[0]:
                yield dll, NOTHING  # Windows loads it all the same
            while True:
                value = struct.unpack_from("<Q", self.memory, entry)[0]
                if not value:
                    break
                yield dll, ORDINAL if value >> 63 else self.text(value + 2)
                entry += 8
            table += 20


def is_test_build(data):
    return TEST_BUILD_SECTION in pe_section_names(data)


def test_build_reason(data):
    return TEST_BUILD_REASON if is_test_build(data) else None


def test_build_reason_from_file(path):
    sections = pe_section_names_from_file(path)
    if sections is None:
        return None
    return TEST_BUILD_REASON if TEST_BUILD_SECTION in sections else None


def _structural_problems(image, *, allow_test_build=False):
    found = []
    imports = []
    for dll, name in image.imports():
        if name in (ORDINAL, BOUND, NOTHING):
            found.append(f"{dll}: {name}")
        else:
            imports.append((dll, name))
    if image.rva(BOUND_IMPORT):
        found.append("has bound imports")
    if image.rva(DELAY_IMPORT):
        found.append("uses delay-loaded DLLs")
    if image.rva(TLS):
        found.append("uses thread-local storage")
    if not allow_test_build and TEST_BUILD_SECTION in image.sections:
        found.append(TEST_BUILD_REASON)
    return found, imports


def problems(data, tier, *, allow_test_build=False, tiers_path=None):
    image, table, found = Image(data), allowed(tier, tiers_path), []
    for dll, name in image.imports():
        if name in (ORDINAL, BOUND, NOTHING):
            found.append(f"{dll}: {name}")
        elif name not in table.get(dll, ()):
            found.append(f"{dll}: {name} is not in tier {tier}")
    if image.rva(BOUND_IMPORT):
        found.append("has bound imports")
    if image.rva(DELAY_IMPORT):
        found.append("uses delay-loaded DLLs")
    if image.rva(TLS):
        found.append("uses thread-local storage")
    if not allow_test_build and TEST_BUILD_SECTION in image.sections:
        found.append(TEST_BUILD_REASON)
    return found


def measure_tier(data, tiers_path=None, *, allow_test_build=False):
    """Measure the lowest tier in abi/tiers.json whose static functions cover all imports of data.

    Returns (tier_number, []) when measurable, or (None, [reason, ...]) when structural PE checks
    fail or any imported function is absent from every tier in abi/tiers.json.
    """
    path = TIERS if tiers_path is None else tiers_path
    image = Image(data)
    found, imports = _structural_problems(image, allow_test_build=allow_test_build)
    if found:
        return None, found
    spec = tiers_mod.load(path)
    cumulative = {}
    for entry in spec["tiers"]:
        for dll, funcs in entry["functions"].items():
            cumulative.setdefault(dll, set()).update(funcs)
        if all(name in cumulative.get(dll, ()) for dll, name in imports):
            return entry["tier"], []
    unknown = [
        f"{dll}: {name} is not in any tier of {Path(path).name}"
        for dll, name in imports
        if name not in cumulative.get(dll, ())
    ]
    return None, unknown or ["could not determine tier"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("--tier", type=int, required=True)
    parser.add_argument("--allow-test-build", action="store_true")
    args = parser.parse_args()
    try:
        found = problems(args.program.read_bytes(), args.tier, allow_test_build=args.allow_test_build)
    except (OSError, ValueError, struct.error) as error:
        found = [str(error)]
    for line in found:
        print(f"{args.program.name}: {line}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
