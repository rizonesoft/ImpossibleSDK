/* Impossible UI: what WinUI's NavigationView does: its entries, where they stand, the pane, the choice, keys and pointers. Portable.
   Rules from pinned microsoft-ui-xaml (MIT): controls/dev/NavigationView/NavigationView.cpp and NavigationViewItem.cpp. */
#include "controls/navigation_view.h"
#include <limits.h>
#include "curve.h"
#include "navigation_view_internal.h"

#define DIP(n) ((im_fixed)((n) * IM_ONE))
#define EDGE DIP(4)            /* above, below and beside what is in the pane */
#define SEARCH_TOP DIP(224)    /* a search box at the top, with its margins */
#define SIDE_MOST DIP(16000)
#define COUNT_MOST 100000      /* entries */
#define VK_PAGE_UP 0x21
#define VK_PAGE_DOWN 0x22
#define VK_END 0x23
#define VK_HOME 0x24
#define VK_F6 0x75
#define VK_BROWSER_BACK 0xA6

static bool empty(im_rect r) { return r.right <= r.left || r.bottom <= r.top; }
static bool contains(im_rect r, im_fixed x, im_fixed y) { return x >= r.left && x < r.right && y >= r.top && y < r.bottom; }
static im_fixed least_of(im_fixed a, im_fixed b) { return a < b ? a : b; }
static im_fixed most_of(im_fixed a, im_fixed b) { return a > b ? a : b; }
static im_fixed held(int64_t v, im_fixed least, im_fixed most) { return v < least ? least : v > most ? most : (im_fixed)v; }

const char *im_template_navigation_view(void) { return IM_NAVIGATION_VIEW_TEMPLATE_KEY; }

/* ---- telling ---- */

void im_nav_watch_begin(im_navigation_view *ctl, im_nav_watch *w) {
    *w = (im_nav_watch){.outer = ctl->ended};
    ctl->ended = &w->ended;
}

bool im_nav_lives(im_navigation_view *ctl, im_nav_watch *w) {
    if (w->ended) {
        if (w->outer) *w->outer = true;
        return false;
    }
    ctl->ended = w->outer;
    return true;
}

/* Tell the listener. False when the view is gone. After it the entries, the choice and the pane can be other ones: who goes on looks again. */
static bool tell(im_navigation_view *ctl, im_nav_event *event) {
    if (!ctl->on_event) return true;
    im_nav_watch w;
    im_nav_watch_begin(ctl, &w);
    ctl->on_event(ctl, event, ctl->ctx);
    return im_nav_lives(ctl, &w);
}

static bool tell_of(im_navigation_view *ctl, im_nav_event_kind kind, uint32_t id) {
    im_nav_event event = {.kind = kind, .id = id, .display = ctl->display};
    return tell(ctl, &event);
}

/* ---- the entries ---- */

/* The entries by their number: a table of 1 + the place of each, at least half empty. */
static size_t slot_of(uint32_t id, size_t slots) { return (id * 2654435761u) & (slots - 1); }

int32_t im_nav_find(const im_navigation_view *ctl, uint32_t id) {
    if (!id || !ctl->table) return -1;
    size_t at = slot_of(id, ctl->slots);
    for (; ctl->table[at]; at = (at + 1) & (ctl->slots - 1)) if (ctl->items[ctl->table[at] - 1].id == id) return ctl->table[at] - 1;
    return -1;
}

int32_t im_nav_root(const im_navigation_view *ctl, int32_t i) {
    while (i >= 0 && ctl->items[i].parent >= 0) i = ctl->items[i].parent;
    return i;
}

static bool focusable(const im_navigation_view *ctl, int32_t i) { return ctl->items[i].kind == IM_NAV_ITEM && !ctl->items[i].disabled; }

/* Whether a click or a client can use an entry: the settings stay among the entries when the view has none. */
static bool usable(const im_navigation_view *ctl, int32_t i) { return i >= 0 && focusable(ctl, i) && (i < ctl->count - 1 || ctl->settings); }

static size_t length(const char *s) {
    size_t n = 0;
    while (s && s[n]) n++;
    return n;
}

void im_nav_text_style(const im_navigation_view *ctl, bool semibold, im_para_run *run, im_para_style *style, const char *text) {
    *run = (im_para_run){.byte_end = (uint32_t)length(text), .font = semibold ? ctl->fonts.semibold : ctl->fonts.body, .kerning = true, .fallback = ctl->fonts.fallback,
                         .font_size = (im_fixed)((int64_t)im_type_ramp(IM_TYPE_BODY)->font_size * ctl->text_scale / IM_ONE)};
    *style = (im_para_style){.max_lines = 1, .wrap = IM_PARA_NO_WRAP, .base_dir = IM_BIDI_BASE_AUTO};
}

/* A box of a size in the middle of what is left and right, or above and below. */
static im_fixed middle(im_fixed from, im_fixed to, im_fixed size) { return from + (to - from - size) / 2; }

static im_nav_sizes sizes_of(const im_palette *palette) {
    const im_fixed *rule = im_value(palette, IM_VALUE_NavigationViewItemSeparatorMargin), *rule_top = im_value(palette, IM_VALUE_TopNavigationViewItemSeparatorMargin);
    const im_fixed row = im_value(palette, IM_VALUE_NavigationViewItemOnLeftMinHeight)[0];
    return (im_nav_sizes){
        .bar = im_value(palette, IM_VALUE_NavigationViewTopPaneHeight)[0], .row = row + DIP(4), .row_top = row, /* its plate has 2 above and below */
        .rule = im_value(palette, IM_VALUE_NavigationViewItemSeparatorHeight)[0] + rule[1] + rule[3], .rule_top = im_value(palette, IM_VALUE_TopNavigationViewItemSeparatorWidth)[0] + rule_top[0] + rule_top[2],
        .more_w = im_value(palette, IM_VALUE_TopNavigationViewOverflowButtonWidth)[0], .more_h = im_value(palette, IM_VALUE_TopNavigationViewOverflowButtonHeight)[0],
        .gear = im_value(palette, IM_VALUE_TopNavigationViewSettingsButtonWidth)[0], .back = im_value(palette, IM_VALUE_NavigationBackButtonWidth)[0],
        .custom_least = im_value(palette, IM_VALUE_TopNavigationViewPaneCustomContentMinWidth)[0], .flyout_edge = im_value(palette, IM_VALUE_FlyoutBorderThemeThickness)[0]};
}

/* The width of a text, rounded up to whole pixels as WinUI's layout does. Below 0 without memory. */
static im_fixed text_width(const im_navigation_view *ctl, const char *text, bool semibold) {
    im_para_run run;
    im_para_style style;
    int64_t w = 0, h = 0;
    if (!text || !text[0]) return 0;
    im_nav_text_style(ctl, semibold, &run, &style, text);
    if (!im_paragraph_measure(ctl->alloc, text, run.byte_end, &run, 1, &style, &w, &h)) return -1;
    if (w > SIDE_MOST) w = SIDE_MOST;
    const int64_t px = (w * ctl->scale + ((int64_t)IM_ONE * IM_ONE - 1)) / ((int64_t)IM_ONE * IM_ONE);
    return held(px * IM_ONE * IM_ONE / ctl->scale, 0, SIDE_MOST);
}

static im_fixed width_of(im_navigation_view *ctl, int32_t i) {
    im_nav_item *it = &ctl->items[i];
    if (it->width < 0) it->width = text_width(ctl, it->text, it->kind == IM_NAV_HEADER);
    if (it->width < 0) ctl->short_of = true;
    return most_of(it->width, 0);
}

static bool pictured(const im_nav_item *it) { return it->icon != IM_ICON_NONE || it->letter; }

/* The width of an open pane: no wider than the view. */
im_fixed im_nav_open_width(const im_navigation_view *ctl) {
    const im_fixed w = ctl->bounds.right - ctl->bounds.left;
    return least_of(ctl->open_length, w);
}

/* How much further in an entry stands, however deep it is. */
static im_fixed indent(int32_t depth) { return held((int64_t)DIP(IM_NAV_INDENT) * depth, 0, SIDE_MOST); }

/* An entry of a pane at the top. */
static im_fixed top_width(im_navigation_view *ctl, int32_t i) {
    const im_nav_item *it = &ctl->items[i];
    if (it->kind == IM_NAV_SEPARATOR) return ctl->sizes.rule_top;
    if (it->id == IM_NAV_SETTINGS) return ctl->sizes.gear;
    const im_fixed text = width_of(ctl, i);
    if (it->kind == IM_NAV_HEADER) return text + DIP(24);
    return DIP(8 + 12) + DIP(pictured(it) ? 36 : 12) + text + (im_nav_parent(ctl, i) ? DIP(26) : 0);
}

/* What an entry of a flyout needs. */
static im_fixed flyout_width(im_navigation_view *ctl, int32_t i, int32_t depth) {
    const im_nav_item *it = &ctl->items[i];
    const bool top = im_nav_top(ctl);
    if (it->kind == IM_NAV_SEPARATOR) return 0;
    if (it->kind == IM_NAV_HEADER) return width_of(ctl, i) + DIP(top ? 24 : 32);
    const int64_t before = (int64_t)indent(depth) + DIP(pictured(it) ? (top ? 44 : 48) : 16);
    const im_fixed badge = it->badge ? it->badge->width : 0;
    return held(before + width_of(ctl, i) + badge + DIP(im_nav_parent(ctl, i) ? (top ? 62 : 52) : (top ? 34 : 26)), 0, SIDE_MOST);
}

static int32_t whole(im_fixed n) { return (int32_t)(((int64_t)n + IM_ONE - 1) / IM_ONE); }

/* How high a row is, in whole units: more than the template's where a larger text needs it. */
static int32_t row_height(const im_navigation_view *ctl, int list, int32_t i) {
    const im_nav_item *it = &ctl->items[i];
    if (it->kind == IM_NAV_SEPARATOR) return whole(ctl->sizes.rule);
    const bool low = list == IM_NAV_FLYOUT && im_nav_top(ctl) && it->kind == IM_NAV_ITEM;
    const int32_t line = (int32_t)(((int64_t)im_type_ramp(IM_TYPE_BODY)->line_height * ctl->text_scale / IM_ONE + IM_ONE - 1) >> 16), least = whole(low ? ctl->sizes.row_top : ctl->sizes.row);
    return most_of(least, line + (low ? 8 : 12));
}

/* ---- the rows of the lists ---- */

static void add_row(im_navigation_view *ctl, int list, int32_t i, int64_t size) {
    im_nav_list *l = &ctl->lists[list];
    l->rows[l->count] = i;
    l->at[l->count + 1] = (int32_t)least_of((im_fixed)(size > INT32_MAX ? INT32_MAX : size), INT32_MAX - l->at[l->count]) + l->at[l->count];
    l->count++;
}

/* From one entry to the end of those inside it, without what a closed one hides. */
static void add_rows(im_navigation_view *ctl, int list, int32_t from, int32_t end) {
    for (int32_t i = from; i < end;) {
        const im_nav_item *it = &ctl->items[i];
        const bool shut = it->kind == IM_NAV_HEADER && im_nav_narrow(ctl) && list != IM_NAV_FLYOUT; /* a closed pane has no headers */
        if (!shut) add_row(ctl, list, i, row_height(ctl, list, i));
        i = it->expanded && !(list != IM_NAV_FLYOUT && im_nav_narrow(ctl)) ? i + 1 : it->end;
    }
}

static int32_t depth_in(const im_navigation_view *ctl, int list, int32_t i) {
    const int32_t depth = ctl->items[i].depth;
    return list == IM_NAV_FLYOUT && ctl->flyout >= 0 ? depth - ctl->items[ctl->flyout].depth - 1 : depth;
}

/* The first entry of the footer. */
static int32_t footer_from(const im_navigation_view *ctl) {
    int32_t i = 0;
    while (i < ctl->count && !ctl->items[i].footer) i = ctl->items[i].end;
    return i;
}

/* The settings are the last entry, and are not there where the program wants none. */
static int32_t footer_end(const im_navigation_view *ctl) { return ctl->count - (ctl->settings ? 0 : 1); }

/* Which of how many each entry is, for a screen reader: those beside it that are shown, from one header to the next
   (NavigationViewItemAutomationPeer::GetPositionOrSetCountInLeftNavHelper). Those behind the button at the top count by themselves. */
static void number_beside(im_navigation_view *ctl, int32_t from, int32_t end) {
    int32_t seen[2] = {0}, first = from;
    for (int32_t i = from;; i = ctl->items[i].end) {
        const bool over = i >= end;
        if (over || ctl->items[i].kind == IM_NAV_HEADER) {
            for (int32_t k = first; k < i && k < end; k = ctl->items[k].end) ctl->items[k].among = ctl->items[k].kind == IM_NAV_ITEM ? seen[ctl->items[k].shut] : 0;
            if (over) return;
            seen[0] = seen[1] = 0;
            first = i;
        }
        ctl->items[i].nth = ctl->items[i].kind == IM_NAV_ITEM ? ++seen[ctl->items[i].shut] : 0;
    }
}

static void fill_lists(im_navigation_view *ctl) {
    ctl->stale = false;
    if (!ctl->items) return;
    const int32_t foot = footer_from(ctl), end = footer_end(ctl);
    for (int l = 0; l < IM_NAV_LISTS; l++) ctl->lists[l].count = 0;
    number_beside(ctl, 0, foot);
    number_beside(ctl, foot, end);
    for (int32_t i = 0; i < end; i++) if (im_nav_parent(ctl, i)) number_beside(ctl, i + 1, ctl->items[i].end);
    if (im_nav_top(ctl)) {
        /* The widths can be parts of a unit, and the places here are whole ones, so they are found again in top_edge(). */
        for (int32_t i = 0; i < end; i = ctl->items[i].end) if (!ctl->items[i].shut) add_row(ctl, i < foot ? IM_NAV_MENU : IM_NAV_FOOTER, i, 0);
    } else {
        add_rows(ctl, IM_NAV_MENU, 0, foot);
        add_rows(ctl, IM_NAV_FOOTER, foot, end);
    }
    if (ctl->flyout >= 0) add_rows(ctl, IM_NAV_FLYOUT, ctl->flyout + 1, ctl->items[ctl->flyout].end);
    else if (ctl->flyout == IM_NAV_REST)
        for (int32_t i = 0; i < foot; i = ctl->items[i].end) if (ctl->items[i].shut) {
            if (ctl->items[i].expanded) add_rows(ctl, IM_NAV_FLYOUT, i, ctl->items[i].end);
            else add_row(ctl, IM_NAV_FLYOUT, i, row_height(ctl, IM_NAV_FLYOUT, i));
        }
}

static bool find_row(const im_navigation_view *ctl, int32_t i, int *list, int32_t *row) {
    if (i < 0) return false;
    for (int l = IM_NAV_LISTS - 1; l >= 0; l--) {
        const im_nav_list *of = &ctl->lists[l];
        int32_t low = 0, high = of->count - 1;
        while (low <= high) {
            const int32_t mid = low + (high - low) / 2;
            if (of->rows[mid] == i) {
                if (list) *list = l;
                if (row) *row = mid;
                return true;
            }
            if (of->rows[mid] < i) low = mid + 1;
            else high = mid - 1;
        }
    }
    return false;
}

bool im_nav_where(const im_navigation_view *ctl, int32_t i, int *list, int32_t *row) { return im_nav_pane_seen(ctl) && find_row(ctl, i, list, row); }

/* The entry itself, or the nearest one around it that is shown, or -1. */
static int32_t carrier(const im_navigation_view *ctl, int32_t i) {
    while (i >= 0 && !im_nav_where(ctl, i, NULL, NULL)) i = ctl->items[i].parent;
    return i;
}

/* ---- where things stand ---- */

im_rect im_nav_shown(const im_navigation_view *ctl, im_rect r) {
    const im_rect b = ctl->bounds;
    if (empty(r)) return (im_rect){0};
    const im_fixed top = held((int64_t)b.top + r.top, INT32_MIN, INT32_MAX), bottom = held((int64_t)b.top + r.bottom, INT32_MIN, INT32_MAX);
    if (ctl->flow_rtl) return (im_rect){held((int64_t)b.right - r.right, INT32_MIN, INT32_MAX), top, held((int64_t)b.right - r.left, INT32_MIN, INT32_MAX), bottom};
    return (im_rect){held((int64_t)b.left + r.left, INT32_MIN, INT32_MAX), top, held((int64_t)b.left + r.right, INT32_MIN, INT32_MAX), bottom};
}

int64_t im_nav_offset(const im_navigation_view *ctl, int list) {
    return im_nav_top(ctl) && list != IM_NAV_FLYOUT ? 0 : im_scroll_view_at(&ctl->lists[list].scroll.view);
}

static bool across(const im_navigation_view *ctl, int list) { return im_nav_top(ctl) && list != IM_NAV_FLYOUT; }

static im_rect row_from(const im_navigation_view *ctl, int list, int32_t row, int64_t offset) {
    const im_nav_list *l = &ctl->lists[list];
    im_rect r = l->place;
    if (across(ctl, list)) {
        /* The places of a pane at the top are in 64ths of a unit. */
        r.right = r.left + (im_fixed)((int64_t)l->at[row + 1] * 1024);
        r.left += (im_fixed)((int64_t)l->at[row] * 1024);
        return r;
    }
    const int64_t top = (int64_t)l->place.top + (int64_t)l->at[row] * IM_ONE - offset, bottom = (int64_t)l->place.top + (int64_t)l->at[row + 1] * IM_ONE - offset;
    r.top = held(top, -2 * SIDE_MOST, 2 * SIDE_MOST - 1);
    r.bottom = held(bottom, -2 * SIDE_MOST, 2 * SIDE_MOST - 1);
    return r;
}

static im_rect row_rect(const im_navigation_view *ctl, int list, int32_t row) { return row_from(ctl, list, row, im_nav_offset(ctl, list)); }

static im_nav_item_parts parts_from(const im_navigation_view *ctl, int list, int32_t row, int64_t offset) {
    im_nav_item_parts p = {.row = row_from(ctl, list, row, offset)};
    const int32_t i = ctl->lists[list].rows[row];
    const im_nav_item *it = &ctl->items[i];
    const im_rect r = p.row;
    const im_fixed line = (im_fixed)((int64_t)im_type_ramp(IM_TYPE_BODY)->line_height * ctl->text_scale / IM_ONE), text_y = middle(r.top, r.bottom, line);
    const bool wide = across(ctl, list), low = list == IM_NAV_FLYOUT && im_nav_top(ctl), narrow = im_nav_narrow(ctl) && list != IM_NAV_FLYOUT;
    if (it->kind == IM_NAV_SEPARATOR) {
        p.plate = wide ? (im_rect){r.left + DIP(3), r.top + DIP(12), r.left + DIP(4), r.top + DIP(36)} : (im_rect){r.left, r.top + DIP(3), r.right, r.top + DIP(4)};
        return p;
    }
    if (it->kind == IM_NAV_HEADER) {
        const im_fixed side = DIP(wide || low ? 12 : 16);
        p.text = (im_rect){r.left + side, text_y, most_of(r.right - side, r.left + side), text_y + line};
        return p;
    }
    const im_fixed icon_y = middle(r.top, r.bottom, DIP(16)), badge_w = it->badge ? it->badge->width : 0, badge_h = it->badge ? it->badge->height : 0;
    if (wide) {
        if (it->id == IM_NAV_SETTINGS) {
            p.plate = (im_rect){r.left + DIP(2), r.top + DIP(6), r.left + DIP(38), r.top + DIP(42)};
            p.icon = (im_rect){r.left + DIP(12), icon_y, r.left + DIP(28), icon_y + DIP(16)};
        } else {
            p.plate = (im_rect){r.left + DIP(4), r.top + DIP(2), r.right - DIP(4), r.bottom - DIP(2)};
            const im_fixed text = p.plate.left + DIP(pictured(it) ? 36 : 12), end = text + most_of(it->width, 0);
            if (pictured(it)) p.icon = (im_rect){p.plate.left + DIP(12), icon_y, p.plate.left + DIP(28), icon_y + DIP(16)};
            p.text = (im_rect){text, text_y, end, text_y + line};
            if (im_nav_parent(ctl, i)) p.chevron = (im_rect){p.plate.right - DIP(42), p.plate.top, p.plate.right - DIP(2), p.plate.bottom};
            if (it->badge) {
                const im_fixed right = im_nav_parent(ctl, i) ? p.plate.right - DIP(2) : p.plate.right - DIP(-2);
                p.badge = (im_rect){right - badge_w, r.top + DIP(10), right, r.top + DIP(10) + badge_h};
            }
        }
        const im_fixed mark = middle(p.plate.left, p.plate.right, DIP(16));
        p.mark = (im_rect){mark, r.bottom - DIP(9), mark + DIP(16), r.bottom - DIP(6)};
        return p;
    }
    const im_fixed in = least_of(indent(depth_in(ctl, list, i)), most_of(r.right - r.left, 0)); /* deeper ones stand at the edge, where nothing is seen */
    p.plate = low ? r : (im_rect){r.left + DIP(4), r.top + DIP(2), r.right - DIP(4), r.bottom - DIP(2)};
    const im_fixed column = low || list == IM_NAV_FLYOUT ? DIP(48) : ctl->compact_length; /* the icons stand in the middle of a closed pane */
    if (low) p.mark = (im_rect){r.left + DIP(4) + in, middle(r.top, r.bottom, DIP(24)), r.left + DIP(6) + in, middle(r.top, r.bottom, DIP(24)) + DIP(24)};
    else p.mark = (im_rect){r.left + DIP(4) + in, icon_y, r.left + DIP(7) + in, icon_y + DIP(16)};
    if (narrow) {
        const im_fixed at = middle(r.left, r.right, DIP(16));
        if (pictured(it)) p.icon = (im_rect){at, icon_y, at + DIP(16), icon_y + DIP(16)};
        else p.text = (im_rect){r.left + DIP(12), text_y, r.right - DIP(4), text_y + line};
        if (it->badge) p.badge = (im_rect){p.plate.right - DIP(2) - badge_w, r.top + DIP(4), p.plate.right - DIP(2), r.top + DIP(4) + badge_h};
        return p;
    }
    const im_fixed icon_x = r.left + (column - DIP(16)) / 2 + in;
    if (pictured(it)) p.icon = (im_rect){icon_x, icon_y, icon_x + DIP(16), icon_y + DIP(16)};
    im_fixed right = low ? r.right - DIP(6) : p.plate.right;
    if (im_nav_parent(ctl, i)) {
        p.chevron = (im_rect){right - DIP(40), p.plate.top, right, p.plate.bottom};
        right -= DIP(low ? 36 : 40);
    } else right -= DIP(low ? 8 : 14);
    if (it->badge) {
        p.badge = (im_rect){right - badge_w, middle(r.top, r.bottom, badge_h), right, middle(r.top, r.bottom, badge_h) + badge_h};
        right -= badge_w;
    }
    right -= DIP(low ? 20 : 8);
    const im_fixed text = r.left + in + (pictured(it) ? (low ? DIP(44) : column) : DIP(16));
    p.text = (im_rect){text, text_y, most_of(right, text), text_y + line};
    return p;
}

im_nav_item_parts im_nav_row_parts(const im_navigation_view *ctl, int list, int32_t row) { return parts_from(ctl, list, row, im_nav_offset(ctl, list)); }

bool im_nav_rows_seen(const im_navigation_view *ctl, int list, int32_t *first, int32_t *last) {
    return im_nav_pane_seen(ctl) && im_nav_rows_drawn(ctl, list, first, last);
}

bool im_nav_rows_drawn(const im_navigation_view *ctl, int list, int32_t *first, int32_t *last) {
    const im_nav_list *l = &ctl->lists[list];
    if (!l->count || empty(l->place)) return false;
    if (across(ctl, list)) {
        *first = 0;
        *last = l->count - 1;
        while (*last && l->at[*last + 1] == l->at[*last]) (*last)--; /* those at the end that are too far away have no width */
        return true;
    }
    const int64_t from = im_nav_offset(ctl, list), to = from + (l->place.bottom - l->place.top);
    int32_t low = 0, high = l->count - 1;
    while (low < high) { /* the first one that ends beyond the beginning */
        const int32_t mid = low + (high - low) / 2;
        if ((int64_t)l->at[mid + 1] * IM_ONE > from) high = mid;
        else low = mid + 1;
    }
    *first = low;
    while (low + 1 < l->count && (int64_t)l->at[low + 1] * IM_ONE < to) low++;
    *last = low;
    return true;
}

/* What of the entries has room at the top. What is chosen stays in sight, and where it came from behind the button it stays after those before it. */
static void fit_top(im_navigation_view *ctl, im_fixed room) {
    const int32_t foot = footer_from(ctl), chosen = im_nav_root(ctl, ctl->chosen);
    int64_t all = 0, kept = 0;
    for (int32_t i = 0; i < foot; i = ctl->items[i].end) {
        if (all <= room) all += top_width(ctl, i);
        if (!ctl->items[i].shut && kept <= room) kept += top_width(ctl, i);
    }
    if (all <= room) {
        for (int32_t i = 0; i < foot; i = ctl->items[i].end) ctl->items[i].shut = false;
        ctl->pinned = -1;
        ctl->behind = false;
        return;
    }
    if (room != ctl->top_room) ctl->behind = false;
    ctl->top_room = room;
    room -= ctl->sizes.more_w; /* the button */
    if (ctl->pinned >= foot || (ctl->pinned != chosen && kept > room) || (ctl->pinned >= 0 && top_width(ctl, ctl->pinned) > room)) ctl->pinned = -1;
    for (int pass = 0; pass < 2; pass++) {
        const im_fixed own = ctl->pinned >= 0 ? top_width(ctl, ctl->pinned) : 0;
        int64_t sum = own;
        bool full = false, in_sight = ctl->behind || chosen < 0 || chosen >= foot || chosen == ctl->pinned;
        for (int32_t i = 0; i < foot; i = ctl->items[i].end) {
            if (i != ctl->pinned && !full) {
                full = sum + top_width(ctl, i) > room && (i > 0 || ctl->pinned >= 0); /* the first one is always there */
                if (!full) sum += top_width(ctl, i);
            }
            ctl->items[i].shut = i != ctl->pinned && full;
            if (i == chosen && !ctl->items[i].shut) in_sight = true;
        }
        if (in_sight || top_width(ctl, chosen) > room) break; /* one that is wider than the room stays in the list */
        ctl->pinned = chosen;
    }
}

/* The places in a pane at the top. */
static void arrange_top(im_navigation_view *ctl, im_fixed w) {
    im_nav_parts *p = &ctl->parts;
    const im_nav_places *in = &ctl->places;
    const im_fixed bar = ctl->sizes.bar, from = EDGE + (ctl->back ? ctl->sizes.back : 0), search = in->search ? SEARCH_TOP : 0, custom = most_of(in->custom_w, ctl->sizes.custom_least);
    p->pane = (im_rect){0, 0, w, bar};
    if (ctl->back) p->back = (im_rect){EDGE, DIP(6), EDGE + ctl->sizes.back, DIP(42)};
    int64_t all_feet = 0;
    for (int32_t i = footer_from(ctl); i < footer_end(ctl); i = ctl->items[i].end) all_feet += top_width(ctl, i);
    const im_fixed feet = held(all_feet, 0, SIDE_MOST); /* what goes further has no width, and nothing of it is seen */
    fit_top(ctl, held((int64_t)w - EDGE - feet - in->foot_w - search - custom - from, 0, SIDE_MOST));
    fill_lists(ctl);
    for (int l = IM_NAV_MENU; l <= IM_NAV_FOOTER; l++) {
        im_nav_list *list = &ctl->lists[l];
        for (int32_t r = 0; r < list->count; r++) list->at[r + 1] = held((int64_t)list->at[r] + top_width(ctl, list->rows[r]) / 1024, 0, SIDE_MOST / 1024);
    }
    im_fixed x = from + ctl->lists[IM_NAV_MENU].at[ctl->lists[IM_NAV_MENU].count] * 1024;
    ctl->lists[IM_NAV_MENU].place = (im_rect){from, 0, x, bar};
    bool rest = false;
    for (int32_t i = 0; i < footer_from(ctl) && !rest; i = ctl->items[i].end) rest = ctl->items[i].shut;
    if (rest) {
        p->overflow = (im_rect){x, middle(0, bar, ctl->sizes.more_h), x + ctl->sizes.more_w, middle(0, bar, ctl->sizes.more_h) + ctl->sizes.more_h};
        x += ctl->sizes.more_w;
    }
    im_fixed right = most_of(w - EDGE - feet, held((int64_t)x + custom + search + in->foot_w, 0, SIDE_MOST));
    ctl->lists[IM_NAV_FOOTER].place = (im_rect){right, 0, right + feet, bar};
    p->foot = (im_rect){right - in->foot_w, 0, right, in->foot_w ? bar : 0};
    right -= in->foot_w;
    if (in->search) p->search = (im_rect){right - search + EDGE, 0, right - EDGE, bar};
    right -= search;
    if (in->custom_w) p->custom = (im_rect){x, 0, right, bar};
}

/* UpdatePaneLayout: how the two lists of a pane at the left share its height. */
static void share_height(im_navigation_view *ctl, im_rect all) {
    im_nav_list *menu = &ctl->lists[IM_NAV_MENU], *foot = &ctl->lists[IM_NAV_FOOTER];
    const im_fixed room = most_of(all.bottom - all.top, 0), group = ctl->places.foot_h + EDGE;
    const int64_t wants = (int64_t)menu->at[menu->count] * IM_ONE, feet = (int64_t)foot->at[foot->count] * IM_ONE;
    im_fixed line = 0, feet_h = least_of(room, (im_fixed)(feet > SIDE_MOST ? SIDE_MOST : feet));
    if (wants && feet && wants + feet + group > room) {
        line = ctl->sizes.rule + DIP(2);
        if (feet + group > room / 2) feet_h = wants <= room / 2 ? least_of(feet_h, most_of(room - (im_fixed)wants - group - line, 0)) : least_of(feet_h, room / 2);
    }
    foot->place = (im_rect){all.left, all.bottom - feet_h, all.right, all.bottom};
    im_fixed y = foot->place.top - EDGE;
    if (ctl->places.foot_h) ctl->parts.foot = (im_rect){all.left, y - ctl->places.foot_h, all.right, y};
    y -= ctl->places.foot_h + line;
    if (line) ctl->parts.line = (im_rect){all.left, y, all.right, y + ctl->sizes.rule};
    menu->place = (im_rect){all.left, all.top, all.right, most_of(y, all.top)};
}

static void arrange_left(im_navigation_view *ctl, im_fixed h) {
    im_nav_parts *p = &ctl->parts;
    const im_nav_places *in = &ctl->places;
    const bool minimal = ctl->display == IM_NAV_MINIMAL, leaving = im_nav_leaving(ctl), wide = ctl->open || leaving, titled = ctl->title && ctl->title[0] && wide;
    const im_fixed w = wide ? im_nav_open_width(ctl) : ctl->compact_length;
    im_fixed y = EDGE, x = 0;
    if (ctl->back) {
        p->back = (im_rect){EDGE, DIP(6), EDGE + (minimal && wide ? ctl->sizes.back : most_of(ctl->compact_length - 2 * EDGE, ctl->sizes.back)), DIP(42)};
        if (minimal) x = ctl->sizes.back;
        else y += ctl->sizes.back;
    }
    if (ctl->toggle) p->toggle = (im_rect){x, y, titled ? most_of(w, x + ctl->compact_length) : x + ctl->compact_length, y + DIP(40)};
    if (ctl->pane_shown && !minimal) p->pane = (im_rect){0, 0, im_nav_open_width(ctl), h};
    if (!im_nav_pane_seen(ctl) && !leaving) return;
    p->pane = (im_rect){0, 0, im_nav_open_width(ctl), h};
    if (titled) p->title = (im_rect){ctl->toggle ? x + DIP(48) : x + DIP(16), y, w, y + DIP(40)};
    if (ctl->toggle || (ctl->title && ctl->title[0])) y += DIP(40);
    else if (minimal && ctl->back) y = ctl->sizes.back;
    if (in->search) {
        if (wide) p->search = (im_rect){DIP(16), y, w - DIP(16), y + DIP(40)};
        else p->search_button = (im_rect){EDGE, y + DIP(2), w - EDGE, y + DIP(38)};
        y += DIP(48);
    }
    if (in->custom_h) p->custom = (im_rect){0, y, w, y + in->custom_h};
    y += in->custom_h;
    p->items = (im_rect){0, y, w, most_of(h - EDGE, y)};
    if (ctl->stale) fill_lists(ctl);
    share_height(ctl, p->items);
}

/* The rectangle where a flyout has to stay, from the corner of the view and not mirrored. */
static im_rect flyout_room(const im_navigation_view *ctl) {
    const im_rect b = ctl->bounds, r = ctl->room;
    if (empty(r)) return (im_rect){0, 0, b.right - b.left, b.bottom - b.top};
    if (ctl->flow_rtl) return (im_rect){b.right - r.right, r.top - b.top, b.right - r.left, r.bottom - b.top};
    return (im_rect){r.left - b.left, r.top - b.top, r.right - b.left, r.bottom - b.top};
}

/* The flyout stands beside its entry, and under it or under the button at the top. */
static void arrange_flyout(im_navigation_view *ctl) {
    im_nav_list *l = &ctl->lists[IM_NAV_FLYOUT];
    ctl->parts.popup = l->place = (im_rect){0};
    const im_fixed edge = ctl->sizes.flyout_edge;
    int list;
    int32_t row;
    if (ctl->flyout == IM_NAV_NO_FLYOUT || (ctl->flyout >= 0 && !im_nav_where(ctl, ctl->flyout, &list, &row)) || (ctl->flyout == IM_NAV_REST && empty(ctl->parts.overflow))) return;
    const im_rect by = ctl->flyout >= 0 ? row_rect(ctl, list, row) : ctl->parts.overflow, room = flyout_room(ctl);
    im_fixed w = DIP(96), h = least_of(l->at[l->count], 16000) * IM_ONE + 2 * edge + DIP(4);
    for (int32_t r = 0; r < l->count; r++) w = most_of(w, flyout_width(ctl, l->rows[r], depth_in(ctl, IM_NAV_FLYOUT, l->rows[r])) + 2 * edge);
    w = least_of(least_of(w, DIP(456)), most_of(room.right - room.left, DIP(96)));
    im_fixed x = by.left, y = im_nav_top(ctl) ? ctl->sizes.bar : by.top - EDGE;
    if (!im_nav_top(ctl)) x = by.right + EDGE;
    else if (ctl->flyout == IM_NAV_REST) x = by.right - w;
    x = most_of(least_of(x, room.right - w), room.left);
    if (im_nav_top(ctl)) h = least_of(h, most_of(room.bottom - y, ctl->sizes.row));
    else {
        h = least_of(h, most_of(room.bottom - room.top, ctl->sizes.row));
        y = most_of(least_of(y, room.bottom - h), room.top);
    }
    ctl->parts.popup = (im_rect){x, y, x + w, y + h};
    l->place = (im_rect){x + edge, y + edge + DIP(2), x + w - edge, y + h - edge - DIP(2)};
}

/* Give a list its place in the window. False when a listener of the peers has ended the view. */
static bool place_lists(im_navigation_view *ctl, uint32_t now_ms) {
    for (int i = 0; i < IM_NAV_LISTS; i++) {
        im_nav_list *l = &ctl->lists[i];
        const bool there = !across(ctl, i) && !empty(l->place) && (im_nav_pane_seen(ctl) || im_nav_leaving(ctl));
        im_nav_watch w;
        im_nav_watch_begin(ctl, &w);
        /* The footer keeps its lower edge where it is, so that the settings are in sight from the start: VerticalAnchorRatio is 1 there. */
        im_scroller *s = &l->scroll.view.scroller;
        const im_scroll_view *v = &l->scroll.view;
        const int64_t was = im_scroll_view_at(v), had = im_scroll_view_content_h(v);
        const im_fixed was_seen = s->axis[IM_SCROLLER_Y].viewport;
        im_scroll_pane_layout_long(&l->scroll, there ? im_nav_shown(ctl, l->place) : (im_rect){0}, there ? l->place.right - l->place.left : 0,
                              there ? (int64_t)l->at[l->count] * IM_ONE : 0, ctl->scale, now_ms);
        if (!im_nav_lives(ctl, &w)) return false;
        const im_fixed seen = s->axis[IM_SCROLLER_Y].viewport;
        if (i != IM_NAV_FOOTER || !there || (seen == was_seen && im_scroll_view_content_h(v) == had)) continue;
        (void)im_scroll_pane_stand(&l->scroll, had - was - was_seen <= 0 || !was_seen ? INT64_MAX : was + was_seen - seen, now_ms);
        if (!im_nav_lives(ctl, &w)) return false;
    }
    return true;
}

static bool arrange(im_navigation_view *ctl, uint32_t now_ms) {
    if (!ctl->laid_out) return true;
    const im_fixed w = ctl->bounds.right - ctl->bounds.left, h = ctl->bounds.bottom - ctl->bounds.top;
    im_nav_parts *p = &ctl->parts;
    *p = (im_nav_parts){0};
    for (int i = 0; i < IM_NAV_LISTS; i++) ctl->lists[i].place = (im_rect){0};
    const bool top = im_nav_top(ctl), minimal = !top && ctl->display == IM_NAV_MINIMAL;
    if (ctl->pane_shown && top) arrange_top(ctl, w);
    else if (ctl->pane_shown && !top) arrange_left(ctl, h);
    arrange_flyout(ctl);
    im_fixed x = 0, y = 0;
    if (ctl->pane_shown && top) y = ctl->sizes.bar;
    else if (ctl->pane_shown && !minimal) x = ctl->display == IM_NAV_EXPANDED && ctl->open ? im_nav_open_width(ctl) : ctl->compact_length;
    p->content = (im_rect){least_of(x, w), least_of(y, h), w, h};
    p->page = (im_rect){least_of(p->content.left + (top || minimal ? 0 : IM_ONE), w), least_of(p->content.top + IM_ONE, h), w, h};
    if (ctl->places.header_h && (!ctl->places.header_minimal_only || minimal)) {
        /* In a minimal view the header stands after the buttons that lie over the page. */
        im_fixed left = p->page.left + DIP(56);
        if (minimal) left = most_of((ctl->back ? ctl->sizes.back : 0) + (ctl->toggle ? ctl->compact_length - DIP(8) : 0) - DIP(24), DIP(16));
        const im_fixed at = p->page.top + DIP(44);
        p->header = (im_rect){least_of(left, w), least_of(at, h), w, least_of(at + ctl->places.header_h, h)};
        p->page.top = p->header.bottom;
    }
    return place_lists(ctl, now_ms);
}

bool im_nav_bring(im_navigation_view *ctl, int32_t i, uint32_t now_ms) {
    int list;
    int32_t row;
    if (!im_nav_where(ctl, i, &list, &row) || across(ctl, list)) return true;
    im_nav_list *l = &ctl->lists[list];
    const int64_t top = (int64_t)l->at[row] * IM_ONE, bottom = (int64_t)l->at[row + 1] * IM_ONE, at = im_nav_offset(ctl, list), h = l->place.bottom - l->place.top;
    const int64_t to = top < at ? top : bottom > at + h ? bottom - h : at;
    if (to == at) return true;
    im_nav_watch w;
    im_nav_watch_begin(ctl, &w);
    (void)im_scroll_pane_stand(&l->scroll, to, now_ms);
    return im_nav_lives(ctl, &w);
}

/* ---- the focus ---- */

bool im_nav_part_on(const im_navigation_view *ctl, im_nav_part part) {
    const im_nav_parts *p = &ctl->parts;
    if (im_nav_leaving(ctl) && part >= IM_NAV_PART_SEARCH && part < IM_NAV_PART_PAGE) return false;
    switch (part) {
    case IM_NAV_PART_BACK: return !empty(p->back) && (ctl->back_enabled || (im_nav_over(ctl) && ctl->display == IM_NAV_MINIMAL));
    case IM_NAV_PART_TOGGLE: return !empty(p->toggle);
    case IM_NAV_PART_SEARCH_BUTTON: return !empty(p->search_button);
    case IM_NAV_PART_OVERFLOW: return !empty(p->overflow);
    case IM_NAV_PART_SEARCH: return !empty(p->search);
    case IM_NAV_PART_CUSTOM: return ctl->places.custom_focus && !empty(p->custom);
    case IM_NAV_PART_FOOT: return ctl->places.foot_focus && !empty(p->foot);
    case IM_NAV_PART_PAGE: return true;
    default: return false;
    }
}

/* The first or the last entry of a list that can have the focus, or -1. */
static int32_t end_of(const im_navigation_view *ctl, int list, bool last) {
    const im_nav_list *l = &ctl->lists[list];
    if (!im_nav_pane_seen(ctl)) return -1;
    for (int32_t r = last ? l->count - 1 : 0; r >= 0 && r < l->count; r += last ? -1 : 1) if (focusable(ctl, l->rows[r])) return l->rows[r];
    return -1;
}

/* Give the focus to a part. One of the program's gets it from the program, which is told. False when the view is gone or changed. */
static bool focus_on(im_navigation_view *ctl, im_nav_part part, int32_t item, bool seen, bool backwards, uint32_t now_ms) {
    ctl->has_focus = true;
    ctl->focus = part;
    ctl->focus_item = part == IM_NAV_PART_ITEM ? item : -1;
    ctl->focus_seen = ctl->by_focus = seen;
    if (part != IM_NAV_PART_PAGE && part != IM_NAV_PART_NONE) {
        ctl->pane_part = part;
        ctl->pane_item = ctl->focus_item;
    }
    if (part == IM_NAV_PART_ITEM) return im_nav_bring(ctl, item, now_ms);
    if (part < IM_NAV_PART_SEARCH) return true;
    im_nav_event event = {.kind = IM_NAV_FOCUS_GIVEN, .part = part, .backwards = backwards, .display = ctl->display};
    return tell(ctl, &event);
}

/* One stop of the Tab key: a part, or a list. */
typedef struct im_nav_stop { im_nav_part part; int list; } im_nav_stop;
static const im_nav_stop left_stops[] = {{IM_NAV_PART_BACK, 0}, {IM_NAV_PART_TOGGLE, 0}, {IM_NAV_PART_SEARCH, 0}, {IM_NAV_PART_SEARCH_BUTTON, 0}, {IM_NAV_PART_CUSTOM, 0},
                                         {IM_NAV_PART_ITEM, IM_NAV_MENU}, {IM_NAV_PART_FOOT, 0}, {IM_NAV_PART_ITEM, IM_NAV_FOOTER}, {IM_NAV_PART_PAGE, 0}};
static const im_nav_stop top_stops[] = {{IM_NAV_PART_BACK, 0}, {IM_NAV_PART_ITEM, IM_NAV_MENU}, {IM_NAV_PART_OVERFLOW, 0}, {IM_NAV_PART_CUSTOM, 0},
                                        {IM_NAV_PART_SEARCH, 0}, {IM_NAV_PART_FOOT, 0}, {IM_NAV_PART_ITEM, IM_NAV_FOOTER}, {IM_NAV_PART_PAGE, 0}};
#define LEFT_STOPS ((int)(sizeof left_stops / sizeof *left_stops))
#define TOP_STOPS ((int)(sizeof top_stops / sizeof *top_stops))

/* Go to a stop. A list gives the focus to what is chosen in it, else to its first or last entry. 0 for a stop that is not there, 1 when it has the focus, -1 to stop at once. */
static int stop_at(im_navigation_view *ctl, im_nav_stop stop, bool seen, bool backwards, uint32_t now_ms) {
    if (stop.part != IM_NAV_PART_ITEM) return im_nav_part_on(ctl, stop.part) ? (focus_on(ctl, stop.part, -1, seen, backwards, now_ms) ? 1 : -1) : 0;
    int list;
    int32_t item = carrier(ctl, ctl->chosen);
    if (item < 0 || !focusable(ctl, item) || !im_nav_where(ctl, item, &list, NULL) || list != stop.list) item = end_of(ctl, stop.list, backwards);
    return item < 0 ? 0 : focus_on(ctl, IM_NAV_PART_ITEM, item, seen, backwards, now_ms) ? 1 : -1;
}

/* To the next stop. An open pane over the page keeps the focus until it closes. */
static int tab(im_navigation_view *ctl, bool backwards, uint32_t now_ms) {
    const bool top = im_nav_top(ctl), kept = im_nav_over(ctl);
    const im_nav_stop *stops = top ? top_stops : left_stops;
    const int count = top ? TOP_STOPS : LEFT_STOPS;
    int at = -1, list = IM_NAV_MENU;
    if (ctl->focus == IM_NAV_PART_ITEM) (void)im_nav_where(ctl, ctl->focus_item, &list, NULL);
    if (list == IM_NAV_FLYOUT) return 1; /* a flyout keeps it too */
    for (int i = 0; i < count; i++) if (stops[i].part == ctl->focus && (stops[i].part != IM_NAV_PART_ITEM || stops[i].list == list)) at = i;
    for (int n = 0; n < count; n++) {
        at += backwards ? -1 : 1;
        if (at < 0 || at >= count) {
            if (!kept) return 0;
            at = at < 0 ? count - 1 : 0;
        }
        const im_nav_part part = stops[at].part;
        if (kept && (part == IM_NAV_PART_BACK || part == IM_NAV_PART_TOGGLE || part == IM_NAV_PART_PAGE)) continue;
        const int went = stop_at(ctl, stops[at], true, backwards, now_ms);
        if (went) return went;
    }
    return 1;
}

/* ---- the pane ---- */

im_fixed im_nav_pane_width(const im_navigation_view *ctl, uint32_t now_ms) {
    const im_fixed to = !im_nav_pane_seen(ctl) || im_nav_top(ctl) ? 0 : ctl->open ? im_nav_open_width(ctl) : ctl->compact_length;
    const uint32_t gone = now_ms - ctl->moving.start_ms;
    if (!ctl->moving.on || gone >= ctl->moving.ms) return to;
    /* SplitView's own curves: an overlay comes with the one of a flyout, and a pane beside the page with that of a repositioning. */
    if (ctl->display == IM_NAV_EXPANDED) return im_spline_lerp_fixed_ratio(ctl->from_w, to, 0, (im_fixed)(IM_ONE * 35 / 100), (im_fixed)(IM_ONE * 15 / 100), IM_ONE, gone, ctl->moving.ms);
    return im_spline_lerp_fixed_ratio(ctl->from_w, to, (im_fixed)(IM_ONE / 10), (im_fixed)(IM_ONE * 9 / 10), (im_fixed)(IM_ONE / 5), IM_ONE, gone, ctl->moving.ms);
}

im_fixed im_nav_pane_shift(const im_navigation_view *ctl, uint32_t now_ms) {
    return ctl->display == IM_NAV_MINIMAL && !im_nav_top(ctl) && ctl->moving.on ? im_nav_pane_width(ctl, now_ms) - im_nav_open_width(ctl) : 0;
}

im_fixed im_nav_page_shift(const im_navigation_view *ctl, uint32_t now_ms) {
    return ctl->display == IM_NAV_EXPANDED && !im_nav_top(ctl) && ctl->moving.on ? im_nav_pane_width(ctl, now_ms) - im_nav_pane_width(ctl, ctl->moving.start_ms + ctl->moving.ms) : 0;
}

/* The pane has come to where it went. */
static bool arrived(im_navigation_view *ctl) {
    if (!ctl->moving.on) return true;
    if (ctl->unsaid) { /* a listener of the lists that close with the pane has moved it on before it could tell of itself */
        const uint32_t mine = ctl->pane_turn;
        ctl->unsaid = false;
        if (!tell_of(ctl, IM_NAV_PANE_CLOSING, 0)) return false;
        if (mine != ctl->pane_turn || !ctl->moving.on) return true;
    }
    ctl->moving.on = false;
    return tell_of(ctl, ctl->open ? IM_NAV_PANE_OPENED : IM_NAV_PANE_CLOSED, 0);
}

static void set_out(im_navigation_view *ctl, im_fixed from, uint32_t now_ms) {
    ctl->from_w = from;
    ctl->moving = (im_nav_motion){.start_ms = now_ms, .on = true, .ms = ctl->display == IM_NAV_EXPANDED ? 200u : ctl->open ? 350u : 120u};
    if (ctl->reduced_motion || !ctl->laid_out || from == im_nav_pane_width(ctl, now_ms + ctl->moving.ms)) ctl->moving.ms = 0;
}

static bool close_flyout(im_navigation_view *ctl, uint32_t now_ms) {
    const int32_t owner = ctl->flyout;
    if (owner == IM_NAV_NO_FLYOUT) return true;
    int list = -1;
    const bool inside = ctl->has_focus && ctl->focus == IM_NAV_PART_ITEM && im_nav_where(ctl, ctl->focus_item, &list, NULL) && list == IM_NAV_FLYOUT;
    ctl->flyout = IM_NAV_NO_FLYOUT;
    ctl->stale = true;
    if (owner >= 0) ctl->items[owner].expanded = false;
    if (!arrange(ctl, now_ms)) return false;
    if (inside) {
        const bool seen = ctl->focus_seen;
        if (owner >= 0) { if (!focus_on(ctl, IM_NAV_PART_ITEM, owner, seen, false, now_ms)) return false; }
        else if (im_nav_part_on(ctl, IM_NAV_PART_OVERFLOW)) { if (!focus_on(ctl, IM_NAV_PART_OVERFLOW, -1, seen, false, now_ms)) return false; }
    }
    if (owner < 0) return true;
    const uint32_t id = ctl->items[owner].id;
    return tell_of(ctl, IM_NAV_COLLAPSED, id) && im_nav_say_expanded(ctl, id, false);
}

/* What had the focus and is not there any more gives it to what is near: the entry around it, the button of the pane, or the page. */
static bool keep_focus(im_navigation_view *ctl, uint32_t now_ms) {
    if (!ctl->has_focus || !ctl->laid_out) return true;
    const bool seen = ctl->focus_seen;
    if (ctl->focus == IM_NAV_PART_ITEM) {
        int32_t at = carrier(ctl, ctl->focus_item);
        while (at >= 0 && !usable(ctl, at)) at = carrier(ctl, ctl->items[at].parent);
        if (at == ctl->focus_item && at >= 0) return true;
        if (at >= 0) return focus_on(ctl, IM_NAV_PART_ITEM, at, seen, false, now_ms);
    } else if (ctl->focus == IM_NAV_PART_NONE || ctl->focus == IM_NAV_PART_PAGE || im_nav_part_on(ctl, ctl->focus)) return true;
    else if (ctl->focus == IM_NAV_PART_SEARCH && im_nav_part_on(ctl, IM_NAV_PART_SEARCH_BUTTON)) return focus_on(ctl, IM_NAV_PART_SEARCH_BUTTON, -1, seen, false, now_ms);
    else if (ctl->focus == IM_NAV_PART_SEARCH_BUTTON && im_nav_part_on(ctl, IM_NAV_PART_SEARCH)) return focus_on(ctl, IM_NAV_PART_SEARCH, -1, seen, false, now_ms);
    if (ctl->focus == IM_NAV_PART_ITEM && im_nav_part_on(ctl, IM_NAV_PART_OVERFLOW)) return focus_on(ctl, IM_NAV_PART_OVERFLOW, -1, seen, false, now_ms);
    return focus_on(ctl, im_nav_part_on(ctl, IM_NAV_PART_TOGGLE) ? IM_NAV_PART_TOGGLE : IM_NAV_PART_PAGE, -1, seen, false, now_ms);
}

static bool open_pane(im_navigation_view *ctl, uint32_t now_ms) {
    if (ctl->open) ctl->closing = false;
    if (ctl->open || im_nav_top(ctl)) return true;
    ctl->flyout = IM_NAV_NO_FLYOUT; /* what is in it goes to its place in the pane, expanded as it is */
    ctl->turn++;
    const uint32_t mine = ++ctl->pane_turn;
    const im_fixed from = im_nav_pane_width(ctl, now_ms);
    ctl->open = true; /* before it is told, so that a listener can close it */
    ctl->unsaid = false;
    ctl->kept_shut = false;
    ctl->stale = true;
    set_out(ctl, from, now_ms);
    if (!tell_of(ctl, IM_NAV_PANE_OPENING, 0)) return false;
    if (mine != ctl->pane_turn) return true;
    for (int32_t i = 0; i < ctl->count; i = ctl->items[i].end) if (ctl->items[i].reopen) ctl->items[i].expanded = true;
    if (!arrange(ctl, now_ms)) return false;
    for (int32_t i = 0; i < ctl->count; i = ctl->items[i].end) {
        if (!ctl->items[i].reopen) continue;
        ctl->items[i].reopen = false;
        const uint32_t id = ctl->items[i].id;
        if (!tell_of(ctl, IM_NAV_EXPANDING, id) || !im_nav_say_expanded(ctl, id, true)) return false;
        if (mine != ctl->pane_turn) return true;
        i = im_nav_root(ctl, im_nav_find(ctl, id));
        if (i < 0) break;
    }
    if (im_nav_over(ctl) && ctl->has_focus) { /* a click puts no caret into the search box, and brings no keyboard to the screen */
        const int32_t first = end_of(ctl, IM_NAV_MENU, false);
        if (im_nav_part_on(ctl, IM_NAV_PART_SEARCH) && (ctl->focus_seen || first < 0)) { if (!focus_on(ctl, IM_NAV_PART_SEARCH, -1, ctl->focus_seen, false, now_ms)) return false; }
        else if (first >= 0) { if (!focus_on(ctl, IM_NAV_PART_ITEM, first, ctl->focus_seen, false, now_ms)) return false; }
    } else if (!keep_focus(ctl, now_ms)) return false;
    return mine != ctl->pane_turn || ctl->moving.ms || arrived(ctl);
}

/* Close the pane. A listener can only keep it open when the user puts it away in passing: a click beside it, Escape, Alt with Left. Not `must`.
   As in WinUI a pane that has to close tells of it after the lists that close with it, and else before them. */
static bool close_pane(im_navigation_view *ctl, bool must, uint32_t now_ms) {
    if (!ctl->open || ctl->closing) return true;
    ctl->turn++;
    uint32_t mine = ctl->pane_turn;
    if (!must) {
        im_nav_event event = {.kind = IM_NAV_PANE_CLOSING, .display = ctl->display};
        ctl->closing = true;
        if (!tell(ctl, &event)) return false;
        const bool goes = ctl->closing;
        ctl->closing = false;
        if (!goes || mine != ctl->pane_turn || event.refuse) return true;
    }
    mine = ++ctl->pane_turn;
    const im_fixed from = im_nav_pane_width(ctl, now_ms);
    ctl->open = false;
    ctl->unsaid = must;
    ctl->stale = true;
    set_out(ctl, from, now_ms);
    for (int32_t i = 0; i < ctl->count; i = ctl->items[i].end) {
        ctl->items[i].reopen = ctl->items[i].expanded;
        ctl->items[i].expanded = false;
    }
    if (!arrange(ctl, now_ms) || !keep_focus(ctl, now_ms)) return false;
    for (int32_t i = 0; i < ctl->count && mine == ctl->pane_turn; i = ctl->items[i].end) {
        if (!ctl->items[i].reopen) continue;
        const uint32_t id = ctl->items[i].id;
        if (!tell_of(ctl, IM_NAV_COLLAPSED, id) || !im_nav_say_expanded(ctl, id, false)) return false;
        i = im_nav_root(ctl, im_nav_find(ctl, id));
        if (i < 0) break;
    }
    if (ctl->unsaid && mine == ctl->pane_turn) {
        ctl->unsaid = false;
        if (!tell_of(ctl, IM_NAV_PANE_CLOSING, 0)) return false;
    }
    return mine != ctl->pane_turn || ctl->moving.ms || arrived(ctl);
}

static im_nav_display display_for(const im_navigation_view *ctl) {
    const im_fixed w = ctl->bounds.right - ctl->bounds.left;
    switch (ctl->pane) {
    case IM_NAV_PANE_LEFT: return IM_NAV_EXPANDED;
    case IM_NAV_PANE_LEFT_COMPACT: return IM_NAV_COMPACT;
    case IM_NAV_PANE_AUTO: return w >= ctl->expanded_from && ctl->expanded_from ? IM_NAV_EXPANDED : w >= ctl->compact_from && ctl->compact_from ? IM_NAV_COMPACT : IM_NAV_MINIMAL;
    default: return IM_NAV_MINIMAL;
    }
}

/* UpdateAdaptiveLayout: another width or another place of the pane can open it, close it and change how it is shown. */
static bool adapt(im_navigation_view *ctl, uint32_t now_ms) {
    im_nav_display now = display_for(ctl);
    if (!ctl->begun) { /* the first time it stands as it is, and nothing moves */
        ctl->begun = true;
        ctl->open = now == IM_NAV_EXPANDED && ctl->pane_shown;
        ctl->display = now;
        ctl->stale = true;
        return arrange(ctl, now_ms) && tell_of(ctl, IM_NAV_DISPLAY, 0);
    }
    if (now == ctl->display) return arrange(ctl, now_ms);
    const im_fixed from = im_nav_pane_width(ctl, now_ms);
    if (!arrived(ctl)) return false;
    now = display_for(ctl); /* who heard of it can have moved the pane */
    if (now == ctl->display) return arrange(ctl, now_ms);
    const bool fits = now == IM_NAV_EXPANDED;
    ctl->display = now;
    ctl->stale = true;
    ctl->closing = false;
    ctl->said_open = false;
    const uint32_t mine = ++ctl->pane_turn;
    if (!arrange(ctl, now_ms) || !tell_of(ctl, IM_NAV_DISPLAY, 0)) return false;
    if (mine != ctl->pane_turn) return true;
    if (ctl->said_open) { /* a listener wants the pane as it is, open or not */ }
    else if (!fits) { if (!close_pane(ctl, true, now_ms)) return false; }
    else if (ctl->pane_shown && !ctl->kept_shut) { if (!open_pane(ctl, now_ms)) return false; }
    if (!im_nav_pane_seen(ctl) && !close_flyout(ctl, now_ms)) return false;
    if (ctl->moving.on) ctl->from_w = from;
    return arrange(ctl, now_ms) && keep_focus(ctl, now_ms);
}

/* ---- the choice ---- */

/* Where an entry stands at the top: one behind the button stands before all others, as in WinUI, where it has no place in the row. */
static int32_t stands_at(const im_navigation_view *ctl, int32_t root) { return ctl->items[root].shut ? -1 : root; }

/* GetRecommendedTransitionDirection: only at the top the page comes from the side where the entry stands. */
static im_nav_way way_to(const im_navigation_view *ctl, int32_t i) {
    int list;
    int32_t row;
    const int32_t was = im_nav_root(ctl, ctl->chosen), is = im_nav_root(ctl, i);
    if (!im_nav_top(ctl)) return IM_NAV_WAY_ENTRANCE;
    if (im_nav_where(ctl, is, &list, &row) && list == IM_NAV_FLYOUT) return IM_NAV_WAY_FROM_RIGHT;
    if (was < 0) return IM_NAV_WAY_ENTRANCE;
    return was == is ? (ctl->chosen == i ? IM_NAV_WAY_ENTRANCE : IM_NAV_WAY_FROM_RIGHT) : stands_at(ctl, is) > stands_at(ctl, was) ? IM_NAV_WAY_FROM_RIGHT : IM_NAV_WAY_FROM_LEFT;
}

static bool choose(im_navigation_view *ctl, int32_t i, im_nav_way way, uint32_t now_ms) {
    if (i == ctl->chosen) return true;
    im_nav_event event = {.kind = IM_NAV_CHOSEN, .id = i < 0 ? 0 : ctl->items[i].id, .before = im_navigation_view_chosen(ctl), .way = way, .display = ctl->display};
    const int32_t was = im_nav_root(ctl, ctl->chosen), is = im_nav_root(ctl, i);
    ctl->lone = im_nav_top(ctl) && was >= 0 && is >= 0 && (ctl->items[was].shut || ctl->items[is].shut);
    ctl->turn++;
    ctl->chosen = i;
    if (im_nav_top(ctl)) ctl->stale = true;
    if (!arrange(ctl, now_ms)) return false;
    const uint32_t turn = ctl->turn;
    return tell(ctl, &event) && (turn != ctl->turn || im_nav_say_chosen(ctl, event.id, event.before));
}

/* Open or close an entry. In a closed pane and at the top its entries come in a flyout. */
static bool expand(im_navigation_view *ctl, int32_t i, bool expanded, uint32_t now_ms) {
    im_nav_item *it = &ctl->items[i];
    const uint32_t id = it->id;
    if (it->expanded == expanded || !im_nav_parent(ctl, i)) return true;
    int list = IM_NAV_MENU;
    const bool there = im_nav_where(ctl, i, &list, NULL);
    const bool beside = there && it->parent < 0 && list != IM_NAV_FLYOUT && (im_nav_top(ctl) || im_nav_narrow(ctl));
    if (!expanded && ctl->flyout == i) return close_flyout(ctl, now_ms);
    if (beside) {
        if (!close_flyout(ctl, now_ms)) return false;
        i = im_nav_find(ctl, id);
        if (i < 0 || !im_nav_parent(ctl, i)) return true;
        ctl->flyout = i;
        (void)im_scroll_pane_scroll_to(&ctl->lists[IM_NAV_FLYOUT].scroll, 0, 0, 0, now_ms);
    }
    ctl->items[i].expanded = expanded;
    ctl->items[i].reopen = false;
    ctl->stale = true;
    if (!arrange(ctl, now_ms)) return false;
    if (!expanded && ctl->has_focus && ctl->focus == IM_NAV_PART_ITEM && im_nav_inside(ctl, ctl->focus_item, i) && !keep_focus(ctl, now_ms)) return false;
    if (beside && ctl->has_focus) {
        const int32_t first = end_of(ctl, IM_NAV_FLYOUT, false);
        if (first >= 0 && !focus_on(ctl, IM_NAV_PART_ITEM, first, ctl->focus_seen, false, now_ms)) return false;
    }
    return tell_of(ctl, expanded ? IM_NAV_EXPANDING : IM_NAV_COLLAPSED, id) && im_nav_say_expanded(ctl, id, expanded);
}

/* OnNavigationViewItemInvoked: tell of it, choose it, open or close it, and let an open pane over the page and a flyout go. */
static bool invoke(im_navigation_view *ctl, int32_t i, uint32_t now_ms) {
    if (!usable(ctl, i)) return true;
    const uint32_t id = ctl->items[i].id, turn = ctl->turn;
    im_nav_event event = {.kind = IM_NAV_INVOKED, .id = id, .way = way_to(ctl, i), .display = ctl->display};
    if (!tell(ctl, &event)) return false;
    i = im_nav_find(ctl, id);
    if (turn != ctl->turn || !usable(ctl, i)) return true; /* the listener has done something else with it, and that stands */
    const bool chooses = !ctl->items[i].not_chosen;
    if (chooses) ctl->behind = false;
    if (chooses && !choose(ctl, i, event.way, now_ms)) return false;
    i = im_nav_find(ctl, id);
    if (i < 0 || (chooses && ctl->chosen != i)) return true;
    if (im_nav_parent(ctl, i)) return expand(ctl, i, !ctl->items[i].expanded, now_ms);
    return (!im_nav_over(ctl) || close_pane(ctl, true, now_ms)) && close_flyout(ctl, now_ms);
}

static bool open_rest(im_navigation_view *ctl, uint32_t now_ms) {
    if (ctl->flyout == IM_NAV_REST) return close_flyout(ctl, now_ms);
    if (!close_flyout(ctl, now_ms)) return false;
    if (!im_nav_part_on(ctl, IM_NAV_PART_OVERFLOW)) return true;
    ctl->flyout = IM_NAV_REST;
    ctl->stale = true;
    (void)im_scroll_pane_scroll_to(&ctl->lists[IM_NAV_FLYOUT].scroll, 0, 0, 0, now_ms);
    if (!arrange(ctl, now_ms)) return false;
    const int32_t first = end_of(ctl, IM_NAV_FLYOUT, false);
    return !ctl->has_focus || first < 0 || focus_on(ctl, IM_NAV_PART_ITEM, first, ctl->focus_seen, false, now_ms);
}

/* A click on one of the view's own buttons. */
static bool press_button(im_navigation_view *ctl, im_nav_part part, uint32_t now_ms) {
    switch (part) {
    case IM_NAV_PART_BACK:
        if (im_nav_over(ctl) && ctl->display == IM_NAV_MINIMAL) return close_pane(ctl, true, now_ms);
        return tell_of(ctl, IM_NAV_BACK_ASKED, 0);
    case IM_NAV_PART_TOGGLE:
        if (!ctl->open) return open_pane(ctl, now_ms);
        ctl->kept_shut = true;
        return close_pane(ctl, true, now_ms);
    case IM_NAV_PART_SEARCH_BUTTON: {
        const bool seen = ctl->focus_seen;
        return open_pane(ctl, now_ms) && (!im_nav_part_on(ctl, IM_NAV_PART_SEARCH) || ctl->focus == IM_NAV_PART_SEARCH || focus_on(ctl, IM_NAV_PART_SEARCH, -1, seen, false, now_ms));
    }
    case IM_NAV_PART_OVERFLOW: return open_rest(ctl, now_ms);
    default: return true;
    }
}

/* ---- what follows ---- */

static void look_under_pointer(im_navigation_view *ctl);

static im_rect moved(im_rect r, im_fixed down) { return (im_rect){r.left, r.top + down, r.right, r.bottom + down}; }

/* The mark goes from the entry that had it to the one that has it now. */
static void follow_mark(im_navigation_view *ctl, uint32_t now_ms) {
    int32_t on = ctl->laid_out && (im_nav_pane_seen(ctl) || im_nav_leaving(ctl)) ? ctl->chosen : -1;
    int list = 0;
    int32_t row = 0;
    int64_t down = 0;
    im_rect now = {0}, plate = {0};
    while (on >= 0 && !find_row(ctl, on, &list, &row)) on = ctl->items[on].parent;
    const uint32_t id = on < 0 ? 0 : ctl->items[on].id;
    if (on >= 0) {
        if (!across(ctl, list)) down = (int64_t)ctl->lists[list].at[row] * IM_ONE;
        const im_nav_item_parts at = parts_from(ctl, list, row, down);
        now = at.mark;
        plate = at.plate;
    }
    if (id != ctl->mark_id) {
        ctl->mark_was = ctl->mark;
        ctl->plate_was = ctl->plate;
        ctl->mark_was_list = ctl->mark_list;
        ctl->mark_was_down = ctl->mark_down;
        ctl->marking = (im_nav_motion){.start_ms = now_ms, .ms = 600u, .on = !ctl->reduced_motion && (ctl->lone ? !empty(ctl->mark) || !empty(now) : !empty(ctl->mark) && !empty(now))};
        ctl->mark_id = id;
    }
    ctl->lone = false;
    ctl->mark = now;
    ctl->plate = plate;
    ctl->mark_list = list;
    ctl->mark_down = down;
}

/* AnimateSelectionChanged: on one line the two marks are one that stretches from the old place to the new one, and else each shrinks or grows.
   The curves of PlayIndicatorAnimations; without a curve of its own Composition has the one with 0.41, 0.52 and 0, 0.94. */
static im_fixed curved(im_fixed from, im_fixed to, int curve, uint32_t gone, uint32_t ms) {
    static const im_fixed at[3][4] = {{IM_ONE * 9 / 10, IM_ONE / 10, IM_ONE, IM_ONE / 5}, {IM_ONE / 10, IM_ONE * 9 / 10, IM_ONE / 5, IM_ONE}, {IM_ONE * 41 / 100, IM_ONE * 52 / 100, 0, IM_ONE * 94 / 100}};
    return gone >= ms ? to : im_spline_lerp_fixed_ratio(from, to, at[curve][0], at[curve][1], at[curve][2], at[curve][3], gone, ms);
}

bool im_nav_mark_at(const im_navigation_view *ctl, int list, bool leaves, uint32_t now_ms, im_nav_mark *out) {
    const uint32_t gone = now_ms - ctl->marking.start_ms, half = ctl->marking.ms / 3;
    const bool moves = ctl->marking.on && gone < ctl->marking.ms;
    im_rect own = leaves ? ctl->mark_was : ctl->mark;
    const im_rect other = leaves ? ctl->mark : ctl->mark_was;
    const int own_list = leaves ? ctl->mark_was_list : ctl->mark_list, other_list = leaves ? ctl->mark_list : ctl->mark_was_list;
    if (empty(own) || own_list != list || (leaves && !moves)) return false;
    const im_fixed down = held((leaves ? ctl->mark_was_down : ctl->mark_down) - im_nav_offset(ctl, own_list), -SIDE_MOST, SIDE_MOST);
    own = moved(own, down);
    *out = (im_nav_mark){.rest = own, .plate = moved(leaves ? ctl->plate_was : ctl->plate, down), .opacity = IM_ONE};
    if (moves) {
        const bool wide = im_nav_top(ctl) && own.right - own.left > own.bottom - own.top;
        const bool line = own_list == IM_NAV_FLYOUT || other_list == IM_NAV_FLYOUT ? own_list == other_list && own.left == other.left : im_nav_top(ctl) || own.left == other.left;
        im_fixed *low = wide ? &own.left : &own.top, *high = wide ? &own.right : &own.bottom;
        const im_fixed there = wide ? other.left : other.top + held((leaves ? ctl->mark_down : ctl->mark_was_down) - im_nav_offset(ctl, other_list), -SIDE_MOST, SIDE_MOST), size = *high - *low;
        if (line && !empty(other)) {
            const im_fixed from = leaves ? 0 : there - *low, to = leaves ? there - *low : 0, far = from < to ? to - from : from - to;
            const im_fixed most = (im_fixed)((int64_t)far * IM_ONE / size) + IM_ONE;
            const im_fixed scale = gone < half ? curved(IM_ONE, most, 0, gone, half) : curved(most, IM_ONE, 1, gone - half, ctl->marking.ms - half);
            const im_fixed centre = (from < to) == (gone < half) ? 0 : size, at = *low + (gone < half ? from : to) + centre;
            *low = at - (im_fixed)((int64_t)centre * scale / IM_ONE);
            *high = *low + (im_fixed)((int64_t)size * scale / IM_ONE);
            if (leaves && gone >= half) out->opacity = curved(IM_ONE, 0, 1, gone - half, ctl->marking.ms - half);
        } else {
            const im_fixed scale = curved(leaves ? IM_ONE : 0, leaves ? 0 : IM_ONE, 2, gone, ctl->marking.ms), left = (im_fixed)((int64_t)size * scale / IM_ONE);
            const bool below = leaves ? there > *low : there < *low; /* the other one stands there */
            if (wide) *low += empty(other) ? 0 : (size - left) / 2; /* what stands behind the button has no mark, and this one goes and comes by itself */
            else if (below == leaves) *low = *high - left;
            *high = *low + left;
        }
    }
    out->at = own;
    return true;
}

/* The state of one of the view's own buttons, in the words of the templates. */
static void im_state_buttons(im_navigation_view *ctl, uint32_t now_ms) {
    static const im_nav_part parts[4] = {IM_NAV_PART_BACK, IM_NAV_PART_TOGGLE, IM_NAV_PART_SEARCH_BUTTON, IM_NAV_PART_OVERFLOW};
    for (int i = 0; i < 4; i++) {
        const bool hot = ctl->hot == parts[i];
        const char *state = !ctl->is_enabled || (!empty((im_rect[]){ctl->parts.back, ctl->parts.toggle, ctl->parts.search_button, ctl->parts.overflow}[i]) && !im_nav_part_on(ctl, parts[i])) ? "Disabled"
                          : ctl->pressed == parts[i] && (hot || ctl->by_key || ctl->finger) ? "Pressed" : hot && ctl->pressed == IM_NAV_PART_NONE ? "PointerOver" : "Normal";
        (void)im_engine_states_go_to(&ctl->buttons[i], state, now_ms);
    }
    (void)im_engine_states_go_to(&ctl->heading, im_nav_narrow(ctl) ? "HeaderTextCollapsed" : "HeaderTextVisible", now_ms);
}

static bool same_place(im_rect a, im_rect b) { return a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom; }

/* A badge stands where its entry has it. False when somebody who heard of it has ended the view. */
static bool settle_badges(im_navigation_view *ctl) {
    static const im_fixed none[4] = {0};
    for (int l = 0; l < IM_NAV_LISTS; l++) {
        int32_t first, last;
        if (!im_nav_rows_drawn(ctl, l, &first, &last)) continue;
        for (int32_t r = first; r <= last && r < ctl->lists[l].count; r++) {
            im_info_badge *badge = ctl->items[ctl->lists[l].rows[r]].badge;
            if (!badge) continue;
            const im_rect at = im_nav_shown(ctl, im_nav_row_parts(ctl, l, r).badge);
            if (empty(at) || (badge->attached && same_place(badge->around, at))) continue;
            im_nav_watch w;
            im_nav_watch_begin(ctl, &w);
            const uint32_t turn = ctl->turn;
            const bool stands = im_info_badge_attach(badge, at, IM_INFO_BADGE_TOP_START, none);
            if (!im_nav_lives(ctl, &w)) return false;
            if (!stands) ctl->short_of = true;
            if (turn != ctl->turn) return true;
        }
    }
    return true;
}

/* What the tooltip says of a part, or NULL. */
static const char *tip_text(const im_navigation_view *ctl, im_nav_part part, int32_t i) {
    if (part == IM_NAV_PART_ITEM) {
        if (i < 0 || !focusable(ctl, i)) return NULL;
        if (ctl->items[i].id == IM_NAV_SETTINGS) return im_nav_top(ctl) || !ctl->open ? im_nav_word(ctl, IM_NAV_WORD_SETTINGS) : NULL;
        int list;
        return im_nav_narrow(ctl) && im_nav_where(ctl, i, &list, NULL) && list != IM_NAV_FLYOUT ? ctl->items[i].text : NULL;
    }
    if (!im_nav_part_on(ctl, part)) return NULL;
    return part == IM_NAV_PART_BACK ? im_nav_word(ctl, IM_NAV_WORD_BACK) : part == IM_NAV_PART_TOGGLE ? im_nav_word(ctl, ctl->open ? IM_NAV_WORD_CLOSE : IM_NAV_WORD_OPEN)
         : part == IM_NAV_PART_SEARCH_BUTTON ? im_nav_word(ctl, IM_NAV_WORD_SEARCH) : part == IM_NAV_PART_OVERFLOW ? im_nav_word(ctl, IM_NAV_WORD_MORE) : NULL;
}

/* Take the text out of the tooltip: it belongs to somebody who may take it away. */
static void empty_tip(im_navigation_view *ctl, uint32_t now_ms) {
    if (!ctl->tip) return;
    (void)im_tooltip_on_pointer_press(ctl->tip, now_ms);
    im_tooltip_set_text(ctl->tip, ctl->fonts.body, NULL, 0);
    ctl->tip_part = IM_NAV_PART_NONE;
    ctl->tip_id = 0;
}

/* One tooltip is enough for the view: it goes along with the pointer or the focus, whichever moved last. */
static void settle_tip(im_navigation_view *ctl, uint32_t now_ms) {
    im_tooltip *tip = ctl->tip;
    if (!tip || !ctl->laid_out) return;
    const bool focus = ctl->by_focus;
    im_nav_part part = !ctl->is_enabled || (focus && (!ctl->has_focus || !ctl->focus_seen)) || (!focus && !ctl->over) ? IM_NAV_PART_NONE : focus ? ctl->focus : ctl->hot;
    int32_t i = part == IM_NAV_PART_ITEM ? (focus ? ctl->focus_item : ctl->hot_item) : -1;
    const uint32_t id = i >= 0 ? ctl->items[i].id : 0;
    const char *text = tip_text(ctl, part, i);
    im_rect owner;
    if (!text || !text[0] || !im_navigation_view_part_rect(ctl, part, id, &owner)) {
        empty_tip(ctl, now_ms);
        ctl->tip_shut = false;
        return;
    }
    const bool other = part != ctl->tip_part || id != ctl->tip_id;
    if (other) {
        empty_tip(ctl, now_ms);
        ctl->tip_part = part;
        ctl->tip_id = id;
        ctl->tip_shut = false;
    }
    tip->owner_rect = owner;
    tip->work_area = empty(ctl->room) ? ctl->bounds : ctl->room;
    tip->placement = IM_TOOLTIP_PLACE_MOUSE;
    im_tooltip_set_rtl(tip, ctl->flow_rtl);
    im_tooltip_set_text_scale(tip, ctl->text_scale);
    im_tooltip_set_reduced_motion(tip, ctl->reduced_motion);
    if (tip->text != text) { /* the button to open the pane is now the one to close it */
        (void)im_tooltip_on_pointer_press(tip, now_ms);
        im_tooltip_set_text(tip, ctl->fonts.body, text, length(text));
    }
    if (ctl->pressed != IM_NAV_PART_NONE) ctl->tip_shut = true;
    if (ctl->tip_shut) (void)im_tooltip_on_pointer_press(tip, now_ms);
    else if (focus) {
        if (other) (void)im_tooltip_on_owner_focus(tip, true, now_ms);
    } else {
        const im_rect at = im_nav_shown(ctl, (im_rect){ctl->over_x, ctl->over_y, ctl->over_x + 1, ctl->over_y + 1});
        (void)im_tooltip_on_pointer_move(tip, at.left, at.top, now_ms);
    }
}

/* The last thing that is done with the view in every call. */
static void settle(im_navigation_view *ctl, uint32_t now_ms) {
    ctl->clock = now_ms;
    /* A flyout goes with what it hangs from: another width can take the button for the rest away, or put its entry behind that button. */
    if (ctl->laid_out && ctl->flyout != IM_NAV_NO_FLYOUT && empty(ctl->parts.popup) && (!close_flyout(ctl, now_ms) || !keep_focus(ctl, now_ms))) return;
    if (ctl->pressed != IM_NAV_PART_NONE && ctl->pressed != IM_NAV_PART_ITEM && !im_nav_part_on(ctl, ctl->pressed)) ctl->pressed = IM_NAV_PART_NONE;
    follow_mark(ctl, now_ms);
    look_under_pointer(ctl);
    im_state_buttons(ctl, now_ms);
    settle_tip(ctl, now_ms);
    if (settle_badges(ctl)) (void)im_nav_sync(ctl);
}

/* ---- keys ---- */

/* From the entry with the focus to the next one in its list that can have it. */
static bool step_from(im_navigation_view *ctl, int by, uint32_t now_ms) {
    int list;
    int32_t row;
    if (!im_nav_where(ctl, ctl->focus_item, &list, &row)) return true;
    const im_nav_list *l = &ctl->lists[list];
    for (int32_t r = row + by; r >= 0 && r < l->count; r += by) if (focusable(ctl, l->rows[r])) return focus_on(ctl, IM_NAV_PART_ITEM, l->rows[r], true, false, now_ms);
    return true;
}

static bool on_item_key(im_navigation_view *ctl, const im_input_event *ev, bool *used, uint32_t now_ms) {
    int list = IM_NAV_MENU;
    (void)im_nav_where(ctl, ctl->focus_item, &list, NULL);
    const bool wide = across(ctl, list);
    const int next = ctl->flow_rtl ? -1 : 1;
    *used = true;
    switch (ev->key) {
    case IM_VK_SPACE:
    case IM_VK_RETURN:
        ctl->focus_seen = true;
        return ev->key_repeat || invoke(ctl, ctl->focus_item, now_ms);
    case IM_VK_UP:
    case IM_VK_DOWN:
        if (wide) break;
        return step_from(ctl, ev->key == IM_VK_DOWN ? 1 : -1, now_ms);
    case IM_VK_LEFT:
    case IM_VK_RIGHT:
        if (!wide) break;
        return step_from(ctl, ev->key == IM_VK_RIGHT ? next : -next, now_ms);
    case VK_HOME:
    case VK_END: {
        const int32_t to = end_of(ctl, list, ev->key == VK_END);
        return to < 0 || focus_on(ctl, IM_NAV_PART_ITEM, to, true, false, now_ms);
    }
    case VK_PAGE_UP:
    case VK_PAGE_DOWN: {
        if (wide) break;
        im_scroller *s = &ctl->lists[list].scroll.view.scroller;
        const im_fixed at = s->axis[IM_SCROLLER_Y].offset, page = s->axis[IM_SCROLLER_Y].viewport, to = held((int64_t)at + (ev->key == VK_PAGE_DOWN ? page : -page), 0, im_scroller_max(s, IM_SCROLLER_Y));
        im_nav_watch w;
        im_nav_watch_begin(ctl, &w);
        (void)im_scroll_pane_scroll_to(&ctl->lists[list].scroll, 0, to, IM_SCROLLER_ANIMATE, now_ms);
        return im_nav_lives(ctl, &w);
    }
    default: break;
    }
    *used = false;
    return true;
}

/* F6: from the pane to the page, and back to where it was. */
static bool other_side(im_navigation_view *ctl, uint32_t now_ms) {
    if (ctl->focus != IM_NAV_PART_PAGE) return focus_on(ctl, IM_NAV_PART_PAGE, -1, true, false, now_ms);
    const int32_t at = ctl->pane_part == IM_NAV_PART_ITEM ? carrier(ctl, ctl->pane_item) : -1;
    if (at >= 0 && focusable(ctl, at)) return focus_on(ctl, IM_NAV_PART_ITEM, at, true, false, now_ms);
    if (ctl->pane_part != IM_NAV_PART_PAGE && im_nav_part_on(ctl, ctl->pane_part)) return focus_on(ctl, ctl->pane_part, -1, true, false, now_ms);
    static const im_nav_stop first[] = {{IM_NAV_PART_ITEM, IM_NAV_MENU}, {IM_NAV_PART_ITEM, IM_NAV_FOOTER}, {IM_NAV_PART_TOGGLE, 0}, {IM_NAV_PART_BACK, 0}};
    for (int i = 0; i < 4; i++) {
        const int went = stop_at(ctl, first[i], true, false, now_ms);
        if (went) return went > 0;
    }
    return true;
}

static bool on_key(im_navigation_view *ctl, const im_input_event *ev, bool *used, uint32_t now_ms) {
    const uint32_t mods = ev->mods & (IM_INPUT_MOD_SHIFT | IM_INPUT_MOD_CTRL | IM_INPUT_MOD_ALT);
    const bool own = ctl->focus > IM_NAV_PART_NONE && ctl->focus < IM_NAV_PART_SEARCH;
    *used = false;
    if (ev->kind == IM_INPUT_KEY_UP) {
        if (ev->key != IM_VK_SPACE || !ctl->by_key) return true;
        const im_nav_part part = ctl->pressed;
        ctl->by_key = false;
        ctl->pressed = IM_NAV_PART_NONE;
        *used = true;
        return part != ctl->focus || !im_nav_part_on(ctl, part) || press_button(ctl, part, now_ms);
    }
    if (ctl->by_key && ev->key != IM_VK_SPACE) { /* another key lets a button go without a click */
        ctl->by_key = false;
        ctl->pressed = IM_NAV_PART_NONE;
    }
    if (!ctl->has_focus) return true;
    *used = true;
    if (((ev->key == IM_VK_LEFT && mods == IM_INPUT_MOD_ALT) || (ev->key == VK_BROWSER_BACK && !mods)) && im_nav_over(ctl)) return close_pane(ctl, false, now_ms);
    if (ev->key == IM_VK_ESCAPE && !mods && ctl->flyout != IM_NAV_NO_FLYOUT) return close_flyout(ctl, now_ms);
    if (ev->key == IM_VK_ESCAPE && !mods && im_nav_over(ctl)) return close_pane(ctl, false, now_ms);
    if (ev->key == VK_F6 && !(mods & ~IM_INPUT_MOD_SHIFT) && ctl->flyout == IM_NAV_NO_FLYOUT && !im_nav_over(ctl)) return other_side(ctl, now_ms);
    if (ev->key == IM_VK_TAB && !(mods & ~IM_INPUT_MOD_SHIFT)) {
        const int went = tab(ctl, mods != 0, now_ms);
        *used = went != 0;
        return went >= 0;
    }
    *used = false;
    if (ctl->focus == IM_NAV_PART_SEARCH && ev->key == IM_VK_DOWN && !mods && !im_nav_top(ctl)) { /* what the search box has no use for */
        const int32_t first = end_of(ctl, IM_NAV_MENU, false);
        *used = first >= 0;
        return first < 0 || focus_on(ctl, IM_NAV_PART_ITEM, first, true, false, now_ms);
    }
    if (!own || mods) return true;
    if (ctl->focus == IM_NAV_PART_ITEM) return on_item_key(ctl, ev, used, now_ms);
    if (ev->key != IM_VK_SPACE && ev->key != IM_VK_RETURN) return true;
    *used = true;
    ctl->focus_seen = true;
    if (ev->key_repeat) return true;
    if (ev->key == IM_VK_RETURN) return press_button(ctl, ctl->focus, now_ms);
    ctl->pressed = ctl->focus;
    ctl->by_key = true;
    return true;
}

/* ---- pointers ---- */

/* What is at a point, from the corner of the view and not mirrored. A finger reaches further. */
static im_nav_part part_at(const im_navigation_view *ctl, im_fixed x, im_fixed y, bool finger, int32_t *item, bool *chevron, int *list) {
    const im_nav_parts *p = &ctl->parts;
    const im_fixed least = finger ? DIP(IM_TOUCH_MIN_DIP) : 0;
    *item = -1;
    *chevron = false;
    const bool popup = contains(p->popup, x, y);
    for (int l = IM_NAV_LISTS - 1; l >= 0; l--) {
        if (popup != (l == IM_NAV_FLYOUT) || !contains(ctl->lists[l].place, x, y)) continue;
        int32_t first, last;
        if (!im_nav_rows_seen(ctl, l, &first, &last)) continue;
        for (int32_t r = first; r <= last; r++) {
            const im_rect row = row_rect(ctl, l, r);
            if (!contains(row, x, y)) continue;
            *item = ctl->lists[l].rows[r];
            *list = l;
            const im_rect c = im_nav_row_parts(ctl, l, r).chevron;
            *chevron = !across(ctl, l) && !empty(c) && contains(finger ? im_touch_target(c, least) : c, x, y);
            return IM_NAV_PART_ITEM;
        }
    }
    if (popup) return IM_NAV_PART_NONE;
    const struct { im_nav_part part; im_rect r; } buttons[] = {{IM_NAV_PART_BACK, p->back}, {IM_NAV_PART_TOGGLE, p->toggle}, {IM_NAV_PART_SEARCH_BUTTON, p->search_button}, {IM_NAV_PART_OVERFLOW, p->overflow}};
    for (int i = 0; i < 4; i++) if (!empty(buttons[i].r) && contains(buttons[i].r, x, y)) return buttons[i].part;
    for (int i = 0; i < 4 && least; i++) if (!empty(buttons[i].r) && contains(im_touch_target(buttons[i].r, least), x, y)) return buttons[i].part;
    if (im_nav_leaving(ctl)) return IM_NAV_PART_PAGE;
    if (contains(p->search, x, y)) return IM_NAV_PART_SEARCH;
    if (contains(p->custom, x, y)) return IM_NAV_PART_CUSTOM;
    if (contains(p->foot, x, y)) return IM_NAV_PART_FOOT;
    const im_fixed w = im_nav_over(ctl) || !im_nav_pane_seen(ctl) || im_nav_top(ctl) ? 0 : p->content.left;
    if ((im_nav_over(ctl) && x < im_nav_open_width(ctl)) || x < w || (im_nav_top(ctl) && y < p->content.top)) return IM_NAV_PART_NONE;
    return IM_NAV_PART_PAGE;
}

static void look_under_pointer(im_navigation_view *ctl) {
    int list;
    ctl->hot = IM_NAV_PART_NONE;
    ctl->hot_item = -1;
    ctl->hot_chevron = false;
    if (ctl->over && ctl->is_enabled && ctl->laid_out) ctl->hot = part_at(ctl, ctl->over_x, ctl->over_y, false, &ctl->hot_item, &ctl->hot_chevron, &list);
}

/* A point of the window from the corner of the view, not mirrored. */
static void own_point(const im_navigation_view *ctl, const im_input_event *ev, im_fixed dpi_scale, im_fixed *x, im_fixed *y) {
    const int64_t at_x = (int64_t)ev->dev_x * IM_ONE / dpi_scale, at_y = (int64_t)ev->dev_y * IM_ONE / dpi_scale;
    *x = held(ctl->flow_rtl ? (int64_t)ctl->bounds.right - 1 - at_x : at_x - ctl->bounds.left, INT32_MIN / 4, INT32_MAX / 4);
    *y = held(at_y - ctl->bounds.top, INT32_MIN / 4, INT32_MAX / 4);
}

static bool press_at(im_navigation_view *ctl, const im_input_event *ev, im_fixed x, im_fixed y, bool finger, bool *used) {
    const uint32_t now = ev->timestamp_ms;
    int32_t item;
    bool chevron;
    int list = -1;
    const im_nav_part part = part_at(ctl, x, y, finger, &item, &chevron, &list);
    const bool inside = x >= 0 && y >= 0 && x < ctl->bounds.right - ctl->bounds.left && y < ctl->bounds.bottom - ctl->bounds.top;
    ctl->pressed = IM_NAV_PART_NONE;
    ctl->pressed_item = -1;
    *used = true;
    if (ctl->flyout != IM_NAV_NO_FLYOUT && !contains(ctl->parts.popup, x, y)) return close_flyout(ctl, now); /* a click beside a flyout only closes it */
    if (im_nav_over(ctl) && (part == IM_NAV_PART_PAGE || !inside)) return close_pane(ctl, false, now);
    *used = inside && (part < IM_NAV_PART_SEARCH);
    if (!inside && part != IM_NAV_PART_ITEM) return true;
    if (part == IM_NAV_PART_NONE || part >= IM_NAV_PART_SEARCH) return true;
    if (part == IM_NAV_PART_ITEM ? !focusable(ctl, item) : !im_nav_part_on(ctl, part)) return true;
    ctl->pressed = part;
    ctl->pressed_item = item;
    ctl->pressed_chevron = chevron;
    ctl->pointer_id = ev->pointer_id;
    ctl->by_key = false;
    if (chevron || finger) return true; /* a finger can still scroll */
    return focus_on(ctl, part, item, false, false, now);
}

static bool release_at(im_navigation_view *ctl, im_fixed x, im_fixed y, bool finger, bool *used, uint32_t now_ms) {
    const im_nav_part was = ctl->pressed;
    const int32_t was_item = ctl->pressed_item;
    int32_t item;
    bool chevron;
    int list;
    *used = was != IM_NAV_PART_NONE;
    ctl->pressed = IM_NAV_PART_NONE;
    ctl->pressed_item = -1;
    if (was == IM_NAV_PART_NONE || part_at(ctl, x, y, finger, &item, &chevron, &list) != was || item != was_item) return true;
    if (was != IM_NAV_PART_ITEM) return (!finger || focus_on(ctl, was, -1, false, false, now_ms)) && press_button(ctl, was, now_ms);
    if (ctl->pressed_chevron) return !chevron || expand(ctl, item, !ctl->items[item].expanded, now_ms);
    return (!finger || focus_on(ctl, was, item, false, false, now_ms)) && invoke(ctl, item, now_ms);
}

/* A finger scrolls a list, and presses only when it stays where it is. */
static bool on_touch(im_navigation_view *ctl, const im_input_event *ev, im_fixed x, im_fixed y, im_fixed dpi_scale, bool *used) {
    const uint32_t now = ev->timestamp_ms;
    if (ev->kind == IM_INPUT_POINTER_DOWN && !ctl->finger) {
        const int32_t flyout = ctl->flyout;
        const bool over = im_nav_over(ctl);
        if (!press_at(ctl, ev, x, y, true, used)) return false;
        if (!*used || flyout != ctl->flyout || over != im_nav_over(ctl)) return true;
        ctl->finger_list = NULL;
        for (int l = 0; l < IM_NAV_LISTS; l++) if (!across(ctl, l) && contains(ctl->lists[l].place, x, y)) ctl->finger_list = &ctl->lists[l];
        ctl->finger = true;
        ctl->caught = false;
        if (ctl->finger_list) {
            im_scroller *s = &ctl->finger_list->scroll.view.scroller;
            ctl->caught = s->axis[IM_SCROLLER_Y].motion != IM_SCROLLER_REST;
            im_scroller_hold(s, now);
        }
    } else if (ev->kind == IM_INPUT_POINTER_DOWN) ctl->pressed = IM_NAV_PART_NONE; /* a second finger presses nothing */
    if (!ctl->finger) return true;
    *used = true;
    im_gesture_event g = {0};
    const bool held_long = im_gesture_process(&ctl->gesture, ev, dpi_scale, &g), up = ev->kind == IM_INPUT_POINTER_UP;
    im_scroller *s = ctl->finger_list ? &ctl->finger_list->scroll.view.scroller : NULL;
    bool lives = true;
    switch (g.kind) {
    case IM_GESTURE_DRAG_START:
        ctl->pressed = IM_NAV_PART_NONE;
        if (s) im_scroller_drag_start(s, now);
        if (s) (void)im_scroller_drag(s, 0, g.dy);
        break;
    case IM_GESTURE_DRAG_DELTA:
        if (s && !s->dragging) im_scroller_drag_start(s, now);
        if (s) (void)im_scroller_drag(s, 0, g.dy);
        break;
    case IM_GESTURE_DRAG_END:
        if (s) im_scroller_drag_end(s, 0, g.velocity_y, now);
        break;
    case IM_GESTURE_PINCH_START:
    case IM_GESTURE_PINCH_DELTA:
    case IM_GESTURE_PINCH_END:
    case IM_GESTURE_CANCEL:
        ctl->pressed = IM_NAV_PART_NONE;
        if (s) im_scroller_drag_end(s, 0, 0, now);
        break;
    default:
        if (!up) break;
        if (s) im_scroller_let_go(s, now);
        if (ctl->caught || held_long) ctl->pressed = IM_NAV_PART_NONE;
        if (!ctl->gesture.active_count) ctl->finger = ctl->caught = false;
        lives = release_at(ctl, x, y, true, used, now);
        *used = true;
        return lives;
    }
    if (up && !ctl->gesture.active_count) ctl->finger = ctl->caught = false;
    return true;
}

static bool on_pen(im_navigation_view *ctl, const im_input_event *ev, im_fixed x, im_fixed y, im_fixed dpi_scale, bool *used) {
    if (ev->kind == IM_INPUT_POINTER_DOWN && !im_input_pen_is_tip(ev)) return true;
    return ctl->finger || ev->kind == IM_INPUT_POINTER_DOWN ? on_touch(ctl, ev, x, y, dpi_scale, used) : true;
}

static bool on_pointer(im_navigation_view *ctl, const im_input_event *ev, im_fixed dpi_scale, bool *used) {
    im_fixed x, y;
    own_point(ctl, ev, dpi_scale, &x, &y);
    *used = false;
    /* The bars of the lists come first: they lie over the entries. */
    if (ev->device != IM_DEVICE_TOUCH && ev->device != IM_DEVICE_PEN && ctl->pressed == IM_NAV_PART_NONE) {
        for (int i = 0; i < IM_NAV_LISTS; i++) {
            const int l = IM_NAV_LISTS - 1 - i;
            if (across(ctl, l) || empty(ctl->lists[l].place)) continue;
            if (ev->kind == IM_INPUT_POINTER_WHEEL && !contains(ctl->lists[l].place, x, y)) continue;
            if (ev->kind != IM_INPUT_POINTER_WHEEL && l != IM_NAV_FLYOUT && contains(ctl->parts.popup, x, y)) continue;
            im_nav_watch w;
            im_nav_watch_begin(ctl, &w);
            const bool took = im_scroll_pane_on_event(&ctl->lists[l].scroll, ev);
            if (!im_nav_lives(ctl, &w)) return false;
            *used = took || *used;
            if (took && ev->kind == IM_INPUT_POINTER_WHEEL) break;
        }
        if (ev->kind == IM_INPUT_POINTER_WHEEL) {
            *used = *used || contains(ctl->parts.popup, x, y) || im_nav_over(ctl);
            return true;
        }
    }
    if (ev->device != IM_DEVICE_TOUCH) {
        if (x != ctl->over_x || y != ctl->over_y || ev->kind == IM_INPUT_POINTER_DOWN) ctl->by_focus = false;
        ctl->over = ev->kind != IM_INPUT_POINTER_LEAVE && ev->kind != IM_INPUT_POINTER_CANCEL && !(ev->device == IM_DEVICE_PEN && ctl->finger);
        ctl->over_x = x;
        ctl->over_y = y;
        look_under_pointer(ctl);
    }
    if (*used) return true;
    if (ev->device == IM_DEVICE_TOUCH) return on_touch(ctl, ev, x, y, dpi_scale, used);
    if (ev->device == IM_DEVICE_PEN) return on_pen(ctl, ev, x, y, dpi_scale, used);
    switch (ev->kind) {
    case IM_INPUT_POINTER_DOWN: return press_at(ctl, ev, x, y, false, used);
    case IM_INPUT_POINTER_UP: return release_at(ctl, x, y, false, used, ev->timestamp_ms);
    case IM_INPUT_POINTER_MOVE: *used = ctl->pressed != IM_NAV_PART_NONE; return true;
    default: return true;
    }
}

static void cancel(im_navigation_view *ctl, uint32_t now_ms) {
    ctl->pressed = IM_NAV_PART_NONE;
    ctl->by_key = ctl->finger = ctl->caught = ctl->over = false;
    for (int i = 0; i < IM_NAV_LISTS; i++) {
        im_scroller_drag_end(&ctl->lists[i].scroll.view.scroller, 0, 0, now_ms);
        im_scroller_let_go(&ctl->lists[i].scroll.view.scroller, now_ms);
    }
    im_gesture_init(&ctl->gesture, 0u);
}

bool im_navigation_view_on_event(im_navigation_view *ctl, const im_input_event *ev, im_fixed dpi_scale) {
    if (!ctl || !ev || !ctl->is_enabled || !ctl->laid_out) return false;
    if (dpi_scale <= 0) dpi_scale = IM_ONE;
    bool used = false, lives = true;
    switch (ev->kind) {
    case IM_INPUT_KEY_DOWN:
    case IM_INPUT_KEY_UP:
        if (ctl->tip && ev->kind == IM_INPUT_KEY_DOWN && im_tooltip_on_key_down(ctl->tip, ev->key, ev->timestamp_ms)) ctl->tip_shut = true;
        lives = on_key(ctl, ev, &used, ev->timestamp_ms);
        break;
    case IM_INPUT_POINTER_CANCEL:
    case IM_INPUT_FOCUS_LOST:
        used = ev->kind == IM_INPUT_POINTER_CANCEL && (ctl->pressed != IM_NAV_PART_NONE || ctl->finger);
        cancel(ctl, ev->timestamp_ms);
        break;
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_WHEEL:
    case IM_INPUT_POINTER_LEAVE:
        lives = on_pointer(ctl, ev, dpi_scale, &used);
        if (lives && ev->kind == IM_INPUT_POINTER_DOWN) ctl->tip_shut = true;
        break;
    default: return false;
    }
    if (lives) settle(ctl, ev->timestamp_ms);
    return used;
}

/* ---- what the program does ---- */

bool im_navigation_view_init(im_navigation_view *ctl, const im_palette *palette, const im_nav_fonts *fonts, im_allocator alloc) {
    if (!ctl) return false;
    *ctl = (im_navigation_view){.chosen = -1, .pinned = -1, .flyout = IM_NAV_NO_FLYOUT, .hot_item = -1, .pressed_item = -1, .focus_item = -1, .pane_item = -1};
    if (!palette || !fonts || !fonts->body || !fonts->semibold || !alloc.alloc || !alloc.free) return false;
    ctl->fonts = *fonts;
    ctl->alloc = alloc;
    ctl->sizes = sizes_of(palette);
    ctl->open_length = DIP(320);
    ctl->compact_length = DIP(48);
    ctl->compact_from = DIP(641);
    ctl->expanded_from = DIP(1008);
    ctl->settings = ctl->back = ctl->toggle = ctl->pane_shown = ctl->is_enabled = true;
    ctl->scale = ctl->text_scale = IM_ONE;
    static const im_engine_template_id buttons[4] = {IM_ENGINE_TEMPLATE_NAV_BACK, IM_ENGINE_TEMPLATE_NAV_PANE_TOGGLE, IM_ENGINE_TEMPLATE_NAV_PANE_SEARCH, IM_ENGINE_TEMPLATE_NAV_OVERFLOW};
    for (int i = 0; i < 4; i++) im_engine_states_init(&ctl->buttons[i], buttons[i], palette);
    im_engine_states_init(&ctl->left, IM_ENGINE_TEMPLATE_NAV_ITEM_LEFT, palette);
    im_engine_states_init(&ctl->top, IM_ENGINE_TEMPLATE_NAV_ITEM_TOP, palette);
    im_engine_states_init(&ctl->rest, IM_ENGINE_TEMPLATE_NAV_ITEM_OVERFLOW, palette);
    im_engine_states_init(&ctl->gear, IM_ENGINE_TEMPLATE_NAV_SETTINGS_TOP, palette);
    im_engine_states_init(&ctl->heading, IM_ENGINE_TEMPLATE_NAV_ITEM_HEADER, palette);
    im_engine_states_init(&ctl->ruler, IM_ENGINE_TEMPLATE_NAV_ITEM_SEPARATOR, palette);
    im_engine_states_init(&ctl->view, IM_ENGINE_TEMPLATE_NAV_VIEW, palette);
    for (int i = 0; i < IM_NAV_LISTS; i++) {
        im_scroll_pane_init(&ctl->lists[i].scroll, palette);
        im_scroller *s = &ctl->lists[i].scroll.view.scroller;
        s->notch = (im_fixed)(IM_ONE * 15 / 100); /* the older ScrollViewer, which NavigationView has inside */
        s->brake = IM_SCROLLER_CHANGE_BRAKE;
        s->axis[IM_SCROLLER_X].enabled = false;
    }
    im_shadow_cache_init(&ctl->shadow, alloc, 0);
    im_gesture_init(&ctl->gesture, 0u);
    return im_navigation_view_set_entries(ctl, NULL, 0, 0);
}

void im_navigation_view_destroy(im_navigation_view *ctl) {
    if (!ctl) return;
    if (ctl->ended) *ctl->ended = true;
    ctl->ended = NULL;
    ctl->on_event = NULL;
    if (!ctl->alloc.free) return;
    empty_tip(ctl, ctl->clock);
    ctl->tip = NULL;
    im_nav_leave_peers(ctl);
    for (int i = 0; i < IM_NAV_LISTS; i++) im_scroll_pane_destroy(&ctl->lists[i].scroll);
    im_shadow_cache_destroy(&ctl->shadow);
    if (ctl->block) ctl->alloc.free(ctl->alloc.ctx, ctl->block, ctl->block_size);
    ctl->block = NULL;
    ctl->items = NULL;
    ctl->table = NULL;
    ctl->count = 0;
    ctl->laid_out = false;
}

/* Whether a row can be shown as it is. Fills the table, in which a number that is there twice shows. */
static bool row_valid(const im_nav_entry *e, size_t count, int32_t *table, size_t slots) {
    int depth = -1;
    im_nav_kind above = IM_NAV_ITEM;
    bool foot = false;
    for (size_t i = 0; i < slots; i++) table[i] = 0;
    for (size_t i = 0; i < count; i++) {
        if (!e[i].id || e[i].id == IM_NAV_SETTINGS || (unsigned)e[i].kind > IM_NAV_SEPARATOR || e[i].depth < 0 || e[i].depth > depth + 1) return false;
        if (e[i].depth == depth + 1 && depth >= 0 && above != IM_NAV_ITEM) return false;
        if (!e[i].depth) {
            if (foot && !e[i].footer) return false;
            foot = e[i].footer;
        }
        depth = e[i].depth;
        above = e[i].kind;
        size_t at = slot_of(e[i].id, slots);
        for (; table[at]; at = (at + 1) & (slots - 1)) if (e[table[at] - 1].id == e[i].id) return false;
        table[at] = (int32_t)i + 1;
    }
    size_t at = slot_of(IM_NAV_SETTINGS, slots);
    while (table[at]) at = (at + 1) & (slots - 1);
    table[at] = (int32_t)count + 1;
    return true;
}

static size_t aligned(size_t n) { return (n + 15u) & ~(size_t)15u; }

static const char *copied(char **to, const char *from) {
    if (!from) return NULL;
    char *at = *to;
    size_t n = 0;
    for (; from[n]; n++) at[n] = from[n];
    at[n] = 0;
    *to += n + 1;
    return at;
}

/* The entry of the new row that takes the focus of one that is gone: the next one of the old row that is still there and in sight, or the one before. */
static int32_t heir(const im_navigation_view *ctl, const im_nav_item *was, int32_t were, int32_t gone) {
    for (int way = 1; way >= -1; way -= 2)
        for (int32_t i = gone + way; i >= 0 && i < were; i += way) {
            const int32_t is = im_nav_find(ctl, was[i].id);
            if (is < 0 || !focusable(ctl, is) || (is == ctl->count - 1 && !ctl->settings)) continue;
            int32_t up = ctl->items[is].parent;
            while (up >= 0 && ctl->items[up].expanded) up = ctl->items[up].parent;
            if (up < 0) return is;
        }
    return -1;
}

bool im_navigation_view_set_entries(im_navigation_view *ctl, const im_nav_entry *entries, size_t count, uint32_t now_ms) {
    if (!ctl || !ctl->alloc.alloc || (count && !entries) || count > COUNT_MOST) return false;
    const char *settings = im_nav_word(ctl, IM_NAV_WORD_SETTINGS);
    const im_allocator a = ctl->alloc;
    const size_t n = count + 1;
    size_t slots = 16, letters = length(settings) + 1;
    while (slots < n * 2) slots *= 2;
    for (size_t i = 0; i < count; i++) letters += (entries[i].text ? length(entries[i].text) + 1 : 0) + (entries[i].automation_id ? length(entries[i].automation_id) + 1 : 0);
    const size_t items_size = aligned(n * sizeof(im_nav_item)), list_size = aligned((2 * n + 1) * sizeof(int32_t)), table_size = aligned(slots * sizeof(int32_t));
    const size_t size = items_size + IM_NAV_LISTS * list_size + table_size + letters;
    unsigned char *block = a.alloc(a.ctx, size);
    if (!block) return false;
    int32_t *table = (int32_t *)(void *)(block + items_size + IM_NAV_LISTS * list_size);
    if (!row_valid(entries, count, table, slots)) {
        a.free(a.ctx, block, size);
        return false;
    }
    im_nav_item *items = (im_nav_item *)block;
    char *text = (char *)block + items_size + IM_NAV_LISTS * list_size + table_size;
    int32_t last_at = -1; /* the entry before, and through it all that it is inside of */
    for (size_t i = 0; i < n; i++) {
        const im_nav_entry own = {.id = IM_NAV_SETTINGS, .footer = true, .text = settings, .icon = IM_ICON_SETTINGS, .automation_id = NULL};
        const im_nav_entry *e = i < count ? &entries[i] : &own;
        im_nav_item *it = &items[i];
        int32_t parent = last_at;
        while (parent >= 0 && items[parent].depth >= e->depth) {
            items[parent].end = (int32_t)i;
            parent = items[parent].parent;
        }
        *it = (im_nav_item){.id = e->id, .kind = e->kind, .depth = e->depth, .parent = parent, .end = (int32_t)i + 1, .icon = e->icon, .letter = e->letter, .badge = e->badge, .width = -1,
                            .footer = parent >= 0 ? items[parent].footer : e->footer, .disabled = e->disabled, .not_chosen = e->not_chosen, .peer = IM_PEER_NONE};
        it->text = copied(&text, e->text ? e->text : NULL);
        if (!it->text) it->text = "";
        it->automation_id = copied(&text, e->automation_id);
        last_at = (int32_t)i;
        /* What is seen at once is measured before anything of the old row goes. */
        if (ctl->laid_out && (im_nav_top(ctl) ? !e->depth || ctl->flyout != IM_NAV_NO_FLYOUT : ctl->flyout >= 0) && (it->width = text_width(ctl, it->text, it->kind == IM_NAV_HEADER)) < 0) {
            a.free(a.ctx, block, size);
            return false;
        }
    }
    for (size_t i = 0; i < n; i++) {
        const int32_t was = im_nav_find(ctl, items[i].id);
        if (was < 0) continue;
        items[i].peer = ctl->items[was].peer;
        ctl->items[was].peer = IM_PEER_NONE;
    }
    empty_tip(ctl, now_ms);
    /* The numbers of what was chosen, expanded and in focus find their entries again. */
    const uint32_t chosen = im_navigation_view_chosen(ctl), focus = im_navigation_view_focused(ctl), pane = ctl->pane_item >= 0 ? ctl->items[ctl->pane_item].id : 0;
    const uint32_t flyout = ctl->flyout >= 0 ? ctl->items[ctl->flyout].id : 0;
    int32_t gone = -1;
    if (chosen) gone = ctl->chosen;
    im_nav_item *was = ctl->items;
    const int32_t were = ctl->count;
    void *old = ctl->block;
    const size_t old_size = ctl->block_size;
    ctl->items = items;
    ctl->table = table;
    ctl->slots = slots;
    ctl->count = (int32_t)n;
    ctl->block = block;
    ctl->block_size = size;
    for (int l = 0; l < IM_NAV_LISTS; l++) {
        ctl->lists[l].rows = (int32_t *)(void *)(block + items_size + (size_t)l * list_size);
        ctl->lists[l].at = ctl->lists[l].rows + n;
        ctl->lists[l].at[0] = 0;
        ctl->lists[l].count = 0;
    }
    for (int32_t i = 0; i < were; i++) {
        if (!was[i].expanded && !was[i].reopen) continue;
        const int32_t is = im_nav_find(ctl, was[i].id);
        if (is < 0 || !im_nav_parent(ctl, is)) continue;
        items[is].expanded = was[i].expanded;
        items[is].reopen = was[i].reopen;
    }
    ctl->chosen = im_nav_find(ctl, chosen);
    if (ctl->chosen >= 0 && items[ctl->chosen].kind != IM_NAV_ITEM) ctl->chosen = -1;
    if (ctl->chosen >= 0) gone = -1;
    const int32_t had = ctl->focus_item;
    ctl->focus_item = im_nav_find(ctl, focus);
    if (focus && !usable(ctl, ctl->focus_item)) ctl->focus_item = heir(ctl, was, were, had);
    ctl->pane_item = im_nav_find(ctl, pane);
    ctl->pinned = -1;
    ctl->behind = false;
    ctl->pressed = ctl->pressed == IM_NAV_PART_ITEM ? IM_NAV_PART_NONE : ctl->pressed;
    ctl->pressed_item = -1;
    ctl->stale = true;
    if (ctl->flyout >= 0) {
        ctl->flyout = im_nav_find(ctl, flyout);
        if (ctl->flyout < 0 || !im_nav_parent(ctl, ctl->flyout)) ctl->flyout = IM_NAV_NO_FLYOUT;
        else if (items[ctl->flyout].disabled) items[ctl->flyout].expanded = false, ctl->flyout = IM_NAV_NO_FLYOUT;
    }
    /* Everything is in its new place before anybody can hear of it. */
    const bool lives = im_nav_forget_peers(ctl, was, were);
    if (old) a.free(a.ctx, old, old_size);
    if (!lives) return true;
    if (!arrange(ctl, now_ms) || !keep_focus(ctl, now_ms)) return true;
    if (gone >= 0) {
        im_nav_event event = {.kind = IM_NAV_CHOSEN, .before = chosen, .display = ctl->display};
        if (!tell(ctl, &event) || !im_nav_say_chosen(ctl, 0, chosen)) return true;
    }
    settle(ctl, now_ms);
    return true;
}

void im_navigation_view_set_words(im_navigation_view *ctl, const char *const *words, uint32_t now_ms) {
    if (!ctl) return;
    for (int i = 0; i < IM_NAV_WORDS; i++) ctl->words[i] = words ? words[i] : NULL;
    if (!ctl->count) return;
    ctl->items[ctl->count - 1].text = im_nav_word(ctl, IM_NAV_WORD_SETTINGS);
    ctl->items[ctl->count - 1].width = -1;
    ctl->stale = true;
    if (arrange(ctl, now_ms)) settle(ctl, now_ms);
}

void im_navigation_view_set_pane(im_navigation_view *ctl, im_nav_pane pane, uint32_t now_ms) {
    if (!ctl || (unsigned)pane > IM_NAV_PANE_LEFT_MINIMAL || pane == ctl->pane) return;
    if (!close_flyout(ctl, now_ms)) return;
    const bool top = im_nav_top(ctl);
    if (pane == IM_NAV_PANE_TOP && !close_pane(ctl, true, now_ms)) return;
    ctl->pane = pane;
    ctl->pinned = -1;
    ctl->behind = false;
    if (pane != IM_NAV_PANE_TOP) for (int32_t i = 0; i < ctl->count; i++) ctl->items[i].shut = false;
    ctl->stale = true;
    ctl->kept_shut = false;
    if (top || pane == IM_NAV_PANE_TOP) ctl->moving.on = false;
    if (ctl->laid_out && adapt(ctl, now_ms) && arrange(ctl, now_ms) && keep_focus(ctl, now_ms)) settle(ctl, now_ms);
}

bool im_navigation_view_set_lengths(im_navigation_view *ctl, im_fixed compact_from, im_fixed expanded_from, im_fixed open_length, im_fixed compact_length, uint32_t now_ms) {
    if (!ctl || compact_from < 0 || expanded_from < 0 || open_length < 0 || compact_length < 0 || open_length > SIDE_MOST || compact_length > SIDE_MOST) return false;
    ctl->compact_from = compact_from;
    ctl->expanded_from = expanded_from;
    ctl->open_length = open_length;
    ctl->compact_length = compact_length;
    if (ctl->laid_out && adapt(ctl, now_ms)) settle(ctl, now_ms);
    return true;
}

bool im_navigation_view_set_places(im_navigation_view *ctl, const im_nav_places *places, const char *title, uint32_t now_ms) {
    if (!ctl || !places) return false;
    const im_fixed sizes[5] = {places->header_h, places->custom_w, places->custom_h, places->foot_w, places->foot_h};
    for (int i = 0; i < 5; i++) if (sizes[i] < 0 || sizes[i] > SIDE_MOST) return false;
    ctl->places = *places;
    ctl->title = title;
    if (arrange(ctl, now_ms) && keep_focus(ctl, now_ms)) settle(ctl, now_ms);
    return true;
}

void im_navigation_view_set_tooltip(im_navigation_view *ctl, im_tooltip *tip, uint32_t now_ms) {
    if (!ctl || tip == ctl->tip) return;
    empty_tip(ctl, now_ms);
    ctl->tip = tip;
    settle(ctl, now_ms);
}

void im_navigation_view_set_buttons(im_navigation_view *ctl, bool back, bool back_enabled, bool toggle, bool settings, uint32_t now_ms) {
    if (!ctl) return;
    ctl->stale = ctl->stale || ctl->settings != settings;
    ctl->back = back;
    ctl->back_enabled = back_enabled;
    ctl->toggle = toggle;
    ctl->settings = settings;
    if (!settings && ctl->chosen >= 0 && ctl->chosen == ctl->count - 1 && !choose(ctl, -1, IM_NAV_WAY_ENTRANCE, now_ms)) return;
    if (arrange(ctl, now_ms) && keep_focus(ctl, now_ms)) settle(ctl, now_ms);
}

void im_navigation_view_set_pane_shown(im_navigation_view *ctl, bool shown, uint32_t now_ms) {
    if (!ctl || shown == ctl->pane_shown) return;
    if (!close_flyout(ctl, now_ms) || (!shown && !close_pane(ctl, true, now_ms))) return;
    ctl->pane_shown = shown;
    ctl->stale = true;
    if (!arrange(ctl, now_ms)) return;
    if (shown && ctl->display == IM_NAV_EXPANDED && !im_nav_top(ctl) && !ctl->kept_shut && !open_pane(ctl, now_ms)) return;
    if (keep_focus(ctl, now_ms)) settle(ctl, now_ms);
}

void im_navigation_view_open(im_navigation_view *ctl, bool open, uint32_t now_ms) {
    if (!ctl || im_nav_top(ctl) || (open && !ctl->pane_shown)) return;
    ctl->said_open = true;
    if (open == ctl->open && !ctl->closing) return;
    ctl->kept_shut = !open;
    if (open ? open_pane(ctl, now_ms) : close_pane(ctl, true, now_ms)) settle(ctl, now_ms);
}

bool im_navigation_view_choose(im_navigation_view *ctl, uint32_t id, uint32_t now_ms) {
    if (!ctl) return false;
    const int32_t i = im_nav_find(ctl, id);
    if ((id && i < 0) || (i >= 0 && (ctl->items[i].kind != IM_NAV_ITEM || (i == ctl->count - 1 && !ctl->settings)))) return false;
    if (i == ctl->chosen) return true;
    ctl->behind = im_nav_top(ctl) && i >= 0 && ctl->items[im_nav_root(ctl, i)].shut; /* it stays there until the room or the entries change */
    if (!choose(ctl, i, i < 0 ? IM_NAV_WAY_ENTRANCE : way_to(ctl, i), now_ms)) return true;
    const int32_t is = im_nav_find(ctl, id);
    if (is >= 0 && is == ctl->chosen && !im_nav_parent(ctl, is) && im_nav_over(ctl) && !close_pane(ctl, true, now_ms)) return true;
    settle(ctl, now_ms);
    return true;
}

uint32_t im_navigation_view_chosen(const im_navigation_view *ctl) { return ctl && ctl->chosen >= 0 ? ctl->items[ctl->chosen].id : 0; }

bool im_navigation_view_expand(im_navigation_view *ctl, uint32_t id, bool expanded, uint32_t now_ms) {
    const int32_t i = ctl ? im_nav_find(ctl, id) : -1;
    if (i < 0 || !im_nav_parent(ctl, i)) return false;
    if (expand(ctl, i, expanded, now_ms)) settle(ctl, now_ms);
    return true;
}

bool im_navigation_view_activate(im_navigation_view *ctl, im_nav_part part, uint32_t id, uint32_t now_ms) {
    if (!ctl || !ctl->is_enabled || part <= IM_NAV_PART_NONE || part >= IM_NAV_PART_SEARCH) return false;
    const int32_t i = part == IM_NAV_PART_ITEM ? im_nav_find(ctl, id) : -1;
    if (part == IM_NAV_PART_ITEM ? !usable(ctl, i) : !im_nav_part_on(ctl, part)) return false;
    if (part == IM_NAV_PART_ITEM ? invoke(ctl, i, now_ms) : press_button(ctl, part, now_ms)) settle(ctl, now_ms);
    return true;
}

im_peer_result im_navigation_view_create_peer(im_navigation_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!ctl || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    if (im_nav_has_peer(ctl) && ctl->peer_tree == tree) {
        *out_id = ctl->peer_id;
        return IM_PEER_OK;
    }
    const im_peer_desc desc = {
        .role = IM_ROLE_CUSTOM, .state_flags = im_nav_peer_flags(ctl->is_enabled, false), .bounds = ctl->bounds, .inventory_id = IM_NAVIGATION_VIEW_INVENTORY_ID, /* WinUI's has no class name */
        .pattern_mask = IM_PAT_SELECTION, .pattern_ops = &im_nav_view_ops, .pattern_ctx = ctl, .on_removed = im_nav_peer_gone,
        .owner_tree = &ctl->peer_tree, .owner_id = &ctl->peer_id, /* set before a listener hears of it, which may end the view */
    };
    im_nav_watch watch;
    im_nav_watch_begin(ctl, &watch);
    im_nav_leave_peers(ctl); /* that of another tree */
    im_peer_id id = IM_PEER_NONE;
    const im_peer_result r = watch.ended ? IM_PEER_ERR_REMOVED : im_peer_create(tree, parent, &desc, &id);
    if (!im_nav_lives(ctl, &watch)) return IM_PEER_ERR_REMOVED;
    if (r != IM_PEER_OK) return r;
    if (!im_nav_sync(ctl) || !im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED;
    *out_id = id;
    return IM_PEER_OK;
}

void im_navigation_view_set_enabled(im_navigation_view *ctl, bool enabled, uint32_t now_ms) {
    if (!ctl || enabled == ctl->is_enabled) return;
    if (!enabled) {
        if (!close_flyout(ctl, now_ms)) return;
        cancel(ctl, now_ms);
        ctl->has_focus = false;
    }
    ctl->is_enabled = enabled;
    settle(ctl, now_ms);
}

void im_navigation_view_set_rtl(im_navigation_view *ctl, bool rtl, uint32_t now_ms) {
    if (!ctl || rtl == ctl->flow_rtl) return;
    ctl->flow_rtl = rtl;
    for (int i = 0; i < IM_NAV_LISTS; i++) {
        im_nav_watch w;
        im_nav_watch_begin(ctl, &w);
        im_scroll_pane_set_rtl(&ctl->lists[i].scroll, rtl, now_ms);
        if (!im_nav_lives(ctl, &w)) return;
    }
    if (arrange(ctl, now_ms)) settle(ctl, now_ms);
}

static void measure_again(im_navigation_view *ctl) {
    for (int32_t i = 0; i < ctl->count; i++) ctl->items[i].width = -1;
    ctl->stale = true;
}

void im_navigation_view_set_appearance(im_navigation_view *ctl, const im_appearance *look, uint32_t now_ms) {
    if (!ctl || !look || (unsigned)look->palette.theme > IM_THEME_HIGH_CONTRAST) return;
    im_engine_state *all[] = {&ctl->buttons[0], &ctl->buttons[1], &ctl->buttons[2], &ctl->buttons[3], &ctl->left, &ctl->top, &ctl->rest, &ctl->gear, &ctl->heading, &ctl->ruler, &ctl->view};
    for (size_t i = 0; i < sizeof all / sizeof *all; i++) {
        (void)im_engine_states_refresh_theme(all[i], &look->palette, now_ms);
        im_engine_states_set_reduced_motion(all[i], look->reduced_animation, now_ms);
    }
    for (int i = 0; i < IM_NAV_LISTS; i++) {
        im_nav_watch w;
        im_nav_watch_begin(ctl, &w);
        im_scroll_pane_set_appearance(&ctl->lists[i].scroll, look, now_ms);
        if (!im_nav_lives(ctl, &w)) return;
    }
    const uint32_t percent = look->text_scale_percent < 100u ? 100u : look->text_scale_percent > 300u ? 300u : look->text_scale_percent;
    const im_fixed scale = (im_fixed)((int64_t)IM_ONE * percent / 100);
    if (scale != ctl->text_scale) {
        ctl->text_scale = scale;
        measure_again(ctl);
    }
    ctl->sizes = sizes_of(&look->palette);
    ctl->stale = true;
    ctl->reduced_motion = look->reduced_animation;
    if (ctl->reduced_motion) ctl->marking.on = false;
    if (ctl->reduced_motion && !arrived(ctl)) return;
    if (arrange(ctl, now_ms)) settle(ctl, now_ms);
}

bool im_navigation_view_set_density(im_navigation_view *ctl, int density) {
    if (!ctl || density < 0 || density > 1) return false;
    ctl->density = density;
    return true;
}

void im_navigation_view_layout(im_navigation_view *ctl, im_rect bounds, im_fixed dpi_scale, uint32_t now_ms) {
    if (!ctl) return;
    const im_fixed left = held(bounds.left, -SIDE_MOST, SIDE_MOST), top = held(bounds.top, -SIDE_MOST, SIDE_MOST);
    const im_rect to = {left, top, left + held((int64_t)bounds.right - bounds.left, 0, SIDE_MOST), top + held((int64_t)bounds.bottom - bounds.top, 0, SIDE_MOST)};
    if (dpi_scale <= 0) dpi_scale = IM_ONE;
    if (dpi_scale != ctl->scale) measure_again(ctl);
    ctl->bounds = to;
    ctl->scale = dpi_scale;
    ctl->laid_out = true;
    if (adapt(ctl, now_ms) && keep_focus(ctl, now_ms)) settle(ctl, now_ms);
}

bool im_navigation_view_part_rect(const im_navigation_view *ctl, im_nav_part part, uint32_t id, im_rect *out) {
    if (!ctl || !ctl->laid_out) return false;
    const im_nav_parts *p = &ctl->parts;
    const im_rect parts[] = {[IM_NAV_PART_BACK] = p->back, [IM_NAV_PART_TOGGLE] = p->toggle, [IM_NAV_PART_SEARCH_BUTTON] = p->search_button, [IM_NAV_PART_OVERFLOW] = p->overflow,
                             [IM_NAV_PART_SEARCH] = p->search, [IM_NAV_PART_CUSTOM] = p->custom, [IM_NAV_PART_FOOT] = p->foot, [IM_NAV_PART_PAGE] = p->page};
    im_rect r = {0};
    int list = IM_NAV_MENU;
    int32_t row;
    if (part == IM_NAV_PART_ITEM) { if (im_nav_where(ctl, im_nav_find(ctl, id), &list, &row)) r = row_rect(ctl, list, row); }
    else if (part > IM_NAV_PART_NONE && part <= IM_NAV_PART_PAGE) r = parts[part];
    /* What the program has in the view goes along with the pane. */
    const im_fixed by = empty(r) ? 0 : part == IM_NAV_PART_PAGE ? im_nav_page_shift(ctl, ctl->clock) : part >= IM_NAV_PART_SEARCH || (part == IM_NAV_PART_ITEM && list != IM_NAV_FLYOUT) ? im_nav_pane_shift(ctl, ctl->clock) : 0;
    r.left += by;
    r.right += by;
    if (out) *out = im_nav_shown(ctl, r);
    return !empty(r);
}

im_rect im_navigation_view_popup(const im_navigation_view *ctl) {
    if (!ctl || empty(ctl->parts.popup)) return (im_rect){0};
    im_palette palette;
    if (!im_engine_states_palette(&ctl->view, &palette)) return (im_rect){0};
    const im_thickness out = im_shadow_outset(DIP(32), palette.theme);
    const im_rect p = im_nav_shown(ctl, ctl->parts.popup);
    return (im_rect){p.left - out.left, p.top - out.top, p.right + out.right, p.bottom + out.bottom};
}

void im_navigation_view_set_focus(im_navigation_view *ctl, bool focus, im_nav_part part, bool backwards, bool seen, uint32_t now_ms) {
    if (!ctl) return;
    if (!focus || !ctl->is_enabled) {
        ctl->has_focus = false;
        if (ctl->by_key) ctl->by_key = false, ctl->pressed = IM_NAV_PART_NONE;
        if (!close_flyout(ctl, now_ms)) return;
        settle(ctl, now_ms);
        return;
    }
    if (part >= IM_NAV_PART_SEARCH && part <= IM_NAV_PART_PAGE) { /* the program gave it to its own part, and knows */
        ctl->has_focus = true;
        ctl->focus = part;
        ctl->focus_item = -1;
        ctl->focus_seen = seen;
        if (part != IM_NAV_PART_PAGE) ctl->pane_part = part;
    } else {
        ctl->focus = IM_NAV_PART_NONE;
        const im_nav_stop *stops = im_nav_top(ctl) ? top_stops : left_stops;
        const int count = im_nav_top(ctl) ? TOP_STOPS : LEFT_STOPS;
        int went = 0;
        for (int i = 0; i < count && !went; i++) went = stop_at(ctl, stops[backwards ? count - 1 - i : i], seen, backwards, now_ms);
        if (went < 0) return;
    }
    settle(ctl, now_ms);
}

bool im_navigation_view_focus(im_navigation_view *ctl, im_nav_part part, uint32_t id, bool seen, uint32_t now_ms) {
    if (!ctl || !ctl->is_enabled || part <= IM_NAV_PART_NONE || part >= IM_NAV_PART_SEARCH) return false;
    const int32_t i = part == IM_NAV_PART_ITEM ? im_nav_find(ctl, id) : -1;
    if (part == IM_NAV_PART_ITEM ? !usable(ctl, i) || carrier(ctl, i) != i : !im_nav_part_on(ctl, part)) return false;
    if (focus_on(ctl, part, i, seen, false, now_ms)) settle(ctl, now_ms);
    return true;
}

uint32_t im_navigation_view_focused(const im_navigation_view *ctl) {
    return ctl && ctl->has_focus && ctl->focus == IM_NAV_PART_ITEM && ctl->focus_item >= 0 ? ctl->items[ctl->focus_item].id : 0;
}

bool im_navigation_view_step(im_navigation_view *ctl, uint32_t now_ms) {
    if (!ctl) return false;
    bool busy = false, scrolled = false;
    const bool scrolls = im_nav_scrolls(ctl);
    ctl->clock = now_ms;
    for (int i = 0; i < IM_NAV_LISTS; i++) {
        const int64_t was = im_nav_offset(ctl, i);
        im_nav_watch w;
        im_nav_watch_begin(ctl, &w);
        busy = im_scroll_pane_step(&ctl->lists[i].scroll, now_ms) || busy;
        if (!im_nav_lives(ctl, &w)) return false;
        scrolled = scrolled || was != im_nav_offset(ctl, i);
    }
    for (int i = 0; i < 4; i++) busy = im_engine_states_is_animating(&ctl->buttons[i], now_ms) || busy;
    busy = im_engine_states_is_animating(&ctl->heading, now_ms) || busy;
    if (ctl->marking.on && now_ms - ctl->marking.start_ms >= ctl->marking.ms) ctl->marking.on = false;
    if (ctl->moving.on && now_ms - ctl->moving.start_ms >= ctl->moving.ms) {
        const bool left = im_nav_leaving(ctl);
        if (!arrived(ctl) || (left && !arrange(ctl, now_ms))) return false;
        scrolled = true;
    }
    if (ctl->short_of) {
        ctl->short_of = false;
        ctl->stale = true;
        if (!arrange(ctl, now_ms) || !keep_focus(ctl, now_ms)) return false;
        scrolled = true;
    }
    if (scrolled || (scrolls && !im_nav_scrolls(ctl))) {
        im_nav_watch w;
        im_nav_watch_begin(ctl, &w);
        settle(ctl, now_ms);
        if (!im_nav_lives(ctl, &w)) return false;
    }
    if (ctl->tip) {
        (void)im_tooltip_step_timers(ctl->tip, now_ms);
        busy = busy || ctl->tip->is_pending || (ctl->tip->is_open && (!ctl->tip->pointer_over_owner || im_tooltip_open_progress(ctl->tip, now_ms) < IM_ONE));
    }
    return busy || ctl->marking.on || ctl->moving.on || ctl->short_of;
}
