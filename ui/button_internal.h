/* Impossible UI: what the controls that are made of a button share with it. Not for programs. Portable. */
#pragma once
#include "controls/button.h"

#ifdef __cplusplus
extern "C" {
#endif

/* What such a control does in the button's place. */
typedef struct im_button_maker {
    /* The state that a click brings. */
    im_button_check (*next)(const im_button *btn);
    /* Set a state and tell it, with im_button_change_check. Returns false when the program destroyed the button. */
    bool (*change)(im_button *btn, im_button_check check, uint32_t now_ms, bool by_peer);
    /* The button is in another state of its template, btn->shown_state. */
    void (*shown)(im_button *btn, uint32_t now_ms);
} im_button_maker;

/* A callback may destroy the button. Whoever goes on after one stands between im_button_enter and im_button_leave. */
typedef struct im_button_guard {
    bool destroyed;
    bool *outer;
} im_button_guard;

/* Begin to watch whether the button is destroyed. */
void im_button_enter(im_button *btn, im_button_guard *g);

/* Stop watching. Returns false when the button was destroyed: then nothing of it may be touched. */
bool im_button_leave(im_button *btn, im_button_guard *g);

/* Set the state of this button alone, then tell it: its command, its program and its peer. by_peer says that a client asked for it, and
   hears of it from there. Returns false when the program destroyed the button. */
bool im_button_change_check(im_button *btn, im_button_check check, uint32_t now_ms, bool by_peer);

/* Let go of a press without a click. A pointer that is still down presses again when it moves. */
void im_button_release(im_button *btn, uint32_t now_ms);

/* The text that the button has: its own or its command's, and its length. NULL for none. */
const char *im_button_shown_label(const im_button *btn, size_t *len);

#ifdef __cplusplus
}
#endif
