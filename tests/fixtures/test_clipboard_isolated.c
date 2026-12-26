/* D07 T01 s44: copies that fail before and after the clipboard is cleared, and a clipboard that another program holds.
   It writes, so it runs only where tools/private_station.py put it: python3 tools/private_station.py -- <this program>. */
#include <impossible/base.h>
#include <impossible/clipboard.h>
#include <impossible/text.h>
#include <impossible/window.h>
#include "../../src/window_state.h"
#include "private_station.h"

#define CHECK(cond, msg) do { if (!(cond)) { im_print("FAIL: " msg "\n"); return 1; } } while (0)

static bool str_eq(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

static size_t cstr_len(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

static uint32_t parse_u32(const char *s) {
    uint32_t v = 0;
    while (*s >= '0' && *s <= '9') v = v * 10u + (uint32_t)(*s++ - '0');
    return v;
}

static uint64_t now_ms(void) { return GetTickCount64(); }

static uint64_t qpc_us(void) {
    LARGE_INTEGER freq, now;
    if (!QueryPerformanceFrequency(&freq) || freq.QuadPart <= 0 || !QueryPerformanceCounter(&now)) {
        return GetTickCount64() * 1000ULL;
    }
    uint64_t c = (uint64_t)now.QuadPart;
    uint64_t f = (uint64_t)freq.QuadPart;
    return (c / f) * 1000000ULL + ((c % f) * 1000000ULL) / f;
}

static void dummy_paint(im_window *w, im_canvas *c) { (void)w; (void)c; }

/* How often a window was told that the clipboard is another one. */
static uint32_t changes;
static bool on_event(im_window *w, const im_event *event) {
    (void)w;
    changes += event->kind == IM_CLIPBOARD_CHANGED;
    return false;
}
static bool hears_a_change(uint32_t before) {
    const uint64_t ends = now_ms() + 20000u;
    MSG message;
    while (changes == before && now_ms() < ends) {
        while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) DispatchMessageW(&message);
        Sleep(5);
    }
    return changes != before;
}

/* Hold the clipboard for `ms`. The event says that it is held. */
static int hold_and_signal(uint32_t ms, const char *name) {
    WCHAR wide[64] = {0};
    for (int i = 0; name[i] && i < 63; i++) wide[i] = (WCHAR)name[i];
    HANDLE held = OpenEventW(EVENT_MODIFY_STATE, FALSE, wide);
    if (!held) return 81;
    int rc = 82;
    if (OpenClipboard(NULL)) {
        rc = SetEvent(held) ? 0 : 83;
        Sleep(ms);
        CloseClipboard();
    }
    CloseHandle(held);
    return rc;
}

/* Start this program as the holder and wait until it has the clipboard. */
static HANDLE start_holder(uint32_t ms) {
    WCHAR program[MAX_PATH], event[64], command[MAX_PATH + 128];
    DWORD length = GetModuleFileNameW(NULL, program, MAX_PATH);
    if (!length || length >= MAX_PATH) return NULL;
    wsprintfW(event, L"Local\\im-clipboard-held-%lu-%lu", GetCurrentProcessId(), ms);
    wsprintfW(command, L"\"%s\" --hold %lu %s", program, ms, event);
    HANDLE held = CreateEventW(NULL, TRUE, FALSE, event);
    STARTUPINFOW si = {.cb = sizeof(si)}; /* no desktop named: the station and desktop of this process */
    PROCESS_INFORMATION pi = {0};
    if (!held) return NULL;
    if (!CreateProcessW(program, command, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
        CloseHandle(held);
        return NULL;
    }
    CloseHandle(pi.hThread);
    HANDLE either[2] = {held, pi.hProcess};
    DWORD first = WaitForMultipleObjects(2, either, FALSE, 10000);
    CloseHandle(held);
    if (first == WAIT_OBJECT_0) return pi.hProcess;
    TerminateProcess(pi.hProcess, 1);
    CloseHandle(pi.hProcess);
    return NULL;
}

static bool g_delay_render_ok = true;
static HANDLE g_delay_rendered_event = NULL;

static LRESULT CALLBACK delay_render_wndproc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_RENDERFORMAT && wp == CF_UNICODETEXT) {
        if (g_delay_render_ok) {
            static const WCHAR payload[] = L"delayed-ok";
            HGLOBAL h = GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, sizeof(payload));
            if (h) {
                WCHAR *p = (WCHAR *)GlobalLock(h);
                if (p) {
                    for (size_t i = 0; i < sizeof(payload) / sizeof(payload[0]); i++) p[i] = payload[i];
                    GlobalUnlock(h);
                    if (!SetClipboardData(CF_UNICODETEXT, h)) GlobalFree(h);
                } else {
                    GlobalFree(h);
                }
            }
        }
        if (g_delay_rendered_event) SetEvent(g_delay_rendered_event);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

static int delay_render_and_signal(bool ok_mode, const char *base_name) {
    g_delay_render_ok = ok_mode;
    WCHAR wide[64] = {0}, ready_name[80], rendered_name[80];
    for (int i = 0; base_name[i] && i < 63; i++) wide[i] = (WCHAR)base_name[i];
    wsprintfW(ready_name, L"%s-ready", wide);
    wsprintfW(rendered_name, L"%s-rendered", wide);
    HANDLE ready = OpenEventW(EVENT_MODIFY_STATE, FALSE, ready_name);
    HANDLE rendered = OpenEventW(EVENT_MODIFY_STATE, FALSE, rendered_name);
    if (!ready || !rendered) {
        if (ready) CloseHandle(ready);
        if (rendered) CloseHandle(rendered);
        return 84;
    }
    g_delay_rendered_event = rendered;
    WNDCLASSW wc = {0};
    wc.lpfnWndProc = delay_render_wndproc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = L"ImDelayRenderTest";
    RegisterClassW(&wc);
    HWND hw = CreateWindowExW(0, wc.lpszClassName, L"", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, wc.hInstance, NULL);
    if (!hw || !OpenClipboard(hw)) {
        if (hw) DestroyWindow(hw);
        g_delay_rendered_event = NULL;
        CloseHandle(ready);
        CloseHandle(rendered);
        return 85;
    }
    EmptyClipboard();
    SetClipboardData(CF_UNICODETEXT, NULL);
    CloseClipboard();
    if (!IsClipboardFormatAvailable(CF_UNICODETEXT)) {
        DestroyWindow(hw);
        g_delay_rendered_event = NULL;
        CloseHandle(ready);
        CloseHandle(rendered);
        return 86;
    }
    SetEvent(ready);
    CloseHandle(ready);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    DestroyWindow(hw);
    g_delay_rendered_event = NULL;
    CloseHandle(rendered);
    return 0;
}

static HANDLE start_delay_renderer(bool ok_mode, HANDLE *out_rendered) {
    if (out_rendered) *out_rendered = NULL;
    WCHAR program[MAX_PATH], base[64], ready_name[80], rendered_name[80], command[MAX_PATH + 128];
    DWORD length = GetModuleFileNameW(NULL, program, MAX_PATH);
    if (!length || length >= MAX_PATH || !out_rendered) return NULL;
    wsprintfW(base, L"Local\\im-clipboard-delay-%lu-%d", GetCurrentProcessId(), ok_mode ? 1 : 0);
    wsprintfW(ready_name, L"%s-ready", base);
    wsprintfW(rendered_name, L"%s-rendered", base);
    wsprintfW(command, L"\"%s\" --delay-render %s %s", program, base, ok_mode ? L"ok" : L"fail");
    HANDLE ready = CreateEventW(NULL, TRUE, FALSE, ready_name);
    HANDLE rendered = CreateEventW(NULL, TRUE, FALSE, rendered_name);
    STARTUPINFOW si = {.cb = sizeof(si)};
    PROCESS_INFORMATION pi = {0};
    if (!ready || !rendered) {
        if (ready) CloseHandle(ready);
        if (rendered) CloseHandle(rendered);
        return NULL;
    }
    if (!CreateProcessW(program, command, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
        CloseHandle(ready);
        CloseHandle(rendered);
        return NULL;
    }
    CloseHandle(pi.hThread);
    HANDLE either[2] = {ready, pi.hProcess};
    DWORD first = WaitForMultipleObjects(2, either, FALSE, 10000);
    CloseHandle(ready);
    if (first == WAIT_OBJECT_0) {
        *out_rendered = rendered;
        return pi.hProcess;
    }
    CloseHandle(rendered);
    TerminateProcess(pi.hProcess, 1);
    CloseHandle(pi.hProcess);
    return NULL;
}

#define ONE_FILE "C:\\one.txt"

static bool clipboard_is(const char *want) {
    char *text = NULL;
    size_t length = 0;
    bool ok = im_clipboard_get_text(NULL, &text, &length) && length == cstr_len(want) && str_eq(text, want);
    im_clipboard_free(text);
    return ok;
}

/* What copy_kind put there, read back. */
static bool kind_is_there(int kind, const char *text, size_t length) {
    if (kind == 0) return clipboard_is(text);
    if (kind == 1) {
        im_clipboard_files files = {0};
        bool ok = im_clipboard_get_files(NULL, &files) && files.count == 1 && str_eq(files.paths[0], ONE_FILE);
        im_clipboard_files_free(&files);
        return ok;
    }
    uint8_t *data = NULL;
    size_t got = 0;
    bool ok = im_clipboard_get_private(NULL, "ImpossibleSDK.Lost", &data, &got) && got >= length;
    for (size_t i = 0; ok && i < length; i++) ok = data[i] == (uint8_t)text[i];
    im_clipboard_free(data);
    return ok && clipboard_is(text);
}

static bool clipboard_is_empty(void) {
    char *text = NULL;
    size_t length = 0;
    bool got = im_clipboard_get_text(NULL, &text, &length);
    im_clipboard_free(text);
    return !got && im_clipboard_last_error() == IM_CLIPBOARD_ERR_NO_DATA && !CountClipboardFormats();
}

/* The blocks in use, or 0 when they could not all be counted. */
static size_t heap_blocks(void) {
    HANDLE heap = GetProcessHeap();
    PROCESS_HEAP_ENTRY entry = {0};
    size_t blocks = 0;
    if (!HeapLock(heap)) return 0;
    while (HeapWalk(heap, &entry))
        if (entry.wFlags & PROCESS_HEAP_ENTRY_BUSY) blocks++;
    bool all = GetLastError() == ERROR_NO_MORE_ITEMS;
    return HeapUnlock(heap) && all ? blocks : 0;
}

/* One way to copy: text, files, or a private format with text. */
static bool copy_kind(im_window *owner, int kind, const char *text, size_t length) {
    static const char *const files[] = {ONE_FILE};
    if (kind == 0) return im_clipboard_set_text(owner, text, length);
    if (kind == 1) return im_clipboard_set_files(owner, files, 1);
    return im_clipboard_set_private_with_text(owner, "ImpossibleSDK.Lost", (const uint8_t *)text, length, text, length);
}

/* Programs that were built before keep the numbers that they were built with. */
_Static_assert(IM_CLIPBOARD_OK == 0 && IM_CLIPBOARD_ERR_INVALID == 1 && IM_CLIPBOARD_ERR_BUSY == 2 && IM_CLIPBOARD_ERR_NO_DATA == 3 &&
               IM_CLIPBOARD_ERR_MALFORMED == 4 && IM_CLIPBOARD_ERR_TOO_LARGE == 5 && IM_CLIPBOARD_ERR_OUT_OF_MEMORY == 6 &&
               IM_CLIPBOARD_ERR_PARTIAL == 7 && IM_CLIPBOARD_ERR_SYSTEM == 8 && IM_CLIPBOARD_ERR_LOST == 9, "an error has another number");

/* The example of docs/guide/text-and-files.md. */
static const char *copy_and_say(im_window *window, const char *text, size_t length) {
    for (int attempt = 0; attempt < 2; attempt++) { /* each waits for about half a second */
        if (im_clipboard_set_text(window, text, length)) return "Copied.";
        if (im_clipboard_last_error() != IM_CLIPBOARD_ERR_BUSY) break;
    }
    switch (im_clipboard_last_error()) {
        case IM_CLIPBOARD_ERR_BUSY: return "Another program is using the clipboard. Try again.";
        case IM_CLIPBOARD_ERR_LOST: return "Nothing was copied, and what was on the clipboard before is gone. Copy again.";
        default: return "Nothing was copied. What was on the clipboard before is still there.";
    }
}

/* What a failed copy leaves behind, and a clipboard that another program holds. */
static int isolated(void) {
    static const char spoken[] = "1\xE2\x81\x84" "3 \xE2\x88\x92" "2 \xF0\x9F\x98\x80";
    /* The window stays open: one that is destroyed would give back a clipboard that was left locked. */
    im_window owner = {.title = L"Copies", .width = 80, .height = 80, .paint = dummy_paint, .event = on_event};
    CHECK(im_window_open(&owner, false), "a window that copies");
    CHECK(im_clipboard_set_text(NULL, "one", 3) && hears_a_change(0u), "it hears of what another program copied");
    const uint32_t before = changes;
    CHECK(copy_kind(&owner, 0, "two", 3) && hears_a_change(before), "and of its own");
    for (int kind = 0; kind < 3; kind++) {
        for (int stage = 4; stage >= 2; stage -= 2) { /* before the clearing, and after it */
            CHECK(im_clipboard_set_text(NULL, spoken, cstr_len(spoken)) && clipboard_is(spoken), "the old text");
            im_win_clipboard_test_fail_stage(stage);
            bool wrote = copy_kind(&owner, kind, "new", 3);
            im_clipboard_error error = im_clipboard_last_error();
            CHECK(!wrote, "a planted failure is a failure");
            CHECK(!GetOpenClipboardWindow(), "a failed copy does not keep the clipboard locked");
            if (stage == 4) {
                CHECK(error == IM_CLIPBOARD_ERR_SYSTEM, "a failure before the clearing is SYSTEM");
                CHECK(clipboard_is(spoken), "the old text survives a failure before the clearing");
            } else {
                CHECK(error == IM_CLIPBOARD_ERR_LOST, "a failure after the clearing is LOST");
                CHECK(clipboard_is_empty(), "nothing is there after a failure behind the clearing");
            }
            /* The same copy again, with the error still standing. */
            im_win_clipboard_test_fail_stage(stage);
            CHECK(!copy_kind(&owner, kind, "new", 3) && im_clipboard_last_error() == error, "it fails in the same way");
            CHECK(copy_kind(&owner, kind, "again", 5) && im_clipboard_last_error() == IM_CLIPBOARD_OK,
                  "trying again works and ends the error");
            CHECK(kind_is_there(kind, "again", 5), "what the second try copied is there");
        }
    }
    /* A copy that cannot be made ready does not clear anything. */
    for (int kind = 0; kind < 3; kind++) {
        static const int stages[] = {5, 6, 1};
        for (int i = 0; i < (kind == 2 ? 3 : 1); i++) { /* only a pair has a second block and a name to make ready */
            CHECK(im_clipboard_set_text(NULL, spoken, cstr_len(spoken)), "the old text");
            im_win_clipboard_test_fail_stage(stages[i]);
            CHECK(!copy_kind(&owner, kind, "new", 3) && im_clipboard_last_error() == IM_CLIPBOARD_ERR_OUT_OF_MEMORY, "no memory for the copy");
            CHECK(!GetOpenClipboardWindow() && clipboard_is(spoken) && !im_win_clipboard_test_blocks(), "the old text survives, and no block is kept");
        }
    }
    CHECK(str_eq(copy_and_say(&owner, "new", 3), "Copied.") && clipboard_is("new"), "the example says that it copied");
    im_win_clipboard_test_fail_stage(4);
    CHECK(copy_and_say(&owner, "other", 5)[18] == '.' && clipboard_is("new"), "or that the old text is there");
    im_win_clipboard_test_fail_stage(2);
    CHECK(copy_and_say(&owner, "other", 5)[18] == ',' && clipboard_is_empty(), "or that it is gone");
    im_win_clipboard_test_fail_stage(3);
    CHECK(!copy_kind(&owner, 2, "new", 3) && im_clipboard_last_error() == IM_CLIPBOARD_ERR_PARTIAL,
          "the second of two formats fails: PARTIAL");
    CHECK(!GetOpenClipboardWindow(), "a copy of one format out of two does not keep the clipboard locked");
    CHECK(im_window_close(&owner), "close the window that copies");
    CHECK(str_eq(im_clipboard_error_name(IM_CLIPBOARD_ERR_LOST), "lost"), "the error has a name");

    /* A failed copy keeps none of its memory, whatever it copied and wherever it failed. */
    enum { LONG = 100000, TIMES = 40 };
    char *big = (char *)HeapAlloc(GetProcessHeap(), 0, LONG + 1);
    CHECK(big, "memory for a long text");
    for (size_t i = 0; i < LONG; i++) big[i] = 'a';
    big[LONG] = '\0';
    for (int kind = 0; kind < 3; kind++) {
        for (int stage = 2; stage <= 6; stage++) {
            if ((stage == 3 || stage == 6) && kind != 2) continue; /* only a pair has a second format */
            im_win_clipboard_test_fail_stage(stage);
            CHECK(!copy_kind(NULL, kind, big, LONG), "the first failure, which may keep something for good");
            CHECK(OpenClipboard(NULL) && EmptyClipboard() && CloseClipboard(), "clear what a partial copy put there");
            size_t before = heap_blocks();
            for (int i = 0; i < TIMES; i++) {
                im_win_clipboard_test_fail_stage(stage);
                CHECK(!copy_kind(NULL, kind, big, LONG), "each planted failure is a failure");
                CHECK(!im_win_clipboard_test_blocks(), "and every block is freed, or Windows'");
            }
            CHECK(OpenClipboard(NULL) && EmptyClipboard() && CloseClipboard(), "clear it again");
            size_t after = heap_blocks();
            CHECK(before && after, "the heap can be counted");
            CHECK(after < before + TIMES / 2, "nor do they keep a window or a name each time");
        }
    }
    CHECK(HeapFree(GetProcessHeap(), 0, big), "free the long text");

    /* A holder of one second is there longer than one call waits, and a second call gets through. */
    CHECK(im_clipboard_set_text(NULL, "before", 6), "text before the hold");
    HANDLE holder = start_holder(1000);
    CHECK(holder, "the holder of one second has the clipboard");
    uint64_t start = now_ms();
    bool wrote = im_clipboard_set_text(NULL, spoken, cstr_len(spoken));
    CHECK(!wrote && im_clipboard_last_error() == IM_CLIPBOARD_ERR_BUSY, "a held clipboard is BUSY");
    CHECK(now_ms() - start < 1000, "a call gives up in under a second");
    while (!wrote && now_ms() - start < 10000) wrote = im_clipboard_set_text(NULL, spoken, cstr_len(spoken));
    CHECK(wrote && im_clipboard_last_error() == IM_CLIPBOARD_OK, "the clipboard comes back after the hold");
    CHECK(clipboard_is(spoken), "the exact text is read back after the hold");
    DWORD code = 1;
    CHECK(WaitForSingleObject(holder, 10000) == WAIT_OBJECT_0 && GetExitCodeProcess(holder, &code) && !code,
          "the holder let go by itself");
    CloseHandle(holder);

    /* One that stays lasts through the whole wait of a copy and of a paste, and the old text is still there. */
    holder = start_holder(60000);
    CHECK(holder, "the holder that stays has the clipboard");
    for (int paste = 0; paste < 2; paste++) {
        char *text = NULL;
        size_t length = 0;
        start = now_ms();
        CHECK(!(paste ? im_clipboard_get_text(NULL, &text, &length) : im_clipboard_set_text(NULL, "no", 2)),
              "no copy or paste gets through");
        CHECK(im_clipboard_last_error() == IM_CLIPBOARD_ERR_BUSY && !text, "both say BUSY");
        CHECK(now_ms() - start >= 400 && now_ms() - start < 1000, "both wait, for under a second");
        CHECK(!im_win_clipboard_test_blocks(), "and keep no block");
    }
    start = now_ms();
    CHECK(copy_and_say(NULL, "no", 2)[0] == 'A', "the example says that another program has it");
    CHECK(now_ms() - start >= 800 && now_ms() - start < 2000, "after it tried twice, and no more");
    CHECK(WaitForSingleObject(holder, 0) == WAIT_TIMEOUT, "it held to the end");
    CHECK(TerminateProcess(holder, 0) && WaitForSingleObject(holder, 10000) == WAIT_OBJECT_0, "end the holder");
    CloseHandle(holder);
    CHECK(clipboard_is(spoken), "a refused copy changed nothing");
    /* Sequence checks, non-blocking < 50 ms busy return, lock-held CHANGED/CANCELLED, commit point, TOO_LARGE, malformed UTF-16LE */
    {
        uint32_t seq0 = im_clipboard_sequence();
        CHECK(seq0 != 0u, "sequence is non-zero");
        CHECK(im_clipboard_set_text(NULL, "base", 4), "seed base");
        uint32_t seq1 = im_clipboard_sequence();
        CHECK(seq1 != seq0 && seq1 != 0u, "sequence increments on write");
        bool committed = true;
        int32_t zero_cancel = 0;
        int32_t one_cancel = 1;
        CHECK(!im_clipboard_try_set_text_if_seq(NULL, "bad", 3, 0u, &zero_cancel, &committed) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_INVALID && !committed, "expected_seq == 0 refused");
        committed = true;
        CHECK(!im_clipboard_try_set_text_if_seq(NULL, "bad", 3, seq1, &one_cancel, &committed) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_CANCELLED && !committed && clipboard_is("base"),
              "cancelled try_set preserves base");
        {
            volatile int32_t late_cancel = 0;
            committed = true;
            im_win_clipboard_test_cancel_after_open(&late_cancel);
            CHECK(!im_clipboard_try_set_text_if_seq(NULL, "late", 4, seq1, &late_cancel, &committed) &&
                  late_cancel == 1 && im_clipboard_last_error() == IM_CLIPBOARD_ERR_CANCELLED && !committed &&
                  !GetOpenClipboardWindow() && !im_win_clipboard_test_blocks() && clipboard_is("base"),
                  "lock-held cancel on try_set preserves base and releases resources");
        }
        committed = true;
        CHECK(!im_clipboard_try_set_text_if_seq(NULL, "bad", 3, seq1 + 1u, &zero_cancel, &committed) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_CHANGED && !committed && clipboard_is("base"),
              "mismatched seq try_set preserves base");
        im_win_clipboard_test_fail_stage(5);
        committed = true;
        CHECK(!im_clipboard_try_set_text_if_seq(NULL, "oom", 3, seq1, &zero_cancel, &committed) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_OUT_OF_MEMORY && !committed && clipboard_is("base"),
              "stage 5 OOM leaves committed false and base intact");
        im_win_clipboard_test_fail_stage(2);
        committed = false;
        CHECK(!im_clipboard_try_set_text_if_seq(NULL, "lost", 4, seq1, &zero_cancel, &committed) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_LOST && committed,
              "stage 2 LOST sets committed true");
        uint32_t seq2 = im_clipboard_sequence();
        CHECK(seq2 != seq1 && seq2 != 0u, "LOST still advances sequence");
        CHECK(im_clipboard_try_set_text_if_seq(NULL, "ok-val", 6, seq2, &zero_cancel, &committed) &&
              committed && im_clipboard_last_error() == IM_CLIPBOARD_OK && clipboard_is("ok-val"),
              "matching seq try_set commits");
        uint32_t seq3 = im_clipboard_sequence();
        char bbuf[16];
        size_t blen = 99u;
        CHECK(im_clipboard_try_get_text_bounded(NULL, seq3, 15u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
              blen == 6u && str_eq(bbuf, "ok-val"), "bounded get succeeds on matching seq");
        CHECK(!im_clipboard_try_get_text_bounded(NULL, seq3 + 1u, 15u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_CHANGED, "bounded get refuses mismatched seq");
        CHECK(!im_clipboard_try_get_text_bounded(NULL, seq3, 3u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_TOO_LARGE && bbuf[0] == '\0',
              "bounded get aborts with TOO_LARGE");
        CHECK(!im_clipboard_try_get_text_bounded(NULL, seq3, 15u, bbuf, sizeof(bbuf), &blen, &one_cancel) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_CANCELLED, "bounded get honours cancel_flag");
        {
            volatile int32_t late_cancel = 0;
            bbuf[0] = 'z';
            bbuf[1] = '\0';
            blen = 77u;
            im_win_clipboard_test_cancel_after_open(&late_cancel);
            CHECK(!im_clipboard_try_get_text_bounded(NULL, seq3, 15u, bbuf, sizeof(bbuf), &blen, &late_cancel) &&
                  late_cancel == 1 && im_clipboard_last_error() == IM_CLIPBOARD_ERR_CANCELLED &&
                  bbuf[0] == '\0' && blen == 0u && !GetOpenClipboardWindow(),
                  "lock-held cancel on try_get clears outputs and releases lock");
        }
        /* Delayed rendering: synchronous WM_RENDERFORMAT fires and yields text on ok, NO_DATA on fail. */
        {
            HANDLE rendered_ev = NULL;
            HANDLE dr_ok = start_delay_renderer(true, &rendered_ev);
            CHECK(dr_ok && rendered_ev, "start delayed renderer ok");
            CHECK(IsClipboardFormatAvailable(CF_UNICODETEXT), "delayed-render ok advertised CF_UNICODETEXT");
            uint32_t dr_seq = im_clipboard_sequence();
            bbuf[0] = 'x';
            bbuf[1] = '\0';
            blen = 99u;
            CHECK(im_clipboard_try_get_text_bounded(NULL, dr_seq, 15u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
                  blen == 10u && str_eq(bbuf, "delayed-ok"),
                  "delayed-render ok returns rendered text");
            CHECK(WaitForSingleObject(rendered_ev, 2000) == WAIT_OBJECT_0,
                  "delayed-render ok invoked WM_RENDERFORMAT");
            CloseHandle(rendered_ev);
            CHECK(TerminateProcess(dr_ok, 0) && WaitForSingleObject(dr_ok, 10000) == WAIT_OBJECT_0,
                  "end delayed renderer ok");
            CloseHandle(dr_ok);

            rendered_ev = NULL;
            HANDLE dr_fail = start_delay_renderer(false, &rendered_ev);
            CHECK(dr_fail && rendered_ev, "start delayed renderer fail");
            CHECK(IsClipboardFormatAvailable(CF_UNICODETEXT), "delayed-render fail advertised CF_UNICODETEXT");
            dr_seq = im_clipboard_sequence();
            bbuf[0] = 'x';
            bbuf[1] = '\0';
            blen = 99u;
            CHECK(!im_clipboard_try_get_text_bounded(NULL, dr_seq, 15u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
                  im_clipboard_last_error() == IM_CLIPBOARD_ERR_NO_DATA && bbuf[0] == '\0' && blen == 0u,
                  "delayed-render fail reports NO_DATA");
            CHECK(WaitForSingleObject(rendered_ev, 2000) == WAIT_OBJECT_0,
                  "delayed-render fail invoked WM_RENDERFORMAT");
            CloseHandle(rendered_ev);
            CHECK(TerminateProcess(dr_fail, 0) && WaitForSingleObject(dr_fail, 10000) == WAIT_OBJECT_0,
                  "end delayed renderer fail");
            CloseHandle(dr_fail);
            seq3 = im_clipboard_sequence();
        }
        CHECK(str_eq(im_clipboard_error_name(IM_CLIPBOARD_ERR_CHANGED), "changed") &&
              str_eq(im_clipboard_error_name(IM_CLIPBOARD_ERR_CANCELLED), "cancelled"), "new error names");
        /* Real busy hold returns in < 16 ms (QPC-measured) for both non-blocking calls and leaves sequence unchanged. */
        HANDLE hbusy = start_holder(1000);
        CHECK(hbusy, "holder for non-blocking test");
        CHECK(im_clipboard_sequence() == seq3, "non-mutating hold leaves sequence unchanged");
        uint64_t t0_us = qpc_us();
        committed = true;
        CHECK(!im_clipboard_try_set_text_if_seq(NULL, "no", 2, seq3, &zero_cancel, &committed) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_BUSY && !committed && qpc_us() - t0_us < 16000ULL,
              "try_set BUSY returns under 16 ms");
        t0_us = qpc_us();
        CHECK(!im_clipboard_try_get_text_bounded(NULL, seq3, 15u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
              im_clipboard_last_error() == IM_CLIPBOARD_ERR_BUSY && qpc_us() - t0_us < 16000ULL,
              "try_get BUSY returns under 16 ms");
        CHECK(TerminateProcess(hbusy, 0) && WaitForSingleObject(hbusy, 10000) == WAIT_OBJECT_0, "end nb holder");
        CloseHandle(hbusy);
        /* Malformed native CF_UNICODETEXT payloads (Windows stores NUL-terminated invalid UTF-16LE verbatim)
           and one oversized valid payload. Unterminated/odd-byte blocks are covered directly in clipboard_pure_tests.inc
           because Windows guarantees a trailing NUL word on SetClipboardData(CF_UNICODETEXT, ...). */
        {
            static const uint8_t bad_high[] = { '4', 0, 0x00, 0xD8, 0, 0 };
            static const uint8_t bad_low[] = { '4', 0, 0x00, 0xDC, 0, 0 };
            static const uint8_t bad_pair[] = { '4', 0, 0x00, 0xD8, '2', 0, 0, 0 };
            const struct {
                const uint8_t *bytes;
                size_t len;
            } bad_cases[3] = {
                { bad_high, sizeof(bad_high) },
                { bad_low, sizeof(bad_low) },
                { bad_pair, sizeof(bad_pair) },
            };
            char mbuf[64];
            for (int bi = 0; bi < 3; bi++) {
                HGLOBAL mb = GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, bad_cases[bi].len);
                uint8_t *mp = mb ? (uint8_t *)GlobalLock(mb) : NULL;
                CHECK(mp != NULL, "alloc malformed cf_unicodetext");
                for (size_t k = 0; k < bad_cases[bi].len; k++) mp[k] = bad_cases[bi].bytes[k];
                GlobalUnlock(mb);
                HWND mw = CreateWindowExW(0, L"STATIC", L"", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
                CHECK(mw && OpenClipboard(mw) && EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, mb) &&
                      CloseClipboard(), "publish malformed cf_unicodetext");
                DestroyWindow(mw);
                uint32_t mseq = im_clipboard_sequence();
                mbuf[0] = 'x';
                mbuf[1] = '\0';
                blen = 99u;
                bool ok_bad = im_clipboard_try_get_text_bounded(NULL, mseq, sizeof(mbuf) - 1u, mbuf, sizeof(mbuf),
                                                                &blen, &zero_cancel);
                im_clipboard_error e_bad = im_clipboard_last_error();
                if (bi == 0) {
                    CHECK(!ok_bad && e_bad == IM_CLIPBOARD_ERR_MALFORMED && mbuf[0] == '\0',
                          "malformed native cf_unicodetext lone high surrogate rejected");
                } else if (bi == 1) {
                    CHECK(!ok_bad && e_bad == IM_CLIPBOARD_ERR_MALFORMED && mbuf[0] == '\0',
                          "malformed native cf_unicodetext lone low surrogate rejected");
                } else {
                    CHECK(!ok_bad && e_bad == IM_CLIPBOARD_ERR_MALFORMED && mbuf[0] == '\0',
                          "malformed native cf_unicodetext broken pair rejected");
                }
            }
            const size_t big_bytes = 65536u;
            HGLOBAL ob = GlobalAlloc(GMEM_MOVEABLE, big_bytes);
            WCHAR *op = ob ? (WCHAR *)GlobalLock(ob) : NULL;
            CHECK(op != NULL, "alloc oversized cf_unicodetext");
            size_t big_units = big_bytes / sizeof(WCHAR);
            for (size_t k = 0; k + 1u < big_units; k++) op[k] = L'9';
            op[big_units - 1u] = 0;
            GlobalUnlock(ob);
            HWND ow = CreateWindowExW(0, L"STATIC", L"", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
            CHECK(ow && OpenClipboard(ow) && EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, ob) &&
                  CloseClipboard(), "publish oversized cf_unicodetext");
            DestroyWindow(ow);
            uint32_t oseq = im_clipboard_sequence();
            bbuf[0] = 'x';
            bbuf[1] = '\0';
            blen = 99u;
            CHECK(!im_clipboard_try_get_text_bounded(NULL, oseq, 15u, bbuf, sizeof(bbuf), &blen, &zero_cancel) &&
                  im_clipboard_last_error() == IM_CLIPBOARD_ERR_TOO_LARGE && bbuf[0] == '\0',
                  "oversized native cf_unicodetext rejected as TOO_LARGE");
        }
    }

    CHECK(im_clipboard_set_text(NULL, "after", 5) && clipboard_is("after"), "copy and paste work after it");
    im_print("clipboard isolated OK\n");
    return 0;
}

/* The same without the SDK. */
static bool put_text(const char *text) {
    HGLOBAL block = GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, 2 * (cstr_len(text) + 1));
    WCHAR *to = block ? (WCHAR *)GlobalLock(block) : NULL;
    if (!to) {
        if (block) GlobalFree(block);
        return false;
    }
    for (size_t i = 0; text[i]; i++) to[i] = (WCHAR)text[i];
    GlobalUnlock(block);
    HWND window = CreateWindowExW(0, L"STATIC", L"", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
    bool opened = window && OpenClipboard(window), given = opened && EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, block);
    if (!given) GlobalFree(block);
    bool closed = opened && CloseClipboard();
    if (window) DestroyWindow(window); /* What it put there stays, as nothing of it is rendered later. */
    return given && closed;
}

static bool has_text(const char *text) {
    if (!OpenClipboard(NULL)) return false;
    HANDLE block = GetClipboardData(CF_UNICODETEXT);
    const WCHAR *is = block ? (const WCHAR *)GlobalLock(block) : NULL;
    size_t i = 0;
    while (is && text[i] && is[i] == (WCHAR)text[i]) i++;
    bool ok = is && !text[i] && !is[i];
    if (is) GlobalUnlock(block);
    CloseClipboard();
    return ok;
}

/* A program that took every slot for values of a thread cannot be told of a loss, so nothing is cleared at all. */
static int without_slots(void) {
    CHECK(put_text("old"), "text of before, not by the SDK, which has no slot yet");
    DWORD last = FLS_OUT_OF_INDEXES;
    for (DWORD slot; (slot = FlsAlloc(NULL)) != FLS_OUT_OF_INDEXES;) last = slot;
    CHECK(last != FLS_OUT_OF_INDEXES, "there were slots");
    for (int kind = 0; kind < 3; kind++) {
        CHECK(!copy_kind(NULL, kind, "new", 3), "no copy is made");
        CHECK(im_clipboard_last_error() == IM_CLIPBOARD_ERR_OUT_OF_MEMORY, "and the error says why");
        CHECK(!GetOpenClipboardWindow() && has_text("old"), "the text of before is still there");
        CHECK(!im_win_clipboard_test_blocks(), "and the block that was made is freed");
    }
    CHECK(FlsFree(last) && im_clipboard_last_error() == IM_CLIPBOARD_ERR_OUT_OF_MEMORY, "a slot that is free later changes nothing");
    im_print("clipboard without slots OK\n");
    return 0;
}

int im_main(void) {
    if (!on_private_station()) {
        im_print("REFUSED: run it with tools/private_station.py\n");
        return 77;
    }
    int count = 0, result = 78;
    char **args = im_args(&count);
    if (args && count == 1) result = isolated();
    else if (args && count == 2 && str_eq(args[1], "--without-slots")) result = without_slots();
    else if (args && count == 4 && str_eq(args[1], "--hold")) result = hold_and_signal(parse_u32(args[2]), args[3]);
    else if (args && count == 4 && str_eq(args[1], "--delay-render"))
        result = delay_render_and_signal(str_eq(args[3], "ok"), args[2]);
    if (args) im_args_free(args);
    return result;
}
