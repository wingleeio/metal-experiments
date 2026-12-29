// Offscreen diagnostics only. Called from pixels.m after building the same Dream library.
#import <CommonCrypto/CommonDigest.h>
#include <limits.h>

static Renderer *rendererForStops(unsigned w, unsigned h, BOOL cards, DrawMode mode) {
    return [[Renderer alloc] initWithWidth:w height:h mode:mode scenes:1 verify:NO cards:cards];
}

static void checkStops(BOOL cards, BOOL wide) {
    if (@available(macOS 26.0, *)) {
        const unsigned w = wide ? 1531 : 1440, h = wide ? 961 : 900;
        const size_t n = (size_t)w * h * 4;
        Renderer *integer = rendererForStops(w, h, cards, Retained);
        Renderer *linear = rendererForStops(w, h, cards, GlideLinear);
        Renderer *map = rendererForStops(w, h, cards, GlideMap);
        assert(integer && linear && map);
        MetalFour *linear4 = [[MetalFour alloc] initWithRenderer:linear layer:nil];
        MetalFour *map4 = [[MetalFour alloc] initWithRenderer:map layer:nil];
        assert(linear4 && map4);
        [linear4 pinScene];
        [map4 pinScene];

        MTLTextureDescriptor *d =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:w
                                                              height:h
                                                           mipmapped:NO];
        d.storageMode = MTLStorageModeShared;
        d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderWrite;
        id<MTLTexture> target = [integer->device newTextureWithDescriptor:d];
        uint8_t *a = malloc(n), *b = malloc(n), *out = malloc(n), *other = malloc(n);
        assert(a && b && out && other && target && n <= UINT_MAX);
        puts("q16,bytes,comparisons,numerator,denominator,max_error,changed_bytes,sha256");
        unsigned last = 0, index = 0;
        char line[32];
        while (fgets(line, sizeof(line), stdin))
            @autoreleasepool {
                char *end = NULL;
                unsigned long value = strtoul(line, &end, 10);
                if (end == line || strcmp(end, "\n") || value >= PERIOD * 65536ul || (index && value <= last)) {
                    fprintf(stderr, "Expected increasing Q16 positions, one per line\n");
                    exit(2);
                }
                unsigned position = (unsigned)value, y = position >> 16, phase = position & 65535u;
                if (!index || y != (last >> 16)) {
                    readImage(integer, nil, target, y, a, 0);
                    readImage(integer, nil, target, (y + 1) % PERIOD, b, 0);
                }
                last = position;
                unsigned packed = y | (phase << 16), slot = index++ % SLOTS;
                readImage(linear, nil, target, packed, out, slot);
                for (unsigned i = 0; i < 3; i++) {
                    readImage(i ? map : linear, i == 0 ? linear4 : (i == 1 ? nil : map4), target, packed, other,
                              slot);
                    if (memcmp(other, out, n)) {
                        fprintf(stderr, "Image mismatch at Q16 %u path %u\n", position, i);
                        exit(1);
                    }
                }
                int64_t num = 0, den = 0;
                unsigned changed = 0;
                int maximum = 0;
                unsigned outliers = 0;
                for (size_t j = 0; j < n; j++) {
                    const int slope = (int)b[j] - a[j];
                    const int delta = (int)out[j] - a[j];
                    num += (int64_t)delta * slope;
                    den += (int64_t)slope * slope;
                    changed += delta != 0;
                    const int expected = (a[j] * (65536 - phase) + b[j] * phase + 32768) >> 16;
                    const int error = abs(expected - (int)out[j]);
                    if (error > maximum) maximum = error;
                    if (error > 1) outliers++;
                }
                assert(den > 0);
                if (outliers)
                    fprintf(stderr, "Q16 %u has %u channels beyond one code value out of %zu (max %d)\n",
                            position, outliers, n, maximum);
                unsigned char digest[CC_SHA256_DIGEST_LENGTH];
                assert(CC_SHA256(out, (CC_LONG)n, digest));
                printf("%u,%zu,3,%lld,%lld,%d,%u,", position, n, (long long)num, (long long)den, maximum,
                       changed);
                for (size_t i = 0; i < sizeof(digest); i++)
                    printf("%02x", digest[i]);
                putchar('\n');
            }
        if (ferror(stdin) || !index) exit(2);
        free(a);
        free(b);
        free(out);
        free(other);
    } else {
        fprintf(stderr, "This readback checks both Metal APIs. Metal 4 is required.\n");
        exit(2);
    }
}
