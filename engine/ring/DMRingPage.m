#import "DMRingPage.h"
#include "DMRing.h"

@implementation DMRingPage {
    id<MTLBuffer> _storage[2];
    id<MTLTexture> __strong *_views;
    id<MTLCommandBuffer> _reader[2];
    BOOL _held[2], _inverted;
    NSUInteger _height, _pitch, _length;
    uint32_t _cycle, _top;
    uint32_t *_memory[2];
    DMRows _index;
    DMRing _bank[2];
}
- (instancetype)initWithPaint:(id<MTLTexture>)src
                       period:(NSUInteger)period
                       height:(NSUInteger)height
                     inverted:(BOOL)flip
                        count:(NSUInteger)count
                     maxViews:(NSUInteger)limit
                     maxBytes:(NSUInteger)budget {
    self = [super init];
    if (!self || !src || !count || count > 2 || !period || period > 16384 || !height || height > period ||
        height > 8192 || count * height > limit || !src.width || src.width > 16384 || src.height < period ||
        src.pixelFormat != MTLPixelFormatBGRA8Unorm || src.bufferOffset || src.bufferBytesPerRow % 4 ||
        src.textureType != MTLTextureType2D || !src.device.hasUnifiedMemory)
        return nil;
    id<MTLDevice> device = src.device;
    id<MTLBuffer> input = src.buffer;
    if (!input || input.storageMode != MTLStorageModeShared || !input.contents) return nil;
    NSUInteger width = src.width,
               alignment = [device minimumLinearTextureAlignmentForPixelFormat:src.pixelFormat];
    if (!alignment || alignment > 65536 || alignment % 4) return nil;
    _height = height;
    _count = count;
    _inverted = flip;
    _cycle = (uint32_t)(period << 16);
    _top = (uint32_t)((period - height) << 16);
    _pitch = (width * 4 + alignment - 1) / alignment * alignment / 4;
    _length = 2 * height * _pitch;
    NSUInteger tracking = 3 * height * count * sizeof(uint16_t);
    NSUInteger storage = 4 * _length * count;
    if (storage > budget || tracking >= budget - storage || 4 * _length > device.maxBufferLength) return nil;
    if (!dmRowsBuild(&_index, input.contents, input.length / 4, (unsigned)width, (unsigned)period,
                     src.bufferBytesPerRow / 4, budget - storage - tracking))
        return nil;
    _indexBytes = _index.bytes + tracking;
    _runs = _index.start[period].edge;
    _solids = _index.start[period].solid;
    _batches = _index.start[period].batch;
    _differingPixels = _index.different;
    _views = (id<MTLTexture> __strong *)calloc(count * height, sizeof(*_views));
    if (!_views) return nil;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:src.pixelFormat
                                                                                 width:width
                                                                                height:height
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    for (NSUInteger i = 0; i < count; i++) {
        if (!dmRingCreate(_bank + i, &_index, (unsigned)height)) return nil;
        id<MTLBuffer> b = [device newBufferWithLength:4 * _length options:MTLResourceStorageModeShared];
        if (!b || !b.contents || b.allocatedSize > budget - _indexBytes - _bufferBytes) return nil;
        _bufferBytes += b.allocatedSize;
        _storage[i] = b;
        _memory[i] = b.contents;
        // Populate and touch both halves on the worker. Zero is a real
        // document origin, not a sentinel for an uninitialized row.
        DMUpdate initial;
        if (!dmRingUpdate(_bank + i, &_index, _memory[i], _length, _pitch, flip ? _top : 0, &initial))
            return nil;
        for (NSUInteger y = 0; y < height; y++)
            @autoreleasepool {
                id<MTLTexture> t = [b newTextureWithDescriptor:d offset:y * 4 * _pitch bytesPerRow:4 * _pitch];
                if (!t) return nil;
                _views[i * height + y] = t;
            }
    }
    return self;
}
- (void)dealloc {
    if (_views) {
        for (NSUInteger i = 0; i < _height * _count; i++)
            _views[i] = nil;
        free(_views);
    }
    dmRingDrop(_bank);
    dmRingDrop(_bank + 1);
    dmRowsDispose(&_index);
}
- (BOOL)ready:(NSUInteger)i {
    if (i >= _count || _held[i]) return NO;
    if (!_reader[i]) return YES;
    MTLCommandBufferStatus status = _reader[i].status;
    if (status != MTLCommandBufferStatusCompleted && status != MTLCommandBufferStatusError) return NO;
    _reader[i] = nil;
    return YES;
}
- (unsigned)available {
    unsigned mask = 0;
    for (NSUInteger i = 0; i < _count; i++)
        if ([self ready:i]) mask |= 1u << i;
    return mask;
}
- (id<MTLTexture>)acquire:(uint32_t)q slot:(NSUInteger)i {
    if (q >= _cycle || ![self ready:i]) return nil;
    uint32_t y = _inverted ? (_top >= q ? _top - q : (_cycle - q) + _top) : q;
    DMUpdate effort;
    if (!dmRingUpdate(_bank + i, &_index, _memory[i], _length, _pitch, y, &effort)) return nil;
    _lastWrites = effort.stores;
    _lastExposed = effort.exposed;
    _lastCrossed = effort.crossed;
    _held[i] = YES;
    return _views[i * _height + _bank[i].first];
}
- (BOOL)releaseSlot:(NSUInteger)i reader:(id<MTLCommandBuffer>)reader {
    if (i >= _count || !_held[i] || (reader && reader.device != _storage[i].device)) return NO;
    _reader[i] = reader;
    _held[i] = NO;
    return YES;
}
@end
