/* Impossible UI: the picture of the navigation view. Portable, see controls/navigation_view.h.
   Ported from pinned microsoft-ui-xaml (MIT): controls/dev/NavigationView/NavigationView.xaml, NavigationView_themeresources.xaml,
   NavigationBackButton.xaml and NavigationView.cpp, and controls/dev/SplitView/SplitView_themeresources.xaml. */
#include "navigation_view_internal.h"
#include "theme.h"
#include "transform.h"

#define DIP(n) ((im_fixed)((n) * IM_ONE))
#define FLYOUT_DEPTH DIP(32) /* what WinUI's Flyout gives itself (Popup's ThemeShadow) */

/* What everything here needs to know. */
typedef struct nav_paint {
    im_navigation_view *ctl;
    im_surface *s;
    uint32_t now_ms;
} nav_paint;

static bool empty(im_rect r) { return r.right <= r.left || r.bottom <= r.top; }

static im_fixed device(im_fixed v, im_fixed scale) {
    const int64_t to = ((int64_t)v * scale + IM_ONE / 2) >> 16;
    return to > INT32_MAX / 2 ? INT32_MAX / 2 : to < INT32_MIN / 2 ? INT32_MIN / 2 : (im_fixed)to;
}

static im_fixed snapped(im_fixed px) { return (im_fixed)(((int64_t)px + IM_ONE / 2) & ~(int64_t)(IM_ONE - 1)); }

/* Layout rounds every place to whole pixels. */
static im_rect pixels(const im_surface *s, im_rect r) {
    return (im_rect){snapped(device(r.left, s->scale)), snapped(device(r.top, s->scale)), snapped(device(r.right, s->scale)), snapped(device(r.bottom, s->scale))};
}

static im_rect own_pixels(const nav_paint *p, im_rect r) { return pixels(p->s, im_nav_shown(p->ctl, r)); }

/* A line as WinUI rounds it: whole pixels, and at least one. */
static im_fixed line_width(const im_surface *s, im_fixed units) {
    const im_fixed wide = snapped(device(units, s->scale));
    return units <= 0 ? 0 : wide < IM_ONE ? IM_ONE : wide;
}

static uint32_t ink_of(const im_surface *s, enum im_brush_id id) { return im_brush_over(&s->palette, id, 0, IM_ONE, s->scale); }

static uint32_t faded(uint32_t argb, im_fixed opacity) {
    const uint32_t alpha = (uint32_t)(((uint64_t)(argb >> 24) * (uint32_t)opacity + IM_ONE / 2) >> 16);
    return (argb & 0x00FFFFFFu) | alpha << 24;
}

/* What a contrast theme shows at all it shows in full (ShouldOverrideRenderOpacity). */
static im_fixed shown_by(const im_surface *s, im_fixed opacity) {
    if (opacity <= 0) return 0;
    return opacity >= IM_ONE || s->palette.theme == IM_CONTRAST ? IM_ONE : opacity;
}

static im_radii round_by(im_fixed r) { return (im_radii){r, r, r, r}; }
static im_rect grown(im_rect r, im_fixed by) { return (im_rect){r.left - by, r.top - by, r.right + by, r.bottom + by}; }
static im_fixed corner(const im_surface *s, enum im_value_id id) { return device(*im_value(&s->palette, id), s->scale); }

/* The ring round what the keyboard is on: 2 units and 1 inside of them. WinUI's templates give it no margin here. */
static void focus_ring(im_surface *s, im_rect r, im_fixed beside) {
    const im_fixed radius = corner(s, IM_VALUE_ControlCornerRadius), two = line_width(s, DIP(2)), out = snapped(device(beside, s->scale));
    r.left -= out;
    r.right += out;
    im_stroke_argb(s, r, round_by(radius), two, ink_of(s, IM_BRUSH_FocusStrokeColorOuterBrush));
    im_stroke_argb(s, grown(r, -two), round_by(radius > two ? radius - two : 0), line_width(s, IM_ONE), ink_of(s, IM_BRUSH_FocusStrokeColorInnerBrush));
}

/* Down to a whole pixel. */
static int64_t snapped_down(int64_t v) { return v & ~(int64_t)(IM_ONE - 1); }

/* How far a heading moves out of its box: the first letter begins with its ink and not with the room before that (OpticalMarginAlignment). */
static im_fixed trimmed(const im_paragraph *para, bool right) {
    const im_para_glyph *at = NULL;
    im_glyph_metrics m;
    for (uint32_t i = 0; i < para->lines[0].glyph_count; i++) {
        const im_para_glyph *one = &para->glyphs[para->lines[0].glyph_start + i];
        if (!at || (right ? one->x > at->x : one->x < at->x)) at = one;
    }
    if (!at || !at->font || !im_font_glyph_metrics(at->font, at->glyph_id, &m) || m.is_empty) return 0;
    const im_fixed size = para->runs[0].font_size;
    return right ? im_font_scale_units(at->font, m.advance_width - m.x_max, size) : -im_font_scale_units(at->font, m.x_min, size);
}

/* One line in a box of pixels, in the middle of its height. What does not fit is cut off, as in WinUI, whose templates ask for no ellipsis. */
static bool write_line(const nav_paint *p, im_rect box, im_fixed y, bool semibold, im_fixed smaller, bool middle, const char *text, uint32_t ink) {
    im_surface *s = p->s;
    if (!text || !text[0] || box.right <= box.left || !(ink >> 24)) return true;
    im_para_run run;
    im_para_style style;
    im_nav_text_style(p->ctl, semibold, &run, &style, text);
    run.font_size = device(smaller ? smaller : run.font_size, s->scale);
    run.color = ink;
    style.max_width = box.right - box.left;
    style.trim = IM_PARA_TRIM_NONE;
    style.align = middle ? IM_PARA_ALIGN_CENTER : p->ctl->flow_rtl ? IM_PARA_ALIGN_RIGHT : IM_PARA_ALIGN_LEFT;
    im_paragraph para;
    if (!im_paragraph_build(&para, p->ctl->alloc, text, run.byte_end, &run, 1, &style)) return false;
    /* WinUI's layout gives it whole pixels. The line of a heading has the height of the font's hhea table, with its baseline on a whole pixel too. */
    const bool heading = semibold && run.font && run.font->hhea_height;
    const int64_t high = ((heading ? im_font_scale_units(run.font, run.font->hhea_height, run.font_size) : para.height) + IM_ONE - 1) & ~(int64_t)(IM_ONE - 1);
    int64_t top = (int64_t)box.top + y + (((box.bottom - box.top - high) / 2 + IM_ONE / 2) & ~(int64_t)(IM_ONE - 1));
    if (heading && para.line_count) top = snapped_down(top + im_font_scale_units(run.font, run.font->hhea_ascent, run.font_size)) - para.lines[0].baseline;
    bool ok = true;
    if (para.line_count) {
        const im_para_line *line = &para.lines[0];
        const bool right = !middle && p->ctl->flow_rtl, long_one = !middle && line->width > style.max_width;
        /* A letter in the middle begins on a whole pixel, as WinUI's box around it does. */
        const im_fixed by = (semibold ? trimmed(&para, right) : 0) + (middle ? (im_fixed)(snapped(line->x) - line->x) : 0) + (right && long_one ? (im_fixed)(style.max_width - line->width - line->x) : 0);
        const im_fixed from = (im_fixed)(box.left + by + line->x);
        if (long_one) {
            im_rect in = box;
            if ((s->transform && !im_transform_rect_bounds(s->transform, in, &in)) || !im_layer_push_clip_rect(s->layers, in)) ok = false;
        }
        if (ok) {
            im_text_plate(s, (im_rect){from, (im_fixed)top, (im_fixed)(from + line->width), (im_fixed)(top + para.height)});
            ok = im_paragraph_draw(s, p->ctl->alloc, &para, box.left + by, top);
            if (long_one) im_layer_pop_clip(s->layers);
        }
    }
    im_paragraph_destroy(&para);
    return ok;
}

/* A symbol in the middle of a box of pixels. */
static bool draw_icon(const nav_paint *p, im_icon_id icon, im_rect in, im_fixed units, uint32_t ink, bool text) {
    const im_fixed size = snapped(device(units, p->s->scale)), x = snapped(in.left + (in.right - in.left - size) / 2), y = snapped(in.top + (in.bottom - in.top - size) / 2);
    const im_rect at = {x, y, x + size, y + size};
    if (!(ink >> 24) || in.right <= in.left) return true;
    if (text) im_text_plate(p->s, at);
    im_surface whole = *p->s; /* the place is in pixels already */
    whole.scale = IM_ONE;
    return im_icon_draw(&whole, p->ctl->alloc, icon, IM_ICON_REGULAR, at, ink, ink, p->ctl->flow_rtl);
}

/* A letter in place of a symbol: WinUI fits the line of a font into the 16 units of the symbol. */
static bool draw_letter(const nav_paint *p, uint32_t letter, im_rect in, uint32_t ink) {
    char text[5] = {0};
    const im_font *font = p->ctl->fonts.body;
    if (letter < 0x80) text[0] = (char)letter;
    else if (letter < 0x800) { text[0] = (char)(0xC0 | letter >> 6); text[1] = (char)(0x80 | (letter & 63)); }
    else if (letter < 0x10000) { text[0] = (char)(0xE0 | letter >> 12); text[1] = (char)(0x80 | (letter >> 6 & 63)); text[2] = (char)(0x80 | (letter & 63)); }
    else { text[0] = (char)(0xF0 | letter >> 18); text[1] = (char)(0x80 | (letter >> 12 & 63)); text[2] = (char)(0x80 | (letter >> 6 & 63)); text[3] = (char)(0x80 | (letter & 63)); }
    const im_fixed high = im_font_scale_units(font, font->metrics.ascent - font->metrics.descent, DIP(16));
    return write_line(p, in, 0, false, high > 0 ? (im_fixed)((int64_t)DIP(16) * DIP(16) / high) : DIP(12), true, text, ink);
}

/* ---- the buttons ---- */

static bool draw_button(const nav_paint *p, int i, im_rect at) {
    static const struct { im_nav_part part; const char *plate, *icon; im_icon_id glyph; bool text; } kinds[4] = {
        {IM_NAV_PART_BACK, "RootGrid", "Content", IM_ICON_BACK, false},
        {IM_NAV_PART_TOGGLE, "LayoutRoot", "Icon", IM_ICON_GLOBAL_NAV_BUTTON, false},
        {IM_NAV_PART_SEARCH_BUTTON, "ContentPresenter", "ContentPresenter", IM_ICON_SEARCH, true},
        {IM_NAV_PART_OVERFLOW, "RootGrid", "Icon", IM_ICON_MORE, true},
    };
    const im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    if (empty(at)) return true;
    const im_engine_state *sm = &ctl->buttons[i];
    const im_nav_part part = kinds[i].part;
    im_rect glyph = at;
    if (part == IM_NAV_PART_TOGGLE) {
        /* The button has a margin, and with a title it goes on under it; the symbol stands in the middle of a closed pane. */
        at = (im_rect){at.left + DIP(4), at.top + DIP(2), at.right - DIP(4), at.bottom - DIP(2)};
        glyph = at;
        glyph.right = at.left + ctl->compact_length - DIP(8);
        if (glyph.right > at.right) glyph.right = at.right;
    }
    const im_rect r = own_pixels(p, at);
    const enum im_brush_id rest = part == IM_NAV_PART_BACK ? IM_BRUSH_NavigationViewBackButtonBackground : IM_BRUSH_NavigationViewItemBackground;
    const enum im_brush_id text = part == IM_NAV_PART_OVERFLOW ? IM_BRUSH_TopNavigationViewItemForeground : IM_BRUSH_NavigationViewItemForeground;
    const bool enabled = ctl->is_enabled && im_nav_part_on(ctl, part);
    /* The template of the button for the rest has no round corners. */
    im_fill_argb(s, r, part == IM_NAV_PART_OVERFLOW ? (im_radii){0} : round_by(corner(s, IM_VALUE_ControlCornerRadius)),
                 im_engine_states_sample_color(sm, kinds[i].plate, "Background", p->now_ms, ink_of(s, rest)));
    uint32_t ink = im_engine_states_sample_color(sm, kinds[i].icon, "Foreground", p->now_ms, ink_of(s, text));
    if (kinds[i].text) ink = im_text_ink(s, ink, enabled);
    if (!draw_icon(p, kinds[i].glyph, own_pixels(p, glyph), DIP(16), ink, kinds[i].text)) return false;
    if (ctl->has_focus && ctl->focus_seen && ctl->focus == part) focus_ring(s, r, part == IM_NAV_PART_SEARCH_BUTTON ? DIP(4) : 0);
    return true;
}

/* ---- the entries ---- */

static bool draw_separator(const nav_paint *p, im_rect at, bool upright) {
    im_surface *s = p->s;
    im_engine_state *sm = &p->ctl->ruler;
    const im_fixed one = line_width(s, IM_ONE);
    (void)im_engine_states_go_to(sm, upright ? "VerticalLine" : "HorizontalLine", p->now_ms);
    im_rect r = own_pixels(p, at);
    if (upright) r.right = r.left + one;
    else r.bottom = r.top + one;
    im_fill_argb(s, r, (im_radii){0}, im_engine_states_sample_color(sm, "SeparatorLine", "Fill", p->now_ms, ink_of(s, IM_BRUSH_NavigationViewItemSeparatorForeground)));
    return true;
}

static bool draw_header(const nav_paint *p, const im_nav_item *it, const im_nav_item_parts *at, bool flyout) {
    im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    im_fixed opacity = IM_ONE;
    if (!flyout && !im_nav_top(ctl)) {
        if (im_nav_narrow(ctl) && !im_engine_states_is_animating(&ctl->heading, p->now_ms)) return true;
        opacity = shown_by(s, im_engine_states_sample_fixed(&ctl->heading, "HeaderText", "Opacity", p->now_ms, IM_ONE));
    }
    im_rect box = own_pixels(p, (im_rect){at->text.left, at->row.top, at->text.right, at->row.bottom});
    const uint32_t ink = im_text_ink(s, ink_of(s, IM_BRUSH_NavigationViewItemHeaderForeground), false); /* a header is disabled in WinUI, which a contrast theme shows */
    return write_line(p, box, 0, true, 0, false, it->text, faded(ink, opacity));
}

static bool draw_item(const nav_paint *p, int list, int32_t row) {
    static const char *const states[2][3] = {{"Normal", "PointerOver", "Pressed"}, {"Selected", "PointerOverSelected", "PressedSelected"}};
    static const char *const chevrons[3][2] = {{"NormalChevronVisibleClosed", "NormalChevronVisibleOpen"}, {"PointerOverChevronVisibleClosed", "PointerOverChevronVisibleOpen"},
                                               {"PressedChevronVisibleClosed", "PressedChevronVisibleOpen"}};
    im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    const int32_t i = ctl->lists[list].rows[row];
    const im_nav_item *it = &ctl->items[i];
    const im_nav_item_parts at = im_nav_row_parts(ctl, list, row);
    const bool top = im_nav_top(ctl), wide = top && list != IM_NAV_FLYOUT;
    if (it->kind == IM_NAV_SEPARATOR) return draw_separator(p, at.plate, wide);
    if (it->kind == IM_NAV_HEADER) return draw_header(p, it, &at, list == IM_NAV_FLYOUT);
    const bool gear = wide && it->id == IM_NAV_SETTINGS, enabled = ctl->is_enabled && !it->disabled;
    im_engine_state *sm = gear ? &ctl->gear : wide ? &ctl->top : top ? &ctl->rest : &ctl->left;
    const bool over = enabled && ctl->hot == IM_NAV_PART_ITEM && ctl->hot_item == i, down = enabled && ctl->pressed == IM_NAV_PART_ITEM && ctl->pressed_item == i;
    const int state = down ? 2 : over ? 1 : 0;
    (void)im_engine_states_go_to(sm, states[ctl->chosen == i][state], p->now_ms);
    (void)im_engine_states_go_to(sm, enabled ? "Enabled" : "Disabled", p->now_ms);
    const im_fixed opacity = shown_by(s, im_engine_states_sample_fixed(sm, "LayoutRoot", "Opacity", p->now_ms, IM_ONE)), radius = top && !wide ? 0 : corner(s, IM_VALUE_ControlCornerRadius);
    const im_rect plate = own_pixels(p, at.plate);
    im_fill_argb(s, plate, round_by(radius), faded(im_engine_states_sample_color(sm, "LayoutRoot", "Background", p->now_ms, ink_of(s, IM_BRUSH_NavigationViewItemBackground)), opacity));
    const uint32_t rest = ink_of(s, wide || top ? IM_BRUSH_TopNavigationViewItemForeground : IM_BRUSH_NavigationViewItemForeground);
    const uint32_t symbol = faded(im_text_ink(s, im_engine_states_sample_color(sm, "Icon", "Foreground", p->now_ms, rest), enabled), opacity);
    bool ok = true;
    if (!empty(at.icon)) ok = it->letter ? draw_letter(p, it->letter, own_pixels(p, at.icon), symbol) : draw_icon(p, it->icon, own_pixels(p, at.icon), DIP(16), symbol, true);
    if (ok && !empty(at.text)) {
        const im_rect box = own_pixels(p, (im_rect){at.text.left, at.plate.top, at.text.right, at.plate.bottom});
        ok = write_line(p, box, 0, false, 0, false, it->text, faded(im_text_ink(s, im_engine_states_sample_color(sm, "ContentPresenter", "Foreground", p->now_ms, rest), enabled), opacity));
    }
    if (ok && !empty(at.chevron)) {
        (void)im_engine_states_go_to(sm, chevrons[state][it->expanded], p->now_ms);
        /* WinUI's is a moving symbol and no letter: in a contrast theme it has the colour of its state and nothing behind it. */
        const uint32_t ink = im_engine_states_sample_color(sm, "ExpandCollapseChevronIcon", "Foreground", p->now_ms, ink_of(s, IM_BRUSH_NavigationViewItemForeground));
        im_rect in = at.chevron;
        if (top && !wide) in.right -= DIP(8); /* TopNavigationViewItemOnOverflowExpandChevronPadding */
        ok = draw_icon(p, it->expanded ? IM_ICON_CHEVRON_UP_SMALL : IM_ICON_CHEVRON_DOWN_SMALL, own_pixels(p, in), DIP(12), faded(ink, opacity), false);
    }
    if (ok && !empty(at.badge)) ok = im_info_badge_draw(it->badge, s);
    return ok;
}

static im_rect devices(const im_surface *s, im_rect r) { return (im_rect){device(r.left, s->scale), device(r.top, s->scale), device(r.right, s->scale), device(r.bottom, s->scale)}; }

static bool draw_mark(const nav_paint *p, int list, bool leaves) {
    im_surface *s = p->s;
    im_nav_mark mark;
    if (!im_nav_mark_at(p->ctl, list, leaves, p->now_ms, &mark)) return true;
    /* At rest it stands on whole pixels as all of the layout does. */
    const im_rect rest = pixels(s, im_nav_shown(p->ctl, mark.rest));
    const im_fixed w = rest.right - rest.left, h = rest.bottom - rest.top, least = w < h ? w : h;
    im_fixed radius = corner(s, IM_VALUE_NavigationViewSelectionIndicatorRadius);
    if (radius > least / 2) radius = least / 2;
    const uint32_t ink = faded(ink_of(s, IM_BRUSH_NavigationViewSelectionIndicatorForeground), shown_by(s, mark.opacity));
    if (least <= 0) return true;
    if (!p->ctl->marking.on) {
        im_fill_argb(s, rest, round_by(radius), ink);
        return true;
    }
    /* On its way it is that one stretched, with its round ends, and stays inside of its entry. */
    const im_rect at = devices(s, im_nav_shown(p->ctl, mark.at));
    if (empty(at)) return true;
    im_rect plate = own_pixels(p, mark.plate);
    const im_transform *outer = s->transform;
    const im_transform back = im_transform_translate(-rest.left, -rest.top), size = im_transform_scale((im_fixed)((int64_t)(at.right - at.left) * IM_ONE / w), (im_fixed)((int64_t)(at.bottom - at.top) * IM_ONE / h)), there = im_transform_translate(at.left, at.top);
    im_transform all, whole;
    if (!im_transform_multiply(&back, &size, &all) || !im_transform_multiply(&all, &there, &whole) || (outer && !im_transform_multiply(&whole, outer, &whole)) || (outer && !im_transform_rect_bounds(outer, plate, &plate))) return true;
    if (!im_layer_push_clip_rounded(s->layers, plate, round_by(im_nav_top(p->ctl) && list != IM_NAV_FLYOUT ? 0 : corner(s, IM_VALUE_ControlCornerRadius)))) return false;
    s->transform = &whole;
    im_fill_argb(s, rest, round_by(radius), ink);
    s->transform = outer;
    im_layer_pop_clip(s->layers);
    return true;
}

static bool draw_list(const nav_paint *p, int list) {
    im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    int32_t first, last;
    if (!im_nav_rows_drawn(ctl, list, &first, &last)) return true;
    const bool scrolls = !im_nav_top(ctl) || list == IM_NAV_FLYOUT;
    if (scrolls) {
        im_rect clip = own_pixels(p, ctl->lists[list].place);
        if (s->transform && !im_transform_rect_bounds(s->transform, clip, &clip)) return false;
        if (!im_layer_push_clip_rect(s->layers, clip)) return false;
    }
    bool ok = true;
    for (int32_t r = first; r <= last && ok; r++) ok = draw_item(p, list, r);
    ok = draw_mark(p, list, true) && ok;
    ok = draw_mark(p, list, false) && ok;
    for (int32_t r = first; r <= last && ctl->has_focus && ctl->focus_seen && ctl->focus == IM_NAV_PART_ITEM; r++)
        if (ctl->lists[list].rows[r] == ctl->focus_item) focus_ring(s, own_pixels(p, im_nav_row_parts(ctl, list, r).plate), 0);
    if (scrolls) {
        im_layer_pop_clip(s->layers);
        ok = im_scroll_pane_end(&ctl->lists[list].scroll, s, ctl->alloc, false, p->now_ms) && ok;
    }
    return ok;
}

/* ---- the pane and the page ---- */

/* Whether the pane lies over the page, also while it closes. */
static bool pane_over(const im_navigation_view *ctl, uint32_t now_ms) {
    return !im_nav_top(ctl) && ctl->pane_shown && ctl->display != IM_NAV_EXPANDED && (ctl->open || (ctl->moving.on && now_ms - ctl->moving.start_ms < ctl->moving.ms));
}

/* The back button and the button for the pane lie over everything of a pane at the left. */
static bool draw_buttons(const nav_paint *p) { return draw_button(p, 0, p->ctl->parts.back) && draw_button(p, 1, p->ctl->parts.toggle); }

static bool draw_pane(const nav_paint *p) {
    im_navigation_view *ctl = p->ctl;
    const im_nav_parts *at = &ctl->parts;
    bool ok = draw_button(p, 2, at->search_button) && draw_button(p, 3, at->overflow);
    if (ok && !empty(at->line)) ok = draw_separator(p, (im_rect){at->line.left, at->line.top + DIP(3), at->line.right, at->line.top + DIP(4)}, false);
    ok = ok && draw_list(p, IM_NAV_MENU) && draw_list(p, IM_NAV_FOOTER);
    if (ok && !im_nav_top(ctl) && (ctl->open || pane_over(ctl, p->now_ms))) {
        /* The edge of an open SplitView (HCPaneBorder), which only a contrast theme has. The round corners of the pane cut off its ends. */
        const im_fixed end = ctl->open_length - IM_ONE, high = ctl->bounds.bottom - ctl->bounds.top;
        im_fill_argb(p->s, own_pixels(p, (im_rect){end - IM_ONE, DIP(4), end, high - DIP(4)}), (im_radii){0}, ink_of(p->s, IM_BRUSH_SystemControlForegroundTransparentBrush));
    }
    return ok;
}

static bool draw_title(const nav_paint *p) {
    const im_rect at = p->ctl->parts.title;
    if (empty(at)) return true;
    const uint32_t ink = im_engine_states_sample_color(&p->ctl->buttons[1], "ContentPresenter", "Foreground", p->now_ms, ink_of(p->s, IM_BRUSH_NavigationViewItemForeground));
    return write_line(p, own_pixels(p, at), -(im_fixed)snapped(device(IM_ONE, p->s->scale)), true, 0, false, p->ctl->title, im_text_ink(p->s, ink, p->ctl->is_enabled));
}

static void draw_page(const nav_paint *p) {
    im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    const bool top = im_nav_top(ctl), beside = !top && ctl->display != IM_NAV_MINIMAL, rtl = ctl->flow_rtl;
    im_rect at = ctl->parts.content;
    const im_fixed by = im_nav_page_shift(ctl, p->now_ms), radius = beside ? corner(s, IM_VALUE_OverlayCornerRadius) : 0;
    if (empty(at)) return;
    at.left += by;
    at.right += by;
    const im_rect r = own_pixels(p, at);
    const im_fixed *edge = im_value(&s->palette, beside ? IM_VALUE_NavigationViewContentGridBorderThickness : IM_VALUE_NavigationViewMinimalContentGridBorderThickness);
    const im_fixed left = line_width(s, edge[rtl ? 2 : 0]), above = line_width(s, edge[1]), right = line_width(s, edge[rtl ? 0 : 2]);
    const im_radii round = {rtl ? 0 : radius, rtl ? radius : 0, 0, 0};
    const im_fixed less = radius > above / 2 ? radius - above / 2 : 0;
    im_fill_argb(s, (im_rect){r.left + left, r.top + above, r.right - right, r.bottom}, (im_radii){rtl ? 0 : less, rtl ? less : 0, 0, 0}, ink_of(s, IM_BRUSH_NavigationViewContentBackground));
    im_stroke_edges_argb(s, r, round, left, above, right, 0, ink_of(s, IM_BRUSH_NavigationViewContentGridBorderBrush));
}

/* Begin to draw, for a view that is there. */
static bool ready(im_navigation_view *ctl, im_surface *surface, uint32_t now_ms, nav_paint *p) {
    *p = (nav_paint){ctl, surface, now_ms};
    return ctl && surface && surface->pixels && surface->layers && surface->scale > 0 && ctl->laid_out;
}

/* Draw what `part` draws so much further along, and only where the pane is. */
static bool moved(const nav_paint *p, im_fixed by, im_rect clip, bool (*part)(const nav_paint *p)) {
    im_surface *s = p->s;
    const im_transform *saved = s->transform;
    if (saved && !im_transform_rect_bounds(saved, clip, &clip)) return false;
    if (!im_layer_push_clip_rect(s->layers, clip)) return false;
    bool ok = true;
    im_transform both = im_transform_translate(by, 0);
    if (by) {
        const im_transform local = both;
        if (saved) ok = im_transform_multiply(&local, saved, &both);
        s->transform = &both;
    }
    if (ok) ok = part(p);
    s->transform = saved;
    im_layer_pop_clip(s->layers);
    return ok;
}

bool im_navigation_view_draw(im_navigation_view *ctl, im_surface *surface, uint32_t now_ms) {
    nav_paint p;
    if (!ready(ctl, surface, now_ms, &p)) return false;
    im_surface *s = surface;
    const im_rect all = pixels(s, ctl->bounds);
    if (empty(all)) return true;
    if (!im_layer_push_clip_rect(s->layers, all)) return false;
    const bool over = pane_over(ctl, now_ms), left = !im_nav_top(ctl) && ctl->pane_shown;
    bool ok = true;
    const im_fixed high = ctl->bounds.bottom - ctl->bounds.top;
    if (im_nav_top(ctl)) {
        im_fill_argb(s, own_pixels(&p, ctl->parts.pane), (im_radii){0}, ink_of(s, IM_BRUSH_NavigationViewTopPaneBackground));
        draw_page(&p);
        ok = draw_pane(&p) && draw_button(&p, 0, ctl->parts.back);
    } else {
        const im_rect pane = own_pixels(&p, (im_rect){0, 0, im_nav_pane_width(ctl, now_ms), high});
        if (left && !over && !empty(pane)) im_fill_argb(s, pane, (im_radii){0}, ink_of(s, IM_BRUSH_NavigationViewExpandedPaneBackground));
        draw_page(&p);
        if (left && !over && !empty(pane)) ok = moved(&p, 0, pane, draw_pane);
        if (ok && !over) ok = draw_buttons(&p) && draw_title(&p);
    }
    im_layer_pop_clip(s->layers);
    return ok;
}

/* An open pane over the page with its shadow, or as much as there is of it. */
static bool draw_over_page(const nav_paint *p) {
    im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    const im_fixed width = im_nav_open_width(ctl), seen = im_nav_pane_width(ctl, p->now_ms), high = ctl->bounds.bottom - ctl->bounds.top, one = line_width(s, IM_ONE);
    const im_rect place = own_pixels(p, (im_rect){0, 0, width, high}), clip = own_pixels(p, (im_rect){0, 0, seen, high});
    const im_fixed by = ctl->flow_rtl ? clip.left - place.left : clip.right - place.right, round = corner(s, IM_VALUE_OverlayCornerRadius);
    const im_radii corners = ctl->flow_rtl ? (im_radii){round, 0, 0, round} : (im_radii){0, round, round, 0};
    const im_fixed depth = im_value(&s->palette, IM_VALUE_PaneOverlayShadowDepth)[0];
    if (clip.right <= clip.left) return true;
    /* The shadow comes and goes evenly, and as far along as the edge of the pane. */
    const uint32_t gone = p->now_ms - ctl->moving.start_ms;
    const uint32_t part = !ctl->moving.on || gone >= ctl->moving.ms ? 255u : gone * 255u / ctl->moving.ms, alpha = ctl->open ? part : 255u - part;
    const im_rect caster = {place.left + by, place.top, place.right + by, place.bottom};
    bool ok = true;
    if (alpha == 255u) ok = im_shadow_draw(s, &ctl->shadow, caster, corners, depth);
    else if (alpha) {
        const im_thickness out = im_shadow_outset(depth, s->palette.theme);
        im_rect room = {caster.left - device(out.left, s->scale), caster.top - device(out.top, s->scale), caster.right + device(out.right, s->scale), caster.bottom + device(out.bottom, s->scale)};
        if (s->transform && !im_transform_rect_bounds(s->transform, room, &room)) return false;
        if (im_layer_push(s->layers, room, (uint8_t)alpha, false, (im_radii){0}) == IM_LAYER_ERR) return false;
        ok = im_shadow_draw(s, &ctl->shadow, caster, corners, depth);
        im_layer_pop(s->layers);
    }
    /* A compact pane is uncovered where it stands; one that was not there comes in from the side. */
    const im_fixed slide = ctl->display == IM_NAV_MINIMAL ? by : 0;
    const im_rect body = {place.left + slide, place.top, place.right + slide, place.bottom};
    im_rect window = clip;
    if (s->transform && !im_transform_rect_bounds(s->transform, window, &window)) return false;
    if (!im_layer_push_clip_rect(s->layers, window)) return false;
    im_fill_argb(s, (im_rect){body.left + one, body.top + one, body.right - one, body.bottom - one}, corners, ink_of(s, IM_BRUSH_NavigationViewDefaultPaneBackground));
    im_stroke_argb(s, body, corners, one, ink_of(s, IM_BRUSH_NavigationViewItemSeparatorForeground));
    im_layer_pop_clip(s->layers);
    /* The title stands in the button of the pane, whose ground a contrast theme fills. */
    return moved(p, slide, clip, draw_pane) && draw_buttons(p) && moved(p, slide, clip, draw_title) && ok;
}

static bool draw_flyout(const nav_paint *p) {
    im_navigation_view *ctl = p->ctl;
    im_surface *s = p->s;
    if (empty(ctl->parts.popup)) return true;
    const im_rect r = own_pixels(p, ctl->parts.popup);
    const im_fixed round = corner(s, IM_VALUE_OverlayCornerRadius), one = line_width(s, ctl->flyout_edge);
    bool ok = im_shadow_draw(s, &ctl->shadow, r, round_by(round), FLYOUT_DEPTH);
    im_fill_argb(s, grown(r, -one), round_by(round > one / 2 ? round - one / 2 : 0), ink_of(s, IM_BRUSH_FlyoutPresenterBackground));
    im_stroke_argb(s, r, round_by(round), one, ink_of(s, IM_BRUSH_FlyoutBorderThemeBrush));
    /* The ground of an entry goes from side to side, but not over the round corners. */
    im_rect in = grown(r, -one);
    if ((s->transform && !im_transform_rect_bounds(s->transform, in, &in)) || !im_layer_push_clip_rounded(s->layers, in, round_by(round > one ? round - one : 0))) return false;
    ok = draw_list(p, IM_NAV_FLYOUT) && ok;
    im_layer_pop_clip(s->layers);
    return ok;
}

bool im_navigation_view_draw_over(im_navigation_view *ctl, im_surface *surface, uint32_t now_ms) {
    nav_paint p;
    if (!ready(ctl, surface, now_ms, &p)) return false;
    const im_rect all = pixels(surface, ctl->bounds);
    bool ok = true;
    if (pane_over(ctl, now_ms) && !empty(all)) {
        if (!im_layer_push_clip_rect(surface->layers, all)) return false;
        ok = draw_over_page(&p);
        im_layer_pop_clip(surface->layers);
    }
    ok = draw_flyout(&p) && ok;
    if (ctl->tip) im_tooltip_paint(ctl->tip, surface, now_ms);
    return ok;
}
