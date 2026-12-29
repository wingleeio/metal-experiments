// Diagnostic only. Separate process from the scored replay. Pause and
// drain deliberately at sampling boundaries to get physical memory readings.
#include <time.h>
#include <unistd.h>
#define main unusedMain
#import "bench.m"
#undef main
static char arm;
#import "Direct.h"

static double started;
static uint64_t submitted;
static void record(const char *where) {
    uint64_t encoding = [arenas[0] allocatedSize] + [arenas[1] allocatedSize];
    MemoryUsage mem = memoryUsage();
    struct rusage_info_v6 u = account();
    printf("%s,%c,%llu,%.6f,%llu,%llu,%lld,%lld,%llu,%llu,%llu,%llu,%llu,%zu\n", where, arm, submitted,
           CACurrentMediaTime() - started, mem.footprint, mem.resident, mem.graphics, mem.graphicsCompressed,
           mem.compressed, mem.anon, u.ri_lifetime_max_phys_footprint, (uint64_t)device.currentAllocatedSize,
           encoding, storageBytes);
    fflush(stdout);
}

// Only the classic control has an empty command. No Metal 4 allocator
// reset or feedback is needed to observe this control.
static void blank(void) {
    id<MTLCommandBuffer> c = [caQueue commandBuffer];
    assert(c);
    [c commit];
    [c waitUntilCompleted];
    assert(c.status == MTLCommandBufferStatusCompleted);
}

static uint64_t dates[1215], tick0;
static unsigned positions[1215];
static int fd;

static void readScript(void) {
    unsigned code, key, id, current, q, flags, delay, lease, n = 0;
    mach_timebase_info_data_t tb;
    assert(mach_timebase_info(&tb) == KERN_SUCCESS);
    while (scanf("%u%u%u%u%u%u%u%u", &code, &key, &id, &current, &q, &flags, &delay, &lease) == 8) {
        if (code || !id) continue;
        assert(n < 1215 && id == n + 1 && q < PERIOD * 65536 && !delay && !lease);
        dates[n] = llround((key / 120.) * 1.e9 * tb.denom / tb.numer);
        assert(!n || dates[n] > dates[n - 1]);
        positions[n++] = q;
    }
    assert(feof(stdin) && n == 1215);
    fd = kqueue();
    assert(fd >= 0);
}

static void group(unsigned more, bool paced) {
    Tick pair[N] = {0};
    for (unsigned i = 0; i < more; ++i)
        @autoreleasepool {
            unsigned slot = i % N;
            unsigned pos = (unsigned)((submitted * 171723) % ((uint64_t)PERIOD << 16));
            if (paced) {
                unsigned request = (unsigned)submitted - 16;
                assert(request < 1215);
                recordedTime(fd, tick0 + dates[request]);
                pos = positions[request];
            }
            finishOutput(slot, NULL);
            pair[slot] = (Tick){.q = pos};
            outputFrame(pair + slot, slot, 0., NULL);
            submitted++;
        }
    for (unsigned k = 0; k < N; ++k)
        finishOutput(k, NULL);
}
static void drop(void) {
    dropSlots();
    pass = nil;
    pipeline = nil;
    bindings = nil;
    target = nil;
    sheet = nil;
    caQueue = nil;
}
int main(int argc, const char **argv) {
    if (argc != 3 || strlen(argv[1]) != 1 || !strchr("DXMZ", argv[1][0]) ||
        (strcmp(argv[2], "empty") && strcmp(argv[2], "first") && strcmp(argv[2], "paced")) || !chooseShape("6"))
        return 2;
    arm = argv[1][0];
    bool empty = !strcmp(argv[2], "empty"), paced = !strcmp(argv[2], "paced");
    if (empty && (arm == 'M' || arm == 'Z')) return 2;
    if (paced) readScript();
    started = CACurrentMediaTime();
    puts("stage,arm,frames,seconds,footprint,resident,graphics,gfx_compressed,compressed,anonymous,peak,"
         "allocated,command_heaps,source");
    @autoreleasepool {
        record("start");
    }
    @autoreleasepool {
        cached = YES;
        configure(arm);
    }
    @autoreleasepool {
        record("prepared");
    }
    if (empty) @autoreleasepool {
            blank();
        }
    @autoreleasepool {
        record("before");
    }
    for (unsigned i = 1; i <= 16; i *= 2) {
        @autoreleasepool {
            group(i - (unsigned)submitted, false);
        }
        @autoreleasepool {
            record("warm");
        }
    }
    if (paced) {
        tick0 = mach_absolute_time();
        for (unsigned j = 0; j < 9; j++) {
            @autoreleasepool {
                group(j == 8 ? 15 : 150, true);
            }
            @autoreleasepool {
                record("replay");
            }
        }
    } else {
        for (unsigned j = 32; j <= 2048; j *= 2) {
            @autoreleasepool {
                group(j - (unsigned)submitted, false);
            }
            @autoreleasepool {
                record("batch");
            }
        }
    }
    if (paced) assert(!close(fd));
    usleep(200000);
    @autoreleasepool {
        record("quiet");
    }
    @autoreleasepool {
        drop();
    }
    @autoreleasepool {
        record("released");
    }
    usleep(800000);
    @autoreleasepool {
        record("idle");
    }
    return 0;
}
