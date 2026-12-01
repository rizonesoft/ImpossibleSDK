#include <impossible/base.h>
#include <windows.h>

typedef void (*im_init_fn)(void);
extern im_init_fn __CTOR_LIST__[];
__attribute__((used, section(".CRT$XCA"))) static im_init_fn __im_crt_xca[1] = {0};
__attribute__((used, section(".CRT$XCZ"))) static im_init_fn __im_crt_xcz[1] = {0};

static im_init_fn g_im_tls_exit_runner = NULL;
static im_init_fn g_im_atexit_runner = NULL;

void __im_set_tls_exit_runner(im_init_fn fn) {
    __atomic_store_n(&g_im_tls_exit_runner, fn, __ATOMIC_RELEASE);
}

void __im_set_atexit_runner(im_init_fn fn) {
    __atomic_store_n(&g_im_atexit_runner, fn, __ATOMIC_RELEASE);
}

static void im_run_constructors(void) {
    /* MinGW PE64 ld.lld lays out __CTOR_LIST__ as [-1, fn1, fn2, ..., 0] in link order. */
    uintptr_t first = (uintptr_t)__CTOR_LIST__[0];
    if (first == (uintptr_t)-1) {
        for (size_t i = 1u; __CTOR_LIST__[i] != NULL; i++) {
            __CTOR_LIST__[i]();
        }
    } else {
        for (size_t i = 1u; i <= (size_t)first; i++) {
            if (__CTOR_LIST__[i] != NULL) __CTOR_LIST__[i]();
        }
    }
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
