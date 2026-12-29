#include "DMEdges.h"
#include <assert.h>
#include <stdio.h>

static uint32_t seed = 7;
static uint32_t random32(void) {
    seed = seed * 1664525u + 1013904223u;
    return seed;
}
static uint32_t blend(uint32_t a, uint32_t b, unsigned f) {
    uint32_t color = 0;
    for (unsigned x = 0; x < 32; x += 8)
        color |= ((((a >> x) & 255) * (65536u - f) + ((b >> x) & 255) * f + 32768u) >> 16) << x;
    return color;
}

static unsigned trial(unsigned w, unsigned period, unsigned height, unsigned kind) {
    size_t pitch = w + 3, rows = period + height - 1, n = rows * pitch;
    uint32_t *a = calloc(n, sizeof(*a)), *v = calloc(n, sizeof(*v));
    uint16_t *state = calloc(rows, sizeof(*state));
    assert(a && v && state);
    for (unsigned y = 0; y < rows; y++) {
        for (unsigned x = 0; x < w; x++)
            a[pitch * y + x] = y >= period ? a[(y - period) * pitch + x]
                               : kind == 0 ? 0x7fu
                               : kind == 1 ? (x >= w / 3 && y > 1 ? 0xff77aa33u : 0x11223344u)
                                           : random32();
    }
    memcpy(v, a, n * 4);
    DMEdgeIndex table = {0};
    assert(!dmEdgesMake(&table, a, n, w, period, pitch, 0));
    assert(!dmEdgesMake(&table, a, pitch * period - 1, w, period, pitch, SIZE_MAX));
    assert(!dmEdgesMake(&table, a, n, w, period, w - 1, SIZE_MAX));
    assert(dmEdgesMake(&table, a, n, w, period, pitch, SIZE_MAX));
    size_t budget = table.bytes;
    assert(!dmEdgesMake(&table, a, n, w, period, pitch, SIZE_MAX));
    dmEdgesDrop(&table);
    assert(!dmEdgesMake(&table, a, n, w, period, pitch, budget - 1));
    assert(dmEdgesMake(&table, a, n, w, period, pitch, budget));
    assert(dmEdgesApply(&table, v, n, pitch, state, rows, period << 16, height) == SIZE_MAX);
    assert(dmEdgesApply(&table, v, n - 1, pitch, state, rows, 0, height) == SIZE_MAX);
    assert(dmEdgesApply(&table, v, n, pitch, state, rows, 0, 0) == SIZE_MAX);
    assert(!memcmp(v, a, n * 4));
    for (unsigned i = 0; i < 192; i++) {
        unsigned top = random32() % period;
        const uint16_t fractions[] = {0, 1, 32767, 32768, 65534, 65535, random32(), 0};
        unsigned f = fractions[i % 8], key = top * 65536 + f;
        size_t count = dmEdgesApply(&table, v, n, pitch, state, rows, key, height);
        assert(count <= height * w);
        for (unsigned y = top; y < top + height; y++) {
            for (unsigned x = 0; x < pitch; x++) {
                uint32_t expect = blend(a[y * pitch + x], a[((y + 1) % period) * pitch + x], f);
                assert(v[y * pitch + x] == expect);
            }
        }
        assert(!dmEdgesApply(&table, v, n, pitch, state, rows, key, height));
    }
    dmEdgesDrop(&table);
    free(a);
    free(v);
    free(state);
    return 192;
}
int main(void) {
    unsigned tests = 0;
    for (unsigned i = 0; i < 65536; i++) {
        uint32_t a = random32(), b = random32();
        assert(dmEdgeColor(a, b, i) == blend(a, b, i));
        assert(dmEdgeColor(~a, 0, i) == blend(~a, 0, i));
        assert(dmEdgeColor(0, ~b, i) == blend(0, ~b, i));
    }
    for (unsigned kind = 0; kind < 3; kind++)
        for (unsigned p = 1; p <= 27; p += 2)
            for (unsigned h = 1; h <= p; h += 3)
                tests += trial(1 + random32() % 67, p, h, kind);
    DMEdgeIndex t = {0};
    uint32_t *dense = malloc(1024 * 1024 * 4);
    assert(dense);
    for (int i = 0; i < 1024 * 1024; i++)
        dense[i] = random32();
    assert(!dmEdgesMake(&t, dense, 1024 * 1024, 1024, 1024, 1024, 1024 * 1024));
    free(dense);
    printf("Checked %u viewports, every Q16 weight, dense rejection and size bounds\n", tests);
}
