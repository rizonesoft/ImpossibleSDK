/* Impossible UI: fixed-point time, splines and interpolation. Portable, and part of no engine. */
#pragma once
#include <stdint.h>
#include "theme.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Unsigned 32-bit wrap-safe elapsed milliseconds since start_ms (valid for elapsed < 2^31 ms). */
uint32_t im_anim_elapsed_ms(uint32_t start_ms, uint32_t now_ms);

/* Evaluate a XAML cubic Bezier KeySpline at exact ratio num / den without pre-quantizing time to 16.16. */
im_fixed im_spline_eval_ratio(im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2, uint32_t num, uint32_t den);

/* Evaluate a cubic Bezier KeySpline with Q30 control points [0, 2^30] at exact ratio num / den, returning Q30 progress. */
int64_t im_spline_eval_q30_ratio(int64_t x1_q30, int64_t y1_q30, int64_t x2_q30, int64_t y2_q30,
                                 uint32_t num, uint32_t den);

/* The first quarter of a sine at exact ratio num / den as Q30 progress: it sets out fast and comes to rest. */
int64_t im_sine_out_q30_ratio(uint32_t num, uint32_t den);

/* Linearly interpolate two 16.16 fixed-point values using a precomputed Q30 progress in [0, 2^30]. */
im_fixed im_lerp_fixed_q30(im_fixed from, im_fixed to, int64_t progress_q30);

/* Interpolate two 16.16 fixed-point values along a cubic Bezier KeySpline at exact ratio num / den using Q30 progress. */
im_fixed im_spline_lerp_fixed_ratio(im_fixed from, im_fixed to, im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2,
                                    uint32_t num, uint32_t den);

/* Evaluate a XAML cubic Bezier KeySpline at 16.16 progress t in [0, IM_ONE]. */
im_fixed im_spline_eval(im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2, im_fixed t);

/* Linearly interpolate two 16.16 fixed-point values at exact ratio num / den without signed overflow. */
im_fixed im_lerp_fixed_ratio(im_fixed from, im_fixed to, uint32_t num, uint32_t den);

/* Linearly interpolate two 16.16 fixed-point values at 16.16 progress in [0, IM_ONE]. */
im_fixed im_lerp_fixed(im_fixed from, im_fixed to, im_fixed progress);

#ifdef __cplusplus
}
#endif
