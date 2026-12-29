// Offscreen diagnostic only. Counter availability on this task, never another app.
// Batches deliberately wait for completion. This file is not linked into the presenter.
#import "Renderer.h"
#import <mach/mach.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>

static bool readTaskGPU(uint64_t *value) {
    task_power_info_v2_data_t state = {0};
    mach_msg_type_number_t n = TASK_POWER_INFO_V2_COUNT;
    kern_return_t result = task_info(mach_task_self(), TASK_POWER_INFO_V2, (task_info_t)&state, &n);
    if (result != KERN_SUCCESS || n < TASK_POWER_INFO_V2_COUNT_OLD) return false;
    *value = state.gpu_energy.task_gpu_utilisation;
    return true;
}

enum { Width = 1531, Height = 961, Passes = 16, Batches = 60 };

static double batch(Renderer *renderer, id<MTLTexture> target, unsigned start) {
    @autoreleasepool {
        id<MTLCommandBuffer> commands = [renderer->queue commandBuffer];
        for (unsigned i = start; i < start + Passes; i++) {
            uint32_t offset = (53u * i) % PERIOD | ((1u + (i * 3983u) % 65535u) << 16);
            if (![renderer encode:commands
                             into:target
                           offset:offset
                            scene:0
                       generation:0
                             slot:0
                             mode:renderer->mode])
                abort();
        }
        [commands commit];
        [commands waitUntilCompleted];
        if (commands.status != MTLCommandBufferStatusCompleted || commands.GPUStartTime <= 0 ||
            commands.GPUEndTime <= commands.GPUStartTime)
            abort();
        return commands.GPUEndTime - commands.GPUStartTime;
    }
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) return 2;
        unsigned timestamps = 0, other = 0;
        for (id<MTLCounterSet> set in device.counterSets) {
            if ([set.name isEqualToString:MTLCommonCounterSetTimestamp])
                ++timestamps;
            else
                ++other;
        }
        Renderer *paths[2];
        id<MTLTexture> targets[2];
        for (int i = 0; i < 2; i++) {
            paths[i] = [[Renderer alloc] initWithWidth:Width
                                                height:Height
                                                  mode:i ? GlideMap : GlideLinear
                                                scenes:1
                                                verify:NO
                                                 cards:YES];
            MTLTextureDescriptor *desc =
                [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                   width:Width
                                                                  height:Height
                                                               mipmapped:NO];
            desc.storageMode = MTLStorageModePrivate;
            desc.usage = i ? MTLTextureUsageShaderWrite : MTLTextureUsageRenderTarget;
            targets[i] = [device newTextureWithDescriptor:desc];
            if (!targets[i] || !paths[i] || paths[i]->device.registryID != device.registryID) return 3;
            batch(paths[i], targets[i], 0);
        }
        puts("device,block,path,passes,metal_ms,read_ok,task_delta,timestamp_sets,other_sets");
        const int order[] = {-1, 0, 1, -1, 1, 0, -1};
        for (unsigned j = 0; j < sizeof(order) / sizeof(*order); j++) {
            const int i = order[j];
            double metal = 0;
            uint64_t a = 0, b = 0;
            bool ok = readTaskGPU(&a);
            if (i < 0) {
                usleep(120000);
            } else {
                for (unsigned k = 0; k < Batches; k++)
                    metal += batch(paths[i], targets[i], k * Passes);
            }
            ok = readTaskGPU(&b) && ok && b >= a;
            printf("%s,%u,%s,%d,%.6f,%d,", device.name.UTF8String, j + 1,
                   i < 0 ? "idle"
                   : i   ? "map"
                         : "linear",
                   i < 0 ? 0 : Batches * Passes, metal * 1e3, ok);
            if (ok) printf("%llu", b - a);
            printf(",%u,%u\n", timestamps, other);
        }
    }
    return 0;
}
