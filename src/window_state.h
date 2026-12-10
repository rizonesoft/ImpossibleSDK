/* Impossible SDK: private Windows state for im_window (never installed or included from include/). */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <windows.h>
#include "../ui/theme.h"

typedef struct im_window_state {
    HWND native;
    HCURSOR cursor;
    bool mouse_captured;
    bool releasing_capture;
    uint16_t pending_high_surrogate;
    bool has_palette;
    bool palette_retry_pending;
    bool last_accent_fallback;
    bool last_transparency;
    im_palette last_palette;
} im_window_state;

/* Shared private Windows resolver from portable im_cursor kind (ui/host.h) to HCURSOR. */
HCURSOR im_win_cursor_for_kind(int kind);

/* Read a complete Windows theme/accent/high-contrast palette snapshot and transparency preference;
   false on read failure. Sets *out_accent_fallback when 7-slot AccentPalette was unavailable. */
bool im_win_read_system_settings(im_palette *out_palette, bool *out_transparency, bool *out_accent_fallback);

/* Compare two im_palette snapshots for exact theme and slot equality. */
static inline bool im_palette_equal(const im_palette *a, const im_palette *b) {
    if (!a || !b) return false;
    if (a->theme != b->theme) return false;
    for (int i = 0; i < IM_SLOT_COUNT; i++) {
        if (a->slot[i] != b->slot[i]) return false;
    }
    return true;
}
