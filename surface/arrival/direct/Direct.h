#pragma once
#include "Coordinates.h"

// The final render target is application-owned. Nothing in this client
// requests a drawable or talks to a display. Keep its format, flags and
// orientation identical to the Core Animation control.
static id<MTLTexture> sheet;
static id<MTLBuffer> bindings;
static id<MTLRenderPipelineState> pipeline;
static MTLRenderPassDescriptor *pass;
static unsigned pageWidth, pageHeight;
static double setupCPU, setupWall;
static uint64_t afterSetup;

static void compressPage(Renderer *r, id<MTLLibrary> library) {
    ScrollQuad q[COUNT * QUADS];
    Coordinates map;
    assert((cards ? scroll_glide_cards : scroll_rows)(q, COUNT * QUADS, W, 0, 0));
    assert(planCoordinates(&map, W, q, COUNT * QUADS));
    bindings = [device newBufferWithBytes:map.sample
                                   length:(W + PERIOD) * sizeof(uint16_t)
                                  options:MTLResourceStorageModeShared];
    id<MTLBuffer> input = [device newBufferWithBytes:map.original
                                              length:(map.width + map.height) * sizeof(uint16_t)
                                             options:MTLResourceStorageModeShared];
    MTLTextureDescriptor *out =
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                           width:map.width
                                                          height:map.height
                                                       mipmapped:NO];
    out.storageMode = MTLStorageModePrivate;
    out.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    sheet = [device newTextureWithDescriptor:out];
    NSError *error = nil;
    id<MTLComputePipelineState> paint =
        [device newComputePipelineStateWithFunction:[library newFunctionWithName:@"sheetPrepare"] error:&error];
    assert(sheet && paint && input && bindings && r->atlas && r->scenes[0]);
    id<MTLCommandBuffer> command = [caQueue commandBuffer];
    id<MTLComputeCommandEncoder> encoder = [command computeCommandEncoder];
    [encoder setComputePipelineState:paint];
    [encoder setBuffer:r->scenes[0] offset:0 atIndex:0];
    [encoder setBuffer:input offset:0 atIndex:1];
    [encoder setBytes:&W length:sizeof(W) atIndex:2];
    [encoder setTexture:r->atlas atIndex:0];
    [encoder setTexture:sheet atIndex:1];
    [encoder dispatchThreads:MTLSizeMake(map.width, map.height, 1) threadsPerThreadgroup:MTLSizeMake(32, 8, 1)];
    [encoder endEncoding];
    [command commit];
    // Preparation worker only. The active loop has no GPU wait.
    [command waitUntilCompleted];
    assert(command.status == MTLCommandBufferStatusCompleted);
    totalPaint = command.GPUEndTime - command.GPUStartTime;
    assert(totalPaint > 0);
    storageBytes = sheet.allocatedSize + bindings.allocatedSize;
    pageWidth = map.width;
    pageHeight = map.height;
}

static void setupDirect(char client) {
    pageWidth = W;
    pageHeight = PERIOD + 2;
    if (client == 'N') {
        prepareSource();
        prepareCompositor();
        return;
    }
    Renderer *r = nil;
    if (client == 'F') {
        prepareSource();
        MTLTextureDescriptor *d =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:W
                                                              height:PERIOD + 2
                                                           mipmapped:NO];
        d.usage = MTLTextureUsageShaderRead;
        d.storageMode = MTLStorageModeShared;
        sheet = [device newTextureWithDescriptor:d iosurface:image[0] plane:0];
    } else {
        assert(client == 'X' || client == 'D');
        r = make(GlideMap);
        device = r->device;
        assert(!r->sharedMap && compactMode == 'D');
    }
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
    NSURL *url = [NSURL fileURLWithPath:NSProcessInfo.processInfo.arguments[0]];
    url = [url.URLByDeletingLastPathComponent URLByAppendingPathComponent:@"direct.metallib"];
    NSError *error = nil;
    id<MTLLibrary> library = [device newLibraryWithURL:url error:&error];
    assert(library && caQueue);
    NSString *fragment = @"sheetFull";
    if (client == 'X') {
        compressPage(r, library);
        fragment = @"sheetPacked";
    } else if (client == 'D') {
        sheet = r->atlas;
        bindings = r->scenes[0];
        storageBytes =
            (sheet.buffer ? sheet.buffer.allocatedSize : sheet.allocatedSize) + bindings.allocatedSize;
        pageWidth = pageHeight = 0;
        fragment = @"sheetDictionary";
    }
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.vertexFunction = [library newFunctionWithName:@"sheetVertex"];
    d.fragmentFunction = [library newFunctionWithName:fragment];
    d.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
    pipeline = [device newRenderPipelineStateWithDescriptor:d error:&error];
    MTLTextureDescriptor *dest =
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                           width:W
                                                          height:H
                                                       mipmapped:NO];
    dest.storageMode = MTLStorageModeShared;
    dest.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    target = [device newTextureWithDescriptor:dest];
    pass = [MTLRenderPassDescriptor new];
    pass.colorAttachments[0].loadAction = MTLLoadActionDontCare;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    pass.colorAttachments[0].texture = target;
    assert(sheet && pipeline && target && pass && storageBytes);
}

static inline size_t metalPointer(id obj) {
    return (size_t)(__bridge void *)obj;
}

static void outputFrame(Tick *r, unsigned k, double local, Input *input) {
    if (arm == 'N') {
        submitFrame(r, k, local, input);
        return;
    }
    r->arrive = CACurrentMediaTime();
    assert(!pending[k] && !composing[k]);
    id<MTLCommandBuffer> command = [caQueue commandBuffer];
    id<MTLRenderCommandEncoder> encoder = [command renderCommandEncoderWithDescriptor:pass];
    assert(encoder);
    if (bindings) [encoder setFragmentBuffer:bindings offset:0 atIndex:0];
    ScrollView params = {W, H, r->q, 0};
    scroll_encode(metalPointer(encoder), metalPointer(pipeline), metalPointer(sheet), 0, params);
    [command commit];
    composing[k] = command;
    pending[k] = r;
    r->returned = CACurrentMediaTime();
}

static void checkOrigins(void) {
    assert(validation && arm != 'N');
    sweep = YES;
    for (unsigned i = 0; i < PERIOD; i++)
        @autoreleasepool {
            rows[i].q = i << 16;
            outputFrame(rows + i, i % N, 0., NULL);
            finishSlot(i % N, NULL);
            checkFrame(i, i % N);
        }
    puts("all 3072 integer origins matched");
}
