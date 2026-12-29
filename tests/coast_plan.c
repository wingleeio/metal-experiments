#include "Coast.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>

int main(void) {
    const double hz[] = {60, 72, 80, 90, 96, 100, 119.88, 120};
    const double origin[] = {0., .5, 1., 396., 3071., 3071.75};
    unsigned n = 0;
    Coast c;
    TailState empty = {0};
    assert(!coastBuild(&c, &empty, 1. / 120., 3072));
    for (unsigned i = 0; i < sizeof(hz) / sizeof(*hz); i++)
        for (unsigned j = 0; j < sizeof(origin) / sizeof(*origin); j++)
            for (int d = -16; d <= 16; d++) {
                if (!d) continue;
                double nominal = 1. / hz[i], y = origin[j];
                double goal = glideWrap(y + d * .125, 3072);
                TailState state = {0};
                tailPhaseStep(&state, Taper, y, 10., 10., nominal, 3072, false, false);
                assert(!coastBuild(&c, &state, nominal, 3072));
                double first = tailPhaseStep(&state, Taper, goal, 10.2, 10.2, nominal, 3072, true, true);
                TailState before;
                memcpy(&before, &state, sizeof state);
                assert(coastBuild(&c, &state, nominal, 3072));
                assert(!memcmp(&before, &state, sizeof state));
                assert(c.count >= 2 && c.count <= CoastLimit && c.y[0] == first);
                assert(coastAt(&c, -.1) == first && fabs(glideDelta(coastAt(&c, .20), goal, 3072)) < 1.e-8);
                for (unsigned t = 1; t < c.count; t++) {
                    double x =
                        tailPhaseStep(&state, Taper, goal, 10.2, 10.2 + t * nominal, nominal, 3072, true, true);
                    assert(fabs(glideDelta(x, coastAt(&c, t * nominal), 3072)) < 1.e-8);
                    assert((c.y[t] - c.y[t - 1]) * d >= 0.);
                    double half = (c.y[t] + c.y[t - 1]) * .5;
                    assert(fabs(coastAt(&c, (t - .5) * nominal) - half) < 1.e-8);
                }
                assert(!state.count);
                before.ending = false;
                assert(!coastBuild(&c, &before, nominal, 3072));
                before.ending = true;
                assert(!coastBuild(&c, &before, 1. / 240., 3072));
                ++n;
            }
    printf("%u static endpoint plans checked across seams, directions and refresh rates\n", n);
}
