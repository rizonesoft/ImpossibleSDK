/* Impossible UI: WinUI-compatible focus manager (Tab, XYFocus arrows, AccessKey). Portable. */
#include "focus.h"
#include "dirty.h"
#include "input.h"
#include <limits.h>

static bool node_in_subtree(const im_node *root, const im_node *target) {
    if (!root || !target) return false;
    for (const im_node *cur = target; cur != NULL; cur = cur->parent) {
        if (cur == root) return true;
    }
    return false;
}

static bool node_attached_to_tree(const im_tree *tree, const im_node *node) {
    if (!tree || !tree->root || !node) return false;
    const im_node *cur = node;
    while (cur->parent) cur = cur->parent;
    return cur == tree->root;
}

/* Iterative pre-order tree traversal with O(1) stack space (handles arbitrarily deep and wide trees). */
static im_node *tree_next_node(im_node *cur, const im_node *stop_root, bool descend) {
    if (!cur) return NULL;
    if (descend && cur->child_count > 0u) {
        return cur->children[0];
    }
    while (cur != stop_root && cur->parent != NULL) {
        im_node *p = cur->parent;
        for (uint32_t i = 0; i < p->child_count; i++) {
            if (p->children[i] == cur) {
                if (i + 1u < p->child_count) return p->children[i + 1u];
                break;
            }
        }
        cur = p;
    }
    return NULL;
}

/* UTF-8 decoding and case-folding (ASCII + Latin-1 Supplement uppercase) for localized AccessKeys. */
static uint32_t utf8_next_cp(const char **p) {
    const uint8_t *s = (const uint8_t *)(*p);
    if (!s || !*s) return 0u;
    uint8_t b0 = s[0];
    if (b0 < 0x80u) {
        *p += 1;
        return (uint32_t)b0;
    }
    if ((b0 & 0xE0u) == 0xC0u && (s[1] & 0xC0u) == 0x80u) {
        *p += 2;
        return ((uint32_t)(b0 & 0x1Fu) << 6) | (uint32_t)(s[1] & 0x3Fu);
    }
    if ((b0 & 0xF0u) == 0xE0u && (s[1] & 0xC0u) == 0x80u && (s[2] & 0xC0u) == 0x80u) {
        *p += 3;
        return ((uint32_t)(b0 & 0x0Fu) << 12) | ((uint32_t)(s[1] & 0x3Fu) << 6) | (uint32_t)(s[2] & 0x3Fu);
    }
    if ((b0 & 0xF8u) == 0xF0u && (s[1] & 0xC0u) == 0x80u &&
        (s[2] & 0xC0u) == 0x80u && (s[3] & 0xC0u) == 0x80u) {
        *p += 4;
        return ((uint32_t)(b0 & 0x07u) << 18) | ((uint32_t)(s[1] & 0x3Fu) << 12) |
               ((uint32_t)(s[2] & 0x3Fu) << 6) | (uint32_t)(s[3] & 0x3Fu);
    }
    *p += 1;
    return 0xFFFDu;
}

static size_t utf8_encode_cp(uint32_t cp, char out[4]) {
    if (cp < 0x80u) {
        out[0] = (char)cp;
        return 1u;
    }
    if (cp < 0x800u) {
        out[0] = (char)(0xC0u | (cp >> 6));
        out[1] = (char)(0x80u | (cp & 0x3Fu));
        return 2u;
    }
    if (cp < 0x10000u) {
        out[0] = (char)(0xE0u | (cp >> 12));
        out[1] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
        out[2] = (char)(0x80u | (cp & 0x3Fu));
        return 3u;
    }
    if (cp <= 0x10FFFFu) {
        out[0] = (char)(0xF0u | (cp >> 18));
        out[1] = (char)(0x80u | ((cp >> 12) & 0x3Fu));
        out[2] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
        out[3] = (char)(0x80u | (cp & 0x3Fu));
        return 4u;
    }
    return 0u;
}

static uint32_t cp_fold(uint32_t cp) {
    if (cp >= 'A' && cp <= 'Z') return cp + ('a' - 'A');
    if (cp >= 0xC0u && cp <= 0xDEu && cp != 0xD7u) return cp + 0x20u;
    return cp;
}

static bool str_ieq(const char *a, const char *b) {
    if (!a || !b) return false;
    while (*a && *b) {
        if (cp_fold(utf8_next_cp(&a)) != cp_fold(utf8_next_cp(&b))) return false;
    }
    return *a == '\0' && *b == '\0';
}

static bool str_iprefix(const char *prefix, const char *full) {
    if (!prefix || !full) return false;
    while (*prefix) {
        if (!*full) return false;
        if (cp_fold(utf8_next_cp(&prefix)) != cp_fold(utf8_next_cp(&full))) return false;
    }
    return true;
}

static void record_focus_ring_damage(im_tree *tree, im_node *node) {
    if (!tree || !node) return;
    im_tree_invalidate_paint(node);
    im_rect fb;
    if (im_node_focus_visual_bounds(node, &fb)) {
        im_tree_queue_damage(tree, fb);
    }
}

bool im_focus_is_focusable(const im_node *node) {
    if (!node) return false;
    if (!node->owner_tree || !node_attached_to_tree(node->owner_tree, node)) return false;
    if (!node->is_tab_stop) return false;
    if (!im_node_is_effectively_visible(node)) return false;
    if (!im_node_is_effectively_enabled(node)) return false;
    return true;
}

static void focus_tree_observer(im_tree *tree, im_node *node, im_tree_obs_kind kind, IM_CONTEXT void *ctx) {
    im_focus_manager *fm = (im_focus_manager *)ctx;
    if (!fm || !node) return;
    if (fm->focused && node_in_subtree(node, fm->focused)) {
        if (kind == IM_TREE_OBS_DETACH || kind == IM_TREE_OBS_DESTROY || !im_focus_is_focusable(fm->focused)) {
            im_node *old = fm->focused;
            old->is_focused = false;
            old->focus_state = IM_FOCUS_UNFOCUSED;
            record_focus_ring_damage(fm->tree, old);
            fm->focused = NULL;
            fm->state = IM_FOCUS_UNFOCUSED;
            fm->has_xy_history = false;
            fm->xy_last_dir = IM_FOCUS_DIR_NONE;
            if (fm->on_focus_changed) {
                fm->on_focus_changed(old, NULL, IM_FOCUS_UNFOCUSED, fm->on_focus_ctx);
            }
        }
    }
    if (kind == IM_TREE_OBS_DESTROY && tree && node == tree->root) {
        fm->focused = NULL;
        fm->state = IM_FOCUS_UNFOCUSED;
        fm->has_xy_history = false;
        fm->xy_last_dir = IM_FOCUS_DIR_NONE;
    }
}

bool im_focus_init(im_focus_manager *fm, im_tree *tree) {
    if (!fm || !tree) return false;
    fm->tree = tree;
    fm->focused = NULL;
    fm->state = IM_FOCUS_UNFOCUSED;
    fm->has_xy_history = false;
    fm->xy_history_rect = (im_rect){ 0, 0, 0, 0 };
    fm->xy_last_dir = IM_FOCUS_DIR_NONE;
    fm->access_key_mode = false;
    for (size_t i = 0; i < sizeof(fm->access_key_buf); i++) fm->access_key_buf[i] = '\0';
    fm->access_key_len = 0;
    fm->on_focus_changed = NULL;
    fm->on_focus_ctx = NULL;
    return im_tree_add_observer(tree, focus_tree_observer, fm);
}

void im_focus_destroy(im_focus_manager *fm) {
    if (!fm) return;
    if (fm->focused) {
        fm->focused->is_focused = false;
        fm->focused->focus_state = IM_FOCUS_UNFOCUSED;
        fm->focused = NULL;
    }
    if (fm->tree) {
        im_tree_remove_observer(fm->tree, focus_tree_observer, fm);
        fm->tree = NULL;
    }
    fm->state = IM_FOCUS_UNFOCUSED;
    fm->has_xy_history = false;
    fm->access_key_mode = false;
    fm->access_key_len = 0;
}

im_node *im_focus_current(const im_focus_manager *fm) {
    return fm ? fm->focused : NULL;
}

bool im_focus_set(im_focus_manager *fm, im_node *target, im_focus_state state) {
    if (!fm || !fm->tree) return false;
    if (!target) {
        if (!fm->focused) return true;
        im_node *old = fm->focused;
        old->is_focused = false;
        old->focus_state = IM_FOCUS_UNFOCUSED;
        record_focus_ring_damage(fm->tree, old);
        fm->focused = NULL;
        fm->state = IM_FOCUS_UNFOCUSED;
        fm->has_xy_history = false;
        fm->xy_last_dir = IM_FOCUS_DIR_NONE;
        if (fm->on_focus_changed) {
            fm->on_focus_changed(old, NULL, IM_FOCUS_UNFOCUSED, fm->on_focus_ctx);
        }
        return true;
    }
    if (state == IM_FOCUS_UNFOCUSED) return false;
    if (!node_attached_to_tree(fm->tree, target)) return false;
    if (!im_focus_is_focusable(target)) return false;

    im_node *old = fm->focused;
    if (old == target && fm->state == state) return true;
    if (old && old != target) {
        old->is_focused = false;
        old->focus_state = IM_FOCUS_UNFOCUSED;
        record_focus_ring_damage(fm->tree, old);
    }
    target->is_focused = true;
    target->focus_state = (uint8_t)state;
    fm->focused = target;
    fm->state = state;
    record_focus_ring_damage(fm->tree, target);
    if (old != target) {
        fm->has_xy_history = false;
        fm->xy_last_dir = IM_FOCUS_DIR_NONE;
    }
    if (fm->on_focus_changed) {
        fm->on_focus_changed(old, target, state, fm->on_focus_ctx);
    }
    return true;
}

/* ---- Tab traversal (WinUI TabIndex + Local / Cycle / Once, O(1) stack, unbounded tree size) ---- */

typedef struct tab_key {
    im_node *node;
    int32_t tab_index;
    uint32_t tree_order;
} tab_key;

static bool tab_key_less(tab_key a, tab_key b) {
    if (a.tab_index != b.tab_index) return a.tab_index < b.tab_index;
    return a.tree_order < b.tree_order;
}

/* Find the single first focusable descendant in (tab_index, tree_order) inside a Once container, in O(1) stack. */
static im_node *find_once_entry(im_node *once_container, int32_t *out_tab_index) {
    im_node *best_node = NULL;
    int32_t best_ti = INT32_MAX;
    uint32_t best_seq = 0;
    uint32_t seq = 0;

    for (uint32_t ci = 0; ci < once_container->child_count; ci++) {
        im_node *cur = once_container->children[ci];
        while (cur) {
            bool active = (cur->visibility != IM_VIS_COLLAPSED) && cur->is_enabled;
            if (active && cur->is_tab_stop) {
                uint32_t s = seq++;
                if (!best_node || cur->tab_index < best_ti ||
                    (cur->tab_index == best_ti && s < best_seq)) {
                    best_node = cur;
                    best_ti = cur->tab_index;
                    best_seq = s;
                }
            }
            cur = tree_next_node(cur, once_container->children[ci], active);
        }
    }
    if (best_node && out_tab_index) {
        *out_tab_index = (once_container->tab_index != INT32_MAX) ? once_container->tab_index : best_ti;
    }
    return best_node;
}

typedef struct tab_scan_state {
    bool has_cur;
    tab_key cur_key;
    bool has_first;
    tab_key first_key;
    bool has_last;
    tab_key last_key;
    bool has_next;
    tab_key next_key;
    bool has_prev;
    tab_key prev_key;
} tab_scan_state;

static void tab_scan_emit(tab_scan_state *st, im_node *node, int32_t tab_index, uint32_t seq, bool pass2) {
    tab_key k = { node, tab_index, seq };
    if (!pass2) {
        if (!st->has_first || tab_key_less(k, st->first_key)) {
            st->has_first = true;
            st->first_key = k;
        }
        if (!st->has_last || tab_key_less(st->last_key, k)) {
            st->has_last = true;
            st->last_key = k;
        }
        return;
    }
    if (tab_key_less(st->cur_key, k)) {
        if (!st->has_next || tab_key_less(k, st->next_key)) {
            st->has_next = true;
            st->next_key = k;
        }
    } else if (tab_key_less(k, st->cur_key)) {
        if (!st->has_prev || tab_key_less(st->prev_key, k)) {
            st->has_prev = true;
            st->prev_key = k;
        }
    }
}

static void tab_walk_scope(im_node *scope, const im_node *current, tab_scan_state *st, bool pass2) {
    uint32_t seq = 0;
    im_node *cur = scope;
    while (cur) {
        bool active = (cur->visibility != IM_VIS_COLLAPSED) && cur->is_enabled;
        if (!active) {
            cur = tree_next_node(cur, scope, false);
            continue;
        }
        if (cur->is_tab_stop) {
            uint32_t s = seq++;
            if (!pass2 && cur == current) {
                st->has_cur = true;
                st->cur_key = (tab_key){ cur, cur->tab_index, s };
            }
            tab_scan_emit(st, cur, cur->tab_index, s, pass2);
        }
        if (cur != scope && cur->tab_navigation == IM_TAB_NAV_ONCE) {
            if (current && node_in_subtree(cur, current)) {
                if (current != cur) {
                    int32_t ti = (cur->tab_index != INT32_MAX) ? cur->tab_index : current->tab_index;
                    uint32_t s = seq++;
                    if (!pass2) {
                        st->has_cur = true;
                        st->cur_key = (tab_key){ (im_node *)current, ti, s };
                    }
                    tab_scan_emit(st, (im_node *)current, ti, s, pass2);
                }
            } else {
                int32_t ti = INT32_MAX;
                im_node *entry = find_once_entry(cur, &ti);
                if (entry) {
                    uint32_t s = seq++;
                    tab_scan_emit(st, entry, ti, s, pass2);
                }
            }
            cur = tree_next_node(cur, scope, false);
            continue;
        }
        cur = tree_next_node(cur, scope, true);
    }
}

static im_node *find_nearest_cycle_ancestor(im_node *node) {
    for (im_node *cur = node ? node->parent : NULL; cur != NULL; cur = cur->parent) {
        if (cur->tab_navigation == IM_TAB_NAV_CYCLE) return cur;
    }
    return NULL;
}

im_node *im_focus_move_tab(im_focus_manager *fm, bool forward) {
    if (!fm || !fm->tree || !fm->tree->root) return NULL;
    im_node *scope = fm->tree->root;
    if (fm->focused) {
        im_node *cycle = find_nearest_cycle_ancestor(fm->focused);
        if (cycle) scope = cycle;
    }

    tab_scan_state st;
    st.has_cur = false;
    st.has_first = false;
    st.has_last = false;
    st.has_next = false;
    st.has_prev = false;

    /* Pass 1: locate first, last, and current's (tab_index, tree_order) key. */
    tab_walk_scope(scope, fm->focused, &st, false);
    if (!st.has_first) return NULL;

    im_node *next = NULL;
    if (!st.has_cur) {
        next = forward ? st.first_key.node : st.last_key.node;
    } else {
        /* Pass 2: locate immediate successor and predecessor of cur_key. */
        tab_walk_scope(scope, fm->focused, &st, true);
        if (forward) {
            next = st.has_next ? st.next_key.node : st.first_key.node;
        } else {
            next = st.has_prev ? st.prev_key.node : st.last_key.node;
        }
    }
    if (next && im_focus_set(fm, next, IM_FOCUS_KEYBOARD)) {
        return next;
    }
    return NULL;
}

/* ---- Directional XYFocus arrow navigation (ported from WinUI XYFocusAlgorithms.cpp) ---- */

static bool xy_focus_is_enabled_for(const im_node *node) {
    for (const im_node *cur = node; cur != NULL; cur = cur->parent) {
        if (cur->xy_focus_navigation == IM_XY_FOCUS_ENABLED) return true;
        if (cur->xy_focus_navigation == IM_XY_FOCUS_DISABLED) return false;
    }
    /* WinUI XYFocusKeyboardNavigationMode.Auto defaults to disabled for keyboard arrows
       unless an ancestor explicitly enables it (XYFocusKeyboardNavigationTests.cs:147). */
    return false;
}

static bool is_horizontal_dir(im_focus_dir d) {
    return d == IM_FOCUS_DIR_LEFT || d == IM_FOCUS_DIR_RIGHT;
}

static int64_t i64_abs(int64_t v) { return v < 0 ? -v : v; }
static int64_t i64_min(int64_t a, int64_t b) { return a < b ? a : b; }
static int64_t i64_max(int64_t a, int64_t b) { return a > b ? a : b; }

static bool node_xy_rect(const im_node *node, im_rect *out) {
    if (im_node_transformed_logical_bounds(node, out)) return true;
    if (node->absolute_rect.right > node->absolute_rect.left &&
        node->absolute_rect.bottom > node->absolute_rect.top) {
        *out = node->absolute_rect;
        return true;
    }
    return false;
}

static bool is_in_direction(im_rect src, im_rect cand, im_focus_dir dir) {
    int64_t scx = ((int64_t)src.left + (int64_t)src.right) / 2;
    int64_t scy = ((int64_t)src.top + (int64_t)src.bottom) / 2;
    int64_t ccx = ((int64_t)cand.left + (int64_t)cand.right) / 2;
    int64_t ccy = ((int64_t)cand.top + (int64_t)cand.bottom) / 2;
    switch (dir) {
    case IM_FOCUS_DIR_RIGHT: return cand.left >= src.right || (ccx > scx && cand.right > src.right);
    case IM_FOCUS_DIR_LEFT:  return cand.right <= src.left || (ccx < scx && cand.left < src.left);
    case IM_FOCUS_DIR_DOWN:  return cand.top >= src.bottom || (ccy > scy && cand.bottom > src.bottom);
    case IM_FOCUS_DIR_UP:    return cand.bottom <= src.top || (ccy < scy && cand.top < src.top);
    default: return false;
    }
}

static int64_t primary_gap(im_rect src, im_rect cand, im_focus_dir dir) {
    switch (dir) {
    case IM_FOCUS_DIR_RIGHT: return i64_max(0, (int64_t)cand.left - (int64_t)src.right);
    case IM_FOCUS_DIR_LEFT:  return i64_max(0, (int64_t)src.left - (int64_t)cand.right);
    case IM_FOCUS_DIR_DOWN:  return i64_max(0, (int64_t)cand.top - (int64_t)src.bottom);
    case IM_FOCUS_DIR_UP:    return i64_max(0, (int64_t)src.top - (int64_t)cand.bottom);
    default: return INT64_MAX;
    }
}

static int64_t shadow_overlap(im_rect ref, im_rect cand, im_focus_dir dir) {
    if (is_horizontal_dir(dir)) {
        int64_t top = i64_max((int64_t)ref.top, (int64_t)cand.top);
        int64_t bot = i64_min((int64_t)ref.bottom, (int64_t)cand.bottom);
        return bot > top ? (bot - top) : 0;
    }
    int64_t left = i64_max((int64_t)ref.left, (int64_t)cand.left);
    int64_t right = i64_min((int64_t)ref.right, (int64_t)cand.right);
    return right > left ? (right - left) : 0;
}

static int64_t secondary_gap(im_rect ref, im_rect cand, im_focus_dir dir) {
    if (is_horizontal_dir(dir)) {
        if (cand.top >= ref.bottom) return (int64_t)cand.top - (int64_t)ref.bottom;
        if (ref.top >= cand.bottom) return (int64_t)ref.top - (int64_t)cand.bottom;
        return 0;
    }
    if (cand.left >= ref.right) return (int64_t)cand.left - (int64_t)ref.right;
    if (ref.left >= cand.right) return (int64_t)ref.left - (int64_t)cand.right;
    return 0;
}

static int64_t secondary_center_dist(im_rect ref, im_rect cand, im_focus_dir dir) {
    if (is_horizontal_dir(dir)) {
        int64_t rcy = ((int64_t)ref.top + (int64_t)ref.bottom) / 2;
        int64_t ccy = ((int64_t)cand.top + (int64_t)cand.bottom) / 2;
        return i64_abs(ccy - rcy);
    }
    int64_t rcx = ((int64_t)ref.left + (int64_t)ref.right) / 2;
    int64_t ccx = ((int64_t)cand.left + (int64_t)cand.right) / 2;
    return i64_abs(ccx - rcx);
}

/* WinUI XYFocusAlgorithms::GetScore (higher is better): combines primary axis closeness,
   secondary axis closeness, and fraction of candidate/reference in shadow (PercentInShadowWeight). */
static int64_t xy_compute_score(im_rect src, im_rect hist_ref, im_rect cand, im_focus_dir dir) {
    int64_t pgap_dip = primary_gap(src, cand, dir) >> 12; /* 1/16 DIP units */
    int64_t sgap_dip = secondary_gap(hist_ref, cand, dir) >> 12;
    int64_t sdist_dip = secondary_center_dist(hist_ref, cand, dir) >> 12;
    int64_t ov = shadow_overlap(hist_ref, cand, dir);
    int64_t ref_ext = is_horizontal_dir(dir)
        ? ((int64_t)hist_ref.bottom - (int64_t)hist_ref.top)
        : ((int64_t)hist_ref.right - (int64_t)hist_ref.left);
    int64_t cand_ext = is_horizontal_dir(dir)
        ? ((int64_t)cand.bottom - (int64_t)cand.top)
        : ((int64_t)cand.right - (int64_t)cand.left);
    int64_t min_ext = i64_min(ref_ext, cand_ext);
    /* Shadow fraction in [0..1024] so full overlap gets +50*1024 bonus (WinUI PercentInShadowWeight=50). */
    int64_t pct_in_shadow = (min_ext > 0 && ov > 0) ? ((ov * 1024) / min_ext) : 0;
    if (pct_in_shadow > 1024) pct_in_shadow = 1024;

    /* Larger score = better candidate (mirrors WinUI GetScore: primary*15 + secondary*1 + pctInShadow*50). */
    int64_t score = (pct_in_shadow * 50) - (pgap_dip * 15) - (sgap_dip * 10) - sdist_dip;
    return score;
}

im_node *im_focus_move_direction(im_focus_manager *fm, im_focus_dir dir) {
    if (!fm || !fm->tree || !fm->tree->root) return NULL;
    if (dir != IM_FOCUS_DIR_UP && dir != IM_FOCUS_DIR_DOWN &&
        dir != IM_FOCUS_DIR_LEFT && dir != IM_FOCUS_DIR_RIGHT) {
        return NULL;
    }
    im_node *cur = fm->focused;
    if (!cur) return NULL;
    if (!xy_focus_is_enabled_for(cur)) return NULL;

    /* Respect RTL horizontal mirroring on the focused node's effective FlowDirection. */
    im_focus_dir eff_dir = dir;
    if (im_node_effective_flow_direction(cur) == IM_FLOW_RTL) {
        if (dir == IM_FOCUS_DIR_LEFT) eff_dir = IM_FOCUS_DIR_RIGHT;
        else if (dir == IM_FOCUS_DIR_RIGHT) eff_dir = IM_FOCUS_DIR_LEFT;
    }

    im_rect src;
    if (!node_xy_rect(cur, &src)) return NULL;

    /* WinUI NavigationHistory: keep the perpendicular projection interval across consecutive same-axis moves. */
    im_rect hist_ref = src;
    if (fm->has_xy_history && is_horizontal_dir(fm->xy_last_dir) == is_horizontal_dir(eff_dir)) {
        if (is_horizontal_dir(eff_dir)) {
            hist_ref.top = fm->xy_history_rect.top;
            hist_ref.bottom = fm->xy_history_rect.bottom;
        } else {
            hist_ref.left = fm->xy_history_rect.left;
            hist_ref.right = fm->xy_history_rect.right;
        }
    }

    im_node *best_node = NULL;
    im_rect best_rect = { 0, 0, 0, 0 };
    int64_t best_score = INT64_MIN;

    im_node *walk = fm->tree->root;
    while (walk) {
        bool active = (walk->visibility != IM_VIS_COLLAPSED) && walk->is_enabled;
        if (!active) {
            walk = tree_next_node(walk, fm->tree->root, false);
            continue;
        }
        if (walk != cur && walk->is_tab_stop && xy_focus_is_enabled_for(walk)) {
            im_rect cr;
            if (node_xy_rect(walk, &cr) && is_in_direction(src, cr, eff_dir)) {
                int64_t sc = xy_compute_score(src, hist_ref, cr, eff_dir);
                if (!best_node || sc > best_score) {
                    best_node = walk;
                    best_rect = cr;
                    best_score = sc;
                }
            }
        }
        walk = tree_next_node(walk, fm->tree->root, true);
    }

    if (!best_node) return NULL;

    /* Update history rect by perpendicular intersection with best_rect (WinUI UpdateHistory):
       if the intersection is empty, reset history to best_rect. */
    im_rect new_hist = best_rect;
    if (is_horizontal_dir(eff_dir)) {
        im_fixed t = hist_ref.top > best_rect.top ? hist_ref.top : best_rect.top;
        im_fixed b = hist_ref.bottom < best_rect.bottom ? hist_ref.bottom : best_rect.bottom;
        if (b > t) {
            new_hist.top = t;
            new_hist.bottom = b;
        }
    } else {
        im_fixed l = hist_ref.left > best_rect.left ? hist_ref.left : best_rect.left;
        im_fixed r = hist_ref.right < best_rect.right ? hist_ref.right : best_rect.right;
        if (r > l) {
            new_hist.left = l;
            new_hist.right = r;
        }
    }

    if (!im_focus_set(fm, best_node, IM_FOCUS_KEYBOARD)) return NULL;
    fm->has_xy_history = true;
    fm->xy_history_rect = new_hist;
    fm->xy_last_dir = eff_dir;
    return best_node;
}

/* ---- AccessKey activation (Alt mode + multi-char UTF-8 keys per AccessKey.cpp) ---- */

void im_focus_set_access_key_mode(im_focus_manager *fm, bool active) {
    if (!fm) return;
    fm->access_key_mode = active;
    fm->access_key_len = 0;
    for (size_t i = 0; i < sizeof(fm->access_key_buf); i++) fm->access_key_buf[i] = '\0';
}

im_node *im_focus_activate_access_key(im_focus_manager *fm, const char *key) {
    if (!fm || !fm->tree || !fm->tree->root || !key || !key[0]) return NULL;
    im_node *walk = fm->tree->root;
    while (walk) {
        bool active = (walk->visibility != IM_VIS_COLLAPSED) && walk->is_enabled;
        if (!active) {
            walk = tree_next_node(walk, fm->tree->root, false);
            continue;
        }
        if (walk->access_key[0] != '\0' && str_ieq(walk->access_key, key)) {
            im_focus_set_access_key_mode(fm, false);
            if (im_focus_is_focusable(walk)) {
                im_focus_set(fm, walk, IM_FOCUS_KEYBOARD);
            }
            return walk;
        }
        walk = tree_next_node(walk, fm->tree->root, true);
    }
    return NULL;
}

im_node *im_focus_feed_access_key(im_focus_manager *fm, uint32_t codepoint) {
    if (!fm || !fm->access_key_mode || !fm->tree || !fm->tree->root) return NULL;
    if (codepoint < 0x20u || codepoint == 0x7Fu || codepoint > 0x10FFFFu) {
        im_focus_set_access_key_mode(fm, false);
        return NULL;
    }
    char enc[4];
    size_t enc_len = utf8_encode_cp(codepoint, enc);
    if (enc_len == 0u || fm->access_key_len + enc_len >= sizeof(fm->access_key_buf)) {
        im_focus_set_access_key_mode(fm, false);
        return NULL;
    }
    for (size_t i = 0; i < enc_len; i++) {
        fm->access_key_buf[fm->access_key_len++] = enc[i];
    }
    fm->access_key_buf[fm->access_key_len] = '\0';

    im_node *exact = NULL;
    bool has_longer_prefix = false;
    im_node *walk = fm->tree->root;
    while (walk) {
        bool active = (walk->visibility != IM_VIS_COLLAPSED) && walk->is_enabled;
        if (!active) {
            walk = tree_next_node(walk, fm->tree->root, false);
            continue;
        }
        if (walk->access_key[0] != '\0') {
            if (str_ieq(walk->access_key, fm->access_key_buf)) {
                if (!exact) exact = walk;
            } else if (str_iprefix(fm->access_key_buf, walk->access_key)) {
                has_longer_prefix = true;
            }
        }
        walk = tree_next_node(walk, fm->tree->root, true);
    }
    if (exact) {
        im_focus_set_access_key_mode(fm, false);
        if (im_focus_is_focusable(exact)) {
            im_focus_set(fm, exact, IM_FOCUS_KEYBOARD);
        }
        return exact;
    }
    if (!has_longer_prefix) {
        im_focus_set_access_key_mode(fm, false);
    }
    return NULL;
}
