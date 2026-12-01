/* C string and wide-string routines for the C++ runtime.
   Compiled with -fno-builtin; no <windows.h> and no C runtime. */
#include "im_libc.h"
#include <impossible/base.h>

void *IM_LIBC_SYM(memchr)(const void *s, int c, size_t n) {
    const unsigned char *p = (const unsigned char *)s;
    unsigned char target = (unsigned char)c;
    for (size_t i = 0; i < n; i++) {
        if (p[i] == target) return (void *)(p + i);
    }
    return NULL;
}

size_t IM_LIBC_SYM(strlen)(const char *s) {
    size_t n = 0;
    while (s[n] != '\0') n++;
    return n;
}

size_t IM_LIBC_SYM(strnlen)(const char *s, size_t maxlen) {
    size_t n = 0;
    while (n < maxlen && s[n] != '\0') n++;
    return n;
}

int IM_LIBC_SYM(strcmp)(const char *a, const char *b) {
    const unsigned char *x = (const unsigned char *)a;
    const unsigned char *y = (const unsigned char *)b;
    while (*x != '\0' && *x == *y) {
        x++;
        y++;
    }
    return (int)*x - (int)*y;
}

int IM_LIBC_SYM(strncmp)(const char *a, const char *b, size_t n) {
    const unsigned char *x = (const unsigned char *)a;
    const unsigned char *y = (const unsigned char *)b;
    for (size_t i = 0; i < n; i++) {
        if (x[i] != y[i] || x[i] == '\0') {
            return (int)x[i] - (int)y[i];
        }
    }
    return 0;
}

char *IM_LIBC_SYM(strcpy)(char *dst, const char *src) {
    char *out = dst;
    while ((*dst++ = *src++) != '\0') {}
    return out;
}

char *IM_LIBC_SYM(strncpy)(char *dst, const char *src, size_t n) {
    size_t i = 0;
    for (; i < n && src[i] != '\0'; i++) dst[i] = src[i];
    for (; i < n; i++) dst[i] = '\0';
    return dst;
}

char *IM_LIBC_SYM(strchr)(const char *s, int c) {
    char target = (char)c;
    for (;;) {
        if (*s == target) return (char *)s;
        if (*s == '\0') return NULL;
        s++;
    }
}

char *IM_LIBC_SYM(strrchr)(const char *s, int c) {
    char target = (char)c;
    const char *last = NULL;
    for (;;) {
        if (*s == target) last = s;
        if (*s == '\0') return (char *)last;
        s++;
    }
}

static int im_sys_nerr_val = 43;

int *IM_LIBC_SYM(__sys_nerr)(void) {
    return &im_sys_nerr_val;
}

static const char *im_err_text(int errnum) {
    switch (errnum) {
        case 0: return "No error";
        case 1: return "Operation not permitted";
        case 2: return "No such file or directory";
        case 11: return "Resource temporarily unavailable";
        case 12: return "Not enough space";
        case 13: return "Permission denied";
        case 14: return "Bad address";
        case 16: return "Resource device";
        case 17: return "File exists";
        case 22: return "Invalid argument";
        case 33: return "Domain error";
        case 34: return "Result too large";
        case 36: return "Resource deadlock avoided";
        case 38: return "Filename too long";
        case 40: return "Function not implemented";
        case 42: return "Illegal byte sequence";
        default: return "Unknown error";
    }
}

int IM_LIBC_SYM(strerror_s)(char *buf, size_t bufsz, int errnum) {
    if (!buf || bufsz == 0) return IM_EINVAL;
    const char *msg = im_err_text(errnum);
    size_t len = IM_LIBC_SYM(strlen)(msg);
    if (len >= bufsz) len = bufsz - 1u;
    if (len > 0) memcpy(buf, msg, len);
    buf[len] = '\0';
    return 0;
}

size_t IM_LIBC_SYM(wcslen)(const wchar_t *s) {
    size_t n = 0;
    while (s[n] != (wchar_t)0) n++;
    return n;
}

size_t IM_LIBC_SYM(wcsnlen)(const wchar_t *s, size_t maxlen) {
    size_t n = 0;
    while (n < maxlen && s[n] != (wchar_t)0) n++;
    return n;
}

int IM_LIBC_SYM(wcscmp)(const wchar_t *a, const wchar_t *b) {
    while (*a != (wchar_t)0 && *a == *b) {
        a++;
        b++;
    }
    return (*a < *b) ? -1 : (*a > *b ? 1 : 0);
}

int IM_LIBC_SYM(wcsncmp)(const wchar_t *a, const wchar_t *b, size_t n) {
    for (size_t i = 0; i < n; i++) {
        if (a[i] != b[i] || a[i] == (wchar_t)0) {
            return (a[i] < b[i]) ? -1 : (a[i] > b[i] ? 1 : 0);
        }
    }
    return 0;
}

wchar_t *IM_LIBC_SYM(wcscpy)(wchar_t *dst, const wchar_t *src) {
    wchar_t *out = dst;
    while ((*dst++ = *src++) != (wchar_t)0) {}
    return out;
}

wchar_t *IM_LIBC_SYM(wcsncpy)(wchar_t *dst, const wchar_t *src, size_t n) {
    size_t i = 0;
    for (; i < n && src[i] != (wchar_t)0; i++) dst[i] = src[i];
    for (; i < n; i++) dst[i] = (wchar_t)0;
    return dst;
}

wchar_t *IM_LIBC_SYM(wmemchr)(const wchar_t *s, wchar_t c, size_t n) {
    for (size_t i = 0; i < n; i++) {
        if (s[i] == c) return (wchar_t *)(s + i);
    }
    return NULL;
}

int IM_LIBC_SYM(wmemcmp)(const wchar_t *a, const wchar_t *b, size_t n) {
    for (size_t i = 0; i < n; i++) {
        if (a[i] != b[i]) return (a[i] < b[i]) ? -1 : 1;
    }
    return 0;
}

wchar_t *IM_LIBC_SYM(wmemcpy)(wchar_t *dst, const wchar_t *src, size_t n) {
    if (n > 0) memcpy(dst, src, n * sizeof(wchar_t));
    return dst;
}

wchar_t *IM_LIBC_SYM(wmemmove)(wchar_t *dst, const wchar_t *src, size_t n) {
    if (n > 0) memmove(dst, src, n * sizeof(wchar_t));
    return dst;
}

wchar_t *IM_LIBC_SYM(wmemset)(wchar_t *dst, wchar_t c, size_t n) {
    for (size_t i = 0; i < n; i++) dst[i] = c;
    return dst;
}
