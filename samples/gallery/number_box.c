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

bool gallery_page_number_box(im_surface *s, im_allocator alloc, const gallery_number_box *show, im_fixed left, im_fixed top, im_fixed width,
                             bool (*inspect)(im_number_box *)) {
    im_number_box nb;
    if (!s || !show || !show->state || width <= 0 || !im_number_box_init(&nb, alloc, NULL, &s->palette)) return false;
    im_text_box_set_font(&nb.text, show->font, 0);
    im_number_box_set_labels(&nb, show->header, show->placeholder, show->description);
    im_number_box_set_rtl(&nb, show->rtl);
    im_number_box_set_buttons(&nb, show->buttons, 0u);
    (void)im_number_box_set_value(&nb, show->value, 0u);
    im_number_box_set_enabled(&nb, !show->disabled, 0u);
    const im_fixed high = im_number_box_height(&nb, width, s->scale);
    im_number_box_layout(&nb, (im_rect){left, top, left + width, top + high}, s->scale, 0u);
    if (show->clear || show->popup) im_number_box_set_focus(&nb, true, 0u);
    /* What the focus shows, on a text that looks as it does without it. */
    im_text_box_select(&nb.text, 0u, 0u);
    (void)im_engine_states_go_to(&nb.text.sm, "Normal", 0u);
    if (!show->clear) nb.text.focused = nb.text.clear_visible = false;
    im_text_box_layout(&nb.text, nb.text.bounds, s->scale, 0u);
    nb.text.focused = false;
    bool ok = show_state(&nb, show->state);
    im_number_box_draw(&nb, s, 1000u);
    if (show->popup) im_number_box_draw_popup(&nb, s, 1000u);
    ok = ok && (!inspect || inspect(&nb));
    im_number_box_destroy(&nb);
    return ok;
}
