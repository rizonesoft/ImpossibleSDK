/* What the navigation view shares between its behaviour (controls/navigation_view.c), its picture (navigation_view_paint.c) and its automation
   peers (navigation_view_peer.c). Portable. */
#pragma once
#include "controls/navigation_view.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Fixed sizes of the template, in units (NavigationView_themeresources.xaml). */
#define IM_NAV_ROW 40          /* an entry of the pane with its margins, and a header */
#define IM_NAV_ROW_TOP 36      /* an entry of a flyout under a pane at the top */
#define IM_NAV_RULE 8          /* a separator */
#define IM_NAV_BAR 48          /* a pane at the top */
#define IM_NAV_INDENT 31       /* what is inside an entry stands this much further in */

/* What stands in one entry, in DIPs from the corner of the view, not mirrored; what is absent is empty. */
typedef struct im_nav_item_parts {
    im_rect row, plate, mark, icon, text, chevron, badge;
} im_nav_item_parts;

/* Whether the pane is at the top. */
static inline bool im_nav_top(const im_navigation_view *ctl) { return ctl->pane == IM_NAV_PANE_TOP; }
/* Whether the pane is there but closed, and shows only pictures. */
static inline bool im_nav_narrow(const im_navigation_view *ctl) { return !im_nav_top(ctl) && !ctl->open; }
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
/* How far a list is scrolled, in DIPs. */
im_fixed im_nav_offset(const im_navigation_view *ctl, int list);
/* How much of an open or closed pane is seen at a time, in DIPs. */
im_fixed im_nav_open_width(const im_navigation_view *ctl);
im_fixed im_nav_pane_width(const im_navigation_view *ctl, uint32_t now_ms);
/* Whether a part of the view can have the focus. */
bool im_nav_part_on(const im_navigation_view *ctl, im_nav_part part);
/* The style of the text of the view, in units. */
void im_nav_text_style(const im_navigation_view *ctl, bool semibold, im_para_run *run, im_para_style *style, const char *text);

/* Watch whether a listener ends the view: begin before it is told, and ask im_nav_lives after it. */
typedef struct im_nav_watch { bool ended, *outer; } im_nav_watch;
void im_nav_watch_begin(im_navigation_view *ctl, im_nav_watch *w);
bool im_nav_lives(im_navigation_view *ctl, im_nav_watch *w);

/* Whether anybody can read the view. */
bool im_nav_has_peer(const im_navigation_view *ctl);
/* Bring the peers up to the view. False when somebody who heard of it has ended the view. */
bool im_nav_sync(im_navigation_view *ctl);
/* Say what was chosen, or that an entry opened or closed. False when somebody who heard of it has ended the view. */
bool im_nav_say_chosen(im_navigation_view *ctl, uint32_t id, uint32_t before);
bool im_nav_say_expanded(im_navigation_view *ctl, uint32_t id, bool expanded);
/* The row was `were` entries of `was`, and those that are gone leave their peers. */
void im_nav_forget_peers(im_navigation_view *ctl, im_nav_item *was, int32_t were);
/* Let go of all peers. */
void im_nav_leave_peers(im_navigation_view *ctl);

#ifdef __cplusplus
}
#endif
