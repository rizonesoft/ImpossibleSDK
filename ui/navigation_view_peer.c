/* Impossible UI: what a screen reader hears of a navigation view: WinUI's tree of its buttons, lists and entries. Portable.
   Ported from pinned microsoft-ui-xaml (MIT): controls/dev/NavigationView/NavigationViewAutomationPeer.cpp and NavigationViewItemAutomationPeer.cpp,
   and held against the trees that WinUI told in reference/nav_trace.json. */
#include "navigation_view_internal.h"

static size_t length(const char *text) {
    size_t n = 0;
    while (text && text[n]) n++;
    return n;
}

static bool empty(im_rect r) { return r.right <= r.left || r.bottom <= r.top; }

static im_rect common(im_rect a, im_rect b) {
    const im_rect r = {a.left > b.left ? a.left : b.left, a.top > b.top ? a.top : b.top, a.right < b.right ? a.right : b.right, a.bottom < b.bottom ? a.bottom : b.bottom};
    return empty(r) ? (im_rect){0} : r;
}

bool im_nav_has_peer(const im_navigation_view *ctl) { return ctl->peer_tree && ctl->peer_id != IM_PEER_NONE && im_peer_is_alive(ctl->peer_tree, ctl->peer_id); }

bool im_nav_scrolls(const im_navigation_view *ctl) {
    for (int l = 0; l < IM_NAV_LISTS; l++) {
        const im_scroller *is = &ctl->lists[l].scroll.view.scroller;
        if (is->dragging || is->axis[IM_SCROLLER_Y].motion != IM_SCROLLER_REST) return true;
    }
    return false;
}

const char *im_nav_word(const im_navigation_view *ctl, im_nav_word_id word) {
    static const char *const english[IM_NAV_WORDS] = {"Settings", "Back", "Open Navigation", "Close Navigation", "Click to search", "More"};
    return ctl->words[word] ? ctl->words[word] : english[word];
}

/* The peer has gone, by whoever's doing. */
static void removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_navigation_view *ctl = ctx;
    if (!ctl || ctl->peer_tree != tree) return;
    for (int i = 0; i < IM_NAV_PART_PAGE; i++) if (ctl->part_peers[i] == peer) ctl->part_peers[i] = IM_PEER_NONE;
    for (int i = 0; i < IM_NAV_LISTS; i++) if (ctl->list_peers[i] == peer) ctl->list_peers[i] = IM_PEER_NONE;
    if (ctl->pane_peer == peer) ctl->pane_peer = IM_PEER_NONE;
    if (ctl->title_peer == peer) ctl->title_peer = IM_PEER_NONE;
    for (int32_t i = 0; i < ctl->count; i++) if (ctl->items[i].peer == peer) ctl->items[i].peer = IM_PEER_NONE;
    if (ctl->peer_id != peer) return;
    ctl->peer_tree = NULL;
    ctl->peer_id = IM_PEER_NONE;
}

static void forget(im_navigation_view *ctl) {
    ctl->peer_tree = NULL;
    ctl->peer_id = ctl->pane_peer = ctl->title_peer = ctl->acting = IM_PEER_NONE;
    for (int i = 0; i < IM_NAV_PART_PAGE; i++) ctl->part_peers[i] = IM_PEER_NONE;
    for (int i = 0; i < IM_NAV_LISTS; i++) ctl->list_peers[i] = IM_PEER_NONE;
    for (int32_t i = 0; i < ctl->count; i++) ctl->items[i].peer = IM_PEER_NONE;
}

void im_nav_leave_peers(im_navigation_view *ctl) {
    im_peer_tree *tree = ctl->peer_tree;
    const im_peer_id id = ctl->peer_id;
    forget(ctl);
    /* The last thing: who hears of it may end the view. */
    if (tree && id != IM_PEER_NONE && im_peer_is_alive(tree, id)) (void)im_peer_remove(tree, id);
}

bool im_nav_forget_peers(im_navigation_view *ctl, im_nav_item *was, int32_t were) {
    im_peer_tree *tree = ctl->peer_tree;
    if (!tree) return true;
    im_nav_watch w;
    im_nav_watch_begin(ctl, &w);
    for (int32_t i = 0; i < were && !w.ended && ctl->peer_tree == tree; i++) if (was[i].peer != IM_PEER_NONE && im_peer_is_alive(tree, was[i].peer)) (void)im_peer_remove(tree, was[i].peer);
    return im_nav_lives(ctl, &w);
}

/* ---- what the peers answer ---- */

static int32_t item_of(const im_navigation_view *ctl, im_peer_id peer) {
    for (int32_t i = 0; peer != IM_PEER_NONE && i < ctl->count; i++) if (ctl->items[i].peer == peer) return i;
    return -1;
}

static im_peer_result selection_get_items(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_id *ids, uint32_t cap, uint32_t *count) {
    const im_navigation_view *ctl = ctx;
    (void)tree;
    (void)peer;
    const im_peer_id is = ctl->chosen >= 0 ? ctl->items[ctl->chosen].peer : IM_PEER_NONE;
    *count = is != IM_PEER_NONE;
    if (is != IM_PEER_NONE && ids && cap) ids[0] = is;
    return IM_PEER_OK;
}

static im_peer_result selection_get(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_selection_info *out) {
    *out = (im_peer_selection_info){0};
    return selection_get_items(tree, peer, ctx, NULL, 0, &out->selected_count);
}

static const im_peer_pattern_ops view_ops = {.selection_get = selection_get, .selection_get_items = selection_get_items};

/* What a peer asks for. The tree itself says what has become of the peer that was asked, so the view leaves that out. */
typedef enum item_wish { WISH_SELECT, WISH_LET_GO, WISH_EXPAND, WISH_COLLAPSE, WISH_SEE } item_wish;

static im_peer_result wish(im_navigation_view *ctl, im_peer_id peer, item_wish what) {
    const int32_t i = item_of(ctl, peer);
    if (i < 0) return IM_PEER_ERR_REMOVED;
    const uint32_t id = ctl->items[i].id;
    im_nav_watch w;
    im_nav_watch_begin(ctl, &w);
    bool did = true;
    ctl->acting = peer;
    ctl->acting_expands = what == WISH_EXPAND || what == WISH_COLLAPSE;
    switch (what) {
    case WISH_SELECT: did = im_navigation_view_activate(ctl, IM_NAV_PART_ITEM, id, ctl->clock); break;
    case WISH_LET_GO: did = ctl->chosen != i || im_navigation_view_choose(ctl, 0, ctl->clock); break;
    case WISH_EXPAND:
    case WISH_COLLAPSE: did = ctl->is_enabled && !ctl->items[i].disabled && im_navigation_view_expand(ctl, id, what == WISH_EXPAND, ctl->clock); break;
    default: (void)im_nav_bring(ctl, i, ctl->clock); break;
    }
    if (!im_nav_lives(ctl, &w)) return IM_PEER_ERR_REMOVED;
    ctl->acting = IM_PEER_NONE;
    return did ? IM_PEER_OK : IM_PEER_ERR_DISABLED;
}

static im_peer_result item_select(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) { (void)tree; return wish(ctx, peer, WISH_SELECT); }
static im_peer_result item_remove(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) { (void)tree; return wish(ctx, peer, WISH_LET_GO); }
static im_peer_result item_expand(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) { (void)tree; return wish(ctx, peer, WISH_EXPAND); }
static im_peer_result item_collapse(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) { (void)tree; return wish(ctx, peer, WISH_COLLAPSE); }
static im_peer_result item_into_view(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) { (void)tree; return wish(ctx, peer, WISH_SEE); }

/* NavigationViewItemAutomationPeer::AddToSelection: of one that is chosen nothing comes. */
static im_peer_result item_add(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    const im_navigation_view *ctl = ctx;
    const int32_t i = item_of(ctl, peer);
    return i >= 0 && i == ctl->chosen ? IM_PEER_OK : item_select(tree, peer, ctx);
}

static im_peer_result item_is_selected(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, bool *out, im_peer_id *container) {
    const im_navigation_view *ctl = ctx;
    const int32_t i = item_of(ctl, peer);
    (void)tree;
    if (i < 0) return IM_PEER_ERR_REMOVED;
    *out = i == ctl->chosen;
    *container = ctl->peer_id;
    return IM_PEER_OK;
}

static im_peer_result item_get_expand_state(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_expand_state *out) {
    const im_navigation_view *ctl = ctx;
    const int32_t i = item_of(ctl, peer);
    (void)tree;
    if (i < 0) return IM_PEER_ERR_REMOVED;
    *out = !im_nav_parent(ctl, i) ? IM_EXPAND_LEAF_NODE : ctl->items[i].expanded ? IM_EXPAND_EXPANDED : IM_EXPAND_COLLAPSED;
    return IM_PEER_OK;
}

static const im_peer_pattern_ops item_ops = {
    .selection_item_select = item_select, .selection_item_add = item_add, .selection_item_remove = item_remove, .selection_item_is_selected = item_is_selected,
    .expand = item_expand, .collapse = item_collapse, .get_expand_state = item_get_expand_state, .scroll_into_view = item_into_view,
};

static im_peer_result invoke(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_navigation_view *ctl = ctx;
    (void)tree;
    for (int i = 0; i < IM_NAV_PART_SEARCH; i++)
        if (peer != IM_PEER_NONE && ctl->part_peers[i] == peer) return im_navigation_view_activate(ctl, (im_nav_part)i, 0, ctl->clock) ? IM_PEER_OK : IM_PEER_ERR_DISABLED;
    return IM_PEER_ERR_REMOVED;
}

static const im_peer_pattern_ops button_ops = {.invoke = invoke};

/* ---- keeping them up to the view ---- */

/* Each of these calls can end the view, or its peers alone, in whoever hears of it. */
typedef struct sync_state {
    im_navigation_view *ctl;
    const im_nav_watch *watch;
    uint32_t turn; /* a listener that changed the entries has brought the peers up to them by itself */
    const im_nav_item *items;
} sync_state;

static bool goes_on(const sync_state *s) { return !s->watch->ended && im_nav_has_peer(s->ctl) && s->ctl->items == s->items && s->ctl->turn == s->turn; }

static bool drop(const sync_state *s, im_peer_id *slot) {
    const im_peer_id id = *slot;
    *slot = IM_PEER_NONE;
    if (id != IM_PEER_NONE && im_peer_is_alive(s->ctl->peer_tree, id)) (void)im_peer_remove(s->ctl->peer_tree, id);
    return goes_on(s);
}

/* Make a peer where there is none, or bring the one that there is up to the view, after the one that stands before it. */
static bool put_peer(const sync_state *s, im_peer_id *slot, im_peer_id parent, im_peer_id before, im_peer_desc desc) {
    im_navigation_view *ctl = s->ctl;
    im_peer_tree *tree = ctl->peer_tree;
    desc.inventory_id = IM_NAVIGATION_VIEW_INVENTORY_ID;
    desc.pattern_ctx = ctl;
    desc.on_removed = removed;
    im_peer_info is;
    if (*slot != IM_PEER_NONE && (im_peer_get_info(tree, *slot, &is) != IM_PEER_OK || is.role != desc.role || is.parent != parent) && !drop(s, slot)) return false;
    if (*slot == IM_PEER_NONE) {
        desc.owner_id = slot; /* written before anybody hears of it */
        im_peer_id id;
        (void)im_peer_create(tree, parent, &desc, &id);
    } else {
        const uint32_t focused = tree->focused_peer == *slot ? IM_PEER_STATE_FOCUSED : 0u;
        (void)im_peer_set_state_flags(tree, *slot, desc.state_flags | focused);
        if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_set_bounds(tree, *slot, desc.bounds);
        if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_set_name(tree, *slot, desc.explicit_name, length(desc.explicit_name));
        if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_set_automation_id(tree, *slot, desc.automation_id, length(desc.automation_id));
        if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_set_patterns(tree, *slot, desc.pattern_mask, desc.pattern_ops, ctl);
        if (goes_on(s) && *slot != IM_PEER_NONE && desc.level) (void)im_peer_set_position_and_level(tree, *slot, desc.position_in_set, desc.size_of_set, desc.level);
    }
    if (goes_on(s) && *slot != IM_PEER_NONE) (void)im_peer_move_after(tree, *slot, before);
    return goes_on(s);
}

static uint32_t flags(bool on, bool focusable) {
    return IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | (on ? IM_PEER_STATE_ENABLED | (focusable ? IM_PEER_STATE_KEYBOARD_FOCUSABLE : 0u) : 0u);
}

static bool put_button(const sync_state *s, im_nav_part part, im_peer_id parent, im_peer_id *before, const char *automation_id, im_nav_word_id word) {
    im_navigation_view *ctl = s->ctl;
    const im_rect *rects[] = {[IM_NAV_PART_BACK] = &ctl->parts.back, [IM_NAV_PART_TOGGLE] = &ctl->parts.toggle, [IM_NAV_PART_SEARCH_BUTTON] = &ctl->parts.search_button, [IM_NAV_PART_OVERFLOW] = &ctl->parts.overflow};
    if (empty(*rects[part])) return drop(s, &ctl->part_peers[part]);
    const im_peer_desc desc = {.role = IM_ROLE_BUTTON, .state_flags = flags(ctl->is_enabled && im_nav_part_on(ctl, part), true), .bounds = im_nav_shown(ctl, *rects[part]), .automation_id = automation_id,
                               .class_name = "Button", .explicit_name = im_nav_word(ctl, word), .pattern_mask = IM_PAT_INVOKE, .pattern_ops = &button_ops};
    if (!put_peer(s, &ctl->part_peers[part], parent, *before, desc)) return false;
    if (ctl->part_peers[part] != IM_PEER_NONE) *before = ctl->part_peers[part];
    if (part == IM_NAV_PART_TOGGLE && ctl->part_peers[part] != IM_PEER_NONE) (void)im_peer_set_landmark(ctl->peer_tree, ctl->part_peers[part], IM_LANDMARK_NAVIGATION, NULL, 0);
    return goes_on(s);
}

/* Which of how many an entry is: those beside it that are shown, from one header to the next (NavigationViewItemAutomationPeer::GetPositionOrSetCountInLeftNavHelper). */
static void count_beside(const im_navigation_view *ctl, int32_t i, int32_t *at, int32_t *of) {
    const im_nav_item *it = &ctl->items[i];
    int32_t n = 0, mine = 0;
    for (int32_t k = it->parent < 0 ? 0 : it->parent + 1, end = it->parent < 0 ? ctl->count : ctl->items[it->parent].end; k < end; k = ctl->items[k].end) {
        const im_nav_item *one = &ctl->items[k];
        if (it->parent < 0 && one->footer != it->footer) continue;
        if (one->kind == IM_NAV_HEADER) {
            if (k > i) break;
            n = 0;
        } else if (one->kind == IM_NAV_ITEM && one->shut == it->shut && (k < ctl->count - 1 || ctl->settings)) {
            n++;
            if (k == i) mine = n;
        }
    }
    *at = mine;
    *of = n;
}

static bool wanted(const im_navigation_view *ctl, int list, int32_t i, int32_t row, int32_t first, int32_t last) {
    if (row >= first && row <= last) return true;
    /* Out of view: only what has the focus or is chosen, and what those stand in. An entry above that others in view stand in is needed for them. */
    if (list != IM_NAV_FLYOUT && ctl->items[i].kind != IM_NAV_ITEM) return false;
    const int32_t in_view = row < first && first < ctl->lists[list].count ? ctl->lists[list].rows[first] : -1;
    const int32_t of[] = {ctl->has_focus && ctl->focus == IM_NAV_PART_ITEM ? ctl->focus_item : -1, ctl->chosen, in_view};
    for (int k = 0; k < 3; k++) if (of[k] >= 0 && (of[k] == i || im_nav_inside(ctl, of[k], i))) return true;
    return false;
}

/* One entry, under the one that it is inside of when that is in the same list. */
static bool put_item(const sync_state *s, int list, int32_t row, im_peer_id *last_at) {
    im_navigation_view *ctl = s->ctl;
    const int32_t i = ctl->lists[list].rows[row];
    im_nav_item *it = &ctl->items[i];
    const int32_t above = it->parent;
    const im_nav_item_parts at = im_nav_row_parts(ctl, list, row);
    int in = -1;
    const bool within = above >= 0 && im_nav_where(ctl, above, &in, NULL) && in == list && ctl->items[above].peer != IM_PEER_NONE;
    const im_peer_id parent = within ? ctl->items[above].peer : ctl->list_peers[list];
    im_peer_id before = IM_PEER_NONE;
    /* The last one before it with the same parent: the siblings before it are there already. */
    if (within) {
        for (int32_t k = above + 1; k < i; k = ctl->items[k].end) if (ctl->items[k].peer != IM_PEER_NONE) before = ctl->items[k].peer;
        if (before == IM_PEER_NONE && ctl->items[above].badge && ctl->items[above].badge->tree == ctl->peer_tree) before = ctl->items[above].badge->peer;
    } else before = *last_at;
    im_rect seen = common(at.row, ctl->lists[list].place);
    const bool off = empty(seen);
    const im_rect bounds = im_nav_shown(ctl, off ? at.row : seen);
    im_peer_desc desc = {.role = IM_ROLE_TEXT, .state_flags = flags(ctl->is_enabled, false) | (off ? IM_PEER_STATE_OFFSCREEN : 0u), .bounds = bounds, .automation_id = "HeaderText", .class_name = "TextBlock", .explicit_name = it->text};
    if (it->kind == IM_NAV_ITEM) {
        desc.role = im_nav_top(ctl) && list != IM_NAV_FLYOUT ? IM_ROLE_TABITEM : IM_ROLE_LISTITEM;
        desc.state_flags = flags(ctl->is_enabled && !it->disabled, true) | (off ? IM_PEER_STATE_OFFSCREEN : 0u) | (i == ctl->chosen ? IM_PEER_STATE_SELECTED : 0u) | (it->expanded && im_nav_parent(ctl, i) ? IM_PEER_STATE_EXPANDED : 0u);
        desc.automation_id = it->automation_id ? it->automation_id : it->id == IM_NAV_SETTINGS ? "SettingsItem" : NULL;
        desc.class_name = "Microsoft.UI.Xaml.Controls.NavigationViewItem";
        desc.pattern_mask = IM_PAT_SELECTION_ITEM | IM_PAT_SCROLL_ITEM | (im_nav_parent(ctl, i) ? IM_PAT_EXPAND_COLLAPSE : 0u);
        desc.pattern_ops = &item_ops;
        desc.level = it->depth + 1;
        count_beside(ctl, i, &desc.position_in_set, &desc.size_of_set);
    }
    if (!put_peer(s, &it->peer, parent, before, desc)) return false;
    if (it->peer == IM_PEER_NONE) return true; /* no memory: the rest is told all the same */
    if (!within) *last_at = it->peer;
    if (it->badge && !empty(at.badge)) {
        im_peer_id id;
        (void)im_info_badge_create_peer(it->badge, ctl->peer_tree, it->peer, &id);
    }
    return goes_on(s);
}

static im_peer_id pane_of(const im_navigation_view *ctl, int list) {
    const im_scroll_view *view = &ctl->lists[list].scroll.view;
    return view->peer_id != IM_PEER_NONE && im_peer_is_alive(ctl->peer_tree, view->peer_id) ? view->peer_id : IM_PEER_NONE;
}

/* The viewport of a list, which tells of its scrolling by itself. */
static bool put_pane(const sync_state *s, int list, im_peer_id parent, im_peer_id before, const char *automation_id, const char *name) {
    im_navigation_view *ctl = s->ctl;
    im_peer_tree *tree = ctl->peer_tree;
    im_peer_id id = pane_of(ctl, list);
    im_peer_info is;
    if (id != IM_PEER_NONE && im_peer_get_info(tree, id, &is) == IM_PEER_OK && is.parent != parent) {
        (void)im_peer_remove(tree, id);
        if (!goes_on(s)) return false;
        id = IM_PEER_NONE;
    }
    if (id == IM_PEER_NONE && (im_scroll_pane_create_peer(&ctl->lists[list].scroll, tree, parent, &id) != IM_PEER_OK || !goes_on(s))) return goes_on(s);
    (void)im_peer_set_automation_id(tree, id, automation_id, length(automation_id));
    if (goes_on(s) && im_peer_is_alive(tree, id)) (void)im_peer_set_name(tree, id, name, length(name));
    if (goes_on(s) && im_peer_is_alive(tree, id)) (void)im_peer_move_after(tree, id, before);
    return goes_on(s);
}

/* The lists with their entries in view. Those that stay in view keep their peers. */
static bool put_lists(const sync_state *s, im_peer_id after[2]) {
    static const char *const panes[IM_NAV_LISTS] = {"MenuItemsScrollViewer", "FooterItemsScrollViewer", NULL};
    static const char *const hosts[2][IM_NAV_LISTS] = {{"MenuItemsHost", "FooterMenuItemsHost", NULL}, {"TopNavMenuItemsHost", "TopFooterMenuItemsHost", NULL}};
    im_navigation_view *ctl = s->ctl;
    const bool top = im_nav_top(ctl);
    int32_t first[IM_NAV_LISTS], last[IM_NAV_LISTS];
    for (int l = 0; l < IM_NAV_LISTS; l++) if (!im_nav_rows_seen(ctl, l, &first[l], &last[l])) first[l] = 0, last[l] = -1;
    /* What goes, goes first. What stands in one that goes, goes with it. */
    for (int32_t i = 0; i < ctl->count; i++) {
        int l;
        int32_t row;
        if (ctl->items[i].peer == IM_PEER_NONE) continue;
        const bool there = im_nav_where(ctl, i, &l, &row) && last[l] >= first[l] && wanted(ctl, l, i, row, first[l], last[l]) && (ctl->items[i].kind != IM_NAV_HEADER || l == IM_NAV_FLYOUT || !im_nav_narrow(ctl));
        if (!there && !drop(s, &ctl->items[i].peer)) return false;
    }
    for (int l = 0; l < IM_NAV_LISTS; l++) {
        const bool flyout = l == IM_NAV_FLYOUT, row = top && !flyout;
        const im_peer_id outer = top || flyout ? ctl->peer_id : ctl->pane_peer;
        const bool there = last[l] >= first[l] && outer != IM_PEER_NONE;
        im_peer_id *before = &after[!top && !flyout];
        if (!there || row) {
            const im_peer_id pane = pane_of(ctl, l);
            if (pane != IM_PEER_NONE) (void)im_peer_remove(ctl->peer_tree, pane);
            if (!goes_on(s) || (!there && !drop(s, &ctl->list_peers[l]))) return false;
        }
        if (there) {
            if (!row && !put_pane(s, l, outer, *before, panes[l], !flyout ? NULL : ctl->flyout >= 0 ? ctl->items[ctl->flyout].text : im_nav_word(ctl, IM_NAV_WORD_MORE))) return false;
            const im_peer_id pane = row ? IM_PEER_NONE : pane_of(ctl, l), parent = row ? outer : pane;
            if (parent == IM_PEER_NONE) continue; /* no memory */
            const im_peer_desc desc = {.role = IM_ROLE_GROUP, .state_flags = flags(ctl->is_enabled, false), .bounds = im_nav_shown(ctl, ctl->lists[l].place), .automation_id = hosts[top][l]};
            if (!put_peer(s, &ctl->list_peers[l], parent, row ? *before : IM_PEER_NONE, desc)) return false;
            if (ctl->list_peers[l] == IM_PEER_NONE) continue;
            *before = row ? ctl->list_peers[l] : pane;
            if (row) (void)im_peer_set_landmark(ctl->peer_tree, ctl->list_peers[l], IM_LANDMARK_NAVIGATION, NULL, 0);
            im_peer_id last_at = IM_PEER_NONE;
            for (int32_t r = 0; goes_on(s) && r < ctl->lists[l].count; r++) {
                const int32_t i = ctl->lists[l].rows[r];
                const im_nav_kind kind = ctl->items[i].kind;
                if (kind == IM_NAV_SEPARATOR || (kind == IM_NAV_HEADER && !flyout && im_nav_narrow(ctl)) || !wanted(ctl, l, i, r, first[l], last[l])) continue;
                if (!put_item(s, l, r, &last_at)) return false;
            }
            if (!goes_on(s)) return false;
        }
        if (top && l == IM_NAV_MENU && !put_button(s, IM_NAV_PART_OVERFLOW, ctl->peer_id, before, "TopNavOverflowButton", IM_NAV_WORD_MORE)) return false;
    }
    return true;
}

static bool put_focus(const sync_state *s) {
    im_navigation_view *ctl = s->ctl;
    im_peer_tree *tree = ctl->peer_tree;
    const im_peer_id now = tree->focused_peer;
    im_peer_id to = IM_PEER_NONE;
    if (ctl->has_focus) to = ctl->focus == IM_NAV_PART_ITEM ? (ctl->focus_item >= 0 ? ctl->items[ctl->focus_item].peer : IM_PEER_NONE) : ctl->focus > IM_NAV_PART_NONE && ctl->focus < IM_NAV_PART_SEARCH ? ctl->part_peers[ctl->focus] : IM_PEER_NONE;
    if (to == now) return true;
    if (to == IM_PEER_NONE) {
        /* What the program has in the view tells of its own focus. */
        bool ours = item_of(ctl, now) >= 0;
        for (int i = 0; i < IM_NAV_PART_SEARCH && now != IM_PEER_NONE; i++) ours = ours || ctl->part_peers[i] == now;
        if (!ours) return true;
    }
    (void)im_peer_set_focus(tree, to);
    return goes_on(s);
}

bool im_nav_sync(im_navigation_view *ctl) {
    if (!im_nav_has_peer(ctl) || !ctl->laid_out) return true;
    im_nav_watch watch;
    im_nav_watch_begin(ctl, &watch);
    const sync_state s = {ctl, &watch, ctl->turn, ctl->items};
    const bool left = !im_nav_top(ctl) && im_nav_pane_seen(ctl);
    im_peer_id after[2] = {IM_PEER_NONE, IM_PEER_NONE}; /* the last peer of the view, and of its pane */
    (void)im_peer_set_state_flags(ctl->peer_tree, ctl->peer_id, flags(ctl->is_enabled, false));
    if (goes_on(&s)) (void)im_peer_set_bounds(ctl->peer_tree, ctl->peer_id, ctl->bounds);
    bool on = goes_on(&s) && put_button(&s, IM_NAV_PART_BACK, ctl->peer_id, &after[0], "NavigationViewBackButton", IM_NAV_WORD_BACK) &&
              put_button(&s, IM_NAV_PART_TOGGLE, ctl->peer_id, &after[0], "TogglePaneButton", ctl->open ? IM_NAV_WORD_CLOSE : IM_NAV_WORD_OPEN);
    if (on && !empty(ctl->parts.title) && ctl->open && ctl->part_peers[IM_NAV_PART_TOGGLE] != IM_PEER_NONE) {
        const im_peer_desc desc = {.role = IM_ROLE_TEXT, .state_flags = flags(ctl->is_enabled, false), .bounds = im_nav_shown(ctl, ctl->parts.title), .automation_id = "PaneTitleTextBlock", .class_name = "TextBlock", .explicit_name = ctl->title};
        on = put_peer(&s, &ctl->title_peer, ctl->part_peers[IM_NAV_PART_TOGGLE], IM_PEER_NONE, desc);
    } else if (on) on = drop(&s, &ctl->title_peer);
    if (on && left) {
        const im_rect pane = {0, 0, im_nav_open_width(ctl), ctl->bounds.bottom - ctl->bounds.top};
        const im_rect is = {0, 0, ctl->open ? pane.right : ctl->compact_length, pane.bottom};
        const im_peer_desc desc = {.role = IM_ROLE_WINDOW, .state_flags = flags(ctl->is_enabled, false), .bounds = im_nav_shown(ctl, is), .automation_id = "PaneRoot", .class_name = "SplitViewPane"};
        on = put_peer(&s, &ctl->pane_peer, ctl->peer_id, after[0], desc);
        if (on && ctl->pane_peer != IM_PEER_NONE) {
            after[0] = ctl->pane_peer;
            on = put_button(&s, IM_NAV_PART_SEARCH_BUTTON, ctl->pane_peer, &after[1], "PaneAutoSuggestButton", IM_NAV_WORD_SEARCH);
        }
    } else if (on) on = drop(&s, &ctl->pane_peer);
    if (on && !im_nav_top(ctl)) on = drop(&s, &ctl->part_peers[IM_NAV_PART_OVERFLOW]);
    /* While a list moves its entries wait: a screen reader has no use for twenty places a hundred times a second. */
    if (on && !im_nav_scrolls(ctl)) on = put_lists(&s, after);
    if (on) (void)put_focus(&s);
    return im_nav_lives(ctl, &watch);
}

/* ---- saying what has happened ---- */

/* RaiseSelectionChangedEvent: only of the one that is chosen now. */
bool im_nav_say_chosen(im_navigation_view *ctl, uint32_t id, uint32_t before) {
    (void)before;
    if (!im_nav_has_peer(ctl)) return true;
    im_nav_watch w;
    if (!ctl->stale && !im_nav_sync(ctl)) return false;
    const int32_t i = id ? im_nav_find(ctl, id) : -1;
    if (i < 0 || !im_nav_has_peer(ctl) || ctl->items[i].peer == IM_PEER_NONE || (ctl->items[i].peer == ctl->acting && !ctl->acting_expands)) return true;
    im_nav_watch_begin(ctl, &w);
    (void)im_peer_raise_event(ctl->peer_tree, &(im_peer_event){.kind = IM_PEER_EVENT_SELECTION_ITEM_SELECTED, .peer = ctl->items[i].peer, .related_peer = ctl->peer_id});
    return im_nav_lives(ctl, &w);
}

bool im_nav_say_expanded(im_navigation_view *ctl, uint32_t id, bool expanded) {
    const int32_t i = im_nav_find(ctl, id);
    if (i < 0 || !im_nav_has_peer(ctl) || ctl->items[i].peer == IM_PEER_NONE || (ctl->items[i].peer == ctl->acting && ctl->acting_expands)) return true;
    im_nav_watch w;
    im_nav_watch_begin(ctl, &w);
    (void)im_peer_raise_event(ctl->peer_tree, &(im_peer_event){.kind = IM_PEER_EVENT_PROPERTY_CHANGED, .peer = ctl->items[i].peer, .property = IM_PEER_PROP_EXPAND_STATE,
                                                               .old_int = expanded ? IM_EXPAND_COLLAPSED : IM_EXPAND_EXPANDED, .new_int = expanded ? IM_EXPAND_EXPANDED : IM_EXPAND_COLLAPSED});
    return im_nav_lives(ctl, &w);
}

/* ---- the peer itself ---- */

im_peer_result im_navigation_view_create_peer(im_navigation_view *ctl, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!ctl || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    if (im_nav_has_peer(ctl) && ctl->peer_tree == tree) {
        *out_id = ctl->peer_id;
        return IM_PEER_OK;
    }
    const im_peer_desc desc = {
        .role = IM_ROLE_CUSTOM, .state_flags = flags(ctl->is_enabled, false), .bounds = ctl->bounds, .inventory_id = IM_NAVIGATION_VIEW_INVENTORY_ID, /* WinUI's has no class name */
        .pattern_mask = IM_PAT_SELECTION, .pattern_ops = &view_ops, .pattern_ctx = ctl, .on_removed = removed,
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

bool im_navigation_view_focus_peer(im_navigation_view *ctl, im_peer_id peer, uint32_t now_ms) {
    if (!ctl || peer == IM_PEER_NONE) return false;
    for (int i = IM_NAV_PART_NONE + 1; i < IM_NAV_PART_SEARCH; i++)
        if (ctl->part_peers[i] == peer) return im_navigation_view_focus(ctl, (im_nav_part)i, 0, false, now_ms);
    const int32_t i = item_of(ctl, peer);
    return i >= 0 && im_navigation_view_focus(ctl, IM_NAV_PART_ITEM, ctl->items[i].id, false, now_ms);
}
