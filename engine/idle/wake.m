#include <unistd.h>
#define main originalMain
#import "bench.m"
#undef main
static char arm;
#import "Direct.h"

static id<MTLLibrary> shaders;
static void replaceRenderer(void) {
    assert(!component && !caQueue);
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
    NSError *error = nil;
    component = [[DMScroll alloc] initWithQueue:caQueue library:shaders error:&error];
    assert(component && caQueue);
}
typedef struct {
    double entry, submit, returned, start, finish, cost;
} Attempt;
static Attempt draw(unsigned slot, unsigned q, BOOL reconstruct) {
    Attempt t = {0};
    double begin = cpu();
    t.entry = CACurrentMediaTime();
    @autoreleasepool {
        if (reconstruct) replaceRenderer();
        t.submit = CACurrentMediaTime();
        id<MTLCommandBuffer> cmd = nil;
        assert([component tryPage:published.latest target:target q16:q inverted:YES slot:slot
                          command:&cmd] == DMSubmitted);
        t.returned = CACurrentMediaTime();
        t.cost = cpu() - begin;
        // Diagnostic drain outside submission. The GPU's reported end
        // time sets completion, without any credit for a late second call.
        [cmd waitUntilCompleted];
        assert(cmd.status == MTLCommandBufferStatusCompleted);
        t.start = cmd.GPUStartTime;
        t.finish = cmd.GPUEndTime;
        assert(t.start >= t.submit && t.finish > t.start && [component retireCompleted]);
    }
    return t;
}

static void outputTime(Attempt t) {
    printf(",%.9f,%.9f,%.9f,%.9f,%.9f,%.9f", t.entry, t.submit, t.returned, t.start, t.finish, t.cost);
}

int main(int argc, const char **argv) {
    if (argc != 2 || strlen(argv[1]) != 2 || !strchr("AP", argv[1][0]) || !strchr("HEC", argv[1][1]) ||
        !chooseShape("6"))
        return 2;
    arm = argv[1][0];
    char mode = argv[1][1];
    @autoreleasepool {
        cached = YES;
        setupDirect(arm);
        NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
        url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"direct.metallib"];
        NSError *error = nil;
        shaders = [device newLibraryWithURL:url error:&error];
        assert(shaders && component && target && published);
    }
    mach_timebase_info_data_t tb;
    assert(mach_timebase_info(&tb) == KERN_SUCCESS);
    double rate = 1.e9 * tb.denom / tb.numer;
    int fd = kqueue();
    assert(fd >= 0);
    for (unsigned i = 1; i <= 32; ++i)
        draw(i & 1, i * 393216u, NO);
    MemoryUsage warm = memoryUsage();
    double a = cpu(), wall = CACurrentMediaTime();
    @autoreleasepool {
        if (mode != 'H') {
            assert(![component commandInSlot:0] && ![component commandInSlot:1]);
            component = nil;
            caQueue = nil;
            if (mode == 'E') replaceRenderer();
        }
    }
    double change = CACurrentMediaTime() - wall, cost = cpu() - a;
    MemoryUsage now = memoryUsage();
    double paused = CACurrentMediaTime();
    recordedTime(fd, mach_absolute_time() + (uint64_t)llround(rate));
    double quiet = CACurrentMediaTime() - paused;
    MemoryUsage idle = memoryUsage();
    Attempt first = draw(0, 12615680, mode == 'C');
    double due = first.entry + 1. / 120.;
    if (CACurrentMediaTime() < due) recordedTime(fd, (uint64_t)llround(due * rate));
    Attempt next = draw(1, 13238272, NO);
    MemoryUsage end = memoryUsage();
    @autoreleasepool {
        char hex[65];
        readTarget(hex);
        printf("%s,%llu,%llu,%llu,%llu,%lld,%lld,%.9f,%.9f,%.9f", argv[1], warm.footprint, now.footprint,
               idle.footprint, end.footprint, warm.graphics, idle.graphics, change, cost, quiet);
        outputTime(first);
        outputTime(next);
        printf(",%s\n", hex);
    }
    free(output);
    if (image[0]) CFRelease(image[0]);
    return close(fd);
}
