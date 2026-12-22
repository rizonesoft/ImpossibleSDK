/* Impossible SDK: what the feeder in src/sound_out.c needs of a sound device. src/sound_win.c gives it winmm,
   tests/fixtures/sound_test.c a device with a clock of its own. Everything but `wake` is called by one thread. */
#pragma once

#include <impossible/sound.h>
#include <stdbool.h>
#include <stdint.h>

/* 80 ms of sound in four parts. */
#define IM_SOUND_BUFFERS 4u
#define IM_SOUND_BUFFERS_A_SECOND 50u

#define IM_SOUND_FOREVER UINT32_MAX

typedef struct im_sound_device {
    /* A signal that `wake` and a finished buffer set, and that a wait takes back. NULL without memory. */
    void *(*signal_make)(void);
    void (*signal_free)(void *signal);
    void (*wake)(void *signal);
    void (*wait)(void *signal, uint32_t milliseconds);
    int64_t (*now_ns)(void);

    im_sound_out_result (*open)(void **device, uint32_t rate, uint32_t channels, uint32_t frames, void *signal);
    int16_t *(*room)(void *device);                 /* A buffer that nobody plays, or NULL. */
    bool (*write)(void *device, uint32_t frames);   /* Queues the buffer that `room` gave. */
    uint32_t (*queued)(void *device);               /* The buffers not played to their end. */
    bool (*hold)(void *device, bool held);
    bool (*position)(void *device, int64_t *frames); /* Played since it was opened or emptied. */
    bool (*empty)(void *device);                    /* Drops what is queued and counts from 0. */
    void (*close)(void *device);
} im_sound_device;

im_sound_out_result im_sound_out_open_on(im_sound_out **player, uint32_t rate, uint32_t channels,
                                         im_sound_out_fill fill, IM_CONTEXT void *context,
                                         const im_sound_device *device);
