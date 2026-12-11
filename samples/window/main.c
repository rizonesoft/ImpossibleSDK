/* A gradient with a spot of light under the pointer. --one-frame draws once and
   leaves. */
#include <impossible/win_host.h>
#include <impossible/window.h>
#include "host.h"
#include "material.h"

typedef struct state {
    int x, y;
    uint32_t last_ms;
    im_host host;
} state;

static uint32_t lift(int base, int light) {
    int value = base + light;
    return (uint32_t)(value > 255 ? 255 : value);
}

static void paint(im_window *window, im_canvas *canvas) {
    state *at = window->user;
    at->last_ms = im_host_now_ms(&at->host);
    bool transparency = true;
    (void)im_host_transparency_enabled(&at->host, &transparency);
    im_palette pal = {.theme = IM_DARK};
    (void)im_host_system_palette(&at->host, &pal);
    im_material_region reg;
    im_material_resolve(IM_MATERIAL_MICA, NULL, &pal, transparency, window->backdrop_active, &reg);
    reg.bounds = reg.device_bounds = (im_rect){0, 0, canvas->width * IM_ONE, canvas->height * IM_ONE};
    reg.clip_left = reg.clip_top = 0;
    reg.clip_right = canvas->width;
    reg.clip_bottom = canvas->height;
    reg.opacity = 255u;
    /* The whole client is the window's Mica: the host asks Windows for it, or keeps the fallback colour. */
    im_material_list frame = {.items = &reg, .count = 1u, .cap = 1u};
    (void)im_host_present_materials(&at->host, &frame);
    bool see_through = window->backdrop_active && !reg.uses_fallback;
    uint32_t base_rgb = reg.fallback_argb & 0x00FFFFFFu;
    int br = (int)((base_rgb >> 16) & 0xFFu);
    int bg = (int)((base_rgb >> 8) & 0xFFu);
    int bb = (int)(base_rgb & 0xFFu);
    int reach = (int)(180.0f * canvas->scale);
    for (int y = 0; y < canvas->height; y++) {
        for (int x = 0; x < canvas->width; x++) {
            long long dx = x - at->x, dy = y - at->y, limit = (long long)reach * reach;
            long long near = limit - dx * dx - dy * dy;
            int light = near > 0 && limit ? (int)(near * 90 / limit) : 0;
            uint32_t *px = &canvas->pixels[(size_t)y * (size_t)canvas->width + (size_t)x];
            if (see_through) {
                /* Premultiplied white light over the Mica Windows draws behind the client. */
                uint32_t a = (uint32_t)light;
                *px = a << 24 | a << 16 | a << 8 | a;
            } else {
                *px = 0xFF000000u | lift(br, light) << 16 | lift(bg, light) << 8 | lift(bb, light);
            }
        }
    }
}

static bool event(im_window *window, const im_event *event) {
    /* Leaving IM_THEME_CHANGED unhandled triggers the default full-client repaint for the new palette. */
    if (event->kind != IM_POINTER_MOVE) return false;
    state *at = window->user;
    at->x = event->x;
    at->y = event->y;
    im_host_set_cursor(&at->host, IM_CURSOR_HAND);
    return true;
}

int im_main(void) {
    state at = {.x = 240, .y = 160};
    im_window window = {
        .title = L"Impossible SDK", .width = 640, .height = 400,
        .user = &at, .paint = paint, .event = event, .backdrop = IM_BACKDROP_MICA
    };
    im_win_host_init(&at.host, &window);
    if (im_host_set_cursor(&at.host, IM_CURSOR_ARROW) != IM_HOST_OK ||
        im_host_require(&at.host, "now_ms", NULL) != IM_HOST_OK) return 1;
    return im_window_run(&window, im_has_argument(L"--one-frame")) ? 0 : 1;
}
