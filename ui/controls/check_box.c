/* CheckBox_Partial.cpp, CheckBox_themeresources.xaml and AnimatedIcon.cpp of the pinned WinUI (MIT). */
#include "check_box.h"
#include "../button_internal.h"
#include "../curve.h"
#include "../check_mark.h"
#include "layer.h"
#include "text.h"

const char *im_template_check_box(void) { return IM_CHECK_BOX_TEMPLATE_KEY; }

static im_fixed px(im_fixed units, im_fixed scale) { return (im_fixed)(((int64_t)units * scale + IM_ONE / 2) / IM_ONE); }
static im_fixed whole(im_fixed v) { return (im_fixed)((v + IM_ONE / 2) & ~(IM_ONE - 1)); }
static im_fixed most(im_fixed a, im_fixed b) { return a > b ? a : b; }

/* ---- The mark ---- */

/* A picture of the drawing: where the pointer is, and three times the state. The states of a box that is disabled show those of one at rest. */
enum { AT_REST, POINTED, PRESSED, PLACES };

static uint8_t im_state_picture(const im_button *btn) {
    const im_button_state state = im_button_visual_state(btn);
    return (uint8_t)(btn->check * PLACES + (state == IM_PRESSED ? PRESSED : state == IM_HOVER ? POINTED : AT_REST));
}

/* The frames of 1/60 s from one picture to another, as the markers of the drawing name them, or 0 where it has no way and WinUI cuts. */
static uint32_t frames(uint8_t from, uint8_t to) {
    const unsigned was = from / PLACES, is = to / PLACES, at = from % PLACES, next = to % PLACES;
    if (was == IM_BUTTON_INDETERMINATE || is == IM_BUTTON_INDETERMINATE) return 0u;
    if (was == is) return at != PRESSED && at != next ? 4u : 0u;
    if (at != next && at != PRESSED) return 0u;
    if (is == IM_BUTTON_OFF) return 4u;
    return at == PRESSED && next == PRESSED ? 9u : 19u;
}

static uint32_t step_ms(uint8_t from, uint8_t to) { return frames(from, to) * 1000u / 60u; }

/* AnimatedIcon::TransitionAndUpdateStates: a step, or a cut. */
static void go(im_check_box_mark *mark, uint8_t to, bool still, uint32_t now_ms) {
    mark->from = mark->to;
    mark->to = to;
    mark->began_ms = now_ms;
    mark->moves = !still && mark->drawn && step_ms(mark->from, to) >= 20u;
}

static void next_in_line(im_check_box_mark *mark, uint32_t now_ms) {
    const uint8_t to = mark->queue[0];
    mark->waiting--;
    for (uint8_t i = 0; i < mark->waiting; i++) mark->queue[i] = mark->queue[i + 1];
    go(mark, to, false, now_ms);
}

/* What has ended by now is over, and what waited for it begins where it ended. */
static void catch_up(im_check_box_mark *mark, bool still, uint32_t now_ms) {
    if (still) {
        if (mark->waiting) mark->to = mark->queue[mark->waiting - 1];
        mark->waiting = 0;
        mark->moves = false;
    }
    while (mark->moves || mark->waiting) {
        const uint32_t length = step_ms(mark->from, mark->to);
        if (mark->moves && now_ms - mark->began_ms < length) return;
        const uint32_t end = mark->moves ? mark->began_ms + length : now_ms;
        mark->moves = false;
        if (mark->waiting) next_in_line(mark, end);
    }
}

/* AnimatedIcon::OnStatePropertyChanged: the last state before a picture is the one that counts, and its step begins with that picture. */
static void on_shown(im_button *btn, uint32_t now_ms) {
    im_check_box *box = (im_check_box *)btn;
    (void)now_ms;
    box->mark.wish = im_state_picture(btn);
    box->mark.wished = true;
}

/* AnimatedIcon::OnLayoutUpdatedAfterStateChanged */
static void take_wish(im_check_box_mark *mark, bool still, uint32_t now_ms) {
    if (!mark->wished) return;
    mark->wished = false;
    if (mark->wish == (mark->waiting ? mark->queue[mark->waiting - 1] : mark->to)) return;
    if (!mark->moves) {
        go(mark, mark->wish, still, now_ms);
        return;
    }
    if (mark->waiting == sizeof mark->queue) next_in_line(mark, now_ms);
    mark->queue[mark->waiting++] = mark->wish;
}

static bool other_state(uint8_t a, uint8_t b) { return a / PLACES != b / PLACES; }

/* What is seen of the mark. Turning on draws it from its beginning, turning off takes it away from there. */
static im_check_mark mark_at(const im_check_box_mark *way, uint32_t now_ms) {
    const unsigned is = way->to / PLACES;
    im_check_mark mark = {.to = is == IM_BUTTON_OFF ? 0 : IM_ONE, .mixed = is == IM_BUTTON_INDETERMINATE};
    if (!way->moves || !other_state(way->from, way->to)) return mark;
    const uint32_t length = frames(way->from, way->to) * 1000u;
    uint32_t gone = (now_ms - way->began_ms) * 60u + 50u; /* the marker of a way stands a twentieth of a frame behind its picture */
    if (gone > length) gone = length;
    if (is == IM_BUTTON_ON) mark.to = im_spline_lerp_fixed_ratio(0, IM_ONE, 36045, 0, 0, IM_ONE, gone, length);
    else mark = (im_check_mark){.from = (im_fixed)((int64_t)IM_ONE * gone / length), .to = IM_ONE};
    return mark;
}

/* ---- Those above and below ---- */

void im_check_box_count(const im_check_box *box, uint32_t *out_on, uint32_t *out_all) {
    uint32_t on = 0u, all = 0u;
    for (const im_check_box *c = box ? box->first_child : NULL; c; c = c->next_sibling, all++) on += c->button.check == IM_BUTTON_ON;
    if (out_on) *out_on = on;
    if (out_all) *out_all = all;
}

static im_button_check of_children(const im_check_box *box) {
    const im_button_check first = box->first_child ? box->first_child->button.check : box->button.check;
    for (const im_check_box *c = box->first_child; c; c = c->next_sibling)
        if (c->button.check != first) return IM_BUTTON_INDETERMINATE;
    return first;
}

enum { ROUNDS = 16 }; /* two callbacks that never agree do not hold the window */

/* A change that the words themselves, or whoever hears them, bring about is counted after them, so the last count is what stays. */
static void tell_count(im_check_box *box) {
    im_button *btn = &box->button;
    if (box->counting) {
        box->recount = true;
        return;
    }
    im_button_guard g;
    im_button_enter(btn, &g);
    box->counting = box->recount = true;
    for (int rounds = 0; box->recount && rounds < ROUNDS; rounds++) {
        box->recount = false;
        if (!box->on_count || !btn->peer_tree || btn->peer_id == IM_PEER_NONE) break;
        char text[IM_CHECK_BOX_COUNT_TEXT] = {0};
        uint32_t on, all;
        size_t len = 0u;
        im_check_box_count(box, &on, &all);
        box->on_count(box, on, all, text, sizeof text, box->on_count_ctx);
        if (g.destroyed) break;
        if (box->recount || !btn->peer_tree || btn->peer_id == IM_PEER_NONE) continue;
        while (len + 1u < sizeof text && text[len]) len++;
        (void)im_peer_set_help_text(btn->peer_tree, btn->peer_id, text, len);
        if (g.destroyed) break;
    }
    if (im_button_leave(btn, &g)) box->counting = box->recount = false;
}

/* Something below the box changed: it takes the state that they make, and so do those above it. */
static void take_from_children(im_check_box *box, uint32_t now_ms) {
    while (box && !box->busy) {
        im_button_guard g;
        im_button_enter(&box->button, &g);
        (void)im_button_change_check(&box->button, of_children(box), now_ms, false);
        if (!g.destroyed) tell_count(box);
        if (!im_button_leave(&box->button, &g)) return;
        box = box->parent;
    }
}

static im_button_check next_check(const im_button *btn) {
    const im_check_box *box = (const im_check_box *)btn;
    if (!box->first_child) {
        if (btn->check == IM_BUTTON_OFF) return IM_BUTTON_ON;
        return btn->check == IM_BUTTON_ON && btn->three_state ? IM_BUTTON_INDETERMINATE : IM_BUTTON_OFF;
    }
    im_button_check next = btn->check;
    for (const im_check_box *c = box->first_child; c; c = c->next_sibling) {
        if (!im_button_is_enabled(&c->button)) continue;
        if (c->button.check != IM_BUTTON_OFF) return IM_BUTTON_OFF;
        next = IM_BUTTON_ON;
    }
    return next;
}

/* Whether a state is on its way down to this box, but not at it: what is set here now is set by a callback, and stays. */
static bool set_on_the_way(const im_check_box *box) {
    for (const im_check_box *c = box; c->parent; c = c->parent)
        if (c->parent->busy && c->parent->giving != c) return true;
    return false;
}

static void keep(im_check_box *box, bool kept) {
    box->kept = kept;
    for (im_check_box *c = box->first_child; c; c = c->next_sibling) keep(c, kept);
}

/* Give a state to all below. A callback may end any of them, put it elsewhere, give one a state of its own, which it keeps, or ask for another
   state for all, which is then given after this one. */
static bool give_to_children(im_check_box *box, im_button_check check, uint32_t now_ms, bool by_peer) {
    if (check == IM_BUTTON_INDETERMINATE) return true; /* only they can make it so */
    if (box->busy) {
        box->again = true;
        box->again_as = check;
        return true;
    }
    im_button_guard g;
    im_button_enter(&box->button, &g);
    bool outer = true;
    for (const im_check_box *above = box->parent; above; above = above->parent) outer &= !above->busy;
    box->busy = true;
    for (int rounds = 0; rounds < ROUNDS; rounds++) {
        if (outer || box->again) for (im_check_box *c = box->first_child; c; c = c->next_sibling) keep(c, false);
        box->again = false;
        for (im_check_box *c = box->first_child; c; c = box->walk) {
            box->walk = c->next_sibling;
            if (c->kept || !im_button_is_enabled(&c->button)) continue;
            box->giving = c;
            im_button_set_check(&c->button, check, now_ms);
            if (g.destroyed) break;
        }
        if (g.destroyed || !box->again) break;
        check = box->again_as;
    }
    if (!g.destroyed) {
        box->walk = NULL;
        box->giving = NULL;
        box->busy = box->again = false;
        (void)im_button_change_check(&box->button, of_children(box), now_ms, by_peer);
    }
    if (!g.destroyed) tell_count(box);
    return im_button_leave(&box->button, &g);
}

static bool change(im_button *btn, im_button_check check, uint32_t now_ms, bool by_peer) {
    im_check_box *box = (im_check_box *)btn;
    im_button_guard g;
    im_button_enter(btn, &g);
    const im_button_check before = btn->check;
    if (set_on_the_way(box) && !(box->first_child && check == IM_BUTTON_INDETERMINATE)) keep(box, true);
    if (box->first_child) (void)give_to_children(box, check, now_ms, by_peer);
    else (void)im_button_change_check(btn, check, now_ms, by_peer);
    if (!g.destroyed && btn->check != before) take_from_children(box->parent, now_ms);
    return im_button_leave(btn, &g);
}

static const im_button_maker check_box_maker = { next_check, change, on_shown };

static void leave_parent(im_check_box *box) {
    im_check_box *parent = box->parent;
    if (!parent) return;
    im_check_box **link = &parent->first_child;
    while (*link != box) link = &(*link)->next_sibling;
    *link = box->next_sibling;
    if (parent->walk == box) parent->walk = box->next_sibling;
    if (parent->giving == box) parent->giving = NULL;
    box->kept = false;
    box->parent = box->next_sibling = NULL;
}

bool im_check_box_set_parent(im_check_box *box, im_check_box *parent, uint32_t now_ms) {
    if (!box) return false;
    for (const im_check_box *above = parent; above; above = above->parent)
        if (above == box) return false;
    im_check_box *before = box->parent;
    if (before == parent) return true;
    leave_parent(box);
    if (parent) {
        im_check_box **link = &parent->first_child;
        while (*link) link = &(*link)->next_sibling;
        *link = box;
        box->parent = parent;
    }
    im_button_guard g;
    im_button_enter(&box->button, &g);
    take_from_children(before, now_ms);
    if (im_button_leave(&box->button, &g)) take_from_children(box->parent, now_ms);
    return true;
}

/* ---- The box ---- */

void im_check_box_init(im_check_box *ctl, const im_palette *palette) {
    if (!ctl) return;
    *ctl = (im_check_box){.text_scale = IM_ONE};
    im_button_init_kind(&ctl->button, IM_BUTTON_KIND_CHECK, IM_BUTTON, palette);
    ctl->button.maker = &check_box_maker;
}

bool im_check_box_activate(im_check_box *ctl, uint32_t now_ms) {
    return ctl && im_button_click(&ctl->button, now_ms);
}

void im_check_box_destroy(im_check_box *box) {
    if (!box) return;
    im_check_box *parent = box->parent;
    leave_parent(box);
    while (box->first_child) leave_parent(box->first_child);
    box->walk = NULL;
    box->giving = NULL;
    box->busy = box->again = box->counting = box->recount = false;
    box->mark = (im_check_box_mark){0};
    im_button_guard g; /* whoever hears that the peer is gone may end the one above */
    if (parent) im_button_enter(&parent->button, &g);
    im_button_destroy(&box->button);
    if (parent && im_button_leave(&parent->button, &g)) take_from_children(parent, 0u);
}

void im_check_box_attach_node(im_check_box *box, im_node *node, const im_palette *window_palette) {
    if (!box) return;
    im_button_attach_node(&box->button, node, window_palette);
    im_fixed margin[4];
    im_engine_resources_resolve_value(node, window_palette, IM_VALUE_CheckBoxFocusVisualMargin, margin);
    im_engine_node_set_focus_margin(node, margin);
}

bool im_check_box_set_label(im_check_box *box, const im_font *font, const char *utf8, size_t len) {
    return box && im_button_set_label(&box->button, font, utf8, len);
}

void im_check_box_set_text_scale(im_check_box *box, im_fixed text_scale) {
    if (box && text_scale > 0) box->text_scale = text_scale;
}

bool im_check_box_set_density(im_check_box *box, int density) {
    if (!box || density < 0 || density > 1) return false;
    box->density = density;
    return true;
}

void im_check_box_set_check(im_check_box *box, im_button_check check, uint32_t now_ms) {
    if (box) im_button_set_check(&box->button, check, now_ms);
}

im_button_check im_check_box_check(const im_check_box *box) { return box ? box->button.check : IM_BUTTON_OFF; }

/* CheckBox::OnKeyDownInternal, after the key was given to the button: another key ends a press there. */
static bool set_by_key(im_check_box *box, const im_input_event *ev, uint32_t now_ms, bool *out_repaint) {
    im_button *btn = &box->button;
    if (ev->kind != IM_INPUT_KEY_DOWN || btn->three_state || !im_button_is_enabled(btn) || (ev->key != IM_VK_ADD && ev->key != IM_VK_SUBTRACT)) return false;
    const im_button_check to = ev->key == IM_VK_ADD ? IM_BUTTON_ON : IM_BUTTON_OFF;
    if (out_repaint && (btn->check != to || btn->pressed)) *out_repaint = true;
    im_button_release(btn, now_ms);
    im_button_set_check(btn, to, now_ms);
    return true;
}

bool im_check_box_handle_event(im_check_box *box, const im_input_event *ev, im_rect bounds, im_fixed scale, im_focus_manager *focus,
                               uint32_t now_ms, bool *out_repaint) {
    if (out_repaint) *out_repaint = false;
    if (!box || !ev) return false;
    im_button_guard g;
    im_button_enter(&box->button, &g);
    const bool taken = im_button_handle_event(&box->button, ev, bounds, scale, focus, now_ms, out_repaint);
    if (!im_button_leave(&box->button, &g)) return true;
    return set_by_key(box, ev, now_ms, out_repaint) || taken;
}

bool im_check_box_next_delay_ms(const im_check_box *box, uint32_t now_ms, uint32_t *out_delay_ms) {
    if (!box || !out_delay_ms) return false;
    const bool still = box->button.reduced_motion, has = im_button_next_delay_ms(&box->button, now_ms, out_delay_ms);
    im_check_box_mark mark = box->mark;
    catch_up(&mark, still, now_ms);
    /* A step from one place of the pointer to another shows nothing: only what waits for its end is worth a picture. */
    bool seen = mark.wished && mark.drawn && !still && other_state(mark.wish, mark.to), waits = false;
    if (mark.moves) seen |= other_state(mark.from, mark.to);
    for (uint8_t i = 0; i < mark.waiting; i++) waits |= other_state(mark.queue[i], mark.to);
    if (!seen && !waits) return has;
    const uint32_t delay = seen ? 16u : mark.began_ms + step_ms(mark.from, mark.to) - now_ms;
    if (!has || *out_delay_ms > delay) *out_delay_ms = delay;
    return true;
}

/* ---- Its place and its picture ---- */

typedef struct check_place {
    im_palette palette;
    im_fixed size, padding[4], font_size;
    im_text_layout text;
    im_text_style style;
    bool has_text;
} check_place;

/* Lay the label out in the room beside the box. False without memory. */
static bool place(const im_check_box *box, const im_palette *surface_palette, im_allocator alloc, im_fixed width, im_fixed scale, check_place *out) {
    const im_button *btn = &box->button;
    if (!im_engine_states_palette(&btn->sm, &out->palette)) out->palette = *surface_palette;
    out->size = px(im_value(&out->palette, IM_VALUE_CheckBoxSize)[0], scale);
    for (int i = 0; i < 4; i++) out->padding[i] = whole(px(im_value(&out->palette, IM_VALUE_CheckBoxPadding)[i], scale));
    size_t len = 0u;
    const char *label = im_button_shown_label(btn, &len);
    out->has_text = btn->font && label && len;
    if (!out->has_text) return true;
    const im_fixed room = width - out->size - out->padding[0] - out->padding[2];
    const bool rtl = im_engine_node_is_rtl(btn->node);
    out->style = (im_text_style){.font = btn->font, .font_size = px(px(im_value(&out->palette, IM_VALUE_ControlContentThemeFontSize)[0], box->text_scale), scale),
        .max_width = width > 0 ? most(room, IM_ONE) : 0, .align = rtl ? IM_TEXT_ALIGN_RIGHT : IM_TEXT_ALIGN_LEFT, .wrap = IM_TEXT_WRAP, .kerning = true,
        .base_dir = rtl ? IM_BIDI_BASE_RTL : IM_BIDI_BASE_LTR};
    return im_text_layout_build(&out->text, alloc, label, len, &out->style);
}

bool im_check_box_measure(const im_check_box *box, im_allocator alloc, im_fixed max_width, im_fixed scale, im_fixed *out_width, im_fixed *out_height) {
    if (!box || scale <= 0 || !out_width || !out_height) return false;
    check_place p;
    im_palette palette;
    if (!im_engine_states_palette(&box->button.sm, &palette) || !place(box, &palette, alloc, px(max_width, scale), scale, &p)) return false;
    im_fixed width = p.size, height = p.size;
    if (p.has_text) {
        width += p.padding[0] + p.text.width + p.padding[2];
        height = most(height, p.padding[1] + p.text.height + p.padding[3]);
        im_text_layout_destroy(&p.text);
    }
    /* Up to a whole pixel, or the last letter would not have its room. */
    width = (im_fixed)(((int64_t)width + IM_ONE - 1) / IM_ONE * IM_ONE);
    height = (im_fixed)(((int64_t)height + IM_ONE - 1) / IM_ONE * IM_ONE);
    *out_width = most((im_fixed)(((int64_t)width * IM_ONE + scale - 1) / scale), im_value(&p.palette, IM_VALUE_CheckBoxMinWidth)[0]);
    *out_height = most((im_fixed)(((int64_t)height * IM_ONE + scale - 1) / scale), im_value(&p.palette, IM_VALUE_CheckBoxHeight)[0]);
    return true;
}

static uint32_t color_of(const im_check_box *box, const char *part, const char *property, uint32_t now_ms) {
    return im_engine_states_sample_color(&box->button.sm, part, property, now_ms, 0u);
}

static bool draw_label(const im_check_box *box, im_surface *surface, im_rect bounds, im_allocator alloc, check_place *p, uint32_t now_ms) {
    const bool mirror = im_engine_node_is_rtl(box->button.node);
    const im_fixed room = bounds.right - bounds.left - p->size - p->padding[0] - p->padding[2];
    const im_fixed left = mirror ? bounds.right - p->size - p->padding[0] - room : bounds.left + p->size + p->padding[0];
    /* WinUI gives the text a whole number of pixels and has what that adds above it, so the lines fall on the pixels that they have there. */
    const im_fixed top = bounds.top + p->padding[1] + ((IM_ONE - (p->text.height & (IM_ONE - 1))) & (IM_ONE - 1));
    p->style.color = color_of(box, "ContentPresenter", "Foreground", now_ms);
    if (room <= 0) return true;
    im_layer_ctx own;
    /* A letter may reach beyond its advance, so a label that comes near the edge is cut there too. */
    const bool cut = p->text.height > bounds.bottom - top || p->text.width + p->style.font_size / 4 > room, own_layers = cut && !surface->layers;
    if (own_layers && !im_layer_init(&own, surface, alloc, 0u)) return false;
    bool ok = !cut || im_layer_push_clip_rect(surface->layers, bounds);
    if (ok) {
        /* A contrast theme lays a plate of its own under each line. */
        for (uint32_t i = 0; p->palette.theme == IM_THEME_HIGH_CONTRAST && i < p->text.line_count; i++) {
            const im_text_line *line = &p->text.lines[i];
            im_text_plate(surface, (im_rect){left + line->x, top + line->y, left + line->x + line->width, top + line->y + line->height});
        }
        ok = im_text_layout_draw(surface, alloc, &p->text, &p->style, left, top);
        if (cut) im_layer_pop_clip(surface->layers);
    }
    if (own_layers) im_layer_destroy(&own);
    return ok;
}

bool im_check_box_draw(im_check_box *box, im_surface *surface, im_rect bounds, im_allocator alloc, uint32_t now_ms) {
    if (!box || !surface || surface->scale <= 0) return false;
    const bool still = box->button.reduced_motion;
    catch_up(&box->mark, still, now_ms);
    take_wish(&box->mark, still, now_ms);
    box->mark.drawn = true;
    check_place p;
    const bool placed = place(box, &surface->palette, alloc, bounds.right - bounds.left, surface->scale, &p);
    im_rect square = {.top = bounds.top + whole((bounds.bottom - bounds.top - p.size) / 2)};
    square.left = im_engine_node_is_rtl(box->button.node) ? bounds.right - p.size : bounds.left;
    square.right = square.left + p.size;
    square.bottom = square.top + p.size;
    im_fixed corner[4];
    im_engine_resources_resolve_value(box->button.node, &p.palette, IM_VALUE_ControlCornerRadius, corner);
    const im_fixed round = px(corner[0], surface->scale), edge = px(im_value(&p.palette, IM_VALUE_CheckBoxBorderThickness)[0], surface->scale);
    im_check_square_draw(surface, square, round, edge, color_of(box, "NormalRectangle", "Fill", now_ms), color_of(box, "NormalRectangle", "Stroke", now_ms));
    bool ok = im_check_mark_draw(surface, alloc, square, mark_at(&box->mark, now_ms), color_of(box, "CheckGlyph", "Foreground", now_ms)) && placed;
    if (placed && p.has_text) {
        ok = draw_label(box, surface, bounds, alloc, &p, now_ms) && ok;
        im_text_layout_destroy(&p.text);
    }
    if (im_engine_node_shows_focus_visual(box->button.node)) (void)im_engine_input_draw_focus_visual(surface, box->button.node);
    return ok;
}

/* ---- Automation ---- */

im_peer_result im_check_box_create_peer(im_check_box *box, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!box || !out_id) return IM_PEER_ERR_INVALID;
    im_button_guard g;
    im_button_enter(&box->button, &g);
    const im_peer_result r = im_button_create_peer(&box->button, tree, parent, out_id);
    if (r == IM_PEER_OK && !g.destroyed) tell_count(box);
    (void)im_button_leave(&box->button, &g);
    if (r != IM_PEER_OK || im_peer_is_alive(tree, *out_id)) return r;
    *out_id = IM_PEER_NONE;
    return IM_PEER_ERR_REMOVED;
}
