#pragma once
#include "Events.h"

// The owner must be current through tick. Only extrapolate TIME on
// already accepted motion. The preview cannot mutate the actual owner.
// Keep one of these per immutable page and drop it on any generation change.
typedef struct {
    int64_t tick;
    unsigned packet;
    unsigned q[2]; // a valid entry is always fractional, zero means unused
} DMPreview;

static inline DMPreview dmPreview(const EventHost *owner, int64_t tick, unsigned depth) {
    DMPreview out = {0};
    if (!owner || tick < 0 || tick >= (INT64_C(1) << 46) - 2 || !depth || depth > 2 ||
        owner->packet != owner->accepted || !owner->accepted || !owner->latest.momentum)
        return out;
    bool pending = false;
    unsigned q = eventPose(owner, tick, &pending);
    if (!pending || !(q & 65535u)) return out;
    EventHost copy = *owner;
    out.tick = tick;
    out.packet = copy.accepted;
    for (unsigned i = 0; i < depth && pending; i++) {
        eventSample(&copy, tick + i + 1, false);
        q = eventPose(&copy, tick + i + 1, &pending);
        if (!(q & 65535u)) break;
        out.q[i] = q;
    }
    return out;
}

// Check a completed result against the newly sampled state, including
// any intervening contact. The returned lane is one-based.
static inline unsigned dmPreviewLane(DMPreview p, int64_t tick, unsigned packet, unsigned q) {
    if (!packet || packet != p.packet || tick <= p.tick || p.tick < 0 || tick - p.tick > 2 || !(q & 65535u))
        return 0;
    unsigned lane = (unsigned)(tick - p.tick);
    return p.q[lane - 1] == q ? lane : 0;
}
