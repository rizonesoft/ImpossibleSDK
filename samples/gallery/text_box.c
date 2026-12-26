/* Text boxes at work, and one in each state of its template. */
#include "samples/gallery/text_box.h"
#include "ui/controls/text_box.h"

static bool is(const char *a, const char *b) {
    while (*a && *a == *b) ++a, ++b;
    return *a == *b;
}

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) ++n;
    return n;
}

/* The state named, as VisualStateManager.GoToState sets it: it alone, on a box that has no focus and so no caret. */
static bool show_state(im_text_box *tb, const char *state) {
    if (is(state, "Normal") || is(state, "ButtonCollapsed")) return true;
    if (is(state, "Disabled")) im_text_box_set_enabled(tb, false, 0u);
    else if (is(state, "PointerOver")) (void)im_text_box_set_hover(tb, true, 0u);
    else if (is(state, "Focused") || is(state, "ButtonVisible")) im_text_box_set_focus(tb, true, 0u);
    else return false;
    return true;
}

bool gallery_page_text_box(im_surface *s, im_allocator alloc, const gallery_text_box *show, im_fixed left, im_fixed top, im_fixed width,
                           bool (*inspect)(im_text_box *)) {
    im_text_box tb;
    if (!s || !show || !show->text || !show->state || width <= 0 || !im_text_box_init(&tb, alloc, NULL, &s->palette)) return false;
    im_text_box_set_font(&tb, show->font, 0);
    im_text_box_set_labels(&tb, show->header, show->placeholder, show->description);
    im_text_box_set_rtl(&tb, show->rtl);
    im_text_box_set_lines(&tb, show->many_lines, show->wrap, 0u);
    bool ok = im_text_box_set_text(&tb, show->text, length(show->text), 0u) && show_state(&tb, show->state);
    const im_fixed high = im_text_box_height(&tb, width, s->scale);
    const im_rect at = {left, top, left + width, top + high};
    im_text_box_layout(&tb, at, s->scale, 0u);
    if (is(show->state, "ButtonVisible")) {
        (void)im_engine_states_go_to(&tb.sm, "Normal", 0u);
        tb.focused = false;
    } else if (is(show->state, "Focused")) {
        tb.blink.visible = false;
        if (tb.clear_visible) {
            tb.focused = false; /* so that the text has the width that it has without the button */
            im_text_box_layout(&tb, at, s->scale, 0u);
            (void)im_engine_states_go_to(&tb.sm, "Focused", 0u);
            tb.focused = true;
        }
    }
    im_text_box_draw(&tb, s, 1000u);
    ok = ok && (!inspect || inspect(&tb));
    im_text_box_destroy(&tb);
    return ok;
}

#define U(n) ((im_fixed)((n) * IM_ONE))

static int which(const gallery_texts *page, const im_node *node) {
    for (int i = 0; i < GALLERY_TEXTS; i++) if (node && page->nodes[i] == node) return i;
    return -1;
}

/* Each time the name changes, the program greets it below the box. */
static void name_changed(im_text_box *tb, IM_CONTEXT void *context) {
    gallery_texts *page = context;
    static const char hello[] = "Hello, ";
    uint32_t n = 0, from = 0, to = tb->edit.len;
    while (hello[n]) page->greeting[n] = hello[n], n++;
    if (to > sizeof page->greeting - 2u - n) to = im_breaks_prev_grapheme(tb->edit.text, tb->edit.len, (uint32_t)(sizeof page->greeting - 1u) - n);
    while (from < to) page->greeting[n++] = tb->edit.text[from++];
    page->greeting[n] = '\0';
    im_text_box_set_labels(tb, "Name", "Type a name", to ? page->greeting : NULL);
}

static bool no_digit(IM_CONTEXT void *context, const char *utf8, size_t len) {
    (void)context;
    for (size_t i = 0; i < len; i++) if (utf8[i] >= '0' && utf8[i] <= '9') return false;
    return true;
}

static bool chosen(im_menu *menu, im_menu_action action, size_t index, IM_CONTEXT void *context) {
    gallery_texts *page = context;
    im_command *command = action == IM_MENU_EXECUTE ? page->menu_commands[index] : NULL;
    im_menu_close(menu);
    page->repaint = true;
    return !command || im_command_execute(command, NULL);
}

static void menu_wanted(im_text_box *tb, im_fixed x, im_fixed y, const im_menu_item *items, im_command *const *commands, size_t count, IM_CONTEXT void *context) {
    gallery_texts *page = context;
    (void)tb;
    page->menu_commands = commands;
    page->menu_x = x, page->menu_y = y;
    if (!im_menu_show(&page->menu, &page->menu_options, items, count, page->menu_rows, chosen, page)) return;
    if (page->menu_x > U(GALLERY_TEXTS_WIDTH) - page->menu.layout.width) page->menu_x = U(GALLERY_TEXTS_WIDTH) - page->menu.layout.width;
    if (page->menu_y > U(GALLERY_TEXTS_HEIGHT) - page->menu.layout.height) page->menu_y = U(GALLERY_TEXTS_HEIGHT) - page->menu.layout.height;
    im_peer_id peer;
    if (im_menu_create_peer(&page->menu, &page->peers, page->window, &peer) == IM_PEER_OK) (void)im_menu_sync_peers(&page->menu, page->menu_x, page->menu_y);
    page->repaint = true;
}

static void focus_changed(im_node *old, im_node *now, im_focus_state how, IM_CONTEXT void *context) {
    gallery_texts *page = context;
    const int from = which(page, old), to = which(page, now);
    (void)how;
    if (from >= 0) im_text_box_set_focus(&page->boxes[from], false, page->now);
    if (to >= 0) im_text_box_set_focus(&page->boxes[to], true, page->now);
    page->repaint = true;
}

static bool routed(im_routed_event *event, IM_CONTEXT void *context) {
    gallery_texts *page = context;
    const int i = which(page, event->current_target);
    bool paint = false;
    const bool taken = i >= 0 && im_text_box_on_event(&page->boxes[i], &event->input, page->nodes[i]->absolute_rect, page->router.scale, &page->focus, page->now, &paint);
    page->repaint |= paint || taken;
    return taken;
}

/* The boxes stand below each other, each as high as its text and labels want it. */
static void place(gallery_texts *page) {
    im_fixed top = U(24);
    for (int i = 0; i < GALLERY_TEXTS; i++) {
        const im_fixed high = i == GALLERY_NOTES ? U(119) : im_text_box_height(&page->boxes[i], U(280), page->router.scale);
        const im_rect at = {U(24), top, U(304), top + high};
        page->nodes[i]->absolute_rect = at;
        im_text_box_layout(&page->boxes[i], at, page->router.scale, page->now);
        (void)im_peer_set_bounds(&page->peers, page->ids[i], at);
        top += high + U(16);
    }
}

bool gallery_texts_open(gallery_texts *page, im_allocator alloc, const im_host *host, const im_appearance *look, const im_font *font) {
    static const char notes[] = "One line\nand another one that is too long for the box and goes on below\n\nthree\nfour\nfive\nsix";
    static const char fixed[] = "This can be chosen and copied";
    *page = (gallery_texts){.alloc = alloc, .font = font, .look = *look};
    im_menu_init(&page->menu);
    if (!im_tree_init(&page->tree, alloc)) return false;
    im_node *root = page->tree.root = im_tree_create_node(&page->tree, IM_ELEM_CANVAS, "TextBoxPage");
    if (!root || im_peer_tree_init(&page->peers, alloc) != IM_PEER_OK || !im_focus_init(&page->focus, &page->tree) ||
        !im_input_router_init(&page->router, &page->tree, &page->focus, IM_ONE)) return false;
    root->absolute_rect = (im_rect){0, 0, U(GALLERY_TEXTS_WIDTH), U(GALLERY_TEXTS_HEIGHT)};
    page->focus.on_focus_changed = focus_changed;
    page->focus.on_focus_ctx = page;
    im_input_router_set_handler(&page->router, routed, page);

    const im_peer_desc about = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT,
                                .bounds = root->absolute_rect, .explicit_name = "Text boxes", .automation_id = "TextBoxPage", .ui_node = root};
    bool ok = im_peer_create(&page->peers, IM_PEER_NONE, &about, &page->window) == IM_PEER_OK;
    for (int i = 0; ok && i < GALLERY_TEXTS; i++) {
        im_text_box *tb = &page->boxes[i];
        im_node *node = im_tree_create_node(&page->tree, IM_ELEM_BORDER, "text box");
        ok = node && im_tree_append_child(&page->tree, root, node);
        if (!ok) {
            im_tree_destroy_subtree(&page->tree, node); /* it hangs under nothing that the tree would take along */
            break;
        }
        page->nodes[i] = node;
        if (!(ok = im_text_box_init(tb, alloc, host, &look->palette))) break;
        im_text_box_attach_node(tb, node, &look->palette);
        im_text_box_set_font(tb, font, 0);
        im_text_box_set_appearance(tb, look, 0u);
        tb->on_menu = menu_wanted;
        tb->ctx = page;
        ok = im_text_box_create_peer(tb, &page->peers, page->window, &page->ids[i]) == IM_PEER_OK;
    }
    if (!ok) return false;
    page->boxes[GALLERY_NAME].on_text = name_changed;
    im_text_box_set_labels(&page->boxes[GALLERY_NAME], "Name", "Type a name", NULL);
    im_text_box_set_labels(&page->boxes[GALLERY_NOTES], "Notes", NULL, NULL);
    im_text_box_set_lines(&page->boxes[GALLERY_NOTES], true, true, 0u);
    im_text_box_set_bars(&page->boxes[GALLERY_NOTES], IM_SCROLL_BAR_HIDDEN, IM_SCROLL_BAR_AUTO, 0u);
    im_text_box_set_labels(&page->boxes[GALLERY_CODE], "Country code", "ZA", "Two capital letters, no digits");
    page->boxes[GALLERY_CODE].edit.max_length = 2u;
    page->boxes[GALLERY_CODE].edit.casing = IM_EDIT_CASE_UPPER;
    page->boxes[GALLERY_CODE].edit.allow = no_digit;
    im_text_box_set_labels(&page->boxes[GALLERY_FIXED], "Read only", NULL, NULL);
    ok = im_text_box_set_text(&page->boxes[GALLERY_NOTES], notes, sizeof notes - 1u, 0u) &&
         im_text_box_set_text(&page->boxes[GALLERY_FIXED], fixed, sizeof fixed - 1u, 0u);
    im_text_box_set_read_only(&page->boxes[GALLERY_FIXED], true, 0u);
    gallery_texts_look(page, look, 0u);
    return ok;
}

void gallery_texts_close(gallery_texts *page) {
    im_menu_close(&page->menu);
    for (int i = 0; i < GALLERY_TEXTS; i++) if (page->boxes[i].alloc.free) im_text_box_destroy(&page->boxes[i]);
    im_input_router_destroy(&page->router);
    im_focus_destroy(&page->focus);
    im_peer_tree_destroy(&page->peers);
    im_tree_destroy(&page->tree);
}

void gallery_texts_look(gallery_texts *page, const im_appearance *look, uint32_t now) {
    page->look = *look;
    page->now = now;
    page->menu_options = (im_menu_options){.alloc = page->alloc, .font = page->font, .palette = look->palette, .max_width = U(320), .max_height = U(GALLERY_TEXTS_HEIGHT),
                                           .text_scale = look->text_scale_percent, .reduced_motion = look->reduced_animation};
    im_menu_close(&page->menu); /* the next one has the new colours */
    for (int i = 0; i < GALLERY_TEXTS; i++) im_text_box_set_appearance(&page->boxes[i], look, now);
    im_input_router_apply_appearance(&page->router, look);
    place(page);
}

bool gallery_texts_input(gallery_texts *page, const im_input_event *event) {
    page->now = event->timestamp_ms;
    page->repaint = false;
    if (event->kind == IM_INPUT_FOCUS_LOST) im_menu_close(&page->menu);
    if (page->menu.open && event->kind != IM_INPUT_TEXT && event->kind != IM_INPUT_CLIPBOARD_CHANGED) { /* an open menu has the keys and the pointer */
        im_input_event inside = *event;
        inside.dev_x -= (im_fixed)((int64_t)page->menu_x * page->router.scale / IM_ONE);
        inside.dev_y -= (im_fixed)((int64_t)page->menu_y * page->router.scale / IM_ONE);
        if (!im_menu_input(&page->menu, &inside, page->router.scale) && event->kind == IM_INPUT_POINTER_DOWN) im_menu_close(&page->menu);
        return true;
    }
    if (event->kind == IM_INPUT_SECONDARY_DOWN || event->kind == IM_INPUT_SECONDARY_UP) { /* the router leaves these to whoever has a menu */
        for (int i = 0; i < GALLERY_TEXTS; i++)
            (void)im_text_box_on_event(&page->boxes[i], event, page->nodes[i]->absolute_rect, page->router.scale, &page->focus, page->now, &page->repaint);
        return page->repaint;
    }
    const im_input_result result = im_input_route(&page->router, event);
    if (event->kind == IM_INPUT_FOCUS_LOST) {
        for (int i = 0; i < GALLERY_TEXTS; i++) im_text_box_set_focus(&page->boxes[i], false, page->now);
        page->repaint = true;
    }
    if (page->repaint) place(page); /* a greeting came or went */
    return page->repaint || result.needs_repaint;
}

bool gallery_texts_tick(gallery_texts *page, uint32_t now) {
    bool again = false;
    page->now = now;
    for (int i = 0; i < GALLERY_TEXTS; i++) again |= im_text_box_step(&page->boxes[i], now);
    return again;
}

bool gallery_texts_next(const gallery_texts *page, uint32_t now, uint32_t *delay) {
    bool any = false;
    for (int i = 0; i < GALLERY_TEXTS; i++) {
        uint32_t one = 0u;
        if (!im_text_box_next_delay_ms(&page->boxes[i], now, &one)) continue;
        if (!any || one < *delay) *delay = one;
        any = true;
    }
    return any;
}

void gallery_texts_draw(gallery_texts *page, im_surface *surface, uint32_t now) {
    static const char *const states[] = {"Normal", "Disabled", "PointerOver", "Focused", "ButtonVisible", "ButtonCollapsed"};
    if (surface->scale != page->router.scale) {
        page->router.scale = surface->scale;
        place(page);
    }
    for (int i = 0; i < GALLERY_TEXTS; i++) im_text_box_draw(&page->boxes[i], surface, now);
    for (size_t i = 0; i < sizeof states / sizeof *states; i++) {
        const gallery_text_box one = {.font = page->font, .text = "Text", .header = states[i], .state = states[i]};
        (void)gallery_page_text_box(surface, page->alloc, &one, U(336), U(24 + 68 * (int)i), U(280), NULL);
    }
    if (page->menu.open) (void)im_menu_draw(&page->menu, surface, page->menu_x, page->menu_y, now);
}
