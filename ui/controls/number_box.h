/* Impossible UI: WinUI's NumberBox: a number that the user types, steps or calculates. Portable.
   Its look is the compiled template of controls/dev/NumberBox/NumberBox.xaml (MIT) of the pinned microsoft-ui-xaml, its rules are those of
   NumberBox.cpp there, and what it does was recorded from the real control: reference/number_trace.json, tests/test_control_number_box.py and tests/test_number_trace.py. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "controls/button.h"
#include "controls/text_box.h"
#include "engine.h"
#include "host.h"
#include "number.h"
#include "peer.h"
#include "shadow.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Source-qualified inventory identifier for NumberBox (inventory.json). */
#define IM_NUMBER_BOX_INVENTORY_ID "controls:NumberBox"
#define IM_NUMBER_BOX_TEMPLATE_KEY "controls:NumberBox"
#define IM_NUMBER_BOX_STATES "Normal,Disabled,SpinButtonsCollapsed,SpinButtonsVisible,SpinButtonsPopup,UpSpinButtonEnabled,UpSpinButtonDisabled,DownSpinButtonEnabled,DownSpinButtonDisabled"

/* Minimum touch target dimension in DIPs (control contract point 5). */
#ifndef IM_TOUCH_MIN_DIP
#define IM_TOUCH_MIN_DIP 40
#endif

/* Where its two buttons are (SpinButtonPlacementMode). */
typedef enum im_number_buttons {
    IM_NUMBER_BUTTONS_HIDDEN = 0,
    IM_NUMBER_BUTTONS_COMPACT, /* over the box while it has the focus, see im_number_box_popup */
    IM_NUMBER_BUTTONS_INLINE
} im_number_buttons;

/* The places of the buttons in DIPs of the window; an absent one is empty. The rest stands in text.parts. */
typedef struct im_number_box_parts {
    im_rect up, down, indicator, popup;
} im_number_box_parts;

/* A NumberBox. Read its fields, and change them only with the functions below. It has to stay at its address. */
typedef struct im_number_box im_number_box;
/* The number is another one now: it was `from`. The box may be destroyed in it. */
typedef void (*im_number_box_fn)(im_number_box *nb, im_number from, IM_CONTEXT void *ctx);
struct im_number_box {
    im_text_box text;          /* its settings for font, size, menu and scale are the program's to make */
    im_button up, down;        /* set_label gives them another language */
    im_engine_state sm;
    im_shadow_cache shadow;    /* of its pop-up */
    im_number value;           /* none when it is empty */
    im_number minimum, maximum; /* none without a limit */
    im_number small_change, large_change;
    im_number_look look;
    im_number_buttons buttons;
    bool wraps;                /* beyond a limit comes the other one */
    bool calculates;           /* 2+3*4 is taken as 14 */
    bool keeps_invalid;        /* what is no number, or beyond a limit, stays as it was typed */
    bool open;                 /* its pop-up is */
    im_rect room;              /* the window, in DIPs, where the pop-up has to stay; empty without a bound */
    im_number_box_parts parts;
    const char *name;          /* for a screen reader, in place of the header; or NULL */
    const char *minimum_label, *maximum_label; /* English after init, and said with the limits */
    im_number_box_fn on_value;
    IM_CONTEXT void *ctx;

    im_fixed scale;            /* of the display it was laid out for */
    uint32_t now_ms;           /* of the last event or step */
    bool reduced_motion;
    bool focused;              /* it has done what comes with the focus of its text */
    bool changing;             /* on_value runs */
    bool quiet;                /* a client of automation is told by the tree itself */
    im_number_format format;   /* the user's, when the text was written */
    bool unwritten;            /* there was no memory to write the number: the text follows with the next event or step */
    uint32_t written;          /* the turn of the text when it was written: another one is an edit */
    bool *destroyed;
    im_peer_tree *peer_tree;
    im_peer_id peer_id;
};

/* Return the compiled WinUI template key in im_templates[] ("controls:NumberBox"). */
const char *im_template_number_box(void);

/* Initialize an empty NumberBox without limits. host may be NULL: then numbers are written as in English. False without memory. */
bool im_number_box_init(im_number_box *ctl, im_allocator alloc, const im_host *host, const im_palette *palette);

/* Free all that it holds and remove its peers. */
void im_number_box_destroy(im_number_box *nb);

/* Attach the node that has its focus and its resources. */
void im_number_box_attach_node(im_number_box *nb, im_node *node, const im_palette *window_palette);

/* Set the strings around it, each ended by a NUL or NULL. The program keeps them while the box shows them. */
void im_number_box_set_labels(im_number_box *nb, const char *header, const char *placeholder, const char *description);

/* Set what a screen reader calls it in place of the header, or NULL. The program keeps the string. */
void im_number_box_set_name(im_number_box *nb, const char *name);

/* The program sets the number, which is held within the limits. False for none, as a sum that became too large gives: then nothing changes. */
bool im_number_box_set_value(im_number_box *nb, im_number value, uint32_t now_ms);

/* The program empties the box: its number is none. */
void im_number_box_clear(im_number_box *nb, uint32_t now_ms);

/* Set both limits, each a number or none. The number moves inside. Where they cross, the one that is another than before stays and takes the
   other one along, as in WinUI, where a program sets one at a time; when both are, the minimum stays. */
void im_number_box_set_limits(im_number_box *nb, im_number minimum, im_number maximum, uint32_t now_ms);

/* What an arrow key and a button step by, and what Page Up and Page Down do. */
void im_number_box_set_steps(im_number_box *nb, im_number small_change, im_number large_change);

/* Set where the buttons are. With inline ones WinUI makes the box at least IM_VALUE_NumberBoxMinWidth wide. */
void im_number_box_set_buttons(im_number_box *nb, im_number_buttons buttons, uint32_t now_ms);

/* Let it wrap around, calculate, and keep what is invalid. */
void im_number_box_set_rules(im_number_box *nb, bool wraps, bool calculates, bool keeps_invalid, uint32_t now_ms);

/* How its number is written. */
void im_number_box_set_look(im_number_box *nb, const im_number_look *look, uint32_t now_ms);

/* Enable or disable it: a disabled one takes no input. */
void im_number_box_set_enabled(im_number_box *nb, bool enabled, uint32_t now_ms);

/* 0 for standard, 1 for compact. False for any other number. */
bool im_number_box_set_density(im_number_box *nb, int density);

/* Mirror it for a language that is written from right to left. */
void im_number_box_set_rtl(im_number_box *nb, bool rtl);

/* The user has turned animations off: a button takes its color at once and does not fade to it. */
void im_number_box_set_reduced_motion(im_number_box *nb, bool reduced, uint32_t now_ms);

/* It got or lost the keyboard focus. Without it what was typed is taken. */
void im_number_box_set_focus(im_number_box *nb, bool focused, uint32_t now_ms);

/* The pointer went to another control (false) or came here. True when something has to be painted. */
bool im_number_box_set_hover(im_number_box *nb, bool hovered, uint32_t now_ms);

/* Follow the theme, or another accent colour. True when something has to be painted. */
bool im_number_box_set_palette(im_number_box *nb, const im_palette *window_palette, uint32_t now_ms);

/* The height in DIPs that it wants at this width on a display of this scale (16.16). */
im_fixed im_number_box_height(im_number_box *nb, im_fixed width, im_fixed scale);

/* Lay it out in bounds, in DIPs of the window, for a display of this scale (16.16). */
void im_number_box_layout(im_number_box *nb, im_rect bounds, im_fixed scale, uint32_t now_ms);

/* Take what was typed as its number now, as Enter does. */
void im_number_box_validate(im_number_box *nb, uint32_t now_ms);

/* Step by this much, as a button does with its small change. */
void im_number_box_step_by(im_number_box *nb, im_number change, uint32_t now_ms);

/* Take one input event. While its pop-up is open it has to be asked before the controls below it. True when it was used.
   *out_repaint tells whether something has to be painted. focus may be NULL. */
bool im_number_box_on_event(im_number_box *nb, const im_input_event *ev, im_rect bounds, im_fixed scale, im_focus_manager *focus,
                            uint32_t now_ms, bool *out_repaint);

/* What it paints in without its pop-up, in DIPs of the window. */
im_rect im_number_box_ink(im_number_box *nb);

/* Where its pop-up paints with its shadow, in DIPs of the window; empty while it is closed. */
im_rect im_number_box_popup(const im_number_box *nb);

/* Repeat a held button, blink, scroll and fade on to now_ms. True when something has to be painted. */
bool im_number_box_step(im_number_box *nb, uint32_t now_ms);

/* How long until im_number_box_step has something to do; false when it has nothing to wait for. */
bool im_number_box_next_delay_ms(const im_number_box *nb, uint32_t now_ms, uint32_t *out_delay_ms);

/* Paint it where it was laid out. */
void im_number_box_draw(im_number_box *nb, im_surface *surface, uint32_t now_ms);

/* Paint its open pop-up, after all that it lies over. */
void im_number_box_draw_popup(im_number_box *nb, im_surface *surface, uint32_t now_ms);

/* Create or return the automation peers: a Spinner with RangeValue that holds the text and the inline buttons. */
im_peer_result im_number_box_create_peer(im_number_box *nb, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

/* Give it the focus, as a client of automation does. Returns 1 when it has it. */
int im_number_box_activate(im_number_box *ctl);

#ifdef __cplusplus
}
#endif
