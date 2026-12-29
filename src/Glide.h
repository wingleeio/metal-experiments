#pragma once
#include <math.h>
#include <stdint.h>
#include <stdbool.h>

// One owner on the presentation thread. Positions are physical pixels.
// A cyclic origin only exists in this finite demo.
typedef struct {
    double y, stage, lastTarget, packetTime, frameTime, lastMovement;
    double velocity, tau;
    bool ready, pending;
} GlideState;

static inline double glideDelta(double a, double b, double period) {
    double d = a - b;
    if (d > period * .5) d -= period;
    if (d < -period * .5) d += period;
    return d;
}
static inline double glideWrap(double y, double period) {
    // A negative sub-ulp value can round up to exactly period on addition.
    if (y < 0) y += period;
    return y >= period ? y - period : y;
}
// Geometry sees an integer pixel origin in the low word and an unsigned
// 16-bit fraction in the high word. The final row can extend past the wrap.
static inline uint32_t glideUniform(double y, unsigned period) {
    uint32_t q = (uint32_t)llround(y * 65536.);
    if (q >= (period << 16)) q = 0;
    return (q << 16) | (q >> 16);
}
static inline double glideStep(GlideState *s, double target, double event, double frame, double nominal,
                               double period, bool momentum) {
    double dt = frame - s->frameTime;
    double inDt = event - s->packetTime;
    double dx = glideDelta(target, s->lastTarget, period);
    bool fresh = inDt > 0 || dx != 0;
    double speed = fabs(dx) / fmax(inDt, nominal * .5);
    bool reset = !s->ready || !momentum || inDt < 0 || dt < 0 || dt > .18 ||
                 (fresh && (fabs(dx) > 12 || speed > 850 || s->velocity * dx < 0));
    if (fresh && dx != 0) {
        s->lastMovement = frame;
        s->velocity = copysign(speed, dx);
        // A short response at speed. Increase the time constant as native
        // packets become sparse. No extrapolation beyond the latest packet.
        s->tau = fmin(.019, fmax(.002, 1.45 / fmax(speed, 1.)));
    }
    if (!s->ready || !momentum) s->velocity = 0;
    s->lastTarget = target;
    s->packetTime = event;
    s->frameTime = frame;
    s->ready = true;
    if (reset || s->tau <= 0 || frame - s->lastMovement >= .10) {
        s->stage = s->y = target;
        s->pending = false;
        return target;
    }
    // Exact step of two equal first-order filters for a constant target.
    // Account for actual refresh intervals. A new arrival cannot act for
    // the entire time the link was paused.
    double u = (fresh ? fmin(nominal, dt) : dt) / s->tau;
    double decay = exp(-u);
    double gap = glideDelta(target, s->y, period);
    double stageGap = glideDelta(target, s->stage, period);
    double remain = (gap + stageGap * u) * decay;
    if (remain * gap < 0 || fabs(remain) < 0.025) remain = 0;
    if (fabs(remain) > fabs(gap)) remain = gap;
    s->pending = remain != 0;
    s->stage = s->pending ? glideWrap(target - stageGap * decay, period) : target;
    s->y = glideWrap(target - remain, period);
    return s->y;
}

// Causal, compact-support filters for the coast only. The four-tap kernel
// is a two-sample box convolved with a three-sample box. The seven-tap
// kernel adds a four-sample box. For a steady sequence of 2 or 3 refresh
// packet intervals, the weights add up to the same value on each phase.
typedef enum {
    Damped,
    FourTap,
    SevenTap,
    Adaptive,
    Paced,
    DrawablePaced,
    Settle,
    Extended,
    ShortFinish,
    Taper
} TailFilter;

typedef struct {
    double when, distance, duration;
    bool finalStep;
} PendingDelta;

typedef struct {
    PendingDelta deltas[16];
    unsigned count;
    bool ready, ending;
    double lastTarget, lastEvent, lastFrame, y, direction, progress;
} TailState;

static inline double remainingWeight(TailFilter kind, double age) {
    static const unsigned short four[] = {6, 5, 3, 1, 0};
    static const unsigned short seven[] = {24, 23, 20, 15, 9, 4, 1, 0};
    const unsigned short *w = kind == SevenTap ? seven : four;
    unsigned count = kind == SevenTap ? 7 : 4;
    // Ignore microsecond-scale deviations from an integer cadence only.
    if (age >= count - 0.002) return 0;
    if (age <= 0) return 1;
    unsigned i = (unsigned)age;
    return (w[i] + (age - i) * ((double)w[i + 1] - w[i])) / w[0];
}

// Sample in elapsed display time. Do not replay missed ticks or integrate
// velocity past the last observed input. A reset makes contact immediate.
static inline double tailPhaseStep(TailState *s, TailFilter kind, double target, double event, double frame,
                                   double nominal, double period, bool momentum, bool ended) {
    double dt = frame - s->lastFrame;
    double duration = fmin(8. / 120., fmax(4. / 120., 2. * (event - s->lastEvent)));
    double dx = glideDelta(target, s->lastTarget, period);
    double speed = fabs(dx) / fmax(event - s->lastEvent, nominal * .5);
    // A tiny native inertia event can arrive well after its predecessor.
    // A long pause by itself is no reason to snap that event to a whole pixel.
    // Never carry stale pending motion through a long pause or re-contact.
    const bool shorter = kind == ShortFinish || kind == Taper;
    // A repeated sample of the same ended packet can otherwise re-fold a
    // previously clamped gap even when no display time elapsed. Preserve
    // the first end flag, including an end with no new displacement.
    if (shorter && s->ready && s->ending && momentum && ended && !dt && !dx && event >= s->lastEvent)
        return s->y;
    s->ending = momentum && ended;
    const bool extended = kind == Extended || shorter;
    const bool settle = kind == Settle || extended;
    const double interval = event - s->lastEvent;
    bool isolated = settle && momentum && !s->count && fabs(dx) <= 2 && event - s->lastEvent >= 8. / 120.;
    bool reset = !s->ready || !momentum || event < s->lastEvent || dt < 0 || (dt > .18 && !isolated) ||
                 fabs(dx) > 8 || speed > 540 || dx * s->direction < 0;
    s->ready = true;
    s->lastFrame = frame;
    s->lastTarget = target;
    // An empty inertial packet is not a new velocity sample.
    if (dx != 0 || reset) s->lastEvent = event;
    if (dx != 0) s->direction = dx;
    if (!momentum) s->direction = 0;
    if (reset || s->count >= sizeof(s->deltas) / sizeof(s->deltas[0])) {
        s->count = 0;
        return s->y = target;
    }
    if (extended) {
        // Small increments become widely spaced near rest. Spend the already
        // received distance over a longer interval. Never guess the next
        // position or move after the known distance is exhausted.
        if (!ended && fabs(dx) <= 2. && interval > 4. / 120.)
            duration = fmin(.200, 2 * interval + fmax(0., interval - .040));
        if (ended && s->count) {
            // Fold outstanding slow increments into one bounded final step,
            // including an end phase on a separate zero-delta packet.
            bool longStep = false;
            for (unsigned i = 0; i < s->count; ++i)
                longStep |= s->deltas[i].duration > 8. / 120.;
            double gap = glideDelta(target, s->y, period);
            if (longStep && fabs(gap) <= 3.5) {
                dx = gap;
                s->count = 0;
                isolated = true;
            }
        }
    }
    // A skipped display target can be followed by an ordinary visible
    // interval. Advance the response by at most one nominal period per
    // submission while work is pending. Direct input still bypasses this
    // path, and the 3.5 px position bound takes priority during overload.
    // With input-driven acquisition there is no display target. Spend
    // exactly one kernel step per available drawable, even for two close
    // submissions. A successful callback does not prove presentation.
    if (s->count && (kind == Paced || kind == DrawablePaced || settle))
        s->progress += kind == DrawablePaced ? nominal : fmin(dt, nominal);
    else
        s->progress = frame;
    if (dx != 0)
        s->deltas[s->count++] =
            (PendingDelta){s->progress, dx, duration, isolated && ended && nominal <= 1. / 60.};
    double step = fmin(nominal, 1. / 120.);
    double remain = 0;
    unsigned live = 0;
    for (unsigned i = 0; i < s->count; ++i) {
        PendingDelta d = s->deltas[i];
        double elapsed = s->progress - d.when + nominal;
        double w;
        if (d.finalStep) {
            // A two-tick box convolved with a five-tick box. At 120 Hz its
            // displacements are 10, 20, 20, 20, 20 and 10 percent. It ends
            // two ticks earlier and peaks below the eight-tick triangle.
            // Evaluate in time for other refresh rates.
            static const unsigned residual[] = {10, 9, 7, 5, 3, 1, 0};
            double age = fmax(0., elapsed * 120.);
            if (kind == ShortFinish && fabs(d.distance) <= 2.) {
                // A small explicit end can spend the same peak speed over
                // five equal nominal periods. 0.4 px at 120 Hz plus the clock tolerance.
                // Keep the original elapsed-time cap on delayed callbacks.
                w = age >= 4.998 ? 0. : 1. - age * .2;
            } else if (kind == Taper && fabs(d.distance) <= 4. / 3.) {
                // Keep the 10% first and last steps. Redistribute the
                // middle 80% over three periods, capped at 0.4 px per
                // 120 Hz refresh. Larger stops retain the original ramps.
                static const unsigned ramp[] = {20, 18, 13, 7, 2, 0};
                if (age >= 4.998)
                    w = 0;
                else {
                    unsigned k = (unsigned)age;
                    w = (ramp[k] + (age - k) * ((double)ramp[k + 1] - ramp[k])) * .05;
                }
            } else if (age >= 5.998)
                w = 0;
            else {
                unsigned k = (unsigned)age;
                w = (residual[k] + (age - k) * ((double)residual[k + 1] - residual[k])) * .1;
            }
        } else if (extended && d.duration > 8. / 120.) {
            // The integral of a trapezoidal velocity profile. Short ramps
            // keep consecutive slow increments from accelerating together.
            const double ramp = 1. / 6.;
            double a = fmin(1., fmax(0., elapsed / d.duration));
            double b = fmin(a, 1. - a);
            if (b >= ramp)
                w = (1. - a - .5 * ramp) / (1. - ramp);
            else {
                w = b * b / (2. * ramp * (1. - ramp));
                if (a < .5) w = 1. - w;
            }
            if (w < 1.e-5) w = 0;
        } else if (kind == Adaptive || kind == Paced || kind == DrawablePaced || settle) {
            // Integral of a triangular velocity profile. Spread sparse
            // packets over roughly twice the most recent movement interval,
            // but cap the remaining coast even if there is no end event.
            double a = fmin(1., fmax(0., elapsed / d.duration));
            w = a < .5 ? 1. - 2. * a * a : 2. * (1. - a) * (1. - a);
            if (w < 1e-5) w = 0;
        } else
            w = remainingWeight(kind, elapsed / step);
        if (w > 0) {
            s->deltas[live++] = d;
            remain += w * d.distance;
        }
    }
    s->count = live;
    if (!live) return s->y = target;
    // Limit the position error and retain monotonicity even on an irregular
    // display grid or when many small packets arrive within a refresh.
    double gap = glideDelta(target, s->y, period);
    remain = copysign(fmin(fabs(gap), fmin(fabs(remain), 3.5)), gap);
    return s->y = glideWrap(target - remain, period);
}

static inline double tailStep(TailState *s, TailFilter kind, double target, double event, double frame,
                              double nominal, double period, bool momentum) {
    return tailPhaseStep(s, kind, target, event, frame, nominal, period, momentum, false);
}
