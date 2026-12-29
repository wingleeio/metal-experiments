#pragma once
#import "Surface.h"

// All pieces read the same opaque, guarded page. Crop before sampling.
// The repeated part only has to cover the viewport plus the maximum
// unwrapped distance of one animation and the two filter guards.
static inline CALayer *relayPages(IOSurfaceRef source, unsigned width, unsigned height, double scale) {
    enum { Chunk = 1024, Parts = PERIOD / Chunk };
    _Static_assert(Parts * Chunk == PERIOD, "Page must tile exactly");
    if (!source || !(scale > 0.) || !isfinite(scale) || !width || !height || height > PERIOD - 4 ||
        IOSurfaceGetWidth(source) != width || IOSurfaceGetHeight(source) != PERIOD + 2)
        return nil;
    CALayer *owner = [CALayer layer];
    owner.frame = CGRectMake(0, ((double)height - 2 * PERIOD) / scale, width / scale, 2 * PERIOD / scale);
    for (unsigned i = 0; i < 2; i++) {
        for (unsigned j = 0; j < Parts; j++) {
            if (!i && (j + 1) * Chunk + height + 6 < PERIOD) continue;
            CALayer *part = [CALayer layer];
            part.frame =
                CGRectMake(0, (i * PERIOD - 1. + j * Chunk) / scale, width / scale, (Chunk + 2) / scale);
            part.contentsScale = scale;
            part.opaque = YES;
            part.contentsRect = CGRectMake(0, j * Chunk / (PERIOD + 2.), 1., (Chunk + 2) / (PERIOD + 2.));
            part.contents = (__bridge id)source;
            [owner addSublayer:part];
        }
    }
    owner.transform = scrollTransform(0, scale);
    return owner;
}
