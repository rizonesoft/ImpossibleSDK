/* What the page of the TextBox shows; also painted by tests/fixtures/control_shots.c beside a real one. */
#pragma once
#include "ui/controls/text_box.h"

typedef struct gallery_text_box {
    const im_font *font;
    const char *text, *header, *placeholder, *description;
    const char *state; /* one of IM_TEXT_BOX_STATES */
    bool many_lines, wrap, rtl;
} gallery_text_box;

/* Paint one whose top left corner and width are given, as high as it wants to be. inspect may be NULL. */
bool gallery_page_text_box(im_surface *s, im_allocator alloc, const gallery_text_box *show, im_fixed left, im_fixed top, im_fixed width,
                           bool (*inspect)(im_text_box *));
