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
} gallery_number_box;

/* Paint one whose top left corner and width are given, as high as it wants to be. inspect may be NULL. */
bool gallery_page_number_box(im_surface *s, im_allocator alloc, const gallery_number_box *show, im_fixed left, im_fixed top, im_fixed width,
                             bool (*inspect)(im_number_box *));
