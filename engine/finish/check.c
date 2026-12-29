#include "DMFinish.h"
#include <assert.h>
#include <stdio.h>
#include <stdint.h>

int main(void) {
    const double dt = 1. / 120.;
    for (unsigned variant = 0; variant < 2; variant++) {
        double peak = variant ? .5 : .4;
        for (uint32_t q = 1; q <= 2 * 65536; q++) {
            double d = q / 65536., before = 1, prev = 0;
            unsigned k = dmFinishLength(d, peak);
            assert(k >= 1 && k <= 6);
            if (k > 1) assert(d > (k == 2 ? .5 : k - 2) * peak);
            for (unsigned j = 1; j <= k; j++) {
                double r, mid, reverse;
                assert(dmFinish(d, j, dt, peak, &r) && dmFinish(-d, j, dt, peak, &reverse) && reverse == r);
                assert(dmFinish(d, j - .5, dt, peak, &mid) && fabs(mid - (before + r) * .5) < 1.e-12);
                double dx = (before - r) * d;
                assert(dx > 0 && dx <= peak + 1e-12 && fabs(dx - prev) <= .5 * peak + 1e-12);
                prev = dx;
                before = r;
                assert((r == 0.) == (j == k));
            }
            assert(prev <= .5 * peak + 1e-12);
        }
        double r;
        assert(dmFinish(0, 0., dt, peak, &r) && r == 0.);
        assert(dmFinish(1., -1., dt, peak, &r) && r == 1.);
        assert(!dmFinish(1., 2., dt, peak, NULL));
        assert(!dmFinish(2.001, 2., dt, peak, &r));
        assert(!dmFinish(-INFINITY, 1., dt, peak, &r));
        assert(!dmFinish(1., NAN, dt, peak, &r));
        assert(!dmFinish(1., 2., 1. / 60., peak, &r));
        assert(!dmFinish(1., 2., NAN, peak, &r));
        assert(!dmFinish(1., 2., dt, 1., &r));
        assert(!dmFinish(1., 2., dt, NAN, &r));
    }
    puts("Checked both signs and both limits at every Q16 distance through 2 px");
}
