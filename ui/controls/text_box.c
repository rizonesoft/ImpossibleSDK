/* Impossible UI: WinUI's TextBox. Portable, see text_box.h. */
#include "text_box.h"
#include "../icon.h"
#include "../layer.h"
#include "../peer_internal.h"
#include "../text.h"
#include "../theme.h"
#include "unicode.h"

/* The longest piece of the text that the scroll view holds at once, in DIPs: a fixed-point number ends at 32767. */
#define PIECE ((im_fixed)(24576 * IM_ONE))

/* Windows' own times and distances: SM_CXDOUBLECLK is 4 pixels around the first click, GetDoubleClickTime 500 ms, a press that is
   held 500 ms, and a drag beyond the edge scrolls every 50 ms (DD_DEFSCROLLINTERVAL). */
#define CLICK_WAY ((im_fixed)(2 * IM_ONE))
#define CLICK_MS 500u
#define HOLD_MS 500u

/* What an arrow of a scroll bar moves by: this part of what is seen (ScrollBarController.h). */
#define BAR_ARROW 8

/* The tab stops of Windows' text service, whatever the font is: half an inch. */
#define TAB_WIDTH ((im_fixed)(48 * IM_ONE))
#define SCROLL_MS 50u
#define TOUCH_WAY ((im_fixed)(8 * IM_ONE))

/* RichEditGripperChild.cpp: c_rInternalDiameter, c_rPaddingDiameter, c_rPoleThickness, c_rStrokeThickness, c_rHitTargetWidthHeight. */
#define GRIP_RING ((im_fixed)(14 * IM_ONE))
#define GRIP_DISC ((im_fixed)(35 * IM_ONE / 2))
#define GRIP_LINE ((im_fixed)(2 * IM_ONE))
#define GRIP_HIT ((im_fixed)(72 * IM_ONE))

/* DensityStyles/Compact.xaml: TextControlThemeMinHeight and TextControlThemePadding. */
#define COMPACT_HEIGHT ((im_fixed)(24 * IM_ONE))
static const im_fixed COMPACT_PADDING[4] = {2 * IM_ONE, 2 * IM_ONE, 6 * IM_ONE, IM_ONE};

const char *im_template_text_box(void) {
    return IM_TEXT_BOX_TEMPLATE_KEY;
}

static im_fixed fit(int64_t v) { return v > INT32_MAX ? INT32_MAX : v < INT32_MIN + 1 ? INT32_MIN + 1 : (im_fixed)v; }
static im_fixed scaled(im_fixed v, im_fixed scale) { return fit(((int64_t)v * scale + IM_ONE / 2) >> 16); }
static int64_t whole(int64_t v) { return (v + IM_ONE / 2) & ~(int64_t)(IM_ONE - 1); }
static int64_t to_px(const im_text_box *tb, int64_t dip) { return (dip * tb->para_scale + IM_ONE / 2) >> 16; }
static int64_t to_dip(const im_text_box *tb, int64_t px) { return px * IM_ONE / tb->para_scale; }
static bool contains(im_rect r, im_fixed x, im_fixed y) { return x >= r.left && x < r.right && y >= r.top && y < r.bottom; }
static im_fixed away(im_fixed a, im_fixed b) { return a > b ? fit((int64_t)a - b) : fit((int64_t)b - a); }
static bool same_rect(im_rect a, im_rect b) { return a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom; }

static im_rect px_rect(im_rect r, im_fixed scale) {
    return (im_rect){fit(whole(scaled(r.left, scale))), fit(whole(scaled(r.top, scale))),
                     fit(whole(scaled(r.right, scale))), fit(whole(scaled(r.bottom, scale)))};
}

static size_t length(const char *s) {
    size_t n = 0;
    while (s && s[n]) n++;
    return n;
}

static void copy(char *to, const char *from, size_t n) {
    for (size_t i = 0; i < n; i++) to[i] = from[i];
}

static size_t utf8_of(uint32_t cp, char out[4]) {
    if (cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return 0;
    if (cp < 0x80u) {
        out[0] = (char)cp;
        return 1;
    }
    const size_t n = cp < 0x800u ? 2 : cp < 0x10000u ? 3 : 4;
    for (size_t i = n - 1; i; i--, cp >>= 6) out[i] = (char)(0x80u | (cp & 0x3Fu));
    out[0] = (char)((0xF0u << (4 - n)) | cp);
    return n;
}

static bool set_focus(im_text_box *tb, bool focused, uint32_t now_ms);
static bool keep_composition(im_text_box *tb, uint32_t now_ms);
static bool commit(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms);
static bool tell_peer(im_text_box *tb);
static void tell_host(im_text_box *tb);
static void tell_commands(im_text_box *tb, bool ask);
static void place_bars(im_text_box *tb, uint32_t now_ms);

static bool usable(const im_text_box *tb) {
    return tb->is_enabled && (!tb->node || im_engine_node_is_effectively_enabled(tb->node));
}

static bool has_peer(const im_text_box *tb) {
    return tb->peer_tree && tb->peer_id != IM_PEER_NONE && im_peer_is_alive(tb->peer_tree, tb->peer_id);
}

static im_palette own_palette(const im_text_box *tb) {
    im_palette palette = {.theme = IM_DARK};
    if (!im_engine_states_palette(&tb->sm, &palette) || (unsigned)palette.theme > IM_THEME_HIGH_CONTRAST) palette = (im_palette){.theme = IM_DARK};
    return palette;
}

static const im_fixed *padding(const im_text_box *tb, const im_palette *palette) {
    return tb->density ? COMPACT_PADDING : im_value(palette, IM_VALUE_TextControlThemePadding);
}

/* ---- The text as it is shown: with what an input method has not committed yet. ---- */

/* The byte of the shown text for one of the edited text. */
static uint32_t shown_at(const im_text_box *tb, uint32_t at) {
    if (!tb->composed_len || at <= tb->composed_at) return at;
    const uint32_t end = tb->composed_at + tb->composed_replaces;
    return at >= end ? at - tb->composed_replaces + tb->composed_len : tb->composed_at;
}

static im_caret_pos caret_pos(const im_text_box *tb) {
    if (tb->composed_len) return (im_caret_pos){tb->composed_at + tb->composed_caret, IM_CARET_LEADING};
    return (im_caret_pos){tb->edit.active, tb->affinity};
}

/* A TextBox shows each letter in the case that it is set to, also those that the program put there and that it still has as they were.
   What is typed comes in its case already, and a new setting leaves alone what stands there. */
static im_edit_casing shown_casing(const im_text_box *tb) {
    return tb->set_casing == tb->edit.casing ? tb->edit.casing : IM_EDIT_CASE_AS_TYPED;
}

static uint32_t shown_len(const im_text_box *tb) {
    return tb->edit.len - (tb->composed_len ? tb->composed_replaces : 0u) + tb->composed_len;
}

/* *owned tells whether it has to be freed, with one byte more than *len. NULL without memory. */
static char *shown_text(const im_text_box *tb, uint32_t *len, bool *owned) {
    const im_edit *e = &tb->edit;
    *owned = tb->composed_len > 0;
    *len = e->len;
    if (!*owned) return e->text;
    const uint32_t end = tb->composed_at + tb->composed_replaces;
    *len = shown_len(tb);
    char *all = tb->alloc.alloc(tb->alloc.ctx, (size_t)*len + 1u);
    if (!all) return NULL;
    copy(all, e->text, tb->composed_at);
    copy(all + tb->composed_at, tb->composed, tb->composed_len);
    copy(all + tb->composed_at + tb->composed_len, e->text + end, e->len - end);
    all[*len] = 0;
    return all;
}

static bool inside_character(const char *s, uint32_t len, uint32_t at) {
    return at < len && ((uint8_t)s[at] & 0xC0u) == 0x80u;
}

/* Bring the laid out text up to `now`, the lines that changed alone. */
static bool edit_para(im_text_box *tb, const char *now, uint32_t len) {
    const char *was = tb->para.text;
    const uint32_t old = tb->para.text_len, least = old < len ? old : len;
    uint32_t head = 0, tail = 0;
    while (head < least && was[head] == now[head]) head++;
    if (head == old && head == len) return true;
    while (head && (inside_character(was, old, head) || inside_character(now, len, head))) head--;
    while (tail < least - head && was[old - 1u - tail] == now[len - 1u - tail]) tail++;
    while (tail && (inside_character(was, old, old - tail) || inside_character(now, len, len - tail))) tail--;
    return im_paragraph_edit(&tb->para, head, old - tail, now + head, len - tail - head, NULL, 0u);
}

/* TextReadingOrder is DetectFromContent: whether a line is of a paragraph that reads from the right. */
static bool reads_from_right(const im_paragraph *p) {
    for (uint32_t i = 0; i < p->line_count; i++)
        if (p->lines[i].base_level & 1u) return true;
    return false;
}

/* Lay the text out for a width in pixels, each paragraph at the side where it begins. False without a font or memory: then nothing
   of it is current. */
static bool lay_text(im_text_box *tb, im_fixed width) {
    if (!tb->font || tb->para_scale <= 0) return false;
    if (width < IM_ONE) width = IM_ONE;
    const im_fixed size = scaled(scaled(tb->font_size, tb->text_scale), tb->para_scale);
    const im_bidi_base_dir base_dir = tb->flow_rtl ? IM_BIDI_BASE_AUTO_RTL : IM_BIDI_BASE_AUTO;
    const im_para_wrap wrap = tb->wrap ? IM_PARA_WRAP : IM_PARA_NO_WRAP;
    /* Right is the end of a line in the direction of the box, as everything else in it. */
    const im_para_align asked = tb->align == IM_TEXT_BOX_CENTER ? IM_PARA_ALIGN_CENTER : tb->align == IM_TEXT_BOX_JUSTIFY ? IM_PARA_ALIGN_JUSTIFY :
        tb->align == IM_TEXT_BOX_RIGHT ? tb->flow_rtl ? IM_PARA_ALIGN_LEFT : IM_PARA_ALIGN_RIGHT : tb->flow_rtl ? IM_PARA_ALIGN_START : IM_PARA_ALIGN_LEFT;
    const im_edit_casing casing = shown_casing(tb);
    const bool plain = tb->align == IM_TEXT_BOX_LEFT && !tb->flow_rtl;
    const bool fits = tb->para_valid && tb->para_font == tb->font && tb->para_fallback == tb->fallback && tb->para_align == tb->align && tb->para_casing == casing &&
                      tb->para_size == size && tb->para.style.base_dir == base_dir && tb->para.style.wrap == wrap &&
                      (tb->para_width == width || (plain && !tb->wrap && tb->para.style.align == IM_PARA_ALIGN_LEFT));
    if (fits && !tb->para_stale) return true;
    uint32_t len;
    bool owned, ok = false;
    char *text = shown_text(tb, &len, &owned);
    if (!text) {
        tb->para_stale = true; /* what is laid out is that of another width, size or text */
        return false;
    }
    if (fits) ok = edit_para(tb, text, len);
    /* Lines from the left all begin at 0, whatever the width, and an edit moves none of them: the others are laid out for it. */
    im_para_align align = asked;
    for (bool again = !fits || (ok && plain && tb->para.style.align == align && reads_from_right(&tb->para)); again;) {
        if (fits) align = IM_PARA_ALIGN_START;
        const im_para_run run = {.byte_end = len, .font = tb->font, .font_size = size, .kerning = true, .fallback = tb->fallback,
                                 .casing = casing == IM_EDIT_CASE_UPPER ? IM_PARA_CASE_UPPER : casing == IM_EDIT_CASE_LOWER ? IM_PARA_CASE_LOWER : IM_PARA_CASE_AS_IT_IS};
        const im_para_style style = {.max_width = tb->wrap ? width : 0, .min_width = width, .align = align, .wrap = wrap, .base_dir = base_dir,
                                     .default_tab_width = scaled(TAB_WIDTH, tb->para_scale)};
        im_paragraph next;
        ok = im_paragraph_build(&next, tb->alloc, text, len, &run, 1u, &style);
        if (ok) {
            if (tb->para_valid) im_paragraph_destroy(&tb->para);
            tb->para = next;
            tb->para_valid = true;
            tb->para_font = tb->font;
            tb->para_fallback = tb->fallback;
            tb->para_size = size;
            tb->para_width = width;
            tb->para_align = tb->align;
            tb->para_casing = casing;
        }
        again = ok && plain && align == IM_PARA_ALIGN_LEFT && reads_from_right(&tb->para);
        if (again) align = IM_PARA_ALIGN_START;
    }
    if (owned) tb->alloc.free(tb->alloc.ctx, text, (size_t)len + 1u);
    tb->para_stale = !ok;
    tb->para_both_ways = false;
    for (uint32_t i = 0u; ok && i < tb->para.line_count && !tb->para_both_ways; i++) {
        const im_para_line *line = &tb->para.lines[i];
        for (uint32_t g = 0u; g < line->glyph_count && !tb->para_both_ways; g++)
            tb->para_both_ways = (tb->para.glyphs[line->glyph_start + g].bidi_level ^ line->base_level) & 1u;
    }
    return ok;
}

static bool current(const im_text_box *tb) { return tb->para_valid && !tb->para_stale && tb->para_scale > 0; }

/* ---- Where it all stands. ---- */

/* Strings above and below the box are laid out on their own, over the whole width. */
static im_text_style label_style(const im_text_box *tb, im_fixed width, im_fixed scale, bool wraps, uint32_t argb) {
    return (im_text_style){.font = tb->font, .font_size = scaled(scaled(tb->font_size, tb->text_scale), scale),
        .max_width = wraps ? scaled(width, scale) : 0, .align = tb->flow_rtl ? IM_TEXT_ALIGN_RIGHT : IM_TEXT_ALIGN_LEFT,
        .wrap = wraps ? IM_TEXT_WRAP : IM_TEXT_NO_WRAP, .color = argb, .kerning = true, .base_dir = IM_BIDI_BASE_AUTO, .fallback = tb->fallback};
}

static im_fixed label_height(const im_text_box *tb, const char *s, im_fixed width, im_fixed scale) {
    if (!tb->font || !s || !s[0] || width <= 0) return 0;
    const im_text_style style = label_style(tb, width, scale, true, 0u);
    im_fixed w = 0, h = 0;
    if (!im_text_layout_measure(tb->alloc, s, length(s), &style, &w, &h)) return 0;
    return fit(whole(h + IM_ONE / 2 - 1) * IM_ONE / scale); /* whole pixels, so that the box begins at one */
}

/* The width of such a string in one line. */
static im_fixed label_width(const im_text_box *tb, const char *s, im_fixed scale) {
    if (!tb->font || !s || !s[0]) return 0;
    const im_text_style style = label_style(tb, 0, scale, false, 0u);
    im_fixed w = 0, h = 0;
    return im_text_layout_measure(tb->alloc, s, length(s), &style, &w, &h) ? fit((int64_t)w * IM_ONE / scale) : 0;
}

/* CTextBox::ShouldShowDeleteButton: with the focus, over one line of text that can be changed, and with room for it. */
static bool wants_clear(const im_text_box *tb) {
    return usable(tb) && tb->focused && tb->edit.len > 0 && !tb->edit.read_only && !tb->edit.many_lines && !tb->wrap &&
           tb->bounds.right - tb->bounds.left > 5 * (int64_t)tb->font_size;
}

/* The parts for the bounds, the text not among them. */
static void place_parts(im_text_box *tb, const im_palette *palette) {
    const im_rect b = tb->bounds;
    im_text_box_parts p = {.box = b};
    const im_fixed width = b.right - b.left, scale = tb->para_scale;
    const im_fixed over = label_height(tb, tb->header, width, scale), under = label_height(tb, tb->description, width, scale);
    if (over) {
        const im_fixed *margin = im_value(palette, IM_VALUE_TextBoxTopHeaderMargin);
        p.header = (im_rect){b.left, b.top + margin[1], b.right, b.top + margin[1] + over};
        p.box.top = p.header.bottom + margin[3];
    }
    if (under) {
        p.box.bottom = b.bottom - under;
        p.description = (im_rect){b.left, p.box.bottom, b.right, b.bottom};
    }
    if (p.box.bottom < p.box.top) p.box.bottom = p.box.top;
    p.content = p.box;
    if (tb->flow_rtl) p.content.left += tb->tail;
    else p.content.right -= tb->tail;
    if (tb->clear_visible) {
        /* TextBox_Partial.cpp, OnDeleteButtonSizeChanged: as wide as it is high. What is seen of it is smaller, see draw_clear. */
        const im_fixed high = p.box.bottom - p.box.top, side = high > tb->clear_least ? high : tb->clear_least;
        p.clear = p.content;
        if (tb->flow_rtl) p.content.left = p.clear.right = p.clear.left + side;
        else p.content.right = p.clear.left = p.clear.right - side;
    }
    const im_fixed *edge = im_value(palette, IM_VALUE_TextControlBorderThemeThickness);
    p.content = (im_rect){p.content.left + edge[0], p.content.top + edge[1], p.content.right - edge[2], p.content.bottom - edge[3]};
    tb->parts = p;
}

static void measure_text(im_text_box *tb) {
    tb->total[0] = tb->total[1] = 0;
    if (!current(tb)) return;
    int64_t far = 0;
    /* The right edge of a text that does not wrap is that of the longest line, or of the place where that is wider. */
    tb->right_edge = tb->wrap ? tb->para.effective_max_w : tb->flow_rtl || tb->para.style.align != IM_PARA_ALIGN_LEFT ? tb->para_width : 0;
    for (uint32_t i = 0; i < tb->para.line_count && !tb->wrap; i++) {
        const im_para_line *l = &tb->para.lines[i];
        if (l->x + l->width > tb->right_edge) tb->right_edge = l->x + l->width;
    }
    for (uint32_t i = 0; i < tb->para.line_count && !tb->wrap; i++) {
        const im_para_line *l = &tb->para.lines[i];
        /* Spaces at the end stand on the left of a line that is written from the right, where a box from the left does not go. */
        const int64_t way = !tb->flow_rtl && (l->base_level & 1u) ? l->width : l->full_width;
        if (way > far) far = way;
    }
    tb->total[0] = far ? to_dip(tb, far) + IM_ONE : 0; /* the caret stands after the last character */
    tb->total[1] = to_dip(tb, tb->para.height);
}

/* Give the scroll view the piece of the text around where it stands. */
static void place_text(im_text_box *tb, uint32_t now_ms) {
    im_scroller *s = &tb->view.scroller;
    tb->view.bounds = tb->parts.content;
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    const im_fixed place[2] = {seen.right - seen.left, seen.bottom - seen.top};
    im_fixed extent[2];
    for (int i = 0; i < 2; i++) {
        const int64_t last = tb->total[i] > PIECE ? tb->total[i] - PIECE : 0;
        const im_fixed offset = s->axis[i].offset;
        int64_t base = tb->base[i];
        if ((offset < PIECE / 4 && base > 0) || (offset > PIECE / 4 * 3 - place[i] && base < last)) base += offset - PIECE / 2;
        base = base < 0 ? 0 : base > last ? last : base;
        if (base != tb->base[i]) im_scroller_rebase(s, i, fit(tb->base[i] - base));
        tb->base[i] = base;
        extent[i] = fit(tb->total[i] - base < PIECE ? tb->total[i] - base : PIECE);
    }
    s->axis[IM_SCROLLER_X].enabled = !tb->wrap;
    im_scroll_view_layout(&tb->view, tb->parts.content, extent[0], extent[1], now_ms);
    place_bars(tb, now_ms);
    tell_host(tb);
}

static void place_all(im_text_box *tb, uint32_t now_ms) {
    if (tb->para_scale <= 0) return;
    const im_palette palette = own_palette(tb);
    place_parts(tb, &palette);
    copy((char *)tb->view.padding, (const char *)padding(tb, &palette), sizeof tb->view.padding);
    if (tb->flow_rtl) {
        const im_fixed left = tb->view.padding[0];
        tb->view.padding[0] = tb->view.padding[2];
        tb->view.padding[2] = left;
    }
    tb->view.bounds = tb->parts.content;
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    (void)lay_text(tb, scaled(seen.right - seen.left, tb->para_scale));
    measure_text(tb);
    place_text(tb, now_ms);
}

/* Where the laid out text begins on the display, in pixels. */
static void text_origin(const im_text_box *tb, int64_t *x, int64_t *y) {
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    const int64_t over = whole(to_px(tb, tb->base[0] + tb->view.scroller.axis[0].offset));
    *x = tb->flow_rtl ? whole(to_px(tb, seen.right)) + over - tb->right_edge : whole(to_px(tb, seen.left)) - over;
    *y = whole(to_px(tb, seen.top)) - whole(to_px(tb, tb->base[1] + tb->view.scroller.axis[1].offset));
}

static im_fixed caret_width(const im_text_box *tb) {
    const im_fixed w = fit(whole(tb->para_scale));
    return w < IM_ONE ? IM_ONE : w;
}

/* A place between two characters, in pixels of the laid out text. */
static bool caret_at(const im_text_box *tb, im_caret_pos pos, im_caret_rect *out) {
    if (!current(tb) || !im_caret_rect_for_pos(&tb->para, pos, caret_width(tb), out)) return false;
    /* At the right edge, where a text from the right begins, it stands inside. */
    if ((tb->flow_rtl || tb->para.style.align != IM_PARA_ALIGN_LEFT) && out->x + out->width > tb->right_edge) out->x = tb->right_edge - out->width;
    return true;
}

/* Stand at a place of the text, in DIPs from where it begins. */
static bool stand_at(im_text_box *tb, const int64_t to[2], uint32_t now_ms) {
    im_scroller *s = &tb->view.scroller;
    im_fixed offset[2];
    bool did = false;
    for (int i = 0; i < 2; i++) {
        const int64_t most = tb->total[i] - s->axis[i].viewport, at = to[i] > most ? most > 0 ? most : 0 : to[i] < 0 ? 0 : to[i];
        did = did || at != tb->base[i] + s->axis[i].offset;
        const int64_t last = tb->total[i] > PIECE ? tb->total[i] - PIECE : 0;
        if (at < tb->base[i] || at + s->axis[i].viewport > tb->base[i] + PIECE) {
            tb->base[i] = at - PIECE / 2 < 0 ? 0 : at - PIECE / 2 > last ? last : at - PIECE / 2;
        }
        offset[i] = fit(at - tb->base[i]);
    }
    if (!did) return false;
    im_scroller_stop(s);
    im_scroll_view_layout(&tb->view, tb->parts.content, fit(tb->total[0] - tb->base[0] < PIECE ? tb->total[0] - tb->base[0] : PIECE),
                          fit(tb->total[1] - tb->base[1] < PIECE ? tb->total[1] - tb->base[1] : PIECE), now_ms);
    (void)im_scroll_view_scroll_to(&tb->view, offset[0], offset[1], IM_SCROLLER_PAST_POINTS, now_ms);
    place_text(tb, now_ms);
    return true;
}

/* Scroll as little as brings the caret into view. */
static void reveal(im_text_box *tb, uint32_t now_ms) {
    im_caret_rect r;
    if (!caret_at(tb, caret_pos(tb), &r)) return;
    const int64_t from[2] = {to_dip(tb, tb->flow_rtl ? tb->right_edge - r.x - r.width : r.x), to_dip(tb, r.y)};
    const int64_t size[2] = {to_dip(tb, r.width) + 1, to_dip(tb, r.height) + 1}; /* rounded up */
    int64_t to[2];
    for (int i = 0; i < 2; i++) {
        const im_scroller_axis *a = &tb->view.scroller.axis[i];
        const int64_t at = tb->base[i] + a->offset;
        to[i] = from[i] + size[i] > at + a->viewport ? from[i] + size[i] - a->viewport : at;
        if (from[i] < to[i]) to[i] = from[i];
    }
    (void)stand_at(tb, to, now_ms);
}

/* ---- What it tells, and how it looks. ---- */

static bool im_state_common(im_text_box *tb, uint32_t now_ms) {
    const bool clear = wants_clear(tb), moved = clear != tb->clear_visible;
    tb->clear_visible = clear;
    if (!clear) tb->clear_over = tb->clear_pressed = false;
    bool did = im_engine_states_go_to(&tb->sm, !usable(tb) ? "Disabled" : tb->focused ? "Focused" : tb->pointer_over ? "PointerOver" : "Normal", now_ms);
    did = im_engine_states_go_to(&tb->sm, clear ? "ButtonVisible" : "ButtonCollapsed", now_ms) || did;
    did = im_engine_states_go_to(&tb->clear_sm, !usable(tb) ? "Disabled" : tb->clear_pressed ? "Pressed" : tb->clear_over ? "PointerOver" : "Normal", now_ms) || did;
    if (moved) place_all(tb, now_ms);
    return did || moved;
}

static void raise(im_text_box *tb, im_peer_event_kind kind, im_peer_property property) {
    if (tb->quiet == kind || !has_peer(tb)) return;
    const im_peer_event ev = {.kind = kind, .peer = tb->peer_id, .property = property};
    (void)im_peer_raise_event(tb->peer_tree, &ev);
}

/* The text changed, by an input method when `how` says so: a client is given the text that it shows or has brought in. */
static void raise_text(im_text_box *tb, im_peer_text_edit_kind how, const char *text, uint32_t len) {
    if (!has_peer(tb)) return;
    const im_peer_event ev = {.kind = IM_PEER_EVENT_TEXT_CHANGED, .peer = tb->peer_id, .text_edit_kind = how, .new_text = len ? text : "", .new_text_len = len};
    (void)im_peer_raise_event(tb->peer_tree, &ev);
}

/* While somebody else is told: whether the box is ended meanwhile. */
typedef struct watch { bool gone, *outer; } watch;
static void begin(im_text_box *tb, watch *w) {
    *w = (watch){.outer = tb->destroyed};
    tb->destroyed = &w->gone;
}
static bool still_there(im_text_box *tb, const watch *w) {
    if (w->gone) {
        if (w->outer) *w->outer = true;
        return false;
    }
    tb->destroyed = w->outer;
    return true;
}

/* Tell the program. False when it destroyed the box meanwhile. */
static bool call(im_text_box *tb, im_text_box_fn fn) {
    watch w;
    if (!fn) return true;
    begin(tb, &w);
    fn(tb, tb->ctx);
    return still_there(tb, &w);
}

typedef struct before {
    uint32_t anchor, active;
    im_caret_affinity affinity;
    bool put_back; /* by Undo, Redo or a new text of the program, which put the selection somewhere as well */
    bool refused;  /* by the program: a real TextBox puts the selection back where it was, and tells of it */
    bool composed; /* what an input method was making has come in */
} before;
static before stand(im_text_box *tb) {
    tb->edit.side = (uint8_t)tb->affinity; /* a step that begins now brings it back */
    return (before){tb->edit.anchor, tb->edit.active, tb->affinity, false, false, false};
}

/* The keyboard on the screen and the window of an input method follow the box that can be written in. */
static void tell_host(im_text_box *tb) {
    if (!tb->host) return;
    if (!tb->focused || !usable(tb) || tb->edit.read_only) {
        if (tb->told) (void)im_engine_host_text_input(tb->host, IM_TEXT_SCOPE_NONE, (im_rect){0});
        tb->told = false;
        return;
    }
    if (tb->para_scale <= 0) return; /* it has no place yet */
    const im_rect caret = im_text_box_caret(tb);
    if (tb->told && tb->told_scope == tb->scope && same_rect(tb->told_caret, caret)) return;
    tb->told = true;
    tb->told_scope = tb->scope;
    tb->told_caret = caret;
    (void)im_engine_host_text_input(tb->host, tb->scope, caret);
}

/* After every change of the text or the selection. True when something changed; *alive is false when the box is gone. */
static bool settle(im_text_box *tb, before was, bool text, bool follow, uint32_t now_ms, bool *alive) {
    /* A position in another text is another position, but for these: they tell only of one that moved, as a real TextBox does. */
    const bool selection = was.refused || (text && !was.put_back) || was.anchor != tb->edit.anchor || was.active != tb->edit.active;
    *alive = true;
    if (text) {
        tb->para_stale = true;
        tb->grippers = false;
        (void)im_state_common(tb, now_ms);
    }
    if (tb->para_stale) place_all(tb, now_ms); /* also when a composition went while the program selected something */
    im_caret_blink_notify_activity(&tb->blink, now_ms);
    if (follow) reveal(tb, now_ms);
    tell_host(tb);
    const bool affinity = was.affinity != tb->affinity;
    watch w;
    begin(tb, &w);
    tell_commands(tb, false);
    if (w.gone) {
        *alive = still_there(tb, &w);
        return true;
    }
    /* In the order in which WinUI tells them: the selection, the text and its value. */
    if (selection) raise(tb, IM_PEER_EVENT_TEXT_SELECTION_CHANGED, IM_PEER_PROP_NONE);
    if (text && !w.gone) {
        const uint32_t from = was.anchor < was.active ? was.anchor : was.active, to = tb->edit.active;
        const bool composed = was.composed && from < to;
        raise_text(tb, was.composed ? IM_PEER_TEXT_EDIT_COMPOSITION_FINALIZED : IM_PEER_TEXT_EDIT_NONE, composed ? tb->edit.text + from : NULL, composed ? to - from : 0u);
    }
    if (text && !w.gone) raise(tb, IM_PEER_EVENT_PROPERTY_CHANGED, IM_PEER_PROP_VALUE);
    *alive = still_there(tb, &w);
    if (*alive && selection) *alive = call(tb, tb->on_selection); /* before the text, as a real TextBox tells it */
    if (*alive && text) *alive = call(tb, tb->on_text);
    return text || selection || affinity;
}

static void no_composition(im_text_box *tb) {
    if (tb->clauses) tb->alloc.free(tb->alloc.ctx, tb->clauses, tb->clause_count * sizeof *tb->clauses);
    tb->clauses = NULL;
    tb->clause_count = 0;
    if (tb->composed) tb->alloc.free(tb->alloc.ctx, tb->composed, (size_t)tb->composed_len + 1u);
    if (tb->composed_len) tb->para_stale = true;
    tb->composed_turn++;
    tb->composed = NULL;
    tb->composed_len = tb->composed_at = tb->composed_replaces = tb->composed_caret = 0;
}

/* The text stands there as it was before the input method began. */
static void take_back(im_text_box *tb, uint32_t now_ms) {
    if (!tb->composed_len) return;
    no_composition(tb);
    place_all(tb, now_ms);
    im_caret_blink_notify_activity(&tb->blink, now_ms);
    tell_host(tb);
}

/* A screen reader hears why nothing changed, or not all of it. False when the box is gone after it. */
static bool say_why(im_text_box *tb, im_edit_result result) {
    const char *text = tb->edit.cut ? tb->full_notice : result == IM_EDIT_REFUSED ? tb->refused_notice :
        result == IM_EDIT_NO_MEMORY || result == IM_EDIT_BROKEN ? tb->failed_notice : NULL;
    if (!text || !has_peer(tb)) return true;
    watch w;
    begin(tb, &w);
    (void)im_peer_raise_notification(tb->peer_tree, tb->peer_id, IM_NOTIFY_ACTION_ABORTED, IM_NOTIFY_MOST_RECENT, text, length(text),
                                     tb->edit.cut ? "MaxCharacterCountReached" : "TextNotChanged"); /* the first is WinUI's (OnMaxLengthReached) */
    return still_there(tb, &w);
}

/* The user changed the text, or could not. When the program's own rule changed or closed the box meanwhile, that is what stands and has been
   told, and the box may be gone. */
static bool edited(im_text_box *tb, before was, im_edit_result result, uint32_t now_ms) {
    bool alive;
    if (result == IM_EDIT_OVERTAKEN || !say_why(tb, result)) return true;
    tb->affinity = was.put_back ? (im_caret_affinity)tb->edit.side : IM_CARET_LEADING;
    tb->has_preferred_x = false;
    was.refused = result == IM_EDIT_REFUSED;
    return settle(tb, was, result == IM_EDIT_CHANGED, true, now_ms, &alive);
}

static bool select_to(im_text_box *tb, uint32_t anchor, uint32_t active, im_caret_affinity affinity, bool follow, uint32_t now_ms) {
    const before was = stand(tb);
    bool alive;
    im_edit_move(&tb->edit, anchor, active);
    tb->affinity = affinity;
    return settle(tb, was, false, follow, now_ms, &alive);
}

/* ---- Commands. ---- */

static bool clipboard_has_text(const im_text_box *tb) {
    size_t need = 0;
    return tb->host && im_engine_host_clipboard_get_utf8(tb->host, NULL, 0u, &need) == IM_HOST_OK && need > 0 && need <= IM_EDIT_LONGEST;
}

bool im_text_box_can(const im_text_box *tb, im_text_box_command command) {
    if (!tb || !usable(tb)) return false;
    const bool selected = tb->edit.anchor != tb->edit.active, writable = !tb->edit.read_only;
    switch (command) {
    case IM_TEXT_BOX_CUT: return selected && writable;
    case IM_TEXT_BOX_COPY: return selected;
    case IM_TEXT_BOX_PASTE: return writable && clipboard_has_text(tb);
    case IM_TEXT_BOX_UNDO: return writable && im_edit_can_undo(&tb->edit);
    case IM_TEXT_BOX_REDO: return writable && im_edit_can_redo(&tb->edit);
    case IM_TEXT_BOX_SELECT_ALL: return tb->edit.len > 0;
    default: return false;
    }
}

/* Whoever shows a command hears that it can be done now, or no longer. The clipboard is asked only when it may be another one. */
static void tell_commands(im_text_box *tb, bool ask) {
    uint32_t can = 0;
    if (ask) tb->clipboard = clipboard_has_text(tb);
    for (int c = 0; c < IM_TEXT_BOX_COMMANDS; c++) {
        const bool yes = c == IM_TEXT_BOX_PASTE ? tb->clipboard && usable(tb) && !tb->edit.read_only : im_text_box_can(tb, (im_text_box_command)c);
        can |= yes ? 1u << c : 0u;
    }
    const uint32_t other = can ^ tb->can;
    tb->can = can;
    watch w;
    begin(tb, &w);
    for (int c = 0; c < IM_TEXT_BOX_COMMANDS && !w.gone; c++)
        if (other >> c & 1u) im_command_notify_can_execute_changed(&tb->commands[c]);
    (void)still_there(tb, &w);
}

static int number_of(const im_text_box *tb, const im_command *command) { return (int)(command - tb->commands); }

static void execute(im_command *command, IM_CONTEXT void *parameter, IM_CONTEXT void *ctx) {
    im_text_box *tb = ctx;
    (void)parameter;
    (void)im_text_box_do(tb, (im_text_box_command)number_of(tb, command), tb->blink.last_activity_ms);
}

static bool executable(const im_command *command, IM_CONTEXT void *parameter, IM_CONTEXT void *ctx) {
    const im_text_box *tb = ctx;
    (void)parameter;
    return im_text_box_can(tb, (im_text_box_command)number_of(tb, command));
}

/* Lines end with \r\n on the clipboard. */
static bool copy_out(im_text_box *tb) {
    const uint32_t start = im_edit_start(&tb->edit), end = im_edit_end(&tb->edit);
    if (start == end || !tb->host) return false;
    size_t len = end - start, at = 0;
    for (uint32_t i = start; i < end; i++) len += tb->edit.text[i] == '\n';
    char *out = tb->alloc.alloc(tb->alloc.ctx, len + 1u);
    if (!out) return false;
    for (uint32_t i = start; i < end; i++) {
        if (tb->edit.text[i] == '\n') out[at++] = '\r';
        out[at++] = tb->edit.text[i];
    }
    out[at] = 0;
    const bool ok = im_engine_host_clipboard_set_utf8(tb->host, out, len) == IM_HOST_OK;
    tb->alloc.free(tb->alloc.ctx, out, len + 1u);
    if (ok) tb->clipboard = true;
    return ok;
}

/* The whole text of the clipboard, or NULL. Another program may put a longer one there between its length and its bytes: then it is read again. */
static char *clipboard_text(const im_text_box *tb, size_t *len, size_t *cap) {
    size_t need = 0;
    if (!tb->host || im_engine_host_clipboard_get_utf8(tb->host, NULL, 0u, &need) != IM_HOST_OK) return NULL;
    for (int turn = 0; turn < 3 && need && need <= IM_EDIT_LONGEST; turn++) {
        *cap = need + 1u;
        char *in = tb->alloc.alloc(tb->alloc.ctx, *cap);
        if (!in) return NULL;
        if (im_engine_host_clipboard_get_utf8(tb->host, in, *cap, len) == IM_HOST_OK && *len && *len < *cap) return in;
        need = *len; /* 0 when it could not be read, and when it is empty by now */
        tb->alloc.free(tb->alloc.ctx, in, *cap);
    }
    return NULL;
}

static bool paste_in(im_text_box *tb, uint32_t now_ms) {
    size_t len = 0, cap = 0;
    char *in = tb->edit.read_only ? NULL : clipboard_text(tb, &len, &cap);
    if (!in) return false;
    const before was = stand(tb);
    const im_allocator alloc = tb->alloc;
    const im_edit_result result = im_edit_paste(&tb->edit, in, len);
    alloc.free(alloc.ctx, in, cap);
    return edited(tb, was, result, now_ms);
}

bool im_text_box_do(im_text_box *tb, im_text_box_command command, uint32_t now_ms) {
    if (!im_text_box_can(tb, command)) return false;
    /* What is being composed stands at a place in the text as it is: it goes into the text before anything else changes that. */
    if (tb->composed_len && (!keep_composition(tb, now_ms) || !im_text_box_can(tb, command))) return true;
    const before was = stand(tb);
    before undone = was;
    undone.put_back = true;
    switch (command) {
    case IM_TEXT_BOX_CUT: return copy_out(tb) && edited(tb, was, im_edit_delete(&tb->edit, false), now_ms);
    case IM_TEXT_BOX_COPY: {
        const bool ok = copy_out(tb);
        tell_commands(tb, false);
        return ok;
    }
    case IM_TEXT_BOX_PASTE: return paste_in(tb, now_ms);
    case IM_TEXT_BOX_UNDO: return edited(tb, undone, im_edit_undo(&tb->edit), now_ms);
    case IM_TEXT_BOX_REDO: return edited(tb, undone, im_edit_redo(&tb->edit), now_ms);
    default: return select_to(tb, 0u, tb->edit.len, IM_CARET_LEADING, false, now_ms);
    }
}

size_t im_text_box_menu(im_text_box *tb) {
    static const char *const hints[IM_TEXT_BOX_COMMANDS] = {"Ctrl+X", "Ctrl+C", "Ctrl+V", "Ctrl+Z", "Ctrl+Y", "Ctrl+A"};
    size_t n = 0;
    for (int c = 0; tb && c < IM_TEXT_BOX_COMMANDS; c++) {
        if (!im_text_box_can(tb, (im_text_box_command)c)) continue; /* TextCommandBarFlyout.cpp leaves out what cannot be done */
        const im_command *command = &tb->commands[c];
        uint32_t letter = 0;
        if (command->access_key[0]) (void)im_utf8_decode(command->access_key, length(command->access_key), &letter);
        tb->menu_items[n] = (im_menu_item){.kind = IM_MENU_COMMAND, .label = command->label, .hint = hints[c], .icon = command->icon, .access_key = letter};
        tb->menu_commands[n++] = &tb->commands[c];
    }
    return n;
}

static bool ask_menu(im_text_box *tb, im_fixed x, im_fixed y) {
    const size_t n = tb->on_menu ? im_text_box_menu(tb) : 0;
    if (n) tb->on_menu(tb, x, y, tb->menu_items, tb->menu_commands, n, tb->ctx);
    return n > 0;
}

/* ---- Keys. ---- */

/* Without a laid out text (no font yet, or no memory) the caret still goes from character to character. */
static uint32_t plain_move(const im_edit *e, uint32_t at, im_caret_move_kind kind) {
    switch (kind) {
    case IM_CARET_MOVE_LEFT: return (uint32_t)im_breaks_prev_grapheme(e->text, e->len, at);
    case IM_CARET_MOVE_RIGHT: return (uint32_t)im_breaks_next_grapheme(e->text, e->len, at);
    case IM_CARET_MOVE_WORD_LEFT: return (uint32_t)im_breaks_prev_word(e->text, e->len, at);
    case IM_CARET_MOVE_WORD_RIGHT: return (uint32_t)im_breaks_next_word(e->text, e->len, at);
    case IM_CARET_MOVE_LINE_HOME:
    case IM_CARET_MOVE_PARA_UP:
        while (at && e->text[at - 1u] != '\n') at--;
        return at;
    case IM_CARET_MOVE_LINE_END:
    case IM_CARET_MOVE_PARA_DOWN:
        while (at < e->len && e->text[at] != '\n') at++;
        return at;
    case IM_CARET_MOVE_DOC_HOME: return 0u;
    case IM_CARET_MOVE_DOC_END: return e->len;
    default: return at;
    }
}

/* Left and right are here back and on in the text. What the real one does with a selection: Left, and Up, go to its start and stay there; Right to its end; the others set out from the end
   that they go towards. */
static bool move(im_text_box *tb, im_caret_move_kind kind, bool extend, uint32_t now_ms) {
    const im_edit *e = &tb->edit;
    const bool selected = e->anchor != e->active;
    const bool on = kind == IM_CARET_MOVE_RIGHT || kind == IM_CARET_MOVE_WORD_RIGHT || kind == IM_CARET_MOVE_DOWN || kind == IM_CARET_MOVE_PAGE_DOWN ||
                    kind == IM_CARET_MOVE_LINE_END || kind == IM_CARET_MOVE_PARA_DOWN || kind == IM_CARET_MOVE_DOC_END;
    /* In a box that reads from the right, Left goes on in the text, whatever is written there. */
    const bool by_text = tb->flow_rtl && (kind == IM_CARET_MOVE_LEFT || kind == IM_CARET_MOVE_RIGHT || kind == IM_CARET_MOVE_WORD_LEFT || kind == IM_CARET_MOVE_WORD_RIGHT);
    im_caret_nav nav = {{e->anchor, IM_CARET_LEADING}, {e->active, tb->affinity}, tb->preferred_x, tb->has_preferred_x};
    bool done = false;
    if (selected && !extend) {
        /* Ctrl with Left stays at the start only when a word begins there. */
        const uint32_t start = im_edit_start(e), word = (uint32_t)im_breaks_prev_word(e->text, e->len, start);
        if (kind == IM_CARET_MOVE_WORD_LEFT && (!start || im_breaks_next_word(e->text, e->len, word) == start)) kind = IM_CARET_MOVE_LEFT;
        if (kind == IM_CARET_MOVE_PARA_UP && (!start || e->text[start - 1u] == '\n')) kind = IM_CARET_MOVE_LEFT; /* and Ctrl with Up where a paragraph does */
        if (kind != IM_CARET_MOVE_LEFT && kind != IM_CARET_MOVE_RIGHT) {
            nav.active = nav.anchor = (im_caret_pos){on ? im_edit_end(e) : im_edit_start(e), on && e->active > e->anchor ? tb->affinity : IM_CARET_LEADING};
            nav.has_preferred_x = false;
            done = kind == IM_CARET_MOVE_UP;
        }
    }
    if (!done && !by_text && current(tb)) {
        const uint32_t from = nav.active.byte_offset;
        const im_rect seen = im_scroll_view_viewport(&tb->view);
        im_caret_rect at, first;
        /* Lines keep the column that the first arrow set out from; a page and a selection go from where the caret stands. */
        if (kind == IM_CARET_MOVE_PAGE_UP || kind == IM_CARET_MOVE_PAGE_DOWN || extend) nav.has_preferred_x = false;
        if (!im_caret_rect_for_pos(&tb->para, nav.active, IM_ONE, &at) || at.height <= 0) return false;
        const int64_t lines = (to_px(tb, seen.bottom - seen.top) + at.height / 2) / at.height; /* a page is the lines that fit, or more than half of them */
        if (!im_caret_move(&tb->para, &nav, kind, extend, (lines > 0 ? lines : 1) * at.height)) return false;
        /* From the last line down is its end, and a selection that is drawn up from the first one takes all before it. */
        if (nav.active.byte_offset == from && kind == IM_CARET_MOVE_DOWN) nav.active = (im_caret_pos){e->len, IM_CARET_LEADING};
        if ((kind == IM_CARET_MOVE_PAGE_UP || (kind == IM_CARET_MOVE_UP && !extend)) && im_caret_rect_for_pos(&tb->para, (im_caret_pos){0u, IM_CARET_LEADING}, IM_ONE, &first) && first.y == at.y)
            nav.active = (im_caret_pos){from, tb->affinity};
        /* A page is nothing on the last line, as it is on the first. */
        if (kind == IM_CARET_MOVE_PAGE_DOWN && im_caret_rect_for_pos(&tb->para, (im_caret_pos){e->len, IM_CARET_LEADING}, IM_ONE, &first) && first.y == at.y)
            nav.active = (im_caret_pos){from, tb->affinity};
        /* A selection up to the end of a line takes that end too, but where the line only wraps. */
        if (kind == IM_CARET_MOVE_LINE_END && extend && nav.active.byte_offset < e->len && e->text[nav.active.byte_offset] == '\n')
            nav.active = (im_caret_pos){nav.active.byte_offset + 1u, IM_CARET_LEADING};
        /* A page that comes to a line which ends before the column lands behind its end, where the next one begins. */
        if ((kind == IM_CARET_MOVE_PAGE_UP || kind == IM_CARET_MOVE_PAGE_DOWN) && nav.active.byte_offset != from && nav.active.byte_offset < e->len &&
            e->text[nav.active.byte_offset] == '\n' && im_caret_rect_for_pos(&tb->para, nav.active, IM_ONE, &first) && first.x < at.x)
            nav.active = (im_caret_pos){nav.active.byte_offset + 1u, IM_CARET_LEADING};
        if (nav.active.byte_offset == from && extend && kind == IM_CARET_MOVE_UP) nav.active = (im_caret_pos){0u, IM_CARET_LEADING};
    } else if (!done) {
        const uint32_t at = selected && !extend && (kind == IM_CARET_MOVE_LEFT || kind == IM_CARET_MOVE_RIGHT)
            ? kind == IM_CARET_MOVE_LEFT ? im_edit_start(e) : im_edit_end(e) : plain_move(e, nav.active.byte_offset, kind);
        nav.active = (im_caret_pos){at, IM_CARET_LEADING};
    }
    tb->grippers = false;
    tb->preferred_x = nav.preferred_x;
    tb->has_preferred_x = nav.has_preferred_x;
    return select_to(tb, extend ? e->anchor : nav.active.byte_offset, nav.active.byte_offset, nav.active.affinity, true, now_ms);
}

static bool type(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms) {
    const before was = stand(tb);
    im_edit *e = &tb->edit;
    const im_edit_result result = tb->overtype ? im_edit_type_over(e, utf8, len) : im_edit_type(e, utf8, len);
    return edited(tb, was, result, now_ms);
}

/* KeyboardUtility.cpp, and what the recording adds. */
static bool on_key(im_text_box *tb, const im_input_event *ev, uint32_t now_ms, bool *repaint) {
    const bool shift = ev->mods & IM_INPUT_MOD_SHIFT, ctrl = ev->mods & IM_INPUT_MOD_CTRL, alt = ev->mods & IM_INPUT_MOD_ALT;
    const bool writable = !tb->edit.read_only;
    /* The input method has the keys, but for those that go elsewhere in the text or change it whole: they take in what is composed first. */
    const bool elsewhere = (ev->key >= IM_VK_PRIOR && ev->key <= IM_VK_DOWN) || (!alt && ctrl != shift && ev->key == IM_VK_INSERT) ||
                           (ctrl && !alt && (ev->key == 'A' || ev->key == 'C' || ev->key == 'V' || ev->key == 'X' || ev->key == 'Y' || ev->key == 'Z'));
    if (tb->composed_len) {
        if (!elsewhere) return false;
        *repaint = true;
        if (!keep_composition(tb, now_ms)) return true;
    }
    if (im_menu_context_key(ev)) {
        const im_rect at = im_text_box_caret(tb);
        return ask_menu(tb, at.left, at.bottom);
    }
    if (alt) {
        if (ev->key != IM_VK_BACK || ctrl || shift) return false;
        *repaint = im_text_box_do(tb, IM_TEXT_BOX_UNDO, now_ms);
        return true;
    }
    im_caret_move_kind kind;
    im_text_box_command command = IM_TEXT_BOX_COMMANDS;
    switch (ev->key) {
    case IM_VK_LEFT:
    case IM_VK_RIGHT:
        if ((ev->key == IM_VK_LEFT) != tb->flow_rtl) kind = ctrl ? IM_CARET_MOVE_WORD_LEFT : IM_CARET_MOVE_LEFT;
        else kind = ctrl ? IM_CARET_MOVE_WORD_RIGHT : IM_CARET_MOVE_RIGHT;
        break;
    case IM_VK_UP: kind = ctrl ? IM_CARET_MOVE_PARA_UP : IM_CARET_MOVE_UP; break;
    case IM_VK_DOWN: kind = ctrl ? IM_CARET_MOVE_PARA_DOWN : IM_CARET_MOVE_DOWN; break;
    case IM_VK_HOME: kind = ctrl ? IM_CARET_MOVE_DOC_HOME : IM_CARET_MOVE_LINE_HOME; break;
    case IM_VK_END: kind = ctrl ? IM_CARET_MOVE_DOC_END : IM_CARET_MOVE_LINE_END; break;
    case IM_VK_PRIOR: /* with Ctrl as without it */
    case IM_VK_NEXT:
        kind = ev->key == IM_VK_PRIOR ? IM_CARET_MOVE_PAGE_UP : IM_CARET_MOVE_PAGE_DOWN;
        break;
    case IM_VK_BACK:
    case IM_VK_DELETE: {
        if (ev->key == IM_VK_DELETE && shift) {
            if (!ctrl) *repaint = im_text_box_do(tb, IM_TEXT_BOX_CUT, now_ms);
            return true;
        }
        const before was = stand(tb);
        if (writable) *repaint = edited(tb, was, ev->key == IM_VK_BACK ? im_edit_back(&tb->edit, ctrl) : im_edit_delete(&tb->edit, ctrl), now_ms);
        return true;
    }
    case IM_VK_RETURN:
        if (!tb->edit.many_lines || !writable) return false;
        *repaint = type(tb, "\n", 1u, now_ms);
        return true;
    case 'I':
        if (!ctrl || shift || !writable) return false;
        *repaint = type(tb, "\t", 1u, now_ms);
        return true;
    case IM_VK_INSERT:
        if (!ctrl && !shift) tb->overtype = !tb->overtype;
        if (ctrl == shift) return true;
        command = ctrl ? IM_TEXT_BOX_COPY : IM_TEXT_BOX_PASTE;
        break;
    case 'A': command = IM_TEXT_BOX_SELECT_ALL; break;
    case 'C': command = IM_TEXT_BOX_COPY; break;
    case 'V': command = IM_TEXT_BOX_PASTE; break;
    case 'X': command = IM_TEXT_BOX_CUT; break;
    case 'Y': command = IM_TEXT_BOX_REDO; break;
    case 'Z': command = IM_TEXT_BOX_UNDO; break;
    default: return false;
    }
    if (command != IM_TEXT_BOX_COMMANDS) {
        if (ev->key != IM_VK_INSERT && (!ctrl || (shift && (command == IM_TEXT_BOX_UNDO || command == IM_TEXT_BOX_REDO)))) return false;
        *repaint = im_text_box_do(tb, command, now_ms) && command != IM_TEXT_BOX_COPY;
        return true;
    }
    *repaint = move(tb, kind, shift, now_ms);
    return true;
}

static bool on_text(im_text_box *tb, uint32_t cp, uint32_t now_ms, bool *repaint) {
    char utf8[4];
    if (tb->edit.read_only || tb->composed_len || cp < 0x20u || cp == 0x7Fu) return false;
    const size_t n = utf8_of(cp, utf8);
    if (!n) return false;
    *repaint = type(tb, utf8, n, now_ms);
    return true;
}

/* ---- Mouse, pen and finger. ---- */

/* The place in the text under a point in DIPs of the window, and the character there: a click on the second half of one is still on it. */
static bool hit(const im_text_box *tb, im_fixed x, im_fixed y, im_caret_pos *pos, uint32_t *character) {
    im_caret_hit h;
    int64_t left, top;
    const im_edit *e = &tb->edit;
    if (!current(tb)) return false;
    text_origin(tb, &left, &top);
    if (!im_caret_hit_test(&tb->para, to_px(tb, x) - left, to_px(tb, y) - top, &h)) return false;
    *pos = h.pos;
    if (pos->byte_offset > e->len) pos->byte_offset = e->len;
    uint32_t at = pos->byte_offset;
    const im_para_line *l = &tb->para.lines[h.line_index];
    /* Behind the last character of a paragraph stands its line end; behind the last one of all nothing does. */
    if (h.is_trailing && at > l->byte_start && (h.inside_line || at == e->len || e->text[at] != '\n')) at = (uint32_t)im_breaks_prev_grapheme(e->text, e->len, at);
    *character = at;
    return true;
}

enum { BY_CHARACTER, BY_WORD, BY_LINE, BY_PARAGRAPH, BY_ALL };

/* What a click takes: in the text a word with the second and a paragraph with the third, and before the text a line with the first.
   In a box from the right, before the text is also the place on the right of a line that stands on the left. */
static uint8_t unit_of(const im_text_box *tb, im_fixed x, im_fixed y) {
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    bool before = tb->flow_rtl ? x >= seen.right : x < seen.left;
    if (tb->flow_rtl && current(tb)) {
        int64_t left, top;
        im_caret_hit h;
        text_origin(tb, &left, &top);
        if (im_caret_hit_test(&tb->para, to_px(tb, x) - left, to_px(tb, y) - top, &h)) {
            const im_para_line *l = &tb->para.lines[h.line_index];
            before = before || (!(l->base_level & 1u) && to_px(tb, x) - left >= l->x + l->full_width);
        }
    }
    if (before) return tb->click_count == 1u ? BY_LINE : tb->click_count == 2u ? BY_PARAGRAPH : BY_ALL;
    return tb->click_count == 1u ? BY_CHARACTER : tb->click_count == 2u ? BY_WORD : BY_PARAGRAPH;
}

/* The word around a character with the spaces after it, or its whole line or paragraph with the line end. */
static void range_at(const im_text_box *tb, uint32_t place, uint32_t character, uint8_t unit, uint32_t *start, uint32_t *end) {
    const im_edit *e = &tb->edit;
    uint32_t s = character;
    if (unit == BY_ALL) {
        *start = 0u;
        *end = e->len;
        return;
    }
    if (unit == BY_LINE) {
        uint32_t line = 0u;
        while (line + 1u < tb->para.line_count && tb->para.lines[line + 1u].byte_start <= character) line++;
        *start = tb->para.lines[line].byte_start;
        *end = line + 1u < tb->para.line_count ? tb->para.lines[line + 1u].byte_start : e->len;
        return;
    }
    if (unit == BY_PARAGRAPH) {
        while (s && e->text[s - 1u] != '\n') s--;
        uint32_t t = character;
        while (t < e->len && e->text[t] != '\n') t++;
        *start = s;
        *end = t < e->len ? t + 1u : t;
        return;
    }
    if (s < e->len && e->text[s] == '\n') {
        *start = s;
        *end = s + 1u;
        return;
    }
    /* The word at the caret's place: over the right half of a character that is the next one, but for a space and for the last of a line. */
    uint32_t line = 0u;
    while (line + 1u < tb->para.line_count && tb->para.lines[line + 1u].byte_start <= s) line++;
    const uint32_t line_end = line + 1u < tb->para.line_count ? tb->para.lines[line + 1u].byte_start : e->len;
    if (place > s && place < line_end && e->text[place] != '\n' && e->text[s] != ' ') s = place;
    const uint32_t after = (uint32_t)im_breaks_next_grapheme(e->text, e->len, s);
    s = (uint32_t)im_breaks_prev_word(e->text, e->len, after);
    *start = s;
    *end = (uint32_t)im_breaks_next_word(e->text, e->len, s);
}

/* Go on with a selection up to a point: by characters, or by the words or paragraphs that it began with. */
static bool drag_to(im_text_box *tb, im_fixed x, im_fixed y, uint32_t now_ms) {
    im_caret_pos pos;
    uint32_t character, start, end;
    if (!hit(tb, x, y, &pos, &character)) return false;
    if (tb->range_unit == BY_CHARACTER) return select_to(tb, tb->edit.anchor, pos.byte_offset, pos.affinity, false, now_ms);
    if (tb->range_unit == BY_WORD) { /* up to the end of the word that begins or stands at the pointer, or to the start of the one before it */
        const uint32_t at = pos.byte_offset;
        start = at < tb->range_start ? (uint32_t)im_breaks_prev_word(tb->edit.text, tb->edit.len, at) : tb->range_start;
        end = at > tb->range_end ? (uint32_t)im_breaks_next_word(tb->edit.text, tb->edit.len, at) : tb->range_end;
    } else {
        range_at(tb, pos.byte_offset, character, tb->range_unit, &start, &end);
    }
    if (start < tb->range_start) return select_to(tb, tb->range_end, start, IM_CARET_LEADING, false, now_ms);
    return select_to(tb, tb->range_start, end > tb->range_end ? end : tb->range_end, IM_CARET_TRAILING, false, now_ms);
}

/* An input method that is interrupted leaves what it showed. False when the box is gone after it, and when there is no memory for it:
   then it is composed still, and what interrupted it does not happen. */
static bool keep_composition(im_text_box *tb, uint32_t now_ms) {
    if (!tb->composed_len) return true;
    bool gone = false, *outer = tb->destroyed;
    tb->destroyed = &gone;
    (void)commit(tb, tb->composed, tb->composed_len, now_ms);
    if (gone) {
        if (outer) *outer = true;
        return false;
    }
    tb->destroyed = outer;
    return !tb->composed_len;
}

static uint32_t time_of(const im_input_event *ev, uint32_t now_ms) { return ev->timestamp_ms ? ev->timestamp_ms : now_ms; }

/* Take the focus before anything else. False when the box is gone after it. */
/* ---- Scroll bars, when the program asked for them. ---- */

/* A bar counts in 16.16, and a text can be longer than that goes: then it counts in larger steps. */
static int bar_shift(const im_text_box *tb, int i) {
    int shift = 0;
    while (tb->total[i] >> shift > (int64_t)30000 * IM_ONE) shift++;
    return shift;
}

static void scrolled(im_scroll_bar *bar, im_fixed value, IM_CONTEXT void *ctx) {
    im_text_box *tb = ctx;
    const int i = bar == &tb->bars[1];
    int64_t to[2] = {tb->base[0] + tb->view.scroller.axis[0].offset, tb->base[1] + tb->view.scroller.axis[1].offset};
    to[i] = (int64_t)value << bar_shift(tb, i);
    tb->bar_moves = true; /* it is not placed while it is being asked */
    (void)stand_at(tb, to, tb->blink.last_activity_ms);
    tb->bar_moves = false;
}

static bool bar_held(const im_text_box *tb) { return tb->bars[0].pressed != IM_SCROLL_BAR_NOTHING || tb->bars[1].pressed != IM_SCROLL_BAR_NOTHING; }

/* The bars show where the text stands, and stand where the view has room for them. */
static void place_bars(im_text_box *tb, uint32_t now_ms) {
    static const im_scroll_bar_mode modes[] = {
        [IM_SCROLL_INDICATOR_NONE] = IM_SCROLL_BAR_NO_INDICATOR, [IM_SCROLL_INDICATOR_TOUCH] = IM_SCROLL_BAR_TOUCH_INDICATOR,
        [IM_SCROLL_INDICATOR_MOUSE] = IM_SCROLL_BAR_MOUSE_INDICATOR};
    for (int i = 0; tb->has_bars && !tb->bar_moves && i < 2; i++) {
        im_scroll_bar *bar = &tb->bars[i];
        const im_scroller_axis *a = &tb->view.scroller.axis[i];
        const im_rect place = im_scroll_view_bar_rect(&tb->view, i);
        const int shift = bar_shift(tb, i);
        const int64_t most = tb->total[i] - a->viewport;
        const im_fixed seen = fit((int64_t)a->viewport >> shift), step = seen / BAR_ARROW;
        (void)im_scroll_bar_set_changes(bar, step > 0 ? step : 1, seen > 0 ? seen : 1);
        im_scroll_bar_set_enabled(bar, usable(tb) && a->enabled, now_ms);
        (void)im_scroll_bar_set_range(bar, 0, most > 0 ? fit(most >> shift) : 0, seen);
        (void)im_scroll_bar_set_value(bar, fit((tb->base[i] + a->offset) >> shift));
        im_scroll_bar_layout(bar, place, tb->para_scale);
        im_scroll_bar_set_mode(bar, place.right > place.left ? modes[im_scroll_view_indicator(&tb->view, now_ms)] : IM_SCROLL_BAR_NO_INDICATOR, now_ms);
    }
    if (tb->has_bars && !tb->bar_moves) im_scroll_view_drag_bar(&tb->view, im_scroll_bar_is_dragging(&tb->bars[0]) || im_scroll_bar_is_dragging(&tb->bars[1]), now_ms);
}

/* A mouse, or a pen, that is on a bar is not on the text. */
static bool on_bars(im_text_box *tb, const im_input_event *ev, im_fixed scale, uint32_t now_ms, bool *repaint) {
    if (!tb->has_bars || tb->selecting || tb->clear_pressed || ev->device == IM_DEVICE_TOUCH) return false;
    const bool held = bar_held(tb);
    bool used = false;
    im_input_event here = *ev;
    here.timestamp_ms = now_ms;
    for (int i = 0; i < 2 && !used; i++)
        if (!held || tb->bars[i].pressed) used = im_scroll_bar_on_event(&tb->bars[i], &here, scale, now_ms);
    /* The view shows its bars to a mouse that moves over it. */
    if ((ev->kind == IM_INPUT_POINTER_MOVE || ev->kind == IM_INPUT_POINTER_LEAVE) && !bar_held(tb)) {
        here.device = IM_DEVICE_MOUSE;
        (void)im_scroll_view_on_event(&tb->view, &here, scale);
    }
    place_bars(tb, now_ms);
    *repaint = used || held;
    return used || held;
}

static bool take_focus(im_text_box *tb, im_focus_manager *focus, uint32_t now_ms) {
    tb->focus_by_press = true;
    if (focus && tb->node) {
        bool gone = false, *outer = tb->destroyed;
        tb->destroyed = &gone;
        (void)im_engine_focus_set(focus, tb->node, IM_FOCUS_POINTER);
        if (gone) {
            if (outer) *outer = true;
            return false;
        }
        tb->destroyed = outer;
    }
    if (!tb->focused && !set_focus(tb, true, now_ms)) return false;
    tb->focus_by_press = false;
    return true;
}

/* How often it was clicked at one place: 1, 2 for a word, 3 for a paragraph, and then a word again. */
static void count_click(im_text_box *tb, im_fixed x, im_fixed y, im_fixed way, uint32_t at_ms) {
    const bool again = tb->click_count && at_ms - tb->click_ms <= CLICK_MS && away(x, tb->click_x) <= way && away(y, tb->click_y) <= way;
    tb->click_count = again ? tb->click_count % 3u + 1u + (tb->click_count == 3u) : 1u;
    tb->click_ms = at_ms;
    tb->click_x = x;
    tb->click_y = y;
}

static bool press(im_text_box *tb, const im_input_event *ev, im_fixed x, im_fixed y, uint32_t now_ms) {
    im_caret_pos pos;
    uint32_t character;
    tb->selecting = true;
    tb->pointer_id = ev->pointer_id;
    tb->grippers = false;
    tb->drag_x = x;
    tb->drag_y = y;
    tb->drag_ms = now_ms;
    count_click(tb, x, y, CLICK_WAY, time_of(ev, now_ms));
    tb->has_preferred_x = false;
    if (!hit(tb, x, y, &pos, &character)) return false;
    tb->range_unit = unit_of(tb, x, y);
    if (tb->range_unit != BY_CHARACTER) {
        range_at(tb, pos.byte_offset, character, tb->range_unit, &tb->range_start, &tb->range_end);
        return select_to(tb, tb->range_start, tb->range_end, IM_CARET_TRAILING, true, now_ms);
    }
    return select_to(tb, ev->mods & IM_INPUT_MOD_SHIFT ? tb->edit.anchor : pos.byte_offset, pos.byte_offset, pos.affinity, true, now_ms);
}

/* What the button cleared does not come back: in a real TextBox too it is no step to undo. */
static bool clear_all(im_text_box *tb, uint32_t now_ms) { return im_text_box_set_text(tb, "", 0u, now_ms); }

static bool on_pointer(im_text_box *tb, const im_input_event *ev, im_fixed x, im_fixed y, im_focus_manager *focus, uint32_t now_ms, bool *repaint) {
    const bool inside = contains(tb->bounds, x, y), mine = ev->pointer_id == tb->pointer_id;
    const bool over_clear = tb->clear_visible && contains(tb->parts.clear, x, y);
    switch (ev->kind) {
    case IM_INPUT_POINTER_LEAVE:
    case IM_INPUT_POINTER_MOVE:
        tb->pointer_over = inside && ev->kind == IM_INPUT_POINTER_MOVE;
        tb->clear_over = tb->pointer_over && over_clear;
        *repaint = im_state_common(tb, now_ms);
        if (tb->selecting && mine && ev->kind == IM_INPUT_POINTER_MOVE) {
            tb->drag_x = x;
            tb->drag_y = y;
            *repaint = drag_to(tb, x, y, now_ms) || *repaint;
            return true;
        }
        return tb->clear_pressed && mine;
    case IM_INPUT_POINTER_DOWN:
        if (!inside || tb->selecting || tb->clear_pressed) return false;
        *repaint = true;
        if (!keep_composition(tb, now_ms) || !take_focus(tb, focus, now_ms)) return true;
        if (over_clear && tb->clear_visible) { /* a press that brings the focus was on the text: the button comes under it only then */
            tb->clear_pressed = tb->clear_over = true;
            tb->pointer_id = ev->pointer_id;
            (void)im_state_common(tb, now_ms);
            return true;
        }
        (void)press(tb, ev, x, y, now_ms);
        return true;
    case IM_INPUT_POINTER_UP:
        if (!mine || (!tb->selecting && !tb->clear_pressed)) return false;
        *repaint = true;
        tb->selecting = false;
        if (tb->clear_pressed) {
            tb->clear_pressed = false;
            tb->clear_over = over_clear;
            if (over_clear) (void)clear_all(tb, now_ms);
            else (void)im_state_common(tb, now_ms);
        }
        return true;
    case IM_INPUT_SECONDARY_DOWN: return inside;
    case IM_INPUT_SECONDARY_UP: {
        im_caret_pos pos;
        uint32_t character;
        if (!inside) return false;
        *repaint = true;
        if (!keep_composition(tb, now_ms) || !take_focus(tb, focus, now_ms)) return true;
        /* A selection stays wherever it is asked for, as in a real TextBox; without one the caret goes there first. */
        if (tb->edit.anchor == tb->edit.active && hit(tb, x, y, &pos, &character) && (pos.byte_offset < im_edit_start(&tb->edit) || pos.byte_offset > im_edit_end(&tb->edit))) {
            bool gone = false, *outer = tb->destroyed;
            tb->destroyed = &gone;
            (void)select_to(tb, pos.byte_offset, pos.byte_offset, pos.affinity, false, now_ms);
            if (gone) {
                if (outer) *outer = true;
                return true;
            }
            tb->destroyed = outer;
        }
        (void)ask_menu(tb, x, y);
        return true;
    }
    default: return false;
    }
}

/* A pen selects as a mouse does with its tip, and with its button held it is the right button. Its other end does nothing. */
static bool on_pen(im_text_box *tb, const im_input_event *ev, im_fixed x, im_fixed y, im_focus_manager *focus, uint32_t now_ms, bool *repaint) {
    if (ev->kind == IM_INPUT_POINTER_DOWN && !im_input_pen_is_tip(ev)) {
        if (!contains(tb->bounds, x, y) || tb->selecting || tb->clear_pressed) return false;
        tb->barrel = !(ev->pen_flags & (IM_PEN_FLAG_ERASER | IM_PEN_FLAG_INVERTED));
        tb->pointer_id = ev->pointer_id;
        return true;
    }
    if (ev->kind == IM_INPUT_POINTER_UP && tb->barrel && ev->pointer_id == tb->pointer_id) {
        im_input_event menu = *ev;
        menu.kind = IM_INPUT_SECONDARY_UP;
        tb->barrel = false;
        return on_pointer(tb, &menu, x, y, focus, now_ms, repaint);
    }
    return on_pointer(tb, ev, x, y, focus, now_ms, repaint);
}

/* A finger needs more room than a compact box and its button show. What lies beside the button's own room is the text's. */
static im_rect finger_room(im_rect of) {
    const im_fixed least = IM_TOUCH_MIN_DIP * IM_ONE, wide = least - (of.right - of.left), high = least - (of.bottom - of.top);
    if (wide > 0) of.left -= wide / 2, of.right = of.left + least;
    if (high > 0) of.top -= high / 2, of.bottom = of.top + least;
    return of;
}

static bool finger_on_box(const im_text_box *tb, im_fixed x, im_fixed y) {
    return contains(tb->bounds, x, y) || contains(finger_room(tb->parts.box), x, y);
}

static bool finger_on_clear(const im_text_box *tb, im_fixed x, im_fixed y) {
    im_rect r = finger_room(tb->parts.clear);
    const im_rect box = tb->parts.box;
    /* It stands at the end of the box, so its room begins where the box ends and goes on into the text. */
    if (r.right > box.right) r.left -= r.right - box.right, r.right = box.right;
    if (r.left < box.left) r.right += box.left - r.left, r.left = box.left;
    return tb->clear_visible && contains(r, x, y);
}

/* The middle of the disc below an end of the selection. False when that end is not seen. */
static bool grip_place(const im_text_box *tb, bool end, im_rect *line, im_fixed *x, im_fixed *y) {
    im_caret_rect r;
    int64_t left, top;
    const im_edit *e = &tb->edit;
    const uint32_t at = shown_at(tb, end ? im_edit_end(e) : im_edit_start(e));
    if (!tb->grippers || !tb->focused || tb->composed_len || (!end && e->anchor == e->active)) return false;
    if (!caret_at(tb, (im_caret_pos){at, end && e->anchor != e->active ? IM_CARET_TRAILING : IM_CARET_LEADING}, &r)) return false;
    text_origin(tb, &left, &top);
    *line = (im_rect){fit(to_dip(tb, r.x + left)), fit(to_dip(tb, r.y + top)), fit(to_dip(tb, r.x + left + r.width)), fit(to_dip(tb, r.y + top + r.height))};
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    if (line->right < seen.left || line->left > seen.right || line->bottom <= seen.top || line->top >= seen.bottom) return false;
    *x = line->left + (line->right - line->left) / 2;
    *y = line->bottom + IM_ONE + GRIP_DISC / 2;
    return true;
}

static int grip_under(const im_text_box *tb, im_fixed x, im_fixed y) {
    int best = 0;
    int64_t near = 0;
    for (int i = 1; i <= 2; i++) {
        im_rect line;
        im_fixed cx, cy;
        if (!grip_place(tb, i == 2, &line, &cx, &cy) || away(x, cx) > GRIP_HIT / 2 || away(y, cy) > GRIP_HIT / 2) continue;
        const int64_t way = (int64_t)away(x, cx) + away(y, cy);
        if (!best || way < near) near = way, best = i;
    }
    return best;
}

/* The word around a character for a finger: without the spaces after it. */
static void tapped_word(const im_edit *e, uint32_t character, uint32_t *start, uint32_t *end) {
    const uint32_t s = (uint32_t)im_breaks_prev_word(e->text, e->len, (uint32_t)im_breaks_next_grapheme(e->text, e->len, character));
    uint32_t at = character < e->len && e->text[character] == '\n' ? s : (uint32_t)im_breaks_next_word(e->text, e->len, s);
    while (at > s && (e->text[at - 1u] == ' ' || e->text[at - 1u] == '\t')) at--;
    *start = s;
    *end = at;
}

/* A finger that came and went at one place. It is less exact than a mouse: the caret goes to the nearer end of the word, and a tap on the
   word where an earlier one left it selects that word. */
static void tap(im_text_box *tb, const im_input_event *ev, im_fixed x, im_fixed y, im_focus_manager *focus, uint32_t now_ms) {
    const im_edit *e = &tb->edit;
    im_caret_pos pos;
    im_caret_rect a, b;
    int64_t left, top;
    uint32_t character, start, end;
    if (!keep_composition(tb, now_ms) || !take_focus(tb, focus, now_ms)) return;
    count_click(tb, x, y, TOUCH_WAY * 3, time_of(ev, now_ms));
    if (!hit(tb, x, y, &pos, &character)) return;
    const bool again = tb->grippers && e->anchor == e->active;
    tb->grippers = true;
    tb->has_preferred_x = false;
    if (tb->click_count == 3u) {
        range_at(tb, pos.byte_offset, character, BY_PARAGRAPH, &start, &end);
    } else {
        tapped_word(e, character, &start, &end);
        if (tb->click_count < 2u) {
            uint32_t at = end, was, was_end;
            if (start == end) {
                at = pos.byte_offset;
            } else if (caret_at(tb, (im_caret_pos){start, IM_CARET_LEADING}, &a) && caret_at(tb, (im_caret_pos){end, IM_CARET_TRAILING}, &b)) {
                text_origin(tb, &left, &top);
                const int64_t here = to_px(tb, x) - left, to_start = here > a.x ? here - a.x : a.x - here, to_end = here > b.x ? here - b.x : b.x - here;
                if (to_start <= to_end) at = start;
            }
            /* The word where the caret stands: the one that ends there, when the tap is on it, or the one that begins there. */
            tapped_word(e, e->active ? (uint32_t)im_breaks_prev_grapheme(e->text, e->len, e->active) : 0u, &was, &was_end);
            if (was_end != e->active || at < was || at > was_end) tapped_word(e, e->active, &was, &was_end);
            if (!again || at < was || at > was_end) {
                (void)select_to(tb, at, at, at == end && start != end ? IM_CARET_TRAILING : IM_CARET_LEADING, true, now_ms);
                return;
            }
            start = was;
            end = was_end;
        }
    }
    tb->range_start = start;
    tb->range_end = end;
    (void)select_to(tb, start, end, IM_CARET_TRAILING, true, now_ms);
}

/* The finger that holds an end of the selection. */
static void drag_gripper(im_text_box *tb, const im_input_event *ev, im_fixed x, im_fixed y, im_focus_manager *focus, uint32_t now_ms) {
    im_caret_pos pos;
    uint32_t character;
    const uint32_t start = im_edit_start(&tb->edit), end = im_edit_end(&tb->edit);
    /* Its target lies over the text as well: a finger that only taps there, taps the text. */
    const bool went = tb->held || away(x, tb->drag_x) > TOUCH_WAY || away(y, tb->drag_y) > TOUCH_WAY || now_ms - tb->drag_ms > CLICK_MS;
    if (ev->kind == IM_INPUT_POINTER_UP) {
        tb->gripper = 0;
        tb->held = false;
        if (went && start != end) (void)ask_menu(tb, x, y); /* a caret that was only moved wants none */
        else if (went) return;
        else tap(tb, ev, x, y, focus, now_ms);
        return;
    }
    tb->held = went;
    /* The finger is on the disc, or beside it, and what it means is on the line above. */
    if (!went || ev->kind != IM_INPUT_POINTER_MOVE || !hit(tb, fit((int64_t)x - tb->gripper_beside), fit((int64_t)y - tb->gripper_way), &pos, &character)) return;
    if (start == end) (void)select_to(tb, pos.byte_offset, pos.byte_offset, pos.affinity, true, now_ms);
    /* An end that passes the other is the other one from there. A character stays selected. */
    else if (pos.byte_offset != (tb->gripper == 1 ? end : start)) {
        const uint32_t stays = tb->gripper == 1 ? end : start;
        tb->gripper = pos.byte_offset < stays ? 1 : 2;
        (void)select_to(tb, stays, pos.byte_offset, pos.affinity, true, now_ms);
    }
}

/* A finger sets the caret with a tap, selects a word when it taps twice, asks for the menu when it stays, drags the ends of a selection,
   and otherwise moves the text. */
static bool on_touch(im_text_box *tb, const im_input_event *ev, im_fixed x, im_fixed y, im_focus_manager *focus, uint32_t now_ms, bool *repaint) {
    const bool mine = ev->pointer_id == tb->pointer_id;
    if (tb->gripper) {
        if (mine) {
            *repaint = true;
            drag_gripper(tb, ev, x, y, focus, now_ms);
        }
        return true;
    }
    if (ev->kind == IM_INPUT_POINTER_DOWN) {
        tb->pointer_over = tb->clear_over = false;
        const bool first = !tb->touching;
        const int grip = first ? grip_under(tb, x, y) : 0;
        if (!grip && !finger_on_box(tb, x, y)) return false;
        if (!grip) *repaint = im_scroll_view_on_event(&tb->view, ev, tb->para_scale);
        if (!first) return true;
        im_rect line;
        im_fixed cx, cy;
        tb->pointer_id = ev->pointer_id;
        tb->drag_x = x;
        tb->drag_y = y;
        tb->drag_ms = now_ms;
        tb->held = false;
        if (grip && grip_place(tb, grip == 2, &line, &cx, &cy)) {
            tb->gripper = grip;
            tb->gripper_beside = x - cx;
            tb->gripper_way = cy - (line.top + (line.bottom - line.top) / 2);
            return true;
        }
        tb->touching = true;
        tb->clear_pressed = finger_on_clear(tb, x, y);
        *repaint = im_state_common(tb, now_ms) || *repaint;
        return true;
    }
    const bool touched = tb->touching && mine;
    if (touched && (away(x, tb->drag_x) > TOUCH_WAY || away(y, tb->drag_y) > TOUCH_WAY) && !tb->held) {
        tb->touching = tb->clear_pressed = false;
        *repaint = im_state_common(tb, now_ms);
    }
    if (!tb->held || !mine) *repaint = im_scroll_view_on_event(&tb->view, ev, tb->para_scale) || *repaint;
    if (ev->kind != IM_INPUT_POINTER_UP || !touched) return touched || *repaint;
    const bool stayed = tb->touching, held = tb->held, clear = tb->clear_pressed;
    tb->touching = tb->held = tb->clear_pressed = false;
    *repaint = true;
    if (held) {
        if (keep_composition(tb, now_ms)) (void)ask_menu(tb, x, y);
    } else if (stayed && clear) (void)clear_all(tb, now_ms);
    else if (stayed) tap(tb, ev, x, y, focus, now_ms);
    return true;
}

static void let_go(im_text_box *tb) {
    tb->selecting = tb->barrel = tb->clear_pressed = tb->clear_over = tb->touching = tb->held = false;
    tb->gripper = 0;
}

bool im_text_box_on_event(im_text_box *tb, const im_input_event *ev, im_rect bounds, im_fixed scale, im_focus_manager *focus,
                          uint32_t now_ms, bool *out_repaint) {
    bool own = false, *repaint = out_repaint ? out_repaint : &own;
    *repaint = false;
    if (!tb || !ev) return false;
    if (scale <= 0) scale = IM_ONE;
    if (!same_rect(bounds, tb->bounds) || scale != tb->para_scale) im_text_box_layout(tb, bounds, scale, now_ms);
    switch (ev->kind) {
    case IM_INPUT_FOCUS_LOST:
        tb->pointer_over = false;
        *repaint = true;
        if (!set_focus(tb, false, now_ms)) return false;
        (void)im_state_common(tb, now_ms);
        return false;
    case IM_INPUT_APPEARANCE_CHANGED:
        im_caret_blink_refresh_rate(&tb->blink, tb->host, now_ms);
        return false;
    case IM_INPUT_POINTER_CANCEL: {
        const bool had = (tb->selecting || tb->barrel || tb->clear_pressed || tb->touching || tb->gripper) && ev->pointer_id == tb->pointer_id;
        if (had) let_go(tb);
        for (int i = 0; tb->has_bars && i < 2; i++) (void)im_scroll_bar_on_event(&tb->bars[i], ev, scale, now_ms);
        if (ev->device == IM_DEVICE_TOUCH) (void)im_scroll_view_on_event(&tb->view, ev, scale);
        *repaint = im_state_common(tb, now_ms) || had;
        return had;
    }
    default: break;
    }
    if (!usable(tb)) { /* what holds it is let go, also when it was switched off from above */
        let_go(tb);
        take_back(tb, now_ms);
        if (ev->kind == IM_INPUT_POINTER_UP && ev->device == IM_DEVICE_TOUCH) (void)im_scroll_view_on_event(&tb->view, ev, scale);
        return false;
    }
    const im_fixed x = fit((int64_t)ev->dev_x * IM_ONE / scale), y = fit((int64_t)ev->dev_y * IM_ONE / scale);
    switch (ev->kind) {
    case IM_INPUT_KEY_DOWN: return tb->focused && on_key(tb, ev, now_ms, repaint);
    case IM_INPUT_TEXT: return tb->focused && on_text(tb, ev->codepoint, now_ms, repaint);
    case IM_INPUT_COMPOSITION:
        if (!tb->focused || !ev->composition) return false;
        *repaint = true;
        (void)im_text_box_compose(tb, ev->composition, now_ms);
        return true;
    case IM_INPUT_CLIPBOARD_CHANGED:
        tell_commands(tb, true);
        return false;
    case IM_INPUT_POINTER_WHEEL: {
        im_input_event here = *ev;
        here.timestamp_ms = now_ms;
        here.mods &= ~IM_INPUT_MOD_CTRL; /* the text does not zoom */
        *repaint = contains(tb->bounds, x, y) && im_scroll_view_on_event(&tb->view, &here, scale);
        place_bars(tb, now_ms);
        return *repaint;
    }
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_LEAVE:
    case IM_INPUT_SECONDARY_DOWN:
    case IM_INPUT_SECONDARY_UP:
        if (ev->device == IM_DEVICE_TOUCH) {
            im_input_event here = *ev;
            here.timestamp_ms = now_ms;
            return on_touch(tb, &here, x, y, focus, now_ms, repaint);
        }
        if (on_bars(tb, ev, scale, now_ms, repaint)) return true;
        return ev->device == IM_DEVICE_PEN ? on_pen(tb, ev, x, y, focus, now_ms, repaint) : on_pointer(tb, ev, x, y, focus, now_ms, repaint);
    default: return false;
    }
}

/* ---- What an input method does. ---- */

/* It goes into the text as one step to undo: not into the letters that were typed before it, nor those after it into it. Without
   memory for that nothing is done, and what goes in only because something interrupts it stays composed, as it is shown. */
static bool commit(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms) {
    char *shown = tb->composed; /* what is committed may be the composition's own text */
    im_composition_clause *clauses = tb->clauses;
    const size_t held = (size_t)tb->composed_len + 1u, count = tb->clause_count;
    const uint32_t at = tb->composed_at, replaces = tb->composed_replaces, caret = tb->composed_caret;
    const bool stale = tb->para_stale;
    tb->composed = NULL;
    tb->clauses = NULL;
    no_composition(tb);
    before was = stand(tb);
    was.composed = true;
    const im_allocator alloc = tb->alloc;
    im_edit_result result = IM_EDIT_SAME;
    if (len) {
        im_edit_move(&tb->edit, tb->edit.anchor, tb->edit.active);
        result = im_edit_type(&tb->edit, utf8, len);
        if (result == IM_EDIT_CHANGED) im_edit_move(&tb->edit, tb->edit.anchor, tb->edit.active);
    }
    if (result == IM_EDIT_NO_MEMORY && shown && utf8 == shown) {
        tb->composed = shown;
        tb->clauses = clauses;
        tb->clause_count = count;
        tb->composed_len = (uint32_t)(held - 1u);
        tb->composed_at = at;
        tb->composed_replaces = replaces;
        tb->composed_caret = caret;
        tb->composed_turn++;
        tb->para_stale = stale;
        return false;
    }
    if (clauses) alloc.free(alloc.ctx, clauses, count * sizeof *clauses);
    if (shown) alloc.free(alloc.ctx, shown, held);
    if (result == IM_EDIT_OVERTAKEN) return true;
    if (result != IM_EDIT_CHANGED) place_all(tb, now_ms);
    (void)edited(tb, was, result, now_ms);
    return result == IM_EDIT_CHANGED || result == IM_EDIT_SAME;
}

/* Take over what is shown now. False without memory, or for what is no text: then nothing was taken. */
static bool show_composition(im_text_box *tb, const im_composition *c) {
    const uint32_t len = (uint32_t)c->len;
    if (!im_edit_is_text(c->utf8, len)) return false;
    const size_t count = c->clauses && c->clause_count && c->clause_count <= len ? c->clause_count : 1u;
    char *own = tb->alloc.alloc(tb->alloc.ctx, (size_t)len + 1u);
    im_composition_clause *clauses = own ? tb->alloc.alloc(tb->alloc.ctx, count * sizeof *clauses) : NULL;
    if (!clauses) {
        if (own) tb->alloc.free(tb->alloc.ctx, own, (size_t)len + 1u);
        return false;
    }
    copy(own, c->utf8, len);
    own[len] = 0;
    clauses[0] = (im_composition_clause){.end = len};
    for (size_t i = 0; i < count && c->clauses && c->clause_count == count; i++) {
        im_composition_clause one = c->clauses[i];
        const uint32_t from = i ? clauses[i - 1u].end : 0u;
        one.end = one.end > len ? len : one.end < from ? from : one.end;
        one.start = one.start < from ? from : one.start > one.end ? one.end : one.start;
        while (inside_character(own, len, one.start)) one.start--;
        while (inside_character(own, len, one.end)) one.end++;
        clauses[i] = one;
    }
    no_composition(tb);
    tb->composed = own;
    tb->composed_len = len;
    tb->clauses = clauses;
    tb->clause_count = count;
    tb->composed_at = im_edit_start(&tb->edit);
    tb->composed_replaces = im_edit_end(&tb->edit) - tb->composed_at;
    tb->composed_caret = c->caret > len ? len : c->caret;
    while (inside_character(own, len, tb->composed_caret)) tb->composed_caret--;
    return true;
}

bool im_text_box_compose(im_text_box *tb, const im_composition *c, uint32_t now_ms) {
    if (!tb || !c) return false;
    const bool writable = usable(tb) && !tb->edit.read_only, sound = (c->utf8 || !c->len) && c->len <= IM_EDIT_LONGEST;
    if (c->phase == IM_COMPOSITION_COMMITTED && writable && sound) return commit(tb, c->utf8, c->len, now_ms);
    if (c->phase != IM_COMPOSITION_SHOWN || !c->len || !writable || !sound || !show_composition(tb, c)) {
        const bool showed = tb->composed_len > 0;
        take_back(tb, now_ms);
        if (showed) raise_text(tb, IM_PEER_TEXT_EDIT_COMPOSITION, NULL, 0u);
        return writable && sound && (c->phase == IM_COMPOSITION_CANCELLED || !c->len);
    }
    tb->para_stale = true;
    tb->grippers = false;
    place_all(tb, now_ms);
    im_caret_blink_notify_activity(&tb->blink, now_ms);
    reveal(tb, now_ms);
    tell_host(tb);
    raise_text(tb, IM_PEER_TEXT_EDIT_COMPOSITION, tb->composed, tb->composed_len);
    return true;
}

bool im_text_box_drop(im_text_box *tb, im_fixed x, im_fixed y, const char *utf8, size_t len, uint32_t now_ms) {
    im_caret_pos pos;
    uint32_t character;
    if (!tb || !utf8 || !len || !usable(tb) || tb->edit.read_only || !contains(tb->bounds, x, y) || !keep_composition(tb, now_ms)) return false;
    if (tb->para_stale) place_all(tb, now_ms);
    if (!usable(tb) || tb->edit.read_only || !hit(tb, x, y, &pos, &character)) return false;
    const before was = stand(tb);
    const im_edit_result result = im_edit_drop(&tb->edit, pos.byte_offset, utf8, len);
    /* One that the program refuses was never in the text: there is nothing to put back, and nothing to tell. */
    if (result != IM_EDIT_REFUSED) (void)edited(tb, was, result, now_ms);
    return result == IM_EDIT_CHANGED;
}

im_rect im_text_box_caret(im_text_box *tb) {
    im_caret_rect r;
    int64_t left, top;
    if (!tb) return (im_rect){0};
    if (!caret_at(tb, caret_pos(tb), &r)) {
        const im_rect seen = im_scroll_view_viewport(&tb->view);
        const im_fixed x = tb->flow_rtl ? seen.right : seen.left;
        return (im_rect){x, seen.top, x, seen.bottom};
    }
    text_origin(tb, &left, &top);
    return (im_rect){fit(to_dip(tb, r.x + left)), fit(to_dip(tb, r.y + top)), fit(to_dip(tb, r.x + left + r.width)), fit(to_dip(tb, r.y + top + r.height))};
}

im_rect im_text_box_ink(im_text_box *tb) {
    if (!tb) return (im_rect){0};
    im_rect ink = tb->bounds;
    for (int i = 1; i <= 2; i++) {
        im_rect line;
        im_fixed x, y;
        if (!grip_place(tb, i == 2, &line, &x, &y)) continue;
        const im_fixed half = GRIP_DISC / 2 + IM_ONE;
        if (x - half < ink.left) ink.left = x - half;
        if (x + half > ink.right) ink.right = x + half;
        if (y + half > ink.bottom) ink.bottom = y + half;
    }
    return ink;
}

/* ---- Life and settings. ---- */

static im_fixed own_font_size(const im_text_box *tb) {
    const im_palette palette = own_palette(tb);
    return im_value(&palette, IM_VALUE_ControlContentThemeFontSize)[0];
}

bool im_text_box_init(im_text_box *ctl, im_allocator alloc, const im_host *host, const im_palette *palette) {
    if (!ctl || !alloc.alloc || !alloc.realloc || !alloc.free) return false;
    *ctl = (im_text_box){.alloc = alloc, .host = host, .text_scale = IM_ONE, .is_enabled = true,
        .full_notice = "not added because the maximum character count was reached.",
        .refused_notice = "not changed because this text is not allowed here.", .failed_notice = "not changed because the text could not be taken.", .peer_id = IM_PEER_NONE};
    if (!im_edit_init(&ctl->edit, alloc)) return false;
    im_engine_states_init(&ctl->sm, IM_ENGINE_TEMPLATE_TEXT_BOX, palette);
    im_engine_template_id clear = IM_ENGINE_TEMPLATE_BUTTON;
    (void)im_engine_template_resolve_nested(IM_ENGINE_TEMPLATE_TEXT_BOX, "DeleteButton", "Style", &clear);
    im_engine_states_init(&ctl->clear_sm, clear, palette);
    ctl->font_size = own_font_size(ctl);
    im_scroll_view_init(&ctl->view, palette);
    ctl->view.bar_visibility[0] = ctl->view.bar_visibility[1] = IM_SCROLL_BAR_HIDDEN;
    ctl->view.scroller.zoom_enabled = false;
    im_caret_blink_init(&ctl->blink, host, 0u);
    (void)im_state_common(ctl, 0u);
    static const im_standard_command_kind kinds[IM_TEXT_BOX_COMMANDS] = {IM_STD_CMD_CUT, IM_STD_CMD_COPY, IM_STD_CMD_PASTE, IM_STD_CMD_UNDO, IM_STD_CMD_REDO, IM_STD_CMD_SELECT_ALL};
    for (int c = 0; c < IM_TEXT_BOX_COMMANDS; c++) {
        (void)im_command_init_standard(&ctl->commands[c], alloc, kinds[c]);
        im_command_set_handlers(&ctl->commands[c], execute, ctl, executable, ctl);
    }
    (void)im_command_set_label(&ctl->commands[IM_TEXT_BOX_SELECT_ALL], "Select All"); /* as its menu says it, unlike the standard command */
    return true;
}

void im_text_box_destroy(im_text_box *tb) {
    if (!tb || !tb->alloc.free) return;
    if (tb->destroyed) *tb->destroyed = true;
    tb->focused = false;
    tell_host(tb);
    no_composition(tb);
    if (tb->para_valid) im_paragraph_destroy(&tb->para);
    im_edit_destroy(&tb->edit);
    im_scroll_view_destroy(&tb->view);
    im_peer_tree *tree = tb->peer_tree;
    const im_peer_id id = tb->peer_id;
    for (int c = 0; c < IM_TEXT_BOX_COMMANDS; c++) im_command_destroy(&tb->commands[c]);
    im_command commands[IM_TEXT_BOX_COMMANDS]; /* one that is being executed is put away when it returns */
    copy((char *)commands, (const char *)tb->commands, sizeof commands);
    *tb = (im_text_box){.peer_id = IM_PEER_NONE};
    copy((char *)tb->commands, (const char *)commands, sizeof commands);
    if (tree && id != IM_PEER_NONE && im_peer_is_alive(tree, id)) (void)im_peer_remove(tree, id);
}

void im_text_box_attach_node(im_text_box *tb, im_node *node, const im_palette *window_palette) {
    if (!tb) return;
    tb->node = node;
    if (node) im_engine_node_configure_focusable(node, true, false); /* UseSystemFocusVisuals is off: its own border tells the focus */
    im_engine_states_set_resource_context(&tb->sm, node, window_palette);
    im_engine_states_set_resource_context(&tb->clear_sm, node, window_palette);
}

void im_text_box_set_font(im_text_box *tb, const im_font *font, im_fixed size) {
    if (!tb) return;
    tb->font = font;
    (void)im_font_family(font, tb->family, sizeof tb->family);
    tb->font_size = size > 0 ? size : own_font_size(tb);
    if (!font && tb->para_valid) {
        im_paragraph_destroy(&tb->para);
        tb->para_valid = false;
    }
    place_all(tb, 0u);
}

void im_text_box_set_fallback(im_text_box *tb, const im_font_fallback *fallback) {
    if (!tb) return;
    tb->fallback = fallback;
    place_all(tb, 0u);
}

/* False when the box is gone after it: whoever listens to its peer may end it. */
static bool tell_peer(im_text_box *tb) {
    im_peer_info info;
    if (!has_peer(tb) || im_peer_get_info(tb->peer_tree, tb->peer_id, &info) != IM_PEER_OK) return true;
    uint32_t flags = info.state_flags & ~(uint32_t)(IM_PEER_STATE_ENABLED | IM_PEER_STATE_READONLY);
    flags |= (usable(tb) ? IM_PEER_STATE_ENABLED : 0u) | (tb->edit.read_only ? IM_PEER_STATE_READONLY : 0u);
    watch w;
    begin(tb, &w);
    (void)im_peer_set_state_flags(tb->peer_tree, tb->peer_id, flags);
    if (!w.gone && has_peer(tb)) { /* the peer alone may be gone too */
        if (tb->focused) (void)im_peer_set_focus(tb->peer_tree, tb->peer_id);
        else if (tb->peer_tree->focused_peer == tb->peer_id) (void)im_peer_set_focus(tb->peer_tree, IM_PEER_NONE);
    }
    return still_there(tb, &w);
}

void im_text_box_set_labels(im_text_box *tb, const char *header, const char *placeholder, const char *description) {
    if (!tb) return;
    tb->header = header;
    tb->placeholder = placeholder;
    tb->description = description;
    place_all(tb, 0u);
    if (!has_peer(tb)) return;
    /* TextBoxAutomationPeer_Partial.cpp: a box without a header is named by its placeholder. */
    const char *name = header && header[0] ? header : placeholder;
    watch w;
    begin(tb, &w);
    (void)im_peer_set_header(tb->peer_tree, tb->peer_id, name ? name : "", length(name));
    if (!w.gone && has_peer(tb)) (void)im_peer_set_help_text(tb->peer_tree, tb->peer_id, tb->description ? tb->description : "", length(tb->description));
    (void)still_there(tb, &w);
}

static im_edit_result put_text(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms) {
    before was = stand(tb);
    was.put_back = true;
    no_composition(tb);
    const im_edit_result result = im_edit_set_text(&tb->edit, utf8 ? utf8 : "", len);
    if (result == IM_EDIT_OVERTAKEN) return result;
    was.refused = result == IM_EDIT_REFUSED;
    if (result == IM_EDIT_CHANGED) tb->set_casing = tb->edit.casing;
    tb->affinity = IM_CARET_LEADING;
    tb->has_preferred_x = false;
    bool alive;
    if (result == IM_EDIT_CHANGED || was.refused) (void)settle(tb, was, !was.refused, true, now_ms, &alive);
    else place_all(tb, now_ms);
    return result;
}

bool im_text_box_set_text(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms) {
    if (!tb || (!utf8 && len) || len > IM_EDIT_LONGEST || !im_edit_is_text(utf8, len)) return false;
    const im_edit_result result = put_text(tb, utf8, len, now_ms);
    return result != IM_EDIT_NO_MEMORY && result != IM_EDIT_REFUSED;
}

bool im_text_box_put(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms) {
    if (!tb || (!utf8 && len) || len > IM_EDIT_LONGEST || tb->edit.read_only || !im_edit_is_text(utf8, len) || !keep_composition(tb, now_ms)) return false;
    const before was = stand(tb);
    const im_edit_result result = im_edit_put(&tb->edit, utf8, len);
    bool alive;
    if (result == IM_EDIT_CHANGED) {
        tb->affinity = IM_CARET_LEADING;
        tb->has_preferred_x = false;
        (void)settle(tb, was, true, true, now_ms, &alive);
    }
    return result != IM_EDIT_NO_MEMORY && result != IM_EDIT_REFUSED;
}

/* Where a place of the text with what is composed is once that has gone in, of which a limit, a case or the program's rule may have
   left another length: behind it the letters are the same ones as before. */
static uint32_t place_after(uint32_t place, uint32_t from, uint32_t end, uint32_t shown, uint32_t len) {
    if (place <= from) return place;
    const uint32_t rest = shown - (place > end ? place : end);
    const uint32_t behind = len > rest ? len - rest : 0u;
    return place >= end || place > behind ? behind : place;
}

void im_text_box_select(im_text_box *tb, uint32_t anchor, uint32_t active) {
    if (!tb) return;
    if (tb->composed_len) {
        const uint32_t from = tb->composed_at, end = from + tb->composed_len, shown = shown_len(tb);
        if (!keep_composition(tb, tb->blink.last_activity_ms)) return;
        anchor = place_after(anchor < shown ? anchor : shown, from, end, shown, tb->edit.len);
        active = place_after(active < shown ? active : shown, from, end, shown, tb->edit.len);
    }
    const before was = stand(tb);
    bool alive;
    im_edit_select(&tb->edit, anchor, active);
    tb->affinity = IM_CARET_LEADING;
    tb->has_preferred_x = false;
    (void)settle(tb, was, false, true, tb->blink.last_activity_ms, &alive);
}

void im_text_box_selection_utf16(const im_text_box *tb, uint32_t *out_start, uint32_t *out_length) {
    const uint32_t start = tb ? im_edit_units(tb->edit.text, im_edit_start(&tb->edit)) : 0u;
    if (out_start) *out_start = start;
    if (out_length) *out_length = tb ? im_edit_units(tb->edit.text, im_edit_end(&tb->edit)) - start : 0u;
}

void im_text_box_set_lines(im_text_box *tb, bool many_lines, bool wrap, uint32_t now_ms) {
    if (!tb) return;
    tb->edit.many_lines = many_lines;
    tb->edit.wraps = tb->wrap = wrap;
    (void)im_state_common(tb, now_ms);
    place_all(tb, now_ms);
}

void im_text_box_set_enabled(im_text_box *tb, bool enabled, uint32_t now_ms) {
    if (!tb) return;
    tb->is_enabled = enabled;
    if (tb->node) im_engine_node_set_enabled(tb->node, enabled);
    im_scroll_view_set_enabled(&tb->view, enabled, now_ms);
    if (!enabled) {
        let_go(tb);
        take_back(tb, now_ms);
        tb->pointer_over = false;
        if (tb->focused && !set_focus(tb, false, now_ms)) return;
    }
    (void)im_state_common(tb, now_ms);
    if (tell_peer(tb)) tell_commands(tb, false);
}

void im_text_box_set_read_only(im_text_box *tb, bool read_only, uint32_t now_ms) {
    if (!tb) return;
    tb->edit.read_only = read_only;
    if (read_only) no_composition(tb);
    (void)im_state_common(tb, now_ms);
    place_all(tb, now_ms);
    if (tell_peer(tb)) tell_commands(tb, false);
}

bool im_text_box_set_density(im_text_box *tb, int density) {
    if (!tb || density < 0 || density > 1) return false;
    tb->density = density;
    place_all(tb, 0u);
    return true;
}

bool im_text_box_set_align(im_text_box *tb, im_text_box_align align) {
    if (!tb || (unsigned)align > IM_TEXT_BOX_JUSTIFY) return false;
    tb->align = align;
    place_all(tb, 0u);
    return true;
}

void im_text_box_set_rtl(im_text_box *tb, bool rtl) {
    if (!tb) return;
    tb->flow_rtl = rtl;
    im_scroll_view_set_rtl(&tb->view, rtl);
    for (int i = 0; tb->has_bars && i < 2; i++) im_scroll_bar_set_rtl(&tb->bars[i], rtl);
    place_all(tb, 0u);
}

void im_text_box_set_tail(im_text_box *tb, im_fixed tail, im_fixed clear_least) {
    if (!tb) return;
    tb->tail = tail > 0 ? tail : 0;
    tb->clear_least = clear_least > 0 ? clear_least : 0;
    place_all(tb, 0u);
}

void im_text_box_set_text_scale(im_text_box *tb, im_fixed scale) {
    if (!tb) return;
    tb->text_scale = scale < IM_ONE ? IM_ONE : scale > 3 * IM_ONE ? 3 * IM_ONE : scale;
    place_all(tb, 0u);
}

/* False when the box is gone after it. */
static bool set_focus(im_text_box *tb, bool focused, uint32_t now_ms) {
    const bool had = tb->focused;
    tb->focused = focused && usable(tb);
    if (!tb->focused) {
        let_go(tb);
        tb->grippers = false;
        if (!keep_composition(tb, now_ms)) return false;
    }
    im_caret_blink_set_focus(&tb->blink, tb->host, tb->focused, now_ms);
    (void)im_state_common(tb, now_ms);
    /* The caret comes back into sight with the focus (CTextBoxBase::RaisePendingBringLastVisibleRectIntoView), also from behind the button
       that comes with it. Under a press the text stays where it is. */
    if (tb->focused && !had && !tb->focus_by_press) reveal(tb, now_ms);
    tell_host(tb);
    if (!tell_peer(tb)) return false;
    watch w;
    begin(tb, &w);
    tell_commands(tb, tb->focused);
    return still_there(tb, &w);
}

void im_text_box_set_focus(im_text_box *tb, bool focused, uint32_t now_ms) {
    if (tb) (void)set_focus(tb, focused, now_ms);
}

bool im_text_box_set_hover(im_text_box *tb, bool hovered, uint32_t now_ms) {
    if (!tb) return false;
    tb->pointer_over = hovered;
    if (!hovered) tb->clear_over = false;
    return im_state_common(tb, now_ms);
}

void im_text_box_set_bars(im_text_box *tb, im_scroll_bar_visibility across, im_scroll_bar_visibility down, uint32_t now_ms) {
    if (!tb) return;
    im_palette palette;
    const bool wanted = across != IM_SCROLL_BAR_HIDDEN || down != IM_SCROLL_BAR_HIDDEN;
    tb->view.bar_visibility[0] = across;
    tb->view.bar_visibility[1] = down;
    if (wanted && !tb->has_bars && im_engine_states_palette(&tb->sm, &palette)) {
        for (int i = 0; i < 2; i++) {
            im_scroll_bar_init(&tb->bars[i], &palette, i == IM_SCROLLER_X);
            tb->bars[i].scrolled = scrolled;
            tb->bars[i].ctx = tb;
            im_scroll_bar_set_rtl(&tb->bars[i], tb->flow_rtl);
            im_scroll_bar_set_reduced_motion(&tb->bars[i], tb->view.scroller.reduced_motion, now_ms);
            im_scroll_bar_set_always_show(&tb->bars[i], !tb->view.auto_hide, now_ms);
        }
        tb->has_bars = true;
    } else if (!wanted) {
        tb->has_bars = false;
    }
    place_all(tb, now_ms);
}

void im_text_box_set_appearance(im_text_box *tb, const im_appearance *look, uint32_t now_ms) {
    if (!tb || !look) return;
    im_scroll_view_set_reduced_motion(&tb->view, look->reduced_animation);
    im_scroll_view_set_auto_hide(&tb->view, !look->always_show_scroll_bars, now_ms);
    for (int i = 0; tb->has_bars && i < 2; i++) {
        im_scroll_bar_set_reduced_motion(&tb->bars[i], look->reduced_animation, now_ms);
        im_scroll_bar_set_always_show(&tb->bars[i], look->always_show_scroll_bars, now_ms);
    }
    (void)im_text_box_set_palette(tb, &look->palette, now_ms);
    im_text_box_set_text_scale(tb, (im_fixed)((int64_t)look->text_scale_percent * IM_ONE / 100));
}

bool im_text_box_set_palette(im_text_box *tb, const im_palette *window_palette, uint32_t now_ms) {
    if (!tb || !window_palette || (unsigned)window_palette->theme > IM_THEME_HIGH_CONTRAST) return false;
    bool did = im_engine_states_refresh_theme(&tb->sm, window_palette, now_ms);
    did = im_engine_states_refresh_theme(&tb->clear_sm, window_palette, now_ms) || did;
    did = im_scroll_view_set_palette(&tb->view, window_palette, now_ms) || did;
    for (int i = 0; tb->has_bars && i < 2; i++) did = im_scroll_bar_set_palette(&tb->bars[i], window_palette, now_ms) || did;
    im_caret_blink_refresh_rate(&tb->blink, tb->host, now_ms);
    place_all(tb, now_ms);
    return did;
}

im_fixed im_text_box_height(im_text_box *tb, im_fixed width, im_fixed scale) {
    if (!tb) return 0;
    if (tb->para_scale != scale) tb->para_scale = scale > 0 ? scale : IM_ONE;
    tb->measured = true;
    const im_palette palette = own_palette(tb);
    const im_fixed *pad = padding(tb, &palette), *edge = im_value(&palette, IM_VALUE_TextControlBorderThemeThickness);
    const im_fixed *over = im_value(&palette, IM_VALUE_TextBoxTopHeaderMargin);
    const im_fixed least = tb->density ? COMPACT_HEIGHT : im_value(&palette, IM_VALUE_TextControlThemeMinHeight)[0];
    int64_t high = 0;
    if (lay_text(tb, scaled(width - pad[0] - pad[2] - edge[0] - edge[2], tb->para_scale))) high = to_dip(tb, whole(tb->para.height));
    high += pad[1] + pad[3] + edge[1] + edge[3];
    if (high < least) high = least;
    const im_fixed header = label_height(tb, tb->header, width, tb->para_scale);
    if (header) high += (int64_t)header + over[1] + over[3];
    return fit(high + label_height(tb, tb->description, width, tb->para_scale));
}

im_fixed im_text_box_width(im_text_box *tb, im_fixed scale) {
    if (!tb) return 0;
    if (tb->para_scale != scale) tb->para_scale = scale > 0 ? scale : IM_ONE;
    tb->measured = true;
    const im_palette palette = own_palette(tb);
    const im_fixed *pad = padding(tb, &palette), *edge = im_value(&palette, IM_VALUE_TextControlBorderThemeThickness);
    const im_fixed least = im_value(&palette, IM_VALUE_TextControlThemeMinWidth)[0];
    int64_t wide = 0;
    const bool wrap = tb->wrap;
    tb->wrap = false;
    if (lay_text(tb, IM_ONE))
        for (uint32_t i = 0; i < tb->para.line_count; i++)
            if (tb->para.lines[i].full_width > wide) wide = tb->para.lines[i].full_width;
    tb->wrap = wrap;
    wide = wide ? to_dip(tb, wide) + IM_ONE : 0; /* and the caret after it */
    if (!tb->edit.len && label_width(tb, tb->placeholder, tb->para_scale) > wide) wide = label_width(tb, tb->placeholder, tb->para_scale);
    wide += pad[0] + pad[2] + edge[0] + edge[2];
    if (tb->clear_visible && wide > 5 * (int64_t)tb->font_size) wide += tb->parts.clear.right - tb->parts.clear.left;
    const im_fixed over = label_width(tb, tb->header, tb->para_scale), under = label_width(tb, tb->description, tb->para_scale);
    if (over > wide) wide = over;
    if (under > wide) wide = under;
    return fit(wide < least ? least : (wide + IM_ONE - 1) & ~(int64_t)(IM_ONE - 1));
}

static void lay_out(im_text_box *tb, im_rect bounds, im_fixed scale, uint32_t now_ms) {
    const bool again = tb->para_scale != scale || !same_rect(tb->bounds, bounds) || tb->para_stale || !tb->para_valid || tb->measured;
    tb->measured = false;
    tb->bounds = bounds;
    tb->para_scale = scale > 0 ? scale : IM_ONE;
    if (im_state_common(tb, now_ms) || again) place_all(tb, now_ms);
}

void im_text_box_layout(im_text_box *tb, im_rect bounds, im_fixed scale, uint32_t now_ms) {
    if (!tb) return;
    lay_out(tb, bounds, scale, now_ms);
    watch w;
    begin(tb, &w);
    if (has_peer(tb)) (void)im_peer_set_bounds(tb->peer_tree, tb->peer_id, bounds);
    if (!still_there(tb, &w)) return;
    im_peer_info info; /* a part of the window that holds it may have been switched off or on */
    if (has_peer(tb) && im_peer_get_info(tb->peer_tree, tb->peer_id, &info) == IM_PEER_OK &&
        usable(tb) != ((info.state_flags & IM_PEER_STATE_ENABLED) != 0u)) (void)tell_peer(tb);
}

/* ---- Time. ---- */

static int64_t beyond(im_fixed at, im_fixed from, im_fixed to) {
    return at < from ? (int64_t)at - from : at > to ? (int64_t)at - to : 0;
}

/* A mouse that is held outside of the text draws it along, the faster the farther it is. */
static bool drag_on(im_text_box *tb, uint32_t now_ms) {
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    const im_scroller_axis *a = tb->view.scroller.axis;
    if (!tb->selecting || now_ms - tb->drag_ms < SCROLL_MS) return false;
    tb->drag_ms = now_ms;
    int64_t by[2] = {beyond(tb->drag_x, seen.left, seen.right), beyond(tb->drag_y, seen.top, seen.bottom)};
    for (int i = 0; i < 2; i++) by[i] = by[i] * 3 / 10; /* as fast as the recorded one: 200 units in 0.44 s from 69 beyond the edge */
    if (!by[0] && !by[1]) return false;
    if (tb->flow_rtl) by[0] = -by[0];
    const int64_t to[2] = {tb->base[0] + a[0].offset + by[0], tb->base[1] + a[1].offset + by[1]};
    if (!stand_at(tb, to, now_ms)) return false;
    (void)drag_to(tb, tb->drag_x, tb->drag_y, now_ms);
    return true;
}

static bool beyond_edge(const im_text_box *tb) {
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    return tb->selecting && (tb->drag_x < seen.left || tb->drag_x > seen.right || tb->drag_y < seen.top || tb->drag_y > seen.bottom);
}

bool im_text_box_step(im_text_box *tb, uint32_t now_ms) {
    if (!tb) return false;
    bool dirty = false, gone = false, *outer = tb->destroyed;
    (void)im_caret_blink_step(&tb->blink, now_ms, &dirty, NULL, NULL, NULL);
    const im_fixed x = tb->view.scroller.axis[0].offset, y = tb->view.scroller.axis[1].offset;
    (void)im_scroll_view_step(&tb->view, now_ms);
    if (x != tb->view.scroller.axis[0].offset || y != tb->view.scroller.axis[1].offset) {
        place_text(tb, now_ms);
        dirty = true;
    }
    for (int i = 0; tb->has_bars && i < 2; i++) dirty = im_scroll_bar_step(&tb->bars[i], now_ms) || im_engine_states_is_animating(&tb->bars[i].sm, now_ms) || dirty;
    if (tb->has_bars) place_bars(tb, now_ms);
    dirty = dirty || im_engine_states_is_animating(&tb->sm, now_ms) || im_engine_states_is_animating(&tb->clear_sm, now_ms);
    tb->destroyed = &gone;
    dirty = drag_on(tb, now_ms) || dirty;
    if (!gone && tb->touching && !tb->held && !tb->clear_pressed && now_ms - tb->drag_ms >= HOLD_MS) {
        tb->held = true; /* it asks for the menu when it goes, and leaves the text as it is: it is no finger that scrolls any more */
        const im_input_event left = {.kind = IM_INPUT_POINTER_CANCEL, .device = IM_DEVICE_TOUCH, .pointer_id = tb->pointer_id, .timestamp_ms = now_ms};
        (void)im_scroll_view_on_event(&tb->view, &left, tb->para_scale);
    }
    if (gone) {
        if (outer) *outer = true;
        return true;
    }
    tb->destroyed = outer;
    return dirty;
}

bool im_text_box_next_delay_ms(const im_text_box *tb, uint32_t now_ms, uint32_t *out_delay_ms) {
    if (!tb || !out_delay_ms) return false;
    uint32_t best = UINT32_MAX, ms = 0;
    if (im_caret_blink_next_delay_ms(&tb->blink, now_ms, &ms)) best = ms;
    const im_scroller *s = &tb->view.scroller;
    const bool moves = s->axis[0].motion != IM_SCROLLER_REST || s->axis[1].motion != IM_SCROLLER_REST;
    const bool bars = tb->has_bars && (tb->view.hiding || bar_held(tb) || im_engine_states_is_animating(&tb->view.sm, now_ms) ||
                                       im_engine_states_is_animating(&tb->bars[0].sm, now_ms) || im_engine_states_is_animating(&tb->bars[1].sm, now_ms));
    if ((moves || bars || im_engine_states_is_animating(&tb->sm, now_ms) || im_engine_states_is_animating(&tb->clear_sm, now_ms)) && best > 16u) best = 16u;
    const uint32_t waits = beyond_edge(tb) ? SCROLL_MS : tb->touching && !tb->held && !tb->clear_pressed ? HOLD_MS : 0u;
    if (waits) {
        const uint32_t past = now_ms - tb->drag_ms, left = past >= waits ? 0u : waits - past;
        if (left < best) best = left;
    }
    if (best == UINT32_MAX) return false;
    *out_delay_ms = best;
    return true;
}

/* ---- Painting. ---- */

static void draw_label(const im_text_box *tb, im_surface *surface, const char *s, im_rect at, bool wraps, uint32_t argb) {
    if (!tb->font || !s || !s[0] || at.right <= at.left) return;
    const im_fixed scale = surface->scale;
    im_text_style style = label_style(tb, at.right - at.left, scale, wraps, argb);
    style.max_width = scaled(at.right - at.left, scale); /* one line needs it too, to stand on the right */
    im_text_layout layout;
    if (!im_text_layout_build(&layout, tb->alloc, s, length(s), &style)) return;
    (void)im_text_layout_draw(surface, tb->alloc, &layout, &style, fit(whole(scaled(at.left, scale))), fit(whole(scaled(at.top, scale))));
    im_text_layout_destroy(&layout);
}

/* A line below each clause of what is being composed, thicker below the one that is converted now, with a gap between two. */
static void draw_composition(const im_text_box *tb, im_surface *surface, int64_t x, int64_t y, uint32_t argb) {
    const im_fixed line = caret_width(tb);
    for (size_t i = 0; i < tb->clause_count; i++) {
        const im_composition_clause *c = &tb->clauses[i];
        uint32_t n = 0;
        const im_caret_pos a = {tb->composed_at + c->start, IM_CARET_LEADING}, b = {tb->composed_at + c->end, IM_CARET_TRAILING};
        if (!im_caret_selection_rects(&tb->para, a, b, NULL, 0u, &n) || !n) continue;
        im_caret_sel_rect *r = tb->alloc.alloc(tb->alloc.ctx, n * sizeof *r);
        if (!r) return;
        if (im_caret_selection_rects(&tb->para, a, b, r, n, &n)) {
            for (uint32_t k = 0; k < n; k++) {
                const im_fixed bottom = fit(whole(r[k].y + y + r[k].height)), high = c->target ? 2 * line : line, gap = r[k].width > 4 * (int64_t)line && tb->clause_count > 1u ? line : 0;
                im_fill_argb(surface, (im_rect){fit(r[k].x + x + gap), bottom - high, fit(r[k].x + x + r[k].width - gap), bottom}, (im_radii){0}, argb);
            }
        }
        tb->alloc.free(tb->alloc.ctx, r, n * sizeof *r);
    }
}

static void draw_text(im_text_box *tb, im_surface *surface, uint32_t now_ms) {
    const im_edit *e = &tb->edit;
    const im_palette *palette = &surface->palette;
    const im_fixed scale = surface->scale;
    const uint32_t ink = im_engine_states_sample_color(&tb->sm, "ContentElement", "Foreground", now_ms,
                                                       im_brush_over(palette, IM_BRUSH_TextControlForeground, 0, IM_ONE, scale));
    im_layer_ctx own;
    const bool lent = !surface->layers && im_layer_init(&own, surface, tb->alloc, 0u);
    const bool clipped = im_scroll_view_begin(&tb->view, surface);
    if (!e->len && !tb->composed_len) {
        const uint32_t faint = im_engine_states_sample_color(&tb->sm, "PlaceholderTextContentPresenter", "Foreground", now_ms,
                                                             im_brush_over(palette, IM_BRUSH_TextControlPlaceholderForeground, 0, IM_ONE, scale));
        draw_label(tb, surface, tb->placeholder, im_scroll_view_viewport(&tb->view), tb->wrap, faint);
    }
    if (current(tb)) {
        int64_t x, y;
        text_origin(tb, &x, &y);
        const uint32_t start = im_edit_start(e), end = im_edit_end(e);
        const bool selected = start != end && tb->focused && !tb->composed_len;
        for (uint32_t i = 0; i < tb->para.run_count; i++) tb->para.runs[i].color = ink;
        if (selected) {
            const uint32_t fill = im_brush_over(palette, IM_BRUSH_TextControlSelectionHighlightColor, 0, IM_ONE, scale);
            (void)im_caret_draw_selection(surface, &tb->para, (im_caret_pos){start, IM_CARET_LEADING}, (im_caret_pos){end, IM_CARET_TRAILING}, x, y, fill);
        }
        (void)im_paragraph_draw_part(surface, tb->alloc, &tb->para, x, y, selected ? start : 0u, selected ? end : 0u,
                                     im_brush_over(palette, IM_BRUSH_TextOnAccentFillColorSelectedTextBrush, 0, IM_ONE, scale));
        if (tb->composed_len) draw_composition(tb, surface, x, y, ink);
        im_caret_rect r;
        if (tb->focused && tb->blink.visible && !selected && caret_at(tb, caret_pos(tb), &r)) {
            const im_fixed left = fit(whole(r.x + x)), top = fit(whole(r.y + y));
            im_fill_argb(surface, (im_rect){left, top, left + r.width, top + r.height}, (im_radii){0}, ink);
        }
    }
    im_scroll_view_end(&tb->view, surface, clipped, now_ms);
    if (lent) im_layer_destroy(&own);
}

static void draw_clear(im_text_box *tb, im_surface *surface, uint32_t now_ms) {
    const im_fixed scale = surface->scale;
    const im_palette *palette = &surface->palette;
    const im_fixed *margin = im_value(palette, IM_VALUE_TextBoxInnerButtonMargin);
    const im_fixed before = tb->flow_rtl ? margin[2] : margin[0], after = tb->flow_rtl ? margin[0] : margin[2];
    const im_rect inner = {tb->parts.clear.left + before, tb->parts.clear.top + margin[1], tb->parts.clear.right - after, tb->parts.clear.bottom - margin[3]};
    const im_rect at = px_rect(inner, scale);
    const im_fixed *corner = im_value(palette, IM_VALUE_ControlCornerRadius);
    const im_radii round = {scaled(corner[0], scale), scaled(corner[1], scale), scaled(corner[2], scale), scaled(corner[3], scale)};
    const uint32_t fill = im_engine_states_sample_color(&tb->clear_sm, "ButtonLayoutGrid", "Background", now_ms,
                                                        im_brush_over(palette, IM_BRUSH_TextControlButtonBackground, 0, IM_ONE, scale));
    const uint32_t line = im_engine_states_sample_color(&tb->clear_sm, "ButtonLayoutGrid", "BorderBrush", now_ms,
                                                        im_brush_over(palette, IM_BRUSH_TextControlButtonBorderBrush, 0, IM_ONE, scale));
    const uint32_t ink = im_engine_states_sample_color(&tb->clear_sm, "GlyphElement", "Foreground", now_ms,
                                                       im_brush_over(palette, IM_BRUSH_TextControlButtonForeground, 0, IM_ONE, scale));
    if (fill >> 24) im_fill_argb(surface, at, round, fill);
    if (line >> 24) im_stroke_argb(surface, at, round, scaled(im_value(palette, IM_VALUE_TextControlBorderThemeThickness)[0], scale), line);
    const im_fixed size = im_value(palette, IM_VALUE_TextBoxIconFontSize)[0], x = inner.left + (inner.right - inner.left - size) / 2,
                   y = inner.top + (inner.bottom - inner.top - size) / 2;
    const im_rect sign = {x, y, x + size, y + size};
    const uint32_t shown = im_text_ink(surface, ink, usable(tb)); /* WinUI's sign is a letter of its symbol font */
    im_text_plate(surface, px_rect(sign, scale));
    (void)im_icon_draw(surface, tb->alloc, IM_ICON_DISMISS, IM_ICON_REGULAR, sign, shown, shown, false);
}

static void disc(im_surface *surface, im_fixed x, im_fixed y, im_fixed size, uint32_t argb) {
    const im_fixed half = size / 2;
    im_fill_argb(surface, (im_rect){x - half, y - half, x + half, y + half}, (im_radii){half, half, half, half}, argb);
}

static void draw_grips(const im_text_box *tb, im_surface *surface) {
    const im_fixed scale = surface->scale;
    const uint32_t line = im_brush_over(&surface->palette, IM_BRUSH_TextControlSelectionHighlightColor, 0, IM_ONE, scale);
    const uint32_t fill = im_brush_over(&surface->palette, IM_BRUSH_TextOnAccentFillColorSelectedTextBrush, 0, IM_ONE, scale);
    for (int i = 1; i <= 2; i++) {
        im_rect at;
        im_fixed x, y;
        if (!grip_place(tb, i == 2, &at, &x, &y)) continue;
        x = scaled(x, scale), y = scaled(y, scale);
        const im_fixed half = scaled(GRIP_LINE, scale) / 2;
        im_fill_argb(surface, (im_rect){x - half, scaled(at.top, scale), x + half, y}, (im_radii){0}, line);
        disc(surface, x, y, scaled(GRIP_DISC, scale), fill);
        disc(surface, x, y, scaled(GRIP_RING, scale), line);
        disc(surface, x, y, scaled(GRIP_RING - 2 * GRIP_LINE, scale), fill);
    }
}

void im_text_box_draw(im_text_box *tb, im_surface *surface, uint32_t now_ms) {
    if (!tb || !surface || !surface->pixels || surface->scale <= 0) return;
    const im_palette *palette = &surface->palette;
    const im_fixed scale = surface->scale;
    if (scale != tb->para_scale || tb->measured) lay_out(tb, tb->bounds, scale, now_ms);
    const bool on = usable(tb);
    draw_label(tb, surface, tb->header, tb->parts.header, true, im_engine_states_sample_color(&tb->sm, "HeaderContentPresenter", "Foreground", now_ms,
               im_brush_over(palette, IM_BRUSH_TextControlHeaderForeground, 0, IM_ONE, scale)));
    /* The style leaves the description as it is. In high contrast Windows gives each text of a control that is off the colour for that. */
    const bool gray = !on && palette->theme == IM_THEME_HIGH_CONTRAST;
    draw_label(tb, surface, tb->description, tb->parts.description, true,
               im_brush_over(palette, gray ? IM_BRUSH_TextControlHeaderForegroundDisabled : IM_BRUSH_SystemControlDescriptionTextForegroundBrush, 0, IM_ONE, scale));

    const im_rect box = px_rect(tb->parts.box, scale);
    const im_fixed *corner = im_value(palette, IM_VALUE_ControlCornerRadius);
    const im_radii round = {scaled(corner[0], scale), scaled(corner[1], scale), scaled(corner[2], scale), scaled(corner[3], scale)};
    const im_fixed *edge = im_value(palette, on && tb->focused ? IM_VALUE_TextControlBorderThemeThicknessFocused : IM_VALUE_TextControlBorderThemeThickness);
    im_fixed e[4];
    for (int i = 0; i < 4; i++) e[i] = edge[i] > 0 && whole(scaled(edge[i], scale)) < IM_ONE ? IM_ONE : fit(whole(scaled(edge[i], scale)));
    const uint32_t fill = im_engine_states_sample_color(&tb->sm, "BorderElement", "Background", now_ms,
                                                        im_brush_over(palette, IM_BRUSH_TextControlBackground, 0, IM_ONE, scale));
    const im_fixed in = e[0] / 2;
    im_fill_argb(surface, (im_rect){box.left + e[0], box.top + e[1], box.right - e[2], box.bottom - e[0]}, im_grow(round, -in), fill);
    /* The line is a gradient, which the states name and only a brush can draw. */
    im_stroke_edges(surface, box, round, e[0], e[1], e[2], e[3], !on ? IM_BRUSH_TextControlBorderBrushDisabled : tb->focused ? IM_BRUSH_TextControlBorderBrushFocused
                    : tb->pointer_over ? IM_BRUSH_TextControlBorderBrushPointerOver : IM_BRUSH_TextControlBorderBrush);
    draw_text(tb, surface, now_ms);
    for (int i = 0; tb->has_bars && i < 2; i++) (void)im_scroll_bar_draw(&tb->bars[i], surface, tb->alloc, now_ms);
    if (tb->clear_visible) draw_clear(tb, surface, now_ms);
    draw_grips(tb, surface);
}

/* ---- Automation. ---- */

static im_peer_result peer_value(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, char *buf, size_t cap, size_t *out_len) {
    (void)tree;
    (void)peer;
    const im_text_box *tb = ctx;
    if (!tb) return IM_PEER_ERR_INVALID;
    (void)im_peer_copy_utf8(buf, cap, tb->edit.text, tb->edit.len, out_len);
    for (size_t i = 0; buf && i < cap && buf[i]; i++)
        if (buf[i] == '\n') buf[i] = '\r'; /* as WinUI ends a line */
    return IM_PEER_OK;
}

/* What a client reads is what stands on the screen, with what an input method has not committed yet; so each place here is one of the shown text. */
static im_peer_result peer_document(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, char *buf, size_t cap, size_t *out_len) {
    const im_text_box *tb = ctx;
    if (!tb || !tb->composed_len) return peer_value(tree, peer, ctx, buf, cap, out_len);
    uint32_t len;
    bool owned;
    char *text = shown_text(tb, &len, &owned);
    if (!text) return IM_PEER_ERR_NO_MEMORY;
    (void)im_peer_copy_utf8(buf, cap, text, len, out_len);
    tb->alloc.free(tb->alloc.ctx, text, (size_t)len + 1u);
    for (size_t i = 0; buf && i < cap && buf[i]; i++)
        if (buf[i] == '\n') buf[i] = '\r';
    return IM_PEER_OK;
}

static im_peer_result peer_version(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint64_t *out) {
    (void)tree;
    (void)peer;
    const im_text_box *tb = ctx;
    if (!tb || !out) return IM_PEER_ERR_INVALID;
    *out = (uint64_t)tb->edit.turn << 32 | tb->composed_turn;
    return IM_PEER_OK;
}

static im_peer_result peer_read_only(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, bool *out) {
    (void)tree;
    (void)peer;
    const im_text_box *tb = ctx;
    if (!tb || !out) return IM_PEER_ERR_INVALID;
    *out = tb->edit.read_only;
    return IM_PEER_OK;
}

static im_peer_result peer_set_value(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, const char *utf8, size_t len) {
    im_text_box *tb = ctx;
    if (!tb || (!utf8 && len)) return IM_PEER_ERR_INVALID;
    if (!usable(tb)) return IM_PEER_ERR_DISABLED;
    if (tb->edit.read_only) return IM_PEER_ERR_READONLY;
    if (len > IM_EDIT_LONGEST) return IM_PEER_ERR_NO_MEMORY;
    if (!im_edit_is_text(utf8, len)) return IM_PEER_ERR_INVALID;
    if (tb->edit.max_length && im_edit_units(utf8, len) > tb->edit.max_length) return IM_PEER_ERR_OUT_OF_RANGE;
    const im_peer_event_kind was = tb->quiet;
    tb->quiet = IM_PEER_EVENT_PROPERTY_CHANGED; /* of the value the tree tells itself */
    const im_edit_result result = put_text(tb, utf8, len, tb->blink.last_activity_ms);
    if (im_peer_is_alive(tree, peer)) tb->quiet = was;
    /* What the program's own rule put there instead stands for what the client asked. */
    return result == IM_EDIT_NO_MEMORY ? IM_PEER_ERR_NO_MEMORY : result == IM_EDIT_REFUSED ? IM_PEER_ERR_INVALID : IM_PEER_OK;
}

static im_peer_result peer_selection(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t *start, uint32_t *end) {
    (void)tree;
    (void)peer;
    const im_text_box *tb = ctx;
    if (!tb || !start || !end) return IM_PEER_ERR_INVALID;
    *start = tb->composed_len ? caret_pos(tb).byte_offset : im_edit_start(&tb->edit);
    *end = tb->composed_len ? *start : im_edit_end(&tb->edit);
    return IM_PEER_OK;
}

static im_peer_result peer_select(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t start, uint32_t end) {
    im_text_box *tb = ctx;
    if (!tb) return IM_PEER_ERR_INVALID;
    if (!usable(tb)) return IM_PEER_ERR_DISABLED;
    if (start > shown_len(tb) || end > shown_len(tb)) return IM_PEER_ERR_OUT_OF_RANGE;
    const im_peer_event_kind was = tb->quiet;
    tb->quiet = IM_PEER_EVENT_TEXT_SELECTION_CHANGED;
    im_text_box_select(tb, start, end); /* what is composed goes into the text first */
    if (!im_peer_is_alive(tree, peer)) return IM_PEER_ERR_REMOVED;
    tb->quiet = was;
    return tb->composed_len ? IM_PEER_ERR_NO_MEMORY : IM_PEER_OK;
}

/* For what a client asks about places: they have to be those of the text as it is. A box that was never laid out has none, and one whose text
   could not be laid out for want of memory says that, so that no answer is made up from what it had before. */
static im_peer_result placed(IM_CONTEXT void *ctx, im_text_box **out) {
    im_text_box *tb = *out = ctx;
    if (!tb || !tb->font || tb->para_scale <= 0) return IM_PEER_ERR_INVALID;
    if (tb->para_stale) place_all(tb, tb->blink.last_activity_ms);
    return current(tb) ? IM_PEER_OK : IM_PEER_ERR_NO_MEMORY;
}

/* The side at which a line stands, as lay_text has it: without a word of the program where its paragraph begins, and "right" is the end
   of a line in the direction of the box. */
static im_peer_text_alignment peer_side(const im_text_box *tb, bool from_right) {
    if (tb->align == IM_TEXT_BOX_CENTER) return IM_PEER_TEXT_CENTER;
    if (tb->align == IM_TEXT_BOX_JUSTIFY) return IM_PEER_TEXT_JUSTIFIED;
    if (tb->align == IM_TEXT_BOX_RIGHT) return tb->flow_rtl ? IM_PEER_TEXT_LEFT : IM_PEER_TEXT_RIGHT;
    return from_right ? IM_PEER_TEXT_RIGHT : IM_PEER_TEXT_LEFT;
}

/* Which way each byte of the text is read, 1 from the right, for a text that has both. The caller frees text_len bytes. NULL without memory. */
static uint8_t *peer_ways(const im_text_box *tb) {
    const im_paragraph *para = &tb->para;
    uint8_t *ways = tb->alloc.alloc(tb->alloc.ctx, para->text_len);
    if (!ways) return NULL;
    for (uint32_t i = 0u; i < para->text_len; i++) ways[i] = 2u;
    for (uint32_t i = 0u; i < para->line_count; i++) {
        const im_para_line *line = &para->lines[i];
        for (uint32_t g = 0u; g < line->glyph_count; g++) {
            const im_para_glyph *glyph = &para->glyphs[line->glyph_start + g];
            if (glyph->byte_offset < para->text_len) ways[glyph->byte_offset] = glyph->bidi_level & 1u;
        }
        /* What has no picture of its own belongs to what is before it, and a line end to its line. */
        const uint32_t next = i + 1u < para->line_count ? para->lines[i + 1u].byte_start : para->text_len;
        for (uint32_t at = line->byte_start; at < next; at++)
            if (ways[at] == 2u) ways[at] = at > line->byte_start && at < line->byte_end ? ways[at - 1u] : line->base_level & 1u;
    }
    return ways;
}

/* One look for the whole text, but for the side and the way of reading: a new run begins where a paragraph or a word has another one. */
static im_peer_result peer_runs(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_text_run *runs, uint32_t cap, uint32_t *count) {
    (void)tree;
    (void)peer;
    im_text_box *tb;
    const im_peer_result is_placed = placed(ctx, &tb);
    if (!tb || !count) return IM_PEER_ERR_INVALID;
    if (is_placed == IM_PEER_ERR_NO_MEMORY) return is_placed;
    const im_text_box *seen = is_placed == IM_PEER_OK ? tb : NULL; /* NULL: it has a look before it has a place */
    const uint32_t lines = seen ? seen->para.line_count : 0u;
    const im_palette palette = own_palette(tb);
    const bool from_right = lines ? seen->para.lines[0].base_level & 1u : tb->flow_rtl;
    im_peer_text_run run = {.font_name = tb->family, .alignment = peer_side(tb, from_right), .right_to_left = from_right,
        .font_size = fit((int64_t)tb->font_size * tb->text_scale / IM_ONE), .font_weight = 400,
        .background_argb = im_brush_over(&palette, IM_BRUSH_TextControlBackground, 0, IM_ONE, IM_ONE),
        .foreground_argb = im_engine_states_sample_color(&tb->sm, "ContentElement", "Foreground", tb->blink.last_activity_ms,
                                                         im_brush_over(&palette, IM_BRUSH_TextControlForeground, 0, IM_ONE, IM_ONE))};
    const uint32_t len = shown_len(tb);
    uint8_t *ways = lines && len && seen->para_both_ways ? peer_ways(seen) : NULL;
    if (lines && len && seen->para_both_ways && !ways) return IM_PEER_ERR_NO_MEMORY;
    if (ways) run.right_to_left = ways[0];
    uint32_t n = 0u; /* an empty text has the look that the first letter will have */
    bool room = true;
    for (uint32_t i = 0u; room && (i < lines || !i); i++) {
        const bool last = i + 1u >= lines;
        const bool side = lines ? seen->para.lines[i].base_level & 1u : from_right;
        const uint32_t next = last ? len : seen->para.lines[i + 1u].byte_start;
        for (uint32_t at = lines ? seen->para.lines[i].byte_start : 0u; at < next; at++) {
            const bool way = ways ? ways[at] : side;
            const im_peer_text_alignment stands = peer_side(tb, side);
            if (at && (way != run.right_to_left || stands != run.alignment)) {
                run.end = at;
                room = !runs || n < cap;
                if (!room) break;
                if (runs) runs[n] = run;
                n++;
                run.start = at;
            }
            run.right_to_left = way;
            run.alignment = stands;
            if (!ways) break; /* the whole line goes one way */
        }
    }
    if (ways) tb->alloc.free(tb->alloc.ctx, ways, len);
    run.end = len;
    if (!room || (runs && n >= cap)) return IM_PEER_ERR_OUT_OF_RANGE;
    if (runs) runs[n] = run;
    *count = n + 1u;
    return IM_PEER_OK;
}

static im_peer_result peer_line(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t at, uint32_t *start, uint32_t *end) {
    (void)tree;
    (void)peer;
    im_text_box *tb;
    const im_peer_result is_placed = placed(ctx, &tb);
    if (!start || !end) return IM_PEER_ERR_INVALID;
    if (is_placed != IM_PEER_OK) return is_placed;
    if (at > tb->para.text_len) return IM_PEER_ERR_OUT_OF_RANGE;
    uint32_t line = 0u;
    while (line + 1u < tb->para.line_count && tb->para.lines[line + 1u].byte_start <= at) line++;
    *start = tb->para.lines[line].byte_start;
    *end = line + 1u < tb->para.line_count ? tb->para.lines[line + 1u].byte_start : tb->para.text_len;
    return IM_PEER_OK;
}

/* How wide a space is in the text, in pixels. */
static int64_t space_width(const im_text_box *tb) {
    im_glyph_metrics space = {0};
    if (!im_font_glyph_metrics(tb->font, im_font_glyph_index(tb->font, ' '), &space)) return IM_ONE;
    return im_font_scale_units(tb->font, space.advance_width, scaled(scaled(tb->font_size, tb->text_scale), tb->para_scale));
}

static im_peer_result peer_rects(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t start, uint32_t end, im_rect *rects, uint32_t cap, uint32_t *count) {
    (void)tree;
    (void)peer;
    im_text_box *tb;
    const im_peer_result is_placed = placed(ctx, &tb);
    uint32_t n = 0;
    if (!count) return IM_PEER_ERR_INVALID;
    if (is_placed != IM_PEER_OK) return is_placed;
    *count = 0;
    if (start > end || end > tb->para.text_len) return IM_PEER_ERR_OUT_OF_RANGE;
    const im_caret_pos a = {start, IM_CARET_LEADING}, b = {end, IM_CARET_TRAILING};
    if (!im_caret_selection_rects(&tb->para, a, b, NULL, 0u, &n)) return IM_PEER_ERR_INVALID;
    if (!n) return IM_PEER_OK;
    im_caret_sel_rect *r = tb->alloc.alloc(tb->alloc.ctx, n * sizeof *r);
    if (!r) return IM_PEER_ERR_NO_MEMORY;
    const bool ok = im_caret_selection_rects(&tb->para, a, b, r, n, &n);
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    int64_t left, top;
    text_origin(tb, &left, &top);
    for (uint32_t i = 0; ok && i < n; i++) {
        /* A line end is as wide as a space for a client, so that its frame around an empty line can be seen. */
        const im_para_line *line = &tb->para.lines[r[i].line_index];
        if (line->hard_break_after && b.byte_offset > line->byte_end && (line->base_level & 1u ? !i || r[i - 1].line_index != r[i].line_index : i + 1 == n || r[i + 1].line_index != r[i].line_index)) {
            const int64_t space = space_width(tb);
            if (a.byte_offset >= line->byte_end || line->byte_start == line->byte_end) r[i].width = 0;
            if (line->base_level & 1u) r[i].x -= space;
            r[i].width += space;
        }
        im_rect at = {fit(to_dip(tb, r[i].x + left)), fit(to_dip(tb, r[i].y + top)), fit(to_dip(tb, r[i].x + left + r[i].width)), fit(to_dip(tb, r[i].y + top + r[i].height))};
        /* What is scrolled away has no place on the screen. */
        at = (im_rect){at.left > seen.left ? at.left : seen.left, at.top > seen.top ? at.top : seen.top, at.right < seen.right ? at.right : seen.right,
                       at.bottom < seen.bottom ? at.bottom : seen.bottom};
        if (at.right <= at.left || at.bottom <= at.top) continue;
        if (rects && *count < cap) rects[*count] = at;
        ++*count;
    }
    tb->alloc.free(tb->alloc.ctx, r, n * sizeof *r);
    return !ok ? IM_PEER_ERR_INVALID : rects && *count > cap ? IM_PEER_ERR_OUT_OF_RANGE : IM_PEER_OK;
}

static im_peer_result peer_from_point(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_fixed x, im_fixed y, uint32_t *at) {
    (void)tree;
    (void)peer;
    im_caret_pos pos;
    uint32_t character;
    im_text_box *tb;
    const im_peer_result is_placed = placed(ctx, &tb);
    if (is_placed != IM_PEER_OK) return is_placed;
    if (!at || !hit(tb, x, y, &pos, &character)) return IM_PEER_ERR_INVALID;
    *at = pos.byte_offset;
    if (*at < tb->para.text_len && tb->para.text[*at] == '\n') ++*at; /* past the last letter of a line WinUI gives the place behind its line end */
    return IM_PEER_OK;
}

static im_peer_result peer_caret(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t *at, bool *active) {
    (void)tree;
    (void)peer;
    const im_text_box *tb = ctx;
    if (!tb || !at || !active) return IM_PEER_ERR_INVALID;
    *at = caret_pos(tb).byte_offset;
    *active = tb->focused;
    return IM_PEER_OK;
}

static im_peer_result peer_seen(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t *start, uint32_t *end) {
    (void)tree;
    (void)peer;
    im_caret_pos from, to;
    uint32_t character;
    im_text_box *tb;
    const im_peer_result is_placed = placed(ctx, &tb);
    if (!start || !end) return IM_PEER_ERR_INVALID;
    if (is_placed != IM_PEER_OK) return is_placed;
    const im_rect seen = im_scroll_view_viewport(&tb->view);
    const im_fixed first = tb->flow_rtl ? seen.right - 1 : seen.left, last = tb->flow_rtl ? seen.left : seen.right - 1;
    if (seen.right <= seen.left || seen.bottom <= seen.top) { /* no place for a letter: nothing is seen */
        *start = *end = 0u;
        return IM_PEER_OK;
    }
    if (!hit(tb, first, seen.top, &from, &character) || !hit(tb, last, seen.bottom - 1, &to, &character)) return IM_PEER_ERR_INVALID;
    *start = from.byte_offset < to.byte_offset ? from.byte_offset : to.byte_offset;
    *end = from.byte_offset < to.byte_offset ? to.byte_offset : from.byte_offset;
    return IM_PEER_OK;
}

static im_peer_result peer_show(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t start, uint32_t end, bool at_top) {
    (void)tree;
    (void)peer;
    im_text_box *tb;
    const im_peer_result is_placed = placed(ctx, &tb);
    im_caret_rect r;
    if (is_placed != IM_PEER_OK) return is_placed;
    if (start > end || end > tb->para.text_len) return IM_PEER_ERR_OUT_OF_RANGE;
    /* A range ends on the line of its last character, not on the next one, where the place behind a line end or a wrap is. */
    if (!at_top && end > start && tb->para.text[end - 1] == '\n') end--;
    const im_caret_pos at = {at_top ? start : end, !at_top && end > start ? IM_CARET_TRAILING : IM_CARET_LEADING};
    if (!caret_at(tb, at, &r)) return IM_PEER_ERR_INVALID;
    const im_scroller_axis *a = tb->view.scroller.axis;
    const int64_t x = to_dip(tb, tb->flow_rtl ? tb->right_edge - r.x - r.width : r.x), y = to_dip(tb, r.y);
    const int64_t under = (((int64_t)r.y + r.height) * IM_ONE + tb->para_scale - 1) / tb->para_scale; /* rounded up: the whole line is seen */
    const int64_t to[2] = {a[0].enabled ? x - a[0].viewport / 2 : tb->base[0] + a[0].offset, at_top ? y : under - a[1].viewport};
    (void)stand_at(tb, to, tb->blink.last_activity_ms);
    return IM_PEER_OK;
}

static im_peer_result peer_composed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, uint32_t *start, uint32_t *end, uint32_t *target_start,
                                    uint32_t *target_end, bool *active) {
    (void)tree;
    (void)peer;
    const im_text_box *tb = ctx;
    if (!tb || !start || !end || !target_start || !target_end || !active) return IM_PEER_ERR_INVALID;
    *active = tb->composed_len > 0;
    *start = *end = *target_start = *target_end = tb->composed_at;
    *end += tb->composed_len;
    for (size_t i = 0; i < tb->clause_count; i++)
        if (tb->clauses[i].target) {
            *target_start = tb->composed_at + tb->clauses[i].start;
            *target_end = tb->composed_at + tb->clauses[i].end;
            break;
        }
    return IM_PEER_OK;
}

static void peer_removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_text_box *tb = ctx;
    if (!tb || tb->peer_tree != tree || tb->peer_id != peer) return;
    tb->peer_tree = NULL;
    tb->peer_id = IM_PEER_NONE;
}

static const im_peer_pattern_ops PEER_OPS = {
    .get_value = peer_value, .set_value = peer_set_value, .value_is_readonly = peer_read_only,
    .text_get_document = peer_document, .text_get_version = peer_version, .text_get_selection = peer_selection, .text_set_selection = peer_select,
    .text_get_runs = peer_runs, .text_get_line_range = peer_line, .text_get_bounding_rects = peer_rects, .text_offset_from_point = peer_from_point,
    .text_get_caret = peer_caret, .text_get_composition = peer_composed, .text_get_visible_range = peer_seen, .text_scroll_into_view = peer_show,
};

im_peer_result im_text_box_create_peer(im_text_box *tb, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!tb || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    if (has_peer(tb) && tb->peer_tree == tree) {
        *out_id = tb->peer_id;
        return IM_PEER_OK;
    }
    const char *name = tb->header && tb->header[0] ? tb->header : tb->placeholder;
    const im_peer_desc desc = {
        .role = IM_ROLE_EDIT,
        .state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | IM_PEER_STATE_KEYBOARD_FOCUSABLE |
                       (usable(tb) ? IM_PEER_STATE_ENABLED : 0u) | (tb->edit.read_only ? IM_PEER_STATE_READONLY : 0u),
        .bounds = tb->bounds, .ui_node = tb->node, .inventory_id = IM_TEXT_BOX_INVENTORY_ID, .class_name = "TextBox",
        .header_text = name, .header_text_len = length(name), .help_text = tb->description,
        .pattern_mask = IM_PAT_VALUE | IM_PAT_TEXT, .pattern_ops = &PEER_OPS, .pattern_ctx = tb, .on_removed = peer_removed,
        .owner_tree = &tb->peer_tree, .owner_id = &tb->peer_id, /* set before a listener hears of it, which may end the box */
    };
    /* The one of another tree is on its own from here: a listener of the new one may end the box. */
    im_peer_tree *old_tree = has_peer(tb) ? tb->peer_tree : NULL;
    const im_peer_id old = tb->peer_id;
    if (old_tree) (void)im_peer_set_patterns(old_tree, old, IM_PAT_NONE, NULL, NULL);
    im_peer_id id = IM_PEER_NONE;
    const im_peer_result result = im_peer_create(tree, parent, &desc, &id);
    if (old_tree && (result == IM_PEER_OK || result == IM_PEER_ERR_REMOVED)) (void)im_peer_remove(old_tree, old);
    else if (old_tree) (void)im_peer_set_patterns(old_tree, old, desc.pattern_mask, &PEER_OPS, tb); /* it stays */
    if (result != IM_PEER_OK) return result;
    if (!im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED; /* with it the box may be gone */
    *out_id = id;
    return IM_PEER_OK;
}

int im_text_box_activate(im_text_box *ctl) {
    if (!ctl || !usable(ctl)) return 0;
    if (!ctl->focused) im_text_box_set_focus(ctl, true, ctl->blink.last_activity_ms);
    return ctl->focused;
}
