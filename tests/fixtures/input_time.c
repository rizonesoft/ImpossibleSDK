/* A window of eight buttons for tools/program_limits.py. Each argument plants one fault:
   --wait N, --first-wait N, --event-wait N and --start-wait N sleep in each paint, in the first one, before an event is
   handled and before the window, --full paints the whole window for every hover,
   --timer wakes without end, --work keeps a second thread busy a fifth of the time without a timer,
   --murmur lets one work for 1 ms in each second, --brief starts one for that which then ends,
   --stop keeps a handle for each 30 keys up to key 2,800, and --fill 4 KB for each 7 keys up to there,
   --paint takes and gives back blocks of ever other sizes from the memory of the kit, as a painter does in each picture,
   --defer N draws the answer to an input only N ms after it, --lose-memory, --lose-handle, --lose-bitmap and
   --lose-window keep one thing for each key, and so for each action of the tool, --warm keeps memory and handles only
   for the first 50 keys, --late loses handles from key 601 on, --still reacts to nothing, --hang N stops answering a
   moment after key N, --end N leaves there, --clock draws its corner each second and sets that clock again at every
   event, and --write leaves the folder of the user settings in a file with a relative path. */
#include <impossible/base.h>
#include <impossible/thread.h>
#include <impossible/win_host.h>
#include <impossible/window.h>
#include "host.h"
#include <windows.h>

static int g_wait, g_first_wait, g_event_wait, g_start_wait, g_defer, g_hang, g_end, g_hover = -1, g_pressed = -1, g_keys;
static bool g_full, g_timer, g_memory, g_handle, g_bitmap, g_window, g_warm, g_late, g_work, g_murmur, g_brief, g_stop, g_still, g_asked, g_clock, g_write, g_fill, g_paint;
static im_host g_host;

static im_dirty_rect button(const im_window *window, int index) {
    int w = window->last_width / 4, h = window->last_height / 2;
    return (im_dirty_rect){index % 4 * w + 6, index / 4 * h + 6, index % 4 * w + w - 6, index / 4 * h + h - 6};
}

static void draw(im_window *window, im_canvas *canvas) {
    if (g_wait) Sleep((DWORD)g_wait);
    if (g_first_wait) Sleep((DWORD)g_first_wait);
    g_first_wait = 0;
    for (int y = canvas->dirty.top; y < canvas->dirty.bottom; y++) {
        for (int x = canvas->dirty.left; x < canvas->dirty.right; x++) {
            int w = canvas->width / 4, h = canvas->height / 2, index = x / w + y / h * 4;
            bool in = x % w >= 6 && x % w < w - 6 && y % h >= 6 && y % h < h - 6;
            uint32_t color = !in ? 0x202020u : index == g_pressed ? 0x3060A0u : index == g_hover ? 0x505050u : 0x383838u;
            canvas->pixels[y * canvas->width + x] = in && index == g_keys % 8 ? color + 0x101010u : color;
        }
    }
    if (g_timer) im_window_request_frame(window, 15);
}

static void tick(im_window *window) {
    if (g_hang && g_keys >= g_hang) Sleep(INFINITE);
    if (g_end && g_keys >= g_end) ExitProcess(7);
    if (g_asked) im_window_invalidate(window, 0, 0, window->last_width, window->last_height);
    else if (g_timer || g_clock) im_window_invalidate(window, 0, 0, 8, 8);
    g_asked = false;
    if (g_clock) im_window_request_frame(window, 1000);
}

static void show(im_window *window, int index) {
    if (index < 0) return;
    if (g_defer) {
        g_asked = true;
        im_window_request_frame(window, g_defer);
        return;
    }
    im_dirty_rect r = button(window, index);
    if (g_full) r = (im_dirty_rect){0, 0, window->last_width, window->last_height};
    im_window_invalidate(window, r.left, r.top, r.right, r.bottom);
}

/* 20 blocks at a time of one size, and every 40 keys the next size: 70 sizes of 1 to 16 KB in 2,800 keys. */
static void paint_blocks(void) {
    void *blocks[20];
    size_t size = 1040u + (size_t)(g_keys / 40 * 219 % 15300);
    for (int i = 0; i < 20; i++) blocks[i] = im_host_alloc(&g_host, size);
    for (int i = 0; i < 20; i++) im_host_free(&g_host, blocks[i], size);
}

static void keep(void) {
    if (g_paint) paint_blocks();
    if (g_fill && g_keys <= 2800 && g_keys % 7 == 0) (void)im_host_alloc(&g_host, 4096u);  /* lost in the heap, where the memory of the kit is */
    if (g_memory || (g_warm && g_keys <= 50)) *(volatile char *)VirtualAlloc(NULL, g_memory ? 4096 : 40960, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE) = 1;
    if (g_handle || (g_warm && g_keys <= 50) || (g_late && g_keys > 600) || (g_stop && g_keys <= 2800 && g_keys % 30 == 0)) (void)CreateEventW(NULL, FALSE, FALSE, NULL);
    if (g_bitmap) (void)CreateBitmap(8, 8, 1, 1, NULL);
    if (g_window) (void)CreateWindowExW(0, L"STATIC", NULL, 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
}

static bool receive(im_window *window, const im_event *event) {
    if (g_still) return false;
    if (g_event_wait) Sleep((DWORD)g_event_wait);
    if (g_clock) im_window_request_frame(window, 1000);
    int before = -2;
    if (event->kind == IM_POINTER_MOVE && window->last_width >= 4 && window->last_height >= 2) {
        int index = event->x / (window->last_width / 4) + event->y / (window->last_height / 2) * 4;
        if (index != g_hover) { before = g_hover; g_hover = index; }
    } else if (event->kind == IM_POINTER_DOWN) {
        before = g_pressed = g_hover;
    } else if (event->kind == IM_POINTER_UP) {
        before = g_hover;
        g_pressed = -1;
    } else if (event->kind == IM_KEY_DOWN) {
        show(window, g_keys % 8);
        before = ++g_keys % 8;
        if ((g_hang && g_keys == g_hang) || (g_end && g_keys == g_end)) im_window_request_frame(window, 1);
        keep();
    }
    if (before == -2) return false;
    show(window, before);
    show(window, g_hover);
    return false;
}

static DWORD WINAPI work(void *unused) {
    (void)unused;
    for (;;) {
        LARGE_INTEGER now, start, second;
        QueryPerformanceFrequency(&second);
        QueryPerformanceCounter(&start);
        do QueryPerformanceCounter(&now);
        while (now.QuadPart - start.QuadPart < second.QuadPart / (g_murmur || g_brief ? 1000 : 50));
        if (g_brief) return 0;
        Sleep(g_murmur ? 999 : 80);
    }
}

static DWORD WINAPI hire(void *unused) {
    (void)unused;
    for (;; Sleep(999)) {
        HANDLE one = CreateThread(NULL, 0, work, NULL, 0, NULL);
        if (one) CloseHandle(one);
    }
}

static bool next_is(const wchar_t **at, const wchar_t *name, int *value) {
    const wchar_t *p = *at;
    while (*name && *p == *name) { p++; name++; }
    if (*name || (*p && *p != L' ')) return false;
    if (value) {
        *value = 0;
        while (*p == L' ') p++;
        while (*p >= L'0' && *p <= L'9') *value = *value * 10 + (*p++ - L'0');
    }
    *at = p;
    return true;
}

int im_main(void) {
    const struct { const wchar_t *name; int *value; bool *set; } known[] = {
        {L"--wait", &g_wait, NULL}, {L"--start-wait", &g_start_wait, NULL},
        {L"--first-wait", &g_first_wait, NULL}, {L"--event-wait", &g_event_wait, NULL}, {L"--full", NULL, &g_full}, {L"--timer", NULL, &g_timer},
        {L"--lose-memory", NULL, &g_memory}, {L"--lose-handle", NULL, &g_handle}, {L"--lose-bitmap", NULL, &g_bitmap},
        {L"--lose-window", NULL, &g_window}, {L"--warm", NULL, &g_warm}, {L"--late", NULL, &g_late}, {L"--work", NULL, &g_work},
        {L"--murmur", NULL, &g_murmur}, {L"--brief", NULL, &g_brief}, {L"--stop", NULL, &g_stop}, {L"--end", &g_end, NULL}, {L"--defer", &g_defer, NULL},
        {L"--clock", NULL, &g_clock}, {L"--write", NULL, &g_write}, {L"--fill", NULL, &g_fill}, {L"--paint", NULL, &g_paint},
        {L"--still", NULL, &g_still}, {L"--hang", &g_hang, NULL}};
    for (const wchar_t *at = im_command_line(); *at;) {
        size_t i = 0;
        for (; *at == L'-' && i < sizeof known / sizeof *known; i++) {
            if (!next_is(&at, known[i].name, known[i].value)) continue;
            if (known[i].set) *known[i].set = true;
            break;
        }
        while (*at && *at != L' ') at++;
        while (*at == L' ') at++;
    }
    if (g_work || g_murmur) CreateThread(NULL, 0, work, NULL, 0, NULL);
    if (g_brief) CreateThread(NULL, 0, hire, NULL, 0, NULL);
    if (g_start_wait) Sleep((DWORD)g_start_wait);
    if (g_write) {
        static wchar_t folder[32768]; /* the longest path of Windows */
        DWORD length = GetEnvironmentVariableW(L"LOCALAPPDATA", folder, ARRAYSIZE(folder)), done;
        HANDLE file = CreateFileW(L"input-time.txt", GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
        if (file != INVALID_HANDLE_VALUE) {
            WriteFile(file, folder, length * (DWORD)sizeof *folder, &done, NULL);
            WriteFile(file, L"\n", sizeof *folder, &done, NULL);
            length = GetModuleFileNameW(NULL, folder, ARRAYSIZE(folder));
            if (length && length < ARRAYSIZE(folder)) WriteFile(file, folder, length * (DWORD)sizeof *folder, &done, NULL);
            CloseHandle(file);
        }
    }
    im_window window = {.title = L"Input time", .width = 480, .height = 320, .paint = draw, .event = receive, .tick = tick};
    im_win_host_init(&g_host, &window);
    return im_window_run(&window, false) ? 0 : 1;
}
