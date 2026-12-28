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
    return y < 0 ? y + period : y >= period ? y - period : y;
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
