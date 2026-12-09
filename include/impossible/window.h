/* Impossible SDK: one window whose program paints every pixel. Tier 1. */
#pragma once
#include <impossible/base.h>

#ifdef __cplusplus
extern "C" {
#endif

/* An integer device-pixel update rectangle [left, right) x [top, bottom). */
typedef struct im_dirty_rect {
    int left, top, right, bottom;
} im_dirty_rect;

/* Maximum number of individual dirty rectangles preserved across invalidations before paint. */
#define IM_WINDOW_MAX_DIRTY_RECTS 16

/* The pixels of a window while it is painted. */
typedef struct im_canvas {
    uint32_t *pixels; /* 0x00RRGGBB, top row first, width pixels per row; while the window's backdrop_active is
                         true, 0xAARRGGBB premultiplied: alpha 0 shows the system backdrop, 255 is opaque */
    int width, height;
    float scale; /* 1.0 at 96 DPI */
    im_dirty_rect dirty; /* bounding update rectangle from Windows WM_PAINT */
    const im_dirty_rect *dirty_rects; /* individual disjoint dirty rectangles (at least 1) */
    int dirty_count;
    bool full_redraw; /* true on first paint, resize, scale change, or full-client invalidation */
} im_canvas;

/* Modifier key bitmask carried on im_event.mods. */
#define IM_MOD_SHIFT 0x01u
#define IM_MOD_CTRL  0x02u
#define IM_MOD_ALT   0x04u

/* What the user or system did (existing enum values preserved at 0..4; new kinds appended). */
typedef enum im_event_kind {
    IM_POINTER_MOVE,
    IM_POINTER_DOWN,
    IM_POINTER_UP,
    IM_KEY_DOWN,
    IM_THEME_CHANGED,
    IM_POINTER_CANCEL,
    IM_POINTER_WHEEL,
    IM_TOUCH_DOWN,
    IM_TOUCH_MOVE,
    IM_TOUCH_UP,
    IM_TOUCH_CANCEL,
    IM_KEY_UP,
    IM_TEXT_INPUT,
    IM_DPI_CHANGED
} im_event_kind;

/* One thing the user did, where, or with which key or text scalar.
   Existing positional fields (kind, x, y, key) stay first; new fields are appended. */
typedef struct im_event {
    im_event_kind kind;
    int x, y;            /* client device pixels */
    int key;             /* Windows virtual key, for IM_KEY_DOWN / IM_KEY_UP */
    int dx, dy;          /* signed wheel delta (120 per detent) for IM_POINTER_WHEEL */
    uint32_t codepoint;  /* Unicode scalar value, for IM_TEXT_INPUT */
    uint32_t pointer_id; /* 0 for mouse, contact id for IM_TOUCH_* */
    uint32_t mods;       /* IM_MOD_* bitmask */
    int dpi;             /* new DPI (e.g. 96, 144, 192) for IM_DPI_CHANGED */
    float scale;         /* dpi / 96.0f for IM_DPI_CHANGED */
} im_event;

/* System backdrop material requested for a top-level window (Windows 11 DWMWA_SYSTEMBACKDROP_TYPE). */
typedef enum im_backdrop_kind {
    IM_BACKDROP_NONE = 0,
    IM_BACKDROP_MICA,
    IM_BACKDROP_MICA_ALT,
    IM_BACKDROP_ACRYLIC
} im_backdrop_kind;

/* Opaque host-owned window state allocated while im_window_run is active and NULL when closed. */
struct im_window_state;

/* Fill in from title to event; the rest belongs to the kit and starts as zero. */
typedef struct im_window {
    const wchar_t *title;
    int width, height; /* client size at 96 DPI, 1 to 32767 */
    IM_CONTEXT void *user;
    void (*paint)(struct im_window *window, im_canvas *canvas);
    bool (*event)(struct im_window *window, const im_event *event); /* true repaints; may be NULL */
    void (*tick)(struct im_window *window); /* one-shot frame timer callback; may be NULL */
    im_backdrop_kind backdrop; /* requested backdrop material (applied on open or via im_window_set_backdrop) */
    im_backdrop_kind applied_backdrop; /* backdrop currently active on the native window */
    bool backdrop_active; /* true when the host accepted the requested backdrop; false means draw fallback */
    struct im_window_state *state; /* opaque host state while open; NULL before open and after close */
    int cursor_kind; /* requested portable im_cursor value (0 = arrow), retained across open/reopen */
    uint32_t *buffer;
    size_t capacity;
    int last_width, last_height;
    float last_scale;
    im_dirty_rect pending_rects[IM_WINDOW_MAX_DIRTY_RECTS];
    int pending_count;
    bool pending_overflow;
    bool event_damaged;
    bool frame_timer_active;
    bool frame_timer_is_posted;
    uint32_t frame_token;
    bool painted; /* a frame has reached the screen */
    bool failed;
} im_window;

/* Opens the window and runs it until it closes. False when it could not be
   opened or drawn. With one_frame it closes itself after the first frame. */
bool im_window_run(im_window *window, bool one_frame);

/* Invalidates one device-pixel rectangle on an open window without erasing background.
   Returns false before the window opens, after it closes, or if the rectangle is empty. */
bool im_window_invalidate(im_window *window, int left, int top, int right, int bottom);

/* Invalidates a list of device-pixel rectangles on an open window. Returns true if at least one succeeded. */
bool im_window_invalidate_rects(im_window *window, const im_dirty_rect *rects, int count);

/* Arms a one-shot frame wake-up for an open window (delay_ms == 0 posts an immediate wake-up). */
bool im_window_request_frame(im_window *window, uint32_t delay_ms);

/* Cancels any pending one-shot frame wake-up on an open window. Returns false if window is not open. */
bool im_window_cancel_frame(im_window *window);

/* Request or clear a native system backdrop (Mica, Mica Alt, Acrylic, or None) on a window.
   Valid before open (deferred until creation) and while open; returns false on invalid kind or host failure
   without corrupting the previously active backdrop state. */
bool im_window_set_backdrop(im_window *window, im_backdrop_kind backdrop);

#ifdef __cplusplus
}
#endif
