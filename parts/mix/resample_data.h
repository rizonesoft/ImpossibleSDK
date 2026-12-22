/* Made by tools/make_resample.py. */
#pragma once
#include "mix.h"

#define IM_RESAMPLE_STEPS 512u
#define IM_RESAMPLE_SIZE 16384u

extern const int32_t im_resample_table[IM_RESAMPLE_SIZE+1];
