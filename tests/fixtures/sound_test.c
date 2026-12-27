/* Sound out on a device that plays by a clock of its own (D07 T01 §12). It keeps the number of every frame it
   plays. Elsewhere it is the table of src/sound_internal.h; on Windows it stands for winmm below src/sound_win.c,
   whose calls of the system are renamed to these. Time stands still unless a test lets it pass. */
#include <impossible/base.h>
#include <impossible/sound.h>
#include <impossible/thread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../src/sound_internal.h"

#define MS 1000000LL
#define CHECK(is) do { if (!(is)) { printf("FAIL: %s:%d: %s\n",__func__,__LINE__,#is); return 1; } } while (0)
#define CASE(is,a,b,c) do { if (!(is)) { printf("FAIL: %s:%d: %s: %lld %lld %lld\n",__func__,__LINE__,#is, \
    (long long)(a),(long long)(b),(long long)(c)); return 1; } } while (0)

enum { OPEN = 1, WRITE, HOLD, POSITION, EMPTY, MAKE_READY, OPS };
enum { SAMPLES, BYTES, MILLISECONDS, UNITS };
#define RUNS 4096

typedef struct { int16_t *data; uint32_t frames, played; volatile uint32_t *flags; } Queued;

static struct {
    im_mutex m;
    im_cond c;
    int64_t now, until;        /* and when a wait ends */
    int64_t part;              /* of a frame, in 1/1000000000 */
    bool automatic, signal, waiting;
    bool shared;               /* two players have the one signal, so it stays */
    int slow, waking;          /* milliseconds that the next wake takes; how many run */
    /* the device */
    bool open, held, still, keeps, mute;
    uint32_t rate, channels;
    Queued q[8];
    int count;
    int64_t played, total;     /* since emptied; ever */
    int64_t from[RUNS], to[RUNS];
    int runs;
    int least;                 /* the fewest buffers a run began with, unless the sound had ended; -1: one was heard before */
    bool fresh;
    /* faults */
    int fail, after;           /* the call that fails, after so many that do not */
    bool gone;                 /* it goes on failing, and no other opens */
    bool broken;               /* with gone: it still opens */
    int refuse;                /* what an open answers */
    bool deaf, blind;          /* it gives no position while it fails; and none at the next question */
    int64_t never;             /* this frame must not be written, unless it is 0 */
    bool stuck;                /* its buffers cannot be unprepared */
    int no_join;               /* so many joins fail */
    int calls, opens, closes;
    int unit;                  /* what it counts in */
} d;

/* Locks of the test host are made with im_alloc, so this uses none. */
static int allocated, allow = -1;

void *im_alloc(size_t size) {
    int left = __atomic_load_n(&allow,__ATOMIC_RELAXED);
    if (!left) return NULL;
    if (left > 0) __atomic_store_n(&allow,left-1,__ATOMIC_RELAXED);
    __atomic_add_fetch(&allocated,1,__ATOMIC_RELAXED);
    return malloc(size);
}

void im_free(void *block) {
    if (block) __atomic_sub_fetch(&allocated,1,__ATOMIC_RELAXED);
    free(block);
}

static void hear(const Queued *q) {
    const int16_t *at = q->data+(size_t)q->played*d.channels;
    int64_t number = (uint16_t)at[0];
    if (d.channels == 2) number |= (int64_t)(uint16_t)at[1]<<16;
    else if (d.runs && (uint16_t)d.to[d.runs-1] == number) number = d.to[d.runs-1];
    if (d.runs && d.to[d.runs-1] == number) d.to[d.runs-1]++;
    else if (d.runs < RUNS) {
        d.from[d.runs] = number;
        d.to[d.runs++] = number+1;
    }
}

static void finish_first(void) {
    __atomic_or_fetch(d.q[0].flags,1u,__ATOMIC_RELEASE);
    for (int i = 1; i < d.count; i++) d.q[i-1] = d.q[i];
    d.count--;
    d.signal = true;
    im_cond_broadcast(&d.c);
}

/* Holds the lock. */
static void pass(int64_t ns) {
    while (ns > 0) {
        if (!d.open || d.held || d.still || !d.count) {
            d.now += ns;
            d.part = 0;
            return;
        }
        int64_t left = d.q[0].frames-d.q[0].played;
        int64_t need = (left*1000000000LL-d.part+d.rate-1)/d.rate, step = ns < need ? ns : need;
        d.now += step;
        ns -= step;
        d.part += step*d.rate;
        int64_t frames = d.part/1000000000LL;
        if (frames >= left) { frames = left; d.part = 0; }
        else d.part -= frames*1000000000LL;
        if (d.mute) d.q[0].played += (uint32_t)frames;
        else for (int64_t i = 0; i < frames; i++) { hear(&d.q[0]); d.q[0].played++; }
        d.played += frames;
        d.total += frames;
        if (d.q[0].played == d.q[0].frames) finish_first();
    }
}

/* What a call of the device answers. */
static bool works(int call) {
    d.calls++;
    if (d.fail != call) return true;
    if (d.after) { d.after--; return true; }
    d.blind = d.deaf;
    if (!d.gone) d.fail = 0;
    else if (call != OPEN && !d.broken) d.refuse = IM_SOUND_OUT_NO_DEVICE;
    return false;
}

static void lock(void) { im_mutex_lock(&d.m); }
static void unlock(void) { im_mutex_unlock(&d.m); }

static void do_wake(void) {
    lock();
    d.waking++;
    int slow = d.slow;
    d.slow = 0;
    unlock();
    if (slow) im_thread_sleep_ms((uint32_t)slow);
    lock();
    d.waking--;
    d.signal = true;
    im_cond_broadcast(&d.c);
    unlock();
}

static void unused_signal(void) {
    lock();
    if (d.waking) { printf("FAIL: the signal is freed while a call uses it\n"); exit(1); }
    unlock();
}

static void do_wait(uint32_t milliseconds) {
    lock();
    if (d.automatic && !d.signal && d.open && !d.held && !d.still && d.count) {
        int64_t left = d.q[0].frames-d.q[0].played, need = (left*1000000000LL-d.part+d.rate-1)/d.rate;
        pass(need < milliseconds*MS ? need : milliseconds*MS);
    } else if (d.automatic && !d.signal && milliseconds != IM_SOUND_FOREVER) {
        pass(milliseconds*MS);
    } else {
        d.until = milliseconds == IM_SOUND_FOREVER ? INT64_MAX : d.now+milliseconds*MS;
        d.waiting = true;
        im_cond_broadcast(&d.c);
        while (!d.signal && d.now < d.until) im_cond_wait(&d.c,&d.m);
        d.waiting = false;
    }
    d.signal = d.shared;
    unlock();
}

static int64_t do_now(void) {
    lock();
    int64_t now = d.now;
    unlock();
    return now;
}

static int do_open(uint32_t rate, uint32_t channels) {
    lock();
    int result = works(OPEN) ? d.refuse : IM_SOUND_OUT_NO_DEVICE;
    if (!result) {
        if (d.open) { printf("FAIL: two devices at once\n"); exit(1); }
        d.opens++;
        d.open = true;
        d.held = d.still = d.blind = false;
        d.rate = rate;
        d.channels = channels;
        d.count = 0;
        d.played = d.part = 0;
        d.fresh = true;
    }
    unlock();
    return result;
}

static bool do_write(int16_t *data, uint32_t frames, volatile uint32_t *flags) {
    lock();
    bool ok = works(WRITE) && d.open && d.count < 8;
    if (d.never && d.channels == 2 && (int64_t)((uint16_t)data[0]|(uint32_t)(uint16_t)data[1]<<16) == d.never) {
        printf("FAIL: a buffer was queued after the command that threw it away\n");
        exit(1);
    }
    if (ok) d.q[d.count++] = (Queued){data,frames,0,flags};
    unlock();
    return ok;
}

static bool do_hold(bool held) {
    lock();
    bool ok = works(HOLD);
    if (ok) {
        if (!held && d.fresh) {
            if (d.played) d.least = -1;
            else if (d.count < d.least && d.count && d.q[d.count-1].frames == d.rate/50) d.least = d.count;
            d.fresh = false;
        }
        d.held = held;
    }
    unlock();
    return ok;
}

static bool do_position(int64_t *frames) {
    lock();
    bool ok = !d.blind && works(POSITION) && !(d.deaf && d.refuse);
    d.blind = false;
    *frames = d.played;
    unlock();
    return ok;
}

static bool do_empty(void) {
    lock();
    bool ok = works(EMPTY);
    if (!d.keeps) while (d.count) finish_first();
    d.played = d.part = 0;
    d.held = false;
    d.fresh = true;
    unlock();
    return ok;
}

static void do_close(void) {
    lock();
    d.closes++;
    d.open = false;
    unlock();
}

#ifdef _WIN32
#include <windows.h>
#include <mmsystem.h>

HANDLE WINAPI fake_CreateEventW(LPSECURITY_ATTRIBUTES a, BOOL b, BOOL c, LPCWSTR name) {
    (void)a; (void)b; (void)c; (void)name;
    void *signal = im_alloc(1);
    return signal;
}
BOOL WINAPI fake_CloseHandle(HANDLE handle) { unused_signal(); im_free(handle); return TRUE; }
BOOL WINAPI fake_SetEvent(HANDLE handle) { (void)handle; do_wake(); return TRUE; }
DWORD WINAPI fake_WaitForSingleObject(HANDLE handle, DWORD ms) { (void)handle; do_wait(ms); return 0; }
int64_t fake_im_clock_monotonic_ns(void) { return do_now(); }
void fake_im_thread_sleep_ms(uint32_t ms) { lock(); pass(ms*MS); unlock(); }

MMRESULT WINAPI fake_waveOutOpen(LPHWAVEOUT out, UINT id, LPCWAVEFORMATEX f, DWORD_PTR call, DWORD_PTR data, DWORD how) {
    static const MMRESULT names[] = {MMSYSERR_NOERROR,MMSYSERR_NODRIVER,MMSYSERR_ALLOCATED,WAVERR_BADFORMAT,
                                     MMSYSERR_NOMEM,MMSYSERR_ERROR,MMSYSERR_NOTENABLED};
    if (id != WAVE_MAPPER || how != CALLBACK_EVENT || !call || data || f->wFormatTag != WAVE_FORMAT_PCM ||
        f->wBitsPerSample != 16 || f->nBlockAlign != f->nChannels*2 || f->nAvgBytesPerSec != f->nSamplesPerSec*f->nBlockAlign)
        return MMSYSERR_INVALPARAM;
    int result = do_open(f->nSamplesPerSec,f->nChannels);
    if (!result) *out = (HWAVEOUT)&d;
    return names[result];
}
static bool ready(void) { lock(); bool ok = works(MAKE_READY); unlock(); return ok; }
MMRESULT WINAPI fake_waveOutPrepareHeader(HWAVEOUT out, LPWAVEHDR head, UINT size) {
    (void)out;
    if (size != sizeof *head || !ready()) return MMSYSERR_NOMEM;
    head->dwFlags |= WHDR_PREPARED;
    return 0;
}
MMRESULT WINAPI fake_waveOutUnprepareHeader(HWAVEOUT out, LPWAVEHDR head, UINT size) {
    (void)out; (void)size;
    if (d.stuck) return MMSYSERR_NODRIVER;
    head->dwFlags &= ~(DWORD)WHDR_PREPARED;
    return 0;
}
MMRESULT WINAPI fake_waveOutWrite(HWAVEOUT out, LPWAVEHDR head, UINT size) {
    (void)out; (void)size;
    if (!(head->dwFlags & WHDR_PREPARED) || (head->dwFlags & WHDR_DONE)) return WAVERR_UNPREPARED;
    return do_write((int16_t *)head->lpData,head->dwBufferLength/(d.channels*2),(volatile uint32_t *)&head->dwFlags)
        ? 0 : MMSYSERR_NODRIVER;
}
MMRESULT WINAPI fake_waveOutPause(HWAVEOUT out) { (void)out; return do_hold(true) ? 0 : MMSYSERR_NODRIVER; }
MMRESULT WINAPI fake_waveOutRestart(HWAVEOUT out) { (void)out; return do_hold(false) ? 0 : MMSYSERR_NODRIVER; }
MMRESULT WINAPI fake_waveOutReset(HWAVEOUT out) { (void)out; return do_empty() ? 0 : MMSYSERR_NODRIVER; }
MMRESULT WINAPI fake_waveOutGetPosition(HWAVEOUT out, LPMMTIME time, UINT size) {
    int64_t frames;
    (void)out;
    if (size != sizeof *time || time->wType != TIME_SAMPLES || !do_position(&frames)) return MMSYSERR_NODRIVER;
    if (d.unit == BYTES) { time->wType = TIME_BYTES; time->u.cb = (DWORD)(frames*d.channels*2); }
    else if (d.unit == MILLISECONDS) { time->wType = TIME_MS; time->u.ms = (DWORD)(frames*1000/d.rate); }
    else time->u.sample = (DWORD)frames;
    return 0;
}
MMRESULT WINAPI fake_waveOutClose(HWAVEOUT out) {
    (void)out;
    bool plays = d.count;
    do_close();
    return plays ? WAVERR_STILLPLAYING : 0;
}
/* What src/sound_win.c is to the core. */
static const im_sound_device *winmm;
im_sound_out_result test_open_on(im_sound_out **player, uint32_t rate, uint32_t channels, im_sound_out_fill fill,
                                 void *context, const im_sound_device *device) {
    winmm = device;
    return im_sound_out_open_on(player,rate,channels,fill,context,device);
}
#define open_player im_sound_out_open
#else
/* The least that src/sound_win.c does, without Windows. */
typedef struct { uint32_t flags[IM_SOUND_BUFFERS], next, size; bool given[IM_SOUND_BUFFERS]; int16_t samples[]; } Table;

static void *t_make(void) { return im_alloc(1); }
static void t_free(void *signal) { unused_signal(); im_free(signal); }
static void t_wake(void *signal) { (void)signal; do_wake(); }
static void t_wait(void *signal, uint32_t ms) { (void)signal; do_wait(ms); }
static bool t_plays(Table *t, uint32_t i) { return t->given[i] && !(__atomic_load_n(&t->flags[i],__ATOMIC_ACQUIRE) & 1u); }
static uint32_t t_queued(void *v) {
    uint32_t count = 0;
    for (uint32_t i = 0; i < IM_SOUND_BUFFERS; i++) count += t_plays((Table *)v,i);
    return count;
}
static im_sound_out_result t_open(void **v, uint32_t rate, uint32_t channels, uint32_t frames, void *signal) {
    (void)signal;
    Table *t = im_alloc(sizeof *t+(size_t)frames*channels*2*IM_SOUND_BUFFERS);
    if (!t) return IM_SOUND_OUT_NO_MEMORY;
    memset(t,0,sizeof *t);
    t->size = frames*channels;
    int result = do_open(rate,channels);
    if (result) im_free(t);
    else *v = t;
    return (im_sound_out_result)result;
}
static int16_t *t_room(void *v) {
    Table *t = v;
    return t_plays(t,t->next) ? NULL : t->samples+(size_t)t->next*t->size;
}
static bool t_write(void *v, uint32_t frames) {
    Table *t = v;
    t->flags[t->next] = 0;
    t->given[t->next] = do_write(t->samples+(size_t)t->next*t->size,frames,&t->flags[t->next]);
    if (!t->given[t->next]) return false;
    t->next = (t->next+1)%IM_SOUND_BUFFERS;
    return true;
}
static bool t_hold(void *v, bool held) { (void)v; return do_hold(held); }
static bool t_position(void *v, int64_t *frames) { (void)v; return do_position(frames); }
static bool t_empty(void *v) { return do_empty() && !t_queued(v); }
static void *kept; /* by a device that does not give it back */
static void t_close(void *v) {
    do_empty();
    do_close();
    if (!t_queued(v)) im_free(v);
    else kept = v;
}
static const im_sound_device table = {t_make,t_free,t_wake,t_wait,do_now,t_open,t_room,t_write,t_queued,t_hold,t_position,t_empty,t_close};
static im_sound_out_result open_player(im_sound_out **p, uint32_t rate, uint32_t channels, im_sound_out_fill fill, void *context) {
    return im_sound_out_open_on(p,rate,channels,fill,context,&table);
}
#endif

/* src/sound_out.c joins with this one. */
im_status test_join(im_thread **thread) {
    lock();
    bool fails = d.no_join > 0;
    if (fails) d.no_join--;
    unlock();
    return fails ? IM_ERR_NO_RESOURCES : im_thread_join(thread);
}

/* The sound: each frame has its number. */
typedef struct Sound {
    int64_t length;
    uint32_t channels;
    int64_t each, second;  /* how long a fill takes, and one of fifty */
    int fills, too_many;
    im_sound_out **player;
    int does;              /* what the fill function calls */
    im_sound_out_result refused;
    bool closed, late;
    int64_t lag;           /* how far the position was behind when a fill began */
    int at;                /* the fill that gives a command */
} Sound;

static uint32_t numbers(void *context, int64_t first, int16_t *samples, uint32_t frames) {
    Sound *s = context;
    if (__atomic_load_n(&s->closed,__ATOMIC_ACQUIRE)) s->late = true;
    int64_t takes = s->second && s->fills%50 == 49 ? s->second : s->each;
    s->fills++;
    im_sound_out_info info;
    if (s->does == 3) {
        im_sound_out_look(*s->player,&info);
        lock(); int64_t behind = d.total-info.position; unlock();
        if (behind > s->lag) s->lag = behind;
    }
    if (takes) { lock(); pass(takes); unlock(); }
    if (s->does == 4 && s->fills == s->at) {
        lock(); pass(200*MS); d.never = first; unlock(); /* nothing is queued any more */
        if (s->at%2) im_sound_out_stop(*s->player);
        else im_sound_out_seek(*s->player,500000);
    }
    if (s->does == 1) s->refused = im_sound_out_close(s->player);
    if (s->does == 2) {
        im_sound_out_look(*s->player,&info);
        if (s->fills%7 == 0) im_sound_out_seek(*s->player,s->fills*100);
        if (s->fills%31 == 0) im_sound_out_pause(*s->player);
        if (s->fills%31 == 0) im_sound_out_play(*s->player);
    }
    int64_t give = s->length-first;
    if (give > frames) give = frames;
    if (give < 0) give = 0;
    if (!d.mute) for (int64_t i = 0; i < give; i++) {
        samples[i*s->channels] = (int16_t)(uint16_t)(first+i);
        if (s->channels == 2) samples[i*2+1] = (int16_t)(uint16_t)((first+i)>>16);
    }
    return give == frames ? (uint32_t)give+(uint32_t)s->too_many : (uint32_t)give;
}

static im_sound_out *p;
static Sound s;

static void reset(void) {
    im_mutex m = d.m;
    im_cond c = d.c;
    memset(&d,0,sizeof d);
    d.m = m;
    d.c = c;
    d.least = IM_SOUND_BUFFERS;
}

static int start(uint32_t rate, uint32_t channels, int64_t length) {
    reset();
    s = (Sound){.length = length,.channels = channels,.player = &p};
    CHECK(open_player(&p,rate,channels,numbers,&s) == IM_SOUND_OUT_OK && p);
    return 0;
}

/* The feeder has done all it can at this moment. */
static bool settled(void) {
    lock();
    int64_t until = im_clock_monotonic_ns()+10000*MS;
    while ((!d.waiting || d.signal || d.now >= d.until) && im_clock_monotonic_ns() < until) im_cond_wait_ms(&d.c,&d.m,100);
    bool is = d.waiting && !d.signal && d.now < d.until;
    unlock();
    return is;
}

static bool advance(int64_t ms) {
    while (ms--) {
        lock();
        pass(MS);
        im_cond_broadcast(&d.c);
        unlock();
        if (!settled()) return false;
    }
    return true;
}

static im_sound_out_info look(void) {
    im_sound_out_info info = {0};
    im_sound_out_look(p,&info);
    return info;
}

static bool becomes(im_sound_out_state state) {
    int64_t until = im_clock_monotonic_ns()+60000*MS;
    while (look().state != state) {
        if (im_clock_monotonic_ns() > until) return false;
        im_thread_sleep_ms(1);
    }
    return true;
}

static int finish(void) {
    int64_t before = do_now(), real = im_clock_monotonic_ns();
    const bool runs = d.automatic; /* then the clock of the device goes on by itself, also while this thread waits for its turn, and only the real one counts */
    CHECK(im_sound_out_close(&p) == IM_SOUND_OUT_OK && !p);
    CASE((runs || do_now()-before < 1000*MS) && im_clock_monotonic_ns()-real < 1000*MS,do_now()-before,im_clock_monotonic_ns()-real,0);
    CASE(d.opens == d.closes,d.opens,d.closes,0);
    CASE(allocated == 0,allocated,0,0);
    return 0;
}

static int refused(void) {
    reset();
    im_sound_out_info info;
    static const uint32_t bad[][2] = {{7999,1},{192001,1},{0,1},{48000,0},{48000,3},{UINT32_MAX,UINT32_MAX}};
    for (int i = 0; i < 6; i++) {
        p = (im_sound_out *)&s;
        CASE(open_player(&p,bad[i][0],bad[i][1],numbers,&s) == IM_SOUND_OUT_INVALID && !p,i,0,0);
    }
    p = (im_sound_out *)&s;
    CHECK(open_player(&p,48000,2,NULL,&s) == IM_SOUND_OUT_INVALID && !p);
    CHECK(open_player(NULL,48000,2,numbers,&s) == IM_SOUND_OUT_INVALID);
    CHECK(im_sound_out_play(NULL) == IM_SOUND_OUT_INVALID && im_sound_out_pause(NULL) == IM_SOUND_OUT_INVALID);
    CHECK(im_sound_out_stop(NULL) == IM_SOUND_OUT_INVALID && im_sound_out_seek(NULL,0) == IM_SOUND_OUT_INVALID);
    CHECK(im_sound_out_look(NULL,&info) == IM_SOUND_OUT_INVALID);
    CHECK(im_sound_out_close(NULL) == IM_SOUND_OUT_INVALID && im_sound_out_close(&p) == IM_SOUND_OUT_INVALID);
    CHECK(!d.calls && !allocated);
    CHECK(!start(8000,1,100000) && settled());
    int calls = d.calls;
    CHECK(im_sound_out_seek(p,-1) == IM_SOUND_OUT_INVALID && im_sound_out_seek(p,IM_SOUND_OUT_FRAME_MAX+1) == IM_SOUND_OUT_INVALID);
    CHECK(im_sound_out_look(p,NULL) == IM_SOUND_OUT_INVALID && settled() && d.calls == calls);
    CHECK(im_sound_out_seek(p,IM_SOUND_OUT_FRAME_MAX) == IM_SOUND_OUT_OK && look().position == IM_SOUND_OUT_FRAME_MAX);
    CHECK(!finish());
    CHECK(!start(192000,2,100000) && !finish());
    return 0;
}

/* Each refusal of a device has its name, and leaves nothing behind. */
static int named(void) {
    int last = IM_SOUND_OUT_NO_MEMORY;
#ifdef _WIN32
    last = IM_SOUND_OUT_FAILED;
#endif
    for (int refuse = IM_SOUND_OUT_NO_DEVICE; refuse <= last; refuse++) {
        reset();
        d.refuse = refuse;
        p = (im_sound_out *)&s;
        int want = refuse == IM_SOUND_OUT_INVALID ? IM_SOUND_OUT_FAILED : refuse;
        im_sound_out_result result = open_player(&p,48000,2,numbers,&s);
        CASE((int)result == want && !p && !allocated,refuse,result,allocated);
    }
    /* The player, the signal, the thread and, where locks need no memory, the device's buffers. */
#ifdef _WIN32
    int needs = 4;
#else
    int needs = 3;
#endif
    for (int give = 0; give < needs; give++) {
        reset();
        allow = give;
        im_sound_out_result result = open_player(&p,48000,2,numbers,&s);
        allow = -1;
        CASE(result == IM_SOUND_OUT_NO_MEMORY && !p && !allocated && !d.opens,give,result,allocated);
    }
#ifdef _WIN32
    for (int ready = 0; ready < 4; ready++) {
        reset();
        d.fail = MAKE_READY;
        d.after = ready;
        im_sound_out_result result = open_player(&p,48000,2,numbers,&s);
        CASE(result == IM_SOUND_OUT_NO_MEMORY && !p && !allocated && d.opens == 1 && d.closes == 1,ready,result,allocated);
    }
#endif
    return 0;
}

/* Every frame once, in order, for ten minutes, with a fill of 50 ms each second. */
static int steady(void) {
    static const uint32_t kinds[][3] = {{48000,2,600},{44100,2,20},{8000,2,20},{192000,2,10},{11025,2,20}};
    for (int i = 0; i < 5; i++) for (int unit = 0; unit < UNITS; unit++) {
        int64_t length = (int64_t)kinds[i][0]*kinds[i][2]-7;
        if (!i && unit) continue;
        CHECK(!start(kinds[i][0],kinds[i][1],length));
        s.each = 5*MS;
        s.second = 50*MS;
        lock(); d.automatic = true; d.unit = unit; unlock();
        im_sound_out_play(p);
        CASE(becomes(IM_SOUND_OUT_ENDED),i,look().position,look().state);
        CASE(d.runs == 1 && !d.from[0] && d.to[0] == length && d.total == length,i,d.runs,d.total);
        CASE(!look().dry && d.least == IM_SOUND_BUFFERS && look().position == length,i,look().dry,d.least);
        CHECK(!finish());
    }
    return 0;
}

/* Fills that are too slow for good. */
static int slow(void) {
    CHECK(!start(48000,2,48000*10));
    s.each = 30*MS;
    s.does = 3;
    lock(); d.automatic = true; unlock();
    im_sound_out_play(p);
    CHECK(becomes(IM_SOUND_OUT_ENDED));
    CASE(look().dry > 300 && look().dry <= 500,look().dry,0,0);
    CASE(d.runs == 1 && !d.from[0] && d.to[0] == s.length,d.runs,d.to[0],0);
    CASE(s.lag <= 480,s.lag,0,0);
    CHECK(!finish());
    /* A device that goes while a fill runs or soon after, without a last position. */
    for (int kind = 0; kind < 3; kind++) for (int call = WRITE; call <= POSITION; call += POSITION-WRITE)
    for (int after = 140; after < 180; after++) {
        CHECK(!start(48000,2,48000*8));
        s.each = kind == 0 ? 5*MS : kind == 1 ? 30*MS : 50*MS;
        s.second = 50*MS;
        lock(); d.automatic = d.deaf = true; d.fail = call; d.after = after; unlock();
        im_sound_out_play(p);
        CHECK(becomes(IM_SOUND_OUT_ENDED));
        CASE(d.opens == 2 && d.runs <= 2 && d.to[d.runs-1] == s.length,d.opens,d.runs,d.to[1]);
        if (d.runs == 2) CASE(d.from[1] < d.to[0] && d.to[0]-d.from[1] <= 1920+50*48,kind*1000+after,d.to[0],d.from[1]);
        CHECK(!finish());
    }
    CHECK(!start(48000,2,INT64_MAX));
    s.each = 30*MS;
    lock(); d.automatic = true; unlock();
    im_sound_out_play(p);
    while (look().dry < 20) im_thread_yield();
    CHECK(!finish());
    return 0;
}

static int ends(void) {
    static const int lengths[] = {0,1,959,960,961,3839,3840,3841,5000};
    for (int i = 0; i < 9; i++) for (int channels = 1; channels <= 2; channels++) for (int more = 0; more < 2; more++) {
        CHECK(!start(48000,(uint32_t)channels,lengths[i]));
        s.too_many = more*960;
        for (int again = 0; again < 2; again++) {
            im_sound_out_play(p);
            CHECK(settled());
            for (int ms = 0; ms < 130; ms++) {
                bool heard = d.total == (int64_t)lengths[i]*(again+1);
                CASE(look().state == (heard ? IM_SOUND_OUT_ENDED : IM_SOUND_OUT_PLAYING),lengths[i],ms,d.total);
                CHECK(advance(1));
            }
            CASE(look().state == IM_SOUND_OUT_ENDED && look().position == lengths[i],lengths[i],look().position,again);
            CASE(d.total == (int64_t)lengths[i]*(again+1) && d.runs == (lengths[i] ? again+1 : 0),lengths[i],d.total,d.runs);
            CASE(!d.runs || (!d.from[again] && d.to[again] == lengths[i]),d.from[again],d.to[again],again);
            CASE(!look().dry,look().dry,lengths[i],0);
        }
        CHECK(!finish());
    }
    return 0;
}

/* A player in one of the five states, with frames heard before. */
static int bring(int state) {
    CHECK(!start(48000,2,state == IM_SOUND_OUT_ENDED ? 4800 : 1000000));
    if (state == IM_SOUND_OUT_IDLE) return 0;
    im_sound_out_play(p);
    CHECK(settled() && advance(100));
    if (state == IM_SOUND_OUT_PAUSED) im_sound_out_pause(p);
    if (state == IM_SOUND_OUT_LOST) {
        d.fail = WRITE;
        d.gone = true;
    }
    CHECK(settled() && advance(state == IM_SOUND_OUT_LOST ? 30 : 3));
    CASE((int)look().state == state,state,look().state,0);
    CHECK((look().lost != IM_SOUND_OUT_OK) == (state == IM_SOUND_OUT_LOST));
    d.fail = d.refuse = 0;
    d.gone = false;
    return 0;
}

static int states(void) {
    enum { I = IM_SOUND_OUT_IDLE, P = IM_SOUND_OUT_PLAYING, H = IM_SOUND_OUT_PAUSED, E = IM_SOUND_OUT_ENDED, L = IM_SOUND_OUT_LOST };
    /* play, pause, seek and stop in each state */
    static const int then[5][4] = {{P,I,I,I},{P,H,P,I},{P,H,H,I},{P,E,I,I},{P,L,L,I}};
    for (int state = 0; state < 5; state++) for (int command = 0; command < 4; command++) for (int twice = 0; twice < 2; twice++) {
        CHECK(!bring(state));
        int64_t at = look().position, away = state == E ? 2000 : 50000;
        int64_t want = command == 0 && state == E ? 0 : command == 2 ? away : command == 3 ? 0 : at;
        for (int i = 0; i <= twice; i++) {
            if (command == 0) im_sound_out_play(p);
            if (command == 1) im_sound_out_pause(p);
            if (command == 2) im_sound_out_seek(p,away);
            if (command == 3) im_sound_out_stop(p);
            im_sound_out_info now = look();
            CASE((int)now.state == then[state][command],state,command,now.state);
            CASE(now.position == want,state*10+command,now.position,want);
            CASE((now.lost != IM_SOUND_OUT_OK) == (then[state][command] == L),state,command,now.lost);
        }
        CHECK(settled());
        int runs = d.runs;
        int64_t total = d.total, end = runs ? d.to[runs-1] : 0;
        CHECK(advance(60));
        if (then[state][command] == P) {
            /* The same run goes on where no new place was asked for. */
            bool on = command < 2 && (state == P || state == H || (state == L && want == end));
            CASE(d.total-total == 60*48,state,command,d.total-total);
            CASE(d.runs == (on ? runs : runs+1),state*10+command,d.runs,runs);
            CASE(on ? d.to[d.runs-1] == end+60*48 : d.from[d.runs-1] == want,state*10+command,d.from[d.runs-1],want);
            CASE(llabs(look().position-want-60*48) <= 480,state*10+command,look().position,want);
        } else {
            CASE(d.total == total && look().position == want,state*10+command,d.total-total,look().position);
            /* Play begins with the place that was shown, and nothing older. */
            im_sound_out_play(p);
            CHECK(settled() && advance(10));
            int64_t next = then[state][command] == E ? 0 : then[state][command] == H && command != 2 ? end : want;
            int64_t heard = d.runs > runs ? d.from[d.runs-1] : end;
            CASE(heard == next && d.total == total+480,state*10+command,heard,next);
        }
        CHECK(!finish());
    }
    return 0;
}

static uint32_t seed = 1;
static uint32_t any(uint32_t below) {
    seed = seed*1664525u+1013904223u;
    return (uint32_t)(((uint64_t)seed*below)>>32);
}

/* The position against what the device plays. */
static int followed(void) {
    for (int unit = 0; unit < UNITS; unit++) {
    CHECK(!start(48000,2,INT64_MAX));
    lock(); d.unit = unit; unlock();
    int64_t want = 0;
    for (int i = 0; i < 1000; i++) {
        int64_t before = d.total;
        int runs = d.runs;
        switch (any(5)) {
        case 0: case 1: im_sound_out_play(p); break;
        case 2: im_sound_out_pause(p); break;
        case 3: want = any(1u<<30); im_sound_out_seek(p,want); break;
        case 4: if (!any(4)) { want = 0; im_sound_out_stop(p); } break;
        }
        CASE(d.total == before && d.runs == runs,i,d.total-before,0);
        CHECK(settled());
        for (int step = (int)any(60); step--;) {
            before = d.total;
            int64_t shown = look().position;
            CASE(llabs(shown-want) <= 480,i,shown,want);
            CHECK(advance(1));
            want += d.total-before;
            CASE(d.total == before || d.to[d.runs-1] == want,i,d.to[d.runs-1],want);
            CASE(look().position >= shown,i,look().position,shown);
        }
        CASE((look().state == IM_SOUND_OUT_PLAYING) == (d.count > 0 && !d.held),i,d.count,d.held);
    }
    CHECK(!finish());
    }
    return 0;
}

#ifdef _WIN32
/* The counter of a device has 32 bits. */
static int counted(void) {
    for (int unit = 0; unit < MILLISECONDS; unit++) for (int channels = 1; channels <= 2; channels++) {
        int64_t length = (1LL<<32)/(unit == BYTES ? channels*2 : 1)+1000000;
        CHECK(!start(192000,(uint32_t)channels,length));
        lock(); d.mute = d.automatic = true; d.unit = unit; unlock();
        im_sound_out_play(p);
        CHECK(becomes(IM_SOUND_OUT_ENDED));
        CASE(look().position == length && d.total == length && d.opens == 1,unit,look().position,length);
        lock(); d.automatic = false; unlock();
        im_sound_out_play(p);
        CHECK(settled() && advance(100));
        CASE(llabs(look().position-19200) <= 1920,unit,look().position,0);
        CHECK(!finish());
    }
    /* In milliseconds that takes 49 days, so the device is asked without the core. */
    for (int unit = 0; unit < UNITS; unit++) for (int channels = 1; channels <= 2; channels++) {
        CHECK(!start(48000,(uint32_t)channels,960));
        CHECK(!finish());
        void *device, *signal = winmm->signal_make();
        CHECK(winmm->open(&device,48000,(uint32_t)channels,960,signal) == IM_SOUND_OUT_OK);
        lock(); d.unit = unit; d.played = 0; unlock();
        int64_t step = (1LL<<29)*(unit == MILLISECONDS ? 48 : 1), frames = -1;
        for (int again = 0; again < 2; again++) {
            for (int64_t at = 0; at <= 20*step; at += unit == BYTES ? step/channels : step) {
                lock(); d.played = at; unlock();
                CASE(winmm->position(device,&frames) && frames == at,unit,frames,at);
            }
            CHECK(winmm->empty(device) && winmm->position(device,&frames));
            CASE(!frames,unit,frames,again);
        }
        winmm->close(device);
        winmm->signal_free(signal);
    }
    return 0;
}
#endif

/* A device that fails, in the middle of a buffer. */
static int removed(void) {
    for (int call = WRITE; call <= EMPTY; call++) for (int gone = 0; gone < 2; gone++) for (int deaf = 0; deaf < 2; deaf++)
    for (int at = 0; at < 60; at += 7) {
        CHECK(!start(48000,2,1000000));
        im_sound_out_play(p);
        CHECK(settled() && advance(100+at));
        lock();
        d.fail = call;
        d.gone = gone;
        d.deaf = deaf;
        unlock();
        int64_t next = -1;
        if (call == EMPTY) im_sound_out_seek(p,next = 500000);
        if (call == HOLD) { im_sound_out_pause(p); CHECK(settled()); im_sound_out_play(p); }
        CHECK(settled() && advance(300));
        CASE(look().state == (gone ? IM_SOUND_OUT_LOST : IM_SOUND_OUT_PLAYING),call*10+gone,at,look().state);
        CASE(look().lost == (gone ? IM_SOUND_OUT_NO_DEVICE : IM_SOUND_OUT_OK),call*10+gone,at,look().lost);
        CASE(d.opens == (gone ? 1 : 2) && d.closes == 1,call*10+gone,d.opens,d.closes);
        if (gone) {
            /* It is there again. */
            int64_t place = look().position;
            lock();
            d.fail = d.refuse = 0;
            d.gone = d.deaf = false;
            unlock();
            int runs = d.runs;
            im_sound_out_play(p);
            CHECK(look().state == IM_SOUND_OUT_PLAYING && settled() && advance(100));
            CASE(d.runs > runs ? d.from[runs] == place : place == (runs ? d.to[runs-1]-4800 : 0),call,place,d.from[runs]);
        }
        CHECK(look().state == IM_SOUND_OUT_PLAYING);
        CASE(d.runs <= 2,call,d.runs,at);
        if (d.runs == 2 && next < 0) CASE(d.from[1] <= d.to[0] && d.to[0]-d.from[1] <= 1920,call*10+gone,d.to[0],d.from[1]);
        if (next >= 0) CASE(d.runs == 2 && d.from[1] == next,call,d.runs,d.from[1]);
        CASE(d.from[0] == 0 && d.to[d.runs-1] >= 4800,d.from[0],d.to[d.runs-1],0);
        CHECK(!finish());
    }
    /* One that opens and fails at once is not opened for ever. */
    CHECK(!start(48000,2,1000000));
    im_sound_out_play(p);
    CHECK(settled() && advance(100));
    lock(); d.fail = WRITE; d.gone = d.broken = true; unlock();
    CHECK(advance(100));
    CASE(look().state == IM_SOUND_OUT_LOST && look().lost == IM_SOUND_OUT_FAILED && d.opens == 2,look().state,d.opens,look().lost);
    lock(); d.fail = 0; d.gone = d.broken = false; unlock();
    CHECK(!finish());
#ifdef _WIN32
    /* One that does not unprepare its buffers keeps them. */
    CHECK(!start(48000,2,1000000));
    im_sound_out_play(p);
    CHECK(settled() && advance(100));
    d.stuck = true;
    CHECK(im_sound_out_close(&p) == IM_SOUND_OUT_OK && allocated == 1 && d.closes == 1);
    allocated = 0;
#endif
    /* One that stands still with buffers queued. */
    for (int keeps = 0; keeps < 2; keeps++) {
        CHECK(!start(48000,2,1000000));
        im_sound_out_play(p);
        CHECK(settled() && advance(110));
        lock(); d.still = true; d.keeps = keeps; unlock();
        CHECK(advance(980) && d.opens == 1);
        CHECK(advance(320)); /* it is asked at least every 100 ms */
        CASE(d.opens == 2 && look().state == IM_SOUND_OUT_PLAYING,d.opens,look().state,keeps);
        lock(); d.keeps = false; unlock();
        CHECK(advance(100));
        CASE(d.runs == 1 || (d.runs == 2 && d.from[1] <= d.to[0] && d.to[0]-d.from[1] <= 1920),d.runs,d.from[1],d.to[0]);
        CHECK(im_sound_out_close(&p) == IM_SOUND_OUT_OK);
        CASE(d.opens == d.closes && allocated == keeps,keeps,allocated,d.closes);
#ifndef _WIN32
        im_free(kept);
        kept = NULL;
#endif
        allocated = 0;
    }
    return 0;
}

static void commands(void *context) {
    uint32_t mine = (uint32_t)(uintptr_t)context*7919u;
    im_sound_out_info info;
    for (int i = 0; i < 3000; i++) {
        mine = mine*1664525u+1013904223u;
        switch (mine>>29) {
        case 0: case 1: case 2: im_sound_out_play(p); break;
        case 3: im_sound_out_pause(p); break;
        case 4: im_sound_out_seek(p,mine>>8&0xFFFFF); break;
        case 5: im_sound_out_stop(p); break;
        default: im_sound_out_look(p,&info); break;
        }
        if (!(i%16)) im_thread_yield();
    }
}

static void one_play(void *context) { (void)context; im_sound_out_play(p); }

/* Close waits for a call that began before it. */
static int closing(void) {
    CHECK(!start(48000,2,INT64_MAX) && settled());
    lock(); d.slow = 100; unlock();
    im_sound_out *player = p;
    im_thread *thread;
    CHECK(im_thread_start(&thread,one_play,NULL) == IM_STATUS_OK);
    for (;;) {
        lock(); bool in = d.waking; unlock();
        if (in) break;
        im_thread_yield();
    }
    CHECK(im_sound_out_close(&player) == IM_SOUND_OUT_OK && !player);
    CHECK(im_thread_join(&thread) == IM_STATUS_OK && d.opens == d.closes && !allocated);
    /* One that comes later is refused. */
    im_sound_out_info info;
    CHECK(im_sound_out_play(p) == IM_SOUND_OUT_INVALID && im_sound_out_look(p,&info) == IM_SOUND_OUT_INVALID);
    CHECK(im_sound_out_seek(p,0) == IM_SOUND_OUT_INVALID && im_sound_out_close(&p) == IM_SOUND_OUT_INVALID);
    /* Of two players each has its own. */
    im_sound_out *two;
    Sound other = {.length = 960,.channels = 2,.player = &two};
    CHECK(!start(48000,2,960));
    lock(); d.open = false; d.shared = true; unlock(); /* the fixture has one device */
    CHECK(open_player(&two,48000,2,numbers,&other) == IM_SOUND_OUT_OK);
    im_sound_out_seek(p,5);
    CHECK(im_sound_out_look(two,&info) == IM_SOUND_OUT_OK && !info.position && look().position == 5);
    CHECK(im_sound_out_close(&p) == IM_SOUND_OUT_OK && im_sound_out_seek(two,7) == IM_SOUND_OUT_OK);
    CHECK(im_sound_out_close(&two) == IM_SOUND_OUT_OK && !allocated);
    /* A thread that cannot be waited for keeps its player, to be closed again. */
    CHECK(!start(48000,2,960));
    d.no_join = 1;
    player = p;
    /* Its thread runs on and gives back what is its own. */
    CHECK(im_sound_out_close(&p) == IM_SOUND_OUT_FAILED && p == player && __atomic_load_n(&allocated,__ATOMIC_RELAXED));
    CHECK(im_sound_out_look(p,&info) == IM_SOUND_OUT_OK && !finish());
    return 0;
}

static int threads(void) {
    CHECK(!closing());
    /* The fill function throws away what it is about to give. */
    for (int at = 8; at < 10; at++) {
        CHECK(!start(48000,2,1000000));
        s.does = 4;
        s.at = at;
        im_sound_out_play(p);
        CHECK(settled() && advance(120) && s.fills >= at);
        lock(); d.never = 0; unlock();
        if (at%2) im_sound_out_play(p);
        CHECK(settled() && advance(120));
        CASE(d.runs == 2 && d.from[1] == (at%2 ? 0 : 500000),at,d.runs,d.from[1]);
        CHECK(!finish());
    }
    CHECK(!start(48000,2,INT64_MAX));
    s.does = 2;
    lock(); d.automatic = true; unlock();
    im_thread *thread[4];
    int64_t began = im_clock_monotonic_ns();
    for (int i = 0; i < 4; i++) CHECK(im_thread_start(&thread[i],commands,(void *)(uintptr_t)(i+1)) == IM_STATUS_OK);
    for (int i = 0; i < 4; i++) CHECK(im_thread_join(&thread[i]) == IM_STATUS_OK);
    im_sound_out_stop(p);
    im_sound_out_play(p);
    lock(); int64_t total = d.total; unlock();
    for (;;) {
        lock(); bool on = d.total > total+48000; unlock();
        if (on) break;
        CHECK(im_clock_monotonic_ns()-began < 10000*MS);
        im_thread_yield();
    }
    CHECK(im_sound_out_close(&p) == IM_SOUND_OUT_OK && !p);
    __atomic_store_n(&s.closed,true,__ATOMIC_RELEASE);
    im_thread_sleep_ms(50);
    CHECK(!s.late && d.opens == d.closes && !allocated);

    CHECK(!start(48000,2,48000));
    s.does = 1;
    lock(); d.automatic = true; unlock();
    im_sound_out *was = p;
    im_sound_out_play(p);
    CHECK(becomes(IM_SOUND_OUT_ENDED) && p == was && s.refused == IM_SOUND_OUT_IN_FILL);
    CHECK(d.runs == 1 && d.to[0] == 48000);
    CHECK(!finish());
    return 0;
}

static const struct { const char *name; int (*run)(void); } parts[] = {
    {"refused",refused}, {"named",named}, {"steady",steady}, {"slow",slow}, {"ends",ends}, {"states",states},
    {"followed",followed}, {"removed",removed}, {"threads",threads},
#ifdef _WIN32
    {"counted",counted},
#endif
};

int main(int count, char **names) {
    setvbuf(stdout,NULL,_IONBF,0);
    lock(); /* makes both */
    im_cond_wait_ms(&d.c,&d.m,1);
    unlock();
    im_sound_out_play((im_sound_out *)&d); /* and the lock of all players */
    allocated = 0;
    for (size_t i = 0; i < sizeof parts/sizeof *parts; i++) {
        bool wanted = count < 2;
        for (int k = 1; k < count; k++) wanted |= !strcmp(names[k],parts[i].name);
        if (!wanted) continue;
        printf("step: %s\n",parts[i].name);
        if (parts[i].run()) return 1;
    }
    printf("sound_test: OK\n");
    return 0;
}
