#define main originalTest
#import "test.m"
#undef main
#import "DMWake.h"
#include <unistd.h>

// All waits in this file are test-only. Sample a real GPU copy of each
// buffer-backed texture, including non-aligned widths and both orientations.
static void verifyCopy(DMWakeFrame *hold, id<MTLCommandQueue> q, id<MTLTexture> dst, unsigned row, unsigned f,
                       BOOL flip) {
    id<MTLCommandBuffer> cmd = [q commandBuffer];
    id<MTLBlitCommandEncoder> blit = [cmd blitCommandEncoder];
    assert(blit);
    [blit copyFromTexture:hold.texture
              sourceSlice:0
              sourceLevel:0
             sourceOrigin:MTLOriginMake(0, 0, 0)
               sourceSize:MTLSizeMake(W, H, 1)
                toTexture:dst
         destinationSlice:0
         destinationLevel:0
        destinationOrigin:MTLOriginMake(0, 0, 0)];
    [blit endEncoding];
    [cmd commit];
    assert([hold protectUntil:cmd]);
    [cmd waitUntilCompleted];
    assert(cmd.status == MTLCommandBufferStatusCompleted);
    uint8_t copy[H][W][4];
    [dst getBytes:copy bytesPerRow:W * 4 fromRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0];
    for (unsigned y = 0; y < H; ++y) {
        unsigned source = (row + (flip ? H - 1 - y : y)) % P;
        for (unsigned x = 0; x < W; x++)
            for (unsigned c = 0; c < 4; c++) {
                unsigned a = raster[source][x][c], b = raster[source + 1][x][c];
                assert(copy[y][x][c] == (a * (65536 - f) + b * f + 32768) >> 16);
            }
    }
}

static void checkReader(DMWakeFrame *hold, DMWakePage *cache, id<MTLCommandQueue> q, id<MTLTexture> dst) {
    Held *reader = [Held new];
    reader.wrapped = [q commandBuffer];
    [reader commit];
    [reader.wrapped waitUntilCompleted];
    reader.reported = MTLCommandBufferStatusCommitted;
    assert([hold fillFrom:cache q16:5u << 16 inverted:NO]);
    assert([hold protectUntil:(id<MTLCommandBuffer>)reader]);
    assert(![hold protectUntil:(id<MTLCommandBuffer>)reader]);
    assert(![hold fillFrom:cache q16:10u << 16 inverted:YES]);
    // Check that a rejected write left the old contents untouched.
    reader.reported = MTLCommandBufferStatusCompleted;
    verifyCopy(hold, q, dst, 5, 0, NO);
    reader.reported = MTLCommandBufferStatusScheduled;
    assert([hold protectUntil:(id<MTLCommandBuffer>)reader]);
    assert(![hold fillFrom:cache q16:77 inverted:YES]);
    reader.reported = MTLCommandBufferStatusError;
    assert([hold fillFrom:cache q16:77 inverted:YES]);
    verifyCopy(hold, q, dst, 0, 77, YES);
}

int main(int argc, const char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        id<MTLLibrary> lib = [d newLibraryWithURL:url error:NULL];
        id<MTLCommandQueue> q = [d newCommandQueueWithMaxCommandBufferCount:8];
        DMScroll *renderer = [[DMScroll alloc] initWithQueue:q library:lib error:NULL];
        id<MTLTexture> src = prepare(d), out = image(d, W, H, MTLTextureUsageRenderTarget);
        DMPage *full = [DMPage pageWithTexture:src period:P];
        DMPage *packed = [DMPage prepareOn:d
                                     width:W
                                    period:P
                                         x:cols
                                   columns:NX
                                         y:rows
                                      rows:NY
                                     paint:^BOOL(id<MTLCommandBuffer> c, id<MTLTexture> t) {
                                         return paint(c, t);
                                     }
                                gpuSeconds:NULL];
        assert(full && packed && renderer);
        unsigned n = 0;
        const unsigned phases[] = {0, 1, 1000, 32767, 32768, 49003, 65535};
        for (DMPage *source in @[ full, packed ]) {
            DMWakePage *copy = [[DMWakePage alloc] initWithPage:source queue:q];
            DMWakeFrame *hold = [[DMWakeFrame alloc] initWithPage:copy height:H];
            assert(copy && hold && copy.extraBytes && hold.extraBytes);
            assert(![[DMWakeFrame alloc] initWithPage:copy height:0]);
            assert(![[DMWakeFrame alloc] initWithPage:copy height:P + 1]);
            assert(![hold fillFrom:copy q16:P << 16 inverted:NO]);
            for (unsigned flip = 0; flip < 2; ++flip)
                for (unsigned j = 0; j < P; ++j)
                    for (unsigned i = 0; i < sizeof phases / sizeof phases[0]; ++i)
                        @autoreleasepool {
                            unsigned row = flip ? P - 1 - j : j;
                            unsigned f = phases[i];
                            assert([hold fillFrom:copy q16:(row << 16) | f inverted:flip]);
                            verifyCopy(hold, q, out, row, f, flip);
                            n++;
                        }
            checkReader(hold, copy, q, out);
            for (unsigned invalid = 0; invalid <= 1; ++invalid) {
                DMWake *task = [[DMWake alloc] initWithRenderer:renderer page:source scratch:out];
                assert(task && !task.readyRenderer && !task.failed);
                [task beginAt:invalid ? P << 16 : 17 inverted:YES];
                [task beginAt:invalid ? 0 : P << 16 inverted:NO];
                for (unsigned k = 0; k < 5000 && !task.readyRenderer && !task.failed; ++k)
                    usleep(1000);
                assert((!invalid && task.readyRenderer == renderer && task.primeEnd > task.primeStart) ||
                       (invalid && task.failed && !task.readyRenderer));
            }
        }
        assert(n == 476);
        puts("476 bridge images on Metal, busy readers, replacement and failed priming passed");
    }
    return 0;
}
