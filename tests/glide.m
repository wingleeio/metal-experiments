#import "Renderer.h"
#import "Metal4.h"
#import "Glide.h"
#include <assert.h>
#include <stdio.h>

static void readback(Renderer *r, id modern, id<MTLTexture> dst, uint32_t y, uint8_t *p) {
    if (modern) {
        if (@available(macOS 26.0, *)) {
            assert([(MetalFour *)modern testInto:dst offset:y slot:0]);
        } else
            abort();
    } else {
        id<MTLCommandBuffer> cmd = [r->queue commandBuffer];
        assert([r encode:cmd into:dst offset:y scene:0 generation:0 slot:0 mode:r->mode]);
        [cmd commit];
        [cmd waitUntilCompleted];
        assert(cmd.status == MTLCommandBufferStatusCompleted);
    }
    [dst getBytes:p
        bytesPerRow:r->width * 4
         fromRegion:MTLRegionMake2D(0, 0, r->width, r->height)
        mipmapLevel:0];
}

static void compare(unsigned w, unsigned h, BOOL cards, DrawMode mode) {
    Renderer *ref = [[Renderer alloc] initWithWidth:w height:h mode:Retained scenes:1 verify:NO cards:cards];
    Renderer *smooth = [[Renderer alloc] initWithWidth:w height:h mode:mode scenes:1 verify:NO cards:cards];
    if (!colorCache(mode)) assert(ref->resourceBytes >= smooth->resourceBytes);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget | (mode == GlideCompute ? MTLTextureUsageShaderWrite : 0);
    id<MTLTexture> dst = [ref->device newTextureWithDescriptor:d];
    id modern = nil;
    if (@available(macOS 26.0, *)) {
        if (!colorCache(mode) && [ref->device supportsFamily:MTLGPUFamilyMetal4]) {
            modern = [[MetalFour alloc] initWithRenderer:smooth layer:nil];
            assert(modern);
        }
    }
    size_t n = (size_t)w * h * 4;
    uint8_t *a = malloc(n), *b = malloc(n), *c = malloc(n), *e = malloc(n);
    assert(a && b && c && e);
    unsigned offsets[] = {0, 1, 31, 94, 95, 96, PERIOD - h, PERIOD - 1};
    unsigned fractions[] = {0, 8192, 32150, 32768, 61440};
    int worst = 0;
    uint64_t bytes = 0, bad = 0, changed = 0;
    for (unsigned j = 0; j < sizeof(offsets) / sizeof(*offsets); ++j)
        @autoreleasepool {
            uint32_t y = offsets[j];
            readback(ref, nil, dst, y, a);
            readback(ref, nil, dst, (y + 1) % PERIOD, b);
            for (unsigned k = 0; k < sizeof(fractions) / sizeof(*fractions); ++k) {
                uint32_t f = fractions[k], packed = glideUniform(y + f / 65536., PERIOD);
                readback(smooth, nil, dst, packed, c);
                if (modern) {
                    readback(smooth, modern, dst, packed, e);
                    assert(memcmp(c, e, n) == 0);
                }
                if (!f) assert(memcmp(a, c, n) == 0);
                for (size_t i = 0; i < n; ++i) {
                    int expected = (a[i] * (65536 - f) + b[i] * f + 32768) / 65536;
                    int delta = abs(expected - c[i]);
                    if (delta > worst) worst = delta;
                    if (delta > 2) {
                        if (!bad)
                            fprintf(stderr,
                                    "outlier width=%u cards=%d y=%u f=%u x=%zu row=%zu values %u,%u => %u "
                                    "ideal %d\n",
                                    w, cards, y, f, i / 4 % w, i / (4 * w), a[i], b[i], c[i], expected);
                        bad++;
                    }
                    if (f && c[i] != a[i] && c[i] != b[i]) changed++;
                }
                bytes += n;
            }
        }
    printf("Glide variant=%d bytes=%lu %ux%u cards=%d Metal4=%d %llu bytes, max channel error %d, >2 errors "
           "%llu, interpolated %llu\n",
           mode, (unsigned long)smooth->resourceBytes, w, h, cards, modern != nil, bytes, worst, bad, changed);
    fflush(stdout);
    assert(changed && !bad);
    free(a);
    free(b);
    free(c);
    free(e);
}

int main(void) {
    DrawMode variants[] = {Glide, GlideTrim, GlideLinear, GlideCompact, GlideSpans, GlideCache, GlideCompute};
    for (unsigned i = 0; i < sizeof(variants) / sizeof(*variants); ++i) {
        @autoreleasepool {
            compare(987, 193, NO, variants[i]);
        }
        @autoreleasepool {
            compare(1440, 288, NO, variants[i]);
        }
        @autoreleasepool {
            compare(1191, 357, YES, variants[i]);
        }
    }
    return 0;
}
