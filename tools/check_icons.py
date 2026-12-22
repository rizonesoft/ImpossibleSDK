"""CI gate for Impossible Symbols under icons/.

1. Every symbol has the name and code point segoe-codepoints.csv gives it, the aliases are the documented ones, and
   Claude Opus drew it (icons/review/artists.json).
2. Every symbol has a PASS in icons/review/astra-verdicts.json for its present drawing, or a row in the table of final
   calls in icons/README.md for its present drawing and the FIX it answers.
3. The published SVG files, manifest, sheets and counts are those of the drawings in icons/source/glyphs2.py.
4. Unless --verdicts-only is passed, every drawing passes the pixel gates (icons/source/checks.py) at 16 and 20 px.
--complete also requires every name in the list.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "icons"
sys.path.insert(0, str(ICONS / "source"))

import export
import segoe
import sheets
from checks import gate, workers
from glyphs2 import GLYPHS

ARTIST = "Claude Opus"


def review_id(verdict: dict) -> str:
    """The date of a review and a digest of what it found, so a later review never passes on an answer to another one."""
    found = json.dumps(verdict.get("defects"), ensure_ascii=False)
    return f"{verdict.get('reviewed')} {hashlib.sha256(found.encode('utf-8')).hexdigest()[:8]}"


def final_calls(readme_text: str) -> dict[str, tuple[str, str]]:
    """{symbol: (drawing, the review it answers)} from the table under '### Final calls' in icons/README.md."""
    m = re.search(r"^### Final calls\n(.*?)(?=^#|\Z)", readme_text, flags=re.M | re.S)
    rows = re.findall(r"^\| `(\w+)` \| ([^|]+) \| `([0-9a-f]{16})` \| (\d{4}-\d\d-\d\d [0-9a-f]{8}) \|$", m.group(1) if m else "", flags=re.M)
    return {name: (drawing, review) for name, reason, drawing, review in rows if reason.strip()}


def check_verdicts(manifest: list[dict], verdicts: dict, calls: dict, digests: dict[str, str]) -> list[str]:
    errors = []
    for name in (e["name"] for e in manifest):
        v, now = verdicts.get(name), digests.get(name)
        if v is None:
            errors.append(f"{name}: no review in icons/review/astra-verdicts.json")
        elif v.get("drawing") != now:
            errors.append(f"{name}: the review judged drawing {v.get('drawing')}, not the present {now}")
        elif v.get("verdict") == "PASS":
            continue
        elif v.get("verdict") != "FIX":
            errors.append(f"{name}: the review gave {v.get('verdict')!r}, which is no verdict")
        elif name not in calls:
            errors.append(f"{name}: FIX, and no row under '### Final calls' in icons/README.md")
        elif calls[name] != (now, review_id(v)):
            errors.append(f"{name}: the final call answers drawing {calls[name][0]}, review {calls[name][1]}, "
                          f"not {now}, review {review_id(v)}")
    return errors


def check_names(manifest: list[dict], aliases: dict, artists: dict, complete: bool = False) -> list[str]:
    errors = segoe.disagreements(manifest, aliases, segoe.load(), complete)
    return errors + [f"{e['name']}: artist is {artists.get(e['name'])!r}, not {ARTIST!r}"
                     for e in manifest if artists.get(e["name"]) != ARTIST]


def check_published(icons_dir: Path, files: dict[str, str]) -> list[str]:
    """The files on disk against a fresh export, in both directions."""
    errors = []
    for rel, text in files.items():
        p = icons_dir / rel
        if not p.is_file():
            errors.append(f"{rel}: missing; run python3 icons/source/export.py")
        elif p.read_bytes() != text.encode("utf-8"):
            errors.append(f"{rel}: not the present drawing; run python3 icons/source/export.py")
    return errors + [f"{p.relative_to(icons_dir).as_posix()}: no such symbol or style" for p in export.strays(icons_dir, files)]


def check_catalogue(icons_dir: Path, glyphs: dict) -> list[str]:
    """The three sheets and the counts in icons/README.md."""
    from PIL import Image
    errors = []
    for st in export.STYLES:
        p = icons_dir / f"final-{st}.png"
        shown = None
        if p.is_file():
            with Image.open(p) as im:
                shown = im.info.get("drawings")
        if shown != sheets.sheet_digest(st, glyphs):
            errors.append(f"final-{st}.png: not the present symbols; run python3 icons/source/sheets.py")
    want = f"{len(glyphs):,} glyphs, {sum(len(g['styles']) * 2 for g in glyphs.values()):,} SVGs"
    if want not in (icons_dir / "README.md").read_text(encoding="utf-8"):
        errors.append(f"icons/README.md: does not say {want!r}")
    return errors


def _gate(name: str) -> list[str]:
    return [f"{name} {d}" for d in gate(name, GLYPHS)]


def check_gates(names) -> list[str]:
    with cf.ProcessPoolExecutor(max_workers=workers()) as ex:
        return [d for defects in ex.map(_gate, names, chunksize=8) for d in defects]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Impossible Symbols: names, reviews, published files and pixel gates.")
    parser.add_argument("--verdicts-only", action="store_true", help="leave out the pixel gates")
    parser.add_argument("--complete", action="store_true", help="also require every documented name")
    args = parser.parse_args(argv)

    def read(rel):
        return json.loads((ICONS / rel).read_text(encoding="utf-8"))
    try:
        manifest, aliases = read("manifest.json"), segoe.load_aliases(ICONS / "legacy-aliases.json")
        errors = check_names(manifest, aliases, read("review/artists.json"), args.complete)
        files = export.build(GLYPHS, aliases)
    except segoe.ListError as e:
        print(f"icons: FAIL: {e}", file=sys.stderr)
        return 1
    digests = {n: export.drawing_digest(n, g) for n, g in GLYPHS.items()}
    errors += check_verdicts(manifest, read("review/astra-verdicts.json"),
                             final_calls((ICONS / "README.md").read_text(encoding="utf-8")), digests)
    errors += check_published(ICONS, files) + check_catalogue(ICONS, GLYPHS)
    if not args.verdicts_only:
        errors += check_gates(list(GLYPHS))

    for err in errors:
        print(f"icons: FAIL: {err}", file=sys.stderr)
    if errors:
        return 1
    print(f"icons: {len(manifest)} glyphs ok ({'all but the pixel gates' if args.verdicts_only else 'every check'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
