/* The page of the four kinds of button: gallery --buttons. It is portable, so a test works it without a window. */
#ifndef GALLERY_BUTTONS_H
#define GALLERY_BUTTONS_H
#include "command.h"
#include "controls/button.h"
#include "focus.h"
#include "input.h"

enum { GALLERY_REPEAT, GALLERY_TOGGLE, GALLERY_LINK, GALLERY_CLEAR, GALLERY_BUTTONS };
enum { GALLERY_BUTTONS_WIDTH = 480, GALLERY_BUTTONS_HEIGHT = 216, GALLERY_MOST = 10 };

typedef struct gallery_buttons {
    im_allocator alloc;
    const im_font *font;
    im_tree tree;
    im_peer_tree peers;
    im_focus_manager focus;
    im_input_router router;
    im_node *nodes[GALLERY_BUTTONS];
    im_peer_id ids[GALLERY_BUTTONS];
    im_button buttons[GALLERY_BUTTONS];
    im_button_scope scope;
    im_command clear;
    int count;
    const char *opened; /* the address that was opened last, or NULL */
    uint32_t now;
    bool repaint;
    bool moving; /* a colour was on its way at the last tick */
} gallery_buttons;

bool gallery_buttons_open(gallery_buttons *page, im_allocator alloc, const im_palette *palette, const im_font *font);
void gallery_buttons_close(gallery_buttons *page);
void gallery_buttons_theme(gallery_buttons *page, const im_palette *palette, uint32_t now);
/* Both return whether the page is to be drawn again. */
bool gallery_buttons_input(gallery_buttons *page, const im_input_event *event);
bool gallery_buttons_tick(gallery_buttons *page, uint32_t now);
/* The milliseconds until the next tick; false where there is nothing to wait for. */
bool gallery_buttons_next(const gallery_buttons *page, uint32_t now, uint32_t *delay);
/* What stands beside a button. */
const char *gallery_buttons_says(gallery_buttons *page, int which, char *out, size_t cap);
void gallery_buttons_draw(gallery_buttons *page, im_surface *surface, uint32_t now);
#endif
