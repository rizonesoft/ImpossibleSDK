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
static im_backdrop_kind backdrop_for_frame(RECT client, const im_material_region *regions, uint32_t count) {
    for (uint32_t i = count; i-- > 0u;) { /* the last recorded window background wins */
        const im_material_region *r = &regions[i];
        if (!im_material_region_covers_client(r, client.right, client.bottom)) continue;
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
    RECT client = {0, 0, 0, 0};
    if (window->state && window->state->native && !GetClientRect(window->state->native, &client)) {
        window->backdrop_active = false;
        return IM_HOST_UNSUPPORTED;
    }
    im_backdrop_kind want = backdrop_for_frame(client, regions, count);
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

typedef DWORD (WINAPI *get_sys_color_fn)(int);
typedef BOOL (WINAPI *spi_w_fn)(UINT, UINT, PVOID, UINT);
typedef HRESULT (WINAPI *dwm_get_color_fn)(DWORD *, BOOL *);

static get_sys_color_fn resolve_get_sys_color(void) {
    static void *cached = NULL;
    void *p = __atomic_load_n(&cached, __ATOMIC_ACQUIRE);
    if (!p) {
        HMODULE u32 = LoadLibraryW(L"user32.dll");
        void *fn = u32 ? (void *)GetProcAddress(u32, "GetSysColor") : NULL;
        p = fn ? fn : (void *)(uintptr_t)1;
        __atomic_store_n(&cached, p, __ATOMIC_RELEASE);
    }
    return (p == (void *)(uintptr_t)1) ? NULL : (get_sys_color_fn)p;
}

static spi_w_fn resolve_spi_w(void) {
    static void *cached = NULL;
    void *p = __atomic_load_n(&cached, __ATOMIC_ACQUIRE);
    if (!p) {
        HMODULE u32 = LoadLibraryW(L"user32.dll");
        void *fn = u32 ? (void *)GetProcAddress(u32, "SystemParametersInfoW") : NULL;
        p = fn ? fn : (void *)(uintptr_t)1;
        __atomic_store_n(&cached, p, __ATOMIC_RELEASE);
    }
    return (p == (void *)(uintptr_t)1) ? NULL : (spi_w_fn)p;
}

static dwm_get_color_fn resolve_dwm_get_color(void) {
    static void *cached = NULL;
    void *p = __atomic_load_n(&cached, __ATOMIC_ACQUIRE);
    if (!p) {
        HMODULE dwm = LoadLibraryW(L"dwmapi.dll");
        void *fn = dwm ? (void *)GetProcAddress(dwm, "DwmGetColorizationColor") : NULL;
        p = fn ? fn : (void *)(uintptr_t)1;
        __atomic_store_n(&cached, p, __ATOMIC_RELEASE);
    }
    return (p == (void *)(uintptr_t)1) ? NULL : (dwm_get_color_fn)p;
}

static uint32_t colorref_to_argb(DWORD cr) {
    uint32_t r = cr & 0xFFu;
    uint32_t g = (cr >> 8) & 0xFFu;
    uint32_t b = (cr >> 16) & 0xFFu;
    return 0xFF000000u | (r << 16) | (g << 8) | b;
}

static uint32_t blend_rgb(uint32_t base, uint32_t target, uint32_t num, uint32_t den) {
    uint32_t r0 = (base >> 16) & 0xFFu, g0 = (base >> 8) & 0xFFu, b0 = base & 0xFFu;
    uint32_t r1 = (target >> 16) & 0xFFu, g1 = (target >> 8) & 0xFFu, b1 = target & 0xFFu;
    uint32_t r = (r0 * (den - num) + r1 * num + den / 2u) / den;
    uint32_t g = (g0 * (den - num) + g1 * num + den / 2u) / den;
    uint32_t b = (b0 * (den - num) + b1 * num + den / 2u) / den;
    return 0xFF000000u | (r << 16) | (g << 8) | b;
}

static bool read_reg_color_slot(reg_get_value_fn get_value, const wchar_t *name, uint32_t *out_argb) {
    if (!get_value) return false;
    wchar_t rgb_buf[32] = {0};
    DWORD rsize = sizeof(rgb_buf);
    if (get_value(HKEY_CURRENT_USER, L"Control Panel\\Colors", name,
                  0x00000002u /* RRF_RT_REG_SZ */, NULL, rgb_buf, &rsize) != 0) {
        return false;
    }
    return parse_rgb_triplet(rgb_buf, out_argb);
}

static bool read_sys_color_slot(get_sys_color_fn get_sys, reg_get_value_fn get_value,
                                int sys_idx, const wchar_t *reg_name, uint32_t *out_argb) {
    if (get_sys) {
        *out_argb = colorref_to_argb(get_sys(sys_idx));
        return true;
    }
    return read_reg_color_slot(get_value, reg_name, out_argb);
}

static void fill_accent_fallback_ramp(im_palette *pal, uint32_t base) {
    uint32_t opaque = 0xFF000000u | (base & 0x00FFFFFFu);
    pal->slot[IM_SLOT_ACCENT] = opaque;
    pal->slot[IM_SLOT_COLOR_CONTROL_ACCENT] = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_1] = blend_rgb(opaque, 0xFFFFFFFFu, 15u, 100u);
    pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_2] = blend_rgb(opaque, 0xFFFFFFFFu, 48u, 100u);
    pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_3] = blend_rgb(opaque, 0xFFFFFFFFu, 72u, 100u);
    pal->slot[IM_SLOT_ACCENT_COLOR_DARK_1]  = blend_rgb(opaque, 0xFF000000u, 16u, 100u);
    pal->slot[IM_SLOT_ACCENT_COLOR_DARK_2]  = blend_rgb(opaque, 0xFF000000u, 38u, 100u);
    pal->slot[IM_SLOT_ACCENT_COLOR_DARK_3]  = blend_rgb(opaque, 0xFF000000u, 62u, 100u);
}

static bool read_accent_slots(reg_get_value_fn get_value, im_palette *pal) {
    if (get_value) {
        uint8_t bytes[32] = {0};
        DWORD bsize = sizeof(bytes);
        if (get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Accent",
                      L"AccentPalette", 0x00000008u /* RRF_RT_REG_BINARY */, NULL, bytes, &bsize) == 0 &&
            bsize >= 28u) {
            pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_3] = 0xFF000000u | ((uint32_t)bytes[0] << 16) | ((uint32_t)bytes[1] << 8) | bytes[2];
            pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_2] = 0xFF000000u | ((uint32_t)bytes[4] << 16) | ((uint32_t)bytes[5] << 8) | bytes[6];
            pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_1] = 0xFF000000u | ((uint32_t)bytes[8] << 16) | ((uint32_t)bytes[9] << 8) | bytes[10];
            uint32_t base = 0xFF000000u | ((uint32_t)bytes[12] << 16) | ((uint32_t)bytes[13] << 8) | bytes[14];
            pal->slot[IM_SLOT_ACCENT] = base;
            pal->slot[IM_SLOT_COLOR_CONTROL_ACCENT] = base;
            pal->slot[IM_SLOT_ACCENT_COLOR_DARK_1] = 0xFF000000u | ((uint32_t)bytes[16] << 16) | ((uint32_t)bytes[17] << 8) | bytes[18];
            pal->slot[IM_SLOT_ACCENT_COLOR_DARK_2] = 0xFF000000u | ((uint32_t)bytes[20] << 16) | ((uint32_t)bytes[21] << 8) | bytes[22];
            pal->slot[IM_SLOT_ACCENT_COLOR_DARK_3] = 0xFF000000u | ((uint32_t)bytes[24] << 16) | ((uint32_t)bytes[25] << 8) | bytes[26];
            return true;
        }
        DWORD dwm_abgr = 0u, dsize = sizeof(dwm_abgr);
        if (get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\DWM",
                      L"AccentColor", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &dwm_abgr, &dsize) == 0) {
            fill_accent_fallback_ramp(pal, colorref_to_argb(dwm_abgr));
            return true;
        }
    }
    dwm_get_color_fn dwm_color = resolve_dwm_get_color();
    if (dwm_color) {
        DWORD argb = 0u;
        BOOL opaque_blend = FALSE;
        if (SUCCEEDED(dwm_color(&argb, &opaque_blend))) {
            fill_accent_fallback_ramp(pal, 0xFF000000u | (argb & 0x00FFFFFFu));
            return true;
        }
    }
    return false;
}

bool im_win_read_system_palette(im_palette *out_palette) {
    if (!out_palette) return false;
    im_palette pal;
    memset(&pal, 0, sizeof(pal));

    reg_get_value_fn get_value = resolve_reg_get_value();
    get_sys_color_fn get_sys = resolve_get_sys_color();
    spi_w_fn spi_w = resolve_spi_w();

    /* Determine High Contrast state via SPI_GETHIGHCONTRAST first, falling back to registry Flags. */
    bool hc_known = false;
    bool hc_on = false;
    if (spi_w) {
        typedef struct { UINT cbSize; DWORD dwFlags; LPWSTR lpszDefaultScheme; } hc_struct;
        hc_struct hc = { (UINT)sizeof(hc_struct), 0u, NULL };
        if (spi_w(0x0042u /* SPI_GETHIGHCONTRAST */, (UINT)sizeof(hc), &hc, 0u)) {
            hc_known = true;
            hc_on = ((hc.dwFlags & 1u /* HCF_HIGHCONTRASTON */) != 0u);
        }
    }
    if (!hc_known && get_value) {
        wchar_t flags_buf[32] = {0};
        DWORD fsize = sizeof(flags_buf);
        if (get_value(HKEY_CURRENT_USER, L"Control Panel\\Accessibility\\HighContrast",
                      L"Flags", 0x00000002u /* RRF_RT_REG_SZ */, NULL, flags_buf, &fsize) == 0) {
            uint32_t hc_flags = 0u;
            const wchar_t *p = flags_buf;
            while (*p >= L'0' && *p <= L'9') { hc_flags = hc_flags * 10u + (uint32_t)(*p - L'0'); p++; }
            hc_known = true;
            hc_on = ((hc_flags & 1u) != 0u);
        }
    }
    if (!hc_known) return false;

    /* Read all system color slots (used in High Contrast and available for system-color consumers). */
    bool sys_ok = true;
    sys_ok = read_sys_color_slot(get_sys, get_value, 8  /* COLOR_WINDOWTEXT */,    L"WindowText",       &pal.slot[IM_SLOT_COLOR_WINDOW_TEXT]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 5  /* COLOR_WINDOW */,        L"Window",           &pal.slot[IM_SLOT_COLOR_WINDOW]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 15 /* COLOR_BTNFACE */,       L"ButtonFace",       &pal.slot[IM_SLOT_COLOR_BUTTON_FACE]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 18 /* COLOR_BTNTEXT */,       L"ButtonText",       &pal.slot[IM_SLOT_COLOR_BUTTON_TEXT]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 13 /* COLOR_HIGHLIGHT */,     L"Hilight",          &pal.slot[IM_SLOT_COLOR_HIGHLIGHT]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 14 /* COLOR_HIGHLIGHTTEXT */, L"HilightText",      &pal.slot[IM_SLOT_COLOR_HIGHLIGHT_TEXT]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 26 /* COLOR_HOTLIGHT */,      L"HotTrackingColor", &pal.slot[IM_SLOT_COLOR_HOTLIGHT]) && sys_ok;
    sys_ok = read_sys_color_slot(get_sys, get_value, 17 /* COLOR_GRAYTEXT */,      L"GrayText",         &pal.slot[IM_SLOT_COLOR_GRAY_TEXT]) && sys_ok;
    pal.slot[IM_SLOT_COLOR_DISABLED_TEXT] = pal.slot[IM_SLOT_COLOR_GRAY_TEXT];

    if (hc_on) {
        if (!sys_ok) return false;
        pal.theme = IM_CONTRAST;
        if (!read_accent_slots(get_value, &pal)) {
            fill_accent_fallback_ramp(&pal, pal.slot[IM_SLOT_COLOR_HIGHLIGHT]);
        }
        pal.slot[IM_SLOT_COLOR_CONTROL_ACCENT] = pal.slot[IM_SLOT_COLOR_HIGHLIGHT];
        *out_palette = pal;
        return true;
    }

    if (!get_value) return false;
    DWORD apps_light = 0u, lsize = sizeof(apps_light);
    if (get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                  L"AppsUseLightTheme", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &apps_light, &lsize) != 0) {
        return false;
    }
    pal.theme = apps_light ? IM_LIGHT : IM_DARK;
    if (!read_accent_slots(get_value, &pal)) {
        return false;
    }
    *out_palette = pal;
    return true;
}

static im_host_result win_system_palette(void *ctx, im_palette *out_palette) {
    if (!out_palette) return IM_HOST_INVALID;
    im_window *window = (im_window *)ctx;
    im_palette fresh;
    if (im_win_read_system_palette(&fresh)) {
        if (window && window->state) {
            window->state->last_palette = fresh;
            window->state->has_palette = true;
            window->state->palette_retry_pending = false;
        }
        *out_palette = fresh;
        return IM_HOST_OK;
    }
    if (window && window->state && window->state->has_palette) {
        window->state->palette_retry_pending = true;
        *out_palette = window->state->last_palette;
    }
    return IM_HOST_UNSUPPORTED;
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
