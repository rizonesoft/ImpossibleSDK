/* Impossible UI: what a screen reader sees of the calendar view. Portable, see controls/calendar_view.h.
   Ported from pinned microsoft-ui-xaml (MIT), dxaml/xcp/dxaml/lib: CalendarViewAutomationPeer_Partial.cpp, CalendarViewBaseItemAutomationPeer_Partial.cpp,
   CalendarViewDayItemAutomationPeer_Partial.cpp and CalendarViewItemAutomationPeer_Partial.cpp. */
#include "calendar_view_internal.h"

/* More changed days than this are told as one (BulkChildrenLimit). */
#define SAY_EACH 20

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

bool im_calendar_view_has_peer(const im_calendar_view *ctl) {
    return ctl->peer_tree && ctl->peer_id != IM_PEER_NONE && im_peer_is_alive(ctl->peer_tree, ctl->peer_id);
}

uint32_t im_calendar_view_peer_flags(const im_calendar_view *ctl) {
    return IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | (ctl->is_enabled ? IM_PEER_STATE_ENABLED : 0u);
}

/* The peer has gone, by whoever's doing. */
void im_calendar_view_peer_removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_calendar_view *ctl = ctx;
    if (!ctl || ctl->peer_tree != tree) return;
    for (int i = 0; i < 3; i++) if (ctl->part_peers[i] == peer) ctl->part_peers[i] = IM_PEER_NONE;
    for (int i = 0; i < 7; i++) if (ctl->weekday_peers[i] == peer) ctl->weekday_peers[i] = IM_PEER_NONE;
    for (int i = 0; i < IM_CALENDAR_VIEW_PEERS; i++) if (ctl->item_peers[i] == peer) ctl->item_peers[i] = IM_PEER_NONE;
    if (ctl->peer_id != peer) return;
    ctl->peer_tree = NULL;
    ctl->peer_id = IM_PEER_NONE;
}

void im_calendar_view_leave_peers(im_calendar_view *ctl) {
    im_peer_tree *tree = ctl->peer_tree;
    const im_peer_id id = ctl->peer_id;
    ctl->peer_tree = NULL;
    ctl->peer_id = IM_PEER_NONE;
    for (int i = 0; i < 3; i++) ctl->part_peers[i] = IM_PEER_NONE;
    for (int i = 0; i < 7; i++) ctl->weekday_peers[i] = IM_PEER_NONE;
    for (int i = 0; i < IM_CALENDAR_VIEW_PEERS; i++) ctl->item_peers[i] = IM_PEER_NONE;
    ctl->peer_count = 0;
    /* The last thing: who hears of it may end the view. */
    if (tree && id != IM_PEER_NONE && im_peer_is_alive(tree, id)) (void)im_peer_remove(tree, id);
}

/* ---- what the peers answer ---- */

/* The item that a peer stands for, or -1. */
static int32_t item_of(const im_calendar_view *ctl, im_peer_id peer) {
    for (int32_t i = 0; peer != IM_PEER_NONE && i < ctl->peer_count; i++) if (ctl->item_peers[i] == peer) return ctl->peer_first + i;
    return -1;
}

static im_peer_id peer_of(const im_calendar_view *ctl, int32_t item) {
    return item >= ctl->peer_first && item < ctl->peer_first + ctl->peer_count ? ctl->item_peers[item - ctl->peer_first] : IM_PEER_NONE;
}

static int32_t day_of(const im_calendar_view *ctl, int32_t item) {
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->peer_zoom);
    return im_calendar_items_day(&items, item);
}

/* The first row that is seen, wholly or in part. */
static int32_t first_row(const im_calendar_view *ctl) { return im_calendar_view_row(ctl, ctl->zoom, ctl->peer_first, NULL); }

static im_peer_result give(const char *text, size_t len, char *buf, size_t cap, size_t *out_len) {
    size_t n = cap ? (len < cap ? len : cap - 1) : 0;
    while (n && n < len && ((unsigned char)text[n] & 0xC0u) == 0x80u) n--;
    for (size_t i = 0; buf && i < n; i++) buf[i] = text[i];
    if (buf && cap) buf[n] = 0;
    if (out_len) *out_len = len;
    return IM_PEER_OK;
}

static size_t say_date(const im_calendar_view *ctl, int32_t day, char *out, size_t cap) {
    const size_t n = im_calendar_write(ctl->names, IM_CALENDAR_SAY_DATE, day, out, cap);
    return n < cap ? n : length(out);
}

/* The one chosen day, both ends of a range, or else what the header says. */
static im_peer_result get_value(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, char *buf, size_t cap, size_t *out_len) {
    const im_calendar_view *ctl = ctx;
    (void)tree;
    (void)peer;
    char text[2 * (4 * IM_CALENDAR_NAME_MAX) + 8];
    size_t n = 0;
    if (ctl->chosen_count == 1 && (ctl->selection == IM_CALENDAR_SELECT_RANGE || ctl->room[0].first == ctl->room[0].last)) {
        n = say_date(ctl, ctl->room[0].first, text, 4 * IM_CALENDAR_NAME_MAX);
        if (ctl->room[0].first != ctl->room[0].last) {
            text[n++] = ' ';
            text[n++] = '-';
            text[n++] = ' ';
            n += say_date(ctl, ctl->room[0].last, text + n, 4 * IM_CALENDAR_NAME_MAX);
        }
    } else {
        (void)im_calendar_view_header(ctl, text, sizeof text);
        n = length(text);
    }
    return give(text, n, buf, cap, out_len);
}

static im_peer_result value_is_readonly(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, bool *out) {
    (void)tree;
    (void)peer;
    (void)ctx;
    *out = true;
    return IM_PEER_OK;
}

/* The chosen days that are in view, as WinUI gives those that it has made items for. */
static im_peer_result selection_get_items(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_id *ids, uint32_t cap, uint32_t *count) {
    const im_calendar_view *ctl = ctx;
    (void)tree;
    (void)peer;
    uint32_t n = 0;
    for (int32_t i = 0; ctl->peer_zoom == IM_CALENDAR_ZOOM_MONTH && i < ctl->peer_count; i++) {
        if (ctl->item_peers[i] == IM_PEER_NONE || !im_calendar_runs_find(ctl->room, ctl->chosen_count, day_of(ctl, ctl->peer_first + i), day_of(ctl, ctl->peer_first + i))) continue;
        if (ids && n < cap) ids[n] = ctl->item_peers[i];
        n++;
    }
    *count = n;
    return IM_PEER_OK;
}

static im_peer_result selection_get(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_selection_info *out) {
    const im_calendar_view *ctl = ctx;
    *out = (im_peer_selection_info){.can_select_multiple = ctl->selection >= IM_CALENDAR_SELECT_MULTIPLE};
    return selection_get_items(tree, peer, ctx, NULL, 0, &out->selected_count);
}

static im_peer_result grid_get(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, int32_t *rows, int32_t *columns) {
    const im_calendar_view *ctl = ctx;
    (void)tree;
    (void)peer;
    *rows = ctl->panels[ctl->zoom].rows;
    *columns = ctl->panels[ctl->zoom].columns;
    return IM_PEER_OK;
}

/* No peer for a place before the first day or after the last one. */
static im_peer_result grid_get_item(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, int32_t row, int32_t column, im_peer_id *out) {
    const im_calendar_view *ctl = ctx;
    const im_calendar_panel *p = &ctl->panels[ctl->zoom];
    (void)tree;
    (void)peer;
    *out = IM_PEER_NONE;
    if (row < 0 || column < 0 || row >= p->rows || column >= p->columns) return IM_PEER_ERR_OUT_OF_RANGE;
    if (ctl->peer_count) *out = peer_of(ctl, (first_row(ctl) + row) * p->columns + column - p->lead);
    return IM_PEER_OK;
}

static im_peer_result table_get_major(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_row_or_column_major *out) {
    (void)tree;
    (void)peer;
    (void)ctx;
    *out = IM_TABLE_ROW_MAJOR;
    return IM_PEER_OK;
}

static im_peer_result table_get_headers(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, bool columns, im_peer_id *ids, uint32_t cap, uint32_t *count) {
    const im_calendar_view *ctl = ctx;
    (void)tree;
    (void)peer;
    uint32_t n = 0;
    for (int i = 0; columns && i < 7; i++) {
        if (ctl->weekday_peers[i] == IM_PEER_NONE) continue;
        if (ids && n < cap) ids[n] = ctl->weekday_peers[i];
        n++;
    }
    *count = n;
    return IM_PEER_OK;
}

const im_peer_pattern_ops im_calendar_view_peer_ops = {
    .get_value = get_value, .value_is_readonly = value_is_readonly, .selection_get = selection_get, .selection_get_items = selection_get_items, .grid_get = grid_get,
    .grid_get_item = grid_get_item, .table_get_major = table_get_major, .table_get_headers = table_get_headers,
};

static im_peer_result grid_item_get(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_grid_item_info *out) {
    const im_calendar_view *ctl = ctx;
    const int32_t item = item_of(ctl, peer);
    (void)tree;
    if (item < 0) return IM_PEER_ERR_REMOVED;
    *out = (im_peer_grid_item_info){.row_span = 1, .column_span = 1, .containing_grid = ctl->peer_id};
    out->row = im_calendar_view_row(ctl, ctl->zoom, item, &out->column) - first_row(ctl);
    return IM_PEER_OK;
}

static im_peer_result table_item_get_headers(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, bool columns, im_peer_id *ids, uint32_t cap, uint32_t *count) {
    const im_calendar_view *ctl = ctx;
    const int32_t item = item_of(ctl, peer);
    int32_t column;
    (void)tree;
    *count = 0;
    if (item < 0) return IM_PEER_ERR_REMOVED;
    if (!columns || ctl->peer_zoom != IM_CALENDAR_ZOOM_MONTH) return IM_PEER_OK;
    (void)im_calendar_view_row(ctl, IM_CALENDAR_ZOOM_MONTH, item, &column);
    if (ctl->weekday_peers[column] == IM_PEER_NONE) return IM_PEER_OK;
    if (ids && cap) ids[0] = ctl->weekday_peers[column];
    *count = 1;
    return IM_PEER_OK;
}

/* A day chosen through its peer. The tree sends the event of the peer itself, so say_chosen leaves it out. */
static im_peer_result take(im_calendar_view *ctl, im_peer_id peer, im_calendar_view_way way) {
    const int32_t item = item_of(ctl, peer);
    if (item < 0 || ctl->peer_zoom != IM_CALENDAR_ZOOM_MONTH) return IM_PEER_ERR_REMOVED;
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    ctl->peer_acting = peer;
    const bool took = im_calendar_view_take_day(ctl, day_of(ctl, item), way, ctl->clock);
    if (!im_calendar_view_watch_end(ctl, &watch)) return IM_PEER_ERR_REMOVED;
    ctl->peer_acting = IM_PEER_NONE;
    return took ? IM_PEER_OK : IM_PEER_ERR_UNSUPPORTED;
}

static im_peer_result item_select(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    (void)tree;
    return take(ctx, peer, IM_CALENDAR_WAY_ONLY);
}
static im_peer_result item_add(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    (void)tree;
    return take(ctx, peer, IM_CALENDAR_WAY_ADD);
}
static im_peer_result item_remove(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    (void)tree;
    return take(ctx, peer, IM_CALENDAR_WAY_REMOVE);
}

static im_peer_result item_is_selected(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, bool *out, im_peer_id *container) {
    const im_calendar_view *ctl = ctx;
    const int32_t item = item_of(ctl, peer);
    (void)tree;
    if (item < 0) return IM_PEER_ERR_REMOVED;
    const int32_t day = day_of(ctl, item);
    *out = im_calendar_runs_find(ctl->room, ctl->chosen_count, day, day) != NULL;
    *container = ctl->peer_id;
    return IM_PEER_OK;
}

static im_peer_result item_into_view(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_calendar_view *ctl = ctx;
    const int32_t item = item_of(ctl, peer);
    (void)tree;
    if (item < 0) return IM_PEER_ERR_REMOVED;
    im_calendar_view_show(ctl, day_of(ctl, item), ctl->clock);
    return IM_PEER_OK;
}

static const im_peer_pattern_ops day_ops = {
    .selection_item_select = item_select, .selection_item_add = item_add, .selection_item_remove = item_remove, .selection_item_is_selected = item_is_selected,
    .scroll_into_view = item_into_view, .grid_item_get = grid_item_get, .table_item_get_headers = table_item_get_headers,
};

static im_peer_result invoke(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_calendar_view *ctl = ctx;
    (void)tree;
    for (int i = 0; i < 3; i++)
        if (ctl->part_peers[i] == peer) return im_calendar_view_activate(ctl, (im_calendar_part)i, 0, ctl->clock) ? IM_PEER_OK : IM_PEER_ERR_DISABLED;
    const int32_t item = item_of(ctl, peer);
    if (item < 0 || ctl->peer_zoom == IM_CALENDAR_ZOOM_MONTH) return IM_PEER_ERR_REMOVED;
    const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
    const int32_t day = im_calendar_items_day(&items, item);
    return im_calendar_view_activate(ctl, IM_CALENDAR_PART_ITEM, day < ctl->least ? ctl->least : day, ctl->clock) ? IM_PEER_OK : IM_PEER_ERR_DISABLED;
}

static const im_peer_pattern_ops unit_ops = {
    .invoke = invoke, .scroll_into_view = item_into_view, .grid_item_get = grid_item_get, .table_item_get_headers = table_item_get_headers,
};
static const im_peer_pattern_ops button_ops = {.invoke = invoke};

/* ---- keeping them up to the view ---- */

/* Each of these calls can end the view, or its peers alone, in whoever hears of it. */
typedef struct sync_state {
    im_calendar_view *ctl;
    const im_calendar_view_watch *watch;
} sync_state;

static bool goes_on(const sync_state *s) { return !s->watch->ended && im_calendar_view_has_peer(s->ctl); }

static bool drop(const sync_state *s, im_peer_id *slot) {
    const im_peer_id id = *slot;
    *slot = IM_PEER_NONE;
    if (id != IM_PEER_NONE && im_peer_is_alive(s->ctl->peer_tree, id)) (void)im_peer_remove(s->ctl->peer_tree, id);
    return goes_on(s);
}

/* Make a peer where there is none, or bring the one that there is up to the view. */
static bool put_peer(const sync_state *s, im_peer_id *slot, im_peer_desc desc) {
    im_calendar_view *ctl = s->ctl;
    im_peer_tree *tree = ctl->peer_tree;
    if (*slot == IM_PEER_NONE) {
        desc.pattern_ctx = ctl;
        desc.on_removed = im_calendar_view_peer_removed;
        desc.owner_id = slot; /* written before anybody hears of it, who can move the items again */
        im_peer_id id;
        (void)im_peer_create(tree, ctl->peer_id, &desc, &id);
        return goes_on(s);
    }
    const uint32_t focused = tree->focused_peer == *slot ? IM_PEER_STATE_FOCUSED : 0u;
    (void)im_peer_set_state_flags(tree, *slot, desc.state_flags | focused);
    if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_set_bounds(tree, *slot, desc.bounds);
    if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_set_name(tree, *slot, desc.explicit_name, length(desc.explicit_name));
    return goes_on(s);
}

static bool put_parts(const sync_state *s) {
    static const char *const ids[3] = {"HeaderButton", "PreviousButton", "NextButton"};
    im_calendar_view *ctl = s->ctl;
    char header[2 * IM_CALENDAR_NAME_MAX + 8];
    for (int i = 0; i < 3; i++) {
        const im_calendar_part part = (im_calendar_part)i;
        const bool on = im_calendar_view_part_enabled(ctl, part);
        if (!i) (void)im_calendar_view_header(ctl, header, sizeof header);
        const im_peer_desc desc = {
            .role = IM_ROLE_BUTTON, .state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | (on ? IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE : 0u),
            .bounds = im_calendar_view_part_rect(ctl, part), .inventory_id = IM_CALENDAR_VIEW_INVENTORY_ID, .automation_id = ids[i], .class_name = "Button",
            .explicit_name = i ? im_calendar_names_get(ctl->names, IM_CALENDAR_WORD_PREVIOUS + i - 1) : header, .pattern_mask = IM_PAT_INVOKE, .pattern_ops = &button_ops,
        };
        if (!put_peer(s, &ctl->part_peers[i], desc)) return false;
    }
    return true;
}

static bool put_weekdays(const sync_state *s) {
    im_calendar_view *ctl = s->ctl;
    for (int i = 0; i < 7; i++) {
        if (ctl->zoom != IM_CALENDAR_ZOOM_MONTH) {
            if (!drop(s, &ctl->weekday_peers[i])) return false;
            continue;
        }
        const im_peer_desc desc = {
            .role = IM_ROLE_TEXT, .state_flags = im_calendar_view_peer_flags(ctl), .bounds = im_calendar_view_weekday_rect(ctl, i), .class_name = "TextBlock",
            .explicit_name = im_calendar_names_get(ctl->names, IM_CALENDAR_WEEKDAY + (ctl->first_weekday + i) % 7),
        };
        if (!put_peer(s, &ctl->weekday_peers[i], desc)) return false;
    }
    return true;
}

static im_rect common(im_rect a, im_rect b) {
    const im_rect r = {a.left > b.left ? a.left : b.left, a.top > b.top ? a.top : b.top, a.right < b.right ? a.right : b.right, a.bottom < b.bottom ? a.bottom : b.bottom};
    return r.right <= r.left || r.bottom <= r.top ? (im_rect){0} : r;
}

static bool put_item(const sync_state *s, int32_t place) {
    im_calendar_view *ctl = s->ctl;
    const im_calendar_zoom zoom = ctl->peer_zoom;
    const bool days = zoom == IM_CALENDAR_ZOOM_MONTH;
    const int32_t item = ctl->peer_first + place, day = day_of(ctl, item);
    char text[IM_CALENDAR_NAME_MAX], name[2 * IM_CALENDAR_NAME_MAX];
    (void)im_calendar_write(ctl->names, days ? IM_CALENDAR_SAY_DAY : zoom == IM_CALENDAR_ZOOM_YEAR ? IM_CALENDAR_SAY_MONTH : IM_CALENDAR_SAY_YEAR, day, text, sizeof text);
    const bool today = days && ctl->today_marked && ctl->today == day;
    if (today) (void)im_calendar_write_word(ctl->names, IM_CALENDAR_WORD_TODAY, text, name, sizeof name);
    const bool on = ctl->is_enabled && !(days && im_calendar_view_day_blocked(ctl, day));
    const im_peer_desc desc = {
        .role = days ? IM_ROLE_DATAITEM : IM_ROLE_BUTTON,
        .state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | (on ? IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE : 0u),
        .bounds = common(im_calendar_view_item_rect(ctl, zoom, item), im_calendar_view_viewport(ctl, zoom)), .inventory_id = IM_CALENDAR_VIEW_INVENTORY_ID,
        .class_name = days ? "CalendarViewDayItem" : "CalendarViewItem", .explicit_name = today ? name : text,
        .pattern_mask = IM_PAT_GRID_ITEM | IM_PAT_SCROLL_ITEM | IM_PAT_TABLE_ITEM | (days ? IM_PAT_SELECTION_ITEM : IM_PAT_INVOKE), .pattern_ops = days ? &day_ops : &unit_ops,
    };
    const bool made = ctl->item_peers[place] == IM_PEER_NONE;
    if (!put_peer(s, &ctl->item_peers[place], desc)) return false;
    /* A new one comes last. Where others come after it, it goes to its place. */
    if (!made || ctl->item_peers[place] == IM_PEER_NONE || place + 1 >= ctl->peer_count || ctl->item_peers[place + 1] == IM_PEER_NONE) return true;
    const im_peer_id before = place ? ctl->item_peers[place - 1] : days ? ctl->weekday_peers[6] : ctl->part_peers[2];
    (void)im_peer_move_after(ctl->peer_tree, ctl->item_peers[place], before);
    return goes_on(s);
}

/* The items in view. Those that stay in view keep their peers. */
static bool put_items(const sync_state *s) {
    im_calendar_view *ctl = s->ctl;
    int32_t first, last, count = 0;
    if (im_calendar_view_seen(ctl, ctl->zoom, &first, &last)) count = last - first + 1 < IM_CALENDAR_VIEW_PEERS ? last - first + 1 : IM_CALENDAR_VIEW_PEERS;
    else first = 0;
    im_peer_id kept[IM_CALENDAR_VIEW_PEERS] = {0}, gone[IM_CALENDAR_VIEW_PEERS] = {0};
    int32_t leaving = 0;
    for (int32_t i = 0; i < IM_CALENDAR_VIEW_PEERS; i++) {
        const int64_t to = (int64_t)ctl->peer_first + i - first;
        if (ctl->item_peers[i] == IM_PEER_NONE) continue;
        if (ctl->peer_zoom == ctl->zoom && i < ctl->peer_count && to >= 0 && to < count) kept[to] = ctl->item_peers[i];
        else gone[leaving++] = ctl->item_peers[i];
    }
    for (int32_t i = 0; i < IM_CALENDAR_VIEW_PEERS; i++) ctl->item_peers[i] = kept[i];
    ctl->peer_zoom = ctl->zoom;
    ctl->peer_first = first;
    ctl->peer_count = count;
    for (int32_t i = 0; i < leaving; i++) if (!drop(s, &gone[i])) return false;
    return true;
}

static bool put_focus(const sync_state *s) {
    im_calendar_view *ctl = s->ctl;
    im_peer_tree *tree = ctl->peer_tree;
    im_peer_id to = IM_PEER_NONE;
    if (ctl->has_focus && ctl->focus != IM_CALENDAR_PART_ITEM) to = ctl->part_peers[ctl->focus];
    else if (ctl->has_focus) {
        const im_calendar_items items = im_calendar_view_items(ctl, ctl->zoom);
        to = peer_of(ctl, im_calendar_items_find(&items, ctl->shown));
    }
    if (to == IM_PEER_NONE) {
        const im_peer_id now = tree->focused_peer;
        bool ours = item_of(ctl, now) >= 0;
        for (int i = 0; i < 3 && now != IM_PEER_NONE; i++) ours = ours || ctl->part_peers[i] == now;
        if (ctl->has_focus || !ours) return true;
    }
    (void)im_peer_set_focus(tree, to);
    return goes_on(s);
}

bool im_calendar_view_sync(im_calendar_view *ctl) {
    if (!im_calendar_view_has_peer(ctl)) return true;
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    const sync_state s = {ctl, &watch};
    (void)im_peer_set_state_flags(ctl->peer_tree, ctl->peer_id, im_calendar_view_peer_flags(ctl));
    if (goes_on(&s)) (void)im_peer_set_bounds(ctl->peer_tree, ctl->peer_id, ctl->bounds);
    bool on = goes_on(&s) && put_parts(&s);
    /* While the days move, the items wait: a screen reader has no use for sixty places a hundred times a second. */
    const im_scroller *moving = watch.ended ? NULL : &ctl->panels[ctl->zoom].scroller;
    const bool still = moving && !moving->dragging && moving->axis[IM_SCROLLER_Y].motion == IM_SCROLLER_REST;
    if (on && (still || ctl->peer_zoom != ctl->zoom)) {
        /* The names of the columns come before the items: what goes, goes first. */
        on = put_items(&s) && put_weekdays(&s);
        for (int32_t i = 0; on && i < ctl->peer_count; i++) on = put_item(&s, i);
        if (on) (void)put_focus(&s);
    }
    return im_calendar_view_watch_end(ctl, &watch);
}

/* ---- saying what has happened ---- */

static bool notify(im_calendar_view *ctl, im_peer_notification_kind kind, const char *text, const char *activity) {
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    (void)im_peer_raise_notification(ctl->peer_tree, ctl->peer_id, kind, IM_NOTIFY_MOST_RECENT, text, length(text), activity);
    return im_calendar_view_watch_end(ctl, &watch);
}

/* OnVisibleIndicesUpdated: the page that an arrow went to. The activity id is WinUI's, with its spelling. */
bool im_calendar_view_say_page(im_calendar_view *ctl) {
    const bool turned = ctl->turned;
    ctl->turned = false;
    if (!turned || !im_calendar_view_has_peer(ctl)) return true;
    char text[2 * IM_CALENDAR_NAME_MAX + 8];
    (void)im_calendar_view_header(ctl, text, sizeof text);
    return notify(ctl, IM_NOTIFY_ACTION_COMPLETED, text, "CalenderViewNavigationButtonCompleted");
}

static bool raise(im_calendar_view *ctl, im_peer_event_kind kind, im_peer_id peer) {
    if (peer == IM_PEER_NONE || peer == ctl->peer_acting) return true;
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    (void)im_peer_raise_event(ctl->peer_tree, &(im_peer_event){.kind = kind, .peer = peer, .related_peer = peer == ctl->peer_id ? IM_PEER_NONE : ctl->peer_id});
    return im_calendar_view_watch_end(ctl, &watch) && im_calendar_view_has_peer(ctl);
}

/* RaiseSelectionEvents, and for a range its number of days. */
bool im_calendar_view_say_chosen(im_calendar_view *ctl, const im_calendar_event *event) {
    if (!im_calendar_view_has_peer(ctl)) return true;
    im_calendar_view_watch watch;
    im_calendar_view_watch_begin(ctl, &watch);
    const int64_t added = im_calendar_runs_days(event->added, event->added_count), removed = im_calendar_runs_days(event->removed, event->removed_count);
    const int64_t days = im_calendar_view_chosen_days(ctl);
    bool on = true;
    if (ctl->peer_zoom == IM_CALENDAR_ZOOM_MONTH) {
        const bool one = added == 1 && days == 1;
        if (!one && added + removed > SAY_EACH) on = raise(ctl, IM_PEER_EVENT_SELECTION_INVALIDATED, ctl->peer_id);
        else {
            /* The peers of the days, before anybody hears of them: a listener can change the view and its lists. */
            im_peer_id came[SAY_EACH], went[SAY_EACH];
            int came_count = 0, went_count = 0;
            for (int32_t i = 0; i < ctl->peer_count; i++) {
                const int32_t day = day_of(ctl, ctl->peer_first + i);
                if (came_count < SAY_EACH && im_calendar_runs_find(event->added, event->added_count, day, day)) came[came_count++] = ctl->item_peers[i];
                if (went_count < SAY_EACH && im_calendar_runs_find(event->removed, event->removed_count, day, day)) went[went_count++] = ctl->item_peers[i];
            }
            for (int i = 0; i < came_count && on; i++) on = raise(ctl, one ? IM_PEER_EVENT_SELECTION_ITEM_SELECTED : IM_PEER_EVENT_SELECTION_ITEM_ADDED, came[i]);
            for (int i = 0; i < went_count && on && (!one || removed == 1); i++) on = raise(ctl, IM_PEER_EVENT_SELECTION_ITEM_REMOVED, went[i]);
        }
    }
    if (on && ctl->selection == IM_CALENDAR_SELECT_RANGE && !ctl->range_open && days > 0) {
        char number[64], text[2 * IM_CALENDAR_NAME_MAX];
        (void)im_calendar_write_number(ctl->names, (int32_t)days, number, sizeof number);
        (void)im_calendar_write_word(ctl->names, IM_CALENDAR_WORD_DAYS, number, text, sizeof text);
        (void)notify(ctl, IM_NOTIFY_OTHER, text, "CalendarViewRange");
    }
    return im_calendar_view_watch_end(ctl, &watch);
}

bool im_calendar_view_say_blocked(im_calendar_view *ctl, int32_t day) {
    if (!im_calendar_view_has_peer(ctl)) return true;
    char date[4 * IM_CALENDAR_NAME_MAX], text[5 * IM_CALENDAR_NAME_MAX];
    (void)say_date(ctl, day, date, sizeof date);
    (void)im_calendar_write_word(ctl->names, IM_CALENDAR_WORD_BLOCKED, date, text, sizeof text);
    return notify(ctl, IM_NOTIFY_ACTION_ABORTED, text, "CalendarViewBlocked");
}
