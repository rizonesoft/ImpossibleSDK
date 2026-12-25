/* Plays what a hand did on a real ScrollBar to ui/controls/scroll_bar.c: "bar value most viewport" and then "act at wait what x y", whole
   milliseconds and 16.16 units. Says each new value with its time, and after each act where the bar and its thumb stand.
   It steps the bar when the clock of Windows moves, every 15.625 ms, as a window with a timer does. */
#include "ui/controls/scroll_bar.h"
#include <stdio.h>
#include <string.h>

static uint32_t now;

static void told(im_scroll_bar *bar, im_fixed value, IM_CONTEXT void *ctx) {
    (void)bar;
    (void)ctx;
    printf("told %u %d\n", (unsigned)now, value);
}

static void stands(const im_scroll_bar *bar) {
    im_rect thumb = {0};
    (void)im_scroll_bar_part_rect(bar, IM_SCROLL_BAR_THUMB, &thumb);
    printf("stands %d %d %d\n", bar->value, thumb.top, thumb.bottom - thumb.top);
}

int main(void) {
    static im_scroll_bar bar;
    static const im_palette palette;
    char line[256], what[8];
    long long value, most, viewport, x, y;
    unsigned at, wait;
    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "bar %lld %lld %lld", &value, &most, &viewport) == 3) {
            im_scroll_bar_init(&bar, &palette, false);
            bar.scrolled = told;
            (void)im_scroll_bar_set_range(&bar, 0, (im_fixed)most, (im_fixed)viewport);
            (void)im_scroll_bar_set_changes(&bar, 10 * IM_ONE, 100 * IM_ONE);
            (void)im_scroll_bar_set_value(&bar, (im_fixed)value);
            im_scroll_bar_layout(&bar, (im_rect){0, 0, 12 * IM_ONE, 200 * IM_ONE}, IM_ONE);
            im_scroll_bar_set_mode(&bar, IM_SCROLL_BAR_MOUSE_INDICATOR, 0u);
            stands(&bar);
        } else if (sscanf(line, "act %u %u %7s %lld %lld", &at, &wait, what, &x, &y) == 5) {
            now = at;
            const im_input_event e = {.kind = !strcmp(what, "down") ? IM_INPUT_POINTER_DOWN : !strcmp(what, "up") ? IM_INPUT_POINTER_UP : IM_INPUT_POINTER_MOVE,
                                      .dev_x = (im_fixed)x, .dev_y = (im_fixed)y, .pointer_id = 1u, .timestamp_ms = at};
            (void)im_scroll_bar_on_event(&bar, &e, IM_ONE, now);
            for (unsigned gone = 1; gone <= wait; gone++) {
                now = at + gone;
                if ((now * 8u) % 125u < 8u) (void)im_scroll_bar_step(&bar, now);
            }
            stands(&bar);
        } else return 2;
    }
    im_scroll_bar_destroy(&bar);
    return 0;
}
