/* What the calendar view shares between its behaviour (controls/calendar_view.c), its picture (calendar_view_paint.c) and its automation
   peers (calendar_view_peer.c). Portable. */
#pragma once
#include "controls/calendar_view.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The names of the parts of the three zooms in the compiled template. */
typedef struct im_calendar_view_parts {
    const char *state, *layer, *transform;
} im_calendar_view_parts;
extern const im_calendar_view_parts im_calendar_view_zooms[3];

/* What the items of a zoom are counted with. */
im_calendar_items im_calendar_view_items(const im_calendar_view *ctl, im_calendar_zoom zoom);

/* Where things stand, in DIPs of the window, already mirrored: here everything under the line. */
im_rect im_calendar_view_under(const im_calendar_view *ctl);

/* The place that the items of a zoom scroll in. */
im_rect im_calendar_view_viewport(const im_calendar_view *ctl, im_calendar_zoom zoom);

/* The name of a column. */
im_rect im_calendar_view_weekday_rect(const im_calendar_view *ctl, int column);

/* An item, wherever it is scrolled to. */
im_rect im_calendar_view_item_rect(const im_calendar_view *ctl, im_calendar_zoom zoom, int32_t item);

/* The items in view. False when there are none. */
bool im_calendar_view_seen(const im_calendar_view *ctl, im_calendar_zoom zoom, int32_t *first, int32_t *last);

/* The row and the column that an item stands in, from the first row of the limits. */
int32_t im_calendar_view_row(const im_calendar_view *ctl, im_calendar_zoom zoom, int32_t item, int32_t *column);

/* Whether nobody can choose a day. */
bool im_calendar_view_day_blocked(const im_calendar_view *ctl, int32_t day);

/* Whether a day is chosen. */
bool im_calendar_view_day_chosen(const im_calendar_view *ctl, int32_t day);

/* The days that would be chosen now: up to the pointer or the focus while the second end of a range is open. */
bool im_calendar_view_preview(const im_calendar_view *ctl, im_calendar_run *days);

/* True while a finger moves the view, when no item has the colour of another page. */
bool im_calendar_view_by_finger(const im_calendar_view *ctl);

/* What becomes of one day. */
typedef enum im_calendar_view_way {
    IM_CALENDAR_WAY_CLICK = 0, /* as the selection has it */
    IM_CALENDAR_WAY_ONLY,      /* that day and no other */
    IM_CALENDAR_WAY_ADD,
    IM_CALENDAR_WAY_REMOVE
} im_calendar_view_way;
/* Choose, add or take away one day, as a click does, with everything that follows. False when it is refused. */
bool im_calendar_view_take_day(im_calendar_view *ctl, int32_t day, im_calendar_view_way way, uint32_t now_ms);

/* Use a part, or a month or a year, as a click does. False when it is off. */
bool im_calendar_view_use(im_calendar_view *ctl, im_calendar_part part, int32_t item, bool by_key, uint32_t now_ms);

/* What the peer of the view itself does. */
extern const im_peer_pattern_ops im_calendar_view_peer_ops;
/* A tree let a peer of the view go. */
void im_calendar_view_peer_removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx);

/* Whether anybody can read the view. */
bool im_calendar_view_has_peer(const im_calendar_view *ctl);

/* The state of the view as its peers tell it. */
uint32_t im_calendar_view_peer_flags(const im_calendar_view *ctl);

/* Bring the peers up to the view. False when somebody who heard of it has ended the view. */
bool im_calendar_view_sync(im_calendar_view *ctl);

/* Say the text of the header, which has changed. False when somebody who heard of it has ended the view. */
bool im_calendar_view_say_page(im_calendar_view *ctl);

/* Say what was chosen or taken away. False when somebody who heard of it has ended the view. */
bool im_calendar_view_say_chosen(im_calendar_view *ctl, const im_calendar_event *event);

/* Say which day can not be chosen. False when somebody who heard of it has ended the view. */
bool im_calendar_view_say_blocked(im_calendar_view *ctl, int32_t day);

/* Take the peers of the view out of the tree. */
void im_calendar_view_leave_peers(im_calendar_view *ctl);

/* The height of a line of the header or of the names of the weekdays: a TextBlock of WinUI takes it from the font's hhea table. */
im_fixed im_calendar_view_heading_line(const im_font *font, im_fixed size);

/* Listen for the end of the view while others are told: begin before, and look at the answer after. */
typedef struct im_calendar_view_watch {
    bool ended;
    bool *outer;
} im_calendar_view_watch;

/* A listener is about to be told. */
static inline void im_calendar_view_watch_begin(im_calendar_view *ctl, im_calendar_view_watch *w) {
    w->ended = false;
    w->outer = ctl->ended;
    ctl->ended = &w->ended;
}

/* The listener has returned. False when it ended the view, of which nothing may be touched then. */
static inline bool im_calendar_view_watch_end(im_calendar_view *ctl, im_calendar_view_watch *w) {
    if (w->ended) {
        if (w->outer) *w->outer = true;
        return false;
    }
    ctl->ended = w->outer;
    return true;
}

#ifdef __cplusplus
}
#endif
