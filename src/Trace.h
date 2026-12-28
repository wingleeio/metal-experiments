#pragma once
#include <stdatomic.h>
#include <math.h>
#include <stdint.h>
#include <time.h>
#include "scroll.h"

// One entry per possible callback. This fixed trace stops at capacity, it
// never overwrites an entry whose drawable may acknowledge presentation late.
typedef struct {
    double callback, deadline, target, acquired, decision, sampled, input, content;
    double begin, encoded, commit, returned, present, presentedCallEnd, gpuStart, gpuEnd, actual, feedback;
    double cpuFit, totalFit, fetch, ready;
    uint64_t packet;
    unsigned offset, generation, scene, slot, busy, code, status;
    atomic_bool called, completed, shown;
} Frame;

// A callback is the only writer of CostHistory. Collect an older sample only
// after both the GPU completion and present handler published their timestamps.
// Decision is after optional stalls. Track actual joint tails separately.
enum { WINDOW = 256, BINS = 512, METRICS = 4 };
typedef struct {
    uint16_t counts[METRICS][BINS];
    uint16_t bins[METRICS][WINDOW];
    unsigned n;
    double tail[METRICS];
} CostHistory;

static inline void measureHistory(CostHistory *h, Frame *t) {
    if (!t->commit || !atomic_load_explicit(&t->completed, memory_order_acquire) ||
        !atomic_load_explicit(&t->called, memory_order_acquire) || t->status != 4 || t->gpuStart <= 0 ||
        t->gpuEnd < t->gpuStart)
        return;
    const double d[METRICS] = {fmax(t->presentedCallEnd, t->returned) - t->decision, t->gpuEnd - t->decision,
                               t->gpuStart - t->commit, t->gpuEnd - t->gpuStart};
    unsigned i = h->n % WINDOW;
    for (unsigned m = 0; m < METRICS; ++m) {
        if (h->n >= WINDOW) --h->counts[m][h->bins[m][i]];
        unsigned b = (unsigned)fmin(BINS - 1, fmax(0, floor(d[m] * 100000.0)));
        ++h->counts[m][b];
        h->bins[m][i] = b;
    }
    unsigned n = ++h->n;
    if (n < 96 || n % 32 != 0) return;
    n = n > WINDOW ? WINDOW : n;
    for (unsigned m = 0; m < METRICS; ++m) {
        unsigned seen = 0;
        for (unsigned b = 0; b < BINS; ++b) {
            seen += h->counts[m][b];
            if (seen * 100 >= n * 99) {
                h->tail[m] = (b + 1) * 0.000010;
                break;
            }
        }
    }
}
static inline ScrollCost predict(CostHistory *h) {
    return h->tail[0] > 0 ? (ScrollCost){h->tail[0], h->tail[1]} : (ScrollCost){0.00025, 0.00085};
}

static inline uint64_t samplePacket(double inputSinceLaunch, double pixels) {
    uint32_t us = (uint32_t)fmax(1, round(inputSinceLaunch * 1e6));
    uint32_t position = (uint32_t)llround(pixels * 65536.0);
    return ((uint64_t)us << 32) | position;
}
