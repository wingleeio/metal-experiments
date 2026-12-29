// Evaluate the exact clock supplied for each archived opportunity.
#include "Glide.h"
#include <assert.h>
#include <stdio.h>

static unsigned q16(double y) {
    uint32_t value = glideUniform(y, 3072);
    return (value << 16) | (value >> 16);
}

int main(void) {
    TailFilter kinds[] = {Extended, Taper, DMBounded, DMHalfPixel};
    enum { Arms = sizeof(kinds) / sizeof(kinds[0]) };
    unsigned key = 0, batch, flags, hz;
    double event, frame, position;
    TailState state[Arms] = {0};
    while (scanf("%u %u %lf %lf %lf %u", &batch, &hz, &event, &frame, &position, &flags) == 6) {
        if (key != batch) {
            assert(batch == key + 1);
            for (unsigned i = 0; i < Arms; i++)
                state[i] = (TailState){0};
            key = batch;
        }
        assert(hz == 120 && position >= 0 && position < 3072 && flags < 16 && key > 0);
        for (unsigned i = 0; i < Arms; i++) {
            double y =
                tailPhaseStep(state + i, kinds[i], position, event, frame, 1. / hz, 3072, flags & 1, flags & 4);
            printf("%u %d%c", q16(y), state[i].count != 0, i == Arms - 1 ? '\n' : ' ');
        }
    }
    return feof(stdin) && key > 0 && !ferror(stdin) && !fflush(stdout) ? 0 : 2;
}
