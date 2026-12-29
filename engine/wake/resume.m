#include <unistd.h>
#define main originalMain
#import "bench.m"
#undef main
static char arm;
#import "Direct.h"
#import "DMWake.h"

enum { Samples = 8 };
static id<MTLLibrary> shaders;
static DMPage *content;
static DMWakePage *copy;
static DMWakeFrame *holds[2];
static DMWake *wake;
static id<MTLCommandBuffer> commands[Samples];
static const unsigned positions[Samples] = {12615680, 13238272, 13271040, 13533184,
                                            13795328, 14057472, 14319616, 14581760};

static void setup(void) {
    @autoreleasepool {
        cached = YES;
        setupDirect(arm);
        NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
        url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"direct.metallib"];
        shaders = [device newLibraryWithURL:url error:NULL];
        content = published.latest;
        assert(component && target && shaders && content && caQueue);
    }
}

static void prepareCopy(void) {
    copy = [[DMWakePage alloc] initWithPage:content queue:caQueue];
    assert(copy && copy.extraBytes);
    for (unsigned k = 0; k < 2; ++k) {
        holds[k] = [[DMWakeFrame alloc] initWithPage:copy height:H];
        assert(holds[k] && holds[k].texture && holds[k].extraBytes);
    }
}

// A GPU blit reads the texture through its Metal view. Compare every
// channel with the independently rendered Dream reference in bench.m.
static void checkImages(void) {
    cached = NO;
    originalRows();
    cached = YES;
    prepareCopy();
    puts("i,q16,sha256,max_error,different,numerator,denominator");
    unsigned y = 0, i = 0;
    while (scanf("%u", &y) == 1) {
        @autoreleasepool {
            assert(i < Capacity);
            rows[i].q = y;
            DMWakeFrame *f = holds[i & 1];
            assert([f fillFrom:copy q16:y inverted:YES]);
            id<MTLCommandBuffer> c = [caQueue commandBuffer];
            id<MTLBlitCommandEncoder> e = [c blitCommandEncoder];
            assert(e);
            [e copyFromTexture:f.texture
                      sourceSlice:0
                      sourceLevel:0
                     sourceOrigin:MTLOriginMake(0, 0, 0)
                       sourceSize:MTLSizeMake(W, H, 1)
                        toTexture:target
                 destinationSlice:0
                 destinationLevel:0
                destinationOrigin:MTLOriginMake(0, 0, 0)];
            [e endEncoding];
            [c commit];
            assert([f protectUntil:c]);
            [c waitUntilCompleted];
            assert(c.status == MTLCommandBufferStatusCompleted);
            checkFrame(i++, 0);
        }
    }
    assert(feof(stdin) && i == 1215);
}

static void preheat(void) {
    for (unsigned i = 1; i <= 32; ++i) {
        @autoreleasepool {
            id<MTLCommandBuffer> c = nil;
            assert([component tryPage:content
                               target:target
                                  q16:i * 393216u
                             inverted:YES
                                 slot:i & 1
                              command:&c] == DMSubmitted);
            [c waitUntilCompleted];
            assert(c.status == MTLCommandBufferStatusCompleted && [component retireCompleted]);
        }
    }
}

static void transition(char mode) {
    if (mode == 'H') return;
    @autoreleasepool {
        if (mode == 'B') prepareCopy();
        assert(![component commandInSlot:0] && ![component commandInSlot:1]);
        component = nil;
        caQueue = nil;
    }
    @autoreleasepool {
        caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
        component = [[DMScroll alloc] initWithQueue:caQueue library:shaders error:NULL];
        assert(component);
        if (mode == 'B') {
            wake = [[DMWake alloc] initWithRenderer:component page:content scratch:target];
            assert(wake && !wake.readyRenderer);
        }
    }
}

typedef struct {
    char route;
    double due, entry, returned;
} Response;

static void issue(Response *r, unsigned n) {
    r->entry = CACurrentMediaTime();
    @autoreleasepool {
        DMScroll *ready = wake ? wake.readyRenderer : component;
        unsigned k = n & 1, y = positions[n];
        if (ready) {
            id<MTLCommandBuffer> c = nil;
            DMSubmit code = [ready tryPage:content target:target q16:y inverted:YES slot:k command:&c];
            assert(code == DMSubmitted || code == DMBusy);
            r->route = code == DMSubmitted ? 'G' : 'S';
            commands[n] = c;
        } else {
            assert(wake && !wake.failed);
            if (!n) [wake beginAt:y inverted:YES];
            r->route = [holds[k] fillFrom:copy q16:y inverted:YES] ? 'B' : 'S';
        }
    }
    r->returned = CACurrentMediaTime();
}

// Keep a fixed eight-date window. All diagnostic waits and readback occur
// outside issue(). Do not extend any deadline when a command runs late.
static void trial(char mode) {
    mach_timebase_info_data_t tb;
    assert(mach_timebase_info(&tb) == KERN_SUCCESS);
    double rate = 1.e9 * tb.denom / tb.numer;
    int fd = kqueue();
    assert(fd >= 0);
    preheat();
    MemoryUsage warm = memoryUsage();
    struct rusage_info_v6 before = account();
    double a = cpu(), b = CACurrentMediaTime();
    transition(mode);
    double change = CACurrentMediaTime() - b, changeCPU = cpu() - a;
    struct rusage_info_v6 changed = account();
    MemoryUsage now = memoryUsage();
    double rest = CACurrentMediaTime();
    recordedTime(fd, mach_absolute_time() + (uint64_t)llround(rate));
    double quiet = CACurrentMediaTime() - rest;
    MemoryUsage idle = memoryUsage();
    Response response[Samples] = {0};
    struct rusage_info_v6 initial = account();
    double proc = cpu(), start = CACurrentMediaTime();
    for (unsigned n = 0; n < Samples; ++n) {
        Response *r = &response[n];
        r->due = start + n / 120.;
        if (n && CACurrentMediaTime() < r->due) recordedTime(fd, (uint64_t)llround(r->due * rate));
        issue(r, n);
    }
    double until = start + Samples / 120.;
    if (CACurrentMediaTime() < until) recordedTime(fd, (uint64_t)llround(until * rate));
    for (unsigned n = 0; n < Samples; n++) {
        id<MTLCommandBuffer> c = commands[n];
        if (!c) continue;
        [c waitUntilCompleted];
        assert(c.status == MTLCommandBufferStatusCompleted);
    }
    if (wake) {
        for (unsigned k = 0; k < 1000 && !wake.readyRenderer && !wake.failed; ++k)
            usleep(1000);
        assert(wake.readyRenderer == component);
    }
    assert([component retireCompleted]);
    double elapsed = CACurrentMediaTime() - start, cpuUsed = cpu() - proc;
    struct rusage_info_v6 end = account();
    MemoryUsage active = memoryUsage();
    unsigned long long extra = copy.extraBytes + holds[0].extraBytes + holds[1].extraBytes;
    unsigned long long bytes = idle.footprint;
    long thermal = NSProcessInfo.processInfo.thermalState;
    int last = Samples - 1;
    while (last >= 0 && response[last].route == 'S')
        --last;
    assert(last >= 0);
    double capture = copy.captureGPUSeconds, primeStart = wake.primeStart, primeEnd = wake.primeEnd;
    // Diagnostic release after the whole measured interval. The timed
    // section has no external consumer, and all encoded work is drained.
    // Keep the CPU output alive if the GPU never took over.
    double retireAt = cpu();
    if (response[last].route == 'B') {
        target = holds[last & 1].texture;
    } else {
        wake = nil;
        copy = nil;
        for (unsigned k = 0; k < 2; ++k)
            holds[k] = nil;
    }
    double retireCPU = cpu() - retireAt;
    MemoryUsage retired = memoryUsage();
    char hex[65];
    readTarget(hex);
    assert(end.ri_energy_nj >= initial.ri_energy_nj && changed.ri_energy_nj >= before.ri_energy_nj);
    printf("%c%c,%llu,%llu,%llu,%llu,%llu,%llu,%.9f,%.9f,%llu,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,"
           "%llu,%.9f,%ld,%d,%llu,%.9f,%s\n",
           arm, mode, warm.footprint, now.footprint, bytes, active.footprint,
           end.ri_lifetime_max_phys_footprint, extra, change, changeCPU,
           changed.ri_energy_nj - before.ri_energy_nj, capture, quiet, start, primeStart, primeEnd, cpuUsed,
           end.ri_energy_nj - initial.ri_energy_nj, elapsed, thermal, last, retired.footprint, retireCPU, hex);
    for (unsigned i = 0; i < Samples; i++) {
        Response r = response[i];
        id<MTLCommandBuffer> c = commands[i];
        printf("%u,%u,%c,%.9f,%.9f,%.9f,%.9f,%.9f\n", i, positions[i], r.route, r.due, r.entry, r.returned,
               c.GPUStartTime, c.GPUEndTime);
    }
    assert(!close(fd));
}
int main(int argc, const char **argv) {
    if (argc != 2 || strlen(argv[1]) != 2 || !strchr("AP", argv[1][0]) || !strchr("HEBV", argv[1][1]) ||
        !chooseShape("6"))
        return 2;
    arm = argv[1][0];
    char mode = argv[1][1];
    @autoreleasepool {
        setup();
        if (mode == 'V')
            checkImages();
        else
            trial(mode);
        free(output);
        free(reference);
        if (image[0]) CFRelease(image[0]);
    }
    return 0;
}
