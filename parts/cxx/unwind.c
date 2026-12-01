/* PE64 .pdata / .xdata unwind table validator and lookup (D09 T01 §6).
   On Windows x86_64, static PE images have their Exception Directory (.pdata / .xdata) mapped
   by the loader for SEH RtlLookupFunctionEntry / RaiseException / RtlUnwindEx; this module
   validates and queries the image's unwind tables directly from __ImageBase without <windows.h>. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "unwind_abi.h"

extern const uint8_t __ImageBase[];

typedef struct im_runtime_function {
    uint32_t begin_rva;
    uint32_t end_rva;
    uint32_t unwind_rva;
} im_runtime_function;

static uint16_t im_rd16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t im_rd32(const uint8_t *p) {
    return (uint32_t)p[0]
         | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16)
         | ((uint32_t)p[3] << 24);
}

static bool im_read_exception_dir(const uint8_t *base, uint32_t *image_size_out,
                                  uint32_t *pdata_rva_out, uint32_t *pdata_size_out) {
    if (base[0] != 'M' || base[1] != 'Z') return false;
    uint32_t pe = im_rd32(base + 0x3Cu);
    if (pe < 0x40u || pe > 0x10000u) return false;
    if (base[pe] != 'P' || base[pe + 1u] != 'E' || base[pe + 2u] != 0u || base[pe + 3u] != 0u) {
        return false;
    }
    uint16_t machine = im_rd16(base + pe + 4u);
    uint16_t opt_size = im_rd16(base + pe + 20u);
    if (machine != 0x8664u || opt_size < 144u) return false;
    const uint8_t *opt = base + pe + 24u;
    if (im_rd16(opt) != 0x020Bu) return false;
    uint32_t image_size = im_rd32(opt + 56u);
    uint32_t dir_count = im_rd32(opt + 108u);
    if (dir_count <= 3u || image_size < 0x1000u) return false;
    /* Data Directory index 3 = IMAGE_DIRECTORY_ENTRY_EXCEPTION (.pdata). */
    uint32_t pdata_rva = im_rd32(opt + 112u + 3u * 8u);
    uint32_t pdata_size = im_rd32(opt + 112u + 3u * 8u + 4u);
    if (pdata_rva == 0u || pdata_size < sizeof(im_runtime_function)) return false;
    if ((pdata_size % sizeof(im_runtime_function)) != 0u) return false;
    if (pdata_rva > image_size || pdata_size > image_size - pdata_rva) return false;
    *image_size_out = image_size;
    *pdata_rva_out = pdata_rva;
    *pdata_size_out = pdata_size;
    return true;
}

bool im_cxx_unwind_table_info(size_t *entry_count, uint32_t *pdata_rva, uint32_t *pdata_size) {
    const uint8_t *base = __ImageBase;
    uint32_t image_size = 0u, rva = 0u, size = 0u;
    if (!im_read_exception_dir(base, &image_size, &rva, &size)) return false;

    size_t count = size / sizeof(im_runtime_function);
    const im_runtime_function *table = (const im_runtime_function *)(base + rva);
    uint32_t prev_end = 0u;
    for (size_t i = 0; i < count; i++) {
        uint32_t b = table[i].begin_rva;
        uint32_t e = table[i].end_rva;
        uint32_t u = table[i].unwind_rva;
        if (b >= e || e > image_size) return false;
        if (i > 0u && b < prev_end) return false;
        prev_end = e;
        /* Chained or primary UNWIND_INFO in .xdata (version 1 or 2). */
        uint32_t u_addr = u & ~1u;
        if (u_addr == 0u || u_addr + 4u > image_size) return false;
        if ((u & 1u) == 0u) {
            uint8_t ver = base[u_addr] & 0x07u;
            if (ver != 1u && ver != 2u) return false;
        }
    }
    if (entry_count) *entry_count = count;
    if (pdata_rva) *pdata_rva = rva;
    if (pdata_size) *pdata_size = size;
    return true;
}

bool im_cxx_unwind_lookup(uintptr_t pc, uint32_t *begin_rva, uint32_t *end_rva, uint32_t *unwind_rva) {
    const uint8_t *base = __ImageBase;
    uintptr_t base_addr = (uintptr_t)base;
    uint32_t image_size = 0u, rva = 0u, size = 0u;
    if (!im_read_exception_dir(base, &image_size, &rva, &size)) return false;
    if (pc < base_addr || (pc - base_addr) >= (uintptr_t)image_size) return false;

    uint32_t target = (uint32_t)(pc - base_addr);
    size_t lo = 0u;
    size_t hi = size / sizeof(im_runtime_function);
    const im_runtime_function *table = (const im_runtime_function *)(base + rva);
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2u;
        if (target < table[mid].begin_rva) {
            hi = mid;
        } else if (target >= table[mid].end_rva) {
            lo = mid + 1u;
        } else {
            if (begin_rva) *begin_rva = table[mid].begin_rva;
            if (end_rva) *end_rva = table[mid].end_rva;
            if (unwind_rva) *unwind_rva = table[mid].unwind_rva;
            return true;
        }
    }
    return false;
}
