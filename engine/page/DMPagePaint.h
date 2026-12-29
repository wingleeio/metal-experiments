#pragma once
#import "Cache.h"
#import "../shared/DMDictionary.h"
#import <CoreText/CoreText.h>

// Worker scratch. The only published object is the immutable IOSurface.
// The compact and full layouts share the same original, unscaled input.
typedef struct {
    ScrollQuad input[COUNT * QUADS];
    SpanScene scene;
    Operations ops;
    MaskBox boxes[PackCells];
    bool used[PackCells];
    uint8_t scratch[SpanScratch];
    uint8_t alpha[MaskWidth * MaxMaskHeight];
} DMPageWork;

// Preserve the original Core Text rasterizer, including glyph overhang.
// Crop only after the complete atlas is rendered.
static unsigned dmPageMasks(DMPageWork *v) {
    const size_t w = 256, h = 192;
    CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
    if (!gray) return 0;
    CGContextRef ctx = CGBitmapContextCreate(NULL, w, h, 8, w, gray, (CGBitmapInfo)kCGImageAlphaNone);
    CGColorSpaceRelease(gray);
    if (!ctx) return 0;
    CGContextSetGrayFillColor(ctx, 1, 1);
    CGContextSetShouldSmoothFonts(ctx, false);
    CGContextSetShouldAntialias(ctx, true);
    CTFontRef font = CTFontCreateWithName(CFSTR("Menlo-Regular"), 22, NULL);
    bool ok = font != NULL;
    for (unsigned i = 0; ok && i < 95; i++) {
        UniChar c = 32 + i;
        CGGlyph glyph;
        CGPoint at = CGPointMake((i % 16) * 16 + 1, h - ((i / 16) * 32 + 24));
        ok = CTFontGetGlyphsForCharacters(font, &c, &glyph, 1);
        if (ok) CTFontDrawGlyphs(font, &glyph, &at, 1, ctx);
    }
    if (font) CFRelease(font);
    uint8_t *pixels = CGBitmapContextGetData(ctx);
    unsigned height = 0;
    if (ok && pixels) {
        for (unsigned i = 0; i < PackCells; i++)
            if (!v->used[i])
                for (unsigned j = 0; j < 32; j++)
                    memset(pixels + ((i / 16) * 32 + j) * w + (i % 16) * 16, 0, 16);
        height = packLinearMasks(pixels, v->boxes, v->alpha);
    }
    CGContextRelease(ctx);
    return height;
}

static bool dmPageCompile(DMPageWork *v, unsigned width, bool cards, unsigned limit, BandPlan *layout,
                          unsigned *maskHeight) {
    if (!v || !layout || !maskHeight || width < 800 || width > LookupWidth || limit > MaxBands) return false;
    if (!(cards ? scroll_glide_cards : scroll_rows)(v->input, COUNT * QUADS, width, 0, 0)) return false;
    for (unsigned i = 0; i < COUNT * QUADS; i++) {
        ScrollQuad q = v->input[i];
        if (q.u == UINT16_MAX || !q.w || !q.h) continue;
        if (q.u >= 256 || q.v >= 192) return false;
        v->used[q.v / 32 * 16 + q.u / 16] = true;
    }
    *maskHeight = dmPageMasks(v);
    if (!*maskHeight || *maskHeight > MaxMaskHeight) return false;
    if (!makeBands(layout, v->input, COUNT * QUADS, width, limit)) return false;
    if (layout->count) narrowQuads(layout, v->input, COUNT * QUADS);
    return spanScene(&v->scene, v->input, v->boxes, layout->storage, v->scratch, sizeof(v->scratch)) &&
           compileOps(&v->ops, &v->scene);
}

// Precondition: v was just compiled by dmPageCompile. Preserve paint order.
// A mask's leading guard must be included, even if coverage is zero there.
static bool dmPageFill(const DMPageWork *v, unsigned width, unsigned maskHeight, uint8_t *dst, size_t pitch,
                       size_t length, SurfaceData *data) {
    if (!v || !dst || !data || !width || width > LookupWidth || pitch < 4u * width ||
        pitch > length / (PERIOD + 2) || pitch % 4 || ((uintptr_t)dst & 3u) || !maskHeight ||
        maskHeight > MaxMaskHeight || v->scene.prefix[PackRows] > SpanLimit)
        return false;
    const DMSourceRows rows = {
        .colors = &v->ops.colors, .alpha = v->alpha, .stride = MaskWidth, .maskHeight = maskHeight};
    uint32_t background = 0xff000000u | v->ops.op[0];
    for (unsigned y = 0; y < PERIOD; y++)
        memset_pattern4(dst + pitch * y, &background, width * 4);
    for (unsigned i = 0; i < v->scene.prefix[PackRows]; i++) {
        PackedQuad q = v->scene.quads[i];
        bool mask = (q.extent & PackedFlag) != 0;
        unsigned x = q.position & 16383, y = ((q.position >> 14) & 4095) - (unsigned)mask;
        unsigned w = mask ? ((q.extent >> 15) & 15) + 1 : q.extent & 65535;
        unsigned h = mask ? ((q.extent >> 19) & 31) + 2 : (q.extent >> 16) & 127;
        if (!w || !h || x >= width || y >= PERIOD || w > width - x || h > PERIOD - y) return false;
        uint32_t op = v->ops.op[64 + i];
        if (mask) {
            for (unsigned j = y; j < y + h; j++) {
                uint32_t *row = (uint32_t *)(dst + j * pitch);
                for (unsigned k = x; k < x + w; k++)
                    row[k] = dmRowPixel(&rows, k, j, op);
            }
        } else {
            uint32_t color = dmRowPixel(&rows, x, y, op);
            for (unsigned j = y; j < y + h; j++)
                memset_pattern4(dst + j * pitch + x * 4, &color, w * 4);
        }
    }
    for (unsigned j = 0; j < 2; j++)
        memcpy(dst + (PERIOD + j) * pitch, dst + j * pitch, width * 4);
    for (unsigned j = 0; j < PERIOD; j++)
        memcpy(&data->edge[j], dst + j * pitch, 4);
    memcpy(data->edge + PERIOD, data->edge, PERIOD * 4);
    return true;
}

// Preparation only. maxBytes covers the final IOSurface. Scratch, font
// caches and driver bookkeeping are separate. No GPU object or command is
// needed to create this surface. The caller owns the result.
static IOSurfaceRef dmPagePaint(unsigned width, bool cards, unsigned limit, size_t maxBytes, SurfaceData *data,
                                BandPlan *result) CF_RETURNS_RETAINED {
    if (!data || !result || width < 800 || width > LookupWidth || limit > MaxBands) return NULL;
    DMPageWork *v = calloc(1, sizeof(*v));
    unsigned h = 0;
    BandPlan p = {0};
    IOSurfaceRef image = NULL;
    if (!dmPageCompile(v, width, cards, limit, &p, &h) || 4u * p.storage > maxBytes / (PERIOD + 2)) {
        free(v);
        return NULL;
    }
    NSDictionary *props = @{
        (__bridge NSString *)kIOSurfaceWidth : @(p.storage),
        (__bridge NSString *)kIOSurfaceHeight : @(PERIOD + 2),
        (__bridge NSString *)kIOSurfaceBytesPerElement : @4,
        (__bridge NSString *)kIOSurfacePixelFormat : @(0x42475241u)
    };
    image = IOSurfaceCreate((__bridge CFDictionaryRef)props);
    bool ok = image && IOSurfaceGetAllocSize(image) <= maxBytes;
    if (ok) {
        CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CFPropertyListRef profile = color ? CGColorSpaceCopyPropertyList(color) : NULL;
        if (profile) {
            IOSurfaceSetValue(image, kIOSurfaceColorSpace, profile);
            CFRelease(profile);
        } else
            ok = false;
        if (color) CGColorSpaceRelease(color);
    }
    SurfaceData measured = {0};
    if (ok && !IOSurfaceLock(image, 0, NULL)) {
        measured.bytes = IOSurfaceGetAllocSize(image);
        ok = dmPageFill(v, p.storage, h, IOSurfaceGetBaseAddress(image), IOSurfaceGetBytesPerRow(image),
                        measured.bytes, &measured);
        if (IOSurfaceUnlock(image, 0, NULL)) ok = false;
    } else
        ok = false;
    free(v);
    if (!ok) {
        if (image) CFRelease(image);
        return NULL;
    }
    *result = p;
    *data = measured;
    return image;
}
