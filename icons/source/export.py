"""export.py [out]: write the SVG files and the manifest of every glyph into icons/ (or out).

Names and code points come from segoe-codepoints.csv. Everything is drawn and checked before the first file changes."""
import functools
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import segoe
from glyphs2 import GLYPHS
from publish import PublishError, publish
from render import svg

STYLES = ("regular", "filled", "accent")

# Glyphs without a "Mirrored" partner whose reading-order direction flips in RTL layouts (navigation arrows, chevrons,
# carets, undo/redo, share/open-in-new/sign-out, reply and forward, lists, text alignment, and every symbol whose main
# drawing is the speaker). A glyph with a partner in the list flips too (mirrors() below). Clocks, media transport,
# checkmarks, letters, and symmetric symbols never mirror.
MIRRORED_OF = {"MiniExpand2Mirrored": "MiniExpand", "MiniContract2Mirrored": "ReturnToWindow", "ChecklistMirrored": "CheckList"}   # other spellings in the list
MIRROR_GLYPHS = frozenset({
    "AlignLeft",
    "AlignRight",
    "ArrowLeft8",
    "ArrowRight8",
    "BackSolidBold",
    "CalendarReply",
    "CaretLeft8",
    "CaretLeftSolid8",
    "CaretRight8",
    "CaretRightSolid8",
    "CaretSolidLeft",
    "CaretSolidRight",
    "ChevronLeft",
    "ChevronLeft20",
    "ChevronLeft32",
    "ChevronLeftMed",
    "ChevronLeftSmall",
    "ChevronRight",
    "ChevronRight20",
    "ChevronRight32",
    "ChevronRightMed",
    "ChevronRightSmall",
    "FavoriteList",
    "FolderList",
    "ForwardCall",
    "ForwardSm",
    "ForwardSolidBold",
    "GoToMessage",
    "GoToStart",
    "GroupList",
    "ImageExport",
    "MixVolumes",
    "MoveToFolder",
    "Mute",
    "OpenFile",
    "OpenInNewWindow",
    "OpenLocal",
    "PageLeft",
    "PageList",
    "PageRight",
    "PreviewLink",
    "ReadingList",
    "Redo",
    "ReturnToCall",
    "Share",
    "SidePanelOpen",
    "SignOut",
    "SpeakerShare",
    "TextBulletListSquare",
    "TextBulletListSquareSparkle",
    "Undo",
    "Volume",
    "Volume0",
    "Volume1",
    "Volume2",
    "Volume3",
    "VolumeDisabled",
})


@functools.cache
def _bases():
    names = segoe.load()
    return frozenset(MIRRORED_OF.get(n, n.removesuffix("Mirrored")) for n in names if n.endswith("Mirrored"))


def mirrors(name):
    """Whether a glyph flips in a right-to-left layout. A Mirrored name is drawn flipped already, so it does not."""
    return not name.endswith("Mirrored") and (name in MIRROR_GLYPHS or name in _bases())


def svg_files(name, g):
    """{relative path: text} of one glyph: every style it has, at both grids."""
    return {f"{st}/{name}{'' if n == 16 else '.20'}.svg": svg(g["fn"](n), n, st, ident=re.sub(r"\W", "", name)) + "\n"
            for st in g["styles"] for n in (16, 20)}


def drawing_digest(name, g):
    """Identifies the exact drawing a review judged."""
    h = hashlib.sha256()
    for path, text in svg_files(name, g).items():
        h.update(f"{path}\n{text}".encode())
    return h.hexdigest()[:16]


def build(glyphs, aliases):
    """{relative path: text} of everything this tool owns under icons/."""
    names = segoe.load()
    manifest = [{"name": name, "codepoint": names.get(name, ["U+?"])[0], "meaning": g["meaning"],
                 "styles": list(g["styles"]), "mirror": mirrors(name)} for name, g in glyphs.items()]
    wrong = segoe.disagreements(manifest, aliases, names)
    if wrong:
        raise segoe.ListError("; ".join(wrong))
    files = {}
    for name, g in glyphs.items():
        files.update(svg_files(name, g))
    files["manifest.json"] = json.dumps(manifest, indent=1) + "\n"
    return files


def strays(out, files):
    """SVG files in the three style folders that no glyph has."""
    return [p for st in STYLES for p in sorted((Path(out) / st).glob("*.svg"))
            if re.fullmatch(r"[A-Za-z]\w*(\.20)?\.svg", p.name) and f"{st}/{p.name}" not in files]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1 or any(x.startswith("-") for x in argv):
        print("usage: export.py [output folder]", file=sys.stderr)
        return 2
    out = Path(argv[0]) if argv else HERE.parent
    try:
        files = build(GLYPHS, segoe.load_aliases(HERE.parent / "legacy-aliases.json"))
        changed = publish({out / rel: text for rel, text in files.items()}, remove=strays(out, files))
    except (segoe.ListError, PublishError) as e:
        print(f"export: {e}", file=sys.stderr)
        return 1
    print(f"{len(GLYPHS)} glyphs; {len(files) - 1} SVGs; {len(changed)} files changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
