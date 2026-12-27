/* Impossible UI: a text that is edited, its selection and its undo steps, as WinUI's TextBox keeps them. Portable.
   The rules were read from the real control: reference/edit_trace.json holds what it did, and tests/test_edit.py and tests/test_edit_trace.py play it again here.
   Text is UTF-8 and a line ends with one \n. Positions are bytes, always between two characters. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "draw.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The steps that are kept to be undone; the oldest goes when one more is made. */
#define IM_EDIT_STEPS 100u

/* The longest text, in bytes: 16 MiB. What comes in may be no longer either. */
#define IM_EDIT_LONGEST ((size_t)16 * 1024 * 1024)

/* What became of an edit. */
typedef enum im_edit_result {
    IM_EDIT_SAME = 0, /* nothing to do, no room left, or the text may not be changed */
    IM_EDIT_CHANGED,
    IM_EDIT_REFUSED,  /* the caller's own rule said no: the text and the selection stay, the undo steps are gone */
    IM_EDIT_NO_MEMORY, /* or the text would be longer than IM_EDIT_LONGEST: nothing was changed */
    IM_EDIT_BROKEN,    /* what came in is no UTF-8: nothing was changed */
    IM_EDIT_OVERTAKEN  /* the caller's own rule changed the text or the selection, or ended the edit, while it was asked: what it did stands, and e may be gone */
} im_edit_result;

/* The case that typed and pasted text gets (WinUI's CharacterCasing). */
typedef enum im_edit_casing { IM_EDIT_CASE_AS_TYPED = 0, IM_EDIT_CASE_UPPER, IM_EDIT_CASE_LOWER } im_edit_casing;

/* Asked with the whole text that an edit would leave, a step back or on too, before it is made; false refuses it. It may change the edit or its selection,
   and end it: then the edit that it was asked about does not happen. */
typedef bool (*im_edit_allow_fn)(IM_CONTEXT void *ctx, const char *utf8, size_t len);

/* One change inside a step: at `at`, old_len bytes became new_len bytes. */
typedef struct im_edit_change {
    uint32_t at, old_len, new_len;
    uint32_t kept; /* where the old bytes and then the new bytes stand in `kept` */
} im_edit_change;

/* What one Ctrl+Z takes back. */
typedef struct im_edit_step {
    uint32_t first;          /* its first change */
    uint32_t anchor, active; /* the selection that undo brings back */
    uint8_t side;            /* and the caret's side */
} im_edit_step;

/* A text that is edited. Read its fields; change it with the functions below, and set the rules between two edits. */
typedef struct im_edit {
    im_allocator alloc;
    char *text; /* ends with a NUL that len does not count */
    uint32_t len, text_cap;
    uint32_t anchor, active; /* the selection: where it began, and the end that moves with Shift */
    uint8_t side; /* which of its two places the caret has between two lines or two directions. The owner sets it before an edit; undo brings it back, and redo gives 0 */

    uint32_t max_length; /* UTF-16 units that typing and pasting may fill, as WinUI counts; 0 is no limit */
    im_edit_casing casing;
    bool many_lines; /* AcceptsReturn */
    bool wraps;      /* it is shown in many lines: a text that is pasted or set keeps its line ends, also without many_lines */
    bool read_only;
    im_edit_allow_fn allow; /* may be NULL */
    IM_CONTEXT void *allow_ctx;

    im_edit_step *steps;
    uint32_t step_count, step_cap, step_done; /* steps[step_done..] were undone and wait to be done again */
    im_edit_change *changes;
    uint32_t change_count, change_cap;
    char *kept;
    uint32_t kept_len, kept_cap;
    bool cut;  /* max_length left something out of the last edit */
    bool open; /* what is typed next belongs to the last step */
    bool *overtaken; /* while the rule is asked: set by what changes the text or the selection, or ends the edit */
    uint32_t turn;   /* another one each time that a text is typed, brought in or set, the same letters too */
} im_edit;

/* Begin with an empty text of one line. False without memory. */
bool im_edit_init(im_edit *e, im_allocator alloc);

/* Free all that e holds. */
void im_edit_destroy(im_edit *e);

/* The smaller end of the selection. */
uint32_t im_edit_start(const im_edit *e);

/* The larger end of the selection. */
uint32_t im_edit_end(const im_edit *e);

/* The UTF-16 units of utf8[0..len-1]. */
uint32_t im_edit_units(const char *utf8, size_t len);

/* Whether utf8[0..len-1] is good UTF-8, up to a NUL: a text ends there, as WinUI's does. */
bool im_edit_is_text(const char *utf8, size_t len);

/* The program sets the whole text (WinUI's Text). Another text puts the caret at 0 and clears the undo steps; the same text changes nothing.
   max_length and casing do not touch it. Without many_lines and wraps it ends at the first line end, and a text ends at a NUL. */
im_edit_result im_edit_set_text(im_edit *e, const char *utf8, size_t len);

/* The program puts utf8 in place of the selection and selects it (WinUI's SelectedText). A step of its own. */
im_edit_result im_edit_put(im_edit *e, const char *utf8, size_t len);

/* The user types one character, or what an input method made. Typing goes on in the last step until something else happens. */
im_edit_result im_edit_type(im_edit *e, const char *utf8, size_t len);

/* The user types one character over the one after the caret, but not over the end of a line. */
im_edit_result im_edit_type_over(im_edit *e, const char *utf8, size_t len);

/* The user pastes utf8 in place of the selection. A step of its own. */
im_edit_result im_edit_paste(im_edit *e, const char *utf8, size_t len);

/* The user drops utf8 at a place, and has it selected then. What was selected stays, and Undo selects it again. */
im_edit_result im_edit_drop(im_edit *e, uint32_t at, const char *utf8, size_t len);

/* Backspace: the selection, or the character before the caret, or with `word` back to where that word begins. */
im_edit_result im_edit_back(im_edit *e, bool word);

/* Delete: the selection, or the character after the caret, or with `word` up to where the next word begins. */
im_edit_result im_edit_delete(im_edit *e, bool word);

/* Take the last step back (Ctrl+Z). */
im_edit_result im_edit_undo(im_edit *e);

/* Do the step again that was taken back last (Ctrl+Y). */
im_edit_result im_edit_redo(im_edit *e);

/* Whether im_edit_undo has something to do. */
bool im_edit_can_undo(const im_edit *e);

/* Whether im_edit_redo has something to do. */
bool im_edit_can_redo(const im_edit *e);

/* Forget the steps (WinUI's ClearUndoRedoHistory). */
void im_edit_forget(im_edit *e);

/* The program selects. Positions beyond the end, or inside a character, are taken back to the nearest one before. */
void im_edit_select(im_edit *e, uint32_t anchor, uint32_t active);

/* The user moves the caret or the selection, also where it already was: what is typed after it is another step. */
void im_edit_move(im_edit *e, uint32_t anchor, uint32_t active);

#ifdef __cplusplus
}
#endif
