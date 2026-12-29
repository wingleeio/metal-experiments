#pragma once
#include "Pack.h"
#include <stddef.h>

// One original coordinate for each span of identical geometry. Use the
// original row at its left/top edge to paint the corresponding texel.
// Retain all mask cells. A glyph may change at every pixel, even if
// two neighboring bytes happened to agree in the previous generation.
enum { SheetHeight = PackHeight * PackRows, SameNext = 0x8000 };
typedef struct {
    unsigned width, height;
    uint16_t sample[LookupWidth + SheetHeight + 1];
    uint16_t original[LookupWidth + SheetHeight + 1];
} Coordinates;

static inline bool planCoordinates(Coordinates *p, unsigned width, const ScrollQuad *q, size_t n) {
    if (!q || !p || !width || width > LookupWidth || n != PackRows * PackPerRow) return false;
    bool x[LookupWidth + 1] = {true};
    bool y[SheetHeight + 1] = {true};
    for (unsigned i = 0; i <= SheetHeight; i += PackHeight)
        y[i] = true;
    for (unsigned i = 0; i < n; i++) {
        ScrollQuad r = q[i];
        if (!r.w || !r.h) continue;
        unsigned a = r.x, b = a + r.w, row = i / PackPerRow * PackHeight, c = row + r.y, d = c + r.h;
        if (b > width || d > row + PackHeight) return false;
        x[a] = x[b] = y[c] = y[d] = true;
        if (r.u != UINT16_MAX) {
            if (r.w != 16 || r.h != 32 || r.u % 16 || r.v % 32 || r.u >= 256 || r.v >= 192) return false;
            for (unsigned j = a + 1; j < b; ++j)
                x[j] = true;
            for (unsigned j = c + 1; j < d; ++j)
                y[j] = true;
        }
    }
    unsigned w = 0, h = 0;
    for (unsigned i = 0; i < width; i++) {
        if (x[i]) p->original[w++] = (uint16_t)i;
        p->sample[i] = (uint16_t)(w - 1);
    }
    for (unsigned j = 0; j < SheetHeight; j++) {
        if (y[j]) p->original[w + h++] = (uint16_t)j;
        // A changing transition samples the very next packed texel.
        // For a repeated row, force the interpolation weight to zero.
        p->sample[width + j] = (uint16_t)((h - 1) | (y[j + 1] ? 0 : SameNext));
    }
    p->original[w + h] = 0;
    p->sample[width + SheetHeight] = (uint16_t)h;
    p->width = w;
    p->height = h + 1;
    return w && h;
}
