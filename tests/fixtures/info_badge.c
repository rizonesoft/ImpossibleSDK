/* The badge without a window: sizes, corners, input, names and failures. */
#include "controls/info_badge.h"
#include "states.h"
#include "template_data.h"
#include "text.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define D(n) ((im_fixed)((n) * IM_ONE))
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "check %d: %s\n", __LINE__, #x); return 1; } } while (0)

int gallery_page_info_badge(const im_palette *palette, im_surface *surface, const im_font *font, im_allocator alloc, bool rtl);

/* `fail` is the call that finds no memory, and with `stays` each one after it as well. */
typedef struct budget { size_t calls, fail, live; bool stays; } budget;

static bool spend(budget *b) { return ++b->calls != b->fail && !(b->stays && b->fail && b->calls > b->fail); }
static void *allocate(void *ctx, size_t size) {
    budget *b = ctx;
    if (!spend(b)) return NULL;
    void *p = malloc(size);
    if (p) ++b->live;
    return p;
}
static void *resize(void *ctx, void *p, size_t old, size_t size) {
    (void)old;
    budget *b = ctx;
    if (!spend(b)) return NULL;
    void *q = realloc(p, size);
    if (q && !p) ++b->live;
    return q;
}
static void release(void *ctx, void *p, size_t size) {
    (void)size;
    if (p) --((budget *)ctx)->live;
    free(p);
}

static budget heap;
static im_font font;
static uint32_t pixels[320 * 160 * 4];

static im_info_badge_options plain(void) {
    return (im_info_badge_options){.alloc = {allocate, resize, release, &heap}, .font = &font,
                                   .value = IM_INFO_BADGE_NO_VALUE, .text_scale = 100};
}

static void ends_it(void *ctx) { im_info_badge_destroy(ctx); }

static bool in_state(const im_info_badge *b, const char *name) {
    im_state_machine sm;
    memcpy(&sm, b->states.opaque, sizeof(sm));
    const char *now = im_states_current(&sm, 0);
    return now && !strcmp(now, name);
}

static int sizes(void) {
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    CHECK(im_info_badge_update(&b, &o, 0) && b.width == D(4) && b.height == D(4) && in_state(&b, "Dot"));
    im_fixed last = 0;
    static const int32_t numbers[] = {0, 5, 42, 100, 1000, 99999, INT32_MAX};
    static const char *const words[] = {"0", "5", "42", "100", "1000", "99999", "2147483647"};
    for (size_t i = 0; i < sizeof(numbers) / sizeof(*numbers); ++i) {
        o.value = numbers[i];
        CHECK(im_info_badge_update(&b, &o, 0) && in_state(&b, "Value"));
        CHECK(b.height == D(16) && b.width >= last && b.width >= b.height);
        CHECK(b.text_len == strlen(words[i]) && !memcmp(b.text, words[i], b.text_len));
        CHECK(b.content.left >= 0 && b.content.right <= b.width);
        CHECK(b.content.left - (b.width - b.content.right) <= 1 && b.width - b.content.right - b.content.left <= 1);
        last = b.width;
    }
    o.most = 99;
    CHECK(im_info_badge_update(&b, &o, 0) && b.text_len == 3 && !memcmp(b.text, "99+", 3));
    o.value = 99;
    CHECK(im_info_badge_update(&b, &o, 0) && b.text_len == 2);
    /* A number wins over an icon, and an icon over a letter. */
    o.letter = '!';
    o.icon = IM_ICON_ACCEPT;
    CHECK(im_info_badge_update(&b, &o, 0) && in_state(&b, "Value"));
    o.value = IM_INFO_BADGE_NO_VALUE;
    CHECK(im_info_badge_update(&b, &o, 0) && in_state(&b, "Icon") && b.width == D(16) && b.height == D(16));
    CHECK(b.content.left == D(4) && b.content.top == D(4) && b.content.right == D(12) && b.content.bottom == D(12));
    o.icon = IM_ICON_NONE;
    CHECK(im_info_badge_update(&b, &o, 0) && in_state(&b, "FontIcon") && b.height == D(16) && b.text[0] == '!');
    CHECK(b.content.left == D(7) && b.content.right - b.content.left == D(3));
    o.letter = 0;
    o.symbol = true;
    static const char *const symbols[] = {"Dot", "FontIcon", "FontIcon", "Icon", "Icon", "Icon"};
    for (int kind = 0; kind <= IM_INFO_BADGE_CRITICAL; ++kind) {
        o.kind = (im_info_badge_kind)kind;
        CHECK(im_info_badge_update(&b, &o, 0) && in_state(&b, symbols[kind]));
        if (kind) CHECK(b.content.left == D(4) && b.content.top == D(4) && b.content.right == D(12) && b.content.bottom == D(12));
    }
    /* Larger text is whole: the badge grows with it. */
    o = plain();
    o.value = 42;
    for (unsigned scale = 100; scale <= 300; scale += 25) {
        o.text_scale = scale;
        im_fixed line = 0, most = (im_fixed)(((int64_t)D(16) * scale + 50) / 100);
        CHECK(im_info_badge_update(&b, &o, 0));
        line = b.content.bottom - b.content.top;
        CHECK(line >= D(13) * (int64_t)scale / 100 && b.height == (line + D(2) < most ? line + D(2) : most));
        CHECK(line <= b.height && b.content.right <= b.width);
    }
    o = plain();
    o.value = 5;
    o.width = D(40);
    CHECK(im_info_badge_update(&b, &o, 0) && b.width == D(40) && b.height == D(16));
    return 0;
}

static int refusals(void) {
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    o.value = 7;
    CHECK(im_info_badge_update(&b, &o, 0));
    im_fixed width = b.width;
#define REFUSED(field, bad) do { im_info_badge_options w = o; w.field = (bad); \
    CHECK(!im_info_badge_update(&b, &w, 0) && b.width == width && b.options.value == 7 && b.text[0] == '7'); } while (0)
    REFUSED(value, -2);
    REFUSED(most, -1);
    REFUSED(font, NULL);
    REFUSED(text_scale, 99);
    REFUSED(text_scale, 301);
    REFUSED(kind, (im_info_badge_kind)6);
    REFUSED(width, -1);
    REFUSED(density, 2);
    im_info_badge_options letter = plain();
    letter.letter = 0xD800;
    CHECK(!im_info_badge_update(&b, &letter, 0) && b.text[0] == '7');
    CHECK(!im_info_badge_update(NULL, &o, 0) && !im_info_badge_update(&b, NULL, 0));
    im_surface s = {pixels, 64, 64, 64, {IM_DARK, {0}}, IM_ONE, NULL, NULL, NULL, false};
    /* No memory, at every allocation of measuring and drawing. */
    heap.fail = 0;
    heap.calls = 0;
    CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_draw(&b, &s));
    size_t calls = heap.calls;
    CHECK(calls > 1);
    for (size_t i = 1; i <= calls; ++i) {
        heap.calls = 0;
        heap.fail = i;
        bool ok = im_info_badge_update(&b, &o, 0) && im_info_badge_draw(&b, &s);
        heap.fail = 0;
        CHECK(!ok && b.width == width && !heap.live);
    }
    return 0;
}

static bool same(im_rect a, im_rect b) { return a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom; }

static bool named(im_peer_tree *tree, im_peer_id id, const char *want) {
    char name[64];
    size_t len = 0;
    return im_peer_compute_name(tree, id, name, sizeof(name), &len) == IM_PEER_OK && len == strlen(want) &&
           !memcmp(name, want, len);
}

/* What cannot be shown is refused, the badge that was there stays, and the next good one is taken. */
static int unknown(void) {
    im_peer_tree tree;
    CHECK(im_peer_tree_init(&tree, (im_allocator){allocate, resize, release, &heap}) == IM_PEER_OK);
    im_peer_desc button = {.role = IM_ROLE_BUTTON, .class_name = "Button", .explicit_name = "Mail",
                           .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT};
    im_peer_id mail, id;
    CHECK(im_peer_create(&tree, IM_PEER_NONE, &button, &mail) == IM_PEER_OK);
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain(), bad;
    o.value = 7;
    CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_attach(&b, (im_rect){0, 0, D(80), D(40)}, IM_INFO_BADGE_TOP_END, NULL));
    CHECK(im_info_badge_create_peer(&b, &tree, mail, &id) == IM_PEER_OK && im_info_badge_name_owner(&b, &tree, mail, "Mail", 4) == IM_PEER_OK);
    b.owner = ends_it;
    b.ctx = &b;
    im_peer_info was, now;
    CHECK(im_peer_get_info(&tree, id, &was) == IM_PEER_OK);
    for (int i = 0; i < 2; ++i) {
        im_info_badge before;
        memcpy(&before, &b, sizeof(b));
        bad = plain();
        if (i) bad.icon = (im_icon_id)0x7FFFFFF;
        else bad.letter = 0x4E2D; /* Selawik has no Chinese */
        CHECK(!im_info_badge_update(&b, &bad, 0) && !memcmp(&before, &b, sizeof(b)));
        CHECK(named(&tree, id, "7") && named(&tree, mail, "Mail, 7") && im_peer_get_info(&tree, id, &now) == IM_PEER_OK);
        CHECK(same(now.bounds, was.bounds) && now.state_flags == was.state_flags && now.parent == mail);
    }
    /* A number is shown before either of them, so they do not matter there. */
    bad.letter = 0x4E2D;
    bad.value = 8;
    CHECK(im_info_badge_update(&b, &bad, 0) && b.text[0] == '8');
    o = plain();
    o.letter = '!';
    CHECK(im_info_badge_update(&b, &o, 0) && in_state(&b, "FontIcon"));
    im_info_badge_destroy(&b);
    im_peer_tree_destroy(&tree);
    CHECK(!heap.live);
    return 0;
}

/* Owners of every size, a badge that grows in its corner, and places at the end of the numbers. */
static int owners(void) {
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    static const im_fixed sizes_of[] = {0, 1, D(4), D(16), D(17), D(200)};
    for (int rtl = 0; rtl < 2; ++rtl)
        for (size_t i = 0; i < sizeof(sizes_of) / sizeof(*sizes_of); ++i)
            for (int c = 0; c < 4; ++c) {
                const im_rect owner = {D(300), D(100), D(300) + sizes_of[i], D(100) + sizes_of[i]};
                o = plain();
                o.flow_rtl = rtl != 0;
                o.value = 5;
                CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_attach(&b, owner, (im_info_badge_corner)c, NULL));
                for (int grow = 0; grow < 3; ++grow) {
                    const bool left = (c == IM_INFO_BADGE_TOP_START || c == IM_INFO_BADGE_BOTTOM_START) != (rtl != 0);
                    const bool top = c == IM_INFO_BADGE_TOP_START || c == IM_INFO_BADGE_TOP_END;
                    CHECK(left ? b.bounds.left == owner.left : b.bounds.right == owner.right);
                    CHECK(top ? b.bounds.top == owner.top : b.bounds.bottom == owner.bottom);
                    CHECK(b.bounds.right - b.bounds.left == b.width && b.bounds.bottom - b.bounds.top == b.height);
                    const im_fixed was = b.width;
                    o.value = grow ? 5 : 99999;
                    o.text_scale = grow == 1 ? 300 : 100;
                    o.density = grow == 1; /* WinUI has one size for both */
                    CHECK(im_info_badge_update(&b, &o, 0) && b.width != was);
                }
            }
    o = plain();
    o.value = 5;
    CHECK(im_info_badge_update(&b, &o, 0));
    const im_rect was = b.bounds;
    CHECK(!im_info_badge_attach(&b, (im_rect){D(10), 0, 0, D(10)}, IM_INFO_BADGE_TOP_END, NULL) && same(b.bounds, was));
    CHECK(!im_info_badge_attach(&b, (im_rect){0, D(10), D(10), 0}, IM_INFO_BADGE_TOP_END, NULL) && same(b.bounds, was));
    CHECK(!im_info_badge_attach(&b, (im_rect){INT32_MAX - 1, 0, INT32_MAX, D(10)}, IM_INFO_BADGE_TOP_START, NULL) && same(b.bounds, was));
    CHECK(!im_info_badge_attach(&b, (im_rect){INT32_MIN, INT32_MIN, INT32_MIN + 1, INT32_MIN + 1}, IM_INFO_BADGE_TOP_END, NULL) && same(b.bounds, was));
    /* A badge with just enough room there has none for a longer number. */
    o = plain();
    o.value = 5;
    CHECK(im_info_badge_update(&b, &o, 0));
    CHECK(im_info_badge_attach(&b, (im_rect){INT32_MAX - b.width, 0, INT32_MAX, D(16)}, IM_INFO_BADGE_TOP_START, NULL));
    o.value = 99999;
    CHECK(!im_info_badge_update(&b, &o, 0) && b.options.value == 5 && b.bounds.right == INT32_MAX);
    /* There is a place in DIPs whose pixels are no number any more: nothing is painted, and nothing goes over. */
    im_surface s = {pixels, 320, 160, 320, {IM_CONTRAST, {0}}, 2 * IM_ONE, NULL, NULL, NULL, false};
    for (size_t i = 0; i < 320u * 160u; ++i) pixels[i] = 0x123456;
    for (int side = 0; side < 4; ++side) {
        const im_fixed far = side & 1 ? D(16380) : -D(16390), x = side & 2 ? far : 0, y = side & 2 ? 0 : far;
        o.value = 5;
        o.palette = s.palette;
        CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_attach(&b, (im_rect){x, y, x + D(16), y + D(16)}, IM_INFO_BADGE_TOP_START, NULL));
        CHECK(im_info_badge_draw(&b, &s));
        for (size_t i = 0; i < 320u * 160u; ++i) CHECK(pixels[i] == 0x123456);
    }
    im_info_badge_destroy(&b);
    return 0;
}

static int corners(void) {
    im_info_badge b;
    im_info_badge_init(&b);
    im_rect owner = {D(100), D(20), D(180), D(60)};
    im_fixed margin[4] = {D(2), D(3), D(4), D(5)};
    CHECK(!im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_END, margin));
    im_info_badge_options o = plain();
    o.value = 5;
    static const int at[2][4][2] = {{{160, 23}, {102, 23}, {160, 39}, {102, 39}}, {{104, 23}, {162, 23}, {104, 39}, {162, 39}}};
    for (int rtl = 0; rtl < 2; ++rtl) {
        o.flow_rtl = rtl != 0;
        CHECK(im_info_badge_update(&b, &o, 0));
        for (int c = 0; c < 4; ++c) {
            CHECK(im_info_badge_attach(&b, owner, (im_info_badge_corner)c, margin));
            CHECK(b.bounds.left == D(at[rtl][c][0]) && b.bounds.top == D(at[rtl][c][1]));
            CHECK(b.bounds.right - b.bounds.left == D(16) && b.bounds.bottom - b.bounds.top == D(16));
        }
    }
    CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL) && b.bounds.right == owner.right);
    CHECK(!im_info_badge_attach(&b, owner, (im_info_badge_corner)4, NULL));
    return 0;
}

static void count(void *ctx) { ++*(int *)ctx; }

static int input(void) {
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    o.value = 5;
    int done = 0;
    CHECK(im_info_badge_update(&b, &o, 0) &&
          im_info_badge_attach(&b, (im_rect){D(50), D(50), D(90), D(90)}, IM_INFO_BADGE_TOP_START, NULL));
    im_input_event e = {.kind = IM_INPUT_POINTER_DOWN, .dev_x = D(58), .dev_y = D(58)};
    CHECK(!im_info_badge_input(&b, &e, IM_ONE) && !im_info_badge_activate(&b)); /* without an owner it is the owner's to take */
    b.owner = count;
    b.ctx = &done;
    CHECK(im_info_badge_activate(&b) && done == 1);
    CHECK(im_info_badge_input(&b, &e, IM_ONE));
    e.kind = IM_INPUT_POINTER_UP;
    CHECK(im_info_badge_input(&b, &e, IM_ONE) && done == 2);
    CHECK(!im_info_badge_input(&b, &e, IM_ONE) && done == 2);
    /* Released outside, cancelled, ended by Escape, or lost with the focus: no action. */
    e.kind = IM_INPUT_POINTER_DOWN;
    CHECK(im_info_badge_input(&b, &e, IM_ONE));
    e.kind = IM_INPUT_POINTER_UP;
    e.dev_x = D(20);
    CHECK(im_info_badge_input(&b, &e, IM_ONE) && done == 2);
    static const im_input_event ends[] = {{.kind = IM_INPUT_POINTER_CANCEL}, {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_ESCAPE},
                                          {.kind = IM_INPUT_FOCUS_LOST}};
    for (int i = 0; i < 3; ++i) {
        e.kind = IM_INPUT_POINTER_DOWN;
        e.dev_x = D(58);
        CHECK(im_info_badge_input(&b, &e, IM_ONE));
        (void)im_info_badge_input(&b, &ends[i], IM_ONE);
        e.kind = IM_INPUT_POINTER_UP;
        CHECK(!im_info_badge_input(&b, &e, IM_ONE) && done == 2);
    }
    im_input_event key = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_SPACE};
    CHECK(!im_info_badge_input(&b, &key, IM_ONE));
    /* The mouse has the badge itself, 50 to 66. A finger has 40 units, and since the owner begins at 50 and a neighbour can stand before
       it they are 50 to 90. */
    e.kind = IM_INPUT_POINTER_DOWN;
    e.dev_x = D(67);
    CHECK(!im_info_badge_input(&b, &e, IM_ONE));
    e.device = IM_DEVICE_TOUCH;
    e.dev_x = D(49);
    CHECK(!im_info_badge_input(&b, &e, IM_ONE));
    e.dev_x = D(50);
    CHECK(im_info_badge_input(&b, &e, IM_ONE));
    e.kind = IM_INPUT_POINTER_UP;
    e.dev_x = D(89);
    CHECK(im_info_badge_input(&b, &e, IM_ONE) && done == 3);
    e.kind = IM_INPUT_POINTER_DOWN;
    e.dev_x = D(90);
    CHECK(!im_info_badge_input(&b, &e, IM_ONE));
    /* At 150 percent the same place is further out. */
    e.dev_x = D(116);
    e.dev_y = D(87);
    CHECK(im_info_badge_input(&b, &e, IM_ONE * 3 / 2));
    b.pressed = false;
    e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_PEN, .dev_x = D(58), .dev_y = D(58),
                         .pointer_valid_mask = IM_POINTER_HAS_PEN_FLAGS, .pen_flags = IM_PEN_FLAG_BARREL};
    CHECK(!im_info_badge_input(&b, &e, IM_ONE));
    e.pen_flags = IM_PEN_FLAG_INVERTED | IM_PEN_FLAG_IN_CONTACT; /* turned round */
    CHECK(!im_info_badge_input(&b, &e, IM_ONE));
    e.pen_flags = IM_PEN_FLAG_IN_CONTACT;
    CHECK(im_info_badge_input(&b, &e, IM_ONE));
    /* An owner that is disabled while the press is under way does nothing, and takes no new press. */
    b.owner = NULL;
    e.kind = IM_INPUT_POINTER_UP;
    CHECK(im_info_badge_input(&b, &e, IM_ONE) && done == 3);
    e.kind = IM_INPUT_POINTER_DOWN;
    CHECK(!im_info_badge_input(&b, &e, IM_ONE) && !b.pressed);
    /* Two neighbours of 48 units, each with a badge at its end: a finger near their border presses the one it is on. */
    int hits[2] = {0};
    im_info_badge pair[2];
    for (int i = 0; i < 2; ++i) {
        im_info_badge_init(&pair[i]);
        CHECK(im_info_badge_update(&pair[i], &o, 0));
        CHECK(im_info_badge_attach(&pair[i], (im_rect){D(48 * i), 0, D(48 * i + 48), D(48)},
                                   i ? IM_INFO_BADGE_TOP_START : IM_INFO_BADGE_TOP_END, NULL));
        pair[i].owner = count;
        pair[i].ctx = &hits[i];
    }
    for (int x = 8; x < 88; ++x) {
        int taken = 0, was[2] = {hits[0], hits[1]};
        for (int i = 0; i < 2; ++i) {
            e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(x), .dev_y = D(8)};
            taken += im_info_badge_input(&pair[i], &e, IM_ONE);
            e.kind = IM_INPUT_POINTER_UP;
            (void)im_info_badge_input(&pair[i], &e, IM_ONE);
        }
        CHECK(taken == 1 && hits[x >= 48] == was[x >= 48] + 1 && hits[x < 48] == was[x < 48]);
    }
    /* In each corner of an owner of 40 units a finger has all of the owner, also for a dot. */
    for (int corner = 0; corner < 8; ++corner) {
        im_info_badge_options dot = plain();
        dot.value = corner & 4 ? 5 : IM_INFO_BADGE_NO_VALUE;
        CHECK(im_info_badge_update(&pair[1], &dot, 0));
        CHECK(im_info_badge_attach(&pair[1], (im_rect){D(100), D(100), D(140), D(140)}, (im_info_badge_corner)(corner & 3), NULL));
        for (int y = 98; y < 142; ++y)
            for (int x = 98; x < 142; ++x) {
                e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(x), .dev_y = D(y)};
                CHECK(im_info_badge_input(&pair[1], &e, IM_ONE) == (x >= 100 && x < 140 && y >= 100 && y < 140));
                pair[1].pressed = false;
            }
    }
    /* Owners of any size beside each other or on each other, with badges in every corner, in both directions and of up to 100 units, which
       stand out over a neighbour and past it: a press on one of them is that one's and no other's, and one beside them the nearest's. */
    static const int wide[] = {8, 16, 24, 32, 40, 48}, apart[] = {0, 1, 10};
    for (int at = 0; at < 6 * 4 * 4 * 2 * 2 * 4 * 3; ++at) {
        const int w = wide[at % 6], first = at / 6 % 4, second = at / 24 % 4, down = at / 96 % 2, gap = apart[at / 1536];
        im_rect controls[2];
        o = plain();
        o.value = 5;
        o.flow_rtl = at / 192 % 2;
        static const int broad[] = {0, 40, 48, 100};
        o.width = D(broad[at / 384 % 4]);
        for (int i = 0; i < 2; ++i) {
            const int x = 100 + (down ? 0 : (w + gap) * i), y = 100 + (down ? (w + gap) * i : 0);
            controls[i] = (im_rect){D(x), D(y), D(x + w), D(y + w)};
            CHECK(im_info_badge_update(&pair[i], &o, 0));
            CHECK(im_info_badge_attach(&pair[i], controls[i], (im_info_badge_corner)(i ? second : first), NULL));
            im_info_badge_among(&pair[i], controls, 2);
        }
        for (int device = 0; device < 2; ++device)
            for (int along = 10; along < 320; ++along) {
                const int x = down ? 100 + w / 2 : along, y = down ? along : 100 + w / 2;
                int takes[2];
                for (int i = 0; i < 2; ++i) {
                    e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = device ? IM_DEVICE_MOUSE : IM_DEVICE_TOUCH, .dev_x = D(x), .dev_y = D(y)};
                    takes[i] = im_info_badge_input(&pair[i], &e, IM_ONE);
                    pair[i].pressed = false;
                }
                CHECK(!(takes[0] && takes[1]));
                for (int i = 0; i < 2; ++i) {
                    const int from = 100 + (w + gap) * i, on = along >= from && along < from + w;
                    if (on) CHECK(!takes[!i]);
                    if (on && !device && w <= 40) CHECK(takes[i]); /* the whole owner */
                }
                const int more = (40 - w) / 2;
                if (!device && w <= 40 && !o.width) /* and 40 units around it, as far as the other is not nearer */
                    CHECK(takes[0] + takes[1] == ((along >= 100 - more && along < 100 + w + more) || (along >= 100 + w + gap - more && along < 100 + w + gap + w + more)));
                if (along >= 100 + w && along < 100 + w + gap && (takes[0] || takes[1])) { /* the nearest, and the first of two as near */
                    const int d[2] = {along - (100 + w), 100 + w + gap - along}, own = d[0] < more, other = d[1] <= more; /* each within its 40 units */
                    CHECK(takes[!device && own != other ? other : d[1] < d[0]]);
                }
            }
        for (int i = 0; i < 2; ++i) im_info_badge_among(&pair[i], NULL, 0);
    }
    /* A small owner that stands alone has the 40 units of every control. */
    im_info_badge small;
    im_info_badge_init(&small);
    small.owner = count;
    small.ctx = &done;
    o = plain();
    o.value = 5;
    CHECK(im_info_badge_update(&small, &o, 0));
    CHECK(im_info_badge_attach(&small, (im_rect){D(100), D(100), D(116), D(116)}, IM_INFO_BADGE_TOP_END, NULL));
    for (int y = 80; y < 136; ++y)
        for (int x = 80; x < 136; ++x) {
            e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(x), .dev_y = D(y)};
            CHECK(im_info_badge_input(&small, &e, IM_ONE) == (x >= 88 && x < 128 && y >= 88 && y < 128));
            small.pressed = false;
        }
    /* What is seen of a badge answers a finger as it answers a mouse, however far a wide one stands out of its owner. */
    for (int at = 0; at < 4 * 2 * 4 * 2; ++at) {
        static const int broad[] = {0, 40, 48, 100}, size[] = {8, 16, 40, 60};
        const int w = size[at / 8 % 4];
        const im_rect only = {D(200), D(200), D(200 + w), D(200 + w)};
        o = plain();
        o.value = 5;
        o.flow_rtl = at / 4 % 2;
        CHECK(im_info_badge_attach(&small, only, IM_INFO_BADGE_TOP_END, NULL));
        for (int width = 0; width < 4; ++width) {
            o.width = D(broad[width]);
            CHECK(im_info_badge_update(&small, &o, 0));
            CHECK(im_info_badge_attach(&small, only, (im_info_badge_corner)(at % 4), NULL));
            im_info_badge_among(&small, at / 32 ? &only : NULL, 1);
            int seen = 0;
            for (int y = 150; y < 320; ++y)
                for (int x = 60; x < 340; ++x) {
                    e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_MOUSE, .dev_x = D(x), .dev_y = D(y)};
                    if (!im_info_badge_input(&small, &e, IM_ONE)) continue;
                    small.pressed = false;
                    ++seen;
                    e.device = IM_DEVICE_TOUCH;
                    CHECK(im_info_badge_input(&small, &e, IM_ONE));
                    small.pressed = false;
                }
            CHECK(seen >= 16 * (broad[width] ? broad[width] : 16));
        }
        im_info_badge_among(&small, NULL, 0);
    }
    /* Alone, without an owner, a badge has its 40 units around it. */
    im_info_badge alone;
    im_info_badge_init(&alone);
    o = plain();
    o.value = 5;
    CHECK(im_info_badge_update(&alone, &o, 0));
    alone.owner = count;
    alone.ctx = &done;
    e = (im_input_event){.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .dev_x = D(27), .dev_y = D(-12)};
    CHECK(im_info_badge_input(&alone, &e, IM_ONE));
    alone.pressed = false;
    e.dev_x = D(28);
    CHECK(!im_info_badge_input(&alone, &e, IM_ONE));
    return 0;
}

typedef struct removal_ctx { im_peer_id owner; bool active, fired; } removal_ctx;
static void remove_on_name_change(im_peer_tree *tree, const im_peer_event *ev, IM_CONTEXT void *ctx) {
    removal_ctx *r = ctx;
    if (r->active && ev->kind == IM_PEER_EVENT_PROPERTY_CHANGED && ev->property == IM_PEER_PROP_NAME) {
        r->active = false;
        r->fired = true;
        (void)im_peer_remove(tree, r->owner);
    }
}

static int automation(void) {
    im_allocator a = {allocate, resize, release, &heap};
    im_peer_tree tree;
    CHECK(im_peer_tree_init(&tree, a) == IM_PEER_OK);
    im_peer_desc owner = {.role = IM_ROLE_BUTTON, .class_name = "Button", .explicit_name = "Mail",
                          .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT};
    im_peer_id mail, id, again;
    CHECK(im_peer_create(&tree, IM_PEER_NONE, &owner, &mail) == IM_PEER_OK);
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    o.value = 12;
    CHECK(im_info_badge_update(&b, &o, 0));
    CHECK(im_info_badge_attach(&b, (im_rect){0, 0, D(80), D(40)}, IM_INFO_BADGE_TOP_END, NULL));
    CHECK(im_info_badge_create_peer(&b, &tree, mail, &id) == IM_PEER_OK && named(&tree, id, "12"));
    CHECK(im_info_badge_create_peer(&b, &tree, mail, &again) == IM_PEER_OK && again == id);
    im_peer_info info;
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && info.role == IM_ROLE_TEXT && info.parent == mail);
    CHECK(!strcmp(info.inventory_id, IM_INFO_BADGE_INVENTORY_ID));
    CHECK(im_info_badge_name_owner(&b, &tree, mail, "Mail", 4) == IM_PEER_OK && named(&tree, mail, "Mail, 12"));
    o.value = 13;
    CHECK(im_info_badge_update(&b, &o, 0) && named(&tree, id, "13"));
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && info.bounds.right == b.bounds.right);
    o.value = IM_INFO_BADGE_NO_VALUE;
    CHECK(im_info_badge_update(&b, &o, 0));
    CHECK(named(&tree, id, ""));
    CHECK(im_info_badge_name_owner(&b, &tree, mail, "Mail", 4) == IM_PEER_OK && named(&tree, mail, "Mail"));
    /* A dot is not an element of its own, and is one again when it gets a number. */
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && !(info.state_flags & IM_PEER_STATE_CONTROL_ELEMENT));
    /* Neither is a letter: WinUI hides it from a screen reader as well. */
    o.letter = '!';
    CHECK(im_info_badge_update(&b, &o, 0) && named(&tree, id, "!"));
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && !(info.state_flags & IM_PEER_STATE_CONTROL_ELEMENT));
    o.value = 14;
    CHECK(im_info_badge_update(&b, &o, 0) && named(&tree, id, "14"));
    CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && info.role == IM_ROLE_TEXT);
    CHECK(info.state_flags & IM_PEER_STATE_CONTROL_ELEMENT);
    /* Failed peer publication during update must leave the badge and peer unchanged. */
    o.value = 7;
    CHECK(im_info_badge_update(&b, &o, 0) && named(&tree, id, "7"));
    im_rect saved_bounds = b.bounds;
    budget tree_heap = {0};
    im_peer_tree fail_tree;
    CHECK(im_peer_tree_init(&fail_tree, (im_allocator){allocate, resize, release, &tree_heap}) == IM_PEER_OK);
    im_peer_id fail_owner, fail_id;
    CHECK(im_peer_create(&fail_tree, IM_PEER_NONE, &owner, &fail_owner) == IM_PEER_OK);
    im_info_badge fb;
    im_info_badge_init(&fb);
    o.value = 7;
    CHECK(im_info_badge_update(&fb, &o, 0));
    CHECK(im_info_badge_attach(&fb, (im_rect){0, 0, D(80), D(40)}, IM_INFO_BADGE_TOP_END, NULL));
    saved_bounds = fb.bounds;
    CHECK(im_info_badge_create_peer(&fb, &fail_tree, fail_owner, &fail_id) == IM_PEER_OK && named(&fail_tree, fail_id, "7"));
    o.value = 99999;
    tree_heap.fail = tree_heap.calls + 1;
    CHECK(!im_info_badge_update(&fb, &o, 0));
    tree_heap.fail = 0;
    CHECK(fb.options.value == 7 && fb.text_len == 1 && !strcmp(fb.text, "7"));
    CHECK(fb.bounds.left == saved_bounds.left && fb.bounds.top == saved_bounds.top &&
          fb.bounds.right == saved_bounds.right && fb.bounds.bottom == saved_bounds.bottom);
    CHECK(named(&fail_tree, fail_id, "7"));
    CHECK(im_peer_get_info(&fail_tree, fail_id, &info) == IM_PEER_OK &&
          info.bounds.left == saved_bounds.left && info.bounds.top == saved_bounds.top &&
          info.bounds.right == saved_bounds.right && info.bounds.bottom == saved_bounds.bottom);
    im_info_badge_destroy(&fb);
    im_peer_tree_destroy(&fail_tree);
    CHECK(!tree_heap.live);
    /* Reentrant peer removal during update must keep the badge detached. */
    im_peer_tree rtree;
    CHECK(im_peer_tree_init(&rtree, a) == IM_PEER_OK);
    im_peer_id rowner, rid;
    CHECK(im_peer_create(&rtree, IM_PEER_NONE, &owner, &rowner) == IM_PEER_OK);
    im_info_badge rb;
    im_info_badge_init(&rb);
    o.value = 5;
    CHECK(im_info_badge_update(&rb, &o, 0));
    CHECK(im_info_badge_create_peer(&rb, &rtree, rowner, &rid) == IM_PEER_OK);
    removal_ctx rctx = {.owner = rowner, .active = true, .fired = false};
    uint64_t rlistener = 0;
    CHECK(im_peer_add_listener(&rtree, remove_on_name_change, &rctx, &rlistener) == IM_PEER_OK);
    o.value = 9;
    CHECK(im_info_badge_update(&rb, &o, 0) && rctx.fired && !rb.tree && !rb.peer);
    im_info_badge_destroy(&rb);
    im_peer_tree_destroy(&rtree);
    CHECK(im_peer_remove(&tree, mail) == IM_PEER_OK && !b.tree && !b.peer); /* the owner went first */
    im_info_badge_destroy(&b);
    im_peer_tree_destroy(&tree);

    CHECK(!heap.live);
    return 0;
}

/* What a listener heard, and what it does at the first event: moves the second peer once more. */
typedef struct heard { int count; im_peer_event_kind kind[16]; im_peer_id peer[16]; im_rect at[16]; im_peer_id second; bool meddles; } heard;
static void hear(im_peer_tree *tree, const im_peer_event *ev, IM_CONTEXT void *ctx) {
    heard *h = ctx;
    if (h->count == 16) return;
    h->kind[h->count] = ev->kind;
    h->peer[h->count] = ev->peer;
    h->at[h->count++] = ev->new_bounds;
    if (h->meddles) {
        h->meddles = false;
        (void)im_peer_set_bounds(tree, h->second, (im_rect){0, 0, D(3), D(3)});
    }
}

/* im_peer_change_all by itself: all or nothing, and what is told is what is so. */
static int changes(void) {
    im_peer_tree tree;
    CHECK(im_peer_tree_init(&tree, (im_allocator){allocate, resize, release, &heap}) == IM_PEER_OK);
    im_peer_desc d = {.role = IM_ROLE_BUTTON, .class_name = "Button", .state_flags = IM_PEER_STATE_ENABLED};
    im_peer_id top, left, right, one, two, gone;
    CHECK(im_peer_create(&tree, IM_PEER_NONE, &d, &top) == IM_PEER_OK && im_peer_create(&tree, top, &d, &left) == IM_PEER_OK);
    CHECK(im_peer_create(&tree, top, &d, &right) == IM_PEER_OK && im_peer_create(&tree, left, &d, &one) == IM_PEER_OK);
    CHECK(im_peer_create(&tree, left, &d, &two) == IM_PEER_OK && im_peer_create(&tree, left, &d, &gone) == IM_PEER_OK);
    CHECK(im_peer_remove(&tree, gone) == IM_PEER_OK);
    heard h = {.second = two};
    uint64_t listener = 0;
    CHECK(im_peer_add_listener(&tree, hear, &h, &listener) == IM_PEER_OK);
    const im_rect box = {0, 0, D(2), D(2)};
    im_peer_change c[2] = {{.peer = one, .what = IM_PEER_CHANGE_CONTENT | IM_PEER_CHANGE_BOUNDS | IM_PEER_CHANGE_PARENT, .bounds = box,
                            .content = "Hello", .content_len = 5, .parent = right},
                           {.peer = gone, .what = IM_PEER_CHANGE_BOUNDS, .bounds = box}};
    const size_t live = heap.live;
    im_peer_info info;
    /* The second is gone, is the first again, would stand below itself, or has children: nothing of the first is kept. */
    for (int i = 0; i < 4; ++i) {
        c[1].peer = i == 0 ? gone : i == 1 ? one : i == 2 ? two : left;
        c[1].what = i < 2 ? IM_PEER_CHANGE_BOUNDS : IM_PEER_CHANGE_PARENT;
        c[1].parent = i == 2 ? two : right;
        CHECK(im_peer_change_all(&tree, c, 2) != IM_PEER_OK && heap.live == live && !h.count && named(&tree, one, ""));
        CHECK(im_peer_get_info(&tree, one, &info) == IM_PEER_OK && info.parent == left && !info.bounds.right);
    }
    /* A move is told to both parents, then the place and the name. */
    CHECK(im_peer_change_all(&tree, c, 1) == IM_PEER_OK && named(&tree, one, "Hello") && h.count == 4);
    CHECK(h.kind[0] == IM_PEER_EVENT_STRUCTURE_CHILD_REMOVED && h.peer[0] == left && h.kind[1] == IM_PEER_EVENT_STRUCTURE_CHILD_ADDED && h.peer[1] == right);
    CHECK(h.peer[2] == one && same(h.at[2], box) && h.peer[3] == one);
    CHECK(im_peer_get_info(&tree, one, &info) == IM_PEER_OK && info.parent == right);
    CHECK(im_peer_change_all(&tree, c, 1) == IM_PEER_OK && h.count == 4); /* nothing new, and nothing told */
    /* A listener that changes the second peer at the news of the first is not told an older place after its own. */
    h.count = 0;
    h.meddles = true;
    c[0].bounds = c[1].bounds = (im_rect){0, 0, D(5), D(5)};
    c[1].peer = two;
    c[1].what = IM_PEER_CHANGE_BOUNDS;
    CHECK(im_peer_change_all(&tree, c, 2) == IM_PEER_OK && h.count == 3 && h.peer[2] == two && h.at[2].right == D(3));
    CHECK(im_peer_get_info(&tree, two, &info) == IM_PEER_OK && info.bounds.right == D(3));
    CHECK(im_peer_change_all(&tree, c, IM_PEER_CHANGES_MAX + 1) == IM_PEER_ERR_INVALID && im_peer_change_all(&tree, NULL, 0) == IM_PEER_OK);
    im_peer_tree_destroy(&tree);
    CHECK(!heap.live);
    /* What the new peer of a badge says about itself is right from its start. */
    for (int i = 0; i < 3; ++i) {
        CHECK(im_peer_tree_init(&tree, (im_allocator){allocate, resize, release, &heap}) == IM_PEER_OK);
        CHECK(im_peer_create(&tree, IM_PEER_NONE, &d, &top) == IM_PEER_OK);
        im_info_badge b;
        im_info_badge_init(&b);
        im_info_badge_options o = plain();
        if (i == 1) o.letter = '!';
        if (i == 2) o.value = 0;
        CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_create_peer(&b, &tree, top, &one) == IM_PEER_OK);
        CHECK(im_peer_get_info(&tree, one, &info) == IM_PEER_OK && !(info.state_flags & IM_PEER_STATE_CONTROL_ELEMENT) == (i < 2));
        im_info_badge_destroy(&b);
        im_peer_tree_destroy(&tree);
    }
    CHECK(!heap.live);
    return 0;
}

/* One update keeps the number, the place and the owner's name together. */
static int names(void) {
    im_allocator a = {allocate, resize, release, &heap};
    im_peer_tree tree;
    CHECK(im_peer_tree_init(&tree, a) == IM_PEER_OK);
    im_peer_desc button = {.role = IM_ROLE_BUTTON, .class_name = "Button", .explicit_name = "Mail",
                           .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT};
    im_peer_id window, mail, news, id;
    CHECK(im_peer_create(&tree, IM_PEER_NONE, &button, &window) == IM_PEER_OK);
    CHECK(im_peer_create(&tree, window, &button, &mail) == IM_PEER_OK && im_peer_create(&tree, window, &button, &news) == IM_PEER_OK);
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    o.value = 12;
    o.most = 99;
    CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_create_peer(&b, &tree, mail, &id) == IM_PEER_OK);
    char mine[] = "Mail";
    CHECK(im_info_badge_name_owner(&b, &tree, mail, mine, 4) == IM_PEER_OK && named(&tree, mail, "Mail, 12"));
    mine[0] = 'X'; /* the badge has a copy */
    static const struct { int32_t value; const char *shown, *owner; } turns[] = {
        {13, "13", "Mail, 13"}, {99, "99", "Mail, 99"}, {100, "99+", "Mail, 100"}, {120, "99+", "Mail, 120"},
        {99999, "99+", "Mail, 99999"}, {INT32_MAX, "99+", "Mail, 2147483647"}, {IM_INFO_BADGE_NO_VALUE, "", "Mail"}, {0, "0", "Mail, 0"}};
    for (size_t i = 0; i < sizeof(turns) / sizeof(*turns); ++i) {
        o.value = turns[i].value;
        CHECK(im_info_badge_update(&b, &o, 0) && named(&tree, id, turns[i].shown) && named(&tree, mail, turns[i].owner));
    }
    o.value = 120;
    o.most = 0; /* without a limit the number is whole, as WinUI's */
    CHECK(im_info_badge_update(&b, &o, 0) && named(&tree, id, "120") && named(&tree, mail, "Mail, 120"));
    /* No memory, at every allocation: the badge, its text and both names stay, and the next try is taken. */
    const im_rect was = b.bounds;
    size_t live = heap.live;
    o.value = 7777;
    bool ok = false;
    size_t tries = 0;
    for (size_t k = 2; !ok; ++k) {
        const size_t i = k / 2;
        heap.stays = k & 1; /* that one call, and then it and all after it */
        CHECK(i < 100);
        heap.calls = 0;
        heap.fail = i;
        ok = im_info_badge_update(&b, &o, 0);
        heap.fail = 0;
        if (ok) break;
        ++tries;
        CHECK(b.options.value == 120 && same(b.bounds, was) && heap.live == live);
        CHECK(named(&tree, id, "120") && named(&tree, mail, "Mail, 120"));
        im_peer_info info;
        CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && same(info.bounds, was));
    }
    CHECK(tries > 6 && named(&tree, id, "7777") && named(&tree, mail, "Mail, 7777"));
    /* A new place needs no new name, and so no memory. */
    heap.calls = 0;
    heap.stays = true;
    CHECK(im_info_badge_attach(&b, (im_rect){0, 0, D(200), D(40)}, IM_INFO_BADGE_TOP_END, NULL) && named(&tree, mail, "Mail, 7777"));
    const size_t place_calls = heap.calls;
    im_peer_info info;
    CHECK(place_calls <= 1 && im_peer_get_info(&tree, id, &info) == IM_PEER_OK && same(info.bounds, b.bounds) && info.parent == mail);
    for (size_t k = 2, done = 0; !done; ++k) {
        const size_t i = k / 2;
        CHECK(i < 100);
        live = heap.live;
        heap.calls = 0;
        heap.stays = k & 1;
        heap.fail = i;
        done = im_info_badge_name_owner(&b, &tree, news, "News", 4) == IM_PEER_OK;
        heap.fail = 0;
        CHECK(im_peer_get_info(&tree, id, &info) == IM_PEER_OK && info.parent == (done ? news : mail));
        if (!done) CHECK(heap.live == live && named(&tree, mail, "Mail, 7777") && named(&tree, news, "Mail"));
    }
    CHECK(named(&tree, news, "News, 7777") && named(&tree, mail, "Mail")); /* the owner before has its own name back */
    /* It stands below the owner that it names, so it cannot be put below another, and the one before may go. */
    CHECK(im_info_badge_create_peer(&b, &tree, mail, &id) == IM_PEER_ERR_INVALID);
    CHECK(im_peer_remove(&tree, mail) == IM_PEER_OK && b.peer == id && named(&tree, news, "News, 7777"));
    CHECK(im_peer_create(&tree, window, &button, &mail) == IM_PEER_OK);
    /* The end gives the name back without any memory. */
    heap.calls = 0;
    heap.fail = 1;
    heap.stays = true;
    im_info_badge_destroy(&b);
    heap.fail = 0;
    heap.stays = false;
    CHECK(named(&tree, news, "News") && !im_peer_is_alive(&tree, id));
    /* The making of a peer without memory leaves none behind, and works afterwards. */
    im_info_badge_init(&b);
    CHECK(im_info_badge_update(&b, &o, 0));
    tries = 0;
    for (size_t i = 1, done = 0; !done; ++i) {
        CHECK(i < 100);
        im_peer_info info;
        live = heap.live;
        heap.calls = 0;
        heap.fail = i;
        done = im_info_badge_create_peer(&b, &tree, mail, &id) == IM_PEER_OK;
        heap.fail = 0;
        CHECK(im_peer_get_info(&tree, mail, &info) == IM_PEER_OK && info.child_count == (done ? 1u : 0u));
        if (!done) { ++tries; CHECK(!b.tree && !b.peer && heap.live == live && b.text_len == 4 && named(&tree, mail, "Mail")); }
    }
    CHECK(tries > 0 && named(&tree, id, "7777"));
    /* The owner goes, and then the tree: the badge has forgotten both. */
    CHECK(im_info_badge_name_owner(&b, &tree, mail, "Mail", 4) == IM_PEER_OK);
    CHECK(im_peer_remove(&tree, mail) == IM_PEER_OK && !b.tree && !b.named_tree && !b.owner_name);
    CHECK(im_info_badge_create_peer(&b, &tree, news, &id) == IM_PEER_OK);
    CHECK(im_info_badge_name_owner(&b, &tree, news, "News", 4) == IM_PEER_OK);
    im_peer_tree_destroy(&tree);
    CHECK(!b.tree && !b.named_tree);
    o.value = 1;
    CHECK(im_info_badge_update(&b, &o, 0));
    im_info_badge_destroy(&b);
    CHECK(!heap.live);
    return 0;
}

/* Ends or changes the badge at the event numbered `at`, and keeps the last that it was told of each peer. */
typedef struct meddler { im_info_badge *badge; im_info_badge_options o; int how, left; bool done; im_peer_id id, mail; char told[2][32]; im_rect at; } meddler;
static void meddle(im_peer_tree *tree, const im_peer_event *ev, IM_CONTEXT void *ctx) {
    meddler *m = ctx;
    (void)tree;
    const bool property = ev->kind == IM_PEER_EVENT_PROPERTY_CHANGED;
    if (property && ev->property == IM_PEER_PROP_NAME && ev->new_text_len < sizeof(m->told[0])) {
        char *to = m->told[ev->peer == m->mail];
        memcpy(to, ev->new_text, ev->new_text_len);
        to[ev->new_text_len] = 0;
    }
    if (property && ev->property == IM_PEER_PROP_BOUNDING_RECT) m->at = ev->new_bounds;
    if (m->left-- != 0) return;
    m->done = true;
    if (m->how == 0) im_info_badge_destroy(m->badge);
    else (void)im_info_badge_update(m->badge, &m->o, 0);
}

/* The badge is ended or changed by the one it tells, at each event of an update, of the first name and of the making of the peer. */
static int listeners(void) {
    im_allocator a = {allocate, resize, release, &heap};
    for (int step = 0; step < 4; ++step)
        for (int how = 0; how < 2; ++how) {
            int events = 0;
            for (bool more = true; more; ++events) {
                im_peer_tree tree;
                CHECK(events < 20 && im_peer_tree_init(&tree, a) == IM_PEER_OK);
                im_peer_desc button = {.role = IM_ROLE_BUTTON, .class_name = "Button", .explicit_name = "Mail",
                                       .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT};
                im_peer_id window, mail, news, id = IM_PEER_NONE;
                CHECK(im_peer_create(&tree, IM_PEER_NONE, &button, &window) == IM_PEER_OK);
                CHECK(im_peer_create(&tree, window, &button, &mail) == IM_PEER_OK && im_peer_create(&tree, window, &button, &news) == IM_PEER_OK);
                im_info_badge b;
                im_info_badge_init(&b);
                im_info_badge_options o = plain();
                o.value = 1;
                CHECK(im_info_badge_update(&b, &o, 0));
                if (step > 0) CHECK(im_info_badge_create_peer(&b, &tree, mail, &id) == IM_PEER_OK);
                if (step > 1) CHECK(im_info_badge_name_owner(&b, &tree, mail, "Mail", 4) == IM_PEER_OK);
                meddler m = {.badge = &b, .o = o, .how = how, .left = events, .id = id, .mail = mail};
                m.o.value = 3;
                uint64_t listener = 0;
                CHECK(im_peer_add_listener(&tree, meddle, &m, &listener) == IM_PEER_OK);
                o.value = 99999;
                const im_peer_result r = step == 0 ? im_info_badge_create_peer(&b, &tree, mail, &id) :
                                         step == 1 ? im_info_badge_name_owner(&b, &tree, mail, "Mail", 4) :
                                         step == 2 ? (im_info_badge_update(&b, &o, 0) ? IM_PEER_OK : IM_PEER_ERR_NO_MEMORY) :
                                         im_info_badge_name_owner(&b, &tree, news, "News", 4);
                more = m.done;
                const bool ended = m.done && how == 0;
                CHECK(r == (step == 0 && ended ? IM_PEER_ERR_REMOVED : IM_PEER_OK));
                const char *count = m.done ? "3" : step == 2 ? "99999" : "1";
                char full[32];
                snprintf(full, sizeof(full), step == 3 ? "News, %s" : "Mail, %s", count);
                if (ended) {
                    im_peer_info info;
                    CHECK(b.width == 0 && !b.tree && !b.owner_name && named(&tree, mail, "Mail") && named(&tree, news, step == 3 ? "News" : "Mail"));
                    CHECK(im_peer_get_info(&tree, window, &info) == IM_PEER_OK && info.child_count == 2);
                    CHECK(im_peer_get_info(&tree, mail, &info) == IM_PEER_OK && !info.child_count);
                    CHECK(im_peer_get_info(&tree, news, &info) == IM_PEER_OK && !info.child_count);
                } else {
                    im_peer_info info;
                    CHECK(named(&tree, id, count) && im_peer_get_info(&tree, id, &info) == IM_PEER_OK && same(info.bounds, b.bounds));
                    CHECK(info.parent == (step == 3 ? news : mail));
                    if (step) CHECK(named(&tree, step == 3 ? news : mail, full) && (step < 3 || named(&tree, mail, "Mail")));
                    /* Nobody is left with an older number than the badge has. */
                    if (step == 2) CHECK(!strcmp(m.told[0], count) && !strcmp(m.told[1], full) && (same(m.at, b.bounds) || m.done));
                }
                im_info_badge_destroy(&b);
                im_peer_tree_destroy(&tree);
                CHECK(!heap.live);
            }
            CHECK(events > (step == 2 ? 3 : 1)); /* each event had its turn, and then none */
        }
    /* The owner's action ends the badge. */
    im_info_badge b;
    im_info_badge_init(&b);
    im_info_badge_options o = plain();
    o.value = 1;
    CHECK(im_info_badge_update(&b, &o, 0));
    b.owner = ends_it;
    b.ctx = &b;
    im_input_event e = {.kind = IM_INPUT_POINTER_DOWN, .dev_x = D(8), .dev_y = D(8)};
    CHECK(im_info_badge_input(&b, &e, IM_ONE));
    e.kind = IM_INPUT_POINTER_UP;
    CHECK(im_info_badge_input(&b, &e, IM_ONE) && b.width == 0 && !b.owner && !b.pressed);
    CHECK(!im_info_badge_input(&b, &e, IM_ONE));
    /* WinUI's template has no storyboard, so a change of state is over at once, with and without reduced animation. */
    im_info_badge_init(&b);
    CHECK(im_info_badge_update(&b, &o, 1000) && in_state(&b, "Value"));
    o.value = IM_INFO_BADGE_NO_VALUE;
    CHECK(im_info_badge_update(&b, &o, 1000) && in_state(&b, "Dot") && b.width == D(4));
    im_info_badge_destroy(&b);
    return 0;
}

/* Each badge of the gallery page, against the same badge drawn by itself. */
static int page_badges(void) {
    static uint32_t alone[640 * 320];
    for (int rtl = 0; rtl < 2; ++rtl) {
        im_palette p = {IM_DARK, {0}};
        for (size_t i = 0; i < sizeof(p.slot) / sizeof(*p.slot); ++i) p.slot[i] = 0xFF000000u | (uint32_t)(i * 0x35B1D7u & 0xFFFFFFu);
        im_surface s = {pixels, 640, 320, 640, p, 2 * IM_ONE, NULL, NULL, NULL, false}, t = s;
        t.pixels = alone;
        for (size_t i = 0; i < 640u * 320u; ++i) pixels[i] = 0x123456;
        CHECK(gallery_page_info_badge(&p, &s, &font, (im_allocator){allocate, resize, release, &heap}, rtl != 0) == 28);
        for (int n = 0; n < 28; ++n) {
            im_info_badge b;
            im_info_badge_init(&b);
            im_info_badge_options o = plain();
            o.palette = p;
            o.flow_rtl = rtl != 0;
            im_rect owner = {D(176), D(16), D(296), D(80)};
            im_fixed margin[4] = {0};
            int corner = n - 24, kind = n / 4, what = n % 4;
            const bool on_element = n >= 24;
            if (on_element) {
                o.kind = IM_INFO_BADGE_CRITICAL;
                o.value = 128;
                o.most = 99;
            } else {
                o.kind = (im_info_badge_kind)kind;
                if (what == 1) o.value = 3 + 9 * kind;
                if (what == 2) { o.icon = IM_ICON_ACCEPT; o.symbol = kind != 0; }
                if (what == 3) o.letter = '!';
                owner = (im_rect){D(40 * what), D(24 * kind), D(40 * what + 40), D(24 * kind + 24)};
                for (int i = 0; i < 4; ++i) margin[i] = D(4);
                corner = IM_INFO_BADGE_TOP_START;
            }
            for (size_t i = 0; i < 640u * 320u; ++i) alone[i] = 0x123456;
            if (on_element) im_fill(&t, (im_rect){D(352), D(32), D(592), D(160)}, (im_radii){D(8), D(8), D(8), D(8)}, IM_BRUSH_ButtonBackground);
            CHECK(im_info_badge_update(&b, &o, 0) && im_info_badge_attach(&b, owner, (im_info_badge_corner)corner, margin));
            CHECK(im_info_badge_draw(&b, &t));
            static const char *const states[] = {"Dot", "Value", "Icon", "FontIcon"};
            if (on_element) CHECK(b.text_len == 3 && !memcmp(b.text, "99+", 3));
            else if (what != 2) CHECK(in_state(&b, states[what]));
            int colours = 0;
            uint32_t first = 0;
            for (int y = 2 * (b.bounds.top / IM_ONE); y < 2 * (b.bounds.bottom / IM_ONE); ++y)
                for (int x = 2 * (b.bounds.left / IM_ONE); x < 2 * (b.bounds.right / IM_ONE); ++x) {
                    CHECK(pixels[y * 640 + x] == alone[y * 640 + x]);
                    if (alone[y * 640 + x] == 0x123456) continue;
                    if (!colours) { first = alone[y * 640 + x]; colours = 1; }
                    else if (alone[y * 640 + x] != first) colours = 2;
                }
            CHECK(colours == 2 || (!on_element && what == 0 && colours)); /* only a dot has nothing on it */
            im_info_badge_destroy(&b);
        }
    }
    CHECK(!heap.live);
    return 0;
}

static int page(void) {
    for (int theme = IM_DARK; theme <= IM_CONTRAST; ++theme) {
        for (int rtl = 0; rtl < 2; ++rtl) {
            im_palette p = {(im_theme)theme, {0}};
            for (size_t i = 0; i < sizeof(p.slot) / sizeof(*p.slot); ++i) p.slot[i] = 0xFF4080C0u;
            im_surface s = {pixels, 640, 320, 640, p, 2 * IM_ONE, NULL, NULL, NULL, false};
            for (size_t i = 0; i < 640u * 320u; ++i) pixels[i] = 0x123456;
            CHECK(gallery_page_info_badge(&p, &s, &font, (im_allocator){allocate, resize, release, &heap}, rtl != 0) == 28);
            /* The middle of the dot of each kind has a colour of its own, and in the contrast theme at least some colour. */
            uint32_t seen[6];
            for (int k = 0; k < 6; ++k) {
                int x = rtl ? 2 * (40 - 6) : 2 * 6;
                seen[k] = pixels[(2 * (24 * k + 6)) * 640 + x] & 0xFFFFFFu;
                CHECK(seen[k] != 0x123456);
            }
            if (theme != IM_CONTRAST) CHECK(seen[3] != seen[4] && seen[4] != seen[5] && seen[2] != seen[3]);
        }
    }

    CHECK(!heap.live);
    return 0;
}

static int check_plate_box(const uint32_t *buf, int stride, int w, int h,
                           int x0, int y0, int x1, int y1,
                           uint32_t plate_rgb, uint32_t canvas_rgb, uint32_t forbid_rgb,
                           bool require_ink, bool require_plate) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > w) x1 = w;
    if (y1 > h) y1 = h;
    bool saw_plate = false, saw_ink = false;
    for (int y = y0; y < y1; ++y) {
        for (int x = x0; x < x1; ++x) {
            uint32_t rgb = buf[y * stride + x] & 0xFFFFFFu;
            if (rgb == canvas_rgb) {
                fprintf(stderr, "canvas pixel exposed at (%d,%d)\n", x, y);
                return 1;
            }
            if (forbid_rgb != 0xFFFFFFFFu && rgb == forbid_rgb) {
                fprintf(stderr, "badge fill pixel %06X exposed at (%d,%d)\n", forbid_rgb, x, y);
                return 1;
            }
            if (rgb == plate_rgb) saw_plate = true;
            else if (rgb != forbid_rgb) {
                int r = (rgb >> 16) & 0xFF, g = (rgb >> 8) & 0xFF, bl = rgb & 0xFF;
                if (r > 0x80 && g > 0x80 && bl > 0x80) saw_ink = true;
            }
        }
    }
    if ((require_plate && !saw_plate) || (require_ink && !saw_ink)) {
        fprintf(stderr, "plate=%d(need %d) ink=%d(need %d) box=%d,%d..%d,%d\n",
                saw_plate, require_plate, saw_ink, require_ink, x0, y0, x1, y1);
        return 1;
    }
    return 0;
}

static int compare_symbol_ref(const im_info_badge *b, const im_palette *p, im_fixed scale,
                              const im_transform *tr, int w, int h,
                              enum im_brush_id bg_brush,
                              uint32_t plate_argb, uint32_t fg_argb, im_icon_id icon) {
    static uint32_t got[128 * 128], ref[128 * 128];
    if (w * h > 128 * 128) return 1;
    for (int k = 0; k < w * h; ++k) got[k] = 0xFF123456u;
    im_surface sg = {.pixels = got, .width = w, .height = h, .stride = w, .palette = *p, .scale = scale, .transform = tr};
    CHECK(im_info_badge_draw(b, &sg));

    im_rect c = {b->bounds.left + b->content.left, b->bounds.top + b->content.top,
                 b->bounds.left + b->content.right, b->bounds.top + b->content.bottom};
    for (int k = 0; k < w * h; ++k) ref[k] = 0xFF123456u;
    im_surface sr = {.pixels = ref, .width = w, .height = h, .stride = w, .palette = *p, .scale = scale, .transform = tr};
    im_rect r_pill = tr ? b->bounds : (im_rect){
        (im_fixed)(((int64_t)b->bounds.left * scale + IM_ONE / 2) / IM_ONE),
        (im_fixed)(((int64_t)b->bounds.top * scale + IM_ONE / 2) / IM_ONE),
        (im_fixed)(((int64_t)b->bounds.right * scale + IM_ONE / 2) / IM_ONE),
        (im_fixed)(((int64_t)b->bounds.bottom * scale + IM_ONE / 2) / IM_ONE)};
    im_fixed rad = (r_pill.bottom - r_pill.top) / 2;
    im_fill(&sr, r_pill, (im_radii){rad, rad, rad, rad}, bg_brush);
    if (tr) {
        im_fill_argb(&sr, c, (im_radii){0}, plate_argb);
    } else {
        int64_t l = ((int64_t)c.left * scale + IM_ONE / 2) / IM_ONE;
        int64_t t = ((int64_t)c.top * scale + IM_ONE / 2) / IM_ONE;
        int64_t r = ((int64_t)c.right * scale + IM_ONE / 2) / IM_ONE;
        int64_t bt = ((int64_t)c.bottom * scale + IM_ONE / 2) / IM_ONE;
        im_rect pr = {(im_fixed)l, (im_fixed)t, (im_fixed)r, (im_fixed)bt};
        im_fill_argb(&sr, pr, (im_radii){0}, plate_argb);
    }
    CHECK(im_icon_draw(&sr, b->options.alloc, icon, IM_ICON_REGULAR, c, fg_argb, fg_argb, b->options.flow_rtl));

    /* Compare every pixel on the full surface AND verify glyph drew visible ink distinct from plate. */
    int diffs = 0;
    for (int k = 0; k < w * h; ++k) {
        if (got[k] != ref[k]) diffs++;
    }
    bool saw_plate = false, saw_ink = false;
    int px0, py0, px1, py1;
    if (tr) {
        px0 = (int)(((int64_t)c.left * scale + IM_ONE / 2) / IM_ONE) / IM_ONE;
        py0 = (int)(((int64_t)c.top * scale + IM_ONE / 2) / IM_ONE) / IM_ONE;
        px1 = (int)(((int64_t)c.right * scale + IM_ONE / 2) / IM_ONE + IM_ONE - 1) / IM_ONE;
        py1 = (int)(((int64_t)c.bottom * scale + IM_ONE / 2) / IM_ONE + IM_ONE - 1) / IM_ONE;
    } else {
        int64_t l = ((int64_t)c.left * scale + IM_ONE / 2) / IM_ONE;
        int64_t t = ((int64_t)c.top * scale + IM_ONE / 2) / IM_ONE;
        int64_t r = ((int64_t)c.right * scale + IM_ONE / 2) / IM_ONE;
        int64_t bt = ((int64_t)c.bottom * scale + IM_ONE / 2) / IM_ONE;
        px0 = (int)(l >> 16);
        py0 = (int)(t >> 16);
        px1 = (int)((r + IM_ONE - 1) >> 16);
        py1 = (int)((bt + IM_ONE - 1) >> 16);
    }
    if (px0 < 0) px0 = 0;
    if (py0 < 0) py0 = 0;
    if (px1 > w) px1 = w;
    if (py1 > h) py1 = h;
    for (int y = py0; y < py1; ++y) {
        for (int x = px0; x < px1; ++x) {
            uint32_t rgb = got[y * w + x] & 0xFFFFFFu;
            if (rgb == (plate_argb & 0xFFFFFFu)) saw_plate = true;
            else if (rgb != 0x123456u) {
                int red = (rgb >> 16) & 0xFF, g = (rgb >> 8) & 0xFF, bl = rgb & 0xFF;
                if (red > 0x80 && g > 0x80 && bl > 0x80) saw_ink = true;
            }
        }
    }
    if (diffs || !saw_plate || !saw_ink) {
        fprintf(stderr, "symbol ref diffs=%d saw_plate=%d saw_ink=%d box=%d,%d..%d,%d\n",
                diffs, saw_plate, saw_ink, px0, py0, px1, py1);
        return 1;
    }
    return 0;
}

static int contrast_backplate(void) {
    im_palette p = {IM_CONTRAST, {0}};
    p.slot[IM_SLOT_COLOR_WINDOW] = 0xFF102030u;
    p.slot[IM_SLOT_COLOR_WINDOW_TEXT] = 0xFFF0F0F0u;
    p.slot[IM_SLOT_COLOR_HIGHLIGHT] = 0xFF00C0FFu;
    p.slot[IM_SLOT_COLOR_HIGHLIGHT_TEXT] = 0xFF000000u;

    /* 1. Value badge over COLOR_HIGHLIGHT (0x00C0FF): zero badge-fill or canvas pixels inside plate. */
    {
        im_info_badge b;
        im_info_badge_init(&b);
        im_info_badge_options o = plain();
        o.palette = p;
        o.value = 42;
        CHECK(im_info_badge_update(&b, &o, 0));
        im_rect owner = {D(8), D(8), D(8) + b.width, D(8) + b.height};
        CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL));
        im_surface s = {pixels, 64, 64, 64, p, IM_ONE, NULL, NULL, NULL, false};
        for (size_t k = 0; k < 64u * 64u; ++k) pixels[k] = 0xFF123456u;
        CHECK(im_info_badge_draw(&b, &s));
        int x0 = (b.bounds.left + b.content.left) / IM_ONE;
        int y0 = (b.bounds.top + b.content.top + IM_ONE / 2 + IM_ONE - 1) / IM_ONE;
        int x1 = (b.bounds.left + b.content.right) / IM_ONE;
        int y1 = (b.bounds.top + b.content.bottom + IM_ONE / 2) / IM_ONE;
        CHECK(!check_plate_box(pixels, 64, 64, 64, x0, y0, x1, y1, 0x102030u, 0x123456u, 0x00C0FFu, true, true));
        im_info_badge_destroy(&b);
    }

    /* 2. Symbol badges (Attention & Critical) at 100%, 150% fractional origin, RTL, negative origin/clip, and transformed surface. */
    const struct { im_info_badge_kind kind; enum im_brush_id brush; im_icon_id icon; im_fixed ox, oy, scale; bool rtl, use_tr; } sym_cases[] = {
        {IM_INFO_BADGE_ATTENTION, IM_BRUSH_SystemFillColorAttentionBrush, IM_ICON_ASTERISK, D(8), D(8), IM_ONE, false, false},
        {IM_INFO_BADGE_CRITICAL, IM_BRUSH_SystemFillColorCriticalBrush, IM_ICON_CANCEL, D(8), D(8), IM_ONE, false, false},
        {IM_INFO_BADGE_ATTENTION, IM_BRUSH_SystemFillColorAttentionBrush, IM_ICON_ASTERISK, D(8) + IM_ONE / 3, D(8) + IM_ONE / 4, IM_ONE * 3 / 2, false, false},
        {IM_INFO_BADGE_CRITICAL, IM_BRUSH_SystemFillColorCriticalBrush, IM_ICON_CANCEL, D(8) + IM_ONE / 2, D(8) + IM_ONE / 3, IM_ONE * 3 / 2, true, false},
        {IM_INFO_BADGE_CRITICAL, IM_BRUSH_SystemFillColorCriticalBrush, IM_ICON_CANCEL, -D(6), -D(6), IM_ONE, false, false},
        {IM_INFO_BADGE_ATTENTION, IM_BRUSH_SystemFillColorAttentionBrush, IM_ICON_ASTERISK, D(8), D(8), IM_ONE * 3 / 2, false, true},
    };
    for (size_t i = 0; i < sizeof(sym_cases) / sizeof(sym_cases[0]); ++i) {
        im_info_badge b;
        im_info_badge_init(&b);
        im_info_badge_options o = plain();
        o.palette = p;
        o.kind = sym_cases[i].kind;
        o.symbol = true;
        o.flow_rtl = sym_cases[i].rtl;
        CHECK(im_info_badge_update(&b, &o, 0));
        im_rect owner = {sym_cases[i].ox, sym_cases[i].oy, sym_cases[i].ox + b.width, sym_cases[i].oy + b.height};
        CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL));
        im_transform tr = im_transform_scale(sym_cases[i].scale, sym_cases[i].scale);
        CHECK(!compare_symbol_ref(&b, &p, sym_cases[i].scale, sym_cases[i].use_tr ? &tr : NULL,
                                  64, 64, sym_cases[i].brush, 0xFF102030u, 0xFFF0F0F0u, sym_cases[i].icon));
        im_info_badge_destroy(&b);
    }

    /* 3. Transformed surface must NOT double-scale the plate past the 1.5x content box. */
    {
        im_info_badge b;
        im_info_badge_init(&b);
        im_info_badge_options o = plain();
        o.palette = p;
        o.kind = IM_INFO_BADGE_ATTENTION;
        o.symbol = true;
        CHECK(im_info_badge_update(&b, &o, 0));
        im_rect owner = {D(8), D(8), D(8) + b.width, D(8) + b.height};
        CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL));
        im_transform tr = im_transform_scale(IM_ONE * 3 / 2, IM_ONE * 3 / 2);
        im_surface s = {.pixels = pixels, .width = 96, .height = 96, .stride = 96, .palette = p, .scale = IM_ONE * 3 / 2, .transform = &tr};
        for (size_t k = 0; k < 96u * 96u; ++k) pixels[k] = 0xFF123456u;
        CHECK(im_info_badge_draw(&b, &s));
        /* Neither pill nor plate may double-scale past the 1.5x bounds. */
        int far_x = (int)((int64_t)b.bounds.right * 3 / 2 / IM_ONE) + 4;
        int far_y = (int)((int64_t)b.bounds.bottom * 3 / 2 / IM_ONE) + 4;
        CHECK(far_x < 96 && far_y < 96 && (pixels[far_y * 96 + far_x] & 0xFFFFFFu) == 0x123456u);
        im_rect c = {b.bounds.left + b.content.left, b.bounds.top + b.content.top,
                     b.bounds.left + b.content.right, b.bounds.top + b.content.bottom};
        int px0 = (int)(((int64_t)c.left * 3 / 2) / IM_ONE) - 1;
        int py0 = (int)(((int64_t)c.top * 3 / 2) / IM_ONE) - 1;
        int px1 = (int)(((int64_t)c.right * 3 / 2 + IM_ONE - 1) / IM_ONE) + 1;
        int py1 = (int)(((int64_t)c.bottom * 3 / 2 + IM_ONE - 1) / IM_ONE) + 1;
        for (int y = 0; y < 96; ++y) {
            for (int x = 0; x < 96; ++x) {
                if (x >= px0 && x < px1 && y >= py0 && y < py1) continue;
                if ((pixels[y * 96 + x] & 0xFFFFFFu) == 0x102030u) {
                    fprintf(stderr, "plate leaked outside 1.5x content box at (%d,%d), box=%d,%d..%d,%d\n",
                            x, y, px0, py0, px1, py1);
                    im_info_badge_destroy(&b);
                    return 1;
                }
            }
        }
        im_info_badge_destroy(&b);
    }

    /* 4. Transformed Value ('42') and Letter ('A') badges: 150% scale transform and (10, 6) translation transform. */
    {
        const struct {
            int32_t value;
            uint32_t letter;
            im_fixed scale;
            im_fixed tx_dip, ty_dip;
            bool is_translate;
        } text_tr_cases[] = {
            {42, 0u, IM_ONE * 3 / 2, 0, 0, false},
            {IM_INFO_BADGE_NO_VALUE, 'A', IM_ONE * 3 / 2, 0, 0, false},
            {42, 0u, IM_ONE, D(10), D(6), true},
            {IM_INFO_BADGE_NO_VALUE, 'A', IM_ONE, D(10), D(6), true},
        };
        static uint32_t got[128 * 128], ref[128 * 128];
        for (size_t i = 0; i < sizeof(text_tr_cases) / sizeof(text_tr_cases[0]); ++i) {
            im_info_badge b;
            im_info_badge_init(&b);
            im_info_badge_options o = plain();
            o.palette = p;
            o.kind = IM_INFO_BADGE_DEFAULT;
            o.value = text_tr_cases[i].value;
            o.letter = text_tr_cases[i].letter;
            CHECK(im_info_badge_update(&b, &o, 0));
            im_rect owner = {D(8), D(8), D(8) + b.width, D(8) + b.height};
            CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL));

            im_transform tr = text_tr_cases[i].is_translate
                ? im_transform_translate(text_tr_cases[i].tx_dip, text_tr_cases[i].ty_dip)
                : im_transform_scale(text_tr_cases[i].scale, text_tr_cases[i].scale);

            for (int k = 0; k < 96 * 96; ++k) got[k] = ref[k] = 0xFF123456u;
            im_surface sg = {.pixels = got, .width = 96, .height = 96, .stride = 96,
                             .palette = p, .scale = text_tr_cases[i].scale, .transform = &tr};
            CHECK(im_info_badge_draw(&b, &sg));

            im_surface sr = {.pixels = ref, .width = 96, .height = 96, .stride = 96,
                             .palette = p, .scale = text_tr_cases[i].scale, .transform = &tr};
            im_fixed rad = (b.bounds.bottom - b.bounds.top) / 2;
            im_fill(&sr, b.bounds, (im_radii){rad, rad, rad, rad}, IM_BRUSH_InfoBadgeBackground);
            im_rect c = {b.bounds.left + b.content.left, b.bounds.top + b.content.top,
                         b.bounds.left + b.content.right, b.bounds.top + b.content.bottom};
            im_fixed sz = im_value(&p, IM_VALUE_InfoBadgeValueFontSize)[0];
            if (o.value < 0) {
                int32_t units = (int32_t)font.metrics.ascent - (int32_t)font.metrics.descent + (int32_t)font.metrics.line_gap;
                im_fixed line = (im_fixed)(((int64_t)im_font_scale_units(&font, units > 0 ? units : font.hhea_height, 20 * IM_ONE) + IM_ONE - 1) / IM_ONE * IM_ONE);
                sz = (im_fixed)((int64_t)20 * IM_ONE * (c.bottom - c.top) / line);
            }
            im_text_style ts = {.font = &font, .font_size = sz, .wrap = IM_TEXT_NO_WRAP, .kerning = true,
                                .line_height = o.value < 0 ? 0 : im_font_scale_units(&font, font.hhea_height, sz),
                                .color = p.slot[IM_SLOT_COLOR_WINDOW_TEXT]};
            im_text_layout lay;
            CHECK(im_text_layout_build(&lay, o.alloc, b.text, b.text_len, &ts));
            im_fixed half = o.value >= 0 ? IM_ONE / 2 : 0;
            im_fill_argb(&sr, (im_rect){c.left, c.top + half, c.right, c.bottom + half},
                         (im_radii){0}, p.slot[IM_SLOT_COLOR_WINDOW]);
            CHECK(im_text_layout_draw(&sr, o.alloc, &lay, &ts, c.left, c.top));
            im_text_layout_destroy(&lay);

            int diffs = 0;
            bool saw_plate = false, saw_ink = false;
            for (int k = 0; k < 96 * 96; ++k) {
                if (got[k] != ref[k]) diffs++;
                uint32_t rgb = got[k] & 0xFFFFFFu;
                if (rgb == 0x102030u) saw_plate = true;
                else if (rgb != 0x123456u && rgb != 0x00C0FFu) {
                    int red = (rgb >> 16) & 0xFF, g = (rgb >> 8) & 0xFF, bl = rgb & 0xFF;
                    if (red > 0x80 && g > 0x80 && bl > 0x80) saw_ink = true;
                }
            }
            if (diffs || !saw_plate || !saw_ink) {
                fprintf(stderr, "transformed text case %zu: diffs=%d plate=%d ink=%d\n",
                        i, diffs, saw_plate, saw_ink);
                im_info_badge_destroy(&b);
                return 1;
            }
            if (text_tr_cases[i].is_translate) {
                /* Original untranslated origin (8,8) must remain untouched canvas 0x123456. */
                CHECK((got[10 * 96 + 10] & 0xFFFFFFu) == 0x123456u);
            } else {
                /* Outside 1.5x pill must remain untouched canvas 0x123456. */
                int far_x = (int)((int64_t)b.bounds.right * 3 / 2 / IM_ONE) + 4;
                int far_y = (int)((int64_t)b.bounds.bottom * 3 / 2 / IM_ONE) + 4;
                CHECK(far_x < 96 && far_y < 96 && (got[far_y * 96 + far_x] & 0xFFFFFFu) == 0x123456u);
            }
            im_info_badge_destroy(&b);
        }
    }

    /* 5. Exclusions: Dot badge and caller-supplied (!o->symbol) icon draw NO COLOR_WINDOW backplate. */
    for (int ex = 0; ex < 2; ++ex) {
        im_info_badge b;
        im_info_badge_init(&b);
        im_info_badge_options o = plain();
        o.palette = p;
        o.kind = IM_INFO_BADGE_DEFAULT;
        if (ex == 1) o.icon = IM_ICON_ACCEPT;
        CHECK(im_info_badge_update(&b, &o, 0));
        im_rect owner = {D(8), D(8), D(8) + b.width, D(8) + b.height};
        CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL));
        im_surface s = {pixels, 64, 64, 64, p, IM_ONE, NULL, NULL, NULL, false};
        for (size_t k = 0; k < 64u * 64u; ++k) pixels[k] = 0xFF123456u;
        CHECK(im_info_badge_draw(&b, &s));
        for (size_t k = 0; k < 64u * 64u; ++k) {
            if ((pixels[k] & 0xFFFFFFu) == 0x102030u) {
                fprintf(stderr, "exclusion %d unexpectedly drew COLOR_WINDOW plate at %zu\n", ex, k);
                im_info_badge_destroy(&b);
                return 1;
            }
        }
        im_info_badge_destroy(&b);
    }

    /* 6. Contrast Value badge at 150% and 300%: top rounded pill cap retains pill fill ink (not erased by plate). */
    {
        const im_fixed scales[] = {IM_ONE * 3 / 2, IM_ONE * 3};
        for (size_t i = 0; i < 2; ++i) {
            im_fixed sc = scales[i];
            int cw = 128, ch = 128;
            static uint32_t cap_buf[128 * 128];
            for (int k = 0; k < cw * ch; ++k) cap_buf[k] = 0xFF123456u;
            im_info_badge b;
            im_info_badge_init(&b);
            im_info_badge_options o = plain();
            o.palette = p;
            o.kind = IM_INFO_BADGE_CRITICAL;
            o.value = 7;
            CHECK(im_info_badge_update(&b, &o, 0));
            im_rect owner = {D(10), D(10), D(10) + b.width, D(10) + b.height};
            CHECK(im_info_badge_attach(&b, owner, IM_INFO_BADGE_TOP_START, NULL));
            im_surface s = {cap_buf, cw, ch, cw, p, sc, NULL, NULL, NULL, false};
            CHECK(im_info_badge_draw(&b, &s));
            int top_y = (int)(((int64_t)b.bounds.top * sc + IM_ONE / 2) / IM_ONE / IM_ONE);
            int left_x = (int)(((int64_t)b.bounds.left * sc + IM_ONE / 2) / IM_ONE / IM_ONE);
            int right_x = (int)(((int64_t)b.bounds.right * sc + IM_ONE / 2) / IM_ONE / IM_ONE);
            bool saw_cap_fill = false, saw_plate = false, cap_erased = false;
            for (int x = left_x; x < right_x; ++x) {
                uint32_t rgb = cap_buf[top_y * cw + x] & 0xFFFFFFu;
                if (rgb == 0x102030u) cap_erased = true;
                else if (rgb != 0x123456u) saw_cap_fill = true;
            }
            int plate_y = (int)(((int64_t)(b.bounds.top + b.content.top + IM_ONE) * sc + IM_ONE / 2) / IM_ONE / IM_ONE);
            for (int x = left_x; plate_y < ch && x < right_x; ++x) {
                if ((cap_buf[plate_y * cw + x] & 0xFFFFFFu) == 0x102030u) saw_plate = true;
            }
            if (cap_erased || !saw_cap_fill || !saw_plate) {
                fprintf(stderr, "cap check scale=%d top_y=%d plate_y=%d erased=%d cap=%d plate=%d\n",
                        sc, top_y, plate_y, cap_erased, saw_cap_fill, saw_plate);
                im_info_badge_destroy(&b);
                return 1;
            }
            im_info_badge_destroy(&b);
        }
    }

    CHECK(!heap.live);
    return 0;
}

int main(int argc, char **argv) {
    static unsigned char data[1536 * 1024];
    FILE *f = argc == 2 ? fopen(argv[1], "rb") : NULL;
    CHECK(f);
    size_t n = fread(data, 1, sizeof(data), f);
    fclose(f);
    CHECK(im_font_init(&font, data, n));
    CHECK(!strcmp(im_template_info_badge(), IM_INFO_BADGE_TEMPLATE_KEY));
    CHECK(!strcmp(im_template_info_badge(), im_templates[IM_TEMPLATE_INFO_BADGE].key));
    return sizes() || refusals() || unknown() || corners() || owners() || input() || automation() || changes() || names() || listeners() || page() || page_badges() || contrast_backplate();
}
