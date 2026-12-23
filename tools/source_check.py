#!/usr/bin/env python3
"""Refuse Windows headers outside the Windows layer of the SDK.

    python tools/source_check.py                     the SDK itself
    python tools/source_check.py ../Hello/src DIR    the code of a program, and of what it takes from others

A type or a constant of a Windows header leaves no symbol, so the link cannot see it: the source is read instead. A header
counts as Windows' when the pinned toolchain has it and neither C, C++ nor POSIX does, so one that the toolchain adds is
known without an edit here. Comments, strings, joined lines and trigraphs are read as the compiler reads them, and a
condition around a line changes nothing: the line is there. Only the files in `windows_layer` of the SDK's own
parts.json may name such a header or take in a file of that layer; a program has none.

Every name has to lead somewhere: to a file of the folders given, to this SDK or to the toolchain. One that leads nowhere is
a fault, because nobody read what it stands for. `--absent sys/mman.h` says that a header of another system is not taken.

tools/app_build.py asks the same of every file that the compiler read for a program that ships, so there no folder can be
forgotten. A program for tests alone (impossible_add_test_program) may use Windows as it likes.

Exit code: 0 when no file does, 1 with each such line as path:line, 2 when a folder is not there or has no code.
"""
import argparse
import concurrent.futures
import json
import os
import re
import shlex
import subprocess
import sys
from collections import deque
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap  # noqa: E402
import check_parts  # noqa: E402
import workers  # noqa: E402

OWN = ("src", "ui", "parts", "include", "samples")
# What the SDK names and does not hold: a header of Linux, for its tests there, and one of the pinned source of the C++ library.
ELSEWHERE = ("sys/syscall.h", "include/to_chars_floating_point.h")
CODE = {".c", ".h", ".cc", ".cpp", ".cxx", ".c++", ".hh", ".hpp", ".hxx", ".inc", ".inl", ".ipp", ".tpp", ".ixx", ".cppm"}
LONGEST = 64 << 20  # bytes of one file; the longest that anybody ships as one, SQLite, has 9 MB
# What the toolchain's folder holds beside Windows' headers. C++ has a folder of its own there.
PORTABLE = set("""assert complex ctype errno fenv float inttypes iso646 limits locale math setjmp signal stdalign stdarg stdatomic stdbit
    stdbool stdckdint stddef stdint stdio stdlib stdnoreturn string tgmath threads time uchar wchar wctype
    dirent fcntl ftw getopt libgen pthread sched semaphore strings unistd utime
    sys/fcntl sys/file sys/param sys/stat sys/time sys/types sys/unistd sys/utime""".split())
# In C++ a line that begins so takes in a header or a module, and the name may come out of a macro.
IMPORT = re.compile(r"^\s*(?:export\s+)?import(?:\s*$|\s*([<\"].*)$|\s*(:(?!:).*)$|\s+([A-Za-z_].*)$)")
DEFINE = re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)")
# A line for which a file without an ending is read as code: it takes something in, or gives a header another name.
TAKES = re.compile(r"^\s*#\s*(?:(?:include|include_next|import|embed)\s*(?:[<\"]|\w+\s*$)|define\s+\w+\s+[<\"])")
EMBED = re.compile(r"^\s*#\s*embed\s*(?:<([^>]+)>|\"([^\"]+)\")")
MODULE = re.compile(r"^\s*(?:export\s+)?module\s+([\w.]+)\s*(:\s*[\w.]+)?")


def _names(home):
    """(the folder, the names in small letters of the files in it) for each include folder of the toolchain."""
    def closed(error):
        raise SystemExit(f"source_check: {error.filename} cannot be read: {error.strerror}. Run tools/bootstrap.py")
    for folder in (home / "x86_64-w64-mingw32/include", home / "include", home / "generic-w64-mingw32/include"):  # one toolchain has the first two, one the others
        for top, _, files in os.walk(folder, onerror=closed) if folder.exists() else ():
            for name in files:
                yield Path(top, name).relative_to(folder).as_posix().lower()
    for folder in sorted(home.glob("lib/clang/*/include")):
        for top, _, files in os.walk(folder, onerror=closed):
            for name in files:
                yield "c++/v1/" + Path(top, name).relative_to(folder).as_posix().lower()


def windows_headers(home=None):
    """The names of Windows' headers in the pinned toolchain, in small letters."""
    home = home or bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw"))
    names = {name for name in _names(home) if not name.startswith("c++/") and name.removesuffix(".h") not in PORTABLE}
    if "windows.h" not in names:
        raise SystemExit(f"source_check: no Windows headers in {home}: run tools/bootstrap.py")
    return names


def other_headers(home=None):
    """The names of all other headers that the pinned toolchain has: those of C, C++ and the compiler itself."""
    home = home or bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw"))
    return {f"{name}.h" for name in PORTABLE} | {name.split("/", 2)[2] for name in _names(home) if re.match(r"c\+\+/v\d+/", name)}


def included(line):
    """(the sign it opens with, the name) of an include or a header import, ("", text) of one that only the compiler can work out,
    ("m", name) of a module, or None."""
    found = check_parts.INCLUDE_DIRECTIVE_RE.match(line)
    if found:
        said = found[1].strip()
    else:
        found = IMPORT.match(line)
        if not found:
            return None
        said = (found[1] or found[2] or found[3] or "").strip()
        if module := re.match(r":?\s*[\w.:]+(?=\s*(?:;|\[\[))", said):
            return "m", module[0].replace(" ", "")
        said = said or "import"
    end = said.find({"<": ">", '"': '"'}.get(said[:1], "\0"), 1)
    return (said[0], said[1:end].strip().replace("\\", "/")) if end > 0 else ("", said)


def files_of(folder, faults):
    """Every file in a folder, whatever the folders in it are called. What cannot be listed, or is a link, is a fault, for nobody looked into it."""
    def closed(error):
        faults.append(f"{Path(error.filename or folder).as_posix()}:1: cannot be read: {error.strerror}")
    for top, folders, names in os.walk(folder, onerror=closed):
        folders.sort()
        for path in [Path(top, n) for n in [*folders, *sorted(names)]]:
            if path.is_symlink() or path.is_junction():
                if path.name in folders or path.suffix.lower() in CODE:
                    faults.append(f"{path.as_posix()}:1: is a link, which is not followed: name what it leads to")
            elif path.name not in folders:
                yield path


def bare_header(path):
    """Whether a file without an ending takes a header in, or names one in a macro, as the lines of it read. The headers of
    C++ have none, and the library of the toolchain takes some in that no file here names. What is no text is a header only
    when it has such a line all the same, and is a fault then."""
    if path.suffix:
        return False
    try:
        return any(TAKES.match(line) for _, line in _lines(path))
    except ValueError:
        return path.is_file() and path.stat().st_size <= LONGEST and re.search(rb"(?:#|%:)[ \t]*(?:include|import|embed)\w*[ \t]*[<\"]", path.read_bytes()) is not None


def understood(entry, out):
    """(the files that a command compiles or takes in before, the macros that it defines, the names of those that it takes in), as the
    compiler itself reads its options."""
    command = entry["command"].rpartition(" -- ")[2]  # what stands before is tools/link_check.py
    toolchain = bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")).resolve()
    if not Path(out, next(filter(None, re.match(r'\s*(?:"([^"]*)"|(\S*))', command).groups()), "")).resolve().is_relative_to(toolchain):
        raise SystemExit(f"error: {entry['output']} is not compiled by the pinned compiler, so what its command means is not known: {command[:200]}")
    asked = subprocess.run(f"{command} -###" if os.name == "nt" else [*shlex.split(command), "-###"], cwd=out, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    code, macros, forced = {Path(entry["file"]).name}, set(), set()
    steps = [[re.sub(r"\\(.)", r"\1", word) for word in re.findall(r'"((?:[^"\\]|\\.)*)"', line)] for line in asked.stderr.splitlines() if re.search(r'^ .*"-cc1(as)?"', line)]
    if asked.returncode or not steps:
        raise SystemExit(f"error: what the compiler makes of its options is not known for {entry['output']}: {asked.stderr.strip()[-300:]}")
    for words in steps:
        for word, following in zip(words, [*words[1:], ""]):  # what -Xclang hands on may stand in one word with its option
            if found := re.match(r"--?(?:include-pch|include(?!-)|imacros)=?(.*)", word, re.S):
                forced.add((entry["file"], (found[1] or following).replace("\\", "/")))
                code.add(Path((found[1] or following).replace("\\", "/")).name)
            elif found := re.match(r"(?:-D|--define-macro=?)(.*)", word, re.S):
                macros |= set(re.findall(r"^\s*([A-Za-z_]\w*)", found[1] or following))
    return code, macros, forced


def compiled(out, targets):
    """(the files to check, the rest, what the commands say) of all that the compiler read for these targets of a build folder. The rest is the
    toolchain with the pinned source of its C++ library, which tools/link_check.py holds, and the folders that the build of
    this SDK checks itself."""
    part = {p["name"]: p for p in bootstrap.components()}
    ninja = str(bootstrap.home(part["ninja"]) / part["ninja"]["probe"])

    def ask(*arguments):
        return subprocess.run([ninja, "-C", str(out), "-t", *arguments], check=True, capture_output=True, text=True, encoding="utf-8", timeout=300).stdout
    objects = {name for name in ask("inputs", "-0", "-E", *targets).split("\0") if name.lower().endswith((".obj", ".o"))}
    ours = [path.resolve() for path in (*(ROOT / name for name in OWN), *(bootstrap.home(p) for p in [part["llvm-mingw"], *bootstrap.sources()]))]
    # A command compiles a file, or takes one in before it, whatever the name of the file ends in, and it defines macros.
    # A command that is too long stands in a file of its own, which only this tool of ninja writes out.
    commands = [entry for entry in json.loads(ask("compdb-targets", "-x", *targets))
                if entry["output"] in objects and not any(Path(out, entry["file"]).resolve().is_relative_to(own) for own in ours)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers.count()) as pool:
        said = list(pool.map(lambda entry: understood(entry, out), commands))
    code, macros, forced = (set().union(*(one[i] for one in said)) for i in (0, 1, 2))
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
    return theirs, sorted(files - set(theirs)), {"code": code, "macros": macros, "forced": forced}


def _lines(path):
    """The lines of a file as the compiler joins them. Raises (line, reason) for what cannot be read."""
    try:
        if not path.is_file():
            raise OSError("is no file")
        if path.stat().st_size > LONGEST:
            raise OSError(f"is longer than {LONGEST >> 20} MB")
        data = path.read_bytes()
        wrong, why = data.find(b"\0"), "has a zero byte, which no code has"
        try:
            (data if wrong < 0 else data[:wrong]).decode("utf-8")
        except UnicodeDecodeError as error:
            wrong, why = error.start, f"is not UTF-8: {error.reason}"
        if wrong >= 0:  # the first byte that is wrong, on its line as the compiler counts: a carriage return alone ends one too
            raise ValueError(len(re.findall(rb"\r\n?|\n", data[:wrong])) + 1, why)
        # "%:" is another way to write "#" at the start of a directive.
        # Whether trigraphs count depends on an option (-trigraphs, -std=), so the text is read both with them and without. A
        # file of C++ is read as C++ each time, because C does not know a raw string and would take what stands in it for code.
        text = check_parts.read_c_source(path, path.as_posix())
        with_them = re.sub(r"\?\?([=/'()!<>-])", lambda found: check_parts._C11_TRIGRAPHS[found[1]], text)
        cxx = path.suffix.lower() in CODE - {".c", ".h", ".inc", ".inl"}
        both = {line: None for lines, modern in ((with_them, cxx), (text, True)) for line in check_parts.preprocess_c_logical_lines(lines, is_cxx=modern)}
        return [(number, re.sub(r"^(\s*)%:", r"\1#", line)) for number, line in sorted(both, key=lambda line: line[0])]
    except (check_parts.PartsError, OSError) as error:
        raise ValueError(1, str(error)) from error


def check(folders, layer=(), read=None, absent=(), headers=None, said=None):
    """(faults, number of files read). A folder may be one file. `read` is what the compiler read beside these files: it
    knows then what every name led to, and one that led nowhere was in a condition that does not hold. Without it such a
    name is a fault. The compiler reads data too: a file without the ending of code is data when an #embed names it and no
    #include and no command does; `said` is what compiled() found in the commands."""
    said = said or {"code": (), "macros": ()}
    headers, others = headers or windows_headers(), other_headers()
    layer = {Path(path).resolve() for path in layer}
    windows = {f"/include/{Path(path).as_posix().lower().rpartition('/include/')[2]}" for path in read or ()}
    toolchain = bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")).resolve()
    seen, given, faults, imports, modules = set(), set(), [], [], {"std", "std.compat"}
    for file, name in sorted(said.get("forced", ())):  # no line of any file names these
        short = os.path.normpath(name).replace("\\", "/").lower()
        short = short.rpartition("/include/")[2] if "/include/" in short and not (Path(name).exists() and not Path(name).resolve().is_relative_to(toolchain)) else short
        if short in headers and f"/include/{short}" in windows:
            faults.append(f"{Path(file).as_posix()}:1: its command takes in <{name}>, a header of Windows, and only the Windows layer of the SDK may name one")
    waiting, known, macros, maybe, embedded = deque(), {}, set(said["macros"]), [], set()

    def learn(path):
        known.setdefault(path.name.lower(), []).append(path)
    for folder in map(Path, folders):
        before = len(faults)
        if folder.is_symlink() or folder.is_junction():
            faults.append(f"{folder.as_posix()}:1: is a link, which is not followed: name what it leads to")
            continue
        files = [folder] if folder.is_file() else list(files_of(folder, faults))
        code = files if folder.is_file() else [path for path in files if path.suffix.lower() in CODE or bare_header(path)]
        if not code and len(faults) == before:
            faults.append(f"{folder.as_posix()}:1: has no C or C++ file")
        if read is not None and folder.is_file() and folder.suffix.lower() not in CODE and folder.name not in said["code"]:
            maybe.append(folder)
        else:
            waiting += code
        given |= {path.resolve() for path in files}
        for path in files:
            learn(path)
    for path in read if read is not None else [path for name in OWN for path in files_of(ROOT / name, faults)]:
        learn(Path(path))
    while waiting or maybe:
        if not waiting:  # all code is read, so what is left is data or was taken in by an option of the compiler
            waiting += [path for path in maybe if path.resolve() not in embedded]
            maybe = []
            continue
        path = waiting.popleft()
        here = path.resolve()
        if here in seen:
            continue
        seen.add(here)
        try:
            lines = _lines(path)
        except ValueError as error:
            faults.append(f"{path.as_posix()}:{error.args[0]}: cannot be read: {error.args[1]}")
            continue
        for number, line in lines:
            if macro := DEFINE.match(line):
                macros.add(macro[1])
            if data := EMBED.match(line):
                end = "/" + re.sub(r"^(\.\./)+", "", os.path.normpath(data[1] or data[2]).replace("\\", "/")).lstrip("/")
                beside = (path.parent / (data[1] or data[2])).resolve()
                embedded |= {beside} if beside.is_file() else {other.resolve() for other in maybe if other.resolve().as_posix().endswith(end)}
            if module := MODULE.match(line):
                modules |= {module[1], (module[2] or "").replace(" ", ""), module[1] + (module[2] or "").replace(" ", "")}
            sign, name = included(line) or (None, None)
            if sign is None:
                continue
            where = f"{path.as_posix()}:{number}"
            asked = os.path.normpath(name).replace("\\", "/")
            if sign == "m":
                imports.append((where, name))
                continue
            if not sign:
                faults.append(f"{where}: {name!r} is worked out by the compiler: write the name of the header")
                continue
            whole = bool(re.match(r"/|[A-Za-z]:", asked))
            if sign == '"' and not whole and (path.parent / name).is_file():
                ours = [other for other in known.get(Path(asked).name.lower(), ()) if other.resolve() == (path.parent / name).resolve()]
                if not ours:
                    faults.append(f"{where}: {name!r} leads out of the folders that were named: name its folder too")
                    continue
            elif asked.lower() in headers and (read is None or f"/include/{asked.lower()}" in windows):
                if here not in layer:  # a file of the same name somewhere else proves nothing: the compiler may never look there
                    faults.append(f"{where}: <{name}> is a header of Windows, and only the Windows layer of the SDK may name one" + (
                        ". A file of your own of that name has to lie beside this one, or have another name" if sign == '"' else ""))
                continue
            else:
                end = "/" + re.sub(r"^(\.\./)+", "", asked).lower().lstrip("/")
                ours = [other for other in known.get(Path(asked).name.lower(), ())
                        if (other.resolve().as_posix().lower() == asked.lower() if whole else ("/" + other.as_posix().lower()).endswith(end))]
            if not ours:
                if whole:
                    faults.append(f"{where}: {name!r} is the whole path of a file, which another computer does not have")
                elif asked.lower() not in others and read is None and asked not in absent:
                    faults.append(f"{where}: {name!r} is not in the folders that were named: name its folder too, or say --absent {name}")
                continue
            if here not in layer and any(other.is_relative_to(toolchain) and other.as_posix().lower().rpartition("/include/")[2] in headers for other in ours):
                faults.append(f"{where}: {name!r} is a header of Windows, and only the Windows layer of the SDK may name one")
            elif here not in layer and any(other.resolve() in layer for other in ours):
                faults.append(f"{where}: {name!r} belongs to the Windows layer of the SDK, and only that layer may take it in")
            waiting += [other for other in ours if other.resolve() in given - seen]
    faults += [f"{where}: {name!r} is no module of these files: a macro may stand for a header here" for where, name in imports if name not in modules or macros & set(re.findall(r"\w+", name))]
    return faults, len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="*", type=Path, help="the program's code and the folders of what it takes from others")
    parser.add_argument("--absent", action="append", default=[], metavar="HEADER", help="a header of another system, which is not taken")
    args = parser.parse_args()
    folders = args.folders or [ROOT / name for name in OWN]
    gone = [str(folder) for folder in folders if not folder.exists()]
    if gone:
        print(f"source_check: there is no {', '.join(gone)}", file=sys.stderr)
        return 2
    layer = [ROOT / path for path in json.loads((ROOT / "parts.json").read_text(encoding="utf-8"))["windows_layer"]]
    faults, count = check(folders, layer, absent=args.absent or ([] if args.folders else ELSEWHERE))
    for fault in faults:
        print(fault)
    if any(fault.endswith(": has no C or C++ file") for fault in faults):
        return 2
    print(f"source_check: {count} files, {len(faults) or 'no'} fault{'s' if len(faults) != 1 else ''}")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
