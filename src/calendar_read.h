/* Impossible SDK: how src/calendar.c asks Windows, so that a test can answer in its place. */
#pragma once
#include <stdbool.h>
#include <windows.h>
#include "calendar_text.h"

typedef struct im_win_calendar_ops {
    int (*locale)(void *user, LPCWSTR locale, LCTYPE what, LPWSTR out, int cap);                      /* GetLocaleInfoEx */
    int (*calendar)(void *user, LPCWSTR locale, CALID calendar, CALTYPE what, LPWSTR out, int cap); /* GetCalendarInfoEx, for a text */
    void *user;
} im_win_calendar_ops;

/* im_calendar_names_read with other answers than those of Windows, or its own with NULL. */
bool im_win_calendar_names_read(const im_win_calendar_ops *ops, im_calendar_names *names, const char *locale, int calendar);
