/* Impossible SDK: Tier 1 end-to-end window WndProc -> im_win_event_to_input -> ui/input.c test. */
#include <impossible/window.h>
#include <impossible/win_host.h>
#include "../../src/window_state.h"
#include "focus.h"
#include "host.h"
#include "input.h"
#include "tree.h"
#include <windows.h>

static void print_str(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    DWORD written = 0;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), s, (DWORD)n, &written, NULL);
}

typedef struct win_test_ctx {
    im_tree tree;
    im_focus_manager fm;
    im_input_router router;
    im_node *btn;
    bool posted;
    int wheel_v;
    int wheel_h;
    int cancel_count;
    int dpi_events;
    int last_dpi;
    uint32_t text_cps[8];
    int text_count;
    int access_hits;
    int sys_f4_seen;
} win_test_ctx;

static bool on_routed(im_routed_event *ev, IM_CONTEXT void *ctx) {
    win_test_ctx *c = (win_test_ctx *)ctx;
    if (ev->input.kind == IM_INPUT_POINTER_WHEEL && ev->current_target == ev->original_target) {
        if (ev->input.wheel_dy != 0) c->wheel_v += ev->input.wheel_dy;
        if (ev->input.wheel_dx != 0) c->wheel_h += ev->input.wheel_dx;
        ev->handled = true;
        return true;
    }
    if (ev->input.kind == IM_INPUT_TEXT && ev->current_target == ev->original_target) {
        if (c->text_count < 8) c->text_cps[c->text_count++] = ev->input.codepoint;
        ev->handled = true;
        return true;
    }
    return false;
}

static bool on_event(im_window *window, const im_event *wev) {
    win_test_ctx *c = (win_test_ctx *)window->user;
    if (!c || !wev) return false;
    if (wev->kind == IM_POINTER_CANCEL) c->cancel_count++;
    if (wev->kind == IM_DPI_CHANGED) {
        c->dpi_events++;
        c->last_dpi = wev->dpi;
    }
    im_input_event iev;
    if (!im_win_event_to_input(wev, &iev)) return false;
    im_input_result res = im_input_route(&c->router, &iev);
    if (res.outcome == IM_INPUT_OUTCOME_ACCESS_KEY) c->access_hits++;
    return res.handled;
}

static RECT g_dpi_rect = { 100, 100, 460, 340 };

static void on_paint(im_window *window, im_canvas *canvas) {
    win_test_ctx *c = (win_test_ctx *)window->user;
    for (int i = 0; i < canvas->width * canvas->height; i++) canvas->pixels[i] = 0x00202020u;
    if (!c || c->posted || !window->state || !window->state->native) return;
    c->posted = true;
    HWND hwnd = window->state->native;

    /* Compute screen coordinates of client (50, 35) for WM_MOUSEWHEEL / WM_POINTER* */
    RECT wr = { 0, 0, 0, 0 };
    GetWindowRect(hwnd, &wr);
    RECT cr = { 0, 0, 0, 0 };
    GetClientRect(hwnd, &cr);
    /* Map a known screen point back to client via ScreenToClient to find client origin */
    POINT origin = { wr.left, wr.top };
    ScreenToClient(hwnd, &origin);
    int screen_x = wr.left - origin.x + 50;
    int screen_y = wr.top - origin.y + 35;

    /* 1. Normal inside mouse click (proves voluntary ReleaseCapture does NOT cancel its own click!) */
    PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(50, 35));
    PostMessageW(hwnd, WM_LBUTTONUP, 0, MAKELPARAM(50, 35));

    /* 2. Stolen capture cancels press cleanly without firing a second click */
    PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(50, 35));
    PostMessageW(hwnd, WM_CAPTURECHANGED, 0, 0);
    PostMessageW(hwnd, WM_LBUTTONUP, 0, MAKELPARAM(50, 35));

    /* 3. Vertical & horizontal wheel with signed deltas and screen-to-client conversion */
    PostMessageW(hwnd, WM_MOUSEWHEEL, MAKEWPARAM(0, 120), MAKELPARAM(screen_x, screen_y));
    PostMessageW(hwnd, WM_MOUSEHWHEEL, MAKEWPARAM(0, (WORD)(SHORT)-120), MAKELPARAM(screen_x, screen_y));

    /* 4. Touch tap via WM_POINTERDOWN / WM_POINTERUP (pointer_id=7) -> 1 click */
    PostMessageW(hwnd, 0x0246 /* WM_POINTERDOWN */, MAKEWPARAM(7, 0), MAKELPARAM(screen_x, screen_y));
    PostMessageW(hwnd, 0x0247 /* WM_POINTERUP */, MAKEWPARAM(7, 0), MAKELPARAM(screen_x, screen_y));

    /* 5. Unicode text: BMP 'H', surrogate pair U+1F600 (0xD83D + 0xDE00), lone high surrogate + WM_KILLFOCUS + 'A', WM_UNICHAR U+1F601 */
    PostMessageW(hwnd, WM_CHAR, (WPARAM)'H', 0);
    PostMessageW(hwnd, WM_CHAR, (WPARAM)0xD83Du, 0);
    PostMessageW(hwnd, WM_CHAR, (WPARAM)0xDE00u, 0);
    PostMessageW(hwnd, WM_CHAR, (WPARAM)0xD83Du, 0);
    PostMessageW(hwnd, WM_KILLFOCUS, 0, 0);
    PostMessageW(hwnd, WM_CHAR, (WPARAM)'A', 0);
    PostMessageW(hwnd, WM_UNICHAR, (WPARAM)0x1F601u, 0);

    /* 6. WM_SYSKEYDOWN Alt+S activates AccessKey "S" */
    PostMessageW(hwnd, WM_SYSKEYDOWN, (WPARAM)'S', (LPARAM)(1L << 29));

    /* 7. WM_DPICHANGED updates DPI and router scale to 1.5x (144 DPI) */
    PostMessageW(hwnd, WM_DPICHANGED, MAKEWPARAM(144, 144), (LPARAM)&g_dpi_rect);

    /* 8. Close cleanly */
    PostMessageW(hwnd, WM_CLOSE, 0, 0);
}

int im_main(void) {
    win_test_ctx ctx;
    for (size_t i = 0; i < sizeof(ctx); i++) ((uint8_t *)&ctx)[i] = 0;

    im_window win = {
        .title = L"WindowInputTest",
        .width = 240,
        .height = 160,
        .user = &ctx,
        .paint = on_paint,
        .event = on_event,
    };
    im_host host;
    im_win_host_init(&host, &win);
    im_allocator alloc = { host.alloc, host.realloc, host.free, host.ctx };
    if (!im_tree_init(&ctx.tree, alloc)) return 2;
    im_node *root = im_tree_create_node(&ctx.tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){ 0, 0, 240 * IM_ONE, 160 * IM_ONE };
    ctx.tree.root = root;
    ctx.btn = im_tree_create_node(&ctx.tree, IM_ELEM_BUTTON, "btn");
    ctx.btn->absolute_rect = (im_rect){ 20 * IM_ONE, 20 * IM_ONE, 140 * IM_ONE, 60 * IM_ONE };
    im_node_set_access_key(ctx.btn, "S");
    im_tree_append_child(&ctx.tree, root, ctx.btn);
    im_focus_init(&ctx.fm, &ctx.tree);
    im_input_router_init(&ctx.router, &ctx.tree, &ctx.fm, IM_ONE);
    im_input_router_set_handler(&ctx.router, on_routed, &ctx);

    bool ran = im_window_run(&win, false);
    bool ok = ran &&
              (ctx.router.click_count == 2u) &&
              (ctx.cancel_count == 1) &&
              (ctx.wheel_v == 120) &&
              (ctx.wheel_h == -120) &&
              (ctx.text_count == 4 &&
               ctx.text_cps[0] == 'H' &&
               ctx.text_cps[1] == 0x1F600u &&
               ctx.text_cps[2] == 'A' &&
               ctx.text_cps[3] == 0x1F601u) &&
              (ctx.access_hits == 1) &&
              (ctx.dpi_events == 1 && ctx.last_dpi == 144 && ctx.router.scale == (IM_ONE + IM_ONE / 2));

    im_input_router_destroy(&ctx.router);
    im_focus_destroy(&ctx.fm);
    im_tree_destroy(&ctx.tree);

    if (ok) {
        print_str("test_window_input: ALL PASSED\n");
        return 0;
    }
    print_str("test_window_input: FAILED\n");
    return 1;
}
