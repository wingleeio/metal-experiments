#include "Cadence.h"
#include <assert.h>
#include <stdio.h>

enum { Period = 3072 };

static uint64_t event(unsigned us, unsigned flags, double y) {
    assert(y >= 0 && y < Period);
    return (uint64_t)us << 32 | (uint64_t)flags << 28 | (uint32_t)llround(y * 65536.);
}

static void contacts(unsigned hz) {
    double p = 1. / hz;
    unsigned us = (unsigned)llround(1.e6 * p);
    uint64_t a = event(1000000, 2, 3070);
    uint64_t b = event(1000000 + us, 2, 3071);
    uint64_t c = event(1000000 + 2 * us, 2, 0);
    // Two new inputs including a wrap. Use exactly one. Consume the
    // remaining packet at the next refresh even if the stream ends.
    assert(contactPacket(a, b, c, 1 + 2.3 * p, p, Period) == b);
    assert(contactPacket(b, b, c, 1 + 3.3 * p, p, Period) == c);
    // A faster stream can deliver three half-steps during one interval.
    uint64_t fast = event(1000000 + us + us / 2, 2, 3071.5);
    assert(contactPacket(a, b, fast, 1 + 1.9 * p, p, Period) == b);
    // Never keep a stale sample or process an out-of-order history.
    assert(contactPacket(a, b, c, 1 + 4 * p, p, Period) == c);
    assert(contactPacket(a, c, b, 1 + 2.2 * p, p, Period) == b);
    assert(contactPacket(a, c, c, 1 + 2.2 * p, p, Period) == c);
    assert(contactPacket(a, b, c, 1 + 1.5 * p, p, Period) == c);
    assert(contactPacket(a, a, c, 1 + 2.2 * p, p, Period) == c);
    for (unsigned flags = 0; flags < 16; ++flags) {
        if (flags == 2) continue;
        uint64_t now = event(1000000 + 2 * us, flags, 0);
        assert(contactPacket(a, b, now, 1 + 2.1 * p, p, Period) == now);
        assert(contactPacket(a, event(1000000 + us, flags, 3071), c, 1 + 2.1 * p, p, Period) == c);
        assert(contactPacket(event(1000000, flags, 3070), b, c, 1 + 2.1 * p, p, Period) == c);
    }
    uint64_t turned = event(1000000 + 2 * us, 2, 3068);
    assert(contactPacket(a, b, turned, 1 + 2.2 * p, p, Period) == turned);
    assert(contactActive(a, 1 + p, p) && !contactActive(a, 1 + 2.2 * p, p));
    assert(!contactActive(event(1000000, 3, 0), 1 + p, p));
    assert(canLatch(10, 10.003) && !canLatch(10, 10.001) && !canLatch(11, 10.5));
}

static void finish(unsigned hz, int sign, double gap, double delta) {
    TailState state = {0};
    double p = 1. / hz, x = sign > 0 ? Period - .25 : .25;
    double target = glideWrap(x + delta * sign, Period);
    tailPhaseStep(&state, Settle, x, 1, 1, p, Period, false, false);
    double t = 1 + gap;
    unsigned frames = 0;
    do {
        double next = tailPhaseStep(&state, Settle, target, 1 + gap, t, p, Period, true, true);
        double advance = glideDelta(next, x, Period) * sign;
        assert(advance > 0 && advance <= delta * .4 + 1.e-6);
        assert(sign * glideDelta(target, next, Period) >= -1.e-8);
        ++frames;
        assert(frames <= 12);
        x = next;
        t += p;
    } while (state.count);
    assert(x == target);
    assert(frames == (unsigned)ceil(.05 * hz));
    // Even a long pause must not force a tiny inertial packet to snap.
    target = glideWrap(x + delta * sign, Period);
    double cur = tailPhaseStep(&state, Settle, target, t + .4, t + .4, p, Period, true, false);
    assert(cur != target && state.count);
    double finger = glideWrap(x - sign * 5., Period);
    assert(tailPhaseStep(&state, Settle, finger, t + .41, t + .41, p, Period, false, false) == finger);
    assert(state.count == 0);
}

int main(void) {
    const unsigned rates[] = {60, 80, 90, 100, 120, 144, 165, 240};
    for (unsigned i = 0; i < sizeof(rates) / sizeof(*rates); ++i) {
        unsigned hz = rates[i];
        contacts(hz);
        for (int d = -1; d <= 1; d += 2)
            for (unsigned delta = 1; delta <= 8; delta++)
                for (unsigned ms = 70; ms <= 370; ms += 10)
                    finish(hz, d, .001 * ms, .25 * delta);
    }
    puts("Bounded direct sampling and 3,968 fractional stop cases passed.");
    return 0;
}
