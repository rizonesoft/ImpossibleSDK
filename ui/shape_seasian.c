/* Impossible UI: Khmer and Myanmar, whose syllables have rules of their own, and Thai and Lao, where only the vowel sign AM needs one. */
#include "shape_script.h"
#include "../parts/unicode/unicode.h"

/* What a character does in either script. */
enum {
    K_OTHER = 0, K_BASE, K_RA, K_CIRCLE, K_HALANT, K_ZWNJ, K_ZWJ,
    K_SHIFTER,             /* Khmer: a register shifter or robat, right behind its letter */
    K_LEFT, K_ABOVE, K_BELOW, K_RIGHT, /* vowel signs */
    K_SIGN,                /* Khmer: a sign among the vowels; Myanmar: a visarga or tone mark at the end */
    K_LAST,                /* Khmer: a sign at the end */
    K_ASAT, K_DOT_BELOW, K_ANUSVARA, K_TONE, K_MEDIAL_YA, K_MEDIAL_RA, K_MEDIAL_WA, K_MEDIAL_HA, K_MEDIAL_LA
};

static bool at(const im_gsub_glyph *g, size_t count, size_t i, uint8_t kind) { return i < count && g[i].kind == kind; }
/* Past every glyph of the kind from i on. */
static size_t many(const im_gsub_glyph *g, size_t count, size_t i, uint8_t kind) {
    while (at(g, count, i, kind)) ++i;
    return i;
}

static bool is_joiner(uint8_t kind) { return kind == K_ZWNJ || kind == K_ZWJ; }
static bool is_letter(uint8_t kind) { return kind == K_BASE || kind == K_RA; }

/* ---- Khmer ---- */

enum { M_PREF = 1u, M_REST = 2u, M_AFTER_RO = 4u };
enum { KHMER_FIRST = 1u, KHMER_LETTERS = 2u, KHMER_FORMS = 3u };

static const im_script_feature khmer_features[] = {
    { IM_OT_TAG('l', 'o', 'c', 'l'), 0u, KHMER_FIRST, true },       { IM_OT_TAG('c', 'c', 'm', 'p'), 0u, KHMER_FIRST, true },
    { IM_OT_TAG('p', 'r', 'e', 'f'), M_PREF, KHMER_LETTERS, true }, { IM_OT_TAG('b', 'l', 'w', 'f'), M_REST, KHMER_LETTERS, true },
    { IM_OT_TAG('a', 'b', 'v', 'f'), M_REST, KHMER_LETTERS, true }, { IM_OT_TAG('p', 's', 't', 'f'), M_REST, KHMER_LETTERS, true },
    { IM_OT_TAG('c', 'f', 'a', 'r'), M_AFTER_RO, KHMER_LETTERS, true }, { IM_OT_TAG('p', 'r', 'e', 's'), 0u, KHMER_FORMS, false },
    { IM_OT_TAG('a', 'b', 'v', 's'), 0u, KHMER_FORMS, false },      { IM_OT_TAG('b', 'l', 'w', 's'), 0u, KHMER_FORMS, false },
    { IM_OT_TAG('p', 's', 't', 's'), 0u, KHMER_FORMS, false },
};

static uint8_t khmer_kind(uint32_t cp) {
    if (cp >= 0x1780u && cp <= 0x17B3u) return cp == 0x179Au ? K_RA : K_BASE;
    switch (cp) {
    case 0x17B7u: case 0x17B8u: case 0x17B9u: case 0x17BAu: case 0x17BEu: return K_ABOVE;
    case 0x17BBu: case 0x17BCu: case 0x17BDu: return K_BELOW;
    case 0x17C1u: case 0x17C2u: case 0x17C3u: return K_LEFT;
    case 0x17B6u: case 0x17BFu: case 0x17C0u: case 0x17C4u: case 0x17C5u: return K_RIGHT;
    case 0x17C9u: case 0x17CAu: case 0x17CCu: return K_SHIFTER;
    case 0x17C6u: case 0x17CBu: case 0x17CDu: case 0x17CEu: case 0x17CFu: case 0x17D0u: case 0x17D1u: return K_SIGN;
    case 0x17C7u: case 0x17C8u: case 0x17D3u: case 0x17DDu: return K_LAST;
    case 0x17D2u: return K_HALANT;
    default: return im_unicode_syllabic_category(cp) == IM_SYLLABIC_NUMBER ? K_BASE : K_OTHER;
    }
}

static uint8_t common_kind(uint32_t cp) {
    if (cp == 0x25CCu) return K_CIRCLE;
    if (cp == 0x200Cu) return K_ZWNJ;
    if (cp == 0x200Du) return K_ZWJ;
    return K_OTHER;
}

static void khmer_classify(uint32_t script, uint32_t cp, uint8_t *kind, uint8_t *place) {
    (void)script;
    *place = 0u;
    *kind = common_kind(cp);
    if (*kind == K_OTHER) *kind = khmer_kind(cp);
}

/* Signs that may stand between any two vowel signs, each with joiners before it. */
static size_t khmer_signs(const im_gsub_glyph *g, size_t count, size_t i) {
    for (;;) {
        size_t next = i;
        while (next < count && is_joiner(g[next].kind)) ++next;
        if (!at(g, count, next, K_SIGN)) return i;
        i = next + 1u;
    }
}

/* The end of a letter with its register shifter. i is behind the letter. */
static size_t khmer_letter(const im_gsub_glyph *g, size_t count, size_t i) {
    if (at(g, count, i, K_SHIFTER)) return i + 1u;
    if (i < count && is_joiner(g[i].kind) && at(g, count, i + 1u, K_SHIFTER)) return i + 2u;
    return i;
}

static size_t khmer_syllable(const im_gsub_glyph *g, size_t count, bool *broken) {
    size_t i = 0u;
    *broken = false;
    if (is_letter(g[0].kind) || g[0].kind == K_CIRCLE) i = khmer_letter(g, count, 1u);
    else if (g[0].kind == K_OTHER || is_joiner(g[0].kind)) return 1u;
    else { /* a sign without a letter has a circle of its own */
        *broken = true;
        return at(g, count, 0u, K_HALANT) && count > 1u && is_letter(g[1].kind) ? 2u : g[0].kind == K_LEFT && count > 1u && g[1].byte_offset == g[0].byte_offset ? 2u : 1u;
    }
    for (bool ro = false; at(g, count, i, K_HALANT);) {
        if (i + 1u >= count || !is_letter(g[i + 1u].kind)) return i + 1u;
        if (g[i + 1u].kind == K_RA) {
            if (ro) return i; /* only one stands to the left of the letter */
            ro = true;
        }
        i = khmer_letter(g, count, i + 2u);
    }
    i = khmer_signs(g, count, i);
    size_t left = 0u;
    for (uint8_t kind = K_LEFT; kind <= K_RIGHT; ++kind) {
        const uint8_t side = kind == K_ABOVE ? K_BELOW : kind == K_BELOW ? K_ABOVE : kind; /* below comes before above */
        size_t next = i;
        while (next < count && is_joiner(g[next].kind)) ++next;
        if (at(g, count, next, side)) {
            if (left != 0u && g[left - 1u].byte_offset != g[next].byte_offset) return i; /* only the other part of the same sign */
            i = next + 1u;
            if (side == K_LEFT) left = i;
        }
        i = khmer_signs(g, count, i);
    }
    if (at(g, count, i, K_HALANT)) i += i + 1u < count && is_letter(g[i + 1u].kind) ? 2u : 1u;
    while (at(g, count, i, K_LAST)) ++i;
    return i > 0u ? i : 1u;
}

static void khmer_before(im_script_run *run) { (void)run; }

static void khmer_after(im_script_run *run, uint8_t step) {
    if (step == KHMER_FORMS) im_script_join_syllables(run->buf, 0u);
    if (step != KHMER_FIRST) return;
    im_gsub_buffer *buf = run->buf;
    im_gsub_glyph *g = buf->items;
    for (size_t start = 0u; start < buf->count;) {
        const size_t end = im_script_syllable_end(buf, start);
        for (size_t i = start + 1u; i < end; ++i) g[i].forms |= M_REST;
        size_t below = 0u; /* letters under the first */
        for (size_t i = start + 1u; i < end; ++i) {
            if (g[i].kind == K_HALANT && below < 2u && i + 1u < end) {
                ++below;
                if (g[i + 1u].kind != K_RA) continue;
                g[i].forms |= M_PREF;
                g[i + 1u].forms |= M_PREF;
                im_script_join(buf, start, i + 2u);
                im_script_move(buf, i, start);
                im_script_move(buf, i + 1u, start + 1u);
                for (size_t k = i + 2u; k < end; ++k) g[k].forms |= M_AFTER_RO;
                below = 2u;
            } else if (g[i].kind == K_LEFT) {
                im_script_join(buf, start, i + 1u);
                im_script_move(buf, i, start);
            }
        }
        start = end;
    }
}

const im_script_shaper im_shaper_khmer = {
    .features = khmer_features, .feature_count = sizeof(khmer_features) / sizeof(khmer_features[0]), .classify = khmer_classify,
    .syllable = khmer_syllable, .before = khmer_before, .after = khmer_after, .last_step = KHMER_FORMS, .circle = K_CIRCLE, .repha = 0u
};

/* ---- Myanmar ---- */

enum { MYANMAR_FIRST = 1u, MYANMAR_REPH = 2u, MYANMAR_PREF = 3u, MYANMAR_BELOW = 4u, MYANMAR_POST = 5u, MYANMAR_FORMS = 6u };

static const im_script_feature myanmar_features[] = {
    { IM_OT_TAG('l', 'o', 'c', 'l'), 0u, MYANMAR_FIRST, true },  { IM_OT_TAG('c', 'c', 'm', 'p'), 0u, MYANMAR_FIRST, true },
    { IM_OT_TAG('r', 'p', 'h', 'f'), 0u, MYANMAR_REPH, true },   { IM_OT_TAG('p', 'r', 'e', 'f'), 0u, MYANMAR_PREF, true },
    { IM_OT_TAG('b', 'l', 'w', 'f'), 0u, MYANMAR_BELOW, true },  { IM_OT_TAG('p', 's', 't', 'f'), 0u, MYANMAR_POST, true },
    { IM_OT_TAG('p', 'r', 'e', 's'), 0u, MYANMAR_FORMS, false }, { IM_OT_TAG('a', 'b', 'v', 's'), 0u, MYANMAR_FORMS, false },
    { IM_OT_TAG('b', 'l', 'w', 's'), 0u, MYANMAR_FORMS, false }, { IM_OT_TAG('p', 's', 't', 's'), 0u, MYANMAR_FORMS, false },
};

static void myanmar_classify(uint32_t script, uint32_t cp, uint8_t *kind, uint8_t *place) {
    (void)script;
    *place = 0u;
    *kind = common_kind(cp);
    if (*kind != K_OTHER) return;
    switch (cp) {
    case 0x1004u: case 0x101Bu: case 0x105Au: *kind = K_RA; return; /* with asat and virama it is a kinzi */
    case 0x1039u: *kind = K_HALANT; return;
    case 0x103Au: *kind = K_ASAT; return;
    case 0x1036u: case 0x1032u: *kind = K_ANUSVARA; return;
    case 0x1037u: *kind = K_DOT_BELOW; return;
    case 0x1038u: *kind = K_SIGN; return;
    case 0x103Bu: case 0x105Eu: case 0x105Fu: *kind = K_MEDIAL_YA; return;
    case 0x103Cu: *kind = K_MEDIAL_RA; return;
    case 0x103Du: case 0x1082u: *kind = K_MEDIAL_WA; return;
    case 0x103Eu: *kind = K_MEDIAL_HA; return;
    case 0x1060u: *kind = K_MEDIAL_LA; return;
    default: break;
    }
    switch (im_unicode_syllabic_category(cp)) {
    case IM_SYLLABIC_CONSONANT:
    case IM_SYLLABIC_CONSONANT_PLACEHOLDER:
    case IM_SYLLABIC_VOWEL_INDEPENDENT:
    case IM_SYLLABIC_NUMBER: *kind = K_BASE; return;
    case IM_SYLLABIC_TONE_MARK: *kind = cp < 0x1080u ? K_TONE : K_SIGN; return; /* of Karen, and of Shan and others */
    case IM_SYLLABIC_VOWEL_DEPENDENT: break;
    default: return;
    }
    switch (im_unicode_syllabic_position(cp)) {
    case IM_POSITION_LEFT: *kind = K_LEFT; return;
    case IM_POSITION_TOP: *kind = K_ABOVE; return;
    case IM_POSITION_BOTTOM: *kind = K_BELOW; return;
    default: *kind = K_RIGHT; return;
    }
}

static size_t once(const im_gsub_glyph *g, size_t count, size_t i, uint8_t kind) { return at(g, count, i, kind) ? i + 1u : i; }

static bool is_kinzi(const im_gsub_glyph *g, size_t count) {
    return count > 2u && g[0].kind == K_RA && g[1].kind == K_ASAT && g[2].kind == K_HALANT;
}

/* The marks behind a vowel sign: anusvaras, and a dot below with an asat. */
static size_t myanmar_marks(const im_gsub_glyph *g, size_t count, size_t i) {
    i = many(g, count, i, K_ANUSVARA);
    if (at(g, count, i, K_DOT_BELOW)) i = once(g, count, i + 1u, K_ASAT);
    return i;
}

static size_t myanmar_syllable(const im_gsub_glyph *g, size_t count, bool *broken) {
    size_t i = is_kinzi(g, count) ? 3u : 0u;
    *broken = false;
    if (i < count && (is_letter(g[i].kind) || g[i].kind == K_CIRCLE)) ++i;
    else if (i > 0u) *broken = true;
    else if (g[0].kind == K_OTHER || is_joiner(g[0].kind)) return 1u;
    else { /* a sign without a letter has a circle of its own */
        *broken = true;
        return 1u;
    }
    while (at(g, count, i, K_HALANT)) {
        if (i + 1u >= count || !is_letter(g[i + 1u].kind)) return i + 1u;
        i += 2u;
    }
    const size_t bare = i;
    i = many(g, count, i, K_ASAT);
    i = once(g, count, i, K_MEDIAL_YA);
    i = once(g, count, i, K_ASAT);
    i = once(g, count, i, K_MEDIAL_RA);
    const size_t under = i;
    i = once(g, count, i, K_MEDIAL_WA);
    if (i > under || i == bare || g[i - 1u].kind != K_ASAT) i = once(g, count, i, K_MEDIAL_HA);
    i = once(g, count, i, K_MEDIAL_LA);
    if (i > under) i = once(g, count, i, K_ASAT); /* a medial Ra alone takes none */
    i = many(g, count, i, K_LEFT);
    i = many(g, count, i, K_ABOVE);
    i = many(g, count, i, K_BELOW);
    i = myanmar_marks(g, count, i);
    while (at(g, count, i, K_RIGHT)) {
        i = once(g, count, i + 1u, K_MEDIAL_HA);
        i = once(g, count, i, K_MEDIAL_LA);
        i = many(g, count, i, K_ASAT);
        i = many(g, count, i, K_ABOVE);
        i = myanmar_marks(g, count, i);
    }
    while (at(g, count, i, K_TONE)) {
        i = many(g, count, i + 1u, K_ANUSVARA);
        i = once(g, count, i, K_DOT_BELOW);
        i = once(g, count, i, K_ASAT);
    }
    i = many(g, count, i, K_SIGN);
    return i > 0u ? i : 1u;
}

/* The places in a syllable, from left to right. */
enum { P_LEFT_SIGN = 1, P_LEFT_MEDIAL, P_LETTER, P_BEHIND, P_BEFORE_BELOW, P_BELOW, P_AFTER_BELOW };

static void myanmar_before(im_script_run *run) {
    im_gsub_buffer *buf = run->buf;
    im_gsub_glyph *g = buf->items;
    for (size_t start = 0u; start < buf->count;) {
        const size_t end = im_script_syllable_end(buf, start);
        size_t letter = is_kinzi(g + start, end - start) ? start + 3u : start;
        for (size_t i = start; i < letter; ++i) g[i].place = P_BEHIND;
        for (size_t i = letter; i < end; ++i) {
            if (is_letter(g[i].kind) || g[i].kind == K_CIRCLE) {
                letter = i;
                break;
            }
        }
        uint8_t place = P_LETTER;
        for (size_t i = start > letter ? start : letter; i < end; ++i) {
            if (i == letter) {
                g[i].place = P_LETTER;
                place = P_BEHIND;
            } else if (g[i].kind == K_MEDIAL_RA) g[i].place = P_LEFT_MEDIAL;
            else if (g[i].kind == K_LEFT) g[i].place = P_LEFT_SIGN;
            else if (place == P_BEHIND && g[i].kind == K_BELOW) g[i].place = place = P_BELOW;
            else if (place == P_BELOW && g[i].kind == K_ANUSVARA) g[i].place = P_BEFORE_BELOW;
            else if (place == P_BELOW && g[i].kind != K_BELOW) g[i].place = place = P_AFTER_BELOW;
            else g[i].place = place;
        }
        for (size_t i = start + 1u; i < end; ++i) { /* glyphs of one place keep their order */
            size_t to = i;
            while (to > start && g[to - 1u].place > g[i].place) --to;
            if (to == i) continue;
            im_script_join(buf, to, i + 1u);
            im_script_move(buf, i, to);
        }
        start = end;
    }
}

static void myanmar_after(im_script_run *run, uint8_t step) {
    if (step == MYANMAR_FORMS) im_script_join_syllables(run->buf, 0u);
}

const im_script_shaper im_shaper_myanmar = {
    .features = myanmar_features, .feature_count = sizeof(myanmar_features) / sizeof(myanmar_features[0]), .classify = myanmar_classify,
    .syllable = myanmar_syllable, .before = myanmar_before, .after = myanmar_after, .last_step = MYANMAR_FORMS, .circle = K_CIRCLE, .narrow_marks = true, .repha = 0u
};

/* ---- Thai and Lao ---- */

enum { THAI_FORMS = 1u };

/* Kinds: K_ABOVE a tone mark or another sign over the letter, K_ANUSVARA the ring of an AM, K_RIGHT its other part. */
static void thai_classify(uint32_t script, uint32_t cp, uint8_t *kind, uint8_t *place) {
    (void)script;
    const uint32_t c = cp & ~0x80u; /* Lao stands where Thai does, 128 further on */
    *place = 0u;
    *kind = common_kind(cp);
    if (c == 0x0E4Du) *kind = K_ANUSVARA;
    else if (c == 0x0E32u) *kind = K_RIGHT;
    else if (c == 0x0E38u || c == 0x0E39u || c == 0x0E3Au || c == 0x0E3Cu) {
        *kind = K_BELOW;
        *place = c == 0x0E3Au; /* the dot */
    }
    else if (im_unicode_syllabic_category(cp) == IM_SYLLABIC_CONSONANT) *kind = K_BASE;
    else if (c == 0x0E31u || (c >= 0x0E34u && c <= 0x0E37u) || c == 0x0E3Bu || (c >= 0x0E47u && c <= 0x0E4Eu)) *kind = K_ABOVE;
}

static bool is_thai_mark(uint8_t kind) { return kind == K_ABOVE || kind == K_BELOW || kind == K_ANUSVARA; }

static size_t thai_syllable(const im_gsub_glyph *g, size_t count, bool *broken) {
    size_t i = 0u;
    *broken = is_thai_mark(g[0].kind);
    if (*broken) i = g[0].kind == K_ANUSVARA && at(g, count, 1u, K_RIGHT) && g[1].byte_offset == g[0].byte_offset ? 2u : 1u;
    else if (g[0].kind != K_BASE && g[0].kind != K_CIRCLE) return 1u;
    else { /* what stands under the letter comes first */
        i = many(g, count, 1u, K_BELOW);
        while (i < count && (g[i].kind == K_ABOVE || g[i].kind == K_ANUSVARA)) ++i;
    }
    return i;
}

/* The ring of an AM goes under the signs that were written over the letter before it, and a dot below under the vowel sign below. */
static void thai_before(im_script_run *run) {
    im_gsub_buffer *buf = run->buf;
    im_gsub_glyph *g = buf->items;
    for (size_t i = 1u; i < buf->count; ++i) {
        const bool ring = g[i].kind == K_ANUSVARA && at(g, buf->count, i + 1u, K_RIGHT) && g[i + 1u].byte_offset == g[i].byte_offset;
        const bool vowel = g[i].kind == K_BELOW && g[i].place == 0u;
        size_t to = i;
        while (to > 0u && g[to - 1u].syllable == g[i].syllable
               && ((ring && (g[to - 1u].kind == K_ABOVE || g[to - 1u].kind == K_ANUSVARA)) || (vowel && g[to - 1u].place != 0u))) --to;
        if (to == i) continue;
        im_script_join(buf, to, i + 1u);
        im_script_move(buf, i, to);
    }
}

static void thai_after(im_script_run *run, uint8_t step) {
    if (step == THAI_FORMS) im_script_join_syllables(run->buf, 0u);
}

const im_script_shaper im_shaper_thai = {
    .features = NULL, .feature_count = 0u, .classify = thai_classify, .syllable = thai_syllable, .before = thai_before, .after = thai_after,
    .last_step = THAI_FORMS, .circle = K_CIRCLE, .plain_marks = true, .repha = 0u
};
