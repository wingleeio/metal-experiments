#include "Relay.h"
#include <assert.h>
#include <stdio.h>

static void interrupt(double origin, double delta, bool end, unsigned after, int next) {
    const double span = 3072.;
    RelayState m = {0}, h = {0};
#ifdef TEST_OVERLAP
    h.acceptOverlap = true;
#endif
    RelayCurve p = {0}, q = {0};
    RelayPacket contact = {1., origin, false, false};
    assert(relaySample(&m, &p, contact, 120, span, false));
    assert(relaySample(&h, &q, contact, 120, span, true));
    RelayPacket coast = {1.125, glideWrap(origin + delta, span), true, end};
    assert(relaySample(&m, &p, coast, 135, span, false));
    assert(relaySample(&h, &q, coast, 135, span, true));
    assert(h.autonomous && !relayNeedsTick(&h) && q.count >= 2 && q.count <= RelayCapacity);
    assert(p.count == 1 && p.y[0] == q.y[0]);
    for (unsigned j = 1; j < after && relayNeedsTick(&m); j++) {
        assert(relaySample(&m, &p, coast, 135 + j, span, false));
        assert(glideDelta(p.y[0], q.y[relayIndex(&q, j)], span) == 0.);
    }
    RelayPacket follow = {1.125 + after / 120.,
                          glideWrap(coast.target + (next == 0   ? 0
                                                    : next == 1 ? delta
                                                                : -delta),
                                    span),
                          next != 0, next == 2};
    assert(relaySample(&m, &p, follow, 135 + after, span, false));
    assert(relaySample(&h, &q, follow, 135 + after, span, true));
    assert(p.y[0] == q.y[0]);
    if (!next) assert(!relayNeedsTick(&h) && !h.autonomous && p.y[0] == relayGrid(follow.target));
    for (unsigned j = 1; j < 40; j++) {
        if (relayNeedsTick(&m)) assert(relaySample(&m, &p, follow, 135 + after + j, span, false));
        if (relayNeedsTick(&h)) assert(relaySample(&h, &q, follow, 135 + after + j, span, true));
        int64_t age = 135 + after + j - h.tick;
        assert(glideDelta(p.y[0], q.y[relayIndex(&q, age)], span) == 0.);
    }
    assert(!relayNeedsTick(&m) && !relayNeedsTick(&h));
    assert(p.y[0] == relayGrid(follow.target));
    assert(relaySample(&h, &p, coast, 1, span, true));
    assert(!h.autonomous && !relayNeedsTick(&h) && p.y[0] == relayGrid(coast.target));
#ifdef TEST_OVERLAP
    assert(h.acceptOverlap);
#endif
}

static void overlapping(int sign) {
    RelayState h = {0};
#ifdef TEST_OVERLAP
    h.acceptOverlap = true;
#endif
    RelayCurve q;
    const double span = 3072.;
    RelayPacket contact = {1., 7., false, false};
    RelayPacket shortStep = {1.033, 7. + sign, true, false};
    RelayPacket longStep = {1.075, 7. + sign * 2., true, false};
    assert(relaySample(&h, &q, contact, 120, span, true));
    assert(relaySample(&h, &q, shortStep, 124, span, true));
    assert(!h.autonomous && relayNeedsTick(&h));
    for (int tick = 125; tick < 129; tick++)
        assert(relaySample(&h, &q, shortStep, tick, span, true));
    assert(relaySample(&h, &q, longStep, 129, span, true));
    assert(h.tail.count == 2);
#ifdef TEST_OVERLAP
    assert(h.autonomous && !relayNeedsTick(&h));
    assert(q.count > 1 && q.y[q.count - 1] == longStep.target);
#else
    assert(!h.autonomous && relayNeedsTick(&h));
#endif
    assert(relaySample(&h, &q, contact, 129, span, true));
    assert(!h.autonomous && !relayNeedsTick(&h) && q.count == 1 && q.y[0] == contact.target);
}

int main(void) {
    overlapping(1);
    overlapping(-1);
    unsigned n = 0;
    for (unsigned j = 0; j < 4; j++)
        for (int d = -2; d <= 2; d++)
            if (d)
                for (unsigned k = 0; k < 2; k++)
                    for (unsigned t = 0; t <= 32; t++)
                        for (int which = 0; which < 3; which++) {
                            double start = (double[]){.125, 3071.875, 1020.5, 0.}[j];
                            interrupt(start, d, k, t, which);
                            n++;
                        }
    RelayState s = {0};
    RelayCurve p = {0};
    RelayPacket a = {.event = 1., .target = 1.};
    assert(!relaySample(&s, &p, a, -1, 3072, true));
    assert(!relaySample(&s, &p, a, INT64_MAX, 3072, true));
    assert(!relaySample(&s, &p, a, 0, INFINITY, true));
    a.target = NAN;
    assert(!relaySample(&s, &p, a, 0, 3072, true));
    assert(!s.tail.ready && !s.autonomous && !relayNeedsTick(&s));
    printf("Relay interruptions, seam and clock resets %u\n", n);
}
