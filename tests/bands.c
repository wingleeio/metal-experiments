#include "Plan.h"
#include <assert.h>
#include <stdio.h>
enum { N = PackRows * PackPerRow };

static void check(const ScrollQuad *input, unsigned width, unsigned limit) {
    ScrollQuad q[N];
    memcpy(q, input, sizeof(q));
    BandPlan p;
    assert(makeBands(&p, q, N, width, limit));
    assert(p.count <= limit && p.width == width && p.storage && p.storage <= width);
    assert(!bandColumn(&p, 0) && bandColumn(&p, width) == p.storage);
    for (unsigned i = 0; i < p.count; i++) {
        unsigned a = p.runs[i].start, b = p.runs[i].end;
        assert(a >= 1 && b < width && b - a >= 80 && !(a % 8) && !(b % 8));
    }
    unsigned prev = 0;
    for (unsigned x = 1; x <= width; x++) {
        unsigned next = bandColumn(&p, x);
        assert(next == prev || next == prev + 1);
        prev = next;
    }
    narrowQuads(&p, q, N);
    for (unsigned i = 0; i < N; i++) {
        ScrollQuad a = input[i], b = q[i];
        if (!a.w || !a.h) continue;
        assert(b.x + b.w <= p.storage && b.w && b.w <= a.w);
        assert(b.y == a.y && b.h == a.h && b.color == a.color && a.u == b.u && a.v == b.v);
        assert(bandColumn(&p, a.x) == b.x && bandColumn(&p, a.x + a.w - 1) == b.x + b.w - 1u);
        // Match both sides of each boundary. Together with monotonicity,
        // no source column inside a quad is shared with a column outside it.
        if (a.x) assert(bandColumn(&p, a.x - 1) < b.x);
        if (a.x + a.w < width) assert(bandColumn(&p, a.x + a.w) == b.x + b.w);
        if (a.u != UINT16_MAX) {
            assert(a.w == b.w);
            for (unsigned x = 0; x < a.w; x++)
                assert(bandColumn(&p, a.x + x) == b.x + x);
        }
    }
}

int main(void) {
    ScrollQuad q[N] = {0};
    BandPlan p;
    assert(!makeBands(&p, q, N, 0, 2) && !makeBands(&p, q, N, LookupWidth + 1, 2));
    assert(!makeBands(&p, q, N + 1, 512, 2) && !makeBands(&p, q, N, 512, MaxBands + 1));
    q[0] = (ScrollQuad){0, 0, 512, 96, UINT16_MAX, 0, 0};
    q[1] = (ScrollQuad){248, 32, 16, 32, 0, 0, 0};
    assert(makeBands(&p, q, N, 512, 2) && p.count == 2 && p.storage == 52);
    check(q, 512, 2);
    q[1].x = 497;
    assert(!makeBands(&p, q, N, 512, 2));
    q[1].x = 248;
    q[1].u = 1;
    assert(!makeBands(&p, q, N, 512, 2));
    q[1].u = 0;
    q[1].y = 65;
    assert(!makeBands(&p, q, N, 512, 2));
    q[1].y = 32;
    for (unsigned x = 0; x <= 496; x++) {
        q[1].x = x;
        check(q, 512, x % 5);
    }
    const unsigned widths[] = {800, 801, 802, 987, 1191, 1299, 1300, 1440, 1531, 1999, 3024, 4096, 8191, 8192};
    unsigned layouts = 0;
    for (unsigned i = 0; i < sizeof(widths) / sizeof(widths[0]); i++) {
        unsigned w = widths[i];
        for (unsigned k = 0; k < 2; k++)
            for (unsigned g = 0; g < 16; g++) {
                assert((k ? scroll_rows : scroll_glide_cards)(q, N, w, g, g));
                for (unsigned limit = 0; limit <= MaxBands; limit++) {
                    check(q, w, limit);
                    layouts++;
                }
            }
    }
    printf("%u layouts and 497 moving glyph positions preserved every boundary.\n", layouts);
}
