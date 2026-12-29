#pragma once
#import "Cache.h"

// One layer covers each stretch and the unchanged image on either side.
// The contentsCenter coordinate system is local to the selected contentsRect.
static inline CALayer *centerPages(IOSurfaceRef source, const BandPlan *p, unsigned height, double scale) {
    if (!source || !p || p->count > MaxBands || !p->storage || IOSurfaceGetWidth(source) != p->storage ||
        IOSurfaceGetHeight(source) != PERIOD + 2 || !height || height > PERIOD || !isfinite(scale) ||
        scale <= 0)
        return nil;
    if (!p->count) return scrollPages(source, p->width, height, scale);
    double period = PERIOD / scale;
    CALayer *content = [CALayer layer];
    content.frame = CGRectMake(0, height / scale - 2 * period, p->width / scale, 2 * period);
    for (unsigned copy = 0; copy < 2; copy++) {
        unsigned left = 0;
        for (unsigned i = 0; i < p->count; i++) {
            Band run = p->runs[i];
            unsigned right = i + 1 == p->count ? p->width : (run.end + p->runs[i + 1].start) / 2;
            unsigned a = bandColumn(p, left), b = bandColumn(p, right);
            if (left >= run.start || run.end >= right || a >= b || b > p->storage) return nil;
            CALayer *strip = [CALayer layer];
            strip.frame = CGRectMake(left / scale, copy * period - 1. / scale, (right - left) / scale,
                                     period + 2. / scale);
            strip.contentsScale = scale;
            strip.opaque = YES;
            strip.contentsRect = CGRectMake((double)a / p->storage, 0, (double)(b - a) / p->storage, 1);
            strip.contentsCenter =
                CGRectMake((double)(run.start - left) / (b - a), 0, (double)BandInterior / (b - a), 1);
            strip.contents = (__bridge id)source;
            [content addSublayer:strip];
            left = right;
        }
    }
    content.transform = scrollTransform(0, scale);
    return content;
}

// Whole-pixel positions require exact bytes. A linear sample on a
// stretched mesh can round across an edge even on the integer grid.
// Hold the layer array from setup. Only a phase transition needs changes.
typedef struct {
    __unsafe_unretained CALayer *parts[2 * MaxBands];
    unsigned n;
    bool point;
} CenterSampling;

static inline void prepareSampling(CenterSampling *state, CALayer *owner, const BandPlan *p) {
    assert(owner && p->count && owner.sublayers.count == 2 * p->count);
    state->point = false;
    state->n = 0;
    for (CALayer *layer in owner.sublayers)
        state->parts[state->n++] = layer;
}

// Owner and children are kept intact and retained for the entire scroll.
static inline bool sampleCenters(CenterSampling *state, bool whole) {
    if (whole == state->point) return false;
    CALayerContentsFilter filter = whole ? kCAFilterNearest : kCAFilterLinear;
    for (unsigned i = 0; i < state->n; i++) {
        CALayer *strip = state->parts[i];
        strip.magnificationFilter = filter;
        strip.minificationFilter = filter;
    }
    state->point = whole;
    return true;
}
