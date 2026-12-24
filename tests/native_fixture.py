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
SHIFT, CTRL, ALT = 1, 2, 4
KEYS = {"Back": 8, "Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "PageUp": 33, "PageDown": 34, "End": 35, "Home": 36,
        "Left": 37, "Up": 38, "Right": 39, "Down": 40, "Insert": 45, "Delete": 46, "F10": 121}


def hexed(text):
    """A text as the programs of tests/fixtures read it."""
    return text.encode("utf-8", "surrogatepass").hex() if isinstance(text, str) else bytes(text).hex()


def built(name, folder, *options):
    """The program of tests/fixtures/<name>.c with the kit's portable code, compiled two files at a time with these options as well.
    A folder in IMPOSSIBLE_OBJECTS keeps what was compiled: tools/check_control.py builds a control four times with one file changed."""
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise AssertionError("C compiler required to build a program of tests/fixtures")
    folder, parts = pathlib.Path(folder), ROOT / "parts" / "unicode"
    # Arithmetic that C leaves open ends the program, where the compiler can see to that without a library.
    watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined"]
    if private_desktop.run([cc, *watch, "-x", "c", "-c", os.devnull, "-o", os.devnull], capture_output=True).returncode:
        watch = []
    watch += options
    sources = [ROOT / "ui" / kit for kit in json.loads((ROOT / "ui" / "sources.json").read_text(encoding="utf-8"))["portable"]]
    sources += [parts / "unicode.c", parts / "unicode_data.c", ROOT / "tests" / "fixtures" / f"{name}.c"]
    if name == "scroll_view":
        sources.append(ROOT / "samples" / "gallery" / "scroll_view.c")  # the page that the live comparison paints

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
        if kept:
            key = common.copy()
            key.update(source.relative_to(ROOT).as_posix().encode() + b"\0" + source.read_bytes())
            copy = pathlib.Path(kept) / (key.hexdigest() + ".o")
            if copy.is_file():
                shutil.copyfile(copy, made)
                return
        run("-I", ROOT, "-I", ROOT / "ui", "-I", parts, "-c", source, "-o", made)
        if copy:
            shutil.copyfile(made, copy)

    objects = [folder / "_".join(source.relative_to(ROOT).with_suffix(".o").parts) for source in sources]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(compiled, sources, objects))
    exe = folder / (name + (".exe" if os.name == "nt" else ""))
    run(*objects, "-o", exe)
    return exe
