/* The example of the text box in docs/guide/drawing.md, and what its user does with it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "controls/text_box.h"
#include "focus.h"
#include "host.h"

/* What the program knows of the name that is being typed. */
typedef struct person {
    char name[81]; /* 20 UTF-16 units take 60 bytes at most */
    int changes;
} person;

/* The user's text is another one. The box holds it as UTF-8, ended by a NUL. */
static void name_changed(im_text_box *box, IM_CONTEXT void *context) {
    person *who = context;
    uint32_t n = 0;
    for (; n < box->edit.len && n + 1u < sizeof who->name; n++) who->name[n] = box->edit.text[n];
    who->name[n] = '\0';
    who->changes++;
}

/* The whole text as an edit would leave it. False refuses the edit, and nothing changes. */
static bool no_digits(IM_CONTEXT void *context, const char *utf8, size_t length) {
    (void)context;
    for (size_t i = 0; i < length; i++)
        if (utf8[i] >= '0' && utf8[i] <= '9') return false;
    return true;
}

/* The box stays at its address until im_text_box_destroy. */
static bool ask_for_a_name(im_text_box *box, const im_host *host, const im_palette *colors, const im_font *font, person *who) {
    if (!im_text_box_init(box, im_host_allocator(host), host, colors)) return false;
    im_text_box_set_font(box, font, 14 * IM_ONE);
    im_text_box_set_labels(box, "Name", "First and last name", "As it is on your card");
    box->edit.max_length = 20;      /* typing and pasting stop here */
    box->edit.allow = no_digits;
    box->on_text = name_changed;
    box->ctx = who;
    im_text_box_layout(box, (im_rect){0, 0, 280 * IM_ONE, im_text_box_height(box, 280 * IM_ONE, IM_ONE)}, IM_ONE, 0);
    return true;
}

#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); return 1; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

static void type(im_text_box *box, const char *text) {
    bool paint;
    for (; *text; text++)
        im_text_box_on_event(box, &(im_input_event){.kind = IM_INPUT_TEXT, .codepoint = (uint8_t)*text}, box->bounds, IM_ONE, NULL, 1000, &paint);
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    static im_font font;
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    CHECK(file && im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file)));
    fclose(file);
    im_host host = {.version = IM_HOST_VERSION, .size = sizeof host, .alloc = take, .realloc = grow, .free = give};
    const im_palette colors = {.theme = IM_LIGHT};
    person who = {0};
    im_text_box box;
    CHECK(ask_for_a_name(&box, &host, &colors, &font, &who) && box.bounds.bottom > 32 * IM_ONE);
    im_text_box_set_focus(&box, true, 0);
    type(&box, "Ada");
    CHECK(!strcmp(who.name, "Ada") && who.changes == 3);
    type(&box, "7");
    CHECK(!strcmp(who.name, "Ada") && who.changes == 3 && box.edit.len == 3);
    type(&box, " King of Lovelace, Countess");
    CHECK(!strcmp(who.name, "Ada King of Lovelace") && who.changes == 20 && box.edit.len == 20);
    CHECK(im_text_box_set_text(&box, "Grace", 5, 0) && !strcmp(who.name, "Grace"));
    im_text_box_destroy(&box);
    return 0;
}
