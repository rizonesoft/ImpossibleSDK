/* The sound device of Windows for src/sound_out.c: winmm's default device and an event that it sets for each
   buffer it is done with (D07 T01 §12). */
#include <impossible/thread.h>
#include <string.h>
#include <windows.h>
#include <mmsystem.h>
#include "sound_internal.h"

typedef struct Device {
    HWAVEOUT out;
    WAVEHDR head[IM_SOUND_BUFFERS];
    bool given[IM_SOUND_BUFFERS]; /* and not taken back */
    uint32_t next;                /* the one after the last given */
    uint32_t rate, bytes;         /* bytes in a frame */
    UINT unit;                    /* what the position is counted in, once it is known */
    DWORD raw;
    uint64_t played;              /* in that unit */
    int16_t samples[];
} Device;

static void *signal_make(void) { return CreateEventW(NULL,FALSE,FALSE,NULL); }
static void signal_free(void *signal) { CloseHandle((HANDLE)signal); }
static void wake(void *signal) { SetEvent((HANDLE)signal); }
static void wait(void *signal, uint32_t milliseconds) {
    WaitForSingleObject((HANDLE)signal,milliseconds == IM_SOUND_FOREVER ? INFINITE : milliseconds);
}

static bool playing(Device *d, uint32_t i) {
    return d->given[i] && !(__atomic_load_n(&d->head[i].dwFlags,__ATOMIC_ACQUIRE) & WHDR_DONE);
}

static uint32_t queued(void *device) {
    uint32_t count = 0;
    for (uint32_t i = 0; i < IM_SOUND_BUFFERS; i++) count += playing((Device *)device,i);
    return count;
}

static void done(void *device) {
    Device *d = (Device *)device;
    waveOutReset(d->out);
    for (int tries = 0; tries < 50 && queued(d); tries++) im_thread_sleep_ms(10);
    bool back = true;
    for (uint32_t i = 0; i < IM_SOUND_BUFFERS; i++)
        if (playing(d,i) || ((d->head[i].dwFlags & WHDR_PREPARED) &&
            waveOutUnprepareHeader(d->out,&d->head[i],sizeof d->head[i]) != MMSYSERR_NOERROR)) back = false;
    /* What it did not give back it may still read. */
    if (waveOutClose(d->out) != WAVERR_STILLPLAYING && back) im_free(d);
}

static im_sound_out_result named(MMRESULT result) {
    switch (result) {
    case MMSYSERR_NOERROR: return IM_SOUND_OUT_OK;
    case MMSYSERR_BADDEVICEID:
    case MMSYSERR_NODRIVER: return IM_SOUND_OUT_NO_DEVICE;
    case MMSYSERR_ALLOCATED: return IM_SOUND_OUT_IN_USE;
    case WAVERR_BADFORMAT: return IM_SOUND_OUT_BAD_FORMAT;
    case MMSYSERR_NOMEM: return IM_SOUND_OUT_NO_MEMORY;
    default: return IM_SOUND_OUT_FAILED;
    }
}

static im_sound_out_result make(void **device, uint32_t rate, uint32_t channels, uint32_t frames, void *signal) {
    uint32_t bytes = channels*2, size = frames*bytes;
    Device *d = (Device *)im_alloc(sizeof *d+(size_t)size*IM_SOUND_BUFFERS);
    if (!d) return IM_SOUND_OUT_NO_MEMORY;
    memset(d,0,sizeof *d);
    d->rate = rate;
    d->bytes = bytes;
    WAVEFORMATEX format = {WAVE_FORMAT_PCM,(WORD)channels,rate,rate*bytes,(WORD)bytes,16,0};
    im_sound_out_result result = named(waveOutOpen(&d->out,WAVE_MAPPER,&format,(DWORD_PTR)signal,0,CALLBACK_EVENT));
    if (result != IM_SOUND_OUT_OK) {
        im_free(d);
        return result;
    }
    for (uint32_t i = 0; i < IM_SOUND_BUFFERS; i++) {
        d->head[i].lpData = (LPSTR)d->samples+(size_t)size*i;
        d->head[i].dwBufferLength = size;
        result = named(waveOutPrepareHeader(d->out,&d->head[i],sizeof d->head[i]));
        if (result != IM_SOUND_OUT_OK) {
            done(d);
            return result;
        }
    }
    *device = d;
    return IM_SOUND_OUT_OK;
}

static int16_t *room(void *device) {
    Device *d = (Device *)device;
    return playing(d,d->next) ? NULL : (int16_t *)d->head[d->next].lpData;
}

static bool give(void *device, uint32_t frames) {
    Device *d = (Device *)device;
    WAVEHDR *head = &d->head[d->next];
    head->dwBufferLength = frames*d->bytes;
    head->dwFlags &= ~(DWORD)WHDR_DONE;
    if (waveOutWrite(d->out,head,sizeof *head) != MMSYSERR_NOERROR) {
        d->given[d->next] = false;
        return false;
    }
    d->given[d->next] = true;
    d->next = (d->next+1)%IM_SOUND_BUFFERS;
    return true;
}

static bool hold(void *device, bool held) {
    HWAVEOUT out = ((Device *)device)->out;
    return (held ? waveOutPause(out) : waveOutRestart(out)) == MMSYSERR_NOERROR;
}

/* A device may answer in bytes or milliseconds though it was asked for samples, and counts in 32 bits. */
static bool position(void *device, int64_t *frames) {
    Device *d = (Device *)device;
    MMTIME time = {0};
    time.wType = TIME_SAMPLES;
    if (waveOutGetPosition(d->out,&time,sizeof time) != MMSYSERR_NOERROR) return false;
    UINT unit = time.wType;
    if ((unit != TIME_SAMPLES && unit != TIME_BYTES && unit != TIME_MS) || (d->unit && d->unit != unit)) return false;
    d->unit = unit;
    DWORD raw = unit == TIME_SAMPLES ? time.u.sample : unit == TIME_BYTES ? time.u.cb : time.u.ms, more = raw-d->raw;
    if (more <= INT32_MAX) {
        d->played += more;
        d->raw = raw;
    }
    *frames = (int64_t)(unit == TIME_BYTES ? d->played/d->bytes : unit == TIME_MS ? d->played*d->rate/1000 : d->played);
    return true;
}

static bool empty(void *device) {
    Device *d = (Device *)device;
    if (waveOutReset(d->out) != MMSYSERR_NOERROR || queued(d)) return false;
    d->raw = 0;
    d->played = 0;
    return true;
}

static const im_sound_device winmm = {
    signal_make, signal_free, wake, wait, im_clock_monotonic_ns,
    make, room, give, queued, hold, position, empty, done,
};

im_sound_out_result im_sound_out_open(im_sound_out **player, uint32_t rate, uint32_t channels,
                                      im_sound_out_fill fill, IM_CONTEXT void *context) {
    return im_sound_out_open_on(player,rate,channels,fill,context,&winmm);
}
