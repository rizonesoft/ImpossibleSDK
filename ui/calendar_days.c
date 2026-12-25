/* Impossible UI: runs of days and the pages of a calendar view. Portable, see calendar_days.h. */
#include "calendar_days.h"

bool im_calendar_runs_valid(const im_calendar_run *runs, size_t count) {
    if (count && !runs) return false;
    for (size_t i = 0; i < count; i++)
        if (runs[i].first > runs[i].last || (i && runs[i].first <= runs[i - 1].last)) return false;
    return true;
}

/* The first run that ends at or after a day. */
static size_t from_day(const im_calendar_run *runs, size_t count, int64_t day) {
    size_t low = 0;
    while (low < count) {
        size_t middle = low + (count - low) / 2;
        if (runs[middle].last < day) low = middle + 1;
        else count = middle;
    }
    return low;
}

const im_calendar_run *im_calendar_runs_find(const im_calendar_run *runs, size_t count, int32_t first, int32_t last) {
    size_t at = from_day(runs, count, first);
    return at < count && runs[at].first <= last ? &runs[at] : NULL;
}

int64_t im_calendar_runs_days(const im_calendar_run *runs, size_t count) {
    int64_t days = 0;
    for (size_t i = 0; i < count; i++) days += (int64_t)runs[i].last - runs[i].first + 1;
    return days;
}

/* Put `with` runs in the place of those from `at` to `end`. */
static bool replace(im_calendar_run *runs, size_t *count, size_t cap, size_t at, size_t end, const im_calendar_run *with, size_t more) {
    const size_t after = *count - end, total = at + more + after;
    if (total > cap) return false;
    if (more > end - at) for (size_t i = after; i-- > 0;) runs[at + more + i] = runs[end + i];
    else for (size_t i = 0; i < after; i++) runs[at + more + i] = runs[end + i];
    for (size_t i = 0; i < more; i++) runs[at + i] = with[i];
    *count = total;
    return true;
}

bool im_calendar_runs_add(im_calendar_run *runs, size_t *count, size_t cap, im_calendar_run days) {
    if (days.first > days.last) return false;
    size_t at = from_day(runs, *count, (int64_t)days.first - 1), end = at;
    while (end < *count && runs[end].first <= (int64_t)days.last + 1) {
        if (runs[end].first < days.first) days.first = runs[end].first;
        if (runs[end].last > days.last) days.last = runs[end].last;
        end++;
    }
    return replace(runs, count, cap, at, end, &days, 1);
}

bool im_calendar_runs_remove(im_calendar_run *runs, size_t *count, size_t cap, im_calendar_run days) {
    if (days.first > days.last) return false;
    size_t at = from_day(runs, *count, days.first), end = at, more = 0;
    im_calendar_run rest[2];
    while (end < *count && runs[end].first <= days.last) end++;
    if (at == end) return true;
    if (runs[at].first < days.first) rest[more++] = (im_calendar_run){runs[at].first, days.first - 1};
    if (runs[end - 1].last > days.last) rest[more++] = (im_calendar_run){days.last + 1, runs[end - 1].last};
    return replace(runs, count, cap, at, end, rest, more);
}

size_t im_calendar_runs_minus(const im_calendar_run *a, size_t a_count, const im_calendar_run *b, size_t b_count, im_calendar_run *out, size_t cap) {
    size_t n = 0, j = 0;
    for (size_t i = 0; i < a_count; i++) {
        int64_t from = a[i].first;
        while (j < b_count && b[j].last < from) j++;
        for (size_t k = j; from <= a[i].last; k++) {
            const bool cut = k < b_count && b[k].first <= a[i].last;
            const int64_t to = cut ? (int64_t)b[k].first - 1 : a[i].last;
            if (from <= to) {
                if (n < cap) out[n] = (im_calendar_run){(int32_t)from, (int32_t)to};
                n++;
            }
            if (!cut) break;
            from = (int64_t)b[k].last + 1;
        }
    }
    return n;
}

static im_calendar_unit unit_of(const im_calendar_items *items) {
    return items->zoom == IM_CALENDAR_ZOOM_MONTH ? IM_CALENDAR_DAY : items->zoom == IM_CALENDAR_ZOOM_YEAR ? IM_CALENDAR_MONTH : IM_CALENDAR_YEAR;
}

/* The number of the day, the month or the year that a day lies in, which goes on over the whole calendar. */
static int32_t number_of(const im_calendar_items *items, int32_t day) {
    return items->zoom == IM_CALENDAR_ZOOM_MONTH ? day : im_calendar_index_of(items->calendar, unit_of(items), day);
}

static int32_t held(const im_calendar_items *items, int32_t day) {
    return day < items->least ? items->least : day > items->most ? items->most : day;
}

int32_t im_calendar_items_find(const im_calendar_items *items, int32_t day) {
    return number_of(items, held(items, day)) - number_of(items, items->least);
}

int32_t im_calendar_items_count(const im_calendar_items *items) {
    return im_calendar_items_find(items, items->most) + 1;
}

int32_t im_calendar_items_longest(const im_calendar_items *items) {
    if (items->zoom == IM_CALENDAR_ZOOM_DECADE) return 10;
    if (items->zoom == IM_CALENDAR_ZOOM_MONTH) return items->calendar == IM_CALENDAR_HEBREW || items->calendar == IM_CALENDAR_HIJRI ||
        items->calendar == IM_CALENDAR_UM_AL_QURA || items->calendar == IM_CALENDAR_CHINESE_LUNAR ? 30 : 31;
    return items->calendar == IM_CALENDAR_HEBREW || items->calendar == IM_CALENDAR_CHINESE_LUNAR ? 13 : 12;
}

int32_t im_calendar_items_day(const im_calendar_items *items, int32_t item) {
    int32_t day = items->least;
    if (item <= 0) return day;
    if (!im_calendar_add(items->calendar, unit_of(items), items->least, item, &day)) return items->most;
    return held(items, day);
}

/* Ten years are those with the same number before the last digit, inside of one era (CalendarViewGeneratorDecadeViewHost.cpp). */
static im_calendar_page ten_years(im_calendar calendar, int32_t year) {
    im_calendar_page page = {year, year};
    im_calendar_span here, next;
    if (!im_calendar_span_of(calendar, IM_CALENDAR_YEAR, year, &here)) return page;
    while (page.first > 0 && im_calendar_span_of(calendar, IM_CALENDAR_YEAR, page.first - 1, &next) &&
           next.from.era == here.from.era && next.from.year / 10 == here.from.year / 10) page.first--;
    while (im_calendar_span_of(calendar, IM_CALENDAR_YEAR, page.last + 1, &next) &&
           next.from.era == here.from.era && next.from.year / 10 == here.from.year / 10) page.last++;
    return page;
}

/* The page with a number of the whole calendar in it, in such numbers. */
static im_calendar_page page_of(const im_calendar_items *items, int32_t number) {
    im_calendar_page page = {number, number};
    im_calendar_span span;
    if (items->zoom == IM_CALENDAR_ZOOM_DECADE) return ten_years(items->calendar, number);
    if (items->zoom == IM_CALENDAR_ZOOM_YEAR) {
        if (!im_calendar_span_of(items->calendar, IM_CALENDAR_MONTH, number, &span)) return page;
        number = span.first;
    }
    const im_calendar_unit whole = items->zoom == IM_CALENDAR_ZOOM_MONTH ? IM_CALENDAR_MONTH : IM_CALENDAR_YEAR;
    if (!im_calendar_span_of(items->calendar, whole, im_calendar_index_of(items->calendar, whole, number), &span)) return page;
    return (im_calendar_page){number_of(items, span.first), number_of(items, span.last)};
}

static im_calendar_page counted_from(const im_calendar_items *items, im_calendar_page page) {
    const int32_t first = number_of(items, items->least);
    return (im_calendar_page){page.first - first, page.last - first};
}

im_calendar_page im_calendar_items_page(const im_calendar_items *items, int32_t item) {
    return counted_from(items, page_of(items, number_of(items, items->least) + item));
}

bool im_calendar_items_next_page(const im_calendar_items *items, im_calendar_page page, bool forward, im_calendar_page *next) {
    const int32_t number = number_of(items, items->least) + (forward ? page.last + 1 : page.first - 1);
    int32_t first, last;
    im_calendar_span span;
    if (items->zoom == IM_CALENDAR_ZOOM_MONTH ? !im_calendar_range(items->calendar, &first, &last) || number < first || number > last
                                              : !im_calendar_span_of(items->calendar, unit_of(items), number, &span)) return false;
    *next = counted_from(items, page_of(items, number));
    return true;
}

im_calendar_page im_calendar_items_seen(const im_calendar_items *items, int32_t first, int32_t last) {
    const im_calendar_page one = im_calendar_items_page(items, first);
    im_calendar_page two;
    if (one.last >= last || !im_calendar_items_next_page(items, one, true, &two)) return one;
    const int64_t of_one = one.last - first + 1, of_two = (last < two.last ? last : two.last) - two.first + 1;
    return of_one * (two.last - two.first + 1) < of_two * (one.last - one.first + 1) ? two : one;
}

bool im_calendar_items_turn(const im_calendar_items *items, int32_t day, bool forward, int32_t *result) {
    const im_calendar calendar = items->calendar;
    const int32_t way = forward ? 1 : -1;
    if (items->zoom != IM_CALENDAR_ZOOM_DECADE)
        return im_calendar_add(calendar, items->zoom == IM_CALENDAR_ZOOM_MONTH ? IM_CALENDAR_MONTH : IM_CALENDAR_YEAR, day, way, result);
    im_calendar_date from;
    if (!im_calendar_date_of(calendar, day, &from)) return false;
    /* Back from the years 10 to 19 are the years 1 to 9: a year 0 would be the era before. */
    const int32_t year = im_calendar_index_of(calendar, IM_CALENDAR_YEAR, day), steps = !forward && from.year == 10 ? 9 : 10;
    im_calendar_span span;
    int32_t at = year;
    for (int32_t i = 0; i < steps; i++) {
        if (!im_calendar_span_of(calendar, IM_CALENDAR_YEAR, at + way, &span)) return false;
        at += way;
        if (span.from.era != from.era) {
            /* Over the change of an era goes to its first year, or to the last one of the era before, and to the day that it begins with. */
            *result = span.first;
            return true;
        }
    }
    return im_calendar_add(calendar, IM_CALENDAR_YEAR, day, way * steps, result);
}
