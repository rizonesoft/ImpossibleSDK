/* Impossible UI: compiled WinUI ScrollView control. Portable, see scroll_view.h. */
#include "scroll_view.h"
#include "../theme.h"

#define BAR_X "PART_HorizontalScrollBar"
#define BAR_Y "PART_VerticalScrollBar"
#define SEPARATOR "PART_ScrollBarsSeparator"

/* ScrollPresenter.h: c_scrollPresenterDefaultSmallChange of the Scroll pattern. */
#define SMALL_CHANGE ((im_fixed)(16 * IM_ONE))
#define HUNDRED ((im_fixed)(100 * IM_ONE))

enum { VK_PAGE_UP = 0x21, VK_PAGE_DOWN = 0x22, VK_END = 0x23, VK_HOME = 0x24 };

const char *im_template_scroll_view(void) {
    return IM_SCROLL_VIEW_TEMPLATE_KEY;
}

static im_fixed scaled(im_fixed dip, im_fixed scale) {
    return (im_fixed)(((int64_t)dip * scale) >> 16);
}

static im_rect scaled_rect(im_rect r, im_fixed scale) {
    return (im_rect){scaled(r.left, scale), scaled(r.top, scale), scaled(r.right, scale), scaled(r.bottom, scale)};
}

static bool contains(im_rect r, im_fixed x, im_fixed y) {
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}

/* A bar is there when it is asked for, or by itself while there is more than fits (UpdateScrollControllersVisibility). */
static bool has_bar(const im_scroll_view *ctl, int axis) {
    if (ctl->bar_visibility[axis] == IM_SCROLL_BAR_VISIBLE) return true;
    return ctl->bar_visibility[axis] == IM_SCROLL_BAR_AUTO && ctl->scroller.axis[axis].enabled && im_scroller_max(&ctl->scroller, axis) > 0;
}

/* UpdateScrollControllersSeparatorVisualState: the square between the two bars. */
static void im_state_separator(im_scroll_view *ctl, bool auto_hide_changed, uint32_t now_ms) {
    if (!has_bar(ctl, 0) || !has_bar(ctl, 1)) return;
    bool show = !ctl->auto_hide || ((ctl->prefer_mouse || ctl->showing_mouse) && (ctl->over_bar[0] || ctl->over_bar[1]));
    const char *name = "ScrollBarsSeparatorCollapsed";
    if (!ctl->scroller.reduced_motion) {
        if (!ctl->is_enabled) name = "ScrollBarsSeparatorCollapsedDisabled";
        else if (show) name = "ScrollBarsSeparatorExpanded";
    } else if (ctl->is_enabled) {
        if (!show) name = "ScrollBarsSeparatorCollapsedWithoutAnimation";
        else if (ctl->auto_hide || auto_hide_changed) name = "ScrollBarsSeparatorExpandedWithoutAnimation";
        else name = "ScrollBarsSeparatorDisplayedWithoutAnimation";
    }
    (void)im_engine_states_go_to(&ctl->sm, name, now_ms);
}

/* HideIndicators: the state's own transition holds the bars for its delay. */
static void hide(im_scroll_view *ctl, uint32_t now_ms) {
    if ((!has_bar(ctl, 0) && !has_bar(ctl, 1)) || ctl->dragging_bar) return;
    (void)im_engine_states_go_to(&ctl->sm, "NoIndicator", now_ms);
    ctl->showing_mouse = false;
}

/* HideIndicatorsAfterDelay: a timer in place of a transition that does not run. */
static void hide_later(im_scroll_view *ctl, uint32_t now_ms) {
    if (ctl->dragging_bar) return;
    ctl->hiding = true;
    ctl->hide_ms = now_ms;
}

static void leave(im_scroll_view *ctl, uint32_t now_ms) {
    if (ctl->scroller.reduced_motion) hide_later(ctl, now_ms);
    else hide(ctl, now_ms);
}

/* UpdateScrollControllersVisualState, and what the end of its storyboard does: bars that nobody is over leave again.
   A state that is entered already has no storyboard to end, so bars that somebody was over wait for the timer first. */
static void im_state_indicator(im_scroll_view *ctl, uint32_t now_ms) {
    if (!has_bar(ctl, 0) && !has_bar(ctl, 1)) return;
    /* WinUI lets the timer run on over a bar; here a bar never leaves from under the pointer. */
    if (ctl->over_bar[0] || ctl->over_bar[1] || !ctl->auto_hide) ctl->hiding = false;
    else if (ctl->hiding) ctl->hide_ms = now_ms;
    bool entered;
    if (ctl->prefer_mouse || ctl->showing_mouse || !ctl->auto_hide) {
        entered = im_engine_states_go_to(&ctl->sm, "MouseIndicator", now_ms);
        ctl->showing_mouse = true;
    } else {
        entered = im_engine_states_go_to(&ctl->sm, "TouchIndicator", now_ms);
    }
    if (!entered || !ctl->auto_hide || ctl->dragging_bar || ctl->over_bar[0] || ctl->over_bar[1]) return;
    leave(ctl, now_ms);
}

static void show(im_scroll_view *ctl, uint32_t now_ms) {
    im_state_indicator(ctl, now_ms);
    im_state_separator(ctl, false, now_ms);
}

/* As much of long content as the scroller has at a time. */
#define PIECE ((im_fixed)(32000 * IM_ONE))

static im_fixed fit(int64_t value) { return value > INT32_MAX ? INT32_MAX : value < -INT32_MAX ? -INT32_MAX : (im_fixed)value; }

/* The scroller gets the piece of long content that begins at `piece`, or the nearest one that there is. What is seen and what is under way stay. */
static void take_piece(im_scroll_view *ctl, int64_t piece) {
    im_scroller *s = &ctl->scroller;
    const int64_t last = ctl->long_h - PIECE;
    piece = piece > last ? last : piece;
    piece = piece < 0 ? 0 : piece;
    if (piece != ctl->piece) im_scroller_rebase(s, IM_SCROLLER_Y, fit(ctl->piece - piece));
    ctl->piece = piece;
}

/* Another piece before the end of this one comes into view. */
static void follow_piece(im_scroll_view *ctl) {
    const im_scroller_axis *y = &ctl->scroller.axis[IM_SCROLLER_Y];
    const im_fixed room = PIECE - y->viewport;
    if (ctl->long_h && ((y->offset < room / 4 && ctl->piece > 0) || (y->offset > room / 4 * 3 && ctl->piece < ctl->long_h - PIECE)))
        take_piece(ctl, ctl->piece + y->offset - room / 2);
}

/* OnScrollPresenterViewChanged: whatever moves the view shows its bars. */
static bool moved(im_scroll_view *ctl, bool did, uint32_t now_ms) {
    follow_piece(ctl);
    if (did && ctl->auto_hide) show(ctl, now_ms);
    return did;
}

void im_scroll_view_init(im_scroll_view *ctl, const im_palette *palette) {
    if (!ctl) return;
    *ctl = (im_scroll_view){.auto_hide = true, .is_enabled = true, .text_scale = IM_ONE};
    im_scroller_init(&ctl->scroller);
    im_gesture_init(&ctl->gesture, 0u);
    im_engine_states_init(&ctl->sm, IM_ENGINE_TEMPLATE_SCROLL_VIEW, palette);
    (void)im_engine_states_go_to(&ctl->sm, "NoIndicator", 0u);
    (void)im_engine_states_go_to(&ctl->sm, "ScrollBarsSeparatorCollapsed", 0u);
    (void)im_engine_states_go_to(&ctl->sm, "ContentClipped", 0u);
}

/* The last thing that is done with the view, unless `ended` is watched: a listener may destroy it. */
static void leave_tree(im_scroll_view *ctl) {
    im_peer_tree *tree = ctl->peer_tree;
    im_peer_id id = ctl->peer_id;
    ctl->peer_tree = NULL;
    ctl->peer_id = IM_PEER_NONE;
    if (tree && id != IM_PEER_NONE && im_peer_is_alive(tree, id)) (void)im_peer_remove(tree, id);
}

void im_scroll_view_destroy(im_scroll_view *ctl) {
    if (!ctl) return;
    if (ctl->ended) *ctl->ended = true;
    ctl->ended = NULL;
    leave_tree(ctl);
}

bool im_scroll_view_set_palette(im_scroll_view *ctl, const im_palette *palette, uint32_t now_ms) {
    return ctl && palette && (unsigned)palette->theme <= IM_THEME_HIGH_CONTRAST && im_engine_states_refresh_theme(&ctl->sm, palette, now_ms);
}

static uint32_t peer_flags(const im_scroll_view *ctl) {
    return IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | (ctl->is_enabled ? IM_PEER_STATE_ENABLED : 0u);
}

static bool has_peer(const im_scroll_view *ctl) {
    return ctl->peer_tree && ctl->peer_id != IM_PEER_NONE && im_peer_is_alive(ctl->peer_tree, ctl->peer_id);
}

void im_scroll_view_set_enabled(im_scroll_view *ctl, bool enabled, uint32_t now_ms) {
    if (!ctl || ctl->is_enabled == enabled) return;
    ctl->is_enabled = ctl->scroller.enabled = enabled;
    if (!enabled) {
        im_scroller_drag_end(&ctl->scroller, 0, 0, now_ms); /* an outer view that it pulled along is let go as well */
        im_scroller_stop(&ctl->scroller);
        im_gesture_init(&ctl->gesture, 0u);
    }
    if (ctl->auto_hide) leave(ctl, now_ms);
    else im_state_indicator(ctl, now_ms);
    im_state_separator(ctl, false, now_ms);
    /* The last thing that is done with the view: a listener may destroy it. */
    if (has_peer(ctl)) (void)im_peer_set_state_flags(ctl->peer_tree, ctl->peer_id, peer_flags(ctl));
}

bool im_scroll_view_set_density(im_scroll_view *ctl, int density) {
    if (!ctl || density < 0 || density > 1) return false;
    ctl->density = density;
    return true;
}

void im_scroll_view_set_rtl(im_scroll_view *ctl, bool rtl) {
    if (!ctl) return;
    ctl->flow_rtl = rtl;
    ctl->scroller.rtl = rtl;
}

void im_scroll_view_set_reduced_motion(im_scroll_view *ctl, bool reduced) {
    if (ctl) ctl->scroller.reduced_motion = reduced;
}

void im_scroll_view_set_auto_hide(im_scroll_view *ctl, bool auto_hide, uint32_t now_ms) {
    if (!ctl || ctl->auto_hide == auto_hide) return;
    ctl->auto_hide = auto_hide;
    if (auto_hide) leave(ctl, now_ms);
    else im_state_indicator(ctl, now_ms);
    im_state_separator(ctl, true, now_ms);
}

im_rect im_scroll_view_viewport(const im_scroll_view *ctl) {
    if (!ctl) return (im_rect){0};
    im_rect r = {ctl->bounds.left + ctl->border + ctl->padding[0], ctl->bounds.top + ctl->border + ctl->padding[1],
                 ctl->bounds.right - ctl->border - ctl->padding[2], ctl->bounds.bottom - ctl->border - ctl->padding[3]};
    if (r.right < r.left) r.right = r.left;
    if (r.bottom < r.top) r.bottom = r.top;
    return r;
}

/* An edge no further out than 16,000 units, so that no size, border or margin of the view leaves its type. */
static im_fixed within(im_fixed edge) {
    const im_fixed most = 16000 * IM_ONE;
    return edge > most ? most : edge < -most ? -most : edge;
}

void im_scroll_view_layout(im_scroll_view *ctl, im_rect bounds, im_fixed content_w, im_fixed content_h, uint32_t now_ms) {
    im_scroll_view_layout_long(ctl, bounds, content_w, content_h, now_ms);
}

void im_scroll_view_layout_long(im_scroll_view *ctl, im_rect bounds, im_fixed content_w, int64_t content_h, uint32_t now_ms) {
    if (!ctl) return;
    ctl->long_h = content_h > INT32_MAX ? content_h : 0;
    take_piece(ctl, ctl->piece);
    if (ctl->long_h) content_h = PIECE;
    ctl->bounds = (im_rect){within(bounds.left), within(bounds.top), within(bounds.right), within(bounds.bottom)};
    im_rect place = im_scroll_view_viewport(ctl);
    im_scroller_resize(&ctl->scroller, place.right - place.left, place.bottom - place.top, content_w, (im_fixed)(content_h < 0 ? 0 : content_h));
    follow_piece(ctl);
    if (!ctl->auto_hide) im_state_indicator(ctl, now_ms);
    im_state_separator(ctl, false, now_ms);
    (void)im_engine_states_go_to(&ctl->sm, ctl->content_not_clipped ? "ContentNotClipped" : "ContentClipped", now_ms);
    if (has_peer(ctl)) (void)im_peer_set_bounds(ctl->peer_tree, ctl->peer_id, ctl->bounds);
}

int64_t im_scroll_view_at(const im_scroll_view *ctl) { return ctl ? ctl->piece + ctl->scroller.axis[IM_SCROLLER_Y].offset : 0; }

int64_t im_scroll_view_content_h(const im_scroll_view *ctl) { return !ctl ? 0 : ctl->long_h ? ctl->long_h : ctl->scroller.axis[IM_SCROLLER_Y].extent; }

bool im_scroll_view_stand(im_scroll_view *ctl, int64_t y, uint32_t now_ms) {
    if (!ctl) return false;
    im_scroller *s = &ctl->scroller;
    if (ctl->long_h) {
        const im_fixed place = s->axis[IM_SCROLLER_Y].viewport;
        y = y > ctl->long_h - place ? ctl->long_h - place : y < 0 ? 0 : y;
        if (y != im_scroll_view_at(ctl)) {
            im_scroller_stop(s);
            take_piece(ctl, y - (PIECE - place) / 2);
        }
    }
    return im_scroll_view_scroll_to(ctl, s->axis[IM_SCROLLER_X].offset, fit(y - ctl->piece), IM_SCROLLER_PAST_POINTS, now_ms);
}

void im_scroll_view_origin(const im_scroll_view *ctl, im_fixed *out_x, im_fixed *out_y) {
    im_rect place = im_scroll_view_viewport(ctl);
    im_fixed x = ctl ? im_scroller_place(&ctl->scroller, IM_SCROLLER_X, ctl->centred) : 0;
    if (out_x) *out_x = place.left + x;
    if (out_y) *out_y = place.top + (ctl ? im_scroller_place(&ctl->scroller, IM_SCROLLER_Y, ctl->centred) : 0);
}

/* The cells of the template's grid that the bars take, inside the border: `down` for the column and `across` for the row. */
static im_rect cells(const im_scroll_view *ctl, const im_fixed margin[4], im_fixed size, im_rect *down, im_rect *across) {
    const im_rect r = {ctl->bounds.left + ctl->border, ctl->bounds.top + ctl->border, ctl->bounds.right - ctl->border, ctl->bounds.bottom - ctl->border};
    const im_fixed column = has_bar(ctl, 1) ? size + margin[0] + margin[2] : 0, row = has_bar(ctl, 0) ? size + margin[1] + margin[3] : 0;
    const im_fixed edge = ctl->flow_rtl ? r.left + column : r.right - column;
    *down = (im_rect){ctl->flow_rtl ? r.left : edge, r.top, ctl->flow_rtl ? edge : r.right, r.bottom - row};
    *across = (im_rect){ctl->flow_rtl ? edge : r.left, r.bottom - row, ctl->flow_rtl ? r.right : edge, r.bottom};
    return (im_rect){down->left, across->top, down->right, across->bottom};
}

im_rect im_scroll_view_bar_rect(const im_scroll_view *ctl, int axis) {
    if (!ctl || axis < 0 || axis > 1 || !has_bar(ctl, axis)) return (im_rect){0};
    im_palette palette;
    if (!im_engine_states_palette(&ctl->sm, &palette)) return (im_rect){0};
    const im_fixed *margin = im_value(&palette, IM_VALUE_ScrollViewScrollBarsMargin);
    im_rect down, across;
    (void)cells(ctl, margin, im_value(&palette, IM_VALUE_ScrollBarSize)[0], &down, &across);
    const im_rect own = axis == IM_SCROLLER_X ? across : down;
    return (im_rect){own.left + margin[0], own.top + margin[1], own.right - margin[2], own.bottom - margin[3]};
}

im_scroll_indicator im_scroll_view_indicator(const im_scroll_view *ctl, uint32_t now_ms) {
    if (!ctl || (!has_bar(ctl, 0) && !has_bar(ctl, 1))) return IM_SCROLL_INDICATOR_NONE;
    /* TouchIndicator, MouseIndicator or None. */
    const char *word = im_engine_states_sample_word(&ctl->sm, has_bar(ctl, 1) ? BAR_Y : BAR_X, "IndicatorMode", now_ms, "None");
    return word[0] == 'M' ? IM_SCROLL_INDICATOR_MOUSE : word[0] == 'T' ? IM_SCROLL_INDICATOR_TOUCH : IM_SCROLL_INDICATOR_NONE;
}

void im_scroll_view_over_bar(im_scroll_view *ctl, int axis, bool over, uint32_t now_ms) {
    if (!ctl || axis < 0 || axis > 1 || ctl->over_bar[axis] == over) return;
    ctl->over_bar[axis] = over;
    if (over && ctl->auto_hide) show(ctl, now_ms);
    else if (ctl->auto_hide) {
        hide_later(ctl, now_ms);
        im_state_separator(ctl, false, now_ms);
    }
}

void im_scroll_view_drag_bar(im_scroll_view *ctl, bool dragging, uint32_t now_ms) {
    if (!ctl || ctl->dragging_bar == dragging) return;
    ctl->dragging_bar = dragging;
    if (dragging || !ctl->auto_hide) im_state_indicator(ctl, now_ms);
    else leave(ctl, now_ms);
    im_state_separator(ctl, false, now_ms);
}

static bool on_key(im_scroll_view *ctl, int32_t key, uint32_t now_ms) {
    im_scroller_key way;
    ctl->prefer_mouse = false; /* OnKeyDown: keys show the thin bars */
    switch (key) {
    case IM_VK_UP: way = IM_SCROLLER_UP; break;
    case IM_VK_DOWN: way = IM_SCROLLER_DOWN; break;
    case IM_VK_LEFT: way = IM_SCROLLER_LEFT; break;
    case IM_VK_RIGHT: way = IM_SCROLLER_RIGHT; break;
    case VK_PAGE_UP: way = IM_SCROLLER_PAGE_UP; break;
    case VK_PAGE_DOWN: way = IM_SCROLLER_PAGE_DOWN; break;
    case VK_HOME: way = IM_SCROLLER_HOME; break;
    case VK_END: way = IM_SCROLLER_END; break;
    default: return false;
    }
    if (ctl->long_h && (way == IM_SCROLLER_HOME || way == IM_SCROLLER_END))
        return ctl->scroller.enabled && ctl->scroller.axis[IM_SCROLLER_Y].enabled && im_scroll_view_stand(ctl, way == IM_SCROLLER_HOME ? 0 : ctl->long_h, now_ms);
    return moved(ctl, im_scroller_take_key(&ctl->scroller, way, now_ms), now_ms);
}

/* What a movement goes in one direction beyond the way that only showed that it is one: WinUI does not make up for that. */
static im_fixed beyond(const im_scroll_view *ctl, im_fixed part, im_fixed other) {
    const int64_t x = part / 256, y = other / 256;
    const uint64_t square = (uint64_t)(x * x) + (uint64_t)(y * y);
    uint64_t way = 0;
    for (uint64_t bit = UINT64_C(1) << 31; bit; bit >>= 1)
        if ((way + bit) * (way + bit) <= square) way += bit;
    const int64_t lost = ctl->gesture.drag_threshold / 256;
    return way <= (uint64_t)lost ? 0 : (im_fixed)(part - (int64_t)part * lost / (int64_t)way);
}

static im_fixed apart(im_fixed at, im_fixed from) {
    const int64_t way = (int64_t)at - from;
    return way > INT32_MAX ? INT32_MAX : way < INT32_MIN ? INT32_MIN : (im_fixed)way;
}

/* A finger, or a pen that touches, takes the content with it. */
static bool on_touch(im_scroll_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    im_scroller *s = &ctl->scroller;
    const uint32_t now = ev->timestamp_ms;
    im_gesture_event g = {0};
    /* A finger on moving content stops it, and shows the bars that were shown last until it moves. */
    if (ev->kind == IM_INPUT_POINTER_DOWN) {
        im_scroller_hold(s, now);
        if (ctl->auto_hide) show(ctl, now);
    }
    bool used = im_gesture_process(&ctl->gesture, ev, dpi_scale, &g);
    switch (g.kind) {
    case IM_GESTURE_DRAG_START:
        ctl->prefer_mouse = false; /* bars of a mouse that show already stay until they leave */
        im_scroller_drag_start(s, now);
        return moved(ctl, im_scroller_drag(s, beyond(ctl, g.dx, g.dy), beyond(ctl, g.dy, g.dx)), now) || used;
    case IM_GESTURE_DRAG_DELTA:
        if (!s->dragging) im_scroller_drag_start(s, now);
        return moved(ctl, im_scroller_drag(s, g.dx, g.dy), now) || used;
    case IM_GESTURE_DRAG_END:
        im_scroller_drag_end(s, g.velocity_x, g.velocity_y, now);
        return true;
    case IM_GESTURE_PINCH_START:
    case IM_GESTURE_PINCH_DELTA: {
        ctl->prefer_mouse = false;
        im_rect place = im_scroll_view_viewport(ctl);
        if (!s->dragging) im_scroller_drag_start(s, now);
        bool did = im_scroller_drag(s, g.dx, g.dy);
        if (s->zoom_enabled && g.delta_scale > 0 && g.delta_scale != IM_ONE) {
            int64_t zoom = ((int64_t)s->zoom * g.delta_scale + IM_ONE / 2) >> 16;
            /* Two fingers can end up far outside of the view that they began in. */
            did = im_scroller_zoom(s, zoom > INT32_MAX ? INT32_MAX : (im_fixed)zoom, apart(g.x, place.left), apart(g.y, place.top), false, now) || did;
            s->dragging = true;
        }
        return moved(ctl, did, now) || used;
    }
    case IM_GESTURE_PINCH_END:
    case IM_GESTURE_CANCEL:
        im_scroller_drag_end(s, 0, 0, now);
        return true;
    default:
        if (ev->kind == IM_INPUT_POINTER_UP || ev->kind == IM_INPUT_POINTER_CANCEL) im_scroller_let_go(s, now);
        return used;
    }
}

static bool on_pen(im_scroll_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    if (!ctl->scroller.dragging) ctl->prefer_mouse = true; /* once it takes the content along its bars are those of a finger */
    return on_touch(ctl, ev, dpi_scale);
}

static bool on_pointer(im_scroll_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    const im_fixed x = (im_fixed)(((int64_t)ev->dev_x * IM_ONE) / dpi_scale), y = (im_fixed)(((int64_t)ev->dev_y * IM_ONE) / dpi_scale);
    const uint32_t now = ev->timestamp_ms;
    im_scroller *s = &ctl->scroller;
    if (ev->kind == IM_INPUT_POINTER_WHEEL) {
        if (!contains(ctl->bounds, x, y)) return false;
        im_rect place = im_scroll_view_viewport(ctl);
        ctl->prefer_mouse = true;
        return moved(ctl, im_scroller_take_wheel(s, ev->wheel_dx, ev->wheel_dy, ev->mods & IM_INPUT_MOD_CTRL, x - place.left, y - place.top, now), now);
    }
    /* A finger or pen that began here belongs to the view until it lets go. */
    if (ev->device == IM_DEVICE_TOUCH || ev->device == IM_DEVICE_PEN) {
        if (ev->kind == IM_INPUT_POINTER_DOWN && !contains(ctl->bounds, x, y)) return false;
        const bool used = ev->device == IM_DEVICE_PEN ? on_pen(ctl, ev, dpi_scale) : on_touch(ctl, ev, dpi_scale);
        if (ev->device == IM_DEVICE_TOUCH || used || (ev->kind != IM_INPUT_POINTER_MOVE && ev->kind != IM_INPUT_POINTER_LEAVE)) return used;
    }
    /* A mouse, or a pen above the view, only makes the bars appear, and they stay while it is over one. */
    if (!ctl->auto_hide) return false;
    if (ev->kind == IM_INPUT_POINTER_LEAVE || !contains(ctl->bounds, x, y)) {
        if (ctl->pointer_inside) {
            ctl->pointer_inside = ctl->over_bar[0] = ctl->over_bar[1] = false;
            ctl->prefer_mouse = true;
            show(ctl, now);
            hide_later(ctl, now);
        }
        return false;
    }
    ctl->prefer_mouse = ctl->pointer_inside = true;
    /* A bar that is not shown is nothing that a pointer can be over: the first move only shows it. */
    const bool shown = im_scroll_view_indicator(ctl, now) == IM_SCROLL_INDICATOR_MOUSE;
    for (int i = 0; i < 2; i++) {
        const bool over = shown && contains(im_scroll_view_bar_rect(ctl, i), x, y);
        if (ctl->over_bar[i] && !over) hide_later(ctl, now);
        ctl->over_bar[i] = over;
    }
    show(ctl, now);
    return false;
}

bool im_scroll_view_on_event(im_scroll_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    if (!ctl || !ev || !ctl->is_enabled) return false;
    if (dpi_scale <= 0) dpi_scale = IM_ONE;
    switch (ev->kind) {
    case IM_INPUT_KEY_DOWN:
        return on_key(ctl, ev->key, ev->timestamp_ms);
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_CANCEL:
    case IM_INPUT_POINTER_WHEEL:
    case IM_INPUT_POINTER_LEAVE:
        return on_pointer(ctl, ev, dpi_scale);
    default:
        return false;
    }
}

bool im_scroll_view_scroll_to(im_scroll_view *ctl, im_fixed x, im_fixed y, unsigned how, uint32_t now_ms) {
    return ctl && moved(ctl, im_scroller_to(&ctl->scroller, x, y, how, now_ms), now_ms);
}

bool im_scroll_view_scroll_by(im_scroll_view *ctl, im_fixed dx, im_fixed dy, unsigned how, uint32_t now_ms) {
    return ctl && moved(ctl, im_scroller_by(&ctl->scroller, dx, dy, how, now_ms), now_ms);
}

bool im_scroll_view_zoom_to(im_scroll_view *ctl, im_fixed zoom, im_fixed x, im_fixed y, bool animate, uint32_t now_ms) {
    return ctl && moved(ctl, im_scroller_zoom(&ctl->scroller, zoom, x, y, animate, now_ms), now_ms);
}

bool im_scroll_view_bring_into_view(im_scroll_view *ctl, im_rect target, const im_scroller_view_options *options, uint32_t now_ms) {
    return ctl && moved(ctl, im_scroller_into_view(&ctl->scroller, target, options, now_ms), now_ms);
}

bool im_scroll_view_step(im_scroll_view *ctl, uint32_t now_ms) {
    if (!ctl) return false;
    const im_fixed was[3] = {ctl->scroller.axis[0].offset, ctl->scroller.axis[1].offset, ctl->scroller.zoom};
    bool busy = im_scroller_step(&ctl->scroller, now_ms);
    (void)moved(ctl, was[0] != ctl->scroller.axis[0].offset || was[1] != ctl->scroller.axis[1].offset || was[2] != ctl->scroller.zoom, now_ms);
    if (ctl->hiding) {
        uint32_t waited = now_ms - ctl->hide_ms;
        if (waited <= (uint32_t)INT32_MAX && waited >= IM_SCROLL_VIEW_HIDE_MS) {
            ctl->hiding = false;
            /* Without animations the state changes at once, and its transition does not run. */
            im_engine_states_set_reduced_motion(&ctl->sm, ctl->scroller.reduced_motion, now_ms);
            if (ctl->auto_hide) hide(ctl, now_ms);
            im_engine_states_set_reduced_motion(&ctl->sm, false, now_ms);
        }
    }
    return busy || ctl->hiding || im_engine_states_is_animating(&ctl->sm, now_ms);
}

static im_fixed surface_scale(const im_surface *surface) { return surface->scale > 0 ? surface->scale : IM_ONE; }

static im_fixed inner(im_fixed radius, im_fixed a, im_fixed b, im_fixed dpi) {
    const im_fixed by = a > b ? a : b;
    return radius > by ? scaled(radius - by, dpi) : 0;
}

/* PART_Root's CornerRadius, which ContentNotClipped sets to nothing, `in` from its edges (left, top, right, bottom). */
static im_radii corners(const im_scroll_view *ctl, const im_surface *surface, const im_fixed in[4]) {
    if (ctl->content_not_clipped) return (im_radii){0};
    const im_fixed *r = im_value(&surface->palette, IM_VALUE_ControlCornerRadius), dpi = surface_scale(surface);
    return (im_radii){inner(r[0], in[0], in[1], dpi), inner(r[1], in[2], in[1], dpi), inner(r[2], in[2], in[3], dpi), inner(r[3], in[0], in[3], dpi)};
}

bool im_scroll_view_begin(const im_scroll_view *ctl, im_surface *surface) {
    if (!ctl || !surface || !surface->pixels) return false;
    const im_fixed dpi = surface_scale(surface);
    const im_rect place = scaled_rect(im_scroll_view_viewport(ctl), dpi);
    im_fixed in[4];
    for (int i = 0; i < 4; i++) in[i] = ctl->border + ctl->padding[i];
    const im_radii round = corners(ctl, surface, in);
    if (ctl->background_argb >> 24) im_fill_argb(surface, place, round, ctl->background_argb);
    if (ctl->content_not_clipped || !surface->layers) return false;
    return im_layer_push_clip_rounded(surface->layers, place, round);
}

void im_scroll_view_end(const im_scroll_view *ctl, im_surface *surface, bool clipped, uint32_t now_ms) {
    if (!ctl || !surface || !surface->pixels) return;
    if (clipped && surface->layers) im_layer_pop_clip(surface->layers);
    const im_fixed dpi = surface_scale(surface);
    if (ctl->border > 0 && ctl->border_argb >> 24)
        im_stroke_argb(surface, scaled_rect(ctl->bounds, dpi), corners(ctl, surface, (const im_fixed[4]){0}), scaled(ctl->border, dpi), ctl->border_argb);
    if (!has_bar(ctl, 0) || !has_bar(ctl, 1)) return;
    im_fixed opacity = im_engine_states_sample_fixed(&ctl->sm, SEPARATOR, "Opacity", now_ms, 0);
    if (opacity <= 0) return;
    const uint32_t argb = im_brush_over(&surface->palette, IM_BRUSH_ScrollViewScrollBarsSeparatorBackground, 0, IM_ONE, IM_ONE);
    const uint32_t alpha = (uint32_t)(((uint64_t)(argb >> 24) * (uint64_t)(opacity > IM_ONE ? IM_ONE : opacity) + IM_ONE / 2) >> 16);
    if (!alpha) return;
    im_rect down, across;
    const im_rect corner = cells(ctl, im_value(&surface->palette, IM_VALUE_ScrollViewScrollBarsMargin),
                                 im_value(&surface->palette, IM_VALUE_ScrollBarSize)[0], &down, &across);
    im_fill_argb(surface, scaled_rect(corner, dpi), (im_radii){0}, alpha << 24 | (argb & 0x00FFFFFFu));
}

/* GetScrollPercent and GetViewSize of ScrollPresenterAutomationPeer.cpp. */
static im_fixed percent_of(int64_t part, int64_t whole) {
    if (whole <= 0) return HUNDRED;
    int64_t p = (part * 100 * IM_ONE + whole / 2) / whole;
    return p < 0 ? 0 : p > HUNDRED ? HUNDRED : (im_fixed)p;
}

static im_peer_result peer_get(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_scroll_info *out) {
    (void)tree;
    (void)peer;
    const im_scroll_view *ctl = (const im_scroll_view *)ctx;
    if (!ctl || !out) return IM_PEER_ERR_INVALID;
    im_fixed percent[2], size[2];
    bool can[2];
    for (int i = 0; i < 2; i++) {
        const im_scroller_axis *a = &ctl->scroller.axis[i];
        const bool all = i == IM_SCROLLER_Y && ctl->long_h;
        const int64_t most = all ? ctl->long_h - a->viewport : im_scroller_max(&ctl->scroller, i);
        can[i] = most > 0;
        percent[i] = can[i] ? percent_of(all ? im_scroll_view_at(ctl) : a->offset, most) : IM_FIXED_AUTO;
        size[i] = can[i] ? percent_of(a->viewport, a->viewport + most) : HUNDRED;
    }
    *out = (im_peer_scroll_info){.horizontal_percent = percent[0], .vertical_percent = percent[1], .horizontal_view_size = size[0],
                                 .vertical_view_size = size[1], .horizontally_scrollable = can[0], .vertically_scrollable = can[1]};
    return IM_PEER_OK;
}

static im_fixed change(im_peer_scroll_amount amount, im_fixed viewport) {
    switch (amount) {
    case IM_SCROLL_LARGE_DECREMENT: return -viewport;
    case IM_SCROLL_SMALL_DECREMENT: return -SMALL_CHANGE;
    case IM_SCROLL_LARGE_INCREMENT: return viewport;
    case IM_SCROLL_SMALL_INCREMENT: return SMALL_CHANGE;
    default: return 0;
    }
}

/* A client of automation gets its answer about the new place at once, so nothing is animated, and it stands still where it was
   sent and not at a snap point (ScrollPresenter::ScrollToOffsets). It moves a view that is turned
   off as well, as it does in WinUI: what is in it can still be read. Asked for both directions WinUI loses the first of them,
   because it works out the second from where the view was; here both move, as the pattern says. */
static im_peer_result peer_scroll(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_scroll_amount h, im_peer_scroll_amount v) {
    (void)tree;
    (void)peer;
    im_scroll_view *ctl = (im_scroll_view *)ctx;
    if (!ctl) return IM_PEER_ERR_INVALID;
    const im_scroller *s = &ctl->scroller;
    const im_fixed dx = change(h, s->axis[0].viewport), dy = change(v, s->axis[1].viewport);
    if ((dx && !im_scroller_max(s, 0)) || (dy && !im_scroller_max(s, 1))) return IM_PEER_ERR_UNSUPPORTED;
    (void)im_scroller_by(&ctl->scroller, dx, dy, IM_SCROLLER_PAST_POINTS, 0u);
    follow_piece(ctl);
    return IM_PEER_OK;
}

static im_peer_result peer_set(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_fixed h, im_fixed v) {
    (void)tree;
    (void)peer;
    im_scroll_view *ctl = (im_scroll_view *)ctx;
    if (!ctl) return IM_PEER_ERR_INVALID;
    const im_fixed percent[2] = {h, v};
    im_fixed to[2];
    if (ctl->long_h && v != IM_FIXED_AUTO) {
        const int64_t most = ctl->long_h - ctl->scroller.axis[IM_SCROLLER_Y].viewport;
        (void)im_scroll_view_stand(ctl, most / HUNDRED * v + (most % HUNDRED * v + HUNDRED / 2) / HUNDRED, 0u);
    }
    for (int i = 0; i < 2; i++) {
        const im_fixed most = im_scroller_max(&ctl->scroller, i);
        to[i] = ctl->scroller.axis[i].offset;
        if (percent[i] == IM_FIXED_AUTO || (ctl->long_h && i == IM_SCROLLER_Y)) continue;
        if (!most) return IM_PEER_ERR_UNSUPPORTED;
        to[i] = (im_fixed)(((int64_t)most * percent[i] + HUNDRED / 2) / HUNDRED);
    }
    (void)im_scroller_to(&ctl->scroller, to[0], to[1], IM_SCROLLER_PAST_POINTS, 0u);
    return IM_PEER_OK;
}

static const im_peer_pattern_ops peer_ops = {.scroll = peer_scroll, .scroll_set_percent = peer_set, .scroll_get = peer_get, .scroll_when_off = true};

static void peer_removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_scroll_view *ctl = (im_scroll_view *)ctx;
    if (!ctl || ctl->peer_tree != tree || ctl->peer_id != peer) return;
    ctl->peer_tree = NULL;
    ctl->peer_id = IM_PEER_NONE;
}

im_peer_result im_scroll_view_create_peer(im_scroll_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!ctl || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    if (has_peer(ctl) && ctl->peer_tree == tree) {
        *out_id = ctl->peer_id;
        return IM_PEER_OK;
    }
    im_peer_desc desc = {0};
    desc.role = IM_ROLE_PANE;
    desc.state_flags = peer_flags(ctl);
    desc.bounds = ctl->bounds;
    desc.inventory_id = IM_SCROLL_VIEW_INVENTORY_ID;
    desc.class_name = "ScrollView";
    desc.pattern_mask = IM_PAT_SCROLL;
    desc.pattern_ops = &peer_ops;
    desc.pattern_ctx = ctl;
    desc.on_removed = peer_removed;
    desc.owner_tree = &ctl->peer_tree; /* set before a listener hears of it, which may destroy the view */
    desc.owner_id = &ctl->peer_id;
    /* The one of another tree is on its own from here: a listener of the new one may destroy the view. */
    im_peer_tree *old_tree = has_peer(ctl) ? ctl->peer_tree : NULL;
    const im_peer_id old = ctl->peer_id;
    if (old_tree) (void)im_peer_set_patterns(old_tree, old, IM_PAT_NONE, NULL, NULL);
    im_peer_id id = IM_PEER_NONE;
    im_peer_result r = im_peer_create(tree, parent, &desc, &id);
    if (old_tree && (r == IM_PEER_OK || r == IM_PEER_ERR_REMOVED)) (void)im_peer_remove(old_tree, old);
    else if (old_tree) (void)im_peer_set_patterns(old_tree, old, desc.pattern_mask, &peer_ops, ctl); /* it stays */
    if (r != IM_PEER_OK) return r;
    if (!im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED; /* with it the view may be gone */
    *out_id = id;
    return IM_PEER_OK;
}

int im_scroll_view_activate(im_scroll_view *ctl) {
    if (!ctl || !ctl->is_enabled) return 0;
    return im_scroller_by(&ctl->scroller, 0, ctl->scroller.axis[1].viewport, 0u, 0u) ? 1 : 0;
}
