/* What the page of the NumberBox shows; also painted by tests/fixtures/control_shots.c beside a real one. */
#pragma once
#include "ui/controls/number_box.h"

typedef struct gallery_number_box {
    const im_font *font;
    im_number value;
    const char *header, *placeholder, *description;
    const char *state; /* one of IM_NUMBER_BOX_STATES */
    im_number_buttons buttons;
    bool disabled, clear, rtl; /* clear: with the button of its text that empties it */
    bool popup;                /* with its pop-up, which is open while the user types */
    bool focused;              /* as the keyboard focus shows it, with its caret at rest */
    enum { GALLERY_NUMBER_NO_POINTER, GALLERY_NUMBER_OVER_TEXT, GALLERY_NUMBER_OVER_UP, GALLERY_NUMBER_PRESSES_UP } pointer;
    im_fixed text_scale;       /* the user's text size, 16.16; 0 is 100 percent */
} gallery_number_box;

/* Paint one whose top left corner and width are given, as high as it wants to be. inspect may be NULL. */
bool gallery_page_number_box(im_surface *s, im_allocator alloc, const gallery_number_box *show, im_fixed left, im_fixed top, im_fixed width,
                             bool (*inspect)(im_number_box *));
