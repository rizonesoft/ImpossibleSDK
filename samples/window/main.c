/* A gradient with a spot of light under the pointer, plus live appearance-driven accent, contrast panel, and text.
   --one-frame draws once and leaves. */
#include <impossible/fonts.h>
#include <impossible/win_host.h>
#include <impossible/window.h>
#include "draw.h"
#include "font.h"
#include "host.h"
#include "material.h"
#include "resources.h"
#include "text.h"

typedef struct state {
    int x, y;
    uint32_t last_ms;
    im_host host;
    im_win_font_buffer font_buf;
    im_font font;
    bool has_font;
} state;

static uint32_t lift(int base, int light) {
    int value = base + light;
    return (uint32_t)(value > 255 ? 255 : value);
}

static void fill_bar(im_canvas *canvas, int x0, int y0, int x1, int y1, uint32_t argb) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > canvas->width) x1 = canvas->width;
    if (y1 > canvas->height) y1 = canvas->height;
    for (int y = y0; y < y1; y++) {
        uint32_t *row = canvas->pixels + (size_t)y * (size_t)canvas->width;
        for (int x = x0; x < x1; x++) {
            row[x] = argb;
        }
    }
}

static void ensure_sample_font(state *at) {
    if (at->has_font) return;
    if (im_win_fonts_find_family("Segoe UI", &at->font_buf) ||
        im_win_fonts_find_family("Consolas", &at->font_buf)) {
        if (im_font_init_face(&at->font, at->font_buf.data, at->font_buf.size, at->font_buf.face_index)) {
            at->has_font = true;
            return;
        }
        im_win_font_buffer_free(&at->font_buf);
    }
}

static void paint(im_window *window, im_canvas *canvas) {
    state *at = window->user;
    at->last_ms = im_host_now_ms(&at->host);
    ensure_sample_font(at);
    im_appearance app;
    (void)im_host_appearance(&at->host, &app);
    bool transparency = app.transparency_enabled;
    im_palette pal = app.palette;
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
    /* Accent header bar, contrast-aware panel with border, and scalable text driven by im_host_appearance. */
    uint32_t accent = (pal.theme == IM_CONTRAST) ? pal.slot[IM_SLOT_COLOR_HIGHLIGHT] : pal.slot[IM_SLOT_ACCENT];
    uint32_t panel_bg = (pal.theme == IM_CONTRAST) ? pal.slot[IM_SLOT_COLOR_WINDOW]
                        : (pal.theme == IM_LIGHT ? 0xFFF9F9F9u : 0xFF2B2B2Bu);
    uint32_t panel_border = (pal.theme == IM_CONTRAST) ? pal.slot[IM_SLOT_COLOR_WINDOW_TEXT]
                            : (pal.theme == IM_LIGHT ? 0xFFE5E5E5u : 0xFF3F3F3Fu);
    uint32_t fg = (pal.theme == IM_CONTRAST) ? pal.slot[IM_SLOT_COLOR_WINDOW_TEXT]
                  : (pal.theme == IM_LIGHT ? 0xFF1A1A1Au : 0xFFFFFFFFu);
    int bar_h = (int)(8.0f * canvas->scale + 0.5f);
    if (bar_h < 2) bar_h = 2;
    fill_bar(canvas, 0, 0, canvas->width, bar_h, 0xFF000000u | (accent & 0x00FFFFFFu));

    im_fixed dpi_scale = (im_fixed)(canvas->scale * (float)IM_ONE + 0.5f);
    if (dpi_scale <= 0) dpi_scale = IM_ONE;
    im_surface surf = {
        .pixels = canvas->pixels,
        .width = canvas->width,
        .height = canvas->height,
        .stride = canvas->width,
        .scale = dpi_scale,
    };
    im_text_style base_ts = {
        .font = &at->font,
        .font_size = 14 * IM_ONE,
        .line_height = 0,
        .max_width = (canvas->width > 48) ? (im_fixed)((canvas->width - 48) * IM_ONE) : 0,
        .align = IM_TEXT_ALIGN_LEFT,
        .wrap = IM_TEXT_WRAP,
        .color = 0xFF000000u | (fg & 0x00FFFFFFu),
        .kerning = true,
    };
    im_text_style scaled_ts = im_text_style_scaled(&base_ts, app.text_scale_percent);
    int pad = (int)(10.0f * canvas->scale + 0.5f);
    int bdr = (int)(1.0f * canvas->scale + 0.5f);
    if (bdr < 1) bdr = 1;
    int px0 = (int)(16.0f * canvas->scale + 0.5f);
    int py0 = bar_h + (int)(12.0f * canvas->scale + 0.5f);
    int pw = (canvas->width > px0 * 2) ? (canvas->width - px0 * 2) : 64;
    im_text_layout layout = {0};
    bool laid_out = false;
    const char *label = "Impossible SDK";
    im_allocator alloc = im_host_allocator(&at->host);
    if (at->has_font && im_text_layout_build(&layout, alloc, label, 14u, &scaled_ts)) {
        laid_out = true;
    }
    int text_h_px = laid_out ? (int)((layout.height + IM_ONE - 1) >> 16)
                             : (int)((scaled_ts.font_size + IM_ONE - 1) >> 16);
    if (text_h_px < 8) text_h_px = 8;
    int ph = text_h_px + pad * 2;
    fill_bar(canvas, px0, py0, px0 + pw, py0 + ph, 0xFF000000u | (panel_border & 0x00FFFFFFu));
    fill_bar(canvas, px0 + bdr, py0 + bdr, px0 + pw - bdr, py0 + ph - bdr, 0xFF000000u | (panel_bg & 0x00FFFFFFu));
    if (laid_out) {
        (void)im_text_layout_draw(&surf, alloc, &layout, &scaled_ts,
                                  (im_fixed)((px0 + pad) * IM_ONE), (im_fixed)((py0 + pad) * IM_ONE));
        im_text_layout_destroy(&layout);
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
    bool ok = im_window_run(&window, im_has_argument(L"--one-frame"));
    if (at.has_font) im_win_font_buffer_free(&at.font_buf);
    return ok ? 0 : 1;
}
