#import "DMPagePaint.h"
#import "Shapes.h"
#import "Timing.h"
#import "Usage.h"
#import <CommonCrypto/CommonDigest.h>
#include <assert.h>

Shape tile;
char compactMode = 'D';
enum { Budget = 32u * 1024 * 1024 };
static IOSurfaceRef build(bool cpuOnly, bool cards, unsigned width, unsigned height, unsigned limit,
                          SurfaceData *details, BandPlan *plan) CF_RETURNS_RETAINED {
    if (cpuOnly) return dmPagePaint(width, cards, limit, Budget, details, plan);
    Renderer *r = [[Renderer alloc] initWithWidth:width
                                           height:height
                                             mode:GlideMap
                                           scenes:1
                                           verify:NO
                                            cards:cards];
    return paintBands(r, details, plan, limit);
}

// Hash physical pixels, excluding allocation padding. Check guards and
// the metadata used by the host independently of the digest.
static void checkPageBytes(IOSurfaceRef image, const BandPlan *plan, const SurfaceData *data) {
    assert(image && IOSurfaceGetPixelFormat(image) == 0x42475241u &&
           IOSurfaceGetWidth(image) == plan->storage && IOSurfaceGetHeight(image) == PERIOD + 2);
    CFTypeRef value = IOSurfaceCopyValue(image, kIOSurfaceColorSpace);
    assert(value);
    CFRelease(value);
    assert(!IOSurfaceLock(image, kIOSurfaceLockReadOnly, NULL));
    const uint8_t *base = IOSurfaceGetBaseAddress(image);
    size_t pitch = IOSurfaceGetBytesPerRow(image), line = plan->storage * 4;
    assert(base && pitch >= line && IOSurfaceGetAllocSize(image) == data->bytes);
    size_t bytes = line * (PERIOD + 2);
    assert(bytes <= Budget);
    unsigned char *packed = malloc(bytes), digest[CC_SHA256_DIGEST_LENGTH];
    assert(packed);
    for (unsigned y = 0; y < PERIOD + 2; y++) {
        const uint8_t *row = base + pitch * y;
        memcpy(packed + line * y, row, line);
        assert(!memcmp(row, data->edge + (y % PERIOD), 4));
        if (y >= PERIOD) assert(!memcmp(row, base + pitch * (y - PERIOD), line));
    }
    assert(!IOSurfaceUnlock(image, kIOSurfaceLockReadOnly, NULL));
    CC_SHA256(packed, (CC_LONG)bytes, digest);
    free(packed);
    for (unsigned j = 0; j < CC_SHA256_DIGEST_LENGTH; j++)
        printf("%02x", digest[j]);
}

static void testBounds(void) {
    SurfaceData data = {.bytes = 1};
    BandPlan layout = {.count = 9};
    assert(!dmPagePaint(0, true, 0, Budget, &data, &layout));
    assert(!dmPagePaint(1531, true, MaxBands + 1, Budget, &data, &layout));
    assert(!dmPagePaint(1531, true, 4, 1024, &data, &layout));
    assert(!dmPagePaint(1440, false, 0, Budget, NULL, &layout));
    assert(layout.count == 9 && data.bytes == 1);
    DMPageWork *w = calloc(1, sizeof(*w));
    assert(w);
    uint32_t pixels[PERIOD + 2] = {0};
    assert(!dmPageFill(w, 1, 1, (void *)pixels, 4, sizeof(pixels) - 1, &data));
    assert(!dmPageFill(w, 1, 1, (void *)pixels, 2, sizeof(pixels), &data));
    w->scene.prefix[PackRows] = 1;
    w->scene.quads[0].extent = PackedFlag;
    assert(!dmPageFill(w, 1, 1, (void *)pixels, 4, sizeof(pixels), &data));
    free(w);
}
int main(int argc, const char **argv) {
    if (argc != 2 || !chooseShape("6")) return 2;
    @autoreleasepool {
        if (!strcmp(argv[1], "test")) {
            testBounds();
            return 0;
        }
        char k = argv[1][0];
        if (!strchr("GCNDAB", k) || strlen(argv[1]) != 1) return 2;
        bool cards = k != 'A' && k != 'B', cpuOnly = k == 'C' || k == 'D' || k == 'B';
        unsigned width = cards ? 1531 : 1440, height = cards ? 961 : 900,
                 limit = (k == 'N' || k == 'D') ? 4 : 0;
        SurfaceData detail = {0};
        BandPlan plan = {0};
        IOSurfaceRef image;
        struct rusage_info_v6 before = account();
        double t = cpu(), wall = CACurrentMediaTime();
        @autoreleasepool {
            image = build(cpuOnly, cards, width, height, limit, &detail, &plan);
        }
        wall = CACurrentMediaTime() - wall;
        double used = cpu() - t;
        struct rusage_info_v6 after = account();
        MemoryUsage mem = memoryUsage();
        assert(image && detail.bytes && plan.width == width && plan.count == limit &&
               plan.storage == (limit ? 907 : width) && ((detail.gpuSeconds > 0) == !cpuOnly));
        printf("%c,%u,%u,%zu,%.6f,%.6f,%.6f,%llu,%llu,%llu,%llu,%lld,", k, width, plan.storage, detail.bytes,
               used * 1e3, wall * 1e3, detail.gpuSeconds * 1e3, after.ri_instructions - before.ri_instructions,
               after.ri_energy_nj - before.ri_energy_nj, mem.footprint, after.ri_lifetime_max_phys_footprint,
               mem.graphics);
        checkPageBytes(image, &plan, &detail);
        puts("");
        CFRelease(image);
        return fflush(stdout) ? 2 : 0;
    }
}
