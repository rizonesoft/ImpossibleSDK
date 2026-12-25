/* Answers for parts/calendar over a pipe: one question in a line, one answer in a line. */
#include "calendar.h"
#include <stdio.h>

int main(void) {
    char what;
    int c;
    long long a, b, d, e;
    while (scanf(" %c %d %lld %lld %lld %lld", &what, &c, &a, &b, &d, &e) == 6) {
        im_calendar calendar = (im_calendar)c;
        im_calendar_date date;
        im_calendar_span span;
        int32_t first = 0, last = 0;
        if (what == 'r') {
            bool ok = im_calendar_range(calendar, &first, &last);
            printf(ok ? "%d,%d\n" : "no\n", (int)first, (int)last);
        } else if (what == 'd') { /* the date of a day, the day of that date, and its month and year */
            if (!im_calendar_date_of(calendar, (int32_t)a, &date)) printf("no,%d\n", (int)im_calendar_index_of(calendar, IM_CALENDAR_MONTH, (int32_t)a));
            else printf("%d,%d,%d,%d,%d,%d,%d,%d,%d\n", (int)date.era, (int)date.year, (int)date.month, (int)date.day, date.leap,
                        im_calendar_day_of(calendar, &date, &first) ? (int)first : -999999999, (int)im_calendar_index_of(calendar, IM_CALENDAR_MONTH, (int32_t)a),
                        (int)im_calendar_index_of(calendar, IM_CALENDAR_YEAR, (int32_t)a), im_calendar_weekday((int32_t)a));
        } else if (what == 'n') { /* the day of a date that is given */
            date = (im_calendar_date){(int32_t)a, (int32_t)b, (int32_t)d, (int32_t)e, false};
            bool ok = im_calendar_day_of(calendar, &date, &first);
            printf(ok ? "%d\n" : "no\n", (int)first);
        } else if (what == 's') {
            if (!im_calendar_span_of(calendar, (im_calendar_unit)a, (int32_t)b, &span)) printf("no\n");
            else printf("%d,%d,%d,%d,%d,%d,%d\n", (int)span.first, (int)span.last, (int)span.from.era, (int)span.from.year, (int)span.from.month, (int)span.from.day, span.from.leap);
        } else if (what == 'a') {
            bool ok = im_calendar_add(calendar, (im_calendar_unit)a, (int32_t)b, (int32_t)d, &first);
            printf(ok ? "%d\n" : "no\n", (int)first);
        } else if (what == 'w') { /* every day of the calendar in turn: each has the date after that of the one before, and converts back */
            im_calendar_range(calendar, &first, &last);
            int32_t bad = 0, months = 0, years = 0, back;
            im_calendar_date before = {0};
            for (int32_t day = first;; day++) {
                bool ok = im_calendar_date_of(calendar, day, &date) && im_calendar_day_of(calendar, &date, &back) && back == day;
                bool month = day == first || date.month != before.month || date.year != before.year || date.era != before.era;
                bool year = day == first || date.year != before.year || date.era != before.era;
                if (day > first) {
                    ok = ok && (month ? date.day == 1 || date.era != before.era : date.day == before.day + 1);
                    ok = ok && date.leap <= month + before.leap;
                    ok = ok && (!year || date.era != before.era || date.year == before.year + 1);
                }
                months += month;
                years += year;
                if (!ok && !bad++) printf("day %d is %d,%d,%d,%d and goes back to %d;", (int)day, (int)date.era, (int)date.year, (int)date.month, (int)date.day, (int)back);
                before = date;
                if (day == last) break;
            }
            printf("%d,%d,%d\n", (int)bad, (int)months, (int)years);
        }
        fflush(stdout);
    }
    return 0;
}
