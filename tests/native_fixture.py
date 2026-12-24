"""Builds a program of tests/fixtures with the kit's portable code, for the tests that run it on any system."""
import hashlib
import json
import os
import pathlib
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import private_desktop


def built(name, folder, *options):
    """The program of tests/fixtures/<name>.c with the kit's portable code."""
    sources = [ROOT / "tests" / "fixtures" / f"{name}.c"]
    if name == "scroll_view":
        sources.append(ROOT / "samples" / "gallery" / "scroll_view.c")  # the page that the live comparison paints
    return linked(sources, pathlib.Path(folder) / (name + (".exe" if os.name == "nt" else "")), *options)


def linked(own, exe, *options):
    """These files with the kit's portable code, compiled two at a time with these options as well, an object of another compiler as it is.
    A folder in IMPOSSIBLE_OBJECTS keeps what was compiled: tools/check_control.py builds each control four times with one file changed."""
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise AssertionError("C compiler required to build a program of tests/fixtures")
    folder, parts = pathlib.Path(exe).parent, ROOT / "parts" / "unicode"
    # Arithmetic that C leaves open ends the program, where the compiler can see to that without a library.
    watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined"]
    if private_desktop.run([cc, *watch, "-x", "c", "-c", os.devnull, "-o", os.devnull], capture_output=True).returncode:
        watch = []
    watch += options
    sources = [ROOT / "ui" / kit for kit in json.loads((ROOT / "ui" / "sources.json").read_text(encoding="utf-8"))["portable"]]
    sources += [parts / "unicode.c", parts / "unicode_data.c", *(pathlib.Path(source) for source in own)]

    def run(*command):
        done = private_desktop.run([cc, *watch, *command], capture_output=True, text=True, timeout=300)  # and ends all that it started
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    kept = os.environ.get("IMPOSSIBLE_OBJECTS")
    common = hashlib.sha256(repr((cc, watch)).encode())
    for header in sorted([*(ROOT / "ui").rglob("*.h"), *parts.rglob("*.h"), *(ROOT / "samples" / "gallery").glob("*.h")]) if kept else ():
        common.update(header.relative_to(ROOT).as_posix().encode() + b"\0" + header.read_bytes())

    def compiled(source, made):
        copy = None
        if kept and source.is_relative_to(ROOT):
            key = common.copy()
            key.update(source.relative_to(ROOT).as_posix().encode() + b"\0" + source.read_bytes())
            copy = pathlib.Path(kept) / (key.hexdigest() + ".o")
            if copy.is_file():
                shutil.copyfile(copy, made)
                return
        run("-I", ROOT, "-I", ROOT / "ui", "-I", parts, "-c", source, "-o", made)
        if copy:
            shutil.copyfile(made, copy)

    ready = [source for source in sources if source.suffix == ".o"]
    sources = [source for source in sources if source not in ready]
    objects = [folder / "_".join((source.relative_to(ROOT) if source.is_relative_to(ROOT) else pathlib.Path(source.name)).with_suffix(".o").parts) for source in sources]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(compiled, sources, objects))
    objects += ready
    run(*objects, "-o", exe)
    return exe
