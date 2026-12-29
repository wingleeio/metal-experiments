#include "DMWindow.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    DMWindow w;
    DMPendingContact ready;
    assert(!dmInitWindow(NULL, 0, .01, 0));
    assert(!dmInitWindow(&w, 0, .01, .01));
    assert(!dmInitWindow(&w, NAN, .01, 0));
    assert(!dmInitWindow(&w, 0, 0, .001));
    assert(!dmInitWindow(&w, 0, 1. / 120., -.001));
    for (unsigned hz = 60; hz <= 240; hz += 60) {
        double start = 4096., period = 1. / hz;
        assert(dmInitWindow(&w, start, period, .001));
        assert(!dmTakeContact(&w, start, &ready));
        assert(!dmQueueContact(&w, start, 1, 0));
        assert(!dmQueueContact(&w, NAN, 1, 0));
        for (unsigned k = 1; k <= 100000; k++) {
            double d = start + k * period;
            assert(dmQueueContact(&w, d - .8 * period, 2 * k - 1, 13));
            assert(!dmQueueContact(&w, d - .7 * period, 2 * k - 1, 14));
            assert(!dmQueueContact(&w, d + .2 * period, 2 * k, 15));
            assert(dmQueueContact(&w, d - .6 * period, 2 * k, 16));
            assert(!dmTakeContact(&w, d - .0011, &ready));
            assert(dmTakeContact(&w, d - .001, &ready));
            assert(ready.tick == k && ready.packet == 2 * k && ready.q == 16);
            assert(!dmTakeContact(&w, d, &ready));
        }
        assert(dmQueueContact(&w, start + period / 4, 1, 0));
        assert(dmInitWindow(&w, start + 1, period, .001));
        assert(!dmTakeContact(&w, start + 2, &ready));
    }
    puts("400000 coalesced intervals, expiry, phase reset and rejection checks passed");
}
