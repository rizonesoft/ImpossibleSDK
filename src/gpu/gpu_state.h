/* What the files of the gpu part share. Private: never installed, and never included from outside src/gpu/. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <impossible/base.h>
#include <impossible/gpu.h>
#include <impossible/thread.h>

#ifdef IM_GPU_TEST_HOOKS
#include "gpu_hooks.h"
/* The names are such as ID3D11Device_CreateBuffer. */
#define IM_D3D_TRY(name, call) (im_test_gpu_fails(#name) ? im_test_gpu_failure() : im_test_gpu_made(#name, (call)))
#define IM_D3D_SEEN(name) im_test_gpu_seen(#name)
#define IM_GPU_REACH(gpu, when, name) im_test_gpu_reach(gpu, when, #name)
#define IM_GPU_WATCHED(factory, cookie, begins) im_test_gpu_watched(factory, cookie, begins)
#define IM_GPU_STARTS(call) (im_test_gpu_fails("im_thread_start") ? ((void)im_test_gpu_failure(), IM_ERR_NO_RESOURCES) : (call))
#else
#define IM_GPU_REACH(gpu, when, name) ((void)0)
#define IM_GPU_WATCHED(factory, cookie, begins) ((void)0)
#define IM_GPU_STARTS(call) (call)
#endif
#include "im_d3d.h"

enum { IM_GPU_SAMPLINGS = 4, IM_GPU_BLENDS = 4, IM_GPU_DEPTHS = 3, IM_GPU_VERTEX_VIEWS = 4, IM_GPU_PIXEL_VIEWS = 8, IM_GPU_RANGES = 8 };

struct im_gpu {
    IM_ID3D11Device *device;
    IM_ID3D11DeviceContext *context;
    IM_IDXGIFactory2 *factory;
    uint32_t feature_level;
    uint32_t driver;
    uint32_t objects; /* What was made and is not closed. */
    bool closed;      /* The program is done with it: the last object takes it along. */
    bool lost;        /* Windows took the device away: until im_gpu_recreate only Release is called, and what the factory was asked is taken back. */
    bool bound;       /* The context holds objects of the last draw. */
    IM_ID3D11BlendState *blends[IM_GPU_BLENDS];
    IM_ID3D11SamplerState *samplers[IM_GPU_SAMPLINGS];
    IM_ID3D11DepthStencilState *depths[IM_GPU_DEPTHS];
    IM_ID3D11RasterizerState *raster;
#ifdef IM_GPU_TEST_HOOKS
    im_test_gpu_moment removed_at; /* When a test takes the device away. */
#endif
};

struct im_gpu_buffer {
    im_gpu *gpu;
    IM_ID3D11Buffer *buffer;
    im_gpu_buffer_kind kind;
    size_t size;
    void *indices; /* The same bytes for the processor, because a draw needs the greatest index. NULL for the other kinds. */
    struct im_gpu_range { /* The ranges that were drawn last, with that index. */
        int first, count; /* count is 0 where none is. */
        bool wide;
        uint32_t greatest;
    } ranges[IM_GPU_RANGES];
    int next_range;
};

struct im_gpu_texture {
    im_gpu *gpu;
    IM_ID3D11Resource *resource; /* A 2D or a 3D texture, by info.depth. */
    IM_ID3D11ShaderResourceView *view; /* NULL with four samples and for depth. */
    IM_ID3D11RenderTargetView **targets; /* One for each slice. */
    IM_ID3D11DepthStencilView *depth;
    im_gpu_texture_info info; /* depth and samples are at least 1 here. */
    bool volume;
    int level_count;
};

struct im_gpu_program {
    im_gpu *gpu;
    IM_ID3D11VertexShader *vertex;
    IM_ID3D11PixelShader *pixel;
    IM_ID3D11InputLayout *layout;
    uint32_t vertex_stride, instance_stride;
};

struct im_gpu_canvas {
    im_gpu *gpu;
    void *window; /* The HWND. */
    IM_IDXGISwapChain1 *chain;
    IM_ID3D11Texture2D *picture; /* NULL with target when Windows refused it. */
    IM_ID3D11RenderTargetView *target;
    int width, height;
    bool watched;    /* Windows tells the window when it may be seen again. */
    uint32_t cookie; /* The number that takes that back. */
    struct im_gpu_clock { /* Where Windows refuses that. */
        im_thread *thread; /* NULL where none is needed. */
        im_mutex lock;     /* Of the three below. */
        im_cond change;
        bool hidden; /* The last frame was not seen. */
        bool ends;
    } clock;
};

/* The status of a result of Direct3D. Every result comes through here, because any refusal may hide that the device is gone. */
im_gpu_status im_gpu_result(im_gpu *gpu, IM_D3D_HRESULT result);

/* True for the results that say that the device is gone. */
bool im_gpu_is_loss(IM_D3D_HRESULT result);

/* The context lets go of everything, so that what is closed or resized is really free. */
void im_gpu_unbind(im_gpu *gpu);

/* An object is made, or is gone. */
void im_gpu_keep(im_gpu *gpu);
void im_gpu_drop(im_gpu *gpu);

/* Bytes of a pixel, or 0 for what is no format, and the number that DXGI has for it. */
uint32_t im_gpu_pixel_size(im_gpu_format format);
uint32_t im_gpu_dxgi_format(im_gpu_format format);

/* True when size bytes hold rows of row bytes with pitch bytes from one to the next. */
bool im_gpu_rows_fit(size_t row, uint32_t rows, size_t size, size_t pitch);

/* Copies one level and slice of a texture out through one that the processor may read. from is NULL for a canvas without a picture. */
im_gpu_status im_gpu_read_pixels(im_gpu *gpu, IM_ID3D11Resource *from, const im_gpu_texture_info *info, bool volume, int levels, int level, int slice,
                                 void *pixels, size_t size, size_t pitch);

/* Measures compiled shader bytes, vertex or pixel, without reading outside them. */
bool im_gpu_shader_is_sound(const void *bytes, size_t size, bool vertex);

/* True when a sound vertex shader reads something that a buffer has to hold, not only the number of the vertex or instance. */
bool im_gpu_shader_reads_buffers(const void *bytes);
