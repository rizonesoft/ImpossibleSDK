"""Land one batch of new symbols: everything that is made from the drawings, the counts in the two documents, then the checks.

    python3 icons/source/land.py

A batch is one commit of at most 100 new symbols, counted against the last commit, so that whoever takes the set over can
look at what is new. More than that is refused before a file is written: hold drawings back and land them next.

A landing that stops says which steps have written. Nothing of it is committed, and the next landing makes every output
again, so it is repaired by running it once more."""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
from publish import PublishError, publish  # noqa: E402

MOST = 100
WRITERS = ("icons/source/export.py", "icons/source/sheets.py", "tools/winui/icons.py", "write_counts", "tools/site/build.py --sync")


class LandError(RuntimeError):
    pass


def new_names(landed, drawn):
    """The drawn names that no commit has yet, sorted."""
    new = sorted(set(drawn) - set(landed))
    if not new:
        raise LandError("no new symbol is drawn")
    if len(new) > MOST:
        raise LandError(f"{len(new)} new symbols, and a batch holds at most {MOST}: hold {len(new) - MOST} back, such as {', '.join(new[MOST:MOST + 3])}")
    return new


def counted(text, pattern, new):
    """text with the one match of pattern replaced."""
    out, found = re.subn(pattern, new, text)
    if found != 1:
        raise LandError(f"expected one {pattern!r} in the document, found {found}")
    return out


def run(*command):
    done = subprocess.run([sys.executable, *command], cwd=ROOT, capture_output=True, text=True)
    lines = (done.stdout + done.stderr).strip().splitlines()
    print(f"{' '.join(command)}: {lines[-1] if lines else 'done'}", flush=True)
    if done.returncode:
        raise LandError("\n".join(lines[-20:]))


def data_kb():
    """The size of the compiled second part."""
    import tempfile
    import bootstrap
    tools = bootstrap.home(next(p for p in bootstrap.components() if p["name"] == "llvm-mingw")) / "bin"
    end = ".exe" if sys.platform == "win32" else ""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "more.o"
        subprocess.run([tools / f"x86_64-w64-mingw32-clang{end}", "-std=c23", "-O2", "-Iinclude", "-Iui", "-c", "ui/icon_more_data.c", "-o", out], cwd=ROOT, check=True)
        said = subprocess.run([tools / f"llvm-size{end}", out], capture_output=True, text=True, check=True).stdout
    return round(int(said.splitlines()[1].split()[3]) / 1024)


def write_counts(root, symbols, files, kb):
    """The numbers of the set in the two documents. Both are made before either is replaced, and each is replaced whole, so
    a landing that stops in between leaves documents that the next one can finish."""
    texts = {}
    for path, pattern, text in (
            ("icons/README.md", r"[\d,]+ symbols, [\d,]+ SVGs, in the same", f"{symbols:,} symbols, {files:,} SVGs, in the same"),
            ("docs/guide/drawing.md", r"A second part of the set, [\d,]+ symbols", f"A second part of the set, {symbols:,} symbols"),
            ("icons/README.md", r"by about \d+ KB", f"by about {kb} KB"),
            ("docs/guide/drawing.md", r"by about \d+ KB", f"by about {kb} KB")):
        texts[path] = counted(texts.get(path) or (root / path).read_text(encoding="utf-8"), pattern, text)
    publish({root / path: text for path, text in texts.items()})


def stopped(why, written, begun=()):
    """What a landing that ends early says: the reason, what is new in the tree, what is not or in part, and what to do."""
    if not begun and not written:
        return f"land: {why}\nnothing was written"
    left = [step for step in WRITERS if step not in written]
    return (f"land: {why}" + (f"\nwritten: {', '.join(written)}" if written else "") + (f"\nnot written, or in part: {', '.join(left)}" if left else "")
            + "\nnot committed: repair the reason and run the landing again, which makes all of them anew")


def main(written=None, begun=None):
    import json
    written, begun = [] if written is None else written, [] if begun is None else begun

    def write(*command):
        begun.append(" ".join(command))                         # before it runs: a writer that fails may have replaced some files
        run(*command)
        written.append(" ".join(command))
    from glyphs2 import GLYPHS
    from more import MORE
    index = subprocess.run(["git", "show", "HEAD:icons/index.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    new = new_names((s["name"] for s in json.loads(index)), [*GLYPHS, *MORE])
    print(f"{len(new)} new symbols", flush=True)
    write("icons/source/export.py")
    write("icons/source/sheets.py")
    write("tools/winui/icons.py")
    files = sum(1 for _ in (ROOT / "icons" / "more").rglob("*.svg"))
    write_counts(ROOT, len(MORE), files, data_kb())
    written.append("write_counts")
    run("tools/check_icons.py")
    run("tools/winui/icons.py", "--check")
    write("tools/site/build.py", "--sync")
    run("tools/site/build.py", "--check", "--no-run", "--no-examples")
    run("-m", "unittest", "tests.test_icons")
    print("landed: look at the sheets, then commit it as one")


if __name__ == "__main__":
    done, started = [], []
    try:
        main(done, started)
    except (LandError, PublishError, OSError, subprocess.SubprocessError) as e:
        raise SystemExit(stopped(e, done, started)) from None
