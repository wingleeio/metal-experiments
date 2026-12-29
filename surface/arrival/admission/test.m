// The local output texture is the end of this measurement.
#define main priorSampleWork
#import "bench.m"
#undef main
#import "Events.h"
#include "Admission.h"

// All allocations for tracing happen before measurement.
typedef struct {
    unsigned op, stamp, index, event, q, flags;
    unsigned delayNS, release; // test-only entry delay and lease expiry relative to date, ns
} Instruction;

typedef struct {
    unsigned tick, source, accepted, owner, install, early, waited, active;
    unsigned reserve, freeMask, retiring, inflight, slot;
    int code;
    double date, enter, decision, sent, lease;
} Ticket;

typedef struct {
    unsigned id, action, target;
    double at, done;
} Receipt;

static Instruction ops[Capacity];
static Ticket traces[Capacity];
static Receipt receipts[Capacity];
static unsigned operations, frames, contacts, cursor;
static EventHost owner;
static double epoch, rate, zero, lease;
static CompletionHistory history;
static int timer;
static char arm;
static bool protect;

static void loadTape(void) {
    Instruction x;
    while (scanf("%u%u%u%u%u%u%u%u", &x.op, &x.stamp, &x.index, &x.event, &x.q, &x.flags, &x.delayNS,
                 &x.release) == 8) {
        assert(operations < Capacity && x.op <= 1 && x.flags < 16 && x.q < PERIOD * 65536);
        if (!x.op) assert(x.stamp < 100000 && x.delayNS <= 1000000000u && x.release <= 1000000000u);
        ops[operations++] = x;
    }
    assert(operations > 0 && feof(stdin) && !ferror(stdin));
}

static void pace(double t) {
    if (!validation) recordedTime(timer, (uint64_t)llround(t * rate));
}

static void install(bool cancel) {
    if (owner.state.autonomous) {
        assert(relayAnimate(moving, &owner.curve, H, scale, epoch + owner.target));
    } else {
        relayPlace(moving, owner.curve.y[0], scale, cancel);
    }
    [CATransaction flush];
}

static void deliver(Instruction x) {
    assert(x.index == contacts + 1);
    double t = x.stamp / 120000000.;
    pace(zero + t);
    Receipt *r = receipts + contacts++;
    r->id = x.index;
    r->at = CACurrentMediaTime();
    bool cancel = owner.state.autonomous;
    RelayPacket p = {x.event * .000001, x.q / 65536., x.flags & 1, x.flags & 4};
    if (incoming(&owner, x.index, p, t)) {
        install(cancel);
        r->action = owner.state.autonomous ? 2 : 1;
        if (r->action == 2) r->target = (unsigned)owner.state.tick;
    }
    r->done = CACurrentMediaTime();
}

// Retire only command buffers whose status already says completed.
// The wait path is reserved for controls, readback and the final drain.
static bool tryRetire(unsigned slot, Ticket *t) {
    Tick *prior = pending[slot];
    if (!prior) return true;
    id<MTLCommandBuffer> c = composing[slot];
    assert(c && !drawing[slot] && c.commandQueue == caQueue);
    MTLCommandBufferStatus state = c.status;
    assert(state != MTLCommandBufferStatusError);
    if (state != MTLCommandBufferStatusCompleted) return false;
    prior->caStart = c.GPUStartTime;
    prior->caEnd = c.GPUEndTime;
    assert(prior->caStart > 0. && prior->caEnd > prior->caStart);
    unsigned old = (unsigned)(prior - rows);
    assert(old < frames);
    priceCompletion(&history, prior->caEnd - traces[old].enter);
    t->retiring |= 1u << slot;
    composing[slot] = nil;
    pending[slot] = NULL;
    return true;
}

static bool issue(Instruction x, unsigned requested) {
    double when = (double)x.stamp / RelayHz;
    double due = zero + when, deadline = due + 1. / RelayHz;
    pace(due + x.delayNS * 1.e-9);
    assert(frames < Capacity);
    Ticket *t = traces + frames;
    Tick *r = rows + frames++;
    *t = (Ticket){.tick = x.stamp, .source = requested, .date = due, .slot = N, .enter = CACurrentMediaTime()};
    bool cancel = owner.state.autonomous;
    if (eventSample(&owner, x.stamp, false)) {
        install(cancel);
        t->owner = 1;
    }
    t->install = owner.installs;
    t->early = owner.early;
    t->accepted = owner.accepted;
    bool active;
    r->q = eventPose(&owner, x.stamp, &active);
    t->active = active;
    assert(r->q == x.q && owner.accepted == x.event);
    if (x.release) lease = due + x.release * 1.e-9;
    t->lease = lease;
    unsigned slot = cursor;
    if (protect) {
        for (unsigned k = 0; k < N; k++)
            if (tryRetire(k, t)) t->freeMask |= 1u << k;
        t->reserve = arm == 'A' ? reserveMicros(&history) : 0;
        t->decision = CACurrentMediaTime();
        if (t->decision < lease) t->freeMask = 0;
        t->code = admit(t->decision, deadline, t->reserve, t->freeMask);
        if (t->code != Accepted) return false;
        if (!(t->freeMask & (1u << slot))) slot ^= 1;
        assert(!pending[slot] && t->freeMask & (1u << slot));
    } else {
        if (t->enter < lease) {
            t->waited = 1;
            pace(lease);
        }
        finishSlot(slot, r);
        t->decision = CACurrentMediaTime();
        if (r->waited) t->waited |= 2;
    }
    assert(!pending[slot]);
    t->slot = slot;
    cursor = slot ^ 1;
    // submitFrame sees an empty slot. It cannot enter the prior wait path.
    Input noUpdate = {.blocked = 1};
    submitFrame(r, slot, epoch + when, &noUpdate);
    assert(!protect || !r->waited);
    t->sent = r->returned;
    t->inflight = !!pending[0] + !!pending[1];
    assert(t->inflight <= N);
    if (validation) {
        finishSlot(slot, NULL);
        checkFrame(frames - 1, slot);
    }
    return true;
}

static void printLog(void) {
    puts("i,tick,request,accepted,q16,owner,install,early,active,slot,waited,reserve,retired,free,inflight,"
         "code,due,entry,decision,submit,returned,start,end,lease");
    for (unsigned i = 0; i < frames; i++) {
        Ticket t = traces[i];
        Tick r = rows[i];
        printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f\n", i,
               t.tick, t.source, t.accepted, r.q, t.owner, t.install, t.early, t.active, t.slot, t.waited,
               t.reserve, t.retiring, t.freeMask, t.inflight, t.code, t.date, t.enter, t.decision, r.arrive,
               t.sent, r.caStart, r.caEnd, t.lease);
    }
    puts("EVENTS");
    puts("id,action,target,begin,end");
    for (unsigned i = 0; i < contacts; i++) {
        Receipt e = receipts[i];
        printf("%u,%u,%u,%.9f,%.9f\n", e.id, e.action, e.target, e.at, e.done);
    }
}

static int trial(unsigned phase) {
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    rate = 1.e9 * tb.denom / tb.numer;
    timer = kqueue();
    assert(timer >= 0);
    cached = YES;
    eventInit(&owner, true);
    prepareSource();
    @autoreleasepool {
        prepareCompositor();
    }
    epoch = CACurrentMediaTime() + 3600.;
    if (validation) {
        originalRows();
        puts("i,q16,sha256,max_error,different,numerator,denominator");
    }
    for (unsigned i = 0; i < 16; i++)
        @autoreleasepool {
            Tick initial = {0};
            submitFrame(&initial, i % N, epoch - 1. + i / 120., NULL);
            finishSlot(i % N, NULL);
        }
    pace(CACurrentMediaTime() + .15);
    zero = (ceil(CACurrentMediaTime() * 120) + 3. + phase / 8.) / 120.;
    pace(zero + ops[0].stamp / 120000000.);
    struct rusage_info_v6 before = account();
    double cost = cpu(), start = CACurrentMediaTime();
    unsigned dirty = 0, requests = 0;
    for (unsigned i = 0; i < operations; i++) {
        Instruction x = ops[i];
        if (x.op) {
            @autoreleasepool {
                deliver(x);
            }
            continue;
        }
        if (!x.index && !dirty) continue;
        if (x.index) {
            assert(++requests == x.index);
            dirty = x.index;
        }
        @autoreleasepool {
            if (issue(x, x.index)) dirty = 0;
        }
    }
    finishSlot(0, NULL);
    finishSlot(1, NULL);
    double drain = CACurrentMediaTime();
    pace(zero + (1737. + 5.) / 120.);
    double end = CACurrentMediaTime(), used = cpu() - cost;
    struct rusage_info_v6 after = account();
    MemoryUsage mem = memoryUsage();
    NSInteger thermal = NSProcessInfo.processInfo.thermalState;
    char hex[65];
    readTarget(hex);
    assert(!close(timer) && frames && contacts == 1129 && requests == 1215 && (!protect || !validation));
    if (!validation) {
        printf("{\"arm\":\"%c\",\"phase\":%u,\"incomplete\":%u,\"requests\":%u,\"attempts\":%u,\"zero\":%.9f,"
               "\"start\":%.9f,\"drain\":%.9f,\"end\":%.9f,\"cpu_ms\":%.6f,\"instructions\":%llu,\"process_"
               "nj\":%llu,\"peak\":%llu,\"footprint\":%llu,\"thermal\":%ld,\"mutations\":%u,\"early\":%u,"
               "\"installs\":%u,\"callbacks\":%u,\"final\":\"%s\"}\n",
               arm, phase, dirty, requests, frames, zero, start, drain, end, 1000. * used,
               after.ri_instructions - before.ri_instructions, after.ri_energy_nj - before.ri_energy_nj,
               after.ri_lifetime_max_phys_footprint, mem.footprint, (long)thermal, owner.mutations, owner.early,
               owner.installs, owner.callbacks, hex);
        printLog();
    }
    ca.layer = nil;
    CFRelease(image[0]);
    free(output);
    free(reference);
    return fflush(stdout) || thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}

int main(int argc, const char **argv) {
    if (argc != 4 || strlen(argv[1]) != 1 || !strchr("RGNA", argv[1][0]) || strlen(argv[2]) != 1 ||
        !strchr("01234567", argv[2][0]) || (strcmp(argv[3], "audit") && strcmp(argv[3], "run")) ||
        !chooseShape("6"))
        return 2;
    arm = argv[1][0];
    protect = arm == 'N' || arm == 'A';
    validation = !strcmp(argv[3], "audit");
#ifdef ORIGINAL_OWNER
    assert(arm == 'R');
#else
    assert(arm != 'R');
#endif
    loadTape();
    @autoreleasepool {
        return trial(argv[2][0] - '0');
    }
}
