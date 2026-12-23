/* Plays what a hand did on a real ScrollView to ui/controls/scroll_view.c and says where it stands: one command a line,
   and an answer to each "at" and "key". Numbers are 16.16, times milliseconds. View 0 is played; view 1 lies around it once "outer" was said. */
#include <stdio.h>
#include <string.h>
#include "ui/controls/scroll_view.h"

int main(void) {
    static im_scroll_view views[2];
    static im_palette palette;
    static im_fixed points[1];
    char line[512], word[16];
    im_scroll_view *v = &views[0];
    im_scroller *s = &v->scroller;
    while (fgets(line, sizeof line, stdin)) {
        long long a[8] = {0};
        int at = 0, used = 0;
        if (sscanf(line, "%15s%n", word, &at) != 1) return 2;
        for (int n = 0; n < 8 && sscanf(line + at, "%lld%n", &a[n], &used) == 1; n++) at += used;
        int taken = 0;
        im_input_event e = {.pointer_id = 7u, .timestamp_ms = (uint32_t)a[0]};
        if (!strcmp(word, "init")) {
            for (int i = 0; i < 2; i++) im_scroll_view_init(&views[i], &palette);
        } else if (!strcmp(word, "size") || !strcmp(word, "outer")) {
            im_scroll_view *which = word[0] == 'o' ? &views[1] : v;
            im_scroll_view_layout(which, (im_rect){0, 0, (im_fixed)a[1], (im_fixed)a[2]}, (im_fixed)a[3], (im_fixed)a[4], (uint32_t)a[0]);
            if (which != v) { s->outer = &views[1].scroller; s->outer_y = (im_fixed)a[5]; }
        } else if (!strcmp(word, "set")) {
            s->zoom_enabled = a[1]; s->axis[0].enabled = a[2]; s->axis[1].enabled = a[3];
            s->axis[0].chain = s->axis[1].chain = (im_scroller_chain)a[4];
            im_scroll_view_set_rtl(v, a[5]);
            im_scroller_snap rows = {points, 0, 0, (im_fixed)a[6], 0, INT32_MAX, IM_SCROLLER_ALIGN_NEAR};
            im_scroller_set_snap(s, IM_SCROLLER_Y, &rows);
        } else if (!strcmp(word, "place")) {
            im_scroll_view_zoom_to(v, IM_ONE, 0, 0, false, (uint32_t)a[0]);
            im_scroller_stop(s);
            s->axis[0].offset = (im_fixed)a[1]; s->axis[1].offset = (im_fixed)a[2];
            im_scroll_view_scroll_to(&views[1], 0, (im_fixed)a[3], false, (uint32_t)a[0]);
        } else if (!strcmp(word, "touch") || !strcmp(word, "pen")) {
            e.device = word[0] == 't' ? IM_DEVICE_TOUCH : IM_DEVICE_PEN;
            e.kind = a[1] == 0 ? IM_INPUT_POINTER_DOWN : a[1] == 1 ? IM_INPUT_POINTER_MOVE : IM_INPUT_POINTER_UP;
            e.dev_x = (im_fixed)a[2]; e.dev_y = (im_fixed)a[3];
            taken = im_scroll_view_on_event(v, &e, IM_ONE);
        } else if (!strcmp(word, "wheel")) {
            e.kind = IM_INPUT_POINTER_WHEEL; e.pointer_id = 0u;
            e.wheel_dx = (int32_t)a[1]; e.wheel_dy = (int32_t)a[2]; e.mods = (uint32_t)a[3];
            e.dev_x = (im_fixed)a[4]; e.dev_y = (im_fixed)a[5];
            e.wheel_is_precise = (a[1] + a[2]) % 120 != 0;
            taken = im_scroll_view_on_event(v, &e, IM_ONE);
        } else if (!strcmp(word, "key")) {
            e.kind = IM_INPUT_KEY_DOWN; e.key = (int32_t)a[1]; e.mods = (uint32_t)a[2];
            taken = im_scroll_view_on_event(v, &e, IM_ONE);
        } else if (!strcmp(word, "to")) taken = im_scroll_view_scroll_to(v, (im_fixed)a[1], (im_fixed)a[2], true, (uint32_t)a[0]);
        else if (!strcmp(word, "zoom")) taken = im_scroll_view_zoom_to(v, (im_fixed)a[1], (im_fixed)a[2], (im_fixed)a[3], true, (uint32_t)a[0]);
        else if (!strcmp(word, "throw")) { im_scroller_drag_start(s, (uint32_t)a[0]); im_scroller_drag_end(s, (im_fixed)a[1], (im_fixed)a[2], (uint32_t)a[0]); }
        else if (!strcmp(word, "at")) {
            (void)im_scroll_view_step(v, (uint32_t)a[0]);
            (void)im_scroll_view_step(&views[1], (uint32_t)a[0]);
        } else return 2;
        if (!strcmp(word, "at") || !strcmp(word, "key")) printf("%s %d %d %d %d %d\n", word, taken, s->axis[0].offset, s->axis[1].offset, s->zoom, views[1].scroller.axis[1].offset);
    }
    return 0;
}
