/* The example of the navigation view in docs/guide/drawing.md, and what its user does with it. */
#include <stdio.h>
#include <stdlib.h>
#include "controls/navigation_view.h"

/* The places of the program. The numbers are its own. */
enum { HOME = 1, MAIL, UNREAD, HELP };

/* What the program knows of where the user is. */
typedef struct tour {
    uint32_t place;
    uint32_t back[8];
    int behind;
    bool returning;
    uint32_t now;
} tour;

static void show_way_back(im_navigation_view *view, const tour *at) {
    im_navigation_view_set_buttons(view, true, at->behind > 0, true, true, at->now);
}

/* The view tells what the user did. IM_NAV_SETTINGS is the entry for the settings, which it has by itself. */
static void moved(im_navigation_view *view, im_nav_event *event, IM_CONTEXT void *context) {
    tour *at = context;
    if (event->kind == IM_NAV_CHOSEN && event->id) {
        if (at->place && !at->returning && at->behind < 8) at->back[at->behind++] = at->place;
        at->place = event->id; /* and show its page */
        show_way_back(view, at);
    }
    if (event->kind == IM_NAV_BACK_ASKED && at->behind) {
        at->returning = true;
        (void)im_navigation_view_choose(view, at->back[--at->behind], at->now);
        at->returning = false;
        show_way_back(view, at);
    }
}

/* The view stays at its address until im_navigation_view_destroy. */
static bool begin_tour(im_navigation_view *view, tour *at, const im_palette *colors, const im_nav_fonts *fonts, im_allocator memory) {
    static const im_nav_entry entries[] = {
        {.id = HOME, .text = "Home", .icon = IM_ICON_HOME},
        {.id = MAIL, .text = "Mail", .icon = IM_ICON_MAIL},
        {.id = UNREAD, .depth = 1, .text = "Unread"},
        {.id = HELP, .footer = true, .text = "Help", .icon = IM_ICON_HELP},
    };
    if (!im_navigation_view_init(view, colors, fonts, memory)) return false;
    view->on_event = moved;
    view->ctx = at;
    show_way_back(view, at);
    if (!im_navigation_view_set_entries(view, entries, sizeof entries / sizeof entries[0], at->now) || !im_navigation_view_choose(view, HOME, at->now)) {
        im_navigation_view_destroy(view);
        return false;
    }
    im_navigation_view_layout(view, (im_rect){0, 0, 1100 * IM_ONE, 700 * IM_ONE}, IM_ONE, at->now);
    return true;
}

#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); return 1; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    static im_font font;
    static im_navigation_view view;
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    CHECK(file && im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file)));
    fclose(file);
    const im_palette colors = {.theme = IM_LIGHT};
    const im_nav_fonts fonts = {.body = &font, .semibold = &font};
    tour at = {0};
    CHECK(begin_tour(&view, &at, &colors, &fonts, (im_allocator){.alloc = take, .realloc = grow, .free = give}));
    CHECK(at.place == HOME && !at.behind && view.display == IM_NAV_EXPANDED);
    CHECK(!im_navigation_view_activate(&view, IM_NAV_PART_BACK, 0, 0));
    CHECK(im_navigation_view_activate(&view, IM_NAV_PART_ITEM, MAIL, 0) && at.place == MAIL && view.items[1].expanded);
    CHECK(im_navigation_view_activate(&view, IM_NAV_PART_ITEM, UNREAD, 0) && at.place == UNREAD);
    CHECK(im_navigation_view_activate(&view, IM_NAV_PART_ITEM, IM_NAV_SETTINGS, 0) && at.place == IM_NAV_SETTINGS && at.behind == 3);
    CHECK(im_navigation_view_activate(&view, IM_NAV_PART_BACK, 0, 0) && at.place == UNREAD && at.behind == 2 && im_navigation_view_chosen(&view) == UNREAD);
    CHECK(im_navigation_view_activate(&view, IM_NAV_PART_BACK, 0, 0) && im_navigation_view_activate(&view, IM_NAV_PART_BACK, 0, 0));
    CHECK(at.place == HOME && !at.behind && !im_navigation_view_activate(&view, IM_NAV_PART_BACK, 0, 0));
    im_navigation_view_destroy(&view);
    return 0;
}
