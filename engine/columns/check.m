#define main componentTest
#import "test.m"
#undef main
#import "DMColumns.h"

static unsigned checks;
static void checkOrientation(DMColumns *page, NSUInteger height, BOOL flip, id<MTLCommandQueue> q) {
    id<MTLTexture> dst = image(q.device, W, height, MTLTextureUsageRenderTarget);
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor new];
    pass.colorAttachments[0].texture = dst;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].clearColor = MTLClearColorMake(1., 0., 1., .3);
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    const unsigned phases[] = {0, 1, 1000, 32767, 32768, 49003, 65535};
    for (unsigned row = 0; row < P; ++row) {
        for (unsigned k = 0; k < sizeof phases / sizeof phases[0]; ++k) {
            @autoreleasepool {
                unsigned f = phases[k], y = (row << 16) | f;
                id<MTLCommandBuffer> cmd = [q commandBuffer];
                id<MTLRenderCommandEncoder> e = [cmd renderCommandEncoderWithDescriptor:pass];
                assert(e && ![page encode:e height:P + 1 q16:y inverted:flip]);
                assert(![page encode:e height:height q16:P << 16 inverted:flip]);
                assert(![page encode:e height:0 q16:y inverted:flip]);
                assert([page encode:e height:height q16:y inverted:flip]);
                [cmd commit];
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
}

int main(int argc, const char **argv) {
    if (argc != 2) return 2;
    @autoreleasepool {
        id<MTLDevice> d = MTLCreateSystemDefaultDevice();
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        id<MTLLibrary> lib = [d newLibraryWithURL:url error:NULL];
        id<MTLCommandQueue> q = [d newCommandQueueWithMaxCommandBufferCount:8];
        prepare(d);
        id<MTLTexture> compact = image(d, NX, P + 1, MTLTextureUsageShaderRead);
        uint8_t small[P + 1][NX][4];
        for (unsigned y = 0; y <= P; y++)
            for (unsigned x = 0; x < NX; x++)
                memcpy(small[y][x], raster[y][cols[x]], 4);
        [compact replaceRegion:MTLRegionMake2D(0, 0, NX, P + 1)
                   mipmapLevel:0
                     withBytes:small
                   bytesPerRow:NX * 4];
        for (unsigned k = 0; k < 2; k++) {
            DMColumns *page = [[DMColumns alloc] initWithTexture:compact
                                                           width:W
                                                            cuts:cols
                                                           count:NX
                                                            mode:k
                                                         library:lib];
            assert(page && page.period == P && page.width == W && page.bindingBytes > 0 &&
                   page.instances == (k ? 7 : 1));
            uint16_t bad[NX];
            memcpy(bad, cols, sizeof bad);
            bad[2] = bad[1];
            assert(![[DMColumns alloc] initWithTexture:compact width:W cuts:bad count:NX mode:k library:lib]);
            assert(![[DMColumns alloc] initWithTexture:compact
                                                 width:W - 1
                                                  cuts:cols
                                                 count:NX
                                                  mode:k
                                               library:lib]);
            assert(![[DMColumns alloc] initWithTexture:compact
                                                 width:W
                                                  cuts:cols
                                                 count:NX - 1
                                                  mode:k
                                               library:lib]);
            assert(![[DMColumns alloc] initWithTexture:compact width:W cuts:cols count:NX mode:2 library:lib]);
            for (unsigned flip = 0; flip < 2; flip++)
                for (NSNumber *h in @[ @1, @(H), @(P) ])
                    checkOrientation(page, h.unsignedIntegerValue, flip, q);
        }
        uint16_t unique[W];
        for (unsigned i = 0; i < W; i++)
            unique[i] = i;
        DMColumns *single = [[DMColumns alloc] initWithTexture:prepare(d)
                                                         width:W
                                                          cuts:unique
                                                         count:W
                                                          mode:DMColumnStrips
                                                       library:lib];
        assert(single && single.instances == 1);
        checkOrientation(single, H, YES, q);
        assert(checks == 1547);
        puts("1547 Metal images checked, including wrap, irregular strips and both orientations");
    }
    return 0;
}
