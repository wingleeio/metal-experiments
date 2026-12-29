#pragma once
#include <pthread/qos.h>
static Renderer *original;
static MTLCommandBufferHandler finished[Inflight];

static void makeOriginal(void) {
    original = [[Renderer alloc] initWithWidth:width
                                        height:height
                                          mode:Retained
                                        scenes:1
                                        verify:NO
                                         cards:cards];
    assert(original && original->queue && original->sceneCount == 1 && original->mode == Retained);
}

static id<MTLTexture> renderTarget(BOOL readback) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:width
                                                                                height:height
                                                                             mipmapped:NO];
    d.storageMode = readback ? MTLStorageModeShared : MTLStorageModePrivate;
    d.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> tex = [original->device newTextureWithDescriptor:d];
    assert(tex);
    return tex;
}

static id<MTLCommandBuffer> encodeOriginal(id<MTLTexture> tex, unsigned q16, unsigned slot) {
    assert(!(q16 & 65535));
    id<MTLCommandBuffer> cmd = [original->queue commandBuffer];
    assert(cmd && [original encode:cmd into:tex offset:q16 >> 16 scene:0 generation:0 slot:slot mode:Retained]);
    return cmd;
}

static int integerComparison(void) {
    makeOriginal();
    MetalFour *direct = make('D');
    assert(direct->base->device.registryID == original->device.registryID);
    id<MTLTexture> a = renderTarget(YES), b = texture(direct, YES);
    size_t n = (size_t)width * height * 4;
    uint8_t *raw = malloc(n), *candidate = malloc(n);
    assert(raw && candidate);
    puts("i,q16,bytes,sha256,different,max_error");
    int failed = 0;
    for (unsigned i = 0; i < count; i++)
        @autoreleasepool {
            unsigned q = ticks[i].q16;
            id<MTLCommandBuffer> cmd = encodeOriginal(a, q, i % Inflight);
            [cmd commit];
            [cmd waitUntilCompleted];
            assert(cmd.status == MTLCommandBufferStatusCompleted);
            assert([direct testInto:b offset:offset(q) slot:i % Inflight]);
            [a getBytes:raw
                bytesPerRow:width * 4
                 fromRegion:MTLRegionMake2D(0, 0, width, height)
                mipmapLevel:0];
            [b getBytes:candidate
                bytesPerRow:width * 4
                 fromRegion:MTLRegionMake2D(0, 0, width, height)
                mipmapLevel:0];
            unsigned char hash[CC_SHA256_DIGEST_LENGTH];
            CC_SHA256(raw, (CC_LONG)n, hash);
            printf("%u,%u,%zu,", i, q, n);
            for (unsigned k = 0; k < sizeof(hash); ++k)
                printf("%02x", hash[k]);
            unsigned changes = 0, peak = 0;
            if (memcmp(raw, candidate, n)) {
                for (size_t k = 0; k < n; k++) {
                    unsigned delta = abs((int)raw[k] - candidate[k]);
                    if (delta > peak) peak = delta;
                    changes += delta != 0;
                }
                failed = 1;
            }
            printf(",%u,%u\n", changes, peak);
        }
    free(raw);
    free(candidate);
    return failed;
}
