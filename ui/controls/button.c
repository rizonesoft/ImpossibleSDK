/* Impossible UI: the button in its four kinds. Portable. The sources it is ported from are named in button.h. */
#include "button_internal.h"
#include "command.h"
#include "layer.h"
#include "text.h"

static im_fixed btn_scaled(im_fixed value, im_fixed scale) {
    return (im_fixed)(((int64_t)value * scale + IM_ONE / 2) >> 16);
}

/* A border is a whole number of pixels, as WinUI's layout rounding makes it. */
static im_fixed btn_whole(im_fixed value) {
    return (value + IM_ONE / 2) & ~(IM_ONE - 1);
}

static im_engine_template_id style_to_template(im_button_style style) {
    switch (style) {
    case IM_BUTTON_ACCENT: return IM_ENGINE_TEMPLATE_BUTTON_ACCENT;
    case IM_BUTTON_SUBTLE: return IM_ENGINE_TEMPLATE_BUTTON_SUBTLE;
    case IM_BUTTON:
    default:               return IM_ENGINE_TEMPLATE_BUTTON;
    }
}

static const char *state_to_name(im_button_state st) {
    switch (st) {
    case IM_HOVER:    return "PointerOver";
    case IM_PRESSED:  return "Pressed";
    case IM_DISABLED: return "Disabled";
    case IM_REST:
    default:          return "Normal";
    }
}

static bool rect_contains_point(im_rect r, im_fixed x, im_fixed y) {
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}

static im_fixed dev_to_logical(im_fixed dev, im_fixed scale) {
    if (scale <= 0) return dev;
    return (im_fixed)(((int64_t)dev << 16) / (int64_t)scale);
}

void im_button_geometry(const im_surface *surface, im_rect bounds, bool under_border,
    im_rect *fill_rect, im_radii *fill_radii, im_radii *stroke_radii, im_fixed *thickness) {
    const im_fixed *corner = im_value(&surface->palette, IM_VALUE_ControlCornerRadius);
    im_fixed thick = btn_whole(btn_scaled(im_value(&surface->palette, IM_VALUE_ButtonBorderThemeThickness)[0], surface->scale));
    im_radii corners = {
        btn_scaled(corner[0], surface->scale), btn_scaled(corner[1], surface->scale),
        btn_scaled(corner[2], surface->scale), btn_scaled(corner[3], surface->scale)
    };
    im_fixed in = under_border ? 0 : thick;
    *fill_rect = im_inset(bounds, in);
    *fill_radii = im_grow(corners, under_border ? thick / 2 : -thick / 2);
    *stroke_radii = corners;
    *thickness = thick;
}

void im_button_border_edges_for_node(const im_surface *surface, const struct im_node *node, const im_palette *window_palette,
    im_fixed out_edges[4]) {
    if (!surface || !out_edges) return;
    im_fixed bthick[4];
    const im_palette *wp = window_palette ? window_palette : &surface->palette;
    im_engine_resources_resolve_value(node, wp, IM_VALUE_ButtonBorderThemeThickness, bthick);
    for (int i = 0; i < 4; i++) {
        out_edges[i] = btn_whole(btn_scaled(bthick[i], surface->scale));
        if (out_edges[i] < 0) out_edges[i] = 0;
    }
}

void im_button_geometry_for_node(const im_surface *surface, const struct im_node *node, const im_palette *window_palette,
    im_rect bounds, bool under_border, im_rect *fill_rect, im_radii *fill_radii, im_radii *stroke_radii, im_fixed *thickness) {
    im_fixed corner[4], edges[4];
    const im_palette *wp = window_palette ? window_palette : &surface->palette;
    im_engine_resources_resolve_value(node, wp, IM_VALUE_ControlCornerRadius, corner);
    im_button_border_edges_for_node(surface, node, wp, edges);
    im_fixed thick = edges[0];
    im_radii corners = {
        btn_scaled(corner[0], surface->scale), btn_scaled(corner[1], surface->scale),
        btn_scaled(corner[2], surface->scale), btn_scaled(corner[3], surface->scale)
    };
    if (under_border) {
        *fill_rect = bounds;
    } else {
        im_rect fr = { bounds.left + edges[0], bounds.top + edges[1], bounds.right - edges[2], bounds.bottom - edges[3] };
        if (fr.right < fr.left) fr.right = fr.left;
        if (fr.bottom < fr.top) fr.bottom = fr.top;
        *fill_rect = fr;
    }
    *fill_radii = im_grow(corners, under_border ? thick / 2 : -thick / 2);
    *stroke_radii = corners;
    *thickness = thick;
}

/* Draw a settled button through the compiled WinUI template state machine (no duplicate brush table). */
void im_draw_button(im_surface *surface, im_rect bounds, im_button_style style, im_button_state state) {
    if (!surface) return;
    im_engine_state sm;
    im_engine_states_init(&sm, style_to_template(style), &surface->palette);
    im_engine_states_set_reduced_motion(&sm, true, 0u);
    (void)im_engine_states_go_to(&sm, state_to_name(state), 0u);
    im_engine_states_draw_button(&sm, surface, bounds, 0u);
}

void im_draw_button_for_node(im_surface *surface, const struct im_node *node, const im_palette *window_palette,
    im_rect bounds, im_button_style style, im_button_state state) {
    if (!surface) return;
    const im_palette *wp = window_palette ? window_palette : &surface->palette;
    im_engine_state sm;
    im_engine_states_init(&sm, style_to_template(style), wp);
    if (node || window_palette) {
        im_engine_states_set_resource_context(&sm, node, wp);
    }
    im_engine_states_set_reduced_motion(&sm, true, 0u);
    (void)im_engine_states_go_to(&sm, state_to_name(state), 0u);
    im_engine_states_draw_button(&sm, surface, bounds, 0u);
}

/* The template of a button as it is: the default button of a scope borrows the accent style. */
static im_engine_template_id template_of(const im_button *btn) {
    if (btn->kind == IM_BUTTON_KIND_TOGGLE) return IM_ENGINE_TEMPLATE_TOGGLE_BUTTON;
    if (btn->kind == IM_BUTTON_KIND_HYPERLINK) return IM_ENGINE_TEMPLATE_HYPERLINK_BUTTON;
    if (btn->kind == IM_BUTTON_KIND_CHECK) return IM_ENGINE_TEMPLATE_CHECK_BOX;
    if (btn->style == IM_BUTTON && btn->drawn_as_default) return IM_ENGINE_TEMPLATE_BUTTON_ACCENT;
    if (btn->style == IM_BUTTON && btn->kind == IM_BUTTON_KIND_REPEAT) return IM_ENGINE_TEMPLATE_REPEAT_BUTTON;
    return style_to_template(btn->style);
}

/* The kinds that are on or off. */
static bool has_check(const im_button *btn) { return btn->kind == IM_BUTTON_KIND_TOGGLE || btn->kind == IM_BUTTON_KIND_CHECK; }

static const char *visual_state_name(const im_button *btn) {
    static const char *const box[3][4] = {
        { "UncheckedNormal", "UncheckedPointerOver", "UncheckedPressed", "UncheckedDisabled" },
        { "CheckedNormal", "CheckedPointerOver", "CheckedPressed", "CheckedDisabled" },
        { "IndeterminateNormal", "IndeterminatePointerOver", "IndeterminatePressed", "IndeterminateDisabled" }
    };
    static const char *const checked[2][4] = {
        { "Checked", "CheckedPointerOver", "CheckedPressed", "CheckedDisabled" },
        { "Indeterminate", "IndeterminatePointerOver", "IndeterminatePressed", "IndeterminateDisabled" }
    };
    im_button_state state = im_button_visual_state(btn);
    if (btn->kind == IM_BUTTON_KIND_CHECK) return box[btn->check][state];
    if (btn->kind == IM_BUTTON_KIND_TOGGLE && btn->check != IM_BUTTON_OFF) {
        return checked[btn->check == IM_BUTTON_INDETERMINATE][state];
    }
    return state_to_name(state);
}

static bool sync_visual_state(im_button *btn, uint32_t now_ms) {
    const char *name = visual_state_name(btn);
    if (name == btn->shown_state) return false;
    btn->shown_state = name;
    if (btn->maker) btn->maker->shown(btn, now_ms);
    return im_engine_states_go_to(&btn->sm, name, now_ms);
}

/* Take the template of another kind or style, in the state the button is in, without a transition. */
static void take_template(im_button *btn) {
    im_palette palette;
    if (!im_engine_states_palette(&btn->sm, &palette)) return;
    im_engine_states_init(&btn->sm, template_of(btn), &palette);
    if (btn->node || btn->has_window_palette) {
        im_engine_states_set_resource_context(&btn->sm, btn->node, btn->has_window_palette ? &btn->window_palette : NULL);
    }
    im_engine_states_set_reduced_motion(&btn->sm, btn->reduced_motion, 0u);
    btn->shown_state = NULL;
    (void)sync_visual_state(btn, 0u);
}

static void tell_peer_kind(im_button *btn);

void im_button_enter(im_button *btn, im_button_guard *g) {
    g->destroyed = false;
    g->outer = btn->in_callback_destroyed;
    btn->in_callback_destroyed = &g->destroyed;
}

bool im_button_leave(im_button *btn, im_button_guard *g) {
    if (g->destroyed) {
        if (g->outer) *g->outer = true;
        return false;
    }
    btn->in_callback_destroyed = g->outer;
    return true;
}

static bool has_peer(const im_button *btn) {
    return btn->peer_tree && btn->peer_id != IM_PEER_NONE;
}

static bool valid_utf8(const char *utf8, size_t len, bool controls) {
    for (size_t i = 0u; i < len;) {
        uint32_t cp = 0u;
        size_t used = im_utf8_decode(utf8 + i, len - i, &cp);
        if (used == 0u || (cp == 0xFFFDu && used != 3u)) return false;
        if (!controls && (cp < 0x20u || (cp >= 0x7Fu && cp < 0xA0u))) return false;
        i += used;
    }
    return true;
}

static size_t text_length(const char *s) {
    size_t n = 0u;
    while (s && s[n]) n++;
    return n;
}

/* The text and the symbol that the button shows: the program's own, or the command's. */
const char *im_button_shown_label(const im_button *btn, size_t *len) {
    if (btn->label || !btn->command) {
        *len = btn->label_len;
        return btn->label;
    }
    *len = text_length(btn->command->label);
    return btn->command->label;
}

static im_icon_id shown_icon(const im_button *btn) {
    if (btn->icon != IM_ICON_NONE || !btn->command) return btn->icon;
    return btn->command->icon;
}

static void tell_peer_text(im_button *btn) {
    if (!has_peer(btn)) return;
    size_t len = 0u;
    const char *label = im_button_shown_label(btn, &len);
    (void)im_peer_set_content(btn->peer_tree, btn->peer_id, label && len ? label : "", len); /* no length means a text that ends itself */
}

static void tell_peer_enabled(im_button *btn) {
    im_peer_info pi;
    if (!has_peer(btn) || im_peer_get_info(btn->peer_tree, btn->peer_id, &pi) != IM_PEER_OK) return;
    bool enabled = btn->is_enabled && btn->command_can_run;
    uint32_t f = enabled ? (pi.state_flags | IM_PEER_STATE_ENABLED) : (pi.state_flags & ~IM_PEER_STATE_ENABLED);
    if (f != pi.state_flags) (void)im_peer_set_state_flags(btn->peer_tree, btn->peer_id, f);
}

/* RepeatButton::UpdateRepeatState: the timer starts with the delay, and one that runs already goes on as it is. */
static void update_repeat(im_button *btn, uint32_t now_ms) {
    if (btn->kind == IM_BUTTON_KIND_REPEAT && ((btn->repeat_by_pointer && btn->pointer_over) || btn->repeat_by_key)) {
        if (!btn->repeat_armed) {
            btn->repeat_armed = true;
            btn->repeat_next_ms = now_ms + btn->repeat_delay_ms;
        }
    } else {
        btn->repeat_armed = false;
    }
}

static void end_press(im_button *btn) {
    btn->key_cancelled |= btn->key_pressed;
    btn->pointer_pressed = false;
    btn->pressed = false;
    btn->key_pressed = false;
    btn->repeat_by_pointer = false;
    btn->repeat_by_key = false;
    btn->repeat_armed = false;
}

/* The button stopped or started taking input. */
static void enabled_changed(im_button *btn, uint32_t now_ms) {
    if (btn->node) im_engine_node_set_enabled(btn->node, btn->is_enabled && btn->command_can_run);
    if (!btn->is_enabled || !btn->command_can_run) {
        btn->pointer_over = false;
        end_press(btn);
    }
    (void)sync_visual_state(btn, now_ms);
    tell_peer_enabled(btn);
}

void im_button_release(im_button *btn, uint32_t now_ms) {
    btn->pressed = false;
    (void)sync_visual_state(btn, now_ms);
}

enum { MOST_TOLD = 8 }; /* a callback that always sets another state gets it, and after so many within each other is no longer told */

bool im_button_change_check(im_button *btn, im_button_check check, uint32_t now_ms, bool by_peer) {
    im_button_check old = btn->check;
    if (!has_check(btn) || old == check) return true;
    btn->check = check;
    (void)sync_visual_state(btn, now_ms);
    im_button_guard g;
    im_button_enter(btn, &g);
    if (btn->command && btn->command->checkable) im_command_set_checked(btn->command, check == IM_BUTTON_ON);
    if (g.destroyed || btn->telling >= MOST_TOLD) return im_button_leave(btn, &g);
    btn->telling++;
    if (btn->check == check && btn->on_checked) btn->on_checked(btn, check, btn->on_checked_ctx);
    if (!g.destroyed && btn->check == check && !by_peer && has_peer(btn)) {
        static const int32_t states[] = { IM_TOGGLE_STATE_OFF, IM_TOGGLE_STATE_ON, IM_TOGGLE_STATE_INDETERMINATE };
        im_peer_event ev;
        for (size_t i = 0u; i < sizeof(ev); i++) ((unsigned char *)&ev)[i] = 0u;
        ev.kind = IM_PEER_EVENT_PROPERTY_CHANGED;
        ev.peer = btn->peer_id;
        ev.property = IM_PEER_PROP_TOGGLE_STATE;
        ev.old_int = states[old];
        ev.new_int = states[check];
        (void)im_peer_raise_event(btn->peer_tree, &ev);
    }
    if (!g.destroyed) btn->telling--;
    return im_button_leave(btn, &g);
}

static bool change_check(im_button *btn, im_button_check check, uint32_t now_ms, bool by_peer) {
    return btn->maker ? btn->maker->change(btn, check, now_ms, by_peer) : im_button_change_check(btn, check, now_ms, by_peer);
}

static im_button_check next_check(const im_button *btn) {
    if (btn->maker) return btn->maker->next(btn);
    if (btn->check == IM_BUTTON_OFF) return IM_BUTTON_ON;
    return btn->check == IM_BUTTON_ON && btn->three_state ? IM_BUTTON_INDETERMINATE : IM_BUTTON_OFF;
}

/* OnClick of the kind: the new state, the click, the command as it is after the click, and the address as it is then.
   As in WinUI (ButtonBase::OnClick), a button that its own click disables still finishes that click: a program does so
   against a second one. What is to stop is the command, or the address.
   Returns false when the program destroyed the button. */
static bool fire_click(im_button *btn, uint32_t now_ms, bool by_peer) {
    if (has_check(btn) && !change_check(btn, next_check(btn), now_ms, by_peer)) return false;
    im_button_guard g;
    im_button_enter(btn, &g);
    if (!by_peer && !has_check(btn) && has_peer(btn)) {
        im_peer_event ev;
        for (size_t i = 0u; i < sizeof(ev); i++) ((unsigned char *)&ev)[i] = 0u;
        ev.kind = IM_PEER_EVENT_INVOKE;
        ev.peer = btn->peer_id;
        (void)im_peer_raise_event(btn->peer_tree, &ev);
    }
    if (!g.destroyed && btn->on_click) btn->on_click(btn, btn->on_click_ctx);
    if (!g.destroyed && btn->command) (void)im_command_execute(btn->command, btn->command_param);
    if (!g.destroyed && btn->kind == IM_BUTTON_KIND_HYPERLINK && btn->address) {
        if (!btn->on_open) {
            btn->open_result = IM_BUTTON_OPEN_NO_FUNCTION;
        } else {
            bool opened = btn->on_open(btn, btn->address, btn->address_len, btn->on_open_ctx);
            if (!g.destroyed) btn->open_result = opened ? IM_BUTTON_OPENED : IM_BUTTON_OPEN_REFUSED;
        }
    }
    return im_button_leave(btn, &g);
}

void im_button_init(im_button *btn, im_button_style style, const im_palette *palette) {
    im_button_init_kind(btn, IM_BUTTON_KIND_STANDARD, style, palette);
}

void im_button_init_kind(im_button *btn, im_button_kind kind, im_button_style style, const im_palette *palette) {
    if (!btn) return;
    for (size_t i = 0; i < sizeof(*btn); i++) ((uint8_t *)btn)[i] = 0u;
    btn->style = style;
    if ((unsigned)kind > IM_BUTTON_KIND_CHECK) kind = IM_BUTTON_KIND_STANDARD;
    btn->kind = kind;
    btn->click_mode = kind == IM_BUTTON_KIND_REPEAT ? IM_CLICK_PRESS : IM_CLICK_RELEASE;
    btn->is_enabled = true;
    btn->command_can_run = true;
    btn->icon = IM_ICON_NONE;
    btn->repeat_delay_ms = IM_BUTTON_DEFAULT_REPEAT_DELAY_MS;
    btn->repeat_interval_ms = IM_BUTTON_DEFAULT_REPEAT_INTERVAL_MS;
    im_engine_states_init(&btn->sm, template_of(btn), palette);
    (void)sync_visual_state(btn, 0u);
}

/* The default button of a scope is drawn as one while no other button there has the focus. */
static void draw_default(im_button_scope *scope, im_button *btn) {
    bool as_default = btn && scope && scope->default_button == btn && (!scope->focused || scope->focused == btn);
    if (!btn || btn->drawn_as_default == as_default) return;
    btn->drawn_as_default = as_default;
    take_template(btn);
}

void im_button_scope_set_default(im_button_scope *scope, im_button *btn) {
    if (!scope || scope->default_button == btn) return;
    im_button *before = scope->default_button;
    if (btn && btn->scope && btn->scope != scope) return;
    scope->default_button = btn;
    if (btn) btn->scope = scope;
    if (before) {
        if (before != scope->cancel_button && before != scope->focused) before->scope = NULL;
        draw_default(scope, before);
    }
    draw_default(scope, btn);
}

void im_button_scope_set_cancel(im_button_scope *scope, im_button *btn) {
    if (!scope || scope->cancel_button == btn || (btn && btn->scope && btn->scope != scope)) return;
    im_button *before = scope->cancel_button;
    scope->cancel_button = btn;
    if (btn) btn->scope = scope;
    if (before && before != scope->default_button && before != scope->focused) before->scope = NULL;
}

void im_button_scope_set_focused(im_button_scope *scope, im_button *btn) {
    if (!scope || scope->focused == btn || (btn && btn->scope && btn->scope != scope)) return;
    im_button *before = scope->focused;
    scope->focused = btn;
    if (btn) btn->scope = scope;
    if (before && before != scope->default_button && before != scope->cancel_button) before->scope = NULL;
    draw_default(scope, scope->default_button);
}

void im_button_scope_destroy(im_button_scope *scope) {
    if (!scope) return;
    im_button_scope_set_default(scope, NULL);
    im_button_scope_set_cancel(scope, NULL);
    im_button_scope_set_focused(scope, NULL);
}

bool im_button_scope_key(im_button_scope *scope, const im_input_event *ev, bool handled, uint32_t now_ms) {
    if (!scope || !ev || handled || ev->kind != IM_INPUT_KEY_DOWN || ev->key_repeat) return false;
    if (ev->key == IM_VK_RETURN) return im_button_click(scope->default_button, now_ms);
    if (ev->key == IM_VK_ESCAPE) return im_button_click(scope->cancel_button, now_ms);
    return false;
}

static void drop_command(im_button *btn) {
    im_command *command = btn->command;
    uint32_t observer = btn->command_observer;
    btn->command = NULL;
    btn->command_observer = 0u;
    btn->command_param = NULL;
    if (command) (void)im_command_remove_observer(command, observer);
}

void im_button_destroy(im_button *btn) {
    if (!btn) return;
    if (btn->in_callback_destroyed) {
        *btn->in_callback_destroyed = true;
        btn->in_callback_destroyed = NULL; /* the page that closes later destroys it once more */
    }
    btn->pointer_over = false;
    end_press(btn);
    drop_command(btn);
    if (btn->scope) {
        im_button_scope *scope = btn->scope;
        if (scope->cancel_button == btn) scope->cancel_button = NULL;
        if (scope->default_button == btn) scope->default_button = NULL;
        if (scope->focused == btn) im_button_scope_set_focused(scope, NULL);
        btn->scope = NULL;
    }
    if (has_peer(btn)) {
        im_peer_tree *pt = btn->peer_tree;
        im_peer_id pid = btn->peer_id;
        btn->peer_tree = NULL;
        btn->peer_id = IM_PEER_NONE;
        (void)im_peer_remove(pt, pid);
    }
    btn->on_click = NULL;
    btn->on_click_ctx = NULL;
    btn->on_checked = NULL;
    btn->on_open = NULL;
    btn->label = NULL;
    btn->label_len = 0u;
    btn->address = NULL;
    btn->address_len = 0u;
    btn->node = NULL;
}

void im_button_attach_node(im_button *btn, im_node *node, const im_palette *window_palette) {
    if (!btn) return;
    btn->node = node;
    btn->has_window_palette = window_palette != NULL;
    if (window_palette) btn->window_palette = *window_palette;
    if (node) {
        im_engine_node_configure_focusable(node, true, true);
        if (!btn->is_enabled || !btn->command_can_run) im_engine_node_set_enabled(node, false);
    }
    im_engine_states_set_resource_context(&btn->sm, node, window_palette);
}

void im_button_set_reduced_motion(im_button *btn, bool reduced_motion, uint32_t now_ms) {
    if (!btn) return;
    btn->reduced_motion = reduced_motion;
    im_engine_states_set_reduced_motion(&btn->sm, reduced_motion, now_ms);
}

bool im_button_set_label(im_button *btn, const im_font *font, const char *utf8, size_t len) {
    if (!btn || (utf8 && !valid_utf8(utf8, len, true))) return false;
    btn->font = font;
    btn->label = utf8;
    btn->label_len = utf8 ? len : 0u;
    tell_peer_text(btn);
    return true;
}

bool im_button_set_icon(im_button *btn, im_icon_id icon) {
    if (!btn || (icon != IM_ICON_NONE && !im_icon_is_known(icon))) return false;
    btn->icon = icon;
    return true;
}

bool im_button_set_name(im_button *btn, const char *utf8) {
    if (!btn || !valid_utf8(utf8, text_length(utf8), true)) return false;
    btn->name = utf8;
    if (has_peer(btn)) (void)im_peer_set_name(btn->peer_tree, btn->peer_id, utf8 ? utf8 : "", text_length(utf8));
    return true;
}

bool im_button_set_address(im_button *btn, const char *utf8, size_t len) {
    if (!btn || (utf8 && (len > IM_BUTTON_MAX_ADDRESS || !valid_utf8(utf8, len, false)))) return false;
    btn->address = utf8 && len ? utf8 : NULL;
    btn->address_len = btn->address ? len : 0u;
    return true;
}

void im_button_set_enabled(im_button *btn, bool enabled, uint32_t now_ms) {
    if (!btn) return;
    btn->is_enabled = enabled;
    enabled_changed(btn, now_ms);
}

bool im_button_is_enabled(const im_button *btn) {
    return btn && btn->is_enabled && btn->command_can_run &&
           (!btn->node || im_engine_node_is_effectively_enabled(btn->node));
}

void im_button_set_repeat(im_button *btn, bool is_repeat, uint32_t delay_ms, uint32_t interval_ms) {
    if (!btn) return;
    im_button_kind kind = is_repeat ? IM_BUTTON_KIND_REPEAT :
                          btn->kind == IM_BUTTON_KIND_REPEAT ? IM_BUTTON_KIND_STANDARD : btn->kind;
    btn->repeat_delay_ms = delay_ms ? delay_ms : IM_BUTTON_DEFAULT_REPEAT_DELAY_MS;
    btn->repeat_interval_ms = interval_ms ? interval_ms : IM_BUTTON_DEFAULT_REPEAT_INTERVAL_MS;
    if (kind == btn->kind) return;
    btn->kind = kind;
    btn->click_mode = is_repeat ? IM_CLICK_PRESS : IM_CLICK_RELEASE;
    if (!is_repeat) {
        btn->repeat_by_pointer = false;
        btn->repeat_by_key = false;
        btn->repeat_armed = false;
    }
    take_template(btn);
    tell_peer_kind(btn);
}

void im_button_set_click_mode(im_button *btn, im_button_click_mode mode) {
    if (!btn) return;
    btn->click_mode = mode;
}

void im_button_set_three_state(im_button *btn, bool three_state) {
    if (btn) btn->three_state = three_state;
}

void im_button_set_check(im_button *btn, im_button_check check, uint32_t now_ms) {
    if (btn && (unsigned)check <= IM_BUTTON_INDETERMINATE) (void)change_check(btn, check, now_ms, false);
}

/* Take what the command is now. A state that it is given wins over the one that the button had. */
static void on_command(im_command *command, uint32_t changed, IM_CONTEXT void *ctx) {
    im_button *btn = (im_button *)ctx;
    if (!btn || btn->command != command) return;
    im_button_guard g;
    im_button_enter(btn, &g);
    if (changed & IM_CMD_CHANGED_DESTROYED) {
        btn->command = NULL;
        btn->command_observer = 0u;
        btn->command_param = NULL;
        btn->command_can_run = false; /* there is nothing left to do: the program gives it another or none */
        enabled_changed(btn, 0u);
    } else {
        if (changed & (IM_CMD_CHANGED_ENABLED | IM_CMD_CHANGED_CAN_EXECUTE)) {
            bool can_run = im_command_can_execute(command, btn->command_param);
            if (!g.destroyed && btn->command == command && can_run != btn->command_can_run) {
                btn->command_can_run = can_run;
                enabled_changed(btn, 0u);
            }
        }
        if (!g.destroyed && btn->command == command && (changed & IM_CMD_CHANGED_DESCRIPTION) && has_peer(btn)) {
            (void)im_peer_set_help_text(btn->peer_tree, btn->peer_id, command->description, text_length(command->description));
        }
        if (!g.destroyed && btn->command == command && (changed & IM_CMD_CHANGED_CHECKED) && /* also: checkable no more */
            command->checked != (btn->check == IM_BUTTON_ON)) {
            (void)change_check(btn, command->checked ? IM_BUTTON_ON : IM_BUTTON_OFF, 0u, false);
        }
    }
    if (!g.destroyed && (changed & (IM_CMD_CHANGED_LABEL | IM_CMD_CHANGED_DESTROYED))) tell_peer_text(btn);
    (void)im_button_leave(btn, &g);
}

bool im_button_set_command(im_button *btn, im_command *command, IM_CONTEXT void *param, uint32_t now_ms) {
    if (!btn) return false;
    uint32_t observer = 0u;
    if (command) {
        observer = im_command_add_observer(command, on_command, btn);
        if (!observer) return false;
    }
    drop_command(btn);
    btn->command = command;
    btn->command_observer = observer;
    btn->command_param = param;
    im_button_guard g;
    im_button_enter(btn, &g);
    bool can_run = !command || im_command_can_execute(command, param);
    if (!g.destroyed && btn->command == command) {
        btn->command_can_run = can_run;
        enabled_changed(btn, now_ms);
        if (!g.destroyed) tell_peer_text(btn);
        if (!g.destroyed && has_peer(btn)) { /* a listener that heard of the text may have ended the command */
            const char *why = btn->command ? btn->command->description : "";
            (void)im_peer_set_help_text(btn->peer_tree, btn->peer_id, why, text_length(why));
        }
        if (!g.destroyed && command && btn->command == command && command->checkable) {
            (void)change_check(btn, command->checked ? IM_BUTTON_ON : IM_BUTTON_OFF, now_ms, false);
        }
    }
    (void)im_button_leave(btn, &g);
    return true;
}

bool im_button_click(im_button *btn, uint32_t now_ms) {
    if (!im_button_is_enabled(btn)) return false;
    (void)fire_click(btn, now_ms, false);
    return true;
}

bool im_button_refresh_theme(im_button *btn, const im_palette *window_palette, uint32_t now_ms) {
    if (!btn) return false;
    btn->has_window_palette = window_palette != NULL;
    if (window_palette) btn->window_palette = *window_palette;
    return im_engine_states_refresh_theme(&btn->sm, window_palette, now_ms);
}

/* In Hover mode the pointer alone presses, so the focus changes nothing (ButtonBase::OnLostFocus). */
void im_button_on_focus_lost(im_button *btn, uint32_t now_ms) {
    if (!btn || btn->click_mode == IM_CLICK_HOVER) return;
    end_press(btn);
    (void)sync_visual_state(btn, now_ms);
}

im_button_state im_button_visual_state(const im_button *btn) {
    if (!btn) return IM_REST;
    if (!im_button_is_enabled(btn)) return IM_DISABLED;
    if (btn->pressed) return IM_PRESSED;
    return btn->pointer_over ? IM_HOVER : IM_REST;
}

/* PointerEntered and PointerExited. Returns false when the program destroyed the button. */
static bool set_over(im_button *btn, bool over, uint32_t now_ms) {
    if (btn->pointer_over == over) return true;
    btn->pointer_over = over;
    bool hover = btn->click_mode == IM_CLICK_HOVER;
    if (hover) {
        btn->pressed = over;
        (void)sync_visual_state(btn, now_ms);
        if (over && !fire_click(btn, now_ms, false)) return false;
        btn->repeat_by_pointer = over && im_button_is_enabled(btn);
    }
    /* A repeat button that the pointer leaves finds out at its next tick, as RepeatButton::OnPointerExited has it. */
    bool back = over && !hover && btn->repeat_by_pointer && !btn->repeat_armed;
    if (hover || over) update_repeat(btn, now_ms);
    /* Such a tick took the delay away for this press: a real RepeatButton goes on within one interval of the pointer's return
       (reference/bar_trace.json, "repeats"). */
    if (back) btn->repeat_next_ms = now_ms + btn->repeat_interval_ms;
    (void)sync_visual_state(btn, now_ms);
    return true;
}

bool im_button_set_hover(im_button *btn, bool hovered, uint32_t now_ms) {
    if (!btn) return false;
    if (!im_button_is_enabled(btn)) return sync_visual_state(btn, now_ms);
    bool changed = btn->pointer_over != hovered;
    (void)set_over(btn, hovered, now_ms);
    return changed;
}

/* A check box leaves Enter to the default button (CheckBox::Initialize). */
static bool key_presses(const im_button *btn, uint32_t key) {
    return key == IM_VK_SPACE || (key == IM_VK_RETURN && btn->kind != IM_BUTTON_KIND_CHECK);
}

static bool key_down(im_button *btn, const im_input_event *ev, uint32_t now_ms, bool *out_repaint) {
    if (btn->click_mode == IM_CLICK_HOVER) return false;
    if (key_presses(btn, ev->key)) {
        if (ev->key_repeat && btn->key_cancelled) return true;
        btn->key_cancelled = false;
    }
    if (btn->kind == IM_BUTTON_KIND_REPEAT && ev->key == IM_VK_SPACE) {
        btn->repeat_by_key = true;
        update_repeat(btn, now_ms);
    }
    if (!key_presses(btn, ev->key)) {
        if (!btn->key_pressed) return false;
        btn->pressed = false;
        btn->key_pressed = false;
        btn->key_cancelled = true;
        btn->repeat_by_key = false; /* or an Enter after this would click again and again */
        update_repeat(btn, now_ms);
        (void)sync_visual_state(btn, now_ms);
        if (out_repaint) *out_repaint = true;
        return false; /* the key itself still belongs to whoever takes it */
    }
    if (btn->pointer_pressed || btn->key_pressed) return true;
    btn->key_pressed = true;
    btn->pressed = true;
    (void)sync_visual_state(btn, now_ms);
    if (out_repaint) *out_repaint = true;
    if (btn->click_mode == IM_CLICK_PRESS) (void)fire_click(btn, now_ms, false);
    return true;
}

static bool key_up(im_button *btn, const im_input_event *ev, uint32_t now_ms, bool *out_repaint) {
    if (btn->click_mode == IM_CLICK_HOVER || !key_presses(btn, ev->key)) return false;
    bool ours = btn->key_pressed;
    btn->key_pressed = false;
    if (!btn->pointer_pressed) {
        if (out_repaint && btn->pressed) *out_repaint = true;
        if (btn->pressed && btn->click_mode == IM_CLICK_RELEASE && !fire_click(btn, now_ms, false)) return true;
        btn->pressed = false;
    }
    if (ev->key == IM_VK_SPACE) {
        btn->repeat_by_key = false;
        update_repeat(btn, now_ms);
    }
    (void)sync_visual_state(btn, now_ms);
    return ours;
}

static bool on_key(im_button *btn, const im_input_event *ev, uint32_t now_ms, bool *out_repaint) {
    return ev->kind == IM_INPUT_KEY_DOWN ? key_down(btn, ev, now_ms, out_repaint) : key_up(btn, ev, now_ms, out_repaint);
}

static im_rect on_touch(im_rect bounds) { return im_touch_target(bounds, IM_TOUCH_MIN_DIP * IM_ONE); }

static bool on_pen(const im_input_event *ev) { return im_input_pen_is_tip(ev); }

/* A finger or a pen that nothing pressed with brought the pointer here and is gone. */
static bool contact_gone(im_button *btn, const im_input_event *ev, uint32_t now_ms, bool *out_repaint) {
    if (btn->pointer_pressed || !btn->pointer_over || ev->device == IM_DEVICE_MOUSE || ev->pointer_id != btn->active_pointer_id) return false;
    (void)set_over(btn, false, now_ms);
    if (out_repaint) *out_repaint = true;
    return true;
}

static bool on_pointer(im_button *btn, const im_input_event *ev, im_rect bounds, im_fixed scale,
                       im_focus_manager *focus, uint32_t now_ms, bool *out_repaint) {
    bool ours = btn->pointer_pressed && ev->pointer_id == btn->active_pointer_id;
    im_rect target = ev->device == IM_DEVICE_TOUCH ? on_touch(bounds) : bounds;
    bool inside = rect_contains_point(target, dev_to_logical(ev->dev_x, scale), dev_to_logical(ev->dev_y, scale));

    if (inside && !btn->pointer_over && !btn->pointer_pressed && ev->device != IM_DEVICE_MOUSE) btn->active_pointer_id = ev->pointer_id;
    switch (ev->kind) {
    case IM_INPUT_POINTER_LEAVE:
    case IM_INPUT_POINTER_MOVE: {
        if (btn->pointer_pressed && !ours) return false;
        if (ev->kind == IM_INPUT_POINTER_LEAVE) inside = false;
        im_button_state before = im_button_visual_state(btn);
        /* RepeatButton::OnPointerMoved does nothing: such a button stays pressed while its pointer is down. */
        if (ours && !btn->key_pressed && btn->kind != IM_BUTTON_KIND_REPEAT) btn->pressed = inside;
        im_button_guard g;
        im_button_enter(btn, &g);
        (void)set_over(btn, inside, now_ms);
        if (!im_button_leave(btn, &g)) return true;
        (void)sync_visual_state(btn, now_ms);
        if (out_repaint) *out_repaint = before != im_button_visual_state(btn);
        return ours;
    }

    case IM_INPUT_POINTER_DOWN: {
        if (!inside || btn->pointer_pressed || (ev->device == IM_DEVICE_PEN && !on_pen(ev))) return false;
        im_button_guard g;
        im_button_enter(btn, &g);
        if (set_over(btn, true, now_ms) && btn->click_mode != IM_CLICK_HOVER && focus && btn->node) {
            (void)im_engine_focus_set(focus, btn->node, IM_FOCUS_POINTER);
        }
        if (!im_button_leave(btn, &g)) return true;
        if (btn->click_mode == IM_CLICK_HOVER || !im_button_is_enabled(btn)) return false;
        btn->pointer_pressed = true;
        btn->pressed = true;
        btn->active_pointer_id = ev->pointer_id;
        (void)sync_visual_state(btn, now_ms);
        if (out_repaint) *out_repaint = true;
        if (btn->click_mode == IM_CLICK_PRESS && !fire_click(btn, now_ms, false)) return true;
        btn->repeat_by_pointer = btn->pointer_pressed && btn->kind == IM_BUTTON_KIND_REPEAT;
        update_repeat(btn, now_ms);
        return true;
    }

    case IM_INPUT_POINTER_UP: {
        if (!ours) return ev->device == IM_DEVICE_TOUCH && contact_gone(btn, ev, now_ms, out_repaint); /* a pen is still over it */
        bool click = btn->pressed && !btn->key_pressed && btn->click_mode == IM_CLICK_RELEASE &&
                     (inside || btn->kind == IM_BUTTON_KIND_REPEAT);
        btn->pointer_pressed = false;
        btn->pressed = false;
        btn->pointer_over = inside && ev->device != IM_DEVICE_TOUCH;
        btn->repeat_by_pointer = false;
        update_repeat(btn, now_ms);
        (void)sync_visual_state(btn, now_ms);
        if (out_repaint) *out_repaint = true;
        if (click) (void)fire_click(btn, now_ms, false);
        return true;
    }

    default: return false;
    }
}

bool im_button_handle_event(im_button *btn, const im_input_event *ev, im_rect bounds, im_fixed scale,
                            im_focus_manager *focus, uint32_t now_ms, bool *out_repaint) {
    if (out_repaint) *out_repaint = false;
    if (!btn || !ev) return false;
    bool ours = btn->pointer_pressed && ev->pointer_id == btn->active_pointer_id;

    if (ev->kind == IM_INPUT_FOCUS_LOST) {
        im_button_state before = im_button_visual_state(btn);
        im_button_on_focus_lost(btn, now_ms);
        if (out_repaint) *out_repaint = before != im_button_visual_state(btn);
        return false;
    }
    if (ev->kind == IM_INPUT_POINTER_CANCEL) {
        if (!ours) return contact_gone(btn, ev, now_ms, out_repaint);
        btn->pointer_pressed = false;
        btn->pressed = false;
        btn->repeat_by_pointer = false;
        if (ev->device == IM_DEVICE_TOUCH) btn->pointer_over = false;
        update_repeat(btn, now_ms);
        (void)sync_visual_state(btn, now_ms);
        if (out_repaint) *out_repaint = true;
        return true;
    }
    if (!im_button_is_enabled(btn)) return false;
    if (ev->kind == IM_INPUT_KEY_DOWN || ev->kind == IM_INPUT_KEY_UP) return on_key(btn, ev, now_ms, out_repaint);
    return on_pointer(btn, ev, bounds, scale, focus, now_ms, out_repaint);
}

bool im_button_step_repeat(im_button *btn, uint32_t now_ms, bool *out_repaint) {
    if (out_repaint) *out_repaint = false;
    if (!btn || !btn->repeat_armed || (int32_t)(now_ms - btn->repeat_next_ms) < 0) return false;
    if (!im_button_is_enabled(btn) || !btn->pressed || (!btn->pointer_over && !btn->repeat_by_key)) {
        btn->repeat_armed = false;
        return false;
    }
    btn->repeat_next_ms = now_ms + btn->repeat_interval_ms;
    if (out_repaint) *out_repaint = true;
    (void)fire_click(btn, now_ms, false);
    return true;
}

bool im_button_next_delay_ms(const im_button *btn, uint32_t now_ms, uint32_t *out_delay_ms) {
    if (!btn || !out_delay_ms) return false;
    bool has = false;
    uint32_t best = 0u;
    if (btn->repeat_armed) {
        int32_t diff = (int32_t)(btn->repeat_next_ms - now_ms);
        best = diff > 0 ? (uint32_t)diff : 0u;
        has = true;
    }
    if (im_engine_states_is_animating(&btn->sm, now_ms)) {
        if (!has || 16u < best) best = 16u;
        has = true;
    }
    if (has) *out_delay_ms = best;
    return has;
}

/* The text of a button from left on, in the middle of the room, with the plate of a contrast theme and the line under a link. */
static void draw_text(const im_button *btn, im_surface *surface, im_allocator alloc, const im_text_layout *layout, const im_text_style *style,
                      im_fixed left, im_rect bounds) {
    const bool contrast = surface->palette.theme == IM_CONTRAST;
    im_fixed y = btn_whole(bounds.top + (bounds.bottom - bounds.top - layout->height) / 2);
    if (layout->line_count > 0u) {
        const im_fixed from = left + layout->lines[0].x;
        im_text_plate(surface, (im_rect){ from, y, from + layout->lines[0].width, y + layout->height });
    }
    (void)im_text_layout_draw(surface, alloc, layout, style, left, y);
    if (btn->kind == IM_BUTTON_KIND_HYPERLINK && layout->line_count > 0u &&
        (btn->underline || contrast)) {
        const im_text_line *line = &layout->lines[0];
        im_fixed thick = im_font_scale_units(btn->font, btn->font->metrics.underline_thickness, style->font_size);
        if (thick < 1) thick = 1; /* thinner than a pixel is a fainter pixel, as WinUI draws it */
        im_rect under;
        under.left = left + line->x;
        under.right = under.left + line->width;
        under.top = btn_whole(y + line->y + line->baseline -
                              im_font_scale_units(btn->font, btn->font->metrics.underline_position, style->font_size));
        under.bottom = under.top + thick;
        im_fill_argb(surface, under, (im_radii){ 0, 0, 0, 0 }, style->color);
    }
}

/* The symbol and the label in the middle of the button, the symbol first in reading order. */
static void draw_content(const im_button *btn, im_surface *surface, im_rect bounds, im_allocator alloc, uint32_t now_ms) {
    size_t len = 0u;
    const char *label = im_button_shown_label(btn, &len);
    im_icon_id icon = shown_icon(btn);
    bool has_text = btn->font && label && len > 0u, has_icon = icon != IM_ICON_NONE;
    if (!has_text && !has_icon) return;
    bool rtl = im_engine_node_is_rtl(btn->node);
    /* The part of a hyperlink button binds no foreground: it inherits the one of the style. */
    uint32_t fg = im_engine_states_sample_color(&btn->sm, NULL, "Foreground", now_ms,
                                         im_brush_over(&surface->palette, IM_BRUSH_ButtonForeground, 0, IM_ONE, surface->scale));
    fg = im_engine_states_sample_color(&btn->sm, "ContentPresenter", "Foreground", now_ms, fg);
    const bool contrast = surface->palette.theme == IM_CONTRAST;
    uint32_t text_color = fg;
    if (contrast && im_button_is_enabled(btn)) {
        text_color = surface->palette.slot[btn->kind == IM_BUTTON_KIND_HYPERLINK ? IM_SLOT_COLOR_HOTLIGHT : IM_SLOT_COLOR_WINDOW_TEXT];
    }
    /* The middle is the one of the room within the padding, which is a unit more below than above. */
    const im_fixed *padding = im_value(&surface->palette, IM_VALUE_ButtonPadding);
    const im_rect whole = bounds;
    bounds.top += btn_scaled(padding[1], surface->scale);
    bounds.bottom -= btn_scaled(padding[3], surface->scale);
    im_fixed side = has_icon ? btn_whole(btn_scaled(16 * IM_ONE, surface->scale)) : 0;
    im_fixed gap = has_icon && has_text ? btn_whole(btn_scaled(8 * IM_ONE, surface->scale)) : 0;
    im_fixed room = bounds.right - bounds.left - side - gap;
    im_fixed font_size = im_value(&surface->palette, IM_VALUE_ControlContentThemeFontSize)[0];
    if (font_size <= 0) font_size = 14 * IM_ONE;
    im_text_style style = {
        .font = btn->font,
        .font_size = btn_scaled(font_size, surface->scale),
        .max_width = room,
        .align = has_icon ? IM_TEXT_ALIGN_LEFT : IM_TEXT_ALIGN_CENTER,
        .wrap = IM_TEXT_NO_WRAP,
        .color = text_color,
        .kerning = true,
        .base_dir = rtl ? IM_BIDI_BASE_RTL : IM_BIDI_BASE_LTR
    };
    im_text_layout layout;
    if (has_text && !im_text_layout_build(&layout, alloc, label, len, &style)) return;
    im_fixed text_width = has_text ? layout.width : 0;
    im_fixed left = bounds.left + (has_icon ? btn_whole((bounds.right - bounds.left - side - gap - text_width) / 2) : 0);
    /* What is wider than the room within border and padding begins at its edge and is cut at both (ContentPresenter::
       ArrangeOverride), and nothing is drawn outside of the button. */
    const im_fixed *border = im_value(&surface->palette, IM_VALUE_ButtonBorderThemeThickness);
    im_rect inner = bounds;
    inner.top = whole.top;
    inner.bottom = whole.bottom;
    inner.left += btn_whole(btn_scaled(border[0] + padding[rtl ? 2 : 0], surface->scale));
    inner.right -= btn_whole(btn_scaled(border[2] + padding[rtl ? 0 : 2], surface->scale));
    const bool cut = side + gap + text_width > inner.right - inner.left + IM_ONE; /* a part of a pixel is rounding */
    im_layer_ctx own;
    const bool own_layers = cut && !surface->layers;
    if (cut) {
        bool ready = inner.right > inner.left && (!own_layers || im_layer_init(&own, surface, alloc, 0u));
        if (ready && !im_layer_push_clip_rect(surface->layers, inner)) {
            if (own_layers) im_layer_destroy(&own);
            ready = false;
        }
        if (!ready) {
            if (has_text) im_text_layout_destroy(&layout);
            return;
        }
        left = rtl ? inner.right - side - gap - text_width : inner.left;
        if (!has_icon && layout.line_count > 0u) left -= layout.lines[0].x;
    }
    if (has_icon) {
        /* im_icon_draw takes units, and this place is whole pixels. */
        im_rect box;
        box.left = dev_to_logical(rtl ? left + text_width + gap : left, surface->scale);
        box.top = dev_to_logical(btn_whole(bounds.top + (bounds.bottom - bounds.top - side) / 2), surface->scale);
        box.right = box.left + dev_to_logical(side, surface->scale);
        box.bottom = box.top + dev_to_logical(side, surface->scale);
        (void)im_icon_draw(surface, alloc, icon, IM_ICON_REGULAR, box, fg, fg, rtl);
        if (!rtl) left += side + gap;
    }
    if (has_text) draw_text(btn, surface, alloc, &layout, &style, left, bounds);
    if (cut) {
        im_layer_pop_clip(surface->layers);
        if (own_layers) im_layer_destroy(&own);
    }
    if (has_text) im_text_layout_destroy(&layout);
}

void im_button_draw(const im_button *btn, im_surface *surface, im_rect bounds,
                    im_allocator alloc, uint32_t now_ms) {
    if (!btn || !surface) return;
    im_engine_states_draw_button(&btn->sm, surface, bounds, now_ms);
    draw_content(btn, surface, bounds, alloc, now_ms);
    if (im_engine_node_shows_focus_visual(btn->node)) {
        (void)im_engine_input_draw_focus_visual(surface, btn->node);
    }
}

static im_peer_result btn_peer_act(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    (void)tree;
    (void)peer;
    im_button *btn = (im_button *)ctx;
    if (!btn) return IM_PEER_ERR_INVALID;
    if (!im_button_is_enabled(btn)) return IM_PEER_ERR_DISABLED;
    (void)fire_click(btn, 0u, true);
    return IM_PEER_OK;
}

static im_peer_result btn_peer_get_toggle_state(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx,
                                                im_peer_toggle_state *out_state) {
    (void)tree;
    (void)peer;
    const im_button *btn = (const im_button *)ctx;
    if (!btn || !out_state) return IM_PEER_ERR_INVALID;
    *out_state = btn->check == IM_BUTTON_ON ? IM_TOGGLE_STATE_ON :
                 btn->check == IM_BUTTON_OFF ? IM_TOGGLE_STATE_OFF : IM_TOGGLE_STATE_INDETERMINATE;
    return IM_PEER_OK;
}

static void btn_peer_on_removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_button *btn = (im_button *)ctx;
    if (btn && btn->peer_tree == tree && btn->peer_id == peer) {
        btn->peer_tree = NULL;
        btn->peer_id = IM_PEER_NONE;
    }
}

static const im_peer_pattern_ops g_button_peer_ops = {
    .invoke = btn_peer_act,
    .toggle = btn_peer_act,
    .get_toggle_state = btn_peer_get_toggle_state
};

/* What automation calls each kind, and what it can do with it. */
static const struct { const char *inventory_id, *class_name; } peer_kinds[] = {
    { IM_BUTTON_INVENTORY_ID, "Button" },
    { IM_REPEAT_BUTTON_INVENTORY_ID, "RepeatButton" },
    { IM_TOGGLE_BUTTON_INVENTORY_ID, "ToggleButton" },
    { IM_HYPERLINK_BUTTON_INVENTORY_ID, "Hyperlink" },
    { IM_CHECK_BOX_INVENTORY_ID, "CheckBox" }
};
static uint32_t peer_patterns(const im_button *btn) { return has_check(btn) ? IM_PAT_TOGGLE : IM_PAT_INVOKE; }

/* Only im_button_set_repeat gives a button another kind, and both of its kinds are buttons. */
static void tell_peer_kind(im_button *btn) {
    if (!has_peer(btn)) return;
    (void)im_peer_set_patterns(btn->peer_tree, btn->peer_id, peer_patterns(btn), &g_button_peer_ops, btn);
    (void)im_peer_set_class(btn->peer_tree, btn->peer_id, IM_ROLE_BUTTON, peer_kinds[btn->kind].class_name, peer_kinds[btn->kind].inventory_id);
}

im_peer_result im_button_create_peer(im_button *btn, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!btn || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    im_peer_tree *old_tree = NULL;
    im_peer_id old_id = IM_PEER_NONE;
    if (btn->peer_tree && btn->peer_id != IM_PEER_NONE && im_peer_is_alive(btn->peer_tree, btn->peer_id)) {
        if (btn->peer_tree == tree) {
            *out_id = btn->peer_id;
            return IM_PEER_OK;
        }
        old_tree = btn->peer_tree;
        old_id = btn->peer_id;
        /* The one before is on its own from here: a listener of the new one may destroy the button. */
        (void)im_peer_set_patterns(old_tree, old_id, IM_PAT_NONE, NULL, NULL);
    }
    im_peer_desc desc;
    for (size_t i = 0u; i < sizeof(desc); i++) ((unsigned char *)&desc)[i] = 0u;
    desc.role = btn->kind == IM_BUTTON_KIND_HYPERLINK ? IM_ROLE_HYPERLINK : btn->kind == IM_BUTTON_KIND_CHECK ? IM_ROLE_CHECKBOX : IM_ROLE_BUTTON;
    desc.state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | IM_PEER_STATE_KEYBOARD_FOCUSABLE |
                       (btn->is_enabled && btn->command_can_run ? IM_PEER_STATE_ENABLED : 0u);
    desc.ui_node = btn->node;
    desc.inventory_id = peer_kinds[btn->kind].inventory_id;
    desc.class_name = peer_kinds[btn->kind].class_name;
    desc.explicit_name = btn->name;
    size_t len = 0u;
    const char *label = im_button_shown_label(btn, &len);
    if (label && len > 0u) {
        desc.content_text = label;
        desc.content_text_len = len;
    }
    if (btn->command && btn->command->description[0]) desc.help_text = btn->command->description;
    desc.pattern_mask = peer_patterns(btn);
    desc.pattern_ops = &g_button_peer_ops;
    desc.pattern_ctx = btn;
    desc.on_removed = btn_peer_on_removed;
    desc.owner_tree = &btn->peer_tree;
    desc.owner_id = &btn->peer_id;
    im_peer_id id = IM_PEER_NONE;
    im_peer_result r = im_peer_create(tree, parent, &desc, &id);
    if (old_tree && (r == IM_PEER_OK || r == IM_PEER_ERR_REMOVED)) (void)im_peer_remove(old_tree, old_id);
    else if (old_tree) (void)im_peer_set_patterns(old_tree, old_id, desc.pattern_mask, &g_button_peer_ops, btn); /* it stays */
    if (r != IM_PEER_OK) return r;
    if (!im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED; /* with it the button may be gone */
    *out_id = id;
    return IM_PEER_OK;
}
