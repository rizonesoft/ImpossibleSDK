#include "button.h"
#include "resources.h"

#define STATES(name) {IM_BRUSH_##name, IM_BRUSH_##name##PointerOver, IM_BRUSH_##name##Pressed, IM_BRUSH_##name##Disabled}

static const struct {
    enum im_brush_id background[4], border[4];
    bool under_border; /* BackgroundSizing OuterBorderEdge */
} styles[] = {
    [IM_BUTTON] = {STATES(ButtonBackground), STATES(ButtonBorderBrush), false},
    [IM_BUTTON_ACCENT] = {STATES(AccentButtonBackground), STATES(AccentButtonBorderBrush), true},
    [IM_BUTTON_SUBTLE] = {STATES(SubtleButtonBackground), STATES(SubtleButtonBorderBrush), false},
};

static im_fixed scaled(im_fixed value, im_fixed scale) {
    return (im_fixed)(((int64_t)value * scale + IM_ONE / 2) >> 16);
}

/* A border is a whole number of pixels, as WinUI's layout rounding makes it. */
static im_fixed whole(im_fixed value) {
    return (value + IM_ONE / 2) & ~(IM_ONE - 1);
}

void im_button_geometry(const im_surface *surface, im_rect bounds, bool under_border,
    im_rect *fill_rect, im_radii *fill_radii, im_radii *stroke_radii, im_fixed *thickness) {
    const im_fixed *corner = im_value(&surface->palette, IM_VALUE_ControlCornerRadius);
    im_fixed thick = whole(scaled(im_value(&surface->palette, IM_VALUE_ButtonBorderThemeThickness)[0], surface->scale));
    im_radii corners = {scaled(corner[0], surface->scale), scaled(corner[1], surface->scale), scaled(corner[2], surface->scale), scaled(corner[3], surface->scale)};
    im_fixed in = under_border ? 0 : thick;
    *fill_rect = im_inset(bounds, in);
    *fill_radii = im_grow(corners, under_border ? thick / 2 : -thick / 2);
    *stroke_radii = corners;
    *thickness = thick;
}

void im_button_geometry_for_node(const im_surface *surface, const struct im_node *node, const im_palette *window_palette,
    im_rect bounds, bool under_border, im_rect *fill_rect, im_radii *fill_radii, im_radii *stroke_radii, im_fixed *thickness) {
    im_fixed corner[4], bthick[4];
    const im_palette *wp = window_palette ? window_palette : &surface->palette;
    im_resources_resolve_value(node, wp, IM_VALUE_ControlCornerRadius, corner);
    im_resources_resolve_value(node, wp, IM_VALUE_ButtonBorderThemeThickness, bthick);
    im_fixed thick = whole(scaled(bthick[0], surface->scale));
    im_radii corners = {scaled(corner[0], surface->scale), scaled(corner[1], surface->scale), scaled(corner[2], surface->scale), scaled(corner[3], surface->scale)};
    im_fixed in = under_border ? 0 : thick;
    *fill_rect = im_inset(bounds, in);
    *fill_radii = im_grow(corners, under_border ? thick / 2 : -thick / 2);
    *stroke_radii = corners;
    *thickness = thick;
}

void im_draw_button(im_surface *surface, im_rect bounds, im_button_style style, im_button_state state) {
    im_rect fill_rect;
    im_radii fill_radii, stroke_radii;
    im_fixed thickness;
    im_button_geometry(surface, bounds, styles[style].under_border, &fill_rect, &fill_radii, &stroke_radii, &thickness);
    im_fill(surface, fill_rect, fill_radii, styles[style].background[state]);
    im_stroke(surface, bounds, stroke_radii, thickness, styles[style].border[state]);
}

void im_draw_button_for_node(im_surface *surface, const struct im_node *node, const im_palette *window_palette,
    im_rect bounds, im_button_style style, im_button_state state) {
    if (!surface) return;
    if (!node && !window_palette) {
        im_draw_button(surface, bounds, style, state);
        return;
    }
    const im_palette *wp = window_palette ? window_palette : &surface->palette;
    im_surface local = *surface;
    local.palette = im_resources_effective_palette(node, wp);

    im_fixed bthick[4];
    im_resources_resolve_value(node, wp, IM_VALUE_ButtonBorderThemeThickness, bthick);
    im_fixed tl = whole(scaled(bthick[0], local.scale));
    im_fixed tt = whole(scaled(bthick[1], local.scale));
    im_fixed tr = whole(scaled(bthick[2], local.scale));
    im_fixed tb = whole(scaled(bthick[3], local.scale));
    bool asymmetric = (tl != tt || tl != tr || tl != tb);

    im_rect fill_rect;
    im_radii fill_radii, stroke_radii;
    im_fixed thickness;
    im_button_geometry_for_node(&local, node, wp, bounds, styles[style].under_border, &fill_rect, &fill_radii, &stroke_radii, &thickness);
    if (asymmetric && !styles[style].under_border) {
        fill_rect = (im_rect){ bounds.left + tl, bounds.top + tt, bounds.right - tr, bounds.bottom - tb };
        if (fill_rect.right < fill_rect.left) fill_rect.right = fill_rect.left;
        if (fill_rect.bottom < fill_rect.top) fill_rect.bottom = fill_rect.top;
    }

    enum im_brush_id bg_id = styles[style].background[state];
    enum im_brush_id bd_id = styles[style].border[state];
    uint32_t ov = 0u;
    if (node && im_resources_lookup_brush_override(node, wp, bg_id, &ov)) {
        im_fill_argb(&local, fill_rect, fill_radii, ov);
    } else {
        im_fill(&local, fill_rect, fill_radii, bg_id);
    }
    if (asymmetric) {
        uint32_t col = (node && im_resources_lookup_brush_override(node, wp, bd_id, &ov))
            ? ov
            : im_brush_over(&local.palette, bd_id, 0, (bounds.bottom - bounds.top) >> 16, local.scale);
        im_radii zr = {0, 0, 0, 0};
        if (tt > 0) im_fill_argb(&local, (im_rect){bounds.left, bounds.top, bounds.right, bounds.top + tt}, zr, col);
        if (tb > 0) im_fill_argb(&local, (im_rect){bounds.left, bounds.bottom - tb, bounds.right, bounds.bottom}, zr, col);
        if (tl > 0) im_fill_argb(&local, (im_rect){bounds.left, bounds.top + tt, bounds.left + tl, bounds.bottom - tb}, zr, col);
        if (tr > 0) im_fill_argb(&local, (im_rect){bounds.right - tr, bounds.top + tt, bounds.right, bounds.bottom - tb}, zr, col);
    } else if (node && im_resources_lookup_brush_override(node, wp, bd_id, &ov)) {
        im_stroke_argb(&local, bounds, stroke_radii, thickness, ov);
    } else {
        im_stroke(&local, bounds, stroke_radii, thickness, bd_id);
    }
}
