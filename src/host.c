/* Impossible SDK: Windows Tier 0/1 implementation of the portable im_host callback table. */
#include <impossible/win_host.h>
#include "accent.h"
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

static bool read_transparency_reg(reg_get_value_fn get_value, bool *out_enabled) {
    if (!out_enabled || !get_value) return false;
    DWORD value = 1u, size = sizeof(value);
    LONG rc = get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                        L"EnableTransparency", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &value, &size);
    if (rc == 0) {
        *out_enabled = (value != 0u);
        return true;
    }
    /* Windows defaults EnableTransparency to enabled ONLY when the value/key is absent (2/3);
       propagate all other registry read errors so a running window retains its last good setting. */
    if (rc == 2 /* ERROR_FILE_NOT_FOUND */ || rc == 3 /* ERROR_PATH_NOT_FOUND */) {
        *out_enabled = true;
        return true;
    }
    return false;
}

static im_host_result win_transparency_enabled(void *ctx, bool *out_enabled) {
    if (!out_enabled) return IM_HOST_INVALID;
    im_window *window = (im_window *)ctx;
    if (window && window->state && window->state->has_palette) {
        *out_enabled = window->state->last_transparency;
        return IM_HOST_OK;
    }
    reg_get_value_fn get_value = resolve_reg_get_value();
    if (!read_transparency_reg(get_value, out_enabled)) return IM_HOST_UNSUPPORTED;
    return IM_HOST_OK;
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

static void fill_accent_uniform_fallback(im_palette *pal, uint32_t base) {
    uint32_t opaque = 0xFF000000u | (base & 0x00FFFFFFu);
    pal->slot[IM_SLOT_ACCENT] = opaque;
    pal->slot[IM_SLOT_COLOR_CONTROL_ACCENT] = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_1] = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_2] = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_LIGHT_3] = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_DARK_1]  = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_DARK_2]  = opaque;
    pal->slot[IM_SLOT_ACCENT_COLOR_DARK_3]  = opaque;
}

static bool read_accent_slots(reg_get_value_fn get_value, im_palette *pal, bool *out_fallback) {
    if (out_fallback) *out_fallback = false;
    if (!get_value) return false;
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
    /* Fallback when 7-slot AccentPalette is unavailable: read DWM\AccentColor (ABGR DWORD)
       and derive the 6 shades via the shared Q24 im_accent_fill_palette while marking fallback
       so sync_window_palette retries for exact OS AccentPalette and preserves any prior complete snapshot. */
    DWORD dwm_abgr = 0u;
    DWORD dsize = sizeof(dwm_abgr);
    if (get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\DWM",
                  L"AccentColor", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &dwm_abgr, &dsize) == 0) {
        uint32_t base = 0xFF000000u |
                        ((uint32_t)(dwm_abgr & 0xFFu) << 16) |
                        ((uint32_t)(dwm_abgr & 0xFF00u)) |
                        ((uint32_t)((dwm_abgr >> 16) & 0xFFu));
        im_accent_fill_palette(pal, base);
        pal->slot[IM_SLOT_COLOR_CONTROL_ACCENT] = base;
        if (out_fallback) *out_fallback = true;
        return true;
    }
    return false;
}

bool im_win_read_system_settings(im_palette *out_palette, bool *out_transparency, bool *out_accent_fallback) {
    if (!out_palette) return false;
    if (out_accent_fallback) *out_accent_fallback = false;
    im_palette pal;
    memset(&pal, 0, sizeof(pal));

    /* Use only RegGetValueW (declared in abi/tiers.json Tier 1) for all theme/accent/contrast/transparency reads. */
    reg_get_value_fn get_value = resolve_reg_get_value();
    if (!get_value) return false;

    bool trans = true;
    if (!read_transparency_reg(get_value, &trans)) return false;

    wchar_t flags_buf[32] = {0};
    DWORD fsize = sizeof(flags_buf);
    if (get_value(HKEY_CURRENT_USER, L"Control Panel\\Accessibility\\HighContrast",
                  L"Flags", 0x00000002u /* RRF_RT_REG_SZ */, NULL, flags_buf, &fsize) != 0) {
        return false;
    }
    uint32_t hc_flags = 0u;
    const wchar_t *p = flags_buf;
    while (*p >= L'0' && *p <= L'9') { hc_flags = hc_flags * 10u + (uint32_t)(*p - L'0'); p++; }
    bool hc_on = ((hc_flags & 1u) != 0u);

    bool sys_ok = true;
    sys_ok = read_reg_color_slot(get_value, L"WindowText",       &pal.slot[IM_SLOT_COLOR_WINDOW_TEXT]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"Window",           &pal.slot[IM_SLOT_COLOR_WINDOW]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"ButtonFace",       &pal.slot[IM_SLOT_COLOR_BUTTON_FACE]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"ButtonText",       &pal.slot[IM_SLOT_COLOR_BUTTON_TEXT]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"Hilight",          &pal.slot[IM_SLOT_COLOR_HIGHLIGHT]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"HilightText",      &pal.slot[IM_SLOT_COLOR_HIGHLIGHT_TEXT]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"HotTrackingColor", &pal.slot[IM_SLOT_COLOR_HOTLIGHT]) && sys_ok;
    sys_ok = read_reg_color_slot(get_value, L"GrayText",         &pal.slot[IM_SLOT_COLOR_GRAY_TEXT]) && sys_ok;
    pal.slot[IM_SLOT_COLOR_DISABLED_TEXT] = pal.slot[IM_SLOT_COLOR_GRAY_TEXT];

    bool accent_fb = false;
    if (hc_on) {
        if (!sys_ok) return false;
        pal.theme = IM_CONTRAST;
        /* Per pinned FrameworkTheming.cpp:48,235-236, keep ControlAccent on the system accent when readable. */
        if (!read_accent_slots(get_value, &pal, &accent_fb)) {
            fill_accent_uniform_fallback(&pal, pal.slot[IM_SLOT_COLOR_HIGHLIGHT]);
            accent_fb = true;
        }
        *out_palette = pal;
        if (out_transparency) *out_transparency = trans;
        if (out_accent_fallback) *out_accent_fallback = accent_fb;
        return true;
    }

    DWORD apps_light = 0u, lsize = sizeof(apps_light);
    if (get_value(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                  L"AppsUseLightTheme", 0x00000010u /* RRF_RT_REG_DWORD */, NULL, &apps_light, &lsize) != 0) {
        return false;
    }
    pal.theme = apps_light ? IM_LIGHT : IM_DARK;
    if (!read_accent_slots(get_value, &pal, &accent_fb)) {
        return false;
    }
    *out_palette = pal;
    if (out_transparency) *out_transparency = trans;
    if (out_accent_fallback) *out_accent_fallback = accent_fb;
    return true;
}

static im_host_result win_system_palette(void *ctx, im_palette *out_palette) {
    if (!out_palette) return IM_HOST_INVALID;
    im_window *window = (im_window *)ctx;
    /* Single publication owner: an open window with a published snapshot always serves that
       snapshot so a paint query never consumes an OS change ahead of IM_THEME_CHANGED and a
       transient refresh failure never discards the last complete palette. */
    if (window && window->state && window->state->has_palette) {
        *out_palette = window->state->last_palette;
        return IM_HOST_OK;
    }
    im_palette fresh;
    bool trans = true, fb = false;
    if (!im_win_read_system_settings(&fresh, &trans, &fb)) {
        return IM_HOST_UNSUPPORTED;
    }
    *out_palette = fresh;
    return IM_HOST_OK;
}

/* Round a 16.16 fixed-point DIP coordinate to device pixels at dpi in one step (signed round-to-nearest). */
static int fixed_dip_to_dev_px(im_fixed v, int dpi) {
    if (dpi <= 0) dpi = 96;
    int64_t denom = (int64_t)96 * (int64_t)IM_ONE;
    int64_t num = (int64_t)v * (int64_t)dpi;
    return (int)((num >= 0 ? (num + denom / 2) : (num - denom / 2)) / denom);
}

static im_popup_bounds host_anchor_to_screen(im_window *window, im_rect anchor_dip) {
    HWND hwnd = window->state->native;
    int dpi = (int)GetDpiForWindow(hwnd);
    if (dpi <= 0) dpi = 96;
    POINT tl = {fixed_dip_to_dev_px(anchor_dip.left, dpi), fixed_dip_to_dev_px(anchor_dip.top, dpi)};
    POINT br = {fixed_dip_to_dev_px(anchor_dip.right, dpi), fixed_dip_to_dev_px(anchor_dip.bottom, dpi)};
    ClientToScreen(hwnd, &tl);
    ClientToScreen(hwnd, &br);
    return (im_popup_bounds){(int)tl.x, (int)tl.y, (int)br.x, (int)br.y};
}

typedef struct host_popup_bridge {
    im_window *owner;
    void *user;
    void (*paint)(im_host_popup_handle handle, void *user, im_surface *surface);
    bool (*event)(im_host_popup_handle handle, void *user, const im_input_event *event);
    void (*on_dismiss)(void *user, im_host_popup_handle handle);
} host_popup_bridge;

static void win_host_popup_paint_thunk(im_popup_handle handle, void *raw, im_canvas *canvas) {
    host_popup_bridge *br = (host_popup_bridge *)raw;
    if (!br || !br->paint || !canvas || !canvas->pixels) return;
    im_palette pal = {.theme = IM_DARK};
    if (br->owner && br->owner->state && br->owner->state->has_palette) {
        pal = br->owner->state->last_palette;
    }
    im_surface surface = {
        .pixels = canvas->pixels,
        .width = canvas->width,
        .height = canvas->height,
        .stride = canvas->width,
        .palette = pal,
        .scale = (im_fixed)(canvas->scale * (float)IM_ONE + 0.5f),
    };
    br->paint((im_host_popup_handle)handle, br->user, &surface);
}

static bool win_host_popup_event_thunk(im_popup_handle handle, void *raw, const im_event *ev) {
    host_popup_bridge *br = (host_popup_bridge *)raw;
    if (!br || !br->event || !ev) return false;
    im_input_event iev;
    if (!im_win_event_to_input(ev, &iev)) return false;
    return br->event((im_host_popup_handle)handle, br->user, &iev);
}

static void win_host_popup_dismiss_thunk(im_popup_handle handle, void *raw) {
    host_popup_bridge *br = (host_popup_bridge *)raw;
    if (!br) return;
    void *user = br->user;
    void (*cb)(void *, im_host_popup_handle) = br->on_dismiss;
    HeapFree(GetProcessHeap(), 0, br);
    if (cb) cb(user, (im_host_popup_handle)handle);
}

static im_host_result win_popup_open(void *ctx, const im_host_popup_desc *desc, im_host_popup_handle *out_handle) {
    if (out_handle) *out_handle = 0u;
    im_window *window = (im_window *)ctx;
    if (!window || !desc || !out_handle || desc->width_dip <= 0 || desc->height_dip <= 0) {
        return IM_HOST_INVALID;
    }
    if (!window->state || !window->state->native || window->state->closing) {
        return IM_HOST_FAILED;
    }
    host_popup_bridge *br = NULL;
    if (desc->paint || desc->event || desc->on_dismiss) {
        br = (host_popup_bridge *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(*br));
        if (!br) return IM_HOST_FAILED;
        br->owner = window;
        br->user = desc->user;
        br->paint = desc->paint;
        br->event = desc->event;
        br->on_dismiss = desc->on_dismiss;
    }
    im_popup_config cfg = {
        .anchor = host_anchor_to_screen(window, desc->anchor_dip),
        .width_dip = desc->width_dip,
        .height_dip = desc->height_dip,
        .placement = (im_popup_edge)desc->placement,
        .anchor_is_client_dip = false,
        .user = br,
        .paint = (br && br->paint) ? win_host_popup_paint_thunk : NULL,
        .event = (br && br->event) ? win_host_popup_event_thunk : NULL,
        .on_dismiss = br ? win_host_popup_dismiss_thunk : NULL,
    };
    im_popup_handle h = im_popup_open(window, &cfg);
    if (h == 0u) {
        if (br) HeapFree(GetProcessHeap(), 0, br);
        return IM_HOST_FAILED;
    }
    *out_handle = (im_host_popup_handle)h;
    return IM_HOST_OK;
}

static im_host_result win_popup_move(void *ctx, im_host_popup_handle handle, im_rect anchor_dip,
                                     int32_t width_dip, int32_t height_dip, im_popup_placement placement) {
    im_window *window = (im_window *)ctx;
    if (!window || handle == 0u || width_dip <= 0 || height_dip <= 0) return IM_HOST_INVALID;
    if (!window->state || !window->state->native) return IM_HOST_FAILED;
    if (!im_win_popup_owned_by((im_popup_handle)handle, window)) return IM_HOST_INVALID;
    im_popup_bounds b = host_anchor_to_screen(window, anchor_dip);
    return im_popup_move((im_popup_handle)handle, b, width_dip, height_dip, (im_popup_edge)placement, false)
        ? IM_HOST_OK : IM_HOST_FAILED;
}

static im_host_result win_popup_close(void *ctx, im_host_popup_handle handle) {
    im_window *window = (im_window *)ctx;
    if (!window || handle == 0u) return IM_HOST_INVALID;
    if (!im_win_popup_owned_by((im_popup_handle)handle, window)) return IM_HOST_INVALID;
    return im_popup_close((im_popup_handle)handle) ? IM_HOST_OK : IM_HOST_FAILED;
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
    host->popup_open = win_popup_open;
    host->popup_move = win_popup_move;
    host->popup_close = win_popup_close;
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
