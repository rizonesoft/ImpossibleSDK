/* Impossible UI: line, word, and grapheme breaking over parts/unicode with named WinUI adjustments
   and bounded-memory UTF-8 streaming. Portable: no OS calls, no floating point, no libc, no heap. */
#include "breaks.h"
#include "breaks_dictionary.h"
#include "text.h"

/* ---- Named WinUI/DirectWrite line-break adjustment helper ---- */

/* Apply named WinUI/DirectWrite line-break deviations at boundary (prev_cp -> cur_cp).
   Never removes a mandatory IM_BREAK_MUST from parts/unicode. */
static uint8_t apply_winui_line_diff(uint32_t prev_cp, uint32_t cur_cp, uint8_t uax_brk, uint32_t winui_flags) {
    if (uax_brk == IM_BREAK_MUST || winui_flags == IM_BREAK_WINUI_NONE) {
        return uax_brk;
    }
    /* IM_BREAK_WINUI_DIFF_BACKSLASH_BEFORE: Windows DirectWrite/LineServices allows breaking
       BEFORE ASCII '\\' in Windows paths (e.g. "Users\\Demo\\file" -> "Users\\Demo" / "\\file")
       instead of after '\\'. */
    if ((winui_flags & IM_BREAK_WINUI_DIFF_BACKSLASH_BEFORE) != 0u) {
        if (cur_cp == '\\' && prev_cp != '\\' && prev_cp != ' ' && prev_cp != '\t' &&
            prev_cp != '\r' && prev_cp != '\n') {
            return IM_BREAK_ALLOW;
        }
        if (prev_cp == '\\' && cur_cp != '\\' && cur_cp != ' ' && cur_cp != '\t' &&
            cur_cp != '\r' && cur_cp != '\n' && uax_brk == IM_BREAK_ALLOW) {
            return IM_BREAK_NONE;
        }
    }
    /* IM_BREAK_WINUI_DIFF_SLASH_BEFORE_DIGIT: Windows DirectWrite/LineServices inhibits breaking
       after '/' when followed by a digit (e.g. "example/2026/01/doc" breaks only at "/doc", not "/2026"). */
    if ((winui_flags & IM_BREAK_WINUI_DIFF_SLASH_BEFORE_DIGIT) != 0u) {
        if (prev_cp == '/' && im_unicode_general_category(cur_cp) == IM_GC_ND && uax_brk == IM_BREAK_ALLOW) {
            return IM_BREAK_NONE;
        }
    }
    return uax_brk;
}

bool im_breaks_grapheme(const uint32_t *cps, size_t len, uint8_t *breaks, size_t breaks_cap) {
    return im_unicode_grapheme_breaks(cps, len, breaks, breaks_cap) == IM_UNICODE_OK;
}

bool im_breaks_word(const uint32_t *cps, size_t len, uint8_t *breaks, size_t breaks_cap) {
    return im_unicode_word_breaks(cps, len, breaks, breaks_cap) == IM_UNICODE_OK;
}

bool im_breaks_line_with_flags(const uint32_t *cps, size_t len, uint32_t winui_flags,
                               uint8_t *breaks, size_t breaks_cap) {
    if (im_unicode_line_breaks(cps, len, breaks, breaks_cap) != IM_UNICODE_OK) {
        return false;
    }
    if (winui_flags != IM_BREAK_WINUI_NONE && len >= 2u) {
        for (size_t i = 1u; i < len; i++) {
            breaks[i] = apply_winui_line_diff(cps[i - 1u], cps[i], breaks[i], winui_flags);
        }
        const im_words_text text = {.cps = cps, .len = len};
        for (size_t i = 0u, end; i < len; i = end > i ? end : i + 1u) {
            end = im_words_run(&text, i);
            for (size_t word = i; word < end && (word = im_words_next(&text, i, word, end)) < end;) breaks[word] = IM_BREAK_ALLOW;
        }
    }
    return true;
}

bool im_breaks_line(const uint32_t *cps, size_t len, uint8_t *breaks, size_t breaks_cap) {
    return im_breaks_line_with_flags(cps, len, IM_BREAK_WINUI_ALL, breaks, breaks_cap);
}

/* ---- UTF-8 incomplete-sequence prefix helper ---- */

/* Return true if buf[0..n-1] (1 <= n <= 3) is a valid prefix of an incomplete multi-byte UTF-8 sequence. */
static bool is_incomplete_utf8_prefix(const uint8_t *buf, size_t n) {
    if (n == 0u || n >= 4u) return false;
    uint8_t b0 = buf[0];
    if (b0 >= 0xC2u && b0 <= 0xDFu) {
        return n < 2u;
    }
    if (b0 >= 0xE0u && b0 <= 0xEFu) {
        if (n == 1u) return true;
        uint8_t b1 = buf[1];
        if (b0 == 0xE0u && (b1 < 0xA0u || b1 > 0xBFu)) return false;
        if (b0 == 0xEDu && (b1 < 0x80u || b1 > 0x9Fu)) return false;
        if (b0 != 0xE0u && b0 != 0xEDu && (b1 < 0x80u || b1 > 0xBFu)) return false;
        return n < 3u;
    }
    if (b0 >= 0xF0u && b0 <= 0xF4u) {
        if (n == 1u) return true;
        uint8_t b1 = buf[1];
        if (b0 == 0xF0u && (b1 < 0x90u || b1 > 0xBFu)) return false;
        if (b0 == 0xF4u && (b1 < 0x80u || b1 > 0x8Fu)) return false;
        if (b0 != 0xF0u && b0 != 0xF4u && (b1 < 0x80u || b1 > 0xBFu)) return false;
        if (n == 2u) return true;
        uint8_t b2 = buf[2];
        if (b2 < 0x80u || b2 > 0xBFu) return false;
        return n < 4u;
    }
    return false;
}

/* ---- Bounded-memory streaming UTF-8 breaker ---- */

bool im_breaks_stream_init(im_breaks_stream *st, im_unicode_break_kind kind, uint32_t winui_flags) {
    if (!st) return false;
    uint8_t *p = (uint8_t *)st;
    for (size_t i = 0u; i < sizeof(*st); i++) p[i] = 0u;
    if (im_unicode_breaker_init(&st->unicode, kind) != IM_UNICODE_OK) {
        return false;
    }
    st->kind = kind;
    st->winui_flags = winui_flags;
    return true;
}

bool im_breaks_stream_feed(im_breaks_stream *st, const char *utf8, size_t len, bool is_end,
                           uint8_t *breaks, size_t breaks_cap,
                           size_t *out_bytes_consumed, size_t *out_breaks_written, bool *out_has_more) {
    if (!st || !out_bytes_consumed || !out_breaks_written || !out_has_more ||
        (len > 0u && !utf8) || !breaks || breaks_cap == 0u) {
        return false;
    }
    *out_bytes_consumed = 0u;
    *out_breaks_written = 0u;
    *out_has_more = false;

    size_t pos = 0u;
    size_t w = 0u;

    /* 1. Drain any pending deferred output from parts/unicode first. */
    if (st->unicode.drain_phase != 0u) {
        size_t dc = 0u, dw = 0u;
        bool more = false;
        if (im_unicode_breaker_feed_partial(&st->unicode, NULL, 0u, false,
                                            breaks + w, breaks_cap - w, &dc, &dw, &more) != IM_UNICODE_OK) {
            return false;
        }
        w += dw;
        if (st->unicode.drain_phase != 0u || w >= breaks_cap) {
            *out_bytes_consumed = 0u;
            *out_breaks_written = w;
            *out_has_more = (st->unicode.drain_phase != 0u) || (pos < len) || (st->utf8_len > 0u && is_end) ||
                            (is_end && !st->unicode.finished);
            return true;
        }
    }

    /* 2. Decode UTF-8 scalars one by one (carrying partial bytes across chunks) and feed boundedly. */
    while (w < breaks_cap && st->unicode.drain_phase == 0u) {
        uint32_t cp = 0u;
        bool have_cp = false;

        if (st->utf8_len > 0u) {
            /* Top up carry buffer from utf8[pos..len-1] up to 4 bytes. */
            while (st->utf8_len < 4u && pos < len) {
                st->utf8_buf[st->utf8_len++] = (uint8_t)utf8[pos++];
            }
            if (!is_end && is_incomplete_utf8_prefix(st->utf8_buf, st->utf8_len)) {
                break; /* Wait for more input bytes in the next chunk. */
            }
            size_t used = im_utf8_decode((const char *)st->utf8_buf, st->utf8_len, &cp);
            if (used > st->utf8_len) used = st->utf8_len;
            uint8_t rem = (uint8_t)(st->utf8_len - used);
            for (uint8_t k = 0u; k < rem; k++) {
                st->utf8_buf[k] = st->utf8_buf[used + k];
            }
            st->utf8_len = rem;
            have_cp = true;
        } else if (pos < len) {
            size_t avail = len - pos;
            if (!is_end && avail < 4u && is_incomplete_utf8_prefix((const uint8_t *)(utf8 + pos), avail)) {
                for (size_t k = 0u; k < avail; k++) {
                    st->utf8_buf[k] = (uint8_t)utf8[pos + k];
                }
                st->utf8_len = (uint8_t)avail;
                pos = len;
                break;
            }
            size_t used = im_utf8_decode(utf8 + pos, avail, &cp);
            if (used == 0u || used > avail) used = 1u;
            pos += used;
            have_cp = true;
        } else {
            break;
        }

        if (have_cp) {
            bool was_pending = (st->unicode.pending_kind != 0u);
            size_t dc = 0u, dw = 0u;
            bool more = false;
            if (im_unicode_breaker_feed_partial(&st->unicode, &cp, 1u, false,
                                                breaks + w, breaks_cap - w, &dc, &dw, &more) != IM_UNICODE_OK) {
                return false;
            }
            if (st->kind == IM_BREAK_KIND_LINE) {
                bool now_pending = (st->unicode.pending_kind != 0u);
                if (!was_pending && now_pending) {
                    /* cp entered deferred lookahead: remember its (prev_cp -> cp) pair for when it resolves. */
                    st->pend_prev_cp = st->prev_cp;
                    st->pend_cur_cp = cp;
                    st->has_pend_pair = st->has_prev_cp;
                } else if (was_pending && dw > 0u) {
                    /* Deferred lookahead resolved: breaks[w] is the pending boundary (pend_prev_cp -> pend_cur_cp). */
                    if (st->has_pend_pair) {
                        breaks[w] = apply_winui_line_diff(st->pend_prev_cp, st->pend_cur_cp, breaks[w], st->winui_flags);
                    }
                    if (now_pending) {
                        /* cp itself started a new deferred lookahead. */
                        st->pend_prev_cp = st->prev_cp;
                        st->pend_cur_cp = cp;
                        st->has_pend_pair = st->has_prev_cp;
                    } else {
                        st->has_pend_pair = false;
                        if (st->has_prev_cp) {
                            if (st->unicode.drain_phase != 0u && st->unicode.drain_has_tail) {
                                /* Tail decision for (prev_cp -> cp) is still buffered in drain_tail. */
                                st->unicode.drain_tail = apply_winui_line_diff(
                                    st->prev_cp, cp, st->unicode.drain_tail, st->winui_flags);
                            } else if (st->unicode.drain_phase == 0u && dw >= 2u) {
                                /* All bytes drained in this call: last byte is (prev_cp -> cp). */
                                breaks[w + dw - 1u] = apply_winui_line_diff(
                                    st->prev_cp, cp, breaks[w + dw - 1u], st->winui_flags);
                            }
                        }
                    }
                } else if (!was_pending && dw == 1u && st->has_prev_cp) {
                    breaks[w] = apply_winui_line_diff(st->prev_cp, cp, breaks[w], st->winui_flags);
                }
            }
            st->prev_cp = cp;
            st->has_prev_cp = true;
            w += dw;
        }
    }

    /* 3. Finalize at EOF once all input bytes and carry bytes have been consumed and drain is empty. */
    if (is_end && pos == len && st->utf8_len == 0u && st->unicode.drain_phase == 0u &&
        !st->unicode.finished && w < breaks_cap) {
        bool was_pending = (st->unicode.pending_kind != 0u);
        size_t dc = 0u, dw = 0u;
        bool more = false;
        if (im_unicode_breaker_feed_partial(&st->unicode, NULL, 0u, true,
                                            breaks + w, breaks_cap - w, &dc, &dw, &more) != IM_UNICODE_OK) {
            return false;
        }
        if (st->kind == IM_BREAK_KIND_LINE && was_pending && dw > 0u && st->has_pend_pair) {
            breaks[w] = apply_winui_line_diff(st->pend_prev_cp, st->pend_cur_cp, breaks[w], st->winui_flags);
            st->has_pend_pair = false;
        }
        w += dw;
    }

    *out_bytes_consumed = pos;
    *out_breaks_written = w;
    *out_has_more = (st->unicode.drain_phase != 0u) || (pos < len) ||
                    (is_end && (st->utf8_len > 0u || !st->unicode.finished));
    return true;
}

/* ---- Grapheme and WinUI word cursor navigation (zero heap allocation) ---- */

static bool is_horiz_space_cp(uint32_t cp) {
    if (cp == '\t' || cp == ' ') return true;
    return im_unicode_general_category(cp) == IM_GC_ZS;
}

static bool is_line_sep_cp(uint32_t cp) {
    uint32_t probe[2] = { cp, (uint32_t)'a' };
    uint8_t brk[3] = { 0, 0, 0 };
    return im_unicode_line_breaks(probe, 2u, brk, 3u) == IM_UNICODE_OK && brk[1] == IM_BREAK_MUST;
}

size_t im_breaks_next_grapheme(const char *utf8, size_t len, size_t byte_pos) {
    if (!utf8 || len == 0u) return 0u;
    if (byte_pos >= len) return len;

    im_unicode_breaker brk;
    im_unicode_breaker_init(&brk, IM_BREAK_KIND_GRAPHEME);
    size_t off = 0u;
    size_t idx = 0u;
    while (off < len) {
        uint32_t cp = 0u;
        size_t n = im_utf8_decode(utf8 + off, len - off, &cp);
        uint8_t b = 0u;
        size_t dc = 0u, dw = 0u;
        bool more = false;
        im_unicode_breaker_feed_partial(&brk, &cp, 1u, false, &b, 1u, &dc, &dw, &more);
        if (idx > 0u && dw == 1u && b != IM_BREAK_NONE && off > byte_pos) {
            return off;
        }
        off += n;
        idx++;
    }
    return len;
}

size_t im_breaks_prev_grapheme(const char *utf8, size_t len, size_t byte_pos) {
    if (!utf8 || len == 0u || byte_pos == 0u) return 0u;
    if (byte_pos > len) byte_pos = len;

    im_unicode_breaker brk;
    im_unicode_breaker_init(&brk, IM_BREAK_KIND_GRAPHEME);
    size_t off = 0u;
    size_t last_boundary = 0u;
    while (off < byte_pos) {
        uint32_t cp = 0u;
        size_t n = im_utf8_decode(utf8 + off, len - off, &cp);
        uint8_t b = 0u;
        size_t dc = 0u, dw = 0u;
        bool more = false;
        im_unicode_breaker_feed_partial(&brk, &cp, 1u, false, &b, 1u, &dc, &dw, &more);
        if (dw == 1u && b != IM_BREAK_NONE && off < byte_pos) {
            last_boundary = off;
        }
        off += n;
    }
    return last_boundary;
}

/* Named WinUI word-navigation difference (IM_BREAK_WINUI_DIFF_WORD_MID_PUNCT):
   WinUI RichEditBox / TextBox treats '.', ',' and '_' as standalone word stops
   (splitting "report.pdf", "1,234.56", "value_789", and "snake_case"), while
   keeping apostrophes joined in contractions like "don't". */
static bool is_winui_word_split_punct(uint32_t cp) {
    return cp == (uint32_t)'.' || cp == (uint32_t)',' || cp == (uint32_t)'_';
}

/* What a character is to Ctrl with an arrow: a space that belongs to the word before it, the end of a line, or part of a word. */
enum { NAV_SPACE = 0, NAV_LINE_END, NAV_WORD };

static int nav_class(uint32_t cp) {
    if (is_line_sep_cp(cp)) return NAV_LINE_END;
    /* A real TextBox stops at a tab and at the thin space, and goes over the other spaces. */
    if (cp == '\t' || cp == 0x2009u) return NAV_WORD;
    return is_horiz_space_cp(cp) ? NAV_SPACE : NAV_WORD;
}

static bool is_sign(uint32_t cp) {
    im_general_category gc = im_unicode_general_category(cp);
    return gc >= IM_GC_PC && gc <= IM_GC_SO;
}

static bool is_hangul(uint32_t cp) { return cp >= 0xAC00u && cp <= 0xD7A3u; }

/* Whether a word begins at cp, which stands after prev, when UAX #29 says `found`. A real TextBox parts "report.pdf", "1,234" and
   "snake_case", stops after each syllable of Hangul, and keeps signs that stand together: "...", "://", "?!". "$5" and "£3" are two
   words there and "€5" is one: Windows takes the signs of the currency block for no signs. */
static bool word_begins(uint32_t prev, uint32_t cp, uint8_t found) {
    if (is_sign(prev) && is_sign(cp)) return false;
    if (prev >= 0x20A0u && prev <= 0x20CFu && im_unicode_general_category(cp) == IM_GC_ND) return false;
    if (is_hangul(prev) && is_hangul(cp)) return true;
    return found != IM_BREAK_NONE || is_winui_word_split_punct(cp) || is_winui_word_split_punct(prev);
}

/* Where the search is, and what it found. */
typedef struct word_search {
    size_t pos, at;
    bool forward, done;
    uint8_t *starts; /* set: every place where a word begins, and no search */
} word_search;

static void word_at(word_search *s, const char *utf8, size_t len, size_t off, uint32_t cp) {
    int is = nav_class(cp);
    if (s->starts) {
        if (is != NAV_SPACE) s->starts[off] = 1u;
        if (is == NAV_LINE_END) {
            uint32_t end = 0u;
            size_t after = off + im_utf8_decode(utf8 + off, len - off, &end);
            if (end == '\r' && after < len && utf8[after] == '\n') after++;
            if (after < len) s->starts[after] = 1u;
        }
    } else if (s->forward) {
        if (off > s->pos && is != NAV_SPACE && !s->done) {
            s->at = off;
            s->done = true;
        }
    } else if (off >= s->pos) {
        s->done = true;
    } else if (is == NAV_WORD) {
        s->at = off;
    } else if (is == NAV_LINE_END) {
        uint32_t end = 0u;
        size_t after = off + im_utf8_decode(utf8 + off, len - off, &end);
        if (end == '\r' && after < len && utf8[after] == '\n') after++;
        s->at = after < s->pos ? after : off; /* the start of its line comes before the end of the line above */
    }
}

/* Go over the words from `from`, where a line begins. */
static void search_words(word_search *s, const char *utf8, size_t len, size_t from) {
    im_unicode_breaker brk;
    im_unicode_breaker_init(&brk, IM_BREAK_KIND_WORD);
    uint32_t prev = 0u, held = 0u, before_held = 0u; /* `held` waits for what comes after it, as the apostrophe in "it's" does */
    size_t held_at = 0u;
    const im_words_text text = {.utf8 = utf8, .len = len};
    size_t run = from, run_end = from, word = from; /* letters that a list of words parts, and where its next word begins */
    for (size_t off = from, n; off < len && !s->done; off += n) {
        uint32_t cp = 0u;
        n = im_utf8_decode(utf8 + off, len - off, &cp);
        const bool waited = brk.pending_kind != 0u;
        uint8_t out[8], first = IM_BREAK_NONE, last = IM_BREAK_NONE;
        size_t taken = 0u, wrote = 0u, all = 0u;
        bool more = false;
        im_unicode_breaker_feed_partial(&brk, &cp, 1u, false, out, sizeof out, &taken, &wrote, &more);
        for (;;) {
            if (wrote && !all) first = out[0];
            if (wrote) last = out[wrote - 1u];
            all += wrote;
            if (!more) break;
            im_unicode_breaker_feed_partial(&brk, NULL, 0u, false, out, sizeof out, &taken, &wrote, &more);
        }
        const bool waits = brk.pending_kind != 0u;
        const bool inside = off < run_end;
        const bool listed = inside && off == word;
        if (!inside && (run_end = im_words_run(&text, off)) > off) run = word = off;
        if (off < run_end && off == word) word = im_words_next(&text, run, word, run_end);
        if (waited && all && word_begins(before_held, held, first)) word_at(s, utf8, len, held_at, held);
        if (waits && (!waited || all)) {
            held = cp;
            held_at = off;
            before_held = prev;
        } else if (!waits && all && !s->done && (inside ? listed : word_begins(prev, cp, last))) {
            word_at(s, utf8, len, off, cp);
        }
        prev = cp;
    }
    if (!s->done && brk.pending_kind && word_begins(before_held, held, IM_BREAK_ALLOW)) word_at(s, utf8, len, held_at, held);
}

static size_t line_start(const char *utf8, size_t at) {
    while (at && utf8[at - 1u] != '\n' && utf8[at - 1u] != '\r') at--;
    return at;
}

size_t im_breaks_next_word(const char *utf8, size_t len, size_t byte_pos) {
    if (!utf8 || len == 0u) return 0u;
    if (byte_pos >= len) return len;
    uint32_t cp = 0u;
    size_t after = byte_pos + im_utf8_decode(utf8 + byte_pos, len - byte_pos, &cp);
    if (is_line_sep_cp(cp)) return cp == '\r' && after < len && utf8[after] == '\n' ? after + 1u : after;
    word_search s = {.pos = byte_pos, .at = len, .forward = true};
    search_words(&s, utf8, len, line_start(utf8, byte_pos));
    return s.at;
}

void im_breaks_word_starts(const char *utf8, size_t len, uint8_t *starts) {
    if (!utf8 || !starts || !len) return;
    for (size_t i = 0; i < len; i++) starts[i] = 0u;
    starts[0] = 1u;
    word_search s = {.starts = starts};
    search_words(&s, utf8, len, 0u);
}

size_t im_breaks_prev_word(const char *utf8, size_t len, size_t byte_pos) {
    if (!utf8 || len == 0u || byte_pos == 0u) return 0u;
    if (byte_pos > len) byte_pos = len;
    if (utf8[byte_pos - 1u] == '\n') return byte_pos - (byte_pos > 1u && utf8[byte_pos - 2u] == '\r' ? 2u : 1u);
    if (utf8[byte_pos - 1u] == '\r') return byte_pos - 1u;
    size_t from = line_start(utf8, byte_pos);
    word_search s = {.pos = byte_pos, .at = from};
    search_words(&s, utf8, len, from);
    return s.at;
}
