// One process per path. Isolate the memory charged to a warmed command
// queue from content, drawables and the AppKit window. Offline only.
#import "Renderer.h"
#import "Metal4.h"
#import "Usage.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static void sample(int trial, const char *path, const char *step, id<MTLDevice> gpu, id backend) {
    MemoryUsage m = memoryUsage();
    assert(m.footprint);
    unsigned long long heap = 0;
    if (@available(macOS 26.0, *)) {
        if (backend)
            for (int i = 0; i < SLOTS; i++)
                heap += [((MetalFour *)backend)->allocators[i] allocatedSize];
    }
    printf("%d,%s,%s,%llu,%llu,%llu,%llu,%lld,%lld,%lu,%llu,%ld\n", trial, path, step, m.footprint, m.resident,
           m.anon, m.compressed, m.graphics, m.graphicsCompressed, (unsigned long)gpu.currentAllocatedSize,
           heap, (long)NSProcessInfo.processInfo.thermalState);
    fflush(stdout);
}

static void measure(int trial, const char *path) {
    BOOL modern = strchr(path, '4') != NULL;
    BOOL noop = !strcmp(path, "noop"), transfer = !strcmp(path, "transfer");
    BOOL clear = !strncmp(path, "clear", 5), compute = !strcmp(path, "compute");
    BOOL lookup = !strcmp(path, "lookup");
    BOOL linear = !strcmp(path, "linear") || !strcmp(path, "linear4");
    BOOL map = !strcmp(path, "map") || !strcmp(path, "map4");
    BOOL cache = !strcmp(path, "cached");
    BOOL single = !strcmp(path, "clear1");
    assert(linear || map || lookup || noop || transfer || clear || compute || cache ||
           !strncmp(path, "opaque", 6));
    DrawMode mode = linear    ? GlideLinear
                    : map     ? GlideMap
                    : lookup  ? GlideLookup
                    : clear   ? GlideEmpty
                    : compute ? GlideCompute
                    : cache   ? GlideCache
                              : GlideSpans;
    const unsigned w = 1440, h = 900;
    id<MTLDevice> gpu = MTLCreateSystemDefaultDevice();
    assert(gpu);
    sample(trial, path, "device", gpu, nil);
    __attribute__((objc_precise_lifetime)) Renderer *r;
    __attribute__((objc_precise_lifetime)) id backend = nil;
    __attribute__((objc_precise_lifetime)) id<MTLTexture> target;
    __attribute__((objc_precise_lifetime)) id<MTLBuffer> data;
    @autoreleasepool {
        if (transfer)
            data = [gpu newBufferWithLength:w * h * 4 options:MTLResourceStorageModePrivate];
        else if (!noop) {
            MTLTextureDescriptor *d =
                [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                   width:w
                                                                  height:h
                                                               mipmapped:NO];
            d.storageMode = MTLStorageModePrivate;
            d.usage = (compute || lookup || map) ? MTLTextureUsageShaderWrite : MTLTextureUsageRenderTarget;
            target = [gpu newTextureWithDescriptor:d];
            assert(target);
        }
        // Use identical scene setup in the empty-command and transfer controls.
        r = [[Renderer alloc] initWithWidth:w height:h mode:mode scenes:1 verify:NO cards:NO];
        if (modern) {
            if (@available(macOS 26.0, *)) {
                backend = [[MetalFour alloc] initWithRenderer:r layer:nil];
                assert(backend);
                [(MetalFour *)backend pinScene];
                r->queue = nil;
            } else
                abort();
        } else if (single) {
            r->queue = [gpu newCommandQueueWithMaxCommandBufferCount:1];
        }
    }
    sample(trial, path, "ready", gpu, backend);
    for (unsigned i = 0; i < 12; ++i) {
        @autoreleasepool {
            uint32_t offset = i * 35 + (i * 2031u << 16);
            if (modern) {
                if (@available(macOS 26.0, *))
                    assert([(MetalFour *)backend testInto:target offset:offset slot:i % SLOTS]);
            } else {
                id<MTLCommandBuffer> cmd = [r->queue commandBuffer];
                assert(cmd);
                if (transfer) {
                    id<MTLBlitCommandEncoder> blit = [cmd blitCommandEncoder];
                    assert(data && blit);
                    [blit fillBuffer:data range:NSMakeRange(0, data.length) value:i];
                    [blit endEncoding];
                } else if (!noop) {
                    assert([r encode:cmd
                                into:target
                              offset:offset
                               scene:0
                          generation:0
                                slot:i % SLOTS
                                mode:mode]);
                }
                [cmd commit];
                [cmd waitUntilCompleted];
                assert(cmd.status == MTLCommandBufferStatusCompleted);
            }
        }
        if (!i) sample(trial, path, "first", gpu, backend);
    }
    // Keep all resources and the target live across the queue-only release.
    usleep(100000);
    sample(trial, path, "warm", gpu, backend);
    @autoreleasepool {
        if (modern) {
            if (@available(macOS 26.0, *)) ((MetalFour *)backend)->commands = nil;
        } else
            r->queue = nil;
    }
    usleep(100000);
    sample(trial, path, "released", gpu, backend);
    assert(r && (noop || (transfer ? data != nil : target != nil)));
}

int main(int argc, const char **argv) {
    if (argc != 3) return 2;
    @autoreleasepool {
        measure(atoi(argv[1]), argv[2]);
    }
}
