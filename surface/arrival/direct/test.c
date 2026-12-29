#include "Coordinates.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static ScrollQuad q[PackRows * PackPerRow];
static Coordinates c;
enum { Inputs = sizeof q / sizeof q[0] };
static unsigned sourceX(unsigned x) {
    return c.original[c.sample[x]];
}
static unsigned sourceY(unsigned w, unsigned y) {
    return c.original[c.width + (c.sample[w + y] & ~SameNext)];
}
static void audit(unsigned w) {
    assert(planCoordinates(&c, w, q, Inputs));
    assert(c.width && c.width <= w && c.height > PackRows && c.height <= SheetHeight + 1);
    for (unsigned x = 0; x < w; x++) {
        unsigned stored = c.sample[x];
        assert(stored < c.width && sourceX(x) <= x);
        if (x) assert(stored == c.sample[x - 1] || stored == c.sample[x - 1] + 1u);
    }
    for (unsigned y = 0; y < SheetHeight; y++) {
        unsigned index = w + y;
        int stored = c.sample[index] & ~SameNext;
        assert((unsigned)stored < c.height - 1 && sourceY(w, y) <= y);
        assert((c.sample[index + 1] & ~SameNext) == stored + !(c.sample[index] & SameNext));
    }
    assert(sourceY(w, SheetHeight) == 0);
    for (unsigned i = 0; i < Inputs; i++) {
        ScrollQuad r = q[i];
        if (!r.w || !r.h) continue;
        unsigned begin = i / PackPerRow * PackHeight + r.y;
        assert(sourceX(r.x) == r.x);
        if ((unsigned)(r.x + r.w) < w) assert(sourceX(r.x + r.w) == (unsigned)(r.x + r.w));
        assert(sourceY(w, begin) == begin);
        if (begin + r.h < SheetHeight) assert(sourceY(w, begin + r.h) == begin + r.h);
        if (r.u != UINT16_MAX) {
            for (unsigned x = r.x; x < (unsigned)(r.x + r.w); x++)
                assert(sourceX(x) == x);
            for (unsigned y = begin; y < begin + r.h; y++)
                assert(sourceY(w, y) == y);
        }
    }
}
int main(void) {
    for (unsigned i = 0; i < 2; i++)
        for (unsigned j = 0; j < 20; j++)
            for (unsigned k = 0; k < 16; k++) {
                unsigned w = j == 0 ? 1531 : 800 + (j - 1) * 399;
                assert((i ? scroll_rows : scroll_glide_cards)(q, Inputs, w, k, 7 * k));
                audit(w);
                if (!j && !k) printf("%s %u x %u\n", i ? "list" : "cards", c.width, c.height);
            }
    memset(q, 0, sizeof q);
    audit(1);
    assert(c.width == 1 && c.height == PackRows + 1);
    assert(!planCoordinates(&c, 0, q, Inputs) && !planCoordinates(&c, LookupWidth + 1, q, Inputs));
    assert(!planCoordinates(NULL, 1, q, Inputs) && !planCoordinates(&c, 1, NULL, Inputs) &&
           !planCoordinates(&c, 1, q, Inputs - 1));
    q[2] = (ScrollQuad){0, 0, 16, 32, 0, 0, 0};
    audit(16);
    assert(!planCoordinates(&c, 15, q, Inputs));
    q[2].y = PackHeight - 31;
    assert(!planCoordinates(&c, 16, q, Inputs));
    q[2].y = 1;
    q[2].u = 32;
    q[2].v = 192;
    assert(!planCoordinates(&c, 16, q, Inputs));
    q[2].v = 0;
    q[2].w = 15;
    assert(!planCoordinates(&c, 16, q, Inputs));
    q[2].u = UINT16_MAX;
    audit(LookupWidth);
    return 0;
}
