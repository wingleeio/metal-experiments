#include "DMRing.h"
#include <assert.h>
#include <stdio.h>

static uint32_t state = 98732111u;
static uint32_t next(void) {
    state = state * 1664525 + 1013904223;
    return state;
}
static uint32_t interpolate(uint32_t x, uint32_t y, uint16_t f) {
    uint32_t value = 0;
    for (unsigned c = 0; c < 32; c += 8)
        value |= ((((x >> c) & 255) * (65536u - f) + ((y >> c) & 255) * f + 32768u) >> 16) << c;
    return value;
}
static unsigned replay(unsigned w, unsigned p, unsigned h, unsigned pattern) {
    size_t a = w + 3, s = w + 5, n = 2 * h * s;
    uint32_t *source = calloc(p * a, 4);
    uint32_t *bank = malloc(n * 4);
    assert(source && bank);
    for (size_t i = 0; i < n; i++)
        bank[i] = 0x5a5a5a5au;
    for (unsigned j = 0; j < p; j++)
        for (unsigned i = 0; i < w; i++) {
            source[a * j + i] = pattern == 0   ? 17
                                : pattern == 1 ? (i > 4 && i < w - 3 ? j * 41117u : 0)
                                : pattern == 2 ? next()
                                : i % 7 == 0   ? next()
                                               : 0;
        }
    DMRows paint = {0};
    assert(!dmRowsBuild(&paint, source, a * p - 1, w, p, a, SIZE_MAX));
    assert(!dmRowsBuild(&paint, source, a * p, w, p, a, 0));
    assert(dmRowsBuild(&paint, source, a * p, w, p, a, SIZE_MAX));
    size_t budget = paint.bytes;
    dmRowsDispose(&paint);
    assert(!dmRowsBuild(&paint, source, a * p, w, p, a, budget - 1));
    assert(dmRowsBuild(&paint, source, a * p, w, p, a, budget));
    DMRing ring = {0};
    assert(!dmRingCreate(&ring, &paint, p + 1));
    assert(dmRingCreate(&ring, &paint, h));
    DMUpdate cost;
    assert(!dmRingUpdate(&ring, &paint, bank, n - 1, s, 0, &cost));
    assert(!dmRingUpdate(&ring, &paint, bank, n, s, p << 16, &cost));
    for (unsigned j = 0; j < 240; j++) {
        unsigned top = (j < 80 ? j % p : j < 160 ? p - 1 - j % p : next() % p);
        uint16_t cases[] = {0, 1, 65535, 32768, 65534, 255, 0, next(), next(), next()};
        uint16_t f = cases[j % 10];
        unsigned q = (top << 16) | f;
        assert(dmRingUpdate(&ring, &paint, bank, n, s, q, &cost));
        assert(ring.first < h && cost.exposed <= h && cost.stores <= 3 * w * h);
        for (unsigned y = 0; y < h; y++) {
            size_t ia = ((top + y) % p) * a, ib = ((top + y + 1) % p) * a;
            size_t ix = (ring.first + y) * s;
            for (unsigned x = 0; x < w; x++)
                assert(bank[ix + x] == interpolate(source[ia + x], source[ib + x], f));
        }
        for (unsigned y = 0; y < 2 * h; y++)
            for (unsigned x = w; x < s; x++)
                assert(bank[y * s + x] == 0x5a5a5a5au);
        assert(dmRingUpdate(&ring, &paint, bank, n, s, q, &cost));
        assert(!cost.crossed && !cost.exposed && !cost.stores && !cost.displacement);
    }
    free(source);
    free(bank);
    dmRingDrop(&ring);
    dmRowsDispose(&paint);
    return 240;
}
int main(void) {
    unsigned samples = 0;
    for (unsigned k = 0; k < 4; k++)
        for (unsigned p = 1; p <= 29; p += 4)
            for (unsigned h = 1; h <= p; h += 4)
                samples += replay(next() % 73 + 1, p, h, k);
    for (unsigned i = 0; i < 65536; i++) {
        unsigned x[8], v[4];
        for (unsigned j = 0; j < 8; j++)
            x[j] = next();
        DMRows page = {0};
        assert(dmRowsBuild(&page, x, 8, 4, 2, 4, 4096));
        memcpy(v, x, sizeof(v));
        dmPatchRow(&page, v, 0, i);
        for (unsigned j = 0; j < 4; j++)
            assert(v[j] == interpolate(x[j], x[j + 4], i));
        dmRowsDispose(&page);
    }
    printf("%u viewport checks. All Q16 weights. Both seams, odd strides, arbitrary direction and jumps.\n",
           samples);
}
