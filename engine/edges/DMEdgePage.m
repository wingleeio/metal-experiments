#import "DMEdgePage.h"
#include "DMEdges.h"

@implementation DMEdgePage {
    DMViews *_bank[2];
    id<MTLCommandBuffer> _reader[2];
    BOOL _held[2];
    uint32_t *_words[2];
    uint16_t *_weight[2];
    NSUInteger _stride, _lines, _height, _length;
    DMEdgeIndex _table;
}

- (instancetype)initWithFirst:(DMViews *)first spare:(DMViews *)spare indexBudget:(NSUInteger)budget {
    self = [super init];
    if (!self || !first || spare == first) return nil;
    id<MTLTexture> t = first.filteredPage.texture;
    id<MTLBuffer> data = t.buffer;
    _stride = t.bufferBytesPerRow / 4;
    _lines = t.height;
    _height = first.height;
    NSUInteger period = first.filteredPage.period;
    if (!data || !data.contents || data.storageMode != MTLStorageModeShared || t.bufferOffset ||
        t.pixelFormat != MTLPixelFormatBGRA8Unorm || !period || period > 16384 || !t.width || t.width > 16384 ||
        !_height || _height > period || _lines > 16384 || _lines < period + _height - 1 || _stride < t.width ||
        _stride > data.length / 4 / _lines || t.bufferBytesPerRow % 4)
        return nil;
    _length = _lines * _stride;
    _count = spare ? 2 : 1;
    _bank[0] = first;
    _bank[1] = spare;
    _indexBytes = _lines * _count * sizeof(uint16_t);
    if (_indexBytes >= budget) return nil;
    for (NSUInteger i = 0; i < _count; i++) {
        DMViews *bank = _bank[i];
        id<MTLTexture> image = bank.filteredPage.texture;
        id<MTLBuffer> b = image.buffer;
        if (!b || !b.contents || b.storageMode != MTLStorageModeShared || image.bufferOffset ||
            image.pixelFormat != t.pixelFormat || b.device != data.device || image.width != t.width ||
            image.bufferBytesPerRow != t.bufferBytesPerRow || image.height != _lines ||
            bank.height != _height || bank.filteredPage.period != period || bank.inverted != first.inverted ||
            b.length / 4 < _length || (i && (data == b || data.contents == b.contents)))
            return nil;
        _words[i] = b.contents;
        for (size_t row = i ? 0 : period; row < _lines; row++) {
            const uint32_t *ref = _words[0] + (row % period) * _stride;
            if (memcmp(ref, _words[i] + row * _stride, t.width * 4)) return nil;
        }
        _weight[i] = calloc(_lines, sizeof(uint16_t));
        if (!_weight[i]) return nil;
    }
    if (!dmEdgesMake(&_table, _words[0], _length, (unsigned)t.width, (unsigned)period, _stride,
                     budget - _indexBytes))
        return nil;
    _runs = _table.offset[period];
    _differingPixels = _table.different;
    _indexBytes += _table.bytes;
    return self;
}

- (void)dealloc {
    dmEdgesDrop(&_table);
    free(_weight[0]);
    free(_weight[1]);
}
- (BOOL)ready:(NSUInteger)i {
    if (i >= _count || _held[i]) return NO;
    if (!_reader[i]) return YES;
    MTLCommandBufferStatus state = _reader[i].status;
    if (state != MTLCommandBufferStatusCompleted && state != MTLCommandBufferStatusError) return NO;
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
    if (![self ready:i]) return nil;
    uint32_t offset = [_bank[i] offsetFor:q];
    if (offset == UINT32_MAX) return nil;
    // For a page stored upside down the integer start of the reversed
    // coordinate corresponds to the CEILING of the original coordinate.
    uint32_t row = [_bank[i] offsetFor:offset & 0xffff0000u];
    id<MTLTexture> image = [_bank[i] viewAt:row];
    if (!image) return nil;
    size_t wrote = dmEdgesApply(&_table, _words[i], _length, _stride, _weight[i], (unsigned)_lines, offset,
                                (unsigned)_height);
    if (wrote == SIZE_MAX) return nil;
    _lastWrites = wrote;
    _held[i] = YES;
    return image;
}
- (BOOL)releaseSlot:(NSUInteger)i reader:(id<MTLCommandBuffer>)reader {
    if (i >= _count || !_held[i] || (reader && reader.device != _bank[i].filteredPage.device)) return NO;
    _reader[i] = reader;
    _held[i] = NO;
    return YES;
}
@end
