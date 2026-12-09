/* Impossible SDK: private Windows state for im_window (never installed or included from include/). */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <windows.h>

typedef struct im_window_state {
    HWND native;
    HCURSOR cursor;
    bool mouse_captured;
    bool releasing_capture;
    uint16_t pending_high_surrogate;
} im_window_state;

/* Shared private Windows resolver from portable im_cursor kind (ui/host.h) to HCURSOR. */
HCURSOR im_win_cursor_for_kind(int kind);
