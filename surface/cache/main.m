// Offscreen only. Complete each command before reading or metering its results.
#import "Bake.h"
#import "Metal4.h"
#import "Usage.h"
#include <mach/mach_time.h>
#include <sys/resource.h>
#include <stdio.h>

static const char codes[] = "LMWTSP"; // linear, map, sparse words, tiles, shared, private
enum { Batch = 16, Batches = 800 };

static double used(void) {
    struct rusage u;
    assert(!getrusage(RUSAGE_SELF, &u));
    return u.ru_utime.tv_sec + u.ru_stime.tv_sec + 1.e-6 * (u.ru_utime.tv_usec + u.ru_stime.tv_usec);
}

static Renderer *prepare(char label, unsigned w, unsigned h, BOOL cards) {
    const char *code = strchr(codes, label);
    assert(code);
    Renderer *r = [[Renderer alloc] initWithWidth:w
                                           height:h
                                             mode:label == 'L' ? GlideLinear : GlideMap
                                           scenes:1
                                           verify:NO
                                            cards:cards];
    if (code - codes >= 2) {
        NSURL *file = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
        NSURL *url = [file.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"cache.metallib"];
        id<MTLLibrary> lib = [r->device newLibraryWithURL:url error:NULL];
        assert(lib);
        bake(r, lib, (enum Storage)(code - codes - 2));
    }
    return r;
}

static id<MTLTexture> destination(id<MTLDevice> device, unsigned w, unsigned h, MTLStorageMode storage,
                                  MTLTextureUsage usage) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.storageMode = storage;
    d.usage = usage;
    id<MTLTexture> image = [device newTextureWithDescriptor:d];
    assert(image);
    return image;
}

static void readImage(Renderer *r, id four, id<MTLTexture> t, unsigned y, uint8_t *bytes) {
    @autoreleasepool {
        if (four) {
            if (@available(macOS 26.0, *))
                assert([(MetalFour *)four testInto:t offset:y slot:0]);
            else
                abort();
        } else {
            id<MTLCommandBuffer> cmd = [r->queue commandBuffer];
            assert([r encode:cmd into:t offset:y scene:0 generation:0 slot:0 mode:r->mode]);
            [cmd commit];
            [cmd waitUntilCompleted];
            assert(cmd.status == MTLCommandBufferStatusCompleted);
        }
        [t getBytes:bytes
            bytesPerRow:r->width * 4
             fromRegion:MTLRegionMake2D(0, 0, r->width, r->height)
            mipmapLevel:0];
    }
}

static void verify(char code, unsigned w, unsigned h, BOOL cards) {
    Renderer *r = prepare(code, w, h, cards);
    Renderer *ref = prepare('L', w, h, cards);
    id<MTLTexture> dest = destination(r->device, w, h, MTLStorageModeShared,
                                      MTLTextureUsageRenderTarget | MTLTextureUsageShaderWrite);
    id modern = nil;
    if (@available(macOS 26.0, *)) modern = [[MetalFour alloc] initWithRenderer:r layer:nil];
    assert(modern);
    const size_t n = w * h * 4;
    uint8_t *a = malloc(n), *b = malloc(n);
    assert(a && b);
    unsigned positions[] = {0,
                            1,
                            11,
                            95,
                            96,
                            3071,
                            3072 - h,
                            1u << 16,
                            25 | (1024u << 16),
                            50 | (16384u << 16),
                            96 | (32768u << 16),
                            3071u | (60000u << 16),
                            2940u | (65535u << 16),
                            3000u | (32768u << 16),
                            1480u | (4096u << 16)};
    uint64_t total = 0, changed = 0;
    unsigned worst = 0, whole = 0;
    for (size_t i = 0; i < sizeof(positions) / sizeof(unsigned); ++i) {
        unsigned y = positions[i];
        readImage(ref, nil, dest, y, a);
        for (int k = 0; k < 2; ++k) {
            readImage(r, k ? modern : nil, dest, y, b);
            for (size_t j = 0; j < n; ++j) {
                unsigned delta = (unsigned)abs((int)a[j] - b[j]);
                changed += delta != 0;
                worst = MAX(worst, delta);
                if (!(y >> 16)) whole = MAX(whole, delta);
            }
            total += n;
        }
    }
    printf("%u,%u,%d,%c,%lu,%llu,%llu,%u,%u\n", w, h, cards, code, (unsigned long)r->resourceBytes, total,
           changed, whole, worst);
    assert(whole == 0 && worst <= (unsigned)(code != 'M'));
    free(a);
    free(b);
}

static double block(Renderer *r, id<MTLTexture> dest, unsigned start, BOOL integer) {
    @autoreleasepool {
        id<MTLCommandBuffer> c = [r->queue commandBuffer];
        for (unsigned n = start; n < start + Batch; ++n) {
            unsigned y = (53u * n) % PERIOD;
            if (!integer) y |= (1u + (3983u * n) % 65535u) << 16;
            assert([r encode:c into:dest offset:y scene:0 generation:0 slot:0 mode:r->mode]);
        }
        [c commit];
        [c waitUntilCompleted];
        assert(c.status == MTLCommandBufferStatusCompleted && c.GPUEndTime > c.GPUStartTime &&
               c.GPUStartTime > 0);
        return c.GPUEndTime - c.GPUStartTime;
    }
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        setbuf(stdout, NULL);
        if (argc == 2 && !strcmp(argv[1], "--verify")) {
            puts("width,height,cards,code,content_bytes,checked_bytes,changed_bytes,integer_max,max_error");
            for (const char *key = codes + 1; *key; ++key) {
                @autoreleasepool {
                    verify(*key, 1440, 900, NO);
                }
                @autoreleasepool {
                    verify(*key, 1531, 961, YES);
                }
            }
            return 0;
        }
        if (argc != 4 || (strcmp(argv[1], "list") && strcmp(argv[1], "cards")) ||
            (strcmp(argv[2], "fractional") && strcmp(argv[2], "integer")))
            return 2;
        BOOL cards = !strcmp(argv[1], "cards"), integer = !strcmp(argv[2], "integer");
        unsigned w = cards ? 1531 : 1440, h = cards ? 961 : 900;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        id<MTLCommandQueue> queue = [dev newCommandQueueWithMaxCommandBufferCount:8];
        assert(queue);
        id<MTLTexture> write = destination(dev, w, h, MTLStorageModePrivate, MTLTextureUsageShaderWrite);
        id<MTLTexture> draw = destination(dev, w, h, MTLStorageModePrivate, MTLTextureUsageRenderTarget);
        Renderer *items[sizeof(codes) - 1];
        for (unsigned i = 0; codes[i]; ++i)
            if (strchr(argv[3], codes[i])) @autoreleasepool {
                    items[i] = prepare(codes[i], w, h, cards);
                    items[i]->queue = queue;
                    block(items[i], i ? write : draw, 0, integer);
                }
        mach_timebase_info_data_t tb;
        mach_timebase_info(&tb);
        uint64_t step = 4000000ull * tb.denom / tb.numer;
        puts("block,path,start,end,batches,passes,gpu_seconds,cpu_seconds,overruns,thermal");
        for (int i = 0; argv[3][i]; ++i) {
            char key = argv[3][i];
            const char *code = strchr(codes, key);
            if (!code && key != 'I') return 2;
            unsigned n = 0, late = 0;
            double gpu = 0, t0 = CACurrentMediaTime(), before = used();
            uint64_t start = mach_absolute_time();
            if (code) {
                unsigned k = (unsigned)(code - codes);
                for (; n < Batches; ++n) {
                    gpu += block(items[k], k ? write : draw, n * Batch, integer);
                    uint64_t due = start + (n + 1) * step;
                    if (mach_absolute_time() > due)
                        ++late;
                    else
                        mach_wait_until(due);
                }
            } else
                mach_wait_until(start + Batches * step);
            double cpu = used() - before, t1 = CACurrentMediaTime();
            long thermal = NSProcessInfo.processInfo.thermalState;
            printf("%d,%c,%.9f,%.9f,%u,%u,%.9f,%.9f,%u,%ld\n", i + 1, key, t0, t1, n, Batch, gpu, cpu, late,
                   thermal);
            if (thermal >= NSProcessInfoThermalStateSerious) return 3;
        }
    }
    return 0;
}
