/* Impossible UI: shared node-to-device transform mapping and pointer hit-testing. Portable. */
#include "input.h"
#include "resources.h"

static bool apply_origin_transform(const im_node *node, const im_transform *tr,
                                   im_fixed origin_x, im_fixed origin_y, im_transform *out) {
    int64_t w = (int64_t)node->absolute_rect.right - node->absolute_rect.left;
    int64_t h = (int64_t)node->absolute_rect.bottom - node->absolute_rect.top;
    im_fixed ox = (im_fixed)(((int64_t)w * (int64_t)origin_x + (IM_ONE / 2)) >> 16);
    im_fixed oy = (im_fixed)(((int64_t)h * (int64_t)origin_y + (IM_ONE / 2)) >> 16);
    im_transform to_orig = im_transform_translate(-ox, -oy);
    im_transform from_orig = im_transform_translate(ox, oy);
    im_transform tmp;
    if (!im_transform_multiply(&to_orig, tr, &tmp)) return false;
    return im_transform_multiply(&tmp, &from_orig, out);
}

static bool node_local_render_transform(const im_node *node, im_transform *out) {
    if (!node || !out) return false;
    im_transform acc = im_transform_identity();
    if (node->has_render_transform) {
        if (!apply_origin_transform(node, &node->render_transform,
                                    node->render_transform_origin_x, node->render_transform_origin_y, &acc)) {
            return false;
        }
    }
    if (node->has_transition_transform) {
        im_transform ttr;
        if (!apply_origin_transform(node, &node->transition_transform,
                                    node->transition_origin_x, node->transition_origin_y, &ttr)) {
            return false;
        }
        im_transform comb;
        if (!im_transform_multiply(&acc, &ttr, &comb)) return false;
        acc = comb;
    }
    *out = acc;
    return true;
}

static bool node_logical_transform(const im_node *node, im_transform *out) {
    if (!node || !out) return false;
    for (const im_node *cur = node; cur != NULL; cur = cur->parent) {
        if (cur->visibility == IM_VIS_COLLAPSED) return false;
    }

    /* Start at node-local coordinates (0, 0) -> apply node's render_transform around node origin ->
       translate to root-space absolute_rect -> for each ancestor (child-to-root), apply ancestor's
       render_transform around that ancestor's origin in root coordinates. */
    im_transform acc;
    if (!node_local_render_transform(node, &acc)) return false;
    im_transform to_root = im_transform_translate(node->absolute_rect.left, node->absolute_rect.top);
    im_transform tmp;
    if (!im_transform_multiply(&acc, &to_root, &tmp)) return false;
    acc = tmp;

    for (const im_node *anc = node->parent; anc != NULL; anc = anc->parent) {
        if (anc->has_viewbox_transform) {
            /* Viewbox scales its child subtree around the Viewbox's own top-left corner,
               independently of both the child's and the Viewbox's RenderTransform. */
            im_transform vt1 = im_transform_translate(-anc->absolute_rect.left, -anc->absolute_rect.top);
            im_transform vt2 = im_transform_translate(anc->absolute_rect.left, anc->absolute_rect.top);
            im_transform vm1, vm2;
            if (!im_transform_multiply(&acc, &vt1, &vm1)) return false;
            if (!im_transform_multiply(&vm1, &anc->viewbox_transform, &vm2)) return false;
            if (!im_transform_multiply(&vm2, &vt2, &acc)) return false;
        }
        if (anc->has_render_transform) {
            int64_t aw = (int64_t)anc->absolute_rect.right - anc->absolute_rect.left;
            int64_t ah = (int64_t)anc->absolute_rect.bottom - anc->absolute_rect.top;
            int64_t aox = (int64_t)anc->absolute_rect.left + (((int64_t)aw * (int64_t)anc->render_transform_origin_x + (IM_ONE / 2)) >> 16);
            int64_t aoy = (int64_t)anc->absolute_rect.top + (((int64_t)ah * (int64_t)anc->render_transform_origin_y + (IM_ONE / 2)) >> 16);
            if (aox <= INT32_MIN || aox > INT32_MAX || aoy <= INT32_MIN || aoy > INT32_MAX) return false;
            im_transform t1 = im_transform_translate(-(im_fixed)aox, -(im_fixed)aoy);
            im_transform t2 = im_transform_translate((im_fixed)aox, (im_fixed)aoy);
            im_transform m1, m2;
            if (!im_transform_multiply(&acc, &t1, &m1)) return false;
            if (!im_transform_multiply(&m1, &anc->render_transform, &m2)) return false;
            if (!im_transform_multiply(&m2, &t2, &acc)) return false;
        }
        if (anc->has_transition_transform) {
            int64_t aw = (int64_t)anc->absolute_rect.right - anc->absolute_rect.left;
            int64_t ah = (int64_t)anc->absolute_rect.bottom - anc->absolute_rect.top;
            int64_t aox = (int64_t)anc->absolute_rect.left + (((int64_t)aw * (int64_t)anc->transition_origin_x + (IM_ONE / 2)) >> 16);
            int64_t aoy = (int64_t)anc->absolute_rect.top + (((int64_t)ah * (int64_t)anc->transition_origin_y + (IM_ONE / 2)) >> 16);
            if (aox <= INT32_MIN || aox > INT32_MAX || aoy <= INT32_MIN || aoy > INT32_MAX) return false;
            im_transform t1 = im_transform_translate(-(im_fixed)aox, -(im_fixed)aoy);
            im_transform t2 = im_transform_translate((im_fixed)aox, (im_fixed)aoy);
            im_transform m1, m2;
            if (!im_transform_multiply(&acc, &t1, &m1)) return false;
            if (!im_transform_multiply(&m1, &anc->transition_transform, &m2)) return false;
            if (!im_transform_multiply(&m2, &t2, &acc)) return false;
        }
    }

    *out = acc;
    return true;
}

bool im_node_device_transform(const im_node *node, im_fixed scale, im_transform *out) {
    if (!node || !out || scale <= 0) return false;
    im_transform logical;
    if (!node_logical_transform(node, &logical)) return false;
    if (scale == IM_ONE) {
        *out = logical;
        return true;
    }
    im_transform sc = im_transform_scale(scale, scale);
    return im_transform_multiply(&logical, &sc, out);
}

static im_fixed q30_128_to_fixed_floor_sat(__int128 q) {
    const int shift = IM_TR_SHIFT - 16; /* 14 */
    const __int128 step = ((__int128)1) << shift;
    __int128 f = (q >= 0) ? (q >> shift) : -(((-q) + step - 1) >> shift);
    if (f < (__int128)INT32_MIN) return INT32_MIN;
    if (f > (__int128)INT32_MAX) return INT32_MAX;
    return (im_fixed)f;
}

static im_fixed q30_128_to_fixed_ceil_sat(__int128 q) {
    const int shift = IM_TR_SHIFT - 16; /* 14 */
    const __int128 step = ((__int128)1) << shift;
    __int128 c = (q >= 0) ? ((q + step - 1) >> shift) : -((-q) >> shift);
    if (c < (__int128)INT32_MIN) return INT32_MIN;
    if (c > (__int128)INT32_MAX) return INT32_MAX;
    return (im_fixed)c;
}

bool im_node_transformed_local_rect(const im_node *node, im_rect local_rect, im_rect *out_logical) {
    if (!node || !out_logical) return false;
    if (local_rect.right <= local_rect.left || local_rect.bottom <= local_rect.top) return false;
    im_transform logical;
    if (!node_logical_transform(node, &logical)) return false;

    int64_t l_q30 = im_fixed_to_q30(local_rect.left);
    int64_t t_q30 = im_fixed_to_q30(local_rect.top);
    int64_t r_q30 = im_fixed_to_q30(local_rect.right);
    int64_t b_q30 = im_fixed_to_q30(local_rect.bottom);
    int64_t cx[4] = { l_q30, r_q30, r_q30, l_q30 };
    int64_t cy[4] = { t_q30, t_q30, b_q30, b_q30 };
    __int128 min_x = 0, max_x = 0, min_y = 0, max_y = 0;
    for (int i = 0; i < 4; i++) {
        __int128 sx = (__int128)cx[i] * logical.m11 + (__int128)cy[i] * logical.m21;
        __int128 sy = (__int128)cx[i] * logical.m12 + (__int128)cy[i] * logical.m22;
        __int128 rxf = ((sx >= 0) ? (sx >> IM_TR_SHIFT) : -(((-sx) + IM_TR_ONE - 1) >> IM_TR_SHIFT)) + logical.dx;
        __int128 rxc = ((sx >= 0) ? ((sx + IM_TR_ONE - 1) >> IM_TR_SHIFT) : -((-sx) >> IM_TR_SHIFT)) + logical.dx;
        __int128 ryf = ((sy >= 0) ? (sy >> IM_TR_SHIFT) : -(((-sy) + IM_TR_ONE - 1) >> IM_TR_SHIFT)) + logical.dy;
        __int128 ryc = ((sy >= 0) ? ((sy + IM_TR_ONE - 1) >> IM_TR_SHIFT) : -((-sy) >> IM_TR_SHIFT)) + logical.dy;
        if (i == 0 || rxf < min_x) min_x = rxf;
        if (i == 0 || rxc > max_x) max_x = rxc;
        if (i == 0 || ryf < min_y) min_y = ryf;
        if (i == 0 || ryc > max_y) max_y = ryc;
    }

    im_rect res;
    res.left = q30_128_to_fixed_floor_sat(min_x);
    res.top = q30_128_to_fixed_floor_sat(min_y);
    res.right = q30_128_to_fixed_ceil_sat(max_x);
    res.bottom = q30_128_to_fixed_ceil_sat(max_y);
    if (res.left >= res.right || res.top >= res.bottom) return false;
    *out_logical = res;
    return true;
}

bool im_node_transformed_logical_bounds(const im_node *node, im_rect *out_logical) {
    if (!node || !out_logical) return false;
    int64_t w = (int64_t)node->absolute_rect.right - (int64_t)node->absolute_rect.left;
    int64_t h = (int64_t)node->absolute_rect.bottom - (int64_t)node->absolute_rect.top;
    if (w <= 0 || h <= 0 || w > INT32_MAX || h > INT32_MAX) return false;
    im_rect local = { 0, 0, (im_fixed)w, (im_fixed)h };
    return im_node_transformed_local_rect(node, local, out_logical);
}

bool im_input_to_local(const im_node *node, im_fixed scale,
                       im_fixed dev_x, im_fixed dev_y,
                       im_fixed *out_local_x, im_fixed *out_local_y) {
    if (!node || !out_local_x || !out_local_y || scale <= 0) return false;
    im_transform dev_tr, inv;
    if (!im_node_device_transform(node, scale, &dev_tr)) return false;
    if (!im_transform_invert(&dev_tr, &inv)) return false;
    return im_transform_point(&inv, dev_x, dev_y, out_local_x, out_local_y);
}

static im_node *hit_test_recursive(im_node *node, im_fixed scale,
                                   im_fixed dev_x, im_fixed dev_y,
                                   im_fixed *out_local_x, im_fixed *out_local_y) {
    if (!node || node->visibility == IM_VIS_COLLAPSED || node->layout_overflowed ||
        !node->is_hit_test_visible || !node->is_enabled) {
        return NULL;
    }

    /* If this node's transform chain is singular, neither it nor its subtree can be hit. */
    im_transform dev_tr, inv;
    if (!im_node_device_transform(node, scale, &dev_tr)) return NULL;
    if (!im_transform_invert(&dev_tr, &inv)) return NULL;

    /* Front-to-back: visit children in reverse paint order first (even if child extends outside parent).
       For Canvas, O(N) fast-path when all Z-indices are equal; otherwise reverse stable Canvas.ZIndex order. */
    bool canvas_mixed_z = false;
    if (node->kind == IM_ELEM_CANVAS && node->child_count > 1u) {
        int32_t z0 = node->children[0]->canvas_z;
        for (uint32_t i = 1u; i < node->child_count; i++) {
            if (node->children[i]->canvas_z != z0) { canvas_mixed_z = true; break; }
        }
    }
    if (canvas_mixed_z) {
        int32_t prev_z = INT32_MAX;
        uint32_t prev_idx = UINT32_MAX;
        bool has_prev = false;
        for (uint32_t visited = 0u; visited < node->child_count; visited++) {
            uint32_t best = UINT32_MAX;
            for (uint32_t i = node->child_count; i > 0u; i--) {
                uint32_t idx = i - 1u;
                int32_t zi = node->children[idx]->canvas_z;
                if (has_prev && (zi > prev_z || (zi == prev_z && idx >= prev_idx))) continue;
                if (best == UINT32_MAX || zi > node->children[best]->canvas_z) {
                    best = idx;
                }
            }
            if (best == UINT32_MAX) break;
            im_node *hit = hit_test_recursive(node->children[best], scale, dev_x, dev_y, out_local_x, out_local_y);
            if (hit) return hit;
            prev_z = node->children[best]->canvas_z;
            prev_idx = best;
            has_prev = true;
        }
    } else {
        for (uint32_t i = node->child_count; i > 0u; i--) {
            im_node *hit = hit_test_recursive(node->children[i - 1u], scale, dev_x, dev_y, out_local_x, out_local_y);
            if (hit) return hit;
        }
    }

    int64_t lqx = 0, lqy = 0;
    if (!im_transform_point_q30(&inv, im_fixed_to_q30(dev_x), im_fixed_to_q30(dev_y), &lqx, &lqy)) return NULL;
    int64_t w_q30 = im_fixed_to_q30(node->absolute_rect.right) - im_fixed_to_q30(node->absolute_rect.left);
    int64_t h_q30 = im_fixed_to_q30(node->absolute_rect.bottom) - im_fixed_to_q30(node->absolute_rect.top);
    if (w_q30 > 0 && h_q30 > 0 && lqx >= 0 && lqx < w_q30 && lqy >= 0 && lqy < h_q30) {
        if (out_local_x || out_local_y) {
            im_fixed lx = 0, ly = 0;
            if (!im_transform_point(&inv, dev_x, dev_y, &lx, &ly)) return NULL;
            if (out_local_x) *out_local_x = lx;
            if (out_local_y) *out_local_y = ly;
        }
        return node;
    }
    return NULL;
}

im_node *im_input_hit_test(im_node *root, im_fixed scale,
                           im_fixed dev_x, im_fixed dev_y,
                           im_fixed *out_local_x, im_fixed *out_local_y) {
    if (!root || scale <= 0) return NULL;
    return hit_test_recursive(root, scale, dev_x, dev_y, out_local_x, out_local_y);
}

/* ---- Portable input router: capture, bubbling, touch contacts, and focus visual ---- */

/* Active dispatch frame linked on router->active_dispatch so tree destroy/detach
   nulls out any invalidated pointers in-place before memory is freed (zero UAF). */
typedef struct im_input_dispatch_frame {
    im_node *original_target;
    im_node **chain;
    uint32_t depth;
    struct im_input_dispatch_frame *prev;
} im_input_dispatch_frame;

static bool input_node_in_subtree(const im_node *root, const im_node *target) {
    if (!root || !target) return false;
    for (const im_node *cur = target; cur != NULL; cur = cur->parent) {
        if (cur == root) return true;
    }
    return false;
}

static bool input_node_attached(const im_tree *tree, const im_node *node) {
    if (!tree || !tree->root || !node) return false;
    const im_node *cur = node;
    while (cur->parent) cur = cur->parent;
    return cur == tree->root;
}

static void input_tree_observer(im_tree *tree, im_node *node, im_tree_obs_kind kind, IM_CONTEXT void *ctx) {
    (void)tree;
    im_input_router *r = (im_input_router *)ctx;
    if (!r || !node) return;
    bool gone = (kind == IM_TREE_OBS_DETACH || kind == IM_TREE_OBS_DESTROY);
    if (gone) {
        /* Invalidate pointers in any active bubbling frame before memory can be freed. */
        for (im_input_dispatch_frame *f = r->active_dispatch; f != NULL; f = f->prev) {
            if (f->original_target && input_node_in_subtree(node, f->original_target)) {
                f->original_target = NULL;
            }
            for (uint32_t i = 0; i < f->depth; i++) {
                if (f->chain[i] && input_node_in_subtree(node, f->chain[i])) {
                    f->chain[i] = NULL;
                }
            }
        }
        if (r->last_clicked && input_node_in_subtree(node, r->last_clicked)) {
            r->last_clicked = NULL;
        }
    }
    if (r->hovered && input_node_in_subtree(node, r->hovered)) {
        if (gone || !im_node_is_effectively_hit_test_visible(r->hovered)) {
            r->hovered = NULL;
        }
    }
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        im_pointer_contact *c = &r->contacts[i];
        if (!c->active) continue;
        bool cap_hit = c->captured && input_node_in_subtree(node, c->captured);
        bool orig_hit = c->original_target && input_node_in_subtree(node, c->original_target);
        if (!cap_hit && !orig_hit) continue;
        if (gone || (c->captured && !im_node_is_effectively_hit_test_visible(c->captured))) {
            c->active = false;
            c->captured = NULL;
            c->original_target = NULL;
            c->pointer_over = false;
        }
    }
}

bool im_input_router_init(im_input_router *router, im_tree *tree, im_focus_manager *focus, im_fixed scale) {
    if (!router || !tree || scale <= 0) return false;
    router->tree = tree;
    router->focus = focus;
    router->scale = scale;
    router->hovered = NULL;
    router->handler = NULL;
    router->handler_ctx = NULL;
    router->click_count = 0;
    router->last_clicked = NULL;
    router->alt_chord_consumed = false;
    router->active_dispatch = NULL;
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        router->contacts[i].active = false;
        router->contacts[i].device = IM_DEVICE_MOUSE;
        router->contacts[i].pointer_id = 0;
        router->contacts[i].captured = NULL;
        router->contacts[i].original_target = NULL;
        router->contacts[i].pointer_over = false;
    }
    return im_tree_add_observer(tree, input_tree_observer, router);
}

void im_input_router_destroy(im_input_router *router) {
    if (!router) return;
    if (router->tree) {
        im_tree_remove_observer(router->tree, input_tree_observer, router);
        router->tree = NULL;
    }
    router->focus = NULL;
    router->hovered = NULL;
    router->handler = NULL;
    router->handler_ctx = NULL;
    router->last_clicked = NULL;
    router->alt_chord_consumed = false;
    router->active_dispatch = NULL;
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        router->contacts[i].active = false;
        router->contacts[i].captured = NULL;
        router->contacts[i].original_target = NULL;
        router->contacts[i].pointer_over = false;
    }
}

void im_input_router_set_handler(im_input_router *router, im_input_handler_fn fn, IM_CONTEXT void *ctx) {
    if (!router) return;
    router->handler = fn;
    router->handler_ctx = ctx;
}

static im_pointer_contact *find_contact(im_input_router *r, uint32_t pointer_id) {
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        if (r->contacts[i].active && r->contacts[i].pointer_id == pointer_id) {
            return &r->contacts[i];
        }
    }
    return NULL;
}

static im_pointer_contact *alloc_contact(im_input_router *r, uint32_t pointer_id) {
    im_pointer_contact *existing = find_contact(r, pointer_id);
    if (existing) return existing;
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        if (!r->contacts[i].active) return &r->contacts[i];
    }
    return NULL;
}

static im_node *resolve_actionable_owner(im_node *hit) {
    if (!hit) return NULL;
    /* If a template child was hit, resolve up to its owning control (templated_parent). */
    im_node *cur = hit;
    while (cur->templated_parent) {
        cur = cur->templated_parent;
    }
    return cur;
}

static im_node *find_focusable_ancestor(im_node *node) {
    for (im_node *cur = node; cur != NULL; cur = cur->parent) {
        if (im_focus_is_focusable(cur)) return cur;
    }
    return NULL;
}

static bool point_inside_node(const im_node *node, im_fixed scale, im_fixed dev_x, im_fixed dev_y,
                              im_fixed *out_lx, im_fixed *out_ly) {
    if (!node || !im_node_is_effectively_visible(node) || !im_node_is_effectively_enabled(node)) return false;
    im_fixed lx = 0, ly = 0;
    if (!im_input_to_local(node, scale, dev_x, dev_y, &lx, &ly)) return false;
    if (out_lx) *out_lx = lx;
    if (out_ly) *out_ly = ly;
    im_fixed w = node->absolute_rect.right - node->absolute_rect.left;
    im_fixed h = node->absolute_rect.bottom - node->absolute_rect.top;
    return w > 0 && h > 0 && lx >= 0 && lx < w && ly >= 0 && ly < h;
}

static bool is_pointer_event(im_input_event_kind kind) {
    return kind == IM_INPUT_POINTER_MOVE || kind == IM_INPUT_POINTER_DOWN ||
           kind == IM_INPUT_POINTER_UP || kind == IM_INPUT_POINTER_WHEEL;
}

/* Bubble event from start_node up to root with unbounded depth, per-target local coordinates,
   and observer-tracked invalidation so a handler that destroys or detaches any node during
   dispatch never causes a use-after-free. */
static bool bubble_event(im_input_router *r, im_node *start_node, const im_input_event *ev,
                         im_fixed lx, im_fixed ly) {
    if (!r || !r->handler || !start_node) return false;
    uint32_t depth = 0;
    for (im_node *cur = start_node; cur != NULL; cur = cur->parent) depth++;

    im_node *stack_chain[128];
    im_node **chain = stack_chain;
    size_t heap_bytes = 0;
    if (depth > 128u) {
        if (!r->tree || !r->tree->alloc.alloc) {
            depth = 128u;
        } else {
            heap_bytes = (size_t)depth * sizeof(im_node *);
            im_node **buf = (im_node **)r->tree->alloc.alloc(r->tree->alloc.ctx, heap_bytes);
            if (buf) {
                chain = buf;
            } else {
                depth = 128u;
                heap_bytes = 0;
            }
        }
    }
    uint32_t idx = 0;
    for (im_node *cur = start_node; cur != NULL && idx < depth; cur = cur->parent) {
        chain[idx++] = cur;
    }

    im_input_dispatch_frame frame;
    frame.original_target = start_node;
    frame.chain = chain;
    frame.depth = idx;
    frame.prev = r->active_dispatch;
    r->active_dispatch = &frame;

    im_routed_event rev;
    rev.input = *ev;
    rev.original_target = start_node;
    rev.current_target = NULL;
    rev.local_x = lx;
    rev.local_y = ly;
    rev.handled = false;

    bool handled = false;
    bool ptr_ev = is_pointer_event(ev->kind);
    for (uint32_t i = 0; i < frame.depth; i++) {
        im_node *target = frame.chain[i];
        if (!target) continue;
        if (!input_node_attached(r->tree, target)) break;
        rev.original_target = frame.original_target;
        rev.current_target = target;
        if (ptr_ev && i > 0u) {
            im_fixed clx = 0, cly = 0;
            if (im_input_to_local(target, r->scale, ev->dev_x, ev->dev_y, &clx, &cly)) {
                rev.local_x = clx;
                rev.local_y = cly;
            } else {
                rev.local_x = 0;
                rev.local_y = 0;
            }
        }
        if (r->handler(&rev, r->handler_ctx) || rev.handled) {
            handled = true;
            break;
        }
    }

    r->active_dispatch = frame.prev;
    if (heap_bytes > 0u && r->tree && r->tree->alloc.free) {
        r->tree->alloc.free(r->tree->alloc.ctx, chain, heap_bytes);
    }
    return handled;
}

im_node *im_input_captured_node(const im_input_router *router, uint32_t pointer_id) {
    if (!router) return NULL;
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        if (router->contacts[i].active && router->contacts[i].pointer_id == pointer_id) {
            return router->contacts[i].captured;
        }
    }
    return NULL;
}

bool im_input_is_pressed_inside(const im_input_router *router, uint32_t pointer_id) {
    if (!router) return false;
    for (uint32_t i = 0; i < IM_INPUT_MAX_CONTACTS; i++) {
        if (router->contacts[i].active && router->contacts[i].pointer_id == pointer_id) {
            return router->contacts[i].pointer_over;
        }
    }
    return false;
}

im_input_result im_input_route(im_input_router *r, const im_input_event *ev) {
    im_input_result res = { IM_INPUT_OUTCOME_NONE, NULL, NULL, false, false };
    if (!r || !r->tree || !r->tree->root || !ev) return res;

    switch (ev->kind) {
    case IM_INPUT_DPI_CHANGED:
        if (ev->new_scale > 0) {
            r->scale = ev->new_scale;
            res.outcome = IM_INPUT_OUTCOME_DPI;
            res.handled = true;
            res.needs_repaint = true;
        }
        return res;

    case IM_INPUT_POINTER_MOVE: {
        im_pointer_contact *c = find_contact(r, ev->pointer_id);
        if (c && c->captured) {
            im_fixed lx = 0, ly = 0;
            bool inside = point_inside_node(c->captured, r->scale, ev->dev_x, ev->dev_y, &lx, &ly);
            bool changed = (c->pointer_over != inside);
            c->pointer_over = inside;
            res.original_target = c->original_target;
            res.target = c->captured;
            res.handled = bubble_event(r, c->captured, ev, lx, ly);
            res.outcome = IM_INPUT_OUTCOME_HOVER;
            res.needs_repaint = changed || res.handled;
            return res;
        }
        im_fixed lx = 0, ly = 0;
        im_node *hit = im_input_hit_test(r->tree->root, r->scale, ev->dev_x, ev->dev_y, &lx, &ly);
        if (hit && !im_node_is_effectively_enabled(hit)) hit = NULL;
        im_node *owner = resolve_actionable_owner(hit);
        if (owner && !im_node_is_effectively_enabled(owner)) owner = NULL;
        bool hover_changed = (r->hovered != owner);
        if (ev->device == IM_DEVICE_MOUSE) {
            r->hovered = owner;
        }
        res.original_target = hit;
        res.target = owner;
        if (hit) {
            res.handled = bubble_event(r, hit, ev, lx, ly);
        }
        res.outcome = IM_INPUT_OUTCOME_HOVER;
        res.needs_repaint = hover_changed || res.handled;
        return res;
    }

    case IM_INPUT_POINTER_DOWN: {
        im_fixed lx = 0, ly = 0;
        im_node *hit = im_input_hit_test(r->tree->root, r->scale, ev->dev_x, ev->dev_y, &lx, &ly);
        if (hit && !im_node_is_effectively_enabled(hit)) hit = NULL;
        im_node *owner = resolve_actionable_owner(hit);
        if (owner && !im_node_is_effectively_enabled(owner)) owner = NULL;
        res.original_target = hit;
        res.target = owner;
        if (!hit || !owner) return res;

        /* Exit access-key mode on pointer interaction. */
        if (r->focus && r->focus->access_key_mode) {
            im_focus_set_access_key_mode(r->focus, false);
        }

        if (bubble_event(r, hit, ev, lx, ly)) {
            res.handled = true;
            res.outcome = IM_INPUT_OUTCOME_PRESS;
            res.needs_repaint = true;
            return res;
        }
        /* Re-verify owner survived handler execution. */
        if (!input_node_attached(r->tree, owner) || !im_node_is_effectively_enabled(owner)) {
            return res;
        }

        im_pointer_contact *c = alloc_contact(r, ev->pointer_id);
        if (c) {
            c->active = true;
            c->device = ev->device;
            c->pointer_id = ev->pointer_id;
            c->captured = owner;
            c->original_target = hit;
            c->pointer_over = true;
        }
        if (r->focus) {
            im_node *foc = find_focusable_ancestor(owner);
            if (foc) im_focus_set(r->focus, foc, IM_FOCUS_POINTER);
        }
        res.outcome = IM_INPUT_OUTCOME_PRESS;
        res.handled = true;
        res.needs_repaint = true;
        return res;
    }

    case IM_INPUT_POINTER_UP: {
        im_pointer_contact *c = find_contact(r, ev->pointer_id);
        if (!c || !c->captured) return res;
        im_node *cap = c->captured;
        im_node *orig = c->original_target;
        bool was_over = c->pointer_over;
        im_fixed lx = 0, ly = 0;
        bool inside = point_inside_node(cap, r->scale, ev->dev_x, ev->dev_y, &lx, &ly);
        /* Release capture BEFORE firing bubbling handler so re-entrant events see clean capture state. */
        c->active = false;
        c->captured = NULL;
        c->original_target = NULL;
        c->pointer_over = false;

        res.original_target = orig;
        res.target = cap;
        /* Track cap through active dispatch so if handler destroys cap we never dereference it. */
        im_node *cap_slot[1] = { cap };
        im_input_dispatch_frame guard;
        guard.original_target = orig;
        guard.chain = cap_slot;
        guard.depth = 1u;
        guard.prev = r->active_dispatch;
        r->active_dispatch = &guard;
        bool consumed = bubble_event(r, cap, ev, lx, ly);
        r->active_dispatch = guard.prev;
        im_node *live_cap = cap_slot[0];

        if (consumed) {
            res.handled = true;
            res.outcome = IM_INPUT_OUTCOME_CANCEL;
            res.needs_repaint = true;
            return res;
        }
        if (inside && was_over && live_cap && input_node_attached(r->tree, live_cap) &&
            im_node_is_effectively_hit_test_visible(live_cap)) {
            r->click_count++;
            r->last_clicked = live_cap;
            res.outcome = IM_INPUT_OUTCOME_CLICK;
            res.handled = true;
        } else {
            res.outcome = IM_INPUT_OUTCOME_CANCEL;
            res.handled = true;
        }
        res.needs_repaint = true;
        return res;
    }

    case IM_INPUT_POINTER_CANCEL: {
        im_pointer_contact *c = find_contact(r, ev->pointer_id);
        if (!c || !c->captured) return res;
        im_node *cap = c->captured;
        im_node *orig = c->original_target;
        c->active = false;
        c->captured = NULL;
        c->original_target = NULL;
        c->pointer_over = false;
        res.original_target = orig;
        res.target = cap;
        (void)bubble_event(r, cap, ev, 0, 0);
        res.outcome = IM_INPUT_OUTCOME_CANCEL;
        res.handled = true;
        res.needs_repaint = true;
        return res;
    }

    case IM_INPUT_POINTER_WHEEL: {
        im_fixed lx = 0, ly = 0;
        im_node *hit = im_input_hit_test(r->tree->root, r->scale, ev->dev_x, ev->dev_y, &lx, &ly);
        if (hit && !im_node_is_effectively_enabled(hit)) hit = NULL;
        res.original_target = hit;
        res.target = resolve_actionable_owner(hit);
        if (hit) {
            res.handled = bubble_event(r, hit, ev, lx, ly);
        }
        res.outcome = IM_INPUT_OUTCOME_WHEEL;
        res.needs_repaint = res.handled;
        return res;
    }

    case IM_INPUT_KEY_DOWN: {
        im_node *target = (r->focus && r->focus->focused) ? r->focus->focused : r->tree->root;
        res.original_target = target;
        res.target = target;
        if (bubble_event(r, target, ev, 0, 0)) {
            res.handled = true;
            res.outcome = IM_INPUT_OUTCOME_KEY;
            res.needs_repaint = true;
            return res;
        }
        if (!r->focus) return res;

        /* Escape exits Alt access-key mode if active. */
        if (ev->key == IM_VK_ESCAPE && r->focus->access_key_mode) {
            im_focus_set_access_key_mode(r->focus, false);
            res.outcome = IM_INPUT_OUTCOME_CANCEL;
            res.handled = true;
            res.needs_repaint = true;
            return res;
        }

        /* Alt key press alone starts a standalone Alt sequence; any non-Alt key pressed while Alt
           is held marks the chord consumed so releasing Alt afterwards does not toggle access-key mode. */
        if (ev->key == IM_VK_MENU) {
            r->alt_chord_consumed = false;
            return res;
        }

        /* Alt+<alphanumeric> direct access-key activation (never consumes Alt+F4 or plain typing). */
        if ((ev->mods & IM_INPUT_MOD_ALT) && !(ev->mods & IM_INPUT_MOD_CTRL)) {
            r->alt_chord_consumed = true;
            if ((ev->key >= 'A' && ev->key <= 'Z') || (ev->key >= '0' && ev->key <= '9')) {
                char key_str[2] = { (char)ev->key, '\0' };
                im_node *act = im_focus_activate_access_key(r->focus, key_str);
                if (act) {
                    res.target = act;
                    res.outcome = IM_INPUT_OUTCOME_ACCESS_KEY;
                    res.handled = true;
                    res.needs_repaint = true;
                    return res;
                }
            }
            /* Unhandled Alt shortcuts (e.g. Alt+F4) stay unhandled so Windows DefWindowProcW handles them. */
            return res;
        }
        if (ev->mods & IM_INPUT_MOD_ALT) {
            r->alt_chord_consumed = true;
        }

        /* Tab / Shift+Tab focus traversal. */
        if (ev->key == IM_VK_TAB && !(ev->mods & (IM_INPUT_MOD_CTRL | IM_INPUT_MOD_ALT))) {
            bool forward = !(ev->mods & IM_INPUT_MOD_SHIFT);
            im_node *moved = im_focus_move_tab(r->focus, forward);
            if (moved) {
                res.target = moved;
                res.outcome = IM_INPUT_OUTCOME_FOCUS_MOVED;
                res.handled = true;
                res.needs_repaint = true;
            }
            return res;
        }

        /* Directional XYFocus arrow keys (only when XYFocusKeyboardNavigation is Enabled on container). */
        im_focus_dir dir = IM_FOCUS_DIR_NONE;
        if (ev->key == IM_VK_LEFT) dir = IM_FOCUS_DIR_LEFT;
        else if (ev->key == IM_VK_RIGHT) dir = IM_FOCUS_DIR_RIGHT;
        else if (ev->key == IM_VK_UP) dir = IM_FOCUS_DIR_UP;
        else if (ev->key == IM_VK_DOWN) dir = IM_FOCUS_DIR_DOWN;
        if (dir != IM_FOCUS_DIR_NONE && !(ev->mods & (IM_INPUT_MOD_CTRL | IM_INPUT_MOD_ALT))) {
            im_node *moved = im_focus_move_direction(r->focus, dir);
            if (moved) {
                res.target = moved;
                res.outcome = IM_INPUT_OUTCOME_FOCUS_MOVED;
                res.handled = true;
                res.needs_repaint = true;
            }
            return res;
        }
        return res;
    }

    case IM_INPUT_KEY_UP: {
        im_node *target = (r->focus && r->focus->focused) ? r->focus->focused : r->tree->root;
        res.original_target = target;
        res.target = target;
        if (bubble_event(r, target, ev, 0, 0)) {
            res.handled = true;
            res.outcome = IM_INPUT_OUTCOME_KEY;
            res.needs_repaint = true;
            return res;
        }
        /* Standalone Alt key release toggles access-key mode only when no Alt+<key> chord occurred. */
        if (ev->key == IM_VK_MENU && r->focus) {
            bool was_chord = r->alt_chord_consumed;
            r->alt_chord_consumed = false;
            if (!was_chord) {
                im_focus_set_access_key_mode(r->focus, !r->focus->access_key_mode);
                res.outcome = IM_INPUT_OUTCOME_ACCESS_KEY;
                res.handled = true;
                res.needs_repaint = true;
            }
        }
        return res;
    }

    case IM_INPUT_TEXT: {
        if (r->focus && r->focus->access_key_mode) {
            im_node *act = im_focus_feed_access_key(r->focus, ev->codepoint);
            res.target = act;
            res.outcome = IM_INPUT_OUTCOME_ACCESS_KEY;
            res.handled = true;
            res.needs_repaint = (act != NULL);
            return res;
        }
        im_node *target = (r->focus && r->focus->focused) ? r->focus->focused : NULL;
        if (!target || !input_node_attached(r->tree, target) || !im_node_is_effectively_enabled(target)) {
            return res;
        }
        res.original_target = target;
        res.target = target;
        res.handled = bubble_event(r, target, ev, 0, 0);
        res.outcome = IM_INPUT_OUTCOME_TEXT;
        res.needs_repaint = res.handled;
        return res;
    }
    }
    return res;
}

/* ---- Two-ring keyboard focus visual (ported from WinUI FocusRectManager.cpp:68-89, 161-183) ---- */

static im_fixed adjust_focus_corner(im_fixed corner, im_fixed adj_a, im_fixed adj_b) {
    /* WinUI FocusRectManager.cpp:70 preserves zero-radius square corners and adjusts
       nonzero corners by the mean of the two adjacent margin edges. */
    if (corner <= 0) return 0;
    int64_t adj = ((int64_t)adj_a + (int64_t)adj_b) / 2;
    int64_t out = (int64_t)corner - adj;
    if (out < 0) out = 0;
    if (out > INT32_MAX) out = INT32_MAX;
    return (im_fixed)out;
}

static im_fixed scale_fx(im_fixed v, im_fixed scale) {
    int64_t p = ((int64_t)v * (int64_t)scale + (IM_ONE / 2)) >> 16;
    if (p < INT32_MIN) return INT32_MIN;
    if (p > INT32_MAX) return INT32_MAX;
    return (im_fixed)p;
}

static void draw_focus_ring_rect(im_surface *local, const im_node *node, const im_palette *wp,
                                 im_rect rect_px, im_radii radii_l, im_thickness thick_l,
                                 im_fixed scale, enum im_brush_id brush) {
    im_fixed tl = scale_fx(thick_l.left, scale);
    im_fixed tt = scale_fx(thick_l.top, scale);
    im_fixed tr = scale_fx(thick_l.right, scale);
    im_fixed tb = scale_fx(thick_l.bottom, scale);
    if (tl <= 0 && tt <= 0 && tr <= 0 && tb <= 0) return;

    uint32_t ov = 0u;
    bool has_ov = im_resources_lookup_brush_override(node, wp, brush, &ov);

    if (tl == tt && tl == tr && tl == tb) {
        im_fixed half = tl / 2;
        im_radii r_mid = {
            radii_l.top_left > 0 ? (scale_fx(radii_l.top_left, scale) > half ? scale_fx(radii_l.top_left, scale) - half : 0) : 0,
            radii_l.top_right > 0 ? (scale_fx(radii_l.top_right, scale) > half ? scale_fx(radii_l.top_right, scale) - half : 0) : 0,
            radii_l.bottom_right > 0 ? (scale_fx(radii_l.bottom_right, scale) > half ? scale_fx(radii_l.bottom_right, scale) - half : 0) : 0,
            radii_l.bottom_left > 0 ? (scale_fx(radii_l.bottom_left, scale) > half ? scale_fx(radii_l.bottom_left, scale) - half : 0) : 0
        };
        if (has_ov) im_stroke_argb(local, rect_px, r_mid, tl, ov);
        else im_stroke(local, rect_px, r_mid, tl, brush);
        return;
    }

    /* Non-uniform per-edge thickness (e.g. right-only stroke): draw each positive edge strip. */
    im_radii zero_r = { 0, 0, 0, 0 };
    if (tt > 0) {
        im_rect strip = { rect_px.left, rect_px.top, rect_px.right, rect_px.top + tt };
        if (strip.bottom > rect_px.bottom) strip.bottom = rect_px.bottom;
        if (has_ov) im_fill_argb(local, strip, zero_r, ov);
        else im_fill(local, strip, zero_r, brush);
    }
    if (tb > 0) {
        im_rect strip = { rect_px.left, rect_px.bottom - tb, rect_px.right, rect_px.bottom };
        if (strip.top < rect_px.top) strip.top = rect_px.top;
        if (has_ov) im_fill_argb(local, strip, zero_r, ov);
        else im_fill(local, strip, zero_r, brush);
    }
    im_fixed mid_top = rect_px.top + (tt > 0 ? tt : 0);
    im_fixed mid_bot = rect_px.bottom - (tb > 0 ? tb : 0);
    if (mid_bot > mid_top) {
        if (tl > 0) {
            im_rect strip = { rect_px.left, mid_top, rect_px.left + tl, mid_bot };
            if (strip.right > rect_px.right) strip.right = rect_px.right;
            if (has_ov) im_fill_argb(local, strip, zero_r, ov);
            else im_fill(local, strip, zero_r, brush);
        }
        if (tr > 0) {
            im_rect strip = { rect_px.right - tr, mid_top, rect_px.right, mid_bot };
            if (strip.left < rect_px.left) strip.left = rect_px.left;
            if (has_ov) im_fill_argb(local, strip, zero_r, ov);
            else im_fill(local, strip, zero_r, brush);
        }
    }
}

bool im_input_draw_focus_visual(im_surface *surface, const im_node *node) {
    if (!surface || !surface->pixels || !node) return false;
    if (node->focus_state != IM_FOCUS_KEYBOARD) return false;
    if (!node->use_system_focus_visuals) return false;
    if (!im_node_is_effectively_visible(node)) return false;

    im_rect outer_logical;
    if (!im_node_focus_visual_bounds(node, &outer_logical)) return false;

    const im_palette *wp = &surface->palette;
    im_surface local = *surface;
    local.palette = im_resources_effective_palette(node, wp);

    im_fixed scale = local.scale > 0 ? local.scale : IM_ONE;
    im_rect outer_px = {
        scale_fx(outer_logical.left, scale),
        scale_fx(outer_logical.top, scale),
        scale_fx(outer_logical.right, scale),
        scale_fx(outer_logical.bottom, scale)
    };

    im_thickness m = node->focus_visual_margin;
    im_radii r_ctrl = node->corner_radius;
    if (!node->has_corner_radius && node->kind == IM_ELEM_BUTTON) {
        im_fixed cval[4];
        im_resources_resolve_value(node, wp, IM_VALUE_ControlCornerRadius, cval);
        r_ctrl = (im_radii){ cval[0], cval[1], cval[2], cval[3] };
    }
    im_radii r_outer_l = {
        adjust_focus_corner(r_ctrl.top_left, m.top, m.left),
        adjust_focus_corner(r_ctrl.top_right, m.top, m.right),
        adjust_focus_corner(r_ctrl.bottom_right, m.bottom, m.right),
        adjust_focus_corner(r_ctrl.bottom_left, m.bottom, m.left)
    };

    im_thickness pri = node->focus_visual_primary_thickness;
    im_thickness sec = node->focus_visual_secondary_thickness;
    bool has_pri = (pri.left > 0 || pri.top > 0 || pri.right > 0 || pri.bottom > 0);
    bool has_sec = (sec.left > 0 || sec.top > 0 || sec.right > 0 || sec.bottom > 0);

    enum im_brush_id pri_brush = node->has_focus_primary_brush
        ? node->focus_primary_brush
        : IM_BRUSH_FocusStrokeColorOuterBrush;
    enum im_brush_id sec_brush = node->has_focus_secondary_brush
        ? node->focus_secondary_brush
        : IM_BRUSH_FocusStrokeColorInnerBrush;

    bool drew = false;
    if (has_pri) {
        draw_focus_ring_rect(&local, node, wp, outer_px, r_outer_l, pri, scale, pri_brush);
        drew = true;
    }

    if (has_sec) {
        im_fixed pri_l_px = scale_fx(pri.left, scale);
        im_fixed pri_t_px = scale_fx(pri.top, scale);
        im_fixed pri_r_px = scale_fx(pri.right, scale);
        im_fixed pri_b_px = scale_fx(pri.bottom, scale);
        im_rect inner_px = {
            outer_px.left + pri_l_px,
            outer_px.top + pri_t_px,
            outer_px.right - pri_r_px,
            outer_px.bottom - pri_b_px
        };
        if (inner_px.right > inner_px.left && inner_px.bottom > inner_px.top) {
            im_radii r_inner_l = {
                adjust_focus_corner(r_outer_l.top_left, pri.top, pri.left),
                adjust_focus_corner(r_outer_l.top_right, pri.top, pri.right),
                adjust_focus_corner(r_outer_l.bottom_right, pri.bottom, pri.right),
                adjust_focus_corner(r_outer_l.bottom_left, pri.bottom, pri.left)
            };
            draw_focus_ring_rect(&local, node, wp, inner_px, r_inner_l, sec, scale, sec_brush);
            drew = true;
        }
    }
    return drew;
}
