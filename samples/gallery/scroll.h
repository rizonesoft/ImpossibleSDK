/* The page of a scrolling list: gallery --scroll. It is portable, so a test works it without a window. */
#ifndef GALLERY_SCROLL_H
#define GALLERY_SCROLL_H
#include "font.h"
#include "scroll_pane.h"
#include "text.h"

enum { GALLERY_SCROLL_WIDTH = 480, GALLERY_SCROLL_HEIGHT = 360, GALLERY_LINES = 40, GALLERY_LINE_HEIGHT = 32, GALLERY_LINE_WIDTH = 900,
       GALLERY_COLUMNS = GALLERY_LINE_WIDTH / 100 };

typedef struct gallery_scroll {
    im_allocator alloc;
    const im_font *font;
    im_peer_tree peers;
    im_peer_id list, lines[GALLERY_LINES];
    im_scroll_pane pane;
    im_fixed left, top;          /* where the content began when the lines were placed for a screen reader */
    im_text_layout names[GALLERY_LINES], columns[GALLERY_COLUMNS]; /* laid out once for a scale, and drawn from then on */
    im_fixed laid_out;           /* that scale, or 0 */
    unsigned layouts;            /* how many texts were laid out since the page was opened */
} gallery_scroll;

bool gallery_scroll_open(gallery_scroll *page, im_allocator alloc, const im_appearance *look, const im_font *font);
void gallery_scroll_close(gallery_scroll *page);
/* The user changed the theme, the animations or whether scroll bars always show. */
void gallery_scroll_look(gallery_scroll *page, const im_appearance *look, uint32_t now);
void gallery_scroll_place(gallery_scroll *page, im_fixed width, im_fixed height, im_fixed scale, uint32_t now);
/* Goes on to `now` and draws that. True while something moves: draw again with the next frame. */
bool gallery_scroll_draw(gallery_scroll *page, im_surface *surface, uint32_t now);
#endif
