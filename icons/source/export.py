"""export.py <out> <segoe-doc.md>: write the SVG sources, manifest and aliases for every glyph."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glyphs2 import GLYPHS
from render import svg
out, segoe = sys.argv[1], sys.argv[2]
cps = {n: cp for cp, n in re.findall(r'\|\s*([0-9a-fA-F]{4,5})\s*\|\s*:::no-loc text="([^"]+)"', open(segoe).read())}
manifest = []
for name, g in GLYPHS.items():
    for st in g["styles"]:
        os.makedirs(os.path.join(out, st), exist_ok=True)
        for n in (16, 20):
            fn = f"{name}.svg" if n == 16 else f"{name}.20.svg"
            open(os.path.join(out, st, fn), "w").write(svg(g["fn"](n), n, st, ident=re.sub(r"\W", "", name)) + "\n")
    manifest.append({"name": name, "codepoint": f"U+{cps[name].upper()}", "meaning": g["meaning"], "styles": list(g["styles"])})
json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=1)
print(len(manifest), "glyphs;", sum(len(m["styles"]) * 2 for m in manifest), "SVGs")
