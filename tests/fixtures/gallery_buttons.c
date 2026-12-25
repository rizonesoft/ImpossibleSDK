/* The page of buttons in the gallery, worked through its peers as a screen reader works it, and by its keys. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "samples/gallery/buttons.h"

static int bad, room = -1;
#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); bad++; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; if (!room) return NULL; if (room > 0) room--; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; if (!room) return NULL; if (room > 0) room--; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

static gallery_buttons page;
static bool says(int which, const char *want) {
    char text[8];
    const char *got = gallery_buttons_says(&page, which, text, sizeof text);
    if (strcmp(got, want)) printf("says \"%s\"\n", got);
    return !strcmp(got, want);
}
static bool invoke(int which) { return im_peer_invoke(&page.peers, page.ids[which]) == IM_PEER_OK; }
static bool toggle(void) { return im_peer_toggle(&page.peers, page.ids[GALLERY_TOGGLE]) == IM_PEER_OK; }
static im_peer_info peer(int which) {
    im_peer_info info = {0};
    CHECK(im_peer_get_info(&page.peers, page.ids[which], &info) == IM_PEER_OK);
    return info;
}
/* What a screen reader hears of the link, and what it finds there afterwards. */
static char heard[64];
static void hears(im_peer_tree *tree, const im_peer_event *e, void *ctx) {
    (void)tree; (void)ctx;
    if (e->kind == IM_PEER_EVENT_NOTIFICATION && e->peer == page.ids[GALLERY_LINK]) snprintf(heard, sizeof heard, "%.*s", (int)e->new_text_len, e->new_text);
}
static bool tells(const char *want) {
    const bool ok = !strcmp(heard, want) && !strcmp(peer(GALLERY_LINK).help_text, want);
    heard[0] = 0;
    return ok && says(GALLERY_LINK, want);
}
static bool send(im_input_event_kind kind, uint32_t key, int x, int y, uint32_t now) {
    return gallery_buttons_input(&page, &(im_input_event){.kind = kind, .key = key, .dev_x = x * IM_ONE, .dev_y = y * IM_ONE, .timestamp_ms = now});
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    static im_font font;
    static uint32_t pixels[GALLERY_BUTTONS_WIDTH * GALLERY_BUTTONS_HEIGHT];
    const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};
    im_appearance look;
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    im_appearance_defaults(&look);
    if (!file || !im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file))) return 2;
    fclose(file);

    /* No memory at any moment of its opening: it says so and can be closed. */
    for (int n = 0; ; n++) {
        room = n;
        const bool open = gallery_buttons_open(&page, heap, &look.palette, &font);
        room = -1;
        gallery_buttons_close(&page);
        if (open) break;
        CHECK(n < 200);
        if (n >= 200) break;
    }
    CHECK(gallery_buttons_open(&page, heap, &look.palette, &font));

    /* A command that says why it is not available, and comes back. */
    CHECK(!(peer(GALLERY_CLEAR).state_flags & IM_PEER_STATE_ENABLED) && !invoke(GALLERY_CLEAR));
    CHECK(!strcmp(peer(GALLERY_CLEAR).help_text, "There is nothing to clear") && says(GALLERY_CLEAR, "There is nothing to clear"));
    CHECK(invoke(GALLERY_REPEAT) && says(GALLERY_REPEAT, "1") && says(GALLERY_CLEAR, "The default button"));
    CHECK((peer(GALLERY_CLEAR).state_flags & IM_PEER_STATE_ENABLED) && invoke(GALLERY_CLEAR) && says(GALLERY_REPEAT, "0"));
    CHECK(!invoke(GALLERY_CLEAR));

    /* A repeat that stops: held, it goes to ten and no further, and Enter anywhere begins again. */
    uint32_t delay = 0u;
    (void)send(IM_INPUT_POINTER_DOWN, 0u, 100, 40, 1000u);
    CHECK(page.count == 1 && gallery_buttons_next(&page, 1000u, &delay) && delay <= 500u);
    for (uint32_t t = 1000u; t < 5000u; t += 10u) (void)gallery_buttons_tick(&page, t);
    CHECK(page.count == GALLERY_MOST && says(GALLERY_REPEAT, "10, and no more") && !invoke(GALLERY_REPEAT));
    CHECK(!gallery_buttons_next(&page, 9000u, &delay));
    (void)send(IM_INPUT_POINTER_UP, 0u, 100, 40, 5000u);
    CHECK(send(IM_INPUT_KEY_DOWN, 13u, 0, 0, 5100u) && page.count == 0 && invoke(GALLERY_REPEAT) && page.count == 1);
    CHECK(!page.buttons[GALLERY_REPEAT].pointer_pressed);

    /* An address refused, three states in turn, and the address opened in the one that allows it. */
    im_peer_toggle_state state;
    uint64_t listener = 0u;
    CHECK(im_peer_add_listener(&page.peers, hears, NULL, &listener) == IM_PEER_OK && !strcmp(peer(GALLERY_LINK).help_text, "Not opened yet"));
    CHECK(says(GALLERY_LINK, "Not opened yet") && invoke(GALLERY_LINK) && tells("Refused: allow links first") && !page.opened);
    CHECK(toggle() && im_peer_get_toggle_state(&page.peers, page.ids[GALLERY_TOGGLE], &state) == IM_PEER_OK && state == IM_TOGGLE_STATE_ON);
    CHECK(says(GALLERY_TOGGLE, "On: links are opened"));
    CHECK(invoke(GALLERY_LINK) && tells("Opened") && page.opened && !strncmp(page.opened, "https://", 8u));
    CHECK(toggle() && im_peer_get_toggle_state(&page.peers, page.ids[GALLERY_TOGGLE], &state) == IM_PEER_OK && state == IM_TOGGLE_STATE_INDETERMINATE);
    CHECK(says(GALLERY_TOGGLE, "Neither: links are refused") && invoke(GALLERY_LINK) && tells("Refused: allow links first"));
    CHECK(toggle() && im_peer_get_toggle_state(&page.peers, page.ids[GALLERY_TOGGLE], &state) == IM_PEER_OK && state == IM_TOGGLE_STATE_OFF);

    /* Tab goes through the buttons, and Enter is the focused one's then. */
    (void)im_focus_set(&page.focus, NULL, IM_FOCUS_PROGRAMMATIC);
    (void)send(IM_INPUT_KEY_DOWN, 9u, 0, 0, 6000u);
    CHECK(im_focus_current(&page.focus) == page.nodes[GALLERY_REPEAT] && page.peers.focused_peer == page.ids[GALLERY_REPEAT]);
    (void)send(IM_INPUT_KEY_DOWN, 13u, 0, 0, 6010u);
    (void)send(IM_INPUT_KEY_UP, 13u, 0, 0, 6020u);
    CHECK(page.count == 2);

    /* The picture stands still only when the colours are where they go. */
    static uint32_t still[GALLERY_BUTTONS_WIDTH * GALLERY_BUTTONS_HEIGHT];
    im_surface last = {.pixels = still, .width = GALLERY_BUTTONS_WIDTH, .height = GALLERY_BUTTONS_HEIGHT, .stride = GALLERY_BUTTONS_WIDTH,
                       .scale = IM_ONE, .palette = look.palette};
    uint32_t t = 6500u, frames = 0u;
    CHECK(send(IM_INPUT_POINTER_MOVE, 0u, 100, 84, t));
    gallery_buttons_draw(&page, &last, t);
    while (gallery_buttons_next(&page, t, &delay) && frames < 100u) {
        t += delay;
        if (!gallery_buttons_tick(&page, t)) continue;
        frames++;
        memset(still, 0, sizeof still);
        gallery_buttons_draw(&page, &last, t);
    }
    CHECK(frames > 2u && frames < 100u);
    last.pixels = pixels;
    gallery_buttons_draw(&page, &last, t + 5000u);
    CHECK(!memcmp(still, pixels, sizeof still));
    memset(pixels, 0, sizeof pixels);

    im_surface surface = {.pixels = pixels, .width = GALLERY_BUTTONS_WIDTH, .height = GALLERY_BUTTONS_HEIGHT, .stride = GALLERY_BUTTONS_WIDTH,
                          .scale = IM_ONE, .palette = look.palette};
    gallery_buttons_draw(&page, &surface, 7000u);
    for (int i = 0; i < GALLERY_BUTTONS; i++) { /* each row has a button and a word beside it */
        int button = 0, word = 0;
        for (int y = 24 + 44 * i; y < 56 + 44 * i; y++)
            for (int x = 0; x < GALLERY_BUTTONS_WIDTH; x++) *(x < 190 ? &button : &word) += pixels[y * GALLERY_BUTTONS_WIDTH + x] != 0u;
        CHECK(button > 50 && word > 5);
    }
    if (argc > 2) { /* a picture for whoever wants to look */
        FILE *out = fopen(argv[2], "wb");
        if (out) { fwrite(pixels, 1, sizeof pixels, out); fclose(out); }
    }
    gallery_buttons_close(&page);
    if (!bad) puts("gallery buttons: ok");
    return bad != 0;
}
