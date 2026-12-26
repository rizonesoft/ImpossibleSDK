/* A number box with its header and description, in each state of its template and with each place of its buttons. */
#include "samples/gallery/number_box.h"
#include "ui/controls/number_box.h"

static bool is(const char *a, const char *b) {
    while (*a && *a == *b) ++a, ++b;
    return *a == *b;
}

/* The state named, as VisualStateManager.GoToState sets it: it alone, on a box that has no focus. */
static bool show_state(im_number_box *nb, const char *state) {
    if (is(state, "Normal") || is(state, "UpSpinButtonEnabled") || is(state, "DownSpinButtonEnabled")) return true;
    if (is(state, "Disabled")) return !nb->text.is_enabled;
    if (is(state, "SpinButtonsCollapsed")) return nb->buttons == IM_NUMBER_BUTTONS_HIDDEN;
    if (is(state, "SpinButtonsVisible")) return nb->buttons == IM_NUMBER_BUTTONS_INLINE;
    if (is(state, "SpinButtonsPopup")) return nb->buttons == IM_NUMBER_BUTTONS_COMPACT;
    if (is(state, "UpSpinButtonDisabled")) im_button_set_enabled(&nb->up, false, 0u);
    else if (is(state, "DownSpinButtonDisabled")) im_button_set_enabled(&nb->down, false, 0u);
    else return false;
    return true;
}

/* Move a mouse there, and press it, as a window tells of it. */
static bool point(im_number_box *nb, im_rect at, bool press, im_fixed scale) {
    im_input_event ev = {.kind = IM_INPUT_POINTER_MOVE};
    ev.dev_x = (im_fixed)((int64_t)(at.left + (at.right - at.left) / 2) * scale >> 16);
    ev.dev_y = (im_fixed)((int64_t)(at.top + (at.bottom - at.top) / 2) * scale >> 16);
    bool paint;
    (void)im_number_box_on_event(nb, &ev, nb->text.bounds, scale, NULL, 0u, &paint);
    ev.kind = IM_INPUT_POINTER_DOWN;
    return !press || im_number_box_on_event(nb, &ev, nb->text.bounds, scale, NULL, 0u, &paint);
}

bool gallery_page_number_box(im_surface *s, im_allocator alloc, const gallery_number_box *show, im_fixed left, im_fixed top, im_fixed width,
                             bool (*inspect)(im_number_box *)) {
    im_number_box nb;
    if (!s || !show || !show->state || width <= 0 || !im_number_box_init(&nb, alloc, NULL, &s->palette)) return false;
    im_text_box_set_font(&nb.text, show->font, 0);
    im_number_box_set_labels(&nb, show->header, show->placeholder, show->description);
    if (show->text_scale) im_text_box_set_text_scale(&nb.text, show->text_scale);
    im_number_box_set_rtl(&nb, show->rtl);
    im_number_box_set_buttons(&nb, show->buttons, 0u);
    (void)im_number_box_set_value(&nb, show->value, 0u);
    im_number_box_set_enabled(&nb, !show->disabled, 0u);
    const im_fixed high = im_number_box_height(&nb, width, s->scale);
    im_number_box_layout(&nb, (im_rect){left, top, left + width, top + high}, s->scale, 0u);
    if (show->clear || show->popup || show->focused) im_number_box_set_focus(&nb, true, 0u);
    bool ok = true;
    if (show->pointer == GALLERY_NUMBER_OVER_TEXT) ok = point(&nb, (im_rect){nb.text.parts.content.left, nb.text.parts.content.top, nb.text.parts.content.left + 20 * IM_ONE, nb.text.parts.content.bottom}, false, s->scale);
    else if (show->pointer != GALLERY_NUMBER_NO_POINTER) ok = point(&nb, nb.parts.up, show->pointer == GALLERY_NUMBER_PRESSES_UP, s->scale);
    (void)im_number_box_set_value(&nb, show->value, 0u); /* a press has made it one more */
    im_text_box_select(&nb.text, 0u, 0u);
    if (!show->clear && !show->focused) nb.text.focused = nb.text.clear_visible = false;
    im_text_box_layout(&nb.text, nb.text.bounds, s->scale, 0u);
    /* What the focus shows, on a text that looks as it does without it. */
    if (show->clear || show->popup) (void)im_engine_states_go_to(&nb.text.sm, "Normal", 0u);
    nb.text.focused = show->focused;
    nb.text.blink.visible = false; /* the caret is between two blinks */
    ok = show_state(&nb, show->state) && ok;
    im_number_box_draw(&nb, s, 1000u);
    if (show->popup) im_number_box_draw_popup(&nb, s, 1000u);
    ok = ok && (!inspect || inspect(&nb));
    im_number_box_destroy(&nb);
    return ok;
}
