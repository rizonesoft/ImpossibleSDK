/* Another rate through a windowed sinc (D07 T01 §12). Each frame is computed from the whole sound by its number
   alone, so pieces fit without a trace. The table has the kernel at IM_RESAMPLE_STEPS places between two of its
   zeros; tools/make_resample.py makes it. */
#include "resample_data.h"

static bool rates(uint32_t in, uint32_t out) {
    return in >= IM_RESAMPLE_RATE_MIN && in <= IM_RESAMPLE_RATE_MAX && out >= IM_RESAMPLE_RATE_MIN && out <= IM_RESAMPLE_RATE_MAX;
}

uint64_t im_resample_frames(uint64_t frames, uint32_t in_rate, uint32_t out_rate) {
    if (!rates(in_rate,out_rate) || frames > IM_RESAMPLE_FRAMES_MAX) return 0;
    return (frames*out_rate+in_rate-1)/in_rate;
}

/* The kernel at a place in 32.32 table steps. */
static int64_t kernel(uint64_t place) {
    uint32_t i = (uint32_t)(place>>32);
    if (i >= IM_RESAMPLE_SIZE) return 0;
    int64_t a = im_resample_table[i], b = im_resample_table[i+1];
    return a+(((b-a)*(int64_t)((uint32_t)place>>16))>>16);
}

bool im_resample(int16_t *out, uint32_t out_frames, uint32_t out_rate, uint64_t first,
                 const int16_t *in, uint64_t in_frames, uint32_t in_rate, uint32_t channels) {
    if ((!out && out_frames) || (!in && in_frames) || !rates(in_rate,out_rate) || channels < 1 || channels > 2 ||
        in_frames > IM_RESAMPLE_FRAMES_MAX || first > 32*IM_RESAMPLE_FRAMES_MAX) return false;
    /* The kernel spans zeros of the slower rate, so that nothing above its half is left. */
    uint32_t most = in_rate > out_rate ? in_rate : out_rate;
    uint64_t step = (((uint64_t)out_rate*IM_RESAMPLE_STEPS)<<32)/most;
    uint64_t end = im_resample_frames(in_frames,in_rate,out_rate);
    for (uint32_t n = 0; n < out_frames; n++) {
        if (first+n >= end) {
            for (uint64_t k = (uint64_t)n*channels; k < (uint64_t)out_frames*channels; k++) out[k] = 0;
            break;
        }
        uint64_t place = (first+n)*in_rate, middle = place/out_rate, rest = place%out_rate;
        int64_t sum[2] = {0,0};
        if (in_rate == out_rate) {
            for (uint32_t c = 0; c < channels; c++) sum[c] = in[middle*channels+c];
        } else {
            /* Back from the frame at or before this place, and on from the one after it. */
            uint64_t back = ((rest*IM_RESAMPLE_STEPS)<<32)/most, on = step-back;
            for (uint64_t i = middle, at = back; at < (uint64_t)IM_RESAMPLE_SIZE<<32; i--, at += step) {
                if (i < in_frames) for (uint32_t c = 0; c < channels; c++) sum[c] += kernel(at)*in[i*channels+c];
                if (!i) break;
            }
            for (uint64_t i = middle+1, at = on; i < in_frames && at < (uint64_t)IM_RESAMPLE_SIZE<<32; i++, at += step)
                for (uint32_t c = 0; c < channels; c++) sum[c] += kernel(at)*in[i*channels+c];
            for (uint32_t c = 0; c < channels; c++) {
                if (in_rate > out_rate) sum[c] = (sum[c]>>14)*out_rate/in_rate;
                else sum[c] >>= 14;
                sum[c] = (sum[c]+((int64_t)1<<15))>>16;
            }
        }
        for (uint32_t c = 0; c < channels; c++)
            out[(uint64_t)n*channels+c] = (int16_t)(sum[c] > INT16_MAX ? INT16_MAX : sum[c] < INT16_MIN ? INT16_MIN : sum[c]);
    }
    return true;
}
