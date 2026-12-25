/* A program that uses the calls of ui/controls/button.h that were there before the kinds, and the new ones: built as C23 and as C++23. */
#include <stdio.h>
#include "controls/button.h"

static int clicks, changes, opened;
static void clicked(im_button *button, void *context) { (void)button; (void)context; clicks++; }
static void checked(im_button *button, im_button_check check, void *context) { (void)button; (void)check; (void)context; changes++; }
static bool open_it(im_button *button, const char *address, size_t length, void *context) {
    (void)button; (void)context;
    opened += length == 20u && address[0] == 'h';
    return true;
}

int main(void) {
    static im_button button;
    im_appearance look;
    im_appearance_defaults(&look);

    /* As before the kinds. */
    im_button_init(&button, IM_BUTTON_ACCENT, &look.palette);
    button.on_click = clicked;
    int bad = button.kind != IM_BUTTON_KIND_STANDARD || button.style != IM_BUTTON_ACCENT || !im_button_click(&button, 0u) || clicks != 1;
    im_button_set_repeat(&button, true, 250u, 33u);
    bad |= button.kind != IM_BUTTON_KIND_REPEAT || button.repeat_delay_ms != 250u || button.repeat_interval_ms != 33u;
    im_button_set_repeat(&button, false, 0u, 0u);
    bad |= button.kind != IM_BUTTON_KIND_STANDARD || im_button_visual_state(&button) != IM_REST;
    im_button_destroy(&button);

    /* The kinds. */
    im_button_init_kind(&button, IM_BUTTON_KIND_REPEAT, IM_BUTTON, &look.palette);
    bad |= button.repeat_delay_ms != 500u || button.repeat_interval_ms != 33u || button.click_mode != IM_CLICK_PRESS;
    im_button_destroy(&button);
    im_button_init_kind(&button, IM_BUTTON_KIND_TOGGLE, IM_BUTTON, &look.palette);
    button.on_checked = checked;
    im_button_set_check(&button, IM_BUTTON_ON, 0u);
    bad |= button.check != IM_BUTTON_ON || changes != 1;
    im_button_destroy(&button);
    im_button_init_kind(&button, IM_BUTTON_KIND_HYPERLINK, IM_BUTTON, &look.palette);
    button.on_open = open_it;
    bad |= !im_button_set_address(&button, "https://example.org/", 20u) || !im_button_click(&button, 0u) || opened != 1 ||
           button.open_result != IM_BUTTON_OPENED;
    im_button_destroy(&button);
    printf("button callers: %s\n", bad ? "FAILED" : "ok");
    return bad;
}
