/* Impossible UI: WinUI's NavigationView: a pane with the places of a program, at the left or at the top, next to the page. Portable.
   Its look is the compiled template of controls/dev/NavigationView (MIT) of the pinned microsoft-ui-xaml, its rules are those of NavigationView.cpp
   and NavigationViewItem.cpp there, and what it does was recorded from the real control: reference/nav_trace.json, tests/test_nav_trace.py. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "controls/info_badge.h"
#include "controls/tooltip.h"
#include "engine.h"
#include "gesture.h"
#include "host.h"
#include "icon.h"
#include "paragraph.h"
#include "peer.h"
#include "scroll_pane.h"
#include "shadow.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Source-qualified inventory identifier for NavigationView (inventory.json). */
#define IM_NAVIGATION_VIEW_INVENTORY_ID "controls:NavigationView"
#define IM_NAVIGATION_VIEW_TEMPLATE_KEY "controls:NavigationView"
#define IM_NAVIGATION_VIEW_STATES "Expanded,Compact,MinimalWithBackButton,TopNavigationMinimal"

/* Minimum touch target dimension in DIPs (control contract point 5). */
#ifndef IM_TOUCH_MIN_DIP
#define IM_TOUCH_MIN_DIP 40
#endif

/* The number of the entry for the settings, which the view adds itself. No other entry can have it. */
#define IM_NAV_SETTINGS UINT32_MAX

/* What an entry of the pane is. */
typedef enum im_nav_kind { IM_NAV_ITEM = 0, IM_NAV_HEADER, IM_NAV_SEPARATOR } im_nav_kind;

/* One entry of the pane, in the order in which they are read. Those of the footer come last. */
typedef struct im_nav_entry {
    uint32_t id;               /* a number of its own, neither 0 nor IM_NAV_SETTINGS */
    im_nav_kind kind;
    int depth;                 /* 0, or one more than the entry that it belongs to */
    bool footer;               /* it stands at the end of the pane; an entry inside another one goes with that one */
    const char *text;          /* UTF-8 */
    im_icon_id icon;           /* or IM_ICON_NONE */
    uint32_t letter;           /* one Unicode scalar of the font in place of an icon, or 0 */
    bool disabled;
    bool not_chosen;           /* a click only tells of it (SelectsOnInvoked is false) */
    im_info_badge *badge;      /* or NULL. The program owns it, updates it and keeps it for as long as the row; the view places and draws it */
    const char *automation_id; /* for a screen reader and for tests, or NULL */
} im_nav_entry;

/* Where the pane is (PaneDisplayMode). */
typedef enum im_nav_pane {
    IM_NAV_PANE_AUTO = 0, /* as the width allows */
    IM_NAV_PANE_LEFT,
    IM_NAV_PANE_TOP,
    IM_NAV_PANE_LEFT_COMPACT,
    IM_NAV_PANE_LEFT_MINIMAL
} im_nav_pane;

/* What it is like now (DisplayMode). At the top it is minimal, as in WinUI. */
typedef enum im_nav_display { IM_NAV_MINIMAL = 0, IM_NAV_COMPACT, IM_NAV_EXPANDED } im_nav_display;

/* The parts that a pointer, the focus or a screen reader can be on. The last four hold what the program puts there. */
typedef enum im_nav_part {
    IM_NAV_PART_NONE = 0,
    IM_NAV_PART_BACK,     /* it closes an open minimal pane, where WinUI has another button in its place */
    IM_NAV_PART_TOGGLE,
    IM_NAV_PART_SEARCH_BUTTON, /* in a closed compact pane, in place of the search box */
    IM_NAV_PART_ITEM,
    IM_NAV_PART_OVERFLOW,
    IM_NAV_PART_SEARCH,
    IM_NAV_PART_CUSTOM,
    IM_NAV_PART_FOOT,
    IM_NAV_PART_PAGE
} im_nav_part;

/* What the program puts into the view. A height or width of 0 is nothing there. */
typedef struct im_nav_places {
    im_fixed header_h;            /* above the page */
    bool search;                  /* a search box */
    im_fixed custom_w, custom_h;  /* after the search box */
    im_fixed foot_w, foot_h;      /* before the footer */
    bool custom_focus, foot_focus; /* they take the focus */
    bool header_minimal_only;     /* the header is there only in the minimal mode, as with AlwaysShowHeader off */
} im_nav_places;

/* From where the page of a chosen entry comes in (RecommendedNavigationTransitionInfo). */
typedef enum im_nav_way { IM_NAV_WAY_ENTRANCE = 0, IM_NAV_WAY_FROM_LEFT, IM_NAV_WAY_FROM_RIGHT } im_nav_way;

/* What happened. */
typedef enum im_nav_event_kind {
    IM_NAV_INVOKED = 0,   /* the user or a screen reader used an entry; `id` can be chosen already */
    IM_NAV_CHOSEN,        /* `id` is chosen now, or 0 for none, and it was `before` */
    IM_NAV_EXPANDING,
    IM_NAV_COLLAPSED,
    IM_NAV_PANE_OPENING,
    IM_NAV_PANE_OPENED,
    IM_NAV_PANE_CLOSING,  /* set `refuse` to keep it open when the user puts it away in passing: a click beside it, Escape, Alt with Left. Then it
                             comes before the lists in the pane are told as collapsed, and else after them */
    IM_NAV_PANE_CLOSED,
    IM_NAV_DISPLAY,       /* `display` is another one now */
    IM_NAV_BACK_ASKED,
    IM_NAV_FOCUS_GIVEN    /* the focus goes to `part`, which the program has */
} im_nav_event_kind;

/* One thing that happened, for the listener. */
typedef struct im_nav_event {
    im_nav_event_kind kind;
    uint32_t id, before;
    im_nav_way way;
    im_nav_display display;
    im_nav_part part;
    bool backwards;            /* the focus came with Shift+Tab */
    bool refuse;
} im_nav_event;

/* What the view says by itself, for the program to translate. */
typedef enum im_nav_word_id { IM_NAV_WORD_SETTINGS = 0, IM_NAV_WORD_BACK, IM_NAV_WORD_OPEN, IM_NAV_WORD_CLOSE, IM_NAV_WORD_SEARCH, IM_NAV_WORD_MORE, IM_NAV_WORDS } im_nav_word_id;

/* The fonts of the view. They have to live as long as it. */
typedef struct im_nav_fonts {
    const im_font *body, *semibold;
    const im_font_fallback *fallback; /* or NULL */
} im_nav_fonts;

/* An entry as the view keeps it. Of the entries inside it the last one stands before `end`. */
typedef struct im_nav_item {
    uint32_t id;
    im_nav_kind kind;
    int32_t depth, parent, end;
    im_icon_id icon;
    uint32_t letter;
    const char *text, *automation_id;
    im_info_badge *badge;
    im_fixed width;            /* of its text; below 0 until somebody asks */
    bool footer, disabled, not_chosen;
    bool expanded;
    bool reopen;               /* it was expanded when the pane closed */
    bool shut;                 /* at the top it is among those behind the button */
    int32_t nth, among;        /* which of how many it is, for a screen reader */
    im_peer_id peer;
} im_nav_item;

/* A list of entries with what of it is shown, in the pane or in a flyout. */
typedef struct im_nav_list {
    im_scroll_pane scroll;
    im_rect place;             /* in DIPs from the corner of the view, not mirrored */
    int32_t *rows;             /* the entries that are shown */
    int32_t *at;               /* where each begins, in units, and where the last one ends */
    int32_t count;
} im_nav_list;
enum { IM_NAV_MENU = 0, IM_NAV_FOOTER, IM_NAV_FLYOUT, IM_NAV_LISTS };

/* Where everything stands, in DIPs from the corner of the view, not mirrored; what is absent is empty. */
typedef struct im_nav_parts {
    im_rect pane;              /* its background: as wide as it is when it is open */
    im_rect back, toggle, title, search, search_button, custom, foot;
    im_rect items, line;       /* the entries of both lists, and the line between the lists */
    im_rect overflow;          /* the button for the rest */
    im_rect content, header, page;
    im_rect popup;             /* the flyout with its border */
} im_nav_parts;

/* The sizes that WinUI's resources give, in DIPs. */
typedef struct im_nav_sizes {
    im_fixed bar;              /* a pane at the top */
    im_fixed row, row_top;     /* an entry with its margins, and one of a flyout under a pane at the top */
    im_fixed rule, rule_top;   /* a separator with its margins, and one in a pane at the top */
    im_fixed more_w, more_h;   /* the button for the rest */
    im_fixed gear, back;       /* the settings in a pane at the top, and the button to go back */
    im_fixed custom_least;     /* the least room at the top for what the program puts there */
    im_fixed flyout_edge;      /* the border of a flyout, which is twice as thick in a contrast theme */
} im_nav_sizes;

/* A movement of the view that began at `start_ms`. */
typedef struct im_nav_motion { uint32_t start_ms, ms; bool on; } im_nav_motion;

/* A NavigationView. Read its fields, and change them only with the functions below. It has to stay at its address. */
typedef struct im_navigation_view im_navigation_view;
typedef void (*im_nav_event_fn)(im_navigation_view *ctl, im_nav_event *event, IM_CONTEXT void *ctx);
struct im_navigation_view {
    im_nav_event_fn on_event;  /* it may change the view, and it may end it */
    IM_CONTEXT void *ctx;
    im_rect room;              /* the window, in DIPs, where a flyout has to stay; empty: the view itself */

    im_allocator alloc;
    im_nav_fonts fonts;
    const char *title;         /* the program's */
    const char *words[IM_NAV_WORDS]; /* the program's, or NULL for the English one */
    im_nav_places places;
    im_nav_pane pane;
    im_nav_display display;
    im_fixed open_length, compact_length, compact_from, expanded_from;
    im_nav_sizes sizes;
    bool settings, back, back_enabled, toggle, pane_shown;
    bool is_enabled, flow_rtl, reduced_motion;
    int density;               /* WinUI's NavigationView has one size for both */
    im_fixed text_scale, scale;
    im_rect bounds;
    bool laid_out;
    bool stale;                /* the rows of the lists have to be found again */
    bool short_of;             /* there was no memory for a width, a badge or a peer: the next step tries again */
    im_nav_parts parts;

    im_nav_item *items;        /* those of the program and the settings */
    int32_t count;
    int32_t *table;            /* where the entry with a number is */
    size_t slots;
    IM_MEMORY void *block;               /* all that belongs to the entries, in one piece */
    size_t block_size;
    im_nav_list lists[IM_NAV_LISTS];

    bool open;                 /* the pane is, or on its way */
    bool kept_shut;            /* the user or the program closed it, so width alone does not open it (m_wasForceClosed) */
    bool said_open;            /* the program opened or closed it since the mode began to change, so the mode does not */
    bool begun;                /* the first layout is done */
    int32_t chosen;            /* or -1 */
    int32_t pinned;            /* the entry at the top that came from behind the button, or -1 */
    bool behind;               /* the program chose an entry behind the button, and nothing has been measured since */
    bool lone;                 /* one of two entries stands behind the button, so the mark of the other goes or comes by itself */
    im_fixed top_room;         /* that the entries at the top had */
    int32_t flyout;            /* whose entries the flyout has; or IM_NAV_NO_FLYOUT, or IM_NAV_REST for those that have no room at the top */
    im_nav_motion moving;      /* the pane */
    im_fixed from_w;           /* how much of it was seen when that began */
    im_nav_motion marking;     /* the mark of the chosen entry */
    uint32_t mark_id;          /* the entry that carries it: the chosen one, or the one that hides it; or 0 */
    im_rect mark, mark_was;    /* where it stands in its list and where it came from, as if its row were the first one in sight */
    int64_t mark_down, mark_was_down; /* how far down those rows are in their lists */
    im_rect plate, plate_was;  /* the plates of those two entries, which their marks do not leave */
    int mark_list, mark_was_list;

    im_nav_part hot, pressed, focus;
    int32_t hot_item, pressed_item, focus_item;
    bool hot_chevron, pressed_chevron;
    bool has_focus;            /* somewhere in the view, the program's parts too */
    bool focus_seen;           /* it came with the keyboard, so that it is drawn */
    int32_t pane_item;         /* where it was in the pane: F6 goes back there */
    im_nav_part pane_part;
    im_nav_list *finger_list;  /* what a finger moves */
    bool caught;               /* the finger only stopped it */
    bool by_key, finger, over;
    im_fixed over_x, over_y;
    uint32_t pointer_id;
    im_gesture_recognizer gesture;
    uint32_t turn;             /* counts what changes the choice or the pane, so that a call sees that its listener did */
    uint32_t pane_turn;        /* counts what opens, closes or moves the pane, for the same reason */
    bool unsaid;               /* a pane that closes has yet to tell of it, for the lists in it come first */
    bool closing;              /* a listener hears that the pane is about to close; opening it then keeps it */
    uint32_t clock;
    bool *ended;

    im_engine_state buttons[4]; /* back, toggle, search button, overflow */
    im_engine_state left, top, rest, gear, heading, ruler, view; /* one of each kind, which takes the state of the entry that is drawn */
    im_shadow_cache shadow;
    im_tooltip *tip;           /* or NULL */
    im_nav_part tip_part;      /* what it is about */
    uint32_t tip_id;
    bool tip_shut;             /* a press or Escape closed it, until something else is under the pointer or has the focus */
    bool by_focus;             /* the focus moved after the pointer */

    im_peer_tree *peer_tree;
    im_peer_id peer_id, part_peers[IM_NAV_PART_PAGE], pane_peer, title_peer, list_peers[IM_NAV_LISTS];
    im_peer_id acting;         /* the peer that a client uses right now: the tree tells of it by itself */
    bool acting_expands;
};
#define IM_NAV_NO_FLYOUT (-1)
#define IM_NAV_REST (-2)

/* Return the compiled WinUI template key in im_templates[] ("controls:NavigationView"). */
const char *im_template_navigation_view(void);

/* Begin a view without entries. Everything of the arguments but the palette has to live as long as the view. False where something is missing. */
bool im_navigation_view_init(im_navigation_view *ctl, const im_palette *palette, const im_nav_fonts *fonts, im_allocator alloc);

/* Let go of everything. A listener may do this. */
void im_navigation_view_destroy(im_navigation_view *ctl);

/* Give the pane another row of entries, which is copied. What is chosen, expanded or has the focus stays with its number; a chosen entry that is
   gone leaves nothing chosen, and that is told. False, and nothing has changed, without memory for the row or its texts, or for a row that is
   wrong: a number that is 0 or there twice, a depth without an entry to belong to, something inside a header or a separator, or a footer that
   something follows. The row stands when only a screen reader finds no memory for all of it: im_navigation_view_step() gives it the rest later. */
bool im_navigation_view_set_entries(im_navigation_view *ctl, const im_nav_entry *entries, size_t count, uint32_t now_ms);

/* Where the pane is. */
void im_navigation_view_set_pane(im_navigation_view *ctl, im_nav_pane pane, uint32_t now_ms);

/* From which widths a pane that follows the width is compact and expanded, and how wide it is open and closed. False where one is negative. */
bool im_navigation_view_set_lengths(im_navigation_view *ctl, im_fixed compact_from, im_fixed expanded_from, im_fixed open_length, im_fixed compact_length, uint32_t now_ms);

/* What the program has in the view. The title is copied by nobody and has to stay. False for a negative size. */
bool im_navigation_view_set_places(im_navigation_view *ctl, const im_nav_places *places, const char *title, uint32_t now_ms);

/* What the view says by itself, in the language of the program: `words` has IM_NAV_WORDS of them, by their numbers, and NULL is the English one.
   They are copied by nobody and have to stay. */
void im_navigation_view_set_words(im_navigation_view *ctl, const char *const *words, uint32_t now_ms);

/* Give the view a tooltip, or none with NULL: for the names of the buttons, and those of the entries in a closed compact pane, which shows only
   pictures. The program owns it and keeps it until the view has another one or is gone. The view fills it, opens it, draws it and closes it. */
void im_navigation_view_set_tooltip(im_navigation_view *ctl, im_tooltip *tip, uint32_t now_ms);

/* Which of its own buttons the view shows, and whether there is a way back. */
void im_navigation_view_set_buttons(im_navigation_view *ctl, bool back, bool back_enabled, bool toggle, bool settings, uint32_t now_ms);

/* Show the pane, or give the page all of the view. */
void im_navigation_view_set_pane_shown(im_navigation_view *ctl, bool shown, uint32_t now_ms);

/* Open or close the pane. No listener can refuse it then, but one that opens or closes the pane by itself has the last word. */
void im_navigation_view_open(im_navigation_view *ctl, bool open, uint32_t now_ms);

/* Choose an entry, or none with 0. False when there is no such entry or it can not be chosen. */
bool im_navigation_view_choose(im_navigation_view *ctl, uint32_t id, uint32_t now_ms);

/* The chosen entry, or 0. */
uint32_t im_navigation_view_chosen(const im_navigation_view *ctl);

/* Show or hide what is inside an entry. False when it has nothing inside. */
bool im_navigation_view_expand(im_navigation_view *ctl, uint32_t id, bool expanded, uint32_t now_ms);

/* Give the focus to an entry or to a part of the view that is not the program's. False when it cannot have it. */
bool im_navigation_view_focus(im_navigation_view *ctl, im_nav_part part, uint32_t id, bool seen, uint32_t now_ms);

/* Do what a click on a part does; `id` is the entry for IM_NAV_PART_ITEM. False when it does nothing. */
bool im_navigation_view_activate(im_navigation_view *ctl, im_nav_part part, uint32_t id, uint32_t now_ms);

/* Turn the view on or off. One that is off takes no input, closes its open list and lets go of the focus. */
void im_navigation_view_set_enabled(im_navigation_view *ctl, bool enabled, uint32_t now_ms);

/* Mirror the view for a language that is read from right to left. */
void im_navigation_view_set_rtl(im_navigation_view *ctl, bool rtl, uint32_t now_ms);

/* The palette, the size of text and whether anything moves, as the user has set them in Windows. */
void im_navigation_view_set_appearance(im_navigation_view *ctl, const im_appearance *look, uint32_t now_ms);

/* 0 is the standard density and 1 the compact one; the entries are as high in both, as WinUI's. False for anything else. */
bool im_navigation_view_set_density(im_navigation_view *ctl, int density);

/* Place the view at a scale (16.16). */
void im_navigation_view_layout(im_navigation_view *ctl, im_rect bounds, im_fixed dpi_scale, uint32_t now_ms);

/* Where a part stands now, in DIPs of the window; `id` is the entry for IM_NAV_PART_ITEM. False when it is not there. */
bool im_navigation_view_part_rect(const im_navigation_view *ctl, im_nav_part part, uint32_t id, im_rect *out);

/* What the flyout covers with its shadow, in DIPs of the window; empty while it is closed. */
im_rect im_navigation_view_popup(const im_navigation_view *ctl);

/* Take a portable input event at dpi_scale (16.16). True when it was used. Give it the keys that the page did not use too. */
bool im_navigation_view_on_event(im_navigation_view *ctl, const im_input_event *ev, im_fixed dpi_scale);

/* The focus comes into the view or leaves it. `part` says where it comes to: one of the program's parts, or IM_NAV_PART_NONE for the first or,
   `backwards`, the last one. */
void im_navigation_view_set_focus(im_navigation_view *ctl, bool focus, im_nav_part part, bool backwards, bool seen, uint32_t now_ms);

/* The entry with the focus, or 0. */
uint32_t im_navigation_view_focused(const im_navigation_view *ctl);

/* Go on to now_ms. True while something moves, so that the caller asks for the next frame. */
bool im_navigation_view_step(im_navigation_view *ctl, uint32_t now_ms);

/* Paint the view without what the program has in it, and without a pane that lies over the page. False when something could not be drawn. */
bool im_navigation_view_draw(im_navigation_view *ctl, im_surface *surface, uint32_t now_ms);

/* After that and over everything else: a pane that lies over the page, and the flyout. False when something could not be drawn. */
bool im_navigation_view_draw_over(im_navigation_view *ctl, im_surface *surface, uint32_t now_ms);

/* Create or return the automation peer: WinUI's tree, a Custom with the Selection pattern and its buttons, lists and entries. */
im_peer_result im_navigation_view_create_peer(im_navigation_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

/* Give the focus to the part that a peer stands for. False when it can not have it. */
bool im_navigation_view_focus_peer(im_navigation_view *ctl, im_peer_id peer, uint32_t now_ms);

#ifdef __cplusplus
}
#endif
