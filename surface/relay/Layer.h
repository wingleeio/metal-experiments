#pragma once
#import "Surface.h"
#import "Relay.h"

// Owned by the caller of relayPresent. Full-width opaque static pages
// only. The caller invalidates the binding when dimensions, scale,
// content generation or refresh grid changes. Do not keep a stale plan.
static inline void relayPlace(CALayer *layer, double y, double scale, bool cancel) {
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    if (cancel) [layer removeAnimationForKey:@"scroll.relay"];
    layer.transform = scrollTransform(glideWrap(y, PERIOD), scale);
    [CATransaction commit];
}

static inline bool relayAnimate(CALayer *layer, const RelayCurve *p, unsigned height, double scale,
                                double local) {
    if (!layer || !p || p->count < 2 || p->count > RelayCapacity || height == 0 || height > PERIOD - 4 ||
        !isfinite(local) || !(local > 0.) || !isfinite(scale) || !(scale > 0.))
        return false;
    unsigned last = p->count - 1;
    double lift = fmin(p->y[0], p->y[last]) < 1. ? PERIOD : 0.;
    NSNumber *positions[RelayCapacity], *times[RelayCapacity];
    for (unsigned i = 0; i <= last; i++) {
        double row = p->y[i] - 1. + lift;
        if (!isfinite(row) || row < 0. || row + height > 2 * PERIOD) return false;
        positions[i] = @(row / scale);
        times[i] = @((double)i / last);
    }
    CAKeyframeAnimation *a = [CAKeyframeAnimation animationWithKeyPath:@"transform.translation.y"];
    a.calculationMode = kCAAnimationLinear;
    a.keyTimes = [NSArray arrayWithObjects:times count:p->count];
    a.values = [NSArray arrayWithObjects:positions count:p->count];
    a.beginTime = local;
    a.duration = (double)last / RelayHz;
    a.fillMode = kCAFillModeBackwards;
    a.preferredFrameRateRange = CAFrameRateRangeMake(RelayHz, RelayHz, RelayHz);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    layer.transform = scrollTransform(glideWrap(p->y[last], PERIOD), scale);
    [layer addAnimation:a forKey:@"scroll.relay"];
    [CATransaction commit];
    return true;
}

// Keep the UIKit/AppKit event loop, display loop and renderer outside this
// function. Call on the layer owner at new input or when relayNeedsTick
// requests it. No Metal submission, flush, polling or sleep happens here.
static inline bool relayPresent(RelayState *s, CALayer *owner, unsigned height, double scale,
                                RelayPacket packet, int64_t tick, double local, bool allow) {
    if (!s || !owner || !isfinite(scale) || !(scale > 0.) || !height || height > PERIOD) return false;
    RelayState next = *s;
    RelayCurve proposal;
    if (!relaySample(&next, &proposal, packet, tick, PERIOD, allow)) return false;
    if (next.autonomous && !relayAnimate(owner, &proposal, height, scale, local)) next.autonomous = false;
    if (!next.autonomous) relayPlace(owner, proposal.y[0], scale, s->autonomous);
    *s = next;
    return true;
}

static inline void relayReset(RelayState *s, CALayer *owner, double logicalY, double scale) {
    relayPlace(owner, logicalY, scale, true);
    *s = (RelayState){0};
}
