/* Impossible UI: the scripts that have no shaper of their own, after Microsoft's rules of the Universal Shaping Engine. What a character
   does comes from two tables of Unicode, so a script needs no line of code here. */
#include "shape_script.h"
#include "../parts/unicode/unicode.h"

/* What a character does. The order from K_MARK on is the order in a syllable. */
enum {
    K_OTHER = 0, K_BASE, K_CIRCLE, K_REPHA, K_PREFIX, K_HALANT, K_ZWNJ, K_ZWJ, K_SUBJOINED,
    K_MARK, K_MEDIAL, K_VOWEL, K_SIGN, K_FINAL, K_FINAL_SIGN,
    K_TONE,  /* also after a final */
    K_STOPPED, /* not after a vowel sign */
    K_KILLER, /* after a vowel sign only in the order of the sides */
    K_NUMBER, K_NUMBER_JOINER
};

/* On which side of its letter it stands, in the order in which signs of a kind are written. */
enum { P_NONE = 0, P_LEFT, P_ABOVE, P_BELOW, P_RIGHT, P_ALONE /* on the line behind it, with a place of its own in the text */ };

enum { M_REPH = 1u, M_PREF = 2u, GLYPH_SHIFT = 16u /* above the masks: the glyph as it came to the repha */ };
enum { STEP_FIRST = 1u, STEP_REPH = 2u, STEP_PREF = 3u, STEP_LETTERS = 4u, STEP_FORMS = 5u };

static const im_script_feature features[] = {
    { IM_OT_TAG('l', 'o', 'c', 'l'), 0u, STEP_FIRST, true },   { IM_OT_TAG('c', 'c', 'm', 'p'), 0u, STEP_FIRST, true },
    { IM_OT_TAG('n', 'u', 'k', 't'), 0u, STEP_FIRST, true },   { IM_OT_TAG('a', 'k', 'h', 'n'), 0u, STEP_FIRST, true },
    { IM_OT_TAG('r', 'p', 'h', 'f'), M_REPH, STEP_REPH, true }, { IM_OT_TAG('p', 'r', 'e', 'f'), M_PREF, STEP_PREF, true },
    { IM_OT_TAG('r', 'k', 'r', 'f'), 0u, STEP_LETTERS, true }, { IM_OT_TAG('a', 'b', 'v', 'f'), 0u, STEP_LETTERS, true },
    { IM_OT_TAG('b', 'l', 'w', 'f'), 0u, STEP_LETTERS, true }, { IM_OT_TAG('h', 'a', 'l', 'f'), 0u, STEP_LETTERS, true },
    { IM_OT_TAG('p', 's', 't', 'f'), 0u, STEP_LETTERS, true }, { IM_OT_TAG('v', 'a', 't', 'u'), 0u, STEP_LETTERS, true },
    { IM_OT_TAG('c', 'j', 'c', 't'), 0u, STEP_LETTERS, true }, { IM_OT_TAG('a', 'b', 'v', 's'), 0u, STEP_FORMS, false },
    { IM_OT_TAG('b', 'l', 'w', 's'), 0u, STEP_FORMS, false },  { IM_OT_TAG('h', 'a', 'l', 'n'), 0u, STEP_FORMS, false },
    { IM_OT_TAG('p', 'r', 'e', 's'), 0u, STEP_FORMS, false },  { IM_OT_TAG('p', 's', 't', 's'), 0u, STEP_FORMS, false },
};

static uint8_t side_of(uint32_t cp) {
    switch (im_unicode_syllabic_position(cp)) {
    case IM_POSITION_LEFT:
    case IM_POSITION_TOP_AND_LEFT:
    case IM_POSITION_BOTTOM_AND_LEFT:
    case IM_POSITION_LEFT_AND_RIGHT:
    case IM_POSITION_TOP_AND_LEFT_AND_RIGHT: return P_LEFT;
    case IM_POSITION_TOP:
    case IM_POSITION_TOP_AND_BOTTOM:
    case IM_POSITION_TOP_AND_RIGHT:
    case IM_POSITION_TOP_AND_BOTTOM_AND_RIGHT: return P_ABOVE;
    case IM_POSITION_BOTTOM:
    case IM_POSITION_BOTTOM_AND_RIGHT:
    case IM_POSITION_OVERSTRUCK: return P_BELOW;
    default: return P_RIGHT;
    }
}

static void classify(uint32_t script, uint32_t cp, uint8_t *kind, uint8_t *place) {
    *kind = K_OTHER;
    *place = P_NONE;
    if (cp == 0x10A0Du) { /* the double ring of Kharoshthi comes after the vowel sign, as a sign of its own */
        *kind = K_SIGN;
        *place = P_BELOW;
        return;
    }
    if (cp == 0x25CCu) {
        *kind = K_CIRCLE;
        return;
    }
    if (cp == 0x200Cu || cp == 0x200Du) {
        *kind = cp == 0x200Cu ? K_ZWNJ : K_ZWJ;
        return;
    }
    switch (im_unicode_syllabic_category(cp)) {
    case IM_SYLLABIC_CONSONANT:
    case IM_SYLLABIC_CONSONANT_DEAD:
    case IM_SYLLABIC_CONSONANT_HEAD_LETTER:
    case IM_SYLLABIC_CONSONANT_PLACEHOLDER:
    case IM_SYLLABIC_VOWEL_INDEPENDENT:
    case IM_SYLLABIC_VOWEL:
    case IM_SYLLABIC_TONE_LETTER:
    case IM_SYLLABIC_AVAGRAHA:
    case IM_SYLLABIC_NUMBER: *kind = K_BASE; return;
    case IM_SYLLABIC_BRAHMI_JOINING_NUMBER: *kind = K_NUMBER; return;
    case IM_SYLLABIC_NUMBER_JOINER: *kind = K_NUMBER_JOINER; return;
    case IM_SYLLABIC_CONSONANT_PRECEDING_REPHA:
    case IM_SYLLABIC_CONSONANT_PREFIXED: *kind = K_REPHA; return;
    case IM_SYLLABIC_CONSONANT_WITH_STACKER: *kind = K_PREFIX; return;
    case IM_SYLLABIC_VIRAMA:
    case IM_SYLLABIC_INVISIBLE_STACKER: *kind = K_HALANT; return;
    case IM_SYLLABIC_CONSONANT_SUBJOINED: *kind = K_SUBJOINED; break;
    case IM_SYLLABIC_NUKTA:
    case IM_SYLLABIC_GEMINATION_MARK:
    case IM_SYLLABIC_CONSONANT_KILLER: *kind = K_MARK; break;
    case IM_SYLLABIC_CONSONANT_MEDIAL:
    case IM_SYLLABIC_CONSONANT_INITIAL_POSTFIXED: *kind = K_MEDIAL; break;
    case IM_SYLLABIC_PURE_KILLER: *kind = script == IM_OT_TAG('c', 'a', 'k', 'm') ? K_STOPPED : K_KILLER; break;
    case IM_SYLLABIC_TONE_MARK: *kind = K_TONE; break;
    case IM_SYLLABIC_VOWEL_DEPENDENT: *kind = im_unicode_syllabic_position(cp) == IM_POSITION_VISUAL_ORDER_LEFT ? K_BASE : K_VOWEL; break;
    case IM_SYLLABIC_BINDU:
    case IM_SYLLABIC_VISARGA:
    case IM_SYLLABIC_CANTILLATION_MARK:
    case IM_SYLLABIC_REGISTER_SHIFTER: *kind = K_SIGN; break;
    case IM_SYLLABIC_CONSONANT_FINAL:
    case IM_SYLLABIC_CONSONANT_SUCCEEDING_REPHA: *kind = K_FINAL; break;
    case IM_SYLLABIC_SYLLABLE_MODIFIER: *kind = K_FINAL_SIGN; break;
    default: return;
    }
    *place = cp == 0x0F7Fu || (cp >= 0xABDBu && cp <= 0xABE2u) ? P_ALONE : side_of(cp); /* a Tibetan visarga, the finals of Meetei Mayek */
}

static bool is_base(uint8_t kind) { return kind == K_BASE || kind == K_CIRCLE; }

static size_t syllable(const im_gsub_glyph *g, size_t count, bool *broken) {
    size_t i = 0u;
    *broken = false;
    if (g[0].kind == K_NUMBER) {
        for (i = 1u; i < count && g[i].kind == K_NUMBER_JOINER;) i += i + 1u < count && g[i + 1u].kind == K_NUMBER ? 2u : 1u;
        return i;
    }
    if (g[0].kind == K_NUMBER_JOINER) {
        *broken = true;
        return 1u;
    }
    if (g[0].kind == K_REPHA || g[0].kind == K_PREFIX) ++i;
    if (i < count && is_base(g[i].kind)) ++i;
    else if (g[i < count ? i : 0u].kind == K_OTHER && i == 0u) return 1u;
    else if (g[0].kind == K_ZWNJ || g[0].kind == K_ZWJ) return 1u;
    else if (g[0].kind == K_PREFIX) return 1u;
    else *broken = true;
    /* More letters, bound by a halant or in their joined form. */
    for (;;) {
        while (i < count && g[i].kind == K_MARK) ++i;
        if (i < count && g[i].kind == K_SUBJOINED) {
            ++i;
            continue;
        }
        if (i < count && g[i].kind == K_HALANT) {
            ++i;
            if (i < count && (g[i].kind == K_ZWJ || g[i].kind == K_ZWNJ)) ++i;
            if (i < count && is_base(g[i].kind) && g[i - 1u].kind != K_ZWNJ) {
                ++i;
                continue;
            }
            return i;
        }
        break;
    }
    /* The signs, by kind. Signs of one kind come in any order, and a vowel sign may have a virama as its second part. */
    uint8_t kind = 0u, place = 0u;
    bool vowel = false;
    for (; i < count; ++i) {
        const uint8_t next = g[i].kind;
        if (next == K_TONE) {
            if (kind < K_SIGN) kind = K_SIGN;
        } else if (next == K_KILLER) {
            if (kind == K_VOWEL && g[i].place < place) break;
            if (kind < K_VOWEL) kind = K_VOWEL;
        } else if (next == K_STOPPED) {
            if (vowel) break;
        } else if (next == K_HALANT ? kind != K_VOWEL : next < K_MEDIAL || next > K_KILLER || next < kind) break;
        else if (next == K_SIGN && kind == K_SIGN && g[i].place < place) break;
        else if (next != K_HALANT) kind = next;
        place = g[i].place;
        vowel |= next == K_VOWEL;
    }
    return i > 0u ? i : 1u;
}

static void before(im_script_run *run) {
    im_gsub_buffer *buf = run->buf;
    for (size_t start = 0u; start < buf->count;) {
        const size_t end = im_script_syllable_end(buf, start);
        const size_t reph = buf->items[start].kind == K_REPHA ? 1u : 3u;
        for (size_t i = start; i < end; ++i) buf->items[i].forms |= M_PREF | (i < start + reph ? M_REPH : 0u);
        start = end;
    }
}

static bool is_halant(const im_gsub_glyph *g) { return g->kind == K_HALANT && !(g->state & IM_GLYPH_LIGATED); }

static void reorder(im_gsub_buffer *buf, size_t start, size_t end) {
    im_gsub_glyph *g = buf->items;
    if (g[start].kind == K_REPHA && end - start > 1u) { /* behind the letters, before every sign and a halant that is seen */
        for (size_t i = start + 1u; i < end; ++i) {
            const bool behind = g[i].kind >= K_MEDIAL || is_halant(&g[i]);
            if (!behind && i + 1u < end) continue;
            const size_t to = behind ? i - 1u : i;
            im_script_join(buf, start, to + 1u);
            im_script_move(buf, start, to);
            break;
        }
    }
    size_t to = start;
    for (size_t i = start; i < end; ++i) { /* what stands on the left goes there */
        if (is_halant(&g[i])) to = i + 1u;
        else if ((g[i].kind == K_VOWEL || g[i].kind == K_SIGN) && g[i].place == P_LEFT && to < i) {
            im_script_join(buf, to, i + 1u);
            im_script_move(buf, i, to);
        }
    }
}

static void after(im_script_run *run, uint8_t step) {
    im_gsub_buffer *buf = run->buf;
    for (size_t start = 0u; start < buf->count;) {
        const size_t end = im_script_syllable_end(buf, start);
        im_gsub_glyph *g = buf->items;
        if (step == STEP_FIRST) for (size_t i = start; i < end; ++i) g[i].forms |= (uint32_t)g[i].glyph_id << GLYPH_SHIFT;
        if (step == STEP_REPH) { /* another glyph for a letter and its halant is a repha. The letter's own glyph again is the letter. */
            for (size_t i = start; i < end && (g[i].forms & M_REPH); ++i) {
                if ((g[i].state & IM_GLYPH_SUBSTITUTED) && g[i].kind != K_REPHA && g[i].glyph_id != g[i].forms >> GLYPH_SHIFT) {
                    g[i].kind = K_REPHA;
                    break;
                }
            }
        }
        if (step == STEP_PREF) {
            for (size_t i = start; i < end; ++i) {
                if (g[i].state & IM_GLYPH_SUBSTITUTED && g[i].kind != K_REPHA) {
                    g[i].kind = K_VOWEL;
                    g[i].place = P_LEFT;
                    break;
                }
            }
        }
        if (step == STEP_FIRST || step == STEP_REPH) for (size_t i = start; i < end; ++i) g[i].state &= (uint8_t)~IM_GLYPH_SUBSTITUTED;
        if (step == STEP_LETTERS) reorder(buf, start, end);
        start = end;
    }
    /* New Tai Lue is written as it is seen, letter by letter. */
    if (step == STEP_FORMS && run->script != IM_OT_TAG('t', 'a', 'l', 'u')) im_script_join_syllables(buf, P_ALONE);
}

const im_script_shaper im_shaper_universal = {
    .features = features, .feature_count = sizeof(features) / sizeof(features[0]), .classify = classify, .syllable = syllable,
    .before = before, .after = after, .last_step = STEP_FORMS, .circle = K_CIRCLE, .narrow_marks = true, .repha = K_REPHA
};
