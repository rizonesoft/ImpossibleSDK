/* Impossible UI: where a scroll view stands and how it moves: offset, extent, viewport, zoom, snapping, anchoring,
   bringing into view and chaining. Portable.
   Behaviour ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/ScrollPresenter/ScrollPresenter.cpp, ScrollPresenterAnchoring.cpp, SnapPoint.cpp
   - controls/dev/ScrollView/ScrollView.cpp */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "draw.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Sentinel matching IM_FIXED_AUTO of the tree, for "as little as needed" and "no anchoring". */
#ifndef IM_FIXED_AUTO
#define IM_FIXED_AUTO ((im_fixed)INT32_MIN)
#endif

/* The two directions, as indices of im_scroller.axis. */
#define IM_SCROLLER_X 0
#define IM_SCROLLER_Y 1

/* ScrollPresenter's first limits of zoom, 0.1 and 10 (ScrollPresenter.h). */
#define IM_SCROLLER_MIN_ZOOM ((im_fixed)6554)
#define IM_SCROLLER_MAX_ZOOM ((im_fixed)(10 * IM_ONE))

/* What Windows' compositor does and no source says, measured on real WinUI (reference/scroll_trace.json): the way of one notch
   of the wheel and its time, a quarter of a sine that starts again from where the view is with each notch; the zoom of one
   notch with Ctrl; and the curve of a move to an offset. */
#define IM_SCROLLER_WHEEL_NOTCH ((im_fixed)(48 * IM_ONE))
#define IM_SCROLLER_TURN_MS 250u
#define IM_SCROLLER_WHEEL_ZOOM ((im_fixed)6554)
#define IM_SCROLLER_GLIDE_X1 ((im_fixed)26870)
#define IM_SCROLLER_GLIDE_Y1 ((im_fixed)34079)
#define IM_SCROLLER_GLIDE_X2 ((im_fixed)0)
#define IM_SCROLLER_GLIDE_Y2 ((im_fixed)61604)

/* The same for WinUI's older ScrollViewer, which CalendarView has inside: how its ChangeView goes to an offset, measured on real
   WinUI (reference/calendar_trace.json). 1.35 ms for each unit of way, and never less than 180. A throw loses 2,260 units a second in each second,
   and it goes to a snap point where that changes its way by three eighths at most: with these all 79 recorded throws end where the real ones did. */
#define IM_SCROLLER_CHANGE_X1 ((im_fixed)6554)
#define IM_SCROLLER_CHANGE_Y1 ((im_fixed)32768)
#define IM_SCROLLER_CHANGE_X2 ((im_fixed)13107)
#define IM_SCROLLER_CHANGE_Y2 ((im_fixed)65536)
#define IM_SCROLLER_CHANGE_MIN_MS 180u
#define IM_SCROLLER_CHANGE_BRAKE ((im_fixed)(2260 * IM_ONE))
#define IM_SCROLLER_CHANGE_REACH ((im_fixed)(IM_ONE * 3 / 8))

/* What happens at the end of the content: the outer view goes on, always or never. */
typedef enum im_scroller_chain {
    IM_SCROLLER_CHAIN_AUTO = 0,
    IM_SCROLLER_CHAIN_ALWAYS,
    IM_SCROLLER_CHAIN_NEVER
} im_scroller_chain;

/* How a program asks for an offset: WinUI's ScrollingScrollOptions. Without either it jumps, to a snap point where there are some. */
enum {
    IM_SCROLLER_ANIMATE = 1u,     /* move there */
    IM_SCROLLER_PAST_POINTS = 2u  /* stand still at that very offset (ScrollingSnapPointsMode.Ignore) */
};

/* Where a snap point stands in the viewport. */
typedef enum im_scroller_align {
    IM_SCROLLER_ALIGN_NEAR = 0,
    IM_SCROLLER_ALIGN_CENTER,
    IM_SCROLLER_ALIGN_FAR
} im_scroller_align;

/* The snap points of one direction, in units of the content without zoom: single values in rising order, or
   first + k * interval from start to end when interval is above 0. The caller keeps `values` alive. They are mandatory, or with
   `reach` above 0 optional: then only a throw with a brake ends at one, where that makes its way longer or shorter by no more than
   this part of it, IM_ONE being all. */
typedef struct im_scroller_snap {
    const im_fixed *values;
    size_t count;
    im_fixed first, interval, start, end;
    im_scroller_align align;
    im_fixed reach;
} im_scroller_snap;

/* How one direction moves right now. */
typedef enum im_scroller_motion {
    IM_SCROLLER_REST = 0,
    IM_SCROLLER_GLIDE, /* to an offset in a fixed time: ScrollTo, ScrollBy, Home, End, into view */
    IM_SCROLLER_DECAY, /* a velocity that dies away: arrows and pages */
    IM_SCROLLER_FLING, /* the same for a finger that let go, which goes on for longer */
    IM_SCROLLER_SETTLE, /* drawn to a snap point */
    IM_SCROLLER_BACK,  /* drawn back to the edge that it went beyond */
    IM_SCROLLER_TURN,  /* the wheel */
    IM_SCROLLER_CHANGE, /* to an offset as the older ScrollViewer goes there */
    IM_SCROLLER_BRAKE  /* a throw that slows evenly, as in the older ScrollViewer */
} im_scroller_motion;

/* One direction. Read offset, extent and viewport; change them through the calls below. */
typedef struct im_scroller_axis {
    im_fixed offset;       /* of the zoomed content, 0 to im_scroller_max; a finger and a throw go beyond, and it comes back */
    im_fixed extent;       /* of the content without zoom */
    im_fixed viewport;
    im_fixed anchor_ratio; /* 0 to IM_ONE, or IM_FIXED_AUTO for no anchoring */
    im_scroller_chain chain;
    im_scroller_snap snap;
    bool enabled;          /* the user can move it */
    im_scroller_motion motion;
    im_fixed from, to;
    im_fixed whole;        /* the way that a velocity would go if nothing stopped it */
    uint32_t start_ms, duration_ms;
    int64_t pull;          /* the second part of what draws it to its place, in 16.16 units a second */
    int64_t wheel_rest;    /* what the wheel turned and no step has used yet */
    im_fixed left_point;   /* the snap point that the wheel set out from, or IM_FIXED_AUTO */
} im_scroller_axis;

/* The state of one scroll view. Nested views are linked by `outer`. */
typedef struct im_scroller {
    im_scroller_axis axis[2];
    im_fixed zoom, min_zoom, max_zoom;
    bool enabled;          /* false: the user moves it in no direction, and what an inner view leaves over goes past it */
    bool zoom_enabled;
    bool rtl;              /* The content begins at the right: offsets, places in it and snap points count from there. Wheel, finger,
                              Left and Right, and points of the viewport stay as they are on the screen; Home goes to the left edge */
    bool reduced_motion;   /* jump instead of moving; what is under way ends with the next step */
    bool rails;            /* a finger that sets out straight stays straight */
    im_fixed notch;        /* the way of one notch of the wheel as a part of the viewport, IM_ONE being all of it, or 0 for
                              IM_SCROLLER_WHEEL_NOTCH. The older ScrollViewer has 0.15 */
    im_fixed brake;        /* the velocity that a throw loses in a second, in units a second, or 0 for one that dies away. The older
                              ScrollViewer has IM_SCROLLER_CHANGE_BRAKE */
    struct im_scroller *outer;
    im_fixed outer_x, outer_y; /* where this viewport begins in the content of `outer`, as that one counts, without its zoom */
    /* The finger. */
    bool dragging;
    int rail;              /* the direction it is held to, or -1 */
    bool set_out;          /* it has moved */
    /* The zoom that is under way. */
    bool zooming, zoom_turned; /* by the wheel */
    im_fixed zoom_from, zoom_to, zoom_x, zoom_y;
    im_fixed zoom_offset_x, zoom_offset_y;
    uint32_t zoom_start_ms, zoom_duration_ms;
} im_scroller;

/* Keys that a scroll view takes. */
typedef enum im_scroller_key {
    IM_SCROLLER_UP = 0,
    IM_SCROLLER_DOWN,
    IM_SCROLLER_LEFT,
    IM_SCROLLER_RIGHT,
    IM_SCROLLER_PAGE_UP,
    IM_SCROLLER_PAGE_DOWN,
    IM_SCROLLER_HOME,
    IM_SCROLLER_END
} im_scroller_key;

/* How an element is brought into view: WinUI's BringIntoViewOptions. IM_FIXED_AUTO as a ratio moves as little as needed. */
typedef struct im_scroller_view_options {
    im_fixed ratio_x, ratio_y;   /* where it goes: 0 near edge, IM_ONE far edge */
    im_fixed offset_x, offset_y; /* added to that place */
    bool animate;
    bool snap;
} im_scroller_view_options;

/* A place to keep still while the content changes: its near and far edge in the content without zoom. */
typedef struct im_scroller_anchor {
    im_fixed near_x, near_y, far_x, far_y;
} im_scroller_anchor;

/* Start at the near corner with zoom 1, both directions enabled and no content. */
void im_scroller_init(im_scroller *s);

/* The largest offset of a direction. */
im_fixed im_scroller_max(const im_scroller *s, int axis);

/* Where the left or upper edge of the content is drawn in the viewport: at the edge that it begins at, moved by the offset, or in
   the middle where it is smaller and `centred`. */
im_fixed im_scroller_place(const im_scroller *s, int axis, bool centred);

/* Give the viewport and the content without zoom a new size. A view that was at the far edge stays there where its anchor ratio
   is IM_ONE; every other offset is only kept in range. */
void im_scroller_resize(im_scroller *s, im_fixed viewport_w, im_fixed viewport_h, im_fixed extent_w, im_fixed extent_h);

/* The content is counted from another place in one direction, `by` further back: its offset, and what is under way, move with it.
   For content that is longer than a fixed-point number can say, of which the view holds a piece. Call im_scroller_resize after it. */
void im_scroller_rebase(im_scroller *s, int axis, im_fixed by);

/* Put the snap points of a direction in force. NULL takes them away. */
void im_scroller_set_snap(im_scroller *s, int axis, const im_scroller_snap *snap);

/* Where an offset comes to rest among the snap points: the nearer one, and the one before at the same distance. */
im_fixed im_scroller_snapped(const im_scroller *s, int axis, im_fixed offset);

/* Go to an offset, `how` being the sum of the IM_SCROLLER_ANIMATE and IM_SCROLLER_PAST_POINTS wanted. False when nothing had to move. */
bool im_scroller_to(im_scroller *s, im_fixed x, im_fixed y, unsigned how, uint32_t now_ms);

/* Go on by a distance from where the view is, or from where it is going. False when nothing had to move. */
bool im_scroller_by(im_scroller *s, im_fixed dx, im_fixed dy, unsigned how, uint32_t now_ms);

/* Go to an offset as an arrow or the track of a scroll bar takes the view there: with a velocity that dies away, and to a snap point
   where there are some. False when nothing had to move or the user may not move it. */
bool im_scroller_push(im_scroller *s, int axis, im_fixed to, uint32_t now_ms);

/* Go to an offset of one direction as ChangeView of the older ScrollViewer does. False when nothing had to move. */
bool im_scroller_change(im_scroller *s, int axis, im_fixed to, uint32_t now_ms);

/* The content is counted from another place, `by` units before the one until now: what is seen and what is under way stay as they
   are, with other numbers. Follow with im_scroller_resize when the length is another too. */
void im_scroller_recount(im_scroller *s, int axis, im_fixed by);

/* Zoom so that the content under (x, y) of the viewport stays there, as far as the edges let it. */
bool im_scroller_zoom(im_scroller *s, im_fixed zoom, im_fixed x, im_fixed y, bool animate, uint32_t now_ms);

/* Take a key. False when it moved nothing, so that the outer view gets it. */
bool im_scroller_take_key(im_scroller *s, im_scroller_key key, uint32_t now_ms);

/* Take a turn of the wheel at (x, y) of the viewport, 120 to a notch, dy above 0 turned away from the user. Ctrl zooms; Shift
   changes nothing, as in WinUI. A part of a notch, which is how Windows hands on a touchpad, moves as a notch does. What this
   view cannot use goes to the outer one as its chain says. False when no view moved. */
bool im_scroller_take_wheel(im_scroller *s, int32_t dx, int32_t dy, bool ctrl, im_fixed x, im_fixed y, uint32_t now_ms);

/* A finger is set down and has not moved yet: what is under way stops where it is, beyond the edge too. */
void im_scroller_hold(im_scroller *s, uint32_t now_ms);

/* It is lifted again without having moved: a view that stands beyond its edge goes back. */
void im_scroller_let_go(im_scroller *s, uint32_t now_ms);

/* A finger begins to drag: a movement that was under way ends here. */
void im_scroller_drag_start(im_scroller *s, uint32_t now_ms);

/* The finger moved by a distance. False when the view stands still. */
bool im_scroller_drag(im_scroller *s, im_fixed dx, im_fixed dy);

/* The finger lets go with a velocity in units a second, and the view goes on by itself. */
void im_scroller_drag_end(im_scroller *s, im_fixed velocity_x, im_fixed velocity_y, uint32_t now_ms);

/* Bring a rectangle of the content without zoom into this view, and what is then seen of it into every outer one.
   False when nothing had to move. */
bool im_scroller_into_view(im_scroller *s, im_rect target, const im_scroller_view_options *options, uint32_t now_ms);

/* What is seen of a rectangle of the content, in the coordinates of the viewport, once every movement has ended. */
im_rect im_scroller_seen(const im_scroller *s, im_rect target);

/* Of `count` places, the one to keep still: the closest to the anchor point. -1 when there is none, when no direction is
   anchored or while the view moves. */
int im_scroller_pick_anchor(const im_scroller *s, const im_scroller_anchor *places, size_t count);

/* The content changed and the picked place went from `before` to `after`: move the offset with it. */
void im_scroller_keep_anchor(im_scroller *s, const im_scroller_anchor *before, const im_scroller_anchor *after);

/* Go on to now_ms. True while anything still moves, so that the caller asks for the next frame. */
bool im_scroller_step(im_scroller *s, uint32_t now_ms);

/* Stand still where the view is. */
void im_scroller_stop(im_scroller *s);

#ifdef __cplusplus
}
#endif
