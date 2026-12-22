"""export.py [out]: write the SVG files, the manifest and the index of every symbol into icons/ (or out).

The symbols of glyphs2.py have a documented name and code point (segoe-codepoints.csv) and stand in regular/, filled/,
accent/ and manifest.json, which Impossible Fonts reads. The symbols of more.py have a name only (more-symbols.csv) and
stand in more/. index.json lists both. Everything is drawn and checked before the first file changes."""
import functools
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools" / "winui")]
import fluent
import segoe
from glyphs2 import GLYPHS
from icon_names import enum_name
from more import MORE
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
    drawn = {n: g["fn"](n) for n in (16, 20)}
    return {f"{st}/{name}{'' if n == 16 else '.20'}.svg": svg(drawn[n], n, st, ident=re.sub(r"\W", "", name)) + "\n"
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


def build_more(glyphs, more):
    """{relative path: text} of the second part, and the index of both. Refuses lists and drawings that disagree."""
    names_of, new, old = fluent.load()
    documented = segoe.load()
    wrong = fluent.disagreements(names_of, new, old, documented, more)
    if wrong:
        raise fluent.NameListError("; ".join(wrong))
    files, index, lead = {}, [], fluent.leading_to(names_of)
    for part, roles in ((glyphs, old), (more, new)):
        for name in (n for n in roles if n in part) if part is more else part:
            g = part[name]
            index.append({"name": name, "role": roles[name], "meaning": g["meaning"], "styles": list(g["styles"]), "sizes": [16, 20],
                          "mirror": g["mirror"] if part is more else mirrors(name),
                          "codepoint": None if part is more else documented[name][0], "c": enum_name(name), "fluent": lead.get(name, [])})
            if part is more:
                files.update({f"more/{rel}": text for rel, text in svg_files(name, g).items()})
    files["index.json"] = json.dumps(index, indent=1) + "\n"
    return files


def strays(out, files):
    """SVG files in the style folders of either part that no symbol has."""
    return [p for st in (*STYLES, *(f"more/{st}" for st in STYLES)) for p in sorted((Path(out) / st).glob("*.svg"))
            if re.fullmatch(r"[A-Za-z]\w*(\.20)?\.svg", p.name) and f"{st}/{p.name}" not in files]


FIRST_PART = HERE / "first-part.sha256"


def first_part_digest(out):
    """SHA-256 over the names and bytes of everything Impossible Fonts reads, as it stands on disk."""
    h, out = hashlib.sha256(), Path(out)
    for p in [out / "manifest.json", out / "legacy-aliases.json", out / "review" / "artists.json",
              *(p for st in STYLES for p in sorted((out / st).glob("*.svg"), key=lambda p: p.name))]:      # by name: Windows sorts paths without regard to case
        data = p.read_bytes()
        h.update(f"{p.relative_to(out).as_posix()} {len(data)}\n".encode() + data)
    return h.hexdigest()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1 or any(x.startswith("-") for x in argv):
        print("usage: export.py [output folder]", file=sys.stderr)
        return 2
    out = Path(argv[0]) if argv else HERE.parent
    try:
        files = build(GLYPHS, segoe.load_aliases(HERE.parent / "legacy-aliases.json"))
        files.update(build_more(GLYPHS, MORE))
        changed = publish({out / rel: text for rel, text in files.items()}, remove=strays(out, files))
    except (segoe.ListError, fluent.NameListError, PublishError) as e:
        print(f"export: {e}", file=sys.stderr)
        return 1
    print(f"{len(GLYPHS)} + {len(MORE)} symbols; {sum(rel.endswith('.svg') for rel in files)} SVGs; {len(changed)} files changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
