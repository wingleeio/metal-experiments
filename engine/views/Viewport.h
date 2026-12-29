#pragma once
#import "DMViews.h"

// Four paths, same source, motion, format and queue. The first pair ends
// at a sampleable stageTexture. The second pair actually samples it on GPU.
static DMViews *prepared;
static id<MTLTexture> stageTexture, downstream;
static MTLRenderPassDescriptor *reader;

static MTLRenderPassDescriptor *fullPass(id<MTLTexture> dest) {
    MTLRenderPassDescriptor *p = [MTLRenderPassDescriptor new];
    p.colorAttachments[0].loadAction = MTLLoadActionDontCare;
    p.colorAttachments[0].storeAction = MTLStoreActionStore;
    p.colorAttachments[0].texture = dest;
    return p;
}

static void setupViewport(void) {
    prepareSource();
    pageWidth = W;
    pageHeight = PERIOD + 2;
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
    NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
    url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"direct.metallib"];
    NSError *error = nil;
    id<MTLLibrary> lib = [device newLibraryWithURL:url error:&error];
    assert(lib && caQueue);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:pageHeight
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    sheet = [device newTextureWithDescriptor:d iosurface:image[0] plane:0];
    assert(sheet && storageBytes);
    if (arm == 'V' || arm == 'C') {
        DMPage *input = [DMPage pageWithTexture:sheet period:PERIOD];
        prepared = [[DMViews alloc] initWithPage:input
                                          height:H
                                        inverted:YES
                                         library:lib
                                        maxViews:3072
                                        maxBytes:32 * 1024 * 1024];
        assert(prepared && prepared.prepareGPUSeconds > 0.);
        totalPaint += prepared.prepareGPUSeconds;
        storageBytes = prepared.bufferBytes;
        sheet = prepared.filteredPage.texture;
        pageHeight = (unsigned)sheet.height;
        CFRelease(image[0]);
        image[0] = NULL;
    }
    MTLRenderPipelineDescriptor *setup = [MTLRenderPipelineDescriptor new];
    setup.vertexFunction = [lib newFunctionWithName:@"dmVertex"];
    setup.fragmentFunction = [lib newFunctionWithName:@"dmFull"];
    setup.colorAttachments[0].pixelFormat = d.pixelFormat;
    pipeline = [device newRenderPipelineStateWithDescriptor:setup error:&error];
    d.height = H;
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
    stageTexture = [device newTextureWithDescriptor:d];
    pass = fullPass(stageTexture);
    assert(stageTexture && pass && pipeline);
    if (arm == 'D' || arm == 'C') {
        downstream = [device newTextureWithDescriptor:d];
        reader = fullPass(downstream);
        assert(downstream && reader);
    }
}

static void viewportDraw(id<MTLCommandBuffer> c, MTLRenderPassDescriptor *p, id<MTLTexture> tex, uint32_t y,
                         uint32_t flags) {
    id<MTLRenderCommandEncoder> e = [c renderCommandEncoderWithDescriptor:p];
    assert(e && tex && p.colorAttachments[0].texture != tex);
    scroll_encode(metalPointer(e), metalPointer(pipeline), metalPointer(tex), 0, (ScrollView){W, H, y, flags});
}

static void viewportFrame(Tick *r, unsigned k) {
    r->arrive = CACurrentMediaTime();
    id<MTLTexture> src = [prepared viewAt:r->q];
    if (src && !reader) {
        assert(arm == 'V');
        target = src;
        r->returned = CACurrentMediaTime();
        return;
    }
    assert(k < N && !pending[k] && !composing[k]);
    id<MTLCommandBuffer> c = [caQueue commandBuffer];
    assert(c);
    if (!src) {
        uint32_t y = prepared ? [prepared offsetFor:r->q] : r->q;
        viewportDraw(c, pass, sheet, y, PERIOD | (prepared ? 0 : 0x80000000u));
        src = stageTexture;
    }
    if (reader) viewportDraw(c, reader, src, 0, H);
    target = reader ? downstream : src;
    [c commit];
    composing[k] = c;
    pending[k] = r;
    r->returned = CACurrentMediaTime();
}

static void viewportOrigins(void) {
    assert(validation);
    sweep = YES;
    for (unsigned i = 0; i < PERIOD; i++)
        @autoreleasepool {
            rows[i].q = i << 16;
            viewportFrame(rows + i, i % N);
            finishSlot(i % N, NULL);
            checkFrame(i, i % N);
        }
    puts("all 3072 integer origins matched");
}
