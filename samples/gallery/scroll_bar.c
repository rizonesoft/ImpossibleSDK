/* Gallery page for ScrollBar: each state of an upright and a lying bar, at the beginning, the middle and the end of its range. */
#include "ui/controls/scroll_bar.h"

/* Draws the bars and returns how many there are, or 0 when one could not be drawn or was not what `inspect` wants. That is called for
   each one once it is drawn, with the number of its state, 0, 1 or 2 for the beginning, the middle and the end, and whether it lies. */
int gallery_page_scroll_bar(const im_palette *palette, im_surface *surface, im_allocator alloc, bool rtl,
                            bool (*inspect)(const im_scroll_bar *bar, int state, int place, bool lying)) {
    enum { REST, GROWN, LINE, NONE, DISABLED, GROWN_STILL, SHRUNK_STILL, STATES };
    int count = 0;
    for (int state = 0; state < STATES; ++state) {
        int col = state % 4, row = state / 4;
        for (int place = 0; place < 3; ++place) {
            for (int lying = 0; lying < 2; ++lying) {
                im_scroll_bar bar;
                im_scroll_bar_init(&bar, palette, lying != 0);
                im_scroll_bar_set_rtl(&bar, rtl);
                (void)im_scroll_bar_set_range(&bar, 0, 300 * IM_ONE, 100 * IM_ONE);
                (void)im_scroll_bar_set_value(&bar, 150 * place * IM_ONE);
                im_fixed x = (col * 160 + (lying ? 48 : place * 16)) * IM_ONE;
                im_fixed y = (row * 130 + (lying ? place * 16 : 0)) * IM_ONE;
                im_rect at = {x, y, x + (lying ? 104 : 12) * IM_ONE, y + (lying ? 12 : 120) * IM_ONE};
                im_scroll_bar_layout(&bar, at, surface->scale);
                im_scroll_bar_mode mode = state == LINE ? IM_SCROLL_BAR_TOUCH_INDICATOR :
                    state == NONE ? IM_SCROLL_BAR_NO_INDICATOR : IM_SCROLL_BAR_MOUSE_INDICATOR;
                im_scroll_bar_set_mode(&bar, mode, 0u);
                bool reduced = state == GROWN_STILL || state == SHRUNK_STILL;
                im_scroll_bar_set_reduced_motion(&bar, reduced, 0u);
                if (state == GROWN_STILL) {
                    im_input_event over = {.kind = IM_INPUT_POINTER_MOVE,
                                           .dev_x = (im_fixed)(((int64_t)(at.left + at.right) / 2) * surface->scale / IM_ONE),
                                           .dev_y = (im_fixed)(((int64_t)(at.top + at.bottom) / 2) * surface->scale / IM_ONE)};
                    (void)im_scroll_bar_on_event(&bar, &over, surface->scale, 0u);
                }
                im_scroll_bar_set_always_show(&bar, state == GROWN || state == DISABLED, 0u);
                im_scroll_bar_set_enabled(&bar, state != DISABLED, 0u);
                bool drawn = im_scroll_bar_draw(&bar, surface, alloc, 1000u) && (!inspect || inspect(&bar, state, place, lying != 0));
                im_scroll_bar_destroy(&bar);
                if (!drawn) return 0;
                ++count;
            }
        }
    }
    return count;
}
