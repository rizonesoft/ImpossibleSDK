/* Impossible UI: scripts that are written in syllables. What the shapers of ui/shape_*.c share with the substitution of ui/gsub.c.
   Internal to ui/ and its tests. Portable. */
#pragma once
#include "gsub.h"

#ifdef __cplusplus
extern "C" {
#endif

/* What the substitution did with a glyph (im_gsub_glyph.state). */
enum {
    IM_GLYPH_SUBSTITUTED = 1u, /* a table changed it */
    IM_GLYPH_LIGATED     = 2u, /* it stands for more than one glyph */
    IM_GLYPH_MULTIPLIED  = 4u  /* it is one of several that stand for one */
};

/* A feature that a script asks for: the glyphs that its lookups are for (im_gsub_glyph.forms, 0 for every one) and the step in which
   they run. In a feature of a syllable no lookup sees past the syllable. */
typedef struct im_script_feature {
    uint32_t tag;
    uint32_t mask;
    uint8_t step;
    bool syllable;
} im_script_feature;

struct im_script_plan;

/* What a shaper may ask of the font while it works on a buffer. */
typedef struct im_script_run {
    im_allocator alloc;
    const im_font *font;
    im_gsub_buffer *buf;
    uint32_t script;  /* the script itself, such as 'deva' */
    bool new_tables;  /* the font's table is of the newer kind of its script, such as 'dev2' */
    const struct im_script_plan *plan; /* the lookups that would() looks at, of ui/gsub.c */
} im_script_run;

/* How one family of scripts is shaped. */
typedef struct im_script_shaper {
    const im_script_feature *features;
    size_t feature_count;
    /* What the character does in a syllable and where it stands in it. */
    void (*classify)(uint32_t script, uint32_t cp, uint8_t *kind, uint8_t *place);
    /* The length of the syllable that begins at glyphs[0], at least 1. broken says that it has no letter to stand on. */
    size_t (*syllable)(const im_gsub_glyph *glyphs, size_t count, bool *broken);
    /* Called before the first step, and after each step that has lookups or not. */
    void (*before)(im_script_run *run);
    void (*after)(im_script_run *run, uint8_t step);
    uint8_t last_step; /* the step of every feature that is not in the list */
    uint8_t circle;    /* the kind of a dotted circle, on which a sign without a letter is set */
    bool narrow_marks; /* a mark has no width before the positions of the font are looked up */
    bool plain_marks;  /* marks stand where the features mark and mkmk say, and abvm, blwm and dist are for other scripts */
    uint8_t repha;     /* the kind that stays in front of the circle, or 0 */
} im_script_shaper;

/* One character on its way to a shaper. */
typedef struct im_script_char {
    uint32_t cp;
    uint32_t byte_offset;
    uint32_t byte_len;
    uint32_t run_index;
    uint32_t flags; /* kept for the caller */
} im_script_char;

/* The OpenType tag of the script of a character that is written in syllables, or 0 for another one. */
uint32_t im_script_of_syllables(uint32_t cp);

/* The shaper for the script of an OpenType tag as im_gsub_detect_script gives it, or NULL for one that needs none. */
const im_script_shaper *im_script_shaper_of(uint32_t script);

/* The tag under which newer fonts keep the tables of a script ('dev2' for 'deva'), or 0. */
uint32_t im_script_new_tag(uint32_t script);

/* Turn characters into glyphs for a shaper: signs of two parts are split, syllables are found, and a sign without a letter gets a
   dotted circle. out is an empty buffer. Returns false when memory is refused, and leaves out empty. */
bool im_script_prepare(const im_script_shaper *shaper, uint32_t script, const im_font *font, im_allocator alloc,
                       const im_script_char *chars, size_t count, im_gsub_buffer *out);

/* im_gsub_shape for a buffer that im_script_prepare made. A font without tables still gets its glyphs in the right order. */
bool im_gsub_shape_script(const im_font *font, const im_script_shaper *shaper, uint32_t script, uint32_t lang_tag,
                          const im_opentype_feature *features, uint32_t feature_count, im_allocator alloc, im_gsub_buffer *buf);

/* Would a lookup of the feature turn exactly these glyphs into another one? count is at most 3. */
bool im_script_would(const im_script_run *run, uint32_t feature, const uint16_t *glyphs, size_t count);

/* The end of the syllable that begins at start. */
size_t im_script_syllable_end(const im_gsub_buffer *buf, size_t start);

/* Make one place in the text of the glyphs from start to end: a caret does not stand between glyphs that changed their order. */
void im_script_join(im_gsub_buffer *buf, size_t start, size_t end);

/* Make one place of each syllable, but begin another at a glyph whose place is own. */
void im_script_join_syllables(im_gsub_buffer *buf, uint8_t own);

/* Move the glyph at from to the place to, and those between by one. */
void im_script_move(im_gsub_buffer *buf, size_t from, size_t to);

/* The shapers. */
extern const im_script_shaper im_shaper_indic;
extern const im_script_shaper im_shaper_thai;
extern const im_script_shaper im_shaper_khmer;
extern const im_script_shaper im_shaper_myanmar;
extern const im_script_shaper im_shaper_universal;

#ifdef __cplusplus
}
#endif
