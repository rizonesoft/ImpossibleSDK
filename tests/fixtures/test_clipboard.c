/* D07 T01 s2: clipboard pure codec/validator/40-bad-block tests (default, zero desktop clipboard access)
   plus explicit --live-clipboard and cross-process helper modes for hosted windows-latest CI. */
#include <impossible/base.h>
#include <impossible/clipboard.h>
#include <impossible/window.h>
#include <impossible/win_host.h>
#include "../../src/window_state.h"
#include "../../src/clipboard_parse.h"
#include "../../ui/host.h"
#include <windows.h>

static void write_str(const char *s) {
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    DWORD n = 0;
    while (s[n]) n++;
    DWORD w = 0;
    WriteFile(out, s, n, &w, NULL);
}

static void write_u64(uint64_t v) {
    char buf[24];
    int i = 0;
    if (v == 0) buf[i++] = '0';
    else {
        char rev[24];
        int r = 0;
        while (v > 0 && r < 24) { rev[r++] = (char)('0' + (v % 10)); v /= 10; }
        while (r > 0) buf[i++] = rev[--r];
    }
    buf[i] = '\0';
    write_str(buf);
}

#define CHECK(cond, msg) do { if (!(cond)) { write_str("FAIL: " msg "\n"); return 1; } } while (0)

static bool str_eq(const char *a, const char *b) {
    if (!a || !b) return false;
    while (*a && *b) { if (*a != *b) return false; a++; b++; }
    return *a == *b;
}

static size_t cstr_len(const char *s) {
    size_t n = 0;
    while (s && s[n]) n++;
    return n;
}

static uint64_t now_ms(void) {
    LARGE_INTEGER f = {0}, t = {0};
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return f.QuadPart > 0 ? (uint64_t)((t.QuadPart * 1000LL) / f.QuadPart) : 0u;
}

/* ---------- 1. Pure tests (default mode: zero desktop clipboard access) ---------- */

static int test_pure_text_and_10m_roundtrip(void) {
    /* Empty string */
    size_t units = 99;
    CHECK(im_clip_utf8_to_utf16_len("", 0, &units) == IM_CLIP_PARSE_OK && units == 0, "empty utf8 len");
    uint8_t empty_u16[2] = { 0xFF, 0xFF };
    size_t out_b = 0;
    CHECK(im_clip_utf8_to_utf16_bytes("", 0, empty_u16, sizeof(empty_u16), &out_b) == IM_CLIP_PARSE_OK &&
          out_b == 2 && empty_u16[0] == 0 && empty_u16[1] == 0, "empty utf16 encode");
    char empty_dec[4] = { 'x', 'y', 'z', 0 };
    size_t dec_len = 99;
    CHECK(im_clip_decode_unicodetext(empty_u16, 2, empty_dec, sizeof(empty_dec), &dec_len) == IM_CLIP_PARSE_OK &&
          dec_len == 0 && empty_dec[0] == '\0', "empty utf16 decode");

    /* Mixed BMP + non-BMP (ASCII, Latin, CJK, Cyrillic, emoji U+1F600, CJK Ext-B U+20000) */
    const char *sample = "Hello, \xC3\xA9 \xE4\xB8\xAD \xD0\xAF \xF0\x9F\x98\x80 \xF0\xA0\x80\x80!";
    size_t slen = cstr_len(sample);
    uint8_t u16buf[128];
    CHECK(im_clip_utf8_to_utf16_bytes(sample, slen, u16buf, sizeof(u16buf), &out_b) == IM_CLIP_PARSE_OK,
          "sample encode");
    char u8buf[128];
    CHECK(im_clip_decode_unicodetext(u16buf, out_b, u8buf, sizeof(u8buf), &dec_len) == IM_CLIP_PARSE_OK &&
          dec_len == slen && str_eq(u8buf, sample), "sample roundtrip exact");

    /* Invalid UTF-8 & embedded NUL rejected */
    const char emb_nul[5] = { 'a', 'b', '\0', 'c', 'd' };
    CHECK(im_clip_utf8_to_utf16_len(emb_nul, 5, &units) == IM_CLIP_PARSE_INVALID, "embedded NUL rejected");
    const char overlong[2] = { (char)0xC0, (char)0xAF };
    CHECK(im_clip_utf8_to_utf16_len(overlong, 2, &units) == IM_CLIP_PARSE_INVALID, "overlong rejected");
    const char lone_surr[3] = { (char)0xED, (char)0xA0, (char)0x80 };
    CHECK(im_clip_utf8_to_utf16_len(lone_surr, 3, &units) == IM_CLIP_PARSE_INVALID, "utf8 surrogate rejected");
    const char too_high[4] = { (char)0xF4, (char)0x90, (char)0x80, (char)0x80 };
    CHECK(im_clip_utf8_to_utf16_len(too_high, 4, &units) == IM_CLIP_PARSE_INVALID, ">U+10FFFF rejected");
    const char trunc3[2] = { (char)0xE4, (char)0xB8 };
    CHECK(im_clip_utf8_to_utf16_len(trunc3, 2, &units) == IM_CLIP_PARSE_INVALID, "truncated utf8 rejected");

    /* 10,000,000-character round trip with non-BMP emoji at the boundary */
    HANDLE heap = GetProcessHeap();
    const size_t total_chars = 10000000u;
    const size_t ascii_count = total_chars - 2u; /* 9,999,998 ASCII + 2 non-BMP 4-byte emoji = 10,000,000 codepoints */
    const size_t big_u8_len = ascii_count + 8u;
    char *big_u8 = (char *)HeapAlloc(heap, 0, big_u8_len + 1u);
    CHECK(big_u8 != NULL, "alloc 10M utf8");
    for (size_t i = 0; i < ascii_count; i++) big_u8[i] = (char)('A' + (i % 26u));
    /* Append two U+1F600 (F0 9F 98 80) at the 10M boundary */
    big_u8[ascii_count + 0] = (char)0xF0; big_u8[ascii_count + 1] = (char)0x9F;
    big_u8[ascii_count + 2] = (char)0x98; big_u8[ascii_count + 3] = (char)0x80;
    big_u8[ascii_count + 4] = (char)0xF0; big_u8[ascii_count + 5] = (char)0x9F;
    big_u8[ascii_count + 6] = (char)0x98; big_u8[ascii_count + 7] = (char)0x80;
    big_u8[big_u8_len] = '\0';

    CHECK(im_clip_utf8_to_utf16_len(big_u8, big_u8_len, &units) == IM_CLIP_PARSE_OK, "10M measure");
    CHECK(units == ascii_count + 4u, "10M utf16 units includes 2 surrogate pairs");
    size_t u16_bytes = (units + 1u) * 2u;
    uint8_t *big_u16 = (uint8_t *)HeapAlloc(heap, 0, u16_bytes);
    CHECK(big_u16 != NULL, "alloc 10M utf16");
    CHECK(im_clip_utf8_to_utf16_bytes(big_u8, big_u8_len, big_u16, u16_bytes, &out_b) == IM_CLIP_PARSE_OK &&
          out_b == u16_bytes, "10M encode");
    char *big_dec = (char *)HeapAlloc(heap, 0, big_u8_len + 1u);
    CHECK(big_dec != NULL, "alloc 10M decode");
    CHECK(im_clip_decode_unicodetext(big_u16, u16_bytes, big_dec, big_u8_len + 1u, &dec_len) == IM_CLIP_PARSE_OK &&
          dec_len == big_u8_len, "10M decode");
    bool match = true;
    for (size_t i = 0; i < big_u8_len; i++) {
        if (big_dec[i] != big_u8[i]) { match = false; break; }
    }
    CHECK(match && big_dec[big_u8_len] == '\0', "10M byte-for-byte match");
    HeapFree(heap, 0, big_dec);
    HeapFree(heap, 0, big_u16);
    HeapFree(heap, 0, big_u8);
    return 0;
}

static int test_pure_40_bad_blocks_and_valid_dropfiles(void) {
    /* 40 distinct planted bad blocks (30 DROPFILES + 10 CF_UNICODETEXT) must ALL be refused. */
    uint8_t b[40][64];
    size_t sz[40];
    bool is_drop[40];
    for (int i = 0; i < 40; i++) {
        for (int j = 0; j < 64; j++) b[i][j] = 0;
        sz[i] = 0;
        is_drop[i] = true;
    }

    /* 0..4: truncated DROPFILES headers (0, 1, 4, 16, 19 bytes) */
    sz[0] = 0; sz[1] = 1; sz[2] = 4; sz[3] = 16; sz[4] = 19;
    /* 5..9: pFiles < 20 (0, 1, 10, 18, 19) with 40-byte buffer */
    uint32_t bad_pfiles_low[5] = { 0, 1, 10, 18, 19 };
    for (int i = 0; i < 5; i++) { im_clip_wr32(b[5 + i], bad_pfiles_low[i]); im_clip_wr32(b[5 + i] + 16, 1); sz[5 + i] = 40; }
    /* 10..14: pFiles >= block_bytes (20 on 20, 21 on 20, 41 on 40, 1000 on 40, 0xFFFFFFFF on 40) */
    uint32_t bad_pfiles_hi[5] = { 20, 21, 41, 1000, 0xFFFFFFFFu };
    size_t hi_sz[5] = { 20, 20, 40, 40, 40 };
    for (int i = 0; i < 5; i++) { im_clip_wr32(b[10 + i], bad_pfiles_hi[i]); im_clip_wr32(b[10 + i] + 16, 1); sz[10 + i] = hi_sz[i]; }
    /* 15..16: odd pFiles (21, 23) with fWide=1 */
    im_clip_wr32(b[15], 21); im_clip_wr32(b[15] + 16, 1); b[15][21] = 'A'; sz[15] = 32;
    im_clip_wr32(b[16], 23); im_clip_wr32(b[16] + 16, 1); b[16][23] = 'A'; sz[16] = 32;
    /* 17: fWide=1 empty list (immediate 0x0000) */
    im_clip_wr32(b[17], 20); im_clip_wr32(b[17] + 16, 1); sz[17] = 24;
    /* 18: fWide=0 empty list (immediate 0x00) */
    im_clip_wr32(b[18], 20); im_clip_wr32(b[18] + 16, 0); sz[18] = 24;
    /* 19: fWide=1 1 byte after pFiles (cannot hold wchar) */
    im_clip_wr32(b[19], 20); im_clip_wr32(b[19] + 16, 1); b[19][20] = 'A'; sz[19] = 21;
    /* 20: fWide=1 missing string NUL */
    im_clip_wr32(b[20], 20); im_clip_wr32(b[20] + 16, 1);
    im_clip_wr16(b[20] + 20, 'C'); im_clip_wr16(b[20] + 22, ':'); sz[20] = 24;
    /* 21: fWide=1 has string NUL but missing list terminator NUL */
    im_clip_wr32(b[21], 20); im_clip_wr32(b[21] + 16, 1);
    im_clip_wr16(b[21] + 20, 'C'); im_clip_wr16(b[21] + 22, 0); sz[21] = 24;
    /* 22: fWide=1 trailing 1 byte instead of 2-byte list NUL */
    im_clip_wr32(b[22], 20); im_clip_wr32(b[22] + 16, 1);
    im_clip_wr16(b[22] + 20, 'C'); im_clip_wr16(b[22] + 22, 0); b[22][24] = 0; sz[22] = 25;
    /* 23: fWide=1 lone high surrogate in path */
    im_clip_wr32(b[23], 20); im_clip_wr32(b[23] + 16, 1);
    im_clip_wr16(b[23] + 20, 0xD800u); im_clip_wr16(b[23] + 22, 0); im_clip_wr16(b[23] + 24, 0); sz[23] = 26;
    /* 24: fWide=1 lone low surrogate in path */
    im_clip_wr32(b[24], 20); im_clip_wr32(b[24] + 16, 1);
    im_clip_wr16(b[24] + 20, 0xDC00u); im_clip_wr16(b[24] + 22, 0); im_clip_wr16(b[24] + 24, 0); sz[24] = 26;
    /* 25: fWide=1 high surrogate followed by ASCII instead of low surrogate */
    im_clip_wr32(b[25], 20); im_clip_wr32(b[25] + 16, 1);
    im_clip_wr16(b[25] + 20, 0xD800u); im_clip_wr16(b[25] + 22, 'a'); im_clip_wr16(b[25] + 24, 0); im_clip_wr16(b[25] + 26, 0); sz[25] = 28;
    /* 26: fWide=1 second path missing NUL */
    im_clip_wr32(b[26], 20); im_clip_wr32(b[26] + 16, 1);
    im_clip_wr16(b[26] + 20, 'a'); im_clip_wr16(b[26] + 22, 0); im_clip_wr16(b[26] + 24, 'b'); sz[26] = 26;
    /* 27: fWide=0 missing string NUL */
    im_clip_wr32(b[27], 20); im_clip_wr32(b[27] + 16, 0);
    b[27][20] = 'C'; b[27][21] = ':'; sz[27] = 22;
    /* 28: fWide=0 has string NUL but missing list terminator NUL */
    im_clip_wr32(b[28], 20); im_clip_wr32(b[28] + 16, 0);
    b[28][20] = 'C'; b[28][21] = 0; sz[28] = 22;
    /* 29: fWide=0 second path missing terminator */
    im_clip_wr32(b[29], 20); im_clip_wr32(b[29] + 16, 0);
    b[29][20] = 'a'; b[29][21] = 0; b[29][22] = 'b'; sz[29] = 23;

    /* 30..39: 10 bad CF_UNICODETEXT blocks */
    for (int i = 30; i < 40; i++) is_drop[i] = false;
    sz[30] = 0;
    b[31][0] = 'A'; sz[31] = 1;
    im_clip_wr16(b[32], 'A'); sz[32] = 2; /* no NUL */
    im_clip_wr16(b[33], 'A'); im_clip_wr16(b[33] + 2, 'B'); b[33][4] = 0; sz[33] = 5; /* trailing 1 byte not full NUL */
    im_clip_wr16(b[34], 0xD800u); im_clip_wr16(b[34] + 2, 0); sz[34] = 4; /* lone high surrogate */
    im_clip_wr16(b[35], 0xDBFFu); im_clip_wr16(b[35] + 2, 'x'); im_clip_wr16(b[35] + 4, 0); sz[35] = 6; /* bad pair */
    im_clip_wr16(b[36], 0xDC00u); im_clip_wr16(b[36] + 2, 0); sz[36] = 4; /* lone low surrogate */
    im_clip_wr16(b[37], 0xDFFFu); im_clip_wr16(b[37] + 2, 0); sz[37] = 4; /* lone low max */
    im_clip_wr16(b[38], 'A'); im_clip_wr16(b[38] + 2, 0xD83Du); sz[38] = 4; /* high at EOF */
    im_clip_wr16(b[39], 0xD83Du); im_clip_wr16(b[39] + 2, 0xD83Du); im_clip_wr16(b[39] + 4, 0); sz[39] = 6; /* two highs */

    int refused = 0;
    for (int i = 0; i < 40; i++) {
        size_t a = 0, c = 0;
        im_clip_parse_status st = is_drop[i]
            ? im_clip_validate_dropfiles(sz[i] == 0 ? NULL : b[i], sz[i], &a, &c)
            : im_clip_validate_unicodetext(sz[i] == 0 ? NULL : b[i], sz[i], &a, &c);
        CHECK(st == IM_CLIP_PARSE_MALFORMED, "bad block refused as MALFORMED");
        refused++;
    }
    CHECK(refused == 40, "all 40 planted bad blocks refused");

    /* Valid wide DROPFILES with non-ASCII + non-BMP paths and custom pFiles=24 + trailing heap padding */
    const char *paths[3] = {
        "C:\\Users\\test\\caf\xC3\xA9.txt",
        "D:\\\xE6\x96\x87\xE6\xA1\xA3\\report.pdf",
        "E:\\dir\\\xF0\x9F\x98\x80.bin",
    };
    uint8_t built[512];
    size_t built_sz = 0;
    CHECK(im_clip_build_dropfiles_wide(paths, 3, built, sizeof(built), &built_sz) == IM_CLIP_PARSE_OK,
          "build valid wide DROPFILES");
    char *out_p[3];
    char arena[512];
    size_t out_n = 0;
    CHECK(im_clip_decode_dropfiles(built, built_sz + 8u /* simulated GlobalSize rounding */, out_p, 3, arena, sizeof(arena), &out_n) == IM_CLIP_PARSE_OK,
          "decode valid wide DROPFILES with heap padding");
    CHECK(out_n == 3 && str_eq(out_p[0], paths[0]) && str_eq(out_p[1], paths[1]) && str_eq(out_p[2], paths[2]),
          "decoded wide paths match in order");

    /* Valid ANSI (fWide=0) DROPFILES with pFiles=24 */
    uint8_t ansi[64] = {0};
    im_clip_wr32(ansi, 24u);
    im_clip_wr32(ansi + 16, 0u);
    const char *ap1 = "C:\\a.txt";
    const char *ap2 = "D:\\caf\xE9.txt"; /* Latin-1 0xE9 -> UTF-8 C3 A9 */
    size_t off = 24;
    for (size_t i = 0; ap1[i]; i++) ansi[off++] = (uint8_t)ap1[i];
    ansi[off++] = 0;
    for (size_t i = 0; ap2[i]; i++) ansi[off++] = (uint8_t)ap2[i];
    ansi[off++] = 0;
    ansi[off++] = 0;
    CHECK(im_clip_decode_dropfiles(ansi, off, out_p, 3, arena, sizeof(arena), &out_n) == IM_CLIP_PARSE_OK,
          "decode valid ANSI DROPFILES");
    CHECK(out_n == 2 && str_eq(out_p[0], "C:\\a.txt") && str_eq(out_p[1], "D:\\caf\xC3\xA9.txt"),
          "decoded ANSI paths match in order");
    return 0;
}

static int test_pure_format_table_and_host_adapter(void) {
    CHECK(str_eq(im_clip_standard_format_name(13u), "CF_UNICODETEXT"), "CF_UNICODETEXT name");
    CHECK(str_eq(im_clip_standard_format_name(15u), "CF_HDROP"), "CF_HDROP name");
    CHECK(str_eq(im_clip_standard_format_name(2u), "CF_BITMAP"), "CF_BITMAP name");
    CHECK(str_eq(im_clip_standard_format_name(0x80u), "CF_OWNERDISPLAY"), "CF_OWNERDISPLAY name");
    CHECK(im_clip_standard_format_name(0xC123u) == NULL, "registered format not standard");
    CHECK(im_clip_format_is_non_memory(2u) && im_clip_format_is_non_memory(9u) &&
          im_clip_format_is_non_memory(14u) && im_clip_format_is_non_memory(0x80u),
          "non-memory formats classified");
    CHECK(!im_clip_format_is_non_memory(13u) && !im_clip_format_is_non_memory(15u),
          "memory formats classified");
    char fb[32];
    im_clip_format_fallback_name(49152u, fb, sizeof(fb));
    CHECK(str_eq(fb, "Format #49152"), "fallback format label");

    CHECK(str_eq(im_clipboard_error_name(IM_CLIPBOARD_ERR_BUSY), "busy"), "busy error name");
    CHECK(str_eq(im_clipboard_error_name(IM_CLIPBOARD_ERR_MALFORMED), "malformed"), "malformed error name");
    CHECK(str_eq(im_clipboard_error_name(IM_CLIPBOARD_ERR_PARTIAL), "partial"), "partial error name");

    /* im_win_host_add_clipboard validation & preservation of existing callbacks */
    CHECK(!im_win_host_add_clipboard(NULL) && im_clipboard_last_error() == IM_CLIPBOARD_ERR_INVALID,
          "add_clipboard refuses NULL host");
    im_host v1 = {0};
    im_win_host_init(&v1, NULL);
    void *orig_now = (void *)v1.now_ms;
    v1.version = 1u;
    v1.size = IM_HOST_V1_SIZE;
    CHECK(!im_win_host_add_clipboard(&v1) && v1.clipboard_get_utf8 == NULL && (void *)v1.now_ms == orig_now,
          "add_clipboard refuses v1 host without mutating");
    im_host undersized = {0};
    im_win_host_init(&undersized, NULL);
    undersized.size = IM_HOST_V2_SIZE - 1u;
    CHECK(!im_win_host_add_clipboard(&undersized) && undersized.clipboard_get_utf8 == NULL,
          "add_clipboard refuses undersized v2 host");
    im_host h = {0};
    im_win_host_init(&h, NULL);
    CHECK(h.clipboard_get_utf8 == NULL && h.clipboard_set_utf8 == NULL, "Tier 1 host leaves clipboard empty");
    CHECK(im_win_host_add_clipboard(&h), "add_clipboard succeeds on v4 host");
    CHECK(h.clipboard_get_utf8 != NULL && h.clipboard_set_utf8 != NULL, "clipboard slots populated");
    CHECK(h.now_ms != NULL && h.alloc != NULL && h.set_cursor != NULL, "existing callbacks preserved");
    uint32_t t0 = im_host_now_ms(&h);
    Sleep(1);
    uint32_t t1 = im_host_now_ms(&h);
    CHECK(t1 >= t0, "non-clipboard callback now_ms works after attach");
    void *mem = im_host_alloc(&h, 32);
    CHECK(mem != NULL, "non-clipboard callback alloc works after attach");
    im_host_free(&h, mem, 32);
    return 0;
}

/* ---------- 2. Live Windows clipboard tests (ONLY under explicit --live-clipboard on CI) ---------- */

static void dummy_paint(im_window *w, im_canvas *c) { (void)w; (void)c; }

static int test_live_clipboard(void) {
    /* A. Bound window, unbound, closed owner, empty vs absent, truncation & retry-after-replacement */
    im_window win = { .title = L"ClipOwner", .width = 160, .height = 120, .paint = dummy_paint };
    CHECK(im_window_open(&win, false), "open clipboard owner window");

    im_host h_bound = {0};
    im_win_host_init(&h_bound, &win);
    CHECK(im_win_host_add_clipboard(&h_bound), "attach clipboard to bound host");

    /* Empty text round trip */
    CHECK(im_host_clipboard_set_utf8(&h_bound, "", 0) == IM_HOST_OK, "set empty text");
    size_t out_len = 99;
    CHECK(im_host_clipboard_get_utf8(&h_bound, NULL, 0, &out_len) == IM_HOST_OK && out_len == 0,
          "query empty text len == 0");
    char small_buf[8] = "abcdefg";
    CHECK(im_host_clipboard_get_utf8(&h_bound, small_buf, sizeof(small_buf), &out_len) == IM_HOST_OK &&
          out_len == 0 && small_buf[0] == '\0', "read empty text");

    /* Absent text (clipboard emptied) */
    CHECK(OpenClipboard(win.state->native) && EmptyClipboard() && CloseClipboard(), "empty clipboard");
    CHECK(im_host_clipboard_get_utf8(&h_bound, NULL, 0, &out_len) == IM_HOST_FAILED &&
          im_clipboard_last_error() == IM_CLIPBOARD_ERR_NO_DATA, "absent text reports NO_DATA");

    /* Exact capacity, truncation, and retry-after-replacement */
    const char *s1 = "hello-world";
    CHECK(im_host_clipboard_set_utf8(&h_bound, s1, cstr_len(s1)) == IM_HOST_OK, "set s1");
    CHECK(im_host_clipboard_get_utf8(&h_bound, NULL, 0, &out_len) == IM_HOST_OK && out_len == 11, "query s1 len");
    char exact[12];
    CHECK(im_host_clipboard_get_utf8(&h_bound, exact, sizeof(exact), &out_len) == IM_HOST_OK &&
          out_len == 11 && str_eq(exact, s1), "exact capacity read");
    char trunc[6];
    CHECK(im_host_clipboard_get_utf8(&h_bound, trunc, sizeof(trunc), &out_len) == IM_HOST_OK &&
          out_len == 11 && str_eq(trunc, "hello"), "truncation returns full len + NUL prefix");
    /* Another writer replaces with longer text before caller retries */
    const char *s2 = "much-longer-replacement-\xF0\x9F\x98\x80";
    CHECK(im_clipboard_set_text(NULL, s2, cstr_len(s2)), "replace with longer text");
    CHECK(im_host_clipboard_get_utf8(&h_bound, exact, sizeof(exact), &out_len) == IM_HOST_OK &&
          out_len == cstr_len(s2) && out_len >= sizeof(exact), "retry sees new longer length");
    char retry_buf[64];
    CHECK(im_host_clipboard_get_utf8(&h_bound, retry_buf, sizeof(retry_buf), &out_len) == IM_HOST_OK &&
          out_len == cstr_len(s2) && str_eq(retry_buf, s2), "reallocated retry reads exact new text");

    /* Close owner window -> host still works via lazy HWND_MESSAGE fallback */
    CHECK(im_window_close(&win), "close clipboard owner window");
    CHECK(im_host_clipboard_set_utf8(&h_bound, "after-close", 11) == IM_HOST_OK, "set after owner close");
    CHECK(im_host_clipboard_get_utf8(&h_bound, retry_buf, sizeof(retry_buf), &out_len) == IM_HOST_OK &&
          str_eq(retry_buf, "after-close"), "get after owner close");

    /* B. Mixed-clipboard format enumeration including registered format + non-memory CF_BITMAP */
    UINT reg_fmt = RegisterClipboardFormatW(L"ImpossibleSDK.LiveMixedFormat");
    CHECK(reg_fmt != 0u, "register mixed format");
    HGLOBAL h_reg = GlobalAlloc(GMEM_MOVEABLE, 7);
    CHECK(h_reg != NULL, "alloc mixed reg");
    uint8_t *rp = (uint8_t *)GlobalLock(h_reg);
    for (int i = 0; i < 7; i++) rp[i] = (uint8_t)(0x40 + i);
    GlobalUnlock(h_reg);
    uint32_t bmp_px[16] = {0};
    HBITMAP h_bmp = CreateBitmap(4, 4, 1, 32, bmp_px);
    CHECK(h_bmp != NULL, "create 4x4 bitmap");
    CHECK(im_clipboard_set_text(NULL, "mixed", 5), "seed text for mixed");
    CHECK(OpenClipboard(NULL), "open for mixed");
    /* Re-open with a real owner via a temporary message window by writing via set_private first, then adding CF_BITMAP */
    CloseClipboard();
    im_window win2 = { .title = L"MixOwner", .width = 120, .height = 100, .paint = dummy_paint };
    CHECK(im_window_open(&win2, false), "open mix owner");
    CHECK(OpenClipboard(win2.state->native) && EmptyClipboard(), "open+empty mix");
    CHECK(SetClipboardData(reg_fmt, h_reg) != NULL, "publish reg_fmt");
    CHECK(SetClipboardData(CF_BITMAP, h_bmp) != NULL, "publish CF_BITMAP");
    HGLOBAL h_txt = GlobalAlloc(GMEM_MOVEABLE, 4);
    uint8_t *tp = (uint8_t *)GlobalLock(h_txt);
    im_clip_wr16(tp, 'Z'); im_clip_wr16(tp + 2, 0);
    GlobalUnlock(h_txt);
    CHECK(SetClipboardData(CF_UNICODETEXT, h_txt) != NULL, "publish CF_UNICODETEXT");
    CloseClipboard();

    /* Collect independent Win32 format IDs */
    UINT win_ids[32];
    size_t win_n = 0;
    CHECK(OpenClipboard(win2.state->native), "open independent enum");
    for (UINT f = EnumClipboardFormats(0); f != 0 && win_n < 32; f = EnumClipboardFormats(f)) {
        win_ids[win_n++] = f;
    }
    CloseClipboard();

    im_clipboard_format_info *fmts = NULL;
    size_t fcount = 0;
    CHECK(im_clipboard_list_formats(&win2, &fmts, &fcount), "list_formats");
    CHECK(fcount == win_n, "list_formats count equals Windows EnumClipboardFormats");
    bool saw_reg = false, saw_bmp = false, saw_txt = false;
    for (size_t i = 0; i < fcount; i++) {
        CHECK(fmts[i].id == win_ids[i], "format ID matches Windows order");
        if (fmts[i].id == reg_fmt) {
            CHECK(str_eq(fmts[i].name, "ImpossibleSDK.LiveMixedFormat") && fmts[i].size_available && fmts[i].size_bytes >= 7,
                  "registered format name and size");
            saw_reg = true;
        } else if (fmts[i].id == CF_BITMAP) {
            CHECK(str_eq(fmts[i].name, "CF_BITMAP") && !fmts[i].size_available && fmts[i].size_bytes == 0,
                  "CF_BITMAP reports size_available=false");
            saw_bmp = true;
        } else if (fmts[i].id == CF_UNICODETEXT) {
            CHECK(str_eq(fmts[i].name, "CF_UNICODETEXT") && fmts[i].size_available && fmts[i].size_bytes >= 4,
                  "CF_UNICODETEXT reports size_available=true");
            saw_txt = true;
        }
    }
    CHECK(saw_reg && saw_bmp && saw_txt, "all three mixed formats observed");
    im_clipboard_free(fmts);

    /* C. Live OS malformed CF_HDROP blocks rejected by public im_clipboard_get_files + clipboard unlocked */
    uint8_t mal1[12] = {0}; /* truncated header */
    uint8_t mal2[24] = {0}; im_clip_wr32(mal2, 999u); im_clip_wr32(mal2 + 16, 1u); /* bad pFiles */
    uint8_t mal3[24] = {0}; im_clip_wr32(mal3, 20u); im_clip_wr32(mal3 + 16, 1u); im_clip_wr16(mal3 + 20, 'X'); im_clip_wr16(mal3 + 22, 0); /* missing list NUL */
    const uint8_t *mals[3] = { mal1, mal2, mal3 };
    const size_t mal_sz[3] = { sizeof(mal1), sizeof(mal2), sizeof(mal3) };
    for (int i = 0; i < 3; i++) {
        HGLOBAL hm = GlobalAlloc(GMEM_MOVEABLE, mal_sz[i]);
        uint8_t *mp = (uint8_t *)GlobalLock(hm);
        for (size_t k = 0; k < mal_sz[i]; k++) mp[k] = mals[i][k];
        GlobalUnlock(hm);
        CHECK(OpenClipboard(win2.state->native) && EmptyClipboard() && SetClipboardData(CF_HDROP, hm) != NULL && CloseClipboard(),
              "publish malformed CF_HDROP");
        im_clipboard_files files = { .paths = (char **)(uintptr_t)1, .count = 99 };
        CHECK(!im_clipboard_get_files(&win2, &files), "public get_files refuses malformed OS block");
        CHECK(im_clipboard_last_error() == IM_CLIPBOARD_ERR_MALFORMED && files.paths == NULL && files.count == 0,
              "malformed OS block reports MALFORMED and clears output");
        CHECK(OpenClipboard(win2.state->native) && CloseClipboard(), "clipboard remains unlocked after rejection");
    }

    /* D. Private format + plain-text fallback + all 3 fault-injection stages */
    const uint8_t priv_payload[5] = { 0x00, 0x11, 0x22, 0xFF, 0x42 };
    CHECK(im_clipboard_set_private_with_text(&win2, "ImpossibleSDK.PrivateTest",
                                             priv_payload, sizeof(priv_payload),
                                             "plain-fallback", 14),
          "set private with text");
    uint8_t *got_priv = NULL;
    size_t got_priv_len = 0;
    CHECK(im_clipboard_get_private(&win2, "ImpossibleSDK.PrivateTest", &got_priv, &got_priv_len), "get private");
    CHECK(got_priv_len >= sizeof(priv_payload), "private len");
    for (size_t i = 0; i < sizeof(priv_payload); i++) CHECK(got_priv[i] == priv_payload[i], "private bytes match");
    im_clipboard_free(got_priv);
    char *got_txt = NULL;
    size_t got_txt_len = 0;
    CHECK(im_clipboard_get_text(&win2, &got_txt, &got_txt_len) && got_txt_len == 14 && str_eq(got_txt, "plain-fallback"),
          "plain-text fallback readable");
    im_clipboard_free(got_txt);

    /* Stage 1: prep failure before EmptyClipboard preserves prior clipboard */
    CHECK(im_clipboard_set_text(&win2, "prior-intact", 12), "seed prior-intact");
    im_win_clipboard_test_fail_stage(1);
    CHECK(!im_clipboard_set_private_with_text(&win2, "ImpossibleSDK.PrivateTest", priv_payload, 5, "new", 3),
          "stage 1 prep fail returns false");
    CHECK(im_clipboard_get_text(&win2, &got_txt, &got_txt_len) && str_eq(got_txt, "prior-intact"),
          "prior clipboard survives prep failure");
    im_clipboard_free(got_txt);

    /* Stage 2: 1st SetClipboardData fails -> IM_CLIPBOARD_ERR_SYSTEM */
    im_win_clipboard_test_fail_stage(2);
    CHECK(!im_clipboard_set_private_with_text(&win2, "ImpossibleSDK.PrivateTest", priv_payload, 5, "new", 3) &&
          im_clipboard_last_error() == IM_CLIPBOARD_ERR_SYSTEM,
          "stage 2 first SetClipboardData fail reports SYSTEM");

    /* Stage 3: 2nd SetClipboardData fails -> IM_CLIPBOARD_ERR_PARTIAL, private published, text absent */
    im_win_clipboard_test_fail_stage(3);
    CHECK(!im_clipboard_set_private_with_text(&win2, "ImpossibleSDK.PrivateTest", priv_payload, 5, "new", 3) &&
          im_clipboard_last_error() == IM_CLIPBOARD_ERR_PARTIAL,
          "stage 3 second SetClipboardData fail reports PARTIAL");
    CHECK(im_clipboard_get_private(&win2, "ImpossibleSDK.PrivateTest", &got_priv, &got_priv_len),
          "partial publication preserved private format");
    im_clipboard_free(got_priv);
    CHECK(!im_clipboard_get_text(&win2, &got_txt, &got_txt_len) && im_clipboard_last_error() == IM_CLIPBOARD_ERR_NO_DATA,
          "partial publication left text absent");

    CHECK(im_window_close(&win2), "close mix owner");
    write_str("test-clipboard live OK\n");
    return 0;
}

/* ---------- 3. Cross-process helper subcommands (CI only) ---------- */

static int parse_args(char **argv, int max_args) {
    /* Parse simple space-separated ASCII args from GetCommandLineW (paths are ASCII temp paths). */
    LPCWSTR cmd = GetCommandLineW();
    static char storage[4096];
    int spos = 0, argc = 0;
    while (*cmd && argc < max_args) {
        while (*cmd == L' ' || *cmd == L'\t') cmd++;
        if (!*cmd) break;
        bool quoted = (*cmd == L'"');
        if (quoted) cmd++;
        argv[argc++] = storage + spos;
        while (*cmd) {
            if (quoted && *cmd == L'"') { cmd++; break; }
            if (!quoted && (*cmd == L' ' || *cmd == L'\t')) break;
            if (spos + 1 < (int)sizeof(storage)) storage[spos++] = (char)(*cmd & 0x7Fu);
            cmd++;
        }
        if (spos < (int)sizeof(storage)) storage[spos++] = '\0';
    }
    return argc;
}

static bool read_all_file(const char *path, uint8_t **out_buf, size_t *out_len) {
    WCHAR wpath[512];
    size_t n = cstr_len(path);
    if (n >= 512) return false;
    for (size_t i = 0; i <= n; i++) wpath[i] = (WCHAR)(uint8_t)path[i];
    HANDLE f = CreateFileW(wpath, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz = {0};
    if (!GetFileSizeEx(f, &sz) || sz.QuadPart < 0 || (uint64_t)sz.QuadPart > IM_CLIP_MAX_BYTES) {
        CloseHandle(f);
        return false;
    }
    HANDLE heap = GetProcessHeap();
    size_t len = (size_t)sz.QuadPart;
    uint8_t *buf = (uint8_t *)HeapAlloc(heap, 0, len > 0 ? len : 1u);
    if (!buf) { CloseHandle(f); return false; }
    size_t got = 0;
    while (got < len) {
        DWORD chunk = (DWORD)((len - got) > (1u << 24) ? (1u << 24) : (len - got));
        DWORD rd = 0;
        if (!ReadFile(f, buf + got, chunk, &rd, NULL) || rd == 0) {
            HeapFree(heap, 0, buf);
            CloseHandle(f);
            return false;
        }
        got += rd;
    }
    CloseHandle(f);
    *out_buf = buf;
    *out_len = len;
    return true;
}

static bool write_all_file(const char *path, const uint8_t *buf, size_t len) {
    WCHAR wpath[512];
    size_t n = cstr_len(path);
    if (n >= 512) return false;
    for (size_t i = 0; i <= n; i++) wpath[i] = (WCHAR)(uint8_t)path[i];
    HANDLE f = CreateFileW(wpath, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return false;
    size_t put = 0;
    while (put < len) {
        DWORD chunk = (DWORD)((len - put) > (1u << 24) ? (1u << 24) : (len - put));
        DWORD wr = 0;
        if (!WriteFile(f, buf + put, chunk, &wr, NULL) || wr == 0) {
            CloseHandle(f);
            return false;
        }
        put += wr;
    }
    CloseHandle(f);
    return true;
}

static uint32_t parse_u32(const char *s) {
    uint32_t v = 0;
    while (s && *s >= '0' && *s <= '9') { v = v * 10u + (uint32_t)(*s - '0'); s++; }
    return v;
}

int im_main(void) {
    char *argv[16];
    int argc = parse_args(argv, 16);

    if (argc >= 2 && str_eq(argv[1], "--live-clipboard")) {
        return test_live_clipboard();
    }
    if (argc >= 3 && str_eq(argv[1], "--write-text-file")) {
        uint8_t *buf = NULL;
        size_t len = 0;
        if (!read_all_file(argv[2], &buf, &len)) return 10;
        im_host h = {0};
        im_win_host_init(&h, NULL);
        if (!im_win_host_add_clipboard(&h)) return 11;
        im_host_result r = im_host_clipboard_set_utf8(&h, (const char *)buf, len);
        HeapFree(GetProcessHeap(), 0, buf);
        return r == IM_HOST_OK ? 0 : 12;
    }
    if (argc >= 3 && str_eq(argv[1], "--read-text-file")) {
        im_host h = {0};
        im_win_host_init(&h, NULL);
        if (!im_win_host_add_clipboard(&h)) return 20;
        size_t need = 0;
        if (im_host_clipboard_get_utf8(&h, NULL, 0, &need) != IM_HOST_OK) return 21;
        HANDLE heap = GetProcessHeap();
        char *buf = (char *)HeapAlloc(heap, 0, need + 1u);
        if (!buf) return 22;
        size_t got = 0;
        im_host_result r = im_host_clipboard_get_utf8(&h, buf, need + 1u, &got);
        bool ok = (r == IM_HOST_OK && got == need && write_all_file(argv[2], (const uint8_t *)buf, got));
        HeapFree(heap, 0, buf);
        return ok ? 0 : 23;
    }
    if (argc >= 3 && str_eq(argv[1], "--write-files-from")) {
        uint8_t *raw = NULL;
        size_t len = 0;
        if (!read_all_file(argv[2], &raw, &len)) return 30;
        const char *paths[32];
        size_t n = 0;
        size_t start = 0;
        for (size_t i = 0; i <= len && n < 32; i++) {
            if (i == len || raw[i] == '\n') {
                size_t end = i;
                if (end > start && raw[end - 1] == '\r') end--;
                if (end > start) {
                    if (end < len) raw[end] = '\0';
                    /* Copy null-terminated slice */
                    char *p = (char *)HeapAlloc(GetProcessHeap(), 0, (end - start) + 1u);
                    for (size_t k = 0; k < end - start; k++) p[k] = (char)raw[start + k];
                    p[end - start] = '\0';
                    paths[n++] = p;
                }
                start = i + 1;
            }
        }
        bool ok = im_clipboard_set_files(NULL, paths, n);
        for (size_t i = 0; i < n; i++) HeapFree(GetProcessHeap(), 0, (void *)paths[i]);
        HeapFree(GetProcessHeap(), 0, raw);
        return ok ? 0 : 31;
    }
    if (argc >= 3 && str_eq(argv[1], "--read-files-to")) {
        im_clipboard_files files = {0};
        if (!im_clipboard_get_files(NULL, &files)) return 40;
        size_t total = 0;
        for (size_t i = 0; i < files.count; i++) total += cstr_len(files.paths[i]) + 1u;
        uint8_t *out = (uint8_t *)HeapAlloc(GetProcessHeap(), 0, total > 0 ? total : 1u);
        size_t pos = 0;
        for (size_t i = 0; i < files.count; i++) {
            size_t l = cstr_len(files.paths[i]);
            for (size_t k = 0; k < l; k++) out[pos++] = (uint8_t)files.paths[i][k];
            out[pos++] = '\n';
        }
        bool ok = write_all_file(argv[2], out, pos);
        HeapFree(GetProcessHeap(), 0, out);
        im_clipboard_files_free(&files);
        return ok ? 0 : 41;
    }
    if (argc >= 4 && str_eq(argv[1], "--hold-ms")) {
        uint32_t ms = parse_u32(argv[2]);
        im_window win = { .title = L"Hold", .width = 64, .height = 64, .paint = dummy_paint };
        if (!im_window_open(&win, false)) return 50;
        if (!OpenClipboard(win.state->native)) { im_window_close(&win); return 51; }
        write_all_file(argv[3], (const uint8_t *)"ready", 5);
        Sleep(ms);
        CloseClipboard();
        im_window_close(&win);
        return 0;
    }
    if (argc >= 3 && str_eq(argv[1], "--try-set-text")) {
        uint64_t t0 = now_ms();
        bool ok = im_clipboard_set_text(NULL, argv[2], cstr_len(argv[2]));
        uint64_t dt = now_ms() - t0;
        if (ok) {
            write_str("OK ");
            write_u64(dt);
            write_str("\n");
            return 0;
        }
        write_str("ERR ");
        write_str(im_clipboard_error_name(im_clipboard_last_error()));
        write_str(" ");
        write_u64(dt);
        write_str("\n");
        return 60;
    }

    /* Default: pure non-mutating tests (zero desktop clipboard access). */
    if (test_pure_text_and_10m_roundtrip() != 0) return 1;
    if (test_pure_40_bad_blocks_and_valid_dropfiles() != 0) return 2;
    if (test_pure_format_table_and_host_adapter() != 0) return 3;
    write_str("test-clipboard pure OK\n");
    return 0;
}
