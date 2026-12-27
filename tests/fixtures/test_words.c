/* Where lines may break and where words begin in the lines of standard input, with the lists of parts/words. A line that begins with
   "- " has the first letter of its script behind it: its list is out of use from there on. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "breaks.h"
#include "text.h"
#include "words.h"

static void show(const char *what, const char *utf8, size_t len, const uint8_t *at) {
    printf("%s", what);
    for (size_t i = 0; i < len; i++) {
        if (at[i]) printf("|");
        putchar(utf8[i]);
    }
    printf("\n");
}

int main(void) {
    const im_word_list *all[] = { &im_words_thai, &im_words_lao, &im_words_khmer, &im_words_burmese };
    im_word_list wrong = im_words_thai;
    wrong.first++;
    if (im_breaks_use_words(NULL) || im_breaks_use_words(&wrong) || im_breaks_has_words(0x0E01u)) return 1;
    for (size_t n = 0; n < 4; n++) {
        if (!im_breaks_use_words(all[n]) || !im_breaks_has_words(all[n]->first + 1u)) return 1;
    }
    static char line[1u << 20];
    while (fgets(line, sizeof line, stdin)) {
        size_t len = strcspn(line, "\n"), count = 0;
        if (line[0] == '-') {
            im_breaks_forget_words((uint32_t)strtoul(line + 2, NULL, 16));
            continue;
        }
        /* Each of its own size, so a sanitizer sees a step too far. */
        char *utf8 = malloc(len ? len : 1u);
        uint32_t *cps = malloc((len + 1u) * sizeof *cps);
        size_t *from = malloc((len + 1u) * sizeof *from);
        uint8_t *breaks = malloc(len + 1u), *marks = calloc(len + 1u, 1u), *starts = calloc(len + 1u, 1u);
        if (!utf8 || !cps || !from || !breaks || !marks || !starts) return 2;
        memcpy(utf8, line, len);
        for (size_t i = 0; i < len; count++) {
            from[count] = i;
            i += im_utf8_decode(utf8 + i, len - i, &cps[count]);
        }
        if (len && !im_breaks_line(cps, count, breaks, count + 1u)) return 3;
        for (size_t i = 1; i < count; i++) marks[from[i]] = breaks[i] != IM_BREAK_NONE;
        show("L ", utf8, len, marks);
        im_breaks_word_starts(utf8, len, starts);
        show("W ", utf8, len, starts);
        if (count > 4000u) goto next; /* each step below reads its whole run, as one press of a key does */
        /* The same places from each side, one step at a time. */
        memset(marks, 0, len + 1u);
        for (size_t at = 0; at < len; at = im_breaks_next_word(utf8, len, at)) marks[at] = 1u;
        show("N ", utf8, len, marks);
        memset(marks, 0, len + 1u);
        for (size_t at = len; at > 0;) marks[at = im_breaks_prev_word(utf8, len, at)] = 1u;
        show("P ", utf8, len, marks);
    next:
        free(utf8); free(cps); free(from); free(breaks); free(marks); free(starts);
    }
    return 0;
}
