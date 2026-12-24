<!-- page: group="Guide" order=8 sources=include/impossible/gpu.h,src/gpu/device.c,src/gpu/gpu_win.c,abi/tiers.json,samples/gpu/main.c,samples/gpu/layer.hlsl,CMakeLists.txt,cmake/ImpossibleSDK.cmake reviewed=2026-12-23 -->
# Drawing with the graphics card

When does a program need the graphics card? When it draws large pictures many times a second, such as a photo that is zoomed, a page of layers or a 3D view. Windows, buttons and text need no card: the processor draws those.

## How does a program ask for it?

With `GPU` and `TIER 6` in `CMakeLists.txt`, and `im_gpu_open`. This program says who draws:

```cmake project=Card
cmake_minimum_required(VERSION 4.0)
project(Card LANGUAGES C)
include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")
impossible_add_program(Card CONSOLE GPU TIER 6 SOURCES src/main.c)
```

```c project=Card
#include <impossible/base.h>
#include <impossible/gpu.h>

int im_main(void) {
    im_gpu *gpu;
    im_gpu_status status = im_gpu_open(&gpu);
    bool said = status == IM_GPU_OK ? im_print("Direct3D draws\n")
                                    : im_print("the program draws: ") && im_print(im_gpu_status_name(status)) && im_print("\n");
    im_gpu_close(gpu); /* NULL without Direct3D, and that is fine. */
    return said ? 0 : 1; /* No Direct3D is no error. */
}
```

Where no card is good enough, Windows has a Direct3D of its own that runs on the processor. `im_gpu_open` takes it when the card fails, so `IM_GPU_OK` means that Direct3D draws and not that a card does.

The parts of a drawing program below come from [`samples/gpu/main.c`](../../samples/gpu/main.c): three layers that can be dragged. The tests run it without the libraries, without a device and with a card that goes away in the middle of a frame.

## Does the program still start without Direct3D?

Yes, and that is the rule of the tier: every feature has a path on the processor that needs no Direct3D at all. A computer without it is no error. `d3d11.dll` and `dxgi.dll` are loaded while the program runs, so it starts where they are missing too. `im_gpu_open` then sets the pointer to `NULL` and answers with a status for which `im_gpu_status_is_no_gpu` is true, and the program draws by itself.

Write the processor's path first. It is what the tests compare the card with, and what runs on Impossible OS until that has Direct3D.

## What happens when the card goes away?

Windows takes the device away when a driver is updated or hangs, or when an external card is pulled out. A call then answers `IM_GPU_LOST`, and so does every later one. Close every buffer, texture, program and canvas, call `im_gpu_recreate`, make them again from what the program keeps in memory, and draw the same frame again. The `im_gpu` itself stays the same pointer.

```c from=samples/gpu/main.c
/* False when the processor has to draw. */
static bool card_did_it(sample *at, im_window *window) {
    if (!at->gpu) return false;
    im_gpu_status status = draw_on_card(at, window);
    if (status == IM_GPU_LOST) { /* One new device for each loss, and the same frame again. */
        close_drawing(at);
        status = im_gpu_recreate(at->gpu);
        if (status == IM_GPU_OK) status = draw_on_card(at, window);
    }
    if (status == IM_GPU_OK || status == IM_GPU_HIDDEN) {
        say(at, "with Direct3D", "");
        return true;
    }
    close_drawing(at);
    im_gpu_close(at->gpu);
    at->gpu = NULL;
    at->said = false;
    say(at, "on the processor: ", im_gpu_status_name(status));
    return false;
}
```

When no device comes back, the processor goes on in a new window: Windows shows nothing that the processor draws in a window that has had a frame of the card.

```c from=samples/gpu/main.c
/* Goes on in a new window of the same place, size and state. im_window_set_placement keeps a window whole on one display, so
   one that lay across two comes to one of them. */
static void move_out(sample *at, im_window *old) {
    im_window *next = &at->windows[1];
    im_window_placement place;
    at->move = false;
    at->held = -1;
    at->open = 1;
    if (im_window_get_placement(old, &place)) (void)im_window_set_placement(next, &place);
    if (!im_window_open(next, im_window_is_active(old))) {
        at->failed = true;
        (void)im_print("no new window: ");
        (void)im_print(im_window_error_name(im_window_last_error(next)));
        (void)im_print("\n");
    }
    (void)im_window_close(old); /* Last, so that there is no moment without a window. */
}
```

A canvas closes before its window, also when the user closes it: `on_close` is the place for that.

## What does a frame cost while nobody sees it?

`im_gpu_canvas_present` answers `IM_GPU_HIDDEN` when the window is minimized or its desktop is not shown. Draw nothing more then and ask for nothing: the SDK calls `paint` again when the window may be seen, and until then your program does no work. That watch ends with the canvas. Where Windows does not say when that is, the SDK calls `paint` twice a second instead. With `wait` it returns at the speed of the display, so a loop leaves the processor idle in between.

## How do you add a shader?

In `CMakeLists.txt`, beside the program. The build compiles it with a pinned compiler, so no compiler runs on the user's computer:

```cmake from=CMakeLists.txt
    impossible_add_shader(${program} SOURCE samples/gpu/layer.hlsl PROFILE vs_5_0 SYMBOL vs_layer ENTRY vs_layer)
```

The bytes are then an array in the program: `extern const unsigned char vs_layer[]` and `extern const unsigned int vs_layer_size`. `im_gpu_program_open` takes both shaders, and [gpu.h](site:api-gpu.html) has the buffers, textures and draws.

## What may a program call?

Only `<impossible/gpu.h>`. A program that names Direct3D by itself is refused by the build, and one that uses the `gpu` part has to say `GPU` and `TIER 6`. The part needs feature level 11.0, which every card of the last ten years has.
