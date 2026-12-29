#include "Events.h"
#include <assert.h>
#include <limits.h>

static ArrivalClock anchor(void) {
    ArrivalClock c = {0};
    arrivalObserve(&c, 1., 120, 1. / RelayHz);
    assert(c.consecutive == 1);
    arrivalObserve(&c, 2., 240, 1. / RelayHz);
    assert(c.consecutive == 1);
    arrivalObserve(&c, 3., 360, 1. / RelayHz);
    assert(c.consecutive == 1);
    arrivalObserve(&c, 3. + 1. / RelayHz, 361, 1. / RelayHz);
    assert(c.consecutive == 2);
    return c;
}

int main(void) {
    for (int dist = 1; dist <= 60; ++dist) {
        ArrivalClock c = anchor();
        double stamp = (361. + dist) / RelayHz;
        arrivalObserve(&c, stamp, 361 + dist, 1. / RelayHz);
        assert(c.consecutive == 2);
        assert(c.tick == 361 + dist && c.sample == stamp);
    }
    ArrivalClock b = anchor();
    const double dt = 1. / RelayHz;
    for (int sign = -1; sign <= 1; sign += 2) {
        ArrivalClock c = b;
        arrivalObserve(&c, b.sample + 5 * dt + .00034 * sign, 366, dt);
        assert(c.consecutive == 2);
        c = b;
        arrivalObserve(&c, b.sample + 5 * dt + .00036 * sign, 366, dt);
        assert(c.consecutive == 1);
        arrivalObserve(&c, c.sample + 3 * dt, 369, dt);
        assert(c.consecutive == 1);
        arrivalObserve(&c, c.sample + dt, 370, dt);
        assert(c.consecutive == 2);
    }
    ArrivalClock c = b;
    arrivalObserve(&c, b.sample + 61 * dt, 422, dt);
    assert(c.consecutive == 1);
    c = b;
    arrivalObserve(&c, b.sample, 361, dt);
    assert(c.consecutive == 1);
    c = b;
    arrivalObserve(&c, b.sample - dt, 360, dt);
    assert(c.consecutive == 1);
    c = b;
    arrivalObserve(&c, b.sample + 6 * dt, 367, dt * 2.);
    assert(!c.consecutive);
    c = b;
    arrivalObserve(&c, b.sample + 6 * dt, INT64_MAX, dt);
    assert(c.consecutive == 1);
    arrivalObserve(&c, b.sample + 7 * dt, -1, dt);
    assert(!c.consecutive);
    EventHost h;
    eventInit(&h, true);
    h.clock = b;
    assert(incoming(&h, 1, (RelayPacket){b.sample, 12., false, false}, b.sample));
    assert(!h.clock.consecutive && !h.clock.armedFor && h.state.tail.y == 12.);
    return 0;
}
