/* Impossible SDK: drawing on the graphics card with Direct3D 11, which is loaded at run time. Tier 6. */
#pragma once
#include <impossible/base.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The window of <impossible/window.h>. */
struct im_window;

/* An open GPU session holding the Direct3D 11 device, context and DXGI factory. */
typedef struct im_gpu im_gpu;

/* The result of opening or checking the GPU part. */
typedef enum im_gpu_status {
    IM_GPU_OK = 0,               /* The GPU device and DXGI factory are ready at feature level 11.0. */
    IM_GPU_NO_DLL = 1,           /* d3d11.dll or dxgi.dll could not be loaded at run time. */
    IM_GPU_NO_EXPORT = 2,        /* A required export (D3D11CreateDevice or CreateDXGIFactory1) is missing. */
    IM_GPU_NO_FEATURE_LEVEL = 3, /* No adapter offers D3D_FEATURE_LEVEL_11_0 or device creation failed. */
    IM_GPU_NO_MEMORY = 4,        /* The SDK could not allocate the im_gpu state. */
    IM_GPU_INVALID = 5,          /* An argument is wrong. Nothing was drawn, made or changed. */
    IM_GPU_UNSUPPORTED = 6,      /* This graphics card cannot do that, such as four samples in a format. */
    IM_GPU_FAILED = 7,           /* Windows refused, for example without memory on the card. What was there still works. */
    IM_GPU_HIDDEN = 8,           /* Nobody sees the window now: it is minimized, or its desktop is not shown. paint is called again by itself. */
    IM_GPU_LOST = 9              /* Windows took the graphics device away: im_gpu_recreate says what to do. */
} im_gpu_status;

/* Loads d3d11.dll and dxgi.dll at run time and opens a Direct3D 11.0 device and DXGI factory.
   On any failure, sets *out to NULL (when out is non-NULL) and returns a status without aborting;
   when im_gpu_status_is_no_gpu(status) is true, the program falls back to its CPU path. */
im_gpu_status im_gpu_open(im_gpu **out);

/* Releases the Direct3D 11 device, context and DXGI factory held by gpu and frees it.
   im_gpu_close(NULL) does nothing. What was made with gpu may be closed before or after it: the device goes with the last. */
void im_gpu_close(im_gpu *gpu);

/* Opens a new device in gpu after IM_GPU_LOST.
   Windows takes the device away when the driver is updated, hangs or resets, or when the card goes. The calls that make
   something, read back, present or change a size are told of it. A clear, a write and most draws are not, so they may still
   answer IM_GPU_OK for a moment. From the first IM_GPU_LOST on every call with gpu or with what was made with it answers
   the same, and nothing is drawn. Then close every buffer, texture, program and canvas, call this, and make them again; gpu
   itself stays the same pointer. Or close gpu as well and go on without a graphics card, in a new window (im_gpu_canvas).
   IM_GPU_INVALID when something made with gpu is still open. When no device is there, the answer is the one that im_gpu_open
   gives, gpu stays lost, and a later call may work. A gpu that is not lost stays as it is, with IM_GPU_OK. */
im_gpu_status im_gpu_recreate(im_gpu *gpu);

/* Returns a stable ASCII name for a GPU status value, or "unknown" when out of range. */
const char *im_gpu_status_name(im_gpu_status status);

/* True when status means no usable GPU is available and the program should take its CPU path
   (IM_GPU_NO_DLL, IM_GPU_NO_EXPORT or IM_GPU_NO_FEATURE_LEVEL). False for every other value, IM_GPU_LOST
   among them: im_gpu_recreate may find a device again. */
bool im_gpu_status_is_no_gpu(im_gpu_status status);

/* One thread uses an im_gpu and all that is made with it. Another thread opens an im_gpu of its own.
   Each call below that makes something sets *out to NULL when it does not return IM_GPU_OK, and leaves nothing half made. */

/* How a pixel is stored. Colour is premultiplied by alpha where a draw uses IM_GPU_OVER. */
typedef enum im_gpu_format {
    IM_GPU_BGRA8 = 1,   /* 4 bytes, as in im_surface and in the picture of a window. */
    IM_GPU_RGBA8 = 2,   /* 4 bytes. */
    IM_GPU_R8 = 3,      /* 1 byte. */
    IM_GPU_RGBA16F = 4, /* 8 bytes: four half floats, so light may be brighter than white. */
    IM_GPU_DEPTH = 5    /* How far away a pixel is, 0 to 1. Only draws and im_gpu_clear write it, and nothing reads it back. */
} im_gpu_format;

/* Vertices, instances, indices or the constants of a shader on the card. */
typedef struct im_gpu_buffer im_gpu_buffer;

/* What a buffer holds. */
typedef enum im_gpu_buffer_kind {
    IM_GPU_VERTICES = 1, /* Of the vertices of a shape, or of its instances. */
    IM_GPU_INDICES = 2,  /* 16 bits each, or 32 with wide_indices in the draw. */
    IM_GPU_CONSTANTS = 3 /* At most 65,536 bytes, a multiple of 16. */
} im_gpu_buffer_kind;

/* Makes a buffer of 1 to 134,217,728 bytes and copies as many from bytes, or fills it with zeros when bytes is NULL. */
im_gpu_status im_gpu_buffer_open(im_gpu *gpu, im_gpu_buffer_kind kind, const IM_MEMORY void *bytes, size_t size, im_gpu_buffer **out);

/* Writes size bytes at offset. Constants are written whole: offset 0 and their full size. */
im_gpu_status im_gpu_buffer_write(im_gpu_buffer *buffer, size_t offset, const IM_MEMORY void *bytes, size_t size);

/* Reads size bytes at offset back. It waits for the card, so it is for tests and not for every frame. */
im_gpu_status im_gpu_buffer_read(im_gpu_buffer *buffer, size_t offset, IM_MEMORY void *bytes, size_t size);

/* im_gpu_buffer_close(NULL) does nothing. */
void im_gpu_buffer_close(im_gpu_buffer *buffer);

/* A picture on the card, which shaders read and draws write. */
typedef struct im_gpu_texture im_gpu_texture;

/* What a texture is. */
typedef struct im_gpu_texture_info {
    im_gpu_format format;
    int width, height; /* 1 to 16,384 pixels, or 2,048 with depth. */
    int depth;         /* 0 for a picture, or the 1 to 2,048 slices of a volume. */
    int samples;       /* 0 or 1, or 4 for smooth edges: draw into it, then im_gpu_texture_resolve. Not with depth or levels. */
    bool levels;       /* With all its smaller levels, each half as wide and high as the one before, down to one pixel. */
} im_gpu_texture_info;

/* Makes a texture of zeros. IM_GPU_UNSUPPORTED means that this card has no four samples in the format. */
im_gpu_status im_gpu_texture_open(im_gpu *gpu, const im_gpu_texture_info *info, im_gpu_texture **out);

/* Writes one level of one slice, from size bytes with pitch bytes from row to row. The last row may end at its last pixel.
   Not for four samples or IM_GPU_DEPTH, which are drawn. */
im_gpu_status im_gpu_texture_write(im_gpu_texture *texture, int level, int slice, const IM_MEMORY void *pixels, size_t size, size_t pitch);

/* Reads one level of one slice back, and leaves the bytes between the rows alone. It waits for the card, so it is for
   tests and pictures that are saved, not for every frame. Not for four samples or IM_GPU_DEPTH. */
im_gpu_status im_gpu_texture_read(im_gpu_texture *texture, int level, int slice, IM_MEMORY void *pixels, size_t size, size_t pitch);

/* Makes every smaller level from the first one, on the card. */
im_gpu_status im_gpu_texture_make_levels(im_gpu_texture *texture);

/* Writes the mean of the four samples of from into to, which has one sample and the same size and format. */
im_gpu_status im_gpu_texture_resolve(im_gpu_texture *from, im_gpu_texture *to);

/* im_gpu_texture_close(NULL) does nothing. */
void im_gpu_texture_close(im_gpu_texture *texture);

/* A vertex shader and a pixel shader with what the first one reads from the buffers. */
typedef struct im_gpu_program im_gpu_program;

/* The type of one input of a vertex shader. */
typedef enum im_gpu_type {
    IM_GPU_FLOAT = 1,
    IM_GPU_FLOAT2 = 2,
    IM_GPU_FLOAT3 = 3,
    IM_GPU_FLOAT4 = 4,
    IM_GPU_COLOR = 5 /* 4 bytes, red first, that the shader reads as four numbers from 0 to 1. */
} im_gpu_type;

/* One input of a vertex shader, and where it stands in a vertex or instance. */
typedef struct im_gpu_input {
    const char *name;    /* The semantic in the shader without its number, such as "TEXCOORD". */
    int number;          /* The number behind it. */
    im_gpu_type type;
    int offset;          /* Bytes from the start of the vertex or instance, a multiple of 4. */
    bool each_instance;  /* From the instances of the draw, not from its vertices. */
} im_gpu_input;

/* The shaders are what impossible_add_shader compiled: vs_5_0 and ps_5_0. */
typedef struct im_gpu_program_info {
    const IM_MEMORY void *vertex_shader;
    size_t vertex_shader_size;
    const IM_MEMORY void *pixel_shader;
    size_t pixel_shader_size;
    const im_gpu_input *inputs; /* At most 16, or NULL for a shader that needs only the number of the vertex. */
    int input_count;
    int vertex_stride;   /* Bytes of one vertex, a multiple of 4 up to 2,048, or 0 without vertices. */
    int instance_stride; /* The same of one instance. */
} im_gpu_program_info;

/* Makes a program. IM_GPU_INVALID when a shader is no whole vs_5_0 or ps_5_0, or when the inputs lead out of a vertex or are
   not what the vertex shader reads. The bytes and names are not needed afterwards. */
im_gpu_status im_gpu_program_open(im_gpu *gpu, const im_gpu_program_info *info, im_gpu_program **out);

/* im_gpu_program_close(NULL) does nothing. */
void im_gpu_program_close(im_gpu_program *program);

/* The picture of a window, drawn by the card. The window gets no other drawing while it is open, and once
   im_gpu_canvas_present has shown a frame Windows shows nothing else in that window any more, also after the canvas is
   closed: not what the paint of an im_window draws either. A program that goes on without the card opens a new window at the
   place of the old one, as samples/gpu/main.c does. */
typedef struct im_gpu_canvas im_gpu_canvas;

/* Makes the canvas of an open window, with as many pixels as it has, up to 16,384 on a side. Close it before the window. */
im_gpu_status im_gpu_canvas_open(im_gpu *gpu, struct im_window *window, im_gpu_canvas **out);

/* Gives the canvas the pixels that the window has now. Call it before you draw a frame: it does nothing when they are the
   same. IM_GPU_HIDDEN means that the window is minimized, and IM_GPU_UNSUPPORTED that it has more than 16,384 pixels on a
   side: the canvas keeps its size. When Windows refuses, it goes back to the size it had; if that is refused too, drawing
   answers IM_GPU_FAILED until a later call of this works. */
im_gpu_status im_gpu_canvas_resize(im_gpu_canvas *canvas);

/* The pixels of the canvas. */
void im_gpu_canvas_size(const im_gpu_canvas *canvas, int *width, int *height);

/* Reads the frame that was drawn and not yet presented, as IM_GPU_BGRA8. The rules of im_gpu_texture_read hold. */
im_gpu_status im_gpu_canvas_read(im_gpu_canvas *canvas, IM_MEMORY void *pixels, size_t size, size_t pitch);

/* Shows the frame. With wait it returns with the next picture of the display, so a loop runs at its speed. The next frame
   starts with unknown pixels: clear it or draw all of it. IM_GPU_HIDDEN means that nobody saw it: the window is
   minimized, or its desktop is not shown, as behind the lock screen. Windows does not say when other windows only cover it.
   Ask for no frame then: the whole window becomes due for painting, and its paint is called, when it may be seen again. */
im_gpu_status im_gpu_canvas_present(im_gpu_canvas *canvas, bool wait);

/* im_gpu_canvas_close(NULL) does nothing. */
void im_gpu_canvas_close(im_gpu_canvas *canvas);

/* Where a draw goes: a canvas or a texture, never both. */
typedef struct im_gpu_target {
    im_gpu_canvas *canvas;
    im_gpu_texture *texture; /* Its first level. */
    int slice;               /* Of a volume, else 0. */
    im_gpu_texture *depth;   /* NULL, or an IM_GPU_DEPTH texture of the same size and samples. */
} im_gpu_target;

/* Fills the whole target with a colour of four numbers, red first, and its depth with 1. Either stays when it is not there. */
im_gpu_status im_gpu_clear(im_gpu *gpu, const im_gpu_target *target, const float color[4]);

/* How a shader reads between pixels, and what it finds outside a texture. */
typedef enum im_gpu_sampling {
    IM_GPU_LINEAR = 0,        /* The mean of the pixels around, and the edge goes on outside. */
    IM_GPU_NEAREST = 1,       /* The nearest pixel, and the edge goes on outside. */
    IM_GPU_LINEAR_REPEAT = 2, /* The texture starts again outside. */
    IM_GPU_NEAREST_REPEAT = 3
} im_gpu_sampling;

/* A texture that a shader reads, and how. */
typedef struct im_gpu_view {
    im_gpu_texture *texture;
    im_gpu_sampling sampling; /* Of the sampler with the same number as the texture. */
} im_gpu_view;

/* How the new colour meets the old one. */
typedef enum im_gpu_blend {
    IM_GPU_REPLACE = 0,
    IM_GPU_OVER = 1,    /* Over the old one by its alpha, premultiplied. */
    IM_GPU_ADD = 2,     /* Light on light. */
    IM_GPU_COVERAGE = 3 /* Its alpha says how many of the four samples it covers. */
} im_gpu_blend;

/* What a draw does with the depth of its target. */
typedef enum im_gpu_depth_use {
    IM_GPU_NO_DEPTH = 0,
    IM_GPU_DEPTH_TEST = 1,          /* Only what is as near as the depth or nearer is drawn. */
    IM_GPU_DEPTH_TEST_AND_WRITE = 2 /* And its own depth is kept. */
} im_gpu_depth_use;

/* A part of a target. */
typedef struct im_gpu_rect {
    int x, y, width, height; /* Pixels. All four 0 is the whole target. */
} im_gpu_rect;

/* The whole state of a draw. Nothing stays from the draw before, so {0} and the fields that matter are enough. */
typedef struct im_gpu_draw_info {
    im_gpu_target target;
    im_gpu_program *program;
    im_gpu_buffer *vertices;  /* Needed when the program has a vertex_stride. */
    im_gpu_buffer *instances; /* Needed when it has an instance_stride. */
    im_gpu_buffer *indices;   /* Three for each triangle; both of its sides are drawn. */
    bool wide_indices;
    int first_index, index_count;
    int instance_count;       /* 0 is one shape without instances. */
    im_gpu_buffer *vertex_constants, *pixel_constants; /* b0 of each shader. */
    im_gpu_view vertex_views[4], pixel_views[8];       /* t0 and s0 on. A texture that is drawn into cannot be read. */
    im_gpu_blend blend;
    im_gpu_depth_use depth;
    im_gpu_rect viewport; /* Where -1 to 1 of the vertex shader lands. */
    im_gpu_rect clip;     /* Nothing outside is drawn. */
} im_gpu_draw_info;

/* Draws triangles. IM_GPU_INVALID when something is missing or made with another im_gpu, when a buffer is shorter than the
   indices, vertices or instances of this draw, when the target is read as well, or when a number is outside its range: then
   nothing was drawn. */
im_gpu_status im_gpu_draw(im_gpu *gpu, const im_gpu_draw_info *info);

#ifdef __cplusplus
}
#endif
