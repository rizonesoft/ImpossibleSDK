/* MenuFlyoutPresenter and MenuFlyoutItem geometry from the pinned WinUI styles (MIT). */
#include "controls/menu.h"
#include "unicode.h"
#include "breaks.h"
#include "access_key_utf8.h"
#include "layer.h"
#include "paragraph.h"

#define DIP(x) ((x) * IM_ONE)

static im_fixed larger(im_fixed a, im_fixed b) { return a > b ? a : b; }
static im_fixed smaller(im_fixed a, im_fixed b) { return a < b ? a : b; }

static size_t length(const char *s) {
    size_t n = 0;
    if (s) while (s[n]) ++n;
    return n;
}

static bool valid_text(const char *s) {
    size_t n = length(s);
    if (n > UINT32_MAX) return false;
    for (size_t i = 0; i < n;) {
        uint32_t cp;
        size_t used = im_utf8_decode(s + i, n - i, &cp);
        if (!used || (cp == 0xfffdu && used != 3)) return false;
        i += used;
    }
    return true;
}

/* The popup manager can host at most 16 simultaneous levels. Check the
   complete branch before publishing a root, including currently hidden nodes. */
static bool valid_tree(const im_menu_item *items, size_t count, const im_menu_item **path, unsigned depth, size_t *remaining) {
    if (count > *remaining) return false;
    *remaining -= count;
    if (depth >= 16 || !items || !count || count > SIZE_MAX / sizeof(*items) || count > INT32_MAX) return false;
    for (unsigned i = 0; i < depth; ++i) if (path[i] == items) return false;
    path[depth] = items;
    for (size_t i = 0; i < count; ++i) {
        const im_menu_item *item = &items[i];
        char key[4];
        if ((item->access_key && !access_key_utf8(item->access_key,key)) || !valid_text(item->access_sequence) ||
            (unsigned)item->kind > IM_MENU_SEPARATOR || (item->icon != IM_ICON_NONE && !im_icon_is_known(item->icon)) ||
            !valid_text(item->label) || !valid_text(item->hint) ||
            (item->kind != IM_MENU_SEPARATOR && (!item->label || !*item->label))) return false;
        if (item->kind == IM_MENU_SPLIT || item->kind == IM_MENU_SUBMENU) {
            if (!valid_tree(item->children, item->count, path, depth + 1, remaining)) return false;
        } else if (item->children || item->count) return false;
    }
    return true;
}

static im_text_style menu_style(const im_menu_options *o, bool hint) {
    const im_type_ramp_style *r = im_type_ramp(hint ? IM_TYPE_CAPTION : IM_TYPE_BODY);
    im_fixed size = (im_fixed)((int64_t)r->font_size * o->text_scale / 100);
    im_fixed height = o->font->hhea_height ? im_font_scale_units(o->font, o->font->hhea_height, size)
                                          : (im_fixed)((int64_t)r->line_height * o->text_scale / 100);
    return (im_text_style){.font=o->font, .font_size=size, .line_height=height, .kerning=true, .wrap=IM_TEXT_NO_WRAP};
}

static bool measure_text(const im_menu_options *o, const char *text, bool hint, im_fixed *width) {
    if (!text || !*text) return true;
    im_text_style style = menu_style(o, hint);
    im_fixed w, h;
    if (!im_text_layout_measure(o->alloc, text, length(text), &style, &w, &h) || w < 0 || h < 0) return false;
    *width = larger(*width, w);
    return true;
}

static bool has_line_break(const char *s) {
    if (!s) return false;
    size_t n = length(s);
    for (size_t i = 0; i < n;) {
        uint32_t cp = 0;
        size_t used = im_utf8_decode(s + i, n - i, &cp);
        if (!used) break;
        i += used;
        if (cp < 0x20u || cp >= 0x7Fu) {
            uint32_t probe[2] = {cp, (uint32_t)'a'};
            uint8_t brk[3] = {0, 0, 0};
            if (im_breaks_line_with_flags(probe, 2u, IM_BREAK_WINUI_NONE, brk, 3u) &&
                brk[1] == IM_BREAK_MUST) return true;
        }
    }
    return false;
}

static im_fixed whole_dip(im_fixed v);

static bool menu_row_height(const im_menu_options *o, const im_menu_item *item, im_fixed label_h,
                            im_fixed hint_line, im_fixed vertical, im_fixed top, im_fixed bottom,
                            size_t count, im_fixed *out) {
    im_fixed content = larger(whole_dip(label_h), DIP(16));
    if (item->hint && *item->hint)
        content = larger(content, whole_dip(hint_line) + (item->kind == IM_MENU_COMMAND ? DIP(4) : 0));
    if ((int64_t)content + vertical > INT32_MAX) return false;
    im_fixed height = content + vertical;
    /* A single target can also use the presenter padding for touch. */
    if (o->touch) height = larger(height, DIP(IM_TOUCH_MIN_DIP) - (count == 1 ? top + bottom : 0));
    *out = height;
    return true;
}

static bool measure_label_wrapped(const im_menu_options *o, const char *text, im_fixed max_w, im_fixed *out_h) {
    if (!text || !*text || max_w <= 0) return false;
    im_text_style t = menu_style(o, false);
    size_t n = length(text);
    im_para_run run = {.byte_end=(uint32_t)n, .font=t.font, .font_size=t.font_size, .kerning=true};
    im_para_style style = {.max_width=max_w, .line_height=t.line_height, .max_lines=0,
        .trim=IM_PARA_TRIM_NONE, .wrap=IM_PARA_WRAP,
        .align=o->rtl ? IM_PARA_ALIGN_RIGHT : IM_PARA_ALIGN_LEFT,
        .base_dir=o->rtl ? IM_BIDI_BASE_RTL : IM_BIDI_BASE_LTR};
    im_paragraph para;
    if (!im_paragraph_build(&para, o->alloc, text, n, &run, 1, &style)) return false;
    bool ok = para.height >= 0 && para.height <= INT32_MAX;
    if (ok) *out_h = (im_fixed)para.height;
    im_paragraph_destroy(&para);
    return ok;
}

static im_rect mirror(im_rect r, im_fixed w) {
    if (r.right <= r.left) return (im_rect){0};
    return (im_rect){w-r.right,r.top,w-r.left,r.bottom};
}

static im_fixed whole_dip(im_fixed v) {
    if (v > INT32_MAX-IM_ONE+1) return INT32_MAX;
    return (v+IM_ONE-1) & ~(IM_ONE-1);
}

static im_fixed centered_offset(im_fixed available, im_fixed desired) {
    return ((available-whole_dip(desired)+IM_ONE)/(2*IM_ONE))*IM_ONE;
}

static bool default_padding(const im_menu_options *o) {
    return o->density == IM_MENU_STANDARD || (o->density == IM_MENU_AUTO && o->touch);
}

bool im_menu_measure(const im_menu_options *o, const im_menu_item *items, size_t count,
                     im_menu_layout *layout, im_menu_row *rows) {
    const im_menu_item *path[16];
    size_t remaining = IM_MENU_MAX_TREE_ITEMS;
    if (!o || !layout || !rows || !o->font || !o->alloc.alloc || !o->alloc.realloc || !o->alloc.free ||
        (unsigned)o->density > IM_MENU_COMPACT || (unsigned)o->palette.theme > IM_CONTRAST || o->text_scale < 100 || o->text_scale > 300 ||
        o->max_height <= 0 || count > SIZE_MAX / sizeof(*rows) || !valid_tree(items,count,path,0,&remaining)) return false;
    const im_palette *pal = &o->palette;
    const im_fixed *border = im_value(pal, IM_VALUE_MenuFlyoutPresenterBorderThemeThickness);
    const im_fixed *padding = im_value(pal, IM_VALUE_MenuFlyoutPresenterThemePadding);
    const im_fixed *margin = im_value(pal, IM_VALUE_MenuFlyoutItemMargin);
    const im_fixed *pad = im_value(pal, default_padding(o) ? IM_VALUE_MenuFlyoutItemThemePadding :
                                                               IM_VALUE_MenuFlyoutItemThemePaddingNarrow);
    const im_fixed *sep = im_value(pal, IM_VALUE_MenuFlyoutSeparatorThemePadding);
    im_fixed line = menu_style(o,false).line_height;
    if (line <= 0 || line > DIP(1024)) return false;
    im_fixed hint_line = menu_style(o,true).line_height;
    if (hint_line <= 0 || hint_line > DIP(1024)) return false;
    im_fixed vertical = pad[1]+pad[3]+margin[1]+margin[3];
    im_fixed separator = sep[1] + im_value(pal, IM_VALUE_MenuFlyoutSeparatorHeight)[0] + sep[3];
    im_fixed top = border[1]+padding[1], bottom = border[3]+padding[3];
    int64_t extent = top + bottom;
    bool check = false, icon = false, sub = false, split = false;
    im_fixed label = 0, hint = 0;
    for (size_t i = 0; i < count; ++i) {
        const im_menu_item *item = &items[i];
        im_fixed height = 0;
        if (!menu_row_height(o, item, line, hint_line, vertical, top, bottom, count, &height)) return false;
        rows[i]=(im_menu_row){.bounds.bottom=item->kind==IM_MENU_SEPARATOR ? separator : height};
        extent += rows[i].bounds.bottom;
        if (extent > INT32_MAX) return false;
        if (item->kind == IM_MENU_SEPARATOR) continue;
        check |= item->kind == IM_MENU_TOGGLE || item->kind == IM_MENU_RADIO;
        icon |= item->icon != IM_ICON_NONE;
        sub |= item->kind == IM_MENU_SUBMENU || item->kind == IM_MENU_SPLIT;
        split |= item->kind == IM_MENU_SPLIT;
        if (!measure_text(o,item->label,false,&rows[i].label.right) || !measure_text(o,item->hint,true,&hint)) return false;
        label = larger(label,rows[i].label.right);
    }
    hint = whole_dip(hint);
    label = whole_dip(label);
    im_fixed col = im_value(pal, IM_VALUE_MenuFlyoutItemPlaceholderThemeThickness)[0];
    im_fixed x = border[0] + padding[0] + margin[0] + pad[0];
    im_fixed text = x + (check && icon ? im_value(pal, IM_VALUE_MenuFlyoutItemDoublePlaceholderThemeThickness)[0] :
                                      check || icon ? col : 0);
    im_fixed trailing = border[2] + padding[2] + margin[2] + pad[2];
    im_fixed arrow = sub ? im_value(pal, IM_VALUE_MenuFlyoutItemChevronMargin)[0]+DIP(12) : 0;
    im_fixed secondary = im_value(pal, IM_VALUE_SplitMenuFlyoutItemChevronButtonWidth)[0];
    if (o->touch && count>1) secondary = larger(secondary,DIP(IM_TOUCH_MIN_DIP));
    /* The split buttons share the space behind the label and chevron.
       Only the minimum width of the background grid depends on the button widths. */
    int64_t fixed = (int64_t)text + trailing + arrow + (hint ? (int64_t)hint + DIP(24) : 0);
    if (fixed >= o->max_width || o->max_height <= top+bottom) return false;
    im_fixed minimum = im_value(pal,o->touch ? IM_VALUE_FlyoutThemeTouchMinWidth : IM_VALUE_FlyoutThemeMinWidth)[0];
    /* The presenter binds the inner ScrollViewer minimum to FlyoutContentMinWidth. */
    minimum += border[0]+padding[0]+padding[2]+border[2];
    if (split) {
        im_fixed primary = o->touch ? DIP(IM_TOUCH_MIN_DIP) : IM_ONE;
        im_fixed controls = border[0]+padding[0]+margin[0]+primary+secondary+margin[2]+padding[2]+border[2];
        if (controls > o->max_width) return false;
        minimum = larger(minimum,controls);
    }
    im_fixed w = fixed + label > o->max_width ? o->max_width :
                 smaller(o->max_width,larger(minimum,(im_fixed)(fixed+label)));
    /* A constrained split needs both actions visible before the first tap.
       Keep the native ScrollViewer minimum for non-split or fixed layouts unless wrapping keeps geometry inside max_width. */
    im_fixed inner = o->touch && !o->wrap_labels && (!split || o->keep_touch_minimum) ? larger(w,minimum) : w;
    im_fixed end = inner-trailing, y = top;
    im_fixed room_all = end-arrow-(hint ? hint+DIP(24) : 0)-text;
    if (o->wrap_labels && room_all > 0) {
        for (size_t i = 0; i < count; ++i) {
            const im_menu_item *item = &items[i];
            if (item->kind == IM_MENU_SEPARATOR || !item->label || !*item->label) continue;
            if (rows[i].label.right <= room_all && !has_line_break(item->label)) continue;
            im_fixed wrap_h = 0;
            if (!measure_label_wrapped(o, item->label, room_all, &wrap_h)) return false;
            im_fixed label_h = whole_dip(larger(wrap_h, line));
            im_fixed height = 0;
            if (!menu_row_height(o, item, label_h, hint_line, vertical, top, bottom, count, &height)) return false;
            extent += (int64_t)height - rows[i].bounds.bottom;
            if (extent > INT32_MAX) return false;
            rows[i].bounds.bottom = height;
            rows[i].label.bottom = label_h;
        }
    }
    im_fixed h = smaller(o->max_height,larger(im_value(pal, IM_VALUE_MenuFlyoutThemeMinHeight)[0],(im_fixed)extent));
    *layout = (im_menu_layout){w,h,(im_fixed)extent,check,icon,{border[0]+padding[0],top,w-border[2]-padding[2],h-bottom}};
    for (size_t i = 0; i < count; ++i) {
        const im_menu_item *item = &items[i];
        im_menu_row r = {0};
        im_fixed hint_margin = item->kind==IM_MENU_COMMAND ? DIP(4) : 0;
        im_fixed height = rows[i].bounds.bottom;
        im_fixed next = y + height;
        r.bounds = (im_rect){layout->viewport.left,y,inner-border[2]-padding[2],next};
        if (item->kind != IM_MENU_SEPARATOR) {
            im_fixed ink_top = y+margin[1]+pad[1];
            im_fixed ink_height = height-vertical;
            im_fixed middle = ink_top + ink_height/2;
            r.primary = r.bounds;
            if (item->kind == IM_MENU_SPLIT) {
                r.primary = (im_rect){r.bounds.left+margin[0],y+margin[1],
                                      r.bounds.right-margin[2]-secondary,next-margin[3]};
                r.secondary = (im_rect){r.primary.right,r.primary.top,r.bounds.right-margin[2],r.primary.bottom};
            }
            if (item->kind == IM_MENU_TOGGLE || item->kind == IM_MENU_RADIO)
                r.check = (im_rect){x,ink_top,x+DIP(12),ink_top+ink_height};
            if (item->icon) {
                im_fixed ix = x + (check ? col : 0);
                r.icon = (im_rect){ix,middle-DIP(8),ix+DIP(16),middle+DIP(8)};
            }
            im_fixed natural = rows[i].label.right;
            im_fixed label_h = rows[i].label.bottom ? rows[i].label.bottom : line;
            im_fixed room = end-arrow-(hint ? hint+DIP(24) : 0)-text;
            im_fixed label_top = ink_top + centered_offset(ink_height,label_h);
            im_fixed label_w = (o->wrap_labels && rows[i].label.bottom) ? room : smaller(room,natural);
            r.label = (im_rect){text,label_top,text+label_w,label_top+label_h};
            if (item->hint && *item->hint) {
                im_fixed hint_top = ink_top+hint_margin+centered_offset(ink_height-hint_margin,hint_line);
                r.hint = (im_rect){end-arrow-hint,hint_top,end-arrow,hint_top+hint_line};
            }
            if (item->kind == IM_MENU_SPLIT || item->kind == IM_MENU_SUBMENU)
                r.chevron = (im_rect){end-DIP(12),ink_top,end,ink_top+ink_height-im_value(pal,IM_VALUE_MenuFlyoutItemChevronMargin)[3]};
            if (o->rtl) {
                r.bounds = mirror(r.bounds,w);
                r.primary = mirror(r.primary,w);
                r.secondary = mirror(r.secondary,w);
                r.check = mirror(r.check,w);
                r.icon = mirror(r.icon,w);
                r.label = mirror(r.label,w);
                r.hint = mirror(r.hint,w);
                r.chevron = mirror(r.chevron,w);
            }
        }
        rows[i] = r;
        y = next;
    }
    return true;
}

static bool enabled(const im_menu *m, size_t index) {
    return index < m->count && !m->items[index].disabled && m->items[index].kind != IM_MENU_SEPARATOR;
}

static size_t selectable(const im_menu *m, size_t from, int direction) {
    for (size_t i = 0; i < m->count; ++i) {
        if (direction > 0) from = from >= m->count-1 ? 0 : from+1;
        else from = !from || from >= m->count ? m->count-1 : from-1;
        if (enabled(m,from)) return from;
    }
    return SIZE_MAX;
}

static im_fixed limit(const im_menu *m) {
    return larger(0,m->layout.extent-m->layout.height);
}

static void scroll(im_menu *m, int64_t offset) {
    m->offset = offset <= 0 ? 0 : offset >= limit(m) ? limit(m) : (im_fixed)offset;
}

static void user_scroll(im_menu *m, int64_t offset) {
    im_fixed before = m->offset;
    scroll(m, offset);
    if (m->offset != before) m->scrolled = true;
}

static im_rect row_interactive_rect(const im_menu *m, size_t index) {
    im_rect r = m->rows[index].primary;
    if (m->items[index].kind != IM_MENU_SPLIT) {
        const im_fixed *margin = im_value(&m->options.palette, IM_VALUE_MenuFlyoutItemMargin);
        r.left += margin[0];
        r.top += margin[1];
        r.right -= margin[2];
        r.bottom -= margin[3];
    }
    return r;
}

static bool has_scroll_edges(const im_menu *m) {
    const im_fixed *margin = im_value(&m->options.palette, IM_VALUE_MenuFlyoutItemMargin);
    im_fixed min_usable = DIP(32) + margin[1] + margin[3] + DIP(4);
    return limit(m) > 0 && (int64_t)m->layout.viewport.bottom - m->layout.viewport.top >= min_usable;
}

static im_rect visible_viewport(const im_menu *m) {
    im_rect v = m->layout.viewport;
    if (has_scroll_edges(m)) {
        if (m->offset > 0) v.top += DIP(16);
        if (m->offset < limit(m)) v.bottom -= DIP(16);
    }
    return v;
}

static im_fixed reveal_pad(int64_t row_h, int64_t vis_h) {
    int64_t spare = vis_h - row_h;
    if (spare <= 0) return 0;
    int64_t half = spare / 2;
    return half < DIP(1) ? (im_fixed)half : DIP(1);
}

static bool row_in_view(const im_menu *m, size_t index) {
    im_rect r = m->rows[index].bounds;
    im_rect v = visible_viewport(m);
    int64_t top = (int64_t)r.top - m->offset;
    int64_t bottom = (int64_t)r.bottom - m->offset;
    if ((int64_t)r.bottom - r.top >= (int64_t)v.bottom - v.top)
        return top <= v.top && bottom >= v.bottom;
    return top >= v.top && bottom <= v.bottom;
}

static void reveal(im_menu *m, size_t index) {
    im_rect r = m->rows[index].bounds;
    im_rect ir = row_interactive_rect(m, index);
    im_rect v = visible_viewport(m);
    int64_t vp_h = (int64_t)m->layout.viewport.bottom - m->layout.viewport.top;
    im_fixed edge = has_scroll_edges(m) ? DIP(16) : 0;
    const im_fixed *margin = im_value(&m->options.palette, IM_VALUE_MenuFlyoutItemMargin);
    int64_t row_h = (int64_t)r.bottom - r.top;
    int64_t vis_h = (int64_t)v.bottom - v.top;
    int64_t interior_h = vp_h - (int64_t)edge * 2;
    im_fixed pad = reveal_pad(row_h, interior_h);
    int64_t top = (int64_t)r.top - m->offset;
    int64_t bottom = (int64_t)r.bottom - m->offset;
    if (row_h >= vis_h) {
        if (vis_h <= (int64_t)margin[1] + margin[3]) {
            int64_t itop = (int64_t)ir.top - m->offset;
            int64_t ibot = (int64_t)ir.bottom - m->offset;
            if (itop < v.bottom && ibot > v.top) return;
            scroll(m, (int64_t)ir.top - m->layout.viewport.top - edge);
            return;
        }
        if (top <= v.top && bottom >= v.bottom) return;
        int64_t target = (int64_t)r.top - m->layout.viewport.top - edge;
        scroll(m, r.top <= m->layout.viewport.top ? 0 : target);
        return;
    }
    if (top - pad < v.top) {
        int64_t target = (int64_t)r.top - pad - m->layout.viewport.top - edge;
        scroll(m, r.top <= m->layout.viewport.top ? 0 : target);
    } else if (bottom + pad > v.bottom) {
        int64_t target = (int64_t)r.bottom + pad - m->layout.viewport.bottom + edge;
        scroll(m, r.bottom >= m->layout.extent - (m->layout.height - m->layout.viewport.bottom) ? limit(m) : target);
    }
}

/* Whether a listener of the peers or a handler ended the menu, which may have given its memory back: then nothing of it is read any more. */
static bool gone(im_peer_tree *tree, im_peer_id root) { return tree && !im_peer_is_alive(tree,root); }

/* Tell the peers that the rows moved from an offset. Without memory they stay where their peers are, as if nobody had scrolled. */
static bool publish_offset(im_menu *m, im_fixed before, bool scrolled) {
    if (!m->tree) return true;
    const im_peer_result told = im_menu_sync_peers(m,m->peer_left,m->peer_top);
    if (told == IM_PEER_ERR_NO_MEMORY) {
        m->offset = before;
        m->scrolled = scrolled;
    }
    return told == IM_PEER_OK;
}

static im_peer_result sync_places(im_menu *m);

static bool focus(im_menu *m, size_t index, bool keyboard);

static bool settle(im_menu *m, bool allow_select) {
    if (!m || !m->open) return false;
    im_peer_tree *tree = m->tree;
    const im_peer_id root = m->peer;
    const im_fixed previous = m->offset;
    const bool scrolled = m->scrolled;
    scroll(m, m->offset);
    if (enabled(m, m->focus) && m->keyboard && !m->scrolled && !row_in_view(m, m->focus))
        reveal(m, m->focus);
    if (previous != m->offset && !publish_offset(m, previous, scrolled)) return false;
    if (!enabled(m, m->hover) || !im_menu_visible_row(m, m->hover, NULL)) m->hover = SIZE_MAX;
    if (!enabled(m, m->pending) || !im_menu_visible_row(m, m->pending, NULL)) m->pending = SIZE_MAX;
    if (!enabled(m, m->pressed) || !im_menu_visible_row(m, m->pressed, NULL)) {
        m->pressed = SIZE_MAX;
        m->pressed_key = 0;
    }
    if (!enabled(m, m->focus) || !im_menu_visible_row(m, m->focus, NULL)) {
        size_t old_focus = m->focus;
        bool was_disabled = !enabled(m, old_focus);
        m->focus = SIZE_MAX;
        if (!m->captured) {
            m->pressed = SIZE_MAX;
            m->pressed_key = 0;
        }
        if (allow_select && m->expanded == SIZE_MAX && !m->scrolled && was_disabled && (old_focus != SIZE_MAX || m->keyboard)) {
            size_t next = selectable(m, old_focus, 1);
            if (next != SIZE_MAX) {
                if (!focus(m, next, true) || gone(tree, root)) return false;
                return settle(m, false);
            }
        }
        if (m->expanded == SIZE_MAX && m->tree && m->tree->focused_peer != m->peer &&
            im_peer_set_focus(m->tree, m->peer) != IM_PEER_OK)
            return false;
    }
    return true;
}

static bool focus(im_menu *m, size_t index, bool keyboard) {
    if (!enabled(m,index)) return false;
    if (!keyboard && !im_menu_visible_row(m, index, NULL)) return false;
    size_t prev_focus = m->focus;
    im_fixed prev_offset = m->offset;
    bool prev_keyboard = m->keyboard, prev_scrolled = m->scrolled;
    m->keyboard = keyboard;
    if (keyboard) m->scrolled = false;
    if (keyboard) reveal(m,index);
    im_peer_tree *tree = m->tree;
    const im_peer_id root = m->peer;
    if (prev_offset != m->offset && !publish_offset(m,prev_offset,prev_scrolled)) {
        if (gone(tree,root)) return false;
        m->keyboard = prev_keyboard;
        m->scrolled = prev_scrolled;
        (void)settle(m, false);
        return false;
    }
    if (m->focus == index) return true;
    m->focus = index;
    const uint64_t generation = m->generation;
    if (!m->handler(m,IM_MENU_FOCUS,index,m->ctx)) {
        if (gone(tree,root) || m->generation != generation) return false;
        bool moved = prev_offset != m->offset;
        m->focus = prev_focus;
        m->offset = prev_offset;
        m->keyboard = prev_keyboard;
        m->scrolled = prev_scrolled;
        if (moved && m->tree) {
            im_peer_result told = im_menu_sync_peers(m,m->peer_left,m->peer_top);
            /* The handler may have changed a label that finds no memory. The rows are back all the same, and so are their peers. */
            if (told == IM_PEER_ERR_NO_MEMORY) told = sync_places(m);
            if (told != IM_PEER_OK) return false;
        }
        (void)settle(m, false);
        return false;
    }
    return true;
}

bool im_menu_restore_selection(im_menu *m) {
    if (!m || !m->open) return false;
    /* The program changed its items: a row that takes the focus now has to be enabled for a client too. */
    if (m->tree && im_menu_sync_peers(m,m->peer_left,m->peer_top) != IM_PEER_OK) return false;
    return settle(m, true);
}

void im_menu_init(im_menu *ctl) {
    if (ctl) *ctl = (im_menu){0};
}

bool im_menu_show(im_menu *m, const im_menu_options *o, const im_menu_item *items,
                  size_t count, im_menu_row *rows, im_menu_handler handler, IM_CONTEXT void *ctx) {
    im_menu_layout layout;
    if (!m || m->open || !handler || !im_menu_measure(o,items,count,&layout,rows)) return false;
    *m = (im_menu){.options=*o,.items=items,.count=count,.rows=rows,.layout=layout,.handler=handler,.ctx=ctx,
                   .generation=m->generation+1,.open=true,.focus=SIZE_MAX,.hover=SIZE_MAX,.pressed=SIZE_MAX,
                   .expanded=SIZE_MAX,.pending=SIZE_MAX,.delay_ms=400};
    m->focus = selectable(m,SIZE_MAX,1);
    m->keyboard = o->keyboard_open && !o->pointer_open;
    /* A finger leaves a split item without focus. A key gives it, in a menu that has the size for touch too. */
    if (o->touch && !m->keyboard && m->focus<count && items[m->focus].kind==IM_MENU_SPLIT) m->focus=SIZE_MAX;
    if (m->focus != SIZE_MAX) reveal(m,m->focus);
    (void)settle(m, false);
    return true;
}

void im_menu_close(im_menu *m) {
    if (!m) return;
    im_peer_tree *tree = m->tree;
    im_peer_id peer = m->peer;
    *m = (im_menu){.generation=m->generation+1};
    if (tree) (void)im_peer_remove(tree,peer);
}

static bool publish(im_menu *m) {
    return !m->tree || im_menu_sync_peers(m,m->peer_left,m->peer_top) == IM_PEER_OK;
}

bool im_menu_activate(im_menu *ctl, size_t index, bool secondary) {
    if (!ctl || !ctl->open || !enabled(ctl,index)) return false;
    im_menu_kind kind = ctl->items[index].kind;
    bool expand = kind == IM_MENU_SUBMENU || (secondary && kind == IM_MENU_SPLIT);
    if (secondary && !expand) return false;
    ctl->pending = SIZE_MAX;
    if (expand) {
        uint64_t generation = ctl->generation;
        im_peer_tree *tree = ctl->tree;
        const im_peer_id root = ctl->peer;
        /* Automation can expand a row outside the visible viewport. Reveal
           it before the popup owner translates the anchor to screen space. */
        im_rect row = ctl->rows[index].bounds, v = visible_viewport(ctl);
        if (row.top-ctl->offset < v.top || row.bottom-ctl->offset > v.bottom || !im_menu_visible_row(ctl, index, NULL)) {
            bool frame = ctl->keyboard; /* The row moves into view whoever opens it. Only a key shows the frame. */
            if (!focus(ctl,index,true) || gone(tree,root) || generation != ctl->generation || !enabled(ctl,index)) return false;
            ctl->keyboard = frame;
        }
        if (!ctl->handler(ctl,IM_MENU_EXPAND,index,ctl->ctx)) {
            if (!gone(tree,root) && ctl->open && ctl->generation == generation) (void)settle(ctl, false);
            return false;
        }
        if (gone(tree,root)) return true;
        if (ctl->generation == generation) {
            /* The popup restores its owner on return. While the submenu
               is pending, keyboard focus stays on the previous item. */
            ctl->focus = index;
            ctl->expanded = index;
            bool ok = publish(ctl);
            if (gone(tree,root)) return false;
            return settle(ctl, false) && ok;
        }
        return true;
    }
    return ctl->handler(ctl,IM_MENU_EXECUTE,index,ctl->ctx);
}

static uint32_t fold(uint32_t c) {
    size_t n = 0;
    uint32_t out;
    if (im_unicode_casefold(IM_CASEFOLD_SIMPLE,&c,1,&out,1,&n) != IM_UNICODE_OK || n != 1) return c;
    return out;
}

bool im_menu_context_key(const im_input_event *event) {
    if (!event || event->kind != IM_INPUT_KEY_DOWN || event->key_repeat) return false;
    unsigned mods = event->mods & (IM_INPUT_MOD_SHIFT | IM_INPUT_MOD_ALT | IM_INPUT_MOD_CTRL);
    return (event->key == 0x5d && !mods) || (event->key == 0x79 && mods == IM_INPUT_MOD_SHIFT);
}

static bool on_key(im_menu *m, const im_input_event *e) {
    int key = e->kind == IM_INPUT_TEXT ? 0 : e->key;
    /* MenuFlyoutKeyPressProcess.h invokes on release. Tab stays inside the presenter. */
    if (e->kind == IM_INPUT_KEY_UP) {
        if (!m->pressed_key || key != m->pressed_key) return false;
        size_t index = m->pressed;
        m->pressed_key = 0;
        m->pressed = SIZE_MAX;
        return index==m->focus && !m->captured && im_menu_visible_row(m, index, NULL) && im_menu_activate(m,index,false);
    }
    if (m->pressed_key) {
        if (e->kind==IM_INPUT_TEXT || key==m->pressed_key) return true;
        m->pressed_key = 0;
        m->pressed = SIZE_MAX;
    }
    m->pending = SIZE_MAX;
    m->edge = 0;
    if (key == IM_VK_TAB) return true;
    if (key == IM_VK_ESCAPE || key == IM_VK_MENU)
        return m->handler(m,IM_MENU_DISMISS,m->focus,m->ctx);
    if (key == IM_VK_UP || key == IM_VK_DOWN || (!m->options.winui_navigation && (key == 0x23 || key == 0x24))) {
        int direction = key == IM_VK_UP || key == 0x23 ? -1 : 1;
        return focus(m,selectable(m,key == 0x23 || key == 0x24 ? SIZE_MAX : m->focus,direction),true);
    }
    if (key == IM_VK_RETURN || key == IM_VK_SPACE) {
        if (!enabled(m,m->focus) || !im_menu_visible_row(m, m->focus, NULL) || e->key_repeat || m->captured) return false;
        m->pressed_key = key;
        m->pressed = m->focus;
        m->secondary = false;
        return true;
    }
    if (key == IM_VK_LEFT || key == IM_VK_RIGHT) {
        if ((key == IM_VK_RIGHT) != (m->options.rtl && !m->options.winui_navigation)) return im_menu_activate(m,m->focus,true);
        return m->handler(m,IM_MENU_COLLAPSE,m->focus,m->ctx);
    }
    uint32_t cp = e->kind == IM_INPUT_TEXT ? e->codepoint : (uint32_t)key;
    if (cp < 32 || (e->mods & IM_INPUT_MOD_CTRL)) return false;
    if (e->kind == IM_INPUT_TEXT && cp == ' ' && !(e->mods & IM_INPUT_MOD_ALT) && !im_menu_visible_row(m, m->focus, NULL)) return false;
    bool access = (e->mods & IM_INPUT_MOD_ALT) != 0;
    if (!access && (m->options.winui_navigation || e->kind != IM_INPUT_TEXT)) return false;
    size_t index = m->focus;
    for (size_t i = 0; i < m->count; ++i) {
        index = index >= m->count-1 ? 0 : index+1;
        if (!enabled(m,index)) continue;
        const im_menu_item *item = &m->items[index];
        if (access) {
            if (fold(item->access_key) == fold(cp)) return im_menu_activate(m,index,false);
        } else {
            uint32_t first;
            im_utf8_decode(item->label,length(item->label),&first);
            if (fold(first) == fold(cp)) return focus(m,index,true);
        }
    }
    return false;
}

static void cancel_pointer(im_menu *m) {
    m->pressed_key = 0;
    m->captured = m->panning = false;
    m->pressed = m->hover = m->pending = SIZE_MAX;
    m->edge = 0;
}

static bool inside(im_rect r, im_fixed x, im_fixed y) {
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}

static bool on_touch(im_menu *m, im_fixed y) {
    int64_t delta = (int64_t)m->pointer_y-y;
    if (!m->panning && delta < DIP(4) && delta > -DIP(4)) return false;
    user_scroll(m,m->offset+delta);
    m->pointer_y = y;
    m->panning = true;
    m->pressed = m->pending = SIZE_MAX;
    m->edge = 0;
    return true;
}

/* A touch opening retains WinUI's inner minimum. On hover, arrange both
   split buttons inside the viewport before choosing which one to highlight.
   A press without hover still targets the button that was drawn. */
static bool fit_split_buttons(im_menu *m) {
    im_rect v = m->layout.viewport;
    bool changed = false;
    for (size_t i=0; i<m->count; ++i) {
        if (m->items[i].kind!=IM_MENU_SPLIT) continue;
        im_menu_row *r = &m->rows[i];
        im_fixed shift = m->options.rtl ? v.left-r->bounds.left : v.right-r->bounds.right;
        if (!shift) continue;
        changed = true;
        r->bounds.left = v.left;
        r->bounds.right = v.right;
        r->secondary.left += shift;
        r->secondary.right += shift;
        r->chevron.left += shift;
        r->chevron.right += shift;
        bool hint = r->hint.right>r->hint.left;
        if (hint) {
            r->hint.left += shift;
            r->hint.right += shift;
        }
        if (m->options.rtl) {
            r->primary.left = r->secondary.right;
            r->label.left = larger(r->label.left,hint ? r->hint.right+DIP(24) : r->primary.left);
        } else {
            r->primary.right = r->secondary.left;
            r->label.right = smaller(r->label.right,hint ? r->hint.left-DIP(24) : r->primary.right);
        }
    }
    return changed;
}

static bool on_pen(const im_input_event *e) { return im_input_pen_is_tip(e); }

static bool on_pointer(im_menu *m, const im_input_event *e, im_fixed x, im_fixed y) {
    if (m->captured && m->pointer != e->pointer_id) return false;
    if (e->kind == IM_INPUT_POINTER_CANCEL || (e->device == IM_DEVICE_PEN && !on_pen(e))) {
        cancel_pointer(m);
        return true;
    }
    if (e->kind == IM_INPUT_POINTER_WHEEL) {
        cancel_pointer(m);
        user_scroll(m,m->offset-(int64_t)e->wheel_dy*DIP(48)/120);
        return true;
    }
    if (e->kind == IM_INPUT_POINTER_MOVE && m->captured && e->device == IM_DEVICE_TOUCH)
        return on_touch(m,y);
    im_rect v = m->layout.viewport;
    bool touch = e->device==IM_DEVICE_TOUCH;
    if (touch && m->count==1 && !limit(m) && y>=0 && y<m->layout.height)
        y=larger(v.top,smaller(y,v.bottom-1));
    if (!inside(v,x,y)) {
        m->hover = m->pending = SIZE_MAX;
        m->edge = 0;
        if (e->kind == IM_INPUT_POINTER_UP) cancel_pointer(m);
        return false;
    }
    if (m->options.touch && !touch && !m->captured && e->kind==IM_INPUT_POINTER_MOVE &&
        fit_split_buttons(m)) {
        uint64_t generation = m->generation;
        if (!publish(m) || m->generation!=generation || !m->open) return false;
    }
    im_rect visible = visible_viewport(m);
    int edge = y < visible.top ? -1 : y >= visible.bottom ? 1 : 0;
    if (edge != m->edge) {
        m->edge = edge;
        m->due = e->timestamp_ms + 80;
        m->pending = SIZE_MAX;
    }
    if (edge) {
        if (e->kind == IM_INPUT_POINTER_DOWN) user_scroll(m,(int64_t)m->offset+edge*DIP(16));
        if (e->kind == IM_INPUT_POINTER_UP) cancel_pointer(m);
        return true;
    }
    size_t i = 0;
    while (i < m->count && !inside(m->rows[i].bounds,x,y+m->offset)) ++i;
    if (i < m->count && m->items[i].kind != IM_MENU_SEPARATOR && !im_menu_visible_row(m, i, NULL)) i = m->count;
    bool secondary = i < m->count && inside(m->rows[i].secondary,x,y+m->offset);
    if (touch && i<m->count && m->items[i].kind==IM_MENU_SPLIT) {
        /* Both buttons extend through their padding, but never across the divider. */
        im_rect button = m->rows[i].secondary;
        secondary = m->options.rtl ? x<button.right : x>=button.left;
    } else if (i < m->count && m->items[i].kind == IM_MENU_SPLIT && !secondary &&
        !inside(m->rows[i].primary,x,y+m->offset)) i = m->count;
    if (e->kind == IM_INPUT_POINTER_UP) {
        bool invoke = m->captured && !m->panning && m->pressed == i && m->secondary == secondary;
        cancel_pointer(m);
        return invoke && im_menu_activate(m,i,secondary);
    }
    if (e->kind == IM_INPUT_POINTER_DOWN) {
        if (!enabled(m,i)) return false;
        m->pressed_key = 0;
        m->captured = true;
        m->pointer = e->pointer_id;
        m->pressed = i;
        m->secondary = secondary;
        m->pointer_y = y;
        m->pending = SIZE_MAX;
        return m->items[i].kind==IM_MENU_SUBMENU || focus(m,i,false);
    }
    if (e->kind != IM_INPUT_POINTER_MOVE) return false;
    if (m->hover != i || m->secondary != secondary) {
        m->hover = i;
        m->pending = SIZE_MAX;
        if (!m->captured) m->secondary = secondary;
        if (enabled(m,i) && !m->captured && e->device != IM_DEVICE_TOUCH) {
            if (m->items[i].kind == IM_MENU_SUBMENU || secondary) {
                m->pending = i;
                m->due = e->timestamp_ms + m->delay_ms;
            }
            return m->items[i].kind==IM_MENU_SUBMENU || focus(m,i,false);
        }
    }
    return i < m->count;
}

static bool dispatch(im_menu *m, const im_input_event *event, im_fixed scale) {
    if (!m || !m->open || !event || scale <= 0) return false;
    if (event->kind == IM_INPUT_KEY_DOWN || event->kind == IM_INPUT_KEY_UP || event->kind == IM_INPUT_TEXT) return on_key(m,event);
    if (event->kind == IM_INPUT_FOCUS_LOST) return m->handler(m,IM_MENU_DISMISS,m->focus,m->ctx);
    if (event->kind == IM_INPUT_POINTER_LEAVE) {
        m->edge = 0;
        m->hover = m->pending = SIZE_MAX;
        return true;
    }
    if (event->kind > IM_INPUT_POINTER_WHEEL) return false;
    int64_t x = (int64_t)event->dev_x*IM_ONE/scale, y = (int64_t)event->dev_y*IM_ONE/scale;
    if (x < INT32_MIN || x > INT32_MAX || y < INT32_MIN || y > INT32_MAX) return false;
    return on_pointer(m,event,(im_fixed)x,(im_fixed)y);
}

bool im_menu_input(im_menu *m, const im_input_event *event, im_fixed scale) {
    if (!m) return false;
    const im_fixed before = m->offset;
    const bool scrolled = m->scrolled;
    uint64_t generation = m->generation;
    im_peer_tree *tree = m->tree;
    const im_peer_id root = m->peer;
    bool handled = dispatch(m,event,scale);
    if (tree && !im_peer_is_alive(tree,root)) return handled; /* whoever heard of it closed the menu, and may have given its memory back */
    /* Keyboard focus publishes before notifying its handler. */
    if (m->generation == generation && m->open) {
        const bool published = !event || event->kind > IM_INPUT_POINTER_WHEEL || m->offset == before || publish_offset(m,before,scrolled);
        if (gone(tree,root) || !settle(m, false) || !published) return false;
    }
    return handled;
}

bool im_menu_tick(im_menu *m, uint64_t generation, uint32_t now_ms) {
    if (!m || !m->open || generation != m->generation || now_ms-m->due > INT32_MAX) return false;
    im_peer_tree *tree = m->tree;
    const im_peer_id root = m->peer;
    if (m->edge) {
        const im_fixed old = m->offset;
        const bool scrolled = m->scrolled;
        user_scroll(m,(int64_t)m->offset+m->edge*DIP(12));
        m->due = now_ms + 60;
        if (old == m->offset) m->edge = 0;
        if (old == m->offset) return false;
        const bool published = publish_offset(m,old,scrolled);
        return !gone(tree,root) && settle(m, false) && published;
    }
    bool handled = m->pending != SIZE_MAX && im_menu_activate(m,m->pending,true);
    if (gone(tree,root)) return handled;
    if (m->open && m->generation == generation && !settle(m, false)) return false;
    return handled;
}

static size_t peer_index(const im_menu *m, im_peer_tree *tree, im_peer_id id) {
    if (m->tree == tree && m->open)
        for (size_t i=0; i<m->count; ++i) if (m->rows[i].peer == id) return i;
    return SIZE_MAX;
}

static im_peer_result invoke(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    im_menu *m = ctx;
    size_t index = peer_index(m,tree,id);
    if (index == SIZE_MAX) return IM_PEER_ERR_REMOVED;
    return im_menu_activate(m,index,false) ? IM_PEER_OK : IM_PEER_ERR_DISABLED;
}

static im_peer_result toggle_state(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx, im_peer_toggle_state *out) {
    im_menu *m = ctx;
    size_t index = peer_index(m,tree,id);
    if (index == SIZE_MAX) return IM_PEER_ERR_REMOVED;
    *out = m->items[index].checked ? IM_TOGGLE_STATE_ON : IM_TOGGLE_STATE_OFF;
    return IM_PEER_OK;
}

static im_peer_result expand(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    im_menu *m = ctx;
    size_t index = peer_index(m,tree,id);
    if (index == SIZE_MAX) return IM_PEER_ERR_REMOVED;
    return m->expanded == index || im_menu_activate(m,index,true) ? IM_PEER_OK : IM_PEER_ERR_DISABLED;
}

static im_peer_result collapse(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    im_menu *m = ctx;
    size_t index = peer_index(m,tree,id);
    if (index == SIZE_MAX) return IM_PEER_ERR_REMOVED;
    if (m->expanded != index) return IM_PEER_OK;
    uint64_t generation = m->generation;
    const im_peer_id root = m->peer;
    if (!m->handler(m,IM_MENU_COLLAPSE,index,m->ctx)) return IM_PEER_ERR_INVALID;
    if (gone(tree,root)) return IM_PEER_OK; /* the whole menu closed, and this row with it */
    if (generation == m->generation) {
        m->expanded = SIZE_MAX;
        if (!publish(m)) return IM_PEER_ERR_REMOVED;
    }
    return IM_PEER_OK;
}

static im_peer_result expand_state(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx, im_peer_expand_state *out) {
    im_menu *m = ctx;
    size_t index = peer_index(m,tree,id);
    if (index == SIZE_MAX) return IM_PEER_ERR_REMOVED;
    *out = m->expanded == index ? IM_EXPAND_EXPANDED : IM_EXPAND_COLLAPSED;
    return IM_PEER_OK;
}

static void removed(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    im_menu *m = ctx;
    if (m->tree == tree && m->peer == id) {
        m->tree = NULL;
        m->peer = IM_PEER_NONE;
    }
}

static uint32_t row_flags(const im_menu *m, size_t i) {
    uint32_t flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT;
    if (enabled(m,i)) flags |= IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    if (m->expanded == i) flags |= IM_PEER_STATE_EXPANDED;
    if (m->items[i].checked) flags |= IM_PEER_STATE_SELECTED;
    if (m->tree && m->tree->focused_peer == m->rows[i].peer && m->rows[i].peer) flags |= IM_PEER_STATE_FOCUSED;
    return flags;
}

bool im_menu_visible_row(const im_menu *m, size_t index, im_rect *out) {
    if (!m || !m->open || index >= m->count || m->items[index].kind == IM_MENU_SEPARATOR) return false;
    im_rect visible = visible_viewport(m);
    im_rect r = row_interactive_rect(m, index);
    int64_t top = (int64_t)r.top - m->offset;
    int64_t bottom = (int64_t)r.bottom - m->offset;
    im_fixed left = larger(visible.left, r.left);
    im_fixed right = smaller(visible.right, r.right);
    if (top < visible.top) top = visible.top;
    if (bottom > visible.bottom) bottom = visible.bottom;
    if (bottom <= top || right <= left) return false;
    if (out) *out = (im_rect){left, (im_fixed)top, right, (im_fixed)bottom};
    return true;
}

/* Whether the menu that these peers belong to is still the one that is open. The peer is asked first: while it lives the menu does. */
static bool same_menu(const im_menu *m, im_peer_tree *tree, im_peer_id root, uint64_t generation) {
    return im_peer_is_alive(tree,root) && m->generation == generation && m->tree == tree;
}

/* The texts of a row, which may need memory. */
static im_peer_result sync_texts(im_menu *m, im_peer_tree *tree, im_peer_id root, uint64_t generation, size_t i) {
    const im_menu_item *item = &m->items[i];
    const im_peer_id id = m->rows[i].peer;
    im_peer_result result = im_peer_set_name(tree,id,item->label,length(item->label));
    if (!same_menu(m,tree,root,generation)) return IM_PEER_ERR_REMOVED;
    if (result == IM_PEER_OK) result = im_peer_set_accelerator_key(tree,id,item->hint,length(item->hint));
    if (!same_menu(m,tree,root,generation)) return IM_PEER_ERR_REMOVED;
    char key[4] = {0};
    const char *sequence = item->access_sequence;
    size_t n = sequence ? length(sequence) : access_key_utf8(item->access_key,key);
    if (result == IM_PEER_OK) result = im_peer_set_access_key(tree,id,sequence ? sequence : key,n);
    return result;
}

/* Where a row is and what state it has. A row has no peer below it, so this needs no memory. */
static im_peer_result sync_place(im_menu *m, im_peer_tree *tree, im_peer_id root, uint64_t generation, size_t i) {
    im_rect r = {0};
    uint32_t flags = row_flags(m,i);
    if (!im_menu_visible_row(m,i,&r)) {
        flags |= IM_PEER_STATE_OFFSCREEN;
        r = (im_rect){0};
    } else {
        r.left += m->peer_left;
        r.right += m->peer_left;
        r.top += m->peer_top;
        r.bottom += m->peer_top;
    }
    const im_peer_id id = m->rows[i].peer;
    const im_peer_result result = im_peer_set_bounds(tree,id,r);
    if (!same_menu(m,tree,root,generation)) return IM_PEER_ERR_REMOVED;
    return result == IM_PEER_OK ? im_peer_set_state_flags(tree,id,flags) : result;
}

/* Where all is and what state it has: what a scroll changes. Not refused for want of memory. IM_PEER_ERR_REMOVED when a listener ended the menu. */
static im_peer_result sync_places(im_menu *m) {
    im_peer_tree *tree = m->tree;
    const im_peer_id root = m->peer;
    const uint64_t generation = m->generation;
    im_peer_result result = im_peer_set_bounds(tree,root,(im_rect){m->peer_left,m->peer_top,m->peer_left+m->layout.width,m->peer_top+m->layout.height});
    if (!same_menu(m,tree,root,generation)) return IM_PEER_ERR_REMOVED;
    for (size_t i=0; result==IM_PEER_OK && i<m->count; ++i) {
        if (m->items[i].kind==IM_MENU_SEPARATOR) continue;
        result = sync_place(m,tree,root,generation,i);
        if (!same_menu(m,tree,root,generation)) return IM_PEER_ERR_REMOVED;
    }
    return result;
}

im_peer_result im_menu_sync_peers(im_menu *m, im_fixed left, im_fixed top) {
    if (!m || !m->tree || !m->open) return IM_PEER_ERR_INVALID;
    if (left > INT32_MAX-m->layout.width || top > INT32_MAX-m->layout.height) return IM_PEER_ERR_OUT_OF_RANGE;
    im_peer_tree *tree = m->tree;
    const im_peer_id root = m->peer;
    const uint64_t generation = m->generation;
    /* All that can be refused comes first: without memory no row has moved. */
    for (size_t i=0; i<m->count; ++i) {
        if (m->items[i].kind==IM_MENU_SEPARATOR) continue;
        const im_peer_result result = sync_texts(m,tree,root,generation,i);
        if (!same_menu(m,tree,root,generation)) return IM_PEER_ERR_REMOVED;
        if (result != IM_PEER_OK) return result;
    }
    m->peer_left = left;
    m->peer_top = top;
    return sync_places(m);
}

im_peer_result im_menu_create_peer(im_menu *m, im_peer_tree *tree, im_peer_id parent, im_peer_id *out) {
    if (!m || !m->open || !tree || !out || m->tree) return IM_PEER_ERR_INVALID;
    *out = IM_PEER_NONE;
    static const im_peer_pattern_ops ops = {
        .invoke=invoke,.toggle=invoke,.get_toggle_state=toggle_state,
        .expand=expand,.collapse=collapse,.get_expand_state=expand_state
    };
    static const char *const classes[] = {"MenuFlyoutItem","ToggleMenuFlyoutItem","RadioMenuFlyoutItem",
                                          "MenuFlyoutSubItem","SplitMenuFlyoutItem","MenuFlyoutSeparator"};
    im_peer_desc desc = {.role=IM_ROLE_MENU,.state_flags=IM_PEER_STATE_ENABLED|IM_PEER_STATE_CONTROL_ELEMENT,
                         .inventory_id=IM_MENU_INVENTORY_ID,.class_name="MenuFlyoutPresenter",
                         .pattern_ctx=m,.on_removed=removed,
                         .owner_tree=&m->tree,.owner_id=&m->peer}; /* set before a listener hears of it, which may end the menu */
    uint64_t generation = m->generation;
    im_peer_id root;
    im_peer_result result = im_peer_create(tree,parent,&desc,&root);
    if (result != IM_PEER_OK) return result; /* the menu closed, and its peer went with it */
    for (size_t i=0; i<m->count; ++i) {
        im_menu_kind kind = m->items[i].kind;
        if (kind == IM_MENU_SEPARATOR) continue;
        uint32_t patterns = kind == IM_MENU_SUBMENU ? IM_PAT_EXPAND_COLLAPSE :
            kind == IM_MENU_SPLIT ? IM_PAT_EXPAND_COLLAPSE|IM_PAT_INVOKE :
            kind == IM_MENU_TOGGLE || kind == IM_MENU_RADIO ? IM_PAT_TOGGLE : IM_PAT_INVOKE;
        im_peer_desc child = {.role=IM_ROLE_MENUITEM,
            .state_flags=row_flags(m,i),.inventory_id=IM_MENU_INVENTORY_ID,.class_name=classes[kind],
            .explicit_name=m->items[i].label,.pattern_mask=patterns,.pattern_ctx=m,.pattern_ops=&ops,.owner_id=&m->rows[i].peer};
        im_peer_id id;
        result = im_peer_create(tree,root,&child,&id);
        if (result != IM_PEER_OK) break; /* perhaps with the whole menu */
        if (generation != m->generation || m->tree != tree) return IM_PEER_ERR_REMOVED;
    }
    if (result == IM_PEER_OK) result = im_menu_sync_peers(m,0,0);
    if (result != IM_PEER_OK) (void)im_peer_remove(tree,root);
    else *out = root;
    return result;
}

const char *im_template_menu(void) {
    return IM_MENU_TEMPLATE_KEY;
}

static int64_t scale_dip64(int64_t value, im_fixed scale) {
    return value * (int64_t)scale / IM_ONE;
}

static im_fixed scale_dip(im_fixed value, im_fixed scale) {
    int64_t v = scale_dip64(value, scale);
    return v < INT32_MIN ? INT32_MIN : v > INT32_MAX ? INT32_MAX : (im_fixed)v;
}

static im_rect device_rect(im_rect r, im_fixed scale) {
    return (im_rect){scale_dip(r.left,scale),scale_dip(r.top,scale),
                     scale_dip(r.right,scale),scale_dip(r.bottom,scale)};
}

static im_rect translate(im_rect r, im_fixed x, im_fixed y) {
    return (im_rect){r.left+x,r.top+y,r.right+x,r.bottom+y};
}

static im_radii corners(const im_surface *s, bool outer) {
    im_fixed radius = scale_dip(im_value(&s->palette,outer ? IM_VALUE_OverlayCornerRadius :
                                                           IM_VALUE_ControlCornerRadius)[0],s->scale);
    return (im_radii){radius,radius,radius,radius};
}

static void im_state_menu(const im_menu *m, size_t i, im_engine_state *state, uint32_t now) {
    static const im_engine_template_id ids[] = {
        IM_ENGINE_TEMPLATE_MENU_ITEM, IM_ENGINE_TEMPLATE_MENU_TOGGLE, IM_ENGINE_TEMPLATE_MENU_RADIO,
        IM_ENGINE_TEMPLATE_MENU_SUB_ITEM, IM_ENGINE_TEMPLATE_MENU_SPLIT, IM_ENGINE_TEMPLATE_MENU_SEPARATOR
    };
    const im_menu_item *item = &m->items[i];
    im_engine_states_init(state,ids[item->kind],&m->options.palette);
    im_engine_states_set_reduced_motion(state,m->options.reduced_motion,now);
    const char *common = "Normal";
    if (item->disabled) common = "Disabled";
    else if (m->expanded == i) common = "SubMenuOpened";
    else if ((m->captured || m->pressed_key) && m->pressed == i) {
        common = item->kind != IM_MENU_SPLIT ? "Pressed" : m->secondary ? "SecondaryPressed" : "PrimaryPressed";
    } else if (m->hover == i) {
        common = item->kind != IM_MENU_SPLIT ? "PointerOver" : m->secondary ? "SecondaryPointerOver" : "PrimaryPointerOver";
    }
    im_engine_states_go_to(state,common,now);
    if (item->kind == IM_MENU_TOGGLE || item->kind == IM_MENU_RADIO) {
        im_engine_states_go_to(state,item->icon ? (item->checked ? "CheckedWithIcon" : "UncheckedWithIcon") :
                                                   (item->checked ? "Checked" : "Unchecked"),now);
    } else {
        bool checks = m->layout.checks, icons = m->layout.icons;
        im_engine_states_go_to(state,checks ? (icons ? "CheckAndIconPlaceholder" : "CheckPlaceholder") :
                                              (icons ? "IconPlaceholder" : "NoPlaceholder"),now);
    }
    im_engine_states_go_to(state,default_padding(&m->options) ? "DefaultPadding" : "NarrowPadding",now);
    if (item->kind != IM_MENU_SPLIT && item->kind != IM_MENU_SUBMENU)
        im_engine_states_go_to(state,item->hint && *item->hint ? "KeyboardAcceleratorTextVisible" :
                                                                 "KeyboardAcceleratorTextCollapsed",now);
}

static bool menu_text(const im_menu_options *o, im_surface *s, im_rect logical_r, im_fixed ox, im_fixed oy,
                      const char *text, bool hint, bool wrap, uint32_t ink) {
    int64_t logical_w = (int64_t)logical_r.right - (int64_t)logical_r.left;
    if (!text || !*text || logical_w <= 0) return true;
    if (logical_w > INT32_MAX) return false;
    int64_t dev_left = scale_dip64((int64_t)logical_r.left + ox, s->scale);
    int64_t dev_top = scale_dip64((int64_t)logical_r.top + oy, s->scale);
    int64_t dev_right = scale_dip64((int64_t)logical_r.right + ox, s->scale);
    int64_t dev_bottom = scale_dip64((int64_t)logical_r.bottom + oy, s->scale);
    int64_t dev_w = dev_right - dev_left;
    int64_t dev_h = dev_bottom - dev_top;
    if (dev_w <= 0 || dev_h <= 0) return true;
    if (dev_w > INT32_MAX) return false;
    int64_t sw = (int64_t)s->width * IM_ONE;
    int64_t sh = (int64_t)s->height * IM_ONE;
    int64_t cl = dev_left > 0 ? dev_left : 0;
    int64_t ct = dev_top > 0 ? dev_top : 0;
    int64_t cr = dev_right < sw ? dev_right : sw;
    int64_t cb = dev_bottom < sh ? dev_bottom : sh;
    if (cr <= cl || cb <= ct) return true;
    if (cl > INT32_MAX || ct > INT32_MAX || cr > INT32_MAX || cb > INT32_MAX) return false;
    im_rect clip = {(im_fixed)cl, (im_fixed)ct, (im_fixed)cr, (im_fixed)cb};
    im_text_style t = menu_style(o, hint);
    int64_t font_sz64 = scale_dip64(t.font_size, s->scale);
    int64_t line_h64 = scale_dip64(t.line_height, s->scale);
    if (font_sz64 <= 0 || font_sz64 > INT32_MAX || line_h64 <= 0 || line_h64 > INT32_MAX) return false;
    size_t n = length(text);
    im_para_align align = o->rtl != hint ? IM_PARA_ALIGN_RIGHT : IM_PARA_ALIGN_LEFT;
    im_bidi_base_dir base_dir = o->rtl ? IM_BIDI_BASE_RTL : IM_BIDI_BASE_LTR;
    if (!wrap || s->scale == IM_ONE) {
        im_para_run run = {.byte_end = (uint32_t)n, .font = t.font, .font_size = (im_fixed)font_sz64,
                           .color = ink, .kerning = true};
        im_para_style style = {.max_width = (im_fixed)dev_w, .line_height = (im_fixed)line_h64,
            .max_lines = wrap ? 0 : 1, .trim = IM_PARA_TRIM_NONE, .wrap = wrap ? IM_PARA_WRAP : IM_PARA_NO_WRAP,
            .align = align, .base_dir = base_dir};
        im_paragraph para;
        if (!im_paragraph_build(&para, o->alloc, text, n, &run, 1, &style)) return false;
        bool ok = im_layer_push_clip_rect(s->layers, clip);
        if (ok) {
            ok = im_paragraph_draw(s, o->alloc, &para, dev_left, dev_top + (dev_h - para.height) / 2);
            im_layer_pop_clip(s->layers);
        }
        im_paragraph_destroy(&para);
        return ok;
    }
    im_para_run lrun = {.byte_end = (uint32_t)n, .font = t.font, .font_size = t.font_size,
                        .color = ink, .kerning = true};
    im_para_style lstyle = {.max_width = (im_fixed)logical_w, .line_height = t.line_height,
        .max_lines = 0, .trim = IM_PARA_TRIM_NONE, .wrap = IM_PARA_WRAP,
        .align = align, .base_dir = base_dir};
    im_paragraph logical_para;
    if (!im_paragraph_build(&logical_para, o->alloc, text, n, &lrun, 1, &lstyle)) return false;
    for (uint32_t ri = 0; ri < logical_para.run_count; ++ri)
        logical_para.runs[ri].font_size = (im_fixed)font_sz64;
    logical_para.height = scale_dip64(logical_para.height, s->scale);
    for (uint32_t li = 0; li < logical_para.line_count; ++li) {
        im_para_line *ln = &logical_para.lines[li];
        ln->x = scale_dip64(ln->x, s->scale);
        ln->y = scale_dip64(ln->y, s->scale);
        ln->width = scale_dip64(ln->width, s->scale);
        ln->full_width = scale_dip64(ln->full_width, s->scale);
        ln->height = scale_dip(ln->height, s->scale);
        ln->baseline = scale_dip(ln->baseline, s->scale);
        for (uint32_t gi = 0; gi < ln->glyph_count; ++gi) {
            im_para_glyph *g = &logical_para.glyphs[ln->glyph_start + gi];
            g->x = scale_dip64(g->x, s->scale);
            g->y = scale_dip64(g->y, s->scale);
            g->x_offset = scale_dip(g->x_offset, s->scale);
            g->y_offset = scale_dip(g->y_offset, s->scale);
            g->advance = scale_dip(g->advance, s->scale);
            g->stretch = scale_dip(g->stretch, s->scale);
        }
    }
    bool ok = im_layer_push_clip_rect(s->layers, clip);
    if (ok) {
        ok = im_paragraph_draw(s, o->alloc, &logical_para, dev_left, dev_top + (dev_h - logical_para.height) / 2);
        im_layer_pop_clip(s->layers);
    }
    im_paragraph_destroy(&logical_para);
    return ok;
}

static uint32_t state_color(const im_surface *s, const im_engine_state *state, const char *target,
                            const char *property, enum im_brush_id fallback, uint32_t now) {
    uint32_t base = im_brush_over(&s->palette,fallback,0,IM_ONE,s->scale);
    return im_engine_states_sample_color(state,target,property,now,base);
}

static bool draw_row(const im_menu *m, size_t i, im_surface *s, im_fixed x, im_fixed y, uint32_t now) {
    const im_menu_row *row = &m->rows[i];
    const im_menu_item *item = &m->items[i];
    const im_menu_options *o = &m->options;
    im_rect bounds = translate(row->bounds,x,y);
    if (item->kind == IM_MENU_SEPARATOR) {
        const im_fixed *pad = im_value(&s->palette,IM_VALUE_MenuFlyoutSeparatorThemePadding);
        bounds.left += pad[0];
        bounds.top += pad[1];
        bounds.right -= pad[2];
        bounds.bottom -= pad[3];
        im_fill(s,device_rect(bounds,s->scale),(im_radii){0},IM_BRUSH_MenuFlyoutSeparatorBackground);
        return true;
    }
    im_engine_state state;
    im_state_menu(m,i,&state,now);
    bool split = item->kind == IM_MENU_SPLIT;
    bool toggle = item->kind == IM_MENU_TOGGLE || item->kind == IM_MENU_RADIO;
    im_radii radii = corners(s,false);
    const im_fixed *margin = im_value(&s->palette,IM_VALUE_MenuFlyoutItemMargin);
    for (unsigned part=0; part<(split ? 2u : 1u); ++part) {
        im_rect area = translate(part ? row->secondary : row->primary,x,y);
        if (!split) {
            area.left += margin[0];
            area.right -= margin[2];
            area.top += margin[1];
            area.bottom -= margin[3];
        }
        const char *target = !split ? "LayoutRoot" : part ? "SecondaryButton" : "PrimaryButton";
        uint32_t fill = state_color(s,&state,target,"Background",IM_BRUSH_MenuFlyoutItemBackground,now);
        im_fill_argb(s,device_rect(area,s->scale),radii,fill);
        if (s->palette.theme == IM_THEME_HIGH_CONTRAST && (m->hover == i || m->pressed == i))
            im_stroke(s,device_rect(area,s->scale),radii,s->scale,IM_BRUSH_SystemControlForegroundBaseHighBrush);
    }
    if (split) {
        im_fixed edge = x + (o->rtl ? row->secondary.right : row->secondary.left-IM_ONE);
        im_fixed h = im_value(&s->palette,IM_VALUE_SplitMenuFlyoutItemSeparatorHeight)[0];
        im_fixed top = bounds.top + (bounds.bottom-bounds.top-h)/2;
        im_rect divider = {edge,top,edge+IM_ONE,top+h};
        im_fill(s,device_rect(divider,s->scale),(im_radii){0},IM_BRUSH_SplitMenuFlyoutItemButtonDividerBrush);
    }
    uint32_t text = state_color(s,&state,"TextBlock","Foreground",IM_BRUSH_MenuFlyoutItemForeground,now);
    uint32_t hint = state_color(s,&state,"KeyboardAcceleratorTextBlock","Foreground",
        toggle ? IM_BRUSH_ToggleMenuFlyoutItemKeyboardAcceleratorTextForeground :
                 IM_BRUSH_MenuFlyoutItemKeyboardAcceleratorTextForeground,now);
    im_fixed body_line = menu_style(o, false).line_height;
    bool wrap_label = o->wrap_labels && ((row->label.bottom - row->label.top) > body_line || has_line_break(item->label));
    if (!menu_text(o,s,row->label,x,y,item->label,false,wrap_label,text) ||
        !menu_text(o,s,row->hint,x,y,item->hint,true,false,hint)) return false;
    if (item->icon && !im_icon_draw(s,o->alloc,item->icon,IM_ICON_REGULAR,translate(row->icon,x,y),text,text,o->rtl))
        return false;
    if (toggle && item->checked) {
        uint32_t ink = state_color(s,&state,"CheckGlyph","Foreground",IM_BRUSH_ToggleMenuFlyoutItemCheckGlyphForeground,now);
        im_icon_id mark = item->kind == IM_MENU_TOGGLE ? IM_ICON_CHECKMARK : IM_ICON_CIRCLE_FILL;
        if (!im_icon_draw(s,o->alloc,mark,IM_ICON_REGULAR,translate(row->check,x,y),ink,ink,false)) return false;
    }
    if (split || item->kind == IM_MENU_SUBMENU) {
        uint32_t ink = state_color(s,&state,split ? "FlyoutButtonChevron" : "SubItemChevron","Foreground",
                                   IM_BRUSH_MenuFlyoutSubItemChevron,now);
        if (!im_icon_draw(s,o->alloc,o->rtl ? IM_ICON_CHEVRON_LEFT_SMALL : IM_ICON_CHEVRON_RIGHT_SMALL,
                          IM_ICON_REGULAR,translate(row->chevron,x,y),ink,ink,false)) return false;
    }
    return true;
}

static bool presenter_fallback(const im_menu *m, const im_palette *p, uint32_t *out) {
    if (!m || !p || p->theme == IM_CONTRAST || m->options.live_acrylic) return false;
    uint32_t col = p->theme == IM_LIGHT ? m->options.fallback_light : m->options.fallback_dark;
    if (!col) return false;
    *out = col;
    return true;
}

static bool draw_edge(const im_menu *m, im_surface *s, im_rect v, bool down) {
    if (down) v.top = v.bottom-DIP(16);
    else v.bottom = v.top+DIP(16);
    v.left += (v.right-v.left-DIP(12))/2;
    v.right = v.left+DIP(12);
    v.top += DIP(2);
    v.bottom -= DIP(2);
    uint32_t ink = im_brush_over(&s->palette,IM_BRUSH_MenuFlyoutItemForeground,0,IM_ONE,s->scale);
    return im_icon_draw(s,m->options.alloc,down ? IM_ICON_CHEVRON_DOWN_SMALL : IM_ICON_CHEVRON_UP_SMALL,
                        IM_ICON_REGULAR,v,ink,ink,false);
}

bool im_menu_draw(const im_menu *m, im_surface *surface, im_fixed x, im_fixed y, uint32_t now) {
    if (!m || !m->open || !surface || !surface->pixels || surface->scale <= 0 ||
        x > INT32_MAX-m->layout.width || y > INT32_MAX-m->layout.height ||
        y < INT32_MIN+m->offset) return false;
    im_surface s = *surface;
    s.palette = m->options.palette;
    im_layer_ctx local;
    bool own = !s.layers;
    if (own && !im_layer_init(&local,&s,m->options.alloc,16u*1024u*1024u)) return false;
    im_rect frame = {x,y,x+m->layout.width,y+m->layout.height};
    im_rect v = translate(m->layout.viewport,x,y);
    im_rect outer = device_rect(frame,s.scale);
    im_radii radius = corners(&s,true);
    uint32_t fallback = 0;
    if (presenter_fallback(m, &s.palette, &fallback))
        im_fill_argb(&s, outer, radius, fallback);
    else
        im_fill(&s, outer, radius, IM_BRUSH_MenuFlyoutPresenterBackground);
    im_stroke(&s,outer,radius,s.scale,IM_BRUSH_MenuFlyoutPresenterBorderBrush);
    /* The rows end where a scroll edge begins, so the edge shows the presenter's own ground, whichever material that is. */
    im_rect rows = translate(visible_viewport(m),x,y);
    bool ok = im_layer_push_clip_rect(s.layers,device_rect(rows,s.scale));
    if (ok) {
        for (size_t i=0; i<m->count && ok; ++i) {
            im_rect b = m->rows[i].bounds;
            if ((int64_t)b.bottom - m->offset <= m->layout.viewport.top) continue;
            if ((int64_t)b.top - m->offset >= m->layout.viewport.bottom) break;
            if ((int64_t)y-m->offset+b.bottom > INT32_MAX) { ok = false; break; }
            ok = draw_row(m,i,&s,x,y-m->offset,now);
        }
        im_layer_pop_clip(s.layers);
    }
    if (ok && has_scroll_edges(m)) {
        if (m->offset > 0) ok = draw_edge(m,&s,v,false);
        if (ok && m->offset < limit(m)) ok = draw_edge(m,&s,v,true);
    }
    /* An open submenu has the focus, and the frame with it. */
    if (ok && m->keyboard && m->expanded == SIZE_MAX && m->focus < m->count && m->items[m->focus].kind != IM_MENU_SEPARATOR &&
        (int64_t)y - m->offset + m->rows[m->focus].bounds.bottom <= INT32_MAX) {
        im_rect row_b = translate(m->rows[m->focus].bounds, x, y - m->offset);
        im_rect vis = translate(visible_viewport(m), x, y);
        if (row_b.bottom > vis.top && row_b.top < vis.bottom) {
            const im_fixed *margin = im_value(&s.palette, IM_VALUE_MenuFlyoutItemMargin);
            const im_fixed *border = im_value(&s.palette, IM_VALUE_MenuFlyoutPresenterBorderThemeThickness);
            im_rect focus_rect = m->items[m->focus].kind == IM_MENU_SPLIT
                ? translate(m->rows[m->focus].primary, x, y - m->offset)
                : (im_rect){row_b.left + margin[0], row_b.top + margin[1],
                            row_b.right - margin[2], row_b.bottom - margin[3]};
            im_rect fclip = {x + border[0], y + border[1],
                             x + m->layout.width - border[2], y + m->layout.height - border[3]};
            if (has_scroll_edges(m)) {
                if (m->offset > 0) fclip.top = v.top + DIP(16);
                if (m->offset < limit(m)) fclip.bottom = v.bottom - DIP(16);
            }
            if (focus_rect.right > focus_rect.left && focus_rect.bottom > focus_rect.top &&
                fclip.right > fclip.left && fclip.bottom > fclip.top &&
                im_layer_push_clip_rect(s.layers, device_rect(fclip, s.scale))) {
                (void)im_engine_input_draw_button_focus(&s, focus_rect);
                im_layer_pop_clip(s.layers);
            }
        }
    }
    if (own) im_layer_destroy(&local);
    return ok;
}
