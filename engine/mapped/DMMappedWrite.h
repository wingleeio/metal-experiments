#pragma once
#import <Metal/Metal.h>
#include <string.h>

// Build on a worker. The caller retains both the texture and its buffer.
// A successful write replaces every BGRA8 pixel in an independent texture.
static inline id<MTLTexture> dmNewMappedDestination(id<MTLDevice> gpu, NSUInteger width, NSUInteger height,
                                                    NSUInteger budget) {
    if (!gpu.hasUnifiedMemory || !width || !height || width > 16384 || height > 16384) return nil;
    const MTLPixelFormat format = MTLPixelFormatBGRA8Unorm;
    NSUInteger alignment = [gpu minimumLinearTextureAlignmentForPixelFormat:format];
    if (!alignment || alignment > 65536 || alignment % 4) return nil;
    NSUInteger pitch = (4 * width + alignment - 1) / alignment * alignment;
    if (height > MIN(gpu.maxBufferLength, budget) / pitch) return nil;
    id<MTLBuffer> b = [gpu newBufferWithLength:pitch * height options:MTLResourceStorageModeShared];
    if (!b.contents || b.allocatedSize > budget) return nil;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                                                                                 width:width
                                                                                height:height
                                                                             mipmapped:NO];
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    d.storageMode = MTLStorageModeShared;
    return [b newTextureWithDescriptor:d offset:0 bytesPerRow:pitch];
}

// The two allocations must be disjoint. The owner holds both leases for
// the entire synchronous copy, including the last row and any padding.
// The caller must exclude concurrent GPU access and finish any prior write.
static inline bool dmReplaceMappedViewport(id<MTLTexture> input, id<MTLTexture> output) {
    if (!input || !output || input.device != output.device || input.textureType != MTLTextureType2D ||
        output.textureType != MTLTextureType2D || input.pixelFormat != MTLPixelFormatBGRA8Unorm ||
        output.pixelFormat != input.pixelFormat || input.width != output.width || input.height != output.height)
        return false;
    id<MTLBuffer> a = input.buffer, b = output.buffer;
    NSUInteger p = input.bufferBytesPerRow, h = input.height, u = input.bufferOffset, v = output.bufferOffset;
    if (!p || p < 4 * input.width || !h || a == b || !a || !b || u > a.length || v > b.length ||
        a.storageMode != MTLStorageModeShared || b.storageMode != MTLStorageModeShared ||
        p != output.bufferBytesPerRow || h > (a.length - u)/p || h > (b.length - v)/p) return false;
    const uint8_t *src = a.contents;
    uint8_t *dst = b.contents;
    if (!src || !dst) return false;
    memcpy(dst + v, src + u, h * p);
    return true;
}
