#include "Step.h"
#include <assert.h>
#include <stdio.h>

static unsigned q16(double y) {
    uint32_t v = glideUniform(y, 3072);
    return (v << 16) | (v >> 16);
}

int main(void) {
    unsigned key = 0, batch, flags, hz, priorFlags = 0;
    double event, frame, position, priorStamp = 0., priorTarget = 0.;
    TailState state[4] = {0};
    while (scanf("%u%u%lf%lf%lf%u", &batch, &hz, &event, &frame, &position, &flags) == 6) {
        bool again = key == batch && flags == priorFlags && event == priorStamp && position == priorTarget;
        if (key != batch) {
            assert(batch == key + 1);
            for (unsigned j = 0; j < 4; j++)
                state[j] = (TailState){0};
            key = batch;
        }
        assert(hz == 120 && flags < 16 && position >= 0 && position < 3072 && isfinite(frame) &&
               isfinite(event));
        for (unsigned j = 0; j < 4; j++) {
            TailFilter f = j % 2 ? Taper : Extended;
            TailState *s = state + j;
            double y = j < 2 ? tailPhaseStep(s, f, position, event, frame, 1. / hz, 3072, flags & 1, flags & 4)
                             : sampleFinalStep(s, f, position, event, frame, 1. / hz, 3072, flags & 1,
                                               flags & 4, again);
            printf("%u %d%c", q16(y), s->count != 0, j == 3 ? '\n' : ' ');
        }
        priorFlags = flags;
        priorStamp = event;
        priorTarget = position;
    }
    return feof(stdin) && key && !ferror(stdin) && !fflush(stdout) ? 0 : 2;
}
