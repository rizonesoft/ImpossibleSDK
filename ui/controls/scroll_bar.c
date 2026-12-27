/* Impossible UI: compiled WinUI ScrollBar control. Portable.
   Ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/CommonStyles/ScrollBar_themeresources.xaml
   - dxaml/xcp/dxaml/lib/ScrollBar_Partial.cpp, RepeatButton_Partial.cpp, ScrollBarAutomationPeer_Partial.cpp */
#include "controls/scroll_bar.h"
#include "path.h"

/* The names that the two halves of the template give the same parts. */
typedef struct part_names {
    const char *track, *thumb, *across, *shift, *shift_axis, *line, *small_decrease, *small_increase;
} part_names;

static const part_names names[2] = {
    {"VerticalTrackRect", "VerticalThumb", "Width", "VerticalThumbTransform", "X", "VerticalPanningRoot",
     "VerticalSmallDecrease", "VerticalSmallIncrease"},
    {"HorizontalTrackRect", "HorizontalThumb", "Height", "HorizontalThumbTransform", "Y", "HorizontalPanningRoot",
     "HorizontalSmallDecrease", "HorizontalSmallIncrease"},
};

const char *im_template_scroll_bar(void) {
    return IM_SCROLL_BAR_TEMPLATE_KEY;
}

static im_fixed pixels(im_fixed dip, im_fixed scale) {
    return (im_fixed)(((int64_t)dip * scale + IM_ONE / 2) >> 16);
}

/* WinUI's layout rounding: the nearest whole pixel, given back in DIPs. */
static im_fixed rounded(im_fixed dip, im_fixed scale) {
    int64_t whole = ((int64_t)pixels(dip, scale) + IM_ONE / 2) >> 16;
    return (im_fixed)((whole << 32) / scale);
}

static im_fixed clamped(im_fixed v, im_fixed low, im_fixed high) {
    return v < low ? low : v > high ? high : v;
}

static int64_t range_of(const im_scroll_bar *c) {
    return (int64_t)c->maximum - c->minimum;
}

/* A user who always sees scroll bars has the grown one, whatever the pointer does. */
static im_scroll_bar_mode shown(const im_scroll_bar *c) {
    return c->always_show ? IM_SCROLL_BAR_MOUSE_INDICATOR : c->mode;
}

/* ScrollBar::ChangeVisualState. */
static const char *im_state_scroll_bar(const im_scroll_bar *c) {
    if (c->always_show) return c->is_enabled ? "Expanded" : "Collapsed";
    bool grow = c->is_enabled && c->over;
    if (c->reduced_motion) return grow ? "ExpandedWithoutAnimation" : "CollapsedWithoutAnimation";
    return grow ? "Expanded" : "Collapsed";
}

static void sync(im_scroll_bar *c, uint32_t now_ms) {
    static const char *const modes[] = {"NoIndicator", "TouchIndicator", "MouseIndicator"};
    (void)im_engine_states_go_to(&c->sm, c->is_enabled ? "Normal" : "Disabled", now_ms);
    (void)im_engine_states_go_to(&c->sm, modes[shown(c)], now_ms);
    (void)im_engine_states_go_to(&c->sm, im_state_scroll_bar(c), now_ms);
}

static im_fixed value_of(const im_scroll_bar *c, enum im_value_id id) {
    im_fixed out[4] = {0};
    im_palette p;
    if (im_engine_states_palette(&c->sm, &p)) im_engine_resources_resolve_value(NULL, &p, id, out);
    return out[0];
}

void im_scroll_bar_init(im_scroll_bar *ctl, const im_palette *palette, bool horizontal) {
    if (!ctl) return;
    *ctl = (im_scroll_bar){.scale = IM_ONE, .maximum = IM_ONE, .small_change = IM_ONE / 10, .large_change = IM_ONE,
                           .horizontal = horizontal, .is_enabled = true};
    im_engine_states_init(&ctl->sm, IM_ENGINE_TEMPLATE_SCROLL_BAR, palette);
    sync(ctl, 0u);
}

/* A listener may destroy the bar, and free it: nothing of it is touched after one, unless survived() says that it is still there. */
typedef struct telling {
    bool ended, *outer;
} telling;

static void tell(im_scroll_bar *c, telling *t) {
    *t = (telling){.outer = c->ended};
    c->ended = &t->ended;
}

static bool survived(im_scroll_bar *c, telling *t) {
    if (!t->ended) c->ended = t->outer;
    else if (t->outer) *t->outer = true;
    return !t->ended;
}

static void let_go(im_scroll_bar *c) {
    c->pressed = IM_SCROLL_BAR_NOTHING;
    c->hot = IM_SCROLL_BAR_NOTHING;
    c->pressed_touch = false;
}

void im_scroll_bar_destroy(im_scroll_bar *ctl) {
    if (!ctl) return;
    im_peer_tree *tree = ctl->peer_tree;
    im_peer_id id = ctl->peer_id;
    if (ctl->ended) *ctl->ended = true;
    ctl->ended = NULL;
    let_go(ctl);
    ctl->over = false;
    ctl->scrolled = NULL;
    ctl->ctx = NULL;
    ctl->peer_tree = NULL;
    ctl->peer_id = IM_PEER_NONE;
    if (tree) (void)im_peer_remove(tree, id);
}

bool im_scroll_bar_set_palette(im_scroll_bar *ctl, const im_palette *palette, uint32_t now_ms) {
    return ctl && palette && im_engine_states_refresh_theme(&ctl->sm, palette, now_ms);
}

static uint32_t peer_flags(const im_scroll_bar *c) {
    return IM_PEER_STATE_CONTROL_ELEMENT | (c->is_enabled ? IM_PEER_STATE_ENABLED : 0u);
}

/* What the bar and its parts are to a screen reader. The parts are there for the mouse only, and the thumb where there is something
   to scroll. False when a listener destroyed the bar. */
static bool tell_parts(im_scroll_bar *c) {
    if (!c->peer_tree) return true;
    telling t;
    tell(c, &t);
    (void)im_peer_set_state_flags(c->peer_tree, c->peer_id, peer_flags(c));
    if (!t.ended) (void)im_peer_set_bounds(c->peer_tree, c->peer_id, c->bounds);
    for (int part = IM_SCROLL_BAR_SMALL_DECREASE; !t.ended && part < IM_SCROLL_BAR_PART_COUNT; ++part) {
        im_rect r = {0};
        bool there = im_scroll_bar_part_rect(c, (im_scroll_bar_part)part, &r), thumb = part == IM_SCROLL_BAR_THUMB;
        /* VerticalThumb stays enabled in WinUI: its states follow the bar, and its own flag does not. */
        uint32_t flags = c->is_enabled || thumb ? IM_PEER_STATE_ENABLED : 0u;
        if (shown(c) == IM_SCROLL_BAR_MOUSE_INDICATOR && (there || !thumb)) flags |= IM_PEER_STATE_CONTROL_ELEMENT;
        (void)im_peer_set_bounds(c->peer_tree, c->children[part].id, r);
        if (!t.ended) (void)im_peer_set_state_flags(c->peer_tree, c->children[part].id, flags);
    }
    return survived(c, &t);
}

void im_scroll_bar_set_enabled(im_scroll_bar *ctl, bool enabled, uint32_t now_ms) {
    if (!ctl || ctl->is_enabled == enabled) return;
    ctl->is_enabled = enabled;
    if (!enabled) {
        let_go(ctl);
        ctl->over = false;
    }
    sync(ctl, now_ms);
    (void)tell_parts(ctl);
}

/* After what is shown may have changed. */
static void show(im_scroll_bar *ctl, uint32_t now_ms) {
    if (shown(ctl) != IM_SCROLL_BAR_MOUSE_INDICATOR) {
        let_go(ctl);
        ctl->over = false;
    }
    sync(ctl, now_ms);
    (void)tell_parts(ctl);
}

void im_scroll_bar_set_mode(im_scroll_bar *ctl, im_scroll_bar_mode mode, uint32_t now_ms) {
    if (!ctl || (unsigned)mode > IM_SCROLL_BAR_MOUSE_INDICATOR || ctl->mode == mode) return;
    ctl->mode = mode;
    show(ctl, now_ms);
}

void im_scroll_bar_set_always_show(im_scroll_bar *ctl, bool always_show, uint32_t now_ms) {
    if (!ctl || ctl->always_show == always_show) return;
    ctl->always_show = always_show;
    show(ctl, now_ms);
}

void im_scroll_bar_set_reduced_motion(im_scroll_bar *ctl, bool reduced, uint32_t now_ms) {
    if (!ctl) return;
    ctl->reduced_motion = reduced;
    im_engine_states_set_reduced_motion(&ctl->sm, reduced, now_ms);
    sync(ctl, now_ms);
}

void im_scroll_bar_set_clear_track(im_scroll_bar *ctl, bool clear) {
    if (ctl) ctl->clear_track = clear;
}

bool im_scroll_bar_set_density(im_scroll_bar *ctl, int density) {
    if (!ctl || density < 0 || density > 1) return false;
    ctl->density = density;
    return true;
}

static void rebase_drag(im_scroll_bar *c);

void im_scroll_bar_set_rtl(im_scroll_bar *ctl, bool rtl) {
    if (!ctl || ctl->flow_rtl == rtl) return;
    ctl->flow_rtl = rtl;
    rebase_drag(ctl);
    (void)tell_parts(ctl);
}

/* False when a listener destroyed the bar. */
static bool move_to(im_scroll_bar *c, im_fixed value, bool tell_app, bool *out_changed) {
    value = clamped(value, c->minimum, c->maximum);
    const bool changed = value != c->value;
    if (out_changed) *out_changed = changed;
    if (!changed) return true;
    im_fixed old = c->value;
    c->value = value;
    telling t;
    tell(c, &t);
    if (c->peer_tree) {
        im_peer_event e = {.kind = IM_PEER_EVENT_PROPERTY_CHANGED, .peer = c->peer_id,
                           .property = IM_PEER_PROP_RANGE_VALUE, .old_number = im_number_of_fixed(old),
                           .new_number = im_number_of_fixed(value)};
        (void)im_peer_raise_event(c->peer_tree, &e);
        if (!t.ended) (void)tell_parts(c);
    }
    if (!t.ended && tell_app && c->scrolled) c->scrolled(c, c->value, c->ctx);
    return survived(c, &t);
}

bool im_scroll_bar_set_range(im_scroll_bar *ctl, im_fixed minimum, im_fixed maximum, im_fixed viewport) {
    if (!ctl || maximum < minimum || viewport < 0) return false;
    bool changed = ctl->minimum != minimum || ctl->maximum != maximum || ctl->viewport != viewport;
    ctl->minimum = minimum;
    ctl->maximum = maximum;
    ctl->viewport = viewport;
    bool moved = false;
    if (!move_to(ctl, ctl->value, false, &moved)) return true;
    if (changed) rebase_drag(ctl);
    if (changed && !moved) (void)tell_parts(ctl);
    return true;
}

bool im_scroll_bar_set_changes(im_scroll_bar *ctl, im_fixed small_change, im_fixed large_change) {
    if (!ctl || small_change < 0 || large_change < 0) return false;
    ctl->small_change = small_change;
    ctl->large_change = large_change;
    return true;
}

bool im_scroll_bar_set_value(im_scroll_bar *ctl, im_fixed value) {
    bool changed = false;
    if (ctl) (void)move_to(ctl, value, false, &changed);
    return changed;
}

/* An edge no further out than 16,000 units, as in a scroll view, so that no length of the bar leaves its type. */
static im_fixed within(im_fixed edge) {
    const im_fixed most = 16000 * IM_ONE;
    return edge > most ? most : edge < -most ? -most : edge;
}

void im_scroll_bar_layout(im_scroll_bar *ctl, im_rect bounds, im_fixed scale) {
    if (!ctl || scale <= 0 || bounds.right < bounds.left || bounds.bottom < bounds.top) return;
    bounds = (im_rect){within(bounds.left), within(bounds.top), within(bounds.right), within(bounds.bottom)};
    bool changed = ctl->scale != scale || ctl->bounds.left != bounds.left || ctl->bounds.top != bounds.top ||
                   ctl->bounds.right != bounds.right || ctl->bounds.bottom != bounds.bottom;
    if (!changed) return;
    ctl->bounds = bounds;
    ctl->scale = scale;
    rebase_drag(ctl);
    (void)tell_parts(ctl);
}

void im_scroll_bar_split(im_rect place, bool horizontal, bool beside, bool rtl, const im_palette *palette,
                         im_rect *out_content, im_rect *out_bar) {
    im_fixed size[4] = {0};
    if (palette) im_engine_resources_resolve_value(NULL, palette, IM_VALUE_ScrollBarSize, size);
    im_fixed room = horizontal ? place.bottom - place.top : place.right - place.left;
    im_fixed wide = size[0] < room ? size[0] : room;
    im_rect content = place, bar = place;
    if (horizontal) {
        bar.top = place.bottom - wide;
        if (beside) content.bottom = bar.top;
    } else if (rtl) {
        bar.right = place.left + wide;
        if (beside) content.left = bar.right;
    } else {
        bar.left = place.right - wide;
        if (beside) content.right = bar.left;
    }
    if (out_content) *out_content = content;
    if (out_bar) *out_bar = bar;
}

static im_fixed length_of(const im_scroll_bar *c) {
    return c->horizontal ? c->bounds.right - c->bounds.left : c->bounds.bottom - c->bounds.top;
}

static im_fixed across_of(const im_scroll_bar *c) {
    return c->horizontal ? c->bounds.bottom - c->bounds.top : c->bounds.right - c->bounds.left;
}

/* A rectangle from along and across the bar, both from its own beginning, mirrored where the flow is. */
static im_rect placed(const im_scroll_bar *c, im_fixed from, im_fixed to, im_fixed near, im_fixed far) {
    im_rect b = c->bounds;
    if (c->horizontal) {
        if (c->flow_rtl) return (im_rect){b.right - to, b.top + near, b.right - from, b.top + far};
        return (im_rect){b.left + from, b.top + near, b.left + to, b.top + far};
    }
    if (c->flow_rtl) return (im_rect){b.right - far, b.top + from, b.right - near, b.top + to};
    return (im_rect){b.left + near, b.top + from, b.left + far, b.top + to};
}

/* ScrollBar::UpdateIndicatorLengths and UpdateTrackLayout: how long an indicator is and where it begins on its track. */
static bool indicator(const im_scroll_bar *c, im_fixed track, im_fixed least, im_fixed *out_at, im_fixed *out_length) {
    int64_t range = range_of(c);
    least = rounded(least, c->scale);
    if (range <= 0 || track <= least) return false;
    int64_t whole = c->viewport + range;
    im_fixed length = rounded((im_fixed)((int64_t)track * c->viewport / (whole > IM_ONE ? whole : IM_ONE)), c->scale);
    if (length < least) length = least;
    if (length > track) return false;
    *out_length = length;
    *out_at = rounded((im_fixed)(((int64_t)c->value - c->minimum) * (track - length) / range), c->scale);
    return true;
}

static bool thumb_place(const im_scroll_bar *c, im_fixed *out_at, im_fixed *out_length) {
    im_fixed end = value_of(c, IM_VALUE_ScrollBarSize);
    enum im_value_id least = c->horizontal ? IM_VALUE_ScrollBarHorizontalThumbMinWidth : IM_VALUE_ScrollBarVerticalThumbMinHeight;
    if (!indicator(c, length_of(c) - 2 * end, value_of(c, least), out_at, out_length)) return false;
    *out_at += end;
    return true;
}

bool im_scroll_bar_part_rect(const im_scroll_bar *ctl, im_scroll_bar_part part, im_rect *out) {
    if (!ctl || !out) return false;
    im_fixed end = value_of(ctl, IM_VALUE_ScrollBarSize), length = length_of(ctl), at = 0, thumb = 0;
    if (length < 2 * end) return false;
    bool has = thumb_place(ctl, &at, &thumb);
    im_fixed track = length - 2 * end;
    int64_t range = range_of(ctl);
    im_fixed split = end;
    if (!has && range > 0 && track > 0) {
        split = end + rounded((im_fixed)(((int64_t)ctl->value - ctl->minimum) * track / range), ctl->scale);
    }
    im_fixed from, to;
    switch (part) {
    case IM_SCROLL_BAR_SMALL_DECREASE: from = 0; to = end; break;
    case IM_SCROLL_BAR_SMALL_INCREASE: from = length - end; to = length; break;
    case IM_SCROLL_BAR_LARGE_DECREASE: from = end; to = has ? at : split; break;
    case IM_SCROLL_BAR_THUMB: from = at; to = at + thumb; break;
    case IM_SCROLL_BAR_LARGE_INCREASE: from = has ? at + thumb : split; to = length - end; break;
    default: return false;
    }
    if (to <= from) return false;
    *out = placed(ctl, from, to, 0, across_of(ctl));
    return true;
}

bool im_scroll_bar_line_rect(const im_scroll_bar *ctl, im_rect *out) {
    im_fixed at, length, dummy_at, dummy_len;
    /* VerticalPanningThumb and HorizontalPanningThumb: 32 long at least, 2 wide and 2 from the edge of the window.
       Collapse alongside the mouse thumb when the bar is too short to fit it. */
    if (!ctl || !out || !thumb_place(ctl, &dummy_at, &dummy_len) ||
        !indicator(ctl, length_of(ctl), 32 * IM_ONE, &at, &length)) return false;
    im_fixed far = across_of(ctl) - 2 * IM_ONE;
    *out = placed(ctl, at, at + length, far - 2 * IM_ONE, far);
    return true;
}

bool im_scroll_bar_thumb_ink(const im_scroll_bar *ctl, uint32_t now_ms, im_rect *out) {
    im_fixed at, length;
    if (!ctl || !out || !thumb_place(ctl, &at, &length)) return false;
    const part_names *n = &names[ctl->horizontal];
    im_fixed wide = im_engine_states_sample_fixed(&ctl->sm, n->thumb, n->across, now_ms,
        value_of(ctl, ctl->horizontal ? IM_VALUE_ScrollBarHorizontalThumbMinHeight : IM_VALUE_ScrollBarVerticalThumbMinWidth));
    im_fixed shift = im_engine_states_sample_fixed(&ctl->sm, n->shift, n->shift_axis, now_ms,
                                                   value_of(ctl, IM_VALUE_ScrollBarThumbOffset));
    /* The stroke lies half inside the shape, and what is left between is filled. */
    im_fixed inset = value_of(ctl, IM_VALUE_ScrollBarThumbStrokeThickness) / 2;
    im_fixed near = (across_of(ctl) - wide) / 2 + shift;
    if (wide <= 2 * inset || length <= 2 * inset) return false;
    *out = placed(ctl, at + inset, at + length - inset, near + inset, near + wide - inset);
    return true;
}

static uint32_t faded(uint32_t argb, im_fixed opacity) {
    opacity = clamped(opacity, 0, IM_ONE);
    uint32_t alpha = (uint32_t)(((int64_t)(argb >> 24) * opacity + IM_ONE / 2) >> 16);
    return argb - ((argb >> 24) << 24) + (alpha << 24);
}

static im_rect in_pixels(im_rect r, im_fixed scale) {
    return (im_rect){pixels(r.left, scale), pixels(r.top, scale), pixels(r.right, scale), pixels(r.bottom, scale)};
}

static void fill_round(im_surface *s, im_rect dips, uint32_t argb) {
    if (!(argb >> 24)) return;
    im_rect r = in_pixels(dips, s->scale);
    im_fixed w = r.right - r.left, h = r.bottom - r.top, radius = (w < h ? w : h) / 2;
    im_fill_argb(s, r, (im_radii){radius, radius, radius, radius}, argb);
}

/* WinUI CreateRoundedRect clamps rx and ry independently against half width and half height,
   so a narrow collapsed thumb (e.g. 2x28 with CornerRadius=3) gets elliptical (1,3) corners. */
static bool fill_thumb(im_surface *s, im_allocator alloc, im_rect dips, im_fixed corner_dip, uint32_t argb) {
    if (!(argb >> 24)) return true;
    im_rect r = in_pixels(dips, s->scale);
    im_fixed w = r.right - r.left, h = r.bottom - r.top;
    im_fixed rad = pixels(corner_dip, s->scale);
    im_fixed rx = rad < w / 2 ? rad : w / 2;
    im_fixed ry = rad < h / 2 ? rad : h / 2;
    if (rx == ry) {
        im_fill_argb(s, r, (im_radii){rx, rx, rx, rx}, argb);
        return true;
    }
    /* (1 - ARC_AS_BEZIER) = 0.4477152502 -> 29341 in Q16.16. */
    im_fixed bx = (im_fixed)(((int64_t)rx * 29341 + 32768) >> 16);
    im_fixed by = (im_fixed)(((int64_t)ry * 29341 + 32768) >> 16);
    im_path_seg segs[10] = {
        {.cmd = IM_PATH_MOVE, .x1 = r.left, .y1 = r.top + ry},
        {.cmd = IM_PATH_CUBIC, .x1 = r.left, .y1 = r.top + by, .x2 = r.left + bx, .y2 = r.top, .x3 = r.left + rx, .y3 = r.top},
        {.cmd = IM_PATH_LINE, .x1 = r.right - rx, .y1 = r.top},
        {.cmd = IM_PATH_CUBIC, .x1 = r.right - bx, .y1 = r.top, .x2 = r.right, .y2 = r.top + by, .x3 = r.right, .y3 = r.top + ry},
        {.cmd = IM_PATH_LINE, .x1 = r.right, .y1 = r.bottom - ry},
        {.cmd = IM_PATH_CUBIC, .x1 = r.right, .y1 = r.bottom - by, .x2 = r.right - bx, .y2 = r.bottom, .x3 = r.right - rx, .y3 = r.bottom},
        {.cmd = IM_PATH_LINE, .x1 = r.left + rx, .y1 = r.bottom},
        {.cmd = IM_PATH_CUBIC, .x1 = r.left + bx, .y1 = r.bottom, .x2 = r.left, .y2 = r.bottom - by, .x3 = r.left, .y3 = r.bottom - ry},
        {.cmd = IM_PATH_LINE, .x1 = r.left, .y1 = r.top + ry},
        {.cmd = IM_PATH_CLOSE},
    };
    return im_path_fill_argb(s, alloc, &(im_path_data){segs, 10, IM_FILL_NON_ZERO}, argb);
}

/* Each brush has its own colour in the contrast theme, so no part needs a rule of its own there. */
_Static_assert(IM_THEME_HIGH_CONTRAST == IM_CONTRAST, "the contrast theme moved");

static uint32_t ink_of(const im_palette *p, enum im_brush_id id) {
    return im_brush_over(p, id, 0, IM_ONE, IM_ONE);
}

/* The arrow of WinUI, measured: a triangle 8 wide and 6 high with round corners, of radius 1.44 at its tip and 1 at its base.
   In thousandths, across from its middle and along from its tip: a tip, two sides and a base. */
static const struct { im_path_cmd cmd; short at[3][2]; } arrow[] = {
    {IM_PATH_MOVE, {{-1184, 620}}},
    {IM_PATH_CUBIC, {{-612, -207}, {612, -207}, {1184, 620}}},
    {IM_PATH_LINE, {{3822, 4431}}},
    {IM_PATH_CUBIC, {{4281, 5095}, {3807, 6000}, {3000, 6000}}},
    {IM_PATH_LINE, {{-3000, 6000}}},
    {IM_PATH_CUBIC, {{-3807, 6000}, {-4281, 5095}, {-3822, 4431}}},
    {IM_PATH_CLOSE, {{0}}},
};
enum { ARROW_SEGS = sizeof(arrow) / sizeof(arrow[0]), ARROW_FONT = 8000 };

/* The arrow in a box of size by size, its tip towards the start of the bar or the end. */
static bool fill_arrow(const im_scroll_bar *c, im_surface *s, im_allocator alloc, im_fixed from, im_fixed near, im_fixed size,
                       bool increase, uint32_t ink) {
    im_path_seg segs[ARROW_SEGS] = {0};
    for (int i = 0; i < ARROW_SEGS; ++i) {
        im_fixed at[3][2];
        for (int k = 0; k < 3; ++k) {
            int along = 1000 + arrow[i].at[k][1];
            im_fixed a = from + (im_fixed)((int64_t)size * (increase ? ARROW_FONT - along : along) / ARROW_FONT);
            im_fixed n = near + (im_fixed)((int64_t)size * (ARROW_FONT / 2 + arrow[i].at[k][0]) / ARROW_FONT);
            im_rect dot = in_pixels(placed(c, a, a, n, n), s->scale);
            at[k][0] = dot.left;
            at[k][1] = dot.top;
        }
        segs[i] = (im_path_seg){.cmd = arrow[i].cmd, .x1 = at[0][0], .y1 = at[0][1], .x2 = at[1][0], .y2 = at[1][1],
                                .x3 = at[2][0], .y3 = at[2][1]};
    }
    return im_path_fill_argb(s, alloc, &(im_path_data){segs, ARROW_SEGS, IM_FILL_NON_ZERO}, ink);
}

static bool draw_arrow(const im_scroll_bar *c, im_surface *s, im_allocator alloc, const im_palette *p, bool increase,
                       im_fixed opacity, uint32_t now_ms) {
    im_scroll_bar_part part = increase ? IM_SCROLL_BAR_SMALL_INCREASE : IM_SCROLL_BAR_SMALL_DECREASE;
    im_rect r;
    if (opacity <= 0 || !im_scroll_bar_part_rect(c, part, &r)) return true;
    im_fixed size = value_of(c, IM_VALUE_ScrollBarButtonArrowIconFontSize), end = value_of(c, IM_VALUE_ScrollBarSize);
    enum im_brush_id brush = !c->is_enabled ? IM_BRUSH_ScrollBarButtonArrowForegroundDisabled :
        c->pressed == part && c->hot == part ? IM_BRUSH_ScrollBarButtonArrowForegroundPressed :
        c->hot == part ? IM_BRUSH_ScrollBarButtonArrowForegroundPointerOver : IM_BRUSH_ScrollBarButtonArrowForeground;
    uint32_t back = faded(ink_of(p, IM_BRUSH_ScrollBarButtonBackground), opacity);
    if (back >> 24) im_fill_argb(s, in_pixels(r, s->scale), (im_radii){0}, back);
    /* Its padding keeps the arrow away from the end of the bar. */
    im_fixed gap = end - size, length = length_of(c), near = (across_of(c) - size) / 2;
    im_fixed from = increase ? length - end : gap;
    if (c->pressed == part && c->hot == part && (c->reduced_motion || (uint32_t)(now_ms - c->press_ms) >= 16u)) {
        im_fixed small = (im_fixed)((int64_t)size * value_of(c, IM_VALUE_ScrollBarButtonArrowScalePressed) / IM_ONE);
        from += (size - small) / 2;
        near += (size - small) / 2;
        size = small;
    }
    return fill_arrow(c, s, alloc, from, near, size, increase, faded(ink_of(p, brush), opacity));
}

bool im_scroll_bar_draw(const im_scroll_bar *ctl, im_surface *surface, im_allocator alloc, uint32_t now_ms) {
    im_palette p;
    if (!ctl || !surface || !surface->pixels || surface->scale <= 0 || !im_engine_states_palette(&ctl->sm, &p)) return false;
    const part_names *n = &names[ctl->horizontal];
    im_fixed all = im_engine_states_sample_fixed(&ctl->sm, "Root", "Opacity", now_ms, IM_ONE);
    im_rect r;
    if (shown(ctl) != IM_SCROLL_BAR_MOUSE_INDICATOR && im_scroll_bar_line_rect(ctl, &r)) {
        im_fixed o = im_engine_states_sample_fixed(&ctl->sm, n->line, "Opacity", now_ms, 0);
        enum im_brush_id id = ctl->is_enabled ? IM_BRUSH_ScrollBarPanningThumbBackground :
                                                IM_BRUSH_ScrollBarPanningThumbBackgroundDisabled;
        uint32_t ink = faded(ink_of(&p, id), (im_fixed)((int64_t)o * all / IM_ONE));
        if (ink >> 24) im_fill_argb(surface, in_pixels(r, surface->scale), (im_radii){0}, ink);
    }
    if (shown(ctl) == IM_SCROLL_BAR_TOUCH_INDICATOR) return true;
    const bool clear = ctl->clear_track && p.theme != IM_THEME_HIGH_CONTRAST;
    im_fixed track = clear ? 0 : im_engine_states_sample_fixed(&ctl->sm, n->track, "Opacity", now_ms, 0);
    im_fixed track_op = (im_fixed)((int64_t)track * all / IM_ONE);
    uint32_t back = im_engine_states_sample_color(&ctl->sm, n->track, "Fill", now_ms, ink_of(&p, IM_BRUSH_ScrollBarTrackFill));
    fill_round(surface, ctl->bounds, faded(back, track_op));
    im_fixed border = value_of(ctl, IM_VALUE_ScrollBarTrackBorderThemeThickness);
    if (border > 0 && track_op > 0) {
        uint32_t stroke = im_engine_states_sample_color(&ctl->sm, n->track, "Stroke", now_ms,
                                                        ink_of(&p, IM_BRUSH_ScrollBarTrackStroke));
        uint32_t edge = faded(stroke, track_op);
        if (edge >> 24) {
            im_rect pr = in_pixels(ctl->bounds, surface->scale);
            im_fixed t = pixels(border, surface->scale);
            im_fixed w = pr.right - pr.left, h = pr.bottom - pr.top;
            im_fixed rad = (w < h ? w : h) / 2 - t / 2;
            if (rad < 0) rad = 0;
            im_stroke_argb(surface, pr, (im_radii){rad, rad, rad, rad}, t, edge);
        }
    }
    bool ok = true;
    for (int more = 0; more < 2; ++more) {
        im_fixed o = im_engine_states_sample_fixed(&ctl->sm, more ? n->small_increase : n->small_decrease, "Opacity", now_ms, 0);
        ok &= draw_arrow(ctl, surface, alloc, &p, more != 0, (im_fixed)((int64_t)o * all / IM_ONE), now_ms);
    }
    /* VerticalThumbTemplate, Disabled: the thumb is gone. */
    if (!ctl->is_enabled || !im_scroll_bar_thumb_ink(ctl, now_ms, &r)) return ok;
    im_fixed o = im_engine_states_sample_fixed(&ctl->sm, n->thumb, "Opacity", now_ms, 0);
    uint32_t ink = im_engine_states_sample_color(&ctl->sm, n->thumb, "Background", now_ms,
                                                 ink_of(&p, IM_BRUSH_ScrollBarPanningThumbBackground));
    ok &= fill_thumb(surface, alloc, r, value_of(ctl, IM_VALUE_ScrollBarCornerRadius),
                     faded(ink, (im_fixed)((int64_t)o * all / IM_ONE)));
    return ok;
}

/* False when a listener destroyed the bar. */
static bool step_by(im_scroll_bar *ctl, im_scroll_bar_part part, bool *out_changed) {
    if (out_changed) *out_changed = false;
    if (!ctl->is_enabled) return true;
    bool more = part == IM_SCROLL_BAR_SMALL_INCREASE || part == IM_SCROLL_BAR_LARGE_INCREASE;
    bool page = part == IM_SCROLL_BAR_LARGE_DECREASE || part == IM_SCROLL_BAR_LARGE_INCREASE;
    if (!more && !page && part != IM_SCROLL_BAR_SMALL_DECREASE) return true;
    int64_t to = (int64_t)ctl->value + (more ? 1 : -1) * (int64_t)(page ? ctl->large_change : ctl->small_change);
    to = to < ctl->minimum ? ctl->minimum : to > ctl->maximum ? ctl->maximum : to;
    ctl->moved_by = part;
    if (!move_to(ctl, (im_fixed)to, true, out_changed)) return false;
    ctl->moved_by = IM_SCROLL_BAR_NOTHING;
    return true;
}

int im_scroll_bar_activate(im_scroll_bar *ctl, im_scroll_bar_part part) {
    bool changed = false;
    if (ctl) (void)step_by(ctl, part, &changed);
    return changed;
}

/* A finger needs more room than the bar is wide. */
static im_rect on_touch(im_rect r) {
    im_fixed x = IM_TOUCH_MIN_DIP * IM_ONE - (r.right - r.left), y = IM_TOUCH_MIN_DIP * IM_ONE - (r.bottom - r.top);
    if (x > 0) { r.left -= x / 2; r.right += x - x / 2; }
    if (y > 0) { r.top -= y / 2; r.bottom += y - y / 2; }
    return r;
}

static bool inside(im_rect r, int64_t x, int64_t y) {
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}

/* The thumb is asked first: a finger's room around it covers the track beside it. */
static im_scroll_bar_part part_at(const im_scroll_bar *c, int64_t x, int64_t y, bool touch) {
    static const im_scroll_bar_part order[] = {IM_SCROLL_BAR_THUMB, IM_SCROLL_BAR_SMALL_DECREASE, IM_SCROLL_BAR_SMALL_INCREASE,
                                               IM_SCROLL_BAR_LARGE_DECREASE, IM_SCROLL_BAR_LARGE_INCREASE};
    for (size_t i = 0; i < sizeof(order) / sizeof(order[0]); ++i) {
        im_rect r;
        if (im_scroll_bar_part_rect(c, order[i], &r) && inside(touch ? on_touch(r) : r, x, y)) return order[i];
    }
    return IM_SCROLL_BAR_NOTHING;
}

static im_fixed clamp_i64(int64_t v) {
    return v < INT32_MIN ? INT32_MIN : v > INT32_MAX ? INT32_MAX : (im_fixed)v;
}

static im_fixed along(const im_scroll_bar *c, int64_t x, int64_t y) {
    return clamp_i64(!c->horizontal ? y - c->bounds.top : c->flow_rtl ? c->bounds.right - x : x - c->bounds.left);
}

static void rebase_drag(im_scroll_bar *c) {
    if (c->pressed != IM_SCROLL_BAR_THUMB) return;
    c->at = c->drag_from = along(c, c->at_x, c->at_y);
    c->drag_value = c->value;
}

/* ScrollBar::OnThumbDragDelta: the value goes as far along its range as the thumb goes along its room. */
static void drag(im_scroll_bar *c) { /* The last thing that is done with the bar: a listener may have ended it. */
    im_fixed at, length, room = length_of(c) - 2 * value_of(c, IM_VALUE_ScrollBarSize);
    if (!thumb_place(c, &at, &length) || room <= length) return;
    int64_t far = room - length, moved = (int64_t)c->at - c->drag_from;
    moved = moved < -far ? -far : moved > far ? far : moved;
    int64_t to = c->drag_value + moved * range_of(c) / far;
    (void)move_to(c, (im_fixed)(to < c->minimum ? c->minimum : to > c->maximum ? c->maximum : to), true, NULL);
}

static bool on_pen(const im_input_event *e) { return im_input_pen_is_tip(e); }

static bool on_pointer(im_scroll_bar *c, const im_input_event *e, im_fixed scale, uint32_t now_ms) {
    if (!c->is_enabled || shown(c) != IM_SCROLL_BAR_MOUSE_INDICATOR) return false;
    int64_t x = (int64_t)e->dev_x * IM_ONE / scale, y = (int64_t)e->dev_y * IM_ONE / scale;
    bool touch = e->device == IM_DEVICE_TOUCH;
    if (c->pressed && e->pointer_id != c->pointer) return false;
    bool held = c->pressed != IM_SCROLL_BAR_NOTHING, used = held;
    im_scroll_bar_part hit = part_at(c, x, y, held ? c->pressed_touch : touch);
    bool over = hit != IM_SCROLL_BAR_NOTHING || inside(c->bounds, x, y);
    switch (e->kind) {
    case IM_INPUT_POINTER_DOWN:
        if (held || hit == IM_SCROLL_BAR_NOTHING || (e->device == IM_DEVICE_PEN && !on_pen(e))) return held;
        c->pressed = hit;
        c->hot = hit;
        c->pressed_touch = touch;
        c->pointer = e->pointer_id;
        c->at_x = clamp_i64(x);
        c->at_y = clamp_i64(y);
        c->at = c->drag_from = along(c, x, y);
        c->drag_value = c->value;
        c->over = true;
        c->press_ms = c->look_ms = now_ms;
        c->next_ms = now_ms + IM_SCROLL_BAR_DELAY_MS;
        sync(c, now_ms);
        if (hit != IM_SCROLL_BAR_THUMB) (void)step_by(c, hit, NULL);
        return true;
    case IM_INPUT_POINTER_MOVE:
        c->at_x = clamp_i64(x);
        c->at_y = clamp_i64(y);
        c->at = along(c, x, y);
        /* Back on the button. While the pointer was away a repetition fell due, and WinUI makes it within an interval of the return:
           not at once, and not after the whole delay again. reference/bar_trace.json has it for six lengths of being away. */
        if (held && c->pressed != IM_SCROLL_BAR_THUMB && hit == c->pressed && c->hot != hit) {
            c->press_ms = now_ms;
            if ((int32_t)(now_ms - c->next_ms) >= 0) c->next_ms = now_ms + IM_SCROLL_BAR_INTERVAL_MS;
        }
        c->hot = hit;
        c->over = over;
        if (c->pressed == IM_SCROLL_BAR_THUMB) {
            drag(c);
            return true; /* while it is dragged the bar stays as it is */
        }
        break;
    case IM_INPUT_POINTER_UP:
        c->pressed = IM_SCROLL_BAR_NOTHING;
        c->pressed_touch = false;
        c->hot = touch ? IM_SCROLL_BAR_NOTHING : hit;
        c->over = over && !touch;
        break;
    case IM_INPUT_POINTER_CANCEL:
    case IM_INPUT_POINTER_LEAVE:
        if (e->kind == IM_INPUT_POINTER_LEAVE && held) {
            c->hot = IM_SCROLL_BAR_NOTHING;
            if (c->pressed == IM_SCROLL_BAR_THUMB) return true;
            c->over = false;
            sync(c, now_ms);
            return true;
        }
        let_go(c);
        c->over = false;
        break;
    default:
        return false;
    }
    sync(c, now_ms);
    return used;
}

/* WinUI's bar is no tab stop and takes no key, so a key only ends a press that is under way. */
static bool on_key(im_scroll_bar *c, const im_input_event *e, uint32_t now_ms) {
    if (!c->pressed || e->key != IM_VK_ESCAPE) return false;
    let_go(c);
    sync(c, now_ms);
    return true;
}

bool im_scroll_bar_on_event(im_scroll_bar *ctl, const im_input_event *ev, im_fixed dpi_scale, uint32_t now_ms) {
    if (!ctl || !ev || dpi_scale <= 0) return false;
    switch (ev->kind) {
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_CANCEL:
    case IM_INPUT_POINTER_LEAVE:
        return on_pointer(ctl, ev, dpi_scale, now_ms);
    case IM_INPUT_KEY_DOWN:
        return on_key(ctl, ev, now_ms);
    case IM_INPUT_FOCUS_LOST:
        let_go(ctl);
        ctl->over = false;
        sync(ctl, now_ms);
        return false;
    default:
        return false;
    }
}

bool im_scroll_bar_is_dragging(const im_scroll_bar *ctl) {
    return ctl && ctl->pressed == IM_SCROLL_BAR_THUMB;
}

bool im_scroll_bar_step(im_scroll_bar *ctl, uint32_t now_ms) {
    if (!ctl) return false;
    bool button = ctl->pressed != IM_SCROLL_BAR_NOTHING && ctl->pressed != IM_SCROLL_BAR_THUMB;
    /* The thumb of a held track comes to a pointer that lies still. WinUI finds that out when it next asks, and pages on until then:
       reference/bar_trace.json has how far. A pointer that left the bar stays away. */
    if (button && ctl->hot != IM_SCROLL_BAR_NOTHING && now_ms - ctl->look_ms >= IM_SCROLL_BAR_LOOK_MS) {
        ctl->look_ms = now_ms;
        ctl->hot = part_at(ctl, ctl->at_x, ctl->at_y, ctl->pressed_touch);
    }
    /* RepeatButton::TickCallback: only while the pointer is over the button. */
    if (button && (int32_t)(now_ms - ctl->next_ms) >= 0) {
        if (ctl->hot == ctl->pressed) {
            if (!step_by(ctl, ctl->pressed, NULL)) return false;
            ctl->next_ms = now_ms + IM_SCROLL_BAR_INTERVAL_MS;
        }
    }
    return ctl->pressed != IM_SCROLL_BAR_NOTHING || im_engine_states_is_animating(&ctl->sm, now_ms);
}

static im_peer_result range_get(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_range_info *out) {
    const im_scroll_bar *c = ctx;
    (void)tree;
    (void)peer;
    *out = (im_peer_range_info){.value = im_number_of_fixed(c->value), .minimum = im_number_of_fixed(c->minimum),
                                .maximum = im_number_of_fixed(c->maximum), .small_change = im_number_of_fixed(c->small_change),
                                .large_change = im_number_of_fixed(c->large_change),
                                .is_read_only = !c->is_enabled};
    return IM_PEER_OK;
}

static im_peer_result range_set(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_number number) {
    im_scroll_bar *c = ctx;
    (void)tree;
    (void)peer;
    const im_fixed value = im_number_to_fixed(number);
    if (value < c->minimum || value > c->maximum) return IM_PEER_ERR_OUT_OF_RANGE;
    im_fixed old = c->value;
    c->value = value; /* the tree itself tells its clients */
    telling t;
    tell(c, &t);
    (void)tell_parts(c);
    if (!t.ended && value != old && c->scrolled) c->scrolled(c, value, c->ctx);
    return survived(c, &t) ? IM_PEER_OK : IM_PEER_ERR_REMOVED;
}

static void removed(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    im_scroll_bar *c = ctx;
    if (c->peer_tree == tree && c->peer_id == id) {
        c->peer_tree = NULL;
        c->peer_id = IM_PEER_NONE;
    }
}

static im_peer_result press(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_scroll_bar_child *child = ctx;
    (void)tree;
    (void)peer;
    return step_by(child->bar, (im_scroll_bar_part)(child - child->bar->children), NULL) ? IM_PEER_OK : IM_PEER_ERR_REMOVED;
}

static im_peer_result create_parts(im_scroll_bar *c, im_peer_tree *tree, im_peer_id id, const bool *ended) {
    static const im_peer_pattern_ops ops = {.invoke = press};
    static const struct { const char *name, *id; } said[2][IM_SCROLL_BAR_PART_COUNT] = {
        {{NULL, NULL}, {"Vertical Small Decrease", "VerticalSmallDecrease"},
         {"Vertical Large Decrease", "VerticalLargeDecrease"},
         {"Vertical Thumb", "VerticalThumb"},
         {"Vertical Large Increase", "VerticalLargeIncrease"},
         {"Vertical Small Increase", "VerticalSmallIncrease"}},
        {{NULL, NULL}, {"Horizontal Small Decrease", "HorizontalSmallDecrease"},
         {"Horizontal Large Decrease", "HorizontalLargeDecrease"},
         {"Horizontal Thumb", "HorizontalThumb"},
         {"Horizontal Large Increase", "HorizontalLargeIncrease"},
         {"Horizontal Small Increase", "HorizontalSmallIncrease"}}};
    for (int part = IM_SCROLL_BAR_SMALL_DECREASE; part < IM_SCROLL_BAR_PART_COUNT; ++part) {
        bool thumb = part == IM_SCROLL_BAR_THUMB;
        c->children[part] = (im_scroll_bar_child){.bar = c};
        im_peer_desc desc = {
            .role = thumb ? IM_ROLE_THUMB : IM_ROLE_BUTTON, .class_name = thumb ? "Thumb" : "RepeatButton",
            .explicit_name = said[c->horizontal][part].name, .automation_id = said[c->horizontal][part].id,
            .pattern_mask = thumb ? 0u : IM_PAT_INVOKE,
            .pattern_ops = thumb ? NULL : &ops, .pattern_ctx = &c->children[part], .owner_id = &c->children[part].id};
        im_peer_id made = IM_PEER_NONE;
        im_peer_result r = im_peer_create(tree, id, &desc, &made);
        if (*ended) return IM_PEER_ERR_REMOVED;
        if (r != IM_PEER_OK) return r;
    }
    return IM_PEER_OK;
}

im_peer_result im_scroll_bar_create_peer(im_scroll_bar *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    static const im_peer_pattern_ops ops = {.range_get = range_get, .range_set_value = range_set};
    if (!ctl || !tree || !out_id) return IM_PEER_ERR_INVALID;
    if (ctl->peer_tree) {
        if (ctl->peer_tree != tree) return IM_PEER_ERR_TREE_MISMATCH;
        *out_id = ctl->peer_id;
        return IM_PEER_OK;
    }
    *out_id = IM_PEER_NONE;
    const char *name = ctl->horizontal ? "Horizontal" : "Vertical";
    im_peer_desc desc = {
        .role = IM_ROLE_SCROLLBAR, .class_name = "ScrollBar", .inventory_id = IM_SCROLL_BAR_INVENTORY_ID,
        .explicit_name = name, .bounds = ctl->bounds, .state_flags = peer_flags(ctl),
        .pattern_mask = IM_PAT_RANGE_VALUE, .pattern_ops = &ops, .pattern_ctx = ctl, .on_removed = removed,
        .owner_tree = &ctl->peer_tree, .owner_id = &ctl->peer_id /* set before a listener hears of it, which may destroy the bar */
    };
    telling t;
    tell(ctl, &t);
    im_peer_id id = IM_PEER_NONE;
    im_peer_result r = im_peer_create(tree, parent, &desc, &id);
    if (r == IM_PEER_OK && !t.ended && (r = create_parts(ctl, tree, id, &t.ended)) != IM_PEER_OK && !t.ended) (void)im_peer_remove(tree, id);
    if (!survived(ctl, &t)) return IM_PEER_ERR_REMOVED;
    if (r != IM_PEER_OK) return r;
    if (!tell_parts(ctl) || !im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED;
    *out_id = id;
    return IM_PEER_OK;
}
