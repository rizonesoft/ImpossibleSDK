#include <impossible/window.h>
#include "window_state.h"
#include "../ui/popup.h"
#include <windows.h>
#include <windowsx.h>

#define IM_POPUP_CLASS L"ImpossibleSDK.Popup"
#define IM_MAX_POPUPS 64

typedef struct im_popup_slot {
    bool in_use;
    bool close_pending;
    bool mouse_captured;
    bool releasing_capture;
    uint32_t generation;
    int dispatch_depth;
    im_window *owner;
    HWND native;
    im_popup_bounds bounds;
    void *user;
    void (*paint)(im_popup_handle handle, void *user, im_canvas *canvas);
    bool (*event)(im_popup_handle handle, void *user, const im_event *event);
    void (*on_dismiss)(im_popup_handle handle, void *user);
    uint32_t *buffer;
    size_t capacity;
    int last_dpi;
} im_popup_slot;

static im_popup_slot g_popups[IM_MAX_POPUPS];

static im_popup_handle make_handle(int idx, uint32_t gen) {
    return (((uint64_t)gen) << 16) | (uint64_t)(idx + 1);
}

static im_popup_slot *resolve_handle(im_popup_handle handle, int *out_idx) {
    if (handle == 0u) return NULL;
    int idx = (int)(handle & 0xFFFFu) - 1;
    uint32_t gen = (uint32_t)(handle >> 16);
    if (idx < 0 || idx >= IM_MAX_POPUPS || gen == 0u) return NULL;
    im_popup_slot *slot = &g_popups[idx];
    if (!slot->in_use || slot->generation != gen) return NULL;
    if (out_idx) *out_idx = idx;
    return slot;
}

static uint32_t popup_mods(void) {
    uint32_t mods = 0u;
    if ((GetKeyState(VK_SHIFT) & 0x8000) != 0) mods |= IM_MOD_SHIFT;
    if ((GetKeyState(VK_CONTROL) & 0x8000) != 0) mods |= IM_MOD_CTRL;
    if ((GetKeyState(VK_MENU) & 0x8000) != 0) mods |= IM_MOD_ALT;
    return mods;
}

static void finish_popup_teardown(im_popup_slot *slot) {
    if (!slot) return;
    HWND native = slot->native;
    if (native) {
        slot->native = NULL;
        SetWindowLongPtrW(native, GWLP_USERDATA, 0);
        DestroyWindow(native);
    }
    if (slot->buffer) {
        VirtualFree(slot->buffer, 0, MEM_RELEASE);
        slot->buffer = NULL;
    }
    slot->capacity = 0;
    slot->last_dpi = 0;
    slot->mouse_captured = false;
    slot->releasing_capture = false;
    slot->owner = NULL;
    slot->user = NULL;
    slot->paint = NULL;
    slot->event = NULL;
    slot->on_dismiss = NULL;
    slot->close_pending = false;
    slot->in_use = false;
}

static bool close_popup_slot(im_popup_slot *slot, int idx) {
    if (!slot || !slot->in_use) return false;
    im_popup_handle handle = make_handle(idx, slot->generation);
    void (*dismiss_cb)(im_popup_handle, void *) = slot->on_dismiss;
    void *user = slot->user;

    /* Invalidate handle before firing on_dismiss so stale move/close cannot match. */
    slot->generation++;
    if (slot->generation == 0u) slot->generation = 1u;
    slot->in_use = false;
    slot->on_dismiss = NULL;

    if (slot->dispatch_depth > 0) {
        slot->close_pending = true;
    } else {
        finish_popup_teardown(slot);
    }

    if (dismiss_cb) {
        dismiss_cb(handle, user);
    }
    return true;
}

static void popup_paint(im_popup_slot *slot, int idx, HWND handle) {
    PAINTSTRUCT ps;
    RECT area;
    HDC screen = BeginPaint(handle, &ps);
    if (!screen) return;
    GetClientRect(handle, &area);
    int w = area.right - area.left;
    int h = area.bottom - area.top;
    int dpi = (int)GetDpiForWindow(handle);
    if (dpi <= 0) dpi = 96;
    float scale = (float)dpi / 96.0f;
    if (w > 0 && h > 0 && slot->paint) {
        size_t need = (size_t)w * (size_t)h * sizeof(uint32_t);
        if (need > slot->capacity) {
            if (slot->buffer) VirtualFree(slot->buffer, 0, MEM_RELEASE);
            slot->buffer = (uint32_t *)VirtualAlloc(NULL, need, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            slot->capacity = slot->buffer ? need : 0;
        }
        if (slot->buffer) {
            im_dirty_rect full = {0, 0, w, h};
            im_canvas canvas = {
                .pixels = slot->buffer,
                .width = w,
                .height = h,
                .scale = scale,
                .dirty = full,
                .dirty_rects = &full,
                .dirty_count = 1,
                .full_redraw = true,
            };
            slot->paint(make_handle(idx, slot->generation), slot->user, &canvas);
            if (!slot->close_pending && slot->buffer) {
                BITMAPINFO bmi = {.bmiHeader = {.biSize = sizeof(BITMAPINFOHEADER), .biWidth = w,
                                                .biHeight = -h, .biPlanes = 1, .biBitCount = 32,
                                                .biCompression = BI_RGB}};
                SetDIBitsToDevice(screen, 0, 0, (DWORD)w, (DWORD)h, 0, 0, 0, (UINT)h,
                                  slot->buffer, &bmi, DIB_RGB_COLORS);
                slot->last_dpi = dpi;
            }
        }
    }
    EndPaint(handle, &ps);
}

static LRESULT CALLBACK popup_proc(HWND handle, UINT message, WPARAM wide, LPARAM longer) {
    if (message == WM_NCCREATE) {
        im_popup_slot *created = (im_popup_slot *)((CREATESTRUCTW *)longer)->lpCreateParams;
        SetWindowLongPtrW(handle, GWLP_USERDATA, (LONG_PTR)created);
        return TRUE;
    }
    if (message == WM_MOUSEACTIVATE) {
        /* Never steal activation or keyboard focus from the owner window on click. */
        return MA_NOACTIVATE;
    }
    im_popup_slot *slot = (im_popup_slot *)GetWindowLongPtrW(handle, GWLP_USERDATA);
    if (!slot) return DefWindowProcW(handle, message, wide, longer);
    int idx = (int)(slot - g_popups);
    if (idx < 0 || idx >= IM_MAX_POPUPS) return DefWindowProcW(handle, message, wide, longer);

    slot->dispatch_depth++;
    LRESULT res = 0;
    bool use_default = false;
    im_event ev = {.x = GET_X_LPARAM(longer), .y = GET_Y_LPARAM(longer)};

    switch (message) {
    case WM_PAINT:
        popup_paint(slot, idx, handle);
        break;
    case WM_ERASEBKGND:
        res = 1;
        break;
    case WM_MOUSEMOVE:
        if (slot->in_use && slot->event) {
            ev.kind = IM_POINTER_MOVE;
            ev.mods = popup_mods();
            if (slot->event(make_handle(idx, slot->generation), slot->user, &ev) && !slot->close_pending) {
                InvalidateRect(handle, NULL, FALSE);
            }
        }
        break;
    case WM_LBUTTONDOWN:
        if (slot->in_use) {
            slot->mouse_captured = true;
            SetCapture(handle);
            if (slot->event) {
                ev.kind = IM_POINTER_DOWN;
                ev.mods = popup_mods();
                if (slot->event(make_handle(idx, slot->generation), slot->user, &ev) && !slot->close_pending) {
                    InvalidateRect(handle, NULL, FALSE);
                }
            }
        }
        break;
    case WM_LBUTTONUP:
        if (slot->in_use && slot->event) {
            ev.kind = IM_POINTER_UP;
            ev.mods = popup_mods();
            if (slot->event(make_handle(idx, slot->generation), slot->user, &ev) && !slot->close_pending) {
                InvalidateRect(handle, NULL, FALSE);
            }
        }
        if (slot->mouse_captured) {
            slot->releasing_capture = true;
            slot->mouse_captured = false;
            ReleaseCapture();
            slot->releasing_capture = false;
        }
        break;
    case WM_CAPTURECHANGED:
        if (slot->mouse_captured && !slot->releasing_capture) {
            slot->mouse_captured = false;
            if (slot->in_use && slot->event) {
                im_event cev = { .kind = IM_POINTER_CANCEL, .mods = popup_mods() };
                if (slot->event(make_handle(idx, slot->generation), slot->user, &cev) && !slot->close_pending) {
                    InvalidateRect(handle, NULL, FALSE);
                }
            }
        }
        break;
    case WM_CLOSE:
        if (slot->in_use) {
            close_popup_slot(slot, idx);
        }
        break;
    case WM_DESTROY:
        if (slot->in_use) {
            close_popup_slot(slot, idx);
        }
        break;
    case WM_MOUSEWHEEL:
    case WM_MOUSEHWHEEL:
        if (slot->in_use && slot->event) {
            POINT pt = {GET_X_LPARAM(longer), GET_Y_LPARAM(longer)};
            ScreenToClient(handle, &pt);
            int delta = (int)GET_WHEEL_DELTA_WPARAM(wide);
            im_event wev = {
                .kind = IM_POINTER_WHEEL,
                .x = pt.x,
                .y = pt.y,
                .dx = (message == WM_MOUSEHWHEEL) ? delta : 0,
                .dy = (message == WM_MOUSEWHEEL) ? delta : 0,
                .mods = popup_mods(),
            };
            if (slot->event(make_handle(idx, slot->generation), slot->user, &wev) && !slot->close_pending) {
                InvalidateRect(handle, NULL, FALSE);
            }
        }
        break;
    case WM_NCDESTROY:
        slot->native = NULL;
        SetWindowLongPtrW(handle, GWLP_USERDATA, 0);
        use_default = true;
        break;
    default:
        use_default = true;
        break;
    }

    if (use_default) {
        res = DefWindowProcW(handle, message, wide, longer);
    }

    if (slot->dispatch_depth > 0) slot->dispatch_depth--;
    if (slot->dispatch_depth == 0 && slot->close_pending) {
        finish_popup_teardown(slot);
    }
    return res;
}

static int32_t scale_signed_dip(int32_t dip, int32_t dpi) {
    if (dpi <= 0) dpi = 96;
    int64_t num = (int64_t)dip * (int64_t)dpi;
    return (int32_t)((num >= 0 ? (num + 48) : (num - 48)) / 96);
}

static im_popup_rect resolve_anchor_screen(im_window *owner, im_popup_bounds anchor, bool is_client_dip) {
    if (!is_client_dip || !owner || !owner->state || !owner->state->native) {
        return (im_popup_rect){anchor.left, anchor.top, anchor.right, anchor.bottom};
    }
    HWND owner_hwnd = owner->state->native;
    int dpi = (int)GetDpiForWindow(owner_hwnd);
    if (dpi <= 0) dpi = 96;
    POINT tl = {scale_signed_dip(anchor.left, dpi), scale_signed_dip(anchor.top, dpi)};
    POINT br = {scale_signed_dip(anchor.right, dpi), scale_signed_dip(anchor.bottom, dpi)};
    ClientToScreen(owner_hwnd, &tl);
    ClientToScreen(owner_hwnd, &br);
    return (im_popup_rect){(int32_t)tl.x, (int32_t)tl.y, (int32_t)br.x, (int32_t)br.y};
}

static bool place_popup_native(HWND popup_hwnd, HWND owner_hwnd, im_popup_rect screen_anchor,
                               int width_dip, int height_dip, im_popup_edge placement,
                               bool initial_hidden, im_popup_bounds *out_bounds, bool *out_needs_repaint) {
    RECT rc_anchor = {screen_anchor.left, screen_anchor.top, screen_anchor.right, screen_anchor.bottom};
    if (rc_anchor.right <= rc_anchor.left) rc_anchor.right = rc_anchor.left + 1;
    if (rc_anchor.bottom <= rc_anchor.top) rc_anchor.bottom = rc_anchor.top + 1;

    /* Probe the anchor rect plus all four corners to gather every distinct HMONITOR the anchor touches,
       then run im_popup_select_monitor over their rcWork areas so native selection matches portable
       work-area overlap even across taskbar insets at display seams. */
    RECT probes[5] = {
        rc_anchor,
        { rc_anchor.left, rc_anchor.top, rc_anchor.left + 1, rc_anchor.top + 1 },
        { rc_anchor.right - 1, rc_anchor.top, rc_anchor.right, rc_anchor.top + 1 },
        { rc_anchor.left, rc_anchor.bottom - 1, rc_anchor.left + 1, rc_anchor.bottom },
        { rc_anchor.right - 1, rc_anchor.bottom - 1, rc_anchor.right, rc_anchor.bottom },
    };
    HMONITOR hmons[5];
    im_popup_monitor pmons[5];
    int32_t mcount = 0;
    for (int i = 0; i < 5; i++) {
        HMONITOR cand = MonitorFromRect(&probes[i], MONITOR_DEFAULTTONEAREST);
        if (!cand) continue;
        bool dup = false;
        for (int32_t j = 0; j < mcount; j++) {
            if (hmons[j] == cand) { dup = true; break; }
        }
        if (dup) continue;
        MONITORINFO cmi = {.cbSize = sizeof(cmi)};
        if (GetMonitorInfoW(cand, &cmi)) {
            hmons[mcount] = cand;
            pmons[mcount].work_area = (im_popup_rect){cmi.rcWork.left, cmi.rcWork.top, cmi.rcWork.right, cmi.rcWork.bottom};
            pmons[mcount].dpi = 96;
            mcount++;
        }
    }
    if (mcount == 0 && owner_hwnd) {
        HMONITOR om = MonitorFromWindow(owner_hwnd, MONITOR_DEFAULTTONEAREST);
        MONITORINFO omi = {.cbSize = sizeof(omi)};
        if (om && GetMonitorInfoW(om, &omi)) {
            hmons[0] = om;
            pmons[0].work_area = (im_popup_rect){omi.rcWork.left, omi.rcWork.top, omi.rcWork.right, omi.rcWork.bottom};
            pmons[0].dpi = 96;
            mcount = 1;
        }
    }
    if (mcount == 0) return false;

    int32_t chosen = im_popup_select_monitor(screen_anchor, pmons, mcount);
    if (chosen < 0 || chosen >= mcount) chosen = 0;
    HMONITOR mon = hmons[chosen];
    im_popup_rect work = pmons[chosen].work_area;

    RECT prev_rect = {0};
    bool have_prev = (!initial_hidden && GetWindowRect(popup_hwnd, &prev_rect));
    HMONITOR cur_mon = initial_hidden ? NULL : MonitorFromWindow(popup_hwnd, MONITOR_DEFAULTTONEAREST);
    int prev_dpi = initial_hidden ? 0 : (int)GetDpiForWindow(popup_hwnd);
    bool moved_for_dpi = false;

    /* Move onto the destination monitor only when hidden or changing monitors so PerMonitorV2 reports destination DPI. */
    if (initial_hidden || cur_mon != mon) {
        if (!SetWindowPos(popup_hwnd, NULL, work.left, work.top, 0, 0,
                          SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSIZE)) {
            return false;
        }
        moved_for_dpi = true;
    }
    int dpi = (int)GetDpiForWindow(popup_hwnd);
    if (dpi <= 0 && owner_hwnd) dpi = (int)GetDpiForWindow(owner_hwnd);
    if (dpi <= 0) dpi = 96;

    pmons[chosen].dpi = dpi;
    im_popup_rect placed = {0, 0, 0, 0};
    if (!im_popup_place(screen_anchor, width_dip, height_dip, (im_popup_placement)placement,
                        &pmons[chosen], 1, &placed, NULL)) {
        if (moved_for_dpi && have_prev) {
            SetWindowPos(popup_hwnd, NULL, prev_rect.left, prev_rect.top, 0, 0,
                         SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOSIZE);
        }
        return false;
    }
    int w = placed.right - placed.left;
    int h = placed.bottom - placed.top;
    if (!SetWindowPos(popup_hwnd, HWND_TOP, placed.left, placed.top, w, h, SWP_NOACTIVATE)) {
        if (moved_for_dpi && have_prev) {
            SetWindowPos(popup_hwnd, NULL, prev_rect.left, prev_rect.top,
                         prev_rect.right - prev_rect.left, prev_rect.bottom - prev_rect.top,
                         SWP_NOACTIVATE | SWP_NOZORDER);
        }
        return false;
    }
    if (out_needs_repaint) {
        int prev_w = have_prev ? (prev_rect.right - prev_rect.left) : -1;
        int prev_h = have_prev ? (prev_rect.bottom - prev_rect.top) : -1;
        *out_needs_repaint = (initial_hidden || w != prev_w || h != prev_h || dpi != prev_dpi);
    }
    if (out_bounds) {
        out_bounds->left = placed.left;
        out_bounds->top = placed.top;
        out_bounds->right = placed.right;
        out_bounds->bottom = placed.bottom;
    }
    return true;
}

im_popup_handle im_popup_open(im_window *owner, const im_popup_config *config) {
    if (!owner || !owner->state || !owner->state->native || owner->state->closing) {
        if (owner) owner->last_error = IM_WINDOW_ERR_OWNER_NOT_OPEN;
        return 0u;
    }
    if (!config || config->width_dip <= 0 || config->height_dip <= 0) {
        owner->last_error = IM_WINDOW_ERR_INVALID_SIZE;
        return 0u;
    }

    int slot_idx = -1;
    for (int i = 0; i < IM_MAX_POPUPS; i++) {
        if (!g_popups[i].in_use && g_popups[i].dispatch_depth == 0 && !g_popups[i].native) {
            slot_idx = i;
            break;
        }
    }
    if (slot_idx < 0) {
        owner->last_error = IM_WINDOW_ERR_OUT_OF_MEMORY;
        return 0u;
    }

    HINSTANCE self = GetModuleHandleW(NULL);
    WNDCLASSEXW wc = {.cbSize = sizeof(wc), .lpfnWndProc = popup_proc, .hInstance = self,
                      .hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW), .lpszClassName = IM_POPUP_CLASS};
    if (!RegisterClassExW(&wc) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) {
        owner->last_error = IM_WINDOW_ERR_CLASS_REGISTER;
        return 0u;
    }

    im_popup_slot *slot = &g_popups[slot_idx];
    slot->generation++;
    if (slot->generation == 0u) slot->generation = 1u;
    slot->in_use = true;
    slot->close_pending = false;
    slot->owner = owner;
    slot->user = config->user;
    slot->paint = config->paint;
    slot->event = config->event;
    slot->on_dismiss = config->on_dismiss;

    HWND owner_hwnd = owner->state->native;
    HWND popup_hwnd = CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, IM_POPUP_CLASS, L"",
                                      WS_POPUP, 0, 0, 1, 1, owner_hwnd, NULL, self, slot);
    if (!popup_hwnd) {
        finish_popup_teardown(slot);
        owner->last_error = IM_WINDOW_ERR_CREATE_FAILED;
        return 0u;
    }
    slot->native = popup_hwnd;

    im_popup_rect screen_anchor = resolve_anchor_screen(owner, config->anchor, config->anchor_is_client_dip);
    bool needs_repaint = true;
    if (!place_popup_native(popup_hwnd, owner_hwnd, screen_anchor, config->width_dip, config->height_dip,
                            config->placement, true, &slot->bounds, &needs_repaint)) {
        finish_popup_teardown(slot);
        owner->last_error = IM_WINDOW_ERR_CREATE_FAILED;
        return 0u;
    }

    ShowWindow(popup_hwnd, SW_SHOWNOACTIVATE);
    InvalidateRect(popup_hwnd, NULL, FALSE);
    owner->last_error = IM_WINDOW_OK;
    return make_handle(slot_idx, slot->generation);
}

bool im_popup_move(im_popup_handle handle, im_popup_bounds anchor, int width_dip, int height_dip,
                   im_popup_edge placement, bool anchor_is_client_dip) {
    if (width_dip <= 0 || height_dip <= 0) return false;
    im_popup_slot *slot = resolve_handle(handle, NULL);
    if (!slot || !slot->native || !slot->owner || !slot->owner->state || !slot->owner->state->native) {
        return false;
    }
    im_popup_rect screen_anchor = resolve_anchor_screen(slot->owner, anchor, anchor_is_client_dip);
    bool needs_repaint = false;
    if (!place_popup_native(slot->native, slot->owner->state->native, screen_anchor,
                            width_dip, height_dip, placement, false, &slot->bounds, &needs_repaint)) {
        return false;
    }
    if (needs_repaint) {
        InvalidateRect(slot->native, NULL, FALSE);
    }
    return true;
}

bool im_popup_close(im_popup_handle handle) {
    int idx = -1;
    im_popup_slot *slot = resolve_handle(handle, &idx);
    if (!slot) return false;
    return close_popup_slot(slot, idx);
}

bool im_popup_is_open(im_popup_handle handle) {
    return resolve_handle(handle, NULL) != NULL;
}

bool im_popup_get_bounds(im_popup_handle handle, im_popup_bounds *out_bounds) {
    if (!out_bounds) return false;
    im_popup_slot *slot = resolve_handle(handle, NULL);
    if (!slot) return false;
    *out_bounds = slot->bounds;
    return true;
}

int im_popup_open_count(const im_window *owner) {
    if (!owner) return 0;
    int count = 0;
    for (int i = 0; i < IM_MAX_POPUPS; i++) {
        if (g_popups[i].in_use && g_popups[i].owner == owner) count++;
    }
    return count;
}

void im_win_popup_dismiss_for_owner(im_window *owner) {
    if (!owner) return;
    for (int i = 0; i < IM_MAX_POPUPS; i++) {
        if (g_popups[i].in_use && g_popups[i].owner == owner) {
            close_popup_slot(&g_popups[i], i);
        }
    }
}

bool im_win_popup_is_owned_hwnd(const im_window *owner, HWND hwnd) {
    if (!owner || !hwnd) return false;
    for (int i = 0; i < IM_MAX_POPUPS; i++) {
        if (g_popups[i].in_use && g_popups[i].owner == owner && g_popups[i].native == hwnd) {
            return true;
        }
    }
    return false;
}

bool im_win_popup_owned_by(im_popup_handle handle, const im_window *owner) {
    if (!owner) return false;
    im_popup_slot *slot = resolve_handle(handle, NULL);
    return slot != NULL && slot->owner == owner;
}
