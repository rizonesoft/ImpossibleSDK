/* The four kinds of button at work: one that repeats until there are ten, one with three states that lets links through,
   a link that is refused until then, and a command that says why it is not available. */
#include "buttons.h"
#include "text.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
#define OPENED "Opened"
#define REFUSED "Refused: allow links first"
#define NOT_YET "Not opened yet"
#define ADDRESS "https://github.com/rizonesoft/ImpossibleSDK"

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

static void add_one(im_button *button, IM_CONTEXT void *context) {
    gallery_buttons *page = context;
    page->count++;
    if (page->count == GALLERY_MOST) im_button_set_enabled(button, false, page->now); /* ends the repeating too */
    im_command_notify_can_execute_changed(&page->clear);
}

/* The link's peer says what became of it, and how it can be opened, as the page does beside it. */
static void link_says(gallery_buttons *page, const char *text, im_peer_notification_kind kind) {
    const im_peer_id link = page->ids[GALLERY_LINK];
    (void)im_peer_set_help_text(&page->peers, link, text, length(text));
    (void)im_peer_raise_notification(&page->peers, link, kind, IM_NOTIFY_MOST_RECENT, text, length(text), "link");
}

static bool open_link(im_button *button, const char *address, size_t size, IM_CONTEXT void *context) {
    gallery_buttons *page = context;
    (void)button; (void)size;
    if (page->buttons[GALLERY_TOGGLE].check != IM_BUTTON_ON) {
        link_says(page, REFUSED, IM_NOTIFY_ACTION_ABORTED);
        return false;
    }
    page->opened = address; /* a program would hand it to the system here */
    link_says(page, OPENED, IM_NOTIFY_ACTION_COMPLETED);
    return true;
}

static bool can_clear(const im_command *command, IM_CONTEXT void *parameter, IM_CONTEXT void *context) {
    (void)command; (void)parameter;
    return ((const gallery_buttons *)context)->count > 0;
}
static void clear(im_command *command, IM_CONTEXT void *parameter, IM_CONTEXT void *context) {
    gallery_buttons *page = context;
    (void)parameter;
    page->count = 0;
    im_button_set_enabled(&page->buttons[GALLERY_REPEAT], true, page->now);
    im_command_notify_can_execute_changed(command);
}

static int which(const gallery_buttons *page, const im_node *node) {
    for (int i = 0; i < GALLERY_BUTTONS; i++) if (node && page->nodes[i] == node) return i;
    return -1;
}

static void focus_changed(im_node *old, im_node *now, im_focus_state how, IM_CONTEXT void *context) {
    gallery_buttons *page = context;
    const int from = which(page, old), to = which(page, now);
    (void)how;
    if (from >= 0) im_button_on_focus_lost(&page->buttons[from], page->now);
    im_button_scope_set_focused(&page->scope, to >= 0 ? &page->buttons[to] : NULL);
    (void)im_peer_set_focus(&page->peers, to >= 0 ? page->ids[to] : IM_PEER_NONE);
    page->repaint = true;
}

static bool routed(im_routed_event *event, IM_CONTEXT void *context) {
    gallery_buttons *page = context;
    const int i = which(page, event->current_target);
    bool paint = false, taken = false;
    if (i >= 0) {
        taken = im_button_handle_event(&page->buttons[i], &event->input, page->nodes[i]->absolute_rect, page->router.scale,
                                       &page->focus, page->now, &paint);
    }
    page->repaint |= paint || taken;
    return taken;
}

bool gallery_buttons_open(gallery_buttons *page, im_allocator alloc, const im_palette *palette, const im_font *font) {
    static const im_button_kind kinds[] = {IM_BUTTON_KIND_REPEAT, IM_BUTTON_KIND_TOGGLE, IM_BUTTON_KIND_HYPERLINK, IM_BUTTON_KIND_STANDARD};
    static const char *const labels[] = {"Add one", "Allow links", "Read the source", NULL}; /* the last has its command's */
    *page = (gallery_buttons){.alloc = alloc, .font = font};
    if (!im_tree_init(&page->tree, alloc)) return false;
    im_node *root = page->tree.root = im_tree_create_node(&page->tree, IM_ELEM_CANVAS, "ButtonsPage");
    bool ok = root && im_peer_tree_init(&page->peers, alloc) == IM_PEER_OK && im_focus_init(&page->focus, &page->tree) &&
              im_input_router_init(&page->router, &page->tree, &page->focus, IM_ONE);
    if (!ok) return false;
    root->absolute_rect = (im_rect){0, 0, U(GALLERY_BUTTONS_WIDTH), U(GALLERY_BUTTONS_HEIGHT)};
    page->focus.on_focus_changed = focus_changed;
    page->focus.on_focus_ctx = page;
    im_input_router_set_handler(&page->router, routed, page);

    im_command_init(&page->clear, alloc);
    ok = im_command_set_label(&page->clear, "Clear") && im_command_set_icon(&page->clear, IM_ICON_DELETE) &&
         im_command_set_description(&page->clear, "There is nothing to clear");
    im_command_set_handlers(&page->clear, clear, page, can_clear, page);

    im_peer_id window = IM_PEER_NONE;
    const im_peer_desc about = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT,
                                .bounds = root->absolute_rect, .explicit_name = "Buttons", .automation_id = "ButtonsPage", .ui_node = root};
    ok = ok && im_peer_create(&page->peers, IM_PEER_NONE, &about, &window) == IM_PEER_OK;
    for (int i = 0; i < GALLERY_BUTTONS; i++) {
        im_button *button = &page->buttons[i];
        im_node *node = page->nodes[i] = im_tree_create_node(&page->tree, IM_ELEM_BUTTON, "button");
        im_button_init_kind(button, kinds[i], IM_BUTTON, palette);
        ok = ok && node && im_tree_append_child(&page->tree, root, node);
        if (!ok) {
            im_tree_destroy_subtree(&page->tree, node); /* it hangs under nothing that the tree would take along */
            page->nodes[i] = NULL;
            continue;
        }
        node->absolute_rect = (im_rect){U(24), U(24 + 44 * i), U(184), U(56 + 44 * i)};
        im_button_attach_node(button, node, palette);
        ok = im_button_set_label(button, font, labels[i], labels[i] ? length(labels[i]) : 0u);
    }
    page->buttons[GALLERY_REPEAT].on_click = add_one;
    page->buttons[GALLERY_REPEAT].on_click_ctx = page;
    im_button_set_three_state(&page->buttons[GALLERY_TOGGLE], true);
    page->buttons[GALLERY_LINK].on_open = open_link;
    page->buttons[GALLERY_LINK].on_open_ctx = page;
    ok = ok && im_button_set_address(&page->buttons[GALLERY_LINK], ADDRESS, sizeof ADDRESS - 1u) &&
         im_button_set_command(&page->buttons[GALLERY_CLEAR], &page->clear, NULL, 0u);
    im_button_scope_set_default(&page->scope, &page->buttons[GALLERY_CLEAR]); /* Enter reaches it from anywhere on the page */
    for (int i = 0; ok && i < GALLERY_BUTTONS; i++) {
        ok = im_button_create_peer(&page->buttons[i], &page->peers, window, &page->ids[i]) == IM_PEER_OK &&
             im_peer_set_bounds(&page->peers, page->ids[i], page->nodes[i]->absolute_rect) == IM_PEER_OK;
    }
    return ok && im_peer_set_help_text(&page->peers, page->ids[GALLERY_LINK], NOT_YET, sizeof NOT_YET - 1u) == IM_PEER_OK;
}

/* Also for a page that did not open. */
void gallery_buttons_close(gallery_buttons *page) {
    im_button_scope_destroy(&page->scope);
    for (int i = 0; i < GALLERY_BUTTONS; i++) im_button_destroy(&page->buttons[i]);
    im_command_destroy(&page->clear);
    im_input_router_destroy(&page->router);
    im_focus_destroy(&page->focus);
    im_peer_tree_destroy(&page->peers);
    im_tree_destroy(&page->tree);
}

void gallery_buttons_theme(gallery_buttons *page, const im_palette *palette, uint32_t now) {
    for (int i = 0; i < GALLERY_BUTTONS; i++) (void)im_button_refresh_theme(&page->buttons[i], palette, now);
}

bool gallery_buttons_input(gallery_buttons *page, const im_input_event *event) {
    page->now = event->timestamp_ms;
    page->repaint = false;
    const im_input_result result = im_input_route(&page->router, event);
    if (event->kind == IM_INPUT_FOCUS_LOST) {
        for (int i = 0; i < GALLERY_BUTTONS; i++) im_button_on_focus_lost(&page->buttons[i], page->now);
        page->repaint = true;
    }
    if (event->kind == IM_INPUT_KEY_DOWN && im_button_scope_key(&page->scope, event, result.handled, page->now)) page->repaint = true;
    return page->repaint || result.needs_repaint;
}

bool gallery_buttons_tick(gallery_buttons *page, uint32_t now) {
    bool again = page->moving; /* the picture in which a change of colour has ended is still to be drawn */
    page->moving = false;
    page->now = now;
    for (int i = 0; i < GALLERY_BUTTONS; i++) {
        bool paint = false;
        again |= im_button_step_repeat(&page->buttons[i], now, &paint) || paint;
        page->moving |= im_engine_states_is_animating(&page->buttons[i].sm, now);
    }
    return again || page->moving;
}

bool gallery_buttons_next(const gallery_buttons *page, uint32_t now, uint32_t *delay) {
    bool any = false;
    for (int i = 0; i < GALLERY_BUTTONS; i++) {
        uint32_t one = 0u;
        if (!im_button_next_delay_ms(&page->buttons[i], now, &one)) continue;
        if (!any || one < *delay) *delay = one;
        any = true;
    }
    return any;
}

const char *gallery_buttons_says(gallery_buttons *page, int button, char *out, size_t cap) {
    static const char *const checks[] = {"Off: links are refused", "On: links are opened", "Neither: links are refused"};
    const im_button *link = &page->buttons[GALLERY_LINK];
    if (cap < 3u) return "";
    switch (button) {
    case GALLERY_REPEAT:
        if (page->count == GALLERY_MOST) return "10, and no more";
        out[0] = (char)('0' + page->count);
        out[1] = 0;
        return out;
    case GALLERY_TOGGLE: return checks[page->buttons[GALLERY_TOGGLE].check];
    case GALLERY_LINK:
        return link->open_result == IM_BUTTON_OPENED ? OPENED : link->open_result == IM_BUTTON_OPEN_REFUSED ? REFUSED : NOT_YET;
    default: return im_command_can_execute(&page->clear, NULL) ? "The default button" : page->clear.description;
    }
}

static im_fixed scaled(im_fixed value, im_fixed scale) { return (im_fixed)(((int64_t)value * scale + IM_ONE / 2) / IM_ONE); }

void gallery_buttons_draw(gallery_buttons *page, im_surface *surface, uint32_t now) {
    const uint32_t ink = im_brush_over(&surface->palette, IM_BRUSH_TextFillColorPrimaryBrush, 0, IM_ONE, surface->scale);
    for (int i = 0; i < GALLERY_BUTTONS; i++) {
        const im_rect r = page->nodes[i]->absolute_rect;
        im_button_draw(&page->buttons[i], surface, (im_rect){scaled(r.left, surface->scale), scaled(r.top, surface->scale),
                       scaled(r.right, surface->scale), scaled(r.bottom, surface->scale)}, page->alloc, now);
        if (!page->font) continue;
        char room[8];
        const char *text = gallery_buttons_says(page, i, room, sizeof room);
        const im_text_style style = {.font = page->font, .font_size = scaled(im_value(&surface->palette, IM_VALUE_ControlContentThemeFontSize)[0], surface->scale), .max_width = scaled(U(GALLERY_BUTTONS_WIDTH - 224), surface->scale),
                                     .wrap = IM_TEXT_NO_WRAP, .color = ink, .kerning = true};
        im_text_layout layout;
        if (!im_text_layout_build(&layout, page->alloc, text, length(text), &style)) continue;
        (void)im_text_layout_draw(surface, page->alloc, &layout, &style, scaled(U(200), surface->scale),
                                  scaled(r.top + (r.bottom - r.top) / 2, surface->scale) - layout.height / 2);
        im_text_layout_destroy(&layout);
    }
}
