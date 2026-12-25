/* A list that is longer and wider than its place, in an im_scroll_pane. Wheel, finger, keys, arrows, track, thumb and a screen
   reader all move the same offset, and the bars follow the user's settings. */
#include "scroll.h"
#include "layer.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
#define LINE_STATE (IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT)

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

/* A screen reader finds each line where it is drawn, and hears that one is out of sight. */
static void place_lines(gallery_scroll *page) {
    const im_rect seen = im_scroll_view_viewport(&page->pane.view);
    im_scroll_view_origin(&page->pane.view, &page->left, &page->top);
    for (int i = 0; i < GALLERY_LINES; i++) {
        const im_fixed y = page->top + U(i * GALLERY_LINE_HEIGHT);
        const im_rect line = {page->left, y, page->left + U(GALLERY_LINE_WIDTH), y + U(GALLERY_LINE_HEIGHT)};
        (void)im_peer_set_bounds(&page->peers, page->lines[i], line);
        (void)im_peer_set_state_flags(&page->peers, page->lines[i], LINE_STATE | (line.bottom <= seen.top || line.top >= seen.bottom ? IM_PEER_STATE_OFFSCREEN : 0u));
    }
}

static im_text_style style_of(const gallery_scroll *page, im_fixed scale) {
    return (im_text_style){.font = page->font, .font_size = pixels(U(14), scale), .max_width = pixels(U(96), scale), .wrap = IM_TEXT_NO_WRAP, .kerning = true};
}

static void forget_texts(gallery_scroll *page) {
    for (int i = 0; i < GALLERY_LINES; i++) im_text_layout_destroy(&page->names[i]);
    for (int i = 0; i < GALLERY_COLUMNS; i++) im_text_layout_destroy(&page->columns[i]);
    page->laid_out = 0;
}

static void lay_out_texts(gallery_scroll *page, im_fixed scale) {
    if (!page->font || page->laid_out == scale) return;
    forget_texts(page);
    const im_text_style style = style_of(page, scale);
    char text[16];
    bool all = true;
    for (int i = 0; i < GALLERY_LINES; i++, page->layouts++) {
        const size_t length = words(text, "Line ", i + 1);
        all &= im_text_layout_build(&page->names[i], page->alloc, text, length, &style);
    }
    for (int i = 1; i < GALLERY_COLUMNS; i++, page->layouts++) {
        const size_t length = words(text, "", i * 100);
        all &= im_text_layout_build(&page->columns[i], page->alloc, text, length, &style);
    }
    page->laid_out = all ? scale : 0; /* what found no memory is tried again with the next frame */
}

static im_rect place_of(im_fixed width, im_fixed height) {
    return (im_rect){U(16), U(16), width - U(16), height - U(16)};
}

void gallery_scroll_look(gallery_scroll *page, const im_appearance *look, uint32_t now) {
    im_scroll_pane_set_appearance(&page->pane, look, now);
}

void gallery_scroll_place(gallery_scroll *page, im_fixed width, im_fixed height, im_fixed scale, uint32_t now) {
    im_scroll_pane_layout(&page->pane, place_of(width, height), U(GALLERY_LINE_WIDTH), U(GALLERY_LINES * GALLERY_LINE_HEIGHT), scale, now);
    (void)im_peer_set_bounds(&page->peers, page->list, page->pane.view.bounds);
    place_lines(page);
}

bool gallery_scroll_open(gallery_scroll *page, im_allocator alloc, const im_appearance *look, const im_font *font) {
    static const char about[] = "40 lines";
    *page = (gallery_scroll){.alloc = alloc, .font = font};
    im_scroll_pane_init(&page->pane, &look->palette);
    page->pane.view.border = IM_ONE;
    gallery_scroll_look(page, look, 0u);
    if (im_peer_tree_init(&page->peers, alloc) != IM_PEER_OK) return false;
    im_peer_id window = IM_PEER_NONE, view = IM_PEER_NONE;
    const uint32_t seen = LINE_STATE;
    const im_peer_desc all = {.role = IM_ROLE_WINDOW, .state_flags = seen, .explicit_name = "Scrolling", .automation_id = "ScrollPage"};
    const im_peer_desc list = {.role = IM_ROLE_LIST, .state_flags = seen, .explicit_name = about, .automation_id = "Lines"};
    if (im_peer_create(&page->peers, IM_PEER_NONE, &all, &window) != IM_PEER_OK ||
        im_scroll_pane_create_peer(&page->pane, &page->peers, window, &view) != IM_PEER_OK ||
        im_peer_create(&page->peers, view, &list, &page->list) != IM_PEER_OK) return false;
    for (int i = 0; i < GALLERY_LINES; i++) {
        char name[16];
        (void)words(name, "Line ", i + 1);
        const im_peer_desc line = {.role = IM_ROLE_LISTITEM, .state_flags = seen, .explicit_name = name, .position_in_set = i + 1, .size_of_set = GALLERY_LINES};
        if (im_peer_create(&page->peers, page->list, &line, &page->lines[i]) != IM_PEER_OK) return false;
    }
    gallery_scroll_place(page, U(GALLERY_SCROLL_WIDTH), U(GALLERY_SCROLL_HEIGHT), IM_ONE, 0u);
    return true;
}

void gallery_scroll_close(gallery_scroll *page) {
    im_scroll_pane_destroy(&page->pane);
    im_peer_tree_destroy(&page->peers);
    forget_texts(page);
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
    if (left != page->left || top != page->top) place_lines(page);
    lay_out_texts(page, surface->scale);
    im_text_style style = style_of(page, surface->scale);
    style.color = im_brush_over(&surface->palette, IM_BRUSH_TextFillColorPrimaryBrush, 0, IM_ONE, surface->scale);
    const uint32_t even = im_brush_over(&surface->palette, IM_BRUSH_SubtleFillColorSecondaryBrush, 0, IM_ONE, surface->scale);
    for (int i = 0; i < GALLERY_LINES; i++) {
        const im_fixed y = top + U(i * GALLERY_LINE_HEIGHT), below = y + U(GALLERY_LINE_HEIGHT);
        if (below <= seen.top || y >= seen.bottom) continue;
        const im_rect line = {pixels(left, surface->scale), pixels(y, surface->scale), pixels(left + U(GALLERY_LINE_WIDTH), surface->scale), pixels(below, surface->scale)};
        if (i % 2) im_fill_argb(surface, line, (im_radii){0}, even);
        for (int n = 0; page->font && n < GALLERY_COLUMNS; n++) {
            const im_text_layout *text = n ? &page->columns[n] : &page->names[i];
            if (!text->line_count) continue;
            (void)im_text_layout_draw(surface, page->alloc, text, &style, pixels(left + U(100 * n + 12), surface->scale),
                                      pixels(y + U(GALLERY_LINE_HEIGHT / 2), surface->scale) - text->height / 2);
        }
    }
    (void)im_scroll_pane_end(pane, surface, page->alloc, clipped, now);
    if (own) {
        surface->layers = NULL;
        im_layer_destroy(&layers);
    }
    return moves;
}
