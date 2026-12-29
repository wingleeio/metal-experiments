#include "DMRate.h"
#include "../lane/DMWindow.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    DMContactRate rate = {0};
    const double p = 1. / 120.;
    assert(!dmAwaitContact(NULL, 1, 1, 2, p, true));
    for (unsigned hz = 60; hz <= 120; hz += 60) {
        for (unsigned k = 0; k < 5000; k++) {
            const double x = (double)k / hz;
            assert(!dmAwaitContact(&rate, 50 + x, 10 + x, 10 + x + p, p, k == 0));
        }
    }
    // A 240 Hz stream with a different monotonic origin to the timer.
    for (unsigned k = 0; k < 5000; k++) {
        double x = k * p * .5;
        double available = (k % 2 ? .3 : .8) * p;
        assert(dmAwaitContact(&rate, x, 20 + x, 20 + x + available, p, k == 0) == (k >= 2 && k % 2 == 0));
    }
    // The predicted second packet never arrives. Keep the input that did.
    DMWindow timer;
    DMPendingContact ready;
    assert(dmInitWindow(&timer, 100, p, .001));
    assert(dmQueueContact(&timer, 100 + .1 * p, 22, 123456));
    assert(dmAwaitContact(&rate, 2500 * p, 100 + .1 * p, timer.pending.cutoff, p, false));
    double expiry = timer.pending.cutoff;
    assert(!dmTakeContact(&timer, nextafter(expiry, -INFINITY), &ready));
    assert(dmTakeContact(&timer, expiry, &ready));
    assert(ready.q == 123456 && ready.packet == 22 && ready.tick == 1);
    assert(!dmTakeContact(&timer, expiry + p, &ready));
    // A gap, a recontact, an old timestamp, a late service and an invalid sample.
    double s = 2600 * p;
    assert(!dmAwaitContact(&rate, s, 1, 2, p, false));
    assert(!dmAwaitContact(&rate, s += .4 * p, 1, 2, p, false));
    assert(dmAwaitContact(&rate, s += .6 * p, 1, 2, p, false));
    assert(!dmAwaitContact(&rate, s += .3 * p, 1, 2, p, true));
    assert(!dmAwaitContact(&rate, s += .4 * p, 1, 2, p, false));
    assert(dmAwaitContact(&rate, s += .3 * p, 1, 2, p, false));
    assert(!dmAwaitContact(&rate, s -= .2 * p, 1, 2, p, false));
    assert(!dmAwaitContact(&rate, s += .4 * p, 1, 2, p, false));
    assert(!dmAwaitContact(&rate, s += .4 * p, 2, 1, p, false));
    assert(!dmAwaitContact(&rate, NAN, 1, 2, p, false));
    assert(!rate.valid && !rate.high);
    assert(!dmAwaitContact(&rate, s, 1, 2, 0, false));
    puts("Sparse, dense, variable, missing-packet, recontact and invalid input checks passed");
}
