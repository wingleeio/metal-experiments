#define main componentTest
#import "test.m"
#undef main
#import "DMFilter.h"

static unsigned checks;
static void checkOrientation(DMPage *page, NSUInteger height, BOOL flip, DMFilter *renderer,
                             id<MTLCommandQueue> q, id<MTLLibrary> lib) {
    DMViews *set = [[DMViews alloc] initWithPage:page
                                          height:height
                                        inverted:flip
                                         library:lib
                                        maxViews:P
                                        maxBytes:1 << 20];
    assert(set && set.bufferBytes && set.prepareGPUSeconds > 0 && set.inverted == flip);
    assert(![set viewAt:P << 16] && [set offsetFor:UINT32_MAX] == UINT32_MAX);
    id<MTLTexture> dst = image(page.device, W, height, MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead);
    const unsigned phases[] = {0, 1, 1000, 32767, 32768, 49003, 65535};
    for (unsigned row = 0; row < P; ++row) {
        for (unsigned k = 0; k < sizeof phases / sizeof phases[0]; ++k) {
            @autoreleasepool {
                unsigned f = phases[k], y = (row << 16) | f;
                id<MTLCommandBuffer> cmd = [q commandBuffer];
                id<MTLTexture> texture = [set viewAt:y];
                assert((texture != nil) == (f == 0));
                assert(![renderer encode:page target:dst q16:P << 16 inverted:flip command:cmd]);
                assert(!dmEncodeFraction(renderer, set, dst, 0, cmd));
                BOOL ok = [renderer encode:page target:dst q16:y inverted:flip command:cmd];
                assert(ok);
                id<MTLTexture> sample = texture;
                if (!sample) {
                    sample =
                        image(page.device, W, height, MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead);
                    ok = dmEncodeFraction(renderer, set, sample, y, cmd);
                    assert(ok);
                }
                [cmd commit];
                [cmd waitUntilCompleted];
                assert(cmd.status == MTLCommandBufferStatusCompleted);
                uint8_t bytes[P][W][4];
                [dst getBytes:bytes
                    bytesPerRow:W * 4
                     fromRegion:MTLRegionMake2D(0, 0, W, height)
                    mipmapLevel:0];
                uint8_t candidate[P][W][4];
                [sample getBytes:candidate
                     bytesPerRow:W * 4
                      fromRegion:MTLRegionMake2D(0, 0, W, height)
                     mipmapLevel:0];
                for (unsigned j = 0; j < height; j++) {
                    unsigned pos = (row + (flip ? height - 1 - j : j)) % P;
                    for (unsigned i = 0; i < W; i++)
                        for (unsigned c = 0; c < 4; c++) {
                            unsigned a = raster[pos][i][c], b = raster[pos + 1][i][c];
                            int expected = (a * (65536 - f) + b * f + 32768) >> 16;
                            assert(abs(candidate[j][i][c] - expected) <= (f != 0));
                            assert(abs(bytes[j][i][c] - expected) <= (f != 0));
                        }
                }
                ++checks;
            }
        }
    }
}

int main(int argc, const char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        id<MTLLibrary> lib = [d newLibraryWithURL:url error:NULL];
        id<MTLCommandQueue> q = [d newCommandQueueWithMaxCommandBufferCount:8];
        DMFilter *s = [[DMFilter alloc] initWithLibrary:lib];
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
        puts("714 output pairs checked on compute and integer aliases");
    }
    return 0;
}
