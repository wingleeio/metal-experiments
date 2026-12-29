// Reuse the measured Dream entry point, texture and queue setup, and F submission.
// This executable has no drawable acquisition or display link.
#define main tileTestMain
#include "main.m"
#undef main
#include <pthread/qos.h>
#include <sys/event.h>
#include <errno.h>

// A one-shot timer per recorded due time, in this test process only. A
// display link owns production scheduling. Never busy-wait for a deadline.
static void recordedTime(int queue, uint64_t when) {
    if (mach_absolute_time() >= when) return;
    struct kevent change, fired;
    EV_SET(&change, 1, EVFILT_TIMER, EV_ADD | EV_ONESHOT, NOTE_ABSOLUTE | NOTE_MACHTIME | NOTE_CRITICAL,
           (intptr_t)when, NULL);
    struct timespec limit = {5, 0};
    int countReady;
    do {
        countReady = kevent(queue, &change, 1, &fired, 1, &limit);
    } while (countReady < 0 && errno == EINTR);
    assert(countReady == 1 && fired.ident == 1 && !(fired.flags & EV_ERROR));
}

id<MTL4CounterHeap> frameHeap;
NSUInteger frameIndex;
static id<MTLSharedEvent> done;
static uint64_t serial, slotValue[Inflight], observed[MaxCount];
static id<MTLTexture> output[Inflight];
static dispatch_semaphore_t freeSlot[Inflight];
static Sample warm[16], *pending[Inflight];
static double request[MaxCount];

static void submitSlot(MetalFour *b, Sample *t) {
    unsigned k = t->slot;
    pending[k] = t;
    if (!done) {
        submit(b, output[k], t);
        return;
    }
    t->begin = CACurrentMediaTime();
    assert([b encode:output[k] offset:offset(t->q16) scene:0 slot:k]);
    id<MTL4CommandBuffer> cmd[] = {b->buffers[k]};
    t->encoded = CACurrentMediaTime();
    [b->commands commit:cmd count:1];
    slotValue[k] = ++serial;
    [b->commands signalEvent:done value:serial];
    t->returned = CACurrentMediaTime();
}

// All waits are for checking images, warmup, draining the timed harness,
// or preserving offered work after the offline measurement marks a conflict.
static void finish(uint64_t expected) {
    assert(done && expected);
    assert([done waitUntilSignaledValue:expected timeoutMS:5000]);
    assert(done.signaledValue >= expected);
}
static void hashOutput(unsigned k, uint8_t *bytes, char hex[65]) {
    size_t row = width * 4, n = height * row;
    [output[k] getBytes:bytes bytesPerRow:row fromRegion:MTLRegionMake2D(0, 0, width, height) mipmapLevel:0];
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(bytes, (CC_LONG)n, digest);
    for (unsigned i = 0; i < sizeof digest; ++i)
        sprintf(hex + 2 * i, "%02x", digest[i]);
}
static int validate(MetalFour *b) {
    size_t n = (size_t)width * height * 4;
    uint8_t *bytes = malloc(n);
    assert(bytes);
    for (unsigned k = 0; k < Inflight; k++)
        output[k] = texture(b, YES);
    puts("i,q16,bytes,sha256,value,slot");
    for (unsigned i = 0; i < count; i += Inflight)
        @autoreleasepool {
            unsigned batch = MIN(Inflight, count - i);
            for (unsigned k = 0; k < batch; k++) {
                ticks[i + k].slot = k;
                submitSlot(b, ticks + i + k);
            }
            finish(serial);
            assert(done.signaledValue == i + batch);
            for (unsigned k = 0; k < batch; k++) {
                char hex[65];
                hashOutput(k, bytes, hex);
                printf("%u,%u,%zu,%s,%llu,%u\n", i + k, ticks[i + k].q16, n, hex, slotValue[k], k);
            }
        }
    free(bytes);
    return 0;
}

// Separate classic blit after timing. Compare the most recent image from
// each private destination with the pre-verified stream, including warmup.
static void endpoints(id<MTLDevice> device) {
    id<MTLCommandQueue> q = [device newCommandQueue];
    uint8_t *bytes = malloc((size_t)width * height * 4);
    assert(bytes && q);
    for (unsigned k = 0; k < Inflight; k++)
        @autoreleasepool {
            MTLTextureDescriptor *d =
                [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                   width:width
                                                                  height:height
                                                               mipmapped:NO];
            d.storageMode = MTLStorageModeShared;
            id<MTLTexture> copy = [device newTextureWithDescriptor:d];
            id<MTLCommandBuffer> cmd = [q commandBuffer];
            id<MTLBlitCommandEncoder> blit = [cmd blitCommandEncoder];
            assert(copy && cmd && blit && pending[k]);
            [blit copyFromTexture:output[k] toTexture:copy];
            [blit endEncoding];
            [cmd commit];
            [cmd waitUntilCompleted];
            assert(cmd.status == MTLCommandBufferStatusCompleted);
            output[k] = copy;
            char hex[65];
            hashOutput(k, bytes, hex);
            printf("\"end%u\":[%u,\"%s\"],", k, pending[k]->q16, hex);
        }
    free(bytes);
}

static unsigned acquire(unsigned i) {
    if (done) {
        uint64_t value = observed[i] = done.signaledValue;
        for (unsigned k = 0; k < Inflight; k++)
            if (slotValue[k] <= value) return k;
        ticks[i].waited = 1;
        finish(slotValue[0]);
        return 0;
    }
    for (unsigned k = 0; k < Inflight; k++)
        if (!dispatch_semaphore_wait(freeSlot[k], DISPATCH_TIME_NOW)) return k;
    ticks[i].waited = 1;
    take(freeSlot[0]);
    return 0;
}

static int timed(MetalFour *b, bool counters, double initial) {
    id<MTLDevice> device = b->base->device;
    id<MTL4CounterHeap> heap = nil;
    if (counters) {
        MTL4CounterHeapDescriptor *d = [MTL4CounterHeapDescriptor new];
        d.type = MTL4CounterHeapTypeTimestamp;
        d.count = 2 * count;
        NSError *err = nil;
        heap = [device newCounterHeapWithDescriptor:d error:&err];
        if (!heap) fprintf(stderr, "Timestamp setup failed. %s\n", err.localizedDescription.UTF8String);
        assert(heap && heap.count >= 2 * count);
    }
    size_t targetBytes = 0;
    for (unsigned k = 0; k < Inflight; k++) {
        output[k] = texture(b, NO);
        targetBytes += output[k].allocatedSize;
        if (done) continue;
        freeSlot[k] = dispatch_semaphore_create(1);
        b->feedback[k] = ^(id<MTL4CommitFeedback> result) {
            assert(!result.error);
            Sample *t = pending[k];
            t->start = result.GPUStartTime;
            t->end = result.GPUEndTime;
            t->feedback = CACurrentMediaTime();
            dispatch_semaphore_signal(freeSlot[k]);
        };
    }
    double prepared = cpu();
    for (unsigned i = 0; i < 16; ++i)
        @autoreleasepool {
            unsigned k = i % Inflight;
            if (!done) take(freeSlot[k]);
            warm[i] = (Sample){.slot = k, .q16 = ticks[i % count].q16};
            submitSlot(b, warm + i);
            if (done)
                finish(serial);
            else {
                take(freeSlot[k]);
                assert(warm[i].end > warm[i].start && warm[i].start > 0);
                dispatch_semaphore_signal(freeSlot[k]);
            }
        }
    frameHeap = heap;
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    double scale = 1.e9 * tb.denom / tb.numer;
    mach_wait_until(mach_absolute_time() + (uint64_t)(.35 * scale));
    int clockQueue = kqueue();
    assert(clockQueue >= 0);
    uint64_t hz = [device queryTimestampFrequency];
    assert(hz);
    MemoryUsage pre = memoryUsage();
    struct rusage_info_v6 ru0 = account();
    double beginCPU = cpu();
    uint64_t origin = mach_absolute_time();
    double begin = CACurrentMediaTime();
    for (unsigned i = 0; i < count; ++i)
        @autoreleasepool {
            Sample *t = ticks + i;
            uint64_t due = origin + (uint64_t)(scale * t->due);
            recordedTime(clockQueue, due);
            request[i] = CACurrentMediaTime();
            frameIndex = i;
            t->slot = acquire(i);
            submitSlot(b, t);
        }
    if (done) {
        finish(serial);
        assert(serial == 16 + count && done.signaledValue == serial);
    } else {
        for (unsigned k = 0; k < Inflight; ++k)
            take(freeSlot[k]);
    }
    double drained = CACurrentMediaTime();
    uint64_t until = origin + (uint64_t)(duration * scale);
    recordedTime(clockQueue, until);
    double end = CACurrentMediaTime();
    double used = cpu() - beginCPU;
    struct rusage_info_v6 ru1 = account();
    MemoryUsage post = memoryUsage();
    assert(!close(clockQueue));
    assert(used > 0 && ru1.ri_energy_nj >= ru0.ri_energy_nj);
    long thermal = NSProcessInfo.processInfo.thermalState;
    NSData *__attribute__((objc_precise_lifetime)) resolved =
        heap ? [heap resolveCounterRange:NSMakeRange(0, 2 * count)] : nil;
    if (heap) assert(resolved.length == 2 * count * sizeof(MTL4TimestampHeapEntry));
    const MTL4TimestampHeapEntry *entries = resolved.bytes;
    printf("{");
    endpoints(device);
    printf("\"method\":\"%c\",\"counters\":%d,\"width\":%u,\"height\":%u,\"count\":%u,"
           "\"begin\":%.9f,\"end\":%.9f,\"drained\":%.9f,\"setup_cpu_s\":%.9f,\"cpu_s\":%.9f,"
           "\"energy_nj\":%llu,\"instructions\":%llu,\"cycles\":%llu,\"irq_wakes\":%llu,\"idle_wakes\":%llu,"
           "\"resource_bytes\":%zu,\"target_bytes\":%zu,\"start_bytes\":%llu,\"end_bytes\":%llu,"
           "\"peak_bytes\":%llu,\"thermal\":%ld,\"serial\":%llu,\"heap_hz\":%llu}\n",
           done ? 'E' : 'F', counters, width, height, count, begin, end, drained, prepared - initial, used,
           ru1.ri_energy_nj - ru0.ri_energy_nj, ru1.ri_instructions - ru0.ri_instructions,
           ru1.ri_cycles - ru0.ri_cycles, ru1.ri_interrupt_wkups - ru0.ri_interrupt_wkups,
           ru1.ri_pkg_idle_wkups - ru0.ri_pkg_idle_wkups, (size_t)b->base->resourceBytes, targetBytes,
           pre.footprint, post.footprint, ru1.ri_lifetime_max_phys_footprint, thermal, serial, hz);
    puts(
        "i,q16,due,request,begin,encoded,returned,gpu_start,gpu_end,feedback,slot,waited,observed,tick0,tick1");
    for (unsigned i = 0; i < count; i++) {
        Sample *t = ticks + i;
        assert(done || (t->start > 0 && t->end > t->start && t->feedback > 0));
        uint64_t startTick = entries ? entries[2 * i].timestamp : 0;
        uint64_t stopTick = entries ? entries[2 * i + 1].timestamp : 0;
        if (entries) assert(stopTick > startTick && startTick > 0);
        printf("%u,%u,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%u,%u,%llu,%llu,%llu\n", i, t->q16, t->due,
               request[i], t->begin, t->encoded, t->returned, t->start, t->end, t->feedback, t->slot, t->waited,
               observed[i], startTick, stopTick);
    }
    return thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 4 || !chooseShape("6")) return 2;
        cards = !strcmp(argv[2], "cards");
        if (!cards && strcmp(argv[2], "list")) return 2;
        width = cards ? 1531 : 1440;
        height = cards ? 961 : 900;
        bool check = !strcmp(argv[1], "--verify");
        bool events = check || !strcmp(argv[1], "E");
        if (!events && strcmp(argv[1], "F")) return 2;
        if (strcmp(argv[3], "0") && strcmp(argv[3], "1")) return 2;
        readInput();
        if (pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0) ||
            qos_class_self() != QOS_CLASS_USER_INTERACTIVE)
            return 4;
        double initial = cpu();
        MetalFour *b = make('D');
        b->base->queue = nil;
        if (events) {
            done = [b->base->device newSharedEvent];
            assert(done && done.signaledValue == 0);
        }
        return check ? validate(b) : timed(b, argv[3][0] == '1', initial);
    }
}
