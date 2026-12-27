"""The kit compiled to objects for a test, four sources at a time.

tools/check_control.py runs the tests of a control again for each fault that it plants, and all but one source is as it was. While it
does, IMPOSSIBLE_TEST_OBJECTS names a folder that keeps the objects. Each one's name says what it was made of: the compiler and its
flags, every header of the kit, and the source.
"""
import hashlib
import json
import os
import pathlib
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor

import private_desktop


COMPILE_SECONDS = 300  # for a hang alone: a compiler that is stopped goes with all that it started
PARTS = ("calendar", "unicode")  # what the kit needs of parts/, as its row in parts.json says


def includes(root):
    return ["-I", str(root), "-I", str(root / "ui"), *(word for part in PARTS for word in ("-I", str(root / "parts" / part)))]


def parts(root):
    """The sources of the parts that the kit needs, in a fixed order. A tree that was copied without one has none of it."""
    return [str(path) for part in PARTS for path in sorted((pathlib.Path(root) / "parts" / part).glob("*.c"))]


def kit(root):
    """Every source of the kit as each platform builds it, with those of its parts."""
    root = pathlib.Path(root)
    return [*(str(root / "ui" / name) for name in json.loads((root / "ui/sources.json").read_text(encoding="utf-8"))["portable"]), *parts(root)]


def address_flags(compiler, folder, run):
    """What makes a program stop at a read of memory that it gave back, or nothing where the compiler or the machine has no address sanitizer.
    run starts a program as the tests do."""
    folder = pathlib.Path(folder)
    probe = folder / "probe.c"
    probe.write_text("int main(void) { return 0; }\n", encoding="utf-8")
    exe = folder / ("probe.exe" if os.name == "nt" else "probe")
    ours = ["-fsanitize=address", "-g"]
    made = private_desktop.run([compiler, *ours, str(probe), "-o", str(exe)], capture_output=True, timeout=COMPILE_SECONDS)
    return ours if not made.returncode and not run([str(exe)], capture_output=True, timeout=300).returncode else []


def compiled(compiler, root, sources, folder, flags=()):
    """The object of each source, in the order of the sources. A source that does not compile is an AssertionError with what was said."""
    root, folder, keep = pathlib.Path(root), pathlib.Path(folder), os.environ.get("IMPOSSIBLE_TEST_OBJECTS")
    digest = hashlib.sha256("\0".join([str(compiler), *flags]).encode())
    if keep:
        for path in sorted(p for top in ("ui", "parts", "include", "samples") for p in (root / top).rglob("*") if p.suffix in (".h", ".inc")):
            digest.update(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes())

    def one(source):
        source = pathlib.Path(source)
        inside = source.relative_to(root)
        made = folder / "_".join(inside.with_suffix(".o").parts)
        kept = None
        if keep:
            own = digest.copy()
            own.update(str(inside).encode() + b"\0" + source.read_bytes())
            kept = pathlib.Path(keep) / (own.hexdigest() + ".o")
            if kept.is_file():
                return kept
        done = private_desktop.run([compiler, *flags, *includes(root), "-c", str(source), "-o", str(made)], capture_output=True, text=True, timeout=COMPILE_SECONDS)
        if done.returncode:
            raise AssertionError(f"{inside}: {done.stdout[-1500:]}{done.stderr[-3000:]}")
        if not kept:
            return made
        part = kept.with_name(f"{kept.name}.{os.getpid()}.{threading.get_ident()}")
        shutil.copyfile(made, part)
        try:
            os.replace(part, kept)
        except OSError:  # Windows: another process links the same object at this moment
            part.unlink()
            return made
        return kept

    with ThreadPoolExecutor(4) as pool:
        return [str(path) for path in pool.map(one, sources)]
