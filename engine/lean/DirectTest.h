#pragma once
// Test the worker API independently of the measured page shader. The CPU
// fixture uses a real Metal blit per row. No application window is opened.
static void verifyWorkerPage(DMPage *src, id<MTLCommandQueue> queue) {
    __block unsigned calls = 0;
    BOOL (^reject)(id<MTLCommandBuffer>, id<MTLTexture>) = ^BOOL(id<MTLCommandBuffer> c, id<MTLTexture> t) {
        assert(c && t);
        ++calls;
        return NO;
    };
    for (NSUInteger w = 0; w <= 16385; w += 16385)
        assert(![[DMViews alloc] initWithWidth:w
                                        period:P
                                        height:H
                                      inverted:NO
                                         queue:queue
                                      maxViews:P
                                      maxBytes:1 << 20
                                         paint:reject]);
    assert(![[DMViews alloc] initWithWidth:W
                                    period:0
                                    height:H
                                  inverted:NO
                                     queue:queue
                                  maxViews:P
                                  maxBytes:1 << 20
                                     paint:reject]);
    assert(![[DMViews alloc] initWithWidth:W
                                    period:P
                                    height:0
                                  inverted:NO
                                     queue:queue
                                  maxViews:P
                                  maxBytes:1 << 20
                                     paint:reject]);
    assert(![[DMViews alloc] initWithWidth:W
                                    period:P
                                    height:H
                                  inverted:NO
                                     queue:queue
                                  maxViews:P
                                  maxBytes:1
                                     paint:reject]);
    assert(![[DMViews alloc] initWithWidth:W
                                    period:P
                                    height:H
                                  inverted:NO
                                     queue:queue
                                  maxViews:P - 1
                                  maxBytes:1 << 20
                                     paint:reject]);
    assert(!calls);
    assert(![[DMViews alloc] initWithWidth:W
                                    period:P
                                    height:H
                                  inverted:NO
                                     queue:queue
                                  maxViews:P
                                  maxBytes:1 << 20
                                     paint:reject] &&
           calls == 1);
    for (NSUInteger flip = 0; flip < 2; ++flip)
        for (NSNumber *n in @[ @1, @(H), @(P) ]) {
            NSUInteger height = n.unsignedIntegerValue;
            DMViews *table = [[DMViews alloc]
                initWithWidth:W
                       period:P
                       height:height
                     inverted:(BOOL)flip
                        queue:queue
                     maxViews:P
                     maxBytes:1 << 20
                        paint:^BOOL(id<MTLCommandBuffer> c, id<MTLTexture> t) {
                            ++calls;
                            assert(t.width == W && t.height == P + MAX((NSUInteger)1, height - 1));
                            id<MTLBlitCommandEncoder> e = [c blitCommandEncoder];
                            assert(e);
                            for (NSUInteger y = 0; y < t.height; ++y) {
                                NSUInteger row = flip ? P - 1 - y % P : y % P;
                                [e copyFromTexture:src.texture
                                          sourceSlice:0
                                          sourceLevel:0
                                         sourceOrigin:MTLOriginMake(0, row, 0)
                                           sourceSize:MTLSizeMake(W, 1, 1)
                                            toTexture:t
                                     destinationSlice:0
                                     destinationLevel:0
                                    destinationOrigin:MTLOriginMake(0, y, 0)];
                            }
                            [e endEncoding];
                            return YES;
                        }];
            assert(table && table.bufferBytes > 0);
            for (unsigned row = 0; row < P; row++) {
                uint8_t actual[P][W][4];
                id<MTLTexture> texture = [table viewAt:row << 16];
                assert(texture && texture.height == height && texture.usage == MTLTextureUsageShaderRead);
                [texture getBytes:actual
                      bytesPerRow:4 * W
                       fromRegion:MTLRegionMake2D(0, 0, W, height)
                      mipmapLevel:0];
                for (unsigned y = 0; y < height; y++) {
                    NSUInteger index = (row + (flip ? height - 1 - y : y)) % P;
                    assert(!memcmp(actual[y], raster[index], 4 * W));
                }
            }
        }
    assert(calls == 7);
    puts("102 directly painted worker outputs and rejection cases checked");
}
