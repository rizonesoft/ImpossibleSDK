/* Main lifecycle fixture for D09 T01 §7: constructors, destructors, atexit, __cxa_atexit,
   __cxa_finalize, OOM registration resilience, TLS-before-static teardown, exit, _Exit, terminate. */
#include <impossible/base.h>
#include <impossible/file.h>
#include "cxx_lifecycle.h"

#include <atomic>
#include <cstring>
#include <exception>

extern "C" void *__real_im_alloc(size_t bytes);
extern "C" void __real_im_free(void *ptr);

static std::atomic<int> g_fail_next_alloc{0};

extern "C" void *__wrap_im_alloc(size_t bytes) {
    if (g_fail_next_alloc.exchange(0, std::memory_order_acq_rel) != 0) {
        return nullptr;
    }
    return __real_im_alloc(bytes);
}

extern "C" void __wrap_im_free(void *ptr) {
    __real_im_free(ptr);
}

static int g_ctors[128];
static int g_ctor_count = 0;
static int g_xcu_count = 0;

static int g_atexit_ids[128];
static int g_atexit_count = 0;

static char g_log_buf[8192];
static size_t g_log_len = 0;
static const char *g_log_path = "lifecycle.log";

static void append_str(const char *s) {
    size_t n = std::strlen(s);
    if (g_log_len + n < sizeof(g_log_buf) - 1u) {
        std::memcpy(g_log_buf + g_log_len, s, n);
        g_log_len += n;
        g_log_buf[g_log_len] = '\0';
    }
}

static void append_int(int v) {
    char tmp[16];
    size_t n = 0;
    if (v < 0) {
        append_str("-");
        v = -v;
    }
    do {
        tmp[n++] = static_cast<char>('0' + (v % 10));
        v /= 10;
    } while (v > 0);
    while (n > 0) {
        char ch[2] = {tmp[--n], '\0'};
        append_str(ch);
    }
}

void lc_record_ctor(int id) {
    if (g_ctor_count < 128) g_ctors[g_ctor_count++] = id;
}

void lc_record_xcu(void) {
    g_xcu_count++;
}

void lc_record_event(const char *tag) {
    append_str(tag);
    append_str("\n");
}

void lc_record_atexit_id(int id) {
    if (g_atexit_count < 128) g_atexit_ids[g_atexit_count++] = id;
    append_str("ATEXIT:");
    append_int(id);
    append_str("\n");
}

void lc_set_log_path(const char *path) {
    g_log_path = path;
}

void lc_flush_log(const char *path) {
    (void)im_write(path, g_log_buf, g_log_len, true, "lc");
}

/* Namespace-scope static object whose destructor writes the final ordered trace to disk. */
struct StaticLogFlusher {
    bool alive;
    StaticLogFlusher() : alive(true) {
        lc_record_event("STATIC_CTOR");
    }
    ~StaticLogFlusher() {
        lc_record_event("STATIC_DTOR");
        alive = false;
        lc_flush_log(g_log_path);
    }
};
static StaticLogFlusher g_flusher;

/* Main-thread thread_local object: must be destroyed BEFORE StaticLogFlusher::~StaticLogFlusher(). */
struct MainTlsGuard {
    bool armed;
    MainTlsGuard() : armed(false) {}
    ~MainTlsGuard() {
        if (armed) {
            if (g_flusher.alive) {
                lc_record_event("TLS_DTOR_BEFORE_STATIC");
            } else {
                lc_record_event("TLS_DTOR_AFTER_STATIC_BUG");
            }
        }
    }
};
static thread_local MainTlsGuard g_main_tls;

/* Selective __cxa_finalize(dso) test state. */
static int g_dso_order[8];
static int g_dso_count = 0;
static void dso_cb(void *arg) {
    int id = static_cast<int>(reinterpret_cast<intptr_t>(arg));
    if (g_dso_count < 8) g_dso_order[g_dso_count++] = id;
}

/* OOM registration resilience test state. */
static int g_oom_order[4];
static int g_oom_count = 0;
static void oom_cb_1(void) { if (g_oom_count < 4) g_oom_order[g_oom_count++] = 1; }
static void oom_cb_2(void) { if (g_oom_count < 4) g_oom_order[g_oom_count++] = 2; }
static void oom_cb_fail(void) { if (g_oom_count < 4) g_oom_order[g_oom_count++] = 99; }

/* Terminate test guard. */
struct ForbiddenFrameGuard {
    ~ForbiddenFrameGuard() {
        lc_record_event("FORBIDDEN_FRAME_DTOR");
        lc_flush_log(g_log_path);
    }
};
static void forbidden_atexit_cb(void) {
    lc_record_event("FORBIDDEN_ATEXIT");
    lc_flush_log(g_log_path);
}

extern "C" int im_main(void) {
    lc_record_event("IM_MAIN_START");

    /* 1. Verify all 100 static constructors ran in exact link order (TU1 0..49, TU2 50..99) + .CRT$XCU. */
    if (g_ctor_count != 100 || g_xcu_count != 1) return 10;
    for (int i = 0; i < 100; ++i) {
        if (g_ctors[i] != i) return 11;
    }

    if (im_has_argument(L"--terminate")) {
        ForbiddenFrameGuard live_guard;
        (void)live_guard;
        (void)atexit(forbidden_atexit_cb);
        lc_record_event("PRE_TERMINATE");
        lc_flush_log(g_log_path);
        std::terminate();
    }

    if (im_has_argument(L"--quick-exit")) {
        g_main_tls.armed = true;
        (void)atexit(forbidden_atexit_cb);
        lc_record_event("PRE_QUICK_EXIT");
        lc_flush_log(g_log_path);
        _Exit(11);
    }

    /* 2. Selective __cxa_finalize(dso) across two DSO tokens + repeated call idempotence. */
    static int dso1 = 1, dso2 = 2;
    if (__cxa_atexit(dso_cb, reinterpret_cast<void *>(101), &dso1) != 0) return 20;
    if (__cxa_atexit(dso_cb, reinterpret_cast<void *>(201), &dso2) != 0) return 21;
    if (__cxa_atexit(dso_cb, reinterpret_cast<void *>(102), &dso1) != 0) return 22;
    if (__cxa_atexit(dso_cb, reinterpret_cast<void *>(202), &dso2) != 0) return 23;
    __cxa_finalize(&dso1);
    __cxa_finalize(&dso1); /* Repeated call must be a no-op. */
    if (g_dso_count != 2 || g_dso_order[0] != 102 || g_dso_order[1] != 101) return 24;
    __cxa_finalize(&dso2);
    if (g_dso_count != 4 || g_dso_order[2] != 202 || g_dso_order[3] != 201) return 25;

    /* 3. OOM failure on registration returns non-zero and leaves prior/subsequent registrations intact. */
    static int dso_oom = 3;
    if (__cxa_atexit([](void *) { oom_cb_1(); }, nullptr, &dso_oom) != 0) return 30;
    g_fail_next_alloc.store(1, std::memory_order_release);
    if (atexit(oom_cb_fail) == 0) return 31;
    if (__cxa_atexit([](void *) { oom_cb_2(); }, nullptr, &dso_oom) != 0) return 32;
    __cxa_finalize(&dso_oom);
    if (g_oom_count != 2 || g_oom_order[0] != 2 || g_oom_order[1] != 1) return 33;

    /* 4. Arm main-thread TLS destructor + register 64 atexit/__cxa_atexit handlers across TU1 and TU2. */
    g_main_tls.armed = true;
    lc_tu1_register_atexit_batch();
    lc_tu2_register_atexit_batch();
    lc_record_event("IM_MAIN_END");

    if (im_has_argument(L"--std-exit")) {
        exit(9);
    }
    return 7;
}
