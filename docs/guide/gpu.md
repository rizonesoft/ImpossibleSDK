<!-- page: group="Guide" order=8 sources=include/impossible/gpu.h,src/gpu/device.c,src/gpu/gpu_win.c,abi/tiers.json,samples/gpu/main.c,samples/gpu/layer.hlsl,CMakeLists.txt,cmake/ImpossibleSDK.cmake reviewed=2026-12-23 -->
# Drawing with the graphics card

When does a program need the graphics card? When it draws large pictures many times a second, such as a photo that is zoomed, a page of layers or a 3D view. Windows, buttons and text need no card: the processor draws those.

## What does it look like?

This program fills its window with a colour. The card does it where there is one, and the processor where there is none.

```cmake project=Colour
cmake_minimum_required(VERSION 4.0)
project(Colour LANGUAGES C)
include(${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake)
impossible_add_program(Colour WINDOW GPU TIER 6 SOURCES src/main.c)
```

```c project=Colour
#include <impossible/gpu.h>
#include <impossible/window.h>

static im_gpu *gpu; /* NULL without a card. */
static im_gpu_canvas *drawing;
static bool shown, failed;

static im_gpu_status fill(im_window *window) {
    static const float blue[4] = {0.18f, 0.44f, 0.87f, 1};
    im_gpu_status status = drawing ? IM_GPU_OK : im_gpu_canvas_open(gpu, window, &drawing);
    if (status == IM_GPU_OK) status = im_gpu_canvas_resize(drawing);
    if (status == IM_GPU_OK) status = im_gpu_clear(gpu, &(im_gpu_target){.canvas = drawing}, blue);
    if (status == IM_GPU_OK) status = im_gpu_canvas_present(drawing, true);
    if (status == IM_GPU_OK || status == IM_GPU_HIDDEN) shown = true;
    return status;
}

static void paint(im_window *window, im_canvas *canvas) {
    if (gpu) {
        im_gpu_status status = fill(window);
        if (status == IM_GPU_LOST) { /* A new device, and the same frame again. */
            im_gpu_canvas_close(drawing);
            drawing = NULL;
            status = im_gpu_recreate(gpu);
            if (status == IM_GPU_OK) status = fill(window);
        }
        if (status == IM_GPU_HIDDEN) (void)im_window_request_frame(window, 500); /* Perhaps somebody sees it later. */
        if (status == IM_GPU_OK || status == IM_GPU_HIDDEN) return;
        im_gpu_canvas_close(drawing);
        drawing = NULL;
        im_gpu_close(gpu);
        gpu = NULL;
        if (shown) { /* This window shows nothing but frames of the card now: the sample goes on in a new one. */
            failed = true;
            (void)im_window_close(window);
            return;
        }
    }
    for (int i = 0; i < canvas->width * canvas->height; i++) canvas->pixels[i] = 0x002E70DE;
}

static bool closing(im_window *window) {
    (void)window;
    im_gpu_canvas_close(drawing); /* Before its window. */
    drawing = NULL;
    return true;
}

int im_main(void) {
    (void)im_gpu_open(&gpu); /* Sets gpu to NULL when there is no card. */
    im_window window = {.title = L"Colour", .width = 480, .height = 320, .paint = paint, .on_close = closing};
    bool ok = im_window_run(&window, false);
    im_gpu_close(gpu);
    return ok && !failed ? 0 : 1;
}
```

## Does the program still start without a card?

Yes, and that is the rule of the tier: every feature has a path on the processor. A computer without a card, a remote desktop or an old driver is no error. `d3d11.dll` and `dxgi.dll` are loaded while the program runs, so it starts where they are missing too. `im_gpu_open` then answers with a status for which `im_gpu_status_is_no_gpu` is true, and the program draws by itself.

Write the processor's path first. It is what the tests compare the card with, and what runs on Impossible OS until that has Direct3D.

## What happens when the card goes away?

Windows takes the device away when a driver is updated or hangs, or when an external card is pulled out. A call then answers `IM_GPU_LOST`, and so does every later one. Do this:

1. Close every buffer, texture, program and canvas that was made with it.
2. Call `im_gpu_recreate`. The `im_gpu` itself stays the same pointer.
3. Make them again from what the program keeps in memory, and draw the frame again.

When no device comes back, go on with the processor in a new window. Windows shows nothing that the processor draws in a window that has had a frame of the card. [`samples/gpu/main.c`](../../samples/gpu/main.c) does all of it: it moves to a second window of the same place and size.

## What does a frame cost while nobody sees it?

`im_gpu_canvas_present` answers `IM_GPU_HIDDEN` when the window is minimized or its desktop is not shown. Draw nothing then, and ask for a frame a little later, as above. Present with `wait` runs a loop at the speed of the display and leaves the processor idle in between.

## How do you add a shader?

In `CMakeLists.txt`, beside the program. The build compiles it with a pinned compiler, so no compiler runs on the user's computer:

```cmake from=CMakeLists.txt
    impossible_add_shader(${program} SOURCE samples/gpu/layer.hlsl PROFILE vs_5_0 SYMBOL vs_layer ENTRY vs_layer)
```

The bytes are then an array in the program: `extern const unsigned char vs_layer[]` and `extern const unsigned int vs_layer_size`. `im_gpu_program_open` takes both shaders, and [gpu.h](site:api-gpu.html) has the buffers, textures and draws.

## What may a program call?

Only `<impossible/gpu.h>`. A program that names Direct3D by itself is refused by the build, and one that uses the `gpu` part has to say `GPU` and `TIER 6`. The part needs feature level 11.0, which every card of the last ten years has.
