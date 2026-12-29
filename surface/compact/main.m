// Texture-only test. There is deliberately no layer or window entry point.
#import "Metal4.h"
#import "Usage.h"
#include <CommonCrypto/CommonDigest.h>
#include <libproc.h>
#include <mach/mach_time.h>
#include <sys/resource.h>

char compactMode;
static const char *codes = "MLSD";
enum { MaxCount = 4096, Inflight = 2 };
typedef struct {
    double due, begin, encoded, returned, start, end, feedback;
    unsigned q16, slot, waited;
} Sample;
static Sample ticks[MaxCount];
static unsigned count;
static double duration;
static unsigned width, height;
static BOOL cards;

static unsigned offset(unsigned q16) {
    // Log format is Q16. Metal receives integer in the low half.
    return (q16 >> 16) | (q16 << 16);
}
static void readInput(void) {
    assert(scanf("%u %lf", &count, &duration) == 2);
    assert(count && count <= MaxCount && duration > 0 && duration < 20);
    double last = -1;
    for (unsigned i = 0; i < count; ++i) {
        assert(scanf("%lf %u", &ticks[i].due, &ticks[i].q16) == 2);
        assert(ticks[i].due >= 0 && ticks[i].due > last && ticks[i].due < duration);
        assert(ticks[i].q16 < (unsigned)PERIOD * 65536u);
        last = ticks[i].due;
    }
    char c;
    assert(scanf(" %c", &c) == EOF);
}
static MetalFour *make(char code) {
    compactMode = code;
    Renderer *r = [[Renderer alloc] initWithWidth:width
                                           height:height
                                             mode:code == 'L' ? GlideLinear : GlideMap
                                           scenes:1
                                           verify:NO
                                            cards:cards];
    MetalFour *four = [[MetalFour alloc] initWithRenderer:r layer:nil];
    assert(four && !four->surfaces && !r->sharedMap && r->sceneCount == 1);
    [four pinScene];
    return four;
}
static id<MTLTexture> texture(MetalFour *four, BOOL readback) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:width
                                                                                height:height
                                                                             mipmapped:NO];
    d.storageMode = readback ? MTLStorageModeShared : MTLStorageModePrivate;
    d.usage = compactMode == 'L' ? MTLTextureUsageRenderTarget : MTLTextureUsageShaderWrite;
    id<MTLTexture> dest = [four->base->device newTextureWithDescriptor:d];
    assert(dest);
    [four->resources addAllocation:dest];
    [four->resources commit];
    return dest;
}
static int verify(void) {
    _Static_assert(Inflight <= SLOTS, "slots");
    MetalFour *paths[4];
    id<MTLTexture> dest[4];
    for (unsigned i = 0; i < 4; i++) {
        paths[i] = make(codes[i]);
        dest[i] = texture(paths[i], YES);
    }
    const size_t bytes = (size_t)width * height * 4;
    uint8_t *reference = malloc(bytes), *output = malloc(bytes);
    assert(reference && output);
    int failed = 0;
    puts("i,q16,bytes,sha256,linear_diff,short_diff,direct_diff");
    for (unsigned i = 0; i < count; i++)
        @autoreleasepool {
            unsigned q = ticks[i].q16;
            for (unsigned j = 0; j < 4; j++) {
                assert([paths[j] testInto:dest[j] offset:offset(q) slot:i % Inflight]);
                [dest[j] getBytes:j ? output : reference
                      bytesPerRow:width * 4
                       fromRegion:MTLRegionMake2D(0, 0, width, height)
                      mipmapLevel:0];
                if (!j) {
                    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
                    CC_SHA256(reference, (CC_LONG)bytes, digest);
                    printf("%u,%u,%zu,", i, q, bytes);
                    for (unsigned k = 0; k < sizeof(digest); k++)
                        printf("%02x", digest[k]);
                } else {
                    size_t different = 0;
                    if (memcmp(reference, output, bytes)) {
                        for (size_t k = 0; k < bytes; k++)
                            if (reference[k] != output[k]) {
                                if (!failed && !different)
                                    fprintf(stderr, "%c at %u byte %zu expected %u saw %u\n", codes[j], q, k,
                                            reference[k], output[k]);
                                ++different;
                            }
                        failed = 1;
                    }
                    printf(",%zu", different);
                }
            }
            putchar('\n');
        }
    free(reference);
    free(output);
    return failed;
}

static double cpu(void) {
    struct rusage r;
    assert(!getrusage(RUSAGE_SELF, &r));
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + 1.e-6 * (r.ru_utime.tv_usec + r.ru_stime.tv_usec);
}

static struct rusage_info_v6 account(void) {
    struct rusage_info_v6 u;
    assert(!proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t *)&u));
    return u;
}

static void submit(MetalFour *b, id<MTLTexture> tex, Sample *t) {
    unsigned k = t->slot;
    t->begin = CACurrentMediaTime();
    assert([b encode:tex offset:offset(t->q16) scene:0 slot:k]);
    id<MTL4CommandBuffer> cmd[] = {b->buffers[k]};
    [b->options[k] addFeedbackHandler:b->feedback[k]];
    t->encoded = CACurrentMediaTime();
    [b->commands commit:cmd count:1 options:b->options[k]];
    t->returned = CACurrentMediaTime();
}

static void take(dispatch_semaphore_t slot) {
    assert(dispatch_semaphore_wait(slot, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC)) == 0);
}

static int measure(char code) {
    double initial = cpu();
    MetalFour *b = make(code);
    id<MTLTexture> dest[Inflight];
    dispatch_semaphore_t freeSlot[Inflight];
    Sample *pending[Inflight] = {0};
    uint64_t targetBytes = 0;
    for (unsigned k = 0; k < Inflight; k++) {
        dest[k] = texture(b, NO);
        targetBytes += dest[k].allocatedSize;
        dispatch_semaphore_t available = freeSlot[k] = dispatch_semaphore_create(1);
        Sample **ptr = pending + k;
        b->feedback[k] = ^(id<MTL4CommitFeedback> result) {
            assert(!result.error);
            Sample *t = *ptr;
            t->start = result.GPUStartTime;
            t->end = result.GPUEndTime;
            t->feedback = CACurrentMediaTime();
            dispatch_semaphore_signal(available);
        };
    }
    double prepared = cpu();
    for (unsigned i = 0; i < 16; i++)
        @autoreleasepool {
            unsigned k = i % Inflight;
            take(freeSlot[k]);
            Sample warm = {.q16 = ticks[i % count].q16, .slot = k};
            pending[k] = &warm;
            submit(b, dest[k], &warm);
            take(freeSlot[k]);
            assert(warm.end > warm.start && warm.start > 0);
            dispatch_semaphore_signal(freeSlot[k]);
        }
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    double scale = 1.e9 * tb.denom / tb.numer;
    mach_wait_until(mach_absolute_time() + (uint64_t)(.35 * scale));
    MemoryUsage pre = memoryUsage();
    struct rusage_info_v6 ru0 = account();
    double beginCPU = cpu();
    uint64_t origin = mach_absolute_time();
    double begin = CACurrentMediaTime();
    // This reproduces recorded dispatch times in the offline harness.
    // A live renderer must not sleep or wait for an allocator on this path.
    for (unsigned i = 0; i < count; i++)
        @autoreleasepool {
            Sample *t = &ticks[i];
            uint64_t due = origin + (uint64_t)(scale * t->due);
            if (mach_absolute_time() < due) mach_wait_until(due);
            unsigned k = 0;
            while (k < Inflight && dispatch_semaphore_wait(freeSlot[k], DISPATCH_TIME_NOW) != 0)
                k++;
            if (k == Inflight) {
                t->waited = 1;
                k = 0;
                take(freeSlot[k]);
            }
            pending[k] = t;
            t->slot = k;
            submit(b, dest[k], t);
        }
    for (unsigned k = 0; k < Inflight; k++) {
        take(freeSlot[k]);
        // Return the permit consumed by the final measurement fence.
        dispatch_semaphore_signal(freeSlot[k]);
    }
    double drained = CACurrentMediaTime();
    uint64_t finish = origin + (uint64_t)(duration * scale);
    if (mach_absolute_time() < finish) mach_wait_until(finish);
    double end = CACurrentMediaTime();
    double used = cpu() - beginCPU;
    struct rusage_info_v6 ru1 = account();
    MemoryUsage post = memoryUsage();
    long thermal = NSProcessInfo.processInfo.thermalState;
    assert(ru1.ri_energy_nj >= ru0.ri_energy_nj && used > 0);
    printf(
        "{\"code\":\"%c\",\"width\":%u,\"height\":%u,\"count\":%u,\"begin\":%.9f,\"end\":%.9f,\"drained\":%.9f,"
        "\"setup_cpu_s\":%.9f,\"cpu_s\":%.9f,\"energy_nj\":%llu,\"resource_bytes\":%zu,\"table_bytes\":%zu,"
        "\"target_bytes\":%llu,\"start_bytes\":%llu,\"end_bytes\":%llu,\"peak_bytes\":%llu,\"thermal\":%ld}\n",
        code, width, height, count, begin, end, drained, prepared - initial, used,
        ru1.ri_energy_nj - ru0.ri_energy_nj, (size_t)b->base->resourceBytes, (size_t)b->base->scenes[0].length,
        targetBytes, pre.footprint, post.footprint, ru1.ri_lifetime_max_phys_footprint, thermal);
    puts("i,q16,due,begin,encoded,returned,gpu_start,gpu_end,feedback,slot,waited");
    for (unsigned i = 0; i < count; i++) {
        Sample *t = &ticks[i];
        assert(t->start > 0 && t->end > t->start && t->feedback > 0);
        printf("%u,%u,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%u,%u\n", i, t->q16, t->due, t->begin, t->encoded,
               t->returned, t->start, t->end, t->feedback, t->slot, t->waited);
    }
    return thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 3) return 2;
        cards = !strcmp(argv[2], "cards");
        if (cards) {
            width = 1531;
            height = 961;
        } else if (!strcmp(argv[2], "list")) {
            width = 1440;
            height = 900;
        } else if (!strcmp(argv[2], "edge")) {
            width = 801;
            height = 127;
        } else
            return 2;
        readInput();
        if (!strcmp(argv[1], "--verify")) return verify();
        if (strlen(argv[1]) != 1 || !strchr(codes, argv[1][0]) || width == 801) return 2;
        return measure(argv[1][0]);
    }
}
