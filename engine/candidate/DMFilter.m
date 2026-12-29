#import "DMFilter.h"
#import "scroll.h"

static inline size_t dmHandle(id object) {
    return (size_t)(__bridge void *)object;
}

@implementation DMFilter {
    id<MTLComputePipelineState> _function;
}
- (instancetype)initWithLibrary:(id<MTLLibrary>)library {
    self = [super init];
    if (!self || !library) return nil;
    id<MTLFunction> kernel = [library newFunctionWithName:@"dmWrite"];
    if (!kernel) return nil;
    _function = [library.device newComputePipelineStateWithFunction:kernel error:NULL];
    if (!_function || _function.maxTotalThreadsPerThreadgroup < 128) return nil;
    return self;
}
- (BOOL)encode:(DMPage *)page
        target:(id<MTLTexture>)target
           q16:(uint32_t)y
      inverted:(BOOL)flip
       command:(id<MTLCommandBuffer>)cmd {
    if (!page || page.mappingBytes || cmd.device != _function.device || page.device != cmd.device ||
        target.device != page.device || target == page.texture || target.framebufferOnly ||
        target.textureType != MTLTextureType2D || target.pixelFormat != MTLPixelFormatBGRA8Unorm ||
        target.storageMode == MTLStorageModeMemoryless ||
        (target.usage && !(target.usage & MTLTextureUsageShaderWrite)) || target.width != page.width ||
        target.height > page.period || (y >> 16) >= page.period)
        return NO;
    id<MTLComputeCommandEncoder> e = [cmd computeCommandEncoder];
    if (!e) return NO;
    ScrollView v = {(uint32_t)page.width, (uint32_t)target.height, y,
                    (uint32_t)page.period | (flip ? 0x80000000u : 0u)};
    scroll_compute(dmHandle(e), dmHandle(_function), dmHandle(page.texture), dmHandle(target), v);
    return YES;
}
@end
