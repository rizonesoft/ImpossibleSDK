# Impossible Symbols, Phase A (2026-12-09)

This is the operator-requested Phase A of the Impossible Symbols icon set: 203 glyphs. It covers every glyph the WinUI control templates name at the SDK's pinned commit (all 71 codepoints: 58 by Segoe name, plus 13 legacy codepoints in `legacy-aliases.json`), and the OS shell's surfaces: window chrome, actions, status, Settings navigation and quick settings, File Explorer, media and text editing.

## What is here

- `regular/`, `filled/`, `accent/`: one SVG per glyph and style. `Name.svg` is the 16 px drawing; `Name.20.svg` is the separate 20 px drawing, generated on its own grid so every straight edge lands on a whole pixel. Accent exists only for glyphs that have an accent part.
- In Accent SVGs, accent paths carry `data-layer="accent"`, which maps to COLR palette entry 1.
- `manifest.json`: each glyph's Segoe name, its codepoint (the one Windows programs already ask for), the surface it serves and the styles it has.
- `legacy-aliases.json`: old Segoe UI Symbol codepoints the templates still use, mapped to the glyph each one draws.
- `sheet-regular.png`, `sheet-filled.png`, `sheet-accent.png`: every glyph magnified, then at 16 and 20 px on the light (`#F3F3F3`) and dark (`#202020`) grounds.
- `source/`: the drawing library (`dsl.py`), the definitions (`glyphs.py`) and the build (`build.py`). That's the production method for Phases B and C. Add a definition, run the build, and you get all styles, both sizes, the sheets and the checks.
  - Build: `python source/build.py <out> <segoe-fluent-icons-font.md>`.
  - It needs `resvg-py` and `pillow` for the sheets.

## Rules the build enforces

- Every name must be a Segoe Fluent Icons name, so the codepoint is right.
- Ink must fill the box: the longer side spans 1 to 15. The deliberately small glyphs are exempt, by name: the Small, Med and Solid8 families, the window caption buttons, Clear and Stop.
- The 1-unit stroke is centred on the half unit, at both sizes.
- No light: no gradients, shadows or opacity steps.

## Still owed (SDK)

- Convert strokes, masks and knockouts to filled outlines (a boolean union per layer), because the font needs outlines.
- Build the font: the family is `Impossible Symbols`. Regular and Filled are plain outline glyphs; Accent is COLR v0 (base layer plus accent layer).
- Wire `manifest.json` codepoints, plus the legacy aliases, into `tools/winui/templates.py` `ICON_GLYPHS`.
- Phase B (all 1,533 Segoe codepoints) and Phase C (Fluent breadth) extend `glyphs.py`.
