"""sheets.py [out]: the three sheets of every glyph (final-regular.png, final-filled.png, final-accent.png).

Each sheet stores the digest of the drawings it shows, so tools/check_icons.py can tell an old one."""
import hashlib
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from PIL import Image, ImageDraw
from PIL.PngImagePlugin import PngInfo
from export import STYLES, drawing_digest
from glyphs2 import GLYPHS
from publish import PublishError, publish
from render import DARK, LIGHT, raster, svg

COLS, CELL = 20, 120


def names_of(style, glyphs):
    return [n for n, g in glyphs.items() if style in g["styles"]]


def sheet_digest(style, glyphs):
    return hashlib.sha256("".join(f"{n} {drawing_digest(n, glyphs[n])}\n" for n in names_of(style, glyphs)).encode()).hexdigest()


def sheet(style, glyphs):
    names = names_of(style, glyphs)
    im = Image.new("RGB", (COLS * CELL, (len(names) + COLS - 1) // COLS * CELL), "#E9E9E9")
    d = ImageDraw.Draw(im)
    for i, name in enumerate(names):
        g = glyphs[name]["fn"]
        x, y = (i % COLS) * CELL, (i // COLS) * CELL
        bg = Image.new("RGBA", (64, 64), "#FFFFFF")
        bg.alpha_composite(raster(svg(g(16), 16, style, LIGHT), 64))
        im.paste(bg.convert("RGB"), (x + 28, y + 4))
        for j, (pal, n) in enumerate(((LIGHT, 16), (LIGHT, 20), (DARK, 16), (DARK, 20))):
            t = Image.new("RGBA", (26, 26), pal["bg"])
            t.alpha_composite(raster(svg(g(n), n, style, pal), n), ((26 - n) // 2, (26 - n) // 2))
            im.paste(t.convert("RGB"), (x + 6 + j * 27, y + 72))
        d.text((x + 4, y + 101), name[:18], fill="#1B1B1B")
    info = PngInfo()
    info.add_text("drawings", sheet_digest(style, glyphs))
    out = io.BytesIO()
    im.save(out, "PNG", pnginfo=info, optimize=True)
    return out.getvalue()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1 or any(x.startswith("-") for x in argv):
        print("usage: sheets.py [output folder]", file=sys.stderr)
        return 2
    out = Path(argv[0]) if argv else HERE.parent
    try:
        publish({out / f"final-{st}.png": sheet(st, GLYPHS) for st in STYLES})
    except PublishError as e:
        print(f"sheets: {e}", file=sys.stderr)
        return 1
    print("sheets: " + ", ".join(f"{len(names_of(st, GLYPHS))} {st}" for st in STYLES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
