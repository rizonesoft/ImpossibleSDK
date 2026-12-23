/* Adds sources with volume in fixed point (D07 T01 §12). */
#include "mix.h"

bool im_mix(int16_t *out, uint32_t frames, uint32_t channels, const im_mix_source *sources, uint32_t count) {
    if ((!out && frames) || channels < 1 || channels > 2 || count > IM_MIX_SOURCES || (!sources && count)) return false;
    for (uint32_t i = 0; i < count; i++) {
        const im_mix_source *s = &sources[i];
        if (s->channels < 1 || s->channels > 2 || s->left > IM_MIX_LOUDEST || s->right > IM_MIX_LOUDEST ||
            (!s->samples && s->frames)) return false;
    }
    /* One channel is half of both sides: one bit more to round away. */
    int bits = channels == 2 ? 16 : 17;
    for (uint32_t at = 0; at < frames; at++) {
        int64_t side[2] = {0,0};
        for (uint32_t i = 0; i < count; i++) {
            const im_mix_source *s = &sources[i];
            if (at >= s->frames) continue;
            const int16_t *sample = s->samples+(uint64_t)at*s->channels;
            side[0] += (int64_t)sample[0]*s->left;
            side[1] += (int64_t)sample[s->channels-1]*s->right;
        }
        if (channels == 1) side[0] += side[1];
        for (uint32_t c = 0; c < channels; c++) {
            int64_t sum = (side[c]+((int64_t)1<<(bits-1)))>>bits;
            out[(uint64_t)at*channels+c] = (int16_t)(sum > INT16_MAX ? INT16_MAX : sum < INT16_MIN ? INT16_MIN : sum);
        }
    }
    return true;
}
