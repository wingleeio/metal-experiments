#import "DMWake.h"
#include <dispatch/dispatch.h>
#include <stdatomic.h>
#include <string.h>
#include <limits.h>

// Internal accessor implemented by DMPage. Only immutable memory is shared.
@interface DMPage (DMWakeMap)
@property(nonatomic, readonly, nullable) id<MTLBuffer> mapping;
@end

static NSUInteger rowStride(id<MTLDevice> device, NSUInteger width) {
    NSUInteger a = [device minimumLinearTextureAlignmentForPixelFormat:MTLPixelFormatBGRA8Unorm];
    if (!a || a > (1u << 16)) return 0;
    a = MAX(a, 256u);
    return (4 * width + a - 1) / a * a;
}

@interface DMWakePage ()
@property(nonatomic, readonly) const uint8_t *pixels;
@property(nonatomic, readonly) const uint16_t *map;
@property(nonatomic, readonly) NSUInteger stride;
@property(nonatomic, readonly) NSUInteger storedWidth;
@end

@implementation DMWakePage {
    id<MTLBuffer> _copy;
}
- (instancetype)initWithPage:(DMPage *)page queue:(id<MTLCommandQueue>)queue {
    self = [super init];
    if (!self || !page || queue.device != page.device) return nil;
    _page = page;
    _storedWidth = page.texture.width;
    _stride = rowStride(page.device, _storedWidth);
    _map = page.mapping.contents;
    if (!_stride || (page.mappingBytes && !_map)) return nil;
    NSUInteger lines = _map ? page.texture.height : page.period + 1;
    if (lines > 16384 || lines < 2 || _stride > page.device.maxBufferLength / lines) return nil;
    _copy = [page.device newBufferWithLength:_stride * lines options:MTLResourceStorageModeShared];
    _pixels = _copy.contents;
    if (!_copy || !_pixels) return nil;
    _extraBytes = _copy.allocatedSize;
    @autoreleasepool {
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLBlitCommandEncoder> b = [cmd blitCommandEncoder];
        if (!b) return nil;
        [b copyFromTexture:page.texture
                         sourceSlice:0
                         sourceLevel:0
                        sourceOrigin:MTLOriginMake(0, 0, 0)
                          sourceSize:MTLSizeMake(_storedWidth, lines, 1)
                            toBuffer:_copy
                   destinationOffset:0
              destinationBytesPerRow:_stride
            destinationBytesPerImage:_stride * lines];
        [b endEncoding];
        [cmd commit];
        // Capture is one-time setup on a worker. Never called by fillFrom:.
        [cmd waitUntilCompleted];
        if (cmd.status != MTLCommandBufferStatusCompleted) return nil;
        _captureGPUSeconds = cmd.GPUEndTime - cmd.GPUStartTime;
    }
    return self;
}
@end

// Exact Q16 in BGRA code values. The length need not be a SIMD multiple.
static inline void mixRow(uint8_t *restrict out, const uint8_t *a, const uint8_t *b, unsigned weight,
                          NSUInteger n) {
    for (NSUInteger x = 0; x < n; x++)
        out[x] = (uint8_t)((a[x] * (65536u - weight) + b[x] * weight + 32768u) >> 16);
}

@implementation DMWakeFrame {
    id<MTLBuffer> _linear;
    id<MTLCommandBuffer> _reader;
    uint8_t *_base, *_scratch;
    NSUInteger _stride, _height, _width;
}
- (instancetype)initWithPage:(DMWakePage *)source height:(NSUInteger)height {
    self = [super init];
    DMPage *page = source.page;
    if (!self || !page || !height || height > page.period) return nil;
    _width = page.width;
    _height = height;
    _stride = rowStride(page.device, _width);
    if (!_stride || _stride > page.device.maxBufferLength / height) return nil;
    _linear = [page.device newBufferWithLength:_stride * height options:MTLResourceStorageModeShared];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:_width
                                                                                height:_height
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    _texture = [_linear newTextureWithDescriptor:d offset:0 bytesPerRow:_stride];
    _base = _linear.contents;
    _scratch = malloc(_width * 4);
    if (!_scratch || !_base || !_texture) return nil;
    _extraBytes = _linear.allocatedSize + 4 * _width;
    memset(_base, 0, _stride * height);
    return self;
}
- (void)dealloc {
    free(_scratch);
}
- (BOOL)retireReader {
    if (!_reader) return YES;
    MTLCommandBufferStatus status = _reader.status;
    if (status != MTLCommandBufferStatusCompleted && status != MTLCommandBufferStatusError) return NO;
    _reader = nil;
    return YES;
}
- (BOOL)protectUntil:(id<MTLCommandBuffer>)lastReader {
    if (!lastReader || ![self retireReader]) return NO;
    _reader = lastReader;
    return YES;
}
- (BOOL)fillFrom:(DMWakePage *)source q16:(uint32_t)y inverted:(BOOL)flip {
    DMPage *page = source.page;
    NSUInteger period = page.period, index = y >> 16;
    if (![self retireReader] || index >= period || _width != page.width || _height > period ||
        _texture.device != page.device)
        return NO;
    const uint8_t *pixels = source.pixels;
    const uint16_t *map = source.map;
    NSUInteger stride = source.stride, stored = source.storedWidth;
    unsigned fraction = y & 65535u;
    const uint8_t *previous = NULL;
    unsigned previousKey = UINT_MAX;
    for (NSUInteger j = 0; j < _height; ++j) {
        uint8_t *dest = _base + _stride * (flip ? _height - 1 - j : j);
        unsigned row = map ? map[_width + index] : (unsigned)index;
        unsigned weight = (row & 0x8000u) ? 0 : fraction;
        // The top bit marks pixels whose next source row is identical.
        unsigned key = (row & 0x7fffu) | (weight << 16);
        const uint8_t *a = pixels + (row & 0x7fffu) * stride;
        if (previous && key == previousKey) {
            memcpy(dest, previous, _width * 4);
        } else if (!map) {
            if (weight)
                mixRow(dest, a, a + stride, weight, _width * 4);
            else
                memcpy(dest, a, _width * 4);
        } else {
            if (weight) mixRow(_scratch, a, a + stride, weight, stored * 4);
            const uint8_t *packed = weight ? _scratch : a;
            for (NSUInteger x = 0; x < _width; ++x)
                memcpy(dest + 4 * x, packed + 4 * map[x], 4);
        }
        previousKey = key;
        previous = dest;
        if (++index == period) index = 0;
    }
    return YES;
}
@end

enum { Idle, Starting, Warm, Failed };
@implementation DMWake {
    DMScroll *_renderer;
    DMPage *_page;
    id<MTLTexture> _scratch;
    dispatch_source_t _start;
    atomic_uint _state;
    uint32_t _y;
    BOOL _flip;
    double _startTime, _endTime;
}
- (instancetype)initWithRenderer:(DMScroll *)renderer page:(DMPage *)page scratch:(id<MTLTexture>)scratch {
    self = [super init];
    if (!self || !renderer || !page || !scratch || [renderer commandInSlot:0] || [renderer commandInSlot:1])
        return nil;
    _renderer = renderer;
    _page = page;
    _scratch = scratch;
    atomic_init(&_state, Idle);
    _start = dispatch_source_create(DISPATCH_SOURCE_TYPE_DATA_ADD, 0, 0,
                                    dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0));
    if (!_start) return nil;
    __weak DMWake *weakOwner = self;
    dispatch_source_set_event_handler(_start, ^{
        @autoreleasepool {
            [weakOwner prime];
        }
    });
    dispatch_activate(_start);
    return self;
}
- (void)dealloc {
    if (_start) dispatch_source_cancel(_start);
}
- (void)beginAt:(uint32_t)y inverted:(BOOL)flip {
    // One consumer requests the transition. The worker owns the renderer
    // from this point through the release store in prime.
    if (atomic_load_explicit(&_state, memory_order_acquire) != Idle) return;
    _y = y;
    _flip = flip;
    atomic_store_explicit(&_state, Starting, memory_order_release);
    dispatch_source_merge_data(_start, 1);
}
- (void)prime {
    if (atomic_load_explicit(&_state, memory_order_acquire) != Starting) return;
    id<MTLCommandBuffer> c = nil;
    DMSubmit status = [_renderer tryPage:_page target:_scratch q16:_y inverted:_flip slot:0 command:&c];
    BOOL ok = NO;
    if (status == DMSubmitted) {
        [c waitUntilCompleted];
        ok = c.status == MTLCommandBufferStatusCompleted && [_renderer retireCompleted];
        _startTime = c.GPUStartTime;
        _endTime = c.GPUEndTime;
    }
    _scratch = nil;
    _page = nil;
    atomic_store_explicit(&_state, ok ? Warm : Failed, memory_order_release);
}
- (DMScroll *)readyRenderer {
    return atomic_load_explicit(&_state, memory_order_acquire) == Warm ? _renderer : nil;
}
- (BOOL)failed {
    return atomic_load_explicit(&_state, memory_order_acquire) == Failed;
}
- (double)primeStart {
    return self.readyRenderer ? _startTime : 0;
}
- (double)primeEnd {
    return self.readyRenderer ? _endTime : 0;
}
@end
