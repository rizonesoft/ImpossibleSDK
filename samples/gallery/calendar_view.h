/* The page of a calendar: gallery --calendar. It is portable, so a test works it without a window. */
#ifndef GALLERY_CALENDAR_VIEW_H
#define GALLERY_CALENDAR_VIEW_H
#include "font.h"
#include "peer.h"
#include "theme.h"
#include "controls/calendar_view.h"

enum { GALLERY_CALENDAR_WIDTH = 348, GALLERY_CALENDAR_HEIGHT = 452, GALLERY_CALENDAR_SAYS = 1024 };

/* One view that works: a range of days, two days that nobody can choose and two busy ones. */
typedef struct gallery_calendar {
    im_allocator alloc;
    const im_font *font;
    im_calendar_view view;
    im_calendar_run room[6], blocked;
    im_calendar_colors busy[2];
    im_peer_tree peers;
    im_peer_id line;                    /* the text below the view */
    int32_t refused;                    /* the day that the last choice was refused for, while `is_refused` */
    bool is_refused, open;
    uint32_t text_percent;
    char says[GALLERY_CALENDAR_SAYS];
} gallery_calendar;

/* `names` stays the caller's, and `today` is a day since 1970. */
bool gallery_calendar_open(gallery_calendar *page, const im_calendar_fonts *fonts, const im_appearance *look, const im_calendar_names *names, int32_t today);

/* Also for a page that did not open. */
void gallery_calendar_close(gallery_calendar *page);

/* The user changed the theme, the animations or the size of the text. */
void gallery_calendar_look(gallery_calendar *page, const im_appearance *look, uint32_t now);

/* The window has another size or stands on another display. */
void gallery_calendar_place(gallery_calendar *page, im_fixed width, im_fixed scale, uint32_t now);

/* Goes on to `now` and draws that. True while something moves: draw again with the next frame. */
bool gallery_calendar_draw(gallery_calendar *page, im_surface *surface, uint32_t now);

/* One view at rest that shows a look: the states of the template, "Normal", "Disabled", "ViewChanged" (of two weeks), "ViewChanging", "Month" (with every
   mark), "Year" and "Decade", or "PointerOver" and "Focus" (each of a day), "HeaderPointerOver" and "Today". It shows May 2016, or the month of
   `today` for "Today". False for another word. `inspect`, or NULL, sees it before it goes. */
bool gallery_page_calendar_view(im_surface *surface, im_rect bounds, const im_calendar_fonts *fonts, const im_calendar_names *names, const char *look, int32_t today,
                                bool rtl, bool (*inspect)(im_calendar_view *view, IM_CONTEXT void *ctx), IM_CONTEXT void *ctx);
#endif
