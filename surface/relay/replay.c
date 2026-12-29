// This runner receives one eligible sample at a time. Its only clock is
// the nominal compositor tick. There are no display calls in this file.
#include "Relay.h"
#include <assert.h>
#include <stdio.h>

enum { Span = 3072 };
typedef struct {
    RelayState state;
    RelayCurve active;
    unsigned accepted;
} Host;

static unsigned fixed(double y) {
    uint32_t q = glideUniform(glideWrap(y, Span), Span);
    return (q << 16) | (q >> 16);
}

int main(void) {
    Host hosts[2] = {0};
    TailState reference = {0};
    unsigned prior = 0, run = 0, seq, tick, ident, event, q, flags, pause;
    while (scanf("%u%u%u%u%u%u%u", &seq, &tick, &ident, &event, &q, &flags, &pause) == 7) {
        if (run != seq) {
            hosts[0] = hosts[1] = (Host){0};
            reference = (TailState){0};
            prior = 0;
            run = seq;
        }
        assert(q < Span * 65536 && ident > 0 && flags < 16 && pause <= 1);
        RelayPacket p = {event * 1.e-6, q / 65536., flags & 1, flags & 4};
        if (prior != ident || reference.count) {
            tailPhaseStep(&reference, Taper, p.target, p.event, tick / 120., 1. / 120., Span, p.momentum,
                          p.ended);
            prior = ident;
        }
        printf("%u %u", fixed(reference.y), reference.count);
        for (unsigned i = 0; i < 2; i++) {
            Host *h = hosts + i;
            bool call = !pause && (h->accepted != ident || relayNeedsTick(&h->state));
            if (call) {
                assert(relaySample(&h->state, &h->active, p, tick, Span, i));
                h->accepted = ident;
            }
            assert(h->active.count > 0);
            unsigned k = relayIndex(&h->active, (int64_t)tick - h->state.tick);
            unsigned next = h->state.autonomous ? k + 1 < h->active.count : relayNeedsTick(&h->state);
            printf(" %u %u %u %u %u", fixed(h->active.y[k]), next, call ? h->active.count : 0, h->accepted, k);
        }
        puts("");
    }
    return feof(stdin) && !ferror(stdin) && !fflush(stdout) ? 0 : 2;
}
