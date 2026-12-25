/* Impossible UI: compiled WinUI CalendarView control: a month, a year or ten years, with none, one, several or a range of days chosen.
   Portable. Behaviour ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/CommonStyles/CalendarView_themeresources.xaml
   - dxaml/xcp/dxaml/lib/CalendarView_Partial.cpp, CalendarView_Partial_Interaction.cpp, CalendarView_Partial_Selection.cpp
   - dxaml/xcp/core/core/elements/CalendarViewBaseItemChrome.cpp
   What moves, and for how long, is recorded from the real control in reference/calendar_trace.json. A range is our own. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "calendar_days.h"
#include "calendar_text.h"
#include "draw.h"
#include "engine.h"
#include "gesture.h"
#include "layer.h"
#include "peer.h"
#include "scroller.h"
#include "text.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Source-qualified inventory identifier for CalendarView (inventory.json). */
#define IM_CALENDAR_VIEW_INVENTORY_ID "controls:CalendarView"
#define IM_CALENDAR_VIEW_TEMPLATE_KEY "DefaultCalendarViewStyle"
#define IM_CALENDAR_VIEW_STATES "Normal,Disabled,ViewChanged,ViewChanging,Month,Year,Decade"
#define IM_THEME_HIGH_CONTRAST 2

/* Minimum touch target dimension in DIPs (control contract point 5). */
#ifndef IM_TOUCH_MIN_DIP
#define IM_TOUCH_MIN_DIP 40
#endif

/* The colours that one busy day can show, and the pages that the snap points reach at a time. */
#define IM_CALENDAR_VIEW_COLORS 10
#define IM_CALENDAR_VIEW_POINTS 256
/* The items of the view that a screen reader can have at a time: 9 rows of 7 days, and the names of the 7 columns. */
#define IM_CALENDAR_VIEW_PEERS 64

/* How many days the user can choose. */
typedef enum im_calendar_selection {
    IM_CALENDAR_SELECT_NONE = 0,
    IM_CALENDAR_SELECT_SINGLE,   /* WinUI's default */
    IM_CALENDAR_SELECT_MULTIPLE,
    IM_CALENDAR_SELECT_RANGE     /* from one day to another; WinUI has none */
} im_calendar_selection;

/* The parts that take the focus and the pointer. */
typedef enum im_calendar_part {
    IM_CALENDAR_PART_NONE = -1,
    IM_CALENDAR_PART_HEADER = 0,
    IM_CALENDAR_PART_PREVIOUS,
    IM_CALENDAR_PART_NEXT,
    IM_CALENDAR_PART_ITEM
} im_calendar_part;

/* The colours of one busy day, the first one lowest. */
typedef struct im_calendar_colors {
    int32_t day;
    uint32_t count;
    uint32_t argb[IM_CALENDAR_VIEW_COLORS];
} im_calendar_colors;

/* What a listener is told. */
typedef enum im_calendar_event_kind {
    IM_CALENDAR_EVENT_SELECTED = 0, /* days came or went */
    IM_CALENDAR_EVENT_SHOWN,        /* the header names another page, or the zoom is another */
    IM_CALENDAR_EVENT_BLOCKED       /* a range was refused for a blocked day in it */
} im_calendar_event_kind;

/* One event. The lists hold only until the listener returns. */
typedef struct im_calendar_event {
    im_calendar_event_kind kind;
    const im_calendar_run *added, *removed;
    size_t added_count, removed_count;
    im_calendar_zoom zoom;
    im_calendar_run shown;     /* the days of the page in the header, inside of the limits */
    int32_t blocked;           /* the first blocked day of the refused range */
} im_calendar_event;

/* What the view measures and writes its text with. The fonts stay the caller's. */
typedef struct im_calendar_fonts {
    const im_font *body, *semibold;
    const im_font_fallback *fallback; /* or NULL */
    im_allocator alloc;               /* for the time of one call only */
} im_calendar_fonts;

/* What the text of the view takes, in DIPs, measured with its fonts. */
typedef struct im_calendar_metrics {
    im_fixed header, arrow_w;       /* the buttons over the line: their height, and the width of an arrow */
    im_fixed weekday_h;             /* the names of the days */
    im_fixed item_w[3], item_h[3];  /* the least cell of each zoom, by im_calendar_zoom */
} im_calendar_metrics;

/* One zoom: how its items stand and where it is scrolled to. The rows are numbered from the first one of the limits. A scroller
   counts from row `base`, because 8,400 years of weeks are longer than a 16.16 number goes. */
typedef struct im_calendar_panel {
    im_scroller scroller;
    int32_t columns, rows;     /* as many as the view shows */
    int32_t lead;              /* empty places before the first item */
    int32_t count, all_rows;
    int32_t base, base_rows;
    im_fixed cell_w, cell_h;
    im_fixed points[IM_CALENDAR_VIEW_POINTS]; /* where a page begins, in the rows of the scroller */
    size_t point_count;
} im_calendar_panel;

/* Stateful compiled-template CalendarView control. Set what it shows through the calls below. */
typedef struct im_calendar_view {
    im_engine_state sm;             /* CommonStates, HeaderButtonStates and DisplayModeStates */
    im_engine_state buttons[3];     /* the states of the header and the two arrows, by im_calendar_part */
    im_gesture_recognizer gesture;
    im_calendar_panel panels[3];    /* by im_calendar_zoom */
    const im_calendar_names *names;
    im_calendar_fonts fonts;
    im_calendar_metrics metrics;
    im_rect bounds;                 /* in DIPs of the window */
    im_fixed scale;                 /* of the display, for what stands on whole pixels */
    im_fixed text_scale;            /* percent of the text, IM_ONE for 100 */
    int density;                    /* 0 standard, 1 compact */
    bool is_enabled, flow_rtl, reduced_motion;
    bool days_rtl;                  /* whether the names of the calendar run right to left, and so its days */
    bool today_marked, others_marked, labels_shown, range_over_blocked;
    im_calendar_zoom zoom, left_zoom; /* now, and the one that a zoom under way comes from */
    im_calendar_selection selection;
    int weeks, first_weekday;
    int asked_weekday;              /* what the program set, -1 for that of the names */
    int32_t least, most;            /* what the calendar has of the limits that the program asked for */
    int32_t asked_least, asked_most;
    int32_t shown;                  /* WinUI's last displayed day: the one that the keys go on from */
    int32_t today;
    im_calendar_page page;          /* the page in the header, in items of the zoom */
    /* The chosen days: runs of the caller, a seventh of them for what is chosen now, one for the same days in the order in which
       they were chosen and one for what the listener was told last, and two each for what came and what went. */
    im_calendar_run *room;
    size_t capacity, chosen_count, choice_count, told_count;
    const im_calendar_run *blocked; /* the caller's, in order */
    size_t blocked_count;
    const im_calendar_colors *colors;
    size_t color_count;
    /* A range: the end that was chosen first, whether the other one is still open, where that one would be now, and what was
       chosen before. */
    bool range_begun, range_open, range_had;
    int32_t range_first, range_ahead;
    im_calendar_run range_before;
    int32_t range_before_first;
    /* The user. */
    im_calendar_part focus;
    bool has_focus, focus_seen;     /* focus_seen: by the keyboard, so it is drawn */
    im_calendar_part hovered, pressed;
    bool over;                      /* a mouse or a pen is over the view, at over_x and over_y */
    im_fixed over_x, over_y;
    bool finger;                    /* a finger or a pen is down that can move the days; `caught` when it stopped them */
    bool caught;
    int32_t hovered_item, pressed_item;
    uint32_t pointer_id;
    bool by_key;                    /* the press is one of Space */
    bool shift;                     /* the click that is under way has Shift */
    bool tapped;                    /* a second click at the same place shortly after is part of a double click */
    uint32_t tap_ms;
    im_fixed tap_x, tap_y;
    bool laid_out;
    bool turned;                    /* an arrow of the header was used, so the new page is announced */
    /* What the listener hears. */
    /* Told after a change, which is made by then. It may change the view again, which is told after it returned, or destroy it. */
    void (*on_event)(struct im_calendar_view *ctl, const im_calendar_event *event, IM_CONTEXT void *ctx);
    IM_CONTEXT void *event_ctx;
    uint32_t clock;                 /* the time of the last call that had one, for a change that a screen reader makes */
    bool telling;
    int told_in_a_row;
    unsigned pending;               /* the kinds that are still to be told, a bit each */
    int32_t blocked_day;
    im_calendar_zoom told_zoom;
    im_calendar_run told_page;
    bool *ended;                    /* set while a listener is told: whether it destroyed the view */
    /* Automation. */
    im_peer_tree *peer_tree;
    im_peer_id peer_id;
    im_peer_id part_peers[3], weekday_peers[7], item_peers[IM_CALENDAR_VIEW_PEERS];
    im_peer_id peer_acting;         /* the one that a screen reader is using now, whose own event the tree sends */
    int32_t peer_first, peer_count; /* the items that the peers stand for */
    im_calendar_zoom peer_zoom;
} im_calendar_view;

/* Return the compiled WinUI template key in im_templates[] ("DefaultCalendarViewStyle"). */
const char *im_template_calendar_view(void);

/* Initialize a view that shows the month of `today` with one day to choose and none chosen, as WinUI does. `names` gives the language and the calendar and
   stays the caller's, as `room` does, of which 7 runs are needed for each run of days that are chosen one after the other: 7 are enough for one
   day or one range, and days that are chosen backwards or here and there need 7 each. The limits are 100 years before and after today, as in WinUI. False, and the view is not to be used, without names,
   fonts or room for one run. */
bool im_calendar_view_init(im_calendar_view *ctl, const im_palette *palette, const im_calendar_names *names, const im_calendar_fonts *fonts,
                           im_calendar_run *room, size_t room_count, int32_t today);

/* End the view and remove its automation peers. A listener may call this. */
void im_calendar_view_destroy(im_calendar_view *ctl);

/* Who is told what changed. NULL for nobody. */
void im_calendar_view_set_listener(im_calendar_view *ctl, void (*on_event)(im_calendar_view *ctl, const im_calendar_event *event, IM_CONTEXT void *ctx), IM_CONTEXT void *ctx);

/* Follow the theme. Returns true when something has to be painted. */
bool im_calendar_view_set_palette(im_calendar_view *ctl, const im_palette *palette, uint32_t now_ms);

/* A disabled view takes no input and draws its days as disabled. */
void im_calendar_view_set_enabled(im_calendar_view *ctl, bool enabled, uint32_t now_ms);

/* 0 for standard, 1 for compact, of which WinUI has none for this control (DensityStyles/Compact.xaml): it stays as it is. False
   for any other number. */
bool im_calendar_view_set_density(im_calendar_view *ctl, int density);

/* Right to left: the header stands at the right and the arrows at the left. The days and their names go by the language of the names
   instead, as in WinUI: with Arabic, Hebrew or Persian ones the first day of the week stands at the right, and Right goes to the day
   before, which is the one at its right. */
void im_calendar_view_set_rtl(im_calendar_view *ctl, bool rtl);

/* Honour the user's reduced animation: a page and a zoom are there at once. */
void im_calendar_view_set_reduced_motion(im_calendar_view *ctl, bool reduced, uint32_t now_ms);

/* The size of the text, IM_ONE to 3 * IM_ONE, apart from the scale of the display. False for any other, or without memory for
   measuring. */
bool im_calendar_view_set_text_scale(im_calendar_view *ctl, im_fixed text_scale);

/* The language and the calendar. What is chosen, shown and in focus stays as far as the new calendar has it. False, and nothing has changed,
   when the limits leave nothing of the calendar or memory for measuring ran out. */
bool im_calendar_view_set_names(im_calendar_view *ctl, const im_calendar_names *names, uint32_t now_ms);

/* The first and the last day that can be shown and chosen. What is shown moves to the nearest day, and chosen days outside go,
   with one event. False, and nothing has changed, when they are turned round or leave nothing of the calendar. */
bool im_calendar_view_set_limits(im_calendar_view *ctl, int32_t least, int32_t most, uint32_t now_ms);

/* 2 to 8 weeks at a time, WinUI's default being 6. False for any other number. */
bool im_calendar_view_set_weeks(im_calendar_view *ctl, int weeks, uint32_t now_ms);

/* 0 for Sunday to 6 for Saturday, or -1 for that of the names. False for any other number. */
bool im_calendar_view_set_first_weekday(im_calendar_view *ctl, int weekday, uint32_t now_ms);

/* Which day is today, and whether it is marked. Call it when the host says that the day has changed: a screen reader hears it with the name of the day. */
void im_calendar_view_set_today(im_calendar_view *ctl, int32_t today, bool marked);

/* Whether days of other months have their own colour, which no text has in a contrast theme, and whether the first day of a month
   and the first month of a year have a label. WinUI's defaults are true and false. */
void im_calendar_view_set_marks(im_calendar_view *ctl, bool others, bool labels);

/* Days that nobody can choose, in order; the list stays the caller's and is read as long as it is set. Chosen ones among them go
   with one event. A range goes over them only with `range_over`.
   False, and nothing has changed, when the list is not in order or the days that are left do not fit in the room. */
bool im_calendar_view_set_blocked(im_calendar_view *ctl, const im_calendar_run *blocked, size_t count, bool range_over, uint32_t now_ms);

/* Colours for busy days, by rising day, at most 10 each; the list stays the caller's. False when it is not in order. */
bool im_calendar_view_set_colors(im_calendar_view *ctl, const im_calendar_colors *colors, size_t count);

/* How many days can be chosen. From several to one keeps the one that was chosen first, to none keeps nothing, with one event.
   False, and nothing has changed, for a number that is none of them and when the days that a range over blocked days leaves do not fit in the room. */
bool im_calendar_view_set_selection(im_calendar_view *ctl, im_calendar_selection selection, uint32_t now_ms);

/* Choose these days in place of the ones before, in any order. False, and nothing has changed, when one of them is blocked,
   outside of the limits, there twice or more than the view allows, or when they do not fit. The first of the list counts as chosen first. */
bool im_calendar_view_choose(im_calendar_view *ctl, const im_calendar_run *days, size_t count, uint32_t now_ms);

/* The chosen days in order, as runs. They hold until the next change. */
const im_calendar_run *im_calendar_view_chosen(const im_calendar_view *ctl, size_t *count);

/* How many days are chosen together. */
int64_t im_calendar_view_chosen_days(const im_calendar_view *ctl);

/* Show a day without choosing it: its page begins the view. The nearest one that the limits have, for a day outside. */
void im_calendar_view_show(im_calendar_view *ctl, int32_t day, uint32_t now_ms);

/* Do what Space does on a part: the header zooms out, an arrow turns the page, and an item is the day, the month or the year that
   holds `day`, which counts for nothing else. False when that part is off or the day can not be chosen. */
bool im_calendar_view_activate(im_calendar_view *ctl, im_calendar_part part, int32_t day, uint32_t now_ms);

/* Go to a month, a year or ten years with the day last shown in it. False for a number that is no zoom. */
bool im_calendar_view_set_zoom(im_calendar_view *ctl, im_calendar_zoom zoom, uint32_t now_ms);

/* The days of the page that the header names, inside of the limits. */
im_calendar_run im_calendar_view_page(const im_calendar_view *ctl);

/* The text of the header. Returns the bytes of the whole text without its end, also where `cap` is too small for it. */
size_t im_calendar_view_header(const im_calendar_view *ctl, char *out, size_t cap);

/* The least size that shows everything, in DIPs. */
void im_calendar_view_measure(im_calendar_view *ctl, im_fixed *width, im_fixed *height);

/* Lay the view out in bounds, in DIPs, for a display of this scale. */
void im_calendar_view_layout(im_calendar_view *ctl, im_rect bounds, im_fixed dpi_scale, uint32_t now_ms);

/* Where a part stands, in DIPs of the window, or an empty rectangle for one that is not in view. */
im_rect im_calendar_view_part_rect(const im_calendar_view *ctl, im_calendar_part part);

/* Where a day stands, in the same way. */
im_rect im_calendar_view_day_rect(const im_calendar_view *ctl, int32_t day);

/* Whether a part can be used now: an arrow at the last page and the header at the ten years can not. */
bool im_calendar_view_part_enabled(const im_calendar_view *ctl, im_calendar_part part);

/* Give the focus to the view, to its first part or, going backwards, to its days, or take it. `seen` draws it, as after a key. */
void im_calendar_view_set_focus(im_calendar_view *ctl, bool focus, bool backwards, bool seen, uint32_t now_ms);

/* Give the focus to the view, a part or an item by its peer, as a screen reader asks for it: for the callback of im_uia_set_focus_callback().
   False, and nothing has changed, for a peer that can not have it. */
bool im_calendar_view_focus_peer(im_calendar_view *ctl, im_peer_id peer, uint32_t now_ms);

/* The day in focus. False while the focus is elsewhere. */
bool im_calendar_view_focused_day(const im_calendar_view *ctl, int32_t *day);

/* Take a portable input event at dpi_scale (16.16). True when it was used: Tab past the last part, and a key that did nothing, are left. */
bool im_calendar_view_on_event(im_calendar_view *ctl, const im_input_event *ev, im_fixed dpi_scale);

/* Go on to now_ms. True while anything still moves, so that the caller asks for the next frame. */
bool im_calendar_view_step(im_calendar_view *ctl, uint32_t now_ms);

/* Draw the view at now_ms. False when the surface has no layers to clip with, or memory ran out. */
bool im_calendar_view_draw(im_calendar_view *ctl, im_surface *surface, uint32_t now_ms);

/* Create the automation peers under parent: the calendar, its three buttons, the names of the days and the items in view, which
   follow the view from then on. */
im_peer_result im_calendar_view_create_peer(im_calendar_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

#ifdef __cplusplus
}
#endif
