#pragma once
#include <impossible/base.h>

/* As im_window was: the handle of Windows, and nothing that says so. */
typedef struct im_planted {
    int width;
    void *native;
} im_planted;
