"""Builds a program of tests/fixtures with the kit's portable code, for the tests that run it on any system."""
import json
import os
import pathlib
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent


def built(name, folder, *options):
    """The program of tests/fixtures/<name>.c with the kit's portable code, compiled four files at a time with these options as well."""
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise AssertionError("C compiler required to build a program of tests/fixtures")
    folder, parts = pathlib.Path(folder), ROOT / "parts" / "unicode"
    # Arithmetic that C leaves open ends the program, where the compiler can see to that without a library.
    watch = ["-fsanitize=undefined", "-fsanitize-trap=undefined"]
    if subprocess.run([cc, *watch, "-x", "c", "-c", os.devnull, "-o", os.devnull], capture_output=True).returncode:
        watch = []
    watch += options
    sources = [ROOT / "ui" / kit for kit in json.loads((ROOT / "ui" / "sources.json").read_text(encoding="utf-8"))["portable"]]
    sources += [parts / "unicode.c", parts / "unicode_data.c", ROOT / "tests" / "fixtures" / f"{name}.c"]
    if name == "scroll_view":
        sources.append(ROOT / "samples" / "gallery" / "scroll_view.c")  # the page that the live comparison paints

    def run(*command):
        done = subprocess.run([cc, *watch, *command], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    objects = [folder / "_".join(source.relative_to(ROOT).with_suffix(".o").parts) for source in sources]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda source, made: run("-I", ROOT, "-I", ROOT / "ui", "-I", parts, "-c", source, "-o", made), sources, objects))
    exe = folder / (name + (".exe" if os.name == "nt" else ""))
    run(*objects, "-o", exe)
    return exe
