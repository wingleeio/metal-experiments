#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdint.h>
#include "Glide.h"

static double sample(TailState *s, double x, unsigned tick, bool active, bool ended) {
    const double now = tick / 120.;
    return tailPhaseStep(s, DMBounded, x, now, now, 1. / 120., 3072., active, ended);
}

static void landmarks(int sign) {
    // Force a wrap during the first eligible change. A second change is
    // enough to establish cadence. One more tick consumes the spare pixel.
    TailState s = {0};
    double x = sign > 0 ? 3064. : 8.;
    assert(sample(&s, x, 0, false, false) == x);
    x = glideWrap(x + 6. * sign, 3072.);
    assert(sample(&s, x, 1, true, false) == x);
    x = glideWrap(x + 4. * sign, 3072.);
    double y = sample(&s, x, 2, true, false);
    assert(glideDelta(x, y, 3072.) == sign && s.count == 1);
    TailState copy = s;
    assert(sample(&copy, x, 3, true, false) == x && !copy.count);
    copy = s;
    double other = glideWrap(x - sign * .75, 3072.);
    assert(sample(&copy, other, 3, true, false) == other && !copy.count);
    copy = s;
    assert(sample(&copy, other, 2, false, false) == other && !copy.count && !copy.regular);
    x = glideWrap(x + 6. * sign, 3072.);
    assert(glideDelta(x, sample(&s, x, 3, true, false), 3072.) == sign);
    assert(sample(&s, x, 4, true, true) == x && !s.count);
}

static void sequences(void) {
    // Vary quantization, duration, direction, packet sizes and contacts.
    // This is an invariant test. No input model is inferred from it.
    uint32_t seed = 40217;
    const double units[] = {.0625, .125, .5, 1., 1.5, 2.};
    for (int sign = -1; sign <= 1; sign += 2)
        for (unsigned u = 0; u < 6; ++u)
            for (unsigned k = 0; k < 2048; k++) {
                TailState s = {0};
                double x = glideWrap(sign * .25 * (k % 17), 3072.);
                double y = sample(&s, x, 0, false, false);
                unsigned tick = 0;
                for (unsigned i = 0; i < 32; ++i) {
                    seed = seed * 1664525u + 1013904223u;
                    double d = (1 + ((seed >> 8) % 9)) * units[u];
                    if (i % 7 == 5) tick += (seed >> 3) % 5;
                    x = glideWrap(x + sign * d, 3072.);
                    double v = sample(&s, x, ++tick, true, i == 31);
                    double moved = sign * glideDelta(v, y, 3072.);
                    double gap = sign * glideDelta(x, v, 3072.);
                    assert(isfinite(v) && v >= 0 && v < 3072.);
                    assert(moved >= -1.e-8 && gap >= -1.e-8 && gap <= 3.5 + 1.e-8);
                    y = v;
                    if (i % 5 == 0) {
                        TailState t = s;
                        double contact = glideWrap(x - sign * 2., 3072.);
                        assert(sample(&t, contact, tick, false, false) == contact && !t.count);
                        t = s;
                        assert(sample(&t, contact, tick + 1, true, false) == contact && !t.count);
                    }
                }
                for (unsigned tick2 = 1; tick2 <= 30; ++tick2) {
                    double v = sample(&s, x, tick + tick2, true, true);
                    assert(sign * glideDelta(v, y, 3072.) >= -1.e-8 &&
                           sign * glideDelta(x, v, 3072.) >= -1.e-8);
                    y = v;
                }
                assert(y == x && !s.count);
            }
}

int main(void) {
    landmarks(1);
    landmarks(-1);
    assert(dmEntryLimit(DMNativeThree, 4, 0, 1. / 120., 1. / 60., false) == 3.5);
    assert(dmEntryLimit(DMNativeThree, 4, 0, 1. / 120., 1. / 120., true) == 3.5);
    assert(dmEntryLimit(DMNativeThree, 4, 0, 1. / 30., 1. / 120., false) == 3.5);
    sequences();
    puts("24,576 monotone sequences, contact, reversal, lag, wrap and exact rest checked");
    return 0;
}
