/* What the navigation view shares between its behaviour (controls/navigation_view.c), its picture (navigation_view_paint.c) and its automation
   peers (navigation_view_peer.c). Portable. */
#pragma once
#include "controls/navigation_view.h"

#ifdef __cplusplus
extern "C" {
#endif

/* What is inside an entry stands this much further in, in units (NavigationViewItem.cpp: c_itemIndentation). */
#define IM_NAV_INDENT 31

/* What stands in one entry, in DIPs from the corner of the view, not mirrored; what is absent is empty. */
typedef struct im_nav_item_parts {
    im_rect row, plate, mark, icon, text, chevron, badge;
} im_nav_item_parts;

/* Whether the pane is at the top. */
static inline bool im_nav_top(const im_navigation_view *ctl) { return ctl->pane == IM_NAV_PANE_TOP; }

/* Whether a pane that is closed already still slides out of the view, with all that was in it. */
static inline bool im_nav_leaving(const im_navigation_view *ctl) {
    return ctl->moving.on && ctl->moving.ms && !ctl->open && ctl->display == IM_NAV_MINIMAL && !im_nav_top(ctl) && ctl->pane_shown;
}

/* Whether the pane is there but closed, and shows only pictures. */
static inline bool im_nav_narrow(const im_navigation_view *ctl) { return !im_nav_top(ctl) && !ctl->open && !im_nav_leaving(ctl); }

/* Whether an open pane lies over the page. */
static inline bool im_nav_over(const im_navigation_view *ctl) { return !im_nav_top(ctl) && ctl->open && ctl->display != IM_NAV_EXPANDED; }

/* Whether anything of the pane is there. */
static inline bool im_nav_pane_seen(const im_navigation_view *ctl) { return ctl->pane_shown && (im_nav_top(ctl) || ctl->open || ctl->display != IM_NAV_MINIMAL); }

/* Whether an entry has others inside. */
static inline bool im_nav_parent(const im_navigation_view *ctl, int32_t i) { return ctl->items[i].end > i + 1; }

/* Whether one entry is inside another, at any depth. */
static inline bool im_nav_inside(const im_navigation_view *ctl, int32_t i, int32_t of) { return i > of && i < ctl->items[of].end; }

/* From the corner of the view, not mirrored, to DIPs of the window. */
im_rect im_nav_shown(const im_navigation_view *ctl, im_rect r);

/* The entry with a number, or -1. */
int32_t im_nav_find(const im_navigation_view *ctl, uint32_t id);

/* The outermost entry that an entry belongs to. */
int32_t im_nav_root(const im_navigation_view *ctl, int32_t i);

/* The list and the row where an entry is shown. False when it is not. */
bool im_nav_where(const im_navigation_view *ctl, int32_t i, int *list, int32_t *row);

/* What stands in a row of a list, scrolled to where it is now. */
im_nav_item_parts im_nav_row_parts(const im_navigation_view *ctl, int list, int32_t row);

/* The rows of a list that are in view. False when there are none. */
bool im_nav_rows_seen(const im_navigation_view *ctl, int list, int32_t *first, int32_t *last);

/* The same, and also in a pane that is on its way out and that nothing can touch any more. */
bool im_nav_rows_drawn(const im_navigation_view *ctl, int list, int32_t *first, int32_t *last);

/* How far a list is scrolled, in DIPs. */
int64_t im_nav_offset(const im_navigation_view *ctl, int list);

/* How wide the pane is when it is open, in DIPs. */
im_fixed im_nav_open_width(const im_navigation_view *ctl);

/* How much of an open or closed pane is seen at a time, in DIPs. */
im_fixed im_nav_pane_width(const im_navigation_view *ctl, uint32_t now_ms);

/* How far a pane over the page stands from its place while it moves, in DIPs. */
im_fixed im_nav_pane_shift(const im_navigation_view *ctl, uint32_t now_ms);

/* The same for the page beside the pane. */
im_fixed im_nav_page_shift(const im_navigation_view *ctl, uint32_t now_ms);

/* Where one of the two marks of the chosen entry is now, the one that goes or the one that comes, in DIPs from the corner of the view, scrolled
   and not mirrored, with where it is at rest and the plate of its entry that it does not leave. False when it is not seen in the list. */
typedef struct im_nav_mark { im_rect at, rest, plate; im_fixed opacity; } im_nav_mark;

/* It for one list, and for the mark that leaves or the one that comes. */
bool im_nav_mark_at(const im_navigation_view *ctl, int list, bool leaves, uint32_t now_ms, im_nav_mark *out);

/* Scroll a list so far that an entry of it is in view. False when a listener of the peers has ended the view. */
bool im_nav_bring(im_navigation_view *ctl, int32_t i, uint32_t now_ms);

/* Whether a list is on its way. */
bool im_nav_scrolls(const im_navigation_view *ctl);

/* What the view says by itself. */
const char *im_nav_word(const im_navigation_view *ctl, im_nav_word_id word);

/* Whether a part of the view can have the focus. */
bool im_nav_part_on(const im_navigation_view *ctl, im_nav_part part);

/* The style of the text of the view, in units. */
void im_nav_text_style(const im_navigation_view *ctl, bool semibold, im_para_run *run, im_para_style *style, const char *text);

/* Watch whether a listener ends the view: begin before it is told, and ask im_nav_lives after it. */
typedef struct im_nav_watch { bool ended, *outer; } im_nav_watch;

/* From here on a view that ends says so. */
void im_nav_watch_begin(im_navigation_view *ctl, im_nav_watch *w);

/* The end of the watch. False when the view has ended, and nothing of it may be touched. */
bool im_nav_lives(im_navigation_view *ctl, im_nav_watch *w);

/* What a client asks of the peer of the view. */
extern const im_peer_pattern_ops im_nav_view_ops;

/* The flags of a peer that is on or off, and that can have the focus or can not. */
uint32_t im_nav_peer_flags(bool on, bool focusable);

/* For on_removed of every peer of the view. */
void im_nav_peer_gone(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx);

/* Whether anybody can read the view. */
bool im_nav_has_peer(const im_navigation_view *ctl);

/* Bring the peers up to the view. False when somebody who heard of it has ended the view. */
bool im_nav_sync(im_navigation_view *ctl);

/* Say what was chosen. False when somebody who heard of it has ended the view. */
bool im_nav_say_chosen(im_navigation_view *ctl, uint32_t id, uint32_t before);

/* The same for an entry that opened or closed; nothing when it is not so any more. */
bool im_nav_say_expanded(im_navigation_view *ctl, uint32_t id, bool expanded);

/* The row was `were` entries of `was`, and those that are gone leave their peers. False when somebody who heard of it has ended the view. */
bool im_nav_forget_peers(im_navigation_view *ctl, im_nav_item *was, int32_t were);

/* Let go of all peers. */
void im_nav_leave_peers(im_navigation_view *ctl);

#ifdef __cplusplus
}
#endif
