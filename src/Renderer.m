#import "Renderer.h"
#import "Metal4.h"
#import <CoreText/CoreText.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

_Static_assert(sizeof(ScrollQuad) == 16, "ABI mismatch");
_Static_assert(sizeof(ScrollView) == 16, "ABI mismatch");

static void check(BOOL ok, NSString *who, NSError *why) {
    if (!ok) {
        fprintf(stderr, "%s failed: %s\n", who.UTF8String, why.localizedDescription.UTF8String ?: "no detail");
        exit(2);
    }
}
static inline size_t address(id obj) {
    return (size_t)(__bridge void *)obj;
}

static id<MTLRenderPipelineState> makePipeline(id<MTLDevice> device, id<MTLLibrary> library, NSString *prefix,
                                               BOOL blending) {
    MTLRenderPipelineDescriptor *p = [MTLRenderPipelineDescriptor new];
    NSString *vs = [prefix isEqualToString:@"linear"]  ? @"glide"
                   : [prefix isEqualToString:@"cache"] ? @"strip"
                                                       : prefix;
    p.vertexFunction = [library newFunctionWithName:[vs stringByAppendingString:@"Vertex"]];
    NSString *fs = [prefix isEqualToString:@"compact"] ? @"linear" : prefix;
    p.fragmentFunction = [library newFunctionWithName:[fs stringByAppendingString:@"Fragment"]];
    MTLRenderPipelineColorAttachmentDescriptor *a = p.colorAttachments[0];
    a.pixelFormat = MTLPixelFormatBGRA8Unorm;
    a.blendingEnabled = blending;
    if (blending) {
        a.sourceRGBBlendFactor = a.sourceAlphaBlendFactor = MTLBlendFactorOne;
        a.destinationRGBBlendFactor = a.destinationAlphaBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
    }
    NSError *err = nil;
    id<MTLRenderPipelineState> result = [device newRenderPipelineStateWithDescriptor:p error:&err];
    check(result != nil, prefix, err);
    return result;
}

static id<MTLTexture> coverage(id<MTLDevice> device, MaskBox *mapping, bool linear, const bool *used) {
    size_t w = 16 * 16, h = 6 * 32;
    CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
    CGContextRef ctx = CGBitmapContextCreate(NULL, w, h, 8, w, gray, (CGBitmapInfo)kCGImageAlphaNone);
    CGColorSpaceRelease(gray);
    check(ctx != NULL, @"glyph atlas", nil);
    CGContextSetGrayFillColor(ctx, 1, 1);
    CGContextSetShouldSmoothFonts(ctx, false);
    CGContextSetShouldAntialias(ctx, true);
    CTFontRef font = CTFontCreateWithName(CFSTR("Menlo-Regular"), 22, NULL);
    for (unsigned i = 0; i < 95; ++i) {
        UniChar c = 32 + i;
        CGGlyph glyph;
        CGPoint at = CGPointMake((i % 16) * 16 + 1, h - ((i / 16) * 32 + 24));
        check(CTFontGetGlyphsForCharacters(font, &c, &glyph, 1), @"ASCII glyph", nil);
        CTFontDrawGlyphs(font, &glyph, &at, 1, ctx);
    }
    CFRelease(font);
    const uint8_t *pixels = CGBitmapContextGetData(ctx);
    uint8_t scratch[MaskWidth * MaxMaskHeight];
    if (used) {
        // Only static groups can omit cells. Crop after rasterization so
        // font overhang at the edge of a cell is unchanged.
        uint8_t *data = CGBitmapContextGetData(ctx);
        for (unsigned i = 0; i < PackCells; ++i) {
            if (used[i]) continue;
            for (unsigned y = 0; y < 32; ++y)
                memset(data + ((i / 16) * 32 + y) * w + (i % 16) * 16, 0, 16);
        }
    }
    if (mapping) {
        h = (linear ? packLinearMasks : packMasks)(pixels, mapping, scratch);
        check(h > 0, @"packed mask bounds", nil);
        w = MaskWidth;
        pixels = scratch;
    }
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.usage = MTLTextureUsageShaderRead;
    d.storageMode = MTLStorageModeShared;
    id<MTLTexture> t = nil;
    if (used && w % [device minimumLinearTextureAlignmentForPixelFormat:d.pixelFormat] == 0) {
        id<MTLBuffer> bytes = [device newBufferWithBytes:pixels
                                                  length:w * h
                                                 options:MTLResourceStorageModeShared];
        t = [bytes newTextureWithDescriptor:d offset:0 bytesPerRow:w];
    }
    if (!t) {
        t = [device newTextureWithDescriptor:d];
        check(t != nil, @"R8 texture", nil);
        [t replaceRegion:MTLRegionMake2D(0, 0, w, h) mipmapLevel:0 withBytes:pixels bytesPerRow:w];
    }
    CGContextRelease(ctx);
    return t;
}

static id<MTLTexture> targetTexture(id<MTLDevice> device, unsigned w, unsigned h, BOOL shared) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    d.storageMode = shared ? MTLStorageModeShared : MTLStorageModePrivate;
    id<MTLTexture> t = [device newTextureWithDescriptor:d];
    check(t != nil, @"test or cached texture", nil);
    return t;
}

// An independent CPU oracle guards against all GPU paths agreeing on
// a blank image, a shifted row index or an inverted wrap at the list origin.
static void checkRows(const unsigned char *data, unsigned width, unsigned height, unsigned offset) {
    const uint32_t tints[] = {0xff62dac5, 0xff9daeff, 0xffe7b66f, 0xffe08f97};
    for (unsigned y = 0; y < height; ++y) {
        unsigned doc = (y + offset) % PERIOD;
        unsigned row = doc / ROW_HEIGHT, local = doc % ROW_HEIGHT;
        uint32_t bg = (local == 95) ? 0xff2c3341 : (row % 2 ? 0xff191f2a : 0xff171c26);
        uint32_t strip = (local >= 24 && local < 72) ? tints[row % 4] : bg;
        const uint32_t *line = (const uint32_t *)data + (size_t)y * width;
        check(line[5] == bg && line[width - 1] == bg && line[21] == strip, @"expected row color", nil);
    }
    if (height >= 96 && offset == 0) {
        unsigned ink = 0;
        for (unsigned y = 32; y < 64; ++y) {
            const uint32_t *line = (const uint32_t *)data + (size_t)y * width;
            for (unsigned x = 44; x < 74; ++x)
                ink += line[x] != 0xff171c26;
        }
        check(ink > 10, @"number glyph coverage", nil);
    }
}

@implementation Renderer
- (instancetype)initWithWidth:(uint32_t)w
                       height:(uint32_t)h
                         mode:(DrawMode)m
                       scenes:(NSUInteger)n
                       verify:(BOOL)verify {
    return [self initWithWidth:w height:h mode:m scenes:n verify:verify cards:NO];
}
- (instancetype)initWithWidth:(uint32_t)w
                       height:(uint32_t)h
                         mode:(DrawMode)m
                       scenes:(NSUInteger)n
                       verify:(BOOL)verify
                        cards:(BOOL)useCards {
    self = [super init];
    if (!self) return nil;
    width = w;
    height = h;
    mode = m;
    atomic_init(&recolors, 0);
    cards = useCards;
    sceneCount = n;
    check(w >= 800 && w <= 16384 && h >= 1 && h <= PERIOD && n >= 1 && n <= SCENES, @"size or scenes", nil);
    device = MTLCreateSystemDefaultDevice();
    check(device != nil, @"Metal device", nil);
    queue = [device newCommandQueueWithMaxCommandBufferCount:8];
    check(queue != nil, @"presentation queue", nil);
    for (int i = 0; i < SLOTS; ++i) {
        passes[i] = [MTLRenderPassDescriptor new];
        passes[i].colorAttachments[0].storeAction = MTLStoreActionStore;
    }
    if (m == Clear) return self;
    @autoreleasepool {
        NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
        url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"scroll.metallib"];
        NSError *err = nil;
        id<MTLLibrary> lib = [device newLibraryWithURL:url error:&err];
        check(lib != nil, @"scroll.metallib", err);
        NSString *name = colorCache(m)       ? @"glyph"
                         : m == GlideCompact ? @"compact"
                         : m == GlideBatches ? @"text"
                         : m == GlideSpans   ? @"span"
                         : m == GlideEmpty   ? @"linear"
                         : m == Packed       ? @"packed"
                         : m == GlideLinear  ? @"linear"
                         : fractional(m)     ? @"glide"
                                             : @"glyph";
        if (indexedScene(m)) {
            check(!verify && (n == 1 || (m == GlideMap && !cards)) && w <= LookupWidth, @"lookup layout", nil);
            NSString *kernel = n > 1            ? @"paintCompute"
                               : m == GlidePair ? @"pairCompute"
                               : m == GlideMap  ? @"mapCompute"
                                                : @"lookupCompute";
            compute = [device newComputePipelineStateWithFunction:[lib newFunctionWithName:kernel] error:&err];
            check(compute && compute.maxTotalThreadsPerThreadgroup >= 128, @"lookup compute pipeline", err);
        } else
            glyphs = makePipeline(device, lib, name, m != GlideSpans && m != GlideBatches);
        if (m == GlideBatches) fills = makePipeline(device, lib, @"fill", NO);
        bool used[PackCells] = {false};
        bool tight = n == 1 && (indexedScene(m) || m == GlideCompact || m == GlideSpans || m == GlideBatches);
        if (tight) {
            ScrollQuad initial[COUNT * QUADS];
            check((cards ? scroll_glide_cards : scroll_rows)(initial, COUNT * QUADS, width, 0, 0),
                  @"static group", nil);
            for (unsigned i = 0; i < COUNT * QUADS; i++) {
                ScrollQuad q = initial[i];
                if (q.u != UINT16_MAX && q.w && q.h) {
                    check(q.u < 256 && q.v < 192, @"glyph cell", nil);
                    used[q.v / 32 * 16 + q.u / 16] = true;
                }
            }
        }
        atlas = coverage(device, foldBackground(m) ? boxes : NULL,
                         m == GlideLinear || m == GlideSpans || m == GlideBatches || m == GlideCompact ||
                             indexedScene(m) || m == GlideEmpty,
                         tight ? used : NULL);
        if (n > 1 && (m == GlideSpans || m == GlideBatches || m == GlideMap)) {
            paintStorage = [NSMutableData dataWithLength:sizeof(ColorMap)];
            paintMap = paintStorage.mutableBytes;
        }
        if (indexedScene(m)) {
            ScrollQuad initial[COUNT * QUADS];
            SpanScene compiled = {0};
            uint8_t scratch[SpanScratch];
            check((cards ? scroll_glide_cards : scroll_rows)(initial, COUNT * QUADS, width, 0, 0) &&
                      spanScene(&compiled, initial, boxes, width, scratch, sizeof(scratch)),
                  @"lookup spans", nil);
            if (n > 1) {
                // spanScene trims in place. Capture the original untrimmed
                // input so a future generation must pass a full shape check.
                check(scroll_rows(initial, COUNT * QUADS, width, 0, 0) &&
                          captureMap(paintMap, initial, compiled.colors, compiled.prefix[PaletteCount]),
                      @"color-only source", nil);
                // Solid groups need stable references across recolors.
                // Mixed and edge groups already carry ownership indices.
                for (unsigned i = 0; i < 64; ++i)
                    compiled.colors[i] = i;
            }
            size_t words = lookupScene(NULL, 0, &compiled, width);
            check(words > 0, @"lookup bounds", nil);
            size_t entries = m == GlideLookup ? 0 : mapCount(width);
            scenes[0] = [device
                newBufferWithLength:entries * sizeof(uint32_t) + sizeof(LookupScene) + words * sizeof(uint16_t)
                            options:MTLResourceStorageModeShared];
            check(scenes[0] != nil, @"lookup buffer", nil);
            uint32_t *start = scenes[0].contents;
            LookupScene *body = (LookupScene *)(start + entries);
            check(lookupScene(body, words, &compiled, width) == words &&
                      (!entries || mapScene(start, entries, body, words, width)),
                  @"lookup index", nil);
            if (n > 1) {
                sharedMap = scenes[0];
                for (unsigned i = 0; i < n; ++i) {
                    scenes[i] = [device newBufferWithLength:sizeof(LookupColors)
                                                    options:MTLResourceStorageModeShared];
                    check(scenes[i] && [self prepareScene:i generation:0], @"color slot", nil);
                }
            }
        } else if (m != Rebuild || verify) {
            for (unsigned i = 0; i < n; ++i) {
                NSUInteger length = (m == Packed || m == GlideCompact) ? sizeof(PackedScene)
                                    : m == GlideBatches                ? sizeof(BatchScene)
                                    : m == GlideSpans                  ? sizeof(SpanScene)
                                                                       : COUNT * QUADS * sizeof(ScrollQuad);
                scenes[i] = [device newBufferWithLength:length options:MTLResourceStorageModeShared];
                if (m == Packed || m == GlideCompact) packed[i] = scenes[i].contents;
                if (m == GlideSpans) spans[i] = scenes[i].contents;
                if (m == GlideBatches) batches[i] = scenes[i].contents;
                check(scenes[i] != nil && [self prepareScene:i generation:0], @"geometry", nil);
            }
        }
        if (m == Rebuild || verify) {
            for (int i = 0; i < SLOTS; ++i) {
                dynamic[i] = [device newBufferWithLength:((height + 2 * ROW_HEIGHT - 2) / ROW_HEIGHT) * QUADS *
                                                         sizeof(ScrollQuad)
                                                 options:MTLResourceStorageModeShared];
                check(dynamic[i] != nil, @"row workspace", nil);
            }
        }
        if (m == Baked || verify || colorCache(m)) {
            if (m == GlideCompute) {
                compute = [device newComputePipelineStateWithFunction:[lib newFunctionWithName:@"cacheCompute"]
                                                                error:&err];
                check(compute && compute.maxTotalThreadsPerThreadgroup >= 128, @"compute pipeline", err);
            } else {
                blit = makePipeline(device, lib, m == GlideCache ? @"cache" : @"strip", NO);
            }
            strip = targetTexture(device, w, PERIOD, NO);
            id<MTLCommandBuffer> cmd = [queue commandBuffer];
            check([self encode:cmd into:strip offset:0 scene:0 generation:0 slot:0 mode:Retained], @"bake",
                  nil);
            [cmd commit];
            // Synchronous setup only, before a display link exists.
            [cmd waitUntilCompleted];
            check(cmd.status == MTLCommandBufferStatusCompleted, @"baking", cmd.error);
            if (!verify) {
                glyphs = nil;
                atlas = nil;
                scenes[0] = nil;
                // Retire the setup queue. The compute control should not
                // retain a render context just to scroll its baked image.
                if (colorCache(m)) {
                    queue = [device newCommandQueueWithMaxCommandBufferCount:8];
                    check(queue != nil, @"cached presentation queue", nil);
                }
            }
        }
    }
    resourceBytes = (atlas.buffer ? atlas.buffer.allocatedSize : atlas.allocatedSize) + strip.allocatedSize +
                    sharedMap.allocatedSize;
    for (int i = 0; i < SLOTS; ++i)
        resourceBytes += dynamic[i].allocatedSize;
    for (int i = 0; i < SCENES; ++i)
        resourceBytes += scenes[i].allocatedSize;
    return self;
}
- (BOOL)prepareScene:(unsigned)i generation:(uint32_t)generation {
    if (i >= sceneCount || !scenes[i]) return NO;
    ScrollQuad temp[COUNT * QUADS];
    if (sharedMap) {
        uint32_t colors[64] = {0};
        if (!scroll_rows(temp, COUNT * QUADS, width, 0, generation) || !recolor(paintMap, temp, colors))
            return NO;
        lookupColors(scenes[i].contents, colors);
        if (generation) atomic_fetch_add_explicit(&recolors, 1, memory_order_relaxed);
        return YES;
    }
    if (indexedScene(mode)) return NO;
    ScrollQuad *dst = (packed[i] || spans[i] || batches[i]) ? temp : scenes[i].contents;
    bool (*prepare)(ScrollQuad *, size_t, uint32_t, uint32_t, uint32_t) =
        cards ? (fractional(mode) ? scroll_glide_cards : scroll_cards) : scroll_rows;
    if (!prepare(dst, COUNT * QUADS, width, 0, generation)) return NO;
    uint32_t c = dst[0].color;
    background[i] = MTLClearColorMake((c >> 16 & 255) / 255., (c >> 8 & 255) / 255., (c & 255) / 255., 1.);
    if (mode == Packed) return packScene(packed[i], dst, boxes, width);
    if (mode == GlideCompact) return packFractional(packed[i], dst, boxes, width);
    if (mode == GlideBatches || mode == GlideSpans) {
        uint32_t *colors = batches[i] ? batches[i]->colors : spans[i]->colors;
        // The producer owns this free slot. Never patch colors in the
        // active generation or consult a live GPU buffer for shape data.
        if (paintMap && originalShape[i] && recolor(paintMap, dst, colors)) {
            atomic_fetch_add_explicit(&recolors, 1, memory_order_relaxed);
            return YES;
        }
        const bool first = paintMap && !i && !generation && !paintMap->count;
        if (first) memcpy(paintMap->shape, dst, sizeof(paintMap->shape));
        originalShape[i] = false;
        uint8_t scratch[SpanScratch];
        SpanScene ordered;
        SpanScene *sorted = batches[i] ? &ordered : spans[i];
        if (!spanScene(sorted, dst, boxes, width, scratch, sizeof(scratch))) return NO;
        if (batches[i] && !groupSpans(batches[i], sorted)) return NO;
        if (first) captureMap(paintMap, paintMap->shape, colors, sorted->prefix[PaletteCount]);
        // Initialization publishes the same generation-zero template
        // into every slot. A geometry change disables reuse for that slot.
        originalShape[i] = paintMap && paintMap->count && !generation;
        return YES;
    }
    if (mode == Trimmed) return trimScene(dst, boxes, width);
    if (mode == GlideTrim || mode == GlideLinear || mode == GlideEmpty) {
        if (!trimScene(dst, boxes, width)) return NO;
        // Keep a one-pixel strip at the incoming top edge. This blends
        // the pass clear over the previous separator at fractional offsets.
        for (unsigned j = 0; j < COUNT; ++j) {
            ScrollQuad *q = dst + j * QUADS;
            if (!q->w) {
                q->w = width;
                q->h = 1;
            }
        }
    }
    return YES;
}
- (BOOL)encode:(id<MTLCommandBuffer>)cmd
          into:(id<MTLTexture>)target
        offset:(unsigned)offset
         scene:(unsigned)scene
    generation:(uint32_t)generation
          slot:(unsigned)slot
          mode:(DrawMode)kind {
    ScrollView v = {width, (uint32_t)target.height, fractional(kind) ? offset : offset % PERIOD, COUNT};
    if (indexedScene(kind)) {
        if (scene >= sceneCount || !compute || !atlas || !scenes[scene] || !target) return NO;
        id<MTLComputeCommandEncoder> encoder = [cmd computeCommandEncoder];
        if (!encoder) return NO;
        if (sharedMap) [encoder setBuffer:sharedMap offset:0 atIndex:2];
        scroll_lookup(address(encoder), address(compute), address(scenes[scene]), address(atlas),
                      address(target), v, kind == GlidePair ? 2 : 1);
        return YES;
    }
    if (kind == GlideCompute) {
        id<MTLComputeCommandEncoder> encoder = [cmd computeCommandEncoder];
        if (!encoder || !compute || !strip || !target) return NO;
        scroll_compute(address(encoder), address(compute), address(strip), address(target), v);
        return YES;
    }
    id<MTLBuffer> geometry = scenes[scene];
    if (kind == Rebuild) {
        geometry = dynamic[slot];
        v.rows = (v.height + v.offset % ROW_HEIGHT + ROW_HEIGHT - 1) / ROW_HEIGHT;
        if (v.rows * QUADS * sizeof(ScrollQuad) > geometry.length ||
            !(cards ? scroll_cards : scroll_rows)(geometry.contents, v.rows * QUADS, width,
                                                  v.offset / ROW_HEIGHT, generation))
            return NO;
        v.offset %= ROW_HEIGHT;
    }
    MTLRenderPassDescriptor *pass = passes[slot];
    MTLRenderPassColorAttachmentDescriptor *a = pass.colorAttachments[0];
    a.texture = target;
    // The glyph pass blends. Clear avoids undefined destination values.
    a.loadAction = (kind == Baked || kind == GlideCache) ? MTLLoadActionDontCare : MTLLoadActionClear;
    a.clearColor = MTLClearColorMake(0.08, 0.10 + (offset % 256) / 8192., 0.14, 1.0);
    if (foldBackground(kind)) a.clearColor = background[scene];
    configureViewport(self, kind, scene, &v);
    id<MTLRenderCommandEncoder> e = [cmd renderCommandEncoderWithDescriptor:pass];
    a.texture = nil; // Never pin a drawable between display link callbacks.
    if (!e) return NO;
    if (kind == Clear || kind == GlideEmpty)
        [e endEncoding];
    else if (kind == GlideBatches)
        scroll_batches(address(e), address(fills), address(glyphs), address(atlas), address(geometry), v);
    else if (kind == Baked || kind == GlideCache)
        scroll_encode(address(e), address(blit), address(strip), 0, v);
    else
        scroll_encode(address(e), address(glyphs), address(atlas), address(geometry), v);
    return YES;
}
// Build the CA comparison once, off the display path. Two layers reuse
// the same CGImage when scrolling over the end of the synthetic document.
- (CGImageRef)copyRows {
    id<MTLTexture> t = targetTexture(device, width, PERIOD, YES);
    id<MTLCommandBuffer> work = [queue commandBuffer];
    check([self encode:work into:t offset:0 scene:0 generation:0 slot:0 mode:Retained], @"cache contents", nil);
    [work commit];
    [work waitUntilCompleted];
    check(work.status == MTLCommandBufferStatusCompleted, @"cache completion", work.error);
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef context = CGBitmapContextCreate(NULL, width, PERIOD, 8, width * 4, color,
                                                 kCGBitmapByteOrder32Little | kCGImageAlphaPremultipliedFirst);
    check(context != NULL, @"cache context", nil);
    [t getBytes:CGBitmapContextGetData(context)
        bytesPerRow:width * 4
         fromRegion:MTLRegionMake2D(0, 0, width, PERIOD)
        mipmapLevel:0];
    CGImageRef image = CGBitmapContextCreateImage(context);
    check(image != NULL, @"cache image", nil);
    CGContextRelease(context);
    CGColorSpaceRelease(color);
    return image;
}
- (int)verify:(NSString *)file {
    size_t bytes = (size_t)width * height * 4;
    unsigned char *reference = malloc(bytes), *test = malloc(bytes);
    check(reference && test, @"readback", nil);
    id<MTLTexture> t = targetTexture(device, width, height, YES);
    unsigned offsets[] = {0,           1,          31,     50,          95, 96, 97, PERIOD - height,
                          PERIOD - 97, PERIOD - 1, PERIOD, PERIOD + 113};
    Renderer *compact = [[Renderer alloc] initWithWidth:width
                                                 height:height
                                                   mode:Packed
                                                 scenes:1
                                                 verify:NO
                                                  cards:cards];
    Renderer *trimmed = [[Renderer alloc] initWithWidth:width
                                                 height:height
                                                   mode:Trimmed
                                                 scenes:1
                                                 verify:NO
                                                  cards:cards];
    id modern = nil, compact4 = nil, trimmed4 = nil;
    if (@available(macOS 26.0, *)) {
        if ([device supportsFamily:MTLGPUFamilyMetal4]) {
            modern = [[MetalFour alloc] initWithRenderer:self layer:nil];
            compact4 = [[MetalFour alloc] initWithRenderer:compact layer:nil];
            trimmed4 = [[MetalFour alloc] initWithRenderer:trimmed layer:nil];
            check(modern != nil && compact4 != nil && trimmed4 != nil, @"Metal 4 verification", nil);
        }
    }
    unsigned long long compared = 0, wrong = 0;
    for (unsigned k = 0; k < sizeof(offsets) / sizeof(*offsets); ++k) {
        for (int index = 0; index < (modern ? 8 : 5); ++index)
            @autoreleasepool {
                Renderer *source = index == 3 ? compact : index == 4 ? trimmed : self;
                if (index >= 5) {
                    if (@available(macOS 26.0, *)) {
                        check([(MetalFour *)(index == 5   ? modern
                                             : index == 6 ? compact4
                                                          : trimmed4) testInto:t
                                                                        offset:offsets[k]
                                                                          slot:k % SLOTS],
                              @"Metal 4 pixel validation", nil);
                    }
                } else {
                    id<MTLCommandBuffer> cb = [source->queue commandBuffer];
                    check([source encode:cb
                                    into:t
                                  offset:offsets[k]
                                   scene:0
                              generation:0
                                    slot:k % SLOTS
                                    mode:index >= 3 ? source->mode : (DrawMode)index],
                          @"offscreen pass", nil);
                    [cb commit];
                    [cb waitUntilCompleted];
                    check(cb.status == MTLCommandBufferStatusCompleted, @"offscreen completion", cb.error);
                }
                [t getBytes:test
                    bytesPerRow:width * 4
                     fromRegion:MTLRegionMake2D(0, 0, width, height)
                    mipmapLevel:0];
                if (index == Retained) {
                    checkRows(test, width, height, offsets[k]);
                    memcpy(reference, test, bytes);
                    if (k == 0 && file) {
                        CGColorSpaceRef color = CGColorSpaceCreateDeviceRGB();
                        CGContextRef context =
                            CGBitmapContextCreate(test, width, height, 8, width * 4, color,
                                                  kCGBitmapByteOrder32Little | kCGImageAlphaPremultipliedFirst);
                        CGImageRef image = CGBitmapContextCreateImage(context);
                        NSBitmapImageRep *rep = [[NSBitmapImageRep alloc] initWithCGImage:image];
                        check([[rep representationUsingType:NSBitmapImageFileTypePNG
                                                 properties:@{}] writeToFile:file atomically:YES],
                              @"PNG", nil);
                        CGImageRelease(image);
                        CGContextRelease(context);
                        CGColorSpaceRelease(color);
                    }
                } else {
                    for (size_t i = 0; i < bytes; ++i)
                        if (test[i] != reference[i]) {
                            if (!wrong)
                                fprintf(stderr, "Mismatch %dx%d, offset %u, path %d, byte %zu %u != %u\n",
                                        width, height, offsets[k], index, i, test[i], reference[i]);
                            ++wrong;
                        }
                    compared += bytes;
                }
            }
    }
    free(reference);
    free(test);
    printf("Compared %llu bytes across 12 offsets and %d paths. %llu mismatches.\n", compared, modern ? 8 : 5,
           wrong);
    return wrong ? 1 : 0;
}
@end
