#pragma once
/* Shared cross-part RTTI, exception, and unwind fixture declarations (D09 T01 §6). */
#include <cstddef>
#include <cstdint>
#include <typeinfo>

struct CxxRttiBase {
    virtual ~CxxRttiBase();
    virtual int kind() const = 0;
};

struct CxxRttiMixin {
    virtual ~CxxRttiMixin();
    virtual int mixin_tag() const = 0;
};

struct CxxRttiDerivedA : CxxRttiBase {
    ~CxxRttiDerivedA() override;
    int kind() const override;
};

struct CxxRttiDerivedB : CxxRttiBase, CxxRttiMixin {
    ~CxxRttiDerivedB() override;
    int kind() const override;
    int mixin_tag() const override;
};

struct CxxPartError {
    int code;
    int origin;
    explicit CxxPartError(int c, int o) : code(c), origin(o) {}
};

struct CxxDtorTrace {
    int ids[8];
    int count;
    void record(int id) {
        if (count < 8) ids[count++] = id;
    }
};

struct CxxFrameGuard {
    CxxDtorTrace *trace;
    int id;
    CxxFrameGuard(CxxDtorTrace *t, int i) : trace(t), id(i) {}
    ~CxxFrameGuard() { trace->record(id); }
};

/* Implemented in cxx_rtti_part.cpp (compiled into static library cxx_rtti_part_b). */
CxxRttiBase *cxx_part_b_make_derived_b();
void cxx_part_b_destroy(CxxRttiBase *obj);
const std::type_info &cxx_part_b_typeid_of_b();
__attribute__((noinline)) void cxx_part_b_frame3_throw(CxxDtorTrace *trace, int code);
uintptr_t cxx_part_b_frame3_addr();
