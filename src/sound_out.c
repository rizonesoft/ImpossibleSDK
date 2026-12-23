/* Sound out: one thread feeds one device (D07 T01 §12). Commands write down under the mutex what is wanted and
   wake the feeder; only the feeder calls the device and the fill function, and holds no lock while it does. */
#include <impossible/thread.h>
#include <string.h>
#include "sound_internal.h"

#define SECOND 1000000000LL

struct im_sound_out {
    struct im_sound_out *other; /* the next open player */
    const im_sound_device *device;
    void *signal;
    im_thread *thread;
    im_sound_out_fill fill;
    void *context;
    uint32_t rate, channels, frames; /* frames in a buffer */

    im_mutex mutex;
    im_cond opened;
    bool answered, quit;
    im_sound_out_result result;
    im_sound_out_state state;
    uint32_t turn;      /* one more for each new place: what was queued before counts no longer */
    int64_t place;      /* where that turn begins, and the position while nothing plays */
    uint64_t dry;
    /* What the feeder last read from the device, for turn `known`. */
    uint32_t known;
    bool moving;
    int64_t heard, heard_at, queued_to, told;
};

/* Every open player. A call finds its player here and has the player's mutex before it lets go of this one, so
   a player that is closed and freed meanwhile is either still held or no longer found. */
static im_mutex all_mutex;
static im_sound_out *all;

static bool enter(im_sound_out *player) {
    im_mutex_lock(&all_mutex);
    im_sound_out *p = all;
    while (p && p != player) p = p->other;
    if (p) im_mutex_lock(&p->mutex);
    im_mutex_unlock(&all_mutex);
    return p != NULL;
}

/* What only the feeder has. */
typedef struct Feed {
    void *device;
    uint32_t turn;
    int64_t begin; /* the frame that the device's position 0 stands for */
    int64_t next;  /* the frame to fill next */
    int64_t sure;  /* everything before it was heard */
    int64_t moved_at;
    bool running, held, last;
    bool again;    /* opened after a failure and not yet played a buffer */
} Feed;

static int64_t position(im_sound_out *p) {
    if (p->state != IM_SOUND_OUT_PLAYING || p->known != p->turn) return p->place;
    int64_t at = p->heard;
    if (p->moving) {
        int64_t gone = p->device->now_ns()-p->heard_at;
        if (gone > SECOND) gone = SECOND;
        if (gone > 0) at += gone*p->rate/SECOND;
        if (at > p->queued_to) at = p->queued_to;
    }
    if (at < p->told) at = p->told;
    p->told = at;
    return at;
}

/* Another place in another state. */
static void go(im_sound_out *p, im_sound_out_state state, int64_t place) {
    p->state = state;
    p->place = p->told = place;
    p->result = IM_SOUND_OUT_OK;
    p->turn++;
}

static bool changed(im_sound_out *p, const Feed *f) {
    im_mutex_lock(&p->mutex);
    bool is = p->quit || p->turn != f->turn || p->state != IM_SOUND_OUT_PLAYING;
    im_mutex_unlock(&p->mutex);
    return is;
}

/* The state after which nothing more plays, unless a command came first. */
static void settle(im_sound_out *p, const Feed *f, im_sound_out_state state, int64_t place, im_sound_out_result why) {
    im_mutex_lock(&p->mutex);
    if (p->turn == f->turn && p->state == IM_SOUND_OUT_PLAYING) {
        p->state = state;
        p->place = p->told = place;
        p->result = why;
    }
    im_mutex_unlock(&p->mutex);
}

/* Begin at a frame on a device with nothing queued. */
static void begin(Feed *f, int64_t frame) {
    f->begin = f->next = f->sure = frame;
    f->running = f->held = f->last = false;
}

static bool look(im_sound_out *p, Feed *f) {
    int64_t frames;
    if (!p->device->position(f->device,&frames)) return false;
    int64_t heard = f->begin+frames, now = p->device->now_ns();
    if (heard > f->next) heard = f->next;
    uint32_t queued = p->device->queued(f->device);
    if (heard > f->sure || !queued || f->held || !f->running) f->moved_at = now;
    if (heard > f->sure) f->sure = heard;
    if (f->sure-f->begin >= p->frames) f->again = false;
    im_mutex_lock(&p->mutex);
    if (p->turn == f->turn) {
        p->known = f->turn;
        p->heard = f->sure;
        p->heard_at = now;
        p->queued_to = f->next;
        p->moving = !f->held && queued;
        if (p->state == IM_SOUND_OUT_PAUSED && f->held) {
            if (p->told < f->sure) p->told = f->sure;
            p->place = p->told;
        }
    }
    im_mutex_unlock(&p->mutex);
    return now-f->moved_at < SECOND;
}

static void leave(im_sound_out *p, Feed *f) {
    int64_t frames;
    if (p->device->position(f->device,&frames) && f->begin+frames > f->sure && f->begin+frames <= f->next)
        f->sure = f->begin+frames;
    p->device->close(f->device);
    f->device = NULL;
    begin(f,f->sure);
}

/* Fills every free buffer. The first of a run are all filled before one is heard. */
static bool feed(im_sound_out *p, Feed *f) {
    const im_sound_device *d = p->device;
    if (!f->running && !d->hold(f->device,true)) return false;
    while (!f->last && !changed(p,f)) {
        int16_t *samples = d->room(f->device);
        if (!samples) break;
        uint32_t frames = p->fill(p->context,f->next,samples,p->frames);
        if (changed(p,f)) return true; /* it filled what is no longer wanted */
        if (!look(p,f)) return false;
        if (frames < p->frames) f->last = true;
        else frames = p->frames;
        if (!frames) break;
        if (f->running && !d->queued(f->device)) {
            im_mutex_lock(&p->mutex);
            p->dry++;
            im_mutex_unlock(&p->mutex);
        }
        if (!d->write(f->device,frames)) return false;
        f->next += frames;
    }
    if (changed(p,f)) return true;
    if (!f->running || f->held) {
        if (!d->hold(f->device,false)) return false;
        f->running = true;
        f->held = false;
        f->moved_at = d->now_ns();
    }
    return true;
}

static void run(IM_CONTEXT void *context) {
    im_sound_out *p = (im_sound_out *)context;
    const im_sound_device *d = p->device;
    Feed f = {0};
    im_sound_out_result result = d->open(&f.device,p->rate,p->channels,p->frames,p->signal);
    im_mutex_lock(&p->mutex);
    p->answered = true;
    p->result = result;
    im_cond_signal(&p->opened);
    im_mutex_unlock(&p->mutex);
    if (result != IM_SOUND_OUT_OK) return;

    for (;;) {
        im_mutex_lock(&p->mutex);
        bool quit = p->quit;
        uint32_t turn = p->turn;
        im_sound_out_state state = p->state;
        int64_t place = p->place;
        im_mutex_unlock(&p->mutex);
        if (quit) break;
        if (turn != f.turn) {
            if (f.device && f.next != f.begin && !d->empty(f.device)) {
                d->close(f.device);
                f.device = NULL;
            }
            f.turn = turn;
            f.again = false;
            begin(&f,place);
        }
        if (state == IM_SOUND_OUT_PAUSED && f.device && f.running && !f.held) {
            f.held = d->hold(f.device,true);
            if (!f.held || !look(p,&f)) leave(p,&f);
        }
        if (state != IM_SOUND_OUT_PLAYING) {
            d->wait(p->signal,IM_SOUND_FOREVER);
            continue;
        }
        if (!f.device) {
            result = d->open(&f.device,p->rate,p->channels,p->frames,p->signal);
            if (result != IM_SOUND_OUT_OK) {
                f.device = NULL;
                settle(p,&f,IM_SOUND_OUT_LOST,f.sure,result);
                continue;
            }
        }
        bool plays = feed(p,&f);
        if (plays && !f.running) continue; /* a command came before the first was heard */
        if (!plays || !look(p,&f)) {
            leave(p,&f);
            if (f.again) settle(p,&f,IM_SOUND_OUT_LOST,f.sure,IM_SOUND_OUT_FAILED);
            f.again = true;
        } else if (f.last && !d->queued(f.device)) {
            settle(p,&f,IM_SOUND_OUT_ENDED,f.next,IM_SOUND_OUT_OK);
        } else {
            d->wait(p->signal,100);
        }
    }
    if (f.device) d->close(f.device);
}

/* A feeder that cannot be waited for may still run, and what it uses stays. */
static bool release(im_sound_out *p) {
    if (p->thread && im_thread_join(&p->thread) != IM_STATUS_OK) return false;
    if (p->signal) p->device->signal_free(p->signal);
    im_cond_destroy(&p->opened);
    im_mutex_destroy(&p->mutex);
    im_free(p);
    return true;
}

im_sound_out_result im_sound_out_open_on(im_sound_out **player, uint32_t rate, uint32_t channels,
                                         im_sound_out_fill fill, IM_CONTEXT void *context,
                                         const im_sound_device *device) {
    if (!player) return IM_SOUND_OUT_INVALID;
    *player = NULL;
    if (!fill || !channels || channels > 2 || rate < IM_SOUND_OUT_RATE_MIN || rate > IM_SOUND_OUT_RATE_MAX)
        return IM_SOUND_OUT_INVALID;
    im_sound_out *p = (im_sound_out *)im_alloc(sizeof *p);
    if (!p) return IM_SOUND_OUT_NO_MEMORY;
    memset(p,0,sizeof *p);
    p->device = device;
    p->fill = fill;
    p->context = context;
    p->rate = rate;
    p->channels = channels;
    p->frames = rate/IM_SOUND_BUFFERS_A_SECOND;
    p->signal = device->signal_make();
    if (!p->signal || im_thread_start(&p->thread,run,p) != IM_STATUS_OK) {
        release(p);
        return IM_SOUND_OUT_NO_MEMORY;
    }
    im_mutex_lock(&p->mutex);
    while (!p->answered) im_cond_wait(&p->opened,&p->mutex);
    im_sound_out_result result = p->result;
    im_mutex_unlock(&p->mutex);
    if (result != IM_SOUND_OUT_OK) {
        release(p);
        return result;
    }
    im_mutex_lock(&all_mutex);
    p->other = all;
    all = p;
    im_mutex_unlock(&all_mutex);
    *player = p;
    return IM_SOUND_OUT_OK;
}

/* Wakes the feeder before the lock is free, so that a player that is closed meanwhile outlives the call. */
static void done(im_sound_out *p) {
    p->device->wake(p->signal);
    im_mutex_unlock(&p->mutex);
}

im_sound_out_result im_sound_out_play(im_sound_out *p) {
    if (!enter(p)) return IM_SOUND_OUT_INVALID;
    if (p->state == IM_SOUND_OUT_PAUSED) {
        p->moving = false;
        p->state = IM_SOUND_OUT_PLAYING;
    } else if (p->state != IM_SOUND_OUT_PLAYING) {
        go(p,IM_SOUND_OUT_PLAYING,p->state == IM_SOUND_OUT_ENDED ? 0 : p->place);
    }
    done(p);
    return IM_SOUND_OUT_OK;
}

im_sound_out_result im_sound_out_pause(im_sound_out *p) {
    if (!enter(p)) return IM_SOUND_OUT_INVALID;
    if (p->state == IM_SOUND_OUT_PLAYING) {
        p->place = position(p);
        p->state = IM_SOUND_OUT_PAUSED;
    }
    done(p);
    return IM_SOUND_OUT_OK;
}

im_sound_out_result im_sound_out_seek(im_sound_out *p, int64_t frame) {
    if (frame < 0 || frame > IM_SOUND_OUT_FRAME_MAX || !enter(p)) return IM_SOUND_OUT_INVALID;
    im_sound_out_result lost = p->result;
    go(p,p->state == IM_SOUND_OUT_ENDED ? IM_SOUND_OUT_IDLE : p->state,frame);
    p->result = lost;
    done(p);
    return IM_SOUND_OUT_OK;
}

im_sound_out_result im_sound_out_stop(im_sound_out *p) {
    if (!enter(p)) return IM_SOUND_OUT_INVALID;
    go(p,IM_SOUND_OUT_IDLE,0);
    done(p);
    return IM_SOUND_OUT_OK;
}

im_sound_out_result im_sound_out_look(im_sound_out *p, im_sound_out_info *info) {
    if (!info || !enter(p)) return IM_SOUND_OUT_INVALID;
    *info = (im_sound_out_info){p->state,p->result,position(p),p->dry};
    im_mutex_unlock(&p->mutex);
    return IM_SOUND_OUT_OK;
}

im_sound_out_result im_sound_out_close(im_sound_out **player) {
    if (!player || !enter(*player)) return IM_SOUND_OUT_INVALID;
    im_sound_out *p = *player;
    if (im_thread_handle_id(p->thread) == im_thread_id()) {
        im_mutex_unlock(&p->mutex);
        return IM_SOUND_OUT_IN_FILL;
    }
    p->quit = true;
    done(p);
    if (im_thread_join(&p->thread) != IM_STATUS_OK) return IM_SOUND_OUT_FAILED;
    im_mutex_lock(&all_mutex);
    im_sound_out **at = &all;
    while (*at != p) at = &(*at)->other;
    *at = p->other;
    im_mutex_unlock(&all_mutex);
    im_mutex_lock(&p->mutex); /* the last call that found it is over */
    im_mutex_unlock(&p->mutex);
    release(p);
    *player = NULL;
    return IM_SOUND_OUT_OK;
}
