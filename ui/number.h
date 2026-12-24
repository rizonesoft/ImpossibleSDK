/* Impossible UI: a decimal number that a person types: read, calculated exactly and written as the user's settings say. Portable, no
   floating point. How Windows and WinUI read and write one was recorded from a real NumberBox: reference/number_trace.json. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "draw.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The user's settings, of host.h. */
struct im_number_format;

/* The most digits that a number keeps, the last one rounded: more than a double does. */
#define IM_NUMBER_DIGITS 18
/* A number is below 10 to this power, and one that is smaller than 10 to its negative is 0. */
#define IM_NUMBER_POWER 40
/* Room for the longest text of a number, with its ending NUL. */
#define IM_NUMBER_TEXT_BYTES 1536u

/* digits times 10 to the power of `power`. `none` is no number at all, as an empty box holds. Make one with the functions below: they
   leave no zeros at the end of the digits, so that equal numbers are the same. */
typedef struct im_number {
    int64_t digits;
    int32_t power;
    bool none;
} im_number;

/* How a number is written, as WinUI's DecimalFormatter is set. All zeros are the most digits that it needs and no more. */
typedef struct im_number_look {
    uint8_t whole_digits;     /* at least so many before the separator, 0 as 1 */
    uint8_t part_digits;      /* and behind it */
    bool grouped;             /* thousands stand apart */
    im_number step;           /* a multiple of it is written, when it is above 0 */
} im_number_look;

/* No number. */
im_number im_number_none(void);

/* digits times 10 to the power of `power`; none when that is too large. */
im_number im_number_make(int64_t digits, int32_t power);

/* The number of a 16.16 value, exact. */
im_number im_number_of_fixed(im_fixed value);

/* The 16.16 value that is nearest, held within its range; 0 for none. */
im_fixed im_number_to_fixed(im_number value);

/* -1, 0 or 1 as a is below, equal to or above b. None is below all and equal to itself. */
int im_number_compare(im_number a, im_number b);

/* a + b, exact as long as its digits fit; none when one is none or it is too large. So are the ones below. */
im_number im_number_add(im_number a, im_number b);

/* a - b. */
im_number im_number_subtract(im_number a, im_number b);

/* a times b. */
im_number im_number_multiply(im_number a, im_number b);

/* a divided by b; none when b is 0. */
im_number im_number_divide(im_number a, im_number b);

/* a rounded to so many digits that count, a half upwards. */
im_number im_number_round(im_number a, int digits);

/* Read a whole UTF-8 text as one number in the user's form. False when it is none; spaces around it are allowed. */
bool im_number_read(const char *utf8, size_t len, const struct im_number_format *format, im_number *out);

/* Read a sum of numbers with + - * / ^ and brackets, as WinUI's NumberBox does. False when it is malformed or too large. A division by
   0 gives none. A power has to be a whole number. */
bool im_number_calculate(const char *utf8, size_t len, const struct im_number_format *format, im_number *out);

/* Write it as UTF-8 with an ending NUL, 10 digits that count at most as in a NumberBox. Returns its length; 0 for none, or without
   room. look may be NULL. */
size_t im_number_write(im_number value, const im_number_look *look, const struct im_number_format *format, char *buf, size_t cap);

#ifdef __cplusplus
}
#endif
