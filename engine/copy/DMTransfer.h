#pragma once
#import "DMFilter.h"
NS_ASSUME_NONNULL_BEGIN
typedef NS_ENUM(unsigned, DMTransferKind) {
    DMTransferDeclined,
    DMTransferCompute,
    DMTransferOneCopy,
    DMTransferTwoCopies
};

// The final destination is shader-writable and independent of the source.
// Keep the source immutable and retain the destination until its reader
// finishes. Use q in consumer order. The last source row repeats row zero.
// The command must have no open encoder. This never commits or waits.
static inline DMTransferKind dmTransfer(DMFilter *filter, DMPage *page, id<MTLTexture> target, uint32_t q,
                                        BOOL preferCopies, id<MTLCommandBuffer> command) {
    if (!filter || !page || !target || !command) return DMTransferDeclined;
    if (!preferCopies || (q & 65535u))
        return [filter encode:page target:target q16:q inverted:NO command:command] ? DMTransferCompute
                                                                                    : DMTransferDeclined;

    NSUInteger top = q >> 16;
    id<MTLTexture> src = page.texture;
    if (page.mappingBytes || top >= page.period || src.framebufferOnly ||
        src.storageMode == MTLStorageModeMemoryless || page.device != command.device ||
        target.device != page.device || target.framebufferOnly ||
        target.storageMode == MTLStorageModeMemoryless || target.textureType != MTLTextureType2D ||
        target.pixelFormat != MTLPixelFormatBGRA8Unorm || target.width != page.width ||
        target.height > page.period || (target.usage && !(target.usage & MTLTextureUsageShaderWrite)) ||
        src == target || (src.buffer && src.buffer == target.buffer))
        return DMTransferDeclined;
    id<MTLBlitCommandEncoder> enc = [command blitCommandEncoder];
    if (!enc) return DMTransferDeclined;
    NSUInteger h = target.height, first = MIN(h, page.period - top);
    [enc copyFromTexture:src
              sourceSlice:0
              sourceLevel:0
             sourceOrigin:MTLOriginMake(0, top, 0)
               sourceSize:MTLSizeMake(page.width, first, 1)
                toTexture:target
         destinationSlice:0
         destinationLevel:0
        destinationOrigin:MTLOriginMake(0, 0, 0)];
    if (first < h) {
        [enc copyFromTexture:src
                  sourceSlice:0
                  sourceLevel:0
                 sourceOrigin:MTLOriginMake(0, 0, 0)
                   sourceSize:MTLSizeMake(page.width, h - first, 1)
                    toTexture:target
             destinationSlice:0
             destinationLevel:0
            destinationOrigin:MTLOriginMake(0, first, 0)];
    }
    [enc endEncoding];
    return first == h ? DMTransferOneCopy : DMTransferTwoCopies;
}
NS_ASSUME_NONNULL_END
