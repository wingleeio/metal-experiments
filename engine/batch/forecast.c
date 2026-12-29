// Offline prefix audit. No access to upcoming requests when forming a preview.
#include "DMPreview.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    EventHost host;
    eventInit(&host, true);
    unsigned op, t, n, event, q, flags, ns, hold;
    while (scanf("%u%u%u%u%u%u%u%u", &op, &t, &n, &event, &q, &flags, &ns, &hold) == 8) {
        if (op) {
            RelayPacket p = {event * .000001, q / 65536., flags & 1, flags & 4};
            incoming(&host, n, p, t / 120000000.);
            continue;
        }
        eventSample(&host, t, false);
        bool pending;
        assert(eventPose(&host, t, &pending) == q && host.accepted == event);
        EventHost copy;
        memcpy(&copy, &host, sizeof(host));
        DMPreview a = dmPreview(&host, t, 1), b = dmPreview(&host, t, 2);
        assert(!memcmp(&copy, &host, sizeof(host)) && !a.q[1] && a.q[0] == b.q[0]);
        assert(!b.q[1] || b.q[0]);
        for (unsigned lane = 1; lane <= 2; lane++) {
            unsigned y = b.q[lane - 1];
            assert(dmPreviewLane(b, t + lane, event, y) == (y ? lane : 0));
            assert(!dmPreviewLane(b, t + lane, event + 1, y));
            assert(!dmPreviewLane(b, t + lane, event, y + 1));
            assert(!dmPreviewLane(b, t + lane + 2, event, y));
        }
        printf("%u %u %u\n", t, b.q[0], b.q[1]);
    }
    return !feof(stdin) || ferror(stdin) || fflush(stdout);
}
