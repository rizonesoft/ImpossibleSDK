/* Check boxes at work: one with two states, one with three, one that waits for the first and says so, and a list with a box for all of it. */
#include "samples/gallery/check_box.h"
#include "ui/controls/check_box.h"
#include "text.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
#define WHY "Turn on Check spelling first"

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

static void spelling_changed(im_button *button, im_button_check check, IM_CONTEXT void *context) {
    gallery_check_box *page = context;
    const bool on = check == IM_BUTTON_ON;
    (void)button;
    im_button_set_enabled(&page->boxes[GALLERY_CORRECT].button, on, page->now);
    (void)im_peer_set_help_text(&page->peers, page->ids[GALLERY_CORRECT], on ? "" : WHY, on ? 0u : sizeof WHY - 1u);
}

/* "2 of 3 selected", for the page and for a screen reader. */
static void count_in_words(im_check_box *box, uint32_t on, uint32_t all, char *out, size_t cap, IM_CONTEXT void *context) {
    static const char rest[] = " of 0 selected";
    (void)box; (void)context;
    if (cap < sizeof rest + 1u) return;
    out[0] = (char)('0' + on);
    for (size_t i = 0; i < sizeof rest; i++) out[i + 1u] = rest[i];
    out[5] = (char)('0' + all);
}

static int which(const gallery_check_box *page, const im_node *node) {
    for (int i = 0; i < GALLERY_CHECKS; i++) if (node && page->nodes[i] == node) return i;
    return -1;
}

static void focus_changed(im_node *old, im_node *now, im_focus_state how, IM_CONTEXT void *context) {
    gallery_check_box *page = context;
    const int from = which(page, old), to = which(page, now);
    (void)how;
    if (from >= 0) im_button_on_focus_lost(&page->boxes[from].button, page->now);
    (void)im_peer_set_focus(&page->peers, to >= 0 ? page->ids[to] : IM_PEER_NONE);
    page->repaint = true;
}

static im_fixed scaled(im_fixed value, im_fixed scale) { return (im_fixed)(((int64_t)value * scale + IM_ONE / 2) / IM_ONE); }
static im_fixed most(im_fixed a, im_fixed b) { return a > b ? a : b; }

static im_text_style beside(const gallery_check_box *page, const im_palette *palette, im_fixed scale) {
    return (im_text_style){.font = page->font, .font_size = scaled(scaled(im_value(palette, IM_VALUE_ControlContentThemeFontSize)[0], page->text_scale), scale),
                           .wrap = IM_TEXT_NO_WRAP, .kerning = true};
}

static const char *const words[] = {"Mistakes are underlined", "Nothing is checked", "Plain text", "All of it", "Only bold and italic", WHY,
                                    "Mistakes are corrected", "Mistakes stay", "3 of 3 selected"};
enum { UNDERLINED, UNCHECKED, PLAIN, ALL_OF_IT, SOME_OF_IT, FIRST, CORRECTED, STAY, WORDS = sizeof words / sizeof *words };

static void size_texts(gallery_check_box *page, im_fixed text_scale) {
    page->text_scale = text_scale;
    for (int i = 0; i < GALLERY_CHECKS; i++) im_check_box_set_text_scale(&page->boxes[i], text_scale);
}

/* Put every box where the size of the text leaves it room, the words beside them, and the peers with them. All is measured before anything
   moves: false without memory, and then the page is as it was, for the size its texts had. */
static bool arrange(gallery_check_box *page, const im_palette *palette, im_fixed text_scale) {
    const im_fixed before = page->text_scale;
    im_fixed tall[GALLERY_CHECKS];
    size_texts(page, text_scale);
    im_fixed beside_width = 0, beside_height = 0, right = U(220), top = U(24), wide, high;
    const im_text_style style = beside(page, palette, IM_ONE);
    for (int i = 0; page->font && i < WORDS; i++) {
        im_text_layout layout;
        if (!im_text_layout_build(&layout, page->alloc, words[i], length(words[i]), &style)) goto without_memory;
        beside_width = most(beside_width, layout.width);
        beside_height = most(beside_height, layout.height);
        im_text_layout_destroy(&layout);
    }
    for (int i = 0; i < GALLERY_CHECKS; i++) {
        if (!im_check_box_measure(&page->boxes[i], page->alloc, 0, IM_ONE, &wide, &high)) goto without_memory;
        tall[i] = most(high, i <= GALLERY_ALL ? beside_height : 0);
        right = most(right, U(i > GALLERY_ALL ? 52 : 24) + wide);
    }
    for (int i = 0; i < GALLERY_CHECKS; i++) {
        page->nodes[i]->absolute_rect = (im_rect){U(i > GALLERY_ALL ? 52 : 24), top, right, top + tall[i]};
        if (im_peer_set_bounds(&page->peers, page->ids[i], page->nodes[i]->absolute_rect) != IM_PEER_OK) return false;
        top += tall[i] + U(8);
    }
    page->words = right + U(20);
    page->width = most(U(GALLERY_CHECKS_WIDTH), (page->words + beside_width + U(24) + IM_ONE - 1) & ~(IM_ONE - 1));
    page->height = most(U(GALLERY_CHECKS_HEIGHT), (top + U(12) + IM_ONE - 1) & ~(IM_ONE - 1));
    page->tree.root->absolute_rect = (im_rect){0, 0, page->width, page->height};
    return im_peer_set_bounds(&page->peers, page->window, page->tree.root->absolute_rect) == IM_PEER_OK;
without_memory:
    size_texts(page, before);
    return false;
}

static bool routed(im_routed_event *event, IM_CONTEXT void *context) {
    gallery_check_box *page = context;
    const int i = which(page, event->current_target);
    bool paint = false;
    const bool taken = i >= 0 && im_check_box_handle_event(&page->boxes[i], &event->input, page->nodes[i]->absolute_rect, page->router.scale,
                                                           &page->focus, page->now, &paint);
    page->repaint |= paint || taken;
    return taken;
}

bool gallery_page_check_box(gallery_check_box *page, im_allocator alloc, const im_appearance *look, const im_font *font) {
    static const char *const labels[] = {"Check spelling", "Keep the format", "Correct as I type", "Send with the letter", "Pictures", "Sources", "Notes"};
    *page = (gallery_check_box){.alloc = alloc, .font = font, .text_scale = im_scale_text_size(IM_ONE, look->text_scale_percent)};
    for (int i = 0; i < GALLERY_CHECKS; i++) im_check_box_init(&page->boxes[i], &look->palette);
    if (!im_tree_init(&page->tree, alloc)) return false;
    im_node *root = page->tree.root = im_tree_create_node(&page->tree, IM_ELEM_CANVAS, "CheckBoxPage");
    bool ok = root && im_peer_tree_init(&page->peers, alloc) == IM_PEER_OK && im_focus_init(&page->focus, &page->tree) &&
              im_input_router_init(&page->router, &page->tree, &page->focus, IM_ONE);
    if (!ok) return false;
    root->absolute_rect = (im_rect){0, 0, U(GALLERY_CHECKS_WIDTH), U(GALLERY_CHECKS_HEIGHT)};
    page->focus.on_focus_changed = focus_changed;
    page->focus.on_focus_ctx = page;
    im_input_router_set_handler(&page->router, routed, page);

    const im_peer_desc about = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT,
                                .bounds = root->absolute_rect, .explicit_name = "Check boxes", .automation_id = "CheckBoxPage", .ui_node = root};
    ok = im_peer_create(&page->peers, IM_PEER_NONE, &about, &page->window) == IM_PEER_OK;
    page->boxes[GALLERY_ALL].on_count = count_in_words;
    for (int i = 0; ok && i < GALLERY_CHECKS; i++) {
        im_check_box *box = &page->boxes[i];
        im_node *node = im_tree_create_node(&page->tree, IM_ELEM_BUTTON, "check box");
        ok = node && im_tree_append_child(&page->tree, root, node);
        if (!ok) {
            im_tree_destroy_subtree(&page->tree, node); /* it hangs under nothing that the tree would take along */
            break;
        }
        page->nodes[i] = node;
        im_check_box_attach_node(box, node, &look->palette);
        if (i > GALLERY_ALL) (void)im_check_box_set_parent(box, &page->boxes[GALLERY_ALL], 0u);
        ok = im_check_box_set_label(box, font, labels[i], length(labels[i])) &&
             im_check_box_create_peer(box, &page->peers, page->window, &page->ids[i]) == IM_PEER_OK;
    }
    im_button_set_three_state(&page->boxes[GALLERY_FORMAT].button, true);
    page->boxes[GALLERY_SPELLING].button.on_checked = spelling_changed;
    page->boxes[GALLERY_SPELLING].button.on_checked_ctx = page;
    im_button_set_enabled(&page->boxes[GALLERY_CORRECT].button, false, 0u);
    return ok && gallery_check_box_look(page, look, 0u) && im_peer_set_help_text(&page->peers, page->ids[GALLERY_CORRECT], WHY, sizeof WHY - 1u) == IM_PEER_OK;
}

/* Also for a page that did not open. */
void gallery_check_box_close(gallery_check_box *page) {
    for (int i = 0; i < GALLERY_CHECKS; i++) im_check_box_destroy(&page->boxes[i]);
    im_input_router_destroy(&page->router);
    im_focus_destroy(&page->focus);
    im_peer_tree_destroy(&page->peers);
    im_tree_destroy(&page->tree);
}

bool gallery_check_box_look(gallery_check_box *page, const im_appearance *look, uint32_t now) {
    for (int i = 0; i < GALLERY_CHECKS; i++) {
        (void)im_button_refresh_theme(&page->boxes[i].button, &look->palette, now);
        im_button_set_reduced_motion(&page->boxes[i].button, look->reduced_animation, now);
    }
    im_input_router_apply_appearance(&page->router, look);
    page->behind = !arrange(page, &look->palette, im_scale_text_size(IM_ONE, look->text_scale_percent));
    return !page->behind;
}

bool gallery_check_box_input(gallery_check_box *page, const im_input_event *event) {
    page->now = event->timestamp_ms;
    page->repaint = false;
    const im_input_result result = im_input_route(&page->router, event);
    if (event->kind == IM_INPUT_FOCUS_LOST) {
        for (int i = 0; i < GALLERY_CHECKS; i++) im_button_on_focus_lost(&page->boxes[i].button, page->now);
        page->repaint = true;
    }
    return page->repaint || result.needs_repaint;
}

bool gallery_check_box_next(const gallery_check_box *page, uint32_t now, uint32_t *delay) {
    bool any = false;
    for (int i = 0; i < GALLERY_CHECKS; i++) {
        uint32_t one = 0u;
        if (!im_check_box_next_delay_ms(&page->boxes[i], now, &one)) continue;
        if (!any || one < *delay) *delay = one;
        any = true;
    }
    if (page->behind && (!any || *delay > 250u)) *delay = 250u;
    return any || page->behind;
}

const char *gallery_check_box_says(gallery_check_box *page, int box, char *out, size_t cap) {
    uint32_t on, all;
    switch (box) {
    case GALLERY_SPELLING: return im_check_box_check(&page->boxes[box]) == IM_BUTTON_ON ? words[UNDERLINED] : words[UNCHECKED];
    case GALLERY_FORMAT: return words[PLAIN + im_check_box_check(&page->boxes[box])];
    case GALLERY_CORRECT: return !page->boxes[box].button.is_enabled ? words[FIRST] : im_check_box_check(&page->boxes[box]) == IM_BUTTON_ON ? words[CORRECTED] : words[STAY];
    case GALLERY_ALL:
        im_check_box_count(&page->boxes[box], &on, &all);
        out[0] = 0;
        count_in_words(&page->boxes[box], on, all, out, cap, NULL);
        return out;
    default: return "";
    }
}

void gallery_check_box_draw(gallery_check_box *page, im_surface *surface, uint32_t now) {
    const uint32_t ink = im_brush_over(&surface->palette, IM_BRUSH_TextFillColorSecondaryBrush, 0, IM_ONE, surface->scale);
    for (int i = 0; i < GALLERY_CHECKS; i++) {
        const im_rect r = page->nodes[i]->absolute_rect;
        (void)im_check_box_draw(&page->boxes[i], surface, (im_rect){scaled(r.left, surface->scale), scaled(r.top, surface->scale),
                                scaled(r.right, surface->scale), scaled(r.bottom, surface->scale)}, page->alloc, now);
        char room[IM_CHECK_BOX_COUNT_TEXT];
        const char *text = gallery_check_box_says(page, i, room, sizeof room);
        if (!page->font || !text[0]) continue;
        im_text_style style = beside(page, &surface->palette, surface->scale);
        style.color = ink;
        im_text_layout layout;
        if (!im_text_layout_build(&layout, page->alloc, text, length(text), &style)) continue;
        (void)im_text_layout_draw(surface, page->alloc, &layout, &style, scaled(page->words, surface->scale),
                                  scaled(r.top + U(5), surface->scale)); /* on the line of the label, which stands as far below the edge */
        im_text_layout_destroy(&layout);
    }
}
