#pragma once
#import "DMDictionary.h"
// Called once on a worker. The renderer and its input resources remain
// alive until the synchronous index construction returns.
static void cpuRows(Renderer *r) {
    id<MTLBuffer> table = r->scenes[0];
    id<MTLTexture> masks = r->atlas;
    assert(table.storageMode == MTLStorageModeShared && masks.pixelFormat == MTLPixelFormatR8Unorm &&
           masks.storageMode == MTLStorageModeShared && masks.width == MaskWidth &&
           masks.height <= MaxMaskHeight);
    uint8_t fallback[MaskWidth * MaxMaskHeight];
    const uint8_t *pixels = fallback;
    size_t stride = MaskWidth, bytes = sizeof(fallback);
    if (masks.buffer) {
        assert(masks.buffer.contents && masks.bufferOffset < masks.buffer.length);
        pixels = (const uint8_t *)masks.buffer.contents + masks.bufferOffset;
        stride = masks.bufferBytesPerRow;
        bytes = masks.buffer.length - masks.bufferOffset;
    } else {
        [masks getBytes:fallback
            bytesPerRow:MaskWidth
             fromRegion:MTLRegionMake2D(0, 0, MaskWidth, masks.height)
            mipmapLevel:0];
    }
    DMSourceRows rows;
    assert(dmSourceRows(&rows, table.contents, table.length, W, pixels, stride, bytes, (unsigned)masks.height));
    NSUInteger height = version == 'T' ? 2 : PERIOD;
    NSUInteger align = [device minimumLinearTextureAlignmentForPixelFormat:MTLPixelFormatBGRA8Unorm];
    assert(align && !(align % 4) && align <= 65536);
    size_t pitch = (W * 4 + align - 1) / align * align;
    id<MTLBuffer> b = [device newBufferWithLength:pitch * height options:MTLResourceStorageModeShared];
    assert(b.contents && b.allocatedSize <= 32u * 1024 * 1024);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:height
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> t = [b newTextureWithDescriptor:d offset:0 bytesPerRow:pitch];
    assert(t);
    dmTraceStage("encoded");
    if (version != 'T')
        for (unsigned y = 0; y < height; y++)
            assert(dmDecodeRow(&rows, y, (uint32_t *)((char *)b.contents + y * pitch), W));
    dmTraceStage("painted");
    setupPatches(nil, t, version == 'T' ? &rows : NULL);
}

// Isolated first GPU reader. The measured producer has already traversed
// every coordinate. Lease the final bank until the blit retires.
static double firstGPURead(uint32_t q) {
    id<MTLCommandQueue> reader = [device newCommandQueueWithMaxCommandBufferCount:1];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:H
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModePrivate;
    d.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> dest = [device newTextureWithDescriptor:d];
    id<MTLTexture> src = [patches acquire:q slot:0];
    assert(src == target && dest && reader);
    id<MTLCommandBuffer> cb = [reader commandBuffer];
    id<MTLBlitCommandEncoder> e = [cb blitCommandEncoder];
    assert(cb && e);
    [e copyFromTexture:src toTexture:dest];
    [e endEncoding];
    assert([patches releaseSlot:0 reader:cb] && !patches.available);
    dmTraceStage("reader");
    [cb commit];
    [cb waitUntilCompleted];
    assert(cb.status == MTLCommandBufferStatusCompleted && patches.available == 1);
    double delta = cb.GPUEndTime - cb.GPUStartTime;
    assert(delta > 0);
    return delta;
}
