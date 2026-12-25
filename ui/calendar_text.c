/* Impossible UI: the words of a calendar. The patterns are those of Windows' own locales, which WinUI's CalendarView shows too. */
#include "calendar_text.h"
#include "unicode.h"

typedef struct { char *to; size_t cap, len; bool full; } writer;

/* Whole letters only: once one does not fit, none after it is written. */
static void put(writer *w, const char *text, size_t len) {
    for (size_t i = 0; i < len;) {
        unsigned char lead = (unsigned char)text[i];
        size_t size = lead < 0x80 ? 1 : lead < 0xE0 ? 2 : lead < 0xF0 ? 3 : 4;
        if (size > len - i) size = len - i;
        if (!w->full && w->len + size < w->cap)
            for (size_t k = 0; k < size; k++) w->to[w->len + k] = text[i + k];
        else if (!w->full) {
            w->full = true;
            if (w->cap) w->to[w->len] = 0;
        }
        w->len += size;
        i += size;
    }
}

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

static void word(writer *w, const char *text) { put(w, text, length(text)); }

static size_t finish(writer *w) {
    if (!w->full && w->cap) w->to[w->len] = 0;
    return w->len;
}

/* ---- the names ---- */
static const char *const solar[] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};
static const char *const solar_short[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
static const char *const hebrew[] = {"Tishri", "Heshvan", "Kislev", "Tevet", "Shevat", "Adar", "Adar II", "Nisan", "Iyar", "Sivan", "Tammuz", "Av", "Elul", "Adar I"};
static const char *const hijri[] = {"Muharram", "Safar", "Rabi I", "Rabi II", "Jumada I", "Jumada II", "Rajab", "Shaban", "Ramadan", "Shawwal", "Dhul-Qadah", "Dhul-Hijjah"};
static const char *const persian[] = {"Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar", "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand"};
static const char *const weekdays[] = {"Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"};
static const char *const weekdays_short[] = {"Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"};
static const char *const eras[] = {"明治", "大正", "昭和", "平成", "令和"};

static const char *const words[] = {"{0}, today", "Previous", "Next", "Days chosen: {0}", "Not available: {0}"};

static const char *english(im_calendar calendar, int name) {
    if (name >= IM_CALENDAR_WORD_TODAY) return words[name - IM_CALENDAR_WORD_TODAY];
    if (name < IM_CALENDAR_WEEKDAY_SHORT) {
        int month = name % IM_CALENDAR_MONTH_IN_DATE;
        if (calendar == IM_CALENDAR_CHINESE_LUNAR) return month == IM_CALENDAR_MONTH_LEAP ? "闰" : ""; /* The number and 月, by im_calendar_write. */
        if (calendar == IM_CALENDAR_HEBREW) return hebrew[month];
        if (month > 11) return "";
        if (calendar == IM_CALENDAR_HIJRI || calendar == IM_CALENDAR_UM_AL_QURA) return hijri[month];
        if (calendar == IM_CALENDAR_PERSIAN) return persian[month];
        return name >= IM_CALENDAR_MONTH_SHORT ? solar_short[month] : solar[month];
    }
    if (name < IM_CALENDAR_WEEKDAY) return weekdays_short[name - IM_CALENDAR_WEEKDAY_SHORT];
    if (name < IM_CALENDAR_ERA) return weekdays[name - IM_CALENDAR_WEEKDAY];
    if (name < IM_CALENDAR_PATTERN_MONTH) return calendar == IM_CALENDAR_JAPANESE ? eras[name - IM_CALENDAR_ERA] : "";
    if (calendar == IM_CALENDAR_JAPANESE) return name == IM_CALENDAR_PATTERN_MONTH ? "ggy'年'M'月'" : "ggy'年'M'月'd'日'";
    if (calendar == IM_CALENDAR_CHINESE_LUNAR) return name == IM_CALENDAR_PATTERN_MONTH ? "yyyy'年'M'月'" : "yyyy'年'M'月'd'日'";
    if (calendar == IM_CALENDAR_HEBREW) return name == IM_CALENDAR_PATTERN_MONTH ? "MMMM yyyy" : "d MMMM yyyy";
    return name == IM_CALENDAR_PATTERN_MONTH ? "MMMM yyyy" : "MMMM d, yyyy";
}

void im_calendar_names_default(im_calendar_names *names, im_calendar calendar) {
    if (!names) return;
    names->calendar = (unsigned)calendar < IM_CALENDAR_COUNT ? calendar : IM_CALENDAR_GREGORIAN;
    names->first_weekday = 0;
    for (int i = 0; i < 10; i++) {
        names->digits[i][0] = (char)('0' + i);
        names->digits[i][1] = 0;
    }
    for (int i = 0; i < IM_CALENDAR_NAME_COUNT; i++) names->at[i] = 0;
    names->text[0] = 0;
    names->used = 1;
}

const char *im_calendar_names_get(const im_calendar_names *names, int name) {
    if (name < 0 || name >= IM_CALENDAR_NAME_COUNT) return "";
    if (names && names->at[name]) return &names->text[names->at[name]];
    return english(names ? names->calendar : IM_CALENDAR_GREGORIAN, name);
}

bool im_calendar_names_rtl(const im_calendar_names *names) {
    const char *s = im_calendar_names_get(names, IM_CALENDAR_MONTH_ALONE);
    while (*s) {
        const unsigned char lead = (unsigned char)*s++;
        const int more = lead < 0xC0 ? 0 : lead < 0xE0 ? 1 : lead < 0xF0 ? 2 : 3;
        uint32_t letter = more ? lead & (0x3Fu >> more) : lead;
        for (int i = 0; i < more && *s; i++) letter = letter << 6 | ((unsigned char)*s++ & 0x3Fu);
        const im_bidi_class way = im_unicode_bidi_class(letter);
        if (way == IM_BIDI_L) return false;
        if (way == IM_BIDI_R || way == IM_BIDI_AL) return true;
    }
    return false;
}

static bool good(const char *s, size_t len) {
    for (size_t i = 0; i < len;) {
        unsigned char a = (unsigned char)s[i];
        size_t more = a < 0x80 ? 0 : a >= 0xC2 && a < 0xE0 ? 1 : a >= 0xE0 && a < 0xF0 ? 2 : a >= 0xF0 && a < 0xF5 ? 3 : 9;
        if (more > 3 || more >= len - i || a < 0x20) return false;
        for (size_t k = 1; k <= more; k++)
            if (((unsigned char)s[i + k] & 0xC0) != 0x80) return false;
        unsigned char b = more ? (unsigned char)s[i + 1] : 0;
        if ((a == 0xE0 && b < 0xA0) || (a == 0xED && b > 0x9F) || (a == 0xF0 && b < 0x90) || (a == 0xF4 && b > 0x8F)) return false;
        i += more + 1;
    }
    return true;
}

/* A letter that stands between a day of the week and the rest: white space, a comma of any script, or words in quotes. */
static size_t between(const char *s, size_t left) {
    static const char *const signs[] = {" ", ",", "\xC2\xA0", "،", "、", "，"};
    for (size_t i = 0; i < sizeof(signs) / sizeof(signs[0]); i++) {
        size_t n = length(signs[i]), k = 0;
        while (k < n && k < left && s[k] == signs[i][k]) k++;
        if (k == n) return n;
    }
    return 0;
}

/* Take "dddd" out of a pattern, with the comma or the words that belong to it: all before the first field, or what divides it from
   the field before it. Returns the new length. */
static size_t without_weekday(char *s, size_t len) {
    for (size_t i = 0; i < len; i++) {
        if (s[i] == '\'') {
            for (i++; i < len && s[i] != '\''; i++) {}
            continue;
        }
        if (s[i] != 'd') continue;
        size_t end = i, from = i;
        while (end < len && s[end] == 'd') end++;
        if (end - i < 3) {
            i = end - 1;
            continue;
        }
        bool first = true;
        for (size_t k = 0, quoted = 0; k < i; k++) {
            if (s[k] == '\'') quoted = !quoted;
            else if (!quoted && (s[k] == 'd' || s[k] == 'M' || s[k] == 'y' || s[k] == 'g')) first = false;
        }
        if (first) {
            from = 0;
            for (size_t n; end < len;) {
                if (s[end] == '\'') {
                    for (end++; end < len && s[end] != '\''; end++) {}
                    if (end < len) end++;
                } else if ((n = between(s + end, len - end)) != 0) end += n;
                else break;
            }
        } else {
            for (size_t back = 1; back <= 3 && back <= from;) {
                if (between(s + from - back, back) == back) {
                    from -= back;
                    back = 1;
                } else back++;
            }
        }
        for (size_t k = end; k < len; k++) s[from + k - end] = s[k];
        len -= end - from;
        i = from ? from - 1 : (size_t)-1;
    }
    return len;
}

bool im_calendar_names_set(im_calendar_names *names, int name, const char *utf8, size_t len) {
    if (!names || !utf8 || name < 0 || name >= IM_CALENDAR_NAME_COUNT || !len || len > IM_CALENDAR_NAME_MAX || !good(utf8, len)) return false;
    /* A name that fits in the place of the one before takes it, so that setting the same names again and again needs no more room. */
    size_t to = names->at[name];
    if (!to || length(&names->text[to]) < len) to = names->used;
    if (to + len + 1 > sizeof(names->text)) return false;
    char kept[IM_CALENDAR_NAME_MAX];
    for (size_t i = 0; i < len; i++) kept[i] = utf8[i]; /* It may be the text of this very struct. */
    if (name == IM_CALENDAR_PATTERN_DATE) len = without_weekday(kept, len);
    if (!len) return false;
    for (size_t i = 0; i < len; i++) names->text[to + i] = kept[i];
    names->text[to + len] = 0;
    names->at[name] = (uint16_t)to;
    if (to == names->used) names->used = (uint16_t)(to + len + 1);
    return true;
}

/* ---- numbers ---- */
static void number(writer *w, const im_calendar_names *names, int32_t value, int least) {
    char digits[10];
    int count = 0;
    if (value < 0) value = 0;
    do digits[count++] = (char)(value % 10);
    while ((value /= 10) != 0);
    while (count < least && count < 10) digits[count++] = 0;
    while (count--) {
        if (names) word(w, names->digits[(int)digits[count]]);
        else {
            char one = (char)('0' + digits[count]);
            put(w, &one, 1);
        }
    }
}

/* Hebrew counts with its letters: 784 is 400, 300, 80 and 4, with a mark before the last letter or after a single one. */
static void letters(writer *w, int32_t value) {
    static const char *const units[] = {"", "א", "ב", "ג", "ד", "ה", "ו", "ז", "ח", "ט"}, *const tens[] = {"", "י", "כ", "ל", "מ", "נ", "ס", "ע", "פ", "צ"},
                             *const hundreds[] = {"", "ק", "ר", "ש", "ת"};
    const char *all[8];
    int count = 0;
    for (value %= 1000; value >= 500; value -= 400) all[count++] = hundreds[4];
    if (value >= 100) all[count++] = hundreds[value / 100];
    value %= 100;
    if (value == 15 || value == 16) { /* 10 and 5 would write the name of God. */
        all[count++] = units[9];
        value -= 9;
    } else if (value >= 10) {
        all[count++] = tens[value / 10];
        value %= 10;
    }
    if (value) all[count++] = units[value];
    for (int i = 0; i < count; i++) {
        if (count > 1 && i == count - 1) word(w, "״");
        word(w, all[i]);
    }
    if (count == 1) word(w, "׳");
}

static void year(writer *w, const im_calendar_names *names, const im_calendar_date *date, bool alone, int width) {
    static const char *const stems[] = {"甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"},
                             *const branches[] = {"子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"};
    if (names->calendar == IM_CALENDAR_HEBREW) {
        if (alone || date->year % 1000 == 0) letters(w, date->year / 1000);
        letters(w, date->year);
    } else if (names->calendar == IM_CALENDAR_CHINESE_LUNAR) {
        word(w, stems[(date->year - 1) % 10]);
        word(w, branches[(date->year - 1) % 12]);
    } else if (width == 2) number(w, names, date->year % 100, 2);
    else number(w, names, date->year, 1);
}

static void month(writer *w, const im_calendar_names *names, const im_calendar_date *date, int32_t day, int kind) {
    int at = date->month - 1;
    if (names->calendar == IM_CALENDAR_CHINESE_LUNAR) {
        /* People call a month by its place without the leap month, and the leap one by the name of that before it. */
        im_calendar_date other = {date->era, date->year, 1, 1, false};
        int32_t back = day;
        for (; other.month < date->month; other.month++) {
            im_calendar_date found;
            if (im_calendar_day_of(names->calendar, &other, &back) && im_calendar_date_of(names->calendar, back, &found) && found.leap) at--;
        }
        if (date->leap) {
            word(w, im_calendar_names_get(names, kind + IM_CALENDAR_MONTH_LEAP));
            at--;
        }
        if (names->at[kind + at]) word(w, im_calendar_names_get(names, kind + at));
        else {
            number(w, names, at + 1, 1);
            word(w, "月");
        }
        return;
    }
    if (names->calendar == IM_CALENDAR_HEBREW) {
        if (date->leap) at = IM_CALENDAR_MONTH_LEAP;
        else if (at > 5) {
            im_calendar_date last = {date->era, date->year, 13, 1, false};
            int32_t found;
            if (!im_calendar_day_of(names->calendar, &last, &found)) at++; /* A common year goes from Adar on to Nisan. */
        }
    }
    word(w, im_calendar_names_get(names, kind + at));
}

static void pattern(writer *w, const im_calendar_names *names, const im_calendar_date *date, int32_t day, const char *s, int month_kind) {
    while (*s) {
        if (*s == '\'') {
            if (s[1] == '\'') {
                put(w, s, 1);
                s += 2;
                continue;
            }
            const char *from = ++s;
            while (*s && *s != '\'') s++;
            put(w, from, (size_t)(s - from));
            if (*s) s++;
            continue;
        }
        char field = *s;
        if (field != 'd' && field != 'M' && field != 'y' && field != 'g') {
            put(w, s++, 1);
            continue;
        }
        int width = 0;
        while (*s == field) {
            s++;
            width++;
        }
        if (field == 'y') year(w, names, date, false, width);
        else if (field == 'g') word(w, im_calendar_names_get(names, IM_CALENDAR_ERA + (names->calendar == IM_CALENDAR_JAPANESE && date->era <= 5 ? date->era - 1 : 0)));
        else if (field == 'd') {
            if (width > 2) word(w, im_calendar_names_get(names, (width > 3 ? IM_CALENDAR_WEEKDAY : IM_CALENDAR_WEEKDAY_SHORT) + im_calendar_weekday(day)));
            else if (names->calendar == IM_CALENDAR_HEBREW) letters(w, date->day);
            else number(w, names, date->day, width);
        } else {
            static const char *const moons[] = {"月", "월"};
            const char *next = *s == '\'' ? s + 1 : s;
            bool counted = false; /* "2'月'" says it with the number, and so do all others that write one, except in a date with words. */
            for (int i = 0; i < 2; i++) counted = counted || (next[0] == moons[i][0] && next[1] == moons[i][1] && next[2] == moons[i][2]);
            if (width > 2 || (!counted && month_kind == IM_CALENDAR_MONTH_IN_DATE)) month(w, names, date, day, width == 3 ? IM_CALENDAR_MONTH_SHORT : month_kind);
            else if (names->calendar == IM_CALENDAR_CHINESE_LUNAR && counted) { /* the name has its 月 already */
                month(w, names, date, day, month_kind);
                s = next + 3;
                if (*s == '\'' && next[-1] == '\'') s++;
                else if (next[-1] == '\'') {
                    const char *from = s;
                    while (*s && *s != '\'') s++;
                    put(w, from, (size_t)(s - from));
                    if (*s) s++;
                }
            } else number(w, names, date->month, width);
        }
    }
}

size_t im_calendar_write(const im_calendar_names *names, im_calendar_words what, int32_t day, char *out, size_t cap) {
    static const im_calendar_names plain = {.calendar = IM_CALENDAR_GREGORIAN, .digits = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9"}, .used = 1};
    writer w = {out, out ? cap : 0, 0, false};
    im_calendar_date date;
    if (w.cap) out[0] = 0;
    if (!names) names = &plain;
    if (!im_calendar_date_of(names->calendar, day, &date)) return 0;
    switch (what) {
    case IM_CALENDAR_SAY_DAY:
        if (names->calendar == IM_CALENDAR_HEBREW) letters(&w, date.day);
        else number(&w, names, date.day, 1);
        break;
    case IM_CALENDAR_SAY_MONTH: month(&w, names, &date, day, IM_CALENDAR_MONTH_IN_DATE); break;
    case IM_CALENDAR_SAY_MONTH_SHORT: month(&w, names, &date, day, IM_CALENDAR_MONTH_SHORT); break;
    case IM_CALENDAR_SAY_YEAR: year(&w, names, &date, true, 4); break;
    case IM_CALENDAR_SAY_MONTH_YEAR: pattern(&w, names, &date, day, im_calendar_names_get(names, IM_CALENDAR_PATTERN_MONTH), IM_CALENDAR_MONTH_ALONE); break;
    case IM_CALENDAR_SAY_DATE: pattern(&w, names, &date, day, im_calendar_names_get(names, IM_CALENDAR_PATTERN_DATE), IM_CALENDAR_MONTH_IN_DATE); break;
    }
    return finish(&w);
}

size_t im_calendar_write_number(const im_calendar_names *names, int32_t value, char *out, size_t cap) {
    writer w = {out, out ? cap : 0, 0, false};
    if (w.cap) out[0] = 0;
    number(&w, names, value, 1);
    return finish(&w);
}

size_t im_calendar_write_word(const im_calendar_names *names, im_calendar_name word_name, const char *what, char *out, size_t cap) {
    writer w = {out, out ? cap : 0, 0, false};
    const char *text = im_calendar_names_get(names, word_name);
    size_t at = 0;
    while (text[at] && !(text[at] == '{' && text[at + 1] == '0' && text[at + 2] == '}')) at++;
    put(&w, text, at);
    if (text[at]) {
        if (what) word(&w, what);
        word(&w, text + at + 3);
    }
    return finish(&w);
}
