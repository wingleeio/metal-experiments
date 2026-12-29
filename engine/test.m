#import "DMScroll.h"
#import <Foundation/Foundation.h>
#import <assert.h>
#import <dispatch/dispatch.h>

// Use real GPU commands. Delay only the status observed by the caller,
// never the actual GPU or the user's compositor.
@interface Held : NSObject
@property(nonatomic, strong) id<MTLCommandBuffer> wrapped;
@property(nonatomic) MTLCommandBufferStatus reported;
@end
@implementation Held
- (id<MTLRenderCommandEncoder>)renderCommandEncoderWithDescriptor:(MTLRenderPassDescriptor *)d {
    return [_wrapped renderCommandEncoderWithDescriptor:d];
}
- (void)commit {
    [_wrapped commit];
}
- (MTLCommandBufferStatus)status {
    return _reported;
}
@end

@interface DelayQueue : NSObject
@property(nonatomic, strong) id<MTLCommandQueue> real;
@property(nonatomic, strong) Held *last;
@property(nonatomic) NSUInteger submissions;
@end
@implementation DelayQueue
- (id<MTLDevice>)device {
    return _real.device;
}
- (id<MTLCommandBuffer>)commandBuffer {
    self.last = [Held new];
    _last.wrapped = [_real commandBuffer];
    _last.reported = MTLCommandBufferStatusCommitted;
    ++_submissions;
    return (id<MTLCommandBuffer>)_last;
}
@end

@interface Generation : DMPage
@property(nonatomic) unsigned number;
@end
@implementation Generation
@end

enum { W = 37, H = 9, P = 17 };
static const uint16_t cols[] = {0, 1, 12, 13, 19, 34, 36};
static const uint16_t rows[] = {0, 2, 3, 8, 12, 13, 16};
enum { NX = sizeof cols / sizeof cols[0], NY = sizeof rows / sizeof rows[0] };
static unsigned char raster[P + 1][W][4];

static id<MTLTexture> image(id<MTLDevice> d, NSUInteger w, NSUInteger h, MTLTextureUsage use) {
    MTLTextureDescriptor *t = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    t.storageMode = MTLStorageModeShared;
    t.usage = use;
    id<MTLTexture> output = [d newTextureWithDescriptor:t];
    assert(output);
    return output;
}

static id<MTLTexture> prepare(id<MTLDevice> device) {
    for (unsigned j = 0, r = 0; j < P; ++j) {
        if (r + 1 < NY && j == rows[r + 1]) ++r;
        for (unsigned i = 0, c = 0; i < W; ++i) {
            if (c + 1 < NX && i == cols[c + 1]) ++c;
            uint8_t *pixel = raster[j][i];
            pixel[0] = r * 31 + 3;
            pixel[1] = c * 19 + 17;
            pixel[2] = (r * 71 + c * 97) & 255;
            pixel[3] = 255;
        }
    }
    memcpy(raster[P], raster[0], sizeof raster[0]);
    id<MTLTexture> t = image(device, W, P + 1, MTLTextureUsageShaderRead);
    [t replaceRegion:MTLRegionMake2D(0, 0, W, P + 1) mipmapLevel:0 withBytes:raster bytesPerRow:W * 4];
    return t;
}

static BOOL paint(id<MTLCommandBuffer> cmd, id<MTLTexture> out) {
    assert(out.width == NX && out.height == NY + 1);
    id<MTLBuffer> upload = [out.device newBufferWithLength:256 * (NY + 1) options:MTLResourceStorageModeShared];
    assert(upload);
    for (unsigned y = 0; y <= NY; ++y)
        for (unsigned x = 0; x < NX; ++x)
            memcpy((uint8_t *)upload.contents + y * 256 + x * 4, raster[rows[y % NY]][cols[x]], 4);
    id<MTLBlitCommandEncoder> b = [cmd blitCommandEncoder];
    assert(b);
    [b copyFromBuffer:upload
               sourceOffset:0
          sourceBytesPerRow:256
        sourceBytesPerImage:256 * (NY + 1)
                 sourceSize:MTLSizeMake(NX, NY + 1, 1)
                  toTexture:out
           destinationSlice:0
           destinationLevel:0
          destinationOrigin:MTLOriginMake(0, 0, 0)];
    [b endEncoding];
    return YES;
}

static void checkFeed(DMPage *full, DMPage *packed) {
    DMPageFeed *f = [[DMPageFeed alloc] initWithPage:full];
    assert(f.latest == full && [f publish:packed] && [f publish:full] && f.latest == full);
    assert([f publish:packed] && f.latest == packed && f.latest == packed);
    Generation *initial = [Generation pageWithTexture:full.texture period:P];
    f = [[DMPageFeed alloc] initWithPage:initial];
    dispatch_group_t tasks = dispatch_group_create();
    dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);
    enum { Count = 50000 };
    dispatch_group_async(tasks, q, ^{
        for (unsigned n = 1; n <= Count; ++n)
            @autoreleasepool {
                Generation *g = [Generation pageWithTexture:full.texture period:P];
                g.number = n;
                assert([f publish:g]);
            }
    });
    dispatch_group_async(tasks, q, ^{
        unsigned prev = 0;
        for (unsigned n = 1; n <= Count; ++n)
            @autoreleasepool {
                Generation *g = (Generation *)f.latest;
                unsigned number = g.number;
                assert(g && number >= prev && number <= Count && g.texture == full.texture);
                prev = number;
            }
    });
    assert(dispatch_group_wait(tasks, dispatch_time(DISPATCH_TIME_NOW, 20ll * NSEC_PER_SEC)) == 0);
    assert(((Generation *)f.latest).number == Count);
}

static void checkPressure(DMPage *full, id<MTLLibrary> lib, id<MTLTexture> out) {
    DelayQueue *q = [DelayQueue new];
    q.real = [full.device newCommandQueueWithMaxCommandBufferCount:8];
    DMScroll *s = [[DMScroll alloc] initWithQueue:(id<MTLCommandQueue>)q library:lib error:NULL];
    assert(s && q.real);
    assert([s tryPage:full target:out q16:1 inverted:NO slot:0 command:NULL] == DMSubmitted);
    Held *first = q.last;
    assert([s tryPage:full target:out q16:2 inverted:NO slot:1 command:NULL] == DMSubmitted);
    Held *second = q.last;
    assert([s tryPage:full target:out q16:3 inverted:NO slot:0 command:NULL] == DMBusy);
    assert([s tryPage:full target:out q16:4 inverted:NO slot:1 command:NULL] == DMBusy);
    assert(q.submissions == 2 && [s retireCompleted] && [s commandInSlot:0] && [s commandInSlot:1]);
    [second.wrapped waitUntilCompleted];
    [first.wrapped waitUntilCompleted];
    assert(first.wrapped.status == MTLCommandBufferStatusCompleted &&
           second.wrapped.status == MTLCommandBufferStatusCompleted);
    first.reported = MTLCommandBufferStatusCompleted;
    second.reported = MTLCommandBufferStatusError;
    assert([s tryPage:full target:out q16:5 inverted:NO slot:1 command:NULL] == DMFailed);
    assert([s retireCompleted] && ![s commandInSlot:1] && ![s commandInSlot:0] && q.submissions == 2);
    assert([s tryPage:full target:out q16:6 inverted:NO slot:0 command:NULL] == DMSubmitted);
    [q.last.wrapped waitUntilCompleted];
    assert(q.submissions == 3 && q.last.wrapped.status == MTLCommandBufferStatusCompleted);
    q.last.reported = MTLCommandBufferStatusCompleted;
    assert([s retireCompleted]);
}

static void checkBytes(DMScroll *s, DMPage *full, DMPage *packed, id<MTLTexture> out) {
    unsigned char copy[H][W][4], reference[H][W][4];
    const unsigned phases[] = {0, 1, 1000, 32767, 32768, 49003, 65535};
    unsigned count = 0;
    for (unsigned flip = 0; flip < 2; ++flip)
        for (unsigned r = 0; r < P; ++r)
            for (unsigned i = 0; i < sizeof phases / sizeof phases[0]; ++i)
                for (unsigned idx = 0; idx < 2; ++idx)
                    @autoreleasepool {
                        DMPage *page = idx ? packed : full;
                        unsigned row = flip ? P - 1 - r : r;
                        unsigned f = phases[flip ? sizeof phases / sizeof phases[0] - 1 - i : i];
                        id<MTLCommandBuffer> cmd = nil;
                        assert([s tryPage:page
                                     target:out
                                        q16:(row << 16) | f
                                   inverted:flip
                                       slot:idx
                                    command:&cmd] == DMSubmitted);
                        assert(cmd && [s commandInSlot:idx] == cmd);
                        [cmd waitUntilCompleted];
                        assert(cmd.status == MTLCommandBufferStatusCompleted);
                        [out getBytes:copy
                            bytesPerRow:W * 4
                             fromRegion:MTLRegionMake2D(0, 0, W, H)
                            mipmapLevel:0];
                        for (unsigned y = 0; y < H; ++y) {
                            unsigned source = (row + (flip ? H - 1 - y : y)) % P;
                            for (unsigned x = 0; x < W; ++x)
                                for (unsigned c = 0; c < 4; ++c) {
                                    unsigned a = raster[source][x][c], b = raster[source + 1][x][c];
                                    int expected = (a * (65536 - f) + b * f + 32768) >> 16;
                                    assert(abs((int)copy[y][x][c] - expected) <= (int)(f != 0));
                                    if (idx) assert(abs((int)copy[y][x][c] - reference[y][x][c]) <= 1);
                                }
                        }
                        if (!idx) memcpy(reference, copy, sizeof copy);
                        count++;
                    }
    assert(count == 476 && [s retireCompleted] && ![s commandInSlot:0] && ![s commandInSlot:1]);
    printf("%u images with wrap, both directions and orientations passed\n", count);
}

int main(int argc, const char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        assert(device);
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        NSError *error = nil;
        id<MTLLibrary> lib = [device newLibraryWithURL:url error:&error];
        assert(lib);
        id<MTLCommandQueue> q = [device newCommandQueueWithMaxCommandBufferCount:8];
        DMScroll *renderer = [[DMScroll alloc] initWithQueue:q library:lib error:&error];
        assert(renderer);
        id<MTLTexture> src = prepare(device), out = image(device, W, H, MTLTextureUsageRenderTarget);
        DMPage *full = [DMPage pageWithTexture:src period:P];
        assert(full && !full.mappingBytes && ![DMPage pageWithTexture:src period:P + 1]);
        BOOL (^draw)(id<MTLCommandBuffer>, id<MTLTexture>) = ^BOOL(id<MTLCommandBuffer> c, id<MTLTexture> t) {
            return paint(c, t);
        };
        DMPage *packed = [DMPage prepareOn:device
                                     width:W
                                    period:P
                                         x:cols
                                   columns:NX
                                         y:rows
                                      rows:NY
                                     paint:draw
                                gpuSeconds:NULL];
        assert(packed && packed.mappingBytes >= 2 * (W + P));
        uint16_t bad[] = {0, 1, 1};
        assert(![DMPage prepareOn:device
                            width:W
                           period:P
                                x:bad
                          columns:3
                                y:rows
                             rows:NY
                            paint:draw
                       gpuSeconds:NULL]);
        assert(![DMPage prepareOn:device
                            width:W
                           period:P
                                x:cols
                          columns:NX
                                y:rows
                             rows:NY
                            paint:^BOOL(id<MTLCommandBuffer> c, id<MTLTexture> t) {
                                (void)c;
                                (void)t;
                                return NO;
                            }
                       gpuSeconds:NULL]);
        assert([renderer tryPage:packed target:out q16:(P << 16) inverted:NO slot:0 command:NULL] == DMInvalid);
        assert([renderer tryPage:packed target:out q16:0 inverted:NO slot:2 command:NULL] == DMInvalid);
        assert([renderer tryPage:full target:src q16:0 inverted:NO slot:1 command:NULL] == DMInvalid);
        checkBytes(renderer, full, packed, out);
        checkFeed(full, packed);
        checkPressure(full, lib, out);
        puts("50,000 generation handoff, invalid input, busy, failed and recovered slots passed");
    }
    return 0;
}
