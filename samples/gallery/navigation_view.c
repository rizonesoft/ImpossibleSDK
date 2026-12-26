/* A small program with places to go to: the pane follows the width of the window, or stands where the user wants it, and the way back is kept. */
#include "navigation_view.h"
#include "ui/controls/navigation_view.h"
#include "layer.h"
#include "resources.h"
#include "text.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
enum { NAV_SETTINGS_VISITS = GALLERY_NAV_PLACES, HEADING = 40 };

static const im_nav_entry places[] = {
    {.id = GALLERY_NAV_HOME, .text = "Home", .icon = IM_ICON_HOME, .automation_id = "Home"},
    {.id = GALLERY_NAV_MAIL, .kind = IM_NAV_HEADER, .text = "Mail", .automation_id = "Mail"},
    {.id = GALLERY_NAV_INBOX, .text = "Inbox", .icon = IM_ICON_MAIL, .automation_id = "Inbox"},
    {.id = GALLERY_NAV_SENT, .text = "Sent", .icon = IM_ICON_SEND, .automation_id = "Sent"},
    {.id = GALLERY_NAV_FOLDERS, .text = "Folders", .icon = IM_ICON_FOLDER, .automation_id = "Folders", .not_chosen = true},
    {.id = GALLERY_NAV_ARCHIVE, .depth = 1, .text = "Archive", .automation_id = "Archive", .not_chosen = true},
    {.id = GALLERY_NAV_YEAR, .depth = 2, .text = "This year", .automation_id = "Year"},
    {.id = GALLERY_NAV_OLDER, .depth = 2, .text = "Older", .automation_id = "Older"},
    {.id = GALLERY_NAV_OFF, .text = "Calendar, not set up yet", .icon = IM_ICON_PIN, .disabled = true, .automation_id = "Off"},
    {.id = GALLERY_NAV_LINE, .kind = IM_NAV_SEPARATOR, .automation_id = "Line"},
    {.id = GALLERY_NAV_WHERE, .text = "Where the pane is", .icon = IM_ICON_DOCK_LEFT, .automation_id = "Where", .not_chosen = true},
    {.id = GALLERY_NAV_AUTO, .depth = 1, .text = "As the width allows", .automation_id = "Auto", .not_chosen = true},
    {.id = GALLERY_NAV_LEFT, .depth = 1, .text = "At the left", .automation_id = "Left", .not_chosen = true},
    {.id = GALLERY_NAV_TOP, .depth = 1, .text = "At the top", .automation_id = "Top", .not_chosen = true},
    {.id = GALLERY_NAV_COMPACT, .depth = 1, .text = "Compact", .automation_id = "Compact", .not_chosen = true},
    {.id = GALLERY_NAV_MINIMAL, .depth = 1, .text = "Minimal", .automation_id = "Minimal", .not_chosen = true},
    {.id = GALLERY_NAV_HELP, .footer = true, .text = "Help", .icon = IM_ICON_HELP, .automation_id = "Help"},
};
enum { PLACES = sizeof places / sizeof places[0], INBOX = 2 };

static im_fixed scaled(im_fixed value, im_fixed scale) { return (im_fixed)(((int64_t)value * scale + IM_ONE / 2) / IM_ONE); }

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

static void add(gallery_navigation *page, const char *text) {
    size_t at = length(page->says);
    while (*text && at + 1u < sizeof page->says) page->says[at++] = *text++;
    page->says[at] = 0;
}

static const char *name_of(uint32_t id) {
    for (size_t i = 0; i < PLACES; i++) if (places[i].id == id) return places[i].text;
    return "Settings";
}

static uint32_t *visits_of(gallery_navigation *page, uint32_t id) { return &page->visits[id == IM_NAV_SETTINGS ? NAV_SETTINGS_VISITS : id]; }

static const char *about(uint32_t id) {
    switch (id) {
    case GALLERY_NAV_HOME: return "Everything begins here. ";
    case GALLERY_NAV_INBOX: return "Three messages are new. ";
    case GALLERY_NAV_SENT: return "What you sent is here. ";
    case GALLERY_NAV_YEAR: return "Messages of this year that you put away. ";
    case GALLERY_NAV_OLDER: return "Messages from before this year. ";
    case GALLERY_NAV_HELP: return "Alt with Left goes back, and F6 changes between the pane and the page. ";
    default: return "Nothing has to be set here. ";
    }
}

/* What the page says, also to a screen reader. */
static void say(gallery_navigation *page) {
    char number[12];
    size_t n = sizeof number;
    uint32_t left = *visits_of(page, page->at);
    number[--n] = 0;
    do number[--n] = (char)('0' + left % 10u); while (left /= 10u);
    page->says[0] = 0;
    add(page, about(page->at));
    add(page, "You came here ");
    add(page, number[n] == '1' && !number[n + 1] ? "once." : number + n);
    if (number[n] != '1' || number[n + 1]) add(page, " times.");
    (void)im_peer_set_name(&page->peers, page->heading, name_of(page->at), length(name_of(page->at)));
    (void)im_peer_set_name(&page->peers, page->line, page->says, length(page->says));
}

static void way_back(gallery_navigation *page) {
    im_navigation_view_set_buttons(&page->view, true, page->behind > 0, true, true, page->now);
}

/* The user or the program chose a place: its page comes, and the one before it is the way back. */
static void go(gallery_navigation *page, uint32_t id) {
    if (id == page->at) return;
    if (!page->returning) {
        if (page->behind == GALLERY_NAV_BACK) { /* the oldest one is forgotten */
            for (int i = 1; i < GALLERY_NAV_BACK; i++) page->back[i - 1] = page->back[i];
            page->behind--;
        }
        if (page->at) page->back[page->behind++] = page->at;
        ++*visits_of(page, id);
    }
    page->at = id;
    say(page);
    way_back(page);
}

static bool go_back(gallery_navigation *page) {
    if (!page->behind) return false;
    page->returning = true; /* the choice comes back too, and that is no new visit */
    (void)im_navigation_view_choose(&page->view, page->back[--page->behind], page->now);
    page->returning = false;
    way_back(page);
    return true;
}

static void go_on(im_button *button, IM_CONTEXT void *context) {
    static const uint32_t order[] = {GALLERY_NAV_HOME, GALLERY_NAV_INBOX, GALLERY_NAV_SENT, GALLERY_NAV_YEAR, GALLERY_NAV_OLDER, GALLERY_NAV_HELP, IM_NAV_SETTINGS};
    gallery_navigation *page = context;
    size_t i = 0;
    (void)button;
    while (order[i] != page->at) i++;
    (void)im_navigation_view_choose(&page->view, order[(i + 1u) % (sizeof order / sizeof order[0])], page->now);
}

static void told(im_navigation_view *view, im_nav_event *event, IM_CONTEXT void *context) {
    gallery_navigation *page = context;
    if (event->kind == IM_NAV_CHOSEN && event->id) go(page, event->id);
    if (event->kind == IM_NAV_BACK_ASKED) (void)go_back(page);
    if (event->kind == IM_NAV_INVOKED && event->id >= GALLERY_NAV_AUTO && event->id <= GALLERY_NAV_MINIMAL)
        im_navigation_view_set_pane(view, (im_nav_pane)(event->id - GALLERY_NAV_AUTO), page->now);
}

/* Where the heading, the text and the button stand on the page, in DIPs of the window. False while there is no room. */
static bool stand(const gallery_navigation *page, im_rect *heading, im_rect *line, im_rect *button) {
    im_rect all;
    const im_rect head = page->view.parts.header; /* the view keeps it clear of its buttons */
    if (!im_navigation_view_part_rect(&page->view, IM_NAV_PART_PAGE, 0u, &all) || head.right <= head.left) return false;
    const unsigned percent = page->look.text_scale_percent;
    const im_fixed left = page->view.bounds.left + head.left, right = page->view.bounds.left + head.right, top = page->view.bounds.top + head.top;
    *heading = (im_rect){left, top, right, top + im_scale_text_size(U(HEADING), percent)};
    *line = (im_rect){left, all.top + U(16), right, all.top + U(16) + im_scale_text_size(U(60), percent)};
    *button = (im_rect){left, line->bottom + U(12), left + im_scale_text_size(U(120), percent), line->bottom + U(12) + im_scale_text_size(U(32), percent)};
    return true;
}

static void place_peers(gallery_navigation *page) {
    im_rect heading, line, button;
    if (!stand(page, &heading, &line, &button)) return;
    (void)im_peer_set_bounds(&page->peers, page->heading, heading);
    (void)im_peer_set_bounds(&page->peers, page->line, line);
    (void)im_peer_set_bounds(&page->peers, page->button, button);
}

void gallery_navigation_look(gallery_navigation *page, const im_appearance *look, uint32_t now) {
    page->look = *look;
    page->now = now;
    im_navigation_view_set_appearance(&page->view, look, now);
    (void)im_navigation_view_set_places(&page->view, &(im_nav_places){.header_h = im_scale_text_size(U(HEADING), look->text_scale_percent)}, NULL, now);
    (void)im_button_refresh_theme(&page->next, &look->palette, now);
    im_button_set_reduced_motion(&page->next, look->reduced_animation, now);
    im_info_badge_options badge = {.alloc = page->alloc, .palette = look->palette, .font = page->fonts.body, .value = 3, .text_scale = look->text_scale_percent};
    (void)im_info_badge_update(&page->badge, &badge, now);
    im_navigation_view_set_tooltip(&page->view, NULL, now); /* the next one has the new colours */
    im_tooltip_destroy(&page->tip);
    im_tooltip_init(&page->tip, &look->palette, &page->tips);
    im_tooltip_set_allocator(&page->tip, page->alloc);
    im_tooltip_set_text(&page->tip, page->fonts.body, NULL, 0u);
    im_tooltip_set_text_scale(&page->tip, im_scale_text_size(IM_ONE, look->text_scale_percent));
    im_tooltip_set_reduced_motion(&page->tip, look->reduced_animation);
    im_navigation_view_set_tooltip(&page->view, &page->tip, now);
}

void gallery_navigation_place(gallery_navigation *page, im_fixed width, im_fixed height, im_fixed scale, uint32_t now) {
    page->now = now;
    page->scale = scale;
    im_navigation_view_layout(&page->view, (im_rect){0, 0, width, height}, scale, now);
    place_peers(page);
}

bool gallery_navigation_open(gallery_navigation *page, const im_nav_fonts *fonts, im_allocator alloc, const im_appearance *look) {
    im_nav_entry entries[PLACES];
    *page = (gallery_navigation){.alloc = alloc, .fonts = *fonts};
    if (im_peer_tree_init(&page->peers, alloc) != IM_PEER_OK) return false;
    im_tooltip_service_init(&page->tips);
    im_tooltip_init(&page->tip, &look->palette, &page->tips);
    im_info_badge_init(&page->badge);
    im_button_init(&page->next, IM_BUTTON, &look->palette);
    page->next.on_click = go_on;
    page->next.on_click_ctx = page;
    page->open = im_navigation_view_init(&page->view, &look->palette, &page->fonts, alloc);
    if (!page->open) return false;
    page->view.on_event = told;
    page->view.ctx = page;
    for (size_t i = 0; i < PLACES; i++) entries[i] = places[i];
    entries[INBOX].badge = &page->badge;
    gallery_navigation_look(page, look, 0u);

    const uint32_t seen = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT;
    const im_peer_desc all = {.role = IM_ROLE_WINDOW, .state_flags = seen, .explicit_name = "Navigation", .automation_id = "NavigationPage"};
    const im_peer_desc heading = {.role = IM_ROLE_TEXT, .state_flags = seen, .explicit_name = "", .automation_id = "Heading"};
    const im_peer_desc line = {.role = IM_ROLE_TEXT, .state_flags = seen, .explicit_name = "", .automation_id = "About"};
    im_peer_id window = IM_PEER_NONE, view = IM_PEER_NONE;
    /* The window of the gallery is smaller than most, so its pane is there from a smaller width on. */
    const bool ok = im_navigation_view_set_entries(&page->view, entries, PLACES, 0u) && im_navigation_view_set_lengths(&page->view, U(480), U(760), U(280), U(48), 0u) &&
                    im_button_set_label(&page->next, fonts->body, "Next page", 9u) && im_peer_create(&page->peers, IM_PEER_NONE, &all, &window) == IM_PEER_OK &&
                    im_navigation_view_create_peer(&page->view, &page->peers, window, &view) == IM_PEER_OK &&
                    im_peer_create(&page->peers, window, &heading, &page->heading) == IM_PEER_OK && im_peer_create(&page->peers, window, &line, &page->line) == IM_PEER_OK &&
                    im_peer_set_live_setting(&page->peers, page->line, IM_LIVE_POLITE) == IM_PEER_OK && im_button_create_peer(&page->next, &page->peers, window, &page->button) == IM_PEER_OK;
    if (!ok) return false;
    gallery_navigation_place(page, U(GALLERY_NAV_WIDTH), U(GALLERY_NAV_HEIGHT), IM_ONE, 0u);
    way_back(page);
    if (!im_navigation_view_choose(&page->view, GALLERY_NAV_HOME, 0u)) return false;
    return im_navigation_view_focus(&page->view, IM_NAV_PART_ITEM, GALLERY_NAV_HOME, false, 0u);
}

void gallery_navigation_close(gallery_navigation *page) {
    if (page->open) im_navigation_view_destroy(&page->view);
    im_button_destroy(&page->next);
    im_info_badge_destroy(&page->badge);
    im_tooltip_destroy(&page->tip);
    im_peer_tree_destroy(&page->peers);
    page->open = false;
}

static bool on_page(const gallery_navigation *page) { return page->view.has_focus && page->view.focus == IM_NAV_PART_PAGE; }

bool gallery_navigation_input(gallery_navigation *page, const im_input_event *event) {
    im_rect heading, line, button;
    bool paint = false;
    page->now = event->timestamp_ms;
    const bool key = event->kind == IM_INPUT_KEY_DOWN || event->kind == IM_INPUT_KEY_UP;
    const bool used = im_navigation_view_on_event(&page->view, event, page->scale);
    if (event->kind == IM_INPUT_FOCUS_LOST) im_button_on_focus_lost(&page->next, page->now);
    if (used || !stand(page, &heading, &line, &button)) {
        if (!key) (void)im_button_set_hover(&page->next, false, page->now);
        return used;
    }
    if (event->kind == IM_INPUT_KEY_DOWN && ((event->key == IM_VK_LEFT && (event->mods & (IM_INPUT_MOD_SHIFT | IM_INPUT_MOD_CTRL | IM_INPUT_MOD_ALT)) == IM_INPUT_MOD_ALT) || event->key == 0xa6)) return go_back(page);
    if (key) return on_page(page) && im_button_handle_event(&page->next, event, button, page->scale, NULL, page->now, &paint);
    if (event->device == IM_DEVICE_MOUSE && page->view.hot != IM_NAV_PART_PAGE) return im_button_set_hover(&page->next, false, page->now); /* an open pane may lie over it */
    const bool taken = im_button_handle_event(&page->next, event, button, page->scale, NULL, page->now, &paint);
    if (event->kind == IM_INPUT_POINTER_DOWN && taken) (void)gallery_navigation_focus_peer(page, page->button, page->now);
    return taken || paint;
}

bool gallery_navigation_focus_peer(gallery_navigation *page, im_peer_id peer, uint32_t now) {
    page->now = now;
    if (peer != page->button) return im_navigation_view_focus_peer(&page->view, peer, now);
    im_navigation_view_set_focus(&page->view, true, IM_NAV_PART_PAGE, false, false, now);
    return im_peer_set_focus(&page->peers, page->button) == IM_PEER_OK;
}

static bool write(const gallery_navigation *page, im_surface *surface, const im_font *font, im_fixed size, const char *words, im_rect at) {
    const im_text_style style = {.font = font, .font_size = scaled(im_scale_text_size(size, page->look.text_scale_percent), surface->scale), .fallback = page->fonts.fallback,
                                 .max_width = scaled(at.right - at.left, surface->scale), .wrap = IM_TEXT_WRAP,
                                 .color = im_brush_over(&surface->palette, IM_BRUSH_TextFillColorPrimaryBrush, 0, IM_ONE, surface->scale), .kerning = true};
    im_text_layout text;
    if (!im_text_layout_build(&text, page->alloc, words, length(words), &style)) return false;
    const bool ok = im_text_layout_draw(surface, page->alloc, &text, &style, scaled(at.left, surface->scale), scaled(at.top, surface->scale));
    im_text_layout_destroy(&text);
    return ok;
}

bool gallery_navigation_draw(gallery_navigation *page, im_surface *surface, uint32_t now) {
    page->now = now;
    bool moves = im_navigation_view_step(&page->view, now); /* first, so that the last step of a movement is seen too */
    uint32_t wait = 0u;
    moves = im_button_next_delay_ms(&page->next, now, &wait) || moves;
    place_peers(page);
    im_layer_ctx layers;
    const bool own = !surface->layers && im_layer_init(&layers, surface, page->alloc, 0u);
    if (own) surface->layers = &layers;
    (void)im_navigation_view_draw(&page->view, surface, now);
    im_rect all, heading, line, button;
    if (stand(page, &heading, &line, &button) && im_navigation_view_part_rect(&page->view, IM_NAV_PART_PAGE, 0u, &all)) {
        const im_rect room = {scaled(all.left, surface->scale), scaled(heading.top, surface->scale), scaled(all.right, surface->scale), scaled(all.bottom, surface->scale)};
        if (surface->layers && im_layer_push_clip_rect(surface->layers, room)) {
            (void)write(page, surface, page->fonts.semibold, U(28), name_of(page->at), heading);
            (void)write(page, surface, page->fonts.body, U(14), page->says, line);
            im_button_draw(&page->next, surface, (im_rect){scaled(button.left, surface->scale), scaled(button.top, surface->scale), scaled(button.right, surface->scale), scaled(button.bottom, surface->scale)}, page->alloc, now);
            im_layer_pop_clip(surface->layers);
        }
    }
    (void)im_navigation_view_draw_over(&page->view, surface, now);
    if (own) {
        surface->layers = NULL;
        im_layer_destroy(&layers);
    }
    return moves;
}

/* ---- one of each look, as reference/cases/navigation_view.json asks WinUI for it ---- */

static const im_nav_entry shown[] = {
    {.id = GALLERY_LOOK_HOME, .text = "Home", .letter = 'H', .automation_id = "Home"},
    {.id = GALLERY_LOOK_GROUP, .kind = IM_NAV_HEADER, .text = "Places", .automation_id = "Group"},
    {.id = GALLERY_LOOK_MAIL, .text = "Mail", .letter = 'M', .automation_id = "Mail"},
    {.id = GALLERY_LOOK_INBOX, .depth = 1, .text = "Inbox", .letter = 'I', .automation_id = "Inbox"},
    {.id = GALLERY_LOOK_SENT, .depth = 1, .text = "Sent", .automation_id = "Sent"},
    {.id = GALLERY_LOOK_ARCHIVE, .depth = 2, .text = "Archive", .letter = 'A', .automation_id = "Archive"},
    {.id = GALLERY_LOOK_OLDER, .depth = 2, .text = "Older mail", .automation_id = "Older"},
    {.id = GALLERY_LOOK_LINE, .kind = IM_NAV_SEPARATOR, .automation_id = "Line"},
    {.id = GALLERY_LOOK_OFF, .text = "Not now", .letter = 'N', .disabled = true, .automation_id = "Off"},
    {.id = GALLERY_LOOK_PLAIN, .text = "Without a picture", .automation_id = "Plain"},
    {.id = GALLERY_LOOK_HELP, .footer = true, .text = "Help", .letter = '?', .automation_id = "Help"},
};
enum { SHOWN = sizeof shown / sizeof shown[0], WITH_BADGE = 2 };

static bool set_up(im_navigation_view *view, const gallery_nav_look *look, const im_palette *palette, im_rect bounds, im_fixed scale, im_info_badge *badge) {
    im_nav_entry entries[SHOWN];
    for (size_t i = 0; i < SHOWN; i++) entries[i] = shown[i];
    entries[WITH_BADGE].badge = badge;
    im_navigation_view_set_appearance(view, &(im_appearance){.palette = *palette, .text_scale_percent = look->text_percent, .reduced_animation = true}, 0u);
    im_navigation_view_set_rtl(view, look->rtl, 0u);
    im_navigation_view_set_pane(view, look->pane, 0u);
    im_navigation_view_set_buttons(view, look->full, look->back_enabled, true, true, 0u);
    const im_nav_places full = {.header_h = U(52), .search = true, .custom_w = U(60), .custom_h = U(24), .foot_w = U(80), .foot_h = U(30)};
    if (!im_navigation_view_set_entries(view, entries, SHOWN, 0u) || (look->full && !im_navigation_view_set_places(view, &full, "Files", 0u))) return false;
    im_navigation_view_layout(view, bounds, scale, 0u);
    if (look->pane == IM_NAV_PANE_LEFT) im_navigation_view_open(view, look->open, 0u);
    if (look->chosen && !im_navigation_view_choose(view, look->chosen, 0u)) return false;
    im_navigation_view_open(view, look->open, 0u); /* one over the page closes when an entry is chosen */
    for (uint32_t id = 1; id <= SHOWN; id++)
        if (look->expanded >> id & 1u && !im_navigation_view_expand(view, id, true, 0u)) return false;
    return !look->more || im_navigation_view_activate(view, IM_NAV_PART_OVERFLOW, 0u, 0u);
}

/* The pointer goes onto a part and, for a pressed one, down there. */
static bool point(im_navigation_view *view, const gallery_nav_look *look, im_fixed scale) {
    im_rect at;
    if (look->part == IM_NAV_PART_NONE) return true;
    if (!im_navigation_view_part_rect(view, look->part, look->item, &at)) return false;
    im_fixed x = at.left / 2 + at.right / 2;
    if (look->chevron) x = look->rtl ? at.left + U(24) : at.right - U(24);
    im_input_event event = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE, .dev_x = scaled(x, scale), .dev_y = scaled(at.top / 2 + at.bottom / 2, scale), .timestamp_ms = 1000u};
    (void)im_navigation_view_on_event(view, &event, scale);
    event.kind = IM_INPUT_POINTER_DOWN;
    return !look->pressed || im_navigation_view_on_event(view, &event, scale);
}

bool gallery_page_navigation_view(im_surface *surface, im_rect bounds, const im_nav_fonts *fonts, im_allocator alloc, const gallery_nav_look *look,
                                  gallery_nav_inspect *inspect, IM_CONTEXT void *ctx) {
    im_navigation_view view;
    im_info_badge badge;
    if (!im_navigation_view_init(&view, &surface->palette, fonts, alloc)) return false;
    im_info_badge_init(&badge);
    const im_info_badge_options number = {.alloc = alloc, .palette = surface->palette, .font = fonts->body, .value = 5, .text_scale = look->text_percent, .flow_rtl = look->rtl};
    bool ok = im_info_badge_update(&badge, &number, 0u) && set_up(&view, look, &surface->palette, bounds, surface->scale, &badge) && point(&view, look, surface->scale);
    (void)im_navigation_view_step(&view, 20000u);
    ok = ok && im_navigation_view_draw(&view, surface, 20000u) && im_navigation_view_draw_over(&view, surface, 20000u) && (!inspect || inspect(&view, ctx));
    im_navigation_view_destroy(&view);
    im_info_badge_destroy(&badge);
    return ok;
}
