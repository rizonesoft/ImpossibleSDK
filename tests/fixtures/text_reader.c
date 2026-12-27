/* The screen reader of text_reader.h. With TEXT_READER_MAIN it is a program: text_reader.exe <window> <script> <answers>, which presses real keys. */
#define COBJMACROS
#define CINTERFACE
#define INITGUID
#include "text_reader.h"
#include <ole2.h>
#include <oleauto.h>
#include <stdlib.h>
#include <string.h>
#include <uiautomation.h>
#include <wchar.h>

enum { MOST_EVENTS = 400, EVENT_ROOM = 160, QUIET_MS = 350, MOST_WAIT_MS = 4000, MOST_STEPS = 120 };

static struct {
    CRITICAL_SECTION lock;
    char said[MOST_EVENTS][EVENT_ROOM];
    int count;
    ULONGLONG last;
} g_heard;

static void heard(const char *what) {
    EnterCriticalSection(&g_heard.lock);
    if (g_heard.count < MOST_EVENTS) (void)snprintf(g_heard.said[g_heard.count++], EVENT_ROOM, "%s", what);
    g_heard.last = GetTickCount64();
    LeaveCriticalSection(&g_heard.lock);
}

/* UTF-8 with \r, \n and \\ written out, so that an answer is one line. */
static void put_text(char *to, size_t room, const wchar_t *text, int len) {
    size_t n = 0;
    for (int i = 0; i < len && n + 8 < room; i++) {
        if (text[i] == L'\r' || text[i] == L'\n' || text[i] == L'\\') { to[n++] = '\\'; to[n++] = text[i] == L'\r' ? 'r' : text[i] == L'\n' ? 'n' : '\\'; continue; }
        const int units = i + 1 < len && IS_SURROGATE_PAIR(text[i], text[i + 1]) ? 2 : 1;
        n += (size_t)WideCharToMultiByte(CP_UTF8, 0, text + i, units, to + n, (int)(room - n - 1), NULL, NULL);
        i += units - 1;
    }
    to[n] = '\0';
}

/* The listeners live as long as the program. */
#define LISTENER(name, Interface) \
    static HRESULT STDMETHODCALLTYPE name##_qi(Interface *self, REFIID riid, void **out) { \
        if (!IsEqualIID(riid, &IID_IUnknown) && !IsEqualIID(riid, &IID_##Interface)) { *out = NULL; return E_NOINTERFACE; } \
        *out = self; return S_OK; } \
    static ULONG STDMETHODCALLTYPE name##_ref(Interface *self) { (void)self; return 2; }

LISTENER(plain, IUIAutomationEventHandler)
LISTENER(value, IUIAutomationPropertyChangedEventHandler)
LISTENER(edit, IUIAutomationTextEditTextChangedEventHandler)
LISTENER(notice, IUIAutomationNotificationEventHandler)

static HRESULT STDMETHODCALLTYPE plain_heard(IUIAutomationEventHandler *self, IUIAutomationElement *from, EVENTID id) {
    (void)self; (void)from;
    heard(id == UIA_Text_TextChangedEventId ? "text" : id == UIA_Text_TextSelectionChangedEventId ? "selection" : "other");
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE value_heard(IUIAutomationPropertyChangedEventHandler *self, IUIAutomationElement *from, PROPERTYID id, VARIANT now) {
    (void)self; (void)from; (void)id;
    char line[EVENT_ROOM] = "value ";
    if (now.vt == VT_BSTR) put_text(line + 6, sizeof line - 6, now.bstrVal, (int)SysStringLen(now.bstrVal));
    heard(line);
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE edit_heard(IUIAutomationTextEditTextChangedEventHandler *self, IUIAutomationElement *from, enum TextEditChangeType how, SAFEARRAY *texts) {
    (void)self; (void)from;
    char line[EVENT_ROOM];
    int n = snprintf(line, sizeof line, "edit %d", (int)how);
    LONG last = -1;
    if (texts) (void)SafeArrayGetUBound(texts, 1, &last);
    for (LONG i = 0; i <= last; i++) {
        BSTR one = NULL;
        if (SUCCEEDED(SafeArrayGetElement(texts, &i, &one)) && one) {
            line[n++] = ' ';
            put_text(line + n, sizeof line - (size_t)n, one, (int)SysStringLen(one));
            n = (int)strlen(line);
            SysFreeString(one);
        }
    }
    heard(line);
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE notice_heard(IUIAutomationNotificationEventHandler *self, IUIAutomationElement *from, enum NotificationKind kind, enum NotificationProcessing how, BSTR text, BSTR id) {
    (void)self; (void)from; (void)id;
    char line[EVENT_ROOM];
    const int n = snprintf(line, sizeof line, "notice %d %d ", (int)kind, (int)how);
    put_text(line + n, sizeof line - (size_t)n, text ? text : L"", (int)SysStringLen(text));
    heard(line);
    return S_OK;
}
static IUIAutomationEventHandlerVtbl plain_table = {plain_qi, plain_ref, plain_ref, plain_heard};
static IUIAutomationPropertyChangedEventHandlerVtbl value_table = {value_qi, value_ref, value_ref, value_heard};
static IUIAutomationTextEditTextChangedEventHandlerVtbl edit_table = {edit_qi, edit_ref, edit_ref, edit_heard};
static IUIAutomationNotificationEventHandlerVtbl notice_table = {notice_qi, notice_ref, notice_ref, notice_heard};
static IUIAutomationEventHandler g_plain = {&plain_table};
static IUIAutomationPropertyChangedEventHandler g_value = {&value_table};
static IUIAutomationTextEditTextChangedEventHandler g_edit = {&edit_table};
static IUIAutomationNotificationEventHandler g_notice = {&notice_table};

typedef struct {
    IUIAutomation *ua;
    IUIAutomationElement *window, *box;
    IUIAutomationTextPattern *text;
    IUIAutomationTextPattern2 *caret;
    FILE *out;
} reader;

static const char *const UNITS[] = {"character", "format", "word", "line", "paragraph", "page", "document"};
static enum TextUnit unit_of(const char *name) {
    for (int i = 0; i < 7; i++) if (!strcmp(name, UNITS[i])) return (enum TextUnit)i;
    return TextUnit_Document;
}

static IUIAutomationTextRange *whole(reader *r) {
    IUIAutomationTextRange *made = NULL;
    (void)IUIAutomationTextPattern_get_DocumentRange(r->text, &made);
    return made;
}

static int length_of(IUIAutomationTextRange *range) {
    BSTR text = NULL;
    if (FAILED(IUIAutomationTextRange_GetText(range, -1, &text))) return -1;
    const int n = (int)SysStringLen(text);
    SysFreeString(text);
    return n;
}

/* Where a range begins and ends, in units of UTF-16 from the start of the text. */
static void place(reader *r, IUIAutomationTextRange *range, int *start, int *end) {
    *start = *end = -1;
    IUIAutomationTextRange *before = whole(r);
    if (!before || !range) return;
    if (SUCCEEDED(IUIAutomationTextRange_MoveEndpointByRange(before, TextPatternRangeEndpoint_End, range, TextPatternRangeEndpoint_Start))) *start = length_of(before);
    *end = *start + length_of(range);
    IUIAutomationTextRange_Release(before);
}

/* Moved by characters, as a reader does; a pair of surrogates is one. */
static IUIAutomationTextRange *range_at(reader *r, int from, int to) {
    IUIAutomationTextRange *range = whole(r);
    if (!range) return NULL;
    int moved = 0;
    (void)IUIAutomationTextRange_MoveEndpointByRange(range, TextPatternRangeEndpoint_End, range, TextPatternRangeEndpoint_Start);
    if (to) (void)IUIAutomationTextRange_MoveEndpointByUnit(range, TextPatternRangeEndpoint_End, TextUnit_Character, to, &moved);
    if (from) (void)IUIAutomationTextRange_MoveEndpointByUnit(range, TextPatternRangeEndpoint_Start, TextUnit_Character, from, &moved);
    return range;
}

static void say_place(reader *r, IUIAutomationTextRange *range) {
    int start, end;
    place(r, range, &start, &end);
    fprintf(r->out, " %d-%d", start, end);
}

static void say_ranges(reader *r, IUIAutomationTextRangeArray *all) {
    int n = 0;
    if (all) (void)IUIAutomationTextRangeArray_get_Length(all, &n);
    fprintf(r->out, " %d:", n);
    for (int i = 0; i < n; i++) {
        IUIAutomationTextRange *one = NULL;
        if (SUCCEEDED(IUIAutomationTextRangeArray_GetElement(all, i, &one)) && one) { say_place(r, one); IUIAutomationTextRange_Release(one); }
    }
    if (all) IUIAutomationTextRangeArray_Release(all);
}

static void say_value(reader *r, VARIANT *v) {
    IUnknown *none = NULL, *mixed = NULL;
    (void)IUIAutomation_get_ReservedNotSupportedValue(r->ua, &none);
    (void)IUIAutomation_get_ReservedMixedAttributeValue(r->ua, &mixed);
    char text[256];
    if (v->vt == VT_UNKNOWN) fputs(v->punkVal == none ? "unsupported" : v->punkVal == mixed ? "mixed" : v->punkVal ? "object" : "null", r->out);
    else if (v->vt == VT_I4) fprintf(r->out, "%ld", v->lVal);
    else if (v->vt == VT_R8) fprintf(r->out, "%.2f", v->dblVal);
    else if (v->vt == VT_BOOL) fputs(v->boolVal ? "true" : "false", r->out);
    else if (v->vt == VT_BSTR) { put_text(text, sizeof text, v->bstrVal, (int)SysStringLen(v->bstrVal)); fprintf(r->out, "'%s'", text); }
    else if (v->vt & VT_ARRAY) {
        LONG last = -1;
        (void)SafeArrayGetUBound(v->parray, 1, &last);
        fprintf(r->out, "[");
        for (LONG i = 0; i <= last && (v->vt & VT_TYPEMASK) == VT_I4; i++) { LONG one = 0; (void)SafeArrayGetElement(v->parray, &i, &one); fprintf(r->out, i ? ",%ld" : "%ld", one); }
        fprintf(r->out, "]");
    } else fprintf(r->out, "vt%d", v->vt);
    if (none) IUnknown_Release(none);
    if (mixed) IUnknown_Release(mixed);
    VariantClear(v);
}

static int character_count(reader *r) {
    IUIAutomationTextRange *end = whole(r);
    int moved = 0;
    if (!end) return 0;
    (void)IUIAutomationTextRange_MoveEndpointByRange(end, TextPatternRangeEndpoint_Start, end, TextPatternRangeEndpoint_End);
    (void)IUIAutomationTextRange_MoveEndpointByUnit(end, TextPatternRangeEndpoint_Start, TextUnit_Character, -100000, &moved);
    IUIAutomationTextRange_Release(end);
    return -moved;
}

static void forget_box(reader *r) {
    if (r->text) IUIAutomationTextPattern_Release(r->text);
    if (r->caret) IUIAutomationTextPattern2_Release(r->caret);
    if (r->box) IUIAutomationElement_Release(r->box);
    r->text = NULL; r->caret = NULL; r->box = NULL;
}

static void quiet(void) {
    const ULONGLONG from = GetTickCount64();
    for (;;) {
        Sleep(20);
        EnterCriticalSection(&g_heard.lock);
        const ULONGLONG last = g_heard.last > from ? g_heard.last : from;
        LeaveCriticalSection(&g_heard.lock);
        const ULONGLONG now = GetTickCount64();
        if (now - last > QUIET_MS || now - from > MOST_WAIT_MS) return;
    }
}

static bool attend(reader *r) {
    IUIAutomation3 *three = NULL;
    IUIAutomation5 *five = NULL;
    static PROPERTYID value[] = {UIA_ValueValuePropertyId};
    HRESULT got = IUIAutomation_AddAutomationEventHandler(r->ua, UIA_Text_TextChangedEventId, r->box, TreeScope_Element, NULL, &g_plain);
    if (SUCCEEDED(got)) got = IUIAutomation_AddAutomationEventHandler(r->ua, UIA_Text_TextSelectionChangedEventId, r->box, TreeScope_Element, NULL, &g_plain);
    if (SUCCEEDED(got)) got = IUIAutomation_AddPropertyChangedEventHandlerNativeArray(r->ua, r->box, TreeScope_Element, NULL, &g_value, value, 1);
    if (SUCCEEDED(got)) got = IUIAutomation_QueryInterface(r->ua, &IID_IUIAutomation3, (void **)&three);
    for (int how = TextEditChangeType_None; SUCCEEDED(got) && how <= TextEditChangeType_AutoComplete; how++)
        got = IUIAutomation3_AddTextEditTextChangedEventHandler(three, r->box, TreeScope_Element, (enum TextEditChangeType)how, NULL, &g_edit);
    if (SUCCEEDED(got)) got = IUIAutomation_QueryInterface(r->ua, &IID_IUIAutomation5, (void **)&five);
    if (SUCCEEDED(got)) got = IUIAutomation5_AddNotificationEventHandler(five, r->box, TreeScope_Element, NULL, &g_notice);
    if (three) IUIAutomation3_Release(three);
    if (five) IUIAutomation5_Release(five);
    return SUCCEEDED(got);
}

static bool find_box(reader *r, const wchar_t *id) {
    forget_box(r);
    (void)IUIAutomation_RemoveAllEventHandlers(r->ua);
    VARIANT want = {.vt = VT_BSTR};
    want.bstrVal = SysAllocString(id);
    IUIAutomationCondition *is = NULL;
    if (SUCCEEDED(IUIAutomation_CreatePropertyCondition(r->ua, UIA_AutomationIdPropertyId, want, &is)) && is) {
        (void)IUIAutomationElement_FindFirst(r->window, TreeScope_Descendants, is, &r->box);
        IUIAutomationCondition_Release(is);
    }
    VariantClear(&want);
    if (!r->box) return false;
    static const struct { const char *name; PROPERTYID id; } HAS[] = {{"text", UIA_IsTextPatternAvailablePropertyId}, {"text2", UIA_IsTextPattern2AvailablePropertyId},
        {"edit", UIA_IsTextEditPatternAvailablePropertyId}, {"value", UIA_IsValuePatternAvailablePropertyId}};
    for (size_t i = 0; i < sizeof HAS / sizeof *HAS; i++) {
        VARIANT v; VariantInit(&v);
        if (SUCCEEDED(IUIAutomationElement_GetCurrentPropertyValue(r->box, HAS[i].id, &v)) && v.vt == VT_BOOL && v.boolVal) fprintf(r->out, " %s", HAS[i].name);
        VariantClear(&v);
    }
    (void)IUIAutomationElement_GetCurrentPatternAs(r->box, UIA_TextPatternId, &IID_IUIAutomationTextPattern, (void **)&r->text);
    (void)IUIAutomationElement_GetCurrentPatternAs(r->box, UIA_TextPattern2Id, &IID_IUIAutomationTextPattern2, (void **)&r->caret);
    if (r->text) {
        enum SupportedTextSelection how = SupportedTextSelection_None;
        (void)IUIAutomationTextPattern_get_SupportedTextSelection(r->text, &how);
        fprintf(r->out, " selects %d, %d characters", (int)how, character_count(r));
    }
    return attend(r);
}

/* walk: from the start, a unit at a time to the end. back: from the end. each: the unit around each character. hop: N units from each place that is
   empty, and the end of the range by N units. */
static void go(reader *r, const char *how, enum TextUnit unit, int by) {
    const bool walk = !strcmp(how, "walk"), back = !strcmp(how, "back");
    if (walk || back) {
        IUIAutomationTextRange *range = whole(r);
        if (!range) return;
        int moved = 0;
        const enum TextPatternRangeEndpoint stays = walk ? TextPatternRangeEndpoint_Start : TextPatternRangeEndpoint_End;
        (void)IUIAutomationTextRange_MoveEndpointByRange(range, walk ? TextPatternRangeEndpoint_End : TextPatternRangeEndpoint_Start, range, stays);
        (void)IUIAutomationTextRange_ExpandToEnclosingUnit(range, unit);
        say_place(r, range);
        for (int i = 0; i < MOST_STEPS && SUCCEEDED(IUIAutomationTextRange_Move(range, unit, walk ? 1 : -1, &moved)) && moved; i++) say_place(r, range);
        IUIAutomationTextRange_Release(range);
        return;
    }
    const int count = character_count(r);
    for (int at = 0; at <= count; at++) {
        IUIAutomationTextRange *range = range_at(r, at, at), *end = range_at(r, at, at);
        int moved = 0;
        if (range && !strcmp(how, "each")) { (void)IUIAutomationTextRange_ExpandToEnclosingUnit(range, unit); say_place(r, range); }
        else if (range && end) {
            (void)IUIAutomationTextRange_Move(range, unit, by, &moved);
            fprintf(r->out, " %d", moved);
            say_place(r, range);
            (void)IUIAutomationTextRange_MoveEndpointByUnit(end, TextPatternRangeEndpoint_End, unit, by, &moved);
            fprintf(r->out, "/%d", moved);
            say_place(r, end);
            fputc(';', r->out);
        }
        if (range) IUIAutomationTextRange_Release(range);
        if (end) IUIAutomationTextRange_Release(end);
    }
}

static void say_rects(reader *r, IUIAutomationTextRange *range) {
    SAFEARRAY *all = NULL;
    RECT box = {0};
    (void)IUIAutomationElement_get_CurrentBoundingRectangle(r->box, &box);
    if (FAILED(IUIAutomationTextRange_GetBoundingRectangles(range, &all)) || !all) { fputs(" none", r->out); return; }
    LONG last = -1;
    (void)SafeArrayGetUBound(all, 1, &last);
    fprintf(r->out, " %ld:", (last + 1) / 4);
    for (LONG i = 0; i <= last; i++) {
        double v = 0;
        (void)SafeArrayGetElement(all, &i, &v);
        fprintf(r->out, i % 4 ? ",%.1f" : " %.1f", i % 4 == 0 ? v - box.left : i % 4 == 1 ? v - box.top : v);
    }
    SafeArrayDestroy(all);
}

static int key_of(const char *name) {
    static const struct { const char *name; int vk; } KEYS[] = {{"Left", VK_LEFT}, {"Right", VK_RIGHT}, {"Up", VK_UP}, {"Down", VK_DOWN}, {"Home", VK_HOME}, {"End", VK_END},
        {"Back", VK_BACK}, {"Delete", VK_DELETE}, {"Enter", VK_RETURN}, {"PageUp", VK_PRIOR}, {"PageDown", VK_NEXT}};
    for (size_t i = 0; i < sizeof KEYS / sizeof *KEYS; i++) if (!strcmp(name, KEYS[i].name)) return KEYS[i].vk;
    return name[0];
}

static void follow(reader *r, char *line, text_reader_press press, void *ctx) {
    char word[32] = "", unit[32] = "";
    int a = 0, b = 0, used = 0;
    (void)sscanf(line, "%31s %n", word, &used);
    char *rest = line + used;
    wchar_t wide[512];
    (void)MultiByteToWideChar(CP_UTF8, 0, rest, -1, wide, 512);
    if (!strcmp(word, "box")) {
        if (!find_box(r, wide)) fputs(" not there", r->out);
        return;
    }
    if (!strcmp(word, "focus")) { (void)IUIAutomationElement_SetFocus(r->box); quiet(); g_heard.count = 0; return; }
    if (!strcmp(word, "key") || !strcmp(word, "type")) {
        unsigned mods = 0;
        if (*word == 't') for (const wchar_t *c = wide; *c; c++) { press(ctx, 0, 0, *c); Sleep(60); }
        else {
            if (!strncmp(rest, "Ctrl+", 5)) { mods |= TEXT_READER_CTRL; rest += 5; }
            if (!strncmp(rest, "Shift+", 6)) { mods |= TEXT_READER_SHIFT; rest += 6; }
            press(ctx, key_of(rest), mods, 0);
        }
        quiet();
        EnterCriticalSection(&g_heard.lock);
        for (int i = 0; i < g_heard.count; i++) fprintf(r->out, "%s%s", i ? " | " : " ", g_heard.said[i]);
        g_heard.count = 0;
        LeaveCriticalSection(&g_heard.lock);
        return;
    }
    if (!strcmp(word, "value")) {
        IUIAutomationValuePattern *value = NULL;
        BSTR text = SysAllocString(wide);
        if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(r->box, UIA_ValuePatternId, &IID_IUIAutomationValuePattern, (void **)&value)) && value) {
            const HRESULT done = IUIAutomationValuePattern_SetValue(value, text);
            fprintf(r->out, " %08lx", (unsigned long)done);
            IUIAutomationValuePattern_Release(value);
        }
        SysFreeString(text);
        follow(r, (char[]){"heard"}, press, ctx);
        return;
    }
    if (!strcmp(word, "heard")) {
        quiet();
        EnterCriticalSection(&g_heard.lock);
        for (int i = 0; i < g_heard.count; i++) fprintf(r->out, "%s%s", i ? " | " : " ", g_heard.said[i]);
        g_heard.count = 0;
        LeaveCriticalSection(&g_heard.lock);
        return;
    }
    if (!r->text) { fputs(" no text", r->out); return; }
    if (!strcmp(word, "walk") || !strcmp(word, "back") || !strcmp(word, "each") || !strcmp(word, "hop")) {
        (void)sscanf(rest, "%31s %d", unit, &a);
        go(r, word, unit_of(unit), a);
    } else if (!strcmp(word, "says") || !strcmp(word, "attributes") || !strcmp(word, "rects") || !strcmp(word, "select") || !strcmp(word, "show")) {
        const int given = sscanf(rest, "%d %d", &a, &b);
        IUIAutomationTextRange *range = given == 2 ? range_at(r, a, b) : whole(r);
        if (!range) return;
        if (*word == 's' && word[1] == 'a') {
            BSTR text = NULL;
            char said[4096];
            (void)IUIAutomationTextRange_GetText(range, -1, &text);
            put_text(said, sizeof said, text ? text : L"", (int)SysStringLen(text));
            fprintf(r->out, " %s", said);
            SysFreeString(text);
        } else if (*word == 'r') say_rects(r, range);
        else if (*word == 's') {
            fprintf(r->out, " %08lx", (unsigned long)(word[1] == 'e' ? IUIAutomationTextRange_Select(range) : IUIAutomationTextRange_ScrollIntoView(range, TRUE)));
            follow(r, (char[]){"heard"}, press, ctx);
        } else for (TEXTATTRIBUTEID id = UIA_AnimationStyleAttributeId; id <= UIA_SayAsInterpretAsAttributeId; id++) {
            VARIANT v; VariantInit(&v);
            const HRESULT got = IUIAutomationTextRange_GetAttributeValue(range, id, &v);
            fprintf(r->out, " %d=", (int)id);
            if (FAILED(got)) fprintf(r->out, "%08lx", (unsigned long)got); else say_value(r, &v);
        }
        IUIAutomationTextRange_Release(range);
    } else if (!strcmp(word, "selection") || !strcmp(word, "visible")) {
        IUIAutomationTextRangeArray *all = NULL;
        const HRESULT got = word[0] == 's' ? IUIAutomationTextPattern_GetSelection(r->text, &all) : IUIAutomationTextPattern_GetVisibleRanges(r->text, &all);
        if (FAILED(got)) fprintf(r->out, " %08lx", (unsigned long)got); else say_ranges(r, all);
    } else if (!strcmp(word, "caret")) {
        BOOL active = FALSE;
        IUIAutomationTextRange *at = NULL;
        if (!r->caret || FAILED(IUIAutomationTextPattern2_GetCaretRange(r->caret, &active, &at)) || !at) { fputs(" none", r->out); return; }
        fputs(active ? " active" : " idle", r->out);
        say_place(r, at);
        IUIAutomationTextRange_Release(at);
    } else if (!strcmp(word, "find")) {
        char where[16] = "", letters[16] = "";
        (void)sscanf(rest, "%15s %15s %n", where, letters, &used);
        (void)MultiByteToWideChar(CP_UTF8, 0, rest + used, -1, wide, 512);
        BSTR text = SysAllocString(wide);
        IUIAutomationTextRange *range = whole(r), *found = NULL;
        const HRESULT got = IUIAutomationTextRange_FindText(range, text, !strcmp(where, "last"), !strcmp(letters, "any"), &found);
        if (FAILED(got)) fprintf(r->out, " %08lx", (unsigned long)got); else if (found) say_place(r, found); else fputs(" none", r->out);
        if (found) IUIAutomationTextRange_Release(found);
        IUIAutomationTextRange_Release(range);
        SysFreeString(text);
    } else if (!strcmp(word, "points")) { /* a grid over the box, and past its edges */
        RECT box = {0};
        (void)IUIAutomationElement_get_CurrentBoundingRectangle(r->box, &box);
        (void)sscanf(rest, "%d %d", &a, &b);
        for (LONG y = box.top + b / 2; b && y < box.bottom; y += b) for (LONG x = box.left + a / 2; a && x < box.right; x += a) {
            IUIAutomationTextRange *at = NULL;
            const HRESULT got = IUIAutomationTextPattern_RangeFromPoint(r->text, ((POINT){x, y}), &at);
            if (at) { say_place(r, at); IUIAutomationTextRange_Release(at); } else fprintf(r->out, " %08lx", (unsigned long)got);
        }
    } else fputs(" what?", r->out);
}

bool text_reader_run(HWND hwnd, FILE *script, FILE *out, text_reader_press press, void *ctx) {
    reader r = {.out = out};
    InitializeCriticalSection(&g_heard.lock);
    const HRESULT com = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    bool fine = SUCCEEDED(CoCreateInstance(&CLSID_CUIAutomation8, NULL, CLSCTX_INPROC_SERVER, &IID_IUIAutomation, (void **)&r.ua)) &&
                SUCCEEDED(IUIAutomation_ElementFromHandle(r.ua, hwnd, &r.window)) && r.window;
    char line[2048];
    while (fine && fgets(line, sizeof line, script)) {
        line[strcspn(line, "\r\n")] = '\0';
        if (!*line || *line == '#') continue;
        fprintf(out, "%s =>", line);
        follow(&r, line, press, ctx);
        fputc('\n', out);
        fflush(out);
    }
    if (r.ua) (void)IUIAutomation_RemoveAllEventHandlers(r.ua);
    forget_box(&r);
    if (r.window) IUIAutomationElement_Release(r.window);
    if (r.ua) IUIAutomation_Release(r.ua);
    if (SUCCEEDED(com)) CoUninitialize();
    return fine;
}

#ifdef TEXT_READER_MAIN
static void press_real(void *ctx, int vk, unsigned mods, wchar_t ch) {
    (void)ctx;
    if (!vk) { const SHORT k = VkKeyScanW(ch); vk = k & 0xff; if (k & 0x100) mods |= TEXT_READER_SHIFT; }
    INPUT in[6] = {0};
    int n = 0;
    const WORD keys[3] = {mods & TEXT_READER_CTRL ? VK_CONTROL : 0, mods & TEXT_READER_SHIFT ? VK_SHIFT : 0, (WORD)vk};
    for (int up = 0; up < 2; up++) for (int i = 0; i < 3; i++) {
        const WORD key = keys[up ? 2 - i : i];
        if (!key) continue;
        in[n].type = INPUT_KEYBOARD;
        in[n].ki.wVk = key;
        in[n].ki.wScan = (WORD)MapVirtualKeyW(key, MAPVK_VK_TO_VSC);
        in[n++].ki.dwFlags = (up ? KEYEVENTF_KEYUP : 0u) | ((key >= VK_PRIOR && key <= VK_DOWN) || key == VK_DELETE ? KEYEVENTF_EXTENDEDKEY : 0u);
    }
    (void)SendInput((UINT)n, in, sizeof *in);
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    FILE *script = fopen(argv[2], "rb"), *out = fopen(argv[3], "wb");
    if (!script || !out) return 3;
    const bool fine = text_reader_run((HWND)(uintptr_t)strtoull(argv[1], NULL, 0), script, out, press_real, NULL);
    fclose(out);
    fclose(script);
    return fine ? 0 : 1;
}
#endif
