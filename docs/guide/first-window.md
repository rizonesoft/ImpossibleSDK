<!-- page: group="Start here" order=2 sources=include/impossible/base.h,include/impossible/window.h,include/impossible/win_host.h,include/impossible/pointer.h,samples/window/main.c reviewed=2026-12-25 -->
# Your first window

How do you open a window and paint it? Fill in one structure, give it a function that writes pixels, and run it.

## What does the smallest window look like?

This is a whole program. Windows asks for the picture, and `paint` writes it. Each pixel is `0x00RRGGBB`, top row first.

```c program=first_window window tier=1
#include <impossible/window.h>

static void paint(im_window *window, im_canvas *canvas) {
    (void)window;
    for (int i = 0; i < canvas->width * canvas->height; i++)
        canvas->pixels[i] = 0x00102040;
}

int im_main(void) {
    im_window window = {.title = L"First window", .width = 640, .height = 400, .paint = paint};
    return im_window_run(&window, false) ? 0 : 1;
}
```

> [!NOTE]
> A window needs `WINDOW TIER 1` in `CMakeLists.txt`. At tier 0 the build stops and names the functions that are too many.

## How does it answer the pointer?

Add an `event` function. Return `true` to mark the event handled (repainting the window unless explicit dirty rectangles were queued, and suppressing default Windows handling for `WM_SYSKEYDOWN`/`WM_SYSKEYUP`). This is the one of the window sample, which keeps the pointer's place in its own structure:

```c from=samples/window/main.c
static bool event(im_window *window, const im_event *event) {
    /* Leaving IM_THEME_CHANGED unhandled triggers the default full-client repaint for the new palette. */
    if (event->kind != IM_POINTER_MOVE) return false;
    state *at = window->user;
    at->x = event->x;
    at->y = event->y;
    im_host_set_cursor(&at->host, IM_CURSOR_HAND);
    return true;
}
```

The kinds of event cover pointer move, down, up, cancel, wheel, and client-area leave (`IM_POINTER_*`, including `IM_POINTER_LEAVE` on top-level windows when the mouse exits the client area via `TrackMouseEvent`/`WM_MOUSELEAVE` or releases a held drag outside the interactive client area, or when a hovering pen exits proximity via `WM_POINTERLEAVE`, falling back to `lParam` coordinates if pen detail queries are unavailable while preserving held-pointer capture during drags and re-entry), touch contacts (`IM_TOUCH_*`), key down and up (`IM_KEY_DOWN`, `IM_KEY_UP`, including `WM_SYSKEYDOWN`/`WM_SYSKEYUP` for Alt access keys while leaving unhandled system chords to Windows, and `key_repeat` on `IM_KEY_DOWN` from Windows `lParam` bit 30, forwarded to `im_input_event.key_repeat` by `im_win_event_to_input`; both key events also carry `keypad_digit`, 1 to 9 for that key of the numeric keypad even when Num Lock or Shift makes `key` a navigation key, and `physical_shift`, true while a Shift key is held even though Windows feigns its release around a keypad key with Num Lock on), decoded UTF-32 text input (`IM_TEXT_INPUT` with UTF-16 surrogate-pair reassembly), DPI changes (`IM_DPI_CHANGED`), theme changes (`IM_THEME_CHANGED`), another content of the clipboard (`IM_CLIPBOARD_CHANGED`, so that a Paste command can be on or off at once), focus loss (`IM_WINDOW_FOCUS_LOST`), activation changes (`IM_WINDOW_ACTIVE_CHANGED`), minimize/restore transitions (`IM_WINDOW_MINIMIZED_CHANGED` carrying `event->minimized`, delivered even when an already-inactive window is minimized and never conflated with ordinary deactivation or ordinary resizes), and Windows session lock/unlock transitions (`IM_SESSION_LOCK_CHANGED` carrying `event->session_locked` via runtime-resolved `wtsapi32.dll` `WTSRegisterSessionNotification`/`WTSUnRegisterSessionNotification` with bounded retry recovery during Remote Desktop Services startup; if the host lacks `wtsapi32.dll` or Remote Desktop Services remains unavailable, window creation still succeeds without session-lock notifications), and completed top-level window moves (`IM_WINDOW_MOVED`, where `event->x` and `event->y` carry the outer frame origin in virtual-screen device pixels on interactive drag completion or outside-drag moves while suppressing intermediate drag spam, programmatic moves, and minimized/maximized transitions, except that a largest size which takes the window to a monitor of another scale reports the place where it ends), appending new kinds and fields to preserve existing positional `im_event` initializers (`sizeof(im_event)` is 92 bytes with `minimized` at offset 86, `session_locked` at offset 87, `keypad_digit` at offset 88 and `physical_shift` at offset 89, so existing callers must rebuild). Save and restore top-level outer placement across monitor and DPI changes with `im_window_get_placement` (returning the preserved normal rectangle and DPI alongside `IM_WINDOW_MINIMIZED`/`IM_WINDOW_MAXIMIZED` when not normal) and `im_window_set_placement` (valid before open as retained initial placement, with `NULL` clearing pre-open placement, and while open on the UI thread; scales across DPI changes, clamps all four edges inside the surviving monitor work area, and normalizes `IM_WINDOW_MINIMIZED` restore requests to `IM_WINDOW_NORMAL`; appending `has_initial_placement` and `initial_placement` grows `sizeof(im_window)` to 440 bytes while preserving offsets `0..408`, so existing callers must rebuild; tracked under SDK `D07 T01 §37`). Top-level mouse `IM_POINTER_DOWN`/`IM_POINTER_UP` events also report the changed button (`im_mouse_button`: `IM_MOUSE_BUTTON_PRIMARY`, `IM_MOUSE_BUTTON_SECONDARY`, `IM_MOUSE_BUTTON_MIDDLE`, `IM_MOUSE_BUTTON_X1`, `IM_MOUSE_BUTTON_X2`, or `IM_MOUSE_BUTTON_NONE` on non-button events), the post-transition held button bitmask (`mouse_buttons` using `IM_MOUSE_BUTTON_MASK_PRIMARY`/`SECONDARY`/`MIDDLE`/`X1`/`X2`), and system double-click (`is_double_click` via `CS_DBLCLKS`), retaining native capture across simultaneous multi-button chords until the final held button releases, ignoring touch/pen-synthesized legacy mouse messages (`MI_WP_SIGNATURE`), and keeping `im_win_event_to_input` primary-only so secondary, middle and extra buttons never activate standard controls (applications handling raw `IM_POINTER_DOWN`/`IM_POINTER_UP` directly that want primary clicks only should check `event->mouse_button == IM_MOUSE_BUTTON_PRIMARY`). `IM_POINTER_LEAVE` and multi-button/double-click mouse metadata are scoped to top-level `im_window` callbacks (owned pop-ups remain isolated); appending `mouse_button`, `mouse_buttons`, and `is_double_click` preserves prior `im_event` offsets (`0..73`) while growing `sizeof(im_event)` from 76 to 88 bytes, so existing callers must rebuild. `window->active`, `event->active`, and `im_window_is_active` report whether the window (or one of its owned pop-ups) is currently active at first paint and on every event, and both activate and deactivate transitions schedule a full-client redraw so inactive surfaces and captions repaint even when `event` is unhandled or `NULL`. `window->user` is marked `IM_CONTEXT`: it carries caller-owned state back into your `paint`, `event`, and `tick` callbacks and is never interpreted as a system handle. [window.h](site:api-window.html) lists the events, supports any number of top-level windows on one thread (`im_window_open`, `im_window_close`, `im_window_run_loop`, `im_window_open_count`) alongside single-window `im_window_run` and an optional cancellable user close-request callback (`window->on_close` for title-bar Close, system menu Close, and unhandled Alt+F4 `WM_CLOSE`, while explicit `im_window_close` closes unconditionally; does not intercept Windows session logoff/shutdown `WM_QUERYENDSESSION`), reports named failures (`im_window_last_error`, `im_window_error_name`), configures per-window minimum and maximum client size (`im_window_set_min_size`, `im_window_set_max_size`), live logical client resizing (`im_window_set_client_size`), explicit per-window capture cancellation (`im_window_cancel_capture` releasing only this window's mouse, pen, or touch capture without stealing another window's or pop-up's capture, draining stale queued releases, suppressing spurious `IM_POINTER_CANCEL` callbacks, and reconciling hover/leave tracking), display state (`im_window_set_state`, `im_window_get_state`), a window that stays in front of ordinary windows (`im_window_set_topmost`), custom title-bar drag strips (`im_window_set_title_bar_height`), and RGBA window icons (`im_window_set_icon_rgba`), opens owned non-activating pop-ups (`im_popup_open`, `im_popup_move`, `im_popup_close`, `im_popup_is_open`, `im_popup_get_bounds`, `im_popup_open_count`), and provides `im_window_invalidate`, `im_window_invalidate_rects`, `im_window_request_frame`, and `im_window_cancel_frame` for disjoint partial repaints and one-shot animation ticks (`canvas->dirty`, `canvas->dirty_rects`, `canvas->dirty_count`, and `canvas->full_redraw`), while [win_host.h](site:api-win_host.html) initializes the v6 Windows host callback table for clock (`now_ms`), cursor updates, pop-ups (`popup_open`/`popup_move`/`popup_close`), live system appearance (`im_host_appearance`), regional number formatting (`im_host_number_format` backed by `include/impossible/settings.h` and live `IM_NUMBER_FORMAT_CHANGED` / `WM_SETTINGCHANGE` updates), `im_win_gesture_bind_window` frame scheduling, and `im_win_event_to_input` translation into portable `ui/input.h` events, paired with [pointer.h](site:api-pointer.html) for Tier 1 touch, pen (pressure, tilt, eraser/barrel flags), and high-resolution wheel/touchpad decoding.

## How do you use Shift with a digit of the keypad?

With Num Lock on, Windows turns Shift and keypad 7 into the Home key, and says that Shift was let go. `event->key` and `event->mods` tell what Windows made of it, which is right for moving a caret. `event->keypad_digit` and `event->physical_shift` tell which key was pressed and whether Shift is down, so you need no Shift of your own to keep count of:

```c program=keypad_shortcut window tier=1
#include <impossible/window.h>

static uint32_t shade = 0x00102040;

static void paint(im_window *window, im_canvas *canvas) {
    (void)window;
    for (int i = 0; i < canvas->width * canvas->height; i++) canvas->pixels[i] = shade;
}

static bool event(im_window *window, const im_event *event) {
    (void)window;
    if (event->kind != IM_KEY_DOWN || event->key_repeat) return false;
    if (!event->physical_shift || event->keypad_digit == 0) return false;
    if (event->mods & (IM_MOD_CTRL | IM_MOD_ALT)) return false;
    shade = 0x00102040 + event->keypad_digit * 0x00101010;
    return true;
}

int im_main(void) {
    im_window window = {.title = L"Shift and the keypad", .width = 320, .height = 200, .paint = paint, .event = event};
    return im_window_run(&window, false) ? 0 : 1;
}
```

The separate Home key, the digits above the letters and keypad 0 have no `keypad_digit`. A Shift that went down while another window had the keyboard counts as soon as a digit tells of it. Input that a program makes up can say anything, so do not take either field for proof that a person pressed the key.

## How do you show an answer before slow work?

Windows paints when your callback has returned and no input waits. That is right for nearly everything. When an input starts work that you can feel, such as saving a file, ask for the part that changed, paint it at once with `im_window_paint_now`, and work after that:

```c program=paint_now window tier=1
#include <impossible/file.h>
#include <impossible/window.h>

static bool on;

static void paint(im_window *window, im_canvas *canvas) {
    (void)window;
    for (int i = 0; i < canvas->width * canvas->height; i++)
        canvas->pixels[i] = on ? 0x00E0A020 : 0x00102040;
}

static bool event(im_window *window, const im_event *event) {
    if (event->kind != IM_POINTER_DOWN) return false;
    on = !on;
    im_window_invalidate(window, 0, 0, 32767, 32767);
    im_window_paint_now(window);                       /* seen before the disk is asked for anything */
    im_write("light.txt", on ? "on" : "off", on ? 2 : 3, true, "light");
    return true;
}

int im_main(void) {
    im_window window = {.title = L"Light", .width = 320, .height = 200, .paint = paint, .event = event};
    return im_window_run(&window, false) ? 0 : 1;
}
```

`true` means that the picture is on the window. `false` needs no answer here: the window is hidden or minimized, is painting already, or changed its size meanwhile, and Windows paints it as always. When the work changes what the window shows, a failed save for instance, ask for that part again afterwards. No other input is handled in between, so nothing overtakes the work.

## How do you open a context menu?

For a control with a context menu, translate the window event with `im_win_event_to_menu_input` from `impossible/win_host.h` before routing ordinary input. It keeps secondary mouse presses separate from primary presses. Pass the translated event and display scale to `im_menu_context_input` from `menu_flyout.h`. While a finger is down, call `im_menu_context_frame` with the current time in milliseconds so a stationary hold can open the menu. The Menu key and Shift+F10 use the control's keyboard anchor.

## How do you put controls in the caption?

Run `gallery.exe --title-bar` to try the caption with the gallery controls. Type in Search and press Alt+Left. Back updates the subtitle without moving focus out of the text box. Right-click a draggable area or press Alt+Space for the system menu.

After opening the window, call `im_window_set_caption` with a height in DIPs and a read-only hit-test callback. Windows keeps the resize border and its own caption buttons. A window whose least and largest height are the same has no border to size at the top, so there the caption reaches up to the edge. Use 32 DIPs for a plain title and 48 for a bar with headers or a search box. If larger text increases the measured height, use the new height rounded up to whole DIPs. Use `im_window_set_caption_fullscreen(window, true)` on a normal window to cover its monitor without a frame. Pass `false` to return to the original bounds and caption. If the scale of the display changes meanwhile, the window still covers it, and it comes back with the size in DIPs that it had, or with the one you gave it in full screen with `im_window_set_client_size`. Pass zero and `NULL` to `im_window_set_caption` to restore the standard frame. If the call fails, keep the previous hit-test data alive. Call again with the previous height and callback to repair a partially restored frame.

Read `im_window_caption_metrics` again after resizing, activation or a DPI change. Convert each physical inset to 16.16 DIPs using 64-bit arithmetic (`pixels * 96 * IM_ONE / dpi`). Supply both insets and the client width to `im_title_bar_update`. The bar arranges its parts in logical units. Leave `caption.line_height` at zero for the font’s natural caption height or pass an explicit line height in DIPs. Paint it over the window backdrop with `im_title_bar_draw` and paint your own header and content controls in their returned rectangles. Use the appearance snapshot for the palette, text scale, reduced motion and `accent_title_bars`. Set `inactive` when the window loses activation.

Convert the callback coordinates to the same logical units before calling `im_title_bar_hit`. Return `IM_CAPTION_ICON` for the icon, `IM_CAPTION_DRAG` for draggable space and `IM_CAPTION_CLIENT` for controls. In a window too narrow for your control and the native buttons side by side, test the bounds of the control before you call `im_title_bar_hit`, which gives such points to Windows, and return `IM_CAPTION_CONTROL` for them: the control then keeps the points it shares with a native button, and is drawn over it there. Pass interactive content bounds relative to the content slot. Enable `auto_refresh` to read the current bounds on each hit, or call `im_title_bar_recompute` after layout to replace the snapshot. Keep sending pointer events to the control that captured the pointer, even across the caption boundary. Forward caption events to `im_title_bar_input`, cancel presses on deactivation, focus loss and DPI changes, and leave Alt-Space unhandled for Windows. The bar reports Back and Pane requests through its callback. Use `im_title_bar_tooltip` for button hints. Release the bar with `im_title_bar_destroy` before its borrowed data goes away.

## What happens on a screen at 150 percent?

Set `.backdrop = IM_BACKDROP_MICA` (or Mica Alt, or Acrylic) to ask Windows 11 for a system backdrop. While `window->backdrop_active` is true the canvas is premultiplied `0xAARRGGBB`: alpha 0 lets the backdrop show through and 255 is opaque. When Windows refuses, or the user turns transparency effects off or enables Contrast, it stays false and you paint the fallback colour opaquely; `samples/window/main.c` reads `im_host_appearance`, hands its Mica region to the host each frame with `im_host_present_materials`, and paints either premultiplied light over Mica or the opaque fallback alongside a live appearance-driven panel and scaled tree text.

Every window also synchronizes its native title bar and frame with `DWMWA_USE_IMMERSIVE_DARK_MODE` before the first frame is shown and on live `IM_THEME_CHANGED` updates. Zero-initialized `im_window` structs start with `theme_mode = IM_WINDOW_THEME_AUTO` (0), following the system dark/light preference. Programs with their own theme setting can pre-configure `window->theme_mode` or call `im_window_set_theme_mode(window, mode)` before open (retained across open and reopen) or live on the UI thread with `IM_WINDOW_THEME_AUTO`, `IM_WINDOW_THEME_LIGHT`, or `IM_WINDOW_THEME_DARK`; high contrast (`IM_CONTRAST`) always takes precedence and clears the dark override so the system owns the frame, while missing `dwmapi.dll` or unsupported attribute `HRESULT` values are ignored cleanly with `IM_WINDOW_OK`. `im_window_set_theme_mode` returns `false` without mutating `theme_mode` when `window` is `NULL`, `mode` is invalid, the call comes from a non-UI thread while open, or the window is closing. Appending `theme_mode` preserves all prior x64 field offsets (`0..400`); callers must rebuild against the current `sizeof(im_window)` (440 bytes with `has_initial_placement` and `initial_placement`).

The width and height you give are for 100 percent. The canvas you get is already in real pixels, and `canvas->scale` is 1.5, so multiply your own sizes by it. Moving the window to a screen with another scale paints it again at that scale.

## How do you draw more than a colour?

Impossible UI draws rounded shapes and buttons into the same pixels. [Drawing](drawing.md) shows how.

## How do you run a fullscreen program or a preview?

Call `im_window_monitor` with index zero for the primary display. Higher indices enumerate the rest until the call returns false. Bounds are signed virtual-screen device pixels and `refresh_hz` is zero when the driver supplies no rate. Enumerate again on `IM_DISPLAYS_CHANGED`.

Provide a paint callback and call `im_window_open_fullscreen` with the chosen index. Opening fails and closes the window if Windows denies foreground activation or keyboard focus. Read `im_window_pointer_position` at launch and again on motion to compare positions in the same coordinate system. A failed read leaves the outputs untouched. Call `im_window_hide_cursor` with true to hide the cursor over that window and false to restore it.

Use `im_window_open_child` with a native parent for a passive preview. The window follows the parent client area while the loop runs. Use `im_window_open_owned` with the settings owner for an ordinary dialog. Both calls take a native handle as a `uintptr_t`. Check the open result before starting `im_window_run_loop`. A later drawing failure delivers `IM_WINDOW_FAILED` before teardown. Use `on_close` for a user close request. Session end has separate query, cancellation and confirmation events.

The Tier 0 services in `impossible/base.h` work without a window. `im_print` and `im_print_error` write UTF-8 text to standard output and standard error, and `im_exit` ends the program at once with an exit code. `im_command_line` returns the borrowed UTF-16 tail after the executable and its separating spaces and tabs. `im_local_time` reads the current date and time through milliseconds in one call. `im_instance_acquire` distinguishes a busy name from a host error. Release a successful claim with `im_instance_release` when the program is done. A process exit also releases it.
