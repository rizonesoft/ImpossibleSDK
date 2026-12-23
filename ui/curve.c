/* Impossible UI: fixed-point time, splines and interpolation. Portable, and part of no engine. */
#include "curve.h"

uint32_t im_anim_elapsed_ms(uint32_t start_ms, uint32_t now_ms) {
    uint32_t delta = now_ms - start_ms;
    if (delta >= 0x80000000u) return 0u;
    return delta;
}

/* Solve B_x(u) = num / den in Q30 [0, 2^30] with Q30 control points and return B_y(u) in Q30. */
int64_t im_spline_eval_q30_ratio(int64_t x1_q30, int64_t y1_q30, int64_t x2_q30, int64_t y2_q30,
                                 uint32_t num, uint32_t den) {
    const int64_t q30 = 1LL << 30;
    if (den == 0u || num >= den) return q30;
    if (num == 0u) return 0;

    int64_t cx1 = x1_q30 < 0 ? 0 : (x1_q30 > q30 ? q30 : x1_q30);
    int64_t cx2 = x2_q30 < 0 ? 0 : (x2_q30 > q30 ? q30 : x2_q30);

    /* Fast path for exact linear identity spline. */
    if (cx1 == y1_q30 && cx2 == y2_q30) {
        return (int64_t)((((uint64_t)num << 30) + ((uint64_t)den >> 1)) / (uint64_t)den);
    }

    uint64_t target = (((uint64_t)num << 30) + ((uint64_t)den >> 1)) / (uint64_t)den;
    if (target >= (uint64_t)q30) return q30;

    uint64_t lo = 0;
    uint64_t hi = (uint64_t)q30;
    for (int i = 0; i < 30; i++) {
        uint64_t u = (lo + hi) >> 1;
        uint64_t om = (uint64_t)q30 - u;
        uint64_t u2 = (u * u) >> 30;
        uint64_t u3 = (u2 * u) >> 30;
        uint64_t om2 = (om * om) >> 30;
        uint64_t c1 = 3ULL * ((om2 * u) >> 30);
        uint64_t c2 = 3ULL * ((om * u2) >> 30);
        uint64_t bx = ((c1 * (uint64_t)cx1 + (1ULL << 29)) >> 30)
                    + ((c2 * (uint64_t)cx2 + (1ULL << 29)) >> 30)
                    + u3;
        if (bx < target) {
            lo = u;
        } else {
            hi = u;
        }
    }

    uint64_t u = (lo + hi) >> 1;
    uint64_t om = (uint64_t)q30 - u;
    uint64_t u2 = (u * u) >> 30;
    uint64_t u3 = (u2 * u) >> 30;
    uint64_t om2 = (om * om) >> 30;
    uint64_t c1 = 3ULL * ((om2 * u) >> 30);
    uint64_t c2 = 3ULL * ((om * u2) >> 30);
    int64_t p1 = (y1_q30 >= 0) ? (int64_t)((c1 * (uint64_t)y1_q30 + (1ULL << 29)) >> 30)
                               : -(int64_t)((c1 * (uint64_t)(-y1_q30) + (1ULL << 29)) >> 30);
    int64_t p2 = (y2_q30 >= 0) ? (int64_t)((c2 * (uint64_t)y2_q30 + (1ULL << 29)) >> 30)
                               : -(int64_t)((c2 * (uint64_t)(-y2_q30) + (1ULL << 29)) >> 30);
    return p1 + p2 + (int64_t)u3;
}

static int64_t spline_eval_q30(im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2, uint32_t num, uint32_t den) {
    return im_spline_eval_q30_ratio((int64_t)x1 << 14, (int64_t)y1 << 14, (int64_t)x2 << 14, (int64_t)y2 << 14, num, den);
}

im_fixed im_lerp_fixed_q30(im_fixed from, im_fixed to, int64_t progress_q30) {
    const int64_t q30 = 1LL << 30;
    if (progress_q30 <= 0) return from;
    if (progress_q30 >= q30) return to;
    int64_t delta = (int64_t)to - (int64_t)from;
    bool neg = delta < 0;
    uint64_t mag = neg ? (uint64_t)(-delta) : (uint64_t)delta;
    uint64_t pq = (uint64_t)progress_q30;
    /* Split mag * pq / 2^30 cleanly so full int32_t span cannot overflow uint64_t. */
    uint64_t hi_part = (mag >> 16) * pq;
    uint64_t lo_part = (mag & 0xFFFFULL) * pq;
    uint64_t total_shifted = (hi_part >> 14) + ((((hi_part & 0x3FFFULL) << 16) + lo_part + (1ULL << 29)) >> 30);
    int64_t step = neg ? -(int64_t)total_shifted : (int64_t)total_shifted;
    return (im_fixed)((int64_t)from + step);
}

im_fixed im_spline_eval_ratio(im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2, uint32_t num, uint32_t den) {
    int64_t by_q30 = spline_eval_q30(x1, y1, x2, y2, num, den);
    if (by_q30 >= 0) {
        return (im_fixed)((by_q30 + (1LL << 13)) >> 14);
    }
    return (im_fixed)-((-by_q30 + (1LL << 13)) >> 14);
}

im_fixed im_spline_lerp_fixed_ratio(im_fixed from, im_fixed to, im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2,
                                    uint32_t num, uint32_t den) {
    int64_t pq = spline_eval_q30(x1, y1, x2, y2, num, den);
    return im_lerp_fixed_q30(from, to, pq);
}

im_fixed im_spline_eval(im_fixed x1, im_fixed y1, im_fixed x2, im_fixed y2, im_fixed t) {
    if (t <= 0) return 0;
    if (t >= IM_ONE) return IM_ONE;
    return im_spline_eval_ratio(x1, y1, x2, y2, (uint32_t)t, (uint32_t)IM_ONE);
}

im_fixed im_lerp_fixed_ratio(im_fixed from, im_fixed to, uint32_t num, uint32_t den) {
    if (den == 0u || num >= den) return to;
    if (num == 0u) return from;
    int64_t delta = (int64_t)to - (int64_t)from;
    bool neg = delta < 0;
    uint64_t mag = neg ? (uint64_t)(-delta) : (uint64_t)delta;
    uint64_t n = (uint64_t)num;
    uint64_t d = (uint64_t)den;
    while (n > 0u && mag > (UINT64_MAX - d) / n) {
        n >>= 1;
        d >>= 1;
        if (d == 0u) return to;
    }
    uint64_t step_u = (mag * n + (d >> 1)) / d;
    int64_t step = neg ? -(int64_t)step_u : (int64_t)step_u;
    return (im_fixed)((int64_t)from + step);
}

im_fixed im_lerp_fixed(im_fixed from, im_fixed to, im_fixed progress) {
    if (progress <= 0) return from;
    if (progress >= IM_ONE) return to;
    return im_lerp_fixed_ratio(from, to, (uint32_t)progress, (uint32_t)IM_ONE);
}

int64_t im_sine_out_q30_ratio(uint32_t num, uint32_t den) {
    const int64_t one = INT64_C(1) << 30;
    if (den == 0u || num >= den) return one;
    /* The series of sin(x * pi / 2) up to the ninth power, which is within 4 millionths. */
    int64_t x = (int64_t)(((uint64_t)num << 30) / den), square = (x * x) >> 30;
    int64_t sum = 5026995 - ((square * 172272) >> 30);
    sum = 85569306 - ((square * sum) >> 30);
    sum = 693598668 - ((square * sum) >> 30);
    sum = 1686629713 - ((square * sum) >> 30);
    sum = (x * sum) >> 30;
    return sum < 0 ? 0 : sum > one ? one : sum;
}
