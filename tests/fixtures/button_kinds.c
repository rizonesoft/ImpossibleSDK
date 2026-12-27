/* The four kinds of button on the kit's engine: input, clicks, commands, scopes, peers and what a callback may do. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ui/command.h"
#include "ui/controls/button.h"
#include "ui/input.h"
#include "ui/resources.h"
#include "ui/tree.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
#define BOX ((im_rect){U(10), U(10), U(110), U(42)})

static int bad;
static void check(int ok, const char *what, int line) {
    if (ok) return;
    printf("line %d: %s\n", line, what);
    bad++;
}
#define CHECK(x) check(!!(x), #x, __LINE__)
#define LOG(want) do { if (strcmp(said, want)) { printf("line %d: \"%s\" instead of \"%s\"\n", __LINE__, said, want); bad++; } said[0] = 0; } while (0)

static im_palette palette;
static im_button one, two;
static char said[4000];
static int room = -1; /* how many allocations are left; -1 for no end */

static void say(const char *word) {
    if (said[0]) strcat(said, " ");
    strcat(said, word);
}

static void *take(void *ctx, size_t n) {
    (void)ctx;
    if (!room) return NULL;
    if (room > 0) room--;
    return malloc(n);
}
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; return realloc(p, n); }
static const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};

static void clicked(im_button *b, void *ctx) { (void)b; (void)ctx; say("click"); }
static void checked(im_button *b, im_button_check now, void *ctx) {
    static const char *const names[] = {"off", "on", "half"};
    (void)ctx;
    CHECK(b->check == now);
    say(names[now]);
}

static im_button *fresh(im_button_kind kind) {
    im_button_init_kind(&one, kind, IM_BUTTON, &palette);
    one.on_click = clicked;
    one.on_checked = checked;
    said[0] = 0;
    return &one;
}

static bool point(im_button *b, im_input_event_kind kind, im_pointer_device device, int x, int y, uint32_t now) {
    im_input_event e = {.kind = kind, .device = device, .pointer_id = 7u, .dev_x = U(x), .dev_y = U(y), .timestamp_ms = now};
    return im_button_handle_event(b, &e, BOX, IM_ONE, NULL, now, NULL);
}
static bool mouse(im_button *b, im_input_event_kind kind, int x, uint32_t now) { return point(b, kind, IM_DEVICE_MOUSE, x, 20, now); }
static bool key(im_button *b, im_input_event_kind kind, uint32_t vk, uint32_t now) {
    im_input_event e = {.kind = kind, .key = vk, .timestamp_ms = now};
    return im_button_handle_event(b, &e, BOX, IM_ONE, NULL, now, NULL);
}
static bool held(im_button *b, uint32_t vk, uint32_t now) { /* what a key that stays down sends again and again */
    im_input_event e = {.kind = IM_INPUT_KEY_DOWN, .key = vk, .key_repeat = true, .timestamp_ms = now};
    return im_button_handle_event(b, &e, BOX, IM_ONE, NULL, now, NULL);
}
#define DOWN IM_INPUT_POINTER_DOWN
#define UP   IM_INPUT_POINTER_UP
#define MOVE IM_INPUT_POINTER_MOVE

static void press(im_button *b) { (void)mouse(b, DOWN, 50, 0u); (void)mouse(b, UP, 50, 1u); }

/* Every time from one moment to another, a millisecond at a time: when a repeat button clicked. */
static void run(im_button *b, uint32_t from, uint32_t to, const char *want, int line) {
    char got[400] = "";
    for (uint32_t t = from; t <= to; t++) {
        uint32_t delay = 0u;
        if (b->repeat_armed && im_button_next_delay_ms(b, t, &delay) && delay == 0u) CHECK((int32_t)(t - b->repeat_next_ms) >= 0);
        if (im_button_step_repeat(b, t, NULL)) sprintf(got + strlen(got), "%s%u", got[0] ? " " : "", t);
    }
    if (strcmp(got, want)) { printf("line %d: clicks at \"%s\" instead of \"%s\"\n", line, got, want); bad++; }
    said[0] = 0;
}
#define RUN(b, from, to, want) run(b, from, to, want, __LINE__)

static void test_keys(void) {
    const uint32_t vks[] = {IM_VK_SPACE, IM_VK_RETURN};
    for (int i = 0; i < 2; i++) {
        im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
        CHECK(key(b, IM_INPUT_KEY_DOWN, vks[i], 1u) && im_button_visual_state(b) == IM_PRESSED);
        CHECK(key(b, IM_INPUT_KEY_DOWN, vks[i], 2u)); /* the keyboard repeats the key */
        LOG("");
        CHECK(key(b, IM_INPUT_KEY_UP, vks[i], 3u) && im_button_visual_state(b) == IM_REST);
        LOG("click");
        /* Another key ends the press, and is not taken. */
        (void)key(b, IM_INPUT_KEY_DOWN, vks[i], 4u);
        CHECK(!key(b, IM_INPUT_KEY_DOWN, i ? 'A' : IM_VK_ESCAPE, 5u) && im_button_visual_state(b) == IM_REST);
        (void)key(b, IM_INPUT_KEY_UP, vks[i], 6u);
        LOG("");
        /* So does a lost focus, and disabling. */
        (void)key(b, IM_INPUT_KEY_DOWN, vks[i], 7u);
        (void)im_button_handle_event(b, &(im_input_event){.kind = IM_INPUT_FOCUS_LOST}, BOX, IM_ONE, NULL, 8u, NULL);
        CHECK(!key(b, IM_INPUT_KEY_UP, vks[i], 9u));
        (void)key(b, IM_INPUT_KEY_DOWN, vks[i], 10u);
        im_button_set_enabled(b, false, 11u);
        im_button_set_enabled(b, true, 12u);
        CHECK(!key(b, IM_INPUT_KEY_UP, vks[i], 13u));
        LOG("");
        /* Click mode Press clicks at once and not at the release; Hover takes no key. */
        im_button_set_click_mode(b, IM_CLICK_PRESS);
        (void)key(b, IM_INPUT_KEY_DOWN, vks[i], 14u);
        (void)key(b, IM_INPUT_KEY_DOWN, vks[i], 14u);
        LOG("click");
        (void)key(b, IM_INPUT_KEY_UP, vks[i], 15u);
        LOG("");
        im_button_set_click_mode(b, IM_CLICK_HOVER);
        CHECK(!key(b, IM_INPUT_KEY_DOWN, vks[i], 16u) && !key(b, IM_INPUT_KEY_UP, vks[i], 17u));
        LOG("");
        /* A pointer that is down already keeps the press for itself. */
        im_button_set_click_mode(b, IM_CLICK_RELEASE);
        (void)mouse(b, DOWN, 50, 18u);
        (void)key(b, IM_INPUT_KEY_DOWN, vks[i], 19u);
        (void)key(b, IM_INPUT_KEY_UP, vks[i], 20u);
        LOG("");
        (void)mouse(b, UP, 50, 21u);
        LOG("click");
        im_button_destroy(b);
    }
}

static void test_pointer_touch_and_pen(void) {
    im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
    (void)mouse(b, MOVE, 50, 1u);
    CHECK(im_button_visual_state(b) == IM_HOVER);
    CHECK(mouse(b, DOWN, 50, 2u) && im_button_visual_state(b) == IM_PRESSED);
    (void)mouse(b, MOVE, 300, 3u);
    CHECK(im_button_visual_state(b) == IM_REST);
    (void)mouse(b, MOVE, 50, 4u);
    CHECK(im_button_visual_state(b) == IM_PRESSED);
    (void)mouse(b, UP, 50, 5u);
    LOG("click");
    CHECK(im_button_visual_state(b) == IM_HOVER);
    CHECK(!mouse(b, IM_INPUT_POINTER_LEAVE, 50, 6u) && im_button_visual_state(b) == IM_REST);
    (void)mouse(b, DOWN, 50, 7u);
    (void)mouse(b, UP, 300, 8u);
    LOG("");
    /* A lost capture ends the press, and what comes after it is not the button's. */
    (void)mouse(b, DOWN, 50, 9u);
    CHECK(mouse(b, IM_INPUT_POINTER_CANCEL, 50, 10u) && !mouse(b, UP, 50, 11u));
    LOG("");
    /* A finger reaches 40 units around the 32 of the button, a mouse does not, and a finger leaves no hover. */
    CHECK(!point(b, DOWN, IM_DEVICE_MOUSE, 50, 7, 12u));
    CHECK(!point(b, DOWN, IM_DEVICE_TOUCH, 50, 5, 12u));
    CHECK(point(b, DOWN, IM_DEVICE_TOUCH, 50, 7, 13u) && point(b, UP, IM_DEVICE_TOUCH, 50, 45, 14u));
    LOG("click");
    CHECK(im_button_visual_state(b) == IM_REST);
    (void)point(b, DOWN, IM_DEVICE_TOUCH, 50, 20, 14u);
    CHECK(point(b, IM_INPUT_POINTER_CANCEL, IM_DEVICE_TOUCH, 50, 20, 14u) && im_button_visual_state(b) == IM_REST);
    /* The tip of a pen presses; its barrel button and its eraser do not. */
    const uint32_t flags[] = {0u, IM_PEN_FLAG_BARREL, IM_PEN_FLAG_ERASER, IM_PEN_FLAG_INVERTED};
    for (int i = 0; i < 4; i++) {
        im_input_event e = {.kind = DOWN, .device = IM_DEVICE_PEN, .pointer_id = 9u, .dev_x = U(50), .dev_y = U(20),
                            .pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, .pen_flags = flags[i]};
        CHECK(im_button_handle_event(b, &e, BOX, IM_ONE, NULL, 15u, NULL) == !i);
        e.kind = UP;
        (void)im_button_handle_event(b, &e, BOX, IM_ONE, NULL, 16u, NULL);
        if (i) LOG(""); else LOG("click");
    }
    /* Hover clicks as the pointer comes, once. */
    (void)mouse(b, IM_INPUT_POINTER_LEAVE, 50, 17u);
    im_button_set_click_mode(b, IM_CLICK_HOVER);
    (void)mouse(b, MOVE, 50, 18u);
    (void)mouse(b, MOVE, 51, 19u);
    LOG("click");
    CHECK(im_button_visual_state(b) == IM_PRESSED);
    (void)mouse(b, MOVE, 300, 20u);
    CHECK(im_button_visual_state(b) == IM_REST);
    im_button_destroy(b);
}

static void test_repeat(void) {
    im_button *b = fresh(IM_BUTTON_KIND_REPEAT);
    CHECK(b->click_mode == IM_CLICK_PRESS);
    (void)mouse(b, DOWN, 50, 1000u);
    LOG("click");
    RUN(b, 1000u, 1600u, "1500 1533 1566 1599");
    /* Outside the button nothing clicks and it stays pressed; it goes on one interval after the pointer returned. */
    (void)mouse(b, MOVE, 300, 1601u);
    CHECK(im_button_visual_state(b) == IM_PRESSED);
    RUN(b, 1601u, 2000u, "");
    (void)mouse(b, MOVE, 50, 2000u);
    RUN(b, 2000u, 2110u, "2033 2066 2099");
    /* A pointer that is back before the next tick loses nothing: RepeatButton_Partial.cpp:493 leaves a running timer as it is, and
       only the tick outside stops it. */
    (void)mouse(b, MOVE, 300, 2111u);
    (void)mouse(b, MOVE, 50, 2120u);
    RUN(b, 2121u, 2200u, "2132 2165 2198");
    (void)mouse(b, UP, 50, 2201u);
    LOG("");
    /* The next press waits the whole delay again, and so does a pointer that is back before the first repetition. */
    (void)mouse(b, DOWN, 50, 2210u);
    LOG("click");
    (void)mouse(b, MOVE, 300, 2300u);
    (void)mouse(b, MOVE, 50, 2400u);
    RUN(b, 2401u, 2760u, "2710 2743");
    (void)mouse(b, UP, 50, 2761u);
    LOG("");
    RUN(b, 2762u, 4000u, "");
    /* Space repeats, Enter clicks once, and a lost focus ends it. */
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 5000u);
    LOG("click");
    RUN(b, 5000u, 5550u, "5500 5533");
    im_button_on_focus_lost(b, 5551u);
    RUN(b, 5551u, 7000u, "");
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 7000u);
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 7100u);
    CHECK(!b->repeat_armed);
    said[0] = 0;
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 8000u);
    LOG("click");
    RUN(b, 8000u, 9000u, "");
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_RETURN, 9000u);
    LOG("");
    /* Escape ends the repeat of a held Space for good: an Enter after it clicks once. */
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 9100u);
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_ESCAPE, 9200u);
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 9300u);
    LOG("click click");
    RUN(b, 9300u, 9990u, "");
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_RETURN, 9991u);
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 9992u);
    LOG("");
    /* Nor does a Space that stays down after its press was cancelled begin again: by Escape, by disabling. */
    for (int way = 0; way < 2; way++) {
        (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 9993u);
        CHECK(held(b, IM_VK_SPACE, 9993u)); /* it is still its own */
        LOG("click");
        if (way) { im_button_set_enabled(b, false, 9994u); im_button_set_enabled(b, true, 9994u); }
        else (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_ESCAPE, 9994u);
        CHECK(held(b, IM_VK_SPACE, 9995u) && !b->key_pressed && !b->repeat_armed && im_button_visual_state(b) != IM_PRESSED);
        (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 9996u);
        LOG("");
        (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 9997u);
        (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 9998u);
        LOG("click");
    }
    /* The program's own times, and disabling. */
    im_button_set_repeat(b, true, 100u, 20u);
    (void)mouse(b, DOWN, 50, 10000u);
    RUN(b, 10000u, 10145u, "10100 10120 10140");
    im_button_set_enabled(b, false, 10146u);
    RUN(b, 10146u, 11000u, "");
    im_button_set_enabled(b, true, 11001u);
    RUN(b, 11001u, 12000u, "");
    /* As in WinUI, one IsPressed belongs to both keys: letting Enter go ends the repeat of a Space that is still down. */
    im_button_set_repeat(b, true, 100u, 20u);
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 12000u);
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 12010u);
    LOG("click");
    RUN(b, 12010u, 12135u, "12110 12130");
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_RETURN, 12136u);
    RUN(b, 12136u, 12500u, "");
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 12501u);
    LOG("");
    /* Hover repeats while the pointer is over it, and a lost focus changes nothing there (ButtonBase::OnLostFocus). */
    im_button_set_click_mode(b, IM_CLICK_HOVER);
    (void)mouse(b, MOVE, 50, 13000u);
    LOG("click");
    RUN(b, 13000u, 13105u, "13100");
    im_button_on_focus_lost(b, 13106u);
    RUN(b, 13106u, 13125u, "13120");
    (void)mouse(b, MOVE, 300, 13126u);
    RUN(b, 13126u, 14000u, "");
    /* Release clicks at each tick and at the release. */
    im_button_set_click_mode(b, IM_CLICK_RELEASE);
    (void)mouse(b, DOWN, 50, 15000u);
    LOG("");
    RUN(b, 15000u, 15125u, "15100 15120");
    (void)mouse(b, UP, 50, 15126u);
    LOG("click");
    /* The clock of 32 bits begins again. */
    im_button_set_click_mode(b, IM_CLICK_PRESS);
    (void)mouse(b, DOWN, 50, 0xFFFFFFF0u);
    CHECK(!im_button_step_repeat(b, 83u, NULL) && im_button_step_repeat(b, 84u, NULL));
    im_button_set_repeat(b, false, 0u, 0u);
    CHECK(b->click_mode == IM_CLICK_RELEASE && b->kind == IM_BUTTON_KIND_STANDARD && !im_button_step_repeat(b, 500u, NULL));
    im_button_destroy(b);
}

static void test_toggle(void) {
    im_button *b = fresh(IM_BUTTON_KIND_TOGGLE);
    press(b);
    LOG("on click");
    press(b);
    LOG("off click");
    im_button_set_three_state(b, true);
    press(b);
    press(b);
    press(b);
    LOG("on click half click off click");
    im_button_set_check(b, IM_BUTTON_INDETERMINATE, 0u);
    im_button_set_check(b, IM_BUTTON_INDETERMINATE, 0u);
    im_button_set_check(b, (im_button_check)9, 0u);
    LOG("half");
    im_button_set_three_state(b, false);
    press(b);
    LOG("off click");
    im_button_destroy(b);
    b = fresh(IM_BUTTON_KIND_STANDARD);
    im_button_set_check(b, IM_BUTTON_ON, 0u);
    CHECK(b->check == IM_BUTTON_OFF);
    LOG("");
    im_button_destroy(b);
}

static bool takes;
static char opened[64];
static bool open_it(im_button *b, const char *utf8, size_t len, void *ctx) {
    (void)b; (void)ctx;
    say("open");
    snprintf(opened, sizeof opened, "%.*s", (int)len, utf8);
    return takes;
}
static void clear_address(im_button *b, void *ctx) { (void)ctx; say("click"); (void)im_button_set_address(b, NULL, 0u); }

static void test_hyperlink(void) {
    static char long_one[IM_BUTTON_MAX_ADDRESS + 1u];
    im_button *b = fresh(IM_BUTTON_KIND_HYPERLINK);
    press(b);
    LOG("click");
    CHECK(im_button_set_address(b, "https://example.org/", 20u) && b->open_result == IM_BUTTON_OPEN_NONE);
    press(b);
    LOG("click");
    CHECK(b->open_result == IM_BUTTON_OPEN_NO_FUNCTION);
    b->on_open = open_it;
    press(b);
    LOG("click open");
    CHECK(b->open_result == IM_BUTTON_OPEN_REFUSED && !strcmp(opened, "https://example.org/"));
    takes = true;
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 1u);
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_RETURN, 2u);
    LOG("click open");
    CHECK(b->open_result == IM_BUTTON_OPENED);
    /* What can not be an address is refused, and the one before it stays. */
    CHECK(!im_button_set_address(b, "a\nb", 3u) && !im_button_set_address(b, "\xC0\xAF", 2u) && !im_button_set_address(b, "a\xC2\x85", 3u));
    memset(long_one, 'a', sizeof long_one);
    CHECK(!im_button_set_address(b, long_one, IM_BUTTON_MAX_ADDRESS + 1u) && b->address_len == 20u);
    CHECK(im_button_set_address(b, long_one, IM_BUTTON_MAX_ADDRESS));
    b->on_click = clear_address;
    press(b);
    LOG("click");
    im_button_destroy(b);
}

static void test_label(void) {
    im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_set_label(b, NULL, "Fine", 4u) && !im_button_set_label(b, NULL, "\xFF", 1u) && !strcmp(b->label, "Fine"));
    CHECK(im_button_set_label(b, NULL, "\xEF\xBF\xBD", 3u)); /* the replacement character itself is text */
    CHECK(!im_button_set_name(b, "\xE2\x82") && im_button_set_name(b, "Find"));
    CHECK(!im_button_set_icon(b, (im_icon_id)-7) && im_button_set_icon(b, IM_ICON_NONE));
    im_button_destroy(b);
}

static bool may = true;
static bool can_run(const im_command *c, void *param, void *ctx) { (void)c; (void)ctx; return may && param != (void *)&bad; }
static void ran(im_command *c, void *param, void *ctx) { (void)c; (void)param; (void)ctx; say("run"); }
static void stop_command(im_button *b, void *ctx) { (void)b; say("click"); may = false; im_command_notify_can_execute_changed((im_command *)ctx); }

static void test_command(void) {
    im_command c, d;
    im_peer_tree peers;
    im_peer_id root = IM_PEER_NONE, id = IM_PEER_NONE;
    im_peer_info info;
    char text[64];
    size_t len = 0u;
    CHECK(im_peer_tree_init(&peers, heap) == IM_PEER_OK);
    im_peer_desc desc = {.role = IM_ROLE_PANE, .state_flags = IM_PEER_STATE_ENABLED, .explicit_name = "Root"};
    CHECK(im_peer_create(&peers, IM_PEER_NONE, &desc, &root) == IM_PEER_OK);
    im_command_init(&c, heap);
    im_command_init(&d, heap);
    CHECK(im_command_set_label(&c, "Save") && im_command_set_description(&c, "Nothing to save"));
    im_command_set_handlers(&c, ran, NULL, can_run, NULL);

    im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_create_peer(b, &peers, root, &id) == IM_PEER_OK);
    room = 0;
    CHECK(!im_button_set_command(b, &c, NULL, 0u) && !b->command);
    room = -1;
    CHECK(im_button_set_command(b, &c, NULL, 0u));
    CHECK(im_peer_compute_name(&peers, id, text, sizeof text, &len) == IM_PEER_OK && !strcmp(text, "Save"));
    press(b);
    LOG("click run");
    CHECK(im_command_set_label(&c, "Store"));
    CHECK(im_peer_compute_name(&peers, id, text, sizeof text, &len) == IM_PEER_OK && !strcmp(text, "Store"));
    CHECK(im_button_set_label(b, NULL, "Mine", 4u));
    CHECK(im_peer_compute_name(&peers, id, text, sizeof text, &len) == IM_PEER_OK && !strcmp(text, "Mine"));
    /* A command that can no longer run ends the press under way, and says why on the peer. */
    (void)mouse(b, DOWN, 50, 0u);
    may = false;
    im_command_notify_can_execute_changed(&c);
    CHECK(im_button_visual_state(b) == IM_DISABLED && !im_button_is_enabled(b));
    may = true;
    im_command_notify_can_execute_changed(&c);
    CHECK(!mouse(b, UP, 50, 1u) && im_button_is_enabled(b));
    LOG("");
    im_command_set_enabled(&c, false);
    CHECK(im_peer_invoke(&peers, id) == IM_PEER_ERR_DISABLED && !im_button_click(b, 0u));
    CHECK(im_peer_get_info(&peers, id, &info) == IM_PEER_OK && !strcmp(info.help_text, "Nothing to save") &&
          !(info.state_flags & IM_PEER_STATE_ENABLED));
    im_command_set_enabled(&c, true);
    CHECK(im_peer_invoke(&peers, id) == IM_PEER_OK);
    LOG("click run");
    /* The click may take the command's permission away: then it does not run. */
    b->on_click = stop_command;
    b->on_click_ctx = &c;
    press(b);
    LOG("click");
    may = true;
    im_command_notify_can_execute_changed(&c);
    b->on_click = clicked;
    /* The parameter decides too, and a replaced command gets nothing more. */
    CHECK(im_button_set_command(b, &c, &bad, 0u) && !im_button_is_enabled(b));
    CHECK(im_button_set_command(b, &d, NULL, 0u) && im_button_is_enabled(b));
    im_command_set_enabled(&c, false);
    CHECK(im_button_is_enabled(b));
    press(b);
    LOG("click");
    /* A destroyed one leaves a button that can do nothing until it gets another or none. */
    im_command_destroy(&d);
    CHECK(!b->command && !im_button_is_enabled(b));
    CHECK(im_button_set_command(b, NULL, NULL, 0u) && im_button_is_enabled(b));
    im_button_destroy(b);

    /* A toggle button and its command keep one state. */
    im_command_init(&d, heap);
    im_command_set_checkable(&d, true);
    im_command_set_checked(&d, true);
    im_command_set_handlers(&d, ran, NULL, NULL, NULL);
    b = fresh(IM_BUTTON_KIND_TOGGLE);
    CHECK(im_button_set_command(b, &d, NULL, 0u) && b->check == IM_BUTTON_ON);
    LOG("on");
    press(b);
    CHECK(!d.checked);
    LOG("off click run");
    im_command_set_checked(&d, true);
    CHECK(b->check == IM_BUTTON_ON);
    LOG("on");
    im_button_destroy(b);
    CHECK(d.observer_count == 0u || !d.observers[0].active);
    im_command_destroy(&d);
    im_command_destroy(&c);
    im_peer_tree_destroy(&peers);
}

static im_button_scope scope;
static bool scope_key(uint32_t vk, bool handled) {
    im_input_event e = {.kind = IM_INPUT_KEY_DOWN, .key = vk};
    return im_button_scope_key(&scope, &e, handled, 0u);
}
static void named(im_button *b, void *ctx) { (void)b; say((const char *)ctx); }
static bool accent(const im_button *b) {
    im_engine_state sm;
    im_engine_states_init(&sm, IM_ENGINE_TEMPLATE_BUTTON_ACCENT, &palette);
    (void)im_engine_states_go_to(&sm, "Normal", 0u);
    return im_engine_states_sample_color(&b->sm, "ContentPresenter", "Background", 9000u, 1u) ==
           im_engine_states_sample_color(&sm, "ContentPresenter", "Background", 9000u, 2u);
}
static void end_scope(im_button *b, void *ctx) { (void)b; (void)ctx; say("end"); im_button_scope_destroy(&scope); memset(&scope, 0xDD, sizeof scope); }

static void test_scope(void) {
    im_button_init(&one, IM_BUTTON, &palette);
    im_button_init(&two, IM_BUTTON, &palette);
    one.on_click = two.on_click = named;
    one.on_click_ctx = "yes";
    two.on_click_ctx = "no";
    CHECK(!scope_key(IM_VK_RETURN, false) && !scope_key(IM_VK_ESCAPE, false));
    im_button_scope_set_default(&scope, &one);
    im_button_scope_set_cancel(&scope, &two);
    CHECK(accent(&one) && !accent(&two));
    CHECK(scope_key(IM_VK_RETURN, false) && scope_key(IM_VK_ESCAPE, false) && !scope_key('A', false));
    LOG("yes no");
    CHECK(!scope_key(IM_VK_RETURN, true) && !scope_key(IM_VK_ESCAPE, true));
    CHECK(!im_button_scope_key(&scope, &(im_input_event){.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_RETURN, .key_repeat = true}, false, 0u));
    LOG("");
    /* Another button with the focus takes the look, and the default one with the focus keeps it and clicks once. */
    im_button_scope_set_focused(&scope, &two);
    CHECK(!accent(&one));
    im_button_scope_set_focused(&scope, &one);
    CHECK(accent(&one));
    bool taken = key(&one, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 0u);
    CHECK(!scope_key(IM_VK_RETURN, taken));
    (void)key(&one, IM_INPUT_KEY_UP, IM_VK_RETURN, 1u);
    LOG("yes");
    im_button_set_enabled(&one, false, 0u);
    CHECK(!scope_key(IM_VK_RETURN, false));
    LOG("");
    im_button_set_enabled(&one, true, 0u);
    /* The role moves and goes, and the button gets its own style back. */
    im_button_scope_set_focused(&scope, NULL);
    im_button_scope_set_default(&scope, &two);
    CHECK(!accent(&one) && accent(&two) && !one.scope);
    im_button_scope_set_default(&scope, NULL);
    CHECK(!accent(&two) && !scope_key(IM_VK_RETURN, false) && two.scope == &scope);
    im_button_scope_set_default(&scope, &one);
    im_button_destroy(&two);
    CHECK(!scope.cancel_button && !scope_key(IM_VK_ESCAPE, false));
    one.on_click = end_scope;
    CHECK(scope_key(IM_VK_RETURN, false) && !one.scope && !accent(&one));
    LOG("end");
    im_button_destroy(&one);
}

static int told, invoked;
static void heard(im_peer_tree *t, const im_peer_event *e, void *ctx) {
    (void)t; (void)ctx;
    told += e->kind == IM_PEER_EVENT_PROPERTY_CHANGED && e->property == IM_PEER_PROP_TOGGLE_STATE;
    invoked += e->kind == IM_PEER_EVENT_INVOKE;
}

static void test_peers(void) {
    static const struct { const char *inventory, *name; im_peer_role role; } kinds[] = {
        {"controls:Button", "Button", IM_ROLE_BUTTON}, {"controls:RepeatButton", "RepeatButton", IM_ROLE_BUTTON},
        {"controls:ToggleButton", "ToggleButton", IM_ROLE_BUTTON}, {"controls:HyperlinkButton", "Hyperlink", IM_ROLE_HYPERLINK}};
    im_peer_tree peers;
    im_peer_id root = IM_PEER_NONE, id;
    im_peer_info info;
    char text[64];
    size_t len;
    CHECK(im_peer_tree_init(&peers, heap) == IM_PEER_OK);
    im_peer_desc desc = {.role = IM_ROLE_PANE, .state_flags = IM_PEER_STATE_ENABLED, .explicit_name = "Root"};
    CHECK(im_peer_create(&peers, IM_PEER_NONE, &desc, &root) == IM_PEER_OK);
    uint64_t listener = 0u;
    CHECK(im_peer_add_listener(&peers, heard, NULL, &listener) == IM_PEER_OK);
    for (int i = 0; i < 4; i++) {
        im_button *b = fresh((im_button_kind)i);
        im_peer_toggle_state state;
        told = invoked = 0;
        CHECK(im_button_set_name(b, "Find"));
        CHECK(im_button_create_peer(b, &peers, root, &id) == IM_PEER_OK && im_peer_get_info(&peers, id, &info) == IM_PEER_OK);
        CHECK(info.role == kinds[i].role && !strcmp(info.inventory_id, kinds[i].inventory) && !strcmp(info.class_name, kinds[i].name));
        CHECK(info.pattern_mask == (i == IM_BUTTON_KIND_TOGGLE ? IM_PAT_TOGGLE : IM_PAT_INVOKE));
        CHECK(im_peer_compute_name(&peers, id, text, sizeof text, &len) == IM_PEER_OK && !strcmp(text, "Find"));
        if (i != IM_BUTTON_KIND_TOGGLE) {
            CHECK(im_peer_invoke(&peers, id) == IM_PEER_OK && im_peer_toggle(&peers, id) != IM_PEER_OK && invoked == 1);
            LOG("click");
            press(b);
            CHECK(invoked == 2);
        } else {
            im_button_set_three_state(b, true);
            CHECK(im_peer_toggle(&peers, id) == IM_PEER_OK && told == 1);
            CHECK(im_peer_get_toggle_state(&peers, id, &state) == IM_PEER_OK && state == IM_TOGGLE_STATE_ON);
            CHECK(im_peer_toggle(&peers, id) == IM_PEER_OK && im_peer_get_toggle_state(&peers, id, &state) == IM_PEER_OK &&
                  state == IM_TOGGLE_STATE_INDETERMINATE);
            LOG("on click half click");
            press(b);
            im_button_set_check(b, IM_BUTTON_OFF, 0u);
            CHECK(told == 3 && im_peer_get_toggle_state(&peers, id, &state) == IM_PEER_OK && state == IM_TOGGLE_STATE_OFF);
        }
        said[0] = 0;
        im_button_set_enabled(b, false, 0u);
        CHECK((i == IM_BUTTON_KIND_TOGGLE ? im_peer_toggle(&peers, id) : im_peer_invoke(&peers, id)) == IM_PEER_ERR_DISABLED);
        LOG("");
        im_button_destroy(b);
        CHECK(im_peer_get_info(&peers, id, &info) != IM_PEER_OK);
    }
    im_peer_tree_destroy(&peers);
}

static im_command *gone;
static void end_it(im_button *b, void *ctx) { say(ctx ? "end" : "gone"); im_button_destroy(b); free(b); }
static void end_command(im_button *b, void *ctx) { (void)b; (void)ctx; say("click"); im_command_destroy(gone); }
static void end_from_check(im_button *b, im_button_check c, void *ctx) { (void)c; end_it(b, ctx); }
static bool end_from_open(im_button *b, const char *u, size_t n, void *ctx) { (void)u; (void)n; end_it(b, ctx); return true; }
static void end_from_run(im_command *c, void *param, void *ctx) { (void)c; (void)param; end_it((im_button *)ctx, NULL); }
static void end_from_change(im_command *c, uint32_t what, void *ctx) { (void)c; if (what & IM_CMD_CHANGED_CHECKED) end_it((im_button *)ctx, NULL); }
static void back_again(im_button *b, im_button_check c, void *ctx) { checked(b, c, ctx); if (c == IM_BUTTON_ON) im_button_set_check(b, IM_BUTTON_INDETERMINATE, 0u); }
static void no_more(im_button *b, void *ctx) { (void)ctx; say("click"); im_button_set_enabled(b, false, 0u); }

static void destroys(im_button *b, void *ctx) { (void)ctx; im_button_destroy(b); }

/* Each on memory of its own, so that a sanitizer sees a touch of what is gone. */
static void test_callbacks(void) {
    /* A page destroys all it has as it closes, also a button that ended in its own click: nothing is kept of that click by then. */
    im_button *ended = fresh(IM_BUTTON_KIND_STANDARD);
    ended->on_click = destroys;
    CHECK(im_button_click(ended, 0u) && !ended->in_callback_destroyed);
    im_button_destroy(ended);
    for (int way = 0; way < 9; way++) {
        im_button *b = malloc(sizeof *b);
        im_button_init_kind(b, way == 1 || way == 8 ? IM_BUTTON_KIND_TOGGLE : way == 2 ? IM_BUTTON_KIND_HYPERLINK : way == 5 ? IM_BUTTON_KIND_REPEAT :
                            IM_BUTTON_KIND_STANDARD, IM_BUTTON, &palette);
        im_command c;
        im_command_init(&c, heap);
        im_command_set_handlers(&c, end_from_run, b, NULL, NULL);
        said[0] = 0;
        if (way == 0) b->on_click = end_it;
        if (way == 1) b->on_checked = end_from_check;
        if (way == 2) { b->on_open = end_from_open; (void)im_button_set_address(b, "a:b", 3u); }
        if (way == 3) CHECK(im_button_set_command(b, &c, NULL, 0u));
        if (way == 4) { b->on_click = end_it; im_button_set_click_mode(b, IM_CLICK_HOVER); (void)mouse(b, MOVE, 50, 0u); }
        else if (way == 5) { (void)mouse(b, DOWN, 50, 0u); b->on_click = end_it; CHECK(im_button_step_repeat(b, 500u, NULL)); }
        else if (way == 6) { b->on_click = end_it; CHECK(im_button_click(b, 0u)); }
        else if (way == 7) { b->on_click = end_it; (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 0u); (void)key(b, IM_INPUT_KEY_UP, IM_VK_RETURN, 1u); }
        else if (way == 8) { /* someone else who listens to the command ends the button as its state changes */
            im_command_set_checkable(&c, true);
            CHECK(im_button_set_command(b, &c, NULL, 0u) && im_command_add_observer(&c, end_from_change, b));
            b->on_checked = checked;
            press(b);
        } else press(b);
        LOG("gone");
        im_command_destroy(&c);
    }
    im_command c;
    im_command_init(&c, heap);
    im_command_set_handlers(&c, ran, NULL, NULL, NULL);
    gone = &c;
    im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_set_command(b, &c, NULL, 0u));
    b->on_click = end_command;
    press(b);
    LOG("click"); /* the command that the click ended does not run */
    im_button_destroy(b);
    b = fresh(IM_BUTTON_KIND_TOGGLE);
    im_button_set_three_state(b, true);
    b->on_checked = back_again;
    press(b);
    CHECK(b->check == IM_BUTTON_INDETERMINATE);
    LOG("on half click");
    im_button_destroy(b);
    b = fresh(IM_BUTTON_KIND_REPEAT);
    b->on_click = no_more;
    (void)mouse(b, DOWN, 50, 0u);
    LOG("click");
    RUN(b, 0u, 2000u, "");
    im_button_destroy(b);
    /* A click that disables its button is still finished, as WinUI does it, and there is no second one. */
    im_command_init(&c, heap);
    im_command_set_handlers(&c, ran, NULL, NULL, NULL);
    b = fresh(IM_BUTTON_KIND_HYPERLINK);
    b->on_open = open_it;
    b->on_click = no_more;
    takes = true;
    CHECK(im_button_set_address(b, "a:b", 3u) && im_button_set_command(b, &c, NULL, 0u));
    press(b);
    LOG("click run open");
    press(b);
    CHECK(!im_button_click(b, 2u));
    LOG("");
    im_button_set_enabled(b, true, 3u);
    press(b);
    LOG("click run open");
    im_button_destroy(b);
    im_command_destroy(&c);
}

/* The pixels that the content of a button draws: what differs from the same button without any. */
typedef struct ink { int left, top, right, bottom; } ink;
enum { WIDE = 400, HIGH = 128 };
static uint32_t shown[WIDE * HIGH], bare[WIDE * HIGH];
static im_font font;
static bool has_font;

static im_fixed at(im_fixed units, im_fixed scale) { return (im_fixed)((int64_t)units * scale / IM_ONE); }

static void paint(const im_button *b, uint32_t *pixels, im_fixed scale, im_rect *box, uint32_t now) {
    im_surface s = {.pixels = pixels, .width = WIDE, .height = HIGH, .stride = WIDE, .palette = palette, .scale = scale};
    *box = (im_rect){at(U(30), scale), at(U(16), scale), at(U(170), scale), at(U(48), scale)};
    for (int i = 0; i < WIDE * HIGH; i++) pixels[i] = 0x00F3F3F3u;
    im_button_draw(b, &s, *box, heap, now);
}
static ink content_ink(im_button *b, im_fixed scale) {
    im_button none = *b;
    im_rect box;
    ink k = {WIDE, HIGH, -1, -1};
    none.label = NULL; none.label_len = 0u; none.icon = IM_ICON_NONE;
    paint(&none, bare, scale, &box, 5000u);
    paint(b, shown, scale, &box, 5000u);
    for (int i = 0; i < WIDE * HIGH; i++) {
        if (shown[i] == bare[i]) continue;
        const int x = i % WIDE, y = i / WIDE;
        if (x < k.left) k.left = x;
        if (x > k.right) k.right = x;
        if (y < k.top) k.top = y;
        if (y > k.bottom) k.bottom = y;
    }
    return k;
}
static bool near(int a, int b, int by) { return a - b <= by && b - a <= by; }

/* The pixels of one colour in what was drawn last, left of a column and from it on. */
static void count(uint32_t color, int column, int *left, int *right) {
    *left = *right = 0;
    for (int i = 0; i < WIDE * HIGH; i++) {
        if ((shown[i] ^ color) & 0xFFFFFFu) continue;
        if (i % WIDE < column) ++*left; else ++*right;
    }
}

/* In a contrast theme the text stands on a plate of the window's colour, in the colour of text or of links, whatever the state. A
   symbol keeps the colour of the state, and what is disabled the one of disabled text. */
static void test_plate(void) {
    static const im_button_kind kinds[] = {IM_BUTTON_KIND_STANDARD, IM_BUTTON_KIND_REPEAT, IM_BUTTON_KIND_TOGGLE, IM_BUTTON_KIND_HYPERLINK};
    const uint32_t window = 0xFF102030u, text = 0xFFF0E0D0u, link = 0xFFF0F000u, high = 0xFF10E0F0u, gray = 0xFF30F030u;
    const im_palette before = palette;
    palette.theme = IM_CONTRAST;
    palette.slot[IM_SLOT_COLOR_WINDOW] = window;
    palette.slot[IM_SLOT_COLOR_WINDOW_TEXT] = text;
    palette.slot[IM_SLOT_COLOR_BUTTON_FACE] = 0xFF402040u;
    palette.slot[IM_SLOT_COLOR_BUTTON_TEXT] = 0xFFFFFFFFu;
    palette.slot[IM_SLOT_COLOR_HIGHLIGHT] = high;
    palette.slot[IM_SLOT_COLOR_HIGHLIGHT_TEXT] = 0xFF500050u;
    palette.slot[IM_SLOT_COLOR_HOTLIGHT] = link;
    palette.slot[IM_SLOT_COLOR_GRAY_TEXT] = palette.slot[IM_SLOT_COLOR_DISABLED_TEXT] = gray;
    for (int i = 0; i < 4; i++) {
        for (int state = 0; state < 4; state++) { /* at rest, hovered, pressed, disabled */
            im_rect box;
            int symbol, words, none;
            im_button *b = fresh(kinds[i]);
            CHECK(im_button_set_name(b, "Lift") && im_button_set_icon(b, IM_ICON_CARET_SOLID_LEFT) && im_button_set_label(b, &font, "HILL", 4u));
            im_button_set_reduced_motion(b, true, 0u);
            if (state == 3) im_button_set_enabled(b, false, 0u);
            else if (state) (void)mouse(b, MOVE, 50, 0u);
            if (state == 2) (void)mouse(b, DOWN, 50, 1u);
            paint(b, shown, U(2), &box, 5000u);
            const uint32_t own = state == 3 ? gray : i == 3 ? link : text;
            count(own, 180, &none, &words); /* the symbol ends left of the text, which begins about here */
            if (words < 60) { printf("kind %d, state %d: %d pixels in the colour of its text\n", i, state, words); bad++; }
            count(window, 180, &none, &words);
            if (words < 400) { printf("kind %d, state %d: %d pixels of the plate\n", i, state, words); bad++; }
            count(own, 180, &symbol, &none);
            if (state == 1 && i < 3 && symbol) { printf("kind %d: a symbol in the colour of text\n", i); bad++; }
            im_button_destroy(b);
        }
    }
    palette = before;
}

static void test_drawing(void) {
    static const im_fixed scales[] = {IM_ONE, IM_ONE * 5 / 4, IM_ONE * 3 / 2, IM_ONE * 2};
    im_tree tree;
    CHECK(has_font && im_tree_init(&tree, heap));
    im_node *node = im_tree_create_node(&tree, IM_ELEM_BUTTON, "button");
    if (!has_font || !node) return;
    tree.root = node;
    for (size_t i = 0; i < sizeof scales / sizeof *scales; i++) {
        const im_fixed scale = scales[i];
        const int middle_x = at(U(100), scale) / IM_ONE, middle_y = at(U(63) / 2, scale) / IM_ONE, half = at(U(8), scale) / IM_ONE;
        im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
        im_button_attach_node(b, node, NULL);
        CHECK(im_button_set_name(b, "Back") && im_button_set_icon(b, IM_ICON_CARET_SOLID_LEFT));
        /* A symbol alone stands within its 16 units in the middle, at every scale. */
        const ink alone = content_ink(b, scale);
        CHECK(alone.right > alone.left && alone.left >= middle_x - half - 1 && alone.right <= middle_x + half + 1);
        CHECK(near((alone.top + alone.bottom) / 2, middle_y, 1)); /* of the room within the padding */
        /* From right to left it is its own mirror image. */
        im_node_set_flow_direction(node, IM_FLOW_RTL);
        const ink other = content_ink(b, scale);
        CHECK(near(other.left - middle_x, middle_x - alone.right, 2) && near(other.right - middle_x, middle_x - alone.left, 2));
        CHECK(scale == IM_ONE || alone.left + alone.right != other.left + other.right);
        im_node_set_flow_direction(node, IM_FLOW_LTR);
        /* With a label the two stand in the middle together, the symbol first; from right to left it is last. */
        CHECK(im_button_set_label(b, &font, "Back", 4u));
        const ink both = content_ink(b, scale);
        im_button words = *b;
        words.icon = IM_ICON_NONE;
        const ink text = content_ink(&words, scale);
        const int moved = at(U(12), scale) / IM_ONE; /* half of the symbol and the gap */
        CHECK(near(both.right, text.right + moved, 2) && both.left < text.left - at(U(6), scale) / IM_ONE && both.left > text.left - moved - 2);
        im_node_set_flow_direction(node, IM_FLOW_RTL);
        const ink turned = content_ink(b, scale);
        CHECK(near(turned.left, text.left - moved, 2) && turned.right > text.right + at(U(4), scale) / IM_ONE);
        im_node_set_flow_direction(node, IM_FLOW_LTR);
        im_button_destroy(b);
    }
    /* A link at rest has the colour of links, and a line under it only where the program asks for one. */
    im_button *b = fresh(IM_BUTTON_KIND_HYPERLINK);
    CHECK(im_button_set_label(b, &font, "nurse", 5u));
    const ink without = content_ink(b, U(2));
    b->underline = true;
    const ink with = content_ink(b, U(2));
    int line = 0; /* the fullest row below the letters: the link of a dark theme is the only thing here with less red than blue */
    for (int y = without.bottom + 1; y <= with.bottom; y++) {
        int row = 0;
        for (int x = 0; x < WIDE; x++) {
            const uint32_t p = shown[y * WIDE + x];
            row += ((p >> 16) & 0xFFu) + 0x20u < (p & 0xFFu);
        }
        if (row > line) line = row;
    }
    CHECK(with.bottom > without.bottom && near(line, without.right - without.left, 6));
    /* The line has the font's own thickness, a third of a pixel at 100 %: a fainter pixel and not a whole one. */
    b->underline = false;
    const ink small = content_ink(b, U(1));
    int letters = 0, under = 0;
    for (int pass = 0; pass < 2; pass++) {
        if (pass) { b->underline = true; (void)content_ink(b, U(1)); }
        for (int y = pass ? small.bottom + 1 : small.top; y <= (pass ? small.bottom + 3 : small.bottom); y++)
            for (int x = small.left; x <= small.right; x++) {
                const uint32_t p = shown[y * WIDE + x];
                const int blue = (int)(p & 0xFFu) - (int)((p >> 16) & 0xFFu);
                int *most = pass ? &under : &letters;
                if (blue > *most) *most = blue;
            }
    }
    CHECK(under * 5 > letters && under * 2 < letters);
    im_button_destroy(b);
    /* The text is in the middle of the room within the padding, 5 units above and 6 below. Its letters stand on a line that is
       rounded to a pixel: 16 + 1 + 5 units, and the 15.1 of the part above that line. */
    b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_set_label(b, &font, "HILL", 4u));
    const int one_time = content_ink(b, IM_ONE).bottom, two_times = content_ink(b, U(2)).bottom;
    if (one_time != 36 || two_times != 73) { printf("the letters end at %d and %d\n", one_time, two_times); bad++; }
    im_button_destroy(b);
    test_plate();
    /* The fill goes over in time, and at once where motion is off. */
    for (int still = 0; still < 2; still++) {
        im_rect box;
        b = fresh(IM_BUTTON_KIND_TOGGLE);
        im_button_set_reduced_motion(b, still != 0, 0u);
        im_button_set_check(b, IM_BUTTON_ON, 1000u);
        paint(b, shown, IM_ONE, &box, 1001u);
        paint(b, bare, IM_ONE, &box, 5000u);
        const int middle = 32 * WIDE + 100;
        CHECK((shown[middle] == bare[middle]) == (still != 0));
        im_button_destroy(b);
    }
    im_tree_destroy(&tree);
}

/* Two buttons beside each other in a panel, behind the router of a window. */
static im_node *panel;
static int panel_left, panel_moves;
static uint32_t clock_ms;
static im_node *drop;
static bool to_buttons(im_routed_event *e, void *ctx) {
    (void)ctx;
    bool paint = false;
    if (e->current_target == panel) {
        panel_left += e->input.kind == IM_INPUT_POINTER_LEAVE;
        panel_moves += e->input.kind == MOVE;
        return false;
    }
    im_button *b = e->current_target == one.node ? &one : e->current_target == two.node ? &two : NULL;
    if (!b) return false;
    if (e->input.kind == IM_INPUT_POINTER_LEAVE && drop) { im_node *n = drop; drop = NULL; im_tree_destroy_subtree(n->owner_tree, n); }
    return im_button_handle_event(b, &e->input, b->node->absolute_rect, IM_ONE, NULL, clock_ms, &paint);
}
static void send(im_input_router *r, im_input_event_kind kind, im_pointer_device device, int x) {
    im_input_event e = {.kind = kind, .pointer_valid_mask = 0xFFu, .device = device, .pointer_id = 1u, .dev_x = U(x), .dev_y = U(20), .timestamp_ms = clock_ms};
    (void)im_input_route(r, &e);
}
static void go(im_input_router *r, im_pointer_device device, int x) { send(r, MOVE, device, x); }
static void test_from_one_to_another(void) {
    im_tree tree;
    im_input_router router;
    CHECK(im_tree_init(&tree, heap));
    im_node *root = tree.root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root"), *n[2];
    panel = im_tree_create_node(&tree, IM_ELEM_CANVAS, "panel");
    root->absolute_rect = (im_rect){0, 0, U(600), U(100)};
    panel->absolute_rect = (im_rect){0, 0, U(300), U(100)};
    CHECK(im_tree_append_child(&tree, root, panel) && im_input_router_init(&router, &tree, NULL, IM_ONE));
    im_input_router_set_handler(&router, to_buttons, NULL);
    im_button *b[2] = {&one, &two};
    for (int i = 0; i < 2; i++) {
        n[i] = im_tree_create_node(&tree, IM_ELEM_BUTTON, "button");
        n[i]->absolute_rect = (im_rect){U(10 + 120 * i), U(10), U(110 + 120 * i), U(42)};
        CHECK(im_tree_append_child(&tree, panel, n[i]));
        im_button_init_kind(b[i], IM_BUTTON_KIND_REPEAT, IM_BUTTON, &palette);
        im_button_set_click_mode(b[i], IM_CLICK_HOVER);
        im_button_attach_node(b[i], n[i], NULL);
    }
    one.on_click = two.on_click = clicked;
    said[0] = 0;
    panel_left = panel_moves = 0;
    clock_ms = 0u;
    go(&router, IM_DEVICE_MOUSE, 50);
    LOG("click");
    RUN(&one, 0u, 520u, "500");
    clock_ms = 521u;
    go(&router, IM_DEVICE_MOUSE, 170);
    LOG("click");
    CHECK(!one.pointer_over && two.pointer_over && im_button_visual_state(&one) == IM_REST);
    RUN(&one, 521u, 3000u, "");
    CHECK(!panel_left && panel_moves == 2); /* the pointer is still in the panel */
    go(&router, IM_DEVICE_MOUSE, 115);
    CHECK(!two.pointer_over && !panel_left);
    go(&router, IM_DEVICE_MOUSE, 50);
    go(&router, IM_DEVICE_TOUCH, 170); /* a finger does not take the mouse away */
    CHECK(one.pointer_over && router.hovered == n[0]);
    go(&router, IM_DEVICE_MOUSE, 500);
    CHECK(!one.pointer_over && panel_left == 1 && router.hovered == root);
    /* A finger or a pen that is gone leaves no button that repeats, and the next one clicks again. */
    said[0] = 0;
    for (int way = 0; way < 6; way++) {
        const im_pointer_device device = way < 3 ? IM_DEVICE_TOUCH : IM_DEVICE_PEN;
        clock_ms = 10000u * (uint32_t)(way + 1);
        if (device == IM_DEVICE_PEN) go(&router, device, 50); /* a pen is over it before it touches */
        send(&router, DOWN, device, 50);
        LOG("click");
        CHECK(one.pointer_over && im_button_visual_state(&one) == IM_PRESSED);
        RUN(&one, clock_ms, clock_ms + 520u, way == 0 ? "10500" : way == 1 ? "20500" : way == 2 ? "30500" : way == 3 ? "40500" : way == 4 ? "50500" : "60500");
        clock_ms += 520u;
        if (way % 3 == 0) send(&router, UP, device, 50);
        if (way % 3 == 1) send(&router, IM_INPUT_POINTER_CANCEL, device, 50);
        if (way % 3 == 2) { send(&router, MOVE, device, 500); send(&router, UP, device, 500); }
        if (way == 3) { CHECK(one.pointer_over); send(&router, IM_INPUT_POINTER_LEAVE, device, 50); } /* a pen that is up is still over it */
        CHECK(!one.pointer_over && !one.repeat_armed && im_button_visual_state(&one) == IM_REST);
        RUN(&one, clock_ms, clock_ms + 2000u, "");
    }
    /* What the pointer comes to is gone when the one that it left has heard of it. */
    go(&router, IM_DEVICE_MOUSE, 50);
    drop = n[1];
    go(&router, IM_DEVICE_MOUSE, 170);
    CHECK(!one.pointer_over && router.hovered == panel);
    two.node = NULL;
    im_button_destroy(&one);
    im_button_destroy(&two);
    im_input_router_destroy(&router);
    im_tree_destroy(&tree);
}

/* What does not fit is cut at the room within border and padding, 12 units from each side, and begins at its edge. */
static void test_too_wide(void) {
    static const char words[] = "Alle Einstellungen dieses Fensters zuruecksetzen und danach neu beginnen";
    if (!has_font) return;
    im_tree tree;
    CHECK(im_tree_init(&tree, heap));
    tree.root = im_tree_create_node(&tree, IM_ELEM_BUTTON, "button");
    for (int way = 0; way < 16; way++) {
        const im_fixed scale = (way & 8) ? 2 * IM_ONE : IM_ONE;
        const bool rtl = (way & 1) != 0, icon = (way & 2) != 0, text = way % 8 != 7;
        im_button *b = fresh((way & 4) ? IM_BUTTON_KIND_HYPERLINK : IM_BUTTON_KIND_STANDARD);
        im_rect box;
        im_node_set_flow_direction(tree.root, rtl ? IM_FLOW_RTL : IM_FLOW_LTR);
        im_button_attach_node(b, tree.root, NULL);
        b->underline = true;
        paint(b, bare, scale, &box, 0u);
        CHECK(im_button_set_label(b, &font, words, text ? sizeof words - 1u : 3u) && im_button_set_icon(b, icon ? IM_ICON_DELETE : IM_ICON_NONE));
        paint(b, shown, scale, &box, 0u);
        const int left = (box.left >> 16) + (12 * scale >> 16), right = (box.right >> 16) - (12 * scale >> 16);
        int first = WIDE, last = -1;
        for (int i = 0; i < WIDE * HIGH; i++) {
            if (shown[i] == bare[i]) continue;
            if (i % WIDE < first) first = i % WIDE;
            if (i % WIDE > last) last = i % WIDE;
        }
        CHECK(first >= left && last < right);
        if (text) CHECK(first <= left + 3 * (scale >> 16) && last >= right - 6 * (scale >> 16)); /* it fills the room */
        /* No memory for the cut: no content, and nothing beside the button. */
        room = 0;
        paint(b, shown, scale, &box, 0u);
        room = -1;
        if (text) CHECK(!memcmp(shown, bare, sizeof shown));
        im_button_destroy(b);
    }
    im_tree_destroy(&tree);
}

/* What a listener of the peers may do to a button and its command, each on memory of its own. */
static im_command *heard_command;
static void end_from_text(im_peer_tree *t, const im_peer_event *e, void *ctx) {
    (void)t; (void)ctx;
    if (e->kind != IM_PEER_EVENT_PROPERTY_CHANGED || e->property != IM_PEER_PROP_NAME || !heard_command) return;
    im_command *c = heard_command;
    heard_command = NULL;
    im_command_destroy(c);
    free(c);
    say("ended");
}
static void end_from_child(im_peer_tree *t, const im_peer_event *e, void *ctx) {
    (void)t;
    if (e->kind == IM_PEER_EVENT_STRUCTURE_CHILD_ADDED) end_it((im_button *)ctx, NULL);
}
static void test_listeners(void) {
    im_peer_tree peers, others;
    im_peer_id root, id = IM_PEER_NONE;
    im_peer_info info;
    uint64_t listener = 0u;
    const im_peer_desc window = {.role = IM_ROLE_WINDOW, .explicit_name = "window"};
    CHECK(im_peer_tree_init(&peers, heap) == IM_PEER_OK && im_peer_tree_init(&others, heap) == IM_PEER_OK);
    CHECK(im_peer_create(&peers, IM_PEER_NONE, &window, &root) == IM_PEER_OK);

    /* A text of no length is not read. */
    im_button *b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_set_label(b, NULL, "before", 6u) && im_button_create_peer(b, &peers, root, &id) == IM_PEER_OK);
    char name[16];
    size_t length = 9u;
    char *open_end = malloc(1u);
    *open_end = 'A';
    CHECK(im_button_set_label(b, NULL, open_end, 0u) && im_peer_compute_name(&peers, id, name, sizeof name, &length) == IM_PEER_OK && !length);
    free(open_end);

    /* The command ends as its text is told. */
    heard_command = malloc(sizeof *heard_command);
    im_command_init(heard_command, heap);
    CHECK(im_command_set_label(heard_command, "Go") && im_command_set_description(heard_command, "Why") && im_button_set_label(b, NULL, NULL, 0u));
    CHECK(im_peer_add_listener(&peers, end_from_text, NULL, &listener) == IM_PEER_OK && im_button_set_command(b, heard_command, NULL, 0u));
    CHECK(!b->command && !im_button_is_enabled(b) && im_peer_get_info(&peers, id, &info) == IM_PEER_OK && !info.help_text[0]);
    LOG("ended");
    CHECK(im_peer_remove_listener(&peers, listener) == IM_PEER_OK);
    im_button_destroy(b);

    /* The button ends as its peer is told, and no peer stays: the first one, and one in another tree. */
    for (int way = 0; way < 2; way++) {
        b = malloc(sizeof *b);
        im_button_init_kind(b, IM_BUTTON_KIND_STANDARD, IM_BUTTON, &palette);
        if (way) CHECK(im_button_create_peer(b, &others, IM_PEER_NONE, &id) == IM_PEER_OK);
        CHECK(im_peer_add_listener(&peers, end_from_child, b, &listener) == IM_PEER_OK);
        CHECK(im_button_create_peer(b, &peers, root, &id) == IM_PEER_ERR_REMOVED && id == IM_PEER_NONE);
        LOG("gone");
        CHECK(im_peer_get_info(&peers, root, &info) == IM_PEER_OK && !info.child_count && !others.live_count);
        CHECK(im_peer_remove_listener(&peers, listener) == IM_PEER_OK);
    }

    /* A peer that cannot be had leaves the one before at work. */
    b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_create_peer(b, &others, IM_PEER_NONE, &id) == IM_PEER_OK);
    im_peer_id none;
    CHECK(im_button_create_peer(b, &peers, (im_peer_id)12345u, &none) != IM_PEER_OK && im_peer_invoke(&others, id) == IM_PEER_OK);
    LOG("click");

    /* A command that is checkable no more takes its check along. */
    im_command c;
    im_command_init(&c, heap);
    im_command_set_checkable(&c, true);
    im_command_set_checked(&c, true);
    im_button_destroy(b);
    b = fresh(IM_BUTTON_KIND_TOGGLE);
    im_peer_toggle_state state;
    CHECK(im_button_create_peer(b, &others, IM_PEER_NONE, &id) == IM_PEER_OK && im_button_set_command(b, &c, NULL, 0u) && b->check == IM_BUTTON_ON);
    im_command_set_checkable(&c, false);
    CHECK(b->check == IM_BUTTON_OFF && !c.checked && im_peer_get_toggle_state(&others, id, &state) == IM_PEER_OK && state == IM_TOGGLE_STATE_OFF);
    im_button_destroy(b);
    im_command_destroy(&c);
    im_peer_tree_destroy(&peers);
    im_peer_tree_destroy(&others);
}

/* A button takes a kind or a state before and after it has a node and a peer. */
static void end_from_peer(im_peer_tree *t, const im_peer_event *e, void *ctx) {
    (void)t;
    if (e->kind == IM_PEER_EVENT_PROPERTY_CHANGED && e->property == IM_PEER_PROP_IS_ENABLED) end_it((im_button *)ctx, NULL);
}
static void test_order(void) {
    im_button *b = fresh((im_button_kind)5);
    im_peer_tree peers;
    im_peer_id id;
    im_peer_info info;
    CHECK(im_peer_tree_init(&peers, heap) == IM_PEER_OK);
    CHECK(b->kind == IM_BUTTON_KIND_STANDARD && im_button_create_peer(b, &peers, IM_PEER_NONE, &id) == IM_PEER_OK);
    im_button_set_repeat(b, true, 0u, 0u);
    CHECK(im_peer_get_info(&peers, id, &info) == IM_PEER_OK && !strcmp(info.class_name, "RepeatButton") && !strcmp(info.inventory_id, "controls:RepeatButton"));
    im_button_set_repeat(b, false, 0u, 0u);
    CHECK(im_peer_get_info(&peers, id, &info) == IM_PEER_OK && !strcmp(info.class_name, "Button") && !strcmp(info.inventory_id, "controls:Button"));
    im_button_destroy(b);
    b = fresh(IM_BUTTON_KIND_TOGGLE);
    CHECK(im_button_create_peer(b, &peers, IM_PEER_NONE, &id) == IM_PEER_OK);
    im_button_set_repeat(b, true, 0u, 0u);
    CHECK(im_peer_get_info(&peers, id, &info) == IM_PEER_OK && info.pattern_mask == IM_PAT_INVOKE && im_peer_invoke(&peers, id) == IM_PEER_OK);
    LOG("click");
    im_button_destroy(b);

    /* A button that takes another template under the pointer keeps the look of one under the pointer. */
    im_button_init_kind(&two, IM_BUTTON_KIND_REPEAT, IM_BUTTON, &palette);
    b = fresh(IM_BUTTON_KIND_STANDARD);
    uint32_t rest = im_engine_states_sample_color(&two.sm, "ContentPresenter", "Background", 9000u, 1u);
    CHECK(im_button_set_hover(&two, true, 0u) && im_button_set_hover(b, true, 0u));
    im_button_set_repeat(b, true, 0u, 0u);
    uint32_t over = im_engine_states_sample_color(&two.sm, "ContentPresenter", "Background", 9000u, 1u);
    CHECK(over != rest && im_engine_states_sample_color(&b->sm, "ContentPresenter", "Background", 9000u, 1u) == over);
    im_button_destroy(b);
    im_button_destroy(&two);

    im_command c;
    im_command_init(&c, heap);
    im_command_set_enabled(&c, false);
    im_tree tree;
    CHECK(im_tree_init(&tree, heap));
    tree.root = im_tree_create_node(&tree, IM_ELEM_BUTTON, "button");
    b = fresh(IM_BUTTON_KIND_STANDARD);
    CHECK(im_button_set_command(b, &c, NULL, 0u));
    im_button_attach_node(b, tree.root, NULL);
    CHECK(!tree.root->is_enabled);
    im_command_set_enabled(&c, true);
    CHECK(tree.root->is_enabled);
    im_command_set_enabled(&c, false);
    im_button_destroy(b);
    im_tree_destroy(&tree);

    b = malloc(sizeof *b);
    im_button_init_kind(b, IM_BUTTON_KIND_STANDARD, IM_BUTTON, &palette);
    uint64_t listener = 0u;
    CHECK(im_button_create_peer(b, &peers, IM_PEER_NONE, &id) == IM_PEER_OK && im_peer_add_listener(&peers, end_from_peer, b, &listener) == IM_PEER_OK);
    said[0] = 0;
    CHECK(im_button_set_command(b, &c, NULL, 0u));
    LOG("gone");
    im_command_destroy(&c);
    im_peer_tree_destroy(&peers);
}

int main(int argc, char **argv) {
    static uint8_t bytes[4 << 20];
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    if (file) {
        has_font = im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file));
        fclose(file);
    }
    im_appearance look;
    im_appearance_defaults(&look);
    palette = look.palette;
    test_keys();
    test_pointer_touch_and_pen();
    test_repeat();
    test_toggle();
    test_hyperlink();
    test_label();
    test_command();
    test_scope();
    test_peers();
    test_callbacks();
    test_drawing();
    test_too_wide();
    test_from_one_to_another();
    test_listeners();
    test_order();
    if (!bad) puts("button kinds: ok");
    return bad != 0;
}
