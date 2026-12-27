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
    { IM_OT_TAG('s', 'i', 'n', 'h'), 0u, &im_shaper_universal },
    { IM_OT_TAG('t', 'i', 'b', 't'), 0u, &im_shaper_universal },
    { IM_OT_TAG('j', 'a', 'v', 'a'), 0u, &im_shaper_universal },
    { IM_OT_TAG('m', 't', 'e', 'i'), 0u, &im_shaper_universal },
    { IM_OT_TAG('c', 'a', 'k', 'm'), 0u, &im_shaper_universal },
    { IM_OT_TAG('b', 'u', 'g', 'i'), 0u, &im_shaper_universal },
    { IM_OT_TAG('t', 'a', 'l', 'e'), 0u, &im_shaper_universal },
    { IM_OT_TAG('t', 'a', 'l', 'u'), 0u, &im_shaper_universal },
    { IM_OT_TAG('b', 'r', 'a', 'h'), 0u, &im_shaper_universal },
    { IM_OT_TAG('k', 'h', 'a', 'r'), 0u, &im_shaper_universal },
};

static const script_row *row_of(uint32_t script) {
    for (size_t i = 0u; i < sizeof(script_rows) / sizeof(script_rows[0]); ++i) if (script_rows[i].script == script) return &script_rows[i];
    return NULL;
}

const im_script_shaper *im_script_shaper_of(uint32_t script) {
    const script_row *row = row_of(script);
    return row ? row->shaper : NULL;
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
    for (size_t at = 0u; at < n;) {
        bool broken = false;
        size_t length = shaper->syllable(read + at, n - at, &broken);
        if (length == 0u || length > n - at) length = 1u;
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
