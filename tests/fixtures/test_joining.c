/* The letters of joined scripts (D01 T02 section 12): their forms, the order of their marks and what a paragraph makes of them.
   Without arguments it checks the rules. With a font, a file of words and a size it says the glyphs of each word and where they stand;
   a fourth argument names a second font: the letters of the odd places are written in it, each in a run of its own ("-" for none).
   A fifth is the width of lines that are filled, and a sixth the file for a picture of the first text. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "font.h"
#include "paragraph.h"
#include "shape_joining.h"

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
    /* A run longer than any word has is left as it is: the time stays in step with the length. */
    uint32_t many[400], order[400];
    for (size_t i = 0; i < 400; ++i) many[i] = i % 2 ? 0x0651 : 0x064E;
    im_joining_mark_order(many, 400, order);
    for (size_t i = 0; i < 400; ++i) assert(order[i] == i);
    im_joining_mark_order(many, 30, order);
    assert(order[0] == 1 && order[14] == 29 && order[15] == 0);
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

int main(int argc, char **argv) {
    if (argc == 1) {
        test_forms();
        test_mark_order();
        test_stretch();
        test_forms_beside();
        printf("TEST_JOINING_ALL_OK\n");
        return 0;
    }
    if (argc < 4) return 2;
    size_t size = 0, text_size = 0;
    uint8_t *bytes = read_file(argv[1], &size), *text = read_file(argv[2], &text_size), *more = NULL;
    im_font font, other;
    if (!bytes || !text || !im_font_init(&font, bytes, size)) return 3;
    if (argc > 4 && strcmp(argv[4], "-") != 0 && (!(more = read_file(argv[4], &size)) || !im_font_init(&other, more, size))) return 3;
    im_allocator al = { a_alloc, a_realloc, a_free, NULL };
    im_fixed em = (im_fixed)(atoi(argv[3]) << 16);
    im_para_style style;
    memset(&style, 0, sizeof(style));
    style.base_dir = IM_BIDI_BASE_RTL;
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
            if (!more) end = n;
            assert(count < 64u);
            runs[count].byte_start = (uint32_t)at;
            runs[count].byte_end = (uint32_t)end;
            runs[count].font = more && count % 2u ? &other : &font;
            runs[count].font_size = em;
            runs[count].color = 0xFF000000u;
            runs[count].kerning = true;
            ++count;
            at = end;
        }
        im_paragraph p;
        if (count && !im_paragraph_build(&p, al, line, n, runs, count, &style)) return 4;
        for (uint32_t l = 0; count && justified && l < p.line_count; ++l) {
            for (uint32_t i = 0; i < p.lines[l].glyph_count; ++i) {
                const im_para_glyph *g = &p.glyphs[p.lines[l].glyph_start + i];
                printf("%s%u,%u,%d,%d", i || l ? ";" : "", (unsigned)l, (unsigned)g->byte_offset, (int)((g->advance + 512) >> 10), (int)((g->stretch + 512) >> 10));
            }
        }
        for (uint32_t i = 0; count && !justified && i < p.glyph_count; ++i) {
            const im_para_glyph *g = &p.glyphs[i];
            printf("%s%u,%d,%d,%u,%u", i ? ";" : "", g->font ? (unsigned)g->glyph_id : 65535u, (int)((g->x + g->x_offset + 32768) >> 16),
                   (int)((g->y_offset + 32768) >> 16), (unsigned)g->byte_offset, (unsigned)(g->font == &other));
        }
        if (count && argc > 6) { /* the first text as a picture in grey, 40 px for each line */
            const uint32_t width = (uint32_t)atoi(argv[5]), height = 40u * p.line_count;
            uint32_t *px = (uint32_t *)malloc((size_t)width * height * 4u);
            for (uint32_t i = 0; i < width * height; ++i) px[i] = 0xFFFFFFFFu;
            im_surface surface = { .pixels = px, .width = (int32_t)width, .height = (int32_t)height, .stride = (int32_t)width, .scale = IM_ONE };
            if (!im_paragraph_draw(&surface, al, &p, 0, 0)) return 5;
            FILE *f = fopen(argv[6], "wb");
            if (!f) return 6;
            fprintf(f, "P5 %u %u 255\n", (unsigned)width, (unsigned)height);
            for (uint32_t i = 0; i < width * height; ++i) fputc((int)((px[i] >> 8) & 255u), f);
            fclose(f);
            free(px);
            argc = 6;
        }
        if (count) { putchar('\n'); im_paragraph_destroy(&p); }
        line += n;
        while (*line == '\r' || *line == '\n') ++line;
    }
    free(bytes); free(text); free(more);
    return 0;
}
