#include "Glide.h"
#include <assert.h>
#include <stdio.h>

static void test(unsigned hz, int dir) {
    const double period = 3072, frame = 1. / hz;
    double target = dir > 0 ? period - 9 : 9;
    double t = 1, input = 1;
    GlideState state = {0};
    assert(glideStep(&state, target, input, t, frame, period, false) == target);
    // Quantized packets wind down at roughly 16.7, 33.3 and 66.7 ms.
    double prev = target, peak = 0, maxBehind = 0, last = 0;
    unsigned fractional = 0, moving = 0;
    unsigned count = 15, interval = 0;
    for (unsigned i = 0; i < 2 * hz; i++) {
        t += frame;
        if (i == interval && count) {
            target = glideWrap(target + dir * 2, period);
            input = t;
            last = t;
            interval += count > 9 ? hz / 60 : count > 3 ? hz / 30 : hz / 15;
            count--;
        }
        double y = glideStep(&state, target, input, t, frame, period, true);
        double step = glideDelta(y, prev, period) * dir;
        double lag = glideDelta(target, y, period) * dir;
        assert(step >= -1e-7 && lag >= -1e-7 && y >= 0 && y < period);
        if (step > .001) ++moving;
        if (fabs(y - round(y)) > 1e-4) ++fractional;
        if (step > peak) peak = step;
        if (lag > maxBehind) maxBehind = lag;
        if (!count && t - last > .101) assert(!state.pending && target == y);
        prev = y;
    }
    assert(count == 0 && !state.pending && prev == target && fractional > 12);
    assert(peak < 2.0 && maxBehind < 4.5);
    printf("%u Hz direction %+d, 15 native steps became %u moving samples, peak %.3f px, lag <= %.3f px, exact "
           "end.\n",
           hz, dir, moving, peak, maxBehind);
    for (int i = 0; i < 50; i++) {
        t += frame;
        target = glideWrap(target + dir * (i + 1) * .281, period);
        assert(glideStep(&state, target, t, t, frame, period, false) == target && !state.pending);
    }
    // Reverse, then retouch. Neither may continue the old glide.
    for (int i = 0; i < 4; i++) {
        t += frame;
        target = glideWrap(target + dir, period);
        glideStep(&state, target, t, t, frame, period, true);
    }
    assert(state.pending);
    t += frame;
    target = glideWrap(target - dir, period);
    assert(glideStep(&state, target, t, t, frame, period, true) == target && !state.pending);
    t += frame;
    target = glideWrap(target - dir, period);
    glideStep(&state, target, t, t, frame, period, true);
    t += frame;
    target = glideWrap(target + dir * .5, period);
    assert(glideStep(&state, target, t, t, frame, period, false) == target && !state.pending);
}
static void finiteTest(unsigned hz, TailFilter kind, int dir) {
    const double period = 3072, frame = 1. / hz;
    for (unsigned spacing = 1; spacing <= hz / 6; ++spacing) {
        TailState s = {0};
        double prev = dir < 0 ? 8 : period - 8, target = prev;
        double event = 1, t = 1;
        assert(tailStep(&s, kind, prev, 1, 1, frame, period, false) == prev);
        unsigned moves = 0;
        for (unsigned i = 0; i < 6 * spacing + hz / 5; i++) {
            t += frame;
            if (i < 6 * spacing && !(i % spacing)) {
                target = glideWrap(target + 2 * dir, period);
                event = t;
            }
            double y = tailStep(&s, kind, target, event, t, frame, period, true);
            double delta = dir * glideDelta(y, prev, period);
            double behind = dir * glideDelta(target, y, period);
            assert(y >= 0 && y < period && s.count <= 16);
            assert(delta > -1e-6 && behind > -1e-6 && behind <= 3.501);
            if (delta > .001) moves++;
            if (hz == 120 && spacing >= 2) assert(delta <= 1.00001);
            if (t - event > .068) assert(!s.count && target == y);
            prev = y;
        }
        assert(prev == target && !s.count && moves >= 6);
        // A new touch, interruption or direction change must be immediate.
        t += frame;
        target = glideWrap(target + dir * 2, period);
        tailStep(&s, kind, target, t, t, frame, period, true);
        assert(s.count);
        t += frame;
        target = glideWrap(target - dir * 2, period);
        assert(tailStep(&s, kind, target, t, t, frame, period, true) == target && !s.count);
        t += frame;
        target = glideWrap(target - dir, period);
        tailStep(&s, kind, target, t, t, frame, period, true);
        t += frame;
        assert(tailStep(&s, kind, target, t, t, frame, period, false) == target && !s.count);
    }
}

static void gapTest(void) {
    double tick = 1. / 120.;
    const double period = 3072.;
    TailState timed = {0}, paced = {0};
    double peakT = 0, peakP = 0;
    for (unsigned step = 0; step < 14; ++step) {
        double frame = 1. + tick * (step + (step >= 4 ? 1 : 0));
        double event = step < 1 ? 1. : step < 3 ? 1. + tick : 1. + tick * 3;
        double source = step < 1 ? 0. : step < 3 ? 2. : 4.;
        double a = timed.y, b = paced.y;
        double u = tailStep(&timed, Adaptive, source, event, frame, tick, period, step > 0);
        double v = tailStep(&paced, Paced, source, event, frame, tick, period, step > 0);
        peakT = fmax(peakT, u - a);
        peakP = fmax(peakP, v - b);
    }
    assert(peakT >= 1.7 && peakP < 1.01 && timed.y == 4 && paced.y == 4 && !paced.count);
    // On-demand draws can start in a burst, then pause for a long
    // acquisition. The pending response counts slots, never a fake target.
    TailState slots = {0};
    tailStep(&slots, DrawablePaced, 0, 0, 0, tick, period, false);
    for (int i = 0; i < 8; ++i) {
        double when = i < 2 ? .05 + i * .0002 : .081 + (i - 2) * tick;
        double previous = slots.y;
        double y = tailStep(&slots, DrawablePaced, 2, .05, when, tick, period, true);
        assert(y > previous && y <= 2. && y - previous < .5);
    }
    assert(slots.y == 2 && slots.count == 0);
    printf("Missing target check, peak %.2f px elapsed and %.2f px paced, both at endpoint.\n", peakT, peakP);
}

int main(void) {
    gapTest();
    unsigned rates[] = {60, 80, 90, 100, 120, 144, 165, 240};
    for (unsigned i = 0; i < sizeof(rates) / sizeof(*rates); ++i) {
        for (int dir = -1; dir <= 1; dir += 2) {
            finiteTest(rates[i], FourTap, dir);
            finiteTest(rates[i], SevenTap, dir);
            finiteTest(rates[i], Adaptive, dir);
            finiteTest(rates[i], Paced, dir);
        }
    }
    puts("Finite filter bounds, reversals and stopping checks passed at eight refresh rates.");
    test(60, 1);
    test(60, -1);
    test(120, 1);
    test(120, -1);
    assert(glideUniform(3071.5, 3072) == 0x80000bffu);
    assert(glideUniform(3072. - .0000001, 3072) == 0);
}
