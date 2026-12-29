#include "Glide.h"
#include <assert.h>
#include <stdio.h>

static const unsigned period = 3072;

// Late inertia followed by a separate end marker or a small final delta.
static void slow(unsigned hz, int sign, double spacing, double distance, double final, int interrupt) {
    double frame = 1. / hz;
    double start = sign > 0 ? period - .125 : .125;
    TailState state = {0};
    assert(tailPhaseStep(&state, Extended, start, 1, 1, frame, period, false, false) == start);
    double first = glideWrap(start + sign * distance, period);
    double last = glideWrap(first + sign * final, period);
    double prior = start;
    unsigned endAt = (unsigned)ceil(hz * spacing);
    for (unsigned i = 0; i < endAt + hz; ++i) {
        bool end = i >= endAt;
        double event = end ? 1.1 + spacing : 1.1;
        double t = 1.1 + i * frame;
        if (interrupt && i == endAt / 2) {
            double finger = glideWrap(prior - 5. * sign, period);
            assert(tailPhaseStep(&state, Extended, finger, t, t, frame, period, false, false) == finger);
            assert(!state.count);
            return;
        }
        double goal = end ? last : first;
        double next = tailPhaseStep(&state, Extended, goal, event, t, frame, period, true, end);
        double step = sign * glideDelta(next, prior, period);
        double gap = sign * glideDelta(goal, next, period);
        assert(step >= -1.e-9 && gap >= -1.e-9 && gap <= 3.5 + 1.e-9);
        if (!end && i + 1 < .2 * hz) {
            assert(step > 0 && state.count);
        }
        if (end && !state.count) {
            assert(next == goal);
            assert((i - endAt) * frame <= .067);
            return;
        }
        prior = next;
    }
    assert(false);
}

int main(void) {
    const unsigned rates[] = {60, 80, 90, 100, 120, 144, 165, 240};
    unsigned tests = 0;
    for (unsigned i = 0; i < sizeof(rates) / sizeof(*rates); ++i) {
        for (int direction = -1; direction <= 1; direction += 2)
            for (unsigned ms = 20; ms <= 270; ms += 5)
                for (unsigned delta = 1; delta <= 8; delta++)
                    for (unsigned end = 0; end <= 4; end++)
                        for (int cancel = 0; cancel <= 1; cancel++) {
                            slow(rates[i], direction, ms * .001, delta * .25, end * .5, cancel);
                            tests++;
                        }
    }
    printf("%u extended coast and catch cases passed.\n", tests);
}
