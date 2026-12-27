/* Impossible SDK: the words of Thai, Lao, Khmer and Burmese, for lines that break between words. Each list is an object of its own, so a
   program carries the ones that it names: Thai 113 KB, Lao 139 KB, Khmer 375 KB, Burmese 195 KB. They come from ICU, whose notice in
   licenses/ICU.txt goes with a program that uses one. Made by tools/gen_wordlists.py.

       im_breaks_use_words(&im_words_thai);   before the first text is laid out */
#pragma once
#include "breaks_dictionary.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Thai: 26,383 words. */
extern const im_word_list im_words_thai;

/* Lao: 30,550 words. */
extern const im_word_list im_words_lao;

/* Khmer: 80,999 words. */
extern const im_word_list im_words_khmer;

/* Burmese: 41,009 words. */
extern const im_word_list im_words_burmese;

#ifdef __cplusplus
}
#endif
