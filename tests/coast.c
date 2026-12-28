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
int main(void) {
    test(60, 1);
    test(60, -1);
    test(120, 1);
    test(120, -1);
    assert(glideUniform(3071.5, 3072) == 0x80000bffu);
    assert(glideUniform(3072. - .0000001, 3072) == 0);
}
