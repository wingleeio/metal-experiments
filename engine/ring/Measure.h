#pragma once
#import "DMRing.h"
#include <assert.h>
#include <stdio.h>
#include <time.h>

// Included only by the untimed development driver, after it paints the
// immutable scene. Keep prepared source bytes unchanged. Use separate raw
// CPU allocations to price the kernel itself. The real-time trial uses
// Metal buffers, read leases and the complete input handler.
enum { QCount = 1215 };
typedef struct {
    uint32_t *full[2], *pixels[2];
    uint16_t *weights[2];
    DMRing ring[2];
    DMEdgeIndex baseline;
    DMRows index;
    unsigned pitch, lines;
    size_t words;
} Inputs;

static int compareSeconds(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}
static const uint32_t *act(Inputs *s, unsigned which, unsigned i, uint32_t key, DMUpdate *effort) {
    unsigned begin = key >> 16;
    *effort = (DMUpdate){0};
    if (which == 0) {
        effort->stores =
            dmEdgesApply(&s->baseline, s->full[0], s->words, s->pitch, s->weights[0], s->lines, key, H);
        assert(effort->stores != SIZE_MAX);
    } else if (which == 1) {
        uint16_t f = (uint16_t)key;
        for (unsigned y = begin; y < begin + H; y++) {
            if (s->weights[1][y] == f) continue;
            s->weights[1][y] = f;
            effort->stores += dmPatchRow(&s->index, s->full[1] + s->pitch * y, y % PERIOD, f);
        }
    } else {
        unsigned slot = which == 2 ? 0 : i % 2;
        assert(
            dmRingUpdate(s->ring + slot, &s->index, s->pixels[slot], 2 * H * s->pitch, s->pitch, key, effort));
        return s->pixels[slot] + s->ring[slot].first * s->pitch;
    }
    return s->full[which] + s->pitch * begin;
}
static void measureUpdates(DMViews *prepared) {
    id<MTLTexture> raw = prepared.filteredPage.texture;
    Inputs s = {.pitch = (unsigned)raw.bufferBytesPerRow / 4, .lines = (unsigned)raw.height};
    s.words = s.pitch * s.lines;
    const uint32_t *paint = raw.buffer.contents;
    assert(s.pitch >= W && s.lines == PERIOD + H - 1 && paint);
    assert(dmEdgesMake(&s.baseline, paint, s.words, W, PERIOD, s.pitch, 8 << 20));
    assert(dmRowsBuild(&s.index, paint, s.words, W, PERIOD, s.pitch, 8 << 20));
    assert(s.index.different == s.baseline.different);
    unsigned q[QCount], n = 0;
    for (unsigned j = 0; j < operations; j++)
        if (!ops[j].op && ops[j].index) {
            assert(n < QCount);
            q[n++] = [prepared offsetFor:ops[j].q];
        }
    assert(n == QCount);
    for (unsigned i = 0; i < 2; i++) {
        s.full[i] = malloc(4 * s.words);
        s.pixels[i] = calloc(s.pitch * H * 2, 4);
        s.weights[i] = calloc(s.lines, sizeof(uint16_t));
        assert(s.full[i] && s.pixels[i] && s.weights[i] && dmRingCreate(s.ring + i, &s.index, H));
        memcpy(s.full[i], paint, 4 * s.words);
    }
    size_t changed = 0;
    uint32_t *previous = calloc(W * H, 4);
    assert(previous);
    for (unsigned i = 0; i < n; i++) {
        DMUpdate record;
        const uint32_t *a = act(&s, 0, i, q[i], &record);
        for (unsigned y = 0; y < H; y++) {
            for (unsigned x = 0; x < W; x++) {
                if (i) changed += a[s.pitch * y + x] != previous[y * W + x];
            }
            memcpy(previous + y * W, a + s.pitch * y, W * 4);
        }
        for (unsigned j = 1; j <= 2; j++) {
            const uint32_t *b = act(&s, j, i, q[i], &record);
            for (unsigned y = 0; y < H; y++)
                assert(!memcmp(a + s.pitch * y, b + s.pitch * y, 4 * W));
        }
    }
    free(previous);
    for (unsigned i = 0; i < n; i++) {
        DMUpdate rec;
        const uint32_t *a = act(&s, 0, i, q[i], &rec), *b = act(&s, 3, i, q[i], &rec);
        for (unsigned y = 0; y < H; y++)
            assert(!memcmp(a + s.pitch * y, b + s.pitch * y, W * 4));
    }
    puts("round,method,bytes,runs,batches,solid,pixels,changed,stores,exposed,crossings,ms,p50_us,p99_us,max_"
         "us");
    DMRange counts = s.index.start[PERIOD];
    for (unsigned trial = 0; trial < 4; trial++)
        for (unsigned order = 0; order < 4; order++) {
            unsigned method = (trial + order) % 4;
            double elapsed = 0., durations[QCount];
            size_t stores = 0, exposed = 0, crossings = 0;
            DMUpdate work;
            act(&s, method, 0, q[0], &work);
            act(&s, method, 1, q[0], &work);
            for (unsigned i = 0; i < n; i++) {
                double a = CACurrentMediaTime();
                act(&s, method, i, q[i], &work);
                double b = CACurrentMediaTime();
                durations[i] = (b - a) * 1.e6;
                elapsed += b - a;
                stores += work.stores;
                exposed += work.exposed;
                crossings += work.crossed;
            }
            qsort(durations, n, sizeof(double), compareSeconds);
            printf("%u,%c,%zu,%u,%u,%u,%zu,%zu,%zu,%zu,%zu,%.6f,%.6f,%.6f,%.6f\n", trial + 1, "SVRD"[method],
                   method ? s.index.bytes : s.baseline.bytes, method ? counts.edge : s.baseline.offset[PERIOD],
                   method ? counts.batch : 0, method ? counts.solid : 0, s.index.different, changed, stores,
                   exposed, crossings, 1.e3 * elapsed, durations[n / 2], durations[(n * 99 + 99) / 100 - 1],
                   durations[n - 1]);
        }
    for (unsigned i = 0; i < 2; i++) {
        dmRingDrop(s.ring + i);
        free(s.pixels[i]);
        free(s.full[i]);
        free(s.weights[i]);
    }
    dmRowsDispose(&s.index);
    dmEdgesDrop(&s.baseline);
}
