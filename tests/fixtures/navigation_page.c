/* The page of the NavigationView in the gallery, worked with the mouse and the keys and through its peers. After each step: where the user is, how
   often they went there, what is chosen, how long the way back is and what the picture shows. With a number that step is left out, or not drawn, and
   the program has to say so. "steps" prints how many there are, and "look" with a width, a height, a scale in percent and a file draws the page. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "accent.h"
#include "samples/gallery/navigation_view.h"

static int bad, room = -1, fault, steps;
#define CHECK(x) do { if (!(x)) { printf("line %d, step %d: %s\n", __LINE__, steps, #x); bad++; } } while (0)

static void *take(void *ctx, size_t n) { (void)ctx; if (!room) return NULL; if (room > 0) room--; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; if (!room) return NULL; if (room > 0) room--; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

enum { W = GALLERY_NAV_WIDTH, H = GALLERY_NAV_HEIGHT, F6 = 0x75 };
static gallery_navigation page;
static uint32_t before[W * H], shows[W * H];
static uint32_t now = 1000u;
static int width = W;

static void draw(void) {
    im_surface surface = {.pixels = shows, .width = W, .height = H, .stride = W, .scale = IM_ONE, .palette = page.look.palette};
    memcpy(before, shows, sizeof before);
    now += 2000u; /* the end of each movement */
    for (int i = 0; i < W * H; i++) shows[i] = 0xfff3f3f3u;
    (void)gallery_navigation_draw(&page, &surface, now);
    (void)gallery_navigation_draw(&page, &surface, now += 16u);
}
static int changed(int left, int top, int right, int bottom) {
    int count = 0;
    for (int y = top; y < bottom; y++) for (int x = left; x < right; x++) count += before[y * W + x] != shows[y * W + x];
    return count;
}

/* Whether this step is done. */
static bool step(void) { return ++steps != fault; }

static void send(im_input_event_kind kind, int32_t key, uint32_t mods, im_rect at) {
    (void)gallery_navigation_input(&page, &(im_input_event){.kind = kind, .key = key, .mods = mods, .dev_x = at.left / 2 + at.right / 2, .dev_y = at.top / 2 + at.bottom / 2, .timestamp_ms = now += 20u});
}
static void press(im_rect at) {
    if (step()) {
        send(IM_INPUT_POINTER_MOVE, 0, 0u, at);
        send(IM_INPUT_POINTER_DOWN, 0, 0u, at);
        send(IM_INPUT_POINTER_UP, 0, 0u, at);
    }
    draw();
}
static void click(im_nav_part part, uint32_t id) {
    im_rect at = {0};
    CHECK(im_navigation_view_part_rect(&page.view, part, id, &at));
    press(at);
}
static im_rect stands(im_peer_id peer) {
    im_peer_info info;
    CHECK(im_peer_get_info(&page.peers, peer, &info) == IM_PEER_OK);
    return info.bounds;
}
static void key(int32_t which, uint32_t mods) {
    if (step()) {
        send(IM_INPUT_KEY_DOWN, which, mods, (im_rect){0});
        send(IM_INPUT_KEY_UP, which, mods, (im_rect){0});
    }
    draw();
}
static void size(int to) {
    if (step()) gallery_navigation_place(&page, (width = to) * IM_ONE, H * IM_ONE, IM_ONE, now);
    draw();
}

static bool named(im_peer_id peer, const char *want) {
    char name[256] = "";
    (void)im_peer_compute_name(&page.peers, peer, name, sizeof name, NULL);
    if (!strcmp(name, want)) return true;
    printf("it says \"%s\"\n", name);
    return false;
}

/* The user is there, went there so often, and can go back so far. */
static bool at(uint32_t id, const char *name, uint32_t visits, int behind) {
    const uint32_t went = page.visits[id == IM_NAV_SETTINGS ? GALLERY_NAV_PLACES : id];
    if (page.at == id && im_navigation_view_chosen(&page.view) == id && went == visits && page.behind == behind && page.view.back_enabled == (behind > 0)) return named(page.heading, name);
    printf("at %u, chosen %u, went %u, behind %d, back %d\n", page.at, im_navigation_view_chosen(&page.view), went, page.behind, page.view.back_enabled);
    return false;
}
static bool page_changed(void) {
    const im_rect heading = stands(page.heading), line = stands(page.line);
    return changed(heading.left >> 16, heading.top >> 16, heading.right >> 16, heading.bottom >> 16) > 100 && changed(line.left >> 16, line.top >> 16, line.right >> 16, line.bottom >> 16) > 100;
}

static bool load(im_font *font, uint8_t *bytes, size_t most, const char *path) {
    FILE *file = fopen(path, "rb");
    const size_t size = file ? fread(bytes, 1, most, file) : 0u;
    if (file) fclose(file);
    return size && im_font_init(font, bytes, size);
}

static int picture(char **argv, const im_nav_fonts *fonts, im_allocator heap, const im_appearance *look) {
    const im_fixed scale = (im_fixed)(atoi(argv[2]) * (int64_t)IM_ONE / 100);
    const int w = (int)(atoi(argv[0]) * (int64_t)scale / IM_ONE), h = (int)(atoi(argv[1]) * (int64_t)scale / IM_ONE);
    uint32_t *pixels = malloc((size_t)w * (size_t)h * 4u);
    im_surface surface = {.pixels = pixels, .width = w, .height = h, .stride = w, .scale = scale, .palette = look->palette};
    if (!pixels || !gallery_navigation_open(&page, fonts, heap, look)) return 2;
    gallery_navigation_place(&page, atoi(argv[0]) * IM_ONE, atoi(argv[1]) * IM_ONE, scale, now);
    for (int i = 0; i < w * h; i++) pixels[i] = 0xfff3f3f3u;
    (void)gallery_navigation_draw(&page, &surface, now + 5000u);
    FILE *out = fopen(argv[3], "wb");
    if (!out) return 2;
    fwrite(pixels, 4, (size_t)w * (size_t)h, out);
    fclose(out);
    free(pixels);
    gallery_navigation_close(&page);
    return 0;
}

int main(int argc, char **argv) {
    static uint8_t bytes[2][1 << 20];
    static im_font font[2];
    const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};
    im_appearance look;
    im_appearance_defaults(&look);
    look.palette.theme = IM_LIGHT;
    im_accent_fill_palette(&look.palette, 0xff0078d4u);
    if (argc < 4 || !load(&font[0], bytes[0], sizeof bytes[0], argv[1]) || !load(&font[1], bytes[1], sizeof bytes[1], argv[2])) return 2;
    const im_nav_fonts fonts = {&font[0], &font[1], NULL};
    if (!strcmp(argv[3], "look") && argc > 7) return picture(argv + 4, &fonts, heap, &look);
    fault = atoi(argv[3]);

    for (int n = 0; ; n++) { /* no memory at any moment of its opening: it says so and can be closed */
        room = fault ? -1 : n;
        const bool ok = gallery_navigation_open(&page, &fonts, heap, &look);
        const bool enough = fault || room > 0;
        room = -1;
        if (ok && enough) break;
        CHECK(!ok || !enough);
        gallery_navigation_close(&page);
        if (n > 5000) return 2;
    }
    draw();
    CHECK(at(GALLERY_NAV_HOME, "Home", 1, 0) && page.view.display == IM_NAV_EXPANDED);

    /* Choosing an entry goes there once, and what goes back brings the choice with it. */
    click(IM_NAV_PART_ITEM, GALLERY_NAV_INBOX);
    CHECK(at(GALLERY_NAV_INBOX, "Inbox", 1, 1) && page_changed() && named(page.line, "Three messages are new. You came here once."));
    const int same = steps + 1;
    click(IM_NAV_PART_ITEM, GALLERY_NAV_INBOX); /* it is there already */
    CHECK(at(GALLERY_NAV_INBOX, "Inbox", 1, 1) && !page_changed());
    key(IM_VK_DOWN, 0u);
    CHECK(im_navigation_view_focused(&page.view) == GALLERY_NAV_SENT && at(GALLERY_NAV_INBOX, "Inbox", 1, 1));
    key(IM_VK_RETURN, 0u);
    CHECK(at(GALLERY_NAV_SENT, "Sent", 1, 2) && page_changed());
    click(IM_NAV_PART_BACK, 0u);
    CHECK(at(GALLERY_NAV_INBOX, "Inbox", 1, 1) && page_changed());
    key(IM_VK_LEFT, IM_INPUT_MOD_ALT);
    CHECK(at(GALLERY_NAV_HOME, "Home", 1, 0) && page_changed());
    const int none = steps + 1;
    click(IM_NAV_PART_BACK, 0u); /* nothing to go back to */
    key(IM_VK_LEFT, IM_INPUT_MOD_ALT);
    CHECK(at(GALLERY_NAV_HOME, "Home", 1, 0) && !page_changed());

    /* The page has a button of its own, for the mouse, the keys and a screen reader. */
    press(stands(page.button));
    CHECK(at(GALLERY_NAV_INBOX, "Inbox", 2, 1) && page.view.focus == IM_NAV_PART_PAGE && page.peers.focused_peer == page.button);
    key(F6, 0u);
    CHECK(page.view.focus == IM_NAV_PART_TOGGLE); /* where it went as the back button was off */
    key(F6, 0u);
    CHECK(page.view.focus == IM_NAV_PART_PAGE);
    key(IM_VK_SPACE, 0u);
    CHECK(at(GALLERY_NAV_SENT, "Sent", 2, 2) && page_changed());
    if (step()) CHECK(im_peer_invoke(&page.peers, page.button) == IM_PEER_OK);
    draw();
    CHECK(at(GALLERY_NAV_YEAR, "This year", 1, 3) && page_changed());

    /* The user puts the pane elsewhere, which is no place to go to. */
    click(IM_NAV_PART_ITEM, GALLERY_NAV_WHERE);
    CHECK(at(GALLERY_NAV_YEAR, "This year", 1, 3) && im_navigation_view_part_rect(&page.view, IM_NAV_PART_ITEM, GALLERY_NAV_TOP, &(im_rect){0}));
    for (int i = 0; i < 3; i++) key(IM_VK_DOWN, 0u); /* the last entries of the list come into view with the focus */
    CHECK(im_navigation_view_focused(&page.view) == GALLERY_NAV_TOP);
    key(IM_VK_RETURN, 0u);
    CHECK(page.view.pane == IM_NAV_PANE_TOP && page.view.parts.content.left == 0 && at(GALLERY_NAV_YEAR, "This year", 1, 3) && changed(0, 48, 200, H - 100) > 100);
    click(IM_NAV_PART_ITEM, IM_NAV_SETTINGS);
    CHECK(at(IM_NAV_SETTINGS, "Settings", 1, 4) && page_changed());
    if (step()) im_navigation_view_set_pane(&page.view, IM_NAV_PANE_AUTO, now);
    draw();
    CHECK(page.view.display == IM_NAV_EXPANDED);

    /* It follows the width, and lies over a narrow page until something is chosen. */
    size(600);
    CHECK(page.view.display == IM_NAV_COMPACT && !page.view.open);
    size(420);
    CHECK(page.view.display == IM_NAV_MINIMAL && !page.view.open);
    click(IM_NAV_PART_TOGGLE, 0u);
    CHECK(page.view.open && changed(0, 100, 200, 300) > 1000);
    click(IM_NAV_PART_ITEM, GALLERY_NAV_HELP);
    CHECK(!page.view.open && at(GALLERY_NAV_HELP, "Help", 1, 5));
    size(W);
    CHECK(page.view.display == IM_NAV_EXPANDED);

    /* The oldest places are forgotten, and the way back ends at the first one that is left. */
    for (int i = 0; i < 2 * GALLERY_NAV_BACK; i++) (void)im_navigation_view_choose(&page.view, i % 2 ? GALLERY_NAV_INBOX : GALLERY_NAV_HOME, now);
    CHECK(page.behind == GALLERY_NAV_BACK);
    for (int i = 0; i < GALLERY_NAV_BACK; i++) send(IM_INPUT_KEY_DOWN, IM_VK_LEFT, IM_INPUT_MOD_ALT, (im_rect){0});
    CHECK(page.behind == 0 && page.at == GALLERY_NAV_INBOX && !page.view.back_enabled);

    /* Another look: dark, with larger text. */
    look.palette.theme = IM_DARK;
    look.text_scale_percent = 200;
    if (step()) gallery_navigation_look(&page, &look, now), gallery_navigation_place(&page, W * IM_ONE, H * IM_ONE, IM_ONE, now);
    draw();
    CHECK(page_changed() && stands(page.heading).bottom - stands(page.heading).top == 80 * IM_ONE);
    gallery_navigation_close(&page);
    if (fault == same || fault == none || fault == none + 1) bad++; /* these change nothing, so leaving them out changes nothing either */
    if (!fault) printf("%d\n", steps);
    return bad != 0;
}
