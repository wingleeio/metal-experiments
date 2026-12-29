#pragma once
// Worker-built index into BGRA8 rows in consumer order. Each entry contains
// ORIGINAL unfiltered pixels on both sides. Reapplying a weight has no drift.
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

typedef struct {
    uint16_t x, n;
    uint32_t a, b;
} DMEdge;

typedef struct {
    unsigned width, period;
    size_t bytes, different;
    unsigned *offset;
    DMEdge *runs;
} DMEdgeIndex;

static inline void dmEdgesDrop(DMEdgeIndex *table) {
    if (!table) return;
    free(table->offset);
    free(table->runs);
    *table = (DMEdgeIndex){0};
}

static inline uint32_t dmEdgeColor(uint32_t a, uint32_t b, uint16_t f) {
    // Use two independent unsigned 32-bit lanes, even for falling edges.
    const uint64_t mask = UINT64_C(0x000000ff000000ff);
    const uint64_t half = UINT64_C(0x0000800000008000);
    uint64_t p = ((uint64_t)a | ((uint64_t)a << 16)) & mask;
    uint64_t q = ((uint64_t)b | ((uint64_t)b << 16)) & mask;
    uint64_t lo = ((p * (65536u - f) + q * f + half) >> 16) & mask;
    p = ((uint64_t)(a >> 8) | ((uint64_t)a << 8)) & mask;
    q = ((uint64_t)(b >> 8) | ((uint64_t)b << 8)) & mask;
    uint64_t hi = ((p * (65536u - f) + q * f + half) >> 16) & mask;
    uint64_t both = lo | (hi << 8);
    return (uint32_t)both | (uint32_t)(both >> 16);
}

// stride and length count uint32_t pixels, including padding. The first period
// is the only source of colors. Remaining rows must duplicate that period.
// On failure the caller still owns the original unmodified storage.
static inline bool dmEdgesMake(DMEdgeIndex *out, const uint32_t *pixels, size_t length, unsigned width,
                               unsigned period, size_t stride, size_t budget) {
    if (!out || out->offset || out->runs || !pixels || !width || width > 16384 || !period || period > 16384 ||
        stride < width || stride > length / period || stride > SIZE_MAX / sizeof(*pixels) / period)
        return false;
    size_t rows = (period + 1u) * sizeof(unsigned);
    if (budget < rows) return false;
    DMEdgeIndex table = {.period = period, .width = width};
    table.offset = malloc(rows);
    if (!table.offset) return false;
    for (unsigned pass = 0; pass < 2; pass++) {
        unsigned n = 0;
        for (unsigned y = 0; y < period; y++) {
            table.offset[y] = n;
            const uint32_t *a = pixels + y * stride;
            const uint32_t *b = pixels + ((y + 1 == period) ? 0 : y + 1) * stride;
            if (!memcmp(a, b, width * sizeof(*a))) continue;
            for (unsigned x = 0; x < width;) {
                uint32_t u = a[x], v = b[x];
                if (u == v) {
                    ++x;
                    continue;
                }
                unsigned start = x++;
                while (x < width && a[x] == u && b[x] == v)
                    ++x;
                if (pass) {
                    table.runs[n] = (DMEdge){(uint16_t)start, (uint16_t)(x - start), u, v};
                    table.different += x - start;
                } else if (n >= (budget - rows) / sizeof(DMEdge)) {
                    dmEdgesDrop(&table);
                    return false;
                }
                n++;
            }
        }
        table.offset[period] = n;
        if (!pass) {
            table.bytes = rows + sizeof(DMEdge) * n;
            if (n) {
                table.runs = malloc(sizeof(DMEdge) * n);
                if (!table.runs) {
                    dmEdgesDrop(&table);
                    return false;
                }
            }
        }
    }
    *out = table;
    return true;
}

// current is private to a single backing and starts at zero for the clean
// image. Every destination row (including a wrap guard) owns its own weight.
// Caller holds an exclusive write lease. Return the number of pixel stores.
static inline size_t dmEdgesApply(const DMEdgeIndex *index, uint32_t *pixels, size_t length, size_t stride,
                                  uint16_t *current, unsigned rows, uint32_t key, unsigned height) {
    unsigned top = key >> 16;
    if (!index || !index->offset || !pixels || !current || !height || !rows || rows > 32768 ||
        height > index->period || top >= index->period || top + height > rows || stride < index->width ||
        stride > length / rows || stride > SIZE_MAX / sizeof(*pixels) / rows)
        return SIZE_MAX;
    uint16_t f = (uint16_t)key;
    size_t written = 0;
    for (unsigned row = top; row < top + height; row++) {
        if (current[row] == f) continue;
        current[row] = f;
        unsigned y = row >= index->period ? row - index->period : row;
        uint32_t *line = pixels + row * stride;
        for (unsigned i = index->offset[y]; i < index->offset[y + 1]; i++) {
            DMEdge edge = index->runs[i];
            uint32_t color = f ? dmEdgeColor(edge.a, edge.b, f) : edge.a;
            unsigned n = edge.n;
            written += n;
            uint32_t *out = line + edge.x;
            *out = color;
            for (unsigned j = 1; j < n; j++)
                out[j] = color;
        }
    }
    return written;
}
