/* The kit's own text boxes for the screen reader of text_reader.c, on the page that reference/ReaderTrace.cs builds with real ones:
   text_reader_host <font> <script> <answers> [reveal]. Windows only. */
#include <impossible/uia.h>
#include <impossible/window.h>
#include <stdlib.h>
#include <string.h>
#include "controls/text_box.h"
#include "host.h"
#include "peer.h"
#include "text_reader.h"
#include "window_state.h"

enum { WORDS, LINES, EMPTY, STILL, SECRET, RIGHT, BOXES };
#define WM_PRESS (WM_APP + 60)
#define WM_ENDED (WM_APP + 61)
#define FX(n) ((im_fixed)((n) * IM_ONE))

static const struct { const char *id, *text; int x, y, w, h; } PAGE[BOXES] = {
    [WORDS] = {"words", "The quick, brown-fox  jumps_over 3.14 don't (a+b) \xc3\xa9t\xc3\xa9 \xe6\x97\xa5\xe6\x9c\xac\xe8\xaa\x9e \xf0\x9f\x98\x80\xf0\x9f\x98\x81 end.", 40, 40, 420, 32},
    [LINES] = {"lines", "First line here\nSecond, a longer line that has to wrap because the box is narrow\n\nFourth\nFifth line", 40, 100, 300, 100},
    [EMPTY] = {"empty", "", 40, 220, 200, 32},
    [STILL] = {"fixed", "Read only text", 40, 280, 200, 32},
    [SECRET] = {"secret", "hunter", 40, 340, 200, 32},
    [RIGHT] = {"right", "\xd7\xa9\xd7\x9c\xd7\x95\xd7\x9d abc", 40, 400, 200, 32},
};

static struct {
    im_window window;
    im_peer_tree peers;
    im_peer_id root, ids[BOXES];
    im_text_box boxes[BOXES];
    im_font font;
    WNDPROC before;
    int focus;
    FILE *script, *out;
    bool fine;
} g = {.focus = -1};

void *im_alloc(size_t n) { return calloc(1, n); }
void im_free(void *p) { free(p); }
static void *take(void *ctx, size_t n) { (void)ctx; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }
static void paint(im_window *w, im_canvas *c) { (void)w; (void)c; }

static void give_focus(int n) {
    if (g.focus == n) return;
    if (g.focus >= 0) im_text_box_set_focus(&g.boxes[g.focus], false, GetTickCount());
    g.focus = n;
    im_text_box_set_focus(&g.boxes[n], true, GetTickCount());
    (void)im_peer_set_focus(&g.peers, g.ids[n]);
}

static bool asked_for_focus(im_window *w, im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    (void)w; (void)tree; (void)ctx;
    for (int n = 0; n < BOXES; n++) if (g.ids[n] == id) { give_focus(n); return true; }
    return false;
}

static LRESULT CALLBACK hear(HWND hwnd, UINT msg, WPARAM wide, LPARAM low) {
    if (msg == WM_PRESS && g.focus >= 0) {
        im_text_box *box = &g.boxes[g.focus];
        bool repaint = false;
        const uint32_t mods = (HIWORD(wide) & TEXT_READER_CTRL ? IM_INPUT_MOD_CTRL : 0u) | (HIWORD(wide) & TEXT_READER_SHIFT ? IM_INPUT_MOD_SHIFT : 0u);
        const im_input_event key = {.kind = low ? IM_INPUT_TEXT : IM_INPUT_KEY_DOWN, .key = low ? 0 : LOWORD(wide), .codepoint = (uint32_t)low, .mods = mods};
        (void)im_text_box_on_event(box, &key, box->bounds, IM_ONE, NULL, GetTickCount(), &repaint);
        return 0;
    }
    if (msg == WM_ENDED) { PostQuitMessage(0); return 0; }
    return CallWindowProcW(g.before, hwnd, msg, wide, low);
}

static void press(void *ctx, int vk, unsigned mods, wchar_t ch) { (void)SendMessageW(ctx, WM_PRESS, MAKEWPARAM(vk, mods), ch); }

static DWORD WINAPI read_it(void *hwnd) {
    g.fine = text_reader_run(hwnd, g.script, g.out, press, hwnd);
    PostMessageW(hwnd, WM_ENDED, 0, 0);
    return 0;
}

#define NEED(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(int argc, char **argv) {
    NEED(argc > 3);
    static uint8_t bytes[1 << 20];
    FILE *file = fopen(argv[1], "rb");
    NEED(file);
    const size_t size = fread(bytes, 1, sizeof bytes, file);
    fclose(file);
    NEED(im_font_init(&g.font, bytes, size));
    NEED((g.script = fopen(argv[2], "rb")) && (g.out = fopen(argv[3], "wb")));
    g.window = (im_window){.title = L"Boxes for a screen reader", .width = 520, .height = 460, .paint = paint};
    NEED(im_window_open(&g.window, true));
    const im_allocator alloc = {take, grow, give, NULL};
    im_palette palette = {.theme = IM_LIGHT};
    NEED(im_peer_tree_init(&g.peers, alloc) == IM_PEER_OK);
    NEED(im_peer_create(&g.peers, IM_PEER_NONE, &(im_peer_desc){.role = IM_ROLE_WINDOW, .explicit_name = "Boxes", .state_flags = IM_PEER_STATE_ENABLED, .bounds = {0, 0, FX(520), FX(460)}}, &g.root) == IM_PEER_OK);
    for (int n = 0; n < BOXES; n++) {
        im_text_box *box = &g.boxes[n];
        NEED(im_text_box_init(box, alloc, NULL, &palette));
        im_text_box_set_font(box, &g.font, FX(14));
        if (n == LINES) im_text_box_set_lines(box, true, true, 0);
        if (n == RIGHT) im_text_box_set_rtl(box, true);
        NEED(im_text_box_set_text(box, PAGE[n].text, strlen(PAGE[n].text), 0));
        im_text_box_select(box, 0, 0);
        if (n == STILL) im_text_box_set_read_only(box, true, 0);
        im_text_box_layout(box, (im_rect){FX(PAGE[n].x), FX(PAGE[n].y), FX(PAGE[n].x + PAGE[n].w), FX(PAGE[n].y + PAGE[n].h)}, IM_ONE, 0);
        NEED(im_text_box_create_peer(box, &g.peers, g.root, &g.ids[n]) == IM_PEER_OK);
        NEED(im_peer_set_automation_id(&g.peers, g.ids[n], PAGE[n].id, strlen(PAGE[n].id)) == IM_PEER_OK);
        if (n == SECRET) NEED(im_peer_set_state_flags(&g.peers, g.ids[n], IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE | IM_PEER_STATE_PASSWORD) == IM_PEER_OK);
    }
    NEED(im_uia_attach(&g.window, &g.peers));
    im_uia_set_focus_callback(&g.window, asked_for_focus, NULL);
    const HWND hwnd = g.window.state->native;
    NEED(hwnd);
    g.before = (WNDPROC)SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)hear);
    const HANDLE reader = CreateThread(NULL, 0, read_it, hwnd, 0, NULL);
    NEED(reader);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    NEED(WaitForSingleObject(reader, 10000) == WAIT_OBJECT_0);
    CloseHandle(reader);
    fclose(g.out);
    fclose(g.script);
    im_uia_detach(&g.window);
    for (int n = 0; n < BOXES; n++) im_text_box_destroy(&g.boxes[n]);
    im_window_close(&g.window);
    im_peer_tree_destroy(&g.peers);
    NEED(g.fine);
    return 0;
}
