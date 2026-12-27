/* Impossible SDK: Windows UI Automation Text, Text2, and TextEdit pattern providers over ui/peer.h. Tier 1. */
#include "uia_internal.h"
#include "breaks.h"
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#ifndef UnderlineStyle_None
#define UnderlineStyle_None 0
#endif
#ifndef UnderlineStyle_Single
#define UnderlineStyle_Single 4
#endif
#ifndef UnderlineStyle_Wavy
#define UnderlineStyle_Wavy 11
#endif
#ifndef AnnotationType_SpellingError
#define AnnotationType_SpellingError 60001
#endif

#ifdef IM_UIA_TEST_HOOKS
static LONG g_text_held, g_text_kept, g_words_kept, g_text_reads, g_word_searches;

int32_t im_uia_test_text_held(void) { return (int32_t)(g_text_held - g_text_kept - g_words_kept); }
int32_t im_uia_test_text_all(void) { return (int32_t)g_text_held; }
int32_t im_uia_test_text_kept(void) { return (int32_t)g_text_kept; }
int32_t im_uia_test_text_reads(void) { return (int32_t)g_text_reads; }
int32_t im_uia_test_words_kept(void) { return (int32_t)g_words_kept; }
int32_t im_uia_test_word_searches(void) { return (int32_t)g_word_searches; }
#endif

static void *txt_alloc(size_t n) {
#ifdef IM_UIA_TEST_HOOKS
    if (im_uia_test_text_fails()) return NULL;
    InterlockedIncrement(&g_text_held);
#endif
    return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n ? n : 1u);
}

static void txt_free(void *p) {
#ifdef IM_UIA_TEST_HOOKS
    if (p) InterlockedDecrement(&g_text_held);
#endif
    if (p) HeapFree(GetProcessHeap(), 0, p);
}

static uint32_t argb_to_colorref(uint32_t argb) {
    uint32_t r = (argb >> 16) & 0xFFu;
    uint32_t g = (argb >> 8) & 0xFFu;
    uint32_t b = argb & 0xFFu;
    return r | (g << 8) | (b << 16);
}

/* --- Password & eligibility check (re-checked on EVERY UI-thread call) --- */
static HRESULT check_text_access(im_uia_bridge *b, im_uia_provider *prov, im_peer_info *out_info) {
    if (!b || !b->tree || !prov) return UIA_E_ELEMENTNOTAVAILABLE;
    im_peer_info info;
    im_peer_result r = im_peer_get_info(b->tree, prov->peer_id, &info);
    if (r != IM_PEER_OK) return im_uia_peer_result_to_hr(r);
    if ((info.pattern_mask & IM_PAT_TEXT) == 0u) return UIA_E_INVALIDOPERATION;
    if (((info.state_flags | info.effective_state_flags) & IM_PEER_STATE_PASSWORD) != 0u) {
        if (b->kept.peer == prov->peer_id) im_uia_forget_text(b);
        return E_ACCESSDENIED;
    }
    if (out_info) *out_info = info;
    return S_OK;
}

typedef struct question {
    im_uia_ui_op_fn fn;
    void *arg;
} question;

static HRESULT answer(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    const question *q = (const question *)raw;
    const uint32_t before = b->kept.turn;
    const HRESULT hr = q->fn(b, prov, q->arg);
    if (FAILED(hr) && b->kept.turn != before) im_uia_forget_text(b);
    return hr;
}

/* Every question of the text patterns goes this way to the thread of the window. One that fails leaves nothing behind of what it took,
   whichever of its steps was refused. */
static HRESULT ask(im_uia_provider *prov, im_uia_ui_op_fn fn, void *arg) {
    question q = {fn, arg};
    return im_uia_run_on_ui_thread(prov, answer, &q);
}

/* A text that is asked about: its letters, where its words begin once that was looked for, and the number of the text if it has one. */
typedef struct text_doc {
    char *s;
    uint8_t *starts;
    uint64_t version;
    uint32_t len;
    bool lasts; /* its control counts its changes, so that it can be used again */
} text_doc;

void im_uia_forget_text(im_uia_bridge *b) {
    if (!b->kept.text) return;
#ifdef IM_UIA_TEST_HOOKS
    InterlockedDecrement(&g_text_kept);
    if (b->kept.starts) InterlockedDecrement(&g_words_kept);
#endif
    txt_free(b->kept.text);
    txt_free(b->kept.starts);
    b->kept.text = NULL;
    b->kept.starts = NULL;
}

/* The whole text, with a NUL behind it, for give_back. The one that was read last is taken again when it is still the same: a reader goes on
   one word a call, and to read, or only to compare, the whole text each time would take the square of its length. */
static HRESULT load_document(im_uia_bridge *b, im_peer_id peer, text_doc *out) {
    *out = (text_doc){0};
    out->lasts = im_peer_text_get_version(b->tree, peer, &out->version) == IM_PEER_OK;
    if (out->lasts && b->kept.text && b->kept.peer == peer && b->kept.version == out->version) {
        /* Taken out while it is used: a program that is asked for its lines may change its text, and then it is not to be let go here. */
        out->s = b->kept.text;
        out->starts = b->kept.starts;
        out->len = b->kept.len;
        b->kept.text = NULL;
        b->kept.starts = NULL;
#ifdef IM_UIA_TEST_HOOKS
        InterlockedDecrement(&g_text_kept);
        if (out->starts) InterlockedDecrement(&g_words_kept);
#endif
        return S_OK;
    }
    size_t full_len = 0u;
    im_peer_result r = im_peer_text_get_document(b->tree, peer, NULL, 0u, &full_len);
    if (r != IM_PEER_OK) return im_uia_peer_result_to_hr(r);
    if (full_len > (size_t)UINT32_MAX - 1u) return E_OUTOFMEMORY;
    char *buf = (char *)txt_alloc(full_len + 1u);
    if (!buf) return E_OUTOFMEMORY;
    b->kept.turn++;
#ifdef IM_UIA_TEST_HOOKS
    InterlockedIncrement(&g_text_reads);
#endif
    if (full_len > 0u) {
        size_t got_len = 0u;
        r = im_peer_text_get_document(b->tree, peer, buf, full_len + 1u, &got_len);
        if (r != IM_PEER_OK) {
            txt_free(buf);
            return im_uia_peer_result_to_hr(r);
        }
        if (got_len < full_len) full_len = got_len;
    }
    buf[full_len] = '\0';
    out->s = buf;
    out->len = (uint32_t)full_len;
    return S_OK;
}

/* Lets go of a text, or keeps it for the next question. */
static void give_back(im_uia_bridge *b, im_peer_id peer, text_doc *d) {
    if (!d->lasts || !b->tree || !im_peer_is_alive(b->tree, peer)) {
        txt_free(d->starts);
        txt_free(d->s);
        return;
    }
    im_uia_forget_text(b);
    b->kept.peer = peer;
    b->kept.text = d->s;
    b->kept.starts = d->starts;
    b->kept.version = d->version;
    b->kept.len = d->len;
#ifdef IM_UIA_TEST_HOOKS
    InterlockedIncrement(&g_text_kept);
    if (d->starts) InterlockedIncrement(&g_words_kept);
#endif
}

/* Load all styled runs (returns NULL/0 cleanly if unsupported). */
static HRESULT load_runs(im_peer_tree *tree, im_peer_id peer, im_peer_text_run **out_runs, uint32_t *out_count) {
    *out_runs = NULL;
    *out_count = 0u;
    uint32_t count = 0u;
    im_peer_result r = im_peer_text_get_runs(tree, peer, NULL, 0u, &count);
    if (r == IM_PEER_ERR_UNSUPPORTED) return S_OK;
    if (r != IM_PEER_OK) return im_uia_peer_result_to_hr(r);
    if (count == 0u) return S_OK;
    im_peer_text_run *runs = (im_peer_text_run *)txt_alloc((size_t)count * sizeof(im_peer_text_run));
    if (!runs) return E_OUTOFMEMORY;
    uint32_t got = 0u;
    r = im_peer_text_get_runs(tree, peer, runs, count, &got);
    if (r != IM_PEER_OK) {
        txt_free(runs);
        return im_uia_peer_result_to_hr(r);
    }
    if (got == 0u) {
        txt_free(runs);
        return S_OK;
    }
    *out_runs = runs;
    *out_count = got < count ? got : count;
    return S_OK;
}

/* --- UTF-8 navigation helpers --- */
static bool is_utf8_cont(unsigned char c) { return (c & 0xC0u) == 0x80u; }

static uint32_t clamp_char_boundary(const char *s, uint32_t len, uint32_t pos) {
    if (pos >= len) return len;
    while (pos > 0u && is_utf8_cont((unsigned char)s[pos])) pos--;
    return pos;
}

/* Where a line or a run of the program ends: what ends within a character has all of it, and the next one begins behind it. */
static uint32_t whole_char_end(const char *s, uint32_t len, uint32_t pos) {
    if (pos >= len) return len;
    while (pos > 0u && pos < len && is_utf8_cont((unsigned char)s[pos])) pos++;
    return pos;
}

static uint32_t next_char(const char *s, uint32_t len, uint32_t pos) {
    pos = clamp_char_boundary(s, len, pos);
    if (pos >= len) return len;
    pos++;
    while (pos < len && is_utf8_cont((unsigned char)s[pos])) pos++;
    return pos;
}

static uint32_t prev_char(const char *s, uint32_t len, uint32_t pos) {
    pos = clamp_char_boundary(s, len, pos);
    if (pos == 0u) return 0u;
    pos--;
    while (pos > 0u && is_utf8_cont((unsigned char)s[pos])) pos--;
    return pos;
}

/* What a text is made of for the unit that is asked for: its runs, or the places where its words begin, which belong to the text. */
typedef struct text_units {
    im_peer_text_run *runs;
    const uint8_t *starts;
    uint32_t run_count;
} text_units;

static HRESULT load_units(im_uia_bridge *b, im_peer_id peer, text_doc *d, enum TextUnit unit, text_units *out) {
    *out = (text_units){0};
    if (unit == TextUnit_Format) return load_runs(b->tree, peer, &out->runs, &out->run_count);
    if (unit != TextUnit_Word) return S_OK;
    if (!d->starts) {
        /* All of them at once: to look each one up from the beginning of its line would take the square of a long line's length. */
        if (!(d->starts = (uint8_t *)txt_alloc((size_t)d->len + 1u))) return E_OUTOFMEMORY;
        b->kept.turn++;
#ifdef IM_UIA_TEST_HOOKS
        InterlockedIncrement(&g_word_searches);
#endif
        im_breaks_word_starts(d->s, d->len, d->starts);
        d->starts[0] = 1u;
    }
    out->starts = d->starts;
    return S_OK;
}

/* The word around a place, as WinUI gives it and as Ctrl with an arrow goes: with the spaces after it, and a line end by itself. The word
   breaks take each piece of a broken character by itself; here the pieces belong to what is before them, or a place would never leave them. */
static void enclosing_word(const uint8_t *starts, const char *s, uint32_t len, uint32_t pos, uint32_t *out_s, uint32_t *out_e) {
    pos = clamp_char_boundary(s, len, pos);
    if (pos == len) pos = prev_char(s, len, len);
    uint32_t from = pos, to = pos < len ? pos + 1u : len;
    while (from > 0u && (!starts[from] || is_utf8_cont((unsigned char)s[from]))) from--;
    while (to < len && (!starts[to] || is_utf8_cont((unsigned char)s[to]))) to++;
    *out_s = from;
    *out_e = to;
}

/* Behind the line end at pos, whichever of \r, \n and both together it is; pos itself when none stands there. */
static uint32_t after_line_end(const char *s, uint32_t len, uint32_t pos) {
    if (pos < len && s[pos] == '\r') return pos + (pos + 1u < len && s[pos + 1u] == '\n' ? 2u : 1u);
    return pos < len && s[pos] == '\n' ? pos + 1u : pos;
}

static void enclosing_paragraph(const char *s, uint32_t len, uint32_t pos, uint32_t *out_s, uint32_t *out_e) {
    pos = clamp_char_boundary(s, len, pos);
    if (pos == len && pos > 0u && s[pos - 1u] != '\n' && s[pos - 1u] != '\r') pos--;
    uint32_t st = pos;
    if (st > 0u && st < len && s[st] == '\n' && s[st - 1u] == '\r') st--;
    while (st > 0u && s[st - 1u] != '\n' && s[st - 1u] != '\r') st--;
    uint32_t en = pos;
    while (en < len && s[en] != '\n' && s[en] != '\r') en++;
    *out_s = st;
    *out_e = after_line_end(s, len, en);
}

static void enclosing_line(im_peer_tree *tree, im_peer_id peer, const char *s, uint32_t len, uint32_t pos,
                           uint32_t *out_s, uint32_t *out_e) {
    pos = clamp_char_boundary(s, len, pos);
    uint32_t ls = 0u, le = 0u;
    if (im_peer_text_get_line_range(tree, peer, pos, &ls, &le) == IM_PEER_OK && ls <= le && le <= len) {
        *out_s = whole_char_end(s, len, ls);
        *out_e = whole_char_end(s, len, le);
        return;
    }
    enclosing_paragraph(s, len, pos, out_s, out_e);
}

static void enclosing_format(const im_peer_text_run *runs, uint32_t run_count, const char *s, uint32_t len, uint32_t pos,
                             uint32_t *out_s, uint32_t *out_e) {
    for (uint32_t i = 0u; i < run_count; i++) {
        const uint32_t rs = whole_char_end(s, len, runs[i].start), re = whole_char_end(s, len, runs[i].end);
        if (pos >= rs && (pos < re || (pos == len && re == len && rs < re))) {
            *out_s = rs;
            *out_e = re;
            return;
        }
    }
    *out_s = 0u;
    *out_e = len;
}

static uint32_t step_unit_boundary(im_peer_tree *tree, im_peer_id peer, const char *s, uint32_t len,
                                   const text_units *units,
                                   uint32_t pos, enum TextUnit unit, bool forward, bool *moved) {
    *moved = false;
    pos = clamp_char_boundary(s, len, pos);
    if (forward) {
        if (pos >= len) return len;
        uint32_t next = pos;
        switch (unit) {
        case TextUnit_Character:
            next = next_char(s, len, pos);
            break;
        case TextUnit_Format: {
            uint32_t fs = 0u, fe = len;
            enclosing_format(units->runs, units->run_count, s, len, pos, &fs, &fe);
            next = fe > pos ? fe : len;
            break;
        }
        case TextUnit_Word: {
            uint32_t ws = 0u, we = 0u;
            enclosing_word(units->starts, s, len, pos, &ws, &we);
            next = we > pos ? we : next_char(s, len, pos);
            break;
        }
        case TextUnit_Line: {
            uint32_t ls = 0u, le = 0u;
            enclosing_line(tree, peer, s, len, pos, &ls, &le);
            next = le > pos ? le : len;
            break;
        }
        case TextUnit_Paragraph: {
            uint32_t ps = 0u, pe = 0u;
            enclosing_paragraph(s, len, pos, &ps, &pe);
            next = pe > pos ? pe : len;
            break;
        }
        case TextUnit_Page:
        case TextUnit_Document:
            next = len;
            break;
        }
        *moved = (next > pos);
        return next;
    } else {
        if (pos == 0u) return 0u;
        uint32_t prev = pos;
        switch (unit) {
        case TextUnit_Character:
            prev = prev_char(s, len, pos);
            break;
        case TextUnit_Format: {
            uint32_t p = prev_char(s, len, pos);
            uint32_t fs = 0u, fe = len;
            enclosing_format(units->runs, units->run_count, s, len, p, &fs, &fe);
            prev = fs < pos ? fs : 0u;
            break;
        }
        case TextUnit_Word: {
            uint32_t p = prev_char(s, len, pos);
            uint32_t ws = 0u, we = 0u;
            enclosing_word(units->starts, s, len, p, &ws, &we);
            prev = ws < pos ? ws : p;
            break;
        }
        case TextUnit_Line: {
            uint32_t p = prev_char(s, len, pos);
            uint32_t ls = 0u, le = 0u;
            enclosing_line(tree, peer, s, len, p, &ls, &le);
            prev = ls < pos ? ls : 0u;
            break;
        }
        case TextUnit_Paragraph: {
            uint32_t p = prev_char(s, len, pos);
            uint32_t ps = 0u, pe = 0u;
            enclosing_paragraph(s, len, p, &ps, &pe);
            prev = ps < pos ? ps : 0u;
            break;
        }
        case TextUnit_Page:
        case TextUnit_Document:
            prev = 0u;
            break;
        }
        *moved = (prev < pos);
        return prev;
    }
}

/* --- Reserved UIA attribute helper --- */
static HRESULT set_reserved_attr(const im_uia_api *api, bool mixed, VARIANT *out_val) {
    if (!api || !out_val) return E_POINTER;
    out_val->vt = VT_EMPTY;
    im_uia_reserved_val_fn fn = mixed ? api->reserved_mixed : api->reserved_not_supported;
    if (!fn) return E_NOTIMPL;
    IUnknown *unk = NULL;
    HRESULT hr = fn(&unk);
    if (FAILED(hr) || !unk) return FAILED(hr) ? hr : E_FAIL;
    out_val->vt = VT_UNKNOWN;
    out_val->punkVal = unk;
    return S_OK;
}

static bool str_eq_ascii(const char *a, const char *b) {
    if (!a || !b) return a == b;
    while (*a && *b && *a == *b) { a++; b++; }
    return *a == *b;
}

typedef struct im_uia_text_range {
    ITextRangeProvider iface;
    LONG refcount;
    im_uia_provider *prov;
    uint32_t start;
    uint32_t end;
} im_uia_text_range;

/* The places of a range in the text as it is now, at whole characters. A range holds places and no letters, and a question leaves it as
   it is: only what moves it writes into it, or what a client hears would depend on what was asked before. */
typedef struct text_span { uint32_t start, end; } text_span;

static HRESULT settled(im_uia_bridge *b, im_uia_provider *prov, const im_uia_text_range *r, text_span *out) {
    text_doc d;
    const HRESULT hr = load_document(b, prov->peer_id, &d);
    if (FAILED(hr)) return hr;
    const char *doc = d.s;
    const uint32_t len = d.len;
    out->start = clamp_char_boundary(doc, len, r->start);
    out->end = clamp_char_boundary(doc, len, r->end);
    if (out->end < out->start) out->end = out->start;
    give_back(b, prov->peer_id, &d);
    return S_OK;
}

static im_uia_text_range *rng_create(im_uia_provider *prov, uint32_t start, uint32_t end);
static const ITextRangeProviderVtbl g_text_range_vtbl;

static void link_dest_range(const im_peer_text_run *run, uint32_t doc_len, uint32_t *out_s, uint32_t *out_e) {
    uint32_t ds = run->link_target_start;
    uint32_t de = run->link_target_end;
    if (ds == 0u && de == 0u) {
        ds = run->start;
        de = run->end;
    }
    if (ds > doc_len) ds = doc_len;
    if (de > doc_len) de = doc_len;
    if (de < ds) de = ds;
    *out_s = ds;
    *out_e = de;
}

/* A client counts the size of letters in points, 72 to the inch. */
static double points_of(im_fixed size) { return im_uia_fixed_to_double(size) * 0.75; }

/* The way that lines are read, as a client counts it: FlowDirections_Default or FlowDirections_RightToLeft. */
static LONG flow_of(const im_peer_text_run *run) { return run->right_to_left ? 1 : 0; }

/* What no text of the kit has: a client hears "none" of it, as WinUI says, instead of "not known". */
static bool plain_attr(TEXTATTRIBUTEID attr_id, VARTYPE *type) {
    switch (attr_id) {
    case UIA_AnimationStyleAttributeId:
    case UIA_BulletStyleAttributeId:
    case UIA_CapStyleAttributeId:
    case UIA_OutlineStylesAttributeId:
    case UIA_StrikethroughStyleAttributeId: *type = VT_I4; return true;
    case UIA_IndentationFirstLineAttributeId:
    case UIA_IndentationLeadingAttributeId:
    case UIA_IndentationTrailingAttributeId: *type = VT_R8; return true;
    case UIA_IsHiddenAttributeId:
    case UIA_IsSubscriptAttributeId:
    case UIA_IsSuperscriptAttributeId: *type = VT_BOOL; return true;
    default: return false;
    }
}

static bool runs_same_attr(const im_peer_text_run *a, const im_peer_text_run *b, uint32_t doc_len, TEXTATTRIBUTEID attr_id) {
    switch (attr_id) {
    case UIA_FontNameAttributeId:
        return str_eq_ascii(a->font_name ? a->font_name : "", b->font_name ? b->font_name : "");
    case UIA_FontSizeAttributeId:
        return a->font_size == b->font_size;
    case UIA_FontWeightAttributeId:
        return a->font_weight == b->font_weight;
    case UIA_ForegroundColorAttributeId:
        return argb_to_colorref(a->foreground_argb) == argb_to_colorref(b->foreground_argb);
    case UIA_BackgroundColorAttributeId:
        return argb_to_colorref(a->background_argb) == argb_to_colorref(b->background_argb);
    case UIA_IsItalicAttributeId:
        return (a->is_italic != false) == (b->is_italic != false);
    case UIA_LinkAttributeId: {
        if ((a->is_link != false) != (b->is_link != false)) return false;
        if (!a->is_link) return true;
        uint32_t as = 0u, ae = 0u, bs = 0u, be = 0u;
        link_dest_range(a, doc_len, &as, &ae);
        link_dest_range(b, doc_len, &bs, &be);
        return as == bs && ae == be;
    }
    case UIA_UnderlineStyleAttributeId: {
        int ua = a->is_spelling_error ? UnderlineStyle_Wavy : (a->is_underline ? UnderlineStyle_Single : UnderlineStyle_None);
        int ub = b->is_spelling_error ? UnderlineStyle_Wavy : (b->is_underline ? UnderlineStyle_Single : UnderlineStyle_None);
        return ua == ub;
    }
    case UIA_AnnotationTypesAttributeId:
        return (a->is_spelling_error != false) == (b->is_spelling_error != false);
    case UIA_HorizontalTextAlignmentAttributeId:
        return a->alignment == b->alignment;
    case UIA_TextFlowDirectionsAttributeId:
        return a->right_to_left == b->right_to_left;
    default: {
        VARTYPE type;
        return plain_attr(attr_id, &type);
    }
    }
}

static HRESULT fill_run_attr(const im_uia_api *api, im_uia_provider *prov, uint32_t doc_len,
                             const im_peer_text_run *run, TEXTATTRIBUTEID attr_id, VARIANT *out_val) {
    out_val->vt = VT_EMPTY;
    switch (attr_id) {
    case UIA_FontNameAttributeId: {
        const char *fn = run->font_name ? run->font_name : "";
        BSTR b = im_uia_utf8_to_bstr(fn, im_uia_strlen(fn));
        if (!b) return E_OUTOFMEMORY;
        out_val->vt = VT_BSTR;
        out_val->bstrVal = b;
        return S_OK;
    }
    case UIA_FontSizeAttributeId:
        out_val->vt = VT_R8;
        out_val->dblVal = points_of(run->font_size);
        return S_OK;
    case UIA_FontWeightAttributeId:
        out_val->vt = VT_I4;
        out_val->lVal = (LONG)run->font_weight;
        return S_OK;
    case UIA_ForegroundColorAttributeId:
        out_val->vt = VT_I4;
        out_val->lVal = (LONG)argb_to_colorref(run->foreground_argb);
        return S_OK;
    case UIA_BackgroundColorAttributeId:
        out_val->vt = VT_I4;
        out_val->lVal = (LONG)argb_to_colorref(run->background_argb);
        return S_OK;
    case UIA_IsItalicAttributeId:
        out_val->vt = VT_BOOL;
        out_val->boolVal = run->is_italic ? VARIANT_TRUE : VARIANT_FALSE;
        return S_OK;
    case UIA_LinkAttributeId: {
        /* Per UIA spec, LinkAttributeId is VT_UNKNOWN containing destination ITextRangeProvider, or NULL. */
        if (!run->is_link) {
            out_val->vt = VT_UNKNOWN;
            out_val->punkVal = NULL;
            return S_OK;
        }
        uint32_t ds = 0u, de = 0u;
        link_dest_range(run, doc_len, &ds, &de);
        im_uia_text_range *lr = rng_create(prov, ds, de);
        if (!lr) return E_OUTOFMEMORY;
        out_val->vt = VT_UNKNOWN;
        out_val->punkVal = (IUnknown *)&lr->iface;
        return S_OK;
    }
    case UIA_UnderlineStyleAttributeId:
        out_val->vt = VT_I4;
        out_val->lVal = run->is_spelling_error ? UnderlineStyle_Wavy
                      : (run->is_underline ? UnderlineStyle_Single : UnderlineStyle_None);
        return S_OK;
    case UIA_AnnotationTypesAttributeId: {
        ULONG cnt = run->is_spelling_error ? 1u : 0u;
        SAFEARRAY *sa = api->sa_create_vec(VT_I4, 0, cnt);
        if (!sa) return E_OUTOFMEMORY;
        if (cnt > 0u) {
            LONG idx = 0;
            LONG v = AnnotationType_SpellingError;
            if (FAILED(api->sa_put(sa, &idx, &v))) {
                api->sa_destroy(sa);
                return E_FAIL;
            }
        }
        out_val->vt = VT_I4 | VT_ARRAY;
        out_val->parray = sa;
        return S_OK;
    }
    case UIA_HorizontalTextAlignmentAttributeId:
        out_val->vt = VT_I4;
        out_val->lVal = (LONG)run->alignment;
        return S_OK;
    case UIA_TextFlowDirectionsAttributeId:
        out_val->vt = VT_I4;
        out_val->lVal = flow_of(run);
        return S_OK;
    default: {
        VARTYPE type;
        if (!plain_attr(attr_id, &type)) return set_reserved_attr(api, false, out_val);
        *out_val = (VARIANT){0};
        out_val->vt = type;
        return S_OK;
    }
    }
}

static bool attr_supported(TEXTATTRIBUTEID attr_id) {
    switch (attr_id) {
    case UIA_FontNameAttributeId:
    case UIA_FontSizeAttributeId:
    case UIA_FontWeightAttributeId:
    case UIA_ForegroundColorAttributeId:
    case UIA_BackgroundColorAttributeId:
    case UIA_IsItalicAttributeId:
    case UIA_LinkAttributeId:
    case UIA_UnderlineStyleAttributeId:
    case UIA_AnnotationTypesAttributeId:
    case UIA_IsReadOnlyAttributeId:
    case UIA_HorizontalTextAlignmentAttributeId:
    case UIA_TextFlowDirectionsAttributeId:
        return true;
    default: {
        VARTYPE type;
        return plain_attr(attr_id, &type);
    }
    }
}

static bool variant_matches_run(im_uia_provider *prov, uint32_t doc_len,
                                const im_peer_text_run *run, TEXTATTRIBUTEID attr_id, const VARIANT *val) {
    if (!run || !val) return false;
    switch (attr_id) {
    case UIA_FontNameAttributeId: {
        if (val->vt != VT_BSTR || !val->bstrVal) return false;
        size_t len = 0u;
        char *u8 = im_uia_bstr_to_utf8(val->bstrVal, &len);
        if (!u8) return false;
        bool eq = str_eq_ascii(run->font_name ? run->font_name : "", u8);
        HeapFree(GetProcessHeap(), 0, u8);
        return eq;
    }
    case UIA_FontSizeAttributeId:
        return val->vt == VT_R8 && points_of(run->font_size) == val->dblVal;
    case UIA_FontWeightAttributeId:
        return val->vt == VT_I4 && (LONG)run->font_weight == val->lVal;
    case UIA_ForegroundColorAttributeId:
        return val->vt == VT_I4 && (LONG)argb_to_colorref(run->foreground_argb) == val->lVal;
    case UIA_BackgroundColorAttributeId:
        return val->vt == VT_I4 && (LONG)argb_to_colorref(run->background_argb) == val->lVal;
    case UIA_IsItalicAttributeId:
        return val->vt == VT_BOOL && ((run->is_italic != false) == (val->boolVal != VARIANT_FALSE));
    case UIA_LinkAttributeId: {
        if (val->vt == VT_EMPTY || (val->vt == VT_UNKNOWN && !val->punkVal)) return !run->is_link;
        if (val->vt != VT_UNKNOWN || !val->punkVal || !run->is_link) return false;
        ITextRangeProvider *tr = (ITextRangeProvider *)val->punkVal;
        if (tr->lpVtbl != &g_text_range_vtbl) return false;
        im_uia_text_range *lr = (im_uia_text_range *)tr;
        uint32_t ds = 0u, de = 0u;
        link_dest_range(run, doc_len, &ds, &de);
        return lr->prov == prov && lr->start == ds && lr->end == de;
    }
    case UIA_UnderlineStyleAttributeId: {
        LONG want = run->is_spelling_error ? UnderlineStyle_Wavy
                  : (run->is_underline ? UnderlineStyle_Single : UnderlineStyle_None);
        return val->vt == VT_I4 && want == val->lVal;
    }
    case UIA_AnnotationTypesAttributeId: {
        bool want_spell = (val->vt == VT_I4 && val->lVal == AnnotationType_SpellingError);
        return want_spell && run->is_spelling_error;
    }
    case UIA_HorizontalTextAlignmentAttributeId:
        return val->vt == VT_I4 && (LONG)run->alignment == val->lVal;
    case UIA_TextFlowDirectionsAttributeId:
        return val->vt == VT_I4 && flow_of(run) == val->lVal;
    default: {
        VARTYPE type;
        if (!plain_attr(attr_id, &type) || val->vt != type) return false;
        return type == VT_R8 ? val->dblVal == 0.0 : type == VT_BOOL ? val->boolVal == VARIANT_FALSE : val->lVal == 0;
    }
    }
}

/* --- ITextRangeProvider --- */
static HRESULT STDMETHODCALLTYPE rng_qi(ITextRangeProvider *self, REFIID riid, void **ppv) {
    if (!ppv) return E_POINTER;
    *ppv = NULL;
    if (!self || !riid) return E_INVALIDARG;
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_ITextRangeProvider)) {
        *ppv = self;
        self->lpVtbl->AddRef(self);
        return S_OK;
    }
    return E_NOINTERFACE;
}

static ULONG STDMETHODCALLTYPE rng_addref(ITextRangeProvider *self) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    return (ULONG)InterlockedIncrement(&r->refcount);
}

static ULONG STDMETHODCALLTYPE rng_release(ITextRangeProvider *self) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    ULONG n = (ULONG)InterlockedDecrement(&r->refcount);
    if (n == 0u) {
        if (r->prov) im_uia_prov_release(r->prov);
        txt_free(r);
    }
    return n;
}

typedef struct rng_clone_arg {
    im_uia_text_range *src;
    ITextRangeProvider **out;
} rng_clone_arg;

static HRESULT ui_rng_clone(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_clone_arg *a = (rng_clone_arg *)raw;
    text_span at;
    if (FAILED(hr = settled(b, prov, a->src, &at))) return hr;
    im_uia_text_range *c = rng_create(prov, at.start, at.end);
    if (!c) return E_OUTOFMEMORY;
    *(a->out) = &c->iface;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_clone(ITextRangeProvider *self, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_clone_arg arg = { r, out };
    return ask(r->prov, ui_rng_clone, &arg);
}

typedef struct rng_compare_arg {
    im_uia_text_range *a;
    im_uia_text_range *b;
    WINBOOL result;
} rng_compare_arg;

static HRESULT ui_rng_compare(im_uia_bridge *br, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(br, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_compare_arg *arg = (rng_compare_arg *)raw;
    if (arg->a->prov != arg->b->prov) return S_OK;
    text_span one, other;
    if (FAILED(hr = settled(br, prov, arg->a, &one)) || FAILED(hr = settled(br, prov, arg->b, &other))) return hr;
    arg->result = one.start == other.start && one.end == other.end ? TRUE : FALSE;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_compare(ITextRangeProvider *self, ITextRangeProvider *other, WINBOOL *out) {
    if (!out) return E_POINTER;
    *out = FALSE;
    if (!other || other->lpVtbl != &g_text_range_vtbl) return E_INVALIDARG;
    im_uia_text_range *a = (im_uia_text_range *)self;
    im_uia_text_range *b = (im_uia_text_range *)other;
    rng_compare_arg arg = { a, b, FALSE };
    HRESULT hr = ask(a->prov, ui_rng_compare, &arg);
    if (SUCCEEDED(hr)) *out = arg.result;
    return hr;
}

typedef struct rng_cmp_ep_arg {
    im_uia_text_range *a;
    im_uia_text_range *b;
    enum TextPatternRangeEndpoint ep_a;
    enum TextPatternRangeEndpoint ep_b;
    int result;
} rng_cmp_ep_arg;

static HRESULT ui_rng_cmp_ep(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_cmp_ep_arg *a = (rng_cmp_ep_arg *)raw;
    text_span one, other;
    if (FAILED(hr = settled(b, prov, a->a, &one)) || FAILED(hr = settled(b, prov, a->b, &other))) return hr;
    const uint32_t pa = a->ep_a == TextPatternRangeEndpoint_Start ? one.start : one.end;
    const uint32_t pb = a->ep_b == TextPatternRangeEndpoint_Start ? other.start : other.end;
    a->result = (pa < pb) ? -1 : (pa > pb ? 1 : 0);
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_compare_endpoints(ITextRangeProvider *self, enum TextPatternRangeEndpoint ep,
                                                       ITextRangeProvider *other, enum TextPatternRangeEndpoint other_ep,
                                                       int *out) {
    if (!out) return E_POINTER;
    *out = 0;
    if (!other || other->lpVtbl != &g_text_range_vtbl) return E_INVALIDARG;
    im_uia_text_range *a = (im_uia_text_range *)self;
    im_uia_text_range *b = (im_uia_text_range *)other;
    if (a->prov != b->prov) return E_INVALIDARG;
    rng_cmp_ep_arg arg = { a, b, ep, other_ep, 0 };
    HRESULT hr = ask(a->prov, ui_rng_cmp_ep, &arg);
    if (SUCCEEDED(hr)) *out = arg.result;
    return hr;
}

typedef struct rng_expand_arg {
    im_uia_text_range *r;
    enum TextUnit unit;
} rng_expand_arg;

static HRESULT ui_rng_expand(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_expand_arg *a = (rng_expand_arg *)raw;
    text_doc d;
    hr = load_document(b, prov->peer_id, &d);
    if (FAILED(hr)) return hr;
    const char *doc = d.s;
    const uint32_t len = d.len;
    uint32_t s = clamp_char_boundary(doc, len, a->r->start);
    uint32_t e = clamp_char_boundary(doc, len, a->r->end);
    if (e < s) e = s;
    uint32_t ns = s, ne = e;
    text_units units;
    hr = load_units(b, prov->peer_id, &d, a->unit, &units);
    if (FAILED(hr)) { give_back(b, prov->peer_id, &d); return hr; }
    switch (a->unit) {
    case TextUnit_Character:
        ns = s;
        ne = (e > s) ? next_char(doc, len, prev_char(doc, len, e)) : next_char(doc, len, s);
        break;
    case TextUnit_Format: {
        uint32_t dummy = 0u;
        enclosing_format(units.runs, units.run_count, doc, len, s, &ns, &dummy);
        uint32_t ep = (e > s) ? prev_char(doc, len, e) : s;
        enclosing_format(units.runs, units.run_count, doc, len, ep, &dummy, &ne);
        break;
    }
    case TextUnit_Word: {
        uint32_t dummy = 0u;
        enclosing_word(units.starts, doc, len, s, &ns, &dummy);
        uint32_t ep = (e > s) ? prev_char(doc, len, e) : s;
        enclosing_word(units.starts, doc, len, ep, &dummy, &ne);
        break;
    }
    case TextUnit_Line: {
        uint32_t dummy = 0u;
        enclosing_line(b->tree, prov->peer_id, doc, len, s, &ns, &dummy);
        uint32_t ep = (e > s) ? prev_char(doc, len, e) : s;
        enclosing_line(b->tree, prov->peer_id, doc, len, ep, &dummy, &ne);
        break;
    }
    case TextUnit_Paragraph: {
        uint32_t dummy = 0u;
        enclosing_paragraph(doc, len, s, &ns, &dummy);
        uint32_t ep = (e > s) ? prev_char(doc, len, e) : s;
        enclosing_paragraph(doc, len, ep, &dummy, &ne);
        break;
    }
    case TextUnit_Page:
    case TextUnit_Document:
        ns = 0u;
        ne = len;
        break;
    }
    txt_free(units.runs);
    give_back(b, prov->peer_id, &d);
    a->r->start = ns;
    a->r->end = ne;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_expand(ITextRangeProvider *self, enum TextUnit unit) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_expand_arg arg = { r, unit };
    return ask(r->prov, ui_rng_expand, &arg);
}

typedef struct rng_find_attr_arg {
    im_uia_text_range *r;
    TEXTATTRIBUTEID attr_id;
    VARIANT val;
    WINBOOL backward;
    ITextRangeProvider **out;
} rng_find_attr_arg;

static HRESULT ui_rng_find_attr(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    im_peer_info info;
    HRESULT hr = check_text_access(b, prov, &info);
    if (FAILED(hr)) return hr;
    rng_find_attr_arg *a = (rng_find_attr_arg *)raw;
    *(a->out) = NULL;
    text_span at;
    if (FAILED(hr = settled(b, prov, a->r, &at))) return hr;
    if (a->attr_id == UIA_IsReadOnlyAttributeId) {
        bool ro = (info.effective_state_flags & IM_PEER_STATE_READONLY) != 0u;
        if (a->val.vt == VT_BOOL && ((a->val.boolVal != VARIANT_FALSE) == ro)) {
            im_uia_text_range *nr = rng_create(prov, at.start, at.end);
            if (!nr) return E_OUTOFMEMORY;
            *(a->out) = &nr->iface;
        }
        return S_OK;
    }
    im_peer_text_run *runs = NULL;
    uint32_t rc = 0u;
    hr = load_runs(b->tree, prov->peer_id, &runs, &rc);
    if (FAILED(hr) || rc == 0u) return hr;
    size_t doc_len_sz = 0u;
    uint32_t doc_len = 0u;
    if (a->attr_id == UIA_LinkAttributeId &&
        im_peer_text_get_document(b->tree, prov->peer_id, NULL, 0u, &doc_len_sz) == IM_PEER_OK &&
        doc_len_sz <= (size_t)UINT32_MAX) {
        doc_len = (uint32_t)doc_len_sz;
    }
    for (uint32_t idx = 0u; idx < rc; idx++) {
        uint32_t i = a->backward ? (rc - 1u - idx) : idx;
        uint32_t rs = runs[i].start > at.start ? runs[i].start : at.start;
        uint32_t re = runs[i].end < at.end ? runs[i].end : at.end;
        if (rs >= re) continue;
        if (variant_matches_run(prov, doc_len, &runs[i], a->attr_id, &a->val)) {
            im_uia_text_range *nr = rng_create(prov, rs, re);
            txt_free(runs);
            if (!nr) return E_OUTOFMEMORY;
            *(a->out) = &nr->iface;
            return S_OK;
        }
    }
    txt_free(runs);
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_find_attr(ITextRangeProvider *self, TEXTATTRIBUTEID attr_id, VARIANT val,
                                               WINBOOL backward, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_find_attr_arg arg = { r, attr_id, val, backward, out };
    return ask(r->prov, ui_rng_find_attr, &arg);
}

static bool ascii_lower_eq(unsigned char a, unsigned char b) {
    if (a >= 'A' && a <= 'Z') a = (unsigned char)(a + ('a' - 'A'));
    if (b >= 'A' && b <= 'Z') b = (unsigned char)(b + ('a' - 'A'));
    return a == b;
}

typedef struct rng_find_text_arg {
    im_uia_text_range *r;
    const char *needle;
    uint32_t needle_len;
    WINBOOL backward;
    WINBOOL ignore_case;
    ITextRangeProvider **out;
} rng_find_text_arg;

static HRESULT ui_rng_find_text(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_find_text_arg *a = (rng_find_text_arg *)raw;
    *(a->out) = NULL;
    if (a->needle_len == 0u) return S_OK;
    text_doc d;
    hr = load_document(b, prov->peer_id, &d);
    if (FAILED(hr)) return hr;
    const char *doc = d.s;
    const uint32_t len = d.len;
    uint32_t s = clamp_char_boundary(doc, len, a->r->start);
    uint32_t e = clamp_char_boundary(doc, len, a->r->end);
    if (e < s || (uint32_t)(e - s) < a->needle_len) { give_back(b, prov->peer_id, &d); return S_OK; }
    uint32_t limit = e - a->needle_len;
    for (uint32_t step = 0u; step <= limit - s; step++) {
        uint32_t pos = a->backward ? (limit - step) : (s + step);
        bool match = true;
        for (uint32_t k = 0u; k < a->needle_len; k++) {
            unsigned char c1 = (unsigned char)doc[pos + k];
            unsigned char c2 = (unsigned char)a->needle[k];
            if (a->ignore_case ? !ascii_lower_eq(c1, c2) : (c1 != c2)) { match = false; break; }
        }
        if (match) {
            im_uia_text_range *nr = rng_create(prov, pos, pos + a->needle_len);
            give_back(b, prov->peer_id, &d);
            if (!nr) return E_OUTOFMEMORY;
            *(a->out) = &nr->iface;
            return S_OK;
        }
    }
    give_back(b, prov->peer_id, &d);
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_find_text(ITextRangeProvider *self, BSTR text, WINBOOL backward,
                                               WINBOOL ignore_case, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    if (!text) return E_INVALIDARG;
    size_t nlen = 0u;
    char *needle = im_uia_bstr_to_utf8(text, &nlen);
    if (!needle) return E_OUTOFMEMORY;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_find_text_arg arg = { r, needle, (uint32_t)nlen, backward, ignore_case, out };
    HRESULT hr = ask(r->prov, ui_rng_find_text, &arg);
    HeapFree(GetProcessHeap(), 0, needle);
    return hr;
}

typedef struct rng_get_attr_arg {
    im_uia_text_range *r;
    TEXTATTRIBUTEID attr_id;
    VARIANT *out_val;
} rng_get_attr_arg;

static HRESULT ui_rng_get_attr(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    im_peer_info info;
    HRESULT hr = check_text_access(b, prov, &info);
    if (FAILED(hr)) return hr;
    const im_uia_api *api = im_uia_get_api();
    rng_get_attr_arg *a = (rng_get_attr_arg *)raw;
    a->out_val->vt = VT_EMPTY;
    if (!attr_supported(a->attr_id)) {
        return set_reserved_attr(api, false, a->out_val);
    }
    if (a->attr_id == UIA_IsReadOnlyAttributeId) {
        a->out_val->vt = VT_BOOL;
        a->out_val->boolVal = (info.effective_state_flags & IM_PEER_STATE_READONLY) ? VARIANT_TRUE : VARIANT_FALSE;
        return S_OK;
    }
    text_span at;
    if (FAILED(hr = settled(b, prov, a->r, &at))) return hr;
    im_peer_text_run *runs = NULL;
    uint32_t rc = 0u;
    hr = load_runs(b->tree, prov->peer_id, &runs, &rc);
    if (FAILED(hr)) return hr;
    if (rc == 0u) {
        return set_reserved_attr(api, false, a->out_val);
    }
    size_t doc_len_sz = 0u;
    uint32_t doc_len = 0u;
    if (a->attr_id == UIA_LinkAttributeId) {
        im_peer_result dr = im_peer_text_get_document(b->tree, prov->peer_id, NULL, 0u, &doc_len_sz);
        if (dr != IM_PEER_OK) { txt_free(runs); return im_uia_peer_result_to_hr(dr); }
        if (doc_len_sz > (size_t)UINT32_MAX) { txt_free(runs); return E_OUTOFMEMORY; }
        doc_len = (uint32_t)doc_len_sz;
    }
    const im_peer_text_run *first = NULL;
    bool mixed = false;
    uint32_t s = at.start, e = at.end;
    for (uint32_t i = 0u; i < rc; i++) {
        bool overlaps = (s == e) ? (s >= runs[i].start && s < runs[i].end)
                                 : (runs[i].end > s && runs[i].start < e);
        if (!overlaps) continue;
        if (!first) {
            first = &runs[i];
        } else if (!runs_same_attr(first, &runs[i], doc_len, a->attr_id)) {
            mixed = true;
            break;
        }
    }
    if (!first && s == e) {
        for (uint32_t i = 0u; i < rc; i++) {
            if (s >= runs[i].start && s <= runs[i].end) { first = &runs[i]; break; }
        }
    }
    if (!first) {
        txt_free(runs);
        return set_reserved_attr(api, false, a->out_val);
    }
    if (mixed) {
        txt_free(runs);
        return set_reserved_attr(api, true, a->out_val);
    }
    hr = fill_run_attr(api, prov, doc_len, first, a->attr_id, a->out_val);
    txt_free(runs);
    return hr;
}

static HRESULT STDMETHODCALLTYPE rng_get_attr(ITextRangeProvider *self, TEXTATTRIBUTEID attr_id, VARIANT *out_val) {
    if (!out_val) return E_POINTER;
    out_val->vt = VT_EMPTY;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_get_attr_arg arg = { r, attr_id, out_val };
    return ask(r->prov, ui_rng_get_attr, &arg);
}

typedef struct rng_rects_arg {
    im_uia_text_range *r;
    SAFEARRAY **out;
} rng_rects_arg;

static double nearest(double v) { return (double)(LONG)(v < 0.0 ? v - 0.5 : v + 0.5); }

/* A client's frame around text lies on whole pixels, each edge on the nearest one, as WinUI gives it: UI Automation itself would cut the fractions off. */
static void whole_pixels(struct UiaRect *r) {
    const double left = nearest(r->left), top = nearest(r->top);
    r->width = nearest(r->left + r->width) - left;
    r->height = nearest(r->top + r->height) - top;
    r->left = left;
    r->top = top;
}

static HRESULT ui_rng_get_rects(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    im_peer_info info;
    HRESULT hr = check_text_access(b, prov, &info);
    if (FAILED(hr)) return hr;
    const im_uia_api *api = im_uia_get_api();
    rng_rects_arg *a = (rng_rects_arg *)raw;
    text_span at;
    if (FAILED(hr = settled(b, prov, a->r, &at))) return hr;
    uint32_t cnt = 0u;
    im_rect stack_rc[16];
    im_rect *rects = stack_rc;
    im_peer_result pr = im_peer_text_get_bounding_rects(b->tree, prov->peer_id, at.start, at.end, NULL, 0u, &cnt);
    if (pr == IM_PEER_ERR_UNSUPPORTED) {
        stack_rc[0] = info.bounds;
        cnt = 1u;
    } else if (pr != IM_PEER_OK) {
        return im_uia_peer_result_to_hr(pr);
    } else if (cnt > 0u) {
        if (cnt > 16u) {
            rects = (im_rect *)txt_alloc((size_t)cnt * sizeof(im_rect));
            if (!rects) return E_OUTOFMEMORY;
        }
        uint32_t got = 0u;
        pr = im_peer_text_get_bounding_rects(b->tree, prov->peer_id, at.start, at.end, rects, cnt, &got);
        if (pr != IM_PEER_OK) {
            if (rects != stack_rc) txt_free(rects);
            return im_uia_peer_result_to_hr(pr);
        }
        if (got < cnt) cnt = got;
    }
    SAFEARRAY *sa = api->sa_create_vec(VT_R8, 0, cnt * 4u);
    if (!sa) {
        if (rects != stack_rc) txt_free(rects);
        return E_OUTOFMEMORY;
    }
    for (uint32_t i = 0u; i < cnt; i++) {
        struct UiaRect ur;
        im_uia_dip_rect_to_screen(b, rects[i], &ur);
        whole_pixels(&ur);
        double vals[4] = { ur.left, ur.top, ur.width, ur.height };
        for (int k = 0; k < 4; k++) {
            LONG idx = (LONG)(i * 4u + (uint32_t)k);
            if (FAILED(api->sa_put(sa, &idx, &vals[k]))) {
                api->sa_destroy(sa);
                if (rects != stack_rc) txt_free(rects);
                return E_FAIL;
            }
        }
    }
    if (rects != stack_rc) txt_free(rects);
    *(a->out) = sa;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_get_rects(ITextRangeProvider *self, SAFEARRAY **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_rects_arg arg = { r, out };
    return ask(r->prov, ui_rng_get_rects, &arg);
}

static HRESULT ui_rng_get_enclosing(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    im_uia_prov_addref(prov);
    *(IRawElementProviderSimple **)raw = &prov->simple;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_get_enclosing(ITextRangeProvider *self, IRawElementProviderSimple **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    im_uia_text_range *r = (im_uia_text_range *)self;
    if (!r->prov) return UIA_E_ELEMENTNOTAVAILABLE;
    return ask(r->prov, ui_rng_get_enclosing, out);
}

typedef struct rng_get_text_arg {
    im_uia_text_range *r;
    int max_len;
    BSTR *out;
} rng_get_text_arg;

static HRESULT ui_rng_get_text(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_get_text_arg *a = (rng_get_text_arg *)raw;
    text_doc d;
    hr = load_document(b, prov->peer_id, &d);
    if (FAILED(hr)) return hr;
    const char *doc = d.s;
    const uint32_t len = d.len;
    uint32_t s = clamp_char_boundary(doc, len, a->r->start);
    uint32_t e = clamp_char_boundary(doc, len, a->r->end);
    if (e < s) e = s;
    BSTR full = im_uia_utf8_to_bstr(doc + s, (size_t)(e - s));
    give_back(b, prov->peer_id, &d);
    if (!full) return E_OUTOFMEMORY;
    if (a->max_len >= 0) {
        size_t wlen = 0u;
        while (full[wlen] != 0) wlen++;
        if (wlen > (size_t)a->max_len) {
            const im_uia_api *api = im_uia_get_api();
            UINT keep = (UINT)a->max_len;
            if (keep && full[keep - 1u] >= 0xD800 && full[keep - 1u] <= 0xDBFF) keep--; /* no half of an emoji */
            BSTR trunc = api->sys_alloc_len(full, keep);
            api->sys_free(full);
            if (!trunc) return E_OUTOFMEMORY;
            full = trunc;
        }
    }
    *(a->out) = full;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_get_text(ITextRangeProvider *self, int max_len, BSTR *out) {
    if (!out) return E_POINTER;
    *out = NULL;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_get_text_arg arg = { r, max_len, out };
    return ask(r->prov, ui_rng_get_text, &arg);
}

typedef struct rng_move_arg {
    im_uia_text_range *r;
    enum TextUnit unit;
    int count;
    int moved;
} rng_move_arg;

static void enclosing_unit_span(im_peer_tree *tree, im_peer_id peer, const char *s, uint32_t len,
                                const text_units *units,
                                uint32_t pos, enum TextUnit unit, uint32_t *out_s, uint32_t *out_e) {
    pos = clamp_char_boundary(s, len, pos);
    if (len == 0u) { *out_s = 0u; *out_e = 0u; return; }
    if (pos == len) pos = prev_char(s, len, len);
    switch (unit) {
    case TextUnit_Character:
        *out_s = pos;
        *out_e = next_char(s, len, pos);
        break;
    case TextUnit_Format:
        enclosing_format(units->runs, units->run_count, s, len, pos, out_s, out_e);
        break;
    case TextUnit_Word:
        enclosing_word(units->starts, s, len, pos, out_s, out_e);
        break;
    case TextUnit_Line:
        enclosing_line(tree, peer, s, len, pos, out_s, out_e);
        break;
    case TextUnit_Paragraph:
        enclosing_paragraph(s, len, pos, out_s, out_e);
        break;
    case TextUnit_Page:
    case TextUnit_Document:
        *out_s = 0u;
        *out_e = len;
        break;
    }
}

static HRESULT ui_rng_move(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_move_arg *a = (rng_move_arg *)raw;
    a->moved = 0;
    if (a->count == 0) return S_OK;
    text_doc d;
    hr = load_document(b, prov->peer_id, &d);
    if (FAILED(hr)) return hr;
    const char *doc = d.s;
    const uint32_t len = d.len;
    if (len == 0u) { give_back(b, prov->peer_id, &d); return S_OK; }
    text_units units;
    hr = load_units(b, prov->peer_id, &d, a->unit, &units);
    if (FAILED(hr)) { give_back(b, prov->peer_id, &d); return hr; }
    bool forward = a->count > 0;
    uint32_t steps = forward ? (uint32_t)a->count : (uint32_t)(-(int64_t)a->count);
    uint32_t orig_s = clamp_char_boundary(doc, len, a->r->start);
    uint32_t orig_e = clamp_char_boundary(doc, len, a->r->end);
    if (orig_e < orig_s) orig_e = orig_s;
    bool is_empty = (orig_e == orig_s);
    int actual = 0;

    if (is_empty) {
        uint32_t cur = orig_s;
        for (uint32_t i = 0u; i < steps; i++) {
            bool did = false;
            cur = step_unit_boundary(b->tree, prov->peer_id, doc, len, &units, cur, a->unit, forward, &did);
            if (!did) break;
            actual++;
        }
        if (actual > 0) {
            a->r->start = cur;
            a->r->end = cur;
        }
    } else {
        uint32_t cs = orig_s, ce = orig_e;
        enclosing_unit_span(b->tree, prov->peer_id, doc, len, &units, orig_s, a->unit, &cs, &ce);
        if (forward) {
            for (uint32_t i = 0u; i < steps; i++) {
                if (ce >= len) break;
                uint32_t ns = ce, ne = ce;
                enclosing_unit_span(b->tree, prov->peer_id, doc, len, &units, ce, a->unit, &ns, &ne);
                if (ns >= len || ne <= ce) break;
                cs = ns;
                ce = ne;
                actual++;
            }
        } else {
            for (uint32_t i = 0u; i < steps; i++) {
                if (cs == 0u) break;
                uint32_t p = prev_char(doc, len, cs);
                uint32_t ns = 0u, ne = 0u;
                enclosing_unit_span(b->tree, prov->peer_id, doc, len, &units, p, a->unit, &ns, &ne);
                if (ns >= cs) break;
                cs = ns;
                ce = ne;
                actual++;
            }
        }
        if (actual > 0) {
            a->r->start = cs;
            a->r->end = ce;
        }
    }
    txt_free(units.runs);
    give_back(b, prov->peer_id, &d);
    a->moved = forward ? actual : -actual;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_move(ITextRangeProvider *self, enum TextUnit unit, int count, int *out) {
    if (!out) return E_POINTER;
    *out = 0;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_move_arg arg = { r, unit, count, 0 };
    HRESULT hr = ask(r->prov, ui_rng_move, &arg);
    if (SUCCEEDED(hr)) *out = arg.moved;
    return hr;
}

typedef struct rng_move_ep_arg {
    im_uia_text_range *r;
    enum TextPatternRangeEndpoint ep;
    enum TextUnit unit;
    int count;
    int moved;
} rng_move_ep_arg;

static HRESULT ui_rng_move_ep(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_move_ep_arg *a = (rng_move_ep_arg *)raw;
    a->moved = 0;
    if (a->count == 0) return S_OK;
    text_doc d;
    hr = load_document(b, prov->peer_id, &d);
    if (FAILED(hr)) return hr;
    const char *doc = d.s;
    const uint32_t len = d.len;
    text_units units;
    hr = load_units(b, prov->peer_id, &d, a->unit, &units);
    if (FAILED(hr)) { give_back(b, prov->peer_id, &d); return hr; }
    bool forward = a->count > 0;
    uint32_t steps = forward ? (uint32_t)a->count : (uint32_t)(-(int64_t)a->count);
    text_span at = {clamp_char_boundary(doc, len, a->r->start), clamp_char_boundary(doc, len, a->r->end)};
    if (at.end < at.start) at.end = at.start;
    uint32_t cur = a->ep == TextPatternRangeEndpoint_Start ? at.start : at.end;
    int actual = 0;
    for (uint32_t i = 0u; i < steps; i++) {
        bool did = false;
        cur = step_unit_boundary(b->tree, prov->peer_id, doc, len, &units, cur, a->unit, forward, &did);
        if (!did) break;
        actual++;
    }
    if (actual) {
        const bool start = a->ep == TextPatternRangeEndpoint_Start;
        a->r->start = start || at.start > cur ? cur : at.start;
        a->r->end = start && at.end > cur ? at.end : cur;
    }
    txt_free(units.runs);
    give_back(b, prov->peer_id, &d);
    a->moved = forward ? actual : -actual;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_move_ep_by_unit(ITextRangeProvider *self, enum TextPatternRangeEndpoint ep,
                                                    enum TextUnit unit, int count, int *out) {
    if (!out) return E_POINTER;
    *out = 0;
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_move_ep_arg arg = { r, ep, unit, count, 0 };
    HRESULT hr = ask(r->prov, ui_rng_move_ep, &arg);
    if (SUCCEEDED(hr)) *out = arg.moved;
    return hr;
}

typedef struct rng_move_ep_range_arg {
    im_uia_text_range *a;
    im_uia_text_range *b;
    enum TextPatternRangeEndpoint ep;
    enum TextPatternRangeEndpoint other_ep;
} rng_move_ep_range_arg;

static HRESULT ui_rng_move_ep_by_range(im_uia_bridge *br, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(br, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_move_ep_range_arg *arg = (rng_move_ep_range_arg *)raw;
    text_span at, other;
    if (FAILED(hr = settled(br, prov, arg->a, &at)) || FAILED(hr = settled(br, prov, arg->b, &other))) return hr;
    const uint32_t target = arg->other_ep == TextPatternRangeEndpoint_Start ? other.start : other.end;
    arg->a->start = at.start;
    arg->a->end = at.end;
    if (arg->ep == TextPatternRangeEndpoint_Start) {
        arg->a->start = target;
        if (arg->a->end < target) arg->a->end = target;
    } else {
        arg->a->end = target;
        if (arg->a->start > target) arg->a->start = target;
    }
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_move_ep_by_range(ITextRangeProvider *self, enum TextPatternRangeEndpoint ep,
                                                     ITextRangeProvider *other, enum TextPatternRangeEndpoint other_ep) {
    if (!other || other->lpVtbl != &g_text_range_vtbl) return E_INVALIDARG;
    im_uia_text_range *a = (im_uia_text_range *)self;
    im_uia_text_range *b = (im_uia_text_range *)other;
    if (a->prov != b->prov) return E_INVALIDARG;
    rng_move_ep_range_arg arg = { a, b, ep, other_ep };
    return ask(a->prov, ui_rng_move_ep_by_range, &arg);
}

static HRESULT ui_rng_select(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    im_uia_text_range *r = (im_uia_text_range *)raw;
<<<<<<< HEAD
    return im_uia_acted(b, im_peer_text_set_selection(b->tree, prov->peer_id, r->start, r->end));
=======
    text_span at;
    if (FAILED(hr = settled(b, prov, r, &at))) return hr;
    return im_uia_peer_result_to_hr(im_peer_text_set_selection(b->tree, prov->peer_id, at.start, at.end));
>>>>>>> origin/main
}

static HRESULT STDMETHODCALLTYPE rng_select(ITextRangeProvider *self) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    return ask(r->prov, ui_rng_select, r);
}

static HRESULT ui_rng_unsupported_sel_op(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    (void)raw;
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    return UIA_E_INVALIDOPERATION;
}

static HRESULT STDMETHODCALLTYPE rng_add_to_sel(ITextRangeProvider *self) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    return ask(r->prov, ui_rng_unsupported_sel_op, NULL);
}

static HRESULT STDMETHODCALLTYPE rng_remove_from_sel(ITextRangeProvider *self) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    return ask(r->prov, ui_rng_unsupported_sel_op, NULL);
}

typedef struct rng_scroll_arg {
    im_uia_text_range *r;
    bool align_to_top;
} rng_scroll_arg;

static HRESULT ui_rng_scroll_into_view(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    rng_scroll_arg *a = (rng_scroll_arg *)raw;
    text_span at;
    if (FAILED(hr = settled(b, prov, a->r, &at))) return hr;
    im_peer_result pr = im_peer_text_scroll_into_view(b->tree, prov->peer_id, at.start, at.end, a->align_to_top);
    if (pr == IM_PEER_ERR_UNSUPPORTED) return S_OK;
    return im_uia_acted(b, pr);
}

static HRESULT STDMETHODCALLTYPE rng_scroll_into_view(ITextRangeProvider *self, WINBOOL align_to_top) {
    im_uia_text_range *r = (im_uia_text_range *)self;
    rng_scroll_arg arg = { r, align_to_top != FALSE };
    return ask(r->prov, ui_rng_scroll_into_view, &arg);
}

static HRESULT ui_rng_get_children(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    const im_uia_api *api = im_uia_get_api();
    if (!api || !api->ok) return UIA_E_ELEMENTNOTAVAILABLE;
    SAFEARRAY *sa = api->sa_create_vec(VT_UNKNOWN, 0, 0u);
    if (!sa) return E_OUTOFMEMORY;
    *(SAFEARRAY **)raw = sa;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE rng_get_children(ITextRangeProvider *self, SAFEARRAY **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    im_uia_text_range *r = (im_uia_text_range *)self;
    return ask(r->prov, ui_rng_get_children, out);
}

static const ITextRangeProviderVtbl g_text_range_vtbl = {
    rng_qi, rng_addref, rng_release,
    rng_clone, rng_compare, rng_compare_endpoints, rng_expand,
    rng_find_attr, rng_find_text, rng_get_attr, rng_get_rects,
    rng_get_enclosing, rng_get_text, rng_move, rng_move_ep_by_unit,
    rng_move_ep_by_range, rng_select, rng_add_to_sel, rng_remove_from_sel,
    rng_scroll_into_view, rng_get_children
};

static im_uia_text_range *rng_create(im_uia_provider *prov, uint32_t start, uint32_t end) {
    if (!prov) return NULL;
    im_uia_text_range *r = (im_uia_text_range *)txt_alloc(sizeof(im_uia_text_range));
    if (!r) return NULL;
    r->iface.lpVtbl = (ITextRangeProviderVtbl *)&g_text_range_vtbl;
    r->refcount = 1;
    im_uia_prov_addref(prov);
    r->prov = prov;
    r->start = start;
    r->end = end;
    return r;
}

static HRESULT wrap_single_range(im_uia_text_range *r, SAFEARRAY **out) {
    const im_uia_api *api = im_uia_get_api();
    if (!api || !api->ok) {
        rng_release(&r->iface);
        return UIA_E_ELEMENTNOTAVAILABLE;
    }
    SAFEARRAY *sa = api->sa_create_vec(VT_UNKNOWN, 0, 1u);
    if (!sa) {
        rng_release(&r->iface);
        return E_OUTOFMEMORY;
    }
    LONG idx = 0;
    HRESULT hr = api->sa_put(sa, &idx, (IUnknown *)&r->iface);
    rng_release(&r->iface); /* SAFEARRAY holds its own ref */
    if (FAILED(hr)) {
        api->sa_destroy(sa);
        return hr;
    }
    *out = sa;
    return S_OK;
}

/* --- ITextProvider2 --- */
static im_uia_provider *txt_to_prov(ITextProvider2 *self) {
    return (im_uia_provider *)((char *)self - offsetof(im_uia_provider, p_text));
}
static HRESULT STDMETHODCALLTYPE txt_qi(ITextProvider2 *self, REFIID riid, void **ppv) {
    return im_uia_prov_qi(txt_to_prov(self), riid, ppv);
}
static ULONG STDMETHODCALLTYPE txt_addref(ITextProvider2 *self) {
    return im_uia_prov_addref(txt_to_prov(self));
}
static ULONG STDMETHODCALLTYPE txt_release(ITextProvider2 *self) {
    return im_uia_prov_release(txt_to_prov(self));
}

typedef struct txt_sel_arg {
    SAFEARRAY **out;
} txt_sel_arg;

static HRESULT ui_txt_get_selection(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    uint32_t s = 0u, e = 0u;
    im_peer_result pr = im_peer_text_get_selection(b->tree, prov->peer_id, &s, &e);
    if (pr == IM_PEER_ERR_UNSUPPORTED) { s = 0u; e = 0u; }
    else if (pr != IM_PEER_OK) return im_uia_peer_result_to_hr(pr);
    if (e < s) e = s;
    im_uia_text_range *r = rng_create(prov, s, e);
    if (!r) return E_OUTOFMEMORY;
    return wrap_single_range(r, ((txt_sel_arg *)raw)->out);
}

static HRESULT STDMETHODCALLTYPE txt_get_selection(ITextProvider2 *self, SAFEARRAY **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    txt_sel_arg arg = { out };
    return ask(txt_to_prov(self), ui_txt_get_selection, &arg);
}

static HRESULT ui_txt_get_doc_range(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    size_t len = 0u;
    im_peer_result pr = im_peer_text_get_document(b->tree, prov->peer_id, NULL, 0u, &len);
    if (pr != IM_PEER_OK) return im_uia_peer_result_to_hr(pr);
    if (len > (size_t)UINT32_MAX) return E_OUTOFMEMORY;
    im_uia_text_range *r = rng_create(prov, 0u, (uint32_t)len);
    if (!r) return E_OUTOFMEMORY;
    *(ITextRangeProvider **)raw = &r->iface;
    return S_OK;
}

static HRESULT ui_txt_get_visible(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    size_t len = 0u;
    im_peer_result pr = im_peer_text_get_document(b->tree, prov->peer_id, NULL, 0u, &len);
    if (pr != IM_PEER_OK) return im_uia_peer_result_to_hr(pr);
    if (len > (size_t)UINT32_MAX) return E_OUTOFMEMORY;
    uint32_t doc_len = (uint32_t)len;
    uint32_t vs = 0u, ve = doc_len;
    pr = im_peer_text_get_visible_range(b->tree, prov->peer_id, &vs, &ve);
    if (pr == IM_PEER_OK) {
        if (vs > doc_len) vs = doc_len;
        if (ve > doc_len) ve = doc_len;
        if (ve < vs) ve = vs;
    } else if (pr != IM_PEER_ERR_UNSUPPORTED) {
        return im_uia_peer_result_to_hr(pr);
    }
    im_uia_text_range *r = rng_create(prov, vs, ve);
    if (!r) return E_OUTOFMEMORY;
    return wrap_single_range(r, (SAFEARRAY **)raw);
}

static HRESULT STDMETHODCALLTYPE txt_get_visible(ITextProvider2 *self, SAFEARRAY **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    return ask(txt_to_prov(self), ui_txt_get_visible, out);
}

static HRESULT ui_txt_range_from_child(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    (void)raw;
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    return E_INVALIDARG;
}

static HRESULT STDMETHODCALLTYPE txt_range_from_child(ITextProvider2 *self, IRawElementProviderSimple *child,
                                                      ITextRangeProvider **out) {
    (void)child;
    if (!out) return E_POINTER;
    *out = NULL;
    return ask(txt_to_prov(self), ui_txt_range_from_child, NULL);
}

typedef struct txt_point_arg {
    struct UiaPoint pt;
    ITextRangeProvider **out;
} txt_point_arg;

static HRESULT ui_txt_range_from_point(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    txt_point_arg *a = (txt_point_arg *)raw;
    im_fixed dx = 0, dy = 0;
    if (!im_uia_screen_to_dip(b, a->pt.x, a->pt.y, &dx, &dy)) return E_INVALIDARG;
    uint32_t off = 0u;
    im_peer_result pr = im_peer_text_offset_from_point(b->tree, prov->peer_id, dx, dy, &off);
    if (pr == IM_PEER_ERR_UNSUPPORTED) off = 0u;
    else if (pr != IM_PEER_OK) return im_uia_peer_result_to_hr(pr);
    im_uia_text_range *r = rng_create(prov, off, off);
    if (!r) return E_OUTOFMEMORY;
    *(a->out) = &r->iface;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE txt_range_from_point(ITextProvider2 *self, struct UiaPoint pt, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    txt_point_arg arg = { pt, out };
    return ask(txt_to_prov(self), ui_txt_range_from_point, &arg);
}

static HRESULT STDMETHODCALLTYPE txt_get_doc_range(ITextProvider2 *self, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    return ask(txt_to_prov(self), ui_txt_get_doc_range, out);
}

static HRESULT ui_txt_get_supported_sel(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    *(enum SupportedTextSelection *)raw = SupportedTextSelection_Single;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE txt_get_supported_sel(ITextProvider2 *self, enum SupportedTextSelection *out) {
    if (!out) return E_POINTER;
    *out = SupportedTextSelection_None;
    return ask(txt_to_prov(self), ui_txt_get_supported_sel, out);
}

static HRESULT ui_txt_range_from_annot(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    (void)raw;
    return check_text_access(b, prov, NULL);
}

static HRESULT STDMETHODCALLTYPE txt_range_from_annot(ITextProvider2 *self, IRawElementProviderSimple *annot,
                                                      ITextRangeProvider **out) {
    (void)annot;
    if (!out) return E_POINTER;
    *out = NULL;
    return ask(txt_to_prov(self), ui_txt_range_from_annot, NULL);
}

typedef struct txt_caret_arg {
    WINBOOL *is_active;
    ITextRangeProvider **out;
} txt_caret_arg;

static HRESULT ui_txt_get_caret(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    im_peer_info info;
    HRESULT hr = check_text_access(b, prov, &info);
    if (FAILED(hr)) return hr;
    txt_caret_arg *a = (txt_caret_arg *)raw;
    uint32_t off = 0u;
    bool active = false;
    im_peer_result pr = im_peer_text_get_caret(b->tree, prov->peer_id, &off, &active);
    if (pr == IM_PEER_ERR_UNSUPPORTED) {
        uint32_t s = 0u, e = 0u;
        if (im_peer_text_get_selection(b->tree, prov->peer_id, &s, &e) == IM_PEER_OK) off = e;
        active = (info.effective_state_flags & IM_PEER_STATE_FOCUSED) != 0u;
    } else if (pr != IM_PEER_OK) {
        return im_uia_peer_result_to_hr(pr);
    }
    im_uia_text_range *r = rng_create(prov, off, off);
    if (!r) return E_OUTOFMEMORY;
    *(a->is_active) = active ? TRUE : FALSE;
    *(a->out) = &r->iface;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE txt_get_caret(ITextProvider2 *self, WINBOOL *is_active, ITextRangeProvider **out) {
    if (!is_active || !out) return E_POINTER;
    *is_active = FALSE;
    *out = NULL;
    txt_caret_arg arg = { is_active, out };
    return ask(txt_to_prov(self), ui_txt_get_caret, &arg);
}

static const ITextProvider2Vtbl g_text_vtbl = {
    txt_qi, txt_addref, txt_release,
    txt_get_selection, txt_get_visible, txt_range_from_child, txt_range_from_point,
    txt_get_doc_range, txt_get_supported_sel,
    txt_range_from_annot, txt_get_caret
};

/* --- ITextEditProvider --- */
static im_uia_provider *tedit_to_prov(ITextEditProvider *self) {
    return (im_uia_provider *)((char *)self - offsetof(im_uia_provider, p_text_edit));
}
static HRESULT STDMETHODCALLTYPE tedit_qi(ITextEditProvider *self, REFIID riid, void **ppv) {
    return im_uia_prov_qi(tedit_to_prov(self), riid, ppv);
}
static ULONG STDMETHODCALLTYPE tedit_addref(ITextEditProvider *self) {
    return im_uia_prov_addref(tedit_to_prov(self));
}
static ULONG STDMETHODCALLTYPE tedit_release(ITextEditProvider *self) {
    return im_uia_prov_release(tedit_to_prov(self));
}
static HRESULT STDMETHODCALLTYPE tedit_get_selection(ITextEditProvider *self, SAFEARRAY **out) {
    return txt_get_selection(&tedit_to_prov(self)->p_text, out);
}
static HRESULT STDMETHODCALLTYPE tedit_get_visible(ITextEditProvider *self, SAFEARRAY **out) {
    return txt_get_visible(&tedit_to_prov(self)->p_text, out);
}
static HRESULT STDMETHODCALLTYPE tedit_range_from_child(ITextEditProvider *self, IRawElementProviderSimple *c, ITextRangeProvider **out) {
    return txt_range_from_child(&tedit_to_prov(self)->p_text, c, out);
}
static HRESULT STDMETHODCALLTYPE tedit_range_from_point(ITextEditProvider *self, struct UiaPoint pt, ITextRangeProvider **out) {
    return txt_range_from_point(&tedit_to_prov(self)->p_text, pt, out);
}
static HRESULT STDMETHODCALLTYPE tedit_get_doc_range(ITextEditProvider *self, ITextRangeProvider **out) {
    return txt_get_doc_range(&tedit_to_prov(self)->p_text, out);
}
static HRESULT STDMETHODCALLTYPE tedit_get_supported_sel(ITextEditProvider *self, enum SupportedTextSelection *out) {
    return txt_get_supported_sel(&tedit_to_prov(self)->p_text, out);
}
typedef struct tedit_comp_arg {
    bool want_target;
    ITextRangeProvider **out;
} tedit_comp_arg;

static HRESULT ui_tedit_get_comp(im_uia_bridge *b, im_uia_provider *prov, void *raw) {
    HRESULT hr = check_text_access(b, prov, NULL);
    if (FAILED(hr)) return hr;
    tedit_comp_arg *a = (tedit_comp_arg *)raw;
    *(a->out) = NULL;
    uint32_t cs = 0u, ce = 0u, ts = 0u, te = 0u;
    bool active = false;
    im_peer_result pr = im_peer_text_get_composition(b->tree, prov->peer_id, &cs, &ce, &ts, &te, &active);
    if (pr == IM_PEER_ERR_UNSUPPORTED || (pr == IM_PEER_OK && !active)) return S_OK;
    if (pr != IM_PEER_OK) return im_uia_peer_result_to_hr(pr);
    size_t doc_len = 0u;
    pr = im_peer_text_get_document(b->tree, prov->peer_id, NULL, 0u, &doc_len);
    if (pr != IM_PEER_OK) return im_uia_peer_result_to_hr(pr);
    if (doc_len > (size_t)UINT32_MAX) return E_OUTOFMEMORY;
    uint32_t rs = a->want_target ? ts : cs;
    uint32_t re = a->want_target ? te : ce;
    if (rs > re || re > (uint32_t)doc_len || (a->want_target && rs == re)) return S_OK; /* nothing of it is converted now */
    im_uia_text_range *r = rng_create(prov, rs, re);
    if (!r) return E_OUTOFMEMORY;
    *(a->out) = &r->iface;
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE tedit_get_active_comp(ITextEditProvider *self, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    tedit_comp_arg arg = { false, out };
    return ask(tedit_to_prov(self), ui_tedit_get_comp, &arg);
}
static HRESULT STDMETHODCALLTYPE tedit_get_conv_target(ITextEditProvider *self, ITextRangeProvider **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    tedit_comp_arg arg = { true, out };
    return ask(tedit_to_prov(self), ui_tedit_get_comp, &arg);
}

static const ITextEditProviderVtbl g_text_edit_vtbl = {
    tedit_qi, tedit_addref, tedit_release,
    tedit_get_selection, tedit_get_visible, tedit_range_from_child, tedit_range_from_point,
    tedit_get_doc_range, tedit_get_supported_sel,
    tedit_get_active_comp, tedit_get_conv_target
};

void im_uia_init_text_vtables(im_uia_provider *p) {
    p->p_text.lpVtbl      = (ITextProvider2Vtbl *)&g_text_vtbl;
    p->p_text_edit.lpVtbl = (ITextEditProviderVtbl *)&g_text_edit_vtbl;
}
