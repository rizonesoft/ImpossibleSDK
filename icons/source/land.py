"""Land one batch of new symbols: everything that is made from the drawings, the counts in the two documents, then the checks.

    python3 icons/source/land.py

A batch is one commit of at most 100 new symbols, counted against the last commit, so that whoever takes the set over can
look at what is new. More than that is refused before a file is written: hold drawings back and land them next."""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

MOST = 100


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


def main():
    import json
    from glyphs2 import GLYPHS
    from more import MORE
    index = subprocess.run(["git", "show", "HEAD:icons/index.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    new = new_names((s["name"] for s in json.loads(index)), [*GLYPHS, *MORE])
    print(f"{len(new)} new symbols", flush=True)
    run("icons/source/export.py")
    run("icons/source/sheets.py")
    run("tools/winui/icons.py")
    files = sum(1 for _ in (ROOT / "icons" / "more").rglob("*.svg"))
    for path, pattern, text in (
            ("icons/README.md", r"[\d,]+ symbols, [\d,]+ SVGs, in the same", f"{len(MORE):,} symbols, {files:,} SVGs, in the same"),
            ("docs/guide/drawing.md", r"A second part of the set, [\d,]+ symbols", f"A second part of the set, {len(MORE):,} symbols"),
            ("docs/guide/drawing.md", r"by about \d+ KB", f"by about {data_kb()} KB")):
        document = ROOT / path
        document.write_text(counted(document.read_text(encoding="utf-8"), pattern, text), encoding="utf-8", newline="\n")
    run("tools/check_icons.py")
    run("tools/winui/icons.py", "--check")
    run("tools/site/build.py", "--sync")
    run("tools/site/build.py", "--check", "--no-run", "--no-examples")
    run("-m", "unittest", "tests.test_icons")
    print("landed: look at the sheets, then commit it as one")


if __name__ == "__main__":
    try:
        main()
    except LandError as e:
        raise SystemExit(f"land: {e}") from None
