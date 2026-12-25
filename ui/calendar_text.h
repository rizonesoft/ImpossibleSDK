/* Impossible UI: a day, a month and a year in the words of a language. Portable.
   The names come from outside: im_calendar_names_read of <impossible/calendar.h> fills them from Windows, and a program can give
   its own. Whatever is not given is English. The arithmetic is that of parts/calendar. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "calendar.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The bytes that all names of one language can have together, and one of them alone: 80 letters of 4 bytes. */
#define IM_CALENDAR_NAMES_BYTES 8192
#define IM_CALENDAR_NAME_MAX 320

/* Which name, as a number to which that of the month or the day is added, from 0. */
typedef enum im_calendar_name {
    IM_CALENDAR_MONTH_ALONE = 0,     /* 13, as over a page: "maj". Hebrew has those of a leap year, Adar II being the 7th. */
    IM_CALENDAR_MONTH_IN_DATE = 14,  /* 13, as after a day: "maja" */
    IM_CALENDAR_MONTH_SHORT = 28,    /* 13 */
    IM_CALENDAR_MONTH_LEAP = 13,     /* added to each of the three above: the whole name of Adar I, or what a Chinese leap month has before its name */
    IM_CALENDAR_WEEKDAY_SHORT = 42,  /* 7 from Sunday, as over the columns */
    IM_CALENDAR_WEEKDAY = 49,        /* 7 from Sunday */
    IM_CALENDAR_ERA = 56,            /* 5, the first for a calendar with one */
    IM_CALENDAR_PATTERN_MONTH = 61,  /* "MMMM yyyy": d, M, y and g as Windows writes them, and 'words' between quotes */
    IM_CALENDAR_PATTERN_DATE = 62,   /* "d MMMM yyyy". The day of the week is taken out when it is set. */
    /* What a screen reader says of a view. Windows does not tell these words, so they are English until the program sets them. {0} stands
       for the day, the number or the date. */
    IM_CALENDAR_WORD_TODAY = 63,     /* "{0}, today" */
    IM_CALENDAR_WORD_PREVIOUS = 64,  /* "Previous" */
    IM_CALENDAR_WORD_NEXT = 65,      /* "Next" */
    IM_CALENDAR_WORD_DAYS = 66,      /* "Days chosen: {0}" */
    IM_CALENDAR_WORD_BLOCKED = 67,   /* "Not available: {0}" */
    IM_CALENDAR_NAME_COUNT = 68
} im_calendar_name;

/* The words of one language for one calendar. Fill it with im_calendar_names_default first. */
typedef struct im_calendar_names {
    im_calendar calendar;
    int first_weekday;         /* 0 for Sunday to 6 */
    char digits[10][5];        /* UTF-8 */
    uint16_t at[IM_CALENDAR_NAME_COUNT]; /* where each name begins in text, or 0 for the English one */
    uint16_t used;
    char text[IM_CALENDAR_NAMES_BYTES];
} im_calendar_names;

/* What im_calendar_write writes about a day. */
typedef enum im_calendar_words {
    IM_CALENDAR_SAY_DAY = 0,     /* "5" */
    IM_CALENDAR_SAY_MONTH,       /* "May" */
    IM_CALENDAR_SAY_MONTH_SHORT, /* "May" of "Sep" */
    IM_CALENDAR_SAY_YEAR,        /* "2026" */
    IM_CALENDAR_SAY_MONTH_YEAR,  /* "May 2026" */
    IM_CALENDAR_SAY_DATE         /* "May 5, 2026" */
} im_calendar_words;

/* English for this calendar, with the digits 0 to 9 and Sunday first. A number that is no calendar gives the Gregorian one. */
void im_calendar_names_default(im_calendar_names *names, im_calendar calendar);

/* Set one name. False, and the one before stays, where it is empty, no UTF-8, too long, or there is no room left. */
bool im_calendar_names_set(im_calendar_names *names, int name, const char *utf8, size_t len);

/* One name, never NULL. */
const char *im_calendar_names_get(const im_calendar_names *names, int name);

/* Whether the language runs from right to left, by the first letter of its first month that has a direction. */
bool im_calendar_names_rtl(const im_calendar_names *names);

/* Write in UTF-8 what is asked about a day of the calendar. Returns the bytes of the whole text without its end; what does not
   fit in `cap` is left out by whole letters. 0 for a day outside of the calendar. */
size_t im_calendar_write(const im_calendar_names *names, im_calendar_words what, int32_t day, char *out, size_t cap);

/* Write one of the words above with `what` in place of its {0}. Returns the bytes of the whole text, as im_calendar_write does. */
size_t im_calendar_write_word(const im_calendar_names *names, im_calendar_name word, const char *what, char *out, size_t cap);

/* Write a whole number from 0 in the digits of the language. */
size_t im_calendar_write_number(const im_calendar_names *names, int32_t number, char *out, size_t cap);

#ifdef __cplusplus
}
#endif
