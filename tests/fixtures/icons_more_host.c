/* The second part of Impossible Symbols without Windows: compiled with the address and undefined behaviour checks where the
   host has them (tests/test_ui.py). Exits 0, or with the number of the first check that failed. */
#include <stdlib.h>
#include <string.h>
#include "icon.h"
#include "icon_more_data.h"

void add_more_icons_elsewhere(void);

static void *get(void *c, size_t n) { (void)c; return malloc(n ? n : 1); }
static void *more(void *c, void *p, size_t o, size_t n) { (void)c; (void)o; return realloc(p, n ? n : 1); }
static void drop(void *c, void *p, size_t n) { (void)c; (void)n; free(p); }

/* The pixels that drawing an identifier changes, or -1. */
static int drawn(im_icon_id id, int style, int px, bool box, uint32_t *out) {
    static uint32_t buf[20 * 20];
    im_allocator a = { get, more, drop, NULL };
    int n = px * px, changed = 0;
    for (int i = 0; i < n; i++) buf[i] = 0x00243040u;
    im_surface s = { buf, px, px, px, {IM_DARK, {0}}, IM_ONE, NULL, NULL, NULL, false };
    if (!im_icon_draw_ex(&s, a, id, (im_icon_style)style, (im_rect){0, 0, px * IM_ONE, px * IM_ONE}, 0xFFE8EEF5u, 0xFF0078D4u,
                         NULL, NULL, IM_ONE, IM_ONE, false, box)) return -1;
    for (int i = 0; i < n; i++) changed += buf[i] != 0x00243040u;
    if (out) memcpy(out, buf, (size_t)n * sizeof(*buf));
    return changed;
}

/* An identifier that is no symbol: the box when it is asked for, else nothing at all. */
static bool unknown(im_icon_id id) {
    return !im_icon_is_known(id) && !im_icon_has_style(id, IM_ICON_REGULAR) && !im_icon_should_mirror(id) &&
           drawn(id, 0, 20, true, NULL) > 20 && drawn(id, 0, 20, false, NULL) == 0;
}

int main(void) {
    static uint32_t before[20 * 20], after[20 * 20];
    const im_icon_id first = (im_icon_id)IM_ICON_COUNT, last = (im_icon_id)(IM_ICON_MORE_END - 1);
    const im_icon_id never[] = { IM_ICON_NONE, IM_ICON_MORE_END, IM_ICON_ID_LIMIT, (im_icon_id)-1 };
    if (last < first) return 1;
    if (!unknown(first) || !unknown(last)) return 2;
    for (int i = 0; i < 4; i++) if (!unknown(never[i])) return 3;
    im_icon_set_more(NULL);
    if (im_icon_is_known(first)) return 4;
    if (drawn(IM_ICON_SETTINGS, 1, 20, false, before) <= 0) return 5;

    im_icon_add_more();
    add_more_icons_elsewhere();
    for (int id = (int)first; id <= (int)last; id++) {
        if (!im_icon_is_known((im_icon_id)id) || !im_icon_has_style((im_icon_id)id, IM_ICON_REGULAR)) return 6;
        for (int style = 0; style < 3; style++)
            for (int px = 16; px <= 20; px += 4)
                if (drawn((im_icon_id)id, style, px, false, NULL) <= 0) return 7;
    }
    for (int i = 0; i < 4; i++) if (!unknown(never[i])) return 8;
    if (drawn(IM_ICON_SETTINGS, 1, 20, false, after) <= 0 || memcmp(before, after, sizeof(before)) != 0) return 9;
    return 0;
}
