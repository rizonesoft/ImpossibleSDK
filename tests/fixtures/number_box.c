/* Drives ui/controls/number_box.c for tests/test_control_number_box.py: one command a line, texts as hex, numbers as <digits>e<power> or
   none. Points are in 1/64 DIP of the window, in which the box stands at (40, 40). Each answer is one line of JSON. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "accent.h"
#include "controls/number_box.h"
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

static im_number_format format;
static im_host_result on_format(void *ctx, im_number_format *out) {
    (void)ctx;
    *out = format;
    return IM_HOST_OK;
}

static char clip[256];
static size_t clip_len;
static im_host_result clip_get(void *ctx, char *buf, size_t cap, size_t *out_len) {
    (void)ctx;
    *out_len = clip_len;
    if (buf && cap > clip_len) memcpy(buf, clip, clip_len + 1u);
    return IM_HOST_OK;
}
static im_host_result clip_set(void *ctx, const char *utf8, size_t len) {
    (void)ctx;
    if (len >= sizeof clip) return IM_HOST_FAILED;
    memcpy(clip, utf8, len);
    clip[clip_len = len] = 0;
    return IM_HOST_OK;
}

static uint32_t now = 1000;
static char events[1 << 16];
static size_t events_len;
static int end_at; /* the call of on_value that destroys the box, or whose number it sets again */
static bool sets_again;

static void say_number(char *to, size_t cap, im_number v) {
    if (v.none) snprintf(to, cap, "null");
    else snprintf(to, cap, "\"%llde%d\"", (long long)v.digits, v.power);
}

static void on_value(im_number_box *nb, im_number from, void *ctx) {
    (void)ctx;
    char a[64], b[64];
    say_number(a, sizeof a, from), say_number(b, sizeof b, nb->value);
    events_len += (size_t)snprintf(events + events_len, sizeof events - events_len, "%s[%s, %s, %u]", events_len ? ", " : "", a, b, now);
    if (end_at && !--end_at) {
        if (sets_again) (void)im_number_box_set_value(nb, im_number_make(3, 0), now);
        else im_number_box_destroy(nb);
    }
}

/* What a client of automation hears of the box's own peer. */
static char heard[1 << 14];
static size_t heard_len;
static im_peer_id peer = IM_PEER_NONE;
static void on_heard(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree;
    (void)ctx;
    char a[64], b[64];
    if (ev->kind != IM_PEER_EVENT_PROPERTY_CHANGED || ev->property != IM_PEER_PROP_RANGE_VALUE || ev->peer != peer) return;
    say_number(a, sizeof a, ev->old_number), say_number(b, sizeof b, ev->new_number);
    heard_len += (size_t)snprintf(heard + heard_len, sizeof heard - heard_len, "%s[%s, %s]", heard_len ? ", " : "", a, b);
}

static im_number number(const char *s) {
    long long d = 0;
    int p = 0;
    return s && sscanf(s, "%llde%d", &d, &p) == 2 ? im_number_make(d, p) : im_number_none();
}

static char *unhex(const char *s) {
    static char rooms[4][4096];
    static int at;
    char *to = rooms[at = (at + 1) % 4];
    size_t n = 0;
    for (; s && s[0] && s[1] && s[0] != '-' && n + 1u < sizeof rooms[0]; s += 2) {
        const char pair[3] = {s[0], s[1], 0};
        to[n++] = (char)strtoul(pair, NULL, 16);
    }
    to[n] = 0;
    return to;
}

static void say_text(const char *name, const char *s, size_t len) {
    printf("\"%s\": \"", name);
    for (size_t i = 0; i < len; i++) printf("%02x", (unsigned char)s[i]);
    printf("\", ");
}

static void say_rect(const char *name, im_rect r) {
    printf("\"%s\": [%.3f, %.3f, %.3f, %.3f], ", name, r.left / 65536.0, r.top / 65536.0, r.right / 65536.0, r.bottom / 65536.0);
}

static const char *state(const im_engine_state *sm, int group) {
    const char *name = im_states_current((const im_state_machine *)(const void *)sm, (uint32_t)group);
    return name ? name : "";
}

int main(int argc, char **argv) {
    static char line[1 << 16];
    static uint8_t file[8 << 20];
    static im_number_box nb;
    static char header[256], placeholder[256], description[256], name[256];
    im_font font;
    im_rect bounds = {0};
    im_fixed scale = IM_ONE;
    const im_allocator alloc = {take, again, drop, NULL};
    im_palette palette = {.theme = IM_LIGHT};
    im_accent_fill_palette(&palette, 0xff0078d4u);
    im_host host;
    memset(&host, 0, sizeof host);
    host.version = IM_HOST_VERSION, host.size = sizeof host, host.number_format = on_format, host.clipboard_get_utf8 = clip_get, host.clipboard_set_utf8 = clip_set;
    im_number_format_default(&format);
    FILE *in = argc > 1 ? fopen(argv[1], "rb") : NULL;
    const size_t size = in ? fread(file, 1, sizeof file, in) : 0;
    if (in) fclose(in);
    if (!size || !im_font_init(&font, file, size)) return 4;
    im_peer_tree tree;
    uint64_t listener = 0;
    if (im_peer_tree_init(&tree, alloc) != IM_PEER_OK || im_peer_add_listener(&tree, on_heard, NULL, &listener) != IM_PEER_OK) return 1;
    size_t before = held;
    while (fgets(line, sizeof line, stdin)) {
        char *w[8] = {NULL};
        int n = 0;
        for (char *t = strtok(line, " \n"); t && n < 8; t = strtok(NULL, " \n")) w[n++] = t;
        if (!n) return 3;
        const char *word = w[0];
#define NUM(i) (w[i] ? strtol(w[i], NULL, 10) : 0)
        bool used = false, paint = false, event = true;
        int done = 0;
        im_input_event ev = {.timestamp_ms = now};
        const bool finger = word[0] == '@', pen = word[0] == '^';
        const char *what = word + (finger || pen);
        if (finger) ev.device = IM_DEVICE_TOUCH, ev.pointer_id = 7;
        if (pen) ev.device = IM_DEVICE_PEN, ev.pointer_id = 8, ev.pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, ev.pen_flags = (uint32_t)NUM(3);
        if (!strcmp(what, "move")) ev.kind = IM_INPUT_POINTER_MOVE;
        else if (!strcmp(what, "down")) ev.kind = IM_INPUT_POINTER_DOWN;
        else if (!strcmp(what, "up")) ev.kind = IM_INPUT_POINTER_UP;
        else if (!strcmp(what, "right")) ev.kind = IM_INPUT_SECONDARY_UP;
        else if (!strcmp(what, "cancel")) ev.kind = IM_INPUT_POINTER_CANCEL;
        else if (!strcmp(what, "leave")) ev.kind = IM_INPUT_POINTER_LEAVE;
        else if (!strcmp(what, "wheel")) ev.kind = IM_INPUT_POINTER_WHEEL, ev.wheel_dy = (int32_t)NUM(3);
        else if (!strcmp(what, "lost")) ev.kind = IM_INPUT_FOCUS_LOST;
        else if (!strcmp(what, "appearance")) ev.kind = IM_INPUT_APPEARANCE_CHANGED;
        else if (!strcmp(what, "format")) ev.kind = IM_INPUT_NUMBER_FORMAT_CHANGED;
        else if (!strcmp(what, "key")) ev.kind = IM_INPUT_KEY_DOWN, ev.key = (int32_t)NUM(1), ev.mods = (uint32_t)NUM(2);
        else if (!strcmp(what, "keyup")) ev.kind = IM_INPUT_KEY_UP, ev.key = (int32_t)NUM(1), ev.mods = (uint32_t)NUM(2);
        else if (!strcmp(what, "char")) ev.kind = IM_INPUT_TEXT, ev.codepoint = (uint32_t)NUM(1);
        else event = false;
        if (event && strncmp(what, "key", 3) && strcmp(what, "char")) {
            ev.dev_x = (im_fixed)((int64_t)NUM(1) * (IM_ONE / 64) * scale >> 16), ev.dev_y = (im_fixed)((int64_t)NUM(2) * (IM_ONE / 64) * scale >> 16);
        }
        events[0] = 0, events_len = 0;
        if (event) used = im_number_box_on_event(&nb, &ev, bounds, scale, NULL, now, &paint);
        else if (!strcmp(word, "new")) {
            if (nb.text.alloc.free) im_number_box_destroy(&nb);
            if (before && held != before) return 2;
            if (!im_number_box_init(&nb, alloc, &host, &palette)) return left ? 1 : 5;
            im_text_box_set_font(&nb.text, &font, 0);
            nb.on_value = on_value;
            scale = IM_ONE, end_at = 0, sets_again = false;
            im_number_format_default(&format);
            bounds = (im_rect){40 * IM_ONE, 40 * IM_ONE, 260 * IM_ONE, 72 * IM_ONE};
            im_number_box_layout(&nb, bounds, scale, now);
        } else if (!strcmp(word, "place")) {
            scale = (im_fixed)(NUM(3) * IM_ONE / 100);
            bounds.right = bounds.left + (im_fixed)(NUM(1) * IM_ONE);
            bounds.bottom = bounds.top + (NUM(2) ? (im_fixed)(NUM(2) * IM_ONE) : im_number_box_height(&nb, (im_fixed)(NUM(1) * IM_ONE), scale));
            im_number_box_layout(&nb, bounds, scale, now);
        } else if (!strcmp(word, "room")) nb.room = (im_rect){(im_fixed)(NUM(1) * IM_ONE), (im_fixed)(NUM(2) * IM_ONE), (im_fixed)(NUM(3) * IM_ONE), (im_fixed)(NUM(4) * IM_ONE)}, im_number_box_layout(&nb, bounds, scale, now);
        else if (!strcmp(word, "time")) {
            /* A frame when the box asks for one, and at the least with every tick of Windows' clock, 64 in a second. A timer ends with a
               tick too, which is how the 33 ms of a held button came to be the 47 and 48 of the recording. */
            for (const uint32_t end = now + (uint32_t)NUM(1); now < end && nb.text.alloc.free;) {
                uint32_t ms = 16;
                const bool asks = im_number_box_next_delay_ms(&nb, now, &ms);
                const uint32_t least = now + (asks && ms && ms <= 16u ? ms : 1u), tick = (uint32_t)((((uint64_t)least * 8u + 124u) / 125u * 125u + 7u) / 8u);
                now = tick < end ? tick : end;
                if (tick > end) break; /* no frame and no timer between two ticks */
                paint = im_number_box_step(&nb, now) || paint;
            }
        } else if (!strcmp(word, "form")) {
            snprintf(format.decimal_sep, sizeof format.decimal_sep, "%s", unhex(w[1]));
            snprintf(format.grouping_sep, sizeof format.grouping_sep, "%s", unhex(w[2]));
            snprintf(format.negative_sign, sizeof format.negative_sign, "%s", unhex(w[3]));
            int i = 0;
            char *all = unhex(w[4]);
            for (char *t = strtok(all, ","); t && i < 10; t = strtok(NULL, ",")) snprintf(format.digits[i++], sizeof format.digits[0], "%s", t);
            format.digit_sub = strcmp(format.digits[0], "0") ? IM_DIGIT_SUB_NATIONAL : IM_DIGIT_SUB_NONE;
            format.primary_group = (uint8_t)NUM(5), format.secondary_group = (uint8_t)NUM(6);
        } else if (!strcmp(word, "look")) {
            const im_number_look look = {(uint8_t)NUM(1), (uint8_t)NUM(2), NUM(3) != 0, number(w[4])};
            im_number_box_set_look(&nb, &look, now);
        } else if (!strcmp(word, "value")) done = im_number_box_set_value(&nb, number(w[1]), now);
        else if (!strcmp(word, "clear")) im_number_box_clear(&nb, now);
        else if (!strcmp(word, "limits")) im_number_box_set_limits(&nb, number(w[1]), number(w[2]), now);
        else if (!strcmp(word, "steps")) im_number_box_set_steps(&nb, number(w[1]), number(w[2]));
        else if (!strcmp(word, "step_by")) im_number_box_step_by(&nb, number(w[1]), now);
        else if (!strcmp(word, "rules")) im_number_box_set_rules(&nb, NUM(1), NUM(2), NUM(3), now);
        else if (!strcmp(word, "buttons")) im_number_box_set_buttons(&nb, (im_number_buttons)NUM(1), now);
        else if (!strcmp(word, "on")) im_number_box_set_enabled(&nb, NUM(1), now);
        else if (!strcmp(word, "density")) done = im_number_box_set_density(&nb, (int)NUM(1));
        else if (!strcmp(word, "still")) im_number_box_set_reduced_motion(&nb, NUM(1), now);
        else if (!strcmp(word, "rtl")) im_number_box_set_rtl(&nb, NUM(1));
        else if (!strcmp(word, "focus")) im_number_box_set_focus(&nb, NUM(1), now);
        else if (!strcmp(word, "activate")) done = im_number_box_activate(&nb);
        else if (!strcmp(word, "validate")) im_number_box_validate(&nb, now);
        else if (!strcmp(word, "typed")) im_text_box_set_text(&nb.text, unhex(w[1]), strlen(unhex(w[1])), now);
        else if (!strcmp(word, "compose")) {
            const char *s = unhex(w[1]);
            done = im_text_box_compose(&nb.text, &(im_composition){.utf8 = s, .len = strlen(s), .caret = (uint32_t)strlen(s)}, now);
        } else if (!strcmp(word, "commit")) {
            const char *s = unhex(w[1]);
            done = im_text_box_compose(&nb.text, &(im_composition){.phase = IM_COMPOSITION_COMMITTED, .utf8 = s, .len = strlen(s)}, now);
        }
        else if (!strcmp(word, "clip")) clip_len = (size_t)snprintf(clip, sizeof clip, "%s", unhex(w[1]));
        else if (!strcmp(word, "reach")) {
            /* From another control to the box: by Tab, Shift+Tab, or Alt with the key of its label. Whether the focus is there, and once. */
            im_tree nodes;
            im_focus_manager focus;
            im_node *all, *button, *own;
            const im_allocator plain = {take, again, drop, NULL};
            if (!im_tree_init(&nodes, plain) || !(all = im_tree_create_node(&nodes, IM_ELEM_STACK_PANEL, "all")) ||
                !(button = im_tree_create_node(&nodes, IM_ELEM_BUTTON, "button")) || !(own = im_tree_create_node(&nodes, IM_ELEM_BORDER, "box"))) return 1;
            nodes.root = all;
            if (!im_tree_append_child(&nodes, all, button) || !im_tree_append_child(&nodes, all, own) || !im_focus_init(&focus, &nodes)) return 1;
            im_engine_node_configure_focusable(button, true, true);
            im_number_box_attach_node(&nb, own, &palette);
            im_node_set_access_key(own, "N");
            (void)im_focus_set(&focus, button, IM_FOCUS_KEYBOARD);
            const im_node *reached = NUM(1) == 2 ? im_focus_activate_access_key_cp(&focus, 'n') : im_focus_move_tab(&focus, NUM(1) == 0);
            done = reached == own && im_focus_current(&focus) == own;
            /* One stop for the box and its two buttons: the next Tab is at the other control again. */
            done = done && im_focus_move_tab(&focus, true) == button;
            im_number_box_attach_node(&nb, NULL, &palette);
            im_focus_destroy(&focus);
            im_tree_destroy(&nodes);
        } else if (!strcmp(word, "select")) im_text_box_select(&nb.text, (uint32_t)NUM(1), (uint32_t)NUM(2));
        else if (!strcmp(word, "labels")) {
            strcpy(header, unhex(w[1])), strcpy(placeholder, unhex(w[2])), strcpy(description, unhex(w[3]));
            im_number_box_set_labels(&nb, header, placeholder, description);
        } else if (!strcmp(word, "name")) strcpy(name, unhex(w[1])), im_number_box_set_name(&nb, name[0] ? name : NULL);
        else if (!strcmp(word, "end_at")) end_at = (int)NUM(1), sets_again = NUM(2) != 0;
        else if (!strcmp(word, "fail")) left = NUM(1) - 1;
        else if (!strcmp(word, "theme")) {
            palette = (im_palette){.theme = (im_theme)NUM(1)};
            if (NUM(1) == IM_CONTRAST) im_palette_init_contrast(&palette, IM_CONTRAST_AQUATIC, 0xff0078d4u);
            else im_accent_fill_palette(&palette, 0xff0078d4u);
            done = im_number_box_set_palette(&nb, &palette, now);
        } else if (!strcmp(word, "paint")) {
            /* The window of 320 x 240 DIPs with the box and its pop-up in it, as pixels in the second file. */
            const int width = (int)(320 * (int64_t)scale / IM_ONE), height = (int)(240 * (int64_t)scale / IM_ONE);
            uint32_t *pixels = malloc((size_t)width * (size_t)height * 4u);
            im_surface surface;
            memset(&surface, 0, sizeof surface);
            surface.pixels = pixels, surface.width = width, surface.height = height, surface.stride = width, surface.scale = scale, surface.palette = palette;
            const uint32_t behind = palette.theme == IM_LIGHT ? 0xfff3f3f3u : palette.theme == IM_DARK ? 0xff202020u : 0xff000000u;
            for (int i = 0; i < width * height; i++) pixels[i] = behind;
            im_number_box_draw(&nb, &surface, now);
            if (!NUM(1)) im_number_box_draw_popup(&nb, &surface, now);
            FILE *out = argc > 2 ? fopen(argv[2], "wb") : NULL;
            if (out) fwrite(pixels, 4, (size_t)width * (size_t)height, out), fclose(out);
            free(pixels);
            done = width;
        } else if (!strcmp(word, "peer")) {
            /* The box, its children with their roles, names and states, and its range. "set <number>" and "press <child>" do that first. */
            static const char *const ROLES[] = {"other", "Spinner", "Edit", "Button"};
            if (peer == IM_PEER_NONE || !im_peer_is_alive(&tree, peer)) {
                (void)im_number_box_create_peer(&nb, &tree, IM_PEER_NONE, &peer);
                before = 0; /* the tree keeps room for more: the end counts it */
            }
            im_peer_id all[8] = {peer};
            uint32_t count = 0;
            (void)im_peer_get_children(&tree, peer, all + 1, 7u, &count);
            if (w[1] && !strcmp(w[1], "set")) done = (int)im_peer_range_set_value(&tree, peer, number(w[2]));
            if (w[1] && !strcmp(w[1], "press")) done = (int)im_peer_invoke(&tree, all[NUM(2) + 1]);
            printf("{\"done\": %d, \"peers\": [", done);
            for (uint32_t i = 0; i <= count && i < 8u; i++) {
                im_peer_info info;
                memset(&info, 0, sizeof info);
                char called[512] = "";
                size_t len = 0;
                (void)im_peer_get_info(&tree, all[i], &info);
                (void)im_peer_compute_name(&tree, all[i], called, sizeof called, &len);
                const int role = info.role == IM_ROLE_SPINNER ? 1 : info.role == IM_ROLE_EDIT ? 2 : info.role == IM_ROLE_BUTTON ? 3 : 0;
                const uint32_t is = info.effective_state_flags;
                printf("%s[\"%s\", \"%s\", \"%s\", %d, %d, %.2f, %.2f, %d, %d, %u, \"%s\"]", i ? ", " : "", ROLES[role], called, info.class_name ? info.class_name : "",
                       (is & IM_PEER_STATE_ENABLED) != 0, (is & IM_PEER_STATE_KEYBOARD_FOCUSABLE) != 0,
                       info.bounds.left / 65536.0, info.bounds.right / 65536.0, (is & IM_PEER_STATE_CONTENT_ELEMENT) != 0, (is & IM_PEER_STATE_CONTROL_ELEMENT) != 0,
                       (unsigned)info.pattern_mask, info.inventory_id ? info.inventory_id : "");
            }
            im_peer_range_info range;
            memset(&range, 0, sizeof range);
            (void)im_peer_range_get(&tree, peer, &range);
            char v[5][64];
            const im_number told[5] = {range.value, range.minimum, range.maximum, range.small_change, range.large_change};
            for (int i = 0; i < 5; i++) say_number(v[i], sizeof v[i], told[i]);
            heard[heard_len] = 0;
            printf("], \"range\": [%s, %s, %s, %s, %s], \"heard\": [%s], \"events\": [%s]}\n", v[0], v[1], v[2], v[3], v[4], heard, events);
            heard_len = 0;
            fflush(stdout);
            continue;
        } else if (!strcmp(word, "template")) {
            bool there = false;
            for (int i = 0; i < IM_TEMPLATE_COUNT; i++) there = there || (im_templates[i].key && !strcmp(im_templates[i].key, im_template_number_box()) && !strcmp(im_templates[i].key, IM_NUMBER_BOX_TEMPLATE_KEY));
            printf("{\"there\": %s, \"states\": [", there ? "true" : "false");
            char names[] = IM_NUMBER_BOX_STATES ",SpinButtonsNowhere"; /* the last is of no template */
            bool first = true;
            for (char *one = strtok(names, ","); one; one = strtok(NULL, ",")) {
                bool has = im_engine_states_go_to(&nb.sm, one, now);
                for (int g = 0; g < 4; g++) has = has || !strcmp(state(&nb.sm, g), one);
                if (has) printf("%s\"%s\"", first ? "" : ", ", one), first = false;
            }
            printf("]}\n");
            fflush(stdout);
            continue;
        } else return 3;
        if (!nb.text.alloc.free) { /* it was destroyed in its own callback */
            printf("{\"gone\": %zu, \"events\": [%s]}\n", before ? held - before : 0u, events);
            fflush(stdout);
            if (!im_number_box_init(&nb, alloc, &host, &palette)) return 1;
            continue;
        }
        char v[64], least[64], most[64];
        uint32_t from = 0, chosen = 0, ms = 0;
        say_number(v, sizeof v, nb.value);
        say_number(least, sizeof least, nb.minimum), say_number(most, sizeof most, nb.maximum);
        im_text_box_selection_utf16(&nb.text, &from, &chosen);
        const bool waits = im_number_box_next_delay_ms(&nb, now, &ms);
        printf("{\"used\": %d, \"paint\": %d, \"done\": %d, \"value\": %s, \"at\": %u, \"length\": %u, \"up\": %d, \"down\": %d, \"open\": %d, \"focused\": %d, "
               "\"now\": %u, \"waits\": %ld, \"clear\": %d, \"scope\": %d, ", used, paint, done, v, from, chosen, nb.up.is_enabled, nb.down.is_enabled, nb.open,
               nb.text.focused, now, waits ? (long)ms : -1L, nb.text.clear_visible, (int)nb.text.scope);
        printf("\"limits\": [%s, %s], ", least, most);
        say_text("text", nb.text.edit.text, nb.text.edit.len);
        say_rect("box", nb.text.parts.box), say_rect("content", nb.text.parts.content), say_rect("clear_at", nb.text.parts.clear);
        say_rect("up_at", nb.parts.up), say_rect("down_at", nb.parts.down), say_rect("sign_at", nb.parts.indicator), say_rect("popup", nb.parts.popup);
        say_rect("ink", im_number_box_ink(&nb)), say_rect("popup_ink", im_number_box_popup(&nb));
        printf("\"states\": [\"%s\", \"%s\", \"%s\"], \"events\": [%s]}\n", state(&nb.text.sm, 0), state(&nb.up.sm, 0), state(&nb.down.sm, 0), events);
        fflush(stdout);
    }
    if (nb.text.alloc.free) im_number_box_destroy(&nb);
    im_peer_tree_destroy(&tree);
    return held ? 2 : 0;
}
