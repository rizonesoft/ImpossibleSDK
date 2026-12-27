/* Impossible UI: portable OpenType GSUB glyph substitution and GDEF ligature carets. Portable. */
#include "gsub.h"
#include "shape_script.h"
#include "shape_joining.h"

/* ---- Freestanding helpers (no libc, no OS, no float) ---- */

static void zero_mem(void *p, size_t n) {
    uint8_t *b = (uint8_t *)p;
    for (size_t i = 0u; i < n; i++) b[i] = 0u;
}

static void copy_mem(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0u; i < n; i++) d[i] = s[i];
}

static void move_mem(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    if (d < s) {
        for (size_t i = 0u; i < n; i++) d[i] = s[i];
    } else if (d > s) {
        for (size_t i = n; i > 0u; i--) d[i - 1u] = s[i - 1u];
    }
}

static bool rd_u16(const uint8_t *d, size_t end, size_t off, uint16_t *out) {
    if (off > end || end - off < 2u) return false;
    *out = (uint16_t)(((uint16_t)d[off] << 8) | (uint16_t)d[off + 1u]);
    return true;
}

static bool rd_i16(const uint8_t *d, size_t end, size_t off, int16_t *out) {
    uint16_t v = 0u;
    if (!rd_u16(d, end, off, &v)) return false;
    *out = (int16_t)v;
    return true;
}

static bool rd_u32(const uint8_t *d, size_t end, size_t off, uint32_t *out) {
    if (off > end || end - off < 4u) return false;
    *out = ((uint32_t)d[off] << 24) | ((uint32_t)d[off + 1u] << 16) |
           ((uint32_t)d[off + 2u] << 8) | (uint32_t)d[off + 3u];
    return true;
}

static bool add_off16(size_t base, uint16_t rel, size_t end, size_t *out) {
    if (rel == 0u || base > end || (size_t)rel > end - base) return false;
    *out = base + (size_t)rel;
    return true;
}

static bool add_off32(size_t base, uint32_t rel, size_t end, size_t *out) {
    if (rel == 0u || base > end || (size_t)rel > end - base) return false;
    *out = base + (size_t)rel;
    return true;
}

/* ---- Buffer management ---- */

void im_gsub_buffer_destroy(im_gsub_buffer *buf, im_allocator alloc) {
    if (!buf) return;
    if (buf->items && buf->capacity > 0u && alloc.free) {
        alloc.free(alloc.ctx, buf->items, buf->capacity * sizeof(im_gsub_glyph));
    }
    zero_mem(buf, sizeof(*buf));
}

static bool buf_reserve(im_gsub_buffer *buf, im_allocator alloc, size_t need) {
    if (!buf || !alloc.alloc || !alloc.free) return false;
    if (need <= buf->capacity) return true;
    size_t cap = buf->capacity ? buf->capacity : 16u;
    while (cap < need) {
        if (cap > ((size_t)-1) / (2u * sizeof(im_gsub_glyph))) return false;
        cap *= 2u;
    }
    im_gsub_glyph *next = NULL;
    if (buf->items && alloc.realloc) {
        next = (im_gsub_glyph *)alloc.realloc(alloc.ctx, buf->items,
                                              buf->capacity * sizeof(im_gsub_glyph),
                                              cap * sizeof(im_gsub_glyph));
        if (!next) return false;
    } else {
        next = (im_gsub_glyph *)alloc.alloc(alloc.ctx, cap * sizeof(im_gsub_glyph));
        if (!next) return false;
        if (buf->items && buf->count > 0u) {
            copy_mem(next, buf->items, buf->count * sizeof(im_gsub_glyph));
        }
        if (buf->items) {
            alloc.free(alloc.ctx, buf->items, buf->capacity * sizeof(im_gsub_glyph));
        }
    }
    buf->items = next;
    buf->capacity = cap;
    return true;
}

bool im_gsub_buffer_init_from_glyphs(im_gsub_buffer *buf, im_allocator alloc,
                                     const im_gsub_glyph *items, size_t count) {
    if (!buf) return false;
    zero_mem(buf, sizeof(*buf));
    if (count == 0u) return true;
    if (!items) return false;
    if (!buf_reserve(buf, alloc, count)) return false;
    copy_mem(buf->items, items, count * sizeof(im_gsub_glyph));
    for (size_t i = 0u; i < count; i++) {
        if (buf->items[i].ligature_components == 0u) {
            buf->items[i].ligature_components = 1u;
        }
    }
    buf->count = count;
    return true;
}

/* ---- OpenType Coverage & ClassDef ---- */

static int32_t coverage_index(const uint8_t *d, size_t end, size_t cov_off, uint16_t gid) {
    uint16_t fmt = 0u, cnt = 0u;
    if (!rd_u16(d, end, cov_off, &fmt) || !rd_u16(d, end, cov_off + 2u, &cnt)) return -1;
    if (fmt == 1u) {
        size_t lo = 0u, hi = cnt;
        while (lo < hi) {
            size_t mid = lo + (hi - lo) / 2u;
            uint16_t g = 0u;
            if (!rd_u16(d, end, cov_off + 4u + mid * 2u, &g)) return -1;
            if (g == gid) return (int32_t)mid;
            if (g < gid) lo = mid + 1u;
            else hi = mid;
        }
        return -1;
    }
    if (fmt == 2u) {
        size_t lo = 0u, hi = cnt;
        while (lo < hi) {
            size_t mid = lo + (hi - lo) / 2u;
            size_t roff = cov_off + 4u + mid * 6u;
            uint16_t s = 0u, e = 0u, start_idx = 0u;
            if (!rd_u16(d, end, roff, &s) || !rd_u16(d, end, roff + 2u, &e) ||
                !rd_u16(d, end, roff + 4u, &start_idx)) return -1;
            if (gid < s) hi = mid;
            else if (gid > e) lo = mid + 1u;
            else return (int32_t)((uint32_t)start_idx + (uint32_t)(gid - s));
        }
        return -1;
    }
    return -1;
}

static uint16_t class_def_lookup(const uint8_t *d, size_t end, size_t cd_off, uint16_t gid) {
    uint16_t fmt = 0u;
    if (!rd_u16(d, end, cd_off, &fmt)) return 0u;
    if (fmt == 1u) {
        uint16_t start_g = 0u, cnt = 0u;
        if (!rd_u16(d, end, cd_off + 2u, &start_g) || !rd_u16(d, end, cd_off + 4u, &cnt)) return 0u;
        if (gid < start_g) return 0u;
        uint32_t idx = (uint32_t)(gid - start_g);
        if (idx >= cnt) return 0u;
        uint16_t cls = 0u;
        if (!rd_u16(d, end, cd_off + 6u + (size_t)idx * 2u, &cls)) return 0u;
        return cls;
    }
    if (fmt == 2u) {
        uint16_t cnt = 0u;
        if (!rd_u16(d, end, cd_off + 2u, &cnt)) return 0u;
        size_t lo = 0u, hi = cnt;
        while (lo < hi) {
            size_t mid = lo + (hi - lo) / 2u;
            size_t roff = cd_off + 4u + mid * 6u;
            uint16_t s = 0u, e = 0u, cls = 0u;
            if (!rd_u16(d, end, roff, &s) || !rd_u16(d, end, roff + 2u, &e) ||
                !rd_u16(d, end, roff + 4u, &cls)) return 0u;
            if (gid < s) hi = mid;
            else if (gid > e) lo = mid + 1u;
            else return cls;
        }
        return 0u;
    }
    return 0u;
}

/* ---- GDEF helpers ---- */

static bool gdef_bounds(const im_font *font, size_t *out_base, size_t *out_end) {
    if (!font || !font->data || font->gdef_len < 12u) return false;
    if ((size_t)font->gdef_off > font->size || (size_t)font->gdef_len > font->size - (size_t)font->gdef_off) {
        return false;
    }
    size_t base = (size_t)font->gdef_off;
    size_t end = base + (size_t)font->gdef_len;
    uint16_t major = 0u, minor = 0u;
    if (!rd_u16(font->data, end, base, &major) || !rd_u16(font->data, end, base + 2u, &minor)) return false;
    if (major != 1u) return false;
    *out_base = base;
    *out_end = end;
    return true;
}

uint16_t im_gdef_glyph_class(const im_font *font, uint16_t glyph_id) {
    size_t base = 0u, end = 0u;
    if (!gdef_bounds(font, &base, &end)) return IM_GDEF_CLASS_UNKNOWN;
    uint16_t rel = 0u;
    size_t cd_off = 0u;
    if (!rd_u16(font->data, end, base + 4u, &rel) || !add_off16(base, rel, end, &cd_off)) {
        return IM_GDEF_CLASS_UNKNOWN;
    }
    return class_def_lookup(font->data, end, cd_off, glyph_id);
}

void im_gdef_classes_init(im_gdef_classes *seen) {
    zero_mem(seen, sizeof(*seen));
    seen->known[0] = 1u << 16; /* glyph 1 has another place: nothing is known here either */
}

uint16_t im_gdef_class_of(im_gdef_classes *seen, const im_font *font, uint16_t glyph_id) {
    uint32_t *known = &seen->known[glyph_id & 63u];
    if (*known >> 16 != glyph_id) *known = (uint32_t)glyph_id << 16 | im_gdef_glyph_class(font, glyph_id);
    return (uint16_t)*known;
}

/* ---- Where a lookup may begin ---- */

static const uint8_t mark_shifts[3] = { 0u, 4u, 9u }; /* near glyphs, those of one letter and those of one script share a mark */

static void add_starts(im_ot_starts *starts, uint16_t first, uint16_t last) {
    for (size_t i = 0u; i < 3u; i++) {
        const uint32_t from = (uint32_t)first >> mark_shifts[i], to = (uint32_t)last >> mark_shifts[i];
        const uint64_t a = 1ull << (from & 63u), b = 1ull << (to & 63u);
        starts->marks[i] |= to - from >= 63u ? UINT64_MAX : b + (b - a) - (b < a); /* the marks from a to b, also when b is before a */
    }
}

bool im_ot_may_start(const im_ot_starts *starts, uint16_t glyph_id) {
    for (size_t i = 0u; i < 3u; i++) if (!(starts->marks[i] >> (glyph_id >> mark_shifts[i] & 63u) & 1u)) return false;
    return true;
}

/* The coverage table of the first glyph of a subtable. */
static bool first_coverage(const uint8_t *d, size_t end, size_t sub, uint16_t type, uint16_t context, size_t *out) {
    uint16_t format = 0u, before = 0u, rel = 0u;
    size_t at = sub + 2u;
    if (!rd_u16(d, end, sub, &format)) return false;
    if (format == 3u && type == context) at = sub + 6u;
    if (format == 3u && type == context + 1u) {
        if (!rd_u16(d, end, sub + 2u, &before)) return false;
        at = sub + 6u + (size_t)before * 2u; /* behind the glyphs before it and the count of its own */
    }
    return rd_u16(d, end, at, &rel) && add_off16(sub, rel, end, out);
}

void im_ot_starts_of(const uint8_t *data, size_t size, size_t lookup, uint16_t context, uint16_t extension, size_t worth, im_ot_starts *out) {
    const im_ot_starts all = { { UINT64_MAX, UINT64_MAX, UINT64_MAX } };
    uint16_t type = 0u, subtables = 0u;
    im_ot_starts found = { { 0u } };
    *out = all;
    if (!rd_u16(data, size, lookup, &type) || !rd_u16(data, size, lookup + 4u, &subtables)) return;
    for (uint16_t i = 0u; i < subtables; i++) {
        uint16_t rel = 0u, kind = type, format = 0u, count = 0u;
        size_t sub = 0u, coverage = 0u;
        if (!rd_u16(data, size, lookup + 6u + (size_t)i * 2u, &rel) || !add_off16(lookup, rel, size, &sub)) return;
        if (type == extension) {
            uint32_t far = 0u;
            if (!rd_u16(data, size, sub + 2u, &kind) || !rd_u32(data, size, sub + 4u, &far) || !add_off32(sub, far, size, &sub)) return;
        }
        if (!first_coverage(data, size, sub, kind, context, &coverage) || !rd_u16(data, size, coverage, &format) ||
            !rd_u16(data, size, coverage + 2u, &count) || format - 1u > 1u || count >= worth) return;
        worth -= (size_t)count + 1u;
        for (uint16_t k = 0u; k < count; k++) {
            const size_t at = coverage + 4u + (size_t)k * (format == 1u ? 2u : 6u);
            uint16_t first = 0u, last = 0u;
            if (!rd_u16(data, size, at, &first)) return;
            last = first;
            if (format == 2u && !rd_u16(data, size, at + 2u, &last)) return;
            if (first <= last) add_starts(&found, first, last);
        }
    }
    *out = found;
}

static uint16_t gdef_mark_attach_class(const im_font *font, uint16_t glyph_id) {
    size_t base = 0u, end = 0u;
    if (!gdef_bounds(font, &base, &end)) return 0u;
    uint16_t rel = 0u;
    size_t cd_off = 0u;
    if (!rd_u16(font->data, end, base + 10u, &rel) || !add_off16(base, rel, end, &cd_off)) return 0u;
    return class_def_lookup(font->data, end, cd_off, glyph_id);
}

static bool gdef_mark_glyph_set_contains(const im_font *font, uint16_t set_index, uint16_t glyph_id) {
    size_t base = 0u, end = 0u;
    if (!gdef_bounds(font, &base, &end)) return false;
    uint16_t minor = 0u;
    if (!rd_u16(font->data, end, base + 2u, &minor) || minor < 2u) return false;
    uint16_t mgs_rel = 0u;
    size_t mgs_off = 0u;
    if (!rd_u16(font->data, end, base + 12u, &mgs_rel) || !add_off16(base, mgs_rel, end, &mgs_off)) {
        return false;
    }
    uint16_t fmt = 0u, cnt = 0u;
    if (!rd_u16(font->data, end, mgs_off, &fmt) || !rd_u16(font->data, end, mgs_off + 2u, &cnt)) return false;
    if (fmt != 1u || set_index >= cnt) return false;
    uint32_t cov_rel = 0u;
    size_t cov_off = 0u;
    if (!rd_u32(font->data, end, mgs_off + 4u + (size_t)set_index * 4u, &cov_rel) ||
        !add_off32(mgs_off, cov_rel, end, &cov_off)) return false;
    return coverage_index(font->data, end, cov_off, glyph_id) >= 0;
}

bool im_gsub_ligature_caret_x(const im_font *font, uint16_t glyph_id, im_fixed size_px,
                              im_fixed glyph_advance, uint32_t component_index,
                              uint32_t component_count, im_fixed *out_x) {
    if (!out_x || component_count < 2u || component_index == 0u || component_index >= component_count) {
        return false;
    }
    /* Try GDEF LigCaretList when font and GDEF table are available. */
    size_t base = 0u, end = 0u;
    if (font && size_px > 0 && gdef_bounds(font, &base, &end)) {
        uint16_t lcl_rel = 0u;
        size_t lcl_off = 0u;
        if (rd_u16(font->data, end, base + 8u, &lcl_rel) && add_off16(base, lcl_rel, end, &lcl_off)) {
            uint16_t cov_rel = 0u, lig_cnt = 0u;
            size_t cov_off = 0u;
            if (rd_u16(font->data, end, lcl_off, &cov_rel) &&
                rd_u16(font->data, end, lcl_off + 2u, &lig_cnt) &&
                add_off16(lcl_off, cov_rel, end, &cov_off)) {
                int32_t cidx = coverage_index(font->data, end, cov_off, glyph_id);
                if (cidx >= 0 && (uint32_t)cidx < (uint32_t)lig_cnt) {
                    uint16_t lg_rel = 0u;
                    size_t lg_off = 0u;
                    if (rd_u16(font->data, end, lcl_off + 4u + (size_t)cidx * 2u, &lg_rel) &&
                        add_off16(lcl_off, lg_rel, end, &lg_off)) {
                        uint16_t caret_cnt = 0u;
                        if (rd_u16(font->data, end, lg_off, &caret_cnt) &&
                            (component_index - 1u) < (uint32_t)caret_cnt) {
                            uint16_t cv_rel = 0u;
                            size_t cv_off = 0u;
                            if (rd_u16(font->data, end, lg_off + 2u + (size_t)(component_index - 1u) * 2u, &cv_rel) &&
                                add_off16(lg_off, cv_rel, end, &cv_off)) {
                                uint16_t cv_fmt = 0u;
                                int16_t coord = 0;
                                if (rd_u16(font->data, end, cv_off, &cv_fmt) &&
                                    (cv_fmt == 1u || cv_fmt == 3u) &&
                                    rd_i16(font->data, end, cv_off + 2u, &coord)) {
                                    im_fixed x = im_font_scale_units(font, (int32_t)coord, size_px);
                                    im_fixed max_adv = (glyph_advance > 0) ? glyph_advance : 0;
                                    if (x < 0) x = 0;
                                    if (x > max_adv) x = max_adv;
                                    *out_x = x;
                                    return true;
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    /* Fallback: proportional component division of glyph_advance. */
    int64_t adv = glyph_advance > 0 ? (int64_t)glyph_advance : 0;
    *out_x = (im_fixed)((adv * (int64_t)component_index) / (int64_t)component_count);
    return true;
}

uint32_t im_gsub_detect_script(uint32_t cp) {
    if ((cp >= 0x0041u && cp <= 0x005Au) || (cp >= 0x0061u && cp <= 0x007Au) ||
        (cp >= 0x00C0u && cp <= 0x024Fu && cp != 0x00D7u && cp != 0x00F7u) ||
        (cp >= 0x1E00u && cp <= 0x1EFFu)) return IM_OT_TAG('l', 'a', 't', 'n');
    if (cp >= 0x0370u && cp <= 0x03FFu) return IM_OT_TAG('g', 'r', 'e', 'k');
    if (cp >= 0x0400u && cp <= 0x052Fu) return IM_OT_TAG('c', 'y', 'r', 'l');
    if (cp >= 0x0590u && cp <= 0x05FFu) return IM_OT_TAG('h', 'e', 'b', 'r');
    if (cp == 0x0640u || (cp >= 0x064Bu && cp <= 0x0655u) || cp == 0x0670u) return IM_OT_TAG('D', 'F', 'L', 'T'); /* Syriac has them too */
    if ((cp >= 0x0600u && cp <= 0x06FFu) || (cp >= 0x0750u && cp <= 0x077Fu) || (cp >= 0x0870u && cp <= 0x08FFu) ||
        (cp >= 0xFB50u && cp <= 0xFDFFu) || (cp >= 0xFE70u && cp <= 0xFEFEu)) return IM_OT_TAG('a', 'r', 'a', 'b');
    if ((cp >= 0x0700u && cp <= 0x074Fu) || (cp >= 0x0860u && cp <= 0x086Fu)) return IM_OT_TAG('s', 'y', 'r', 'c');
    if (cp >= 0x07C0u && cp <= 0x07FFu) return IM_OT_TAG('n', 'k', 'o', ' ');
    if (cp >= 0x0840u && cp <= 0x085Fu) return IM_OT_TAG('m', 'a', 'n', 'd');
    if ((cp >= 0x1800u && cp <= 0x18AFu) || (cp >= 0x11660u && cp <= 0x1167Fu)) return IM_OT_TAG('m', 'o', 'n', 'g');
    if (cp >= 0xA840u && cp <= 0xA87Fu) return IM_OT_TAG('p', 'h', 'a', 'g');
    if (cp >= 0x10AC0u && cp <= 0x10AFFu) return IM_OT_TAG('m', 'a', 'n', 'i');
    if (cp >= 0x10B80u && cp <= 0x10BAFu) return IM_OT_TAG('p', 'h', 'l', 'p');
    if (cp >= 0x10D00u && cp <= 0x10D3Fu) return IM_OT_TAG('r', 'o', 'h', 'g');
    if (cp >= 0x10F30u && cp <= 0x10F6Fu) return IM_OT_TAG('s', 'o', 'g', 'd');
    if (cp >= 0x10F70u && cp <= 0x10FAFu) return IM_OT_TAG('o', 'u', 'g', 'r');
    if (cp >= 0x10FB0u && cp <= 0x10FDFu) return IM_OT_TAG('c', 'h', 'r', 's');
    if (cp >= 0x1E900u && cp <= 0x1E95Fu) return IM_OT_TAG('a', 'd', 'l', 'm');
    if (cp >= 0x0900u) {
        const uint32_t syllables = im_script_of_syllables(cp);
        if (syllables != 0u) return syllables;
    }
    if (cp >= 0x3040u && cp <= 0x30FFu) return IM_OT_TAG('k', 'a', 'n', 'a');
    if ((cp >= 0x4E00u && cp <= 0x9FFFu) || (cp >= 0x3400u && cp <= 0x4DBFu)) return IM_OT_TAG('h', 'a', 'n', 'i');
    if (cp >= 0xAC00u && cp <= 0xD7AFu) return IM_OT_TAG('h', 'a', 'n', 'g');
    return IM_OT_TAG('D', 'F', 'L', 'T');
}

/* ---- GSUB execution context ---- */

typedef struct gsub_ctx {
    const im_font *font;
    const uint8_t *d;
    size_t gsub_base;
    size_t gsub_end;
    size_t lookup_list_off;
    uint16_t lookup_count;
    im_allocator alloc;
    im_gsub_buffer *buf;
    size_t max_glyphs;
    uint32_t op_budget;
    uint32_t ops_executed;
    uint16_t next_lig_id;
    im_ot_starts starts;     /* where the running lookup may begin */
    im_gdef_classes classes; /* of the glyphs seen last */
    uint32_t forms;    /* the forms the running lookup is for, 0 for every glyph */
    bool in_syllable;  /* the running lookup sees only the syllable at which it is applied */
    uint8_t syllable;
    bool budget_exhausted;
    bool oom;
} gsub_ctx;

/* Is it a glyph of the font? A damaged table may name one that is not: such a substitution is left out, and the letter stays. */
static bool is_glyph(const gsub_ctx *ctx, uint32_t gid) { return gid < ctx->font->metrics.num_glyphs; }

/* The same for the count glyphs whose numbers stand at off, which the caller has found inside of the table. */
static bool are_glyphs(const gsub_ctx *ctx, size_t off, uint16_t count) {
    for (uint16_t i = 0u; i < count; i++) {
        uint16_t gid = 0u;
        if (!rd_u16(ctx->d, ctx->gsub_end, off + (size_t)i * 2u, &gid) || !is_glyph(ctx, gid)) return false;
    }
    return true;
}

static uint16_t alloc_lig_id(gsub_ctx *ctx) {
    ctx->next_lig_id = (uint16_t)(ctx->next_lig_id + 1u);
    if (ctx->next_lig_id == 0u) ctx->next_lig_id = 1u;
    return ctx->next_lig_id;
}

static bool consume_ops(gsub_ctx *ctx, size_t n) {
    if (n == 0u) return true;
    if (ctx->ops_executed >= ctx->op_budget || n > (size_t)(ctx->op_budget - ctx->ops_executed)) {
        ctx->ops_executed = ctx->op_budget;
        ctx->budget_exhausted = true;
        return false;
    }
    ctx->ops_executed += (uint32_t)n;
    return true;
}

static bool consume_op(gsub_ctx *ctx) {
    return consume_ops(ctx, 1u);
}

static bool glyph_ignored(gsub_ctx *ctx, uint16_t gid, uint16_t lookup_flag,
                          bool has_mark_filter, uint16_t mark_filter_set) {
    if ((lookup_flag & 0xFF1Eu) == 0u) return false;
    uint16_t cls = im_gdef_class_of(&ctx->classes, ctx->font, gid);
    if ((lookup_flag & 0x0002u) && cls == IM_GDEF_CLASS_BASE) return true;
    if ((lookup_flag & 0x0004u) && cls == IM_GDEF_CLASS_LIGATURE) return true;
    if (cls == IM_GDEF_CLASS_MARK) {
        /* OpenType LookupFlag precedence: IGNORE_MARKS > USE_MARK_FILTERING_SET > MARK_ATTACHMENT_TYPE. */
        if (lookup_flag & 0x0008u) return true;
        if (has_mark_filter) {
            return !gdef_mark_glyph_set_contains(ctx->font, mark_filter_set, gid);
        }
        uint16_t mat = (uint16_t)(lookup_flag >> 8);
        if (mat != 0u) {
            return gdef_mark_attach_class(ctx->font, gid) != mat;
        }
    }
    return false;
}

static bool next_non_ignored(gsub_ctx *ctx, size_t start, uint16_t flag,
                             bool has_mf, uint16_t mf_set, size_t *out_idx) {
    for (size_t i = start; i < ctx->buf->count; i++) {
        if (!consume_op(ctx)) return false;
        if (ctx->in_syllable && ctx->buf->items[i].syllable != ctx->syllable) return false;
        if (!glyph_ignored(ctx, ctx->buf->items[i].glyph_id, flag, has_mf, mf_set)) {
            *out_idx = i;
            return true;
        }
    }
    return false;
}

static bool prev_non_ignored(gsub_ctx *ctx, size_t before, uint16_t flag,
                             bool has_mf, uint16_t mf_set, size_t *out_idx) {
    size_t i = before;
    while (i > 0u) {
        i--;
        if (!consume_op(ctx)) return false;
        if (ctx->in_syllable && ctx->buf->items[i].syllable != ctx->syllable) return false;
        if (!glyph_ignored(ctx, ctx->buf->items[i].glyph_id, flag, has_mf, mf_set)) {
            *out_idx = i;
            return true;
        }
    }
    return false;
}

/* Is the running lookup for this glyph? A lookup of isol, fina, medi or init is only for the letters of that form. */
static bool form_matches(const gsub_ctx *ctx, const im_gsub_glyph *g) {
    return ctx->forms == 0u || (g->forms & ctx->forms) != 0u;
}

/* The same for the glyph at which the lookup is applied, which has to be one of those that it begins with: a lookup of a syllable stays in
   the syllable of this one. */
static bool starts_at(gsub_ctx *ctx, const im_gsub_glyph *g) {
    if (!im_ot_may_start(&ctx->starts, g->glyph_id)) return false;
    ctx->syllable = g->syllable;
    return form_matches(ctx, g);
}

/* Forward declaration for nested contextual SequenceLookupRecords. */
static bool apply_lookup_at(gsub_ctx *ctx, uint16_t lookup_idx, size_t pos,
                            uint32_t feat_val, uint32_t depth, size_t *out_advance);

/* Type 1: Single Substitution (Format 1 & 2) */
static bool apply_single(gsub_ctx *ctx, size_t sub_off, size_t pos, size_t *out_adv) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u, cov_rel = 0u;
    size_t cov_off = 0u;
    if (!rd_u16(d, end, sub_off, &fmt) || !rd_u16(d, end, sub_off + 2u, &cov_rel) ||
        !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
    int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
    if (cidx < 0) return false;
    if (fmt == 1u) {
        int16_t delta = 0;
        if (!rd_i16(d, end, sub_off + 4u, &delta)) return false;
        uint16_t moved = (uint16_t)((uint32_t)ctx->buf->items[pos].glyph_id + (uint32_t)(int32_t)delta);
        if (!is_glyph(ctx, moved)) return false;
        ctx->buf->items[pos].glyph_id = moved;
        ctx->buf->items[pos].state |= IM_GLYPH_SUBSTITUTED;
        *out_adv = 1u;
        return true;
    }
    if (fmt == 2u) {
        uint16_t cnt = 0u, subst = 0u;
        if (!rd_u16(d, end, sub_off + 4u, &cnt) || (uint32_t)cidx >= (uint32_t)cnt) return false;
        if (!rd_u16(d, end, sub_off + 6u + (size_t)cidx * 2u, &subst) || !is_glyph(ctx, subst)) return false;
        ctx->buf->items[pos].glyph_id = subst;
        ctx->buf->items[pos].state |= IM_GLYPH_SUBSTITUTED;
        *out_adv = 1u;
        return true;
    }
    return false;
}

/* Type 2: Multiple Substitution (Format 1) */
static bool apply_multiple(gsub_ctx *ctx, size_t sub_off, size_t pos, size_t *out_adv) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u, cov_rel = 0u, seq_cnt = 0u;
    size_t cov_off = 0u;
    if (!rd_u16(d, end, sub_off, &fmt) || fmt != 1u ||
        !rd_u16(d, end, sub_off + 2u, &cov_rel) ||
        !rd_u16(d, end, sub_off + 4u, &seq_cnt) ||
        !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
    int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
    if (cidx < 0 || (uint32_t)cidx >= (uint32_t)seq_cnt) return false;
    uint16_t seq_rel = 0u;
    size_t seq_off = 0u;
    if (!rd_u16(d, end, sub_off + 6u + (size_t)cidx * 2u, &seq_rel) ||
        !add_off16(sub_off, seq_rel, end, &seq_off)) return false;
    uint16_t gcnt = 0u;
    if (!rd_u16(d, end, seq_off, &gcnt) || gcnt == 0u) return false;
    if (seq_off + 2u + (size_t)gcnt * 2u > end || !are_glyphs(ctx, seq_off + 2u, gcnt)) return false;
    if (ctx->buf->count - 1u + (size_t)gcnt > ctx->max_glyphs) {
        ctx->budget_exhausted = true;
        return false;
    }
    if (gcnt > 1u) {
        if (!buf_reserve(ctx->buf, ctx->alloc, ctx->buf->count + (size_t)gcnt - 1u)) {
            ctx->oom = true;
            return false;
        }
        size_t tail = ctx->buf->count - (pos + 1u);
        if (tail > 0u) {
            if (!consume_ops(ctx, tail)) return false;
            move_mem(&ctx->buf->items[pos + gcnt], &ctx->buf->items[pos + 1u], tail * sizeof(im_gsub_glyph));
        }
        ctx->buf->count += (size_t)gcnt - 1u;
    }
    im_gsub_glyph orig = ctx->buf->items[pos];
    orig.ligature_components = 1u;
    orig.state |= gcnt > 1u ? IM_GLYPH_SUBSTITUTED | IM_GLYPH_MULTIPLIED : IM_GLYPH_SUBSTITUTED;
    for (uint16_t k = 0u; k < gcnt; k++) {
        uint16_t gid = 0u;
        (void)rd_u16(d, end, seq_off + 2u + (size_t)k * 2u, &gid);
        im_gsub_glyph ng = orig;
        ng.glyph_id = gid;
        ctx->buf->items[pos + k] = ng;
    }
    *out_adv = gcnt;
    return true;
}

/* Type 3: Alternate Substitution (Format 1) */
static bool apply_alternate(gsub_ctx *ctx, size_t sub_off, size_t pos, uint32_t feat_val, size_t *out_adv) {
    if (feat_val == 0u) return false;
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u, cov_rel = 0u, set_cnt = 0u;
    size_t cov_off = 0u;
    if (!rd_u16(d, end, sub_off, &fmt) || fmt != 1u ||
        !rd_u16(d, end, sub_off + 2u, &cov_rel) ||
        !rd_u16(d, end, sub_off + 4u, &set_cnt) ||
        !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
    int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
    if (cidx < 0 || (uint32_t)cidx >= (uint32_t)set_cnt) return false;
    uint16_t set_rel = 0u;
    size_t set_off = 0u;
    if (!rd_u16(d, end, sub_off + 6u + (size_t)cidx * 2u, &set_rel) ||
        !add_off16(sub_off, set_rel, end, &set_off)) return false;
    uint16_t alt_cnt = 0u;
    if (!rd_u16(d, end, set_off, &alt_cnt) || alt_cnt == 0u) return false;
    uint32_t pick = feat_val - 1u;
    if (pick >= (uint32_t)alt_cnt) return false;
    uint16_t gid = 0u;
    if (!rd_u16(d, end, set_off + 2u + (size_t)pick * 2u, &gid) || !is_glyph(ctx, gid)) return false;
    ctx->buf->items[pos].glyph_id = gid;
    ctx->buf->items[pos].state |= IM_GLYPH_SUBSTITUTED;
    *out_adv = 1u;
    return true;
}

/* Type 4: Ligature Substitution (Format 1) */
static bool apply_ligature(gsub_ctx *ctx, size_t sub_off, size_t pos, uint16_t flag,
                           bool has_mf, uint16_t mf_set, size_t *out_adv) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u, cov_rel = 0u, set_cnt = 0u;
    size_t cov_off = 0u;
    if (!rd_u16(d, end, sub_off, &fmt) || fmt != 1u ||
        !rd_u16(d, end, sub_off + 2u, &cov_rel) ||
        !rd_u16(d, end, sub_off + 4u, &set_cnt) ||
        !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
    int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
    if (cidx < 0 || (uint32_t)cidx >= (uint32_t)set_cnt) return false;
    uint16_t set_rel = 0u;
    size_t set_off = 0u;
    if (!rd_u16(d, end, sub_off + 6u + (size_t)cidx * 2u, &set_rel) ||
        !add_off16(sub_off, set_rel, end, &set_off)) return false;
    uint16_t lig_cnt = 0u;
    if (!rd_u16(d, end, set_off, &lig_cnt)) return false;

    for (uint16_t li = 0u; li < lig_cnt; li++) {
        if (!consume_op(ctx)) return false;
        uint16_t lig_rel = 0u;
        size_t lig_off = 0u;
        if (!rd_u16(d, end, set_off + 2u + (size_t)li * 2u, &lig_rel) ||
            !add_off16(set_off, lig_rel, end, &lig_off)) continue;
        uint16_t lig_gid = 0u, comp_cnt = 0u;
        if (!rd_u16(d, end, lig_off, &lig_gid) || !is_glyph(ctx, lig_gid) || !rd_u16(d, end, lig_off + 2u, &comp_cnt)) continue;
        if (comp_cnt < 2u) continue;
        if (comp_cnt > IM_GSUB_MAX_COMPONENTS) {
            ctx->budget_exhausted = true;
            return false;
        }

        size_t matched[IM_GSUB_MAX_COMPONENTS];
        matched[0] = pos;
        size_t cur = pos;
        bool ok = true;
        for (uint16_t ci = 1u; ci < comp_cnt; ci++) {
            uint16_t want = 0u;
            if (!rd_u16(d, end, lig_off + 4u + (size_t)(ci - 1u) * 2u, &want)) { ok = false; break; }
            size_t nxt = 0u;
            if (!next_non_ignored(ctx, cur + 1u, flag, has_mf, mf_set, &nxt)) { ok = false; break; }
            if (ctx->buf->items[nxt].glyph_id != want ||
                ctx->buf->items[nxt].run_index != ctx->buf->items[pos].run_index) {
                ok = false;
                break;
            }
            matched[ci] = nxt;
            cur = nxt;
        }
        if (!ok) continue;

        /* Merge component metadata into pos and remove matched[1..comp_cnt-1] (keeping any skipped marks). */
        uint32_t min_off = ctx->buf->items[pos].byte_offset;
        uint32_t max_end = min_off + ctx->buf->items[pos].byte_len;
        uint32_t comp_base[IM_GSUB_MAX_COMPONENTS];
        uint16_t comp_span[IM_GSUB_MAX_COMPONENTS];
        uint16_t comp_prev_lig[IM_GSUB_MAX_COMPONENTS];
        uint32_t total_comps = 0u;
        for (uint16_t ci = 0u; ci < comp_cnt; ci++) {
            const im_gsub_glyph *cg = &ctx->buf->items[matched[ci]];
            comp_base[ci] = total_comps;
            comp_span[ci] = cg->ligature_components ? cg->ligature_components : 1u;
            comp_prev_lig[ci] = cg->ligature_id;
            if (ci > 0u) {
                if (cg->byte_offset < min_off) min_off = cg->byte_offset;
                if (cg->byte_offset + cg->byte_len > max_end) max_end = cg->byte_offset + cg->byte_len;
            }
            total_comps += comp_span[ci];
        }
        uint16_t lid = alloc_lig_id(ctx);
        for (uint16_t ci = 0u; ci < comp_cnt; ci++) {
            size_t seg_start = matched[ci] + 1u;
            size_t seg_end = (ci + 1u < comp_cnt) ? matched[ci + 1u] : ctx->buf->count;
            for (size_t j = seg_start; j < seg_end; j++) {
                im_gsub_glyph *mg = &ctx->buf->items[j];
                if (ci + 1u < comp_cnt) {
                    uint32_t cidx = comp_base[ci];
                    if (comp_prev_lig[ci] != 0u && mg->ligature_id == comp_prev_lig[ci]) {
                        cidx += mg->ligature_component;
                    }
                    mg->ligature_id = lid;
                    mg->ligature_component = (uint16_t)(cidx > 0xFFFFu ? 0xFFFFu : cidx);
                } else {
                    if (comp_prev_lig[ci] != 0u && mg->ligature_id == comp_prev_lig[ci]) {
                        uint32_t cidx = comp_base[ci] + mg->ligature_component;
                        mg->ligature_id = lid;
                        mg->ligature_component = (uint16_t)(cidx > 0xFFFFu ? 0xFFFFu : cidx);
                    } else if (im_gdef_glyph_class(ctx->font, mg->glyph_id) == IM_GDEF_CLASS_MARK) {
                        uint32_t cidx = comp_base[ci] + (comp_span[ci] > 0u ? (uint32_t)(comp_span[ci] - 1u) : 0u);
                        mg->ligature_id = lid;
                        mg->ligature_component = (uint16_t)(cidx > 0xFFFFu ? 0xFFFFu : cidx);
                    } else {
                        break;
                    }
                }
            }
        }
        ctx->buf->items[pos].glyph_id = lig_gid;
        ctx->buf->items[pos].state = IM_GLYPH_SUBSTITUTED | IM_GLYPH_LIGATED;
        ctx->buf->items[pos].byte_offset = min_off;
        ctx->buf->items[pos].byte_len = max_end - min_off;
        ctx->buf->items[pos].ligature_components = (uint16_t)(total_comps > 0xFFFFu ? 0xFFFFu : total_comps);
        ctx->buf->items[pos].ligature_id = lid;
        ctx->buf->items[pos].ligature_component = 0u;

        /* Delete matched components from highest index down to preserve lower indices. */
        for (uint16_t ci = comp_cnt; ci > 1u; ci--) {
            size_t del = matched[ci - 1u];
            size_t tail = ctx->buf->count - (del + 1u);
            if (tail > 0u) {
                if (!consume_ops(ctx, tail)) return false;
                move_mem(&ctx->buf->items[del], &ctx->buf->items[del + 1u], tail * sizeof(im_gsub_glyph));
            }
            ctx->buf->count--;
        }
        *out_adv = 1u;
        return true;
    }
    return false;
}

/* Helper to apply SequenceLookupRecords at matched input positions. */
static bool apply_seq_records(gsub_ctx *ctx, size_t rec_off, uint16_t rec_cnt,
                              const size_t *input_pos, uint16_t input_cnt,
                              uint32_t feat_val, uint32_t depth, size_t *out_adv) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    if (rec_off + (size_t)rec_cnt * 4u > end) return false;
    size_t positions[IM_GSUB_MAX_COMPONENTS];
    uint16_t npos = input_cnt > IM_GSUB_MAX_COMPONENTS ? (uint16_t)IM_GSUB_MAX_COMPONENTS : input_cnt;
    for (uint16_t i = 0u; i < npos; i++) positions[i] = input_pos[i];
    size_t start_pos = (npos > 0u) ? positions[0] : 0u;

    for (uint16_t ri = 0u; ri < rec_cnt; ri++) {
        if (!consume_op(ctx)) return false;
        uint16_t seq_idx = 0u, lkp_idx = 0u;
        if (!rd_u16(d, end, rec_off + (size_t)ri * 4u, &seq_idx) ||
            !rd_u16(d, end, rec_off + (size_t)ri * 4u + 2u, &lkp_idx)) return false;
        if (seq_idx >= npos) continue;
        size_t p = positions[seq_idx];
        if (p >= ctx->buf->count) continue;
        size_t before = ctx->buf->count;
        size_t sub_adv = 1u;
        (void)apply_lookup_at(ctx, lkp_idx, p, feat_val, depth + 1u, &sub_adv);
        if (ctx->oom || ctx->budget_exhausted) return false;
        size_t after = ctx->buf->count;
        if (after > before) {
            /* 1->N expansion at positions[seq_idx]: insert newly generated glyph indices and shift tail. */
            size_t add = after - before;
            if ((size_t)npos + add > IM_GSUB_MAX_COMPONENTS) {
                ctx->budget_exhausted = true;
                return false;
            }
            for (uint16_t j = npos; j > seq_idx + 1u; j--) {
                positions[j - 1u + (uint16_t)add] = positions[j - 1u] + add;
            }
            for (size_t k = 1u; k <= add; k++) {
                positions[seq_idx + (uint16_t)k] = p + k;
            }
            npos = (uint16_t)(npos + add);
        } else if (after < before) {
            /* N->1 ligature starting at positions[seq_idx]: drop consumed entries and shift remaining indices. */
            size_t rem = before - after;
            uint16_t dst = seq_idx + 1u;
            uint16_t src = (uint16_t)(seq_idx + 1u + rem);
            while (src < npos) {
                positions[dst] = (positions[src] >= rem) ? (positions[src] - rem) : ctx->buf->count;
                dst++;
                src++;
            }
            npos = dst;
        }
    }
    /* Advance past the matched input sequence (accounting for nested expansions/contractions). */
    if (npos > 0u && positions[npos - 1u] >= start_pos) {
        *out_adv = (positions[npos - 1u] - start_pos) + 1u;
    } else {
        *out_adv = 1u;
    }
    return true;
}

/* Match a glyph/class/coverage sequence forward starting at start_pos, enforcing anchor_run_index. */
static bool match_seq_fwd(gsub_ctx *ctx, size_t start_pos, uint32_t anchor_run_index,
                          uint16_t flag, bool has_mf, uint16_t mf_set,
                          int mode, size_t list_off, uint16_t count, size_t aux_base,
                          size_t *out_positions, size_t *out_last) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    size_t cur = start_pos;
    for (uint16_t i = 0u; i < count; i++) {
        size_t idx = 0u;
        if (!next_non_ignored(ctx, cur, flag, has_mf, mf_set, &idx)) return false;
        if (ctx->buf->items[idx].run_index != anchor_run_index) return false;
        uint16_t gid = ctx->buf->items[idx].glyph_id;
        uint16_t val = 0u;
        if (!rd_u16(d, end, list_off + (size_t)i * 2u, &val)) return false;
        if (mode == 0) {
            if (gid != val) return false;
        } else if (mode == 1) {
            if (class_def_lookup(d, end, aux_base, gid) != val) return false;
        } else {
            size_t cov_off = 0u;
            if (!add_off16(aux_base, val, end, &cov_off)) return false;
            if (coverage_index(d, end, cov_off, gid) < 0) return false;
        }
        if (out_positions && i < IM_GSUB_MAX_COMPONENTS) out_positions[i] = idx;
        cur = idx + 1u;
        if (out_last) *out_last = idx;
    }
    return true;
}

static bool match_seq_bwd(gsub_ctx *ctx, size_t before_pos, uint32_t anchor_run_index,
                          uint16_t flag, bool has_mf, uint16_t mf_set,
                          int mode, size_t list_off, uint16_t count, size_t aux_base) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    size_t cur = before_pos;
    for (uint16_t i = 0u; i < count; i++) {
        size_t idx = 0u;
        if (!prev_non_ignored(ctx, cur, flag, has_mf, mf_set, &idx)) return false;
        if (ctx->buf->items[idx].run_index != anchor_run_index) return false;
        uint16_t gid = ctx->buf->items[idx].glyph_id;
        uint16_t val = 0u;
        if (!rd_u16(d, end, list_off + (size_t)i * 2u, &val)) return false;
        if (mode == 0) {
            if (gid != val) return false;
        } else if (mode == 1) {
            if (class_def_lookup(d, end, aux_base, gid) != val) return false;
        } else {
            size_t cov_off = 0u;
            if (!add_off16(aux_base, val, end, &cov_off)) return false;
            if (coverage_index(d, end, cov_off, gid) < 0) return false;
        }
        cur = idx;
    }
    return true;
}

/* Type 5: Contextual Substitution (Formats 1, 2, 3) */
static bool apply_context(gsub_ctx *ctx, size_t sub_off, size_t pos, uint16_t flag,
                          bool has_mf, uint16_t mf_set, uint32_t feat_val, uint32_t depth, size_t *out_adv) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u;
    if (!rd_u16(d, end, sub_off, &fmt)) return false;

    uint32_t anchor_run = ctx->buf->items[pos].run_index;
    if (fmt == 1u || fmt == 2u) {
        uint16_t cov_rel = 0u;
        size_t cov_off = 0u;
        if (!rd_u16(d, end, sub_off + 2u, &cov_rel) || !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
        int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
        if (cidx < 0) return false;
        size_t cd_off = 0u;
        uint16_t set_cnt = 0u;
        size_t set_arr_off = 0u;
        uint32_t set_idx = (uint32_t)cidx;
        if (fmt == 1u) {
            if (!rd_u16(d, end, sub_off + 4u, &set_cnt)) return false;
            set_arr_off = sub_off + 6u;
        } else {
            uint16_t cd_rel = 0u;
            if (!rd_u16(d, end, sub_off + 4u, &cd_rel) || !rd_u16(d, end, sub_off + 6u, &set_cnt) ||
                !add_off16(sub_off, cd_rel, end, &cd_off)) return false;
            set_idx = class_def_lookup(d, end, cd_off, ctx->buf->items[pos].glyph_id);
            set_arr_off = sub_off + 8u;
        }
        if (set_idx >= (uint32_t)set_cnt) return false;
        uint16_t set_rel = 0u;
        size_t set_off = 0u;
        if (!rd_u16(d, end, set_arr_off + (size_t)set_idx * 2u, &set_rel) ||
            !add_off16(sub_off, set_rel, end, &set_off)) return false;
        uint16_t rule_cnt = 0u;
        if (!rd_u16(d, end, set_off, &rule_cnt)) return false;
        for (uint16_t ri = 0u; ri < rule_cnt; ri++) {
            if (!consume_op(ctx)) return false;
            uint16_t rrel = 0u;
            size_t roff = 0u;
            if (!rd_u16(d, end, set_off + 2u + (size_t)ri * 2u, &rrel) ||
                !add_off16(set_off, rrel, end, &roff)) continue;
            uint16_t gcnt = 0u, lcnt = 0u;
            if (!rd_u16(d, end, roff, &gcnt) || !rd_u16(d, end, roff + 2u, &lcnt)) continue;
            if (gcnt == 0u) continue;
            if (gcnt > IM_GSUB_MAX_COMPONENTS) { ctx->budget_exhausted = true; return false; }
            size_t in_pos[IM_GSUB_MAX_COMPONENTS];
            in_pos[0] = pos;
            if (gcnt > 1u) {
                if (!match_seq_fwd(ctx, pos + 1u, anchor_run, flag, has_mf, mf_set,
                                   fmt == 1u ? 0 : 1, roff + 4u, (uint16_t)(gcnt - 1u),
                                   cd_off, &in_pos[1], NULL)) continue;
            }
            size_t rec_off = roff + 4u + (size_t)(gcnt - 1u) * 2u;
            return apply_seq_records(ctx, rec_off, lcnt, in_pos, gcnt, feat_val, depth, out_adv);
        }
        return false;
    }

    if (fmt == 3u) {
        uint16_t gcnt = 0u, lcnt = 0u;
        if (!rd_u16(d, end, sub_off + 2u, &gcnt) || !rd_u16(d, end, sub_off + 4u, &lcnt)) return false;
        if (gcnt == 0u) return false;
        if (gcnt > IM_GSUB_MAX_COMPONENTS) { ctx->budget_exhausted = true; return false; }
        size_t in_pos[IM_GSUB_MAX_COMPONENTS];
        if (!match_seq_fwd(ctx, pos, anchor_run, flag, has_mf, mf_set, 2, sub_off + 6u, gcnt, sub_off, in_pos, NULL)) {
            return false;
        }
        if (in_pos[0] != pos) return false;
        size_t rec_off = sub_off + 6u + (size_t)gcnt * 2u;
        return apply_seq_records(ctx, rec_off, lcnt, in_pos, gcnt, feat_val, depth, out_adv);
    }
    return false;
}

/* Type 6: Chaining Contextual Substitution (Formats 1, 2, 3) */
static bool apply_chain_context(gsub_ctx *ctx, size_t sub_off, size_t pos, uint16_t flag,
                                bool has_mf, uint16_t mf_set, uint32_t feat_val, uint32_t depth, size_t *out_adv) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u;
    if (!rd_u16(d, end, sub_off, &fmt)) return false;

    uint32_t anchor_run = ctx->buf->items[pos].run_index;
    if (fmt == 1u || fmt == 2u) {
        uint16_t cov_rel = 0u;
        size_t cov_off = 0u;
        if (!rd_u16(d, end, sub_off + 2u, &cov_rel) || !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
        int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
        if (cidx < 0) return false;
        size_t bcd = 0u, icd = 0u, lcd = 0u;
        uint16_t set_cnt = 0u;
        size_t set_arr_off = 0u;
        uint32_t set_idx = (uint32_t)cidx;
        if (fmt == 1u) {
            if (!rd_u16(d, end, sub_off + 4u, &set_cnt)) return false;
            set_arr_off = sub_off + 6u;
        } else {
            uint16_t br = 0u, ir = 0u, lr = 0u;
            if (!rd_u16(d, end, sub_off + 4u, &br) || !rd_u16(d, end, sub_off + 6u, &ir) ||
                !rd_u16(d, end, sub_off + 8u, &lr) || !rd_u16(d, end, sub_off + 10u, &set_cnt)) return false;
            if (br) (void)add_off16(sub_off, br, end, &bcd);
            if (!add_off16(sub_off, ir, end, &icd)) return false;
            if (lr) (void)add_off16(sub_off, lr, end, &lcd);
            set_idx = class_def_lookup(d, end, icd, ctx->buf->items[pos].glyph_id);
            set_arr_off = sub_off + 12u;
        }
        if (set_idx >= (uint32_t)set_cnt) return false;
        uint16_t set_rel = 0u;
        size_t set_off = 0u;
        if (!rd_u16(d, end, set_arr_off + (size_t)set_idx * 2u, &set_rel) ||
            !add_off16(sub_off, set_rel, end, &set_off)) return false;
        uint16_t rule_cnt = 0u;
        if (!rd_u16(d, end, set_off, &rule_cnt)) return false;
        for (uint16_t ri = 0u; ri < rule_cnt; ri++) {
            if (!consume_op(ctx)) return false;
            uint16_t rrel = 0u;
            size_t roff = 0u;
            if (!rd_u16(d, end, set_off + 2u + (size_t)ri * 2u, &rrel) ||
                !add_off16(set_off, rrel, end, &roff)) continue;
            uint16_t bcnt = 0u, icnt = 0u, lcnt = 0u, scnt = 0u;
            if (!rd_u16(d, end, roff, &bcnt)) continue;
            size_t p = roff + 2u;
            size_t boff = p;
            if (p + (size_t)bcnt * 2u > end) continue;
            p += (size_t)bcnt * 2u;
            if (!rd_u16(d, end, p, &icnt) || icnt == 0u) continue;
            if (icnt > IM_GSUB_MAX_COMPONENTS) { ctx->budget_exhausted = true; return false; }
            p += 2u;
            size_t ioff = p;
            if (p + (size_t)(icnt - 1u) * 2u > end) continue;
            p += (size_t)(icnt - 1u) * 2u;
            if (!rd_u16(d, end, p, &lcnt)) continue;
            p += 2u;
            size_t loff = p;
            if (p + (size_t)lcnt * 2u > end) continue;
            p += (size_t)lcnt * 2u;
            if (!rd_u16(d, end, p, &scnt)) continue;
            size_t rec_off = p + 2u;

            int mode = (fmt == 1u) ? 0 : 1;
            if (bcnt > 0u && !match_seq_bwd(ctx, pos, anchor_run, flag, has_mf, mf_set, mode, boff, bcnt, bcd)) continue;
            size_t in_pos[IM_GSUB_MAX_COMPONENTS];
            in_pos[0] = pos;
            size_t last_in = pos;
            if (icnt > 1u && !match_seq_fwd(ctx, pos + 1u, anchor_run, flag, has_mf, mf_set, mode, ioff,
                                            (uint16_t)(icnt - 1u), icd, &in_pos[1], &last_in)) continue;
            if (lcnt > 0u && !match_seq_fwd(ctx, last_in + 1u, anchor_run, flag, has_mf, mf_set, mode, loff,
                                            lcnt, lcd, NULL, NULL)) continue;
            return apply_seq_records(ctx, rec_off, scnt, in_pos, icnt, feat_val, depth, out_adv);
        }
        return false;
    }

    if (fmt == 3u) {
        uint16_t bcnt = 0u, icnt = 0u, lcnt = 0u, scnt = 0u;
        size_t p = sub_off + 2u;
        if (!rd_u16(d, end, p, &bcnt)) return false;
        p += 2u;
        size_t boff = p;
        if (p + (size_t)bcnt * 2u > end) return false;
        p += (size_t)bcnt * 2u;
        if (!rd_u16(d, end, p, &icnt) || icnt == 0u) return false;
        if (icnt > IM_GSUB_MAX_COMPONENTS) { ctx->budget_exhausted = true; return false; }
        p += 2u;
        size_t ioff = p;
        if (p + (size_t)icnt * 2u > end) return false;
        p += (size_t)icnt * 2u;
        if (!rd_u16(d, end, p, &lcnt)) return false;
        p += 2u;
        size_t loff = p;
        if (p + (size_t)lcnt * 2u > end) return false;
        p += (size_t)lcnt * 2u;
        if (!rd_u16(d, end, p, &scnt)) return false;
        size_t rec_off = p + 2u;

        if (bcnt > 0u && !match_seq_bwd(ctx, pos, anchor_run, flag, has_mf, mf_set, 2, boff, bcnt, sub_off)) return false;
        size_t in_pos[IM_GSUB_MAX_COMPONENTS];
        size_t last_in = pos;
        if (!match_seq_fwd(ctx, pos, anchor_run, flag, has_mf, mf_set, 2, ioff, icnt, sub_off, in_pos, &last_in)) return false;
        if (in_pos[0] != pos) return false;
        if (lcnt > 0u && !match_seq_fwd(ctx, last_in + 1u, anchor_run, flag, has_mf, mf_set, 2, loff, lcnt, sub_off, NULL, NULL)) {
            return false;
        }
        return apply_seq_records(ctx, rec_off, scnt, in_pos, icnt, feat_val, depth, out_adv);
    }
    return false;
}

/* Type 8: Reverse Chaining Contextual Single Substitution (Format 1) */
static bool apply_reverse_chain_single(gsub_ctx *ctx, size_t sub_off, size_t pos, uint16_t flag,
                                       bool has_mf, uint16_t mf_set) {
    const uint8_t *d = ctx->d;
    size_t end = ctx->gsub_end;
    uint16_t fmt = 0u, cov_rel = 0u;
    size_t cov_off = 0u;
    if (!rd_u16(d, end, sub_off, &fmt) || fmt != 1u ||
        !rd_u16(d, end, sub_off + 2u, &cov_rel) ||
        !add_off16(sub_off, cov_rel, end, &cov_off)) return false;
    int32_t cidx = coverage_index(d, end, cov_off, ctx->buf->items[pos].glyph_id);
    if (cidx < 0) return false;
    size_t p = sub_off + 4u;
    uint16_t bcnt = 0u, lcnt = 0u, gcnt = 0u;
    if (!rd_u16(d, end, p, &bcnt)) return false;
    p += 2u;
    size_t boff = p;
    if (p + (size_t)bcnt * 2u > end) return false;
    p += (size_t)bcnt * 2u;
    if (!rd_u16(d, end, p, &lcnt)) return false;
    p += 2u;
    size_t loff = p;
    if (p + (size_t)lcnt * 2u > end) return false;
    p += (size_t)lcnt * 2u;
    if (!rd_u16(d, end, p, &gcnt) || (uint32_t)cidx >= (uint32_t)gcnt) return false;
    uint16_t subst = 0u;
    if (!rd_u16(d, end, p + 2u + (size_t)cidx * 2u, &subst) || !is_glyph(ctx, subst)) return false;

    uint32_t anchor_run = ctx->buf->items[pos].run_index;
    if (bcnt > 0u && !match_seq_bwd(ctx, pos, anchor_run, flag, has_mf, mf_set, 2, boff, bcnt, sub_off)) return false;
    if (lcnt > 0u && !match_seq_fwd(ctx, pos + 1u, anchor_run, flag, has_mf, mf_set, 2, loff, lcnt, sub_off, NULL, NULL)) {
        return false;
    }
    ctx->buf->items[pos].glyph_id = subst;
    ctx->buf->items[pos].state |= IM_GLYPH_SUBSTITUTED;
    return true;
}

static bool dispatch_subtable(gsub_ctx *ctx, uint16_t lkp_type, size_t sub_off, size_t pos,
                              uint16_t flag, bool has_mf, uint16_t mf_set,
                              uint32_t feat_val, uint32_t depth, size_t *out_adv) {
    if (lkp_type == 7u) {
        uint16_t ext_fmt = 0u, ext_type = 0u;
        uint32_t ext_rel = 0u;
        size_t ext_off = 0u;
        if (!rd_u16(ctx->d, ctx->gsub_end, sub_off, &ext_fmt) || ext_fmt != 1u ||
            !rd_u16(ctx->d, ctx->gsub_end, sub_off + 2u, &ext_type) ||
            !rd_u32(ctx->d, ctx->gsub_end, sub_off + 4u, &ext_rel)) return false;
        /* Refuse nested Extension (type 7) to prevent loops. */
        if (ext_type == 7u || ext_type == 0u || ext_type > 8u) return false;
        if (!add_off32(sub_off, ext_rel, ctx->gsub_end, &ext_off)) return false;
        lkp_type = ext_type;
        sub_off = ext_off;
    }
    switch (lkp_type) {
    case 1u: return apply_single(ctx, sub_off, pos, out_adv);
    case 2u: return apply_multiple(ctx, sub_off, pos, out_adv);
    case 3u: return apply_alternate(ctx, sub_off, pos, feat_val, out_adv);
    case 4u: return apply_ligature(ctx, sub_off, pos, flag, has_mf, mf_set, out_adv);
    case 5u: return apply_context(ctx, sub_off, pos, flag, has_mf, mf_set, feat_val, depth, out_adv);
    case 6u: return apply_chain_context(ctx, sub_off, pos, flag, has_mf, mf_set, feat_val, depth, out_adv);
    case 8u:
        if (apply_reverse_chain_single(ctx, sub_off, pos, flag, has_mf, mf_set)) {
            *out_adv = 1u;
            return true;
        }
        return false;
    default:
        return false;
    }
}

static bool load_lookup_header(const gsub_ctx *ctx, uint16_t lookup_idx, uint16_t *out_type,
                               uint16_t *out_flag, uint16_t *out_sub_cnt, size_t *out_lkp_off,
                               bool *out_has_mf, uint16_t *out_mf_set) {
    if (lookup_idx >= ctx->lookup_count) return false;
    uint16_t lrel = 0u;
    size_t loff = 0u;
    if (!rd_u16(ctx->d, ctx->gsub_end, ctx->lookup_list_off + 2u + (size_t)lookup_idx * 2u, &lrel) ||
        !add_off16(ctx->lookup_list_off, lrel, ctx->gsub_end, &loff)) return false;
    uint16_t ltype = 0u, lflag = 0u, scnt = 0u;
    if (!rd_u16(ctx->d, ctx->gsub_end, loff, &ltype) ||
        !rd_u16(ctx->d, ctx->gsub_end, loff + 2u, &lflag) ||
        !rd_u16(ctx->d, ctx->gsub_end, loff + 4u, &scnt)) return false;
    bool has_mf = (lflag & 0x0010u) != 0u;
    uint16_t mf_set = 0u;
    if (has_mf) {
        if (!rd_u16(ctx->d, ctx->gsub_end, loff + 6u + (size_t)scnt * 2u, &mf_set)) return false;
    }
    *out_type = ltype;
    *out_flag = lflag;
    *out_sub_cnt = scnt;
    *out_lkp_off = loff;
    *out_has_mf = has_mf;
    *out_mf_set = mf_set;
    return true;
}

static bool apply_lookup_at(gsub_ctx *ctx, uint16_t lookup_idx, size_t pos,
                            uint32_t feat_val, uint32_t depth, size_t *out_advance) {
    *out_advance = 1u;
    if (depth > IM_GSUB_MAX_RECURSION) {
        ctx->budget_exhausted = true;
        return false;
    }
    if (!consume_op(ctx)) return false;
    uint16_t ltype = 0u, lflag = 0u, scnt = 0u, mf_set = 0u;
    size_t loff = 0u;
    bool has_mf = false;
    if (!load_lookup_header(ctx, lookup_idx, &ltype, &lflag, &scnt, &loff, &has_mf, &mf_set)) return false;
    if (pos >= ctx->buf->count) return false;
    if (glyph_ignored(ctx, ctx->buf->items[pos].glyph_id, lflag, has_mf, mf_set)) return false;
    for (uint16_t si = 0u; si < scnt; si++) {
        if (si > 0u && !consume_op(ctx)) return false;
        uint16_t srel = 0u;
        size_t soff = 0u;
        if (!rd_u16(ctx->d, ctx->gsub_end, loff + 6u + (size_t)si * 2u, &srel) ||
            !add_off16(loff, srel, ctx->gsub_end, &soff)) continue;
        size_t adv = 1u;
        if (dispatch_subtable(ctx, ltype, soff, pos, lflag, has_mf, mf_set, feat_val, depth, &adv)) {
            *out_advance = adv;
            return true;
        }
        if (ctx->oom || ctx->budget_exhausted) return false;
    }
    return false;
}

/* Linear O(N) top-level pass for LookupType 2 (Multiple) so repeated 1->N expansions never shift quadratically. */
static void execute_multiple_linear(gsub_ctx *ctx, uint16_t ltype, uint16_t lflag, uint16_t scnt,
                                    size_t loff, bool has_mf, uint16_t mf_set) {
    im_gsub_buffer out = { 0 };
    size_t in_cnt = ctx->buf->count;
    if (!buf_reserve(&out, ctx->alloc, in_cnt)) {
        ctx->oom = true;
        return;
    }
    for (size_t pos = 0u; pos < in_cnt && !ctx->oom && !ctx->budget_exhausted; pos++) {
        if (!consume_op(ctx)) break;
        bool matched = false;
        if (starts_at(ctx, &ctx->buf->items[pos]) &&
            !glyph_ignored(ctx, ctx->buf->items[pos].glyph_id, lflag, has_mf, mf_set)) {
            for (uint16_t si = 0u; si < scnt && !matched; si++) {
                if (si > 0u && !consume_op(ctx)) break;
                uint16_t srel = 0u;
                size_t soff = 0u;
                if (!rd_u16(ctx->d, ctx->gsub_end, loff + 6u + (size_t)si * 2u, &srel) ||
                    !add_off16(loff, srel, ctx->gsub_end, &soff)) continue;
                size_t sub_off = soff;
                if (ltype == 7u) {
                    uint16_t ef = 0u, et = 0u; uint32_t er = 0u;
                    if (!rd_u16(ctx->d, ctx->gsub_end, soff, &ef) || ef != 1u ||
                        !rd_u16(ctx->d, ctx->gsub_end, soff + 2u, &et) || et != 2u ||
                        !rd_u32(ctx->d, ctx->gsub_end, soff + 4u, &er) ||
                        !add_off32(soff, er, ctx->gsub_end, &sub_off)) continue;
                }
                uint16_t fmt = 0u, cov_rel = 0u, seq_cnt = 0u;
                size_t cov_off = 0u;
                if (!rd_u16(ctx->d, ctx->gsub_end, sub_off, &fmt) || fmt != 1u ||
                    !rd_u16(ctx->d, ctx->gsub_end, sub_off + 2u, &cov_rel) ||
                    !rd_u16(ctx->d, ctx->gsub_end, sub_off + 4u, &seq_cnt) ||
                    !add_off16(sub_off, cov_rel, ctx->gsub_end, &cov_off)) continue;
                int32_t cidx = coverage_index(ctx->d, ctx->gsub_end, cov_off, ctx->buf->items[pos].glyph_id);
                if (cidx < 0 || (uint32_t)cidx >= (uint32_t)seq_cnt) continue;
                uint16_t seq_rel = 0u; size_t seq_off = 0u; uint16_t gcnt = 0u;
                if (!rd_u16(ctx->d, ctx->gsub_end, sub_off + 6u + (size_t)cidx * 2u, &seq_rel) ||
                    !add_off16(sub_off, seq_rel, ctx->gsub_end, &seq_off) ||
                    !rd_u16(ctx->d, ctx->gsub_end, seq_off, &gcnt) || gcnt == 0u ||
                    seq_off + 2u + (size_t)gcnt * 2u > ctx->gsub_end || !are_glyphs(ctx, seq_off + 2u, gcnt)) continue;
                if (out.count + (size_t)gcnt + (in_cnt - pos - 1u) > ctx->max_glyphs) {
                    ctx->budget_exhausted = true;
                    break;
                }
                if (!buf_reserve(&out, ctx->alloc, out.count + (size_t)gcnt)) {
                    ctx->oom = true;
                    break;
                }
                im_gsub_glyph orig = ctx->buf->items[pos];
                orig.ligature_components = 1u;
                orig.state |= gcnt > 1u ? IM_GLYPH_SUBSTITUTED | IM_GLYPH_MULTIPLIED : IM_GLYPH_SUBSTITUTED;
                for (uint16_t k = 0u; k < gcnt; k++) {
                    uint16_t gid = 0u;
                    (void)rd_u16(ctx->d, ctx->gsub_end, seq_off + 2u + (size_t)k * 2u, &gid);
                    im_gsub_glyph ng = orig;
                    ng.glyph_id = gid;
                    out.items[out.count++] = ng;
                }
                matched = true;
            }
        }
        if (!matched && !ctx->oom && !ctx->budget_exhausted) {
            if (!buf_reserve(&out, ctx->alloc, out.count + 1u)) {
                ctx->oom = true;
                break;
            }
            out.items[out.count++] = ctx->buf->items[pos];
        }
    }
    if (!ctx->oom && !ctx->budget_exhausted) {
        im_gsub_buffer_destroy(ctx->buf, ctx->alloc);
        *ctx->buf = out;
    } else {
        im_gsub_buffer_destroy(&out, ctx->alloc);
    }
}

/* Linear O(N) top-level pass for LookupType 4 (Ligature) using a consumed-mark array to avoid quadratic shifting. */
static void execute_ligature_linear(gsub_ctx *ctx, uint16_t ltype, uint16_t lflag, uint16_t scnt,
                                    size_t loff, bool has_mf, uint16_t mf_set) {
    size_t in_cnt = ctx->buf->count;
    uint8_t *deleted = (uint8_t *)ctx->alloc.alloc(ctx->alloc.ctx, in_cnt);
    if (!deleted) {
        ctx->oom = true;
        return;
    }
    for (size_t i = 0u; i < in_cnt; i++) deleted[i] = 0u;

    for (size_t pos = 0u; pos < in_cnt && !ctx->oom && !ctx->budget_exhausted; pos++) {
        if (deleted[pos]) continue;
        if (!consume_op(ctx)) break;
        if (!starts_at(ctx, &ctx->buf->items[pos])) continue;
        if (glyph_ignored(ctx, ctx->buf->items[pos].glyph_id, lflag, has_mf, mf_set)) continue;
        bool matched = false;
        for (uint16_t si = 0u; si < scnt && !matched && !ctx->budget_exhausted; si++) {
            if (si > 0u && !consume_op(ctx)) break;
            uint16_t srel = 0u; size_t soff = 0u;
            if (!rd_u16(ctx->d, ctx->gsub_end, loff + 6u + (size_t)si * 2u, &srel) ||
                !add_off16(loff, srel, ctx->gsub_end, &soff)) continue;
            size_t sub_off = soff;
            if (ltype == 7u) {
                uint16_t ef = 0u, et = 0u; uint32_t er = 0u;
                if (!rd_u16(ctx->d, ctx->gsub_end, soff, &ef) || ef != 1u ||
                    !rd_u16(ctx->d, ctx->gsub_end, soff + 2u, &et) || et != 4u ||
                    !rd_u32(ctx->d, ctx->gsub_end, soff + 4u, &er) ||
                    !add_off32(soff, er, ctx->gsub_end, &sub_off)) continue;
            }
            uint16_t fmt = 0u, cov_rel = 0u, set_cnt = 0u; size_t cov_off = 0u;
            if (!rd_u16(ctx->d, ctx->gsub_end, sub_off, &fmt) || fmt != 1u ||
                !rd_u16(ctx->d, ctx->gsub_end, sub_off + 2u, &cov_rel) ||
                !rd_u16(ctx->d, ctx->gsub_end, sub_off + 4u, &set_cnt) ||
                !add_off16(sub_off, cov_rel, ctx->gsub_end, &cov_off)) continue;
            int32_t cidx = coverage_index(ctx->d, ctx->gsub_end, cov_off, ctx->buf->items[pos].glyph_id);
            if (cidx < 0 || (uint32_t)cidx >= (uint32_t)set_cnt) continue;
            uint16_t set_rel = 0u, lig_cnt = 0u; size_t set_off = 0u;
            if (!rd_u16(ctx->d, ctx->gsub_end, sub_off + 6u + (size_t)cidx * 2u, &set_rel) ||
                !add_off16(sub_off, set_rel, ctx->gsub_end, &set_off) ||
                !rd_u16(ctx->d, ctx->gsub_end, set_off, &lig_cnt)) continue;
            for (uint16_t li = 0u; li < lig_cnt; li++) {
                if (!consume_op(ctx)) break;
                uint16_t lig_rel = 0u; size_t lig_off = 0u;
                if (!rd_u16(ctx->d, ctx->gsub_end, set_off + 2u + (size_t)li * 2u, &lig_rel) ||
                    !add_off16(set_off, lig_rel, ctx->gsub_end, &lig_off)) continue;
                uint16_t lig_gid = 0u, comp_cnt = 0u;
                if (!rd_u16(ctx->d, ctx->gsub_end, lig_off, &lig_gid) || !is_glyph(ctx, lig_gid) ||
                    !rd_u16(ctx->d, ctx->gsub_end, lig_off + 2u, &comp_cnt) || comp_cnt < 2u) continue;
                if (comp_cnt > IM_GSUB_MAX_COMPONENTS) { ctx->budget_exhausted = true; break; }
                size_t mpos[IM_GSUB_MAX_COMPONENTS];
                mpos[0] = pos;
                size_t cur = pos;
                bool ok = true;
                for (uint16_t ci = 1u; ci < comp_cnt; ci++) {
                    uint16_t want = 0u;
                    if (!rd_u16(ctx->d, ctx->gsub_end, lig_off + 4u + (size_t)(ci - 1u) * 2u, &want)) { ok = false; break; }
                    size_t nxt = cur + 1u;
                    while (nxt < in_cnt && (deleted[nxt] || glyph_ignored(ctx, ctx->buf->items[nxt].glyph_id, lflag, has_mf, mf_set))) {
                        if (!consume_op(ctx)) { ok = false; break; }
                        nxt++;
                    }
                    if (!ok || nxt >= in_cnt || ctx->buf->items[nxt].glyph_id != want ||
                        !form_matches(ctx, &ctx->buf->items[nxt]) ||
                        (ctx->in_syllable && ctx->buf->items[nxt].syllable != ctx->syllable) ||
                        ctx->buf->items[nxt].run_index != ctx->buf->items[pos].run_index) {
                        ok = false; break;
                    }
                    mpos[ci] = nxt;
                    cur = nxt;
                }
                if (ctx->budget_exhausted) break;
                if (!ok) continue;
                uint32_t min_off = ctx->buf->items[pos].byte_offset;
                uint32_t max_end = min_off + ctx->buf->items[pos].byte_len;
                uint32_t comp_base[IM_GSUB_MAX_COMPONENTS];
                uint16_t comp_span[IM_GSUB_MAX_COMPONENTS];
                uint16_t comp_prev_lig[IM_GSUB_MAX_COMPONENTS];
                uint32_t total_comps = 0u;
                for (uint16_t ci = 0u; ci < comp_cnt; ci++) {
                    const im_gsub_glyph *cg = &ctx->buf->items[mpos[ci]];
                    comp_base[ci] = total_comps;
                    comp_span[ci] = cg->ligature_components ? cg->ligature_components : 1u;
                    comp_prev_lig[ci] = cg->ligature_id;
                    if (ci > 0u) {
                        if (cg->byte_offset < min_off) min_off = cg->byte_offset;
                        if (cg->byte_offset + cg->byte_len > max_end) max_end = cg->byte_offset + cg->byte_len;
                        deleted[mpos[ci]] = 1u;
                    }
                    total_comps += comp_span[ci];
                }
                uint16_t lid = alloc_lig_id(ctx);
                for (uint16_t ci = 0u; ci < comp_cnt; ci++) {
                    size_t seg_start = mpos[ci] + 1u;
                    size_t seg_end = (ci + 1u < comp_cnt) ? mpos[ci + 1u] : in_cnt;
                    for (size_t j = seg_start; j < seg_end; j++) {
                        if (deleted[j]) continue;
                        im_gsub_glyph *mg = &ctx->buf->items[j];
                        if (ci + 1u < comp_cnt) {
                            uint32_t cidx = comp_base[ci];
                            if (comp_prev_lig[ci] != 0u && mg->ligature_id == comp_prev_lig[ci]) {
                                cidx += mg->ligature_component;
                            }
                            mg->ligature_id = lid;
                            mg->ligature_component = (uint16_t)(cidx > 0xFFFFu ? 0xFFFFu : cidx);
                        } else {
                            if (comp_prev_lig[ci] != 0u && mg->ligature_id == comp_prev_lig[ci]) {
                                uint32_t cidx = comp_base[ci] + mg->ligature_component;
                                mg->ligature_id = lid;
                                mg->ligature_component = (uint16_t)(cidx > 0xFFFFu ? 0xFFFFu : cidx);
                            } else if (im_gdef_glyph_class(ctx->font, mg->glyph_id) == IM_GDEF_CLASS_MARK) {
                                uint32_t cidx = comp_base[ci] + (comp_span[ci] > 0u ? (uint32_t)(comp_span[ci] - 1u) : 0u);
                                mg->ligature_id = lid;
                                mg->ligature_component = (uint16_t)(cidx > 0xFFFFu ? 0xFFFFu : cidx);
                            } else {
                                break;
                            }
                        }
                    }
                }
                ctx->buf->items[pos].glyph_id = lig_gid;
                ctx->buf->items[pos].state = IM_GLYPH_SUBSTITUTED | IM_GLYPH_LIGATED;
                ctx->buf->items[pos].byte_offset = min_off;
                ctx->buf->items[pos].byte_len = max_end - min_off;
                ctx->buf->items[pos].ligature_components = (uint16_t)(total_comps > 0xFFFFu ? 0xFFFFu : total_comps);
                ctx->buf->items[pos].ligature_id = lid;
                ctx->buf->items[pos].ligature_component = 0u;
                matched = true;
                break;
            }
        }
    }
    if (!ctx->oom && !ctx->budget_exhausted) {
        size_t wr = 0u;
        for (size_t i = 0u; i < in_cnt; i++) {
            if (!deleted[i]) ctx->buf->items[wr++] = ctx->buf->items[i];
        }
        ctx->buf->count = wr;
    }
    ctx->alloc.free(ctx->alloc.ctx, deleted, in_cnt);
}

static void execute_lookup_pass(gsub_ctx *ctx, uint16_t lookup_idx, uint32_t feat_val) {
    uint16_t ltype = 0u, lflag = 0u, scnt = 0u, mf_set = 0u;
    size_t loff = 0u;
    bool has_mf = false;
    if (!load_lookup_header(ctx, lookup_idx, &ltype, &lflag, &scnt, &loff, &has_mf, &mf_set)) return;
    if (!consume_ops(ctx, ctx->buf->count / 8u + 1u)) return; /* to see where it may begin */
    im_ot_starts_of(ctx->d, ctx->gsub_end, loff, 5u, 7u, ctx->buf->count * 8u, &ctx->starts);

    /* Determine effective lookup type (unwrapping homogeneous Extension Type 7). */
    uint16_t eff_type = ltype;
    if (ltype == 7u && scnt > 0u) {
        uint16_t srel = 0u, ext_type = 0u;
        size_t soff = 0u;
        if (rd_u16(ctx->d, ctx->gsub_end, loff + 6u, &srel) && add_off16(loff, srel, ctx->gsub_end, &soff) &&
            rd_u16(ctx->d, ctx->gsub_end, soff + 2u, &ext_type)) {
            eff_type = ext_type;
        }
    }

    if (eff_type == 2u) {
        execute_multiple_linear(ctx, ltype, lflag, scnt, loff, has_mf, mf_set);
        return;
    }
    if (eff_type == 4u) {
        execute_ligature_linear(ctx, ltype, lflag, scnt, loff, has_mf, mf_set);
        return;
    }
    if (eff_type == 8u) {
        size_t i = ctx->buf->count;
        while (i > 0u && !ctx->oom && !ctx->budget_exhausted) {
            i--;
            size_t adv = 1u;
            if (!starts_at(ctx, &ctx->buf->items[i])) continue;
            (void)apply_lookup_at(ctx, lookup_idx, i, feat_val, 0u, &adv);
        }
    } else {
        size_t i = 0u;
        while (i < ctx->buf->count && !ctx->oom && !ctx->budget_exhausted) {
            size_t adv = 1u;
            if (starts_at(ctx, &ctx->buf->items[i])) (void)apply_lookup_at(ctx, lookup_idx, i, feat_val, 0u, &adv);
            i += adv > 0u ? adv : 1u;
        }
    }
}

/* ---- ScriptList / LangSys / FeatureList resolution ---- */

static bool find_script_table(const uint8_t *d, size_t end, size_t sl_off, uint32_t tag, size_t *out_script) {
    uint16_t cnt = 0u;
    if (!rd_u16(d, end, sl_off, &cnt)) return false;
    for (uint16_t i = 0u; i < cnt; i++) {
        uint32_t st = 0u;
        uint16_t srel = 0u;
        size_t soff = 0u;
        if (!rd_u32(d, end, sl_off + 2u + (size_t)i * 6u, &st) ||
            !rd_u16(d, end, sl_off + 2u + (size_t)i * 6u + 4u, &srel)) return false;
        if (st == tag && add_off16(sl_off, srel, end, &soff)) {
            *out_script = soff;
            return true;
        }
    }
    return false;
}

static bool find_lang_sys(const uint8_t *d, size_t end, size_t sc_off, uint32_t lang_tag, size_t *out_ls) {
    uint16_t def_rel = 0u, lcnt = 0u;
    if (!rd_u16(d, end, sc_off, &def_rel) || !rd_u16(d, end, sc_off + 2u, &lcnt)) return false;
    if (lang_tag != 0u) {
        for (uint16_t i = 0u; i < lcnt; i++) {
            uint32_t lt = 0u;
            uint16_t lrel = 0u;
            size_t loff = 0u;
            if (!rd_u32(d, end, sc_off + 4u + (size_t)i * 6u, &lt) ||
                !rd_u16(d, end, sc_off + 4u + (size_t)i * 6u + 4u, &lrel)) return false;
            if (lt == lang_tag && add_off16(sc_off, lrel, end, &loff)) {
                *out_ls = loff;
                return true;
            }
        }
    }
    if (def_rel != 0u && add_off16(sc_off, def_rel, end, out_ls)) return true;
    return false;
}

static bool is_default_feature(uint32_t tag) {
    return tag == IM_OT_TAG('c', 'c', 'm', 'p') ||
           tag == IM_OT_TAG('l', 'o', 'c', 'l') ||
           tag == IM_OT_TAG('r', 'v', 'r', 'n') ||
           tag == IM_OT_TAG('r', 'l', 'i', 'g') ||
           tag == IM_OT_TAG('r', 'c', 'l', 't') ||
           tag == IM_OT_TAG('l', 'i', 'g', 'a') ||
           tag == IM_OT_TAG('c', 'l', 'i', 'g') ||
           tag == IM_OT_TAG('c', 'a', 'l', 't');
}

/* The steps in which the lookups of a joined script run. A script that does not join has one step. */
enum { STEP_FORMS = 2u, STEP_REST = 11u };

/* The step of a feature in a joined script, and the form its lookups are for (0 for every glyph). */
static uint8_t joined_step(uint32_t tag, uint8_t *forms) {
    static const struct { uint32_t tag; uint8_t form; } steps[] = {
        { IM_OT_TAG('i', 's', 'o', 'l'), IM_FORM_ISOLATED }, { IM_OT_TAG('f', 'i', 'n', 'a'), IM_FORM_FINAL },
        { IM_OT_TAG('f', 'i', 'n', '2'), IM_FORM_FINAL2 },   { IM_OT_TAG('f', 'i', 'n', '3'), IM_FORM_FINAL3 },
        { IM_OT_TAG('m', 'e', 'd', 'i'), IM_FORM_MEDIAL },   { IM_OT_TAG('m', 'e', 'd', '2'), IM_FORM_MEDIAL2 },
        { IM_OT_TAG('i', 'n', 'i', 't'), IM_FORM_INITIAL }
    };
    *forms = 0u;
    if (tag == IM_OT_TAG('r', 'v', 'r', 'n')) return 0u;
    if (tag == IM_OT_TAG('c', 'c', 'm', 'p') || tag == IM_OT_TAG('l', 'o', 'c', 'l')) return 1u;
    for (size_t i = 0u; i < sizeof(steps) / sizeof(steps[0]); i++) {
        if (steps[i].tag == tag) {
            *forms = steps[i].form;
            return (uint8_t)(STEP_FORMS + i);
        }
    }
    if (tag == IM_OT_TAG('r', 'l', 'i', 'g')) return 9u;
    if (tag == IM_OT_TAG('r', 'c', 'l', 't') || tag == IM_OT_TAG('c', 'a', 'l', 't')) return 10u;
    return STEP_REST;
}

static bool resolve_feature_value(uint32_t tag, bool is_required, bool of_script,
                                  const im_opentype_feature *features, uint32_t feature_count,
                                  uint32_t *out_val) {
    /* Last caller override for the same tag wins; requiredFeatureIndex is always active unless explicitly disabled?
       OpenType spec: requiredFeatureIndex is always enabled for the LangSys. */
    if (is_required) {
        *out_val = 1u;
        return true;
    }
    bool found = false;
    uint32_t val = 0u;
    if (features && feature_count > 0u) {
        for (uint32_t i = 0u; i < feature_count; i++) {
            if (features[i].tag == tag) {
                found = true;
                val = features[i].value;
            }
        }
    }
    if (found) {
        *out_val = val;
        return val != 0u;
    }
    if (is_default_feature(tag) || of_script) {
        *out_val = 1u;
        return true;
    }
    return false;
}

typedef struct active_lookup {
    uint16_t index;
    uint8_t step;  /* the lookups run by step, then by index */
    bool syllable; /* the lookup sees only one syllable at a time */
    uint32_t forms; /* the forms the lookup is for, 0 for every glyph */
    uint32_t feat_val;
} active_lookup;

/* When and for which glyphs the lookups of a feature run. */
typedef struct feature_place {
    uint8_t step;
    bool syllable;
    bool of_script; /* the script asks for it: it is on without a word of the caller */
    uint32_t forms;
} feature_place;

static feature_place place_of(uint32_t tag, bool joined, const im_script_shaper *shaper) {
    feature_place at = { 0 };
    if (shaper) {
        at.step = shaper->last_step;
        for (size_t i = 0u; i < shaper->feature_count; i++) {
            const im_script_feature *f = &shaper->features[i];
            if (f->tag == tag) return (feature_place){ .step = f->step, .syllable = f->syllable, .of_script = true, .forms = f->mask };
        }
        if (tag == IM_OT_TAG('r', 'v', 'r', 'n')) at.step = 0u;
    } else if (joined) {
        uint8_t forms = 0u;
        at.step = joined_step(tag, &forms);
        at.forms = forms;
        at.of_script = forms != 0u || tag == IM_OT_TAG('m', 's', 'e', 't');
    }
    return at;
}

static bool add_active_lookup(gsub_ctx *ctx, active_lookup *arr, size_t *cnt, size_t cap,
                              uint16_t idx, uint32_t val, feature_place at) {
    const uint8_t step = at.step;
    size_t lo = 0u, hi = *cnt;
    while (lo < hi) {
        if (!consume_op(ctx)) return false;
        size_t mid = lo + (hi - lo) / 2u;
        if (arr[mid].step == step && arr[mid].index == idx) {
            if (val > arr[mid].feat_val) arr[mid].feat_val = val;
            arr[mid].forms = arr[mid].forms == 0u || at.forms == 0u ? 0u : arr[mid].forms | at.forms; /* of two features at once */
            arr[mid].syllable = arr[mid].syllable && at.syllable;
            return true;
        }
        if (arr[mid].step < step || (arr[mid].step == step && arr[mid].index < idx)) lo = mid + 1u;
        else hi = mid;
    }
    if (*cnt >= cap) {
        ctx->budget_exhausted = true;
        return false;
    }
    for (size_t pos = *cnt; pos > lo; pos--) {
        arr[pos] = arr[pos - 1u];
    }
    arr[lo].index = idx;
    arr[lo].feat_val = val;
    arr[lo].step = step;
    arr[lo].forms = at.forms;
    arr[lo].syllable = at.syllable;
    (*cnt)++;
    return true;
}

static bool collect_feature_lookups(gsub_ctx *ctx, const uint8_t *d, size_t end, size_t fl_off, uint16_t feat_cnt,
                                    uint16_t fidx, uint32_t feat_val, feature_place at, uint16_t lkp_cnt,
                                    active_lookup *arr, size_t *cnt, size_t cap) {
    if (fidx >= feat_cnt) return true;
    uint16_t frel = 0u;
    size_t foff = 0u;
    if (!rd_u16(d, end, fl_off + 2u + (size_t)fidx * 6u + 4u, &frel) ||
        !add_off16(fl_off, frel, end, &foff)) return true;
    uint16_t lcnt = 0u;
    if (!rd_u16(d, end, foff + 2u, &lcnt)) return true;
    for (uint16_t li = 0u; li < lcnt; li++) {
        if (!consume_op(ctx)) return false;
        uint16_t lidx = 0u;
        if (!rd_u16(d, end, foff + 4u + (size_t)li * 2u, &lidx)) break;
        if (lidx < lkp_cnt) {
            if (!add_active_lookup(ctx, arr, cnt, cap, lidx, feat_val, at)) return false;
        }
    }
    return true;
}

bool im_gsub_joins(const im_font *font) {
    if (!font || !font->data || (size_t)font->gsub_off > font->size || (size_t)font->gsub_len > font->size - (size_t)font->gsub_off) return false;
    const uint8_t *d = font->data;
    const size_t base = font->gsub_off, end = base + (size_t)font->gsub_len;
    uint16_t rel = 0u, count = 0u;
    size_t list = 0u;
    if (!rd_u16(d, end, base + 6u, &rel) || !add_off16(base, rel, end, &list) || !rd_u16(d, end, list, &count)) return false;
    for (uint16_t i = 0u; i < count; i++) {
        uint32_t tag = 0u;
        if (!rd_u32(d, end, list + 2u + (size_t)i * 6u, &tag)) return false;
        if (tag == IM_OT_TAG('i', 'n', 'i', 't') || tag == IM_OT_TAG('m', 'e', 'd', 'i') || tag == IM_OT_TAG('f', 'i', 'n', 'a')) return true;
    }
    return false;
}

/* Find the font's table and make ctx ready for buf. Returns false when the font has none that can be used. */
static bool open_table(gsub_ctx *ctx, const im_font *font, im_allocator alloc, im_gsub_buffer *buf, uint32_t ops_per_glyph,
                       size_t *sl_off, size_t *fl_off) {
    if (!font->data || font->gsub_len < 10u) return false;
    if ((size_t)font->gsub_off > font->size || (size_t)font->gsub_len > font->size - (size_t)font->gsub_off) return false;
    const uint8_t *d = font->data;
    size_t base = (size_t)font->gsub_off;
    size_t end = base + (size_t)font->gsub_len;
    uint16_t major = 0u, minor = 0u, sl_rel = 0u, fl_rel = 0u, ll_rel = 0u, lkp_cnt = 0u;
    size_t ll_off = 0u;
    if (!rd_u16(d, end, base, &major) || !rd_u16(d, end, base + 2u, &minor) ||
        !rd_u16(d, end, base + 4u, &sl_rel) || !rd_u16(d, end, base + 6u, &fl_rel) ||
        !rd_u16(d, end, base + 8u, &ll_rel)) return false;
    if (major != 1u || (minor != 0u && minor != 1u)) return false;
    if (!add_off16(base, sl_rel, end, sl_off) || !add_off16(base, fl_rel, end, fl_off) ||
        !add_off16(base, ll_rel, end, &ll_off) || !rd_u16(d, end, ll_off, &lkp_cnt) || lkp_cnt == 0u) return false;

    uint32_t op_budget = IM_GSUB_MIN_OP_BUDGET;
    if (buf->count > (size_t)(IM_GSUB_MIN_OP_BUDGET / ops_per_glyph)) {
        op_budget = buf->count > 0x00FFFFFFu / ops_per_glyph ? 0x00FFFFFFu : (uint32_t)buf->count * ops_per_glyph;
    }
    size_t max_glyphs = buf->count * 4u + IM_GSUB_MAX_EXPANSION_PAD;
    if (max_glyphs < buf->count) max_glyphs = buf->count;
    *ctx = (gsub_ctx){ .font = font, .d = d, .gsub_base = base, .gsub_end = end, .lookup_list_off = ll_off, .lookup_count = lkp_cnt,
                       .alloc = alloc, .buf = buf, .max_glyphs = max_glyphs, .op_budget = op_budget };
    im_gdef_classes_init(&ctx->classes);
    return true;
}

/* The script of the table: the first of wanted that it has, then DFLT, latn and whatever stands first. which says which it was. */
static bool choose_script(const gsub_ctx *ctx, size_t sl_off, const uint32_t wanted[2], size_t *sc_off, size_t *which) {
    const uint32_t tags[4] = { wanted[0], wanted[1], IM_OT_TAG('D', 'F', 'L', 'T'), IM_OT_TAG('l', 'a', 't', 'n') };
    for (size_t i = 0u; i < 4u; i++) {
        *which = i;
        if (tags[i] != 0u && find_script_table(ctx->d, ctx->gsub_end, sl_off, tags[i], sc_off)) return true;
    }
    uint16_t count = 0u, rel = 0u;
    return rd_u16(ctx->d, ctx->gsub_end, sl_off, &count) && count > 0u && rd_u16(ctx->d, ctx->gsub_end, sl_off + 6u, &rel) &&
           add_off16(sl_off, rel, ctx->gsub_end, sc_off);
}

/* The lookups of every feature that is on, in the order in which they run. */
static size_t find_lookups(gsub_ctx *ctx, size_t sc_off, size_t fl_off, uint32_t lang_tag, bool joined, const im_script_shaper *shaper,
                           const im_opentype_feature *features, uint32_t feature_count, active_lookup *active) {
    const uint8_t *d = ctx->d;
    const size_t end = ctx->gsub_end;
    uint16_t feat_cnt = 0u, req_fidx = 0xFFFFu, fidx_cnt = 0u;
    size_t ls_off = 0u, active_cnt = 0u;
    if (!rd_u16(d, end, fl_off, &feat_cnt) || !find_lang_sys(d, end, sc_off, lang_tag, &ls_off) ||
        !rd_u16(d, end, ls_off + 2u, &req_fidx) || !rd_u16(d, end, ls_off + 4u, &fidx_cnt)) return 0u;
    if (req_fidx != 0xFFFFu && req_fidx < feat_cnt) {
        /* It is always on, but what its lookups are for its tag says like that of any other: an initial form is one there too. */
        uint32_t rtag = 0u;
        (void)rd_u32(d, end, fl_off + 2u + (size_t)req_fidx * 6u, &rtag);
        (void)collect_feature_lookups(ctx, d, end, fl_off, feat_cnt, req_fidx, 1u, place_of(rtag, joined, shaper), ctx->lookup_count,
                                      active, &active_cnt, IM_GSUB_MAX_ACTIVE_LOOKUPS);
    }
    for (uint16_t i = 0u; i < fidx_cnt && !ctx->budget_exhausted; i++) {
        if (!consume_op(ctx)) break;
        uint16_t fidx = 0u;
        if (!rd_u16(d, end, ls_off + 6u + (size_t)i * 2u, &fidx)) break;
        if (fidx >= feat_cnt) continue;
        uint32_t ftag = 0u;
        if (!rd_u32(d, end, fl_off + 2u + (size_t)fidx * 6u, &ftag)) continue;
        uint32_t fval = 0u;
        const feature_place at = place_of(ftag, joined, shaper);
        if (resolve_feature_value(ftag, fidx == req_fidx, at.of_script, features, feature_count, &fval)) {
            (void)collect_feature_lookups(ctx, d, end, fl_off, feat_cnt, fidx, fval, at, ctx->lookup_count,
                                          active, &active_cnt, IM_GSUB_MAX_ACTIVE_LOOKUPS);
        }
    }
    return active_cnt;
}

static void run_lookup(gsub_ctx *ctx, const active_lookup *lookup) {
    ctx->forms = lookup->forms;
    ctx->in_syllable = lookup->syllable;
    execute_lookup_pass(ctx, lookup->index, lookup->feat_val);
}

/* Bring back the glyphs of before a run that the font did not let come to its end. */
static void restore(im_gsub_buffer *buf, im_allocator alloc, const im_gsub_glyph *kept, size_t count) {
    if (!buf_reserve(buf, alloc, count)) return;
    copy_mem(buf->items, kept, count * sizeof(im_gsub_glyph));
    buf->count = count;
}

bool im_gsub_shape(const im_font *font, uint32_t script_tag, uint32_t lang_tag,
                   const im_opentype_feature *features, uint32_t feature_count,
                   im_allocator alloc, im_gsub_buffer *buf) {
    if (!font || !buf) return false;
    buf->ops_executed = 0u;
    buf->budget_exhausted = false;
    gsub_ctx ctx;
    size_t sl_off = 0u, fl_off = 0u, sc_off = 0u, which = 0u;
    const uint32_t wanted[2] = { script_tag ? script_tag : IM_OT_TAG('l', 'a', 't', 'n'), 0u };
    if (buf->count == 0u || !open_table(&ctx, font, alloc, buf, 256u, &sl_off, &fl_off) ||
        !choose_script(&ctx, sl_off, wanted, &sc_off, &which)) return true;

    bool joined = false;
    for (size_t i = 0u; i < buf->count && !joined; i++) joined = buf->items[i].forms != 0u;
    active_lookup active[IM_GSUB_MAX_ACTIVE_LOOKUPS];
    const size_t active_cnt = find_lookups(&ctx, sc_off, fl_off, lang_tag, joined, NULL, features, feature_count, active);
    if (ctx.budget_exhausted) {
        buf->ops_executed = ctx.ops_executed;
        buf->budget_exhausted = true;
        return true;
    }
    if (active_cnt == 0u) return true;

    /* Snapshot original glyphs so budget exhaustion or OOM atomically restores the pre-shaping buffer. */
    size_t orig_cnt = buf->count;
    im_gsub_glyph *orig_snap = (im_gsub_glyph *)alloc.alloc(alloc.ctx, orig_cnt * sizeof(im_gsub_glyph));
    if (!orig_snap) return false;
    copy_mem(orig_snap, buf->items, orig_cnt * sizeof(im_gsub_glyph));
    for (size_t ai = 0u; ai < active_cnt && !ctx.oom && !ctx.budget_exhausted; ai++) run_lookup(&ctx, &active[ai]);
    if (ctx.budget_exhausted || ctx.oom) restore(buf, alloc, orig_snap, orig_cnt);
    alloc.free(alloc.ctx, orig_snap, orig_cnt * sizeof(im_gsub_glyph));

    buf->ops_executed = ctx.ops_executed;
    buf->budget_exhausted = ctx.budget_exhausted;
    return !ctx.oom;
}

/* ---- Scripts that are written in syllables ---- */

/* What im_script_would looks at. */
typedef struct im_script_plan {
    gsub_ctx *ctx;
    const im_script_shaper *shaper;
    const active_lookup *active;
    size_t active_cnt;
} script_plan;

bool im_script_would(const im_script_run *run, uint32_t feature, const uint16_t *glyphs, size_t count) {
    const script_plan *plan = run->plan;
    if (!plan || count == 0u || count > 3u || plan->ctx->budget_exhausted) return false;
    const uint8_t step = place_of(feature, false, plan->shaper).step;
    im_gsub_glyph items[16];
    bool found = false;
    for (size_t ai = 0u; ai < plan->active_cnt && !found; ai++) {
        if (plan->active[ai].step != step) continue;
        zero_mem(items, sizeof(items));
        for (size_t i = 0u; i < count; i++) items[i].glyph_id = glyphs[i];
        im_gsub_buffer few = { .items = items, .count = count, .capacity = sizeof(items) / sizeof(items[0]) };
        gsub_ctx ctx = *plan->ctx;
        ctx.buf = &few;
        ctx.max_glyphs = few.capacity;
        ctx.forms = 0u;
        ctx.in_syllable = false;
        size_t advance = 0u;
        /* It took them all when it ends behind the last one. */
        found = apply_lookup_at(&ctx, plan->active[ai].index, 0u, plan->active[ai].feat_val, 0u, &advance) && advance == few.count;
        plan->ctx->ops_executed = ctx.ops_executed;
    }
    return found;
}

/* One run through every step of the shaper with the lookups of the plan. */
static void run_steps(const im_script_shaper *shaper, im_script_run *run, gsub_ctx *ctx, const active_lookup *active, size_t active_cnt) {
    size_t ai = 0u;
    for (; ai < active_cnt && active[ai].step == 0u && !ctx->oom && !ctx->budget_exhausted; ai++) run_lookup(ctx, &active[ai]);
    if (shaper->before) shaper->before(run);
    for (uint8_t step = 1u; step <= shaper->last_step; step++) {
        for (; ai < active_cnt && active[ai].step == step && !ctx->oom && !ctx->budget_exhausted; ai++) run_lookup(ctx, &active[ai]);
        if (shaper->after) shaper->after(run, step);
    }
}

bool im_gsub_shape_script(const im_font *font, const im_script_shaper *shaper, uint32_t script, uint32_t lang_tag,
                          const im_opentype_feature *features, uint32_t feature_count, im_allocator alloc, im_gsub_buffer *buf) {
    if (!font || !shaper || !buf) return false;
    buf->ops_executed = 0u;
    buf->budget_exhausted = false;
    if (buf->count == 0u) return true;
    const size_t orig_cnt = buf->count;
    im_gsub_glyph *orig_snap = (im_gsub_glyph *)alloc.alloc(alloc.ctx, orig_cnt * sizeof(im_gsub_glyph));
    if (!orig_snap) return false;
    copy_mem(orig_snap, buf->items, orig_cnt * sizeof(im_gsub_glyph));

    im_script_run run = { .alloc = alloc, .font = font, .buf = buf, .script = script, .new_tables = true };
    gsub_ctx ctx = { 0 };
    active_lookup active[IM_GSUB_MAX_ACTIVE_LOOKUPS];
    size_t sl_off = 0u, fl_off = 0u, sc_off = 0u, which = 0u, active_cnt = 0u;
    const uint32_t wanted[2] = { im_script_new_tag(script), script };
    if (open_table(&ctx, font, alloc, buf, 1024u, &sl_off, &fl_off) && choose_script(&ctx, sl_off, wanted, &sc_off, &which)) {
        run.new_tables = which != 1u;
        active_cnt = find_lookups(&ctx, sc_off, fl_off, lang_tag, false, shaper, features, feature_count, active);
    }
    const script_plan plan = { &ctx, shaper, active, active_cnt };
    run.plan = &plan;
    run_steps(shaper, &run, &ctx, active, ctx.budget_exhausted ? 0u : active_cnt);
    if (ctx.budget_exhausted || ctx.oom) { /* the letters in their order, without the font's tables */
        restore(buf, alloc, orig_snap, orig_cnt);
        gsub_ctx none = { 0 };
        run.plan = NULL;
        run_steps(shaper, &run, &none, active, 0u);
    }
    alloc.free(alloc.ctx, orig_snap, orig_cnt * sizeof(im_gsub_glyph));
    buf->ops_executed = ctx.ops_executed;
    buf->budget_exhausted = ctx.budget_exhausted;
    return !ctx.oom;
}
