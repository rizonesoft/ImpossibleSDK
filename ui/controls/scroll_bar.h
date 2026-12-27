/* Impossible UI: compiled WinUI ScrollBar control: the thin line over content that grows into a bar when the pointer nears.
   Portable. Behaviour ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/CommonStyles/ScrollBar_themeresources.xaml
   - dxaml/xcp/dxaml/lib/ScrollBar_Partial.cpp, RepeatButton_Partial.cpp, ScrollBarAutomationPeer_Partial.cpp */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "draw.h"
#include "engine.h"
#include "peer.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Source-qualified inventory identifier for ScrollBar (inventory.json). */
#define IM_SCROLL_BAR_INVENTORY_ID "classic-controls:ScrollBar"
#define IM_SCROLL_BAR_TEMPLATE_KEY "DefaultScrollBarStyle"
#define IM_SCROLL_BAR_STATES "Normal,Disabled,TouchIndicator,MouseIndicator,NoIndicator,Collapsed,Expanded," \
    "ExpandedWithoutAnimation,CollapsedWithoutAnimation"
#define IM_THEME_HIGH_CONTRAST 2

/* Minimum touch target dimension in DIPs (control contract point 5). */
#ifndef IM_TOUCH_MIN_DIP
#define IM_TOUCH_MIN_DIP 40
#endif

/* RepeatButton: how long a press waits before it goes on, and how fast it goes on. */
#define IM_SCROLL_BAR_DELAY_MS 500u
#define IM_SCROLL_BAR_INTERVAL_MS 50u
#define IM_SCROLL_BAR_LOOK_MS 500u     /* xcpcore.cpp, MIN_POINTER_REPLAY_PERIOD_IN_MS: how often it is asked what lies under a pointer that is still */

/* How the bar is shown: not at all, the line that touch shows, or the one that the mouse can use. */
typedef enum im_scroll_bar_mode {
    IM_SCROLL_BAR_NO_INDICATOR = 0,
    IM_SCROLL_BAR_TOUCH_INDICATOR,
    IM_SCROLL_BAR_MOUSE_INDICATOR
} im_scroll_bar_mode;

/* The parts of the bar, in the order in which they lie along it. */
typedef enum im_scroll_bar_part {
    IM_SCROLL_BAR_NOTHING = 0,
    IM_SCROLL_BAR_SMALL_DECREASE,
    IM_SCROLL_BAR_LARGE_DECREASE,
    IM_SCROLL_BAR_THUMB,
    IM_SCROLL_BAR_LARGE_INCREASE,
    IM_SCROLL_BAR_SMALL_INCREASE,
    IM_SCROLL_BAR_PART_COUNT
} im_scroll_bar_part;

/* A part as a screen reader sees it. */
typedef struct im_scroll_bar_child {
    struct im_scroll_bar *bar;
    im_peer_id id;
} im_scroll_bar_child;

/* Stateful ScrollBar control. It has to stay at its address while a peer is attached. */
typedef struct im_scroll_bar {
    im_engine_state sm;
    im_rect bounds;            /* in DIPs of the window */
    im_fixed scale;            /* 16.16; the thumb and its place are whole pixels at it */
    im_fixed minimum, maximum, viewport, value;
    im_fixed small_change, large_change;
    bool horizontal;
    bool is_enabled;
    bool flow_rtl;
    bool always_show;          /* the user has Windows always show scroll bars */
    bool reduced_motion;
    bool clear_track;          /* the ground of the program is seen where the track is */
    int density;               /* 0 standard, 1 compact: WinUI's compact sizes leave the bar as it is */
    im_scroll_bar_mode mode;
    bool over;
    im_scroll_bar_part hot, pressed;
    bool pressed_touch;        /* whether the held press started with touch */
    uint32_t pointer;
    im_fixed at;               /* where the pointer is along the bar */
    im_fixed at_x, at_y;       /* last pointer coordinates in DIPs for hit testing and drag rebasing */
    im_fixed drag_from, drag_value;
    uint32_t press_ms;         /* when the held button was pressed (or re-entered) */
    uint32_t next_ms;          /* when a held button goes on */
    uint32_t look_ms;          /* when it was last asked what lies under the pointer */
    void (*scrolled)(struct im_scroll_bar *ctl, im_fixed value, IM_CONTEXT void *ctx);
    im_scroll_bar_part moved_by; /* while `scrolled` runs: the button that moved the bar, pressed by a pointer or by a screen reader; nothing for the thumb and for a value that a screen reader set */
    IM_CONTEXT void *ctx;
    bool *ended;               /* set while a listener is told: whether it destroyed the bar */
    im_peer_tree *peer_tree;
    im_peer_id peer_id;
    im_scroll_bar_child children[IM_SCROLL_BAR_PART_COUNT];
} im_scroll_bar;

/* Return the compiled WinUI template key in im_templates[] ("DefaultScrollBarStyle"). */
const char *im_template_scroll_bar(void);

/* Initialize a bar from 0 to 1 that is not shown yet, as WinUI's own begins. */
void im_scroll_bar_init(im_scroll_bar *ctl, const im_palette *palette, bool horizontal);

/* Remove the automation peer and let go of the pointer. `scrolled` and a listener of the peers may do this, and free the bar. */
void im_scroll_bar_destroy(im_scroll_bar *ctl);

/* Follow the theme. Returns true when something has to be painted. */
bool im_scroll_bar_set_palette(im_scroll_bar *ctl, const im_palette *palette, uint32_t now_ms);

/* Enable or disable the bar: a disabled one takes no input. */
void im_scroll_bar_set_enabled(im_scroll_bar *ctl, bool enabled, uint32_t now_ms);

/* Show nothing, the line of touch or the bar of the mouse. A bar that is always shown does not follow this. */
void im_scroll_bar_set_mode(im_scroll_bar *ctl, im_scroll_bar_mode mode, uint32_t now_ms);

/* Follow the user's setting to always show scroll bars: always_show_scroll_bars of im_appearance. */
void im_scroll_bar_set_always_show(im_scroll_bar *ctl, bool always_show, uint32_t now_ms);

/* Honour the user's reduced animation: grow and shrink at once, after the same wait. */
void im_scroll_bar_set_reduced_motion(im_scroll_bar *ctl, bool reduced, uint32_t now_ms);

/* Paint no track under the grown bar, for a bar that lies on a ground of the program's own: thumb and arrows alone are seen, and a press beside
   the thumb still moves by a page. The program answers for how well they stand out there. A contrast theme keeps its track. */
void im_scroll_bar_set_clear_track(im_scroll_bar *ctl, bool clear);

/* 0 for standard, 1 for compact. False for any other number. */
bool im_scroll_bar_set_density(im_scroll_bar *ctl, int density);

/* Mirror the bar: a horizontal one begins at the right, and a vertical one turns its line to the left. */
void im_scroll_bar_set_rtl(im_scroll_bar *ctl, bool rtl);

/* Set the range and how much of it is seen. The value is kept inside it.
   False for a range that is upside down or negative sizes. */
bool im_scroll_bar_set_range(im_scroll_bar *ctl, im_fixed minimum, im_fixed maximum, im_fixed viewport);

/* Set how far an arrow and the track move. False for a negative distance. */
bool im_scroll_bar_set_changes(im_scroll_bar *ctl, im_fixed small_change, im_fixed large_change);

/* Set the value, kept inside the range, without calling `scrolled`. True when it changed. */
bool im_scroll_bar_set_value(im_scroll_bar *ctl, im_fixed value);

/* Place the bar at a scale (16.16). */
void im_scroll_bar_layout(im_scroll_bar *ctl, im_rect bounds, im_fixed scale);

/* Divide a place between content and its bar: over the content, which then keeps the whole place, or beside it. */
void im_scroll_bar_split(im_rect place, bool horizontal, bool beside, bool rtl, const im_palette *palette,
                         im_rect *out_content, im_rect *out_bar);

/* The place of a part, in DIPs of the window. False while it has none: a bar with nothing to scroll has no thumb. */
bool im_scroll_bar_part_rect(const im_scroll_bar *ctl, im_scroll_bar_part part, im_rect *out);

/* The place of the line that touch shows. False while there is nothing to scroll. */
bool im_scroll_bar_line_rect(const im_scroll_bar *ctl, im_rect *out);

/* What the thumb covers with ink at now_ms: a line at rest and the full bar once it has grown. */
bool im_scroll_bar_thumb_ink(const im_scroll_bar *ctl, uint32_t now_ms, im_rect *out);

/* Take a portable input event at dpi_scale (16.16). True when it was used. */
bool im_scroll_bar_on_event(im_scroll_bar *ctl, const im_input_event *ev, im_fixed dpi_scale, uint32_t now_ms);

/* True while the thumb is held. */
bool im_scroll_bar_is_dragging(const im_scroll_bar *ctl);

/* Go on to now_ms: a held button repeats. True while anything still moves, so that the caller asks for the next frame. */
bool im_scroll_bar_step(im_scroll_bar *ctl, uint32_t now_ms);

/* Paint the bar. False when an arrow could not be drawn. */
bool im_scroll_bar_draw(const im_scroll_bar *ctl, im_surface *surface, im_allocator alloc, uint32_t now_ms);

/* Press a part once, as a click on it does. Returns 1 when the value moved. */
int im_scroll_bar_activate(im_scroll_bar *ctl, im_scroll_bar_part part);

/* Create or return the automation peer: a ScrollBar with the RangeValue pattern, and under it the four buttons and the thumb.
   They are elements for a screen reader while the bar is one for the mouse. */
im_peer_result im_scroll_bar_create_peer(im_scroll_bar *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

#ifdef __cplusplus
}
#endif
