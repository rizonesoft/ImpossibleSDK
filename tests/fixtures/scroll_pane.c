/* The scroll pane without a window: one offset for view and bars, whatever moves it, and the user's settings. Then the gallery's page. */
#include "scroll_pane.h"
#include "samples/gallery/scroll.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define D(n) ((im_fixed)((n) * IM_ONE))
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check %d: %s\n", __LINE__, #x); return 1; } } while (0)
enum { X = IM_SCROLLER_X, Y = IM_SCROLLER_Y };

static void *allocate(void *ctx, size_t size) { (void)ctx; return malloc(size); }
static void *resize(void *ctx, void *p, size_t old, size_t size) { (void)ctx; (void)old; return realloc(p, size); }
static void release(void *ctx, void *p, size_t size) { (void)ctx; (void)size; free(p); }
static const im_allocator heap = {allocate, resize, release, NULL};
static uint32_t canvas[480 * 360];

static bool send(im_scroll_pane *p, im_input_event_kind kind, double x, double y, uint32_t now) {
    const im_input_event e = {.kind = kind, .dev_x = (im_fixed)(x * p->scale), .dev_y = (im_fixed)(y * p->scale), .pointer_id = 7, .timestamp_ms = now};
    return im_scroll_pane_on_event(p, &e);
}

static bool key(im_scroll_pane *p, int32_t which, uint32_t now) {
    return im_scroll_pane_on_event(p, &(im_input_event){.kind = IM_INPUT_KEY_DOWN, .key = which, .timestamp_ms = now});
}

/* Steps as a window does until nothing moves. */
static uint32_t settle(im_scroll_pane *p, uint32_t now) {
    for (int i = 0; i < 1000 && im_scroll_pane_step(p, now); ++i) now += 16;
    return now;
}

static im_fixed offset(const im_scroll_pane *p, int axis) { return p->view.scroller.axis[axis].offset; }

static bool agree(const im_scroll_pane *p) {
    for (int i = 0; i < 2; ++i)
        if (p->bars[i].value != offset(p, i) || p->bars[i].maximum != im_scroller_max(&p->view.scroller, i) ||
            p->bars[i].viewport != p->view.scroller.axis[i].viewport) return false;
    return true;
}

/* 400 by 200 with content of 800 by 1200: 400 to go across, and 1000 down. */
static void made(im_scroll_pane *p, im_appearance *look) {
    im_appearance_defaults(look);
    im_scroll_pane_init(p, &look->palette);
    im_scroll_pane_set_appearance(p, look, 0);
    im_scroll_pane_layout(p, (im_rect){0, 0, D(400), D(200)}, D(800), D(1200), IM_ONE, 0);
}

static bool middle(const im_scroll_pane *p, int axis, im_scroll_bar_part part, double *x, double *y) {
    im_rect r;
    if (!im_scroll_bar_part_rect(&p->bars[axis], part, &r)) return false;
    *x = (r.left + r.right) / 2 / 65536.0;
    *y = (r.top + r.bottom) / 2 / 65536.0;
    return true;
}

static int one_offset(void) {
    im_scroll_pane p;
    im_appearance look;
    double x, y;
    made(&p, &look);
    CHECK(agree(&p) && im_scroller_max(&p.view.scroller, X) == D(400) && im_scroller_max(&p.view.scroller, Y) == D(1000));
    CHECK(p.bars[Y].small_change == D(25) && p.bars[Y].large_change == D(200) && p.bars[X].small_change == D(50));
    CHECK(p.bars[Y].mode == IM_SCROLL_BAR_NO_INDICATOR);
    uint32_t now = 1000;

    /* The wheel shows the bars and takes them along. */
    im_input_event wheel = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(50), .dev_y = D(50), .wheel_dy = -120, .timestamp_ms = now};
    CHECK(im_scroll_pane_on_event(&p, &wheel) && im_scroll_pane_step(&p, now + 16));
    CHECK(p.bars[Y].mode == IM_SCROLL_BAR_MOUSE_INDICATOR);
    now = settle(&p, now + 16);
    CHECK(offset(&p, Y) > 0 && agree(&p) && p.bars[Y].mode == IM_SCROLL_BAR_NO_INDICATOR); /* and they are gone again */

    /* Keys. */
    CHECK(key(&p, 0x23, now));
    now = settle(&p, now);
    CHECK(offset(&p, Y) == D(1000) && agree(&p));
    CHECK(key(&p, 0x24, now));
    now = settle(&p, now);
    CHECK(offset(&p, Y) == 0 && agree(&p));

    /* The thumb: 1000 to go on a track of 200 - 2 * 12 - the thumb. */
    send(&p, IM_INPUT_POINTER_MOVE, 395, 100, now);
    CHECK(middle(&p, Y, IM_SCROLL_BAR_THUMB, &x, &y) && p.bars[Y].mode == IM_SCROLL_BAR_MOUSE_INDICATOR);
    CHECK(send(&p, IM_INPUT_POINTER_DOWN, x, y, now) && p.view.dragging_bar);
    CHECK(send(&p, IM_INPUT_POINTER_MOVE, x, y + 40, now + 10) && offset(&p, Y) > D(100) && agree(&p));
    CHECK(send(&p, IM_INPUT_POINTER_MOVE, x - 300, y + 1000, now + 20) && offset(&p, Y) == D(1000) && agree(&p)); /* outside of the view too */
    CHECK(send(&p, IM_INPUT_POINTER_UP, x - 300, y + 1000, now + 30) && !p.view.dragging_bar && !p.view.pointer_inside);
    now = settle(&p, now + 30);
    CHECK(offset(&p, Y) == D(1000) && p.bars[Y].mode == IM_SCROLL_BAR_NO_INDICATOR);

    /* An arrow: the bar stands where the push ends, and the content glides there. */
    CHECK(!im_scroll_pane_scroll_to(&p, 0, D(1000), 0u, now) && im_scroll_pane_scroll_to(&p, 0, 0, 0u, now) && agree(&p));
    send(&p, IM_INPUT_POINTER_MOVE, 395, 100, now);
    CHECK(middle(&p, Y, IM_SCROLL_BAR_SMALL_INCREASE, &x, &y) && send(&p, IM_INPUT_POINTER_DOWN, x, y, now));
    CHECK(p.bars[Y].value == D(25) && offset(&p, Y) == 0);
    CHECK(im_scroll_pane_step(&p, now + 50) && p.bars[Y].value == D(25) && offset(&p, Y) > 0 && offset(&p, Y) < D(25));
    CHECK(im_scroll_pane_step(&p, now + 500) && p.bars[Y].value == D(50)); /* held, it goes on after half a second */
    send(&p, IM_INPUT_POINTER_UP, x, y, now + 510);
    send(&p, IM_INPUT_POINTER_LEAVE, 0, 0, now + 510);
    now = settle(&p, now + 510);
    CHECK(offset(&p, Y) == D(50) && agree(&p));

    /* The track goes a page, and the bar that lies there moves the other direction only. */
    send(&p, IM_INPUT_POINTER_MOVE, 200, 195, now);
    CHECK(middle(&p, X, IM_SCROLL_BAR_LARGE_INCREASE, &x, &y) && send(&p, IM_INPUT_POINTER_DOWN, x, y, now));
    send(&p, IM_INPUT_POINTER_UP, x, y, now + 10);
    now = settle(&p, now + 10);
    CHECK(offset(&p, X) == D(400) && offset(&p, Y) == D(50) && agree(&p));

    /* A direction that the user may not move has a bar that does nothing. */
    p.view.bar_visibility[Y] = IM_SCROLL_BAR_VISIBLE;
    p.view.scroller.axis[Y].enabled = false;
    im_scroll_pane_step(&p, now);
    CHECK(!p.bars[Y].is_enabled && p.bars[X].is_enabled);
    im_scroll_pane_set_enabled(&p, false, now);
    CHECK(!p.bars[X].is_enabled && !im_scroll_pane_on_event(&p, &wheel));
    im_scroll_pane_destroy(&p);
    im_scroll_pane_destroy(NULL);
    return 0;
}

static int settings(void) {
    im_scroll_pane p;
    im_appearance look;
    made(&p, &look);
    /* A user who always sees scroll bars sees them at once, grown, and they stay. */
    look.always_show_scroll_bars = true;
    im_scroll_pane_set_appearance(&p, &look, 10);
    CHECK(!p.view.auto_hide && p.bars[X].always_show && p.bars[Y].always_show && p.bars[Y].mode == IM_SCROLL_BAR_MOUSE_INDICATOR);
    send(&p, IM_INPUT_POINTER_LEAVE, 0, 0, 20);
    CHECK(settle(&p, 20) < 5000 && p.bars[Y].mode == IM_SCROLL_BAR_MOUSE_INDICATOR);
    look.always_show_scroll_bars = false;
    im_scroll_pane_set_appearance(&p, &look, 6000);
    (void)settle(&p, 6000);
    CHECK(p.view.auto_hide && !p.bars[Y].always_show && p.bars[Y].mode == IM_SCROLL_BAR_NO_INDICATOR);
    /* Without animations an arrow jumps. */
    look.reduced_animation = true;
    im_scroll_pane_set_appearance(&p, &look, 20000);
    CHECK(p.bars[X].reduced_motion && p.view.scroller.reduced_motion);
    send(&p, IM_INPUT_POINTER_MOVE, 395, 100, 20000);
    double x, y;
    CHECK(middle(&p, Y, IM_SCROLL_BAR_SMALL_INCREASE, &x, &y) && send(&p, IM_INPUT_POINTER_DOWN, x, y, 20000) && offset(&p, Y) == D(25) && agree(&p));
    send(&p, IM_INPUT_POINTER_UP, x, y, 20010);
    /* Mirrored, the bar that goes down is on the left, and across counts from the right. */
    im_scroll_pane_set_rtl(&p, true, 20020);
    CHECK(p.bars[Y].bounds.left < D(20) && p.bars[X].flow_rtl && p.bars[Y].flow_rtl);
    send(&p, IM_INPUT_POINTER_MOVE, 200, 195, 20030);
    CHECK(middle(&p, X, IM_SCROLL_BAR_LARGE_INCREASE, &x, &y) && x < 200 && send(&p, IM_INPUT_POINTER_DOWN, x, y, 20030) && offset(&p, X) == D(400));
    im_scroll_pane_destroy(&p);
    return 0;
}

static im_scroll_pane *doomed;
static int endings, wait_for;

static void end_when_told(im_peer_tree *tree, const im_peer_event *ev, IM_CONTEXT void *ctx) {
    (void)tree;
    (void)ev;
    (void)ctx;
    if (!doomed || wait_for-- > 0) return;
    im_scroll_pane *p = doomed;
    doomed = NULL;
    ++endings;
    im_scroll_pane_destroy(p);
    memset(p, 0xA5, sizeof(*p));
}

static int automation(void) {
    im_scroll_pane p;
    im_appearance look;
    im_peer_tree tree;
    im_peer_id view, again, bars[4], parts[8];
    uint32_t count = 0;
    made(&p, &look);
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK);
    CHECK(im_scroll_pane_create_peer(NULL, &tree, IM_PEER_NONE, &view) == IM_PEER_ERR_INVALID);
    CHECK(im_scroll_pane_create_peer(&p, &tree, IM_PEER_NONE, &view) == IM_PEER_OK && im_scroll_pane_create_peer(&p, &tree, IM_PEER_NONE, &again) == IM_PEER_OK && view == again);
    CHECK(im_peer_get_children(&tree, view, bars, 4, &count) == IM_PEER_OK && count == 2);
    /* A value that a screen reader sets is where the view is, at once. */
    CHECK(im_peer_range_set_value(&tree, bars[Y], D(300)) == IM_PEER_OK && offset(&p, Y) == D(300));
    CHECK(im_peer_get_children(&tree, bars[Y], parts, 8, &count) == IM_PEER_OK && count == 5);
    CHECK(im_scroll_view_bar_rect(&p.view, Y).right > 0);
    im_scroll_pane_step(&p, 10);
    CHECK(im_peer_invoke(&tree, parts[3]) == IM_PEER_OK);
    (void)settle(&p, 10);
    CHECK(offset(&p, Y) == D(500) && agree(&p));
    /* It moves the view, and the next picture has the bars there. */
    CHECK(im_peer_scroll_set_percent(&tree, view, IM_FIXED_AUTO, D(100)) == IM_PEER_OK && offset(&p, Y) == D(1000));
    im_surface s = {.pixels = canvas, .width = 400, .height = 200, .stride = 400, .scale = IM_ONE, .palette = look.palette};
    CHECK(!im_scroll_pane_end(&p, &s, heap, im_scroll_pane_begin(&p, &s, 20000), 20000) || agree(&p));
    CHECK(agree(&p));
    /* A bar that is not there any more is nothing to it either, and comes back. */
    im_scroll_pane_layout(&p, (im_rect){0, 0, D(400), D(200)}, D(300), D(1200), IM_ONE, 20010);
    CHECK(im_peer_get_children(&tree, view, bars, 4, &count) == IM_PEER_OK && count == 1 && !p.bars[X].peer_tree);
    im_scroll_pane_layout(&p, (im_rect){0, 0, D(400), D(200)}, D(800), D(1200), IM_ONE, 20020);
    CHECK(im_peer_get_children(&tree, view, bars, 4, &count) == IM_PEER_OK && count == 2);
    im_scroll_pane_destroy(&p);
    CHECK(!im_peer_is_alive(&tree, view) && !im_peer_is_alive(&tree, bars[0]));
    im_peer_tree_destroy(&tree);
    return 0;
}

/* A listener that destroys the pane at any of the events that a call tells. */
static int endings_of_a_pane(void) {
    enum { ARROW, DRAG, WHEEL, STEP, PLACE, LOOK, DISABLE, MIRROR, GO, VALUE, PRESS, WAYS };
    for (int way = 0; way < WAYS; ++way) {
        int ended = 0;
        for (int event = 0; event < 60; ++event) {
            im_scroll_pane p;
            im_appearance look;
            im_peer_tree tree;
            im_peer_id view, bars[4], parts[8];
            uint32_t count = 0;
            uint64_t listener;
            double x, y;
            made(&p, &look);
            look.reduced_animation = true;
            im_scroll_pane_set_appearance(&p, &look, 0);
            CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK && im_scroll_pane_create_peer(&p, &tree, IM_PEER_NONE, &view) == IM_PEER_OK);
            CHECK(im_peer_get_children(&tree, view, bars, 4, &count) == IM_PEER_OK && count == 2);
            CHECK(im_peer_get_children(&tree, bars[Y], parts, 8, &count) == IM_PEER_OK && count == 5);
            im_scroll_pane_scroll_to(&p, 0, D(300), 0u, 0);
            send(&p, IM_INPUT_POINTER_MOVE, 395, 100, 0);
            CHECK(middle(&p, Y, way == DRAG ? IM_SCROLL_BAR_THUMB : IM_SCROLL_BAR_SMALL_INCREASE, &x, &y));
            if (way == DRAG || way == STEP) send(&p, IM_INPUT_POINTER_DOWN, x, y, 0);
            endings = 0;
            wait_for = event;
            doomed = &p;
            CHECK(im_peer_add_listener(&tree, end_when_told, NULL, &listener) == IM_PEER_OK);
            const im_input_event wheel = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(50), .dev_y = D(50), .wheel_dy = -120, .timestamp_ms = 10};
            look.always_show_scroll_bars = true;
            switch (way) {
            case ARROW: send(&p, IM_INPUT_POINTER_DOWN, x, y, 10); break;
            case DRAG: send(&p, IM_INPUT_POINTER_MOVE, x, y + 20, 10); break;
            case WHEEL: (void)im_scroll_pane_on_event(&p, &wheel); break;
            case STEP: (void)im_scroll_pane_step(&p, 600); break;
            case PLACE: im_scroll_pane_layout(&p, (im_rect){0, 0, D(300), D(300)}, D(200), D(1200), IM_ONE, 10); break;
            case LOOK: im_scroll_pane_step(&p, 9000); im_scroll_pane_set_appearance(&p, &look, 9000); break;
            case DISABLE: im_scroll_pane_set_enabled(&p, false, 10); break;
            case MIRROR: im_scroll_pane_set_rtl(&p, true, 10); break;
            case GO: (void)im_scroll_pane_scroll_to(&p, 0, D(600), 0u, 10); break;
            case VALUE: (void)im_peer_range_set_value(&tree, bars[Y], D(600)); break;
            case PRESS: (void)im_peer_invoke(&tree, parts[4]); break;
            }
            doomed = NULL;
            if (endings) {
                for (size_t i = 0; i < sizeof(p); ++i) CHECK(((const unsigned char *)&p)[i] == 0xA5);
                ++ended;
            } else {
                CHECK(!p.ended && !p.bars[0].ended && !p.bars[1].ended);
                im_scroll_pane_destroy(&p);
            }
            im_peer_tree_destroy(&tree);
        }
        printf("way %d ended %d times\n", way, ended);
        CHECK(ended || way == LOOK); /* that a part is there for the mouse only is told by no event */
    }
    return 0;
}

static unsigned long long picture(gallery_scroll *page, const im_appearance *look, uint32_t now) {
    memset(canvas, 0, sizeof(canvas));
    im_surface s = {.pixels = canvas, .width = 480, .height = 360, .stride = 480, .scale = IM_ONE, .palette = look->palette};
    gallery_scroll_draw(page, &s, now);
    unsigned long long sum = 1469598103934665603ull;
    for (size_t i = 0; i < sizeof(canvas) / 4; ++i) sum = (sum ^ canvas[i]) * 1099511628211ull;
    return sum;
}

/* The page as a user has it: what is on the screen changes with each way of scrolling, and with the setting. */
static int gallery(void) {
    static gallery_scroll page;
    im_appearance look;
    im_appearance_defaults(&look);
    look.palette.theme = IM_LIGHT;
    CHECK(gallery_scroll_open(&page, heap, &look, NULL));
    im_scroll_pane *p = &page.pane;
    CHECK(im_scroller_max(&p->view.scroller, Y) > D(900) && im_scroller_max(&p->view.scroller, X) > D(400));
    const unsigned long long rest = picture(&page, &look, 0);
    CHECK(rest == picture(&page, &look, 0));
    const im_input_event wheel = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(100), .dev_y = D(100), .wheel_dy = -120, .timestamp_ms = 10};
    CHECK(im_scroll_pane_on_event(p, &wheel));
    uint32_t now = settle(p, 10);
    const unsigned long long turned = picture(&page, &look, now);
    CHECK(turned != rest && offset(p, Y) > 0);
    CHECK(im_scroll_pane_scroll_to(p, 0, 0, 0u, now));
    now = settle(p, now);
    CHECK(picture(&page, &look, now) == rest);
    /* What the page takes over from Windows at any time: bars that always show. */
    look.always_show_scroll_bars = true;
    gallery_scroll_look(&page, &look, now);
    now = settle(p, now);
    CHECK(picture(&page, &look, now) != rest && im_scroll_bar_is_dragging(&p->bars[Y]) == false && p->bars[Y].always_show);
    look.always_show_scroll_bars = false;
    gallery_scroll_look(&page, &look, now);
    now = settle(p, now);
    CHECK(picture(&page, &look, now) == rest);
    /* A larger window shows more, and a much larger one needs no bars. */
    gallery_scroll_place(&page, D(960), D(1400), IM_ONE, now);
    CHECK(!p->bars[X].peer_tree && !p->bars[Y].peer_tree);
    gallery_scroll_close(&page);
    return 0;
}

int main(void) {
    im_scroll_pane_init(NULL, NULL);
    return one_offset() || settings() || automation() || endings_of_a_pane() || gallery();
}
