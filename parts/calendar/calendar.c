#include "calendar.h"
#include "calendar_data.h"
#include <stddef.h>

/* How the months of a calendar follow each other. A year of a rule has a number of its own, and a month a place in it from 0. */
typedef enum { GREGORIAN, JULIAN, APRIL, HEBREW, HIJRI, UM_AL_QURA, PERSIAN, CHINESE } rule;

/* A calendar is one or more stretches of days. In each the rule and the era are one, and the year is that of the rule and `add`. */
typedef struct { int32_t first, last; rule by; int32_t era, add; } stretch;

#define FIRST (-134774) /* 1601-01-01 */
#define LAST 2932896    /* 9999-12-31 */
static const stretch gregorian[] = {{FIRST, LAST, GREGORIAN, 1, 0}}, julian[] = {{FIRST, LAST, JULIAN, 1, 0}},
    japanese[] = {{-37255, -20975, GREGORIAN, 1, -1867}, {-20974, -15714, GREGORIAN, 2, -1911}, {-15713, 6946, GREGORIAN, 3, -1925},
                  {6947, 18016, GREGORIAN, 4, -1988}, {18017, LAST, GREGORIAN, 5, -2018}},
    korean[] = {{FIRST, LAST, GREGORIAN, 1, 2333}}, taiwan[] = {{-21185, LAST, GREGORIAN, 1, -1911}},
    thai[] = {{FIRST, -10593, APRIL, 1, 543}, {-10592, LAST, GREGORIAN, 1, 543}}, hebrew[] = {{FIRST, 98521, HEBREW, 1, 0}},
    hijri[] = {{FIRST, LAST, HIJRI, 1, 0}}, um_al_qura[] = {{-25448, 39401, UM_AL_QURA, 1, 0}}, persian[] = {{FIRST, LAST, PERSIAN, 1, 0}},
    chinese[] = {{-25153, 47874, CHINESE, 0, 0}};
#define ROW(name) {name, (int)(sizeof(name) / sizeof((name)[0]))}
static const struct { const stretch *all; int count; } calendars[IM_CALENDAR_COUNT] = {
    ROW(gregorian), ROW(julian), ROW(japanese), ROW(korean), ROW(taiwan), ROW(thai), ROW(hebrew), ROW(hijri), ROW(um_al_qura), ROW(persian), ROW(chinese)};

static int32_t floor_div(int32_t a, int32_t b) { return a / b - (a % b < 0); }
static int32_t least(int32_t a, int32_t b) { return a < b ? a : b; }
static int32_t most(int32_t a, int32_t b) { return a > b ? a : b; }

static int32_t bits(uint32_t value) {
    value -= value >> 1 & 0x55555555u;
    value = (value & 0x33333333u) + (value >> 2 & 0x33333333u);
    return (int32_t)(((value + (value >> 4)) & 0x0F0F0F0Fu) * 0x01010101u >> 24);
}

/* The first day of a month of the Gregorian or the Julian calendar, by the months since March of year 0. */
static int32_t solar(int32_t months, bool new_style) {
    int32_t year = floor_div(months, 12), month = months - 12 * year;
    int32_t days = 365 * year + floor_div(year, 4) + (153 * month + 2) / 5;
    return new_style ? days - floor_div(year, 100) + floor_div(year, 400) - 719468 : days - 719470;
}

static bool hebrew_leap(int32_t year) { return (7 * year + 1) % 19 < 7; }
static int32_t hebrew_months(int32_t year) { return (235 * year - 234) / 19; } /* that are over when a year begins */

/* The first day of a Hebrew year: the new moon, put off so that no fast lies beside a Sabbath and no year is too long or short. */
static int32_t hebrew_moon(int32_t year) {
    int32_t months = hebrew_months(year);
    int64_t parts = 12084 + (int64_t)13753 * months;
    int32_t day = 29 * months + (int32_t)(parts / 25920);
    return 3 * (day + 1) % 7 < 3 ? day + 1 : day;
}

static int32_t hebrew_year(int32_t year) {
    int32_t before = hebrew_moon(year - 1), at = hebrew_moon(year), after = hebrew_moon(year + 1);
    return at + (after - at == 356 ? 2 : at - before == 382 ? 1 : 0) - 2092590;
}

static int32_t chinese_leap(int32_t year) { return (int32_t)(im_chinese_years[year - 1901] >> 13); }

/* The years that a rule has. One beyond each end may be asked for the day on which it begins. */
static int32_t year_from(rule by) { return by == UM_AL_QURA ? 1318 : by == PERSIAN ? 979 : by == CHINESE ? 1901 : 1; }

static int32_t months_in(rule by, int32_t year) {
    return by == HEBREW ? 12 + hebrew_leap(year) : by == CHINESE ? 12 + (chinese_leap(year) != 0) : 12;
}

/* The first day of a month, by the place that it has in its year. */
static int32_t begins(rule by, int32_t year, int32_t place) {
    int32_t day;
    switch (by) {
    case GREGORIAN: return solar(12 * year + place - 2, true);
    case JULIAN: return solar(12 * year + place - 2, false);
    case APRIL: return solar(12 * year + place + 1, true);
    case HEBREW: {
        int32_t at = hebrew_year(year), length = hebrew_year(year + 1) - at, leap = hebrew_leap(year);
        /* 30 and 29 days by turns. The second month may have one more, the third one less, and a leap year has 30 days before Adar. */
        day = at + 29 * place + (place + 1) / 2;
        if (length % 10 == 5 && place > 1) day++;
        if (length % 10 == 3 && place > 2) day--;
        if (leap && place > 5) day += place % 2 ? 0 : 1;
        return day;
    }
    case HIJRI: return 354 * (year - 1) + (3 + 11 * year) / 30 + 29 * place + (place + 1) / 2 - 492149;
    case UM_AL_QURA:
        day = -25448;
        for (int32_t i = 0; i < year - 1318; i++) day += 348 + bits(im_um_al_qura_months[i]);
        return place ? day + 29 * place + bits(im_um_al_qura_months[year - 1318] & ((1u << place) - 1u)) : day;
    case PERSIAN: {
        int32_t past = year - 979;
        day = -135060 + 365 * past;
        for (int32_t i = 0; i < past / 32; i++) day += bits(im_persian_leaps[i]);
        if (past % 32) day += bits(im_persian_leaps[past / 32] & ((1u << past % 32) - 1u));
        return day + (place < 7 ? 31 * place : 30 * place + 6);
    }
    default:
        day = -25153;
        for (int32_t i = 1901; i < year; i++) day += 29 * months_in(CHINESE, i) + bits(im_chinese_years[i - 1901] & 0x1FFFu);
        return place ? day + 29 * place + bits(im_chinese_years[year - 1901] & ((1u << place) - 1u)) : day;
    }
}

/* The months of a rule in one count, and back. */
static int32_t count_of(rule by, int32_t year, int32_t place) {
    if (by == HEBREW) return hebrew_months(year) + place;
    if (by != CHINESE) return 12 * year + place;
    for (int32_t i = 1901; i < year; i++) place += months_in(CHINESE, i);
    return place;
}

static void of_count(rule by, int32_t count, int32_t *year, int32_t *place) {
    if (by == HEBREW) {
        *year = 19 * count / 235 + 1;
        while (hebrew_months(*year) > count) --*year;
        while (hebrew_months(*year + 1) <= count) ++*year;
        *place = count - hebrew_months(*year);
    } else if (by == CHINESE) {
        for (*year = 1901; count >= months_in(CHINESE, *year); ++*year) count -= months_in(CHINESE, *year);
        *place = count;
    } else {
        *year = count / 12;
        *place = count % 12;
    }
}

/* The year and the month of a day: guessed from the mean length of a year, and put right by a step or two. */
static void find(rule by, int32_t day, int32_t *year, int32_t *place) {
    static const int32_t from[] = {-719528, -719530, -719438, -2092590, -492149, -492149, -492268, -719528};
    const int64_t length = by == HEBREW || by == CHINESE || by == GREGORIAN || by == APRIL || by == JULIAN || by == PERSIAN ? 3652425 : 3543670;
    const int32_t low = year_from(by), high = by == UM_AL_QURA ? 1500 : by == PERSIAN ? 9378 : by == CHINESE ? 2100 : INT32_MAX;
    const int32_t zero = by == HEBREW || by == HIJRI || by == UM_AL_QURA || by == PERSIAN ? 1 : 0;
    int32_t guess = least(high, most(low, (int32_t)(((int64_t)day - from[by]) * 10000 / length) + zero));
    while (guess < high && begins(by, guess + 1, 0) <= day) guess++;
    while (guess > low && begins(by, guess, 0) > day) guess--;
    int32_t at = most(0, least(months_in(by, guess) - 1, (day - begins(by, guess, 0)) / 30));
    while (at + 1 < months_in(by, guess) && begins(by, guess, at + 1) <= day) at++;
    while (at > 0 && begins(by, guess, at) > day) at--;
    *year = guess;
    *place = at;
}

static const stretch *stretch_of(im_calendar calendar, int32_t day) {
    if ((unsigned)calendar >= IM_CALENDAR_COUNT) return NULL;
    for (int i = 0; i < calendars[calendar].count; i++)
        if (day >= calendars[calendar].all[i].first && day <= calendars[calendar].all[i].last) return &calendars[calendar].all[i];
    return NULL;
}

static int32_t last_of(const stretch *in, int32_t year, int32_t place) {
    if (place + 1 < months_in(in->by, year)) return least(in->last, begins(in->by, year, place + 1) - 1);
    /* The tables end with the last year that they have, and so does the stretch. */
    if ((in->by == UM_AL_QURA && year == 1500) || (in->by == CHINESE && year == 2100) || (in->by == PERSIAN && year == 9378)) return in->last;
    return least(in->last, begins(in->by, year + 1, 0) - 1);
}

static im_calendar_date named(const stretch *in, int32_t year, int32_t place, int32_t day) {
    im_calendar_date date = {in->era, year + in->add, place + 1, day, false};
    if (in->by == APRIL) date.month = (place + 3) % 12 + 1;
    if (in->by == CHINESE) { /* The cycle that began in 1864 is the 77th. */
        date.era = 77 + (year - 1864) / 60;
        date.year = (year - 1864) % 60 + 1;
        date.leap = place + 1 == chinese_leap(year);
    } else if (in->by == HEBREW) {
        date.leap = place == 5 && hebrew_leap(year);
    }
    return date;
}

bool im_calendar_range(im_calendar calendar, int32_t *first, int32_t *last) {
    if ((unsigned)calendar >= IM_CALENDAR_COUNT) return false;
    if (first) *first = calendars[calendar].all[0].first;
    if (last) *last = calendars[calendar].all[calendars[calendar].count - 1].last;
    return true;
}

bool im_calendar_date_of(im_calendar calendar, int32_t day, im_calendar_date *date) {
    const stretch *in = stretch_of(calendar, day);
    if (!in || !date) return false;
    int32_t year, place;
    find(in->by, day, &year, &place);
    *date = named(in, year, place, day - begins(in->by, year, place) + 1);
    return true;
}

bool im_calendar_day_of(im_calendar calendar, const im_calendar_date *date, int32_t *day) {
    if ((unsigned)calendar >= IM_CALENDAR_COUNT || !date || !day || date->day < 1 || date->day > 31 || date->month < 1 || date->month > 13) return false;
    for (int i = 0; i < calendars[calendar].count; i++) {
        const stretch *in = &calendars[calendar].all[i];
        int32_t year = date->year, place = date->month - 1, from, to, any;
        const int32_t era = date->era || calendar == IM_CALENDAR_JAPANESE ? date->era : 1; /* 0 for the only one there is */
        if (year < 1 || year > 20000) return false;
        if (in->by == CHINESE) {
            if (year > 60 || date->era < 77 || date->era > 80) return false;
            year += 1863 + 60 * (date->era - 77);
        } else {
            if (era != in->era) continue;
            year -= in->add;
        }
        if (in->by == APRIL) place = place < 12 ? (place + 9) % 12 : 12;
        find(in->by, in->first, &from, &any);
        find(in->by, in->last, &to, &any);
        if (year < from || year > to || place >= months_in(in->by, year)) continue;
        int32_t first = begins(in->by, year, place), found = first + date->day - 1;
        if (found < in->first || found > last_of(in, year, place)) continue;
        *day = found;
        return true;
    }
    return false;
}

int32_t im_calendar_index_of(im_calendar calendar, im_calendar_unit unit, int32_t day) {
    const stretch *in = stretch_of(calendar, day);
    if (!in || (unsigned)unit > IM_CALENDAR_YEAR) return -1;
    if (unit == IM_CALENDAR_DAY) return day - calendars[calendar].all[0].first;
    int32_t index = 0;
    for (const stretch *at = calendars[calendar].all;; at++) {
        int32_t year, place, since, first;
        find(at->by, at->first, &since, &first);
        find(at->by, at == in ? day : at->last, &year, &place);
        index += unit == IM_CALENDAR_YEAR ? year - since : count_of(at->by, year, place) - count_of(at->by, since, first);
        if (at == in) return index;
        index++;
    }
}

bool im_calendar_span_of(im_calendar calendar, im_calendar_unit unit, int32_t index, im_calendar_span *span) {
    if ((unsigned)calendar >= IM_CALENDAR_COUNT || (unsigned)unit > IM_CALENDAR_YEAR || index < 0 || !span) return false;
    for (int i = 0; i < calendars[calendar].count; i++) {
        const stretch *in = &calendars[calendar].all[i];
        int32_t year, place, last_year, last_place, first_day;
        find(in->by, in->first, &year, &place);
        find(in->by, in->last, &last_year, &last_place);
        int32_t since = count_of(in->by, year, place);
        int32_t count = unit == IM_CALENDAR_DAY    ? in->last - in->first + 1
                        : unit == IM_CALENDAR_YEAR ? last_year - year + 1
                                                   : count_of(in->by, last_year, last_place) - since + 1;
        if (index >= count) {
            index -= count;
            continue;
        }
        if (unit == IM_CALENDAR_DAY) {
            span->first = span->last = in->first + index;
            return im_calendar_date_of(calendar, span->first, &span->from);
        }
        if (unit == IM_CALENDAR_YEAR) {
            year += index;
            span->last = last_of(in, year, months_in(in->by, year) - 1);
            if (index) place = 0;
        } else {
            of_count(in->by, since + index, &year, &place);
            span->last = last_of(in, year, place);
        }
        first_day = begins(in->by, year, place);
        span->first = most(in->first, first_day);
        span->from = named(in, year, place, span->first - first_day + 1);
        return true;
    }
    return false;
}

bool im_calendar_add(im_calendar calendar, im_calendar_unit unit, int32_t day, int32_t count, int32_t *result) {
    int32_t first, last, index = im_calendar_index_of(calendar, unit, day);
    im_calendar_date date;
    im_calendar_span span;
    if (index < 0 || !result || (count > 0 && index > INT32_MAX - count) || !im_calendar_span_of(calendar, unit, index + count, &span)) return false;
    if (unit == IM_CALENDAR_DAY) {
        *result = span.first;
        return true;
    }
    if (!im_calendar_date_of(calendar, day, &date)) return false;
    if (unit == IM_CALENDAR_YEAR) {
        /* The month with the same number in that year, or the nearest. Until 1940 a Thai year ended with the months 1 to 3. */
        const bool late = stretch_of(calendar, day)->by == APRIL && date.month < 4;
        im_calendar_span one, best = span;
        first = im_calendar_index_of(calendar, IM_CALENDAR_MONTH, span.first);
        last = im_calendar_index_of(calendar, IM_CALENDAR_MONTH, span.last);
        int32_t nearest = INT32_MAX;
        for (int32_t i = first; i <= last; i++) {
            if (!im_calendar_span_of(calendar, IM_CALENDAR_MONTH, i, &one)) return false;
            int32_t away = one.from.month - date.month - (one.from.month != date.month && late ? 12 : 0);
            away = away < 0 ? -away : away;
            if (away < nearest) {
                nearest = away;
                best = one;
            }
        }
        span = best;
    }
    *result = span.first + most(0, least(span.last - span.first, date.day - span.from.day));
    return true;
}

int im_calendar_weekday(int32_t day) {
    int left = (int)(day % 7) + 4; /* 1970-01-01 was a Thursday. */
    return left < 0 ? left + 7 : left % 7;
}
