/* A board larger than its place: what a ScrollView shows of it at an offset and a zoom. */
#include "ui/controls/scroll_view.h"

#define FRAME (12 * IM_ONE)

static im_fixed times(im_fixed value, im_fixed by) {
    return (im_fixed)(((int64_t)value * by + IM_ONE / 2) / IM_ONE);
}

static im_rect scaled(im_rect r, im_fixed by) {
    return (im_rect){times(r.left, by), times(r.top, by), times(r.right, by), times(r.bottom, by)};
}

static bool known(const char *state) {
    for (const char *name = IM_SCROLL_VIEW_STATES; *name;) {
        const char *want = state;
        while (*want && *want == *name) ++want, ++name;
        if (!*want && (*name == ',' || !*name)) return true;
        while (*name && *name++ != ',') {}
    }
    return false;
}

static bool is(const char *a, const char *b) {
    while (*a && *a == *b) ++a, ++b;
    return *a == *b;
}

bool gallery_page_scroll_view(im_surface *s, im_rect bounds, im_fixed width, im_fixed height, const im_fixed view[3], uint32_t frame_argb,
                              uint32_t board_argb, const char *state, bool rtl, bool (*inspect)(im_scroll_view *)) {
    static im_scroll_view ctl;
    if (!s || !view || !state || width <= 0 || height <= 0) return false;
    im_scroll_view_init(&ctl, &s->palette);
    im_scroll_view_set_rtl(&ctl, rtl);
    im_scroll_view_set_reduced_motion(&ctl, true);
    ctl.content_not_clipped = is(state, "ContentNotClipped");
    ctl.bar_visibility[IM_SCROLLER_X] = ctl.bar_visibility[IM_SCROLLER_Y] = IM_SCROLL_BAR_HIDDEN;
    im_scroll_view_layout(&ctl, bounds, width, height, 0u);
    (void)im_scroll_view_zoom_to(&ctl, view[2], 0, 0, false, 0u);
    (void)im_scroll_view_scroll_to(&ctl, view[0], view[1], 0u, 0u);
    if (!known(state)) {
        im_scroll_view_destroy(&ctl);
        return false;
    }
    (void)im_engine_states_go_to(&ctl.sm, state, 0u); /* false also where the view already is */
    im_fixed x, y;
    im_scroll_view_origin(&ctl, &x, &y);
    const bool clipped = im_scroll_view_begin(&ctl, s);
    if (clipped == ctl.content_not_clipped) {
        im_scroll_view_destroy(&ctl);
        return false;
    }
    const im_fixed zoom = ctl.scroller.zoom, edge = times(FRAME, zoom);
    const im_rect board = {x, y, x + times(width, zoom), y + times(height, zoom)};
    im_fill_argb(s, scaled(board, s->scale), (im_radii){0}, frame_argb);
    im_fill_argb(s, scaled((im_rect){board.left + edge, board.top + edge, board.right - edge, board.bottom - edge}, s->scale), (im_radii){0}, board_argb);
    im_scroll_view_end(&ctl, s, clipped, 1000u);
    const bool ok = !inspect || inspect(&ctl);
    im_scroll_view_destroy(&ctl);
    return ok;
}
