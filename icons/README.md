# Impossible Symbols, Phase A, version 3 (2026-12-15)

Version 3 (2026-12-15) fixes what the operator found in version 2: distorted arrowheads and frayed stroke ends. Every 45-degree end, axis end, curve end and right-angle apex is now pixel-finished by `core.finish`, curved arrows share one head rule (`glyphs2.ring_arrow`), and every glyph was reviewed again one at a time by Astra over five rounds.

Version 2 replaced the Phase A set the operator rejected on 2026-12-09: parts overlapped, curves were segmented, shapes were distorted by point snapping, and some glyphs were off-centre. Every glyph was redrawn one at a time for each grid. Each glyph was reviewed on its own card by GPT-6.2 Astra (read-only `codex exec` with the rendered card attached), and each failure was fixed and reviewed again.

## What is here

- `regular/`, `filled/`, `accent/`: 1,577 glyphs, 6,186 SVGs.
  - `Name.svg` is the 16 px drawing and `Name.20.svg` is the 20 px drawing. Each is drawn for its own grid, not scaled.
  - Accent paths carry `data-layer="accent"` (COLR palette entry 1).
  - A style is present only where the glyph has it: Accent only where one part names the action, Filled only where there is a selected state.
- `manifest.json`: each glyph's Segoe name, codepoint, meaning and styles. `legacy-aliases.json`: the 13 old Segoe UI Symbol codepoints the WinUI templates still use, and the second codepoint of a documented name that has two.
- `final-regular.png`, `final-filled.png`, `final-accent.png`: every glyph magnified, then at true 16 and 20 px on light and dark.
- `more/`: the second part, 2,383 symbols, 11,500 SVGs, in the same three style folders. These symbols have a name and no code point, because Segoe has none for them, so they stand apart from `manifest.json` and the three folders above, which Impossible Fonts reads: nothing there changes when a symbol is added here. `more/artists.json`, `more/astra-verdicts.json` and `more/final-*.png` are to this part what `review/` and the sheets above are to the first. A program that wants one of them calls `im_icon_add_more()` from `ui/icon_more_data.h` once before the first is drawn, and grows by about 1341 KB; a program that does not make the call does not carry them ([drawing](../docs/guide/drawing.md)).
- `index.json`: every symbol of both parts with its role, meaning, styles, sizes, whether it flips right to left, its code point or `null`, its identifier in C (`c`), and the names in Fluent UI System Icons that lead to it. To find a symbol from a Fluent name, look for that name there.
- `source/`: the generator.
  - `core.py`: exact geometry (true arcs, exact corner fillets, pixel-grid helpers).
  - `glyphs2.py`: one definition per glyph and grid. `more.py`: the same for the second part, with the later batches in a `more_*.py` each, which it loads at its end.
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
5. A symbol with a documented code point: add it to `source/glyphs2.py` at both sizes and to the manifest, and record its artist in `review/artists.json`. A symbol without one: add it to `source/more.py` at both sizes under its name in `source/more-symbols.csv`, say there whether it flips (`mirror=True` where it points along the line of text), and record its artist in `more/artists.json`. The readers know only the path letters `M L H V A C Z`: convert other curves to `C` exactly. A family flips as one: lists, panels, answers, what is sent and a mark on a symbol that flips are named once, in `READING_ORDER` at the end of `source/more.py`. One with a mark that reads one way only (a tick, a clock, a pencil, a lens, the arrows of a sync) stays. A symbol of the first part that flips only because the Segoe list holds a Mirrored partner for it (Page, Calendar) does not pass that on to a mark drawn on it.
6. Look at the drawing enlarged (100 px or more) as well as at true size: a handle inside a lens, a crooked arrowhead or a scrap beside a mark shows there first. Run `python3 icons/source/icon_run.py check <name>`, then `review <names>` (Astra, up to six cards to a call, each judged on its own; an unchanged drawing is not judged again without `--again`), and fix every real fault. A shared call may only find faults, so each of its passes is asked again alone, because groups of 6 passed 4 of 12 known faults on 2026-12-25. For a late round, where most symbols pass, give `--group 1`: it costs less then. Never loosen a gate for the whole set.
7. A drawing in `source/approved/` is the specification: its geometry stays exactly as approved. Compare the export with it at 1x, 2x and 64x. A finding that asks for another shape is answered "kept, approved by the operator on <date>", by name, in the review record below.
8. Per batch: `python3 icons/source/land.py`. It makes the files, the sheets and the compiled table, writes the symbol counts here and in `docs/guide/drawing.md`, and runs the checks. It refuses more than 100 new symbols since the last commit: one batch is one commit. Push once per batch, not per symbol. When the build is green, send `impossible/fonts` and any program that asked `helio --as impossible/apps ask <lane> 'adopt <commit>: <what is new>'`: a request wakes a stopped session, `tell` does not. Write the commit, its build and the message ids in the run file: a batch without them is not finished, and the next one waits for it.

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
| `SaveAs` | the flat or tapered end a gap cut leaves where one part passes behind another; a round end would close the 1 px gap; the seam in the pencil is a 1 px cut at 45 degrees, which greys the pixels on both sides | `6c4cad66b6da35ed` | 2026-12-22 788c28ea |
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
| `RepeatOff` | the strike-through crosses both return corners of `RepeatAll`; what stands is all that stays 1 px clear of the line, and without it the arrows would read as a swap | `8f42f3dfc685ec0a` | 2026-12-22 f48ece8e |
| `FolderSearch` | the ground is cut in a circle round the lens, and a circle leaves a part-inked pixel on a straight edge; the handle ends on the same pixel as in the approved `CloudSearch` | `c937672bca432382` | 2026-12-22 713e6fba |
| `ChromeRestoreContrast` | a high contrast caption symbol keeps the size of its family, `ChromeMaximizeContrast` included, and its 2 px strokes end square so that every pixel is solid | `b16e162eb73c7ddd` | 2026-12-22 34b6fdfa |
| `ChromeBackContrast` | a high contrast caption symbol ends its 2 px strokes square so that every pixel is solid; a round cap of that width inks none of its corner pixels | `75de29d4d263d9d7` | 2026-12-22 df78677d |
| `HWPScratchOut` | at 16 px the runs of a 45-degree scribble stand 4 px apart, so 1 px of room at each crossing would leave only single dots of the word. The word shows as dashes on both sides, between two whole lines of text, which Impossible Fonts asked for on 2026-12-22 | `f4675fcbde8beadf` | 2026-12-22 5ae7b11d |
| `ColorOff` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the line | `9887f346d6f93357` | 2026-12-22 a6e9681d |
| `LanguageKor` | the end of the letter is cut along the grid, where a round end would grey its last pixel; the tail of the bubble is the one of the approved `Message` | `72e0f0d08e4c514a` | 2026-12-22 b93e2845 |
| `RoamingDomestic` | the point of the roof needs an odd width, which the operator asked for on 2026-12-23, so the house of 17 pixels does not fill 18 | `967455912a01ce88` | 2026-12-22 2eba72e5 |
| `ReportHacked` | both the outline and the ground end at x 14 at 20 px, 1 px from the mark at 15; the 2 px that the review sees are not there | `5dc69c98d47f5420` | 2026-12-22 9e5c4e22 |
| `SettingsBattery` | the stroke ends where the square cut beside the gear begins, 1 px from its nearest tooth along the line; their end pixels only meet at a corner | `5d48100e65b71984` | 2026-12-22 5c4b5116 |
| `ProvisioningPackage` | both the outline and the ground end at x 9 at 20 px, 1 px from the gear at 10; the 2 px that the review sees are not there | `6b21104dc5c564dd` | 2026-12-22 5a2d5281 |
| `Favicon` | the base line ends in whole pixels at both sides of the live area; a round end there would grey the last pixel of the longest line | `8d65674b03e51e89` | 2026-12-22 26f914a2 |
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
| `SkipForward30` | two digits, the gap between them and 1 px to the ring on each side leave the zero 3 px in all at 16 px, so its counter is 1 px and its corner is a pixel's diagonal from the ring; the 20 px drawing, which Impossible Fonts reads, has the room | `c750843eba7f7855` | 2026-12-22 c4a5ec9e |
| `Important` | 2 px wide on purpose, as in `Warning`: Impossible Fonts returned the 1 px drawing on 2026-12-17, because its dot was lost beside other marks | `a6c0c302b605153a` | 2026-12-22 a33f8302 |
| `ResetDrive` | the two arrows are the set's sync mark, the same as in `SyncFolder` and `ResetDevice`, which passed; another mark here would part it from them | `8ba86eadf995562d` | 2026-12-22 b96dd9f7 |
| `StatusCircleSync` | Impossible Fonts returned the thin arrows with open heads on 2026-12-22, because they broke up at 16 px; 2 px strokes with solid heads are the answer to that, and an open head of 2 px strokes does not fit in half of a 14 px disc | `f81041c1addcae42` | 2026-12-22 832bd0ba |
| `OverwriteWordsFill` | a solid word is a square block in every symbol of this family (`DeleteWordFill`, `JoinWordsFill` and the rest); round corners here alone would part it from them | `4379c75e51c6a4a6` | 2026-12-22 598035ee |
| `SpatialVolume0` | Impossible Fonts returned the 1 px marks on 2026-12-22 as too faint for the silent state; the 2 px marks are the answer to that | `878d003c2108e119` | 2026-12-22 552d9986 |
| `SpeedHigh2` | the gauge stands where it stands in the rest of its family (`SpeedOff`, `SpeedMedium`, `SpeedHigh`), so the group does not jump | `25a9c16e374b3e22` | 2026-12-22 2a9cc288 |
| `TextEdit` | Impossible Fonts returned the A with upright legs on 2026-12-22 as a house; legs that lean leave 1 px above the bar in a letter of 6 px | `a1dbaab3bdcfc2bd` | 2026-12-22 5ddafb2f |
| `Lexicon` | Impossible Fonts returned the A with upright legs on 2026-12-22 as a house; legs that lean leave 1 px at the top of the counter in a letter that stands clear of the spine and the edge | `e83a039f31395885` | 2026-12-22 558a17dc |
| `ConnectApp` | the title line of the window is 1 px, solid or outlined, as in every window of the set | `29147012fbd81cc3` | 2026-12-22 4bb737d7 |
| `MailEdit` | the line under the letter ends 1 px from the pencil, measured along the shortest way (`test_a_line_stops_a_whole_pixel_away_from_the_mark` holds the rule); at 45 degrees that way crosses two part-inked pixels | `235e24a07312afd5` | 2026-12-22 26d1c3a4 |
| `CalendarSettings` | the cog is the one of every approved symbol with this mark; its teeth stand on whole pixels and reach into the ring. The cut is a circle 0.95 px outside the corners of the slanting teeth | `4748ec34d1bc8f2f` | 2026-12-22 46185654 |
| `PersonSettings` | the Filled ground is cut in a circle round the cog and an outline ends on a pixel centre before it, so the two ends differ by less than a pixel | `f1e6b43efaa43c51` | 2026-12-22 c7dff821 |
| `PeopleSettings` | the cog is the one of every approved symbol with this mark; its teeth stand on whole pixels and reach into the ring | `b87169497c4fa2ee` | 2026-12-22 665cdc94 |
| `TableSettings` | every line of the grid keeps the same room to the cog, so two lines that would meet just inside that room end a pixel apart | `89ba56f2e29f78be` | 2026-12-22 43351980 |
| `DatabaseLink` | the ground is cut square beside a mark that has no round outline, as in every approved symbol with that mark | `cee8d926a8e31b8b` | 2026-12-22 26b20678 |
| `GlobeError` | the ground is cut square beside a mark that has no round outline, as in every approved symbol with that mark | `03e4323b56bc0a38` | 2026-12-22 c1ccf10e |
| `CloudEdit` | the shoulder of the cloud is cut from the top of the pencil upwards; without that cut it ends in a point above the pencil, which two earlier reviews returned | `89b262f75c1932e6` | 2026-12-22 775477cf |
| `NotebookSync` | the arrows take 9 of the 14 px at 16 px, and the spine keeps 2 px to them, so 1 px is left between the edge and the spine; the 20 px drawing has the room | `95d96068e613b097` | 2026-12-22 2fb2390e |
| `NoteEdit` | the pencil is the one of every approved symbol with this mark, and its end runs at 45 degrees | `f38b023b22717d73` | 2026-12-22 3babd053 |
| `LocationDismiss` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark. The ground is cut square beside a mark without a round outline, as in every approved symbol with that mark | `ee97d3510fd22035` | 2026-12-22 56935202 |
| `LocationSettings` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre. The short return at 20 px shows the point of the pin; an earlier review asked for more of it, and the cog leaves no more room | `501be40fa806a030` | 2026-12-22 7d321191 |
| `StarCheckmark` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre; the ground is cut square beside a mark that has no round outline, as in every approved symbol with that mark | `14f966ad5bacadcf` | 2026-12-22 512d1991 |
| `StarAdd` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `541f2d9a6d569e15` | 2026-12-22 d5a32ead |
| `StarEdit` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `f3ff915b1256b2ce` | 2026-12-22 07c1ccf9 |
| `StarDismiss` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `648c3c3e6f061140` | 2026-12-22 0aae3bee |
| `StarSettings` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `e327b2b4485b6648` | 2026-12-22 7d3831e9 |
| `StarProhibited` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `25df68b76c1b1123` | 2026-12-22 343c9329 |
| `StarArrowRight` | part-inked pixels on strokes that are neither at 45 degrees nor on an axis; no end on such a line lands on a pixel centre | `591418f8beeb6ff5` | 2026-12-22 24977bdf |
| `WebSearch` | at 16 px the lens takes 7 of the 14 px, and an inner line keeps 2 px to it, so that it does not open into the cut of the Filled globe; the 20 px drawing shows the whole grid | `bde1955be2860aef` | 2026-12-22 16fee370 |
| `BoxEdit` | the pencil leaves 2 px under the front corner at 16 px, too little for the middle edge; a stump there reads as dirt. 20 px has the room and shows it | `799cd3d2e78d7cb7` | 2026-12-22 154c2a57 |
| `ClockWarning` | the clock is cut square above the warning, as in every approved symbol with that mark | `99e563dd88dc30eb` | 2026-12-22 2255b245 |
| `BeakerAdd` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark. The ground is cut square beside a mark without a round outline, as in every approved symbol with that mark | `b4c803b415ab0794` | 2026-12-22 93ab3a66 |
| `BeakerDismiss` | the ground is cut square beside a mark without a round outline, as in every approved symbol with that mark | `c9d39617c2159b3d` | 2026-12-22 74b9b52e |
| `BeakerEdit` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark | `3a4378b9b4a757b6` | 2026-12-22 212d5e81 |
| `BeakerSettings` | less than 1.5 px of the shoulder is left beside the gear at 16 px, which reads as a hook; 20 px has the room and shows it | `3b4a5e10505f77f7` | 2026-12-22 e48882f3 |
| `BotAdd` | the mouth is the one of the approved Robot: a line of 1 px, as every line that Filled knocks out | `be1d3d14530ec9d3` | 2026-12-22 ce4dce2d |
| `SendClock` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark | `a84e9d1d7e8da98a` | 2026-12-22 b5a2327e |
| `SendCopy` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark; Filled shows as much of the plane as the mark leaves | `d0768aed258bc344` | 2026-12-22 d50204a5 |
| `SendPerson` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark; Filled shows as much of the plane as the mark leaves | `8c7e9e4e1e786fd4` | 2026-12-22 d722f31f |
| `PauseSettings` | the Filled ground is cut in a circle round the cog and an outline ends on a pixel centre before it, so the two ends differ by less than a pixel | `35f69b801cd3a31d` | 2026-12-22 c3234fc8 |
| `WarningShield` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark | `399a03a928ba2df6` | 2026-12-22 efa1d400 |
| `LayoutColumnThree` | 18 px hold three columns of one width only with gaps of 3 px, which the review of LayoutColumnThreeFocusRight sent back as too wide; the outer two are 1 px wider, alike on both sides | `5cef3a490a4d5267` | 2026-12-22 0f0f6f93 |
| `BorderRight` | a grid with a middle line on whole pixels needs an odd width, 13 and 17 px; the other borders have the same grid | `10d8d565b67c6c64` | 2026-12-22 3c689598 |
| `BorderTopBottomThick` | a grid with a middle line on whole pixels needs an odd width, 13 and 17 px; the other borders have the same grid | `7b6b9f0f3e7d5eef` | 2026-12-22 ff7cbe38 |
| `BeakerOff` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the line | `77a27747af323f6b` | 2026-12-22 8918be2b |
| `EyedropperOff` | the edge of a cut along the line at 45 degrees crosses pixels through their middle, as in every approved symbol that is struck through | `3c947999e5daf8b3` | 2026-12-22 c74f85e8 |
| `ArrowCircleUpRight` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `5e6f809201e43a89` | 2026-12-22 a6c43eb1 |
| `ArrowSquareUpRight` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `43fcad0f67a04e55` | 2026-12-22 d60c6b88 |
| `ArrowMinimizeTopLeftBottomRight` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `a144c7e709460036` | 2026-12-22 be955657 |
| `DocumentPageTopLeft` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `e19c2463a45ccb53` | 2026-12-22 0adedfa3 |
| `DocumentPageTopCenter` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `a1e3a351a5a0a4c8` | 2026-12-22 88eb3db9 |
| `DocumentPageBottomLeft` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `74f49885343bd0e6` | 2026-12-22 9288ec04 |
| `DocumentPageBottomRight` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `6e9df3b5c4eadc63` | 2026-12-22 8be1708f |
| `TextAlignJustify90` | the lines stand on the rows of the approved AlignLeft and its family, 4 px apart at 16 px and 5 px at 20 px, so that the symbols line up beside each other | `a5e6062de2b80fe2` | 2026-12-22 536adccf |
| `TextColumnOneNarrow` | the lines stand on the rows of the approved AlignLeft and its family, 4 px apart at 16 px and 5 px at 20 px, so that the symbols line up beside each other | `d78cbd6fa6b297a1` | 2026-12-22 443cac84 |
| `TextPositionSquare` | the lines stand on the rows of the approved AlignLeft and its family, 4 px apart at 16 px and 5 px at 20 px, so that the symbols line up beside each other | `87175519697d209b` | 2026-12-22 c8048e14 |
| `NumberCircle0` | the ten digits have one height and one base line, so that a row of numbered rings reads level; the zero alone cannot be a pixel taller | `fa0a76b9d001b448` | 2026-12-22 b2f5b7a8 |
| `DocumentGlobe` | a globe of 9 px has room for one clear pixel between its rim and its meridian; without the meridian it reads as a crosshair | `74b3a8668e4e7783` | 2026-12-22 1e895be9 |
| `FolderGlobe` | a globe of 9 px has room for one clear pixel between its rim and its meridian; without the meridian it reads as a crosshair | `b72cbcb88471835c` | 2026-12-22 91bbe1fe |
| `BookGlobe` | a globe of 9 px has room for one clear pixel between its rim and its meridian; without the meridian it reads as a crosshair | `7d5d4083f9c12309` | 2026-12-22 4cc0ec78 |
| `ShieldGlobe` | a globe of 9 px has room for one clear pixel between its rim and its meridian; without the meridian it reads as a crosshair | `5572935378f0c1e3` | 2026-12-22 c6a3f9a6 |
| `CalendarMail` | the flap turns from 45 degrees to level with the round join of the set, which covers most of the two pixels at the turn | `e32cf7951215ab61` | 2026-12-22 6ca80e66 |
| `FolderMultiple` | what stands behind shows as an edge 2 px away, as in the approved Copy and WindowMultipleOff, so that every symbol for more than one reads alike | `30c4932d3ee2a89b` | 2026-12-22 c29d9399 |
| `ClipboardMultiple` | what stands behind shows as an edge 2 px away, as in the approved Copy and WindowMultipleOff, so that every symbol for more than one reads alike | `15fc9c80c4d6dba7` | 2026-12-22 caa66857 |
| `BookmarkMultiple` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `50eab609b8bd59bc` | 2026-12-22 45519c90 |
| `CubeMultiple` | the edges of a cube run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre, as in the approved Cube; what stands behind shows as an edge | `9d3d7665bf6faa4d` | 2026-12-22 61faf826 |
| `FlashPlay` | the lines run at an angle that is neither 45 degrees nor on an axis, so no end on them lands on a pixel centre; each stops at the best inked pixel before the mark | `90a5f675f5db1a35` | 2026-12-22 6c79790c |
| `RectangleLandscapeSparkle` | the ground is cut square beside a mark that has no round outline, as in every approved symbol with a mark | `32ed06e0e4825fff` | 2026-12-22 61abe09d |
| `TableOffset` | the middle line of the grid needs an odd width: 13 px at 16 and 17 px at 20, as in the approved `Table` | `5069a37f511dcf3b` | 2026-12-22 50531526 |
| `TableSplit` | the middle line of each half needs an odd width; the lines between the cells are cut 1 px wide in Filled, as in the approved `Table` | `a6a731e0ba2177fb` | 2026-12-22 28b5334b |
| `TableInsertRow` | the lines between the cells are cut 1 px wide in Filled, as in the approved `Table` | `07845c49144523fe` | 2026-12-22 e78b7575 |
| `TableStackAbove` | the line between the cells is cut 1 px wide in Filled, as in the approved `Table` | `d781400512ecb127` | 2026-12-22 b4c0ab94 |
| `TableResizeColumn` | the lines between the cells are cut 1 px wide in Filled, as in the approved `Table` | `fe3818249f7b708d` | 2026-12-22 152928cb |
| `LayoutColumnFour` | the lines between the columns are cut 1 px wide in Filled, as in the approved `Table` | `f7dc15675e978d9f` | 2026-12-22 048e34c1 |
| `CodePYRectangle` | a letter five rows high has one row between its bars; the 20 px drawing has two | `87df19b3482ac483` | 2026-12-22 97fe22e8 |
| `DocumentPY` | a letter five rows high has one row between its bars; the 20 px drawing has two | `272e48f2b0f8c117` | 2026-12-22 07497af9 |
| `CodeRBRectangle` | a letter five rows high has one row between its bars; the 20 px drawing has two | `a2f827ffb8ea791a` | 2026-12-22 f3aba60f |
| `DocumentRB` | a letter five rows high has one row between its bars; the 20 px drawing has two | `547f2a6b3dfc90fe` | 2026-12-22 01cd1d6e |
| `CodeVBRectangle` | a letter five rows high has one row between its bars; the 20 px drawing has two | `711627cc49ab57bc` | 2026-12-22 1e0a07ff |
| `DocumentVB` | a letter five rows high has one row between its bars; the 20 px drawing has two | `74ca39895d4af701` | 2026-12-22 3be20173 |
| `WeatherThunderstorm` | two lines meet in each corner of the bolt with the round join of the set, and the cloud is cut 1 px from its outline, which greys the pixels along a slanting edge | `740bae31d9b7c99b` | 2026-12-22 f7e705f3 |
| `FoodFish` | the head of the fish is 5 px high at 16 px, so an eye of 1 px is what keeps clear of its outline; the 20 px drawing has one of 2 px | `544ecb0429c55d5b` | 2026-12-22 89778555 |
| `DrinkMargarita` | the rim meets the sides in a point with the round join of the set, and the level of the drink is a line of 1 px like every line in Filled | `2b133f36b712f84f` | 2026-12-22 b192df00 |
| `Desk` | the line between the two drawers is cut 1 px wide in Filled, as in the approved `Table` | `d261a37320efca2e` | 2026-12-22 4f39ab55 |
| `Hourglass` | the waist is one pixel in the middle, so the height is odd; two lines meet in each shoulder with the round join of the set | `be59c6066ac13f1c` | 2026-12-22 45e8c12d |
| `HourglassOneQuarter` | the waist is one pixel in the middle, so the height is odd; two lines meet in each shoulder with the round join of the set; the sand lies in a heap with sides at 45 degrees, which cover half of each pixel | `5f01a72e02686d27` | 2026-12-22 b3114b4c |
| `HourglassThreeQuarter` | the waist is one pixel in the middle, so the height is odd; two lines meet in each shoulder with the round join of the set | `c7ffd27c57fe4a93` | 2026-12-22 9525fe40 |
| `StorageTape` | the lower part of the tape is the slot where the head reads it, one row high in the 1 px lines of the set | `fa8952abac76194e` | 2026-12-22 e20f8e9b |
| `NumberCircle8` | the digit stands in a ring and is 3 to 4 px wide; its bar in the middle tells it from the zero, and a waist would leave the bowls no whole pixel | `d9fa8ebcbd89d2d3` | 2026-12-22 471bf006 |
| `PersonSquareCheckmark` | what stands beside a mark without a round outline is cut square, 1 px from the mark, as in every symbol with this mark | `076d7ae5e53dca1e` | 2026-12-22 203d03c0 |
| `HomeSolid` | the eaves are lines at 45 degrees, whose pixels touch at their corners, and the point of the roof needs an odd width, which the operator asked for on 2026-12-23: 17 pixels wide and 16 high | `66bb339ea6b5fc7b` | 2026-12-22 d86601fb |
| `HomeMoney` | the eaves are lines at 45 degrees, whose pixels touch at their corners, the same in the whole family of houses, and the note is the one that every symbol with money shares | `d235bd15d15eb6c7` | 2026-12-22 0bc12add |
| `DiamondDismiss` | what stands beside a mark without a round outline is cut square, 1 px from the mark, as in every symbol with this mark; the slanting side of the diamond ends where that cut meets it | `83ec581292ad9187` | 2026-12-22 bc393416 |
| `TextListAbcUppercase` | two letters stand one above the other, each 6 px high at 16 px; the three bars of the B leave 3 px for its two counters, so the upper one is one pixel high | `9861e999ae817f58` | 2026-12-22 a821e268 |
| `ClockSparkle` | the ground of the filled form is cut square, 1 px from a mark without a round outline, as in every symbol with this mark | `c214660a50a15f2a` | 2026-12-23 5251ae1e |
| `HexagonSparkle` | the ground of the filled form is cut square, 1 px from a mark without a round outline, as in every symbol with this mark; a hexagon has lines that are neither at 45 degrees nor on an axis, so their ends cannot be whole pixels | `1f0c96413f18c532` | 2026-12-23 0e9d7ecf |
| `ClockToolbox` | the ground of the filled form is cut square, 1 px from a mark without a round outline, as in every symbol with this mark | `76da36f0d03af10e` | 2026-12-23 bfd4c4c9 |
| `EditProhibited` | the pencil is the approved `Edit` at both sizes, its knockout at 20 px included, cut back round the mark | `5ed55036b4b5efc1` | 2026-12-23 b6f7d9c4 |
| `PenProhibited` | the pen is the approved `Pen`, nib and clip included, moved to the left of the mark | `20f84176cf01a0c8` | 2026-12-23 6bff60db |
| `EditPerson` | the pencil is the approved `Edit` at both sizes, and the mark takes the accent in every symbol with a mark | `ea609ffbb4e74863` | 2026-12-23 33f5f5c1 |
| `DocumentNumber1` | the tip of the figure is one whole pixel, as the review before this one asked for; the flag leaves the stem one pixel lower, as in a printed 1 | `b16d35068818ed21` | 2026-12-23 30ce3a32 |
| `TableImage` | a line inside a symbol ends 2 px before the box of a mark and an outline 1 px, the rule of the whole set | `74bf40c566e0ac5e` | 2026-12-23 711bf865 |
| `NavigationBriefcase` | the briefcase is the solid mark that every symbol with this mark shares | `7fddf9e44edd41e9` | 2026-12-23 483abea2 |
| `ArrowBounce` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `356b2c4f08c24cf4` | 2026-12-23 ddc8bde4 |
| `TextSortDescending` | its letters are those of `TextSortAscending`, which passed; the turn of the Z is the round join of the set | `3a2f71a4db44b184` | 2026-12-23 f15de5da |
| `ProjectionScreenText` | the screen is that of `ProjectionScreen`, whose lower corners are square on purpose, as cloth on a rail | `99a9d489a695f445` | 2026-12-23 1d719581 |
| `WindowDevEdit` | its window is the one of `WindowLocationTarget`, which passed: 1 unit at the middle of the line and 1.5 at its outside | `dc4da2239c6f3743` | 2026-12-23 45995bdd |
| `WindowArrowUpRight` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `f0180d9f0b91d8c0` | 2026-12-23 0e6d7f1c |
| `TextBaseline` | both stems of the A end in the same row at 16 and 20 px, one pixel row above the clear rows of the line | `1112158fe663b56c` | 2026-12-23 ea250355 |
| `TextBox90` | its box is that of `TextBox`, which passed: an odd number of pixels, so that the T has a middle | `b1f6c0e5516a8cd9` | 2026-12-23 b22e03e5 |
| `TextBulletListAdd` | at 16 px the mark leaves less than a word of the third line, as in `TextBulletListCheckmark`, which passed; the dot shows that the line goes on | `f78831574e804b02` | 2026-12-23 44e201f1 |
| `TextBulletListDismiss` | at 16 px the mark leaves less than a word of the third line, as in `TextBulletListCheckmark`, which passed; the dot shows that the line goes on | `c3084b0282ec6922` | 2026-12-23 35c78b8f |
| `TextBulletListEdit` | at 16 px the mark leaves less than a word of the third line, as in `TextBulletListCheckmark`, which passed; the dot shows that the line goes on | `b1ae4b08811216b1` | 2026-12-23 f1420961 |
| `LockClosedKey` | the key is the mark of the set, which other symbols carry; its shaft starts at the ring | `88a82a0a7b3f9186` | 2026-12-23 10af3c4b |
| `ArrowTrendingCheckmark` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `3e136137de483dec` | 2026-12-23 2f5267b8 |
| `AccessibilityError` | the leg is cut one pixel away from the mark, as every ground is; the slanted leg itself is that of `EaseOfAccess` | `58d256ceca5a9bdd` | 2026-12-23 c9480d17 |
| `SmartwatchDot` | the case is that of `Smartwatch`, which passed; the two sizes have the straps of the same height | `fa5b235d1e1e4d3f` | 2026-12-23 38123f1c |
| `Cursor` | the inner corner is a round join between a level line and one at 45 degrees; a full pixel there would make the corner thicker than the line | `3c6f03750e62bc22` | 2026-12-23 adccec2d |
| `DualScreenStatusBar` | it is DualScreenHeader with the rule at the foot, and that one passed with the same rule from side to side | `f42fc5d3bd55d9de` | 2026-12-23 41e66ade |
| `TextGrammarDismiss` | it stands on the grid and the wave of TextGrammarCheckmark and TextGrammarArrowLeft, which passed | `3187383adb930fc6` | 2026-12-23 7bb23303 |
| `TextGrammarError` | its wave is the one of TextGrammarCheckmark and TextGrammarArrowLeft, which passed | `cd485138b0695e83` | 2026-12-23 2ea4ea6d |
| `ReadingModeMobile` | the mark is two whole pixels, and round ends would leave both of them grey | `c217a7c2cd2076de` | 2026-12-23 c3c1b8f4 |
| `DoubleTapSwipeUp` | it is DoubleTapSwipeDown turned over, which passed, and a second ring leaves no room for the arrow at 16 px | `ce1e732c9c22bbdb` | 2026-12-23 f57acd62 |
| `TextPositionThrough` | the lines run through the picture without a gap: that is what the name says, and what tells it from TextPositionBehind | `27f6bf39a70dd435` | 2026-12-23 1b76501f |
| `ArrowFlowDiagonalUpRight` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `ddb2ec60716f0b85` | 2026-12-23 d9a6bb59 |
| `BranchCompare` | both heads already have arms of 2 units, and the ink ends at 1 and at 15, as the gate for the live area measures | `a34c0037c493db63` | 2026-12-23 7422a8a7 |
| `ArrowTrendingLines` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `b59be000cbdb7fe3` | 2026-12-23 bfadbe6a |
| `ShieldBadge` | the upper edge is the one of Shield, which slopes, so its end beside the point falls between two pixels | `c43b855b130c6077` | 2026-12-23 39a81ce6 |
| `MailUnread` | the flap is the one of Mail, whose slope is not 45 degrees, so its end beside the point falls between two pixels | `04699c3f39548bb1` | 2026-12-23 2906f710 |
| `WeatherPartlyCloudyNight` | both styles have one outline: Filled is cut along the cloud, and the line of Regular ends in a round cap before it | `88dade25edcebd79` | 2026-12-23 8c34abb5 |
| `TicketDiagonal` | four pixels stand between the two notches, and a perforation shorter than two of them would not read | `7bf4aba3b3b8f10e` | 2026-12-23 a794a878 |
| `BuildingYurt` | the review before asked for this smooth, broad dome, and a yurt has a low round roof on an upright wall | `b836f788184ee1f2` | 2026-12-23 e99a9d4e |
| `TextAsterisk` | every end is the round cap of the set, on a pixel centre, as in each other symbol with lines of text | `cb0b15fb3e02c308` | 2026-12-23 60440a8d |
| `SaveImage` | the accent marks the sign at the corner, as in every symbol that carries one | `ab61d5a2c4c7d582` | 2026-12-23 a40ffca6 |
| `Prompt` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `64619b228aab901f` | 2026-12-23 816597b5 |
| `ResizeTable` | two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel | `cb6580f45dc23a81` | 2026-12-23 5ee8a144 |
| `ResizeVideo` | two lines meet in the tip at a right angle with the round join of the set, and the frame has the corner of every frame here | `fe37efa0eae1a59d` | 2026-12-23 7f43e341 |
| `CloudBeaker` | a ground is cut along the box of its mark, a whole pixel away, as beside every mark that is not round | `1147d18de8cfc2d0` | 2026-12-23 5ea19bf6 |
| `SlideEraser` | a ground is cut along the box of its mark, a whole pixel away, as beside every mark that is not round | `8d449b2824b1f439` | 2026-12-23 998e7d66 |
| `TextColumnOneWideLightning` | measured: the ink ends at the edge of the live area, 15 of 16, one clear column from the end of the grid | `22ae947b9c06e5db` | 2026-12-23 d201e6f8 |
| `ContactCardGroup` | the card is the one of every contact card in the set, whose portrait passed with its own symbol | `0c5ec785a0b677fd` | 2026-12-23 9bb069b8 |
| `TextDirectionRotate45Right` | Two lines meet in the tip of the arrowhead at a right angle with the round join of the set, which covers 95 percent of its pixel. | `2ba6ded747340af0` | 2026-12-23 a0fe3b47 |
| `TextDirectionRotate315Right` | Two lines meet in the tip of the arrowhead at a right angle with the round join of the set, which covers 95 percent of its pixel. The shaft ends on a pixel centre with the round cap of every stroke. | `d176d59f371200e8` | 2026-12-23 208a323b |
| `CheckmarkStarburst` | The eight points stand on pixel centres, which needs an odd width: 13 of 14 pixels and 17 of 18. An even width would make every point two grey pixels. | `afd457931b31c414` | 2026-12-23 f2555e12 |
| `ArrowTrendingText` | Two lines meet in the tip of the arrowhead at a right angle with the round join of the set, which covers 95 percent of its pixel. | `164b9b1cd2f72f0a` | 2026-12-23 843ebe04 |
| `ClipboardLetter` | The clipboard is the one of the set, whose top edge ends at the clip in the same way in every symbol with a clipboard. | `6e5840c8b5ea9c43` | 2026-12-23 5b84da55 |
| `MailAttach` | The flap is that of every mail with a sign in the corner here, cut a whole pixel away from the sign. | `dd1c8034992cf2cc` | 2026-12-23 ae10ae21 |
| `DocumentSignature` | A name needs one steep turn between two strokes. Two lines that meet at 45 degrees with the round join of the set cannot fill the pixel of the turn. | `218fd08813eef149` | 2026-12-23 f7a85f35 |
| `DocumentContract` | A name needs one steep turn between two strokes. Two lines that meet at 45 degrees with the round join of the set cannot fill the pixel of the turn. | `8455e047ea61cb0c` | 2026-12-23 52b73fde |
| `PeopleTeamAdd` | The team is that of PeopleTeam and PeopleTeamDelete, which passed, cut a whole pixel away from the plus. | `11c389671168a0f4` | 2026-12-23 6db86ed2 |
| `ArrowTrendingSettings` | The defect is the tip of the arrow: two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel. | `a530c20e4c40f8bd` | 2026-12-23 c5ccdef8 |
| `ArrowTrendingSparkle` | The defect is the tip of the arrow: two lines meet in the tip at a right angle with the round join of the set, which covers 95 percent of its pixel. | `a410e3e3c41345ef` | 2026-12-23 843790b7 |
| `WalletCreditCard` | The wallet stands where Wallet stands, so that the two change places without a jump. | `a29ff263d5302792` | 2026-12-23 866179c3 |
| `Markdown` | The defect is the corner of the letter: a stem and a line at 45 degrees meet there with the round join of the set, which covers most of its pixel. | `c01d8a3a4b1d152b` | 2026-12-23 9bafe31f |

## Artist and font handoff (2026-12-15)

- **Artist of the first 203 symbols:** Claude Opus (`impossible/main` lane: Phase A v2 on 2026-12-09 in `b363761` and v3 on 2026-12-15 in `a73fa7a`), reviewed individually by Codex/Astra.
- **Artist for Phases B and C:** Claude Opus draws every remaining symbol (`D01 T02 §15` and `§16`, enforced by `claude-opus` in `todo/plan.json`); record `"artist"` for each symbol so Impossible Fonts can assign a different-family judge.
- **No separate installed SDK font:** `Iodine` in Impossible Fonts carries these `icons/` drawings under the Segoe Fluent Icons and Segoe MDL2 Assets code points for Windows programs, so the SDK does not publish a separate installed `Impossible Symbols` TTF font. The SDK embeds portable vector data in `ui/icon_data.{h,c}` (`tools/winui/icons.py`).
- **Format stability:** Keep the paths and fields of `icons/manifest.json` (`name`, `codepoint`, `meaning`, `styles`, `mirror`), `icons/index.json` (`name`, `role`, `meaning`, `styles`, `sizes`, `mirror`, `codepoint`, `c`, `fluent`) and `icons/legacy-aliases.json`, and the format of the SVG files. Tell `impossible/fonts` and `impossible/iodine` before one must change: Iodine, the public home of the symbols, copies each batch from the newest commit on main with green Build and Icons runs. Land new glyphs in batches of 50 to 100 (most-used Windows program symbols first), notify `impossible/fonts` after each batch, and redraw any symbol Impossible Fonts returns as a finding.

## Still owed (SDK)

1. Phases B and C (`D01 T02 §15` and `§16`, Claude Opus): extend `source/glyphs2.py` in batches of 50 to 100, run `source/icon_run.py check` and `source/icon_run.py review` on every new glyph, regenerate `ui/icon_data.{h,c}`, and notify `impossible/fonts`.
2. Wire any new template codepoints and legacy aliases into `tools/winui/templates.py` `ICON_GLYPHS` as needed.
