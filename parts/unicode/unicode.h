/* Impossible SDK: portable Unicode 16.0.0 data, breaking, bidi, normalization, and case folding.
   Freestanding C23: no OS calls, no floating point, no libc, no heap allocation. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Named status codes returned by Unicode APIs that write caller buffers or validate codepoints. */
typedef enum im_unicode_error {
    /* Operation completed without error. */
    IM_UNICODE_OK = 0,
    /* A required pointer, length, range, or enum argument was invalid. */
    IM_UNICODE_BAD_ARG,
    /* Codepoint exceeded the Unicode scalar limit 0x10FFFF. */
    IM_UNICODE_OUT_OF_RANGE,
    /* Codepoint is in 0x0000..0x10FFFF but has no assigned Unicode Name. */
    IM_UNICODE_NOT_FOUND,
    /* Caller output or scratch buffer is too small; required size was written to out_len (nothing written past capacity). */
    IM_UNICODE_BUFFER_TOO_SMALL
} im_unicode_error;

/* Unicode General_Category values (30 standard categories, matching UCD DerivedGeneralCategory.txt). */
typedef enum im_general_category {
    IM_GC_CN = 0,
    IM_GC_LU,
    IM_GC_LL,
    IM_GC_LT,
    IM_GC_LM,
    IM_GC_LO,
    IM_GC_MN,
    IM_GC_MC,
    IM_GC_ME,
    IM_GC_ND,
    IM_GC_NL,
    IM_GC_NO,
    IM_GC_PC,
    IM_GC_PD,
    IM_GC_PS,
    IM_GC_PE,
    IM_GC_PI,
    IM_GC_PF,
    IM_GC_PO,
    IM_GC_SM,
    IM_GC_SC,
    IM_GC_SK,
    IM_GC_SO,
    IM_GC_ZS,
    IM_GC_ZL,
    IM_GC_ZP,
    IM_GC_CC,
    IM_GC_CF,
    IM_GC_CS,
    IM_GC_CO
} im_general_category;

/* Unicode East_Asian_Width values (UAX #11). */
typedef enum im_east_asian_width {
    IM_EAW_N = 0,
    IM_EAW_A,
    IM_EAW_F,
    IM_EAW_H,
    IM_EAW_NA,
    IM_EAW_W
} im_east_asian_width;

/* Unicode Bidi_Class values (UAX #9). */
typedef enum im_bidi_class {
    IM_BIDI_L = 0,
    IM_BIDI_R,
    IM_BIDI_AL,
    IM_BIDI_EN,
    IM_BIDI_ES,
    IM_BIDI_ET,
    IM_BIDI_AN,
    IM_BIDI_CS,
    IM_BIDI_NSM,
    IM_BIDI_BN,
    IM_BIDI_B,
    IM_BIDI_S,
    IM_BIDI_WS,
    IM_BIDI_ON,
    IM_BIDI_LRE,
    IM_BIDI_LRO,
    IM_BIDI_RLE,
    IM_BIDI_RLO,
    IM_BIDI_PDF,
    IM_BIDI_LRI,
    IM_BIDI_RLI,
    IM_BIDI_FSI,
    IM_BIDI_PDI
} im_bidi_class;

/* Unicode Bidi_Paired_Bracket_Type values (UAX #9). */
typedef enum im_bidi_bracket_type {
    IM_BPT_NONE = 0,
    IM_BPT_OPEN,
    IM_BPT_CLOSE
} im_bidi_bracket_type;

/* Unicode Joining_Type values: which sides of a letter join, seen in the order of the text. */
typedef enum im_joining_type {
    IM_JOINING_NONE = 0,    /* U: joins nothing */
    IM_JOINING_LEFT,        /* L: joins only the letter after it */
    IM_JOINING_RIGHT,       /* R: joins only the letter before it, as Alef does */
    IM_JOINING_DUAL,        /* D: joins both */
    IM_JOINING_CAUSING,     /* C: makes the letters on both sides join, as Tatweel and the joiner do */
    IM_JOINING_TRANSPARENT  /* T: a mark, which joining does not see */
} im_joining_type;

/* Indic_Syllabic_Category: what a character does in a syllable. */
typedef enum im_syllabic_category {
    IM_SYLLABIC_OTHER = 0, IM_SYLLABIC_AVAGRAHA, IM_SYLLABIC_BINDU, IM_SYLLABIC_BRAHMI_JOINING_NUMBER,
    IM_SYLLABIC_CANTILLATION_MARK, IM_SYLLABIC_CONSONANT, IM_SYLLABIC_CONSONANT_DEAD, IM_SYLLABIC_CONSONANT_FINAL,
    IM_SYLLABIC_CONSONANT_HEAD_LETTER, IM_SYLLABIC_CONSONANT_INITIAL_POSTFIXED, IM_SYLLABIC_CONSONANT_KILLER,
    IM_SYLLABIC_CONSONANT_MEDIAL, IM_SYLLABIC_CONSONANT_PLACEHOLDER, IM_SYLLABIC_CONSONANT_PRECEDING_REPHA,
    IM_SYLLABIC_CONSONANT_PREFIXED, IM_SYLLABIC_CONSONANT_SUBJOINED, IM_SYLLABIC_CONSONANT_SUCCEEDING_REPHA,
    IM_SYLLABIC_CONSONANT_WITH_STACKER, IM_SYLLABIC_GEMINATION_MARK, IM_SYLLABIC_INVISIBLE_STACKER, IM_SYLLABIC_JOINER,
    IM_SYLLABIC_MODIFYING_LETTER, IM_SYLLABIC_NON_JOINER, IM_SYLLABIC_NUKTA, IM_SYLLABIC_NUMBER, IM_SYLLABIC_NUMBER_JOINER,
    IM_SYLLABIC_PURE_KILLER, IM_SYLLABIC_REGISTER_SHIFTER, IM_SYLLABIC_REORDERING_KILLER, IM_SYLLABIC_SYLLABLE_MODIFIER,
    IM_SYLLABIC_TONE_LETTER, IM_SYLLABIC_TONE_MARK, IM_SYLLABIC_VIRAMA, IM_SYLLABIC_VISARGA, IM_SYLLABIC_VOWEL,
    IM_SYLLABIC_VOWEL_DEPENDENT, IM_SYLLABIC_VOWEL_INDEPENDENT
} im_syllabic_category;

/* Indic_Positional_Category: the side of its letter on which a dependent sign stands. */
typedef enum im_syllabic_position {
    IM_POSITION_NA = 0, IM_POSITION_RIGHT, IM_POSITION_LEFT, IM_POSITION_VISUAL_ORDER_LEFT, IM_POSITION_LEFT_AND_RIGHT,
    IM_POSITION_TOP, IM_POSITION_BOTTOM, IM_POSITION_TOP_AND_BOTTOM, IM_POSITION_TOP_AND_RIGHT, IM_POSITION_TOP_AND_LEFT,
    IM_POSITION_TOP_AND_LEFT_AND_RIGHT, IM_POSITION_BOTTOM_AND_RIGHT, IM_POSITION_BOTTOM_AND_LEFT,
    IM_POSITION_TOP_AND_BOTTOM_AND_RIGHT, IM_POSITION_TOP_AND_BOTTOM_AND_LEFT, IM_POSITION_OVERSTRUCK
} im_syllabic_position;

/* Break classification emitted at each boundary position 0..len. */
typedef enum im_break_type {
    /* Break is prohibited at this boundary. */
    IM_BREAK_NONE = 0,
    /* Break is allowed at this boundary (grapheme, word, or line opportunity). */
    IM_BREAK_ALLOW = 1,
    /* Mandatory line break (BK/CR/LF/NL/EOT) in UAX #14. */
    IM_BREAK_MUST = 2
} im_break_type;

/* Segmentation algorithm selector for the streaming chunked breaker. */
typedef enum im_unicode_break_kind {
    IM_BREAK_KIND_GRAPHEME = 0,
    IM_BREAK_KIND_WORD,
    IM_BREAK_KIND_LINE
} im_unicode_break_kind;

/* Unicode Normalization Form selector (UAX #15). */
typedef enum im_norm_form {
    IM_NORM_NFD = 0,
    IM_NORM_NFC,
    IM_NORM_NFKD,
    IM_NORM_NFKC
} im_norm_form;

/* Unicode Case Folding mode selector (CaseFolding.txt statuses C+F, C+S, or C+F+T). */
typedef enum im_casefold_mode {
    /* Full case folding (statuses C + F). */
    IM_CASEFOLD_FULL = 0,
    /* Simple 1:1 case folding (statuses C + S). */
    IM_CASEFOLD_SIMPLE,
    /* Full case folding with Turkic dotted/dotless I override (statuses C + F + T). */
    IM_CASEFOLD_TURKIC
} im_casefold_mode;

/* Fixed-size caller-allocated state for streaming chunked grapheme, word, or line breaking.
   Opaque internals; initialize with im_unicode_breaker_init() before feeding chunks. */
typedef struct im_unicode_breaker {
    uint8_t kind;
    uint8_t started;
    uint8_t finished;
    uint8_t phase;
    uint32_t prev_cp;
    uint8_t prev_prop;
    uint8_t prev_non_ignorable;
    uint8_t prev_prev_non_ignorable;
    uint8_t ri_odd;
    uint8_t incb_state;
    uint8_t extpic_state;
    uint8_t lb_prev_class;
    uint8_t lb_prev_non_sp;
    uint8_t lb_prev_prev_non_sp;
    uint8_t lb_sp_after;
    uint8_t lb_ri_odd;
    uint8_t lb_brahmic_state;
    uint8_t lb_op_sp;
    uint8_t lb_qu_pi_sp;
    uint8_t lb_is_seen;
    uint8_t lb_nu_state;
    uint8_t lb_hh_after_al;
    uint8_t pending_kind;
    uint8_t pending_first;
    uint32_t pending_cp;
    size_t pending_mid_count;
    uint8_t drain_phase;
    uint8_t drain_first;
    uint8_t drain_tail;
    uint8_t drain_has_tail;
    size_t drain_zeros;
} im_unicode_breaker;

/* Return the pinned Unicode version string (e.g., "16.0.0"). */
const char *im_unicode_version(void);

/* Return a stable ASCII name for an im_unicode_error value. */
const char *im_unicode_error_name(im_unicode_error err);

/* Return the General_Category of codepoint cp (IM_GC_CN for unassigned or > 0x10FFFF). */
im_general_category im_unicode_general_category(uint32_t cp);

/* Return the 2-letter UCD abbreviation (e.g., "Lu", "Cn") for a General_Category value. */
const char *im_unicode_general_category_name(im_general_category gc);

/* Return the East_Asian_Width of codepoint cp (IM_EAW_N for > 0x10FFFF). */
im_east_asian_width im_unicode_east_asian_width(uint32_t cp);

/* Return the compact Script identifier of codepoint cp (0 = Unknown). */
uint16_t im_unicode_script(uint32_t cp);

/* Return the UCD Script name (e.g., "Latin", "Arabic", "Unknown") for a Script identifier. */
const char *im_unicode_script_name(uint16_t script);

/* Return the Canonical_Combining_Class (0..254) of codepoint cp (0 for > 0x10FFFF). */
uint8_t im_unicode_ccc(uint32_t cp);

/* Return what the character cp does in a syllable of an Indic or related script (IM_SYLLABIC_OTHER for one without the property). */
im_syllabic_category im_unicode_syllabic_category(uint32_t cp);

/* Return the side of its letter on which the dependent sign cp stands (IM_POSITION_NA for one without the property). */
im_syllabic_position im_unicode_syllabic_position(uint32_t cp);

/* Return how the letter cp joins the letters beside it (IM_JOINING_NONE for one that never does and for > 0x10FFFF). */
im_joining_type im_unicode_joining_type(uint32_t cp);

/* Tell whether cp is of those that show nothing of their own, such as a joiner or a variation selector (Default_Ignorable_Code_Point). */
bool im_unicode_default_ignorable(uint32_t cp);

/* Return the UAX #9 Bidi_Class of codepoint cp (including default classes for unassigned ranges; IM_BIDI_L for > 0x10FFFF). */
im_bidi_class im_unicode_bidi_class(uint32_t cp);

/* Return the Bidi_Mirroring_Glyph of codepoint cp, or 0 if cp has no mirrored glyph. */
uint32_t im_unicode_bidi_mirror(uint32_t cp);

/* Return the Bidi_Paired_Bracket_Type of cp and write its canonical paired bracket to *paired_out (0 if none). */
im_bidi_bracket_type im_unicode_bidi_bracket(uint32_t cp, uint32_t *paired_out);

/* Write the exact Unicode 16.0.0 character name of cp as a NUL-terminated ASCII string into buf (capacity cap bytes).
   Returns IM_UNICODE_OUT_OF_RANGE for cp > 0x10FFFF, IM_UNICODE_NOT_FOUND for valid unnamed codepoints,
   or IM_UNICODE_BUFFER_TOO_SMALL (setting *out_len to exact byte length excluding NUL without writing past cap). */
im_unicode_error im_unicode_name(uint32_t cp, char *buf, size_t cap, size_t *out_len);

/* Compute UAX #29 extended grapheme cluster boundaries for cps[0..len-1], writing len + 1 bytes (0 or 1) into breaks. */
im_unicode_error im_unicode_grapheme_breaks(const uint32_t *cps, size_t len, uint8_t *breaks, size_t breaks_cap);

/* Compute UAX #29 word boundaries for cps[0..len-1], writing len + 1 bytes (0 or 1) into breaks. */
im_unicode_error im_unicode_word_breaks(const uint32_t *cps, size_t len, uint8_t *breaks, size_t breaks_cap);

/* Compute UAX #14 line break opportunities for cps[0..len-1], writing len + 1 bytes (IM_BREAK_NONE/ALLOW/MUST) into breaks. */
im_unicode_error im_unicode_line_breaks(const uint32_t *cps, size_t len, uint8_t *breaks, size_t breaks_cap);

/* Initialize a streaming chunked breaker for grapheme, word, or line segmentation. */
im_unicode_error im_unicode_breaker_init(im_unicode_breaker *st, im_unicode_break_kind kind);

/* Feed a chunk cps[0..len-1] into a streaming breaker; pass is_end=true on the final chunk to flush trailing boundaries.
   Concatenated outputs across chunks equal the corresponding whole-buffer breaks[0..total_len].
   On IM_UNICODE_BUFFER_TOO_SMALL, *out_written receives the exact minimum breaks_cap needed for this call and nothing is written past breaks_cap. */
im_unicode_error im_unicode_breaker_feed(im_unicode_breaker *st, const uint32_t *cps, size_t len, bool is_end,
                                         uint8_t *breaks, size_t breaks_cap, size_t *out_written);

/* Bounded incremental streaming feed: consumes up to len codepoints from cps (setting *out_consumed)
   and emits up to breaks_cap break bytes into breaks (setting *out_written).
   Never stalls even when a deferred UAX #29 word-break combining-mark run exceeds breaks_cap:
   call repeatedly with remaining input (or len=0, is_end=true) until *out_consumed == len and *out_has_more == false. */
im_unicode_error im_unicode_breaker_feed_partial(im_unicode_breaker *st, const uint32_t *cps, size_t len, bool is_end,
                                                 uint8_t *breaks, size_t breaks_cap,
                                                 size_t *out_consumed, size_t *out_written, bool *out_has_more);

/* Marks an untyped pointer to bytes the program owns or asked for; expands to nothing in C and C++. */
#ifndef IM_MEMORY
#define IM_MEMORY
#endif

/* Return the exact scratch buffer size in bytes required by im_unicode_bidi_resolve* for a paragraph of len codepoints. */
size_t im_unicode_bidi_scratch_size(size_t len);

/* Resolve UAX #9 paragraph embedding levels (and optional whole-paragraph visual order) for cps[0..len-1].
   base_level: 0 (LTR), 1 (RTL), or -1 (auto P2/P3). Caller provides scratch[scratch_bytes] (no heap allocation).
   levels_out[levels_cap] receives resolved levels (0..126); order_out (optional, NULL to skip) receives visual-to-logical indices. */
im_unicode_error im_unicode_bidi_resolve(const uint32_t *cps, size_t len, int8_t base_level,
                                         IM_MEMORY void *scratch, size_t scratch_bytes,
                                         uint8_t *levels_out, size_t levels_cap,
                                         size_t *order_out, size_t order_cap,
                                         int8_t *resolved_base_out);

/* Resolve UAX #9 embedding levels directly from an array of im_bidi_class values (for UCD BidiTest.txt verification). */
im_unicode_error im_unicode_bidi_resolve_classes(const uint8_t *classes, size_t len, int8_t base_level,
                                                 IM_MEMORY void *scratch, size_t scratch_bytes,
                                                 uint8_t *levels_out, size_t levels_cap,
                                                 size_t *order_out, size_t order_cap,
                                                 int8_t *resolved_base_out);

/* Apply UAX #9 rules L1 (trailing whitespace/separator/isolate reset) and L2 (visual reversal) to soft-wrapped line [line_start, line_end).
   Writes per-line resolved levels into line_levels_out (optional, NULL to skip) and logical paragraph indices into visual_order_out. */
im_unicode_error im_unicode_bidi_reorder_line(const uint32_t *cps, const uint8_t *para_levels, size_t para_len,
                                              int8_t resolved_base, size_t line_start, size_t line_end,
                                              uint8_t *line_levels_out, size_t line_levels_cap,
                                              size_t *visual_order_out, size_t visual_order_cap);

/* Normalize src[0..src_len-1] into dst[0..dst_cap-1] (capacity unit: uint32_t codepoints) using UAX #15 form.
   src and dst must not overlap (overlapping buffers return IM_UNICODE_BAD_ARG before writing).
   Always writes the exact required output codepoint count to *out_len; returns IM_UNICODE_BUFFER_TOO_SMALL without writing past dst_cap. */
im_unicode_error im_unicode_normalize(im_norm_form form, const uint32_t *src, size_t src_len,
                                      uint32_t *dst, size_t dst_cap, size_t *out_len);

/* Case-fold src[0..src_len-1] into dst[0..dst_cap-1] (capacity unit: uint32_t codepoints) using mode (unlisted codepoints pass through unchanged).
   src and dst must not overlap (overlapping buffers return IM_UNICODE_BAD_ARG before writing).
   Always writes the exact required output codepoint count to *out_len; returns IM_UNICODE_BUFFER_TOO_SMALL without writing past dst_cap. */
im_unicode_error im_unicode_casefold(im_casefold_mode mode, const uint32_t *src, size_t src_len,
                                     uint32_t *dst, size_t dst_cap, size_t *out_len);

/* The capital letter of cp when there is exactly one character for it, else cp: a sharp s stays as it is. No language
   is asked, so a dotless i becomes I, and i never becomes the I with a dot. */
uint32_t im_unicode_to_upper(uint32_t cp);

/* The small letter of cp when there is exactly one character for it, else cp. */
uint32_t im_unicode_to_lower(uint32_t cp);

#ifdef __cplusplus
}
#endif
