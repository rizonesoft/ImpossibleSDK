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
        if (r->opacity != 255u || r->has_nonrect_clip) continue;
        if (r->radii.top_left > 0 || r->radii.top_right > 0 || r->radii.bottom_right > 0 || r->radii.bottom_left > 0) continue;
        if (r->clip_left > 0 || r->clip_top > 0 || r->clip_right < client.right || r->clip_bottom < client.bottom) continue;
        if ((int64_t)r->device_bounds.left > 0 || (int64_t)r->device_bounds.top > 0 ||
            (int64_t)r->device_bounds.right < (int64_t)client.right * (int64_t)IM_ONE ||
            (int64_t)r->device_bounds.bottom < (int64_t)client.bottom * (int64_t)IM_ONE) continue;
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

static reg_get_value_fn resolve_reg_get_value(void) {
    static void *cached_fn = NULL;
    void *p = __atomic_load_n(&cached_fn, __ATOMIC_ACQUIRE);
    if (!p) {
        HMODULE advapi = LoadLibraryW(L"advapi32.dll");
        void *fn = advapi ? (void *)GetProcAddress(advapi, "RegGetValueW") : NULL;
        p = fn ? fn : (void *)(uintptr_t)1;
        __atomic_store_n(&cached_fn, p, __ATOMIC_RELEASE);
    }
    return (p == (void *)(uintptr_t)1) ? NULL : (reg_get_value_fn)p;
}

static bool parse_rgb_triplet(const wchar_t *s, uint32_t *out_argb) {
    if (!s || !out_argb) return false;
    uint32_t comps[3] = {0u, 0u, 0u};
    for (int i = 0; i < 3; i++) {
        while (*s == L' ' || *s == L'\t') s++;
        if (*s < L'0' || *s > L'9') return false;
        uint32_t v = 0u;
        while (*s >= L'0' && *s <= L'9') { v = v * 10u + (uint32_t)(*s - L'0'); s++; }
        if (v > 255u) v = 255u;
        comps[i] = v;
    }
    *out_argb = 0xFF000000u | (comps[0] << 16) | (comps[1] << 8) | comps[2];
    return true;
}

static im_host_result win_transparency_enabled(void *ctx, bool *out_enabled) {
    (void)ctx;
    if (!out_enabled) return IM_HOST_INVALID;
    *out_enabled = true; /* Windows' default when the value is absent */
    reg_get_value_fn get_value = resolve_reg_get_value();
    if (!get_value) return IM_HOST_UNSUPPORTED;
    DWORD value = 1u, size = sizeof(value);
    LONG rc = get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                        L"EnableTransparency", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &value, &size);
    if (rc == 0) *out_enabled = (value != 0u);
    return IM_HOST_OK;
}

static im_host_result win_system_palette(void *ctx, im_palette *out_palette) {
    (void)ctx;
    if (!out_palette) return IM_HOST_INVALID;
    *out_palette = (im_palette){.theme = IM_DARK};
    reg_get_value_fn get_value = resolve_reg_get_value();
    if (!get_value) return IM_HOST_UNSUPPORTED;
    /* Check Windows High Contrast first (HKCU\Control Panel\Accessibility\HighContrast\Flags bit 0 = HCF_HIGHCONTRASTON). */
    wchar_t flags_buf[32] = {0};
    DWORD fsize = sizeof(flags_buf);
    LONG frc = get_value(HKEY_CURRENT_USER, L"Control Panel\\Accessibility\\HighContrast",
                         L"Flags", 0x00000002u /* RRF_RT_REG_SZ */, NULL, flags_buf, &fsize);
    uint32_t hc_flags = 0u;
    if (frc == 0) {
        const wchar_t *p = flags_buf;
        while (*p >= L'0' && *p <= L'9') { hc_flags = hc_flags * 10u + (uint32_t)(*p - L'0'); p++; }
    }
    if ((hc_flags & 1u) != 0u) {
        out_palette->theme = IM_CONTRAST;
        out_palette->slot[IM_SLOT_COLOR_WINDOW] = 0xFF000000u;
        wchar_t rgb_buf[32] = {0};
        DWORD rsize = sizeof(rgb_buf);
        if (get_value(HKEY_CURRENT_USER, L"Control Panel\\Colors", L"Window",
                      0x00000002u /* RRF_RT_REG_SZ */, NULL, rgb_buf, &rsize) == 0) {
            uint32_t win_argb = 0xFF000000u;
            if (parse_rgb_triplet(rgb_buf, &win_argb)) {
                out_palette->slot[IM_SLOT_COLOR_WINDOW] = win_argb;
            }
        }
        return IM_HOST_OK;
    }
    DWORD apps_light = 0u, lsize = sizeof(apps_light);
    if (get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                  L"AppsUseLightTheme", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &apps_light, &lsize) == 0) {
        out_palette->theme = apps_light ? IM_LIGHT : IM_DARK;
    }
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
    host->system_palette = win_system_palette;
}

typedef LANGID (WINAPI *get_thread_ui_lang_fn)(void);

static bool win_thread_uses_turkic_casing(void) {
    static void *cached_fn = NULL;
    void *p = __atomic_load_n(&cached_fn, __ATOMIC_ACQUIRE);
    if (!p) {
        HMODULE k32 = LoadLibraryW(L"kernel32.dll");
        void *fn = k32 ? (void *)GetProcAddress(k32, "GetThreadUILanguage") : NULL;
        p = fn ? fn : (void *)(uintptr_t)1;
        __atomic_store_n(&cached_fn, p, __ATOMIC_RELEASE);
    }
    if (p == (void *)(uintptr_t)1) return false;
    uint16_t primary = (uint16_t)(((get_thread_ui_lang_fn)p)() & 0x3FFu);
    return primary == 0x1Fu /* LANG_TURKISH */ || primary == 0x2Cu /* LANG_AZERI */;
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
        if (win_thread_uses_turkic_casing()) out->mods |= IM_INPUT_MOD_TURKIC;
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
