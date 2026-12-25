/* Impossible SDK: the words of a calendar, read from Windows (Tier 1). WinUI asks Windows.Globalization for them. The kernel has
   the same ones, and tests/data/calendar_names.json holds the two against each other. */
#include <impossible/calendar.h>
#include <impossible/text.h>
#include "calendar_text.h"
#include "calendar_read.h"

/* Of winnls.h, which not every header set has. */
#define INFO_FIRST_WEEKDAY 0x100Cu
#define INFO_CALENDAR 0x1009u
#define INFO_DIGITS 0x13u
#define INFO_DIGIT_USE 0x1014u
#define INFO_LANGUAGE 0x59u
#define INFO_DAY 0x2Au            /* Monday to Sunday */
#define INFO_DAY_SHORTEST 0x60u
#define INFO_LONG_DATE 0x20u
#define INFO_MONTH 0x38u
#define INFO_MONTH_SHORT 0x44u
#define INFO_YEAR_MONTH 0x1006u
#define INFO_IN_DATE 0x10000000u
#define OF_ERA 4u
#define OF_LONG_DATE 6u
#define OF_MONTH 0x15u
#define OF_MONTH_SHORT 0x22u
#define OF_YEAR_MONTH 0x2Fu

typedef int(WINAPI *locale_function)(LPCWSTR, LCTYPE, LPWSTR, int);
typedef int(WINAPI *calendar_function)(LPCWSTR, CALID, LPCWSTR, CALTYPE, LPWSTR, int, LPDWORD);

static int real_locale(void *user, LPCWSTR locale, LCTYPE what, LPWSTR out, int cap) {
    (void)user;
    HMODULE kernel = LoadLibraryW(L"kernel32.dll");
    locale_function function = kernel ? (locale_function)(void *)GetProcAddress(kernel, "GetLocaleInfoEx") : NULL;
    return function ? function(locale, what, out, cap) : 0;
}

static int real_calendar(void *user, LPCWSTR locale, CALID calendar, CALTYPE what, LPWSTR out, int cap) {
    (void)user;
    HMODULE kernel = LoadLibraryW(L"kernel32.dll");
    calendar_function function = kernel ? (calendar_function)(void *)GetProcAddress(kernel, "GetCalendarInfoEx") : NULL;
    return function ? function(locale, calendar, NULL, what, out, cap, NULL) : 0;
}

/* The numbers that Windows has for the calendars, in the order of im_calendar. */
static const CALID ids[IM_CALENDAR_COUNT] = {1, 13, 3, 5, 4, 7, 8, 6, 23, 22, 15};

typedef struct {
    const im_win_calendar_ops *ops;
    im_calendar_names *names;
    const wchar_t *locale;
    CALID calendar; /* 0: the names of the locale itself, which are Gregorian */
} source;

/* One text of Windows, without the marks for the direction of text that some have. */
static bool ask(const source *from, bool of_calendar, unsigned what, wchar_t *out, int cap) {
    out[0] = 0;
    int n = of_calendar ? from->ops->calendar(from->ops->user, from->locale, from->calendar, what, out, cap) : from->ops->locale(from->ops->user, from->locale, what, out, cap);
    if (n <= 1 || n > cap) return false;
    out[cap - 1] = 0;
    int to = 0;
    for (int i = 0; out[i]; i++)
        if (out[i] != 0x200E && out[i] != 0x200F) out[to++] = out[i];
    out[to] = 0;
    return to != 0;
}

static bool set(const source *from, int name, const wchar_t *text) {
    char *utf8 = im_utf8(text);
    bool done = utf8 && im_calendar_names_set(from->names, name, utf8, im_length(utf8));
    im_free(utf8);
    return done;
}

/* Take one text. The first of the two questions that Windows answers is the one. */
static bool take(const source *from, bool of_calendar, unsigned what, unsigned other, int name) {
    wchar_t text[256];
    return (ask(from, of_calendar, what, text, 256) || (other && ask(from, of_calendar, other, text, 256))) && set(from, name, text);
}

static void take_months(const source *from, bool of_calendar) {
    const unsigned full = of_calendar ? OF_MONTH : INFO_MONTH, brief = of_calendar ? OF_MONTH_SHORT : INFO_MONTH_SHORT;
    for (unsigned i = 0; i < (from->names->calendar == IM_CALENDAR_HEBREW ? 13u : 12u); i++) {
        take(from, of_calendar, full + i, 0, IM_CALENDAR_MONTH_ALONE + (int)i);
        take(from, of_calendar, (full + i) | INFO_IN_DATE, full + i, IM_CALENDAR_MONTH_IN_DATE + (int)i);
        take(from, of_calendar, (brief + i) | INFO_IN_DATE, brief + i, IM_CALENDAR_MONTH_SHORT + (int)i);
    }
}

/* Chinese counts its months in a date and names them only alone. */
static void count_months(const source *from) {
    for (int i = 0; i < 12; i++) {
        wchar_t text[4] = {(wchar_t)(i < 9 ? L'1' + i : L'1'), (wchar_t)(i < 9 ? 0x6708 : L'0' + i - 9), (wchar_t)(i < 9 ? 0 : 0x6708), 0};
        set(from, IM_CALENDAR_MONTH_IN_DATE + i, text);
        set(from, IM_CALENDAR_MONTH_SHORT + i, text);
    }
}

static void take_digits(const source *from) {
    wchar_t use[8], digits[32];
    if (!ask(from, false, INFO_DIGIT_USE, use, 8) || use[0] == L'1' || !ask(from, false, INFO_DIGITS, digits, 32)) return;
    char *utf8 = im_utf8(digits), found[10][5] = {{0}};
    int count = 0;
    bool good = utf8 != NULL;
    for (size_t i = 0; good && utf8[i];) {
        unsigned char lead = (unsigned char)utf8[i];
        int size = lead < 0x80 ? 1 : lead < 0xE0 ? 2 : lead < 0xF0 ? 3 : 4;
        good = count < 10;
        for (int k = 0; good && k < size; k++) found[count][k] = utf8[i + (size_t)k];
        i += (size_t)size;
        count++;
    }
    if (good && count == 10)
        for (int i = 0; i < 10; i++)
            for (int k = 0; k < 5; k++) from->names->digits[i][k] = found[i][k];
    im_free(utf8);
}

static void take_weekdays(const source *from) {
    for (unsigned i = 0; i < 7; i++) {
        const int day = (int)(i + 1) % 7;
        take(from, false, INFO_DAY_SHORTEST + i, 0, IM_CALENDAR_WEEKDAY_SHORT + day);
        take(from, false, INFO_DAY + i, 0, IM_CALENDAR_WEEKDAY + day);
    }
}

bool im_win_calendar_names_read(const im_win_calendar_ops *ops, im_calendar_names *names, const char *locale, int calendar) {
    static const im_win_calendar_ops real = {real_locale, real_calendar, NULL};
    if (!names) return false;
    im_calendar_names_default(names, calendar < 0 ? IM_CALENDAR_GREGORIAN : (im_calendar)calendar);
    if (calendar >= IM_CALENDAR_COUNT) return false;
    wchar_t *wide = locale ? im_wide(locale) : NULL, text[256];
    if (locale && (!wide || !wide[0])) {
        im_free(wide);
        return false;
    }
    source from = {ops ? ops : &real, names, wide, 0};
    if (!ask(&from, false, INFO_FIRST_WEEKDAY, text, 256) || text[0] < L'0' || text[0] > L'6') {
        im_free(wide);
        return false;
    }
    const int first = (text[0] - L'0' + 1) % 7; /* Windows counts from Monday. */
    if (calendar < 0) {
        CALID id = 0;
        calendar = IM_CALENDAR_GREGORIAN;
        if (ask(&from, false, INFO_CALENDAR, text, 256))
            for (int i = 0; text[i] >= L'0' && text[i] <= L'9' && id < 1000; i++) id = id * 10 + (CALID)(text[i] - L'0');
        for (int i = 0; i < IM_CALENDAR_COUNT; i++)
            if (ids[i] == id) calendar = i;
        im_calendar_names_default(names, (im_calendar)calendar);
    }
    names->first_weekday = first;
    take_digits(&from);
    const bool chinese = ask(&from, false, INFO_LANGUAGE, text, 256) && text[0] == L'z' && text[1] == L'h';
    if (calendar == IM_CALENDAR_CHINESE_LUNAR) { /* Windows has no names for it: it is written with its numbers, everywhere. */
        take_weekdays(&from);
        im_free(wide);
        return true;
    }
    /* The names of the calendar in this language, or in the one that it comes from, which then has the days of the week too. Those which count the months of the Gregorian
       calendar have the names of the language itself. */
    static const wchar_t *const home[IM_CALENDAR_COUNT] = {
        [IM_CALENDAR_JAPANESE] = L"ja-JP", [IM_CALENDAR_HEBREW] = L"he-IL", [IM_CALENDAR_HIJRI] = L"ar-SA", [IM_CALENDAR_UM_AL_QURA] = L"ar-SA", [IM_CALENDAR_PERSIAN] = L"fa-IR"};
    from.calendar = ids[calendar];
    bool own = calendar != IM_CALENDAR_GREGORIAN && ask(&from, true, OF_YEAR_MONTH, text, 256);
    if (!own && home[calendar]) {
        from.locale = home[calendar];
        own = ask(&from, true, OF_YEAR_MONTH, text, 256);
    }
    take_weekdays(&from);
    if (own) {
        take_months(&from, true);
        take(&from, true, OF_YEAR_MONTH, 0, IM_CALENDAR_PATTERN_MONTH);
        take(&from, true, OF_LONG_DATE, 0, IM_CALENDAR_PATTERN_DATE);
        if (calendar != IM_CALENDAR_JAPANESE) take(&from, true, OF_ERA, 0, IM_CALENDAR_ERA);
        if (calendar == IM_CALENDAR_HEBREW)
            for (int kind = 0; kind <= IM_CALENDAR_MONTH_SHORT; kind += IM_CALENDAR_MONTH_IN_DATE) { /* Windows calls Adar I and the Adar of a common year alike. */
                char adar[IM_CALENDAR_NAME_MAX];
                const char *name = im_calendar_names_get(names, kind + 5);
                const size_t n = im_length(name);
                if (!names->at[kind + 5] || n + 3 >= sizeof(adar)) continue;
                for (size_t i = 0; i < n; i++) adar[i] = name[i];
                adar[n] = ' ';
                adar[n + 1] = (char)0xD7; /* alef */
                adar[n + 2] = (char)0x90;
                im_calendar_names_set(names, kind + IM_CALENDAR_MONTH_LEAP, adar, n + 3);
            }
    } else if (!home[calendar]) {
        take_months(&from, false);
        take(&from, false, INFO_YEAR_MONTH, 0, IM_CALENDAR_PATTERN_MONTH);
        take(&from, false, INFO_LONG_DATE, 0, IM_CALENDAR_PATTERN_DATE);
        if (chinese) count_months(&from);
    }
    im_free(wide);
    return true;
}

bool im_calendar_names_read(im_calendar_names *names, const char *locale, int calendar) {
    return im_win_calendar_names_read(NULL, names, locale, calendar);
}
