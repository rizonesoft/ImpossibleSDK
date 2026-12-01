/* Emulated thread-local storage (__emutls_get_address) over §4 TLS keys (D09 T01 §5/§6).
   Each thread's TLS variable storage is allocated on first access and automatically freed on
   thread exit by the FLS destructor registered via __libcpp_tls_create. Zero Windows headers. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <impossible/base.h>
#include "threading_abi.h"

typedef struct im_emutls_control {
    size_t size;
    size_t align;
    union {
        uintptr_t offset;
        void *ptr;
    } object;
    void *templ;
} im_emutls_control;

typedef struct im_emutls_array {
    size_t cap;
    void **slots;
} im_emutls_array;

static __libcpp_mutex_t g_emutls_mu;
static __libcpp_exec_once_flag g_emutls_once = 0;
static __libcpp_tls_key g_emutls_key = 0;
static uintptr_t g_emutls_next_idx = 0;
static bool g_emutls_key_ready = false;

static void im_emutls_free_aligned(void *ptr) {
    if (!ptr) return;
    void *raw = ((void **)ptr)[-1];
    im_free(raw);
}

static void *im_emutls_alloc_aligned(size_t size, size_t align) {
    if (align < sizeof(void *)) align = sizeof(void *);
    if (size == 0u) size = 1u;
    size_t extra = align - 1u + sizeof(void *);
    if (size > SIZE_MAX - extra) return NULL;
    unsigned char *raw = (unsigned char *)im_alloc(size + extra);
    if (!raw) return NULL;
    uintptr_t base = (uintptr_t)(raw + sizeof(void *));
    uintptr_t aligned = (base + (align - 1u)) & ~(uintptr_t)(align - 1u);
    ((void **)aligned)[-1] = raw;
    return (void *)aligned;
}

static void im_emutls_thread_dtor(void *raw) {
    im_emutls_array *arr = (im_emutls_array *)raw;
    if (!arr) return;
    for (size_t i = 0; i < arr->cap; i++) {
        if (arr->slots[i]) {
            im_emutls_free_aligned(arr->slots[i]);
        }
    }
    im_free(arr->slots);
    im_free(arr);
}

static _Noreturn void im_emutls_fatal(void) {
    __builtin_trap();
}

static void im_emutls_init_key(void) {
    if (__libcpp_tls_create(&g_emutls_key, im_emutls_thread_dtor) == 0) {
        g_emutls_key_ready = true;
    }
}

void *__emutls_get_address(im_emutls_control *ctrl) {
    if (!ctrl) im_emutls_fatal();
    (void)__libcpp_execute_once(&g_emutls_once, im_emutls_init_key);
    if (!g_emutls_key_ready) im_emutls_fatal();

    uintptr_t idx = __atomic_load_n(&ctrl->object.offset, __ATOMIC_ACQUIRE);
    if (idx == 0u) {
        (void)__libcpp_mutex_lock(&g_emutls_mu);
        idx = __atomic_load_n(&ctrl->object.offset, __ATOMIC_RELAXED);
        if (idx == 0u) {
            idx = ++g_emutls_next_idx;
            __atomic_store_n(&ctrl->object.offset, idx, __ATOMIC_RELEASE);
        }
        (void)__libcpp_mutex_unlock(&g_emutls_mu);
    }

    size_t slot = (size_t)(idx - 1u);
    im_emutls_array *arr = (im_emutls_array *)__libcpp_tls_get(g_emutls_key);
    if (!arr) {
        arr = (im_emutls_array *)im_alloc(sizeof(*arr));
        if (!arr) im_emutls_fatal();
        if (__libcpp_tls_set(g_emutls_key, arr) != 0) {
            im_free(arr);
            im_emutls_fatal();
        }
    }
    if (slot >= arr->cap) {
        size_t new_cap = arr->cap ? arr->cap * 2u : 16u;
        while (new_cap <= slot) {
            if (new_cap > (SIZE_MAX / 2u) / sizeof(void *)) im_emutls_fatal();
            new_cap *= 2u;
        }
        void **new_slots = (void **)im_alloc(new_cap * sizeof(void *));
        if (!new_slots) im_emutls_fatal();
        if (arr->slots) {
            memcpy(new_slots, arr->slots, arr->cap * sizeof(void *));
            im_free(arr->slots);
        }
        arr->slots = new_slots;
        arr->cap = new_cap;
    }
    if (!arr->slots[slot]) {
        void *mem = im_emutls_alloc_aligned(ctrl->size, ctrl->align);
        if (!mem) im_emutls_fatal();
        if (ctrl->templ && ctrl->size > 0u) {
            memcpy(mem, ctrl->templ, ctrl->size);
        }
        arr->slots[slot] = mem;
    }
    return arr->slots[slot];
}
