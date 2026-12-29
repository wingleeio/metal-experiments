// Re-evaluate the exact native path with recorded inputs and callback
// opportunities. There is no timer, display connection or synthesized input.
#include "experimental.h"
#include <assert.h>
#include <stdio.h>

static unsigned q16(double y) {
    uint32_t value = glideUniform(y, 3072);
    return (value << 16) | (value >> 16);
}

int main(void) {
    const double limits[] = {0., .4, .5, .75};
    unsigned key = 0, batch, flags, hz;
    double event, frame, position;
    enum { Arms = 7 };
    TailState state[Arms] = {0};
    FinishState finish[Arms] = {0};
    while (scanf("%u %u %lf %lf %lf %u", &batch, &hz, &event, &frame, &position, &flags) == 6) {
        if (key != batch) {
            assert(batch == key + 1);
            for (int i = 0; i < Arms; i++) {
                state[i] = (TailState){0};
                finish[i] = (FinishState){0};
            }
            key = batch;
        }
        assert(hz >= 30 && hz <= 240 && position >= 0 && position < 3072 && flags < 16 && key > 0);
        int momentum = flags & 1, end = flags & 4;
        for (int i = 0; i < Arms; i++) {
            double y = i == 0 || i >= 5 ? tailPhaseStep(state + i,
                                                        i == 0   ? Extended
                                                        : i == 5 ? ShortFinish
                                                                 : Taper,
                                                        position, event, frame, 1. / hz, 3072, momentum, end)
                                        : finishTrial(state + i, finish + i, position, event, frame, 1. / hz,
                                                      3072, momentum, end, limits[i - 1]);
            printf("%u %d%c", q16(y), state[i].count != 0 || finish[i].left != 0, i == Arms - 1 ? '\n' : ' ');
        }
    }
    return feof(stdin) && key > 0 && !ferror(stdin) && !fflush(stdout) ? 0 : 2;
}
