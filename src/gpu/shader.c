/* Measures the bytes of a compiled shader before Windows sees them. Direct3D holds the checksum itself. */
#include "gpu_state.h"

enum { HEAD = 32, MOST_PARTS = 64, VERTEX = 1, PIXEL = 0 };

static uint32_t word(const uint8_t *at) {
    return (uint32_t)at[0] | (uint32_t)at[1] << 8 | (uint32_t)at[2] << 16 | (uint32_t)at[3] << 24;
}

#define NAME(a, b, c, d) ((uint32_t)(a) | (uint32_t)(b) << 8 | (uint32_t)(c) << 16 | (uint32_t)(d) << 24)

/* The list of what the shader reads: 8 bytes with the count first, then 24 bytes for each. */
enum { INPUT_HEAD = 8, INPUT = 24, MOST_READ = 32 };

bool im_gpu_shader_is_sound(const void *bytes, size_t size, bool vertex) {
    const uint8_t *data = (const uint8_t *)bytes;
    if (!data || size < HEAD || size > 0x7fffffffu) return false;
    /* The name, 16 bytes of checksum, version 1.0, the whole size and the number of parts. */
    if (word(data) != NAME('D', 'X', 'B', 'C') || word(data + 20) != 1u || word(data + 24) != size) return false;
    uint32_t parts = word(data + 28);
    if (parts == 0u || parts > MOST_PARTS || HEAD + 4u * (size_t)parts > size) return false;
    size_t next = HEAD + 4u * (size_t)parts;
    uint32_t code = 0u, inputs = 0u;
    for (uint32_t i = 0u; i < parts; i++) {
        size_t at = word(data + HEAD + 4u * (size_t)i);
        if (at != next || at > size - 8u) return false; /* Each part starts where the one before it ends. */
        size_t length = word(data + at + 4u);
        if (length > size - 8u - at) return false;
        next = (at + 8u + length + 3u) & ~(size_t)3u;
        uint32_t name = word(data + at);
        if (name == NAME('D', 'X', 'I', 'L') || name == NAME('I', 'L', 'D', 'B')) return false;
        if (vertex && name == NAME('I', 'S', 'G', 'N')) {
            uint32_t count = length < INPUT_HEAD ? MOST_READ + 1u : word(data + at + 8u);
            if (++inputs > 1u || count > MOST_READ || INPUT_HEAD + INPUT * (size_t)count > length) return false;
        }
        if (name != NAME('S', 'H', 'E', 'X') && name != NAME('S', 'H', 'D', 'R')) continue;
        if (++code > 1u || length < 8u || length % 4u != 0u) return false;
        /* The kind of shader and version 5.0, then the length in words. */
        if (word(data + at + 8u) != ((vertex ? VERTEX : PIXEL) << 16 | 0x50u) || word(data + at + 12u) != length / 4u) return false;
    }
    return code == 1u && next == size && (!vertex || inputs == 1u);
}

bool im_gpu_shader_reads_buffers(const void *bytes) {
    enum { VERTEX_NUMBER = 6, INSTANCE_NUMBER = 8 };
    const uint8_t *data = (const uint8_t *)bytes;
    for (const uint8_t *place = data + HEAD;; place += 4) {
        const uint8_t *part = data + word(place);
        if (word(part) != NAME('I', 'S', 'G', 'N')) continue;
        for (uint32_t i = 0u, count = word(part + 8); i < count; i++) {
            uint32_t made_by_card = word(part + 8 + INPUT_HEAD + INPUT * i + 8); /* After the place of the name and its number. */
            if (made_by_card != VERTEX_NUMBER && made_by_card != INSTANCE_NUMBER) return true;
        }
        return false;
    }
}
