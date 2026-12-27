/* CheckBox indicator from controls/dev/CommonStyles/CheckBox_themeresources.xaml
   in pinned microsoft-ui-xaml (MIT, licenses/WinUI.txt). */
#include "button.h"
#include "check_mark.h"
#include "path.h"

/* The drawing has 48 units a side. Its line goes over three points, its layer is 0.7 as large at (24, 23) and all of it 1.05 as large
   around the middle; the template then moves it down by one of the 20 units of the box. The line of the mixed box is at (24, 24) and is
   not moved. All in 1/4096 of the box. */
#define MARK_ONE 4096
static const int16_t mark_points[3][2] = { { 1096, 2164 }, { 1734, 2802 }, { 3010, 1515 } };
static const int16_t mixed_points[2][2] = { { 1311, 2040 }, { 2793, 2040 } };
#define MARK_THICKNESS 251
/* How far along the way the line turns, in 16.16. */
#define MARK_TURN 21783

/* The place at t of the way, in 1/4096 of the box and 16.16. */
static void mark_at(im_fixed t, bool mixed, int64_t *x, int64_t *y) {
    const int16_t (*p)[2] = mixed ? mixed_points : mark_points;
    int64_t begin = 0, whole = IM_ONE;
    if (!mixed && t < MARK_TURN) whole = MARK_TURN;
    else if (!mixed) {
        begin = MARK_TURN;
        whole = IM_ONE - MARK_TURN;
        p++;
    }
    *x = (int64_t)p[0][0] * IM_ONE + (int64_t)(p[1][0] - p[0][0]) * (t - begin) * IM_ONE / whole;
    *y = (int64_t)p[0][1] * IM_ONE + (int64_t)(p[1][1] - p[0][1]) * (t - begin) * IM_ONE / whole;
}

static bool mark_step(im_path *path, im_rect box, im_fixed t, bool first) {
    int64_t x, y;
    mark_at(t, false, &x, &y);
    const im_fixed px = (im_fixed)(box.left + (box.right - box.left) * (x >> 8) / (MARK_ONE * (IM_ONE >> 8)));
    const im_fixed py = (im_fixed)(box.top + (box.bottom - box.top) * (y >> 8) / (MARK_ONE * (IM_ONE >> 8)));
    return first ? im_path_move_to(path, px, py) : im_path_line_to(path, px, py);
}

/* The line of the mixed box has whole pixels, those whose middle is on it, and no smooth edge: WinUI draws it so at every scale. */
static void mixed_draw(im_surface *surface, im_rect box, im_fixed from, im_fixed to, im_fixed thickness, uint32_t argb) {
    int64_t x0, x1, y;
    mark_at(from, true, &x0, &y);
    mark_at(to, true, &x1, &y);
    const int64_t size = box.right - box.left, units = MARK_ONE * (IM_ONE >> 8);
    const int64_t left = box.left + size * (x0 >> 8) / units, right = box.left + size * (x1 >> 8) / units, middle = box.top + size * (y >> 8) / units;
    const int64_t half = thickness / 2;
    for (int64_t row = (middle - half) / IM_ONE - 1; row <= (middle + half) / IM_ONE + 1; row++) {
        const int64_t down = row * IM_ONE + IM_ONE / 2 - middle;
        int64_t first = INT64_MAX, last = 0;
        for (int64_t at = (left - half) / IM_ONE - 1; at <= (right + half) / IM_ONE + 1; at++) {
            const int64_t x = at * IM_ONE + IM_ONE / 2, across = x < left ? left - x : x > right ? x - right : 0;
            if (across * across + down * down > half * half) continue;
            if (first == INT64_MAX) first = at;
            last = at;
        }
        if (first != INT64_MAX) im_fill_argb(surface, (im_rect){(im_fixed)(first * IM_ONE), (im_fixed)(row * IM_ONE), (im_fixed)((last + 1) * IM_ONE), (im_fixed)((row + 1) * IM_ONE)}, (im_radii){0}, argb);
    }
}

bool im_check_mark_draw(im_surface *surface, im_allocator alloc, im_rect box, im_check_mark mark, uint32_t argb) {
    if (!surface || !alloc.alloc || !alloc.free) return false;
    const im_fixed from = mark.from > 0 ? mark.from : 0, to = mark.to < IM_ONE ? mark.to : IM_ONE;
    if (to <= from || box.right <= box.left || box.bottom <= box.top) return true;
    const im_fixed thickness = (im_fixed)((int64_t)(box.right - box.left) * MARK_THICKNESS / MARK_ONE);
    if (mark.mixed) {
        mixed_draw(surface, box, from, to, thickness, argb);
        return true;
    }
    im_path path;
    if (!im_path_init(&path, alloc, IM_FILL_NON_ZERO)) return false;
    bool ok = mark_step(&path, box, from, true);
    if (ok && from < MARK_TURN && to > MARK_TURN) ok = mark_step(&path, box, MARK_TURN, false);
    ok = ok && mark_step(&path, box, to, false);
    if (ok) {
        const im_stroke_style line = {.thickness = thickness, .start_cap = IM_CAP_ROUND, .end_cap = IM_CAP_ROUND,
                                      .dash_cap = IM_CAP_ROUND, .line_join = IM_JOIN_ROUND};
        const im_path_data all = im_path_view(&path);
        ok = im_path_stroke_argb(surface, alloc, &all, &line, argb);
    }
    im_path_destroy(&path);
    return ok;
}

void im_check_square_draw(im_surface *surface, im_rect box, im_fixed radius, im_fixed line, uint32_t fill, uint32_t stroke) {
    const im_radii corners = {radius, radius, radius, radius};
    im_fill_argb(surface, im_inset(box, line / 2), corners, fill); /* the radius is that of the rectangle in the middle of the line */
    im_stroke_argb(surface, box, corners, line, stroke);
}

static im_fixed scaled_value(const im_surface *s, enum im_value_id id) {
    return (im_fixed)(((int64_t)im_value(&s->palette, id)[0] * s->scale + IM_ONE / 2) / IM_ONE);
}

bool im_draw_check_box(im_surface *s, im_rect bounds, im_button_state state,
    bool checked, bool rtl, im_allocator alloc) {
    static const enum im_brush_id fill_checked[4] = {
        IM_BRUSH_CheckBoxCheckBackgroundFillChecked,
        IM_BRUSH_CheckBoxCheckBackgroundFillCheckedPointerOver,
        IM_BRUSH_CheckBoxCheckBackgroundFillCheckedPressed,
        IM_BRUSH_CheckBoxCheckBackgroundFillCheckedDisabled,
    };
    static const enum im_brush_id fill_unchecked[4] = {
        IM_BRUSH_CheckBoxCheckBackgroundFillUnchecked,
        IM_BRUSH_CheckBoxCheckBackgroundFillUncheckedPointerOver,
        IM_BRUSH_CheckBoxCheckBackgroundFillUncheckedPressed,
        IM_BRUSH_CheckBoxCheckBackgroundFillUncheckedDisabled,
    };
    static const enum im_brush_id stroke_checked[4] = {
        IM_BRUSH_CheckBoxCheckBackgroundStrokeChecked,
        IM_BRUSH_CheckBoxCheckBackgroundStrokeCheckedPointerOver,
        IM_BRUSH_CheckBoxCheckBackgroundStrokeCheckedPressed,
        IM_BRUSH_CheckBoxCheckBackgroundStrokeCheckedDisabled,
    };
    static const enum im_brush_id stroke_unchecked[4] = {
        IM_BRUSH_CheckBoxCheckBackgroundStrokeUnchecked,
        IM_BRUSH_CheckBoxCheckBackgroundStrokeUncheckedPointerOver,
        IM_BRUSH_CheckBoxCheckBackgroundStrokeUncheckedPressed,
        IM_BRUSH_CheckBoxCheckBackgroundStrokeUncheckedDisabled,
    };
    static const enum im_brush_id glyph[4] = {
        IM_BRUSH_CheckBoxCheckGlyphForegroundChecked,
        IM_BRUSH_CheckBoxCheckGlyphForegroundCheckedPointerOver,
        IM_BRUSH_CheckBoxCheckGlyphForegroundCheckedPressed,
        IM_BRUSH_CheckBoxCheckGlyphForegroundCheckedDisabled,
    };
    if (!s || (unsigned)state > IM_DISABLED || s->scale <= 0 || s->scale > INT32_MAX / 20) return false;
    im_fixed size = scaled_value(s, IM_VALUE_CheckBoxSize);
    im_fixed radius = scaled_value(s, IM_VALUE_ControlCornerRadius);
    im_fixed thickness = scaled_value(s, IM_VALUE_CheckBoxBorderThickness);
    int64_t x = rtl ? (int64_t)bounds.right - size : bounds.left;
    int64_t y = ((int64_t)bounds.top + bounds.bottom - size) / 2;
    if (x < INT32_MIN || x + size > INT32_MAX || y < INT32_MIN || y + size > INT32_MAX) return false;
    im_rect box = {(im_fixed)x, (im_fixed)y, (im_fixed)(x + size), (im_fixed)(y + size)};
    im_check_square_draw(s, box, radius, thickness, im_brush_over(&s->palette, checked ? fill_checked[state] : fill_unchecked[state], 0, IM_ONE, s->scale),
                         im_brush_over(&s->palette, checked ? stroke_checked[state] : stroke_unchecked[state], 0, IM_ONE, s->scale));
    if (!checked) return true;

    return im_check_mark_draw(s, alloc, box, (im_check_mark){ .to = IM_ONE }, im_brush_over(&s->palette, glyph[state], 0, IM_ONE, s->scale));
}
