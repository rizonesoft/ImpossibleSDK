/* Impossible UI: where words begin in Thai, Lao, Khmer and Burmese, which are written without spaces. It takes a list of words, and each
   language has its own in parts/words: a program that shows one of them names it once, as im_breaks_use_words(&im_words_thai) at its
   start, and pays for no other. Lines then break between words, and Ctrl with an arrow stops at them. Without a list such text breaks at
   its spaces only. Portable: no OS calls, no floating point, no libc, no memory of its own. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The words of a language, packed by tools/gen_wordlists.py. The fields are for ui/breaks_dictionary.c. */
typedef struct im_word_list {
    uint32_t first;         /* the block of the script: Thai 0E00, Lao 0E80, Myanmar 1000, Khmer 1780 */
    const uint8_t *letters; /* letter n of the packed words, as the distance from first. Letter 0 is the end of a word. */
    const uint8_t *nodes;   /* the words as a graph, from its root */
    uint32_t size;          /* of nodes, in bytes */
} im_word_list;

/* Uses the list from now on in every text of its script, and in place of one of the same script that was named before. The list has to stay
   where it is. Call it before the first text is laid out, from one thread: a layout that exists keeps its lines. false: list is NULL or is
   for no script that is written so. */
bool im_breaks_use_words(const im_word_list *list);

/* Uses no list for the script of first any more. */
void im_breaks_forget_words(uint32_t first);

/* Whether a list is in use for the script of this character. */
bool im_breaks_has_words(uint32_t cp);

/* Text to look through: code points when cps is set, UTF-8 otherwise. Places in it count units of whichever it is. */
typedef struct im_words_text {
    const uint32_t *cps;
    const char *utf8;
    size_t len;
} im_words_text;

/* Where the run of one script that begins at `at` ends, when a list is in use for it. Otherwise it returns `at`. */
size_t im_words_run(const im_words_text *text, size_t at);

/* The end of the word that begins at `at`, in the run from `run` to `end`. From the beginning of the run to its end, one after the other,
   it gives the words of the run. */
size_t im_words_next(const im_words_text *text, size_t run, size_t at, size_t end);

#ifdef __cplusplus
}
#endif
