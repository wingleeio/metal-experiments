#pragma once
#include "Relay.h"

// Candidate has already incorporated the incoming momentum into its
// response at tick. Only keys after the first may differ from the active curve.
// The state at the new time therefore remains the one from relaySample.
// Never invent an input or a start position for a stopped layer.
static inline bool dmAnchor(const RelayState *prior, int64_t tick, RelayCurve *candidate) {
    if (!prior || !candidate || !prior->autonomous || tick <= prior->tick || prior->tick < 0 ||
        candidate->count < 2 || candidate->count > RelayCapacity || !prior->tail.ready)
        return false;
    RelayCurve original = {.count = 1, .y = {relayGrid(prior->tail.y)}};
    if (!relayBuild(&original, prior, 3072.)) return false;
    int64_t distance = tick - prior->tick;
    if (distance >= original.count) return false;
    double known = original.y[distance], priorStep = known - original.y[distance - 1];
    double oldFirst = candidate->y[0];
    double held = oldFirst + glideDelta(glideWrap(known, 3072.), glideWrap(oldFirst, 3072.), 3072.);
    double next = candidate->y[1] - held;
    double total = candidate->y[candidate->count - 1] - held;
    if (!isfinite(priorStep) || !isfinite(held) || !isfinite(next) || !isfinite(total) ||
        total * priorStep <= 0. || next * total <= 0. || fabs(next) > .4 || fabs(next - priorStep) > .2 ||
        fabs(total) > 3.5 || fabs(held - oldFirst) > .1)
        return false;
    candidate->y[0] = held;
    return true;
}
