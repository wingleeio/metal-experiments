// Headless Core Animation image gate. No application, window, display link,
// or CAMetalLayer. The offscreen renderer supplies its own sample times.
#import "Layer.h"
#include <CommonCrypto/CommonDigest.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    unsigned w, h;
    double scale;
    size_t stride;
    uint8_t *bytes;
    const uint8_t *rows;
} Check;
static Check image;
static CARenderer *ca;
static CALayer *content;
static id<MTLCommandQueue> queue;
static id<MTLTexture> dest;

static CFDataRef prepare(unsigned w, unsigned h, BOOL cards, double scale) CF_RETURNS_RETAINED {
    image.w = w;
    image.h = h;
    image.scale = scale;
    image.bytes = malloc((size_t)w * h * 4);
    Renderer *original = [[Renderer alloc] initWithWidth:w
                                                  height:h
                                                    mode:Retained
                                                  scenes:1
                                                  verify:NO
                                                   cards:cards];
    CGImageRef source = [original copyRows];
    CFDataRef data = CGDataProviderCopyData(CGImageGetDataProvider(source));
    image.rows = CFDataGetBytePtr(data);
    image.stride = CGImageGetBytesPerRow(source);
    CGImageRelease(source);
    assert(image.bytes && image.stride >= w * 4 && (size_t)CFDataGetLength(data) >= image.stride * PERIOD);
    queue = original->queue;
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
    assert(surface && sheet.bytes >= (size_t)w * (PERIOD + 2) * 4);
    MTLTextureDescriptor *desc =
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                           width:w
                                                          height:h
                                                       mipmapped:NO];
    desc.storageMode = MTLStorageModeShared;
    desc.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    dest = [original->device newTextureWithDescriptor:desc];
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    ca = [CARenderer rendererWithMTLTexture:dest
                                    options:@{
                                        kCARendererColorSpace : (__bridge id)color,
                                        kCARendererMetalCommandQueue : queue
                                    }];
    CGColorSpaceRelease(color);
    assert(dest && ca);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    CGRect viewport = CGRectMake(0, 0, w, h);
    ca.bounds = viewport;
    CALayer *root = [CALayer layer], *clip = [CALayer layer];
    root.frame = viewport;
    clip.bounds = CGRectMake(0, 0, w / scale, h / scale);
    clip.anchorPoint = CGPointZero;
    clip.position = CGPointZero;
    clip.masksToBounds = YES;
    clip.transform = CATransform3DMakeScale(scale, scale, 1);
    content = scrollPages(surface, w, h, scale);
    assert(content.sublayers.count == 2);
    for (CALayer *page in content.sublayers)
        assert(page.contents == (__bridge id)surface);
    [clip addSublayer:content];
    [root addSublayer:clip];
    ca.layer = root;
    [CATransaction commit];
    [CATransaction flush];
    CFRelease(surface);
    return data;
}

static void readPicture(double when) {
    [ca beginFrameAtTime:when timeStamp:NULL];
    [ca addUpdateRect:ca.bounds];
    [ca render];
    [ca endFrame];
    // Serialize readback only in the image audit, on CARenderer's own queue.
    id<MTLCommandBuffer> check = [queue commandBuffer];
    [check commit];
    [check waitUntilCompleted];
    assert(check.status == MTLCommandBufferStatusCompleted);
    [dest getBytes:image.bytes
        bytesPerRow:image.w * 4
         fromRegion:MTLRegionMake2D(0, 0, image.w, image.h)
        mipmapLevel:0];
}

static void measureImage(unsigned index, char mode, unsigned i, double expected, double time, double mutation) {
    @autoreleasepool {
        readPicture(time);
        double target = glideWrap(expected, PERIOD);
        uint32_t q = (uint32_t)llround(target * 65536.) % (PERIOD << 16);
        unsigned whole = q >> 16, f = q & 65535;
        int maxError = 0;
        uint64_t differs = 0;
        int64_t num = 0, den = 0;
        for (unsigned j = 0; j < image.h; j++) {
            const uint8_t *a = image.rows + ((whole + j) % PERIOD) * image.stride;
            const uint8_t *b = image.rows + ((whole + j + 1) % PERIOD) * image.stride;
            const uint8_t *o = image.bytes + (size_t)(image.h - 1 - j) * image.w * 4;
            for (unsigned x = 0; x < 4 * image.w; x++) {
                int ideal = (a[x] * (65536 - f) + b[x] * f + 32768) >> 16;
                int error = abs(o[x] - ideal);
                maxError = MAX(maxError, error);
                differs += error != 0;
                int delta = (int)b[x] - a[x];
                num += ((int)o[x] - a[x]) * delta;
                den += delta * delta;
            }
        }
        unsigned char hash[CC_SHA256_DIGEST_LENGTH];
        CC_SHA256(image.bytes, (CC_LONG)(image.w * image.h * 4), hash);
        assert(den > 0);
        printf("%u,%c,%u,%u,%u,%d,%llu,%lld,%lld,%.6f,", index, mode, i, q, image.w * image.h * 4, maxError,
               differs, num, den, mutation * 1.e6);
        for (unsigned k = 0; k < sizeof hash; k++)
            printf("%02x", hash[k]);
        putchar('\n');
    }
}

static double setPosition(double y) {
    double start = CACurrentMediaTime();
    coastContact(content, glideWrap(y, PERIOD), image.scale);
    [CATransaction flush];
    return CACurrentMediaTime() - start;
}
static double install(const Coast *c, double when) {
    double start = CACurrentMediaTime();
    assert(coastInstall(content, c, image.h, image.scale, when));
    [CATransaction flush];
    return CACurrentMediaTime() - start;
}
static void exercise(unsigned idNumber, const Coast *plan, double clock) {
    // Reference hand-positions the layer at each half-period sample.
    unsigned n = 2 * (plan->count - 1);
    double step = plan->period / 2.;
    for (unsigned i = 0; i <= n + 2; i++) {
        double y = coastAt(plan, step * i);
        double update = setPosition(y);
        measureImage(idNumber, 'M', i, y, clock + step * i, update);
    }
    // No layer updates after one keyframe installation, even through rest.
    clock += .25;
    double update = install(plan, clock);
    for (unsigned i = 0; i <= n + 2; i++) {
        double y = coastAt(plan, step * i);
        measureImage(idNumber, 'K', i, y, clock + step * i, i ? 0. : update);
    }
    // A new finger contact must remove the previous animation immediately.
    clock += .25;
    update = install(plan, clock);
    measureImage(idNumber, 'I', 0, plan->y[0], clock, update);
    const double finger = 377.;
    update = setPosition(finger);
    assert(![content animationForKey:@"momentum"]);
    measureImage(idNumber, 'I', 1, finger, clock + step, update);
    measureImage(idNumber, 'I', n + 2, finger, clock + step * (n + 2), 0.);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2) return 2;
        BOOL cards = !strcmp(argv[1], "cards"), wide = !strcmp(argv[1], "wide");
        if (!cards && !wide && strcmp(argv[1], "list")) return 2;
        CFDataRef data = prepare(cards || wide ? 1531 : 1440, cards || wide ? 961 : 900, cards, 2.);
        double epoch = CACurrentMediaTime() + 60.;
        readPicture(epoch);
        puts("case,mode,index,q16,bytes,max_error,different,numerator,denominator,mutation_us,sha256");
        unsigned number, count, seen = 0;
        while (scanf("%u%u", &number, &count) == 2)
            @autoreleasepool {
                assert(number == ++seen && count >= 2 && count <= CoastLimit);
                Coast c = {.count = count, .period = 1. / 120.};
                for (unsigned k = 0; k < count; k++)
                    assert(scanf("%lf", c.y + k) == 1 && isfinite(c.y[k]));
                exercise(number, &c, epoch + number);
            }
        ca.layer = nil;
        free(image.bytes);
        CFRelease(data);
        return seen && feof(stdin) && !ferror(stdin) && !fflush(stdout) ? 0 : 1;
    }
}
