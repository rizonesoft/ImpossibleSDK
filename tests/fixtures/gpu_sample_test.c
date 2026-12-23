/* Starts samples/gpu/main.c through its own im_main, on the card and with each thing that can go wrong, and drives its window
   with messages. The frames are held against numbers that are worked out here, and the two painters against each other.
   gpu-sample-test.exe card | software */
#include <windows.h>
#include <impossible/base.h>
#include <impossible/gpu.h>
#include <impossible/window.h>
#include <string.h>
#include "../../src/gpu/gpu_hooks.h"
#include "../../src/window_native.h"

void im_win_test_fail_next_create(int fail_flag);

enum { NOTHING = 0, CARD = 1, PROCESSOR = 2, FRAMES = 4 };
typedef struct frame {
    uint32_t *pixels;
    int width, height, by;
    float scale;
} frame;

static int g_faults;
static const char *g_case = "";
static frame g_seen;             /* What the window shows now. */
static im_window *g_window;      /* The one that was opened last. */
static im_window *g_had_card;    /* Had a frame of the card: Windows shows no other drawing in it. */
static int g_shown;              /* Frames that the card showed. */
static char g_said[512];
static void (*g_paint)(im_window *, im_canvas *);
static bool (*g_event)(im_window *, const im_event *);
static void (*g_script)(void);
static size_t g_room;            /* Pixels that g_seen has room for. */
static int g_empty;              /* Paints in which the card showed nothing. */
static int g_inside;             /* The script inside the loop: 2 until the drag was taken, 1 until the new window showed it, 0 when it closed that. */
static bool dragged_and_lost(void);

static size_t length_of(const char *text) {
    size_t length = 0;
    while (text[length]) length++;
    return length;
}

static bool same(const char *a, const char *b) {
    return length_of(a) == length_of(b) && !memcmp(a, b, length_of(a));
}

static bool print_number(int64_t value) {
    char text[24];
    size_t at = sizeof text - 1;
    uint64_t left = value < 0 ? (uint64_t)-value : (uint64_t)value;
    text[at] = 0;
    do text[--at] = (char)('0' + left % 10u);
    while (left /= 10u);
    if (value < 0) text[--at] = '-';
    return im_print(text + at);
}

static void fault(int line, const char *what, int64_t a, int64_t b) {
    if (++g_faults > 30) return;
    im_print("FAULT ");
    im_print(g_case);
    im_print(": line ");
    print_number(line);
    im_print(": ");
    im_print(what);
    im_print(" ");
    print_number(a);
    im_print(" ");
    print_number(b);
    im_print("\n");
}
#define HOLDS(what) do { if (!(what)) fault(__LINE__, #what, 0, 0); } while (0)
#define SAME(a, b) do { int64_t a_ = (int64_t)(a), b_ = (int64_t)(b); if (a_ != b_) fault(__LINE__, #a, a_, b_); } while (0)

/* What the sample calls. */

static bool make_room(int width, int height) {
    size_t need = (size_t)width * (size_t)height;
    if (need <= g_room) return true;
    im_free(g_seen.pixels);
    g_seen.pixels = im_alloc(need * 4u);
    g_room = g_seen.pixels ? need : 0;
    HOLDS(g_seen.pixels);
    return g_seen.pixels != NULL;
}

static void keep(const uint32_t *pixels, int width, int height, int by) {
    if (!make_room(width, height)) return;
    g_seen.width = width;
    g_seen.height = height;
    g_seen.by = by;
    if (pixels) memcpy(g_seen.pixels, pixels, (size_t)width * (size_t)height * 4u);
}

static im_gpu_status seen_present(im_gpu_canvas *canvas, bool wait) {
    int width, height;
    im_gpu_canvas_size(canvas, &width, &height);
    if (make_room(width, height)) SAME(im_gpu_canvas_read(canvas, g_seen.pixels, g_room * 4u, (size_t)width * 4u), IM_GPU_OK);
    im_gpu_status status = im_gpu_canvas_present(canvas, wait);
    if (status == IM_GPU_OK || status == IM_GPU_HIDDEN) {
        keep(NULL, width, height, CARD);
        g_had_card = g_window;
        g_shown++;
    } else {
        g_seen.by = NOTHING;
    }
    return status;
}

static void seen_paint(im_window *window, im_canvas *canvas) {
    int before = g_shown;
    /* Windows may ask for a frame at any time, so what counts is what the sample did, never how many frames it drew. */
    if (g_inside == 2 && dragged_and_lost()) g_inside = 1;
    g_seen.scale = canvas->scale;
    g_paint(window, canvas);
    if (g_shown == before) g_empty++;
    if (g_shown == before && window->state) keep(canvas->pixels, canvas->width, canvas->height, window == g_had_card ? NOTHING : PROCESSOR);
    if (g_inside == 1 && g_seen.by == PROCESSOR && window->state) {
        g_inside = 0;
        PostMessageW(im_window_native(window), WM_CLOSE, 0, 0);
    }
}

/* Inside the loop of the sample nobody can turn the messages of the computer's pointer away, so they end here: a drag of
   the script goes to one place. */
static bool seen_event(im_window *window, const im_event *event) {
    int x = (int)(500 * g_seen.scale + 0.5f), y = (int)(140 * g_seen.scale + 0.5f);
    if (g_inside && event->kind == IM_POINTER_MOVE && (event->x != x || event->y != y)) return false;
    return g_event(window, event);
}

static bool seen_open(im_window *window, bool activate) {
    g_paint = window->paint;
    window->paint = seen_paint;
    g_event = window->event;
    window->event = seen_event;
    if (!im_window_open(window, activate)) return false;
    g_window = window;
    return true;
}

/* The script sends what its person does. A mouse message that waits comes from the pointer of the computer: Windows posts one
   when a window comes back or changes its size under it, and a drag would go there. */
static void turn_messages(void) {
    MSG message;
    while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
        if (message.message < WM_MOUSEFIRST || message.message > WM_MOUSELAST) DispatchMessageW(&message);
    }
}

/* The script, and then somebody closes the window. */
static bool seen_loop(void) {
    turn_messages();
    g_script();
    if (g_window->state && !g_inside) PostMessageW(im_window_native(g_window), WM_CLOSE, 0, 0);
    return im_window_run_loop();
}

static bool seen_print(const char *text) {
    size_t have = length_of(g_said), more = length_of(text);
    if (have + more < sizeof g_said) memcpy(g_said + have, text, more + 1);
    return true;
}

#define im_main sample_main
#define im_gpu_canvas_present seen_present
#define im_window_open seen_open
#define im_window_run_loop seen_loop
#define im_print seen_print
#include "../../samples/gpu/main.c"
#undef im_main
#undef im_print

static const char ON_CARD[] = "drawing with Direct3D\n";

static HWND native(void) { return im_window_native(g_window); }
static sample *it(void) { return g_window->user; }

static bool has(const char *text) {
    size_t length = length_of(text);
    for (const char *at = g_said; *at; at++) {
        if (!memcmp(at, text, length)) return true;
        if (length_of(at) <= length) break;
    }
    return false;
}

/* What a person does. Places are at 96 DPI. */

static LPARAM place(float x, float y) {
    return MAKELPARAM((int)(x * g_seen.scale + 0.5f), (int)(y * g_seen.scale + 0.5f));
}

static void press(float x, float y) { SendMessageW(native(), WM_LBUTTONDOWN, MK_LBUTTON, place(x, y)); }
static void move(float x, float y, bool pressed) { SendMessageW(native(), WM_MOUSEMOVE, pressed ? MK_LBUTTON : 0, place(x, y)); turn_messages(); }
static void let_go(float x, float y) { SendMessageW(native(), WM_LBUTTONUP, 0, place(x, y)); turn_messages(); }

static void grow(int by) {
    RECT now;
    GetWindowRect(native(), &now);
    SetWindowPos(native(), NULL, 0, 0, now.right - now.left + by, now.bottom - now.top + by, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    turn_messages();
}

/* The frame. */

static int apart(uint32_t a, uint32_t b) {
    int most = 0;
    for (int shift = 0; shift < 24; shift += 8) {
        int one = (int)(a >> shift & 255u) - (int)(b >> shift & 255u);
        if (one < 0) one = -one;
        if (one > most) most = one;
    }
    return most;
}

static void is_at(int line, float x, float y, uint32_t want) {
    int px = (int)(x * g_seen.scale + 0.5f), py = (int)(y * g_seen.scale + 0.5f);
    if (px >= g_seen.width || py >= g_seen.height) { fault(line, "outside", px, py); return; }
    uint32_t got = g_seen.pixels[(size_t)py * (size_t)g_seen.width + (size_t)px] & 0xFFFFFFu;
    if (apart(got, want) > 2) fault(line, "pixel", got, want);
}

/* Each layer alone, each overlap, the ground and the corner of the disc. The numbers are the layers of the sample by hand:
   the amber one has 180 of 255 and the red one 210. The disc was moved by (dx, dy). */
static void scene_is(int line, int by, float dx, float dy) {
    if (g_seen.by != by) fault(line, "drawn by", g_seen.by, by);
    RECT area;
    GetClientRect(native(), &area);
    if (g_seen.width != area.right || g_seen.height != area.bottom) fault(line, "size", g_seen.width, area.right);
    is_at(line, 20, 20, 0x1E2430);
    is_at(line, 100, 80, 0x2F6FDE);
    is_at(line, 250, 180, 0xB9946A);
    is_at(line, 220, 260, 0xB47E37);
    is_at(line, 470 + dx, 100 + dy, 0xC24262);
    is_at(line, 400, 180, dx < 60 ? 0xDC5263 : 0xB47E37); /* The disc leaves it on its way. */
    if (dx == 0) is_at(line, 335, 65, 0x1E2430);
    else is_at(line, 470, 100, 0x1E2430); /* Where it was. */
}
#define SCENE(by, dx, dy) scene_is(__LINE__, by, dx, dy)

/* The whole life of the window, with four frames for the comparison of the painters. */
static frame g_card[FRAMES], g_processor[FRAMES];
static frame *g_to;
static int g_by;

static void remember(int i) {
    size_t bytes = (size_t)g_seen.width * (size_t)g_seen.height * 4u;
    im_free(g_to[i].pixels);
    g_to[i] = g_seen;
    g_to[i].pixels = im_alloc(bytes);
    HOLDS(g_to[i].pixels);
    if (g_to[i].pixels) memcpy(g_to[i].pixels, g_seen.pixels, bytes);
}

static void life(void) {
    int by = g_by;
    SCENE(by, 0, 0);
    remember(0);
    press(470, 100);
    move(500, 140, true);
    SCENE(by, 30, 40);
    SendMessageW(native(), WM_RBUTTONDOWN, MK_LBUTTON | MK_RBUTTON, place(500, 140)); /* Another button changes nothing. */
    SendMessageW(native(), WM_RBUTTONUP, MK_LBUTTON, place(500, 140));
    move(530, 190, true);
    let_go(530, 190);
    SCENE(by, 60, 90);
    remember(1);
    move(300, 100, false); /* Nobody holds it any more. */
    SCENE(by, 60, 90);
    press(20, 20); /* The ground cannot be dragged. */
    move(120, 120, true);
    let_go(120, 120);
    SCENE(by, 60, 90);
    press(530, 190); /* And a drag that Windows takes away ends. */
    SendMessageW(native(), WM_CAPTURECHANGED, 0, 0);
    move(300, 100, true);
    let_go(300, 100);
    SCENE(by, 60, 90);
    press(530, 190); /* As does one from which the person goes to another program. */
    SendMessageW(native(), WM_KILLFOCUS, 0, 0);
    move(300, 100, true);
    let_go(300, 100);
    SCENE(by, 60, 90);
    grow(90);
    SCENE(by, 60, 90);
    remember(2);
    ShowWindow(native(), SW_MINIMIZE);
    turn_messages();
    ShowWindow(native(), SW_RESTORE);
    turn_messages();
    SCENE(by, 60, 90);
    if (by == CARD) { /* As behind the lock screen: nobody sees the frame, and the card goes on. */
        im_test_gpu_answer_next("IDXGISwapChain1_Present", 0x087A0001, 0);
        press(530, 190);
        PostMessageW(native(), WM_MOUSEMOVE, 0, place(300, 300)); /* The pointer of the computer, where a window comes back under it. */
        move(470, 100, true);
        let_go(470, 100);
        SCENE(CARD, 0, 0);
        press(470, 100);
        move(530, 190, true);
        let_go(530, 190);
    }
    grow(-60);
    SCENE(by, 60, 90);
    remember(3);
}

/* One start of the sample. */
static int run(const char *name, void (*script)(void)) {
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    g_case = name;
    g_script = script;
    g_said[0] = 0;
    g_window = g_had_card = NULL;
    g_seen.by = NOTHING;
    int code = sample_main();
    SAME(im_window_open_count(), 0);
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    SAME(after.after_loss, 0);
    SAME(after.device_acquired, after.device_released);
    SAME(after.context_acquired, after.context_released);
    SAME(after.factory_acquired, after.factory_released);
    im_test_gpu_answer_next(NULL, 0, 0);
    return code;
}

static uint32_t devices(void) {
    im_test_gpu_stats now;
    im_test_gpu_get_stats(&now, false);
    return now.device_acquired;
}

/* The device goes while a drag is shown, and while the size changes, again and again. */
static void losses(void) {
    uint32_t had = devices();
    float dx = 0, dy = 0;
    for (int i = 0; i < 20 && !g_faults; i++) {
        im_test_gpu_remove_device(it()->gpu, IM_GPU_REMOVED_AT_PRESENT);
        press(470 + dx, 100 + dy);
        float to_x = i % 2 ? 0 : 60, to_y = i % 2 ? 0 : 90;
        int shown = g_shown, empty = g_empty;
        move(470 + to_x, 100 + to_y, true);
        dx = to_x;
        dy = to_y;
        HOLDS(g_shown > shown && g_empty == empty); /* That very frame, not the next one, which Windows may ask for when it watches the new canvas. */
        SCENE(CARD, dx, dy);
        let_go(470 + dx, 100 + dy);
        im_test_gpu_remove_device(it()->gpu, IM_GPU_REMOVED_AT_RESIZE);
        grow(i % 2 ? -30 : 30);
        SCENE(CARD, dx, dy);
        SAME(devices(), had + (uint32_t)i * 2u + 2u);
    }
    SAME(it()->open, 0);
}

/* The window that takes over: at the place of the first, on the processor, and it works. */
static RECT g_place;
static HWND g_first;

static void about_to_move(void) {
    g_first = native();
    GetWindowRect(g_first, &g_place);
}

static void moved(float dx, float dy) {
    turn_messages();
    RECT now;
    SAME(it()->open, 1);
    HOLDS(native() != g_first && !IsWindow(g_first));
    SAME(im_window_open_count(), 1);
    GetWindowRect(native(), &now);
    HOLDS(!memcmp(&now, &g_place, sizeof now));
    HOLDS(IsWindowVisible(native()));
    SCENE(PROCESSOR, dx, dy);
    press(470 + dx, 100 + dy);
    move(530, 190, true);
    let_go(530, 190);
    SCENE(PROCESSOR, 60, 90);
    grow(50);
    SCENE(PROCESSOR, 60, 90);
}

static void lost_for_good_at_present(void) {
    about_to_move();
    im_test_gpu_remove_device(it()->gpu, IM_GPU_REMOVED_AT_PRESENT);
    im_test_gpu_set_open_fault(IM_GPU_FAULT_FEATURE_LEVEL);
    press(470, 100);
    move(500, 140, true);
    moved(30, 40);
}

static void lost_while_it_grows(void) {
    im_test_gpu_remove_device(it()->gpu, IM_GPU_REMOVED_AT_RESIZE);
    about_to_move();
    g_place.right += 40;
    g_place.bottom += 40;
    grow(40);
}

static void lost_for_good_at_resize(void) {
    im_test_gpu_set_open_fault(IM_GPU_FAULT_FEATURE_LEVEL);
    lost_while_it_grows();
    moved(0, 0);
}

static void lost_for_good_maximized(void) {
    about_to_move();
    RECT whole;
    ShowWindow(native(), SW_MAXIMIZE);
    turn_messages();
    GetWindowRect(native(), &whole);
    im_test_gpu_remove_device(it()->gpu, IM_GPU_REMOVED_AT_PRESENT);
    im_test_gpu_set_open_fault(IM_GPU_FAULT_FEATURE_LEVEL);
    press(470, 100);
    move(500, 140, true);
    turn_messages();
    RECT now;
    HOLDS(native() != g_first && im_window_get_state(g_window) == IM_WINDOW_MAXIMIZED);
    GetWindowRect(native(), &now);
    HOLDS(!memcmp(&now, &whole, sizeof now));
    SCENE(PROCESSOR, 30, 40);
    ShowWindow(native(), SW_RESTORE);
    moved(30, 40);
}

/* A new device comes and refuses what is made with it. */
static const char *g_refused;
static void lost_and_refused(void) {
    uint32_t had = devices();
    im_test_gpu_fail_next(g_refused);
    lost_while_it_grows();
    SAME(devices(), had + 1);
    moved(0, 0);
}

/* The new device goes as well, before its first frame: that is no way to go on, so nobody asks for a third. */
static void lost_twice(void) {
    uint32_t had = devices();
    about_to_move();
    im_test_gpu_answer_next("IDXGISwapChain1_Present", (int32_t)0x887A0005, 0);
    im_test_gpu_answer_next("IDXGISwapChain1_Present", (int32_t)0x887A0005, 0);
    press(470, 100);
    move(500, 140, true);
    SAME(devices(), had + 1);
    moved(30, 40);
}

/* A refusal that is no loss, after frames of the card. */
static void refused_later(void) {
    about_to_move();
    im_test_gpu_fail_next("IDXGISwapChain1_Present");
    press(470, 100);
    move(500, 140, true);
    moved(30, 40);
}

/* All of it in the message loop of the sample itself, which must not end between the two windows. */
static bool dragged_and_lost(void) {
    if (it()->layers[2].x == start[2].x) return false;
    im_test_gpu_remove_device(it()->gpu, IM_GPU_REMOVED_AT_PRESENT);
    return true;
}

static void inside_the_loop(void) {
    (void)im_window_invalidate(g_window, 0, 0, 32767, 32767);
    im_test_gpu_set_open_fault(IM_GPU_FAULT_FEATURE_LEVEL);
    PostMessageW(native(), WM_LBUTTONDOWN, MK_LBUTTON, place(470, 100));
    PostMessageW(native(), WM_PAINT, 0, 0); /* A frame that nobody waits for, before the drag. */
    PostMessageW(native(), WM_MOUSEMOVE, MK_LBUTTON, place(500, 140));
    PostMessageW(native(), WM_MOUSEMOVE, MK_LBUTTON, place(600, 300)); /* The pointer of the computer, before the frame. */
    g_inside = 2;
}

static void no_second_window(void) {
    im_test_gpu_fail_next("IDXGISwapChain1_Present");
    im_win_test_fail_next_create(1);
    press(470, 100);
    move(500, 140, true);
    turn_messages();
    SAME(im_window_open_count(), 0);
}

int im_main(void) {
    bool card = im_has_argument(L"card");
    im_gpu *gpu = NULL;
    im_test_gpu_use_driver(card ? IM_GPU_DRIVER_CARD : IM_GPU_DRIVER_SOFTWARE);
    if (im_gpu_open(&gpu) != IM_GPU_OK) {
        im_print(card ? "no graphics card\n" : "no software device\n");
        return card ? 3 : 1;
    }
    im_gpu_close(gpu);
    g_to = g_card;
    g_by = CARD;
    SAME(run("the card", life), 0);
    HOLDS(same(g_said, ON_CARD));

    static const struct { const char *name, *call, *says; im_test_gpu_fault fault; } starts[] = {
        { "no d3d11.dll", NULL, "drawing on the processor: no_dll\n", IM_GPU_FAULT_LOAD_D3D11 },
        { "no dxgi.dll", NULL, "drawing on the processor: no_dll\n", IM_GPU_FAULT_LOAD_DXGI },
        { "no export", NULL, "drawing on the processor: no_export\n", IM_GPU_FAULT_EXPORT_D3D11 },
        { "no adapter", NULL, "drawing on the processor: no_feature_level\n", IM_GPU_FAULT_FEATURE_LEVEL },
        { "no canvas", "IDXGIFactory2_CreateSwapChainForHwnd", "drawing on the processor: failed\n", IM_GPU_FAULT_NONE },
        { "no shader", "ID3D11Device_CreateVertexShader", "drawing on the processor: failed\n", IM_GPU_FAULT_NONE },
        { "no texture", "ID3D11Device_CreateTexture2D", "drawing on the processor: failed\n", IM_GPU_FAULT_NONE },
    };
    g_to = g_processor;
    g_by = PROCESSOR;
    for (int i = 0; i < (int)(sizeof starts / sizeof starts[0]); i++) {
        im_test_gpu_reset_loader_cache();
        im_test_gpu_set_open_fault(starts[i].fault);
        if (starts[i].call) im_test_gpu_fail_next(starts[i].call);
        SAME(run(starts[i].name, life), 0);
        HOLDS(same(g_said, starts[i].says));
        if (!same(g_said, starts[i].says)) im_print(g_said);
        SAME(g_window && g_had_card == NULL, 1);
        for (int k = 0; k < FRAMES; k++) {
            const frame *a = &g_card[k], *b = &g_processor[k];
            SAME(a->width, b->width);
            SAME(a->height, b->height);
            if (a->width != b->width || a->height != b->height || !a->pixels || !b->pixels) continue;
            int most = 0;
            for (size_t p = 0; p < (size_t)a->width * (size_t)a->height; p++) {
                int one = apart(a->pixels[p], b->pixels[p]);
                if (one > most) most = one;
            }
            if (most > 2) fault(__LINE__, "the painters differ by", most, k);
        }
    }

    SAME(run("20 losses at each moment", losses), 0);
    HOLDS(same(g_said, ON_CARD));
    SAME(run("lost for good at a present", lost_for_good_at_present), 0);
    HOLDS(has("drawing on the processor: no_feature_level\n"));
    SAME(run("lost for good at a change of size", lost_for_good_at_resize), 0);
    SAME(run("lost for good while maximized", lost_for_good_maximized), 0);
    static const char *const refused[] = { "ID3D11Device_CreateTexture2D", "ID3D11Device_CreatePixelShader", "IDXGIFactory2_CreateSwapChainForHwnd", "ID3D11Device_CreateBuffer" };
    for (int i = 0; i < 4; i++) {
        g_refused = refused[i];
        SAME(run(refused[i], lost_and_refused), 0);
        HOLDS(has("drawing on the processor: failed\n"));
    }
    SAME(run("lost twice", lost_twice), 0);
    HOLDS(has("drawing on the processor: lost\n"));
    SAME(run("refused after a frame", refused_later), 0);
    SAME(run("lost inside the loop", inside_the_loop), 0);
    SAME(g_seen.by, PROCESSOR);
    SAME(g_inside, 0);
    is_at(__LINE__, 500, 140, 0xC24262);
    is_at(__LINE__, 470, 100, 0x1E2430);
    is_at(__LINE__, 335, 65, 0x1E2430);
    SAME(run("no second window", no_second_window), 1);
    HOLDS(has("no new window: "));

    im_print(card ? "device: card\n" : "device: software\n");
    im_print(g_faults ? "gpu-sample-test failed\n" : "gpu-sample-test ok\n");
    return g_faults ? 1 : 0;
}
