/* Impossible UI: portable OpenType GSUB glyph substitution and GDEF ligature carets. Portable. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "font.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Pack four ASCII bytes into a big-endian OpenType 32-bit tag (e.g. IM_OT_TAG('t','n','u','m')). */
#define IM_OT_TAG(a, b, c, d) \
    (((uint32_t)(uint8_t)(a) << 24) | ((uint32_t)(uint8_t)(b) << 16) | \
     ((uint32_t)(uint8_t)(c) << 8)  | ((uint32_t)(uint8_t)(d)))

/* GDEF GlyphClassDef values defined by the OpenType specification. */
enum {
    IM_GDEF_CLASS_UNKNOWN   = 0u,
    IM_GDEF_CLASS_BASE      = 1u,
    IM_GDEF_CLASS_LIGATURE  = 2u,
    IM_GDEF_CLASS_MARK      = 3u,
    IM_GDEF_CLASS_COMPONENT = 4u
};

/* Hard safety bounds for untrusted GSUB tables. */
enum {
    IM_GSUB_MAX_RECURSION = 8u,
    IM_GSUB_MIN_OP_BUDGET = 65536u,
    IM_GSUB_MAX_EXPANSION_PAD = 64u,
    IM_GSUB_MAX_ACTIVE_LOOKUPS = 512u,
    IM_GSUB_MAX_COMPONENTS = 32u
};

/* Caller-supplied OpenType feature override.
   value == 0 disables the feature; value >= 1 enables it (and picks the 1-based alternate for LookupType 3). */
typedef struct im_opentype_feature {
    uint32_t tag;
    uint32_t value;
} im_opentype_feature;

/* One glyph in a GSUB shaping stream with its source UTF-8 cluster span and ligature component metadata. */
typedef struct im_gsub_glyph {
    uint16_t glyph_id;
    uint16_t ligature_components; /* 1 for ordinary glyphs, N >= 2 for an N-component ligature */
    uint16_t ligature_id;         /* 0 = none; non-zero links a ligature with marks retained from its components */
    uint16_t ligature_component;  /* 0-based component index within ligature_id for retained component marks */
    uint32_t byte_offset;         /* inclusive UTF-8 byte offset in source text */
    uint32_t byte_len;            /* UTF-8 byte length of the source cluster covered by this glyph */
    uint32_t run_index;           /* caller-preserved run index */
    uint32_t flags;               /* caller-preserved flags (e.g. space marker) */
    uint32_t forms;               /* the form of a joined letter (IM_FORM_* of shape_joining.h), 0 when it does not join; or what features of
                                     a script that is written in syllables the glyph is for */
    uint8_t kind;                 /* in such a script what the glyph does in its syllable, where it stands in it, what was done to it, and */
    uint8_t place;                /* the number of the syllable (shape_script.h); 0 in every other script */
    uint8_t state;
    uint8_t syllable;
} im_gsub_glyph;

/* Allocator-owned glyph stream mutated in place by im_gsub_shape. */
typedef struct im_gsub_buffer {
    im_gsub_glyph *items;
    size_t count;
    size_t capacity;
    uint32_t ops_executed;
    bool budget_exhausted;
} im_gsub_buffer;

/* Release memory owned by buf using alloc and zero the buffer struct. */
void im_gsub_buffer_destroy(im_gsub_buffer *buf, im_allocator alloc);

/* Copy count initial glyph items into buf using alloc. Returns false on allocation failure or invalid arguments. */
bool im_gsub_buffer_init_from_glyphs(im_gsub_buffer *buf, im_allocator alloc,
                                     const im_gsub_glyph *items, size_t count);

/* Return the GDEF GlyphClassDef class (0..4) for glyph_id, or IM_GDEF_CLASS_UNKNOWN when absent or invalid. */
uint16_t im_gdef_glyph_class(const im_font *font, uint16_t glyph_id);

/* The glyph classes that a text asked for last: a text has few glyphs, and each lookup asks for the class of each of them. */
typedef struct im_gdef_classes { uint32_t known[64]; } im_gdef_classes; /* glyph << 16 | class, at the glyph's last six bits */

/* Make seen ready: it knows no glyph. */
void im_gdef_classes_init(im_gdef_classes *seen);

/* im_gdef_glyph_class, from seen where it knows the glyph. */
uint16_t im_gdef_class_of(im_gdef_classes *seen, const im_font *font, uint16_t glyph_id);

/* The glyphs at which a lookup may begin, as three marks for each: a glyph without all of them is none, one with them may be one. */
typedef struct im_ot_starts { uint64_t marks[3]; } im_ot_starts;

/* Find them for the lookup of a GSUB or GPOS table at lookup in the size bytes of data. context and extension are the numbers that the
   table gives its contextual and its extended lookups. A lookup that names more than worth glyphs and ranges, or that is damaged, may
   begin at every glyph: then looking the glyphs up costs less, or finds out. */
void im_ot_starts_of(const uint8_t *data, size_t size, size_t lookup, uint16_t context, uint16_t extension, size_t worth, im_ot_starts *out);

/* May the lookup begin at the glyph? */
bool im_ot_may_start(const im_ot_starts *starts, uint16_t glyph_id);

/* Return the OpenType 4-byte script tag for a Unicode scalar value (e.g. 'latn', 'arab', 'deva', 'DFLT'). */
uint32_t im_gsub_detect_script(uint32_t codepoint);

/* Execute OpenType GSUB lookups for (script_tag, lang_tag) with default features
   (ccmp, locl, rvrn, rlig, rclt, liga, clig, calt) and caller overrides on buf in ascending LookupList order.
   When a glyph of buf has a form, the text is of a joined script: the lookups run in the order OpenType gives such a script
   (rvrn, then ccmp and locl, then isol, fina, fin2, fin3, medi, med2 and init, each only at the letters of that form, then
   rlig, then rclt and calt, then the rest with mset), and in ascending LookupList order within each step.
   Returns true when shaping succeeds (including fonts without GSUB or deterministic cap exhaustion, which
   atomically restores buf to its original input glyphs with buf->budget_exhausted = true); returns false
   only on invalid arguments or allocator failure (leaving buf untouched on OOM). */
bool im_gsub_shape(const im_font *font, uint32_t script_tag, uint32_t lang_tag,
                   const im_opentype_feature *features, uint32_t feature_count,
                   im_allocator alloc, im_gsub_buffer *buf);

/* Does the font join letters: has its GSUB table a feature for the first, the middle or the last letter of a word? */
bool im_gsub_joins(const im_font *font);

/* Compute the horizontal caret offset (16.16 px from glyph origin) for interior component_index (1..component_count-1)
   of a ligature glyph using GDEF LigCaretList when present, falling back to equal division of glyph_advance. */
bool im_gsub_ligature_caret_x(const im_font *font, uint16_t glyph_id, im_fixed size_px,
                              im_fixed glyph_advance, uint32_t component_index,
                              uint32_t component_count, im_fixed *out_x);

#ifdef __cplusplus
}
#endif
