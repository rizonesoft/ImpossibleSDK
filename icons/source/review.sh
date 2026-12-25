#!/bin/bash
# review.sh <out.json> <name> <card.png> <meaning> [<name> <card.png> <meaning> ...]
# One read-only Astra review of one or more glyph cards. Model and effort come from ~/.codex/config.toml.
# One card is answered by one verdict, several by {"reviews":[...]} with one verdict for each name.
out="$1"; shift
names=(); images=(); listed=""; folder="$(dirname "$2")"
while (($# >= 3)); do
  names+=("$1"); images+=(-i "$2")
  listed+="
${#names[@]}. \"$1\" (meaning: $3)"
  meaning="$3"; shift 3
done

role="You are the art director for Impossible Symbols, a one-colour UI icon font replacing Segoe Fluent Icons, held to a bar above Windows 11."
layout="Each row is one style (regular = outline; filled = selected state, same silhouette; accent = one part in the accent colour). Each row shows: the vector outline on the 16-unit grid (blue lines mark the 1..15 live area), the real 16 px pixels magnified on a pixel grid, the real 20 px pixels magnified, and true size on light and dark."
rules="Rules: 1-unit strokes; straight edges on whole pixels at both sizes (crisp, no half-pixel blur); curves smooth (never visibly segmented); the longer side fills the live area (1..15, 1..19 at 20 px) unless the glyph is a deliberately small one; centred unless the metaphor is asymmetric by nature; separate parts keep at least 1 px clear between them, and where one part sits in front of another the back part is cut back by a 1 px gap; enclosed counters at least 2 px; corners 1 unit radius on containers, round line ends; the metaphor must read instantly at 16 px; no distortion; Filled must keep the same silhouette with inner details knocked out cleanly; Accent colours only the one part that names the action.

Arrowheads get extra scrutiny (the owner rejected the last set for distorted heads): every head is an open 90-degree chevron whose two arms are equal, run at exactly 45 degrees through pixel centres (axis-aligned arms for a diagonal arrow), meet in a single solid tip pixel, and sit square on the shaft or on the straight run that ends a curved arrow; a head that blurs into a curve, is lopsided, is too small to read at 16 px, or crowds another part is a defect. Every stroke end, on arrows, chevrons, crosses and ticks alike, must ink its last pixel fully: a grey or frayed end pixel is a defect. Fixed decisions, not defects: on an even grid a 1 px stroke cannot sit on the true centre, so a glyph built on one centre stroke (Add, arrows, the hamburger) is drawn symmetric about the pixel row and column just above and left of centre (7.5 at 16 px, 9.5 at 20 px), and the same holds for chevrons, whose apex is a single 1 px point: their margins differ by 1 px on the axis through the apex, by design; and a round cap on a 1 px stroke renders as a square pixel end, which is expected. A circle passes through few pixel centres, so where a curve's free end cannot land on one, a single part-inked end pixel on a curve is expected: judge the curve's smoothness and its end's placement instead; straight and 45-degree ends must still be solid. A 2 px diagonal (the Bold glyphs, the status X and tick) cannot be pixel-exact on an even grid: judge those for shape, weight and symmetry, not for grey edge pixels. The card shows exactly the styles the glyph has; a glyph with no selected state has no Filled row, and that is not a defect. Judge strictly, as a senior icon designer would."
ship="PASS only if you would ship it unchanged."
if ((${#names[@]} == 1)); then
  prompt="${role} Review ONE glyph, \"${names[0]}\" (meaning: ${meaning}), from the attached card. ${layout}

${rules} Reply with JSON only: {\"verdict\":\"PASS\" or \"FIX\",\"defects\":[\"each concrete problem, saying which part, which size and style, and what to change\"]}. ${ship}"
else
  prompt="${role} Review ${#names[@]} glyphs, one card each. The cards are attached in the order of this list, and each card names its glyph at the top left:${listed}

Judge every card on its own, against the rules below and never against the other cards: they are unrelated reviews that share one message, so give each the full attention of a review on its own, and neither raise nor lower the bar for one because of another. On every card: ${layout}

${rules} Reply with JSON only: {\"reviews\":[{\"name\":\"the glyph\",\"verdict\":\"PASS\" or \"FIX\",\"defects\":[\"each concrete problem, saying which part, which size and style, and what to change\"]}]}, with exactly one object for each name in the list, in the order given. ${ship}"
fi
# A picture review needs no MCP server, and a required one that is slow to start fails the whole call: turn each off for this call.
off=()
while read -r server; do off+=(-c "mcp_servers.${server}.enabled=false"); done < <(
  grep -oE '^\[mcp_servers\.[A-Za-z0-9_-]+\]' "${CODEX_HOME:-$HOME/.codex}/config.toml" 2>/dev/null | sed -E 's/^\[mcp_servers\.(.*)\]$/\1/')
codex exec "${off[@]}" -s read-only --skip-git-repo-check -C "$folder" "${images[@]}" -o "$out" "$prompt" > "${out%.json}.log" 2>&1 < /dev/null
