/* Cross-part exceptions, RTTI, .pdata/.xdata unwind verification, and emulated TLS fixture (D09 T01 §6). */
#include <impossible/base.h>
#include "unwind_abi.h"
#include "cxx_rtti.h"

#include <atomic>
#include <cstdint>
#include <cstring>
#include <thread>
#include <typeinfo>
#include <vector>

extern "C" void *__real_im_alloc(size_t bytes);
extern "C" void __real_im_free(void *ptr);

static std::atomic<int64_t> g_live_allocs{0};
static std::atomic<int64_t> g_alloc_calls{0};

extern "C" void *__wrap_im_alloc(size_t bytes) {
    void *p = __real_im_alloc(bytes);
    if (p) {
        g_alloc_calls.fetch_add(1, std::memory_order_relaxed);
        g_live_allocs.fetch_add(1, std::memory_order_relaxed);
    }
    return p;
}

extern "C" void __wrap_im_free(void *ptr) {
    if (ptr) {
        g_live_allocs.fetch_sub(1, std::memory_order_relaxed);
    }
    __real_im_free(ptr);
}

CxxRttiDerivedA::~CxxRttiDerivedA() = default;
int CxxRttiDerivedA::kind() const { return 1; }

__attribute__((noinline)) static void cxx_part_a_frame2(CxxDtorTrace *trace, int code) {
    CxxFrameGuard g2(trace, 2);
    asm volatile("" : "+r"(trace), "+r"(code) :: "memory");
    cxx_part_b_frame3_throw(trace, code);
}

__attribute__((noinline)) static void cxx_part_a_frame1(CxxDtorTrace *trace, int code) {
    CxxFrameGuard g1(trace, 1);
    asm volatile("" : "+r"(trace), "+r"(code) :: "memory");
    cxx_part_a_frame2(trace, code);
}

static int run_throw_probe() {
    CxxDtorTrace trace = {{0}, 0};
    int caught_code = 0;
    int caught_origin = 0;
    try {
        cxx_part_a_frame1(&trace, 42);
        return 10;
    } catch (const CxxPartError &err) {
        caught_code = err.code;
        caught_origin = err.origin;
    }
    if (caught_code != 42 || caught_origin != 3) return 11;
    if (trace.count != 3) return 12;
    if (trace.ids[0] != 3 || trace.ids[1] != 2 || trace.ids[2] != 1) return 13;
    return 0;
}

/* Emulated TLS isolation + non-trivial thread_local destructor tracking. */
static thread_local int g_tls_scalar = 7;

struct alignas(64) OverAlignedTls {
    uint64_t words[8];
};
static thread_local OverAlignedTls g_tls_aligned = {{1, 2, 3, 4, 5, 6, 7, 8}};

static std::atomic<int> g_dtor_runs{0};
static std::atomic<int> g_dtor_mismatch{0};

struct NonTrivialTls {
    int expected_id;
    int current_id;
    NonTrivialTls() : expected_id(0), current_id(0) {}
    void set(int id) {
        expected_id = id;
        current_id = id;
    }
    ~NonTrivialTls() {
        if (current_id != expected_id || expected_id <= 0) {
            g_dtor_mismatch.fetch_add(1, std::memory_order_relaxed);
        }
        g_dtor_runs.fetch_add(1, std::memory_order_relaxed);
    }
};

static thread_local NonTrivialTls g_tls_obj;

extern "C" int im_main(void) {
    if (im_has_argument(L"--throw-only")) {
        int rc = run_throw_probe();
        if (rc == 0) im_print("cxx_rtti_throw: OK\n");
        return rc;
    }

    /* 1. Validate PE64 .pdata/.xdata unwind tables via parts/cxx/unwind.c. */
    size_t pdata_count = 0;
    uint32_t pdata_rva = 0, pdata_size = 0;
    if (!im_cxx_unwind_table_info(&pdata_count, &pdata_rva, &pdata_size) || pdata_count < 10u) {
        return 20;
    }
    uint32_t b_rva = 0, e_rva = 0, u_rva = 0;
    if (!im_cxx_unwind_lookup(cxx_part_b_frame3_addr(), &b_rva, &e_rva, &u_rva)) return 21;
    if (!im_cxx_unwind_lookup(reinterpret_cast<uintptr_t>(&cxx_part_a_frame2), &b_rva, &e_rva, &u_rva)) return 22;
    if (!im_cxx_unwind_lookup(reinterpret_cast<uintptr_t>(&cxx_part_a_frame1), &b_rva, &e_rva, &u_rva)) return 23;

    /* 2. Three-frame out-of-line exception unwinding across static part boundary. */
    int throw_rc = run_throw_probe();
    if (throw_rc != 0) return throw_rc;

    /* 3. Cross-part dynamic_cast and typeid. */
    CxxRttiBase *from_b = cxx_part_b_make_derived_b();
    if (!from_b || from_b->kind() != 2) return 30;
    if (typeid(*from_b) != typeid(CxxRttiDerivedB)) return 31;
    if (typeid(*from_b) != cxx_part_b_typeid_of_b()) return 32;
    if (typeid(*from_b) == typeid(CxxRttiDerivedA)) return 33;
    if (!typeid(*from_b).name() || std::strlen(typeid(*from_b).name()) == 0) return 34;

    CxxRttiDerivedB *down_b = dynamic_cast<CxxRttiDerivedB *>(from_b);
    if (!down_b || down_b->mixin_tag() != 202) return 35;
    CxxRttiMixin *cross = dynamic_cast<CxxRttiMixin *>(from_b);
    if (!cross || cross->mixin_tag() != 202) return 36;
    CxxRttiDerivedA *wrong = dynamic_cast<CxxRttiDerivedA *>(from_b);
    if (wrong != nullptr) return 37;
    bool caught_bad_cast = false;
    try {
        CxxRttiDerivedA &bad_ref = dynamic_cast<CxxRttiDerivedA &>(*from_b);
        (void)bad_ref;
    } catch (const std::bad_cast &) {
        caught_bad_cast = true;
    }
    cxx_part_b_destroy(from_b);
    if (!caught_bad_cast) return 38;

    /* 4. Multi-thread emulated TLS isolation (main value must not leak into workers). */
    g_tls_scalar = 100;
    if ((reinterpret_cast<uintptr_t>(&g_tls_aligned) & 63u) != 0u) return 40;
    std::atomic<int> iso_fail{0};
    auto iso_worker = [&](int id) {
        if (g_tls_scalar != 7) iso_fail.fetch_add(1, std::memory_order_relaxed);
        g_tls_scalar = 200 + id;
        std::this_thread::yield();
        if (g_tls_scalar != 200 + id) iso_fail.fetch_add(1, std::memory_order_relaxed);
    };
    {
        std::thread t1(iso_worker, 1);
        std::thread t2(iso_worker, 2);
        t1.join();
        t2.join();
    }
    if (iso_fail.load() != 0 || g_tls_scalar != 100) return 41;

    /* 5. 1,000-thread emulated TLS cleanup + non-trivial destructor + zero im_alloc growth. */
    constexpr int kTotalThreads = 1000;
    constexpr int kBatch = 4;
    const int64_t base_live = g_live_allocs.load(std::memory_order_seq_cst);
    const int64_t base_calls = g_alloc_calls.load(std::memory_order_seq_cst);
    std::atomic<int> align_fail{0};
    for (int batch_start = 0; batch_start < kTotalThreads; batch_start += kBatch) {
        std::thread batch[kBatch];
        for (int k = 0; k < kBatch; ++k) {
            int tid = batch_start + k + 1;
            batch[k] = std::thread([&, tid]() {
                if ((reinterpret_cast<uintptr_t>(&g_tls_aligned) & 63u) != 0u) {
                    align_fail.fetch_add(1, std::memory_order_relaxed);
                }
                g_tls_aligned.words[0] = static_cast<uint64_t>(tid);
                g_tls_scalar = tid;
                g_tls_obj.set(tid);
                if (g_tls_scalar != tid || g_tls_aligned.words[0] != static_cast<uint64_t>(tid)) {
                    align_fail.fetch_add(1, std::memory_order_relaxed);
                }
            });
        }
        for (int k = 0; k < kBatch; ++k) {
            batch[k].join();
        }
    }
    const int64_t after_live = g_live_allocs.load(std::memory_order_seq_cst);
    const int64_t after_calls = g_alloc_calls.load(std::memory_order_seq_cst);
    if (align_fail.load() != 0) return 50;
    if (g_dtor_mismatch.load() != 0) return 51;
    if (g_dtor_runs.load() != kTotalThreads) return 52;
    if (after_calls - base_calls < kTotalThreads * 2) return 53;
    if (after_live != base_live) return 54;

    im_print("cxx_rtti: OK\n");
    return 0;
}
