#pragma once
#include "Glide.h"

// The event producer owns position and phase. Only this consumer owns
// the fractional remainder. No event prediction, timer, allocation or lock.
typedef struct {
    unsigned left;
    double stamp;
} FinishState;

static inline unsigned finishSteps(double distance, double nominal, double maxStep120) {
    if (!(distance > 0.) || !(nominal > 0.) || !(maxStep120 > 0.)) return 1;
    // Scale to physical pixels per nominal refresh. Very slow displays
    // still avoid spending more than a pixel per tick. Limit the horizon
    // to the former six ticks at 120 Hz unless the one-pixel bound needs more.
    double stride = fmin(1., maxStep120 * nominal * 120.);
    double horizon = fmax(ceil(distance), ceil(.05 / nominal - 1.e-9));
    return (unsigned)fmax(1., fmin(horizon, ceil(distance / stride - 1.e-9)));
}

static inline double finishTrial(TailState *s, FinishState *f, double target, double event, double frame,
                                 double nominal, double period, bool momentum, bool ended, double maxStep120) {
    double gap = glideDelta(target, s->y, period);
    double jump = glideDelta(target, s->lastTarget, period);
    bool same = f->left && target == s->lastTarget && event == f->stamp;
    // Use the ordinary response until an explicit terminal packet. A
    // rest or catch with zero displacement is still a phase transition.
    if (!momentum || !ended || !s->ready || fabs(gap) > 3.5 || event < s->lastEvent || frame < s->lastFrame ||
        gap * s->direction < 0 || jump * s->direction < 0 || fabs(jump) > 8. ||
        fabs(jump) > 540. * fmax(event - s->lastEvent, nominal * .5)) {
        f->left = 0;
        return tailPhaseStep(s, Extended, target, event, frame, nominal, period, momentum, ended);
    }
    if (same && frame == s->lastFrame) return s->y;
    if (!same) {
        f->left = finishSteps(fabs(gap), nominal, maxStep120);
        f->stamp = event;
    }
    s->count = 0;
    s->lastTarget = target;
    s->lastFrame = frame;
    s->lastEvent = event;
    s->progress = frame;
    if (jump != 0.) s->direction = jump;
    // Divide the remaining distance, including any unfinished coast.
    // A late callback cannot spend two terms in a single submission.
    unsigned n = f->left--;
    if (n <= 1 || gap == 0.) {
        f->left = 0;
        return s->y = target;
    }
    return s->y = glideWrap(s->y + gap / n, period);
}
