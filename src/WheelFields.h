#pragma once

#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

// Opt-in measurement inside the demo view. No event tap, global monitor, pointer coordinates,
// device identity or private APIs. Sampling occurs on the main thread after input publication.
typedef struct {
    uint32_t eventUS, deliveredUS, phase, momentum, flags, q16;
    int64_t sequence, x, y;
    double pointX, pointY, appX, appY, scale, fixedX, fixedY;
    bool precise, hasCG, continuous;
} FieldSample;

enum { FieldCapacity = 65536 };

typedef struct {
    FieldSample *samples;
    unsigned count;
    bool overflow;
} FieldBuffer;

static inline void captureWheelFields(FieldBuffer *b, NSEvent *event, double delivery, double scale,
                                      uint64_t packet) {
    if (b->count == FieldCapacity) {
        b->overflow = true;
        return;
    }
    CGEventRef cg = event.CGEvent;
    FieldSample *r = b->samples + b->count++;
    *r = (FieldSample){.eventUS = packet >> 32,
                       .deliveredUS = (uint32_t)llround(fmax(0., delivery) * 1e6),
                       .phase = (uint32_t)event.phase,
                       .momentum = (uint32_t)event.momentumPhase,
                       .flags = ((uint32_t)packet) >> 28,
                       .q16 = ((uint32_t)packet & 0x0fffffffu) % (3072u * 65536u),
                       .precise = event.hasPreciseScrollingDeltas,
                       .hasCG = (cg != NULL),
                       .appX = event.scrollingDeltaX,
                       .appY = event.scrollingDeltaY,
                       .scale = scale};
    if (!cg) return;
    r->continuous = CGEventGetIntegerValueField(cg, kCGScrollWheelEventIsContinuous) != 0;
    r->sequence = CGEventGetIntegerValueField(cg, kCGScrollWheelEventScrollCount);
    r->x = CGEventGetIntegerValueField(cg, kCGScrollWheelEventPointDeltaAxis2);
    r->y = CGEventGetIntegerValueField(cg, kCGScrollWheelEventPointDeltaAxis1);
    r->pointX = CGEventGetDoubleValueField(cg, kCGScrollWheelEventPointDeltaAxis2);
    r->pointY = CGEventGetDoubleValueField(cg, kCGScrollWheelEventPointDeltaAxis1);
    // Independent 16.16 fields. Never integrate or mix these units with point deltas.
    r->fixedX = CGEventGetDoubleValueField(cg, kCGScrollWheelEventFixedPtDeltaAxis2);
    r->fixedY = CGEventGetDoubleValueField(cg, kCGScrollWheelEventFixedPtDeltaAxis1);
}

static inline bool saveWheelFields(const FieldBuffer *b, const char *path) {
    if (b->overflow) return false;
    FILE *f = fopen(path, "wx");
    if (!f) return false;
    bool ok = fputs("delivery_us,event_us,phase,momentum,flags,offset_q16,scale,precise,has_cg,continuous,"
                    "scroll_count,integer_x,integer_y,double_x,double_y,app_x,app_y,fixed_x,fixed_y\n",
                    f) >= 0;
    for (unsigned i = 0; ok && i < b->count; ++i) {
        FieldSample r = b->samples[i];
        ok = fprintf(f, "%u,%u,%u,%u,%u,%u,%.9g,%d,%d,%d,%lld,%lld,%lld,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n",
                     r.deliveredUS, r.eventUS, r.phase, r.momentum, r.flags, r.q16, r.scale, r.precise, r.hasCG,
                     r.continuous, (long long)r.sequence, (long long)r.x, (long long)r.y, r.pointX, r.pointY,
                     r.appX, r.appY, r.fixedX, r.fixedY) > 0;
    }
    return fclose(f) == 0 && ok;
}
