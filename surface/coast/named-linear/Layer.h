#pragma once
#import "Surface.h"
#import "Coast.h"

// Call on the layer's owning thread, independent of drawable acquisition.
// Set model and animation together. Explicit cancellation wins over old motion.
static inline void coastContact(CALayer *content, double y, double scale) {
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    [content removeAnimationForKey:@"momentum"];
    content.transform = scrollTransform(y, scale);
    [CATransaction commit];
}

// Use only with the immutable pair of guarded, identical pages from scrollPages.
// The extra headroom permits the short unwrapped route across their joint.
// Local begin time is in the time space of the receiving layer.
static inline bool coastInstall(CALayer *content, const Coast *plan, unsigned height, double scale,
                                CFTimeInterval localBegin) {
    if (!content || !(scale > 0.) || !isfinite(scale) || !isfinite(localBegin) || height > PERIOD - 4 ||
        plan->count < 2 || plan->count > CoastLimit || !isfinite(plan->period) || plan->period <= 0.)
        return false;
    unsigned last = plan->count - 1;
    double end = glideWrap(plan->y[last], PERIOD);
    double lift = fmin(plan->y[0], plan->y[last]) < 1. ? PERIOD : 0.;
    NSNumber *values[CoastLimit], *times[CoastLimit];
    for (unsigned i = 0; i <= last; i++) {
        double origin = plan->y[i] - 1. + lift;
        if (!isfinite(origin) || origin < 0. || origin + height > 2 * PERIOD) return false;
        values[i] = @(origin / scale);
        times[i] = @((double)i / last);
    }
    CAKeyframeAnimation *motion = [CAKeyframeAnimation animationWithKeyPath:@"transform.translation.y"];
    motion.calculationMode = kCAAnimationLinear;
    motion.timingFunction = [CAMediaTimingFunction functionWithName:kCAMediaTimingFunctionLinear];
    motion.values = [NSArray arrayWithObjects:values count:plan->count];
    motion.keyTimes = [NSArray arrayWithObjects:times count:plan->count];
    motion.beginTime = localBegin;
    motion.duration = last * plan->period;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    [content removeAnimationForKey:@"momentum"];
    content.transform = scrollTransform(end, scale);
    [content addAnimation:motion forKey:@"momentum"];
    [CATransaction commit];
    return true;
}
