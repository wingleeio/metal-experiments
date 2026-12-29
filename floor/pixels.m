// Full native-size byte comparison against Glide. The original independent
// adjacent-integer interpolation test is still run by check-glide.sh.
#import "Renderer.h"
#import "Metal4.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static BOOL lookup, flat, indexed4;

static void readImage(Renderer *r, id four, id<MTLTexture> t, unsigned y, uint8_t *bytes, unsigned slot) {
    @autoreleasepool {
        if (four) {
            if (@available(macOS 26.0, *)) {
                assert([(MetalFour *)four testInto:t offset:y slot:slot]);
            } else
                abort();
        } else {
            id<MTLCommandBuffer> cmd = [r->queue commandBuffer];
            assert([r encode:cmd into:t offset:y scene:0 generation:0 slot:slot mode:r->mode]);
            [cmd commit];
            [cmd waitUntilCompleted];
            assert(cmd.status == MTLCommandBufferStatusCompleted);
        }
        [t getBytes:bytes
            bytesPerRow:r->width * 4
             fromRegion:MTLRegionMake2D(0, 0, r->width, r->height)
            mipmapLevel:0];
    }
}

static void exact(unsigned width, unsigned height, BOOL cards, BOOL changing) {
    if (lookup) changing = NO;
    const DrawMode modes[] = {GlideCompact, GlideSpans, GlideBatches, GlideLookup, GlideMap, GlidePair};
    const char *names[] = {"compact", "opaque", "batches", "lookup", "map", "pair"};
    Renderer *ref = [[Renderer alloc] initWithWidth:width
                                             height:height
                                               mode:GlideLinear
                                             scenes:changing ? 2 : 1
                                             verify:NO
                                              cards:cards];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:width
                                                                                height:height
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget | (lookup ? MTLTextureUsageShaderWrite : 0);
    id<MTLTexture> t = [ref->device newTextureWithDescriptor:d];
    size_t bytes = (size_t)width * height * 4;
    uint8_t *a = malloc(bytes), *b = malloc(bytes);
    assert(t && a && b);
    uint32_t offsets[] = {
        0,    95,  96,  1,   3071, PERIOD - height, PERIOD - height, 94, 3071, 0, 1279, 3070, 3028,
        2695, 253, 191, 288, 2046};
    uint32_t phases[] = {0,     1,     128,   7777,  8192,  0,     21845, 21921, 32150,
                         32768, 39876, 43691, 49219, 61440, 65238, 65535, 33333, 57344};
    static_assert(sizeof(offsets) == sizeof(phases), "paired offsets");
    for (unsigned k = 0; k < sizeof(modes) / sizeof(*modes); k++)
        @autoreleasepool {
            if (indexedScene(modes[k]) != lookup) continue;
            if (!indexed4 && (modes[k] == GlideMap || modes[k] == GlidePair) != flat) continue;
            Renderer *candidate = [[Renderer alloc] initWithWidth:width
                                                           height:height
                                                             mode:modes[k]
                                                           scenes:changing ? 2 : 1
                                                           verify:NO
                                                            cards:cards];
            id modern = nil;
            if (@available(macOS 26.0, *)) {
                if ((!lookup || indexed4) && [ref->device supportsFamily:MTLGPUFamilyMetal4]) {
                    modern = [[MetalFour alloc] initWithRenderer:candidate layer:nil];
                    assert(modern);
                    if (!changing) [(MetalFour *)modern pinScene];
                }
            }
            if (indexed4 && !modern) {
                fprintf(stderr, "Metal 4 needed for the indexed compute comparison.\n");
                exit(2);
            }
            unsigned long long compared = 0;
            for (unsigned i = 0; i < sizeof(phases) / sizeof(*phases); i++) {
                if (changing) {
                    assert([ref prepareScene:0 generation:7 * i]);
                    assert([candidate prepareScene:0 generation:7 * i]);
                }
                unsigned y = offsets[i] | (phases[i] << 16);
                readImage(ref, nil, t, y, a, i % SLOTS);
                for (int path = 0; path < (modern ? 2 : 1); path++) {
                    readImage(candidate, path ? modern : nil, t, y, b, i % SLOTS);
                    if (memcmp(a, b, bytes)) {
                        for (size_t z = 0; z < bytes; ++z)
                            if (a[z] != b[z]) {
                                fprintf(stderr,
                                        "mismatch x=%zu y=%zu offset=%u fraction=%u mode=%d channel=%zu "
                                        "reference=%d candidate=%d\n",
                                        z / 4 % width, z / 4 / width, offsets[i], phases[i], modes[k], z % 4,
                                        a[z], b[z]);
                                exit(1);
                            }
                    }
                    compared += bytes;
                }
            }
            if (changing && k) {
                unsigned hits = atomic_load(&candidate->recolors);
                if (cards)
                    assert(hits == 1); // Only the first update retains its shape.
                else
                    assert(hits == sizeof(phases) / sizeof(*phases));
            }
            printf("%u,%u,%d,%d,%s,%d,%lu,%llu,0\n", width, height, cards, changing, names[k], modern != nil,
                   (unsigned long)candidate->resourceBytes, compared);
            fflush(stdout);
        }
    free(a);
    free(b);
}

#include "stop_pixels.h"

int main(int argc, char **argv) {
    if (argc == 2 && (!strcmp(argv[1], "--stops") || !strcmp(argv[1], "--stops-list") ||
                      !strcmp(argv[1], "--stops-wide"))) {
        @autoreleasepool {
            checkStops(!strcmp(argv[1], "--stops"), strcmp(argv[1], "--stops-list") != 0);
        }
        return 0;
    }
    flat = argc == 2 && !strcmp(argv[1], "--flat");
    indexed4 = argc == 2 && !strcmp(argv[1], "--indexed4");
    if (argc > 2 || (argc == 2 && !flat && !indexed4 && strcmp(argv[1], "--lookup"))) return 2;
    lookup = argc == 2;
    puts("width,height,cards,changing,path,metal4,content_bytes,bytes_compared,mismatches");
    @autoreleasepool {
        exact(800, 3072, NO, NO);
    }
    @autoreleasepool {
        exact(987, 1, YES, NO);
    }
    @autoreleasepool {
        exact(1440, 900, NO, NO);
    }
    @autoreleasepool {
        exact(1531, 961, YES, NO);
    }
    @autoreleasepool {
        exact(3024, 1964, NO, NO);
    }
    @autoreleasepool {
        exact(1363, 547, YES, YES);
    }
    @autoreleasepool {
        exact(1300, 389, NO, YES);
    }
    return 0;
}
