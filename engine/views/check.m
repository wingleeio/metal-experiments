#define main componentTest
#import "test.m"
#undef main
#import "DMViews.h"

static unsigned checks;
static void checkOrientation(DMPage *page, NSUInteger height, BOOL flip, DMScroll *renderer,
                             id<MTLCommandQueue> q, id<MTLLibrary> lib) {
    DMViews *set = [[DMViews alloc] initWithPage:page
                                          height:height
                                        inverted:flip
                                         library:lib
                                        maxViews:P
                                        maxBytes:1 << 20];
    assert(set && set.bufferBytes && set.prepareGPUSeconds > 0 && set.inverted == flip);
    assert(![set viewAt:P << 16] && [set offsetFor:UINT32_MAX] == UINT32_MAX);
    id<MTLTexture> dst = image(page.device, W, height, MTLTextureUsageRenderTarget);
    const unsigned phases[] = {0, 1, 1000, 32767, 32768, 49003, 65535};
    for (unsigned row = 0; row < P; ++row) {
        for (unsigned k = 0; k < sizeof phases / sizeof phases[0]; ++k) {
            @autoreleasepool {
                unsigned f = phases[k], y = (row << 16) | f;
                id<MTLCommandBuffer> cmd = nil;
                id<MTLTexture> texture = [set viewAt:y];
                assert((texture != nil) == (f == 0));
                if (texture) {
                    assert(texture == [set viewAt:y] && texture.width == W && texture.height == height &&
                           texture.buffer == set.filteredPage.texture.buffer);
                    cmd = [q commandBuffer];
                    id<MTLBlitCommandEncoder> e = [cmd blitCommandEncoder];
                    [e copyFromTexture:texture
                              sourceSlice:0
                              sourceLevel:0
                             sourceOrigin:MTLOriginMake(0, 0, 0)
                               sourceSize:MTLSizeMake(W, height, 1)
                                toTexture:dst
                         destinationSlice:0
                         destinationLevel:0
                        destinationOrigin:MTLOriginMake(0, 0, 0)];
                    [e endEncoding];
                    [cmd commit];
                } else {
                    assert([renderer tryPage:set.filteredPage
                                      target:dst
                                         q16:[set offsetFor:y]
                                    inverted:NO
                                        slot:k & 1
                                     command:&cmd] == DMSubmitted);
                }
                [cmd waitUntilCompleted];
                assert(cmd.status == MTLCommandBufferStatusCompleted);
                uint8_t bytes[P][W][4];
                [dst getBytes:bytes
                    bytesPerRow:W * 4
                     fromRegion:MTLRegionMake2D(0, 0, W, height)
                    mipmapLevel:0];
                for (unsigned j = 0; j < height; j++) {
                    unsigned pos = (row + (flip ? height - 1 - j : j)) % P;
                    for (unsigned i = 0; i < W; i++)
                        for (unsigned c = 0; c < 4; c++) {
                            unsigned a = raster[pos][i][c], b = raster[pos + 1][i][c];
                            int expected = (a * (65536 - f) + b * f + 32768) >> 16;
                            assert(abs(bytes[j][i][c] - expected) <= (f != 0));
                        }
                }
                ++checks;
            }
        }
    }
    assert([renderer retireCompleted]);
}

int main(int argc, const char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        id<MTLLibrary> lib = [d newLibraryWithURL:url error:NULL];
        id<MTLCommandQueue> q = [d newCommandQueueWithMaxCommandBufferCount:8];
        DMScroll *s = [[DMScroll alloc] initWithQueue:q library:lib error:NULL];
        DMPage *page = [DMPage pageWithTexture:prepare(d) period:P];
        assert(page && s);
        assert(![[DMViews alloc] initWithPage:page
                                       height:H
                                     inverted:NO
                                      library:lib
                                     maxViews:P - 1
                                     maxBytes:1 << 20]);
        assert(![[DMViews alloc] initWithPage:page height:H inverted:NO library:lib maxViews:P maxBytes:32]);
        assert(![[DMViews alloc] initWithPage:page
                                       height:P + 1
                                     inverted:NO
                                      library:lib
                                     maxViews:P
                                     maxBytes:1 << 20]);
        assert(![[DMViews alloc] initWithPage:page
                                       height:0
                                     inverted:NO
                                      library:lib
                                     maxViews:P
                                     maxBytes:1 << 20]);
        for (unsigned flip = 0; flip < 2; flip++)
            for (NSNumber *h in @[ @1, @(H), @(P) ])
                checkOrientation(page, h.unsignedIntegerValue, flip, s, q, lib);
        assert(checks == 714);
        puts("714 Metal images checked, including size limits, wrap, aliases and reverse filtering");
    }
    return 0;
}
