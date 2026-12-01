/* Per-thread errno, abort and minimal diagnostic stubs for the C++ runtime.
   Zero <windows.h>, zero C runtime imports, zero PE TLS directory. */
#include "im_libc.h"
#include <impossible/base.h>
#include <stdatomic.h>

/* Per-thread errno storage keyed by the thread's stable x86_64 Windows TEB
   self-pointer (gs:[0x30]) on Windows, or _Thread_local on non-Windows hosts. */
#if defined(_WIN32) && defined(__x86_64__)

#define IM_ERRNO_STATIC_SLOTS 256u

typedef struct {
    _Atomic uintptr_t tid;
    int value;
} im_errno_slot;

typedef struct im_errno_node {
    uintptr_t tid;
    int value;
    struct im_errno_node *next;
} im_errno_node;

static im_errno_slot im_errno_slots[IM_ERRNO_STATIC_SLOTS];
static _Atomic int im_errno_lock = 0;
static im_errno_node *im_errno_overflow = NULL;
static int im_errno_fallback = 0;

static uintptr_t im_thread_token(void) {
    uintptr_t teb = 0;
    __asm__ volatile("movq %%gs:0x30, %0" : "=r"(teb));
    return teb ? teb : 1u;
}

static void im_spin_lock(void) {
    while (atomic_exchange_explicit(&im_errno_lock, 1, memory_order_acquire) != 0) {
        __asm__ volatile("pause");
    }
}

static void im_spin_unlock(void) {
    atomic_store_explicit(&im_errno_lock, 0, memory_order_release);
}

int *IM_LIBC_SYM(_errno)(void) {
    uintptr_t tid = im_thread_token();
    size_t start = (size_t)((tid >> 6) ^ (tid >> 16)) & (IM_ERRNO_STATIC_SLOTS - 1u);

    /* Fast path: lock-free probe of the static open-addressed table. */
    for (size_t i = 0; i < IM_ERRNO_STATIC_SLOTS; i++) {
        size_t idx = (start + i) & (IM_ERRNO_STATIC_SLOTS - 1u);
        uintptr_t cur = atomic_load_explicit(&im_errno_slots[idx].tid, memory_order_acquire);
        if (cur == tid) {
            return &im_errno_slots[idx].value;
        }
        if (cur == 0) {
            uintptr_t expected = 0;
            if (atomic_compare_exchange_strong_explicit(
                    &im_errno_slots[idx].tid, &expected, tid,
                    memory_order_acq_rel, memory_order_acquire)) {
                im_errno_slots[idx].value = 0;
                return &im_errno_slots[idx].value;
            }
            if (expected == tid) {
                return &im_errno_slots[idx].value;
            }
        }
    }

    /* Overflow path for >256 threads in a process lifetime. */
    im_spin_lock();
    for (im_errno_node *n = im_errno_overflow; n; n = n->next) {
        if (n->tid == tid) {
            int *p = &n->value;
            im_spin_unlock();
            return p;
        }
    }
    im_errno_node *node = (im_errno_node *)im_alloc(sizeof(im_errno_node));
    if (!node) {
        im_spin_unlock();
        return &im_errno_fallback;
    }
    node->tid = tid;
    node->value = 0;
    node->next = im_errno_overflow;
    im_errno_overflow = node;
    int *p = &node->value;
    im_spin_unlock();
    return p;
}

#else

static _Thread_local int im_tls_errno = 0;

int *IM_LIBC_SYM(_errno)(void) {
    return &im_tls_errno;
}

#endif

#ifndef IM_LIBC_PREFIX

__attribute__((noreturn)) void abort(void) {
    __builtin_trap();
}

void _assert(const char *message, const char *file, unsigned line) {
    (void)message;
    (void)file;
    (void)line;
    abort();
}

char *getenv(const char *name) {
    (void)name;
    return NULL;
}

/* Minimal FILE* stubs for libc++abi abort_message / libunwind diagnostics. */
static unsigned char im_iob_streams[3];

void *__acrt_iob_func(unsigned index) {
    if (index > 2u) index = 2u;
    return &im_iob_streams[index];
}

int fflush(void *stream) {
    (void)stream;
    return 0;
}

int fputc(int c, void *stream) {
    (void)stream;
    return (unsigned char)c;
}

int fputs(const char *s, void *stream) {
    (void)stream;
    return s ? 0 : -1;
}

size_t fwrite(const void *ptr, size_t size, size_t nmemb, void *stream) {
    (void)ptr;
    (void)size;
    (void)stream;
    return nmemb;
}

int vfprintf(void *stream, const char *fmt, va_list ap) {
    (void)stream;
    char buf[256];
    return IM_LIBC_SYM(vsnprintf)(buf, sizeof(buf), fmt, ap);
}

int fprintf(void *stream, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vfprintf(stream, fmt, ap);
    va_end(ap);
    return n;
}

#endif
