/* Impossible UI: WinUI's TextBox: a text of one or many lines that the user selects and edits. Portable.
   Its look is the compiled template of controls/dev/CommonStyles/TextBox_themeresources.xaml (MIT) of the pinned microsoft-ui-xaml.
   What it does was recorded from the real control: reference/edit_trace.json, played again by tests/test_edit_trace.py. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "caret.h"
#include "command.h"
#include "controls/menu.h"
#include "controls/scroll_bar.h"
#include "controls/scroll_view.h"
#include "edit.h"
#include "engine.h"
#include "font.h"
#include "paragraph.h"
#include "peer.h"
#include "theme.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Source-qualified inventory identifier for TextBox (inventory.json). */
#define IM_TEXT_BOX_INVENTORY_ID "controls:TextBox"
#define IM_TEXT_BOX_TEMPLATE_KEY "DefaultTextBoxStyle"
#define IM_TEXT_BOX_STATES "Normal,Disabled,PointerOver,Focused,ButtonVisible,ButtonCollapsed"
#define IM_THEME_HIGH_CONTRAST 2

/* Minimum touch target dimension in DIPs (control contract point 5). */
#ifndef IM_TOUCH_MIN_DIP
#define IM_TOUCH_MIN_DIP 40
#endif

/* The virtual keys of editing, beside those of engine.h. */
#define IM_VK_BACK   0x08
#define IM_VK_PRIOR  0x21 /* PageUp */
#define IM_VK_NEXT   0x22 /* PageDown */
#define IM_VK_END    0x23
#define IM_VK_HOME   0x24
#define IM_VK_INSERT 0x2D
#define IM_VK_DELETE 0x2E

/* The commands of the menu, in its order. */
typedef enum im_text_box_command {
    IM_TEXT_BOX_CUT = 0,
    IM_TEXT_BOX_COPY,
    IM_TEXT_BOX_PASTE,
    IM_TEXT_BOX_UNDO,
    IM_TEXT_BOX_REDO,
    IM_TEXT_BOX_SELECT_ALL,
    IM_TEXT_BOX_COMMANDS
} im_text_box_command;

/* Where lines stand that are shorter than the box (WinUI's TextAlignment). In a box that is mirrored, left and right change places. */
typedef enum im_text_box_align { IM_TEXT_BOX_LEFT = 0, IM_TEXT_BOX_CENTER, IM_TEXT_BOX_RIGHT, IM_TEXT_BOX_JUSTIFY } im_text_box_align;

/* The places of the parts in DIPs of the window; an absent part is empty. */
typedef struct im_text_box_parts {
    im_rect header, box, content, clear, description;
} im_text_box_parts;

/* A TextBox. Set the plain fields between two events; `edit` holds the text, its selection and its limits: read them there, and change
   the text and the selection only with the functions below. It has to stay at its address, and its memory has to be there until the call in
   which it was ended returns. */
typedef struct im_text_box im_text_box;
/* The text or the selection is another one. The box may be destroyed in it. */
typedef void (*im_text_box_fn)(im_text_box *tb, IM_CONTEXT void *ctx);
/* Asks for the menu at a place in DIPs of the window. The owner of the pop-ups shows `items` and executes commands[index], or binds them
   for im_menu_flyout. It may show a menu of its own instead. */
typedef void (*im_text_box_menu_fn)(im_text_box *tb, im_fixed x, im_fixed y, const im_menu_item *items,
                                    im_command *const *commands, size_t count, IM_CONTEXT void *ctx);
struct im_text_box {
    im_allocator alloc;
    const im_host *host;
    im_engine_state sm;
    im_engine_state clear_sm;
    im_node *node;
    im_edit edit;              /* max_length, casing, many_lines, read_only and allow are the program's to set */

    const im_font *font;
    const im_font_fallback *fallback;
    im_fixed font_size;        /* in DIPs */
    im_fixed text_scale;       /* the user's text size, 16.16; 1.0 is 100 percent */
    int density;               /* 0 standard, 1 compact */
    bool wrap;                 /* lines too long for the box go on in the next one */
    bool is_enabled;
    bool flow_rtl;
    im_text_box_align align;   /* im_text_box_set_align */
    im_fixed tail;             /* DIPs at the end of the box that another control fills, as the buttons of a NumberBox */
    im_fixed clear_least;      /* DIPs that the clear button is wide at least */
    im_text_scope scope;       /* the host hears it when the box has the focus and can be written in */
    const char *header, *placeholder, *description; /* the program's own strings, ended by a NUL, or NULL */

    im_rect bounds;            /* where it was laid out last */
    im_text_box_parts parts;
    im_scroll_bar bars[2];     /* when the program asked for them: across and down */
    bool has_bars, bar_moves;
    im_scroll_view view;       /* takes wheel and finger; its content is the piece of the text around `base` */
    int64_t base[2];           /* 48.16 DIPs from the start of the text to the start of that piece */
    int64_t right_edge;        /* of the laid out lines, in its pixels */
    int64_t total[2];          /* 48.16 DIPs of the whole text */
    im_paragraph para;         /* the text, in pixels of a display of para_scale */
    bool para_valid, para_stale;
    bool para_both_ways; /* something in it is read the other way than its line */
    bool measured; /* im_text_box_height laid the text out for itself since the last layout */
    const im_font *para_font;
    const im_font_fallback *para_fallback;
    im_fixed para_size, para_width, para_scale;
    im_text_box_align para_align;
    im_edit_casing para_casing;
    im_edit_casing set_casing; /* that the program's last text was set in: it is shown in it */
    im_caret_affinity affinity; /* of the caret, at the end of a line that wraps */
    int64_t preferred_x;
    bool has_preferred_x;
    im_caret_blink blink;

    bool focused, pointer_over, clear_over, clear_pressed, clear_visible;
    bool selecting;            /* a mouse button or the tip of a pen is down and the selection follows */
    bool barrel;               /* a pen came down with its button held: it asks for the menu when it goes up */
    uint32_t pointer_id;
    uint32_t click_ms, click_count;
    im_fixed click_x, click_y; /* in DIPs */
    im_fixed drag_x, drag_y;
    uint32_t drag_ms;          /* when a drag beyond the edge scrolled last */
    uint32_t range_start, range_end; /* the word, line or paragraph that a drag began with */
    uint8_t range_unit;              /* what a drag goes on by */
    bool touching, held;       /* a finger is down and has not gone on; it stayed until a word was selected */
    int gripper;               /* 0 none, 1 the start and 2 the end is dragged by a finger */
    im_fixed gripper_way;      /* from the middle of its line down to its disc */
    im_fixed gripper_beside;   /* from its disc to the finger */
    bool grippers;             /* a finger made the selection: its ends can be dragged */

    char *composed;            /* what an input method shows and has not committed */
    uint32_t composed_len, composed_at, composed_replaces, composed_caret;
    uint32_t composed_turn; /* another one each time that what is composed comes, changes or goes */
    im_composition_clause *clauses;
    size_t clause_count;

    im_text_box_fn on_text, on_selection;
    im_text_box_menu_fn on_menu; /* NULL: it has no menu */
    IM_CONTEXT void *ctx;      /* given to all three */
    bool overtype;             /* the Insert key: what is typed takes the place of the next character */
    /* Standard commands, by im_text_box_command, for its menu and for a tool bar: each does what its key does, and can be executed while
       that has something to do. im_command_set_label gives them other words. */
    im_command commands[IM_TEXT_BOX_COMMANDS];
    uint32_t can;              /* which of them could be executed when that was told last */
    bool clipboard;            /* there was text on the clipboard then */
    const char *full_notice;   /* what a screen reader says when max_length stopped the user, */
    const char *refused_notice; /* when the program's own rule did, */
    const char *failed_notice; /* and when the text was broken or too long, or memory ran out */
    im_menu_item menu_items[IM_TEXT_BOX_COMMANDS];
    im_command *menu_commands[IM_TEXT_BOX_COMMANDS];

    bool focus_by_press; /* the press that brings the focus then puts the caret somewhere itself */
    bool *destroyed;
    im_peer_tree *peer_tree;
    im_peer_id peer_id;
    bool told;                 /* the host knows that the box takes text, and these two */
    im_text_scope told_scope;
    im_rect told_caret;
    im_peer_event_kind quiet;  /* what the tree itself tells a client of automation, while it asks the box for it */
    char family[64];           /* the name of the font, for a client that asks */
};

/* Return the compiled WinUI template key in im_templates[] ("DefaultTextBoxStyle"). */
const char *im_template_text_box(void);

/* Initialize an empty TextBox of one line. host may be NULL: then it has no clipboard. False without memory. */
bool im_text_box_init(im_text_box *ctl, im_allocator alloc, const im_host *host, const im_palette *palette);

/* Free all that it holds and remove its peer. */
void im_text_box_destroy(im_text_box *tb);

/* Attach the node that has its focus and its resources. */
void im_text_box_attach_node(im_text_box *tb, im_node *node, const im_palette *window_palette);

/* Set the font and its size in DIPs (0 is WinUI's 14). */
void im_text_box_set_font(im_text_box *tb, const im_font *font, im_fixed size);

/* The fonts for the characters that the first one lacks. The chain is borrowed and has to outlive the box, or a call with NULL. */
void im_text_box_set_fallback(im_text_box *tb, const im_font_fallback *fallback);

/* Set the strings around the text, each ended by a NUL or NULL. The program keeps them while the box shows them. */
void im_text_box_set_labels(im_text_box *tb, const char *header, const char *placeholder, const char *description);

/* The program sets the whole text (UTF-8). It clears the undo steps and puts the caret at the start. False for text that is no UTF-8
   or that the program's own rule refuses, or without memory: then the text has not changed. */
bool im_text_box_set_text(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms);

/* The program puts text in place of the selection, which is selected then (WinUI's SelectedText). It is one step to undo. False as above. */
bool im_text_box_put(im_text_box *tb, const char *utf8, size_t len, uint32_t now_ms);

/* The program selects from `anchor` to `active`, both bytes of the text. */
void im_text_box_select(im_text_box *tb, uint32_t anchor, uint32_t active);

/* The selection as WinUI counts it, in UTF-16 units. */
void im_text_box_selection_utf16(const im_text_box *tb, uint32_t *out_start, uint32_t *out_length);

/* Let it take many lines and Enter (WinUI's AcceptsReturn), and let long lines wrap. */
void im_text_box_set_lines(im_text_box *tb, bool many_lines, bool wrap, uint32_t now_ms);

/* Enable or disable it: a disabled one takes no input. */
void im_text_box_set_enabled(im_text_box *tb, bool enabled, uint32_t now_ms);

/* Let the user select and copy, and change nothing. */
void im_text_box_set_read_only(im_text_box *tb, bool read_only, uint32_t now_ms);

/* 0 for standard, 1 for compact. False for any other number. */
bool im_text_box_set_density(im_text_box *tb, int density);

/* Where lines stand that are shorter than the box. False for another number. */
bool im_text_box_set_align(im_text_box *tb, im_text_box_align align);

/* Mirror it for a language that is written from right to left. */
void im_text_box_set_rtl(im_text_box *tb, bool rtl);

/* Leave so many DIPs free at the end of the box for another control, and make the clear button at least so wide. */
void im_text_box_set_tail(im_text_box *tb, im_fixed tail, im_fixed clear_least);

/* The user's text size, 16.16 (1.0 to 3.0). */
void im_text_box_set_text_scale(im_text_box *tb, im_fixed scale);

/* It got or lost the keyboard focus. */
void im_text_box_set_focus(im_text_box *tb, bool focused, uint32_t now_ms);

/* The pointer went to another control (false) or came here. True when something has to be painted. */
bool im_text_box_set_hover(im_text_box *tb, bool hovered, uint32_t now_ms);

/* Scroll bars across and down: none (as WinUI's TextBox begins), while there is more than fits, or always. */
void im_text_box_set_bars(im_text_box *tb, im_scroll_bar_visibility across, im_scroll_bar_visibility down, uint32_t now_ms);

/* Follow what the user has set in Windows: the theme, the text size, animations and scroll bars that always show. */
void im_text_box_set_appearance(im_text_box *tb, const im_appearance *look, uint32_t now_ms);

/* Follow the theme, or another accent colour. True when something has to be painted. */
bool im_text_box_set_palette(im_text_box *tb, const im_palette *window_palette, uint32_t now_ms);

/* The height in DIPs that it wants at this width on a display of this scale (16.16), with its header, its description and all its lines. */
im_fixed im_text_box_height(im_text_box *tb, im_fixed width, im_fixed scale);

/* The width in DIPs that it wants on a display of this scale (16.16), for its longest line, its header and its description. */
im_fixed im_text_box_width(im_text_box *tb, im_fixed scale);

/* Lay it out in bounds, in DIPs of the window, for a display of this scale (16.16). */
void im_text_box_layout(im_text_box *tb, im_rect bounds, im_fixed scale, uint32_t now_ms);

/* Take one input event. True when it was used. *out_repaint tells whether something has to be painted. focus may be NULL. */
bool im_text_box_on_event(im_text_box *tb, const im_input_event *ev, im_rect bounds, im_fixed scale, im_focus_manager *focus,
                          uint32_t now_ms, bool *out_repaint);

/* What an input method does, as IM_INPUT_COMPOSITION brings it. Text that is shown stands in place of the selection and is not in the text
   yet; text that is committed is typed there, as one step to undo; one that is taken back leaves the text and the selection as they were, and
   so does one that is broken or finds no memory: then the answer is false. */
bool im_text_box_compose(im_text_box *tb, const im_composition *composition, uint32_t now_ms);

/* The user lets go of a text at a place in DIPs of the window: it goes in there, within the limits, and is selected. One step to undo.
   False when nothing went in. */
bool im_text_box_drop(im_text_box *tb, im_fixed x, im_fixed y, const char *utf8, size_t len, uint32_t now_ms);

/* What it paints in, in DIPs of the window: its bounds, and the ends of a selection that a finger can drag. */
im_rect im_text_box_ink(im_text_box *tb);

/* The place of the caret in DIPs of the window, for the window of an input method. */
im_rect im_text_box_caret(im_text_box *tb);

/* Whether a command has something to do right now. */
bool im_text_box_can(const im_text_box *tb, im_text_box_command command);

/* Do a command. False when it had nothing to do. */
bool im_text_box_do(im_text_box *tb, im_text_box_command command, uint32_t now_ms);

/* Fill the menu with the commands that can be done, and return how many there are. */
size_t im_text_box_menu(im_text_box *tb);

/* Blink, scroll and fade on to now_ms. True when something has to be painted. */
bool im_text_box_step(im_text_box *tb, uint32_t now_ms);

/* How long until im_text_box_step has something to do; false when it has nothing to wait for. */
bool im_text_box_next_delay_ms(const im_text_box *tb, uint32_t now_ms, uint32_t *out_delay_ms);

/* Paint it where it was laid out. */
void im_text_box_draw(im_text_box *tb, im_surface *surface, uint32_t now_ms);

/* Create or return the automation peer: Edit with Value and Text. */
im_peer_result im_text_box_create_peer(im_text_box *tb, im_peer_tree *tree, im_peer_id parent, im_peer_id *out_id);

/* Give it the focus, as a client of automation does. Returns 1 when it has it. */
int im_text_box_activate(im_text_box *ctl);

#ifdef __cplusplus
}
#endif
