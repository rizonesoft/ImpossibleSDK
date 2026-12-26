/* What the keyboard, a mouse, a finger and a pen do to a button, a list view, a text box and a toggle switch in one tree,
   through the router that a window uses: the sixteen points of tools/check_control.py. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ui/controls/button.h"
#include "ui/controls/listview.h"
#include "ui/controls/text_box.h"
#include "ui/controls/toggle.h"
#include "ui/focus.h"
#include "ui/input.h"
#include "ui/resources.h"
#include "ui/tree.h"

#define U(n) ((im_fixed)((n) * IM_ONE))

static int bad;
static void check(int ok, const char *what, int line) {
    if (ok) return;
    printf("line %d: %s\n", line, what);
    bad++;
}
#define CHECK(x) check(!!(x), #x, __LINE__)

static void *take(void *ctx, size_t n) { (void)ctx; return malloc(n); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; return realloc(p, n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }

enum { BUTTON, LIST, TEXT, TOGGLE, COUNT };
static const im_rect places[COUNT] = {
    {U(20), U(20), U(120), U(52)}, {U(20), U(100), U(220), U(220)}, {U(20), U(260), U(220), U(292)}, {U(20), U(340), U(180), U(372)}};

static im_tree tree;
static im_focus_manager focus;
static im_input_router router;
static im_node *nodes[COUNT];
static im_button button;
static im_listview list;
static im_text_box text;
static im_toggle toggle;
static int clicks, picks, toggles;
static uint32_t now;
static im_font font;

static void clicked(im_button *b, void *ctx) { (void)b; (void)ctx; clicks++; }
static void picked(im_listview *v, void *ctx) { (void)v; (void)ctx; picks++; }
static void toggled(im_toggle *t, bool on, void *ctx) { (void)t; (void)on; (void)ctx; toggles++; }
static bool row(void *ctx, uint32_t i, im_list_item *out) {
    (void)i; (void)ctx; (void)out;
    return true;
}

static bool routed(im_routed_event *e, void *ctx) {
    (void)ctx;
    bool paint = false;
    for (int i = 0; i < COUNT; i++) {
        if (e->current_target != nodes[i] && e->input.kind != IM_INPUT_POINTER_LEAVE) continue;
        bool used = i == BUTTON ? im_button_handle_event(&button, &e->input, places[i], IM_ONE, &focus, now, &paint) :
                    i == LIST ? im_listview_handle_event(&list, &e->input, places[i], IM_ONE, &focus, now, &paint) :
                    i == TEXT ? im_text_box_on_event(&text, &e->input, places[i], IM_ONE, &focus, now, &paint) :
                    im_toggle_handle_event(&toggle, &e->input, places[i], IM_ONE, &focus, now, &paint);
        if (e->current_target == nodes[i]) return used;
    }
    return false;
}

static void send(im_input_event_kind kind, im_pointer_device device, int x, int y, uint32_t pen) {
    im_input_event e = {.kind = kind, .device = device, .pointer_id = device ? 5u : 0u, .dev_x = U(x), .dev_y = U(y), .timestamp_ms = now += 1000u,
                        .pointer_valid_mask = device == IM_DEVICE_PEN ? IM_POINTER_HAS_PEN_FLAGS : 0u, .pen_flags = pen};
    (void)im_input_route(&router, &e);
}
static void tap(im_pointer_device device, int x, int y, uint32_t pen) {
    send(IM_INPUT_POINTER_DOWN, device, x, y, pen);
    send(IM_INPUT_POINTER_UP, device, x, y, pen);
}
static void key(int vk) {
    im_input_event e = {.kind = IM_INPUT_KEY_DOWN, .key = vk, .timestamp_ms = now += 1000u};
    (void)im_input_route(&router, &e);
    e.kind = IM_INPUT_KEY_UP;
    (void)im_input_route(&router, &e);
}

/* How often each control did what it is for: a click, a row picked, a caret set by the pointer, a switch. */
static int done(int which) { return which == BUTTON ? clicks : which == LIST ? picks : which == TOGGLE ? toggles : (int)text.edit.active; }
static bool hovers(int which) {
    return which == BUTTON ? button.pointer_over : which == LIST ? list.hovered_index != IM_LISTVIEW_NO_INDEX :
           which == TEXT ? text.pointer_over : toggle.pointer_over;
}
static bool held(int which) {
    return which == BUTTON ? button.pointer_pressed : which == LIST ? list.pointer_pressed :
           which == TEXT ? text.selecting : toggle.pointer_pressed;
}

static void start(void) {
    im_appearance look;
    im_allocator heap = {.alloc = take, .realloc = grow, .free = give};
    im_appearance_defaults(&look);
    clicks = picks = toggles = 0;
    CHECK(im_tree_init(&tree, heap));
    im_node *root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){0, 0, U(400), U(400)};
    tree.root = root;
    static const char *const keys[] = {"B", "L", "T", "S"};
    for (int i = 0; i < COUNT; i++) {
        nodes[i] = im_tree_create_node(&tree, i == BUTTON ? IM_ELEM_BUTTON : IM_ELEM_CONTENT_CONTROL, keys[i]);
        nodes[i]->absolute_rect = places[i];
        CHECK(im_tree_append_child(&tree, root, nodes[i]));
        im_node_set_access_key(nodes[i], keys[i]);
    }
    CHECK(im_focus_init(&focus, &tree) && im_input_router_init(&router, &tree, &focus, IM_ONE));
    im_input_router_set_handler(&router, routed, NULL);
    im_button_init(&button, IM_BUTTON, &look.palette);
    button.on_click = clicked;
    im_button_attach_node(&button, nodes[BUTTON], NULL);
    CHECK(im_listview_init(&list, heap, &look.palette));
    im_listview_set_items(&list, 40u, row, NULL);
    list.on_selection_changed = picked;
    im_listview_attach_node(&list, nodes[LIST], NULL);
    CHECK(im_text_box_init(&text, heap, NULL, &look.palette));
    im_text_box_set_font(&text, &font, 0);
    CHECK(im_text_box_set_text(&text, "A line of text", 14u, 0u));
    im_text_box_select(&text, 0u, 0u);
    im_text_box_attach_node(&text, nodes[TEXT], NULL);
    im_toggle_init(&toggle, &look.palette);
    toggle.on_toggled = toggled;
    im_toggle_attach_node(&toggle, nodes[TOGGLE], NULL);
}
static void end(void) {
    im_button_destroy(&button);
    im_listview_destroy(&list);
    im_text_box_destroy(&text);
    im_toggle_destroy(&toggle);
    im_input_router_destroy(&router);
    im_focus_destroy(&focus);
    im_tree_destroy(&tree);
}

static void keyboard(int which) {
    static const int act[COUNT] = {IM_VK_SPACE, IM_VK_DOWN, IM_VK_RIGHT, IM_VK_SPACE};
    for (int i = 0; i <= which; i++) key(IM_VK_TAB);
    /* A text box shows its focus by its own border: UseSystemFocusVisuals is off in its style. */
    CHECK(im_focus_current(&focus) == nodes[which] && im_engine_node_shows_focus_visual(nodes[which]) == (which != TEXT));
    if (which == LIST) im_listview_set_focus(&list, true);
    if (which == TEXT) im_text_box_set_focus(&text, true, now);
    int before = done(which);
    key(act[which]);
    CHECK(done(which) == before + 1);
    /* Its access key brings the focus back from elsewhere. */
    CHECK(im_focus_set(&focus, nodes[(which + 1) % COUNT], IM_FOCUS_PROGRAMMATIC));
    CHECK(im_focus_activate_access_key(&focus, nodes[which]->name) == nodes[which] && im_focus_current(&focus) == nodes[which]);
    key(act[which]);
    CHECK(done(which) == before + 2);
}

static void pointer(int which) {
    int x = 50, y = places[which].top / IM_ONE + 16;
    send(IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, x, y, 0u);
    CHECK(hovers(which));
    int before = done(which);
    tap(IM_DEVICE_MOUSE, x, y, 0u);
    CHECK(done(which) > before && im_focus_current(&focus) == nodes[which] && !im_engine_node_shows_focus_visual(nodes[which]));
    /* The pointer that went down here belongs to the control wherever it goes, until it is taken away. */
    before = done(which);
    send(IM_INPUT_POINTER_DOWN, IM_DEVICE_MOUSE, x, y, 0u);
    send(IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, 390, 390, 0u);
    CHECK(held(which));
    send(IM_INPUT_POINTER_CANCEL, IM_DEVICE_MOUSE, 390, 390, 0u);
    CHECK(!held(which));
    before = done(which);
    send(IM_INPUT_POINTER_UP, IM_DEVICE_MOUSE, x, y, 0u);
    CHECK(done(which) == before);
    send(IM_INPUT_POINTER_MOVE, IM_DEVICE_MOUSE, x, y, 0u);
    CHECK(hovers(which));
    send(IM_INPUT_POINTER_LEAVE, IM_DEVICE_MOUSE, x, y, 0u);
    CHECK(!hovers(which));
}

static void touch(int which) {
    int top = places[which].top / IM_ONE, before = done(which);
    tap(IM_DEVICE_TOUCH, 50, top + 16, 0u);
    CHECK(done(which) > before && !hovers(which));
    if (which == LIST) {
        /* A finger that moves drags the rows and picks none. */
        before = picks;
        send(IM_INPUT_POINTER_DOWN, IM_DEVICE_TOUCH, 50, 200, 0u);
        send(IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 50, 140, 0u);
        send(IM_INPUT_POINTER_UP, IM_DEVICE_TOUCH, 50, 140, 0u);
        CHECK(list.scroll_y == U(60) && picks == before);
        return;
    }
    /* These are 32 high, and a finger reaches 4 more above and below; a mouse does not. */
    if (which == TEXT) im_text_box_select(&text, 0u, 0u);
    before = done(which);
    tap(IM_DEVICE_MOUSE, 50, top - 3, 0u);
    tap(IM_DEVICE_TOUCH, 50, top - 5, 0u);
    CHECK(done(which) == before);
    tap(IM_DEVICE_TOUCH, 50, top - 3, 0u);
    CHECK(done(which) > before);
}

static void pen(int which) {
    int x = 50, y = places[which].top / IM_ONE + 16, before = done(which);
    const uint32_t others[] = {IM_PEN_FLAG_BARREL, IM_PEN_FLAG_ERASER, IM_PEN_FLAG_INVERTED};
    for (int i = 0; i < 3; i++) {
        tap(IM_DEVICE_PEN, x, y, others[i] | IM_PEN_FLAG_IN_CONTACT);
        /* On a text box the barrel button is the right button: without a selection the caret goes there. */
        if (which == TEXT && i == 0) {
            CHECK(done(which) != before);
            im_text_box_select(&text, 0u, 0u);
            before = done(which);
        }
    }
    CHECK(done(which) == before);
    send(IM_INPUT_POINTER_MOVE, IM_DEVICE_PEN, x, y, 0u);
    CHECK(hovers(which));
    tap(IM_DEVICE_PEN, x, y, IM_PEN_FLAG_IN_CONTACT);
    CHECK(done(which) > before);
    send(IM_INPUT_POINTER_LEAVE, IM_DEVICE_PEN, x, y, 0u);
    CHECK(!hovers(which));
}

/* Which control the router gives a press beside two of them to: 32 high each, with 4 between them. */
static im_node *meant(im_pointer_device device, int y) {
    im_input_event e = {.kind = IM_INPUT_POINTER_DOWN, .device = device, .pointer_id = 7u, .dev_x = U(300), .dev_y = U(y), .timestamp_ms = now += 1000u};
    im_node *node = im_input_route(&router, &e).target;
    e.kind = IM_INPUT_POINTER_CANCEL;
    (void)im_input_route(&router, &e);
    return node;
}
static void nearest(void) {
    im_node *above = im_tree_create_node(&tree, IM_ELEM_BUTTON, "above"), *below = im_tree_create_node(&tree, IM_ELEM_BUTTON, "below");
    above->absolute_rect = (im_rect){U(260), U(100), U(340), U(132)};
    below->absolute_rect = (im_rect){U(260), U(136), U(340), U(168)};
    CHECK(im_tree_append_child(&tree, tree.root, above) && im_tree_append_child(&tree, tree.root, below));
    CHECK(meant(IM_DEVICE_TOUCH, 97) == above && meant(IM_DEVICE_TOUCH, 133) == above && meant(IM_DEVICE_TOUCH, 135) == below);
    CHECK(meant(IM_DEVICE_TOUCH, 170) == below && meant(IM_DEVICE_TOUCH, 94) == tree.root && meant(IM_DEVICE_TOUCH, 173) == tree.root);
    CHECK(meant(IM_DEVICE_MOUSE, 133) == tree.root && meant(IM_DEVICE_PEN, 133) == tree.root);
    /* A finger hovers over nothing, so nothing is left when it goes. */
    send(IM_INPUT_POINTER_MOVE, IM_DEVICE_TOUCH, 300, 110, 0u);
    CHECK(!router.hovered);
    below->is_enabled = false;
    CHECK(meant(IM_DEVICE_TOUCH, 135) == above && meant(IM_DEVICE_TOUCH, 170) == tree.root);
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    size_t size = file ? fread(bytes, 1, sizeof bytes, file) : 0u;
    if (file) fclose(file);
    if (!im_font_init(&font, bytes, size)) return 2;
    static const char *const names[] = {"button", "listview", "textbox", "toggle"};
    static const struct { const char *name; void (*run)(int); } points[] = {{"keyboard", keyboard}, {"pointer", pointer}, {"touch", touch}, {"pen", pen}};
    for (int c = 0; c < COUNT; c++) {
        for (int p = 0; p < 4; p++) {
            int before = bad;
            start();
            points[p].run(c);
            end();
            if (bad != before) printf("FAILED %s %s\n", names[c], points[p].name);
        }
    }
    start();
    nearest();
    end();
    if (!bad) puts("input points: ok");
    return bad != 0;
}
