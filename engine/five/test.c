#include "DMFive.h"
#include <stddef.h>
#include <assert.h>
#include <stdint.h>

int main(void) {
    double value;
    const double t = 1. / 120., e = 1. / 65536.;
    assert(!dmFive(NAN, 1., t, &value) && !dmFive(2. + e, 1., t, &value));
    assert(!dmFive(2., 1., 1. / 60., &value) && !dmFive(2., 1., t, NULL));
    for (int i = -131072; i <= 131072; ++i) {
        double d = i * e, prior = 0., previous = 0.;
        for (int k = 0; k <= 6; ++k) {
            assert(dmFive(d, k, t, &value));
            assert(value >= 0. && value <= 1.);
            if (fabs(d) <= 1.6) {
                double old;
                assert(dmFinish(d, k, t, .4, &old) && old == value);
            }
            if (k >= 5) assert(!value);
            if (k <= 4 && fabs(d) > 1.6) assert(value > 0.);
            double x = round(fabs(d) * (1. - value) / e) * e;
            double step = x - prior;
            assert(step >= 0. && step <= .48 + e && step + previous <= .96 + e);
            assert(fabs(step - previous) <= .28 + 2. * e);
            prior = x;
            previous = step;
        }
        assert(prior == fabs(d));
    }
    return 0;
}
