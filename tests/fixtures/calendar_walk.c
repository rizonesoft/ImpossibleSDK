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
static uint32_t *g_before, *g_now; /* the last frame of the step before, and the newest one */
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
        im_free(g_now);
        g_width = canvas->width;
        g_height = canvas->height;
        g_before = im_alloc((size_t)g_width * (size_t)g_height * 4u);
        g_now = im_alloc((size_t)g_width * (size_t)g_height * 4u);
        if (!g_before || !g_now) ExitProcess(9);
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

static void keep(void) { memcpy(g_before, g_now, (size_t)g_width * (size_t)g_height * 4u); }

static void click(const char *step, im_rect at) {
    keep();
    Sleep(GetDoubleClickTime() + 20u); /* each click is one of its own */
    SendMessageW(native(), WM_MOUSEMOVE, 0, middle(at));
    SendMessageW(native(), WM_LBUTTONDOWN, MK_LBUTTON, middle(at));
    SendMessageW(native(), WM_LBUTTONUP, 0, middle(at));
    rest(step);
}

static void key(const char *step, WPARAM which) {
    keep();
    SendMessageW(native(), WM_KEYDOWN, which, 1);
    SendMessageW(native(), WM_KEYUP, which, (LPARAM)0xC0000001);
    rest(step);
}

/* How many pixels of a place are others than after the step before. */
static int changed(im_rect at) {
    int count = 0;
    for (int y = (int)((float)at.top / (float)IM_ONE * g_scale); y < (int)((float)at.bottom / (float)IM_ONE * g_scale) && y < g_height; y++)
        for (int x = (int)((float)at.left / (float)IM_ONE * g_scale); x < (int)((float)at.right / (float)IM_ONE * g_scale) && x < g_width; x++)
            if (x >= 0 && y >= 0) count += g_before[y * g_width + x] != g_now[y * g_width + x];
    return count;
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

/* What the page says, which days from `first` to `last` of May are chosen, where the view stands and where the focus is. */
static void stands(const char *step, const char *says, int first, int last, const char *header, im_calendar_zoom zoom, int focus) {
    const im_calendar_view *view = &g_it->page.view;
    char text[128], peer[256];
    size_t length = 0, runs = 0;
    int32_t on = 0;
    (void)im_calendar_view_header(view, text, sizeof text);
    if (!same(text, header)) fault(step, "header", text);
    if (!same(g_it->page.says, says)) fault(step, "words", g_it->page.says);
    if (im_peer_compute_name(&g_it->page.peers, g_it->page.line, peer, sizeof peer, &length) != IM_PEER_OK || !same(peer, says)) fault(step, "words of the peer", peer);
    if (im_peer_compute_name(&g_it->page.peers, view->part_peers[0], peer, sizeof peer, &length) != IM_PEER_OK || !same(peer, header)) fault(step, "header of the peer", peer);
    if (view->zoom != zoom) fault(step, "zoom", view->zoom == IM_CALENDAR_ZOOM_MONTH ? "month" : view->zoom == IM_CALENDAR_ZOOM_YEAR ? "year" : "decade");
    const im_calendar_run *days = im_calendar_view_chosen(view, &runs);
    if (runs != (first ? 1u : 0u)) number_fault(step, "runs of chosen days", (int)runs);
    else if (runs && (days->first != MAY + first || days->last != MAY + last)) number_fault(step, "chosen from May", days->first - MAY);
    const int is = !view->has_focus ? NOWHERE : im_calendar_view_focused_day(view, &on) ? on - MAY : ON_HEADER + (int)view->focus;
    if (is != focus) number_fault(step, "focus", is);
}
#define SEEN(step, what) do { if (!(what)) fault(step, "not in the frame:", #what); } while (0)

static void script(void) {
    const char *const three = "May 4, 2016 to May 6, 2016: 3 days", *step = "at first";
    rest(step);
    stands(step, "Choose the first day", 0, 0, "May 2016", IM_CALENDAR_ZOOM_MONTH, NOWHERE);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 100);

    click(step = "one end", day(4));
    stands(step, "From May 4, 2016 to?", 4, 4, "May 2016", IM_CALENDAR_ZOOM_MONTH, 4);
    SEEN(step, changed(day(4)) > 100 && !changed(day(12)));
    keep();
    SendMessageW(native(), WM_MOUSEMOVE, 0, middle(day(6)));
    rest(step = "the days up to the pointer");
    SEEN(step, changed(day(5)) > 100 && !changed(day(12)));
    click(step = "the other end", day(6));
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, 6);

    click(step = "another range", day(20));
    stands(step, "From May 20, 2016 to?", 20, 20, "May 2016", IM_CALENDAR_ZOOM_MONTH, 20);
    SEEN(step, changed(day(5)) > 100 && changed(day(20)) > 100);
    click(step = "over a day that nobody can choose", day(28));
    stands(step, "May 26, 2016 can not be chosen", 20, 20, "May 2016", IM_CALENDAR_ZOOM_MONTH, 28);
    key(step = "Escape", VK_ESCAPE);
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, 28);
    SEEN(step, changed(day(5)) > 100 && changed(day(20)) > 100);

    click(step = "the next page", part(IM_CALENDAR_PART_NEXT));
    stands(step, three, 4, 6, "June 2016", IM_CALENDAR_ZOOM_MONTH, ON_NEXT);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    click(step = "the page before", part(IM_CALENDAR_PART_PREVIOUS));
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, ON_PREVIOUS);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    const im_rect week = day(11);
    keep();
    for (int i = 0; i < 6; i++) {
        POINT at = {(short)LOWORD(middle(week)), (short)HIWORD(middle(week))};
        ClientToScreen(native(), &at);
        SendMessageW(native(), WM_MOUSEWHEEL, MAKEWPARAM(0, -WHEEL_DELTA), MAKELPARAM(at.x, at.y));
    }
    rest(step = "the wheel");
    stands(step, three, 4, 6, "June 2016", IM_CALENDAR_ZOOM_MONTH, ON_PREVIOUS);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    keep();
    im_calendar_view_show(&g_it->page.view, MAY + 6, im_host_now_ms(&g_it->host));
    rest(step = "back");
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, ON_PREVIOUS);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);

    click(step = "out to the year", part(IM_CALENDAR_PART_HEADER));
    stands(step, three, 4, 6, "2016", IM_CALENDAR_ZOOM_YEAR, ON_HEADER);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20 && changed(item(MAY + 6)) > 100);
    /* The header goes off here, and the arrow beside it takes the focus, as in WinUI. */
    click(step = "out to the decade", part(IM_CALENDAR_PART_HEADER));
    stands(step, three, 4, 6, "2010 - 2019", IM_CALENDAR_ZOOM_DECADE, ON_PREVIOUS);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    click(step = "in to a year", item(MAY + 366));
    stands(step, three, 4, 6, "2017", IM_CALENDAR_ZOOM_YEAR, 365 + 6);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    click(step = "in to a month", item(MAY + 366 + 62));
    stands(step, three, 4, 6, "July 2017", IM_CALENDAR_ZOOM_MONTH, 365 + 61 + 6);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    im_calendar_view_show(&g_it->page.view, MAY + 6, im_host_now_ms(&g_it->host));
    rest(step = "back again");
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, 6);

    im_calendar_view *view = &g_it->page.view;
    const im_calendar_items items = im_calendar_view_items(view, IM_CALENDAR_ZOOM_MONTH);
    const im_peer_id on_ten = view->item_peers[im_calendar_items_find(&items, MAY + 10) - view->peer_first];
    keep();
    if (!calendar_uia_focus(g_window, &g_it->page.peers, on_ten, g_it)) fault(step, "a screen reader", "can not focus a day");
    rest(step = "a screen reader goes to a day");
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, 10);
    SEEN(step, changed(day(10)) > 20);
    if (!calendar_uia_focus(g_window, &g_it->page.peers, view->part_peers[IM_CALENDAR_PART_NEXT], g_it)) fault(step, "a screen reader", "can not focus an arrow");
    rest(step = "a screen reader goes to an arrow");
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, ON_NEXT);
    key(step = "and Space on an arrow", VK_SPACE);
    stands(step, three, 4, 6, "June 2016", IM_CALENDAR_ZOOM_MONTH, ON_NEXT);
    SEEN(step, changed(part(IM_CALENDAR_PART_HEADER)) > 20);
    im_calendar_view_show(view, MAY + 6, im_host_now_ms(&g_it->host));
    rest(step = "back once more");
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, ON_NEXT);

    keep();
    g_day = 18;
    rest(step = "the next day begins");
    stands(step, three, 4, 6, "May 2016", IM_CALENDAR_ZOOM_MONTH, ON_NEXT);
    SEEN(step, changed(day(17)) > 100 && changed(day(18)) > 100 && !changed(day(12)));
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
    if (g_now && g_it->open) script();
    else fault("open", "no frame", "");
    if (window->state) PostMessageW(native(), WM_CLOSE, 0, 0);
    return im_window_run_loop();
}

int im_main(void) {
    const int result = gallery_main();
    im_free(g_before);
    im_free(g_now);
    if (!result && !g_faults) im_print("gallery --calendar was worked to its end\n");
    return result ? 90 + result : g_faults;
}
