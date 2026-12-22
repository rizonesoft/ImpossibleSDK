/* Impossible SDK: 16 bit sound added up and brought to another rate, in fixed point. Portable and freestanding:
   the fill function of a player (impossible/sound.h) calls it, and everything it reads belongs to the program. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The volume that changes nothing, in 16.16, and the largest. */
#define IM_MIX_FULL 65536u
#define IM_MIX_LOUDEST (16u*IM_MIX_FULL)

/* The most sources in one mix. */
#define IM_MIX_SOURCES 65535u

/* One sound in a mix, from the frame that is heard first on. */
typedef struct im_mix_source {
    const int16_t *samples; /* the samples of all channels of a frame together */
    uint32_t frames;        /* silent after them */
    uint32_t channels;      /* 1 or 2 */
    uint32_t left, right;   /* 16.16, 0 to IM_MIX_LOUDEST; one channel goes to both sides */
} im_mix_source;

/* Adds `count` sources into `frames` frames of one or two channels. For one channel the two sides are halved
   and added. The sum is exact, rounded once and held within 16 bits. False, and `out` is untouched, when a
   number is outside its limits or a pointer is missing. `out` lies apart from the sources. */
bool im_mix(int16_t *out, uint32_t frames, uint32_t channels, const im_mix_source *sources, uint32_t count);

/* The slowest and the fastest rate, in frames a second, and the longest sound to change. */
#define IM_RESAMPLE_RATE_MIN 8000u
#define IM_RESAMPLE_RATE_MAX 192000u
#define IM_RESAMPLE_FRAMES_MAX ((uint64_t)1 << 40)

/* The number of frames that `frames` at in_rate become at out_rate: as many as begin before its end. 0 when a
   number is outside its limits. */
uint64_t im_resample_frames(uint64_t frames, uint32_t in_rate, uint32_t out_rate);

/* Writes `out_frames` frames at out_rate, beginning with frame `first`, of the whole sound `in`, which has
   in_frames frames at in_rate. Any division into pieces gives the same samples. Before its
   first frame there is silence, and from frame im_resample_frames on every sample is 0. False, and `out` is untouched, when a number is outside its limits or a
   pointer is missing. */
bool im_resample(int16_t *out, uint32_t out_frames, uint32_t out_rate, uint64_t first,
                 const int16_t *in, uint64_t in_frames, uint32_t in_rate, uint32_t channels);

#ifdef __cplusplus
}
#endif
