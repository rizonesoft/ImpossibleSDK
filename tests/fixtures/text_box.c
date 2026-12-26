/* Drives ui/controls/text_box.c for tests/test_control_text_box.py: one command a line, texts as hex, one answer a line.
   Points are in 1/64 DIP of the window, in which the box stands at (40, 40). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "accent.h"
#include "controls/text_box.h"
#include "focus.h"
#include "host.h"
#include "resources.h"
#include "states.h"
#include "tree.h"

static long left = -1; /* allocations until one fails; -1 is never */
static size_t held;

static void *take(void *ctx, size_t size) {
    (void)ctx;
    if (!left) return NULL;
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

static char clip[1 << 19];
static size_t clip_len;

/* What goes wrong with the clipboard: 1 it cannot be read, 2 it cannot be written, 3 it is taken away between its length and its text,
   4 a longer text comes there in between, 5 it is not there at all, 6 it has 17 MiB. */
static int trouble;

static im_host_result clip_get(void *ctx, char *buf, size_t cap, size_t *out_len) {
    (void)ctx;
    if (trouble == 5) return IM_HOST_UNSUPPORTED;
    if (trouble == 1 || (trouble == 3 && buf)) return IM_HOST_FAILED;
    if (trouble == 4 && buf) {
        *out_len = cap + 7u;
        for (size_t i = 0; i + 1u < cap; i++) buf[i] = 'z';
        if (cap) buf[cap - 1u] = 0;
        return IM_HOST_OK;
    }
    *out_len = trouble == 6 ? (size_t)17 << 20 : clip_len;
    if (buf && cap) {
        const size_t n = clip_len < cap - 1u ? clip_len : cap - 1u;
        memcpy(buf, clip, n);
        buf[n] = 0;
    }
    return IM_HOST_OK;
}

static im_host_result clip_set(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    if (trouble == 5) return IM_HOST_UNSUPPORTED;
    if (trouble == 2 || len > sizeof clip) return IM_HOST_FAILED;
    memcpy(clip, utf8, len);
    clip_len = len;
    return IM_HOST_OK;
}

static unsigned texts, selections, menus;
static bool end_it;
static uint32_t clock_ms;

/* What the box held when the program was told of it last. */
typedef struct known { uint64_t text; uint32_t anchor, active; } known;
static known knows;
static known holds(const im_text_box *tb) {
    known k = {.text = 14695981039346656037u, .anchor = tb->edit.anchor, .active = tb->edit.active};
    for (uint32_t i = 0; i < tb->edit.len; i++) k.text = (k.text ^ (uint8_t)tb->edit.text[i]) * 1099511628211u;
    return k;
}

/* What the program is told and asked, in its order: a letter for each, and a large one where nothing had changed. */
static char told[4096];
static size_t told_len;

/* What the program does once, inside of one of its own answers, and in which one: the letter that `told` has for it. */
static char answers_in;
static int answers;
static void tell(im_text_box *tb, char what) {
    const known now = holds(tb);
    const bool text = now.text != knows.text, moved = text || now.anchor != knows.anchor || now.active != knows.active;
    if (told_len + 1u < sizeof told) told[told_len++] = (what == 't' && !text) || (what == 's' && !moved) ? (char)(what - 32) : what;
    if (what == 't') knows.text = now.text;
    if (what == 's') knows.anchor = now.anchor, knows.active = now.active;
    if (what != answers_in) return;
    answers_in = 0;
    switch (answers) {
    case 0: im_text_box_destroy(tb); break;
    case 1: (void)im_text_box_set_text(tb, "nested", 6u, clock_ms); break;
    case 2: (void)im_text_box_do(tb, IM_TEXT_BOX_UNDO, clock_ms); break;
    case 3: (void)im_text_box_commit(tb, "zz", 2u, clock_ms); break;
    case 4: im_text_box_set_enabled(tb, false, clock_ms); break;
    default: im_text_box_select(tb, 0u, 0u); break;
    }
}

static void on_text(im_text_box *tb, void *ctx) {
    (void)ctx;
    texts++;
    if (end_it) im_text_box_destroy(tb);
    else tell(tb, 't');
}
static void on_selection(im_text_box *tb, void *ctx) {
    (void)ctx;
    selections++;
    tell(tb, 's');
}

/* The menu as a window shows it: ui/controls/menu.c with the entries of the box, and the entry that is chosen given back to it. */
static im_menu menu;
static im_menu_row menu_rows[IM_TEXT_BOX_COMMANDS];
static im_menu_options menu_options;
static const im_text_box_command *menu_commands;
static bool shows_menu;
static bool on_choice(im_menu *m, im_menu_action action, size_t index, void *ctx) {
    if (action == IM_MENU_EXECUTE) {
        const im_text_box_command chosen = menu_commands[index];
        im_menu_close(m);
        return im_text_box_do(ctx, chosen, clock_ms);
    }
    if (action == IM_MENU_DISMISS) im_menu_close(m);
    return true;
}

static void on_menu(im_text_box *tb, im_fixed x, im_fixed y, const im_menu_item *items, const im_text_box_command *commands, size_t count, void *ctx) {
    (void)x;
    (void)y;
    (void)ctx;
    menus = 0;
    menu_commands = commands;
    if (shows_menu && !im_menu_show(&menu, &menu_options, items, count, menu_rows, on_choice, tb)) exit(5);
    for (size_t i = 0; i < count; i++) menus |= items[i].label ? 1u << commands[i] : 0u;
    tell(tb, 'm');
}

/* The rule of the program that allows everything, but may do something meanwhile. */
static bool asked(void *ctx, const char *utf8, size_t len) {
    (void)utf8;
    (void)len;
    tell(ctx, 'a');
    return true;
}

/* What a client of automation hears: a letter for each event. */
static char heard[4096];
static size_t heard_len;
static void on_heard(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree;
    (void)ctx;
    const char letter = ev->kind == IM_PEER_EVENT_TEXT_CHANGED ? 't' : ev->kind == IM_PEER_EVENT_TEXT_SELECTION_CHANGED ? 's' :
        ev->kind == IM_PEER_EVENT_FOCUS_CHANGED ? 'f' : ev->kind == IM_PEER_EVENT_NOTIFICATION ? 'n' :
        ev->kind != IM_PEER_EVENT_PROPERTY_CHANGED ? '?' : ev->property == IM_PEER_PROP_VALUE ? 'v' : 'p';
    if (heard_len + 1u < sizeof heard) heard[heard_len++] = letter;
}

static bool no_digit(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    for (size_t i = 0; i < len; i++) if (utf8[i] >= '0' && utf8[i] <= '9') return false;
    return true;
}

static bool all_digits(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    for (size_t i = 0; i < len; i++) if (utf8[i] < '0' || utf8[i] > '9') return false;
    return true;
}

/* What the host was told last: the kind of text and the caret, and how often. */
static int scope = IM_TEXT_SCOPE_NONE, scopes, carets;
static im_rect caret;
static im_host_result on_scope(void *ctx, im_text_scope kind) {
    (void)ctx;
    scope = kind, scopes++;
    return IM_HOST_OK;
}
static im_host_result on_caret(void *ctx, im_rect at) {
    (void)ctx;
    caret = at, carets++;
    return IM_HOST_OK;
}

int main(int argc, char **argv) {
    static char line[1 << 22], word[16], hex[1 << 22], bytes[1 << 21];
    static uint8_t file[8 << 20];
    im_text_box tb;
    im_font font;
    im_rect bounds = {40 * IM_ONE, 40 * IM_ONE, 460 * IM_ONE, 72 * IM_ONE};
    im_fixed scale = IM_ONE;
    uint32_t now = 1000;
    bool brief = false; /* the text is left out of the answers */
    const im_allocator alloc = {take, again, drop, NULL};
    const im_palette palette = {.theme = IM_LIGHT};
    im_host host;
    memset(&host, 0, sizeof host);
    host.version = IM_HOST_VERSION, host.size = sizeof host;
    host.clipboard_get_utf8 = clip_get;
    host.clipboard_set_utf8 = clip_set;
    host.text_input = on_scope;
    host.ime_set_rect = on_caret;
    FILE *in = argc > 1 ? fopen(argv[1], "rb") : NULL;
    const size_t size = in ? fread(file, 1, sizeof file, in) : 0;
    if (in) fclose(in);
    if (!size || !im_font_init(&font, file, size)) return 4;
    /* The fonts after the first two arguments are for what the first one lacks. */
    static im_font more[4];
    im_font_fallback chain;
    im_font_fallback_init(&chain, (im_allocator){take, again, drop, NULL});
    static uint8_t *others[4];
    for (int i = 3; i < argc && i < 7; i++) {
        others[i - 3] = malloc(32u << 20);
        FILE *other = fopen(argv[i], "rb");
        const size_t got = other ? fread(others[i - 3], 1, 32u << 20, other) : 0;
        if (other) fclose(other);
        if (!got || !im_font_init(&more[i - 3], others[i - 3], got) || !im_font_fallback_add(&chain, 0, "other", &more[i - 3])) return 4;
    }
    im_peer_tree tree;
    im_peer_id peer = IM_PEER_NONE;
    if (im_peer_tree_init(&tree, (im_allocator){take, again, drop, NULL}) != IM_PEER_OK) return 1;
    uint64_t listener = 0;
    if (im_peer_add_listener(&tree, on_heard, NULL, &listener) != IM_PEER_OK) return 1;
    size_t before = held;
    if (!im_text_box_init(&tb, alloc, &host, &palette)) return 1;
    while (fgets(line, sizeof line, stdin)) {
        long a = 0, b = 0, c = 0;
        size_t n = 0;
        int done = 0;
        bool paint = false;
        hex[0] = '\0';
        sscanf(line, "%15s %ld %ld %ld %4194303s", word, &a, &b, &c, hex);
        for (; hex[2 * n]; n++) {
            unsigned byte;
            sscanf(hex + 2 * n, "%2x", &byte);
            bytes[n] = (char)byte;
        }
        char *text = malloc(n ? n : 1); /* of its exact size, so that a sanitizer sees a read beyond it */
        memcpy(text, bytes, n);
        im_input_event ev = {.timestamp_ms = now, .mods = (uint32_t)c, .dev_x = (im_fixed)(((int64_t)a * IM_ONE / 64 * scale) >> 16),
                             .dev_y = (im_fixed)(((int64_t)b * IM_ONE / 64 * scale) >> 16)};
        const bool finger = word[0] == '@' || word[0] == '#', pen = word[0] == '!'; /* instead of the mouse */
        const char *what = word + (finger || pen);
        if (finger) ev.device = IM_DEVICE_TOUCH, ev.pointer_id = word[0] == '@' ? 7 : 8; /* and another finger */
        if (pen) ev.device = IM_DEVICE_PEN, ev.pointer_id = 9, ev.mods = 0, ev.pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, ev.pen_flags = (uint32_t)c;
        clock_ms = now;
        bool event = true;
        if (!strcmp(what, "move")) ev.kind = IM_INPUT_POINTER_MOVE;
        else if (!strcmp(what, "down")) ev.kind = IM_INPUT_POINTER_DOWN;
        else if (!strcmp(what, "up")) ev.kind = IM_INPUT_POINTER_UP;
        else if (!strcmp(what, "right")) ev.kind = IM_INPUT_SECONDARY_UP;
        else if (!strcmp(what, "cancel")) ev.kind = IM_INPUT_POINTER_CANCEL;
        else if (!strcmp(what, "leave")) ev.kind = IM_INPUT_POINTER_LEAVE;
        else if (!strcmp(what, "wheel")) ev.kind = IM_INPUT_POINTER_WHEEL, ev.wheel_dy = (int32_t)c, ev.mods = 0;
        else if (!strcmp(what, "far")) ev.kind = IM_INPUT_POINTER_MOVE, ev.dev_x = (int32_t)a, ev.dev_y = (int32_t)b;
        else if (!strcmp(what, "key")) ev.kind = IM_INPUT_KEY_DOWN, ev.key = (int32_t)a, ev.mods = (uint32_t)b;
        else if (!strcmp(what, "char")) ev.kind = IM_INPUT_TEXT, ev.codepoint = (uint32_t)a;
        else event = false;
        menus = 0;
        if (!brief) knows = holds(&tb);
        if (event) done = im_text_box_on_event(&tb, &ev, bounds, scale, NULL, now, &paint);
        else if (!strcmp(word, "new")) {
            im_text_box_destroy(&tb);
            if (before && held != before) return 2;
            if (!im_text_box_init(&tb, alloc, &host, &palette)) return 1;
            im_text_box_set_font(&tb, &font, 0);
            im_text_box_set_fallback(&tb, &chain);
            tb.on_text = on_text, tb.on_selection = on_selection, tb.on_menu = on_menu;
            end_it = false, answers_in = 0, told_len = 0, trouble = 0, shows_menu = false, scale = IM_ONE, clip_len = 0, texts = selections = 0;
            bounds = (im_rect){40 * IM_ONE, 40 * IM_ONE, 460 * IM_ONE, 72 * IM_ONE};
            im_text_box_layout(&tb, bounds, scale, now);
            im_text_box_set_focus(&tb, true, now);
        } else if (!strcmp(word, "place")) {
            bounds.right = bounds.left + (im_fixed)(a * IM_ONE);
            scale = (im_fixed)(c * IM_ONE / 100);
            bounds.bottom = bounds.top + (b ? (im_fixed)(b * IM_ONE) : im_text_box_height(&tb, (im_fixed)(a * IM_ONE), scale));
            im_text_box_layout(&tb, bounds, scale, now);
        } else if (!strcmp(word, "measure")) {
            done = im_text_box_height(&tb, (im_fixed)(a * IM_ONE), (im_fixed)(c * IM_ONE / 100));
        } else if (!strcmp(word, "time")) {
            /* A frame every 16 ms, as a window has them. */
            for (long i = 0; i < a; i += 16) now += 16, done = im_text_box_step(&tb, now) || done;
        } else if (!strcmp(word, "lines")) im_text_box_set_lines(&tb, a, b, now);
        else if (!strcmp(word, "labels")) {
            static char header[64], placeholder[64], description[64];
            strcpy(header, a ? "Header" : ""), strcpy(placeholder, b ? "Placeholder" : ""), strcpy(description, c ? "Description" : "");
            im_text_box_set_labels(&tb, header, placeholder, description);
        } else if (!strcmp(word, "name")) {
            im_text_box_set_labels(&tb, a ? "Name" : NULL, b ? "Type a longer name here" : NULL, c ? "What it is for" : NULL);
        } else if (!strcmp(word, "scope")) tb.scope = (im_text_scope)a;
        else if (!strcmp(word, "most")) tb.edit.max_length = (uint32_t)a;
        else if (!strcmp(word, "case")) tb.edit.casing = (im_edit_casing)a;
        else if (!strcmp(word, "read_only")) im_text_box_set_read_only(&tb, a, now);
        else if (!strcmp(word, "on")) im_text_box_set_enabled(&tb, a, now);
        else if (!strcmp(word, "rtl")) im_text_box_set_rtl(&tb, a);
        else if (!strcmp(word, "density")) done = im_text_box_set_density(&tb, (int)a);
        else if (!strcmp(word, "scale")) im_text_box_set_text_scale(&tb, (im_fixed)(a * IM_ONE / 100));
        else if (!strcmp(word, "align")) done = im_text_box_set_align(&tb, (im_text_box_align)a);
        else if (!strcmp(word, "font")) im_text_box_set_font(&tb, &font, (im_fixed)(a * IM_ONE));
        else if (!strcmp(word, "natural")) done = im_text_box_width(&tb, scale);
        else if (!strcmp(word, "replace")) done = im_text_box_put(&tb, text, n, now);
        else if (!strcmp(word, "digits")) tb.edit.allow = a ? all_digits : NULL;
        else if (!strcmp(word, "focus")) im_text_box_set_focus(&tb, a, now);
        else if (!strcmp(word, "no_digit")) tb.edit.allow = a ? no_digit : NULL;
        else if (!strcmp(word, "fail")) left = a - 1;
        else if (!strcmp(word, "end_it")) end_it = a;
        else if (!strcmp(word, "answers")) answers_in = (char)a, answers = (int)b, tb.edit.allow = asked, tb.edit.allow_ctx = &tb;
        else if (!strcmp(word, "told")) {
            told[told_len] = '\0';
            printf("[%s]\n", told);
            fflush(stdout);
            told_len = 0;
            free(text);
            continue;
        }
        else if (!strcmp(word, "huge")) {
            /* More than any text can be, by the program or by a client; nothing of it is there to be read. */
            const size_t much = SIZE_MAX > UINT32_MAX ? (size_t)((uint64_t)UINT32_MAX + 2u) : SIZE_MAX;
            done = a ? im_peer_set_value(&tree, peer, "a", much) == IM_PEER_OK : im_text_box_set_text(&tb, "a", much, now);
            done = done || im_edit_paste(&tb.edit, "a", much) != IM_EDIT_NO_MEMORY || im_edit_put(&tb.edit, "a", much) != IM_EDIT_NO_MEMORY;
        }
        else if (!strcmp(word, "help")) {
            im_peer_info info;
            memset(&info, 0, sizeof info);
            (void)im_peer_get_info(&tree, peer, &info);
            printf("[%s]\n", info.help_text ? info.help_text : "");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "above")) {
            /* What a client hears of a box whose own switch stays on: with what holds it on, off, and on again. */
            im_tree nodes;
            im_node *all, *own;
            const im_allocator plain = {take, again, drop, NULL};
            if (!im_tree_init(&nodes, plain) || !(all = im_tree_create_node(&nodes, IM_ELEM_STACK_PANEL, "all")) ||
                !(own = im_tree_create_node(&nodes, IM_ELEM_BORDER, "box")) || !im_tree_append_child(&nodes, all, own)) return 1;
            nodes.root = all;
            im_text_box_attach_node(&tb, own, &palette);
            for (int i = 0; i < 3; i++) {
                im_peer_info info;
                memset(&info, 0, sizeof info);
                im_engine_node_set_enabled(all, i != 1);
                im_text_box_layout(&tb, bounds, scale, now);
                (void)im_peer_get_info(&tree, peer, &info);
                printf("%d", (info.state_flags & IM_PEER_STATE_ENABLED) != 0u);
            }
            printf("\n");
            fflush(stdout);
            im_text_box_attach_node(&tb, NULL, &palette);
            im_tree_destroy(&nodes);
            free(text);
            continue;
        }
        else if (!strcmp(word, "brief")) brief = a;
        else if (!strcmp(word, "clip")) memcpy(clip, text, n), clip_len = n;
        else if (!strcmp(word, "trouble")) trouble = (int)a;
        else if (!strcmp(word, "shows_menu")) {
            shows_menu = a;
            im_menu_init(&menu);
            menu_options = (im_menu_options){.alloc = {take, again, drop, NULL}, .font = &font, .palette = palette, .max_width = 400 * IM_ONE,
                                             .max_height = 400 * IM_ONE, .text_scale = 100, .winui_navigation = true};
        } else if (!strcmp(word, "in_menu")) {
            /* A key to the open menu, or with none a click on its entry `b`. Then: whether it is open, and its number of entries. */
            im_input_event to = {.kind = IM_INPUT_KEY_DOWN, .key = (int32_t)a, .timestamp_ms = now};
            if (a) {
                (void)im_menu_input(&menu, &to, IM_ONE);
                to.kind = IM_INPUT_KEY_UP;
                (void)im_menu_input(&menu, &to, IM_ONE);
            } else {
                const im_rect at = menu_rows[b].bounds;
                to = (im_input_event){.kind = IM_INPUT_POINTER_MOVE, .dev_x = menu.layout.viewport.left + (at.left + at.right) / 2,
                                      .dev_y = menu.layout.viewport.top + (at.top + at.bottom) / 2, .timestamp_ms = now};
                (void)im_menu_input(&menu, &to, IM_ONE);
                to.kind = IM_INPUT_POINTER_DOWN;
                (void)im_menu_input(&menu, &to, IM_ONE);
                to.kind = IM_INPUT_POINTER_UP;
                (void)im_menu_input(&menu, &to, IM_ONE);
            }
        } else if (!strcmp(word, "shown")) {
            /* Whether the menu is open and its entries; then the visual states of the box, its button, its caret, its text and its edge. */
            printf("%d ", menu.open);
            for (size_t i = 0; menu.open && i < menu.count; i++) printf("%s%s", i ? "|" : "", menu.items[i].label);
            printf("\t%s %d %d %.2f %.2f %.2f %.2f %d\n", im_states_current((const im_state_machine *)(const void *)&tb.sm, 0), tb.clear_visible, tb.focused && tb.blink.visible,
                   tb.parts.content.left / 65536.0, tb.parts.content.right / 65536.0, tb.parts.box.top / 65536.0, tb.parts.box.bottom / 65536.0, tb.focused);
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "reach")) {
            /* From another control to the box: by Tab, Shift+Tab, or Alt with the key of its label. Whether the focus is there. */
            im_tree nodes;
            im_focus_manager focus;
            im_node *all, *button, *own;
            const im_allocator plain = {take, again, drop, NULL};
            if (!im_tree_init(&nodes, plain) || !(all = im_tree_create_node(&nodes, IM_ELEM_STACK_PANEL, "all")) ||
                !(button = im_tree_create_node(&nodes, IM_ELEM_BUTTON, "button")) || !(own = im_tree_create_node(&nodes, IM_ELEM_BORDER, "box"))) return 1;
            nodes.root = all;
            if (!im_tree_append_child(&nodes, all, button) || !im_tree_append_child(&nodes, all, own) || !im_focus_init(&focus, &nodes)) return 1;
            im_engine_node_configure_focusable(button, true, true);
            im_text_box_attach_node(&tb, own, &palette);
            im_node_set_access_key(own, "N");
            (void)im_focus_set(&focus, button, IM_FOCUS_KEYBOARD);
            const im_node *reached = a == 2 ? im_focus_activate_access_key_cp(&focus, 'n') : im_focus_move_tab(&focus, a == 0);
            printf("%d\n", reached == own && im_focus_current(&focus) == own);
            fflush(stdout);
            im_text_box_attach_node(&tb, NULL, &palette);
            im_focus_destroy(&focus);
            im_tree_destroy(&nodes);
            free(text);
            continue;
        } else if (!strcmp(word, "where")) {
            /* The left edge, the top and the height of the caret at a byte, from the start of the text, whatever is seen of it. */
            im_caret_rect at = {0};
            (void)im_caret_rect_for_pos(&tb.para, (im_caret_pos){(uint32_t)a, b ? IM_CARET_TRAILING : IM_CARET_LEADING}, IM_ONE, &at);
            printf("%.4f %.4f %.4f\n", (double)at.x / tb.para_scale, (double)at.y / tb.para_scale, (double)at.height / tb.para_scale);
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "cost")) {
            /* `a` times a character and a step of the wheel, each with the frame after it: the middle and the worst time of the processor. */
            const int width = 500, height = 300;
            uint32_t *pixels = malloc((size_t)width * height * 4u);
            im_surface surface;
            memset(&surface, 0, sizeof surface);
            surface.pixels = pixels, surface.width = width, surface.height = height, surface.stride = width, surface.scale = IM_ONE;
            im_accent_fill_palette(&surface.palette, 0xff0078d4u);
            static long took[2][512];
            const uint32_t len = tb.edit.len;
            long moved = 0;
            for (long i = 0; i < 2 * a && i < 1024; i++) {
                const im_fixed down = tb.view.scroller.axis[1].offset;
                const clock_t from = clock();
                ev.kind = i & 1 ? IM_INPUT_POINTER_WHEEL : IM_INPUT_TEXT;
                ev.codepoint = 'a' + (uint32_t)(i / 2 % 26), ev.wheel_dy = i & 2 ? 120 : -120, ev.mods = 0;
                ev.dev_x = bounds.left + 20 * IM_ONE, ev.dev_y = bounds.top + 20 * IM_ONE;
                now += 16, ev.timestamp_ms = now;
                (void)im_text_box_on_event(&tb, &ev, bounds, scale, NULL, now, &paint);
                (void)im_text_box_step(&tb, now);
                im_text_box_draw(&tb, &surface, now);
                const long us = (long)((double)(clock() - from) * 1e6 / CLOCKS_PER_SEC);
                moved += (i & 1) && tb.view.scroller.axis[1].offset != down;
                long *in = took[i & 1], at = i / 2;
                while (at && in[at - 1] > us) in[at] = in[at - 1], at--;
                in[at] = us;
            }
            free(pixels);
            printf("%ld %ld %u %ld\n", took[0][a / 2], took[1][a / 2], tb.edit.len - len, moved);
            fflush(stdout);
            free(text);
            continue;
        }
        else if (!strcmp(word, "peer")) {
            /* Everything a client asks at once: role, name, whether it is off or read-only, value and selection, and what it heard. */
            static char value[1 << 21];
            if (peer == IM_PEER_NONE || !im_peer_is_alive(&tree, peer)) {
                (void)im_text_box_create_peer(&tb, &tree, IM_PEER_NONE, &peer);
                before = 0; /* the tree keeps room for more: the end counts it */
            }
            char name[128] = "";
            size_t len = 0, name_len = 0;
            uint32_t from = 0, to = 0;
            bool fixed = false;
            im_peer_info info;
            memset(&info, 0, sizeof info);
            const int result = a == 1 ? (int)im_peer_set_value(&tree, peer, text, n) : a == 2 ? (int)im_peer_text_set_selection(&tree, peer, (uint32_t)b, (uint32_t)c) : 0;
            heard[heard_len] = '\0';
            (void)im_peer_get_info(&tree, peer, &info);
            (void)im_peer_get_value(&tree, peer, value, sizeof value, &len);
            (void)im_peer_value_is_readonly(&tree, peer, &fixed);
            (void)im_peer_text_get_selection(&tree, peer, &from, &to);
            (void)im_peer_compute_name(&tree, peer, name, sizeof name, &name_len);
            printf("%d %d %d %d %d %u %u [%s] [%s] ", result, info.role == IM_ROLE_EDIT, info.pattern_mask == (IM_PAT_VALUE | IM_PAT_TEXT),
                   (info.state_flags & IM_PEER_STATE_ENABLED) != 0, fixed, from, to, name, heard);
            for (size_t i = 0; i < len; i++) printf("%02x", (unsigned char)value[i]);
            printf("\n");
            fflush(stdout);
            heard_len = 0;
            free(text);
            continue;
        } else if (!strcmp(word, "template")) {
            /* Whether the control names a compiled template, and which of its states that template has. */
            bool there = false;
            for (int i = 0; i < IM_TEMPLATE_COUNT; i++)
                there = there || (im_templates[i].key && !strcmp(im_templates[i].key, im_template_text_box()) && !strcmp(im_templates[i].key, IM_TEXT_BOX_TEMPLATE_KEY));
            printf("%d ", there);
            im_text_box_set_enabled(&tb, false, now);
            char names[] = IM_TEXT_BOX_STATES ",PointerOverFull"; /* the last is of no template */
            for (char *name = strtok(names, ","); name; name = strtok(NULL, ","))
                if (!strcmp(name, "Disabled") || im_engine_states_go_to(&tb.sm, name, now)) printf("%s,", name);
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "activate")) {
            done = im_text_box_activate(&tb);
        } else if (!strcmp(word, "host")) {
            printf("%d %d %.2f %.2f %.2f\n", scope, carets, caret.left / 65536.0, caret.top / 65536.0, caret.bottom / 65536.0);
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "clipped")) {
            for (size_t i = 0; i < clip_len; i++) printf("%02x", (unsigned char)clip[i]);
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "set")) done = im_text_box_set_text(&tb, text, n, now);
        else if (!strcmp(word, "put")) done = im_edit_put(&tb.edit, text, n), tb.para_stale = true, im_text_box_layout(&tb, bounds, scale, now);
        else if (!strcmp(word, "forget")) im_edit_forget(&tb.edit);
        else if (!strcmp(word, "select")) im_text_box_select(&tb, (uint32_t)a, (uint32_t)b);
        else if (!strcmp(word, "compose")) done = im_text_box_compose(&tb, text, n, (uint32_t)a, (uint32_t)b, (uint32_t)c, now);
        else if (!strcmp(word, "commit")) done = im_text_box_commit(&tb, text, n, now);
        else if (!strcmp(word, "paint")) {
            /* The window of 500 x 300 DIPs with the box in it, as pixels in the second file. */
            const int width = (int)(500 * (int64_t)scale / IM_ONE), height = (int)(300 * (int64_t)scale / IM_ONE);
            uint32_t *pixels = malloc((size_t)width * (size_t)height * 4u);
            im_surface surface;
            memset(&surface, 0, sizeof surface);
            surface.pixels = pixels, surface.width = width, surface.height = height, surface.stride = width, surface.scale = scale;
            surface.palette.theme = (im_theme)a;
            if (a == IM_CONTRAST) im_palette_init_contrast(&surface.palette, IM_CONTRAST_AQUATIC, 0xff0078d4u);
            else im_accent_fill_palette(&surface.palette, 0xff0078d4u);
            (void)im_text_box_set_palette(&tb, &surface.palette, now);
            const uint32_t behind = a == IM_LIGHT ? 0xfff3f3f3u : a == IM_DARK ? 0xff202020u : 0xff000000u;
            for (int i = 0; i < width * height; i++) pixels[i] = behind;
            im_text_box_draw(&tb, &surface, now);
            FILE *out = argc > 2 ? fopen(argv[2], "wb") : NULL;
            if (out) fwrite(pixels, 4, (size_t)width * (size_t)height, out), fclose(out);
            free(pixels);
            done = width;
        } else if (!strcmp(word, "do")) done = im_text_box_do(&tb, (im_text_box_command)a, now);
        else return 3;
        free(text);
        if (!tb.alloc.free) { /* it was destroyed in its own callback */
            printf("gone %zu\n", held - before);
            fflush(stdout);
            if (!im_text_box_init(&tb, alloc, &host, &palette)) return 1;
            continue;
        }
        const im_rect at = im_text_box_caret(&tb);
        const im_rect seen = im_scroll_view_viewport(&tb.view);
        printf("%d %d %u %u %d %d %u %u %u %.2f %.2f %.2f %.2f %.2f %.2f %d ", done, paint, tb.edit.anchor, tb.edit.active, im_edit_can_undo(&tb.edit),
               im_edit_can_redo(&tb.edit), texts, selections, menus, at.left / 65536.0, at.top / 65536.0, at.bottom / 65536.0,
               (double)(tb.base[0] + tb.view.scroller.axis[0].offset) / 65536.0, (double)(tb.base[1] + tb.view.scroller.axis[1].offset) / 65536.0,
               (seen.bottom - seen.top) / 65536.0, tb.clear_visible);
        for (unsigned i = 0; i < tb.edit.len && !brief; i++) printf("%02x", (unsigned char)tb.edit.text[i]);
        printf("\n");
        fflush(stdout);
    }
    im_text_box_destroy(&tb);
    im_font_fallback_destroy(&chain);
    im_peer_tree_destroy(&tree);
    for (int i = 0; i < 4; i++) free(others[i]);
    return held ? 2 : 0;
}
