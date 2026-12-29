#pragma once
#include "Glide.h"

// A display-driven target and the time a worker acquired a drawable
// are different clocks. On a fixed 120 Hz worker, finish a known movement
// in whole steps once the first committed sample has defined its path.
// Pass a copy of the last submitted state. Publish it only after encoding.
static inline double sampleFinalStep(TailState *s, TailFilter kind, double target, double event, double frame,
                                     double nominal, double span, bool momentum, bool ended, bool samePacket) {
    const double dt = frame - s->lastFrame;
    if ((kind == Extended || kind == Taper) && s->ready && s->ending && samePacket && ended && momentum &&
        nominal == 1. / 120. && target == s->lastTarget && event >= s->lastEvent && dt >= 0. && dt <= .18 &&
        s->count == 1 && s->deltas[0].finalStep) {
        if (!dt) return s->y;
        // tailPhaseStep adds min(dt,nominal). Complete exactly that one
        // period. Keep lastFrame in its real time domain for resets.
        if (dt < nominal) s->progress += nominal - dt;
    }
    return tailPhaseStep(s, kind, target, event, frame, nominal, span, momentum, ended);
}
