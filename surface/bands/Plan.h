#pragma once
#include "Pack.h"
#include <string.h>

// The only supported drawing operations are the same opaque fills and
// 16x32 glyph cells as spanScene. Restrict selection to an immutable page.
enum { MaxBands = 4, MinBandWidth = 96, BandInterior = 2 };
typedef struct {
    unsigned start, end;
} Band;
typedef struct {
    unsigned width, storage, count;
    Band runs[MaxBands];
} BandPlan;

static inline unsigned bandWidth(Band a) {
    return a.end - a.start;
}
static inline unsigned bandColumn(const BandPlan *plan, unsigned x) {
    unsigned shift = 0;
    for (unsigned i = 0; i < plan->count; i++) {
        Band b = plan->runs[i];
        if (x < b.start) break;
        if (x < b.end) return b.start - shift + (x - b.start) * BandInterior / bandWidth(b);
        shift += bandWidth(b) - BandInterior;
    }
    return x - shift;
}

static inline bool makeBands(BandPlan *out, const ScrollQuad *q, unsigned n, unsigned width, unsigned limit) {
    if (!out || !q || !n || n > PackRows * PackPerRow || !width || width > LookupWidth || limit > MaxBands)
        return false;
    // No rectangle may start or stop in a candidate interval. Exclude all
    // glyph columns, even those with no ink at the current font size.
    bool cut[LookupWidth + 1] = {0};
    cut[width] = true;
    for (unsigned i = 0; i < n; i++) {
        if (!q[i].w || !q[i].h) continue;
        unsigned left = q[i].x, right = left + q[i].w;
        if (right > width || q[i].y + q[i].h > PackHeight) return false;
        cut[left] = cut[right] = true;
        if (q[i].u != UINT16_MAX) {
            if (q[i].w != 16 || q[i].h != 32 || q[i].u % 16 || q[i].v % 32 || q[i].u >= 256 || q[i].v >= 192)
                return false;
            for (unsigned x = left + 1; x < right; x++)
                cut[x] = true;
        }
    }
    BandPlan p = {.width = width, .storage = width};
    unsigned left = 0;
    for (unsigned x = 1; x <= width; x++) {
        if (!cut[x]) continue;
        if (x - left >= MinBandWidth && limit) {
            // Both neighboring strips retain a guard column copied from
            // the same constant span. Bilinear filtering can touch it.
            // Round inward. Narrow unaligned strips produced small
            // interpolation errors on some integer positions in CARenderer.
            Band b = {(left + 8u) & ~7u, (x - 1u) & ~7u};
            unsigned slot = p.count;
            while (slot && bandWidth(p.runs[slot - 1]) < bandWidth(b)) {
                if (slot < limit) p.runs[slot] = p.runs[slot - 1];
                --slot;
            }
            if (slot < limit) {
                p.runs[slot] = b;
                if (p.count < limit) p.count++;
            }
        }
        left = x;
    }
    for (unsigned i = 0; i < p.count; i++) {
        Band b = p.runs[i];
        unsigned j = i;
        while (j && p.runs[j - 1].start > b.start) {
            p.runs[j] = p.runs[j - 1];
            --j;
        }
        p.runs[j] = b;
        p.storage -= bandWidth(b) - BandInterior;
    }
    *out = p;
    return true;
}

// Only apply to the exact geometry passed to makeBands. All boundaries
// lie outside the interiors so widths of glyphs cannot change.
static inline void narrowQuads(const BandPlan *plan, ScrollQuad *q, unsigned n) {
    for (unsigned i = 0; i < n; i++) {
        if (!q[i].w || !q[i].h) continue;
        unsigned left = bandColumn(plan, q[i].x), right = bandColumn(plan, q[i].x + q[i].w);
        q[i].x = (uint16_t)left;
        q[i].w = (uint16_t)(right - left);
    }
}
