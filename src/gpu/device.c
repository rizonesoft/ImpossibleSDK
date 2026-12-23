/* The picture of a window, drawn by the graphics card (D09 T03 §6).
   Compiled with -include im_private.h as gpu_win.c is, and includes no Windows header. */
#include "gpu_state.h"
#include "../window_native.h"

__declspec(dllimport) IM_D3D_BOOL IM_D3D_CALL GetClientRect(IM_D3D_HWND window, IM_D3D_RECT *out);
__declspec(dllimport) uintptr_t IM_D3D_CALL SetTimer(IM_D3D_HWND window, uintptr_t id, uint32_t milliseconds, void (IM_D3D_CALL *routine)(IM_D3D_HWND, uint32_t, uintptr_t, uint32_t));
__declspec(dllimport) IM_D3D_BOOL IM_D3D_CALL KillTimer(IM_D3D_HWND window, uintptr_t id);

enum { PICTURES = 2, WIDEST = 16384, LOOK_MS = 500 };

/* False when the window is gone. A minimized one has no pixels. */
static bool window_pixels(void *window, int *width, int *height) {
    IM_D3D_RECT area = {0};
    if (!GetClientRect(window, &area)) return false;
    *width = area.right;
    *height = area.bottom;
    return true;
}


static im_gpu_status take_picture(im_gpu_canvas *canvas) {
    im_gpu_status status = im_gpu_result(canvas->gpu, IM_IDXGISwapChain1_GetBuffer(canvas->chain, 0u, &IM_IID_ID3D11Texture2D, (void **)&canvas->picture));
    if (status != IM_GPU_OK) return status;
    return im_gpu_result(canvas->gpu, IM_ID3D11Device_CreateRenderTargetView(canvas->gpu->device, (IM_ID3D11Resource *)canvas->picture, NULL, &canvas->target));
}

static void drop_picture(im_gpu_canvas *canvas) {
    im_gpu_unbind(canvas->gpu);
    if (canvas->target) (void)IM_ID3D11RenderTargetView_Release(canvas->target);
    if (canvas->picture) (void)IM_ID3D11Texture2D_Release(canvas->picture);
    canvas->target = NULL;
    canvas->picture = NULL;
}

static im_gpu_status change_size(im_gpu_canvas *canvas, int width, int height) {
    drop_picture(canvas); /* Windows changes no size while anybody holds a picture. */
    IM_GPU_REACH(canvas->gpu, IM_GPU_REMOVED_AT_RESIZE, IDXGISwapChain1_ResizeBuffers);
    im_gpu_status status = im_gpu_result(canvas->gpu, IM_IDXGISwapChain1_ResizeBuffers(canvas->chain, 0u, (uint32_t)width, (uint32_t)height, IM_DXGI_FORMAT_UNKNOWN, 0u));
    if (status == IM_GPU_OK) status = take_picture(canvas);
    if (status != IM_GPU_OK) drop_picture(canvas);
    return status;
}

/* Half a second after a frame that was not seen the window is due, unless one was seen or the canvas was closed before.
   What is true stands in the canvas and in no message: nothing is lost in a full queue, and nobody else can say it. */
static void look(void *context) {
    im_gpu_canvas *canvas = context;
    struct im_gpu_clock *clock = &canvas->clock;
    (void)im_mutex_lock(&clock->lock);
    while (!clock->ends) {
        if (!clock->hidden) (void)im_cond_wait(&clock->change, &clock->lock);
        else if (im_cond_wait_ms(&clock->change, &clock->lock, LOOK_MS) == IM_ERR_TIMEOUT && clock->hidden && !clock->ends) {
            clock->hidden = false; /* The frame that follows says it again. */
            im_window_look_again(canvas->window);
        }
    }
    (void)im_mutex_unlock(&clock->lock);
}

static void IM_D3D_CALL timer_looks(IM_D3D_HWND window, uint32_t message, uintptr_t id, uint32_t time) {
    (void)message, (void)time;
    (void)KillTimer(window, id);
    im_window_look_again(window);
}

static void clock_starts(im_gpu_canvas *canvas) {
    if (canvas->watched || canvas->clock.thread) return;
    if (IM_GPU_STARTS(im_thread_start(&canvas->clock.thread, look, canvas)) == IM_STATUS_OK) (void)KillTimer(canvas->window, (uintptr_t)canvas);
}

static void was_seen(im_gpu_canvas *canvas, bool seen, bool ends) {
    struct im_gpu_clock *clock = &canvas->clock;
    if (canvas->watched) return;
    if (!seen) clock_starts(canvas);
    if (!clock->thread) { /* Windows gives no thread either: a timer of the window waits, and the next hidden frame asks again. */
        if (seen) (void)KillTimer(canvas->window, (uintptr_t)canvas);
        else (void)SetTimer(canvas->window, (uintptr_t)canvas, LOOK_MS, timer_looks);
        return;
    }
    (void)im_mutex_lock(&clock->lock);
    bool changes = ends || clock->hidden == seen;
    clock->hidden = !seen;
    clock->ends = ends;
    if (changes) (void)im_cond_signal(&clock->change);
    (void)im_mutex_unlock(&clock->lock);
}

/* Windows tells the window when it is seen, or the canvas has a clock for that from the start. A refusal is no failure of the
   canvas. A loss is one. */
static im_gpu_status watch(im_gpu_canvas *canvas) {
    im_gpu_status status = im_gpu_result(canvas->gpu, IM_IDXGIFactory2_RegisterOcclusionStatusWindow(canvas->gpu->factory, canvas->window, IM_MSG_CANVAS_SEEN, &canvas->cookie));
    canvas->watched = status == IM_GPU_OK;
    if (canvas->watched) IM_GPU_WATCHED(canvas->gpu->factory, canvas->cookie, true);
    if (status != IM_GPU_LOST) clock_starts(canvas);
    return status == IM_GPU_LOST ? status : IM_GPU_OK;
}

static void free_canvas(im_gpu_canvas *canvas) {
    if (canvas->watched) { /* The factory lives on when the device is lost. */
        IM_GPU_WATCHED(canvas->gpu->factory, canvas->cookie, false);
        IM_IDXGIFactory2_UnregisterOcclusionStatus(canvas->gpu->factory, canvas->cookie);
    }
    was_seen(canvas, true, true);
    if (canvas->clock.thread) {
        (void)im_thread_join(&canvas->clock.thread);
        (void)im_cond_destroy(&canvas->clock.change);
        (void)im_mutex_destroy(&canvas->clock.lock);
    }
    drop_picture(canvas);
    if (canvas->chain) {
        (void)IM_IDXGISwapChain1_Release(canvas->chain);
        /* Direct3D frees it later by itself, and until then the window takes no other canvas. A lost device frees it with itself. */
        if (!canvas->gpu->lost) IM_ID3D11DeviceContext_Flush(canvas->gpu->context);
    }
    im_free(canvas);
}

im_gpu_status im_gpu_canvas_open(im_gpu *gpu, struct im_window *window, im_gpu_canvas **out) {
    if (!out) return IM_GPU_INVALID;
    *out = NULL;
    void *native = window ? im_window_native(window) : NULL;
    int width = 0, height = 0;
    if (!gpu || !native || !window_pixels(native, &width, &height)) return IM_GPU_INVALID;
    if (gpu->lost) return IM_GPU_LOST;
    if (width > WIDEST || height > WIDEST) return IM_GPU_UNSUPPORTED;

    im_gpu_canvas *made = im_alloc(sizeof *made);
    if (!made) return IM_GPU_NO_MEMORY;
    made->gpu = gpu;
    made->window = native;
    made->width = width > 0 ? width : 1;
    made->height = height > 0 ? height : 1;
    IM_DXGI_SWAP_CHAIN_DESC1 desc = {
        .Width = (uint32_t)made->width, .Height = (uint32_t)made->height, .Format = IM_DXGI_FORMAT_B8G8R8A8_UNORM, .SampleDesc = { .Count = 1u },
        .BufferUsage = IM_DXGI_USAGE_RENDER_TARGET_OUTPUT, .BufferCount = PICTURES, .Scaling = IM_DXGI_SCALING_NONE,
        .SwapEffect = IM_DXGI_SWAP_EFFECT_FLIP_DISCARD, .AlphaMode = IM_DXGI_ALPHA_MODE_IGNORE,
    };
    im_gpu_status status = im_gpu_result(gpu, IM_IDXGIFactory2_CreateSwapChainForHwnd(gpu->factory, (IM_IUnknown *)gpu->device, native, &desc, NULL, NULL, &made->chain));
    if (status == IM_GPU_OK) status = im_gpu_result(gpu, IM_IDXGIFactory2_MakeWindowAssociation(gpu->factory, native, IM_DXGI_MWA_NO_ALT_ENTER));
    if (status == IM_GPU_OK) status = take_picture(made);
    if (status == IM_GPU_OK) status = watch(made);
    if (status != IM_GPU_OK) {
        free_canvas(made);
        return status == IM_GPU_INVALID ? IM_GPU_FAILED : status; /* What the caller gave was sound. */
    }
    im_gpu_keep(gpu);
    *out = made;
    return IM_GPU_OK;
}

im_gpu_status im_gpu_canvas_resize(im_gpu_canvas *canvas) {
    if (!canvas) return IM_GPU_INVALID;
    if (canvas->gpu->lost) return IM_GPU_LOST;
    int width = 0, height = 0;
    if (!window_pixels(canvas->window, &width, &height)) return IM_GPU_FAILED;
    if (width < 1 || height < 1) return IM_GPU_HIDDEN;
    if (width > WIDEST || height > WIDEST) return IM_GPU_UNSUPPORTED;
    if (width == canvas->width && height == canvas->height && canvas->target) return IM_GPU_OK;
    im_gpu_status status = change_size(canvas, width, height);
    if (status == IM_GPU_OK) {
        canvas->width = width;
        canvas->height = height;
    } else if (status != IM_GPU_LOST && change_size(canvas, canvas->width, canvas->height) == IM_GPU_LOST) { /* Back to what was there, so that drawing goes on. */
        status = IM_GPU_LOST;
    }
    return status == IM_GPU_INVALID ? IM_GPU_FAILED : status;
}

void im_gpu_canvas_size(const im_gpu_canvas *canvas, int *width, int *height) {
    if (width) *width = canvas ? canvas->width : 0;
    if (height) *height = canvas ? canvas->height : 0;
}

im_gpu_status im_gpu_canvas_read(im_gpu_canvas *canvas, void *pixels, size_t size, size_t pitch) {
    if (!canvas) return IM_GPU_INVALID;
    im_gpu_texture_info info = { .format = IM_GPU_BGRA8, .width = canvas->width, .height = canvas->height, .depth = 1, .samples = 1 };
    return im_gpu_read_pixels(canvas->gpu, (IM_ID3D11Resource *)canvas->picture, &info, false, 1, 0, 0, pixels, size, pitch);
}

im_gpu_status im_gpu_canvas_present(im_gpu_canvas *canvas, bool wait) {
    if (!canvas) return IM_GPU_INVALID;
    if (canvas->gpu->lost) return IM_GPU_LOST;
    if (!canvas->target) return IM_GPU_FAILED;
    int width = 0, height = 0;
    if (window_pixels(canvas->window, &width, &height) && (width < 1 || height < 1)) return IM_GPU_HIDDEN;
    IM_GPU_REACH(canvas->gpu, IM_GPU_REMOVED_AT_PRESENT, IDXGISwapChain1_Present);
    IM_D3D_HRESULT result = IM_IDXGISwapChain1_Present(canvas->chain, wait ? 1u : 0u, 0u);
    if (result == IM_DXGI_STATUS_OCCLUDED) {
        was_seen(canvas, false, false);
        return IM_GPU_HIDDEN;
    }
    im_gpu_status status = im_gpu_result(canvas->gpu, result);
    if (status == IM_GPU_OK) was_seen(canvas, true, false);
    return status == IM_GPU_INVALID ? IM_GPU_FAILED : status;
}

void im_gpu_canvas_close(im_gpu_canvas *canvas) {
    if (!canvas) return;
    im_gpu *gpu = canvas->gpu;
    free_canvas(canvas);
    im_gpu_drop(gpu);
}
