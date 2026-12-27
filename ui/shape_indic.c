/* Impossible UI: the nine scripts of India that OpenType shapes alike: Devanagari, Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu,
   Kannada and Malayalam. A syllable is found, its signs are put in the order in which they stand, the font's tables join them, and what
   depends on what was joined moves once more. After Microsoft's "Developing OpenType Fonts" for these scripts and what DirectWrite does. */
#include "shape_script.h"
#include "../parts/unicode/unicode.h"

/* What a character does in a syllable. */
enum {
    K_OTHER = 0, K_LETTER, K_RA, K_VOWEL, K_NUKTA, K_VIRAMA, K_ZWNJ, K_ZWJ, K_MATRA, K_SYLLABLE_SIGN, K_TAMIL_RING, K_ACCENT, K_PLACEHOLDER,
    K_CIRCLE, K_REGISTER, K_REPHA, K_STACKER, K_MEDIAL, K_SYMBOL, K_MATRA_AFTER
};

/* Where a glyph stands in its syllable, from the left. */
enum {
    P_START = 0, P_REPH, P_PRE_MATRA, P_PRE, P_BASE, P_AFTER_MAIN, P_ABOVE, P_BEFORE_SUB, P_BELOW, P_AFTER_SUB, P_BEFORE_POST, P_POST,
    P_AFTER_POST, P_SIGN, P_END
};

/* The features that are only for some of the glyphs. */
enum { M_REPH = 1u, M_PREF = 2u, M_BELOW = 4u, M_ABOVE = 8u, M_HALF = 16u, M_POST = 32u, M_INIT = 64u, M_VATU = 128u };

enum { STEP_BEFORE = 1u, STEP_BASIC = 2u, STEP_REORDER = 12u, STEP_FORMS = 13u, STEP_LAST = 14u };

static const im_script_feature features[] = {
    { IM_OT_TAG('l', 'o', 'c', 'l'), 0u, STEP_BEFORE, true },      { IM_OT_TAG('c', 'c', 'm', 'p'), 0u, STEP_BEFORE, true },
    { IM_OT_TAG('n', 'u', 'k', 't'), 0u, 2u, true },               { IM_OT_TAG('a', 'k', 'h', 'n'), 0u, 3u, true },
    { IM_OT_TAG('r', 'p', 'h', 'f'), M_REPH, 4u, true },           { IM_OT_TAG('r', 'k', 'r', 'f'), 0u, 5u, true },
    { IM_OT_TAG('p', 'r', 'e', 'f'), M_PREF, 6u, true },           { IM_OT_TAG('b', 'l', 'w', 'f'), M_BELOW, 7u, true },
    { IM_OT_TAG('a', 'b', 'v', 'f'), M_ABOVE, 8u, true },          { IM_OT_TAG('h', 'a', 'l', 'f'), M_HALF, 9u, true },
    { IM_OT_TAG('p', 's', 't', 'f'), M_POST, 10u, true },          { IM_OT_TAG('v', 'a', 't', 'u'), M_VATU, 11u, true },
    { IM_OT_TAG('c', 'j', 'c', 't'), 0u, STEP_REORDER, true },     { IM_OT_TAG('i', 'n', 'i', 't'), M_INIT, STEP_FORMS, true },
    { IM_OT_TAG('p', 'r', 'e', 's'), 0u, STEP_FORMS, true },       { IM_OT_TAG('a', 'b', 'v', 's'), 0u, STEP_FORMS, true },
    { IM_OT_TAG('b', 'l', 'w', 's'), 0u, STEP_FORMS, true },       { IM_OT_TAG('p', 's', 't', 's'), 0u, STEP_FORMS, true },
    { IM_OT_TAG('h', 'a', 'l', 'n'), 0u, STEP_FORMS, true },
};

/* What differs from script to script. reph: where the Ra at the beginning goes; explicit_reph: only with a joiner behind it;
   right, top, bottom: the places of the vowel signs on those sides. */
typedef struct indic_script {
    uint32_t tag;
    uint8_t reph;
    bool explicit_reph;
    uint8_t right, top, bottom;
} indic_script;

static const indic_script scripts[] = {
    { IM_OT_TAG('d', 'e', 'v', 'a'), P_BEFORE_POST, false, P_AFTER_SUB, P_AFTER_SUB, P_AFTER_SUB },
    { IM_OT_TAG('b', 'e', 'n', 'g'), P_AFTER_SUB, false, P_AFTER_POST, P_AFTER_SUB, P_AFTER_SUB },
    { IM_OT_TAG('g', 'u', 'r', 'u'), P_BEFORE_SUB, false, P_AFTER_POST, P_AFTER_POST, P_AFTER_POST },
    { IM_OT_TAG('g', 'u', 'j', 'r'), P_BEFORE_POST, false, P_AFTER_POST, P_AFTER_SUB, P_AFTER_POST },
    { IM_OT_TAG('o', 'r', 'y', 'a'), P_AFTER_MAIN, false, P_AFTER_POST, P_AFTER_MAIN, P_AFTER_SUB },
    { IM_OT_TAG('t', 'a', 'm', 'l'), P_AFTER_POST, false, P_AFTER_POST, P_AFTER_SUB, P_AFTER_POST },
    { IM_OT_TAG('t', 'e', 'l', 'u'), P_AFTER_POST, true, P_BEFORE_SUB, P_BEFORE_SUB, P_BEFORE_SUB },
    { IM_OT_TAG('k', 'n', 'd', 'a'), P_AFTER_POST, false, P_BEFORE_SUB, P_BEFORE_SUB, P_BEFORE_SUB },
    { IM_OT_TAG('m', 'l', 'y', 'm'), P_AFTER_MAIN, false, P_AFTER_POST, P_AFTER_SUB, P_AFTER_POST },
};

static const indic_script *script_of(uint32_t tag) {
    for (size_t i = 0u; i < sizeof(scripts) / sizeof(scripts[0]); ++i) if (scripts[i].tag == tag) return &scripts[i];
    return &scripts[0];
}

static bool is_letter(uint8_t kind) {
    return kind == K_LETTER || kind == K_RA || kind == K_STACKER || kind == K_VOWEL || kind == K_PLACEHOLDER || kind == K_CIRCLE;
}

static bool is_joiner(uint8_t kind) { return kind == K_ZWJ || kind == K_ZWNJ; }

static bool is_matra(uint8_t kind) { return kind == K_MATRA || kind == K_MATRA_AFTER; }

static void classify(uint32_t script, uint32_t cp, uint8_t *kind, uint8_t *place) {
    const indic_script *s = script_of(script);
    *place = P_END;
    *kind = K_OTHER;
    if (cp == 0x0B55u) { /* Odia's line above the syllable comes last of all */
        *kind = K_MATRA;
        return;
    }
    if (cp == 0x09FCu || cp == 0x0C80u || cp == 0x0D04u) { /* signs that stand on the line, alone */
        *kind = K_SYMBOL;
        return;
    }
    if (cp == 0x200Cu || cp == 0x200Du) {
        *kind = cp == 0x200Cu ? K_ZWNJ : K_ZWJ;
        return;
    }
    if (cp == 0x25CCu) {
        *kind = K_CIRCLE;
        *place = P_BASE;
        return;
    }
    if (cp == 0x00A0u || (cp >= 0x2010u && cp <= 0x2014u) || cp == 0x00D7u) {
        *kind = K_PLACEHOLDER;
        *place = P_BASE;
        return;
    }
    switch (im_unicode_syllabic_category(cp)) {
    case IM_SYLLABIC_CONSONANT:
    case IM_SYLLABIC_CONSONANT_DEAD:
        /* The Ra of each script stands at the same place of its block, and Assamese has one more. */
        *kind = ((cp & 0x7Fu) == 0x30u && cp < 0x0D80u) || cp == 0x09F0u ? K_RA : K_LETTER;
        *place = P_BASE;
        break;
    case IM_SYLLABIC_CONSONANT_WITH_STACKER:
        *kind = K_STACKER;
        *place = P_BASE;
        break;
    case IM_SYLLABIC_CONSONANT_PLACEHOLDER:
    case IM_SYLLABIC_NUMBER:
        *kind = K_PLACEHOLDER;
        *place = P_BASE;
        break;
    case IM_SYLLABIC_VOWEL_INDEPENDENT:
        *kind = K_VOWEL;
        *place = P_BASE;
        break;
    case IM_SYLLABIC_CONSONANT_PRECEDING_REPHA: *kind = K_REPHA; break;
    case IM_SYLLABIC_CONSONANT_MEDIAL: *kind = K_MEDIAL; break;
    case IM_SYLLABIC_NUKTA: *kind = K_NUKTA; break;
    case IM_SYLLABIC_VIRAMA: *kind = K_VIRAMA; break;
    case IM_SYLLABIC_GEMINATION_MARK:
    case IM_SYLLABIC_BINDU:
    case IM_SYLLABIC_VISARGA:
    case IM_SYLLABIC_SYLLABLE_MODIFIER:
    case IM_SYLLABIC_TONE_MARK:
    case IM_SYLLABIC_PURE_KILLER:
        *kind = cp == 0x0B82u ? K_TAMIL_RING : K_SYLLABLE_SIGN;
        *place = cp == 0x0B01u ? P_BEFORE_SUB : P_SIGN; /* Odia's Candrabindu stands before the letters below */
        break;
    case IM_SYLLABIC_CANTILLATION_MARK:
        *kind = K_ACCENT;
        *place = P_SIGN;
        break;
    case IM_SYLLABIC_AVAGRAHA:
        *kind = K_SYMBOL;
        *place = P_SIGN;
        break;
    case IM_SYLLABIC_VOWEL_DEPENDENT:
        *kind = K_MATRA;
        switch (im_unicode_syllabic_position(cp)) {
        case IM_POSITION_LEFT: *place = P_PRE_MATRA; break;
        case IM_POSITION_TOP: *place = s->top; break;
        case IM_POSITION_BOTTOM: *place = cp == 0x0D62u || cp == 0x0D63u ? P_AFTER_SUB : s->bottom; break;
        default:
            *place = s->right;
            /* Telugu's and Kannada's long signs on the right stand behind the letters below. */
            if (script == IM_OT_TAG('t', 'e', 'l', 'u') && cp > 0x0C42u) *place = P_AFTER_SUB;
            if (script == IM_OT_TAG('k', 'n', 'd', 'a') && cp >= 0x0CC3u && cp <= 0x0CD6u) *place = P_AFTER_SUB;
            break;
        }
        break;
    default: break;
    }
}

/* ---- Syllables ---- */

typedef struct reader { const im_gsub_glyph *g; size_t count; } reader;

static uint8_t kind_at(const reader *r, size_t i) { return i < r->count ? r->g[i].kind : (uint8_t)K_OTHER; }

static size_t past_nukta(const reader *r, size_t i) { /* n: ((ZWNJ? RS)? (N N?)?) */
    size_t k = i;
    if (kind_at(r, k) == K_ZWNJ && kind_at(r, k + 1u) == K_REGISTER) k += 2u;
    else if (kind_at(r, k) == K_REGISTER) ++k;
    for (int n = 0; n < 2 && kind_at(r, k) == K_NUKTA; ++n) ++k;
    return k;
}

static bool is_sign(uint8_t kind) { return kind == K_SYLLABLE_SIGN || kind == K_TAMIL_RING; }
static bool is_consonant(uint8_t kind) { return kind == K_LETTER || kind == K_RA; }

/* A consonant with its joiner and its nukta, or i when none stands there. */
static size_t past_consonant(const reader *r, size_t i) {
    if (!is_consonant(kind_at(r, i))) return i;
    ++i;
    if (kind_at(r, i) == K_ZWJ) {
        /* The joiner is of the letter only when a nukta or nothing that would take it follows. */
        ++i;
    }
    return past_nukta(r, i);
}

/* A virama that binds the next consonant: z? H (ZWJ N?)?, or i. */
static size_t past_virama(const reader *r, size_t i) {
    size_t k = i;
    if (is_joiner(kind_at(r, k))) ++k;
    if (kind_at(r, k) != K_VIRAMA) return i;
    ++k;
    if (kind_at(r, k) == K_ZWJ) {
        ++k;
        if (kind_at(r, k) == K_NUKTA) ++k;
    }
    return k;
}

/* The rest of a syllable after its first letter. */
static size_t past_tail(const reader *r, size_t i) {
    for (;;) { /* more consonants, each bound by a virama */
        size_t v = past_virama(r, i);
        if (v == i) break;
        size_t c = past_consonant(r, v);
        if (c == v) break;
        i = c;
    }
    if (kind_at(r, i) == K_MEDIAL) ++i;
    size_t v = past_virama(r, i);
    if (v != i) i = v;
    if (v != i || (i > 0u && kind_at(r, i - 1u) == K_VIRAMA)) {
        if (kind_at(r, i) == K_ZWNJ) ++i;
    } else {
        for (;;) { /* vowel signs: z* M N? H? */
            size_t k = i;
            while (is_joiner(kind_at(r, k))) ++k;
            if (is_sign(kind_at(r, k)) && kind_at(r, k + 1u) == K_MATRA_AFTER) ++k;
            if (!is_matra(kind_at(r, k))) break;
            ++k;
            if (kind_at(r, k) == K_NUKTA) ++k;
            if (kind_at(r, k) == K_VIRAMA) ++k;
            i = k;
        }
    }
    size_t k = i;
    if (is_joiner(kind_at(r, k))) ++k;
    if (is_sign(kind_at(r, k)) && !(kind_at(r, k) == K_TAMIL_RING && k > 0u && kind_at(r, k - 1u) == K_VIRAMA)) { /* that ring needs a vowel */
        ++k;
        if (is_sign(kind_at(r, k))) ++k;
        if (kind_at(r, k) == K_ZWNJ) ++k;
        i = k;
    }
    while (kind_at(r, i) == K_ACCENT) ++i;
    return i;
}

static size_t syllable(const im_gsub_glyph *glyphs, size_t count, bool *broken) {
    const reader r = { glyphs, count };
    size_t i = 0u;
    *broken = false;
    if (kind_at(&r, 0u) == K_REPHA || kind_at(&r, 0u) == K_STACKER) ++i;
    if (is_consonant(kind_at(&r, i))) {
        i = past_consonant(&r, i);
        return past_tail(&r, i);
    }
    /* A Ra with a virama before a vowel or a circle: the Ra is its reph. (Before a consonant it was read above.) */
    if (kind_at(&r, i) == K_PLACEHOLDER) return past_tail(&r, past_nukta(&r, i + 1u));
    if (kind_at(&r, i) == K_VOWEL || kind_at(&r, i) == K_CIRCLE) {
        i = past_nukta(&r, i + 1u);
        if (kind_at(&r, i) == K_ZWJ && kind_at(&r, i + 1u) != K_VIRAMA) return i + 1u;
        return past_tail(&r, i);
    }
    if (kind_at(&r, i) == K_SYMBOL) {
        ++i;
        if (kind_at(&r, i) == K_NUKTA) ++i;
        if (is_joiner(kind_at(&r, i)) && is_sign(kind_at(&r, i + 1u))) ++i;
        for (int n = 0; n < 2 && is_sign(kind_at(&r, i)); ++n) ++i;
        while (kind_at(&r, i) == K_ACCENT) ++i;
        return i;
    }
    if (kind_at(&r, i) == K_OTHER) return i + 1u;
    size_t end = past_tail(&r, past_nukta(&r, i));
    if (end == i || (end == 1u && is_joiner(kind_at(&r, 0u)))) return end > 0u ? end : 1u;
    *broken = true;
    return end;
}

/* ---- The first order ---- */

static uint16_t virama_of(const im_script_run *run) {
    static const uint16_t viramas[] = { 0x094Du, 0x09CDu, 0x0A4Du, 0x0ACDu, 0x0B4Du, 0x0BCDu, 0x0C4Du, 0x0CCDu, 0x0D4Du };
    return im_font_glyph_index(run->font, viramas[script_of(run->script) - scripts]);
}

static bool would_both(const im_script_run *run, uint32_t feature, const uint16_t *three) {
    return im_script_would(run, feature, three, 2u) || im_script_would(run, feature, three + 1u, 2u);
}

/* Where the font puts a consonant that is not the main one: below, behind, or nowhere of its own. */
static uint8_t place_of_consonant(const im_script_run *run, uint16_t glyph, uint16_t virama, bool nukta) {
    const uint32_t tag = run->script;
    /* With a nukta it is another letter, for which the fonts of these two have no form below. */
    if (nukta && (tag == IM_OT_TAG('o', 'r', 'y', 'a') || tag == IM_OT_TAG('k', 'n', 'd', 'a'))) return P_BASE;
    const uint16_t three[3] = { virama, glyph, virama };
    if (would_both(run, IM_OT_TAG('b', 'l', 'w', 'f'), three) || would_both(run, IM_OT_TAG('v', 'a', 't', 'u'), three)) return P_BELOW;
    if (would_both(run, IM_OT_TAG('p', 's', 't', 'f'), three) || would_both(run, IM_OT_TAG('p', 'r', 'e', 'f'), three)) return P_POST;
    return P_BASE;
}

static void sort_by_place(im_gsub_buffer *buf, size_t start, size_t end) {
    for (size_t i = start + 1u; i < end; ++i) {
        size_t to = i;
        while (to > start && buf->items[to - 1u].place > buf->items[i].place) --to;
        if (to < i) {
            im_script_move(buf, i, to);
        }
    }
}

static void first_order(im_script_run *run, size_t start, size_t end) {
    const indic_script *s = script_of(run->script);
    im_gsub_glyph *g = run->buf->items;
    if (s->tag == IM_OT_TAG('k', 'n', 'd', 'a') && start + 3u <= end && g[start].kind == K_RA && g[start + 1u].kind == K_VIRAMA && g[start + 2u].kind == K_ZWJ) {
        /* Kannada writes Ra, virama, joiner for a Ra that is no reph, and the tables want the joiner first. */
        im_script_join(run->buf, start + 1u, start + 3u);
        im_script_move(run->buf, start + 1u, start + 2u);
    }
    /* The main letter: the last consonant that the font does not put below or behind. */
    size_t base = end, limit = start;
    bool reph = false;
    if (start + 3u <= end && g[start].kind == K_RA && g[start + 1u].kind == K_VIRAMA && (s->explicit_reph ? g[start + 2u].kind == K_ZWJ : !is_joiner(g[start + 2u].kind))) {
        const uint16_t three[3] = { g[start].glyph_id, g[start + 1u].glyph_id, g[start + 2u].glyph_id };
        if (im_script_would(run, IM_OT_TAG('r', 'p', 'h', 'f'), three, 2u) || (s->explicit_reph && im_script_would(run, IM_OT_TAG('r', 'p', 'h', 'f'), three, 3u))) {
            limit = start + 2u;
            while (limit < end && is_joiner(g[limit].kind)) ++limit;
            base = start;
            reph = true;
        }
    } else if (g[start].kind == K_REPHA) {
        limit = start + 1u;
        while (limit < end && is_joiner(g[limit].kind)) ++limit;
        base = start;
        reph = true;
    }
    bool below = false;
    for (size_t i = end; i > limit;) {
        --i;
        if (is_letter(g[i].kind)) {
            base = i;
            if (g[i].place != P_BELOW && (g[i].place != P_POST || (below && s->tag != IM_OT_TAG('t', 'e', 'l', 'u')))) break;
            if (g[i].place == P_BELOW) below = true;
        } else if (i > start && g[i].kind == K_ZWJ && g[i - 1u].kind == K_VIRAMA) {
            break; /* the letters before an explicit half form have no other main letter */
        }
    }
    if (reph && base == start) {
        size_t i = limit;
        while (i < end && !is_letter(g[i].kind)) ++i;
        if (i < end) base = end; /* only half forms follow: they carry it */
        else if (limit - base <= 2u) reph = false; /* a Ra alone is the letter itself */
    }

    for (size_t i = start; i < base; ++i) if (g[i].place > P_PRE) g[i].place = P_PRE;
    if (base < end) g[base].place = P_BASE;
    if (reph) g[start].place = P_REPH;

    if (!run->new_tables) {
        /* The older tables want the virama behind the consonant that it binds: move the first one after the main letter to the last. */
        bool keep = s->tag == IM_OT_TAG('m', 'l', 'y', 'm');
        for (size_t i = base + 1u; i < end; ++i) {
            if (g[i].kind != K_VIRAMA) continue;
            size_t to = end - 1u;
            while (to > i && !is_letter(g[to].kind) && !(keep && g[to].kind == K_VIRAMA)) --to;
            if (g[to].kind != K_VIRAMA && to > i) im_script_move(run->buf, i, to);
            break;
        }
    }
    /* What has no place of its own goes with what stands before it. */
    uint8_t last = P_START;
    for (size_t i = start; i < end; ++i) {
        if (is_joiner(g[i].kind) || g[i].kind == K_NUKTA || g[i].kind == K_REGISTER || g[i].kind == K_MEDIAL || g[i].kind == K_VIRAMA) {
            g[i].place = last;
            if (g[i].kind == K_VIRAMA && last == P_PRE_MATRA) { /* but a virama does not go left with a vowel sign */
                for (size_t j = i; j > start; --j) {
                    if (g[j - 1u].place != P_PRE_MATRA) {
                        g[i].place = g[j - 1u].place;
                        break;
                    }
                }
            }
        } else if (g[i].place != P_SIGN) {
            if (g[i].kind == K_MATRA_AFTER && i > start && is_sign(g[i - 1u].kind)) g[i - 1u].place = g[i].place;
            last = g[i].place;
        }
    }
    /* A consonant behind the main letter takes along what stands before it since the last consonant or vowel sign. */
    size_t since = base;
    for (size_t i = base + 1u; i < end; ++i) {
        if (is_letter(g[i].kind)) {
            size_t j = since + 1u;
            while (j < i && g[j].kind == K_NUKTA) ++j; /* that belongs to the letter before it */
            for (; j < i; ++j) if (g[j].place < P_SIGN) g[j].place = g[i].place;
            since = i;
        } else if (is_matra(g[i].kind)) since = i;
    }
    if (base < end) g[base].state |= 128u; /* found again after the order changed */
    sort_by_place(run->buf, start, end);
    size_t main = end;
    for (size_t i = start; i < end; ++i) {
        if (g[i].state & 128u) {
            g[i].state &= 127u;
            main = i;
        }
    }
    /* The signs left of the letter stand in the order in which they were written, the last one first. */
    size_t left = start;
    while (left < end && g[left].place != P_PRE_MATRA) ++left;
    size_t left_end = left;
    while (left_end < end && g[left_end].place == P_PRE_MATRA) ++left_end;
    for (size_t a = left, b = left_end; a + 1u < b; ++a) {
        --b;
        im_gsub_glyph kept = g[a];
        g[a] = g[b];
        g[b] = kept;
    }
    /* The glyphs from the first to the last that moved have one place in the text. */
    if (s->tag != IM_OT_TAG('t', 'a', 'm', 'l') && (left_end > left || reph || main < end)) im_script_join(run->buf, start, end);

    for (size_t i = start; i < end && g[i].place == P_REPH; ++i) g[i].forms |= M_REPH;
    /* Before the main letter a small letter may hang below too; in Telugu and Kannada not where a half form was asked for. */
    bool under = run->new_tables;
    if (s->tag == IM_OT_TAG('t', 'e', 'l', 'u') || s->tag == IM_OT_TAG('k', 'n', 'd', 'a')) for (size_t i = start; i < main; ++i) under &= g[i].kind != K_ZWJ;
    for (size_t i = start; i < main; ++i) {
        if (g[i].place != P_REPH) g[i].forms |= M_HALF | (under ? M_BELOW | M_PREF : 0u);
    }
    for (size_t i = main; i < end; ++i) g[i].forms |= M_VATU; /* a small Ra joins only the main letter */
    for (size_t i = main + 1u; i < end; ++i) if (g[i].place < P_SIGN) g[i].forms |= M_BELOW | M_ABOVE | M_POST;
    if (!run->new_tables && s->tag == IM_OT_TAG('d', 'e', 'v', 'a')) {
        for (size_t i = start; i + 1u < main; ++i) { /* a Ra below, with the older tables */
            if (g[i].kind == K_RA && g[i + 1u].kind == K_VIRAMA && (i + 2u == main || g[i + 2u].kind != K_ZWJ)) {
                g[i].forms |= M_BELOW;
                g[i + 1u].forms |= M_BELOW;
            }
        }
    }
    for (size_t i = main + 1u; i + 1u < end; ++i) {
        const uint16_t two[2] = { g[i].glyph_id, g[i + 1u].glyph_id };
        if (im_script_would(run, IM_OT_TAG('p', 'r', 'e', 'f'), two, 2u)) {
            g[i].forms |= M_PREF;
            g[i + 1u].forms |= M_PREF;
            break;
        }
    }
    for (size_t i = start + 1u; i < end; ++i) {
        if (g[i].kind != K_ZWNJ) continue;
        for (size_t j = i; j > start;) { /* a non-joiner asks for a virama that is seen: no half form before it */
            --j;
            g[j].forms &= ~(uint32_t)M_HALF;
            if (is_letter(g[j].kind)) break;
        }
    }
}

static void before(im_script_run *run) {
    im_gsub_buffer *buf = run->buf;
    const uint16_t virama = virama_of(run);
    for (size_t i = 0u; i < buf->count; ++i) {
        if (is_consonant(buf->items[i].kind) && virama != 0u) {
            const bool nukta = i + 1u < buf->count && buf->items[i + 1u].kind == K_NUKTA && buf->items[i + 1u].syllable == buf->items[i].syllable;
            buf->items[i].place = place_of_consonant(run, buf->items[i].glyph_id, virama, nukta);
        }
    }
    for (size_t start = 0u; start < buf->count;) {
        size_t end = im_script_syllable_end(buf, start);
        uint8_t kind = buf->items[start].kind;
        if (kind != K_OTHER && kind != K_SYMBOL) first_order(run, start, end);
        start = end;
    }
}

/* ---- The last order ---- */

static bool joined_once(const im_gsub_glyph *g) { return (g->state & IM_GLYPH_LIGATED) != 0u && (g->state & IM_GLYPH_MULTIPLIED) == 0u; }

static bool is_virama(const im_gsub_glyph *g) { return g->kind == K_VIRAMA && !joined_once(g); }

static void last_order(im_script_run *run, size_t start, size_t end, uint16_t virama) {
    const indic_script *s = script_of(run->script);
    const bool southern = s->tag == IM_OT_TAG('m', 'l', 'y', 'm') || s->tag == IM_OT_TAG('t', 'a', 'm', 'l');
    im_gsub_glyph *g = run->buf->items;
    for (size_t i = start; virama != 0u && i < end; ++i) {
        if (g[i].glyph_id == virama && (g[i].state & IM_GLYPH_LIGATED) && (g[i].state & IM_GLYPH_MULTIPLIED)) { /* joined and parted again */
            g[i].kind = K_VIRAMA;
            g[i].state &= (uint8_t)~(IM_GLYPH_LIGATED | IM_GLYPH_MULTIPLIED);
        }
    }
    /* The main letter, once more. */
    bool pref = true;
    size_t base = start;
    for (; base < end; ++base) {
        if (g[base].place < P_BASE) continue;
        for (size_t i = base + 1u; i < end; ++i) {
            if ((g[i].forms & M_PREF) == 0u) continue;
            if (!((g[i].state & IM_GLYPH_SUBSTITUTED) && joined_once(&g[i]))) { /* the font did not take it: the main letter is there */
                base = i;
                while (base < end && is_virama(&g[base])) ++base;
                if (base < end) g[base].place = P_BASE;
                pref = false;
            }
            break;
        }
        if (base == end) break;
        if (s->tag == IM_OT_TAG('m', 'l', 'y', 'm')) { /* letters below that the font did not form */
            for (size_t i = base + 1u; i < end; ++i) {
                while (i < end && is_joiner(g[i].kind)) ++i;
                if (i == end || !is_virama(&g[i])) break;
                ++i;
                while (i < end && is_joiner(g[i].kind)) ++i;
                if (i < end && is_letter(g[i].kind) && !joined_once(&g[i]) && g[i].place == P_BELOW) {
                    base = i;
                    g[base].place = P_BASE;
                }
            }
        }
        if (start < base && g[base].place > P_BASE) --base;
        break;
    }
    if (base == end && start < base && g[base - 1u].kind == K_ZWJ) --base;
    if (base < end) while (start < base && (g[base].kind == K_NUKTA || is_virama(&g[base]))) --base;

    /* A vowel sign on the left stands before the letters that joined, but behind a virama that is seen. */
    if (start + 1u < end && start < base) {
        size_t to = base == end ? base - 2u : base - 1u;
        if (!southern) {
            bool half = false; /* a half form that was asked for */
            while (to > start && !is_matra(g[to].kind) && !is_virama(&g[to])) half |= g[to--].kind == K_ZWJ;
            if (half || !is_virama(&g[to]) || g[to].place == P_PRE_MATRA) to = start;
            else if (to + 1u < end && g[to + 1u].kind == K_ZWNJ) ++to;
        }
        if (start < to && g[to].place != P_PRE_MATRA) {
            for (size_t i = to; i > start; --i) {
                if (g[i - 1u].place != P_PRE_MATRA) continue;
                size_t from = i - 1u;
                if (from < base && base <= to) --base;
                im_script_move(run->buf, from, to);
                --to;
            }
        }
    }
    /* The reph goes behind the letter and what the script wants before it. */
    if (start + 1u < end && g[start].place == P_REPH && ((g[start].kind == K_REPHA) != joined_once(&g[start]))) {
        size_t to = end, i = start + 1u;
        if (g[end - 1u].kind == K_ZWJ) to = end - 1u; /* nothing but half forms */
        else { /* behind the first virama that is seen, and the joiner of it */
            while (i < base && !is_virama(&g[i])) ++i;
            if (i < base) to = i + 1u < end && is_joiner(g[i + 1u].kind) ? i + 1u : i;
        }
        if (to == end && s->reph == P_AFTER_MAIN) {
            i = base;
            while (i + 1u < end && g[i + 1u].place <= P_AFTER_MAIN) ++i;
            if (i < end) to = i;
        }
        if (to == end && s->reph == P_AFTER_SUB) {
            i = base;
            while (i + 1u < end && g[i + 1u].place != P_POST && g[i + 1u].place != P_AFTER_POST && g[i + 1u].place != P_SIGN) ++i;
            if (i < end) to = i;
        }
        if (to == end) {
            to = end - 1u;
            while (to > start && g[to].place == P_SIGN) --to;
            if (is_virama(&g[to])) { /* a vowel sign with a virama behind it keeps the virama last */
                for (i = base + 1u; i < to; ++i) {
                    if (is_matra(g[i].kind)) {
                        --to;
                        break;
                    }
                }
            }
        }
        im_script_move(run->buf, start, to);
        if (start < base && base <= to) --base;
    }
    /* A consonant that the font puts before the letter. */
    if (pref) {
        for (size_t i = base + 1u; i < end; ++i) {
            if ((g[i].forms & M_PREF) == 0u) continue;
            if (joined_once(&g[i])) {
                size_t to = base;
                if (!southern) {
                    while (to > start && !is_matra(g[to - 1u].kind) && !is_virama(&g[to - 1u])) --to;
                }
                if (to > start && is_virama(&g[to - 1u]) && to < end && is_joiner(g[to].kind)) ++to;
                im_script_move(run->buf, i, to);
                if (to <= base && base < i) ++base;
            }
            break;
        }
    }
    if (g[start].place == P_PRE_MATRA && (start == 0u || g[start - 1u].kind == K_OTHER)) g[start].forms |= M_INIT;
}

static void after(im_script_run *run, uint8_t step) {
    if (step != STEP_REORDER) return;
    const uint16_t virama = virama_of(run);
    for (size_t start = 0u; start < run->buf->count;) {
        size_t end = im_script_syllable_end(run->buf, start);
        uint8_t kind = run->buf->items[start].kind;
        if (kind != K_OTHER && kind != K_SYMBOL) last_order(run, start, end, virama);
        if (run->script == IM_OT_TAG('t', 'a', 'm', 'l')) { /* its virama is seen, and a caret stands behind it, and behind a joiner */
            for (size_t i = start, from = start; i < end; ++i) {
                const bool stop = is_joiner(run->buf->items[i].kind) || (run->buf->items[i].kind == K_VIRAMA && !(run->buf->items[i].state & IM_GLYPH_LIGATED));
                if (!stop && i + 1u < end) continue;
                im_script_join(run->buf, from, i + 1u);
                from = i + 1u;
            }
        }
        start = end;
    }
}

const im_script_shaper im_shaper_indic = {
    .features = features, .feature_count = sizeof(features) / sizeof(features[0]), .classify = classify, .syllable = syllable,
    .before = before, .after = after, .last_step = STEP_LAST, .circle = K_CIRCLE, .repha = K_REPHA
};
