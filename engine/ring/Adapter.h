#pragma once
#import "DMEdgePage.h"

#import "DMRingPage.h"

@protocol DMOutput
- (unsigned)available;
- (id<MTLTexture>)acquire:(uint32_t)y slot:(NSUInteger)i;
- (BOOL)releaseSlot:(NSUInteger)i reader:(id<MTLCommandBuffer>)reader;
@property(nonatomic, readonly) NSUInteger lastWrites;
@end
static id<DMOutput> patches;
static id<MTLTexture> validationOutput;
static DMRingPage *ring;

static void setupPatches(DMViews *first) {
    if (arm == 'S') {
        DMEdgePage *table = [[DMEdgePage alloc] initWithFirst:first spare:nil indexBudget:8 * 1024 * 1024];
        assert(table);
        storageBytes += table.indexBytes;
        patches = (id<DMOutput>)table;
        if (validation)
            fprintf(stderr, "edges 1 %zu %zu %zu\n", (size_t)table.differingPixels, (size_t)table.runs,
                    (size_t)table.indexBytes);
    } else {
        assert(arm == 'R' || arm == 'D');
        ring = [[DMRingPage alloc] initWithPaint:first.filteredPage.texture
                                          period:PERIOD
                                          height:H
                                        inverted:YES
                                           count:(arm == 'D' ? 2u : 1u)
                                        maxViews:4096
                                        maxBytes:32 * 1024 * 1024];
        assert(ring);
        storageBytes = ring.bufferBytes + ring.indexBytes;
        pageHeight = 2 * H;
        patches = (id<DMOutput>)ring;
        if (validation)
            fprintf(stderr, "ring %zu %zu %zu %zu %zu %zu %zu\n", (size_t)ring.count,
                    (size_t)ring.differingPixels, (size_t)ring.runs, (size_t)ring.indexBytes,
                    (size_t)ring.solids, (size_t)ring.batches, (size_t)ring.bufferBytes);
    }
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
        ticket->exposed = (unsigned)ring.lastExposed;
        ticket->crossed = ring.lastCrossed;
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
