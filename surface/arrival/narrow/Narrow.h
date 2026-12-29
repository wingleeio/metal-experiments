#pragma once
#import "Center.h"
#import "Pages.h"

// A single transform controls the whole group. All of its pieces use
// one retained surface and linear filtering, even at whole-pixel offsets.
static inline CALayer *narrowPages(IOSurfaceRef image, const BandPlan *plan, unsigned height, double scale,
                                   unsigned parts, bool stretch) {
    if (!image || !plan || !height || height > PERIOD - 4 || !isfinite(scale) || scale <= 0 || !plan->width ||
        !plan->storage || plan->count > MaxBands || parts < 1 || parts > 3 || PERIOD % parts ||
        IOSurfaceGetWidth(image) != plan->storage || IOSurfaceGetHeight(image) != PERIOD + 2)
        return nil;
    if (!plan->count) return relayPages(image, plan->width, height, scale);
    if (parts == 1)
        return stretch ? centerPages(image, plan, height, scale) : bandPages(image, plan, height, scale);
    unsigned chunk = PERIOD / parts;
    CALayer *owner = [CALayer layer];
    owner.frame = CGRectMake(0, ((double)height - 2 * PERIOD) / scale, plan->width / scale, 2 * PERIOD / scale);
    for (unsigned copy = 0; copy < 2; copy++) {
        for (unsigned j = 0; j < parts; j++) {
            if (!copy && (j + 1) * chunk + height + 6 < PERIOD) continue;
            unsigned left = 0;
            unsigned pieces = stretch ? plan->count : 2 * plan->count + 1;
            for (unsigned i = 0; i < pieces; i++) {
                unsigned right = plan->width;
                if (i + 1 < pieces) {
                    if (stretch)
                        right = (plan->runs[i].end + plan->runs[i + 1].start) / 2;
                    else
                        right = i & 1 ? plan->runs[i / 2].end : plan->runs[i / 2].start;
                }
                unsigned a = bandColumn(plan, left), b = bandColumn(plan, right);
                if (a >= b || b > plan->storage || left >= right) return nil;
                CALayer *part = [CALayer layer];
                part.frame = CGRectMake(left / scale, (copy * PERIOD - 1. + j * chunk) / scale,
                                        (right - left) / scale, (chunk + 2) / scale);
                part.opaque = YES;
                part.contentsScale = scale;
                part.contentsRect = CGRectMake((double)a / plan->storage, j * chunk / (PERIOD + 2.),
                                               (double)(b - a) / plan->storage, (chunk + 2) / (PERIOD + 2.));
                if (stretch) {
                    Band run = plan->runs[i];
                    if (left >= run.start || right <= run.end || b - a <= BandInterior) return nil;
                    part.contentsCenter =
                        CGRectMake((double)(run.start - left) / (b - a), 0, (double)BandInterior / (b - a), 1);
                }
                part.contents = (__bridge id)image;
                [owner addSublayer:part];
                left = right;
            }
        }
    }
    owner.transform = scrollTransform(0, scale);
    return owner;
}
