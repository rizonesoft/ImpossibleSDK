/* Starts `gallery --calendar` through its own im_main and works its window with the messages that Windows sends for a mouse and a keyboard:
   a range, a day that nobody can choose, Escape, the pages, the zooms, the focus that a screen reader asks for and the next day. After each
   step the words below the view, the days that are chosen, the header, the zoom, the focus and the frame that the window shows are held against
   what they are to be.
   calendar-walk.exe --calendar */
#include <windows.h>
#include <string.h>
#include <impossible/base.h>
#include <impossible/calendar.h>
#include <impossible/thread.h>
#include <impossible/window.h>
#include "src/window_native.h"
#include "ui/calendar_view_internal.h"

enum { MAY = 16921, WAIT = 5000 }; /* the day before 1 May 2016; milliseconds for one movement */
enum { NOWHERE = -100, ON_HEADER, ON_PREVIOUS, ON_NEXT }; /* where the focus is, when it is not on a day, which counts from 1 May */

static bool walk_run(im_window *window, bool one_frame);
static im_status walk_date(im_local_date *out);
static bool walk_names(im_calendar_names *names, const char *locale, int calendar);

#define im_main gallery_main
#define im_window_run walk_run
#define im_clock_local_date walk_date
#define im_calendar_names_read walk_names
#include "samples/gallery/main.c"
#undef im_main
#undef im_window_run

static int g_faults, g_day = 17;
static calendar_window *g_it;
static im_window *g_window;
static void (*g_paint)(im_window *, im_canvas *);
static const char *g_open; /* the step that was done and not looked at */
static uint32_t *g_before, *g_may, *g_now; /* the frame of the step before, the last one that showed May, and the newest one */
static int g_width, g_height;
static float g_scale = 1.0f;

static im_status walk_date(im_local_date *out) {
    *out = (im_local_date){.year = 2016, .month = 5, .day = g_day};
    return IM_STATUS_OK;
}

static bool walk_names(im_calendar_names *names, const char *locale, int calendar) {
    (void)locale;
    (void)calendar;
    im_calendar_names_default(names, IM_CALENDAR_GREGORIAN);
    return true;
}

static bool same(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}

static void fault(const char *step, const char *what, const char *is) {
    g_faults++;
    im_print("FAULT ");
    im_print(step);
    im_print(": ");
    im_print(what);
    im_print(" ");
    im_print(is);
    im_print("\n");
}

static void walk_paint(im_window *window, im_canvas *canvas) {
    g_paint(window, canvas);
    if (canvas->width != g_width || canvas->height != g_height) {
        im_free(g_before);
        im_free(g_may);
        im_free(g_now);
        g_width = canvas->width;
        g_height = canvas->height;
        g_before = im_alloc((size_t)g_width * (size_t)g_height * 4u);
        g_may = im_alloc((size_t)g_width * (size_t)g_height * 4u);
        g_now = im_alloc((size_t)g_width * (size_t)g_height * 4u);
        if (!g_before || !g_may || !g_now) ExitProcess(9);
        memset(g_before, 0, (size_t)g_width * (size_t)g_height * 4u);
    }
    g_scale = canvas->scale;
    memcpy(g_now, canvas->pixels, (size_t)g_width * (size_t)g_height * 4u);
}

/* What the pointer of the computer does is not for this window. */
static void turn_messages(void) {
    MSG message;
    while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE))
        if ((message.message < WM_MOUSEFIRST || message.message > WM_MOUSELAST) && message.message != WM_MOUSELEAVE) DispatchMessageW(&message);
}

static HWND native(void) { return im_window_native(g_window); }
static LPARAM middle(im_rect at) {
    return MAKELPARAM((int)((float)(at.left / 2 + at.right / 2) / (float)IM_ONE * g_scale), (int)((float)(at.top / 2 + at.bottom / 2) / (float)IM_ONE * g_scale));
}
static im_rect day(int one) { return im_calendar_view_day_rect(&g_it->page.view, MAY + one); }
static im_rect part(im_calendar_part one) { return im_calendar_view_part_rect(&g_it->page.view, one); }

/* The month or the year that holds a day. */
static im_rect item(int32_t one) {
    const im_calendar_view *view = &g_it->page.view;
    const im_calendar_items items = im_calendar_view_items(view, view->zoom);
    return im_calendar_view_item_rect(view, view->zoom, im_calendar_items_find(&items, one));
}

static im_rect g_pointer; /* what the pointer is over */

/* Every way to do something begins here, so nothing goes on before the step before it was looked at. */
static const char *begin(const char *step) {
    if (g_open) fault(g_open, "was not looked at before", step);
    return g_open = step;
}

static void point(im_rect at) {
    g_pointer = at;
    SendMessageW(native(), WM_MOUSEMOVE, 0, middle(at));
}

static void click(const char *step, im_rect at) {
    begin(step);
    Sleep(GetDoubleClickTime() + 20u); /* each click is one of its own */
    point(at);
    SendMessageW(native(), WM_LBUTTONDOWN, MK_LBUTTON, middle(at));
    SendMessageW(native(), WM_LBUTTONUP, 0, middle(at));
}

static void key(const char *step, WPARAM which) {
    begin(step);
    SendMessageW(native(), WM_KEYDOWN, which, 1);
    SendMessageW(native(), WM_KEYUP, which, (LPARAM)0xC0000001);
}

/* How many pixels of a place are others than in the frame `before`. `edge` pixels at its sides, where it touches the next one, do not count. */
static int changed(const uint32_t *before, im_rect at, int edge) {
    int count = 0;
    for (int y = (int)((float)at.top / (float)IM_ONE * g_scale) + edge; y < (int)((float)at.bottom / (float)IM_ONE * g_scale) - edge && y < g_height; y++)
        for (int x = (int)((float)at.left / (float)IM_ONE * g_scale) + edge; x < (int)((float)at.right / (float)IM_ONE * g_scale) - edge && x < g_width; x++)
            if (x >= 0 && y >= 0) count += before[y * g_width + x] != g_now[y * g_width + x];
    return count;
}

/* Until nothing moves, and then the frame of that. */
static void rest(const char *step) {
    const uint32_t start = im_host_now_ms(&g_it->host);
    do {
        turn_messages();
        Sleep(5);
        if (im_host_now_ms(&g_it->host) - start > WAIT) {
            fault(step, "still moves", "");
            break;
        }
    } while (im_calendar_view_step(&g_it->page.view, im_host_now_ms(&g_it->host)));
    HWND window = im_window_native(g_window);
    InvalidateRect(window, NULL, FALSE);
    UpdateWindow(window);
    turn_messages();
}

static void number_fault(const char *step, const char *what, int is) {
    char text[12];
    size_t at = sizeof text - 1;
    unsigned left = is < 0 ? 0u - (unsigned)is : (unsigned)is;
    text[at] = 0;
    do text[--at] = (char)('0' + left % 10u); while (left /= 10u);
    if (is < 0) text[--at] = '-';
    fault(step, what, text + at);
}

/* What is to be seen after a step. */
typedef struct sight {
    const char *says;           /* below the view */
    int first, last;            /* the chosen days of May, 0 for none */
    int shown_first, shown_last; /* the days that are filled: the chosen ones, or while the other end is open those up to the pointer */
    const char *header;
    im_calendar_zoom zoom;
    int focus;
    bool ring;                  /* the focus is drawn, as after a key and for a screen reader, and not after a press */
} sight;

/* Whether the pointer, in the middle of what it was put on, is over this. */
static bool is_under(im_rect at, im_rect pointed) {
    const im_fixed x = pointed.left / 2 + pointed.right / 2, y = pointed.top / 2 + pointed.bottom / 2;
    return x >= at.left && x < at.right && y >= at.top && y < at.bottom;
}

static void words_picture(const char *step, const char *what, im_rect at, bool others, bool only) {
    const int count = changed(g_before, at, 0);
    if (others && count < 20) number_fault(step, what, count);
    if (!others && only && count) number_fault(step, what, count);
}

enum { RING = 100 }; /* pixels that a ring has at least */
static im_rect ring_place(int focus) {
    const im_rect at = focus < 0 ? part(focus == ON_HEADER ? IM_CALENDAR_PART_HEADER : focus == ON_PREVIOUS ? IM_CALENDAR_PART_PREVIOUS : IM_CALENDAR_PART_NEXT) : day(focus);
    const im_fixed out = 4 * IM_ONE; /* a ring stands around what has the focus */
    return (im_rect){at.left - out, at.top - out, at.right + out, at.bottom + out};
}

/* Waits until nothing moves and holds everything that a user or a screen reader can tell against `is`: the words, the days, the header, the zoom
   and the focus, and then the picture against that of the step before. Words that stayed are the same to the pixel. The days of May are held against
   the last picture of May, over other pages and zooms: a day whose fill, mark or ring is another looks another way, and every other day is the same. */
static void stands(sight is) {
    static sight was = {.says = "", .header = ""};
    static im_rect was_over;
    static struct { sight is; im_rect over; int today; } may; /* the last picture of May */
    const char *const step = g_open;
    const im_calendar_view *view = &g_it->page.view;
    char text[128], peer[256];
    size_t length = 0, runs = 0;
    int32_t on = 0;
    im_peer_info line;
    if (!step) {
        fault(is.says, "no step", "");
        return;
    }
    rest(step);
    (void)im_calendar_view_header(view, text, sizeof text);
    if (!same(text, is.header)) fault(step, "header", text);
    if (!same(g_it->page.says, is.says)) fault(step, "words", g_it->page.says);
    if (im_peer_compute_name(&g_it->page.peers, g_it->page.line, peer, sizeof peer, &length) != IM_PEER_OK || !same(peer, is.says)) fault(step, "words of the peer", peer);
    if (im_peer_compute_name(&g_it->page.peers, view->part_peers[0], peer, sizeof peer, &length) != IM_PEER_OK || !same(peer, is.header)) fault(step, "header of the peer", peer);
    if (view->zoom != is.zoom) fault(step, "zoom", view->zoom == IM_CALENDAR_ZOOM_MONTH ? "month" : view->zoom == IM_CALENDAR_ZOOM_YEAR ? "year" : "decade");
    const im_calendar_run *days = im_calendar_view_chosen(view, &runs);
    if (runs != (is.first ? 1u : 0u)) number_fault(step, "runs of chosen days", (int)runs);
    else if (runs && (days->first != MAY + is.first || days->last != MAY + is.last)) number_fault(step, "chosen from May", days->first - MAY);
    const int focus = !view->has_focus ? NOWHERE : im_calendar_view_focused_day(view, &on) ? on - MAY : ON_HEADER + (int)view->focus;
    if (focus != is.focus) number_fault(step, "focus", focus);

    if (view->focus_seen != is.ring) fault(step, "focus", is.ring ? "is not drawn" : "is drawn");

    const im_rect header = part(IM_CALENDAR_PART_HEADER);
    const bool turned = !same(is.header, was.header);
    words_picture(step, "picture of the header", header, turned, !memcmp(&g_pointer, &was_over, sizeof was_over) && is.focus == was.focus);
    if (im_peer_get_info(&g_it->page.peers, g_it->page.line, &line) != IM_PEER_OK) fault(step, "words", "without a peer");
    else words_picture(step, "picture of the words", line.bounds, !same(is.says, was.says), true);
    const bool is_may = same(is.header, "May 2016");
    if (!turned && (is.ring != was.ring || (is.ring && is.focus != was.focus))) { /* the ring comes, goes, or goes elsewhere */
        const int left = was.ring ? changed(g_before, ring_place(was.focus), 0) : RING, came = is.ring ? changed(g_before, ring_place(is.focus), 0) : RING;
        if (left < RING) number_fault(step, "picture of where the focus was", left);
        if (came < RING) number_fault(step, "picture of the focus", came);
    }
    for (int one = 1; one <= 31 && is_may && may.today; one++) {
        const im_rect at = day(one);
        const int count = changed(g_may, at, 1);
        const bool filled = one >= is.shown_first && one <= is.shown_last, was_filled = one >= may.is.shown_first && one <= may.is.shown_last;
        const bool over = is_under(at, g_pointer), under = is_under(at, may.over);
        if (filled != was_filled || (one == g_day) != (one == may.today)) {
            if (count < 100) number_fault(step, "picture of a day that changes, May", one);
        } else if (count && over == under && (is.ring && one == is.focus) == (may.is.ring && one == may.is.focus) && !(filled && (is.shown_first != may.is.shown_first || is.shown_last != may.is.shown_last))) {
            number_fault(step, "picture of a day that stays, May", one);
        }
    }
    if (turned) {
        const im_rect all = im_calendar_view_under(view);
        const int count = changed(g_before, all, 0);
        if (count < 1000) number_fault(step, "picture of the page", count);
    }
    was = is;
    was_over = g_pointer;
    memcpy(g_before, g_now, (size_t)g_width * (size_t)g_height * 4u);
    if (is_may) {
        may.is = is;
        may.over = g_pointer;
        may.today = g_day;
        memcpy(g_may, g_now, (size_t)g_width * (size_t)g_height * 4u);
    }
    g_open = NULL;
}

static void back_to_may(const char *step) {
    begin(step);
    im_calendar_view_show(&g_it->page.view, MAY + 6, im_host_now_ms(&g_it->host));
}

static void script(void) {
    const im_calendar_zoom month = IM_CALENDAR_ZOOM_MONTH, year = IM_CALENDAR_ZOOM_YEAR, decade = IM_CALENDAR_ZOOM_DECADE;
    const char *const three = "May 4, 2016 to May 6, 2016: 3 days", *const twenty = "From May 20, 2016 to?";
    begin("at first");
    stands((sight){"Choose the first day", 0, 0, 0, 0, "May 2016", month, NOWHERE, false});

    click("one end", day(4));
    stands((sight){"From May 4, 2016 to?", 4, 4, 4, 4, "May 2016", month, 4, false});
    begin("the days up to the pointer");
    point(day(6));
    stands((sight){"From May 4, 2016 to?", 4, 4, 4, 6, "May 2016", month, 4, false});
    click("the other end", day(6));
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, 6, false});

    click("another range", day(20));
    stands((sight){twenty, 20, 20, 20, 20, "May 2016", month, 20, false});
    click("over a day that nobody can choose", day(28));
    stands((sight){"May 26, 2016 can not be chosen", 20, 20, 20, 28, "May 2016", month, 28, false});
    key("Escape", VK_ESCAPE);
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, 28, false});

    click("the next page", part(IM_CALENDAR_PART_NEXT));
    stands((sight){three, 4, 6, 4, 6, "June 2016", month, ON_NEXT, false});
    click("the page before", part(IM_CALENDAR_PART_PREVIOUS));
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, ON_PREVIOUS, false});
    begin("the wheel");
    POINT at = {(short)LOWORD(middle(day(11))), (short)HIWORD(middle(day(11)))};
    ClientToScreen(native(), &at);
    for (int i = 0; i < 6; i++) SendMessageW(native(), WM_MOUSEWHEEL, MAKEWPARAM(0, -WHEEL_DELTA), MAKELPARAM(at.x, at.y));
    stands((sight){three, 4, 6, 4, 6, "June 2016", month, ON_PREVIOUS, false});
    back_to_may("back");
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, ON_PREVIOUS, false});

    click("out to the year", part(IM_CALENDAR_PART_HEADER));
    stands((sight){three, 4, 6, 4, 6, "2016", year, ON_HEADER, false});
    /* The header goes off here, and the arrow beside it takes the focus, as in WinUI. */
    click("out to the decade", part(IM_CALENDAR_PART_HEADER));
    stands((sight){three, 4, 6, 4, 6, "2010 - 2019", decade, ON_PREVIOUS, false});
    click("in to a year", item(MAY + 366));
    stands((sight){three, 4, 6, 4, 6, "2017", year, 365 + 6, false});
    click("in to a month", item(MAY + 366 + 62));
    stands((sight){three, 4, 6, 4, 6, "July 2017", month, 365 + 61 + 6, false});
    back_to_may("back again");
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, 6, false});

    im_calendar_view *view = &g_it->page.view;
    const im_calendar_items items = im_calendar_view_items(view, IM_CALENDAR_ZOOM_MONTH);
    const im_peer_id on_ten = view->item_peers[im_calendar_items_find(&items, MAY + 10) - view->peer_first];
    begin("a screen reader goes to a day");
    if (!calendar_uia_focus(g_window, &g_it->page.peers, on_ten, g_it)) fault(g_open, "a screen reader", "can not focus a day");
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, 10, true});
    begin("a screen reader goes to an arrow");
    if (!calendar_uia_focus(g_window, &g_it->page.peers, view->part_peers[IM_CALENDAR_PART_NEXT], g_it)) fault(g_open, "a screen reader", "can not focus an arrow");
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, ON_NEXT, true});
    key("and Space on an arrow", VK_SPACE);
    stands((sight){three, 4, 6, 4, 6, "June 2016", month, ON_NEXT, true});
    back_to_may("back once more");
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, ON_NEXT, true});

    begin("the next day begins");
    g_day = 18;
    stands((sight){three, 4, 6, 4, 6, "May 2016", month, ON_NEXT, true});
}

static bool walk_run(im_window *window, bool one_frame) {
    (void)one_frame;
    g_it = window->user;
    g_window = window;
    g_paint = window->paint;
    window->paint = walk_paint;
    if (!im_window_open(window, true)) return false;
    InvalidateRect(native(), NULL, FALSE);
    UpdateWindow(native());
    if (g_now && g_it->open) {
        script();
        if (g_open) fault(g_open, "was not looked at", "");
    } else fault("open", "no frame", "");
    if (window->state) PostMessageW(native(), WM_CLOSE, 0, 0);
    return im_window_run_loop();
}

int im_main(void) {
    const int result = gallery_main();
    im_free(g_before);
    im_free(g_may);
    im_free(g_now);
    if (!result && !g_faults) im_print("gallery --calendar was worked to its end\n");
    return result ? 90 + result : g_faults;
}
