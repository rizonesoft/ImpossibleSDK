/* Impossible UI: the button in its kinds: standard, repeat, toggle and hyperlink, and the check box of check_box.h. Portable.
   Behaviour ported from pinned microsoft-ui-xaml (MIT):
   - controls/dev/CommonStyles/{Button,RepeatButton,ToggleButton,HyperlinkButton}_themeresources.xaml
   - dxaml/xcp/dxaml/lib/{ButtonBase,RepeatButton,ToggleButton,HyperLinkButton,ContentDialog}_Partial.cpp
   - dxaml/xcp/dxaml/lib/ButtonBaseKeyProcess.h
   A button belongs to one window and one thread. A callback may destroy the button, its command or its scope. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "../button.h"
#include "engine.h"
#include "font.h"
#include "icon.h"
#include "peer.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The command of ui/command.h that a button can stand for. */
struct im_command;

/* Source-qualified inventory identifiers of the kinds (inventory.json). */
#define IM_BUTTON_INVENTORY_ID           "controls:Button"
#define IM_REPEAT_BUTTON_INVENTORY_ID    "controls:RepeatButton"
#define IM_TOGGLE_BUTTON_INVENTORY_ID    "controls:ToggleButton"
#define IM_HYPERLINK_BUTTON_INVENTORY_ID "controls:HyperlinkButton"
#define IM_CHECK_BOX_INVENTORY_ID        "controls:CheckBox"

/* WinUI's own times of a RepeatButton (DependencyProperty.cpp), not the keyboard rate of the system. */
#define IM_BUTTON_DEFAULT_REPEAT_DELAY_MS    500u
#define IM_BUTTON_DEFAULT_REPEAT_INTERVAL_MS 33u

#ifndef IM_TOUCH_MIN_DIP
/* The least that a finger can touch, in units, around a button that is smaller. */
#define IM_TOUCH_MIN_DIP 40
#endif

/* The longest address of a hyperlink button, in bytes. */
#define IM_BUTTON_MAX_ADDRESS 2048u

/* WinUI ClickMode governing when a Button raises its click callback. */
typedef enum im_button_click_mode {
    IM_CLICK_RELEASE = 0,
    IM_CLICK_PRESS,
    IM_CLICK_HOVER
} im_button_click_mode;

/* What a button is. The styles of im_button_style (accent, subtle) are for the standard and the repeat kind. */
typedef enum im_button_kind {
    IM_BUTTON_KIND_STANDARD = 0,
    IM_BUTTON_KIND_REPEAT,
    IM_BUTTON_KIND_TOGGLE,
    IM_BUTTON_KIND_HYPERLINK,
    IM_BUTTON_KIND_CHECK /* begin one with im_check_box_init, which draws it too */
} im_button_kind;

/* The state of a toggle button or a check box. */
typedef enum im_button_check {
    IM_BUTTON_OFF = 0,
    IM_BUTTON_ON,
    IM_BUTTON_INDETERMINATE
} im_button_check;

/* What became of the last address that a hyperlink button was to open. */
typedef enum im_button_open_result {
    IM_BUTTON_OPEN_NONE = 0,  /* none was asked for yet */
    IM_BUTTON_OPENED,         /* the program's function took it */
    IM_BUTTON_OPEN_REFUSED,   /* the program's function refused it */
    IM_BUTTON_OPEN_NO_FUNCTION /* the program gave no function */
} im_button_open_result;

/* What a control that is made of a button puts in (ui/button_internal.h). */
struct im_button_maker;

/* Stateful button driven by the compiled template of its kind and style. */
typedef struct im_button {
    im_button_style style;
    im_button_kind kind;
    im_button_click_mode click_mode;
    bool is_enabled;             /* as the program set it; a command that can not run disables the button as well */
    uint32_t repeat_delay_ms;
    uint32_t repeat_interval_ms;

    im_engine_state sm;
    const char *shown_state;     /* the state of the template that sm is in or on its way to */
    im_node *node;
    im_palette window_palette;
    bool has_window_palette;
    bool reduced_motion;
    const im_font *font;
    const char *label;           /* the program's own, or NULL, and then the command's */
    size_t label_len;
    const char *name;            /* what automation calls the button, where it has no text */
    im_icon_id icon;             /* the program's own, or IM_ICON_NONE, and then the command's */

    bool pointer_over;
    bool pointer_pressed;        /* the pointer of active_pointer_id is down and belongs to this button */
    bool pressed;                /* WinUI's IsPressed: what a release clicks */
    bool key_pressed;            /* Space or Enter went down here and is not up yet */
    bool key_cancelled;          /* such a press ended before its key came up: the key's repeats start no new one */
    uint32_t active_pointer_id;  /* the pointer that is down, or the finger or pen that is over it */

    bool repeat_by_pointer;
    bool repeat_by_key;
    bool repeat_armed;
    uint32_t repeat_next_ms;

    uint8_t telling;             /* how many callbacks of a new state are at work within each other */
    im_button_check check;
    bool three_state;

    const char *address;
    size_t address_len;
    bool underline;              /* WinUI's resource HyperlinkUnderlineVisible; a contrast theme always underlines */
    im_button_open_result open_result;
    /* Open a hyperlink button's address; returns whether it was opened. */
    bool (*on_open)(struct im_button *btn, const char *utf8, size_t len, IM_CONTEXT void *ctx);
    IM_CONTEXT void *on_open_ctx;

    struct im_command *command;
    IM_CONTEXT void *command_param;
    uint32_t command_observer;
    bool command_can_run;

    const struct im_button_maker *maker; /* NULL for a plain button */

    struct im_button_scope *scope;
    bool drawn_as_default;

    void (*on_click)(struct im_button *btn, IM_CONTEXT void *ctx);
    IM_CONTEXT void *on_click_ctx;
    /* A toggle button took another state: told before the click, and once for each change, whoever made it. */
    void (*on_checked)(struct im_button *btn, im_button_check check, IM_CONTEXT void *ctx);
    IM_CONTEXT void *on_checked_ctx;
    bool *in_callback_destroyed;
    im_peer_tree *peer_tree;
    im_peer_id peer_id;
} im_button;

/* The default and the cancel button of a page or a dialog, as ContentDialog_Partial.cpp has them: Enter and Escape reach them
   when nothing with the focus takes the key, and the default one is drawn with the accent style while no other button of the
   scope has the focus. A button belongs to one scope at most. A zeroed scope is empty. */
typedef struct im_button_scope {
    im_button *default_button;
    im_button *cancel_button;
    im_button *focused;
} im_button_scope;

/* Initialize a standard button on its compiled WinUI template (Default, Accent, or Subtle). */
void im_button_init(im_button *btn, im_button_style style, const im_palette *palette);

/* Initialize a button of any kind. A repeat button clicks on press from its start, as WinUI's does. */
void im_button_init_kind(im_button *btn, im_button_kind kind, im_button_style style, const im_palette *palette);

/* Tear down a button: its press, its timer, its peer, its command and its place in a scope. Safe in its own callback. */
void im_button_destroy(im_button *btn);

/* Attach an im_node and window palette so visual states resolve per-subtree resources and focus state. */
void im_button_attach_node(im_button *btn, im_node *node, const im_palette *window_palette);

/* End the transition of the ground at once, now and from now on, where the system asks for less motion. */
void im_button_set_reduced_motion(im_button *btn, bool reduced_motion, uint32_t now_ms);

/* Set the button's UTF-8 label and font. The program keeps both alive until it sets others or destroys the button.
   A label that is not UTF-8 is refused with false, and the one before it stays. NULL gives the command's label back. */
bool im_button_set_label(im_button *btn, const im_font *font, const char *utf8, size_t len);

/* Set the symbol: 16 units, 8 before the label, or centred on its own. IM_ICON_NONE gives the command's back.
   Returns false for a symbol that is not known. */
bool im_button_set_icon(im_button *btn, im_icon_id icon);

/* Set the UTF-8 name that automation gives a button without a text (kept by the program, as a label is; NULL for none). */
bool im_button_set_name(im_button *btn, const char *utf8);

/* Enable or disable the button, cancelling any active press or repeat when disabled. */
void im_button_set_enabled(im_button *btn, bool enabled, uint32_t now_ms);

/* Return whether the button takes input: enabled itself, under enabled nodes, with a command that can run. */
bool im_button_is_enabled(const im_button *btn);

/* Turn a button into a repeat button, or back into a standard one, with its initial delay_ms and interval_ms
   (0 uses WinUI's defaults). It clicks on press then, until im_button_set_click_mode says otherwise. */
void im_button_set_repeat(im_button *btn, bool is_repeat, uint32_t delay_ms, uint32_t interval_ms);

/* Set the button's WinUI ClickMode (Release, Press, or Hover). */
void im_button_set_click_mode(im_button *btn, im_button_click_mode mode);

/* Let a toggle button or a check box go on to the indeterminate state after on. */
void im_button_set_three_state(im_button *btn, bool three_state);

/* Set the state of a toggle button or a check box. The same state again tells nothing. */
void im_button_set_check(im_button *btn, im_button_check check, uint32_t now_ms);

/* Set a hyperlink button's address, kept by the program as a label is; NULL or no length clears it.
   Returns false for one that is not UTF-8, has a control character or is longer than IM_BUTTON_MAX_ADDRESS,
   and the one before it stays. */
bool im_button_set_address(im_button *btn, const char *utf8, size_t len);

/* Bind a command: its label and symbol where the button has none of its own, whether it can run with param, its checked
   state on a toggle button, and its execution after the click is told. NULL unbinds. Returns false when there is no memory
   for it, and the command before it stays. */
bool im_button_set_command(im_button *btn, struct im_command *command, IM_CONTEXT void *param, uint32_t now_ms);

/* Click the button as WinUI's ProgrammaticClick does. Returns false for a button that is not enabled. */
bool im_button_click(im_button *btn, uint32_t now_ms);

/* Give a scope its default button, or none with NULL. The one before it gets its own style back. */
void im_button_scope_set_default(im_button_scope *scope, im_button *btn);

/* Give a scope its cancel button, or none with NULL. */
void im_button_scope_set_cancel(im_button_scope *scope, im_button *btn);

/* Say which button of the scope has the focus, or NULL while it is elsewhere in the scope or outside. */
void im_button_scope_set_focused(im_button_scope *scope, im_button *btn);

/* Empty a scope before its memory goes. The buttons stay. */
void im_button_scope_destroy(im_button_scope *scope);

/* Give a scope a key that went down. handled says that the focused button or the content took it already.
   Enter clicks the default button and Escape the cancel one; returns whether one was clicked. A click may destroy the scope. */
bool im_button_scope_key(im_button_scope *scope, const im_input_event *ev, bool handled, uint32_t now_ms);

/* Refresh the button's palette after a window theme or accent change. */
bool im_button_refresh_theme(im_button *btn, const im_palette *window_palette, uint32_t now_ms);

/* Cancel active keyboard/pointer press and repeat when focus moves to another control. In click mode Hover, where the
   pointer alone presses, nothing changes, as in WinUI. */
void im_button_on_focus_lost(im_button *btn, uint32_t now_ms);

/* Clear or set pointer hover state when the pointer moves to another control. */
bool im_button_set_hover(im_button *btn, bool hovered, uint32_t now_ms);

/* Process one portable input event for the button; returns true if the event was consumed. */
bool im_button_handle_event(im_button *btn, const im_input_event *ev, im_rect bounds, im_fixed scale,
                            im_focus_manager *focus, uint32_t now_ms, bool *out_repaint);

/* Advance RepeatButton timer at now_ms; returns true if one or more repeat clicks fired. */
bool im_button_step_repeat(im_button *btn, uint32_t now_ms, bool *out_repaint);

/* Query remaining ms until the next repeat fire or active visual transition wake, if any. */
bool im_button_next_delay_ms(const im_button *btn, uint32_t now_ms, uint32_t *out_delay_ms);

/* Return the button's current logical visual state (Normal, PointerOver, Pressed, Disabled). */
im_button_state im_button_visual_state(const im_button *btn);

/* Draw the button: its template's state, its symbol and label, and the keyboard focus visual. */
void im_button_draw(const im_button *btn, im_surface *surface, im_rect bounds,
                    im_allocator alloc, uint32_t now_ms);

/* Create an on-demand automation peer for btn: a button with Invoke, a button with Toggle, or a hyperlink with Invoke. */
im_peer_result im_button_create_peer(im_button *btn, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

#ifdef __cplusplus
}
#endif
