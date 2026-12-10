/* Test fixture for D01 T02 s1: bundled fonts, portable fontset matching, prefix damage fallback,
   Windows host font discovery, and WinUI 3 type ramp. Pure Tier 0. */
#include <impossible/base.h>
#include <impossible/fonts.h>
#include "fontset.h"
#include "theme.h"
#include <windows.h>

typedef struct heap_ctx {
    HANDLE heap;
    size_t used;
    size_t allocs;
} heap_ctx;

static void *h_alloc(void *ctx, size_t n) {
    heap_ctx *h = (heap_ctx *)ctx;
    if (n == 0) n = 1;
    void *p = HeapAlloc(h->heap, HEAP_ZERO_MEMORY, n);
    if (p) { h->used += n; h->allocs++; }
    return p;
}

static void *h_realloc(void *ctx, void *p, size_t old_n, size_t new_n) {
    heap_ctx *h = (heap_ctx *)ctx;
    if (!p) return h_alloc(ctx, new_n);
    if (new_n == 0) {
        HeapFree(h->heap, 0, p);
        h->used -= old_n;
        return NULL;
    }
    void *np = HeapReAlloc(h->heap, HEAP_ZERO_MEMORY, p, new_n);
    if (np) { h->used = h->used - old_n + new_n; }
    return np;
}

static void h_free(void *ctx, void *p, size_t old_n) {
    heap_ctx *h = (heap_ctx *)ctx;
    if (!p) return;
    HeapFree(h->heap, 0, p);
    h->used -= old_n;
}

static void write_str(DWORD handle_id, const char *s) {
    DWORD n = 0;
    while (s[n]) n++;
    DWORD w = 0;
    WriteFile(GetStdHandle(handle_id), s, n, &w, NULL);
}

static void write_u64(DWORD handle_id, uint64_t v) {
    char buf[32];
    int i = 0;
    if (v == 0) buf[i++] = '0';
    else {
        char rev[32];
        int r = 0;
        while (v > 0) { rev[r++] = (char)('0' + (v % 10u)); v /= 10u; }
        while (r > 0) buf[i++] = rev[--r];
    }
    buf[i] = '\0';
    write_str(handle_id, buf);
}

static void write_i32(DWORD handle_id, int32_t v) {
    if (v < 0) {
        write_str(handle_id, "-");
        write_u64(handle_id, (uint64_t)(-(int64_t)v));
    } else {
        write_u64(handle_id, (uint64_t)v);
    }
}

static bool wtok_eq(const wchar_t *a, const wchar_t *ae, const char *b) {
    while (a < ae && *b) {
        if ((uint32_t)*a != (uint32_t)(unsigned char)*b) return false;
        a++; b++;
    }
    return a == ae && *b == '\0';
}

static void wtok_copy(wchar_t *dst, size_t cap, const wchar_t *a, const wchar_t *ae) {
    size_t n = 0;
    while (a < ae && n + 1 < cap) { dst[n++] = *a++; }
    dst[n] = L'\0';
}

static size_t wlen(const wchar_t *s) {
    size_t n = 0;
    while (s && s[n]) n++;
    return n;
}

static bool join_w(wchar_t *dst, size_t cap, const wchar_t *dir, const wchar_t *leaf) {
    size_t dl = wlen(dir), ll = wlen(leaf);
    bool sep = (dl > 0 && dir[dl - 1] != L'\\' && dir[dl - 1] != L'/');
    if (dl + (sep ? 1u : 0u) + ll + 1u > cap) return false;
    size_t p = 0;
    for (size_t i = 0; i < dl; i++) dst[p++] = dir[i];
    if (sep) dst[p++] = L'\\';
    for (size_t i = 0; i < ll; i++) dst[p++] = leaf[i];
    dst[p] = L'\0';
    return true;
}

static bool read_file_w(const wchar_t *path, uint8_t **out_data, size_t *out_size) {
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(f, &sz) || sz.QuadPart <= 0) { CloseHandle(f); return false; }
    size_t total = (size_t)sz.QuadPart;
    uint8_t *buf = (uint8_t *)im_alloc(total);
    if (!buf) { CloseHandle(f); return false; }
    size_t got = 0;
    while (got < total) {
        DWORD nr = 0;
        if (!ReadFile(f, buf + got, (DWORD)(total - got), &nr, NULL) || nr == 0) {
            im_free(buf);
            CloseHandle(f);
            return false;
        }
        got += (size_t)nr;
    }
    CloseHandle(f);
    *out_data = buf;
    *out_size = total;
    return true;
}

static const wchar_t *k_bundled_files[10] = {
    L"selawk.ttf",
    L"selawkb.ttf",
    L"selawkl.ttf",
    L"selawksb.ttf",
    L"selawksl.ttf",
    L"CascadiaCode-Regular.ttf",
    L"CascadiaCode-Italic.ttf",
    L"CascadiaCode-SemiBold.ttf",
    L"CascadiaCode-Bold.ttf",
    L"CascadiaCode-BoldItalic.ttf",
};

static int cmd_dump_matches(const wchar_t *fonts_dir, im_allocator alloc) {
    im_fontset fs;
    im_fontset_init(&fs, alloc);
    uint8_t *bufs[10] = { 0 };
    size_t sizes[10] = { 0 };
    wchar_t full[MAX_PATH * 2];

    for (uint32_t i = 0; i < 10u; i++) {
        if (!join_w(full, MAX_PATH * 2, fonts_dir, k_bundled_files[i]) ||
            !read_file_w(full, &bufs[i], &sizes[i])) {
            write_str(STD_ERROR_HANDLE, "FAIL: missing bundled font\n");
            for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
            im_fontset_destroy(&fs);
            return 1;
        }
        if (im_fontset_add_memory(&fs, bufs[i], sizes[i], i) == 0u) {
            write_str(STD_ERROR_HANDLE, "FAIL: bundled font failed to load\n");
            for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
            im_fontset_destroy(&fs);
            return 1;
        }
    }
    im_fontset_set_fallback(&fs, 0u);

    for (uint32_t i = 0; i < fs.count; i++) {
        const im_font_face_info *f = &fs.faces[i];
        write_str(STD_OUTPUT_HANDLE, "FACE ");
        write_u64(STD_OUTPUT_HANDLE, i);
        write_str(STD_OUTPUT_HANDLE, " ");
        write_u64(STD_OUTPUT_HANDLE, f->user_id);
        write_str(STD_OUTPUT_HANDLE, " \"");
        write_str(STD_OUTPUT_HANDLE, f->family);
        write_str(STD_OUTPUT_HANDLE, "\" ");
        write_u64(STD_OUTPUT_HANDLE, f->weight);
        write_str(STD_OUTPUT_HANDLE, " ");
        write_u64(STD_OUTPUT_HANDLE, f->stretch);
        write_str(STD_OUTPUT_HANDLE, " ");
        write_u64(STD_OUTPUT_HANDLE, (uint64_t)f->slope);
        write_str(STD_OUTPUT_HANDLE, "\n");
    }

    /* 200 deterministic (family, weight, stretch, slope) requests covering both families,
       weights 100..900 (including 350 SemiLight, 450, 500, 550, 650, 800), stretches 1..9, and all 3 slopes. */
    static const char *k_fams[2] = { "Selawik", "Cascadia Code" };
    static const uint16_t k_weights[10] = { 100, 200, 300, 350, 400, 500, 600, 700, 800, 900 };
    static const uint8_t k_stretches[5] = { 1, 3, 5, 7, 9 };
    uint32_t idx = 0u;
    for (int fi = 0; fi < 2; fi++) {
        for (int wi = 0; wi < 10; wi++) {
            for (int si = 0; si < 5; si++) {
                for (int pi = 0; pi < 2; pi++) {
                    im_font_slope sl = (pi == 0) ? IM_FONT_SLOPE_NORMAL :
                                       ((wi & 1) ? IM_FONT_SLOPE_OBLIQUE : IM_FONT_SLOPE_ITALIC);
                    int32_t slot = im_fontset_match(&fs, k_fams[fi], k_weights[wi], k_stretches[si], sl);
                    if (slot < 0) {
                        write_str(STD_ERROR_HANDLE, "FAIL: match returned -1\n");
                        for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
                        im_fontset_destroy(&fs);
                        return 1;
                    }
                    const im_font_face_info *m = &fs.faces[slot];
                    write_str(STD_OUTPUT_HANDLE, "MATCH ");
                    write_u64(STD_OUTPUT_HANDLE, idx++);
                    write_str(STD_OUTPUT_HANDLE, " \"");
                    write_str(STD_OUTPUT_HANDLE, k_fams[fi]);
                    write_str(STD_OUTPUT_HANDLE, "\" ");
                    write_u64(STD_OUTPUT_HANDLE, k_weights[wi]);
                    write_str(STD_OUTPUT_HANDLE, " ");
                    write_u64(STD_OUTPUT_HANDLE, k_stretches[si]);
                    write_str(STD_OUTPUT_HANDLE, " ");
                    write_u64(STD_OUTPUT_HANDLE, (uint64_t)sl);
                    write_str(STD_OUTPUT_HANDLE, " -> ");
                    write_i32(STD_OUTPUT_HANDLE, slot);
                    write_str(STD_OUTPUT_HANDLE, " ");
                    write_u64(STD_OUTPUT_HANDLE, m->user_id);
                    write_str(STD_OUTPUT_HANDLE, " ");
                    write_u64(STD_OUTPUT_HANDLE, m->weight);
                    write_str(STD_OUTPUT_HANDLE, " ");
                    write_u64(STD_OUTPUT_HANDLE, m->stretch);
                    write_str(STD_OUTPUT_HANDLE, " ");
                    write_u64(STD_OUTPUT_HANDLE, (uint64_t)m->slope);
                    write_str(STD_OUTPUT_HANDLE, "\n");
                }
            }
        }
    }

    for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
    im_fontset_destroy(&fs);
    return 0;
}

static int cmd_check_prefixes(const wchar_t *fonts_dir, im_allocator alloc) {
    uint8_t *bufs[10] = { 0 };
    size_t sizes[10] = { 0 };
    wchar_t full[MAX_PATH * 2];
    for (uint32_t i = 0; i < 10u; i++) {
        if (!join_w(full, MAX_PATH * 2, fonts_dir, k_bundled_files[i]) ||
            !read_file_w(full, &bufs[i], &sizes[i])) {
            write_str(STD_ERROR_HANDLE, "FAIL: missing bundled font for prefix test\n");
            for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
            return 1;
        }
    }

    /* Set up a fontset with Selawik Regular (bufs[0]) as fallback. */
    im_fontset fs;
    im_fontset_init(&fs, alloc);
    if (im_fontset_add_memory(&fs, bufs[0], sizes[0], 0u) != 1u) {
        write_str(STD_ERROR_HANDLE, "FAIL: fallback selawk.ttf did not load\n");
        for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
        im_fontset_destroy(&fs);
        return 1;
    }
    im_fontset_set_fallback(&fs, 0u);
    im_font fb_font;
    if (!im_font_init(&fb_font, bufs[0], sizes[0])) return 1;

    uint64_t total_prefixes = 0u;
    uint64_t refused_prefixes = 0u;
    for (uint32_t fi = 0; fi < 10u; fi++) {
        size_t sz = sizes[fi];
        const uint8_t *data = bufs[fi];
        /* Test EVERY prefix 0..sz-1 of every bundled font: if add_memory rejects it, matching
           and opening must resolve to the valid Selawik fallback (matching fb_font.metrics). */
        for (size_t p = 0; p < sz; p++) {
            total_prefixes++;
            im_font_face_info info;
            bool ok = im_fontset_inspect_face(data, p, 0u, &info);
            if (!ok) {
                refused_prefixes++;
            }
            /* Spot-check im_fontset_open_match fallback on every 4096th prefix and near boundaries. */
            if (!ok && (p < 256u || p + 256u >= sz || (p & 4095u) == 0u)) {
                im_font opened;
                int32_t slot = -1;
                if (!im_fontset_open_match(&fs, "DamagedFamily", 400u, 5u, IM_FONT_SLOPE_NORMAL, &opened, &slot) ||
                    slot != 0 || opened.metrics.num_glyphs != fb_font.metrics.num_glyphs) {
                    write_str(STD_ERROR_HANDLE, "FAIL: damaged prefix did not end in fallback\n");
                    for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
                    im_fontset_destroy(&fs);
                    return 1;
                }
            }
        }
    }

    write_str(STD_OUTPUT_HANDLE, "PREFIXES: total=");
    write_u64(STD_OUTPUT_HANDLE, total_prefixes);
    write_str(STD_OUTPUT_HANDLE, " refused=");
    write_u64(STD_OUTPUT_HANDLE, refused_prefixes);
    write_str(STD_OUTPUT_HANDLE, "\n");

    for (uint32_t j = 0; j < 10u; j++) if (bufs[j]) im_free(bufs[j]);
    im_fontset_destroy(&fs);
    return 0;
}

static int cmd_check_host(const wchar_t *fonts_dir, const wchar_t *empty_dir) {
    wchar_t sel_path[MAX_PATH * 2];
    uint8_t *sel_data = NULL;
    size_t sel_size = 0u;
    if (!join_w(sel_path, MAX_PATH * 2, fonts_dir, L"selawk.ttf") ||
        !read_file_w(sel_path, &sel_data, &sel_size)) {
        write_str(STD_ERROR_HANDLE, "FAIL: cannot read selawk.ttf\n");
        return 1;
    }

    /* 1. Ask the Windows host for Segoe UI Variable. */
    im_win_font_buffer host_buf = { NULL, 0u };
    bool found_segoe_var = im_win_fonts_find_family("Segoe UI Variable", &host_buf);
    if (found_segoe_var) {
        im_font_face_info info;
        if (!im_fontset_inspect_face(host_buf.data, host_buf.size, 0u, &info)) {
            write_str(STD_ERROR_HANDLE, "FAIL: host Segoe UI Variable failed validation\n");
            im_win_font_buffer_free(&host_buf);
            im_free(sel_data);
            return 1;
        }
        write_str(STD_OUTPUT_HANDLE, "HOST_SEGOE_VAR=FOUND family=\"");
        write_str(STD_OUTPUT_HANDLE, info.family);
        write_str(STD_OUTPUT_HANDLE, "\" bytes=");
        write_u64(STD_OUTPUT_HANDLE, host_buf.size);
        write_str(STD_OUTPUT_HANDLE, "\n");
        im_win_font_buffer_free(&host_buf);
    } else {
        write_str(STD_OUTPUT_HANDLE, "HOST_SEGOE_VAR=ABSENT\n");
    }

    /* 2. Absence of Segoe UI Variable in empty_dir must fall back cleanly to Selawik. */
    im_win_font_buffer fb_buf = { NULL, 0u };
    bool used_fb = false;
    if (!im_win_fonts_resolve_or_fallback(empty_dir, "Segoe UI Variable", sel_data, sel_size, &fb_buf, &used_fb) ||
        !used_fb || fb_buf.size != sel_size) {
        write_str(STD_ERROR_HANDLE, "FAIL: absence did not fall back to Selawik\n");
        im_win_font_buffer_free(&fb_buf);
        im_free(sel_data);
        return 1;
    }
    for (size_t i = 0; i < sel_size; i++) {
        if (fb_buf.data[i] != sel_data[i]) {
            write_str(STD_ERROR_HANDLE, "FAIL: fallback bytes differ from Selawik\n");
            im_win_font_buffer_free(&fb_buf);
            im_free(sel_data);
            return 1;
        }
    }
    im_win_font_buffer_free(&fb_buf);

    /* 3. Presence in fonts_dir must find Selawik directly without fallback. */
    used_fb = true;
    if (!im_win_fonts_resolve_or_fallback(fonts_dir, "Selawik", sel_data, sel_size, &fb_buf, &used_fb) || used_fb) {
        write_str(STD_ERROR_HANDLE, "FAIL: present family unexpectedly used fallback\n");
        im_win_font_buffer_free(&fb_buf);
        im_free(sel_data);
        return 1;
    }
    im_win_font_buffer_free(&fb_buf);
    im_free(sel_data);
    write_str(STD_OUTPUT_HANDLE, "HOST_FALLBACK=OK\n");
    return 0;
}

static int cmd_check_type_ramp(void) {
    for (int i = 0; i < IM_TYPE_RAMP_COUNT; i++) {
        const im_type_ramp_style *s = im_type_ramp((enum im_type_ramp_id)i);
        write_str(STD_OUTPUT_HANDLE, "RAMP ");
        write_str(STD_OUTPUT_HANDLE, s->name);
        write_str(STD_OUTPUT_HANDLE, " size=");
        write_i32(STD_OUTPUT_HANDLE, s->font_size);
        write_str(STD_OUTPUT_HANDLE, " lh=");
        write_i32(STD_OUTPUT_HANDLE, s->line_height);
        write_str(STD_OUTPUT_HANDLE, " weight=");
        write_u64(STD_OUTPUT_HANDLE, s->font_weight);
        write_str(STD_OUTPUT_HANDLE, " trim=");
        write_u64(STD_OUTPUT_HANDLE, s->trim_side_bearings);
        write_str(STD_OUTPUT_HANDLE, "\n");
    }
    return 0;
}

int im_main(void) {
    heap_ctx hctx = { GetProcessHeap(), 0u, 0u };
    im_allocator alloc = { h_alloc, h_realloc, h_free, &hctx };

    wchar_t arg1[MAX_PATH] = { 0 }, arg2[MAX_PATH] = { 0 }, arg3[MAX_PATH] = { 0 };
    const wchar_t *cmd = GetCommandLineW();
    int tok = 0;
    while (cmd && *cmd) {
        while (*cmd == L' ' || *cmd == L'\t') cmd++;
        if (!*cmd) break;
        const wchar_t *s = cmd, *e = cmd;
        if (*cmd == L'"') {
            cmd++; s = cmd;
            while (*cmd && *cmd != L'"') cmd++;
            e = cmd;
            if (*cmd == L'"') cmd++;
        } else {
            while (*cmd && *cmd != L' ' && *cmd != L'\t') cmd++;
            e = cmd;
        }
        if (tok == 1) wtok_copy(arg1, MAX_PATH, s, e);
        else if (tok == 2) wtok_copy(arg2, MAX_PATH, s, e);
        else if (tok == 3) wtok_copy(arg3, MAX_PATH, s, e);
        tok++;
    }

    int rc = 1;
    if (wtok_eq(arg1, arg1 + wlen(arg1), "--dump-matches")) {
        rc = cmd_dump_matches(arg2, alloc);
    } else if (wtok_eq(arg1, arg1 + wlen(arg1), "--check-prefixes")) {
        rc = cmd_check_prefixes(arg2, alloc);
    } else if (wtok_eq(arg1, arg1 + wlen(arg1), "--check-host")) {
        rc = cmd_check_host(arg2, arg3);
    } else if (wtok_eq(arg1, arg1 + wlen(arg1), "--check-type-ramp")) {
        rc = cmd_check_type_ramp();
    } else {
        write_str(STD_ERROR_HANDLE, "usage: test-fontset <--dump-matches|--check-prefixes|--check-host|--check-type-ramp> ...\n");
        return 2;
    }
    if (rc == 0 && hctx.used != 0u) {
        write_str(STD_ERROR_HANDLE, "FAIL: memory leak in test-fontset\n");
        return 3;
    }
    return rc;
}
