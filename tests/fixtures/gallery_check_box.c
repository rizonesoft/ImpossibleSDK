/* The page of check boxes in the gallery, worked through its peers as a screen reader works it, and by its keys. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "samples/gallery/check_box.h"

static int bad, room = -1;
#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); bad++; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; if (!room) return NULL; if (room > 0) room--; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; if (!room) return NULL; if (room > 0) room--; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

static gallery_check_box page;
static bool says(int which, const char *want) {
    char text[IM_CHECK_BOX_COUNT_TEXT];
    const char *got = gallery_check_box_says(&page, which, text, sizeof text);
    if (strcmp(got, want)) printf("says \"%s\"\n", got);
    return !strcmp(got, want);
}
static bool toggle(int which) { return im_peer_toggle(&page.peers, page.ids[which]) == IM_PEER_OK; }
static im_peer_info peer(int which) {
    im_peer_info info = {0};
    CHECK(im_peer_get_info(&page.peers, page.ids[which], &info) == IM_PEER_OK);
    return info;
}
static int state(int which) {
    im_peer_toggle_state now = IM_TOGGLE_STATE_OFF;
    CHECK(im_peer_get_toggle_state(&page.peers, page.ids[which], &now) == IM_PEER_OK);
    return (int)now;
}
static void key(uint32_t vk, uint32_t now) {
    for (int up = 0; up < 2; up++)
        (void)gallery_check_box_input(&page, &(im_input_event){.kind = up ? IM_INPUT_KEY_UP : IM_INPUT_KEY_DOWN, .key = vk, .timestamp_ms = now});
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    static im_font font;
    static uint32_t pixels[GALLERY_CHECKS_WIDTH * GALLERY_CHECKS_HEIGHT];
    const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};
    im_appearance look;
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    im_appearance_defaults(&look);
    if (!file || !im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file))) return 2;
    fclose(file);

    /* No memory at any moment of its opening: it says so and can be closed. */
    for (int n = 0; n < 2000; n++) {
        room = n;
        const bool open = gallery_page_check_box(&page, heap, &look, &font);
        room = -1;
        gallery_check_box_close(&page);
        if (open) break;
        CHECK(n < 1999);
    }
    CHECK(gallery_page_check_box(&page, heap, &look, &font));

    /* One that is not available says why and changes nothing, until another makes it so. */
    CHECK(!(peer(GALLERY_CORRECT).state_flags & IM_PEER_STATE_ENABLED) && !strcmp(peer(GALLERY_CORRECT).help_text, "Turn on Check spelling first"));
    CHECK(!toggle(GALLERY_CORRECT) && state(GALLERY_CORRECT) == IM_TOGGLE_STATE_OFF && says(GALLERY_CORRECT, "Turn on Check spelling first"));
    CHECK(says(GALLERY_SPELLING, "Nothing is checked") && toggle(GALLERY_SPELLING) && says(GALLERY_SPELLING, "Mistakes are underlined"));
    CHECK((peer(GALLERY_CORRECT).state_flags & IM_PEER_STATE_ENABLED) && !peer(GALLERY_CORRECT).help_text[0] && says(GALLERY_CORRECT, "Mistakes stay"));
    CHECK(toggle(GALLERY_CORRECT) && state(GALLERY_CORRECT) == IM_TOGGLE_STATE_ON && says(GALLERY_CORRECT, "Mistakes are corrected"));
    CHECK(toggle(GALLERY_SPELLING) && !toggle(GALLERY_CORRECT) && state(GALLERY_CORRECT) == IM_TOGGLE_STATE_ON);

    /* Three states in turn. */
    CHECK(says(GALLERY_FORMAT, "Plain text") && toggle(GALLERY_FORMAT) && says(GALLERY_FORMAT, "All of it"));
    CHECK(toggle(GALLERY_FORMAT) && state(GALLERY_FORMAT) == IM_TOGGLE_STATE_INDETERMINATE && says(GALLERY_FORMAT, "Only bold and italic"));
    CHECK(toggle(GALLERY_FORMAT) && state(GALLERY_FORMAT) == IM_TOGGLE_STATE_OFF);

    /* The list and the box for all of it. */
    CHECK(says(GALLERY_ALL, "0 of 3 selected") && !strcmp(peer(GALLERY_ALL).help_text, "0 of 3 selected"));
    CHECK(toggle(GALLERY_PICTURES) && toggle(GALLERY_CHECK_NOTES) && state(GALLERY_ALL) == IM_TOGGLE_STATE_INDETERMINATE);
    CHECK(says(GALLERY_ALL, "2 of 3 selected") && !strcmp(peer(GALLERY_ALL).help_text, "2 of 3 selected"));
    CHECK(toggle(GALLERY_ALL) && says(GALLERY_ALL, "0 of 3 selected") && state(GALLERY_PICTURES) == IM_TOGGLE_STATE_OFF);
    CHECK(toggle(GALLERY_ALL) && says(GALLERY_ALL, "3 of 3 selected") && state(GALLERY_SOURCES) == IM_TOGGLE_STATE_ON);

    /* Tab goes past the one that is not available, Shift and Tab come back, and Space turns the one with the focus. */
    (void)im_focus_set(&page.focus, NULL, IM_FOCUS_PROGRAMMATIC);
    static const int order[] = {GALLERY_SPELLING, GALLERY_FORMAT, GALLERY_ALL, GALLERY_PICTURES};
    for (int i = 0; i < 4; i++) {
        key(IM_VK_TAB, 6000u);
        CHECK(im_focus_current(&page.focus) == page.nodes[order[i]] && page.peers.focused_peer == page.ids[order[i]]);
    }
    key(IM_VK_SPACE, 6010u);
    CHECK(says(GALLERY_ALL, "2 of 3 selected"));

    /* A mark on its way asks for pictures until it stands, and not after a user wants less motion. */
    uint32_t delay = 0u, t = 20000u, frames = 0u;
    im_surface surface = {.pixels = pixels, .width = GALLERY_CHECKS_WIDTH, .height = GALLERY_CHECKS_HEIGHT, .stride = GALLERY_CHECKS_WIDTH,
                          .scale = IM_ONE, .palette = look.palette};
    gallery_check_box_draw(&page, &surface, t);
    CHECK(!gallery_check_box_next(&page, t, &delay));
    key(IM_VK_SPACE, t);
    for (; gallery_check_box_next(&page, t, &delay) && frames < 200u; frames++) {
        t += delay;
        gallery_check_box_draw(&page, &surface, t);
    }
    CHECK(frames > 5u && frames < 200u && t < 20500u);
    look.reduced_animation = true;
    gallery_check_box_look(&page, &look, t);
    key(IM_VK_SPACE, t);
    CHECK(!gallery_check_box_next(&page, t, &delay));

    memset(pixels, 0, sizeof pixels);
    gallery_check_box_draw(&page, &surface, t);
    for (int i = 0; i < GALLERY_CHECKS; i++) { /* each row has a box, and the first four a word beside it */
        int box = 0, word = 0;
        for (int y = 24 + 40 * i; y < 56 + 40 * i; y++)
            for (int x = 0; x < GALLERY_CHECKS_WIDTH; x++) *(x < 230 ? &box : &word) += pixels[y * GALLERY_CHECKS_WIDTH + x] != 0u;
        CHECK(box > 50 && (word > 5) == (i <= GALLERY_ALL));
    }
    if (argc > 2) { /* a picture for whoever wants to look */
        FILE *out = fopen(argv[2], "wb");
        if (out) { fwrite(pixels, 1, sizeof pixels, out); fclose(out); }
    }

    /* Text at twice its size: every label stands on one line, no row reaches into the next, the words are as large and none is cut. */
    CHECK(page.width == GALLERY_CHECKS_WIDTH * IM_ONE && page.height == GALLERY_CHECKS_HEIGHT * IM_ONE);
    for (int i = 0; i < GALLERY_CHECKS; i++) CHECK(page.nodes[i]->absolute_rect.top == (24 + 40 * i) * IM_ONE && page.nodes[i]->absolute_rect.right == 220 * IM_ONE);
    look.text_scale_percent = 200u;
    CHECK(gallery_check_box_look(&page, &look, t) && page.width > GALLERY_CHECKS_WIDTH * IM_ONE && page.height > GALLERY_CHECKS_HEIGHT * IM_ONE);
    const int w = page.width / IM_ONE, h = page.height / IM_ONE;
    uint32_t *large = calloc((size_t)w * (size_t)h, sizeof *large);
    surface = (im_surface){.pixels = large, .width = w, .height = h, .stride = w, .scale = IM_ONE, .palette = look.palette};
    CHECK(large != NULL);
    if (large) gallery_check_box_draw(&page, &surface, t);
    for (int i = 0; large && i < GALLERY_CHECKS; i++) {
        const im_rect r = page.nodes[i]->absolute_rect;
        im_fixed wide = 0, high = 0, small = 0, one_line = 0;
        im_check_box *box = &page.boxes[i];
        CHECK(im_check_box_measure(box, heap, r.right - r.left, IM_ONE, &wide, &high) && high <= r.bottom - r.top && wide <= r.right - r.left);
        im_check_box_set_text_scale(box, IM_ONE);
        CHECK(im_check_box_measure(box, heap, 0, IM_ONE, &small, &one_line) && small <= wide && high < 2 * one_line);
        im_check_box_set_text_scale(box, 2 * IM_ONE);
        CHECK(!i || r.top >= page.nodes[i - 1]->absolute_rect.bottom);
        const im_peer_info info = peer(i);
        CHECK(!memcmp(&info.bounds, &r, sizeof r) && page.words > r.right);
        int top = h, bottom = 0, last = 0; /* of the ink of the words beside it */
        for (int y = r.top / IM_ONE - 4; y < r.bottom / IM_ONE + 4; y++)
            for (int x = page.words / IM_ONE - 2; x < w; x++)
                if (large[y * w + x]) { if (y < top) top = y; bottom = y; if (x > last) last = x; }
        if (i <= GALLERY_ALL) CHECK(bottom - top >= 18 && top >= r.top / IM_ONE && bottom < r.bottom / IM_ONE && last < w - 16);
        else CHECK(!last);
    }
    if (argc > 3 && large) {
        FILE *out = fopen(argv[3], "wb");
        if (out) { printf("%d x %d\n", w, h); fwrite(large, sizeof *large, (size_t)w * (size_t)h, out); fclose(out); }
    }
    /* Back to the first size without memory at any moment: the page stands as it stood, and asks for a picture until it has its size. */
    im_rect stood[GALLERY_CHECKS];
    for (int i = 0; i < GALLERY_CHECKS; i++) stood[i] = page.nodes[i]->absolute_rect;
    CHECK(!gallery_check_box_next(&page, t, &delay));
    look.text_scale_percent = 100u;
    int refused = 0;
    for (int n = 0; n < 2000; n++) {
        room = n;
        const bool all = gallery_check_box_look(&page, &look, t);
        room = -1;
        if (all) break;
        refused++;
        CHECK(n < 1999 && page.width == w * IM_ONE && page.height == h * IM_ONE && page.text_scale == 2 * IM_ONE);
        for (int i = 0; i < GALLERY_CHECKS; i++) {
            const im_peer_info info = peer(i);
            CHECK(!memcmp(&page.nodes[i]->absolute_rect, &stood[i], sizeof stood[i]) && !memcmp(&info.bounds, &stood[i], sizeof stood[i]) &&
                  page.boxes[i].text_scale == 2 * IM_ONE);
        }
        CHECK(gallery_check_box_next(&page, t, &delay) && delay == 250u);
    }
    CHECK(refused > 5 && !gallery_check_box_next(&page, t, &delay) && page.width == GALLERY_CHECKS_WIDTH * IM_ONE);
    free(large);
    gallery_check_box_close(&page);
    if (!bad) puts("gallery check box: ok");
    return bad != 0;
}
