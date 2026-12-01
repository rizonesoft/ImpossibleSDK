/* Shared C/C++ ABI declarations for libc++ external threading (D09 T01 §4).
   Included by parts/cxx/threading.c (C23) and inside _LIBCPP_BEGIN_NAMESPACE_STD
   by parts/cxx/__external_threading (C++23). Zero Windows headers. */
#pragma once

#ifndef __cplusplus
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <time.h>
#endif

/* Absolute wall-clock timestamp used by timed condition-variable waits. */
typedef struct timespec __libcpp_timespec_t;

/* Non-recursive mutex storage: Tier 0 SRW lock word plus atomic owner thread ID. */
typedef struct im_libcpp_mutex {
    void *srw;
    uint32_t owner;
} __libcpp_mutex_t;

/* Recursive mutex storage: Tier 0 SRW lock word, atomic owner thread ID, and nesting depth. */
typedef struct im_libcpp_recursive_mutex {
    void *srw;
    uint32_t owner;
    uint32_t depth;
} __libcpp_recursive_mutex_t;

/* Condition variable storage backed by a Tier 0 Windows CONDITION_VARIABLE word. */
typedef struct im_libcpp_condvar {
    void *cv;
} __libcpp_condvar_t;

/* One-time initialisation flag backed by INIT_ONCE. */
typedef uintptr_t __libcpp_exec_once_flag;

/* Scalar thread identifier (Windows DWORD thread ID). */
typedef uint32_t __libcpp_thread_id;

/* Opaque thread handle (Windows HANDLE cast to uintptr_t, 0 when empty). */
typedef uintptr_t __libcpp_thread_t;

/* Thread-local storage key index (Windows FLS slot index). */
typedef uint32_t __libcpp_tls_key;

#ifdef __cplusplus
static_assert(sizeof(__libcpp_mutex_t) == 16, "mutex ABI size");
static_assert(sizeof(__libcpp_recursive_mutex_t) == 16, "recursive mutex ABI size");
static_assert(sizeof(__libcpp_condvar_t) == 8, "condvar ABI size");
static_assert(sizeof(__libcpp_thread_id) == 4, "thread id ABI size");
static_assert(sizeof(__libcpp_thread_t) == sizeof(uintptr_t), "thread handle ABI size");
static_assert(sizeof(__libcpp_tls_key) == 4, "tls key ABI size");
extern "C" {
#else
_Static_assert(sizeof(__libcpp_mutex_t) == 16, "mutex ABI size");
_Static_assert(sizeof(__libcpp_recursive_mutex_t) == 16, "recursive mutex ABI size");
_Static_assert(sizeof(__libcpp_condvar_t) == 8, "condvar ABI size");
_Static_assert(sizeof(__libcpp_thread_id) == 4, "thread id ABI size");
_Static_assert(sizeof(__libcpp_thread_t) == sizeof(uintptr_t), "thread handle ABI size");
_Static_assert(sizeof(__libcpp_tls_key) == 4, "tls key ABI size");
#endif

/* Sleeps the calling thread for at least ns nanoseconds using monotonic elapsed time. */
void __im_thread_sleep_ns(long long ns);

/* Initialises a recursive mutex storage block. */
int __libcpp_recursive_mutex_init(__libcpp_recursive_mutex_t *m);

/* Acquires a recursive mutex, incrementing nesting depth if already held by the caller. */
int __libcpp_recursive_mutex_lock(__libcpp_recursive_mutex_t *m);

/* Attempts to acquire a recursive mutex without blocking. */
bool __libcpp_recursive_mutex_trylock(__libcpp_recursive_mutex_t *m);

/* Releases one recursion level of a recursive mutex held by the caller. */
int __libcpp_recursive_mutex_unlock(__libcpp_recursive_mutex_t *m);

/* Destroys a recursive mutex; returns EBUSY if still owned. */
int __libcpp_recursive_mutex_destroy(__libcpp_recursive_mutex_t *m);

/* Acquires a non-recursive mutex exclusively. */
int __libcpp_mutex_lock(__libcpp_mutex_t *m);

/* Attempts to acquire a non-recursive mutex without blocking. */
bool __libcpp_mutex_trylock(__libcpp_mutex_t *m);

/* Releases a non-recursive mutex held by the caller; returns EPERM if not owned. */
int __libcpp_mutex_unlock(__libcpp_mutex_t *m);

/* Destroys a non-recursive mutex; returns EBUSY if still owned. */
int __libcpp_mutex_destroy(__libcpp_mutex_t *m);

/* Wakes one thread waiting on condition variable cv. */
int __libcpp_condvar_signal(__libcpp_condvar_t *cv);

/* Wakes all threads waiting on condition variable cv. */
int __libcpp_condvar_broadcast(__libcpp_condvar_t *cv);

/* Atomically unlocks m, waits on cv, and re-acquires m before returning. */
int __libcpp_condvar_wait(__libcpp_condvar_t *cv, __libcpp_mutex_t *m);

/* Waits on cv until signalled or the absolute wall-clock deadline ts passes. */
int __libcpp_condvar_timedwait(__libcpp_condvar_t *cv, __libcpp_mutex_t *m, __libcpp_timespec_t *ts);

/* Destroys condition variable cv. */
int __libcpp_condvar_destroy(__libcpp_condvar_t *cv);

/* Invokes init_routine exactly once across all threads sharing flag. */
int __libcpp_execute_once(__libcpp_exec_once_flag *flag, void (*init_routine)(void));

/* Returns true when two thread identifiers refer to the same thread. */
bool __libcpp_thread_id_equal(__libcpp_thread_id t1, __libcpp_thread_id t2);

/* Strict weak ordering on thread identifiers for associative containers. */
bool __libcpp_thread_id_less(__libcpp_thread_id t1, __libcpp_thread_id t2);

/* Returns true when thread handle slot t is null or empty. */
bool __libcpp_thread_isnull(const __libcpp_thread_t *t);

/* Starts a new OS thread running func(arg) and stores its handle in *t on success. */
int __libcpp_thread_create(__libcpp_thread_t *t, void *(*func)(void *), void *arg);

/* Returns the identifier of the calling thread. */
__libcpp_thread_id __libcpp_thread_get_current_id(void);

/* Returns the identifier of the thread referenced by handle *t. */
__libcpp_thread_id __libcpp_thread_get_id(const __libcpp_thread_t *t);

/* Waits for thread *t to exit, closes its handle, and clears *t; returns EDEADLK on live self-join. */
int __libcpp_thread_join(__libcpp_thread_t *t);

/* Detaches thread *t, closing the caller's handle and clearing *t. */
int __libcpp_thread_detach(__libcpp_thread_t *t);

/* Yields the remainder of the calling thread's time slice. */
void __libcpp_thread_yield(void);

/* Allocates a thread-local storage key with optional thread-exit destructor at_exit. */
int __libcpp_tls_create(__libcpp_tls_key *key, void (*at_exit)(void *));

/* Reads the calling thread's value stored under TLS key. */
void *__libcpp_tls_get(__libcpp_tls_key key);

/* Stores val for the calling thread under TLS key. */
int __libcpp_tls_set(__libcpp_tls_key key, void *val);

#ifdef __cplusplus
}
#endif
