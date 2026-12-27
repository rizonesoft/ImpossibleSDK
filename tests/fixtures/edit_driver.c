/* Drives ui/edit.c for tests/test_edit.py: one command a line, bytes as hex, one answer a line. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "breaks.h"
#include "edit.h"
#include "../../parts/words/words.h"

static long left = -1; /* allocations until one fails; -1 is never */
static size_t held;

static void *take(void *ctx, size_t size) {
    (void)ctx;
    if (!left) return NULL;
    if (left > 0) left--;
    held += size;
    return malloc(size);
}

static void *again(void *ctx, void *ptr, size_t old_size, size_t new_size) {
    void *more = take(ctx, new_size);
    if (!more) return NULL;
    if (ptr) memcpy(more, ptr, old_size < new_size ? old_size : new_size);
    held -= ptr ? old_size : 0u;
    free(ptr);
    return more;
}

static void drop(void *ctx, void *ptr, size_t size) {
    (void)ctx;
    held -= size;
    free(ptr);
}

static bool no_digit(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    for (size_t i = 0; i < len; i++) if (utf8[i] >= '0' && utf8[i] <= '9') return false;
    return true;
}

int main(void) {
    unsigned brief = 0;
    static char line[1 << 20], word[16], hex[1 << 20], bytes[1 << 19];
    im_edit e;
    const im_allocator alloc = {take, again, drop, NULL};
    if (!im_edit_init(&e, alloc) || !im_breaks_use_words(&im_words_thai)) return 1;
    while (fgets(line, sizeof line, stdin)) {
        unsigned a = 0, b = 0;
        size_t n = 0;
        int done = 0;
        hex[0] = '\0';
        sscanf(line, "%15s %u %u %1048575s", word, &a, &b, hex);
        for (; hex[2 * n]; n++) {
            unsigned byte;
            sscanf(hex + 2 * n, "%2x", &byte);
            bytes[n] = (char)byte;
        }
        char *text = malloc(n ? n : 1); /* of its exact size, so that a sanitizer sees a read beyond it */
        memcpy(text, bytes, n);
        if (!strcmp(word, "new")) {
            im_edit_destroy(&e);
            if (held) return 2;
            if (!im_edit_init(&e, alloc)) return 1;
        } else if (!strcmp(word, "most")) e.max_length = a;
        else if (!strcmp(word, "case")) e.casing = (im_edit_casing)a;
        else if (!strcmp(word, "many")) e.many_lines = a;
        else if (!strcmp(word, "read_only")) e.read_only = a;
        else if (!strcmp(word, "no_digit")) e.allow = a ? no_digit : NULL;
        else if (!strcmp(word, "fail")) left = (long)a - 1;
        else if (!strcmp(word, "set")) done = im_edit_set_text(&e, text, n);
        else if (!strcmp(word, "put")) done = im_edit_put(&e, text, n);
        else if (!strcmp(word, "type")) done = im_edit_type(&e, text, n);
        else if (!strcmp(word, "paste")) done = im_edit_paste(&e, text, n);
        else if (!strcmp(word, "back")) done = im_edit_back(&e, a);
        else if (!strcmp(word, "delete")) done = im_edit_delete(&e, a);
        else if (!strcmp(word, "brief")) brief = a;
        else if (!strcmp(word, "drop")) done = im_edit_drop(&e, a, text, n);
        else if (!strcmp(word, "long")) {
            /* A paste of `a` letters, or of more than any text may have. */
            char *much = malloc(a);
            memset(much, 'a', a);
            done = b == 0 ? im_edit_paste(&e, much, a) : b == 1 ? im_edit_put(&e, much, a) : im_edit_set_text(&e, much, a);
            free(much);
        } else if (!strcmp(word, "again")) { /* a piece of the text itself */
            done = im_edit_put(&e, e.text + a, b);
        } else if (!strcmp(word, "paste_own")) {
            done = im_edit_paste(&e, e.text + a, b);
        } else if (!strcmp(word, "size")) { /* what the steps take beside the text, and the text's length: not the text itself */
            printf("%zu %u\n", held - e.text_cap, e.len);
            fflush(stdout);
            free(text);
            continue;
        }
        else if (!strcmp(word, "undo")) done = im_edit_undo(&e);
        else if (!strcmp(word, "redo")) done = im_edit_redo(&e);
        else if (!strcmp(word, "forget")) im_edit_forget(&e);
        else if (!strcmp(word, "select")) im_edit_select(&e, a, b);
        else if (!strcmp(word, "move")) im_edit_move(&e, a, b);
        else if (!strcmp(word, "next_word")) done = (int)im_breaks_next_word(e.text, e.len, a);
        else if (!strcmp(word, "prev_word")) done = (int)im_breaks_prev_word(e.text, e.len, a);
        else if (!strcmp(word, "next")) done = (int)im_breaks_next_grapheme(e.text, e.len, a);
        else if (!strcmp(word, "prev")) done = (int)im_breaks_prev_grapheme(e.text, e.len, a);
        else return 3;
        free(text);
        printf("%d %u %u %d %d ", done, e.anchor, e.active, im_edit_can_undo(&e), im_edit_can_redo(&e));
        for (unsigned i = 0; i < e.len && !brief; i++) printf("%02x", (unsigned char)e.text[i]);
        printf("%s\n", e.text[e.len] ? " no end" : "");
        fflush(stdout);
    }
    im_edit_destroy(&e);
    return held ? 2 : 0;
}
