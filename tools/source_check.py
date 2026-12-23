#!/usr/bin/env python3
"""Refuse Windows headers outside the Windows layer of the SDK.

    python tools/source_check.py                     the SDK itself
    python tools/source_check.py ../Hello/src DIR    the code of a program, and of what it takes from others

A type or a constant of a Windows header leaves no symbol, so the link cannot see it: the source is read instead. A header
counts as Windows' when the pinned toolchain has it and neither C, C++ nor POSIX does, so one that the toolchain adds is
known without an edit here. Comments, strings, joined lines and trigraphs are read as the compiler reads them, and a
condition around a line changes nothing: the line is there. Only the files in `windows_layer` of the SDK's own
parts.json may name such a header; a program has none.

tools/app_build.py asks the same of every file that the compiler read for a program that ships, so there no folder can be
forgotten. A program for tests alone (impossible_add_test_program) may use Windows as it likes.

Exit code: 0 when no file does, 1 with each such line as path:line, 2 when there was nothing to read.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap  # noqa: E402
import check_parts  # noqa: E402

OWN = ("src", "ui", "parts", "include", "samples")
CODE = {".c", ".h", ".cc", ".cpp", ".cxx", ".c++", ".hh", ".hpp", ".hxx", ".inc", ".inl", ".ipp", ".tpp", ".ixx", ".cppm"}
SKIPPED = {"build", "node_modules", "__pycache__"}
# What the toolchain's folder holds beside Windows' headers. C++ has a folder of its own there.
PORTABLE = set("""assert complex ctype errno fenv float inttypes iso646 limits locale math setjmp signal stdalign stdarg stdatomic stdbit
    stdbool stdckdint stddef stdint stdio stdlib stdnoreturn string tgmath threads time uchar wchar wctype
    dirent fcntl ftw getopt libgen pthread sched semaphore strings unistd utime
    sys/fcntl sys/file sys/param sys/stat sys/time sys/types sys/unistd sys/utime""".split())
IMPORT = re.compile(r"^\s*(?:export\s+)?import\s*([<\"].*)$")


def windows_headers(home=None):
    """The names of Windows' headers in the pinned toolchain, in small letters."""
    home = home or bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw"))
    names = set()
    for folder in (home / "x86_64-w64-mingw32/include", home / "include"):  # where the toolchain for Linux has them, and the one for Windows
        for top, folders, files in os.walk(folder):
            folders[:] = [name for name in folders if name != "c++"]
            names |= {Path(top, name).relative_to(folder).as_posix().lower() for name in files}
    names = {name for name in names if name.removesuffix(".h") not in PORTABLE}
    if "windows.h" not in names:
        raise SystemExit(f"source_check: no Windows headers in {home}: run tools/bootstrap.py")
    return names


def included(line):
    """(the sign it opens with, the name) of an include or a header import, ("", text) of one that only the compiler can work out, or None."""
    found = check_parts.INCLUDE_DIRECTIVE_RE.match(line) or IMPORT.match(line)
    if not found:
        return None
    said = found[1].strip()
    end = said.find({"<": ">", '"': '"'}.get(said[:1], "\0"), 1)
    return (said[0], said[1:end].strip().replace("\\", "/")) if end > 0 else ("", said)


def files_of(folder, faults):
    """The code in a folder. A folder that cannot be listed or is a link is a fault, for nobody looked into it."""
    def closed(error):
        faults.append((None, f"{Path(error.filename or folder).as_posix()}:1: cannot be read: {error.strerror}"))
    for top, folders, names in os.walk(folder, onerror=closed):
        folders[:] = sorted(n for n in folders if n not in SKIPPED and not n.startswith("."))
        faults += [(None, f"{Path(top, n).as_posix()}:1: is a link, which is not followed: name the folder itself") for n in folders if Path(top, n).is_symlink()]
        yield from (Path(top, name) for name in sorted(names) if Path(name).suffix.lower() in CODE)


def compiled(out, targets):
    """Every file of others than this SDK and its toolchain that the compiler read for these targets of a build folder."""
    part = {p["name"]: p for p in bootstrap.components()}
    ninja = str(bootstrap.home(part["ninja"]) / part["ninja"]["probe"])

    def ask(*arguments):
        return subprocess.run([ninja, "-C", str(out), "-t", *arguments], check=True, capture_output=True, text=True, encoding="utf-8", timeout=300).stdout
    objects = {name for name in ask("inputs", "-0", "-E", *targets).split("\0") if name.lower().endswith((".obj", ".o"))}
    ours = [path.resolve() for path in (ROOT, *(bootstrap.home(p) for p in [part["llvm-mingw"], *bootstrap.sources()]))]
    files, read = set(), set()
    for block in re.split(r"\n(?=\S)", ask("deps")):
        first, *paths = block.split("\n")
        name = first.rpartition(": #deps ")[0]
        if name in objects:
            read.add(name)
            files |= {Path(out, path.strip()).resolve() for path in paths if path.strip()}
    if not objects or objects - read:
        raise SystemExit(f"error: what the compiler read is not known for {', '.join(sorted(objects - read)[:3]) or ', '.join(targets)}")
    theirs = sorted(path for path in files if not any(path.is_relative_to(own) for own in ours))
    # A font or picture that #embed takes in is data. No compiler reads code with a zero byte in it.
    return [path for path in theirs if path.suffix.lower() in CODE or b"\0" not in path.read_bytes()]


def check(folders, layer=(), headers=None):
    """(faults, number of files read). A quoted name is first a file of these folders: beside the one that names it, or
    anywhere else, as the include folders of a build are not known here. A header of ours that only the layer includes
    belongs to it."""
    headers = headers or windows_headers()
    layer = {Path(path).resolve() for path in layer}
    seen, faults, users = set(), [], {}
    waiting = [path for folder in folders for path in ([folder] if folder.is_file() else files_of(folder, faults))]
    known = {}
    for path in waiting:
        known.setdefault(path.name.lower(), []).append(path)
    while waiting:
        path = waiting.pop(0)
        here = path.resolve()
        if here in seen:
            continue
        seen.add(here)
        try:
            if not path.is_file():
                raise OSError("is no file")
            lines = check_parts._logical_lines_for_file(path, path.as_posix())
        except (check_parts.PartsError, OSError, UnicodeError) as error:
            faults.append((here, f"{path.as_posix()}:1: cannot be read: {error}"))
            continue
        for number, line in lines:
            sign, name = included(line) or (None, None)
            if sign is None:
                continue
            if sign == '"':
                asked = "/" + os.path.normpath(name).replace("\\", "/").lower().lstrip("./")
                ours = [path.parent / name] if (path.parent / name).is_file() else \
                    [other for other in known.get(Path(name).name.lower(), ()) if ("/" + other.as_posix().lower()).endswith(asked)]
                for other in ours:
                    users.setdefault(other.resolve(), set()).add(here)
                waiting += ours
                if ours:
                    continue
            if not sign:
                faults.append((here, f"{path.as_posix()}:{number}: {name!r} is worked out by the compiler: write the name of the header"))
            elif os.path.normpath(name).replace("\\", "/").lower() in headers:
                faults.append((here, f"{path.as_posix()}:{number}: <{name}> is a header of Windows, and only the Windows layer of the SDK may name one"))
    while more := {path for path, by in users.items() if path not in layer and by - {path} and by - {path} <= layer}:
        layer |= more
    return [fault for path, fault in faults if path not in layer], len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="*", type=Path, help="the program's code and the folders of what it takes from others")
    args = parser.parse_args()
    folders = args.folders or [ROOT / name for name in OWN]
    gone = [str(folder) for folder in folders if not folder.exists()]
    if gone:
        print(f"source_check: there is no {', '.join(gone)}", file=sys.stderr)
        return 2
    layer = [ROOT / path for path in json.loads((ROOT / "parts.json").read_text(encoding="utf-8"))["windows_layer"]]
    faults, count = check(folders, layer)
    if not count:
        print("source_check: no C or C++ file there", file=sys.stderr)
        return 2
    for fault in faults:
        print(fault)
    print(f"source_check: {count} files, {len(faults) or 'no'} fault{'s' if len(faults) != 1 else ''}")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
