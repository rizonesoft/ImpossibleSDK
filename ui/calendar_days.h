/* Impossible UI: what a calendar view counts with: days kept as runs, and the pages of its three zooms. Portable, no memory of
   its own. The arithmetic of one day is that of parts/calendar.
   Ported from pinned microsoft-ui-xaml (MIT), dxaml/xcp/dxaml/lib: CalendarViewGeneratorHost.cpp and its Month, Year and Decade
   hosts. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "calendar.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Days from the first to the last, both included. A list of them is in rising order and no two touch. */
typedef struct im_calendar_run {
    int32_t first, last;
} im_calendar_run;

/* What one item of a calendar view stands for. */
typedef enum im_calendar_zoom {
    IM_CALENDAR_ZOOM_MONTH = 0, /* items are days, a page is a month */
    IM_CALENDAR_ZOOM_YEAR,      /* items are months, a page is a year */
    IM_CALENDAR_ZOOM_DECADE     /* items are years, a page is ten of them */
} im_calendar_zoom;

/* The days that a view goes over, seen at one zoom. */
typedef struct im_calendar_items {
    im_calendar calendar;
    im_calendar_zoom zoom;
    int32_t least, most;        /* inside of the calendar's own range */
} im_calendar_items;

/* A page: its first and its last item, which can lie outside of the limits. */
typedef struct im_calendar_page {
    int32_t first, last;
} im_calendar_page;

/* Whether a list is in order, with nothing turned round and nothing that overlaps. Runs that touch are allowed. */
bool im_calendar_runs_valid(const im_calendar_run *runs, size_t count);

/* The first run that holds one of the days from first to last, or NULL. */
const im_calendar_run *im_calendar_runs_find(const im_calendar_run *runs, size_t count, int32_t first, int32_t last);

/* How many days there are. */
int64_t im_calendar_runs_days(const im_calendar_run *runs, size_t count);

/* Put days in. False, and nothing has changed, when the list would become longer than `cap`. */
bool im_calendar_runs_add(im_calendar_run *runs, size_t *count, size_t cap, im_calendar_run days);

/* Take days out, which can make two runs of one: false, and nothing has changed, when there is no room for them. */
bool im_calendar_runs_remove(im_calendar_run *runs, size_t *count, size_t cap, im_calendar_run days);

/* The days of `a` that `b` does not have, written to `out`. Returns their number of runs, never more than the two counts
   together; what does not fit in `cap` is not written. */
size_t im_calendar_runs_minus(const im_calendar_run *a, size_t a_count, const im_calendar_run *b, size_t b_count,
                              im_calendar_run *out, size_t cap);

/* How many items there are. */
int32_t im_calendar_items_count(const im_calendar_items *items);

/* How many of them the longest page has. */
int32_t im_calendar_items_longest(const im_calendar_items *items);

/* The item that holds a day, from 0. A day outside of the limits counts as the nearest. */
int32_t im_calendar_items_find(const im_calendar_items *items, int32_t day);

/* The day that an item stands for: so many days, months or years after the first of the limits. */
int32_t im_calendar_items_day(const im_calendar_items *items, int32_t item);

/* The page that an item is on. */
im_calendar_page im_calendar_items_page(const im_calendar_items *items, int32_t item);

/* The page after or before another one. False where the calendar ends. */
bool im_calendar_items_next_page(const im_calendar_items *items, im_calendar_page page, bool forward, im_calendar_page *next);

/* The page of which most is seen where the items from first to last are: of the first two, the one with the greater part. */
im_calendar_page im_calendar_items_seen(const im_calendar_items *items, int32_t first, int32_t last);

/* The day one page later or earlier, with the same number where that page has it. False where the calendar ends. */
bool im_calendar_items_turn(const im_calendar_items *items, int32_t day, bool forward, int32_t *result);

#ifdef __cplusplus
}
#endif
