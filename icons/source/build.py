"""Build Impossible Symbols Phase A: SVG sources, contact sheets, the manifest and checks."""
import io, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from dsl import render, LIGHT, DARK, ink_box
import glyphs

OUT, SEGOE = sys.argv[1], sys.argv[2]
names = {n: int(cp, 16) for cp, n in re.findall(r'\|\s*([0-9a-fA-F]{4,5})\s*\|\s*:::no-loc text="([^"]+)"', open(SEGOE).read())}
G = glyphs.G
STYLES = ("regular", "filled", "accent")
problems, manifest = [], []
for name, spec in G.items():
    prims = spec["prims"]
    if name not in names:
        problems.append(f"{name}: not a Segoe Fluent Icons name")
    box = ink_box(prims)
    if box:
        span = max(box[2] - box[0], box[3] - box[1])
        if span < 12.5 and not name.endswith(("Small", "Med", "Solid8")) and name not in ("RadioBullet", "CheckboxIndeterminate", "DashKey", "Remove", "ChromeMinimize", "Important", "ChromeClose", "ChromeMaximize", "ChromeRestore", "Clear", "Stop"):
            problems.append(f"{name}: ink spans {span:.1f} units, under the 1..15 fill rule")
    has_acc = any(p.acc for p in prims)
    has_fill = any(p.fill or p.solid for p in prims)
    for n in (16, 20):
        for st in STYLES:
            if st == "accent" and not has_acc:
                continue
            d = os.path.join(OUT, st)
            os.makedirs(d, exist_ok=True)
            fn = f"{name}.svg" if n == 16 else f"{name}.20.svg"
            open(os.path.join(d, fn), "w").write(render(prims, n, st, ident=re.sub(r"\W", "", name)) + "\n")
    manifest.append({"name": name, "codepoint": f"U+{names.get(name, 0):04X}", "surface": spec["surface"],
                     "styles": [s for s in STYLES if s != "accent" or has_acc]})
json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)

# contact sheets: each glyph magnified, then 16 and 20 px on both grounds, per style
import resvg_py
from PIL import Image, ImageDraw
def png(svg, size):
    svg = re.sub(r'width="\d+" height="\d+">', f'width="{size}" height="{size}">', svg, count=1)
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg)))).convert("RGBA")
for st in STYLES:
    items = [(n, s) for n, s in G.items() if st != "accent" or any(p.acc for p in s["prims"])]
    cols, cell = 8, 150
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * cell), "#E9E9E9")
    dr = ImageDraw.Draw(sheet)
    for i, (name, spec) in enumerate(items):
        x, y = (i % cols) * cell, (i // cols) * cell
        big = png(render(spec["prims"], 16, st, LIGHT, "b"), 80)
        bg = Image.new("RGBA", (80, 80), "#FFFFFF"); bg.alpha_composite(big)
        sheet.paste(bg.convert("RGB"), (x + 35, y + 4))
        for j, (pal, n) in enumerate(((LIGHT, 16), (LIGHT, 20), (DARK, 16), (DARK, 20))):
            tile = Image.new("RGBA", (28, 28), pal["bg"])
            tile.alpha_composite(png(render(spec["prims"], n, st, pal, f"t{j}"), n), ((28 - n) // 2, (28 - n) // 2))
            sheet.paste(tile.convert("RGB"), (x + 15 + j * 30, y + 88))
        dr.text((x + 6, y + 120), name[:22], fill="#1B1B1B")
    sheet.save(os.path.join(OUT, f"sheet-{st}.png"))
print(len(G), "glyphs;", len(problems), "problems")
for p in problems:
    print(" -", p)
