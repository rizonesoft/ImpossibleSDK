/* What src/calendar.c reads and ui/calendar_text.c writes, for tests/test_calendar.py. The file that is named has one question in
   a line, its words divided by tabs. "K locale number text" and "C locale calendar number text" are answers of Windows that are
   played back from the record; without one of them Windows itself is asked. "R locale calendar day day ..." asks. */
#include <impossible/base.h>
#include <impossible/calendar.h>
#include <impossible/file.h>
#include <impossible/text.h>
#include "calendar_text.h"
#include "../../src/calendar_read.h"

typedef struct { char *word[24]; int count; } line;

static line *lines;
static size_t line_count;
static im_text said;

static uint32_t number_of(const char *text, uint32_t base) {
    uint32_t value = 0;
    for (; *text; text++) value = value * base + (uint32_t)(*text <= '9' ? *text - '0' : (*text | 32) - 'a' + 10);
    return value;
}

static int answer(char kind, LPCWSTR locale, uint32_t calendar, uint32_t what, LPWSTR out, int cap) {
    char *name = im_utf8(locale ? locale : L"");
    int n = 0;
    for (size_t i = 0; name && i < line_count && !n; i++) {
        const line *l = &lines[i];
        if (l->word[0][0] != kind || !im_equal(l->word[1], name)) continue;
        if (kind == 'C' && number_of(l->word[2], 10) != calendar) continue;
        if (number_of(l->word[kind == 'C' ? 3 : 2], 16) != what) continue;
        wchar_t *text = im_wide(l->word[kind == 'C' ? 4 : 3]);
        while (text && n < cap && (n == 0 || text[n - 1])) {
            out[n] = text[n];
            n++;
        }
        im_free(text);
    }
    im_free(name);
    return n;
}

static int played_locale(void *user, LPCWSTR locale, LCTYPE what, LPWSTR out, int cap) {
    (void)user;
    return answer('K', locale, 0, (uint32_t)what, out, cap);
}

static int played_calendar(void *user, LPCWSTR locale, CALID calendar, CALTYPE what, LPWSTR out, int cap) {
    (void)user;
    return answer('C', locale, (uint32_t)calendar, (uint32_t)what, out, cap);
}

static void ask(const line *l, bool played) {
    static const im_win_calendar_ops ops = {played_locale, played_calendar, NULL};
    static im_calendar_names names;
    const char *locale = l->word[1][0] ? l->word[1] : NULL;
    const int calendar = l->word[2][0] == '-' ? -1 : (int)number_of(l->word[2], 10);
    const bool ok = played ? im_win_calendar_names_read(&ops, &names, locale, calendar) : im_calendar_names_read(&names, locale, calendar);
    im_add(&said, ok ? "R\tyes\t" : "R\tno\t");
    im_add_number(&said, (uint64_t)names.calendar, 1);
    im_add(&said, "\t");
    im_add_number(&said, (uint64_t)names.first_weekday, 1);
    for (int i = 0; i < 10; i++) {
        im_add(&said, "\t");
        im_add(&said, names.digits[i]);
    }
    im_add(&said, im_calendar_names_rtl(&names) ? "\trtl" : "\tltr");
    im_add(&said, "\nN");
    for (int i = 0; i < IM_CALENDAR_NAME_COUNT; i++) {
        im_add(&said, "\t");
        im_add(&said, im_calendar_names_get(&names, i));
    }
    im_add(&said, "\n");
    for (int i = 3; i < l->count; i++) {
        im_add(&said, "D");
        for (int what = IM_CALENDAR_SAY_DAY; what <= IM_CALENDAR_SAY_DATE; what++) {
            char text[256];
            im_calendar_write(&names, (im_calendar_words)what, (int32_t)number_of(l->word[i], 10), text, sizeof(text));
            im_add(&said, "\t");
            im_add(&said, text);
        }
        im_add(&said, "\n");
    }
}

int im_main(void) {
    int count = 0;
    char **args = im_args(&count);
    if (!args || count != 2) return 2;
    char *data = NULL;
    size_t size = 0;
    if (im_read(args[1], 8u << 20, &data, &size) != IM_OK) return 3;
    size_t most = 1;
    for (size_t i = 0; i < size; i++) most += data[i] == '\n';
    lines = im_alloc(most * sizeof(*lines));
    if (!lines) return 4;
    bool played = false;
    for (size_t i = 0; i < size;) {
        line *l = &lines[line_count++];
        l->count = 0;
        for (bool more = true; more && i < size;) {
            if (l->count < 24) l->word[l->count++] = &data[i];
            while (i < size && data[i] != '\t' && data[i] != '\n') i++;
            more = i < size && data[i] == '\t';
            if (i < size) data[i++] = 0;
        }
        while (l->count < 5) l->word[l->count++] = "";
        played = played || l->word[0][0] == 'K';
    }
    for (size_t i = 0; i < line_count; i++) {
        if (lines[i].word[0][0] != 'R') continue;
        while (lines[i].count > 3 && !lines[i].word[lines[i].count - 1][0]) lines[i].count--;
        ask(&lines[i], played);
    }
    return !said.failed && im_print(said.data) ? 0 : 5;
}
