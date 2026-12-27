/* The scroll bar without a window: places against WinUI's own sums, states and their times, input, automation and pictures. */
#include "controls/scroll_bar.h"
#include "states.h"
#include "template_data.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define D(n) ((im_fixed)((n) * IM_ONE))
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check %d: %s\n", __LINE__, #x); return 1; } } while (0)

int gallery_page_scroll_bar(const im_palette *palette, im_surface *surface, im_allocator alloc, bool rtl,
                            bool (*inspect)(const im_scroll_bar *bar, int state, int place, bool lying));

static void *allocate(void *ctx, size_t size) { (void)ctx; return malloc(size); }
static void *resize(void *ctx, void *p, size_t old, size_t size) { (void)ctx; (void)old; return realloc(p, size); }
static void release(void *ctx, void *p, size_t size) { (void)ctx; (void)size; free(p); }
static const im_allocator heap = {allocate, resize, release, NULL};

static const im_palette light;
static uint32_t canvas[1320 * 520];
static int told;
static im_fixed last;

static void scrolled(im_scroll_bar *bar, im_fixed value, IM_CONTEXT void *ctx) {
    (void)bar;
    ++*(int *)ctx;
    last = value;
}

static bool in_state(const im_scroll_bar *b, uint32_t group, const char *name) {
    im_state_machine sm;
    memcpy(&sm, b->sm.opaque, sizeof(sm));
    const char *now = im_states_current(&sm, group);
    return now && !strcmp(now, name);
}

static bool same(im_rect r, im_fixed left, im_fixed top, im_fixed right, im_fixed bottom) {
    return r.left == left && r.top == top && r.right == right && r.bottom == bottom;
}

/* A bar of 12 by 200 at (100, 50) over a range of 300 of which 100 is seen: its thumb is 44 long on a track of 176. */
static void made(im_scroll_bar *b, bool horizontal) {
    im_scroll_bar_init(b, &light, horizontal);
    b->scrolled = scrolled;
    b->ctx = &told;
    told = 0;
    im_scroll_bar_set_range(b, 0, D(300), D(100));
    im_scroll_bar_set_changes(b, D(10), D(100));
    im_scroll_bar_layout(b, horizontal ? (im_rect){D(100), D(50), D(300), D(62)} : (im_rect){D(100), D(50), D(112), D(250)}, IM_ONE);
    im_scroll_bar_set_mode(b, IM_SCROLL_BAR_MOUSE_INDICATOR, 0);
}

static bool send(im_scroll_bar *b, im_input_event_kind kind, double x, double y, uint32_t now) {
    im_input_event e = {.kind = kind, .dev_x = D(x), .dev_y = D(y), .pointer_id = 7};
    return im_scroll_bar_on_event(b, &e, IM_ONE, now);
}

static double snap(double v, double scale) { return floor(v * scale + 0.5) / scale; }

/* ScrollBar_Partial.cpp in the doubles that it is written in. */
static int ratios(void) {
    static const double scales[] = {1.0, 1.25, 1.5, 2.0, 3.0};
    srand(31);
    int shown = 0;
    for (int i = 0; i < 1000; ++i) {
        double scale = scales[i % 5], length = 24 + rand() % 900, viewport = rand() % 2000, low = rand() % 200 - 100;
        double range = i % 20 ? rand() % 8000 : 0, value = range > 0 ? rand() % ((int)range + 1) : 0;
        im_scroll_bar b;
        im_scroll_bar_init(&b, &light, i & 1);
        CHECK(im_scroll_bar_set_range(&b, D(low), D(low + range), D(viewport)));
        (void)im_scroll_bar_set_value(&b, D(low + value));
        im_scroll_bar_layout(&b, i & 1 ? (im_rect){0, 0, D(length), D(12)} : (im_rect){0, 0, D(12), D(length)}, (im_fixed)(scale * IM_ONE));
        double track = length - 24, least = snap(30, scale);
        double thumb = fmax(least, snap(track * viewport / fmax(1, viewport + range), scale));
        bool hidden = range == 0 || thumb > track || track <= least;
        im_rect r, before;
        CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &r) == !hidden);
        if (hidden) continue;
        ++shown;
        double from = 12 + snap(value / range * (track - thumb), scale);
        im_fixed at = i & 1 ? r.left : r.top, end = i & 1 ? r.right : r.bottom;
        /* A place that lies halfway between two pixels may be rounded either way by the last bit. */
        double half = fabs(fmod(value / range * (track - thumb) * scale, 1.0) - 0.5) < 0.001 ? 1 / scale : 0;
        CHECK(fabs((double)at / IM_ONE - from) < 0.001 + half);
        CHECK(fabs((double)(end - at) / IM_ONE - thumb) < 0.001);
        if (im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_LARGE_DECREASE, &before))
            CHECK((i & 1 ? before.right : before.bottom) == at && (i & 1 ? before.left : before.top) == D(12));
    }
    CHECK(shown > 500);
    return 0;
}

static int places(void) {
    im_scroll_bar b;
    im_rect r;
    made(&b, false);
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &r) && same(r, D(100), D(62), D(112), D(106)));
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_SMALL_DECREASE, &r) && same(r, D(100), D(50), D(112), D(62)));
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_SMALL_INCREASE, &r) && same(r, D(100), D(238), D(112), D(250)));
    CHECK(!im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_LARGE_DECREASE, &r)); /* at the beginning there is nothing before it */
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_LARGE_INCREASE, &r) && same(r, D(100), D(106), D(112), D(238)));
    CHECK(im_scroll_bar_thumb_ink(&b, 5000, &r) && same(r, D(107), D(65), D(109), D(103)));
    CHECK(im_scroll_bar_line_rect(&b, &r) && same(r, D(108), D(50), D(110), D(100)));
    im_scroll_bar_set_rtl(&b, true);
    CHECK(im_scroll_bar_thumb_ink(&b, 5000, &r) && same(r, D(103), D(65), D(105), D(103)));
    made(&b, true);
    im_scroll_bar_set_value(&b, D(300));
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &r) && same(r, D(244), D(50), D(288), D(62)));
    im_scroll_bar_set_rtl(&b, true);
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &r) && same(r, D(112), D(50), D(156), D(62)));
    CHECK(im_scroll_bar_thumb_ink(&b, 5000, &r) && same(r, D(115), D(57), D(153), D(59)));
    /* Too short for its thumb, and nothing to scroll. */
    im_scroll_bar_set_rtl(&b, false);
    im_scroll_bar_layout(&b, (im_rect){0, 0, D(54), D(12)}, IM_ONE);
    CHECK(im_scroll_bar_set_range(&b, 0, D(300), D(100)));
    im_scroll_bar_set_value(&b, D(150));
    CHECK(!im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &r) && im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_SMALL_DECREASE, &r));
    CHECK(!im_scroll_bar_line_rect(&b, &r));
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_LARGE_DECREASE, &r) && same(r, D(12), D(0), D(27), D(12)));
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_LARGE_INCREASE, &r) && same(r, D(27), D(0), D(42), D(12)));
    CHECK(im_scroll_bar_set_range(&b, 0, 0, D(100)) && !im_scroll_bar_line_rect(&b, &r) && b.value == 0);
    CHECK(!im_scroll_bar_set_range(&b, D(2), D(1), 0) && !im_scroll_bar_set_range(&b, 0, D(1), -1));
    CHECK(!im_scroll_bar_set_changes(&b, -1, 0) && !im_scroll_bar_set_density(&b, 2) && im_scroll_bar_set_density(&b, 1));
    im_rect content, bar, place = {0, 0, D(300), D(200)};
    im_scroll_bar_split(place, false, false, false, &light, &content, &bar);
    CHECK(same(content, 0, 0, D(300), D(200)) && same(bar, D(288), 0, D(300), D(200))); /* over it: nothing flows anew */
    im_scroll_bar_split(place, false, true, false, &light, &content, &bar);
    CHECK(content.right == D(288) && bar.left == D(288));
    im_scroll_bar_split(place, false, true, true, &light, &content, &bar);
    CHECK(content.left == D(12) && bar.right == D(12) && content.right == D(300));
    im_scroll_bar_split(place, true, true, false, &light, &content, &bar);
    CHECK(content.bottom == D(188) && bar.top == D(188));
    im_scroll_bar_split(place, true, false, false, &light, &content, &bar);
    CHECK(same(content, 0, 0, D(300), D(200)) && same(bar, 0, D(188), D(300), D(200)));
    return 0;
}

static im_fixed wide(const im_scroll_bar *b, uint32_t now) {
    im_rect r;
    return im_scroll_bar_thumb_ink(b, now, &r) ? r.right - r.left : 0;
}

static int growing(void) {
    im_scroll_bar b;
    made(&b, false);
    CHECK(in_state(&b, 1, "MouseIndicator") && in_state(&b, 2, "Collapsed") && wide(&b, 1000) == D(2));
    CHECK(!send(&b, IM_INPUT_POINTER_MOVE, 106, 80, 1000) && in_state(&b, 2, "Expanded"));
    CHECK(wide(&b, 1000) == D(2) && wide(&b, 1399) == D(2)); /* ScrollBarExpandBeginTime: 400 ms */
    CHECK(wide(&b, 1430) > D(2) && wide(&b, 1430) < D(6) && wide(&b, 1567) == D(6) && wide(&b, 9000) == D(6));
    CHECK(im_scroll_bar_step(&b, 1100) && im_scroll_bar_step(&b, 1500) && !im_scroll_bar_step(&b, 1600));
    (void)send(&b, IM_INPUT_POINTER_MOVE, 60, 80, 2000);
    CHECK(in_state(&b, 2, "Collapsed") && wide(&b, 2499) == D(6)); /* ScrollBarContractBeginTime: 500 ms */
    CHECK(wide(&b, 2530) < D(6) && wide(&b, 2667) == D(2) && wide(&b, 9000) == D(2));
    /* Without animations it waits as long, and is there at once. */
    im_scroll_bar_set_reduced_motion(&b, true, 10000);
    (void)send(&b, IM_INPUT_POINTER_MOVE, 106, 80, 11000);
    CHECK(in_state(&b, 2, "ExpandedWithoutAnimation") && wide(&b, 11399) == D(2) && wide(&b, 11400) == D(6));
    CHECK(im_scroll_bar_step(&b, 11200) && !im_scroll_bar_step(&b, 11401));
    im_input_event leave = {.kind = IM_INPUT_POINTER_LEAVE, .pointer_id = 7};
    (void)im_scroll_bar_on_event(&b, &leave, IM_ONE, 12000);
    CHECK(in_state(&b, 2, "CollapsedWithoutAnimation") && wide(&b, 12499) == D(6) && wide(&b, 12500) == D(2));
    /* The user who always sees the bars has the grown one, whatever the program asks for. */
    made(&b, false);
    im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_NO_INDICATOR, 0);
    im_scroll_bar_set_always_show(&b, true, 0);
    CHECK(in_state(&b, 1, "MouseIndicator") && in_state(&b, 2, "Expanded") && wide(&b, 1000) == D(6));
    im_scroll_bar_set_always_show(&b, false, 1000);
    CHECK(in_state(&b, 1, "NoIndicator") && in_state(&b, 2, "Collapsed"));
    im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_TOUCH_INDICATOR, 2000);
    CHECK(in_state(&b, 1, "TouchIndicator") && !send(&b, IM_INPUT_POINTER_DOWN, 106, 80, 2000));
    return 0;
}

static int pressing(void) {
    im_scroll_bar b;
    made(&b, false);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 245, 1000) && b.value == D(10) && told == 1 && last == D(10));
    CHECK(im_scroll_bar_step(&b, 1499) && b.value == D(10));
    CHECK(im_scroll_bar_step(&b, 1500) && b.value == D(20) && im_scroll_bar_step(&b, 1549) && b.value == D(20));
    CHECK(im_scroll_bar_step(&b, 1550) && b.value == D(30));
    (void)send(&b, IM_INPUT_POINTER_MOVE, 60, 245, 1560);
    CHECK(im_scroll_bar_step(&b, 1700) && b.value == D(30)); /* beside the button it stops */
    (void)send(&b, IM_INPUT_POINTER_MOVE, 106, 245, 1800);
    CHECK(im_scroll_bar_step(&b, 1849) && b.value == D(30) && im_scroll_bar_step(&b, 1850) && b.value == D(40));
    /* Leaving while holding an arrow stops repeating, and one interval after the return it goes on. */
    CHECK(send(&b, IM_INPUT_POINTER_LEAVE, 0, 0, 2310) && !b.over && b.hot == IM_SCROLL_BAR_NOTHING);
    CHECK(im_scroll_bar_step(&b, 3500) && b.value == D(40));
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 245, 3600) && b.hot == IM_SCROLL_BAR_SMALL_INCREASE);
    CHECK(im_scroll_bar_step(&b, 3649) && b.value == D(40) && im_scroll_bar_step(&b, 3650) && b.value == D(50));
    CHECK(!im_scroll_bar_is_dragging(&b) && send(&b, IM_INPUT_POINTER_UP, 106, 245, 4110));
    (void)im_scroll_bar_step(&b, 9000);
    CHECK(b.value == D(50));
    /* Away and back before the first repetition: that one comes when it would have. */
    made(&b, false);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 245, 1000) && send(&b, IM_INPUT_POINTER_MOVE, 60, 245, 1200) && send(&b, IM_INPUT_POINTER_MOVE, 106, 245, 1350));
    CHECK(im_scroll_bar_step(&b, 1499) && b.value == D(10) && im_scroll_bar_step(&b, 1500) && b.value == D(20));
    CHECK(send(&b, IM_INPUT_POINTER_UP, 106, 245, 1510));
    /* The track moves by a page, until it is asked again what lies under the pointer, every 500 ms, and that is the thumb. */
    made(&b, false);
    CHECK(im_scroll_bar_set_range(&b, 0, D(3000), D(100)));
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 110, 1000) && b.value == D(100));
    for (uint32_t t = 1500; t < 4000; t += 50) (void)im_scroll_bar_step(&b, t);
    CHECK(b.value == D(1100) && b.pressed == IM_SCROLL_BAR_LARGE_INCREASE);
    (void)send(&b, IM_INPUT_POINTER_UP, 106, 110, 4000);
    /* A pointer that moves is over the thumb at once. */
    im_scroll_bar_set_value(&b, 0);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 110, 5000) && im_scroll_bar_set_value(&b, D(1000)) && send(&b, IM_INPUT_POINTER_MOVE, 106, 111, 5100));
    CHECK(im_scroll_bar_step(&b, 5500) && b.value == D(1000));
    (void)send(&b, IM_INPUT_POINTER_UP, 106, 111, 5510);
    made(&b, false);
    im_scroll_bar_set_value(&b, D(200));
    (void)send(&b, IM_INPUT_POINTER_UP, 106, 160, 4000);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 64, 5000) && b.value == D(100) && send(&b, IM_INPUT_POINTER_UP, 106, 64, 5001));
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 52, 5100) && b.value == D(90) && send(&b, IM_INPUT_POINTER_UP, 106, 52, 5101));
    /* At the end nothing is told again. */
    im_scroll_bar_set_value(&b, D(300));
    told = 0;
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 245, 6000) && told == 0 && send(&b, IM_INPUT_POINTER_UP, 106, 245, 6001));
    CHECK(im_scroll_bar_activate(&b, IM_SCROLL_BAR_SMALL_DECREASE) == 1 && im_scroll_bar_activate(&b, IM_SCROLL_BAR_THUMB) == 0);
    im_input_event barrel = {.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_PEN, .dev_x = D(106), .dev_y = D(245),
                             .pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, .pen_flags = IM_PEN_FLAG_BARREL};
    CHECK(!im_scroll_bar_on_event(&b, &barrel, IM_ONE, 6500) && !b.pressed);
    barrel.pen_flags = IM_PEN_FLAG_INVERTED; /* turned round */
    CHECK(!im_scroll_bar_on_event(&b, &barrel, IM_ONE, 6500) && !b.pressed);
    /* Escape, a lost pointer and a disabled bar each end a press. */
    im_input_event escape = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_ESCAPE};
    CHECK(!im_scroll_bar_on_event(&b, &escape, IM_ONE, 7000));
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 52, 7000) && im_scroll_bar_on_event(&b, &escape, IM_ONE, 7001) && !b.pressed);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 52, 7100) && send(&b, IM_INPUT_POINTER_CANCEL, 0, 0, 7101) && !b.pressed);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 52, 7200));
    im_scroll_bar_set_enabled(&b, false, 7201);
    CHECK(!b.pressed && in_state(&b, 0, "Disabled") && !send(&b, IM_INPUT_POINTER_DOWN, 106, 52, 7300));
    CHECK(im_scroll_bar_activate(&b, IM_SCROLL_BAR_SMALL_DECREASE) == 0);
    /* Touch press inside the 40-DIP expanded target (above Y=238) must keep repeating until leaving that target. */
    made(&b, false);
    im_input_event t_ev = {.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(106), .dev_y = D(230), .pointer_id = 9};
    CHECK(im_scroll_bar_on_event(&b, &t_ev, IM_ONE, 1000) && b.value == D(10));
    CHECK(im_scroll_bar_step(&b, 1499) && b.value == D(10));
    CHECK(im_scroll_bar_step(&b, 1500) && b.value == D(20) && im_scroll_bar_step(&b, 1550) && b.value == D(30));
    t_ev.kind = IM_INPUT_POINTER_MOVE;
    t_ev.dev_y = D(210);
    CHECK(im_scroll_bar_on_event(&b, &t_ev, IM_ONE, 1560));
    CHECK(im_scroll_bar_step(&b, 2200) && b.value == D(30));
    t_ev.kind = IM_INPUT_POINTER_UP;
    CHECK(im_scroll_bar_on_event(&b, &t_ev, IM_ONE, 2210));
    /* The largest places: the lengths stay in their type, and the thumb is on its track. */
    im_scroll_bar_set_enabled(&b, true, 0);
    im_scroll_bar_layout(&b, (im_rect){D(100), D(-20000), D(112), D(20000)}, IM_ONE);
    im_rect far;
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &far) && far.top >= D(-16000) && far.bottom <= D(16000) && far.bottom > far.top);
    /* The ends of the numbers: a page past the last one stops there. */
    im_scroll_bar_set_enabled(&b, true, 0);
    CHECK(im_scroll_bar_set_range(&b, 0, INT32_MAX, D(100)) && im_scroll_bar_set_changes(&b, INT32_MAX, INT32_MAX));
    im_scroll_bar_set_value(&b, INT32_MAX - 5);
    CHECK(im_scroll_bar_activate(&b, IM_SCROLL_BAR_LARGE_INCREASE) == 1 && b.value == INT32_MAX);
    return 0;
}

static int dragging(void) {
    im_scroll_bar b;
    made(&b, false);
    /* 132 of the track are free for a range of 300. */
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 80, 1000) && im_scroll_bar_is_dragging(&b) && b.value == 0);
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 124, 1010) && b.value == D(100));
    CHECK(send(&b, IM_INPUT_POINTER_LEAVE, 0, 0, 1015) && im_scroll_bar_is_dragging(&b) && b.hot == IM_SCROLL_BAR_NOTHING);
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 900, 124, 1020) && b.value == D(100)); /* beside the bar it holds on, as WinUI does */
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 5000, 1030) && b.value == D(300));
    /* Reapplying unchanged layout/range/RTL after overshooting must not corrupt the drag anchor. */
    im_scroll_bar_layout(&b, (im_rect){D(100), D(50), D(112), D(250)}, IM_ONE);
    CHECK(im_scroll_bar_set_range(&b, 0, D(300), D(100)));
    im_scroll_bar_set_rtl(&b, false);
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 91, 1040) && b.value == D(25)); /* the way back begins where the pointer is */
    /* Resizing or changing viewport mid-drag rebases the drag anchor so a stationary move never jumps. */
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 124, 1045) && b.value == D(100));
    im_scroll_bar_layout(&b, (im_rect){D(100), D(50), D(112), D(450)}, IM_ONE);
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 124, 1046) && b.value == D(100));
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 150, 1047) && b.value > D(100));
    im_fixed held_val = b.value;
    CHECK(im_scroll_bar_set_range(&b, 0, D(300), D(200)));
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 150, 1048) && b.value == held_val);
    im_input_event other = {.kind = IM_INPUT_POINTER_MOVE, .dev_x = D(106), .dev_y = D(200), .pointer_id = 8};
    CHECK(!im_scroll_bar_on_event(&b, &other, IM_ONE, 1050) && b.value == held_val);
    CHECK(send(&b, IM_INPUT_POINTER_UP, 106, 91, 1060) && !im_scroll_bar_is_dragging(&b));
    made(&b, true);
    im_scroll_bar_set_rtl(&b, true);
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 280, 56, 1000) && im_scroll_bar_is_dragging(&b));
    CHECK(send(&b, IM_INPUT_POINTER_MOVE, 236, 56, 1010) && b.value == D(100));
    CHECK(send(&b, IM_INPUT_POINTER_UP, 236, 56, 1020));
    CHECK(send(&b, IM_INPUT_POINTER_DOWN, 105, 56, 1100) && b.value == D(110) && im_scroll_bar_step(&b, 1600) && b.value == D(120));
    (void)send(&b, IM_INPUT_POINTER_UP, 105, 56, 1610);
    /* A finger takes the thumb from 14 beside the bar, a mouse does not. */
    made(&b, false);
    im_input_event finger = {.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(88), .dev_y = D(80)};
    CHECK(!send(&b, IM_INPUT_POINTER_DOWN, 88, 80, 2000) && im_scroll_bar_on_event(&b, &finger, IM_ONE, 2000));
    CHECK(im_scroll_bar_is_dragging(&b));
    finger.kind = IM_INPUT_POINTER_UP;
    CHECK(im_scroll_bar_on_event(&b, &finger, IM_ONE, 2010) && !b.over && in_state(&b, 2, "Collapsed"));
    return 0;
}

static int automation(void) {
    im_peer_tree own, *tree = &own;
    im_scroll_bar b;
    made(&b, false);
    im_peer_id id = 0, again = 0;
    CHECK(im_peer_tree_init(tree, heap) == IM_PEER_OK && im_scroll_bar_create_peer(&b, tree, IM_PEER_NONE, &id) == IM_PEER_OK);
    CHECK(im_scroll_bar_create_peer(&b, tree, IM_PEER_NONE, &again) == IM_PEER_OK && again == id);
    CHECK(im_scroll_bar_create_peer(NULL, tree, IM_PEER_NONE, &id) == IM_PEER_ERR_INVALID);
    im_peer_info info;
    CHECK(im_peer_get_info(tree, id, &info) == IM_PEER_OK && info.role == IM_ROLE_SCROLLBAR);
    im_peer_range_info range;
    CHECK(im_peer_range_get(tree, id, &range) == IM_PEER_OK && im_number_compare(range.maximum, im_number_make(300, 0)) == 0 && im_number_compare(range.small_change, im_number_make(10, 0)) == 0 &&
          im_number_compare(range.large_change, im_number_make(100, 0)) == 0 && !range.is_read_only);
    CHECK(im_peer_range_set_value(tree, id, im_number_make(75, 0)) == IM_PEER_OK && b.value == D(75) && told == 1);
    CHECK(im_peer_range_set_value(tree, id, im_number_make(301, 0)) != IM_PEER_OK && b.value == D(75));
    /* What WinUI's own tree holds under the bar: a button at each end, the track on both sides of the thumb, and the thumb. */
    static const char *const said[5] = {"Vertical Small Decrease", "Vertical Large Decrease", "Vertical Thumb",
                                        "Vertical Large Increase", "Vertical Small Increase"};
    im_peer_id parts[8];
    uint32_t count = 0;
    CHECK(im_peer_get_children(tree, id, parts, 8, &count) == IM_PEER_OK && count == 5);
    for (int i = 0; i < 5; ++i) {
        char name[40];
        size_t len;
        im_rect r;
        CHECK(im_peer_compute_name(tree, parts[i], name, sizeof(name), &len) == IM_PEER_OK && !strcmp(name, said[i]));
        CHECK(im_peer_get_info(tree, parts[i], &info) == IM_PEER_OK && info.role == (i == 2 ? IM_ROLE_THUMB : IM_ROLE_BUTTON));
        CHECK(info.state_flags == (IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_ENABLED));
        CHECK(im_scroll_bar_part_rect(&b, (im_scroll_bar_part)(i + 1), &r) && info.bounds.top == r.top && info.bounds.bottom == r.bottom);
        CHECK(im_peer_supports_pattern(tree, parts[i], IM_PAT_INVOKE) == (i != 2));
    }
    static const int moved[5] = {-10, -100, 0, 100, 10};
    for (int i = 0; i < 5; ++i) {
        im_scroll_bar_set_value(&b, D(150));
        CHECK((im_peer_invoke(tree, parts[i]) == IM_PEER_OK) == (i != 2) && b.value == D(150 + moved[i]));
        im_rect r;
        CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &r) && im_peer_get_info(tree, parts[2], &info) == IM_PEER_OK &&
              info.bounds.top == r.top);
    }
    im_scroll_bar_set_value(&b, D(75));
    im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_TOUCH_INDICATOR, 0);
    for (int i = 0; i < 5; ++i)
        CHECK(im_peer_get_info(tree, parts[i], &info) == IM_PEER_OK && !(info.state_flags & IM_PEER_STATE_CONTROL_ELEMENT));
    im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_MOUSE_INDICATOR, 0);
    CHECK(im_scroll_bar_set_range(&b, 0, 0, D(100)));
    for (int i = 0; i < 5; ++i)
        CHECK(im_peer_get_info(tree, parts[i], &info) == IM_PEER_OK &&
              !(info.state_flags & IM_PEER_STATE_CONTROL_ELEMENT) == (i == 2)); /* nothing to scroll: no thumb */
    CHECK(im_scroll_bar_set_range(&b, 0, D(300), D(100)));
    im_scroll_bar_set_value(&b, D(75));
    im_scroll_bar_set_enabled(&b, false, 0);
    for (int i = 0; i < 5; ++i)
        CHECK(im_peer_get_info(tree, parts[i], &info) == IM_PEER_OK && !(info.effective_state_flags & IM_PEER_STATE_ENABLED));
    CHECK(im_peer_invoke(tree, parts[0]) != IM_PEER_OK && im_peer_invoke(tree, parts[3]) != IM_PEER_OK && b.value == D(75));
    CHECK(im_peer_range_set_value(tree, id, im_number_make(10, 0)) != IM_PEER_OK && b.value == D(75));
    im_scroll_bar_destroy(&b);
    CHECK(im_peer_get_info(tree, id, &info) != IM_PEER_OK && !b.peer_tree);
    CHECK(im_peer_get_info(tree, parts[4], &info) != IM_PEER_OK);
    im_scroll_bar_destroy(&b);
    im_peer_tree_destroy(tree);
    return 0;
}

/* WinUI's arrows at 400 percent: 8 wide, 6 long, 5 from the end of the bar, and their tips point away from its middle. */
static int arrows(void) {
    for (int lying = 0; lying < 2; ++lying) {
        im_scroll_bar b;
        made(&b, lying != 0);
        im_scroll_bar_layout(&b, lying ? (im_rect){0, 0, D(200), D(12)} : (im_rect){0, 0, D(12), D(200)}, 4 * IM_ONE);
        im_scroll_bar_set_value(&b, D(150));
        im_scroll_bar_set_always_show(&b, true, 0);
        static uint32_t square[800 * 800];
        for (size_t i = 0; i < 800 * 800; ++i) square[i] = 0xFFFFFFFFu;
        im_surface s = {.pixels = square, .width = 800, .height = 800, .stride = 800, .scale = 4 * IM_ONE, .palette = light};
        CHECK(im_scroll_bar_draw(&b, &s, heap, 2000));
        for (int end = 0; end < 2; ++end) {
            int first = -1, last_row = -1, widest = 0, at_widest = 0, all = 0, base = 0, lean = 0;
            for (int i = 10; i < 48; ++i) { /* below the round end of the track */
                int along = end ? 799 - i : i, ink = 0;
                for (int near = 0; near < 48; ++near) {
                    int x = lying ? along : near, y = lying ? near : along;
                    uint32_t track = lying ? square[24 * 800 + 100] : square[100 * 800 + 24];
                    if (near < 6 || near >= 42 || square[y * 800 + x] == track) continue;
                    ++ink;
                    lean += near < 24 ? -1 : 1;
                }
                if (!ink) continue;
                if (first < 0) first = i;
                last_row = i;
                all += ink;
                base = ink;
                if (ink > widest) { widest = ink; at_widest = i; }
            }
            CHECK(first == 20 && last_row == 43 && widest >= 31 && widest <= 32 && at_widest > 36);
            CHECK(base < widest && lean == 0); /* both corners are round */
            CHECK(all > 514 && all < 514 + 48); /* its area in WinUI is 32.1 units, and its edge pixels are partly covered */
        }
        im_scroll_bar_destroy(&b);
    }
    /* Pressed arrow scales down only after 16 ms, or immediately under reduced motion. */
    {
        static uint32_t square[200 * 200];
        im_scroll_bar b;
        made(&b, false);
        im_scroll_bar_layout(&b, (im_rect){0, 0, D(12), D(160)}, IM_ONE);
        im_scroll_bar_set_always_show(&b, true, 0);
        im_surface s = {.pixels = square, .width = 200, .height = 200, .stride = 200, .scale = IM_ONE, .palette = light};
        int counts[4];
        for (int step = 0; step < 4; ++step) {
            for (size_t i = 0; i < 200 * 200; ++i) square[i] = 0xFFFFFFFFu;
            if (step == 0) CHECK(send(&b, IM_INPUT_POINTER_DOWN, 6, 6, 1000));
            if (step == 3) {
                im_scroll_bar_set_reduced_motion(&b, true, 2000);
                CHECK(send(&b, IM_INPUT_POINTER_UP, 6, 6, 2001));
                CHECK(send(&b, IM_INPUT_POINTER_DOWN, 6, 6, 2002));
            }
            uint32_t t = step == 0 ? 1000u : step == 1 ? 1015u : step == 2 ? 1016u : 2002u;
            CHECK(im_scroll_bar_draw(&b, &s, heap, t));
            uint32_t track = square[80 * 200 + 6];
            int ink = 0;
            for (int y = 0; y < 12; ++y)
                for (int x = 0; x < 12; ++x)
                    if (square[y * 200 + x] != track && square[y * 200 + x] != 0xFFFFFFFFu) ++ink;
            counts[step] = ink;
        }
        CHECK(counts[0] > 0 && counts[0] == counts[1]);
        CHECK(counts[2] > 0 && counts[2] < counts[0]);
        CHECK(counts[3] == counts[2]);
        im_scroll_bar_destroy(&b);
    }
    return 0;
}

static int contrast_track_and_thumb(void) {
    static uint32_t square[200 * 200];
    im_palette hc = {.theme = IM_CONTRAST};
    for (int i = 0; i < IM_SLOT_COUNT; ++i) hc.slot[i] = 0xFF000000u;
    hc.slot[IM_SLOT_COLOR_BUTTON_TEXT] = 0xFFFFFFFFu;
    hc.slot[IM_SLOT_COLOR_WINDOW] = 0xFF000000u;
    /* HighContrast Expanded track draws a 1 px border; Light Expanded does not. */
    {
        im_scroll_bar b;
        im_scroll_bar_init(&b, &hc, false);
        im_scroll_bar_set_range(&b, 0, D(300), D(100));
        im_scroll_bar_set_value(&b, D(100));
        im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_MOUSE_INDICATOR, 0);
        im_scroll_bar_layout(&b, (im_rect){0, 0, D(12), D(160)}, IM_ONE);
        im_scroll_bar_set_always_show(&b, true, 0);
        for (size_t i = 0; i < 200 * 200; ++i) square[i] = 0xFF202020u;
        im_surface s = {.pixels = square, .width = 200, .height = 200, .stride = 200, .scale = IM_ONE, .palette = hc};
        CHECK(im_scroll_bar_draw(&b, &s, heap, 2000));
        CHECK((square[80 * 200 + 0] & 0xFFu) > 0x80u && (square[80 * 200 + 11] & 0xFFu) > 0x80u);
        im_scroll_bar_destroy(&b);

        im_palette lt = light;
        for (int i = 0; i < IM_SLOT_COUNT; ++i) lt.slot[i] = 0xFF404040u;
        im_scroll_bar_init(&b, &lt, false);
        im_scroll_bar_set_range(&b, 0, D(300), D(100));
        im_scroll_bar_set_value(&b, D(100));
        im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_MOUSE_INDICATOR, 0);
        im_scroll_bar_layout(&b, (im_rect){0, 0, D(12), D(160)}, IM_ONE);
        im_scroll_bar_set_always_show(&b, true, 0);
        for (size_t i = 0; i < 200 * 200; ++i) square[i] = 0xFFFFFFFFu;
        s.palette = lt;
        CHECK(im_scroll_bar_draw(&b, &s, heap, 2000));
        CHECK(square[80 * 200 + 0] == square[80 * 200 + 1] && square[80 * 200 + 11] == square[80 * 200 + 10]);
        im_scroll_bar_destroy(&b);
    }
    /* Without a track the program's own ground is seen beside the thumb, and thumb and arrows stay as they are. A contrast theme keeps it. */
    for (int contrast = 0; contrast < 2; ++contrast) {
        static uint32_t with[200 * 200];
        im_scroll_bar b;
        im_scroll_bar_init(&b, contrast ? &hc : &light, false);
        im_scroll_bar_set_range(&b, 0, D(300), D(100));
        im_scroll_bar_set_value(&b, D(100));
        im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_MOUSE_INDICATOR, 0);
        im_scroll_bar_layout(&b, (im_rect){0, 0, D(12), D(160)}, IM_ONE);
        im_scroll_bar_set_always_show(&b, true, 0);
        im_surface s = {.pixels = with, .width = 200, .height = 200, .stride = 200, .scale = IM_ONE, .palette = contrast ? hc : light};
        for (size_t i = 0; i < 200 * 200; ++i) with[i] = square[i] = 0xFF30A0C0u;
        CHECK(im_scroll_bar_draw(&b, &s, heap, 2000));
        s.pixels = square;
        im_scroll_bar_set_clear_track(&b, true);
        CHECK(im_scroll_bar_draw(&b, &s, heap, 2000));
        im_rect r;
        CHECK(im_scroll_bar_thumb_ink(&b, 2000, &r));
        const int thumb = ((r.top + r.bottom) / 2 >> 16) * 200 + ((r.left + r.right) / 2 >> 16);
        int arrow = 0, ground = 0;
        for (int y = 0; y < 160; ++y)
            for (int x = 0; x < 12; ++x) {
                const uint32_t here = square[y * 200 + x];
                if (here == 0xFF30A0C0u) ++ground;
                else if (y < 12) ++arrow;
            }
        if (contrast) CHECK(!memcmp(with, square, sizeof with));
        else CHECK(with[24 * 200 + 1] != 0xFF30A0C0u && ground > 12 * 160 / 3 && arrow > 0 && square[thumb] != 0xFF30A0C0u);
        /* A press beside the thumb still goes on by a page. */
        const im_fixed before = b.value;
        CHECK(send(&b, IM_INPUT_POINTER_DOWN, 6, 140, 3000) && b.value > before);
        im_scroll_bar_destroy(&b);
    }
    /* HighContrast Collapsed thumb (2 px wide) uses elliptical rx=1, ry=3 corners. */
    {
        im_scroll_bar b;
        im_scroll_bar_init(&b, &hc, false);
        im_scroll_bar_set_range(&b, 0, D(300), D(100));
        im_scroll_bar_set_value(&b, D(100));
        im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_MOUSE_INDICATOR, 0);
        im_scroll_bar_layout(&b, (im_rect){0, 0, D(12), D(200)}, IM_ONE);
        im_rect r;
        CHECK(im_scroll_bar_thumb_ink(&b, 0, &r));
        int top = r.top >> 16, left = r.left >> 16;
        for (size_t i = 0; i < 200 * 200; ++i) square[i] = 0xFF000000u;
        im_surface s = {.pixels = square, .width = 200, .height = 200, .stride = 200, .scale = IM_ONE, .palette = hc};
        CHECK(im_scroll_bar_draw(&b, &s, heap, 0));
        unsigned row1 = square[(top + 1) * 200 + left] & 0xFFu;
        CHECK(row1 > 0u && row1 < 255u);
        im_scroll_bar_destroy(&b);
    }
    return 0;
}

/* A listener that destroys the bar. Its memory is then filled, so that a write to it shows; a read of it goes wrong by itself. */
static im_scroll_bar *doomed;
static int endings, wait_for;

static void end_it(void) {
    if (!doomed || wait_for-- > 0) return;
    im_scroll_bar *b = doomed;
    doomed = NULL;
    ++endings;
    im_scroll_bar_destroy(b);
    memset(b, 0xA5, sizeof(*b));
}

static void end_when_scrolled(im_scroll_bar *bar, im_fixed value, IM_CONTEXT void *ctx) {
    (void)bar;
    (void)value;
    (void)ctx;
    end_it();
}

static void end_when_told(im_peer_tree *tree, const im_peer_event *ev, IM_CONTEXT void *ctx) {
    (void)tree;
    (void)ev;
    (void)ctx;
    end_it();
}

static bool untouched(const im_scroll_bar *b) {
    for (size_t i = 0; i < sizeof(*b); ++i)
        if (((const unsigned char *)b)[i] != 0xA5) return false;
    return true;
}

/* Every way that moves the bar or tells of it, ended by the application's own listener and by each event of the automation peers. */
static int listeners(void) {
    enum { ARROW, REPEAT, TRACK, DRAG, SET_RANGE, SET_VALUE, LAYOUT, MODE, DISABLE, MIRROR, AUTOMATION_VALUE, AUTOMATION_PRESS, WAYS };
    for (int way = 0; way < WAYS; ++way) {
        int ended = 0;
        for (int event = -1; event < 40; ++event) {
            im_peer_tree tree;
            im_peer_id id, parts[8];
            uint32_t count = 0;
            uint64_t listener;
            im_scroll_bar b;
            made(&b, false);
            CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK && im_scroll_bar_create_peer(&b, &tree, IM_PEER_NONE, &id) == IM_PEER_OK);
            CHECK(im_peer_get_children(&tree, id, parts, 8, &count) == IM_PEER_OK && count == 5);
            (void)im_scroll_bar_set_value(&b, D(100));
            if (way == REPEAT) send(&b, IM_INPUT_POINTER_DOWN, 106, 244, 1000);
            if (way == DRAG) send(&b, IM_INPUT_POINTER_DOWN, 106, 130, 1000);
            endings = 0;
            wait_for = event;
            doomed = &b;
            if (event < 0) b.scrolled = end_when_scrolled;
            else CHECK(im_peer_add_listener(&tree, end_when_told, NULL, &listener) == IM_PEER_OK);
            im_peer_result said = IM_PEER_OK;
            switch (way) {
            case ARROW: CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 244, 1000)); break;
            case REPEAT: CHECK(im_scroll_bar_step(&b, 1500) == !endings); break;
            case TRACK: CHECK(send(&b, IM_INPUT_POINTER_DOWN, 106, 230, 1000)); break;
            case DRAG: CHECK(send(&b, IM_INPUT_POINTER_MOVE, 106, 140, 1010)); break;
            case SET_RANGE: CHECK(im_scroll_bar_set_range(&b, 0, D(90), D(100))); break;
            case SET_VALUE: CHECK(im_scroll_bar_set_value(&b, D(200))); break;
            case LAYOUT: im_scroll_bar_layout(&b, (im_rect){D(100), D(50), D(112), D(350)}, IM_ONE); break;
            case MODE: im_scroll_bar_set_mode(&b, IM_SCROLL_BAR_TOUCH_INDICATOR, 0); break;
            case DISABLE: im_scroll_bar_set_enabled(&b, false, 0); break;
            case MIRROR: im_scroll_bar_set_rtl(&b, true); break;
            case AUTOMATION_VALUE: said = im_peer_range_set_value(&tree, id, im_number_make(200, 0)); break;
            case AUTOMATION_PRESS: said = im_peer_invoke(&tree, parts[4]); break;
            }
            doomed = NULL;
            if (endings) {
                CHECK(untouched(&b));
                CHECK(way < AUTOMATION_VALUE || said == IM_PEER_ERR_REMOVED);
                ++ended;
            } else {
                CHECK(said == IM_PEER_OK && !b.ended && b.moved_by == IM_SCROLL_BAR_NOTHING);
                im_scroll_bar_destroy(&b);
            }
            im_peer_tree_destroy(&tree);
        }
        printf("way %d ended %d times\n", way, ended);
        CHECK(ended || way == MODE || way == MIRROR);
    }
    return 0;
}

/* The bar is ended by each event that tells of its peers as they are made: the one who made it hears that it is gone. */
static int born(void) {
    int ended = 0;
    for (int event = 0; event < 40; ++event) {
        im_peer_tree tree;
        im_peer_id root, id = IM_PEER_NONE;
        uint32_t count = 0;
        uint64_t listener;
        im_scroll_bar b;
        made(&b, false);
        const im_peer_desc window = {.role = IM_ROLE_WINDOW, .class_name = "W"};
        CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK && im_peer_create(&tree, IM_PEER_NONE, &window, &root) == IM_PEER_OK);
        CHECK(im_peer_add_listener(&tree, end_when_told, NULL, &listener) == IM_PEER_OK);
        endings = 0;
        wait_for = event;
        doomed = &b;
        const im_peer_result said = im_scroll_bar_create_peer(&b, &tree, root, &id);
        doomed = NULL;
        CHECK(im_peer_get_children(&tree, root, NULL, 0, &count) == IM_PEER_OK || endings);
        if (endings) {
            CHECK(untouched(&b) && said == IM_PEER_ERR_REMOVED && !id && !count);
            ++ended;
        } else {
            CHECK(said == IM_PEER_OK && id && !b.ended);
            im_scroll_bar_destroy(&b);
        }
        im_peer_tree_destroy(&tree);
    }
    printf("while it was made: ended %d times\n", ended);
    CHECK(ended > 5); /* itself, and each of its five parts */
    return 0;
}

/* Which button moved the bar is known while the listener runs, and only then. */
static im_scroll_bar_part heard_part;
static void hear_part(im_scroll_bar *bar, im_fixed value, IM_CONTEXT void *ctx) {
    (void)value;
    (void)ctx;
    heard_part = bar->moved_by;
}

static int movers(void) {
    im_scroll_bar b;
    made(&b, false);
    b.scrolled = hear_part;
    send(&b, IM_INPUT_POINTER_DOWN, 106, 244, 0);
    CHECK(heard_part == IM_SCROLL_BAR_SMALL_INCREASE && !b.moved_by);
    send(&b, IM_INPUT_POINTER_UP, 106, 244, 0);
    send(&b, IM_INPUT_POINTER_DOWN, 106, 230, 0);
    CHECK(heard_part == IM_SCROLL_BAR_LARGE_INCREASE && !b.moved_by);
    send(&b, IM_INPUT_POINTER_UP, 106, 230, 0);
    im_rect thumb;
    CHECK(im_scroll_bar_part_rect(&b, IM_SCROLL_BAR_THUMB, &thumb));
    const double y = (thumb.top + thumb.bottom) / 2 / 65536.0;
    send(&b, IM_INPUT_POINTER_DOWN, 106, y, 0);
    send(&b, IM_INPUT_POINTER_MOVE, 106, y - 10, 0);
    CHECK(heard_part == IM_SCROLL_BAR_NOTHING);
    im_scroll_bar_destroy(&b);
    return 0;
}

/* What each example of the page has to be, by the order in which it shows them. */
static const struct {
    const char *common, *indicator, *conscious;
    im_scroll_bar_mode mode;
    bool full;  /* its thumb is the grown one, 6 across, and not the line of 2 */
    bool still; /* it comes without an animation */
} wanted[7] = {
    {"Normal", "MouseIndicator", "Collapsed", IM_SCROLL_BAR_MOUSE_INDICATOR, false, false},
    {"Normal", "MouseIndicator", "Expanded", IM_SCROLL_BAR_MOUSE_INDICATOR, true, false},
    {"Normal", "TouchIndicator", "Collapsed", IM_SCROLL_BAR_TOUCH_INDICATOR, false, false},
    {"Normal", "NoIndicator", "Collapsed", IM_SCROLL_BAR_NO_INDICATOR, false, false},
    {"Disabled", "MouseIndicator", "Collapsed", IM_SCROLL_BAR_MOUSE_INDICATOR, false, false},
    {"Normal", "MouseIndicator", "ExpandedWithoutAnimation", IM_SCROLL_BAR_MOUSE_INDICATOR, true, true},
    {"Normal", "MouseIndicator", "CollapsedWithoutAnimation", IM_SCROLL_BAR_MOUSE_INDICATOR, false, true},
};
static im_surface *shown_on;
static bool mirrored;
static int asked_for[7]; /* which state stands in for which: a wrong picture has to be refused */
static size_t ink_of[7];

#define WANT(x) do { if (!(x)) { if (!quiet) fprintf(stderr, "example %d %d %d: %s\n", state, place, lying, #x); return false; } } while (0)
static bool quiet;

static bool as_wanted(const im_scroll_bar *b, int state, int place, bool lying) {
    const int as = asked_for[state];
    WANT(in_state(b, 0, wanted[as].common) && in_state(b, 1, wanted[as].indicator) && in_state(b, 2, wanted[as].conscious));
    WANT(b->mode == wanted[as].mode && b->reduced_motion == wanted[as].still && b->horizontal == lying && b->flow_rtl == mirrored);
    WANT(b->value == D(150 * place) && b->is_enabled == (strcmp(wanted[as].common, "Disabled") != 0));
    im_rect ink = {0}, thumb;
    const bool seen = im_scroll_bar_thumb_ink(b, 1000u, &ink);
    const im_fixed across = lying ? ink.bottom - ink.top : ink.right - ink.left;
    if (wanted[as].mode == IM_SCROLL_BAR_MOUSE_INDICATOR) WANT(seen && across == (wanted[as].full ? D(6) : D(2)));
    /* The thumb stands at the beginning, in the middle or at the end; from the right where it lies and is mirrored. */
    WANT(im_scroll_bar_part_rect(b, IM_SCROLL_BAR_THUMB, &thumb));
    const im_fixed before = lying ? thumb.left - b->bounds.left : thumb.top - b->bounds.top;
    const im_fixed after = lying ? b->bounds.right - thumb.right : b->bounds.bottom - thumb.bottom;
    const int stands = before == after ? 1 : before < after ? 0 : 2;
    WANT(stands == (lying && mirrored ? 2 - place : place));
    /* What is painted in its place: nothing for the hidden one, nor for the disabled one, whose thumb WinUI fades out. */
    size_t ink_here = 0;
    for (int y = b->bounds.top >> 15; y < b->bounds.bottom >> 15; ++y)
        for (int x = b->bounds.left >> 15; x < b->bounds.right >> 15; ++x) ink_here += shown_on->pixels[y * shown_on->stride + x] != 0xFF808080u;
    WANT((ink_here == 0) == (wanted[as].mode == IM_SCROLL_BAR_NO_INDICATOR || !strcmp(wanted[as].common, "Disabled")));
    ink_of[state] += ink_here;
    /* A copy is clicked where the mirrored arrow is, and touched beside the bar: it moves that way, or not at all. */
    im_scroll_bar copy = *b;
    im_rect arrow;
    const bool works = b->is_enabled && wanted[as].mode == IM_SCROLL_BAR_MOUSE_INDICATOR;
    WANT(im_scroll_bar_part_rect(&copy, IM_SCROLL_BAR_SMALL_INCREASE, &arrow));
    if (lying) WANT((arrow.left == b->bounds.left) == mirrored);
    (void)im_scroll_bar_set_value(&copy, D(100));
    const double x = (arrow.left + arrow.right) / 2 / 65536.0, y = (arrow.top + arrow.bottom) / 2 / 65536.0;
    WANT(send(&copy, IM_INPUT_POINTER_DOWN, x, y, 0) == works && (copy.value > D(100)) == works);
    im_scroll_bar_set_enabled(&copy, false, 0u);
    copy = *b;
    (void)im_scroll_bar_set_value(&copy, D(100));
    const im_input_event finger = {.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(lying ? x : x - 14), .dev_y = D(lying ? y - 14 : y)};
    WANT(im_scroll_bar_on_event(&copy, &finger, IM_ONE, 0) == works && (copy.value > D(100)) == works);
    return true;
}

/* The page is refused as soon as any one of its states is another one than it says. */
static int substitutes(im_surface *s, const im_palette *p) {
    quiet = true;
    for (int state = 0; state < 7; ++state)
        for (int other = 0; other < 7; ++other) {
            if (other == state) continue;
            asked_for[state] = other;
            for (size_t i = 0; i < sizeof(canvas) / 4; ++i) canvas[i] = 0xFF808080u;
            CHECK(gallery_page_scroll_bar(p, s, heap, mirrored, as_wanted) == 0);
            asked_for[state] = state;
        }
    quiet = false;
    return 0;
}

static int page(void) {
    for (int state = 0; state < 7; ++state) asked_for[state] = state;
    for (int theme = 0; theme < 3; ++theme) {
        for (int rtl = 0; rtl < 2; ++rtl) {
            im_palette p = {.theme = (im_theme)theme};
            for (int i = 0; i < IM_SLOT_COUNT; ++i) p.slot[i] = 0xFF000000u | (uint32_t)(0x203040 + i * 0x0B0503);
            im_surface s = {.pixels = canvas, .width = 1320, .height = 520, .stride = 1320, .scale = 2 * IM_ONE, .palette = p};
            for (size_t i = 0; i < sizeof(canvas) / 4; ++i) canvas[i] = 0xFF808080u;
            shown_on = &s;
            mirrored = rtl != 0;
            memset(ink_of, 0, sizeof(ink_of));
            CHECK(gallery_page_scroll_bar(&p, &s, heap, mirrored, as_wanted) == 42);
            CHECK(ink_of[1] > ink_of[0] && ink_of[5] > ink_of[6]); /* a grown bar covers more than one at rest */
            if (substitutes(&s, &p)) return 1;
        }
    }
    return 0;
}

int main(void) {
    im_scroll_bar_init(NULL, NULL, false);
    im_scroll_bar_destroy(NULL);
    CHECK(!strcmp(im_template_scroll_bar(), im_templates[IM_TEMPLATE_SCROLL_BAR].key));
    return ratios() || places() || growing() || pressing() || dragging() || automation() || arrows() ||
           contrast_track_and_thumb() || listeners() || born() || movers() || page();
}
