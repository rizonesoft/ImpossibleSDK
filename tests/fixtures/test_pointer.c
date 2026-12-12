/* D07 T01 s4: Windows pointer receiver (touch, pen, high-res wheel/touchpad) and portable gesture/inertia tests. */
#include <impossible/pointer.h>
#include <impossible/win_host.h>
#include <impossible/window.h>
#include "../../src/window_state.h"
#include "gesture.h"
#include "input.h"
#include "layout.h"
#include "tree.h"
#include <windows.h>

#define WM_POINTERUPDATE_T         0x0245u
#define WM_POINTERDOWN_T           0x0246u
#define WM_POINTERUP_T             0x0247u
#define WM_POINTERCAPTURECHANGED_T 0x024Cu
#define WM_POINTERWHEEL_T          0x024Eu
#define WM_POINTERHWHEEL_T         0x024Fu

static void *raw_alloc(void *ctx, size_t n) {
    (void)ctx;
    return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n ? n : 1u);
}

static void *raw_realloc(void *ctx, void *p, size_t old_n, size_t new_n) {
    (void)ctx;
    (void)old_n;
    if (!p) return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, new_n ? new_n : 1u);
    return HeapReAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, p, new_n ? new_n : 1u);
}

static void raw_free(void *ctx, void *p, size_t n) {
    (void)ctx;
    (void)n;
    if (p) HeapFree(GetProcessHeap(), 0, p);
}

static void put_s(const char *s) {
    DWORD n = 0;
    while (s[n]) n++;
    DWORD wr = 0;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), s, n, &wr, NULL);
}

static void put_i64(int64_t v) {
    char buf[32];
    int i = 0;
    if (v < 0) {
        put_s("-");
        v = -v;
    }
    if (v == 0) {
        put_s("0");
        return;
    }
    while (v > 0 && i < 31) {
        buf[i++] = (char)('0' + (v % 10));
        v /= 10;
    }
    while (i > 0) {
        char c[2] = { buf[--i], 0 };
        put_s(c);
    }
}

/* Mock pointer query seam for deterministic touch, pen, and timestamp replay. */
typedef struct mock_ptr_table {
    im_win_pointer_sample samples[8];
    int count;
    uint32_t clock_ms;
} mock_ptr_table;

static bool mock_query_ptr(void *user, uint32_t pointer_id, im_win_pointer_sample *out) {
    mock_ptr_table *t = (mock_ptr_table *)user;
    for (int i = 0; i < t->count; i++) {
        if (t->samples[i].pointer_id == pointer_id) {
            *out = t->samples[i];
            return true;
        }
    }
    return false;
}

static bool mock_s2c(void *user, void *hwnd, int32_t *x, int32_t *y) {
    (void)user;
    (void)hwnd;
    (void)x;
    (void)y;
    return true;
}

static uint32_t mock_now(void *user) {
    return ((mock_ptr_table *)user)->clock_ms;
}

typedef struct win_rec {
    im_event events[32];
    int count;
    int mouse_events;
} win_rec;

static void dummy_paint(im_window *w, im_canvas *c) {
    (void)w;
    (void)c;
}

static bool rec_win_event(im_window *w, const im_event *ev) {
    win_rec *r = (win_rec *)w->user;
    if (ev->kind == IM_POINTER_DOWN || ev->kind == IM_POINTER_UP || ev->kind == IM_POINTER_MOVE) {
        r->mouse_events++;
    }
    if (r->count < 32) r->events[r->count++] = *ev;
    return false;
}

static void dummy_popup_paint(im_popup_handle p, void *user, im_canvas *c) {
    (void)p;
    (void)user;
    (void)c;
}

static bool rec_popup_event(im_popup_handle p, void *user, const im_event *ev) {
    (void)p;
    win_rec *r = (win_rec *)user;
    if (ev->kind == IM_POINTER_DOWN || ev->kind == IM_POINTER_UP || ev->kind == IM_POINTER_MOVE) {
        r->mouse_events++;
    }
    if (r->count < 32) r->events[r->count++] = *ev;
    return false;
}

typedef struct pen_ctrl_ctx {
    int seen;
    im_input_event last;
} pen_ctrl_ctx;

static bool pen_ctrl_handler(im_routed_event *ev, void *ctx) {
    pen_ctrl_ctx *pc = (pen_ctrl_ctx *)ctx;
    if (ev->current_target == ev->original_target) {
        pc->seen++;
        pc->last = ev->input;
    }
    return false;
}

typedef struct gest_log {
    im_gesture_event items[32];
    int count;
} gest_log;

static void on_gest(const im_gesture_event *ev, void *ctx) {
    gest_log *g = (gest_log *)ctx;
    if (g->count < 32) g->items[g->count++] = *ev;
}

static int run_probe_inertia(void) {
    /* Print 10 instants (0..900 ms) of free-scroll inertia and over-scroll bounce for live WinUI comparison. */
    const uint32_t times[10] = { 0u, 50u, 100u, 150u, 200u, 300u, 400u, 500u, 700u, 900u };
    im_scroll_inertia free_in;
    im_scroll_inertia_start(&free_in, 0, 1200 * IM_ONE, 0, 2000 * IM_ONE, 0u);
    put_s("FREE");
    for (int i = 0; i < 10; i++) {
        put_s(" ");
        put_i64(im_scroll_inertia_eval_at(&free_in, times[i]));
    }
    put_s("\n");

    im_scroll_inertia bounce_in;
    im_scroll_inertia_start(&bounce_in, 1950 * IM_ONE, 1500 * IM_ONE, 0, 2000 * IM_ONE, 0u);
    put_s("BOUNCE");
    for (int i = 0; i < 10; i++) {
        put_s(" ");
        put_i64(im_scroll_inertia_eval_at(&bounce_in, times[i]));
    }
    put_s("\n");
    return 0;
}

int im_main(void) {
    if (im_has_argument(L"--probe-inertia")) {
        return run_probe_inertia();
    }

    im_allocator alloc = { .alloc = raw_alloc, .realloc = raw_realloc, .free = raw_free };

    /* 1. Windows pointer receiver through BOTH im_window and im_popup WndProcs:
          two-finger touch, planted pen (id, pressure, tilt, eraser), partial pen degradation,
          high-res wheel/touchpad, and zero duplicate mouse synthesis. */
    mock_ptr_table tbl = { .clock_ms = 1000u };
    tbl.samples[0] = (im_win_pointer_sample){
        .kind = IM_POINTER_KIND_TOUCH, .pointer_id = 101u, .screen_x = 40, .screen_y = 40,
        .timestamp_ms = 1100u, .valid_mask = IM_POINTER_HAS_PRESSURE, .pressure = 512u, .in_contact = true,
    };
    tbl.samples[1] = (im_win_pointer_sample){
        .kind = IM_POINTER_KIND_TOUCH, .pointer_id = 102u, .screen_x = 80, .screen_y = 40,
        .timestamp_ms = 1110u, .valid_mask = IM_POINTER_HAS_PRESSURE, .pressure = 480u, .in_contact = true,
    };
    tbl.samples[2] = (im_win_pointer_sample){
        .kind = IM_POINTER_KIND_PEN, .pointer_id = 201u, .screen_x = 50, .screen_y = 50,
        .timestamp_ms = 1200u,
        .valid_mask = IM_POINTER_HAS_PRESSURE | IM_POINTER_HAS_TILT_X | IM_POINTER_HAS_TILT_Y | IM_POINTER_HAS_PEN_FLAGS,
        .pressure = 768u, .tilt_x = -35, .tilt_y = 42,
        .pen_flags = IM_PEN_FLAG_ERASER | IM_PEN_FLAG_INVERTED | IM_PEN_FLAG_IN_CONTACT,
        .in_contact = true,
    };
    tbl.samples[3] = (im_win_pointer_sample){
        .kind = IM_POINTER_KIND_PEN, .pointer_id = 202u, .screen_x = 55, .screen_y = 55,
        .timestamp_ms = 1250u,
        .valid_mask = IM_POINTER_HAS_PEN_FLAGS, /* pressure/tilt unavailable */
        .pressure = 999u, .tilt_x = 50, .tilt_y = 50,
        .pen_flags = IM_PEN_FLAG_BARREL | IM_PEN_FLAG_IN_CONTACT,
        .in_contact = true,
    };
    tbl.count = 4;

    im_win_pointer_ops pops = {
        .query_pointer = mock_query_ptr,
        .screen_to_client = mock_s2c,
        .now_ms = mock_now,
        .user = &tbl,
    };
    im_win_set_pointer_ops(&pops);

    win_rec wrec = { 0 }, prec = { 0 };
    im_window win = { .title = L"PtrWin", .width = 240, .height = 180, .user = &wrec, .paint = dummy_paint, .event = rec_win_event };
    if (!im_window_open(&win, false)) { im_win_set_pointer_ops(NULL); return 1; }
    im_popup_config pcfg = {
        .anchor = { 10, 10, 20, 20 }, .width_dip = 120, .height_dip = 90,
        .placement = IM_POPUP_EDGE_BELOW, .anchor_is_client_dip = true,
        .user = &prec, .paint = dummy_popup_paint, .event = rec_popup_event,
    };
    im_popup_handle pop = im_popup_open(&win, &pcfg);
    if (!im_popup_is_open(pop)) { im_window_close(&win); im_win_set_pointer_ops(NULL); return 2; }

    /* Two-finger touch on top-level window. */
    if (SendMessageW(win.state->native, WM_POINTERDOWN_T, MAKEWPARAM(101, 0), MAKELPARAM(40, 40)) != 0) return 3;
    if (SendMessageW(win.state->native, WM_POINTERDOWN_T, MAKEWPARAM(102, 0), MAKELPARAM(80, 40)) != 0) return 4;
    if (wrec.count != 2 || wrec.mouse_events != 0) return 5;
    if (wrec.events[0].pointer_id != 101u || wrec.events[0].timestamp_ms != 1100u ||
        wrec.events[1].pointer_id != 102u || wrec.events[1].timestamp_ms != 1110u) return 6;

    /* Planted pen on top-level window + degraded pen (missing pressure/tilt). */
    SendMessageW(win.state->native, WM_POINTERDOWN_T, MAKEWPARAM(201, 0), MAKELPARAM(50, 50));
    SendMessageW(win.state->native, WM_POINTERDOWN_T, MAKEWPARAM(202, 0), MAKELPARAM(55, 55));
    if (wrec.count != 4) return 7;
    if (wrec.events[2].pointer_kind != IM_POINTER_KIND_PEN || wrec.events[2].pressure != 768u ||
        wrec.events[2].tilt_x != -35 || wrec.events[2].tilt_y != 42 ||
        wrec.events[2].pen_flags != (IM_PEN_FLAG_ERASER | IM_PEN_FLAG_INVERTED | IM_PEN_FLAG_IN_CONTACT)) return 8;
    if (wrec.events[3].pointer_kind != IM_POINTER_KIND_PEN || wrec.events[3].pressure != 0u ||
        wrec.events[3].tilt_x != 0 || wrec.events[3].tilt_y != 0 ||
        (wrec.events[3].pointer_valid_mask & (IM_POINTER_HAS_PRESSURE | IM_POINTER_HAS_TILT_X | IM_POINTER_HAS_TILT_Y)) != 0u) return 9;

    /* Cancelled update (POINTER_MESSAGE_FLAG_CANCELED on WM_POINTERUPDATE) and WM_POINTERCAPTURECHANGED. */
    SendMessageW(win.state->native, WM_POINTERUPDATE_T, MAKEWPARAM(101, 0x8000u), MAKELPARAM(40, 40));
    SendMessageW(win.state->native, WM_POINTERCAPTURECHANGED_T, MAKEWPARAM(102, 0), (LPARAM)win.state->native);
    if (wrec.count != 6 || wrec.events[4].kind != IM_TOUCH_CANCEL || wrec.events[4].pointer_id != 101u ||
        wrec.events[5].kind != IM_TOUCH_CANCEL || wrec.events[5].pointer_id != 102u) return 10;

    /* High-res sub-detent wheel + horizontal touchpad wheel + WM_POINTERWHEEL/HWHEEL on window. */
    SendMessageW(win.state->native, WM_MOUSEWHEEL, MAKEWPARAM(0, 15), MAKELPARAM(60, 60));
    SendMessageW(win.state->native, WM_MOUSEHWHEEL, MAKEWPARAM(0, (WORD)(SHORT)-15), MAKELPARAM(60, 60));
    SendMessageW(win.state->native, WM_POINTERWHEEL_T, MAKEWPARAM(101, 30), MAKELPARAM(60, 60));
    SendMessageW(win.state->native, WM_POINTERHWHEEL_T, MAKEWPARAM(101, (WORD)(SHORT)-30), MAKELPARAM(60, 60));
    if (wrec.count != 10 || !wrec.events[6].wheel_is_precise || wrec.events[6].dy != 15 ||
        !wrec.events[7].wheel_is_precise || wrec.events[7].dx != -15 ||
        !wrec.events[8].wheel_is_precise || wrec.events[8].dy != 30 ||
        !wrec.events[9].wheel_is_precise || wrec.events[9].dx != -30) return 11;

    /* Real pop-up WndProc: send touch, pen, cancel, and high-res wheel directly to pop_hwnd. */
    HWND pop_hwnd = im_win_popup_hwnd(pop);
    if (!pop_hwnd) return 12;
    if (SendMessageW(pop_hwnd, WM_POINTERDOWN_T, MAKEWPARAM(101, 0), MAKELPARAM(40, 40)) != 0) return 40;
    if (SendMessageW(pop_hwnd, WM_POINTERDOWN_T, MAKEWPARAM(201, 0), MAKELPARAM(50, 50)) != 0) return 41;
    if (SendMessageW(pop_hwnd, WM_POINTERCAPTURECHANGED_T, MAKEWPARAM(101, 0), (LPARAM)pop_hwnd) != 0) return 42;
    if (SendMessageW(pop_hwnd, WM_POINTERWHEEL_T, MAKEWPARAM(101, 15), MAKELPARAM(40, 40)) != 0) return 43;
    if (prec.count != 4 || prec.mouse_events != 0 ||
        prec.events[0].pointer_id != 101u || prec.events[0].kind != IM_TOUCH_DOWN ||
        prec.events[1].pointer_id != 201u || prec.events[1].pointer_kind != IM_POINTER_KIND_PEN || prec.events[1].pressure != 768u ||
        prec.events[2].pointer_id != 101u || prec.events[2].kind != IM_TOUCH_CANCEL ||
        prec.events[3].kind != IM_POINTER_WHEEL || !prec.events[3].wheel_is_precise || prec.events[3].dy != 15) return 44;

    im_popup_close(pop);
    im_window_close(&win);
    im_win_set_pointer_ops(NULL);

    /* 2. End-to-end pen delivery into portable im_input_router + receiving control handler. */
    im_tree tree = { 0 };
    if (!im_tree_init(&tree, alloc)) return 13;
    im_node *root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "Root");
    im_node *btn = im_tree_create_node(&tree, IM_ELEM_BUTTON, "Btn");
    btn->width = 160 * IM_ONE;
    btn->height = 120 * IM_ONE;
    btn->margin = (im_thickness){ 20 * IM_ONE, 20 * IM_ONE, 0, 0 };
    im_node *btn2 = im_tree_create_node(&tree, IM_ELEM_BUTTON, "Btn2");
    btn2->width = 120 * IM_ONE;
    btn2->height = 120 * IM_ONE;
    btn2->margin = (im_thickness){ 200 * IM_ONE, 20 * IM_ONE, 0, 0 };
    im_tree_append_child(&tree, root, btn);
    im_tree_append_child(&tree, root, btn2);
    tree.root = root;
    im_layout_run(&tree, root, 360 * IM_ONE, 180 * IM_ONE, IM_ONE);

    im_focus_manager fm = { 0 };
    im_focus_init(&fm, &tree);
    im_input_router router = { 0 };
    if (!im_input_router_init(&router, &tree, &fm, IM_ONE)) return 14;
    pen_ctrl_ctx pc = { 0 };
    im_input_router_set_handler(&router, pen_ctrl_handler, &pc);

    im_input_event iev = { 0 };
    if (!im_win_event_to_input(&wrec.events[2], &iev)) return 15;
    (void)im_input_route(&router, &iev);
    if (pc.seen != 1 || pc.last.device != IM_DEVICE_PEN || pc.last.pointer_id != 201u ||
        pc.last.pressure != 768u || pc.last.tilt_x != -35 || pc.last.tilt_y != 42 ||
        (pc.last.pen_flags & IM_PEN_FLAG_ERASER) == 0u) return 16;
    /* Cancel 201 to leave router clean. */
    im_input_event pen_cancel = { .kind = IM_INPUT_POINTER_CANCEL, .device = IM_DEVICE_PEN, .pointer_id = 201u, .timestamp_ms = 1210u };
    (void)im_input_route(&router, &pen_cancel);

    /* 3. High-res fractional wheel/touchpad accumulation on BOTH axes + direction reversal + 0/page modes. */
    im_appearance app;
    im_appearance_defaults(&app);
    app.scroll_lines = 3u;
    im_input_router_apply_appearance(&router, &app);
    im_fixed sum_x = 0, sum_y = 0;
    bool is_page = false;
    for (int i = 0; i < 8; i++) {
        im_fixed sdx = 0, sdy = 0;
        im_input_wheel_scroll(&router, 15, 15, true, 16 * IM_ONE, 160 * IM_ONE, &sdx, &sdy, &is_page);
        if (sdx <= 0 || sdy <= 0 || is_page) return 17; /* every small step moves smoothly */
        sum_x += sdx;
        sum_y += sdy;
    }
    /* Sum of 8 x 15 must equal exact 1 detent (3 lines * 16 px = 48 px). */
    if (sum_x != 48 * IM_ONE || sum_y != 48 * IM_ONE) return 18;
    /* Direction reversal mid-detent: +15 then -15 nets 0. */
    im_fixed rdx1 = 0, rdy1 = 0, rdx2 = 0, rdy2 = 0;
    im_input_wheel_scroll(&router, 15, 15, true, 16 * IM_ONE, 160 * IM_ONE, &rdx1, &rdy1, &is_page);
    im_input_wheel_scroll(&router, -15, -15, true, 16 * IM_ONE, 160 * IM_ONE, &rdx2, &rdy2, &is_page);
    if (rdx1 + rdx2 != 0 || rdy1 + rdy2 != 0) return 19;
    /* scroll_lines == 0 produces 0; scroll_lines == PAGE produces page_step_px per detent. */
    app.scroll_lines = 0u;
    im_input_router_apply_appearance(&router, &app);
    im_input_wheel_scroll(&router, 120, 120, false, 16 * IM_ONE, 160 * IM_ONE, &rdx1, &rdy1, &is_page);
    if (rdx1 != 0 || rdy1 != 0 || is_page) return 20;
    app.scroll_lines = IM_APPEARANCE_SCROLL_PAGE;
    im_input_router_apply_appearance(&router, &app);
    im_input_wheel_scroll(&router, 0, 120, false, 16 * IM_ONE, 160 * IM_ONE, &rdx1, &rdy1, &is_page);
    if (rdy1 != 160 * IM_ONE || !is_page) return 21;

    /* 4. Gesture recognizer + im_input_router arbitration: tap, double-tap, hold (timer), drag, pinch, and clean cancel. */
    im_gesture_recognizer gest;
    im_gesture_init(&gest, 500u);
    gest_log glog = { 0 };
    im_gesture_set_callback(&gest, on_gest, &glog);
    im_gesture_attach_router(&gest, &router);

    /* 4a. Quick tap inside btn -> IM_GESTURE_TAP AND IM_INPUT_OUTCOME_CLICK. */
    im_input_event td1 = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 10u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 2000u };
    im_input_event tu1 = { .kind = IM_INPUT_POINTER_UP,   .device = IM_DEVICE_TOUCH, .pointer_id = 10u, .dev_x = 51 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 2060u };
    (void)im_input_route(&router, &td1);
    im_input_result r_tap = im_input_route(&router, &tu1);
    if (r_tap.outcome != IM_INPUT_OUTCOME_CLICK || glog.count != 1 || glog.items[0].kind != IM_GESTURE_TAP) return 22;

    /* 4b. Second tap within 500 ms -> IM_GESTURE_DOUBLE_TAP. */
    im_input_event td2 = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 11u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 2200u };
    im_input_event tu2 = { .kind = IM_INPUT_POINTER_UP,   .device = IM_DEVICE_TOUCH, .pointer_id = 11u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 2250u };
    (void)im_input_route(&router, &td2);
    (void)im_input_route(&router, &tu2);
    if (glog.count != 2 || glog.items[1].kind != IM_GESTURE_DOUBLE_TAP) return 23;

    /* 4c. Stationary hold driven by deadline + im_gesture_tick (no extra pointer moves) -> suppresses click! */
    im_input_event hd = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 12u, .dev_x = 60 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 3000u };
    (void)im_input_route(&router, &hd);
    uint32_t delay_ms = 0u;
    if (!im_gesture_next_deadline_ms(&gest, 3000u, &delay_ms) || delay_ms != 800u) return 24;
    if (im_gesture_tick(&gest, 3500u, NULL)) return 25; /* not yet 800 ms */
    if (!im_gesture_tick(&gest, 3800u, NULL)) return 26; /* fires IM_GESTURE_HOLD_START */
    if (glog.items[glog.count - 1].kind != IM_GESTURE_HOLD_START) return 27;
    if (im_input_is_pressed_inside(&router, 12u)) return 45; /* hold immediately clears pressed state */
    im_input_event hu = { .kind = IM_INPUT_POINTER_UP, .device = IM_DEVICE_TOUCH, .pointer_id = 12u, .dev_x = 60 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 3900u };
    im_input_result r_hold = im_input_route(&router, &hu);
    if (r_hold.outcome == IM_INPUT_OUTCOME_CLICK || glog.items[glog.count - 1].kind != IM_GESTURE_HOLD_END) return 28;

    /* 4d. Drag over btn and release inside btn -> suppresses click! */
    im_input_event dd = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 13u, .dev_x = 40 * IM_ONE, .dev_y = 40 * IM_ONE, .timestamp_ms = 4000u };
    im_input_event dm1 = { .kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_TOUCH, .pointer_id = 13u, .dev_x = 60 * IM_ONE, .dev_y = 40 * IM_ONE, .timestamp_ms = 4020u };
    im_input_event dm2 = { .kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_TOUCH, .pointer_id = 13u, .dev_x = 90 * IM_ONE, .dev_y = 40 * IM_ONE, .timestamp_ms = 4040u };
    im_input_event du = { .kind = IM_INPUT_POINTER_UP,   .device = IM_DEVICE_TOUCH, .pointer_id = 13u, .dev_x = 90 * IM_ONE, .dev_y = 40 * IM_ONE, .timestamp_ms = 4060u };
    (void)im_input_route(&router, &dd);
    (void)im_input_route(&router, &dm1);
    (void)im_input_route(&router, &dm2);
    im_input_result r_drag = im_input_route(&router, &du);
    if (r_drag.outcome == IM_INPUT_OUTCOME_CLICK || glog.items[glog.count - 1].kind != IM_GESTURE_DRAG_END ||
        glog.items[glog.count - 1].velocity_x <= 0) return 29;

    /* 4e. Two-finger pinch over btn (40 DIPs -> 80 DIPs => scale 2.0) -> suppresses click! */
    im_input_event pa_d = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 20u, .dev_x = 60 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 5000u };
    im_input_event pb_d = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 21u, .dev_x = 100 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 5010u };
    im_input_event pa_m = { .kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_TOUCH, .pointer_id = 20u, .dev_x = 40 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 5030u };
    im_input_event pb_m = { .kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_TOUCH, .pointer_id = 21u, .dev_x = 120 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 5040u };
    im_input_event pa_u = { .kind = IM_INPUT_POINTER_UP,   .device = IM_DEVICE_TOUCH, .pointer_id = 20u, .dev_x = 40 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 5060u };
    im_input_event pb_u = { .kind = IM_INPUT_POINTER_UP,   .device = IM_DEVICE_TOUCH, .pointer_id = 21u, .dev_x = 120 * IM_ONE, .dev_y = 60 * IM_ONE, .timestamp_ms = 5070u };
    (void)im_input_route(&router, &pa_d);
    (void)im_input_route(&router, &pb_d);
    (void)im_input_route(&router, &pa_m);
    (void)im_input_route(&router, &pb_m);
    if (glog.items[glog.count - 1].kind != IM_GESTURE_PINCH_DELTA ||
        glog.items[glog.count - 1].scale < (2 * IM_ONE - 1024) ||
        glog.items[glog.count - 1].scale > (2 * IM_ONE + 1024)) return 30;
    im_input_result r_pa = im_input_route(&router, &pa_u);
    im_input_result r_pb = im_input_route(&router, &pb_u);
    if (r_pa.outcome == IM_INPUT_OUTCOME_CLICK || r_pb.outcome == IM_INPUT_OUTCOME_CLICK) return 31;

    /* 4f. Clean cancellation of contact 301 on btn while 302 on btn2 stays active and completes cleanly.
           First detach gesture recognizer to verify pure router multi-contact isolation without pinch pairing. */
    im_gesture_attach_router(NULL, &router);
    im_input_event c1_d = { .kind = IM_INPUT_POINTER_DOWN,   .device = IM_DEVICE_TOUCH, .pointer_id = 301u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6000u };
    im_input_event c2_d = { .kind = IM_INPUT_POINTER_DOWN,   .device = IM_DEVICE_TOUCH, .pointer_id = 302u, .dev_x = 240 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6010u };
    im_input_event c1_x = { .kind = IM_INPUT_POINTER_CANCEL, .device = IM_DEVICE_TOUCH, .pointer_id = 301u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6050u };
    im_input_event c1_u = { .kind = IM_INPUT_POINTER_UP,     .device = IM_DEVICE_TOUCH, .pointer_id = 301u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6060u };
    im_input_event c2_u = { .kind = IM_INPUT_POINTER_UP,     .device = IM_DEVICE_TOUCH, .pointer_id = 302u, .dev_x = 240 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6070u };
    (void)im_input_route(&router, &c1_d);
    (void)im_input_route(&router, &c2_d);
    if (!im_input_is_pressed_inside(&router, 301u) || !im_input_is_pressed_inside(&router, 302u)) return 32;
    (void)im_input_route(&router, &c1_x);
    if (im_input_is_pressed_inside(&router, 301u) || im_input_captured_node(&router, 301u) != NULL) return 33;
    if (!im_input_is_pressed_inside(&router, 302u) || im_input_captured_node(&router, 302u) != btn2) return 46;
    im_input_result r_late = im_input_route(&router, &c1_u);
    if (r_late.outcome == IM_INPUT_OUTCOME_CLICK) return 34;
    im_input_result r_c2 = im_input_route(&router, &c2_u);
    if (r_c2.outcome != IM_INPUT_OUTCOME_CLICK || r_c2.target != btn2) return 47;

    /* 4g. Re-attach gesture recognizer: cancel one finger mid-pinch (401) -> ends pinch, leaves no stale capture, 402 up does not click. */
    im_gesture_attach_router(&gest, &router);
    im_input_event p2a_d = { .kind = IM_INPUT_POINTER_DOWN,   .device = IM_DEVICE_TOUCH, .pointer_id = 401u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6500u };
    im_input_event p2b_d = { .kind = IM_INPUT_POINTER_DOWN,   .device = IM_DEVICE_TOUCH, .pointer_id = 402u, .dev_x = 90 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6510u };
    im_input_event p2a_x = { .kind = IM_INPUT_POINTER_CANCEL, .device = IM_DEVICE_TOUCH, .pointer_id = 401u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6550u };
    im_input_event p2b_u = { .kind = IM_INPUT_POINTER_UP,     .device = IM_DEVICE_TOUCH, .pointer_id = 402u, .dev_x = 90 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 6570u };
    (void)im_input_route(&router, &p2a_d);
    (void)im_input_route(&router, &p2b_d);
    if (!gest.pinch_active) return 48;
    (void)im_input_route(&router, &p2a_x);
    if (gest.pinch_active || im_input_captured_node(&router, 401u) != NULL) return 49;
    im_input_result r_p2b = im_input_route(&router, &p2b_u);
    if (r_p2b.outcome == IM_INPUT_OUTCOME_CLICK) return 50;

    /* Subsequent fresh tap on same pointer_id 301 works cleanly. */
    im_input_event c1_d2 = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 301u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 7000u };
    im_input_event c1_u2 = { .kind = IM_INPUT_POINTER_UP,   .device = IM_DEVICE_TOUCH, .pointer_id = 301u, .dev_x = 50 * IM_ONE, .dev_y = 50 * IM_ONE, .timestamp_ms = 7040u };
    (void)im_input_route(&router, &c1_d2);
    im_input_result r_next = im_input_route(&router, &c1_u2);
    if (r_next.outcome != IM_INPUT_OUTCOME_CLICK) return 35;

    /* 5. Scroll inertia & over-scroll bounce + fresh-input interruption. */
    im_scroll_inertia in;
    im_scroll_inertia_start(&in, 0, 1200 * IM_ONE, 0, 2000 * IM_ONE, 0u);
    im_fixed p100 = im_scroll_inertia_eval_at(&in, 100u);
    im_fixed p500 = im_scroll_inertia_eval_at(&in, 500u);
    im_fixed p3000 = im_scroll_inertia_eval_at(&in, 3000u);
    if (p100 <= 0 || p500 <= p100 || p3000 <= p500 || p3000 > 700 * IM_ONE) return 36;

    /* Over-scroll bounce: start near max_offset (1950) with +1500 DIP/s -> overshoots > 2000, springs back to 2000. */
    im_scroll_inertia bin;
    im_scroll_inertia_start(&bin, 1950 * IM_ONE, 1500 * IM_ONE, 0, 2000 * IM_ONE, 0u);
    im_fixed peak = 0;
    for (uint32_t t = 16u; t <= 1500u; t += 16u) {
        im_fixed pos = 0;
        (void)im_scroll_inertia_step(&bin, t, &pos);
        if (pos > peak) peak = pos;
    }
    if (!bin.bounced || peak <= 2005 * IM_ONE || bin.active || bin.pos != 2000 * IM_ONE) return 37;

    /* Interruption by fresh input freezes position immediately. */
    im_scroll_inertia iin;
    im_scroll_inertia_start(&iin, 0, 1200 * IM_ONE, 0, 2000 * IM_ONE, 0u);
    im_fixed mid = 0;
    if (!im_scroll_inertia_step(&iin, 80u, &mid) || mid <= 0) return 38;
    im_scroll_inertia_stop(&iin);
    im_fixed after = 0;
    if (im_scroll_inertia_step(&iin, 400u, &after) || after != mid) return 39;

    im_input_router_destroy(&router);
    im_focus_destroy(&fm);
    im_tree_destroy(&tree);
    put_s("test_pointer: ALL PASSED\n");
    return 0;
}
