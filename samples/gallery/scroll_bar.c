/* Gallery page for ScrollBar: each state of an upright and a lying bar, at the beginning, the middle and the end of its range. */
#include "ui/controls/scroll_bar.h"

/* Draws the bars and returns how many there are, or 0 when one could not be drawn. */
int gallery_page_scroll_bar(const im_palette *palette, im_surface *surface, im_allocator alloc, bool rtl) {
    enum { REST, GROWN, LINE, DISABLED, STATES };
    int count = 0;
    for (int state = 0; state < STATES; ++state) {
        for (int place = 0; place < 3; ++place) {
            for (int lying = 0; lying < 2; ++lying) {
                im_scroll_bar bar;
                im_scroll_bar_init(&bar, palette, lying != 0);
                im_scroll_bar_set_rtl(&bar, rtl);
                (void)im_scroll_bar_set_range(&bar, 0, 300 * IM_ONE, 100 * IM_ONE);
                (void)im_scroll_bar_set_value(&bar, 150 * place * IM_ONE);
                im_fixed x = (state * 160 + (lying ? 48 : place * 16)) * IM_ONE, y = lying ? place * 16 * IM_ONE : 0;
                im_rect at = {x, y, x + (lying ? 104 : 12) * IM_ONE, y + (lying ? 12 : 120) * IM_ONE};
                im_scroll_bar_layout(&bar, at, surface->scale);
                im_scroll_bar_set_mode(&bar, state == LINE ? IM_SCROLL_BAR_TOUCH_INDICATOR : IM_SCROLL_BAR_MOUSE_INDICATOR, 0u);
                im_scroll_bar_set_always_show(&bar, state == GROWN || state == DISABLED, 0u);
                im_scroll_bar_set_enabled(&bar, state != DISABLED, 0u);
                bool drawn = im_scroll_bar_draw(&bar, surface, alloc, 1000u);
                im_scroll_bar_destroy(&bar);
                if (!drawn) return 0;
                ++count;
            }
        }
    }
    return count;
}
