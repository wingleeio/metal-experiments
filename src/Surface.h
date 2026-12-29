#pragma once
#import "Renderer.h"
#import <IOSurface/IOSurface.h>

typedef struct {
    double gpuSeconds;
    size_t bytes;
    uint32_t edge[2 * PERIOD], column[PERIOD];
} SurfaceData;

// One immutable, opaque Metal rendering shared by both copies. The first
// and last physical rows overlap the next copy for linear filtering.
static inline IOSurfaceRef paintSurface(Renderer *r, SurfaceData *sheet) CF_RETURNS_RETAINED {
    unsigned w = r->width;
    NSDictionary *properties = @{
        (__bridge NSString *)kIOSurfaceWidth : @(w),
        (__bridge NSString *)kIOSurfaceHeight : @(PERIOD + 2),
        (__bridge NSString *)kIOSurfaceBytesPerElement : @4,
        (__bridge NSString *)kIOSurfacePixelFormat : @(0x42475241u)
    };
    IOSurfaceRef pixels = IOSurfaceCreate((__bridge CFDictionaryRef)properties);
    if (!pixels) return NULL;
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CFPropertyListRef profile = CGColorSpaceCopyPropertyList(color);
    IOSurfaceSetValue(pixels, kIOSurfaceColorSpace, profile);
    CFRelease(profile);
    CGColorSpaceRelease(color);
    MTLTextureDescriptor *desc =
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                           width:w
                                                          height:PERIOD + 2
                                                       mipmapped:NO];
    desc.storageMode = MTLStorageModeShared;
    desc.usage = MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead;
    id<MTLTexture> out = [r->device newTextureWithDescriptor:desc iosurface:pixels plane:0];
    id<MTLCommandBuffer> command = [r->queue commandBuffer];
    if (!out || !command || r->mode != GlideMap ||
        ![r encode:command into:out offset:0 scene:0 generation:0 slot:0 mode:GlideMap]) {
        CFRelease(pixels);
        return NULL;
    }
    [command commit];
    [command waitUntilCompleted];
    if (command.status != MTLCommandBufferStatusCompleted) {
        CFRelease(pixels);
        return NULL;
    }
    sheet->gpuSeconds = command.GPUEndTime - command.GPUStartTime;
    sheet->bytes = IOSurfaceGetAllocSize(pixels);
    [out getBytes:sheet->edge bytesPerRow:4 fromRegion:MTLRegionMake2D(0, 0, 1, PERIOD) mipmapLevel:0];
    memcpy(sheet->edge + PERIOD, sheet->edge, PERIOD * sizeof(uint32_t));
    return pixels;
}

static inline CATransform3D scrollTransform(double y, double scale) {
    // Offset zero lives in the guard row. Interpret rows 1..PERIOD
    // as the document shifted by one pixel to keep both guards valid.
    double origin = y < 1 ? y + PERIOD - 1 : y - 1;
    return CATransform3DMakeTranslation(0, origin / scale, 0);
}

static inline CALayer *scrollPages(IOSurfaceRef image, unsigned width, unsigned height, double scale) {
    double w = width / scale, h = height / scale, period = PERIOD / scale;
    CALayer *content = [CALayer layer];
    content.frame = CGRectMake(0, h - 2 * period, w, 2 * period);
    for (int i = 0; i < 2; ++i) {
        CALayer *page = [CALayer layer];
        page.frame = CGRectMake(0, i * period - 1. / scale, w, period + 2. / scale);
        page.contentsScale = scale;
        page.opaque = YES;
        page.contents = (__bridge id)image;
        [content addSublayer:page];
    }
    content.transform = scrollTransform(0, scale);
    return content;
}

// A one-pixel-wide Metal strip shows the left edge of the same page.
// Present it in the transaction that changes both copies' shared transform.
// The drawable has feedback. The rest of the layer tree does not.
static inline const uint32_t *surfaceColumn(SurfaceData *sheet, unsigned packed, unsigned height) {
    unsigned first = packed & 65535, f = packed >> 16;
    const uint32_t *p = sheet->edge + first;
    if (!f) return p;
    for (unsigned i = 0; i < height; ++i) {
        uint32_t a = p[i], b = p[i + 1], color = 0;
        for (unsigned j = 0; j < 32; j += 8) {
            unsigned v = ((a >> j) & 255u) * (65536 - f) + ((b >> j) & 255u) * f;
            color |= ((v + 32768) >> 16) << j;
        }
        sheet->column[i] = color;
    }
    return sheet->column;
}
