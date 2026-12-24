/* Draws with the gpu part and holds every pixel against numbers that are worked out here, never against another draw.
   gpu-draw-test.exe card | software [window | screen]: which device, and whether the cases of a window run too. With screen it
   does nothing but show a picture in front of everything, read it off the screen and hide it behind another desktop, so only
   the live tests ask for that. */
#include <impossible/base.h>
#include <impossible/file.h>
#include <impossible/gpu.h>
#include <impossible/thread.h>
#include <impossible/window.h>
#include <stdint.h>
#include <string.h>
#include "../../src/gpu/gpu_hooks.h"
#include "../../src/window_native.h"

typedef intptr_t (*farproc)(void);
__declspec(dllimport) void *LoadLibraryW(const wchar_t *name);
__declspec(dllimport) farproc GetProcAddress(void *module, const char *name);

void im_win_test_fail_next_post(int fail_count);

extern const unsigned char vs_plain[], vs_many[], vs_high[], vs_deep[], vs_number[], ps_picture[], ps_color[];
extern const unsigned int vs_plain_size, vs_many_size, vs_high_size, vs_deep_size, vs_number_size, ps_picture_size, ps_color_size;

static _Atomic int g_faults;

static void number(int64_t value) {
    char text[24];
    size_t at = sizeof text - 1;
    bool below = value < 0;
    uint64_t left = below ? (uint64_t)-value : (uint64_t)value;
    text[at] = 0;
    do text[--at] = (char)('0' + left % 10u);
    while (left /= 10u);
    if (below) text[--at] = '-';
    im_print(text + at);
}

static void fault(int line, const char *what, int64_t a, int64_t b) {
    if (++g_faults > 40) return;
    im_print("FAULT line ");
    number(line);
    im_print(": ");
    im_print(what);
    im_print(" ");
    number(a);
    im_print(" ");
    number(b);
    im_print("\n");
}

#define HOLDS(what) do { if (!(what)) fault(__LINE__, #what, 0, 0); } while (0)
#define SAME(a, b) do { int64_t a_ = (int64_t)(a), b_ = (int64_t)(b); if (a_ != b_) fault(__LINE__, #a, a_, b_); } while (0)
#define OK(call) SAME(call, IM_GPU_OK)

/* What the cases share. */
typedef struct tools {
    im_gpu *gpu;
    im_gpu_program *plain, *many, *high, *deep;
    im_gpu_buffer *quad, *indices, *white, *still;
} tools;

typedef struct corner { float x, y, u, v; } corner;
static const im_gpu_input PLAIN[] = { {"POSITION", 0, IM_GPU_FLOAT2, 0, false}, {"TEXCOORD", 0, IM_GPU_FLOAT2, 8, false} };
static const im_gpu_input MANY[] = { {"POSITION", 0, IM_GPU_FLOAT2, 0, false}, {"TEXCOORD", 0, IM_GPU_FLOAT2, 8, false},
                                     {"TEXCOORD", 1, IM_GPU_FLOAT2, 0, true}, {"COLOR", 0, IM_GPU_COLOR, 8, true} };
static const im_gpu_input DEEP[] = { {"POSITION", 0, IM_GPU_FLOAT3, 0, false}, {"COLOR", 0, IM_GPU_FLOAT4, 12, false} };

static bool open_tools(tools *t) {
    static const corner quad[] = { {-1, 1, 0, 0}, {1, 1, 1, 0}, {-1, -1, 0, 1}, {1, -1, 1, 1} };
    static const uint16_t order[] = { 0, 1, 2, 2, 1, 3 };
    static const float white[] = { 1, 1, 1, 1 };
    if (!t->gpu) OK(im_gpu_open(&t->gpu));
    if (!t->gpu) return false;
    OK(im_gpu_program_open(t->gpu, &(im_gpu_program_info){vs_plain, vs_plain_size, ps_picture, ps_picture_size, PLAIN, 2, sizeof(corner), 0}, &t->plain));
    OK(im_gpu_program_open(t->gpu, &(im_gpu_program_info){vs_many, vs_many_size, ps_color, ps_color_size, MANY, 4, sizeof(corner), 12}, &t->many));
    OK(im_gpu_program_open(t->gpu, &(im_gpu_program_info){vs_high, vs_high_size, ps_color, ps_color_size, PLAIN, 2, sizeof(corner), 0}, &t->high));
    OK(im_gpu_program_open(t->gpu, &(im_gpu_program_info){vs_deep, vs_deep_size, ps_color, ps_color_size, DEEP, 2, 28, 0}, &t->deep));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, quad, sizeof quad, &t->quad));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_INDICES, order, sizeof order, &t->indices));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_CONSTANTS, white, sizeof white, &t->white));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_CONSTANTS, NULL, 16, &t->still));
    return t->plain && t->many && t->high && t->deep && t->quad && t->indices && t->white && t->still;
}

static void close_tools(tools *t) {
    im_gpu_program_close(t->plain);
    im_gpu_program_close(t->many);
    im_gpu_program_close(t->high);
    im_gpu_program_close(t->deep);
    im_gpu_buffer_close(t->quad);
    im_gpu_buffer_close(t->indices);
    im_gpu_buffer_close(t->white);
    im_gpu_buffer_close(t->still);
    im_gpu_close(t->gpu);
}

static im_gpu_texture *texture(const tools *t, im_gpu_format format, int width, int height) {
    im_gpu_texture *made = NULL;
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = format, .width = width, .height = height}, &made));
    return made;
}

/* A draw of the whole quad. The fields that a case is about are set after it. */
static im_gpu_draw_info quad(const tools *t, im_gpu_texture *to, im_gpu_texture *from) {
    return (im_gpu_draw_info){ .target = {.texture = to}, .program = t->plain, .vertices = t->quad, .indices = t->indices, .index_count = 6,
                               .vertex_constants = t->still, .pixel_constants = t->white, .pixel_views = {{from, IM_GPU_NEAREST}} };
}

static uint32_t rgba(int r, int g, int b, int a) {
    return (uint32_t)r | (uint32_t)g << 8 | (uint32_t)b << 16 | (uint32_t)a << 24;
}

static int apart(uint32_t a, uint32_t b) {
    int most = 0;
    for (int i = 0; i < 32; i += 8) {
        int d = (int)(a >> i & 255u) - (int)(b >> i & 255u);
        if (d < 0) d = -d;
        if (d > most) most = d;
    }
    return most;
}

/* Each pixel of the first level equals want[y * width + x] within some steps of 255. */
static void pixels_are(int line, im_gpu_texture *seen, int slice, int width, int height, const uint32_t *want, int steps) {
    static uint32_t got[64 * 64];
    im_gpu_status status = im_gpu_texture_read(seen, 0, slice, got, (size_t)(width * height) * 4u, (size_t)width * 4u);
    if (status != IM_GPU_OK) {
        fault(line, "read", status, 0);
        return;
    }
    for (int i = 0; i < width * height; i++) {
        if (apart(got[i], want[i]) > steps) {
            fault(line, "pixel is, should be", (int64_t)got[i], (int64_t)want[i]);
            fault(line, "at", i % width, i / width);
            return;
        }
    }
}
#define PIXELS(seen, slice, width, height, want, steps) pixels_are(__LINE__, seen, slice, width, height, want, steps)

/* Cases. */

static void buffers(const tools *t) {
    uint8_t bytes[256], back[256];
    for (int i = 0; i < 256; i++) bytes[i] = (uint8_t)(i * 37 + 11);
    for (int kind = IM_GPU_VERTICES; kind <= IM_GPU_CONSTANTS; kind++) {
        im_gpu_buffer *buffer = NULL;
        OK(im_gpu_buffer_open(t->gpu, (im_gpu_buffer_kind)kind, bytes, sizeof bytes, &buffer));
        memset(back, 0, sizeof back);
        OK(im_gpu_buffer_read(buffer, 0, back, sizeof back));
        SAME(memcmp(back, bytes, sizeof bytes), 0);
        if (kind != IM_GPU_CONSTANTS) {
            OK(im_gpu_buffer_write(buffer, 100, bytes, 7));
            OK(im_gpu_buffer_read(buffer, 99, back, 9));
            HOLDS(back[0] == bytes[99] && memcmp(back + 1, bytes, 7) == 0 && back[8] == bytes[107]);
        }
        im_gpu_buffer_close(buffer);
        OK(im_gpu_buffer_open(t->gpu, (im_gpu_buffer_kind)kind, NULL, 16, &buffer));
        OK(im_gpu_buffer_read(buffer, 0, back, 16));
        for (int i = 0; i < 16; i++) SAME(back[i], 0);
        im_gpu_buffer_close(buffer);
    }
}

static void textures(const tools *t) {
    static uint8_t put[64 * 1024], got[64 * 1024];
    static const struct { im_gpu_format format; int size; } formats[] = { {IM_GPU_BGRA8, 4}, {IM_GPU_RGBA8, 4}, {IM_GPU_R8, 1}, {IM_GPU_RGBA16F, 8} };
    for (int f = 0; f < 4; f++) {
        for (int shape = 0; shape < 4; shape++) { /* a picture, one with levels, a volume, one with levels */
            im_gpu_texture_info info = { .format = formats[f].format, .width = 13, .height = 6, .depth = shape >= 2 ? 5 : 0, .levels = shape % 2 == 1 };
            im_gpu_texture *made = NULL;
            OK(im_gpu_texture_open(t->gpu, &info, &made));
            if (!made) return;
            for (int level = 0; level < (info.levels ? 4 : 1); level++) {
                int width = 13 >> level, height = 6 >> level > 0 ? 6 >> level : 1, slices = shape >= 2 ? (5 >> level > 0 ? 5 >> level : 1) : 1;
                size_t row = (size_t)(width * formats[f].size), pitch = row + 24, size = pitch * (size_t)(height - 1) + row;
                for (int pass = 0; pass < 2; pass++) { /* every slice is written before the first is read */
                    for (int slice = 0; slice < slices; slice++) {
                        /* Bytes below 60 in the upper half of a half float are finite, so they stay as they are. */
                        for (size_t i = 0; i < size; i++) put[i] = (uint8_t)((i * 7 + (size_t)(level * 13 + slice * 29 + shape)) % 60);
                        if (pass == 0) OK(im_gpu_texture_write(made, level, slice, put, size, pitch));
                        else {
                            memset(got, 0xEE, sizeof got);
                            OK(im_gpu_texture_read(made, level, slice, got, size, pitch));
                            for (size_t i = 0; i < size + 8; i++) {
                                uint8_t want = i < size && i % pitch < row ? put[i] : 0xEE;
                                if (got[i] == want) continue;
                                fault(__LINE__, "byte", (int64_t)i, f * 100 + shape * 10 + level);
                                break;
                            }
                        }
                    }
                }
            }
            im_gpu_texture_close(made);
        }
    }
}

/* A picture 4 wide and 3 high, 4 times as large: linear and nearest, worked out for the middle of each pixel. */
static void picture_as_the_processor_draws_it(const tools *t) {
    static const uint32_t small[12] = {
        0xFF0000FFu, 0xFF00FF00u, 0xFFFF0000u, 0xFFFFFFFFu, 0xFF102030u, 0xFF405060u, 0xFF708090u, 0xFFA0B0C0u, 0xFF00FFFFu, 0xFFFF00FFu, 0xFFFFFF00u, 0xFF7F7F7Fu };
    static uint32_t want[16 * 12];
    im_gpu_texture *from = texture(t, IM_GPU_RGBA8, 4, 3), *to = texture(t, IM_GPU_RGBA8, 16, 12), *blue = texture(t, IM_GPU_BGRA8, 16, 12);
    OK(im_gpu_texture_write(from, 0, 0, small, sizeof small, 16));
    for (int linear = 0; linear < 2; linear++) {
        for (int y = 0; y < 12; y++) {
            for (int x = 0; x < 16; x++) {
                int u = 2 * x + 1 - 4, v = 2 * y + 1 - 4; /* eighths of a small pixel from the middle of the first one */
                if (!linear) {
                    want[y * 16 + x] = small[y / 4 * 4 + x / 4];
                    continue;
                }
                int left = (u + 8) / 8 - 1, top = (v + 8) / 8 - 1, fx = u - left * 8, fy = v - top * 8, right = left + 1, under = top + 1;
                if (left < 0) left = 0;
                if (top < 0) top = 0;
                if (right > 3) right = 3;
                if (under > 2) under = 2;
                uint32_t out = 0;
                for (int c = 0; c < 32; c += 8) {
                    int a = (int)(small[top * 4 + left] >> c & 255u), b = (int)(small[top * 4 + right] >> c & 255u);
                    int d = (int)(small[under * 4 + left] >> c & 255u), e = (int)(small[under * 4 + right] >> c & 255u);
                    out |= (uint32_t)(((a * (8 - fx) + b * fx) * (8 - fy) + (d * (8 - fx) + e * fx) * fy + 32) / 64) << c;
                }
                want[y * 16 + x] = out;
            }
        }
        im_gpu_draw_info draw = quad(t, to, from);
        draw.pixel_views[0].sampling = linear ? IM_GPU_LINEAR : IM_GPU_NEAREST;
        OK(im_gpu_draw(t->gpu, &draw));
        PIXELS(to, 0, 16, 12, want, 1);
        draw.target.texture = blue; /* The same colours in the other order of bytes. */
        OK(im_gpu_draw(t->gpu, &draw));
        for (int i = 0; i < 16 * 12; i++) want[i] = (want[i] & 0xFF00FF00u) | (want[i] >> 16 & 255u) | (want[i] & 255u) << 16;
        PIXELS(blue, 0, 16, 12, want, 1);
    }
    im_gpu_texture_close(from);
    im_gpu_texture_close(to);
    im_gpu_texture_close(blue);
}

/* A picture two wide and one high over places 0 to 2: again and again, or its last pixel to the end. */
static void beside_the_picture(const tools *t) {
    static const corner twice[] = { {-1, 1, 0, 0}, {1, 1, 2, 0}, {-1, -1, 0, 2}, {1, -1, 2, 2} };
    static const uint32_t two[2] = { 0xFF0000FFu, 0xFFFF0000u };
    static const uint32_t want[4][4] = { {0xFF0000FFu, 0xFFFF0000u, 0xFFFF0000u, 0xFFFF0000u}, {0xFF0000FFu, 0xFFFF0000u, 0xFFFF0000u, 0xFFFF0000u},
                                         {0xFF0000FFu, 0xFFFF0000u, 0xFF0000FFu, 0xFFFF0000u}, {0xFF0000FFu, 0xFFFF0000u, 0xFF0000FFu, 0xFFFF0000u} };
    static const im_gpu_sampling how[4] = { IM_GPU_NEAREST, IM_GPU_LINEAR, IM_GPU_NEAREST_REPEAT, IM_GPU_LINEAR_REPEAT };
    im_gpu_buffer *vertices = NULL;
    im_gpu_texture *from = texture(t, IM_GPU_RGBA8, 2, 1), *to = texture(t, IM_GPU_RGBA8, 4, 1);
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, twice, sizeof twice, &vertices));
    OK(im_gpu_texture_write(from, 0, 0, two, sizeof two, 8));
    OK(im_gpu_clear(t->gpu, &(im_gpu_target){.texture = to}, (const float[]){1, 128 / 255.0f, 0, 1}));
    PIXELS(to, 0, 4, 1, ((const uint32_t[]){0xFF0080FFu, 0xFF0080FFu, 0xFF0080FFu, 0xFF0080FFu}), 0);
    for (int i = 0; i < 4; i++) {
        im_gpu_draw_info draw = quad(t, to, from);
        draw.vertices = vertices;
        draw.pixel_views[0].sampling = how[i];
        OK(im_gpu_draw(t->gpu, &draw));
        PIXELS(to, 0, 4, 1, want[i], 1);
    }
    im_gpu_buffer_close(vertices);
    im_gpu_texture_close(from);
    im_gpu_texture_close(to);
}

/* A program without vertices: its shader makes them from their number. */
static void without_vertices(const tools *t) {
    im_gpu_program *program = NULL;
    im_gpu_texture *to = texture(t, IM_GPU_RGBA8, 4, 4);
    OK(im_gpu_program_open(t->gpu, &(im_gpu_program_info){.vertex_shader = vs_number, .vertex_shader_size = vs_number_size, .pixel_shader = ps_color, .pixel_shader_size = ps_color_size}, &program));
    im_gpu_draw_info draw = { .target = {.texture = to}, .program = program, .indices = t->indices, .index_count = 3 };
    OK(im_gpu_draw(t->gpu, &draw));
    uint32_t want[16];
    for (int i = 0; i < 16; i++) want[i] = 0xFFFFFF00u;
    PIXELS(to, 0, 4, 4, want, 0);
    im_gpu_program_close(program);
    im_gpu_texture_close(to);
}

/* The vertices reach as far as the greatest index of this draw, in each way to write one, and after the indices changed. */
static void vertices_reach_the_indices(const tools *t) {
    static const uint32_t wide[] = { 0, 1, 2, 2, 1, 4 };
    im_gpu_buffer *indices = NULL;
    im_gpu_texture *to = texture(t, IM_GPU_RGBA8, 4, 4), *from = texture(t, IM_GPU_RGBA8, 1, 1);
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_INDICES, wide, sizeof wide, &indices));
    im_gpu_draw_info draw = quad(t, to, from);
    draw.indices = indices;
    draw.wide_indices = true;
    im_test_gpu_stats seen;
    im_test_gpu_get_stats(&seen, true);
    for (int again = 0; again < 2; again++) SAME(im_gpu_draw(t->gpu, &draw), IM_GPU_INVALID); /* 4 is the fifth of four. */
    im_test_gpu_get_stats(&seen, false);
    SAME(seen.calls, 0);
    draw.index_count = 3;
    OK(im_gpu_draw(t->gpu, &draw));
    static const uint32_t three = 3, five = 5;
    OK(im_gpu_buffer_write(indices, 20, &three, 4));
    draw.index_count = 6;
    OK(im_gpu_draw(t->gpu, &draw));
    OK(im_gpu_buffer_write(indices, 0, &five, 4));
    SAME(im_gpu_draw(t->gpu, &draw), IM_GPU_INVALID);
    draw.first_index = 3;
    draw.index_count = 3;
    OK(im_gpu_draw(t->gpu, &draw));
    im_gpu_buffer *one = NULL;
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, NULL, sizeof(corner), &one));
    draw = quad(t, to, from);
    draw.vertices = one;
    SAME(im_gpu_draw(t->gpu, &draw), IM_GPU_INVALID);
    im_gpu_buffer_close(one);
    im_gpu_buffer_close(indices);
    im_gpu_texture_close(to);
    im_gpu_texture_close(from);
}

/* Draws in a row that differ in everything. Each has the pixels worked out for it alone. */
static void no_draw_depends_on_the_one_before(const tools *t) {
    static const uint32_t two[2] = { 0xFF0000C8u, 0xFFC80000u }; /* red 200, blue 200 */
    static const float half[] = { 0.5f, 0.5f, 0.5f, 0.5f }, right[] = { 1, 0, 0, 0 };
    uint32_t want[64];
    im_gpu_texture *source = texture(t, IM_GPU_RGBA8, 2, 1), *a = texture(t, IM_GPU_RGBA8, 8, 8), *b = texture(t, IM_GPU_RGBA8, 8, 8);
    im_gpu_buffer *dim = NULL, *moved = NULL;
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_CONSTANTS, half, sizeof half, &dim));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_CONSTANTS, right, sizeof right, &moved));
    OK(im_gpu_texture_write(source, 0, 0, two, sizeof two, 8));
    static const float grey[] = { 100 / 255.0f, 100 / 255.0f, 100 / 255.0f, 1 };
    OK(im_gpu_clear(t->gpu, &(im_gpu_target){.texture = a}, grey));
    OK(im_gpu_clear(t->gpu, &(im_gpu_target){.texture = b}, grey));

    /* 1: half of both colours over the grey, only in columns 2 to 6 and rows 1 to 3. */
    im_gpu_draw_info draw = quad(t, a, source);
    draw.blend = IM_GPU_OVER;
    draw.pixel_constants = dim;
    draw.clip = (im_gpu_rect){2, 1, 5, 3};
    OK(im_gpu_draw(t->gpu, &draw));
    for (int i = 0; i < 64; i++) {
        int x = i % 8, y = i / 8;
        bool in = x >= 2 && x < 7 && y >= 1 && y < 4;
        want[i] = !in ? rgba(100, 100, 100, 255) : x < 4 ? rgba(150, 50, 50, 255) : rgba(50, 50, 150, 255);
    }
    PIXELS(a, 0, 8, 8, want, 1);

    /* 2: what was drawn into is read, into the upper right quarter of the other one, without blend, clip or dimming. */
    im_gpu_draw_info next = quad(t, b, a);
    next.viewport = (im_gpu_rect){4, 0, 4, 4};
    OK(im_gpu_draw(t->gpu, &next));
    uint32_t second[64];
    for (int i = 0; i < 64; i++) {
        int x = i % 8, y = i / 8;
        /* Nearest: pixel x reads the middle of two, which is the edge before column 2 x - 7. */
        second[i] = x >= 4 && y < 4 ? want[(2 * y + 1) * 8 + 2 * (x - 4) + 1] : rgba(100, 100, 100, 255);
    }
    PIXELS(b, 0, 8, 8, second, 1);

    /* 3: back into the first one, moved right by half, and added. The old target is a source, and the old source a target. */
    im_gpu_draw_info last = quad(t, a, source);
    last.vertex_constants = moved;
    last.blend = IM_GPU_ADD;
    OK(im_gpu_draw(t->gpu, &last));
    for (int i = 0; i < 64; i++) {
        if (i % 8 < 4) continue;
        int red = (int)(want[i] & 255u) + 200, blue = (int)(want[i] >> 16 & 255u);
        want[i] = rgba(red > 255 ? 255 : red, (int)(want[i] >> 8 & 255u), blue, 255);
    }
    PIXELS(a, 0, 8, 8, want, 1);
    PIXELS(b, 0, 8, 8, second, 1);
    im_gpu_buffer_close(dim);
    im_gpu_buffer_close(moved);
    im_gpu_texture_close(source);
    im_gpu_texture_close(a);
    im_gpu_texture_close(b);
}

/* Four shapes in one call, each two pixels wide, with their own place and colour. */
static void many_shapes_in_one_draw(const tools *t) {
    static const struct { float x, y; uint32_t color; } many[] = {
        {0.0f, 0.0f, 0xFF0000FFu}, {0.5f, 0.0f, 0xFF00FF00u}, {1.0f, -0.5f, 0xFFFF0000u}, {1.5f, -1.5f, 0xFFFFFFFFu}, {0.5f, -1.0f, 0xFF123456u} };
    static const corner cell[] = { {-1, 1, 0, 0}, {-0.5f, 1, 1, 0}, {-1, 0.5f, 0, 1}, {-0.5f, 0.5f, 1, 1} };
    static const uint32_t wide[] = { 9, 9, 9, 0, 1, 2, 2, 1, 3 };
    uint32_t want[64] = {0};
    im_gpu_buffer *instances = NULL, *small = NULL, *order = NULL;
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, many, sizeof many, &instances));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, cell, sizeof cell, &small));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_INDICES, wide, sizeof wide, &order));
    im_gpu_texture *to = texture(t, IM_GPU_RGBA8, 8, 8);
    im_gpu_draw_info draw = { .target = {.texture = to}, .program = t->many, .vertices = small, .instances = instances, .indices = order, .wide_indices = true,
                              .first_index = 3, .index_count = 6, .instance_count = 4 };
    OK(im_gpu_draw(t->gpu, &draw));
    for (int i = 0; i < 4; i++) { /* The fifth is not drawn. */
        int left = (int)(many[i].x * 4), top = (int)(-many[i].y * 4);
        for (int k = 0; k < 4; k++) want[(top + k / 2) * 8 + left + k % 2] = many[i].color;
    }
    PIXELS(to, 0, 8, 8, want, 0);
    im_gpu_buffer_close(instances);
    im_gpu_buffer_close(small);
    im_gpu_buffer_close(order);
    im_gpu_texture_close(to);
}

/* The upper edge of the shape follows a texture that the vertex shader reads: -1 plus what it has there. */
static void a_picture_read_for_each_vertex(const tools *t) {
    static const uint16_t halves[2][4] = { {0x3800, 0, 0, 0}, {0x3E00, 0, 0, 0} }; /* 0.5 and 1.5 */
    corner corners[8];
    static const uint16_t order[] = { 0, 1, 2, 2, 1, 3, 4, 5, 6, 6, 5, 7 };
    for (int i = 0; i < 2; i++) { /* Two columns, each as high as its pixel: the lower corners are moved off the target. */
        float x = (float)i - 1.0f, u = 0.25f + 0.5f * (float)i;
        corners[i * 4 + 0] = (corner){x, -1, u, 0.5f};
        corners[i * 4 + 1] = (corner){x + 1, -1, u, 0.5f};
        corners[i * 4 + 2] = (corner){x, -9, u, 0.5f};
        corners[i * 4 + 3] = (corner){x + 1, -9, u, 0.5f};
    }
    im_gpu_buffer *vertices = NULL, *indices = NULL;
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, corners, sizeof corners, &vertices));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_INDICES, order, sizeof order, &indices));
    im_gpu_texture *heights = texture(t, IM_GPU_RGBA16F, 2, 1), *to = texture(t, IM_GPU_RGBA8, 8, 8);
    OK(im_gpu_texture_write(heights, 0, 0, halves, sizeof halves, 16));
    im_gpu_draw_info draw = { .target = {.texture = to}, .program = t->high, .vertices = vertices, .indices = indices, .index_count = 12,
                              .vertex_views = {{heights, IM_GPU_NEAREST}} };
    OK(im_gpu_draw(t->gpu, &draw));
    uint32_t want[64];
    for (int i = 0; i < 64; i++) want[i] = i / 8 >= (i % 8 < 4 ? 6 : 2) ? 0xFFFFFFFFu : 0u;
    PIXELS(to, 0, 8, 8, want, 0);
    im_gpu_buffer_close(vertices);
    im_gpu_buffer_close(indices);
    im_gpu_texture_close(heights);
    im_gpu_texture_close(to);
}

static void one_slice_of_a_volume(const tools *t) {
    im_gpu_texture *volume = NULL, *from = texture(t, IM_GPU_RGBA8, 1, 1);
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 4, .height = 4, .depth = 4}, &volume));
    uint32_t fill[4][16], color = 0xFF336699u;
    for (int s = 0; s < 4; s++) {
        for (int i = 0; i < 16; i++) fill[s][i] = rgba(s * 10, i, 7, 255);
        OK(im_gpu_texture_write(volume, 0, s, fill[s], sizeof fill[s], 16));
    }
    OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
    im_gpu_draw_info draw = quad(t, volume, from);
    draw.target.slice = 2;
    OK(im_gpu_draw(t->gpu, &draw));
    for (int i = 0; i < 16; i++) fill[2][i] = color;
    for (int s = 0; s < 4; s++) PIXELS(volume, s, 4, 4, fill[s], 0);
    im_gpu_texture_close(volume);
    im_gpu_texture_close(from);
}

typedef struct deep { float x, y, z, r, g, b, a; } deep;

static float half_float(uint16_t bits) {
    int power = bits >> 10 & 31, part = bits & 1023;
    float value = power ? 1.0f + (float)part / 1024.0f : (float)part / 1024.0f;
    for (int i = power ? power : 1; i < 15; i++) value /= 2;
    for (int i = 15; i < power; i++) value *= 2;
    return bits >> 15 ? -value : value;
}

static void near_to(int line, float a, float b) {
    float d = a > b ? a - b : b - a;
    if (d > 0.004f) fault(line, "thousandths", (int64_t)(a * 1000), (int64_t)(b * 1000));
}

/* A scene as Screensavers draws one: half floats, four samples and depth, then one sample and every smaller level. */
static void scene_with_samples_depth_and_levels(const tools *t) {
    enum { SIZE = 8 };
    im_gpu_texture *scene = NULL, *depth = NULL, *flat = NULL;
    im_gpu_status status = im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA16F, .width = SIZE, .height = SIZE, .samples = 4}, &scene);
    OK(status);
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_DEPTH, .width = SIZE, .height = SIZE, .samples = 4}, &depth));
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA16F, .width = SIZE, .height = SIZE, .levels = true}, &flat));
    if (!scene || !depth || !flat) return;
    /* Red rises from depth 0 at the left to 1 at the right, green falls. Red is 3 times as bright as white. Both reach to
       the middle of column 6, so two of the four samples of that column are inside. */
    const float right = 0.625f;
    const deep red[] = { {-1, 1, 0, 3, 0, 0, 1}, {right, 1, right / 2 + 0.5f, 3, 0, 0, 1}, {-1, -1, 0, 3, 0, 0, 1}, {right, -1, right / 2 + 0.5f, 3, 0, 0, 1} };
    const deep green[] = { {-1, 1, 1, 0, 1, 0, 1}, {right, 1, 0.5f - right / 2, 0, 1, 0, 1}, {-1, -1, 1, 0, 1, 0, 1}, {right, -1, 0.5f - right / 2, 0, 1, 0, 1} };
    im_gpu_buffer *shapes[2] = {0};
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, red, sizeof red, &shapes[0]));
    OK(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, green, sizeof green, &shapes[1]));
    static const float black[] = { 0, 0, 0, 0 };
    for (int first = 0; first < 2; first++) {
        im_gpu_draw_info draw = { .target = {.texture = scene, .depth = depth}, .program = t->deep, .indices = t->indices, .index_count = 6, .depth = IM_GPU_DEPTH_TEST_AND_WRITE };
        OK(im_gpu_clear(t->gpu, &draw.target, black));
        draw.vertices = shapes[first];
        OK(im_gpu_draw(t->gpu, &draw));
        draw.vertices = shapes[1 - first];
        OK(im_gpu_draw(t->gpu, &draw));
        OK(im_gpu_texture_resolve(scene, flat));
        OK(im_gpu_texture_make_levels(flat));
        float above[SIZE * SIZE][3];
        for (int y = 0; y < SIZE; y++) {
            for (int x = 0; x < SIZE; x++) {
                float share = x < 6 ? 1.0f : x == 6 ? 0.5f : 0.0f;
                above[y * SIZE + x][0] = x < 4 ? 3.0f : 0.0f;
                above[y * SIZE + x][1] = x < 4 ? 0.0f : share;
                above[y * SIZE + x][2] = share;
            }
        }
        for (int level = 0, size = SIZE; level < 4; level++, size /= 2) {
            uint16_t got[SIZE * SIZE * 4];
            OK(im_gpu_texture_read(flat, level, 0, got, (size_t)(size * size) * 8u, (size_t)size * 8u));
            for (int i = 0; i < size * size; i++) {
                near_to(__LINE__, half_float(got[i * 4]), above[i][0]);
                near_to(__LINE__, half_float(got[i * 4 + 1]), above[i][1]);
                near_to(__LINE__, half_float(got[i * 4 + 3]), above[i][2]);
            }
            for (int i = 0; i < size * size / 4; i++) {
                int at = i / (size / 2) * 2 * size + i % (size / 2) * 2;
                for (int c = 0; c < 3; c++) above[i][c] = (above[at][c] + above[at + 1][c] + above[at + size][c] + above[at + size + 1][c]) / 4;
            }
        }
    }
    /* A test without writing leaves the depth: blue in the middle of it hides behind both and stays hidden. */
    im_gpu_draw_info draw = { .target = {.texture = scene, .depth = depth}, .program = t->deep, .vertices = shapes[0], .indices = t->indices, .index_count = 6 };
    OK(im_gpu_clear(t->gpu, &draw.target, black));
    draw.depth = IM_GPU_DEPTH_TEST;
    OK(im_gpu_draw(t->gpu, &draw));
    draw.depth = IM_GPU_DEPTH_TEST_AND_WRITE;
    draw.vertices = shapes[1];
    OK(im_gpu_draw(t->gpu, &draw)); /* Nothing of red is in the depth, so green is everywhere. */
    OK(im_gpu_texture_resolve(scene, flat));
    uint16_t got[SIZE * SIZE * 4];
    OK(im_gpu_texture_read(flat, 0, 0, got, sizeof got, SIZE * 8));
    near_to(__LINE__, half_float(got[0]), 0);
    near_to(__LINE__, half_float(got[1]), 1);
    im_gpu_buffer_close(shapes[0]);
    im_gpu_buffer_close(shapes[1]);
    im_gpu_texture_close(scene);
    im_gpu_texture_close(depth);
    im_gpu_texture_close(flat);
}

/* Half an alpha covers two of the four samples, without any order of the shapes. */
static void alpha_as_coverage(const tools *t) {
    im_gpu_texture *scene = NULL, *flat = texture(t, IM_GPU_RGBA8, 4, 4), *from = texture(t, IM_GPU_RGBA8, 1, 1);
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 4, .height = 4, .samples = 4}, &scene));
    const uint32_t color = rgba(200, 200, 200, 128);
    OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
    for (int blend = 0; blend < 4; blend++) {
        static const float black[] = { 0, 0, 0, 0 };
        im_gpu_draw_info draw = quad(t, scene, from);
        draw.blend = (im_gpu_blend)blend;
        OK(im_gpu_clear(t->gpu, &draw.target, black));
        OK(im_gpu_draw(t->gpu, &draw));
        OK(im_gpu_texture_resolve(scene, flat));
        uint32_t want[16];
        for (int i = 0; i < 16; i++) want[i] = blend == IM_GPU_COVERAGE ? rgba(100, 100, 100, 64) : color;
        PIXELS(flat, 0, 4, 4, want, 1);
    }
    im_gpu_texture_close(scene);
    im_gpu_texture_close(flat);
    im_gpu_texture_close(from);
}

/* Every wrong number is refused, and Direct3D hears of none. */
static void refusals(const tools *t) {
    tools other = {0};
    if (!open_tools(&other)) return;
    im_gpu_texture *to = texture(t, IM_GPU_RGBA8, 8, 8), *from = texture(t, IM_GPU_RGBA8, 8, 8), *foreign = texture(&other, IM_GPU_RGBA8, 8, 8);
    im_gpu_texture *depth = texture(t, IM_GPU_DEPTH, 8, 8), *small_depth = texture(t, IM_GPU_DEPTH, 4, 8), *four = NULL, *volume = NULL;
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 8, .height = 8, .samples = 4}, &four));
    OK(im_gpu_texture_open(t->gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 8, .height = 8, .depth = 3}, &volume));
    static uint8_t bytes[1024];
    im_gpu_buffer *buffer = (im_gpu_buffer *)(uintptr_t)1;
    im_gpu_texture *texture_out = (im_gpu_texture *)(uintptr_t)1;
    im_gpu_program *program = (im_gpu_program *)(uintptr_t)1;
    im_test_gpu_stats seen;
    im_test_gpu_get_stats(&seen, true);

#define REFUSED(call) SAME(call, IM_GPU_INVALID)
    const size_t bad_sizes[] = { 0, 128u * 1024u * 1024u + 1u, SIZE_MAX };
    for (int i = 0; i < 3; i++) {
        REFUSED(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, NULL, bad_sizes[i], &buffer));
        HOLDS(buffer == NULL);
    }
    REFUSED(im_gpu_buffer_open(NULL, IM_GPU_VERTICES, bytes, 16, &buffer));
    REFUSED(im_gpu_buffer_open(t->gpu, IM_GPU_VERTICES, bytes, 16, NULL));
    REFUSED(im_gpu_buffer_open(t->gpu, (im_gpu_buffer_kind)0, bytes, 16, &buffer));
    REFUSED(im_gpu_buffer_open(t->gpu, IM_GPU_CONSTANTS, bytes, 20, &buffer));
    REFUSED(im_gpu_buffer_open(t->gpu, IM_GPU_CONSTANTS, bytes, 65552, &buffer));
    REFUSED(im_gpu_buffer_write(t->quad, 60, bytes, 8));
    REFUSED(im_gpu_buffer_write(t->quad, SIZE_MAX, bytes, 8));
    REFUSED(im_gpu_buffer_write(t->quad, 8, bytes, SIZE_MAX));
    REFUSED(im_gpu_buffer_write(t->quad, 0, NULL, 8));
    REFUSED(im_gpu_buffer_write(t->quad, 0, bytes, 0));
    REFUSED(im_gpu_buffer_write(t->white, 0, bytes, 8));
    REFUSED(im_gpu_buffer_read(t->quad, 1, bytes, 64));
    REFUSED(im_gpu_buffer_read(t->quad, 0, NULL, 64));

    static const im_gpu_texture_info bad[] = {
        {.format = (im_gpu_format)0, .width = 1, .height = 1}, {.format = (im_gpu_format)6, .width = 1, .height = 1}, {.format = IM_GPU_R8, .width = 0, .height = 1},
        {.format = IM_GPU_R8, .width = 1, .height = -1}, {.format = IM_GPU_R8, .width = 16385, .height = 1}, {.format = IM_GPU_R8, .width = 2049, .height = 1, .depth = 1},
        {.format = IM_GPU_R8, .width = 1, .height = 1, .depth = 2049}, {.format = IM_GPU_R8, .width = 1, .height = 1, .depth = -1},
        {.format = IM_GPU_R8, .width = 1, .height = 1, .samples = 2}, {.format = IM_GPU_R8, .width = 1, .height = 1, .samples = -4},
        {.format = IM_GPU_R8, .width = 8, .height = 8, .samples = 4, .levels = true}, {.format = IM_GPU_R8, .width = 8, .height = 8, .depth = 2, .samples = 4},
        {.format = IM_GPU_DEPTH, .width = 8, .height = 8, .levels = true}, {.format = IM_GPU_DEPTH, .width = 8, .height = 8, .depth = 2} };
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        REFUSED(im_gpu_texture_open(t->gpu, &bad[i], &texture_out));
        HOLDS(texture_out == NULL);
    }
    REFUSED(im_gpu_texture_open(t->gpu, NULL, &texture_out));
    REFUSED(im_gpu_texture_open(t->gpu, &bad[0], NULL));
    const struct { im_gpu_texture *texture; int level, slice; size_t size, pitch; } places[] = {
        {to, 1, 0, 256, 32}, {to, -1, 0, 256, 32}, {to, 0, 1, 256, 32}, {to, 0, -1, 256, 32}, {to, 0, 0, 255, 32}, {to, 0, 0, 256, 31}, {to, 0, 0, 31, 32},
        {to, 0, 0, 1024, SIZE_MAX}, {to, 0, 0, 1024, 0}, {volume, 0, 3, 256, 32}, {depth, 0, 0, 256, 32}, {four, 0, 0, 256, 32} };
    for (size_t i = 0; i < sizeof places / sizeof *places; i++) {
        REFUSED(im_gpu_texture_write(places[i].texture, places[i].level, places[i].slice, bytes, places[i].size, places[i].pitch));
        REFUSED(im_gpu_texture_read(places[i].texture, places[i].level, places[i].slice, bytes, places[i].size, places[i].pitch));
    }
    REFUSED(im_gpu_texture_write(to, 0, 0, NULL, 256, 32));
    REFUSED(im_gpu_texture_read(NULL, 0, 0, bytes, 256, 32));
    REFUSED(im_gpu_texture_make_levels(to));
    REFUSED(im_gpu_texture_resolve(to, from));
    REFUSED(im_gpu_texture_resolve(four, volume));
    REFUSED(im_gpu_texture_resolve(four, foreign));
    REFUSED(im_gpu_texture_resolve(depth, to));

    /* Shaders: cut at each place, with each word of the head changed, of the other kind, and with parts that lead out. */
    static uint8_t shader[65536];
    im_gpu_program_info info = {vs_plain, vs_plain_size, ps_picture, ps_picture_size, PLAIN, 2, sizeof(corner), 0};
    memcpy(shader, vs_plain, vs_plain_size);
    info.vertex_shader = shader;
    for (size_t cut = 0; cut < vs_plain_size; cut += cut < 64 ? 1 : 17) {
        info.vertex_shader_size = cut;
        REFUSED(im_gpu_program_open(t->gpu, &info, &program));
        HOLDS(program == NULL);
    }
    info.vertex_shader_size = vs_plain_size;
    uint32_t parts = (uint32_t)shader[28];
    for (uint32_t word = 0; word < 8 + parts; word++) {
        if (word >= 1 && word <= 4) continue; /* The checksum is held by Windows, after this. */
        for (int k = 0; k < 4; k++) {
            uint8_t was = shader[word * 4 + (uint32_t)k];
            shader[word * 4 + (uint32_t)k] ^= 0x81;
            REFUSED(im_gpu_program_open(t->gpu, &info, &program));
            shader[word * 4 + (uint32_t)k] = was;
        }
    }
    for (uint32_t part = 0; part < parts; part++) { /* The length of each part. */
        uint32_t at;
        memcpy(&at, shader + 32 + part * 4, 4);
        uint8_t was[4];
        memcpy(was, shader + at + 4, 4);
        static const uint32_t lengths[] = { 0xFFFFFFFFu, 0x7FFFFFF8u, 0x00010000u };
        for (int k = 0; k < 3; k++) {
            memcpy(shader + at + 4, &lengths[k], 4);
            REFUSED(im_gpu_program_open(t->gpu, &info, &program));
        }
        memcpy(shader + at + 4, was, 4);
    }
    info.vertex_shader = ps_picture;
    info.vertex_shader_size = ps_picture_size;
    REFUSED(im_gpu_program_open(t->gpu, &info, &program));
    info.vertex_shader = NULL;
    REFUSED(im_gpu_program_open(t->gpu, &info, &program));
    info.vertex_shader = vs_plain;
    info.vertex_shader_size = vs_plain_size;
    static const im_gpu_input wrong[] = { {NULL, 0, IM_GPU_FLOAT2, 0, false}, {"", 0, IM_GPU_FLOAT2, 0, false}, {"POSITION", -1, IM_GPU_FLOAT2, 0, false},
        {"POSITION", 0, (im_gpu_type)0, 0, false}, {"POSITION", 0, (im_gpu_type)6, 0, false}, {"POSITION", 0, IM_GPU_FLOAT2, 12, false}, {"POSITION", 0, IM_GPU_FLOAT2, -4, false},
        {"POSITION", 0, IM_GPU_FLOAT2, 2, false}, {"POSITION", 0, IM_GPU_FLOAT2, 0, true} };
    info.input_count = 1;
    for (size_t i = 0; i < sizeof wrong / sizeof *wrong; i++) {
        info.inputs = &wrong[i];
        REFUSED(im_gpu_program_open(t->gpu, &info, &program));
    }
    info.inputs = NULL;
    REFUSED(im_gpu_program_open(t->gpu, &info, &program));
    info.input_count = info.vertex_stride = 0; /* The shader reads two. */
    REFUSED(im_gpu_program_open(t->gpu, &info, &program));
    info.inputs = PLAIN;
    for (int i = 0; i < 4; i++) {
        static const int counts[] = { -1, 17, 2, 2 }, strides[] = { 16, 16, 2052, 17 };
        info.input_count = counts[i];
        info.vertex_stride = strides[i];
        REFUSED(im_gpu_program_open(t->gpu, &info, &program));
    }

    const im_gpu_draw_info good = quad(t, to, from);
    im_gpu_draw_info draw;
#define REFUSED_WITH(...) do { draw = good; __VA_ARGS__; REFUSED(im_gpu_draw(t->gpu, &draw)); } while (0)
    REFUSED(im_gpu_draw(NULL, &good));
    REFUSED(im_gpu_draw(t->gpu, NULL));
    REFUSED(im_gpu_draw(other.gpu, &good));
    REFUSED_WITH(draw.target.texture = NULL);
    REFUSED_WITH(draw.target.texture = foreign);
    REFUSED_WITH(draw.target.texture = depth);
    REFUSED_WITH(draw.target.slice = 1);
    REFUSED_WITH(draw.target.slice = -1);
    REFUSED_WITH(draw.target.texture = volume; draw.target.slice = 3);
    REFUSED_WITH(draw.target.depth = from);
    REFUSED_WITH(draw.target.depth = small_depth);
    REFUSED_WITH(draw.target.texture = four; draw.target.depth = depth);
    REFUSED_WITH(draw.program = NULL);
    REFUSED_WITH(draw.program = other.plain);
    REFUSED_WITH(draw.vertices = NULL);
    REFUSED_WITH(draw.vertices = t->indices);
    REFUSED_WITH(draw.vertices = other.quad);
    REFUSED_WITH(draw.indices = NULL);
    REFUSED_WITH(draw.indices = t->quad);
    REFUSED_WITH(draw.index_count = 7);
    REFUSED_WITH(draw.index_count = 0);
    REFUSED_WITH(draw.index_count = 0x7fffffff; draw.first_index = 0x7fffffff);
    REFUSED_WITH(draw.first_index = 1);
    REFUSED_WITH(draw.first_index = -1);
    REFUSED_WITH(draw.wide_indices = true);
    REFUSED_WITH(draw.instance_count = -1);
    REFUSED_WITH(draw.program = t->many; draw.instances = t->quad); /* no count */
    REFUSED_WITH(draw.program = t->many; draw.instance_count = 1);
    REFUSED_WITH(draw.program = t->many; draw.instance_count = 6; draw.instances = t->quad);
    REFUSED_WITH(draw.program = t->many; draw.instance_count = 0x7fffffff; draw.instances = t->quad);
    REFUSED_WITH(draw.pixel_constants = t->quad);
    REFUSED_WITH(draw.vertex_constants = other.white);
    REFUSED_WITH(draw.pixel_views[7].texture = to);
    REFUSED_WITH(draw.vertex_views[3].texture = to);
    REFUSED_WITH(draw.pixel_views[0].texture = depth);
    REFUSED_WITH(draw.pixel_views[0].texture = four);
    REFUSED_WITH(draw.pixel_views[0].texture = foreign);
    REFUSED_WITH(draw.pixel_views[0].sampling = (im_gpu_sampling)4);
    REFUSED_WITH(draw.blend = (im_gpu_blend)4);
    REFUSED_WITH(draw.blend = (im_gpu_blend)-1);
    REFUSED_WITH(draw.depth = (im_gpu_depth_use)3);
    REFUSED_WITH(draw.depth = IM_GPU_DEPTH_TEST);
    REFUSED_WITH(draw.viewport = (im_gpu_rect){0, 0, 8, 0});
    REFUSED_WITH(draw.viewport = (im_gpu_rect){0, 0, -1, 4});
    REFUSED_WITH(draw.viewport = (im_gpu_rect){32767, 0, 1, 4});
    REFUSED_WITH(draw.clip = (im_gpu_rect){-2147483647 - 1, 0, 2147483647, 4});
    REFUSED(im_gpu_clear(t->gpu, NULL, NULL));
    REFUSED(im_gpu_clear(t->gpu, &(im_gpu_target){.texture = foreign}, NULL));
    im_gpu_canvas *canvas = (im_gpu_canvas *)(uintptr_t)1;
    im_window closed = {0};
    REFUSED(im_gpu_canvas_open(t->gpu, &closed, &canvas));
    HOLDS(canvas == NULL);
    REFUSED(im_gpu_canvas_resize(NULL));
    REFUSED(im_gpu_canvas_present(NULL, false));
    im_test_gpu_get_stats(&seen, false);
    SAME(seen.calls, 0);

    /* One changed byte of the code: the checksum of Direct3D holds it. */
    info = (im_gpu_program_info){shader, vs_plain_size, ps_picture, ps_picture_size, PLAIN, 2, sizeof(corner), 0};
    shader[vs_plain_size - 5] ^= 1;
    HOLDS(im_gpu_program_open(t->gpu, &info, &program) != IM_GPU_OK && program == NULL);
    shader[vs_plain_size - 5] ^= 1;
    OK(im_gpu_program_open(t->gpu, &info, &program));
    im_gpu_program_close(program);
    draw = good;
    OK(im_gpu_draw(t->gpu, &draw));
    im_gpu_texture *all[] = { to, from, foreign, depth, small_depth, four, volume };
    for (int i = 0; i < 7; i++) im_gpu_texture_close(all[i]);
    close_tools(&other);
}

/* Each call that makes something fails once: nothing stays, and the next one works. */
static void failures(void) {
    static const char *const names[] = {
        "ID3D11Device_CreateBuffer", "ID3D11Device_CreateTexture2D", "ID3D11Device_CreateTexture3D", "ID3D11Device_CreateShaderResourceView",
        "ID3D11Device_CreateRenderTargetView", "ID3D11Device_CreateDepthStencilView", "ID3D11Device_CheckMultisampleQualityLevels", "ID3D11Device_CreateVertexShader",
        "ID3D11Device_CreatePixelShader", "ID3D11Device_CreateInputLayout", "ID3D11Device_CreateBlendState", "ID3D11Device_CreateDepthStencilState",
        "ID3D11Device_CreateRasterizerState", "ID3D11Device_CreateSamplerState", "ID3D11DeviceContext_Map" };
    for (size_t i = 0; i < sizeof names / sizeof *names; i++) {
        im_gpu *gpu = NULL;
        OK(im_gpu_open(&gpu));
        if (!gpu) return;
        im_test_gpu_stats before, after;
        im_test_gpu_get_stats(&before, true);
        im_test_gpu_fail_next(names[i]);
        for (int again = 0; again < 2; again++) { /* The second time on the device that saw the failure. */
            tools t = { .gpu = gpu };
            int failed = 0;
            im_gpu_buffer *indices = NULL;
            im_gpu_texture *pictures[4] = {0};
            uint32_t pixel;
#define COUNT(call, out) do { im_gpu_status s_ = (call); if (s_ == IM_GPU_FAILED) { failed++; HOLDS((out) == NULL); } else SAME(s_, IM_GPU_OK); } while (0)
            static const uint16_t order[] = { 0, 1, 2 };
            COUNT(im_gpu_buffer_open(t.gpu, IM_GPU_INDICES, order, sizeof order, &indices), indices);
            COUNT(im_gpu_program_open(t.gpu, &(im_gpu_program_info){vs_plain, vs_plain_size, ps_picture, ps_picture_size, PLAIN, 2, sizeof(corner), 0}, &t.plain), t.plain);
            COUNT(im_gpu_buffer_open(t.gpu, IM_GPU_VERTICES, NULL, sizeof(corner) * 3, &t.quad), t.quad);
            static const im_gpu_texture_info infos[] = { {.format = IM_GPU_RGBA8, .width = 1, .height = 1}, {.format = IM_GPU_RGBA8, .width = 2, .height = 2, .depth = 3},
                                                         {.format = IM_GPU_RGBA8, .width = 2, .height = 2, .samples = 4}, {.format = IM_GPU_DEPTH, .width = 2, .height = 2, .samples = 4} };
            for (int k = 0; k < 4; k++) COUNT(im_gpu_texture_open(t.gpu, &infos[k], &pictures[k]), pictures[k]);
            if (failed == 0) {
                im_gpu_draw_info draw = { .target = {.texture = pictures[2], .depth = pictures[3]}, .program = t.plain, .vertices = t.quad, .indices = indices, .index_count = 3,
                                          .pixel_views = {{pictures[0], IM_GPU_LINEAR}} };
                COUNT(im_gpu_draw(t.gpu, &draw), (void *)NULL);
                COUNT(im_gpu_texture_read(pictures[0], 0, 0, &pixel, 4, 4), (void *)NULL);
            }
            if (failed != (again ? 0 : 1)) fault(__LINE__, names[i], failed, again);
            im_gpu_buffer_close(indices);
            im_gpu_buffer_close(t.quad);
            for (int k = 0; k < 4; k++) im_gpu_texture_close(pictures[k]);
            im_gpu_program_close(t.plain);
        }
        im_gpu_close(gpu);
        im_test_gpu_get_stats(&after, false);
        if (after.live != before.live || after.device_released != 1) fault(__LINE__, names[i], after.live, before.live);
    }
    im_test_gpu_fail_next(NULL);
}

/* The device goes away. The four results that say so, of dxgi.h. */
static const int32_t GONE[] = { (int32_t)0x887A0005u, (int32_t)0x887A0006u, (int32_t)0x887A0007u, (int32_t)0x887A0020u };
enum { E_FAIL_ = (int32_t)0x80004005u, E_OUTOFMEMORY_ = (int32_t)0x8007000Eu, UNSUPPORTED_ = (int32_t)0x887A0004u, INVALID_ = (int32_t)0x80070057u };

/* Opens, draws, reads and closes one of everything. The first answer that is not IM_GPU_OK ends it, and is returned. */
static im_gpu_status one_of_everything(im_gpu *gpu) {
    static const im_gpu_texture_info infos[] = { {.format = IM_GPU_RGBA8, .width = 1, .height = 1}, {.format = IM_GPU_RGBA8, .width = 2, .height = 2, .depth = 3},
                                                 {.format = IM_GPU_RGBA8, .width = 2, .height = 2, .samples = 4}, {.format = IM_GPU_DEPTH, .width = 2, .height = 2, .samples = 4} };
    static const uint16_t order[] = { 0, 1, 2 };
    im_gpu_buffer *indices = (im_gpu_buffer *)(uintptr_t)1, *vertices = NULL;
    im_gpu_program *program = NULL;
    im_gpu_texture *pictures[4] = {0};
    uint32_t pixel = 0;
    im_gpu_status status = im_gpu_buffer_open(gpu, IM_GPU_INDICES, order, sizeof order, &indices);
    HOLDS(status == IM_GPU_OK ? indices != NULL : indices == NULL);
#define NEXT(call, out) do { if (status == IM_GPU_OK) { status = (call); HOLDS(status == IM_GPU_OK || (out) == NULL); } } while (0)
    NEXT(im_gpu_program_open(gpu, &(im_gpu_program_info){vs_plain, vs_plain_size, ps_picture, ps_picture_size, PLAIN, 2, sizeof(corner), 0}, &program), program);
    NEXT(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, NULL, sizeof(corner) * 3, &vertices), vertices);
    for (int k = 0; k < 4; k++) NEXT(im_gpu_texture_open(gpu, &infos[k], &pictures[k]), pictures[k]);
    im_gpu_draw_info draw = { .target = {.texture = pictures[2], .depth = pictures[3]}, .program = program, .vertices = vertices, .indices = indices, .index_count = 3,
                              .pixel_views = {{pictures[0], IM_GPU_LINEAR}} };
    NEXT(im_gpu_draw(gpu, &draw), (void *)NULL);
    NEXT(im_gpu_texture_read(pictures[0], 0, 0, &pixel, 4, 4), (void *)NULL);
    im_gpu_buffer_close(indices);
    im_gpu_buffer_close(vertices);
    for (int k = 0; k < 4; k++) im_gpu_texture_close(pictures[k]);
    im_gpu_program_close(program);
    return status;
}

/* Which results are a loss, and which are not. */
static void losses_and_refusals(void) {
    static const struct { int32_t result, reason; im_gpu_status want; } table[] = {
        { GONE[0], 0, IM_GPU_LOST }, { GONE[1], 0, IM_GPU_LOST }, { GONE[2], 0, IM_GPU_LOST }, { GONE[3], 0, IM_GPU_LOST },
        { E_FAIL_, GONE[0], IM_GPU_LOST }, { E_OUTOFMEMORY_, GONE[1], IM_GPU_LOST }, { UNSUPPORTED_, GONE[2], IM_GPU_LOST }, { INVALID_, GONE[3], IM_GPU_LOST },
        { E_FAIL_, 0, IM_GPU_FAILED }, { E_OUTOFMEMORY_, 0, IM_GPU_FAILED }, { UNSUPPORTED_, 0, IM_GPU_UNSUPPORTED }, { INVALID_, 0, IM_GPU_INVALID } };
    im_gpu *gpu = NULL;
    OK(im_gpu_open(&gpu));
    if (!gpu) return;
    for (size_t i = 0; i < sizeof table / sizeof *table; i++) {
        im_gpu_buffer *buffer = (im_gpu_buffer *)(uintptr_t)1;
        im_test_gpu_answer_next("ID3D11Device_CreateBuffer", table[i].result, table[i].reason);
        SAME(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, NULL, 16, &buffer), table[i].want);
        HOLDS(buffer == NULL);
        if (table[i].want == IM_GPU_LOST) {
            SAME(one_of_everything(gpu), IM_GPU_LOST);
            OK(im_gpu_recreate(gpu));
        }
        OK(one_of_everything(gpu)); /* A refusal alone changes nothing. */
    }
    /* A buffer is read through a copy of its own, and either step of that can be told. */
    static const char *const steps[] = { "ID3D11Device_CreateBuffer", "ID3D11DeviceContext_Map" };
    im_test_gpu_stats seen;
    im_test_gpu_get_stats(&seen, true);
    for (int i = 0; i < 4; i++) {
        im_gpu_buffer *buffer = NULL;
        uint32_t bytes[4] = { 7, 7, 7, 7 };
        OK(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, NULL, 16, &buffer));
        im_test_gpu_answer_next(steps[i % 2], i < 2 ? GONE[0] : E_FAIL_, i < 2 ? 0 : GONE[1]);
        SAME(im_gpu_buffer_read(buffer, 0, bytes, sizeof bytes), IM_GPU_LOST);
        SAME(bytes[0], 7);
        im_gpu_buffer_close(buffer);
        im_test_gpu_get_stats(&seen, false);
        SAME(seen.after_loss, 0);
        OK(im_gpu_recreate(gpu));
    }
    /* What a test asks for comes in its order, also when more is asked for in between. */
    static const im_gpu_status order[] = { IM_GPU_FAILED, IM_GPU_UNSUPPORTED, IM_GPU_INVALID };
    im_test_gpu_answer_next(steps[0], E_FAIL_, 0);
    im_test_gpu_answer_next(steps[0], UNSUPPORTED_, 0);
    for (int i = 0; i < 3; i++) {
        im_gpu_buffer *buffer = NULL;
        SAME(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, NULL, 16, &buffer), order[i]);
        if (i == 0) im_test_gpu_answer_next(steps[0], INVALID_, 0);
    }
    im_gpu_close(gpu);
}

/* The device goes at each call that can be told of it: the call that made it says so, and nothing but Release follows. */
static void a_loss_at_every_call(void) {
    static const char *const names[] = {
        "ID3D11Device_CreateBuffer", "ID3D11Device_CreateTexture2D", "ID3D11Device_CreateTexture3D", "ID3D11Device_CreateShaderResourceView",
        "ID3D11Device_CreateRenderTargetView", "ID3D11Device_CreateDepthStencilView", "ID3D11Device_CheckMultisampleQualityLevels", "ID3D11Device_CreateVertexShader",
        "ID3D11Device_CreatePixelShader", "ID3D11Device_CreateInputLayout", "ID3D11Device_CreateBlendState", "ID3D11Device_CreateDepthStencilState",
        "ID3D11Device_CreateRasterizerState", "ID3D11Device_CreateSamplerState", "ID3D11DeviceContext_Map" };
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    im_gpu *gpu = NULL;
    OK(im_gpu_open(&gpu));
    if (!gpu) return;
    int losses = 0;
    for (int by_reason = 0; by_reason < 2; by_reason++) {
        for (size_t i = 0; i < sizeof names / sizeof *names; i++, losses++) {
            im_test_gpu_answer_next(names[i], by_reason ? E_FAIL_ : GONE[i % 4], by_reason ? GONE[i % 4] : 0);
            im_gpu_status status = one_of_everything(gpu);
            if (status != IM_GPU_LOST) fault(__LINE__, names[i], status, by_reason);
            im_test_gpu_get_stats(&after, false);
            if (after.after_loss) fault(__LINE__, names[i], after.after_loss, by_reason);
            OK(im_gpu_recreate(gpu)); /* Nothing is drawn before the next loss, because a device makes the states of its draws once. */
        }
    }
    for (; losses < 100 && !g_faults; losses++) {
        im_test_gpu_answer_next("ID3D11Device_CreateBuffer", GONE[losses % 4], 0);
        SAME(one_of_everything(gpu), IM_GPU_LOST);
        OK(im_gpu_recreate(gpu));
    }
    im_test_gpu_get_stats(&after, false);
    SAME(after.device_acquired, 101);
    SAME(after.device_released, 100);
    SAME(after.context_acquired, 101);
    SAME(after.context_released, 100);
    SAME(after.factory_acquired, 101);
    SAME(after.factory_released, 100);
    im_test_gpu_answer_next("ID3D11Device_CreateBuffer", GONE[0], 0);
    SAME(one_of_everything(gpu), IM_GPU_LOST);
    im_gpu_close(gpu); /* Without a new device. */
    im_test_gpu_get_stats(&after, false);
    SAME(after.device_released, 101);
    SAME(after.after_loss, 0);
    SAME(after.live, before.live);
}

/* Loses the device of t by a call that makes something. */
static void lose(im_gpu *gpu) {
    im_gpu_buffer *none = NULL;
    im_test_gpu_answer_next("ID3D11Device_CreateBuffer", GONE[0], 0);
    SAME(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, NULL, 16, &none), IM_GPU_LOST);
}

/* Everything that was made answers the same after a loss, wrong arguments are still wrong, and the same picture comes back. */
static void nothing_is_asked_of_a_lost_device(void) {
    for (int order = 0; order < 2; order++) {
        tools t = {0};
        if (!open_tools(&t)) return;
        im_gpu_texture *from = texture(&t, IM_GPU_RGBA8, 1, 1), *to = texture(&t, IM_GPU_RGBA8, 4, 4), *four = NULL, *flat = NULL, *none = NULL;
        OK(im_gpu_texture_open(t.gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 4, .height = 4, .samples = 4}, &four));
        OK(im_gpu_texture_open(t.gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 4, .height = 4, .levels = true}, &flat));
        const uint32_t color = rgba(10, 200, 30, 255);
        uint32_t want[16], got[16];
        for (int i = 0; i < 16; i++) want[i] = color;
        im_gpu_draw_info draw = quad(&t, to, from);
        OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
        OK(im_gpu_draw(t.gpu, &draw)); /* What it bound stays bound when the device goes. */
        PIXELS(to, 0, 4, 4, want, 0);
        im_test_gpu_stats seen;
        im_test_gpu_get_stats(&seen, true);
        lose(t.gpu);
        im_test_gpu_get_stats(&seen, true);

        const im_gpu_texture_info small = { .format = IM_GPU_RGBA8, .width = 1, .height = 1 };
        const im_gpu_program_info plain = { vs_plain, vs_plain_size, ps_picture, ps_picture_size, PLAIN, 2, sizeof(corner), 0 };
        im_gpu_buffer *buffer = (im_gpu_buffer *)(uintptr_t)1;
        im_gpu_program *program = (im_gpu_program *)(uintptr_t)1;
        float white[4] = { 1, 1, 1, 1 };
#define GONE_NOW(call) SAME(call, IM_GPU_LOST)
        GONE_NOW(im_gpu_buffer_open(t.gpu, IM_GPU_VERTICES, NULL, 16, &buffer));
        GONE_NOW(im_gpu_buffer_write(t.white, 0, white, sizeof white));
        GONE_NOW(im_gpu_buffer_read(t.white, 0, white, sizeof white));
        GONE_NOW(im_gpu_texture_open(t.gpu, &small, &none));
        GONE_NOW(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
        GONE_NOW(im_gpu_texture_read(to, 0, 0, got, sizeof got, 16));
        GONE_NOW(im_gpu_texture_make_levels(flat));
        GONE_NOW(im_gpu_texture_resolve(four, flat));
        GONE_NOW(im_gpu_program_open(t.gpu, &plain, &program));
        GONE_NOW(im_gpu_clear(t.gpu, &draw.target, white));
        GONE_NOW(im_gpu_draw(t.gpu, &draw));
        HOLDS(buffer == NULL && program == NULL && none == NULL);
        SAME(im_gpu_buffer_open(t.gpu, IM_GPU_VERTICES, NULL, 0, &buffer), IM_GPU_INVALID);
        SAME(im_gpu_buffer_write(t.white, 4, white, sizeof white), IM_GPU_INVALID);
        SAME(im_gpu_buffer_read(t.white, 4, white, sizeof white), IM_GPU_INVALID);
        SAME(im_gpu_texture_open(t.gpu, &(im_gpu_texture_info){.format = IM_GPU_RGBA8}, &none), IM_GPU_INVALID);
        SAME(im_gpu_texture_write(from, 1, 0, &color, 4, 4), IM_GPU_INVALID);
        SAME(im_gpu_texture_read(to, 0, 0, got, 8, 16), IM_GPU_INVALID);
        SAME(im_gpu_texture_make_levels(to), IM_GPU_INVALID);
        SAME(im_gpu_texture_resolve(flat, four), IM_GPU_INVALID);
        SAME(im_gpu_program_open(t.gpu, &(im_gpu_program_info){0}, &program), IM_GPU_INVALID);
        SAME(im_gpu_clear(t.gpu, &(im_gpu_target){0}, white), IM_GPU_INVALID);
        draw.index_count = 7;
        SAME(im_gpu_draw(t.gpu, &draw), IM_GPU_INVALID);
        SAME(im_gpu_recreate(t.gpu), IM_GPU_INVALID); /* All of it is still open. */
        im_test_gpu_get_stats(&seen, false);
        SAME(seen.calls, 0);

        im_gpu *gpu = t.gpu;
        im_gpu_texture *all[] = { from, to, four, flat };
        for (int i = 0; i < 4; i++) im_gpu_texture_close(all[order ? 3 - i : i]);
        t.gpu = NULL;
        close_tools(&t);
        im_test_gpu_get_stats(&seen, false);
        SAME(seen.after_loss, 0);

        /* Each step of the opening that fails says what im_gpu_open would, and the next one can still work. */
        static const struct { im_test_gpu_fault fault; im_gpu_status want; } steps[] = {
            { IM_GPU_FAULT_LOAD_DXGI, IM_GPU_NO_DLL }, { IM_GPU_FAULT_EXPORT_DXGI, IM_GPU_NO_EXPORT }, { IM_GPU_FAULT_LOAD_D3D11, IM_GPU_NO_DLL },
            { IM_GPU_FAULT_EXPORT_D3D11, IM_GPU_NO_EXPORT }, { IM_GPU_FAULT_FEATURE_LEVEL, IM_GPU_NO_FEATURE_LEVEL }, { IM_GPU_FAULT_FACTORY, IM_GPU_NO_FEATURE_LEVEL } };
        for (int i = 0; i < 6; i++) {
            im_test_gpu_reset_loader_cache();
            im_test_gpu_set_open_fault(steps[i].fault);
            SAME(im_gpu_recreate(gpu), steps[i].want);
            HOLDS(!im_test_gpu_has_live_objects(gpu, NULL));
            GONE_NOW(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, NULL, 16, &buffer));
        }
        im_test_gpu_reset_loader_cache();
        im_test_gpu_get_stats(&seen, false);
        SAME(seen.device_acquired, 1); /* The one of the step at the factory. */
        SAME(seen.device_released, 2);
        SAME(seen.context_released, 2);
        SAME(seen.factory_released, 1);
        if (order) { /* The program goes on without a graphics card. */
            im_gpu_close(gpu);
            im_test_gpu_get_stats(&seen, false);
            SAME(seen.device_released, 2);
            continue;
        }
        OK(im_gpu_recreate(gpu));
        OK(im_gpu_recreate(gpu)); /* Not lost: nothing happens. */
        im_test_gpu_get_stats(&seen, false);
        SAME(seen.device_acquired, 2);
        im_gpu_close(gpu);
        im_test_gpu_get_stats(&seen, false);
        SAME(seen.device_released, 3);
        /* An im_gpu that lost its device draws what a new one draws. */
        gpu = NULL;
        OK(im_gpu_open(&gpu));
        if (!gpu) return;
        lose(gpu);
        OK(im_gpu_recreate(gpu));
        t = (tools){ .gpu = gpu };
        if (!open_tools(&t)) return;
        from = texture(&t, IM_GPU_RGBA8, 1, 1);
        to = texture(&t, IM_GPU_RGBA8, 4, 4);
        draw = quad(&t, to, from);
        OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
        OK(im_gpu_draw(t.gpu, &draw));
        PIXELS(to, 0, 4, 4, want, 0);
        im_gpu_texture_close(from);
        im_gpu_texture_close(to);
        close_tools(&t);
    }
}

static uint64_t private_bytes(void) {
    struct { uint32_t size, faults; size_t numbers[9]; } counters = { .size = sizeof counters };
    static int (*read)(void *, void *, uint32_t);
    if (!read) read = (int (*)(void *, void *, uint32_t))(void *)GetProcAddress(LoadLibraryW(L"kernel32.dll"), "K32GetProcessMemoryInfo");
    return read && read((void *)(intptr_t)-1, &counters, sizeof counters) ? counters.numbers[8] : 0;
}

/* 4,500 rounds of making, drawing and closing, in both orders. The driver of a card keeps what it was given for the next
   time, which goes on growing for the first 3,000 (26 MB on the card that was measured over 12,000), and then goes up and down
   by 1 MB with the work that waits: the least of the last 800 rounds may not be 1 MB above the least of 2,500 to 3,300.
   The driver of GitHub's machine was not done growing by then once (1,124 KB). So what is above it is asked twice more, each
   time against 1,200 rounds before: what a driver keeps comes to rest, and what a round loses is lost in every one. */
static void closing_in_any_order(void) {
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    uint64_t early = UINT64_MAX, late = UINT64_MAX;
    tools t = {0};
    if (!open_tools(&t)) return;
    for (int i = 0, end = 4500; i < end; i++) {
        im_gpu_texture *from = texture(&t, IM_GPU_RGBA8, 64, 64), *to = texture(&t, IM_GPU_RGBA8, 64, 64);
        im_gpu_draw_info draw = quad(&t, to, from);
        OK(im_gpu_draw(t.gpu, &draw));
        im_gpu_texture_close(i % 2 ? from : to);
        im_gpu_texture_close(i % 2 ? to : from);
        if (i % 16 == 0) {
            uint32_t pixel;
            im_gpu_texture *last = texture(&t, IM_GPU_RGBA8, 1, 1);
            OK(im_gpu_texture_read(last, 0, 0, &pixel, 4, 4)); /* The card catches up. */
            im_gpu_texture_close(last);
            uint64_t now = private_bytes();
            HOLDS(now > 0);
            if (i >= 2500 && i < 3300 && now < early) early = now;
            if (i >= end - 800 && now < late) late = now;
        }
        if (i == end - 1 && end < 6900 && late >= early + 1024 * 1024) {
            early = late;
            late = UINT64_MAX;
            end += 1200;
        }
    }
    if (late >= early + 1024 * 1024) fault(__LINE__, "KB kept", (int64_t)((late - early) / 1024), 1024);
    close_tools(&t);
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    SAME(after.device_released, after.device_acquired);
}

/* 1,000 rounds in which the program is done with the im_gpu before anything that it made: the last one takes the device along.
   A card takes a quarter of a second to open, so there it is 50: the counting is the same code. */
static void closing_the_device_first(bool card) {
    const int rounds = card ? 50 : 1000;
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    for (int i = 0; i < rounds && !g_faults; i++) {
        tools t = {0};
        if (!open_tools(&t)) return;
        im_gpu_texture *from = texture(&t, IM_GPU_RGBA8, 4, 4), *to = texture(&t, IM_GPU_RGBA8, 4, 4);
        im_gpu_draw_info draw = quad(&t, to, from);
        OK(im_gpu_draw(t.gpu, &draw));
        im_gpu_close(t.gpu);
        t.gpu = NULL;
        uint32_t want[16];
        for (int k = 0; k < 16; k++) want[k] = rgba(i, i >> 8, k, 255);
        OK(im_gpu_texture_write(from, 0, 0, want, sizeof want, 16)); /* All of it still works, because each holds the device. */
        PIXELS(from, 0, 4, 4, want, 0);
        im_test_gpu_get_stats(&after, false);
        SAME(after.device_released, (uint32_t)i);
        im_gpu_texture_close(i % 2 ? from : to);
        im_gpu_texture_close(i % 2 ? to : from);
        close_tools(&t);
    }
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    SAME(after.device_released, (uint32_t)rounds);
    SAME(after.device_acquired, after.device_released);
    SAME(after.context_acquired, after.context_released);
    SAME(after.factory_acquired, after.factory_released);
}

/* Two threads, each with a device of its own and another colour. */
static int g_wrong[2];

static void paint(void *context) {
    int which = (int)(intptr_t)context;
    tools t = {0};
    if (!open_tools(&t)) {
        g_wrong[which] = -1;
        return;
    }
    im_gpu_texture *from = texture(&t, IM_GPU_RGBA8, 1, 1), *to = texture(&t, IM_GPU_RGBA8, 16, 16);
    for (int i = 0; i < 200; i++) {
        uint32_t color = rgba(which ? 255 : 0, i, 77, 255), got[256] = {0};
        OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
        im_gpu_draw_info draw = quad(&t, to, from);
        OK(im_gpu_draw(t.gpu, &draw));
        OK(im_gpu_texture_read(to, 0, 0, got, sizeof got, 64));
        for (int k = 0; k < 256; k++) g_wrong[which] += got[k] != color;
    }
    im_gpu_texture_close(from);
    im_gpu_texture_close(to);
    close_tools(&t);
}

/* One thread loses its device again and again while the other draws, and then the other its own. Between the loss and the new
   device it waits for a picture that the other began and read back in that time. */
static _Atomic int g_losses, g_drawn, g_over;

static void loses(void *context) {
    (void)context;
    im_gpu *gpu = NULL;
    OK(im_gpu_open(&gpu));
    for (int i = 0; i < 20 && gpu && !g_faults; i++) {
        lose(gpu);
        g_losses = i + 1;
        while (g_drawn <= i && !g_faults) im_thread_sleep_ms(1);
        OK(im_gpu_recreate(gpu));
        OK(one_of_everything(gpu));
    }
    im_gpu_close(gpu);
    g_over = 1;
}

static void loses_beside_a_thread_that_draws(void) {
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    tools t = {0};
    if (!open_tools(&t)) return;
    im_gpu_texture *from = texture(&t, IM_GPU_RGBA8, 1, 1), *to = texture(&t, IM_GPU_RGBA8, 4, 4);
    im_thread *thread = NULL;
    SAME(im_thread_start(&thread, loses, NULL), 0);
    for (int rounds = 0; !g_over; rounds++) {
        int lost = g_losses;
        uint32_t color = rgba(rounds, rounds >> 8, 77, 255), want[16];
        for (int i = 0; i < 16; i++) want[i] = color;
        OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
        im_gpu_draw_info draw = quad(&t, to, from);
        OK(im_gpu_draw(t.gpu, &draw));
        PIXELS(to, 0, 4, 4, want, 0);
        g_drawn = lost;
    }
    SAME(im_thread_join(&thread), 0);
    SAME(g_losses, 20);
    SAME(g_drawn, 20);
    lose(t.gpu);
    im_gpu_texture_close(from);
    im_gpu_texture_close(to);
    im_gpu *gpu = t.gpu;
    t.gpu = NULL;
    close_tools(&t);
    OK(im_gpu_recreate(gpu));
    OK(one_of_everything(gpu));
    im_gpu_close(gpu);
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    SAME(after.after_loss, 0);
    SAME(after.device_acquired, after.device_released);
}

static void two_threads(void) {
    im_thread *threads[2] = {0};
    for (int i = 0; i < 2; i++) SAME(im_thread_start(&threads[i], paint, (void *)(intptr_t)i), 0);
    for (int i = 0; i < 2; i++) SAME(im_thread_join(&threads[i]), 0);
    SAME(g_wrong[0], 0);
    SAME(g_wrong[1], 0);
}

/* A window. */

static void *g_user32;
#define USER(name) GetProcAddress(g_user32, name)

static void turn_messages(void) {
    struct { void *window; uint32_t message; uintptr_t w; intptr_t l; uint32_t time; int32_t x, y; uint32_t more; } message;
    int (*peek)(void *, void *, uint32_t, uint32_t, uint32_t) = (int (*)(void *, void *, uint32_t, uint32_t, uint32_t))(void *)USER("PeekMessageW");
    intptr_t (*dispatch)(const void *) = (intptr_t (*)(const void *))(void *)USER("DispatchMessageW");
    while (peek(&message, NULL, 0, 0, 1)) dispatch(&message);
}

static void nothing(im_window *window, im_canvas *canvas) { (void)window; (void)canvas; }

static void canvas_is(int line, im_gpu_canvas *canvas, uint32_t want) {
    static uint32_t got[2000 * 1200];
    int width = 0, height = 0;
    im_gpu_canvas_size(canvas, &width, &height);
    im_gpu_status status = im_gpu_canvas_read(canvas, got, sizeof got, (size_t)width * 4u);
    if (status != IM_GPU_OK) {
        fault(line, "canvas read", status, 0);
        return;
    }
    for (int i = 0; i < width * height; i++) {
        if (got[i] == want) continue;
        fault(line, "canvas is, should be", got[i], want);
        return;
    }
}

static void window_cases(const tools *t) {
    g_user32 = LoadLibraryW(L"user32.dll");
    int (*place)(void *, void *, int, int, int, int, uint32_t) = (int (*)(void *, void *, int, int, int, int, uint32_t))(void *)USER("SetWindowPos");
    int (*show)(void *, int) = (int (*)(void *, int))(void *)USER("ShowWindow");
    int (*area)(void *, int32_t *) = (int (*)(void *, int32_t *))(void *)USER("GetClientRect");
    im_window window = { .title = L"Drawn by the card", .width = 300, .height = 200, .paint = nothing };
    HOLDS(im_window_open(&window, false));
    void *native = im_window_native(&window);
    HOLDS(native != NULL);
    if (!native) return;
    turn_messages();
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    for (int again = 0; again < 2; again++) { /* A second canvas after the first is closed. */
        im_gpu_canvas *canvas = NULL;
        OK(im_gpu_canvas_open(t->gpu, &window, &canvas));
        if (!canvas) return;
        int width = 0, height = 0;
        int32_t rect[4];
        im_gpu_canvas_size(canvas, &width, &height);
        area(native, rect);
        SAME(width, rect[2]);
        SAME(height, rect[3]);
        static const float orange[] = { 1, 128 / 255.0f, 0, 1 };
        im_gpu_target target = { .canvas = canvas };
        OK(im_gpu_canvas_resize(canvas));
        OK(im_gpu_clear(t->gpu, &target, orange));
        canvas_is(__LINE__, canvas, 0xFFFF8000u);
        im_gpu_status shown = im_gpu_canvas_present(canvas, true);
        HOLDS(shown == IM_GPU_OK || shown == IM_GPU_HIDDEN);
        im_print(shown == IM_GPU_OK ? "shown\n" : "nobody sees this desktop\n");
        /* The same quad as in a texture. */
        const uint32_t color = 0xFF3264C8u;
        im_gpu_texture *from = texture(t, IM_GPU_BGRA8, 1, 1);
        OK(im_gpu_texture_write(from, 0, 0, &color, 4, 4));
        im_gpu_draw_info draw = quad(t, NULL, from);
        draw.target = target;
        OK(im_gpu_draw(t->gpu, &draw));
        canvas_is(__LINE__, canvas, color);
        draw.target.texture = from;
        SAME(im_gpu_draw(t->gpu, &draw), IM_GPU_INVALID);
        im_gpu_texture_close(from);

        /* Minimized, it keeps its size and draws nothing; restored, it draws again. */
        show(native, 6);
        turn_messages();
        SAME(im_gpu_canvas_resize(canvas), IM_GPU_HIDDEN);
        SAME(im_gpu_canvas_present(canvas, false), IM_GPU_HIDDEN);
        show(native, 9);
        turn_messages();
        OK(im_gpu_canvas_resize(canvas));
        OK(im_gpu_clear(t->gpu, &target, orange));
        canvas_is(__LINE__, canvas, 0xFFFF8000u);

        /* Wider than any texture: the canvas stays as it is, and is not made smaller than the window. */
        im_gpu_canvas_size(canvas, &width, &height);
        place(native, NULL, 0, 0, 17000, 300, 0x416);
        area(native, rect);
        HOLDS(rect[2] > 16384);
        SAME(im_gpu_canvas_resize(canvas), IM_GPU_UNSUPPORTED);
        OK(im_gpu_clear(t->gpu, &target, orange));
        canvas_is(__LINE__, canvas, 0xFFFF8000u);

        /* A refusal in the middle of a change leaves the old picture, and the next try works. */
        static const char *const calls[] = { "IDXGISwapChain1_ResizeBuffers", "IDXGISwapChain1_GetBuffer", "ID3D11Device_CreateRenderTargetView" };
        for (int i = 0; i < 3; i++) {
            place(native, NULL, 0, 0, 400 + i * 10, 300, 0x16);
            im_test_gpu_fail_next(calls[i]);
            SAME(im_gpu_canvas_resize(canvas), IM_GPU_FAILED);
            int kept_width = 0, kept_height = 0;
            im_gpu_canvas_size(canvas, &kept_width, &kept_height);
            SAME(kept_width, width);
            SAME(kept_height, height);
            OK(im_gpu_clear(t->gpu, &target, orange));
            canvas_is(__LINE__, canvas, 0xFFFF8000u);
            OK(im_gpu_canvas_resize(canvas));
            area(native, rect);
            im_gpu_canvas_size(canvas, &width, &height);
            SAME(width, rect[2]);
            OK(im_gpu_clear(t->gpu, &target, orange));
            canvas_is(__LINE__, canvas, 0xFFFF8000u);
        }
        im_test_gpu_fail_next("IDXGISwapChain1_Present");
        SAME(im_gpu_canvas_present(canvas, false), IM_GPU_FAILED);

        im_test_gpu_stats now, first;
        uint64_t start = UINT64_MAX, end = UINT64_MAX;
        im_test_gpu_get_stats(&first, false);
        /* After the first 100, in which the pictures of each size are made, the least of 100 changes is held against the least
           of 100 that come at least 1,000 later: a single look goes up and down by 1 MB with what the driver has under way. */
        for (int i = 0; i < 1300; i++) {
            uint64_t bytes = private_bytes();
            HOLDS(bytes > 0);
            if (i >= 100 && i < 200 && bytes < start) start = bytes;
            if (i >= 1200 && bytes < end) end = bytes;
            place(native, NULL, 0, 0, 300 + i % 40 * 5, 250 + i % 30 * 4, 0x16);
            if (i % 50 == 0) turn_messages();
            OK(im_gpu_canvas_resize(canvas));
            area(native, rect);
            im_gpu_canvas_size(canvas, &width, &height);
            SAME(width, rect[2]);
            SAME(height, rect[3]);
            OK(im_gpu_clear(t->gpu, &target, orange));
            canvas_is(__LINE__, canvas, 0xFFFF8000u);
            shown = im_gpu_canvas_present(canvas, false);
            HOLDS(shown == IM_GPU_OK || shown == IM_GPU_HIDDEN);
        }
        im_test_gpu_get_stats(&now, false);
        SAME(now.live, first.live);
        if (end >= start + 1024 * 1024) fault(__LINE__, "KB kept", (int64_t)((end - start) / 1024), 1024);
        im_gpu_canvas_close(canvas);
    }
    static const char *const calls[] = { "IDXGIFactory2_CreateSwapChainForHwnd", "IDXGIFactory2_MakeWindowAssociation", "IDXGISwapChain1_GetBuffer", "ID3D11Device_CreateRenderTargetView" };
    for (int i = 0; i < 4; i++) {
        im_gpu_canvas *canvas = NULL;
        im_test_gpu_fail_next(calls[i]);
        SAME(im_gpu_canvas_open(t->gpu, &window, &canvas), IM_GPU_FAILED);
        HOLDS(canvas == NULL);
        OK(im_gpu_canvas_open(t->gpu, &window, &canvas));
        im_gpu_canvas_close(canvas);
    }
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    im_window_close(&window);
    turn_messages();
}

/* The device goes at each call of a canvas. The window takes another one afterwards, with the right pixels. */
static void window_losses(void) {
    g_user32 = LoadLibraryW(L"user32.dll");
    int (*place)(void *, void *, int, int, int, int, uint32_t) = (int (*)(void *, void *, int, int, int, int, uint32_t))(void *)USER("SetWindowPos");
    im_window window = { .title = L"Drawn by the card", .width = 300, .height = 200, .paint = nothing };
    HOLDS(im_window_open(&window, false));
    void *native = im_window_native(&window);
    im_gpu *gpu = NULL;
    OK(im_gpu_open(&gpu));
    if (!native || !gpu) return;
    turn_messages();
    static const struct { const char *name; int when; bool again; } cases[] = { /* 0 at the opening, 1 at a change of size, 2 at the showing. */
        { "IDXGIFactory2_CreateSwapChainForHwnd", 0, false }, { "IDXGIFactory2_MakeWindowAssociation", 0, false }, { "IDXGISwapChain1_GetBuffer", 0, false },
        { "ID3D11Device_CreateRenderTargetView", 0, false }, { "IDXGISwapChain1_ResizeBuffers", 1, false }, { "IDXGISwapChain1_GetBuffer", 1, false },
        { "ID3D11Device_CreateRenderTargetView", 1, false }, { "IDXGISwapChain1_ResizeBuffers", 1, true }, { "IDXGISwapChain1_GetBuffer", 1, true },
        { "ID3D11Device_CreateRenderTargetView", 1, true }, { "IDXGISwapChain1_Present", 2, false } };
    static const float orange[] = { 1, 128 / 255.0f, 0, 1 };
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    for (int by_reason = 0; by_reason < 2; by_reason++) {
        for (int i = 0; i < 11; i++) {
            im_gpu_canvas *canvas = NULL;
            if (cases[i].when > 0) {
                OK(im_gpu_canvas_open(gpu, &window, &canvas));
                if (!canvas) return;
                OK(im_gpu_clear(gpu, &(im_gpu_target){.canvas = canvas}, orange));
            }
            if (cases[i].again) im_test_gpu_fail_next(cases[i].name); /* A refusal first, and the loss on the way back. */
            im_test_gpu_answer_next(cases[i].name, by_reason ? E_FAIL_ : GONE[i % 4], by_reason ? GONE[i % 4] : 0);
            im_gpu_status status;
            if (cases[i].when == 0) {
                canvas = (im_gpu_canvas *)(uintptr_t)1;
                status = im_gpu_canvas_open(gpu, &window, &canvas);
                HOLDS(canvas == NULL);
            } else if (cases[i].when == 1) {
                place(native, NULL, 0, 0, 400 + i * 10 + by_reason * 5, 300, 0x16);
                status = im_gpu_canvas_resize(canvas);
            } else {
                status = im_gpu_canvas_present(canvas, false);
            }
            if (status != IM_GPU_LOST) fault(__LINE__, cases[i].name, status, i);
            im_test_gpu_get_stats(&after, false);
            if (after.after_loss) fault(__LINE__, cases[i].name, after.after_loss, i);
            if (canvas) {
                static uint32_t got[2000 * 1200];
                uint32_t calls = after.calls;
                im_gpu_canvas *second = NULL;
                GONE_NOW(im_gpu_canvas_resize(canvas));
                GONE_NOW(im_gpu_canvas_present(canvas, false));
                GONE_NOW(im_gpu_canvas_read(canvas, got, sizeof got, 2000 * 4));
                GONE_NOW(im_gpu_clear(gpu, &(im_gpu_target){.canvas = canvas}, orange));
                GONE_NOW(im_gpu_canvas_open(gpu, &window, &second));
                SAME(im_gpu_canvas_read(canvas, got, 4, 2000 * 4), IM_GPU_INVALID);
                SAME(im_gpu_canvas_open(gpu, NULL, &second), IM_GPU_INVALID);
                im_test_gpu_get_stats(&after, false);
                SAME(after.calls, calls);
                SAME(im_gpu_recreate(gpu), IM_GPU_INVALID);
                im_gpu_canvas_close(canvas);
            }
            im_test_gpu_get_stats(&after, false);
            SAME(after.after_loss, 0);
            OK(im_gpu_recreate(gpu));
            canvas = NULL;
            OK(im_gpu_canvas_open(gpu, &window, &canvas));
            if (!canvas) return;
            OK(im_gpu_clear(gpu, &(im_gpu_target){.canvas = canvas}, orange));
            canvas_is(__LINE__, canvas, 0xFFFF8000u);
            status = im_gpu_canvas_present(canvas, false);
            HOLDS(status == IM_GPU_OK || status == IM_GPU_HIDDEN);
            im_gpu_canvas_close(canvas);
        }
    }
    im_gpu_close(gpu);
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    im_window_close(&window);
    turn_messages();
}

/* Everything but the call that was asked for, on the im_gpu of canvas. */
static void others_work(im_gpu *gpu, im_gpu_canvas *canvas) {
    static const float orange[] = { 1, 128 / 255.0f, 0, 1 };
    im_gpu_buffer *buffer = NULL;
    uint32_t bytes[4] = { 1, 2, 3, 4 };
    OK(im_gpu_buffer_open(gpu, IM_GPU_VERTICES, bytes, sizeof bytes, &buffer));
    OK(im_gpu_buffer_read(buffer, 0, bytes, sizeof bytes));
    im_gpu_buffer_close(buffer);
    OK(im_gpu_canvas_resize(canvas)); /* The same size: Windows is not asked. */
    OK(im_gpu_clear(gpu, &(im_gpu_target){.canvas = canvas}, orange));
    canvas_is(__LINE__, canvas, 0xFFFF8000u);
}

/* The other thread has the im_gpu and the canvas of the first window. Both ask before either reaches its call. */
static struct { im_gpu *gpu; im_gpu_canvas *canvas; _Atomic int step; } g_apart;

static void shows_and_loses(void *context) {
    (void)context;
    im_test_gpu_remove_device(g_apart.gpu, IM_GPU_REMOVED_AT_PRESENT);
    g_apart.step = 1;
    while (g_apart.step < 2 && !g_faults) im_thread_sleep_ms(1);
    others_work(g_apart.gpu, g_apart.canvas);
    SAME(im_gpu_canvas_present(g_apart.canvas, false), IM_GPU_LOST);
    g_apart.step = 3;
}

/* The device of one of two is taken away at each moment, and the other never hears of it (D09 T03 §8). */
static void removals(void) {
    g_user32 = LoadLibraryW(L"user32.dll");
    int (*place)(void *, void *, int, int, int, int, uint32_t) = (int (*)(void *, void *, int, int, int, int, uint32_t))(void *)USER("SetWindowPos");
    int (*show)(void *, int) = (int (*)(void *, int))(void *)USER("ShowWindow");
    im_window windows[2] = { { .title = L"One", .width = 300, .height = 200, .paint = nothing }, { .title = L"Two", .width = 300, .height = 200, .paint = nothing } };
    im_gpu *gpu[2] = {0};
    im_gpu_canvas *canvas[2] = {0};
    im_test_gpu_stats before, after;
    im_test_gpu_get_stats(&before, true);
    for (int i = 0; i < 2; i++) {
        HOLDS(im_window_open(&windows[i], false));
        OK(im_gpu_open(&gpu[i]));
        OK(im_gpu_canvas_open(gpu[i], &windows[i], &canvas[i]));
        if (!canvas[i]) return;
    }
    turn_messages();
    int wide = 400;
    for (int when = IM_GPU_REMOVED_AT_PRESENT; when <= IM_GPU_REMOVED_NOW; when++) {
        im_test_gpu_remove_device(gpu[0], (im_test_gpu_moment)when);
        if (when == IM_GPU_REMOVED_NOW) { /* It is gone before a call of a canvas could tell of it. */
            im_gpu_buffer *none = NULL;
            im_test_gpu_get_stats(&after, false);
            uint32_t calls = after.calls;
            GONE_NOW(im_gpu_buffer_open(gpu[0], IM_GPU_VERTICES, NULL, 16, &none));
            im_test_gpu_get_stats(&after, false);
            SAME(after.calls, calls);
        } else {
            OK(im_gpu_recreate(gpu[0])); /* It is not lost, so nothing happens, and what waits goes on waiting. */
            others_work(gpu[0], canvas[0]);
        }
        for (int i = 1; i >= 0; i--) { /* The other first. */
            bool gone = i == 0 && when == IM_GPU_REMOVED_NOW;
            void *native = im_window_native(&windows[i]);
            others_work(gpu[1], canvas[1]);
            if (!gone) { /* A window without pixels shows nothing and tells nothing. */
                show(native, 6);
                SAME(im_gpu_canvas_present(canvas[i], false), IM_GPU_HIDDEN);
                SAME(im_gpu_canvas_resize(canvas[i]), IM_GPU_HIDDEN);
                show(native, 9);
            }
            /* The call that is not meant comes first, and works. */
            for (int step = 0; step < 2; step++) {
                bool resize = (when == IM_GPU_REMOVED_AT_RESIZE) == (step == 1), meant = i == 0 && step == 1;
                if (resize) place(native, NULL, 0, 0, wide += 10, 300, 0x16);
                im_gpu_status status = resize ? im_gpu_canvas_resize(canvas[i]) : im_gpu_canvas_present(canvas[i], false);
                if (gone || meant ? status != IM_GPU_LOST : status != IM_GPU_OK && (resize || status != IM_GPU_HIDDEN)) fault(__LINE__, "removed at", status, when);
            }
        }
        /* It stays lost, and nothing asks the dead device again. */
        static uint32_t got[2000 * 1200];
        im_gpu_buffer *none = NULL;
        im_test_gpu_get_stats(&after, false);
        uint32_t calls = after.calls;
        GONE_NOW(im_gpu_buffer_open(gpu[0], IM_GPU_VERTICES, NULL, 16, &none));
        GONE_NOW(im_gpu_canvas_resize(canvas[0]));
        GONE_NOW(im_gpu_canvas_present(canvas[0], false));
        GONE_NOW(im_gpu_canvas_read(canvas[0], got, sizeof got, 2000 * 4));
        im_test_gpu_get_stats(&after, false);
        SAME(after.calls, calls);
        im_gpu_canvas_close(canvas[0]);
        canvas[0] = NULL;
        OK(im_gpu_recreate(gpu[0]));
        OK(im_gpu_canvas_open(gpu[0], &windows[0], &canvas[0]));
        if (!canvas[0]) return;
        others_work(gpu[0], canvas[0]);
    }
    /* Two threads ask, each for its own. This one goes on with the messages of both windows. */
    im_thread *thread = NULL;
    g_apart.gpu = gpu[0];
    g_apart.canvas = canvas[0];
    SAME(im_thread_start(&thread, shows_and_loses, NULL), 0);
    while (g_apart.step < 1 && !g_faults) turn_messages();
    im_test_gpu_remove_device(gpu[1], IM_GPU_REMOVED_AT_RESIZE);
    im_gpu_status shown = im_gpu_canvas_present(canvas[1], false);
    HOLDS(shown == IM_GPU_OK || shown == IM_GPU_HIDDEN);
    g_apart.step = 2;
    while (g_apart.step < 3 && !g_faults) turn_messages();
    SAME(im_thread_join(&thread), 0);
    others_work(gpu[1], canvas[1]);
    place(im_window_native(&windows[1]), NULL, 0, 0, wide += 10, 300, 0x16);
    SAME(im_gpu_canvas_resize(canvas[1]), IM_GPU_LOST);
    for (int i = 0; i < 2; i++) {
        im_gpu_canvas_close(canvas[i]);
        canvas[i] = NULL;
        OK(im_gpu_recreate(gpu[i]));
        OK(im_gpu_canvas_open(gpu[i], &windows[i], &canvas[i]));
        if (!canvas[i]) return;
    }
    /* A refusal that was asked for by name waits on, and the loss is there first. */
    im_test_gpu_fail_next("IDXGISwapChain1_Present");
    im_test_gpu_remove_device(gpu[0], IM_GPU_REMOVED_AT_PRESENT);
    SAME(im_gpu_canvas_present(canvas[0], false), IM_GPU_LOST);
    SAME(im_gpu_canvas_present(canvas[1], false), IM_GPU_FAILED);
    /* As many as may wait stay eight when a loss goes before them. */
    im_gpu_canvas_close(canvas[0]);
    OK(im_gpu_recreate(gpu[0]));
    for (int i = 0; i < 8; i++) im_test_gpu_answer_next("ID3D11Device_CreateTexture2D", i % 2 ? E_FAIL_ : UNSUPPORTED_, 0);
    im_test_gpu_remove_device(gpu[0], IM_GPU_REMOVED_NOW);
    for (int i = 0; i < 9; i++) {
        im_gpu_texture *made = NULL;
        im_gpu_status want = i == 8 ? IM_GPU_OK : i % 2 ? IM_GPU_FAILED : IM_GPU_UNSUPPORTED;
        SAME(im_gpu_texture_open(gpu[1], &(im_gpu_texture_info){.format = IM_GPU_RGBA8, .width = 4, .height = 4}, &made), want);
        im_gpu_texture_close(made);
    }
    OK(im_gpu_recreate(gpu[0]));
    OK(im_gpu_canvas_open(gpu[0], &windows[0], &canvas[0]));
    if (!canvas[0]) return;
    /* What waits for the old device does not reach the new one, and lives as long as the device: here the canvas holds it. */
    im_gpu_canvas_close(canvas[0]);
    OK(im_gpu_recreate(gpu[0]));
    im_test_gpu_remove_device(gpu[0], IM_GPU_REMOVED_AT_PRESENT);
    lose(gpu[0]);
    OK(im_gpu_recreate(gpu[0]));
    OK(im_gpu_canvas_open(gpu[0], &windows[0], &canvas[0]));
    shown = im_gpu_canvas_present(canvas[0], false);
    HOLDS(shown == IM_GPU_OK || shown == IM_GPU_HIDDEN);
    im_test_gpu_remove_device(gpu[0], IM_GPU_REMOVED_AT_PRESENT);
    im_gpu_close(gpu[0]);
    SAME(im_gpu_canvas_present(canvas[0], false), IM_GPU_LOST);
    im_gpu_canvas_close(canvas[0]);
    /* One that is closed with its device leaves nothing behind for another. */
    OK(im_gpu_open(&gpu[0]));
    im_test_gpu_remove_device(gpu[0], IM_GPU_REMOVED_AT_PRESENT);
    im_gpu_close(gpu[0]);
    shown = im_gpu_canvas_present(canvas[1], false);
    HOLDS(shown == IM_GPU_OK || shown == IM_GPU_HIDDEN);
    im_gpu_canvas_close(canvas[1]);
    im_gpu_close(gpu[1]);
    im_test_gpu_get_stats(&after, false);
    SAME(after.live, before.live);
    SAME(after.device_acquired, after.device_released);
    for (int i = 0; i < 2; i++) im_window_close(&windows[i]);
    turn_messages();
}

/* A hidden canvas (D09 T03 §13). Every paint of this window draws and shows, and Windows answers what the test says. */

static struct {
    im_gpu *gpu;
    im_gpu_canvas *canvas;
    int32_t answer; /* Of the next showings. */
    int paints, ticks;
    int shown, hidden; /* With ASKED, what Windows said by itself. */
} g_seen;

enum { ASKED = -1, SHOWN = 0, NOT_SEEN = 0x087A0001 }; /* Windows itself, S_OK and DXGI_STATUS_OCCLUDED. */

static void paint_and_show(im_window *window, im_canvas *canvas) {
    (void)window, (void)canvas;
    static const float black[4] = {0, 0, 0, 1};
    g_seen.paints++;
    if (!g_seen.canvas) return;
    im_gpu_status resized = im_gpu_canvas_resize(g_seen.canvas);
    if (resized != IM_GPU_HIDDEN) SAME(resized, IM_GPU_OK);
    if (resized != IM_GPU_OK) return;
    OK(im_gpu_clear(g_seen.gpu, &(im_gpu_target){.canvas = g_seen.canvas}, black));
    if (g_seen.answer == ASKED) {
        im_gpu_status status = im_gpu_canvas_present(g_seen.canvas, false);
        if (status == IM_GPU_OK) g_seen.shown++;
        else if (status == IM_GPU_HIDDEN) g_seen.hidden++;
        else fault(__LINE__, "shown", status, 0);
        return;
    }
    im_test_gpu_answer_next("IDXGISwapChain1_Present", g_seen.answer, 0);
    SAME(im_gpu_canvas_present(g_seen.canvas, false), g_seen.answer == SHOWN ? IM_GPU_OK : IM_GPU_HIDDEN);
}

static void count_tick(im_window *window) { (void)window; g_seen.ticks++; }

/* The paints of the next ms milliseconds, or fewer when there are enough. */
static int paints_in(int ms, int enough) {
    int before = g_seen.paints;
    for (uint64_t end = im_now() + (uint64_t)ms * 1000u; im_now() < end && g_seen.paints - before < enough;) {
        turn_messages();
        im_thread_sleep_ms(10);
    }
    return g_seen.paints - before;
}

static void open_seen(im_window *window, bool watched) {
    if (!watched) im_test_gpu_fail_next("IDXGIFactory2_RegisterOcclusionStatusWindow");
    OK(im_gpu_canvas_open(g_seen.gpu, window, &g_seen.canvas));
}

static void close_seen(void) {
    im_gpu_canvas_close(g_seen.canvas);
    g_seen.canvas = NULL;
}

static void hidden_and_seen(void) {
    g_user32 = LoadLibraryW(L"user32.dll");
    int (*post)(void *, uint32_t, uintptr_t, intptr_t) = (int (*)(void *, uint32_t, uintptr_t, intptr_t))(void *)USER("PostMessageW");
    intptr_t (*tell)(void *, uint32_t, uintptr_t, intptr_t) = (intptr_t (*)(void *, uint32_t, uintptr_t, intptr_t))(void *)USER("SendMessageW");
    int (*show)(void *, int) = (int (*)(void *, int))(void *)USER("ShowWindow");
    im_window window = { .title = L"Drawn by the card", .width = 300, .height = 200, .paint = paint_and_show };
    im_test_gpu_stats before, after;
    OK(im_gpu_open(&g_seen.gpu));
    HOLDS(im_window_open(&window, false));
    void *native = im_window_native(&window);
    if (!g_seen.gpu || !native) return;
    (void)paints_in(200, 1000);

    /* Every canvas is watched, and what was asked is taken back with its own number, also when the device is lost. */
    im_test_gpu_get_stats(&before, false);
    for (int i = 0; i < 120; i++) {
        open_seen(&window, true);
        if (i % 6 == 0) {
            im_test_gpu_remove_device(g_seen.gpu, IM_GPU_REMOVED_NOW);
            SAME(im_gpu_canvas_present(g_seen.canvas, false), IM_GPU_LOST);
        }
        close_seen();
        if (i % 6 == 0) OK(im_gpu_recreate(g_seen.gpu));
        if (i % 10 == 0) turn_messages();
    }
    im_test_gpu_get_stats(&after, false);
    SAME(after.watched - before.watched, 120);
    SAME(after.unwatched - before.unwatched, 120);
    SAME(after.wrong_cookies, 0);
    SAME(after.after_loss, before.after_loss);

    /* A watched window that nobody sees does no work, and what Windows says brings one paint, without a tick. */
    g_seen.answer = NOT_SEEN;
    open_seen(&window, true);
    (void)im_window_invalidate(&window, 0, 0, 32767, 32767);
    HOLDS(paints_in(100, 1000) >= 1);
    SAME(paints_in(1200, 1000), 0);
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    post(native, IM_MSG_CANVAS_SEEN, 77, 77);
    SAME(paints_in(100, 1000), 1);

    /* The frame that the program asked for still comes. */
    window.tick = count_tick;
    HOLDS(im_window_request_frame(&window, 300));
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    SAME(paints_in(100, 1000), 1);
    SAME(g_seen.ticks, 0);
    SAME(paints_in(500, 1000), 0);
    SAME(g_seen.ticks, 1);

    /* One that is late finds no canvas, or another one. */
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    close_seen();
    SAME(paints_in(100, 1000), 1);
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    open_seen(&window, true);
    SAME(paints_in(100, 1000), 1);
    close_seen();

    /* Where Windows refuses to watch, a clock paints every half second until a frame is seen. */
    open_seen(&window, false);
    (void)im_window_invalidate(&window, 0, 0, 32767, 32767);
    HOLDS(paints_in(100, 1000) >= 1);
    SAME(paints_in(250, 1000), 0);
    int turns = paints_in(1500, 1000);
    if (turns < 2 || turns > 4) fault(__LINE__, "paints of the clock", turns, 3);
    g_seen.answer = SHOWN;
    SAME(paints_in(700, 1), 1);
    SAME(paints_in(1200, 1000), 0);

    /* Nothing that another program posts puts the clock off or stops it: every number a program may take, with the canvas and
       without, and words that once meant something here. */
    g_seen.answer = NOT_SEEN;
    (void)im_window_invalidate(&window, 0, 0, 32767, 32767);
    (void)paints_in(100, 1000);
    int before_noise = g_seen.paints;
    for (int i = 0; i < 16; i++) {
        for (uint32_t message = 0x8009; message < 0x8010; message++) post(native, message, i & 4 ? (uintptr_t)g_seen.canvas : 0u, i % 4);
        (void)paints_in(100, 1000);
    }
    turns = g_seen.paints - before_noise;
    if (turns < 2 || turns > 4) fault(__LINE__, "paints of a clock while others talk", turns, 3);

    /* A queue that takes nothing more keeps no paint away. */
    im_win_test_fail_next_post(1000);
    turns = paints_in(1700, 1000);
    if (turns < 2 || turns > 4) fault(__LINE__, "paints with a full queue", turns, 3);

    /* A frame that is seen for another reason ends the clock at once, with the queue full too. */
    g_seen.answer = SHOWN;
    (void)im_window_invalidate(&window, 0, 0, 32767, 32767);
    SAME(paints_in(1200, 1000), 1);
    im_win_test_fail_next_post(0);

    /* A window that is busy for longer than the clock gets one paint for all of it. */
    g_seen.answer = NOT_SEEN;
    (void)im_window_invalidate(&window, 0, 0, 32767, 32767);
    HOLDS(paints_in(100, 1000) >= 1);
    im_thread_sleep_ms(1300);
    SAME(paints_in(200, 1000), 1);

    /* The clock ends with the canvas. */
    close_seen();
    SAME(paints_in(1200, 1000), 0);

    /* With a refused clock too the paints go on every half second by themselves, a posted message brings one at once, and the
       first clock that Windows gives goes on from there. The clock is refused at the opening and at each of these frames. */
    g_seen.answer = NOT_SEEN;
    im_test_gpu_fail_next("im_thread_start");
    open_seen(&window, false);
    im_test_gpu_fail_next("im_thread_start");
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    SAME(paints_in(200, 1), 1);
    for (int i = 0; i < 3; i++) {
        im_test_gpu_fail_next("im_thread_start");
        SAME(paints_in(200, 1000), 0);
        SAME(paints_in(700, 1), 1);
    }
    close_seen();
    SAME(paints_in(700, 1000), 0);
    im_test_gpu_fail_next("im_thread_start");
    open_seen(&window, false);
    im_test_gpu_fail_next("im_thread_start");
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    SAME(paints_in(200, 1), 1);
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    SAME(paints_in(200, 1), 1);
    turns = paints_in(1700, 1000);
    if (turns < 2 || turns > 4) fault(__LINE__, "paints of a clock that came late", turns, 3);
    g_seen.answer = SHOWN;
    SAME(paints_in(700, 1), 1);
    SAME(paints_in(700, 1000), 0);
    close_seen();

    /* Opened and closed at any moment of the clock. */
    g_seen.answer = NOT_SEEN;
    for (int i = 0; i < 40; i++) {
        open_seen(&window, false);
        (void)im_window_invalidate(&window, 0, 0, 32767, 32767);
        (void)paints_in(i % 4 * 10, 1000);
        close_seen();
    }

    /* Back from minimized and from the lock screen, with nobody watching. */
    g_seen.answer = SHOWN;
    open_seen(&window, false);
    show(native, 6);
    (void)paints_in(200, 1000);
    SAME(im_gpu_canvas_present(g_seen.canvas, false), IM_GPU_HIDDEN);
    SAME(paints_in(700, 1000), 0);
    show(native, 9);
    HOLDS(paints_in(300, 1) == 1);
    (void)paints_in(200, 1000);
    (void)tell(native, 0x02B1u, 7, 0);
    SAME(paints_in(100, 1000), 0);
    (void)tell(native, 0x02B1u, 8, 0);
    SAME(paints_in(100, 1000), 1);

    /* A window that is gone. */
    close_seen();
    post(native, IM_MSG_CANVAS_SEEN, 0, 0);
    im_window_look_again(native);
    im_window_close(&window);
    im_window_look_again(native);
    int gone = g_seen.paints;
    (void)paints_in(700, 1000);
    SAME(g_seen.paints, gone);
    im_gpu_close(g_seen.gpu);
}

/* Another desktop comes in front, as the lock screen does, and goes again. Nobody asks for a paint in between. */
static void hidden_by_another_desktop(im_window *window) {
    void *(*input_desktop)(uint32_t, int, uint32_t) = (void *(*)(uint32_t, int, uint32_t))(void *)USER("OpenInputDesktop");
    void *(*new_desktop)(const wchar_t *, void *, void *, uint32_t, uint32_t, void *) = (void *(*)(const wchar_t *, void *, void *, uint32_t, uint32_t, void *))(void *)USER("CreateDesktopW");
    int (*to_desktop)(void *) = (int (*)(void *))(void *)USER("SwitchDesktop");
    int (*close_desktop)(void *) = (int (*)(void *))(void *)USER("CloseDesktop");
    void *home = input_desktop(0, 0, 0x0100u /* DESKTOP_SWITCHDESKTOP */);
    void *other = new_desktop(L"ImpossibleHidden", NULL, NULL, 0, 0x10000000u /* GENERIC_ALL */, NULL);
    HOLDS(home && other);
    window->paint = paint_and_show;
    g_seen.answer = ASKED;
    for (int watched = 1; watched >= 0 && home && other; watched--) {
        open_seen(window, watched != 0);
        HOLDS(to_desktop(other));
        im_thread_sleep_ms(500);
        g_seen.hidden = 0;
        (void)im_window_invalidate(window, 0, 0, 32767, 32767);
        for (int i = 0; i < 50 && !g_seen.hidden; i++) (void)paints_in(100, 1);
        HOLDS(g_seen.hidden > 0);
        int paints = paints_in(2200, 1000);
        if (watched ? paints > 1 : paints < 3) fault(__LINE__, watched ? "paints of a hidden window" : "paints of the clock", paints, watched ? 0 : 4);
        g_seen.shown = 0;
        HOLDS(to_desktop(home));
        for (int i = 0; i < 50 && !g_seen.shown; i++) (void)paints_in(100, 1);
        HOLDS(g_seen.shown > 0);
        (void)paints_in(700, 1000);
        if (paints_in(1200, 1000) > 1) fault(__LINE__, "paints of a window that is seen", 2, 0);
        close_seen();
        (void)paints_in(700, 1000);
    }
    if (home) (void)to_desktop(home);
    if (other) close_desktop(other);
    if (home) close_desktop(home);
}

/* What a person sees after im_gpu_canvas_present: the colour of the middle of the window, taken off the screen. */
static void on_the_screen(const tools *t) {
    g_user32 = LoadLibraryW(L"user32.dll");
    void *gdi32 = LoadLibraryW(L"gdi32.dll");
    int (*place)(void *, void *, int, int, int, int, uint32_t) = (int (*)(void *, void *, int, int, int, int, uint32_t))(void *)USER("SetWindowPos");
    int (*to_screen)(void *, int32_t *) = (int (*)(void *, int32_t *))(void *)USER("ClientToScreen");
    void *(*get_dc)(void *) = (void *(*)(void *))(void *)USER("GetDC");
    int (*release_dc)(void *, void *) = (int (*)(void *, void *))(void *)USER("ReleaseDC");
    uint32_t (*get_pixel)(void *, int, int) = (uint32_t (*)(void *, int, int))(void *)GetProcAddress(gdi32, "GetPixel");
    static const float colors[2][4] = { {1, 128 / 255.0f, 0, 1}, {0, 64 / 255.0f, 200 / 255.0f, 1} };
    static const uint32_t seen_as[2] = { 0x0080FFu, 0xC84000u }; /* 0x00BBGGRR */
    im_window window = { .title = L"Drawn by the card", .width = 300, .height = 200, .paint = nothing };
    HOLDS(im_window_open(&window, true));
    void *native = im_window_native(&window);
    im_gpu_canvas *canvas = NULL;
    OK(im_gpu_canvas_open(t->gpu, &window, &canvas));
    if (!native || !canvas) return;
    place(native, (void *)(intptr_t)-1, 0, 0, 0, 0, 0x43); /* In front of everything, where it is, shown. */
    for (int i = 0; i < 2; i++) {
        int32_t middle[2] = {0};
        int width = 0, height = 0;
        uint32_t seen = 0;
        for (int again = 0; again < 100 && seen != seen_as[i]; again++) { /* Up to 5 seconds. */
            turn_messages();
            OK(im_gpu_canvas_resize(canvas));
            OK(im_gpu_clear(t->gpu, &(im_gpu_target){.canvas = canvas}, colors[i]));
            OK(im_gpu_canvas_present(canvas, true));
            im_thread_sleep_ms(50);
            im_gpu_canvas_size(canvas, &width, &height);
            middle[0] = width / 2;
            middle[1] = height / 2;
            to_screen(native, middle);
            void *dc = get_dc(NULL);
            seen = get_pixel(dc, middle[0], middle[1]);
            release_dc(NULL, dc);
        }
        SAME(seen, seen_as[i]);
    }
    im_gpu_canvas_close(canvas);
    g_seen.gpu = t->gpu;
    hidden_by_another_desktop(&window);
    im_window_close(&window);
    turn_messages();
}

static bool word_is_there(const wchar_t *text, const wchar_t *word) {
    for (; *text; text++) {
        const wchar_t *a = text, *b = word;
        while (*b && *a == *b) a++, b++;
        if (!*b) return true;
    }
    return false;
}

int im_main(void) {
    bool software = word_is_there(im_command_line(), L"software");
    im_test_gpu_use_driver(software ? IM_GPU_DRIVER_SOFTWARE : IM_GPU_DRIVER_CARD);
    im_gpu *first = NULL;
    im_gpu_status status = im_gpu_open(&first);
    if (!software && im_gpu_status_is_no_gpu(status)) {
        im_print("no graphics card\n");
        return 3;
    }
    OK(status);
    if (!first) return 1;
    im_print(im_test_gpu_used_driver(first) == IM_GPU_DRIVER_SOFTWARE ? "device: software\n" : "device: card\n");
    SAME(im_test_gpu_used_driver(first), software ? IM_GPU_DRIVER_SOFTWARE : IM_GPU_DRIVER_CARD);
    im_gpu_close(first);

    tools t = {0};
    if (word_is_there(im_command_line(), L"screen")) {
        if (open_tools(&t)) on_the_screen(&t);
        close_tools(&t);
        im_print(g_faults ? "" : "on the screen\n");
        return g_faults ? 1 : 0;
    }
    if (open_tools(&t)) {
        buffers(&t);
        textures(&t);
        picture_as_the_processor_draws_it(&t);
        beside_the_picture(&t);
        without_vertices(&t);
        vertices_reach_the_indices(&t);
        no_draw_depends_on_the_one_before(&t);
        many_shapes_in_one_draw(&t);
        a_picture_read_for_each_vertex(&t);
        one_slice_of_a_volume(&t);
        scene_with_samples_depth_and_levels(&t);
        alpha_as_coverage(&t);
        refusals(&t);
        if (word_is_there(im_command_line(), L"window")) window_cases(&t);
    }
    close_tools(&t);
    if (word_is_there(im_command_line(), L"window")) {
        window_losses();
        removals();
        hidden_and_seen();
    }
    failures();
    losses_and_refusals();
    a_loss_at_every_call();
    nothing_is_asked_of_a_lost_device();
    closing_in_any_order();
    closing_the_device_first(!software);
    two_threads();
    loses_beside_a_thread_that_draws();
    im_test_gpu_stats end;
    im_test_gpu_get_stats(&end, false);
    SAME(end.live, 0);
    if (g_faults) return 1;
    im_print("gpu-draw-test ok\n");
    return 0;
}
