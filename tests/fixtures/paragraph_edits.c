/* Thousands of edits by chance in ui/paragraph.c: each has to leave what a layout from nothing makes of the same text, and one without
   memory has to leave what was there. Then im_paragraph_draw_part. Arguments: two fonts, the second for what the first one lacks, and
   the part to run: 0 to 3 are the edits without and with a second font and wrapping, 4 the rest, 5 those of Arabic in filled lines, 6 the same without memory at each step,
   7 those of scripts that are written in syllables and without spaces, with lists of words, 8 the same without memory at each step. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "paragraph.h"
#include "text.h"
#include "../../parts/words/words.h"

static long left = -1; /* allocations until one fails; -1 is never */
static bool failed;    /* one was refused */
static size_t held;

static void *take(void *ctx, size_t size) {
    (void)ctx;
    if (!left) {
        failed = true;
        return NULL;
    }
    if (left > 0) left--;
    held += size;
    return malloc(size);
}
static void *again(void *ctx, void *ptr, size_t old_size, size_t new_size) {
    void *more = take(ctx, new_size);
    if (!more) return NULL;
    if (ptr) memcpy(more, ptr, old_size < new_size ? old_size : new_size);
    held -= old_size;
    free(ptr);
    return more;
}
static void drop(void *ctx, void *ptr, size_t size) {
    (void)ctx;
    held -= size;
    free(ptr);
}

static uint32_t chance = 1;
static uint32_t pick(uint32_t below) {
    chance = chance * 1664525u + 1013904223u;
    return (uint32_t)(((uint64_t)chance * below) >> 32);
}

/* The first thing in which two layouts differ, or NULL. */
static const char *differs(const im_paragraph *a, const im_paragraph *b) {
    if (a->text_len != b->text_len || memcmp(a->text, b->text, a->text_len)) return "text";
    if (a->block_count != b->block_count || a->line_count != b->line_count || a->glyph_count != b->glyph_count || a->decor_count != b->decor_count) return "counts";
    if (a->width != b->width || a->height != b->height) return "size";
    for (uint32_t i = 0; i < a->block_count; i++) {
        const im_para_block *p = &a->blocks[i], *q = &b->blocks[i];
        if (p->byte_start != q->byte_start || p->byte_end != q->byte_end || p->byte_next != q->byte_next || p->line_start != q->line_start ||
            p->line_count != q->line_count || p->glyph_start != q->glyph_start || p->glyph_count != q->glyph_count || p->decor_start != q->decor_start ||
            p->decor_count != q->decor_count || p->y_start != q->y_start || p->height != q->height || p->max_line_width != q->max_line_width ||
            p->has_hard_break != q->has_hard_break || p->base_level != q->base_level) return "block";
    }
    for (uint32_t i = 0; i < a->line_count; i++) {
        const im_para_line *p = &a->lines[i], *q = &b->lines[i];
        if (p->byte_start != q->byte_start || p->byte_end != q->byte_end || p->glyph_start != q->glyph_start || p->glyph_count != q->glyph_count ||
            p->decor_start != q->decor_start || p->decor_count != q->decor_count || p->x != q->x || p->y != q->y || p->width != q->width ||
            p->full_width != q->full_width || p->height != q->height || p->baseline != q->baseline || p->hard_break_after != q->hard_break_after) return "line";
    }
    for (uint32_t i = 0; i < a->glyph_count; i++) {
        const im_para_glyph *p = &a->glyphs[i], *q = &b->glyphs[i];
        if (p->glyph_id != q->glyph_id || p->byte_offset != q->byte_offset || p->byte_len != q->byte_len || p->x != q->x || p->y != q->y ||
            p->advance != q->advance || p->stretch != q->stretch || p->x_offset != q->x_offset || p->y_offset != q->y_offset || p->font != q->font || p->missing_cp != q->missing_cp || p->bidi_level != q->bidi_level ||
            p->run_index != q->run_index) return "glyph";
    }
    for (uint32_t i = 0; i < a->decor_count; i++) {
        const im_para_decor_rect *p = &a->decors[i], *q = &b->decors[i];
        if (p->x != q->x || p->y != q->y || p->width != q->width || p->line_index != q->line_index || p->run_index != q->run_index) return "decor";
    }
    return NULL;
}

static uint8_t file[2][8 << 20];
static im_font font[2];
static const im_allocator alloc = {take, again, drop, NULL};
static im_para_run run;
static im_para_style style;

#define FAIL(...) do { printf(__VA_ARGS__); printf("\n"); return 1; } while (0)

static int edits(bool with_fallback, bool wrap, bool arabic, bool syllables, uint32_t most_lines) {
    static const char *const PIECES[] = {"a", "word ", "\n", "x\ny", "\xE2\x88\x9A", "\xCF\x80 ", "\xD7\xA9\xD7\x9C", "3.14", "  ", "\t", "\r\n", "long and longer words here", "", "\xE4\xB8\x96"};
    /* Words that join over an edit and over the end of a line, with vowels, and one that is longer than a line. */
    static const char *const ARABIC[] = {"\xD8\xA8", "\xD8\xB3\xD9\x84\xD8\xA7\xD9\x85 ", "\n", "\xD8\xAF", "\xD9\x90", "\xD9\x91\xD9\x8E", "\xD9\x80", " ", "a", "",
        "\xD9\x85\xD8\xB3\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A\xD8\xA7\xD8\xAA\xD8\xB3\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A", "\xE2\x80\x8D", "\xE2\x80\x8C", " \xD9\x84",
        "abc 12 ", "\xD8", "\xA8", "\xE2\x80", "\xD9\x8E\xD9\x91\xD9\x94"};
    /* Letters that move before and around others, words that a list parts anew when one letter more stands before them, and halves of both. */
    static const char *const SYLLABLES[] = {
        "\xE0\xB8\x81", "\xE0\xB8\x81\xE0\xB8\xB2\xE0\xB8\xA3",
        "\xE0\xB8\x9B\xE0\xB8\xA3\xE0\xB8\xB0\xE0\xB8\x8A\xE0\xB8\xB2\xE0\xB8\x8A\xE0\xB8\xB2\xE0\xB8\x95\xE0\xB8\xB4",
        "\xE0\xB9\x82\xE0\xB8\x94\xE0\xB8\xA2\xE0\xB8\x97\xE0\xB8\xB5\xE0\xB9\x88", "\xE0\xB9\x86", "\xE0\xB9\x89", "\xE0\xB9\x80", "\x0A", " ", "",
        "ab ", "\xE1\x9E\x81\xE1\x9F\x92\xE1\x9E\x98\xE1\x9F\x82\xE1\x9E\x9A", "\xE1\x9F\x92", "\xE1\x9E\x9A",
        "\xE1\x9E\x9F\xE1\x9F\x81\xE1\x9E\x85\xE1\x9E\x80\xE1\x9F\x92\xE1\x9E\x8A\xE1\x9E\xB8\xE1\x9E\x94\xE1\x9F\x92\xE1\x9E\x9A\xE1\x9E\x80\xE1\x9E\xB6\xE1\x9E\x9F",
        "\xE0\xA4\x95\xE0\xA5\x8D\xE0\xA4\xB7\xE0\xA4\xBF", "\xE0\xA5\x8D", "\xE0\xA4\xB0\xE0\xA5\x8D", "\xE0\xA4\xBF", "\xE2\x80\x8D", "\xE2\x80\x8C",
        "\xE0\xBA\x82\xE0\xBA\xAD\xE0\xBA\x87", "\xE1\x80\x99\xE1\x80\xBC\xE1\x80\x94\xE1\x80\xBA\xE1\x80\x99\xE1\x80\xAC", "\xE1\x80\x80\xE1\x80\xBA",
        "12", "\xE0", "\xB8", "\xE0\xB8"};
    im_paragraph p, fresh;
    im_font_fallback chain;
    im_font_fallback_init(&chain, alloc);
    if (with_fallback && !im_font_fallback_add(&chain, 0, "other", &font[1])) return 1;
    char start[8000] = "";
    for (int i = 0; i < (syllables ? 20 : arabic ? 30 : 150); i++) sprintf(start + strlen(start), syllables ? "%d \xE0\xB9\x82\xE0\xB8\x94\xE0\xB8\xA2\xE0\xB8\x97\xE0\xB8\xB5\xE0\xB9\x88\xE0\xB8\x81\xE0\xB8\xB2\xE0\xB8\xA3\xE0\xB8\xA2\xE0\xB8\xAD\xE0\xB8\xA1\xE0\xB8\xA3\xE0\xB8\xB1\xE0\xB8\x9A\xE0\xB8\x99\xE0\xB8\xB1\xE0\xB8\x9A\xE0\xB8\x96\xE0\xB8\xB7\xE0\xB8\xAD\xE0\xB9\x80\xE0\xB8\x81\xE0\xB8\xB5\xE0\xB8\xA2\xE0\xB8\xA3\xE0\xB8\x95\xE0\xB8\xB4\xE0\xB8\xA8\xE0\xB8\xB1\xE0\xB8\x81\xE0\xB8\x94\xE0\xB8\xB4\xE0\xB9\x8C\xE1\x9E\x94\xE1\x9F\x92\xE1\x9E\x9A\xE1\x9E\x87\xE1\x9E\xB6\xE1\x9E\x96\xE1\x9E\x9B\xE1\x9E\x9A\xE1\x9E\x8A\xE1\x9F\x92\xE1\x9E\x8B\xE0\xA4\xAE\xE0\xA4\xA8\xE0\xA5\x81\xE0\xA4\xB7\xE0\xA5\x8D\xE0\xA4\xAF\xE0\xA5\x8B\xE0\xA4\x82 \xE0\xA4\x95\xE0\xA5\x8B \xE0\xA4\x85\xE0\xA4\xA7\xE0\xA4\xBF\xE0\xA4\x95\xE0\xA4\xBE\xE0\xA4\xB0\xE0\xA5\x8B\xE0\xA4\x82\xE1\x80\x99\xE1\x80\xBC\xE1\x80\x94\xE1\x80\xBA\xE1\x80\x99\xE1\x80\xAC\xE1\x80\x94\xE1\x80\xAD\xE1\x80\xAF\xE1\x80\x84\xE1\x80\xBA\xE1\x80\x84\xE1\x80\xB6\x0A" : arabic ? "%d \xD8\xB3\xD9\x84\xD8\xA7\xD9\x85 \xD9\x83\xD8\xAA\xD8\xA8\n" : "row %d \xE2\x88\x9A words\n", i);
    const uint32_t len = (uint32_t)strlen(start);
    run = (im_para_run){.byte_end = len, .font = &font[0], .font_size = 14 * IM_ONE, .color = 0xFF000000u, .kerning = true,
                        .decorations = IM_PARA_DEC_UNDERLINE, .fallback = with_fallback ? &chain : NULL};
    style = (im_para_style){.max_width = wrap ? 120 * IM_ONE : 0, .wrap = wrap ? IM_PARA_WRAP : IM_PARA_NO_WRAP, .base_dir = arabic ? IM_BIDI_BASE_RTL : IM_BIDI_BASE_LTR,
                            .align = arabic ? IM_PARA_ALIGN_JUSTIFY : IM_PARA_ALIGN_LEFT};
    if (!im_paragraph_build(&p, alloc, start, len, &run, 1u, &style)) return 1;
    for (int turn = 0; turn < (arabic || syllables ? 700 : 1500); turn++) {
        uint32_t from = pick(p.text_len + 1u), to = pick(3) ? from : from + pick(turn % 50 ? 12 : 400);
        if (to > p.text_len) to = p.text_len;
        if ((arabic || syllables) && turn % 97 == 96) from = 0, to = p.text_len; /* all of it: the next edit writes in an empty paragraph */
        /* To where a letter begins, counted from the first byte on: a byte that is no UTF-8 is a letter of its own. */
        uint32_t at = 0, next = 0;
        for (uint32_t cp; next <= from && next < p.text_len; next += (uint32_t)im_utf8_decode(p.text + next, p.text_len - next, &cp)) at = next;
        if (from < p.text_len) from = at;
        for (uint32_t cp; at < to; ) at += (uint32_t)im_utf8_decode(p.text + at, p.text_len - at, &cp);
        to = at > from ? at : from;
        const char *piece = syllables ? SYLLABLES[pick(sizeof SYLLABLES / sizeof *SYLLABLES)] : arabic ? ARABIC[pick(sizeof ARABIC / sizeof *ARABIC)] : PIECES[pick(sizeof PIECES / sizeof *PIECES)];
        if (from == to && !*piece) continue;
        const bool refused = !pick(4);
        /* What was there and what has to be there, made from the bytes before the edit. */
        const uint32_t was_len = p.text_len, was_glyphs = p.glyph_count, now_len = was_len - (to - from) + (uint32_t)strlen(piece);
        char *was = malloc(was_len + 1u), *now = malloc(now_len + 1u);
        memcpy(was, p.text, was_len);
        memcpy(now, was, from);
        memcpy(now + from, piece, strlen(piece));
        memcpy(now + from + strlen(piece), was + to, was_len - to);
        failed = false;
        left = refused ? (long)pick(12) : -1;
        const bool done = im_paragraph_edit(&p, from, to, piece, strlen(piece), NULL, 0u);
        left = -1;
        if (done == failed) FAIL("edit %d %s", turn, done ? "says nothing of the memory it did not get" : "refused");
        if (!done && (p.text_len != was_len || memcmp(p.text, was, was_len) || p.glyph_count != was_glyphs)) FAIL("edit %d without memory changed something", turn);
        if (done && (p.text_len != now_len || memcmp(p.text, now, now_len))) FAIL("edit %d wrote another text", turn);
        if (done && p.last_measured_lines > most_lines && to - from < 100u) FAIL("edit %d measured %u lines of %u", turn, p.last_measured_lines, p.line_count);
        run.byte_end = p.text_len;
        {
            if (!im_paragraph_build(&fresh, alloc, done ? now : was, p.text_len, &run, 1u, &style)) FAIL("no fresh layout");
            const char *what = differs(&p, &fresh);
            im_paragraph_destroy(&fresh);
            if (what) FAIL("edit %d (%u to %u, %zu bytes, fallback %d, wrap %d): another %s", turn, from, to, strlen(piece), with_fallback, wrap, what);
        }
        free(was);
        free(now);
    }
    im_paragraph_destroy(&p);
    im_font_fallback_destroy(&chain);
    if (held) FAIL("%zu bytes are not given back", held);
    return 0;
}

/* Refuse one piece of memory after the other, until there is enough: first to a layout, then to an edit of it. Each time all is given back, what stood
   there stands there, and with memory the same step works. The text has all that joined scripts ask memory for: forms, marks in another order, a word
   over two lines, strokes and a second font. */
static int refusals(bool syllables) {
    static const char joined[] = "\xD8\xA8\xD9\x8E\xD9\x91\xD8\xAA \xD9\x85\xD8\xB3\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A\xD8\xAA\xD8\xB4\xD9\x81\xD9\x8A abc \xD8\xB3\xD9\x84\xD8\xA7\xD9\x85 \xD8\xB3\xD9\x84\xD8\xA7\xD9\x85\n\xE4\xB8\x96 \xD8\xB3\xD9\x84\xD8\xA7\xD9\x85";
    static const char parted[] = "\xE0\xB8\x81\xE0\xB8\x81\xE0\xB8\xB2\xE0\xB8\xA3\xE0\xB8\xA2\xE0\xB8\xAD\xE0\xB8\xA1\xE0\xB8\xA3\xE0\xB8\xB1\xE0\xB8\x9A\xE0\xB8\x99\xE0\xB8\xB1\xE0\xB8\x9A\xE0\xB8\x96\xE0\xB8\xB7\xE0\xB8\xAD\xE0\xB9\x80\xE0\xB8\x81\xE0\xB8\xB5\xE0\xB8\xA2\xE0\xB8\xA3\xE0\xB8\x95\xE0\xB8\xB4 \xE0\xA4\x95\xE0\xA5\x8D\xE0\xA4\xB7\xE0\xA4\xBF \xE0\xA4\xB0\xE0\xA5\x8D\xE0\xA4\x95\xE0\xA4\xBF \xE0\xA4\xB8\xE0\xA5\x87\xE0\xA4\x95\xE0\xA5\x80\xE0\xA6\xB0\xE0\xA7\x8D\xE0\xA6\x95\xE0\xA6\xBF \xE1\x9E\x94\xE1\x9F\x92\xE1\x9E\x9A\xE1\x9E\x87\xE1\x9E\xB6\xE1\x9E\x96\xE1\x9E\x9B\xE1\x9E\x9A\xE1\x9E\x8A\xE1\x9F\x92\xE1\x9E\x8B\x0A\xE4\xB8\x96 \xE0\xB8\x81\xE0\xB8\xB2\xE0\xB8\xA3\xE0\xB8\xA2\xE0\xB8\xAD\xE0\xB8\xA1\xE0\xB8\xA3\xE0\xB8\xB1\xE0\xB8\x9A\xE1\x9E\x93\xE1\x9E\xB7";
    const char *const text = syllables ? parted : joined;
    const char *const piece = syllables ? "\xE0\xB8\xB2\xE0\xB8\xA3\xE0\xB8\xA3\xE1\x9F\x92\xE1\x9E\x80\xE0\xA4\xBF" : "\xD8\xB3\xD9\x90\xD9\x91";
    static char after[sizeof joined + sizeof parted + 32];
    const uint32_t len = (uint32_t)strlen(text), add = (uint32_t)strlen(piece), at = 6;
    im_font_fallback chain;
    im_font_fallback_init(&chain, alloc);
    if (!im_font_fallback_add(&chain, 0, "other", &font[1])) return 1;
    const size_t own = held;
    run = (im_para_run){.byte_end = len, .font = &font[0], .font_size = 14 * IM_ONE, .color = 0xFF000000u, .kerning = true, .fallback = &chain};
    style = (im_para_style){.max_width = 70 * IM_ONE, .wrap = IM_PARA_WRAP, .base_dir = syllables ? IM_BIDI_BASE_LTR : IM_BIDI_BASE_RTL, .align = IM_PARA_ALIGN_JUSTIFY};
    memcpy(after, text, at);
    memcpy(after + at, piece, add);
    memcpy(after + at + add, text + at, len - at);
    im_paragraph before, wanted, p;
    if (!im_paragraph_build(&before, alloc, text, len, &run, 1u, &style)) return 1;
    im_para_run longer = run;
    longer.byte_end = len + add;
    if (!im_paragraph_build(&wanted, alloc, after, len + add, &longer, 1u, &style)) return 1;
    uint32_t strokes = 0;
    for (uint32_t i = 0; i < before.glyph_count; i++) strokes += before.glyphs[i].stretch > 0;
    if ((!strokes && !syllables) || before.line_count < 4u) FAIL("%u strokes in %u lines are no test", strokes, before.line_count);
    const size_t both = held;
    int steps[2] = {0, 0};
    for (bool done = false; !done; steps[0]++) {
        if (steps[0] > 5000) FAIL("a layout without end");
        failed = false;
        left = steps[0];
        done = im_paragraph_build(&p, alloc, text, len, &run, 1u, &style);
        left = -1;
        if (done == failed) FAIL("layout, refusal %d: it says %d", steps[0], done);
        if (!done && held != both) FAIL("layout, refusal %d: %zu bytes are not given back", steps[0], held - both);
        if (!done) {
            if (!im_paragraph_build(&p, alloc, text, len, &run, 1u, &style)) FAIL("layout, refusal %d: no second try", steps[0]);
        }
        const char *what = differs(&p, &before);
        if (what) FAIL("layout, refusal %d: another %s", steps[0], what);
        im_paragraph_destroy(&p);
    }
    for (bool done = false; !done; steps[1]++) {
        if (steps[1] > 5000) FAIL("an edit without end");
        if (!im_paragraph_build(&p, alloc, text, len, &run, 1u, &style)) return 1;
        failed = false;
        left = steps[1];
        done = im_paragraph_edit(&p, at, at, piece, add, NULL, 0u);
        left = -1;
        if (done == failed) FAIL("edit, refusal %d: it says %d", steps[1], done);
        if (!done) {
            const char *what = differs(&p, &before);
            if (what) FAIL("edit, refusal %d: it changed a %s", steps[1], what);
            if (!im_paragraph_edit(&p, at, at, piece, add, NULL, 0u)) FAIL("edit, refusal %d: no second try", steps[1]);
        }
        const char *what = differs(&p, &wanted);
        if (what) FAIL("edit, refusal %d: another %s", steps[1], what);
        im_paragraph_destroy(&p); /* room that it made before the refusal is its own until here */
        if (held != both) FAIL("edit, refusal %d: %zu bytes are not given back", steps[1], held - both);
    }
    if (steps[0] < 40 || steps[1] < 40) FAIL("only %d and %d refusals", steps[0], steps[1]);
    im_paragraph_destroy(&before);
    im_paragraph_destroy(&wanted);
    if (held != own) FAIL("%zu bytes are not given back", held - own);
    im_font_fallback_destroy(&chain);
    return held != 0;
}

/* A chain that got another font chooses anew in the whole text, at the next edit. */
static int growing(void) {
    im_paragraph p;
    im_font_fallback chain;
    im_font_fallback_init(&chain, alloc);
    const char *text = "one\ntwo\n\xE2\x88\x9A";
    run = (im_para_run){.byte_end = (uint32_t)strlen(text), .font = &font[0], .font_size = 14 * IM_ONE, .fallback = &chain};
    if (!im_paragraph_build(&p, alloc, text, strlen(text), &run, 1u, &style) || !p.glyphs[p.glyph_count - 1u].missing_cp) FAIL("nothing was missing");
    if (!im_font_fallback_add(&chain, 0, "other", &font[1]) || !im_paragraph_edit(&p, 0, 0, "a", 1, NULL, 0u)) return 1;
    if (p.glyphs[p.glyph_count - 1u].font != &font[1]) FAIL("the new font is not used");
    im_paragraph_destroy(&p);
    im_font_fallback_destroy(&chain);
    return held != 0;
}

/* An edit may begin only where a letter does, counted from the first byte of the text on: in broken UTF-8 too, where a wrong byte is a
   letter of its own. */
static int letters(void) {
    static const char bytes[] = "a\x80\xBF\xC3\xA9\xE2\x88\x9A\xF0\x9F\x98\x80\xE2\x88\xF0\x9F\xC2\xED\xA0\xFF";
    im_paragraph p;
    for (int turn = 0; turn < 400; turn++) {
        char text[24];
        bool begins[25] = {false};
        const uint32_t len = 1u + pick(24);
        for (uint32_t i = 0; i < len; i++) text[i] = bytes[pick((uint32_t)sizeof bytes - 1u)];
        for (uint32_t at = 0, cp; at < len; at += (uint32_t)im_utf8_decode(text + at, len - at, &cp)) begins[at] = true;
        begins[len] = true;
        run = (im_para_run){.byte_end = len, .font = &font[0], .font_size = 14 * IM_ONE};
        if (!im_paragraph_build(&p, alloc, text, len, &run, 1u, &style)) FAIL("no layout of broken text");
        for (uint32_t at = 0; at <= len; at++)
            if (im_paragraph_edit(&p, at, at, "", 0, NULL, 0u) != begins[at]) FAIL("turn %d: byte %u of %u is%s the beginning of a letter", turn, at, len, begins[at] ? "" : " not");
        im_paragraph_destroy(&p);
    }
    return held != 0;
}

static uint32_t sheet[4][60 * 300];

static bool draw(const im_paragraph *p, uint32_t *pixels, uint32_t from, uint32_t to, uint32_t colour) {
    im_surface s;
    memset(&s, 0, sizeof s);
    s.pixels = pixels, s.width = s.stride = 300, s.height = 60, s.scale = IM_ONE;
    for (int i = 0; i < 60 * 300; i++) pixels[i] = 0xFFFFFFFFu;
    return im_paragraph_draw_part(&s, alloc, p, 4 * IM_ONE, 4 * IM_ONE, from, to, colour);
}

static int part(void) {
    im_paragraph p;
    const char *text = "black red black";
    run = (im_para_run){.byte_end = (uint32_t)strlen(text), .font = &font[0], .font_size = 20 * IM_ONE, .color = 0xFF000000u};
    if (!im_paragraph_build(&p, alloc, text, strlen(text), &run, 1u, &style)) return 1;
    if (!draw(&p, sheet[0], 0, 0, 0xFFFF0000u) || !draw(&p, sheet[1], 6, 9, 0xFFFF0000u) || !draw(&p, sheet[2], 0, p.text_len, 0xFFFF0000u)) return 1;
    p.runs[0].color = 0xFFFF0000u;
    if (!draw(&p, sheet[3], 0, 0, 0)) return 1;
    if (memcmp(sheet[2], sheet[3], sizeof sheet[2])) FAIL("the whole as a part is not the whole");
    const int64_t begins = (4 * IM_ONE + p.glyphs[6].x) >> 16, ends = (4 * IM_ONE + p.glyphs[9].x) >> 16;
    int red = 0;
    for (int i = 0; i < 60 * 300; i++) {
        const int x = i % 300;
        if (x >= begins - 1 && x <= ends) red += sheet[1][i] != sheet[0][i];
        else if (sheet[1][i] != sheet[0][i]) FAIL("another colour at %d", x);
        if (x > begins + 1 && x < ends - 1 && sheet[1][i] != sheet[3][i]) FAIL("not the colour of the part at %d", x);
    }
    im_paragraph_destroy(&p);
    if (red < 20) FAIL("the part has no colour of its own");
    return held != 0;
}

int main(int argc, char **argv) {
    for (int i = 0; i < 2; i++) {
        FILE *in = argc > i + 1 ? fopen(argv[i + 1], "rb") : NULL;
        const size_t size = in ? fread(file[i], 1, sizeof file[i], in) : 0;
        if (in) fclose(in);
        if (!size || !im_font_init(&font[i], file[i], size)) return 4;
    }
    const int which = argc > 3 ? argv[3][0] - '0' : -1;
    if (which < 0 || which > 8) return 5;
    if (which > 6 && (!im_breaks_use_words(&im_words_thai) || !im_breaks_use_words(&im_words_khmer))) return 5;
    return which == 6 || which == 8 ? refusals(which == 8) : which == 7 ? edits(true, true, false, true, 400) : which == 5 ? edits(false, true, true, false, 60) : which < 4 ? edits(which >> 1, which & 1, false, false, 60) : growing() || letters() || part();
}
