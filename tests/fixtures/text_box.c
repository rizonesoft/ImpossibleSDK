/* Drives ui/controls/text_box.c for tests/test_control_text_box.py: one command a line, texts as hex, one answer a line.
   Points are in 1/64 DIP of the window, in which the box stands at (40, 40). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "accent.h"
#include "controls/text_box.h"
#include "focus.h"
#include "glyphs.h"
#include "host.h"
#include "resources.h"
#include "states.h"
#include "tree.h"
#include "../../parts/words/words.h"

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

static char clip[1 << 21];
static size_t clip_len;

/* What goes wrong with the clipboard: 1 it cannot be read, 2 it cannot be written, 3 it is taken away between its length and its text,
   4 a longer text comes there in between each time, 5 it is not there at all, 6 it has 17 MiB, 7 a longer text comes twice,
   8 it is emptied between its length and its text. */
static int trouble;

/* All that the program and its clipboard are told and asked while `noting`, in one order: `s` with the place and the length of a choice, `t`
   for the text, the new text of each edit in hexadecimal before it is there, `paste` where the clipboard is read, `copy` where it is written,
   `menu` where one is wanted. */
static bool noting;
static char notes[1 << 20];
static size_t notes_len;
static void note(const char *what, const char *utf8, size_t len) {
    if (!noting || notes_len + 2u * len + 40u > sizeof notes) return;
    notes_len += (size_t)snprintf(notes + notes_len, 32, "%s", what);
    for (size_t i = 0; i < len; i++) notes_len += (size_t)snprintf(notes + notes_len, 3, "%02x", (unsigned char)utf8[i]);
    notes[notes_len++] = ' ';
}

static im_host_result clip_get(void *ctx, char *buf, size_t cap, size_t *out_len) {
    (void)ctx;
    if (buf) note("paste", NULL, 0);
    if (trouble == 5) return IM_HOST_UNSUPPORTED;
    if (trouble == 7 && buf) { /* a longer text comes there twice, and the third time it is the one that was asked for */
        static int turn;
        turn = (turn + 1) % 3;
        if (turn) clip[clip_len++] = '+';
    }
    if (trouble == 1 || (trouble == 3 && buf)) return IM_HOST_FAILED;
    if (trouble == 4 && buf) {
        *out_len = cap + 7u;
        for (size_t i = 0; i + 1u < cap; i++) buf[i] = 'z';
        if (cap) buf[cap - 1u] = 0;
        return IM_HOST_OK;
    }
    if (trouble == 8 && buf) {
        *out_len = 0;
        if (cap) buf[0] = 0;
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
    note("copy", NULL, 0);
    if (trouble == 5) return IM_HOST_UNSUPPORTED;
    if (trouble == 2 || len > sizeof clip) return IM_HOST_FAILED;
    memcpy(clip, utf8, len);
    clip_len = len;
    return IM_HOST_OK;
}

static unsigned texts, selections, menus;
static bool end_it;
static uint32_t clock_ms;

static bool brief; /* the text is left out of the answers */

/* What the box held when the program was told of it last. */
typedef struct known { uint64_t text; uint32_t anchor, active; } known;
static known knows;
static known holds(const im_text_box *tb) {
    known k = {.text = 14695981039346656037u, .anchor = tb->edit.anchor, .active = tb->edit.active};
    for (uint32_t i = 0; i < tb->edit.len; i++) k.text = (k.text ^ (uint8_t)tb->edit.text[i]) * 1099511628211u;
    return k;
}

/* Microseconds: of the processor, but on Windows, whose clock() counts whole milliseconds as they pass, those that passed. */
static double spent(void) {
#ifdef _WIN32
    struct timespec now;
    (void)timespec_get(&now, TIME_UTC);
    return (double)now.tv_sec * 1e6 + (double)now.tv_nsec / 1e3;
#else
    return (double)clock() * 1e6 / CLOCKS_PER_SEC;
#endif
}

/* What the program is told and asked, in its order: a letter for each, and a large one where nothing had changed. */
static char told[4096];
static size_t told_len;

/* Where the choice began and how long it was at each `s`, in UTF-16 units. */
static uint32_t units(const char *utf8, uint32_t len) {
    uint32_t count = 0;
    for (uint32_t i = 0; i < len; i++) count += ((unsigned char)utf8[i] & 0xC0) != 0x80 ? 1u + ((unsigned char)utf8[i] >= 0xF0) : 0u;
    return count;
}

/* What the program does once, inside of one of its own answers, and in which one: the letter that `told` has for it. */
static char answers_in;
static int answers;
static void tell(im_text_box *tb, char what) {
    if (brief) return; /* a long text is not read again for each thing that is told */
    const known now = holds(tb);
    const bool text = now.text != knows.text, moved = text || now.anchor != knows.anchor || now.active != knows.active;
    if (told_len + 1u < sizeof told) told[told_len++] = (what == 't' && !text) || (what == 's' && !moved) ? (char)(what - 32) : what;
    if (what == 't') knows.text = now.text;
    if (noting && (what == 's' || what == 't')) {
        char one[32] = "t";
        const uint32_t from = im_edit_start(&tb->edit);
        if (what == 's') snprintf(one, sizeof one, "s%u:%u", units(tb->edit.text, from), units(tb->edit.text + from, im_edit_end(&tb->edit) - from));
        note(one, NULL, 0);
    }
    if (what == 's') knows.anchor = now.anchor, knows.active = now.active;
    if (what != answers_in) return;
    answers_in = 0;
    switch (answers) {
    case 0: im_text_box_destroy(tb); break;
    case 1: (void)im_text_box_set_text(tb, "nested", 6u, clock_ms); break;
    case 2: (void)im_text_box_do(tb, IM_TEXT_BOX_UNDO, clock_ms); break;
    case 3: (void)im_text_box_compose(tb, &(im_composition){.phase = IM_COMPOSITION_COMMITTED, .utf8 = "zz", .len = 2u}, clock_ms); break;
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
static im_command *const *menu_commands;
static bool shows_menu;

/* What the last menu offered. */
typedef struct entry { const char *label, *hint; const im_command *command; } entry;
static entry entries[IM_TEXT_BOX_COMMANDS];
static size_t entry_count;

/* A tool bar with the same commands: how often each said that it can be done now, or no longer. */
static unsigned turned[IM_TEXT_BOX_COMMANDS];
static void on_turn(im_command *command, uint32_t what, void *ctx) {
    (void)command;
    if (what & IM_CMD_CHANGED_CAN_EXECUTE) ++*(unsigned *)ctx;
}
static bool on_choice(im_menu *m, im_menu_action action, size_t index, void *ctx) {
    if (action == IM_MENU_EXECUTE) {
        im_command *chosen = menu_commands[index];
        im_menu_close(m);
        (void)ctx;
        return im_command_execute(chosen, NULL);
    }
    if (action == IM_MENU_DISMISS) im_menu_close(m);
    return true;
}

static void on_menu(im_text_box *tb, im_fixed x, im_fixed y, const im_menu_item *items, im_command *const *commands, size_t count, void *ctx) {
    (void)x;
    (void)y;
    (void)ctx;
    menus = 0;
    note("menu", NULL, 0);
    menu_commands = commands;
    if (shows_menu && !im_menu_show(&menu, &menu_options, items, count, menu_rows, on_choice, tb)) exit(5);
    entry_count = 0;
    for (size_t i = 0; i < count; i++) entries[entry_count++] = (entry){items[i].label, items[i].hint, commands[i]};
    for (size_t i = 0; i < count; i++) menus |= items[i].label ? 1u << (commands[i] - tb->commands) : 0u;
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
static char composed_told[64]; /* what an input method makes, as the client was given it last */

/* What the client does once at the next event with this letter: 0 it ends the box, 1 it takes the peer away. `ctx` is the box. */
static char hears;
static int hears_and;
static void on_heard(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    const char letter = ev->kind == IM_PEER_EVENT_TEXT_CHANGED ? "t?cd?"[ev->text_edit_kind] : ev->kind == IM_PEER_EVENT_TEXT_SELECTION_CHANGED ? 's' :
        ev->kind == IM_PEER_EVENT_FOCUS_CHANGED ? 'f' : ev->kind == IM_PEER_EVENT_NOTIFICATION ? 'n' :
        ev->kind != IM_PEER_EVENT_PROPERTY_CHANGED ? '?' : ev->property == IM_PEER_PROP_VALUE ? 'v' : 'p';
    if (heard_len + 1u < sizeof heard) heard[heard_len++] = letter;
    if (letter == 'c' || letter == 'd') snprintf(composed_told, sizeof composed_told, "%.*s", (int)ev->new_text_len, ev->new_text);
    if (letter != hears) return;
    hears = 0;
    if (hears_and) (void)im_peer_remove(tree, ev->peer);
    else im_text_box_destroy(ctx);
}

static bool no_digit(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    for (size_t i = 0; i < len; i++) if (utf8[i] >= '0' && utf8[i] <= '9') return false;
    return true;
}

static bool noted(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    note(":", utf8, len);
    return true;
}
static bool all_digits(void *ctx, const char *utf8, size_t len) {
    note(":", utf8, len);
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
    const im_allocator alloc = {take, again, drop, NULL};
    im_breaks_use_words(&im_words_thai);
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
    if (im_peer_add_listener(&tree, on_heard, &tb, &listener) != IM_PEER_OK) return 1;
    size_t before = held;
    if (im_text_box_init(&tb, (im_allocator){take, NULL, drop, NULL}, &host, &palette)) return 1; /* it needs all three */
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
            end_it = false, answers_in = 0, told_len = 0, notes_len = 0, noting = false, trouble = 0, shows_menu = false, scale = IM_ONE, clip_len = 0, entry_count = 0, memset(turned, 0, sizeof turned), texts = selections = 0;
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
        else if (!strcmp(word, "hears")) hears = (char)a, hears_and = (int)b;
        else if (!strcmp(word, "notes")) {
            printf("%.*s\n", (int)notes_len, notes);
            fflush(stdout);
            notes_len = 0;
            noting = true;
            if (!tb.edit.allow) tb.edit.allow = noted;
            free(text);
            continue;
        } else if (!strcmp(word, "told")) {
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
        } else if (!strcmp(word, "cells")) {
            /* The cell of each letter: its first byte, its left and right edge and the top of its line. */
            for (uint32_t i = 0; i < tb.para.line_count; i++) {
                const im_para_line *l = &tb.para.lines[i];
                for (uint32_t k = l->glyph_start; k < l->glyph_start + l->glyph_count; k++) {
                    const im_para_glyph *g = &tb.para.glyphs[k];
                    printf("%u %.4f %.4f %.4f ", g->byte_offset, (double)g->x / tb.para_scale, (double)(g->x + g->advance) / tb.para_scale, (double)l->y / tb.para_scale);
                }
            }
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "cost")) {
            /* `a` times a character, a step of the wheel and a page, each with the frame after it: the middle and the worst time of the processor. */
            const int width = 500, height = 300;
            uint32_t *pixels = malloc((size_t)width * height * 4u);
            im_surface surface;
            memset(&surface, 0, sizeof surface);
            surface.pixels = pixels, surface.width = width, surface.height = height, surface.stride = width, surface.scale = IM_ONE;
            im_accent_fill_palette(&surface.palette, 0xff0078d4u);
            static im_glyph_cache letters; /* a window keeps the letters that it has drawn, as docs/guide/drawing.md says */
            if (!im_glyph_cache_init(&letters, alloc, (size_t)4 << 20)) return 1;
            surface.glyphs = &letters;
            static long took[3][512];
            const uint32_t len = tb.edit.len;
            long moved = 0, paged = 0;
            for (long i = 0; i < 3 * a && i < 1536; i++) {
                const im_fixed down = tb.view.scroller.axis[1].offset;
                const uint32_t stood = tb.edit.active;
                const double from = spent();
                ev.kind = i % 3 == 1 ? IM_INPUT_POINTER_WHEEL : i % 3 ? IM_INPUT_KEY_DOWN : IM_INPUT_TEXT;
                ev.codepoint = 'a' + (uint32_t)(i / 3 % 26), ev.wheel_dy = i & 1 ? 120 : -120, ev.mods = 0, ev.key = i % 6 == 2 ? IM_VK_NEXT : IM_VK_PRIOR;
                ev.dev_x = bounds.left + 20 * IM_ONE, ev.dev_y = bounds.top + 20 * IM_ONE;
                now += 16, ev.timestamp_ms = now;
                (void)im_text_box_on_event(&tb, &ev, bounds, scale, NULL, now, &paint);
                now += 16; /* the frame after it, where a scroll has begun to move */
                (void)im_text_box_step(&tb, now);
                im_text_box_draw(&tb, &surface, now);
                const long us = (long)(spent() - from);
                moved += i % 3 == 1 && tb.view.scroller.axis[1].offset != down;
                paged += i % 3 == 2 && tb.edit.active != stood;
                long *in = took[i % 3], at = i / 3;
                while (at && in[at - 1] > us) in[at] = in[at - 1], at--;
                in[at] = us;
            }
            free(pixels);
            im_glyph_cache_destroy(&letters);
            printf("%ld %ld %ld %ld %ld %ld %u %ld %ld\n", took[0][a / 2], took[1][a / 2], took[2][a / 2], took[0][a * 99 / 100 - 1], took[1][a * 99 / 100 - 1], took[2][a * 99 / 100 - 1], tb.edit.len - len, moved, paged);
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
        } else if (!strcmp(word, "entries")) {
            for (size_t i = 0; i < entry_count; i++) {
                const im_key_chord key = entries[i].command->keys[0];
                printf("%s%s|%s%c|%s", i ? "\t" : "", entries[i].label, key.modifiers == IM_INPUT_MOD_CTRL ? "Control-" : "?", (char)key.key, entries[i].hint);
            }
            printf("\n");
            fflush(stdout);
            entry_count = 0;
            free(text);
            continue;
        } else if (!strcmp(word, "parts")) {
            const im_rect all[] = {tb.parts.header, tb.parts.box, tb.parts.content, tb.parts.description, tb.parts.clear, im_scroll_view_bar_rect(&tb.view, 0), im_scroll_view_bar_rect(&tb.view, 1)};
            for (size_t i = 0; i < sizeof all / sizeof *all; i++)
                printf("%.2f %.2f %.2f %.2f ", (all[i].left - bounds.left) / 65536.0, (all[i].top - bounds.top) / 65536.0, (all[i].right - all[i].left) / 65536.0,
                       (all[i].bottom - all[i].top) / 65536.0);
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "tool_bar")) {
            /* With 1 it begins to look at the commands. Then: which can be done, and how often each has turned since. */
            for (int i = 0; a && i < IM_TEXT_BOX_COMMANDS; i++) (void)im_command_add_observer(&tb.commands[i], on_turn, &turned[i]);
            for (int i = 0; i < IM_TEXT_BOX_COMMANDS; i++) printf("%d%u ", im_command_can_execute(&tb.commands[i], NULL), turned[i]), turned[i] = 0;
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "thumb")) {
            /* The thumb of a bar, from the box's corner, and whether the bars are shown to a mouse, to a finger or not at all. */
            im_rect at = {0};
            if (tb.has_bars) (void)im_scroll_bar_part_rect(&tb.bars[a], IM_SCROLL_BAR_THUMB, &at);
            printf("%.2f %.2f %.2f %.2f %d\n", (at.left - bounds.left) / 65536.0, (at.top - bounds.top) / 65536.0, (at.right - at.left) / 65536.0, (at.bottom - at.top) / 65536.0,
                   (int)im_scroll_view_indicator(&tb.view, now));
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "ways")) {
            /* The number of the text, and its runs with the way that each is read. */
            uint64_t version = 0;
            uint32_t runs = 0;
            im_peer_text_run some[16] = {{0}};
            const im_peer_result counted = im_peer_text_get_version(&tree, peer, &version), told = im_peer_text_get_runs(&tree, peer, some, 16, &runs);
            printf("%d %d %llu", counted, told, (unsigned long long)version);
            for (uint32_t i = 0; !told && i < runs; i++) printf(" %u-%u:%d", some[i].start, some[i].end, some[i].right_to_left);
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "places")) {
            /* How each question about places ends: a line, its rectangles, a point, what is seen, and showing a part. */
            uint32_t start = 0, end = 0, count = 0;
            im_rect rects[8] = {{0}};
            const im_peer_result results[] = {im_peer_text_get_line_range(&tree, peer, 0, &start, &end), im_peer_text_get_bounding_rects(&tree, peer, 0, 1, rects, 8, &count),
                im_peer_text_offset_from_point(&tree, peer, bounds.left + 20 * IM_ONE, bounds.top + 12 * IM_ONE, &start), im_peer_text_get_visible_range(&tree, peer, &start, &end),
                im_peer_text_scroll_into_view(&tree, peer, 0, 1, true)};
            for (size_t i = 0; i < sizeof results / sizeof *results; i++) printf("%d ", results[i]);
            printf("\n");
            fflush(stdout);
            free(text);
            continue;
        } else if (!strcmp(word, "reads")) {
            /* What a client asks of the text pattern at a byte: its line, its place, what stands at that place, and what is seen. */
            uint32_t start = 0, end = 0, seen_start = 0, seen_end = 0, from = 0, count = 0, at = 0, runs = 0;
            bool active = false;
            im_rect rects[8] = {{0}};
            im_peer_text_run some[4] = {{0}}, run;
            const im_peer_result line_is = im_peer_text_get_line_range(&tree, peer, (uint32_t)a, &start, &end);
            const im_peer_result rects_are = im_peer_text_get_bounding_rects(&tree, peer, (uint32_t)a, (uint32_t)b, rects, 8, &count);
            (void)im_peer_text_offset_from_point(&tree, peer, rects[0].left, (rects[0].top + rects[0].bottom) / 2, &from);
            (void)im_peer_text_get_visible_range(&tree, peer, &seen_start, &seen_end);
            (void)im_peer_text_get_caret(&tree, peer, &at, &active);
            (void)im_peer_text_get_runs(&tree, peer, some, 4, &runs);
            run = some[0];
            printf("%d %d %u %u %u %.2f %.2f %.2f %u %u %u %u %d %u %u %.2f %d %d\n", line_is, rects_are, start, end, count, (rects[0].left - bounds.left) / 65536.0,
                   (rects[0].top - bounds.top) / 65536.0, (rects[0].right - rects[0].left) / 65536.0, from, seen_start, seen_end, at, active, runs, run.end, run.font_size / 65536.0, (int)run.alignment, run.right_to_left);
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
        else if (!strcmp(word, "drop")) done = im_text_box_drop(&tb, (im_fixed)(a * IM_ONE / 64), (im_fixed)(b * IM_ONE / 64), text, n, now);
        else if (!strcmp(word, "bars")) im_text_box_set_bars(&tb, (im_scroll_bar_visibility)a, (im_scroll_bar_visibility)b, now);
        else if (!strcmp(word, "look")) {
            im_appearance look;
            im_appearance_defaults(&look);
            look.palette = palette, look.text_scale_percent = (uint32_t)a, look.reduced_animation = b, look.always_show_scroll_bars = c;
            im_text_box_set_appearance(&tb, &look, now);
        } else if (!strcmp(word, "clip_changed")) {
            const im_input_event of = {.kind = IM_INPUT_CLIPBOARD_CHANGED, .timestamp_ms = now};
            done = im_text_box_on_event(&tb, &of, bounds, scale, NULL, now, &paint);
        } else if (!strcmp(word, "long_paste")) { /* lines of 63 letters */
            clip_len = (size_t)a;
            for (size_t i = 0; i < clip_len; i++) clip[i] = i % 64 == 63 ? '\n' : 'a';
            done = im_text_box_do(&tb, IM_TEXT_BOX_PASTE, now);
        } else if (!strcmp(word, "command")) done = im_command_execute(&tb.commands[a], NULL);
        else if (!strcmp(word, "composed_told")) {
            printf("[%s]\n", composed_told);
            fflush(stdout);
            continue;
        } else if (!strcmp(word, "show")) done = im_peer_text_scroll_into_view(&tree, peer, (uint32_t)a, (uint32_t)b, c) == IM_PEER_OK;
        else if (!strcmp(word, "kept")) done = (int)(tb.edit.kept_cap + tb.edit.step_cap * sizeof *tb.edit.steps + tb.edit.change_cap * sizeof *tb.edit.changes);
        else if (!strcmp(word, "forget")) im_edit_forget(&tb.edit);
        else if (!strcmp(word, "select")) im_text_box_select(&tb, (uint32_t)a, (uint32_t)b);
        else if (!strcmp(word, "compose")) {
            /* The part from b to c is the one that is being converted. */
            const im_composition_clause clauses[3] = {{0, (uint32_t)b, false}, {(uint32_t)b, (uint32_t)c, true}, {(uint32_t)c, (uint32_t)n, false}};
            done = im_text_box_compose(&tb, &(im_composition){.utf8 = text, .len = n, .caret = (uint32_t)a, .clauses = clauses, .clause_count = 3}, now);
        }
        else if (!strcmp(word, "commit")) {
            const im_composition composed = {.phase = a ? IM_COMPOSITION_CANCELLED : IM_COMPOSITION_COMMITTED, .utf8 = text, .len = n};
            const im_input_event of = {.kind = IM_INPUT_COMPOSITION, .timestamp_ms = now, .composition = &composed};
            done = im_text_box_on_event(&tb, &of, bounds, scale, NULL, now, &paint);
        }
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
