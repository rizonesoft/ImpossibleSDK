/* Impossible UI: drawing speed benchmark, fast-row/SIMD parity, and scroll-blit verification (D01 T01 s18). */
#include <impossible/base.h>
#include <windows.h>
#include "accent.h"
#include "button.h"
#include "dirty.h"
#include "draw.h"
#include "gradient.h"
#include "layer.h"
#include "shadow.h"
#include "simd/simd.h"
#include "transform.h"
#include "tree.h"

#define FX(n) ((im_fixed)((int64_t)(n) * IM_ONE))
#define BENCH_W 320
#define BENCH_H 240

static uint32_t g_pix[BENCH_W * BENCH_H];
static uint32_t g_ref[BENCH_W * BENCH_H];
static uint32_t g_alt[BENCH_W * BENCH_H];

enum { SCENES = 8 };
static const char *const k_scenes[SCENES] = { "fill", "rounded", "shadow", "layers", "buttons_100", "strokes_100", "premul_100", "gradients_3" };

static void write_str(DWORD hid, const char *s) {
    HANDLE h = GetStdHandle(hid);
    DWORD len = 0;
    while (s[len]) len++;
    DWORD written = 0;
    WriteFile(h, s, len, &written, NULL);
}

static void write_u64(DWORD hid, uint64_t u) {
    char buf[32], out[32];
    int n = 0;
    if (u == 0) buf[n++] = '0';
    else while (u > 0) { buf[n++] = (char)('0' + (u % 10u)); u /= 10u; }
    for (int i = 0; i < n; i++) out[i] = buf[n - 1 - i];
    out[n] = 0;
    write_str(hid, out);
}

static bool str_eq(const char *a, const char *b) {
    if (!a || !b) return false;
    while (*a && *b) {
        if (*a != *b) return false;
        a++; b++;
    }
    return *a == 0 && *b == 0;
}

/* Pin to a non-CPU0 core (e.g. core 2) to avoid P-core/E-core migration and CPU0 timer interrupts,
   and read per-thread CPU cycles via QueryThreadCycleTime so OS preemption never pollutes trials. */
typedef DWORD_PTR (WINAPI *set_thread_affinity_fn)(HANDLE, DWORD_PTR);
typedef BOOL (WINAPI *set_thread_priority_fn)(HANDLE, int);
typedef BOOL (WINAPI *query_thread_cycle_time_fn)(HANDLE, PULONG64);

static int g_bench_pinned = 0;
static query_thread_cycle_time_fn g_query_thread_cycles = NULL;

static void pin_bench_thread(void) {
    if (g_bench_pinned) return;
    g_bench_pinned = 1;
    HMODULE k32 = LoadLibraryW(L"kernel32.dll");
    if (!k32) return;
    g_query_thread_cycles = (query_thread_cycle_time_fn)(void *)GetProcAddress(k32, "QueryThreadCycleTime");
    HANDLE self = (HANDLE)(intptr_t)-2;
    set_thread_priority_fn set_prio = (set_thread_priority_fn)(void *)GetProcAddress(k32, "SetThreadPriority");
    if (set_prio) {
        (void)set_prio(self, 2 /* THREAD_PRIORITY_HIGHEST */);
    }
    set_thread_affinity_fn set_aff = (set_thread_affinity_fn)(void *)GetProcAddress(k32, "SetThreadAffinityMask");
    if (!set_aff) return;
    if (!set_aff(self, (DWORD_PTR)4u)) {
        if (!set_aff(self, (DWORD_PTR)2u)) {
            (void)set_aff(self, (DWORD_PTR)1u);
        }
    }
}

static bool g_use_thread_cycles = false;

static void select_cycle_counter(void) {
    if (!g_bench_pinned) pin_bench_thread();
    if (g_query_thread_cycles) {
        ULONG64 c = 0;
        if (g_query_thread_cycles((HANDLE)(intptr_t)-2, &c)) {
            g_use_thread_cycles = true;
            return;
        }
    }
    g_use_thread_cycles = false;
}

static bool read_cycles(uint64_t *out) {
    if (!g_bench_pinned) select_cycle_counter();
    if (g_use_thread_cycles) {
        ULONG64 c = 0;
        if (!g_query_thread_cycles((HANDLE)(intptr_t)-2, &c)) {
            return false;
        }
        *out = (uint64_t)c;
        return true;
    }
    uint32_t lo = 0, hi = 0;
    __asm__ __volatile__("lfence\n\trdtsc" : "=a"(lo), "=d"(hi) : : "memory");
    *out = ((uint64_t)hi << 32) | (uint64_t)lo;
    return true;
}

typedef struct heap_ctx {
    HANDLE heap;
    size_t used;
} heap_ctx;

static void *h_alloc(IM_CONTEXT void *ctx, size_t n) {
    heap_ctx *h = (heap_ctx *)ctx;
    void *p = HeapAlloc(h->heap, 0, n ? n : 1u);
    if (p) h->used += n;
    return p;
}

static void *h_realloc(IM_CONTEXT void *ctx, void *p, size_t old_n, size_t new_n) {
    heap_ctx *h = (heap_ctx *)ctx;
    if (!p) return h_alloc(ctx, new_n);
    void *q = HeapReAlloc(h->heap, 0, p, new_n ? new_n : 1u);
    if (q) h->used = h->used - old_n + new_n;
    return q;
}

static void h_free(IM_CONTEXT void *ctx, void *p, size_t n) {
    heap_ctx *h = (heap_ctx *)ctx;
    if (!p) return;
    HeapFree(h->heap, 0, p);
    if (h->used >= n) h->used -= n;
}

static uint32_t g_rng = 0x12345678u;
static uint32_t next_rng(void) {
    uint32_t x = g_rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    g_rng = x;
    return x;
}

static void fill_pattern(uint32_t *buf, int n) {
    for (int i = 0; i < n; i++) {
        uint32_t v = (uint32_t)(i * 2654435761u);
        buf[i] = 0xAA000000u | (v & 0x00FFFFFFu);
    }
}

static void verbatim_fill_span_opaque(uint32_t *dst, int count, uint32_t rgb24) {
    for (int i = 0; i < count; i++) dst[i] = rgb24;
}

static const im_gradient_stop k_stops[2] = {{0, 0xFF3366CCu}, {IM_ONE, 0x80CC8833u}};

/* The work that a picture may not need: corners once per shape, no look into the middle of a stroke, and rows of one
   coverage in one span on a surface with alpha. The pictures alone cannot show it (D01 T01 s22). */
static bool work_is(const char *what, bool ok) {
    if (ok) return true;
    write_str(STD_ERROR_HANDLE, "FAIL: ");
    write_str(STD_ERROR_HANDLE, what);
    write_str(STD_ERROR_HANDLE, "\n");
    return false;
}

static bool verify_work(void) {
    im_palette pal = { .theme = IM_DARK };
    im_surface s = { g_pix, BENCH_W, BENCH_H, BENCH_W, pal, IM_ONE, NULL, NULL, NULL, false };
    im_rect r = {FX(10), FX(10), FX(210), FX(50)};
    im_radii alike = {FX(6), FX(6), FX(6), FX(6)}, unlike = {FX(3), FX(5), FX(7), FX(9)}, none = {0, 0, 0, 0};
    im_draw_stats st;
    im_draw_set_stats_enabled(true);
    im_draw_reset_stats();
    im_fill_argb(&s, r, alike, 0xFF4080C0u);
    im_draw_get_stats(&st);
    /* 6 rows of 16 subscanlines at the top and at the bottom, one corner solved for both sides */
    if (!work_is("corners that are alike were worked out more than once", st.corner_chords == 1u && st.corner_rows == 192u)) return false;
    im_draw_reset_stats();
    im_fill_argb(&s, r, unlike, 0xFF4080C0u);
    im_draw_get_stats(&st);
    if (!work_is("four corners took more than four counts of chords", st.corner_chords == 4u && st.corner_rows == (3u + 5u + 7u + 9u) * 16u)) return false;
    im_draw_reset_stats();
    im_stroke_argb(&s, r, alike, FX(2), 0xFF4080C0u);
    im_draw_get_stats(&st);
    if (!work_is("the middle of a stroke was looked at", st.visited_pixels > 0u && st.visited_pixels < 1000u)) return false;
    s.premul_alpha = true;
    static const struct { uint32_t color; im_fixed top; } k_rows[3] = {{0xFF4080C0u, 0}, {0x904080C0u, 0}, {0xFF4080C0u, IM_ONE / 2}};
    for (int i = 0; i < 3; i++) {
        im_draw_reset_stats();
        im_fill_argb(&s, (im_rect){FX(10), FX(10) + k_rows[i].top, FX(210), FX(11)}, none, k_rows[i].color);
        im_draw_get_stats(&st);
        if (!work_is("a row on a surface with alpha was drawn pixel by pixel", st.opaque_spans + st.const_spans == 1u && (st.opaque_spans == 1u) == (i == 0) && st.visited_pixels == 0u)) return false;
    }
    s.premul_alpha = false;
    for (int i = 0; i < 4; i++) { /* a shape without width or height leaves the picture alone, whatever draws it */
        im_rect empty = {FX(20), FX(20), FX(20) + (i & 1) * FX(30), FX(20) + (i >> 1) * FX(30)};
        if (i == 3) empty = (im_rect){FX(60), FX(60), FX(40), FX(40)}; /* its right side left of its left side */
        for (int p = 0; p < BENCH_W * BENCH_H; p++) g_pix[p] = 0x00123456u;
        im_linear_gradient e = {0, 0, 0, IM_ONE, IM_MAPPING_RELATIVE, IM_SPREAD_PAD, IM_GRAD_SPACE_SRGB, k_stops, 2u};
        im_fill_argb(&s, empty, alike, 0xFF4080C0u);
        im_stroke_argb(&s, empty, alike, IM_ONE, 0xFF4080C0u);
        im_stroke_edges_argb(&s, empty, unlike, IM_ONE, IM_ONE, IM_ONE, IM_ONE, 0xFF4080C0u);
        im_gradient_fill_rect_linear(&s, empty, alike, &e);
        int touched = 0;
        for (int p = 0; p < BENCH_W * BENCH_H; p++) touched += g_pix[p] != 0x00123456u;
        if (!work_is("an empty shape was drawn", touched == 0)) return false;
    }
    im_transform same = im_transform_identity();
    s.transform = &same;
    im_linear_gradient g = {0, 0, 0, IM_ONE, IM_MAPPING_RELATIVE, IM_SPREAD_PAD, IM_GRAD_SPACE_SRGB, k_stops, 2u};
    im_draw_reset_stats();
    im_gradient_fill_rect_linear(&s, (im_rect){FX(10), FX(10), FX(82), FX(58)}, alike, &g);
    im_draw_get_stats(&st);
    if (!work_is("a turned gradient worked its corners out for each point", st.corner_chords == 1u)) return false;
    im_shadow_cache shadows;
    heap_ctx heap = {GetProcessHeap(), 0u};
    im_shadow_cache_init(&shadows, (im_allocator){h_alloc, h_realloc, h_free, &heap}, 1024u * 1024u);
    im_draw_reset_stats();
    bool drawn = im_shadow_draw(&s, &shadows, (im_rect){FX(40), FX(40), FX(112), FX(88)}, alike, FX(16));
    im_draw_get_stats(&st);
    im_shadow_cache_destroy(&shadows);
    if (!work_is("a turned shadow worked its corners out for each point", drawn && st.corner_chords >= 1u && st.corner_chords <= 4u)) return false;
    im_draw_set_stats_enabled(false);
    return true;
}

/* Verify plain == fast_scalar == sse2 on known-answer edge cases + 120 random scenes + dispatch counters. */
static int verify_parity(void) {
    if (!verify_work()) return 1;
    im_draw_set_stats_enabled(true);
    im_palette pal = { .theme = IM_DARK };
    im_accent_fill_palette(&pal, 0xFF0078D7u);

    /* 1. Known-answer cases: (src=1, dst=128, alpha=1) -> 127 AND opaque fill clears high byte! */
    static uint32_t ka_plain[32], ka_scalar[32], ka_simd[32];
    for (int i = 0; i < 32; i++) {
        ka_plain[i] = ka_scalar[i] = ka_simd[i] = 0xFF808080u;
    }
    im_rect full_r = { FX(0), FX(0), FX(32), FX(1) };
    im_radii zr = {0, 0, 0, 0};
    im_surface sp = { ka_plain, 32, 1, 32, pal, IM_ONE, NULL, NULL, NULL, false };
    im_surface ss = { ka_scalar, 32, 1, 32, pal, IM_ONE, NULL, NULL, NULL, false };
    im_surface sv = { ka_simd, 32, 1, 32, pal, IM_ONE, NULL, NULL, NULL, false };

    im_draw_set_simd_ops(NULL);
    im_draw_set_force_plain(true);
    im_fill_argb(&sp, full_r, zr, 0x01010101u);

    im_draw_set_force_plain(false);
    im_draw_reset_stats();
    im_fill_argb(&ss, full_r, zr, 0x01010101u);
    im_draw_stats st_s;
    im_draw_get_stats(&st_s);

    im_draw_set_simd_ops(im_simd_sse2_ops());
    im_draw_reset_stats();
    im_fill_argb(&sv, full_r, zr, 0x01010101u);
    im_draw_stats st_v;
    im_draw_get_stats(&st_v);

    for (int i = 0; i < 32; i++) {
        if (ka_plain[i] != 0x007F7F7Fu || ka_scalar[i] != ka_plain[i] || ka_simd[i] != ka_plain[i]) {
            write_str(STD_ERROR_HANDLE, "FAIL: known-answer (src=1, dst=128, a=1) != 0x007F7F7F\n");
            return 1;
        }
    }
    if (st_s.const_spans == 0 || st_s.simd_spans != 0 || st_v.const_spans == 0 || st_v.simd_spans == 0) {
        write_str(STD_ERROR_HANDLE, "FAIL: dispatch counters did not observe scalar/SIMD const_spans\n");
        return 1;
    }

    /* Known-answer opaque fill clears high byte across plain, scalar, and SIMD (including tail width 19)
       with separate opaque dispatch verification. */
    for (int i = 0; i < 32; i++) ka_plain[i] = ka_scalar[i] = ka_simd[i] = 0xDEADBEEFu;
    im_rect tail_r = { FX(0), FX(0), FX(19), FX(1) };
    im_draw_set_simd_ops(NULL);
    im_draw_set_force_plain(true);
    im_fill_argb(&sp, tail_r, zr, 0xFF123456u);
    im_draw_set_force_plain(false);
    im_draw_reset_stats();
    im_fill_argb(&ss, tail_r, zr, 0xFF123456u);
    im_draw_stats st_os;
    im_draw_get_stats(&st_os);
    im_draw_set_simd_ops(im_simd_sse2_ops());
    im_draw_reset_stats();
    im_fill_argb(&sv, tail_r, zr, 0xFF123456u);
    im_draw_stats st_ov;
    im_draw_get_stats(&st_ov);
    for (int i = 0; i < 32; i++) {
        uint32_t want = (i < 19) ? 0x00123456u : 0xDEADBEEFu;
        if (ka_plain[i] != want || ka_scalar[i] != want || ka_simd[i] != want) {
            write_str(STD_ERROR_HANDLE, "FAIL: opaque fill high-byte/tail mismatch\n");
            return 1;
        }
    }
    if (st_os.opaque_spans == 0 || st_os.simd_spans != 0 || st_ov.opaque_spans == 0 || st_ov.simd_spans == 0) {
        write_str(STD_ERROR_HANDLE, "FAIL: opaque span dispatch counter did not fire for scalar/SIMD\n");
        return 1;
    }

    /* Host callback storing rgb24 verbatim (without masking) must receive 0x00123456 for 0xFF123456 fill. */
    {
        static uint32_t verbatim_buf[32];
        for (int i = 0; i < 32; i++) verbatim_buf[i] = 0xDEADBEEFu;
        im_surface svb = { verbatim_buf, 32, 1, 32, pal, IM_ONE, NULL, NULL, NULL, false };
        im_draw_simd_ops verbatim_ops = { verbatim_fill_span_opaque, NULL };
        im_draw_set_simd_ops(&verbatim_ops);
        im_fill_argb(&svb, tail_r, zr, 0xFF123456u);
        im_draw_set_simd_ops(NULL);
        for (int i = 0; i < 32; i++) {
            uint32_t want = (i < 19) ? 0x00123456u : 0xDEADBEEFu;
            if (verbatim_buf[i] != want) {
                write_str(STD_ERROR_HANDLE, "FAIL: opaque SIMD callback received unmasked alpha in rgb24\n");
                return 1;
            }
        }
    }

    /* Constant-partial fractional top-edge row dispatch verification (y = 0.25 -> 12/16 active subscanlines). */
    for (int i = 0; i < 32; i++) ka_plain[i] = ka_scalar[i] = ka_simd[i] = 0xFF405060u;
    im_rect frac_r = { FX(2), FX(0) + (IM_ONE / 4), FX(27), FX(1) };
    im_draw_set_simd_ops(NULL);
    im_draw_set_force_plain(true);
    im_fill_argb(&sp, frac_r, zr, 0xFFCC8844u);
    im_draw_set_force_plain(false);
    im_draw_reset_stats();
    im_fill_argb(&ss, frac_r, zr, 0xFFCC8844u);
    im_draw_stats st_ps;
    im_draw_get_stats(&st_ps);
    im_draw_set_simd_ops(im_simd_sse2_ops());
    im_draw_reset_stats();
    im_fill_argb(&sv, frac_r, zr, 0xFFCC8844u);
    im_draw_stats st_pv;
    im_draw_get_stats(&st_pv);
    for (int i = 0; i < 32; i++) {
        if (ka_scalar[i] != ka_plain[i] || ka_simd[i] != ka_plain[i]) {
            write_str(STD_ERROR_HANDLE, "FAIL: constant-partial fractional edge mismatch\n");
            return 1;
        }
    }
    if (st_ps.const_spans == 0 || st_pv.const_spans == 0 || st_pv.simd_spans == 0) {
        write_str(STD_ERROR_HANDLE, "FAIL: constant-partial fractional row did not hit fast/SIMD path\n");
        return 1;
    }

    /* Partially visible stroked controls crossing left and right surface edges with buffer guard sentinels! */
    {
        const uint32_t GUARD = 0x5A5A5A5Au;
        static uint32_t gp[2 + 32 * 16 + 2], gs[2 + 32 * 16 + 2], gv[2 + 32 * 16 + 2];
        for (int side = 0; side < 2; side++) {
            for (int i = 0; i < 2 + 32 * 16 + 2; i++) gp[i] = gs[i] = gv[i] = GUARD;
            for (int i = 0; i < 32 * 16; i++) gp[2 + i] = gs[2 + i] = gv[2 + i] = 0x00112233u;
            im_surface sgp = { gp + 2, 32, 16, 32, pal, IM_ONE, NULL, NULL, NULL, false };
            im_surface sgs = { gs + 2, 32, 16, 32, pal, IM_ONE, NULL, NULL, NULL, false };
            im_surface sgv = { gv + 2, 32, 16, 32, pal, IM_ONE, NULL, NULL, NULL, false };
            /* side 0: stroke crosses right edge with real vertical hole [5,11) wholly right of surface (x in [33,57));
               side 1: stroke crosses left edge with real vertical hole [5,11) wholly left of surface (x in [-25,-1)). */
            im_rect sr = (side == 0)
                ? (im_rect){ FX(30), FX(2), FX(60), FX(14) }
                : (im_rect){ FX(-28), FX(2), FX(2), FX(14) };
            im_radii srr = { FX(1), FX(1), FX(1), FX(1) };
            im_draw_set_simd_ops(NULL);
            im_draw_set_force_plain(true);
            im_stroke_argb(&sgp, sr, srr, FX(3), 0xFFE04060u);
            im_draw_set_force_plain(false);
            im_stroke_argb(&sgs, sr, srr, FX(3), 0xFFE04060u);
            im_draw_set_simd_ops(im_simd_sse2_ops());
            im_stroke_argb(&sgv, sr, srr, FX(3), 0xFFE04060u);
            im_draw_set_simd_ops(NULL);
            if (gp[0] != GUARD || gp[1] != GUARD || gp[2 + 32 * 16] != GUARD || gp[2 + 32 * 16 + 1] != GUARD ||
                gs[0] != GUARD || gs[1] != GUARD || gs[2 + 32 * 16] != GUARD || gs[2 + 32 * 16 + 1] != GUARD ||
                gv[0] != GUARD || gv[1] != GUARD || gv[2 + 32 * 16] != GUARD || gv[2 + 32 * 16 + 1] != GUARD) {
                write_str(STD_ERROR_HANDLE, "FAIL: clipped stroke overwrote buffer guard sentinel\n");
                return 1;
            }
            for (int i = 0; i < 32 * 16; i++) {
                if (gs[2 + i] != gp[2 + i] || gv[2 + i] != gp[2 + i]) {
                    write_str(STD_ERROR_HANDLE, "FAIL: clipped stroke parity mismatch across surface edge\n");
                    return 1;
                }
            }
        }
    }

    /* 2. 120 random scenes: fractional edges (constant partial coverage), opaque, translucent, stroked holes, SIMD tails. */
    const int W = 96, H = 64;
    fill_pattern(g_ref, W * H);
    fill_pattern(g_pix, W * H);
    fill_pattern(g_alt, W * H);

    im_surface s_plain = { g_ref, W, H, W, pal, IM_ONE, NULL, NULL, NULL, false };
    im_surface s_fast  = { g_pix, W, H, W, pal, IM_ONE, NULL, NULL, NULL, false };
    im_surface s_simd  = { g_alt, W, H, W, pal, IM_ONE, NULL, NULL, NULL, false };

    uint64_t total_opaque = 0, total_const = 0, total_simd = 0;
    for (int iter = 0; iter < 120; iter++) {
        int x0 = (int)(next_rng() % 30u);
        int y0 = (int)(next_rng() % 20u);
        int w  = 5 + (int)(next_rng() % 61u);
        int h  = 4 + (int)(next_rng() % 41u);
        /* Include subpixel fractional edges on half the cases to exercise constant partial-coverage rows! */
        im_fixed fx0 = FX(x0) + ((iter & 1) ? (int32_t)(next_rng() & 0xFFFFu) : 0);
        im_fixed fy0 = FX(y0) + ((iter & 1) ? (int32_t)(next_rng() & 0xFFFFu) : 0);
        im_rect r = { fx0, fy0, fx0 + FX(w), fy0 + FX(h) };
        im_fixed rad = FX((int)(next_rng() % 12u));
        im_radii rr = { rad, rad, rad, rad };
        uint32_t alpha = (iter % 3 == 0) ? 0xFFu : (1u + (next_rng() % 254u));
        uint32_t col = (alpha << 24) | (next_rng() & 0x00FFFFFFu);
        bool do_stroke = (iter % 4 == 0);
        im_fixed thick = FX(1 + (int)(next_rng() % 5u));

        im_draw_set_simd_ops(NULL);
        im_draw_set_force_plain(true);
        if (do_stroke) im_stroke_argb(&s_plain, r, rr, thick, col);
        else im_fill_argb(&s_plain, r, rr, col);

        im_draw_set_force_plain(false);
        im_draw_reset_stats();
        if (do_stroke) im_stroke_argb(&s_fast, r, rr, thick, col);
        else im_fill_argb(&s_fast, r, rr, col);
        im_draw_stats sf;
        im_draw_get_stats(&sf);
        total_opaque += sf.opaque_spans;
        total_const += sf.const_spans;
        if (sf.simd_spans != 0) {
            write_str(STD_ERROR_HANDLE, "FAIL: scalar mode incremented simd_spans\n");
            return 1;
        }

        im_draw_set_simd_ops(im_simd_sse2_ops());
        im_draw_reset_stats();
        if (do_stroke) im_stroke_argb(&s_simd, r, rr, thick, col);
        else im_fill_argb(&s_simd, r, rr, col);
        im_draw_stats sv;
        im_draw_get_stats(&sv);
        total_simd += sv.simd_spans;

        /* Compare all 4 bytes immediately after EACH draw so later draws can never mask a mismatch! */
        for (int pi = 0; pi < W * H; pi++) {
            if (g_pix[pi] != g_ref[pi] || g_alt[pi] != g_ref[pi]) {
                write_str(STD_ERROR_HANDLE, "FAIL: per-draw byte mismatch between plain/scalar/SIMD\n");
                return 1;
            }
        }
    }

    /* Verify reverting SIMD to NULL restores scalar dispatch! */
    im_draw_set_simd_ops(NULL);
    im_draw_reset_stats();
    im_fill_argb(&s_fast, (im_rect){FX(4), FX(4), FX(40), FX(12)}, zr, 0xFF112233u);
    im_draw_stats srev;
    im_draw_get_stats(&srev);
    if (srev.simd_spans != 0 || srev.opaque_spans == 0) {
        write_str(STD_ERROR_HANDLE, "FAIL: reverting SIMD via NULL did not restore scalar dispatch\n");
        return 1;
    }
    /* Apply same final fill to s_plain and s_simd so buffers stay aligned. */
    im_draw_set_force_plain(true);
    im_fill_argb(&s_plain, (im_rect){FX(4), FX(4), FX(40), FX(12)}, zr, 0xFF112233u);
    im_draw_set_force_plain(false);
    im_draw_set_simd_ops(im_simd_sse2_ops());
    im_fill_argb(&s_simd, (im_rect){FX(4), FX(4), FX(40), FX(12)}, zr, 0xFF112233u);
    im_draw_set_simd_ops(NULL);

    for (int i = 0; i < W * H; i++) {
        if (g_pix[i] != g_ref[i] || g_alt[i] != g_ref[i]) {
            write_str(STD_ERROR_HANDLE, "FAIL: random scene byte mismatch between plain/scalar/SIMD\n");
            return 1;
        }
    }
    if (total_opaque == 0 || total_const == 0 || total_simd == 0) {
        write_str(STD_ERROR_HANDLE, "FAIL: fast/SIMD span counters stayed zero on random scenes\n");
        return 1;
    }
    im_draw_set_stats_enabled(false);
    write_str(STD_OUTPUT_HANDLE, "PARITY: OK\n");
    return 0;
}

static void render_scroll_scene(uint32_t *pix, int w, int h, int stride, im_irect clip, int scroll_x, int scroll_y, im_layer_ctx *layers) {
    im_palette pal = { .theme = IM_DARK };
    im_surface s = { .pixels = pix, .width = w, .height = h, .stride = stride, .palette = pal, .scale = IM_ONE, .layers = layers, .transform = NULL };
    im_radii zr = {0, 0, 0, 0};
    im_fill_argb(&s, (im_rect){ FX(clip.left), FX(clip.top), FX(clip.right), FX(clip.bottom) }, zr, 0xFF181A1Cu);
    for (int row = 0; row < 20; row++) {
        int ry = clip.top + row * 16 + scroll_y;
        int rx = clip.left + 8 + scroll_x;
        uint32_t col = 0xFF000000u | (uint32_t)(((row * 37 + 40) & 255) << 16) |
                       (uint32_t)(((row * 71 + 80) & 255) << 8) | (uint32_t)((row * 19 + 120) & 255);
        im_fill_argb(&s, (im_rect){ FX(rx), FX(ry), FX(rx + 90), FX(ry + 12) }, (im_radii){FX(3), FX(3), FX(3), FX(3)}, col);
    }
}

static void render_scroll_clipped(uint32_t *pix, int w, int h, int stride, im_irect area, im_irect clip, int scroll_x, int scroll_y, im_allocator alloc) {
    im_palette pal = { .theme = IM_DARK };
    im_surface s = { .pixels = pix, .width = w, .height = h, .stride = stride, .palette = pal, .scale = IM_ONE, .layers = NULL, .transform = NULL };
    im_layer_ctx lctx;
    im_layer_init(&lctx, &s, alloc, 0u);
    im_dirty_push_clip(&lctx, clip);
    render_scroll_scene(pix, w, h, stride, area, scroll_x, scroll_y, &lctx);
    im_layer_pop(&lctx);
    im_layer_destroy(&lctx);
}

static int verify_scroll(im_allocator alloc) {
    const int W = 160, H = 120, STRIDE = 177; /* padded stride! */
    static uint32_t buf_scroll[177 * 120];
    static uint32_t buf_presented[177 * 120];
    static uint32_t buf_full[177 * 120];
    im_irect area = { 16, 12, 144, 108 };

    static const int moves[5][2] = { {0, -14}, {0, 14}, {-12, 0}, {12, 0}, {-9, -11} };
    for (int mi = 0; mi < 5; mi++) {
        int dx = moves[mi][0], dy = moves[mi][1];
        for (int i = 0; i < STRIDE * H; i++) buf_scroll[i] = buf_presented[i] = buf_full[i] = 0x00050505u;
        render_scroll_clipped(buf_scroll, W, H, STRIDE, area, area, 0, 0, alloc);
        for (int i = 0; i < STRIDE * H; i++) buf_presented[i] = buf_scroll[i];

        im_dirty_list dl;
        im_dirty_init(&dl, W, H);
        im_irect present = {0, 0, 0, 0};
        if (!im_dirty_scroll_pixels(buf_scroll, W, H, STRIDE, area, dx, dy, &dl, &present)) {
            write_str(STD_ERROR_HANDLE, "FAIL: clean scroll fell back unexpectedly\n");
            return 1;
        }
        if (present.left != area.left || present.top != area.top ||
            present.right != area.right || present.bottom != area.bottom) {
            write_str(STD_ERROR_HANDLE, "FAIL: scroll present_rect != clipped scroll area\n");
            return 1;
        }
        /* Dirty list must cover EXACTLY the newly exposed pixel set (every exposed pixel covered,
           every shifted interior pixel excluded)! */
        for (int32_t y = area.top; y < area.bottom; y++) {
            for (int32_t x = area.left; x < area.right; x++) {
                bool exp_y = (dy > 0 && y < area.top + dy) || (dy < 0 && y >= area.bottom + dy);
                bool exp_x = (dx > 0 && x < area.left + dx) || (dx < 0 && x >= area.right + dx);
                bool want_exp = exp_y || exp_x;
                bool got_exp = im_dirty_covers(&dl, (im_irect){ x, y, x + 1, y + 1 });
                if (got_exp != want_exp) {
                    write_str(STD_ERROR_HANDLE, "FAIL: scroll dirty pixel membership != exact exposed set\n");
                    return 1;
                }
            }
        }

        /* Repaint ONLY inside the emitted dirty strip(s) via im_dirty_push_clip, then present out_present_rect! */
        for (uint32_t di = 0; di < dl.count; di++) {
            render_scroll_clipped(buf_scroll, W, H, STRIDE, area, dl.rects[di], dx, dy, alloc);
        }
        for (int y = present.top; y < present.bottom; y++) {
            for (int x = present.left; x < present.right; x++) {
                buf_presented[y * STRIDE + x] = buf_scroll[y * STRIDE + x];
            }
        }

        render_scroll_clipped(buf_full, W, H, STRIDE, area, area, dx, dy, alloc);
        for (int y = 0; y < H; y++) {
            for (int x = 0; x < W; x++) {
                if (buf_scroll[y * STRIDE + x] != buf_full[y * STRIDE + x] ||
                    buf_presented[y * STRIDE + x] != buf_full[y * STRIDE + x]) {
                    write_str(STD_ERROR_HANDLE, "FAIL: scroll presented/backing buffer != full render\n");
                    return 1;
                }
            }
        }
    }

    /* Full-page scroll fallback (no overlap): dy = -(area.bottom - area.top) must return false,
       emit damage covering the entire clipped scroll area, and produce a repainted frame == full render. */
    {
        int page_dy = -(area.bottom - area.top);
        for (int i = 0; i < STRIDE * H; i++) buf_scroll[i] = buf_full[i] = 0x00050505u;
        render_scroll_clipped(buf_scroll, W, H, STRIDE, area, area, 0, 0, alloc);
        im_dirty_list dl;
        im_dirty_init(&dl, W, H);
        im_irect present = {0, 0, 0, 0};
        if (im_dirty_scroll_pixels(buf_scroll, W, H, STRIDE, area, 0, page_dy, &dl, &present)) {
            write_str(STD_ERROR_HANDLE, "FAIL: full-page scroll did not fall back\n");
            return 1;
        }
        if (!im_dirty_covers(&dl, area) ||
            present.left != area.left || present.top != area.top ||
            present.right != area.right || present.bottom != area.bottom) {
            write_str(STD_ERROR_HANDLE, "FAIL: full-page scroll fallback missed clipped area damage/present\n");
            return 1;
        }
        for (uint32_t di = 0; di < dl.count; di++) {
            render_scroll_clipped(buf_scroll, W, H, STRIDE, area, dl.rects[di], 0, page_dy, alloc);
        }
        render_scroll_clipped(buf_full, W, H, STRIDE, area, area, 0, page_dy, alloc);
        for (int y = 0; y < H; y++) {
            for (int x = 0; x < W; x++) {
                if (buf_scroll[y * STRIDE + x] != buf_full[y * STRIDE + x]) {
                    write_str(STD_ERROR_HANDLE, "FAIL: full-page scroll repainted frame != full render\n");
                    return 1;
                }
            }
        }
    }

    /* Zero-distance scroll (0, 0) must return true with an empty out_present_rect and zero dirty rects. */
    {
        im_dirty_list dl;
        im_dirty_init(&dl, W, H);
        im_irect present = { 1, 2, 3, 4 };
        if (!im_dirty_scroll_pixels(buf_scroll, W, H, STRIDE, area, 0, 0, &dl, &present) ||
            dl.count != 0u || present.left != 0 || present.top != 0 || present.right != 0 || present.bottom != 0) {
            write_str(STD_ERROR_HANDLE, "FAIL: zero-distance scroll did not leave out_present_rect empty\n");
            return 1;
        }
    }

    /* Double scroll before paint: pending strip intersects second scroll's copy source -> fallback to area
       while preserving unrelated damage outside area, and repainted fallback equals full render! */
    for (int i = 0; i < STRIDE * H; i++) buf_scroll[i] = buf_full[i] = 0x00050505u;
    render_scroll_clipped(buf_scroll, W, H, STRIDE, area, area, 0, 0, alloc);
    im_dirty_list dl;
    im_dirty_init(&dl, W, H);
    im_irect unrelated = { 0, 0, 10, 10 };
    im_dirty_add(&dl, unrelated);
    im_irect p1, p2;
    if (!im_dirty_scroll_pixels(buf_scroll, W, H, STRIDE, area, 0, -10, &dl, &p1)) {
        write_str(STD_ERROR_HANDLE, "FAIL: first scroll before paint failed\n");
        return 1;
    }
    if (im_dirty_scroll_pixels(buf_scroll, W, H, STRIDE, area, 0, -10, &dl, &p2)) {
        write_str(STD_ERROR_HANDLE, "FAIL: second scroll overlapping pending strip did not fall back\n");
        return 1;
    }
    if (!im_dirty_covers(&dl, area) || !im_dirty_covers(&dl, unrelated)) {
        write_str(STD_ERROR_HANDLE, "FAIL: fallback did not cover scroll area and preserve unrelated damage\n");
        return 1;
    }
    for (uint32_t di = 0; di < dl.count; di++) {
        render_scroll_clipped(buf_scroll, W, H, STRIDE, area, dl.rects[di], 0, -20, alloc);
    }
    render_scroll_clipped(buf_full, W, H, STRIDE, area, area, 0, -20, alloc);
    for (int y = area.top; y < area.bottom; y++) {
        for (int x = area.left; x < area.right; x++) {
            if (buf_scroll[y * STRIDE + x] != buf_full[y * STRIDE + x]) {
                write_str(STD_ERROR_HANDLE, "FAIL: double-scroll fallback repaint != full render\n");
                return 1;
            }
        }
    }

    write_str(STD_OUTPUT_HANDLE, "SCROLL: OK\n");
    return 0;
}

static im_fixed made_up(int whole) {
    return (im_fixed)(next_rng() % (uint32_t)FX(whole));
}

/* One made-up shape: a fill, a stroke, a stroke with four edges, or a gradient. Some lie partly off the surface,
   some have radii larger than themselves, and some lines are thicker than the shape. */
static void draw_made_up(im_surface *s) {
    /* one number in each statement: C leaves the order open inside a call or an initializer */
    im_fixed x = made_up(110) - FX(12);
    im_fixed y = made_up(80) - FX(12);
    uint32_t kind = next_rng() % 6u;
    if (next_rng() & 1u) { x &= ~0xFFFF; y &= ~0xFFFF; }
    im_fixed w = made_up(70);
    im_fixed h = made_up(50);
    im_rect r = {x, y, x + w, y + h};
    if (next_rng() % 12u == 0u) { /* wider or higher than 32,767 px, so that its size is past an im_fixed */
        bool wide = (next_rng() & 1u) != 0u;
        im_fixed from = made_up(60);
        im_fixed to = made_up(60);
        if (wide) { r.left = FX(-20000) + from; r.right = FX(20000) + to; }
        else { r.top = FX(-32000) + from; r.bottom = FX(1000) + to; }
    }
    im_radii c = {0, 0, 0, 0};
    uint32_t corners = next_rng() % 4u;
    im_fixed one = made_up((corners & 1u) ? 9 : 40);
    if (corners < 3u) c = (im_radii){one, one, one, one};
    im_fixed edge[4];
    for (int i = 0; i < 4; i++) edge[i] = made_up(i == 3 ? 60 : 20);
    if (corners == 2u) c = (im_radii){edge[0], edge[1], 0, edge[3]};
    for (int i = 0; i < 4; i++) edge[i] = made_up(4);
    bool thin = (next_rng() & 1u) != 0u;
    uint32_t color = next_rng();
    if (next_rng() & 3u) color |= 0xFF000000u;
    if (kind < 2u) im_fill_argb(s, r, c, color);
    else if (kind < 4u) im_stroke_argb(s, r, c, thin ? IM_ONE : edge[0] * 2, color);
    else if (kind == 4u) im_stroke_edges_argb(s, r, c, edge[0], edge[1], edge[2], thin ? 0 : FX(1), color);
    else {
        im_linear_gradient g = {0, 0, 0, IM_ONE, IM_MAPPING_RELATIVE, IM_SPREAD_PAD, IM_GRAD_SPACE_SRGB, k_stops, 2u};
        im_gradient_fill_rect_linear(s, r, c, &g);
    }
}

/* The pictures of 2,000 made-up shapes as one number: 500 each on a plain surface, on one with alpha, in a layer
   with a rounded clip, and turned. tests/test_ui.py holds the number that the first slow code gave. */
static int print_digest(im_allocator alloc) {
    enum { W = 96, H = 64 };
    uint64_t hash = 14695981039346656037ull;
    im_palette pal = { .theme = IM_DARK };
    im_accent_fill_palette(&pal, 0xFF0078D7u);
    g_rng = 0x2468ACE1u;
    for (int way = 0; way < 4; way++) {
        im_surface s = { g_pix, W, H, W, pal, IM_ONE, NULL, NULL, NULL, way == 1 };
        im_transform turn = im_transform_rotate_at(FX(17), FX(48), FX(32));
        if (way == 3) s.transform = &turn;
        for (int i = 0; i < 500; i++) {
            if (i % 25 == 0) for (int p = 0; p < W * H; p++) g_pix[p] = way == 1 ? (next_rng() & 0x7F7F7F7Fu) | 0x7F000000u : next_rng() & 0xFFFFFFu;
            im_layer_ctx lctx;
            if (way == 2) {
                im_layer_init(&lctx, &s, alloc, 1024u * 1024u);
                s.layers = &lctx;
                im_radii clip = {FX(9), FX(9), FX(9), FX(9)};
                if (im_layer_push(&lctx, (im_rect){FX(4), FX(3), FX(90), FX(60)}, (i & 1) ? 255u : 153u, true, clip) != IM_LAYER_OK) return 1;
            }
            draw_made_up(&s);
            if (way == 2) {
                im_layer_pop(&lctx);
                s.layers = NULL;
                im_layer_destroy(&lctx);
            }
            for (int p = 0; p < W * H; p++) hash = (hash ^ g_pix[p]) * 1099511628211ull;
        }
    }
    write_str(STD_OUTPUT_HANDLE, "DIGEST ");
    write_u64(STD_OUTPUT_HANDLE, hash);
    write_str(STD_OUTPUT_HANDLE, "\n");
    return 0;
}

static void run_scene(const char *name, im_allocator alloc, bool plant_slow) {
    im_palette pal = { .theme = IM_DARK };
    im_accent_fill_palette(&pal, 0xFF0078D7u);
    im_surface s = { g_pix, BENCH_W, BENCH_H, BENCH_W, pal, IM_ONE, NULL, NULL, NULL, false };
    im_radii zr = {0, 0, 0, 0};
    im_radii r12 = { FX(12), FX(12), FX(12), FX(12) };
    int extra = plant_slow ? 32 : 1;

    uint64_t pixels = 0;
    if (str_eq(name, "fill")) {
        pixels = (uint64_t)BENCH_W * (uint64_t)BENCH_H * 64u;
    } else if (str_eq(name, "rounded")) {
        pixels = 240u * 160u * 48u;
    } else if (str_eq(name, "shadow")) {
        pixels = (uint64_t)BENCH_W * (uint64_t)BENCH_H * 3u;
    } else if (str_eq(name, "layers")) {
        pixels = 200u * 140u * 2u;
    } else if (str_eq(name, "buttons_100")) {
        pixels = 100u * 28u * 20u * 1u; /* exact 28 x 20 button bounds */
    } else if (str_eq(name, "strokes_100")) {
        pixels = 100u * 200u * 40u;
    } else if (str_eq(name, "premul_100")) {
        pixels = 100u * 200u * 40u;
        s.premul_alpha = true;
    } else if (str_eq(name, "gradients_3")) {
        pixels = 3u * 72u * 48u;
    }

    /* 5 warm-up passes (stabilize turbo clock & caches) + 21 sub-quantum measured trials. */
    for (int trial = -5; trial < 21; trial++) {
        uint64_t t0 = 0, t1 = 0;
        if (!read_cycles(&t0)) {
            write_str(STD_ERROR_HANDLE, "FAIL: cycle counter failed at trial start\n");
            ExitProcess(1);
        }
        for (int ex = 0; ex < extra; ex++) {
            if (str_eq(name, "fill")) {
                for (int i = 0; i < 64; i++) {
                    uint32_t c = (i & 1) ? 0xFF203040u : 0x80305070u;
                    im_fill_argb(&s, (im_rect){0, 0, FX(BENCH_W), FX(BENCH_H)}, zr, c);
                }
            } else if (str_eq(name, "rounded")) {
                for (int i = 0; i < 48; i++) {
                    im_fill_argb(&s, (im_rect){FX(40), FX(40), FX(280), FX(200)}, r12, (i & 1) ? 0xFF2B4C7Eu : 0xB0406080u);
                }
            } else if (str_eq(name, "shadow")) {
                im_shadow_cache sc;
                im_shadow_cache_init(&sc, alloc, 4u * 1024u * 1024u);
                for (int i = 0; i < 3; i++) {
                    if (!im_shadow_draw(&s, &sc, (im_rect){FX(96), FX(72), FX(224), FX(168)}, r12, FX(16))) {
                        write_str(STD_ERROR_HANDLE, "FAIL: shadow bench im_shadow_draw failed\n");
                        ExitProcess(1);
                    }
                }
                im_shadow_cache_destroy(&sc);
            } else if (str_eq(name, "layers")) {
                im_layer_ctx lctx;
                im_layer_init(&lctx, &s, alloc, 4u * 1024u * 1024u);
                s.layers = &lctx;
                for (int i = 0; i < 2; i++) {
                    if (im_layer_push(&lctx, (im_rect){FX(60), FX(50), FX(260), FX(190)}, 153u, true, r12) != IM_LAYER_OK) {
                        write_str(STD_ERROR_HANDLE, "FAIL: layers bench im_layer_push failed\n");
                        ExitProcess(1);
                    }
                    im_fill_argb(&s, (im_rect){FX(60), FX(50), FX(260), FX(190)}, r12, 0xFF336699u);
                    im_layer_pop(&lctx);
                }
                s.layers = NULL;
                im_layer_destroy(&lctx);
            } else if (str_eq(name, "buttons_100")) {
                for (int row = 0; row < 10; row++) {
                    for (int col = 0; col < 10; col++) {
                        im_rect b = { FX(10 + col * 30), FX(10 + row * 22), FX(38 + col * 30), FX(30 + row * 22) };
                        im_draw_button(&s, b, (im_button_style)((row + col) % 3), (im_button_state)(col % 4));
                    }
                }
            } else if (str_eq(name, "strokes_100")) {
                for (int i = 0; i < 100; i++) {
                    im_rect b = { FX(10 + i), FX(10 + i), FX(210 + i), FX(50 + i) };
                    im_stroke_argb(&s, b, (im_radii){FX(6), FX(6), FX(6), FX(6)}, FX(2), 0xFF4080C0u);
                }
            } else if (str_eq(name, "premul_100")) {
                for (int i = 0; i < 100; i++) {
                    im_rect b = { FX(10 + i), FX(10 + i), FX(210 + i), FX(50 + i) };
                    im_fill_argb(&s, b, (im_radii){FX(6), FX(6), FX(6), FX(6)}, (i & 1) ? 0xFF4080C0u : 0x90305070u);
                }
            } else if (str_eq(name, "gradients_3")) {
                im_linear_gradient g = {0, 0, 0, IM_ONE, IM_MAPPING_RELATIVE, IM_SPREAD_PAD, IM_GRAD_SPACE_SRGB, k_stops, 2u};
                for (int i = 0; i < 3; i++) {
                    im_rect b = { FX(4 + i * 9), FX(4 + i * 9), FX(76 + i * 9), FX(52 + i * 9) };
                    im_gradient_fill_rect_linear(&s, b, (im_radii){FX(6), FX(6), FX(6), FX(6)}, &g);
                }
            }
        }
        if (!read_cycles(&t1) || t1 < t0) {
            write_str(STD_ERROR_HANDLE, "FAIL: cycle counter failed at trial end\n");
            ExitProcess(1);
        }
        uint64_t dt = t1 - t0;
        if (trial >= 0) {
            uint64_t cpp_x1000 = pixels ? ((dt * 1000u) / pixels) : 0u;
            write_str(STD_OUTPUT_HANDLE, "SCENE ");
            write_str(STD_OUTPUT_HANDLE, name);
            write_str(STD_OUTPUT_HANDLE, " ");
            write_u64(STD_OUTPUT_HANDLE, (uint64_t)trial);
            write_str(STD_OUTPUT_HANDLE, " ");
            write_u64(STD_OUTPUT_HANDLE, dt);
            write_str(STD_OUTPUT_HANDLE, " ");
            write_u64(STD_OUTPUT_HANDLE, pixels);
            write_str(STD_OUTPUT_HANDLE, " ");
            write_u64(STD_OUTPUT_HANDLE, cpp_x1000);
            write_str(STD_OUTPUT_HANDLE, "\n");
        }
    }
}

static bool wtoken_eq(const wchar_t *start, const wchar_t *end, const char *ascii) {
    while (start < end && *ascii) {
        if ((uint32_t)*start != (uint32_t)(unsigned char)*ascii) return false;
        start++; ascii++;
    }
    return start == end && *ascii == 0;
}

static const char *scene_named(const wchar_t *start, const wchar_t *end) {
    for (int i = 0; i < SCENES; i++)
        if (wtoken_eq(start, end, k_scenes[i])) return k_scenes[i];
    return NULL;
}

int im_main(void) {
    heap_ctx hctx = { GetProcessHeap(), 0u };
    im_allocator alloc = { h_alloc, h_realloc, h_free, &hctx };

    bool do_parity = false, do_scroll = false, do_digest = false, no_simd = false, force_plain = false;
    const char *plant_slow_scene = NULL;
    const char *only_scene = NULL;

    /* Parse GetCommandLineW() without shell32.dll so bench stays pure Tier 0. */
    const wchar_t *cmd = GetCommandLineW();
    bool expect_slow_name = false;
    bool expect_scene_name = false;
    int tok_idx = 0;
    while (cmd && *cmd) {
        while (*cmd == L' ' || *cmd == L'\t') cmd++;
        if (!*cmd) break;
        const wchar_t *start = cmd;
        const wchar_t *end = cmd;
        if (*cmd == L'"') {
            cmd++;
            start = cmd;
            while (*cmd && *cmd != L'"') cmd++;
            end = cmd;
            if (*cmd == L'"') cmd++;
        } else {
            while (*cmd && *cmd != L' ' && *cmd != L'\t') cmd++;
            end = cmd;
        }
        if (tok_idx > 0) {
            if (expect_slow_name) {
                plant_slow_scene = scene_named(start, end);
                expect_slow_name = false;
            } else if (expect_scene_name) {
                only_scene = scene_named(start, end);
                expect_scene_name = false;
            } else if (wtoken_eq(start, end, "--verify-parity")) {
                do_parity = true;
            } else if (wtoken_eq(start, end, "--verify-scroll")) {
                do_scroll = true;
            } else if (wtoken_eq(start, end, "--digest")) {
                do_digest = true;
            } else if (wtoken_eq(start, end, "--no-simd")) {
                no_simd = true;
            } else if (wtoken_eq(start, end, "--plain")) {
                force_plain = true;
            } else if (wtoken_eq(start, end, "--plant-slow")) {
                expect_slow_name = true;
            } else if (wtoken_eq(start, end, "--scene")) {
                expect_scene_name = true;
            }
        }
        tok_idx++;
    }

    if (do_parity) {
        int rc = verify_parity();
        if (rc != 0 || hctx.used != 0u) return 1;
        return 0;
    }
    if (do_scroll) {
        int rc = verify_scroll(alloc);
        if (rc != 0 || hctx.used != 0u) return 1;
        return 0;
    }

    if (force_plain) {
        im_draw_set_simd_ops(NULL);
        im_draw_set_force_plain(true);
    } else if (no_simd) {
        im_draw_set_simd_ops(NULL);
        im_draw_set_force_plain(false);
    } else {
        im_draw_set_simd_ops(im_simd_sse2_ops());
        im_draw_set_force_plain(false);
    }
    if (do_digest) return print_digest(alloc) != 0 || hctx.used != 0u;

    /* Pin to one non-CPU0 core FIRST, then warm up that exact core's turbo clock and caches
       before measuring the first scene so trial 0..4 never migrates or ramps mid-measurement. */
    select_cycle_counter();
    {
        im_palette wp = { .theme = IM_DARK };
        im_surface ws = { g_pix, BENCH_W, BENCH_H, BENCH_W, wp, IM_ONE, NULL, NULL, NULL, false };
        im_radii zr = {0, 0, 0, 0};
        uint64_t warm_t0 = 0, warm_now = 0;
        if (!read_cycles(&warm_t0)) return 1;
        for (int wi = 0; wi < 4000; wi++) {
            im_fill_argb(&ws, (im_rect){0, 0, FX(BENCH_W), FX(BENCH_H)}, zr, (wi & 1) ? 0xFF102030u : 0x80203040u);
            if (wi >= 600 && read_cycles(&warm_now) && (warm_now - warm_t0) >= 600000000ULL) break;
        }
    }

    for (int i = 0; i < SCENES; i++) {
        if (only_scene && !str_eq(only_scene, k_scenes[i])) continue;
        run_scene(k_scenes[i], alloc, plant_slow_scene && str_eq(plant_slow_scene, k_scenes[i]));
    }
    im_draw_set_simd_ops(NULL);
    if (hctx.used != 0u) {
        write_str(STD_ERROR_HANDLE, "FAIL: bench leaked memory\n");
        return 1;
    }
    return 0;
}
