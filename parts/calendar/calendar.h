/* Impossible SDK: the eleven calendars that Windows offers, as whole numbers.
   Freestanding C: no OS calls, no floating point, no libc, no memory of its own. A day is a number that counts from 1970-01-01,
   so no time zone and no summer time can move it, and every function answers for it in each calendar. Months and years are
   counted too: the first one that a calendar has is 0, and the next one is always the next number, over the end of a year, a
   leap month and a change of era. A calendar view asks for month n and gets its days. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Which calendar. */
typedef enum im_calendar {
    IM_CALENDAR_GREGORIAN = 0, /* From 1601 to 9999, as all of them where nothing else is said. */
    IM_CALENDAR_JULIAN,
    IM_CALENDAR_JAPANESE,      /* Eras 1 to 5, from Meiji in 1868 to Reiwa. A month or a year in which an era ends is two. */
    IM_CALENDAR_KOREAN,        /* Gregorian, with 2333 years more. */
    IM_CALENDAR_TAIWAN,        /* Gregorian, from 1912, which is year 1. */
    IM_CALENDAR_THAI,          /* Gregorian, with 543 years more. Until 1940 a year began in April, so 1940 (2483) has nine months. */
    IM_CALENDAR_HEBREW,        /* Until 2239. Month 1 is Tishri, and a leap year has 13 months. */
    IM_CALENDAR_HIJRI,         /* By the rule of 30 years, not by the sighting of the moon. */
    IM_CALENDAR_UM_AL_QURA,    /* The calendar of Saudi Arabia, 1318 to 1500, which are 1900 to 2077. */
    IM_CALENDAR_PERSIAN,
    IM_CALENDAR_CHINESE_LUNAR, /* 1901 to 2100. The era is the cycle of 60 years, and a leap year has 13 months. */
    IM_CALENDAR_COUNT
} im_calendar;

/* What is counted or stepped by. */
typedef enum im_calendar_unit { IM_CALENDAR_DAY = 0, IM_CALENDAR_MONTH, IM_CALENDAR_YEAR } im_calendar_unit;

/* A day as a calendar names it. The months of a year have the numbers 1 to 12 or 13; a leap month has one of its own, so the
   month after a leap month 5 is 6, and `leap` marks the one that people call by the name of the month before it. */
typedef struct im_calendar_date {
    int32_t era;  /* from 1; where a calendar has one era only, 0 stands for it as well */
    int32_t year, month, day;
    bool leap;
} im_calendar_date;

/* A month or a year: its first and its last day, and the date of the first. Where the calendar or an era begins or ends inside
   of it, only the days that belong to it count. */
typedef struct im_calendar_span {
    int32_t first, last;
    im_calendar_date from;
} im_calendar_span;

/* The first and the last day that a calendar has. False for a number that is no calendar. */
bool im_calendar_range(im_calendar calendar, int32_t *first, int32_t *last);

/* The date of a day. False, with nothing written, for a day outside of the range. */
bool im_calendar_date_of(im_calendar calendar, int32_t day, im_calendar_date *date);

/* The day of a date, by its era, year, month and day. False, with nothing written, for a date that the calendar does not have,
   such as a 30 February, a month 13 of a common year, or 8 January of the year in which Showa ended the day before. */
bool im_calendar_day_of(im_calendar calendar, const im_calendar_date *date, int32_t *day);

/* The number of the month or the year that a day lies in, or -1 for a day outside of the range. */
int32_t im_calendar_index_of(im_calendar calendar, im_calendar_unit unit, int32_t day);

/* Month or year number `index`. False for one that the calendar does not have. */
bool im_calendar_span_of(im_calendar calendar, im_calendar_unit unit, int32_t index, im_calendar_span *span);

/* The day that is so many days, months or years later, or earlier for a number below 0. The month and the day keep their numbers
   where the new year and month have them, and take the nearest otherwise: a month after 31 January is the last of February.
   False, with nothing written, where that leads out of the calendar. */
bool im_calendar_add(im_calendar calendar, im_calendar_unit unit, int32_t day, int32_t count, int32_t *result);

/* 0 for Sunday to 6 for Saturday, for any number. */
int im_calendar_weekday(int32_t day);

#ifdef __cplusplus
}
#endif
