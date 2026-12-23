/* Made by tools/make_resample.py. */
#pragma once
#include "mix.h"

/* The places between two zeros of the kernel. */
#define IM_RESAMPLE_STEPS 512u

/* The places from its middle to its end, where it is 0. */
#define IM_RESAMPLE_SIZE 16384u

#ifdef __cplusplus
extern "C" {
#endif

/* One side of the kernel in 2.30 fixed point, from its middle on. */
extern const int32_t im_resample_table[IM_RESAMPLE_SIZE+1];

#ifdef __cplusplus
}
#endif
