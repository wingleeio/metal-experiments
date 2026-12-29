// A local, serial two-stage image and cost test. No NSApplication,
// display link, window, CAMetalLayer or simulated display feedback.
#import "Surface.h"
#import "Metal4.h"
#import "Usage.h"
#import "Shapes.h"
#import "Timing.h"
#include <CommonCrypto/CommonDigest.h>
#include <math.h>

enum { W = 1531, H = 961, Capacity = 4096, N = 2 };
Shape tile;
char compactMode = 'D';

typedef struct {
    unsigned q;
    double due, begin, encoded, producer, ready, layer, composition, fence, start, end;
} Tick;
static Tick rows[Capacity];
static unsigned count;
static double duration;
static BOOL cached, integer, validation;
static Renderer *source;
static MetalFour *four;
static id<MTLDevice> device;
static IOSurfaceRef image[N];
static id<MTLTexture> frame[N], target;
static CALayer *root, *moving;
static id<MTLCommandQueue> caQueue;
static CARenderer *ca;
static SurfaceData page;
static dispatch_semaphore_t completed;
static Tick *pending;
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
        if (integer) assert(!(r->q & 65535u));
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
    Renderer *r = [[Renderer alloc] initWithWidth:W height:H mode:mode scenes:1 verify:NO cards:YES];
    assert(r && r->queue);
    return r;
}
static void prepareSource(void) {
    @autoreleasepool {
        source = make(cached || !integer ? GlideMap : Retained);
        device = source->device;
        if (cached) {
            image[0] = paintSurface(source, &page);
            assert(image[0] && page.gpuSeconds > 0);
            storageBytes = page.bytes;
            totalPaint = page.gpuSeconds;
            source->queue = nil;
            source = nil;
            return;
        }
        if (!integer) {
            four = [[MetalFour alloc] initWithRenderer:source layer:nil];
            assert(four && !four->surfaces);
            [four pinScene];
            source->queue = nil;
            completed = dispatch_semaphore_create(0);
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
            d.usage = MTLTextureUsageShaderRead |
                      (integer ? MTLTextureUsageRenderTarget : MTLTextureUsageShaderWrite);
            frame[k] = [device newTextureWithDescriptor:d iosurface:image[k] plane:0];
            assert(frame[k]);
            if (!four) continue;
            [four->resources addAllocation:frame[k]];
            four->feedback[k] = ^(id<MTL4CommitFeedback> result) {
                assert(!result.error);
                pending->start = result.GPUStartTime;
                pending->end = result.GPUEndTime;
                dispatch_semaphore_signal(completed);
            };
        }
        if (four) [four->resources commit];
    }
}
static void prepareCompositor(void) {
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:4];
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
                                        kCARendererMetalCommandQueue : caQueue
                                    }];
    CGColorSpaceRelease(color);
    assert(ca && caQueue && target);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    root = [CALayer layer];
    root.frame = CGRectMake(0, 0, W, H);
    CALayer *clip = [CALayer layer];
    clip.bounds = CGRectMake(0, 0, W * .5, H * .5);
    clip.position = clip.anchorPoint = CGPointZero;
    clip.masksToBounds = YES;
    clip.transform = CATransform3DMakeScale(2, 2, 1);
    if (cached)
        moving = scrollPages(image[0], W, H, 2.);
    else {
        moving = [CALayer layer];
        moving.frame = clip.bounds;
        moving.opaque = YES;
        moving.contentsScale = 2.;
    }
    [clip addSublayer:moving];
    [root addSublayer:clip];
    ca.bounds = root.bounds;
    ca.layer = root;
    [CATransaction commit];
    [CATransaction flush];
}
static void produce(Tick *r, unsigned slot) {
    if (cached) {
        r->ready = r->producer = r->encoded = r->begin;
        return;
    }
    if (four) {
        pending = r;
        unsigned offset = (r->q << 16) | (r->q >> 16);
        assert([four encode:frame[slot] offset:offset scene:0 slot:slot]);
        [four->options[slot] addFeedbackHandler:four->feedback[slot]];
        r->encoded = CACurrentMediaTime();
        id<MTL4CommandBuffer> list[] = {four->buffers[slot]};
        [four->commands commit:list count:1 options:four->options[slot]];
        r->producer = CACurrentMediaTime();
        // Serialize the handoff for this offscreen comparison only.
        assert(!dispatch_semaphore_wait(completed, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC)));
    } else {
        id<MTLCommandBuffer> cmd = [source->queue commandBuffer];
        assert(cmd && [source encode:cmd
                                into:frame[slot]
                              offset:r->q >> 16
                               scene:0
                          generation:0
                                slot:slot
                                mode:Retained]);
        r->encoded = CACurrentMediaTime();
        [cmd commit];
        r->producer = CACurrentMediaTime();
        [cmd waitUntilCompleted];
        assert(cmd.status == MTLCommandBufferStatusCompleted);
        r->start = cmd.GPUStartTime;
        r->end = cmd.GPUEndTime;
    }
    r->ready = CACurrentMediaTime();
    assert(r->start > 0 && r->end > r->start);
}
static void submitFrame(Tick *r, unsigned k, double local) {
    r->begin = CACurrentMediaTime();
    produce(r, k);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    if (cached)
        moving.transform = scrollTransform(r->q / 65536., 2.);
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
    id<MTLCommandBuffer> fence = [caQueue commandBuffer];
    [fence commit];
    [fence waitUntilCompleted];
    r->fence = CACurrentMediaTime();
    assert(fence.status == MTLCommandBufferStatusCompleted);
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
        for (unsigned i = 0; i < PERIOD + 2; i++)
            assert(!memcmp(reference + (i % PERIOD) * stride, base + i * col, W * 4));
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
        }
    recordedTime(timer, mach_absolute_time() + (uint64_t)(rate * .2));
    if (validation) {
        originalRows();
        puts("i,q16,sha256,max_error,different,numerator,denominator");
    }
    // The same fractional phase in the 120 Hz absolute clock for each
    // process in one block. No claim about the physical display phase.
    double period = rate / 120.;
    uint64_t origin = (uint64_t)llround((ceil(mach_absolute_time() / period) + 3. + phase / 8.) * period);
    MemoryUsage pre = memoryUsage();
    recordedTime(timer, origin);
    struct rusage_info_v6 before = account();
    double first = cpu(), begin = CACurrentMediaTime();
    for (unsigned i = 0; i < count; i++)
        @autoreleasepool {
            if (!validation) recordedTime(timer, origin + (uint64_t)(rows[i].due * rate));
            submitFrame(rows + i, i % N, local + rows[i].due);
            if (validation) checkFrame(i, i % N);
        }
    if (validation) return 0;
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
           "\"storage\":%zu,\"cpu_s\":%.9f,\"energy_nj\":%llu,\"instructions\":%llu,"
           "\"source_bytes\":%llu,\"pre_bytes\":%llu,\"post_bytes\":%llu,\"peak_bytes\":%llu,"
           "\"thermal\":%ld,\"last\":\"%s\"}\n",
           arm, phase, origin, rate, count, begin, end, drained, setup, totalPaint, storageBytes, used,
           after.ri_energy_nj - before.ri_energy_nj, after.ri_instructions - before.ri_instructions,
           ready.footprint, pre.footprint, post.footprint, after.ri_lifetime_max_phys_footprint, thermal, hash);
    puts("i,q16,due,begin,encoded,producer,ready,layer,composition,fence,gpu_start,gpu_end");
    for (unsigned i = 0; i < count; i++) {
        const Tick *t = rows + i;
        printf("%u,%u,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f\n", i, t->q, t->due, t->begin,
               t->encoded, t->producer, t->ready, t->layer, t->composition, t->fence, t->start, t->end);
    }
    return thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 3 || !chooseShape("6") || strlen(argv[1]) != 1 || !strchr("ABCD", argv[1][0])) return 2;
        char arm = argv[1][0];
        cached = arm == 'B' || arm == 'D';
        integer = arm == 'A' || arm == 'B';
        validation = !strcmp(argv[2], "audit");
        if (!validation && (strlen(argv[2]) != 1 || argv[2][0] < '0' || argv[2][0] > '7')) return 2;
        if (pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0) ||
            qos_class_self() != QOS_CLASS_USER_INTERACTIVE)
            return 4;
        int status = measure(arm, validation ? 0 : argv[2][0] - '0');
        ca.layer = nil;
        for (unsigned i = 0; i < N; i++)
            if (image[i]) CFRelease(image[i]);
        free(reference);
        free(output);
        return status;
    }
}
