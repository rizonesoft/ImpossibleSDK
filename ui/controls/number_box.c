/* Impossible UI: WinUI's NumberBox. Portable, see number_box.h. */
#include "number_box.h"
#include "../icon.h"
#include "../material.h"
#include "../peer_internal.h"
#include "../theme.h"

#define DIP(n) ((im_fixed)((n) * IM_ONE))

/* NumberBox.xaml: SpinButtonsColumn, the margins and widths of UpSpinButton, DownSpinButton and InputEater, the MinWidth of its
   DeleteButton, FontSize of PopupIndicator, and the size and padding of the pop-up and of its buttons. */
#define COLUMN DIP(72)
#define SPIN_WIDTH DIP(32)
#define SPIN_MARGIN DIP(4)
#define CLEAR_LEAST DIP(40)
#define OWED_MS 250u /* after so long a text that had no memory is tried again */
#define INDICATOR DIP(12)
#define POPUP_BUTTON DIP(36)
#define POPUP_PADDING DIP(6)
#define POPUP_BETWEEN DIP(4)
#define POPUP_GLYPH DIP(16)

const char *im_template_number_box(void) {
    return IM_NUMBER_BOX_TEMPLATE_KEY;
}

static im_fixed scaled(im_fixed v, im_fixed scale) { return (im_fixed)(((int64_t)v * scale + IM_ONE / 2) >> 16); }
static im_fixed whole(im_fixed v) { return (v + IM_ONE / 2) & ~(IM_ONE - 1); }
static bool contains(im_rect r, im_fixed x, im_fixed y) { return x >= r.left && x < r.right && y >= r.top && y < r.bottom; }
static bool same_rect(im_rect a, im_rect b) { return a.left == b.left && a.top == b.top && a.right == b.right && a.bottom == b.bottom; }

static im_rect px_rect(im_rect r, im_fixed scale) {
    return (im_rect){whole(scaled(r.left, scale)), whole(scaled(r.top, scale)), whole(scaled(r.right, scale)), whole(scaled(r.bottom, scale))};
}

static size_t length(const char *s) {
    size_t n = 0;
    while (s && s[n]) n++;
    return n;
}

static bool usable(const im_number_box *nb) {
    return nb->text.is_enabled && (!nb->text.node || im_engine_node_is_effectively_enabled(nb->text.node));
}

static bool has_peer(const im_number_box *nb) {
    return nb->peer_tree && nb->peer_id != IM_PEER_NONE && im_peer_is_alive(nb->peer_tree, nb->peer_id);
}

static im_palette own_palette(const im_number_box *nb) {
    im_palette palette = {.theme = IM_DARK};
    if (!im_engine_states_palette(&nb->sm, &palette) || (unsigned)palette.theme > IM_THEME_HIGH_CONTRAST) palette = (im_palette){.theme = IM_DARK};
    return palette;
}

/* Whatever tells the program may end with the box destroyed. Between enter and leave `gone` says so. */
typedef struct guard {
    bool gone, *outer;
} guard;

static void enter(im_number_box *nb, guard *g) {
    g->gone = false;
    g->outer = nb->destroyed;
    nb->destroyed = &g->gone;
}

/* False when the box is gone. */
static bool leave(im_number_box *nb, guard *g) {
    if (g->gone) {
        if (g->outer) *g->outer = true;
        return false;
    }
    nb->destroyed = g->outer;
    return true;
}

/* ---- Its number and its text. ---- */

static bool below(const im_number_box *nb, im_number v) { return !nb->minimum.none && im_number_compare(v, nb->minimum) < 0; }
static bool above(const im_number_box *nb, im_number v) { return !nb->maximum.none && im_number_compare(v, nb->maximum) > 0; }

/* UpdateSpinButtonEnabled, and the states of the template. */
static void im_state_buttons(im_number_box *nb, uint32_t now_ms) {
    static const char *const PLACES[] = {"SpinButtonsCollapsed", "SpinButtonsPopup", "SpinButtonsVisible"};
    const bool any = !nb->value.none, free = nb->wraps || nb->keeps_invalid, on = usable(nb);
    const bool up = any && (free || nb->maximum.none || im_number_compare(nb->value, nb->maximum) < 0);
    const bool down = any && (free || nb->minimum.none || im_number_compare(nb->value, nb->minimum) > 0);
    if (nb->up.is_enabled != (up && on)) im_button_set_enabled(&nb->up, up && on, now_ms);
    if (nb->down.is_enabled != (down && on)) im_button_set_enabled(&nb->down, down && on, now_ms);
    (void)im_engine_states_go_to(&nb->sm, on ? "Normal" : "Disabled", now_ms);
    (void)im_engine_states_go_to(&nb->sm, PLACES[nb->buttons], now_ms);
    (void)im_engine_states_go_to(&nb->sm, up ? "UpSpinButtonEnabled" : "UpSpinButtonDisabled", now_ms);
    (void)im_engine_states_go_to(&nb->sm, down ? "DownSpinButtonEnabled" : "DownSpinButtonDisabled", now_ms);
}

/* UpdateTextToValue. False when the box is gone. */
static bool write_text(im_number_box *nb, uint32_t now_ms) {
    char now[IM_NUMBER_TEXT_BYTES];
    (void)im_host_number_format(nb->text.host, &nb->format);
    const size_t len = nb->value.none ? 0u : im_number_write(nb->value, &nb->look, &nb->format, now, sizeof now);
    guard g;
    enter(nb, &g);
    const bool wrote = im_text_box_set_text(&nb->text, now, len, now_ms);
    if (!g.gone) {
        nb->unwritten = !wrote;
        nb->written = nb->text.edit.turn;
    }
    return leave(nb, &g);
}

/* Whether nobody has edited the text since write_text wrote it, or could not write it. The same letters typed again are an edit. */
static bool as_written(const im_number_box *nb) { return nb->written == nb->text.edit.turn; }

/* Whether the text is still that of an earlier number. Once the user edits it, it is theirs. */
static bool is_owed(const im_number_box *nb) { return nb->unwritten && as_written(nb); }

/* CoerceValue. */
static im_number held(const im_number_box *nb, im_number v) {
    if (v.none || nb->keeps_invalid) return v;
    return above(nb, v) ? nb->maximum : below(nb, v) ? nb->minimum : v;
}

/* OnValuePropertyChanged. A number that on_value sets is taken without another call of it. False when the box is gone. */
static bool take_value(im_number_box *nb, im_number v, uint32_t now_ms) {
    const im_number from = nb->value;
    nb->value = held(nb, v);
    if (nb->changing) return true;
    if (im_number_compare(from, nb->value) != 0) {
        guard g;
        enter(nb, &g);
        nb->changing = true;
        if (nb->on_value) nb->on_value(nb, from, nb->ctx);
        if (!g.gone) nb->changing = false;
        if (!g.gone && !nb->quiet && has_peer(nb)) {
            const im_peer_event told = {.kind = IM_PEER_EVENT_PROPERTY_CHANGED, .peer = nb->peer_id, .property = IM_PEER_PROP_RANGE_VALUE,
                                        .old_number = from, .new_number = nb->value};
            (void)im_peer_raise_event(nb->peer_tree, &told);
        }
        if (!leave(nb, &g)) return false;
    }
    if (!write_text(nb, now_ms)) return false;
    im_state_buttons(nb, now_ms);
    return true;
}

static bool is_empty(const char *s, size_t len) {
    for (size_t i = 0; i < len; i++)
        if (s[i] != ' ' && (s[i] < '\t' || s[i] > '\r')) return false;
    return true;
}

/* ValidateInput. False when the box is gone. */
static bool validate(im_number_box *nb, uint32_t now_ms) {
    /* 12345678901 is written as 12345678900. A real NumberBox reads that back, and the number is another one without any edit; here it stays. */
    if (nb->text.composed_len) { /* what an input method shows counts as typed */
        guard g;
        enter(nb, &g);
        im_text_box_select(&nb->text, nb->text.edit.len, nb->text.edit.len);
        if (!leave(nb, &g)) return false;
    }
    if (as_written(nb)) return !nb->unwritten || write_text(nb, now_ms);
    const char *s = nb->text.edit.text;
    const size_t len = nb->text.edit.len;
    im_number typed = im_number_none();
    if (!is_empty(s, len)) {
        if (!(nb->calculates ? im_number_calculate(s, len, &nb->format, &typed) : im_number_read(s, len, &nb->format, &typed)))
            return nb->keeps_invalid || write_text(nb, now_ms);
    }
    /* The same number is written anew and nothing else: one that is beyond the limits by now stays, as in a real NumberBox. */
    return !typed.none && im_number_compare(typed, nb->value) == 0 ? write_text(nb, now_ms) : take_value(nb, typed, now_ms);
}

/* StepValue: what was typed counts first. False when the box is gone. */
static bool step_by(im_number_box *nb, im_number change, uint32_t now_ms) {
    if (!validate(nb, now_ms)) return false;
    if (nb->value.none) return true;
    im_number to = im_number_add(nb->value, change);
    if (to.none) return true; /* too large to be written */
    if (nb->wraps && above(nb, to)) to = nb->minimum.none ? nb->maximum : nb->minimum;
    else if (nb->wraps && below(nb, to)) to = nb->maximum.none ? nb->minimum : nb->maximum;
    if (!take_value(nb, to, now_ms)) return false;
    guard g;
    enter(nb, &g);
    im_text_box_select(&nb->text, nb->text.edit.len, nb->text.edit.len);
    return leave(nb, &g);
}

static im_number minus(im_number v) { return im_number_subtract(im_number_make(0, 0), v); }

static void on_button(im_button *btn, IM_CONTEXT void *ctx) {
    im_number_box *nb = ctx;
    (void)step_by(nb, btn == &nb->up ? nb->small_change : minus(nb->small_change), nb->now_ms);
}

/* ---- Where it all stands. ---- */

static void place(im_number_box *nb) {
    const im_rect box = nb->text.parts.box;
    const bool rtl = nb->text.flow_rtl;
    const im_palette palette = own_palette(nb);
    im_number_box_parts p = {0};
    if (nb->buttons == IM_NUMBER_BUTTONS_INLINE) {
        const im_fixed top = box.top + SPIN_MARGIN, bottom = box.bottom - SPIN_MARGIN;
        const im_fixed down = rtl ? box.left + SPIN_MARGIN : box.right - SPIN_MARGIN - SPIN_WIDTH;
        const im_fixed up = rtl ? down + SPIN_WIDTH + SPIN_MARGIN : down - SPIN_MARGIN - SPIN_WIDTH;
        p.up = (im_rect){up, top, up + SPIN_WIDTH, bottom};
        p.down = (im_rect){down, top, down + SPIN_WIDTH, bottom};
    } else if (nb->buttons == IM_NUMBER_BUTTONS_COMPACT) {
        const im_fixed after = im_value(&palette, IM_VALUE_NumberBoxPopupIndicatorMargin)[2], middle = box.top + (box.bottom - box.top) / 2;
        const im_fixed left = rtl ? box.left + after : box.right - after - INDICATOR;
        p.indicator = (im_rect){left, middle - INDICATOR / 2, left + INDICATOR, middle + INDICATOR / 2};
        if (nb->open) {
            const im_fixed edge = im_value(&palette, IM_VALUE_NumberBoxPopupBorderThickness)[0], in = edge + POPUP_PADDING;
            const im_fixed wide = POPUP_BUTTON + 2 * in, high = 2 * POPUP_BUTTON + POPUP_BETWEEN + 2 * in;
            const im_fixed beside = im_value(&palette, IM_VALUE_NumberBoxPopupHorizonalOffset)[0];
            im_fixed x = rtl ? box.left - beside - wide : box.right + beside; /* the Popup stands in the empty column after the text box */
            im_fixed y = box.top + im_value(&palette, IM_VALUE_NumberBoxPopupVerticalOffset)[0];
            if (nb->room.right > nb->room.left && nb->room.bottom > nb->room.top) {
                if (x > nb->room.right - wide) x = nb->room.right - wide;
                if (x < nb->room.left) x = nb->room.left;
                if (y > nb->room.bottom - high) y = nb->room.bottom - high;
                if (y < nb->room.top) y = nb->room.top;
            }
            p.popup = (im_rect){x, y, x + wide, y + high};
            p.up = (im_rect){x + in, y + in, x + in + POPUP_BUTTON, y + in + POPUP_BUTTON};
            p.down = (im_rect){x + in, p.up.bottom + POPUP_BETWEEN, x + in + POPUP_BUTTON, p.up.bottom + POPUP_BETWEEN + POPUP_BUTTON};
        }
    }
    nb->parts = p;
    if (!has_peer(nb)) return;
    /* Whoever hears of one may end the box, and its peers go with it. */
    im_peer_tree *tree = nb->peer_tree, *up = nb->up.peer_tree, *down = nb->down.peer_tree;
    const im_peer_id id = nb->peer_id, first = nb->up.peer_id, second = nb->down.peer_id;
    (void)im_peer_set_bounds(tree, id, nb->text.bounds);
    if (up) (void)im_peer_set_bounds(up, first, p.up);
    if (down) (void)im_peer_set_bounds(down, second, p.down);
}

/* OnNumberBoxGotFocus and OnNumberBoxLostFocus, once the text has it or not. False when the box is gone. */
static bool follow_focus(im_number_box *nb, uint32_t now_ms) {
    if (nb->focused == nb->text.focused) return true;
    nb->focused = nb->text.focused;
    nb->open = nb->focused && nb->buttons == IM_NUMBER_BUTTONS_COMPACT;
    im_button_on_focus_lost(&nb->up, now_ms);
    im_button_on_focus_lost(&nb->down, now_ms);
    if (nb->buttons == IM_NUMBER_BUTTONS_COMPACT) {
        (void)im_button_set_hover(&nb->up, false, now_ms);
        (void)im_button_set_hover(&nb->down, false, now_ms);
    }
    place(nb);
    if (!nb->focused) return validate(nb, now_ms);
    guard g;
    enter(nb, &g);
    im_text_box_select(&nb->text, 0u, nb->text.edit.len);
    return leave(nb, &g);
}

void im_number_box_layout(im_number_box *nb, im_rect bounds, im_fixed scale, uint32_t now_ms) {
    if (!nb) return;
    nb->scale = scale > 0 ? scale : IM_ONE;
    im_text_box_layout(&nb->text, bounds, nb->scale, now_ms);
    im_state_buttons(nb, now_ms);
    place(nb);
}

im_fixed im_number_box_height(im_number_box *nb, im_fixed width, im_fixed scale) {
    return nb ? im_text_box_height(&nb->text, width, scale) : 0;
}

im_rect im_number_box_ink(im_number_box *nb) {
    return nb ? im_text_box_ink(&nb->text) : (im_rect){0};
}

im_rect im_number_box_popup(const im_number_box *nb) {
    if (!nb || !nb->open) return (im_rect){0};
    const im_palette palette = own_palette(nb);
    const im_thickness out = im_shadow_outset(im_value(&palette, IM_VALUE_NumberBoxPopupShadowDepth)[0], palette.theme);
    const im_rect p = nb->parts.popup;
    return (im_rect){p.left - out.left, p.top - out.top, p.right + out.right, p.bottom + out.bottom};
}

/* ---- Input. ---- */

/* The part of the box or the pop-up that belongs to the buttons: InputEater, and all of the pop-up. */
static bool over_buttons(const im_number_box *nb, im_fixed x, im_fixed y) {
    im_rect r = nb->parts.popup;
    if (nb->buttons == IM_NUMBER_BUTTONS_INLINE) {
        r = nb->text.parts.box;
        if (nb->text.flow_rtl) r.right = r.left + COLUMN - SPIN_MARGIN;
        else r.left = r.right - COLUMN + SPIN_MARGIN;
    }
    return contains(r, x, y);
}

/* A finger needs more room than the button shows. */
static im_rect finger_target(const im_number_box *nb, bool up) {
    im_rect r = up ? nb->parts.up : nb->parts.down;
    if (r.right <= r.left) return r;
    const im_fixed least = DIP(IM_TOUCH_MIN_DIP), high = r.bottom - r.top;
    if (nb->buttons == IM_NUMBER_BUTTONS_COMPACT) {
        const im_fixed between = nb->parts.up.bottom + POPUP_BETWEEN / 2;
        return up ? (im_rect){nb->parts.popup.left, nb->parts.popup.top, nb->parts.popup.right, between}
                  : (im_rect){nb->parts.popup.left, between, nb->parts.popup.right, nb->parts.popup.bottom};
    }
    if (high < least) {
        r.top -= (least - high) / 2;
        r.bottom = r.top + least;
    }
    /* Beside a button that empties the text there is only the column, and the two share it: that button keeps its own 40. */
    const im_rect box = nb->text.parts.box;
    const im_fixed wide = nb->text.clear_visible ? COLUMN / 2 : least;
    if (nb->text.flow_rtl) r.left = up ? box.left + wide : box.left, r.right = r.left + wide;
    else r.right = up ? box.right - wide : box.right, r.left = r.right - wide;
    return r;
}

/* The buttons at these places take the event, or the text does. True when it was used. Look at the guard after it. */
static bool point(im_number_box *nb, const im_input_event *ev, const im_rect places[2], im_focus_manager *focus, const guard *g, uint32_t now_ms, bool *repaint) {
    const im_fixed x = (im_fixed)((int64_t)ev->dev_x * IM_ONE / nb->scale), y = (im_fixed)((int64_t)ev->dev_y * IM_ONE / nb->scale);
    const bool finger = ev->device == IM_DEVICE_TOUCH, held = nb->up.pointer_pressed || nb->down.pointer_pressed;
    const bool mine = over_buttons(nb, x, y) || (finger && ev->kind == IM_INPUT_POINTER_DOWN && (contains(places[0], x, y) || contains(places[1], x, y)));
    bool did = false, used = false;
    for (int i = 0; i < 2; i++) {
        im_button *btn = i ? &nb->down : &nb->up;
        if (ev->kind == IM_INPUT_POINTER_LEAVE) did = im_button_set_hover(btn, false, now_ms) || did;
        /* A finger's places meet here, so none of them grows as the place of a button that stands alone does. */
        else if (finger && !btn->pointer_pressed && !contains(places[i], x, y)) continue;
        else if (ev->kind != IM_INPUT_SECONDARY_DOWN && ev->kind != IM_INPUT_SECONDARY_UP) {
            bool one = false;
            used = im_button_handle_event(btn, ev, places[i], nb->scale, NULL, now_ms, &one) || used;
            did = did || one;
            if (g->gone) return true;
            if (finger && !btn->pointer_pressed) did = im_button_set_hover(btn, false, now_ms) || did;
        }
    }
    const bool selects = nb->text.selecting || nb->text.touching || nb->text.gripper || nb->text.clear_pressed;
    if (held || used || (mine && !selects)) {
        did = im_text_box_set_hover(&nb->text, false, now_ms) || did;
        *repaint = did;
        return used || ev->kind != IM_INPUT_POINTER_MOVE;
    }
    used = im_text_box_on_event(&nb->text, ev, nb->text.bounds, nb->scale, focus, now_ms, repaint);
    *repaint = *repaint || did;
    return used;
}

static bool on_pointer(im_number_box *nb, const im_input_event *ev, im_focus_manager *focus, const guard *g, uint32_t now_ms, bool *repaint) {
    const im_rect places[2] = {nb->parts.up, nb->parts.down};
    return point(nb, ev, places, focus, g, now_ms, repaint);
}

/* A pen presses what it points at, as the mouse does; in the text it is the pen of the text box. */
static bool on_pen(im_number_box *nb, const im_input_event *ev, im_focus_manager *focus, const guard *g, uint32_t now_ms, bool *repaint) {
    return on_pointer(nb, ev, focus, g, now_ms, repaint);
}

static bool on_touch(im_number_box *nb, const im_input_event *ev, im_focus_manager *focus, const guard *g, uint32_t now_ms, bool *repaint) {
    const im_rect places[2] = {finger_target(nb, true), finger_target(nb, false)};
    return point(nb, ev, places, focus, g, now_ms, repaint);
}

/* The arrows and pages step as the key goes down, and what an input method composes is taken in first, as in the text box. Enter and
   Escape act as they come up, and belong to the input method while it composes. True when it was used. */
static bool on_key(im_number_box *nb, const im_input_event *ev, uint32_t now_ms, bool *repaint) {
    if (!nb->text.focused || !usable(nb)) return false;
    if (ev->kind == IM_INPUT_KEY_DOWN) {
        const bool small = ev->key == IM_VK_UP || ev->key == IM_VK_DOWN, more = ev->key == IM_VK_UP || ev->key == IM_VK_PRIOR;
        if (!small && ev->key != IM_VK_PRIOR && ev->key != IM_VK_NEXT) return false;
        const im_number by = small ? nb->small_change : nb->large_change;
        (void)step_by(nb, more ? by : minus(by), now_ms);
    } else if (nb->text.composed_len) return false;
    else if (ev->key == IM_VK_RETURN) (void)validate(nb, now_ms);
    else if (ev->key == IM_VK_ESCAPE) (void)write_text(nb, now_ms);
    else return false;
    *repaint = true;
    return true;
}

static im_peer_result name_text(im_number_box *nb);

static bool on_event(im_number_box *nb, const im_input_event *ev, im_focus_manager *focus, const guard *g, uint32_t now_ms, bool *repaint) {
    if (is_owed(nb)) {
        *repaint = true;
        if (!write_text(nb, now_ms)) return false;
    }
    switch (ev->kind) {
    case IM_INPUT_KEY_DOWN:
    case IM_INPUT_KEY_UP:
        if (on_key(nb, ev, now_ms, repaint)) return true;
        break;
    case IM_INPUT_POINTER_WHEEL: {
        const im_fixed x = (im_fixed)((int64_t)ev->dev_x * IM_ONE / nb->scale), y = (im_fixed)((int64_t)ev->dev_y * IM_ONE / nb->scale);
        if (!nb->text.focused || !usable(nb) || !ev->wheel_dy || (!contains(nb->text.bounds, x, y) && !contains(nb->parts.popup, x, y))) break;
        *repaint = true;
        (void)step_by(nb, ev->wheel_dy > 0 ? nb->small_change : minus(nb->small_change), now_ms);
        return true;
    }
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_LEAVE:
    case IM_INPUT_POINTER_CANCEL:
    case IM_INPUT_SECONDARY_DOWN:
    case IM_INPUT_SECONDARY_UP:
        if (!usable(nb)) return false;
        if (ev->device == IM_DEVICE_TOUCH) return on_touch(nb, ev, focus, g, now_ms, repaint);
        return ev->device == IM_DEVICE_PEN ? on_pen(nb, ev, focus, g, now_ms, repaint) : on_pointer(nb, ev, focus, g, now_ms, repaint);
    case IM_INPUT_FOCUS_LOST:
        for (int i = 0; i < 2; i++) (void)im_button_handle_event(i ? &nb->down : &nb->up, ev, (im_rect){0}, nb->scale, NULL, now_ms, NULL);
        break;
    case IM_INPUT_NUMBER_FORMAT_CHANGED: { /* a text that the user typed stays, and is read in the new form */
        const bool own = as_written(nb);
        (void)im_host_number_format(nb->text.host, &nb->format);
        name_text(nb);
        *repaint = true;
        if (own) (void)write_text(nb, now_ms);
        return false; /* it is for all controls of the window */
    }
    default: break;
    }
    return im_text_box_on_event(&nb->text, ev, nb->text.bounds, nb->scale, focus, now_ms, repaint);
}

bool im_number_box_on_event(im_number_box *nb, const im_input_event *ev, im_rect bounds, im_fixed scale, im_focus_manager *focus,
                            uint32_t now_ms, bool *out_repaint) {
    bool own = false, *repaint = out_repaint ? out_repaint : &own;
    *repaint = false;
    if (!nb || !ev) return false;
    if (scale <= 0) scale = IM_ONE;
    nb->now_ms = now_ms;
    if (!same_rect(bounds, nb->text.bounds) || scale != nb->scale) im_number_box_layout(nb, bounds, scale, now_ms);
    guard g;
    enter(nb, &g);
    const bool used = on_event(nb, ev, focus, &g, now_ms, repaint);
    if (!g.gone && nb->focused != nb->text.focused) {
        *repaint = true;
        (void)follow_focus(nb, now_ms);
    }
    (void)leave(nb, &g);
    return used;
}

/* ---- Time. ---- */

bool im_number_box_step(im_number_box *nb, uint32_t now_ms) {
    if (!nb) return false;
    bool dirty = false;
    nb->now_ms = now_ms;
    guard g;
    enter(nb, &g);
    for (int i = 0; i < 2 && !g.gone; i++) {
        im_button *btn = i ? &nb->down : &nb->up;
        dirty = im_engine_states_is_animating(&btn->sm, now_ms) || dirty;
        dirty = im_button_step_repeat(btn, now_ms, NULL) || dirty;
    }
    if (!g.gone && is_owed(nb)) {
        (void)write_text(nb, now_ms);
        dirty = g.gone || !nb->unwritten || dirty;
    }
    if (!g.gone) dirty = im_text_box_step(&nb->text, now_ms) || dirty;
    if (!g.gone && nb->focused != nb->text.focused) {
        dirty = true;
        (void)follow_focus(nb, now_ms);
    }
    return !leave(nb, &g) || dirty;
}

bool im_number_box_next_delay_ms(const im_number_box *nb, uint32_t now_ms, uint32_t *out_delay_ms) {
    if (!nb || !out_delay_ms) return false;
    uint32_t best = UINT32_MAX, ms = 0;
    if (im_text_box_next_delay_ms(&nb->text, now_ms, &ms)) best = ms;
    if (im_button_next_delay_ms(&nb->up, now_ms, &ms) && ms < best) best = ms;
    if (im_button_next_delay_ms(&nb->down, now_ms, &ms) && ms < best) best = ms;
    if (is_owed(nb) && best > OWED_MS) best = OWED_MS;
    if (nb->focused != nb->text.focused) best = 0;
    if (best == UINT32_MAX) return false;
    *out_delay_ms = best;
    return true;
}

/* ---- Paint. ---- */

static void draw_glyph(const im_number_box *nb, im_surface *surface, im_icon_id icon, im_rect in, im_fixed size, uint32_t argb, bool enabled) {
    const im_fixed x = in.left + (in.right - in.left - size) / 2, y = in.top + (in.bottom - in.top - size) / 2;
    const im_rect at = {x, y, x + size, y + size};
    const uint32_t ink = im_text_ink(surface, argb, enabled); /* WinUI's sign is a letter of its symbol font */
    im_text_plate(surface, px_rect(at, surface->scale));
    (void)im_icon_draw(surface, nb->text.alloc, icon, IM_ICON_REGULAR, at, ink, ink, false);
}

static void draw_button(const im_number_box *nb, im_surface *surface, const im_button *btn, im_rect at, const im_fixed *edge, im_fixed glyph, uint32_t now_ms) {
    const im_palette *palette = &surface->palette;
    const im_fixed scale = surface->scale, *corner = im_value(palette, IM_VALUE_ControlCornerRadius);
    const im_radii round = {scaled(corner[0], scale), scaled(corner[1], scale), scaled(corner[2], scale), scaled(corner[3], scale)};
    const uint32_t fill = im_engine_states_sample_color(&btn->sm, "ContentPresenter", "Background", now_ms,
                                                        im_brush_over(palette, IM_BRUSH_TextControlButtonBackground, 0, IM_ONE, scale));
    const uint32_t line = im_engine_states_sample_color(&btn->sm, "ContentPresenter", "BorderBrush", now_ms,
                                                        im_brush_over(palette, IM_BRUSH_TextControlButtonBorderBrush, 0, IM_ONE, scale));
    const uint32_t ink = im_engine_states_sample_color(&btn->sm, "ContentPresenter", "Foreground", now_ms,
                                                       im_brush_over(palette, IM_BRUSH_TextControlButtonForeground, 0, IM_ONE, scale));
    const im_rect px = px_rect(at, scale);
    const bool rtl = nb->text.flow_rtl;
    im_fixed e[4];
    for (int i = 0; i < 4; i++) {
        const im_fixed v = edge[rtl && !(i & 1) ? 2 - i : i];
        e[i] = v > 0 && whole(scaled(v, scale)) < IM_ONE ? IM_ONE : whole(scaled(v, scale));
    }
    /* The ground of a button beside the text ends where its border begins. In the pop-up it lies under all of the border, which only a contrast
       theme has and which nobody sees there. */
    const bool under = nb->buttons != IM_NUMBER_BUTTONS_INLINE;
    if (fill >> 24) im_fill_argb(surface, under ? px : (im_rect){px.left + e[0], px.top + e[1], px.right - e[2], px.bottom - e[3]}, under ? round : im_grow(round, -(e[1] / 2)), fill);
    if (line >> 24 && (e[0] || e[1] || e[2] || e[3])) im_stroke_edges_argb(surface, px, round, e[0], e[1], e[2], e[3], line);
    draw_glyph(nb, surface, btn == &nb->up ? IM_ICON_CHEVRON_UP : IM_ICON_CHEVRON_DOWN, at, glyph, ink, im_button_is_enabled(btn));
}

void im_number_box_draw(im_number_box *nb, im_surface *surface, uint32_t now_ms) {
    if (!nb || !surface || !surface->pixels || surface->scale <= 0) return;
    if (surface->scale != nb->scale) im_number_box_layout(nb, nb->text.bounds, surface->scale, now_ms);
    im_text_box_draw(&nb->text, surface, now_ms);
    if (nb->buttons == IM_NUMBER_BUTTONS_INLINE) {
        const im_fixed *edge = im_value(&surface->palette, IM_VALUE_NumberBoxSpinButtonBorderThickness), glyph = scaled(nb->text.font_size, nb->text.text_scale);
        draw_button(nb, surface, &nb->up, nb->parts.up, edge, glyph, now_ms);
        draw_button(nb, surface, &nb->down, nb->parts.down, edge, glyph, now_ms);
    } else if (nb->buttons == IM_NUMBER_BUTTONS_COMPACT) {
        draw_glyph(nb, surface, IM_ICON_EXPLORE_CONTENT, nb->parts.indicator, INDICATOR,
                   im_brush_over(&surface->palette, IM_BRUSH_NumberBoxPopupIndicatorForeground, 0, IM_ONE, surface->scale), true);
    }
}

void im_number_box_draw_popup(im_number_box *nb, im_surface *surface, uint32_t now_ms) {
    if (!nb || !nb->open || !surface || !surface->pixels || surface->scale <= 0) return;
    const im_palette *palette = &surface->palette;
    const im_fixed scale = surface->scale, *corner = im_value(palette, IM_VALUE_OverlayCornerRadius);
    const im_radii round = {scaled(corner[0], scale), scaled(corner[1], scale), scaled(corner[2], scale), scaled(corner[3], scale)};
    const im_rect px = px_rect(nb->parts.popup, scale);
    const im_fixed edge = whole(scaled(im_value(palette, IM_VALUE_NumberBoxPopupBorderThickness)[0], scale));
    (void)im_shadow_draw(surface, &nb->shadow, px, round, im_value(palette, IM_VALUE_NumberBoxPopupShadowDepth)[0]);
    im_fill(surface, im_inset(px, edge), im_grow(round, -edge / 2), IM_BRUSH_NumberBoxPopupBackground);
    im_stroke(surface, px, round, edge < IM_ONE ? IM_ONE : edge, IM_BRUSH_NumberBoxPopupBorderBrush);
    const im_fixed *spin = im_value(palette, IM_VALUE_NumberBoxPopupSpinButtonBorderThickness);
    const im_fixed glyph = scaled(POPUP_GLYPH, nb->text.text_scale);
    draw_button(nb, surface, &nb->up, nb->parts.up, spin, glyph, now_ms);
    draw_button(nb, surface, &nb->down, nb->parts.down, spin, glyph, now_ms);
}

/* ---- Automation. ---- */

static size_t put(char *to, size_t at, const char *s) {
    for (; s && *s; s++) to[at++] = *s;
    return at;
}

/* ReevaluateForwardedUIAProperties: the text is named by the box and says the limits. */
static im_peer_result name_text(im_number_box *nb) {
    if (!has_peer(nb) || nb->text.peer_tree != nb->peer_tree) return IM_PEER_OK;
    im_peer_tree *tree = nb->peer_tree;
    const im_peer_id id = nb->peer_id, text = nb->text.peer_id;
    im_peer_result said = im_peer_set_name(tree, id, nb->name ? nb->name : "", length(nb->name));
    if (!im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED; /* a listener may have ended the box */
    const im_peer_result header = im_peer_set_header(tree, id, nb->text.header ? nb->text.header : "", length(nb->text.header));
    if (!im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED;
    if (said == IM_PEER_OK) said = header;
    const char *name = nb->name && nb->name[0] ? nb->name : nb->text.header;
    if (!name || !name[0]) {
        (void)im_peer_set_name(tree, text, "", 0u);
        return im_peer_is_alive(tree, id) ? said : IM_PEER_ERR_REMOVED;
    }
    const im_allocator a = nb->text.alloc;
    const size_t cap = length(name) + length(nb->minimum_label) + length(nb->maximum_label) + 2u * IM_NUMBER_TEXT_BYTES + 5u;
    char *all = a.alloc(a.ctx, cap);
    if (!all) return IM_PEER_ERR_NO_MEMORY;
    im_number_format format;
    (void)im_host_number_format(nb->text.host, &format);
    size_t n = put(all, 0u, name);
    for (int i = 0; i < 2; i++) {
        const im_number limit = i ? nb->maximum : nb->minimum;
        if (limit.none) continue;
        all[n++] = ' ';
        n = put(all, n, i ? nb->maximum_label : nb->minimum_label);
        all[n++] = ' ';
        n += im_number_write(limit, &nb->look, &format, all + n, cap - n);
    }
    const im_peer_result named = im_peer_set_name(tree, text, all, n);
    a.free(a.ctx, all, cap);
    if (!im_peer_is_alive(tree, id)) return IM_PEER_ERR_REMOVED;
    return said == IM_PEER_OK ? named : said;
}

/* The inline buttons have peers. Those of the pop-up have none, as WinUI hides them from a screen reader: the keys do the same. */
static im_peer_result tell_buttons(im_number_box *nb) {
    im_peer_id id;
    im_peer_result all = IM_PEER_OK;
    im_peer_tree *tree = has_peer(nb) ? nb->peer_tree : NULL;
    const im_peer_id own = nb->peer_id;
    for (int i = 0; i < 2; i++) {
        if (tree && !im_peer_is_alive(tree, own)) return IM_PEER_ERR_REMOVED; /* a listener may have ended the box */
        im_button *btn = i ? &nb->down : &nb->up;
        if (tree && nb->buttons == IM_NUMBER_BUTTONS_INLINE) {
            const im_peer_result made = im_button_create_peer(btn, tree, own, &id);
            if (made != IM_PEER_OK) {
                all = made;
                continue;
            }
            im_peer_info info;
            if (im_peer_get_info(tree, id, &info) == IM_PEER_OK)
                (void)im_peer_set_state_flags(tree, id, info.state_flags & ~(uint32_t)IM_PEER_STATE_KEYBOARD_FOCUSABLE);
        } else if (btn->peer_tree && btn->peer_id != IM_PEER_NONE) {
            (void)im_peer_remove(btn->peer_tree, btn->peer_id);
        }
    }
    return tree && !im_peer_is_alive(tree, own) ? IM_PEER_ERR_REMOVED : all;
}

/* The peers of the box and its parts in the tree that it leaves. They say nothing from here: a listener in the new tree may end the box. */
typedef struct held_peers {
    im_peer_tree *tree;
    struct { im_peer_id id; im_peer_voice voice; } of[4]; /* the box, its text and its two buttons */
} held_peers;

static void each_peer(im_number_box *nb, im_peer_tree **trees[4], im_peer_id *ids[4]) {
    trees[0] = &nb->peer_tree, ids[0] = &nb->peer_id;
    trees[1] = &nb->text.peer_tree, ids[1] = &nb->text.peer_id;
    trees[2] = &nb->up.peer_tree, ids[2] = &nb->up.peer_id;
    trees[3] = &nb->down.peer_tree, ids[3] = &nb->down.peer_id;
}

static held_peers hold_peers(im_number_box *nb) {
    held_peers held = {.tree = nb->peer_tree};
    im_peer_tree **trees[4];
    im_peer_id *ids[4];
    each_peer(nb, trees, ids);
    for (int i = 0; i < 4; i++) {
        if (*trees[i] != held.tree || im_peer_mute(held.tree, *ids[i], &held.of[i].voice) != IM_PEER_OK) continue;
        held.of[i].id = *ids[i];
        *trees[i] = NULL;
        *ids[i] = IM_PEER_NONE;
    }
    return held;
}

/* The new peers did not come about and nobody ended the box: the old ones answer for it as before. */
static void put_back(im_number_box *nb, const held_peers *held) {
    im_peer_tree **trees[4];
    im_peer_id *ids[4];
    each_peer(nb, trees, ids);
    for (int i = 0; i < 4; i++) {
        if (im_peer_unmute(held->tree, held->of[i].id, &held->of[i].voice) != IM_PEER_OK) continue;
        *trees[i] = held->tree;
        *ids[i] = held->of[i].id;
    }
}

static im_peer_result peer_range(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_peer_range_info *out) {
    (void)tree;
    (void)peer;
    const im_number_box *nb = ctx;
    if (!nb || !out) return IM_PEER_ERR_INVALID;
    *out = (im_peer_range_info){.value = nb->value, .minimum = nb->minimum, .maximum = nb->maximum, .small_change = nb->small_change, .large_change = nb->large_change};
    return IM_PEER_OK;
}

static im_peer_result peer_set_range(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx, im_number value) {
    im_number_box *nb = ctx;
    if (!nb) return IM_PEER_ERR_INVALID;
    if (!usable(nb)) return IM_PEER_ERR_DISABLED;
    if (!value.none && (above(nb, value) || below(nb, value))) return IM_PEER_ERR_OUT_OF_RANGE;
    const bool was = nb->quiet;
    nb->quiet = true;
    (void)take_value(nb, value, nb->text.blink.last_activity_ms);
    if (im_peer_is_alive(tree, peer)) nb->quiet = was;
    return IM_PEER_OK;
}

static void peer_removed(im_peer_tree *tree, im_peer_id peer, IM_CONTEXT void *ctx) {
    im_number_box *nb = ctx;
    if (!nb || nb->peer_tree != tree || nb->peer_id != peer) return;
    nb->peer_tree = NULL;
    nb->peer_id = IM_PEER_NONE;
}

static const im_peer_pattern_ops PEER_OPS = {.range_get = peer_range, .range_set_value = peer_set_range};

im_peer_result im_number_box_create_peer(im_number_box *nb, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id) {
    if (!nb || !tree || !out_id) return IM_PEER_ERR_INVALID;
    *out_id = IM_PEER_NONE;
    if (has_peer(nb) && nb->peer_tree == tree) {
        *out_id = nb->peer_id;
        return IM_PEER_OK;
    }
    const im_peer_desc desc = {
        .role = IM_ROLE_SPINNER,
        .state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT | (nb->text.is_enabled ? IM_PEER_STATE_ENABLED : 0u),
        .bounds = nb->text.bounds, .inventory_id = IM_NUMBER_BOX_INVENTORY_ID, .class_name = "Microsoft.UI.Xaml.Controls.NumberBox",
        .header_text = nb->text.header, .header_text_len = length(nb->text.header),
        .pattern_mask = IM_PAT_RANGE_VALUE, .pattern_ops = &PEER_OPS, .pattern_ctx = nb, .on_removed = peer_removed,
        .owner_tree = &nb->peer_tree, .owner_id = &nb->peer_id, /* set before a listener hears of it, which may end the box */
    };
    held_peers held = {0};
    if (has_peer(nb)) held = hold_peers(nb);
    im_peer_id id = IM_PEER_NONE, inner = IM_PEER_NONE;
    im_peer_result result = im_peer_create(tree, parent, &desc, &id);
    if (result == IM_PEER_OK) {
        /* Whoever hears of any of this may end the box, and the peer goes with it. All of it is there in the end, or nothing. */
        result = im_text_box_create_peer(&nb->text, tree, id, &inner);
        if (result == IM_PEER_OK) result = name_text(nb);
        if (result == IM_PEER_OK) result = tell_buttons(nb);
        if (result == IM_PEER_OK) place(nb);
        if (!im_peer_is_alive(tree, id)) result = IM_PEER_ERR_REMOVED;
    }
    const bool stays = result != IM_PEER_OK && result != IM_PEER_ERR_REMOVED;
    if (stays && held.tree) put_back(nb, &held); /* before anybody hears that the new ones go */
    if (result != IM_PEER_OK && id != IM_PEER_NONE && im_peer_is_alive(tree, id)) (void)im_peer_remove(tree, id);
    if (!stays && held.tree) (void)im_peer_remove(held.tree, held.of[0].id);
    if (result == IM_PEER_OK && !im_peer_is_alive(tree, id)) result = IM_PEER_ERR_REMOVED;
    if (result == IM_PEER_OK) *out_id = id;
    return result;
}

int im_number_box_activate(im_number_box *ctl) {
    if (!ctl || !im_text_box_activate(&ctl->text)) return 0;
    guard g;
    enter(ctl, &g);
    (void)follow_focus(ctl, ctl->text.blink.last_activity_ms);
    return leave(ctl, &g) && ctl->text.focused;
}

/* ---- Life and settings. ---- */

/* The buttons beside the text and those of the pop-up are two templates of NumberBox.xaml. */
static void set_button_template(im_number_box *nb, const im_palette *palette) {
    const im_engine_template_id id = nb->buttons == IM_NUMBER_BUTTONS_COMPACT ? IM_ENGINE_TEMPLATE_NUMBER_BOX_POPUP_SPIN : IM_ENGINE_TEMPLATE_NUMBER_BOX_SPIN;
    im_button *const both[2] = {&nb->up, &nb->down};
    for (int i = 0; i < 2; i++) {
        im_engine_states_init(&both[i]->sm, id, palette);
        if (nb->text.node) im_engine_states_set_resource_context(&both[i]->sm, nb->text.node, palette);
        im_engine_states_set_reduced_motion(&both[i]->sm, nb->reduced_motion, 0u);
        (void)im_engine_states_go_to(&both[i]->sm, both[i]->is_enabled ? "Normal" : "Disabled", 0u);
    }
}

bool im_number_box_init(im_number_box *ctl, im_allocator alloc, const im_host *host, const im_palette *palette) {
    if (!ctl) return false;
    *ctl = (im_number_box){.value = im_number_none(), .minimum = im_number_none(), .maximum = im_number_none(), .small_change = im_number_make(1, 0),
        .large_change = im_number_make(10, 0), .minimum_label = "Minimum", .maximum_label = "Maximum", .scale = IM_ONE, .peer_id = IM_PEER_NONE};
    if (!im_text_box_init(&ctl->text, alloc, host, palette)) return false;
    ctl->text.scope = IM_TEXT_SCOPE_NUMBER;
    (void)im_host_number_format(host, &ctl->format);
    im_engine_states_init(&ctl->text.sm, IM_ENGINE_TEMPLATE_NUMBER_BOX_TEXT, palette);
    im_engine_states_init(&ctl->sm, IM_ENGINE_TEMPLATE_NUMBER_BOX, palette);
    im_shadow_cache_init(&ctl->shadow, alloc, 0u);
    im_button *const both[2] = {&ctl->up, &ctl->down};
    for (int i = 0; i < 2; i++) {
        im_button_init(both[i], IM_BUTTON, palette);
        im_button_set_repeat(both[i], true, 0u, 0u);
        im_button_set_label(both[i], NULL, i ? "Decrease" : "Increase", 8u);
        both[i]->on_click = on_button;
        both[i]->on_click_ctx = ctl;
    }
    set_button_template(ctl, palette);
    im_number_box_set_buttons(ctl, IM_NUMBER_BUTTONS_HIDDEN, 0u);
    return true;
}

void im_number_box_destroy(im_number_box *nb) {
    if (!nb || !nb->text.alloc.free) return;
    if (nb->destroyed) *nb->destroyed = true;
    im_button_destroy(&nb->up);
    im_button_destroy(&nb->down);
    im_shadow_cache_destroy(&nb->shadow);
    im_text_box_destroy(&nb->text);
    im_peer_tree *tree = nb->peer_tree;
    const im_peer_id id = nb->peer_id;
    *nb = (im_number_box){.peer_id = IM_PEER_NONE};
    if (tree && id != IM_PEER_NONE && im_peer_is_alive(tree, id)) (void)im_peer_remove(tree, id);
}

void im_number_box_attach_node(im_number_box *nb, im_node *node, const im_palette *window_palette) {
    if (!nb) return;
    im_text_box_attach_node(&nb->text, node, window_palette);
    im_engine_states_set_resource_context(&nb->sm, node, window_palette);
    im_engine_states_set_resource_context(&nb->up.sm, node, window_palette);
    im_engine_states_set_resource_context(&nb->down.sm, node, window_palette);
}

void im_number_box_set_labels(im_number_box *nb, const char *header, const char *placeholder, const char *description) {
    if (!nb) return;
    im_text_box_set_labels(&nb->text, header, placeholder, description);
    name_text(nb);
    place(nb);
}

void im_number_box_set_name(im_number_box *nb, const char *name) {
    if (!nb) return;
    nb->name = name;
    name_text(nb);
}

bool im_number_box_set_value(im_number_box *nb, im_number value, uint32_t now_ms) {
    if (!nb || value.none) return false;
    (void)take_value(nb, value, now_ms);
    return true;
}

void im_number_box_clear(im_number_box *nb, uint32_t now_ms) {
    if (nb) (void)take_value(nb, im_number_none(), now_ms);
}

void im_number_box_set_limits(im_number_box *nb, im_number minimum, im_number maximum, uint32_t now_ms) {
    if (!nb) return;
    if (!minimum.none && !maximum.none && im_number_compare(maximum, minimum) < 0) {
        const bool lower = im_number_compare(minimum, nb->minimum) == 0 && im_number_compare(maximum, nb->maximum) != 0;
        if (lower) minimum = maximum;
        else maximum = minimum;
    }
    nb->minimum = minimum;
    nb->maximum = maximum;
    name_text(nb);
    im_state_buttons(nb, now_ms);
    /* A text that the user still types stays as long as the number does. */
    if (im_number_compare(held(nb, nb->value), nb->value) != 0) (void)take_value(nb, nb->value, now_ms);
}

void im_number_box_set_steps(im_number_box *nb, im_number small_change, im_number large_change) {
    if (!nb) return;
    nb->small_change = small_change;
    nb->large_change = large_change;
}

void im_number_box_set_buttons(im_number_box *nb, im_number_buttons buttons, uint32_t now_ms) {
    static const char *const PLACES[] = {"SpinButtonsCollapsed", "SpinButtonsPopup", "SpinButtonsVisible"};
    if (!nb || (unsigned)buttons > IM_NUMBER_BUTTONS_INLINE) return;
    const im_palette palette = own_palette(nb);
    im_button_on_focus_lost(&nb->up, now_ms);
    im_button_on_focus_lost(&nb->down, now_ms);
    nb->up.pointer_over = nb->down.pointer_over = false;
    nb->buttons = buttons;
    nb->open = nb->focused && buttons == IM_NUMBER_BUTTONS_COMPACT;
    set_button_template(nb, &palette);
    im_text_box_set_tail(&nb->text, buttons == IM_NUMBER_BUTTONS_INLINE ? COLUMN : buttons == IM_NUMBER_BUTTONS_COMPACT ?
                         INDICATOR + im_value(&palette, IM_VALUE_NumberBoxPopupIndicatorMargin)[2] : 0, CLEAR_LEAST);
    (void)im_engine_states_go_to(&nb->text.sm, PLACES[buttons], now_ms);
    im_state_buttons(nb, now_ms);
    tell_buttons(nb);
    place(nb);
}

void im_number_box_set_rules(im_number_box *nb, bool wraps, bool calculates, bool keeps_invalid, uint32_t now_ms) {
    if (!nb) return;
    const bool other = nb->keeps_invalid != keeps_invalid;
    nb->wraps = wraps;
    nb->calculates = calculates;
    nb->keeps_invalid = keeps_invalid;
    if (other && !validate(nb, now_ms)) return;
    im_state_buttons(nb, now_ms);
}

void im_number_box_set_look(im_number_box *nb, const im_number_look *look, uint32_t now_ms) {
    if (!nb) return;
    nb->look = look ? *look : (im_number_look){0};
    name_text(nb);
    (void)write_text(nb, now_ms);
}

void im_number_box_set_enabled(im_number_box *nb, bool enabled, uint32_t now_ms) {
    if (!nb) return;
    guard g;
    enter(nb, &g);
    im_text_box_set_enabled(&nb->text, enabled, now_ms);
    if (!g.gone) (void)follow_focus(nb, now_ms);
    if (!leave(nb, &g)) return;
    im_state_buttons(nb, now_ms);
    im_peer_info info;
    if (has_peer(nb) && im_peer_get_info(nb->peer_tree, nb->peer_id, &info) == IM_PEER_OK)
        (void)im_peer_set_state_flags(nb->peer_tree, nb->peer_id, enabled ? info.state_flags | IM_PEER_STATE_ENABLED : info.state_flags & ~(uint32_t)IM_PEER_STATE_ENABLED);
}

bool im_number_box_set_density(im_number_box *nb, int density) {
    if (!nb || !im_text_box_set_density(&nb->text, density)) return false;
    place(nb);
    return true;
}

void im_number_box_set_rtl(im_number_box *nb, bool rtl) {
    if (!nb) return;
    im_text_box_set_rtl(&nb->text, rtl);
    place(nb);
}

void im_number_box_set_reduced_motion(im_number_box *nb, bool reduced, uint32_t now_ms) {
    if (!nb) return;
    nb->reduced_motion = reduced;
    im_engine_states_set_reduced_motion(&nb->up.sm, reduced, now_ms);
    im_engine_states_set_reduced_motion(&nb->down.sm, reduced, now_ms);
}

void im_number_box_set_focus(im_number_box *nb, bool focused, uint32_t now_ms) {
    if (!nb) return;
    guard g;
    enter(nb, &g);
    im_text_box_set_focus(&nb->text, focused, now_ms);
    if (!g.gone) (void)follow_focus(nb, now_ms);
    (void)leave(nb, &g);
}

bool im_number_box_set_hover(im_number_box *nb, bool hovered, uint32_t now_ms) {
    if (!nb) return false;
    bool did = im_text_box_set_hover(&nb->text, hovered, now_ms);
    if (hovered) return did;
    did = im_button_set_hover(&nb->up, false, now_ms) || did;
    return im_button_set_hover(&nb->down, false, now_ms) || did;
}

bool im_number_box_set_palette(im_number_box *nb, const im_palette *window_palette, uint32_t now_ms) {
    if (!nb || !window_palette || (unsigned)window_palette->theme > IM_THEME_HIGH_CONTRAST) return false;
    bool did = im_text_box_set_palette(&nb->text, window_palette, now_ms);
    did = im_engine_states_refresh_theme(&nb->sm, window_palette, now_ms) || did;
    did = im_button_refresh_theme(&nb->up, window_palette, now_ms) || did;
    did = im_button_refresh_theme(&nb->down, window_palette, now_ms) || did;
    place(nb);
    return did;
}

void im_number_box_validate(im_number_box *nb, uint32_t now_ms) {
    if (nb) (void)validate(nb, now_ms);
}

void im_number_box_step_by(im_number_box *nb, im_number change, uint32_t now_ms) {
    if (nb) (void)step_by(nb, change, now_ms);
}
