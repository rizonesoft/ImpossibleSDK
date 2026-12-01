#include <impossible/base.h>
#include <windows.h>

typedef void (*im_init_fn)(void);
extern im_init_fn __CTOR_LIST__[];
/* Sorts strictly after .ctors (default priority, forward link order) and strictly before
   .ctors.00000..65434 (explicit priorities 65535..101, reverse priority order). Non-NULL so
   the NULL-terminated __CTOR_LIST__ scan crosses it cleanly. */
__attribute__((used, section(".ctors.0"))) static im_init_fn __im_ctors_prio_sep = (im_init_fn)(uintptr_t)1;
__attribute__((used, section(".CRT$XCA"))) static im_init_fn __im_crt_xca[1] = {0};
__attribute__((used, section(".CRT$XCZ"))) static im_init_fn __im_crt_xcz[1] = {0};

static im_init_fn g_im_tls_exit_runner = NULL;
static im_init_fn g_im_atexit_runner = NULL;
static int g_im_immediate_exit = 0;

void __im_set_tls_exit_runner(im_init_fn fn) {
    __atomic_store_n(&g_im_tls_exit_runner, fn, __ATOMIC_RELEASE);
}

void __im_set_atexit_runner(im_init_fn fn) {
    __atomic_store_n(&g_im_atexit_runner, fn, __ATOMIC_RELEASE);
}

void __im_mark_immediate_exit(void) {
    __atomic_store_n(&g_im_immediate_exit, 1, __ATOMIC_RELEASE);
}

bool __im_is_immediate_exit(void) {
    return __atomic_load_n(&g_im_immediate_exit, __ATOMIC_ACQUIRE) != 0;
}

static void im_run_constructors(void) {
    /* MinGW PE64 ld.lld lays out __CTOR_LIST__ as:
       [-1, default_ctors (forward link order)..., __im_ctors_prio_sep,
        explicit_priority_ctors (lowest-priority first, highest-priority last)..., 0]. */
    uintptr_t first = (uintptr_t)__CTOR_LIST__[0];
    size_t count = 0u;
    if (first == (uintptr_t)-1) {
        while (__CTOR_LIST__[count + 1u] != NULL) count++;
    } else {
        count = (size_t)first;
    }
    size_t sep = count + 1u;
    for (size_t i = 1u; i <= count; i++) {
        if (&__CTOR_LIST__[i] == &__im_ctors_prio_sep) {
            sep = i;
            break;
        }
    }
    /* 1) Run explicit-priority constructors (priority 101 before 200 before 65535). */
    if (sep <= count) {
        for (size_t i = count; i > sep; i--) {
            if (__CTOR_LIST__[i] != NULL) __CTOR_LIST__[i]();
        }
    }
    /* 2) Run default-priority constructors in forward link order. */
    size_t def_end = (sep <= count) ? (sep - 1u) : count;
    for (size_t i = 1u; i <= def_end; i++) {
        if (__CTOR_LIST__[i] != NULL) __CTOR_LIST__[i]();
    }
    /* 3) Run MSVC-style .CRT$XCU initializers in forward order. */
    uintptr_t cur = (uintptr_t)&__im_crt_xca[1];
    uintptr_t end = (uintptr_t)&__im_crt_xcz[0];
    while (cur + sizeof(im_init_fn) <= end) {
        im_init_fn fn = *(const im_init_fn *)cur;
        if (fn) fn();
        cur += sizeof(im_init_fn);
    }
}

void __im_run_normal_exit(void) {
    im_init_fn tls_fn = __atomic_load_n(&g_im_tls_exit_runner, __ATOMIC_ACQUIRE);
    if (tls_fn) tls_fn();
    im_init_fn atexit_fn = __atomic_load_n(&g_im_atexit_runner, __ATOMIC_ACQUIRE);
    if (atexit_fn) atexit_fn();
}

__attribute__((noreturn)) void __im_exit_process(int code) {
    ExitProcess((UINT)code);
}

/* The linker's entry point: there is no C runtime. */
__attribute__((noreturn)) void impossible_start(void) {
    im_run_constructors();
    int code = im_main();
    __im_run_normal_exit();
    ExitProcess((UINT)code);
}

void *im_alloc(size_t bytes) {
    return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, bytes);
}

void im_free(void *memory) {
    if (memory) HeapFree(GetProcessHeap(), 0, memory);
}

/* Steps over one argument. A backslash before a quote makes it an ordinary
   character, except in the program name, where Windows has no escapes. */
static const wchar_t *skip(const wchar_t *at, bool escapes) {
    size_t slashes = 0;
    for (bool quoted = false; *at && (quoted || (*at != L' ' && *at != L'\t')); at++) {
        if (*at == L'"' && !(escapes && slashes % 2)) quoted = !quoted;
        slashes = *at == L'\\' ? slashes + 1 : 0;
    }
    return at;
}

bool im_has_argument(const wchar_t *argument) {
    const wchar_t *at = skip(GetCommandLineW(), false);
    while (*at) {
        while (*at == L' ' || *at == L'\t') at++;
        const wchar_t *end = at, *want = argument;
        while (*want && *end == *want) end++, want++;
        if (end != at && !*want && (!*end || *end == L' ' || *end == L'\t')) return true;
        at = skip(at, true);
    }
    return false;
}
