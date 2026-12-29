// Private layer tree and Metal output. No display connection. Measure
// Core Animation in the same process as the app's layer mutations.
#import "Layer.h"
#import "Usage.h"
#include <CommonCrypto/CommonDigest.h>
#include <libproc.h>
#include <mach/mach_time.h>
#include <pthread/qos.h>
#include <sys/resource.h>
#include <sys/event.h>
#include <errno.h>
#include <stdio.h>

enum { MaxPlans = 512, MaxFrames = 4096 };
typedef struct {
    Coast motion;
    unsigned key;
} Episode;
typedef struct {
    double sample, ready, returned;
    unsigned episode, index;
} FrameTime;
static Episode plans[MaxPlans];
static FrameTime timeline[MaxFrames];
static unsigned episodes, frames, w, h;
static BOOL cards, manual, validating;
static id<MTLDevice> gpu;
static CALayer *root, *content;
static id<MTLCommandQueue> queue;
static CARenderer *renderer;
static id<MTLTexture> dest;
static SurfaceData sheet;
static uint8_t *bytes;

static double cpu(void) {
    struct rusage r = {0};
    assert(!getrusage(RUSAGE_SELF, &r));
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + 1.e-6 * (r.ru_utime.tv_usec + r.ru_stime.tv_usec);
}
static struct rusage_info_v6 account(void) {
    struct rusage_info_v6 u;
    assert(!proc_pid_rusage(getpid(), RUSAGE_INFO_V6, (rusage_info_t *)&u));
    return u;
}
static void recordedTime(int queueFD, uint64_t when) {
    if (mach_absolute_time() >= when) return;
    struct kevent item, fired;
    EV_SET(&item, 1, EVFILT_TIMER, EV_ADD | EV_ONESHOT, NOTE_ABSOLUTE | NOTE_MACHTIME | NOTE_CRITICAL,
           (intptr_t)when, NULL);
    struct timespec limit = {5, 0};
    int success;
    do {
        success = kevent(queueFD, &item, 1, &fired, 1, &limit);
    } while (success < 0 && errno == EINTR);
    assert(success == 1 && fired.ident == 1 && !(fired.flags & EV_ERROR));
}
static void readInput(void) {
    unsigned idNumber, n;
    while (scanf("%u%u", &idNumber, &n) == 2) {
        assert(episodes < MaxPlans && n >= 2 && n <= CoastLimit && frames + n <= MaxFrames);
        Episode *p = plans + episodes;
        p->key = idNumber;
        p->motion.count = n;
        p->motion.period = 1. / 120.;
        for (unsigned i = 0; i < n; i++) {
            assert(scanf("%lf", p->motion.y + i) == 1 && isfinite(p->motion.y[i]));
            timeline[frames++] = (FrameTime){.episode = episodes, .index = i};
        }
        ++episodes;
    }
    assert(frames && episodes && feof(stdin) && !ferror(stdin));
}

static void paint(void) {
    @autoreleasepool {
        Renderer *r = [[Renderer alloc] initWithWidth:w height:h mode:GlideMap scenes:1 verify:NO cards:cards];
        gpu = r->device;
        IOSurfaceRef image = paintSurface(r, &sheet);
        assert(image && sheet.bytes >= (size_t)w * (PERIOD + 2) * 4);
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        root = [CALayer layer];
        root.frame = CGRectMake(0, 0, w, h);
        CALayer *clip = [CALayer layer];
        clip.bounds = CGRectMake(0, 0, .5 * w, .5 * h);
        clip.position = clip.anchorPoint = CGPointZero;
        clip.masksToBounds = YES;
        clip.transform = CATransform3DMakeScale(2, 2, 1);
        content = scrollPages(image, w, h, 2.);
        [clip addSublayer:content];
        [root addSublayer:clip];
        [CATransaction commit];
        [CATransaction flush];
        CFRelease(image);
        r->queue = nil;
    }
}

static void compositor(void) {
    // Bound this local compositor's queue. A live presentation thread
    // does not call this renderer or own the system compositor's queue.
    queue = [gpu newCommandQueueWithMaxCommandBufferCount:4];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    dest = [gpu newTextureWithDescriptor:d];
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    renderer = [CARenderer rendererWithMTLTexture:dest
                                          options:@{
                                              kCARendererColorSpace : (__bridge id)color,
                                              kCARendererMetalCommandQueue : queue
                                          }];
    CGColorSpaceRelease(color);
    assert(queue && dest && renderer);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    renderer.bounds = root.bounds;
    renderer.layer = root;
    [CATransaction commit];
    [CATransaction flush];
}
static void drain(void) {
    id<MTLCommandBuffer> fence = [queue commandBuffer];
    assert(fence);
    [fence commit];
    [fence waitUntilCompleted];
    assert(fence.status == MTLCommandBufferStatusCompleted);
}
static void hashFrame(char hex[65]) {
    if (!bytes) bytes = malloc((size_t)w * h * 4);
    assert(bytes);
    [dest getBytes:bytes bytesPerRow:w * 4 fromRegion:MTLRegionMake2D(0, 0, w, h) mipmapLevel:0];
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(bytes, (CC_LONG)(w * h * 4), digest);
    for (unsigned i = 0; i < sizeof digest; i++)
        sprintf(hex + 2 * i, "%02x", digest[i]);
}

// In the image gate only, project each readback on an independent
// retained integer raster. No readback or reference queue in a timed run.
static CFDataRef raw;
static size_t stride;
static void referenceDocument(void) {
    @autoreleasepool {
        Renderer *r = [[Renderer alloc] initWithWidth:w height:h mode:Retained scenes:1 verify:NO cards:cards];
        CGImageRef picture = [r copyRows];
        raw = CGDataProviderCopyData(CGImageGetDataProvider(picture));
        stride = CGImageGetBytesPerRow(picture);
        CGImageRelease(picture);
        assert(stride >= 4 * w && (size_t)CFDataGetLength(raw) >= stride * PERIOD);
    }
}
static void project(double y) {
    uint32_t q = (uint32_t)llround(65536. * glideWrap(y, PERIOD)) % (PERIOD << 16);
    unsigned f = q & 65535u, first = q >> 16;
    int peak = 0;
    int64_t num = 0, den = 0;
    const uint8_t *rows = CFDataGetBytePtr(raw);
    for (unsigned j = 0; j < h; ++j) {
        const uint8_t *a = rows + ((first + j) % PERIOD) * stride;
        const uint8_t *b = rows + ((first + j + 1) % PERIOD) * stride;
        const uint8_t *observed = bytes + (size_t)(h - 1 - j) * w * 4;
        for (unsigned x = 0; x < 4 * w; x++) {
            int v = (a[x] * (65536 - f) + b[x] * f + 32768) >> 16;
            int delta = (int)b[x] - a[x];
            num += ((int)observed[x] - a[x]) * delta;
            den += delta * delta;
            peak = MAX(peak, abs(v - observed[x]));
        }
    }
    printf(",%u,%d,%lld,%lld\n", q, peak, num, den);
}

static void render(FrameTime *t, double when) {
    Coast *plan = &plans[t->episode].motion;
    t->sample = CACurrentMediaTime();
    if (manual) {
        coastContact(content, glideWrap(plan->y[t->index], PERIOD), 2.);
        [CATransaction flush];
    } else if (!t->index) {
        assert(coastInstall(content, plan, h, 2., when));
        [CATransaction flush];
    }
    t->ready = CACurrentMediaTime();
    [renderer beginFrameAtTime:when timeStamp:NULL];
    [renderer addUpdateRect:renderer.bounds];
    [renderer render];
    [renderer endFrame];
    t->returned = CACurrentMediaTime();
}

static int timed(void) {
    double initial = cpu();
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    double scale = 1.e9 * tb.denom / tb.numer;
    int timer = kqueue();
    assert(timer >= 0);
    paint();
    recordedTime(timer, mach_absolute_time() + (uint64_t)(scale * .15));
    MemoryUsage cached = memoryUsage();
    double startup = cpu() - initial;
    compositor();
    // Give the offscreen clock a local epoch well ahead of housekeeping
    // that happens during validating readbacks. Do not advance it with wall jitter.
    double local = CACurrentMediaTime() + 60.;
    for (unsigned i = 0; i < MIN(frames, 12); ++i)
        @autoreleasepool {
            render(timeline + i, local - 1. + i / 120.);
            drain();
        }
    recordedTime(timer, mach_absolute_time() + (uint64_t)(scale * .2));
    MemoryUsage pre = memoryUsage();
    struct rusage_info_v6 before = account();
    double initialCPU = cpu();
    uint64_t origin = mach_absolute_time();
    double begin = CACurrentMediaTime();
    if (validating) {
        referenceDocument();
        puts("i,episode,case,knot,sha256,q16,max_error,numerator,denominator");
    }
    for (unsigned i = 0; i < frames; i++)
        @autoreleasepool {
            FrameTime *t = timeline + i;
            if (!validating) recordedTime(timer, origin + (uint64_t)(scale * i / 120.));
            render(t, local + i / 120.);
            if (validating) {
                drain();
                char hex[65];
                hashFrame(hex);
                printf("%u,%u,%u,%u,%s", i, t->episode, plans[t->episode].key, t->index, hex);
                project(plans[t->episode].motion.y[t->index]);
            }
        }
    drain();
    if (validating) {
        CFRelease(raw);
        return 0;
    }
    double drained = CACurrentMediaTime();
    recordedTime(timer, origin + (uint64_t)(scale * frames / 120.));
    double end = CACurrentMediaTime();
    double used = cpu() - initialCPU;
    struct rusage_info_v6 after = account();
    MemoryUsage post = memoryUsage();
    long thermal = NSProcessInfo.processInfo.thermalState;
    assert(!close(timer) && after.ri_energy_nj > before.ri_energy_nj && used > 0);
    char hex[65];
    hashFrame(hex);
    printf("{\"method\":\"%c\",\"frames\":%u,\"episodes\":%u,\"begin\":%.9f,\"end\":%.9f,\"drained\":%.9f,"
           "\"paint_cpu_s\":%.9f,\"paint_gpu_s\":%.9f,\"image_bytes\":%zu,"
           "\"cpu_s\":%.9f,\"energy_nj\":%llu,\"instructions\":%llu,"
           "\"cache_bytes\":%llu,\"start_bytes\":%llu,\"end_bytes\":%llu,\"peak_bytes\":%llu,"
           "\"last\":\"%s\",\"thermal\":%ld}\n",
           manual ? 'M' : 'K', frames, episodes, begin, end, drained, startup, sheet.gpuSeconds, sheet.bytes,
           used, after.ri_energy_nj - before.ri_energy_nj, after.ri_instructions - before.ri_instructions,
           cached.footprint, pre.footprint, post.footprint, after.ri_lifetime_max_phys_footprint, hex, thermal);
    puts("i,episode,case,knot,mutated,sample,ready,returned");
    for (unsigned i = 0; i < frames; i++) {
        FrameTime *t = timeline + i;
        printf("%u,%u,%u,%u,%d,%.9f,%.9f,%.9f\n", i, t->episode, plans[t->episode].key, t->index,
               manual || !t->index, t->sample, t->ready, t->returned);
    }
    return thermal >= NSProcessInfoThermalStateSerious ? 3 : 0;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 4) return 2;
        cards = !strcmp(argv[2], "cards");
        bool list = !strcmp(argv[2], "list");
        manual = !strcmp(argv[1], "M");
        validating = !strcmp(argv[3], "audit");
        if ((!cards && !list && strcmp(argv[2], "wide")) || (!manual && strcmp(argv[1], "K")) ||
            (!validating && strcmp(argv[3], "time")))
            return 2;
        w = list ? 1440 : 1531;
        h = list ? 900 : 961;
        readInput();
        if (pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0) ||
            qos_class_self() != QOS_CLASS_USER_INTERACTIVE)
            return 4;
        int status = timed();
        renderer.layer = nil;
        free(bytes);
        return status;
    }
}
