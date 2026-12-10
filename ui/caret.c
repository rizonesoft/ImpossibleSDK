/* Impossible UI: caret geometry, hit testing, keyboard navigation, selection rectangles, and host-rate blinking. Portable. */
#include "caret.h"

/* Clamp 48.16 integer to 16.16 im_fixed range after viewport clipping. */
static im_fixed caret_clamp_fx(int64_t v) {
    if (v > (int64_t)INT32_MAX) return INT32_MAX;
    if (v < (int64_t)INT32_MIN) return INT32_MIN;
    return (im_fixed)v;
}

/* Binary search for the im_para_block owning byte_offset (inclusive of its trailing separator). */
static uint32_t find_block_for_offset(const im_paragraph *para, uint32_t byte_offset) {
    if (!para || para->block_count == 0u) return 0u;
    uint32_t lo = 0u;
    uint32_t hi = para->block_count;
    while (lo + 1u < hi) {
        uint32_t mid = lo + (hi - lo) / 2u;
        if (para->blocks[mid].byte_start <= byte_offset) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return lo;
}

/* Return the UTF-8 byte end of the grapheme cluster starting at byte_offset inside blk. */
static uint32_t cluster_end_in_block(const im_paragraph *para, const im_para_block *blk, uint32_t byte_offset) {
    if (!para || !blk || !para->text || byte_offset < blk->byte_start || byte_offset >= blk->byte_end) {
        return byte_offset;
    }
    size_t slen = (size_t)(blk->byte_end - blk->byte_start);
    size_t local = (size_t)(byte_offset - blk->byte_start);
    size_t next_local = im_breaks_next_grapheme(para->text + blk->byte_start, slen, local);
    return blk->byte_start + (uint32_t)next_local;
}

/* Return a positive newline-stub width (48.16) for selected empty or hard-break-terminated lines. */
static int64_t line_newline_stub_width(const im_paragraph *para, const im_para_line *ln) {
    if (para && para->run_count > 0u && para->runs[0].font && para->runs[0].font_size > 0) {
        uint16_t sp_gid = im_font_glyph_index(para->runs[0].font, (uint32_t)' ');
        if (sp_gid != 0u) {
            im_glyph_metrics gm;
            if (im_font_glyph_metrics(para->runs[0].font, sp_gid, &gm)) {
                im_fixed adv = im_font_scale_units(para->runs[0].font, (int32_t)gm.advance_width, para->runs[0].font_size);
                if (adv > 0) return (int64_t)adv;
            }
        }
    }
    int64_t fallback = (ln && ln->height > 0) ? ((int64_t)ln->height / 3) : (int64_t)(4 * IM_ONE);
    return (fallback > (int64_t)IM_ONE) ? fallback : (int64_t)IM_ONE;
}

/* Return the visual end byte and end X (48.16) of non-ellipsis glyphs on ln. */
static void line_visible_end(const im_paragraph *para, const im_para_line *ln,
                             uint32_t *out_byte_end, int64_t *out_x_end, uint32_t *out_vis_glyphs) {
    uint32_t vg = 0u;
    int64_t x_end = ln->x;
    uint32_t b_end = ln->byte_start;
    for (uint32_t i = 0u; i < ln->glyph_count; ++i) {
        const im_para_glyph *g = &para->glyphs[ln->glyph_start + i];
        if (g->is_ellipsis || g->byte_len == 0u) break;
        ++vg;
        x_end = g->x + (int64_t)g->advance;
        uint32_t ge = g->byte_offset + g->byte_len;
        if (ge > b_end) b_end = ge;
    }
    if (!ln->trimmed) {
        b_end = ln->byte_end;
        if (vg == 0u) x_end = ln->x + ln->full_width;
    }
    if (out_byte_end) *out_byte_end = b_end;
    if (out_x_end) *out_x_end = x_end;
    if (out_vis_glyphs) *out_vis_glyphs = vg;
}

/* Compute the 48.16 horizontal X for byte_offset on a specific laid-out line ln. */
static int64_t x_for_offset_on_line(const im_paragraph *para, uint32_t line_idx, uint32_t byte_offset) {
    const im_para_line *ln = &para->lines[line_idx];
    uint32_t vis_b_end = ln->byte_start;
    int64_t vis_x_end = ln->x;
    uint32_t vg = 0u;
    line_visible_end(para, ln, &vis_b_end, &vis_x_end, &vg);

    if (vg == 0u) return ln->x;
    if (byte_offset <= para->glyphs[ln->glyph_start].byte_offset) return para->glyphs[ln->glyph_start].x;
    if (byte_offset >= vis_b_end) return vis_x_end;

    const im_para_block *blk = (para->block_count > 0u)
        ? &para->blocks[find_block_for_offset(para, ln->byte_start)]
        : NULL;

    uint32_t i = 0u;
    while (i < vg) {
        const im_para_glyph *g0 = &para->glyphs[ln->glyph_start + i];
        uint32_t cl_start = g0->byte_offset;
        uint32_t cl_end = blk ? cluster_end_in_block(para, blk, cl_start) : (cl_start + g0->byte_len);
        if (cl_end <= cl_start) cl_end = cl_start + g0->byte_len;

        int64_t cl_x0 = g0->x;
        int64_t cl_x1 = g0->x + (int64_t)g0->advance;
        uint32_t j = i + 1u;
        while (j < vg) {
            const im_para_glyph *gj = &para->glyphs[ln->glyph_start + j];
            if (gj->byte_offset >= cl_end) break;
            int64_t end_x = gj->x + (int64_t)gj->advance;
            if (end_x > cl_x1) cl_x1 = end_x;
            if (gj->byte_offset + gj->byte_len > cl_end) {
                cl_end = gj->byte_offset + gj->byte_len;
            }
            ++j;
        }

        if (byte_offset <= cl_start) return cl_x0;
        if (byte_offset < cl_end) return cl_x0;
        if (byte_offset == cl_end) return cl_x1;
        /* byte_offset is between cl_end and the next visible glyph (e.g. collapsed whitespace or omitted soft hyphen). */
        if (j < vg && byte_offset < para->glyphs[ln->glyph_start + j].byte_offset) {
            return cl_x1;
        }
        i = j;
    }
    return vis_x_end;
}

/* Resolve which laid-out visual line owns pos (honoring TRAILING vs LEADING at soft-wrap boundaries). */
static uint32_t find_line_for_pos(const im_paragraph *para, im_caret_pos pos) {
    uint32_t off = pos.byte_offset;
    uint32_t lc = para->line_count;
    if (lc <= 1u) return 0u;

    for (uint32_t i = 0u; i < lc; ++i) {
        const im_para_line *ln = &para->lines[i];
        if (off < ln->byte_start) {
            return (i > 0u) ? (i - 1u) : 0u;
        }
        if (off < ln->byte_end) {
            return i;
        }
        if (off == ln->byte_end) {
            /* Soft-wrap boundary: next line starts at exact same byte_offset and current line has no hard break. */
            if (i + 1u < lc && !ln->hard_break_after && para->lines[i + 1u].byte_start == off) {
                return (pos.affinity == IM_CARET_TRAILING) ? i : (i + 1u);
            }
            return i;
        }
        /* Off lies in the consumed hard-break separator between line i and line i+1: stay on line i. */
        if (i + 1u < lc && off < para->lines[i + 1u].byte_start) {
            return i;
        }
    }
    return lc - 1u;
}

/* Clip a 48.16 rectangle against the surface viewport and fill it if non-empty. */
static bool fill_clipped_rect(im_surface *surface, int64_t x0, int64_t y0, int64_t x1, int64_t y1, uint32_t argb) {
    if (!surface) return false;
    int64_t vw = (int64_t)surface->width * (int64_t)IM_ONE;
    int64_t vh = (int64_t)surface->height * (int64_t)IM_ONE;
    if (x1 <= 0 || y1 <= 0 || x0 >= vw || y0 >= vh) return true;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > vw) x1 = vw;
    if (y1 > vh) y1 = vh;
    if (x1 <= x0 || y1 <= y0) return true;
    im_rect r;
    r.left = caret_clamp_fx(x0);
    r.top = caret_clamp_fx(y0);
    r.right = caret_clamp_fx(x1);
    r.bottom = caret_clamp_fx(y1);
    im_radii zero_radii = { 0 };
    im_fill_argb(surface, r, zero_radii, argb);
    return true;
}

im_caret_pos im_caret_normalize_pos(const im_paragraph *para, im_caret_pos pos) {
    im_caret_pos out = pos;
    if (!para) {
        out.byte_offset = 0u;
        out.affinity = IM_CARET_LEADING;
        return out;
    }
    if (out.byte_offset > para->text_len) {
        out.byte_offset = para->text_len;
        out.affinity = IM_CARET_LEADING;
    }
    if (para->block_count == 0u || !para->text) {
        out.byte_offset = 0u;
        out.affinity = IM_CARET_LEADING;
        return out;
    }
    uint32_t bi = find_block_for_offset(para, out.byte_offset);
    const im_para_block *blk = &para->blocks[bi];
    /* Never sit inside a CRLF separator (between \r and \n). */
    if (out.byte_offset > blk->byte_end && out.byte_offset < blk->byte_next) {
        out.byte_offset = blk->byte_end;
        out.affinity = IM_CARET_LEADING;
        return out;
    }
    /* Snap interior byte offsets inside a UTF-8 scalar or grapheme cluster to the enclosing cluster start. */
    if (out.byte_offset > blk->byte_start && out.byte_offset < blk->byte_end) {
        size_t slen = (size_t)(blk->byte_end - blk->byte_start);
        size_t local = (size_t)(out.byte_offset - blk->byte_start);
        size_t prev = im_breaks_prev_grapheme(para->text + blk->byte_start, slen, local);
        size_t next_from_prev = im_breaks_next_grapheme(para->text + blk->byte_start, slen, prev);
        if (next_from_prev != local) {
            out.byte_offset = blk->byte_start + (uint32_t)prev;
            out.affinity = IM_CARET_LEADING;
        }
    }
    return out;
}

bool im_caret_rect_for_pos(const im_paragraph *para, im_caret_pos pos, im_fixed caret_width,
                           im_caret_rect *out_rect) {
    if (!para || !out_rect || para->line_count == 0u) return false;
    im_caret_pos norm = im_caret_normalize_pos(para, pos);
    uint32_t li = find_line_for_pos(para, norm);
    const im_para_line *ln = &para->lines[li];
    int64_t cx = x_for_offset_on_line(para, li, norm.byte_offset);
    out_rect->x = cx;
    out_rect->y = ln->y;
    out_rect->width = (caret_width > 0) ? caret_width : IM_ONE;
    out_rect->height = ln->height;
    out_rect->line_index = li;
    return true;
}

bool im_caret_hit_test(const im_paragraph *para, int64_t x, int64_t y, im_caret_hit *out_hit) {
    if (!para || !out_hit || para->line_count == 0u) return false;

    /* Find vertical line band (clamping above line 0 and below last line; inter-line gaps pick nearest edge). */
    uint32_t li = 0u;
    bool y_inside = false;
    uint32_t lc = para->line_count;
    if (y < para->lines[0].y) {
        li = 0u;
    } else if (y >= para->lines[lc - 1u].y + (int64_t)para->lines[lc - 1u].height) {
        li = lc - 1u;
    } else {
        /* Binary search by line top Y. */
        uint32_t lo = 0u;
        uint32_t hi = lc;
        while (lo + 1u < hi) {
            uint32_t mid = lo + (hi - lo) / 2u;
            if (para->lines[mid].y <= y) lo = mid;
            else hi = mid;
        }
        li = lo;
        const im_para_line *cur = &para->lines[li];
        int64_t cur_bot = cur->y + (int64_t)cur->height;
        if (y >= cur->y && y < cur_bot) {
            y_inside = true;
        } else if (li + 1u < lc) {
            /* Point lies in an inter-line gap: snap to closer line boundary. */
            int64_t d_prev = y - cur_bot;
            int64_t d_next = para->lines[li + 1u].y - y;
            if (d_next < d_prev) li = li + 1u;
        }
    }

    const im_para_line *ln = &para->lines[li];
    uint32_t vis_b_end = ln->byte_start;
    int64_t vis_x_end = ln->x;
    uint32_t vg = 0u;
    line_visible_end(para, ln, &vis_b_end, &vis_x_end, &vg);

    out_hit->line_index = li;
    if (vg == 0u) {
        out_hit->pos.byte_offset = ln->byte_start;
        out_hit->pos.affinity = IM_CARET_LEADING;
        out_hit->inside_line = y_inside && (x >= ln->x && x <= ln->x + ln->full_width);
        out_hit->is_trailing = (x > ln->x);
        return true;
    }

    int64_t first_x = para->glyphs[ln->glyph_start].x;
    if (x < first_x) {
        out_hit->pos.byte_offset = para->glyphs[ln->glyph_start].byte_offset;
        out_hit->pos.affinity = IM_CARET_LEADING;
        out_hit->inside_line = false;
        out_hit->is_trailing = false;
        return true;
    }

    const im_para_block *blk = (para->block_count > 0u)
        ? &para->blocks[find_block_for_offset(para, ln->byte_start)]
        : NULL;

    uint32_t i = 0u;
    while (i < vg) {
        const im_para_glyph *g0 = &para->glyphs[ln->glyph_start + i];
        uint32_t cl_start = g0->byte_offset;
        uint32_t cl_end = blk ? cluster_end_in_block(para, blk, cl_start) : (cl_start + g0->byte_len);
        if (cl_end <= cl_start) cl_end = cl_start + g0->byte_len;

        int64_t cl_x0 = g0->x;
        int64_t cl_x1 = g0->x + (int64_t)g0->advance;
        uint32_t j = i + 1u;
        while (j < vg) {
            const im_para_glyph *gj = &para->glyphs[ln->glyph_start + j];
            if (gj->byte_offset >= cl_end) break;
            int64_t end_x = gj->x + (int64_t)gj->advance;
            if (end_x > cl_x1) cl_x1 = end_x;
            if (gj->byte_offset + gj->byte_len > cl_end) {
                cl_end = gj->byte_offset + gj->byte_len;
            }
            ++j;
        }

        if (x < cl_x1) {
            int64_t mid = cl_x0 + (cl_x1 - cl_x0) / 2;
            if (x <= mid) {
                out_hit->pos.byte_offset = cl_start;
                out_hit->pos.affinity = IM_CARET_LEADING;
                out_hit->is_trailing = false;
            } else {
                out_hit->pos.byte_offset = cl_end;
                bool is_soft_wrap_end = (cl_end == ln->byte_end && !ln->hard_break_after &&
                                         li + 1u < lc && para->lines[li + 1u].byte_start == cl_end);
                out_hit->pos.affinity = is_soft_wrap_end ? IM_CARET_TRAILING : IM_CARET_LEADING;
                out_hit->is_trailing = true;
            }
            out_hit->inside_line = y_inside;
            return true;
        }
        i = j;
    }

    /* Past the last visible non-ellipsis glyph (including clicks on synthetic ellipsis glyphs). */
    bool is_soft_wrap_end = (!ln->trimmed && vis_b_end == ln->byte_end && !ln->hard_break_after &&
                             li + 1u < lc && para->lines[li + 1u].byte_start == vis_b_end);
    out_hit->pos.byte_offset = vis_b_end;
    out_hit->pos.affinity = is_soft_wrap_end ? IM_CARET_TRAILING : IM_CARET_LEADING;
    out_hit->inside_line = false;
    out_hit->is_trailing = true;
    return true;
}

void im_caret_nav_init(im_caret_nav *nav, im_caret_pos pos) {
    if (!nav) return;
    nav->anchor = pos;
    nav->active = pos;
    nav->preferred_x = 0;
    nav->has_preferred_x = false;
}

/* Step one grapheme forward across block boundaries (treating \r\n as a single hard-break crossing). */
static im_caret_pos move_grapheme_right(const im_paragraph *para, im_caret_pos pos) {
    im_caret_pos cur = im_caret_normalize_pos(para, pos);
    if (cur.byte_offset >= para->text_len || para->block_count == 0u) return cur;
    uint32_t bi = find_block_for_offset(para, cur.byte_offset);
    const im_para_block *blk = &para->blocks[bi];
    if (cur.byte_offset < blk->byte_end) {
        size_t slen = (size_t)(blk->byte_end - blk->byte_start);
        size_t local = (size_t)(cur.byte_offset - blk->byte_start);
        size_t nxt = im_breaks_next_grapheme(para->text + blk->byte_start, slen, local);
        cur.byte_offset = blk->byte_start + (uint32_t)nxt;
        cur.affinity = IM_CARET_LEADING;
        return cur;
    }
    /* At blk->byte_end: cross the hard separator (single step for \n, \r, or \r\n) into the next block. */
    if (blk->has_hard_break && blk->byte_next <= para->text_len) {
        cur.byte_offset = blk->byte_next;
        cur.affinity = IM_CARET_LEADING;
    }
    return cur;
}

/* Step one grapheme backward across block boundaries (treating \r\n as a single hard-break crossing). */
static im_caret_pos move_grapheme_left(const im_paragraph *para, im_caret_pos pos) {
    im_caret_pos cur = im_caret_normalize_pos(para, pos);
    if (cur.byte_offset == 0u || para->block_count == 0u) {
        cur.byte_offset = 0u;
        cur.affinity = IM_CARET_LEADING;
        return cur;
    }
    uint32_t bi = find_block_for_offset(para, cur.byte_offset);
    const im_para_block *blk = &para->blocks[bi];
    if (cur.byte_offset > blk->byte_start) {
        size_t slen = (size_t)(blk->byte_end - blk->byte_start);
        size_t local = (size_t)(cur.byte_offset - blk->byte_start);
        if (local > slen) local = slen;
        size_t prv = im_breaks_prev_grapheme(para->text + blk->byte_start, slen, local);
        cur.byte_offset = blk->byte_start + (uint32_t)prv;
        cur.affinity = IM_CARET_LEADING;
        return cur;
    }
    /* At blk->byte_start with bi > 0: cross backward over the previous block's hard separator. */
    if (bi > 0u) {
        cur.byte_offset = para->blocks[bi - 1u].byte_end;
        cur.affinity = IM_CARET_LEADING;
    }
    return cur;
}

/* Step one word forward scoped to the enclosing im_para_block, crossing hard breaks cleanly. */
static im_caret_pos move_word_right(const im_paragraph *para, im_caret_pos pos) {
    im_caret_pos cur = im_caret_normalize_pos(para, pos);
    if (cur.byte_offset >= para->text_len || para->block_count == 0u) return cur;
    uint32_t bi = find_block_for_offset(para, cur.byte_offset);
    const im_para_block *blk = &para->blocks[bi];
    if (cur.byte_offset < blk->byte_end) {
        size_t slen = (size_t)(blk->byte_end - blk->byte_start);
        size_t local = (size_t)(cur.byte_offset - blk->byte_start);
        size_t nxt = im_breaks_next_word(para->text + blk->byte_start, slen, local);
        cur.byte_offset = blk->byte_start + (uint32_t)nxt;
        cur.affinity = IM_CARET_LEADING;
        return cur;
    }
    if (blk->has_hard_break && blk->byte_next <= para->text_len) {
        cur.byte_offset = blk->byte_next;
        cur.affinity = IM_CARET_LEADING;
    }
    return cur;
}

/* Step one word backward scoped to the enclosing im_para_block, crossing hard breaks cleanly. */
static im_caret_pos move_word_left(const im_paragraph *para, im_caret_pos pos) {
    im_caret_pos cur = im_caret_normalize_pos(para, pos);
    if (cur.byte_offset == 0u || para->block_count == 0u) {
        cur.byte_offset = 0u;
        cur.affinity = IM_CARET_LEADING;
        return cur;
    }
    uint32_t bi = find_block_for_offset(para, cur.byte_offset);
    const im_para_block *blk = &para->blocks[bi];
    if (cur.byte_offset > blk->byte_start) {
        size_t slen = (size_t)(blk->byte_end - blk->byte_start);
        size_t local = (size_t)(cur.byte_offset - blk->byte_start);
        if (local > slen) local = slen;
        size_t prv = im_breaks_prev_word(para->text + blk->byte_start, slen, local);
        cur.byte_offset = blk->byte_start + (uint32_t)prv;
        cur.affinity = IM_CARET_LEADING;
        return cur;
    }
    if (bi > 0u) {
        cur.byte_offset = para->blocks[bi - 1u].byte_end;
        cur.affinity = IM_CARET_LEADING;
    }
    return cur;
}

/* Hit-test horizontal X on a specific target visual line index. */
static im_caret_pos pos_on_line_at_x(const im_paragraph *para, uint32_t target_li, int64_t target_x) {
    const im_para_line *ln = &para->lines[target_li];
    int64_t mid_y = ln->y + (int64_t)ln->height / 2;
    im_caret_hit hit;
    if (im_caret_hit_test(para, target_x, mid_y, &hit) && hit.line_index == target_li) {
        return hit.pos;
    }
    im_caret_pos fallback = { ln->byte_start, IM_CARET_LEADING };
    return fallback;
}

bool im_caret_move(const im_paragraph *para, im_caret_nav *nav, im_caret_move_kind kind,
                   bool extend_selection, int64_t viewport_height) {
    if (!para || !nav || para->line_count == 0u) return false;
    nav->anchor = im_caret_normalize_pos(para, nav->anchor);
    nav->active = im_caret_normalize_pos(para, nav->active);

    bool has_sel = (nav->anchor.byte_offset != nav->active.byte_offset);
    bool is_vertical = (kind == IM_CARET_MOVE_UP || kind == IM_CARET_MOVE_DOWN ||
                        kind == IM_CARET_MOVE_PAGE_UP || kind == IM_CARET_MOVE_PAGE_DOWN);

    if (!is_vertical) {
        nav->has_preferred_x = false;
    } else if (!nav->has_preferred_x) {
        im_caret_rect r;
        if (im_caret_rect_for_pos(para, nav->active, IM_ONE, &r)) {
            nav->preferred_x = r.x;
            nav->has_preferred_x = true;
        }
    }

    im_caret_pos next = nav->active;

    switch (kind) {
        case IM_CARET_MOVE_LEFT:
            if (!extend_selection && has_sel) {
                next = (nav->anchor.byte_offset < nav->active.byte_offset) ? nav->anchor : nav->active;
            } else {
                next = move_grapheme_left(para, nav->active);
            }
            break;

        case IM_CARET_MOVE_RIGHT:
            if (!extend_selection && has_sel) {
                next = (nav->anchor.byte_offset > nav->active.byte_offset) ? nav->anchor : nav->active;
            } else {
                next = move_grapheme_right(para, nav->active);
            }
            break;

        case IM_CARET_MOVE_WORD_LEFT:
            next = move_word_left(para, nav->active);
            break;

        case IM_CARET_MOVE_WORD_RIGHT:
            next = move_word_right(para, nav->active);
            break;

        case IM_CARET_MOVE_LINE_HOME: {
            uint32_t li = find_line_for_pos(para, nav->active);
            next.byte_offset = para->lines[li].byte_start;
            next.affinity = IM_CARET_LEADING;
            break;
        }

        case IM_CARET_MOVE_LINE_END: {
            uint32_t li = find_line_for_pos(para, nav->active);
            const im_para_line *ln = &para->lines[li];
            bool soft = (!ln->hard_break_after && li + 1u < para->line_count &&
                         para->lines[li + 1u].byte_start == ln->byte_end);
            next.byte_offset = ln->byte_end;
            next.affinity = soft ? IM_CARET_TRAILING : IM_CARET_LEADING;
            break;
        }

        case IM_CARET_MOVE_DOC_HOME:
            next.byte_offset = 0u;
            next.affinity = IM_CARET_LEADING;
            break;

        case IM_CARET_MOVE_DOC_END:
            next.byte_offset = para->text_len;
            next.affinity = IM_CARET_LEADING;
            break;

        case IM_CARET_MOVE_PARA_UP: {
            if (para->block_count == 0u) {
                next.byte_offset = 0u;
                next.affinity = IM_CARET_LEADING;
            } else {
                uint32_t bi = find_block_for_offset(para, nav->active.byte_offset);
                if (nav->active.byte_offset > para->blocks[bi].byte_start) {
                    next.byte_offset = para->blocks[bi].byte_start;
                } else if (bi > 0u) {
                    next.byte_offset = para->blocks[bi - 1u].byte_start;
                } else {
                    next.byte_offset = 0u;
                }
                next.affinity = IM_CARET_LEADING;
            }
            break;
        }

        case IM_CARET_MOVE_PARA_DOWN: {
            if (para->block_count == 0u) {
                next.byte_offset = para->text_len;
                next.affinity = IM_CARET_LEADING;
            } else {
                uint32_t bi = find_block_for_offset(para, nav->active.byte_offset);
                if (bi + 1u < para->block_count) {
                    next.byte_offset = para->blocks[bi + 1u].byte_start;
                } else {
                    next.byte_offset = para->text_len;
                }
                next.affinity = IM_CARET_LEADING;
            }
            break;
        }

        case IM_CARET_MOVE_UP: {
            uint32_t li = find_line_for_pos(para, nav->active);
            if (li == 0u) {
                next.byte_offset = 0u;
                next.affinity = IM_CARET_LEADING;
            } else {
                next = pos_on_line_at_x(para, li - 1u, nav->preferred_x);
            }
            break;
        }

        case IM_CARET_MOVE_DOWN: {
            uint32_t li = find_line_for_pos(para, nav->active);
            if (li + 1u >= para->line_count) {
                next.byte_offset = para->text_len;
                next.affinity = IM_CARET_LEADING;
            } else {
                next = pos_on_line_at_x(para, li + 1u, nav->preferred_x);
            }
            break;
        }

        case IM_CARET_MOVE_PAGE_UP: {
            uint32_t li = find_line_for_pos(para, nav->active);
            if (li == 0u) {
                next.byte_offset = 0u;
                next.affinity = IM_CARET_LEADING;
            } else {
                int64_t step = (viewport_height > 0) ? viewport_height : (int64_t)para->lines[li].height;
                int64_t target_y = para->lines[li].y - step;
                if (target_y <= para->lines[0].y) {
                    next = pos_on_line_at_x(para, 0u, nav->preferred_x);
                } else {
                    uint32_t tli = li - 1u;
                    while (tli > 0u && para->lines[tli].y > target_y) --tli;
                    next = pos_on_line_at_x(para, tli, nav->preferred_x);
                }
            }
            break;
        }

        case IM_CARET_MOVE_PAGE_DOWN: {
            uint32_t li = find_line_for_pos(para, nav->active);
            uint32_t last = para->line_count - 1u;
            if (li >= last) {
                next.byte_offset = para->text_len;
                next.affinity = IM_CARET_LEADING;
            } else {
                int64_t step = (viewport_height > 0) ? viewport_height : (int64_t)para->lines[li].height;
                int64_t target_y = para->lines[li].y + step;
                if (target_y >= para->lines[last].y) {
                    next = pos_on_line_at_x(para, last, nav->preferred_x);
                } else {
                    uint32_t tli = li + 1u;
                    while (tli < last && para->lines[tli].y < target_y) ++tli;
                    next = pos_on_line_at_x(para, tli, nav->preferred_x);
                }
            }
            break;
        }
    }

    nav->active = next;
    if (!extend_selection) {
        nav->anchor = next;
    }
    return true;
}

bool im_caret_selection_rects(const im_paragraph *para, im_caret_pos anchor, im_caret_pos active,
                              im_caret_sel_rect *out_rects, uint32_t cap, uint32_t *out_count) {
    if (!para || !out_count || para->line_count == 0u) return false;
    im_caret_pos na = im_caret_normalize_pos(para, anchor);
    im_caret_pos nb = im_caret_normalize_pos(para, active);
    uint32_t a = (na.byte_offset <= nb.byte_offset) ? na.byte_offset : nb.byte_offset;
    uint32_t b = (na.byte_offset <= nb.byte_offset) ? nb.byte_offset : na.byte_offset;
    if (a == b) {
        *out_count = 0u;
        return true;
    }

    uint32_t needed = 0u;
    uint32_t lc = para->line_count;
    for (uint32_t li = 0u; li < lc; ++li) {
        const im_para_line *ln = &para->lines[li];
        uint32_t span_end = (li + 1u < lc && ln->hard_break_after)
            ? para->lines[li + 1u].byte_start
            : ln->byte_end;
        bool text_overlap = (a < ln->byte_end && b > ln->byte_start);
        bool hard_break_selected = (span_end > ln->byte_end && a <= ln->byte_end && b >= span_end);
        if (!text_overlap && !hard_break_selected) continue;

        uint32_t s0 = (a > ln->byte_start) ? a : ln->byte_start;
        uint32_t s1 = (b < ln->byte_end) ? b : ln->byte_end;
        int64_t x0 = x_for_offset_on_line(para, li, s0);
        int64_t x1 = x_for_offset_on_line(para, li, s1);
        if (hard_break_selected) {
            x1 += line_newline_stub_width(para, ln);
        }
        if (x1 <= x0) continue;

        if (out_rects && needed < cap) {
            out_rects[needed].x = x0;
            out_rects[needed].y = ln->y;
            out_rects[needed].width = x1 - x0;
            out_rects[needed].height = ln->height;
            out_rects[needed].line_index = li;
        }
        ++needed;
    }

    *out_count = needed;
    if (out_rects && cap < needed) return false;
    return true;
}

bool im_caret_draw_selection(im_surface *surface, const im_paragraph *para,
                             im_caret_pos anchor, im_caret_pos active,
                             int64_t origin_x, int64_t origin_y, uint32_t argb) {
    if (!surface || !para || para->line_count == 0u) return false;
    im_caret_pos na = im_caret_normalize_pos(para, anchor);
    im_caret_pos nb = im_caret_normalize_pos(para, active);
    uint32_t a = (na.byte_offset <= nb.byte_offset) ? na.byte_offset : nb.byte_offset;
    uint32_t b = (na.byte_offset <= nb.byte_offset) ? nb.byte_offset : na.byte_offset;
    if (a == b) return true;

    int64_t vh = (int64_t)surface->height * (int64_t)IM_ONE;
    uint32_t lc = para->line_count;
    for (uint32_t li = 0u; li < lc; ++li) {
        const im_para_line *ln = &para->lines[li];
        int64_t ly0 = ln->y + origin_y;
        int64_t ly1 = ly0 + (int64_t)ln->height;
        if (ly1 <= 0 || ly0 >= vh) continue;

        uint32_t span_end = (li + 1u < lc && ln->hard_break_after)
            ? para->lines[li + 1u].byte_start
            : ln->byte_end;
        bool text_overlap = (a < ln->byte_end && b > ln->byte_start);
        bool hard_break_selected = (span_end > ln->byte_end && a <= ln->byte_end && b >= span_end);
        if (!text_overlap && !hard_break_selected) continue;

        uint32_t s0 = (a > ln->byte_start) ? a : ln->byte_start;
        uint32_t s1 = (b < ln->byte_end) ? b : ln->byte_end;
        int64_t x0 = x_for_offset_on_line(para, li, s0) + origin_x;
        int64_t x1 = x_for_offset_on_line(para, li, s1) + origin_x;
        if (hard_break_selected) x1 += line_newline_stub_width(para, ln);
        if (x1 > x0) {
            if (!fill_clipped_rect(surface, x0, ly0, x1, ly1, argb)) return false;
        }
    }
    return true;
}

bool im_caret_draw_caret(im_surface *surface, const im_paragraph *para,
                         im_caret_pos pos, im_fixed caret_width,
                         int64_t origin_x, int64_t origin_y, uint32_t argb) {
    if (!surface || !para) return false;
    im_caret_rect r;
    if (!im_caret_rect_for_pos(para, pos, caret_width, &r)) return false;
    int64_t x0 = r.x + origin_x;
    int64_t y0 = r.y + origin_y;
    int64_t x1 = x0 + (int64_t)r.width;
    int64_t y1 = y0 + (int64_t)r.height;
    return fill_clipped_rect(surface, x0, y0, x1, y1, argb);
}

static void blink_refresh_rate(im_caret_blink *blink, const im_host *host) {
    uint32_t ms = IM_HOST_DEFAULT_CARET_BLINK_MS;
    if (host && im_host_caret_blink_ms(host, &ms) != IM_HOST_OK) {
        ms = IM_HOST_DEFAULT_CARET_BLINK_MS;
    }
    blink->period_ms = ms;
    blink->steady = (ms == 0u || ms == UINT32_MAX);
}

void im_caret_blink_init(im_caret_blink *blink, const im_host *host, uint32_t now_ms) {
    if (!blink) return;
    blink_refresh_rate(blink, host);
    blink->last_toggle_ms = now_ms;
    blink->last_activity_ms = now_ms;
    blink->focused = false;
    blink->visible = false;
    blink->wake_armed = false;
}

void im_caret_blink_set_focus(im_caret_blink *blink, const im_host *host, bool focused, uint32_t now_ms) {
    if (!blink) return;
    if (focused) {
        blink_refresh_rate(blink, host);
        blink->focused = true;
        blink->visible = true;
        blink->last_toggle_ms = now_ms;
        blink->last_activity_ms = now_ms;
    } else {
        blink->focused = false;
        blink->visible = false;
    }
}

void im_caret_blink_notify_activity(im_caret_blink *blink, uint32_t now_ms) {
    if (!blink) return;
    blink->last_activity_ms = now_ms;
    blink->last_toggle_ms = now_ms;
    if (blink->focused) {
        blink->visible = true;
    }
}

bool im_caret_blink_next_delay_ms(const im_caret_blink *blink, uint32_t now_ms, uint32_t *out_delay_ms) {
    if (!blink || !out_delay_ms) return false;
    if (!blink->focused || blink->steady) return false;
    uint32_t elapsed_toggle = now_ms - blink->last_toggle_ms;
    uint32_t elapsed_act = now_ms - blink->last_activity_ms;
    uint32_t rem_toggle = (elapsed_toggle >= blink->period_ms) ? 0u : (blink->period_ms - elapsed_toggle);
    uint32_t rem_act = (elapsed_act >= blink->period_ms) ? 0u : (blink->period_ms - elapsed_act);
    *out_delay_ms = (rem_toggle >= rem_act) ? rem_toggle : rem_act;
    return true;
}

bool im_caret_blink_step(im_caret_blink *blink, uint32_t now_ms, bool *out_dirty,
                         im_frame_request_fn request_fn, im_frame_cancel_fn cancel_fn,
                         IM_CONTEXT void *ctx) {
    if (!blink) return false;
    if (out_dirty) *out_dirty = false;

    if (!blink->focused || blink->steady) {
        if (blink->wake_armed) {
            if (cancel_fn) cancel_fn(ctx);
            blink->wake_armed = false;
        }
        return true;
    }

    uint32_t delay_ms = 0u;
    if (!im_caret_blink_next_delay_ms(blink, now_ms, &delay_ms)) return true;

    if (delay_ms == 0u) {
        if (request_fn) {
            if (!request_fn(ctx, blink->period_ms)) {
                blink->wake_armed = false;
                return false;
            }
            blink->wake_armed = true;
        }
        blink->visible = !blink->visible;
        blink->last_toggle_ms = now_ms;
        if (out_dirty) *out_dirty = true;
        return true;
    }

    if (request_fn && !blink->wake_armed) {
        if (!request_fn(ctx, delay_ms)) {
            blink->wake_armed = false;
            return false;
        }
        blink->wake_armed = true;
    }
    return true;
}
