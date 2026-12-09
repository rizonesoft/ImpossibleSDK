/* Impossible UI: WinUI-compatible focus manager (Tab, XYFocus arrows, AccessKey). Portable. */
#include "focus.h"
#include "dirty.h"
#include <limits.h>

#define IM_FOCUS_MAX_CANDIDATES 512

static bool node_in_subtree(const im_node *root, const im_node *target) {
    if (!root || !target) return false;
    if (root == target) return true;
    for (uint32_t i = 0; i < root->child_count; i++) {
        if (node_in_subtree(root->children[i], target)) return true;
    }
    return false;
}

static bool node_attached_to_tree(const im_tree *tree, const im_node *node) {
    if (!tree || !tree->root || !node) return false;
    const im_node *cur = node;
    while (cur->parent) cur = cur->parent;
    return cur == tree->root;
}

static char ascii_lower(char c) {
    if (c >= 'A' && c <= 'Z') return (char)(c + ('a' - 'A'));
    return c;
}

static bool str_ieq(const char *a, const char *b) {
    if (!a || !b) return false;
    while (*a && *b) {
        if (ascii_lower(*a) != ascii_lower(*b)) return false;
        a++;
        b++;
    }
    return *a == '\0' && *b == '\0';
}

static bool str_iprefix(const char *prefix, const char *full) {
    if (!prefix || !full) return false;
    while (*prefix) {
        if (!*full || ascii_lower(*prefix) != ascii_lower(*full)) return false;
        prefix++;
        full++;
    }
    return true;
}

static void record_focus_ring_damage(im_tree *tree, im_node *node) {
    if (!tree || !node) return;
    im_tree_invalidate_paint(node);
    im_rect fb;
    if (im_node_focus_visual_bounds(node, &fb)) {
        if (tree->pending_damage_count < IM_TREE_PENDING_DAMAGE_CAP) {
            tree->pending_damage[tree->pending_damage_count++] = fb;
        } else {
            tree->pending_damage_overflow = true;
        }
    }
}

bool im_focus_is_focusable(const im_node *node) {
    if (!node) return false;
    if (!node->is_tab_stop) return false;
    if (!im_node_is_effectively_visible(node)) return false;
    if (!im_node_is_effectively_enabled(node)) return false;
    return true;
}

static void focus_tree_observer(im_tree *tree, im_node *node, im_tree_obs_kind kind, IM_CONTEXT void *ctx) {
    (void)tree;
    im_focus_manager *fm = (im_focus_manager *)ctx;
    if (!fm || !fm->focused || !node) return;
    if (!node_in_subtree(node, fm->focused)) return;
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

/* ---- Tab traversal (WinUI TabIndex + Local / Cycle / Once) ---- */

typedef struct tab_entry {
    im_node *node;
    int32_t tab_index;
    uint32_t tree_order;
} tab_entry;

static void collect_tab_candidates(im_node *node, const im_node *scope_root, const im_node *current,
                                   tab_entry *out, uint32_t *count, uint32_t *seq) {
    if (!node || !im_node_is_effectively_visible(node) || !im_node_is_effectively_enabled(node)) return;
    if (node->is_tab_stop && *count < IM_FOCUS_MAX_CANDIDATES) {
        out[*count].node = node;
        out[*count].tab_index = node->tab_index;
        out[*count].tree_order = (*seq)++;
        (*count)++;
    }
    /* If this is a nested Once container (not the active scope root):
       - If focus is already inside it, Tab leaves the container (do not emit its other children).
       - If focus is outside it, emit only its first focusable descendant in TabIndex order. */
    if (node != scope_root && node->tab_navigation == IM_TAB_NAV_ONCE) {
        if (current && node_in_subtree(node, current)) {
            /* Keep only current itself so we know our position in the outer sequence. */
            if (current != node && *count < IM_FOCUS_MAX_CANDIDATES) {
                out[*count].node = (im_node *)current;
                out[*count].tab_index = (node->tab_index != INT32_MAX) ? node->tab_index : current->tab_index;
                out[*count].tree_order = (*seq)++;
                (*count)++;
            }
            return;
        }
        tab_entry sub[IM_FOCUS_MAX_CANDIDATES];
        uint32_t sub_count = 0;
        uint32_t sub_seq = 0;
        for (uint32_t i = 0; i < node->child_count; i++) {
            collect_tab_candidates(node->children[i], node, NULL, sub, &sub_count, &sub_seq);
        }
        if (sub_count > 0 && *count < IM_FOCUS_MAX_CANDIDATES) {
            uint32_t best = 0;
            for (uint32_t i = 1; i < sub_count; i++) {
                if (sub[i].tab_index < sub[best].tab_index ||
                    (sub[i].tab_index == sub[best].tab_index && sub[i].tree_order < sub[best].tree_order)) {
                    best = i;
                }
            }
            out[*count].node = sub[best].node;
            out[*count].tab_index = (node->tab_index != INT32_MAX) ? node->tab_index : sub[best].tab_index;
            out[*count].tree_order = (*seq)++;
            (*count)++;
        }
        return;
    }
    for (uint32_t i = 0; i < node->child_count; i++) {
        collect_tab_candidates(node->children[i], scope_root, current, out, count, seq);
    }
}

static void sort_tab_entries(tab_entry *arr, uint32_t count) {
    /* Stable insertion sort by ascending (tab_index, tree_order). */
    for (uint32_t i = 1; i < count; i++) {
        tab_entry key = arr[i];
        uint32_t j = i;
        while (j > 0 && (arr[j - 1u].tab_index > key.tab_index ||
                         (arr[j - 1u].tab_index == key.tab_index && arr[j - 1u].tree_order > key.tree_order))) {
            arr[j] = arr[j - 1u];
            j--;
        }
        arr[j] = key;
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

    tab_entry list[IM_FOCUS_MAX_CANDIDATES];
    uint32_t count = 0;
    uint32_t seq = 0;
    collect_tab_candidates(scope, scope, fm->focused, list, &count, &seq);
    if (count == 0) return NULL;
    sort_tab_entries(list, count);

    im_node *next = NULL;
    if (!fm->focused) {
        next = forward ? list[0].node : list[count - 1u].node;
    } else {
        int32_t cur_idx = -1;
        for (uint32_t i = 0; i < count; i++) {
            if (list[i].node == fm->focused) {
                cur_idx = (int32_t)i;
                break;
            }
        }
        if (cur_idx < 0) {
            next = forward ? list[0].node : list[count - 1u].node;
        } else if (forward) {
            uint32_t ni = (uint32_t)cur_idx + 1u;
            if (ni >= count) ni = 0; /* Wrap around scope (root or Cycle container) */
            next = list[ni].node;
        } else {
            uint32_t ni = (cur_idx == 0) ? (count - 1u) : (uint32_t)(cur_idx - 1);
            next = list[ni].node;
        }
    }
    if (next && im_focus_set(fm, next, IM_FOCUS_KEYBOARD)) {
        return next;
    }
    return NULL;
}

/* ---- Directional XYFocus arrow navigation (ported from WinUI XYFocus.cpp) ---- */

static bool xy_focus_is_enabled_for(const im_node *node) {
    for (const im_node *cur = node; cur != NULL; cur = cur->parent) {
        if (cur->xy_focus_navigation == IM_XY_FOCUS_ENABLED) return true;
        if (cur->xy_focus_navigation == IM_XY_FOCUS_DISABLED) return false;
    }
    /* WinUI XYFocusKeyboardNavigationMode.Auto defaults to disabled for keyboard arrows
       unless an ancestor explicitly enables it (XYFocusKeyboardNavigationTests.cs:147). */
    return false;
}

static void collect_all_focusable(im_node *node, im_node **out, uint32_t *count) {
    if (!node || !im_node_is_effectively_visible(node) || !im_node_is_effectively_enabled(node)) return;
    if (node->is_tab_stop && *count < IM_FOCUS_MAX_CANDIDATES) {
        out[(*count)++] = node;
    }
    for (uint32_t i = 0; i < node->child_count; i++) {
        collect_all_focusable(node->children[i], out, count);
    }
}

static bool is_horizontal_dir(im_focus_dir d) {
    return d == IM_FOCUS_DIR_LEFT || d == IM_FOCUS_DIR_RIGHT;
}

static int64_t i64_abs(int64_t v) { return v < 0 ? -v : v; }

static int64_t i64_min(int64_t a, int64_t b) { return a < b ? a : b; }
static int64_t i64_max(int64_t a, int64_t b) { return a > b ? a : b; }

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

static int64_t secondary_distance(im_rect ref, im_rect cand, im_focus_dir dir) {
    if (is_horizontal_dir(dir)) {
        int64_t rcy = ((int64_t)ref.top + (int64_t)ref.bottom) / 2;
        int64_t ccy = ((int64_t)cand.top + (int64_t)cand.bottom) / 2;
        return i64_abs(ccy - rcy);
    }
    int64_t rcx = ((int64_t)ref.left + (int64_t)ref.right) / 2;
    int64_t ccx = ((int64_t)cand.left + (int64_t)cand.right) / 2;
    return i64_abs(ccx - rcx);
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

    im_node *cands[IM_FOCUS_MAX_CANDIDATES];
    uint32_t count = 0;
    collect_all_focusable(fm->tree->root, cands, &count);
    if (count <= 1u) return NULL;

    im_rect src = cur->absolute_rect;
    /* Retain navigation history rect across consecutive moves along the same axis (XYFocus.cpp). */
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

    /* Pass 1: WinUI Projection strategy (candidates overlapping the shadow band of hist_ref).
       Pass 2: Fallback Distance strategy (nearest Euclidean-weighted candidate in eff_dir). */
    im_node *best_proj = NULL;
    int64_t best_proj_primary = INT64_MAX;
    int64_t best_proj_sec = INT64_MAX;

    im_node *best_dist = NULL;
    int64_t best_dist_score = INT64_MAX;

    for (uint32_t i = 0; i < count; i++) {
        im_node *cand = cands[i];
        if (cand == cur) continue;
        if (!xy_focus_is_enabled_for(cand)) continue;
        im_rect cr = cand->absolute_rect;
        if (cr.right <= cr.left || cr.bottom <= cr.top) continue;
        if (!is_in_direction(src, cr, eff_dir)) continue;

        int64_t pgap = primary_gap(src, cr, eff_dir);
        int64_t ov = shadow_overlap(hist_ref, cr, eff_dir);
        int64_t sdist = secondary_distance(hist_ref, cr, eff_dir);

        if (ov > 0) {
            if (!best_proj || pgap < best_proj_primary ||
                (pgap == best_proj_primary && sdist < best_proj_sec)) {
                best_proj = cand;
                best_proj_primary = pgap;
                best_proj_sec = sdist;
            }
        }

        /* Integer Manhattan+weighted distance avoiding 64-bit overflow (16.16 >> 8 = 1/256 DIP units). */
        int64_t dp = pgap >> 8;
        int64_t ds = sdist >> 8;
        int64_t score = dp * dp + 2 * ds * ds;
        if (!best_dist || score < best_dist_score) {
            best_dist = cand;
            best_dist_score = score;
        }
    }

    im_node *chosen = best_proj ? best_proj : best_dist;
    if (!chosen) return NULL;

    im_rect saved_hist = fm->has_xy_history && (is_horizontal_dir(fm->xy_last_dir) == is_horizontal_dir(eff_dir))
                             ? fm->xy_history_rect
                             : src;
    if (!im_focus_set(fm, chosen, IM_FOCUS_KEYBOARD)) return NULL;
    fm->has_xy_history = true;
    fm->xy_history_rect = saved_hist;
    fm->xy_last_dir = eff_dir;
    return chosen;
}

/* ---- AccessKey activation (Alt mode + multi-char keys per AccessKey.cpp) ---- */

void im_focus_set_access_key_mode(im_focus_manager *fm, bool active) {
    if (!fm) return;
    fm->access_key_mode = active;
    fm->access_key_len = 0;
    for (size_t i = 0; i < sizeof(fm->access_key_buf); i++) fm->access_key_buf[i] = '\0';
}

static void collect_access_key_nodes(im_node *node, im_node **out, uint32_t *count) {
    if (!node || !im_node_is_effectively_visible(node) || !im_node_is_effectively_enabled(node)) return;
    if (node->access_key[0] != '\0' && *count < IM_FOCUS_MAX_CANDIDATES) {
        out[(*count)++] = node;
    }
    for (uint32_t i = 0; i < node->child_count; i++) {
        collect_access_key_nodes(node->children[i], out, count);
    }
}

im_node *im_focus_activate_access_key(im_focus_manager *fm, const char *key) {
    if (!fm || !fm->tree || !fm->tree->root || !key || !key[0]) return NULL;
    im_node *cands[IM_FOCUS_MAX_CANDIDATES];
    uint32_t count = 0;
    collect_access_key_nodes(fm->tree->root, cands, &count);
    for (uint32_t i = 0; i < count; i++) {
        if (str_ieq(cands[i]->access_key, key)) {
            im_focus_set_access_key_mode(fm, false);
            if (im_focus_is_focusable(cands[i])) {
                im_focus_set(fm, cands[i], IM_FOCUS_KEYBOARD);
            }
            return cands[i];
        }
    }
    return NULL;
}

im_node *im_focus_feed_access_key(im_focus_manager *fm, uint32_t codepoint) {
    if (!fm || !fm->access_key_mode || !fm->tree || !fm->tree->root) return NULL;
    if (codepoint < 0x20u || codepoint >= 0x7Fu) {
        im_focus_set_access_key_mode(fm, false);
        return NULL;
    }
    if (fm->access_key_len + 1u >= sizeof(fm->access_key_buf)) {
        im_focus_set_access_key_mode(fm, false);
        return NULL;
    }
    fm->access_key_buf[fm->access_key_len++] = (char)codepoint;
    fm->access_key_buf[fm->access_key_len] = '\0';

    im_node *cands[IM_FOCUS_MAX_CANDIDATES];
    uint32_t count = 0;
    collect_access_key_nodes(fm->tree->root, cands, &count);

    im_node *exact = NULL;
    bool has_longer_prefix = false;
    for (uint32_t i = 0; i < count; i++) {
        if (str_ieq(cands[i]->access_key, fm->access_key_buf)) {
            if (!exact) exact = cands[i];
        } else if (str_iprefix(fm->access_key_buf, cands[i]->access_key)) {
            has_longer_prefix = true;
        }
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
