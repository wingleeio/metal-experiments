#pragma once
#import <Metal/Metal.h>

// Worker-only. Paint exactly one period. A DMRingPage reads both vertical
// neighbors while building its row tables, including the last-to-first
// pair, so no guard pixels or additional Metal views are necessary.
// The byte limit here covers only the temporary paint. The new bank has
// its own limit. Keep the last good generation until both calls succeed.
static inline id<MTLTexture> _Nullable dmOnePaint(id<MTLCommandQueue> _Nonnull queue, NSUInteger width,
                                                  NSUInteger period, NSUInteger maxBytes,
                                                  double *_Nullable gpuSeconds,
                                                  BOOL (^_Nonnull encode)(id<MTLCommandBuffer> _Nonnull,
                                                                          id<MTLTexture> _Nonnull)) {
    if (gpuSeconds) *gpuSeconds = 0;
    if (!queue || !encode || !width || width > 16384 || !period || period > 16384) return nil;
    id<MTLDevice> device = queue.device;
    if (!device.hasUnifiedMemory) return nil;
    const MTLPixelFormat format = MTLPixelFormatBGRA8Unorm;
    NSUInteger alignment = [device minimumLinearTextureAlignmentForPixelFormat:format];
    if (!alignment || alignment > 65536 || alignment % 4) return nil;
    NSUInteger stride = (4 * width + alignment - 1) / alignment * alignment;
    if (period > MIN(maxBytes, device.maxBufferLength) / stride) return nil;
    id<MTLBuffer> pixels = [device newBufferWithLength:stride * period options:MTLResourceStorageModeShared];
    if (!pixels || pixels.allocatedSize > maxBytes) return nil;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                                                                                 width:width
                                                                                height:period
                                                                             mipmapped:NO];
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    d.storageMode = MTLStorageModeShared;
    id<MTLTexture> image = [pixels newTextureWithDescriptor:d offset:0 bytesPerRow:stride];
    if (!image) return nil;
    @autoreleasepool {
        id<MTLCommandBuffer> cb = [queue commandBuffer];
        if (!cb || !encode(cb, image)) return nil;
        [cb commit];
        [cb waitUntilCompleted];
        if (cb.status != MTLCommandBufferStatusCompleted) return nil;
        if (gpuSeconds) *gpuSeconds = cb.GPUEndTime - cb.GPUStartTime;
    }
    return image;
}
