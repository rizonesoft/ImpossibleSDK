/* The check box on the kit's engine: its states, its mark on its way, the room it needs, the boxes that belong together, keys, command, peer
   and what a callback may do. Given a letter it runs that part alone. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ui/check_mark.h"
#include "ui/command.h"
#include "ui/controls/check_box.h"
#include "ui/input.h"
#include "ui/tree.h"

#define U(n) ((im_fixed)((n) * IM_ONE))
#define PLACE ((im_rect){U(10), U(10), U(170), U(42)})
#define OFF  IM_BUTTON_OFF
#define ON   IM_BUTTON_ON
#define HALF IM_BUTTON_INDETERMINATE

static int bad;
static void check(int ok, const char *what, int line) {
    if (ok) return;
    printf("line %d: %s\n", line, what);
    bad++;
}
#define CHECK(x) check(!!(x), #x, __LINE__)
#define LOG(want) do { if (strcmp(said, want)) { printf("line %d: \"%s\" instead of \"%s\"\n", __LINE__, said, want); bad++; } said[0] = 0; } while (0)

static im_palette palette;
static im_font font;
static im_check_box one, kids[4], top;
static char said[4000];
static int room = -1; /* how many allocations are left; -1 for no end */

static void say(const char *word) {
    if (said[0]) strcat(said, " ");
    strcat(said, word);
}
static void *take(void *ctx, size_t n) { (void)ctx; if (!room) return NULL; if (room > 0) room--; return malloc(n); }
static void give(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }
static void *grow(void *ctx, void *p, size_t old, size_t n) { (void)ctx; (void)old; if (!room) return NULL; if (room > 0) room--; return realloc(p, n); }
static const im_allocator heap = {.alloc = take, .realloc = grow, .free = give};

static const char *const state_words[] = {"off", "on", "half"};
static void clicked(im_button *b, void *ctx) { (void)b; (void)ctx; say("click"); }
static void checked(im_button *b, im_button_check now, void *ctx) {
    CHECK(b->check == now);
    if (ctx) say(ctx);
    say(state_words[now]);
}
static im_check_box *fresh(void) {
    im_check_box_init(&one, &palette);
    one.button.on_click = clicked;
    one.button.on_checked = checked;
    said[0] = 0;
    return &one;
}
static bool point(im_check_box *b, im_input_event_kind kind, im_pointer_device device, double x, double y, uint32_t now) {
    im_input_event e = {.kind = kind, .device = device, .pointer_id = 7u, .dev_x = U(x), .dev_y = U(y), .timestamp_ms = now};
    return im_check_box_handle_event(b, &e, PLACE, IM_ONE, NULL, now, NULL);
}
static bool key(im_check_box *b, im_input_event_kind kind, uint32_t vk, uint32_t now) {
    im_input_event e = {.kind = kind, .key = vk, .timestamp_ms = now};
    return im_check_box_handle_event(b, &e, PLACE, IM_ONE, NULL, now, NULL);
}
#define DOWN IM_INPUT_POINTER_DOWN
#define UP   IM_INPUT_POINTER_UP
#define MOVE IM_INPUT_POINTER_MOVE
static void press(im_check_box *b, uint32_t now) {
    (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, now);
    (void)point(b, UP, IM_DEVICE_MOUSE, 50, 20, now);
}

/* ---- Pictures ---- */

enum { WIDE = 620, HIGH = 420 };
static uint32_t pixels[WIDE * HIGH], other[WIDE * HIGH];
#define GROUND 0xFF203040u
static im_surface canvas(uint32_t *to, im_fixed scale) {
    for (size_t i = 0; i < WIDE * HIGH; i++) to[i] = GROUND;
    return (im_surface){.pixels = to, .width = WIDE, .height = HIGH, .stride = WIDE, .scale = scale, .palette = palette};
}
static im_rect at_scale(im_rect r, im_fixed scale) {
    return (im_rect){(im_fixed)((int64_t)r.left * scale / IM_ONE), (im_fixed)((int64_t)r.top * scale / IM_ONE),
                     (im_fixed)((int64_t)r.right * scale / IM_ONE), (im_fixed)((int64_t)r.bottom * scale / IM_ONE)};
}
static bool draw(im_check_box *b, uint32_t *to, im_rect place, im_fixed scale, uint32_t now) {
    im_surface s = canvas(to, scale);
    return im_check_box_draw(b, &s, at_scale(place, scale), heap, now);
}
typedef struct ink { int left, top, right, bottom; } ink;
static ink ink_in(const uint32_t *of, int left, int top, int right, int bottom) {
    ink k = {WIDE, HIGH, -1, -1};
    for (int y = top; y < bottom; y++)
        for (int x = left; x < right; x++)
            if (of[y * WIDE + x] != GROUND) {
                if (x < k.left) k.left = x;
                if (x > k.right) k.right = x;
                if (y < k.top) k.top = y;
                if (y > k.bottom) k.bottom = y;
            }
    return k;
}

/* The box alone, in each state of a pointer, is that of im_draw_check_box; the mixed one has a mark of its own. */
static void test_states(void) {
    static const im_fixed scales[] = {IM_ONE, IM_ONE * 3 / 2, IM_ONE * 2, IM_ONE * 3};
    static const char *const names[3][4] = {{"UncheckedNormal", "UncheckedPointerOver", "UncheckedPressed", "UncheckedDisabled"},
                                            {"CheckedNormal", "CheckedPointerOver", "CheckedPressed", "CheckedDisabled"},
                                            {"IndeterminateNormal", "IndeterminatePointerOver", "IndeterminatePressed", "IndeterminateDisabled"}};
    const im_palette before = palette;
    CHECK(!strcmp(im_template_check_box(), IM_CHECK_BOX_TEMPLATE_KEY) && !strcmp(im_template_check_box(), im_templates[IM_TEMPLATE_CHECK_BOX].key));
    im_check_box *still = fresh();
    CHECK(im_check_box_activate(still, 0u) && im_check_box_check(still) == IM_BUTTON_ON);
    LOG("on click");
    im_button_set_enabled(&still->button, false, 0u);
    CHECK(!im_check_box_activate(still, 0u) && !im_check_box_activate(NULL, 0u) && im_check_box_check(still) == IM_BUTTON_ON);
    LOG("");
    im_check_box_destroy(still);
    for (int theme = IM_LIGHT; theme <= IM_CONTRAST; theme++) {
        palette.theme = theme;
        for (int state = 0; state < 4; state++) for (int now = 0; now < 3; now++) for (size_t i = 0; i < 4; i++) {
            im_check_box *b = fresh();
            im_check_box_set_check(b, (im_button_check)now, 0u);
            if (state == IM_HOVER) (void)point(b, MOVE, IM_DEVICE_MOUSE, 50, 20, 1u);
            if (state == IM_PRESSED) (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, 1u);
            if (state == IM_DISABLED) im_button_set_enabled(&b->button, false, 1u);
            CHECK(!strcmp(b->button.shown_state, names[now][state]));
            CHECK(draw(b, pixels, PLACE, scales[i], 1u));
            CHECK(draw(b, pixels, PLACE, scales[i], 5000u));
            im_surface s = canvas(other, scales[i]);
            CHECK(im_draw_check_box(&s, at_scale(PLACE, scales[i]), (im_button_state)state, now != OFF, false, heap));
            const bool same = !memcmp(pixels, other, sizeof pixels);
            if (same != (now != HALF)) { printf("theme %d, %s at %d: %s\n", theme, names[now][state], (int)(scales[i] * 100 / IM_ONE), same ? "a tick" : "another box"); bad++; }
            im_check_box_destroy(b);
        }
    }
    palette = before;
}

/* The fill ends in the middle of the line of the box, as that of WinUI's Rectangle does, and the mark of a mixed box has whole pixels. The
   places of the mark are those of WinUI's pictures of 2026-12-27, but for one pixel at its left end at 300 %, which WinUI leaves out. */
static void test_square_and_mixed(void) {
    for (int by = 1; by <= 3; by++) {
        const int side = 20 * by, middle = side / 2;
        im_surface s = canvas(pixels, U(by));
        im_check_square_draw(&s, (im_rect){0, 0, U(side), U(side)}, U(4 * by), U(by), 0xFF00FF00u, 0x80FF0000u);
        const uint32_t outer = pixels[middle], fill = pixels[middle * WIDE + middle];
        CHECK((fill & 0xFFFFFFu) == 0x00FF00u);
        if (by == 1) CHECK((outer >> 8 & 255u) > 0x30u && (outer >> 8 & 255u) < 0x80u); /* half of the fill is under the only pixel */
        if (by == 2) CHECK((outer >> 8 & 255u) < 0x30u && (pixels[WIDE + middle] >> 8 & 255u) > 0x70u);
        if (by == 3) CHECK((outer >> 8 & 255u) < 0x30u && (pixels[2 * WIDE + middle] >> 8 & 255u) > 0x70u);
    }
    static const struct { int side; ink at; } marks[] = {{20, {6, 9, 13, 10}}, {30, {9, 14, 20, 15}}, {40, {12, 19, 27, 20}}, {60, {17, 28, 42, 31}}};
    for (size_t i = 0; i < sizeof marks / sizeof *marks; i++) {
        im_surface s = canvas(pixels, IM_ONE);
        CHECK(im_check_mark_draw(&s, heap, (im_rect){0, 0, U(marks[i].side), U(marks[i].side)}, (im_check_mark){0, IM_ONE, true}, 0xFFFFFFFFu));
        const ink k = ink_in(pixels, 0, 0, WIDE, HIGH), want = marks[i].at;
        if (k.left != want.left || k.top != want.top || k.right != want.right || k.bottom != want.bottom) {
            printf("the mixed mark of %d: %d %d %d %d\n", marks[i].side, k.left, k.top, k.right, k.bottom);
            bad++;
        }
        for (size_t n = 0; n < WIDE * HIGH; n++) if (pixels[n] != GROUND && (pixels[n] & 0xFFFFFFu) != 0xFFFFFFu) { CHECK(!"a smooth pixel"); break; }
    }
}

/* ---- The mark on its way ---- */

static double bezier(double t) { /* cubic-bezier(0.55, 0, 0, 1) */
    double low = 0, high = 1;
    for (int i = 0; i < 60; i++) {
        const double u = (low + high) / 2, x = 3 * (1 - u) * (1 - u) * u * 0.55 + u * u * u;
        if (x < t) low = u; else high = u;
    }
    return 3 * (1 - low) * low * low + low * low * low;
}
/* That the picture at a moment is the settled one of the same state with this piece of a mark in it. */
static void seen(im_check_box *b, uint32_t now, double from, double to, bool mixed, int line) {
    im_check_box still = *b;
    still.button.peer_tree = NULL;
    CHECK(draw(b, pixels, PLACE, U(3), now));
    still.button.reduced_motion = true;
    still.button.check = OFF;
    still.mark = (im_check_box_mark){.drawn = true};
    CHECK(draw(&still, other, PLACE, U(3), now));
    im_surface s = {.pixels = other, .width = WIDE, .height = HIGH, .stride = WIDE, .scale = U(3), .palette = palette};
    const im_rect box = {U(30), U(48), U(90), U(108)};
    const uint32_t color = im_engine_states_sample_color(&b->button.sm, "CheckGlyph", "Foreground", now, 0u);
    CHECK(im_check_mark_draw(&s, heap, box, (im_check_mark){(im_fixed)(from * IM_ONE), (im_fixed)(to * IM_ONE), mixed}, color));
    int far = 0;
    for (size_t i = 0; i < WIDE * HIGH; i++)
        for (int c = 0; c < 24; c += 8) {
            const int d = abs((int)(pixels[i] >> c & 255u) - (int)(other[i] >> c & 255u));
            if (d > far) far = d;
        }
    if (far > 6) { printf("line %d: at %u the mark is not from %.3f to %.3f (%d apart)\n", line, now, from, to, far); bad++; }
}
#define SEEN(b, now, from, to, mixed) seen(b, now, from, to, mixed, __LINE__)

/* The state and the place of the pointer, as a program brings them about. */
static void put(im_check_box *b, int check_now, int state, uint32_t now) {
    const bool over = state != IM_REST;
    b->button.pointer_over = !over; /* so that the one call that follows shows all of it */
    b->button.pressed = b->button.pointer_pressed = state == IM_PRESSED;
    b->button.check = (im_button_check)check_now;
    (void)im_button_set_hover(&b->button, over, now);
}

static void test_steps(void) {
    /* AnimatedAcceptVisualSource's 18 pairs of markers, times 160 frames of 1/60 s: from, to, frames. */
    static const struct { int was, at, is, to; int frames; } steps[] = {
        {1, 0, 0, 0, 4}, {1, 0, 1, 1, 4}, {1, 0, 1, 2, 4}, {0, 0, 1, 0, 19}, {0, 0, 0, 1, 4}, {0, 0, 0, 2, 4},
        {1, 1, 0, 1, 4}, {1, 1, 1, 0, 4}, {1, 1, 1, 2, 4}, {0, 1, 1, 1, 19}, {0, 1, 0, 0, 4}, {0, 1, 0, 2, 4},
        {1, 2, 0, 2, 4}, {1, 2, 0, 1, 4}, {1, 2, 0, 0, 4}, {0, 2, 1, 2, 9}, {0, 2, 1, 1, 19}, {0, 2, 1, 0, 19}};
    int moving = 0;
    for (int was = 0; was < 3; was++) for (int at = 0; at < 3; at++) for (int is = 0; is < 3; is++) for (int to = 0; to < 3; to++) {
        if (was == is && at == to) continue;
        im_check_box *b = fresh();
        put(b, was, at, 0u);
        CHECK(draw(b, pixels, PLACE, U(3), 0u) && !b->mark.moves);
        put(b, is, to, 990u);
        CHECK(draw(b, pixels, PLACE, U(3), 1000u)); /* a step begins with the picture after the change */
        int frames = 0;
        for (size_t i = 0; i < sizeof steps / sizeof *steps; i++)
            if (steps[i].was == was && steps[i].at == at && steps[i].is == is && steps[i].to == to) frames = steps[i].frames;
        const uint32_t end = 1000u + (uint32_t)frames * 1000u / 60u;
        if (b->mark.moves != (frames != 0)) { printf("from %d%d to %d%d: %s\n", was, at, is, to, frames ? "a cut" : "a step"); bad++; }
        moving += b->mark.moves;
        uint32_t delay = 0u;
        if (frames) {
            CHECK(draw(b, pixels, PLACE, U(3), end - 1u) && b->mark.moves);
            CHECK(im_check_box_next_delay_ms(b, end - 1u, &delay) == (was != is) && delay <= 16u); /* the same mark at both ends asks for nothing */
            CHECK(draw(b, pixels, PLACE, U(3), end) && !b->mark.moves);
        }
        CHECK(!im_check_box_next_delay_ms(b, end + 1000u, &delay)); /* and then it asks for no picture */
        im_check_box_destroy(b);
    }
    CHECK(moving == 18);
    /* What is seen on the way: ten moments, by the frame of WinUI's drawing. */
    static const struct { int was, at, is, to; double frame; } moments[] = {
        {0, 0, 1, 0, 3}, {0, 0, 1, 0, 6}, {0, 0, 1, 0, 9}, {0, 0, 1, 0, 12}, {0, 0, 1, 0, 18}, {0, 2, 1, 2, 3}, {0, 2, 1, 2, 6}, {1, 0, 0, 0, 0.9}, {1, 0, 0, 0, 2.1}, {1, 0, 0, 0, 3}};
    for (size_t i = 0; i < sizeof moments / sizeof *moments; i++) {
        im_check_box *b = fresh();
        put(b, moments[i].was, moments[i].at, 0u);
        CHECK(draw(b, pixels, PLACE, U(3), 0u));
        put(b, moments[i].is, moments[i].to, 1000u);
        CHECK(draw(b, pixels, PLACE, U(3), 1000u));
        const uint32_t ms = (uint32_t)(moments[i].frame * 1000 / 60);
        const double gone = ms * 0.06 + 0.05;
        if (moments[i].is) SEEN(b, 1000u + ms, 0, bezier(gone / (moments[i].at == 2 ? 9 : 19)), false);
        else SEEN(b, 1000u + ms, gone / 4, 1, false);
        im_check_box_destroy(b);
    }
}

/* A change, and the picture that comes after it. */
static void set(im_check_box *b, int to, uint32_t now) {
    im_check_box_set_check(b, (im_button_check)to, now);
    CHECK(draw(b, pixels, PLACE, U(3), now));
}

static void test_waiting(void) {
    /* A box that begins on or mixed shows it at once, also when it is set before the first picture. */
    for (int now = ON; now <= HALF; now++) {
        im_check_box *b = fresh();
        im_check_box_set_check(b, (im_button_check)now, 0u);
        SEEN(b, 0u, 0, 1, now == HALF);
        uint32_t delay;
        CHECK(!im_check_box_next_delay_ms(b, 0u, &delay));
        im_check_box_destroy(b);
    }
    /* A change on the way waits for the end of the step. */
    im_check_box *b = fresh();
    CHECK(draw(b, pixels, PLACE, U(3), 0u));
    set(b, ON, 1000u);
    set(b, OFF, 1100u);
    CHECK(b->mark.moves && b->mark.waiting == 1);
    SEEN(b, 1100u, 0, bezier(6.05 / 19), false);
    SEEN(b, 1316u + 33u, (33 * 0.06 + 0.05) / 4, 1, false);
    SEEN(b, 1316u + 66u, 0, 0, false);
    CHECK(!b->mark.moves && !b->mark.waiting);
    im_check_box_destroy(b);
    /* Six in a row: four wait, and one more ends the step that is seen at once and begins the next (AnimatedIcon's queue). */
    b = fresh();
    CHECK(draw(b, pixels, PLACE, U(3), 0u));
    for (uint32_t i = 0; i < 6u; i++) set(b, i % 2u ? OFF : ON, 2000u + i);
    CHECK(b->mark.waiting == 4 && b->mark.moves && b->mark.from / 3 == ON && b->mark.to / 3 == OFF && b->mark.began_ms == 2005u);
    CHECK(draw(b, pixels, PLACE, U(3), 2005u + 66u + 316u + 66u + 1u) && b->mark.waiting == 1 && b->mark.to / 3 == ON);
    CHECK(draw(b, pixels, PLACE, U(3), 9000u) && !b->mark.moves && !b->mark.waiting && b->mark.to / 3 == OFF);
    /* A user who wants less motion sees the last state at once, and what waited is gone. */
    set(b, ON, 10000u);
    set(b, OFF, 10001u);
    set(b, HALF, 10002u);
    im_button_set_reduced_motion(&b->button, true, 10010u);
    uint32_t delay;
    CHECK(!im_check_box_next_delay_ms(b, 10010u, &delay));
    SEEN(b, 10010u, 0, 1, true);
    CHECK(!b->mark.waiting);
    im_check_box_set_check(b, ON, 10020u);
    SEEN(b, 10020u, 0, 1, false);
    im_check_box_destroy(b);
    /* Disabled on the way: it goes to its end and then rests. */
    b = fresh();
    CHECK(draw(b, pixels, PLACE, U(3), 0u));
    set(b, ON, 1000u);
    im_button_set_enabled(&b->button, false, 1050u);
    CHECK(im_check_box_next_delay_ms(b, 1100u, &delay));
    CHECK(!im_check_box_next_delay_ms(b, 2000u, &delay));
    SEEN(b, 2000u, 0, 1, false);
    im_check_box_destroy(b);
    CHECK(!im_check_box_next_delay_ms(b, 2000u, &delay));
    /* Destroyed on the way, and with something in line, it asks for nothing any more. */
    for (int more = 0; more < 3; more++) {
        b = fresh();
        CHECK(draw(b, pixels, PLACE, U(3), 0u));
        set(b, ON, 1000u);
        if (more) im_check_box_set_check(b, OFF, 1010u);
        if (more == 2) CHECK(draw(b, pixels, PLACE, U(3), 1010u));
        CHECK(im_check_box_next_delay_ms(b, 1020u, &delay));
        im_check_box_destroy(b);
        CHECK(!im_check_box_next_delay_ms(b, 1020u, &delay));
    }
    /* Between two pictures only the last state counts: on and off again is nothing, and a press that turns the box on is one step from the
       pressed box to the one that is on, not two (AnimatedIcon waits for the next layout). */
    b = fresh();
    CHECK(draw(b, pixels, PLACE, U(3), 0u));
    im_check_box_set_check(b, ON, 1000u);
    im_check_box_set_check(b, OFF, 1001u);
    CHECK(!im_check_box_next_delay_ms(b, 1002u, &delay) && draw(b, pixels, PLACE, U(3), 1002u) && !b->mark.moves);
    for (int finger = 0; finger < 2; finger++) {
        const int device = finger ? IM_DEVICE_TOUCH : IM_DEVICE_MOUSE;
        const uint32_t at = finger ? 6000u : 2000u;
        im_check_box_set_check(b, OFF, at);
        (void)point(b, IM_INPUT_POINTER_LEAVE, device, 300, 20, at);
        CHECK(draw(b, pixels, PLACE, U(3), at) && draw(b, pixels, PLACE, U(3), at + 900u));
        (void)point(b, DOWN, device, 50, 20, at + 1000u);
        CHECK(draw(b, pixels, PLACE, U(3), at + 1000u) && draw(b, pixels, PLACE, U(3), at + 1200u) && b->mark.to == 2 && !b->mark.moves);
        CHECK(!im_check_box_next_delay_ms(b, at + 1200u, &delay));
        (void)point(b, UP, device, 50, 20, at + 1300u);
        CHECK(draw(b, pixels, PLACE, U(3), at + 1310u) && b->mark.moves && !b->mark.waiting && b->mark.from == 2 && b->mark.to == (finger ? 3 : 4));
        SEEN(b, at + 1310u + 150u, 0, bezier(9.05 / 19), false);
    }
    im_check_box_destroy(b);
    /* A command and a screen reader have no clock: the step begins with the picture all the same. */
    im_command c;
    im_peer_tree tree;
    im_peer_id id = IM_PEER_NONE;
    im_command_init(&c, heap);
    im_command_set_checkable(&c, true);
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK);
    b = fresh();
    CHECK(im_button_set_command(&b->button, &c, NULL, 0u) && im_check_box_create_peer(b, &tree, IM_PEER_NONE, &id) == IM_PEER_OK && draw(b, pixels, PLACE, U(3), 50000u));
    for (int by_peer = 0; by_peer < 2; by_peer++) {
        const uint32_t at = by_peer ? 70000u : 60000u;
        if (by_peer) CHECK(im_peer_toggle(&tree, id) == IM_PEER_OK && im_peer_toggle(&tree, id) == IM_PEER_OK && im_peer_toggle(&tree, id) == IM_PEER_OK);
        else im_command_set_checked(&c, true);
        CHECK(im_check_box_next_delay_ms(b, at, &delay) && delay <= 16u && draw(b, pixels, PLACE, U(3), at));
        if (by_peer) SEEN(b, at + 33u, (33 * 0.06 + 0.05) / 4, 1, false);
        else SEEN(b, at + 150u, 0, bezier(9.05 / 19), false);
    }
    im_check_box_destroy(b);
    im_command_destroy(&c);
    im_peer_tree_destroy(&tree);
    /* What waits behind a step that shows nothing is asked for when that ends, not at each picture before. */
    b = fresh();
    CHECK(draw(b, pixels, PLACE, U(3), 0u));
    (void)point(b, MOVE, IM_DEVICE_MOUSE, 50, 20, 1000u);
    CHECK(draw(b, pixels, PLACE, U(3), 1000u) && b->mark.moves && !im_check_box_next_delay_ms(b, 1001u, &delay));
    set(b, ON, 1010u);
    CHECK(b->mark.waiting == 1 && im_check_box_next_delay_ms(b, 1020u, &delay) && delay == 46u);
    CHECK(draw(b, pixels, PLACE, U(3), 1066u) && b->mark.moves && !b->mark.waiting && im_check_box_next_delay_ms(b, 1066u, &delay) && delay == 16u);
    im_check_box_destroy(b);
}

/* ---- Room ---- */

static void test_room(void) {
    static const im_fixed scales[] = {IM_ONE, IM_ONE * 3 / 2, IM_ONE * 2, IM_ONE * 3};
    static const char several[] = "Send a copy of each report to the people who asked for it";
    im_check_box *b = fresh();
    im_fixed wide = 0, high = 0, compact_w, compact_h;
    CHECK(im_check_box_measure(b, heap, 0, IM_ONE, &wide, &high) && wide == U(120) && high == U(32));
    CHECK(im_check_box_set_label(b, &font, "Spelling", 8u) && im_check_box_measure(b, heap, 0, IM_ONE, &wide, &high) && wide == U(120) && high == U(32));
    CHECK(im_check_box_set_label(b, &font, several, sizeof several - 1u));
    CHECK(im_check_box_measure(b, heap, 0, IM_ONE, &wide, &high) && wide > U(300) && high == U(32));
    im_fixed heights[4];
    for (int size = 0; size < 4; size++) {
        static const int percent[] = {100, 150, 200, 300};
        im_check_box_set_text_scale(b, U(percent[size]) / 100);
        for (size_t i = 0; i < 4; i++) {
            CHECK(im_check_box_measure(b, heap, U(180), scales[i], &wide, &high) && wide <= U(181) && high > U(32));
            CHECK(im_check_box_set_density(b, 1) && im_check_box_measure(b, heap, U(180), scales[i], &compact_w, &compact_h) && compact_w == wide && compact_h == high);
            CHECK(im_check_box_set_density(b, 0) && !im_check_box_set_density(b, 2) && !im_check_box_set_density(b, -1));
            if (!i) heights[size] = high;
            CHECK(abs(high - heights[size]) < U(26 * percent[size] / 100)); /* a line more or less where whole pixels round the letters */
            if (size == 0) { /* the box in the middle of the height, the text 28 from the edge and 5 from the top */
                const int k = (int)(scales[i] * 2 / IM_ONE), tall = (int)(high / IM_ONE) * k / 2;
                CHECK(draw(b, pixels, (im_rect){0, 0, U(180), high}, scales[i], 0u));
                const ink box = ink_in(pixels, 0, 0, 24 * k / 2, tall + 10), text = ink_in(pixels, 24 * k / 2, 0, WIDE, HIGH);
                CHECK(box.left == 0 && box.right == 20 * k / 2 - 1 && abs(box.top + box.bottom + 1 - tall) <= 2 && box.bottom - box.top + 1 == 20 * k / 2);
                CHECK(abs(text.left - 28 * k / 2) <= k && text.top >= 5 * k / 2 && text.top <= 11 * k / 2 && text.right < 180 * k / 2 && text.bottom < tall);
            }
        }
        CHECK(!size || heights[size] > heights[size - 1]);
    }
    /* The box has its size at each size of the text. */
    CHECK(draw(b, pixels, (im_rect){0, 0, U(180), heights[3]}, IM_ONE, 0u));
    const ink box = ink_in(pixels, 0, 0, 24, HIGH);
    CHECK(box.right == 19 && box.bottom - box.top == 19);
    /* A word that is wider than the room ends at the edge of the box's place, and what is below it is cut too. */
    im_check_box_set_text_scale(b, IM_ONE);
    CHECK(im_check_box_set_label(b, &font, "Donaudampfschifffahrtsgesellschaft", 34u));
    CHECK(draw(b, pixels, (im_rect){U(10), U(10), U(110), U(42)}, U(2), 0u));
    ink all = ink_in(pixels, 0, 0, WIDE, HIGH);
    CHECK(all.left == 20 && all.right <= 219 && all.top >= 20 && all.bottom <= 83);
    /* Nor is anything beside it where the room is only a little too small, at every width that a layout may give: a single letter can not go to the next line. */
    CHECK(im_check_box_set_label(b, &font, "W", 1u));
    CHECK(im_check_box_measure(b, heap, 0, IM_ONE * 3 / 2, &wide, &high));
    for (int less = 0; less < 60; less++) {
        const im_fixed right = U(50) - less * IM_ONE / 4;
        CHECK(draw(b, pixels, (im_rect){0, 0, right, U(32)}, IM_ONE * 3 / 2, 0u));
        all = ink_in(pixels, 0, 0, WIDE, HIGH);
        CHECK(all.right < (int)(((int64_t)right * 3 / 2 + IM_ONE - 1) / IM_ONE));
    }
    /* No memory: it says so, the box itself is drawn where it can be, and the next try is whole. */
    for (int n = 0, done = 0; !done; n++) {
        room = n;
        done = im_check_box_measure(b, heap, U(180), IM_ONE, &wide, &high);
        room = -1;
        if (n == 2000) { CHECK(!"it never has enough"); break; }
        CHECK(im_check_box_measure(b, heap, U(180), IM_ONE, &wide, &high));
        CHECK(n || !done);
    }
    im_check_box_set_check(b, ON, 0u);
    CHECK(draw(b, other, PLACE, IM_ONE, 9000u));
    for (int n = 0, done = 0; !done; n++) {
        room = n;
        done = draw(b, pixels, PLACE, IM_ONE, 9000u);
        room = -1;
        if (n == 5000) { CHECK(!"it never has enough"); break; }
        CHECK(n || !done);
        CHECK(ink_in(pixels, 0, 0, 30, HIGH).right == 29); /* the box is there */
        CHECK(draw(b, pixels, PLACE, IM_ONE, 9000u) && !memcmp(pixels, other, sizeof pixels));
    }
    im_check_box_destroy(b);
}

/* From right to left the box is at the right and the text ends before it; the tick is not turned round. */
static void test_from_the_right(void) {
    im_tree tree;
    CHECK(im_tree_init(&tree, heap));
    im_node *node = tree.root = im_tree_create_node(&tree, IM_ELEM_BUTTON, "box");
    if (!node) { CHECK(!"a node"); return; }
    im_check_box *b = fresh();
    im_check_box_attach_node(b, node, NULL);
    CHECK(node->focus_visual_margin.left == U(-7) && node->focus_visual_margin.top == U(-3) && node->focus_visual_margin.right == U(-7) && node->focus_visual_margin.bottom == U(-3));
    CHECK(im_check_box_set_label(b, &font, "Hinge", 5u));
    im_check_box_set_check(b, ON, 0u);
    CHECK(draw(b, pixels, PLACE, U(2), 5000u));
    im_node_set_flow_direction(node, IM_FLOW_RTL);
    CHECK(draw(b, other, PLACE, U(2), 5000u));
    bool same = true;
    for (int y = 0; y < 100; y++) same &= !memcmp(pixels + y * WIDE + 20, other + y * WIDE + 300, 40 * sizeof *pixels);
    CHECK(same); /* box and tick, pixel by pixel */
    const ink left = ink_in(pixels, 64, 0, WIDE, HIGH), right = ink_in(other, 0, 0, 296, HIGH);
    CHECK(left.left >= 76 && left.left <= 80 && right.right <= 284 && right.right >= 278 && abs((left.right - left.left) - (right.right - right.left)) <= 1);
    im_check_box_destroy(b);
    im_tree_destroy(&tree);
}

/* ---- Input ---- */

static void test_presses(void) {
    static const struct { double x, y; bool hit; } places[] = {{12, 26, true}, {40, 26, true}, {160, 26, true}, {20, 11, true}, {20, 41, true}, {10, 10, true},
                                                               {9.5, 26, false}, {170.5, 26, false}, {40, 9.5, false}, {40, 42.5, false}};
    im_check_box *b = fresh();
    CHECK(im_check_box_set_label(b, &font, "Spelling", 8u));
    for (size_t i = 0; i < sizeof places / sizeof *places; i++) {
        (void)point(b, DOWN, IM_DEVICE_MOUSE, places[i].x, places[i].y, 0u);
        (void)point(b, UP, IM_DEVICE_MOUSE, places[i].x, places[i].y, 1u);
        if (places[i].hit) LOG(i % 2u ? "off click" : "on click"); else LOG("");
    }
    /* A finger has 40 units of height. A box of 32 has 4 more above and below. */
    (void)point(b, DOWN, IM_DEVICE_TOUCH, 40, 7, 2u);
    (void)point(b, UP, IM_DEVICE_TOUCH, 40, 7, 3u);
    LOG("on click");
    (void)point(b, DOWN, IM_DEVICE_TOUCH, 40, 5, 4u);
    (void)point(b, UP, IM_DEVICE_TOUCH, 40, 5, 5u);
    LOG("");
    im_check_box_destroy(b);

    /* A press that leaves and comes back clicks, one that ends outside or is taken away does not. */
    b = fresh();
    (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, 0u);
    (void)point(b, MOVE, IM_DEVICE_MOUSE, 300, 20, 1u);
    CHECK(im_button_visual_state(&b->button) != IM_PRESSED);
    (void)point(b, MOVE, IM_DEVICE_MOUSE, 50, 20, 2u);
    CHECK(im_button_visual_state(&b->button) == IM_PRESSED);
    (void)point(b, UP, IM_DEVICE_MOUSE, 50, 20, 3u);
    LOG("on click");
    (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, 4u);
    (void)point(b, UP, IM_DEVICE_MOUSE, 300, 20, 5u);
    (void)point(b, DOWN, IM_DEVICE_TOUCH, 50, 20, 6u);
    (void)point(b, IM_INPUT_POINTER_CANCEL, IM_DEVICE_TOUCH, 50, 20, 7u);
    (void)point(b, UP, IM_DEVICE_TOUCH, 50, 20, 8u);
    (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, 9u);
    im_button_on_focus_lost(&b->button, 10u);
    LOG("");
    CHECK(im_check_box_check(b) == ON);
    im_check_box_destroy(b);
    /* A pen: its tip clicks, its barrel button does not, and it may leave. */
    b = fresh();
    (void)point(b, MOVE, IM_DEVICE_PEN, 50, 20, 0u);
    CHECK(im_button_visual_state(&b->button) == IM_HOVER);
    (void)point(b, IM_INPUT_POINTER_LEAVE, IM_DEVICE_PEN, 50, 20, 1u);
    CHECK(im_button_visual_state(&b->button) == IM_REST);
    im_input_event barrel = {.kind = DOWN, .device = IM_DEVICE_PEN, .pointer_id = 7u, .dev_x = U(50), .dev_y = U(20), .pen_flags = IM_PEN_FLAG_BARREL, .pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, .pressure = IM_ONE / 2};
    (void)im_check_box_handle_event(b, &barrel, PLACE, IM_ONE, NULL, 2u, NULL);
    (void)point(b, UP, IM_DEVICE_PEN, 50, 20, 3u);
    LOG("");
    im_check_box_destroy(b);
}

static void test_cycle_and_keys(void) {
    im_check_box *b = fresh();
    press(b, 0u); LOG("on click");
    press(b, 1u); LOG("off click");
    im_check_box_set_check(b, ON, 2u); LOG("on");
    im_check_box_set_check(b, ON, 3u); LOG("");
    im_button_set_three_state(&b->button, true);
    press(b, 4u); LOG("half click");
    press(b, 5u); LOG("off click");
    press(b, 6u); LOG("on click");
    im_button_set_three_state(&b->button, false); /* a mixed one goes off, as WinUI's OnToggle has it */
    im_check_box_set_check(b, HALF, 7u); LOG("half");
    press(b, 8u); LOG("off click");
    /* Space clicks as it is let go; Enter is nobody's here. */
    CHECK(key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 9u) && im_button_visual_state(&b->button) == IM_PRESSED);
    LOG("");
    CHECK(key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 10u)); LOG("on click");
    CHECK(!key(b, IM_INPUT_KEY_DOWN, IM_VK_RETURN, 11u) && !key(b, IM_INPUT_KEY_UP, IM_VK_RETURN, 12u)); LOG("");
    /* Plus and minus of the number pad set the state without a click, end a press, and are not those of the letters. */
    CHECK(key(b, IM_INPUT_KEY_DOWN, IM_VK_SUBTRACT, 13u)); LOG("off");
    CHECK(key(b, IM_INPUT_KEY_DOWN, IM_VK_SUBTRACT, 14u)); LOG("");
    (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 15u);
    CHECK(key(b, IM_INPUT_KEY_DOWN, IM_VK_ADD, 16u) && im_button_visual_state(&b->button) == IM_HOVER); LOG("on");
    (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 17u); LOG("");
    /* A mouse that is down when it comes: letting it go clicks nothing, unless it moved over the box again. */
    for (int moves = 0; moves < 2; moves++) {
        im_check_box_set_check(b, OFF, 17u);
        said[0] = 0;
        (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, 17u);
        CHECK(key(b, IM_INPUT_KEY_DOWN, IM_VK_ADD, 17u) && im_button_visual_state(&b->button) == IM_HOVER);
        if (moves) (void)point(b, MOVE, IM_DEVICE_MOUSE, 51, 20, 17u);
        (void)point(b, UP, IM_DEVICE_MOUSE, 50, 20, 17u); LOG(moves ? "on off click" : "on");
    }
    im_check_box_set_check(b, ON, 17u);
    said[0] = 0;
    CHECK(!key(b, IM_INPUT_KEY_DOWN, 0xBD, 18u) && !key(b, IM_INPUT_KEY_DOWN, 0xBB, 18u)); LOG("");
    im_button_set_three_state(&b->button, true);
    CHECK(!key(b, IM_INPUT_KEY_DOWN, IM_VK_SUBTRACT, 19u)); LOG("");
    im_button_set_three_state(&b->button, false);
    im_button_set_enabled(&b->button, false, 20u);
    CHECK(!key(b, IM_INPUT_KEY_DOWN, IM_VK_SUBTRACT, 21u) && !key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 22u)); LOG("");
    im_check_box_destroy(b);

    /* Enter on a check box reaches the default button of its dialog. */
    b = fresh();
    static im_button accept;
    im_button_init(&accept, IM_BUTTON, &palette);
    accept.on_click = clicked;
    im_button_scope scope = {0};
    im_button_scope_set_default(&scope, &accept);
    im_button_scope_set_focused(&scope, &b->button);
    const im_input_event enter = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_RETURN};
    CHECK(im_button_scope_key(&scope, &enter, im_check_box_handle_event(b, &enter, PLACE, IM_ONE, NULL, 0u, NULL), 0u));
    LOG("click");
    CHECK(im_check_box_check(b) == OFF);
    im_button_scope_destroy(&scope);
    im_button_destroy(&accept);
    im_check_box_destroy(b);
}

/* ---- In a page: Tab, an access key and the default button ---- */

static im_check_box pair[2];
static im_node *pair_nodes[2];
static im_focus_manager page_focus;
static bool page_routed(im_routed_event *e, void *ctx) {
    (void)ctx;
    bool paint = false;
    for (int i = 0; i < 2; i++)
        if (e->current_target == pair_nodes[i])
            return im_check_box_handle_event(&pair[i], &e->input, pair_nodes[i]->absolute_rect, IM_ONE, &page_focus, e->input.timestamp_ms, &paint);
    return false;
}
static void page_key(im_input_router *router, uint32_t vk, uint32_t mods) {
    im_input_event e = {.kind = IM_INPUT_KEY_DOWN, .key = vk, .mods = mods};
    (void)im_input_route(router, &e);
    e.kind = IM_INPUT_KEY_UP;
    (void)im_input_route(router, &e);
}
static void test_in_a_page(void) {
    im_tree tree;
    im_input_router router;
    said[0] = 0;
    CHECK(im_tree_init(&tree, heap));
    im_node *root = tree.root = im_tree_create_node(&tree, IM_ELEM_CANVAS, "root");
    root->absolute_rect = (im_rect){0, 0, U(400), U(200)};
    static const char *const keys[] = {"A", "B"};
    for (int i = 0; i < 2; i++) {
        pair_nodes[i] = im_tree_create_node(&tree, IM_ELEM_BUTTON, keys[i]);
        pair_nodes[i]->absolute_rect = (im_rect){U(10), U(10 + 40 * i), U(170), U(42 + 40 * i)};
        CHECK(im_tree_append_child(&tree, root, pair_nodes[i]));
        im_node_set_access_key(pair_nodes[i], keys[i]);
        im_check_box_init(&pair[i], &palette);
        pair[i].button.on_checked = checked;
        pair[i].button.on_checked_ctx = (void *)keys[i];
        im_check_box_attach_node(&pair[i], pair_nodes[i], NULL);
    }
    CHECK(im_focus_init(&page_focus, &tree) && im_input_router_init(&router, &tree, &page_focus, IM_ONE));
    im_input_router_set_handler(&router, page_routed, NULL);
    page_key(&router, IM_VK_TAB, 0u);
    CHECK(im_focus_current(&page_focus) == pair_nodes[0] && im_engine_node_shows_focus_visual(pair_nodes[0]));
    page_key(&router, IM_VK_SPACE, 0u); LOG("A on");
    page_key(&router, IM_VK_TAB, 0u);
    CHECK(im_focus_current(&page_focus) == pair_nodes[1]);
    page_key(&router, IM_VK_SPACE, 0u); LOG("B on");
    page_key(&router, IM_VK_TAB, IM_INPUT_MOD_SHIFT);
    CHECK(im_focus_current(&page_focus) == pair_nodes[0]);
    page_key(&router, IM_VK_SPACE, 0u); LOG("A off");
    CHECK(im_focus_activate_access_key(&page_focus, "B") == pair_nodes[1] && im_focus_current(&page_focus) == pair_nodes[1]);
    page_key(&router, IM_VK_SPACE, 0u); LOG("B off");
    im_button_set_enabled(&pair[0].button, false, 0u); /* one that cannot be used is passed over */
    page_key(&router, IM_VK_TAB, 0u);
    CHECK(im_focus_current(&page_focus) == pair_nodes[1]);
    for (int i = 0; i < 2; i++) im_check_box_destroy(&pair[i]);
    im_input_router_destroy(&router);
    im_focus_destroy(&page_focus);
    im_tree_destroy(&tree);
}

/* ---- The family ---- */

static char kid_names[4][2] = {"A", "B", "C", "D"};
static void family(int n) {
    im_check_box_init(&top, &palette);
    top.button.on_checked = checked;
    top.button.on_checked_ctx = "top";
    for (int i = 0; i < n; i++) {
        im_check_box_init(&kids[i], &palette);
        kids[i].button.on_checked = checked;
        kids[i].button.on_checked_ctx = kid_names[i];
        CHECK(im_check_box_set_parent(&kids[i], &top, 0u));
    }
    said[0] = 0;
}
static void family_ends(int n) {
    im_check_box_destroy(&top);
    for (int i = 0; i < n; i++) { CHECK(!kids[i].parent); im_check_box_destroy(&kids[i]); }
}

/* CheckBoxPage.xaml.cs of the WinUI Gallery, with its handlers written out: three options and the box that selects all of them. */
typedef struct sample { int all, option[3]; } sample;
static void set_checked_state(sample *s) {
    if (s->option[0] == s->option[1] && s->option[1] == s->option[2]) s->all = s->option[0]; else s->all = HALF;
}
static void sample_click(sample *s, int which) {
    if (which < 3) { s->option[which] = !s->option[which]; set_checked_state(s); return; }
    const int next = s->all == OFF ? ON : s->all == ON ? HALF : OFF; /* the box has three states */
    s->all = next;
    if (next == ON || next == OFF) for (int i = 0; i < 3; i++) s->option[i] = next;                       /* SelectAll_Checked, _Unchecked */
    else if (s->option[0] && s->option[1] && s->option[2]) { s->all = OFF; for (int i = 0; i < 3; i++) s->option[i] = OFF; } /* SelectAll_Indeterminate */
}
static void test_family(void) {
    for (int states = 0; states < 8; states++) for (int which = 0; which < 4; which++) {
        sample s = {0};
        family(3);
        for (int i = 0; i < 3; i++) { s.option[i] = states >> i & 1; im_check_box_set_check(&kids[i], (im_button_check)s.option[i], 0u); }
        set_checked_state(&s);
        CHECK((int)im_check_box_check(&top) == s.all);
        said[0] = 0;
        sample_click(&s, which);
        press(which < 3 ? &kids[which] : &top, 1u);
        for (int i = 0; i < 3; i++) {
            CHECK((int)im_check_box_check(&kids[i]) == s.option[i]);
            const char *first = strstr(said, kid_names[i]);
            CHECK(!first || !strstr(first + 1, kid_names[i])); /* told once */
        }
        CHECK((int)im_check_box_check(&top) == s.all);
        const char *first = strstr(said, "top");
        CHECK(!first || !strstr(first + 3, "top"));
        family_ends(3);
    }
    /* Joining, leaving and going to another. */
    uint32_t on, all;
    family(3);
    im_check_box_set_check(&kids[0], ON, 1u); LOG("A on top half");
    CHECK(im_check_box_set_parent(&kids[0], NULL, 2u)); LOG("top off");
    im_check_box_init(&kids[3], &palette);
    CHECK(im_check_box_set_parent(&kids[0], &kids[3], 3u) && im_check_box_check(&kids[3]) == ON);
    CHECK(im_check_box_set_parent(&kids[0], &top, 4u) && im_check_box_check(&kids[3]) == ON); LOG("top half"); /* the last one leaves its state behind */
    im_check_box_count(&top, &on, &all);
    CHECK(on == 1u && all == 3u);
    /* Two levels, a change that reaches the top, a cycle, and a box below itself. */
    CHECK(im_check_box_set_parent(&top, &kids[3], 5u) && im_check_box_check(&kids[3]) == HALF);
    said[0] = 0;
    CHECK(!im_check_box_set_parent(&kids[3], &kids[1], 6u) && !im_check_box_set_parent(&top, &top, 6u) && !im_check_box_set_parent(&kids[3], &top, 6u));
    CHECK(!kids[3].parent && top.parent == &kids[3] && kids[1].parent == &top); LOG("");
    im_check_box_set_check(&kids[1], ON, 7u); im_check_box_set_check(&kids[2], ON, 8u);
    CHECK(im_check_box_check(&top) == ON && im_check_box_check(&kids[3]) == ON);
    press(&kids[3], 9u);
    CHECK(im_check_box_check(&top) == OFF && im_check_box_check(&kids[0]) == OFF && im_check_box_check(&kids[2]) == OFF);
    /* One that is off for the user keeps its state, and counts. */
    im_button_set_enabled(&kids[1].button, false, 10u);
    said[0] = 0;
    press(&top, 11u); LOG("C on A on top half");
    press(&top, 12u); LOG("C off A off top off");
    im_check_box_set_check(&kids[1], ON, 13u);
    said[0] = 0;
    press(&top, 14u); LOG("C on A on top on");
    press(&top, 15u); LOG("C off A off top half");
    /* A child that is mixed makes the one above so. */
    im_check_box_set_check(&kids[1], HALF, 16u); im_check_box_set_check(&kids[0], HALF, 16u); im_check_box_set_check(&kids[2], HALF, 16u);
    CHECK(im_check_box_check(&top) == HALF);
    /* The program can not make the parent mixed when its children are not. */
    im_check_box_set_check(&kids[1], OFF, 17u); im_check_box_set_check(&kids[0], OFF, 17u); im_check_box_set_check(&kids[2], OFF, 17u);
    im_check_box_set_check(&top, HALF, 18u);
    CHECK(im_check_box_check(&top) == OFF);
    family_ends(4);
}

/* What a callback does to the family. */
static int then_do;
static void meddles(im_button *b, im_button_check now, void *ctx) {
    (void)ctx;
    const int what = then_do;
    then_do = 0;
    if (what == 1) im_check_box_destroy(&kids[1]);          /* one beside it, that comes next */
    if (what == 2) im_check_box_destroy(&top);
    if (what == 3) im_check_box_destroy((im_check_box *)b); /* itself */
    if (what == 4) im_check_box_set_check(&kids[2], now == ON ? OFF : ON, 0u);
    if (what == 5) im_check_box_set_check(&top, OFF, 0u);
    if (what == 6) (void)im_check_box_set_parent(&kids[1], NULL, 0u);
    if (what == 7) im_check_box_set_check((im_check_box *)b, OFF, 0u);
    if (what == 8) for (int i = 0; i < 3; i++) im_check_box_destroy(&kids[i]);
}
static void test_meddling(void) {
    for (int what = 1; what <= 8; what++) for (int who = 0; who < 2; who++) {
        family(3);
        for (int i = 0; i < 3; i++) kids[i].button.on_checked = NULL;
        top.button.on_checked = NULL;
        kids[0].button.on_checked = meddles;
        then_do = what;
        press(who ? &kids[0] : &top, 0u);
        CHECK(!then_do);
        const int a = kids[0].button.check, b = kids[1].button.check, c = kids[2].button.check, t = top.button.check;
        switch (what) {
        case 1: case 6: CHECK(kids[0].parent == &top && kids[2].parent == &top && a == ON && t == (who ? HALF : ON) && !kids[1].parent); break;
        case 2: CHECK(!kids[0].parent && !kids[1].parent && !kids[2].parent && a == ON && b == OFF); break;
        case 3: CHECK(kids[1].parent == &top && t == (who ? OFF : ON) && b == (who ? OFF : ON) && c == b); break;
        case 4: CHECK(a == ON && b == (who ? OFF : ON) && c == OFF && t == HALF); break; /* it keeps what the callback gave it, though it comes later */
        case 5: CHECK(a == OFF && b == OFF && c == OFF && t == OFF); break; /* the state that a callback sets last wins */
        case 7: CHECK(a == OFF && b == (who ? OFF : ON) && t == (who ? OFF : HALF)); break;
        default: CHECK(!top.first_child && !top.busy); break;
        }
        if (top.busy || top.walk) { printf("callback %d of %s leaves the parent at work\n", what, who ? "a child" : "the parent"); bad++; }
        family_ends(3);
    }
}

/* A callback sets one further down, whose own parent has not had its turn yet: that one keeps it and its neighbours get theirs. */
static void sets_far_one(im_button *b, im_button_check now, void *ctx) { (void)b; (void)now; im_check_box_set_check(ctx, OFF, 0u); }
static void test_meddling_below(void) {
    im_check_box low[2];
    family(3);
    for (int i = 0; i < 2; i++) { im_check_box_init(&low[i], &palette); CHECK(im_check_box_set_parent(&low[i], &kids[2], 0u)); }
    kids[0].button.on_checked = sets_far_one;
    kids[0].button.on_checked_ctx = &low[1];
    press(&top, 0u);
    CHECK(im_check_box_check(&low[0]) == ON && im_check_box_check(&low[1]) == OFF && im_check_box_check(&kids[1]) == ON);
    CHECK(im_check_box_check(&kids[2]) == HALF && im_check_box_check(&top) == HALF);
    kids[0].button.on_checked = NULL;
    im_check_box_set_check(&top, ON, 1u); /* and only this once */
    CHECK(im_check_box_check(&low[1]) == ON && im_check_box_check(&top) == ON);
    im_check_box_set_check(&top, OFF, 2u);
    kids[0].button.on_checked = sets_far_one;
    kids[0].button.on_checked_ctx = &kids[2]; /* one that has boxes below it keeps it with all of them */
    press(&top, 3u);
    CHECK(im_check_box_check(&low[0]) == OFF && im_check_box_check(&low[1]) == OFF && im_check_box_check(&top) == HALF);
    kids[0].button.on_checked = NULL;
    for (int i = 0; i < 2; i++) im_check_box_destroy(&low[i]);
    family_ends(3);
}

/* Callbacks that never agree come to an end, in a state that is there for all to see. */
static int calls;
static void other_way(im_button *b, im_button_check now, void *ctx) {
    calls++;
    im_check_box_set_check(ctx ? ctx : (im_check_box *)b, now == ON ? OFF : ON, 0u);
}
static void test_never_agree(void) {
    im_check_box *a = fresh();
    a->button.on_checked = other_way;
    im_check_box_set_check(a, ON, 0u);
    CHECK(calls > 1 && calls < 50 && !a->button.telling);
    im_check_box_destroy(a);
    calls = 0;
    im_check_box_init(&kids[0], &palette);
    im_check_box_init(&kids[1], &palette);
    for (int i = 0; i < 2; i++) { kids[i].button.on_checked = other_way; kids[i].button.on_checked_ctx = &kids[!i]; }
    im_check_box_set_check(&kids[1], ON, 0u);
    im_check_box_set_check(&kids[0], ON, 0u);
    CHECK(calls > 1 && calls < 100 && !kids[0].button.telling && !kids[1].button.telling);
    im_check_box_destroy(&kids[0]);
    im_check_box_destroy(&kids[1]);
}

/* ---- Command and callbacks of one box ---- */

static int toggles;
static bool named(const im_peer_tree *tree, im_peer_id id, const char *want) {
    char name[64];
    return im_peer_compute_name(tree, id, name, sizeof name, NULL) == IM_PEER_OK && !strcmp(name, want);
}

static bool may = true;
static bool can(const im_command *c, void *param, void *ctx) { (void)c; (void)param; (void)ctx; return may; }
static void runs(im_command *c, void *param, void *ctx) { (void)c; (void)ctx; CHECK(param == &one); say("run"); }
static void test_command(void) {
    im_command c, d;
    im_command_init(&c, heap);
    im_command_init(&d, heap);
    im_command_set_checkable(&d, true);
    CHECK(im_command_set_label(&c, "Word wrap") && im_command_set_description(&c, "There is no text"));
    im_command_set_handlers(&c, runs, NULL, can, NULL);
    im_command_set_checked(&c, true);
    im_check_box *b = fresh();
    im_peer_tree tree;
    im_peer_id id = IM_PEER_NONE;
    im_peer_info info;
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK && im_check_box_create_peer(b, &tree, IM_PEER_NONE, &id) == IM_PEER_OK);
    CHECK(im_check_box_set_label(b, &font, NULL, 0u) && im_button_set_command(&b->button, &c, b, 0u) && im_check_box_check(b) == ON);
    LOG("on");
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && named(&tree, id, "Word wrap"));
    im_command_set_checked(&c, false); LOG("off");
    press(b, 1u); LOG("on click run");
    CHECK(c.checked);
    im_check_box_set_check(b, HALF, 2u);
    CHECK(!c.checked && im_check_box_check(b) == HALF); LOG("half");
    CHECK(im_check_box_set_label(b, &font, "Mine", 4u) && im_peer_get_info(&tree, id, &info) == IM_PEER_OK && named(&tree, id, "Mine"));
    /* One that can no longer run ends a press and says why. */
    (void)point(b, DOWN, IM_DEVICE_MOUSE, 50, 20, 3u);
    may = false;
    im_command_notify_can_execute_changed(&c);
    CHECK(im_button_visual_state(&b->button) == IM_DISABLED && im_peer_get_info(&tree, id, &info) == IM_PEER_OK && !strcmp(info.help_text, "There is no text"));
    (void)point(b, UP, IM_DEVICE_MOUSE, 50, 20, 4u); LOG("");
    may = true;
    im_command_notify_can_execute_changed(&c);
    /* Another command: the first gets nothing more, and neither does one that is gone. */
    CHECK(im_button_set_command(&b->button, &d, b, 5u) && im_check_box_check(b) == OFF); LOG("off");
    im_command_set_checked(&c, true);
    press(b, 6u); LOG("on click");
    CHECK(d.checked);
    im_command_destroy(&d); /* a box whose command is gone can do nothing until it has another or none */
    press(b, 7u); LOG("");
    CHECK(im_button_set_command(&b->button, NULL, NULL, 8u));
    press(b, 9u); LOG("off click");
    im_check_box_destroy(b);
    im_command_destroy(&c);
    CHECK(!im_peer_is_alive(&tree, id));
    im_peer_tree_destroy(&tree);
}

static void ends_itself(im_button *b, void *ctx) { (void)ctx; im_check_box_destroy((im_check_box *)b); free(b); }
static void ends_itself_checked(im_button *b, im_button_check now, void *ctx) { (void)now; ends_itself(b, ctx); }
static char own[16];
static void other_label(im_button *b, im_button_check now, void *ctx) {
    (void)ctx;
    strcpy(own, now == ON ? "Is on" : "Is off");
    CHECK(im_check_box_set_label((im_check_box *)b, &font, own, strlen(own)));
}
static void again(im_button *b, im_button_check now, void *ctx) {
    (void)ctx;
    say(state_words[now]);
    if (now == ON) im_check_box_set_check((im_check_box *)b, OFF, 0u);
}
static void takes_command(im_button *b, im_button_check now, void *ctx) { (void)now; (void)im_button_set_command(b, NULL, NULL, 0u); im_command_destroy(ctx); free(ctx); }
static void counts_and_ends(im_check_box *b, uint32_t on, uint32_t all, char *buf, size_t cap, void *ctx) {
    (void)on; (void)all; (void)cap;
    buf[0] = 'x';
    if (ctx && *(int *)ctx && !--*(int *)ctx) { im_check_box_destroy(b); free(b); }
}
static void test_callbacks(void) {
    /* A box in memory of its own that goes with it, at each way to a callback. */
    for (int way = 0; way < 6; way++) for (int which = 0; which < 2; which++) {
        im_check_box *b = malloc(sizeof *b);
        im_peer_tree tree;
        im_peer_id id = IM_PEER_NONE;
        CHECK(b && im_peer_tree_init(&tree, heap) == IM_PEER_OK);
        im_check_box_init(b, &palette);
        CHECK(im_check_box_create_peer(b, &tree, IM_PEER_NONE, &id) == IM_PEER_OK);
        if (which) b->button.on_click = ends_itself; else b->button.on_checked = ends_itself_checked;
        const bool ends = way != 3 && way != 2 ? true : !which;
        if (way == 0) press(b, 0u);
        if (way == 1) { (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_SPACE, 0u); (void)key(b, IM_INPUT_KEY_UP, IM_VK_SPACE, 1u); }
        if (way == 2) (void)key(b, IM_INPUT_KEY_DOWN, IM_VK_ADD, 0u);
        if (way == 3) im_check_box_set_check(b, ON, 0u);
        if (way == 4) (void)im_peer_toggle(&tree, id);
        if (way == 5) (void)im_button_click(&b->button, 0u);
        CHECK(im_peer_is_alive(&tree, id) == !ends);
        if (!ends) { im_check_box_destroy(b); free(b); }
        im_peer_tree_destroy(&tree);
    }
    /* It ends while it says how many are on. */
    for (int nth = 1; nth <= 3; nth++) {
        im_check_box *b = malloc(sizeof *b);
        im_peer_tree tree;
        im_peer_id id = IM_PEER_NONE;
        int left = nth;
        CHECK(b && im_peer_tree_init(&tree, heap) == IM_PEER_OK);
        im_check_box_init(b, &palette);
        im_check_box_init(&kids[0], &palette);
        im_check_box_init(&kids[1], &palette);
        CHECK(im_check_box_set_parent(&kids[0], b, 0u) && im_check_box_set_parent(&kids[1], b, 0u));
        b->on_count = counts_and_ends;
        b->on_count_ctx = &left;
        const im_peer_result r = im_check_box_create_peer(b, &tree, IM_PEER_NONE, &id);
        CHECK(nth == 1 ? r == IM_PEER_ERR_REMOVED && id == IM_PEER_NONE : r == IM_PEER_OK);
        if (nth == 2) press(&kids[0], 0u);
        if (nth == 3) press(b, 0u), im_check_box_set_check(&kids[0], OFF, 1u);
        CHECK(!left && !kids[0].parent && !kids[1].parent);
        im_check_box_destroy(&kids[0]);
        im_check_box_destroy(&kids[1]);
        im_peer_tree_destroy(&tree);
    }
    im_check_box *b = fresh();
    b->button.on_checked = other_label;
    press(b, 0u);
    CHECK(b->button.label == own && !strcmp(own, "Is on"));
    b->button.on_checked = again;
    im_check_box_set_check(b, OFF, 1u);
    said[0] = 0;
    press(b, 2u); LOG("on off click");
    CHECK(im_check_box_check(b) == OFF);
    im_command *c = malloc(sizeof *c);
    CHECK(c);
    if (c) {
        im_command_init(c, heap);
        CHECK(im_button_set_command(&b->button, c, NULL, 3u));
        b->button.on_checked = takes_command;
        b->button.on_checked_ctx = c;
        press(b, 4u);
        CHECK(!b->button.command && im_check_box_check(b) == ON);
    }
    b->button.on_checked = NULL;
    /* Labels: one that is not UTF-8 changes nothing, no label is the command's, and an empty one is empty. */
    CHECK(im_check_box_set_label(b, &font, "Kept", 4u) && !im_check_box_set_label(b, &font, "\xC3(", 2u) && !strcmp(b->button.label, "Kept"));
    CHECK(draw(b, pixels, PLACE, IM_ONE, 9000u) && ink_in(pixels, 34, 0, WIDE, HIGH).right > 0);
    CHECK(im_check_box_set_label(b, &font, "", 0u) && draw(b, pixels, PLACE, IM_ONE, 9000u) && ink_in(pixels, 34, 0, WIDE, HIGH).right < 0);
    im_check_box_destroy(b);
}

/* ---- The peer ---- */

static void hears(im_peer_tree *tree, const im_peer_event *e, void *ctx) {
    (void)tree; (void)ctx;
    if (e->kind == IM_PEER_EVENT_PROPERTY_CHANGED && e->property == IM_PEER_PROP_TOGGLE_STATE) toggles++;
}
static void in_words(im_check_box *b, uint32_t on, uint32_t all, char *buf, size_t cap, void *ctx) {
    (void)b; (void)ctx;
    snprintf(buf, cap, "%u of %u selected", on, all);
}
/* Words that change what they count: what the peer says at the end is what is so then. */
static void counts_and_sets(im_check_box *b, uint32_t on, uint32_t all, char *buf, size_t cap, void *ctx) {
    in_words(b, on, all, buf, cap, NULL);
    calls++;
    if (ctx) im_check_box_set_check(&kids[1], im_check_box_check(&kids[1]) == ON ? OFF : ON, 0u);
    else if (on == 1u) im_check_box_set_check(&kids[1], ON, 0u);
}
/* The one above goes with the peer of the one below it. */
static void ends_the_one_above(im_peer_tree *tree, const im_peer_event *e, void *ctx) {
    im_check_box **above = ctx;
    (void)tree;
    if (e->kind != IM_PEER_EVENT_STRUCTURE_CHILD_REMOVED || !*above) return;
    im_check_box *b = *above;
    *above = NULL;
    im_check_box_destroy(b);
    free(b);
}
static void test_count_again(void) {
    im_peer_tree tree;
    im_peer_id above = IM_PEER_NONE, below = IM_PEER_NONE;
    im_peer_info info;
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK);
    for (int never = 0; never < 2; never++) {
        family(3);
        top.on_count = counts_and_sets;
        CHECK(im_check_box_create_peer(&top, &tree, IM_PEER_NONE, &above) == IM_PEER_OK);
        top.on_count_ctx = never ? &never : NULL;
        calls = 0;
        press(&kids[0], 0u);
        if (!never) CHECK(im_peer_get_info(&tree, above, &info) == IM_PEER_OK && !strcmp(info.help_text, "2 of 3 selected"));
        CHECK(calls > 1 && calls < 50 && !top.counting);
        family_ends(3);
    }
    uint64_t listener;
    im_check_box *over = malloc(sizeof *over);
    CHECK(over);
    if (!over) return;
    im_check_box_init(over, &palette);
    im_check_box_init(&kids[0], &palette);
    im_check_box_init(&kids[1], &palette);
    CHECK(im_check_box_set_parent(&kids[0], over, 0u) && im_check_box_set_parent(&kids[1], over, 0u));
    const im_peer_desc window = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED};
    CHECK(im_peer_create(&tree, IM_PEER_NONE, &window, &above) == IM_PEER_OK);
    CHECK(im_check_box_create_peer(&kids[0], &tree, above, &below) == IM_PEER_OK && im_peer_add_listener(&tree, ends_the_one_above, &over, &listener) == IM_PEER_OK);
    im_check_box_destroy(&kids[0]);
    CHECK(!over && !kids[1].parent);
    if (over) { im_check_box_destroy(over); free(over); }
    im_check_box_destroy(&kids[1]);
    im_peer_tree_destroy(&tree);
}

static void test_peer(void) {
    im_peer_tree tree;
    im_peer_id id = IM_PEER_NONE, above = IM_PEER_NONE;
    im_peer_info info;
    uint64_t listener;
    CHECK(im_peer_tree_init(&tree, heap) == IM_PEER_OK && im_peer_add_listener(&tree, hears, NULL, &listener) == IM_PEER_OK);
    im_check_box *b = fresh();
    im_button_set_three_state(&b->button, true);
    CHECK(im_button_set_name(&b->button, "Wrap") && im_check_box_create_peer(b, &tree, IM_PEER_NONE, &id) == IM_PEER_OK);
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && info.role == IM_ROLE_CHECKBOX && info.pattern_mask == IM_PAT_TOGGLE);
    CHECK(!strcmp(info.class_name, "CheckBox") && !strcmp(info.inventory_id, "controls:CheckBox") && named(&tree, id, "Wrap"));
    im_peer_toggle_state state;
    static const im_peer_toggle_state want[] = {IM_TOGGLE_STATE_ON, IM_TOGGLE_STATE_INDETERMINATE, IM_TOGGLE_STATE_OFF};
    static const char *const told[] = {"on click", "half click", "off click"};
    for (int i = 0; i < 3; i++) {
        toggles = 0;
        CHECK(im_peer_toggle(&tree, id) == IM_PEER_OK && im_peer_get_toggle_state(&tree, id, &state) == IM_PEER_OK && state == want[i] && toggles == 1);
        LOG(told[i]);
    }
    CHECK(im_check_box_set_label(b, &font, "Word wrap", 9u) && named(&tree, id, "Wrap")); /* what the program calls it comes first, as in WinUI */
    CHECK(im_button_set_name(&b->button, NULL) && named(&tree, id, "Word wrap"));
    CHECK(!im_check_box_set_label(b, &font, "\xFF", 1u) && named(&tree, id, "Word wrap"));
    im_button_set_enabled(&b->button, false, 0u);
    CHECK(im_peer_toggle(&tree, id) != IM_PEER_OK && im_check_box_check(b) == OFF); LOG("");
    im_check_box_destroy(b);
    CHECK(!im_peer_is_alive(&tree, id));
    /* The one above tells how many are on, in the program's words, from its beginning and at each change below it. */
    family(3);
    top.on_count = in_words;
    CHECK(im_check_box_create_peer(&top, &tree, IM_PEER_NONE, &above) == IM_PEER_OK);
    CHECK(im_peer_get_info(&tree, above, &info) == IM_PEER_OK && !strcmp(info.help_text, "0 of 3 selected"));
    press(&kids[0], 0u); press(&kids[2], 0u);
    CHECK(im_peer_get_info(&tree, above, &info) == IM_PEER_OK && !strcmp(info.help_text, "2 of 3 selected"));
    im_check_box_destroy(&kids[0]);
    CHECK(im_peer_get_info(&tree, above, &info) == IM_PEER_OK && !strcmp(info.help_text, "1 of 2 selected"));
    toggles = 0;
    CHECK(im_peer_toggle(&tree, above) == IM_PEER_OK && im_check_box_check(&top) == OFF && toggles == 1);
    CHECK(im_peer_get_info(&tree, above, &info) == IM_PEER_OK && !strcmp(info.help_text, "0 of 2 selected"));
    family_ends(3);
    im_peer_tree_destroy(&tree);
}

int main(int argc, char **argv) {
    static uint8_t bytes[1 << 20];
    im_appearance look;
    setvbuf(stdout, NULL, _IONBF, 0);
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    if (!file || !im_font_init(&font, bytes, fread(bytes, 1, sizeof bytes, file))) return 2;
    fclose(file);
    im_appearance_defaults(&look);
    palette = look.palette;
    static const struct { char name; void (*run)(void); } parts[] = {
        {'s', test_states}, {'q', test_square_and_mixed}, {'m', test_steps}, {'w', test_waiting}, {'r', test_room}, {'f', test_from_the_right}, {'p', test_presses}, {'k', test_cycle_and_keys}, {'t', test_in_a_page},
        {'y', test_family}, {'d', test_meddling}, {'e', test_meddling_below}, {'n', test_never_agree}, {'v', test_count_again}, {'c', test_command}, {'b', test_callbacks}, {'a', test_peer}};
    for (size_t i = 0; i < sizeof parts / sizeof *parts; i++) {
        if (argc > 2 && !strchr(argv[2], parts[i].name)) continue;
        const int before = bad;
        parts[i].run();
        if (bad != before) printf("part %c: %d wrong\n", parts[i].name, bad - before);
    }
    printf("check box: %s\n", bad ? "FAILED" : "ok");
    return bad != 0;
}
