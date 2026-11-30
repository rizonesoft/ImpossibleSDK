/* Draws every case of the reference program (16 button/accent cases and 10
   radius probes) and writes the raw BGRA pixels to standard output. Seven
   8-hex-digit ARGB accent shades may be passed on the command line (matching
   cases.json["accents"]); otherwise accents.h supplies the defaults. */
#include <impossible/base.h>
#include <windows.h>
#include "button.h"
#include "gradient.h"
#include "layer.h"
#include "layout.h"
#include "path.h"
#include "states.h"
#include "tree.h"
#include "accents.h"

enum { MAX_W = 160, MAX_H = 128 };
static uint32_t pixels[MAX_W * MAX_H];

static int hex_digit(wchar_t c) {
    if (c >= L'0' && c <= L'9') return c - L'0';
    if (c >= L'A' && c <= L'F') return 10 + (c - L'A');
    if (c >= L'a' && c <= L'f') return 10 + (c - L'a');
    return -1;
}

/* Returns 1 if 7 valid accent args were parsed, 0 if no args were passed, -1 if malformed. */
static int parse_accents(uint32_t out[7]) {
    const wchar_t *p = GetCommandLineW();
    if (!p) return 0;
    /* Skip executable name (quoted or unquoted). */
    while (*p == L' ' || *p == L'\t') p++;
    if (*p == L'"') {
        p++;
        while (*p && *p != L'"') p++;
        if (*p == L'"') p++;
    } else {
        while (*p && *p != L' ' && *p != L'\t') p++;
    }
    while (*p == L' ' || *p == L'\t') p++;
    if (!*p) return 0;
    uint32_t parsed[7];
    for (int i = 0; i < 7; i++) {
        while (*p == L' ' || *p == L'\t') p++;
        uint32_t value = 0;
        for (int j = 0; j < 8; j++) {
            int d = hex_digit(p[j]);
            if (d < 0) return -1;
            value = (value << 4) | (uint32_t)d;
        }
        p += 8;
        if (*p && *p != L' ' && *p != L'\t') return -1;
        parsed[i] = value;
    }
    while (*p == L' ' || *p == L'\t') p++;
    if (*p) return -1;
    for (int i = 0; i < 7; i++) out[i] = parsed[i];
    return 1;
}

static bool write_all(HANDLE out, const void *data, size_t size) {
    const uint8_t *bytes = (const uint8_t *)data;
    while (size > 0) {
        DWORD chunk = size > 65536 ? 65536 : (DWORD)size;
        DWORD done = 0;
        if (!WriteFile(out, bytes, chunk, &done, NULL) || done == 0) return false;
        bytes += done;
        size -= done;
    }
    return true;
}

static uint8_t shot_arena[512 * 1024];
static size_t shot_arena_used = 0;

static void *sa_alloc(void *ctx, size_t size) {
    (void)ctx;
    size = (size + 7u) & ~(size_t)7u;
    if (shot_arena_used + size > sizeof(shot_arena)) return NULL;
    void *p = &shot_arena[shot_arena_used];
    shot_arena_used += size;
    return p;
}

static void *sa_realloc(void *ctx, void *ptr, size_t old_size, size_t new_size) {
    void *n = sa_alloc(ctx, new_size);
    if (!n) return NULL;
    if (ptr && old_size > 0) {
        size_t c = old_size < new_size ? old_size : new_size;
        uint8_t *d = (uint8_t *)n;
        const uint8_t *s = (const uint8_t *)ptr;
        for (size_t i = 0; i < c; i++) d[i] = s[i];
    }
    return n;
}

static void sa_free(void *ctx, void *ptr, size_t size) {
    (void)ctx; (void)ptr; (void)size;
}

static int emit_clip_shots(HANDLE out) {
    static uint32_t big[192 * 192];
    static const struct { int num, den; } scales[4] = {{1, 1}, {3, 2}, {2, 1}, {3, 1}};
    im_allocator alloc = {sa_alloc, sa_realloc, sa_free, NULL};
    im_radii sq = {0, 0, 0, 0};

    /* 1. Oversized white fill clipped to rounded 48x48 r=8 centered in 64x64 at 100%, 150%, 200%, 300%. */
    for (int i = 0; i < 4; i++) {
        int w = 64 * scales[i].num / scales[i].den;
        int h = 64 * scales[i].num / scales[i].den;
        int bw = 48 * scales[i].num / scales[i].den;
        int bh = 48 * scales[i].num / scales[i].den;
        int left = (w - bw) / 2, top = (h - bh) / 2;
        im_fixed sc = (im_fixed)((int64_t)IM_ONE * scales[i].num / scales[i].den);
        im_fixed rad = (im_fixed)(8LL * sc);
        im_surface s = {big, w, h, w, {IM_DARK, {0}}, sc, NULL, NULL};
        for (int p = 0; p < w * h; p++) big[p] = 0;
        shot_arena_used = 0;
        im_layer_ctx ctx;
        if (!im_layer_init(&ctx, &s, alloc, sizeof(shot_arena))) return 1;
        if (!im_layer_push_clip_rounded(&ctx, (im_rect){left * IM_ONE, top * IM_ONE, (left + bw) * IM_ONE, (top + bh) * IM_ONE}, (im_radii){rad, rad, rad, rad})) return 1;
        im_fill_argb(&s, (im_rect){0, 0, w * IM_ONE, h * IM_ONE}, sq, 0xFFFFFFFF);
        im_layer_pop_clip(&ctx);
        im_layer_destroy(&ctx);
        if (!write_all(out, big, (size_t)w * (size_t)h * 4)) return 1;
    }

    /* 2. Clip + group-opacity scene at 100%, 150%, 200%, 300% (64x64 logical). */
    for (int i = 0; i < 4; i++) {
        int w = 64 * scales[i].num / scales[i].den;
        int h = 64 * scales[i].num / scales[i].den;
        im_fixed sc = (im_fixed)((int64_t)IM_ONE * scales[i].num / scales[i].den);
        im_fixed rad = (im_fixed)(8LL * sc);
        im_surface s = {big, w, h, w, {IM_DARK, {0}}, sc, NULL, NULL};
        for (int p = 0; p < w * h; p++) big[p] = 0x00202020;
        shot_arena_used = 0;
        im_layer_ctx ctx;
        if (!im_layer_init(&ctx, &s, alloc, sizeof(shot_arena))) return 1;
        im_rect clip_r = {(im_fixed)(12LL * sc), (im_fixed)(12LL * sc), (im_fixed)(52LL * sc), (im_fixed)(52LL * sc)};
        if (!im_layer_push_clip_rounded(&ctx, clip_r, (im_radii){rad, rad, rad, rad})) return 1;
        im_fill_argb(&s, (im_rect){0, 0, w * IM_ONE, h * IM_ONE}, sq, 0xFF183048);
        if (im_layer_push(&ctx, clip_r, 128u, false, sq) != IM_LAYER_OK) return 1;
        im_fill_argb(&s, (im_rect){(im_fixed)(16LL * sc), (im_fixed)(16LL * sc), (im_fixed)(40LL * sc), (im_fixed)(40LL * sc)}, sq, 0xFFFF0000);
        im_fill_argb(&s, (im_rect){(im_fixed)(24LL * sc), (im_fixed)(24LL * sc), (im_fixed)(48LL * sc), (im_fixed)(48LL * sc)}, sq, 0xFF0000FF);
        im_layer_pop(&ctx);
        im_layer_pop_clip(&ctx);
        im_layer_destroy(&ctx);
        if (!write_all(out, big, (size_t)w * (size_t)h * 4)) return 1;
    }

    /* 3. WinUI-matched rounded-clip + 0.5 opacity scene (oversized left-red + right-blue halves clipped by r=8 Border)
          at 100%, 150%, 200%, 300%, compared pixel-by-pixel against live WinUI in tests/test_live.py. */
    for (int i = 0; i < 4; i++) {
        int w = 64 * scales[i].num / scales[i].den;
        int h = 64 * scales[i].num / scales[i].den;
        im_fixed sc = (im_fixed)((int64_t)IM_ONE * scales[i].num / scales[i].den);
        im_fixed rad = (im_fixed)(8LL * sc);
        im_surface s = {big, w, h, w, {IM_DARK, {0}}, sc, NULL, NULL};
        for (int p = 0; p < w * h; p++) big[p] = 0x00202020;
        shot_arena_used = 0;
        im_layer_ctx ctx;
        if (!im_layer_init(&ctx, &s, alloc, sizeof(shot_arena))) return 1;
        im_rect clip_r = {(im_fixed)(12LL * sc), (im_fixed)(12LL * sc), (im_fixed)(52LL * sc), (im_fixed)(52LL * sc)};
        if (!im_layer_push_clip_rounded(&ctx, clip_r, (im_radii){rad, rad, rad, rad})) return 1;
        im_fill_argb(&s, (im_rect){0, 0, w * IM_ONE, h * IM_ONE}, sq, 0xFF183048);
        if (im_layer_push(&ctx, clip_r, 128u, false, sq) != IM_LAYER_OK) return 1;
        im_fill_argb(&s, (im_rect){(im_fixed)(12LL * sc), (im_fixed)(12LL * sc), (im_fixed)(32LL * sc), (im_fixed)(52LL * sc)}, sq, 0xFF602020);
        im_fill_argb(&s, (im_rect){(im_fixed)(32LL * sc), (im_fixed)(12LL * sc), (im_fixed)(52LL * sc), (im_fixed)(52LL * sc)}, sq, 0xFF202060);
        im_layer_pop(&ctx);
        im_layer_pop_clip(&ctx);
        im_layer_destroy(&ctx);
        if (!write_all(out, big, (size_t)w * (size_t)h * 4)) return 1;
    }
    return 0;
}

static int emit_path_shots(HANDLE out) {
    static uint32_t buf[64 * 64];
    im_allocator alloc = {sa_alloc, sa_realloc, sa_free, NULL};
    im_radii sq = {0, 0, 0, 0};

    /* 1. Stroked Path: M 12,48 L 28,16 L 52,44 with Round start cap, Square end cap, Round join, thickness 6. */
    {
        for (int i = 0; i < 64 * 64; i++) buf[i] = 0x00202020u;
        im_surface s = {buf, 64, 64, 64, {IM_DARK, {0}}, IM_ONE, NULL, NULL};
        shot_arena_used = 0;
        im_path p;
        if (!im_path_init(&p, alloc, IM_FILL_EVEN_ODD)) return 1;
        im_path_move_to(&p, 12 * IM_ONE, 48 * IM_ONE);
        im_path_line_to(&p, 28 * IM_ONE, 16 * IM_ONE);
        im_path_line_to(&p, 52 * IM_ONE, 44 * IM_ONE);
        im_stroke_style st = {6 * IM_ONE, IM_CAP_ROUND, IM_CAP_SQUARE, IM_CAP_FLAT, IM_JOIN_ROUND, 10 * IM_ONE, NULL, 0u, 0};
        im_path_data pd = im_path_view(&p);
        if (!im_path_stroke_argb(&s, alloc, &pd, &st, 0xFFFFFFFFu)) return 1;
        im_path_destroy(&p);
        if (!write_all(out, buf, 64 * 64 * 4)) return 1;
    }

    /* 2. LinearGradientBrush on 48x32 centered Border in 64x64: (0,0)->(1,1) with translucent middle stop. */
    {
        for (int i = 0; i < 64 * 64; i++) buf[i] = 0x00202020u;
        im_surface s = {buf, 64, 64, 64, {IM_DARK, {0}}, IM_ONE, NULL, NULL};
        im_gradient_stop stops[3] = {
            {0, 0xFFFF2020u},
            {IM_ONE / 2, 0x8020FF20u},
            {IM_ONE, 0xFF2020FFu},
        };
        im_linear_gradient lg = {0, 0, IM_ONE, IM_ONE, IM_MAPPING_RELATIVE, IM_SPREAD_PAD, IM_GRAD_SPACE_SRGB, stops, 3u};
        im_gradient_fill_rect_linear(&s, (im_rect){8 * IM_ONE, 16 * IM_ONE, 56 * IM_ONE, 48 * IM_ONE}, sq, &lg);
        if (!write_all(out, buf, 64 * 64 * 4)) return 1;
    }

    /* 3. RadialGradientBrush on 48x32 centered Border: Center=(0.35,0.4), default Origin=(0.5,0.5), Rx=0.55, Ry=0.6,
          including translucent midpoint stop to discriminate straight vs premultiplied interpolation against live WinUI. */
    {
        for (int i = 0; i < 64 * 64; i++) buf[i] = 0x00202020u;
        im_surface s = {buf, 64, 64, 64, {IM_DARK, {0}}, IM_ONE, NULL, NULL};
        im_gradient_stop stops[3] = {
            {0, 0xFFFFFF40u},
            {IM_ONE / 2, 0x8020FF20u},
            {IM_ONE, 0xFF2040C0u},
        };
        im_radial_gradient rg = im_radial_gradient_default(stops, 3u);
        rg.center_x = (35 * IM_ONE + 50) / 100;
        rg.center_y = (40 * IM_ONE + 50) / 100;
        rg.radius_x = (55 * IM_ONE + 50) / 100;
        rg.radius_y = (60 * IM_ONE + 50) / 100;
        im_gradient_fill_rect_radial(&s, (im_rect){8 * IM_ONE, 16 * IM_ONE, 56 * IM_ONE, 48 * IM_ONE}, sq, &rg);
        if (!write_all(out, buf, 64 * 64 * 4)) return 1;
    }

    /* 4 & 5. Compiled <Path> filled and stroked with multi-stop theme brush AccentButtonBorderBrush in Light theme
       (zero application-side gradient drawing code: purely declarative compiled template -> im_states_draw_path_node). */
    {
        static const im_template_path_seg segs[10] = {
            /* 0..4: filled 48x32 rect M0,0 L48,0 L48,32 L0,32 Z */
            {IM_PATH_MOVE, 0, 0, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_LINE, 48 * IM_ONE, 0, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_LINE, 48 * IM_ONE, 32 * IM_ONE, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_LINE, 0, 32 * IM_ONE, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_CLOSE, 0, 0, 0, 0, 0, 0, 0, false, false},
            /* 5..9: stroked 42x26 rect M3,3 L45,3 L45,29 L3,29 Z with StrokeThickness=6 (spans full [0,48]x[0,32]) */
            {IM_PATH_MOVE, 3 * IM_ONE, 3 * IM_ONE, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_LINE, 45 * IM_ONE, 3 * IM_ONE, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_LINE, 45 * IM_ONE, 29 * IM_ONE, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_LINE, 3 * IM_ONE, 29 * IM_ONE, 0, 0, 0, 0, 0, false, false},
            {IM_PATH_CLOSE, 0, 0, 0, 0, 0, 0, 0, false, false},
        };
        static const im_template_element elems[3] = {
            {IM_ELEM_GRID, "Root", -1, 0, 0},
            {IM_ELEM_PATH, "GradFillPath", 0, 0, 6},
            {IM_ELEM_PATH, "GradStrokePath", 0, 6, 7},
        };
        static const im_template_prop props[13] = {
            {"Width", {IM_TVAL_FIXED, 48 * IM_ONE, 0, 0, 0, NULL, NULL}},
            {"Height", {IM_TVAL_FIXED, 32 * IM_ONE, 0, 0, 0, NULL, NULL}},
            {"HorizontalAlignment", {IM_TVAL_ENUM_STR, 0, 0, 0, 0, "Center", NULL}},
            {"VerticalAlignment", {IM_TVAL_ENUM_STR, 0, 0, 0, 0, "Center", NULL}},
            {"Fill", {IM_TVAL_BRUSH, IM_BRUSH_AccentButtonBorderBrush, 0, 0, 0, NULL, NULL}},
            {"Data", {IM_TVAL_PATH, 0, 5, 1, 0, NULL, NULL}},
            {"Width", {IM_TVAL_FIXED, 48 * IM_ONE, 0, 0, 0, NULL, NULL}},
            {"Height", {IM_TVAL_FIXED, 32 * IM_ONE, 0, 0, 0, NULL, NULL}},
            {"HorizontalAlignment", {IM_TVAL_ENUM_STR, 0, 0, 0, 0, "Center", NULL}},
            {"VerticalAlignment", {IM_TVAL_ENUM_STR, 0, 0, 0, 0, "Center", NULL}},
            {"Stroke", {IM_TVAL_BRUSH, IM_BRUSH_AccentButtonBorderBrush, 0, 0, 0, NULL, NULL}},
            {"StrokeThickness", {IM_TVAL_FIXED, 6 * IM_ONE, 0, 0, 0, NULL, NULL}},
            {"Data", {IM_TVAL_PATH, 5, 5, 1, 0, NULL, NULL}},
        };
        static const im_template tpl = {"ThemeGradPaths", "Control", 0, 0, 0, 3, 0, 0};
        im_template_tables tbl = {NULL, elems, props, NULL, NULL, NULL, NULL, NULL, segs, 10u, NULL, 0u};
        im_palette pal = {IM_LIGHT, {0}};
        shot_arena_used = 0;
        im_tree tree;
        if (!im_tree_init(&tree, alloc)) return 1;
        im_node *root = im_tree_instantiate_custom_template(&tree, &pal, &tpl, NULL, elems, props, "root");
        if (!root) return 1;
        im_state_machine sm;
        im_states_init_custom(&sm, &tpl, &tbl, &pal);
        im_states_apply_to_tree(&sm, root, 0);
        im_layout_run(&tree, root, 64 * IM_ONE, 64 * IM_ONE, IM_ONE);
        im_node *pf = im_tree_find_by_name(root, "GradFillPath");
        im_node *ps = im_tree_find_by_name(root, "GradStrokePath");
        if (!pf || !ps) return 1;

        for (int i = 0; i < 64 * 64; i++) buf[i] = 0x00F3F3F3u;
        im_surface s = {buf, 64, 64, 64, pal, IM_ONE, NULL, NULL};
        if (!im_states_draw_path_node(&sm, pf, &s, alloc, NULL, 0)) return 1;
        if (!write_all(out, buf, 64 * 64 * 4)) return 1;

        for (int i = 0; i < 64 * 64; i++) buf[i] = 0x00F3F3F3u;
        if (!im_states_draw_path_node(&sm, ps, &s, alloc, NULL, 0)) return 1;
        if (!write_all(out, buf, 64 * 64 * 4)) return 1;
        im_tree_destroy_subtree(&tree, root);
    }
    return 0;
}

int im_main(void) {
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    if (im_has_argument(L"--clip-shots")) return emit_clip_shots(out);
    if (im_has_argument(L"--path-shots")) return emit_path_shots(out);
    uint32_t accents[7] = ACCENTS;
    if (parse_accents(accents) < 0) return 2;
    static const im_fixed pad = IM_ONE;
    for (int theme = 0; theme < 2; theme++)
        for (int style = 0; style < 2; style++)
            for (int state = 0; state < 4; state++) {
                enum { W = 160, H = 64 };
                im_surface surface = {pixels, W, H, W, {theme ? IM_LIGHT : IM_DARK, {0}}, IM_ONE, NULL, NULL};
                for (int k = 0; k < 7; k++) surface.palette.slot[k] = accents[k];
                for (int i = 0; i < W * H; i++) pixels[i] = theme ? 0xF3F3F3 : 0x202020;
                im_draw_button(&surface, (im_rect){20 * pad, 16 * pad, 140 * pad, 48 * pad}, (im_button_style)style, (im_button_state)state);
                if (!write_all(out, pixels, (size_t)W * H * 4)) return 1;
            }

    static const struct {
        int logical_w, logical_h, box_w, box_h;
        int radii[4];
        int scale_num, scale_den;
    } probes[] = {
        {64, 64, 48, 48, {4, 4, 4, 4}, 1, 1},
        {64, 64, 48, 48, {4, 4, 4, 4}, 3, 2},
        {64, 64, 48, 48, {4, 4, 4, 4}, 2, 1},
        {64, 64, 48, 48, {8, 8, 8, 8}, 1, 1},
        {64, 64, 48, 48, {8, 8, 8, 8}, 3, 2},
        {64, 64, 48, 48, {8, 8, 8, 8}, 2, 1},
        {64, 64, 48, 48, {16, 16, 16, 16}, 1, 1},
        {64, 64, 48, 48, {16, 16, 16, 16}, 3, 2},
        {64, 64, 48, 48, {16, 16, 16, 16}, 2, 1},
        {64, 64, 40, 20, {16, 0, 0, 0}, 1, 1},
    };
    const enum im_brush_id white = IM_BRUSH_TextFillColorPrimaryBrush;
    for (size_t idx = 0; idx < sizeof probes / sizeof probes[0]; idx++) {
        int w = probes[idx].logical_w * probes[idx].scale_num / probes[idx].scale_den;
        int h = probes[idx].logical_h * probes[idx].scale_num / probes[idx].scale_den;
        int bw = probes[idx].box_w * probes[idx].scale_num / probes[idx].scale_den;
        int bh = probes[idx].box_h * probes[idx].scale_num / probes[idx].scale_den;
        int left = (w - bw) / 2;
        int top = (h - bh) / 2;
        im_fixed scale = (im_fixed)((int64_t)IM_ONE * probes[idx].scale_num / probes[idx].scale_den);
        im_surface surface = {pixels, w, h, w, {IM_DARK, {0}}, scale, NULL, NULL};
        for (int i = 0; i < w * h; i++) pixels[i] = 0;
        im_radii radii = {
            (im_fixed)((int64_t)probes[idx].radii[0] * scale),
            (im_fixed)((int64_t)probes[idx].radii[1] * scale),
            (im_fixed)((int64_t)probes[idx].radii[2] * scale),
            (im_fixed)((int64_t)probes[idx].radii[3] * scale),
        };
        im_fill(&surface, (im_rect){left * IM_ONE, top * IM_ONE, (left + bw) * IM_ONE, (top + bh) * IM_ONE}, radii, white);
        if (!write_all(out, pixels, (size_t)w * (size_t)h * 4)) return 1;
    }
    return 0;
}
