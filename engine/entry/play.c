#include "sweep.h"
#include "Events.h"
#include <assert.h>

// Compile separately against each owner's actual headers. The driver passes
// the same ordered packets twice. EventHost never sees upcoming positions.
void PLAY(const Input *input, int count, int phase, int dates, int *out) {
    EventHost h;
    eventInit(&h, true);
    int received = 0;
    for (int tick = 0; tick < dates; ++tick) {
        while (received < count && (input[received].delivery - phase) * 120LL <= tick * 1000000LL) {
            Input e = input[received++];
            RelayPacket p = {e.source * .000001, e.q / 65536., e.flags & 1, e.flags & 4};
            incoming(&h, received, p, (e.delivery - phase) * 120LL / 120000000.);
        }
        if (!received) continue;
        eventSample(&h, tick, false);
        bool pending;
        int q = (int)eventPose(&h, tick, &pending);
        out[tick] = q;
        assert(h.accepted == (unsigned)received && q >= 0 && q < Span);
        if (!(input[received - 1].flags & 1)) assert(q == input[received - 1].q && !pending);
        if (tick == dates - 1) assert(!pending && q == input[count - 1].q && received == count);
    }
}
