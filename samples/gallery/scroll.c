/* A list that is longer and wider than its place, in an im_scroll_pane. Wheel, finger, keys, arrows, track, thumb and a screen
   reader all move the same offset, and the bars follow the user's settings. */
#include "scroll.h"
#include "layer.h"
#include "text.h"

#define U(n) ((im_fixed)((n) * IM_ONE))

static im_rect place_of(im_fixed width, im_fixed height) {
    return (im_rect){U(16), U(16), width - U(16), height - U(16)};
}

void gallery_scroll_look(gallery_scroll *page, const im_appearance *look, uint32_t now) {
    im_scroll_pane_set_appearance(&page->pane, look, now);
}

void gallery_scroll_place(gallery_scroll *page, im_fixed width, im_fixed height, im_fixed scale, uint32_t now) {
    im_scroll_pane_layout(&page->pane, place_of(width, height), U(GALLERY_LINE_WIDTH), U(GALLERY_LINES * GALLERY_LINE_HEIGHT), scale, now);
    (void)im_peer_set_bounds(&page->peers, page->list, page->pane.view.bounds);
}

bool gallery_scroll_open(gallery_scroll *page, im_allocator alloc, const im_appearance *look, const im_font *font) {
    static const char about[] = "40 lines";
    *page = (gallery_scroll){.alloc = alloc, .font = font};
    im_scroll_pane_init(&page->pane, &look->palette);
    page->pane.view.border = IM_ONE;
    gallery_scroll_look(page, look, 0u);
    if (im_peer_tree_init(&page->peers, alloc) != IM_PEER_OK) return false;
    im_peer_id window = IM_PEER_NONE, view = IM_PEER_NONE;
    const uint32_t seen = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT;
    const im_peer_desc all = {.role = IM_ROLE_WINDOW, .state_flags = seen, .explicit_name = "Scrolling", .automation_id = "ScrollPage"};
    const im_peer_desc list = {.role = IM_ROLE_TEXT, .state_flags = seen, .explicit_name = about, .automation_id = "Lines"};
    if (im_peer_create(&page->peers, IM_PEER_NONE, &all, &window) != IM_PEER_OK ||
        im_scroll_pane_create_peer(&page->pane, &page->peers, window, &view) != IM_PEER_OK ||
        im_peer_create(&page->peers, view, &list, &page->list) != IM_PEER_OK) return false;
    gallery_scroll_place(page, U(GALLERY_SCROLL_WIDTH), U(GALLERY_SCROLL_HEIGHT), IM_ONE, 0u);
    return true;
}

void gallery_scroll_close(gallery_scroll *page) {
    im_scroll_pane_destroy(&page->pane);
    im_peer_tree_destroy(&page->peers);
}

static im_fixed pixels(im_fixed at, im_fixed scale) { return (im_fixed)(((int64_t)at * scale) >> 16); }

/* "Line 7", and at every hundredth unit where that is, so that a movement to the side shows too. */
static size_t words(char out[16], const char *before, int number) {
    int n = 0;
    while (*before) out[n++] = *before++;
    if (number > 99) out[n++] = (char)('0' + number / 100);
    if (number > 9) out[n++] = (char)('0' + number / 10 % 10);
    out[n++] = (char)('0' + number % 10);
    out[n] = '\0';
    return (size_t)n;
}

bool gallery_scroll_draw(gallery_scroll *page, im_surface *surface, uint32_t now) {
    im_scroll_pane *pane = &page->pane;
    const bool moves = im_scroll_pane_step(pane, now); /* first, so that the last step of a movement is seen too */
    im_layer_ctx layers;
    const bool own = !surface->layers && im_layer_init(&layers, surface, page->alloc, 0u); /* what the content is clipped with */
    if (own) surface->layers = &layers;
    pane->view.background_argb = im_brush_over(&surface->palette, IM_BRUSH_CardBackgroundFillColorDefaultBrush, 0, IM_ONE, surface->scale);
    pane->view.border_argb = im_brush_over(&surface->palette, IM_BRUSH_CardStrokeColorDefaultBrush, 0, IM_ONE, surface->scale);
    const bool clipped = im_scroll_pane_begin(pane, surface, now);
    const im_rect seen = im_scroll_view_viewport(&pane->view);
    im_fixed left, top;
    im_scroll_view_origin(&pane->view, &left, &top);
    const uint32_t even = im_brush_over(&surface->palette, IM_BRUSH_SubtleFillColorSecondaryBrush, 0, IM_ONE, surface->scale);
    for (int i = 0; i < GALLERY_LINES; i++) {
        const im_fixed y = top + U(i * GALLERY_LINE_HEIGHT), below = y + U(GALLERY_LINE_HEIGHT);
        if (below <= seen.top || y >= seen.bottom) continue;
        const im_rect line = {pixels(left, surface->scale), pixels(y, surface->scale), pixels(left + U(GALLERY_LINE_WIDTH), surface->scale), pixels(below, surface->scale)};
        if (i % 2) im_fill_argb(surface, line, (im_radii){0}, even);
        for (int x = 0; page->font && x < GALLERY_LINE_WIDTH; x += 100) {
            char text[16];
            const size_t length = words(text, x ? "" : "Line ", x ? x : i + 1);
            const im_text_style style = {.font = page->font, .font_size = pixels(U(14), surface->scale), .max_width = pixels(U(96), surface->scale),
                                         .wrap = IM_TEXT_NO_WRAP, .kerning = true,
                                         .color = im_brush_over(&surface->palette, IM_BRUSH_TextFillColorPrimaryBrush, 0, IM_ONE, surface->scale)};
            im_text_layout layout;
            if (!im_text_layout_build(&layout, page->alloc, text, length, &style)) continue;
            (void)im_text_layout_draw(surface, page->alloc, &layout, &style, pixels(left + U(x + 12), surface->scale),
                                      pixels(y + U(GALLERY_LINE_HEIGHT / 2), surface->scale) - layout.height / 2);
            im_text_layout_destroy(&layout);
        }
    }
    (void)im_scroll_pane_end(pane, surface, page->alloc, clipped, now);
    if (own) {
        surface->layers = NULL;
        im_layer_destroy(&layers);
    }
    return moves;
}
