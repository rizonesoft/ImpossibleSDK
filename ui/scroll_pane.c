/* Impossible UI: a scroll view with its two scroll bars. Portable.
   Ported from pinned microsoft-ui-xaml (MIT): controls/dev/ScrollView/ScrollBarController.cpp, and what ScrollView.cpp does with it. */
#include "scroll_pane.h"

#define ARROW_PART 8 /* ScrollBarController.h: s_defaultViewportToSmallChangeRatio */

/* A listener of the peers may destroy the pane, and free it: nothing of it is touched after one, unless survived() says that it is
   still there. */
typedef struct telling {
    bool ended, *outer;
} telling;

static void tell(im_scroll_pane *p, telling *t) {
    *t = (telling){.outer = p->ended};
    p->ended = &t->ended;
}

static bool survived(im_scroll_pane *p, telling *t) {
    if (!t->ended) p->ended = t->outer;
    else if (t->outer) *t->outer = true;
    return !t->ended;
}

/* A bar counts in 16.16. Where content is longer than that goes it counts in larger steps, each 2 to this power of the content's. */
static int steps(const im_scroll_pane *p, int i) {
    int shift = 0;
    while (i == IM_SCROLLER_Y && p->view.long_h >> shift > INT32_MAX) shift++;
    return shift;
}

static im_fixed within(int64_t v) { return v < 0 ? 0 : v > INT32_MAX ? INT32_MAX : (im_fixed)v; }

/* What a bar was moved to. ScrollBarScroll: the thumb takes the content along, and a button gives it a push. */
static void scrolled(im_scroll_bar *bar, im_fixed value, IM_CONTEXT void *context) {
    im_scroll_pane *p = context;
    const int i = bar == &p->bars[1];
    const int64_t whole = (int64_t)value * ((int64_t)1 << steps(p, i)), piece = i == IM_SCROLLER_Y ? p->view.piece : 0;
    if (bar->moved_by != IM_SCROLL_BAR_NOTHING) {
        p->ahead[i] = im_scroller_push(&p->view.scroller, i, within(whole - piece), p->now_ms);
        return;
    }
    if (i == IM_SCROLLER_Y) {
        p->ahead[i] = false;
        (void)im_scroll_view_stand(&p->view, whole, p->now_ms);
        return;
    }
    p->ahead[i] = false;
    (void)im_scroll_view_scroll_to(&p->view, value, p->view.scroller.axis[IM_SCROLLER_Y].offset, IM_SCROLLER_PAST_POINTS, p->now_ms);
}

static bool dragging(const im_scroll_pane *p) {
    return im_scroll_bar_is_dragging(&p->bars[0]) || im_scroll_bar_is_dragging(&p->bars[1]);
}

static bool empty(im_rect r) { return r.right <= r.left || r.bottom <= r.top; }

/* A bar that is not there is nothing to a screen reader either. */
static im_peer_result tell_bar(im_scroll_pane *p, int i, bool there) {
    im_scroll_bar *bar = &p->bars[i];
    im_peer_id id;
    if (there && p->view.peer_tree && !bar->peer_tree) return im_scroll_bar_create_peer(bar, p->view.peer_tree, p->view.peer_id, &id);
    if (!there && bar->peer_tree) (void)im_peer_remove(bar->peer_tree, bar->peer_id);
    return IM_PEER_OK;
}

/* SetValues: the bars show what the view is. While a push of theirs is under way they stand where it ends. */
static bool follow(im_scroll_pane *p, uint32_t now_ms) {
    static const im_scroll_bar_mode modes[] = {
        [IM_SCROLL_INDICATOR_NONE] = IM_SCROLL_BAR_NO_INDICATOR, [IM_SCROLL_INDICATOR_TOUCH] = IM_SCROLL_BAR_TOUCH_INDICATOR,
        [IM_SCROLL_INDICATOR_MOUSE] = IM_SCROLL_BAR_MOUSE_INDICATOR};
    telling t;
    tell(p, &t);
    for (int i = 0; i < 2 && !t.ended; i++) {
        im_scroll_bar *bar = &p->bars[i];
        const im_scroller *s = &p->view.scroller;
        const im_scroller_axis *a = &s->axis[i];
        const im_rect place = im_scroll_view_bar_rect(&p->view, i);
        const bool there = !empty(place);
        if (a->motion != IM_SCROLLER_DECAY && a->motion != IM_SCROLLER_SETTLE) p->ahead[i] = false;
        const int shift = steps(p, i);
        const bool all = i == IM_SCROLLER_Y && p->view.long_h;
        const im_fixed seen = a->viewport >> shift, step = seen / ARROW_PART, least = IM_ONE >> shift;
        const im_fixed value = (im_fixed)(((all ? p->view.piece : 0) + (p->ahead[i] ? a->to : a->offset)) >> shift);
        (void)im_scroll_bar_set_changes(bar, step < least ? least : step, seen);
        im_scroll_bar_set_enabled(bar, p->view.is_enabled && a->enabled && s->enabled, now_ms);
        if (!t.ended) (void)im_scroll_bar_set_range(bar, 0, all ? (im_fixed)((p->view.long_h - a->viewport) >> shift) : im_scroller_max(s, i), seen);
        if (!t.ended) (void)im_scroll_bar_set_value(bar, value);
        if (!t.ended) im_scroll_bar_layout(bar, place, p->scale);
        if (!t.ended) im_scroll_bar_set_mode(bar, there ? modes[im_scroll_view_indicator(&p->view, now_ms)] : IM_SCROLL_BAR_NO_INDICATOR, now_ms);
        if (!t.ended) (void)tell_bar(p, i, there); /* where there was no memory, the next call tries again */
    }
    /* A drag also ends without the pointer: its bar went, or was switched off. */
    if (!t.ended) im_scroll_view_drag_bar(&p->view, dragging(p), now_ms);
    return survived(p, &t);
}

void im_scroll_pane_init(im_scroll_pane *pane, const im_palette *palette) {
    if (!pane) return;
    *pane = (im_scroll_pane){.scale = IM_ONE};
    im_scroll_view_init(&pane->view, palette);
    for (int i = 0; i < 2; i++) {
        im_scroll_bar_init(&pane->bars[i], palette, i == IM_SCROLLER_X);
        pane->bars[i].scrolled = scrolled;
        pane->bars[i].ctx = pane;
    }
}

void im_scroll_pane_destroy(im_scroll_pane *pane) {
    if (!pane) return;
    if (pane->ended) *pane->ended = true;
    pane->ended = NULL;
    for (int i = 0; i < 2; i++) im_scroll_bar_destroy(&pane->bars[i]);
    im_scroll_view_destroy(&pane->view);
}

void im_scroll_pane_set_appearance(im_scroll_pane *pane, const im_appearance *look, uint32_t now_ms) {
    if (!pane || !look) return;
    telling t;
    tell(pane, &t);
    (void)im_scroll_view_set_palette(&pane->view, &look->palette, now_ms);
    im_scroll_view_set_reduced_motion(&pane->view, look->reduced_animation);
    im_scroll_view_set_auto_hide(&pane->view, !look->always_show_scroll_bars, now_ms);
    for (int i = 0; i < 2 && !t.ended; i++) {
        (void)im_scroll_bar_set_palette(&pane->bars[i], &look->palette, now_ms);
        im_scroll_bar_set_reduced_motion(&pane->bars[i], look->reduced_animation, now_ms);
        im_scroll_bar_set_always_show(&pane->bars[i], look->always_show_scroll_bars, now_ms);
    }
    if (survived(pane, &t)) (void)follow(pane, now_ms);
}

void im_scroll_pane_set_enabled(im_scroll_pane *pane, bool enabled, uint32_t now_ms) {
    if (!pane) return;
    telling t;
    tell(pane, &t);
    im_scroll_view_set_enabled(&pane->view, enabled, now_ms);
    if (survived(pane, &t)) (void)follow(pane, now_ms);
}

void im_scroll_pane_set_clear_track(im_scroll_pane *pane, bool clear) {
    if (!pane) return;
    for (int i = 0; i < 2; i++) im_scroll_bar_set_clear_track(&pane->bars[i], clear);
}

void im_scroll_pane_set_rtl(im_scroll_pane *pane, bool rtl, uint32_t now_ms) {
    if (!pane) return;
    telling t;
    tell(pane, &t);
    im_scroll_view_set_rtl(&pane->view, rtl);
    for (int i = 0; i < 2 && !t.ended; i++) im_scroll_bar_set_rtl(&pane->bars[i], rtl);
    if (survived(pane, &t)) (void)follow(pane, now_ms);
}

void im_scroll_pane_layout(im_scroll_pane *pane, im_rect bounds, im_fixed content_w, im_fixed content_h, im_fixed scale, uint32_t now_ms) {
    im_scroll_pane_layout_long(pane, bounds, content_w, content_h, scale, now_ms);
}

void im_scroll_pane_layout_long(im_scroll_pane *pane, im_rect bounds, im_fixed content_w, int64_t content_h, im_fixed scale, uint32_t now_ms) {
    if (!pane || scale <= 0) return;
    pane->scale = scale;
    telling t;
    tell(pane, &t);
    im_scroll_view_layout_long(&pane->view, bounds, content_w, content_h, now_ms);
    if (survived(pane, &t)) (void)follow(pane, now_ms);
}

bool im_scroll_pane_stand(im_scroll_pane *pane, int64_t y, uint32_t now_ms) {
    if (!pane) return false;
    pane->ahead[0] = pane->ahead[1] = false;
    const bool went = im_scroll_view_stand(&pane->view, y, now_ms);
    (void)follow(pane, now_ms);
    return went;
}

bool im_scroll_pane_scroll_to(im_scroll_pane *pane, im_fixed x, im_fixed y, unsigned how, uint32_t now_ms) {
    if (!pane) return false;
    pane->ahead[0] = pane->ahead[1] = false;
    const bool moved = im_scroll_view_scroll_to(&pane->view, x, y, how, now_ms);
    (void)follow(pane, now_ms);
    return moved;
}

static bool held(const im_scroll_pane *p) {
    return p->bars[0].pressed != IM_SCROLL_BAR_NOTHING || p->bars[1].pressed != IM_SCROLL_BAR_NOTHING;
}

bool im_scroll_pane_on_event(im_scroll_pane *pane, const im_input_event *ev) {
    if (!pane || !ev || !pane->view.is_enabled) return false;
    const uint32_t now = pane->now_ms = ev->timestamp_ms;
    const bool was_held = held(pane);
    bool used = false;
    telling t;
    tell(pane, &t);
    for (int i = 0; i < 2 && !t.ended && !used; i++) {
        /* A bar that holds the pointer has it alone. */
        if (was_held && !pane->bars[i].pressed) continue;
        used = im_scroll_bar_on_event(&pane->bars[i], ev, pane->scale, now);
    }
    if (!survived(pane, &t)) return true;
    im_scroll_view_drag_bar(&pane->view, dragging(pane), now);
    /* The view hears of a mouse wherever it is, so that it knows when to show its bars; a finger or a pen on a bar is not on the view. */
    const bool mouse = ev->device != IM_DEVICE_TOUCH && ev->device != IM_DEVICE_PEN;
    const bool pointer = ev->kind == IM_INPUT_POINTER_MOVE || ev->kind == IM_INPUT_POINTER_DOWN || ev->kind == IM_INPUT_POINTER_UP;
    if (!used || (mouse && pointer && !held(pane))) used = im_scroll_view_on_event(&pane->view, ev, pane->scale) || used;
    (void)follow(pane, now);
    return used;
}

bool im_scroll_pane_step(im_scroll_pane *pane, uint32_t now_ms) {
    if (!pane) return false;
    pane->now_ms = now_ms;
    bool busy = false;
    telling t;
    tell(pane, &t);
    for (int i = 0; i < 2 && !t.ended; i++) busy = im_scroll_bar_step(&pane->bars[i], now_ms) || busy;
    if (!survived(pane, &t)) return false;
    busy = im_scroll_view_step(&pane->view, now_ms) || busy;
    const bool dragged = pane->view.dragging_bar;
    if (!follow(pane, now_ms)) return false;
    busy = busy || dragged != pane->view.dragging_bar; /* whether the bars are shown is found out anew */
    /* What the view changed in the bars may have to grow, shrink or fade. */
    for (int i = 0; i < 2; i++) busy = im_engine_states_is_animating(&pane->bars[i].sm, now_ms) || busy;
    return busy;
}

bool im_scroll_pane_begin(im_scroll_pane *pane, im_surface *surface, uint32_t now_ms) {
    return pane && follow(pane, now_ms) && im_scroll_view_begin(&pane->view, surface); /* automation may have moved the view */
}

bool im_scroll_pane_end(const im_scroll_pane *pane, im_surface *surface, im_allocator alloc, bool clipped, uint32_t now_ms) {
    if (!pane || !surface) return false;
    im_scroll_view_end(&pane->view, surface, clipped, now_ms);
    bool drawn = true;
    for (int i = 0; i < 2; i++)
        if (!empty(pane->bars[i].bounds)) drawn = im_scroll_bar_draw(&pane->bars[i], surface, alloc, now_ms) && drawn;
    return drawn;
}

im_peer_result im_scroll_pane_create_peer(im_scroll_pane *pane, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!pane) return IM_PEER_ERR_INVALID;
    im_peer_result r = im_scroll_view_create_peer(&pane->view, tree, parent, out_id);
    if (r != IM_PEER_OK) return r;
    telling t;
    tell(pane, &t);
    (void)follow(pane, pane->now_ms);
    for (int i = 0; i < 2 && !t.ended && r == IM_PEER_OK; i++) r = tell_bar(pane, i, !empty(pane->bars[i].bounds));
    if (!t.ended && r != IM_PEER_OK) (void)im_peer_remove(tree, pane->view.peer_id); /* all of it or nothing */
    if (t.ended) r = IM_PEER_ERR_REMOVED;
    (void)survived(pane, &t);
    if (r != IM_PEER_OK) *out_id = IM_PEER_NONE;
    return r;
}
