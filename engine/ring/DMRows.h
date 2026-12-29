#pragma once
#include "DMEdges.h"
#if defined(__aarch64__) && !defined(DM_SCALAR)
#include <arm_neon.h>
#endif

// Immutable per-generation compressed paint and its vertical gradients.
// The worker reads straight from the completed BGRA8 Metal paint. All
// widths, offsets and strides below are expressed in pixels.
typedef struct {
    uint16_t x, n;
    uint32_t bgra;
} DMSolid;
typedef struct {
    uint32_t a[4], b[4];
} DMBatch;
typedef struct {
    unsigned solid, edge, batch;
} DMRange;
typedef struct {
    DMRange *start;
    DMSolid *colors;
    DMEdge *edges;
    DMBatch *batches;
    uint16_t *x;
    unsigned width, period;
    size_t bytes, different;
} DMRows;

static inline void dmRowsDispose(DMRows *v) {
    if (!v) return;
    free(v->start);
    free(v->colors);
    free(v->edges);
    free(v->batches);
    free(v->x);
    *v = (DMRows){0};
}

static inline size_t dmRowsBytes(DMRange z, unsigned period) {
    return sizeof(DMRange) * (period + 1u) + (size_t)z.solid * sizeof(DMSolid) +
           (size_t)z.edge * sizeof(DMEdge) + (size_t)z.batch * (sizeof(DMBatch) + sizeof(uint16_t));
}

static inline void dmColorRun(DMRows *r, DMRange *c, unsigned x, unsigned n, uint32_t a, uint32_t b) {
    if (r->edges) r->edges[c->edge] = (DMEdge){(uint16_t)x, (uint16_t)n, a, b};
    c->edge++;
}

// The caller keeps the source immutable for both passes. Count before
// allocating. Reject dense pages early, without retaining a partial cache.
static inline bool dmRowsBuild(DMRows *out, const uint32_t *pixels, size_t length, unsigned w, unsigned p,
                               size_t pitch, size_t cap) {
    if (!out || out->start || out->colors || out->edges || out->x || out->batches || !pixels || w < 1 ||
        w > 16384 || !p || p > 16384 || pitch < w || pitch > length / p ||
        pitch > SIZE_MAX / sizeof(*pixels) / p)
        return false;
    DMRows v = {.width = w, .period = p};
    if (cap < sizeof(DMRange) * (p + 1u)) return false;
    v.start = malloc(sizeof(DMRange) * (p + 1u));
    if (!v.start) return false;
    for (unsigned pass = 0; pass < 2; pass++) {
        DMRange c = {0};
        for (unsigned y = 0; y < p; y++) {
            const uint32_t *a = pixels + y * pitch, *b = pixels + (y + 1 == p ? 0 : y + 1) * pitch;
            v.start[y] = c;
            // Keep each original row independently addressable.
            for (unsigned x = 0; x < w;) {
                unsigned start = x++;
                while (x < w && a[x] == a[start])
                    x++;
                if (pass) v.colors[c.solid] = (DMSolid){(uint16_t)start, (uint16_t)(x - start), a[start]};
                c.solid++;
            }
            if (pass)
                for (unsigned i = 0; i < w; i++)
                    v.different += a[i] != b[i];
            if (memcmp(a, b, w * sizeof(*a))) {
                unsigned x = 0;
                while (x + 4 <= w) {
                    unsigned begin = x;
                    if (!memcmp(a + x, b + x, 4 * sizeof(*a))) {
                        x += 4;
                        continue;
                    }
                    if (a[x] != b[x]) {
                        unsigned end = x + 1;
                        while (end < w && a[end] == a[x] && b[end] == b[x])
                            end++;
                        if (end - x >= 8) {
                            x += (end - x) & ~3u;
                            dmColorRun(&v, &c, begin, x - begin, a[begin], b[begin]);
                            continue;
                        }
                    }
                    if (pass) {
                        v.x[c.batch] = (uint16_t)x;
                        memcpy(v.batches[c.batch].a, a + x, 16);
                        memcpy(v.batches[c.batch].b, b + x, 16);
                    }
                    c.batch++;
                    x += 4;
                }
                for (; x < w; ++x)
                    if (a[x] != b[x]) dmColorRun(&v, &c, x, 1, a[x], b[x]);
            }
            if (!pass && dmRowsBytes(c, p) > cap) {
                dmRowsDispose(&v);
                return false;
            }
        }
        v.start[p] = c;
        if (!pass) {
            v.bytes = dmRowsBytes(c, p);
            v.colors = malloc(sizeof(DMSolid) * c.solid);
            if (c.edge) v.edges = malloc(sizeof(DMEdge) * c.edge);
            if (c.batch) {
                v.batches = malloc(sizeof(DMBatch) * c.batch);
                v.x = malloc(sizeof(uint16_t) * c.batch);
            }
            if (!v.colors || (c.edge && !v.edges) || (c.batch && (!v.batches || !v.x))) {
                dmRowsDispose(&v);
                return false;
            }
        }
    }
    *out = v;
    return true;
}

#if defined(__aarch64__) && !defined(DM_SCALAR)
// Input bytes are unsigned. Four products fit in independent 32-bit
// lanes. The round takes place exactly once at bit 16. f != 0.
static inline uint8x8_t dmMix8(uint8x8_t a, uint8x8_t b, uint16_t f) {
    uint16x8_t x = vmovl_u8(a), y = vmovl_u8(b);
    uint16_t w = (uint16_t)(65536u - f);
    uint32x4_t lo = vmlal_n_u16(vmull_n_u16(vget_low_u16(x), w), vget_low_u16(y), f);
    uint32x4_t hi = vmlal_high_n_u16(vmull_high_n_u16(x, w), y, f);
    return vmovn_u16(vrshrn_high_n_u32(vrshrn_n_u32(lo, 16), hi, 16));
}
#endif

static inline size_t dmPatchRow(const DMRows *v, uint32_t *restrict dest, unsigned row, uint16_t f) {
    DMRange a = v->start[row], b = v->start[row + 1];
    size_t stores = (b.batch - a.batch) * 4u;
    if (!f) {
        for (unsigned i = a.batch; i < b.batch; i++)
            memcpy(dest + v->x[i], v->batches[i].a, 16);
    } else {
        for (unsigned i = a.batch; i < b.batch; i++) {
            const DMBatch *pair = &v->batches[i];
#if defined(__aarch64__) && !defined(DM_SCALAR)
            uint8x16_t x = vreinterpretq_u8_u32(vld1q_u32(pair->a));
            uint8x16_t y = vreinterpretq_u8_u32(vld1q_u32(pair->b));
            uint8x8_t lo = dmMix8(vget_low_u8(x), vget_low_u8(y), f);
            uint8x8_t hi = dmMix8(vget_high_u8(x), vget_high_u8(y), f);
            vst1q_u32(dest + v->x[i], vreinterpretq_u32_u8(vcombine_u8(lo, hi)));
#else
            for (unsigned j = 0; j < 4; j++)
                dest[v->x[i] + j] = dmEdgeColor(pair->a[j], pair->b[j], f);
#endif
        }
    }
    for (unsigned i = a.edge; i < b.edge; i++) {
        DMEdge e = v->edges[i];
        uint32_t result = f ? dmEdgeColor(e.a, e.b, f) : e.a;
        for (unsigned j = 0; j < e.n; j++)
            dest[e.x + j] = result;
        stores += e.n;
    }
    return stores;
}

static inline void dmWritePair(const DMRows *v, uint32_t *restrict lo, uint32_t *restrict hi, unsigned y) {
    for (unsigned i = v->start[y].solid; i < v->start[y + 1].solid; i++) {
        DMSolid s = v->colors[i];
        for (unsigned j = 0; j < s.n; j++)
            lo[s.x + j] = hi[s.x + j] = s.bgra;
    }
}
