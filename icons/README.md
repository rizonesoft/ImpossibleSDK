# Impossible Symbols, Phase A, version 3 (2026-12-15)

Version 3 (2026-12-15) fixes what the operator found in version 2: distorted arrowheads and frayed stroke ends. Every 45-degree end, axis end, curve end and right-angle apex is now pixel-finished by `core.finish`, curved arrows share one head rule (`glyphs2.ring_arrow`), and every glyph was reviewed again one at a time by Astra over five rounds.

Version 2 replaced the Phase A set the operator rejected on 2026-12-09: parts overlapped, curves were segmented, shapes were distorted by point snapping, and some glyphs were off-centre. Every glyph was redrawn one at a time for each grid. Each glyph was reviewed on its own card by GPT-6.2 Astra (read-only `codex exec` with the rendered card attached), and each failure was fixed and reviewed again.

## What is here

- `regular/`, `filled/`, `accent/`: 1,573 glyphs, 6,178 SVGs.
  - `Name.svg` is the 16 px drawing and `Name.20.svg` is the 20 px drawing. Each is drawn for its own grid, not scaled.
  - Accent paths carry `data-layer="accent"` (COLR palette entry 1).
  - A style is present only where the glyph has it: Accent only where one part names the action, Filled only where there is a selected state.
- `manifest.json`: each glyph's Segoe name, codepoint, meaning and styles. `legacy-aliases.json`: the 13 old Segoe UI Symbol codepoints the WinUI templates still use, and the second codepoint of a documented name that has two.
- `final-regular.png`, `final-filled.png`, `final-accent.png`: every glyph magnified, then at true 16 and 20 px on light and dark.
- `more/`: the second part, 67 symbols, 364 SVGs, in the same three style folders. These symbols have a name and no code point, because Segoe has none for them, so they stand apart from `manifest.json` and the three folders above, which Impossible Fonts reads: nothing there changes when a symbol is added here. `more/artists.json`, `more/astra-verdicts.json` and `more/final-*.png` are to this part what `review/` and the sheets above are to the first.
- `index.json`: every symbol of both parts with its role, meaning, styles, sizes, whether it flips right to left, its code point or `null`, and the names in Fluent UI System Icons that lead to it. To find a symbol from a Fluent name, look for that name there.
- `source/`: the generator.
  - `core.py`: exact geometry (true arcs, exact corner fillets, pixel-grid helpers).
  - `glyphs2.py`: one definition per glyph and grid. `more.py`: the same for the second part.
  - `fluent-names.csv`, `more-symbols.csv`, `roles.csv` and `fluent.py`: for each of the 3,041 names in Fluent UI System Icons the symbol it leads to or the reason it is left out, the names of the second part in drawing order, and a role for every symbol. Only the names are used; no Fluent drawing is opened, traced or copied.
  - `first-part.sha256`: one digest over every file that Impossible Fonts reads. A symbol of the first part that is redrawn on purpose records a new one in the same commit: `python3 -c "import sys; sys.path.insert(0, 'icons/source'); import export; print(export.first_part_digest('icons'))" > icons/source/first-part.sha256`.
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
5. A symbol with a documented code point: add it to `source/glyphs2.py` at both sizes and to the manifest, and record its artist in `review/artists.json`. A symbol without one: add it to `source/more.py` at both sizes under its name in `source/more-symbols.csv`, say there whether it flips (`mirror=True` where it points along the line of text), and record its artist in `more/artists.json`. The readers know only the path letters `M L H V A C Z`: convert other curves to `C` exactly.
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

A symbol whose review ended in `FIX` is accepted only by a row here, for the drawing and the review the row names. A changed drawing needs a new review, whatever its row says. `python3 icons/source/icon_run.py review <name>` stores the drawing's digest and the date. The Review column holds that date and a digest of what the review found, so a later review of the same drawing needs its own answer; `python3 tools/check_icons.py --verdicts-only` prints the value a row needs.

| Symbol | Kept because | Drawing | Review |
| ------ | ------------ | ------- | ------ |
| `Asterisk` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `f2a8fc1c406ea5eb` | 2026-12-15 456ddb84 |
| `Bluetooth` | the rune is one line at exactly 45 degrees, and the tip where it meets the upright is a corner pixel that is part inked in every approved symbol with such a tip; the triangle beside the upright is where the rune's two lines cross it, 3 px apart | `49c42c43f8616c64` | 2026-12-15 daf92b86 |
| `Cut` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `e977b46eb0146858` | 2026-12-15 97e07a68 |
| `Font` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `1d1cc7909a2a3b58` | 2026-12-15 76d7029f |
| `Mail` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `3c90717012f8130b` | 2026-12-15 e0f2fc15 |
| `BackToWindow` | resvg quantises coverage: a sharp right-angle corner reads 191 of 255 though it is fully inked at 10x | `edbc41725b595078` | 2026-12-15 2462a966 |
| `DeveloperTools` | resvg quantises coverage: a sharp right-angle corner reads 191 of 255 though it is fully inked at 10x | `22fa866a737c0e24` | 2026-12-15 adb0ba26 |
| `FastForward` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `dc5b915051447342` | 2026-12-15 c0ea477e |
| `Rewind` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `70b749fe8ece2e43` | 2026-12-15 0e69c298 |
| `Shuffle` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `943f40ea52dd4511` | 2026-12-15 17d27f87 |
| `Unpin` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `3187285e3c8f58e2` | 2026-12-15 cb067673 |
| `SaveAs` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap; the seam in the pencil is a 1 px cut at 45 degrees, which greys the pixels on both sides | `97eb650e53708f6c` | 2026-12-15 fc916cb2 |
| `OpenFolderHorizontal` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap | `0c0b3348879553d1` | 2026-12-15 0800a28b |
| `Info` | its 2 px stem has a 0.25 corner; a square stem would read as a bar, not an i | `36734df36346893b` | 2026-12-15 f7736c33 |
| `ActionCenter` | the bubble's tail tip is a closed outline's acute corner, which resvg never inks fully | `bd55435dfdef53a2` | 2026-12-15 70ab9066 |
| `Highlight` | the tip is a chisel nib, narrower than the barrel, so its opening is under 2 px at 16 px; the cut between them crosses the barrel's slanting edges and greys the pixel there | `3cd6d59e3fdac5e6` | 2026-12-15 effc9911 |
| `Repair` | both sides of the handle and their four ends lie on pixel centres, which leaves 1.8 px between the sides; the next width that does so leaves 3.2 px and makes the handle more than half as wide as the head | `db6652e2146cec73` | 2026-12-15 acb316dd |
| `BackSpaceQWERTY` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `7feb5c72f1dc816f` | 2026-12-21 06a915cd |
| `BackSpaceQWERTYSm` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `c926d03a6ea7b0ba` | 2026-12-21 351d7aa1 |
| `BackSpaceQWERTYMd` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `6ecaab90d9b62f16` | 2026-12-21 41d5392f |
| `BackSpaceQWERTYLg` | the operator approved this key shape (design B1) on 2026-12-16: the two right corners keep the radius that balances the point on the left | `0f0150e8b0f8ee3b` | 2026-12-21 d100c640 |
| `OutlineHalfStarLeft` | an exact slice of the approved `FavoriteStar`, drawn to lie over it; its size and its lines are the whole star's, so a program can lay part over part | `b43a55ccc6d2f5d1` | 2026-12-22 faa84c41 |
| `OutlineStarLeftHalf` | an exact slice of the approved `FavoriteStar`, drawn to lie over it; its size and its lines are the whole star's, so a program can lay part over part | `547948f5f2d611cf` | 2026-12-22 3371b959 |
| `NetworkOffline` | the meridian runs to the pole and meets the rim there, as in the approved `Globe`; stopping it earlier would open the globe | `2979da0a94c574f0` | 2026-12-22 dfad8c60 |
| `RepeatOff` | the strike-through crosses both return corners of `RepeatAll`; what stands is all that stays 1 px clear of the line, and without it the arrows would read as a swap | `8f42f3dfc685ec0a` | 2026-12-22 f48ece8e |
| `FolderSearch` | the ground is cut in a circle round the lens, and a circle leaves a part-inked pixel on a straight edge; the handle ends on the same pixel as in the approved `CloudSearch` | `c937672bca432382` | 2026-12-22 713e6fba |
| `ChromeRestoreContrast` | a high contrast caption symbol keeps the size of its family, `ChromeMaximizeContrast` included, and its 2 px strokes end square so that every pixel is solid | `b16e162eb73c7ddd` | 2026-12-22 34b6fdfa |
| `ChromeBackContrast` | a high contrast caption symbol ends its 2 px strokes square so that every pixel is solid; a round cap of that width inks none of its corner pixels | `75de29d4d263d9d7` | 2026-12-22 df78677d |
| `HWPScratchOut` | the review wants the text line under the scribble, 1 px clear at each crossing; at 16 px the runs of a 45-degree scribble stand 4 px apart, so only single dots of the line would be left. Text dashes on both sides, which an earlier review asked for, stay | `2c49de6b15ff0cf4` | 2026-12-22 981ea2e4 |
| `ColorOff` | the return at the tip of the droplet is what the line through it leaves, 1 px clear; a longer one would touch the line | `da6b1d10d47903eb` | 2026-12-22 f4766a1c |
| `LanguageKor` | the end of the letter is cut along the grid, where a round end would grey its last pixel; the tail of the bubble is the one of the approved `Message` | `72e0f0d08e4c514a` | 2026-12-22 b93e2845 |
| `RoamingDomestic` | the last pixel of the roof is the wall below it, which must be there for a house; the letter is the badge that the approved roaming symbols share | `63464ccfe6821d55` | 2026-12-22 0399cdf2 |
| `ReportHacked` | both the outline and the ground end at x 14 at 20 px, 1 px from the mark at 15; the 2 px that the review sees are not there | `5dc69c98d47f5420` | 2026-12-22 9e5c4e22 |
| `RoamingInternational` | the equator is cut where the letter needs its room and nowhere else; cut further it would leave a loose piece of the rim | `3e14aa019b7f6f48` | 2026-12-22 baf2c91d |
| `SettingsBattery` | the stroke ends where the square cut beside the gear begins, 1 px from its nearest tooth along the line; their end pixels only meet at a corner | `5d48100e65b71984` | 2026-12-22 5c4b5116 |
| `ProvisioningPackage` | both the outline and the ground end at x 9 at 20 px, 1 px from the gear at 10; the 2 px that the review sees are not there | `6b21104dc5c564dd` | 2026-12-22 5a2d5281 |
| `Favicon` | the base line ends in whole pixels at both sides of the live area; a round end there would grey the last pixel of the longest line | `8d65674b03e51e89` | 2026-12-22 26f914a2 |
| `MyNetwork` | the wires and their joins are those of the approved `Network`, whose right node the badge takes the place of | `fff383e776170b34` | 2026-12-22 eca9789e |
| `GoToMessage` | the envelope is the one of `Mail`: part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `dce76f8f2c7788e5` | 2026-12-22 418ca83d |
| `ActionCenterNotificationMirrored` | it is the exact mirror image of the approved `ActionCenterNotification`; a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `30e8963c8fdbc6f4` | 2026-12-22 1c3129c7 |
| `PhoneDesktop` | the stand is the one of the approved `DeviceMonitorNoPic`, two pixels wide at 20 px | `5b55d27198a934dc` | 2026-12-22 c7c185fb |
| `MiniExpand` | a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `2ff28e438ad463c4` | 2026-12-22 e6419617 |
| `ShowBcc` | the dashed line is the hidden recipient line below the open one; `HideBcc`, the same picture with a minus, passed | `a45f42283d339e66` | 2026-12-22 4d690187 |
| `Website` | the small globe is the badge that the approved network symbols share; two curved meridians at 7 px leave slits, which an earlier review refused; the ground is cut square beside a badge, as in every approved symbol with one | `6fb505a8ca46a5b2` | 2026-12-22 4e767265 |
| `DeviceDiscovery` | the ground is cut in a circle round the lens, and a circle leaves a part-inked pixel on a straight edge | `d021d72e8a0c6785` | 2026-12-22 1e60e214 |
| `ChromeSwitchContast` | a high contrast caption symbol keeps the 2 px strokes of its family, `ChromeRestoreContrast` included, and the 2 px between its windows | `c8d9b2bd9ee7b849` | 2026-12-22 59ac7986 |
| `LikeDislike` | two hands side by side are 7 px wide each; an outline leaves counters under 2 px, so both are solid in every state | `fda8110ba2e4616c` | 2026-12-22 27356845 |
| `Communications` | a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `67f4038f74e42b58` | 2026-12-22 a85c643b |
| `Input` | the mouse is 5 px wide at 16 px, an odd number, so its wheel is one pixel wide or stands beside the middle | `7176c9c11d2efb87` | 2026-12-22 7145fc60 |
| `Process` | a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `8f49983d34120792` | 2026-12-22 4480d6e9 |
| `Market` | a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `eb5257168b3281ce` | 2026-12-22 5f6c0b2a |
| `NUIFPStartSlideHand` | the hand is one half of a pair: its Action symbol, shown with it, carries the motion; an arrow in the hand itself would say it twice | `573072986313d08e` | 2026-12-22 92e7c619 |
| `NUIFPRollRightHand` | the hand is one half of a pair: its Action symbol, shown with it, carries the motion; an arrow in the hand itself would say it twice | `2d05712775fa0d07` | 2026-12-22 38108b8a |
| `NUIFPRollLeftHand` | the hand is one half of a pair: its Action symbol, shown with it, carries the motion; an arrow in the hand itself would say it twice; the closed end is the finger's cut, the same as in `NUIFPRollRightHand` | `3e79dcbfed52f12c` | 2026-12-22 f8b284e2 |
| `NUIFPPressRepeatHand` | the hand is one half of a pair: its Action symbol, shown with it, carries the motion; an arrow in the hand itself would say it twice | `291fe8c0fd7c4dd5` | 2026-12-22 5d54e4e8 |
| `Family` | the small person is solid in every state, as in the approved symbols that show one beside something else; an outline that small has counters under 2 px | `f1f5c931f29ce689` | 2026-12-22 165719fa |
| `PLAP` | the small globe is the badge that the approved network symbols share; two curved meridians at 7 px leave slits, which an earlier review refused | `c30019c4e799a74d` | 2026-12-22 6b1e789b |
| `Badge` | a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `0549963a0774b365` | 2026-12-22 3a56d468 |
| `PlayerSettings` | the ground is cut square beside a gear, as in every approved symbol with that badge; Filled differs from Regular there by the same rule everywhere | `d5d48607acfb7a61` | 2026-12-22 af449557 |
| `KnowledgeArticle` | the bulb stands 0.8 px from the corner of the fold at its nearest and 1 px everywhere else; the fold is the one that every page symbol shares | `66c4c702249db276` | 2026-12-22 4e971f72 |
| `Relationship` | the small person is solid in every state, as in the approved symbols that show one beside something else; an outline that small has counters under 2 px | `fd1b04e32fe80110` | 2026-12-22 c6919d10 |
| `ExploitProtectionSettings` | the ground is cut square beside a gear, as in every approved symbol with that badge; Filled differs from Regular there by the same rule everywhere | `3788e722eafaca52` | 2026-12-22 5036dcca |
| `PassiveAuthentication` | the small person is solid in every state, as in the approved symbols that show one beside something else; an outline that small has counters under 2 px | `006d55c34972dd15` | 2026-12-22 452cbfa0 |
| `MicLocationCombo` | the microphone stands about the line between two pixel columns, so its stem is two pixels wide or stands beside the middle | `57273e9208c827f3` | 2026-12-22 fc73448d |
| `SignalBarsVPNRoaming5` | the gaps are 2 px each: the bars start at 1, 5, 9, 13 and 17 and are 2 px wide | `baecdfb8eb99aee2` | 2026-12-22 7f3e97b0 |
| `UserAPN` | the outer arc on the right would touch the head of the person; the two on the left share one centre and stand 1 px apart all the way | `0654dbff7c8c5a39` | 2026-12-22 4f0e884e |
| `MusicInfo` | the i is the bold one of the approved `Info`, 2 px wide; a 1 px stem beside the stem of the note would read as a second note | `54999adb1d4ee175` | 2026-12-22 37f7d83f |
| `MiniContract2Mirrored` | a tip where two lines meet at an angle; its corner pixel is part inked in every approved symbol with such a tip, and a square laid over it would stand out as a step | `1135518742686c13` | 2026-12-22 993bed47 |
| `SkipForward30` | two digits, the gap between them and 1 px to the ring on each side leave the zero 3 px in all at 16 px, so its counter is 1 px | `146ee27a6d46d578` | 2026-12-22 eca82401 |
| `Important` | 2 px wide on purpose, as in `Warning`: Impossible Fonts returned the 1 px drawing on 2026-12-17, because its dot was lost beside other marks | `a6c0c302b605153a` | 2026-12-22 a33f8302 |
| `ResetDrive` | the two arrows are the set's sync mark, the same as in `SyncFolder` and `ResetDevice`, which passed; another mark here would part it from them | `8ba86eadf995562d` | 2026-12-22 b96dd9f7 |

## Artist and font handoff (2026-12-15)

- **Artist of the first 203 symbols:** Claude Opus (`impossible/main` lane: Phase A v2 on 2026-12-09 in `b363761` and v3 on 2026-12-15 in `a73fa7a`), reviewed individually by Codex/Astra.
- **Artist for Phases B and C:** Claude Opus draws every remaining symbol (`D01 T02 §15` and `§16`, enforced by `claude-opus` in `todo/plan.json`); record `"artist"` for each symbol so Impossible Fonts can assign a different-family judge.
- **No separate installed SDK font:** `Iodine` in Impossible Fonts carries these `icons/` drawings under the Segoe Fluent Icons and Segoe MDL2 Assets code points for Windows programs, so the SDK does not publish a separate installed `Impossible Symbols` TTF font. The SDK embeds portable vector data in `ui/icon_data.{h,c}` (`tools/winui/icons.py`).
- **Format stability:** Keep `icons/manifest.json` (`name`, `codepoint`, `styles`, `mirror`), `icons/legacy-aliases.json`, and the 20 px SVG files in their present format; notify `impossible/fonts` before any format change. Land new glyphs in batches of 50 to 100 (most-used Windows program symbols first), notify `impossible/fonts` after each batch, and redraw any symbol Impossible Fonts returns as a finding.

## Still owed (SDK)

1. Phases B and C (`D01 T02 §15` and `§16`, Claude Opus): extend `source/glyphs2.py` in batches of 50 to 100, run `source/icon_run.py check` and `source/icon_run.py review` on every new glyph, regenerate `ui/icon_data.{h,c}`, and notify `impossible/fonts`.
2. Wire any new template codepoints and legacy aliases into `tools/winui/templates.py` `ICON_GLYPHS` as needed.
