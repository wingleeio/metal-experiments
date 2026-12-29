#import "DMViews.h"
#import "scroll.h"

static inline size_t bridgeView(id o) {
    return (size_t)(__bridge void *)o;
}

@implementation DMViews {
    id<MTLTexture> __strong *_windows;
    NSUInteger _period;
    uint32_t _cycle, _top;
}

- (instancetype)initWithPage:(DMPage *)source
                      height:(NSUInteger)height
                    inverted:(BOOL)flip
                     library:(id<MTLLibrary>)library
                    maxViews:(NSUInteger)limit
                    maxBytes:(NSUInteger)budget {
    if (!source || !library || source.mappingBytes || !height || height > source.period ||
        source.period > limit || source.device != library.device)
        return nil;
    id<MTLFunction> fn = [library newFunctionWithName:@"dmPrepareViews"];
    if (!fn) return nil;
    id<MTLComputePipelineState> kernel = [library.device newComputePipelineStateWithFunction:fn error:NULL];
    if (!kernel) return nil;
    return [self initWithWidth:source.width
                        period:source.period
                        height:height
                      inverted:flip
                         queue:[source.device newCommandQueue]
                      maxViews:limit
                      maxBytes:budget
                         paint:^BOOL(id<MTLCommandBuffer> cmd, id<MTLTexture> page) {
                             id<MTLComputeCommandEncoder> e = [cmd computeCommandEncoder];
                             if (!e) return NO;
                             ScrollView v = {(uint32_t)source.width, (uint32_t)page.height,
                                             (uint32_t)source.period, flip ? 1u : 0u};
                             scroll_compute(bridgeView(e), bridgeView(kernel), bridgeView(source.texture),
                                            bridgeView(page), v);
                             return YES;
                         }];
}

- (instancetype)initWithWidth:(NSUInteger)width
                       period:(NSUInteger)period
                       height:(NSUInteger)height
                     inverted:(BOOL)flip
                        queue:(id<MTLCommandQueue>)queue
                     maxViews:(NSUInteger)limit
                     maxBytes:(NSUInteger)budget
                        paint:(BOOL (^)(id<MTLCommandBuffer>, id<MTLTexture>))paint {
    self = [super init];
    if (!self || !queue || !paint || !width || width > 16384 || !period || period >= 16384 || !height ||
        height > period || period > limit)
        return nil;
    id<MTLDevice> device = queue.device;
    MTLPixelFormat format = MTLPixelFormatBGRA8Unorm;
    NSUInteger align = [device minimumLinearTextureAlignmentForPixelFormat:format];
    if (!device.hasUnifiedMemory || !align || align > 65536) return nil;
    _height = height;
    _period = period;
    _inverted = flip;
    _cycle = (uint32_t)_period << 16;
    _top = (uint32_t)(_period - height) << 16;
    NSUInteger lines = _period + MAX((NSUInteger)1, height - 1);
    NSUInteger stride = (4 * width + align - 1) / align * align;
    if (lines > 16384 || stride > MIN(device.maxBufferLength, budget) / lines) return nil;

    id<MTLBuffer> pixels = [device newBufferWithLength:lines * stride options:MTLResourceStorageModeShared];
    if (!pixels || pixels.allocatedSize > budget) return nil;
    _bufferBytes = pixels.allocatedSize;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                                                                                 width:width
                                                                                height:lines
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead;
    id<MTLTexture> page = [pixels newTextureWithDescriptor:d offset:0 bytesPerRow:stride];
    if (!page) return nil;
    @autoreleasepool {
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        if (!cmd || !paint(cmd, page)) return nil;
        [cmd commit];
        // Worker only. The aliases cannot be read until this write finishes.
        [cmd waitUntilCompleted];
        if (cmd.status != MTLCommandBufferStatusCompleted) return nil;
        _prepareGPUSeconds = cmd.GPUEndTime - cmd.GPUStartTime;
    }

    _filteredPage = [DMPage pageWithTexture:page period:_period];
    if (!_filteredPage) return nil;
    d.height = height;
    d.usage = MTLTextureUsageShaderRead;
    _windows = (id<MTLTexture> __strong *)calloc(_period, sizeof(*_windows));
    if (!_windows) return nil;
    for (NSUInteger row = 0; row < _period; row++) {
        @autoreleasepool {
            _windows[row] = [pixels newTextureWithDescriptor:d offset:stride * row bytesPerRow:stride];
            if (!_windows[row]) return nil;
        }
    }
    return self;
}

- (void)dealloc {
    if (!_windows) return;
    for (NSUInteger i = 0; i < _period; ++i)
        _windows[i] = nil;
    free(_windows);
}

- (uint32_t)offsetFor:(uint32_t)y {
    if (y >= _cycle) return UINT32_MAX;
    if (!_inverted) return y;
    // One subtraction in Q16 also reverses the fractional weights.
    return _top >= y ? _top - y : (_cycle - y) + _top;
}

- (id<MTLTexture>)viewAt:(uint32_t)y {
    if ((y & 65535u) || y >= _cycle) return nil;
    return _windows[[self offsetFor:y] >> 16];
}
@end
