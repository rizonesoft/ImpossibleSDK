/* The page of the calendar in the gallery, worked with the mouse, the keys and through its peers: after each step its words, the header, the
   day in focus, the zoom and the picture. Ends with the number of checks that failed. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "samples/gallery/calendar_view.h"
#include "layer.h"

static int bad, room = -1;
#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); bad++; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; if (!room) return NULL; if (room > 0) room--; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; if (!room) return NULL; if (room > 0) room--; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

enum { W = GALLERY_CALENDAR_WIDTH, H = GALLERY_CALENDAR_HEIGHT, MAY = 16921, PAGE_UP = 0x21, PAGE_DOWN = 0x22 }; /* the day before 1 May 2016 */
static gallery_calendar page;
static uint32_t before[W * H], now_shown[W * H];
static uint32_t now = 1000u;
static im_palette palette;

static void draw(void) {
    im_surface surface = {.pixels = now_shown, .width = W, .height = H, .stride = W, .scale = IM_ONE, .palette = palette};
    memcpy(before, now_shown, sizeof before);
    for (int i = 0; im_calendar_view_step(&page.view, now) && i < 1000; i++) now += 10u; /* the end of each movement */
    for (int i = 0; i < W * H; i++) now_shown[i] = 0xFFF3F3F3u;
    (void)gallery_calendar_draw(&page, &surface, now);
}
/* How many pixels of a place are other ones than in the picture before. */
static int changed(im_rect at) {
    int count = 0;
    for (int y = at.top >> 16; y < at.bottom >> 16; y++) for (int x = at.left >> 16; x < at.right >> 16; x++) count += before[y * W + x] != now_shown[y * W + x];
    return count;
}
static int day_changed(int day) { return changed(im_calendar_view_day_rect(&page.view, MAY + day)); }

static void send(im_input_event_kind kind, uint32_t key, uint32_t mods, im_rect at) {
    now += 20u;
    (void)im_calendar_view_on_event(&page.view, &(im_input_event){.kind = kind, .key = key, .mods = mods, .dev_x = at.left / 2 + at.right / 2, .dev_y = at.top / 2 + at.bottom / 2,
                                                                  .wheel_dy = kind == IM_INPUT_POINTER_WHEEL ? -120 : 0, .timestamp_ms = now}, IM_ONE);
}
static void click(im_rect at) {
    now += 1000u; /* no double click */
    send(IM_INPUT_POINTER_MOVE, 0u, 0u, at);
    send(IM_INPUT_POINTER_DOWN, 0u, 0u, at);
    send(IM_INPUT_POINTER_UP, 0u, 0u, at);
    draw();
}
static void click_day(int day) { click(im_calendar_view_day_rect(&page.view, MAY + day)); }
static void key(uint32_t which, uint32_t mods) {
    send(IM_INPUT_KEY_DOWN, which, mods, (im_rect){0});
    send(IM_INPUT_KEY_UP, which, mods, (im_rect){0});
    draw();
}

static bool stands(const char *says, const char *header, im_calendar_zoom zoom, int focus) {
    char text[128], told[256];
    int32_t day = 0;
    size_t length = 0;
    (void)im_calendar_view_header(&page.view, text, sizeof text);
    const bool has = im_calendar_view_focused_day(&page.view, &day);
    const bool peer = im_peer_compute_name(&page.peers, page.line, told, sizeof told, &length) == IM_PEER_OK && !strcmp(told, says);
    const bool ok = !strcmp(page.says, says) && !strcmp(text, header) && page.view.zoom == zoom && has == (focus != 0) && (!has || day == MAY + focus) && peer;
    if (!ok) printf("says \"%s\", header \"%s\", zoom %d, focus %d\n", page.says, text, (int)page.view.zoom, has ? (int)(day - MAY) : 0);
    return ok;
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    static im_font font;
    static im_calendar_names names;
    const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};
    im_appearance look;
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    im_appearance_defaults(&look);
    look.palette.theme = IM_LIGHT;
    palette = look.palette;
    if (!file || !im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file))) return 100;
    fclose(file);
    im_calendar_names_default(&names, IM_CALENDAR_GREGORIAN);
    const im_calendar_fonts fonts = {.body = &font, .semibold = &font, .alloc = heap};

    /* No memory at any moment of its opening: it says so and can be closed. */
    int n = 0;
    for (;; n += n < 64 ? 1 : n / 8) { /* each of the first, then ever fewer: a page asks thousands of times */
        room = n;
        const bool open = gallery_calendar_open(&page, &fonts, &look, &names, MAY + 16);
        room = -1;
        gallery_calendar_close(&page);
        if (open) break;
        if (n > 20000) return 101;
    }
    printf("%d allocations\n", n);
    CHECK(gallery_calendar_open(&page, &fonts, &look, &names, MAY + 16));
    draw();
    draw();
    CHECK(stands("Choose the first day", "May 2016", IM_CALENDAR_ZOOM_MONTH, 0) && changed((im_rect){0, 0, W * IM_ONE, H * IM_ONE}) == 0);

    /* A range by the mouse: one end, the days up to the pointer, and the other end. */
    click_day(4);
    CHECK(stands("From May 4, 2016 to?", "May 2016", IM_CALENDAR_ZOOM_MONTH, 4) && day_changed(4) > 20);
    send(IM_INPUT_POINTER_MOVE, 0u, 0u, im_calendar_view_day_rect(&page.view, MAY + 6));
    draw();
    CHECK(day_changed(5) > 200 && day_changed(7) == 0 && stands("From May 4, 2016 to?", "May 2016", IM_CALENDAR_ZOOM_MONTH, 4));
    click_day(6);
    CHECK(stands("May 4, 2016 to May 6, 2016: 3 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, 6));

    /* By the keys: Shift moves the second end, a plain Right only the focus. */
    key(IM_VK_RIGHT, IM_INPUT_MOD_SHIFT);
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, 7) && day_changed(7) > 200);
    key(IM_VK_RIGHT, 0u);
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, 8));

    /* 25 and 26 May can not be chosen, and no range goes over them. Escape brings the choice back. */
    click_day(20);
    CHECK(stands("From May 20, 2016 to?", "May 2016", IM_CALENDAR_ZOOM_MONTH, 20) && day_changed(5) > 200);
    click_day(28);
    CHECK(stands("May 25, 2016 can not be chosen", "May 2016", IM_CALENDAR_ZOOM_MONTH, page.view.shown - MAY));
    key(IM_VK_ESCAPE, 0u);
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, page.view.shown - MAY) && day_changed(5) > 200);

    /* Another page, by the arrow, by the wheel and by a key. */
    const im_rect header = im_calendar_view_part_rect(&page.view, IM_CALENDAR_PART_HEADER);
    click(im_calendar_view_part_rect(&page.view, IM_CALENDAR_PART_NEXT));
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "June 2016", IM_CALENDAR_ZOOM_MONTH, 0) && changed(header) > 20);
    click(im_calendar_view_part_rect(&page.view, IM_CALENDAR_PART_PREVIOUS));
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, 0) && changed(header) > 20);
    send(IM_INPUT_POINTER_MOVE, 0u, 0u, im_calendar_view_day_rect(&page.view, MAY + 11));
    for (int i = 0; i < 6; i++) send(IM_INPUT_POINTER_WHEEL, 0u, 0u, im_calendar_view_day_rect(&page.view, MAY + 11));
    draw();
    CHECK(im_calendar_view_page(&page.view).first > MAY + 31 && changed(header) > 20);
    im_calendar_view_show(&page.view, MAY + 4, now);
    draw();
    click_day(5); /* which begins a range that Escape ends */
    key(IM_VK_ESCAPE, 0u);
    key(PAGE_DOWN, 0u);
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "June 2016", IM_CALENDAR_ZOOM_MONTH, 31 + 5));
    key(PAGE_UP, 0u);
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, 5));

    /* Out to the years and in again, each time where the chosen month is. */
    const char *days = "May 4, 2016 to May 7, 2016: 4 days";
    key(IM_VK_UP, IM_INPUT_MOD_CTRL);
    CHECK(stands(days, "2016", IM_CALENDAR_ZOOM_YEAR, 5) && changed(header) > 20);
    click(header);
    CHECK(stands(days, "2010 - 2019", IM_CALENDAR_ZOOM_DECADE, 0) && !im_calendar_view_part_enabled(&page.view, IM_CALENDAR_PART_HEADER));
    for (int i = 0; i < 3 && page.view.focus != IM_CALENDAR_PART_ITEM; i++) key(IM_VK_TAB, 0u); /* the header is off now: over the arrows to the years */
    key(IM_VK_DOWN, IM_INPUT_MOD_CTRL);
    key(IM_VK_DOWN, IM_INPUT_MOD_CTRL);
    CHECK(stands("May 4, 2016 to May 7, 2016: 4 days", "May 2016", IM_CALENDAR_ZOOM_MONTH, 5));

    /* The next day at midnight: another day is marked. */
    im_calendar_view_set_today(&page.view, MAY + 17, true);
    draw();
    CHECK(day_changed(16) > 200 && day_changed(17) > 200 && day_changed(18) == 0);

    /* The user's settings: larger text takes more room, and the words stay below the view. */
    look.text_scale_percent = 200;
    look.reduced_animation = true;
    gallery_calendar_look(&page, &look, now);
    gallery_calendar_place(&page, 800 * IM_ONE, IM_ONE, now);
    im_peer_info line, view;
    CHECK(im_peer_get_info(&page.peers, page.line, &line) == IM_PEER_OK && im_peer_get_info(&page.peers, page.view.peer_id, &view) == IM_PEER_OK);
    CHECK(line.live_setting == IM_LIVE_POLITE && line.bounds.top >= view.bounds.bottom && view.bounds.bottom - view.bounds.top > 400 * IM_ONE);
    gallery_calendar_close(&page);

    /* One of each look, and no other. */
    static uint32_t still[316 * 368], other[316 * 368];
    static const char *const looks[] = {"Normal", "Disabled", "ViewChanged", "ViewChanging", "Month", "Year", "Decade", "PointerOver", "Focus", "HeaderPointerOver", "Today", "Nothing"};
    for (int i = 0; i < 12; i++) {
        im_surface surface = {.pixels = other, .width = 316, .height = 368, .stride = 316, .scale = IM_ONE, .palette = palette};
        memset(other, 0, sizeof other);
        im_layer_ctx layers;
        CHECK(im_layer_init(&layers, &surface, heap, 0u));
        surface.layers = &layers;
        const bool drawn = gallery_page_calendar_view(&surface, (im_rect){8 * IM_ONE, 8 * IM_ONE, 308 * IM_ONE, 360 * IM_ONE}, &fonts, &names, looks[i], MAY + 16, false, NULL, NULL);
        im_layer_destroy(&layers);
        CHECK(drawn == (i < 11));
        if (!i) memcpy(still, other, sizeof still);
        else CHECK((memcmp(still, other, sizeof still) != 0) == (i != 3)); /* the header that changes ends as it was */
    }
    if (bad) printf("%d checks failed\n", bad);
    return bad > 99 ? 99 : bad;
}
