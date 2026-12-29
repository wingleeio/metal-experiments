#import "DMColumns.h"
#import "scroll.h"

typedef struct {
    uint16_t left, right, source, constant;
} DMStrip;
_Static_assert(sizeof(DMStrip) == 8, "Must match ushort4");
_Static_assert(sizeof(ScrollView) == 16, "Must match the Dream encoder");

static size_t dmAddress(id obj) {
    return (size_t)(__bridge void *)obj;
}

// One-to-one consecutive columns can share a translation. Wider runs
// must each keep their own source column. Never infer this from a sample.
static NSUInteger ranges(DMStrip *dst, const uint16_t *cuts, NSUInteger n, NSUInteger w) {
    NSUInteger i = 0, used = 0;
    while (i < n) {
        NSUInteger start = i;
        NSUInteger left = cuts[i++];
        NSUInteger right = i == n ? w : cuts[i];
        bool repeated = right > left + 1;
        if (!repeated) {
            while (i < n && (i + 1 == n ? w : cuts[i + 1]) == right + 1) {
                ++i;
                ++right;
            }
        }
        if (dst) dst[used] = (DMStrip){(uint16_t)left, (uint16_t)right, (uint16_t)start, repeated};
        ++used;
    }
    return used;
}

@implementation DMColumns {
    id<MTLBuffer> _binding;
    id<MTLTexture> _image;
    id<MTLRenderPipelineState> _pipeline;
    BOOL _strips;
}

- (instancetype)initWithTexture:(id<MTLTexture>)texture
                          width:(NSUInteger)width
                           cuts:(const uint16_t *)cuts
                          count:(NSUInteger)count
                           mode:(DMColumnMode)mode
                        library:(id<MTLLibrary>)library {
    self = [super init];
    if (!self || !texture || !library || texture.device != library.device ||
        texture.textureType != MTLTextureType2D || texture.pixelFormat != MTLPixelFormatBGRA8Unorm ||
        texture.framebufferOnly || (texture.usage && !(texture.usage & MTLTextureUsageShaderRead)) ||
        texture.width != count || !count || count > width || width > 16384 || texture.height < 2 ||
        texture.height > 16384 || !cuts || cuts[0] || (mode != DMColumnTable && mode != DMColumnStrips))
        return nil;
    for (NSUInteger i = 1; i < count; i++)
        if (cuts[i] <= cuts[i - 1] || cuts[i] >= width) return nil;
    _period = texture.height - 1;
    _width = width;
    _image = texture;
    _strips = mode == DMColumnStrips;
    _instances = _strips ? ranges(NULL, cuts, count, width) : 1;
    NSUInteger bytes = _strips ? sizeof(DMStrip) * _instances : sizeof(uint16_t) * width;
    id<MTLDevice> device = texture.device;
    _binding = [device newBufferWithLength:bytes options:MTLResourceStorageModeShared];
    if (!_binding || !_binding.contents) return nil;
    _bindingBytes = _binding.allocatedSize;
    if (_strips) {
        if (ranges(_binding.contents, cuts, count, width) != _instances) return nil;
    } else {
        uint16_t *table = _binding.contents;
        for (NSUInteger x = 0, k = 0; x < width; ++x) {
            if (k + 1 < count && cuts[k + 1] == x) ++k;
            table[x] = (uint16_t)k;
        }
    }
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.vertexFunction = [library newFunctionWithName:_strips ? @"dmStripVertex" : @"dmTableVertex"];
    d.fragmentFunction = [library newFunctionWithName:_strips ? @"dmStripSample" : @"dmTableSample"];
    d.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
    if (!d.vertexFunction || !d.fragmentFunction) return nil;
    _pipeline = [device newRenderPipelineStateWithDescriptor:d error:NULL];
    return _pipeline ? self : nil;
}

- (BOOL)encode:(id<MTLRenderCommandEncoder>)encoder
        height:(NSUInteger)height
           q16:(uint32_t)y
      inverted:(BOOL)flip {
    if (!encoder || !height || height > _period || (y >> 16) >= _period || encoder.device != _image.device)
        return NO;
    // Dream reserves the high bit of rows for an explicit instance count.
    ScrollView v = {(uint32_t)_width | (flip ? 0x80000000u : 0), (uint32_t)(height | (_period << 16)), y,
                    0x80000000u | (uint32_t)_instances};
    if (!_strips) [encoder setFragmentBuffer:_binding offset:0 atIndex:0];
    scroll_encode(dmAddress(encoder), dmAddress(_pipeline), dmAddress(_image),
                  _strips ? dmAddress(_binding) : 0, v);
    return YES;
}
@end
