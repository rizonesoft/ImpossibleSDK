/* The letters of joined scripts (D01 T02 section 12): their forms, the order of their marks and what a paragraph makes of them.
   Without arguments it checks the rules. With a font, a file of words and a size it says the glyphs of each word and where they stand;
   a fourth argument names a second font: the letters of the odd places are written in it, each in a run of its own ("-" for none). With a "+"
   before its name it is the font for what the first one lacks. A fifth is the width of lines that are filled, and a sixth the file for a picture
   of the first text. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "caret.h"
#include "font.h"
#include "paragraph.h"
#include "shape_joining.h"
#include "text.h"

static void *a_alloc(void *c, size_t n) { (void)c; return malloc(n ? n : 1u); }
static void *a_realloc(void *c, void *p, size_t o, size_t n) { (void)c; (void)o; return realloc(p, n ? n : 1u); }
static void a_free(void *c, void *p, size_t o) { (void)c; (void)o; free(p); }

enum { ISOL = IM_FORM_ISOLATED, FINA = IM_FORM_FINAL, MEDI = IM_FORM_MEDIAL, INIT = IM_FORM_INITIAL,
       FIN2 = IM_FORM_FINAL2, FIN3 = IM_FORM_FINAL3, MED2 = IM_FORM_MEDIAL2 };

typedef struct form_case { const char *what; uint32_t cps[8]; uint8_t want[8]; size_t count; } form_case;

static void test_forms(void) {
    static const form_case cases[] = {
        { "one letter", { 0x0628 }, { ISOL }, 1 },
        { "beh teh theh", { 0x0628, 0x062A, 0x062B }, { INIT, MEDI, FINA }, 3 },
        { "an alef joins only what is before it", { 0x0628, 0x0627, 0x0628 }, { INIT, FINA, ISOL }, 3 },
        { "marks are passed over", { 0x0628, 0x064E, 0x0651, 0x062A, 0x0650 }, { INIT, 0, 0, FINA, 0 }, 5 },
        { "a mark alone", { 0x064E }, { 0 }, 1 },
        { "a hamza joins nothing", { 0x0628, 0x0621, 0x0628 }, { ISOL, 0, ISOL }, 3 },
        { "tatweel", { 0x0640, 0x0628, 0x0640 }, { 0, MEDI, 0 }, 3 },
        { "the joiner", { 0x200D, 0x0628, 0x200D }, { 0, MEDI, 0 }, 3 },
        { "the non-joiner", { 0x0628, 0x200C, 0x0628 }, { ISOL, 0, ISOL }, 3 },
        { "a space", { 0x0628, 0x062A, 0x0020, 0x0628 }, { INIT, FINA, 0, ISOL }, 4 },
        { "a Latin letter", { 0x0628, 0x0041, 0x0628 }, { ISOL, 0, ISOL }, 3 },
        { "N'Ko", { 0x07D3, 0x07CA, 0x07EB, 0x07D3 }, { INIT, MEDI, 0, FINA }, 4 },
        { "Syriac beth", { 0x0712, 0x0712, 0x0712 }, { INIT, MEDI, FINA }, 3 },
        { "an Alaph alone", { 0x0710 }, { ISOL }, 1 },
        { "an Alaph that begins", { 0x0710, 0x0712 }, { ISOL, ISOL }, 2 },
        { "an Alaph joined at the end", { 0x0712, 0x0710 }, { INIT, FINA }, 2 },
        { "an Alaph joined inside", { 0x0712, 0x0710, 0x0712 }, { INIT, MED2, ISOL }, 3 },
        { "an Alaph after a letter that does not join", { 0x0717, 0x0710 }, { ISOL, FIN2 }, 2 },
        { "an Alaph after Dalath", { 0x0715, 0x0710 }, { ISOL, FIN3 }, 2 },
        { "an Alaph after Rish, with a mark", { 0x072A, 0x0730, 0x0710 }, { ISOL, 0, FIN3 }, 3 },
        { "an Alaph after Dalath, inside", { 0x0715, 0x0710, 0x0712 }, { ISOL, ISOL, ISOL }, 3 },
        { "Mongolian", { 0x1820, 0x1820, 0x1820 }, { INIT, MEDI, FINA }, 3 },
    };
    for (size_t n = 0; n < sizeof(cases) / sizeof(cases[0]); ++n) {
        uint8_t got[8];
        memset(got, 0xEE, sizeof(got));
        bool any = false, want_any = false;
        any = im_joining_forms(cases[n].cps, cases[n].count, 0u, 0u, got);
        for (size_t i = 0; i < cases[n].count; ++i) {
            want_any = want_any || cases[n].want[i] != 0;
            if (got[i] != cases[n].want[i]) {
                printf("%s: letter %u has form %u where %u is right\n", cases[n].what, (unsigned)i, got[i], cases[n].want[i]);
                exit(1);
            }
        }
        assert(any == want_any);
        assert(cases[n].count == 8 || got[cases[n].count] == 0xEE); /* nothing is written past the end */
    }
    assert(!im_joining_forms(NULL, 0, 0u, 0u, NULL));
}

/* Marks in the order in which they stand on a letter: a Hamza below and above, a Shadda, the vowels, and a Maddah. */
static const uint32_t MARKS[] = { 0x0655, 0x0654, 0x0651, 0x064B, 0x064C, 0x064D, 0x064E, 0x064F, 0x0650, 0x0652, 0x0670, 0x0653 };
enum { MANY_MARKS = 50000 };

static uint32_t mixed_mark(size_t i) { /* all of them, in no order */
    return MARKS[(i * 7u + i / 12u * 5u + i / 5u) % (sizeof(MARKS) / sizeof(MARKS[0]))];
}

/* The right order, written down: which mark goes before which, and those above the letter as they were typed from the first Maddah on. */
static void right_order(const uint32_t *cps, size_t count, uint32_t *want) {
    size_t placed = 0, maddah = 0;
    while (maddah < count && cps[maddah] != 0x0653) ++maddah;
    for (size_t m = 0; m < sizeof(MARKS) / sizeof(MARKS[0]) - 1u; ++m)
        for (size_t i = 0; i < count; ++i) if (cps[i] == MARKS[m] && (cps[i] != 0x0654 || i < maddah)) want[placed++] = (uint32_t)i;
    for (size_t i = maddah; i < count; ++i) if (cps[i] == 0x0653 || cps[i] == 0x0654) want[placed++] = (uint32_t)i;
    assert(placed == count);
}

typedef struct order_case { const char *what; uint32_t cps[6]; uint32_t want[6]; size_t count; } order_case;

static void test_mark_order(void) {
    static const order_case cases[] = {
        { "a vowel before its shadda", { 0x0628, 0x064E, 0x0651, 0x062A }, { 0, 2, 1, 3 }, 4 },
        { "in order already", { 0x0628, 0x0651, 0x064E }, { 0, 1, 2 }, 3 },
        { "a hamza above goes first", { 0x0628, 0x0651, 0x064E, 0x0654 }, { 0, 3, 1, 2 }, 4 },
        { "a hamza below goes before one above", { 0x0628, 0x064E, 0x0654, 0x0655 }, { 0, 3, 2, 1 }, 4 },
        { "two of a kind keep their order", { 0x0628, 0x0654, 0x06E7 }, { 0, 1, 2 }, 3 },
        { "each letter has its own", { 0x0628, 0x064E, 0x0628, 0x0651 }, { 0, 1, 2, 3 }, 4 },
        { "marks at the beginning", { 0x064E, 0x0651 }, { 1, 0 }, 2 },
        { "a hamza after a maddah stays behind it", { 0x0628, 0x0653, 0x0654 }, { 0, 1, 2 }, 3 },
        { "and one before it goes first", { 0x0628, 0x0654, 0x0653, 0x0654, 0x0651 }, { 0, 1, 4, 2, 3 }, 5 },
        { "a hamza below after a dot below stays behind it", { 0x0628, 0x064E, 0x065C, 0x0655 }, { 0, 1, 2, 3 }, 4 },
        { "Latin marks stay", { 0x0061, 0x0301, 0x0323 }, { 0, 1, 2 }, 3 },
    };
    for (size_t n = 0; n < sizeof(cases) / sizeof(cases[0]); ++n) {
        uint32_t got[6];
        im_joining_mark_order(cases[n].cps, cases[n].count, got);
        for (size_t i = 0; i < cases[n].count; ++i) {
            if (got[i] != cases[n].want[i]) {
                printf("%s: place %u has mark %u where %u is right\n", cases[n].what, (unsigned)i, (unsigned)got[i], (unsigned)cases[n].want[i]);
                exit(1);
            }
        }
    }
    /* A run longer than any word has is put in order too. */
    static uint32_t many[MANY_MARKS], order[MANY_MARKS], want[MANY_MARKS];
    static const size_t lengths[] = { 2, 29, 30, 31, 32, 400, MANY_MARKS };
    for (size_t n = 0; n < sizeof(lengths) / sizeof(lengths[0]); ++n) {
        for (size_t i = 0; i < lengths[n]; ++i) many[i] = mixed_mark(i);
        right_order(many, lengths[n], want);
        im_joining_mark_order(many, lengths[n], order);
        if (memcmp(order, want, lengths[n] * sizeof(order[0]))) {
            printf("%u marks are not in order\n", (unsigned)lengths[n]);
            exit(1);
        }
    }
}

/* Where a stroke goes in a word: before which letter. The order of the places is that of WinUI's lines, tests/fixtures/justified_lines.json. */
static void test_stretch(void) {
    static const struct { const char *what; uint32_t cps[8]; size_t count; int from; } cases[] = {
        { "after a Seen, before all others", { 0x0628, 0x0633, 0x0628, 0x062F }, 4, 1 },
        { "after the writer's own Tatweel", { 0x0633, 0x0628, 0x0640, 0x0628 }, 4, 2 },
        { "before a final Dal", { 0x0628, 0x0644, 0x062F }, 3, 1 },
        { "of two places as good the last", { 0x062A, 0x0645, 0x0645, 0x0645 }, 4, 2 },
        { "never within Lam and Alef", { 0x0644, 0x0627 }, 2, -1 },
        { "but before the two", { 0x0628, 0x0644, 0x0627 }, 3, 0 },
        { "no place where nothing joins", { 0x062F, 0x0627, 0x0631 }, 3, -1 },
        { "Syriac", { 0x0712, 0x0712, 0x0712 }, 3, 1 },
        { "N'Ko has no stroke", { 0x07D3, 0x07CA, 0x07D3 }, 3, -1 },
        { "marks do not count", { 0x0633, 0x0650, 0x0628 }, 3, 0 },
    };
    for (size_t n = 0; n < sizeof(cases) / sizeof(cases[0]); ++n) {
        im_stretch_scan scan = { 0 };
        for (size_t i = 0; i < cases[n].count; ++i) im_stretch_scan_next(&scan, cases[n].cps[i], (uint32_t)i);
        im_stretch_scan_next(&scan, 0x0020, (uint32_t)cases[n].count);
        int from = scan.rank ? (int)scan.from : -1;
        if (from != cases[n].from) {
            printf("%s: the stroke goes after letter %d where %d is right\n", cases[n].what, from, cases[n].from);
            exit(1);
        }
    }
}

/* A part of a word that stands on two lines has the forms of the whole: the letters beside the part count. */
static void test_forms_beside(void) {
    const uint32_t word[] = { 0x0628, 0x062A };
    uint8_t got[2];
    assert(im_joining_forms(word, 2, 0x0628, 0x0628, got) && got[0] == MEDI && got[1] == MEDI);
    assert(im_joining_forms(word, 2, 0x0627, 0x0628, got) && got[0] == INIT && got[1] == MEDI);
    assert(im_joining_forms(word, 2, 0x0628, 0x0621, got) && got[0] == MEDI && got[1] == FINA);
}

static uint8_t *read_file(const char *path, size_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *bytes = (uint8_t *)malloc((size_t)n + 1u);
    *size = fread(bytes, 1, (size_t)n, f);
    bytes[*size] = 0;
    fclose(f);
    return bytes;
}

static const im_allocator PLAIN = { a_alloc, a_realloc, a_free, NULL };

static void build(im_paragraph *p, const im_font *font, const char *text, size_t n, int width, bool filled) {
    im_para_run run = { .byte_end = (uint32_t)n, .font = font, .font_size = 20 * IM_ONE, .color = 0xFF000000u, .kerning = true };
    im_para_style style = { .base_dir = IM_BIDI_BASE_RTL, .align = filled ? IM_PARA_ALIGN_JUSTIFY : IM_PARA_ALIGN_LEFT, .max_width = width * IM_ONE, .wrap = IM_PARA_WRAP };
    if (!im_paragraph_build(p, PLAIN, text, n, &run, 1u, &style)) { printf("no layout of %u bytes\n", (unsigned)n); exit(1); }
}

#define MUST(what, ...) do { if (!(what)) { printf(__VA_ARGS__); printf(" (%s)\n", #what); exit(1); } } while (0)

/* Marks in any order give the glyphs of the same marks in the right one, however many there are. */
static void test_marks_in_a_paragraph(const im_font *font) {
    static const size_t lengths[] = { 5, 31, 400, 3000 };
    for (size_t n = 0; n < sizeof(lengths) / sizeof(lengths[0]); ++n) {
        const size_t count = lengths[n];
        char *text[2];
        uint32_t *cps = (uint32_t *)malloc(count * 4u), *order = (uint32_t *)malloc(count * 4u);
        for (size_t i = 0; i < count; ++i) cps[i] = mixed_mark(i);
        right_order(cps, count, order);
        for (int t = 0; t < 2; ++t) {
            text[t] = (char *)malloc(count * 2u + 4u);
            memcpy(text[t], "\xD8\xA8", 2);
            for (size_t i = 0; i < count; ++i) {
                uint32_t cp = t ? cps[order[i]] : cps[i];
                text[t][2u + 2u * i] = (char)(0xC0u | cp >> 6);
                text[t][3u + 2u * i] = (char)(0x80u | (cp & 63u));
            }
            memcpy(text[t] + 2u + 2u * count, "\xD8\xAA", 2);
        }
        im_paragraph typed, right;
        build(&typed, font, text[0], count * 2u + 4u, 300, true);
        build(&right, font, text[1], count * 2u + 4u, 300, true);
        MUST(typed.glyph_count == right.glyph_count, "%u marks", (unsigned)count);
        for (uint32_t i = 0; i < typed.glyph_count; ++i)
            MUST(typed.glyphs[i].glyph_id == right.glyphs[i].glyph_id && typed.glyphs[i].x_offset == right.glyphs[i].x_offset && typed.glyphs[i].y_offset == right.glyphs[i].y_offset &&
                 typed.glyphs[i].byte_offset == right.glyphs[i].byte_offset, "%u marks, glyph %u", (unsigned)count, (unsigned)i);
        im_paragraph_destroy(&typed);
        im_paragraph_destroy(&right);
        free(text[0]); free(text[1]); free(cps); free(order);
    }
}

/* The places where a click in a line can put the caret, as a set of bytes. */
static uint32_t stops_of(const im_paragraph *p, uint32_t line, bool *stops) {
    uint32_t count = 0;
    memset(stops, 0, p->text_len + 1u);
    const int64_t y = p->lines[line].y + p->lines[line].height / 2;
    for (int64_t x = -4 * IM_ONE; x <= p->style.max_width + 4 * IM_ONE; x += IM_ONE / 8) {
        im_caret_hit hit;
        MUST(im_caret_hit_test(p, x, y, &hit) && hit.line_index == line, "line %u", (unsigned)line);
        MUST(im_caret_normalize_pos(p, hit.pos).byte_offset == hit.pos.byte_offset, "byte %u is inside of a letter", (unsigned)hit.pos.byte_offset);
        count += !stops[hit.pos.byte_offset];
        stops[hit.pos.byte_offset] = true;
    }
    return count;
}

static int64_t selected(const im_paragraph *p, uint32_t line, uint32_t from, uint32_t to) {
    im_caret_sel_rect rects[64];
    uint32_t count = 0;
    int64_t sum = 0;
    MUST(im_caret_selection_rects(p, (im_caret_pos){ from, IM_CARET_LEADING }, (im_caret_pos){ to, IM_CARET_LEADING }, rects, 64u, &count), "%u to %u", (unsigned)from, (unsigned)to);
    for (uint32_t i = 0; i < count; ++i) {
        MUST(rects[i].width >= 0, "a rectangle of less than nothing");
        if (rects[i].line_index == line) sum += rects[i].width;
    }
    return sum;
}

/* A stroke is no letter: a filled line has the places for the caret that it has when it is not filled, the pointer finds each of them where it is drawn,
   and what is selected is as wide as the letters with their strokes. */
static void test_pointer(const im_font *font) {
    static const struct { const char *text; int width; bool one_way; } cases[] = {
        { "\u0641\u064A \u0627\u0644\u0645\u0633\u062A\u0642\u0628\u0644 \u0633\u064A\u0643\u0648\u0646 \u0645\u0646 \u0627\u0644\u0645\u0645\u0643\u0646 \u0643\u062A\u0627\u0628\u0629 \u0627\u0644\u0646\u0635", 130, true },
        { "\u0633\u0644\u0627\u0645 \u0644\u0627 \u0628\u0644\u0627\u0628 \u0642\u0627\u0644 \u0627\u0644\u0644\u0647 \u0633\u0644\u0627\u0645", 90, true },                    /* Lam with Alef */
        { "\u0628\u064E\u0651\u062A \u0645\u064F\u062D\u064E\u0645\u064E\u0651\u062F\u064C \u0633\u064E\u0651\u0628 \u0628\u064E\u0654\u062A\u0650 \u0643\u062A\u0628", 80, true }, /* marks that change places */
        { "\u0645\u0631\u062D\u0628\u0627abcdefghijklmnop \u0633\u0644\u0627\u0645 hello 12 \u0645\u0633\u062A\u0642\u0628\u0644 \u0639\u0644\u064A\u0643\u0645 \u0628\u064A\u062A", 90, false },
    };
    uint32_t strokes = 0;
    for (size_t n = 0; n < sizeof(cases) / sizeof(cases[0]); ++n) {
        im_paragraph filled, loose;
        build(&filled, font, cases[n].text, strlen(cases[n].text), cases[n].width, true);
        build(&loose, font, cases[n].text, strlen(cases[n].text), cases[n].width, false);
        MUST(filled.line_count == loose.line_count && filled.line_count > 1u, "case %u", (unsigned)n);
        for (uint32_t i = 0; i < filled.glyph_count; ++i) strokes += filled.glyphs[i].stretch > 0;
        for (uint32_t l = 0; l < filled.line_count; ++l) {
            bool stops[2][256];
            const im_para_line *line = &filled.lines[l];
            const uint32_t many = stops_of(&filled, l, stops[0]), as_many = stops_of(&loose, l, stops[1]);
            MUST(many == as_many && !memcmp(stops[0], stops[1], filled.text_len + 1u), "case %u, line %u: %u places for the caret, %u without strokes", (unsigned)n, (unsigned)l, (unsigned)many, (unsigned)as_many);
            int64_t sum = 0;
            for (uint32_t at = line->byte_start, next; at < line->byte_end; at = next) {
                for (next = at + 1u; next < line->byte_end && im_caret_normalize_pos(&filled, (im_caret_pos){ next, IM_CARET_LEADING }).byte_offset != next;) ++next;
                const int64_t wide = selected(&filled, l, at, next);
                MUST(wide + IM_ONE / 64 >= selected(&loose, l, at, next), "case %u: byte %u is narrower in a filled line", (unsigned)n, (unsigned)at);
                sum += wide;
                im_caret_rect rect;
                im_caret_hit hit;
                MUST(im_caret_rect_for_pos(&filled, (im_caret_pos){ at, IM_CARET_LEADING }, IM_ONE, &rect) && rect.line_index == l, "case %u, byte %u", (unsigned)n, (unsigned)at);
                MUST(im_caret_hit_test(&filled, rect.x, rect.y + rect.height / 2, &hit), "case %u, byte %u", (unsigned)n, (unsigned)at);
                if (cases[n].one_way) MUST(hit.pos.byte_offset == at, "case %u: the caret before byte %u is drawn where the pointer finds byte %u", (unsigned)n, (unsigned)at, (unsigned)hit.pos.byte_offset);
            }
            const int64_t whole = selected(&filled, l, line->byte_start, line->byte_end);
            bool drawn_out = false;
            for (uint32_t i = 0; i < line->glyph_count; ++i) drawn_out = drawn_out || filled.glyphs[line->glyph_start + i].stretch > 0;
            MUST(!drawn_out || whole + IM_ONE / 16 >= filled.style.max_width, "case %u, line %u: strokes, and only %d wide", (unsigned)n, (unsigned)l, (int)(whole >> 16));
            MUST(llabs(whole - sum) <= IM_ONE / 16, "case %u, line %u: the letters are %d wide, all of them %d", (unsigned)n, (unsigned)l, (int)(sum >> 16), (int)(whole >> 16));
        }
        /* Letter by letter to the left and back: the same places, and as many as without strokes. */
        uint32_t went[2] = { 0, 0 }, path[256];
        for (int f = 0; f < 2; ++f) {
            const im_paragraph *p = f ? &loose : &filled;
            im_caret_nav nav;
            im_caret_nav_init(&nav, (im_caret_pos){ 0, IM_CARET_LEADING });
            for (;;) {
                const uint32_t at = nav.active.byte_offset;
                MUST(went[f] < 256u && im_caret_move(p, &nav, IM_CARET_MOVE_LEFT, false, 0), "no way to the left");
                if (nav.active.byte_offset == at) break;
                path[went[f]++] = at;
            }
            for (uint32_t back = went[f]; cases[n].one_way && back-- > 0u;) {
                MUST(im_caret_move(p, &nav, IM_CARET_MOVE_RIGHT, false, 0) && nav.active.byte_offset == path[back], "case %u: another way back at byte %u", (unsigned)n, (unsigned)path[back]);
            }
        }
        MUST(went[0] == went[1], "case %u: %u steps, %u without strokes", (unsigned)n, (unsigned)went[0], (unsigned)went[1]);
        im_paragraph_destroy(&filled);
        im_paragraph_destroy(&loose);
    }
    MUST(strokes > 8u, "only %u strokes", (unsigned)strokes);
}

/* Bytes that are no UTF-8 beside letters, marks and joiners: each glyph says the bytes of whole letters, and each letter has a glyph. */
static void test_broken_bytes(const im_font *font) {
    static const char *const pieces[] = { "\xD8\xA8", "\xD8", "\xA8", "\xE2\x80\x8D", "\xE2\x80\x8C", "\xE2\x80", "\xD9\x8E", "\xD9\x91", " ", "a", "\xD9\x84\xD8\xA7", "\xF0\x9E\xA4", "\xFF", "\xD8\xB3", "1", "\x80\x80" };
    uint32_t chance = 7;
    for (int turn = 0; turn < 3000; ++turn) {
        char text[128] = "";
        bool begins[129] = { false }, seen[129] = { false };
        size_t n = 0;
        for (int i = 0; i < 24; ++i) {
            chance = chance * 1664525u + 1013904223u;
            const char *piece = pieces[(uint64_t)chance * (sizeof(pieces) / sizeof(pieces[0])) >> 32];
            memcpy(text + n, piece, strlen(piece));
            n += strlen(piece);
        }
        for (size_t at = 0; at < n;) {
            uint32_t cp;
            const size_t from = at;
            begins[at] = true;
            at += im_utf8_decode(text + at, n - at, &cp);
            for (size_t k = from; k < at; ++k) seen[k] = cp == 0x2028u || cp == 0x2029u; /* the end of a line, which two pieces can make: it has no glyph */
        }
        begins[n] = true;
        char *exact = (char *)malloc(n); /* so that a read past the end is seen */
        memcpy(exact, text, n);
        im_paragraph p;
        build(&p, font, exact, n, 40 + turn % 60, true);
        for (uint32_t i = 0; i < p.glyph_count; ++i) {
            const im_para_glyph *g = &p.glyphs[i];
            MUST((size_t)g->byte_offset + g->byte_len <= n && begins[g->byte_offset] && begins[g->byte_offset + g->byte_len], "turn %d: a glyph of bytes %u to %u", turn, (unsigned)g->byte_offset, (unsigned)(g->byte_offset + g->byte_len));
            MUST(g->advance >= 0 && g->advance < 200 * IM_ONE, "turn %d: a glyph %d wide", turn, (int)(g->advance >> 16));
            for (uint32_t k = 0; k < g->byte_len; ++k) seen[g->byte_offset + k] = true;
        }
        for (size_t at = 0; at < n; ++at) MUST(seen[at] || text[at] == ' ', "turn %d: byte %u has no glyph", turn, (unsigned)at);
        im_paragraph_destroy(&p);
        free(exact);
    }
}

/* The seconds that a text of times pieces takes, the best of so many turns. */
static double seconds_of(const im_font *font, const char *what, const char *head, const char *piece, const char *tail, uint32_t times, int turns) {
    const size_t one = strlen(piece);
    char *text = (char *)malloc(one * times + 9u);
    size_t size = strlen(head);
    double best = 1e9;
    memcpy(text, head, size);
    for (uint32_t i = 0; i < times; ++i, size += one) memcpy(text + size, piece, one);
    memcpy(text + size, tail, strlen(tail));
    size += strlen(tail);
    for (int turn = 0; turn < turns; ++turn) {
        im_paragraph p;
        const clock_t begin = clock();
        build(&p, font, text, size, 200, true);
        const double took = (double)(clock() - begin) / CLOCKS_PER_SEC;
        if (took < best) best = took;
        if (turn == 0) printf("%s: %.2f s, %u lines, %u glyphs\n", what, took, (unsigned)p.line_count, (unsigned)p.glyph_count);
        im_paragraph_destroy(&p);
    }
    fflush(stdout);
    free(text);
    return best;
}

/* Long texts of one kind: one of eight times the length takes eight times as long. Work that grew with the square of the length would take 64 times. */
static void test_long(const im_font *font) {
    static const struct { const char *what, *head, *piece, *tail; uint32_t times; } cases[] = {
        { "marks", "\xD8\xA8", "\xD9\x8E\xD9\x91", "\xD8\xA8", 50000 },
        { "joiners", "\xD8\xA8", "\xE2\x80\x8D", "\xD8\xA8", 100000 },
        { "breaks that show nothing", "\xD8\xA8", "\xE2\x80\x8B", "\xD8\xA8", 100000 },
        { "one word", "", "\xD8\xA8", "", 100000 },
        { "one word with vowels", "", "\xD8\xA8\xD9\x8E", "", 50000 },
        { "broken bytes", "\xD8\xA8", "\x80", "\xD8\xA8", 100000 },
        { "words of two ways", "", "\xD8\xA8\xD8\xA8 ab 1 ", "", 15000 },
        { "words of two letters", "", "\xD8\xA8\xD8\xA8 ", "", 20000 },
        { "Latin words", "", "wide ", "", 20000 },
        { "Latin words with marks", "", "e\xCC\x81" "e\xCC\x81 ", "", 15000 },
        { "Balinese signs on the left", "\xE1\xAC\x93", "\xE1\xAC\xBE", "", 50000 },
        { "Devanagari signs left and below", "\xE0\xA4\x95", "\xE0\xA4\xBF\xE0\xA5\x81", "", 25000 },
        { "Devanagari letters that a virama binds", "\xE0\xA4\x95", "\xE0\xA5\x8D\xE0\xA4\x95\xE0\xA4\xBF", "", 15000 },
        { "Khmer signs on the left", "\xE1\x9E\x80", "\xE1\x9F\x81", "", 50000 },
        { "Burmese letters with all they carry", "", "\xE1\x80\x84\xE1\x80\xBA\xE1\x80\xB9\xE1\x80\x80\xE1\x80\xBC\xE1\x80\xB1", "", 10000 },
        { "Thai tone marks before an AM", "\xE0\xB8\x81", "\xE0\xB9\x89", "\xE0\xB8\xB3", 50000 },
        { "Thai letters", "", "\xE0\xB8\x81\xE0\xB8\xB3", "", 50000 },
    };
    for (size_t n = 0; n < sizeof(cases) / sizeof(cases[0]); ++n) {
        const double part = seconds_of(font, cases[n].what, cases[n].head, cases[n].piece, cases[n].tail, cases[n].times / 8u, 3);
        double whole = seconds_of(font, cases[n].what, cases[n].head, cases[n].piece, cases[n].tail, cases[n].times, 1);
        if (whole >= 24. * part + .1) whole = seconds_of(font, cases[n].what, cases[n].head, cases[n].piece, cases[n].tail, cases[n].times, 2); /* another program took the time */
        MUST(whole < 24. * part + .1, "%s: %.3f s for an eighth and %.3f s for the whole", cases[n].what, part, whole);
    }
}

int main(int argc, char **argv) {
    if (argc == 1) {
        test_forms();
        test_mark_order();
        test_stretch();
        test_forms_beside();
        printf("TEST_JOINING_ALL_OK\n");
        return 0;
    }
    if (argc == 3) { /* --text or --long, and a font */
        size_t bytes_size = 0;
        uint8_t *data = read_file(argv[2], &bytes_size);
        im_font face;
        if (!data || !im_font_init(&face, data, bytes_size)) return 3;
        if (!strcmp(argv[1], "--long")) test_long(&face);
        else {
            test_marks_in_a_paragraph(&face);
            test_pointer(&face);
            test_broken_bytes(&face);
        }
        free(data);
        printf("TEST_JOINING_ALL_OK\n");
        return 0;
    }
    if (argc < 4) return 2;
    size_t size = 0, text_size = 0;
    uint8_t *bytes = read_file(argv[1], &size), *text = read_file(argv[2], &text_size), *more = NULL;
    im_font font, other;
    if (!bytes || !text || !im_font_init(&font, bytes, size)) return 3;
    const bool lacks = argc > 4 && argv[4][0] == '+';
    if (argc > 4 && strcmp(argv[4], "-") != 0 && (!(more = read_file(argv[4] + lacks, &size)) || !im_font_init(&other, more, size))) return 3;
    im_allocator al = { a_alloc, a_realloc, a_free, NULL };
    im_font_fallback chain;
    im_font_fallback_init(&chain, al);
    if (lacks && !im_font_fallback_add(&chain, 0, "other", &other)) return 3;
    im_fixed em = (im_fixed)(atoi(argv[3]) << 16);
    im_para_style style;
    memset(&style, 0, sizeof(style));
    style.base_dir = strchr(argv[3], 'L') ? IM_BIDI_BASE_LTR : IM_BIDI_BASE_RTL; /* "20L": lines that begin at the left */
    bool justified = argc > 5; /* the width of justified lines: then each glyph is its line, letter, advance and stroke, in 1/64 px */
    if (justified) {
        style.align = IM_PARA_ALIGN_JUSTIFY;
        style.max_width = (im_fixed)(atoi(argv[5]) << 16);
        style.wrap = IM_PARA_WRAP;
    }
    for (char *line = (char *)text; *line;) {
        size_t n = strcspn(line, "\r\n");
        im_para_run runs[64];
        uint32_t count = 0;
        memset(runs, 0, sizeof(runs));
        for (size_t at = 0; at < n;) {
            size_t end = at + 1u;
            while (end < n && ((uint8_t)line[end] & 0xC0u) == 0x80u) ++end;
            if (!more || lacks) end = n;
            assert(count < 64u);
            runs[count].byte_start = (uint32_t)at;
            runs[count].byte_end = (uint32_t)end;
            runs[count].font = more && count % 2u ? &other : &font;
            runs[count].fallback = lacks ? &chain : NULL;
            runs[count].font_size = em;
            runs[count].color = 0xFF000000u;
            runs[count].kerning = true;
            ++count;
            at = end;
        }
        im_paragraph p;
        if (count && !im_paragraph_build(&p, al, line, n, runs, count, &style)) return 4;
        if (count) { /* whatever the tables of the font say, no letter is gone: each byte stands in a glyph */
            bool *seen = (bool *)calloc(n + 1u, sizeof(bool));
            for (uint32_t i = 0; i < p.glyph_count; ++i)
                for (uint32_t k = 0; k < p.glyphs[i].byte_len; ++k) seen[p.glyphs[i].byte_offset + k] = true;
            for (size_t at = 0; at < n; ++at) {
                const bool soft = (at < n && !memcmp(line + at, "\xC2\xAD", at + 1u < n ? 2u : 1u)) || (at > 0 && !memcmp(line + at - 1u, "\xC2\xAD", 2u));
                MUST(seen[at] || line[at] == ' ' || soft, "byte %u has no glyph", (unsigned)at);
            }
            free(seen);
        }
        for (uint32_t l = 0; count && justified && l < p.line_count; ++l) {
            for (uint32_t i = 0; i < p.lines[l].glyph_count; ++i) {
                const im_para_glyph *g = &p.glyphs[p.lines[l].glyph_start + i];
                printf("%s%u,%u,%d,%d", i || l ? ";" : "", (unsigned)l, (unsigned)g->byte_offset, (int)((g->advance + 512) >> 10), (int)((g->stretch + 512) >> 10));
            }
        }
        for (uint32_t i = 0; count && !justified && i < p.glyph_count; ++i) {
            const im_para_glyph *g = &p.glyphs[i];
            printf("%s%u,%d,%d,%u,%u,%d", i ? ";" : "", g->font ? (unsigned)g->glyph_id : 65535u, (int)((g->x + g->x_offset + 32768) >> 16),
                   (int)((g->y_offset + 32768) >> 16), (unsigned)g->byte_offset, (unsigned)(g->font == &other), (int)((g->advance + 32768) >> 16));
        }
        if (count && argc > 6) { /* the first text as a picture in grey */
            const uint32_t width = (uint32_t)atoi(argv[5]), height = (uint32_t)(p.height >> 16) + 2u;
            uint32_t *px = (uint32_t *)malloc((size_t)width * height * 4u);
            for (uint32_t i = 0; i < width * height; ++i) px[i] = 0xFFFFFFFFu;
            im_surface surface = { .pixels = px, .width = (int32_t)width, .height = (int32_t)height, .stride = (int32_t)width, .scale = IM_ONE };
            if (!im_paragraph_draw(&surface, al, &p, 0, 0)) return 5;
            FILE *f = fopen(argv[6], "wb");
            if (!f) return 6;
            fprintf(f, "P5 #");
            for (uint32_t l = 0; l < p.line_count; ++l) fprintf(f, " %d", (int)(p.lines[l].y >> 16)); /* where each line begins */
            fprintf(f, "\n%u %u 255\n", (unsigned)width, (unsigned)height);
            for (uint32_t i = 0; i < width * height; ++i) fputc((int)((px[i] >> 8) & 255u), f);
            fclose(f);
            free(px);
            argc = 6;
        }
        if (count) { putchar('\n'); im_paragraph_destroy(&p); }
        line += n;
        while (*line == '\r' || *line == '\n') ++line;
    }
    im_font_fallback_destroy(&chain);
    free(bytes); free(text); free(more);
    return 0;
}
