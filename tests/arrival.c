#include "Events.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static void prepared(EventHost *h, double origin) {
    eventInit(h, true);
    assert(incoming(h, 1, (RelayPacket){1., origin, false, false}, 1.));
    for (int i = 1; i <= 2; i++) {
        double when = 1. + i / 120.;
        assert(!incoming(h, 1 + i, (RelayPacket){when - .002, origin, true, false}, when - .0011));
        assert(eventSample(h, 120 + i, false));
    }
    assert(h->clock.consecutive == 2);
}

static void clocks(void) {
    EventHost h;
    prepared(&h, 10.);
    ArrivalClock c = h.clock;
    ArrivalPlan p;
    RelayPacket stop = {1.16, 12., true, true};
    double target = 140. / 120.;
    assert(!arrivalPlan(&c, &h.state, stop, target - .00099, &p));
    assert(arrivalPlan(&c, &h.state, stop, target - .00101, &p));
    assert(p.tick == 140 && fabs(p.target - target) < 1.e-10);
    assert(!arrivalPlan(&c, &h.state, stop, 1., &p));
    assert(!arrivalPlan(&c, &h.state, stop, 1.7, &p));
    assert(!arrivalPlan(&c, &h.state, stop, NAN, &p));
    arrivalObserve(&c, target, 140, 1. / 60.);
    assert(!c.consecutive);
    arrivalObserve(&c, target + 1. / 120., 141, 1. / 120.);
    assert(c.consecutive == 1);
    arrivalObserve(&c, target + 2. / 120. + .001, 142, 1. / 120.);
    assert(c.consecutive == 1);
    arrivalObserve(&c, target + 3. / 120. + .001, 143, 1. / 120.);
    assert(c.consecutive == 2);
    arrivalObserve(&c, NAN, 144, 1. / 120.);
    assert(!c.consecutive);
    arrivalObserve(&c, target, 143, NAN);
    assert(!c.consecutive);
    // A rejected proposal leaves the last accepted state unchanged.
    assert(h.state.tick == 122 && h.accepted == 3);
}

static void cancel(double origin, int sign, unsigned lag, unsigned change) {
    EventHost h, other;
    prepared(&h, origin);
    other = h;
    other.allow = false;
    double target = 140. / 120.;
    RelayPacket first = {target - .007, glideWrap(origin + sign * 2., 3072.), true, false};
    assert(incoming(&h, 4, first, target - .006));
    assert(!incoming(&other, 4, first, target - .006));
    assert(h.early == 1 && h.state.autonomous);
    for (unsigned i = 0; i < 40; i++) {
        if (i == lag) {
            double t = target + i / 120. - .0004;
            RelayPacket p = {t,
                             glideWrap(origin + sign * (change == 0   ? 7.
                                                        : change == 1 ? 1.
                                                                      : -1.),
                                       3072.),
                             change != 0, change != 0};
            incoming(&h, 5, p, t);
            incoming(&other, 5, p, t);
            if (!change) {
                assert(!h.state.autonomous && !h.clock.armedFor && h.accepted == 5);
                assert(h.curve.y[0] == p.target);
            }
        }
        eventSample(&h, 140 + i, false);
        eventSample(&other, 140 + i, false);
        bool a, b;
        unsigned x = eventPose(&h, 140 + i, &a);
        unsigned y = eventPose(&other, 140 + i, &b);
        assert(x == y && a == b);
    }
    assert(!relayNeedsTick(&h.state) && !relayNeedsTick(&other.state));
}

int main(void) {
    clocks();
    unsigned n = 0;
    for (unsigned j = 0; j < 5; j++)
        for (int sign = -1; sign <= 1; sign += 2)
            for (unsigned lag = 0; lag < 26; lag++)
                for (unsigned k = 0; k < 3; k++) {
                    double origin = (double[]){0., .5, 3071.75, 1024., 2047.875}[j];
                    cancel(origin, sign, lag, k);
                    ++n;
                }
    printf("Arrival clock, replacement and contact checks %u\n", n);
}
