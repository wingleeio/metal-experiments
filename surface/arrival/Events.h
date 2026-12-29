#pragma once
#include "Arrival.h"

typedef struct {
    ArrivalClock clock;
    RelayState state;
    RelayCurve curve;
    RelayPacket latest;
    unsigned packet, accepted, installs, mutations, callbacks, early;
    double target;
    bool allow;
} EventHost;

// Replay owner. The code between incoming() and sample() never advances
// the compositor or reads its future records.
static inline void eventInit(EventHost *h, bool earlier) {
    *h = (EventHost){.state.acceptOverlap = true, .allow = earlier};
}
static inline bool eventApply(EventHost *h, int64_t tick, double local) {
    h->clock.armedFor = 0.;
    if (!relaySample(&h->state, &h->curve, h->latest, tick, 3072., true)) return false;
    h->target = local;
    h->accepted = h->packet;
    ++h->mutations;
    h->installs += h->state.autonomous;
    return true;
}
static inline bool incoming(EventHost *h, unsigned id, RelayPacket p, double now) {
    h->latest = p;
    h->packet = id;
    if (!p.momentum) {
        // Manual input always cancels. The contact clock is based on
        // the event's processing time, even when it shares a tick.
        h->clock.consecutive = 0;
        int64_t tick = llround(now * RelayHz);
        if (tick < h->state.tick) tick = h->state.tick;
        return eventApply(h, tick, now);
    }
    ArrivalPlan plan;
    if (!h->allow || !arrivalPlan(&h->clock, &h->state, p, now, &plan)) return false;
    arrivalAccept(&h->clock, &h->state, &plan);
    h->target = plan.target;
    h->curve = plan.curve;
    h->accepted = id;
    h->early++;
    h->mutations++;
    h->installs += h->state.autonomous;
    return true;
}
static inline bool eventSample(EventHost *h, int64_t tick, bool blocked) {
    if (blocked || (h->packet == h->accepted && !relayNeedsTick(&h->state))) return false;
    if (!h->latest.momentum) return false;
    h->callbacks++;
    arrivalObserve(&h->clock, (double)tick / RelayHz, tick, 1. / RelayHz);
    return eventApply(h, tick, (double)tick / RelayHz);
}
static inline unsigned eventPose(const EventHost *h, int64_t tick, bool *pending) {
    unsigned k = relayIndex(&h->curve, tick - h->state.tick);
    *pending = h->state.autonomous ? k + 1 < h->curve.count : relayNeedsTick(&h->state);
    unsigned packed = glideUniform(glideWrap(h->curve.y[k], 3072.), 3072);
    return (packed << 16) | (packed >> 16);
}
