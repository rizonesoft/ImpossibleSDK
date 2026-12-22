/* A window of eight buttons for tools/program_limits.py. Each argument plants one fault:
   --wait N, --first-wait N, --event-wait N and --start-wait N sleep in each paint, in the first one, before an event is
   handled and before the window, --full paints the whole window for every hover,
   --timer wakes without end, --work keeps a second thread busy a fifth of the time without a timer,
   --lose-memory, --lose-handle, --lose-bitmap and --lose-window keep something for each event, --warm keeps memory and
   handles only for the first 50 events, --late loses handles from event 1,000 on, --still reacts to nothing,
   --hang stops answering at the tenth event, --end leaves there. */
#include <impossible/base.h>
#include <impossible/thread.h>
#include <impossible/window.h>
#include <windows.h>

static int g_wait, g_first_wait, g_event_wait, g_start_wait, g_hover = -1, g_pressed = -1, g_keys, g_events;
static bool g_full, g_timer, g_memory, g_handle, g_bitmap, g_window, g_warm, g_late, g_work, g_still, g_hang, g_end;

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
    im_window_invalidate(window, 0, 0, 8, 8);
}

static void show(im_window *window, int index) {
    if (index < 0) return;
    im_dirty_rect r = button(window, index);
    if (g_full) r = (im_dirty_rect){0, 0, window->last_width, window->last_height};
    im_window_invalidate(window, r.left, r.top, r.right, r.bottom);
}

static bool receive(im_window *window, const im_event *event) {
    if (g_still) return false;
    if (g_event_wait) Sleep((DWORD)g_event_wait);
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
    }
    if (before == -2) return false;
    g_events++;
    if (g_hang && g_events == 10) Sleep(INFINITE);
    if (g_end && g_events == 10) ExitProcess(7);
    if (g_memory || (g_warm && g_events <= 50)) *(volatile char *)VirtualAlloc(NULL, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE) = 1;
    if (g_handle || (g_warm && g_events <= 50) || (g_late && g_events >= 1000)) (void)CreateEventW(NULL, FALSE, FALSE, NULL);
    if (g_bitmap) (void)CreateBitmap(8, 8, 1, 1, NULL);
    if (g_window && g_events % 4 == 0) (void)CreateWindowExW(0, L"STATIC", NULL, 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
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
        while (now.QuadPart - start.QuadPart < second.QuadPart / 50);
        Sleep(80);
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
        {L"--lose-window", NULL, &g_window}, {L"--warm", NULL, &g_warm}, {L"--late", NULL, &g_late}, {L"--work", NULL, &g_work}, {L"--end", NULL, &g_end},
        {L"--still", NULL, &g_still}, {L"--hang", NULL, &g_hang}};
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
    if (g_work) CreateThread(NULL, 0, work, NULL, 0, NULL);
    if (g_start_wait) Sleep((DWORD)g_start_wait);
    im_window window = {.title = L"Input time", .width = 480, .height = 320, .paint = draw, .event = receive, .tick = tick};
    return im_window_run(&window, false) ? 0 : 1;
}
