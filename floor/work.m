// This is an OFFSCREEN diagnostic. It deliberately waits for each batch so
// there is never another test batch in flight. No window or display timer.
#import "Renderer.h"
#include <mach/mach_time.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>

enum { Batch = 16, Blocks = 800, Cases = 10 };
static const char *keys = "LKSRCEBTMP";
static const DrawMode modes[Cases] = {GlideLinear, GlideCompact, GlideSpans,  GlideCache, GlideCompute,
                                      GlideEmpty,  GlideBatches, GlideLookup, GlideMap,   GlidePair};

static double cpuSeconds(void) {
    struct rusage u;
    getrusage(RUSAGE_SELF, &u);
    return u.ru_utime.tv_sec + u.ru_stime.tv_sec + (u.ru_utime.tv_usec + u.ru_stime.tv_usec) / 1e6;
}

static double batch(Renderer *r, id<MTLTexture> target, unsigned frame) {
    @autoreleasepool {
        id<MTLCommandBuffer> c = [r->queue commandBuffer];
        for (unsigned j = 0; j < Batch; ++j) {
            uint32_t i = frame + j;
            unsigned y = (i * 53u) % PERIOD;
            y |= (1u + (i * 3983u) % 65535u) << 16;
            if (![r encode:c into:target offset:y scene:0 generation:0 slot:0 mode:r->mode]) abort();
        }
        [c commit];
        [c waitUntilCompleted];
        if (c.status != MTLCommandBufferStatusCompleted || c.GPUStartTime <= 0 ||
            c.GPUEndTime <= c.GPUStartTime)
            abort();
        return c.GPUEndTime - c.GPUStartTime;
    }
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 4 || (strcmp(argv[1], "list") && strcmp(argv[1], "cards")) ||
            (strcmp(argv[2], "saturated") && strcmp(argv[2], "fixed")))
            return 2;
        BOOL cards = !strcmp(argv[1], "cards"), fixed = !strcmp(argv[2], "fixed");
        uint32_t w = cards ? 1531 : 1440, h = cards ? 961 : 900;
        Renderer *renderers[Cases];
        id<MTLTexture> targets[Cases];
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        id<MTLCommandQueue> q = [dev newCommandQueueWithMaxCommandBufferCount:8];
        if (!q) return 2;
        // All the render passes share one queue and one store-only color
        // attachment. Only the compute comparison uses a writable target.
        MTLTextureDescriptor *d =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:w
                                                              height:h
                                                           mipmapped:NO];
        d.storageMode = MTLStorageModePrivate;
        d.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> framebuffer = [dev newTextureWithDescriptor:d];
        d.usage = MTLTextureUsageShaderWrite;
        id<MTLTexture> output = [dev newTextureWithDescriptor:d];
        if (!framebuffer || !output) return 2;
        for (int i = 0; i < Cases; i++) {
            // Preserve the original six-path warmup for the historical plans.
            // The flat crossover warms only its four participants.
            bool flat = strchr(argv[3], 'M') || strchr(argv[3], 'P');
            if ((flat || i >= 6) && !strchr(argv[3], keys[i])) continue;
            Renderer *r = [[Renderer alloc] initWithWidth:w
                                                   height:h
                                                     mode:modes[i]
                                                   scenes:1
                                                   verify:NO
                                                    cards:cards];
            r->queue = q;
            renderers[i] = r;
            targets[i] = (modes[i] == GlideCompute || indexedScene(modes[i])) ? output : framebuffer;
            batch(r, targets[i], 0);
        }
        mach_timebase_info_data_t scale;
        mach_timebase_info(&scale);
        uint64_t step = 4000000ull * scale.denom / scale.numer;
        puts("block,path,start,end,batches,passes,gpu_seconds,cpu_seconds,overruns,thermal");
        fflush(stdout);
        for (unsigned block = 0; argv[3][block]; block++) {
            char key = argv[3][block];
            const char *entry = strchr(keys, key);
            if (!entry && key != 'I') return 2;
            unsigned batches = 0, late = 0;
            double gpu = 0;
            double start = CACurrentMediaTime(), before = cpuSeconds();
            uint64_t initial = mach_absolute_time();
            if (!entry) {
                // Match the instrumentation process while the GPU test is idle.
                mach_wait_until(initial + Blocks * step);
            } else {
                unsigned k = (unsigned)(entry - keys);
                do {
                    gpu += batch(renderers[k], targets[k], batches * Batch);
                    ++batches;
                    if (fixed) {
                        // Offline work metering, not presentation pacing. Every
                        // candidate gets the same pass count, even if late.
                        uint64_t due = initial + batches * step;
                        if (mach_absolute_time() > due)
                            ++late;
                        else
                            mach_wait_until(due);
                    }
                } while (fixed ? batches < Blocks : mach_absolute_time() < initial + Blocks * step);
            }
            double cpu = cpuSeconds() - before, end = CACurrentMediaTime();
            long thermal = NSProcessInfo.processInfo.thermalState;
            printf("%u,%c,%.9f,%.9f,%u,%u,%.9f,%.9f,%u,%ld\n", block + 1, key, start, end, batches, Batch, gpu,
                   cpu, late, thermal);
            fflush(stdout);
            if (thermal >= NSProcessInfoThermalStateSerious) return 3;
        }
    }
    return 0;
}
