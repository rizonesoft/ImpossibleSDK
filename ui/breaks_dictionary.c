#include "breaks_dictionary.h"
#include "text.h"
#include "unicode.h"

/* What a script says about its letters: a word that no list has goes on until one that may begin a word, and not right after one that
   needs another behind it. */
typedef struct word_script {
    uint32_t first, last;
    uint32_t begins[3][2];
    uint32_t leads[2], vowel; /* no word ends after one of these */
    uint32_t cut, twice; /* Thai: a sign that cuts a word short and one that repeats it belong to the word before them */
} word_script;

static const word_script scripts[] = {
    { 0x0E00u, 0x0E7Fu, { { 0x0E01u, 0x0E2Eu }, { 0x0E40u, 0x0E44u } }, { 0x0E40u, 0x0E44u }, 0x0E31u, 0x0E2Fu, 0x0E46u },
    { 0x0E80u, 0x0EFFu, { { 0x0E81u, 0x0EAEu }, { 0x0EDCu, 0x0EDDu }, { 0x0EC0u, 0x0EC4u } }, { 0x0EC0u, 0x0EC4u }, 0u, 0u, 0u },
    { 0x1000u, 0x109Fu, { { 0x1000u, 0x102Au } }, { 0u, 0u }, 0u, 0u, 0u },
    { 0x1780u, 0x17FFu, { { 0x1780u, 0x17B3u } }, { 0x17D2u, 0x17D2u }, 0u, 0u, 0u },
};
enum { SCRIPTS = sizeof scripts / sizeof scripts[0], ENDS = 20 };

static const im_word_list *in_use[SCRIPTS];

static size_t script_of(uint32_t cp) {
    size_t n = 0;
    while (n < SCRIPTS && (cp < scripts[n].first || cp > scripts[n].last)) n++;
    return n;
}

bool im_breaks_use_words(const im_word_list *list) {
    size_t n = list ? script_of(list->first) : SCRIPTS;
    if (n == SCRIPTS || scripts[n].first != list->first || !list->letters || !list->nodes || !list->size) return false;
    in_use[n] = list;
    return true;
}

void im_breaks_forget_words(uint32_t first) {
    size_t n = script_of(first);
    if (n < SCRIPTS) in_use[n] = NULL;
}

bool im_breaks_has_words(uint32_t cp) {
    size_t n = script_of(cp);
    return n < SCRIPTS && in_use[n];
}

static uint32_t take(const im_words_text *text, size_t *at) {
    if (text->cps) return text->cps[(*at)++];
    uint32_t cp = 0;
    size_t used = im_utf8_decode(text->utf8 + *at, text->len - *at, &cp);
    *at += used ? used : 1u;
    return cp;
}

static uint32_t peek(const im_words_text *text, size_t at) { return take(text, &at); }

static bool is_mark(uint32_t cp) {
    im_general_category gc = im_unicode_general_category(cp);
    return gc >= IM_GC_MN && gc <= IM_GC_ME;
}

/* A letter or a mark, and the two signs of Burmese that UAX #14 counts among them. Digits and other signs are not in a run. */
static bool in_run(const word_script *script, uint32_t cp) {
    return cp >= script->first && cp <= script->last && (im_unicode_general_category(cp) - IM_GC_LU <= IM_GC_ME - IM_GC_LU || (cp | 1u) == 0x109Fu);
}

size_t im_words_run(const im_words_text *text, size_t at) {
    size_t n = at < text->len ? script_of(peek(text, at)) : SCRIPTS;
    if (n == SCRIPTS || !in_use[n]) return at;
    for (size_t next = at; at < text->len && in_run(&scripts[n], take(text, &next));) at = next;
    return at;
}

/* The words of the list that the text has at one place. */
typedef struct words_at {
    size_t end[ENDS]; /* where each of them ends, the shortest first */
    uint8_t count;
    size_t looked; /* how many letters some word of the list begins with, and the one after them */
} words_at;

/* A node is its letters one behind the other, each with where its word goes on:
     bits 0 to 5   the letter, 63: 63 and the next byte
     bit 6         the last letter of the node
     bit 7         the next node follows this one, and is it
   Otherwise the distance to the next node follows, counted from behind it: two bytes, the higher first, or three when the first has its
   high bit. The end of a word has none. */
static void words_from(const im_word_list *list, const im_words_text *text, size_t at, size_t end, words_at *found) {
    const uint8_t *node = list->nodes, *stop = list->nodes + list->size;
    found->count = 0;
    found->looked = 0;
    for (;;) {
        uint32_t letter = 0;
        size_t next = at;
        if (at < end) {
            letter = take(text, &next) - list->first;
            found->looked++;
        }
        const uint8_t *on = NULL;
        for (bool last = false; !last && node < stop;) {
            uint8_t head = *node++;
            uint32_t n = head & 63u;
            last = head & 64u;
            if (n == 63u && node < stop) n += *node++;
            const uint8_t *goes = NULL;
            if (head & 128u) goes = node;
            else if (n && stop - node >= 3) {
                uint32_t far = *node++;
                if (far & 128u) far = (far & 127u) << 8 | *node++;
                far = far << 8 | *node++;
                goes = far < (uint32_t)(stop - node) ? node + far : stop;
            }
            if (!n) {
                if (found->count < ENDS) found->end[found->count++] = at;
            } else if (at < end && list->letters[n] == letter) {
                on = goes;
                break;
            }
        }
        if (!on) return;
        node = on;
        at = next;
    }
}

static bool any_word(const im_word_list *list, const im_words_text *text, size_t at, size_t end) {
    words_at found;
    words_from(list, text, at, end, &found);
    return found.count > 0;
}

/* Which of the words that begin here to take: the longest one behind which two more follow, else the shortest one behind which one more
   does, else the longest. ICU decides so, and Windows breaks Khmer, Lao and Burmese lines with ICU where it breaks them. */
static size_t best_end(const im_word_list *list, const im_words_text *text, const words_at *found, size_t end) {
    size_t best = found->end[found->count - 1u];
    if (found->count == 1u || best >= end) return best;
    for (size_t n = found->count; n-- > 0;) {
        words_at second;
        words_from(list, text, found->end[n], end, &second);
        if (!second.count) continue;
        best = found->end[n];
        if (second.end[second.count - 1u] >= end) return best;
        for (size_t k = second.count; k-- > 0;) {
            if (any_word(list, text, second.end[k], end)) return best;
        }
    }
    return best;
}

size_t im_words_next(const im_words_text *text, size_t run, size_t at, size_t end) {
    enum { SHORT = 3 };
    size_t which = at < end ? script_of(peek(text, at)) : SCRIPTS;
    if (which == SCRIPTS || !in_use[which]) return end;
    const word_script *script = &scripts[which];
    const im_word_list *list = in_use[which];

    /* A run of less than four letters is one word. */
    size_t from = at, letters = 0;
    for (size_t i = run; i < end && letters < 4u; letters++) take(text, &i);
    if (letters < 4u) return end;

    words_at found;
    words_from(list, text, at, end, &found);
    if (found.count) at = best_end(list, text, &found, end);
    letters = 0;
    for (size_t i = from; i < at; letters++) take(text, &i);

    /* Behind a short word, or none, stands something that the list has not: it goes on until a word of the list may begin. */
    if (at < end && letters < SHORT) {
        words_from(list, text, at, end, &found);
        if (!found.count && (!letters || found.looked < SHORT)) {
            for (uint32_t before = take(text, &at); at < end;) {
                size_t next = at;
                uint32_t cp = take(text, &next);
                bool may = (before < script->leads[0] || before > script->leads[1]) && before != script->vowel, begins = false;
                for (size_t n = 0; n < 3u; n++) begins |= cp >= script->begins[n][0] && cp <= script->begins[n][1];
                if (may && begins && any_word(list, text, at, end)) break;
                before = cp;
                at = next;
            }
        }
    }

    while (at < end && is_mark(peek(text, at))) take(text, &at);

    if (script->cut && at < end && at > from && !any_word(list, text, at, end)) {
        uint32_t before = 0;
        for (size_t i = from; i < at;) before = take(text, &i);
        if (peek(text, at) == script->cut && before != script->cut && before != script->twice) before = take(text, &at);
        if (at < end && peek(text, at) == script->twice && before != script->twice) take(text, &at);
    }
    return at;
}
