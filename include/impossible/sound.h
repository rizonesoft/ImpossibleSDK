/* Impossible SDK: sound out through the default device of Windows, with steady buffers. Tier 3.
   A program gives a function that fills samples; a thread of the player calls it ahead of time.
   No command waits for the device, so a window can give them. */
#pragma once

#include <impossible/base.h>
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The slowest and the fastest rate a player takes, in frames a second. */
#define IM_SOUND_OUT_RATE_MIN 8000u
#define IM_SOUND_OUT_RATE_MAX 192000u

/* The last frame a player can be sent to. */
#define IM_SOUND_OUT_FRAME_MAX ((int64_t)1 << 48)

/* The result of a call, and why sound was lost. */
typedef enum im_sound_out_result {
    IM_SOUND_OUT_OK = 0,         /* The call did what it was asked. */
    IM_SOUND_OUT_NO_DEVICE = 1,  /* There is no sound device. */
    IM_SOUND_OUT_IN_USE = 2,     /* Another program holds the device for itself. */
    IM_SOUND_OUT_BAD_FORMAT = 3, /* The device does not play this rate or number of channels. */
    IM_SOUND_OUT_NO_MEMORY = 4,  /* The player, its thread or its buffers could not be made. */
    IM_SOUND_OUT_INVALID = 5,    /* A null argument, or a number outside its limits. */
    IM_SOUND_OUT_FAILED = 6,     /* The device failed in another way, or stands still. */
    IM_SOUND_OUT_IN_FILL = 7     /* A player cannot be closed from its own fill function. */
} im_sound_out_result;

/* What a player does. */
typedef enum im_sound_out_state {
    IM_SOUND_OUT_IDLE = 0,    /* Silent: opened, stopped, or sent elsewhere after the end. */
    IM_SOUND_OUT_PLAYING = 1, /* Sound is heard or about to be. */
    IM_SOUND_OUT_PAUSED = 2,  /* Silent; play goes on where it was. */
    IM_SOUND_OUT_ENDED = 3,   /* The last frame was heard. */
    IM_SOUND_OUT_LOST = 4     /* The device went and no other took over; play tries again. */
} im_sound_out_state;

/* A player's state, all of one moment. */
typedef struct im_sound_out_info {
    im_sound_out_state state;
    im_sound_out_result lost; /* Why, in IM_SOUND_OUT_LOST; otherwise IM_SOUND_OUT_OK. */
    int64_t position;         /* The frame that is heard now, or that play begins with. */
    uint64_t dry;             /* How often the fill function came too late since the player was opened. */
} im_sound_out_info;

/* Writes `frames` frames of 16 bit samples, those of all channels of a frame together, beginning with frame
   `first` of the sound, and returns how many it wrote. Fewer than asked for end the sound. It runs on a thread
   of the player, about 80 ms before the frames are heard, and has 20 ms for each 20 ms of sound; once in a
   while it may take 50. It is asked for the same frames again when a command or a lost device threw them away.
   It may call every function here for its own player except im_sound_out_close. */
typedef uint32_t (*im_sound_out_fill)(IM_CONTEXT void *context, int64_t first, int16_t *samples, uint32_t frames);

/* An opened player. A function that gets another pointer, or a player that was closed, gives
   IM_SOUND_OUT_INVALID. When a device goes while it plays, the default one takes over: nothing is left out, and at
   most 40 ms are heard twice, or 40 ms and the time that a fill function was running just then. */
typedef struct im_sound_out im_sound_out;

/* Opens the default device for `rate` frames a second and one or two channels, silent at frame 0. It waits for
   the device, which can take a tenth of a second or more: a window calls it from a worker. When it fails,
   *player is NULL. */
im_sound_out_result im_sound_out_open(im_sound_out **player, uint32_t rate, uint32_t channels,
                                      im_sound_out_fill fill, IM_CONTEXT void *context);

/* Plays from the position, goes on after a pause, begins again after the end, and tries the device again after
   it was lost. Returns at once. */
im_sound_out_result im_sound_out_play(im_sound_out *player);

/* Holds the sound where it is. Changes nothing unless it plays. Returns at once. */
im_sound_out_result im_sound_out_pause(im_sound_out *player);

/* Goes to a frame from 0 to IM_SOUND_OUT_FRAME_MAX and throws away what was queued. What plays plays on from
   there; what is paused stays so. Returns at once. */
im_sound_out_result im_sound_out_seek(im_sound_out *player, int64_t frame);

/* Ends the sound, throws away what was queued and goes to frame 0. Returns at once. */
im_sound_out_result im_sound_out_stop(im_sound_out *player);

/* Tells the state, the position and what went wrong. Returns at once. */
im_sound_out_result im_sound_out_look(im_sound_out *player, im_sound_out_info *info);

/* Ends the sound, waits for a running fill function, closes the device and frees the player; *player becomes
   NULL. A call for this player that runs on another thread still returns. IM_SOUND_OUT_FAILED means that
   the system could not wait for the thread: *player stays, silent, and can be closed again. */
im_sound_out_result im_sound_out_close(im_sound_out **player);

#ifdef __cplusplus
}
#endif
