/* A text box with its header and description, in each state of its template. */
#include "samples/gallery/text_box.h"
#include "ui/controls/text_box.h"

static bool is(const char *a, const char *b) {
    while (*a && *a == *b) ++a, ++b;
    return *a == *b;
}

static size_t length(const char *text) {
    size_t n = 0;
    while (text[n]) ++n;
    return n;
}

/* The state named, as VisualStateManager.GoToState sets it: it alone, on a box that has no focus and so no caret. */
static bool show_state(im_text_box *tb, const char *state) {
    if (is(state, "Normal") || is(state, "ButtonCollapsed")) return true;
    if (is(state, "Disabled")) im_text_box_set_enabled(tb, false, 0u);
    else if (is(state, "PointerOver")) (void)im_text_box_set_hover(tb, true, 0u);
    else if (is(state, "Focused") || is(state, "ButtonVisible")) im_text_box_set_focus(tb, true, 0u);
    else return false;
    return true;
}

bool gallery_page_text_box(im_surface *s, im_allocator alloc, const gallery_text_box *show, im_fixed left, im_fixed top, im_fixed width,
                           bool (*inspect)(im_text_box *)) {
    im_text_box tb;
    if (!s || !show || !show->text || !show->state || width <= 0 || !im_text_box_init(&tb, alloc, NULL, &s->palette)) return false;
    im_text_box_set_font(&tb, show->font, 0);
    im_text_box_set_labels(&tb, show->header, show->placeholder, show->description);
    im_text_box_set_rtl(&tb, show->rtl);
    im_text_box_set_lines(&tb, show->many_lines, show->wrap, 0u);
    bool ok = im_text_box_set_text(&tb, show->text, length(show->text), 0u) && show_state(&tb, show->state);
    const im_fixed high = im_text_box_height(&tb, width, s->scale);
    const im_rect at = {left, top, left + width, top + high};
    im_text_box_layout(&tb, at, s->scale, 0u);
    if (is(show->state, "ButtonVisible")) {
        (void)im_engine_states_go_to(&tb.sm, "Normal", 0u);
        tb.focused = false;
    } else if (is(show->state, "Focused")) {
        tb.blink.visible = false;
        if (tb.clear_visible) {
            tb.focused = false; /* so that the text has the width that it has without the button */
            im_text_box_layout(&tb, at, s->scale, 0u);
            (void)im_engine_states_go_to(&tb.sm, "Focused", 0u);
            tb.focused = true;
        }
    }
    im_text_box_draw(&tb, s, 1000u);
    ok = ok && (!inspect || inspect(&tb));
    im_text_box_destroy(&tb);
    return ok;
}
