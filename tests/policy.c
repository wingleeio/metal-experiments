#include "Trace.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void check_feedback(void) {
    const double p = 1.0 / 120, a = 172800.0;
    assert(feedbackRequest(0, a, p) == 0);
    assert(feedbackRequest(a, a - .001, p) == 0);
    assert(feedbackRequest(a, a + 4.01 * p, p) == 0);
    assert(feedbackRequest(NAN, a, p) == 0);
    assert(feedbackRequest(a, a, 0) == 0);
    for (unsigned i = 0; i < 4000; i++) {
        double now = a + i * p / 1000;
        double t = feedbackRequest(a, now, p);
        assert(t - now >= p - .000250001 && t - now <= 2 * p - .000249999);
        assert(fabs(remainder(t + .00025 - a, p)) < 1e-9);
    }
}

static void check_history(void) {
    CostHistory h = {0};
    Frame f = {.decision = 1.0,
               .commit = 1.000060,
               .returned = 1.00009,
               .presentedCallEnd = 1.000104,
               .gpuStart = 1.000154,
               .gpuEnd = 1.000372,
               .status = 4};
    atomic_init(&f.called, true);
    atomic_init(&f.completed, false);
    measureHistory(&h, &f);
    assert(h.n == 0);
    atomic_store(&f.completed, true);
    for (unsigned i = 0; i < 96; ++i)
        measureHistory(&h, &f);
    assert(fabs(predict(&h).cpu - 0.00011) < 1e-12);
    assert(fabs(predict(&h).total - 0.00038) < 1e-12);
    assert(fabs(h.tail[2] - 0.00010) < 1e-12);
    assert(fabs(h.tail[3] - 0.00022) < 1e-12);
    // Force the highest bucket and then evict it completely.
    f.gpuEnd = 1.015;
    for (unsigned i = 0; i < 32; ++i)
        measureHistory(&h, &f);
    assert(fabs(predict(&h).total - 0.00512) < 1e-12);
    f.gpuEnd = 1.000372;
    for (unsigned i = 0; i < 256; ++i)
        measureHistory(&h, &f);
    assert(fabs(predict(&h).total - 0.00038) < 1e-12);
    for (unsigned j = 0; j < METRICS; ++j) {
        unsigned n = 0;
        for (unsigned k = 0; k < BINS; ++k)
            n += h.counts[j][k];
        assert(n == WINDOW);
    }
    ScrollBudget b = {0.00012, 0.00055, 0.00001, 0.00010};
    ScrollCost fast = predict(&h);
    b.until_present = fast.cpu + b.cpu_guard;
    assert(scroll_admit(b, fast, fast, true, true) == 0);
    b.until_present += 0.00001;
    assert(scroll_admit(b, fast, fast, true, false) == 1);
    assert(scroll_admit(b, fast, fast, true, true) == 2);
    assert(scroll_admit(b, fast, fast, false, false) == 0);
}

static double mod_px(double x) {
    double y = fmod(x, 3072.0);
    return y < 0 ? y + 3072.0 : y;
}

static void check_motion(void) {
    unsigned points = 0;
    for (int dir = -1; dir <= 1; dir += 2) {
        for (unsigned phase = 0; phase < 64; ++phase) {
            double origin = phase / 64. / 97.;
            for (int j = 0; j < 240; ++j) {
                double grid = 5. + j / 120.;
                double latest = floor((grid - origin) * 97.0) / 97. + origin;
                MotionPoint event[4];
                for (int i = 0; i < 4; ++i) {
                    double t = latest - (3 - i) / 97.;
                    event[i] = (MotionPoint){t, mod_px(t * dir * 6000.)};
                }
                MotionPoint a = scroll_sample(event[0], event[1], event[2], event[3], grid - .011, 0, 3072);
                MotionPoint b = scroll_sample(event[0], event[1], event[2], event[3], grid - .008, .003, 3072);
                assert(fabs(a.at - (grid - .011)) < 1e-9);
                assert(fabs(b.at - (grid - .008)) < 1e-9);
                assert(fabs(remainder(a.y - a.at * dir * 6000., 3072.)) < 1e-6);
                assert(fabs(remainder(b.y - b.at * dir * 6000., 3072.)) < 1e-6);
                ++points;
            }
        }
    }
    printf("Checked %u display positions with two policies, 64 input phases and both directions.\n", points);
}
static void check_geometry(void) {
    ScrollQuad list[32 * 80], subset[3 * 80];
    assert(sizeof(ScrollQuad) == 16 && sizeof(ScrollView) == 16);
    assert(!scroll_rows(list, 79, 1440, 0, 0));
    assert(!scroll_rows(list, 80, 799, 0, 0));
    assert(scroll_rows(list, 32 * 80, 1440, 0, 11));
    assert(scroll_rows(subset, 3 * 80, 1440, 31, 11));
    assert(memcmp(list + 31 * 80, subset, sizeof(ScrollQuad) * 80) == 0);
    assert(memcmp(list, subset + 80, sizeof(ScrollQuad) * 160) == 0);
    assert(scroll_ahead(-6000, 0.050, 50, 500) == 350);
}
int main(void) {
    check_feedback();
    check_history();
    check_motion();
    check_geometry();
    puts("Cost history, admission, motion and geometry checks passed.");
}
