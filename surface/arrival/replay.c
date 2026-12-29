#include "Events.h"
#include <assert.h>
#include <stdio.h>

// A delivery is an actual owner invocation. Blocked samples still
// inspect the local pose but cannot call either owner's filter.
int main(void) {
    EventHost hosts[2] = {0};
    unsigned prior = 0, seq, event, id, stamp, q, f;
    long long t;
    while (scanf("%u%u%lld%u%u%u%u", &seq, &event, &t, &id, &stamp, &q, &f) == 7) {
        assert(seq > 0 && t >= 0 && event <= 1);
        if (prior != seq) {
            prior = seq;
            for (int n = 0; n < 2; n++)
                eventInit(hosts + n, n);
        }
        if (event) {
            assert(id && q < 3072 * 65536 && f < 16);
            RelayPacket p = {stamp * .000001, q / 65536., f & 1, f & 4};
            for (int n = 0; n < 2; n++)
                incoming(hosts + n, id, p, t / 120000000.);
        } else {
            for (int n = 0; n < 2; n++) {
                EventHost *h = hosts + n;
                bool pending;
                bool call = eventSample(h, t, id);
                assert(h->curve.count && h->packet && h->accepted);
                unsigned pos = eventPose(h, t, &pending);
                printf("%u %u %u %u %u %u %u %u %u %u%c", pos, pending, call, h->packet, h->accepted,
                       h->mutations, h->callbacks, h->installs, h->early, h->state.autonomous, n ? '\n' : ' ');
            }
        }
    }
    return !feof(stdin) || ferror(stdin) || fflush(stdout) ? 2 : 0;
}
