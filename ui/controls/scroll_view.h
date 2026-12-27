/* Impossible UI: compiled WinUI ScrollView control: content larger than its place, moved by wheel, touch, pen, keys and code.
   Portable. Behaviour ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/ScrollView/ScrollView.xaml, ScrollView.cpp
   - controls/dev/ScrollPresenter/ScrollPresenter.cpp, ScrollPresenterAutomationPeer.cpp */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "draw.h"
#include "engine.h"
#include "gesture.h"
#include "layer.h"
#include "peer.h"
#include "scroller.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Source-qualified inventory identifier for ScrollView (inventory.json). */
#define IM_SCROLL_VIEW_INVENTORY_ID "controls:ScrollView"
#define IM_SCROLL_VIEW_TEMPLATE_KEY "DefaultScrollViewStyle"
#define IM_SCROLL_VIEW_STATES "NoIndicator,TouchIndicator,MouseIndicator,ScrollBarsSeparatorCollapsed," \
    "ScrollBarsSeparatorCollapsedDisabled,ScrollBarsSeparatorExpanded,ScrollBarsSeparatorDisplayedWithoutAnimation," \
    "ScrollBarsSeparatorExpandedWithoutAnimation,ScrollBarsSeparatorCollapsedWithoutAnimation,ContentClipped,ContentNotClipped"
#define IM_THEME_HIGH_CONTRAST 2

/* Minimum touch target dimension in DIPs (control contract point 5). */
#ifndef IM_TOUCH_MIN_DIP
#define IM_TOUCH_MIN_DIP 40
#endif

/* ScrollView.h: s_noIndicatorCountdown, for a user whose animations are off. */
#define IM_SCROLL_VIEW_HIDE_MS 2000u

/* When a scroll bar is there: while there is more than fits, always, or never. */
typedef enum im_scroll_bar_visibility {
    IM_SCROLL_BAR_AUTO = 0,
    IM_SCROLL_BAR_VISIBLE,
    IM_SCROLL_BAR_HIDDEN
} im_scroll_bar_visibility;

/* Which scroll bars are shown right now: none, the thin panning ones or the ones a mouse can use. */
typedef enum im_scroll_indicator {
    IM_SCROLL_INDICATOR_NONE = 0,
    IM_SCROLL_INDICATOR_TOUCH,
    IM_SCROLL_INDICATOR_MOUSE
} im_scroll_indicator;

/* Stateful compiled-template ScrollView control. Set the plain fields after init; the rest through the calls below. */
typedef struct im_scroll_view {
    im_engine_state sm;
    im_scroller scroller;      /* offset, extent, viewport, zoom, snap points, anchoring and the outer view */
    im_gesture_recognizer gesture;
    im_rect bounds;            /* in DIPs of the window */
    im_fixed padding[4];       /* left, top, right, bottom around the content */
    im_fixed border;           /* thickness of the border */
    uint32_t background_argb, border_argb; /* 0: nothing, WinUI's Transparent */
    im_scroll_bar_visibility bar_visibility[2]; /* by IM_SCROLLER_X and IM_SCROLLER_Y */
    bool content_not_clipped;  /* CanContentRenderOutsideBounds */
    bool centred;              /* content smaller than its place stands in the middle */
    bool auto_hide;            /* false: the user has Windows always show scroll bars */
    bool is_enabled;
    bool flow_rtl;
    int density;               /* 0 standard, 1 compact */
    im_fixed text_scale;
    bool prefer_mouse;         /* the last pointer was a mouse or a pen */
    bool showing_mouse;
    bool pointer_inside;       /* a mouse or a pen is over the view */
    bool over_bar[2];
    bool dragging_bar;
    bool hiding;               /* the bars begin to leave IM_SCROLL_VIEW_HIDE_MS after hide_ms */
    uint32_t hide_ms;
    int64_t long_h, piece;     /* im_scroll_view_layout_long: how high all of the content is, or 0, and where the piece that `scroller` has begins */
    bool *ended;               /* set while a listener is told: whether it destroyed the view */
    im_peer_tree *peer_tree;
    im_peer_id peer_id;
} im_scroll_view;

/* Return the compiled WinUI template key in im_templates[] ("DefaultScrollViewStyle"). */
const char *im_template_scroll_view(void);

/* Initialize a ScrollView without content. It has to stay at its address while a peer is attached or a view is nested in it. */
void im_scroll_view_init(im_scroll_view *ctl, const im_palette *palette);

/* Remove the automation peer. */
void im_scroll_view_destroy(im_scroll_view *ctl);

/* Follow the theme. Returns true when something has to be painted. */
bool im_scroll_view_set_palette(im_scroll_view *ctl, const im_palette *palette, uint32_t now_ms);

/* Enable or disable the control: a disabled one takes no input. */
void im_scroll_view_set_enabled(im_scroll_view *ctl, bool enabled, uint32_t now_ms);

/* 0 for standard, 1 for compact. WinUI's compact sizes (DensityStyles/Compact.xaml) leave the view itself as it is, so this is
   for the controls in it to read. False for any other number. */
bool im_scroll_view_set_density(im_scroll_view *ctl, int density);

/* Set RTL mirroring: the content begins at the right and the offset across counts from there, as the places that are asked for in it
   do; the vertical bar stands on the left. Left goes to the left. Real WinUI means that too but goes the other way with animations
   on. Where Home and End go sideways, Home goes to the left edge, as in WinUI. */
void im_scroll_view_set_rtl(im_scroll_view *ctl, bool rtl);

/* Honour the user's reduced animation: jump to an offset, and show and hide without a fade. A movement under way ends with the
   next step. */
void im_scroll_view_set_reduced_motion(im_scroll_view *ctl, bool reduced);

/* Hide the scroll bars while they are not used (true), or always show them, as the user has set in Windows. */
void im_scroll_view_set_auto_hide(im_scroll_view *ctl, bool auto_hide, uint32_t now_ms);

/* Lay the control out in bounds for content of this size, all in DIPs. */
void im_scroll_view_layout(im_scroll_view *ctl, im_rect bounds, im_fixed content_w, im_fixed content_h, uint32_t now_ms);

/* The same for content of any height in 48.16 DIPs, also more than an im_fixed holds. The scroller then has the piece of it around where the view
   stands, and takes another one by itself: its offset, im_scroll_view_scroll_to and im_scroll_view_origin count from where that piece begins.
   Ask im_scroll_view_at, and draw from there. Home and End go there at once. It has no zoom, anchor or snap points. */
void im_scroll_view_layout_long(im_scroll_view *ctl, im_rect bounds, im_fixed content_w, int64_t content_h, uint32_t now_ms);

/* How far down the view stands, from the beginning of all of the content. */
int64_t im_scroll_view_at(const im_scroll_view *ctl);

/* How high all of the content is. */
int64_t im_scroll_view_content_h(const im_scroll_view *ctl);

/* Stand that far down at once. False when nothing had to move. */
bool im_scroll_view_stand(im_scroll_view *ctl, int64_t y, uint32_t now_ms);

/* The place in which the content is seen. */
im_rect im_scroll_view_viewport(const im_scroll_view *ctl);

/* Where the content's left upper corner is drawn, in DIPs of the window. Its zoom is ctl->scroller.zoom. */
void im_scroll_view_origin(const im_scroll_view *ctl, im_fixed *out_x, im_fixed *out_y);

/* The place of a scroll bar, over the content, or an empty rectangle while it has none. */
im_rect im_scroll_view_bar_rect(const im_scroll_view *ctl, int axis);

/* Which scroll bars are shown at now_ms. */
im_scroll_indicator im_scroll_view_indicator(const im_scroll_view *ctl, uint32_t now_ms);

/* The pointer came over a scroll bar or left it. */
void im_scroll_view_over_bar(im_scroll_view *ctl, int axis, bool over, uint32_t now_ms);

/* The mouse took hold of a scroll bar or let go: until then the bars stay. */
void im_scroll_view_drag_bar(im_scroll_view *ctl, bool dragging, uint32_t now_ms);

/* Take a portable input event at dpi_scale (16.16). True when it was used; a key that moved nothing is left for the outer view. */
bool im_scroll_view_on_event(im_scroll_view *ctl, const im_input_event *ev, im_fixed dpi_scale);

/* Go to an offset. `how` takes IM_SCROLLER_ANIMATE and IM_SCROLLER_PAST_POINTS. False when nothing had to move. */
bool im_scroll_view_scroll_to(im_scroll_view *ctl, im_fixed x, im_fixed y, unsigned how, uint32_t now_ms);

/* Go on by a distance, with `how` as in im_scroll_view_scroll_to. False when nothing had to move. */
bool im_scroll_view_scroll_by(im_scroll_view *ctl, im_fixed dx, im_fixed dy, unsigned how, uint32_t now_ms);

/* Zoom around a point of the viewport, which stays where it is as far as the edges allow. False when nothing had to change. */
bool im_scroll_view_zoom_to(im_scroll_view *ctl, im_fixed zoom, im_fixed x, im_fixed y, bool animate, uint32_t now_ms);

/* Bring a rectangle of the content into view, here and in every outer view. NULL options move as little as needed, animated. */
bool im_scroll_view_bring_into_view(im_scroll_view *ctl, im_rect target, const im_scroller_view_options *options, uint32_t now_ms);

/* Go on to now_ms. True while anything still moves or fades, so that the caller asks for the next frame. */
bool im_scroll_view_step(im_scroll_view *ctl, uint32_t now_ms);

/* Paint what is behind the content, and clip the surface to the viewport. Then draw the content from im_scroll_view_origin and
   call im_scroll_view_end, whatever this returned. False when the surface has no layers to clip with. */
bool im_scroll_view_begin(const im_scroll_view *ctl, im_surface *surface);

/* Take the clip away again and paint what stands over the content. `clipped` is what im_scroll_view_begin returned. */
void im_scroll_view_end(const im_scroll_view *ctl, im_surface *surface, bool clipped, uint32_t now_ms);

/* Create or return the automation peer: a Pane with the Scroll pattern. */
im_peer_result im_scroll_view_create_peer(im_scroll_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

/* Go on by one page, as a client of automation does. Returns 1 when the view moved. */
int im_scroll_view_activate(im_scroll_view *ctl);

#ifdef __cplusplus
}
#endif
