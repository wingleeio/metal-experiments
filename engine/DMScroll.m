#import "DMScroll.h"
#import "scroll.h"
#include <stdatomic.h>
_Static_assert(sizeof(ScrollView) == 16, "Expected a four-word Dream viewport");

enum { MaxSide = 16384, SameRow = 0x8000, Ready = 4 };

static BOOL validTexture(id<MTLTexture> t, MTLTextureUsage permission) {
    return t && t.textureType == MTLTextureType2D && t.pixelFormat == MTLPixelFormatBGRA8Unorm &&
           (t.usage == MTLTextureUsageUnknown || (t.usage & permission));
}

static BOOL validCuts(const uint16_t *v, NSUInteger count, NSUInteger bound) {
    if (!v || !count || count > bound || v[0] != 0 || v[count - 1] >= bound) return NO;
    for (NSUInteger n = 1; n < count; ++n)
        if (v[n] <= v[n - 1]) return NO;
    return YES;
}

@interface DMPage ()
@property(nonatomic, readonly, nullable) id<MTLBuffer> mapping;
@end

@implementation DMPage
- (instancetype)initTexture:(id<MTLTexture>)image
                      width:(NSUInteger)w
                     period:(NSUInteger)p
                        map:(id<MTLBuffer>)binding {
    self = [super init];
    if (self) {
        _width = w;
        _period = p;
        _texture = image;
        _device = image.device;
        _mapping = binding;
        _mappingBytes = binding.allocatedSize;
    }
    return self;
}
+ (instancetype)pageWithTexture:(id<MTLTexture>)t period:(NSUInteger)p {
    if (!validTexture(t, MTLTextureUsageShaderRead) || t.framebufferOnly || !t.width || t.width > MaxSide ||
        !p || p >= MaxSide || t.height <= p)
        return nil;
    return [[self alloc] initTexture:t width:t.width period:p map:nil];
}
+ (instancetype)prepareOn:(id<MTLDevice>)device
                    width:(NSUInteger)w
                   period:(NSUInteger)p
                        x:(const uint16_t *)x
                  columns:(NSUInteger)cw
                        y:(const uint16_t *)y
                     rows:(NSUInteger)ch
                    paint:(BOOL (^)(id<MTLCommandBuffer>, id<MTLTexture>))paint
               gpuSeconds:(double *)seconds {
    if (seconds) *seconds = 0;
    if (!device || !paint || !w || w > MaxSide || !p || p >= MaxSide || !validCuts(x, cw, w) ||
        !validCuts(y, ch, p))
        return nil;
    id<MTLBuffer> mapping = [device newBufferWithLength:sizeof(uint16_t) * (w + p)
                                                options:MTLResourceStorageModeShared];
    if (!mapping || !mapping.contents) return nil;
    uint16_t *indices = mapping.contents;
    for (NSUInteger i = 0, k = 0; i < w; ++i) {
        if (k + 1 < cw && i == x[k + 1]) ++k;
        indices[i] = (uint16_t)k;
    }
    for (NSUInteger j = 0, k = 0; j < p; ++j) {
        if (k + 1 < ch && j == y[k + 1]) ++k;
        NSUInteger next = k + 1 == ch ? p : y[k + 1];
        indices[w + j] = (uint16_t)(k | (j + 1 < next ? SameRow : 0));
    }
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:cw
                                                                                height:ch + 1
                                                                             mipmapped:NO];
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    d.storageMode = MTLStorageModePrivate;
    id<MTLTexture> image = [device newTextureWithDescriptor:d];
    if (!image) return nil;
    @autoreleasepool {
        // The single paint owns its own queue. Release both here, after
        // the GPU has finished and before publishing to the draw owner.
        id<MTLCommandQueue> prep = [device newCommandQueue];
        id<MTLCommandBuffer> command = [prep commandBuffer];
        if (!command || !paint(command, image)) return nil;
        [command commit];
        [command waitUntilCompleted];
        if (command.status != MTLCommandBufferStatusCompleted) return nil;
        if (seconds) *seconds = command.GPUEndTime - command.GPUStartTime;
    }
    return [[self alloc] initTexture:image width:w period:p map:mapping];
}
@end

@implementation DMPageFeed {
    DMPage *_pages[3];
    id<MTLDevice> _device;
    atomic_uint _middle;
    unsigned _back, _front;
}

- (instancetype)initWithPage:(DMPage *)page {
    self = [super init];
    if (self) {
        if (!page) return nil;
        _device = page.device;
        _pages[0] = page;
        atomic_init(&_middle, 1u);
        _front = 0;
        _back = 2;
    }
    return self;
}

- (BOOL)publish:(DMPage *)page {
    if (!page || page.device != _device) return NO;
    // Only the producer writes a reference. The previous front becomes
    // writable only after the consumer's release of that slot.
    _pages[_back] = page;
    _back = atomic_exchange_explicit(&_middle, _back | Ready, memory_order_acq_rel) & 3u;
    _pages[_back] = nil;
    return YES;
}

- (DMPage *)latest {
    if (atomic_load_explicit(&_middle, memory_order_acquire) & Ready)
        _front = atomic_exchange_explicit(&_middle, _front, memory_order_acq_rel) & 3u;
    return _pages[_front];
}
@end

static inline size_t bridgeObject(id obj) {
    return (size_t)(__bridge void *)obj;
}

@implementation DMScroll {
    id<MTLCommandQueue> _queue;
    id<MTLRenderPipelineState> _pipeline[2];
    MTLRenderPassDescriptor *_pass[2];
    id<MTLCommandBuffer> _pending[2];
}

- (instancetype)initWithQueue:(id<MTLCommandQueue>)queue
                      library:(id<MTLLibrary>)library
                        error:(NSError **)error {
    self = [super init];
    if (!self || !queue || library.device != queue.device) return nil;
    _queue = queue;
    MTLRenderPipelineDescriptor *p = [MTLRenderPipelineDescriptor new];
    p.vertexFunction = [library newFunctionWithName:@"dmVertex"];
    p.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
    if (!p.vertexFunction) return nil;
    for (unsigned k = 0; k < 2; ++k) {
        p.fragmentFunction = [library newFunctionWithName:k ? @"dmPacked" : @"dmFull"];
        if (!p.fragmentFunction) return nil;
        _pipeline[k] = [queue.device newRenderPipelineStateWithDescriptor:p error:error];
        if (!_pipeline[k]) return nil;
        _pass[k] = [MTLRenderPassDescriptor new];
        MTLRenderPassColorAttachmentDescriptor *color = _pass[k].colorAttachments[0];
        color.loadAction = MTLLoadActionDontCare;
        color.storeAction = MTLStoreActionStore;
    }
    return self;
}

- (id<MTLCommandBuffer>)commandInSlot:(NSUInteger)slot {
    return slot < 2 ? _pending[slot] : nil;
}

- (BOOL)retireCompleted {
    BOOL ok = YES;
    for (unsigned i = 0; i < 2; i++) {
        id<MTLCommandBuffer> c = _pending[i];
        if (!c) continue;
        MTLCommandBufferStatus status = c.status;
        if (status == MTLCommandBufferStatusError) ok = NO;
        if (status == MTLCommandBufferStatusCompleted || status == MTLCommandBufferStatusError)
            _pending[i] = nil;
    }
    return ok;
}

- (DMSubmit)tryPage:(DMPage *)page
             target:(id<MTLTexture>)target
                q16:(uint32_t)y
           inverted:(BOOL)flip
               slot:(NSUInteger)slot
            command:(id<MTLCommandBuffer> *)result {
    if (result) *result = nil;
    if (slot >= 2 || !page || page.device != _queue.device || target.device != page.device ||
        !validTexture(target, MTLTextureUsageRenderTarget) || target == page.texture ||
        target.storageMode == MTLStorageModeMemoryless || target.width != page.width ||
        target.height > page.period || (y >> 16) >= page.period)
        return DMInvalid;

    if (_pending[slot]) {
        MTLCommandBufferStatus status = _pending[slot].status;
        if (status == MTLCommandBufferStatusError) {
            _pending[slot] = nil;
            return DMFailed;
        }
        if (status != MTLCommandBufferStatusCompleted) return DMBusy;
        _pending[slot] = nil;
    }

    id<MTLCommandBuffer> c = [_queue commandBuffer];
    MTLRenderPassColorAttachmentDescriptor *color = _pass[slot].colorAttachments[0];
    color.texture = target;
    id<MTLRenderCommandEncoder> e = [c renderCommandEncoderWithDescriptor:_pass[slot]];
    // Do not hold transient target textures alive after the command.
    color.texture = nil;
    if (!e) return DMFailed;
    id<MTLBuffer> mapping = page.mapping;
    if (mapping) [e setFragmentBuffer:mapping offset:0 atIndex:0];
    ScrollView v = {(uint32_t)page.width, (uint32_t)target.height, y,
                    (uint32_t)page.period | (flip ? 0x80000000u : 0)};
    scroll_encode(bridgeObject(e), bridgeObject(_pipeline[mapping != nil]), bridgeObject(page.texture), 0, v);
    [c commit];
    _pending[slot] = c;
    if (result) *result = c;
    return DMSubmitted;
}
@end
