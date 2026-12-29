#pragma once
#include "DMRows.h"

typedef struct {
    unsigned period, height, width;
    unsigned first, top;
    uint16_t *source, *weights;
    bool ready;
} DMRing;
typedef struct {
    size_t stores;
    unsigned exposed;
    int displacement;
    bool crossed;
} DMUpdate;

static inline void dmRingDrop(DMRing *v) {
    if (!v) return;
    free(v->source);
    free(v->weights);
    *v = (DMRing){0};
}

static inline bool dmRingCreate(DMRing *out, const DMRows *v, unsigned height) {
    if (!out || out->source || out->weights || !v || !v->start || !height || height > v->period ||
        height > 8192 || !v->width || v->period > 16384)
        return false;
    DMRing r = {.period = v->period, .height = height, .width = v->width};
    r.source = malloc(sizeof(uint16_t) * height);
    r.weights = calloc(height * 2, sizeof(uint16_t));
    if (!r.source || !r.weights) {
        dmRingDrop(&r);
        return false;
    }
    for (unsigned i = 0; i < height; i++)
        r.source[i] = UINT16_MAX;
    *out = r;
    return true;
}

// y is the consumer's Q16 coordinate in ascending order in the painted
// backing. Choose the congruent displacement of least magnitude, including
// across the source seam. A large jump can replace the entire ring.
// Precondition: exclusive ownership of both halves, no command reading.
static inline bool dmRingUpdate(DMRing *r, const DMRows *v, uint32_t *pixels, size_t length, size_t pitch,
                                uint32_t y, DMUpdate *out) {
    if (!r || !r->source || !r->weights || !out || !v || !v->start || !pixels || !r->height ||
        r->period != v->period || r->width != v->width || pitch < r->width ||
        pitch > length / (2 * r->height) || pitch > SIZE_MAX / sizeof(*pixels) / (2 * r->height) ||
        (y >> 16) >= v->period)
        return false;
    unsigned top = y >> 16, h = r->height, p = r->period;
    int d = r->ready ? (int)top - (int)r->top : 0;
    if (2 * d > (int)p) d -= (int)p;
    if (2 * d < -(int)p) d += (int)p;
    int first = (int)r->first + d;
    *out = (DMUpdate){.displacement = d, .crossed = first < 0 || first >= (int)h};
    if (out->crossed) {
        first %= (int)h;
        if (first < 0) first += (int)h;
    }
    r->first = (unsigned)first;
    r->top = top;
    r->ready = true;
    uint16_t f = (uint16_t)y;
    for (unsigned i = 0; i < h; i++) {
        unsigned dst = r->first + i;
        unsigned local = dst < h ? dst : dst - h;
        unsigned row = top + i;
        if (row >= p) row -= p;
        if (r->source[local] != row) {
            dmWritePair(v, pixels + local * pitch, pixels + (local + h) * pitch, row);
            r->weights[local] = r->weights[local + h] = 0;
            r->source[local] = (uint16_t)row;
            out->exposed++;
            out->stores += 2 * r->width;
        }
        if (r->weights[dst] != f) {
            out->stores += dmPatchRow(v, pixels + dst * pitch, row, f);
            r->weights[dst] = f;
        }
    }
    return true;
}
