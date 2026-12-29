#import "Client.h"
#include "DMWindow.h"
#include <pthread.h>

enum { Destinations = 3 };
static char method;
static id<MTLTexture> dest[Destinations];
static MTLRenderPassDescriptor *desc[Destinations];
typedef struct {
    double until;
    unsigned last;
} Ready;
typedef struct {
    unsigned tick, packet, source, dest, slot, busy;
    double enter, retire, until;
} Write;
static Ready held[Destinations];
static Write jobs[Capacity];
static unsigned order[Capacity], calls, contactFrames, cutoffs;
static double observer[Capacity];
static unsigned observed[Capacity];
static int observerTimer;
static DMWindow window;

static void *listenDates(void *arg) {
    (void)arg;
    assert(!pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0));
    for (unsigned j = 0; j < calls; j++) {
        Instruction x = ops[order[j]];
        double d = zero + x.stamp / 120. + x.delayNS * 1e-9;
        recordedTime(observerTimer, (uint64_t)llround(rate * d));
        observer[j] = CACurrentMediaTime();
    }
    return NULL;
}

static void sendWrite(unsigned tick, unsigned packet, uint32_t q, unsigned source) {
    assert(frames < Capacity);
    double clock = CACurrentMediaTime(), due = zero + tick / 120.;
    unsigned ix = frames++;
    Tick *r = rows + ix;
    *r = (Tick){.q = q};
    Write *j = jobs + ix;
    *j = (Write){
        .tick = tick, .packet = packet, .source = source, .slot = N, .dest = Destinations, .enter = clock};
    unsigned k = N;
    for (unsigned h = 0; h < N; h++) {
        if (pending[h]) {
            MTLCommandBufferStatus s = composing[h].status;
            assert(s != MTLCommandBufferStatusError);
            if (s == MTLCommandBufferStatusCompleted) {
                // No completion waits during replay. Ordered GPU status is final.
                pending[h]->caStart = composing[h].GPUStartTime;
                pending[h]->caEnd = composing[h].GPUEndTime;
                assert(pending[h]->caStart > 0 && pending[h]->caEnd > pending[h]->caStart);
                pending[h] = NULL;
                composing[h] = nil;
            }
        }
        if (pending[h])
            j->busy++;
        else if (k == N)
            k = h;
    }
    unsigned pos = Destinations;
    double decision = CACurrentMediaTime();
    j->retire = decision;
    if (!validation && (k == N || decision >= due + 1. / 120)) return;
    for (unsigned i = 0; i < Destinations; i++) {
        unsigned v = (ix + i) % Destinations, last = held[v].last;
        if (validation || !last || (held[v].until <= decision && rows[last - 1].caEnd > 0)) {
            pos = v;
            break;
        }
    }
    if (pos == Destinations) return;
    assert(k < N && !pending[k] && !composing[k]);
    j->slot = k;
    j->dest = pos;
    j->until = due + 1. / 120;
    stageTexture = dest[pos];
    pass = desc[pos];
    viewportFrame(r, k, NULL);
    assert(target == dest[pos] && pending[k] == r);
    // Only the latest packet for a future date will be handed off. Retire
    // any stale prepublication for that date once its GPU write completes.
    if (!validation && r->returned < due)
        for (unsigned i = 0; i < Destinations; i++) {
            if (!held[i].last) continue;
            Write *old = &jobs[held[i].last - 1];
            if (old->tick == tick && old->packet < packet) held[i].until = old->until = r->returned;
        }
    held[pos] = (Ready){j->until, ix + 1};
    if (validation) {
        finishSlot(k, NULL);
        checkFrame(ix, k);
    }
}

static void flushWindow(void) {
    if (!window.pending.packet) return;
    double due = window.pending.cutoff;
    if (!validation) pace(zero + due);
    double now = validation ? due : CACurrentMediaTime() - zero;
    DMPendingContact active;
    // Rounding the absolute Mach timer to a tick may wake up within one
    // tick of the cutoff. Keep packet selection on the stamped timeline.
    assert(now >= due - 0.0000002);
    assert(dmTakeContact(&window, fmax(now, due), &active));
    cutoffs++;
    sendWrite(active.tick, active.packet, active.q, 1);
}

static void receivePacket(Instruction x) {
    double arrival = x.stamp / 120000000.;
    // Replay dispatches the earlier of a packet and the pending one-shot.
    // No payload from x is used until that delivery.
    if (window.pending.packet && window.pending.cutoff <= arrival) flushWindow();
    deliver(x);
    if ((x.flags & 1) || method == 'A' || method == 'B') return;
    assert(owner.accepted == x.index && !owner.state.autonomous);
    bool future;
    unsigned q = eventPose(&owner, owner.state.tick, &future);
    assert(dmQueueContact(&window, arrival, x.index, q));
    if (method == 'E') {
        DMPendingContact e = window.pending;
        window.pending = (DMPendingContact){0};
        sendWrite(e.tick, e.packet, e.q, 2);
    } else if (window.pending.cutoff <= arrival ||
               (!validation && CACurrentMediaTime() - zero >= window.pending.cutoff)) {
        flushWindow();
    }
}

static void requestDate(Instruction x, unsigned n) {
    assert(n < calls && x.index == n + 1);
    if (window.pending.packet) flushWindow();
    bool contact = !owner.latest.momentum;
    double when = zero + x.stamp / 120.;
    if (method == 'A') {
        pace(when + x.delayNS * 1e-9);
        observer[n] = CACurrentMediaTime();
    } else if (!contact || method == 'B') {
        pace(when);
    }
    eventSample(&owner, x.stamp, false);
    bool active;
    unsigned q = eventPose(&owner, x.stamp, &active);
    assert(q == x.q && owner.accepted == x.event);
    observed[n] = q;
    contactFrames += contact;
    if (!contact || method == 'A' || method == 'B') sendWrite(x.stamp, owner.accepted, q, 0);
}

static int runLane(unsigned phase) {
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    rate = 1.e9 * tb.denom / tb.numer;
    timer = kqueue();
    observerTimer = kqueue();
    assert(timer >= 0 && observerTimer >= 0);
    cached = YES;
    eventInit(&owner, true);
    assert(dmInitWindow(&window, 0, 1. / 120., .001));
    for (unsigned i = 0; i < operations; i++)
        if (!ops[i].op && ops[i].index) order[calls++] = i;
    assert(calls == 1215);
    double startCPU = cpu(), startClock = CACurrentMediaTime();
    @autoreleasepool {
        setupViewport();
        dest[0] = stageTexture;
        desc[0] = pass;
        for (unsigned i = 1; i < Destinations; i++) {
            MTLTextureDescriptor *d =
                [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:dest[0].pixelFormat
                                                                   width:W
                                                                  height:H
                                                               mipmapped:NO];
            d.usage = dest[0].usage;
            d.storageMode = dest[0].storageMode;
            dest[i] = [device newTextureWithDescriptor:d];
            desc[i] = fullPass(dest[i]);
            assert(dest[i] && desc[i]);
        }
    }
    double setup = cpu() - startCPU, wall = CACurrentMediaTime() - startClock;
    if (validation) {
        cached = image[0] != NULL;
        originalRows();
        cached = YES;
        puts("i,q16,sha256,max_error,different,numerator,denominator");
    }
    for (unsigned i = 0; i < 18; i++)
        @autoreleasepool {
            pass = desc[i % Destinations];
            stageTexture = dest[i % Destinations];
            Tick warm = {.q = (i & 1) << 15};
            viewportFrame(&warm, i % N, NULL);
            finishSlot(i % N, NULL);
        }
    pace(CACurrentMediaTime() + .15);
    zero = (ceil(CACurrentMediaTime() * 120) + 3. + phase / 8.) / 120.;
    struct rusage_info_v6 before = account();
    double cost = cpu(), start = CACurrentMediaTime();
    pthread_t listener;
    BOOL separate = !validation && method != 'A';
    if (separate) assert(!pthread_create(&listener, NULL, listenDates, NULL));
    unsigned n = 0;
    for (unsigned i = 0; i < operations; i++)
        @autoreleasepool {
            Instruction x = ops[i];
            if (x.op)
                receivePacket(x);
            else if (x.index)
                requestDate(x, n++);
        }
    assert(n == calls && contacts == 1129 && contactFrames == 556 && !window.pending.packet);
    // Only final teardown and independent image validation may wait.
    finishSlot(0, NULL);
    finishSlot(1, NULL);
    double drain = CACurrentMediaTime();
    if (separate) assert(!pthread_join(listener, NULL));
    assert(!close(observerTimer));
    if (validation) {
        free(output);
        free(reference);
        return close(timer);
    }
    pace(zero + 1742. / 120);
    double end = CACurrentMediaTime(), used = cpu() - cost;
    struct rusage_info_v6 after = account();
    MemoryUsage mem = memoryUsage();
    NSInteger thermal = NSProcessInfo.processInfo.thermalState;
    char hex[65];
    readTarget(hex);
    printf("{\"arm\":\"%c\",\"phase\":%u,\"attempts\":%u,\"zero\":%.9f,\"start\":%.9f,\"drain\":%.9f,"
           "\"end\":%.9f,\"cpu_ms\":%.6f,\"instructions\":%llu,\"process_nj\":%llu,\"peak\":%llu,"
           "\"footprint\":%llu,\"thermal\":%ld,\"setup_ms\":%.6f,\"setup_cpu_ms\":%.6f,"
           "\"paint_ms\":%.6f,\"cutoffs\":%u,\"final\":\"%s\"}\n",
           method, phase, frames, zero, start, drain, end, 1000. * used,
           after.ri_instructions - before.ri_instructions, after.ri_energy_nj - before.ri_energy_nj,
           after.ri_lifetime_max_phys_footprint, mem.footprint, (long)thermal, wall * 1000, setup * 1000,
           totalPaint * 1000, cutoffs, hex);
    puts("tick,packet,q,source,entry,decision,busy,slot,dest,until,submitted,gpuStart,gpuEnd");
    for (unsigned i = 0; i < frames; i++) {
        Write j = jobs[i];
        Tick r = rows[i];
        printf("%u,%u,%u,%u,%.9f,%.9f,%u,%u,%u,%.9f,%.9f,%.9f,%.9f\n", j.tick, j.packet, r.q, j.source, j.enter,
               j.retire, j.busy, j.slot, j.dest, j.until, r.returned, r.caStart, r.caEnd);
    }
    puts("CALLBACKS\ntick,packet,q,entry");
    for (unsigned i = 0; i < calls; i++) {
        Instruction x = ops[order[i]];
        printf("%u,%u,%u,%.9f\n", x.stamp, x.event, observed[i], observer[i]);
    }
    puts("EVENTS\nid,begin,end");
    for (unsigned i = 0; i < contacts; i++)
        printf("%u,%.9f,%.9f\n", receipts[i].id, receipts[i].at, receipts[i].done);
    assert(!close(timer));
    return fflush(stdout) || thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}

int main(int argc, const char **argv) {
    if (argc != 4 || strlen(argv[1]) != 1 || !strchr("ABEW", argv[1][0]) || strlen(argv[2]) != 1 ||
        !strchr("01234567", argv[2][0]) || (strcmp(argv[3], "audit") && strcmp(argv[3], "run")) ||
        !chooseShape("6"))
        return 2;
    method = argv[1][0];
    arm = 'P';
    validation = !strcmp(argv[3], "audit");
    loadTape();
    @autoreleasepool {
        return runLane(argv[2][0] - '0');
    }
}
