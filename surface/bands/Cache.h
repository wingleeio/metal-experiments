#pragma once
#import "Surface.h"
#import "Plan.h"
#import "../compact/Dictionary.h"

// Preparation worker only. The caller transfers exclusive use of this
// immutable Dream source until painting completes. Its scene stays valid
// for a full-width fallback. Never call with another dictionary format.
static inline IOSurfaceRef paintBands(Renderer *r, SurfaceData *sheet, BandPlan *result,
                                      unsigned limit) CF_RETURNS_RETAINED {
    if (!r || !sheet || !result || r->mode != GlideMap || r->sceneCount != 1 || r->sharedMap ||
        limit > MaxBands || !r->compute || !r->scenes[0])
        return NULL;
    extern char compactMode;
    if (compactMode != 'D') return NULL;
    ScrollQuad input[COUNT * QUADS];
    unsigned w = r->width;
    BandPlan p = {0};
    if (!(r->cards ? scroll_glide_cards : scroll_rows)(input, COUNT * QUADS, w, 0, 0) ||
        !makeBands(&p, input, COUNT * QUADS, w, limit))
        return NULL;
    if (!p.count) {
        *result = p;
        return paintSurface(r, sheet);
    }
    narrowQuads(&p, input, COUNT * QUADS);
    SpanScene spans = {0};
    uint8_t scratch[SpanScratch];
    if (!spanScene(&spans, input, r->boxes, p.storage, scratch, sizeof(scratch))) return NULL;
    size_t words = lookupScene(NULL, 0, &spans, p.storage);
    id<MTLBuffer> reduced = compactScene(r->device, &spans, words, p.storage, true);
    if (!reduced) return NULL;
    // The existing Dream dispatcher uses the physical target width as
    // the index stride. Restore the unpublished producer before returning.
    id<MTLBuffer> prior = r->scenes[0];
    r->width = p.storage;
    r->scenes[0] = reduced;
    IOSurfaceRef surface = paintSurface(r, sheet);
    r->scenes[0] = prior;
    r->width = w;
    if (surface) *result = p;
    return surface;
}

static inline CALayer *bandPages(IOSurfaceRef source, const BandPlan *p, unsigned height, double scale) {
    if (!source || !p || p->count > MaxBands || !p->storage || IOSurfaceGetWidth(source) != p->storage ||
        IOSurfaceGetHeight(source) != PERIOD + 2 || !height || height > PERIOD || !isfinite(scale) ||
        scale <= 0)
        return nil;
    if (!p->count) return scrollPages(source, p->width, height, scale);
    double period = PERIOD / scale;
    CALayer *content = [CALayer layer];
    content.frame = CGRectMake(0, height / scale - 2 * period, p->width / scale, 2 * period);
    // Both vertical copies and every strip refer to the very same
    // surface. The presenter only updates the common parent transform.
    for (unsigned copy = 0; copy < 2; copy++) {
        unsigned left = 0;
        for (unsigned i = 0; i <= 2 * p->count; i++) {
            unsigned right = i == 2 * p->count ? p->width : (i & 1 ? p->runs[i / 2].end : p->runs[i / 2].start);
            unsigned a = bandColumn(p, left), b = bandColumn(p, right);
            if (left >= right || a >= b || b > p->storage) return nil;
            CALayer *strip = [CALayer layer];
            strip.frame = CGRectMake(left / scale, copy * period - 1. / scale, (right - left) / scale,
                                     period + 2. / scale);
            strip.contentsScale = scale;
            strip.opaque = YES;
            strip.contentsRect = CGRectMake((double)a / p->storage, 0, (double)(b - a) / p->storage, 1);
            strip.contents = (__bridge id)source;
            [content addSublayer:strip];
            left = right;
        }
    }
    content.transform = scrollTransform(0, scale);
    return content;
}
