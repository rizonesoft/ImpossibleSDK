/* Impossible UI: the check box, a button that is on, off or neither, with its label beside it. Portable.
   Behaviour ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/CommonStyles/CheckBox_themeresources.xaml
   - dxaml/xcp/dxaml/lib/{CheckBox,ToggleButton,ButtonBase}_Partial.cpp
   - controls/dev/AnimatedIcon/AnimatedIcon.cpp and AnimatedVisuals/AnimatedAcceptVisualSource
   A check box and its parent belong to one window and one thread. A callback may destroy any of them. */
#pragma once
#include "button.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The index of the contrast themes among the colours of a palette. */
#define IM_THEME_HIGH_CONTRAST 2
/* The name of the pinned template, and its states: each value with each place of the pointer. */
#define IM_CHECK_BOX_TEMPLATE_KEY "DefaultCheckBoxStyle"
#define IM_CHECK_BOX_STATES "UncheckedNormal,UncheckedPointerOver,UncheckedPressed,UncheckedDisabled,CheckedNormal,CheckedPointerOver,CheckedPressed,CheckedDisabled,IndeterminateNormal,IndeterminatePointerOver,IndeterminatePressed,IndeterminateDisabled"

/* The most bytes that a program may say about how many boxes are on, with the NUL. */
#define IM_CHECK_BOX_COUNT_TEXT 160u

/* The mark on its way: the step that is seen, the pictures that wait for its end, and the last state since the last picture. */
typedef struct im_check_box_mark {
    uint8_t from, to;
    uint8_t queue[4], waiting;
    uint8_t wish;
    bool wished, moves;
    bool drawn;                      /* before that every state is shown at once */
    uint32_t began_ms;
} im_check_box_mark;

/* A check box. It begins with a button, and the calls of ui/controls/button.h take that one for everything that has no call of its own here:
   the name, on_click and on_checked, im_button_set_enabled, im_button_set_three_state, im_button_set_command, im_button_set_reduced_motion,
   im_button_refresh_theme and the scope of a dialog. It may not be moved in memory. */
typedef struct im_check_box {
    im_button button;
    im_fixed text_scale;             /* percent of the text, IM_ONE for 100 */
    int density;                     /* 0 standard, 1 compact */

    im_check_box_mark mark;

    struct im_check_box *parent, *first_child, *next_sibling;
    struct im_check_box *walk;       /* the child that comes next while a click goes down to them */
    struct im_check_box *giving;     /* the child that is given its state now */
    bool busy, again;
    bool kept;                       /* a callback gave it a state of its own meanwhile */
    bool counting, recount;          /* it says how many are on, and has to say it once more */
    im_button_check again_as;

    /* Say in the program's own words how many of the boxes below are on, for the peer: write UTF-8 with a NUL into buf. */
    void (*on_count)(struct im_check_box *box, uint32_t on, uint32_t all, char *buf, size_t cap, IM_CONTEXT void *ctx);
    IM_CONTEXT void *on_count_ctx;
} im_check_box;

/* The compiled template that the box is drawn from. */
const char *im_template_check_box(void);

/* Begin a check box that is off. Needs im_check_box_destroy. */
void im_check_box_init(im_check_box *ctl, const im_palette *palette);

/* Click the box as the user does: it takes its next state and tells of the click. Returns false when it is not available. */
bool im_check_box_activate(im_check_box *ctl, uint32_t now_ms);

/* End a check box: it leaves its parent, those below it have none any more, and its peer goes. */
void im_check_box_destroy(im_check_box *box);

/* Bind the node that has its place, its focus and its direction, and the palette of its window, as im_button_attach_node does. */
void im_check_box_attach_node(im_check_box *box, im_node *node, const im_palette *window_palette);

/* Set the label, as im_button_set_label does: kept by the program, NULL for the command's or for none. Returns false for one that is not UTF-8,
   and the one before it stays. */
bool im_check_box_set_label(im_check_box *box, const im_font *font, const char *utf8, size_t len);

/* Set the user's text size, IM_ONE for 100 percent. The box stays as large as it is. */
void im_check_box_set_text_scale(im_check_box *box, im_fixed text_scale);

/* Set the density, 0 for standard and 1 for compact. WinUI's compact sizes name none for a check box, so both look the same. Returns false for
   another number. */
bool im_check_box_set_density(im_check_box *box, int density);

/* Set the state. The same state again tells nothing. One that has boxes below it gives its state to them, and what they are then is its own. */
void im_check_box_set_check(im_check_box *box, im_button_check check, uint32_t now_ms);

/* The state: on, off or neither. */
im_button_check im_check_box_check(const im_check_box *box);

/* Put a box below another, or below none with NULL. The one above is on when all below it are, off when none is, and neither otherwise; a click
   on it turns all below it on, and off when one of them was on. A box that is not enabled keeps its state then, and counts. Returns false for a
   box that would stand below itself, and nothing changes. */
bool im_check_box_set_parent(im_check_box *box, im_check_box *parent, uint32_t now_ms);

/* How many of the boxes right below are on, and how many there are. */
void im_check_box_count(const im_check_box *box, uint32_t *out_on, uint32_t *out_all);

/* The room that the box and its label need, in units, in no more than max_width units (0 for no limit). Returns false without memory. */
bool im_check_box_measure(const im_check_box *box, im_allocator alloc, im_fixed max_width, im_fixed scale, im_fixed *out_width, im_fixed *out_height);

/* Process one portable input event, as im_button_handle_event does. With two states the plus and the minus of the number pad set them. */
bool im_check_box_handle_event(im_check_box *box, const im_input_event *ev, im_rect bounds, im_fixed scale, im_focus_manager *focus,
                               uint32_t now_ms, bool *out_repaint);

/* The milliseconds until the next picture, while the mark or a colour moves. Returns false when nothing does. */
bool im_check_box_next_delay_ms(const im_check_box *box, uint32_t now_ms, uint32_t *out_delay_ms);

/* Draw the box, its mark, its label and the keyboard focus visual, in device pixels. Returns false when there was no memory for a part of it. */
bool im_check_box_draw(im_check_box *box, im_surface *surface, im_rect bounds, im_allocator alloc, uint32_t now_ms);

/* Create an on-demand automation peer: a check box with Toggle. */
im_peer_result im_check_box_create_peer(im_check_box *box, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

#ifdef __cplusplus
}
#endif
