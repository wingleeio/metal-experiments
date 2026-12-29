#pragma once
#include "Glide.h"
#include <limits.h>

// A single writer. Inputs are measured in physical pixels. A tick is a
// presentation opportunity on a fixed 120 Hz local clock, never a timer
// callback count. No counter needs to run when the application is idle.
enum { RelayHz = 120, RelayCapacity = 26 };
typedef struct {
    double event, target;
    bool momentum, ended;
} RelayPacket;

typedef struct {
    TailState tail;
    RelayPacket packet;
    int64_t tick;
    bool autonomous;
} RelayState;

typedef struct {
    unsigned count;
    double y[RelayCapacity]; // unwrapped, rounded once to the Q16 grid
} RelayCurve;

static inline double relayGrid(double x) {
    return round(x * 65536.) / 65536.;
}

static inline void relayAdvance(TailState *s, RelayPacket packet, int64_t tick, double span) {
    tailPhaseStep(s, Taper, packet.target, packet.event, (double)tick / RelayHz, 1. / RelayHz, span,
                  packet.momentum, packet.ended);
}

// The only known motion is the unapplied part of packets already received.
// The first key is the current sample. Do not peek at the next input.
static inline bool relayBuild(RelayCurve *out, const RelayState *state, double span) {
    const TailState *sample = &state->tail;
    if (!sample->count || !state->packet.momentum || !sample->ready) return false;
    for (unsigned i = 0; i < sample->count; i++) {
        PendingDelta d = sample->deltas[i];
        if (!d.finalStep && d.duration <= 8. / RelayHz) return false;
    }
    double y = sample->y;
    double distance = glideDelta(sample->lastTarget, y, span);
    if (!isfinite(distance) || !distance || fabs(distance) > 3.50000001 || sample->direction * distance < 0.)
        return false;
    TailState s = *sample;
    double previous = out->y[0];
    for (unsigned i = 1; i < RelayCapacity; i++) {
        relayAdvance(&s, state->packet, state->tick + i, span);
        double next = relayGrid(y + glideDelta(s.y, y, span));
        if (!isfinite(next) || (next - previous) * distance < 0. ||
            (next - relayGrid(y + distance)) * distance > 0.)
            return false;
        previous = out->y[i] = next;
        if (!s.count) {
            if (next != relayGrid(y + distance)) return false;
            out->count = i + 1;
            return true;
        }
    }
    return false;
}

static inline bool relayNeedsTick(const RelayState *s) {
    return s->tail.count && !s->autonomous;
}

// Call on a new packet, or while relayNeedsTick is true. The caller can
// stage a copy of RelayState and publish it after a successful transaction.
// A fresh touch interrupts even at the same clock value. A backward clock
// clears the old impulse instead of spending it on another time base.
static inline bool relaySample(RelayState *s, RelayCurve *out, RelayPacket p, int64_t tick, double span,
                               bool allow) {
    if (!s || !out || tick < 0 || tick > (INT64_C(1) << 46) || !isfinite(span) || span < 8. || span > 65535. ||
        !isfinite(p.event) || !isfinite(p.target) || p.target < 0 || p.target >= span)
        return false;
    if (s->tail.ready && tick < s->tick) *s = (RelayState){0};
    if (s->autonomous && p.momentum) {
        // Resume the old filter only on the next changed packet. Advance
        // its *state*, never the display, to the last key before this tick.
        int64_t through = tick - s->tick;
        for (int64_t k = 1; k < through && s->tail.count && k < RelayCapacity; k++)
            relayAdvance(&s->tail, s->packet, s->tick + k, span);
    }
    relayAdvance(&s->tail, p, tick, span);
    s->tick = tick;
    s->packet = p;
    out->count = 1;
    out->y[0] = relayGrid(s->tail.y);
    s->autonomous = allow && relayBuild(out, s, span);
    return true;
}

static inline unsigned relayIndex(const RelayCurve *p, int64_t ticks) {
    if (!p || !p->count) return 0;
    return ticks <= 0 ? 0 : ticks >= p->count ? p->count - 1 : (unsigned)ticks;
}
