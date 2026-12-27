/* Impossible UI: libFuzzer / ASan+UBSan harness for untrusted OpenType GSUB and GDEF tables. */
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "ui/font.h"
#include "ui/gsub.h"
#include "ui/shape_script.h"

static void *fuzz_alloc(void *ctx, size_t sz) { (void)ctx; return malloc(sz ? sz : 1u); }
static void *fuzz_realloc(void *ctx, void *p, size_t old_sz, size_t new_sz) {
    (void)ctx; (void)old_sz; return realloc(p, new_sz ? new_sz : 1u);
}
static void fuzz_free(void *ctx, void *p, size_t sz) { (void)ctx; (void)sz; free(p); }

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    if (!data || size < 16u || size > 4u * 1024u * 1024u) return 0;

    im_font font;
    if (!im_font_init(&font, data, size)) {
        /* Also test fuzzing raw GSUB/GDEF bytes injected into a minimal fake font header. */
        memset(&font, 0, sizeof(font));
        font.data = data;
        font.size = size;
        font.metrics.num_glyphs = 64u;
        font.metrics.units_per_em = 1000u;
        font.gsub_off = 0u;
        font.gsub_len = (uint32_t)size;
        font.gdef_off = 0u;
        font.gdef_len = (uint32_t)size;
    }

    im_allocator alloc = { fuzz_alloc, fuzz_realloc, fuzz_free, NULL };
    uint32_t script_tag = IM_OT_TAG('l', 'a', 't', 'n');
    uint32_t lang_tag = 0u;

    /* Derive a short glyph sequence from the tail of the input. */
    size_t n = (size >= 32u) ? 16u : (size / 2u);
    if (n == 0u) n = 1u;
    im_gsub_glyph items[16];
    uint16_t max_g = (font.metrics.num_glyphs > 0u) ? font.metrics.num_glyphs : 64u;
    for (size_t i = 0; i < n; ++i) {
        size_t idx0 = size - 1u - i;
        size_t idx1 = (idx0 > 0u) ? (idx0 - 1u) : 0u;
        uint16_t raw_g = (uint16_t)(((uint16_t)data[idx0] << 8) | (uint16_t)data[idx1]);
        uint16_t g = (uint16_t)(raw_g % max_g);
        items[i] = (im_gsub_glyph){ 0 };
        items[i].glyph_id = g;
        items[i].forms = data[idx1] & 15u; /* a joined letter, of any form or of several */
        items[i].ligature_components = 1u;
        items[i].byte_offset = (uint32_t)i;
        items[i].byte_len = 1u;
        items[i].run_index = 0u;
        items[i].flags = 0u;
    }

    im_opentype_feature feats[3] = {
        { IM_OT_TAG('t', 'n', 'u', 'm'), (uint32_t)(data[0] & 3u) },
        { IM_OT_TAG('s', 'a', 'l', 't'), (uint32_t)(data[1] & 3u) },
        { IM_OT_TAG('a', 'a', 'l', 't'), 1u + (uint32_t)((size > 2u ? data[2] : 0u) & 3u) },
    };

    im_gsub_buffer buf;
    if (im_gsub_buffer_init_from_glyphs(&buf, alloc, items, n)) {
        (void)im_gsub_shape(&font, script_tag, lang_tag, feats, 3u, alloc, &buf);
        for (size_t i = 0; i < buf.count && i < 8u; ++i) {
            (void)im_gdef_glyph_class(&font, buf.items[i].glyph_id);
            im_fixed cx = 0;
            (void)im_gsub_ligature_caret_x(&font, buf.items[i].glyph_id, 16 * IM_ONE,
                                           16 * IM_ONE, 1u, 2u, &cx);
        }
        im_gsub_buffer_destroy(&buf, alloc);
    }

    /* The same bytes as the characters of a script that is written in syllables, by each shaper. */
    static const uint32_t blocks[] = { 0x0900u, 0x0980u, 0x0B80u, 0x0D00u, 0x0E00u, 0x0F00u, 0x1000u, 0x1780u, 0xA980u, 0x11000u };
    const uint32_t block = blocks[data[size / 2u] % (sizeof(blocks) / sizeof(blocks[0]))];
    im_script_char chars[32];
    const size_t letters = size < 32u ? size : 32u;
    for (size_t i = 0; i < letters; ++i) {
        const uint8_t b = data[size - 1u - i];
        chars[i] = (im_script_char){ .cp = b < 0x80u ? block + b : b < 0xA0u ? 0x200Cu + (b & 1u) : 0x25CCu, .byte_offset = (uint32_t)i, .byte_len = 1u };
    }
    const uint32_t script = im_script_of_syllables(block + 0x15u);
    const im_script_shaper *shaper = im_script_shaper_of(script);
    im_gsub_buffer made;
    if (shaper && im_script_prepare(shaper, script, &font, alloc, chars, letters, &made)) {
        (void)im_gsub_shape_script(&font, shaper, script, lang_tag, feats, 3u, alloc, &made);
        im_gsub_buffer_destroy(&made, alloc);
    }
    return 0;
}
