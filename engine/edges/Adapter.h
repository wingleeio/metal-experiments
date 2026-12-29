#pragma once
#import "DMEdgePage.h"

// This is a private DMViews from paintDirect, never shared with a consumer.
// Create the spare from the very same generation before making any patches.
static DMEdgePage *patches;
static id<MTLTexture> validationOutput;
static DMViews *copyTable(DMViews *first) {
    id<MTLTexture> raw = first.filteredPage.texture;
    id<MTLCommandQueue> worker = [device newCommandQueueWithMaxCommandBufferCount:2];
    if (!worker) return nil;
    return [[DMViews alloc] initWithWidth:W
                                   period:PERIOD
                                   height:H
                                 inverted:YES
                                    queue:worker
                                 maxViews:3072
                                 maxBytes:32 * 1024 * 1024
                                    paint:^BOOL(id<MTLCommandBuffer> c, id<MTLTexture> next) {
                                        id<MTLBlitCommandEncoder> e = [c blitCommandEncoder];
                                        if (!e) return NO;
                                        [e copyFromTexture:raw toTexture:next];
                                        [e endEncoding];
                                        return YES;
                                    }];
}

static void setupPatches(DMViews *first) {
    DMViews *second = (arm == 'D') ? copyTable(first) : nil;
    assert(arm == 'S' || (arm == 'D' && second && second.prepareGPUSeconds > 0.));
    patches = [[DMEdgePage alloc] initWithFirst:first spare:second indexBudget:8 * 1024 * 1024];
    assert(patches);
    storageBytes += second.bufferBytes + patches.indexBytes;
    totalPaint += second.prepareGPUSeconds;
    if (validation) {
        // Every checked viewport, including each whole origin, is read by
        // a real Metal consumer. Timed trials stop before this consumer.
        caQueue = [device newCommandQueueWithMaxCommandBufferCount:4];
        MTLTextureDescriptor *d =
            [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                               width:W
                                                              height:H
                                                           mipmapped:NO];
        d.storageMode = MTLStorageModeShared;
        validationOutput = [device newTextureWithDescriptor:d];
        assert(validationOutput && caQueue);
        fprintf(stderr, "edges %zu %zu %zu %zu\n", (size_t)patches.count, (size_t)patches.differingPixels,
                (size_t)patches.runs, (size_t)patches.indexBytes);
    }
}

static void patchFrame(Tick *r, unsigned k, Ticket *ticket) {
    unsigned slot = (arm == 'D') ? k : 0;
    assert(k < N);
    target = [patches acquire:r->q slot:slot];
    assert(target && !([patches available] & (1u << slot)));
    if (ticket) {
        ticket->stores = (unsigned)patches.lastWrites;
        ticket->backing = slot + 1;
    }
    if (validation) {
        id<MTLCommandBuffer> reader = [caQueue commandBuffer];
        id<MTLBlitCommandEncoder> copy = [reader blitCommandEncoder];
        assert(copy && reader);
        [copy copyFromTexture:target toTexture:validationOutput];
        [copy endEncoding];
        assert([patches releaseSlot:slot reader:reader]);
        assert(![patches acquire:r->q slot:slot]);
        if (arm == 'D') {
            // The other backing can change, even across the wrap, without
            // changing a single byte of the not-yet-committed read.
            unsigned other = slot ^ 1;
            assert([patches acquire:(r->q ^ 0xffffu) slot:other]);
            assert([patches releaseSlot:other reader:nil]);
        }
        [reader commit];
        [reader waitUntilCompleted];
        assert(reader.status == MTLCommandBufferStatusCompleted);
        target = validationOutput;
    } else {
        assert(!caQueue && !validationOutput);
        assert([patches releaseSlot:slot reader:nil]);
    }
    r->returned = CACurrentMediaTime();
}
