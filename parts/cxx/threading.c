/* External threading primitives for libc++ (D09 T01 §4).
   Zero Windows headers: on _WIN32 uses only Tier 0 kernel32.dll imports from abi/tiers.json.
   All state-machine logic (ownership, recursion depth, self-join, deadline chunking, trampoline
   lifetime) is shared between the Windows target build and the native POSIX ThreadSanitizer build. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <time.h>
#include <impossible/base.h>
#include "threading_abi.h"

#ifdef _WIN32
#define IM_EPERM     1
#define IM_EAGAIN    11
#define IM_ENOMEM    12
#define IM_EBUSY     16
#define IM_EINVAL    22
#define IM_EDEADLK   36
#define IM_ETIMEDOUT 138
#else
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdlib.h>
#include <unistd.h>
#define IM_EPERM     EPERM
#define IM_EAGAIN    EAGAIN
#define IM_ENOMEM    ENOMEM
#define IM_EBUSY     EBUSY
#define IM_EINVAL    EINVAL
#define IM_EDEADLK   EDEADLK
#define IM_ETIMEDOUT ETIMEDOUT
#endif

#define IM_WAIT_OK      0
#define IM_WAIT_TIMEOUT 1
#define IM_WAIT_ERROR   2

#define IM_MS_CHUNK_MAX 0xFFFFFFFEULL
#define IM_WIN_INFINITE 0xFFFFFFFFu

/* -------------------------------------------------------------------------- */
/* Optional test-only fault-injection seam (not compiled in production)       */
/* -------------------------------------------------------------------------- */
#ifdef IM_THREADING_TEST_HOOKS
typedef struct im_thread_hooks {
    bool fail_alloc;
    bool fail_create;
    bool fail_wait;
    bool fail_close;
    bool override_unix_ns;
    int64_t fake_unix_ns;
    bool override_mono_ns;
    int64_t fake_mono_ns;
    bool override_target_tid;
    uint32_t fake_target_tid;
    int sleep_calls;
    uint32_t last_sleep_ms;
    int cond_wait_calls;
    uint32_t last_cond_wait_ms;
    bool force_cond_chunk_timeout_then_advance;
} im_thread_hooks;

extern im_thread_hooks g_im_thread_hooks;
#endif

/* -------------------------------------------------------------------------- */
/* Thin OS backend (Windows Tier 0 kernel32.dll vs POSIX TSan host)           */
/* -------------------------------------------------------------------------- */
#ifdef _WIN32

typedef void *im_win_handle;
typedef unsigned long im_win_dword;
typedef int im_win_bool;
typedef unsigned char im_win_boolean;
typedef struct { im_win_dword lo; im_win_dword hi; } im_win_filetime;
typedef struct { long long quad; } im_win_large_int;

typedef im_win_bool (*im_win_init_once_fn)(uintptr_t *, void *, void **);
typedef im_win_dword (*im_win_thread_fn)(void *);
typedef void (*im_win_fls_fn)(void *);

__declspec(dllimport) void AcquireSRWLockExclusive(void **lock);
__declspec(dllimport) im_win_boolean TryAcquireSRWLockExclusive(void **lock);
__declspec(dllimport) void ReleaseSRWLockExclusive(void **lock);
__declspec(dllimport) im_win_bool SleepConditionVariableSRW(void **cv, void **lock, im_win_dword ms, im_win_dword flags);
__declspec(dllimport) void WakeConditionVariable(void **cv);
__declspec(dllimport) void WakeAllConditionVariable(void **cv);
__declspec(dllimport) im_win_bool InitOnceExecuteOnce(uintptr_t *once, im_win_init_once_fn fn, void *param, void **ctx);
__declspec(dllimport) im_win_handle CreateThread(void *sec, size_t stack, im_win_thread_fn fn, void *param, im_win_dword flags, im_win_dword *tid);
__declspec(dllimport) im_win_dword WaitForSingleObject(im_win_handle h, im_win_dword ms);
__declspec(dllimport) im_win_bool CloseHandle(im_win_handle h);
__declspec(dllimport) im_win_dword GetCurrentThreadId(void);
__declspec(dllimport) im_win_dword GetThreadId(im_win_handle h);
__declspec(dllimport) im_win_bool SwitchToThread(void);
__declspec(dllimport) void Sleep(im_win_dword ms);
__declspec(dllimport) im_win_dword GetLastError(void);
__declspec(dllimport) void GetSystemTimeAsFileTime(im_win_filetime *ft);
__declspec(dllimport) im_win_bool QueryPerformanceCounter(im_win_large_int *cnt);
__declspec(dllimport) im_win_bool QueryPerformanceFrequency(im_win_large_int *freq);
__declspec(dllimport) im_win_dword FlsAlloc(im_win_fls_fn cb);
__declspec(dllimport) void *FlsGetValue(im_win_dword idx);
__declspec(dllimport) im_win_bool FlsSetValue(im_win_dword idx, void *val);

#define IM_WIN_WAIT_OBJECT_0  0x00000000u
#define IM_WIN_WAIT_TIMEOUT   0x00000102u
#define IM_WIN_ERROR_TIMEOUT  1460u
#define IM_WIN_FLS_INVALID    0xFFFFFFFFu

static void im_os_lock(void **slot) { AcquireSRWLockExclusive(slot); }
static bool im_os_trylock(void **slot) { return TryAcquireSRWLockExclusive(slot) != 0; }
static void im_os_unlock(void **slot) { ReleaseSRWLockExclusive(slot); }
static void im_os_mutex_destroy(void **slot) { (void)slot; }

static void im_os_cond_signal(void **cv) { WakeConditionVariable(cv); }
static void im_os_cond_broadcast(void **cv) { WakeAllConditionVariable(cv); }
static void im_os_cond_destroy(void **cv) { (void)cv; }

static int im_os_cond_wait_ms(void **cv, void **lock, uint32_t ms) {
    if (SleepConditionVariableSRW(cv, lock, (im_win_dword)ms, 0u) != 0) {
        return IM_WAIT_OK;
    }
    im_win_dword err = GetLastError();
    return (err == IM_WIN_ERROR_TIMEOUT) ? IM_WAIT_TIMEOUT : IM_WAIT_ERROR;
}

static im_win_bool im_win_once_trampoline(uintptr_t *once, void *param, void **ctx) {
    (void)once;
    (void)ctx;
    void (*fn)(void) = (void (*)(void))param;
    fn();
    return 1;
}

static int im_os_once(uintptr_t *flag, void (*fn)(void)) {
    return InitOnceExecuteOnce(flag, im_win_once_trampoline, (void *)fn, NULL) != 0 ? 0 : IM_EINVAL;
}

static uint32_t im_os_current_tid(void) { return (uint32_t)GetCurrentThreadId(); }

static uint32_t im_os_thread_tid(uintptr_t h) {
    if (h == 0) return 0;
    return (uint32_t)GetThreadId((im_win_handle)h);
}

static int im_os_thread_wait(uintptr_t h, uint32_t ms) {
    im_win_dword r = WaitForSingleObject((im_win_handle)h, (im_win_dword)ms);
    if (r == IM_WIN_WAIT_OBJECT_0) return IM_WAIT_OK;
    if (r == IM_WIN_WAIT_TIMEOUT) return IM_WAIT_TIMEOUT;
    return IM_WAIT_ERROR;
}

static bool im_os_thread_close(uintptr_t h) {
    return CloseHandle((im_win_handle)h) != 0;
}

static void im_os_yield(void) { (void)SwitchToThread(); }
static void im_os_sleep_ms(uint32_t ms) { Sleep((im_win_dword)ms); }

static int64_t im_os_now_unix_ns(void) {
    im_win_filetime ft;
    GetSystemTimeAsFileTime(&ft);
    uint64_t t100 = ((uint64_t)ft.hi << 32) | (uint64_t)ft.lo;
    /* 1601-01-01 to 1970-01-01 in 100ns ticks. */
    const uint64_t epoch_diff = 116444736000000000ULL;
    if (t100 <= epoch_diff) return 0;
    uint64_t since_epoch = t100 - epoch_diff;
    return (int64_t)(since_epoch * 100ULL);
}

static int64_t im_os_now_mono_ns(void) {
    im_win_large_int cnt, freq;
    if (!QueryPerformanceCounter(&cnt) || !QueryPerformanceFrequency(&freq) || freq.quad <= 0) {
        return im_os_now_unix_ns();
    }
    int64_t sec = cnt.quad / freq.quad;
    int64_t rem = cnt.quad % freq.quad;
    return sec * 1000000000LL + (rem * 1000000000LL) / freq.quad;
}

static int im_os_tls_create(uint32_t *key, void (*at_exit)(void *)) {
    im_win_dword idx = FlsAlloc(at_exit);
    if (idx == IM_WIN_FLS_INVALID) return IM_EAGAIN;
    *key = (uint32_t)idx;
    return 0;
}

static void *im_os_tls_get(uint32_t key) { return FlsGetValue((im_win_dword)key); }
static int im_os_tls_set(uint32_t key, void *val) { return FlsSetValue((im_win_dword)key, val) != 0 ? 0 : IM_EINVAL; }

typedef struct im_thread_start {
    void *(*fn)(void *);
    void *arg;
} im_thread_start;

static im_win_dword im_win_thread_trampoline(void *raw) {
    im_thread_start *st = (im_thread_start *)raw;
    void *(*fn)(void *) = st->fn;
    void *arg = st->arg;
    im_free(st);
    (void)fn(arg);
    return 0u;
}

static int im_os_thread_spawn(uintptr_t *out_h, im_thread_start *st) {
    im_win_handle h = CreateThread(NULL, 0, im_win_thread_trampoline, st, 0u, NULL);
    if (!h) return IM_EAGAIN;
    *out_h = (uintptr_t)h;
    return 0;
}

#else /* POSIX native host backend for ThreadSanitizer verification */

static pthread_mutex_t im_posix_init_mu = PTHREAD_MUTEX_INITIALIZER;
static uint32_t im_posix_next_tid = 1u;
static _Thread_local uint32_t im_posix_self_tid = 0u;

static uint32_t im_os_current_tid(void) {
    if (im_posix_self_tid == 0u) {
        im_posix_self_tid = __atomic_fetch_add(&im_posix_next_tid, 1u, __ATOMIC_RELAXED);
    }
    return im_posix_self_tid;
}

static pthread_mutex_t *im_posix_mutex(void **slot) {
    pthread_mutex_t *pm = (pthread_mutex_t *)__atomic_load_n(slot, __ATOMIC_ACQUIRE);
    if (pm) return pm;
    pthread_mutex_lock(&im_posix_init_mu);
    pm = (pthread_mutex_t *)__atomic_load_n(slot, __ATOMIC_RELAXED);
    if (!pm) {
        pm = (pthread_mutex_t *)calloc(1, sizeof(*pm));
        if (pm) {
            pthread_mutex_init(pm, NULL);
            __atomic_store_n(slot, pm, __ATOMIC_RELEASE);
        }
    }
    pthread_mutex_unlock(&im_posix_init_mu);
    return pm;
}

static pthread_cond_t *im_posix_cond(void **slot) {
    pthread_cond_t *pc = (pthread_cond_t *)__atomic_load_n(slot, __ATOMIC_ACQUIRE);
    if (pc) return pc;
    pthread_mutex_lock(&im_posix_init_mu);
    pc = (pthread_cond_t *)__atomic_load_n(slot, __ATOMIC_RELAXED);
    if (!pc) {
        pc = (pthread_cond_t *)calloc(1, sizeof(*pc));
        if (pc) {
            pthread_cond_init(pc, NULL);
            __atomic_store_n(slot, pc, __ATOMIC_RELEASE);
        }
    }
    pthread_mutex_unlock(&im_posix_init_mu);
    return pc;
}

static void im_os_lock(void **slot) { pthread_mutex_lock(im_posix_mutex(slot)); }
static bool im_os_trylock(void **slot) { return pthread_mutex_trylock(im_posix_mutex(slot)) == 0; }
static void im_os_unlock(void **slot) { pthread_mutex_unlock(im_posix_mutex(slot)); }

static void im_os_mutex_destroy(void **slot) {
    pthread_mutex_t *pm = (pthread_mutex_t *)__atomic_exchange_n(slot, NULL, __ATOMIC_ACQ_REL);
    if (pm) {
        pthread_mutex_destroy(pm);
        free(pm);
    }
}

static void im_os_cond_signal(void **cv) { pthread_cond_signal(im_posix_cond(cv)); }
static void im_os_cond_broadcast(void **cv) { pthread_cond_broadcast(im_posix_cond(cv)); }

static void im_os_cond_destroy(void **cv) {
    pthread_cond_t *pc = (pthread_cond_t *)__atomic_exchange_n(cv, NULL, __ATOMIC_ACQ_REL);
    if (pc) {
        pthread_cond_destroy(pc);
        free(pc);
    }
}

static int64_t im_os_now_unix_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

static int64_t im_os_now_mono_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

static int im_os_cond_wait_ms(void **cv, void **lock, uint32_t ms) {
    pthread_cond_t *pc = im_posix_cond(cv);
    pthread_mutex_t *pm = im_posix_mutex(lock);
    if (ms == IM_WIN_INFINITE) {
        return pthread_cond_wait(pc, pm) == 0 ? IM_WAIT_OK : IM_WAIT_ERROR;
    }
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    uint64_t ns = (uint64_t)ts.tv_nsec + (uint64_t)ms * 1000000ULL;
    ts.tv_sec += (time_t)(ns / 1000000000ULL);
    ts.tv_nsec = (long)(ns % 1000000000ULL);
    int r = pthread_cond_timedwait(pc, pm, &ts);
    if (r == 0) return IM_WAIT_OK;
    if (r == ETIMEDOUT) return IM_WAIT_TIMEOUT;
    return IM_WAIT_ERROR;
}

static pthread_mutex_t im_posix_once_mu = PTHREAD_MUTEX_INITIALIZER;
static int im_os_once(uintptr_t *flag, void (*fn)(void)) {
    if (__atomic_load_n(flag, __ATOMIC_ACQUIRE) == 2u) return 0;
    pthread_mutex_lock(&im_posix_once_mu);
    if (__atomic_load_n(flag, __ATOMIC_RELAXED) != 2u) {
        fn();
        __atomic_store_n(flag, 2u, __ATOMIC_RELEASE);
    }
    pthread_mutex_unlock(&im_posix_once_mu);
    return 0;
}

typedef struct im_posix_thread {
    pthread_t pt;
    pthread_mutex_t mu;
    pthread_cond_t cv;
    uint32_t tid;
    bool tid_ready;
    bool done;
    bool joined;
    bool detached;
    void *(*fn)(void *);
    void *arg;
} im_posix_thread;

typedef struct im_thread_start {
    void *(*fn)(void *);
    void *arg;
    im_posix_thread *pt_box;
} im_thread_start;

static void *im_posix_thread_trampoline(void *raw) {
    im_thread_start *st = (im_thread_start *)raw;
    void *(*fn)(void *) = st->fn;
    void *arg = st->arg;
    im_posix_thread *box = st->pt_box;
    im_free(st);

    uint32_t self = im_os_current_tid();
    pthread_mutex_lock(&box->mu);
    box->tid = self;
    box->tid_ready = true;
    pthread_cond_broadcast(&box->cv);
    pthread_mutex_unlock(&box->mu);

    (void)fn(arg);

    pthread_mutex_lock(&box->mu);
    box->done = true;
    bool should_free = box->detached;
    pthread_cond_broadcast(&box->cv);
    pthread_mutex_unlock(&box->mu);
    if (should_free) {
        pthread_cond_destroy(&box->cv);
        pthread_mutex_destroy(&box->mu);
        free(box);
    }
    return NULL;
}

static int im_os_thread_spawn(uintptr_t *out_h, im_thread_start *st) {
    im_posix_thread *box = (im_posix_thread *)calloc(1, sizeof(*box));
    if (!box) return IM_ENOMEM;
    pthread_mutex_init(&box->mu, NULL);
    pthread_cond_init(&box->cv, NULL);
    st->pt_box = box;
    if (pthread_create(&box->pt, NULL, im_posix_thread_trampoline, st) != 0) {
        pthread_cond_destroy(&box->cv);
        pthread_mutex_destroy(&box->mu);
        free(box);
        return IM_EAGAIN;
    }
    *out_h = (uintptr_t)box;
    return 0;
}

static uint32_t im_os_thread_tid(uintptr_t h) {
    if (h == 0) return 0;
    im_posix_thread *box = (im_posix_thread *)h;
    pthread_mutex_lock(&box->mu);
    while (!box->tid_ready) pthread_cond_wait(&box->cv, &box->mu);
    uint32_t tid = box->tid;
    pthread_mutex_unlock(&box->mu);
    return tid;
}

static int im_os_thread_wait(uintptr_t h, uint32_t ms) {
    im_posix_thread *box = (im_posix_thread *)h;
    if (box->joined) return IM_WAIT_OK;
    if (ms == 0u) {
        pthread_mutex_lock(&box->mu);
        bool done = box->done;
        pthread_mutex_unlock(&box->mu);
        if (!done) return IM_WAIT_TIMEOUT;
        if (pthread_join(box->pt, NULL) != 0) return IM_WAIT_ERROR;
        box->joined = true;
        return IM_WAIT_OK;
    }
    if (pthread_join(box->pt, NULL) != 0) return IM_WAIT_ERROR;
    box->joined = true;
    return IM_WAIT_OK;
}

static bool im_os_thread_close(uintptr_t h) {
    im_posix_thread *box = (im_posix_thread *)h;
    if (box->joined) {
        pthread_cond_destroy(&box->cv);
        pthread_mutex_destroy(&box->mu);
        free(box);
        return true;
    }
    /* Detach path: mark detached; if already finished, reclaim now, else thread reclaims at exit. */
    pthread_detach(box->pt);
    pthread_mutex_lock(&box->mu);
    box->detached = true;
    bool should_free = box->done;
    pthread_mutex_unlock(&box->mu);
    if (should_free) {
        pthread_cond_destroy(&box->cv);
        pthread_mutex_destroy(&box->mu);
        free(box);
    }
    return true;
}

static void im_os_yield(void) { sched_yield(); }
static void im_os_sleep_ms(uint32_t ms) { usleep((useconds_t)ms * 1000u); }

static pthread_key_t im_posix_tls_keys[1024];
static uint32_t im_posix_tls_count = 0u;
static pthread_mutex_t im_posix_tls_mu = PTHREAD_MUTEX_INITIALIZER;

static int im_os_tls_create(uint32_t *key, void (*at_exit)(void *)) {
    pthread_mutex_lock(&im_posix_tls_mu);
    if (im_posix_tls_count >= 1024u) {
        pthread_mutex_unlock(&im_posix_tls_mu);
        return IM_EAGAIN;
    }
    pthread_key_t pk;
    if (pthread_key_create(&pk, at_exit) != 0) {
        pthread_mutex_unlock(&im_posix_tls_mu);
        return IM_EAGAIN;
    }
    uint32_t idx = im_posix_tls_count++;
    im_posix_tls_keys[idx] = pk;
    pthread_mutex_unlock(&im_posix_tls_mu);
    *key = idx;
    return 0;
}

static void *im_os_tls_get(uint32_t key) {
    if (key >= __atomic_load_n(&im_posix_tls_count, __ATOMIC_ACQUIRE)) return NULL;
    return pthread_getspecific(im_posix_tls_keys[key]);
}

static int im_os_tls_set(uint32_t key, void *val) {
    if (key >= __atomic_load_n(&im_posix_tls_count, __ATOMIC_ACQUIRE)) return IM_EINVAL;
    return pthread_setspecific(im_posix_tls_keys[key], val) == 0 ? 0 : IM_EINVAL;
}

#endif /* _WIN32 */

/* -------------------------------------------------------------------------- */
/* Shared helpers (clocks, overflow-safe ceiling ms conversion)               */
/* -------------------------------------------------------------------------- */

static int64_t im_now_unix_ns(void) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.override_unix_ns) return g_im_thread_hooks.fake_unix_ns;
#endif
    return im_os_now_unix_ns();
}

static int64_t im_now_mono_ns(void) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.override_mono_ns) return g_im_thread_hooks.fake_mono_ns;
#endif
    return im_os_now_mono_ns();
}

/* Convert a positive nanosecond delta into a finite Windows/OS millisecond wait chunk:
   - positive sub-millisecond deltas round UP to 1 ms (never 0)
   - huge deltas clamp to IM_MS_CHUNK_MAX (0xFFFFFFFE, reserving 0xFFFFFFFF for INFINITE). */
static uint32_t im_ns_to_chunk_ms(uint64_t rem_ns) {
    if (rem_ns == 0ULL) return 0u;
    uint64_t ms = (rem_ns - 1ULL) / 1000000ULL + 1ULL;
    if (ms > IM_MS_CHUNK_MAX) ms = IM_MS_CHUNK_MAX;
    return (uint32_t)ms;
}

/* -------------------------------------------------------------------------- */
/* Shared libc++ external threading implementation                            */
/* -------------------------------------------------------------------------- */

int __libcpp_mutex_lock(__libcpp_mutex_t *m) {
    if (!m) return IM_EINVAL;
    im_os_lock(&m->srw);
    __atomic_store_n(&m->owner, im_os_current_tid(), __ATOMIC_RELAXED);
    return 0;
}

bool __libcpp_mutex_trylock(__libcpp_mutex_t *m) {
    if (!m) return false;
    if (!im_os_trylock(&m->srw)) return false;
    __atomic_store_n(&m->owner, im_os_current_tid(), __ATOMIC_RELAXED);
    return true;
}

int __libcpp_mutex_unlock(__libcpp_mutex_t *m) {
    if (!m) return IM_EINVAL;
    uint32_t self = im_os_current_tid();
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }
    __atomic_store_n(&m->owner, 0u, __ATOMIC_RELAXED);
    im_os_unlock(&m->srw);
    return 0;
}

int __libcpp_mutex_destroy(__libcpp_mutex_t *m) {
    if (!m) return IM_EINVAL;
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) != 0u) {
        return IM_EBUSY;
    }
    im_os_mutex_destroy(&m->srw);
    return 0;
}

int __libcpp_recursive_mutex_init(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    m->srw = NULL;
    __atomic_store_n(&m->owner, 0u, __ATOMIC_RELAXED);
    m->depth = 0u;
    return 0;
}

int __libcpp_recursive_mutex_lock(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    uint32_t self = im_os_current_tid();
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) == self) {
        if (m->depth == UINT32_MAX) return IM_EAGAIN;
        m->depth++;
        return 0;
    }
    im_os_lock(&m->srw);
    __atomic_store_n(&m->owner, self, __ATOMIC_RELAXED);
    m->depth = 1u;
    return 0;
}

bool __libcpp_recursive_mutex_trylock(__libcpp_recursive_mutex_t *m) {
    if (!m) return false;
    uint32_t self = im_os_current_tid();
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) == self) {
        if (m->depth == UINT32_MAX) return false;
        m->depth++;
        return true;
    }
    if (!im_os_trylock(&m->srw)) return false;
    __atomic_store_n(&m->owner, self, __ATOMIC_RELAXED);
    m->depth = 1u;
    return true;
}

int __libcpp_recursive_mutex_unlock(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    uint32_t self = im_os_current_tid();
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }
    if (m->depth > 1u) {
        m->depth--;
        return 0;
    }
    m->depth = 0u;
    __atomic_store_n(&m->owner, 0u, __ATOMIC_RELAXED);
    im_os_unlock(&m->srw);
    return 0;
}

int __libcpp_recursive_mutex_destroy(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) != 0u) {
        return IM_EBUSY;
    }
    im_os_mutex_destroy(&m->srw);
    return 0;
}

int __libcpp_condvar_signal(__libcpp_condvar_t *cv) {
    if (!cv) return IM_EINVAL;
    im_os_cond_signal(&cv->cv);
    return 0;
}

int __libcpp_condvar_broadcast(__libcpp_condvar_t *cv) {
    if (!cv) return IM_EINVAL;
    im_os_cond_broadcast(&cv->cv);
    return 0;
}

int __libcpp_condvar_wait(__libcpp_condvar_t *cv, __libcpp_mutex_t *m) {
    if (!cv || !m) return IM_EINVAL;
    uint32_t self = im_os_current_tid();
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }
    __atomic_store_n(&m->owner, 0u, __ATOMIC_RELAXED);
    int r = im_os_cond_wait_ms(&cv->cv, &m->srw, IM_WIN_INFINITE);
    __atomic_store_n(&m->owner, self, __ATOMIC_RELAXED);
    return (r == IM_WAIT_OK) ? 0 : IM_EINVAL;
}

int __libcpp_condvar_timedwait(__libcpp_condvar_t *cv, __libcpp_mutex_t *m, __libcpp_timespec_t *ts) {
    if (!cv || !m || !ts) return IM_EINVAL;
    if (ts->tv_nsec < 0 || ts->tv_nsec >= 1000000000L) return IM_EINVAL;
    uint32_t self = im_os_current_tid();
    if (__atomic_load_n(&m->owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }

    for (;;) {
        int64_t now_ns = im_now_unix_ns();
        int64_t now_sec = now_ns / 1000000000LL;
        int64_t now_rem = now_ns % 1000000000LL;
        if (now_rem < 0) { now_sec -= 1; now_rem += 1000000000LL; }

        int64_t sec_diff = (int64_t)ts->tv_sec - now_sec;
        int64_t nsec_diff = (int64_t)ts->tv_nsec - now_rem;
        if (nsec_diff < 0) { sec_diff -= 1; nsec_diff += 1000000000LL; }
        if (sec_diff < 0 || (sec_diff == 0 && nsec_diff <= 0)) {
            return IM_ETIMEDOUT;
        }

        uint32_t chunk_ms;
        if ((uint64_t)sec_diff > (IM_MS_CHUNK_MAX / 1000ULL)) {
            chunk_ms = (uint32_t)IM_MS_CHUNK_MAX;
        } else {
            uint64_t total_ns = (uint64_t)sec_diff * 1000000000ULL + (uint64_t)nsec_diff;
            chunk_ms = im_ns_to_chunk_ms(total_ns);
        }

        __atomic_store_n(&m->owner, 0u, __ATOMIC_RELAXED);
#ifdef IM_THREADING_TEST_HOOKS
        g_im_thread_hooks.cond_wait_calls++;
        g_im_thread_hooks.last_cond_wait_ms = chunk_ms;
        int r;
        if (g_im_thread_hooks.force_cond_chunk_timeout_then_advance) {
            g_im_thread_hooks.fake_unix_ns += (int64_t)chunk_ms * 1000000LL;
            r = IM_WAIT_TIMEOUT;
        } else {
            r = im_os_cond_wait_ms(&cv->cv, &m->srw, chunk_ms);
        }
#else
        int r = im_os_cond_wait_ms(&cv->cv, &m->srw, chunk_ms);
#endif
        __atomic_store_n(&m->owner, self, __ATOMIC_RELAXED);

        if (r == IM_WAIT_OK) return 0;
        if (r == IM_WAIT_TIMEOUT) {
            /* If this was a finite intermediate chunk, re-check the absolute deadline before reporting ETIMEDOUT. */
            if (chunk_ms == (uint32_t)IM_MS_CHUNK_MAX) continue;
            return IM_ETIMEDOUT;
        }
        return IM_EINVAL;
    }
}

int __libcpp_condvar_destroy(__libcpp_condvar_t *cv) {
    if (!cv) return IM_EINVAL;
    im_os_cond_destroy(&cv->cv);
    return 0;
}

int __libcpp_execute_once(__libcpp_exec_once_flag *flag, void (*init_routine)(void)) {
    if (!flag || !init_routine) return IM_EINVAL;
    return im_os_once(flag, init_routine);
}

bool __libcpp_thread_id_equal(__libcpp_thread_id t1, __libcpp_thread_id t2) {
    return t1 == t2;
}

bool __libcpp_thread_id_less(__libcpp_thread_id t1, __libcpp_thread_id t2) {
    return t1 < t2;
}

bool __libcpp_thread_isnull(const __libcpp_thread_t *t) {
    return !t || *t == 0u;
}

int __libcpp_thread_create(__libcpp_thread_t *t, void *(*func)(void *), void *arg) {
    if (!t || !func) return IM_EINVAL;
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_alloc) return IM_ENOMEM;
#endif
    im_thread_start *st = (im_thread_start *)im_alloc(sizeof(*st));
    if (!st) return IM_ENOMEM;
    st->fn = func;
    st->arg = arg;
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_create) {
        im_free(st);
        return IM_EAGAIN;
    }
#endif
    uintptr_t h = 0u;
    int err = im_os_thread_spawn(&h, st);
    if (err != 0) {
        im_free(st);
        return err;
    }
    *t = h;
    return 0;
}

__libcpp_thread_id __libcpp_thread_get_current_id(void) {
    return im_os_current_tid();
}

__libcpp_thread_id __libcpp_thread_get_id(const __libcpp_thread_t *t) {
    if (!t || *t == 0u) return 0u;
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.override_target_tid) return g_im_thread_hooks.fake_target_tid;
#endif
    return im_os_thread_tid(*t);
}

int __libcpp_thread_join(__libcpp_thread_t *t) {
    if (!t || *t == 0u) return IM_EINVAL;
    uintptr_t h = *t;
    uint32_t target_tid = __libcpp_thread_get_id(t);
    uint32_t self_tid = im_os_current_tid();

    if (target_tid != 0u && target_tid == self_tid) {
        /* Distinguish an already-exited thread with a recycled Windows TID from a live self-join. */
#ifdef IM_THREADING_TEST_HOOKS
        int probe = g_im_thread_hooks.fail_wait ? IM_WAIT_ERROR : im_os_thread_wait(h, 0u);
#else
        int probe = im_os_thread_wait(h, 0u);
#endif
        if (probe == IM_WAIT_TIMEOUT) return IM_EDEADLK;
        if (probe != IM_WAIT_OK) return IM_EINVAL;
        /* Target already exited; fall through to close handle safely. */
#ifdef IM_THREADING_TEST_HOOKS
        if (g_im_thread_hooks.fail_close) return IM_EINVAL;
#endif
        if (!im_os_thread_close(h)) return IM_EINVAL;
        *t = 0u;
        return 0;
    }

#ifdef IM_THREADING_TEST_HOOKS
    int wr = g_im_thread_hooks.fail_wait ? IM_WAIT_ERROR : im_os_thread_wait(h, IM_WIN_INFINITE);
#else
    int wr = im_os_thread_wait(h, IM_WIN_INFINITE);
#endif
    if (wr != IM_WAIT_OK) return IM_EINVAL;
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_close) return IM_EINVAL;
#endif
    if (!im_os_thread_close(h)) return IM_EINVAL;
    *t = 0u;
    return 0;
}

int __libcpp_thread_detach(__libcpp_thread_t *t) {
    if (!t || *t == 0u) return IM_EINVAL;
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_close) return IM_EINVAL;
#endif
    if (!im_os_thread_close(*t)) return IM_EINVAL;
    *t = 0u;
    return 0;
}

void __libcpp_thread_yield(void) {
    im_os_yield();
}

void __im_thread_sleep_ns(long long ns) {
    if (ns <= 0) return;
    int64_t start = im_now_mono_ns();
    uint64_t target_delta = (uint64_t)ns;
    for (;;) {
        int64_t now = im_now_mono_ns();
        uint64_t elapsed = (now > start) ? (uint64_t)(now - start) : 0ULL;
        if (elapsed >= target_delta) break;
        uint32_t chunk_ms = im_ns_to_chunk_ms(target_delta - elapsed);
#ifdef IM_THREADING_TEST_HOOKS
        g_im_thread_hooks.sleep_calls++;
        g_im_thread_hooks.last_sleep_ms = chunk_ms;
        if (g_im_thread_hooks.override_mono_ns) {
            g_im_thread_hooks.fake_mono_ns += (int64_t)chunk_ms * 1000000LL;
            continue;
        }
#endif
        im_os_sleep_ms(chunk_ms);
    }
}

int __libcpp_tls_create(__libcpp_tls_key *key, void (*at_exit)(void *)) {
    if (!key) return IM_EINVAL;
    return im_os_tls_create(key, at_exit);
}

void *__libcpp_tls_get(__libcpp_tls_key key) {
    return im_os_tls_get(key);
}

int __libcpp_tls_set(__libcpp_tls_key key, void *val) {
    return im_os_tls_set(key, val);
}
