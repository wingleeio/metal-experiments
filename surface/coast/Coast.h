#pragma once
#include "Glide.h"

// One bounded immutable plan. The caller owns the current filter state.
// y[] is measured in unwrapped physical pixels. No future input is read.
enum { CoastLimit = 8 };
typedef struct {
    unsigned count;
    double period;
    double y[CoastLimit];
} Coast;

static inline bool coastBuild(Coast *out, const TailState *sample, double nominal, double span) {
    *out = (Coast){0};
    if (!sample->ready || !sample->ending || !sample->count || nominal < 1. / 120. || nominal > 1. / 60. ||
        !(span >= 8.))
        return false;
    TailState s = *sample;
    double gap = glideDelta(s.lastTarget, s.y, span);
    if (!isfinite(gap) || gap == 0. || fabs(gap) > 3.5 || gap * s.direction < 0.) return false;
    Coast result = {.count = 1, .period = nominal, .y = {s.y}};
    for (unsigned i = 1; i < CoastLimit; i++) {
        double x = tailPhaseStep(&s, Taper, s.lastTarget, s.lastEvent, sample->lastFrame + nominal * i, nominal,
                                 span, true, true);
        double step = glideDelta(x, sample->y, span);
        double next = sample->y + step;
        if (!isfinite(next) || (next - result.y[i - 1]) * gap < -1.e-10 || (gap - step) * gap < -1.e-10 ||
            fabs(step) > 3.5)
            return false;
        result.y[i] = next;
        result.count = i + 1;
        if (!s.count) {
            if (fabs(step - gap) > 1.e-9) return false;
            result.y[i] = sample->y + gap;
            *out = result;
            return true;
        }
    }
    return false;
}

static inline double coastAt(const Coast *coast, double time) {
    double phase = time / coast->period;
    if (phase <= 0.) return coast->y[0];
    if (phase >= coast->count - 1) return coast->y[coast->count - 1];
    unsigned i = (unsigned)phase;
    return coast->y[i] + (coast->y[i + 1] - coast->y[i]) * (phase - i);
}
