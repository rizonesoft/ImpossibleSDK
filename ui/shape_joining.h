/* Impossible UI: how the letters of Arabic, Syriac, N'Ko and other joined scripts meet. Portable. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The forms a joined letter can take, as bits: a letter has one of them, and 0 when it does not join at all. */
enum {
    IM_FORM_ISOLATED = 1u << 0, /* isol: joined to nothing */
    IM_FORM_FINAL    = 1u << 1, /* fina: joined to the letter before it */
    IM_FORM_MEDIAL   = 1u << 2, /* medi: joined on both sides */
    IM_FORM_INITIAL  = 1u << 3, /* init: joined to the letter after it */
    IM_FORM_FINAL2   = 1u << 4, /* fin2: a Syriac Alaph at the end of a word, after a letter that does not join it */
    IM_FORM_FINAL3   = 1u << 5, /* fin3: the same after Dalath, Rish or their dotless form */
    IM_FORM_MEDIAL2  = 1u << 6  /* med2: a Syriac Alaph inside a word, joined to the letter before it */
};

/* Write the form of each of count codepoints in forms. The text is seen whole: a change of font, size or colour between two
   letters does not part them, and marks are passed over. A mark, and a letter of a script that does not join, gets 0.
   before and after are the letters that stand next to the text, or 0: a word that is broken over two lines keeps the forms it has
   in one piece. Returns true when at least one letter has a form. */
bool im_joining_forms(const uint32_t *cps, size_t count, uint32_t before, uint32_t after, uint8_t *forms);

/* Write in order the places of the count codepoints of one text in the order a font expects them: within each run of marks
   after a letter, a Shadda goes before the vowels, and a Hamza that sits on the letter before both, unless another mark of its own height was written
   before it (UAX #53).
   Every other codepoint keeps its place. */
void im_joining_mark_order(const uint32_t *cps, size_t count, uint32_t *order);

/* The search for the one place in a word where a stroke may make it longer. Start with all zero, give it the codepoints of the word
   in order and then one that joins nothing, such as a space. */
typedef struct im_stretch_scan {
    uint32_t before, before_at; /* the last letter but one, and where it stands */
    uint32_t letter, letter_at; /* the last letter */
    bool some;                  /* a letter was seen */
    bool joined;                /* the last two are joined */
    uint32_t rank;              /* how good the best place is, 0 when the word has none */
    uint32_t from, to;          /* the stroke goes between the letters that stand here */
} im_stretch_scan;

/* Take one codepoint of the word. at is where it stands: letters with one number, such as those of a ligature, are not parted. */
void im_stretch_scan_next(im_stretch_scan *scan, uint32_t cp, uint32_t at);

#ifdef __cplusplus
}
#endif
