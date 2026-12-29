#include "Glide.h"
#include <assert.h>
#include <stdio.h>

enum { Period = 3072 };
static void same(double a, double b) {
    assert(fabs(glideDelta(a, b, Period)) < 1.e-8);
}

static double step(TailState *state, TailFilter policy, double target, double event, double now, unsigned hz,
                   bool contact, bool end) {
    return tailPhaseStep(state, policy, target, event, now, 1. / hz, Period, !contact, end);
}

static void isolated(TailFilter kind, unsigned hz, double distance, int direction, int pauseMS) {
    const double dt = 1. / hz;
    const double start = direction == 1 ? Period - .125 : .125;
    const double target = glideWrap(start + distance * direction, Period);
    TailState finish = {0}, original = {0};
    same(step(&finish, kind, start, 1., 1., hz, true, false), start);
    same(step(&original, Extended, start, 1., 1., hz, true, false), start);
    double last = start, now = 1.2;
    unsigned a = 0, b = 0;
    for (unsigned i = 1; i <= hz; ++i) {
        if (i > 1) now += dt;
        if (i == 3) now += pauseMS * .001;
        double x = step(&finish, kind, target, 1.2, now, hz, false, true);
        double y = step(&original, Extended, target, 1.2, now, hz, false, true);
        double dx = direction * glideDelta(x, last, Period);
        assert(dx >= -1.e-9 && direction * glideDelta(target, x, Period) >= -1.e-9);
        if (hz >= 60) assert(dx <= (kind == Taper ? 48. : distance * 24.) / hz + 1.e-8);
        if (!finish.count) {
            assert(x == target);
            if (!a) a = i;
        }
        if (!original.count) {
            assert(y == target);
            if (!b) b = i;
        }
        if (a && b) break;
        last = x;
    }
    assert(a && b && a <= b);
    double length = kind == Taper && distance > 4. / 3. ? 6. : 5.;
    if (hz >= 60) assert(a == (unsigned)ceil(length * hz / 120. - 1.e-9));
    if (hz == 120) assert(a == length && b == 6);
    // Re-offering an unpresented endpoint never starts a second finish.
    same(step(&finish, kind, target, 1.2, now + dt, hz, false, true), target);
    assert(!finish.count);
}

static void crossing(TailFilter kind, int direction, unsigned ticks, double delta, bool touch) {
    double dt = 1. / 120;
    double start = direction > 0 ? Period - .25 : .25;
    double one = glideWrap(start + direction * 2., Period);
    double last = glideWrap(one + direction * delta, Period);
    TailState a = {0}, b = {0};
    same(step(&a, kind, start, 1., 1., 120, true, false), start);
    same(step(&b, Extended, start, 1., 1., 120, true, false), start);
    double now = 1.1;
    for (unsigned i = 0; i < ticks; ++i, now += dt) {
        double x = step(&a, kind, one, 1.1, now, 120, false, false);
        double y = step(&b, Extended, one, 1.1, now, 120, false, false);
        assert(x == y && a.count == b.count);
    }
    // A small separate zero-distance end consumes only the unfinished
    // part of the already-known motion. Large residuals keep both ramps.
    double prior = a.y;
    double gap = fabs(glideDelta(last, prior, Period));
    for (unsigned i = 0; i < 20; i++) {
        double t = now + i * dt;
        double x = step(&a, kind, last, now, t, 120, false, true);
        double y = step(&b, Extended, last, now, t, 120, false, true);
        if (gap > 2.) assert(x == y && a.count == b.count);
        assert(direction * glideDelta(x, prior, Period) >= -1.e-9);
        assert(direction * glideDelta(last, x, Period) >= -1.e-9);
        // A duplicate sample at the identical display target spends no time.
        same(step(&a, kind, last, now, t, 120, false, true), x);
        if (touch && i == 1) {
            double back = glideWrap(x - direction * 4, Period);
            same(step(&a, kind, back, t + dt, t + dt, 120, true, false), back);
            assert(!a.count);
            return;
        }
        if (!a.count) {
            assert(x == last);
            return;
        }
        prior = x;
    }
    assert(false);
}

int main(void) {
    unsigned runs = 0;
    const unsigned rates[] = {30, 48, 60, 72, 80, 90, 100, 120, 144, 165, 180, 240};
    const int stalls[] = {0, 5, 10, 20, 50};
    for (TailFilter kind = ShortFinish; kind <= Taper; kind++) {
        for (int sign = -1; sign <= 1; sign += 2) {
            for (unsigned i = 0; i < sizeof(rates) / sizeof(*rates); i++)
                for (unsigned j = 0; j < sizeof(stalls) / sizeof(*stalls); j++)
                    for (unsigned n = 1; n <= 256; n++) {
                        isolated(kind, rates[i], n / 128., sign, stalls[j]);
                        ++runs;
                    }
            for (unsigned t = 1; t <= 32; t++)
                for (unsigned delta = 0; delta <= 12; delta++)
                    for (unsigned touch = 0; touch < 2; touch++) {
                        crossing(kind, sign, t, delta * .25, touch);
                        ++runs;
                    }
        }
        // A direction change and a timestamp rollback cancel the coast.
        for (int i = 0; i < 3; i++) {
            TailState s = {0};
            step(&s, kind, 1, 1., 1., 120, true, false);
            step(&s, kind, 3, 1.2, 1.2, 120, false, true);
            assert(s.count);
            double next = i == 0 ? 0 : 3;
            same(step(&s, kind, next, i == 1 ? 1.1 : 1.21, i == 2 ? 1.15 : 1.21, 120, false, true), next);
            assert(!s.count);
        }
    }
    printf("%u short finishes, plus reversals and clock resets, passed.\n", runs);
}
