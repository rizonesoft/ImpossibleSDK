# Impossible Symbols, Phase A, version 3 (2026-12-15)

Version 3 (2026-12-15) fixes what the operator found in version 2: distorted arrowheads and frayed stroke ends. Every 45-degree end, axis end, curve end and right-angle apex is now pixel-finished by `core.finish`, curved arrows share one head rule (`glyphs2.ring_arrow`), and every glyph was reviewed again one at a time by Astra over five rounds.

Version 2 replaced the Phase A set the operator rejected on 2026-12-09: parts overlapped, curves were segmented, shapes were distorted by point snapping, and some glyphs were off-centre. Every glyph was redrawn one at a time for each grid. Each glyph was reviewed on its own card by GPT-6.2 Astra (read-only `codex exec` with the rendered card attached), and each failure was fixed and reviewed again.

## What is here

- `regular/`, `filled/`, `accent/`: 932 glyphs, 3,506 SVGs.
  - `Name.svg` is the 16 px drawing and `Name.20.svg` is the 20 px drawing. Each is drawn for its own grid, not scaled.
  - Accent paths carry `data-layer="accent"` (COLR palette entry 1).
  - A style is present only where the glyph has it: Accent only where one part names the action, Filled only where there is a selected state.
- `manifest.json`: each glyph's Segoe name, codepoint, meaning and styles. `legacy-aliases.json`: the 13 old Segoe UI Symbol codepoints the WinUI templates still use, and the second codepoint of a documented name that has two.
- `final-regular.png`, `final-filled.png`, `final-accent.png`: every glyph magnified, then at true 16 and 20 px on light and dark.
- `source/`: the generator.
  - `core.py`: exact geometry (true arcs, exact corner fillets, pixel-grid helpers).
  - `glyphs2.py`: one definition per glyph and grid.
  - `checks.py`: the gates. `card.py`: review cards. `review.sh`: the Astra review.
  - `approved/`: the exact SVGs the operator approved, for symbols designed with the operator. `glyph(..., approved=...)` skips `core.finish`.
  - `segoe-codepoints.csv` and `segoe.py`: the documented names and code points, which the manifest, the aliases and the compiled table must agree with.
  - `icon_run.py check|review <names|all>`, `export.py`, `sheets.py`. Each builds its output whole and replaces files last (`publish.py`), so a failed run is repaired by running it again.
  - Needs `resvg-py` and `pillow`.
- `review/`: every review round's verdicts (version 2: `round*.txt`; version 3: `2026-12-15-round1.txt` to `round5.txt`), the latest verdict per glyph (`astra-verdicts.json`), who drew each glyph (`artists.json`) and the gate run over the final set (`gates.txt`: 204 of 204 pass).

## The gates every glyph passes, at 16 and 20 px

- Curves are true arcs or Beziers, never runs of short segments.
- Horizontal and vertical stroke edges fall on whole pixels.
- 45-degree strokes run through pixel centres, so they are crisp.
- Circle extremes fall on whole pixels.
- Parts never touch unless they are joined by design. Where one part sits in front of another, the back part is cut back by a gap.
- A mark at a corner and a strike-through line are set with `cut_back` (`icons/source/cutback.py`), never with a hole drawn by hand. It ends each stroke round, on a whole pixel and 1 px clear, cuts the Filled ground to the same silhouette, leaves whole what the mark does not touch, and drops what would be a scrap.
- The ink is centred, or sits 1 px above-left of centre for glyphs built on a single centre stroke or apex. It fills the 1..15 (1..19) live area unless the glyph is deliberately small.
- Filled knockouts stop inside the outline and never break the silhouette.
- An arrowhead is two equal arms, each at 45 degrees or on an axis.

## Drawing a new symbol

The Claude run draws the symbols (operator, 2026-12-22). It decides each shape itself, under the gates above and the Astra review.

1. Say what the symbol means, where it is used and which symbols in the set it sits beside, and look at those.
2. Compare two or three real alternatives. The 16 and 20 px sizes are separate drawings, never one scaled. Judge at true size first, on light and dark, beside the neighbouring symbols.
3. Regular always. Filled only where the symbol has a selected state, Accent only where one part names the action.
4. Drawings are original. Never trace or copy Microsoft's font or another icon set.
5. Add it to `source/glyphs2.py` at both sizes and to the manifest, and record its artist in `review/artists.json`. The readers know only the path letters `M L H V A C Z`: convert other curves to `C` exactly.
6. Look at the drawing enlarged (100 px or more) as well as at true size: a handle inside a lens, a crooked arrowhead or a scrap beside a mark shows there first. Run `python3 icons/source/icon_run.py check <name>`, then `review <name>` (Astra), and fix every real fault. Never loosen a gate for the whole set.
7. A drawing in `source/approved/` is the specification: its geometry stays exactly as approved. Compare the export with it at 1x, 2x and 64x. A finding that asks for another shape is answered "kept, approved by the operator on <date>", by name, in the review record below.
8. Per batch: `python3 icons/source/export.py`, `python3 icons/source/sheets.py`, `python3 tools/winui/icons.py`, then `python3 tools/check_icons.py` and `python3 tools/winui/icons.py --check`, and update the symbol counts here and in `docs/guide/drawing.md`. Push once per batch, not per symbol. When the build is green, send `impossible/fonts` and any program that asked `helio --as impossible/apps ask <lane> 'adopt <commit>: <what is new>'`: a request wakes a stopped session, `tell` does not.

## Review record

- Version 3, five rounds of one Astra review per glyph: 85, 122, 164, 168 and then 184 of 203 passed.
- The last 19 reached the five-round review cap. impossible/main made the final call on each; they are the first rows of the table below.
- **CalculatorBackspace** passed on its first review as design B1 (Rounded, Regular only), chosen by the operator on 2026-12-16 (Heliograph request `1797448269313111-8dd579`). B1 is the first approved design B moved onto the pixel grid. The approved quadratic curves are stored as the same curves in cubic form: the exported SVG matches the approved one at 2x, and differs by at most 48 of 255 on edge pixels at 1x and 16 at 64x.
- Rules recorded as fixed decisions, so they are not reported as defects:
  - Single-stroke and single-apex glyphs (plus, arrows, chevrons, brightness, refresh) sit 1 px above-left of true centre, because a 1 px line cannot sit on the centre of an even grid.
  - A round cap on a 1 px stroke renders as a square pixel end.
  - A 0.5-unit centreline corner is Brand's 1-unit outside radius.
  - Status glyphs are filled shapes with a 2 px knocked-out symbol.
  - A curve's free end that cannot land on a pixel centre may leave one part-inked pixel.
  - A 2 px diagonal (the Bold glyphs, the status X and tick) cannot be pixel-exact on an even grid.
  - The Bold glyphs use 2 px strokes.
  - The volume family is left-aligned by design.

### Final calls

A symbol whose review ended in `FIX` is accepted only by a row here, for the drawing and the review the row names. A changed drawing needs a new review, whatever its row says. `python3 icons/source/icon_run.py review <name>` stores the drawing's digest and the date.

| Symbol | Kept because | Drawing | Review |
| ------ | ------------ | ------- | ------ |
| `Asterisk` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `f2a8fc1c406ea5eb` | 2026-12-15 |
| `Bluetooth` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `49c42c43f8616c64` | 2026-12-15 |
| `Cut` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `e977b46eb0146858` | 2026-12-15 |
| `Font` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `1d1cc7909a2a3b58` | 2026-12-15 |
| `Mail` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `3c90717012f8130b` | 2026-12-15 |
| `BackToWindow` | resvg quantises coverage: a sharp right-angle corner reads 191 of 255 though it is fully inked at 10x | `edbc41725b595078` | 2026-12-15 |
| `DeveloperTools` | resvg quantises coverage: a sharp right-angle corner reads 191 of 255 though it is fully inked at 10x | `22fa866a737c0e24` | 2026-12-15 |
| `FastForward` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `dc5b915051447342` | 2026-12-15 |
| `Rewind` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `70b749fe8ece2e43` | 2026-12-15 |
| `Shuffle` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `943f40ea52dd4511` | 2026-12-15 |
| `Unpin` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `3187285e3c8f58e2` | 2026-12-15 |
| `SaveAs` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `97eb650e53708f6c` | 2026-12-15 |
| `OpenFolderHorizontal` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `0c0b3348879553d1` | 2026-12-15 |
| `Info` | its 2 px stem has a 0.25 corner; a square stem would read as a bar, not an i | `36734df36346893b` | 2026-12-15 |
| `ActionCenter` | the bubble's tail tip is a closed outline's acute corner, which resvg never inks fully | `bd55435dfdef53a2` | 2026-12-15 |
| `Edit` | the chisel nib, and the handle that stops short of the box to stay on the grid, kept as version 2 decided | `fcbafd26b8c15d76` | 2026-12-15 |
| `Highlight` | the chisel nib, and the handle that stops short of the box to stay on the grid, kept as version 2 decided | `3cd6d59e3fdac5e6` | 2026-12-15 |
| `Repair` | the chisel nib, and the handle that stops short of the box to stay on the grid, kept as version 2 decided | `db6652e2146cec73` | 2026-12-15 |
| `BackSpaceQWERTY` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `7feb5c72f1dc816f` | 2026-12-21 |
| `BackSpaceQWERTYSm` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `c926d03a6ea7b0ba` | 2026-12-21 |
| `BackSpaceQWERTYMd` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `6ecaab90d9b62f16` | 2026-12-21 |
| `BackSpaceQWERTYLg` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `0f0150e8b0f8ee3b` | 2026-12-21 |
| `OutlineHalfStarLeft` | an exact slice of the approved `FavoriteStar`, drawn to lie over it; its size and its lines are the whole star's, so a program can lay part over part | `b43a55ccc6d2f5d1` | 2026-12-22 |
| `OutlineStarLeftHalf` | an exact slice of the approved `FavoriteStar`, drawn to lie over it; its size and its lines are the whole star's, so a program can lay part over part | `547948f5f2d611cf` | 2026-12-22 |
| `NetworkOffline` | the meridian runs to the pole and meets the rim there, as in the approved `Globe`; stopping it earlier would open the globe | `2979da0a94c574f0` | 2026-12-22 |
| `RepeatOff` | the strike-through crosses both return corners of `RepeatAll`; what stands is all that stays 1 px clear of the line, and without it the arrows would read as a swap | `8f42f3dfc685ec0a` | 2026-12-22 |
| `FolderSearch` | the ground is cut in a circle round the lens, and a circle leaves a part-inked pixel on a straight edge; the handle ends on the same pixel as in the approved `CloudSearch` | `c937672bca432382` | 2026-12-22 |
| `ChromeRestoreContrast` | a high contrast caption symbol keeps the size of its family, `ChromeMaximizeContrast` included, and its 2 px strokes end square so that every pixel is solid | `b16e162eb73c7ddd` | 2026-12-22 |
| `ChromeBackContrast` | a high contrast caption symbol ends its 2 px strokes square so that every pixel is solid; a round cap of that width inks none of its corner pixels | `75de29d4d263d9d7` | 2026-12-22 |
| `HWPScratchOut` | the review wants the text line under the scribble, 1 px clear at each crossing; at 16 px the runs of a 45-degree scribble stand 4 px apart, so only single dots of the line would be left. Text dashes on both sides, which an earlier review asked for, stay | `2c49de6b15ff0cf4` | 2026-12-22 |

## Artist and font handoff (2026-12-15)

- **Artist of the first 203 symbols:** Claude Opus (`impossible/main` lane: Phase A v2 on 2026-12-09 in `b363761` and v3 on 2026-12-15 in `a73fa7a`), reviewed individually by Codex/Astra.
- **Artist for Phases B and C:** Claude Opus draws every remaining symbol (`D01 T02 §15` and `§16`, enforced by `claude-opus` in `todo/plan.json`); record `"artist"` for each symbol so Impossible Fonts can assign a different-family judge.
- **No separate installed SDK font:** `Iodine` in Impossible Fonts carries these `icons/` drawings under the Segoe Fluent Icons and Segoe MDL2 Assets code points for Windows programs, so the SDK does not publish a separate installed `Impossible Symbols` TTF font. The SDK embeds portable vector data in `ui/icon_data.{h,c}` (`tools/winui/icons.py`).
- **Format stability:** Keep `icons/manifest.json` (`name`, `codepoint`, `styles`, `mirror`), `icons/legacy-aliases.json`, and the 20 px SVG files in their present format; notify `impossible/fonts` before any format change. Land new glyphs in batches of 50 to 100 (most-used Windows program symbols first), notify `impossible/fonts` after each batch, and redraw any symbol Impossible Fonts returns as a finding.

## Still owed (SDK)

1. Phases B and C (`D01 T02 §15` and `§16`, Claude Opus): extend `source/glyphs2.py` in batches of 50 to 100, run `source/icon_run.py check` and `source/icon_run.py review` on every new glyph, regenerate `ui/icon_data.{h,c}`, and notify `impossible/fonts`.
2. Wire any new template codepoints and legacy aliases into `tools/winui/templates.py` `ICON_GLYPHS` as needed.
