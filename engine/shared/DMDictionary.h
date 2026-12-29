#pragma once
#include "Pack.h"
#include <arm_neon.h>
#include <stdbool.h>
#include <string.h>

// CPU worker for the immutable direct layout emitted by compactScene.
// Input buffers and mask are trusted products of the scene compiler. They
// must not change during either pass. Coordinates are in unflipped source
// space, output is a row of opaque BGRA8 in the consumer's order.
typedef struct {
    const LookupColors *colors;
    const uint32_t *directory, *mixed;
    const uint8_t *alpha;
    size_t words, stride;
    unsigned width, groups, maskHeight;
} DMSourceRows;

static inline bool dmSourceRows(DMSourceRows *out, const void *data, size_t bytes, unsigned w,
                                const uint8_t *r8, size_t stride, size_t maskBytes, unsigned h) {
    size_t n = mapCount(w);
    if (!out || !data || ((uintptr_t)data & 3u) || !r8 || !n || !h || h > MaxMaskHeight || stride < MaskWidth ||
        stride > maskBytes / h || bytes < sizeof(LookupColors) + n * 4)
        return false;
    const LookupColors *colors = data;
    const uint32_t *map = (const uint32_t *)(colors + 1);
    *out = (DMSourceRows){
        colors, map, map + n, r8, (bytes - sizeof(LookupColors)) / 4 - n, stride, w, (w + GroupX - 1) / GroupX,
        h};
    return true;
}

static inline uint32_t dmMaskColor(const LookupColors *colors, uint32_t op, unsigned alpha) {
    // Match sheetColor at a texel center. Both multiplicands of fma are
    // half. Round the independent product before the fused step.
    float16x4_t a = vreinterpret_f16_u16(vld1_u16(colors->ink[(op >> 22) & 63u]));
    float16x4_t b = vreinterpret_f16_u16(vld1_u16(colors->paper[(op >> 16) & 63u]));
    float16x4_t coverage = vdup_n_f16((float16_t)((float)alpha * (1.0f / 255.0f)));
    float16x4_t c = vfma_f16(vmul_f16(a, coverage), b, vsub_f16(vdup_n_f16(1), coverage));
    uint32x4_t bytes = vcvtnq_u32_f32(vmulq_n_f32(vcvt_f32_f16(c), 255.0f));
    return 0xff000000u | (vgetq_lane_u32(bytes, 0) << 16) | (vgetq_lane_u32(bytes, 1) << 8) |
           vgetq_lane_u32(bytes, 2);
}

static inline uint32_t dmRowPixel(const DMSourceRows *v, unsigned x, unsigned y, uint32_t op) {
    if (!(op & (1u << 30))) return 0xff000000u | op;
    unsigned m = (op & (1u << 28)) ? 255 : 0;
    if (op & (1u << 29)) {
        unsigned u = (x + op) & 127u, t = ((y + (op >> 7)) & 511u) - 1u;
        m = t < v->maskHeight ? v->alpha[t * v->stride + u] : 0;
    }
    return dmMaskColor(v->colors, op, m);
}

static inline bool dmDecodeRow(const DMSourceRows *v, unsigned index, uint32_t *dst, size_t width) {
    const unsigned rows = PackRows * PackHeight;
    if (!v || !dst || width != v->width || index >= rows) return false;
    unsigned y = rows - 1 - index;
    for (unsigned i = 0; i < v->groups; i++) {
        unsigned x = i * GroupX;
        uint32_t op = v->directory[y * v->groups + i];
        unsigned n = width - x < GroupX ? (unsigned)(width - x) : GroupX;
        if (op >> 31) {
            unsigned h = op & 0x7fffffffu;
            if ((size_t)h + n > v->words) return false;
            for (unsigned j = 0; j < n; j++)
                dst[x + j] = dmRowPixel(v, x + j, y, v->mixed[h + j]);
        } else if (op & (1u << 29)) {
            for (unsigned j = 0; j < n; j++)
                dst[x + j] = dmRowPixel(v, x + j, y, op);
        } else {
            uint32_t bg = dmRowPixel(v, x, y, op);
            for (unsigned j = 0; j < n; j++)
                dst[x + j] = bg;
        }
    }
    return true;
}
