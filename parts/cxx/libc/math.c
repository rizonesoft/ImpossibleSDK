/* IEEE-754 math, integer/float string conversions and formatting for the C++ runtime.
   Compiled with -fno-builtin; no <windows.h>, no C runtime, no libm. */
#include "im_libc.h"
#include <impossible/base.h>
#include <limits.h>

/* -------------------------------------------------------------------------- */
/* IEEE-754 bit helpers (0 ULP exact)                                         */
/* -------------------------------------------------------------------------- */

static uint64_t im_d2u(double x) {
    uint64_t u;
    memcpy(&u, &x, sizeof(u));
    return u;
}

static double im_u2d(uint64_t u) {
    double x;
    memcpy(&x, &u, sizeof(x));
    return x;
}

static uint32_t im_f2u(float x) {
    uint32_t u;
    memcpy(&u, &x, sizeof(u));
    return u;
}

static float im_u2f(uint32_t u) {
    float x;
    memcpy(&x, &u, sizeof(x));
    return x;
}

double IM_LIBC_SYM(fabs)(double x) {
    return im_u2d(im_d2u(x) & 0x7FFFFFFFFFFFFFFFULL);
}

float IM_LIBC_SYM(fabsf)(float x) {
    return im_u2f(im_f2u(x) & 0x7FFFFFFFU);
}

double IM_LIBC_SYM(copysign)(double x, double y) {
    return im_u2d((im_d2u(x) & 0x7FFFFFFFFFFFFFFFULL) | (im_d2u(y) & 0x8000000000000000ULL));
}

float IM_LIBC_SYM(copysignf)(float x, float y) {
    return im_u2f((im_f2u(x) & 0x7FFFFFFFU) | (im_f2u(y) & 0x80000000U));
}

double IM_LIBC_SYM(trunc)(double x) {
    uint64_t u = im_d2u(x);
    int exp = (int)((u >> 52) & 0x7FFU) - 1023;
    if (exp >= 52) return x;
    if (exp < 0) return im_u2d(u & 0x8000000000000000ULL);
    uint64_t mask = (1ULL << (52 - exp)) - 1ULL;
    return im_u2d(u & ~mask);
}

float IM_LIBC_SYM(truncf)(float x) {
    uint32_t u = im_f2u(x);
    int exp = (int)((u >> 23) & 0xFFU) - 127;
    if (exp >= 23) return x;
    if (exp < 0) return im_u2f(u & 0x80000000U);
    uint32_t mask = (1U << (23 - exp)) - 1U;
    return im_u2f(u & ~mask);
}

double IM_LIBC_SYM(floor)(double x) {
    uint64_t u = im_d2u(x);
    int exp = (int)((u >> 52) & 0x7FFU) - 1023;
    if (exp >= 52) return x;
    uint64_t sign = u >> 63;
    if (exp < 0) {
        if ((u & 0x7FFFFFFFFFFFFFFFULL) == 0) return x;
        return sign ? -1.0 : 0.0;
    }
    uint64_t mask = (1ULL << (52 - exp)) - 1ULL;
    if ((u & mask) == 0) return x;
    double t = im_u2d(u & ~mask);
    return sign ? (t - 1.0) : t;
}

float IM_LIBC_SYM(floorf)(float x) {
    uint32_t u = im_f2u(x);
    int exp = (int)((u >> 23) & 0xFFU) - 127;
    if (exp >= 23) return x;
    uint32_t sign = u >> 31;
    if (exp < 0) {
        if ((u & 0x7FFFFFFFU) == 0) return x;
        return sign ? -1.0f : 0.0f;
    }
    uint32_t mask = (1U << (23 - exp)) - 1U;
    if ((u & mask) == 0) return x;
    float t = im_u2f(u & ~mask);
    return sign ? (t - 1.0f) : t;
}

double IM_LIBC_SYM(ceil)(double x) {
    uint64_t u = im_d2u(x);
    int exp = (int)((u >> 52) & 0x7FFU) - 1023;
    if (exp >= 52) return x;
    uint64_t sign = u >> 63;
    if (exp < 0) {
        if ((u & 0x7FFFFFFFFFFFFFFFULL) == 0) return x;
        return sign ? -0.0 : 1.0;
    }
    uint64_t mask = (1ULL << (52 - exp)) - 1ULL;
    if ((u & mask) == 0) return x;
    double t = im_u2d(u & ~mask);
    return sign ? t : (t + 1.0);
}

float IM_LIBC_SYM(ceilf)(float x) {
    uint32_t u = im_f2u(x);
    int exp = (int)((u >> 23) & 0xFFU) - 127;
    if (exp >= 23) return x;
    uint32_t sign = u >> 31;
    if (exp < 0) {
        if ((u & 0x7FFFFFFFU) == 0) return x;
        return sign ? -0.0f : 1.0f;
    }
    uint32_t mask = (1U << (23 - exp)) - 1U;
    if ((u & mask) == 0) return x;
    float t = im_u2f(u & ~mask);
    return sign ? t : (t + 1.0f);
}

double IM_LIBC_SYM(frexp)(double x, int *exp) {
    uint64_t u = im_d2u(x);
    int e = (int)((u >> 52) & 0x7FFU);
    if (e == 0) {
        if ((u & 0x7FFFFFFFFFFFFFFFULL) == 0) {
            if (exp) *exp = 0;
            return x;
        }
        /* Subnormal: multiply by 2^64 to normalize. */
        x *= im_u2d(0x43F0000000000000ULL);
        u = im_d2u(x);
        e = (int)((u >> 52) & 0x7FFU) - 64;
    } else if (e == 0x7FF) {
        if (exp) *exp = 0;
        return x;
    }
    if (exp) *exp = e - 1022;
    u = (u & 0x800FFFFFFFFFFFFFULL) | 0x3FE0000000000000ULL;
    return im_u2d(u);
}

float IM_LIBC_SYM(frexpf)(float x, int *exp) {
    uint32_t u = im_f2u(x);
    int e = (int)((u >> 23) & 0xFFU);
    if (e == 0) {
        if ((u & 0x7FFFFFFFU) == 0) {
            if (exp) *exp = 0;
            return x;
        }
        x *= im_u2f(0x4F800000U); /* 2^32 */
        u = im_f2u(x);
        e = (int)((u >> 23) & 0xFFU) - 32;
    } else if (e == 0xFF) {
        if (exp) *exp = 0;
        return x;
    }
    if (exp) *exp = e - 126;
    u = (u & 0x807FFFFFU) | 0x3F000000U;
    return im_u2f(u);
}

double IM_LIBC_SYM(logb)(double x) {
    uint64_t u = im_d2u(x);
    uint64_t abs_u = u & 0x7FFFFFFFFFFFFFFFULL;
    if (abs_u == 0) return -__builtin_inf();
    int e = (int)(abs_u >> 52);
    if (e == 0x7FF) {
        return (abs_u & 0x000FFFFFFFFFFFFFULL) ? (x + x) : __builtin_inf();
    }
    if (e == 0) {
        int exp = 0;
        (void)IM_LIBC_SYM(frexp)(x, &exp);
        return (double)(exp - 1);
    }
    return (double)(e - 1023);
}

float IM_LIBC_SYM(logbf)(float x) {
    uint32_t u = im_f2u(x);
    uint32_t abs_u = u & 0x7FFFFFFFU;
    if (abs_u == 0) return -__builtin_inff();
    int e = (int)(abs_u >> 23);
    if (e == 0xFF) {
        return (abs_u & 0x007FFFFFU) ? (x + x) : __builtin_inff();
    }
    if (e == 0) {
        int exp = 0;
        (void)IM_LIBC_SYM(frexpf)(x, &exp);
        return (float)(exp - 1);
    }
    return (float)(e - 127);
}

double IM_LIBC_SYM(scalbn)(double x, int n) {
    if (n > 1023) {
        x *= im_u2d(0x7FE0000000000000ULL); /* 2^1023 */
        n -= 1023;
        if (n > 1023) {
            x *= im_u2d(0x7FE0000000000000ULL);
            n -= 1023;
            if (n > 1023) n = 1023;
        }
    } else if (n < -1022) {
        /* Scale by 2^-1022 * 2^53 = 2^-969 so intermediate stays normal (no double rounding). */
        x *= im_u2d(0x0360000000000000ULL);
        n += 969;
        if (n < -1022) {
            x *= im_u2d(0x0360000000000000ULL);
            n += 969;
            if (n < -1022) n = -1022;
        }
    }
    return x * im_u2d((uint64_t)(n + 1023) << 52);
}

float IM_LIBC_SYM(scalbnf)(float x, int n) {
    if (n > 127) {
        x *= im_u2f(0x7F000000U); /* 2^127 */
        n -= 127;
        if (n > 127) {
            x *= im_u2f(0x7F000000U);
            n -= 127;
            if (n > 127) n = 127;
        }
    } else if (n < -126) {
        /* Scale by 2^-126 * 2^24 = 2^-102 so intermediate stays normal. */
        x *= im_u2f(0x0C800000U);
        n += 102;
        if (n < -126) {
            x *= im_u2f(0x0C800000U);
            n += 102;
            if (n < -126) n = -126;
        }
    }
    return x * im_u2f((uint32_t)(n + 127) << 23);
}

double IM_LIBC_SYM(ldexp)(double x, int exp) {
    return IM_LIBC_SYM(scalbn)(x, exp);
}

float IM_LIBC_SYM(ldexpf)(float x, int exp) {
    return IM_LIBC_SYM(scalbnf)(x, exp);
}

/* -------------------------------------------------------------------------- */
/* Integer string conversions (exact errno = ERANGE and endptr)               */
/* -------------------------------------------------------------------------- */

static bool im_isspace_u32(uint32_t c) {
    return c == ' ' || (c >= '\t' && c <= '\r');
}

static int im_digit_val(uint32_t c) {
    if (c >= '0' && c <= '9') return (int)(c - '0');
    if (c >= 'a' && c <= 'z') return (int)(c - 'a' + 10);
    if (c >= 'A' && c <= 'Z') return (int)(c - 'A' + 10);
    return -1;
}

typedef uint32_t (*im_char_at_fn)(const void *s, size_t idx);

static uint32_t im_char_at_c(const void *s, size_t idx) {
    return (unsigned char)((const char *)s)[idx];
}

static uint32_t im_char_at_w(const void *s, size_t idx) {
    return (uint32_t)((const wchar_t *)s)[idx];
}

static uint64_t im_parse_uint(const void *s, im_char_at_fn at, size_t *end_idx,
                              int base, bool is_signed, uint64_t max_pos, uint64_t max_neg) {
    size_t i = 0;
    if (base != 0 && (base < 2 || base > 36)) {
        *IM_LIBC_SYM(_errno)() = IM_EINVAL;
        if (end_idx) *end_idx = 0;
        return 0;
    }
    while (im_isspace_u32(at(s, i))) i++;
    bool neg = false;
    uint32_t ch = at(s, i);
    if (ch == '+' || ch == '-') {
        neg = (ch == '-');
        i++;
    }
    if (base == 0 || base == 16) {
        if (at(s, i) == '0' && (at(s, i + 1) == 'x' || at(s, i + 1) == 'X')) {
            int d = im_digit_val(at(s, i + 2));
            if (d >= 0 && d < 16) {
                base = 16;
                i += 2;
            }
        }
    }
    if (base == 0) {
        base = (at(s, i) == '0') ? 8 : 10;
    }

    uint64_t limit = is_signed ? (neg ? max_neg : max_pos) : max_pos;
    uint64_t cutoff = limit / (uint64_t)base;
    uint64_t cutlim = limit % (uint64_t)base;
    uint64_t acc = 0;
    bool any = false;
    bool overflow = false;

    for (;;) {
        int d = im_digit_val(at(s, i));
        if (d < 0 || d >= base) break;
        any = true;
        if (overflow || acc > cutoff || (acc == cutoff && (uint64_t)d > cutlim)) {
            overflow = true;
        } else {
            acc = acc * (uint64_t)base + (uint64_t)d;
        }
        i++;
    }

    if (!any) {
        if (end_idx) *end_idx = 0;
        return 0;
    }
    if (end_idx) *end_idx = i;
    if (overflow) {
        *IM_LIBC_SYM(_errno)() = IM_ERANGE;
        return limit;
    }
    if (neg) {
        return (uint64_t)(0ULL - acc);
    }
    return acc;
}

long IM_LIBC_SYM(strtol)(const char *nptr, char **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_c, &idx, base, true,
                               (uint64_t)LONG_MAX, (uint64_t)LONG_MAX + 1ULL);
    if (endptr) *endptr = (char *)(nptr + idx);
    return (long)v;
}

unsigned long IM_LIBC_SYM(strtoul)(const char *nptr, char **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_c, &idx, base, false,
                               (uint64_t)ULONG_MAX, (uint64_t)ULONG_MAX);
    if (endptr) *endptr = (char *)(nptr + idx);
    return (unsigned long)v;
}

long long IM_LIBC_SYM(strtoll)(const char *nptr, char **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_c, &idx, base, true,
                               (uint64_t)LLONG_MAX, (uint64_t)LLONG_MAX + 1ULL);
    if (endptr) *endptr = (char *)(nptr + idx);
    return (long long)v;
}

unsigned long long IM_LIBC_SYM(strtoull)(const char *nptr, char **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_c, &idx, base, false,
                               (uint64_t)ULLONG_MAX, (uint64_t)ULLONG_MAX);
    if (endptr) *endptr = (char *)(nptr + idx);
    return (unsigned long long)v;
}

long IM_LIBC_SYM(wcstol)(const wchar_t *nptr, wchar_t **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_w, &idx, base, true,
                               (uint64_t)LONG_MAX, (uint64_t)LONG_MAX + 1ULL);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    return (long)v;
}

unsigned long IM_LIBC_SYM(wcstoul)(const wchar_t *nptr, wchar_t **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_w, &idx, base, false,
                               (uint64_t)ULONG_MAX, (uint64_t)ULONG_MAX);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    return (unsigned long)v;
}

long long IM_LIBC_SYM(wcstoll)(const wchar_t *nptr, wchar_t **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_w, &idx, base, true,
                               (uint64_t)LLONG_MAX, (uint64_t)LLONG_MAX + 1ULL);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    return (long long)v;
}

unsigned long long IM_LIBC_SYM(wcstoull)(const wchar_t *nptr, wchar_t **endptr, int base) {
    size_t idx = 0;
    uint64_t v = im_parse_uint(nptr, im_char_at_w, &idx, base, false,
                               (uint64_t)ULLONG_MAX, (uint64_t)ULLONG_MAX);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    return (unsigned long long)v;
}

/* -------------------------------------------------------------------------- */
/* Floating-point string conversions (<= 1 ULP, exact inf/nan/hex/errno/end)  */
/* -------------------------------------------------------------------------- */

static uint32_t im_tolower_u32(uint32_t c) {
    return (c >= 'A' && c <= 'Z') ? (c + ('a' - 'A')) : c;
}

static bool im_match_ci(const void *s, im_char_at_fn at, size_t idx, const char *lit) {
    for (size_t k = 0; lit[k]; k++) {
        if (im_tolower_u32(at(s, idx + k)) != (uint32_t)(unsigned char)lit[k]) return false;
    }
    return true;
}

/* Scale value by 10^exp10 using binary exponentiation in long double (80-bit on x86_64)
   so rounding down to double/float is within <= 1 ULP across the full normal range. */
static long double im_pow10_ld(int exp10) {
    static const long double p10_pos[] = {
        1e1L, 1e2L, 1e4L, 1e8L, 1e16L, 1e32L, 1e64L, 1e128L, 1e256L, 1e512L, 1e1024L, 1e2048L, 1e4096L
    };
    long double r = 1.0L;
    unsigned e = (unsigned)(exp10 < 0 ? -exp10 : exp10);
    for (size_t bit = 0; bit < sizeof(p10_pos) / sizeof(p10_pos[0]) && e != 0; bit++, e >>= 1) {
        if (e & 1u) r *= p10_pos[bit];
    }
    return r;
}

static long double im_parse_float(const void *s, im_char_at_fn at, size_t *end_idx,
                                  bool *is_zero_out, bool *explicit_inf_out) {
    size_t i = 0;
    if (is_zero_out) *is_zero_out = false;
    if (explicit_inf_out) *explicit_inf_out = false;
    while (im_isspace_u32(at(s, i))) i++;
    bool neg = false;
    uint32_t ch = at(s, i);
    if (ch == '+' || ch == '-') {
        neg = (ch == '-');
        i++;
    }

    /* inf / infinity */
    if (im_match_ci(s, at, i, "infinity")) {
        if (end_idx) *end_idx = i + 8;
        if (explicit_inf_out) *explicit_inf_out = true;
        return neg ? -__builtin_infl() : __builtin_infl();
    }
    if (im_match_ci(s, at, i, "inf")) {
        if (end_idx) *end_idx = i + 3;
        if (explicit_inf_out) *explicit_inf_out = true;
        return neg ? -__builtin_infl() : __builtin_infl();
    }
    /* nan / nan(n-char-seq) */
    if (im_match_ci(s, at, i, "nan")) {
        i += 3;
        if (at(s, i) == '(') {
            size_t j = i + 1;
            while (at(s, j) != 0 && at(s, j) != ')') {
                uint32_t c = at(s, j);
                if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_')) {
                    break;
                }
                j++;
            }
            if (at(s, j) == ')') i = j + 1;
        }
        if (end_idx) *end_idx = i;
        long double q = __builtin_nanl("");
        return neg ? -q : q;
    }

    /* Hexadecimal float: 0x[hex][.hex][p[+-]dec] */
    if (at(s, i) == '0' && (at(s, i + 1) == 'x' || at(s, i + 1) == 'X')) {
        size_t j = i + 2;
        bool seen_dot = false;
        bool any_hex = false;
        uint64_t sig = 0;
        int sig_bits = 0;
        long exp2 = 0;
        bool sticky = false;
        for (;;) {
            uint32_t c = at(s, j);
            if (c == '.' && !seen_dot) {
                seen_dot = true;
                j++;
                continue;
            }
            int d = im_digit_val(c);
            if (d < 0 || d >= 16) break;
            any_hex = true;
            if (sig != 0 || d != 0) {
                if (sig_bits < 60) {
                    sig = (sig << 4) | (uint64_t)d;
                    sig_bits += 4;
                    if (seen_dot) exp2 -= 4;
                } else {
                    if (d != 0) sticky = true;
                    if (!seen_dot) exp2 += 4;
                }
            } else if (seen_dot) {
                exp2 -= 4;
            }
            j++;
        }
        if (any_hex) {
            if (at(s, j) == 'p' || at(s, j) == 'P') {
                size_t pe = j + 1;
                bool eneg = false;
                if (at(s, pe) == '+' || at(s, pe) == '-') {
                    eneg = (at(s, pe) == '-');
                    pe++;
                }
                long eacc = 0;
                bool any_e = false;
                while (at(s, pe) >= '0' && at(s, pe) <= '9') {
                    any_e = true;
                    if (eacc < 1000000L) eacc = eacc * 10L + (long)(at(s, pe) - '0');
                    pe++;
                }
                if (any_e) {
                    exp2 += eneg ? -eacc : eacc;
                    j = pe;
                }
            }
            if (end_idx) *end_idx = j;
            if (sig == 0) {
                if (is_zero_out) *is_zero_out = true;
                return neg ? -0.0L : 0.0L;
            }
            if (sticky) sig |= 1ULL;
            long double val = (long double)sig;
            if (exp2 > 16384L) return neg ? -__builtin_infl() : __builtin_infl();
            if (exp2 < -16500L) return neg ? -0.0L : 0.0L;
            while (exp2 > 512L) { val *= 0x1p512L; exp2 -= 512L; }
            while (exp2 < -512L) { val *= 0x1p-512L; exp2 += 512L; }
            if (exp2 > 0) val *= (long double)IM_LIBC_SYM(scalbn)(1.0, (int)exp2);
            else if (exp2 < 0) val *= (long double)IM_LIBC_SYM(scalbn)(1.0, (int)exp2);
            return neg ? -val : val;
        }
        /* No hex digits after 0x -> parse just the leading '0'. */
    }

    /* Decimal float: accumulate up to 24 significant digits in 128-bit integer
       so long double (64-bit significand) converts within <= 1 ULP. */
    bool seen_dot = false;
    bool any_digit = false;
    unsigned __int128 mant = 0;
    int mant_digits = 0;
    long exp10 = 0;
    bool round_half_up = false;
    bool sticky_dec = false;
    for (;;) {
        uint32_t c = at(s, i);
        if (c == '.' && !seen_dot) {
            seen_dot = true;
            i++;
            continue;
        }
        if (c < '0' || c > '9') break;
        any_digit = true;
        unsigned d = (unsigned)(c - '0');
        if (mant != 0 || d != 0) {
            if (mant_digits < 24) {
                mant = mant * 10u + d;
                mant_digits++;
                if (seen_dot) exp10--;
            } else {
                if (mant_digits == 24) {
                    if (d > 5u) round_half_up = true;
                    else if (d == 5u) round_half_up = true;
                    mant_digits++;
                } else if (d != 0) {
                    sticky_dec = true;
                }
                if (!seen_dot) exp10++;
            }
        } else if (seen_dot) {
            /* Leading zeros after decimal point shift the first nonzero digit's place value. */
            exp10--;
        }
        i++;
    }
    if (!any_digit) {
        if (end_idx) *end_idx = 0;
        if (is_zero_out) *is_zero_out = true;
        return 0.0L;
    }

    if (at(s, i) == 'e' || at(s, i) == 'E') {
        size_t pe = i + 1;
        bool eneg = false;
        if (at(s, pe) == '+' || at(s, pe) == '-') {
            eneg = (at(s, pe) == '-');
            pe++;
        }
        long eacc = 0;
        bool any_e = false;
        while (at(s, pe) >= '0' && at(s, pe) <= '9') {
            any_e = true;
            if (eacc < 1000000L) eacc = eacc * 10L + (long)(at(s, pe) - '0');
            pe++;
        }
        if (any_e) {
            exp10 += eneg ? -eacc : eacc;
            i = pe;
        }
    }
    if (end_idx) *end_idx = i;

    if (mant == 0) {
        if (is_zero_out) *is_zero_out = true;
        return neg ? -0.0L : 0.0L;
    }
    if (round_half_up || sticky_dec) {
        mant += 1u;
    }
    if (exp10 > 4950L) return neg ? -__builtin_infl() : __builtin_infl();
    if (exp10 < -4960L) return neg ? -0.0L : 0.0L;

    /* Convert 128-bit mantissa to long double without calling compiler-rt __floatuntixf. */
    uint64_t mant_hi = (uint64_t)(mant >> 64);
    uint64_t mant_lo = (uint64_t)mant;
    long double val = (long double)mant_hi * 0x1p64L + (long double)mant_lo;
    if (exp10 > 0) {
        val *= im_pow10_ld((int)exp10);
    } else if (exp10 < 0) {
        int ne = (int)(-exp10);
        if (ne > 4096) {
            val /= im_pow10_ld(4096);
            ne -= 4096;
        }
        val /= im_pow10_ld(ne);
    }
    return neg ? -val : val;
}

static double im_finish_double(long double ld, bool zero_in, bool explicit_inf) {
    double d = (double)ld;
    uint64_t u = im_d2u(d);
    uint64_t abs_u = u & 0x7FFFFFFFFFFFFFFFULL;
    bool d_inf = (abs_u == 0x7FF0000000000000ULL);
    bool d_zero = (abs_u == 0);
    if ((d_inf && !explicit_inf) || (d_zero && !zero_in)) {
        *IM_LIBC_SYM(_errno)() = IM_ERANGE;
    }
    return d;
}

static float im_finish_float(long double ld, bool zero_in, bool explicit_inf) {
    float f = (float)ld;
    uint32_t u = im_f2u(f);
    uint32_t abs_u = u & 0x7FFFFFFFU;
    bool f_inf = (abs_u == 0x7F800000U);
    bool f_zero = (abs_u == 0);
    if ((f_inf && !explicit_inf) || (f_zero && !zero_in)) {
        *IM_LIBC_SYM(_errno)() = IM_ERANGE;
    }
    return f;
}

static long double im_finish_ldouble(long double ld, bool zero_in, bool explicit_inf) {
    if ((__builtin_isinf(ld) && !explicit_inf) || (ld == 0.0L && !zero_in)) {
        *IM_LIBC_SYM(_errno)() = IM_ERANGE;
    }
    return ld;
}

double IM_LIBC_SYM(strtod)(const char *nptr, char **endptr) {
    size_t idx = 0;
    bool zero_in = false, explicit_inf = false;
    long double ld = im_parse_float(nptr, im_char_at_c, &idx, &zero_in, &explicit_inf);
    if (endptr) *endptr = (char *)(nptr + idx);
    if (idx == 0) return 0.0;
    return im_finish_double(ld, zero_in, explicit_inf);
}

float IM_LIBC_SYM(strtof)(const char *nptr, char **endptr) {
    size_t idx = 0;
    bool zero_in = false, explicit_inf = false;
    long double ld = im_parse_float(nptr, im_char_at_c, &idx, &zero_in, &explicit_inf);
    if (endptr) *endptr = (char *)(nptr + idx);
    if (idx == 0) return 0.0f;
    return im_finish_float(ld, zero_in, explicit_inf);
}

long double IM_LIBC_SYM(strtold)(const char *nptr, char **endptr) {
    size_t idx = 0;
    bool zero_in = false, explicit_inf = false;
    long double ld = im_parse_float(nptr, im_char_at_c, &idx, &zero_in, &explicit_inf);
    if (endptr) *endptr = (char *)(nptr + idx);
    if (idx == 0) return 0.0L;
    return im_finish_ldouble(ld, zero_in, explicit_inf);
}

double IM_LIBC_SYM(wcstod)(const wchar_t *nptr, wchar_t **endptr) {
    size_t idx = 0;
    bool zero_in = false, explicit_inf = false;
    long double ld = im_parse_float(nptr, im_char_at_w, &idx, &zero_in, &explicit_inf);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    if (idx == 0) return 0.0;
    return im_finish_double(ld, zero_in, explicit_inf);
}

float IM_LIBC_SYM(wcstof)(const wchar_t *nptr, wchar_t **endptr) {
    size_t idx = 0;
    bool zero_in = false, explicit_inf = false;
    long double ld = im_parse_float(nptr, im_char_at_w, &idx, &zero_in, &explicit_inf);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    if (idx == 0) return 0.0f;
    return im_finish_float(ld, zero_in, explicit_inf);
}

long double IM_LIBC_SYM(wcstold)(const wchar_t *nptr, wchar_t **endptr) {
    size_t idx = 0;
    bool zero_in = false, explicit_inf = false;
    long double ld = im_parse_float(nptr, im_char_at_w, &idx, &zero_in, &explicit_inf);
    if (endptr) *endptr = (wchar_t *)(nptr + idx);
    if (idx == 0) return 0.0L;
    return im_finish_ldouble(ld, zero_in, explicit_inf);
}

/* -------------------------------------------------------------------------- */
/* Formatting: vsnprintf / snprintf / vswprintf / swprintf                    */
/* -------------------------------------------------------------------------- */

typedef struct {
    char *cbuf;
    wchar_t *wbuf;
    size_t cap;
    size_t len;
} im_fmt_out;

static void im_fmt_putc(im_fmt_out *o, uint32_t c) {
    if (o->cap > 0 && o->len + 1u < o->cap) {
        if (o->cbuf) o->cbuf[o->len] = (char)c;
        if (o->wbuf) o->wbuf[o->len] = (wchar_t)c;
    }
    o->len++;
}

static void im_fmt_puts(im_fmt_out *o, const char *s, size_t n) {
    for (size_t i = 0; i < n; i++) im_fmt_putc(o, (unsigned char)s[i]);
}

static void im_fmt_pad(im_fmt_out *o, char ch, int count) {
    for (int i = 0; i < count; i++) im_fmt_putc(o, (unsigned char)ch);
}

static void im_fmt_uint(im_fmt_out *o, uint64_t val, int base, bool upper,
                        bool neg, bool plus, bool space, bool left, bool zero,
                        int width, int prec) {
    char digits[64];
    int nd = 0;
    const char *tab = upper ? "0123456789ABCDEF" : "0123456789abcdef";
    if (val == 0 && prec != 0) {
        digits[nd++] = '0';
    } else {
        while (val != 0) {
            digits[nd++] = tab[val % (unsigned)base];
            val /= (unsigned)base;
        }
    }
    int zeros = (prec > nd) ? (prec - nd) : 0;
    char sign = neg ? '-' : (plus ? '+' : (space ? ' ' : '\0'));
    int total = nd + zeros + (sign ? 1 : 0);
    int pad = (width > total) ? (width - total) : 0;
    if (!left && (!zero || prec >= 0)) im_fmt_pad(o, ' ', pad);
    if (sign) im_fmt_putc(o, (unsigned char)sign);
    if (!left && zero && prec < 0) im_fmt_pad(o, '0', pad);
    im_fmt_pad(o, '0', zeros);
    for (int i = nd - 1; i >= 0; i--) im_fmt_putc(o, (unsigned char)digits[i]);
    if (left) im_fmt_pad(o, ' ', pad);
}

/* Normalize positive finite val into [1, 10) and return decimal exponent. */
static int im_norm_dec(long double *val_io) {
    long double v = *val_io;
    int e10 = 0;
    static const int steps[] = {4096, 2048, 1024, 512, 256, 128, 64, 32, 16, 8, 4, 2, 1};
    if (v >= 10.0L) {
        for (size_t i = 0; i < sizeof(steps) / sizeof(steps[0]); i++) {
            long double p = im_pow10_ld(steps[i]);
            if (v >= p) {
                v /= p;
                e10 += steps[i];
            }
        }
    } else if (v > 0.0L && v < 1.0L) {
        for (size_t i = 0; i < sizeof(steps) / sizeof(steps[0]); i++) {
            long double p = im_pow10_ld(steps[i]);
            if (v * p < 10.0L) {
                v *= p;
                e10 -= steps[i];
            }
        }
        if (v < 1.0L) {
            v *= 10.0L;
            e10 -= 1;
        }
    }
    *val_io = v;
    return e10;
}

/* Extract up to count rounded decimal digits from m in [1, 10) using round-to-nearest-even.
   Returns true if rounding carried out (so exponent increments by 1 and digits become 1000...). */
static bool im_extract_sig_digits(long double m, int count, char *digits) {
    int cap = count > 24 ? 24 : count;
    for (int i = 0; i < cap; i++) {
        int d = (int)m;
        if (d < 0) d = 0;
        if (d > 9) d = 9;
        digits[i] = (char)('0' + d);
        m = (m - (long double)d) * 10.0L;
    }
    for (int i = cap; i < count; i++) digits[i] = '0';
    bool round_up = false;
    if (count <= 24 && count > 0) {
        int last = digits[count - 1] - '0';
        if (m > 5.0L || (m == 5.0L && (last & 1) != 0)) {
            round_up = true;
        }
    }
    if (round_up) {
        for (int i = count - 1; i >= 0; i--) {
            if (digits[i] < '9') {
                digits[i]++;
                return false;
            }
            digits[i] = '0';
        }
        digits[0] = '1';
        return true;
    }
    return false;
}

static void im_fmt_float(im_fmt_out *o, long double val, char spec,
                         bool plus, bool space, bool left, bool zero, bool alt,
                         int width, int prec) {
    bool upper = (spec == 'F' || spec == 'E' || spec == 'G');
    char kind = (spec == 'F' || spec == 'f') ? 'f' : ((spec == 'E' || spec == 'e') ? 'e' : 'g');
    bool neg = __builtin_signbit(val) != 0;
    if (__builtin_isnan(val) || __builtin_isinf(val)) {
        const char *s = __builtin_isnan(val) ? (upper ? "NAN" : "nan") : (upper ? "INF" : "inf");
        char sign = neg ? '-' : (plus ? '+' : (space ? ' ' : '\0'));
        int total = 3 + (sign ? 1 : 0);
        int pad = width > total ? width - total : 0;
        if (!left) im_fmt_pad(o, ' ', pad);
        if (sign) im_fmt_putc(o, (unsigned char)sign);
        im_fmt_puts(o, s, 3);
        if (left) im_fmt_pad(o, ' ', pad);
        return;
    }
    if (neg) val = -val;
    if (prec < 0) prec = 6;
    bool strip_trailing = false;
    int e10 = 0;
    long double m = val;
    if (val != 0.0L) {
        e10 = im_norm_dec(&m);
    }

    if (kind == 'g') {
        int p = prec == 0 ? 1 : prec;
        int e_check = e10;
        if (val != 0.0L) {
            char probe[32];
            int pc = p < 30 ? p : 30;
            if (im_extract_sig_digits(m, pc, probe)) e_check++;
        }
        if (e_check < -4 || e_check >= p) {
            kind = 'e';
            prec = p - 1;
        } else {
            kind = 'f';
            prec = p - 1 - e_check;
            if (prec < 0) prec = 0;
        }
        strip_trailing = !alt;
    }

    char sign = neg ? '-' : (plus ? '+' : (space ? ' ' : '\0'));
    char sig_buf[64];

    if (kind == 'e') {
        int want = prec + 1;
        int cap = want < 40 ? want : 40;
        if (val == 0.0L) {
            for (int i = 0; i < cap; i++) sig_buf[i] = '0';
        } else if (im_extract_sig_digits(m, cap, sig_buf)) {
            e10++;
        }
        int frac_len = prec;
        if (strip_trailing) {
            while (frac_len > 0 && (frac_len >= cap || sig_buf[frac_len] == '0')) frac_len--;
        }
        char ebuf[16];
        int ne = 0;
        int ae = e10 < 0 ? -e10 : e10;
        while (ae > 0 || ne < 2) { ebuf[ne++] = (char)('0' + (ae % 10)); ae /= 10; }
        int body_len = 1 + ((frac_len > 0 || alt) ? 1 + frac_len : 0) + 2 + ne;
        int total = body_len + (sign ? 1 : 0);
        int pad = width > total ? width - total : 0;
        if (!left && !zero) im_fmt_pad(o, ' ', pad);
        if (sign) im_fmt_putc(o, (unsigned char)sign);
        if (!left && zero) im_fmt_pad(o, '0', pad);
        im_fmt_putc(o, (unsigned char)sig_buf[0]);
        if (frac_len > 0 || alt) {
            im_fmt_putc(o, '.');
            for (int k = 1; k <= frac_len; k++) {
                im_fmt_putc(o, (unsigned char)(k < cap ? sig_buf[k] : '0'));
            }
        }
        im_fmt_putc(o, (unsigned char)(upper ? 'E' : 'e'));
        im_fmt_putc(o, (unsigned char)(e10 < 0 ? '-' : '+'));
        for (int k = ne - 1; k >= 0; k--) im_fmt_putc(o, (unsigned char)ebuf[k]);
        if (left) im_fmt_pad(o, ' ', pad);
        return;
    }

    /* Fixed-point %f/%F for any finite magnitude (never switches to %e). */
    int int_digits = (val == 0.0L || e10 < 0) ? 1 : (e10 + 1);
    int total_sig = (val == 0.0L) ? 0 : (e10 + 1 + prec);
    int cap = total_sig > 0 ? (total_sig < 40 ? total_sig : 40) : 0;
    bool carried = false;
    if (val != 0.0L) {
        if (total_sig > 0) {
            carried = im_extract_sig_digits(m, cap, sig_buf);
            if (carried) {
                e10++;
                if (e10 >= 0) int_digits = e10 + 1;
            }
        } else if (total_sig == 0) {
            /* Rounding at 10^(-prec) when value is just below 10^(-prec), e.g. 0.5 -> 0 or 1. */
            if (m > 5.0L) {
                sig_buf[0] = '1';
                cap = 1;
                e10++;
                if (e10 >= 0) int_digits = e10 + 1;
            } else {
                val = 0.0L;
            }
        } else {
            val = 0.0L;
        }
    }

    /* Helper lambda-style digit lookup at decimal place 10^p (p=0 is units, p=-1 is tenths). */
    int frac_len = prec;
    if (strip_trailing) {
        while (frac_len > 0) {
            int pos_idx = e10 - (-frac_len);
            char d = (val != 0.0L && pos_idx >= 0 && pos_idx < cap) ? sig_buf[pos_idx] : '0';
            if (d != '0') break;
            frac_len--;
        }
    }
    int body_len = int_digits + ((frac_len > 0 || alt) ? 1 + frac_len : 0);
    int total = body_len + (sign ? 1 : 0);
    int pad = width > total ? width - total : 0;
    if (!left && !zero) im_fmt_pad(o, ' ', pad);
    if (sign) im_fmt_putc(o, (unsigned char)sign);
    if (!left && zero) im_fmt_pad(o, '0', pad);
    for (int p = int_digits - 1; p >= 0; p--) {
        int pos_idx = e10 - p;
        char d = (val != 0.0L && pos_idx >= 0 && pos_idx < cap) ? sig_buf[pos_idx] : '0';
        im_fmt_putc(o, (unsigned char)d);
    }
    if (frac_len > 0 || alt) {
        im_fmt_putc(o, '.');
        for (int f = 1; f <= frac_len; f++) {
            int pos_idx = e10 + f;
            char d = (val != 0.0L && pos_idx >= 0 && pos_idx < cap) ? sig_buf[pos_idx] : '0';
            im_fmt_putc(o, (unsigned char)d);
        }
    }
    if (left) im_fmt_pad(o, ' ', pad);
}

static int im_vformat(im_fmt_out *o, const void *fmt, im_char_at_fn at, va_list ap) {
    size_t i = 0;
    for (;;) {
        uint32_t c = at(fmt, i++);
        if (c == 0) break;
        if (c != '%') {
            im_fmt_putc(o, c);
            continue;
        }
        bool left = false, plus = false, space = false, zero = false, alt = false;
        for (;;) {
            uint32_t f = at(fmt, i);
            if (f == '-') { left = true; i++; }
            else if (f == '+') { plus = true; i++; }
            else if (f == ' ') { space = true; i++; }
            else if (f == '0') { zero = true; i++; }
            else if (f == '#') { alt = true; i++; }
            else break;
        }
        int width = 0;
        if (at(fmt, i) == '*') {
            width = va_arg(ap, int);
            if (width < 0) { left = true; width = -width; }
            i++;
        } else {
            while (at(fmt, i) >= '0' && at(fmt, i) <= '9') {
                width = width * 10 + (int)(at(fmt, i) - '0');
                i++;
            }
        }
        int prec = -1;
        if (at(fmt, i) == '.') {
            i++;
            prec = 0;
            if (at(fmt, i) == '*') {
                prec = va_arg(ap, int);
                i++;
            } else {
                while (at(fmt, i) >= '0' && at(fmt, i) <= '9') {
                    prec = prec * 10 + (int)(at(fmt, i) - '0');
                    i++;
                }
            }
        }
        int len_mod = 0; /* 1=l, 2=ll, 3=z, 4=L */
        if (at(fmt, i) == 'l') {
            i++;
            if (at(fmt, i) == 'l') { len_mod = 2; i++; }
            else len_mod = 1;
        } else if (at(fmt, i) == 'z') {
            len_mod = 3; i++;
        } else if (at(fmt, i) == 'L') {
            len_mod = 4; i++;
        } else if (at(fmt, i) == 'h') {
            i++;
            if (at(fmt, i) == 'h') i++;
        }
        uint32_t spec = at(fmt, i++);
        if (spec == 0) break;
        switch (spec) {
            case '%':
                im_fmt_putc(o, '%');
                break;
            case 'c': {
                int ch = va_arg(ap, int);
                uint32_t out_ch = (len_mod == 1) ? (uint32_t)(wchar_t)ch : (uint32_t)(unsigned char)ch;
                int pad = width > 1 ? width - 1 : 0;
                if (!left) im_fmt_pad(o, ' ', pad);
                im_fmt_putc(o, out_ch);
                if (left) im_fmt_pad(o, ' ', pad);
                break;
            }
            case 's': {
                if (len_mod == 1) {
                    const wchar_t *ws = va_arg(ap, const wchar_t *);
                    if (!ws) ws = L"(null)";
                    size_t slen = (prec >= 0) ? IM_LIBC_SYM(wcsnlen)(ws, (size_t)prec) : IM_LIBC_SYM(wcslen)(ws);
                    int pad = width > (int)slen ? width - (int)slen : 0;
                    if (!left) im_fmt_pad(o, ' ', pad);
                    for (size_t k = 0; k < slen; k++) im_fmt_putc(o, (uint32_t)ws[k]);
                    if (left) im_fmt_pad(o, ' ', pad);
                } else {
                    const char *s = va_arg(ap, const char *);
                    if (!s) s = "(null)";
                    size_t slen = (prec >= 0) ? IM_LIBC_SYM(strnlen)(s, (size_t)prec) : IM_LIBC_SYM(strlen)(s);
                    int pad = width > (int)slen ? width - (int)slen : 0;
                    if (!left) im_fmt_pad(o, ' ', pad);
                    im_fmt_puts(o, s, slen);
                    if (left) im_fmt_pad(o, ' ', pad);
                }
                break;
            }
            case 'd':
            case 'i': {
                int64_t v = (len_mod == 2) ? (int64_t)va_arg(ap, long long)
                          : (len_mod == 1) ? (int64_t)va_arg(ap, long)
                          : (len_mod == 3) ? (int64_t)va_arg(ap, ptrdiff_t)
                          : (int64_t)va_arg(ap, int);
                bool neg = v < 0;
                uint64_t mag = neg ? (0ULL - (uint64_t)v) : (uint64_t)v;
                im_fmt_uint(o, mag, 10, false, neg, plus, space, left, zero, width, prec);
                break;
            }
            case 'u':
            case 'x':
            case 'X':
            case 'o': {
                uint64_t v = (len_mod == 2) ? (uint64_t)va_arg(ap, unsigned long long)
                           : (len_mod == 1) ? (uint64_t)va_arg(ap, unsigned long)
                           : (len_mod == 3) ? (uint64_t)va_arg(ap, size_t)
                           : (uint64_t)va_arg(ap, unsigned int);
                int base = (spec == 'o') ? 8 : (spec == 'u' ? 10 : 16);
                im_fmt_uint(o, v, base, spec == 'X', false, false, false, left, zero, width, prec);
                break;
            }
            case 'p': {
                uintptr_t p = (uintptr_t)va_arg(ap, void *);
                im_fmt_puts(o, "0x", 2);
                im_fmt_uint(o, (uint64_t)p, 16, false, false, false, false, false, false, 0, -1);
                break;
            }
            case 'f':
            case 'F':
            case 'e':
            case 'E':
            case 'g':
            case 'G': {
                long double v = (len_mod == 4) ? va_arg(ap, long double) : (long double)va_arg(ap, double);
                im_fmt_float(o, v, (char)spec, plus, space, left, zero, alt, width, prec);
                break;
            }
            default:
                im_fmt_putc(o, '%');
                im_fmt_putc(o, spec);
                break;
        }
    }
    if (o->cap > 0) {
        size_t term = o->len < o->cap ? o->len : o->cap - 1u;
        if (o->cbuf) o->cbuf[term] = '\0';
        if (o->wbuf) o->wbuf[term] = (wchar_t)0;
    }
    return (int)o->len;
}

int IM_LIBC_SYM(vsnprintf)(char *buf, size_t size, const char *fmt, va_list ap) {
    im_fmt_out o = {buf, NULL, size, 0};
    return im_vformat(&o, fmt, im_char_at_c, ap);
}

int IM_LIBC_SYM(snprintf)(char *buf, size_t size, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = IM_LIBC_SYM(vsnprintf)(buf, size, fmt, ap);
    va_end(ap);
    return n;
}

int IM_LIBC_SYM(vswprintf)(wchar_t *buf, size_t size, const wchar_t *fmt, va_list ap) {
    im_fmt_out o = {NULL, buf, size, 0};
    int n = im_vformat(&o, fmt, im_char_at_w, ap);
    /* C standard vswprintf returns -1 if output was truncated. */
    if (size == 0 || (size_t)n >= size) return -1;
    return n;
}

int IM_LIBC_SYM(swprintf)(wchar_t *buf, size_t size, const wchar_t *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = IM_LIBC_SYM(vswprintf)(buf, size, fmt, ap);
    va_end(ap);
    return n;
}
