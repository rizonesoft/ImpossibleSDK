/* Impossible UI: a scroll view with its two scroll bars, which show the same offset and follow the user's settings. Portable. */
#pragma once
#include "controls/scroll_bar.h"
#include "controls/scroll_view.h"
#include "theme.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Read the parts; change them through the calls below, and what those have no call for (snap points, padding, the outer view, which
   directions the user may move) in `view`. It has to stay at its address while a peer is attached. */
typedef struct im_scroll_pane {
    im_scroll_view view;
    im_scroll_bar bars[2];     /* IM_SCROLLER_X and IM_SCROLLER_Y */
    im_fixed scale;
    uint32_t now_ms;           /* the time of the call that is under way */
    bool ahead[2];             /* an arrow or the track moved the bar, and the content is on its way there */
    bool *ended;               /* set while a listener is told: whether it destroyed the pane */
} im_scroll_pane;

/* Begin without content. */
void im_scroll_pane_init(im_scroll_pane *pane, const im_palette *palette);

/* Remove the automation peers and let go of the pointer. A listener of the peers may do this, and free the pane. */
void im_scroll_pane_destroy(im_scroll_pane *pane);

/* Follow the user: the theme, reduced animation and whether Windows always shows scroll bars. Call it with im_appearance_read's or
   im_host_appearance's answer at the start and after every change of it. */
void im_scroll_pane_set_appearance(im_scroll_pane *pane, const im_appearance *look, uint32_t now_ms);

/* Enable or disable it: a disabled one takes no input. */
void im_scroll_pane_set_enabled(im_scroll_pane *pane, bool enabled, uint32_t now_ms);

/* Paint no track under the bars, for a pane on a ground of the program's own, as im_scroll_bar_set_clear_track. */
void im_scroll_pane_set_clear_track(im_scroll_pane *pane, bool clear);

/* Mirror it: the content begins at the right, and the bar that goes down stands on the left. */
void im_scroll_pane_set_rtl(im_scroll_pane *pane, bool rtl, uint32_t now_ms);

/* Lay it out in bounds for content of this size, all in DIPs, at a scale (16.16). The bars lie over the content. */
void im_scroll_pane_layout(im_scroll_pane *pane, im_rect bounds, im_fixed content_w, im_fixed content_h, im_fixed scale, uint32_t now_ms);

/* The same for content of any height, as im_scroll_view_layout_long: the bar shows where the view stands in all of it. */
void im_scroll_pane_layout_long(im_scroll_pane *pane, im_rect bounds, im_fixed content_w, int64_t content_h, im_fixed scale, uint32_t now_ms);

/* Stand that far down in all of the content at once. False when nothing had to move. */
bool im_scroll_pane_stand(im_scroll_pane *pane, int64_t y, uint32_t now_ms);

/* Go to an offset, with `how` as in im_scroll_view_scroll_to. False when nothing had to move. */
bool im_scroll_pane_scroll_to(im_scroll_pane *pane, im_fixed x, im_fixed y, unsigned how, uint32_t now_ms);

/* Take a portable input event at the scale of the layout: pointer, wheel and keys. True when it was used. */
bool im_scroll_pane_on_event(im_scroll_pane *pane, const im_input_event *ev);

/* Go on to now_ms. True while anything still moves, so that the caller asks for the next frame. Call it after each event as well. */
bool im_scroll_pane_step(im_scroll_pane *pane, uint32_t now_ms);

/* Paint what is behind the content, and clip the surface to the viewport. Then draw the content from im_scroll_view_origin(&pane->view)
   and call im_scroll_pane_end, whatever this returned. */
bool im_scroll_pane_begin(im_scroll_pane *pane, im_surface *surface, uint32_t now_ms);

/* Take the clip away again and paint the bars. `clipped` is what im_scroll_pane_begin returned. False when an arrow could not be drawn. */
bool im_scroll_pane_end(const im_scroll_pane *pane, im_surface *surface, im_allocator alloc, bool clipped, uint32_t now_ms);

/* Create or return the automation peer: the Pane of the view, and under it a ScrollBar for each bar that there is. */
im_peer_result im_scroll_pane_create_peer(im_scroll_pane *pane, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

#ifdef __cplusplus
}
#endif
