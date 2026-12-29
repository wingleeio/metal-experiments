// Readback only. Never run a fence or semaphore on a display callback.
#import "Metal4.h"
#include <assert.h>
#include <stdio.h>

static void render(Renderer *r, id four, id<MTLTexture> out, unsigned y, unsigned scene, unsigned slot,
                   uint8_t *bytes) {
    @autoreleasepool {
        if (four) {
            if (@available(macOS 26, *)) {
                MetalFour *backend = four;
                assert([backend encode:out offset:y scene:scene slot:slot]);
                dispatch_semaphore_t done = dispatch_semaphore_create(0);
                MTL4CommitOptions *opts = [MTL4CommitOptions new];
                [opts addFeedbackHandler:^(id<MTL4CommitFeedback> result) {
                    assert(!result.error);
                    dispatch_semaphore_signal(done);
                }];
                id<MTL4CommandBuffer> list[] = {backend->buffers[slot]};
                [backend->commands commit:list count:1 options:opts];
                assert(!dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC)));
            } else
                abort();
        } else {
            id<MTLCommandBuffer> command = [r->queue commandBuffer];
            assert([r encode:command into:out offset:y scene:scene generation:0 slot:slot mode:r->mode]);
            [command commit];
            [command waitUntilCompleted];
            assert(command.status == MTLCommandBufferStatusCompleted);
        }
        [out getBytes:bytes
            bytesPerRow:r->width * 4
             fromRegion:MTLRegionMake2D(0, 0, r->width, r->height)
            mipmapLevel:0];
    }
}

static void sizeCheck(unsigned width, unsigned height) API_AVAILABLE(macos(26));
static void sizeCheck(unsigned width, unsigned height) {
    @autoreleasepool {
        Renderer *original = [[Renderer alloc] initWithWidth:width
                                                      height:height
                                                        mode:GlideLinear
                                                      scenes:1
                                                      verify:NO];
        Renderer *r = [[Renderer alloc] initWithWidth:width
                                               height:height
                                                 mode:GlideMap
                                               scenes:SCENES
                                               verify:NO];
        assert(r->sharedMap && r->paintMap && r->paintMap->count && r->sceneCount == SCENES);
        size_t n = (size_t)width * height * 4;
        uint8_t *a = malloc(n), *b = malloc(n), *saved = malloc(n);
        assert(a && b && saved);
        MTLTextureDescriptor *d =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:width
                                                              height:height
                                                           mipmapped:NO];
        d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderWrite;
        d.storageMode = MTLStorageModeShared;
        id<MTLTexture> out = [r->device newTextureWithDescriptor:d];
        MetalFour *backend = [[MetalFour alloc] initWithRenderer:r layer:nil];
        assert(backend && out);
        [backend->resources addAllocation:out];
        [backend->resources commit];
        LookupColors snapshots[SCENES];
        for (unsigned i = 0; i < SCENES; ++i) {
            assert(r->scenes[i].length == sizeof(LookupColors));
            memcpy(&snapshots[i], r->scenes[i].contents, sizeof(LookupColors));
        }
        assert(![r prepareScene:SCENES generation:1]);
        // Reject a revision whose shape differs, leaving every slot intact.
        r->paintMap->shape[0].w--;
        assert(![r prepareScene:0 generation:1]);
        r->paintMap->shape[0].w++;
        assert(!memcmp(&snapshots[0], r->scenes[0].contents, sizeof(LookupColors)));
        unsigned positions[] = {
            0, 1, 95, 96, 3071, 3071 | (32768u << 16), 6 | (100u << 16), 1440u | (52123u << 16)};
        uint64_t total = 0, changed = 0;
        for (unsigned generation = 0; generation < 12; generation++) {
            unsigned scene = generation % SCENES;
            assert([original prepareScene:0 generation:generation]);
            assert([r prepareScene:scene generation:generation]);
            for (unsigned j = 0; j < SCENES; j++)
                if (j != scene) assert(!memcmp(&snapshots[j], r->scenes[j].contents, sizeof(LookupColors)));
            memcpy(&snapshots[scene], r->scenes[scene].contents, sizeof(LookupColors));
            for (unsigned index = 0; index < sizeof(positions) / sizeof(unsigned); index++) {
                unsigned y = positions[index], slot = index % SLOTS;
                render(original, nil, out, y, 0, slot, a);
                if (index == 0) {
                    if (generation > 0) {
                        assert(memcmp(a, saved, n));
                        for (size_t i = 0; i < n; ++i)
                            changed += saved[i] != a[i];
                    }
                    memcpy(saved, a, n);
                }
                for (unsigned modern = 0; modern < 2; ++modern) {
                    render(r, modern ? backend : nil, out, y, scene, slot, b);
                    if (memcmp(a, b, n)) {
                        fprintf(stderr, "Difference at width %u generation %u offset %u API %u\n", width,
                                generation, y, modern);
                        exit(1);
                    }
                    total += n;
                }
            }
        }
        assert(changed > 0 && atomic_load(&r->recolors) == 11);
        printf("%u,%u,12,8,%lu,%lu,%lu,%llu,%llu\n", width, height, (unsigned long)r->sharedMap.length,
               (unsigned long)r->scenes[0].length, (unsigned long)r->resourceBytes, total, changed);
        free(a);
        free(b);
        free(saved);
    }
}

int main(void) {
    if (@available(macOS 26, *)) {
        puts("width,height,generations,positions,map_bytes,slot_bytes,resource_bytes,compared_bytes,changed_"
             "bytes");
        sizeCheck(800, 127);
        sizeCheck(1440, 900);
        sizeCheck(1531, 961);
        return 0;
    }
    return 2;
}
