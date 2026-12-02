/* Impossible SDK: private Windows state for im_window (never installed or included from include/). */
#pragma once
#include <windows.h>

typedef struct im_window_state {
    HWND native;
    HCURSOR cursor;
} im_window_state;
