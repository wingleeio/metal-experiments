#pragma once
#include <Relay.h>

// Keep this state on the layer owner. Times are all in the layer's
// unscaled media clock. No display callback is requested to learn phase.
typedef struct {
    double sample;
    int64_t tick;
    unsigned consecutive;
    double armedFor;
    RelayState before;
} ArrivalClock;

typedef struct {
    RelayState after;
    RelayCurve curve;
    double target;
    int64_t tick;
    bool replacement;
} ArrivalPlan;

static inline void arrivalObserve(ArrivalClock *c, double target, int64_t tick, double interval) {
    if (!isfinite(target) || !isfinite(interval) || fabs(interval - 1. / RelayHz) > .00035 || tick < 0) {
        c->consecutive = 0;
        return;
    }
    bool regular = c->consecutive && tick == c->tick + 1 && fabs(target - c->sample - 1. / RelayHz) <= .00035;
    c->sample = target;
    c->tick = tick;
    c->consecutive = regular ? 2 : 1;
}

// The only information about the future is the next nominal date derived
// from the two recent callbacks. Never use the device event stamp as now.
static inline bool arrivalPlan(const ArrivalClock *c, const RelayState *s, RelayPacket packet, double now,
                               ArrivalPlan *out) {
    if (!packet.momentum || !s->tail.ready || !isfinite(now)) return false;
    bool replacement = c->armedFor > now && s->tick > c->before.tick;
    int64_t tick;
    double target;
    if (replacement) {
        // Several packets can arrive before the same refresh. Recompute
        // from the last accepted baseline, not another step into the future.
        tick = s->tick;
        target = c->armedFor;
    } else {
        if (c->consecutive < 2 || now < c->sample || now - c->sample > .5) return false;
        int64_t n = (int64_t)floor((now - c->sample) * RelayHz) + 1;
        if (c->tick > (INT64_C(1) << 46) - n) return false;
        tick = c->tick + n;
        target = c->sample + (double)n / RelayHz;
        if (tick <= s->tick || target - now < .001 || target - now > 1. / RelayHz + 1.e-8) return false;
        // The owner has fallen behind. A delivery must not advance its
        // unsampled manual state by more than the callback would.
        if (relayNeedsTick(s) && tick != s->tick + 1) return false;
        // The common dense part has no eligible slow movement.
        if (!packet.ended && !s->autonomous && packet.event - s->tail.lastEvent <= 4. / RelayHz) return false;
    }
    out->after = replacement ? c->before : *s;
    if (!relaySample(&out->after, &out->curve, packet, tick, 3072., true)) return false;
    if (!out->after.autonomous && !replacement) return false;
    out->tick = tick;
    out->target = target;
    out->replacement = replacement;
    return true;
}

// Publish only after installation. A failed installation can still wake
// the callback path with the last accepted state completely unchanged.
static inline void arrivalAccept(ArrivalClock *c, RelayState *s, const ArrivalPlan *p) {
    if (!p->replacement) c->before = *s;
    c->armedFor = p->target;
    *s = p->after;
}
