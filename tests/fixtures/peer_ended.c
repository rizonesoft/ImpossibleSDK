/* A listener ends a control while its peer is made: at each event in turn, with the control's memory given back at once. Then it takes
   only the peer away, or the whole tree, and at last each allocation is refused in turn. Run with the address checks of the compiler. */
#include "controls/button.h"
#include "controls/calendar_view.h"
#include "controls/content_dialog.h"
#include "controls/info_badge.h"
#include "controls/listview.h"
#include "controls/menu.h"
#include "controls/navigation_view.h"
#include "controls/number_box.h"
#include "controls/scroll_bar.h"
#include "controls/scroll_view.h"
#include "controls/text_box.h"
#include "controls/title_bar.h"
#include "controls/toggle.h"
#include "controls/tooltip.h"
#include "font.h"
#include "host.h"
#include "peer.h"
#include "popup.h"
#include "theme.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define D(n) ((im_fixed)((n) * IM_ONE))
#define TEN "ten bytes "
/* What the window says of itself, longer than any buffer on the way. */
#define HELP "Its own help" TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN TEN

static int failures;
static const char *who = "", *doing = "";
static int at;
static bool moved;
#define CHECK(x) do { if (!(x)) { failures++; if (failures < 40) fprintf(stderr, "%s, %s %d%s, line %d: %s\n", who, doing, at, moved ? ", from another tree" : "", __LINE__, #x); } } while (0)

/* The heap of the controls, and that of the trees, which refuses its fail-th allocation. */
static void *allocate(void *ctx, size_t size) {
    int *left = ctx;
    if (left && *left > 0 && --*left == 0) return NULL;
    return malloc(size);
}
static void *resize(void *ctx, void *p, size_t old, size_t size) {
    (void)old;
    int *left = ctx;
    if (left && *left > 0 && --*left == 0) return NULL;
    return realloc(p, size);
}
static void release(void *ctx, void *p, size_t size) {
    (void)ctx;
    (void)size;
    free(p);
}
static const im_allocator heap = {allocate, resize, release, NULL};

static im_appearance look;
static im_font font;
static const im_host no_host;

/* ---- The controls. ---- */

static void *new_button(void) {
    im_button *c = malloc(sizeof *c);
    im_button_init(c, IM_BUTTON, &look.palette);
    im_button_set_label(c, &font, "Open", 4);
    return c;
}
static void *new_toggle(void) {
    im_toggle *c = malloc(sizeof *c);
    im_toggle_init(c, &look.palette);
    return c;
}
static void *new_text(void) {
    im_text_box *c = malloc(sizeof *c);
    if (!im_text_box_init(c, heap, &no_host, &look.palette)) exit(3);
    return c;
}
static void *new_number(void) {
    im_number_box *c = malloc(sizeof *c);
    if (!im_number_box_init(c, heap, &no_host, &look.palette)) exit(3);
    im_number_box_set_buttons(c, IM_NUMBER_BUTTONS_INLINE, 0);
    im_number_box_set_name(c, "How many");
    return c;
}
static bool item(void *ctx, uint32_t index, im_list_item *out) {
    (void)ctx;
    (void)index;
    out->text = "Line";
    out->text_len = 4;
    return true;
}
static void *new_list(void) {
    im_listview *c = malloc(sizeof *c);
    if (!im_listview_init(c, heap, &look.palette)) exit(3);
    im_listview_set_items(c, 3u, item, NULL);
    return c;
}
static im_tooltip_service service;
static void *new_tip(void) {
    im_tooltip *c = malloc(sizeof *c);
    im_tooltip_init(c, &look.palette, &service);
    im_tooltip_set_allocator(c, heap);
    im_tooltip_set_text(c, &font, "Tip", 3);
    return c;
}
static void *new_empty_tip(void) {
    im_tooltip *c = new_tip();
    im_tooltip_set_text(c, &font, NULL, 0);
    return c;
}
static const im_menu_item inside[] = {{.kind = IM_MENU_COMMAND, .label = "Inside"}};
static const im_menu_item lines[] = {{.kind = IM_MENU_COMMAND, .label = "Open", .hint = "Ctrl+O", .access_key = 'O'}, {.kind = IM_MENU_SEPARATOR},
                                     {.kind = IM_MENU_TOGGLE, .label = "Wrap", .checked = true}, {.kind = IM_MENU_SUBMENU, .label = "More", .children = inside, .count = 1}};
typedef struct menu_and_rows {
    im_menu menu;
    im_menu_row rows[4];
} menu_and_rows;
static bool acted(im_menu *menu, im_menu_action action, size_t index, void *ctx) {
    (void)menu;
    (void)action;
    (void)index;
    (void)ctx;
    return true;
}
static void *new_menu(void) {
    menu_and_rows *c = malloc(sizeof *c);
    im_menu_init(&c->menu);
    memset(c->rows, 0, sizeof c->rows);
    const im_menu_options o = {.alloc = heap, .font = &font, .palette = look.palette, .max_width = D(400), .max_height = D(400), .text_scale = 100};
    if (!im_menu_show(&c->menu, &o, lines, 4, c->rows, acted, NULL)) exit(3);
    return c;
}
static void *new_title(void) {
    im_title_bar *c = malloc(sizeof *c);
    im_title_bar_init(c);
    const im_title_bar_options o = {.width = D(600), .title = "Title", .subtitle = "More", .name = "Window", .icon = (im_icon_id)1, .back = true, .pane = true,
                                    .text_scale = 100, .palette = look.palette, .alloc = heap, .caption = {.font = &font, .font_size = D(12)}};
    if (!im_title_bar_update(c, &o, 0)) exit(3);
    return c;
}
/* The keyboard is in it before anybody asks for its peer: the peer tells of that as well. */
static void *new_focused_title(void) {
    im_title_bar *c = new_title();
    if (!im_title_bar_focus(c, IM_TITLE_BACK, 0)) exit(3);
    return c;
}
static void *new_view(void) {
    im_scroll_view *c = malloc(sizeof *c);
    im_scroll_view_init(c, &look.palette);
    return c;
}
static void *new_bar(void) {
    im_scroll_bar *c = malloc(sizeof *c);
    im_scroll_bar_init(c, &look.palette, false);
    return c;
}
static void *new_badge(void) {
    im_info_badge *c = malloc(sizeof *c);
    im_info_badge_init(c);
    const im_info_badge_options o = {.alloc = heap, .palette = look.palette, .font = &font, .value = 7, .text_scale = 100};
    if (!im_info_badge_update(c, &o, 0)) exit(3);
    return c;
}
static im_calendar_names names;
static void *new_calendar(void) {
    enum { ROOM = 32 };
    struct { im_calendar_view view; im_calendar_run room[ROOM]; } *c = malloc(sizeof *c);
    const im_calendar_fonts fonts = {.body = &font, .semibold = &font, .alloc = heap};
    if (!im_calendar_view_init(&c->view, &look.palette, &names, &fonts, c->room, ROOM, 16941)) exit(3);
    im_calendar_view_layout(&c->view, (im_rect){0, 0, D(300), D(350)}, IM_ONE, 0);
    return c;
}
static void *new_navigation(void) {
    im_navigation_view *c = malloc(sizeof *c);
    const im_nav_fonts fonts = {.body = &font, .semibold = &font};
    const im_nav_entry entries[] = {{.id = 1, .text = "Home"}, {.id = 2, .text = "Files"}, {.id = 3, .text = "Help", .footer = true}};
    if (!im_navigation_view_init(c, &look.palette, &fonts, heap) || !im_navigation_view_set_entries(c, entries, 3, 0)) exit(3);
    im_navigation_view_layout(c, (im_rect){0, 0, D(1200), D(600)}, IM_ONE, 0);
    return c;
}

static void end_menu(void *c) { im_menu_close(&((menu_and_rows *)c)->menu); }
static im_peer_result peer_menu(void *c, im_peer_tree *tree, im_peer_id parent, im_peer_id *out) { return im_menu_create_peer(&((menu_and_rows *)c)->menu, tree, parent, out); }
/* The parent is the peer that the tip belongs to as well. */
static im_peer_result peer_tip(void *c, im_peer_tree *tree, im_peer_id parent, im_peer_id *out) { return im_tooltip_create_peer(c, tree, parent, parent, out); }

#define ENDS(name, type, destroy, create) \
    static void end_##name(void *c) { destroy((type *)c); } \
    static im_peer_result peer_##name(void *c, im_peer_tree *tree, im_peer_id parent, im_peer_id *out) { return create((type *)c, tree, parent, out); }
ENDS(button, im_button, im_button_destroy, im_button_create_peer)
ENDS(toggle, im_toggle, im_toggle_destroy, im_toggle_create_peer)
ENDS(text, im_text_box, im_text_box_destroy, im_text_box_create_peer)
ENDS(number, im_number_box, im_number_box_destroy, im_number_box_create_peer)
ENDS(list, im_listview, im_listview_destroy, im_listview_create_peer)
ENDS(title, im_title_bar, im_title_bar_destroy, im_title_bar_create_peer)
ENDS(view, im_scroll_view, im_scroll_view_destroy, im_scroll_view_create_peer)
ENDS(bar, im_scroll_bar, im_scroll_bar_destroy, im_scroll_bar_create_peer)
ENDS(badge, im_info_badge, im_info_badge_destroy, im_info_badge_create_peer)
ENDS(calendar, im_calendar_view, im_calendar_view_destroy, im_calendar_view_create_peer)
ENDS(navigation, im_navigation_view, im_navigation_view_destroy, im_navigation_view_create_peer)
static void end_tip(void *c) { im_tooltip_destroy(c); }

static void lay_calendar(void *c) { im_calendar_view_layout(c, (im_rect){0, 0, D(300), D(350)}, IM_ONE, 0); }
static void lay_navigation(void *c) { im_navigation_view_layout(c, (im_rect){0, 0, D(1200), D(600)}, IM_ONE, 0); }

typedef struct control {
    const char *name;
    void *(*make)(void);
    void (*end)(void *);
    im_peer_result (*peer)(void *, im_peer_tree *, im_peer_id, im_peer_id *);
    bool moves; /* it takes its peer to another tree when it is asked for one there */
    void (*again)(void *); /* it makes the peers of its many parts anew at each layout: one that is missing comes back then */
} control;
static const control controls[] = {
    {"button", new_button, end_button, peer_button, true, NULL},
    {"toggle", new_toggle, end_toggle, peer_toggle, true, NULL},
    {"text_box", new_text, end_text, peer_text, true, NULL},
    {"number_box", new_number, end_number, peer_number, true, NULL},
    {"listview", new_list, end_list, peer_list, true, NULL},
    {"tooltip", new_tip, end_tip, peer_tip, true, NULL},
    {"tooltip", new_empty_tip, end_tip, peer_tip, true, NULL},
    {"scroll_view", new_view, end_view, peer_view, true, NULL},
    {"menu", new_menu, end_menu, peer_menu, false, NULL},
    {"title_bar", new_title, end_title, peer_title, false, NULL},
    {"title_bar", new_focused_title, end_title, peer_title, false, NULL},
    {"scroll_bar", new_bar, end_bar, peer_bar, false, NULL},
    {"info_badge", new_badge, end_badge, peer_badge, false, NULL},
    {"calendar_view", new_calendar, end_calendar, peer_calendar, false, lay_calendar},
    {"navigation_view", new_navigation, end_navigation, peer_navigation, false, lay_navigation},
};

/* ---- The trees, and what is done in them at one event. ---- */

typedef struct world {
    im_peer_tree tree;
    im_peer_id window;
    int refuse;
} world;
static world here, there; /* where the peer is made, and where it was before */

typedef enum deed { END, TAKE, PART, TREE } deed;
static struct { int left, then, heard; bool part; deed what; const control *kind; void *it; bool done; } plan;

static void heard(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree;
    (void)ctx;
    plan.heard++;
    if (!plan.left || --plan.left) return;
    plan.done = true;
    const deed what = plan.what;
    if (plan.then) plan.what = END, plan.left = plan.then, plan.then = 0; /* and the control itself ends in what that makes heard */
    if (what == END) {
        void *it = plan.it;
        plan.it = NULL;
        plan.kind->end(it);
        free(it);
    } else if (what == TREE) im_peer_tree_destroy(&here.tree);
    else if (what == PART) { /* the very peer that is announced, which can be one part of the control */
        plan.part = tree == &here.tree && ev->kind == IM_PEER_EVENT_STRUCTURE_CHILD_ADDED;
        if (plan.part) (void)im_peer_remove(tree, ev->related_peer);
    }
    else {
        im_peer_info window;
        if (im_peer_get_info(&here.tree, here.window, &window) == IM_PEER_OK && window.first_child != IM_PEER_NONE) (void)im_peer_remove(&here.tree, window.first_child);
    }
}

static void open_world(world *w) {
    memset(w, 0, sizeof *w);
    uint64_t id;
    const im_peer_desc about = {.role = IM_ROLE_WINDOW, .class_name = "Window", .explicit_name = "Window", .help_text = HELP,
                                .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT};
    if (im_peer_tree_init(&w->tree, (im_allocator){allocate, resize, release, &w->refuse}) != IM_PEER_OK ||
        im_peer_create(&w->tree, IM_PEER_NONE, &about, &w->window) != IM_PEER_OK || im_peer_add_listener(&w->tree, heard, NULL, &id) != IM_PEER_OK) exit(3);
}

/* Every peer of the tree but the window. */
static uint32_t peers(const world *w) {
    uint32_t n = 0;
    for (uint32_t i = 0; i < w->tree.slot_count; i++) n += w->tree.slots[i].alive;
    return n ? n - 1u : 0u;
}

static bool helps(const world *w, const char *text) {
    im_peer_info info;
    return im_peer_get_info(&w->tree, w->window, &info) == IM_PEER_OK && info.help_text && !strcmp(info.help_text, text);
}

static void start(const control *c, deed what) {
    memset(&plan, 0, sizeof plan);
    open_world(&here);
    open_world(&there);
    plan.kind = c;
    plan.what = what;
    plan.it = c->make();
    im_peer_id id;
    if (moved) CHECK(c->peer(plan.it, &there.tree, there.window, &id) == IM_PEER_OK && peers(&there));
    plan.heard = 0;
}

static void stop(void) {
    if (plan.it) plan.kind->end(plan.it), free(plan.it);
    im_peer_tree_destroy(&here.tree);
    im_peer_tree_destroy(&there.tree);
}

/* It can be had in a tree of its own, whatever happened before, and takes all of it along when it ends. */
static void works(const control *c) {
    world other;
    im_peer_id id = IM_PEER_NONE;
    plan.left = 0;
    if (!c->moves && here.tree.slots && peers(&here)) return; /* it still is in the first */
    open_world(&other);
    CHECK(c->peer(plan.it, &other.tree, other.window, &id) == IM_PEER_OK && im_peer_is_alive(&other.tree, id));
    CHECK(!peers(&here) && !peers(&there));
    c->end(plan.it);
    free(plan.it);
    plan.it = NULL;
    CHECK(!peers(&other) && helps(&other, HELP));
    im_peer_tree_destroy(&other.tree);
}

static void one(const control *c) {
    static const char *const said[] = {"ended at", "peer taken at", "part taken at", "tree ended at"};
    who = c->name;
    for (int m = 0; m < (c->moves ? 2 : 1); m++) {
        moved = m;
        start(c, END);
        im_peer_id id = IM_PEER_NONE;
        doing = "nothing at", at = 0;
        CHECK(c->peer(plan.it, &here.tree, here.window, &id) == IM_PEER_OK && im_peer_is_alive(&here.tree, id) && !peers(&there));
        CHECK(helps(&there, HELP));
        const int events = plan.heard;
        const uint32_t whole = peers(&here);
        CHECK(events > 0);
        stop();
        for (int d = END; d <= TREE; d++)
            for (int n = 1; n <= events; n++) {
                doing = said[d], at = n;
                start(c, (deed)d);
                plan.left = n;
                id = 77;
                const im_peer_result r = c->peer(plan.it, &here.tree, here.window, &id);
                CHECK(plan.done);
                if (d == END) {
                    CHECK(r == IM_PEER_ERR_REMOVED && id == IM_PEER_NONE);
                    CHECK(!peers(&here) && !peers(&there) && helps(&here, HELP) && helps(&there, HELP));
                } else {
                    /* The first event of a move can come before there is a new peer to take. */
                    CHECK(r == IM_PEER_OK ? d != TREE && im_peer_is_alive(&here.tree, id) : r == IM_PEER_ERR_REMOVED && id == IM_PEER_NONE && !peers(&here));
                    CHECK(!peers(&there) && helps(&there, HELP));
                    if (r == IM_PEER_OK && d == PART) { /* all of it, or nothing */
                        if (c->again) c->again(plan.it);
                        CHECK((c->again || !plan.part) && peers(&here) == whole);
                    }
                    works(c);
                }
                stop();
            }
        /* Two in a row: the peer is taken, and one of the events that follow ends the control. */
        for (int n = 1; n <= events; n++)
            for (int m2 = 1; m2 <= 4; m2++) {
                doing = m2 == 1 ? "taken and ended at once at" : m2 == 2 ? "taken and ended a little later at" : "taken and ended later at", at = n;
                start(c, TAKE);
                plan.left = n, plan.then = m2;
                id = 77;
                const im_peer_result r = c->peer(plan.it, &here.tree, here.window, &id);
                plan.left = plan.then = 0;
                if (!plan.it) CHECK(r != IM_PEER_OK && id == IM_PEER_NONE && !peers(&here) && !peers(&there) && helps(&here, HELP) && helps(&there, HELP));
                stop();
            }
        /* The tree that it leaves has no memory: nothing on the way out may need any. */
        for (int n = 1; moved && n < 4; n++) {
            doing = "no memory before at", at = n;
            start(c, END);
            there.refuse = n;
            id = 77;
            CHECK(c->peer(plan.it, &here.tree, here.window, &id) == IM_PEER_OK && peers(&here) == whole && !peers(&there) && helps(&there, HELP));
            stop();
        }
        for (int n = 1; n < 200; n++) {
            doing = "no memory at", at = n;
            start(c, END);
            const uint32_t had = peers(&there);
            here.refuse = n;
            id = 77;
            const im_peer_result r = c->peer(plan.it, &here.tree, here.window, &id);
            const bool refused = here.refuse == 0;
            here.refuse = 0;
            if (r == IM_PEER_OK && c->again) c->again(plan.it);
            if (r == IM_PEER_OK) CHECK(peers(&here) == whole && !peers(&there) && helps(&there, HELP));
            else {
                CHECK(refused && r == IM_PEER_ERR_NO_MEMORY && id == IM_PEER_NONE && !peers(&here) && peers(&there) == had);
                CHECK(helps(&here, HELP) && helps(&there, moved && c->make == new_tip ? "Tip" : HELP));
                if (moved) { /* the old one answers for the control as before */
                    im_peer_info window, info;
                    CHECK(im_peer_get_info(&there.tree, there.window, &window) == IM_PEER_OK && im_peer_get_info(&there.tree, window.first_child, &info) == IM_PEER_OK);
                    const im_peer_id before = window.first_child;
                    CHECK(c->peer(plan.it, &there.tree, there.window, &id) == IM_PEER_OK && id == before);
                    if (c->make == new_toggle) {
                        const bool was = ((im_toggle *)plan.it)->is_on;
                        CHECK(im_peer_toggle(&there.tree, before) == IM_PEER_OK && ((im_toggle *)plan.it)->is_on != was);
                    }
                    im_peer_range_info range;
                    if (c->make == new_number) { /* and so do the parts of a number box */
                        im_number_box *nb = plan.it;
                        im_number_box_set_value(nb, im_number_make(3, 0), 0);
                        CHECK(im_peer_range_get(&there.tree, before, &range) == IM_PEER_OK && peers(&there) == had && nb->text.peer_tree == &there.tree);
                        CHECK(nb->up.peer_tree == &there.tree && im_peer_invoke(&there.tree, nb->up.peer_id) == IM_PEER_OK && im_number_compare(nb->value, im_number_make(4, 0)) == 0);
                    }
                    if (c->make == new_text) CHECK(im_peer_set_value(&there.tree, before, "new", 3) == IM_PEER_OK && ((im_text_box *)plan.it)->edit.len == 3);
                }
                CHECK(c->peer(plan.it, &here.tree, here.window, &id) == IM_PEER_OK && im_peer_is_alive(&here.tree, id) && !peers(&there));
            }
            stop();
            if (!refused) break;
        }
    }
    moved = false;
}

/* ---- A row of a list, which goes with the list. ---- */

static void row(void) {
    who = "listview row", doing = "ended at", at = 1;
    start(&controls[4], END);
    im_peer_id id;
    CHECK(im_listview_create_peer(plan.it, &here.tree, here.window, &id) == IM_PEER_OK);
    plan.left = 1;
    CHECK(im_listview_create_row_peer(plan.it, &here.tree, 1u, &id) == IM_PEER_ERR_REMOVED && id == IM_PEER_NONE && plan.done && !peers(&here));
    stop();
    /* The rows of a list on its way to another tree answer for nobody once it is gone. */
    moved = true;
    start(&controls[4], END);
    CHECK(im_listview_create_row_peer(plan.it, &there.tree, 1u, &id) == IM_PEER_OK && im_peer_selection_item_select(&there.tree, id) == IM_PEER_OK);
    here.refuse = 1;
    im_peer_id other;
    CHECK(im_listview_create_peer(plan.it, &here.tree, here.window, &other) == IM_PEER_ERR_NO_MEMORY && im_peer_selection_item_select(&there.tree, id) == IM_PEER_OK);
    here.refuse = 0;
    stop();
    moved = false;
}

/* ---- What a manager shows: it outlives the call, and says no when the thing is gone again. ---- */

static im_popup_manager manager;
static int host_windows;
static im_host_result host_open(void *ctx, const im_host_popup_desc *desc, im_host_popup_handle *out) {
    (void)ctx;
    (void)desc;
    host_windows++;
    *out = 5u;
    return IM_HOST_OK;
}
static im_host_result host_close(void *ctx, im_host_popup_handle handle) {
    (void)ctx;
    (void)handle;
    host_windows--;
    return IM_HOST_OK;
}

typedef enum way { CLOSE, ALL, PEER, WHOLE, OTHER } way; /* OTHER: a button that was told of before */
static struct { int left, heard; way how; im_content_dialog *dialog; int opened, closed; bool press; } shown;
static void heard_shown(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)ctx;
    im_peer_info info;
    shown.heard++;
    if (shown.press && ev->kind == IM_PEER_EVENT_STRUCTURE_CHILD_ADDED && im_peer_get_info(tree, ev->related_peer, &info) == IM_PEER_OK && info.role == IM_ROLE_BUTTON) {
        shown.press = false;
        (void)im_peer_invoke(tree, ev->related_peer);
    }
    if (!shown.left || --shown.left) return;
    if (shown.how == ALL) im_popup_manager_destroy(&manager);
    else if (shown.how == PEER) (void)im_peer_remove(tree, ev->kind == IM_PEER_EVENT_STRUCTURE_CHILD_ADDED ? ev->related_peer : ev->peer);
    else if (shown.how == WHOLE) im_peer_tree_destroy(tree);
    else if (shown.how == OTHER) {
        for (int i = 2; i >= 0; i--) {
            const im_peer_id button = shown.dialog->actions[i];
            if (button == ev->related_peer || button == ev->peer || !im_peer_is_alive(tree, button)) continue;
            (void)im_peer_remove(tree, button);
            break;
        }
    }
    else if (shown.dialog) im_content_dialog_destroy(shown.dialog);
    else (void)im_popup_mgr_close(&manager, manager.stack[manager.count - 1u].id, IM_POPUP_CLOSE_PROGRAMMATIC);
}
static im_dialog_response told(im_content_dialog *dialog, im_dialog_event event, im_dialog_result result, uint64_t token, void *ctx) {
    (void)dialog;
    (void)result;
    (void)token;
    (void)ctx;
    shown.opened += event == IM_DIALOG_OPENED;
    shown.closed += event == IM_DIALOG_CLOSED;
    return IM_DIALOG_ALLOW;
}

static bool show(bool dialog, im_dialog_window *window, im_popup_id *id) {
    static im_host host;
    host.size = (uint32_t)sizeof host;
    host.version = IM_HOST_VERSION;
    host.popup_open = host_open;
    host.popup_close = host_close;
    im_popup_manager_init(&manager, heap, 1u << 16, &here.tree, here.window);
    im_popup_mgr_set_host(&manager, &host);
    *id = IM_POPUP_NONE;
    if (!dialog) {
        const im_popup_desc desc = {.host_mode = IM_POPUP_HOST_OWN_WINDOW, .move_focus_in = true, .bounds = {0, 0, D(100), D(50)}, .title_utf8 = "Pop-up"};
        return im_popup_mgr_open(&manager, &desc, 0, id);
    }
    const im_dialog_measure measure = {.palette = look.palette, .scale = IM_ONE, .width = D(800), .height = D(600), .desired_width = D(300), .title_height = D(30),
                                       .content_height = D(40), .button_height = D(32)};
    const im_dialog_options options = {.title = "Save?", .content = "It was changed.", .measure = &measure, .notify = told,
                                       .buttons = {{.label = "Save", .access_key = 'S'}, {.label = "Discard"}, {.label = "Cancel"}}, .default_button = IM_DIALOG_DEFAULT_PRIMARY};
    window->manager = &manager;
    return im_content_dialog_show(shown.dialog, window, &options) == IM_DIALOG_OK;
}

static void open_window(void) {
    memset(&here, 0, sizeof here);
    uint64_t listener;
    const im_peer_desc about = {.role = IM_ROLE_WINDOW, .class_name = "Window", .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT};
    if (im_peer_tree_init(&here.tree, heap) != IM_PEER_OK || im_peer_create(&here.tree, IM_PEER_NONE, &about, &here.window) != IM_PEER_OK ||
        im_peer_add_listener(&here.tree, heard_shown, NULL, &listener) != IM_PEER_OK) exit(3);
    memset(&shown, 0, sizeof shown);
}

/* A client that presses the first button at the moment that it hears of it. */
static void pressed_at_once(void) {
    who = "content_dialog", doing = "pressed", at = 1;
    open_window();
    im_dialog_window window = {0};
    im_popup_id id;
    shown.dialog = malloc(sizeof *shown.dialog);
    im_content_dialog_init(shown.dialog);
    shown.press = true;
    const bool ok = show(true, &window, &id);
    CHECK(!ok);
    CHECK(shown.closed == 1 && !shown.opened);
    CHECK(!window.current && !peers(&here));
    im_content_dialog_destroy(shown.dialog);
    free(shown.dialog);
    im_popup_manager_destroy(&manager);
    im_peer_tree_destroy(&here.tree);
}

static void managed(bool dialog) {
    who = dialog ? "content_dialog" : "popup";
    int events = 1;
    for (int how = CLOSE; how <= (dialog ? OTHER : WHOLE); how++)
        for (int n = 0; n <= events; n++) {
            static const char *const ways[] = {"closed at", "manager ended at", "peer taken at", "tree ended at", "another button taken at"};
            doing = ways[how], at = n;
            open_window();
            im_dialog_window window = {0};
            im_popup_id id;
            if (dialog) shown.dialog = malloc(sizeof *shown.dialog), im_content_dialog_init(shown.dialog);
            shown.how = (way)how;
            shown.left = n;
            const bool ok = show(dialog, &window, &id);
            if (!n) {
                events = shown.heard;
                CHECK(ok && events > 0 && manager.count == 1u && peers(&here) == (dialog ? 4u : 1u));
            } else if (how >= PEER) { /* it stands with all its peers or not at all */
                CHECK(ok ? manager.count == 1u && host_windows == !dialog && peers(&here) == (dialog ? 4u : 1u) : id == IM_POPUP_NONE && !manager.count && !host_windows && !window.current && !shown.opened);
            } else {
                CHECK(!ok && id == IM_POPUP_NONE && !manager.count && !peers(&here) && !host_windows && !window.current);
                CHECK(!shown.opened);
            }
            shown.left = 0;
            if (dialog) im_content_dialog_destroy(shown.dialog), free(shown.dialog);
            im_popup_manager_destroy(&manager);
            CHECK(!peers(&here) && !host_windows);
            im_peer_tree_destroy(&here.tree);
        }
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    FILE *f = fopen(argv[1], "rb");
    static unsigned char bytes[1 << 20];
    const size_t size = f ? fread(bytes, 1, sizeof bytes, f) : 0;
    if (f) fclose(f);
    if (!im_font_init(&font, bytes, size)) return 2;
    im_appearance_defaults(&look);
    im_calendar_names_default(&names, IM_CALENDAR_GREGORIAN);
    im_tooltip_service_init(&service);
    const char *only = argc > 2 ? argv[2] : NULL;
    for (size_t i = 0; i < sizeof controls / sizeof *controls; i++)
        if (!only || !strcmp(only, controls[i].name)) one(&controls[i]);
    if (!only || !strcmp(only, "listview")) row();
    if (!only || !strcmp(only, "popup")) managed(false);
    if (!only || !strcmp(only, "content_dialog")) managed(true), pressed_at_once();
    if (failures) return fprintf(stderr, "%d failures\n", failures), 1;
    puts("PEER_ENDED_OK");
    return 0;
}
