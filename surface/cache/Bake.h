#pragma once
#import "Renderer.h"
#include <assert.h>

// Offscreen comparison. Reuse Dream's map dispatch ABI for every kernel.
// A private source needs a copy. No setup work is included in a hot pass.
enum Storage { Words, Tiles, Sheet, Optimized };

static void bake(Renderer *r, id<MTLLibrary> lib, enum Storage method) {
    @autoreleasepool {
        assert(r->mode == GlideMap && r->sceneCount == 1);
        unsigned w = r->width, groups = (w + 31) / 32;
        NSUInteger count = groups * PERIOD;
        id<MTLDevice> device = r->device;
        id<MTLCommandQueue> queue = r->queue;
        MTLTextureDescriptor *desc =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:w
                                                              height:PERIOD + 1
                                                           mipmapped:NO];
        desc.storageMode = MTLStorageModeShared;
        desc.usage = MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead;
        id<MTLTexture> image = [device newTextureWithDescriptor:desc];
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        assert(image && [r encode:cmd into:image offset:0 scene:0 generation:0 slot:0 mode:GlideMap]);
        [cmd commit];
        [cmd waitUntilCompleted];
        assert(cmd.status == MTLCommandBufferStatusCompleted);
        bool tiles = method == Tiles;
        if (method == Sheet || method == Optimized) {
            if (method == Optimized) {
                desc.storageMode = MTLStorageModePrivate;
                desc.usage = MTLTextureUsageShaderRead;
                desc.allowGPUOptimizedContents = YES;
                r->atlas = [device newTextureWithDescriptor:desc];
                assert(r->atlas);
                cmd = [queue commandBuffer];
                id<MTLBlitCommandEncoder> encoder = [cmd blitCommandEncoder];
                [encoder copyFromTexture:image toTexture:r->atlas];
                [encoder optimizeContentsForGPUAccess:r->atlas];
                [encoder endEncoding];
                [cmd commit];
                [cmd waitUntilCompleted];
                assert(cmd.status == MTLCommandBufferStatusCompleted);
            } else
                r->atlas = image;
            // Both Dream backends bind a non-null source buffer at index 1.
            // A plain sheet has no directory, so retain a single dummy entry.
            r->scenes[0] = [device newBufferWithLength:16 options:MTLResourceStorageModeShared];
        } else {
            // A solid group has alpha 255. An index has its high bit clear.
            // For hardware linear interpolation, keep two rows together.
            uint32_t *raw = malloc((size_t)w * (PERIOD + 1) * 4);
            assert(raw);
            [image getBytes:raw
                bytesPerRow:w * 4
                 fromRegion:MTLRegionMake2D(0, 0, w, PERIOD + 1)
                mipmapLevel:0];
            size_t cellCount = 0;
            uint32_t *map = malloc(count * 4);
            assert(map);
            for (unsigned y = 0; y < PERIOD; ++y)
                for (unsigned x = 0; x < w; x += 32) {
                    const uint32_t *pix = raw + w * y + x;
                    unsigned n = MIN(32, w - x);
                    bool solid = true;
                    for (unsigned q = 0; q < n; ++q)
                        if (pix[q] != pix[0] || (tiles && pix[w + q] != pix[0])) {
                            solid = false;
                            break;
                        }
                    assert(pix[0] >> 24 == 255);
                    map[groups * y + x / 32] = solid ? pix[0] : (uint32_t)cellCount++;
                }
            id<MTLBuffer> table = [device newBufferWithLength:4 * (count + (tiles ? 0 : cellCount * 32))
                                                      options:MTLResourceStorageModeShared];
            assert(table);
            uint32_t *dest = table.contents;
            unsigned h = (unsigned)((cellCount + 63) / 64) * 2;
            uint32_t *plane = tiles ? calloc(h * 2048, 4) : NULL;
            assert(!tiles || (plane && h <= 16384));
            for (unsigned y = 0; y < PERIOD; ++y)
                for (unsigned x = 0; x < w; x += 32) {
                    const uint32_t *pix = raw + w * y + x;
                    unsigned j = groups * y + x / 32;
                    uint32_t idx = map[j];
                    dest[j] = idx;
                    if (idx >> 31) continue;
                    unsigned n = MIN(32, w - x);
                    if (tiles) {
                        uint32_t *a = plane + (idx / 64) * 4096 + (idx % 64) * 32;
                        memcpy(a, pix, n * 4);
                        memcpy(a + 2048, pix + w, n * 4);
                    } else {
                        dest[j] = (uint32_t)(count + idx * 32);
                        memcpy(dest + dest[j], pix, n * 4);
                    }
                }
            if (tiles) {
                desc.width = 2048;
                desc.height = h;
                desc.usage = MTLTextureUsageShaderRead;
                id<MTLTexture> tex = [device newTextureWithDescriptor:desc];
                assert(tex);
                [tex replaceRegion:MTLRegionMake2D(0, 0, 2048, h)
                       mipmapLevel:0
                         withBytes:plane
                       bytesPerRow:8192];
                r->atlas = tex;
                free(plane);
            }
            r->scenes[0] = table;
            free(map);
            free(raw);
        }
        NSError *err = nil;
        NSString *kernel = method >= Sheet ? @"bakedStrip" : tiles ? @"bakedTiles" : @"bakedWords";
        r->compute = [device newComputePipelineStateWithFunction:[lib newFunctionWithName:kernel] error:&err];
        assert(r->compute && r->scenes[0]);
        r->resourceBytes = r->scenes[0].allocatedSize +
                           (r->atlas.buffer ? r->atlas.buffer.allocatedSize : r->atlas.allocatedSize);
    }
}
