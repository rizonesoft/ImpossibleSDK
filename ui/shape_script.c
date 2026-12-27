/* Impossible UI: what the shapers of scripts that are written in syllables share. */
#include "shape_script.h"
#include "../parts/unicode/unicode.h"

typedef struct script_row { uint32_t script, newer; const im_script_shaper *shaper; } script_row;

static const script_row script_rows[] = {
    { IM_OT_TAG('d', 'e', 'v', 'a'), IM_OT_TAG('d', 'e', 'v', '2'), &im_shaper_indic },
    { IM_OT_TAG('b', 'e', 'n', 'g'), IM_OT_TAG('b', 'n', 'g', '2'), &im_shaper_indic },
    { IM_OT_TAG('g', 'u', 'r', 'u'), IM_OT_TAG('g', 'u', 'r', '2'), &im_shaper_indic },
    { IM_OT_TAG('g', 'u', 'j', 'r'), IM_OT_TAG('g', 'j', 'r', '2'), &im_shaper_indic },
    { IM_OT_TAG('o', 'r', 'y', 'a'), IM_OT_TAG('o', 'r', 'y', '2'), &im_shaper_indic },
    { IM_OT_TAG('t', 'a', 'm', 'l'), IM_OT_TAG('t', 'm', 'l', '2'), &im_shaper_indic },
    { IM_OT_TAG('t', 'e', 'l', 'u'), IM_OT_TAG('t', 'e', 'l', '2'), &im_shaper_indic },
    { IM_OT_TAG('k', 'n', 'd', 'a'), IM_OT_TAG('k', 'n', 'd', '2'), &im_shaper_indic },
    { IM_OT_TAG('m', 'l', 'y', 'm'), IM_OT_TAG('m', 'l', 'm', '2'), &im_shaper_indic },
    { IM_OT_TAG('t', 'h', 'a', 'i'), 0u, &im_shaper_thai },
    { IM_OT_TAG('l', 'a', 'o', ' '), 0u, &im_shaper_thai },
    { IM_OT_TAG('k', 'h', 'm', 'r'), 0u, &im_shaper_khmer },
    { IM_OT_TAG('m', 'y', 'm', 'r'), IM_OT_TAG('m', 'y', 'm', '2'), &im_shaper_myanmar },
};

static const script_row *row_of(uint32_t script) {
    for (size_t i = 0u; i < sizeof(script_rows) / sizeof(script_rows[0]); ++i) if (script_rows[i].script == script) return &script_rows[i];
    return NULL;
}

/* The blocks of Unicode whose scripts are written in syllables, in order. A script that is not in script_rows goes by the universal rules. */
static const struct { uint32_t first, last, script; } script_blocks[] = {
    { 0x0900u, 0x0963u, IM_OT_TAG('d', 'e', 'v', 'a') }, { 0x0966u, 0x097Fu, IM_OT_TAG('d', 'e', 'v', 'a') },
    { 0x0980u, 0x09FFu, IM_OT_TAG('b', 'e', 'n', 'g') }, { 0x0A00u, 0x0A7Fu, IM_OT_TAG('g', 'u', 'r', 'u') },
    { 0x0A80u, 0x0AFFu, IM_OT_TAG('g', 'u', 'j', 'r') }, { 0x0B00u, 0x0B7Fu, IM_OT_TAG('o', 'r', 'y', 'a') },
    { 0x0B80u, 0x0BFFu, IM_OT_TAG('t', 'a', 'm', 'l') }, { 0x0C00u, 0x0C7Fu, IM_OT_TAG('t', 'e', 'l', 'u') },
    { 0x0C80u, 0x0CFFu, IM_OT_TAG('k', 'n', 'd', 'a') }, { 0x0D00u, 0x0D7Fu, IM_OT_TAG('m', 'l', 'y', 'm') },
    { 0x0D80u, 0x0DFFu, IM_OT_TAG('s', 'i', 'n', 'h') }, { 0x0E00u, 0x0E7Fu, IM_OT_TAG('t', 'h', 'a', 'i') },
    { 0x0E80u, 0x0EFFu, IM_OT_TAG('l', 'a', 'o', ' ') }, { 0x0F00u, 0x0FFFu, IM_OT_TAG('t', 'i', 'b', 't') },
    { 0x1000u, 0x109Fu, IM_OT_TAG('m', 'y', 'm', 'r') }, { 0x1700u, 0x171Fu, IM_OT_TAG('t', 'g', 'l', 'g') },
    { 0x1720u, 0x173Fu, IM_OT_TAG('h', 'a', 'n', 'o') }, { 0x1740u, 0x175Fu, IM_OT_TAG('b', 'u', 'h', 'd') },
    { 0x1760u, 0x177Fu, IM_OT_TAG('t', 'a', 'g', 'b') }, { 0x1780u, 0x17FFu, IM_OT_TAG('k', 'h', 'm', 'r') },
    { 0x1900u, 0x194Fu, IM_OT_TAG('l', 'i', 'm', 'b') }, { 0x1950u, 0x197Fu, IM_OT_TAG('t', 'a', 'l', 'e') },
    { 0x1980u, 0x19DFu, IM_OT_TAG('t', 'a', 'l', 'u') }, { 0x1A00u, 0x1A1Fu, IM_OT_TAG('b', 'u', 'g', 'i') },
    { 0x1A20u, 0x1AAFu, IM_OT_TAG('l', 'a', 'n', 'a') }, { 0x1B00u, 0x1B7Fu, IM_OT_TAG('b', 'a', 'l', 'i') },
    { 0x1B80u, 0x1BBFu, IM_OT_TAG('s', 'u', 'n', 'd') }, { 0x1BC0u, 0x1BFFu, IM_OT_TAG('b', 'a', 't', 'k') },
    { 0x1C00u, 0x1C4Fu, IM_OT_TAG('l', 'e', 'p', 'c') }, { 0x1CC0u, 0x1CCFu, IM_OT_TAG('s', 'u', 'n', 'd') },
    { 0xA800u, 0xA82Fu, IM_OT_TAG('s', 'y', 'l', 'o') }, { 0xA880u, 0xA8DFu, IM_OT_TAG('s', 'a', 'u', 'r') },
    { 0xA8E0u, 0xA8FFu, IM_OT_TAG('d', 'e', 'v', 'a') }, { 0xA930u, 0xA95Fu, IM_OT_TAG('r', 'j', 'n', 'g') },
    { 0xA980u, 0xA9DFu, IM_OT_TAG('j', 'a', 'v', 'a') }, { 0xA9E0u, 0xA9FFu, IM_OT_TAG('m', 'y', 'm', 'r') },
    { 0xAA00u, 0xAA5Fu, IM_OT_TAG('c', 'h', 'a', 'm') }, { 0xAA60u, 0xAA7Fu, IM_OT_TAG('m', 'y', 'm', 'r') },
    { 0xAA80u, 0xAADFu, IM_OT_TAG('t', 'a', 'v', 't') }, { 0xAAE0u, 0xAAFFu, IM_OT_TAG('m', 't', 'e', 'i') },
    { 0xABC0u, 0xABFFu, IM_OT_TAG('m', 't', 'e', 'i') }, { 0x10A00u, 0x10A5Fu, IM_OT_TAG('k', 'h', 'a', 'r') },
    { 0x11000u, 0x1107Fu, IM_OT_TAG('b', 'r', 'a', 'h') }, { 0x11080u, 0x110CFu, IM_OT_TAG('k', 't', 'h', 'i') },
    { 0x11100u, 0x1114Fu, IM_OT_TAG('c', 'a', 'k', 'm') }, { 0x11150u, 0x1117Fu, IM_OT_TAG('m', 'a', 'h', 'j') },
    { 0x11180u, 0x111DFu, IM_OT_TAG('s', 'h', 'r', 'd') }, { 0x11200u, 0x1124Fu, IM_OT_TAG('k', 'h', 'o', 'j') },
    { 0x11280u, 0x112AFu, IM_OT_TAG('m', 'u', 'l', 't') }, { 0x112B0u, 0x112FFu, IM_OT_TAG('s', 'i', 'n', 'd') },
    { 0x11300u, 0x1137Fu, IM_OT_TAG('g', 'r', 'a', 'n') }, { 0x11380u, 0x113FFu, IM_OT_TAG('t', 'u', 't', 'g') },
    { 0x11400u, 0x1147Fu, IM_OT_TAG('n', 'e', 'w', 'a') },
    { 0x11480u, 0x114DFu, IM_OT_TAG('t', 'i', 'r', 'h') }, { 0x11580u, 0x115FFu, IM_OT_TAG('s', 'i', 'd', 'd') },
    { 0x11600u, 0x1165Fu, IM_OT_TAG('m', 'o', 'd', 'i') }, { 0x11680u, 0x116CFu, IM_OT_TAG('t', 'a', 'k', 'r') },
    { 0x11700u, 0x1174Fu, IM_OT_TAG('a', 'h', 'o', 'm') }, { 0x11800u, 0x1184Fu, IM_OT_TAG('d', 'o', 'g', 'r') },
    { 0x11900u, 0x1195Fu, IM_OT_TAG('d', 'i', 'a', 'k') }, { 0x11A00u, 0x11A4Fu, IM_OT_TAG('z', 'a', 'n', 'b') },
    { 0x11A50u, 0x11AAFu, IM_OT_TAG('s', 'o', 'y', 'o') }, { 0x11C00u, 0x11C6Fu, IM_OT_TAG('b', 'h', 'k', 's') },
    { 0x11C70u, 0x11CBFu, IM_OT_TAG('m', 'a', 'r', 'c') }, { 0x11D00u, 0x11D5Fu, IM_OT_TAG('g', 'o', 'n', 'm') },
    { 0x11D60u, 0x11DAFu, IM_OT_TAG('g', 'o', 'n', 'g') }, { 0x11EE0u, 0x11EFFu, IM_OT_TAG('m', 'a', 'k', 'a') },
    { 0x11F00u, 0x11F5Fu, IM_OT_TAG('k', 'a', 'w', 'i') }, { 0x16100u, 0x1613Fu, IM_OT_TAG('g', 'u', 'k', 'h') },
    { 0x16D40u, 0x16D7Fu, IM_OT_TAG('k', 'r', 'a', 'i') },
};

uint32_t im_script_of_syllables(uint32_t cp) {
    size_t lo = 0u, hi = sizeof(script_blocks) / sizeof(script_blocks[0]);
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2u;
        if (script_blocks[mid].last < cp) lo = mid + 1u;
        else hi = mid;
    }
    return lo < sizeof(script_blocks) / sizeof(script_blocks[0]) && script_blocks[lo].first <= cp ? script_blocks[lo].script : 0u;
}

const im_script_shaper *im_script_shaper_of(uint32_t script) {
    const script_row *row = row_of(script);
    if (row) return row->shaper;
    for (size_t i = 0u; i < sizeof(script_blocks) / sizeof(script_blocks[0]); ++i) if (script_blocks[i].script == script) return &im_shaper_universal;
    return NULL;
}

uint32_t im_script_new_tag(uint32_t script) {
    const script_row *row = row_of(script);
    return row ? row->newer : 0u;
}

size_t im_script_syllable_end(const im_gsub_buffer *buf, size_t start) {
    size_t end = start + 1u;
    while (end < buf->count && buf->items[end].syllable == buf->items[start].syllable) ++end;
    return end < buf->count ? end : buf->count;
}

void im_script_join(im_gsub_buffer *buf, size_t start, size_t end) {
    if (end > buf->count) end = buf->count;
    if (start + 1u >= end) return;
    im_gsub_glyph *g = buf->items;
    /* Glyphs that already share a place with one at the edge come along. */
    while (start > 0u && g[start - 1u].byte_offset == g[start].byte_offset) --start;
    while (end < buf->count && g[end].byte_offset == g[end - 1u].byte_offset) ++end;
    uint32_t first = g[start].byte_offset, last = first + g[start].byte_len, flags = g[start].flags;
    for (size_t i = start + 1u; i < end; ++i) {
        if (g[i].byte_offset < first) {
            first = g[i].byte_offset;
            flags = g[i].flags;
        }
        if (g[i].byte_offset + g[i].byte_len > last) last = g[i].byte_offset + g[i].byte_len;
    }
    for (size_t i = start; i < end; ++i) {
        g[i].byte_offset = first;
        g[i].byte_len = last - first;
        g[i].flags = flags;
    }
}

void im_script_join_syllables(im_gsub_buffer *buf, uint8_t own) {
    for (size_t start = 0u; start < buf->count;) {
        const size_t end = im_script_syllable_end(buf, start);
        size_t to = start + 1u;
        while (to < end && (own == 0u || buf->items[to].place != own)) ++to;
        im_script_join(buf, start, to);
        start = to;
    }
}

void im_script_move(im_gsub_buffer *buf, size_t from, size_t to) {
    im_gsub_glyph moved = buf->items[from];
    for (; from < to; ++from) buf->items[from] = buf->items[from + 1u];
    for (; from > to; --from) buf->items[from] = buf->items[from - 1u];
    buf->items[to] = moved;
}

/* The vowel signs that stand on two sides of their letter, and their two parts: Unicode's own, and those of Khmer, which Unicode has only
   in words. A part may be one of the table again. Sorted, and checked against the pinned UnicodeData.txt by tests/test_syllables.py. */
static const struct { uint32_t sign, first, second; } split_signs[] = {
    { 0x09CBu, 0x09C7u, 0x09BEu }, { 0x09CCu, 0x09C7u, 0x09D7u }, { 0x0B48u, 0x0B47u, 0x0B56u }, { 0x0B4Bu, 0x0B47u, 0x0B3Eu },
    { 0x0B4Cu, 0x0B47u, 0x0B57u }, { 0x0BCAu, 0x0BC6u, 0x0BBEu }, { 0x0BCBu, 0x0BC7u, 0x0BBEu }, { 0x0BCCu, 0x0BC6u, 0x0BD7u },
    { 0x0C48u, 0x0C46u, 0x0C56u }, { 0x0CC0u, 0x0CBFu, 0x0CD5u }, { 0x0CC7u, 0x0CC6u, 0x0CD5u }, { 0x0CC8u, 0x0CC6u, 0x0CD6u },
    { 0x0CCAu, 0x0CC6u, 0x0CC2u }, { 0x0CCBu, 0x0CCAu, 0x0CD5u }, { 0x0D4Au, 0x0D46u, 0x0D3Eu }, { 0x0D4Bu, 0x0D47u, 0x0D3Eu },
    { 0x0D4Cu, 0x0D46u, 0x0D57u }, { 0x0DDAu, 0x0DD9u, 0x0DCAu }, { 0x0DDCu, 0x0DD9u, 0x0DCFu }, { 0x0DDDu, 0x0DDCu, 0x0DCAu },
    { 0x0DDEu, 0x0DD9u, 0x0DDFu }, { 0x0E33u, 0x0E4Du, 0x0E32u }, { 0x0EB3u, 0x0ECDu, 0x0EB2u }, { 0x0F73u, 0x0F71u, 0x0F72u }, { 0x0F75u, 0x0F71u, 0x0F74u }, { 0x0F76u, 0x0FB2u, 0x0F80u },
    { 0x0F78u, 0x0FB3u, 0x0F80u }, { 0x0F81u, 0x0F71u, 0x0F80u }, { 0x17BEu, 0x17C1u, 0x17BEu }, { 0x17BFu, 0x17C1u, 0x17BFu },
    { 0x17C0u, 0x17C1u, 0x17C0u }, { 0x17C4u, 0x17C1u, 0x17C4u }, { 0x17C5u, 0x17C1u, 0x17C5u }, { 0x1B3Bu, 0x1B3Au, 0x1B35u },
    { 0x1B3Du, 0x1B3Cu, 0x1B35u }, { 0x1B40u, 0x1B3Eu, 0x1B35u }, { 0x1B41u, 0x1B3Fu, 0x1B35u }, { 0x1B43u, 0x1B42u, 0x1B35u },
    { 0x1112Eu, 0x11131u, 0x11127u }, { 0x1112Fu, 0x11132u, 0x11127u }, { 0x1134Bu, 0x11347u, 0x1133Eu }, { 0x1134Cu, 0x11347u, 0x11357u },
    { 0x113C5u, 0x113C2u, 0x113C2u }, { 0x113C7u, 0x113C2u, 0x113B8u }, { 0x113C8u, 0x113C2u, 0x113C9u }, { 0x114BBu, 0x114B9u, 0x114BAu },
    { 0x114BCu, 0x114B9u, 0x114B0u }, { 0x114BEu, 0x114B9u, 0x114BDu }, { 0x115BAu, 0x115B8u, 0x115AFu }, { 0x115BBu, 0x115B9u, 0x115AFu },
    { 0x11938u, 0x11935u, 0x11930u }, { 0x16121u, 0x1611Eu, 0x1611Eu }, { 0x16122u, 0x1611Eu, 0x16129u }, { 0x16123u, 0x1611Eu, 0x1611Fu },
    { 0x16124u, 0x16129u, 0x1611Fu }, { 0x16125u, 0x1611Eu, 0x16120u }, { 0x16126u, 0x16121u, 0x1611Fu }, { 0x16127u, 0x16122u, 0x1611Fu },
    { 0x16128u, 0x16121u, 0x16120u }, { 0x16D68u, 0x16D67u, 0x16D67u }, { 0x16D69u, 0x16D63u, 0x16D67u }, { 0x16D6Au, 0x16D69u, 0x16D67u },
};

/* The parts of such a sign, or the character itself. Returns how many there are, at most 3. */
static size_t parts_of(uint32_t cp, uint32_t parts[3]) {
    size_t count = 1u;
    parts[0] = cp;
    while (count < 3u) {
        size_t lo = 0u, hi = sizeof(split_signs) / sizeof(split_signs[0]);
        while (lo < hi) {
            size_t mid = lo + (hi - lo) / 2u;
            if (split_signs[mid].sign < parts[0]) lo = mid + 1u;
            else hi = mid;
        }
        if (lo == sizeof(split_signs) / sizeof(split_signs[0]) || split_signs[lo].sign != parts[0]) break;
        if (count == 2u) parts[2] = parts[1];
        parts[1] = split_signs[lo].second;
        parts[0] = split_signs[lo].first;
        ++count;
    }
    return count;
}

/* No word of any script comes near it. A letter with thousands of signs is cut here, since each sign may move past all that stand before it. */
enum { MOST_IN_A_SYLLABLE = 128 };

bool im_script_prepare(const im_script_shaper *shaper, uint32_t script, const im_font *font, im_allocator alloc,
                       const im_script_char *chars, size_t count, im_gsub_buffer *out) {
    size_t total = 0u;
    for (size_t i = 0u; i < count; ++i) {
        uint32_t parts[3];
        total += parts_of(chars[i].cp, parts);
    }
    /* Each syllable may need a circle, and a syllable has at least one glyph. */
    im_gsub_glyph *all = (im_gsub_glyph *)alloc.alloc(alloc.ctx, total * 2u * sizeof(im_gsub_glyph));
    if (!all) return false;
    im_gsub_glyph *read = all + total; /* the glyphs begin in the second half and are written to the front with their circles */
    size_t n = 0u;
    for (size_t i = 0u; i < count; ++i) {
        uint32_t parts[3];
        size_t split = parts_of(chars[i].cp, parts);
        bool whole = false;
        for (size_t k = 0u; k < split; ++k) whole |= split > 1u && im_font_glyph_index(font, parts[k]) == 0u;
        if (whole) { /* the font lacks a part: the sign stays as it was written */
            split = 1u;
            parts[0] = chars[i].cp;
        }
        for (size_t k = 0u; k < split; ++k) {
            read[n] = (im_gsub_glyph){ .glyph_id = im_font_glyph_index(font, parts[k]), .ligature_components = 1u, .byte_offset = chars[i].byte_offset,
                                       .byte_len = chars[i].byte_len, .run_index = chars[i].run_index, .flags = chars[i].flags };
            shaper->classify(script, parts[k], &read[n].kind, &read[n].place);
            ++n;
        }
    }
    const uint16_t circle = im_font_glyph_index(font, 0x25CCu);
    size_t made = 0u;
    uint8_t serial = 0u;
    bool cut = false; /* what follows belongs to the letter before it and needs no circle */
    for (size_t at = 0u; at < n;) {
        bool broken = false;
        const size_t seen = n - at < MOST_IN_A_SYLLABLE ? n - at : MOST_IN_A_SYLLABLE;
        size_t length = shaper->syllable(read + at, seen, &broken);
        if (length == 0u || length > seen) length = 1u;
        broken = broken && !cut;
        cut = length == MOST_IN_A_SYLLABLE;
        serial = (uint8_t)(serial == 255u ? 1u : serial + 1u);
        const size_t end = at + length;
        if (broken && circle != 0u) {
            while (shaper->repha != 0u && at < end && read[at].kind == shaper->repha) {
                all[made] = read[at++];
                all[made++].syllable = serial;
            }
            const im_gsub_glyph *beside = &read[at < end ? at : end - 1u];
            im_gsub_glyph added = { .glyph_id = circle, .ligature_components = 1u, .byte_offset = beside->byte_offset, .byte_len = beside->byte_len,
                                    .run_index = beside->run_index, .flags = beside->flags, .kind = shaper->circle, .syllable = serial };
            uint8_t place = 0u, kind = 0u;
            shaper->classify(script, 0x25CCu, &kind, &place);
            added.place = place;
            all[made++] = added;
        }
        for (; at < end; ++at) {
            all[made] = read[at];
            all[made++].syllable = serial;
        }
    }
    bool ok = im_gsub_buffer_init_from_glyphs(out, alloc, all, made);
    alloc.free(alloc.ctx, all, total * 2u * sizeof(im_gsub_glyph));
    return ok;
}
