/* Impossible UI: the picture of the calendar view. Portable, see controls/calendar_view.h.
   Ported from pinned microsoft-ui-xaml (MIT): controls/dev/CommonStyles/CalendarView_themeresources.xaml and
   dxaml/xcp/core/core/elements/CalendarViewBaseItemChrome.cpp. */
#include "calendar_view_internal.h"
#include "paragraph.h"
#include "path.h"
#include "theme.h"
#include "transform.h"

/* s_strikethroughFontSizeMultiplier, s_maxNumberOfDensityBars, MaxDensityBarHeight and the two opacities of the bars. WinUI itself lays them
   over what it drew before each time it draws a day again, so there they grow stronger. */
#define STRIKE_SIZE (5 * IM_ONE / 4)
#define BAR_HIGHEST (5 * IM_ONE)
#define BAR_OPACITY (35 * IM_ONE / 100)
#define BAR_OPACITY_OUTSIDE (10 * IM_ONE / 100)

/* One item, and what is known about it. */
typedef struct item_look {
    int32_t day;
    bool today, chosen, blocked, outside, hovered, pressed, enabled;
} item_look;

static im_fixed device(im_fixed v, im_fixed scale) {
    const int64_t to = ((int64_t)v * scale + IM_ONE / 2) >> 16;
    return to > INT32_MAX / 2 ? INT32_MAX / 2 : to < INT32_MIN / 2 ? INT32_MIN / 2 : (im_fixed)to;
}

static im_rect pixels(const im_surface *s, im_rect r) {
    return (im_rect){device(r.left, s->scale), device(r.top, s->scale), device(r.right, s->scale), device(r.bottom, s->scale)};
}

static im_fixed snapped(im_fixed px) { return (im_fixed)(((int64_t)px + IM_ONE / 2) & ~(int64_t)(IM_ONE - 1)); }

/* A border as WinUI rounds it: whole pixels, and at least one. */
static im_fixed line_width(const im_surface *s, int units) {
    const im_fixed wide = snapped(device(units * IM_ONE, s->scale));
    return wide < IM_ONE ? IM_ONE : wide;
}

static uint32_t ink_of(const im_surface *s, enum im_brush_id id) { return im_brush_over(&s->palette, id, 0, IM_ONE, s->scale); }

static uint32_t faded(uint32_t argb, im_fixed opacity) {
    const uint32_t alpha = (uint32_t)(((uint64_t)(argb >> 24) * (uint32_t)opacity + IM_ONE / 2) >> 16);
    return (argb & 0x00FFFFFFu) | alpha << 24;
}

static im_radii round_by(im_fixed r) { return (im_radii){r, r, r, r}; }
static im_rect grown(im_rect r, im_fixed by) { return (im_rect){r.left - by, r.top - by, r.right + by, r.bottom + by}; }

static im_fixed text_size_of(const im_calendar_view *ctl, const im_surface *s, im_fixed size) {
    return device((im_fixed)(((int64_t)size * ctl->text_scale) >> 16), s->scale);
}

/* In a contrast theme Windows draws text in the colour of text, or of text that is disabled, whatever the control asked for, and lays a plate of
   the window's colour under it, out to whole pixels, so that it can be read on any ground (Application.HighContrastAdjustment). */
static uint32_t adjusted(const im_surface *s, uint32_t ink, bool enabled) {
    return s->palette.theme == IM_CONTRAST ? s->palette.slot[enabled ? IM_SLOT_COLOR_WINDOW_TEXT : IM_SLOT_COLOR_DISABLED_TEXT] : ink;
}

/* Nor is anything half there: what a contrast theme shows at all it shows in full (ShouldOverrideRenderOpacity). */
static im_fixed shown_by(const im_surface *s, im_fixed opacity) {
    if (opacity <= 0) return 0;
    return opacity >= IM_ONE || s->palette.theme == IM_CONTRAST ? IM_ONE : opacity;
}

static void draw_plate(im_surface *s, im_rect r) {
    if (s->palette.theme != IM_CONTRAST) return;
    r.left &= ~(IM_ONE - 1);
    r.top &= ~(IM_ONE - 1);
    r.right = (r.right + IM_ONE - 1) & ~(IM_ONE - 1);
    r.bottom = (r.bottom + IM_ONE - 1) & ~(IM_ONE - 1);
    im_fill_argb(s, r, (im_radii){0}, s->palette.slot[IM_SLOT_COLOR_WINDOW]);
}

typedef enum text_place { TEXT_MIDDLE, TEXT_TOP } text_place;

/* One line in a box of pixels, cut with an ellipsis where the box ends. */
static bool write_line(const im_calendar_view *ctl, im_surface *s, const im_font *font, im_fixed size, im_rect box, text_place place, im_para_align align,
                       const char *text, uint32_t ink) {
    size_t n = 0;
    while (text[n]) n++;
    if (!n || box.right <= box.left || !(ink >> 24)) return true;
    const im_fixed px = text_size_of(ctl, s, size);
    const im_para_run run = {.byte_end = (uint32_t)n, .font = font, .font_size = px, .kerning = true, .color = ink, .fallback = ctl->fonts.fallback};
    const im_para_style style = {.max_width = box.right - box.left, .max_lines = 1, .wrap = IM_PARA_NO_WRAP, .trim = IM_PARA_TRIM_CHAR_ELLIPSIS, .align = align,
                                 .base_dir = IM_BIDI_BASE_AUTO,
                                 .line_height = font == ctl->fonts.semibold ? im_calendar_view_heading_line(font, px) : 0};
    im_paragraph para;
    if (!im_paragraph_build(&para, ctl->fonts.alloc, text, n, &run, 1, &style)) return false;
    int64_t y = box.top;
    if (place == TEXT_MIDDLE) {
        const int64_t high = (para.height + IM_ONE - 1) & ~(int64_t)(IM_ONE - 1); /* WinUI's layout gives it whole pixels */
        y += ((box.bottom - box.top - high) / 2 + IM_ONE / 2) & ~(int64_t)(IM_ONE - 1);
    }
    if (para.line_count) {
        const im_fixed from = (im_fixed)(box.left + para.lines[0].x);
        draw_plate(s, (im_rect){from, (im_fixed)y, (im_fixed)(from + para.lines[0].width), (im_fixed)(y + para.height)});
    }
    /* A line that is lower than its font has the room below its letters all the same. */
    if (style.line_height) y += style.line_height - im_font_scale_units(font, font->metrics.ascent - font->metrics.descent, px);
    const bool ok = im_paragraph_draw(s, ctl->fonts.alloc, &para, box.left, y);
    im_paragraph_destroy(&para);
    return ok;
}

/* The ring round what the keyboard is on: 2 units and 1 inside of them. */
static void focus_ring(im_surface *s, im_rect r, im_fixed radius, im_fixed margin) {
    const im_fixed out = snapped(device(margin, s->scale)), two = line_width(s, 2);
    const im_rect outer = grown(r, out);
    im_stroke_argb(s, outer, round_by(radius + out), two, ink_of(s, IM_BRUSH_CalendarViewFocusVisualPrimaryBrush));
    im_stroke_argb(s, grown(outer, -two), round_by(radius + out > two ? radius + out - two : 0), line_width(s, 1), ink_of(s, IM_BRUSH_CalendarViewFocusVisualSecondaryBrush));
}

/* CCalendarViewBaseItemChrome::GetItemBorderBrush. */
static bool border_of(const item_look *i, enum im_brush_id *id) {
    if (i->today && !i->chosen) return false;
    if (i->chosen && !i->blocked)
        *id = !i->enabled ? IM_BRUSH_CalendarViewSelectedDisabledBorderBrush : i->pressed ? IM_BRUSH_CalendarViewSelectedPressedBorderBrush
            : i->hovered ? IM_BRUSH_CalendarViewSelectedHoverBorderBrush : IM_BRUSH_CalendarViewSelectedBorderBrush;
    else if (!i->enabled || i->blocked || (!i->pressed && !i->hovered)) *id = IM_BRUSH_CalendarViewCalendarItemBorderBrush;
    else *id = i->pressed ? IM_BRUSH_CalendarViewPressedBorderBrush : IM_BRUSH_CalendarViewHoverBorderBrush;
    return true;
}

/* GetItemBackgroundBrush. */
static enum im_brush_id background_of(const item_look *i) {
    if (!i->enabled) return i->today ? IM_BRUSH_CalendarViewTodayDisabledBackground : IM_BRUSH_CalendarViewCalendarItemDisabledBackground;
    if (i->today)
        return i->blocked ? IM_BRUSH_CalendarViewTodayBlackoutBackground : i->pressed ? IM_BRUSH_CalendarViewTodayPressedBackground
             : i->hovered ? IM_BRUSH_CalendarViewTodayHoverBackground : IM_BRUSH_CalendarViewTodayBackground;
    if (i->blocked) return IM_BRUSH_CalendarViewBlackoutBackground;
    if (i->pressed) return IM_BRUSH_CalendarViewCalendarItemPressedBackground;
    if (i->hovered) return IM_BRUSH_CalendarViewCalendarItemHoverBackground;
    return i->outside ? IM_BRUSH_CalendarViewOutOfScopeBackground : IM_BRUSH_CalendarViewCalendarItemBackground;
}

/* GetTextBlockForeground. */
static enum im_brush_id ink_for(const item_look *i) {
    if (!i->enabled) return i->today ? IM_BRUSH_CalendarViewTodayForeground : i->chosen ? IM_BRUSH_CalendarViewSelectedDisabledForeground : IM_BRUSH_CalendarViewDisabledForeground;
    if (i->today) return i->blocked ? IM_BRUSH_CalendarViewTodayBlackoutForeground : IM_BRUSH_CalendarViewTodayForeground;
    if (i->blocked) return IM_BRUSH_CalendarViewBlackoutForeground;
    if (i->chosen) return i->pressed ? IM_BRUSH_CalendarViewSelectedPressedForeground : i->hovered ? IM_BRUSH_CalendarViewSelectedHoverForeground : IM_BRUSH_CalendarViewSelectedForeground;
    if (i->pressed) return i->outside ? IM_BRUSH_CalendarViewOutOfScopePressedForeground : IM_BRUSH_CalendarViewPressedForeground;
    if (i->outside) return i->hovered ? IM_BRUSH_CalendarViewOutOfScopeHoverForeground : IM_BRUSH_CalendarViewOutOfScopeForeground;
    return IM_BRUSH_CalendarViewCalendarItemForeground;
}

static const im_calendar_colors *colors_of(const im_calendar_view *ctl, int32_t day) {
    size_t low = 0, high = ctl->color_count;
    while (low < high) {
        const size_t middle = low + (high - low) / 2;
        if (ctl->colors[middle].day < day) low = middle + 1;
        else high = middle;
    }
    return low < ctl->color_count && ctl->colors[low].day == day ? &ctl->colors[low] : NULL;
}

/* The colours of a busy day, from below, inside of the round shape of the day: DrawDensityBar. */
static bool draw_bars(const im_calendar_view *ctl, im_surface *s, im_rect r, im_fixed radius, const item_look *i) {
    const im_calendar_colors *colors = colors_of(ctl, i->day);
    if (!colors) return true;
    const im_fixed one = device(IM_ONE, s->scale), tall = device(BAR_HIGHEST, s->scale);
    im_fixed high = (r.bottom - r.top) / IM_CALENDAR_VIEW_COLORS - one;
    if (high > tall) high = tall;
    if (high <= 0) return true;
    if (!im_layer_push_clip_rounded(s->layers, r, round_by(radius))) return false;
    im_rect bar = {r.left + one, r.bottom - high, r.right - one, r.bottom};
    for (uint32_t n = 0; n < colors->count; n++) {
        im_fill_argb(s, bar, (im_radii){0}, faded(colors->argb[n], i->outside ? BAR_OPACITY_OUTSIDE : BAR_OPACITY));
        bar.top -= high + one;
        bar.bottom -= high + one;
    }
    im_layer_pop_clip(s->layers);
    return true;
}

/* The line through a blocked day: UpdateStrikethrough. */
static bool draw_strike(const im_calendar_view *ctl, im_surface *s, im_rect r, const item_look *i, im_fixed size) {
    const enum im_brush_id id = !i->enabled ? (i->today ? IM_BRUSH_CalendarViewTodayForeground : IM_BRUSH_CalendarViewDisabledForeground) : IM_BRUSH_CalendarViewBlackoutStrikethroughBrush;
    const uint32_t ink = ink_of(s, id);
    if (!(ink >> 24)) return true;
    const im_fixed long_ = (im_fixed)(((int64_t)size * STRIKE_SIZE) >> 16), side = s->scale;
    const int64_t across = (int64_t)(r.right - r.left) * IM_ONE / side - long_, along = (int64_t)(r.bottom - r.top) * IM_ONE / side - long_;
    const im_fixed dx = across > 0 ? device((im_fixed)((across / 2) & ~(int64_t)(IM_ONE - 1)), side) : 0, dy = along > 0 ? device((im_fixed)((along / 2) & ~(int64_t)(IM_ONE - 1)), side) : 0;
    const bool rtl = ctl->days_rtl;
    const im_path_seg segs[2] = {{.cmd = IM_PATH_MOVE, .x1 = rtl ? r.right - dx : r.left + dx, .y1 = r.top + dy},
                                 {.cmd = IM_PATH_LINE, .x1 = rtl ? r.left + dx : r.right - dx, .y1 = r.bottom - dy}};
    const im_stroke_style style = {.thickness = device(IM_ONE, side), .miter_limit = 10 * IM_ONE};
    return im_path_stroke_argb(s, ctl->fonts.alloc, &(im_path_data){segs, 2, IM_FILL_NON_ZERO}, &style, ink);
}

/* The text of an item, and the label over the first day of a month or the first month of a year. */
static bool write_item(const im_calendar_view *ctl, im_surface *s, im_calendar_zoom zoom, im_rect r, const item_look *i) {
    static const im_calendar_words says[3] = {IM_CALENDAR_SAY_DAY, IM_CALENDAR_SAY_MONTH_SHORT, IM_CALENDAR_SAY_YEAR};
    const bool days = zoom == IM_CALENDAR_ZOOM_MONTH;
    const im_fixed *margin = im_value(&s->palette, days ? IM_VALUE_CalendarViewDayItemMargin : IM_VALUE_CalendarViewMonthYearItemMargin);
    const im_fixed size = *im_value(&s->palette, days ? IM_VALUE_CalendarViewDayItemFontSize : IM_VALUE_CalendarViewMonthYearItemFontSize), scale = s->scale;
    const uint32_t ink = adjusted(s, ink_of(s, ink_for(i)), i->enabled);
    char text[IM_CALENDAR_NAME_MAX];
    im_rect box = grown(r, -line_width(s, 1));
    if (days) box.bottom -= snapped(device(4 * IM_ONE, scale));
    const im_rect inner = {box.left + device(margin[0], scale), box.top + device(margin[1], scale), box.right - device(margin[2], scale), box.bottom - device(margin[3], scale)};
    (void)im_calendar_write(ctl->names, says[zoom], i->day, text, sizeof text);
    if (!write_line(ctl, s, ctl->fonts.body, size, inner, TEXT_MIDDLE, IM_PARA_ALIGN_CENTER, text, ink)) return false;
    if (!ctl->labels_shown || zoom == IM_CALENDAR_ZOOM_DECADE) return true;
    im_calendar_span span;
    const im_calendar calendar = ctl->names->calendar;
    const im_calendar_unit unit = days ? IM_CALENDAR_MONTH : IM_CALENDAR_YEAR;
    if (!im_calendar_span_of(calendar, unit, im_calendar_index_of(calendar, unit, i->day), &span)) return true;
    if (days ? span.first != i->day : im_calendar_index_of(calendar, IM_CALENDAR_MONTH, span.first) != im_calendar_index_of(calendar, IM_CALENDAR_MONTH, i->day)) return true;
    margin = im_value(&s->palette, days ? IM_VALUE_CalendarViewFirstOfMonthLabelMargin : IM_VALUE_CalendarViewFirstOfYearDecadeLabelMargin);
    box.top += device(margin[1], scale);
    (void)im_calendar_write(ctl->names, days ? IM_CALENDAR_SAY_MONTH_SHORT : IM_CALENDAR_SAY_YEAR, i->day, text, sizeof text);
    return write_line(ctl, s, ctl->fonts.body, *im_value(&s->palette, days ? IM_VALUE_CalendarViewFirstOfMonthLabelFontSize : IM_VALUE_CalendarViewFirstOfYearDecadeLabelFontSize),
                      box, TEXT_TOP, IM_PARA_ALIGN_CENTER, text, ink);
}

/* The chosen range, when it is more than a day. */
static bool range_of(const im_calendar_view *ctl, im_calendar_run *days) {
    if (ctl->selection != IM_CALENDAR_SELECT_RANGE) return false;
    if (!im_calendar_view_preview(ctl, days)) {
        if (!ctl->chosen_count) return false;
        *days = ctl->room[0];
    }
    return days->first < days->last;
}

/* The band that joins the ends of a range. WinUI has no range: its colour is the one of a day under the pointer. */
static void draw_band(const im_calendar_view *ctl, im_surface *s, im_calendar_run range, int32_t item, im_rect r) {
    const int32_t day = ctl->least + item;
    int32_t column;
    (void)im_calendar_view_row(ctl, IM_CALENDAR_ZOOM_MONTH, item, &column);
    if (day < range.first || day > range.last) return;
    im_rect band = r;
    /* Up to the next day, so that no two pieces lie on each other. A week and the range itself end round. */
    const bool starts = day == range.first || !column, stops = day == range.last || column == 6;
    if (!stops) {
        const im_rect next = pixels(s, im_calendar_view_item_rect(ctl, IM_CALENDAR_ZOOM_MONTH, item + 1));
        if (ctl->days_rtl) band.left = next.right;
        else band.right = next.left;
    }
    const im_fixed round = (r.bottom - r.top) / 2;
    im_radii ends = {0};
    if (ctl->days_rtl ? stops : starts) ends.top_left = ends.bottom_left = round;
    if (ctl->days_rtl ? starts : stops) ends.top_right = ends.bottom_right = round;
    if (band.right > band.left) im_fill_argb(s, band, ends, ink_of(s, IM_BRUSH_CalendarViewCalendarItemHoverBackground));
}

static bool draw_item(const im_calendar_view *ctl, im_surface *s, im_calendar_zoom zoom, im_calendar_page page, const im_calendar_run *range, int32_t item) {
    const im_calendar_items items = im_calendar_view_items(ctl, zoom);
    const bool now = zoom == ctl->zoom, days = zoom == IM_CALENDAR_ZOOM_MONTH;
    item_look look = {.day = im_calendar_items_day(&items, item), .enabled = ctl->is_enabled};
    const im_rect r = pixels(s, im_calendar_view_item_rect(ctl, zoom, item));
    look.today = ctl->today_marked && ctl->today >= ctl->least && ctl->today <= ctl->most && im_calendar_items_find(&items, ctl->today) == item;
    look.blocked = days && im_calendar_view_day_blocked(ctl, look.day);
    look.chosen = days && im_calendar_view_day_chosen(ctl, look.day);
    look.outside = ctl->others_marked && ctl->is_enabled && !im_calendar_view_by_finger(ctl) && (item < page.first || item > page.last);
    look.hovered = now && ctl->is_enabled && ctl->hovered == IM_CALENDAR_PART_ITEM && ctl->hovered_item == item;
    look.pressed = now && ctl->is_enabled && ctl->pressed == IM_CALENDAR_PART_ITEM && ctl->pressed_item == item;
    im_fixed radius = (r.right - r.left < r.bottom - r.top ? r.right - r.left : r.bottom - r.top) / 2;
    const im_fixed one = line_width(s, 1);
    im_fill_argb(s, r, round_by(radius), ink_of(s, background_of(&look)));
    if (days && !draw_bars(ctl, s, r, radius, &look)) return false;
    enum im_brush_id border;
    /* Inside of a range only its two ends have the ring of a chosen day, except where a theme has no band to show it. */
    const bool inside = days && range && look.day > range->first && look.day < range->last && s->palette.theme != IM_CONTRAST;
    if (!inside && border_of(&look, &border)) {
        im_stroke_argb(s, r, round_by(radius), one, ink_of(s, border));
        if (look.today && look.chosen) im_stroke_argb(s, grown(r, -one), round_by(radius - one), one, ink_of(s, IM_BRUSH_CalendarViewTodaySelectedInnerBorderBrush));
    }
    /* The line lies over the text, which in a contrast theme has a plate. */
    return write_item(ctl, s, zoom, r, &look) && (!look.blocked || draw_strike(ctl, s, r, &look, *im_value(&s->palette, IM_VALUE_CalendarViewDayItemFontSize)));
}

static bool draw_zoom(const im_calendar_view *ctl, im_surface *s, im_calendar_zoom zoom, uint32_t now_ms) {
    int32_t first, last;
    bool ok = true;
    if (zoom == IM_CALENDAR_ZOOM_MONTH)
        for (int column = 0; column < 7 && ok; column++) {
            char name[] = "WeekDay1";
            name[7] = (char)('1' + column);
            const uint32_t ink = im_engine_states_sample_color(&ctl->sm, name, "Foreground", now_ms, ink_of(s, IM_BRUSH_CalendarViewForeground));
            const im_rect box = pixels(s, im_calendar_view_weekday_rect(ctl, column));
            ok = write_line(ctl, s, ctl->fonts.semibold, im_type_ramp(IM_TYPE_CAPTION)->font_size, box, TEXT_MIDDLE, IM_PARA_ALIGN_CENTER,
                            im_calendar_names_get(ctl->names, IM_CALENDAR_WEEKDAY_SHORT + (ctl->first_weekday + column) % 7), adjusted(s, ink, ctl->is_enabled));
        }
    const im_rect clip = pixels(s, im_calendar_view_viewport(ctl, zoom));
    if (!ok || clip.right <= clip.left || clip.bottom <= clip.top || !im_calendar_view_seen(ctl, zoom, &first, &last)) return ok;
    const im_calendar_items items = im_calendar_view_items(ctl, zoom);
    const im_calendar_page page = zoom == ctl->zoom ? ctl->page : im_calendar_items_seen(&items, first, last);
    im_calendar_run range;
    const bool ranged = zoom == IM_CALENDAR_ZOOM_MONTH && range_of(ctl, &range);
    if (!im_layer_push_clip_rect(s->layers, clip)) return false;
    for (int32_t item = first; ranged && item <= last; item++) draw_band(ctl, s, range, item, pixels(s, im_calendar_view_item_rect(ctl, zoom, item)));
    for (int32_t item = first; item <= last && ok; item++) ok = draw_item(ctl, s, zoom, page, ranged ? &range : NULL, item);
    im_layer_pop_clip(s->layers);
    return ok;
}

/* A zoom on its way in or out: smaller or larger round the middle of the days, and faded as a whole. */
static bool draw_moving(const im_calendar_view *ctl, im_surface *s, im_calendar_zoom zoom, uint32_t now_ms) {
    const im_calendar_view_parts *parts = &im_calendar_view_zooms[zoom];
    const im_fixed opacity = shown_by(s, im_engine_states_sample_fixed(&ctl->sm, parts->layer, "Opacity", now_ms, zoom == ctl->zoom ? IM_ONE : 0));
    const im_fixed grow = im_engine_states_sample_fixed(&ctl->sm, parts->transform, "ScaleX", now_ms, IM_ONE);
    if (!opacity) return true;
    if (opacity == IM_ONE && grow == IM_ONE) return draw_zoom(ctl, s, zoom, now_ms);
    const im_rect under = pixels(s, im_calendar_view_under(ctl));
    /* The transform counts from the corner of its own element, which for months and years stands 2 units inside. */
    const im_fixed aside = zoom == IM_CALENDAR_ZOOM_MONTH ? 0 : device(2 * IM_ONE, s->scale);
    const im_fixed x = under.left + (under.right - under.left) / 2 + (ctl->days_rtl ? -aside : aside), y = under.top + (under.bottom - under.top) / 2 + aside;
    const im_transform local = im_transform_scale_at(grow, grow, x, y), *saved = s->transform;
    im_transform both = local;
    if (saved && !im_transform_multiply(&local, saved, &both)) return false;
    if (im_layer_push(s->layers, under, (uint8_t)(((int64_t)opacity * 255 + IM_ONE / 2) >> 16), false, (im_radii){0}) == IM_LAYER_ERR) return false;
    s->transform = &both;
    const bool ok = draw_zoom(ctl, s, zoom, now_ms);
    s->transform = saved;
    im_layer_pop(s->layers);
    return ok;
}

/* The arrows of WinUI are characters of its symbol font. This is their shape, measured: a triangle 8 wide and 6 high with round corners. In
   thousandths of an eighth of the size of the font, across from the middle and down from the tip. */
static const struct { im_path_cmd cmd; short at[3][2]; } arrow[] = {
    {IM_PATH_MOVE, {{-1184, 620}}},
    {IM_PATH_CUBIC, {{-612, -207}, {612, -207}, {1184, 620}}},
    {IM_PATH_LINE, {{3822, 4431}}},
    {IM_PATH_CUBIC, {{4281, 5095}, {3807, 6000}, {3000, 6000}}},
    {IM_PATH_LINE, {{-3000, 6000}}},
    {IM_PATH_CUBIC, {{-3807, 6000}, {-4281, 5095}, {-3822, 4431}}},
    {IM_PATH_CLOSE, {{0}}},
};
enum { ARROW_SEGS = sizeof arrow / sizeof arrow[0] };

static bool draw_arrow(const im_calendar_view *ctl, im_surface *s, im_rect r, bool down, uint32_t ink) {
    const im_fixed size = text_size_of(ctl, s, *im_value(&s->palette, IM_VALUE_CalendarViewNavigationButtonFontSize));
    const int64_t x = r.left + (int64_t)(r.right - r.left) / 2, top = snapped(r.top + (r.bottom - r.top - size) / 2);
    im_path_seg segs[ARROW_SEGS] = {0};
    draw_plate(s, (im_rect){(im_fixed)(x - size / 2), (im_fixed)top, (im_fixed)(x + size / 2), (im_fixed)(top + size)});
    for (int i = 0; i < ARROW_SEGS; i++) {
        im_fixed at[3][2];
        for (int k = 0; k < 3; k++) {
            const int along = 1000 + arrow[i].at[k][1];
            at[k][0] = (im_fixed)(x + (int64_t)size * arrow[i].at[k][0] / 8000);
            at[k][1] = (im_fixed)(top + (int64_t)size * (down ? 8000 - along : along) / 8000);
        }
        segs[i] = (im_path_seg){.cmd = arrow[i].cmd, .x1 = at[0][0], .y1 = at[0][1], .x2 = at[1][0], .y2 = at[1][1], .x3 = at[2][0], .y3 = at[2][1]};
    }
    return im_path_fill_argb(s, ctl->fonts.alloc, &(im_path_data){segs, ARROW_SEGS, IM_FILL_NON_ZERO}, ink);
}

static bool draw_button(const im_calendar_view *ctl, im_surface *s, im_calendar_part part, uint32_t now_ms) {
    const im_engine_state *sm = &ctl->buttons[part];
    const bool header = part == IM_CALENDAR_PART_HEADER;
    const im_rect r = pixels(s, im_calendar_view_part_rect(ctl, part));
    if (r.right <= r.left || r.bottom <= r.top) return true;
    const im_fixed radius = device(*im_value(&s->palette, IM_VALUE_ControlCornerRadius), s->scale), one = line_width(s, 1);
    /* BackgroundSizing is InnerBorderEdge: the background ends where the border begins. */
    im_fill_argb(s, grown(r, -one), round_by(radius > one ? radius - one : 0), im_engine_states_sample_color(sm, "Text", "Background", now_ms, ink_of(s, IM_BRUSH_CalendarViewNavigationButtonBackground)));
    im_stroke_argb(s, r, round_by(radius), one, im_engine_states_sample_color(sm, "Text", "BorderBrush", now_ms, ink_of(s, IM_BRUSH_CalendarViewNavigationButtonBorderBrush)));
    /* At rest the three have the Foreground of the view, whatever their own resources say. */
    uint32_t ink = im_engine_states_sample_color(sm, "Text", "Foreground", now_ms, ink_of(s, IM_BRUSH_CalendarViewForeground));
    ink = adjusted(s, ink, im_calendar_view_part_enabled(ctl, part));
    if (!header) return draw_arrow(ctl, s, r, part == IM_CALENDAR_PART_NEXT, ink);
    char text[2 * IM_CALENDAR_NAME_MAX + 8];
    (void)im_calendar_view_header(ctl, text, sizeof text);
    const im_fixed opacity = im_engine_states_sample_fixed(&ctl->sm, "HeaderButton", "Opacity", now_ms, IM_ONE);
    ink = faded(ink, shown_by(s, opacity));
    const im_fixed *room = im_value(&s->palette, IM_VALUE_CalendarViewHeaderNavigationButtonPadding), scale = s->scale;
    const im_fixed left = ctl->flow_rtl ? room[2] : room[0], right = ctl->flow_rtl ? room[0] : room[2];
    const im_rect box = {r.left + one + device(left, scale), r.top + one + device(room[1], scale), r.right - one - device(right, scale), r.bottom - one - device(room[3], scale)};
    return write_line(ctl, s, ctl->fonts.semibold, *im_value(&s->palette, IM_VALUE_CalendarViewHeaderNavigationButtonFontSize), box, TEXT_MIDDLE,
                      ctl->flow_rtl ? IM_PARA_ALIGN_RIGHT : IM_PARA_ALIGN_LEFT, text, ink);
}

static void draw_focus(const im_calendar_view *ctl, im_surface *s) {
    if (!ctl->has_focus || !ctl->focus_seen || !ctl->is_enabled) return;
    if (ctl->focus != IM_CALENDAR_PART_ITEM) {
        const im_fixed margin = -im_value(&s->palette, IM_VALUE_CalendarViewNavigationButtonFocusVisualMargin)[0];
        focus_ring(s, pixels(s, im_calendar_view_part_rect(ctl, ctl->focus)), device(*im_value(&s->palette, IM_VALUE_ControlCornerRadius), s->scale), margin);
        return;
    }
    int32_t first, last;
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    const int32_t item = im_calendar_items_find(&items, ctl->shown);
    if (!im_calendar_view_seen(ctl, ctl->zoom, &first, &last) || item < first || item > last) return;
    const im_rect r = pixels(s, im_calendar_view_item_rect(ctl, ctl->zoom, item));
    if (!im_layer_push_clip_rect(s->layers, pixels(s, im_calendar_view_under(ctl)))) return;
    focus_ring(s, r, (r.right - r.left < r.bottom - r.top ? r.right - r.left : r.bottom - r.top) / 2, 3 * IM_ONE);
    im_layer_pop_clip(s->layers);
}

bool im_calendar_view_draw(im_calendar_view *ctl, im_surface *surface, uint32_t now_ms) {
    if (!ctl || !surface || !surface->layers || !ctl->laid_out) return false;
    im_surface *s = surface;
    const im_rect box = pixels(s, ctl->bounds);
    if (box.right <= box.left || box.bottom <= box.top) return true;
    const im_fixed one = line_width(s, 1), radius = device(*im_value(&s->palette, IM_VALUE_ControlCornerRadius), s->scale);
    if (!im_layer_push_clip_rounded(s->layers, box, round_by(radius))) return false;
    /* The border lies on what is behind the view and not on its background (InnerBorderEdge). */
    im_fill_argb(s, grown(box, -one), round_by(radius > one ? radius - one : 0), ink_of(s, IM_BRUSH_CalendarViewBackground));
    bool ok = true;
    for (int i = 0; i < 3 && ok; i++) ok = draw_button(ctl, s, (im_calendar_part)i, now_ms);
    const im_rect under = pixels(s, im_calendar_view_under(ctl));
    const uint32_t border = ink_of(s, IM_BRUSH_CalendarViewBorderBrush);
    im_fill_argb(s, (im_rect){box.left + one, under.top - one, box.right - one, under.top}, (im_radii){0}, border);
    if (ok && under.right > under.left && under.bottom > under.top) {
        ok = im_layer_push_clip_rect(s->layers, under);
        if (ok) {
            for (int i = 0; i < 3 && ok; i++) ok = draw_moving(ctl, s, (im_calendar_zoom)i, now_ms);
            im_layer_pop_clip(s->layers);
        }
    }
    if (ok) draw_focus(ctl, s);
    im_stroke_argb(s, box, round_by(radius), one, border);
    im_layer_pop_clip(s->layers);
    return ok;
}
