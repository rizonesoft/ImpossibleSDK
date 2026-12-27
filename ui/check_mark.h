/* Impossible UI: the mark of a check box, from AnimatedAcceptVisualSource of the pinned WinUI (MIT). Portable. */
#pragma once
#include "draw.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The piece of the mark that is seen, from and to in 0..IM_ONE of the way along its line. Nothing is seen when to is not after from. */
typedef struct im_check_mark {
    im_fixed from, to;
    bool mixed; /* the line of a box that is neither on nor off */
} im_check_mark;

/* Draw the box itself, in device pixels. WinUI's is a Rectangle, whose fill ends in the middle of its line: the outer half of the line lies
   on what is behind the box and the inner half on the fill. */
void im_check_square_draw(im_surface *surface, im_rect box, im_fixed radius, im_fixed line, uint32_t fill, uint32_t stroke);

/* Draw the mark in the box of a check box, in device pixels. Returns false without memory, and then nothing is drawn. */
bool im_check_mark_draw(im_surface *surface, im_allocator alloc, im_rect box, im_check_mark mark, uint32_t argb);

#ifdef __cplusplus
}
#endif
