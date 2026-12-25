/* The ScrollView control on the kit's engine: states over time, input, painting and the automation peer. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ui/controls/scroll_view.h"
#include "ui/resources.h"
#include "ui/template.h"
#include "ui/tree.h"

#define U(n) ((im_fixed)((n) * IM_ONE))

static int bad;
static void check(int ok, const char *what, int line) {
    if (ok) return;
    printf("line %d: %s\n", line, what);
    bad++;
}
#define CHECK(x) check(!!(x), #x, __LINE__)

static im_scroll_view one, two;
static im_palette palette;

static im_scroll_view *fresh(im_scroll_view *v, int w, int h) {
    im_scroll_view_init(v, &palette);
    im_scroll_view_layout(v, (im_rect){U(10), U(20), U(210), U(120)}, U(w), U(h), 0u);
    return v;
}

static im_input_event event(im_input_event_kind kind, im_pointer_device device, int x, int y, uint32_t now) {
    return (im_input_event){.kind = kind, .device = device, .pointer_id = device == IM_DEVICE_MOUSE ? 0u : 7u, .dev_x = U(x), .dev_y = U(y),
                            .timestamp_ms = now};
}

static bool send(im_scroll_view *v, im_input_event_kind kind, im_pointer_device device, int x, int y, uint32_t now) {
    im_input_event e = event(kind, device, x, y, now);
    return im_scroll_view_on_event(v, &e, IM_ONE);
}

static bool key(im_scroll_view *v, int vk, uint32_t now) {
    im_input_event e = {.kind = IM_INPUT_KEY_DOWN, .key = vk, .timestamp_ms = now};
    return im_scroll_view_on_event(v, &e, IM_ONE);
}

static void settle(im_scroll_view *v, uint32_t from) {
    for (uint32_t t = from; t < from + 6000u; t += 16u) (void)im_scroll_view_step(v, t);
}

static void test_bars_come_and_go(void) {
    im_scroll_view *v = fresh(&one, 200, 1000);
    CHECK(im_scroll_view_indicator(v, 0u) == IM_SCROLL_INDICATOR_NONE);
    CHECK(!send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 1000u));
    CHECK(im_scroll_view_indicator(v, 1000u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_step(v, 2900u));
    CHECK(im_scroll_view_indicator(v, 2999u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_indicator(v, 3000u) == IM_SCROLL_INDICATOR_NONE);
    CHECK(!im_scroll_view_step(v, 3100u));
    /* A second move begins the two seconds again. */
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 5000u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 51, 50, 6500u);
    CHECK(im_scroll_view_indicator(v, 8400u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_indicator(v, 8500u) == IM_SCROLL_INDICATOR_NONE);
    /* Over the bar they stay for good. Two seconds after the last move beside it they begin to leave, which takes two more. */
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 50, 10000u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 51, 10016u);
    CHECK(im_scroll_view_indicator(v, 58000u) == IM_SCROLL_INDICATOR_MOUSE);
    (void)send(v, IM_INPUT_POINTER_LEAVE, IM_DEVICE_MOUSE, 0, 0, 58000u);
    CHECK(im_scroll_view_step(v, 59999u) && v->hiding);
    CHECK(im_scroll_view_step(v, 60000u) && !v->hiding);
    CHECK(im_scroll_view_indicator(v, 61999u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_indicator(v, 62000u) == IM_SCROLL_INDICATOR_NONE);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 50, 62100u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 51, 62116u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 62200u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 51, 50, 63000u);
    CHECK(im_scroll_view_step(v, 64999u) && v->hiding);
    CHECK(im_scroll_view_step(v, 65000u) && !v->hiding);
    CHECK(im_scroll_view_indicator(v, 66999u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_indicator(v, 67000u) == IM_SCROLL_INDICATOR_NONE);
    /* Back on the bar in time they stay again. */
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 50, 67100u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 67200u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 50, 68000u);
    CHECK(!im_scroll_view_step(v, 69900u));
    CHECK(im_scroll_view_indicator(v, 69900u) == IM_SCROLL_INDICATOR_MOUSE);
    /* A view that is turned off lets them go, whoever is over one. */
    im_scroll_view_set_enabled(v, false, 70000u);
    CHECK(im_scroll_view_indicator(v, 71999u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_indicator(v, 72000u) == IM_SCROLL_INDICATOR_NONE);
    /* A pointer that leaves the view begins the two seconds again, and one that was never there shows nothing. */
    v = fresh(&one, 200, 1000);
    (void)send(v, IM_INPUT_POINTER_LEAVE, IM_DEVICE_MOUSE, 0, 0, 500u);
    CHECK(im_scroll_view_indicator(v, 500u) == IM_SCROLL_INDICATOR_NONE);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 1000u);
    (void)send(v, IM_INPUT_POINTER_LEAVE, IM_DEVICE_MOUSE, 0, 0, 2000u);
    CHECK(im_scroll_view_indicator(v, 3999u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(im_scroll_view_indicator(v, 4000u) == IM_SCROLL_INDICATOR_NONE);
    /* A bar that is dragged keeps them, wherever the pointer goes. */
    im_scroll_view_drag_bar(v, true, 70000u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 70100u);
    CHECK(im_scroll_view_indicator(v, 90000u) == IM_SCROLL_INDICATOR_MOUSE);
    im_scroll_view_drag_bar(v, false, 90000u);
    CHECK(im_scroll_view_indicator(v, 92000u) == IM_SCROLL_INDICATOR_NONE);
}

static void test_bars_of_a_user_who_has_other_settings(void) {
    im_scroll_view *v = fresh(&one, 200, 1000);
    im_scroll_view_set_auto_hide(v, false, 0u);
    CHECK(im_scroll_view_indicator(v, 100000u) == IM_SCROLL_INDICATOR_MOUSE);
    (void)send(v, IM_INPUT_POINTER_LEAVE, IM_DEVICE_MOUSE, 0, 0, 100000u);
    CHECK(im_scroll_view_indicator(v, 200000u) == IM_SCROLL_INDICATOR_MOUSE);
    im_scroll_view_set_auto_hide(v, true, 200000u);
    CHECK(im_scroll_view_indicator(v, 202000u) == IM_SCROLL_INDICATOR_NONE);

    v = fresh(&one, 200, 1000);
    im_scroll_view_set_reduced_motion(v, true);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 1000u);
    CHECK(im_scroll_view_step(v, 2999u));
    CHECK(im_scroll_view_indicator(v, 2999u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(!im_scroll_view_step(v, 3000u));
    CHECK(im_scroll_view_indicator(v, 3000u) == IM_SCROLL_INDICATOR_NONE);
    CHECK(im_scroll_view_scroll_to(v, 0, U(300), IM_SCROLLER_ANIMATE, 4000u));
    CHECK(v->scroller.axis[1].offset == U(300));
}

static void test_no_bars_without_need(void) {
    im_scroll_view *v = fresh(&one, 200, 100);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 1000u);
    CHECK(im_scroll_view_indicator(v, 1000u) == IM_SCROLL_INDICATOR_NONE);
    CHECK(im_scroll_view_bar_rect(v, 1).right == 0);
    v->bar_visibility[1] = IM_SCROLL_BAR_VISIBLE;
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 1000u);
    CHECK(im_scroll_view_indicator(v, 1000u) == IM_SCROLL_INDICATOR_MOUSE);
    v = fresh(&one, 900, 900);
    im_rect down = im_scroll_view_bar_rect(v, 1), across = im_scroll_view_bar_rect(v, 0);
    CHECK(down.left == U(197) && down.top == U(21) && down.right == U(209) && down.bottom == U(105));
    CHECK(across.left == U(11) && across.top == U(107) && across.right == U(195) && across.bottom == U(119));
    im_scroll_view_set_rtl(v, true);
    down = im_scroll_view_bar_rect(v, 1), across = im_scroll_view_bar_rect(v, 0);
    CHECK(down.left == U(11) && down.right == U(23) && across.left == U(25) && across.right == U(209));
    v->bar_visibility[0] = IM_SCROLL_BAR_HIDDEN;
    CHECK(im_scroll_view_bar_rect(v, 1).bottom == U(119));
    /* What a bar covers is not taken from the content. */
    CHECK(im_scroll_view_viewport(v).right == U(210) && im_scroll_view_viewport(v).bottom == U(120));
}

static im_fixed square(im_scroll_view *v, uint32_t now) {
    return im_engine_states_sample_fixed(&v->sm, "PART_ScrollBarsSeparator", "Opacity", now, 0);
}

static void test_the_square_between_the_bars(void) {
    im_scroll_view *v = fresh(&one, 900, 900);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 1000u);
    CHECK(square(v, 1900u) == 0);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 50, 2000u);
    CHECK(square(v, 2400u) == 0);
    CHECK(square(v, 2450u) > U(0.4) && square(v, 2450u) < U(0.6));
    CHECK(square(v, 2500u) == IM_ONE);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 50, 50, 5000u);
    CHECK(square(v, 7000u) == IM_ONE);
    CHECK(square(v, 7100u) == 0);
}

/* A move that finds no bars only shows them, wherever it is: the next one can be over a bar. */
static void test_the_first_move_onto_a_bar(void) {
    im_scroll_view *v = fresh(&one, 900, 900);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 50, 1000u);
    CHECK(im_scroll_view_indicator(v, 1000u) == IM_SCROLL_INDICATOR_MOUSE);
    CHECK(square(v, 1900u) == 0);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 205, 52, 2000u);
    CHECK(square(v, 2500u) == IM_ONE);
}

/* The bars of whatever was used last: a finger that rests shows them again before it moves, and a key shows the thin ones. */
static void test_whose_bars_show(void) {
    im_scroll_view *v = fresh(&one, 200, 5000);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 100, 50, 1000u);
    settle(v, 1010u);
    CHECK(im_scroll_view_indicator(v, 9000u) == IM_SCROLL_INDICATOR_NONE);
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 100, 9000u);
    CHECK(im_scroll_view_indicator(v, 9000u) == IM_SCROLL_INDICATOR_MOUSE);
    v = fresh(&one, 200, 5000);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 100, 50, 1000u);
    settle(v, 1010u);
    CHECK(im_scroll_view_on_event(v, &(im_input_event){.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN, .timestamp_ms = 9000u}, IM_ONE));
    CHECK(im_scroll_view_indicator(v, 9000u) == IM_SCROLL_INDICATOR_TOUCH);
}

static void test_a_finger(void) {
    im_scroll_view *v = fresh(&one, 200, 5000);
    CHECK(!send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 5, 5, 900u));
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 100, 1000u);
    for (int i = 1; i <= 8; i++) (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 100, 100 - i * 10, 1000u + (uint32_t)i * 16u);
    CHECK(v->scroller.axis[1].offset == U(72)); /* the first 8 only show that it is a movement */
    CHECK(im_scroll_view_indicator(v, 1128u) == IM_SCROLL_INDICATOR_TOUCH);
    CHECK(send(v, IM_INPUT_POINTER_UP, IM_DEVICE_TOUCH, 100, 20, 1140u));
    CHECK(im_scroll_view_step(v, 1200u));
    CHECK(v->scroller.axis[1].offset > U(90));
    /* A finger on moving content holds it. */
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 60, 1210u);
    im_fixed held = v->scroller.axis[1].offset;
    settle(v, 1220u);
    CHECK(v->scroller.axis[1].offset == held);
    CHECK(im_scroll_view_indicator(v, 7300u) == IM_SCROLL_INDICATOR_NONE);
    /* A pen that touches does the same, and shows the bars of a mouse until it takes the content along. */
    v = fresh(&one, 200, 5000);
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_PEN, 100, 100, 1000u);
    CHECK(im_scroll_view_indicator(v, 1010u) == IM_SCROLL_INDICATOR_MOUSE);
    for (uint32_t i = 0; i < 3; i++) {
        (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_PEN, 100, 60 - (int)i, 1016u + i * 16u);
        CHECK(v->scroller.axis[1].offset == U(32 + (int)i));
        CHECK(im_scroll_view_indicator(v, 1016u + i * 16u) == IM_SCROLL_INDICATOR_TOUCH);
    }
}

/* Contacts that do not end by being lifted over the view, and what comes after them. */
static void test_a_contact_that_ends_otherwise(void) {
    const im_pointer_device devices[2] = {IM_DEVICE_TOUCH, IM_DEVICE_PEN};
    for (int d = 0; d < 2; d++) {
        im_pointer_device device = devices[d];
        im_scroll_view *v = fresh(&one, 200, 5000);
        /* Windows takes the contact away: the content stays where it is, without a throw. */
        (void)send(v, IM_INPUT_POINTER_DOWN, device, 100, 100, 1000u);
        for (int i = 1; i <= 4; i++) (void)send(v, IM_INPUT_POINTER_MOVE, device, 100, 100 - i * 10, 1000u + (uint32_t)i * 16u);
        (void)send(v, IM_INPUT_POINTER_CANCEL, device, 100, 60, 1070u);
        CHECK(!v->scroller.dragging);
        settle(v, 1080u);
        CHECK(v->scroller.axis[1].offset == U(32));
        CHECK(!send(v, IM_INPUT_POINTER_MOVE, device, 100, 20, 8000u) && v->scroller.axis[1].offset == U(32));
        /* The next contact moves it again, also outside the view, and is let go there. */
        (void)send(v, IM_INPUT_POINTER_DOWN, device, 100, 100, 9000u);
        (void)send(v, IM_INPUT_POINTER_MOVE, device, 100, -60, 9200u);
        CHECK(v->scroller.axis[1].offset == U(32 + 152));
        (void)send(v, IM_INPUT_POINTER_MOVE, device, 100, -60, 9500u);
        CHECK(send(v, IM_INPUT_POINTER_UP, device, 100, -60, 9500u));
        settle(v, 9510u);
        CHECK(v->scroller.axis[1].offset == U(32 + 152));
        /* A view that is turned off while it is held lets go. */
        (void)send(v, IM_INPUT_POINTER_DOWN, device, 100, 100, 20000u);
        (void)send(v, IM_INPUT_POINTER_MOVE, device, 100, 60, 20020u);
        im_fixed held = v->scroller.axis[1].offset;
        im_scroll_view_set_enabled(v, false, 20030u);
        CHECK(!v->scroller.dragging);
        CHECK(!send(v, IM_INPUT_POINTER_MOVE, device, 100, 20, 20040u) && v->scroller.axis[1].offset == held);
        im_scroll_view_set_enabled(v, true, 20050u);
        CHECK(!send(v, IM_INPUT_POINTER_MOVE, device, 100, 0, 20060u) && v->scroller.axis[1].offset == held);
    }
    /* Its side button and its eraser change nothing: ScrollPresenter.cpp gives every contact of a pen to the movement, whatever is held. */
    for (uint32_t flags = 0; flags < 8u; flags++) {
        im_scroll_view *held = fresh(&one, 200, 5000);
        const im_input_event_kind kinds[2] = {IM_INPUT_POINTER_DOWN, IM_INPUT_POINTER_MOVE};
        for (int i = 0; i < 2; i++) {
            im_input_event e = event(kinds[i], IM_DEVICE_PEN, 100, 100 - i * 40, 1000u + (uint32_t)i * 16u);
            e.pointer_valid_mask |= IM_POINTER_HAS_PEN_FLAGS;
            e.pen_flags = flags | IM_PEN_FLAG_IN_CONTACT;
            (void)im_scroll_view_on_event(held, &e, IM_ONE);
        }
        CHECK(held->scroller.axis[1].offset == U(32));
    }
    /* A pen above the view moves nothing and shows the bars, until it goes. */
    im_scroll_view *v = fresh(&one, 200, 5000);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_PEN, 100, 60, 1000u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_PEN, 100, 30, 1016u);
    CHECK(v->scroller.axis[1].offset == 0 && im_scroll_view_indicator(v, 1016u) == IM_SCROLL_INDICATOR_MOUSE);
    (void)send(v, IM_INPUT_POINTER_LEAVE, IM_DEVICE_PEN, 0, 0, 1100u);
    CHECK(im_scroll_view_indicator(v, 3101u) == IM_SCROLL_INDICATOR_NONE);
}

/* Any program can send any number: the view stays within its content and the arithmetic within its types. */
static void test_any_number(void) {
    static const int32_t ends[] = {INT32_MIN, INT32_MIN + 1, -65536, -1, 0, 1, 120, 65535, INT32_MAX - 1, INT32_MAX};
    uint32_t seed = 12345u;
#define NEXT() (seed = seed * 1664525u + 1013904223u, seed >> 8)
#define ANY() (NEXT() % 3u ? ends[NEXT() % 10u] : (int32_t)(NEXT() ^ (NEXT() << 16)))
    im_scroll_view *outer = fresh(&two, 200, 1000), *v = fresh(&one, 200, 300);
    v->scroller.outer = &outer->scroller;
    for (int turn = 0; turn < 60000; turn++) {
        uint32_t now = NEXT() % 4u ? (uint32_t)turn * 16u + 0xFFFFF000u : (uint32_t)ANY();
        im_input_event e = {.kind = (im_input_event_kind)(NEXT() % 14u), .device = (im_pointer_device)(NEXT() % 3u), .pointer_id = NEXT() % 4u, .dev_x = ANY(),
                            .dev_y = ANY(), .wheel_dx = ANY(), .wheel_dy = ANY(), .key = 0x21 + (int32_t)(NEXT() % 8u), .mods = NEXT() % 4u, .timestamp_ms = now};
        if (NEXT() % 2u) { e.dev_x = U(20 + (int)(NEXT() % 180u)); e.dev_y = U(30 + (int)(NEXT() % 80u)); }
        switch (NEXT() % 8u) {
        case 0: im_scroll_view_layout(v, (im_rect){ANY(), ANY(), ANY(), ANY()}, ANY(), ANY(), now); break;
        case 1: im_scroll_view_layout(v, (im_rect){U(10), U(20), U(210), U(120)}, U(200 + (int)(NEXT() % 900u)), U(NEXT() % 32000u), now); break;
        case 2: (void)im_scroll_view_scroll_to(v, ANY(), ANY(), NEXT() & 1u, now); break;
        case 3: (void)im_scroll_view_zoom_to(v, ANY(), ANY(), ANY(), NEXT() & 1u, now); break;
        case 4: (void)im_scroll_view_bring_into_view(v, (im_rect){ANY(), ANY(), ANY(), ANY()},
                                                     &(im_scroller_view_options){ANY(), ANY(), ANY(), ANY(), NEXT() & 1u, NEXT() & 1u}, now); break;
        case 5: (void)im_scroll_view_scroll_by(v, ANY(), ANY(), NEXT() & 1u, now); break;
        default: v->scroller.zoom_enabled = NEXT() & 1u; (void)im_scroll_view_on_event(v, &e, NEXT() % 3u ? IM_ONE : ANY()); break;
        }
        (void)im_scroll_view_step(v, now + NEXT() % 300u);
        for (int i = 0; i < 2; i++) {
            const im_scroller_axis *a = &v->scroller.axis[i];
            const im_fixed most = im_scroller_max(&v->scroller, i);
            const int64_t over = a->motion == IM_SCROLLER_BACK || a->motion == IM_SCROLLER_REST ? a->viewport : 0; /* of a finger and a throw */
            if (a->offset < -over || a->offset > most + over) { printf("turn %d, direction %d: %d of %d\n", turn, i, a->offset, im_scroller_max(&v->scroller, i)); bad++; return; }
        }
        if (v->scroller.zoom < IM_SCROLLER_MIN_ZOOM || v->scroller.zoom > IM_SCROLLER_MAX_ZOOM) { printf("turn %d: zoom %d\n", turn, v->scroller.zoom); bad++; return; }
    }
#undef ANY
#undef NEXT
}

static void test_wheel_and_keys(void) {
    im_scroll_view *outer = fresh(&two, 200, 1000), *v = fresh(&one, 200, 300);
    v->scroller.outer = &outer->scroller;
    im_input_event e = event(IM_INPUT_POINTER_WHEEL, IM_DEVICE_MOUSE, 50, 50, 1000u);
    e.wheel_dy = -120;
    CHECK(im_scroll_view_on_event(v, &e, IM_ONE));
    CHECK(im_scroll_view_indicator(v, 1000u) == IM_SCROLL_INDICATOR_MOUSE);
    settle(v, 1000u);
    CHECK(v->scroller.axis[1].offset == IM_SCROLLER_WHEEL_NOTCH && outer->scroller.axis[1].offset == 0);
    e.dev_x = U(400);
    CHECK(!im_scroll_view_on_event(v, &e, IM_ONE));
    CHECK(im_scroll_view_on_event(v, &(im_input_event){.kind = IM_INPUT_POINTER_WHEEL, .dev_x = U(100), .dev_y = U(100), .wheel_dy = -120,
                                                       .timestamp_ms = 9000u}, U(2)));
    CHECK(key(v, 0x23, 20000u));
    settle(v, 20000u);
    CHECK(v->scroller.axis[1].offset == U(200));
    CHECK(!key(v, 0x22, 30000u));
    CHECK(!key(v, IM_VK_TAB, 30000u));
    CHECK(key(v, 0x24, 30000u));
    settle(v, 30000u);
    CHECK(v->scroller.axis[1].offset == 0);
    im_scroll_view_set_enabled(v, false, 40000u);
    CHECK(!key(v, 0x23, 40000u));
    im_scroll_view_set_enabled(v, true, 40000u);
    CHECK(key(v, 0x23, 40000u));
}

static void test_zoom_with_ctrl(void) {
    im_scroll_view *v = fresh(&one, 400, 400);
    v->scroller.zoom_enabled = true;
    im_input_event e = event(IM_INPUT_POINTER_WHEEL, IM_DEVICE_MOUSE, 110, 70, 1000u);
    e.wheel_dy = 120;
    e.mods = IM_INPUT_MOD_CTRL;
    CHECK(im_scroll_view_on_event(v, &e, IM_ONE));
    settle(v, 1000u);
    const im_fixed zoom = v->scroller.zoom;
    CHECK(zoom > IM_ONE);
    /* The content under the pointer, (100, 50) of the viewport, stays there. */
    int64_t at = ((int64_t)v->scroller.axis[0].offset + U(100)) * IM_ONE / zoom;
    CHECK(at > U(99.9) && at < U(100.1));
}

static void test_other_theme_and_density(void) {
    im_scroll_view *v = fresh(&one, 900, 900);
    im_palette other = palette;
    other.theme = IM_THEME_HIGH_CONTRAST;
    CHECK(im_scroll_view_set_palette(v, &other, 0u));
    im_palette now;
    CHECK(im_engine_states_palette(&v->sm, &now) && now.theme == IM_THEME_HIGH_CONTRAST);
    other.theme = (im_theme)(IM_THEME_HIGH_CONTRAST + 1);
    CHECK(!im_scroll_view_set_palette(v, &other, 0u));
    const im_rect place = im_scroll_view_viewport(v), bar = im_scroll_view_bar_rect(v, 1);
    CHECK(im_scroll_view_set_density(v, 1) && v->density == 1 && !im_scroll_view_set_density(v, 2));
    const im_rect place2 = im_scroll_view_viewport(v), bar2 = im_scroll_view_bar_rect(v, 1);
    CHECK(!memcmp(&place, &place2, sizeof place) && !memcmp(&bar, &bar2, sizeof bar));
}

/* What the size of text, the density and the scale of the display change of where the view answers: nothing, in units. */
static void test_what_answers_at_each_scale(void) {
    static const im_fixed scales[] = {IM_ONE, U(1.5), U(2), U(3)};
    for (int d = 0; d < 4; d++)
        for (int text = 0; text < 4; text++)
            for (int density = 0; density < 2; density++) {
                im_scroll_view *v = &one;
                im_scroll_view_init(v, &palette);
                (void)im_scroll_view_set_density(v, density);
                v->text_scale = scales[text];
                im_scroll_view_layout(v, (im_rect){U(10), U(20), U(50), U(60)}, U(40), U(400), 0u); /* 40 by 40, the least for a finger */
                const im_rect place = im_scroll_view_viewport(v);
                CHECK(place.right - place.left == U(40) && place.bottom - place.top == U(40));
                static const int points[][3] = {{10, 20, 1}, {49, 59, 1}, {10, 59, 1}, {49, 20, 1}, {9, 30, 0}, {50, 30, 0}, {30, 19, 0}, {30, 60, 0}};
                for (int p = 0; p < 8; p++) {
                    (void)im_scroll_view_scroll_to(v, 0, 0, 0u, 0u);
                    im_input_event e = event(IM_INPUT_POINTER_WHEEL, IM_DEVICE_MOUSE, 0, 0, 1000u);
                    e.dev_x = (im_fixed)((int64_t)U(points[p][0]) * scales[d] / IM_ONE);
                    e.dev_y = (im_fixed)((int64_t)U(points[p][1]) * scales[d] / IM_ONE);
                    e.wheel_dy = -120;
                    CHECK(im_scroll_view_on_event(v, &e, scales[d]) == (points[p][2] == 1));
                    settle(v, 1000u);
                    CHECK(v->scroller.axis[1].offset == (points[p][2] ? IM_SCROLLER_WHEEL_NOTCH : 0));
                    /* A finger set down at the same place, taken 28 up: 20 beyond the way that makes it a movement. */
                    (void)im_scroll_view_scroll_to(v, 0, 0, 0u, 8000u);
                    e.kind = IM_INPUT_POINTER_DOWN; e.device = IM_DEVICE_TOUCH; e.wheel_dy = 0; e.timestamp_ms = 8000u;
                    (void)im_scroll_view_on_event(v, &e, scales[d]);
                    e.kind = IM_INPUT_POINTER_MOVE; e.dev_y -= (im_fixed)((int64_t)U(28) * scales[d] / IM_ONE); e.timestamp_ms = 8300u;
                    (void)im_scroll_view_on_event(v, &e, scales[d]);
                    im_fixed off = v->scroller.axis[1].offset - (points[p][2] ? U(20) : 0);
                    CHECK(off > -64 && off < 64);
                    e.kind = IM_INPUT_POINTER_CANCEL;
                    (void)im_scroll_view_on_event(v, &e, scales[d]);
                }
            }
}

/* Right to left the offset counts from the right edge of the content, as in WinUI (ScrollPresenter.cpp:1188), while a finger, a wheel
   and the arrows go the same way on the screen as they do otherwise. */
static void test_right_to_left(void) {
    for (int rtl = 0; rtl < 2; rtl++) {
        const im_fixed on = rtl ? -1 : 1;
        im_scroll_view *v = fresh(&one, 900, 900);
        im_scroll_view_set_rtl(v, rtl == 1);
        im_scroll_view_layout(v, (im_rect){U(10), U(20), U(210), U(120)}, U(900), U(900), 0u);
        (void)im_scroll_view_scroll_to(v, U(300), U(300), 0u, 0u);
        im_input_event e = event(IM_INPUT_POINTER_WHEEL, IM_DEVICE_MOUSE, 50, 50, 1000u);
        e.wheel_dx = 120;
        CHECK(im_scroll_view_on_event(v, &e, IM_ONE));
        settle(v, 1000u);
        CHECK(v->scroller.axis[0].offset == U(300) + on * IM_SCROLLER_WHEEL_NOTCH);
        (void)im_scroll_view_scroll_to(v, U(300), U(300), 0u, 5000u);
        CHECK(key(v, 0x27, 6000u));
        settle(v, 6000u);
        CHECK(v->scroller.axis[0].offset == U(300 + on * 30));
        (void)im_scroll_view_scroll_to(v, U(300), U(300), 0u, 9000u);
        (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 60, 9000u);
        (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 72, 60, 9200u);
        CHECK(v->scroller.axis[0].offset == U(300 + on * 20));
        im_fixed left;
        im_scroll_view_origin(v, &left, NULL);
        CHECK(left == U(10) + (rtl ? U(200 - 900) + v->scroller.axis[0].offset : -v->scroller.axis[0].offset));
        (void)send(v, IM_INPUT_POINTER_CANCEL, IM_DEVICE_TOUCH, 72, 60, 9210u);
        const im_rect bar = im_scroll_view_bar_rect(v, 1);
        CHECK(rtl ? bar.left < U(30) : bar.right > U(190));
    }
}

static void *heap_alloc(void *ctx, size_t n) { (void)ctx; return malloc(n); }
static void *heap_realloc(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; return realloc(p, n); }
static void heap_free(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

static const im_allocator heap = {.alloc = heap_alloc, .realloc = heap_realloc, .free = heap_free};

static uint32_t pixels[240 * 160];

static void test_painting(void) {
    im_scroll_view *v = fresh(&one, 900, 900);
    im_surface s = {.pixels = pixels, .width = 240, .height = 160, .stride = 240, .palette = palette, .scale = IM_ONE};
    im_layer_ctx layers;
    CHECK(im_layer_init(&layers, &s, heap, 0u));
    s.layers = &layers;
    v->background_argb = 0xFF102030u;
    (void)im_scroll_view_scroll_to(v, U(100), U(200), 0u, 0u);
    im_fixed x, y;
    im_scroll_view_origin(v, &x, &y);
    CHECK(x == U(-90) && y == U(-180));
    bool clipped = im_scroll_view_begin(v, &s);
    CHECK(clipped);
    CHECK((pixels[70 * 240 + 100] & 0xFFFFFFu) == 0x102030u);
    im_fill_argb(&s, (im_rect){x, y, x + U(900), y + U(900)}, (im_radii){0}, 0xFFABCDEFu);
    im_scroll_view_end(v, &s, clipped, 0u);
    int inside = 0, outside = 0;
    for (int py = 0; py < 160; py++)
        for (int px = 0; px < 240; px++) {
            bool in = px >= 10 && px < 210 && py >= 20 && py < 120;
            if ((pixels[py * 240 + px] & 0xFFFFFFu) == 0xABCDEFu) in ? inside++ : outside++;
        }
    CHECK(outside == 0);
    CHECK(inside > 200 * 100 - 40 && inside < 200 * 100); /* the corners are round */
    CHECK((pixels[20 * 240 + 10] & 0xFFFFFFu) != 0xABCDEFu);
    im_fill_argb(&s, (im_rect){0, 0, U(240), U(160)}, (im_radii){0}, 0xFF000001u);
    CHECK((pixels[0] & 0xFFFFFFu) == 1u); /* the clip is gone again */
    v->content_not_clipped = true;
    CHECK(!im_scroll_view_begin(v, &s));
    im_layer_destroy(&layers);
}

/* Default is the theme of what lies around, and in the end that of the window. In each, all that the view paints of its own is
   the square between the bars, whose brush is transparent in every theme of WinUI (ScrollView_themeresources.xaml:5, :8, :11). */
static void test_each_theme(void) {
    static const im_theme windows[] = {IM_LIGHT, IM_DARK, IM_CONTRAST};
    static const im_requested_theme asked[] = {IM_REQ_THEME_DEFAULT, IM_REQ_THEME_LIGHT, IM_REQ_THEME_DARK};
    static const im_theme wanted[3][3] = {{IM_LIGHT, IM_LIGHT, IM_DARK}, {IM_DARK, IM_LIGHT, IM_DARK}, {IM_CONTRAST, IM_CONTRAST, IM_CONTRAST}};
    for (int w = 0; w < 3; w++)
        for (int a = 0; a < 3; a++) {
            im_palette window = palette, held;
            window.theme = windows[w];
            im_node around = {0}, own = {.parent = &around};
            around.requested_theme = asked[a]; /* own is Default */
            im_palette shown = window;
            shown.theme = im_resources_effective_theme(&own, &window);
            CHECK(shown.theme == wanted[w][a]);
            im_scroll_view *v = fresh(&one, 900, 900);
            (void)im_scroll_view_set_palette(v, &shown, 0u);
            CHECK(im_engine_states_palette(&v->sm, &held) && held.theme == wanted[w][a]);
            (void)im_engine_states_go_to(&v->sm, "ScrollBarsSeparatorExpandedWithoutAnimation", 0u);
            CHECK(square(v, 5000u) == IM_ONE);
            im_surface s = {.pixels = pixels, .width = 240, .height = 160, .stride = 240, .palette = shown, .scale = IM_ONE};
            im_fill_argb(&s, (im_rect){0, 0, U(240), U(160)}, (im_radii){0}, 0xFF405060u);
            CHECK(!im_scroll_view_begin(v, &s)); /* no layers, so no clip */
            im_scroll_view_end(v, &s, false, 5000u);
            int other = 0;
            for (int p = 0; p < 240 * 160; p++) other += (pixels[p] & 0xFFFFFFu) != 0x405060u;
            CHECK(other == 0);
        }
}

static void test_peer(void) {
    im_scroll_view *v = fresh(&one, 200, 500);
    im_peer_tree tree;
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK);
    im_peer_id id = IM_PEER_NONE, again = IM_PEER_NONE;
    CHECK(im_scroll_view_create_peer(v, &tree, IM_PEER_NONE, &id) == IM_PEER_OK);
    CHECK(im_scroll_view_create_peer(v, &tree, IM_PEER_NONE, &again) == IM_PEER_OK && again == id);
    im_peer_info info;
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK);
    CHECK(info.role == IM_ROLE_PANE && info.pattern_mask == IM_PAT_SCROLL && !strcmp(info.inventory_id, IM_SCROLL_VIEW_INVENTORY_ID));
    im_peer_scroll_info at;
    CHECK(im_peer_scroll_get(&tree, id, &at) == IM_PEER_OK);
    CHECK(at.vertically_scrollable && !at.horizontally_scrollable && at.vertical_percent == 0 && at.horizontal_percent == IM_FIXED_AUTO);
    CHECK(at.vertical_view_size == U(20) && at.horizontal_view_size == U(100));
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_NO_AMOUNT, IM_SCROLL_LARGE_INCREMENT) == IM_PEER_OK);
    CHECK(v->scroller.axis[1].offset == U(100));
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_NO_AMOUNT, IM_SCROLL_SMALL_DECREMENT) == IM_PEER_OK);
    CHECK(v->scroller.axis[1].offset == U(84));
    CHECK(im_peer_scroll_set_percent(&tree, id, IM_FIXED_AUTO, U(50)) == IM_PEER_OK);
    CHECK(v->scroller.axis[1].offset == U(200));
    CHECK(im_peer_scroll_get(&tree, id, &at) == IM_PEER_OK && at.vertical_percent == U(50));
    CHECK(im_peer_scroll_set_percent(&tree, id, U(10), IM_FIXED_AUTO) != IM_PEER_OK);
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_SMALL_INCREMENT, IM_SCROLL_NO_AMOUNT) != IM_PEER_OK);
    CHECK(v->scroller.axis[1].offset == U(200));
    /* Both directions at once, and requests that are refused as a whole: nothing moves then. */
    im_scroll_view_layout(v, v->bounds, U(600), U(500), 0u);
    (void)im_scroll_view_scroll_to(v, U(100), U(100), 0u, 0u);
    CHECK(im_peer_scroll_get(&tree, id, &at) == IM_PEER_OK);
    CHECK(at.horizontally_scrollable && at.vertically_scrollable && at.horizontal_percent == U(25) && at.vertical_percent == U(25));
    CHECK(at.horizontal_view_size == (im_fixed)2184533 /* a third */ && at.vertical_view_size == U(20));
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_LARGE_INCREMENT, IM_SCROLL_SMALL_DECREMENT) == IM_PEER_OK);
    CHECK(v->scroller.axis[0].offset == U(300) && v->scroller.axis[1].offset == U(84));
    CHECK(im_peer_scroll_set_percent(&tree, id, U(100), 0) == IM_PEER_OK);
    CHECK(v->scroller.axis[0].offset == U(400) && v->scroller.axis[1].offset == 0);
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_LARGE_INCREMENT, IM_SCROLL_LARGE_DECREMENT) == IM_PEER_OK); /* at both ends already */
    CHECK(v->scroller.axis[0].offset == U(400) && v->scroller.axis[1].offset == 0);
    static const im_fixed wrong[][2] = {{U(50), U(101)}, {U(-1), U(50)}, {U(50), INT32_MAX}, {INT32_MIN + 1, IM_FIXED_AUTO}, {U(100) + 1, IM_FIXED_AUTO}};
    for (int i = 0; i < 5; i++) {
        CHECK(im_peer_scroll_set_percent(&tree, id, wrong[i][0], wrong[i][1]) != IM_PEER_OK);
        CHECK(v->scroller.axis[0].offset == U(400) && v->scroller.axis[1].offset == 0);
    }
    im_scroll_view_layout(v, v->bounds, U(200), U(500), 0u); /* the content is no wider than the view now */
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_SMALL_INCREMENT, IM_SCROLL_LARGE_INCREMENT) != IM_PEER_OK);
    CHECK(im_peer_scroll_set_percent(&tree, id, U(50), U(50)) != IM_PEER_OK);
    CHECK(v->scroller.axis[0].offset == 0 && v->scroller.axis[1].offset == 0);
    im_scroll_view_set_enabled(v, false, 0u);
    /* A real ScrollView that is turned off is still moved by a screen reader: what is in it can be read. */
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_NO_AMOUNT, IM_SCROLL_LARGE_INCREMENT) == IM_PEER_OK && v->scroller.axis[1].offset == U(100));
    CHECK(im_peer_scroll_set_percent(&tree, id, IM_FIXED_AUTO, U(50)) == IM_PEER_OK && v->scroller.axis[1].offset == U(200));
    im_scroll_view_destroy(v);
    CHECK(!im_peer_is_alive(&tree, id));
    im_peer_tree_destroy(&tree);
}

/* Two fingers that end up far outside of the view that they began in, on both sides. */
static void test_two_fingers_far_away(void) {
    static const int32_t far[] = {INT32_MIN, INT32_MIN + 40 * IM_ONE, INT32_MAX - 40 * IM_ONE, INT32_MAX};
    for (int a = 0; a < 4; a++)
        for (int b = 0; b < 4; b++) {
            im_scroll_view *v = fresh(&one, 900, 900);
            v->scroller.zoom_enabled = true;
            im_input_event e = event(IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 60, 1000u);
            (void)im_scroll_view_on_event(v, &e, IM_ONE);
            e.pointer_id = 8u;
            e.dev_x = U(140);
            (void)im_scroll_view_on_event(v, &e, IM_ONE);
            e.kind = IM_INPUT_POINTER_MOVE;
            for (uint32_t i = 0; i < 4u; i++) {
                e.pointer_id = 7u + i % 2u;
                e.dev_x = e.dev_y = i % 2u ? far[a] : far[b];
                e.timestamp_ms += 16u;
                (void)im_scroll_view_on_event(v, &e, IM_ONE);
            }
            CHECK(v->scroller.zoom >= IM_SCROLLER_MIN_ZOOM && v->scroller.zoom <= IM_SCROLLER_MAX_ZOOM);
        }
}

/* A fast finger that rests, moves on by a hair and lifts throws nothing: what it did before it rested is over. */
static void test_a_finger_that_rests(void) {
    im_scroll_view *v = fresh(&one, 200, 2000);
    (void)im_scroll_view_scroll_to(v, 0, U(500), 0u, 0u);
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 110, 1000u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 100, 90, 1010u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 100, 70, 1020u);
    (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 100, 69, 1320u);
    const im_fixed lifted = v->scroller.axis[1].offset;
    (void)send(v, IM_INPUT_POINTER_UP, IM_DEVICE_TOUCH, 100, 69, 1330u);
    settle(v, 1330u);
    CHECK(v->scroller.axis[1].offset - lifted < U(2));
}

/* A view that is turned off is not moved by what a view in it leaves over, and lets go of a view around it that it pulled along. */
static void test_views_that_are_off(void) {
    im_scroll_view *outer = fresh(&two, 200, 1000), *v = fresh(&one, 200, 300);
    v->scroller.outer = &outer->scroller;
    (void)im_scroll_view_scroll_to(v, 0, U(200), 0u, 0u);
    im_scroll_view_set_enabled(outer, false, 0u);
    im_input_event wheel = event(IM_INPUT_POINTER_WHEEL, IM_DEVICE_MOUSE, 100, 60, 1000u);
    wheel.wheel_dy = -120;
    CHECK(!im_scroll_view_on_event(v, &wheel, IM_ONE));
    settle(outer, 1000u);
    CHECK(outer->scroller.axis[1].offset == 0);
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 110, 9000u);
    for (uint32_t i = 1; i < 6u; i++) (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 100, 110 - 12 * (int)i, 9000u + 10u * i);
    (void)send(v, IM_INPUT_POINTER_UP, IM_DEVICE_TOUCH, 100, 50, 9060u);
    settle(outer, 9060u);
    CHECK(outer->scroller.axis[1].offset == 0 && !outer->scroller.dragging);
    im_scroll_view_set_enabled(outer, true, 20000u);
    (void)send(v, IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 100, 110, 20000u);
    for (uint32_t i = 1; i < 6u; i++) (void)send(v, IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 100, 110 - 12 * (int)i, 20000u + 10u * i);
    CHECK(outer->scroller.axis[1].offset > 0 && outer->scroller.dragging);
    im_scroll_view_set_enabled(v, false, 20060u);
    CHECK(!outer->scroller.dragging && !v->scroller.dragging && outer->scroller.rail < 0);
}

/* A program that goes past the snap points for once leaves them in force for the next time. A screen reader always does. */
static void test_past_the_points(void) {
    im_scroll_view *v = fresh(&one, 200, 2000);
    const im_scroller_snap rows = {NULL, 0, 0, U(100), 0, U(1900), IM_SCROLLER_ALIGN_NEAR, 0};
    im_scroller_set_snap(&v->scroller, IM_SCROLLER_Y, &rows);
    (void)im_scroll_view_scroll_to(v, 0, U(1130), IM_SCROLLER_ANIMATE | IM_SCROLLER_PAST_POINTS, 0u);
    settle(v, 0u);
    CHECK(v->scroller.axis[1].offset == U(1130));
    (void)im_scroll_view_scroll_by(v, 0, U(5), IM_SCROLLER_PAST_POINTS, 7000u);
    CHECK(v->scroller.axis[1].offset == U(1135));
    (void)im_scroll_view_scroll_to(v, 0, U(1130), IM_SCROLLER_ANIMATE, 8000u);
    settle(v, 8000u);
    CHECK(v->scroller.axis[1].offset == U(1100));
    im_peer_tree tree;
    im_peer_id id = IM_PEER_NONE;
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK && im_scroll_view_create_peer(v, &tree, IM_PEER_NONE, &id) == IM_PEER_OK);
    CHECK(im_peer_scroll_set_percent(&tree, id, IM_FIXED_AUTO, U(1)) == IM_PEER_OK && v->scroller.axis[1].offset == U(19));
    CHECK(im_peer_scroll(&tree, id, IM_SCROLL_NO_AMOUNT, IM_SCROLL_SMALL_INCREMENT) == IM_PEER_OK && v->scroller.axis[1].offset == U(35));
    im_scroll_view_destroy(v);
    im_peer_tree_destroy(&tree);
}

/* The user turns animations off while the view moves: the next frame shows the end of the movement. */
static void test_motion_that_is_turned_off_on_the_way(void) {
    for (int how = 0; how < 4; how++) {
        im_scroll_view *v = fresh(&one, 900, 2000);
        im_input_event wheel = event(IM_INPUT_POINTER_WHEEL, IM_DEVICE_MOUSE, 100, 60, 1000u);
        wheel.wheel_dy = -120;
        if (how == 0) (void)im_scroll_view_on_event(v, &wheel, IM_ONE);
        else if (how == 1) (void)im_scroll_view_zoom_to(v, U(2), 0, 0, IM_SCROLLER_ANIMATE, 1000u);
        else if (how == 2) (void)im_scroll_view_scroll_to(v, 0, U(700), IM_SCROLLER_ANIMATE, 1000u);
        else { im_scroller_drag_start(&v->scroller, 1000u); im_scroller_drag_end(&v->scroller, 0, U(-1000), 1000u); }
        const im_fixed goes = v->scroller.axis[1].to;
        (void)im_scroll_view_step(v, 1050u);
        CHECK(v->scroller.zooming || v->scroller.axis[1].motion != IM_SCROLLER_REST);
        im_scroll_view_set_reduced_motion(v, true);
        (void)im_scroll_view_step(v, 1066u);
        CHECK(!v->scroller.zooming && v->scroller.axis[1].motion == IM_SCROLLER_REST);
        CHECK(how == 1 ? v->scroller.zoom == U(2) : goes > 0 && v->scroller.axis[1].offset == goes);
    }
}

bool gallery_page_scroll_view(im_surface *s, im_rect bounds, im_fixed width, im_fixed height, const im_fixed view[3], uint32_t frame_argb,
                              uint32_t board_argb, const char *state, bool rtl, bool (*inspect)(im_scroll_view *));

/* In the gallery only a view whose content may go outside of it shows any there. */
static void test_the_gallery_page(void) {
    static const char *const states[] = {"ContentClipped", "ContentNotClipped"};
    for (int i = 0; i < 2; i++) {
        im_surface s = {.pixels = pixels, .width = 240, .height = 160, .stride = 240, .palette = palette, .scale = IM_ONE};
        im_layer_ctx layers;
        CHECK(im_layer_init(&layers, &s, heap, 0u));
        s.layers = &layers;
        im_fill_argb(&s, (im_rect){0, 0, U(240), U(160)}, (im_radii){0}, 0xFF405060u);
        CHECK(gallery_page_scroll_view(&s, (im_rect){U(20), U(20), U(120), U(80)}, U(400), U(300), (const im_fixed[3]){0, 0, IM_ONE}, 0xFFC04010u,
                                       0xFF2060A0u, states[i], false, NULL));
        CHECK((pixels[50 * 240 + 70] & 0xFFFFFFu) == 0x2060A0u);
        CHECK((pixels[120 * 240 + 200] & 0xFFFFFFu) == (i ? 0x2060A0u : 0x405060u));
        /* The edge of the board, 12 wide, is at the side where reading begins. */
        for (int rtl = 0; rtl < 2; rtl++) {
            CHECK(gallery_page_scroll_view(&s, (im_rect){U(20), U(20), U(120), U(80)}, U(400), U(300), (const im_fixed[3]){U(4), 0, IM_ONE},
                                           0xFFC04010u, 0xFF2060A0u, "ContentClipped", rtl == 1, NULL));
            CHECK((pixels[50 * 240 + 26] & 0xFFFFFFu) == (rtl ? 0x2060A0u : 0xC04010u));
            CHECK((pixels[50 * 240 + 29] & 0xFFFFFFu) == 0x2060A0u);
            CHECK((pixels[50 * 240 + 113] & 0xFFFFFFu) == (rtl ? 0xC04010u : 0x2060A0u));
            CHECK((pixels[50 * 240 + 110] & 0xFFFFFFu) == 0x2060A0u);
        }
        im_layer_destroy(&layers);
    }
}

static void test_states_are_of_the_template(void) {
    const im_template *t = NULL;
    for (int i = 0; i < IM_TEMPLATE_COUNT; i++)
        if (im_templates[i].key && !strcmp(im_templates[i].key, im_template_scroll_view())) t = &im_templates[i];
    CHECK(t != NULL);
    char names[] = IM_SCROLL_VIEW_STATES;
    for (char *name = strtok(names, ","); name; name = strtok(NULL, ",")) {
        im_scroll_view *v = fresh(&one, 900, 900);

        bool known = im_engine_states_go_to(&v->sm, name, 0u);
        CHECK(known || !strcmp(name, "NoIndicator") || !strcmp(name, "ScrollBarsSeparatorCollapsed") || !strcmp(name, "ContentClipped"));

    }
    CHECK(!im_engine_states_go_to(&one.sm, "MouseIndicatorFull", 0u)); /* of ScrollViewer only */
}

int main(void) {
    im_appearance look;
    im_appearance_defaults(&look);
    palette = look.palette;
    test_bars_come_and_go();
    test_bars_of_a_user_who_has_other_settings();
    test_no_bars_without_need();
    test_the_square_between_the_bars();
    test_the_first_move_onto_a_bar();
    test_whose_bars_show();
    test_a_finger();
    test_a_contact_that_ends_otherwise();
    test_any_number();
    test_wheel_and_keys();
    test_zoom_with_ctrl();
    test_other_theme_and_density();
    test_what_answers_at_each_scale();
    test_right_to_left();
    test_painting();
    test_each_theme();
    test_peer();
    test_two_fingers_far_away();
    test_a_finger_that_rests();
    test_views_that_are_off();
    test_past_the_points();
    test_motion_that_is_turned_off_on_the_way();
    test_the_gallery_page();
    test_states_are_of_the_template();
    fresh(&one, 200, 1000);
    CHECK(im_scroll_view_activate(&one) == 1 && one.scroller.axis[1].offset == U(100));
    puts(bad ? "FAIL" : "PASS");
    return bad != 0;
}
