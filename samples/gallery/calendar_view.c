/* A calendar at work: the user chooses a range of days, two of which can not be chosen, and the page tells it below. */
#include "calendar_view.h"
#include "ui/controls/calendar_view.h"
#include "layer.h"
#include "text.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
#define EDGE U(24)

static im_fixed scaled(im_fixed value, im_fixed scale) { return (im_fixed)(((int64_t)value * scale + IM_ONE / 2) / IM_ONE); }

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

static bool same(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

static void add(gallery_calendar *page, const char *text) {
    size_t at = length(page->says);
    while (*text && at + 1u < sizeof page->says) page->says[at++] = *text++;
    page->says[at] = 0;
}

static void add_day(gallery_calendar *page, int32_t day) {
    char date[2 * IM_CALENDAR_NAME_MAX];
    (void)im_calendar_write(page->view.names, IM_CALENDAR_SAY_DATE, day, date, sizeof date);
    add(page, date);
}

/* What is chosen, as a program would keep it. */
static void say(gallery_calendar *page) {
    size_t count;
    const im_calendar_run *days = im_calendar_view_chosen(&page->view, &count);
    char number[64];
    page->says[0] = 0;
    if (page->is_refused) {
        add_day(page, page->refused);
        add(page, " can not be chosen");
    } else if (!count) add(page, "Choose the first day");
    else if (page->view.range_open) {
        add(page, "From ");
        add_day(page, days[0].first);
        add(page, " to?");
    } else {
        add_day(page, days[0].first);
        add(page, " to ");
        add_day(page, days[0].last);
        (void)im_calendar_write_number(page->view.names, (int32_t)im_calendar_view_chosen_days(&page->view), number, sizeof number);
        add(page, ": ");
        add(page, number);
        add(page, days[0].first == days[0].last ? " day" : " days");
    }
    if (page->open) (void)im_peer_set_name(&page->peers, page->line, page->says, length(page->says));
}

static void told(im_calendar_view *view, const im_calendar_event *event, IM_CONTEXT void *context) {
    gallery_calendar *page = context;
    (void)view;
    if (event->kind == IM_CALENDAR_EVENT_SHOWN) return;
    page->is_refused = event->kind == IM_CALENDAR_EVENT_BLOCKED;
    page->refused = event->blocked;
    say(page);
}

void gallery_calendar_look(gallery_calendar *page, const im_appearance *look, uint32_t now) {
    (void)im_calendar_view_set_palette(&page->view, &look->palette, now);
    im_calendar_view_set_reduced_motion(&page->view, look->reduced_animation, now);
    (void)im_calendar_view_set_text_scale(&page->view, im_scale_text_size(IM_ONE, look->text_scale_percent));
    page->text_percent = look->text_scale_percent;
}

void gallery_calendar_place(gallery_calendar *page, im_fixed width, im_fixed scale, uint32_t now) {
    im_fixed wide, high;
    im_calendar_view_measure(&page->view, &wide, &high);
    im_calendar_view_layout(&page->view, (im_rect){EDGE, EDGE, EDGE + wide, EDGE + high}, scale, now);
    const im_fixed top = EDGE + high + U(12);
    (void)im_peer_set_bounds(&page->peers, page->line, (im_rect){EDGE, top, width > 2 * EDGE ? width - EDGE : EDGE, top + im_scale_text_size(U(40), page->text_percent)});
}

bool gallery_calendar_open(gallery_calendar *page, const im_calendar_fonts *fonts, const im_appearance *look, const im_calendar_names *names, int32_t today) {
    *page = (gallery_calendar){.alloc = fonts->alloc, .font = fonts->body};
    if (im_peer_tree_init(&page->peers, page->alloc) != IM_PEER_OK) return false;
    if (!im_calendar_view_init(&page->view, &look->palette, names, fonts, page->room, sizeof page->room / sizeof page->room[0], today)) return false;
    page->open = true;
    page->blocked = (im_calendar_run){today + 9, today + 10};
    page->busy[0] = (im_calendar_colors){.day = today + 2, .count = 2, .argb = {0xFF0F7B0Fu, 0xFF9D5D00u}};
    page->busy[1] = (im_calendar_colors){.day = today + 5, .count = 3, .argb = {0xFF0F7B0Fu, 0xFF9D5D00u, 0xFFC42B1Cu}};
    im_calendar_view_set_listener(&page->view, told, page);
    gallery_calendar_look(page, look, 0u);
    const uint32_t seen = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT;
    const im_peer_desc all = {.role = IM_ROLE_WINDOW, .state_flags = seen, .explicit_name = "Calendar", .automation_id = "CalendarPage"};
    const im_peer_desc line = {.role = IM_ROLE_TEXT, .state_flags = seen, .explicit_name = "", .automation_id = "Chosen"};
    im_peer_id window = IM_PEER_NONE, view = IM_PEER_NONE;
    const bool ok = im_calendar_view_set_selection(&page->view, IM_CALENDAR_SELECT_RANGE, 0u) && im_calendar_view_set_blocked(&page->view, &page->blocked, 1u, false, 0u) &&
                    im_calendar_view_set_colors(&page->view, page->busy, 2u) && im_peer_create(&page->peers, IM_PEER_NONE, &all, &window) == IM_PEER_OK &&
                    im_calendar_view_create_peer(&page->view, &page->peers, window, &view) == IM_PEER_OK && im_peer_create(&page->peers, window, &line, &page->line) == IM_PEER_OK &&
                    im_peer_set_live_setting(&page->peers, page->line, IM_LIVE_POLITE) == IM_PEER_OK;
    im_calendar_view_set_marks(&page->view, true, true);
    gallery_calendar_place(page, U(GALLERY_CALENDAR_WIDTH), IM_ONE, 0u);
    say(page);
    return ok;
}

void gallery_calendar_close(gallery_calendar *page) {
    if (page->open) im_calendar_view_destroy(&page->view);
    im_peer_tree_destroy(&page->peers);
    page->open = false;
}

bool gallery_calendar_draw(gallery_calendar *page, im_surface *surface, uint32_t now) {
    const bool moves = im_calendar_view_step(&page->view, now); /* first, so that the last step of a movement is seen too */
    im_layer_ctx layers;
    const bool own = !surface->layers && im_layer_init(&layers, surface, page->alloc, 0u); /* what the days are clipped with */
    if (own) surface->layers = &layers;
    (void)im_calendar_view_draw(&page->view, surface, now);
    if (own) {
        surface->layers = NULL;
        im_layer_destroy(&layers);
    }
    im_peer_info line;
    if (!page->font || im_peer_get_info(&page->peers, page->line, &line) != IM_PEER_OK) return moves;
    const im_text_style style = {.font = page->font, .font_size = scaled(im_scale_text_size(U(14), page->text_percent), surface->scale),
                                 .max_width = scaled(line.bounds.right - line.bounds.left, surface->scale), .wrap = IM_TEXT_WRAP,
                                 .color = im_brush_over(&surface->palette, IM_BRUSH_TextFillColorPrimaryBrush, 0, IM_ONE, surface->scale), .kerning = true};
    im_text_layout text;
    if (!im_text_layout_build(&text, page->alloc, page->says, length(page->says), &style)) return moves;
    (void)im_text_layout_draw(surface, page->alloc, &text, &style, scaled(line.bounds.left, surface->scale), scaled(line.bounds.top, surface->scale));
    im_text_layout_destroy(&text);
    return moves;
}

/* ---- one of each look, as reference/cases/calendar_view.json asks WinUI for it ---- */

enum { MAY_5 = 16926, MAY_16 = 16937, MAY_18 = 16939, MAY_20 = 16941, MAY_26 = 16947 }; /* of 2016, as days since 1970 */

static void point(im_calendar_view *view, im_input_event_kind kind, im_rect at, im_fixed scale) {
    const im_input_event event = {.kind = kind, .device = IM_DEVICE_MOUSE, .dev_x = scaled(at.left / 2 + at.right / 2, scale), .dev_y = scaled(at.top / 2 + at.bottom / 2, scale), .timestamp_ms = 1000u};
    (void)im_calendar_view_on_event(view, &event, scale);
}

bool gallery_page_calendar_view(im_surface *surface, im_rect bounds, const im_calendar_fonts *fonts, const im_calendar_names *names, const char *look, int32_t today,
                                bool rtl, bool (*inspect)(im_calendar_view *view, IM_CONTEXT void *ctx), IM_CONTEXT void *ctx) {
    static const im_calendar_run one = {MAY_18, MAY_18}, several[] = {{MAY_16, MAY_18}, {MAY_26, MAY_26}}, blocked[] = {{MAY_18 + 2, MAY_18 + 3}, {MAY_26 + 1, MAY_26 + 1}};
    static const im_calendar_colors busy[] = {{.day = MAY_16, .count = 3, .argb = {0xFF0F7B0Fu, 0xFF9D5D00u, 0xFFC42B1Cu}}, {.day = MAY_26 - 2, .count = 10, .argb = {0xFF0F7B0Fu, 0xFF9D5D00u, 0xFFC42B1Cu,
        0xFF0F7B0Fu, 0xFF9D5D00u, 0xFFC42B1Cu, 0xFF0F7B0Fu, 0xFF9D5D00u, 0xFFC42B1Cu, 0xFF0F7B0Fu}}};
    static const char *const looks[] = {"Normal", "Disabled", "ViewChanged", "ViewChanging", "Month", "Year", "Decade", "PointerOver", "Focus", "HeaderPointerOver", "Today"};
    size_t which = 0;
    while (which < sizeof looks / sizeof looks[0] && !same(look, looks[which])) which++;
    if (which == sizeof looks / sizeof looks[0]) return false;
    im_calendar_view view;
    im_calendar_run room[14];
    if (!im_calendar_view_init(&view, &surface->palette, names, fonts, room, sizeof room / sizeof room[0], today)) return false;
    im_calendar_view_set_reduced_motion(&view, true, 0u);
    im_calendar_view_set_rtl(&view, rtl);
    bool ok = which != 2 || im_calendar_view_set_weeks(&view, 2, 0u);
    /* In the middle, as large as it has to be, and on a whole unit. */
    im_fixed width, height;
    im_calendar_view_measure(&view, &width, &height);
    const im_fixed half = IM_ONE / 2, left = ((bounds.right - bounds.left - width) / 2 + half) & ~(IM_ONE - 1), top = ((bounds.bottom - bounds.top - height) / 2 + half) & ~(IM_ONE - 1);
    if (left > 0) bounds = (im_rect){bounds.left + left, bounds.top, bounds.left + left + width, bounds.bottom};
    if (top > 0) bounds = (im_rect){bounds.left, bounds.top + top, bounds.right, bounds.top + top + height};
    im_calendar_view_layout(&view, bounds, surface->scale, 0u);
    if (which != 10) {
        im_calendar_view_show(&view, MAY_20, 0u);
        ok = im_calendar_view_choose(&view, &one, 1u, 0u);
    }
    switch (which) {
    case 1: im_calendar_view_set_enabled(&view, false, 0u); break;
    case 4:
        im_calendar_view_set_marks(&view, true, true);
        ok = ok && im_calendar_view_set_selection(&view, IM_CALENDAR_SELECT_MULTIPLE, 0u) && im_calendar_view_choose(&view, several, 2u, 0u) &&
             im_calendar_view_set_blocked(&view, blocked, 2u, false, 0u) && im_calendar_view_set_colors(&view, busy, 2u);
        break;
    case 5: ok = ok && im_calendar_view_set_zoom(&view, IM_CALENDAR_ZOOM_YEAR, 0u); break;
    case 6: ok = ok && im_calendar_view_set_zoom(&view, IM_CALENDAR_ZOOM_DECADE, 0u); break;
    case 7: point(&view, IM_INPUT_POINTER_MOVE, im_calendar_view_day_rect(&view, MAY_5), surface->scale); break;
    case 8: im_calendar_view_set_focus(&view, true, true, true, 0u); break;
    case 9: point(&view, IM_INPUT_POINTER_MOVE, im_calendar_view_part_rect(&view, IM_CALENDAR_PART_HEADER), surface->scale); break;
    default: break;
    }
    (void)im_calendar_view_step(&view, 20000u);
    ok = ok && im_calendar_view_draw(&view, surface, 20000u) && (!inspect || inspect(&view, ctx));
    im_calendar_view_destroy(&view);
    return ok;
}
