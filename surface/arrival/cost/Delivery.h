#pragma once
#import <Events.h>

// The replay has two clocks. The media timeline controls what the local
// renderer samples. Only observed host timestamps can earn lead time.
typedef struct {
    unsigned due, stamp, q, flags;
} Contact;
static const Contact script[] = {
#include <events.inc>
};
enum { ContactCount = sizeof(script) / sizeof(script[0]) };
typedef struct {
    double arrive, returned;
    unsigned action, tick;
} Receipt;
static Receipt logbook[ContactCount];
static EventHost handler;
static unsigned delivered;
static double epoch;

static void changeLayer(bool cancel) {
    assert(cached);
    if (handler.state.autonomous)
        assert(relayAnimate(moving, &handler.curve, H, scale, epoch + handler.target));
    else
        relayPlace(moving, handler.curve.y[0], scale, cancel);
    [CATransaction flush];
}

static void deliverThrough(unsigned tick, int timer, uint64_t zero, double rate) {
    while (delivered < ContactCount && (uint64_t)script[delivered].due * RelayHz <= tick * 1000000ull)
        @autoreleasepool {
            const Contact *u = &script[delivered];
            Receipt *record = logbook + delivered;
            if (!validation) recordedTime(timer, zero + (uint64_t)llround(rate * u->due / 1000000.));
            record->arrive = CACurrentMediaTime();
            bool cancel = handler.state.autonomous;
            RelayPacket p = {u->stamp * 1.e-6, u->q / 65536., u->flags & 1, u->flags & 4};
            if (incoming(&handler, ++delivered, p, u->due * 120. / 120000000.)) {
                if (cached) changeLayer(cancel);
                record->action = handler.state.autonomous ? 2 : 1;
                if (record->action == 2) record->tick = (unsigned)handler.state.tick;
            }
            record->returned = CACurrentMediaTime();
        }
}

static void sampleInput(Input *u, unsigned q) {
    assert(!u->blocked && delivered && u->ident == delivered);
    const Contact *last = script + delivered - 1;
    assert(last->stamp * 1.e-6 == u->packet.event && last->q / 65536. == u->packet.target &&
           (bool)(last->flags & 1) == u->packet.momentum && (bool)(last->flags & 4) == u->packet.ended);
    bool cancel = handler.state.autonomous, pendingNow;
    if (eventSample(&handler, u->tick, false)) {
        if (cached) changeLayer(cancel);
        u->keys = handler.state.autonomous ? 2 : 1;
    }
    u->accepted = handler.accepted;
    assert(u->accepted == delivered && eventPose(&handler, u->tick, &pendingNow) == q);
    // With this fixed continuous trace no curve is replaced before it starts.
    unsigned action = !u->packet.momentum ? 1 : u->keys;
    if (logbook[delivered - 1].tick == u->tick) action = 2;
    assert(action == u->expected);
}

static void printReceipts(void) {
    puts("EVENTS");
    puts("id,due_us,arrive,returned,action,planned_tick");
    for (unsigned i = 0; i < delivered; ++i) {
        const Receipt *r = logbook + i;
        printf("%u,%u,%.9f,%.9f,%u,%u\n", i + 1, script[i].due, r->arrive, r->returned, r->action, r->tick);
    }
}
