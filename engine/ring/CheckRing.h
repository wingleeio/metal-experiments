#pragma once
#import "DMRingPage.h"
// The independent checker provides nonuniform BGRA rows in raster,
// including alpha. Use a real Metal reader for every case, before reuse.
static void verifyRing(DMViews *prepared, id<MTLCommandQueue> queue, BOOL flip, unsigned height) {
    assert(![[DMRingPage alloc] initWithPaint:prepared.filteredPage.texture
                                       period:P
                                       height:height
                                     inverted:flip
                                        count:1
                                     maxViews:height
                                     maxBytes:1]);
    assert(![[DMRingPage alloc] initWithPaint:prepared.filteredPage.texture
                                       period:P
                                       height:height
                                     inverted:flip
                                        count:1
                                     maxViews:height - 1
                                     maxBytes:1 << 20]);
    DMRingPage *e = [[DMRingPage alloc] initWithPaint:prepared.filteredPage.texture
                                               period:P
                                               height:height
                                             inverted:flip
                                                count:1
                                             maxViews:height
                                             maxBytes:1 << 20];
    assert(e && e.count == 1 && e.available == 1 && ![e acquire:P << 16 slot:0] && ![e acquire:0 slot:1]);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:height
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    id<MTLTexture> readback = [queue.device newTextureWithDescriptor:d];
    assert(readback);
    const uint16_t weights[] = {0, 1, 32768, 12345, 65535, 65534, 0};
    for (unsigned x = 0; x < P; x++)
        for (unsigned j = 0; j < 7; j++)
            @autoreleasepool {
                unsigned row = (x + j * 3) % P, f = weights[j];
                id<MTLTexture> texture = [e acquire:(row << 16) | f slot:0];
                assert(texture && ![e acquire:0 slot:0] && !e.available);
                id<MTLCommandBuffer> reader = [queue commandBuffer];
                id<MTLBlitCommandEncoder> copy = [reader blitCommandEncoder];
                assert(reader && copy);
                [copy copyFromTexture:texture toTexture:readback];
                [copy endEncoding];
                assert([e releaseSlot:0 reader:reader]);
                assert(!e.available && ![e acquire:0 slot:0] && ![e releaseSlot:0 reader:nil]);
                [reader commit];
                [reader waitUntilCompleted];
                assert(reader.status == MTLCommandBufferStatusCompleted && e.available == 1);
                uint8_t got[P][W][4];
                [readback getBytes:got
                       bytesPerRow:4 * W
                        fromRegion:MTLRegionMake2D(0, 0, W, height)
                       mipmapLevel:0];
                for (unsigned y = 0; y < height; y++)
                    for (unsigned z = 0; z < W; z++)
                        for (unsigned c = 0; c < 4; c++) {
                            unsigned i = (row + (flip ? height - 1 - y : y)) % P;
                            unsigned expected =
                                (raster[i][z][c] * (65536u - f) + raster[(i + 1) % P][z][c] * f + 32768u) >> 16;
                            assert(got[y][z][c] == expected);
                        }
            }
}
