#include "Coast.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    unsigned flag;
    double event, frame, y;
    TailState state = {0};
    unsigned n = 0;
    while (scanf("%lf%lf%lf%u", &event, &frame, &y, &flag) == 4) {
        bool previouslyEnded = state.ending;
        bool start = (flag & 5) == 5 && (!previouslyEnded || state.lastTarget != y);
        double position = tailPhaseStep(&state, Taper, y, event, frame, 1. / 120., 3072, flag & 1, flag & 4);
        unsigned packed = glideUniform(position, 3072);
        printf("%u %u %u", (packed << 16) | (packed >> 16), state.count != 0, start);
        if (start) {
            Coast plan;
            TailState before;
            memcpy(&before, &state, sizeof(state));
            if (coastBuild(&plan, &state, 1. / 120., 3072)) {
                for (unsigned i = 0; i < plan.count; i++)
                    printf(" %.17g", plan.y[i]);
            }
            assert(memcmp(&before, &state, sizeof(state)) == 0);
        }
        putchar('\n');
        ++n;
    }
    return n && feof(stdin) && !ferror(stdin) && !fflush(stdout) ? 0 : 1;
}
