/* The page of the TextBox: gallery --text-box. It is portable, so a test works it without a window. */
#pragma once
#include "ui/controls/menu.h"
#include "ui/controls/text_box.h"
#include "ui/focus.h"
#include "ui/input.h"

/* One box in a state that is given, also painted by tests/fixtures/control_shots.c beside a real one. */

typedef struct gallery_text_box {
    const im_font *font;
    const char *text, *header, *placeholder, *description;
    const char *state; /* one of IM_TEXT_BOX_STATES */
    bool many_lines, wrap, rtl;
} gallery_text_box;

/* Paint one whose top left corner and width are given, as high as it wants to be. inspect may be NULL. */
bool gallery_page_text_box(im_surface *s, im_allocator alloc, const gallery_text_box *show, im_fixed left, im_fixed top, im_fixed width,
                           bool (*inspect)(im_text_box *));

enum { GALLERY_NAME, GALLERY_NOTES, GALLERY_CODE, GALLERY_FIXED, GALLERY_TEXTS };
enum { GALLERY_TEXTS_WIDTH = 640, GALLERY_TEXTS_HEIGHT = 448 };

/* Four boxes that work: one line, several, two capital letters and no digit, and one that can only be read. Beside them one of each state. */
typedef struct gallery_texts {
    im_allocator alloc;
    const im_font *font;
    im_appearance look;
    im_tree tree;
    im_peer_tree peers;
    im_focus_manager focus;
    im_input_router router;
    im_node *nodes[GALLERY_TEXTS];
    im_peer_id window, ids[GALLERY_TEXTS];
    im_text_box boxes[GALLERY_TEXTS];
    im_menu menu;
    im_menu_options menu_options;
    im_menu_row menu_rows[IM_TEXT_BOX_COMMANDS];
    im_command *const *menu_commands;
    im_fixed menu_x, menu_y;
    char greeting[64]; /* the description of the first box: what the program made of the name */
    uint32_t now;
    bool repaint;
} gallery_texts;

/* host gives the clipboard and may be NULL. A page that did not open is closed too. */
bool gallery_texts_open(gallery_texts *page, im_allocator alloc, const im_host *host, const im_appearance *look, const im_font *font);
void gallery_texts_close(gallery_texts *page);
void gallery_texts_look(gallery_texts *page, const im_appearance *look, uint32_t now);
/* Both return whether the page is to be drawn again. */
bool gallery_texts_input(gallery_texts *page, const im_input_event *event);
bool gallery_texts_tick(gallery_texts *page, uint32_t now);
/* The milliseconds until the next tick; false where there is nothing to wait for. */
bool gallery_texts_next(const gallery_texts *page, uint32_t now, uint32_t *delay);
void gallery_texts_draw(gallery_texts *page, im_surface *surface, uint32_t now);
