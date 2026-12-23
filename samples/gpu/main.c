/* A canvas of three layers that can be dragged. The graphics card draws it, and the processor where there is none or where
   the card is lost for good. --one-frame draws once and leaves. */
#include <impossible/gpu.h>
#include <impossible/window.h>

/* What the canvas shows. Both painters read this and nothing else. */
enum { LAYERS = 3, BACKGROUND = 0x1E2430, HIDDEN_WAIT_MS = 500 };

typedef struct layer {
    float x, y;        /* At 96 DPI, as is its size. */
    int width, height;
    uint32_t color;    /* 0xRRGGBB. */
    int opacity;       /* 0 to 255, for the whole layer. */
    bool round;
} layer;

static const layer start[LAYERS] = { /* The last one lies on top. */
    { .x = 60, .y = 50, .width = 260, .height = 170, .color = 0x2F6FDE, .opacity = 255 },
    { .x = 200, .y = 130, .width = 240, .height = 160, .color = 0xF2A33A, .opacity = 180 },
    { .x = 330, .y = 60, .width = 180, .height = 180, .color = 0xE5486D, .opacity = 210, .round = true },
};

/* The pixels of a layer: 0xAARRGGBB, premultiplied. */
typedef struct picture {
    uint32_t *pixels;
    int width, height;
} picture;

typedef struct sample {
    im_window windows[2]; /* The second takes the place of the first when the card is lost for good. */
    int open;             /* Which of them is open. */
    layer layers[LAYERS];
    picture pictures[LAYERS];
    float scale;          /* That the pictures were made for. */
    int held;             /* The layer that a pointer drags, or -1. */
    uint32_t pointer;
    float grab_x, grab_y; /* Where it was taken. */

    im_gpu *gpu;          /* NULL on the processor. */
    im_gpu_canvas *canvas;
    im_gpu_program *program;
    im_gpu_buffer *corners, *constants;
    im_gpu_texture *textures[LAYERS];
    bool shown;           /* The window has had a frame of the card, so it shows no other drawing any more. */
    bool said, move, one_frame, failed;
} sample;

extern const unsigned char vs_layer[], ps_layer[];
extern const unsigned int vs_layer_size, ps_layer_size;

static void say(sample *at, const char *path, const char *why) {
    if (at->said) return;
    at->said = true;
    (void)im_print("drawing ");
    (void)im_print(path);
    (void)im_print(why);
    (void)im_print("\n");
}

static int to_pixels(float dips, float scale) {
    float value = dips * scale;
    return (int)(value < 0 ? value - 0.5f : value + 0.5f);
}

/* How much of a pixel of a disc is covered, 0 to 255: its edge is one pixel wide. */
static uint32_t disc(float x, float y, float radius) {
    float inside = (radius * radius - x * x - y * y) / (2 * radius) + 0.5f; /* Near the edge that is the distance from it. */
    return inside <= 0 ? 0u : inside >= 1 ? 255u : (uint32_t)(inside * 255 + 0.5f);
}

static void free_pictures(sample *at) {
    for (int i = 0; i < LAYERS; i++) {
        im_free(at->pictures[i].pixels);
        at->pictures[i] = (picture){0};
    }
}

static bool make_pictures(sample *at, float scale) {
    if (at->scale == scale && at->pictures[LAYERS - 1].pixels) return true;
    free_pictures(at);
    at->scale = scale;
    for (int i = 0; i < LAYERS; i++) {
        const layer *from = &at->layers[i];
        picture *made = &at->pictures[i];
        made->width = to_pixels((float)from->width, scale);
        made->height = to_pixels((float)from->height, scale);
        made->pixels = im_alloc((size_t)made->width * (size_t)made->height * 4u);
        if (!made->pixels) return false;
        float radius = (float)made->width / 2;
        for (int y = 0; y < made->height; y++) {
            for (int x = 0; x < made->width; x++) {
                uint32_t alpha = from->round ? disc((float)x + 0.5f - radius, (float)y + 0.5f - radius, radius) : 255u, pixel = alpha;
                for (int shift = 16; shift >= 0; shift -= 8) pixel = pixel << 8 | ((from->color >> shift & 255u) * alpha + 127u) / 255u;
                made->pixels[(size_t)y * (size_t)made->width + (size_t)x] = pixel;
            }
        }
    }
    return true;
}

/* The processor. */

static uint32_t over(uint32_t below, uint32_t layer_pixel, uint32_t opacity) {
    uint32_t rest = 255u * 255u - (layer_pixel >> 24) * opacity, made = 0;
    for (int shift = 16; shift >= 0; shift -= 8) {
        uint32_t sum = (layer_pixel >> shift & 255u) * opacity * 255u + (below >> shift & 255u) * rest;
        made = made << 8 | (sum + 255u * 255u / 2u) / (255u * 255u);
    }
    return made;
}

static void draw_on_processor(const sample *at, im_canvas *canvas) {
    size_t count = (size_t)canvas->width * (size_t)canvas->height;
    for (size_t i = 0; i < count; i++) canvas->pixels[i] = BACKGROUND;
    for (int i = 0; i < LAYERS; i++) {
        const picture *from = &at->pictures[i];
        int left = to_pixels(at->layers[i].x, at->scale), top = to_pixels(at->layers[i].y, at->scale);
        for (int y = top < 0 ? -top : 0; y < from->height && top + y < canvas->height; y++) {
            for (int x = left < 0 ? -left : 0; x < from->width && left + x < canvas->width; x++) {
                uint32_t *pixel = &canvas->pixels[(size_t)(top + y) * (size_t)canvas->width + (size_t)(left + x)];
                *pixel = over(*pixel, from->pixels[(size_t)y * (size_t)from->width + (size_t)x], (uint32_t)at->layers[i].opacity);
            }
        }
    }
}

/* The graphics card. */

/* Closes what was made with the device, as im_gpu_recreate wants it. */
static void close_drawing(sample *at) {
    for (int i = 0; i < LAYERS; i++) {
        im_gpu_texture_close(at->textures[i]);
        at->textures[i] = NULL;
    }
    im_gpu_buffer_close(at->constants);
    im_gpu_buffer_close(at->corners);
    im_gpu_program_close(at->program);
    im_gpu_canvas_close(at->canvas);
    at->constants = at->corners = NULL;
    at->program = NULL;
    at->canvas = NULL;
}

static im_gpu_status open_drawing(sample *at, im_window *window) {
    static const uint16_t corners[] = { 0, 1, 2, 2, 1, 3 };
    const im_gpu_program_info shaders = { .vertex_shader = vs_layer, .vertex_shader_size = vs_layer_size, .pixel_shader = ps_layer, .pixel_shader_size = ps_layer_size };
    im_gpu_status status = im_gpu_canvas_open(at->gpu, window, &at->canvas);
    if (status == IM_GPU_OK) status = im_gpu_program_open(at->gpu, &shaders, &at->program);
    if (status == IM_GPU_OK) status = im_gpu_buffer_open(at->gpu, IM_GPU_INDICES, corners, sizeof corners, &at->corners);
    if (status == IM_GPU_OK) status = im_gpu_buffer_open(at->gpu, IM_GPU_CONSTANTS, NULL, 32, &at->constants);
    return status;
}

/* The pictures again when they were made for another scale. */
static im_gpu_status upload(sample *at) {
    for (int i = 0; i < LAYERS; i++) {
        const picture *from = &at->pictures[i];
        im_gpu_texture_info info = { .format = IM_GPU_BGRA8, .width = from->width, .height = from->height };
        im_gpu_status status = im_gpu_texture_open(at->gpu, &info, &at->textures[i]);
        size_t row = (size_t)from->width * 4u;
        if (status == IM_GPU_OK) status = im_gpu_texture_write(at->textures[i], 0, 0, from->pixels, row * (size_t)from->height, row);
        if (status != IM_GPU_OK) return status;
    }
    return IM_GPU_OK;
}

static im_gpu_status draw_on_card(sample *at, im_window *window) {
    im_gpu_status status = at->canvas ? IM_GPU_OK : open_drawing(at, window);
    if (status == IM_GPU_OK && !at->textures[0]) status = upload(at);
    if (status == IM_GPU_OK) status = im_gpu_canvas_resize(at->canvas);
    const im_gpu_target target = { .canvas = at->canvas };
    const float background[4] = { (BACKGROUND >> 16) / 255.0f, (BACKGROUND >> 8 & 255) / 255.0f, (BACKGROUND & 255) / 255.0f, 1 };
    if (status == IM_GPU_OK) status = im_gpu_clear(at->gpu, &target, background);
    int width = 0, height = 0;
    im_gpu_canvas_size(at->canvas, &width, &height);
    for (int i = 0; i < LAYERS && status == IM_GPU_OK; i++) {
        float left = (float)to_pixels(at->layers[i].x, at->scale), top = (float)to_pixels(at->layers[i].y, at->scale);
        float right = left + (float)at->pictures[i].width, bottom = top + (float)at->pictures[i].height, opacity = (float)at->layers[i].opacity / 255;
        const float numbers[8] = { left / (float)width * 2 - 1, 1 - top / (float)height * 2, right / (float)width * 2 - 1, 1 - bottom / (float)height * 2,
                                   opacity, opacity, opacity, opacity };
        status = im_gpu_buffer_write(at->constants, 0, numbers, sizeof numbers);
        if (status != IM_GPU_OK) break;
        status = im_gpu_draw(at->gpu, &(im_gpu_draw_info){ .target = target, .program = at->program, .indices = at->corners, .index_count = 6,
            .vertex_constants = at->constants, .pixel_constants = at->constants, .pixel_views = {{ at->textures[i], IM_GPU_NEAREST }}, .blend = IM_GPU_OVER });
    }
    if (status == IM_GPU_OK) {
        status = im_gpu_canvas_present(at->canvas, true);
        if (status == IM_GPU_OK || status == IM_GPU_HIDDEN) at->shown = true;
    }
    return status;
}

/* False when the processor has to draw. */
static bool card_did_it(sample *at, im_window *window) {
    if (!at->gpu) return false;
    im_gpu_status status = draw_on_card(at, window);
    if (status == IM_GPU_LOST) { /* One new device for each loss, and the same frame again. */
        close_drawing(at);
        status = im_gpu_recreate(at->gpu);
        if (status == IM_GPU_OK) status = draw_on_card(at, window);
    }
    if (status == IM_GPU_HIDDEN) (void)im_window_request_frame(window, HIDDEN_WAIT_MS); /* Perhaps somebody sees it later. */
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

/* The window. */

static void leave(sample *at, im_window *window) {
    close_drawing(at); /* A canvas closes before its window. */
    (void)im_window_close(window);
}

static bool may_close(im_window *window) {
    close_drawing(window->user);
    return true;
}

static void paint(im_window *window, im_canvas *canvas) {
    sample *at = window->user;
    if (at->scale != canvas->scale) {
        for (int i = 0; i < LAYERS; i++) {
            im_gpu_texture_close(at->textures[i]);
            at->textures[i] = NULL;
        }
    }
    if (!make_pictures(at, canvas->scale)) {
        at->failed = true;
        leave(at, window);
        return;
    }
    if (!card_did_it(at, window)) {
        /* Windows shows nothing that the processor draws in a window that had a frame of the card. */
        if (at->shown && window == &at->windows[0]) at->move = true;
        else draw_on_processor(at, canvas);
    }
    if (at->move || at->one_frame) (void)im_window_request_frame(window, 0);
}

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

static void tick(im_window *window) {
    sample *at = window->user;
    if (at->move) move_out(at, window);
    else if (at->one_frame) leave(at, window);
    else (void)im_window_invalidate(window, 0, 0, 32767, 32767);
}

static int layer_at(const sample *at, int x, int y) {
    for (int i = LAYERS - 1; i >= 0; i--) {
        const picture *from = &at->pictures[i];
        int px = x - to_pixels(at->layers[i].x, at->scale), py = y - to_pixels(at->layers[i].y, at->scale);
        if (px >= 0 && py >= 0 && px < from->width && py < from->height && from->pixels[(size_t)py * (size_t)from->width + (size_t)px] >> 24) return i;
    }
    return -1;
}

static bool event(im_window *window, const im_event *event) {
    sample *at = window->user;
    float x = (float)event->x / at->scale, y = (float)event->y / at->scale;
    switch (event->kind) {
    case IM_POINTER_DOWN:
    case IM_TOUCH_DOWN:
        if (at->held >= 0 || (event->kind == IM_POINTER_DOWN && event->mouse_button != IM_MOUSE_BUTTON_PRIMARY)) return false;
        at->held = layer_at(at, event->x, event->y);
        if (at->held < 0) return false;
        at->pointer = event->pointer_id;
        at->grab_x = x - at->layers[at->held].x;
        at->grab_y = y - at->layers[at->held].y;
        return false;
    case IM_POINTER_MOVE:
    case IM_TOUCH_MOVE:
        if (at->held < 0 || at->pointer != event->pointer_id) return false;
        at->layers[at->held].x = x - at->grab_x;
        at->layers[at->held].y = y - at->grab_y;
        return true;
    case IM_POINTER_UP:
        if (event->mouse_button != IM_MOUSE_BUTTON_PRIMARY) return false; /* Another button leaves the drag alone. */
        /* fall through */
    case IM_TOUCH_UP:
    case IM_POINTER_CANCEL:
    case IM_TOUCH_CANCEL:
        if (at->pointer == event->pointer_id) at->held = -1;
        return false;
    case IM_WINDOW_FOCUS_LOST:
        at->held = -1;
        return false;
    default:
        return false;
    }
}

int im_main(void) {
    sample at = { .held = -1, .scale = 1, .one_frame = im_has_argument(L"--one-frame") };
    for (int i = 0; i < LAYERS; i++) at.layers[i] = start[i];
    for (int i = 0; i < 2; i++) {
        at.windows[i] = (im_window){ .title = L"Layers", .width = 640, .height = 400, .user = &at, .paint = paint, .event = event, .tick = tick, .on_close = may_close };
    }
    im_gpu_status status = im_gpu_open(&at.gpu);
    if (status != IM_GPU_OK) say(&at, "on the processor: ", im_gpu_status_name(status));
    bool ok = im_window_open(&at.windows[0], true) && im_window_run_loop();
    close_drawing(&at);
    im_gpu_close(at.gpu);
    free_pictures(&at);
    return ok && !at.failed ? 0 : 1;
}
