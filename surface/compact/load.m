// High-throughput control. No display manager, window or drawable.
#import "Renderer.h"
#include <CommonCrypto/CommonDigest.h>
#include <mach/mach_time.h>
#include <sys/resource.h>

char compactMode;
static const char codes[] = "MLSD";
enum { Batch = 16, MaxSequence = 4096 };
static uint32_t offsets[MaxSequence], count;

static double cpu(void) {
    struct rusage r;
    assert(!getrusage(RUSAGE_SELF, &r));
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) * 1.e-6;
}

static double batch(Renderer *r, id<MTLTexture> dest, unsigned start, unsigned passes) {
    @autoreleasepool {
        id<MTLCommandBuffer> c = [r->queue commandBuffer];
        for (unsigned j = 0; j < passes; j++) {
            unsigned q = offsets[(start + j) % count], packed = (q >> 16) | (q << 16);
            assert([r encode:c into:dest offset:packed scene:0 generation:0 slot:0 mode:r->mode]);
        }
        [c commit];
        [c waitUntilCompleted];
        assert(c.status == MTLCommandBufferStatusCompleted && c.GPUEndTime > c.GPUStartTime &&
               c.GPUStartTime > 0);
        return c.GPUEndTime - c.GPUStartTime;
    }
}

static int run(unsigned w, unsigned h, BOOL cards, const char *schedule) {
    BOOL readback = !strcmp(schedule, "--verify");
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> queue = [device newCommandQueueWithMaxCommandBufferCount:8];
    assert(queue);
    id<MTLTexture> draw, write, dest[4];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.storageMode = readback ? MTLStorageModeShared : MTLStorageModePrivate;
    d.usage = MTLTextureUsageRenderTarget;
    draw = [device newTextureWithDescriptor:d];
    d.usage = MTLTextureUsageShaderWrite;
    write = [device newTextureWithDescriptor:d];
    assert(draw && write);
    Renderer *variants[4];
    for (unsigned i = 0; i < 4; i++)
        @autoreleasepool {
            compactMode = codes[i];
            BOOL linear = compactMode == 'L';
            dest[i] = linear ? draw : write;
            variants[i] = [[Renderer alloc] initWithWidth:w
                                                   height:h
                                                     mode:linear ? GlideLinear : GlideMap
                                                   scenes:1
                                                   verify:NO
                                                    cards:cards];
            assert(variants[i] && variants[i]->device.registryID == device.registryID);
            variants[i]->queue = queue;
            batch(variants[i], dest[i], 0, Batch);
        }
    if (readback) {
        size_t n = (size_t)w * h * 4;
        uint8_t *a = malloc(n), *b = malloc(n);
        assert(a && b);
        puts("i,q16,bytes,sha256,linear_diff,short_diff,direct_diff");
        for (unsigned t = 0; t < count; t++)
            @autoreleasepool {
                for (unsigned i = 0; i < 4; i++) {
                    batch(variants[i], dest[i], t, 1);
                    [dest[i] getBytes:i ? b : a
                          bytesPerRow:w * 4
                           fromRegion:MTLRegionMake2D(0, 0, w, h)
                          mipmapLevel:0];
                    if (!i) {
                        unsigned char hash[CC_SHA256_DIGEST_LENGTH];
                        CC_SHA256(a, (CC_LONG)n, hash);
                        printf("%u,%u,%zu,", t, offsets[t], n);
                        for (unsigned k = 0; k < sizeof(hash); k++)
                            printf("%02x", hash[k]);
                    } else {
                        if (memcmp(a, b, n)) {
                            fprintf(stderr, "Mismatch at frame %u on %c\n", t, codes[i]);
                            return 1;
                        }
                        printf(",0");
                    }
                }
                putchar('\n');
            }
        free(a);
        free(b);
        return 0;
    }
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    uint64_t step = 4000000ull * tb.denom / tb.numer;
    puts("index,code,begin,end,batches,passes,overruns,cpu_seconds,gpu_seconds,thermal");
    for (unsigned j = 0; schedule[j]; j++) {
        char key = schedule[j];
        const char *code = strchr(codes, key);
        if (!code && key != 'I') return 2;
        unsigned late = 0, n = 0;
        if (NSProcessInfo.processInfo.thermalState >= NSProcessInfoThermalStateSerious) return 3;
        double gpu = 0, start = CACurrentMediaTime(), initial = cpu();
        uint64_t epoch = mach_absolute_time();
        if (code) {
            unsigned i = (unsigned)(code - codes);
            for (; n < count; n++) {
                gpu += batch(variants[i], dest[i], n * Batch, Batch);
                uint64_t due = epoch + (n + 1) * step;
                if (mach_absolute_time() <= due)
                    mach_wait_until(due);
                else
                    ++late;
            }
        } else
            mach_wait_until(epoch + count * step);
        double used = cpu() - initial, end = CACurrentMediaTime();
        long thermal = NSProcessInfo.processInfo.thermalState;
        printf("%u,%c,%.9f,%.9f,%u,%u,%u,%.9f,%.9f,%ld\n", j + 1, key, start, end, n, n * Batch, late, used,
               gpu, thermal);
        fflush(stdout);
        if (thermal >= NSProcessInfoThermalStateSerious) return 3;
    }
    return 0;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 3 || strlen(argv[2]) > 21) return 2;
        double duration;
        assert(scanf("%u %lf", &count, &duration) == 2 && count > 0 && count <= MaxSequence);
        double last = -1;
        for (unsigned i = 0; i < count; i++) {
            double when;
            assert(scanf("%lf %u", &when, &offsets[i]) == 2 && offsets[i] < (PERIOD << 16));
            assert(when > last && when < duration);
            last = when;
        }
        if (!strcmp(argv[1], "list")) return run(1440, 900, NO, argv[2]);
        if (!strcmp(argv[1], "cards")) return run(1531, 961, YES, argv[2]);
        if (!strcmp(argv[1], "edge") && !strcmp(argv[2], "--verify")) return run(801, 127, NO, argv[2]);
        return 2;
    }
}
