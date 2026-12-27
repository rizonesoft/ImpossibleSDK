/* The page of the NavigationView: gallery --navigation. It is portable, so a test works it without a window. */
#ifndef GALLERY_NAVIGATION_VIEW_H
#define GALLERY_NAVIGATION_VIEW_H
#include "font.h"
#include "peer.h"
#include "theme.h"
#include "controls/button.h"
#include "controls/info_badge.h"
#include "ui/controls/navigation_view.h"
#include "controls/tooltip.h"

enum { GALLERY_NAV_WIDTH = 900, GALLERY_NAV_HEIGHT = 560, GALLERY_NAV_BACK = 32, GALLERY_NAV_SAYS = 160 };

/* The places of the program. Those from GALLERY_NAV_AUTO on are no pages: they put the pane where they say. */
enum { GALLERY_NAV_HOME = 1, GALLERY_NAV_INBOX, GALLERY_NAV_SENT, GALLERY_NAV_YEAR, GALLERY_NAV_OLDER, GALLERY_NAV_HELP, GALLERY_NAV_PLACES,
       GALLERY_NAV_MAIL = GALLERY_NAV_PLACES, GALLERY_NAV_FOLDERS, GALLERY_NAV_ARCHIVE, GALLERY_NAV_LINE, GALLERY_NAV_OFF, GALLERY_NAV_WHERE,
       GALLERY_NAV_AUTO = 20, GALLERY_NAV_LEFT, GALLERY_NAV_TOP, GALLERY_NAV_COMPACT, GALLERY_NAV_MINIMAL };

/* A small program: each place shows a page of its own, and the way back is kept. */
typedef struct gallery_navigation {
    im_allocator alloc;
    im_nav_fonts fonts;
    im_navigation_view view;
    im_button next;                     /* on the page: it goes on to the next place */
    im_info_badge badge;
    im_tooltip tip;
    im_tooltip_service tips;
    im_peer_tree peers;
    im_peer_id heading, line, button;
    im_appearance look;
    im_fixed scale;
    uint32_t now;
    uint32_t at, back[GALLERY_NAV_BACK]; /* the page that is shown, and those before it */
    int behind;
    uint32_t visits[GALLERY_NAV_PLACES + 1]; /* how often the user went to each; the last one is that of the settings */
    bool returning, open;
    char says[GALLERY_NAV_SAYS];
} gallery_navigation;

/* The fonts have to live as long as the page. */
bool gallery_navigation_open(gallery_navigation *page, const im_nav_fonts *fonts, im_allocator alloc, const im_appearance *look);

/* Also for a page that did not open. */
void gallery_navigation_close(gallery_navigation *page);

/* The user changed the theme, the animations or the size of the text. */
void gallery_navigation_look(gallery_navigation *page, const im_appearance *look, uint32_t now);

/* The window has another size or stands on another display. */
void gallery_navigation_place(gallery_navigation *page, im_fixed width, im_fixed height, im_fixed scale, uint32_t now);

/* True when the page used the event. */
bool gallery_navigation_input(gallery_navigation *page, const im_input_event *event);

/* A screen reader gives the focus to one of the peers. */
bool gallery_navigation_focus_peer(gallery_navigation *page, im_peer_id peer, uint32_t now);

/* Goes on to `now` and draws that. True while something moves: draw again with the next frame. */
bool gallery_navigation_draw(gallery_navigation *page, im_surface *surface, uint32_t now);

/* A view at rest, as reference/cases/navigation_view.json asks WinUI for it. */
typedef struct gallery_nav_look {
    im_nav_pane pane;
    bool open, full;                    /* full: a header, a title, a search box and room for what the program has in the pane */
    bool back_enabled, rtl;
    bool more;                          /* the list of what did not fit at the top is open */
    uint32_t chosen;                    /* an entry, by the numbers below, or 0 */
    uint32_t expanded;                  /* those that are open: for the entry n the bit 1 << n */
    im_nav_part part;                   /* what the pointer is on, with `item` for an entry, and whether it is down there */
    uint32_t item;
    bool chevron, pressed;
    unsigned text_percent;
} gallery_nav_look;
enum { GALLERY_LOOK_HOME = 1, GALLERY_LOOK_GROUP, GALLERY_LOOK_MAIL, GALLERY_LOOK_INBOX, GALLERY_LOOK_SENT, GALLERY_LOOK_ARCHIVE, GALLERY_LOOK_OLDER, GALLERY_LOOK_LINE,
       GALLERY_LOOK_OFF, GALLERY_LOOK_PLAIN, GALLERY_LOOK_HELP };

typedef bool gallery_nav_inspect(im_navigation_view *view, IM_CONTEXT void *ctx);

/* `inspect`, or NULL, sees it before it goes. False when it could not be drawn. */
bool gallery_page_navigation_view(im_surface *surface, im_rect bounds, const im_nav_fonts *fonts, im_allocator alloc, const gallery_nav_look *look,
                                  gallery_nav_inspect *inspect, IM_CONTEXT void *ctx);
#endif
