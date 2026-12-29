// Two-slot offscreen CARenderer benchmark. No display link or window.
#import "Center.h"
#import "MeasuredQueue.h"
#import "Usage.h"
#import "Shapes.h"
#import "Timing.h"
#include <CommonCrypto/CommonDigest.h>
#include <math.h>

enum { Capacity = 4096, N = 2 };
static unsigned W = 1531, H = 961, limit;
static BOOL cards = YES;
static double scale = 2.;
static BandPlan bands;
static CenterSampling sampling;
Shape tile;
char compactMode = 'D';

typedef struct {
    unsigned q, waited;
    double due, arrive, begin, encoded, producer, layer, composition, returned;
    double start, end, caStart, caEnd;
} Tick;
static Tick rows[Capacity];
static unsigned count;
static double duration;
static BOOL cached, center, validation, sweep;
static Renderer *source;
static MeasuredQueue *meter;
static id<MTLDevice> device;
static IOSurfaceRef image[N];
static id<MTLTexture> frame[N], target;
static CALayer *root, *moving;
static id<MTLCommandQueue> caQueue;
static CARenderer *ca;
static SurfaceData page;
static id<MTLCommandBuffer> drawing[N], composing[N];
static Tick *pending[N];
static uint8_t *output, *reference;
static size_t stride, storageBytes;
static double totalPaint;

static void readInput(void) {
    assert(scanf("%u%lf", &count, &duration) == 2 && count && count <= Capacity && duration > 0. &&
           duration < 20.);
    double prior = -1.;
    for (unsigned i = 0; i < count; i++) {
        Tick *r = rows + i;
        assert(scanf("%lf%u", &r->due, &r->q) == 2 && r->due >= 0 && r->due > prior && r->due < duration &&
               r->q < (PERIOD << 16));
        if (!cached || sweep) assert(!(r->q & 65535u));
        prior = r->due;
    }
    char c;
    assert(scanf(" %c", &c) == EOF);
}
static IOSurfaceRef viewport(void) CF_RETURNS_RETAINED {
    NSDictionary *properties = @{
        (__bridge NSString *)kIOSurfaceWidth : @(W),
        (__bridge NSString *)kIOSurfaceHeight : @(H),
        (__bridge NSString *)kIOSurfaceBytesPerElement : @4,
        (__bridge NSString *)kIOSurfacePixelFormat : @(0x42475241u)
    };
    IOSurfaceRef pixels = IOSurfaceCreate((__bridge CFDictionaryRef)properties);
    assert(pixels);
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CFPropertyListRef profile = CGColorSpaceCopyPropertyList(color);
    IOSurfaceSetValue(pixels, kIOSurfaceColorSpace, profile);
    CFRelease(profile);
    CGColorSpaceRelease(color);
    return pixels;
}
static Renderer *make(DrawMode mode) {
    Renderer *r = [[Renderer alloc] initWithWidth:W height:H mode:mode scenes:1 verify:NO cards:cards];
    assert(r && r->queue);
    return r;
}
static void prepareSource(void) {
    @autoreleasepool {
        source = make(cached ? GlideMap : Retained);
        device = source->device;
        if (cached) {
            image[0] = paintBands(source, &page, &bands, limit);
            assert(bands.width == W && bands.storage <= W && bands.count <= limit);
            if (validation) {
                fprintf(stderr, "width %u storage %u bands %u bytes %zu", W, bands.storage, bands.count,
                        page.bytes);
                for (unsigned i = 0; i < bands.count; i++)
                    fprintf(stderr, " %u-%u", bands.runs[i].start, bands.runs[i].end);
                fprintf(stderr, "\n");
            }
            assert(image[0] && page.gpuSeconds > 0);
            storageBytes = page.bytes;
            totalPaint = page.gpuSeconds;
            source->queue = nil;
            source = nil;
            return;
        }
        for (unsigned k = 0; k < N; k++) {
            image[k] = viewport();
            storageBytes += IOSurfaceGetAllocSize(image[k]);
            MTLTextureDescriptor *d =
                [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                   width:W
                                                                  height:H
                                                               mipmapped:NO];
            d.storageMode = MTLStorageModeShared;
            d.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
            frame[k] = [device newTextureWithDescriptor:d iosurface:image[k] plane:0];
            assert(frame[k]);
        }
        source->queue = nil;
    }
}
static void prepareCompositor(void) {
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
    meter = [MeasuredQueue new];
    meter->owner = pthread_self();
    meter->delegate = caQueue;
    if (!cached) {
        meter->ready = [device newEvent];
        assert(meter->ready);
    }
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:H
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    target = [device newTextureWithDescriptor:d];
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    ca = [CARenderer rendererWithMTLTexture:target
                                    options:@{
                                        kCARendererColorSpace : (__bridge id)color,
                                        kCARendererMetalCommandQueue : meter
                                    }];
    CGColorSpaceRelease(color);
    assert(ca && caQueue && target);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    root = [CALayer layer];
    root.frame = CGRectMake(0, 0, W, H);
    CALayer *clip = [CALayer layer];
    clip.bounds = CGRectMake(0, 0, W / scale, H / scale);
    clip.position = clip.anchorPoint = CGPointZero;
    clip.masksToBounds = YES;
    clip.transform = CATransform3DMakeScale(scale, scale, 1);
    if (cached)
        moving = center ? centerPages(image[0], &bands, H, scale) : bandPages(image[0], &bands, H, scale);
    else {
        moving = [CALayer layer];
        moving.frame = clip.bounds;
        moving.opaque = YES;
        moving.contentsScale = scale;
    }
    assert(moving);
    if (center) prepareSampling(&sampling, moving, &bands);
    [clip addSublayer:moving];
    [root addSublayer:clip];
    ca.bounds = root.bounds;
    ca.layer = root;
    [CATransaction commit];
    [CATransaction flush];
}
static void finishSlot(unsigned k, Tick *incoming) {
    Tick *r = pending[k];
    if (!r) return;
    id<MTLCommandBuffer> a = drawing[k], b = composing[k];
    assert(b && (cached == (a == nil)));
    if (b.status != MTLCommandBufferStatusCompleted) {
        if (incoming) incoming->waited |= 1;
        [b waitUntilCompleted];
    }
    assert(b.status == MTLCommandBufferStatusCompleted && b.commandQueue == caQueue);
    r->caStart = b.GPUStartTime;
    r->caEnd = b.GPUEndTime;
    assert(r->caStart > 0 && r->caEnd > r->caStart);
    if (a) {
        if (a.status != MTLCommandBufferStatusCompleted) {
            if (incoming) incoming->waited |= 2;
            [a waitUntilCompleted];
        }
        assert(a.status == MTLCommandBufferStatusCompleted && a.commandQueue == caQueue);
        r->start = a.GPUStartTime;
        r->end = a.GPUEndTime;
        assert(r->start > 0 && r->end > r->start);
    }
    composing[k] = nil;
    drawing[k] = nil;
    pending[k] = NULL;
}

static void submitFrame(Tick *r, unsigned k, double local) {
    r->arrive = CACurrentMediaTime();
    finishSlot(k, r);
    r->begin = CACurrentMediaTime();
    if (!cached) {
        id<MTLCommandBuffer> cmd = [caQueue commandBuffer];
        assert(cmd && [source encode:cmd
                                into:frame[k]
                              offset:r->q >> 16
                               scene:0
                          generation:0
                                slot:k
                                mode:Retained]);
        [cmd encodeSignalEvent:meter->ready value:++meter->sequence];
        r->encoded = CACurrentMediaTime();
        [cmd commit];
        r->producer = CACurrentMediaTime();
        drawing[k] = cmd;
    } else
        r->encoded = r->producer = r->begin;
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    if (center) sampleCenters(&sampling, !(r->q & 65535));
    if (cached)
        moving.transform = scrollTransform(r->q / 65536., scale);
    else
        moving.contents = (__bridge id)image[k];
    [CATransaction commit];
    [CATransaction flush];
    r->layer = CACurrentMediaTime();
    [ca beginFrameAtTime:local timeStamp:NULL];
    [ca addUpdateRect:ca.bounds];
    [ca render];
    [ca endFrame];
    r->composition = CACurrentMediaTime();
    assert(meter->created == 1 && meter->recorded);
    composing[k] = meter->recorded;
    pending[k] = r;
    meter->recorded = nil;
    meter->created = 0;
    r->returned = CACurrentMediaTime();
}
static void originalRows(void) {
    @autoreleasepool {
        Renderer *r = make(Retained);
        CGImageRef original = [r copyRows];
        stride = CGImageGetBytesPerRow(original);
        CFDataRef rows = CGDataProviderCopyData(CGImageGetDataProvider(original));
        assert(stride >= 4 * W && (size_t)CFDataGetLength(rows) >= stride * PERIOD);
        reference = malloc(stride * PERIOD);
        assert(reference);
        memcpy(reference, CFDataGetBytePtr(rows), stride * PERIOD);
        CFRelease(rows);
        CGImageRelease(original);
    }
    if (cached) {
        IOSurfaceRef pageRef = image[0];
        assert(!IOSurfaceLock(pageRef, kIOSurfaceLockReadOnly, NULL));
        size_t col = IOSurfaceGetBytesPerRow(pageRef);
        uint8_t *base = IOSurfaceGetBaseAddress(pageRef);
        for (unsigned i = 0; i < PERIOD + 2; i++) {
            const uint8_t *a = reference + (i % PERIOD) * stride;
            for (unsigned x = 0; x < W; x++) {
                unsigned bx = bandColumn(&bands, x);
                assert(bx < bands.storage && !memcmp(a + x * 4, base + i * col + bx * 4, 4));
            }
        }
        assert(!IOSurfaceUnlock(pageRef, kIOSurfaceLockReadOnly, NULL));
    }
}
static void readTarget(char hash[65]) {
    size_t line = W * 4;
    if (!output) output = malloc(line * H);
    assert(output);
    [target getBytes:output bytesPerRow:line fromRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0];
    // Flip the offscreen render target into document order.
    uint8_t tmp[W * 4];
    for (unsigned j = 0; j < H / 2; j++) {
        uint8_t *top = output + j * line, *bottom = output + (H - j - 1) * line;
        memcpy(tmp, top, line);
        memcpy(top, bottom, line);
        memcpy(bottom, tmp, line);
    }
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(output, (CC_LONG)(line * H), digest);
    for (unsigned j = 0; j < sizeof digest; j++)
        sprintf(hash + 2 * j, "%02x", digest[j]);
}
static void checkFrame(unsigned i, unsigned k) {
    Tick *r = rows + i;
    if (sweep) {
        size_t line = W * 4;
        if (!output) output = malloc(line * H);
        assert(output && r->q == (i << 16));
        [target getBytes:output bytesPerRow:line fromRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0];
        for (unsigned j = 0; j < H; j++) {
            if (memcmp(output + line * (H - j - 1), reference + stride * ((i + j) % PERIOD), line)) {
                fprintf(stderr, "Integer mismatch at offset %u row %u\n", i, j);
                abort();
            }
        }
        return;
    }
    char hex[65];
    readTarget(hex);
    unsigned y = r->q >> 16, f = r->q & 65535u;
    int largest = 0;
    uint64_t different = 0;
    int64_t num = 0, den = 0;
    for (unsigned j = 0; j < H; ++j) {
        const uint8_t *a = reference + stride * ((j + y) % PERIOD);
        const uint8_t *b = reference + stride * ((j + y + 1) % PERIOD);
        const uint8_t *o = output + W * 4 * j;
        for (unsigned x = 0; x < 4 * W; x++) {
            int delta = b[x] - a[x];
            int expected = (a[x] * (65536 - f) + b[x] * f + 32768) >> 16;
            int d = abs(o[x] - expected);
            largest = MAX(largest, d);
            different += d != 0;
            num += ((int)o[x] - a[x]) * delta;
            den += delta * delta;
        }
    }
    // The full-frame foreground must arrive in the composed output.
    if (!cached) {
        size_t size = W * H * 4;
        uint8_t *fg = malloc(size);
        assert(fg);
        [frame[k] getBytes:fg bytesPerRow:W * 4 fromRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0];
        assert(!memcmp(output, fg, size));
        free(fg);
    }
    assert(den > 0);
    printf("%u,%u,%s,%d,%llu,%lld,%lld\n", i, r->q, hex, largest, different, num, den);
}

static int measure(char arm, unsigned phase) {
    readInput();
    double initial = cpu();
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    double rate = 1.e9 * tb.denom / tb.numer;
    int timer = kqueue();
    assert(timer >= 0);
    prepareSource();
    recordedTime(timer, mach_absolute_time() + (uint64_t)(rate * .15));
    double setup = cpu() - initial;
    MemoryUsage ready = memoryUsage();
    @autoreleasepool {
        prepareCompositor();
    }
    double local = CACurrentMediaTime() + 60.;
    for (unsigned i = 0; i < 16; ++i)
        @autoreleasepool {
            Tick t = {.q = rows[i % count].q};
            submitFrame(&t, i % N, local - 1. + i / 120.);
            finishSlot(i % N, NULL);
        }
    recordedTime(timer, mach_absolute_time() + (uint64_t)(rate * .2));
    if (validation) {
        originalRows();
        if (!sweep) puts("i,q16,sha256,max_error,different,numerator,denominator");
    }
    // The same fractional phase in the 120 Hz absolute clock for each
    // process in one block. No claim about the physical display phase.
    double period = rate / 120.;
    uint64_t origin = (uint64_t)llround((ceil(mach_absolute_time() / period) + 3. + phase / 12.) * period);
    MemoryUsage pre = memoryUsage();
    recordedTime(timer, origin);
    struct rusage_info_v6 before = account();
    double first = cpu(), begin = CACurrentMediaTime();
    for (unsigned i = 0; i < count; i++)
        @autoreleasepool {
            if (!validation) recordedTime(timer, origin + (uint64_t)(rows[i].due * rate));
            submitFrame(rows + i, i % N, local + rows[i].due);
            if (validation) {
                finishSlot(i % N, NULL);
                checkFrame(i, i % N);
            }
        }
    if (validation) {
        if (sweep) {
            assert(count == PERIOD);
            printf("%u,%u,%u,%u,0\n", W, H, (unsigned)scale, count);
        }
        return 0;
    }
    for (unsigned j = 0; j < N; j++)
        finishSlot((count + j) % N, NULL);
    double drained = CACurrentMediaTime();
    recordedTime(timer, origin + (uint64_t)(duration * rate));
    double end = CACurrentMediaTime();
    double used = cpu() - first;
    struct rusage_info_v6 after = account();
    MemoryUsage post = memoryUsage();
    long thermal = NSProcessInfo.processInfo.thermalState;
    assert(!close(timer) && after.ri_energy_nj > before.ri_energy_nj && used > 0);
    char hash[65];
    readTarget(hash);
    printf("{\"arm\":\"%c\",\"phase\":%u,\"ticks\":%llu,\"rate\":%.6f,\"count\":%u,"
           "\"begin\":%.9f,\"end\":%.9f,\"drained\":%.9f,\"setup_cpu_s\":%.9f,\"paint_gpu_s\":%.9f,"
           "\"storage\":%zu,\"width\":%u,\"bands\":%u,\"cpu_s\":%.9f,\"energy_nj\":%llu,\"instructions\":%llu,"
           "\"source_bytes\":%llu,\"pre_bytes\":%llu,\"post_bytes\":%llu,\"peak_bytes\":%llu,"
           "\"thermal\":%ld,\"last\":\"%s\"}\n",
           arm, phase, origin, rate, count, begin, end, drained, setup, totalPaint, storageBytes,
           cached ? bands.storage : W, bands.count, used, after.ri_energy_nj - before.ri_energy_nj,
           after.ri_instructions - before.ri_instructions, ready.footprint, pre.footprint, post.footprint,
           after.ri_lifetime_max_phys_footprint, thermal, hash);
    puts("i,q16,due,arrive,begin,encoded,producer,layer,composition,returned,app_start,app_end,ca_start,ca_end,"
         "waited");
    for (unsigned i = 0; i < count; i++) {
        const Tick *t = rows + i;
        printf("%u,%u,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%u\n", i, t->q, t->due,
               t->arrive, t->begin, t->encoded, t->producer, t->layer, t->composition, t->returned, t->start,
               t->end, t->caStart, t->caEnd, t->waited);
    }
    return thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if ((argc != 3 && argc != 5) || !chooseShape("6") || strlen(argv[1]) != 1 ||
            !strchr("ABCDEF", argv[1][0]))
            return 2;
        char arm = argv[1][0];
        cached = arm != 'A';
        center = arm == 'E' || arm == 'F';
        limit = arm == 'C' || arm == 'E' ? 2 : arm == 'D' || arm == 'F' ? 4 : 0;
        sweep = !strcmp(argv[2], "sweep");
        validation = sweep || !strcmp(argv[2], "audit");
        if (argc == 5) {
            if (!validation) return 2;
            if (!strcmp(argv[3], "list")) {
                W = 1440;
                H = 900;
                cards = NO;
            } else if (!strcmp(argv[3], "edge")) {
                W = 801;
                H = 127;
                cards = NO;
            } else if (strcmp(argv[3], "cards"))
                return 2;
            if (!strcmp(argv[4], "1"))
                scale = 1.;
            else if (strcmp(argv[4], "2"))
                return 2;
        }
        unsigned phase = 0;
        if (!validation) {
            char *tail = NULL;
            unsigned long n = strtoul(argv[2], &tail, 10);
            if (!*argv[2] || *tail || n >= 12) return 2;
            phase = (unsigned)n;
        }
        if (pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0) ||
            qos_class_self() != QOS_CLASS_USER_INTERACTIVE)
            return 4;
        int status = measure(arm, phase);
        ca.layer = nil;
        for (unsigned i = 0; i < N; i++)
            if (image[i]) CFRelease(image[i]);
        free(reference);
        free(output);
        return status;
    }
}
