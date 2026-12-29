#pragma once
#import "DMRingPage.h"

// The ordered output has a single owner. Ring lifetime is tracked separately
// from that output because the CPU mutates the input bank on the next use.
static DMRingPage *banks;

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
    id<MTLFunction> fn = [lib newFunctionWithName:@"dmForwardRows"];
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
    } else if (arm == 'P') {
        preparePrivate(lib);
    } else
        @autoreleasepool {
            assert(arm == 'T' || arm == 'B');
            DMViews *first = paintDirect(lib);
            assert(first && first.prepareGPUSeconds > 0);
            totalPaint = first.prepareGPUSeconds;
            banks = [[DMRingPage alloc] initWithPaint:first.filteredPage.texture
                                               period:PERIOD
                                               height:H
                                             inverted:YES
                                                count:N
                                             maxViews:4096
                                             maxBytes:32 * 1024 * 1024];
            assert(banks && banks.available == 3);
            storageBytes = banks.bufferBytes + banks.indexBytes;
            pageHeight = 2 * H;
            if (validation)
                fprintf(stderr, "ring %zu %zu %zu %zu %zu %zu %zu\n", (size_t)banks.count,
                        (size_t)banks.differingPixels, (size_t)banks.runs, (size_t)banks.indexBytes,
                        (size_t)banks.solids, (size_t)banks.batches, (size_t)banks.bufferBytes);
        }
    assert(storageBytes && totalPaint > 0.);
    d.height = H;
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
    stageTexture = [device newTextureWithDescriptor:d];
    assert(stageTexture);
    if (arm != 'B') {
        MTLRenderPipelineDescriptor *setup = [MTLRenderPipelineDescriptor new];
        setup.vertexFunction = [lib newFunctionWithName:@"dmVertex"];
        setup.fragmentFunction = [lib newFunctionWithName:arm == 'T' ? @"dmCopyView" : @"dmFull"];
        setup.colorAttachments[0].pixelFormat = d.pixelFormat;
        pipeline = [device newRenderPipelineStateWithDescriptor:setup error:NULL];
        pass = fullPass(stageTexture);
        assert(pipeline && pass);
    }
}

static void viewportFrame(Tick *r, unsigned k, Ticket *t) {
    r->arrive = CACurrentMediaTime();
    assert(k < N && !pending[k] && !composing[k]);
    id<MTLTexture> src = sheet;
    if (banks) {
        src = [banks acquire:r->q slot:k];
        assert(src);
        if (t) {
            t->backing = k + 1;
            t->stores = (unsigned)banks.lastWrites;
            t->exposed = (unsigned)banks.lastExposed;
            t->crossed = banks.lastCrossed;
        }
    }
    id<MTLCommandBuffer> c = [caQueue commandBuffer];
    assert(c);
    if (arm == 'B') {
        id<MTLBlitCommandEncoder> e = [c blitCommandEncoder];
        assert(e);
        [e copyFromTexture:src toTexture:stageTexture];
        [e endEncoding];
    } else {
        id<MTLRenderCommandEncoder> e = [c renderCommandEncoderWithDescriptor:pass];
        assert(e);
        ScrollView v = {W, H, banks ? 0 : r->q, banks ? 0 : PERIOD | 0x80000000u};
        scroll_encode(metalPointer(e), metalPointer(pipeline), metalPointer(src), 0, v);
    }
    if (banks) {
        BOOL sealed = [banks releaseSlot:k reader:c];
        assert(sealed);
        if (validation) assert(![banks acquire:r->q slot:k]);
    }
    target = stageTexture;
    [c commit];
    composing[k] = c;
    pending[k] = r;
    r->returned = CACurrentMediaTime();
}
