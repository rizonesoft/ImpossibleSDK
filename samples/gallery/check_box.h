/* The page of check boxes: gallery --check-box. It is portable, so a test works it without a window. */
#ifndef GALLERY_CHECK_BOX_H
#define GALLERY_CHECK_BOX_H
#include "controls/check_box.h"
#include "focus.h"
#include "input.h"

enum { GALLERY_SPELLING, GALLERY_FORMAT, GALLERY_CORRECT, GALLERY_ALL, GALLERY_PICTURES, GALLERY_SOURCES, GALLERY_CHECK_NOTES, GALLERY_CHECKS };
enum { GALLERY_CHECKS_WIDTH = 480, GALLERY_CHECKS_HEIGHT = 316 }; /* at a text size of 100 percent */

typedef struct gallery_check_box {
    im_allocator alloc;
    const im_font *font;
    im_tree tree;
    im_peer_tree peers;
    im_focus_manager focus;
    im_input_router router;
    im_node *nodes[GALLERY_CHECKS];
    im_peer_id window, ids[GALLERY_CHECKS];
    im_check_box boxes[GALLERY_CHECKS];
    im_fixed text_scale;
    im_fixed words;         /* where the words beside the boxes begin */
    im_fixed width, height; /* the room that all of it needs */
    uint32_t now;
    bool repaint;
    bool behind;            /* there was no memory for the last look: give it once more */
} gallery_check_box;

bool gallery_page_check_box(gallery_check_box *page, im_allocator alloc, const im_appearance *look, const im_font *font);
void gallery_check_box_close(gallery_check_box *page);
/* Another theme, text size or wish for motion. A larger text needs a larger page: its width and height say so after this.
   False without memory: the places and the size of the text stay as they were, and gallery_check_box_next asks for a picture to try it again. */
bool gallery_check_box_look(gallery_check_box *page, const im_appearance *look, uint32_t now);
/* Returns whether the page is to be drawn again. */
bool gallery_check_box_input(gallery_check_box *page, const im_input_event *event);
/* The milliseconds until the next picture; false where nothing moves. */
bool gallery_check_box_next(const gallery_check_box *page, uint32_t now, uint32_t *delay);
/* What stands beside a box. */
const char *gallery_check_box_says(gallery_check_box *page, int which, char *out, size_t cap);
void gallery_check_box_draw(gallery_check_box *page, im_surface *surface, uint32_t now);
#endif
