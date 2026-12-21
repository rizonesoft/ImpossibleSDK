# D01 T02 §15 reviews

## Plan self-check:

1. Each check can fail: `--complete` fails today because 1,370 code points are missing, the packing check compares a dump taken before the change byte for byte, and each tool check has a planted fault.
2. The generator and exporter name the glyph and exit non-zero on a bad input, and replace files only after the whole output is built. A failed or unreadable Astra reply is `ERROR` and holds the symbol back.
3. The two contradictions found are corrected in the section: 1,533 against the 1,574 code points in the list, and one name with two code points.
4. `icons/source/run.py`, `icons/source/export.py`, `tools/winui/icons.py` and `tools/check_icons.py` were read on 2026-12-22. `--dump-all` exists in `tests/fixtures/test_icons.c`. `--complete` is new and is an item.
5. `CalculatorBackspace` is on main in `9c223b5`. The manifest has 204 entries, the alias file 13, and `ui/icon_data.c` compiles to 722,258 bytes.
6. The manifest, alias and SVG formats stay as they are for `impossible/fonts`. The two table symbols that leave the headers are read only by `ui/icon.c`. Identifiers 0 to 4 keep their values.
7. Repeated code points, unknown names, coordinates outside the range and unknown path operations stop the generator. A name that differs only by case from another was searched for and none exists, so no SVG file collides on Windows.
8. One writer works on main. Outputs are written to a temporary file and replaced. Astra reviews run four at a time and write one file each.
9. The tools use fixed relative paths and UTF-8. File names are plain letters and digits. The C code is freestanding and has no platform branch.
10. All outputs are fixed paths inside the repository, and nothing follows a path read from an input.
11. Every item names one result, its files, a `Done when:`, a cheaper substitute and its source.
12. A symbol that fails a gate or a review stays out of the manifest until it passes or its final call is written. A batch whose Build is red is fixed before the next one.
13. The `**Threat model:**` line covers platforms, writers, filesystem objects and input origin.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-21T22:38:43Z
- Candidate: f83092557c803ae0825ac12e1f7d356b64b37e98
- Effort: medium
- Lenses: plan
- Lines: 28
- Digest: dfac71e05433e22d

1. **P1.** Coverage can pass with the wrong symbols assigned. Lines 488, 506, 510. Path: a batch swaps two code points or assigns `F08A` to the wrong glyph. Evidence: traced `tests/test_ui.py:9006-9013` derives expected mappings from the same manifest and aliases used by `tools/winui/icons.py:327-339`. Require exact code point-to-name agreement against the committed CSV, including both `DefenderApp` mappings, and tests that swap assignments without changing coverage.

2. **P1.** A failed Astra invocation can reuse an earlier PASS. Lines 490, 502, 508. Path: a redraw is reviewed again and the reviewer fails before replacing its previous reply. Evidence: traced `icons/source/run.py:29-38` reuses the output filename, ignores the subprocess return code and reads the existing file. Lines 45-55 write a separate status file and only fail for pixel gates. Require fresh replies, validated verdicts, timeout and failure handling, and tested publication of current results into `astra-verdicts.json`.

3. **P1.** Review exceptions can accept missing or erroneous reviews. Lines 490, 508. Path: a glyph already mentioned in the review record receives no usable review after a redraw. Evidence: traced `tools/check_icons.py:24-35,48-54` accepts any bold name in the review record, including when its verdict is missing or `ERROR`. Require an actual completed review and an explicit, reasoned final decision for exceptions. Test missing replies, `ERROR`, incidental bold names and stale verdicts.

4. **P1.** Interrupted generation can leave inconsistent published files. Lines 490, 505, 507, 510. Path: disk exhaustion, interruption or a Windows sharing violation occurs midway through exporting a batch or replacing the generated header and C file. Evidence: traced `icons/source/export.py:47-62` writes SVGs before completing manifest validation, and `tools/winui/icons.py:512-513` publishes two files separately. Add complete validation before publication, temporary writes, failure cleanup and recovery for partially published sets. Test late validation failures, failed writes and failed replacements. Correct the threat model's fixed-path assumption because `tools/winui/icons.py:496-500` accepts output overrides.

5. **P1.** Required generator refusals have no complete implementation or proof. Lines 490, 505-507. Path: an artist adds an unsupported operation, malformed code point or malformed alias while preparing a batch. Evidence: traced `tools/winui/icons.py:71-75,195-223` loads aliases through a dictionary and treats every remaining operation as a closing operation. The planned tests cover only selected faults. Require explicit operation validation, duplicate detection before dictionary conversion, named diagnostics and unchanged-output tests for every promised refusal.

6. **P2.** The packing baseline is invalidated before it is measured. Lines 499-501, 507. Path: the first build step adds four Regular glyphs at two grids before measuring the original 204 glyphs and 820 variants. Evidence: traced `ui/icon_data.c:2`, `tests/fixtures/test_icons.c:964-978,1081-1084`. The resulting set has 208 glyphs and 828 variants, and `--dump-all` requires an output path. Capture and preserve the original baseline before step 1 or pack first, then compare identical sets and measure the specified object.

7. **P2.** Lossy packing has no defined resolution when exact rendering fails. Lines 488, 501, 507. Path: existing cubic control points and diagonal endpoints are rounded during packing. Evidence: traced `ui/icon_data.c:7-12` contains coordinates such as `215476` that cannot be represented exactly at 1/1024 precision. `ui/icon.c:54-59` scales those coordinates directly, while `tests/test_ui.py:9080-9084` permits mean pixel error. Require a lossless representation or retained precision for affected paths, and make exact comparison a reproducible checkpoint that fails on changed pixels.

8. **P2.** The approved Backspace comparison specifies incompatible path representations. Lines 499, 504. Path: the existing approved drawing is exported through the supported cubic conversion. Evidence: traced `icons/source/approved/CalculatorBackspace.svg:1` contains quadratic commands, while `icons/regular/CalculatorBackspace.svg:1` contains cubic commands. `icons/README.md:43-45,58` requires conversion and records existing raster differences. Specify geometry equivalence after conversion and the required 1x, 2x and 64x comparisons for all five mappings at both grids.

9. **P2.** The final export can drift from the drawings and their declared styles. Lines 505, 508-510. Path: a later batch changes a drawing, adds a style or removes one without synchronising the manifest and SVG directory. Evidence: traced `tools/check_icons.py:76-84` checks membership in one direction, `tools/winui/icons.py:298-315` takes styles from the manifest, and `tests/test_ui.py:9061-9078` visits only compiled variants. Extend the scratch export comparison to every batch and final checkpoint, checking exact names, styles, both grids, SVG contents and obsolete files.

10. **P2.** RTL behaviour is underspecified for the expanded set. Lines 488, 506. Path: a new directional base glyph is used in RTL, or an explicitly mirrored glyph is flipped again. Evidence: traced `icons/source/export.py:10-41,58` uses a fixed mirror allowlist and `ui/icon.c:339` consumes that flag. Require classification of new directional glyphs, verification that explicitly mirrored entries have `mirror: false`, and rendered LTR/RTL tests covering both members at both grids.

11. **P2.** The final symbol count conflates drawings with code points. Lines 482, 488, 502, 508, 510. Path: the runner schedules outstanding drawings and updates compiled counts. Evidence: traced line 488 specifies 1,573 names, 1,574 code points and 204 completed names, leaving 1,369 distinct drawings before the four Backspace additions and 1,365 afterwards. `icons/legacy-aliases.json:2-14` also contains 13 existing aliases. Specify separate final counts for distinct glyphs, documented code points and total lookup entries, preserving the existing aliases.

12. **P2.** The checkpoint does not prove the artist reservation or complete batch handoff. Lines 484, 504, 506, 509, 513. Path: a batch records an arbitrary artist string or sends its adoption request only to Fonts. Evidence: traced `icons/README.md:43,46,71-74` requires Claude Opus provenance and adoption requests to every requesting program. The proposed artist test checks absence only, and the batch record requires only one message. Validate the required artist for new glyphs and record each recipient's adoption request against the green batch commit, including Calculator.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Planned: gap 1 in cce515653c97ca59fb5523862caf80aa433332df. Exact name to code point agreement with the committed list, with a swap test.
- Planned: gap 2 in cce515653c97ca59fb5523862caf80aa433332df. Fresh, validated Astra replies stored with a digest of the drawing.
- Planned: gap 3 in cce515653c97ca59fb5523862caf80aa433332df. Exceptions only from a table of final calls that names the review it answers.
- Planned: gap 4 in cce515653c97ca59fb5523862caf80aa433332df. Outputs built whole, replaced from temporary files, and recovery by running again; the output overrides are in the threat model.
- Planned: gap 5 in cce515653c97ca59fb5523862caf80aa433332df. Every promised refusal is an item with a planted fault and an unchanged output.
- Planned: gap 6 in cce515653c97ca59fb5523862caf80aa433332df. Packing comes first, against the dump taken from the 204 symbols and 820 variants.
- Planned: gap 7 in cce515653c97ca59fb5523862caf80aa433332df. The packed table is lossless, so the comparison is exact.
- Planned: gap 8 in cce515653c97ca59fb5523862caf80aa433332df. The approved comparison is stated after the exact cubic conversion, with measured limits at 1x, 2x and 64x.
- Planned: gap 9 in cce515653c97ca59fb5523862caf80aa433332df. The export is compared with the published files in both directions on every run.
- Planned: gap 10 in cce515653c97ca59fb5523862caf80aa433332df. Direction is classified for each symbol and rendered both ways.
- Planned: gap 11 in cce515653c97ca59fb5523862caf80aa433332df. Names, code points, aliases and lookup entries are counted apart.
- Planned: gap 12 in cce515653c97ca59fb5523862caf80aa433332df. The artist is checked by value and each recipient of a batch is recorded.
