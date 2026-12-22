<!-- page: group="Guide" order=7 sources=include/impossible/sound.h,src/sound_out.c,src/sound_win.c,parts/mix/mix.h,parts/mix/mix.c,parts/mix/resample.c reviewed=2026-12-22 -->
# Sound

How do you play a sound? Open a player with a function that fills samples, then tell it to play. A thread of the player calls your function about 80 ms ahead, so the window never waits.

## What does it look like together?

This program plays two notes at once. They are kept at different rates: `im_resample` brings each to the rate of the player and `im_mix` adds them.

```c program=two_notes tier=3
#include <impossible/sound.h>
#include <impossible/thread.h>
#include "mix.h"

enum { RATE = 48000, LOW_RATE = 8000, HIGH_RATE = 44100 };

static int16_t low[LOW_RATE/4], high[HIGH_RATE/4]; /* a quarter of a second each */

/* A triangle that dies away. */
static void note(int16_t *samples, int32_t count, int32_t rate, int32_t pitch) {
    for (int32_t i = 0; i < count; i++) {
        int32_t at = (int32_t)((int64_t)i*pitch*4096/rate)%4096, up = at < 2048 ? at : 4096-at;
        samples[i] = (int16_t)((up-1024)*8*(int64_t)(count-i)/count);
    }
}

static uint32_t fill(IM_CONTEXT void *context, int64_t first, int16_t *samples, uint32_t frames) {
    (void)context;
    int16_t a[1024], b[1024];
    if (first >= RATE/4 || frames > 1024) return 0;
    im_resample(a,frames,RATE,(uint64_t)first,low,LOW_RATE/4,LOW_RATE,1);
    im_resample(b,frames,RATE,(uint64_t)first,high,HIGH_RATE/4,HIGH_RATE,1);
    im_mix_source both[2] = {
        {a,frames,1,IM_MIX_FULL/2,IM_MIX_FULL/4},
        {b,frames,1,IM_MIX_FULL/4,IM_MIX_FULL/2},
    };
    im_mix(samples,frames,2,both,2);
    int64_t left = RATE/4-first;
    return left < frames ? (uint32_t)left : frames;
}

int im_main(void) {
    note(low,LOW_RATE/4,LOW_RATE,440);
    note(high,HIGH_RATE/4,HIGH_RATE,660);
    im_sound_out *player;
    if (im_sound_out_open(&player,RATE,2,fill,NULL) != IM_SOUND_OUT_OK) {
        im_print("no sound\n");
        return 1;
    }
    im_sound_out_play(player);
    im_sound_out_info info;
    do {
        im_thread_sleep_ms(10);
        im_sound_out_look(player,&info);
    } while (info.state == IM_SOUND_OUT_PLAYING);
    im_sound_out_close(&player);
    return info.state == IM_SOUND_OUT_ENDED ? 0 : 1;
}
```

## What may the fill function do?

Write samples and return how many frames it wrote; fewer than asked for end the sound. It runs on another thread, so what it shares with the window needs a lock. It has 20 ms for each 20 ms of sound, and once in a while 50. When it is later than that the sound pauses and goes on without a frame missing, and `dry` in `im_sound_out_info` counts it.

It may give commands and look, but not close its own player: that call answers `IM_SOUND_OUT_IN_FILL`.

## Which calls wait?

`im_sound_out_open` waits for the device and `im_sound_out_close` for a running fill function. A window opens a player from a worker. Play, pause, seek, stop and look return at once.

## What happens without a sound device?

`im_sound_out_open` says why: no device, one that another program holds, or a format it does not play. When a device is pulled out while it plays, the player goes on with the next one and repeats at most 40 ms, plus the time of a fill function that was running just then. When there is none the state is `IM_SOUND_OUT_LOST`, and `im_sound_out_play` tries again from the same place.
