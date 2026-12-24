/* Impossible UI: decimal numbers, see number.h. */
#include "number.h"
#include "host.h"

/* The digits of an exact sum before it is rounded: from 10 to the 40th down to the last digit of the smallest number. */
#define WIDE 128
#define SHOWN_DIGITS 10
#define MOST_DEEP 64u
#define MOST_POWER 4096

static const im_number NONE = {0, 0, true}, ZERO = {0, 0, false}, ONE = {1, 0, false};

static uint64_t size_of(int64_t v) { return v < 0 ? 0u - (uint64_t)v : (uint64_t)v; }

/* The number of a row of decimal digits, the first one the largest, whose last one stands for 10 to `power`. `more` tells that
   something that is not 0 follows them. One that is not `bounded` may be of any size, as a step of a calculation is. */
static im_number of_row(const uint8_t *d, int count, int32_t power, bool negative, bool more, bool bounded) {
    int first = 0;
    while (first < count && !d[first]) first++;
    if (first == count || (bounded && count - first + power <= -IM_NUMBER_POWER)) return ZERO;
    int last = count;
    uint64_t v = 0;
    if (count - first > IM_NUMBER_DIGITS) last = first + IM_NUMBER_DIGITS;
    for (int i = first; i < last; i++) v = v * 10u + d[i];
    if (last < count && (d[last] > 5u || (d[last] == 5u && (!negative || more)))) v++;
    else if (last < count && d[last] == 5u) {
        for (int i = last + 1; i < count; i++)
            if (d[i]) {
                v++;
                break;
            }
    }
    power += count - last;
    const im_number all = {negative ? -(int64_t)v : (int64_t)v, power, false};
    return bounded ? im_number_make(all.digits, power) : all;
}

static im_number from_digits(const uint8_t *d, int count, int32_t power, bool negative, bool more) { return of_row(d, count, power, negative, more, true); }

static int digits_of(uint64_t v, uint8_t out[20]) {
    int n = 0;
    uint8_t back[20];
    do back[n++] = (uint8_t)(v % 10u);
    while (v /= 10u);
    for (int i = 0; i < n; i++) out[i] = back[n - 1 - i];
    return n;
}

im_number im_number_none(void) { return NONE; }

im_number im_number_make(int64_t digits, int32_t power) {
    if (!digits || power < -IM_NUMBER_POWER - 20) return ZERO; /* 19 digits at most */
    if (power >= IM_NUMBER_POWER) return NONE;
    while (digits % 10 == 0) {
        digits /= 10;
        power++;
    }
    uint8_t d[20];
    const int n = digits_of(size_of(digits), d);
    if (n > IM_NUMBER_DIGITS) return from_digits(d, n, power, digits < 0, false);
    if ((int64_t)n + power > IM_NUMBER_POWER) return NONE;
    if (power < -IM_NUMBER_POWER) {
        const int lost = -IM_NUMBER_POWER - power;
        if (lost >= n) return ZERO;
        int64_t v = 0;
        for (int i = 0; i < n - lost; i++) v = v * 10 + d[i];
        if (d[n - lost] >= 5u) v++;
        return im_number_make(digits < 0 ? -v : v, -IM_NUMBER_POWER);
    }
    return (im_number){digits, power, false};
}

im_number im_number_of_fixed(im_fixed value) {
    /* 1 / 65536 is 5 to the 16th in millionths of 10 billionths: its 16 decimals and 5 digits before them are more than are kept. */
    const im_number whole = im_number_make(value / IM_ONE, 0), part = im_number_make((int64_t)(value % IM_ONE) * 152587890625, -16);
    return im_number_add(whole, part);
}

im_fixed im_number_to_fixed(im_number value) {
    const im_number v = im_number_multiply(value, im_number_make(IM_ONE, 0));
    if (value.none) return 0;
    if (v.none || im_number_compare(v, im_number_make(INT32_MAX, 0)) >= 0) return value.digits < 0 ? INT32_MIN : INT32_MAX;
    if (im_number_compare(v, im_number_make(INT32_MIN, 0)) <= 0) return INT32_MIN;
    int64_t d = v.digits;
    for (int32_t p = v.power; p > 0; p--) d *= 10;
    for (int32_t p = v.power; p < -1; p++) d /= 10;
    if (v.power < 0) d = (d + (d < 0 ? -5 : 5)) / 10;
    return (im_fixed)d;
}

/* Both in one row of digits, so that the last one of each stands for the same power. */
static int32_t line_up(im_number a, im_number b, uint8_t x[WIDE], uint8_t y[WIDE]) {
    const int32_t power = a.power < b.power ? a.power : b.power;
    const im_number both[2] = {a, b};
    uint8_t *to[2] = {x, y};
    for (int i = 0; i < 2; i++) {
        uint8_t d[20];
        const int n = digits_of(size_of(both[i].digits), d);
        const int32_t end = WIDE - (both[i].power - power);
        for (int k = 0; k < WIDE; k++) to[i][k] = 0u;
        for (int k = 0; k < n; k++) to[i][end - n + k] = d[k];
    }
    return power;
}

static int larger(const uint8_t x[WIDE], const uint8_t y[WIDE]) {
    for (int i = 0; i < WIDE; i++)
        if (x[i] != y[i]) return x[i] > y[i] ? 1 : -1;
    return 0;
}

int im_number_compare(im_number a, im_number b) {
    if (a.none || b.none) return (int)b.none - (int)a.none;
    if ((a.digits < 0) != (b.digits < 0) || !a.digits || !b.digits) return (a.digits > b.digits) - (a.digits < b.digits);
    uint8_t x[WIDE], y[WIDE];
    (void)line_up(a, b, x, y);
    return a.digits < 0 ? -larger(x, y) : larger(x, y);
}

im_number im_number_add(im_number a, im_number b) {
    if (a.none || b.none) return NONE;
    if (!a.digits) return b;
    if (!b.digits) return a;
    uint8_t x[WIDE], y[WIDE], out[WIDE];
    const int32_t power = line_up(a, b, x, y);
    const bool same = (a.digits < 0) == (b.digits < 0);
    const bool turned = !same && larger(x, y) < 0;
    const uint8_t *more = turned ? y : x, *less = turned ? x : y;
    int carry = 0;
    for (int i = WIDE - 1; i >= 0; i--) {
        int v = same ? more[i] + less[i] + carry : more[i] - less[i] - carry;
        carry = same ? v > 9 : v < 0;
        if (carry) v += same ? -10 : 10;
        out[i] = (uint8_t)v;
    }
    return from_digits(out, WIDE, power, turned ? b.digits < 0 : a.digits < 0, false);
}

static im_number minus(im_number a) {
    a.digits = -a.digits;
    return a;
}

im_number im_number_subtract(im_number a, im_number b) { return im_number_add(a, minus(b)); }

static im_number product(im_number a, im_number b, bool bounded) {
    if (a.none || b.none) return NONE;
    uint8_t x[20], y[20], out[40] = {0};
    const int n = digits_of(size_of(a.digits), x), m = digits_of(size_of(b.digits), y);
    for (int i = n - 1; i >= 0; i--) {
        unsigned carry = 0;
        for (int k = m - 1; k >= 0; k--) {
            const unsigned v = out[i + k + 1] + (unsigned)x[i] * y[k] + carry;
            out[i + k + 1] = (uint8_t)(v % 10u);
            carry = v / 10u;
        }
        out[i] = (uint8_t)carry;
    }
    return of_row(out, n + m, a.power + b.power, (a.digits < 0) != (b.digits < 0), false, bounded);
}

im_number im_number_multiply(im_number a, im_number b) { return product(a, b, true); }

im_number im_number_divide(im_number a, im_number b) {
    if (a.none || b.none || !b.digits) return NONE;
    const uint64_t by = size_of(b.digits);
    uint64_t rest = size_of(a.digits);
    uint8_t out[60];
    int n = digits_of(rest / by, out), count = 0; /* the ones that count, and one more to round by */
    int32_t power = a.power - b.power;
    if (rest / by) count = n;
    rest %= by;
    while (rest && count <= IM_NUMBER_DIGITS && n < (int)sizeof out) {
        rest *= 10u; /* below 10 to the 19th, which fits */
        out[n] = (uint8_t)(rest / by);
        rest %= by;
        power--;
        if (count || out[n]) count++;
        n++;
    }
    return from_digits(out, n, power, (a.digits < 0) != (b.digits < 0), rest != 0);
}

/* The nearest whole number, a half upwards; for one with less than 19 digits before its separator. */
static im_number to_whole(im_number a) {
    if (a.none || a.power >= 0) return a;
    int64_t d = a.digits, half = 0;
    if (a.power < -IM_NUMBER_DIGITS) return ZERO;
    for (int32_t p = a.power; p < 0; p++) {
        int64_t last = d % 10;
        d /= 10;
        if (last < 0) {
            last += 10;
            d--;
        }
        half = last >= 5; /* the last one that goes decides */
    }
    return im_number_make(d + half, 0);
}

im_number im_number_round(im_number a, int digits) {
    if (a.none || !a.digits || digits < 1) return a;
    uint8_t d[20];
    const int over = digits_of(size_of(a.digits), d) - digits;
    if (over <= 0) return a;
    const im_number r = to_whole((im_number){a.digits, -over, false}), near = im_number_make(r.digits, r.power + a.power + over);
    if (!near.none) return near;
    int64_t kept = a.digits; /* the nearest is larger than any number: the largest one with so many digits */
    for (int i = 0; i < over; i++) kept /= 10;
    return im_number_make(kept, a.power + over);
}

/* ---- Read. ---- */

static size_t length(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

/* How many bytes of `s` are the text `what`, 0 when it does not begin with it. */
static size_t begins(const char *s, size_t len, const char *what) {
    const size_t n = length(what);
    if (n > len) return 0u;
    for (size_t i = 0; i < n; i++)
        if (s[i] != what[i]) return 0u;
    return n;
}

static bool blank(char c) { return c == ' ' || (c >= '\t' && c <= '\r'); }

/* The digits that a real NumberBox reads whatever the settings are, by the bytes before the last one of their 0, and that last one. */
static const struct { char lead[3]; uint8_t zero; bool arabic; } OTHER_DIGITS[] = {
    {"\xD9", 0xA0, true}, {"\xDB", 0xB0, true}, {"\xE0\xA5", 0xA6, false}, {"\xEF\xBC", 0x90, false},
};
enum { DIGITS_OWN, DIGITS_LATIN, DIGITS_ARABIC, DIGITS_OTHER };

/* A digit at the start of s. Returns its bytes, or 0. */
static size_t digit_at(const char *s, size_t len, const im_number_format *format, int *value, int *kind) {
    for (int d = 0; d < 10; d++) {
        const size_t n = begins(s, len, format->digits[d]);
        if (!n) continue;
        *value = d;
        *kind = DIGITS_OWN;
        return n;
    }
    if (len && s[0] >= '0' && s[0] <= '9') {
        *value = s[0] - '0';
        *kind = DIGITS_LATIN;
        return 1u;
    }
    for (size_t i = 0; i < sizeof OTHER_DIGITS / sizeof *OTHER_DIGITS; i++) {
        const size_t n = begins(s, len, OTHER_DIGITS[i].lead);
        if (!n || n >= len) continue;
        const uint8_t c = (uint8_t)s[n];
        if (c < OTHER_DIGITS[i].zero || c > OTHER_DIGITS[i].zero + 9) continue;
        *value = c - OTHER_DIGITS[i].zero;
        *kind = OTHER_DIGITS[i].arabic ? DIGITS_ARABIC : DIGITS_OTHER;
        return n + 1u;
    }
    return 0u;
}

/* The bytes of a separator at s. Digits of another writing have the separators of that one too: 1.5 is read where 1,5 is written in
   Arabic digits, and the other way round. */
static size_t separator_at(const char *s, size_t len, const char *own, int kind, bool group, const im_number_format *format) {
    size_t n = begins(s, len, own);
    if (n) return n;
    if (group && own[0] == '\xC2' && own[1] == '\xA0' && !own[2] && len && s[0] == ' ') return 1u; /* a space that breaks no line is typed as one that does */
    if (kind == DIGITS_ARABIC) return begins(s, len, group ? "\xD9\xAC" : "\xD9\xAB");
    if (kind == DIGITS_LATIN && format->digits[0][0] != '0') return begins(s, len, group ? "," : ".");
    return 0u;
}

/* Digits, with groups of the right size where there are some, and a part behind the separator. */
static bool read_plain(const char *s, size_t len, bool negative, const im_number_format *format, im_number *out) {
    uint8_t d[IM_NUMBER_DIGITS + 2];
    int kept = 0, value = 0, kind = DIGITS_OWN;
    uint32_t in_group = 0, groups = 0, whole = 0, part = 0;
    int32_t power = 0;
    bool behind = false, more = false;
    const uint32_t last = format->primary_group, other = format->secondary_group ? format->secondary_group : last;
    for (size_t at = 0; at < len;) {
        size_t n = digit_at(s + at, len - at, format, &value, &kind);
        if (n) {
            at += n;
            behind ? part++ : whole++;
            in_group++;
            if (whole > 4096u || part > 4096u) return false;
            if (kept || value) {
                if (kept < (int)sizeof d) d[kept++] = (uint8_t)value;
                else {
                    more = more || value;
                    if (!behind) power++;
                    continue;
                }
            }
            if (behind) power--;
            continue;
        }
        if (behind) return false;
        n = separator_at(s + at, len - at, format->decimal_sep, kind, false, format);
        if (n) {
            if (groups && in_group != last) return false;
            behind = true;
            at += n;
            continue;
        }
        n = separator_at(s + at, len - at, format->grouping_sep, kind, true, format);
        if (!n || !last || !whole) return false;
        /* The first group may be short. That this one was not the last one is known now. */
        if (groups ? in_group != other : in_group > other) return false;
        groups++;
        in_group = 0;
        at += n;
    }
    if (!behind && groups && in_group != last) return false;
    if (!whole && !part) return false;
    *out = from_digits(d, kept, power, negative, more);
    return !out->none;
}

bool im_number_read(const char *utf8, size_t len, const im_number_format *format, im_number *out) {
    if (!out) return false;
    *out = NONE;
    if (!utf8 || !format) return false;
    while (len && blank(utf8[0])) utf8++, len--;
    while (len && blank(utf8[len - 1u])) len--;
    size_t n = begins(utf8, len, format->negative_sign);
    if (!n) n = begins(utf8, len, "-");
    im_number v;
    if (!read_plain(utf8 + n, len - n, n != 0, format, &v)) return false;
    *out = v;
    return true;
}

/* ---- Calculate. ---- */

static int weight(char op) { return op == '^' ? 2 : op == '*' || op == '/' ? 1 : 0; }

static bool power_of(im_number a, im_number b, im_number *out) {
    if (a.none || b.none) return true;
    if (b.power < 0) return false;
    int64_t n = b.digits;
    for (int32_t p = 0; p < b.power && n <= MOST_POWER && n >= -MOST_POWER; p++) n *= 10;
    if (a.digits == 1 && !a.power) n = 0;
    else if (a.digits == -1 && !a.power) n = b.power ? 0 : n % 2;
    else if (!a.digits && n > 0) n = 1;
    if (n > MOST_POWER || n < -MOST_POWER || (!a.digits && n < 0)) return false;
    im_number v = ONE, square = a;
    for (uint64_t left = size_of(n); left; left >>= 1) {
        if (left & 1u) v = product(v, square, false);
        if (left > 1u) square = product(square, square, false);
    }
    *out = n < 0 ? im_number_divide(ONE, v) : im_number_make(v.digits, v.power);
    return !out->none;
}

/* Take the last two numbers together. A division by 0 makes the whole sum none, but it still has to be well formed. */
static bool apply(char op, im_number *values, size_t *count) {
    if (*count < 2u) return false;
    const im_number b = values[--*count], a = values[*count - 1u];
    im_number r = NONE;
    if (op == '^') {
        if (!power_of(a, b, &r)) return false;
    } else if (op == '/') r = im_number_divide(a, b);
    else r = op == '+' ? im_number_add(a, b) : op == '-' ? im_number_subtract(a, b) : im_number_multiply(a, b);
    if (r.none && !a.none && !b.none && !(op == '/' && !b.digits)) return false; /* too large */
    values[*count - 1u] = r;
    return true;
}

bool im_number_calculate(const char *utf8, size_t len, const im_number_format *format, im_number *out) {
    if (!out) return false;
    *out = NONE;
    if (!utf8 || !format) return false;
    while (len && blank(utf8[0])) utf8++, len--;
    while (len && blank(utf8[len - 1u])) len--;
    im_number values[MOST_DEEP];
    char ops[MOST_DEEP];
    size_t count = 0, waiting = 0;
    bool wants_number = true;
    for (size_t at = 0; at < len;) {
        const char c = utf8[at];
        if (c == ' ') {
            at++;
        } else if (wants_number && c == '(') {
            if (waiting == MOST_DEEP) return false;
            ops[waiting++] = c;
            at++;
        } else if (wants_number) {
            size_t end = at + (c == '-');
            for (bool behind = false; end < len; end++) {
                /* The separator of some languages is a sign of a sum: Persian writes a half as 0/5. Before a digit it is the separator, once
                   in a number; 6 / 3 with spaces is a division there, and so is 6/(3). */
                int digit, kind;
                const size_t n = behind ? 0u : begins(utf8 + end, len - end, format->decimal_sep);
                if (n && digit_at(utf8 + end + n, len - end - n, format, &digit, &kind)) {
                    behind = true;
                    end += n - 1u;
                    continue;
                }
                if (blank(utf8[end]) || utf8[end] == '-' || utf8[end] == '+' || utf8[end] == '/' || utf8[end] == '*' ||
                    utf8[end] == '(' || utf8[end] == ')' || utf8[end] == '^') break;
            }
            if (count == MOST_DEEP || !im_number_read(utf8 + at, end - at, format, &values[count])) return false;
            count++;
            wants_number = false;
            at = end;
        } else if (c == ')') {
            while (waiting && ops[waiting - 1u] != '(')
                if (!apply(ops[--waiting], values, &count)) return false;
            if (!waiting) return false;
            waiting--;
            at++;
        } else if (c == '+' || c == '-' || c == '*' || c == '/' || c == '^') {
            while (waiting && ops[waiting - 1u] != '(' && weight(ops[waiting - 1u]) >= weight(c))
                if (!apply(ops[--waiting], values, &count)) return false;
            if (waiting == MOST_DEEP) return false;
            ops[waiting++] = c;
            wants_number = true;
            at++;
        } else return false;
    }
    while (waiting) {
        if (ops[waiting - 1u] == '(' || !apply(ops[--waiting], values, &count)) return false;
    }
    if (count != 1u) return false;
    *out = values[0];
    return true;
}

/* ---- Write. ---- */

typedef struct writer {
    char *to;
    size_t cap, len;
    bool full;
} writer;

static void put(writer *w, const char *s) {
    for (; *s; s++) {
        if (w->len + 1u >= w->cap) {
            w->full = true;
            return;
        }
        w->to[w->len++] = *s;
    }
}

static void put_digit(writer *w, const im_number_format *format, uint8_t d) {
    const char latin[2] = {(char)('0' + d), 0};
    put(w, format->digit_sub == IM_DIGIT_SUB_NATIONAL && format->digits[d][0] ? format->digits[d] : latin);
}

size_t im_number_write(im_number value, const im_number_look *look, const im_number_format *format, char *buf, size_t cap) {
    if (buf && cap) buf[0] = 0;
    if (!buf || !cap || !format || value.none) return 0u;
    const im_number_look plain = {0};
    if (!look) look = &plain;
    value = im_number_round(value, SHOWN_DIGITS);
    if (!look->step.none && look->step.digits > 0) {
        const im_number stepped = im_number_multiply(to_whole(im_number_divide(value, look->step)), look->step);
        if (!stepped.none) value = stepped; /* a number so large that its steps cannot be counted has none that show */
    }
    if (value.none) return 0u;
    uint8_t d[20];
    const int n = value.digits ? digits_of(size_of(value.digits), d) : 0;
    const int whole_own = value.digits && n + value.power > 0 ? n + value.power : 0; /* digits before the separator */
    const int whole = whole_own > look->whole_digits ? whole_own : look->whole_digits ? look->whole_digits : 1;
    const int part_own = value.digits && value.power < 0 ? -value.power : 0, part = part_own > look->part_digits ? part_own : look->part_digits;
    writer w = {buf, cap, 0u, false};
    if (value.digits < 0) put(&w, format->negative_sign[0] ? format->negative_sign : "-");
    const int last = format->primary_group, other = format->secondary_group ? format->secondary_group : last;
    for (int left = whole; left > 0; left--) { /* `left` stand from here to the separator */
        const int i = n + value.power - left;
        if (look->grouped && last && left < whole && left >= last && (left - last) % other == 0) put(&w, format->grouping_sep);
        put_digit(&w, format, i >= 0 && i < n ? d[i] : 0u);
    }
    if (part) put(&w, format->decimal_sep[0] ? format->decimal_sep : ".");
    for (int k = 0; k < part; k++) {
        const int i = n + value.power + k;
        put_digit(&w, format, i >= 0 && i < n ? d[i] : 0u);
    }
    if (w.full) w.len = 0u;
    buf[w.len] = 0;
    return w.len;
}
