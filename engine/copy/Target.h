#pragma once
#import "DMTransfer.h"
static DMFilter *filter;
static DMPage *painted;
static id<MTLComputePipelineState> dictionary;
static void preparePrivate(id<MTLLibrary> lib) {
    // Preparation runs before publication. The application never needs CPU
    // access to this version of the page. Only one guard row is sampled.
    Renderer *r = make(GlideMap);
    assert(r && r->device == device && r->scenes[0] && !r->sharedMap && r->atlas);
    pageHeight = PERIOD + 1;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:pageHeight
                                                                             mipmapped:NO];
    d.usage = MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead;
    d.storageMode = MTLStorageModePrivate;
    sheet = [device newTextureWithDescriptor:d];
    assert(sheet && sheet.storageMode == MTLStorageModePrivate);
    storageBytes = sheet.allocatedSize;
    id<MTLFunction> fn = [lib newFunctionWithName:@"dmDirectRows"];
    id<MTLComputePipelineState> paint = [device newComputePipelineStateWithFunction:fn error:NULL];
    id<MTLCommandBuffer> cb = [r->queue commandBuffer];
    id<MTLComputeCommandEncoder> e = [cb computeCommandEncoder];
    assert(cb && paint && paint.maxTotalThreadsPerThreadgroup >= tile.x * tile.y && e);
    scroll_lookup(metalPointer(e), metalPointer(paint), metalPointer(r->scenes[0]), metalPointer(r->atlas),
                  metalPointer(sheet), (ScrollView){W, pageHeight, 0, COUNT}, 1, tile.x, tile.y);
    [cb commit];
    [cb waitUntilCompleted];
    assert(cb.status == MTLCommandBufferStatusCompleted && cb.GPUEndTime > cb.GPUStartTime);
    totalPaint = cb.GPUEndTime - cb.GPUStartTime;
    r->queue = nil;
}

static void setupViewport(void) {
    pageWidth = W;
    if (arm == 'F')
        prepareSource();
    else
        device = MTLCreateSystemDefaultDevice();
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
    assert(caQueue && PERIOD == 3072 && N == 2);
    NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
    url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"direct.metallib"];
    id<MTLLibrary> lib = [device newLibraryWithURL:url error:NULL];
    assert(lib);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:PERIOD + 2
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    if (arm == 'F') {
        pageHeight = PERIOD + 2;
        sheet = [device newTextureWithDescriptor:d iosurface:image[0] plane:0];
        assert(sheet);
    } else if (arm == 'C' || arm == 'H') {
        // Same physical order as the final consumer. A seam can be
        // written in two rectangles with no vertical conversion.
        preparePrivate(lib);
        filter = [[DMFilter alloc] initWithLibrary:lib];
        painted = [DMPage pageWithTexture:sheet period:PERIOD];
        assert(filter && painted);
    } else
        @autoreleasepool {
            assert(arm == 'K');
            Renderer *r = make(GlideMap);
            sheet = r->atlas;
            bindings = r->scenes[0];
            assert(sheet && bindings && !r->sharedMap && compactMode == 'D');
            storageBytes =
                (sheet.buffer ? sheet.buffer.allocatedSize : sheet.allocatedSize) + bindings.allocatedSize;
            pageWidth = pageHeight = 0;
            r->queue = nil;
            id<MTLFunction> fn = [lib newFunctionWithName:@"pageDecode"];
            dictionary = [device newComputePipelineStateWithFunction:fn error:NULL];
            assert(dictionary && dictionary.maxTotalThreadsPerThreadgroup >= 256);
        }
    assert(storageBytes && (totalPaint > 0.) == (arm != 'K'));
    d.height = H;
    d.usage =
        MTLTextureUsageShaderRead | (arm == 'F' ? MTLTextureUsageRenderTarget : MTLTextureUsageShaderWrite);
    stageTexture = [device newTextureWithDescriptor:d];
    assert(stageTexture);
    if (arm == 'F') {
        MTLRenderPipelineDescriptor *setup = [MTLRenderPipelineDescriptor new];
        setup.vertexFunction = [lib newFunctionWithName:@"dmVertex"];
        setup.fragmentFunction = [lib newFunctionWithName:@"dmFull"];
        setup.colorAttachments[0].pixelFormat = d.pixelFormat;
        pipeline = [device newRenderPipelineStateWithDescriptor:setup error:NULL];
        pass = fullPass(stageTexture);
        assert(pipeline && pass);
    }
}

static void viewportFrame(Tick *r, unsigned k, Ticket *t) {
    r->arrive = CACurrentMediaTime();
    assert(k < N && !pending[k] && !composing[k]);
    id<MTLCommandBuffer> c = [caQueue commandBuffer];
    assert(c);
    if (arm == 'F') {
        id<MTLRenderCommandEncoder> e = [c renderCommandEncoderWithDescriptor:pass];
        assert(e);
        scroll_encode(metalPointer(e), metalPointer(pipeline), metalPointer(sheet), 0,
                      (ScrollView){W, H, r->q, PERIOD | 0x80000000u});
    } else if (arm == 'K') {
        id<MTLComputeCommandEncoder> e = [c computeCommandEncoder];
        assert(e);
        scroll_lookup(metalPointer(e), metalPointer(dictionary), metalPointer(bindings), metalPointer(sheet),
                      metalPointer(stageTexture), (ScrollView){W, H, r->q, COUNT}, 1, 32, 8);
    } else {
        unsigned top = (PERIOD - H) << 16;
        unsigned q = top >= r->q ? top - r->q : top + (PERIOD << 16) - r->q;
        DMTransferKind kind = dmTransfer(filter, painted, stageTexture, q, arm == 'H', c);
        assert(kind != DMTransferDeclined);
        if (t) t->transfer = kind;
    }
    target = stageTexture;
    [c commit];
    composing[k] = c;
    pending[k] = r;
    r->returned = CACurrentMediaTime();
}
