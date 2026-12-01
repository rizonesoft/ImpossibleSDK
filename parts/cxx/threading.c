/* External threading primitives for libc++ (D09 T01 §4).
   Zero Windows headers: on _WIN32 uses only Tier 0 kernel32.dll imports from abi/tiers.json.
   All state-machine logic (ownership, recursion depth, unique 64-bit thread identity, self-join,
   deadline chunking, trampoline/box lifetime) is shared between the Windows target build and the
   native POSIX ThreadSanitizer build. */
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
    bool fail_fls_set;
    bool fail_fls_set_once;
    bool override_unix_ns;
    int64_t fake_unix_ns;
    bool override_mono_ns;
    int64_t fake_mono_ns;
    int sleep_calls;
    uint32_t last_sleep_ms;
    int cond_wait_calls;
    uint32_t last_cond_wait_ms;
    bool force_cond_chunk_timeout_then_advance;
    uint64_t alloc_count;
    uint64_t free_count;
} im_thread_hooks;

extern im_thread_hooks g_im_thread_hooks;

static void *im_thr_alloc(size_t n) {
    if (g_im_thread_hooks.fail_alloc) return NULL;
    void *p = im_alloc(n);
    if (p) __atomic_fetch_add(&g_im_thread_hooks.alloc_count, 1ULL, __ATOMIC_RELAXED);
    return p;
}

static void im_thr_free(void *p) {
    if (p) {
        __atomic_fetch_add(&g_im_thread_hooks.free_count, 1ULL, __ATOMIC_RELAXED);
        im_free(p);
    }
}
#else
static void *im_thr_alloc(size_t n) { return im_alloc(n); }
static void im_thr_free(void *p) { im_free(p); }
#endif

/* Shared refcounted thread control block: keeps unique 64-bit ID unambiguous even after OS exit. */
typedef struct im_thread_box {
    uintptr_t os_handle;
    uint64_t unique_id;
    uint32_t os_tid;
    uint32_t refs;
    void *(*fn)(void *);
    void *arg;
    struct im_thread_box *fallback_next;
} im_thread_box;

static uint64_t g_im_next_unique_tid = 1ULL;
static void (*g_im_emutls_exit_hook)(void) = NULL;

void __im_set_emutls_exit_hook(void (*fn)(void)) {
    __atomic_store_n(&g_im_emutls_exit_hook, fn, __ATOMIC_RELEASE);
}

static void im_thread_box_release(im_thread_box *box) {
    if (__atomic_sub_fetch(&box->refs, 1u, __ATOMIC_ACQ_REL) == 0u) {
        im_thr_free(box);
    }
}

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

static uintptr_t g_im_tid_fls_once = 0;
static im_win_dword g_im_tid_fls_key = IM_WIN_FLS_INVALID;
static void *g_im_fallback_srw = NULL;
static im_thread_box *g_im_fallback_head = NULL;

static im_win_bool im_win_init_tid_fls(uintptr_t *once, void *param, void **ctx) {
    (void)once; (void)param; (void)ctx;
    g_im_tid_fls_key = FlsAlloc(NULL);
    return g_im_tid_fls_key != IM_WIN_FLS_INVALID ? 1 : 0;
}

static int im_os_ensure_tid_fls(void) {
    return InitOnceExecuteOnce(&g_im_tid_fls_once, im_win_init_tid_fls, NULL, NULL) != 0 ? 0 : IM_EAGAIN;
}

static bool im_os_set_self_unique_id(uint64_t id) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_fls_set) return false;
    if (g_im_thread_hooks.fail_fls_set_once) {
        g_im_thread_hooks.fail_fls_set_once = false;
        return false;
    }
#endif
    if (im_os_ensure_tid_fls() != 0) return false;
    return FlsSetValue(g_im_tid_fls_key, (void *)(uintptr_t)id) != 0;
}

static uint32_t im_os_current_native_tid(void) {
    return (uint32_t)GetCurrentThreadId();
}

static void im_win_fallback_register(im_thread_box *box) {
    AcquireSRWLockExclusive(&g_im_fallback_srw);
    box->fallback_next = g_im_fallback_head;
    g_im_fallback_head = box;
    ReleaseSRWLockExclusive(&g_im_fallback_srw);
}

static void im_win_fallback_unregister(im_thread_box *box) {
    AcquireSRWLockExclusive(&g_im_fallback_srw);
    im_thread_box **pp = &g_im_fallback_head;
    while (*pp) {
        if (*pp == box) {
            *pp = box->fallback_next;
            box->fallback_next = NULL;
            break;
        }
        pp = &(*pp)->fallback_next;
    }
    ReleaseSRWLockExclusive(&g_im_fallback_srw);
}

static uint64_t im_win_fallback_lookup(uint32_t native_tid) {
    uint64_t found = 0ULL;
    AcquireSRWLockExclusive(&g_im_fallback_srw);
    for (im_thread_box *p = g_im_fallback_head; p; p = p->fallback_next) {
        if (p->os_tid == native_tid) {
            found = p->unique_id;
            break;
        }
    }
    ReleaseSRWLockExclusive(&g_im_fallback_srw);
    return found;
}

static uint64_t im_os_current_unique_id(void) {
    if (InitOnceExecuteOnce(&g_im_tid_fls_once, im_win_init_tid_fls, NULL, NULL) == 0) {
        uint64_t fb = im_win_fallback_lookup((uint32_t)GetCurrentThreadId());
        return fb != 0ULL ? fb : ((uint64_t)GetCurrentThreadId() | (1ULL << 63));
    }
    uint64_t id = (uint64_t)(uintptr_t)FlsGetValue(g_im_tid_fls_key);
    if (id == 0ULL) {
        /* If worker FlsSetValue failed under OOM, recover the pre-assigned box ID instead of minting a second ID. */
        id = im_win_fallback_lookup((uint32_t)GetCurrentThreadId());
        if (id != 0ULL) {
            (void)im_os_set_self_unique_id(id);
            return id;
        }
        /* For non-worker threads (e.g. main thread), if FlsSetValue fails under OOM, return a
           stable deterministic ID keyed by native TID (high bit set, disjoint from counter IDs)
           so subsequent mutex unlock calls always see the exact same owner ID. */
        uint64_t fresh = __atomic_fetch_add(&g_im_next_unique_tid, 1ULL, __ATOMIC_RELAXED);
        if (!im_os_set_self_unique_id(fresh)) {
            return (uint64_t)GetCurrentThreadId() | (1ULL << 63);
        }
        id = fresh;
    }
    return id;
}

static int im_os_lock(void **slot) { AcquireSRWLockExclusive(slot); return 0; }
static bool im_os_trylock(void **slot) { return TryAcquireSRWLockExclusive(slot) != 0; }
static void im_os_unlock(void **slot) { ReleaseSRWLockExclusive(slot); }
static void im_os_mutex_destroy(void **slot) { (void)slot; }

static int im_os_cond_signal(void **cv) { WakeConditionVariable(cv); return 0; }
static int im_os_cond_broadcast(void **cv) { WakeAllConditionVariable(cv); return 0; }
static void im_os_cond_destroy(void **cv) { (void)cv; }

static int im_os_cond_wait_ms(void **cv, void **lock, uint32_t ms) {
    if (SleepConditionVariableSRW(cv, lock, (im_win_dword)ms, 0u) != 0) {
        return IM_WAIT_OK;
    }
    im_win_dword err = GetLastError();
    return (err == IM_WIN_ERROR_TIMEOUT) ? IM_WAIT_TIMEOUT : IM_WAIT_ERROR;
}

static im_win_bool im_win_once_trampoline(uintptr_t *once, void *param, void **ctx) {
    (void)once; (void)ctx;
    void (*fn)(void) = (void (*)(void))param;
    fn();
    return 1;
}

static int im_os_once(uintptr_t *flag, void (*fn)(void)) {
    return InitOnceExecuteOnce(flag, im_win_once_trampoline, (void *)fn, NULL) != 0 ? 0 : IM_EINVAL;
}

static int im_os_thread_wait(uintptr_t h, uint32_t ms) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_wait) return IM_WAIT_ERROR;
#endif
    im_win_dword r = WaitForSingleObject((im_win_handle)h, (im_win_dword)ms);
    if (r == IM_WIN_WAIT_OBJECT_0) return IM_WAIT_OK;
    if (r == IM_WIN_WAIT_TIMEOUT) return IM_WAIT_TIMEOUT;
    return IM_WAIT_ERROR;
}

static bool im_os_thread_close(uintptr_t h) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_close) return false;
#endif
    return CloseHandle((im_win_handle)h) != 0;
}

static void im_os_yield(void) { (void)SwitchToThread(); }
static void im_os_sleep_ms(uint32_t ms) { Sleep((im_win_dword)ms); }

static int64_t im_os_now_unix_ns(void) {
    im_win_filetime ft;
    GetSystemTimeAsFileTime(&ft);
    uint64_t t100 = ((uint64_t)ft.hi << 32) | (uint64_t)ft.lo;
    const uint64_t epoch_diff = 116444736000000000ULL;
    if (t100 <= epoch_diff) return 0;
    return (int64_t)((t100 - epoch_diff) * 100ULL);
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
static int im_os_tls_set(uint32_t key, void *val) {
    /* Guarantee worker identity is installed in FLS before arming any user TLS value/destructor,
       so no Windows FLS destructor can ever run after fallback unlink without the worker's box ID. */
    if (val != NULL && im_os_ensure_tid_fls() == 0 && FlsGetValue(g_im_tid_fls_key) == NULL) {
        uint64_t fb = im_win_fallback_lookup((uint32_t)GetCurrentThreadId());
        if (fb != 0ULL && !im_os_set_self_unique_id(fb)) {
            return IM_ENOMEM;
        }
    }
    return FlsSetValue((im_win_dword)key, val) != 0 ? 0 : IM_EINVAL;
}

static im_win_dword im_win_thread_trampoline(void *raw) {
    im_thread_box *box = (im_thread_box *)raw;
    __atomic_store_n(&box->os_tid, (uint32_t)GetCurrentThreadId(), __ATOMIC_RELEASE);
    bool registered_fallback = false;
    if (!im_os_set_self_unique_id(box->unique_id)) {
        im_win_fallback_register(box);
        registered_fallback = true;
    }
    void *(*fn)(void *) = box->fn;
    void *arg = box->arg;
    (void)fn(arg);
    void (*emutls_exit)(void) = __atomic_load_n(&g_im_emutls_exit_hook, __ATOMIC_ACQUIRE);
    if (emutls_exit) emutls_exit();
    if (registered_fallback) {
        im_win_fallback_unregister(box);
    }
    im_thread_box_release(box);
    return 0u;
}

static int im_os_thread_spawn(uintptr_t *out_h, im_thread_box *box) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_create) return IM_EAGAIN;
#endif
    im_win_handle h = CreateThread(NULL, 0, im_win_thread_trampoline, box, 0u, NULL);
    if (!h) return IM_EAGAIN;
    *out_h = (uintptr_t)h;
    return 0;
}

#else /* POSIX native host backend for ThreadSanitizer verification */

static pthread_mutex_t im_posix_init_mu = PTHREAD_MUTEX_INITIALIZER;
static _Thread_local uint64_t im_posix_self_uid = 0ULL;

static int im_os_ensure_tid_fls(void) { return 0; }
static bool im_os_set_self_unique_id(uint64_t id) { im_posix_self_uid = id; return true; }
static uint32_t im_os_current_native_tid(void) { return 0u; }

static uint64_t im_os_current_unique_id(void) {
    if (im_posix_self_uid == 0ULL) {
        im_posix_self_uid = __atomic_fetch_add(&g_im_next_unique_tid, 1ULL, __ATOMIC_RELAXED);
    }
    return im_posix_self_uid;
}

static pthread_mutex_t *im_posix_mutex(void **slot) {
    pthread_mutex_t *pm = (pthread_mutex_t *)__atomic_load_n(slot, __ATOMIC_ACQUIRE);
    if (pm) return pm;
    pthread_mutex_lock(&im_posix_init_mu);
    pm = (pthread_mutex_t *)__atomic_load_n(slot, __ATOMIC_RELAXED);
    if (!pm) {
        pm = (pthread_mutex_t *)calloc(1, sizeof(*pm));
        if (pm) {
            if (pthread_mutex_init(pm, NULL) != 0) {
                free(pm);
                pm = NULL;
            } else {
                __atomic_store_n(slot, pm, __ATOMIC_RELEASE);
            }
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
            if (pthread_cond_init(pc, NULL) != 0) {
                free(pc);
                pc = NULL;
            } else {
                __atomic_store_n(slot, pc, __ATOMIC_RELEASE);
            }
        }
    }
    pthread_mutex_unlock(&im_posix_init_mu);
    return pc;
}

static int im_os_lock(void **slot) {
    pthread_mutex_t *pm = im_posix_mutex(slot);
    if (!pm) return IM_ENOMEM;
    return pthread_mutex_lock(pm) == 0 ? 0 : IM_EINVAL;
}

static bool im_os_trylock(void **slot) {
    pthread_mutex_t *pm = im_posix_mutex(slot);
    if (!pm) return false;
    return pthread_mutex_trylock(pm) == 0;
}

static void im_os_unlock(void **slot) {
    pthread_mutex_t *pm = (pthread_mutex_t *)__atomic_load_n(slot, __ATOMIC_ACQUIRE);
    if (pm) pthread_mutex_unlock(pm);
}

static void im_os_mutex_destroy(void **slot) {
    pthread_mutex_t *pm = (pthread_mutex_t *)__atomic_exchange_n(slot, NULL, __ATOMIC_ACQ_REL);
    if (pm) {
        pthread_mutex_destroy(pm);
        free(pm);
    }
}

static int im_os_cond_signal(void **cv) {
    pthread_cond_t *pc = im_posix_cond(cv);
    if (!pc) return IM_ENOMEM;
    return pthread_cond_signal(pc) == 0 ? 0 : IM_EINVAL;
}

static int im_os_cond_broadcast(void **cv) {
    pthread_cond_t *pc = im_posix_cond(cv);
    if (!pc) return IM_ENOMEM;
    return pthread_cond_broadcast(pc) == 0 ? 0 : IM_EINVAL;
}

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
    if (!pc || !pm) return IM_WAIT_ERROR;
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

/* Per-flag once state machine (0=uninit, 1=running, 2=done); mutex is released while fn() runs
   so nested once initialization on distinct flags never deadlocks. */
static pthread_mutex_t im_posix_once_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t im_posix_once_cv = PTHREAD_COND_INITIALIZER;

static int im_os_once(uintptr_t *flag, void (*fn)(void)) {
    if (__atomic_load_n(flag, __ATOMIC_ACQUIRE) == 2u) return 0;
    pthread_mutex_lock(&im_posix_once_mu);
    for (;;) {
        uintptr_t st = __atomic_load_n(flag, __ATOMIC_RELAXED);
        if (st == 2u) {
            pthread_mutex_unlock(&im_posix_once_mu);
            return 0;
        }
        if (st == 0u) {
            __atomic_store_n(flag, 1u, __ATOMIC_RELAXED);
            pthread_mutex_unlock(&im_posix_once_mu);
            fn();
            pthread_mutex_lock(&im_posix_once_mu);
            __atomic_store_n(flag, 2u, __ATOMIC_RELEASE);
            pthread_cond_broadcast(&im_posix_once_cv);
            pthread_mutex_unlock(&im_posix_once_mu);
            return 0;
        }
        pthread_cond_wait(&im_posix_once_cv, &im_posix_once_mu);
    }
}

typedef struct im_posix_thread {
    pthread_t pt;
    pthread_mutex_t mu;
    bool done;
    bool joined;
    bool detached;
    im_thread_box *box;
} im_posix_thread;

static void *im_posix_thread_trampoline(void *raw) {
    im_posix_thread *pt_obj = (im_posix_thread *)raw;
    im_thread_box *box = pt_obj->box;
    im_os_set_self_unique_id(box->unique_id);
    void *(*fn)(void *) = box->fn;
    void *arg = box->arg;
    (void)fn(arg);
    void (*emutls_exit)(void) = __atomic_load_n(&g_im_emutls_exit_hook, __ATOMIC_ACQUIRE);
    if (emutls_exit) emutls_exit();
    im_thread_box_release(box);

    pthread_mutex_lock(&pt_obj->mu);
    pt_obj->done = true;
    bool should_free = pt_obj->detached;
    pthread_mutex_unlock(&pt_obj->mu);
    if (should_free) {
        pthread_mutex_destroy(&pt_obj->mu);
        free(pt_obj);
    }
    return NULL;
}

static int im_os_thread_spawn(uintptr_t *out_h, im_thread_box *box) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_create) return IM_EAGAIN;
#endif
    im_posix_thread *pt_obj = (im_posix_thread *)calloc(1, sizeof(*pt_obj));
    if (!pt_obj) return IM_ENOMEM;
    if (pthread_mutex_init(&pt_obj->mu, NULL) != 0) {
        free(pt_obj);
        return IM_EAGAIN;
    }
    pt_obj->box = box;
    if (pthread_create(&pt_obj->pt, NULL, im_posix_thread_trampoline, pt_obj) != 0) {
        pthread_mutex_destroy(&pt_obj->mu);
        free(pt_obj);
        return IM_EAGAIN;
    }
    *out_h = (uintptr_t)pt_obj;
    return 0;
}

static int im_os_thread_wait(uintptr_t h, uint32_t ms) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_wait) return IM_WAIT_ERROR;
#endif
    im_posix_thread *pt_obj = (im_posix_thread *)h;
    if (pt_obj->joined) return IM_WAIT_OK;
    if (ms == 0u) {
        pthread_mutex_lock(&pt_obj->mu);
        bool done = pt_obj->done;
        pthread_mutex_unlock(&pt_obj->mu);
        if (!done) return IM_WAIT_TIMEOUT;
    }
    if (pthread_join(pt_obj->pt, NULL) != 0) return IM_WAIT_ERROR;
    pt_obj->joined = true;
    return IM_WAIT_OK;
}

static bool im_os_thread_close(uintptr_t h) {
#ifdef IM_THREADING_TEST_HOOKS
    if (g_im_thread_hooks.fail_close) return false;
#endif
    im_posix_thread *pt_obj = (im_posix_thread *)h;
    if (pt_obj->joined) {
        pthread_mutex_destroy(&pt_obj->mu);
        free(pt_obj);
        return true;
    }
    pthread_detach(pt_obj->pt);
    pthread_mutex_lock(&pt_obj->mu);
    pt_obj->detached = true;
    bool should_free = pt_obj->done;
    pthread_mutex_unlock(&pt_obj->mu);
    if (should_free) {
        pthread_mutex_destroy(&pt_obj->mu);
        free(pt_obj);
    }
    return true;
}

static void im_os_yield(void) { sched_yield(); }

static void im_os_sleep_ms(uint32_t ms) {
    struct timespec req;
    req.tv_sec = (time_t)(ms / 1000u);
    req.tv_nsec = (long)((ms % 1000u) * 1000000u);
    (void)nanosleep(&req, NULL);
}

static pthread_key_t im_posix_tls_keys[1024];
static uint32_t im_posix_tls_count = 0u;
static pthread_mutex_t im_posix_tls_mu = PTHREAD_MUTEX_INITIALIZER;

static int im_os_tls_create(uint32_t *key, void (*at_exit)(void *)) {
    pthread_mutex_lock(&im_posix_tls_mu);
    uint32_t idx = __atomic_load_n(&im_posix_tls_count, __ATOMIC_RELAXED);
    if (idx >= 1024u) {
        pthread_mutex_unlock(&im_posix_tls_mu);
        return IM_EAGAIN;
    }
    pthread_key_t pk;
    if (pthread_key_create(&pk, at_exit) != 0) {
        pthread_mutex_unlock(&im_posix_tls_mu);
        return IM_EAGAIN;
    }
    /* Publish key entry BEFORE releasing the updated count so lock-free readers never race. */
    im_posix_tls_keys[idx] = pk;
    __atomic_store_n(&im_posix_tls_count, idx + 1u, __ATOMIC_RELEASE);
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

/* Convert a positive nanosecond delta into a finite millisecond wait chunk:
   positive sub-millisecond deltas round UP to 1 ms; huge deltas clamp to IM_MS_CHUNK_MAX. */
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
    int err = im_os_lock(&m->__srw);
    if (err != 0) return err;
    __atomic_store_n(&m->__owner, im_os_current_unique_id(), __ATOMIC_RELAXED);
    return 0;
}

bool __libcpp_mutex_trylock(__libcpp_mutex_t *m) {
    if (!m) return false;
    if (!im_os_trylock(&m->__srw)) return false;
    __atomic_store_n(&m->__owner, im_os_current_unique_id(), __ATOMIC_RELAXED);
    return true;
}

int __libcpp_mutex_unlock(__libcpp_mutex_t *m) {
    if (!m) return IM_EINVAL;
    uint64_t self = im_os_current_unique_id();
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }
    __atomic_store_n(&m->__owner, 0ULL, __ATOMIC_RELAXED);
    im_os_unlock(&m->__srw);
    return 0;
}

int __libcpp_mutex_destroy(__libcpp_mutex_t *m) {
    if (!m) return IM_EINVAL;
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) != 0ULL) {
        return IM_EBUSY;
    }
    im_os_mutex_destroy(&m->__srw);
    return 0;
}

int __libcpp_recursive_mutex_init(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    m->__srw = NULL;
    __atomic_store_n(&m->__owner, 0ULL, __ATOMIC_RELAXED);
    m->__depth = 0u;
    return 0;
}

int __libcpp_recursive_mutex_lock(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    uint64_t self = im_os_current_unique_id();
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) == self) {
        if (m->__depth == UINT32_MAX) return IM_EAGAIN;
        m->__depth++;
        return 0;
    }
    int err = im_os_lock(&m->__srw);
    if (err != 0) return err;
    __atomic_store_n(&m->__owner, self, __ATOMIC_RELAXED);
    m->__depth = 1u;
    return 0;
}

bool __libcpp_recursive_mutex_trylock(__libcpp_recursive_mutex_t *m) {
    if (!m) return false;
    uint64_t self = im_os_current_unique_id();
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) == self) {
        if (m->__depth == UINT32_MAX) return false;
        m->__depth++;
        return true;
    }
    if (!im_os_trylock(&m->__srw)) return false;
    __atomic_store_n(&m->__owner, self, __ATOMIC_RELAXED);
    m->__depth = 1u;
    return true;
}

int __libcpp_recursive_mutex_unlock(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    uint64_t self = im_os_current_unique_id();
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }
    if (m->__depth > 1u) {
        m->__depth--;
        return 0;
    }
    m->__depth = 0u;
    __atomic_store_n(&m->__owner, 0ULL, __ATOMIC_RELAXED);
    im_os_unlock(&m->__srw);
    return 0;
}

int __libcpp_recursive_mutex_destroy(__libcpp_recursive_mutex_t *m) {
    if (!m) return IM_EINVAL;
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) != 0ULL) {
        return IM_EBUSY;
    }
    im_os_mutex_destroy(&m->__srw);
    return 0;
}

int __libcpp_condvar_signal(__libcpp_condvar_t *cv) {
    if (!cv) return IM_EINVAL;
    return im_os_cond_signal(&cv->__cv);
}

int __libcpp_condvar_broadcast(__libcpp_condvar_t *cv) {
    if (!cv) return IM_EINVAL;
    return im_os_cond_broadcast(&cv->__cv);
}

int __libcpp_condvar_wait(__libcpp_condvar_t *cv, __libcpp_mutex_t *m) {
    if (!cv || !m) return IM_EINVAL;
    uint64_t self = im_os_current_unique_id();
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }
    __atomic_store_n(&m->__owner, 0ULL, __ATOMIC_RELAXED);
    int r = im_os_cond_wait_ms(&cv->__cv, &m->__srw, IM_WIN_INFINITE);
    __atomic_store_n(&m->__owner, self, __ATOMIC_RELAXED);
    return (r == IM_WAIT_OK) ? 0 : IM_EINVAL;
}

int __libcpp_condvar_timedwait(__libcpp_condvar_t *cv, __libcpp_mutex_t *m, __libcpp_timespec_t *ts) {
    if (!cv || !m || !ts) return IM_EINVAL;
    if (ts->tv_nsec < 0 || ts->tv_nsec >= 1000000000L) return IM_EINVAL;
    uint64_t self = im_os_current_unique_id();
    if (__atomic_load_n(&m->__owner, __ATOMIC_RELAXED) != self) {
        return IM_EPERM;
    }

    for (;;) {
        int64_t now_ns = im_now_unix_ns();
        int64_t now_sec = now_ns / 1000000000LL;
        int64_t now_rem = now_ns % 1000000000LL;
        if (now_rem < 0) { now_sec -= 1; now_rem += 1000000000LL; }

        /* Compare before subtracting to avoid signed overflow for extreme tv_sec (e.g., INT64_MIN). */
        int64_t tsec = (int64_t)ts->tv_sec;
        int64_t tnsec = (int64_t)ts->tv_nsec;
        if (tsec < now_sec || (tsec == now_sec && tnsec <= now_rem)) {
            return IM_ETIMEDOUT;
        }

        uint64_t sec_diff = (uint64_t)(tsec - now_sec);
        int64_t nsec_diff = tnsec - now_rem;
        if (nsec_diff < 0) { sec_diff -= 1ULL; nsec_diff += 1000000000LL; }

        uint32_t chunk_ms;
        if (sec_diff > (IM_MS_CHUNK_MAX / 1000ULL)) {
            chunk_ms = (uint32_t)IM_MS_CHUNK_MAX;
        } else {
            uint64_t total_ns = sec_diff * 1000000000ULL + (uint64_t)nsec_diff;
            chunk_ms = im_ns_to_chunk_ms(total_ns);
        }

        __atomic_store_n(&m->__owner, 0ULL, __ATOMIC_RELAXED);
#ifdef IM_THREADING_TEST_HOOKS
        g_im_thread_hooks.cond_wait_calls++;
        g_im_thread_hooks.last_cond_wait_ms = chunk_ms;
        int r;
        if (g_im_thread_hooks.force_cond_chunk_timeout_then_advance) {
            g_im_thread_hooks.fake_unix_ns += (int64_t)chunk_ms * 1000000LL;
            r = IM_WAIT_TIMEOUT;
        } else {
            r = im_os_cond_wait_ms(&cv->__cv, &m->__srw, chunk_ms);
        }
#else
        int r = im_os_cond_wait_ms(&cv->__cv, &m->__srw, chunk_ms);
#endif
        __atomic_store_n(&m->__owner, self, __ATOMIC_RELAXED);

        if (r == IM_WAIT_OK) return 0;
        if (r == IM_WAIT_TIMEOUT) {
            /* Always re-check the wall clock after a timeout (handles both multi-chunk waits and clock step-backs). */
            continue;
        }
        return IM_EINVAL;
    }
}

int __libcpp_condvar_destroy(__libcpp_condvar_t *cv) {
    if (!cv) return IM_EINVAL;
    im_os_cond_destroy(&cv->__cv);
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
    int fls_err = im_os_ensure_tid_fls();
    if (fls_err != 0) return fls_err;
    im_thread_box *box = (im_thread_box *)im_thr_alloc(sizeof(*box));
    if (!box) return IM_ENOMEM;
    box->os_handle = 0u;
    box->unique_id = __atomic_fetch_add(&g_im_next_unique_tid, 1ULL, __ATOMIC_RELAXED);
    box->os_tid = 0u;
    box->refs = 2u; /* 1 for caller's handle, 1 for worker thread */
    box->fn = func;
    box->arg = arg;
    box->fallback_next = NULL;

    uintptr_t h = 0u;
    int err = im_os_thread_spawn(&h, box);
    if (err != 0) {
        im_thr_free(box);
        return err;
    }
    box->os_handle = h;
    *t = (uintptr_t)box;
    return 0;
}

__libcpp_thread_id __libcpp_thread_get_current_id(void) {
    return im_os_current_unique_id();
}

__libcpp_thread_id __libcpp_thread_get_id(const __libcpp_thread_t *t) {
    if (!t || *t == 0u) return 0ULL;
    const im_thread_box *box = (const im_thread_box *)(*t);
    return box->unique_id;
}

int __libcpp_thread_join(__libcpp_thread_t *t) {
    if (!t || *t == 0u) return IM_EINVAL;
    im_thread_box *box = (im_thread_box *)(*t);
    if (box->unique_id == im_os_current_unique_id()) {
        return IM_EDEADLK;
    }
    /* Secondary guard: if FLS identity installation ever failed on OOM, a live native TID match still catches self-join. */
    uint32_t self_os_tid = im_os_current_native_tid();
    uint32_t box_os_tid = __atomic_load_n(&box->os_tid, __ATOMIC_ACQUIRE);
    if (self_os_tid != 0u && box_os_tid == self_os_tid) {
        int probe = im_os_thread_wait(box->os_handle, 0u);
        if (probe == IM_WAIT_TIMEOUT) return IM_EDEADLK;
        if (probe != IM_WAIT_OK) return IM_EINVAL;
    }
    if (im_os_thread_wait(box->os_handle, IM_WIN_INFINITE) != IM_WAIT_OK) {
        return IM_EINVAL;
    }
    if (!im_os_thread_close(box->os_handle)) {
        return IM_EINVAL;
    }
    *t = 0u;
    im_thread_box_release(box);
    return 0;
}

int __libcpp_thread_detach(__libcpp_thread_t *t) {
    if (!t || *t == 0u) return IM_EINVAL;
    im_thread_box *box = (im_thread_box *)(*t);
    if (!im_os_thread_close(box->os_handle)) {
        return IM_EINVAL;
    }
    *t = 0u;
    im_thread_box_release(box);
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
