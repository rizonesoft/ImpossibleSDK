/* The Windows handle of an open im_window, for the parts of the SDK that draw into it and include no Windows header. */
#pragma once
struct im_window;

/* An HWND, or NULL when the window is not open. */
void *im_window_native(const struct im_window *window);
