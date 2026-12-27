/* Impossible UI: how the letters of Arabic, Syriac, N'Ko and other joined scripts meet. Portable. */
#include "shape_joining.h"
#include "unicode.h"

/* A Syriac Alaph has forms of its own after a letter that does not join it, and others again after a Dalath or a Rish. */
static bool is_alaph(uint32_t cp) {
    return cp == 0x0710u;
}

static bool is_dalath_rish(uint32_t cp) {
    return cp == 0x0715u || cp == 0x0716u || cp == 0x072Au || cp == 0x072Fu;
}

static bool joins_after(im_joining_type t) { /* does the letter reach the one after it? */
    return t == IM_JOINING_DUAL || t == IM_JOINING_LEFT || t == IM_JOINING_CAUSING;
}

static bool joins_before(im_joining_type t) { /* does it take the hand of the one before it? */
    return t == IM_JOINING_DUAL || t == IM_JOINING_RIGHT || t == IM_JOINING_CAUSING;
}

bool im_joining_forms(const uint32_t *cps, size_t count, uint32_t before, uint32_t after, uint8_t *forms) {
    bool any = false, inside = false;      /* inside: the last letter is one of cps */
    size_t last = 0u;                      /* where it stands */
    uint32_t last_cp = before;             /* the last letter that was no mark */
    im_joining_type last_type = before != 0u ? im_unicode_joining_type(before) : IM_JOINING_NONE;
    bool have = before != 0u;
    for (size_t i = 0u; i < count + (after != 0u ? 1u : 0u); ++i) {
        const bool own = i < count;
        const uint32_t cp = own ? cps[i] : after;
        if (own) forms[i] = 0u;
        im_joining_type t = im_unicode_joining_type(cp);
        if (t == IM_JOINING_TRANSPARENT) continue;
        bool letter = t == IM_JOINING_DUAL || t == IM_JOINING_RIGHT || t == IM_JOINING_LEFT;
        bool joined = have && joins_after(last_type) && joins_before(t);
        if (joined && inside && forms[last] != 0u) {
            forms[last] = (forms[last] & (IM_FORM_FINAL | IM_FORM_MEDIAL)) != 0u ? IM_FORM_MEDIAL : IM_FORM_INITIAL;
        }
        /* An Alaph with a letter after it does not end the word. */
        if (inside && is_alaph(last_cp) && t != IM_JOINING_NONE) {
            forms[last] = forms[last] == IM_FORM_FINAL ? IM_FORM_MEDIAL2 : IM_FORM_ISOLATED;
        }
        if (letter && own) {
            forms[i] = joined ? IM_FORM_FINAL : IM_FORM_ISOLATED;
            if (is_alaph(cp) && !joined && have && last_type != IM_JOINING_NONE) {
                forms[i] = is_dalath_rish(last_cp) ? IM_FORM_FINAL3 : IM_FORM_FINAL2;
            }
            any = true;
        }
        last = i;
        last_cp = cp;
        last_type = t;
        have = true;
        inside = own;
    }
    return any;
}

/* The marks that belong to the letter itself: they go before all others, unless one of their own class was written before them (UAX #53). */
static bool is_of_the_letter(uint32_t cp) {
    switch (cp) {
        case 0x0654u: case 0x0655u: case 0x0658u: case 0x06DCu: case 0x06E3u: case 0x06E7u: case 0x06E8u:
        case 0x08CAu: case 0x08CBu: case 0x08CDu: case 0x08CEu: case 0x08CFu: case 0x08D3u: case 0x08F3u: return true;
        default: return false;
    }
}

/* What was written on the letter before a mark: another mark below it, or above it, that does not belong to the letter itself. */
typedef struct marks_seen { bool below, above; } marks_seen;

/* Where a mark goes among the marks of one letter: a lower number is nearer to the letter, equal ones keep their order. Ask in the order of the text. */
static uint32_t mark_rank(uint32_t cp, marks_seen *seen) {
    uint8_t ccc = im_unicode_ccc(cp);
    if (ccc == 33u) return 2u;                          /* Shadda */
    if (ccc == 220u || ccc == 230u) {
        bool *other = ccc == 220u ? &seen->below : &seen->above;
        if (!*other && is_of_the_letter(cp)) return ccc == 220u ? 0u : 1u;
        *other = true;
    }
    return 2u + (uint32_t)ccc;
}

void im_joining_mark_order(const uint32_t *cps, size_t count, uint32_t *order) {
    for (size_t i = 0u; i < count; ++i) order[i] = (uint32_t)i;
    size_t i = 0u;
    while (i < count) {
        if (im_unicode_ccc(cps[i]) == 0u) { ++i; continue; }
        size_t end = i + 1u;
        /* The vowels of Arabic and Syriac have classes of their own, 27 to 36: marks of other scripts keep the order they came in. */
        bool arabic = false;
        for (size_t k = i; k < count && im_unicode_ccc(cps[k]) != 0u; ++k) {
            uint8_t ccc = im_unicode_ccc(cps[k]);
            arabic = arabic || (ccc >= 27u && ccc <= 36u) || is_of_the_letter(cps[k]);
            end = k + 1u;
        }
        if (arabic && end - i > 30u) {
            /* No word has that many marks on one letter, but a text may: they are counted by rank, so that the time stays in step. */
            uint32_t next[2u + 256u] = { 0 };
            marks_seen seen = { 0 };
            for (size_t k = i; k < end; ++k) ++next[mark_rank(cps[k], &seen)];
            uint32_t at = (uint32_t)i;
            for (size_t r = 0u; r < sizeof(next) / sizeof(next[0]); ++r) {
                uint32_t many = next[r];
                next[r] = at;
                at += many;
            }
            seen = (marks_seen){ 0 };
            for (size_t k = i; k < end; ++k) order[next[mark_rank(cps[k], &seen)]++] = (uint32_t)k;
        } else if (arabic) {
            uint32_t ranks[30];
            marks_seen seen = { 0 };
            for (size_t k = i; k < end; ++k) {
                uint32_t rank = mark_rank(cps[k], &seen);
                size_t j = k;
                while (j > i && ranks[j - 1u - i] > rank) {
                    order[j] = order[j - 1u];
                    ranks[j - i] = ranks[j - 1u - i];
                    --j;
                }
                order[j] = (uint32_t)k;
                ranks[j - i] = rank;
            }
        }
        i = end;
    }
}

/* The letters by how well a stroke goes before or after them, one character each: 'a' as Alef, 'b' as Beh, 'd' as Dal, Teh Marbuta,
   'f' as Ain, Feh, Qaf, 'h' as Heh, 'k' as Kaf, Lam, 'n' as Noon, 'r' as Reh, 's' as Seen, Sad, 'w' as Waw, 'y' as Yeh, '.' for the others. */
static const char stretch_groups[] =
    "..aawayabdbb...ddrrssss..ff....." /* U+0620 */
    ".ffkk.nhwyy....................." /* U+0640 */
    "..............bf.aaa.awwbbbbbbbb" /* U+0660 */
    "b.......dddddddd.rrrrrrrrrsssss." /* U+0680 */
    "fffffffffkkkkkkkkkkkkkkkknnnnnh." /* U+06A0 */
    "dhhdwwwwwwwwyrywyy.............." /* U+06C0 */
    "..........................ssf..." /* U+06E0 */;
static const char stretch_groups_supplement[] =
    "nnnnnnn..ddws..............wws.." /* U+0750 */
    "................" /* U+0770 */;

static char stretch_group(uint32_t cp) {
    if (cp >= 0x0620u && cp < 0x0700u) return stretch_groups[cp - 0x0620u];
    if (cp >= 0x0750u && cp < 0x0780u) return stretch_groups_supplement[cp - 0x0750u];
    return '.';
}

/* How well a stroke goes between two joined letters: a higher number is better. The order is that of the Arabic script: after a Tatweel
   that the writer put there, after a Seen or a Sad, before a final Heh or Dal, before an Alef or a final Kaf, before a Reh or a final
   Yeh, before a Waw or a final Ain or Qaf, before any other letter, and last before a Beh or its like inside the word. */
static uint32_t stretch_rank(uint32_t before, uint32_t letter, bool inside) {
    if (before == 0x0640u) return 8u;
    char b = stretch_group(before), l = stretch_group(letter);
    if (before == 0x0644u && l == 'a') return 0u; /* Lam and Alef are one sign, and no stroke parts them */
    if (b == 's') return 7u;
    switch (l) {
        case 'd': return 6u;
        case 'h': return inside ? 2u : 6u;
        case 'a': return 5u;
        case 'k': return inside ? 2u : 5u;
        case 'b': return inside ? 1u : 5u;
        case 'r': return 4u;
        case 'y': return inside ? 1u : 4u;
        case 'w': return 3u;
        case 'f': return inside ? 2u : 3u;
        case 'n': return inside ? 1u : 2u;
        default: return 2u;
    }
}

/* Is it a letter of a script that lengthens its words with a stroke: Arabic, or Syriac? */
static bool is_stretched_script(uint32_t cp) {
    return (cp >= 0x0620u && cp < 0x0780u) || (cp >= 0x0860u && cp < 0x0900u);
}

void im_stretch_scan_next(im_stretch_scan *scan, uint32_t cp, uint32_t at) {
    im_joining_type t = im_unicode_joining_type(cp);
    if (t == IM_JOINING_TRANSPARENT) return;
    bool letter_joins = scan->some && joins_after(im_unicode_joining_type(scan->letter)) && joins_before(t);
    if (scan->joined && scan->before_at != scan->letter_at) {
        uint32_t rank = is_stretched_script(scan->before) && is_stretched_script(scan->letter) ? stretch_rank(scan->before, scan->letter, letter_joins) : 0u;
        if (rank != 0u && rank >= scan->rank) {
            scan->rank = rank;
            scan->from = scan->before_at;
            scan->to = scan->letter_at;
        }
    }
    scan->before = scan->letter;
    scan->before_at = scan->letter_at;
    scan->letter = cp;
    scan->letter_at = at;
    scan->joined = letter_joins;
    scan->some = true;
}
