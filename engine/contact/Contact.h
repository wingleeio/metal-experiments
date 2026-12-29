#pragma once
// One synchronous owner of the event stream and the single bank. The
// consumer observes a publication immediately. No mutable pointer crosses a
// queue. In a real asynchronous consumer keep the ring's reader lease.
static unsigned contactPublication;
static uint32_t contactPublicationQ;

static void publishContact(Receipt *r, bool momentum, double nominal) {
    contactPublication = 0;
    if (momentum || r->action != 1 || (arm != 'I' && arm != 'L')) return;
    if (!validation && r->at < lease) return;
    double phase = (validation ? nominal : r->at - zero) * RelayHz;
    if (arm == 'L' && phase - floor(phase) < .5) return;
    if (!([patches available] & 1)) return;
    bool pending;
    Tick frame = {.q = eventPose(&owner, owner.state.tick, &pending)};
    Ticket patch = {0};
    patchFrame(&frame, 0, &patch);
    assert(patch.backing == 1 && target);
    contactPublicationQ = r->q = frame.q;
    r->stores = patch.stores;
    r->exposed = patch.exposed;
    r->crossed = patch.crossed;
    r->ready = frame.returned;
    contactPublication = r->id;
}

static void currentFrame(Tick *r, unsigned slot, Ticket *t) {
    if (contactPublication && contactPublication == t->accepted && r->q == contactPublicationQ) {
        assert(arm == 'I' || arm == 'L');
        r->arrive = CACurrentMediaTime();
        t->backing = 1;
        t->publication = contactPublication;
        assert(target);
        r->returned = CACurrentMediaTime();
    } else {
        contactPublication = 0;
        viewportFrame(r, slot, t);
    }
}
