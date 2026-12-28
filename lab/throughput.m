// Isolate GPU drawing from the display server. This offline test deliberately
// waits between command buffers. Never call it from a presentation thread.
#import "Renderer.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static double now(void) {
    return CACurrentMediaTime();
}
static void renderBatch(Renderer *r, id<MTLTexture> target, unsigned frame, unsigned passes, double *seconds) {
    @autoreleasepool {
        id<MTLCommandBuffer> cmd = [r->queue commandBuffer];
        for (unsigned i = 0; i < passes; ++i) {
            // Exercise all sub-row origins. Each render pass has its own
            // viewport, independent clear or opaque fill, and a store.
            unsigned y = ((frame + i) * 53) % PERIOD;
            if (fractional(r->mode)) {
                // Shared, deterministic fractional phases, independent of path.
                y |= (1u + ((frame + i) * 3983u) % 65535u) << 16;
            }
            if (![r encode:cmd into:target offset:y scene:0 generation:0 slot:0 mode:r->mode]) abort();
        }
        [cmd commit];
        [cmd waitUntilCompleted];
        if (cmd.status != MTLCommandBufferStatusCompleted || cmd.GPUStartTime <= 0 ||
            cmd.GPUEndTime <= cmd.GPUStartTime)
            abort();
        *seconds += cmd.GPUEndTime - cmd.GPUStartTime;
    }
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 4) {
            fprintf(stderr, "Usage: throughput seconds passes schedule (R, P, B, C, T, G, H, L, I)\n");
            return 2;
        }
        double length = strtod(argv[1], NULL);
        unsigned passes = atoi(argv[2]);
        if (!isfinite(length) || length < 1 || length > 8 || passes < 1 || passes > 64) return 2;
        const uint32_t w = 1440, h = 900;
        DrawMode modes[] = {Retained, Packed, Baked, Clear, Trimmed, Glide, GlideTrim, GlideLinear};
        const char *keys = "RPBCTGHL";
        Renderer *renderers[8];
        for (int i = 0; i < 8; ++i)
            renderers[i] = [[Renderer alloc] initWithWidth:w height:h mode:modes[i] scenes:1 verify:NO];
        id<MTLDevice> dev = renderers[0]->device;
        MTLTextureDescriptor *d =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:w
                                                              height:h
                                                           mipmapped:NO];
        d.usage = MTLTextureUsageRenderTarget;
        d.storageMode = MTLStorageModePrivate;
        id<MTLTexture> target = [dev newTextureWithDescriptor:d];
        if (!target) return 2;
        for (int i = 0; i < 8; ++i) {
            double dummy = 0;
            renderBatch(renderers[i], target, 0, passes, &dummy);
        }
        printf("block,path,start,end,batches,passes,gpu_seconds,thermal\n");
        fflush(stdout);
        for (unsigned i = 0; argv[3][i]; ++i) {
            char key = argv[3][i];
            unsigned batches = 0;
            double gpu = 0;
            const char *where = strchr(keys, key);
            if (!where && key != 'I') return 2;
            Renderer *r = where ? renderers[where - keys] : nil;
            double start = now();
            if (r) {
                do {
                    renderBatch(r, target, batches * passes, passes, &gpu);
                    ++batches;
                } while (now() - start < length);
            } else {
                [NSThread sleepForTimeInterval:length];
            }
            double end = now();
            long thermal = NSProcessInfo.processInfo.thermalState;
            printf("%u,%c,%.9f,%.9f,%u,%u,%.9f,%ld\n", i + 1, key, start, end, batches, passes, gpu, thermal);
            fflush(stdout);
            if (thermal >= NSProcessInfoThermalStateSerious) return 3;
        }
    }
    return 0;
}
