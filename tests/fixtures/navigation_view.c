/* Drives ui/controls/navigation_view.c for tests/test_nav_trace.py and tests/test_control_navigation_view.py: one command a line, texts as hex.
   Points are in 1/64 DIP of the window, in which the view stands at (40, 40) unless "place" says otherwise. Each answer is one line of JSON. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "accent.h"
#include "layer.h"
#include "resources.h"
#include "controls/navigation_view.h"
#include "navigation_view_internal.h"

static long left = -1; /* allocations until one fails; -1 is never */
static bool once;      /* only that one fails, and not those after it */
static int refused;    /* how many have failed in this call */
static size_t held;

static void *take(void *ctx, size_t size) {
    (void)ctx;
    if (!left) {
        refused++;
        if (once) left = -1;
        return NULL;
    }
    if (left > 0) left--;
    held += size;
    return malloc(size);
}

static void *again(void *ctx, void *ptr, size_t old_size, size_t new_size) {
    void *more = take(ctx, new_size);
    if (!more) return NULL;
    if (ptr) memcpy(more, ptr, old_size < new_size ? old_size : new_size);
    held -= ptr ? old_size : 0u;
    free(ptr);
    return more;
}

static void drop(void *ctx, void *ptr, size_t size) {
    (void)ctx;
    held -= size;
    free(ptr);
}

static uint32_t now = 1000;
static const char *words[IM_NAV_WORDS];
static char events[1 << 16];
static size_t events_len;
static im_navigation_view nav;
static bool alive;

/* What the listener does, one after the other, each at the next event of its kind: end the view, refuse, choose another entry, give the view that many
   of its entries, open or close the pane, or put it elsewhere. It refuses until it is told something else. */
static struct { int kind, act; uint32_t id; } acts[4];
static int act_count, act_next;
static im_nav_entry entries[20000];
static size_t entry_count;
static im_info_badge badges[8];
static int badge_count;
static int32_t badge_values[8];

static void on_event(im_navigation_view *ctl, im_nav_event *event, void *ctx) {
    (void)ctx;
    static const char *const KINDS[] = {"ItemInvoked", "SelectionChanged", "Expanding", "Collapsed", "PaneOpening", "PaneOpened", "PaneClosing", "PaneClosed", "DisplayModeChanged", "BackRequested", "Focus"};
    events_len += (size_t)snprintf(events + events_len, sizeof events - events_len, "%s[\"%s\", %u, %u, %d, %d, %d]", events_len ? ", " : "", KINDS[event->kind], event->id, event->before,
                                   (int)event->way, (int)event->display, (int)event->part);
    if (act_next >= act_count || (int)event->kind != acts[act_next].kind) return;
    const int act = acts[act_next].act;
    const uint32_t id = acts[act_next].id;
    if (act != 2) act_next++;
    if (act == 1) alive = false, im_navigation_view_destroy(ctl), memset((void *)ctl, 0xdd, sizeof *ctl);
    if (act == 2) event->refuse = true;
    if (act == 3) (void)im_navigation_view_choose(ctl, id, now);
    if (act == 4) (void)im_navigation_view_set_entries(ctl, entries, id, now);
    if (act == 5) im_navigation_view_open(ctl, id != 0, now);
    if (act == 6) im_navigation_view_set_pane(ctl, (im_nav_pane)id, now);
}

static im_peer_tree tree;
static bool with_peers;
static im_tooltip tip;
static im_tooltip_service tips;
static bool with_tip;
static uint64_t listener;
static char said[1 << 15];
static size_t said_len;
static bool deaf_end; /* the next thing that a listener of the peers hears ends the view */

static const char *role_name(im_peer_role role) {
    return role == IM_ROLE_CUSTOM ? "Custom" : role == IM_ROLE_BUTTON ? "Button" : role == IM_ROLE_TEXT ? "Text" : role == IM_ROLE_WINDOW ? "Window" : role == IM_ROLE_PANE ? "Pane" : role == IM_ROLE_GROUP ? "Group"
         : role == IM_ROLE_LISTITEM ? "ListItem" : role == IM_ROLE_TABITEM ? "TabItem" : role == IM_ROLE_SCROLLBAR ? "ScrollBar" : "?";
}

static void heard(im_peer_tree *t, const im_peer_event *ev, void *ctx) {
    (void)ctx;
    if (deaf_end && alive) {
        deaf_end = false, alive = false;
        im_navigation_view_destroy(&nav), memset((void *)&nav, 0xdd, sizeof nav);
        return;
    }
    char name[256] = "";
    if (im_peer_is_alive(t, ev->peer)) (void)im_peer_compute_name(t, ev->peer, name, sizeof name, NULL);
    const char *kind = ev->kind == IM_PEER_EVENT_SELECTION_ITEM_SELECTED ? "selected" : ev->kind == IM_PEER_EVENT_SELECTION_ITEM_REMOVED ? "removed" : ev->kind == IM_PEER_EVENT_FOCUS_CHANGED ? "focus" : ev->kind == IM_PEER_EVENT_INVOKE ? "invoked"
                     : ev->kind == IM_PEER_EVENT_PROPERTY_CHANGED && ev->property == IM_PEER_PROP_EXPAND_STATE ? ev->new_int == IM_EXPAND_EXPANDED ? "expanded" : "collapsed" : NULL;
    if (kind && said_len < sizeof said - 400) said_len += (size_t)snprintf(said + said_len, sizeof said - said_len, "%s\"%s %s\"", said_len ? ", " : "", kind, name);
}

/* What a client reads of a peer and of all below it. */
static void say_peer(im_peer_id id) {
    static im_peer_id below[4096];
    im_peer_info info;
    char name[256] = "";
    if (im_peer_get_info(&tree, id, &info) != IM_PEER_OK) exit(5);
    (void)im_peer_compute_name(&tree, id, name, sizeof name, NULL);
    const uint32_t f = info.effective_state_flags;
    printf("{\"type\": \"%s\", \"name\": \"%s\", \"id\": \"%s\", \"cls\": \"%s\", \"enabled\": %s, \"focusable\": %s, \"off\": %s, \"focused\": %s, \"at\": %d, \"of\": %d, \"level\": %d, \"landmark\": %d, \"patterns\": %u, \"rect\": [%.2f, %.2f, %.2f, %.2f]",
           role_name(info.role), name, info.automation_id ? info.automation_id : "", info.class_name ? info.class_name : "", f & IM_PEER_STATE_ENABLED ? "true" : "false", f & IM_PEER_STATE_KEYBOARD_FOCUSABLE ? "true" : "false", f & IM_PEER_STATE_OFFSCREEN ? "true" : "false",
           tree.focused_peer == id ? "true" : "false", info.position_in_set, info.size_of_set, info.level, (int)info.landmark, info.pattern_mask, info.bounds.left / 65536.0, info.bounds.top / 65536.0, (info.bounds.right - info.bounds.left) / 65536.0, (info.bounds.bottom - info.bounds.top) / 65536.0);
    bool on = false;
    im_peer_id container = IM_PEER_NONE;
    im_peer_expand_state is = IM_EXPAND_LEAF_NODE;
    if (im_peer_selection_item_is_selected(&tree, id, &on, &container) == IM_PEER_OK) printf(", \"selected\": %s, \"in\": %d", on ? "true" : "false", container == nav.peer_id);
    if (im_peer_get_expand_state(&tree, id, &is) == IM_PEER_OK) printf(", \"expand\": \"%s\"", is == IM_EXPAND_EXPANDED ? "Expanded" : is == IM_EXPAND_COLLAPSED ? "Collapsed" : "?");
    im_peer_id mine[256];
    uint32_t count = 0;
    (void)im_peer_get_children(&tree, id, below, 4096, &count);
    if (count > 256) exit(6);
    memcpy(mine, below, count * sizeof *mine);
    printf(", \"children\": [");
    for (uint32_t i = 0; i < count; i++) printf(i ? ", " : ""), say_peer(mine[i]);
    printf("]}");
}

/* The peer with an automation id, or with "=" one with a name. */
static im_peer_id peer_named(im_peer_id in, const char *want) {
    im_peer_info info;
    char name[256] = "";
    if (in == IM_PEER_NONE || im_peer_get_info(&tree, in, &info) != IM_PEER_OK) return IM_PEER_NONE;
    (void)im_peer_compute_name(&tree, in, name, sizeof name, NULL);
    if (want[0] == '=' ? !strcmp(name, want + 1) : info.automation_id && !strcmp(info.automation_id, want)) return in;
    im_peer_id child = info.first_child;
    while (child != IM_PEER_NONE) {
        const im_peer_id found = peer_named(child, want);
        if (found != IM_PEER_NONE) return found;
        if (im_peer_get_info(&tree, child, &info) != IM_PEER_OK) break;
        child = info.next_sibling;
    }
    return IM_PEER_NONE;
}

static int through_peer(const char *what, const char *want) {
    const im_peer_id id = alive && with_peers ? peer_named(nav.peer_id, want) : IM_PEER_NONE;
    if (id == IM_PEER_NONE) return -1;
    if (!strcmp(what, "focus")) return im_navigation_view_focus_peer(&nav, id, now) ? 0 : 1;
    if (!strcmp(what, "invoke")) return (int)im_peer_invoke(&tree, id);
    if (!strcmp(what, "select")) return (int)im_peer_selection_item_select(&tree, id);
    if (!strcmp(what, "add")) return (int)im_peer_selection_item_add(&tree, id);
    if (!strcmp(what, "remove")) return (int)im_peer_selection_item_remove(&tree, id);
    if (!strcmp(what, "expand")) return (int)im_peer_expand(&tree, id);
    if (!strcmp(what, "collapse")) return (int)im_peer_collapse(&tree, id);
    return (int)im_peer_scroll_into_view(&tree, id);
}

static char *unhex(const char *s) {
    char *to = malloc(strlen(s ? s : "") / 2 + 1);
    size_t n = 0;
    for (; s && s[0] && s[1] && s[0] != '-'; s += 2) {
        const char pair[3] = {s[0], s[1], 0};
        to[n++] = (char)strtoul(pair, NULL, 16);
    }
    to[n] = 0;
    return to;
}

/* A rectangle from the corner of the view, as it is on the screen. */
static void say_rect(const char *name, im_rect r) {
    if (r.right <= r.left || r.bottom <= r.top) return;
    r = im_nav_shown(&nav, r);
    printf("\"%s\": [%.3f, %.3f, %.3f, %.3f], ", name, (r.left - nav.bounds.left) / 65536.0, (r.top - nav.bounds.top) / 65536.0, (r.right - r.left) / 65536.0, (r.bottom - r.top) / 65536.0);
}

static bool brief; /* say only the entries that are in view */

static void say_all(bool used, bool done) {
    printf("{\"used\": %d, \"done\": %d, \"events\": [%s], \"now\": %u, \"alive\": %d", used, done, events, now, alive);
    printf(", \"refused\": %d, \"left\": %d", refused, act_count - act_next);
    refused = 0;
    if (with_peers) printf(", \"heard\": [%s]", said);
    if (with_tip) printf(", \"tip\": [\"%s\", %d]", tip.text ? tip.text : "", tip.is_open);
    if (!alive) {
        puts("}");
        return;
    }
    printf(", \"mode\": %d, \"open\": %d, \"top\": %d, \"selected\": %u, \"mark\": %u, \"focus\": [%d, %u], \"seen\": %d, \"hot\": [%d, %d], \"pressed\": %d, \"under\": [%u, %d], \"pane\": %.3f, \"parts\": {", (int)nav.display, nav.open, im_nav_top(&nav), im_navigation_view_chosen(&nav), nav.mark_id,
           nav.has_focus ? (int)nav.focus : -1, im_navigation_view_focused(&nav), nav.focus_seen, (int)nav.hot, (int)nav.hot_item, (int)nav.pressed,
           nav.pressed == IM_NAV_PART_ITEM && nav.pressed_item >= 0 ? nav.items[nav.pressed_item].id : 0u, nav.pressed_chevron, im_nav_pane_width(&nav, now) / 65536.0);
    const im_nav_parts *p = &nav.parts;
    say_rect("pane", p->pane), say_rect("back", p->back), say_rect("toggle", p->toggle), say_rect("title", p->title), say_rect("search", p->search), say_rect("search_button", p->search_button);
    say_rect("custom", p->custom), say_rect("foot", p->foot), say_rect("items", p->items), say_rect("line", p->line), say_rect("overflow", p->overflow), say_rect("content", p->content);
    say_rect("header", p->header), say_rect("page", p->page), say_rect("popup", p->popup), say_rect("menu", nav.lists[0].place), say_rect("footer", nav.lists[1].place), say_rect("flyout", nav.lists[2].place);
    printf("\"\": 0}, \"items\": {");
    bool first = true;
    for (int l = 0; l < IM_NAV_LISTS && im_nav_pane_seen(&nav); l++) {
        if (nav.lists[l].place.right <= nav.lists[l].place.left) continue;
        int32_t from = 0, to = nav.lists[l].count - 1;
        if (brief && !im_nav_rows_seen(&nav, l, &from, &to)) continue;
        for (int32_t r = from; r <= to; r++) {
            const im_nav_item *it = &nav.items[nav.lists[l].rows[r]];
            im_nav_item_parts q = im_nav_row_parts(&nav, l, r);
            if (it->kind == IM_NAV_HEADER && it->text) { /* its text, as wide as it is drawn, and not the room that it has */
                im_para_run run;
                im_para_style style;
                int64_t wide = 0, high = 0;
                im_nav_text_style(&nav, true, &run, &style, it->text);
                const long kept = left;
                left = -1; /* what the test measures for itself is none of the allocations that fail */
                const bool measured = im_paragraph_measure(nav.alloc, it->text, run.byte_end, &run, 1, &style, &wide, &high);
                left = kept;
                if (!measured) exit(5);
                if (q.text.right - q.text.left > wide) q.text.right = q.text.left + (im_fixed)wide;
            }
            printf("%s\"%u\": {\"list\": %d, \"expanded\": %d, ", first ? "" : ", ", it->id, l, it->expanded);
            first = false;
            say_rect("row", q.row), say_rect("plate", q.plate), say_rect("mark", q.mark), say_rect("icon", q.icon), say_rect("text", q.text), say_rect("chevron", q.chevron), say_rect("badge", q.badge);
            printf("\"\": 0}");
        }
    }
    puts("}}");
}

/* A window of 960 x 680 DIPs with the view in it, on the ground of the theme or one of its own, as the pixels of a file: all of them, or a part that is
   added to what the file has. */
/* The blue of the Windows where the films were taken, with its own shades. */
static void blue(im_palette *palette) {
    im_accent_fill_palette(palette, 0xff0078d4u);
    palette->slot[IM_SLOT_ACCENT_COLOR_DARK_1] = 0xff0067c0u;
}

static bool paint(const im_palette *palette, im_fixed scale, const char *path, const char *ground, const int *part) {
    const int width = (int)(960 * (int64_t)scale / IM_ONE), height = (int)(680 * (int64_t)scale / IM_ONE);
    uint32_t *pixels = malloc((size_t)width * (size_t)height * 4u);
    const im_allocator heap = {take, again, drop, NULL};
    im_layer_ctx layers;
    im_surface surface = {.pixels = pixels, .width = width, .height = height, .stride = width, .scale = scale, .palette = *palette};
    im_layer_init(&layers, &surface, heap, 256u << 20);
    surface.layers = &layers;
    const uint32_t behind = ground ? (uint32_t)strtoul(ground, NULL, 16) : palette->theme == IM_LIGHT ? 0xfff3f3f3u : palette->theme == IM_DARK ? 0xff202020u : palette->slot[IM_SLOT_COLOR_WINDOW];
    for (int i = 0; i < width * height; i++) pixels[i] = behind;
    if (part) im_layer_push_clip_rect(&layers, (im_rect){part[0] * IM_ONE, part[1] * IM_ONE, (part[0] + part[2]) * IM_ONE, (part[1] + part[3]) * IM_ONE});
    bool ok = im_navigation_view_draw(&nav, &surface, now) && im_navigation_view_draw_over(&nav, &surface, now);
    if (part) im_layer_pop_clip(&layers);
    ok = ok && !layers.frame_count;
    FILE *out = path ? fopen(path, part ? "ab" : "wb") : NULL;
    for (int y = 0; out && part && y < part[3]; y++) fwrite(pixels + (part[1] + y) * width + part[0], 4, (size_t)part[2], out);
    if (out && !part) fwrite(pixels, 4, (size_t)width * (size_t)height, out);
    if (out) fclose(out);
    im_layer_destroy(&layers);
    free(pixels);
    return ok;
}

static int by_size(const void *a, const void *b) { return *(const long *)a < *(const long *)b ? -1 : *(const long *)a > *(const long *)b; }

/* Windows counts the time of a process in steps of 15.6 ms. */
#ifdef _WIN32
#define COST_CLOCK CLOCK_MONOTONIC
#else
#define COST_CLOCK CLOCK_PROCESS_CPUTIME_ID
#endif

/* What a user does with a pane, each with the frame that shows it, or that frame alone: the median of 20 in microseconds of the processor, after 5
   that are not counted. 0 is a key, 1 a step of the wheel, 2 another width, 3 the way to an entry out of sight and 4 a frame. */
static long cost(int what, const im_palette *palette, im_fixed scale, im_rect bounds) {
    enum { WIDTH = 960, HEIGHT = 680 };
    static uint32_t pixels[WIDTH * HEIGHT];
    im_layer_ctx layers;
    im_surface surface = {.pixels = pixels, .width = WIDTH, .height = HEIGHT, .stride = WIDTH, .scale = scale, .palette = *palette};
    im_layer_init(&layers, &surface, (im_allocator){take, again, drop, NULL}, 256u << 20);
    surface.layers = &layers;
    const uint32_t first = nav.items[nav.lists[0].rows[1]].id, last = nav.items[nav.lists[0].rows[nav.lists[0].count - 2]].id;
    long took[20];
    for (int n = -5; n < 20; n++) {
        struct timespec from, to;
        now += 16;
        clock_gettime(COST_CLOCK, &from);
        if (what == 0) (void)im_navigation_view_on_event(&nav, &(im_input_event){.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN, .timestamp_ms = now}, scale);
        if (what == 1) (void)im_navigation_view_on_event(&nav, &(im_input_event){.kind = IM_INPUT_POINTER_WHEEL, .wheel_dy = n & 8 ? 120 : -120, .timestamp_ms = now,
                                                                                .dev_x = nav.bounds.left + 100 * IM_ONE, .dev_y = nav.bounds.top + 200 * IM_ONE}, scale);
        if (what == 2) im_navigation_view_layout(&nav, (im_rect){bounds.left, bounds.top, bounds.right - (n & 1) * 20 * IM_ONE, bounds.bottom}, scale, now);
        if (what == 3 && !im_navigation_view_focus(&nav, IM_NAV_PART_ITEM, n & 1 ? first : last, true, now)) return -1;
        (void)im_navigation_view_step(&nav, now);
        if (!im_navigation_view_draw(&nav, &surface, now) || !im_navigation_view_draw_over(&nav, &surface, now)) return -1;
        clock_gettime(COST_CLOCK, &to);
        if (n >= 0) took[n] = (to.tv_sec - from.tv_sec) * 1000000L + (to.tv_nsec - from.tv_nsec) / 1000;
    }
    im_layer_destroy(&layers);
    qsort(took, 20, sizeof *took, by_size);
    return took[10];
}

int main(int argc, char **argv) {
    static char line[1 << 16];
    static uint8_t file[8 << 20];
    im_font font;
    im_fixed scale = IM_ONE;
    im_rect bounds = {0};
    const im_allocator alloc = {take, again, drop, NULL};
    im_appearance look = {.palette = {.theme = IM_LIGHT}, .text_scale_percent = 100};
    blue(&look.palette);
    FILE *in = argc > 1 ? fopen(argv[1], "rb") : NULL;
    const size_t size = in ? fread(file, 1, sizeof file, in) : 0;
    if (in) fclose(in);
    if (!size || !im_font_init(&font, file, size)) return 4;
    static uint8_t bold_file[8 << 20];
    im_font bold;
    in = argc > 2 ? fopen(argv[2], "rb") : NULL;
    const size_t bold_size = in ? fread(bold_file, 1, sizeof bold_file, in) : 0;
    if (in) fclose(in);
    if (!bold_size || !im_font_init(&bold, bold_file, bold_size)) return 4;
    const im_nav_fonts fonts = {&font, &bold, NULL};
    while (fgets(line, sizeof line, stdin)) {
        char *w[12] = {NULL};
        int n = 0;
        for (char *t = strtok(line, " \n"); t && n < 12; t = strtok(NULL, " \n")) w[n++] = t;
        if (!n) return 3;
        const char *word = w[0];
#define NUM(i) (w[i] ? strtol(w[i], NULL, 10) : 0)
#define SIZE(i) ((im_fixed)((w[i] ? strtod(w[i], NULL) : 0) * IM_ONE))
        bool used = false, event = true, done = false;
        im_input_event ev = {.timestamp_ms = now};
        const bool finger = word[0] == '@', pen = word[0] == '^';
        const char *what = word + (finger || pen);
        if (finger) ev.device = IM_DEVICE_TOUCH, ev.pointer_id = 7;
        if (pen) ev.device = IM_DEVICE_PEN, ev.pointer_id = 8, ev.pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, ev.pen_flags = (uint32_t)NUM(3);
        if (!strcmp(what, "move")) ev.kind = IM_INPUT_POINTER_MOVE;
        else if (!strcmp(what, "down")) ev.kind = IM_INPUT_POINTER_DOWN;
        else if (!strcmp(what, "up")) ev.kind = IM_INPUT_POINTER_UP;
        else if (!strcmp(what, "cancel")) ev.kind = IM_INPUT_POINTER_CANCEL;
        else if (!strcmp(what, "second")) ev.kind = IM_INPUT_POINTER_DOWN, ev.device = IM_DEVICE_TOUCH, ev.pointer_id = 9;
        else if (!strcmp(what, "leave")) ev.kind = IM_INPUT_POINTER_LEAVE;
        else if (!strcmp(what, "wheel")) ev.kind = IM_INPUT_POINTER_WHEEL, ev.wheel_dy = (int32_t)NUM(3);
        else if (!strcmp(what, "lost")) ev.kind = IM_INPUT_FOCUS_LOST;
        else if (!strcmp(what, "key")) ev.kind = IM_INPUT_KEY_DOWN, ev.key = (int32_t)NUM(1), ev.mods = (uint32_t)NUM(2), ev.key_repeat = NUM(3) != 0;
        else if (!strcmp(what, "keyup")) ev.kind = IM_INPUT_KEY_UP, ev.key = (int32_t)NUM(1), ev.mods = (uint32_t)NUM(2);
        else event = false;
        if (event && strncmp(what, "key", 3)) ev.dev_x = (im_fixed)((int64_t)NUM(1) * (IM_ONE / 64) * scale >> 16), ev.dev_y = (im_fixed)((int64_t)NUM(2) * (IM_ONE / 64) * scale >> 16);
        events[0] = 0, events_len = 0;
        said[0] = 0, said_len = 0;
        if (event) used = im_navigation_view_on_event(&nav, &ev, scale);
        else if (!strcmp(word, "new")) {
            if (alive) im_navigation_view_destroy(&nav);
            for (int i = 0; i < badge_count; i++) im_info_badge_destroy(&badges[i]);
            if (with_peers) im_peer_tree_destroy(&tree);
            with_peers = deaf_end = with_tip = false;
            if (held) return 2;
            for (size_t i = 0; i < entry_count; i++) free((void *)(uintptr_t)entries[i].text), free((void *)(uintptr_t)entries[i].automation_id);
            entry_count = 0, badge_count = 0, brief = false;
            alive = done = im_navigation_view_init(&nav, &look.palette, &fonts, alloc);
            nav.on_event = on_event;
            scale = IM_ONE, act_count = act_next = 0;
        } else if (!strcmp(word, "tips")) {
            im_tooltip_service_init(&tips);
            im_tooltip_init(&tip, &look.palette, &tips);
            im_tooltip_set_allocator(&tip, alloc);
            with_tip = done = true;
            im_navigation_view_set_tooltip(&nav, &tip, now);
        } else if (!strcmp(word, "peers")) {
            im_peer_id id;
            with_peers = im_peer_tree_init(&tree, alloc) == IM_PEER_OK && im_peer_add_listener(&tree, heard, NULL, &listener) == IM_PEER_OK;
            done = with_peers && im_navigation_view_create_peer(&nav, &tree, IM_PEER_NONE, &id) == IM_PEER_OK && id == nav.peer_id;
        } else if (!strcmp(word, "unpeer")) { /* after "peers" could not be done */
            if (tree.alloc.free) im_peer_tree_destroy(&tree);
            with_peers = false;
            done = nav.peer_id == IM_PEER_NONE && !nav.peer_tree;
        } else if (!strcmp(word, "template")) { /* the states of IM_NAVIGATION_VIEW_STATES that the template of WinUI has */
            bool there = false, first = true;
            for (int i = 0; i < IM_TEMPLATE_COUNT; i++) there = there || (im_templates[i].key && !strcmp(im_templates[i].key, im_template_navigation_view()) && !strcmp(im_templates[i].key, IM_NAVIGATION_VIEW_TEMPLATE_KEY));
            printf("{\"there\": %s, \"states\": [", there ? "true" : "false");
            char names[] = IM_NAVIGATION_VIEW_STATES ",Nowhere"; /* the last is of no template */
            im_engine_state sm;
            im_engine_states_init(&sm, IM_ENGINE_TEMPLATE_NAV_VIEW, &look.palette);
            for (char *one = strtok(names, ","); one; one = strtok(NULL, ","))
                if (im_engine_states_go_to(&sm, one, now)) printf("%s\"%s\"", first ? "" : ", ", one), first = false;
            printf("]}\n");
            fflush(stdout);
            continue;
        } else if (!strcmp(word, "tell")) {
            if (alive && nav.peer_id != IM_PEER_NONE) say_peer(nav.peer_id), puts("");
            else puts("null");
            fflush(stdout);
            continue;
        } else if (!strcmp(word, "ask")) {
            char *want = unhex(w[2]);
            done = through_peer(w[1], want) == 0;
            free(want);
        } else if (!strcmp(word, "deaf")) deaf_end = true;
        else if (!strcmp(word, "clear")) entry_count = 0;
        else if (!strcmp(word, "add")) {
            /* id kind depth footer disabled not_chosen letter badge text automation_id */
            im_nav_entry *e = &entries[entry_count++];
            *e = (im_nav_entry){.id = (uint32_t)strtoul(w[1], NULL, 10), .kind = (im_nav_kind)NUM(2), .depth = (int)NUM(3), .footer = NUM(4) != 0, .disabled = NUM(5) != 0, .not_chosen = NUM(6) != 0, .letter = (uint32_t)NUM(7),
                                .text = unhex(w[9]), .automation_id = unhex(w[10])};
            if (NUM(8) >= 0 && badge_count < 8) {
                const im_info_badge_options options = {.alloc = alloc, .palette = look.palette, .font = &font, .value = (int32_t)NUM(8), .text_scale = 100};
                badge_values[badge_count] = options.value;
                e->badge = &badges[badge_count++];
                im_info_badge_init(e->badge);
                (void)im_info_badge_update(e->badge, &options, now);
            }
            continue;
        } else if (!strcmp(word, "set")) done = im_navigation_view_set_entries(&nav, entries, w[1] ? (size_t)NUM(1) : entry_count, now);
        else if (!strcmp(word, "place")) {
            bounds = (im_rect){SIZE(1), SIZE(2), SIZE(1) + SIZE(3), SIZE(2) + SIZE(4)};
            if (w[5]) scale = (im_fixed)(NUM(5) * IM_ONE / 100);
            im_navigation_view_layout(&nav, bounds, scale, now);
        } else if (!strcmp(word, "room")) nav.room = (im_rect){SIZE(1), SIZE(2), SIZE(3), SIZE(4)};
        else if (!strcmp(word, "pane")) im_navigation_view_set_pane(&nav, (im_nav_pane)NUM(1), now);
        else if (!strcmp(word, "lengths")) done = im_navigation_view_set_lengths(&nav, SIZE(1), SIZE(2), SIZE(3), SIZE(4), now);
        else if (!strcmp(word, "places")) {
            static char *title;
            const im_nav_places places = {SIZE(1), NUM(2) != 0, SIZE(3), SIZE(4), SIZE(5), SIZE(6), NUM(7) != 0, NUM(8) != 0, NUM(9) != 0};
            free(title);
            title = unhex(w[10]);
            done = im_navigation_view_set_places(&nav, &places, title, now);
        } else if (!strcmp(word, "buttons")) im_navigation_view_set_buttons(&nav, NUM(1), NUM(2), NUM(3), NUM(4), now);
        else if (!strcmp(word, "shown")) im_navigation_view_set_pane_shown(&nav, NUM(1), now);
        else if (!strcmp(word, "open")) im_navigation_view_open(&nav, NUM(1), now);
        else if (!strcmp(word, "choose")) done = im_navigation_view_choose(&nav, (uint32_t)strtoul(w[1], NULL, 10), now);
        else if (!strcmp(word, "expand")) done = im_navigation_view_expand(&nav, (uint32_t)NUM(1), NUM(2), now);
        else if (!strcmp(word, "activate")) done = im_navigation_view_activate(&nav, (im_nav_part)NUM(1), (uint32_t)strtoul(w[2] ? w[2] : "0", NULL, 10), now);
        else if (!strcmp(word, "focus")) im_navigation_view_set_focus(&nav, NUM(1), (im_nav_part)NUM(2), NUM(3), NUM(4), now);
        else if (!strcmp(word, "give")) done = im_navigation_view_focus(&nav, (im_nav_part)NUM(1), (uint32_t)strtoul(w[2], NULL, 10), true, now);
        else if (!strcmp(word, "on")) im_navigation_view_set_enabled(&nav, NUM(1), now);
        else if (!strcmp(word, "rtl")) im_navigation_view_set_rtl(&nav, NUM(1), now);
        else if (!strcmp(word, "still")) look.reduced_animation = NUM(1), im_navigation_view_set_appearance(&nav, &look, now);
        else if (!strcmp(word, "text")) look.text_scale_percent = (uint32_t)NUM(1), im_navigation_view_set_appearance(&nav, &look, now);
        else if (!strcmp(word, "theme")) {
            look.palette = (im_palette){.theme = (im_theme)NUM(1)};
            if (NUM(1) == IM_CONTRAST) im_palette_init_contrast(&look.palette, IM_CONTRAST_AQUATIC, 0xff0078d4u);
            else blue(&look.palette);
            for (int i = 0; i < badge_count; i++) { /* the badges are the program's */
                const im_info_badge_options options = {.alloc = alloc, .palette = look.palette, .font = &font, .value = badge_values[i], .text_scale = 100};
                (void)im_info_badge_update(&badges[i], &options, now);
            }
            im_navigation_view_set_appearance(&nav, &look, now);
        } else if (!strcmp(word, "paint")) done = paint(&look.palette, scale, w[1], w[2], NULL);
        else if (!strcmp(word, "listen") || !strcmp(word, "also")) {
            if (word[0] == 'l') act_count = act_next = 0;
            if (act_count == 4) return 3;
            acts[act_count].kind = (int)NUM(1), acts[act_count].act = (int)NUM(2), acts[act_count++].id = (uint32_t)NUM(3);
        } else if (!strcmp(word, "density")) done = im_navigation_view_set_density(&nav, NUM(1));
        else if (!strcmp(word, "words")) {
            static char *own[IM_NAV_WORDS];
            for (int i = 0; i < IM_NAV_WORDS; i++) {
                char *old = own[i];
                own[i] = w[i + 1] ? unhex(w[i + 1]) : NULL;
                words[i] = own[i];
                if (alive) im_navigation_view_set_words(&nav, words, now);
                free(old);
            }
        }
        else if (!strcmp(word, "brief")) brief = NUM(1) != 0;
        else if (!strcmp(word, "many")) { /* so many entries more, with numbers from one on; each tenth one has the next nine inside, or none does */
            for (long i = 0; i < NUM(1); i++) {
                char text[32];
                (void)snprintf(text, sizeof text, "Entry %ld", NUM(2) + i);
                entries[entry_count] = (im_nav_entry){.id = (uint32_t)(NUM(2) + i), .depth = !NUM(3) && i % 10 != 0, .letter = i % 2 ? 'x' : 0, .text = strcpy(malloc(strlen(text) + 1), text)};
                entry_count++;
            }
        } else if (!strcmp(word, "cost")) {
            printf("%ld\n", cost((int)NUM(1), &look.palette, scale, bounds));
            fflush(stdout);
            continue;
        }
        else if (!strcmp(word, "fail")) left = NUM(1) - 1, once = NUM(2) != 0;
        else if (!strcmp(word, "film")) { /* a picture of a part, added to a file: file x y width height */
            const int part[] = {(int)NUM(2), (int)NUM(3), (int)NUM(4), (int)NUM(5)};
            done = paint(&look.palette, scale, w[1], "ffffffff", part);
        }
        else if (!strcmp(word, "time")) {
            for (const uint32_t end = now + (uint32_t)NUM(1); now < end && alive;) {
                now += end - now < 16u ? end - now : 16u;
                used = im_navigation_view_step(&nav, now);
            }
        } else return 3;
        say_all(used, done);
        fflush(stdout);
    }
    if (alive) im_navigation_view_destroy(&nav);
    for (int i = 0; i < badge_count; i++) im_info_badge_destroy(&badges[i]);
    if (with_peers) im_peer_tree_destroy(&tree);
    return held ? 2 : 0;
}
