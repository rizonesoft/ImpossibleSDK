/* The Windows handle of an open im_window, for the parts of the SDK that draw into it and include no Windows header. */
#pragma once
struct im_window;

/* An HWND, or NULL when the window is not open. */
void *im_window_native(const struct im_window *window);

/* What Windows sends the window when a canvas of the graphics card is perhaps seen again (WM_APP + 8): all of it is due for
   painting. It says nothing else, so one that is late, comes twice or is from somebody else costs one paint. */
enum { IM_MSG_CANVAS_SEEN = 0x8008 };

/* The same half a second from now, for a canvas that is hidden and that Windows does not watch. From any thread, and
   harmless when the window is gone. */
void im_window_look_again(void *native, const void *canvas);

/* The canvas that asked for it is seen, or closed. */
void im_window_look_no_more(void *native, const void *canvas);
