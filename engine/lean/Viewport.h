#pragma once
#import "DMFilter.h"

// All clients expose the same dimensions to a read-only consumer.
static DMViews *prepared;
static DMPage *inputPage;
static DMFilter *writer;
static id<MTLTexture> stageTexture, extra[2];
static DMPreview planned;
static unsigned depth;
static id<MTLCommandBuffer> producer;

// The completion check is deliberately nonblocking. No hit can depend on a
// command still being executed, even if it has already been scheduled.
static unsigned completedLane(const Ticket *t, unsigned y) {
    if (!depth || !producer) return 0;
    unsigned lane = dmPreviewLane(planned, t->tick, t->accepted, y);
    if (!lane) return 0;
    MTLCommandBufferStatus status = producer.status;
    assert(status != MTLCommandBufferStatusError);
    return status == MTLCommandBufferStatusCompleted ? lane : 0;
}

static MTLRenderPassDescriptor *fullPass(id<MTLTexture> dest) {
    MTLRenderPassDescriptor *p = [MTLRenderPassDescriptor new];
    p.colorAttachments[0].loadAction = MTLLoadActionDontCare;
    p.colorAttachments[0].storeAction = MTLStoreActionStore;
    p.colorAttachments[0].texture = dest;
    return p;
}

static DMViews *paintDirect(id<MTLLibrary> library) {
    Renderer *r = make(GlideMap);
    assert(compactMode == 'D' && !r->sharedMap && r->device == device && r->scenes[0] && r->atlas);
    id<MTLFunction> fn = [library newFunctionWithName:@"dmDirectRows"];
    id<MTLComputePipelineState> pipeline = [device newComputePipelineStateWithFunction:fn error:NULL];
    assert(pipeline && pipeline.maxTotalThreadsPerThreadgroup >= tile.x * tile.y);
    DMViews *result = [[DMViews alloc]
        initWithWidth:W
               period:PERIOD
               height:H
             inverted:YES
                queue:r->queue
             maxViews:3072
             maxBytes:32 * 1024 * 1024
                paint:^BOOL(id<MTLCommandBuffer> cmd, id<MTLTexture> image) {
                    id<MTLComputeCommandEncoder> e = [cmd computeCommandEncoder];
                    if (!e) return NO;
                    ScrollView v = {W, (uint32_t)image.height, 0, COUNT};
                    scroll_lookup(metalPointer(e), metalPointer(pipeline), metalPointer(r->scenes[0]),
                                  metalPointer(r->atlas), metalPointer(image), v, 1, tile.x, tile.y);
                    return YES;
                }];
    r->queue = nil;
    return result;
}

static void setupViewport(void) {
    bool direct = arm == 'L' || arm == 'A';
    if (direct) {
        device = MTLCreateSystemDefaultDevice();
        assert(device && PERIOD == 3072);
    } else {
        prepareSource();
        caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
        assert(caQueue);
    }
    pageWidth = W;
    pageHeight = PERIOD + 2;
    NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
    url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"direct.metallib"];
    NSError *error = nil;
    id<MTLLibrary> lib = [device newLibraryWithURL:url error:&error];
    assert(lib);
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W
                                                                                height:pageHeight
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    if (direct) {
        @autoreleasepool {
            prepared = paintDirect(lib);
            assert(prepared && prepared.prepareGPUSeconds > 0);
            totalPaint = prepared.prepareGPUSeconds;
            storageBytes = prepared.bufferBytes;
            sheet = prepared.filteredPage.texture;
            pageHeight = (unsigned)sheet.height;
            assert(!image[0]);
        }
        caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
        assert(caQueue);
    } else {
        sheet = [device newTextureWithDescriptor:d iosurface:image[0] plane:0];
        assert(sheet && storageBytes);
        inputPage = [DMPage pageWithTexture:sheet period:PERIOD];
        assert(inputPage);
        if (arm != 'F') {
            prepared = [[DMViews alloc] initWithPage:inputPage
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
            inputPage = nil;
            CFRelease(image[0]);
            image[0] = NULL;
        }
    }
    if (arm != 'F') {
        writer = [[DMFilter alloc] initWithLibrary:lib];
        assert(writer);
    } else {
        MTLRenderPipelineDescriptor *setup = [MTLRenderPipelineDescriptor new];
        setup.vertexFunction = [lib newFunctionWithName:@"dmVertex"];
        setup.fragmentFunction = [lib newFunctionWithName:@"dmFull"];
        setup.colorAttachments[0].pixelFormat = d.pixelFormat;
        pipeline = [device newRenderPipelineStateWithDescriptor:setup error:&error];
        assert(pipeline);
    }
    d.height = H;
    d.usage = MTLTextureUsageShaderRead | (writer ? MTLTextureUsageShaderWrite : MTLTextureUsageRenderTarget);
    stageTexture = [device newTextureWithDescriptor:d];
    assert(stageTexture);
    depth = arm == 'A' ? 1 : 0;
    for (unsigned i = 0; i < depth; i++) {
        extra[i] = [device newTextureWithDescriptor:d];
        assert(extra[i]);
        storageBytes += extra[i].allocatedSize;
    }
    if (!writer) pass = fullPass(stageTexture);
}

static void viewportDraw(id<MTLCommandBuffer> c, MTLRenderPassDescriptor *p, id<MTLTexture> tex, uint32_t y,
                         uint32_t flags) {
    id<MTLRenderCommandEncoder> e = [c renderCommandEncoderWithDescriptor:p];
    assert(e && tex && p.colorAttachments[0].texture != tex);
    scroll_encode(metalPointer(e), metalPointer(pipeline), metalPointer(tex), 0, (ScrollView){W, H, y, flags});
}

static void viewportFrame(Tick *r, unsigned k, Ticket *t) {
    r->arrive = CACurrentMediaTime();
    if (t && t->lane) {
        target = extra[t->lane - 1];
        r->returned = CACurrentMediaTime();
        return;
    }
    id<MTLTexture> src = [prepared viewAt:r->q];
    if (src) {
        assert(arm != 'F');
        target = src;
        r->returned = CACurrentMediaTime();
        return;
    }
    assert(k < N && !pending[k] && !composing[k]);
    id<MTLCommandBuffer> c = [caQueue commandBuffer];
    assert(c);
    if (writer) {
        assert(dmEncodeFraction(writer, prepared, stageTexture, r->q, c));
        if (t && depth) {
            // All writes use this one ordered queue. Do not transfer an
            // output to a reader that outlives the next write to that image.
            planned = owner.state.autonomous ? dmPreview(&owner, t->tick, depth) : (DMPreview){0};
            t->prepare1 = planned.q[0];
            t->prepare2 = planned.q[1];
            for (unsigned i = 0; i < depth && planned.q[i]; i++)
                assert(dmEncodeFraction(writer, prepared, extra[i], planned.q[i], c));
            producer = planned.q[0] ? c : nil;
        }
    } else {
        uint32_t y = prepared ? [prepared offsetFor:r->q] : r->q;
        viewportDraw(c, pass, sheet, y, PERIOD | (prepared ? 0 : 0x80000000u));
    }
    target = stageTexture;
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
            viewportFrame(rows + i, i % N, NULL);
            finishSlot(i % N, NULL);
            checkFrame(i, i % N);
        }
    puts("all 3072 integer origins matched");
}
