/* The page of text boxes in the gallery, worked by keys, mouse and wheel: after each step the boxes hold what is expected and the picture shows
   it. With a number a step is left out, or not drawn, and the program has to say so. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "host.h"
#include "samples/gallery/text_box.h"

static int bad, room = -1, fault;
#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); bad++; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; if (!room) return NULL; if (room > 0) room--; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; if (!room) return NULL; if (room > 0) room--; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

static char clip[256];
static size_t clip_len;
static im_host_result clip_get(void *ctx, char *buf, size_t cap, size_t *len) {
    (void)ctx;
    *len = clip_len;
    if (buf && cap > clip_len) memcpy(buf, clip, clip_len), buf[clip_len] = 0;
    return IM_HOST_OK;
}
static im_host_result clip_set(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    if (len > sizeof clip) return IM_HOST_FAILED;
    memcpy(clip, utf8, clip_len = len);
    return IM_HOST_OK;
}

static gallery_texts page;
static uint32_t now = 1000;
static const im_text_box *box(int which) { return &page.boxes[which]; }
static bool holds(int which, const char *text) {
    const bool same = box(which)->edit.len == strlen(text) && !memcmp(box(which)->edit.text, text, strlen(text));
    if (!same) printf("it holds \"%s\"\n", box(which)->edit.text);
    return same;
}
static bool chose(int which, uint32_t anchor, uint32_t active) { return box(which)->edit.anchor == anchor && box(which)->edit.active == active; }

static void send(im_input_event_kind kind, uint32_t key, uint32_t mods, int x, int y) {
    (void)gallery_texts_input(&page, &(im_input_event){.kind = kind, .key = (int32_t)key, .codepoint = key, .mods = mods, .dev_x = x * IM_ONE, .dev_y = y * IM_ONE,
                                                       .wheel_dy = kind == IM_INPUT_POINTER_WHEEL ? -120 : 0, .timestamp_ms = now += 16});
}
static void type(const char *text) { for (; *text; text++) send(IM_INPUT_TEXT, (uint8_t)*text, 0, 0, 0); }
static void press(uint32_t key, uint32_t mods) {
    send(IM_INPUT_KEY_DOWN, key, mods, 0, 0);
    send(IM_INPUT_KEY_UP, key, mods, 0, 0);
}
static void right_click(int x, int y) {
    send(IM_INPUT_POINTER_MOVE, 0, 0, x, y);
    send(IM_INPUT_SECONDARY_DOWN, 0, 0, x, y);
    send(IM_INPUT_SECONDARY_UP, 0, 0, x, y);
}

/* Whether the picture inside of a box, or of the page where which is negative, is another one than at the last look. */
static uint32_t pictures[2][GALLERY_TEXTS_WIDTH * GALLERY_TEXTS_HEIGHT];
static bool shows_another(int which) {
    static bool drawn_once;
    im_surface surface = {.pixels = pictures[1], .width = GALLERY_TEXTS_WIDTH, .height = GALLERY_TEXTS_HEIGHT, .stride = GALLERY_TEXTS_WIDTH, .scale = IM_ONE, .palette = page.look.palette};
    for (int i = 0; i < 100; i++) (void)gallery_texts_tick(&page, now += 16);
    if (fault != 6 || !drawn_once) {
        for (size_t i = 0; i < sizeof pictures[1] / 4; i++) pictures[1][i] = 0xfff3f3f3u;
        gallery_texts_draw(&page, &surface, now = (now / 2000 + 1) * 2000);
        drawn_once = true;
    }
    im_rect at = {0, 0, GALLERY_TEXTS_WIDTH * IM_ONE, GALLERY_TEXTS_HEIGHT * IM_ONE};
    if (which >= 0) at = box(which)->parts.content;
    bool other = false;
    for (int y = at.top / IM_ONE + 1; y < at.bottom / IM_ONE - 1; y++)
        for (int x = at.left / IM_ONE + 1; x < at.right / IM_ONE - 1; x++) other |= pictures[0][y * GALLERY_TEXTS_WIDTH + x] != pictures[1][y * GALLERY_TEXTS_WIDTH + x];
    memcpy(pictures[0], pictures[1], sizeof pictures[0]);
    return other;
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    static im_font font;
    const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};
    im_host host = {.version = IM_HOST_VERSION, .size = sizeof host, .clipboard_get_utf8 = clip_get, .clipboard_set_utf8 = clip_set};
    im_appearance look;
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    fault = argc > 2 ? atoi(argv[2]) : 0;
    im_appearance_defaults(&look);
    look.palette.theme = IM_LIGHT;
    if (!file || !im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file))) return 2;
    fclose(file);

    for (int n = 0; ; n++) { /* no memory at any moment of its opening: it says so and can be closed */
        room = n;
        const bool open = gallery_texts_open(&page, heap, &host, &look, &font);
        room = -1;
        gallery_texts_close(&page);
        if (open) break;
        if (n > 5000) return 3;
    }
    CHECK(gallery_texts_open(&page, heap, &host, &look, &font));
    CHECK(shows_another(-1));
    const int bottom = page.nodes[GALLERY_FIXED]->absolute_rect.bottom / IM_ONE;
    CHECK(bottom < GALLERY_TEXTS_HEIGHT);

    /* One line: typed, chosen, taken back. */
    press(IM_VK_TAB, 0);
    CHECK(box(GALLERY_NAME)->focused && shows_another(GALLERY_NAME));
    type(fault == 1 ? "An" : "Ann");
    CHECK(holds(GALLERY_NAME, "Ann") && shows_another(GALLERY_NAME));
    CHECK(box(GALLERY_NAME)->description && !strcmp(box(GALLERY_NAME)->description, "Hello, Ann"));
    if (fault != 2) press(IM_VK_HOME, IM_INPUT_MOD_SHIFT);
    CHECK(chose(GALLERY_NAME, 3, 0) && shows_another(GALLERY_NAME));
    type("Bo");
    CHECK(holds(GALLERY_NAME, "Bo") && shows_another(GALLERY_NAME));
    if (fault != 3) press('Z', IM_INPUT_MOD_CTRL);
    CHECK(holds(GALLERY_NAME, "Ann") && chose(GALLERY_NAME, 3, 0) && shows_another(GALLERY_NAME));

    /* Several lines: Tab goes on to them, the wheel scrolls them. */
    press(IM_VK_TAB, 0);
    CHECK(box(GALLERY_NOTES)->focused && !box(GALLERY_NAME)->focused);
    (void)shows_another(-1);
    const im_rect notes = page.nodes[GALLERY_NOTES]->absolute_rect;
    const uint32_t len = box(GALLERY_NOTES)->edit.len;
    if (fault != 4) send(IM_INPUT_POINTER_WHEEL, 0, 0, 100, notes.bottom / IM_ONE - 40);
    CHECK(shows_another(GALLERY_NOTES) && box(GALLERY_NOTES)->view.scroller.axis[1].offset > 0);
    press(IM_VK_RETURN, 0);
    CHECK(box(GALLERY_NOTES)->edit.len == len + 1u && box(GALLERY_NOTES)->edit.text[0] == '\n');

    /* Two capital letters: no digit and no third one. */
    press(IM_VK_TAB, 0);
    type("1");
    CHECK(holds(GALLERY_CODE, ""));
    type("zax");
    CHECK(holds(GALLERY_CODE, "ZA") && shows_another(GALLERY_CODE));

    /* Read only: chosen and copied by its menu, and never changed. */
    const im_rect fixed = box(GALLERY_FIXED)->parts.content;
    right_click(fixed.left / IM_ONE + 20, fixed.top / IM_ONE + 15);
    CHECK(box(GALLERY_FIXED)->focused && page.menu.open && page.menu.count == 1u && shows_another(-1));
    if (fault != 5) {
        press(IM_VK_DOWN, 0);
        press(IM_VK_RETURN, 0);
    }
    CHECK(!page.menu.open && box(GALLERY_FIXED)->edit.active - box(GALLERY_FIXED)->edit.anchor == box(GALLERY_FIXED)->edit.len && shows_another(GALLERY_FIXED));
    press('C', IM_INPUT_MOD_CTRL);
    type("x");
    CHECK(holds(GALLERY_FIXED, "This can be chosen and copied") && clip_len == box(GALLERY_FIXED)->edit.len && !memcmp(clip, box(GALLERY_FIXED)->edit.text, clip_len));

    /* A screen reader does the same, and another theme draws them all again. */
    CHECK(im_peer_set_value(&page.peers, page.ids[GALLERY_NAME], "Cy", 2u) == IM_PEER_OK && holds(GALLERY_NAME, "Cy"));
    CHECK(im_peer_set_value(&page.peers, page.ids[GALLERY_FIXED], "no", 2u) != IM_PEER_OK);
    look.palette.theme = IM_DARK, look.text_scale_percent = 150;
    const im_fixed high = page.nodes[GALLERY_NAME]->absolute_rect.bottom;
    gallery_texts_look(&page, &look, now);
    CHECK(shows_another(-1) && page.nodes[GALLERY_NAME]->absolute_rect.bottom > high);
    gallery_texts_close(&page);
    return bad ? 1 : 0;
}
