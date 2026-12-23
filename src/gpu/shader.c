/* Measures the bytes of a compiled shader before Windows sees them. Direct3D holds the checksum itself. */
#include "gpu_state.h"

enum { HEAD = 32, MOST_PARTS = 64, VERTEX = 1, PIXEL = 0 };

static uint32_t word(const uint8_t *at) {
    return (uint32_t)at[0] | (uint32_t)at[1] << 8 | (uint32_t)at[2] << 16 | (uint32_t)at[3] << 24;
}

#define NAME(a, b, c, d) ((uint32_t)(a) | (uint32_t)(b) << 8 | (uint32_t)(c) << 16 | (uint32_t)(d) << 24)

bool im_gpu_shader_is_sound(const void *bytes, size_t size, bool vertex) {
    const uint8_t *data = (const uint8_t *)bytes;
    if (!data || size < HEAD || size > 0x7fffffffu) return false;
    /* The name, 16 bytes of checksum, version 1.0, the whole size and the number of parts. */
    if (word(data) != NAME('D', 'X', 'B', 'C') || word(data + 20) != 1u || word(data + 24) != size) return false;
    uint32_t parts = word(data + 28);
    if (parts == 0u || parts > MOST_PARTS || HEAD + 4u * (size_t)parts > size) return false;
    size_t next = HEAD + 4u * (size_t)parts;
    uint32_t code = 0u;
    for (uint32_t i = 0u; i < parts; i++) {
        size_t at = word(data + HEAD + 4u * (size_t)i);
        if (at != next || at > size - 8u) return false; /* Each part starts where the one before it ends. */
        size_t length = word(data + at + 4u);
        if (length > size - 8u - at) return false;
        next = (at + 8u + length + 3u) & ~(size_t)3u;
        uint32_t name = word(data + at);
        if (name == NAME('D', 'X', 'I', 'L') || name == NAME('I', 'L', 'D', 'B')) return false;
        if (name != NAME('S', 'H', 'E', 'X') && name != NAME('S', 'H', 'D', 'R')) continue;
        if (++code > 1u || length < 8u || length % 4u != 0u) return false;
        /* The kind of shader and version 5.0, then the length in words. */
        if (word(data + at + 8u) != ((vertex ? VERTEX : PIXEL) << 16 | 0x50u) || word(data + at + 12u) != length / 4u) return false;
    }
    return code == 1u && next == size;
}
