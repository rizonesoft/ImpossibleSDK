/* Impossible SDK: Windows Tier 2 clipboard implementation. */
#include <windows.h>
#include <impossible/clipboard.h>
#include "window_state.h"
#include "clipboard_parse.h"
#include "../ui/host.h"

#define IM_CLIPBOARD_WAIT_MS 500u
#define IM_CLIPBOARD_POLL_MS 10u
#define IM_CLIPBOARD_OWNER_CLASS L"ImpossibleClipboardOwner"

/* Per-thread last error stored via Tier 0 FLS (no native TLS directory). */
static INIT_ONCE g_err_fls_once = INIT_ONCE_STATIC_INIT;
static DWORD g_err_fls_idx = FLS_OUT_OF_INDEXES;

static BOOL CALLBACK init_err_fls(PINIT_ONCE once, PVOID param, PVOID *ctx) {
    (void)once;
    (void)param;
    (void)ctx;
    g_err_fls_idx = FlsAlloc(NULL);
    return TRUE; /* asked once: a slot that is free later would make the error of a refused copy look like none */
}

static bool set_last_err(im_clipboard_error err) {
    return InitOnceExecuteOnce(&g_err_fls_once, init_err_fls, NULL, NULL) && g_err_fls_idx != FLS_OUT_OF_INDEXES &&
           FlsSetValue(g_err_fls_idx, (PVOID)((uintptr_t)err + 1u));
}

im_clipboard_error im_clipboard_last_error(void) {
    if (InitOnceExecuteOnce(&g_err_fls_once, init_err_fls, NULL, NULL) &&
        g_err_fls_idx != FLS_OUT_OF_INDEXES) {
        uintptr_t kept = (uintptr_t)FlsGetValue(g_err_fls_idx);
        if (kept) return (im_clipboard_error)(kept - 1u);
    }
    return IM_CLIPBOARD_ERR_OUT_OF_MEMORY; /* none was kept, so nothing was done: open_clipboard_bounded */
}

const char *im_clipboard_error_name(im_clipboard_error err) {
    switch (err) {
        case IM_CLIPBOARD_OK:                return "ok";
        case IM_CLIPBOARD_ERR_INVALID:       return "invalid";
        case IM_CLIPBOARD_ERR_BUSY:          return "busy";
        case IM_CLIPBOARD_ERR_NO_DATA:       return "no_data";
        case IM_CLIPBOARD_ERR_MALFORMED:     return "malformed";
        case IM_CLIPBOARD_ERR_TOO_LARGE:     return "too_large";
        case IM_CLIPBOARD_ERR_OUT_OF_MEMORY: return "out_of_memory";
        case IM_CLIPBOARD_ERR_PARTIAL:       return "partial";
        case IM_CLIPBOARD_ERR_SYSTEM:        return "system";
        case IM_CLIPBOARD_ERR_LOST:          return "lost";
        case IM_CLIPBOARD_ERR_CHANGED:       return "changed";
        case IM_CLIPBOARD_ERR_CANCELLED:     return "cancelled";
        default:                             return "unknown";
    }
}

static im_clipboard_error map_parse_status(im_clip_parse_status st) {
    switch (st) {
        case IM_CLIP_PARSE_OK:        return IM_CLIPBOARD_OK;
        case IM_CLIP_PARSE_INVALID:   return IM_CLIPBOARD_ERR_INVALID;
        case IM_CLIP_PARSE_MALFORMED: return IM_CLIPBOARD_ERR_MALFORMED;
        case IM_CLIP_PARSE_TOO_LARGE: return IM_CLIPBOARD_ERR_TOO_LARGE;
        case IM_CLIP_PARSE_OOM:       return IM_CLIPBOARD_ERR_OUT_OF_MEMORY;
        default:                      return IM_CLIPBOARD_ERR_SYSTEM;
    }
}

void im_clipboard_free(void *ptr) {
    if (!ptr) return;
    HANDLE heap = GetProcessHeap();
    if (heap) HeapFree(heap, 0, ptr);
}

void im_clipboard_files_free(im_clipboard_files *files) {
    if (!files) return;
    if (files->paths) {
        if (files->count > 0u && files->paths[0]) {
            im_clipboard_free(files->paths[0]);
        }
        im_clipboard_free(files->paths);
    }
    files->paths = NULL;
    files->count = 0u;
}

/* Test-only fault injection: 1=multi-format preparation fails before EmptyClipboard, 2=the first or only
   SetClipboardData fails, 3=the second SetClipboardData fails (partial), 4=EmptyClipboard fails, 5=no memory for
   the first or only block, 6=none for the second. */
static int g_test_fail_stage = 0;
static volatile int32_t *g_test_cancel_after_open = NULL;

void im_win_clipboard_test_fail_stage(int stage) {
    g_test_fail_stage = stage;
}

void im_win_clipboard_test_cancel_after_open(volatile int32_t *flag) {
    g_test_cancel_after_open = flag;
}

static int consume_test_fail_stage(int expected) {
    if (g_test_fail_stage == expected) {
        g_test_fail_stage = 0;
        return 1;
    }
    return 0;
}

/* The blocks of a copy that are the SDK's to free: each is made, and then freed or taken by Windows, in one of these three. */
static volatile LONG g_blocks = 0;

int im_win_clipboard_test_blocks(void) { return (int)g_blocks; }

static HGLOBAL make_block(size_t size, int fail_stage) {
    HGLOBAL block = consume_test_fail_stage(fail_stage) ? NULL : GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, size);
    if (block) InterlockedIncrement(&g_blocks);
    return block;
}

static void free_block(HGLOBAL block) {
    if (!GlobalFree(block)) InterlockedDecrement(&g_blocks); /* it answers with the block when it could not */
}

/* On success the block is Windows', and on a refusal it is still the SDK's. */
static bool give_block(UINT format, HGLOBAL block, int fail_stage) {
    if (consume_test_fail_stage(fail_stage) || !SetClipboardData(format, block)) return false;
    InterlockedDecrement(&g_blocks);
    return true;
}

/* Per-operation message-only owner window when owner is NULL or closed.
   Non-NULL owner is UI-thread-only: worker threads must pass NULL so they never read owner->state concurrently with close. */
static HWND acquire_owner_hwnd(im_window *owner, bool *out_temp) {
    *out_temp = false;
    if (owner && owner->state && owner->state->native && !owner->state->closing) {
        return owner->state->native;
    }
    HINSTANCE inst = GetModuleHandleW(NULL);
    WNDCLASSEXW wc = {
        .cbSize = sizeof(wc),
        .lpfnWndProc = DefWindowProcW,
        .hInstance = inst,
        .lpszClassName = IM_CLIPBOARD_OWNER_CLASS,
    };
    if (!RegisterClassExW(&wc) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) {
        return NULL;
    }
    HWND h = CreateWindowExW(0, IM_CLIPBOARD_OWNER_CLASS, L"", 0, 0, 0, 0, 0,
                             HWND_MESSAGE, NULL, inst, NULL);
    if (!h) return NULL;
    *out_temp = true;
    return h;
}

static void release_owner_hwnd(HWND hwnd, bool is_temp) {
    if (is_temp && hwnd) DestroyWindow(hwnd);
}

static uint64_t monotonic_ms(void) {
    LARGE_INTEGER freq = {0}, now = {0};
    if (!QueryPerformanceFrequency(&freq) || freq.QuadPart <= 0) return 0u;
    if (!QueryPerformanceCounter(&now)) return 0u;
    return (uint64_t)((now.QuadPart * 1000LL) / freq.QuadPart);
}

uint32_t im_clipboard_sequence(void) {
    return (uint32_t)GetClipboardSequenceNumber();
}

static bool clip_cancelled(const volatile int32_t *cancel_flag) {
    return cancel_flag && __atomic_load_n(cancel_flag, __ATOMIC_ACQUIRE) != 0;
}

/* Open the system clipboard with a real owner HWND, waiting up to wait_ms (0 = single non-blocking try). */
static bool open_clipboard_wait(im_window *owner, uint32_t wait_ms, HWND *out_hwnd, bool *out_temp) {
    *out_hwnd = NULL;
    *out_temp = false;
    /* A thread that cannot keep an error could not be told later that its copy lost what was there, so it stops here. */
    if (!set_last_err(IM_CLIPBOARD_ERR_SYSTEM)) return false;
    HWND hwnd = acquire_owner_hwnd(owner, out_temp);
    if (!hwnd) {
        set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
        return false;
    }
    uint64_t start = wait_ms > 0u ? monotonic_ms() : 0u;
    for (;;) {
        if (OpenClipboard(hwnd)) {
            if (g_test_cancel_after_open) {
                volatile int32_t *target = g_test_cancel_after_open;
                g_test_cancel_after_open = NULL;
                __atomic_store_n(target, 1, __ATOMIC_RELEASE);
            }
            *out_hwnd = hwnd;
            return true;
        }
        if (wait_ms == 0u || monotonic_ms() - start >= wait_ms) {
            release_owner_hwnd(hwnd, *out_temp);
            *out_temp = false;
            set_last_err(IM_CLIPBOARD_ERR_BUSY);
            return false;
        }
        Sleep(IM_CLIPBOARD_POLL_MS);
    }
}

/* Open the system clipboard with a real owner HWND, retrying up to IM_CLIPBOARD_WAIT_MS (< 1 s). */
static bool open_clipboard_bounded(im_window *owner, HWND *out_hwnd, bool *out_temp) {
    return open_clipboard_wait(owner, IM_CLIPBOARD_WAIT_MS, out_hwnd, out_temp);
}

static HGLOBAL alloc_unicodetext_hglobal(const char *utf8, size_t len, im_clipboard_error *out_err) {
    size_t units = 0u;
    im_clip_parse_status st = im_clip_utf8_to_utf16_len(utf8, len, &units);
    if (st != IM_CLIP_PARSE_OK) {
        *out_err = map_parse_status(st);
        return NULL;
    }
    size_t need = (units + 1u) * 2u;
    HGLOBAL h = make_block(need, 5);
    if (!h) {
        *out_err = IM_CLIPBOARD_ERR_OUT_OF_MEMORY;
        return NULL;
    }
    uint8_t *dst = (uint8_t *)GlobalLock(h);
    if (!dst) {
        free_block(h);
        *out_err = IM_CLIPBOARD_ERR_SYSTEM;
        return NULL;
    }
    size_t wrote = 0u;
    st = im_clip_utf8_to_utf16_bytes(utf8, len, dst, need, &wrote);
    GlobalUnlock(h);
    if (st != IM_CLIP_PARSE_OK) {
        free_block(h);
        *out_err = map_parse_status(st);
        return NULL;
    }
    *out_err = IM_CLIPBOARD_OK;
    return h;
}

static UINT register_format_utf8(const char *format_name, im_clipboard_error *out_err) {
    if (!format_name || !format_name[0]) {
        *out_err = IM_CLIPBOARD_ERR_INVALID;
        return 0u;
    }
    size_t name_len = 0u;
    while (format_name[name_len] != '\0') name_len++;
    if (name_len > 765u) {
        *out_err = IM_CLIPBOARD_ERR_INVALID;
        return 0u;
    }
    size_t units = 0u;
    im_clip_parse_status st = im_clip_utf8_to_utf16_len(format_name, name_len, &units);
    if (st != IM_CLIP_PARSE_OK || units == 0u || units > 255u) {
        *out_err = IM_CLIPBOARD_ERR_INVALID;
        return 0u;
    }
    uint8_t wbytes[514];
    size_t out_b = 0u;
    st = im_clip_utf8_to_utf16_bytes(format_name, name_len, wbytes, sizeof(wbytes), &out_b);
    if (st != IM_CLIP_PARSE_OK) {
        *out_err = map_parse_status(st);
        return 0u;
    }
    WCHAR wname[257];
    size_t wcount = out_b / 2u;
    for (size_t i = 0u; i < wcount; i++) wname[i] = (WCHAR)im_clip_rd16(wbytes + i * 2u);
    UINT fmt = RegisterClipboardFormatW(wname);
    if (fmt == 0u) {
        *out_err = IM_CLIPBOARD_ERR_SYSTEM;
        return 0u;
    }
    *out_err = IM_CLIPBOARD_OK;
    return fmt;
}

/* Convert one ANSI (active CP_ACP) path slice to UTF-8 via MultiByteToWideChar. */
static bool win_acp_to_utf8(void *ctx, const uint8_t *ansi, size_t ansi_len,
                            char *out_utf8, size_t out_cap, size_t *out_len) {
    (void)ctx;
    if (ansi_len == 0u) {
        if (out_len) *out_len = 0u;
        return true;
    }
    if (ansi_len > (size_t)INT32_MAX) return false;
    int wlen = MultiByteToWideChar(CP_ACP, MB_ERR_INVALID_CHARS, (LPCCH)ansi, (int)ansi_len, NULL, 0);
    if (wlen <= 0) return false;
    HANDLE heap = GetProcessHeap();
    if (!heap) return false;
    size_t wbytes_len = (size_t)(wlen + 1) * 2u;
    WCHAR *wbuf = (WCHAR *)HeapAlloc(heap, 0, (size_t)(wlen + 1) * sizeof(WCHAR));
    if (!wbuf) return false;
    int got = MultiByteToWideChar(CP_ACP, MB_ERR_INVALID_CHARS, (LPCCH)ansi, (int)ansi_len, wbuf, wlen);
    if (got != wlen) {
        HeapFree(heap, 0, wbuf);
        return false;
    }
    wbuf[wlen] = 0;
    uint8_t *wbytes = (uint8_t *)HeapAlloc(heap, 0, wbytes_len);
    if (!wbytes) {
        HeapFree(heap, 0, wbuf);
        return false;
    }
    for (int i = 0; i <= wlen; i++) im_clip_wr16(wbytes + (size_t)i * 2u, (uint16_t)wbuf[i]);
    HeapFree(heap, 0, wbuf);

    size_t u16_units = 0u, u8_len = 0u;
    im_clip_parse_status st = im_clip_validate_unicodetext(wbytes, wbytes_len, &u16_units, &u8_len);
    if (st != IM_CLIP_PARSE_OK) {
        HeapFree(heap, 0, wbytes);
        return false;
    }
    if (out_len) *out_len = u8_len;
    bool ok = true;
    if (out_utf8) {
        if (out_cap < u8_len) {
            ok = false;
        } else {
            char *tmp = (char *)HeapAlloc(heap, 0, u8_len + 1u);
            if (!tmp) {
                ok = false;
            } else {
                size_t dec = 0u;
                ok = (im_clip_decode_unicodetext(wbytes, wbytes_len, tmp, u8_len + 1u, &dec) == IM_CLIP_PARSE_OK &&
                      dec == u8_len);
                if (ok) {
                    for (size_t i = 0u; i < u8_len; i++) out_utf8[i] = tmp[i];
                }
                HeapFree(heap, 0, tmp);
            }
        }
    }
    HeapFree(heap, 0, wbytes);
    return ok;
}

static bool clipboard_set_text_wait(im_window *owner, const char *utf8, size_t len, uint32_t wait_ms,
                                  bool check_seq, uint32_t expected_seq,
                                  const volatile int32_t *cancel_flag, bool *out_committed) {
    if (out_committed) *out_committed = false;
    if (!set_last_err(IM_CLIPBOARD_ERR_SYSTEM)) return false;
    if ((!utf8 && len > 0u) || (check_seq && expected_seq == 0u)) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    if (clip_cancelled(cancel_flag)) {
        set_last_err(IM_CLIPBOARD_ERR_CANCELLED);
        return false;
    }
    im_clipboard_error err = IM_CLIPBOARD_OK;
    HGLOBAL h = alloc_unicodetext_hglobal(utf8 ? utf8 : "", len, &err);
    if (!h) {
        set_last_err(err);
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_wait(owner, wait_ms, &hwnd, &is_temp)) {
        free_block(h);
        return false;
    }
    if (check_seq && (uint32_t)GetClipboardSequenceNumber() != expected_seq) {
        CloseClipboard();
        free_block(h);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_CHANGED);
        return false;
    }
    if (clip_cancelled(cancel_flag)) {
        CloseClipboard();
        free_block(h);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_CANCELLED);
        return false;
    }
    if (consume_test_fail_stage(4) || !EmptyClipboard()) {
        CloseClipboard();
        free_block(h);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
        return false;
    }
    if (out_committed) *out_committed = true;
    if (!give_block(CF_UNICODETEXT, h, 2)) {
        CloseClipboard();
        free_block(h);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_LOST);
        return false;
    }
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_set_text(im_window *owner, const char *utf8, size_t len) {
    return clipboard_set_text_wait(owner, utf8, len, IM_CLIPBOARD_WAIT_MS, false, 0u, NULL, NULL);
}

bool im_clipboard_try_set_text_if_seq(im_window *owner, const char *utf8, size_t len, uint32_t expected_seq,
                                      const volatile int32_t *cancel_flag, bool *out_committed) {
    return clipboard_set_text_wait(owner, utf8, len, 0u, true, expected_seq, cancel_flag, out_committed);
}

/* Measure UTF-8 length of CF_UNICODETEXT without allocating or decoding a full copy. */
static bool clipboard_measure_text_utf8(im_window *owner, size_t *out_len) {
    if (out_len) *out_len = 0u;
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) return false;

    HANDLE h = GetClipboardData(CF_UNICODETEXT);
    if (!h) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_NO_DATA);
        return false;
    }
    size_t gsize = (size_t)GlobalSize(h);
    const uint8_t *raw = (const uint8_t *)GlobalLock(h);
    if (!raw) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_MALFORMED);
        return false;
    }
    size_t u16_units = 0u, utf8_len = 0u;
    im_clip_parse_status st = im_clip_validate_unicodetext(raw, gsize, &u16_units, &utf8_len);
    GlobalUnlock(h);
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    if (st != IM_CLIP_PARSE_OK) {
        set_last_err(map_parse_status(st));
        return false;
    }
    if (out_len) *out_len = utf8_len;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_get_text(im_window *owner, char **out_utf8, size_t *out_len) {
    if (out_utf8) *out_utf8 = NULL;
    if (out_len) *out_len = 0u;
    if (!out_utf8 || !out_len) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) return false;

    HANDLE h = GetClipboardData(CF_UNICODETEXT);
    if (!h) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_NO_DATA);
        return false;
    }
    size_t gsize = (size_t)GlobalSize(h);
    const uint8_t *raw = (const uint8_t *)GlobalLock(h);
    if (!raw) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_MALFORMED);
        return false;
    }
    size_t u16_units = 0u, utf8_len = 0u;
    im_clip_parse_status st = im_clip_validate_unicodetext(raw, gsize, &u16_units, &utf8_len);
    if (st != IM_CLIP_PARSE_OK) {
        GlobalUnlock(h);
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(map_parse_status(st));
        return false;
    }
    HANDLE heap = GetProcessHeap();
    char *buf = heap ? (char *)HeapAlloc(heap, 0, utf8_len + 1u) : NULL;
    if (!buf) {
        GlobalUnlock(h);
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }
    size_t decoded_len = 0u;
    st = im_clip_decode_unicodetext(raw, gsize, buf, utf8_len + 1u, &decoded_len);
    GlobalUnlock(h);
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    if (st != IM_CLIP_PARSE_OK) {
        HeapFree(heap, 0, buf);
        set_last_err(map_parse_status(st));
        return false;
    }
    *out_utf8 = buf;
    *out_len = decoded_len;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_try_get_text_bounded(im_window *owner, uint32_t expected_seq, size_t max_utf8_bytes,
                                       char *buf, size_t cap, size_t *out_len,
                                       const volatile int32_t *cancel_flag) {
    if (out_len) *out_len = 0u;
    if (buf && cap > 0u) buf[0] = '\0';
    if (!set_last_err(IM_CLIPBOARD_ERR_SYSTEM)) return false;
    if (!buf || cap == 0u || !out_len || max_utf8_bytes >= cap) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    if (clip_cancelled(cancel_flag)) {
        set_last_err(IM_CLIPBOARD_ERR_CANCELLED);
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_wait(owner, 0u, &hwnd, &is_temp)) return false;
    if (expected_seq != 0u && (uint32_t)GetClipboardSequenceNumber() != expected_seq) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_CHANGED);
        return false;
    }
    if (clip_cancelled(cancel_flag)) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_CANCELLED);
        return false;
    }
    HANDLE h = GetClipboardData(CF_UNICODETEXT);
    if (!h) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_NO_DATA);
        return false;
    }
    size_t gsize = (size_t)GlobalSize(h);
    const uint8_t *raw = (const uint8_t *)GlobalLock(h);
    if (!raw) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_MALFORMED);
        return false;
    }
    size_t decoded_len = 0u;
    im_clip_parse_status st = im_clip_decode_unicodetext_bounded(raw, gsize, max_utf8_bytes, buf, cap, &decoded_len);
    GlobalUnlock(h);
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    if (st != IM_CLIP_PARSE_OK) {
        buf[0] = '\0';
        *out_len = 0u;
        set_last_err(map_parse_status(st));
        return false;
    }
    *out_len = decoded_len;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

static void copy_cstr(char *dst, size_t cap, const char *src) {
    if (!dst || cap == 0u) return;
    size_t i = 0u;
    if (src) {
        while (src[i] && i + 1u < cap) {
            dst[i] = src[i];
            i++;
        }
    }
    dst[i] = '\0';
}

bool im_clipboard_list_formats(im_window *owner, im_clipboard_format_info **out_formats, size_t *out_count) {
    if (out_formats) *out_formats = NULL;
    if (out_count) *out_count = 0u;
    if (!out_formats || !out_count) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) return false;

    HANDLE heap = GetProcessHeap();
    if (!heap) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }

    im_clipboard_format_info *arr = NULL;
    size_t count = 0u, cap = 0u;
    UINT fmt = 0u;
    for (;;) {
        SetLastError(ERROR_SUCCESS);
        fmt = EnumClipboardFormats(fmt);
        if (fmt == 0u) {
            DWORD err = GetLastError();
            if (err != ERROR_SUCCESS) {
                if (arr) HeapFree(heap, 0, arr);
                CloseClipboard();
                release_owner_hwnd(hwnd, is_temp);
                set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
                return false;
            }
            break;
        }
        if (count == cap) {
            size_t new_cap = cap > 0u ? cap * 2u : 16u;
            size_t bytes = new_cap * sizeof(im_clipboard_format_info);
            im_clipboard_format_info *grown = arr
                ? (im_clipboard_format_info *)HeapReAlloc(heap, 0, arr, bytes)
                : (im_clipboard_format_info *)HeapAlloc(heap, 0, bytes);
            if (!grown) {
                if (arr) HeapFree(heap, 0, arr);
                CloseClipboard();
                release_owner_hwnd(hwnd, is_temp);
                set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
                return false;
            }
            arr = grown;
            cap = new_cap;
        }
        im_clipboard_format_info *info = &arr[count];
        info->id = (uint32_t)fmt;
        info->name[0] = '\0';
        info->size_bytes = 0u;
        info->size_available = false;

        const char *std_name = im_clip_standard_format_name((uint32_t)fmt);
        if (std_name) {
            copy_cstr(info->name, sizeof(info->name), std_name);
        } else {
            WCHAR wbuf[260];
            int wn = GetClipboardFormatNameW(fmt, wbuf, 260);
            if (wn > 0) {
                if (wn >= 260) wn = 259;
                wbuf[wn] = 0;
                uint8_t wbytes[520];
                for (int i = 0; i <= wn; i++) im_clip_wr16(wbytes + (size_t)i * 2u, (uint16_t)wbuf[i]);
                size_t u8len = 0u;
                if (im_clip_decode_unicodetext(wbytes, (size_t)(wn + 1) * 2u,
                                               info->name, sizeof(info->name), &u8len) != IM_CLIP_PARSE_OK) {
                    im_clip_format_fallback_name((uint32_t)fmt, info->name, sizeof(info->name));
                }
            } else {
                im_clip_format_fallback_name((uint32_t)fmt, info->name, sizeof(info->name));
            }
        }
        /* Do NOT call GetClipboardData here so delayed-render owners are never materialized during enumeration. */
        count++;
    }

    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    *out_formats = arr;
    *out_count = count;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_get_format_size(im_window *owner, uint32_t format_id, size_t *out_size, bool *out_available) {
    if (out_size) *out_size = 0u;
    if (out_available) *out_available = false;
    if (format_id == 0u || !out_size || !out_available) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) return false;

    if (im_clip_format_is_non_memory(format_id)) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_OK);
        return true;
    }
    HANDLE h = GetClipboardData((UINT)format_id);
    if (h) {
        SetLastError(ERROR_SUCCESS);
        size_t sz = (size_t)GlobalSize(h);
        if (sz > 0u || GetLastError() == ERROR_SUCCESS) {
            *out_size = sz;
            *out_available = true;
        }
    }
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_set_files(im_window *owner, const char *const *utf8_paths, size_t count) {
    size_t need = 0u;
    im_clip_parse_status st = im_clip_measure_dropfiles_wide(utf8_paths, count, &need);
    if (st != IM_CLIP_PARSE_OK) {
        set_last_err(map_parse_status(st));
        return false;
    }
    HGLOBAL h = make_block(need, 5);
    if (!h) {
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }
    uint8_t *dst = (uint8_t *)GlobalLock(h);
    if (!dst) {
        free_block(h);
        set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
        return false;
    }
    size_t wrote = 0u;
    st = im_clip_build_dropfiles_wide(utf8_paths, count, dst, need, &wrote);
    GlobalUnlock(h);
    if (st != IM_CLIP_PARSE_OK) {
        free_block(h);
        set_last_err(map_parse_status(st));
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) {
        free_block(h);
        return false;
    }
    if (consume_test_fail_stage(4) || !EmptyClipboard()) {
        CloseClipboard();
        free_block(h);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
        return false;
    }
    if (!give_block(CF_HDROP, h, 2)) {
        CloseClipboard();
        free_block(h);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_LOST);
        return false;
    }
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_get_files(im_window *owner, im_clipboard_files *out_files) {
    if (!out_files) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    out_files->paths = NULL;
    out_files->count = 0u;

    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) return false;

    HANDLE h = GetClipboardData(CF_HDROP);
    if (!h) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_NO_DATA);
        return false;
    }
    size_t gsize = (size_t)GlobalSize(h);
    const uint8_t *raw = (const uint8_t *)GlobalLock(h);
    if (!raw) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_MALFORMED);
        return false;
    }
    size_t count = 0u, arena_bytes = 0u;
    im_clip_parse_status st = im_clip_validate_dropfiles_ex(raw, gsize, win_acp_to_utf8, NULL, &count, &arena_bytes);
    if (st != IM_CLIP_PARSE_OK) {
        GlobalUnlock(h);
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(map_parse_status(st));
        return false;
    }
    HANDLE heap = GetProcessHeap();
    char **paths = heap ? (char **)HeapAlloc(heap, 0, count * sizeof(char *)) : NULL;
    char *arena = (paths && heap) ? (char *)HeapAlloc(heap, 0, arena_bytes) : NULL;
    if (!paths || !arena) {
        if (arena) HeapFree(heap, 0, arena);
        if (paths) HeapFree(heap, 0, paths);
        GlobalUnlock(h);
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }
    size_t decoded_count = 0u;
    st = im_clip_decode_dropfiles_ex(raw, gsize, win_acp_to_utf8, NULL, paths, count, arena, arena_bytes, &decoded_count);
    GlobalUnlock(h);
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    if (st != IM_CLIP_PARSE_OK) {
        HeapFree(heap, 0, arena);
        HeapFree(heap, 0, paths);
        set_last_err(map_parse_status(st));
        return false;
    }
    out_files->paths = paths;
    out_files->count = decoded_count;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_set_private_with_text(im_window *owner, const char *format_name,
                                        const uint8_t *data, size_t data_len,
                                        const char *fallback_utf8, size_t fallback_len) {
    if ((!data && data_len > 0u) || (!fallback_utf8 && fallback_len > 0u) || data_len > IM_CLIP_MAX_BYTES) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    /* Prepare BOTH blocks and register the format BEFORE calling OpenClipboard/EmptyClipboard so
       any preparation failure leaves the previous clipboard contents completely untouched. */
    im_clipboard_error err = IM_CLIPBOARD_OK;
    UINT fmt = register_format_utf8(format_name, &err);
    if (fmt == 0u) {
        set_last_err(err);
        return false;
    }
    if (consume_test_fail_stage(1)) {
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }
    HGLOBAL h_text = alloc_unicodetext_hglobal(fallback_utf8 ? fallback_utf8 : "", fallback_len, &err);
    if (!h_text) {
        set_last_err(err);
        return false;
    }
    size_t alloc_len = data_len > 0u ? data_len : 1u;
    HGLOBAL h_priv = make_block(alloc_len, 6);
    if (!h_priv) {
        free_block(h_text);
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }
    uint8_t *p_dst = (uint8_t *)GlobalLock(h_priv);
    if (!p_dst) {
        free_block(h_priv);
        free_block(h_text);
        set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
        return false;
    }
    for (size_t i = 0u; i < data_len; i++) p_dst[i] = data[i];
    GlobalUnlock(h_priv);

    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) {
        free_block(h_priv);
        free_block(h_text);
        return false;
    }
    if (consume_test_fail_stage(4) || !EmptyClipboard()) {
        CloseClipboard();
        free_block(h_priv);
        free_block(h_text);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_SYSTEM);
        return false;
    }
    if (!give_block(fmt, h_priv, 2)) {
        CloseClipboard();
        free_block(h_priv);
        free_block(h_text);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_LOST);
        return false;
    }
    /* Windows now owns h_priv; if CF_UNICODETEXT fails, free ONLY h_text and report IM_CLIPBOARD_ERR_PARTIAL. */
    if (!give_block(CF_UNICODETEXT, h_text, 3)) {
        CloseClipboard();
        free_block(h_text);
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_PARTIAL);
        return false;
    }
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

bool im_clipboard_get_private(im_window *owner, const char *format_name,
                              uint8_t **out_data, size_t *out_len) {
    if (out_data) *out_data = NULL;
    if (out_len) *out_len = 0u;
    if (!out_data || !out_len) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    im_clipboard_error err = IM_CLIPBOARD_OK;
    UINT fmt = register_format_utf8(format_name, &err);
    if (fmt == 0u) {
        set_last_err(err);
        return false;
    }
    HWND hwnd = NULL;
    bool is_temp = false;
    if (!open_clipboard_bounded(owner, &hwnd, &is_temp)) return false;

    HANDLE h = GetClipboardData(fmt);
    if (!h) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_NO_DATA);
        return false;
    }
    size_t gsize = (size_t)GlobalSize(h);
    if (gsize > IM_CLIP_MAX_BYTES) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_TOO_LARGE);
        return false;
    }
    const uint8_t *raw = (const uint8_t *)GlobalLock(h);
    if (!raw) {
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_MALFORMED);
        return false;
    }
    HANDLE heap = GetProcessHeap();
    uint8_t *buf = heap ? (uint8_t *)HeapAlloc(heap, 0, gsize > 0u ? gsize : 1u) : NULL;
    if (!buf) {
        GlobalUnlock(h);
        CloseClipboard();
        release_owner_hwnd(hwnd, is_temp);
        set_last_err(IM_CLIPBOARD_ERR_OUT_OF_MEMORY);
        return false;
    }
    for (size_t i = 0u; i < gsize; i++) buf[i] = raw[i];
    GlobalUnlock(h);
    CloseClipboard();
    release_owner_hwnd(hwnd, is_temp);
    *out_data = buf;
    *out_len = gsize;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}

static im_host_result win_host_clipboard_get_utf8(void *ctx, char *buf, size_t cap, size_t *out_len) {
    /* Length-only query avoids allocating or decoding a full copy of multi-megabyte text. */
    if (!buf || cap == 0u) {
        size_t need = 0u;
        if (!clipboard_measure_text_utf8((im_window *)ctx, &need)) {
            return im_clipboard_last_error() == IM_CLIPBOARD_ERR_INVALID ? IM_HOST_INVALID : IM_HOST_FAILED;
        }
        if (out_len) *out_len = need;
        return IM_HOST_OK;
    }
    char *text = NULL;
    size_t len = 0u;
    if (!im_clipboard_get_text((im_window *)ctx, &text, &len)) {
        return im_clipboard_last_error() == IM_CLIPBOARD_ERR_INVALID ? IM_HOST_INVALID : IM_HOST_FAILED;
    }
    if (out_len) *out_len = len;
    size_t copy = len < (cap - 1u) ? len : (cap - 1u);
    /* Never split a multi-byte UTF-8 sequence when truncating to caller buffer capacity. */
    if (copy < len) {
        while (copy > 0u && (((uint8_t)text[copy] & 0xC0u) == 0x80u)) {
            copy--;
        }
    }
    for (size_t i = 0u; i < copy; i++) buf[i] = text[i];
    buf[copy] = '\0';
    im_clipboard_free(text);
    return IM_HOST_OK;
}

static im_host_result win_host_clipboard_set_utf8(void *ctx, const char *utf8, size_t len) {
    if (!im_clipboard_set_text((im_window *)ctx, utf8, len)) {
        return im_clipboard_last_error() == IM_CLIPBOARD_ERR_INVALID ? IM_HOST_INVALID : IM_HOST_FAILED;
    }
    return IM_HOST_OK;
}

bool im_win_host_add_clipboard(struct im_host *host) {
    if (!host || host->version < 2u || host->size < IM_HOST_V2_SIZE) {
        set_last_err(IM_CLIPBOARD_ERR_INVALID);
        return false;
    }
    host->clipboard_get_utf8 = win_host_clipboard_get_utf8;
    host->clipboard_set_utf8 = win_host_clipboard_set_utf8;
    set_last_err(IM_CLIPBOARD_OK);
    return true;
}
