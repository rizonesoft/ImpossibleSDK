/* Gallery page for InfoBadge: a row for each kind, with a dot, a number and its symbol,
   and a badge on the corner of an element. */
#include "ui/controls/info_badge.h"

/* Draws the page at (0, 0) and returns the number of badges on it, or 0 when one could not be drawn. */
int gallery_page_info_badge(const im_palette *palette, im_surface *surface, const im_font *font, im_allocator alloc, bool rtl) {
    im_info_badge badge;
    im_info_badge_options o = {.alloc = alloc, .palette = *palette, .font = font, .text_scale = 100, .flow_rtl = rtl};
    int drawn = 0;
    for (int kind = IM_INFO_BADGE_DEFAULT; kind <= IM_INFO_BADGE_CRITICAL; ++kind) {
        for (int state = 0; state < 4; ++state) {
            im_info_badge_init(&badge);
            o.kind = (im_info_badge_kind)kind;
            o.value = state == 1 ? 3 + 9 * kind : IM_INFO_BADGE_NO_VALUE;
            o.symbol = state == 2 && kind != IM_INFO_BADGE_DEFAULT;
            o.icon = state == 2 ? IM_ICON_ACCEPT : IM_ICON_NONE;
            o.letter = state == 3 ? '!' : 0;
            im_rect cell = {40 * state * IM_ONE, 24 * kind * IM_ONE,
                            40 * (state + 1) * IM_ONE, 24 * (kind + 1) * IM_ONE};
            im_fixed margin[4] = {4 * IM_ONE, 4 * IM_ONE, 4 * IM_ONE, 4 * IM_ONE};
            if (!im_info_badge_update(&badge, &o, 0) || !im_info_badge_attach(&badge, cell, IM_INFO_BADGE_TOP_START, margin) ||
                !im_info_badge_draw(&badge, surface)) return 0;
            ++drawn;
        }
    }
    /* On an element: a long number, shortened, in each corner. */
    im_fixed scale = surface->scale;
    im_rect element = {176 * IM_ONE, 16 * IM_ONE, 296 * IM_ONE, 80 * IM_ONE};
    im_fixed radius = (im_fixed)((int64_t)4 * scale);
    im_rect pixels = {(im_fixed)((int64_t)element.left * scale / IM_ONE), (im_fixed)((int64_t)element.top * scale / IM_ONE),
                      (im_fixed)((int64_t)element.right * scale / IM_ONE), (im_fixed)((int64_t)element.bottom * scale / IM_ONE)};
    im_fill(surface, pixels, (im_radii){radius, radius, radius, radius}, IM_BRUSH_ButtonBackground);
    for (int corner = IM_INFO_BADGE_TOP_END; corner <= IM_INFO_BADGE_BOTTOM_START; ++corner) {
        im_info_badge_init(&badge);
        o.kind = IM_INFO_BADGE_CRITICAL;
        o.value = 128;
        o.most = 99;
        o.symbol = false;
        o.icon = IM_ICON_NONE;
        o.letter = 0;
        if (!im_info_badge_update(&badge, &o, 0) ||
            !im_info_badge_attach(&badge, element, (im_info_badge_corner)corner, NULL) ||
            !im_info_badge_draw(&badge, surface)) return 0;
        ++drawn;
    }
    return drawn;
}
