/* Impossible UI: D01 T01 s6 portable input routing, focus traversal, and two-ring focus visual tests. */
#include <impossible/base.h>
#include <impossible/file.h>
#include <impossible/text.h>
#include "button.h"
#include "dirty.h"
#include "draw.h"
#include "focus.h"
#include "input.h"
#include "layout.h"
#include "tree.h"
#include <windows.h>

static int g_fails = 0;

static void write_out(const char *s, size_t n) {
    DWORD written = 0;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), s, (DWORD)n, &written, NULL);
}

static void print_str(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    write_out(s, n);
}

static void print_i64(int64_t v) {
    char buf[32];
    int n = 0;
    uint64_t u;
    if (v < 0) {
        print_str("-");
        u = (uint64_t)(-(v + 1)) + 1u;
    } else {
        u = (uint64_t)v;
    }
    if (u == 0) buf[n++] = '0';
    while (u > 0) {
        buf[n++] = (char)('0' + (u % 10u));
        u /= 10u;
    }
    for (int i = n - 1; i >= 0; --i) write_out(&buf[i], 1);
}

static void check(bool cond, const char *msg) {
    if (!cond) {
        print_str("FAIL: ");
        print_str(msg);
        print_str("\n");
        g_fails++;
    }
}

typedef struct alloc_ctx {
    size_t live;
} alloc_ctx;

static void *t_alloc(void *ctx, size_t n) {
    alloc_ctx *c = (alloc_ctx *)ctx;
    void *p = im_alloc(n ? n : 1u);
    if (p && c) c->live++;
    return p;
}

static void *t_realloc(void *ctx, void *p, size_t old_n, size_t n) {
    alloc_ctx *c = (alloc_ctx *)ctx;
    if (!p) return t_alloc(ctx, n);
    void *np = im_alloc(n ? n : 1u);
    if (!np) return NULL;
    size_t cp = old_n < n ? old_n : n;
    for (size_t i = 0; i < cp; i++) ((uint8_t *)np)[i] = ((const uint8_t *)p)[i];
    im_free(p);
    (void)c;
    return np;
}

static void t_free(void *ctx, void *p, size_t old_n) {
    (void)old_n;
    if (!p) return;
    alloc_ctx *c = (alloc_ctx *)ctx;
    if (c && c->live > 0) c->live--;
    im_free(p);
}

static im_allocator make_alloc(alloc_ctx *c) {
    im_allocator a = { t_alloc, t_realloc, t_free, c };
    return a;
}

static im_node *add_btn(im_tree *tree, im_node *parent, const char *name,
                        im_fixed x, im_fixed y, im_fixed w, im_fixed h) {
    im_node *n = im_tree_create_node(tree, IM_ELEM_BUTTON, name);
    im_tree_append_child(tree, parent, n);
    n->absolute_rect = (im_rect){ x, y, x + w, y + h };
    n->corner_radius = (im_radii){ 4 * IM_ONE, 4 * IM_ONE, 4 * IM_ONE, 4 * IM_ONE };
    return n;
}

/* ---- Bubbling + self-detaching handler state ---- */
typedef struct bubble_log {
    im_node *visited[16];
    uint32_t count;
    im_node *consume_at;
    im_node *detach_on_event;
    im_tree *tree;
    uint32_t text_cps[8];
    uint32_t text_count;
    int32_t wheel_dx;
    int32_t wheel_dy;
} bubble_log;

static bool log_handler(im_routed_event *ev, void *ctx) {
    bubble_log *b = (bubble_log *)ctx;
    if (b->count < 16u) b->visited[b->count++] = ev->current_target;
    if (ev->input.kind == IM_INPUT_TEXT && ev->current_target == ev->original_target && b->text_count < 8u) {
        b->text_cps[b->text_count++] = ev->input.codepoint;
    }
    if (ev->input.kind == IM_INPUT_POINTER_WHEEL && ev->current_target == ev->original_target) {
        b->wheel_dx = ev->input.wheel_dx;
        b->wheel_dy = ev->input.wheel_dy;
    }
    if (b->detach_on_event && ev->current_target == b->detach_on_event && b->tree && b->detach_on_event->parent) {
        im_tree_remove_child(b->tree, b->detach_on_event->parent, b->detach_on_event);
        b->detach_on_event = NULL;
    }
    if (b->consume_at && ev->current_target == b->consume_at) {
        ev->handled = true;
        return true;
    }
    return false;
}

static void test_pointer_capture_click_touch_and_bubbling(void) {
    alloc_ctx ac = { 0 };
    im_tree tree;
    im_tree_init(&tree, make_alloc(&ac));
    im_node *root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){ 0, 0, 400 * IM_ONE, 300 * IM_ONE };
    tree.root = root;

    im_node *b1 = add_btn(&tree, root, "b1", 20 * IM_ONE, 20 * IM_ONE, 100 * IM_ONE, 32 * IM_ONE);
    im_node *b2 = add_btn(&tree, root, "b2", 140 * IM_ONE, 20 * IM_ONE, 100 * IM_ONE, 32 * IM_ONE);
    /* Template child inside b1 to verify template-child press targets owning control b1 */
    im_node *b1_inner = im_tree_create_node(&tree, IM_ELEM_CONTENT_PRESENTER, "b1_cp");
    b1_inner->templated_parent = b1;
    b1_inner->absolute_rect = b1->absolute_rect;
    im_tree_append_child(&tree, b1, b1_inner);

    im_focus_manager fm;
    im_input_router router;
    check(im_focus_init(&fm, &tree), "focus init");
    check(im_input_router_init(&router, &tree, &fm, IM_ONE), "router init");

    /* 1. Press inside b1 (hits b1_inner -> resolves owner b1) + release inside -> 1 click + pointer focus (no focus ring) */
    im_input_event dn = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_MOUSE, .pointer_id = 0,
                          .dev_x = 50 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_event up = { .kind = IM_INPUT_POINTER_UP, .device = IM_DEVICE_MOUSE, .pointer_id = 0,
                          .dev_x = 50 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_result r1 = im_input_route(&router, &dn);
    check(r1.outcome == IM_INPUT_OUTCOME_PRESS && r1.original_target == b1_inner && r1.target == b1,
          "Template-child press captures owning control while preserving original_target");
    check(im_focus_current(&fm) == b1 && b1->focus_state == IM_FOCUS_POINTER,
          "Pointer press sets IM_FOCUS_POINTER");
    check(im_input_captured_node(&router, 0) == b1 && im_input_is_pressed_inside(&router, 0),
          "Pointer capture active and inside");
    im_input_result r2 = im_input_route(&router, &up);
    check(r2.outcome == IM_INPUT_OUTCOME_CLICK && router.click_count == 1u && router.last_clicked == b1,
          "Inside release fires exactly one click");
    check(im_input_captured_node(&router, 0) == NULL, "Release clears capture");

    /* 2. Press -> leave -> release cancels click */
    im_input_route(&router, &dn);
    im_input_event mv_out = { .kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE, .pointer_id = 0,
                              .dev_x = 300 * IM_ONE, .dev_y = 200 * IM_ONE };
    im_input_route(&router, &mv_out);
    check(!im_input_is_pressed_inside(&router, 0), "Move outside clears pressed-inside flag");
    im_input_event up_out = { .kind = IM_INPUT_POINTER_UP, .device = IM_DEVICE_MOUSE, .pointer_id = 0,
                              .dev_x = 300 * IM_ONE, .dev_y = 200 * IM_ONE };
    im_input_result rc = im_input_route(&router, &up_out);
    check(rc.outcome == IM_INPUT_OUTCOME_CANCEL && router.click_count == 1u,
          "Press, leave, and release cancels click");

    /* 3. Press -> leave -> reenter -> release fires click */
    im_input_route(&router, &dn);
    im_input_route(&router, &mv_out);
    im_input_event mv_in = { .kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE, .pointer_id = 0,
                             .dev_x = 60 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_route(&router, &mv_in);
    check(im_input_is_pressed_inside(&router, 0), "Re-entering restores pressed-inside");
    im_input_result rr = im_input_route(&router, &up);
    check(rr.outcome == IM_INPUT_OUTCOME_CLICK && router.click_count == 2u,
          "Press, leave, re-enter, and release fires click");

    /* 4. Stolen capture cancels press without firing click */
    im_input_route(&router, &dn);
    im_input_event cancel = { .kind = IM_INPUT_POINTER_CANCEL, .device = IM_DEVICE_MOUSE, .pointer_id = 0 };
    im_input_result rcan = im_input_route(&router, &cancel);
    check(rcan.outcome == IM_INPUT_OUTCOME_CANCEL && im_input_captured_node(&router, 0) == NULL,
          "Stolen capture cancels press cleanly");
    im_input_result rpost = im_input_route(&router, &up);
    check(rpost.outcome == IM_INPUT_OUTCOME_NONE && router.click_count == 2u,
          "Subsequent release after cancel produces no click");

    /* 5. Two simultaneous touch contacts: cancelling contact 1 leaves contact 2 intact and clicking */
    im_input_event t1_dn = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 101,
                             .dev_x = 50 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_event t2_dn = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 102,
                             .dev_x = 180 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_route(&router, &t1_dn);
    im_input_route(&router, &t2_dn);
    check(im_input_captured_node(&router, 101) == b1 && im_input_captured_node(&router, 102) == b2,
          "Two touch contacts hold independent captures");
    im_input_event t1_can = { .kind = IM_INPUT_POINTER_CANCEL, .device = IM_DEVICE_TOUCH, .pointer_id = 101 };
    im_input_route(&router, &t1_can);
    check(im_input_captured_node(&router, 101) == NULL && im_input_captured_node(&router, 102) == b2,
          "Cancelling touch contact 1 leaves touch contact 2 intact");
    im_input_event t2_up = { .kind = IM_INPUT_POINTER_UP, .device = IM_DEVICE_TOUCH, .pointer_id = 102,
                             .dev_x = 180 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_result rt2 = im_input_route(&router, &t2_up);
    check(rt2.outcome == IM_INPUT_OUTCOME_CLICK && router.last_clicked == b2 && router.click_count == 3u,
          "Touch contact 2 still clicks after contact 1 cancelled");

    /* 6. Bubbling order + handled stops propagation + wheel + text delivery */
    bubble_log blog = { .consume_at = b1, .tree = &tree };
    im_input_router_set_handler(&router, log_handler, &blog);
    im_input_event wh = { .kind = IM_INPUT_POINTER_WHEEL, .device = IM_DEVICE_MOUSE,
                          .dev_x = 50 * IM_ONE, .dev_y = 35 * IM_ONE, .wheel_dx = -120, .wheel_dy = 240 };
    im_input_result rwh = im_input_route(&router, &wh);
    check(rwh.handled && blog.count == 2u && blog.visited[0] == b1_inner && blog.visited[1] == b1 &&
          blog.wheel_dx == -120 && blog.wheel_dy == 240,
          "Wheel event bubbles child->parent and stops when handled by b1");

    /* 7. Automatic cleanup when a focused & captured subtree is detached inside an event handler */
    blog.count = 0;
    blog.consume_at = NULL;
    im_focus_set(&fm, b2, IM_FOCUS_KEYBOARD);
    im_input_event b2_dn = { .kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_MOUSE, .pointer_id = 0,
                             .dev_x = 180 * IM_ONE, .dev_y = 35 * IM_ONE };
    im_input_route(&router, &b2_dn);
    check(im_input_captured_node(&router, 0) == b2 && im_focus_current(&fm) == b2, "b2 captured and focused");
    blog.detach_on_event = b2;
    im_input_event txt = { .kind = IM_INPUT_TEXT, .codepoint = 'Z' };
    im_input_route(&router, &txt);
    check(im_focus_current(&fm) == NULL && im_input_captured_node(&router, 0) == NULL,
          "Detaching node inside event handler automatically clears focus and capture");
    /* Subsequent release, text, and Tab are safe with zero dangling access */
    im_input_route(&router, &up);
    im_input_route(&router, &txt);
    im_node *after_tab = im_focus_move_tab(&fm, true);
    check(after_tab == b1, "Tab after detaching focused node cleanly focuses remaining b1");
    im_tree_destroy_subtree(&tree, b2);

    /* 8. Disabling focused node automatically clears focus and capture */
    im_node_set_enabled(b1, false);
    check(im_focus_current(&fm) == NULL, "Disabling focused node automatically clears focus");
    im_node_set_enabled(b1, true);

    im_input_router_destroy(&router);
    im_focus_destroy(&fm);
    im_tree_destroy(&tree);
    check(ac.live == 0, "Zero leaks in pointer/touch/bubbling tests");
}

static void test_tab_xyfocus_and_access_keys(void) {
    alloc_ctx ac = { 0 };
    im_tree tree;
    im_tree_init(&tree, make_alloc(&ac));
    im_node *root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){ 0, 0, 400 * IM_ONE, 300 * IM_ONE };
    tree.root = root;

    /* Conflicting insertion order vs TabIndex + tied indices + disabled + Once + Cycle containers */
    im_node *a = add_btn(&tree, root, "A", 10 * IM_ONE, 10 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_node *b = add_btn(&tree, root, "B", 110 * IM_ONE, 10 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_node *c = add_btn(&tree, root, "C", 210 * IM_ONE, 10 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_node *dis = add_btn(&tree, root, "DIS", 310 * IM_ONE, 10 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_node_set_tab_index(a, 20);
    im_node_set_tab_index(b, 5);
    im_node_set_tab_index(c, 5); /* tied with b -> b before c by tree order */
    im_node_set_enabled(dis, false);

    im_node *once_box = im_tree_create_node(&tree, IM_ELEM_STACK_PANEL, "once");
    im_node_set_tab_navigation(once_box, IM_TAB_NAV_ONCE);
    im_node_set_tab_index(once_box, 10);
    im_tree_append_child(&tree, root, once_box);
    im_node *o1 = add_btn(&tree, once_box, "O1", 10 * IM_ONE, 60 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_node *o2 = add_btn(&tree, once_box, "O2", 110 * IM_ONE, 60 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    (void)o2;

    im_focus_manager fm;
    im_input_router router;
    im_focus_init(&fm, &tree);
    im_input_router_init(&router, &tree, &fm, IM_ONE);

    /* Forward Tab order: B(5) -> C(5) -> O1(once,10) -> A(20) -> wrap to B(5) (DIS and O2 skipped!) */
    check(im_focus_move_tab(&fm, true) == b, "Tab 1 -> B (TabIndex 5, first)");
    check(im_focus_move_tab(&fm, true) == c, "Tab 2 -> C (TabIndex 5, tie broken by tree order)");
    check(im_focus_move_tab(&fm, true) == o1, "Tab 3 -> O1 (Once container entry)");
    check(im_focus_move_tab(&fm, true) == a, "Tab 4 -> A (Once container exits without visiting O2)");
    check(im_focus_move_tab(&fm, true) == b, "Tab 5 -> wraps to B (DIS skipped)");
    /* Reverse Shift+Tab: B -> A -> O1 -> C -> B */
    check(im_focus_move_tab(&fm, false) == a, "Shift+Tab -> A");
    check(im_focus_move_tab(&fm, false) == o1, "Shift+Tab -> O1");
    check(im_focus_move_tab(&fm, false) == c, "Shift+Tab -> C");
    check(im_focus_move_tab(&fm, false) == b, "Shift+Tab -> B");

    /* Cycle container traps Tab inside itself */
    im_node *cyc = im_tree_create_node(&tree, IM_ELEM_STACK_PANEL, "cycle");
    im_node_set_tab_navigation(cyc, IM_TAB_NAV_CYCLE);
    im_tree_append_child(&tree, root, cyc);
    im_node *c1 = add_btn(&tree, cyc, "C1", 10 * IM_ONE, 120 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_node *c2 = add_btn(&tree, cyc, "C2", 110 * IM_ONE, 120 * IM_ONE, 80 * IM_ONE, 32 * IM_ONE);
    im_focus_set(&fm, c1, IM_FOCUS_KEYBOARD);
    check(im_focus_move_tab(&fm, true) == c2, "Cycle container: C1 -> C2");
    check(im_focus_move_tab(&fm, true) == c1, "Cycle container: C2 wraps back to C1");

    /* XYFocus: disabled by default (Auto -> arrow moves nothing) */
    im_focus_set(&fm, a, IM_FOCUS_KEYBOARD);
    check(im_focus_move_direction(&fm, IM_FOCUS_DIR_RIGHT) == NULL,
          "XYFocus Auto defaults to disabled for keyboard arrows");

    /* Enable XYFocus on root -> Right: A -> B -> C; Down from B -> O2; RTL reverses Left/Right */
    im_node_set_xy_focus_navigation(root, IM_XY_FOCUS_ENABLED);
    check(im_focus_move_direction(&fm, IM_FOCUS_DIR_RIGHT) == b, "XYFocus Right: A -> B");
    check(im_focus_move_direction(&fm, IM_FOCUS_DIR_RIGHT) == c, "XYFocus Right: B -> C");
    check(im_focus_move_direction(&fm, IM_FOCUS_DIR_LEFT) == b, "XYFocus Left: C -> B");
    check(im_focus_move_direction(&fm, IM_FOCUS_DIR_DOWN) == o2, "XYFocus Down: B -> O2");

    /* RTL mirroring on root reverses Left/Right */
    im_node_set_flow_direction(root, IM_FLOW_RTL);
    im_focus_set(&fm, b, IM_FOCUS_KEYBOARD);
    check(im_focus_move_direction(&fm, IM_FOCUS_DIR_LEFT) == c, "RTL XYFocus Left moves right to C");
    im_node_set_flow_direction(root, IM_FLOW_LTR);

    /* Access keys: single-char Alt+S, multi-char Alt-mode "OP", ordinary typing untouched, Alt+F4 unhandled */
    im_node_set_access_key(a, "S");
    im_node_set_access_key(c, "OP");
    im_focus_set(&fm, b, IM_FOCUS_KEYBOARD);

    bubble_log tlog = { .tree = &tree };
    im_input_router_set_handler(&router, log_handler, &tlog);
    im_input_event plain_s = { .kind = IM_INPUT_TEXT, .codepoint = 's' };
    im_input_route(&router, &plain_s);
    check(im_focus_current(&fm) == b && tlog.text_count == 1u && tlog.text_cps[0] == 's',
          "Ordinary typing 's' goes to focused control and does NOT trigger AccessKey");

    im_input_event alt_s = { .kind = IM_INPUT_KEY_DOWN, .key = 'S', .mods = IM_INPUT_MOD_ALT };
    im_input_result ras = im_input_route(&router, &alt_s);
    check(ras.outcome == IM_INPUT_OUTCOME_ACCESS_KEY && im_focus_current(&fm) == a && a->focus_state == IM_FOCUS_KEYBOARD,
          "Alt+S activates single-char AccessKey with keyboard focus");

    im_input_event alt_f4 = { .kind = IM_INPUT_KEY_DOWN, .key = 0x73 /* VK_F4 */, .mods = IM_INPUT_MOD_ALT };
    im_input_result rf4 = im_input_route(&router, &alt_f4);
    check(!rf4.handled, "Unhandled Alt+F4 stays unhandled so Windows closes window");

    /* Multi-char Alt mode: Alt key-up enters mode -> 'o' buffers -> 'p' activates C */
    im_input_event alt_up = { .kind = IM_INPUT_KEY_UP, .key = IM_VK_MENU };
    im_input_route(&router, &alt_up);
    check(fm.access_key_mode, "Alt release enters access-key mode");
    im_input_event ch_o = { .kind = IM_INPUT_TEXT, .codepoint = 'o' };
    im_input_event ch_p = { .kind = IM_INPUT_TEXT, .codepoint = 'p' };
    im_input_result ro = im_input_route(&router, &ch_o);
    check(ro.target == NULL && fm.access_key_mode, "Prefix 'o' buffers in access-key mode");
    im_input_result rp = im_input_route(&router, &ch_p);
    check(rp.target == c && im_focus_current(&fm) == c && !fm.access_key_mode,
          "Multi-char AccessKey 'OP' activates C and exits mode");

    im_input_router_destroy(&router);
    im_focus_destroy(&fm);
    im_tree_destroy(&tree);
    check(ac.live == 0, "Zero leaks in focus/XYFocus/AccessKey tests");
}

static uint32_t g_fb[160 * 64];

static void test_two_ring_focus_visual(void) {
    alloc_ctx ac = { 0 };
    im_tree tree;
    im_tree_init(&tree, make_alloc(&ac));
    im_node *root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){ 0, 0, 160 * IM_ONE, 64 * IM_ONE };
    tree.root = root;
    im_node *btn = add_btn(&tree, root, "btn", 20 * IM_ONE, 16 * IM_ONE, 120 * IM_ONE, 32 * IM_ONE);
    im_focus_manager fm;
    im_focus_init(&fm, &tree);

    im_surface surf = { g_fb, 160, 64, 160, { .theme = IM_DARK }, IM_ONE, NULL, NULL };

    /* 1. Unfocused, Pointer focus, Programmatic focus, and use_system_focus_visuals=false draw ZERO pixels */
    for (int i = 0; i < 160 * 64; i++) g_fb[i] = 0x00202020u;
    check(!im_input_draw_focus_visual(&surf, btn), "Unfocused button draws no focus visual");
    im_focus_set(&fm, btn, IM_FOCUS_POINTER);
    check(!im_input_draw_focus_visual(&surf, btn), "Pointer-focused button draws no focus visual");
    im_focus_set(&fm, btn, IM_FOCUS_PROGRAMMATIC);
    check(!im_input_draw_focus_visual(&surf, btn), "Programmatic-focused button draws no focus visual");
    im_focus_set(&fm, btn, IM_FOCUS_KEYBOARD);
    im_node_set_use_system_focus_visuals(btn, false);
    check(!im_input_draw_focus_visual(&surf, btn), "use_system_focus_visuals=false draws no focus visual");
    im_node_set_use_system_focus_visuals(btn, true);

    /* 2. Keyboard focus draws BOTH distinct rings in Dark theme:
       btn rect = [20..140) x [16..48), margin = -3 => outer ring [17..143) x [13..51),
       primary (outer, white) thickness 2 => y=13,14; secondary (inner, black) thickness 1 => y=15 */
    for (int i = 0; i < 160 * 64; i++) g_fb[i] = 0x00202020u;
    check(im_input_draw_focus_visual(&surf, btn), "Keyboard-focused button draws focus visual");
    uint32_t outer_px = g_fb[13 * 160 + 80] & 0x00FFFFFFu;
    uint32_t inner_px = g_fb[15 * 160 + 80] & 0x00FFFFFFu;
    uint32_t bg_px = g_fb[5 * 160 + 80] & 0x00FFFFFFu;
    check(outer_px == 0x00FFFFFFu, "Dark outer ring pixel at y=13 is white (FocusStrokeColorOuterBrush)");
    check(inner_px != outer_px && inner_px != bg_px, "Dark inner ring pixel at y=15 differs from outer ring and background");
    check((inner_px & 0xFFu) < 0x20u, "Dark inner ring pixel at y=15 is dark (FocusStrokeColorInnerBrush)");

    /* 3. Light theme reverses outer (dark) vs inner (white) */
    surf.palette.theme = IM_LIGHT;
    for (int i = 0; i < 160 * 64; i++) g_fb[i] = 0x00F3F3F3u;
    check(im_input_draw_focus_visual(&surf, btn), "Light keyboard focus visual draws");
    uint32_t l_outer = g_fb[13 * 160 + 80] & 0x00FFFFFFu;
    uint32_t l_inner = g_fb[15 * 160 + 80] & 0x00FFFFFFu;
    check((l_outer & 0xFFu) < 0x40u, "Light outer ring is dark");
    check((l_inner & 0xFFu) > 0xD0u, "Light inner ring is bright");

    /* 4. Square zero-radius corners remain square (pixel at corner (17,13) is lit!) */
    surf.palette.theme = IM_DARK;
    btn->corner_radius = (im_radii){ 0, 0, 0, 0 };
    for (int i = 0; i < 160 * 64; i++) g_fb[i] = 0x00202020u;
    check(im_input_draw_focus_visual(&surf, btn), "Square-corner focus visual draws");
    check((g_fb[13 * 160 + 17] & 0x00FFFFFFu) == 0x00FFFFFFu,
          "Square zero-radius control preserves sharp outer focus corner at (17,13)");

    /* 5. Focus move records dirty bounds covering old node A's outer ring so repaint erases it */
    tree.pending_damage_count = 0;
    im_focus_set(&fm, NULL, IM_FOCUS_UNFOCUSED);
    check(tree.pending_damage_count >= 1u && tree.pending_damage[0].left == 17 * IM_ONE &&
          tree.pending_damage[0].top == 13 * IM_ONE,
          "Clearing focus queues outer focus ring bounds in tree pending_damage");

    im_focus_destroy(&fm);
    im_tree_destroy(&tree);
    check(ac.live == 0, "Zero leaks in two-ring focus visual tests");
}

static bool str_eq(const char *a, const char *b) {
    while (*a && *b) { if (*a != *b) return false; a++; b++; }
    return *a == *b;
}

static int parse_args(char argv_buf[4][256]) {
    const wchar_t *cmd = GetCommandLineW();
    int argc = 0;
    while (*cmd && argc < 4) {
        while (*cmd == L' ' || *cmd == L'\t') ++cmd;
        if (!*cmd) break;
        bool q = (*cmd == L'"');
        if (q) ++cmd;
        int wn = 0;
        while (*cmd && wn < 255) {
            if (q && *cmd == L'"') { ++cmd; break; }
            if (!q && (*cmd == L' ' || *cmd == L'\t')) break;
            argv_buf[argc][wn++] = (char)(*cmd & 0x7Fu);
            ++cmd;
        }
        argv_buf[argc][wn] = '\0';
        argc++;
    }
    return argc;
}

static int render_focus_case(const char *theme_name, const char *out_path) {
    alloc_ctx ac = { 0 };
    im_tree tree;
    im_tree_init(&tree, make_alloc(&ac));
    im_node *root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){ 0, 0, 160 * IM_ONE, 64 * IM_ONE };
    tree.root = root;
    im_node *btn = add_btn(&tree, root, "btn", 20 * IM_ONE, 16 * IM_ONE, 120 * IM_ONE, 32 * IM_ONE);
    im_focus_manager fm;
    im_focus_init(&fm, &tree);
    im_focus_set(&fm, btn, IM_FOCUS_KEYBOARD);

    bool is_light = str_eq(theme_name, "light");
    uint32_t bg = is_light ? 0x00F3F3F3u : 0x00202020u;
    for (int i = 0; i < 160 * 64; i++) g_fb[i] = bg;
    im_surface surf = { g_fb, 160, 64, 160, { .theme = is_light ? IM_LIGHT : IM_DARK }, IM_ONE, NULL, NULL };
    im_draw_button(&surf, btn->absolute_rect, IM_BUTTON, IM_REST);
    im_input_draw_focus_visual(&surf, btn);

    /* Convert 0x00RRGGBB to BGRA bytes (opaque alpha 0xFF) matching reference BGRA files. */
    uint8_t bgra[160 * 64 * 4];
    for (int i = 0; i < 160 * 64; i++) {
        uint32_t c = g_fb[i];
        bgra[i * 4 + 0] = (uint8_t)(c & 0xFFu);
        bgra[i * 4 + 1] = (uint8_t)((c >> 8) & 0xFFu);
        bgra[i * 4 + 2] = (uint8_t)((c >> 16) & 0xFFu);
        bgra[i * 4 + 3] = 0xFFu;
    }
    bool ok = (im_write(out_path, bgra, sizeof(bgra), true, "focus") == IM_OK);
    im_focus_destroy(&fm);
    im_tree_destroy(&tree);
    return ok ? 0 : 2;
}

int im_main(void) {
    char argv[4][256];
    int argc = parse_args(argv);
    if (argc >= 4 && str_eq(argv[1], "--render-focus")) {
        return render_focus_case(argv[2], argv[3]);
    }
    test_pointer_capture_click_touch_and_bubbling();
    test_tab_xyfocus_and_access_keys();
    test_two_ring_focus_visual();
    if (g_fails == 0) {
        print_str("test_input_focus: ALL PASSED\n");
        return 0;
    }
    print_str("test_input_focus: FAILED count=");
    print_i64(g_fails);
    print_str("\n");
    return 1;
}
