/* Reads one command a line for ui/scroller.c and answers with one line. Numbers are 16.16; view 0 lies in view 1. */
#include <stdio.h>
#include <string.h>
#include "ui/scroller.h"

int main(void) {
    static im_fixed values[2][2][64];
    im_scroller views[2];
    char line[4096], word[16];
    for (int i = 0; i < 2; i++) im_scroller_init(&views[i]);
    while (fgets(line, sizeof line, stdin)) {
        long long a[80] = {0};
        int n = 0, used = 0, at = 0, view = 0;
        if (sscanf(line, "%15s %d%n", word, &view, &at) != 2 || view < 0 || view > 1) return 2;
        while (n < 80 && sscanf(line + at, "%lld%n", &a[n], &used) == 1) { at += used; n++; }
        im_scroller *s = &views[view];
        long long r = 0;
        if (!strcmp(word, "init")) im_scroller_init(s);
        else if (!strcmp(word, "outer")) { s->outer = &views[1]; s->outer_x = (im_fixed)a[0]; s->outer_y = (im_fixed)a[1]; }
        else if (!strcmp(word, "size")) im_scroller_resize(s, (im_fixed)a[0], (im_fixed)a[1], (im_fixed)a[2], (im_fixed)a[3]);
        else if (!strcmp(word, "set")) {
            s->rtl = a[0]; s->reduced_motion = a[1]; s->zoom_enabled = a[2];
            s->axis[0].enabled = a[3]; s->axis[1].enabled = a[4]; s->enabled = !a[5];
        } else if (!strcmp(word, "chain")) s->axis[a[0]].chain = (im_scroller_chain)a[1];
        else if (!strcmp(word, "ratio")) { s->axis[0].anchor_ratio = (im_fixed)a[0]; s->axis[1].anchor_ratio = (im_fixed)a[1]; }
        else if (!strcmp(word, "snap")) {
            /* axis align first interval start end values... */
            for (int i = 6; i < n && i < 70; i++) values[view][a[0]][i - 6] = (im_fixed)a[i];
            im_scroller_snap snap = {values[view][a[0]], n > 6 ? (size_t)(n - 6) : 0, (im_fixed)a[2], (im_fixed)a[3], (im_fixed)a[4], (im_fixed)a[5], (im_scroller_align)a[1]};
            im_scroller_set_snap(s, (int)a[0], &snap);
        } else if (!strcmp(word, "older")) { s->notch = (im_fixed)a[0]; s->brake = (im_fixed)a[1]; }
        else if (!strcmp(word, "reach")) { im_scroller_snap snap = s->axis[a[0]].snap; snap.reach = (im_fixed)a[1]; im_scroller_set_snap(s, (int)a[0], &snap); }
        else if (!strcmp(word, "change")) r = im_scroller_change(s, (int)a[0], (im_fixed)a[1], (uint32_t)a[2]);
        else if (!strcmp(word, "recount")) im_scroller_recount(s, (int)a[0], (im_fixed)a[1]);
        else if (!strcmp(word, "snapped")) r = im_scroller_snapped(s, (int)a[0], (im_fixed)a[1]);
        else if (!strcmp(word, "place")) r = im_scroller_place(s, (int)a[0], a[1]);
        else if (!strcmp(word, "to")) r = im_scroller_to(s, (im_fixed)a[0], (im_fixed)a[1], (unsigned)a[2], (uint32_t)a[3]);
        else if (!strcmp(word, "by")) r = im_scroller_by(s, (im_fixed)a[0], (im_fixed)a[1], (unsigned)a[2], (uint32_t)a[3]);
        else if (!strcmp(word, "zoom")) r = im_scroller_zoom(s, (im_fixed)a[0], (im_fixed)a[1], (im_fixed)a[2], a[3], (uint32_t)a[4]);
        else if (!strcmp(word, "key")) r = im_scroller_take_key(s, (im_scroller_key)a[0], (uint32_t)a[1]);
        else if (!strcmp(word, "wheel")) r = im_scroller_take_wheel(s, (int32_t)a[0], (int32_t)a[1], a[4], (im_fixed)a[5], (im_fixed)a[6], (uint32_t)a[7]);
        else if (!strcmp(word, "down")) im_scroller_drag_start(s, (uint32_t)a[0]);
        else if (!strcmp(word, "drag")) r = im_scroller_drag(s, (im_fixed)a[0], (im_fixed)a[1]);
        else if (!strcmp(word, "up")) im_scroller_drag_end(s, (im_fixed)a[0], (im_fixed)a[1], (uint32_t)a[2]);
        else if (!strcmp(word, "view")) {
            im_scroller_view_options o = {(im_fixed)a[4], (im_fixed)a[5], (im_fixed)a[6], (im_fixed)a[7], a[8], a[9]};
            r = im_scroller_into_view(s, (im_rect){(im_fixed)a[0], (im_fixed)a[1], (im_fixed)a[2], (im_fixed)a[3]}, &o, (uint32_t)a[10]);
        } else if (!strcmp(word, "pick")) {
            im_scroller_anchor places[16];
            for (int i = 0; i < n / 4 && i < 16; i++) places[i] = (im_scroller_anchor){(im_fixed)a[4*i], (im_fixed)a[4*i + 1], (im_fixed)a[4*i + 2], (im_fixed)a[4*i + 3]};
            r = im_scroller_pick_anchor(s, places, (size_t)(n / 4));
        } else if (!strcmp(word, "keep")) {
            im_scroller_anchor was = {(im_fixed)a[0], (im_fixed)a[1], (im_fixed)a[2], (im_fixed)a[3]}, is = {(im_fixed)a[4], (im_fixed)a[5], (im_fixed)a[6], (im_fixed)a[7]};
            im_scroller_keep_anchor(s, &was, &is);
        } else if (!strcmp(word, "step")) r = im_scroller_step(s, (uint32_t)a[0]);
        else if (!strcmp(word, "stop")) im_scroller_stop(s);
        else if (strcmp(word, "read")) return 2;
        printf("%lld %d %d %d %d %d %d\n", r, s->axis[0].offset, s->axis[1].offset, s->zoom, im_scroller_max(s, 0), im_scroller_max(s, 1),
               s->axis[0].motion != IM_SCROLLER_REST || s->axis[1].motion != IM_SCROLLER_REST || s->zooming);
        fflush(stdout);
    }
    return 0;
}
