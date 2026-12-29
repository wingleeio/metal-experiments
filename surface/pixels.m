// Hardware image test. No window, display link, input capture or power sample.
// CARenderer draws into a readable Metal texture. The reference is an independent
// instanced draw of the original opaque document at integer coordinates.
#import "Surface.h"
#import "Glide.h"
#include <assert.h>
#include <stdio.h>

static void pixels(unsigned w, unsigned h, BOOL cards, unsigned scale, const uint32_t *positions,
                   size_t count) {
    Renderer *original = [[Renderer alloc] initWithWidth:w
                                                  height:h
                                                    mode:Retained
                                                  scenes:1
                                                  verify:NO
                                                   cards:cards];
    CGImageRef image = [original copyRows];
    CFDataRef data = CGDataProviderCopyData(CGImageGetDataProvider(image));
    const uint8_t *document = CFDataGetBytePtr(data);
    size_t stride = CGImageGetBytesPerRow(image);
    assert(stride >= w * 4 && (size_t)CFDataGetLength(data) >= PERIOD * stride);
    CGImageRelease(image);

    SurfaceData sheet = {0};
    IOSurfaceRef surface;
    @autoreleasepool {
        Renderer *maker = [[Renderer alloc] initWithWidth:w
                                                   height:h
                                                     mode:GlideMap
                                                   scenes:1
                                                   verify:NO
                                                    cards:cards];
        surface = paintSurface(maker, &sheet);
    }
    assert(surface && IOSurfaceGetWidth(surface) == w && IOSurfaceGetHeight(surface) == PERIOD + 2);
    MTLTextureDescriptor *desc =
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                           width:w
                                                          height:h
                                                       mipmapped:NO];
    desc.storageMode = MTLStorageModeShared;
    desc.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> dest = [original->device newTextureWithDescriptor:desc];
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CARenderer *ca = [CARenderer rendererWithMTLTexture:dest
                                                options:@{
                                                    kCARendererColorSpace : (__bridge id)color,
                                                    kCARendererMetalCommandQueue : original->queue
                                                }];
    assert(dest && ca);
    CGColorSpaceRelease(color);
    CGRect viewport = CGRectMake(0, 0, w, h);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    ca.bounds = viewport;
    CALayer *root = [CALayer layer], *window = [CALayer layer];
    root.frame = viewport;
    window.bounds = CGRectMake(0, 0, (double)w / scale, (double)h / scale);
    window.anchorPoint = CGPointZero;
    window.position = CGPointZero;
    window.masksToBounds = YES;
    window.transform = CATransform3DMakeScale(scale, scale, 1);
    CALayer *animated = scrollPages(surface, w, h, scale);
    assert(animated.sublayers.count == 2);
    for (CALayer *child in animated.sublayers)
        assert(child.contents == (__bridge id)surface);
    [window addSublayer:animated];
    [root addSublayer:window];
    ca.layer = root;
    [CATransaction commit];
    CFRelease(surface);

    size_t length = (size_t)w * h * 4;
    uint8_t *observed = malloc(length);
    assert(observed);
    for (size_t n = 0; n < count; ++n)
        @autoreleasepool {
            uint32_t q = positions[n];
            assert(q < (PERIOD << 16));
            double y = q / 65536.;
            unsigned first = q >> 16, f = q & 65535;
            const uint8_t *edge = (const uint8_t *)surfaceColumn(&sheet, glideUniform(y, PERIOD), h);
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            animated.transform = scrollTransform(y, scale);
            [CATransaction commit];
            [CATransaction flush];
            [ca beginFrameAtTime:CACurrentMediaTime() timeStamp:NULL];
            [ca addUpdateRect:viewport];
            [ca render];
            [ca endFrame];
            id<MTLCommandBuffer> fence = [original->queue commandBuffer];
            [fence commit];
            [fence waitUntilCompleted];
            assert(fence.status == MTLCommandBufferStatusCompleted);
            [dest getBytes:observed bytesPerRow:w * 4 fromRegion:MTLRegionMake2D(0, 0, w, h) mipmapLevel:0];
            int worst = 0, stripError = 0;
            int64_t num = 0, den = 0;
            for (unsigned j = 0; j < h; j++) {
                const uint8_t *a = document + ((first + j) % PERIOD) * stride;
                const uint8_t *b = document + ((first + j + 1) % PERIOD) * stride;
                // CARenderer's texture origin is the opposite of the source raster.
                const uint8_t *o = observed + (h - 1 - j) * w * 4;
                for (unsigned i = 0; i < w * 4; i++) {
                    int target = (int)((a[i] * (65536 - f) + b[i] * f + 32768) >> 16);
                    int delta = (int)b[i] - a[i];
                    worst = MAX(worst, abs(o[i] - target));
                    if (i < 4) stripError = MAX(stripError, abs(edge[j * 4 + i] - target));
                    num += ((int)o[i] - a[i]) * delta;
                    den += delta * delta;
                }
            }
            printf("%u,%u,%u,%u,%u,%zu,%d,%d,%lld,%lld\n", w, h, cards, scale, q, length, worst, stripError,
                   (long long)num, (long long)den);
            assert(stripError == 0 && worst <= (int)(f != 0));
            if (den && h > 1) assert(fabs((double)num / den - f / 65536.) < .004);
        }
    free(observed);
    CFRelease(data);
}
int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        setbuf(stdout, NULL);
        puts("width,height,cards,scale,q16,bytes,max_error,edge_error,projection,energy");
        uint32_t q[128] = {0,
                           1,
                           1024,
                           2048,
                           8192,
                           32768,
                           65535,
                           65536,
                           65537,
                           25 * 65536 + 32768,
                           95 * 65536 + 2048,
                           96 * 65536,
                           2320 * 65536 + 32768,
                           PERIOD * 65536 - 1,
                           PERIOD * 65536 - 2048,
                           PERIOD * 65536 - 32768,
                           PERIOD * 65536 - 65536};
        const size_t base = 17;
        size_t n = base;
        while (n < sizeof(q) / sizeof(*q) && scanf("%u", &q[n]) == 1)
            ++n;
        assert(feof(stdin) && n == base + 85);
        @autoreleasepool {
            pixels(1440, 900, NO, 2, q, n);
        }
        @autoreleasepool {
            pixels(1531, 961, YES, 2, q, n);
        }
        @autoreleasepool {
            pixels(800, 1, NO, 2, q, base);
        }
        @autoreleasepool {
            pixels(1025, 3072, YES, 1, q, base);
        }
        @autoreleasepool {
            pixels(2608, 1600, YES, 2, q, base);
        }
    }
    return 0;
}
