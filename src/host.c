/* Impossible SDK: Windows Tier 0/1 implementation of the portable im_host callback table. */
#include <impossible/win_host.h>
#include "host.h"
#include "input.h"
#include "window_state.h"
#include <windows.h>

static void *win_alloc(void *ctx, size_t size) {
    (void)ctx;
    if (size == 0u) return NULL;
    HANDLE heap = GetProcessHeap();
    if (!heap) return NULL;
    return HeapAlloc(heap, HEAP_ZERO_MEMORY, size);
}

static void *win_realloc(void *ctx, void *ptr, size_t old_size, size_t new_size) {
    (void)ctx;
    (void)old_size;
    HANDLE heap = GetProcessHeap();
    if (!heap) return NULL;
    if (new_size == 0u) {
        if (ptr) HeapFree(heap, 0, ptr);
        return NULL;
    }
    if (!ptr) {
        return HeapAlloc(heap, HEAP_ZERO_MEMORY, new_size);
    }
    return HeapReAlloc(heap, HEAP_ZERO_MEMORY, ptr, new_size);
}

static void win_free(void *ctx, void *ptr, size_t size) {
    (void)ctx;
    (void)size;
    if (!ptr) return;
    HANDLE heap = GetProcessHeap();
    if (heap) HeapFree(heap, 0, ptr);
}

static uint32_t win_now_ms(void *ctx) {
    (void)ctx;
    LARGE_INTEGER freq, count;
    if (!QueryPerformanceFrequency(&freq) || freq.QuadPart <= 0) return 0u;
    if (!QueryPerformanceCounter(&count) || count.QuadPart < 0) return 0u;
    uint64_t c = (uint64_t)count.QuadPart;
    uint64_t f = (uint64_t)freq.QuadPart;
    uint64_t sec = c / f;
    uint64_t rem = c % f;
    uint64_t ms = sec * 1000ULL + (rem * 1000ULL) / f;
    return (uint32_t)ms;
}

HCURSOR im_win_cursor_for_kind(int kind) {
    LPCWSTR id = (LPCWSTR)IDC_ARROW;
    switch (kind) {
    case IM_CURSOR_ARROW: id = (LPCWSTR)IDC_ARROW; break;
    case IM_CURSOR_IBEAM: id = (LPCWSTR)IDC_IBEAM; break;
    case IM_CURSOR_HAND: id = (LPCWSTR)IDC_HAND; break;
    case IM_CURSOR_SIZE_WE: id = (LPCWSTR)IDC_SIZEWE; break;
    case IM_CURSOR_SIZE_NS: id = (LPCWSTR)IDC_SIZENS; break;
    case IM_CURSOR_WAIT: id = (LPCWSTR)IDC_WAIT; break;
    default: return NULL;
    }
    return LoadCursorW(NULL, id);
}

static im_host_result win_set_cursor(void *ctx, im_cursor cursor) {
    if (cursor < IM_CURSOR_ARROW || cursor > IM_CURSOR_WAIT) {
        return IM_HOST_INVALID;
    }
    HCURSOR hcur = im_win_cursor_for_kind((int)cursor);
    if (!hcur) return IM_HOST_FAILED;
    if (ctx) {
        im_window *window = (im_window *)ctx;
        window->cursor_kind = (int)cursor;
        if (window->state) {
            window->state->cursor = hcur;
        }
    }
    SetCursor(hcur);
    return IM_HOST_OK;
}

/* The window backdrop a frame asks for: the window-backdrop region that covers the whole client, unless the user's
   settings force its fallback; no such region asks for none. */
static im_backdrop_kind backdrop_for_frame(const im_window *window, const im_material_region *regions, uint32_t count) {
    RECT client = {0, 0, 0, 0};
    if (window->state && window->state->native) GetClientRect(window->state->native, &client);
    for (uint32_t i = count; i-- > 0u;) { /* the last recorded window background wins */
        const im_material_region *r = &regions[i];
        if (r->kind != IM_MATERIAL_MICA && r->kind != IM_MATERIAL_MICA_ALT &&
            r->kind != IM_MATERIAL_ACRYLIC_BACKDROP) continue;
        if ((r->device_bounds.left >> 16) > 0 || (r->device_bounds.top >> 16) > 0 ||
            ((r->device_bounds.right + IM_ONE - 1) >> 16) < client.right ||
            ((r->device_bounds.bottom + IM_ONE - 1) >> 16) < client.bottom) continue;
        if (r->forced_fallback) return IM_BACKDROP_NONE;
        if (r->kind == IM_MATERIAL_MICA) return IM_BACKDROP_MICA;
        if (r->kind == IM_MATERIAL_MICA_ALT) return IM_BACKDROP_MICA_ALT;
        return IM_BACKDROP_ACRYLIC;
    }
    return IM_BACKDROP_NONE;
}

static im_host_result win_present_materials(void *ctx, const im_material_region *regions, uint32_t count) {
    im_window *window = (im_window *)ctx;
    if (!window) return IM_HOST_INVALID;
    if (count > 0u && !regions) return IM_HOST_INVALID;
    im_backdrop_kind want = backdrop_for_frame(window, regions, count);
    if (want == window->applied_backdrop && (want == IM_BACKDROP_NONE) == !window->backdrop_active) return IM_HOST_OK;
    if (im_window_set_backdrop(window, want)) return IM_HOST_OK;
    /* Refused (older Windows, or DWM failed): the frame keeps its fallback colours. */
    window->backdrop_active = false;
    return IM_HOST_UNSUPPORTED;
}

typedef LONG (WINAPI *reg_get_value_fn)(HKEY, LPCWSTR, LPCWSTR, DWORD, LPDWORD, PVOID, LPDWORD);

static im_host_result win_transparency_enabled(void *ctx, bool *out_enabled) {
    (void)ctx;
    if (!out_enabled) return IM_HOST_INVALID;
    *out_enabled = true; /* Windows' default when the value is absent */
    static bool probed = false;
    static reg_get_value_fn get_value = NULL;
    if (!probed) {
        probed = true;
        HMODULE advapi = LoadLibraryW(L"advapi32.dll");
        if (advapi) get_value = (reg_get_value_fn)(void *)GetProcAddress(advapi, "RegGetValueW");
    }
    if (!get_value) return IM_HOST_UNSUPPORTED;
    DWORD value = 1u, size = sizeof(value);
    LONG rc = get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                        L"EnableTransparency", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &value, &size);
    if (rc == 0) *out_enabled = (value != 0u);
    return IM_HOST_OK;
}

void im_win_host_init(im_host *host, im_window *window) {
    if (!host) return;
    memset(host, 0, sizeof(*host));
    host->version = IM_HOST_VERSION;
    host->size = (uint32_t)sizeof(*host);
    host->ctx = window;
    host->alloc = win_alloc;
    host->realloc = win_realloc;
    host->free = win_free;
    host->now_ms = win_now_ms;
    host->set_cursor = win_set_cursor;
    host->present_materials = win_present_materials;
    host->transparency_enabled = win_transparency_enabled;
}

bool im_win_event_to_input(const im_event *wev, im_input_event *out) {
    if (!wev || !out) return false;
    memset(out, 0, sizeof(*out));
    out->dev_x = (im_fixed)((int64_t)wev->x * (int64_t)IM_ONE);
    out->dev_y = (im_fixed)((int64_t)wev->y * (int64_t)IM_ONE);
    out->wheel_dx = wev->dx;
    out->wheel_dy = wev->dy;
    out->key = wev->key;
    out->codepoint = wev->codepoint;
    out->pointer_id = wev->pointer_id;
    out->mods = wev->mods;
    switch (wev->kind) {
    case IM_POINTER_MOVE:
        out->kind = IM_INPUT_POINTER_MOVE;
        out->device = IM_DEVICE_MOUSE;
        out->pointer_id = 0u;
        return true;
    case IM_POINTER_DOWN:
        out->kind = IM_INPUT_POINTER_DOWN;
        out->device = IM_DEVICE_MOUSE;
        out->pointer_id = 0u;
        return true;
    case IM_POINTER_UP:
        out->kind = IM_INPUT_POINTER_UP;
        out->device = IM_DEVICE_MOUSE;
        out->pointer_id = 0u;
        return true;
    case IM_POINTER_CANCEL:
        out->kind = IM_INPUT_POINTER_CANCEL;
        out->device = IM_DEVICE_MOUSE;
        out->pointer_id = 0u;
        return true;
    case IM_POINTER_WHEEL:
        out->kind = IM_INPUT_POINTER_WHEEL;
        out->device = IM_DEVICE_MOUSE;
        out->pointer_id = 0u;
        return true;
    case IM_TOUCH_DOWN:
        out->kind = IM_INPUT_POINTER_DOWN;
        out->device = IM_DEVICE_TOUCH;
        return true;
    case IM_TOUCH_MOVE:
        out->kind = IM_INPUT_POINTER_MOVE;
        out->device = IM_DEVICE_TOUCH;
        return true;
    case IM_TOUCH_UP:
        out->kind = IM_INPUT_POINTER_UP;
        out->device = IM_DEVICE_TOUCH;
        return true;
    case IM_TOUCH_CANCEL:
        out->kind = IM_INPUT_POINTER_CANCEL;
        out->device = IM_DEVICE_TOUCH;
        return true;
    case IM_KEY_DOWN:
        out->kind = IM_INPUT_KEY_DOWN;
        return true;
    case IM_KEY_UP:
        out->kind = IM_INPUT_KEY_UP;
        return true;
    case IM_TEXT_INPUT:
        out->kind = IM_INPUT_TEXT;
        return true;
    case IM_DPI_CHANGED:
        out->kind = IM_INPUT_DPI_CHANGED;
        out->new_scale = wev->dpi > 0
            ? (im_fixed)(((int64_t)wev->dpi * (int64_t)IM_ONE + 48) / 96)
            : IM_ONE;
        return true;
    case IM_THEME_CHANGED:
    default:
        return false;
    }
}
