/* Impossible UI: compiled WinUI CalendarView control. Portable, see calendar_view.h.
   Its picture is in ../calendar_view_paint.c and its automation peers are in ../calendar_view_peer.c. */
#include "calendar_view.h"
#include "../calendar_view_internal.h"
#include "../theme.h"

enum { VK_PAGE_UP = 0x21, VK_PAGE_DOWN = 0x22, VK_END = 0x23, VK_HOME = 0x24 };

/* The rows that a scroller counts at a time, and their length. */
#define ROWS_MOST 512
#define LONG_MOST (30000 * (int64_t)IM_ONE)
/* No view is larger, so that a scroller has room for six pages of the largest. */
#define SIDE_MOST (8000 * IM_ONE)
/* A rest of a division is no part of a row. */
#define ROW_REST (IM_ONE / 16)
#define TOLD_MOST 16
#define SECOND_CLICK_MS 500u
#define SECOND_CLICK_WAY (4 * IM_ONE)
#define YEAR_COLUMNS 4

/* TELL_AGAIN: the view changed while somebody was told, so the peers are behind. */
enum { TELL_CHOSEN = 1u, TELL_BLOCKED = 2u, TELL_AGAIN = 4u };

const im_calendar_view_parts im_calendar_view_zooms[3] = {
    {"Month", "MonthView", "MonthViewTransform"},
    {"Year", "YearViewScrollViewer", "YearViewTransform"},
    {"Decade", "DecadeViewScrollViewer", "DecadeViewTransform"},
};

const char *im_template_calendar_view(void) {
    return IM_CALENDAR_VIEW_TEMPLATE_KEY;
}

static im_fixed larger(im_fixed a, im_fixed b) { return a > b ? a : b; }
static int32_t held(int64_t value, int32_t low, int32_t high) { return value < low ? low : value > high ? high : (int32_t)value; }

static bool contains(im_rect r, im_fixed x, im_fixed y) {
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}

static im_rect common(im_rect a, im_rect b) {
    im_rect r = {larger(a.left, b.left), larger(a.top, b.top), a.right < b.right ? a.right : b.right, a.bottom < b.bottom ? a.bottom : b.bottom};
    return r.right <= r.left || r.bottom <= r.top ? (im_rect){0} : r;
}

/* The theme has the same sizes in its three parts. */
static const im_fixed *value_of(enum im_value_id id) { return im_theme_values[IM_LIGHT][id]; }

/* ---- what is counted ---- */

im_calendar_items im_calendar_view_items(const im_calendar_view *ctl, im_calendar_zoom zoom) {
    return (im_calendar_items){.calendar = ctl->names->calendar, .zoom = zoom, .least = ctl->least, .most = ctl->most};
}

int32_t im_calendar_view_row(const im_calendar_view *ctl, im_calendar_zoom zoom, int32_t item, int32_t *column) {
    const im_calendar_panel *p = &ctl->panels[zoom];
    const int64_t place = (int64_t)item + p->lead;
    const int64_t row = place >= 0 ? place / p->columns : -((p->columns - 1 - place) / p->columns);
    if (column) *column = (int32_t)(place - row * p->columns);
    return (int32_t)row;
}

bool im_calendar_view_seen(const im_calendar_view *ctl, im_calendar_zoom zoom, int32_t *first, int32_t *last) {
    const im_calendar_panel *p = &ctl->panels[zoom];
    const im_scroller_axis *a = &p->scroller.axis[IM_SCROLLER_Y];
    if (!ctl->laid_out || p->cell_h <= 0 || a->viewport <= 0) return false;
    const im_fixed most = im_scroller_max(&p->scroller, IM_SCROLLER_Y), offset = held(a->offset, 0, most);
    const int64_t from = p->base + ((int64_t)offset + ROW_REST) / p->cell_h, to = p->base + ((int64_t)offset + a->viewport - ROW_REST) / p->cell_h;
    *first = held(from * p->columns - p->lead, 0, p->count - 1);
    *last = held((to + 1) * p->columns - p->lead - 1, *first, p->count - 1);
    return true;
}

/* CanPanelShowFullScope: whether a whole page is seen wherever it begins in its row. */
static bool shows_a_page(const im_calendar_view *ctl, im_calendar_zoom zoom) {
    const im_calendar_panel *p = &ctl->panels[zoom];
    const im_calendar_items items = im_calendar_view_items(ctl, zoom);
    return (p->rows - 1) * p->columns + 1 >= im_calendar_items_longest(&items);
}

bool im_calendar_view_day_blocked(const im_calendar_view *ctl, int32_t day) {
    return im_calendar_runs_find(ctl->blocked, ctl->blocked_count, day, day) != NULL;
}

/* The parts of the caller's room. */
static im_calendar_run *choices_of(const im_calendar_view *ctl) { return ctl->room + ctl->capacity; }
static im_calendar_run *told_of(const im_calendar_view *ctl) { return ctl->room + 2 * ctl->capacity; }
static im_calendar_run *added_of(const im_calendar_view *ctl) { return ctl->room + 3 * ctl->capacity; }
static im_calendar_run *removed_of(const im_calendar_view *ctl) { return ctl->room + 5 * ctl->capacity; }

bool im_calendar_view_preview(const im_calendar_view *ctl, im_calendar_run *days) {
    if (ctl->selection != IM_CALENDAR_SELECT_RANGE || !ctl->range_open) return false;
    const bool back = ctl->range_ahead < ctl->range_first;
    *days = (im_calendar_run){back ? ctl->range_ahead : ctl->range_first, back ? ctl->range_first : ctl->range_ahead};
    return true;
}

bool im_calendar_view_day_chosen(const im_calendar_view *ctl, int32_t day) {
    im_calendar_run days;
    if (im_calendar_view_preview(ctl, &days)) return day >= days.first && day <= days.last;
    return im_calendar_runs_find(ctl->room, ctl->chosen_count, day, day) != NULL;
}

bool im_calendar_view_by_finger(const im_calendar_view *ctl) {
    return ctl->panels[ctl->zoom].scroller.dragging;
}

/* ---- where things stand ---- */

/* What is left to right in the view's own coordinates, in those of the window. */
static im_rect viewport_of(const im_calendar_view *ctl, im_calendar_zoom zoom);
static im_rect placed(const im_calendar_view *ctl, im_rect r) {
    const im_rect b = ctl->bounds;
    if (ctl->flow_rtl) return (im_rect){b.right - r.right, b.top + r.top, b.right - r.left, b.top + r.bottom};
    return (im_rect){b.left + r.left, b.top + r.top, b.left + r.right, b.top + r.bottom};
}

/* The same for the days and their names, which run the way that their language runs, whatever the window does (UpdateFlowDirectionForView). */
static im_rect placed_day(const im_calendar_view *ctl, im_rect r) {
    if (ctl->flow_rtl == ctl->days_rtl) return placed(ctl, r);
    const im_rect v = viewport_of(ctl, IM_CALENDAR_ZOOM_MONTH);
    return placed(ctl, (im_rect){v.left + v.right - r.right, r.top, v.left + v.right - r.left, r.bottom});
}

/* The width inside of the border, which is never less than seven days take: a view that is narrower shows only its beginning. */
static im_fixed inner_width(const im_calendar_view *ctl) {
    return larger(ctl->bounds.right - ctl->bounds.left - 2 * IM_ONE, 7 * ctl->metrics.item_w[IM_CALENDAR_ZOOM_MONTH]);
}

/* The line under the header is one unit high, after the header and the border. */
static im_fixed under_line(const im_calendar_view *ctl) { return ctl->metrics.header + 2 * IM_ONE; }

/* Where items scroll, in the view's own coordinates. WeekDayNames has a margin of 2, 2, 2, 0 and each panel one of 2. */
static im_rect viewport_of(const im_calendar_view *ctl, im_calendar_zoom zoom) {
    const im_fixed top = under_line(ctl) + 2 * IM_ONE + (zoom == IM_CALENDAR_ZOOM_MONTH ? ctl->metrics.weekday_h + 2 * IM_ONE : 0);
    const im_fixed bottom = ctl->bounds.bottom - ctl->bounds.top - 3 * IM_ONE;
    return (im_rect){3 * IM_ONE, top, inner_width(ctl) - IM_ONE, larger(bottom, top)};
}

im_rect im_calendar_view_under(const im_calendar_view *ctl) {
    const im_rect b = ctl->bounds;
    return common((im_rect){b.left + IM_ONE, b.top + under_line(ctl), b.right - IM_ONE, b.bottom - IM_ONE}, b);
}

im_rect im_calendar_view_viewport(const im_calendar_view *ctl, im_calendar_zoom zoom) {
    return common(placed(ctl, viewport_of(ctl, zoom)), im_calendar_view_under(ctl));
}

/* WinUI's layout rounding: the nearest whole pixel, in units again. */
static int64_t on_pixel(const im_calendar_view *ctl, int64_t at) {
    const int64_t pixel = (at * ctl->scale + (INT64_C(1) << 31)) >> 32;
    return (pixel << 32) / ctl->scale;
}

im_rect im_calendar_view_weekday_rect(const im_calendar_view *ctl, int column) {
    const im_rect v = viewport_of(ctl, IM_CALENDAR_ZOOM_MONTH);
    const int64_t all = v.right - v.left;
    const im_fixed top = under_line(ctl) + 2 * IM_ONE;
    const im_fixed left = (im_fixed)on_pixel(ctl, v.left + all * column / 7 + IM_ONE), wide = (im_fixed)on_pixel(ctl, all / 7 - 2 * IM_ONE);
    return placed_day(ctl, (im_rect){left, top + IM_ONE, left + wide, top + ctl->metrics.weekday_h - IM_ONE});
}

/* The room round the month or the year of a cell: 9 on each side, and where that leaves no square, less above and below down to 1
   or, once that is not enough, more at the sides, and the other way round (CalendarViewBaseItem::OnSizeChanged). */
static void round_out(im_fixed wide, im_fixed high, im_fixed step, im_fixed *across, im_fixed *along) {
    const im_fixed least = IM_ONE;
    im_fixed more = (wide - 2 * *across) - (high - 2 * *along);
    if (more < 0 ? -more <= step : more <= step) return;
    im_fixed *less = more > 0 ? along : across, *other = more > 0 ? across : along;
    if (more < 0) more = -more;
    const im_fixed give = more / 2 < *less - least ? more / 2 : *less - least;
    *less -= give;
    more -= 2 * give;
    if (more > step) *other += more / 2;
}

im_rect im_calendar_view_item_rect(const im_calendar_view *ctl, im_calendar_zoom zoom, int32_t item) {
    const im_calendar_panel *p = &ctl->panels[zoom];
    const im_rect v = viewport_of(ctl, zoom);
    int32_t column;
    const int64_t row = (int64_t)im_calendar_view_row(ctl, zoom, item, &column) - p->base, x = v.left + (int64_t)p->cell_w * column, y = row * p->cell_h;
    int64_t left, top, wide, high;
    if (zoom == IM_CALENDAR_ZOOM_MONTH) {
        left = on_pixel(ctl, x + IM_ONE);
        top = on_pixel(ctl, y + IM_ONE);
        wide = on_pixel(ctl, p->cell_w - 2 * IM_ONE);
        high = on_pixel(ctl, p->cell_h - 2 * IM_ONE);
    } else {
        im_fixed across = 9 * IM_ONE, along = 9 * IM_ONE;
        round_out(p->cell_w, p->cell_h, (im_fixed)(((int64_t)IM_ONE << 16) / ctl->scale), &across, &along);
        left = x + across;
        top = y + along;
        wide = p->cell_w - 2 * across;
        high = p->cell_h - 2 * along;
    }
    /* Far down in the rows a number is too long for a place in the window, so the way that is scrolled comes off first. */
    top += (int64_t)v.top - p->scroller.axis[IM_SCROLLER_Y].offset;
    return placed_day(ctl, (im_rect){(im_fixed)left, held(top, INT32_MIN / 2, INT32_MAX / 2), (im_fixed)(left + wide), held(top + high, INT32_MIN / 2, INT32_MAX / 2)});
}

im_rect im_calendar_view_part_rect(const im_calendar_view *ctl, im_calendar_part part) {
    if (!ctl || !ctl->laid_out) return (im_rect){0};
    if (part == IM_CALENDAR_PART_ITEM) {
        const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
        return common(im_calendar_view_item_rect(ctl, ctl->zoom, im_calendar_items_find(&items, ctl->shown)), im_calendar_view_viewport(ctl, ctl->zoom));
    }
    if (part < IM_CALENDAR_PART_HEADER || part > IM_CALENDAR_PART_NEXT) return (im_rect){0};
    /* From the right: the margin of 7 and an arrow, then 3 and 3 between it and the other one, and the header with 3 and 3 more. */
    const im_fixed *head = value_of(IM_VALUE_CalendarViewHeaderNavigationButtonMargin), *back = value_of(IM_VALUE_CalendarViewNavigationPreviousButtonMargin),
                   *on = value_of(IM_VALUE_CalendarViewNavigationNextButtonMargin);
    const im_fixed end = inner_width(ctl) + IM_ONE, top = IM_ONE + head[1], bottom = IM_ONE + ctl->metrics.header - head[3], w = ctl->metrics.arrow_w;
    const im_fixed next = end - on[2] - w, previous = next - on[0] - back[2] - w;
    im_rect r = {next, top, next + w, bottom};
    if (part == IM_CALENDAR_PART_PREVIOUS) r = (im_rect){previous, top, previous + w, bottom};
    if (part == IM_CALENDAR_PART_HEADER) r = (im_rect){IM_ONE + head[0], top, previous - back[0] - head[2], bottom};
    return common(placed(ctl, r), ctl->bounds);
}

im_rect im_calendar_view_day_rect(const im_calendar_view *ctl, int32_t day) {
    if (!ctl || !ctl->laid_out || ctl->zoom != IM_CALENDAR_ZOOM_MONTH || day < ctl->least || day > ctl->most) return (im_rect){0};
    return common(im_calendar_view_item_rect(ctl, IM_CALENDAR_ZOOM_MONTH, day - ctl->least), im_calendar_view_viewport(ctl, IM_CALENDAR_ZOOM_MONTH));
}

/* The first day of the week that the program set, or else that of the language. */
static int weekday_of(const im_calendar_view *ctl) {
    const int own = ctl->names->first_weekday;
    return ctl->asked_weekday >= 0 ? ctl->asked_weekday : own >= 0 && own < 7 ? own : 0;
}

/* ---- the scrollers ---- */

static int32_t rows_at_a_time(const im_calendar_panel *p) {
    int64_t rows = LONG_MOST / p->cell_h;
    if (rows > ROWS_MOST) rows = ROWS_MOST;
    return p->all_rows < rows ? p->all_rows : (int32_t)rows;
}

/* Optional snap points: a page begins at each of them, or a row where no page fits (UpdateSnapPoints). */
static void set_points(im_calendar_view *ctl, im_calendar_zoom zoom) {
    im_calendar_panel *p = &ctl->panels[zoom];
    im_scroller_snap snap = {.align = IM_SCROLLER_ALIGN_NEAR, .reach = IM_SCROLLER_CHANGE_REACH};
    p->point_count = 0;
    if (shows_a_page(ctl, zoom)) {
        const im_calendar_items items = im_calendar_view_items(ctl, zoom);
        im_calendar_page page = im_calendar_items_page(&items, held((int64_t)p->base * p->columns - p->lead, 0, p->count - 1));
        do {
            const int64_t row = (int64_t)im_calendar_view_row(ctl, zoom, larger(page.first, 0), NULL) - p->base;
            if (page.first >= p->count || row >= p->base_rows) break;
            if (row >= 0) p->points[p->point_count++] = (im_fixed)(row * p->cell_h);
        } while (p->point_count < IM_CALENDAR_VIEW_POINTS && im_calendar_items_next_page(&items, page, true, &page));
        snap.values = p->points;
        snap.count = p->point_count;
    } else {
        snap.interval = p->cell_h;
        snap.end = (im_fixed)((int64_t)p->base_rows * p->cell_h);
    }
    im_scroller_set_snap(&p->scroller, IM_SCROLLER_Y, &snap);
}

/* Let the scroller count from another row. What is seen stays. */
static void count_from(im_calendar_view *ctl, im_calendar_zoom zoom, int32_t base) {
    im_calendar_panel *p = &ctl->panels[zoom];
    base = held(base, 0, p->all_rows - p->base_rows);
    if (base == p->base) return;
    im_scroller_recount(&p->scroller, IM_SCROLLER_Y, held(((int64_t)p->base - base) * p->cell_h, INT32_MIN / 2, INT32_MAX / 2));
    p->base = base;
    set_points(ctl, zoom);
}

/* Keep room on both sides of what is seen, `now` or once a side has become short. */
static void keep_room(im_calendar_view *ctl, im_calendar_zoom zoom, bool now) {
    im_calendar_panel *p = &ctl->panels[zoom];
    if (p->cell_h <= 0 || p->base_rows >= p->all_rows) return;
    const int32_t at = p->scroller.axis[IM_SCROLLER_Y].offset / p->cell_h;
    if (now || at < p->base_rows / 4 || at > p->base_rows - p->base_rows / 4 - p->rows) count_from(ctl, zoom, p->base + at - p->base_rows / 2);
}

/* Begin the view with a row, at once. */
static void begin_with(im_calendar_view *ctl, im_calendar_zoom zoom, int32_t row) {
    im_calendar_panel *p = &ctl->panels[zoom];
    im_scroller_stop(&p->scroller);
    const int32_t base = held((int64_t)row - p->base_rows / 2, 0, p->all_rows - p->base_rows);
    if (base != p->base) {
        p->base = base;
        set_points(ctl, zoom);
    }
    const int64_t to = ((int64_t)row - p->base) * p->cell_h;
    p->scroller.axis[IM_SCROLLER_Y].offset = held(to, 0, im_scroller_max(&p->scroller, IM_SCROLLER_Y));
}

/* BringDisplayDateIntoView: the page of the day begins the view, or its row where no page fits. */
static void bring(im_calendar_view *ctl, im_calendar_zoom zoom) {
    const im_calendar_items items = im_calendar_view_items(ctl, zoom);
    int32_t item = im_calendar_items_find(&items, ctl->shown);
    if (shows_a_page(ctl, zoom)) item = larger(im_calendar_items_page(&items, item).first, 0);
    begin_with(ctl, zoom, im_calendar_view_row(ctl, zoom, item, NULL));
}

/* Work out one zoom anew. */
static void arrange_zoom(im_calendar_view *ctl, im_calendar_zoom zoom) {
    im_calendar_panel *p = &ctl->panels[zoom];
    const im_calendar_items items = im_calendar_view_items(ctl, zoom);
    const im_rect v = viewport_of(ctl, zoom);
    const im_fixed wide = v.right - v.left, high = v.bottom - v.top, least_w = ctl->metrics.item_w[zoom], least_h = ctl->metrics.item_h[zoom];
    if (zoom == IM_CALENDAR_ZOOM_MONTH) {
        p->columns = 7;
        p->cell_w = larger(wide / 7, least_w);
        p->cell_h = larger(high / ctl->weeks, least_h);
        p->rows = held(((int64_t)high + ROW_REST) / p->cell_h, 1, ctl->weeks);
        p->lead = (im_calendar_weekday(ctl->least) - ctl->first_weekday + 7) % 7;
    } else {
        p->columns = held(wide / least_w, 1, YEAR_COLUMNS);
        p->rows = held(high / least_h, 1, YEAR_COLUMNS);
        p->cell_w = larger(wide / p->columns, least_w);
        p->cell_h = larger(high / p->rows, least_h);
        p->lead = 0;
    }
    p->count = im_calendar_items_count(&items);
    p->all_rows = (p->lead + p->count + p->columns - 1) / p->columns;
    p->base_rows = rows_at_a_time(p);
    p->base = held(p->base, 0, p->all_rows - p->base_rows);
    im_scroller_stop(&p->scroller);
    im_scroller_resize(&p->scroller, wide, high, wide, (im_fixed)((int64_t)p->base_rows * p->cell_h));
    set_points(ctl, zoom);
}

static void arrange(im_calendar_view *ctl) {
    if (!ctl->laid_out) return;
    for (int i = 0; i < 3; i++) {
        arrange_zoom(ctl, (im_calendar_zoom)i);
        bring(ctl, (im_calendar_zoom)i);
    }
}

/* ---- its text ---- */

static bool text_size(const im_calendar_view *ctl, const im_calendar_fonts *f, const im_font *font, im_fixed size, const char *text, size_t len, im_fixed *w, im_fixed *h) {
    const im_text_style style = {.font = font, .font_size = (im_fixed)(((int64_t)size * ctl->text_scale) >> 16), .fallback = f->fallback, .kerning = true, .base_dir = IM_BIDI_BASE_AUTO};
    return im_text_layout_measure(f->alloc, text, len, &style, w, h) && *w >= 0 && *h >= 0;
}

/* Up to the next whole unit, as the boxes of WinUI's text are. */
static im_fixed whole(im_fixed v) { return (im_fixed)(((int64_t)v + IM_ONE - 1) & ~(int64_t)(IM_ONE - 1)); }

im_fixed im_calendar_view_heading_line(const im_font *font, im_fixed size) {
    return im_font_scale_units(font, font->hhea_height ? font->hhea_height : font->metrics.ascent - font->metrics.descent, size);
}

/* The least cell of a zoom: its widest name with the border of 1, and at least 40 for a day (DetermineTheBiggestItemSize). */
static bool measure_items(const im_calendar_view *ctl, const im_calendar_names *names, im_calendar_zoom zoom, im_calendar_metrics *m) {
    const bool days = zoom == IM_CALENDAR_ZOOM_MONTH;
    const im_fixed size = *value_of(days ? IM_VALUE_CalendarViewDayItemFontSize : IM_VALUE_CalendarViewMonthYearItemFontSize);
    const int strings = days ? 31 : zoom == IM_CALENDAR_ZOOM_YEAR ? 14 : 10;
    im_fixed wide = 0, high = 0, w, h;
    char text[IM_CALENDAR_NAME_MAX];
    for (int i = 0; i < strings; i++) {
        const char *name = text;
        size_t len = 0;
        if (days) len = im_calendar_write_number(names, i + 1, text, sizeof text);
        else if (zoom == IM_CALENDAR_ZOOM_YEAR) {
            name = im_calendar_names_get(names, IM_CALENDAR_MONTH_SHORT + i);
            while (name[len]) len++;
        } else {
            int32_t day = ctl->today;
            (void)im_calendar_add(names->calendar, IM_CALENDAR_YEAR, ctl->today, i, &day);
            len = im_calendar_write(names, IM_CALENDAR_SAY_YEAR, day, text, sizeof text);
        }
        if (len > IM_CALENDAR_NAME_MAX) len = IM_CALENDAR_NAME_MAX;
        if (!text_size(ctl, &ctl->fonts, ctl->fonts.body, size, name, len, &w, &h)) return false;
        /* A name of 80 letters is cut and does not make the view as wide as itself. */
        if (w > 160 * IM_ONE) w = 160 * IM_ONE;
        wide = larger(wide, w);
        high = larger(high, h);
    }
    const im_fixed border = 2 * IM_ONE;
    if (days) {
        const im_fixed *margin = value_of(IM_VALUE_CalendarViewDayItemMargin);
        wide = larger(whole(wide) + border, IM_TOUCH_MIN_DIP * IM_ONE) + 2 * IM_ONE;
        high = larger(whole(high) + margin[1] + 4 * IM_ONE + border, IM_TOUCH_MIN_DIP * IM_ONE) + 2 * IM_ONE;
    } else {
        wide = whole(wide) + border + 18 * IM_ONE;
        high = whole(high) + border + 18 * IM_ONE;
    }
    m->item_w[zoom] = wide;
    m->item_h[zoom] = high;
    return true;
}

static im_fixed heading(const im_calendar_view *ctl, im_fixed size) {
    return whole(im_calendar_view_heading_line(ctl->fonts.semibold, (im_fixed)(((int64_t)size * ctl->text_scale) >> 16)));
}

static bool measure_text(const im_calendar_view *ctl, const im_calendar_names *names, im_calendar_metrics *m) {
    const im_fixed *margin = value_of(IM_VALUE_CalendarViewHeaderNavigationButtonMargin), *room = value_of(IM_VALUE_CalendarViewHeaderNavigationButtonPadding);
    m->header = margin[1] + room[1] + heading(ctl, *value_of(IM_VALUE_CalendarViewHeaderNavigationButtonFontSize)) + room[3] + margin[3] + 2 * IM_ONE;
    const im_fixed glyph = (im_fixed)(((int64_t)*value_of(IM_VALUE_CalendarViewNavigationButtonFontSize) * ctl->text_scale) >> 16);
    room = value_of(IM_VALUE_CalendarViewNavigationButtonPadding);
    m->arrow_w = whole(room[0] + glyph + room[2] + 2 * IM_ONE);
    room = value_of(IM_VALUE_CalendarViewWeekDayPadding);
    margin = value_of(IM_VALUE_CalendarViewWeekDayMargin);
    m->weekday_h = margin[1] + room[1] + heading(ctl, im_type_ramp(IM_TYPE_CAPTION)->font_size) + room[3] + margin[3];
    for (int i = 0; i < 3; i++) if (!measure_items(ctl, names, (im_calendar_zoom)i, m)) return false;
    return true;
}

/* ---- telling ---- */

/* While a listener is told for the sixteenth time in a row nothing more is changed, or two that answer each other would never end. */
static bool refuses(const im_calendar_view *ctl) { return ctl->telling && ctl->told_in_a_row >= TOLD_MOST; }

im_calendar_run im_calendar_view_page(const im_calendar_view *ctl) {
    if (!ctl) return (im_calendar_run){0, -1};
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    im_calendar_run days = {im_calendar_items_day(&items, ctl->page.first), im_calendar_items_day(&items, ctl->page.last)};
    /* A month or a year is counted from the first day of the limits, which can lie in the middle of one. */
    const im_calendar_unit unit = ctl->zoom == IM_CALENDAR_ZOOM_DECADE ? IM_CALENDAR_YEAR : IM_CALENDAR_MONTH;
    im_calendar_span span;
    if (im_calendar_span_of(items.calendar, unit, im_calendar_index_of(items.calendar, unit, days.first), &span)) days.first = held(span.first, ctl->least, ctl->most);
    if (im_calendar_span_of(items.calendar, unit, im_calendar_index_of(items.calendar, unit, days.last), &span)) days.last = held(span.last, ctl->least, ctl->most);
    return days;
}

size_t im_calendar_view_header(const im_calendar_view *ctl, char *out, size_t cap) {
    if (out && cap) out[0] = 0;
    if (!ctl) return 0;
    const im_calendar_run days = im_calendar_view_page(ctl);
    /* A month by its first day, a year by its last one, and ten years by both (CalendarViewGenerator*ViewHost::GetHeaderTextOfCurrentScope). */
    if (ctl->zoom == IM_CALENDAR_ZOOM_MONTH) return im_calendar_write(ctl->names, IM_CALENDAR_SAY_MONTH_YEAR, days.first, out, cap);
    if (ctl->zoom == IM_CALENDAR_ZOOM_YEAR) return im_calendar_write(ctl->names, IM_CALENDAR_SAY_YEAR, days.last, out, cap);
    char text[2 * IM_CALENDAR_NAME_MAX + 8];
    size_t n = im_calendar_write(ctl->names, IM_CALENDAR_SAY_YEAR, days.first, text, IM_CALENDAR_NAME_MAX);
    if (n >= IM_CALENDAR_NAME_MAX) n = 0;
    text[n++] = ' ';
    text[n++] = '-';
    text[n++] = ' ';
    size_t more = im_calendar_write(ctl->names, IM_CALENDAR_SAY_YEAR, days.last, text + n, IM_CALENDAR_NAME_MAX);
    if (more >= IM_CALENDAR_NAME_MAX) more = 0;
    n += more;
    size_t fits = cap ? (n < cap ? n : cap - 1) : 0;
    while (fits && fits < n && ((unsigned char)text[fits] & 0xC0u) == 0x80u) fits--;
    for (size_t i = 0; out && i < fits; i++) out[i] = text[i];
    if (out && cap) out[fits] = 0;
    return n;
}

static bool part_on(const im_calendar_view *ctl, im_calendar_part part) {
    int32_t first, last;
    if (!ctl->is_enabled) return false;
    if (part == IM_CALENDAR_PART_ITEM) return true;
    if (part == IM_CALENDAR_PART_HEADER) return ctl->zoom != IM_CALENDAR_ZOOM_DECADE;
    if (part == IM_CALENDAR_PART_NONE || !im_calendar_view_seen(ctl, ctl->zoom, &first, &last)) return false;
    return part == IM_CALENDAR_PART_PREVIOUS ? first > 0 : last + 1 < ctl->panels[ctl->zoom].count;
}

bool im_calendar_view_part_enabled(const im_calendar_view *ctl, im_calendar_part part) {
    return ctl && part >= IM_CALENDAR_PART_HEADER && part <= IM_CALENDAR_PART_ITEM && part_on(ctl, part);
}

static void im_state_buttons(im_calendar_view *ctl, uint32_t now_ms) {
    for (int i = 0; i < 3; i++) {
        const im_calendar_part part = (im_calendar_part)i;
        const bool down = ctl->pressed == part && (ctl->by_key || ctl->hovered == part || ctl->finger);
        const char *name = !part_on(ctl, part) ? "Disabled" : down ? "Pressed" : ctl->hovered == part ? "PointerOver" : "Normal";
        (void)im_engine_states_go_to(&ctl->buttons[i], name, now_ms);
    }
}

static void im_state_common(im_calendar_view *ctl, uint32_t now_ms) {
    (void)im_engine_states_go_to(&ctl->sm, ctl->is_enabled ? "Normal" : "Disabled", now_ms);
}

/* The item at a point of the window, or -1. */
static int32_t item_at(const im_calendar_view *ctl, im_fixed x, im_fixed y, bool finger) {
    const im_rect v = im_calendar_view_viewport(ctl, ctl->zoom);
    const im_calendar_panel *p = &ctl->panels[ctl->zoom];
    if (!ctl->laid_out || !contains(v, x, y) || p->cell_h <= 0) return -1;
    const im_rect own = viewport_of(ctl, ctl->zoom), whole_view = placed(ctl, own);
    const int64_t across = ctl->days_rtl ? (int64_t)whole_view.right - x : (int64_t)x - whole_view.left;
    const int64_t along = (int64_t)y - ctl->bounds.top - own.top + p->scroller.axis[IM_SCROLLER_Y].offset;
    if (across < 0 || along < 0 || across >= (int64_t)p->cell_w * p->columns) return -1;
    const int64_t item = (p->base + along / p->cell_h) * p->columns + across / p->cell_w - p->lead;
    if (item < 0 || item >= p->count) return -1;
    /* A finger reaches the whole cell, which is never less than 40 units wide and high. */
    return finger || contains(im_calendar_view_item_rect(ctl, ctl->zoom, (int32_t)item), x, y) ? (int32_t)item : -1;
}

/* What is at a point. The buttons come first, and for a finger they reach out to 40 units. */
static im_calendar_part part_at(const im_calendar_view *ctl, im_fixed x, im_fixed y, bool finger, int32_t *item) {
    *item = -1;
    if (!ctl->laid_out || (!finger && !contains(ctl->bounds, x, y))) return IM_CALENDAR_PART_NONE;
    for (int i = 0; i < 3; i++) if (contains(im_calendar_view_part_rect(ctl, (im_calendar_part)i), x, y)) return (im_calendar_part)i;
    *item = item_at(ctl, x, y, finger);
    if (*item >= 0) return IM_CALENDAR_PART_ITEM;
    for (int i = 0; finger && i < 3; i++)
        if (contains(im_touch_target(im_calendar_view_part_rect(ctl, (im_calendar_part)i), IM_TOUCH_MIN_DIP * IM_ONE), x, y)) return (im_calendar_part)i;
    return IM_CALENDAR_PART_NONE;
}

static void look_under_pointer(im_calendar_view *ctl) {
    ctl->hovered = ctl->over ? part_at(ctl, ctl->over_x, ctl->over_y, false, &ctl->hovered_item) : IM_CALENDAR_PART_NONE;
    if (ctl->hovered == IM_CALENDAR_PART_NONE) ctl->hovered_item = -1;
}

/* The day that a range would go to with the next choice. */
static void look_ahead(im_calendar_view *ctl, int32_t day) {
    if (ctl->range_open && ctl->zoom == IM_CALENDAR_ZOOM_MONTH) ctl->range_ahead = held(day, ctl->least, ctl->most);
}

static bool same_run(im_calendar_run a, im_calendar_run b) { return a.first == b.first && a.last == b.last; }

/* Tell what is still to be told, one after the other. The last thing that is done with the view: a listener may end it. */
static void tell(im_calendar_view *ctl) {
    if (ctl->telling) {
        ctl->pending |= TELL_AGAIN;
        return;
    }
    ctl->telling = true;
    ctl->told_in_a_row = 0;
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    for (;;) {
        ctl->pending &= ~TELL_AGAIN;
        if (!im_calendar_view_sync(ctl) || watch.ended) break;
        const im_calendar_run shown = im_calendar_view_page(ctl);
        im_calendar_event event = {.zoom = ctl->zoom, .shown = shown, .added = added_of(ctl), .removed = removed_of(ctl), .blocked = ctl->blocked_day};
        if (ctl->told_zoom != ctl->zoom || !same_run(shown, ctl->told_page)) {
            event.kind = IM_CALENDAR_EVENT_SHOWN;
            ctl->told_zoom = ctl->zoom;
            ctl->told_page = shown;
        } else if (ctl->pending & TELL_CHOSEN) {
            const size_t most = 2 * ctl->capacity;
            event.kind = IM_CALENDAR_EVENT_SELECTED;
            event.added_count = im_calendar_runs_minus(ctl->room, ctl->chosen_count, told_of(ctl), ctl->told_count, added_of(ctl), most);
            event.removed_count = im_calendar_runs_minus(told_of(ctl), ctl->told_count, ctl->room, ctl->chosen_count, removed_of(ctl), most);
            for (size_t i = 0; i < ctl->chosen_count; i++) told_of(ctl)[i] = ctl->room[i];
            ctl->told_count = ctl->chosen_count;
            ctl->pending &= ~TELL_CHOSEN;
            if (!event.added_count && !event.removed_count) continue;
        } else if (ctl->pending & TELL_BLOCKED) {
            event.kind = IM_CALENDAR_EVENT_BLOCKED;
            ctl->pending &= ~TELL_BLOCKED;
        } else if (ctl->pending & TELL_AGAIN && ctl->told_in_a_row < TOLD_MOST) {
            ctl->told_in_a_row++;
            continue;
        } else break;
        ctl->told_in_a_row++;
        const bool stays = event.kind == IM_CALENDAR_EVENT_SHOWN ? im_calendar_view_say_page(ctl)
                         : event.kind == IM_CALENDAR_EVENT_SELECTED ? im_calendar_view_say_chosen(ctl, &event) : im_calendar_view_say_blocked(ctl, event.blocked);
        if (!stays || watch.ended) break;
        if (ctl->on_event) ctl->on_event(ctl, &event, ctl->event_ctx);
        if (watch.ended) break;
    }
    if (!im_calendar_view_watch_end(ctl, &watch)) return;
    ctl->telling = false;
}

/* ---- what is chosen ---- */

/* The chosen days in order, from the choices as they were made. */
static void gather(im_calendar_view *ctl) {
    for (size_t i = 0; i < ctl->choice_count; i++) ctl->room[i] = choices_of(ctl)[i];
    ctl->chosen_count = ctl->choice_count;
    (void)im_calendar_runs_order(ctl->room, &ctl->chosen_count);
}

static void only(im_calendar_view *ctl, im_calendar_run days) {
    choices_of(ctl)[0] = days;
    ctl->choice_count = 1;
    gather(ctl);
    ctl->pending |= TELL_CHOSEN;
}

static void none(im_calendar_view *ctl) {
    ctl->choice_count = ctl->chosen_count = 0;
    ctl->range_begun = ctl->range_open = false;
    ctl->pending |= TELL_CHOSEN;
}

/* What the limits and the blocked days leave of a choice: its number of runs, of which the first `cap` are written. */
static size_t left_of(const im_calendar_view *ctl, im_calendar_run days, im_calendar_run *out, size_t cap) {
    if (days.first < ctl->least) days.first = ctl->least;
    if (days.last > ctl->most) days.last = ctl->most;
    if (days.first > days.last) return 0;
    const im_calendar_run *stop = im_calendar_runs_find(ctl->blocked, ctl->blocked_count, days.first, days.last);
    return im_calendar_runs_minus(&days, 1, stop, stop ? ctl->blocked_count - (size_t)(stop - ctl->blocked) : 0, out, cap);
}

static bool range_blocked(const im_calendar_view *ctl, im_calendar_run days) {
    return !ctl->range_over_blocked && im_calendar_runs_find(ctl->blocked, ctl->blocked_count, days.first, days.last);
}

/* A range with a blocked day in it is none, and what the limits leave of one is one still. */
static void prune_range(im_calendar_view *ctl) {
    if (ctl->chosen_count) {
        const im_calendar_run was = ctl->room[0], days = {was.first < ctl->least ? ctl->least : was.first, was.last > ctl->most ? ctl->most : was.last};
        if (days.first > days.last || range_blocked(ctl, was)) none(ctl);
        else {
            only(ctl, days);
            ctl->range_first = held(ctl->range_first, days.first, days.last);
        }
    }
    if (ctl->range_had && (ctl->range_before.first < ctl->least || ctl->range_before.last > ctl->most || range_blocked(ctl, ctl->range_before))) ctl->range_had = false;
    ctl->range_ahead = held(ctl->range_ahead, ctl->least, ctl->most);
}

/* Take what is not allowed any more out of the chosen days. False, and nothing has changed, when the rest does not fit. */
static bool prune(im_calendar_view *ctl) {
    if (ctl->selection == IM_CALENDAR_SELECT_RANGE) {
        prune_range(ctl);
        return true;
    }
    im_calendar_run *all = choices_of(ctl);
    size_t runs = 0, kept = 0;
    for (size_t i = 0; i < ctl->choice_count; i++) runs += left_of(ctl, all[i], NULL, 0);
    if (runs > ctl->capacity) return false;
    /* First without those of which nothing is left. Then from the last one on, each has at least its own place. */
    for (size_t i = 0; i < ctl->choice_count; i++) if (left_of(ctl, all[i], NULL, 0)) all[kept++] = all[i];
    ctl->choice_count = runs;
    while (kept--) {
        const im_calendar_run days = all[kept];
        const size_t parts = left_of(ctl, days, NULL, 0);
        runs -= parts;
        (void)left_of(ctl, days, &all[runs], parts);
    }
    gather(ctl);
    ctl->pending |= TELL_CHOSEN;
    return true;
}

/* One day more, after all the others. False when there is no room. */
static bool add_choice(im_calendar_view *ctl, int32_t day) {
    im_calendar_run *all = choices_of(ctl);
    const size_t n = ctl->choice_count;
    if (n && (int64_t)all[n - 1].last + 1 == day) all[n - 1].last = day;
    else if (n == ctl->capacity) return false;
    else all[ctl->choice_count++] = (im_calendar_run){day, day};
    gather(ctl);
    return true;
}

/* A chosen day less, which can make two runs of one. False when there is no room for them. */
static bool remove_choice(im_calendar_view *ctl, int32_t day) {
    im_calendar_run *all = choices_of(ctl);
    size_t at = 0;
    while (day < all[at].first || day > all[at].last) at++;
    if (all[at].first == all[at].last) {
        ctl->choice_count--;
        for (size_t i = at; i < ctl->choice_count; i++) all[i] = all[i + 1];
    } else if (day == all[at].first) all[at].first++;
    else if (day == all[at].last) all[at].last--;
    else {
        if (ctl->choice_count == ctl->capacity) return false;
        for (size_t i = ctl->choice_count++; i > at; i--) all[i] = all[i - 1];
        all[at].last = day - 1;
        all[at + 1].first = day + 1;
    }
    gather(ctl);
    return true;
}

/* The first choice of a range. */
static void begin_range(im_calendar_view *ctl, int32_t day) {
    ctl->range_had = ctl->chosen_count > 0;
    if (ctl->range_had) {
        ctl->range_before = ctl->room[0];
        ctl->range_before_first = ctl->range_first;
    }
    ctl->range_begun = ctl->range_open = true;
    ctl->range_first = ctl->range_ahead = day;
    only(ctl, (im_calendar_run){day, day});
}

/* The end that is not the first. False, and it is still open if it was, where a blocked day lies between. */
static bool end_range(im_calendar_view *ctl, int32_t day) {
    const im_calendar_run days = {day < ctl->range_first ? day : ctl->range_first, day < ctl->range_first ? ctl->range_first : day};
    const im_calendar_run *stop = ctl->range_over_blocked ? NULL : im_calendar_runs_find(ctl->blocked, ctl->blocked_count, days.first, days.last);
    if (stop) {
        ctl->blocked_day = stop->first > days.first ? stop->first : days.first;
        ctl->pending |= TELL_BLOCKED;
        return false;
    }
    ctl->range_open = false;
    only(ctl, days);
    return true;
}

static bool take_in_range(im_calendar_view *ctl, int32_t day, im_calendar_view_way way) {
    if (way == IM_CALENDAR_WAY_REMOVE) {
        im_calendar_run days = ctl->room[0];
        if (!ctl->chosen_count || day < days.first || day > days.last) return true;
        if (day != days.first && day != days.last) return false; /* it would be two ranges */
        if (days.first == days.last) none(ctl);
        else {
            if (day == days.first) days.first++;
            else days.last--;
            ctl->range_first = day == ctl->range_first ? held(day, days.first, days.last) : ctl->range_first;
            ctl->range_open = false;
            only(ctl, days);
        }
        return true;
    }
    const bool move = way == IM_CALENDAR_WAY_ADD || (way == IM_CALENDAR_WAY_CLICK && (ctl->shift || ctl->range_open));
    if (move && ctl->range_begun) return end_range(ctl, day);
    begin_range(ctl, day);
    return true;
}

/* False when it is refused. */
static bool take_day(im_calendar_view *ctl, int32_t day, im_calendar_view_way way) {
    if (ctl->selection == IM_CALENDAR_SELECT_NONE || day < ctl->least || day > ctl->most || im_calendar_view_day_blocked(ctl, day)) return false;
    if (ctl->selection == IM_CALENDAR_SELECT_RANGE) return take_in_range(ctl, day, way);
    const bool chosen = im_calendar_runs_find(ctl->room, ctl->chosen_count, day, day) != NULL;
    if (way == IM_CALENDAR_WAY_REMOVE || (way == IM_CALENDAR_WAY_CLICK && chosen)) {
        if (!chosen) return true;
        if (!remove_choice(ctl, day)) return false;
        ctl->pending |= TELL_CHOSEN;
        return true;
    }
    if (way == IM_CALENDAR_WAY_ONLY || ctl->selection == IM_CALENDAR_SELECT_SINGLE) {
        if (way == IM_CALENDAR_WAY_ADD && ctl->chosen_count && !chosen) return false; /* one more than there can be */
        only(ctl, (im_calendar_run){day, day});
        return true;
    }
    if (chosen) return true;
    if (!add_choice(ctl, day)) return false;
    ctl->pending |= TELL_CHOSEN;
    return true;
}

/* ---- going somewhere ---- */

/* CopyDate: the day that is shown takes what an item stands for, and keeps the rest: 31 March and February are its last day. */
static void copy_date(im_calendar_view *ctl, im_calendar_zoom zoom, int32_t day) {
    const im_calendar calendar = ctl->names->calendar;
    im_calendar_date was, to;
    im_calendar_span span;
    if (zoom == IM_CALENDAR_ZOOM_MONTH || !im_calendar_date_of(calendar, ctl->shown, &was) || !im_calendar_date_of(calendar, day, &to)) {
        ctl->shown = held(day, ctl->least, ctl->most);
        return;
    }
    int32_t month = im_calendar_index_of(calendar, IM_CALENDAR_MONTH, day);
    if (zoom == IM_CALENDAR_ZOOM_DECADE && im_calendar_span_of(calendar, IM_CALENDAR_YEAR, im_calendar_index_of(calendar, IM_CALENDAR_YEAR, day), &span)) {
        const int32_t last = im_calendar_index_of(calendar, IM_CALENDAR_MONTH, span.last);
        month = held((int64_t)im_calendar_index_of(calendar, IM_CALENDAR_MONTH, span.first) + was.month - span.from.month, im_calendar_index_of(calendar, IM_CALENDAR_MONTH, span.first), last);
    }
    if (!im_calendar_span_of(calendar, IM_CALENDAR_MONTH, month, &span)) return;
    ctl->shown = held(held((int64_t)span.first + was.day - span.from.day, span.first, span.last), ctl->least, ctl->most);
}

/* UpdateLastDisplayedDate: once the day that was shown last is out of view, the first one of the page in view takes its place. */
static void find_shown(im_calendar_view *ctl) {
    int32_t first, last;
    if (!im_calendar_view_seen(ctl, ctl->zoom, &first, &last)) return;
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    const int32_t item = im_calendar_items_find(&items, ctl->shown);
    if (item >= first && item <= last) return;
    copy_date(ctl, ctl->zoom, ctl->page.first > first ? im_calendar_items_day(&items, ctl->page.first) : im_calendar_items_day(&items, first));
}

static void see_page(im_calendar_view *ctl) {
    int32_t first, last;
    if (!im_calendar_view_seen(ctl, ctl->zoom, &first, &last)) {
        const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
        ctl->page = im_calendar_items_page(&items, im_calendar_items_find(&items, ctl->shown));
        return;
    }
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    ctl->page = im_calendar_items_seen(&items, first, last);
}

/* Everything that follows from what has changed, and then whoever listens. The last thing that is done with the view. */
static void settle(im_calendar_view *ctl, uint32_t now_ms) {
    if (now_ms) ctl->clock = now_ms;
    if (ctl->laid_out) keep_room(ctl, ctl->zoom, false);
    see_page(ctl);
    /* A button that goes off gives the focus to the next one that is on, as WinUI does. */
    if (ctl->has_focus && ctl->is_enabled && ctl->laid_out && ctl->focus != IM_CALENDAR_PART_ITEM) {
        while (ctl->focus < IM_CALENDAR_PART_ITEM && !part_on(ctl, ctl->focus)) ctl->focus = (im_calendar_part)(ctl->focus + 1);
        if (ctl->focus == IM_CALENDAR_PART_ITEM) find_shown(ctl);
    }
    if (ctl->pressed != IM_CALENDAR_PART_NONE && ctl->pressed != IM_CALENDAR_PART_ITEM && !part_on(ctl, ctl->pressed)) ctl->pressed = IM_CALENDAR_PART_NONE;
    look_under_pointer(ctl);
    im_state_buttons(ctl, now_ms);
    tell(ctl);
}

/* Give the focus to an item, and with a key bring its page into view. A key shows the first day of a month or a year (FocusItem), and
   a click leaves the day in it as it was (OnItemFocused). */
static void focus_item(im_calendar_view *ctl, int32_t item, bool seen) {
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    copy_date(ctl, seen ? IM_CALENDAR_ZOOM_MONTH : ctl->zoom, im_calendar_items_day(&items, item));
    ctl->has_focus = true;
    ctl->focus_seen = seen;
    ctl->focus = IM_CALENDAR_PART_ITEM;
    if (seen && ctl->laid_out) bring(ctl, ctl->zoom);
    if (ctl->zoom == IM_CALENDAR_ZOOM_MONTH) look_ahead(ctl, ctl->shown);
}

/* OnDisplayModeChanged. */
static void go_to_zoom(im_calendar_view *ctl, im_calendar_zoom zoom, bool focus, bool seen, uint32_t now_ms) {
    if (zoom == ctl->zoom) return;
    im_scroller_stop(&ctl->panels[ctl->zoom].scroller);
    find_shown(ctl);
    ctl->left_zoom = ctl->zoom;
    ctl->zoom = zoom;
    ctl->pressed = IM_CALENDAR_PART_NONE;
    (void)im_engine_states_go_to(&ctl->sm, im_calendar_view_zooms[zoom].state, now_ms);
    (void)im_engine_states_go_to(&ctl->sm, "ViewChanged", now_ms);
    (void)im_engine_states_go_to(&ctl->sm, "ViewChanging", now_ms);
    if (ctl->laid_out) bring(ctl, zoom);
    if (!focus) return;
    ctl->has_focus = true;
    ctl->focus_seen = seen;
    ctl->focus = IM_CALENDAR_PART_ITEM;
}

/* OnNavigationButtonClicked and ScrollToDateWithAnimation. */
static void turn_page(im_calendar_view *ctl, bool forward, uint32_t now_ms) {
    im_calendar_panel *p = &ctl->panels[ctl->zoom];
    int32_t first, last;
    if (!im_calendar_view_seen(ctl, ctl->zoom, &first, &last)) return;
    int64_t to;
    if (shows_a_page(ctl, ctl->zoom)) {
        const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
        const int32_t begins = larger(ctl->page.first, 0);
        im_calendar_page next;
        if (!forward && begins < first) to = begins;
        else to = im_calendar_items_next_page(&items, ctl->page, forward, &next) ? next.first : forward ? p->count - 1 : 0;
    } else to = (int64_t)first + (forward ? 1 : -1) * p->columns * p->rows;
    to = held(to, 0, p->count - 1);
    int64_t rows = (to - first) / p->columns;
    if ((to - first) % p->columns && to <= first) rows--;
    else if (!rows && to > first) rows = 1;
    keep_room(ctl, ctl->zoom, true);
    const int64_t row = im_calendar_view_row(ctl, ctl->zoom, first, NULL) + rows - p->base;
    (void)im_scroller_change(&p->scroller, IM_SCROLLER_Y, held(row * p->cell_h, 0, INT32_MAX), now_ms);
    ctl->turned = true;
}

/* A click on a part, a month or a year. */
static bool use(im_calendar_view *ctl, im_calendar_part part, int32_t item, bool by_key, uint32_t now_ms) {
    if (part == IM_CALENDAR_PART_ITEM) {
        const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
        const int32_t day = im_calendar_items_day(&items, item);
        if (!ctl->is_enabled) return false;
        if (ctl->zoom == IM_CALENDAR_ZOOM_MONTH) {
            const bool took = take_day(ctl, day, IM_CALENDAR_WAY_CLICK);
            look_ahead(ctl, day);
            return took;
        }
        copy_date(ctl, ctl->zoom, day);
        go_to_zoom(ctl, (im_calendar_zoom)(ctl->zoom - 1), true, by_key, now_ms);
        return true;
    }
    if (!part_on(ctl, part)) return false;
    if (part == IM_CALENDAR_PART_HEADER) go_to_zoom(ctl, (im_calendar_zoom)(ctl->zoom + 1), false, false, now_ms);
    else turn_page(ctl, part == IM_CALENDAR_PART_NEXT, now_ms);
    return true;
}

bool im_calendar_view_take_day(im_calendar_view *ctl, int32_t day, im_calendar_view_way way, uint32_t now_ms) {
    if (!ctl->is_enabled || refuses(ctl)) return false;
    const bool took = take_day(ctl, day, way);
    settle(ctl, now_ms);
    return took;
}

bool im_calendar_view_activate(im_calendar_view *ctl, im_calendar_part part, int32_t day, uint32_t now_ms) {
    if (!ctl || (unsigned)part > IM_CALENDAR_PART_ITEM || refuses(ctl)) return false;
    if (part == IM_CALENDAR_PART_ITEM && (day < ctl->least || day > ctl->most)) return false;
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    const bool did = use(ctl, part, im_calendar_items_find(&items, day), true, now_ms);
    settle(ctl, now_ms);
    return did;
}

/* ---- the user ---- */

static void cancel(im_calendar_view *ctl, uint32_t now_ms) {
    ctl->pressed = IM_CALENDAR_PART_NONE;
    ctl->by_key = ctl->finger = ctl->caught = false;
    for (int i = 0; i < 3; i++) {
        im_scroller_drag_end(&ctl->panels[i].scroller, 0, 0, now_ms);
        im_scroller_let_go(&ctl->panels[i].scroller, now_ms);
    }
    im_gesture_init(&ctl->gesture, 0u);
}

/* From one part to the next that is on. False past the last one. */
static bool on_tab(im_calendar_view *ctl, bool back) {
    int part = ctl->focus;
    do part += back ? -1 : 1; while (part >= 0 && part <= IM_CALENDAR_PART_ITEM && !part_on(ctl, (im_calendar_part)part));
    if (part < 0 || part > IM_CALENDAR_PART_ITEM) return false;
    ctl->focus = (im_calendar_part)part;
    ctl->focus_seen = true;
    if (part == IM_CALENDAR_PART_ITEM) {
        find_shown(ctl);
        look_ahead(ctl, ctl->shown);
    }
    return true;
}

/* OnKeyboardNavigation: the item that a key goes to from the day that is shown. */
static int32_t item_after(const im_calendar_view *ctl, int32_t key, int32_t item) {
    const im_calendar_panel *p = &ctl->panels[ctl->zoom];
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    int64_t to = item;
    int32_t day;
    switch (key) {
    case VK_HOME: return held(ctl->page.first, 0, p->count - 1);
    case VK_END: return held(ctl->page.last, 0, p->count - 1);
    case VK_PAGE_UP:
    case VK_PAGE_DOWN:
        if (!im_calendar_items_turn(&items, ctl->shown, key == VK_PAGE_DOWN, &day)) return key == VK_PAGE_UP ? 0 : p->count - 1;
        return im_calendar_items_find(&items, day);
    case IM_VK_LEFT: to += ctl->days_rtl ? 1 : -1; break;
    case IM_VK_RIGHT: to += ctl->days_rtl ? -1 : 1; break;
    case IM_VK_UP: to -= p->columns; break;
    case IM_VK_DOWN: to += p->columns; break;
    default: break;
    }
    return to < 0 || to >= p->count ? item : (int32_t)to;
}

static bool on_key(im_calendar_view *ctl, const im_input_event *ev, uint32_t now_ms) {
    const uint32_t mods = ev->mods & (IM_INPUT_MOD_SHIFT | IM_INPUT_MOD_CTRL | IM_INPUT_MOD_ALT);
    const im_calendar_part part = ctl->focus;
    if (ev->kind == IM_INPUT_KEY_UP) {
        if (ev->key != IM_VK_SPACE || !ctl->by_key) return false;
        ctl->by_key = false;
        const im_calendar_part was = ctl->pressed;
        ctl->pressed = IM_CALENDAR_PART_NONE;
        return was == part ? use(ctl, part, -1, true, now_ms) || true : true;
    }
    if (ctl->by_key && ev->key != IM_VK_SPACE) { /* another key lets a button go without a click */
        ctl->by_key = false;
        ctl->pressed = IM_CALENDAR_PART_NONE;
    }
    if (ev->key == IM_VK_ESCAPE) {
        if (!ctl->range_open) return false;
        /* What was chosen before the range began. */
        const bool had = ctl->range_had;
        none(ctl);
        if (had) {
            only(ctl, ctl->range_before);
            ctl->range_begun = true;
            ctl->range_first = ctl->range_before_first;
        }
        return true;
    }
    if (!ctl->has_focus) return false;
    if (ev->key == IM_VK_TAB) return !(mods & ~IM_INPUT_MOD_SHIFT) && on_tab(ctl, mods & IM_INPUT_MOD_SHIFT);
    const bool press = ev->key == IM_VK_SPACE || ev->key == IM_VK_RETURN;
    if (part != IM_CALENDAR_PART_ITEM) {
        if (!press || mods) return false;
        if (ev->key == IM_VK_RETURN) return ev->key_repeat || use(ctl, part, -1, true, now_ms);
        if (!ev->key_repeat) {
            ctl->pressed = part;
            ctl->by_key = true;
        }
        return true;
    }
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    const int32_t item = im_calendar_items_find(&items, ctl->shown);
    ctl->shift = mods == IM_INPUT_MOD_SHIFT;
    if (press) {
        if (mods && !ctl->shift) return false;
        if (!ev->key_repeat) (void)use(ctl, part, item, true, now_ms);
        return true;
    }
    if (mods == IM_INPUT_MOD_CTRL && (ev->key == IM_VK_UP || ev->key == IM_VK_DOWN)) {
        const int zoom = ctl->zoom + (ev->key == IM_VK_UP ? 1 : -1);
        if (zoom < IM_CALENDAR_ZOOM_MONTH || zoom > IM_CALENDAR_ZOOM_DECADE) return false;
        go_to_zoom(ctl, (im_calendar_zoom)zoom, true, true, now_ms);
        return true;
    }
    const bool stretch = ctl->shift && ctl->selection == IM_CALENDAR_SELECT_RANGE && ctl->zoom == IM_CALENDAR_ZOOM_MONTH;
    if (mods && !stretch) return false;
    const int32_t to = item_after(ctl, ev->key, item);
    if (to == item) return false;
    if (stretch && !ctl->range_begun) (void)take_day(ctl, ctl->shown, IM_CALENDAR_WAY_CLICK);
    focus_item(ctl, to, true);
    if (stretch) (void)take_day(ctl, ctl->shown, IM_CALENDAR_WAY_CLICK);
    return true;
}

/* The press has come to its end over the part that it began on. */
static void click(im_calendar_view *ctl, im_calendar_part part, int32_t item, im_fixed x, im_fixed y, uint32_t now_ms) {
    if (part == IM_CALENDAR_PART_ITEM) {
        const im_fixed dx = x - ctl->tap_x, dy = y - ctl->tap_y;
        const bool second = ctl->tapped && now_ms - ctl->tap_ms <= SECOND_CLICK_MS && dx <= SECOND_CLICK_WAY && dx >= -SECOND_CLICK_WAY &&
                            dy <= SECOND_CLICK_WAY && dy >= -SECOND_CLICK_WAY;
        focus_item(ctl, item, false);
        ctl->tapped = !second;
        ctl->tap_ms = now_ms;
        ctl->tap_x = x;
        ctl->tap_y = y;
        /* The second half of a double click chooses nothing in WinUI: a day stays chosen, and a year does not go on to a month. In a
           range of our own it ends the range on the day that it began with. */
        if (second && ctl->selection != IM_CALENDAR_SELECT_RANGE) return;
        if (second && ctl->zoom != IM_CALENDAR_ZOOM_MONTH) return;
    } else ctl->tapped = false;
    (void)use(ctl, part, item, false, now_ms);
}

static bool press_at(im_calendar_view *ctl, const im_input_event *ev, im_fixed x, im_fixed y, bool finger) {
    int32_t item;
    const im_calendar_part part = part_at(ctl, x, y, finger, &item);
    ctl->pressed = part == IM_CALENDAR_PART_ITEM || part_on(ctl, part) ? part : IM_CALENDAR_PART_NONE;
    ctl->pressed_item = item;
    ctl->pointer_id = ev->pointer_id;
    ctl->by_key = false;
    ctl->shift = ev->mods & IM_INPUT_MOD_SHIFT;
    if (ctl->pressed != IM_CALENDAR_PART_NONE && ctl->pressed != IM_CALENDAR_PART_ITEM) {
        ctl->has_focus = true;
        ctl->focus_seen = false;
        ctl->focus = ctl->pressed;
    }
    return part != IM_CALENDAR_PART_NONE || contains(ctl->bounds, x, y);
}

static bool release_at(im_calendar_view *ctl, im_fixed x, im_fixed y, bool finger, uint32_t now_ms) {
    int32_t item;
    const im_calendar_part part = part_at(ctl, x, y, finger, &item), was = ctl->pressed;
    ctl->pressed = IM_CALENDAR_PART_NONE;
    if (was == IM_CALENDAR_PART_NONE) return false;
    if (part == was && item == ctl->pressed_item) click(ctl, part, item, x, y, now_ms);
    return true;
}

/* What a movement goes beyond the way that only showed that it is one. */
static im_fixed beyond(const im_calendar_view *ctl, im_fixed part) {
    const im_fixed lost = ctl->gesture.drag_threshold;
    return part > lost ? part - lost : part < -lost ? part + lost : 0;
}

/* A finger, or the tip of a pen: it presses what it is on, and takes the days along once it moves. */
static bool on_touch(im_calendar_view *ctl, const im_input_event *ev, im_fixed x, im_fixed y, im_fixed dpi_scale) {
    im_scroller *s = &ctl->panels[ctl->zoom].scroller;
    const uint32_t now = ev->timestamp_ms;
    if (ev->kind == IM_INPUT_POINTER_DOWN) {
        if (!ctl->finger) {
            const bool ours = press_at(ctl, ev, x, y, true);
            if (!contains(im_calendar_view_under(ctl), x, y)) {
                ctl->finger = ctl->pressed != IM_CALENDAR_PART_NONE;
                return ours;
            }
            ctl->finger = true;
            ctl->caught = s->axis[IM_SCROLLER_Y].motion != IM_SCROLLER_REST;
            im_scroller_hold(s, now);
        } else ctl->pressed = IM_CALENDAR_PART_NONE;
    }
    if (!ctl->finger) return false;
    if (ctl->pressed >= IM_CALENDAR_PART_HEADER && ctl->pressed <= IM_CALENDAR_PART_NEXT) {
        if (ev->pointer_id != ctl->pointer_id || ev->kind != IM_INPUT_POINTER_UP) return true;
        const bool used = release_at(ctl, x, y, true, now);
        ctl->finger = false;
        return used;
    }
    im_gesture_event g = {0};
    const bool held_long = im_gesture_process(&ctl->gesture, ev, dpi_scale, &g);
    const bool up = ev->kind == IM_INPUT_POINTER_UP;
    switch (g.kind) {
    case IM_GESTURE_DRAG_START:
        ctl->pressed = IM_CALENDAR_PART_NONE;
        im_scroller_drag_start(s, now);
        (void)im_scroller_drag(s, 0, beyond(ctl, g.dy));
        break;
    case IM_GESTURE_DRAG_DELTA:
        if (!s->dragging) im_scroller_drag_start(s, now);
        (void)im_scroller_drag(s, 0, g.dy);
        break;
    case IM_GESTURE_DRAG_END:
        im_scroller_drag_end(s, 0, g.velocity_y, now);
        break;
    case IM_GESTURE_PINCH_START:
    case IM_GESTURE_PINCH_DELTA:
    case IM_GESTURE_PINCH_END:
    case IM_GESTURE_CANCEL:
        ctl->pressed = IM_CALENDAR_PART_NONE;
        im_scroller_drag_end(s, 0, 0, now);
        break;
    default:
        if (!up) break;
        im_scroller_let_go(s, now);
        if (ctl->caught) ctl->pressed = IM_CALENDAR_PART_NONE; /* it only stopped the days */
        if (held_long && ctl->pressed == IM_CALENDAR_PART_ITEM) { /* a long press is the other button, which only takes the focus */
            focus_item(ctl, ctl->pressed_item, false);
            ctl->pressed = IM_CALENDAR_PART_NONE;
        } else (void)release_at(ctl, x, y, true, now);
        break;
    }
    if (up && !ctl->gesture.active_count) ctl->finger = ctl->caught = false;
    return true;
}

static bool on_pen(im_calendar_view *ctl, const im_input_event *ev, im_fixed x, im_fixed y, im_fixed dpi_scale) {
    if (ev->kind == IM_INPUT_POINTER_DOWN && !im_input_pen_is_tip(ev)) return false;
    return ctl->finger || ev->kind == IM_INPUT_POINTER_DOWN ? on_touch(ctl, ev, x, y, dpi_scale) : false;
}

static bool on_pointer(im_calendar_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    const im_fixed x = held((int64_t)ev->dev_x * IM_ONE / dpi_scale, INT32_MIN / 4, INT32_MAX / 4), y = held((int64_t)ev->dev_y * IM_ONE / dpi_scale, INT32_MIN / 4, INT32_MAX / 4);
    const uint32_t now = ev->timestamp_ms;
    if (ev->kind == IM_INPUT_POINTER_WHEEL) {
        im_scroller *s = &ctl->panels[ctl->zoom].scroller;
        if (!contains(im_calendar_view_under(ctl), x, y)) return false;
        keep_room(ctl, ctl->zoom, true);
        return im_scroller_take_wheel(s, 0, ev->wheel_dy, false, 0, 0, now);
    }
    if (ev->device != IM_DEVICE_TOUCH) {
        /* Only what can be above the view without touching it is over something. */
        const int32_t was = ctl->hovered_item;
        ctl->over = ev->kind != IM_INPUT_POINTER_LEAVE && ev->kind != IM_INPUT_POINTER_CANCEL && !(ev->device == IM_DEVICE_PEN && ctl->finger);
        ctl->over_x = x;
        ctl->over_y = y;
        look_under_pointer(ctl);
        if (ctl->hovered == IM_CALENDAR_PART_ITEM && ctl->hovered_item != was) look_ahead(ctl, held((int64_t)ctl->least + ctl->hovered_item, ctl->least, ctl->most));
    }
    if (ev->device == IM_DEVICE_TOUCH) return on_touch(ctl, ev, x, y, dpi_scale);
    if (ev->device == IM_DEVICE_PEN) return on_pen(ctl, ev, x, y, dpi_scale);
    switch (ev->kind) {
    case IM_INPUT_POINTER_DOWN: return press_at(ctl, ev, x, y, false);
    case IM_INPUT_POINTER_UP: return release_at(ctl, x, y, false, now);
    case IM_INPUT_POINTER_MOVE:
        /* A press on an item ends where the pointer leaves it; one on a button waits for it to come back. */
        if (ctl->pressed == IM_CALENDAR_PART_ITEM && ctl->hovered_item != ctl->pressed_item) ctl->pressed = IM_CALENDAR_PART_NONE;
        return ctl->pressed != IM_CALENDAR_PART_NONE;
    default: return false;
    }
}

bool im_calendar_view_on_event(im_calendar_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    if (!ctl || !ev || !ctl->is_enabled || !ctl->laid_out || refuses(ctl)) return false;
    if (dpi_scale <= 0) dpi_scale = IM_ONE;
    const uint32_t now = ev->timestamp_ms;
    bool used = false;
    (void)im_scroller_step(&ctl->panels[ctl->zoom].scroller, now);
    see_page(ctl);
    switch (ev->kind) {
    case IM_INPUT_KEY_DOWN:
    case IM_INPUT_KEY_UP:
        used = on_key(ctl, ev, now);
        break;
    case IM_INPUT_POINTER_CANCEL:
        used = ctl->pressed != IM_CALENDAR_PART_NONE || ctl->finger;
        cancel(ctl, now);
        ctl->over = false;
        break;
    case IM_INPUT_FOCUS_LOST:
        cancel(ctl, now);
        ctl->over = false;
        break;
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_WHEEL:
    case IM_INPUT_POINTER_LEAVE:
        used = on_pointer(ctl, ev, dpi_scale);
        break;
    case IM_INPUT_SECONDARY_UP: {
        const im_fixed x = held((int64_t)ev->dev_x * IM_ONE / dpi_scale, INT32_MIN / 4, INT32_MAX / 4), y = held((int64_t)ev->dev_y * IM_ONE / dpi_scale, INT32_MIN / 4, INT32_MAX / 4);
        const int32_t item = item_at(ctl, x, y, false);
        if (item >= 0) focus_item(ctl, item, false);
        break;
    }
    default:
        return false;
    }
    settle(ctl, now);
    return used;
}

/* ---- what the program sets ---- */

bool im_calendar_view_init(im_calendar_view *ctl, const im_palette *palette, const im_calendar_names *names, const im_calendar_fonts *fonts,
                           im_calendar_run *room, size_t room_count, int32_t today) {
    if (!ctl) return false;
    *ctl = (im_calendar_view){.hovered = IM_CALENDAR_PART_NONE, .pressed = IM_CALENDAR_PART_NONE, .hovered_item = -1, .pressed_item = -1};
    int32_t first, last;
    if (!palette || !names || !fonts || !fonts->body || !fonts->semibold || !fonts->alloc.alloc || !fonts->alloc.free || !room || room_count < 7 ||
        !im_calendar_range(names->calendar, &first, &last)) return false;
    ctl->names = names;
    ctl->days_rtl = im_calendar_names_rtl(names);
    ctl->fonts = *fonts;
    ctl->room = room;
    ctl->capacity = room_count / 7;
    ctl->scale = ctl->text_scale = IM_ONE;
    ctl->is_enabled = ctl->today_marked = ctl->others_marked = true;
    ctl->selection = IM_CALENDAR_SELECT_SINGLE;
    ctl->weeks = 6;
    ctl->asked_weekday = -1;
    ctl->first_weekday = weekday_of(ctl);
    ctl->today = today;
    /* A hundred years each way, from the first day of a year to the last one of another (CalendarView::GetDefaultMinDate). */
    int32_t least = first, most = last, at = held(today, first, last);
    im_calendar_span span;
    if (im_calendar_add(names->calendar, IM_CALENDAR_YEAR, at, -100, &least) &&
        im_calendar_span_of(names->calendar, IM_CALENDAR_YEAR, im_calendar_index_of(names->calendar, IM_CALENDAR_YEAR, least), &span)) least = span.first;
    if (im_calendar_add(names->calendar, IM_CALENDAR_YEAR, at, 100, &most) &&
        im_calendar_span_of(names->calendar, IM_CALENDAR_YEAR, im_calendar_index_of(names->calendar, IM_CALENDAR_YEAR, most), &span)) most = span.last;
    ctl->least = ctl->asked_least = least;
    ctl->most = ctl->asked_most = most;
    ctl->shown = at;
    if (!measure_text(ctl, names, &ctl->metrics)) return false;
    im_gesture_init(&ctl->gesture, 0u);
    im_engine_states_init(&ctl->sm, IM_ENGINE_TEMPLATE_CALENDAR_VIEW, palette);
    static const char *const buttons[3] = {"HeaderButton", "PreviousButton", "NextButton"};
    for (int i = 0; i < 3; i++) {
        im_engine_template_id id;
        if (!im_engine_template_resolve_nested(IM_ENGINE_TEMPLATE_CALENDAR_VIEW, buttons[i], "Style", &id)) return false;
        im_engine_states_init(&ctl->buttons[i], id, palette);
        im_scroller *s = &ctl->panels[i].scroller;
        im_scroller_init(s);
        s->notch = (im_fixed)(IM_ONE * 15 / 100);
        s->brake = IM_SCROLLER_CHANGE_BRAKE;
        s->axis[IM_SCROLLER_X].enabled = false;
        s->axis[IM_SCROLLER_Y].chain = IM_SCROLLER_CHAIN_NEVER;
        ctl->panels[i].columns = i ? YEAR_COLUMNS : 7;
        ctl->panels[i].count = 1;
    }
    im_state_common(ctl, 0u);
    (void)im_engine_states_go_to(&ctl->sm, "Month", 0u);
    (void)im_engine_states_go_to(&ctl->sm, "ViewChanged", 0u);
    see_page(ctl);
    im_state_buttons(ctl, 0u);
    ctl->told_page = im_calendar_view_page(ctl);
    return true;
}

void im_calendar_view_destroy(im_calendar_view *ctl) {
    if (!ctl) return;
    if (ctl->ended) *ctl->ended = true;
    ctl->ended = NULL;
    ctl->on_event = NULL;
    im_calendar_view_leave_peers(ctl);
}

void im_calendar_view_set_listener(im_calendar_view *ctl, void (*on_event)(im_calendar_view *ctl, const im_calendar_event *event, IM_CONTEXT void *ctx), IM_CONTEXT void *ctx) {
    if (!ctl) return;
    ctl->on_event = on_event;
    ctl->event_ctx = ctx;
}

bool im_calendar_view_set_palette(im_calendar_view *ctl, const im_palette *palette, uint32_t now_ms) {
    if (!ctl || !palette || (unsigned)palette->theme > IM_THEME_HIGH_CONTRAST) return false;
    bool changed = im_engine_states_refresh_theme(&ctl->sm, palette, now_ms);
    for (int i = 0; i < 3; i++) changed = im_engine_states_refresh_theme(&ctl->buttons[i], palette, now_ms) || changed;
    return changed;
}

void im_calendar_view_set_enabled(im_calendar_view *ctl, bool enabled, uint32_t now_ms) {
    if (!ctl || ctl->is_enabled == enabled || refuses(ctl)) return;
    ctl->is_enabled = enabled;
    if (!enabled) {
        cancel(ctl, now_ms);
        im_scroller_stop(&ctl->panels[ctl->zoom].scroller);
    }
    im_state_common(ctl, now_ms);
    settle(ctl, now_ms);
}

bool im_calendar_view_set_density(im_calendar_view *ctl, int density) {
    if (!ctl || density < 0 || density > 1) return false;
    ctl->density = density;
    return true;
}

void im_calendar_view_set_rtl(im_calendar_view *ctl, bool rtl) {
    if (!ctl || ctl->flow_rtl == rtl || refuses(ctl)) return;
    ctl->flow_rtl = rtl;
    settle(ctl, 0u);
}

void im_calendar_view_set_reduced_motion(im_calendar_view *ctl, bool reduced, uint32_t now_ms) {
    if (!ctl || refuses(ctl)) return;
    ctl->reduced_motion = reduced;
    im_engine_states_set_reduced_motion(&ctl->sm, reduced, now_ms);
    for (int i = 0; i < 3; i++) {
        im_engine_states_set_reduced_motion(&ctl->buttons[i], reduced, now_ms);
        ctl->panels[i].scroller.reduced_motion = reduced;
        (void)im_scroller_step(&ctl->panels[i].scroller, now_ms);
    }
    settle(ctl, now_ms);
}

bool im_calendar_view_set_text_scale(im_calendar_view *ctl, im_fixed text_scale) {
    if (!ctl || text_scale < IM_ONE || text_scale > 3 * IM_ONE || refuses(ctl)) return false;
    const im_fixed was = ctl->text_scale;
    im_calendar_metrics metrics;
    ctl->text_scale = text_scale;
    if (!measure_text(ctl, ctl->names, &metrics)) {
        ctl->text_scale = was;
        return false;
    }
    ctl->metrics = metrics;
    arrange(ctl);
    settle(ctl, 0u);
    return true;
}

/* What a calendar has of the limits. False when that is nothing. */
static bool within_calendar(im_calendar calendar, int32_t *least, int32_t *most) {
    int32_t first, last;
    if (!im_calendar_range(calendar, &first, &last) || *least > *most) return false;
    if (*least < first) *least = first;
    if (*most > last) *most = last;
    return *least <= *most;
}

static void limit(im_calendar_view *ctl, int32_t least, int32_t most, uint32_t now_ms) {
    ctl->least = least;
    ctl->most = most;
    ctl->shown = held(ctl->shown, least, most);
    cancel(ctl, now_ms);
    /* What is cut away can only make the list shorter. */
    (void)prune(ctl);
    arrange(ctl);
    settle(ctl, now_ms);
}

bool im_calendar_view_set_names(im_calendar_view *ctl, const im_calendar_names *names, uint32_t now_ms) {
    if (!ctl || !names || refuses(ctl)) return false;
    int32_t least = ctl->asked_least, most = ctl->asked_most;
    im_calendar_metrics metrics;
    if (!within_calendar(names->calendar, &least, &most) || !measure_text(ctl, names, &metrics)) return false;
    ctl->names = names;
    ctl->days_rtl = im_calendar_names_rtl(names);
    ctl->metrics = metrics;
    ctl->first_weekday = weekday_of(ctl);
    limit(ctl, least, most, now_ms);
    return true;
}

bool im_calendar_view_set_limits(im_calendar_view *ctl, int32_t least, int32_t most, uint32_t now_ms) {
    if (!ctl || refuses(ctl)) return false;
    int32_t from = least, to = most;
    if (!within_calendar(ctl->names->calendar, &from, &to)) return false;
    ctl->asked_least = least;
    ctl->asked_most = most;
    limit(ctl, from, to, now_ms);
    return true;
}

bool im_calendar_view_set_weeks(im_calendar_view *ctl, int weeks, uint32_t now_ms) {
    if (!ctl || weeks < 2 || weeks > 8 || refuses(ctl)) return false;
    ctl->weeks = weeks;
    arrange(ctl);
    settle(ctl, now_ms);
    return true;
}

bool im_calendar_view_set_first_weekday(im_calendar_view *ctl, int weekday, uint32_t now_ms) {
    if (!ctl || weekday < -1 || weekday > 6 || refuses(ctl)) return false;
    ctl->asked_weekday = weekday;
    ctl->first_weekday = weekday_of(ctl);
    arrange(ctl);
    settle(ctl, now_ms);
    return true;
}

void im_calendar_view_set_today(im_calendar_view *ctl, int32_t today, bool marked) {
    if (!ctl || (ctl->today == today && ctl->today_marked == marked)) return;
    ctl->today = today;
    ctl->today_marked = marked;
    if (!refuses(ctl)) settle(ctl, ctl->clock); /* a screen reader hears which day is today */
}

void im_calendar_view_set_marks(im_calendar_view *ctl, bool others, bool labels) {
    if (!ctl) return;
    ctl->others_marked = others;
    ctl->labels_shown = labels;
}

bool im_calendar_view_set_blocked(im_calendar_view *ctl, const im_calendar_run *blocked, size_t count, bool range_over, uint32_t now_ms) {
    if (!ctl || !im_calendar_runs_valid(blocked, count) || refuses(ctl)) return false;
    const im_calendar_run *was = ctl->blocked;
    const size_t were = ctl->blocked_count;
    const bool over = ctl->range_over_blocked;
    ctl->blocked = blocked;
    ctl->blocked_count = count;
    ctl->range_over_blocked = range_over;
    if (!prune(ctl)) {
        ctl->blocked = was;
        ctl->blocked_count = were;
        ctl->range_over_blocked = over;
        return false;
    }
    settle(ctl, now_ms);
    return true;
}

bool im_calendar_view_set_colors(im_calendar_view *ctl, const im_calendar_colors *colors, size_t count) {
    if (!ctl || (count && !colors)) return false;
    for (size_t i = 0; i < count; i++) if (colors[i].count > IM_CALENDAR_VIEW_COLORS || (i && colors[i].day <= colors[i - 1].day)) return false;
    ctl->colors = colors;
    ctl->color_count = count;
    return true;
}

bool im_calendar_view_set_selection(im_calendar_view *ctl, im_calendar_selection selection, uint32_t now_ms) {
    if (!ctl || (unsigned)selection > IM_CALENDAR_SELECT_RANGE || refuses(ctl)) return false;
    if (selection == ctl->selection) return true;
    const im_calendar_selection was = ctl->selection;
    const int32_t first = ctl->range_begun ? ctl->range_first : ctl->choice_count ? choices_of(ctl)[0].first : 0;
    ctl->selection = selection;
    if (selection == IM_CALENDAR_SELECT_NONE) none(ctl);
    else if (ctl->chosen_count && (selection == IM_CALENDAR_SELECT_SINGLE || (selection == IM_CALENDAR_SELECT_RANGE && ctl->chosen_count > 1))) only(ctl, (im_calendar_run){first, first});
    /* A range over blocked days that were allowed there is cut where they are not, which can need more room. */
    if (selection != IM_CALENDAR_SELECT_RANGE && !prune(ctl)) {
        ctl->selection = was;
        return false;
    }
    ctl->range_open = ctl->range_had = false;
    ctl->range_begun = selection == IM_CALENDAR_SELECT_RANGE && ctl->chosen_count;
    if (ctl->range_begun) ctl->range_first = first == ctl->room[0].last ? first : ctl->room[0].first;
    settle(ctl, now_ms);
    return true;
}

bool im_calendar_view_choose(im_calendar_view *ctl, const im_calendar_run *days, size_t count, uint32_t now_ms) {
    if (!ctl || (count && !days) || refuses(ctl)) return false;
    const bool range = ctl->selection == IM_CALENDAR_SELECT_RANGE, in_order = im_calendar_runs_valid(days, count);
    size_t runs = 0;
    for (size_t i = 0; i < count; i++) {
        if (days[i].first > days[i].last || days[i].first < ctl->least || days[i].last > ctl->most) return false;
        if (range ? range_blocked(ctl, days[i]) : im_calendar_runs_find(ctl->blocked, ctl->blocked_count, days[i].first, days[i].last) != NULL) return false;
        if (!i || (int64_t)days[i - 1].last + 1 != days[i].first) runs++;
    }
    if (runs > ctl->capacity || (runs && ctl->selection == IM_CALENDAR_SELECT_NONE)) return false;
    if (ctl->selection == IM_CALENDAR_SELECT_SINGLE && count && (count > 1 || days[0].first != days[0].last)) return false;
    if (!in_order) {
        /* Whether a day is there twice shows once they are in order. The room of the chosen days, which can be made again, serves. */
        size_t n = 0;
        for (size_t i = 0; i < count; i++) {
            if (i && (int64_t)days[i - 1].last + 1 == days[i].first) ctl->room[n - 1].last = days[i].last;
            else ctl->room[n++] = days[i];
        }
        const bool once = im_calendar_runs_order(ctl->room, &n);
        gather(ctl);
        if (!once) return false;
        if (n == 1) runs = 1;
    }
    if (range && runs > 1) return false;
    /* `days` can be what im_calendar_view_chosen() gave, so it is read to its end before that list is made again. */
    im_calendar_run *all = choices_of(ctl);
    size_t n = 0;
    for (size_t i = 0; i < count; i++) {
        if (i && (int64_t)all[n - 1].last + 1 == days[i].first) all[n - 1].last = days[i].last;
        else all[n++] = days[i];
    }
    const int32_t first = count ? days[0].first : 0;
    none(ctl);
    ctl->choice_count = n;
    gather(ctl);
    if (range && count) only(ctl, ctl->room[0]);
    ctl->range_had = false;
    ctl->range_begun = range && count;
    if (ctl->range_begun) ctl->range_first = first == ctl->room[0].last ? first : ctl->room[0].first;
    settle(ctl, now_ms);
    return true;
}

const im_calendar_run *im_calendar_view_chosen(const im_calendar_view *ctl, size_t *count) {
    if (count) *count = ctl ? ctl->chosen_count : 0;
    return ctl ? ctl->room : NULL;
}

int64_t im_calendar_view_chosen_days(const im_calendar_view *ctl) {
    return ctl ? im_calendar_runs_days(ctl->room, ctl->chosen_count) : 0;
}

void im_calendar_view_show(im_calendar_view *ctl, int32_t day, uint32_t now_ms) {
    if (!ctl || refuses(ctl)) return;
    ctl->shown = held(day, ctl->least, ctl->most);
    if (ctl->laid_out) bring(ctl, ctl->zoom);
    settle(ctl, now_ms);
}

bool im_calendar_view_set_zoom(im_calendar_view *ctl, im_calendar_zoom zoom, uint32_t now_ms) {
    if (!ctl || (unsigned)zoom > IM_CALENDAR_ZOOM_DECADE || refuses(ctl)) return false;
    go_to_zoom(ctl, zoom, false, false, now_ms);
    settle(ctl, now_ms);
    return true;
}

void im_calendar_view_measure(im_calendar_view *ctl, im_fixed *width, im_fixed *height) {
    if (width) *width = ctl ? 7 * ctl->metrics.item_w[IM_CALENDAR_ZOOM_MONTH] + 6 * IM_ONE : 0;
    if (height) *height = ctl ? under_line(ctl) + 7 * IM_ONE + ctl->metrics.weekday_h + ctl->weeks * ctl->metrics.item_h[IM_CALENDAR_ZOOM_MONTH] : 0;
}

void im_calendar_view_layout(im_calendar_view *ctl, im_rect bounds, im_fixed dpi_scale, uint32_t now_ms) {
    if (!ctl || refuses(ctl)) return;
    const im_fixed left = held(bounds.left, -16000 * IM_ONE, 16000 * IM_ONE), top = held(bounds.top, -16000 * IM_ONE, 16000 * IM_ONE);
    const im_rect to = {left, top, left + held((int64_t)bounds.right - bounds.left, 0, SIDE_MOST), top + held((int64_t)bounds.bottom - bounds.top, 0, SIDE_MOST)};
    const im_rect was = ctl->bounds;
    const bool again = ctl->laid_out && ctl->scale == dpi_scale && to.right - to.left == was.right - was.left && to.bottom - to.top == was.bottom - was.top;
    int32_t first[3] = {0}, last;
    bool seen[3] = {false};
    for (int i = 0; i < 3 && ctl->laid_out; i++) seen[i] = im_calendar_view_seen(ctl, (im_calendar_zoom)i, &first[i], &last);
    ctl->bounds = to;
    ctl->scale = dpi_scale > 0 ? dpi_scale : IM_ONE;
    ctl->laid_out = true;
    for (int i = 0; i < 3 && !again; i++) {
        const im_calendar_zoom zoom = (im_calendar_zoom)i;
        arrange_zoom(ctl, zoom);
        if (seen[i]) begin_with(ctl, zoom, im_calendar_view_row(ctl, zoom, first[i], NULL));
        else bring(ctl, zoom);
    }
    settle(ctl, now_ms);
}

void im_calendar_view_set_focus(im_calendar_view *ctl, bool focus, bool backwards, bool seen, uint32_t now_ms) {
    if (!ctl || refuses(ctl)) return;
    if (!focus && ctl->by_key) {
        ctl->by_key = false;
        ctl->pressed = IM_CALENDAR_PART_NONE;
    }
    ctl->has_focus = focus && ctl->is_enabled;
    ctl->focus_seen = seen;
    if (ctl->has_focus) {
        ctl->focus = IM_CALENDAR_PART_ITEM;
        for (int i = 2; i >= 0 && !backwards; i--) if (part_on(ctl, (im_calendar_part)i)) ctl->focus = (im_calendar_part)i;
        if (ctl->focus == IM_CALENDAR_PART_ITEM) find_shown(ctl);
    }
    settle(ctl, now_ms);
}

bool im_calendar_view_focus_peer(im_calendar_view *ctl, im_peer_id peer, uint32_t now_ms) {
    if (!ctl || peer == IM_PEER_NONE || !ctl->is_enabled || refuses(ctl)) return false;
    if (peer == ctl->peer_id) {
        im_calendar_view_set_focus(ctl, true, true, true, now_ms);
        return true;
    }
    im_calendar_part part = IM_CALENDAR_PART_NONE;
    for (int i = 0; i < 3; i++) if (ctl->part_peers[i] == peer) part = (im_calendar_part)i;
    if (part != IM_CALENDAR_PART_NONE && !part_on(ctl, part)) return false;
    for (int32_t i = 0; part == IM_CALENDAR_PART_NONE && i < ctl->peer_count && ctl->peer_zoom == ctl->zoom; i++) {
        if (ctl->item_peers[i] != peer) continue;
        const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
        const int32_t day = im_calendar_items_day(&items, ctl->peer_first + i);
        if (ctl->zoom == IM_CALENDAR_ZOOM_MONTH && im_calendar_view_day_blocked(ctl, day)) return false;
        copy_date(ctl, ctl->zoom, day);
        look_ahead(ctl, ctl->shown);
        part = IM_CALENDAR_PART_ITEM;
    }
    if (part == IM_CALENDAR_PART_NONE) return false;
    if (ctl->by_key && ctl->pressed != part) {
        ctl->by_key = false;
        ctl->pressed = IM_CALENDAR_PART_NONE;
    }
    ctl->has_focus = ctl->focus_seen = true;
    ctl->focus = part;
    settle(ctl, now_ms);
    return true;
}

bool im_calendar_view_focused_day(const im_calendar_view *ctl, int32_t *day) {
    if (!ctl || !ctl->has_focus || ctl->focus != IM_CALENDAR_PART_ITEM) return false;
    if (day) *day = ctl->shown;
    return true;
}

bool im_calendar_view_step(im_calendar_view *ctl, uint32_t now_ms) {
    if (!ctl || refuses(ctl)) return false;
    im_scroller *s = &ctl->panels[ctl->zoom].scroller;
    const im_fixed was = s->axis[IM_SCROLLER_Y].offset;
    const bool moved = s->axis[IM_SCROLLER_Y].motion != IM_SCROLLER_REST;
    ctl->clock = now_ms;
    bool busy = im_scroller_step(s, now_ms) || im_engine_states_is_animating(&ctl->sm, now_ms);
    for (int i = 0; i < 3; i++) busy = im_engine_states_is_animating(&ctl->buttons[i], now_ms) || busy;
    /* Once more when it has come to rest: until then the peers wait. */
    if (was != s->axis[IM_SCROLLER_Y].offset || (moved && s->axis[IM_SCROLLER_Y].motion == IM_SCROLLER_REST)) settle(ctl, now_ms);
    return busy;
}

im_peer_result im_calendar_view_create_peer(im_calendar_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!ctl || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    if (im_calendar_view_has_peer(ctl) && ctl->peer_tree == tree) {
        *out_id = ctl->peer_id;
        return IM_PEER_OK;
    }
    const im_peer_desc desc = {
        .role = IM_ROLE_CALENDAR, .state_flags = im_calendar_view_peer_flags(ctl), .bounds = ctl->bounds, .inventory_id = IM_CALENDAR_VIEW_INVENTORY_ID, .class_name = "CalendarView",
        .pattern_mask = IM_PAT_GRID | IM_PAT_TABLE | IM_PAT_SELECTION | IM_PAT_VALUE, .pattern_ops = &im_calendar_view_peer_ops, .pattern_ctx = ctl,
        .on_removed = im_calendar_view_peer_removed, .owner_tree = &ctl->peer_tree, .owner_id = &ctl->peer_id, /* set before a listener hears of it, which may end the view */
    };
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    im_calendar_view_leave_peers(ctl); /* that of another tree */
    im_peer_id id = IM_PEER_NONE;
    im_peer_result r = watch.ended ? IM_PEER_ERR_REMOVED : im_peer_create(tree, parent, &desc, &id);
    if (!im_calendar_view_watch_end(ctl, &watch)) return IM_PEER_ERR_REMOVED;
    if (r != IM_PEER_OK) return r;
    im_calendar_view_watch_begin(ctl, &watch);
    tell(ctl);
    if (!im_calendar_view_watch_end(ctl, &watch) || !im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED;
    *out_id = id;
    return IM_PEER_OK;
}
