#pragma once
#import "DMRingPage.h"
#import "DMMappedWrite.h"

unsigned workerLimit = 8;
BOOL skipPipelines;
static const char version = 'T';
static DMRingPage *patches;
static id<MTLTexture> checkedView;
static inline void dmTraceStage(const char *name) { (void)name; }
static bool mapped(void) { return variant == 'C' || variant == 'R'; }

static void setupPatches(id unused, id<MTLTexture> scratch, const DMSourceRows *rows) {
    (void)unused;
    assert(rows && scratch.height == 2);
    unsigned count = variant == 'R' ? Destinations : 1;
    patches = [[DMRingPage alloc] initWithPaint:scratch stream:rows period:PERIOD height:H inverted:YES
                                          count:count maxViews:4096 maxBytes:48 * 1024 * 1024];
    assert(patches && [patches available] == (1u << count) - 1);
}

#include "Worker.h"

static void setupMapped(void) {
    assert(mapped() && !caQueue && !patches);
    device = MTLCreateSystemDefaultDevice();
    assert(device.hasUnifiedMemory && PERIOD == 3072);
    pageWidth = W;
    pageHeight = PERIOD + 2;
    skipPipelines = YES;
    @autoreleasepool {
        Renderer *r = [[Renderer alloc] initWithWidth:W height:H mode:GlideMap scenes:1 verify:NO cards:cards];
        assert(r && !r->queue && !r->compute && r->scenes[0] && r->atlas && device == r->device);
        cpuRows(r);
    }
    skipPipelines = NO;
    if (variant == 'C') {
        for (unsigned i = 0; i < Destinations; i++) {
            dest[i] = dmNewMappedDestination(device, W, H, 8 * 1024 * 1024);
            assert(dest[i].buffer);
        }
    }
    if (!validation) return;
    caQueue = [device newCommandQueueWithMaxCommandBufferCount:1];
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:W height:H mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    checkedView = [device newTextureWithDescriptor:d];
    assert(caQueue && checkedView);
}

static void mappedFrame(Tick *r, unsigned pos) {
    // During timing, the owner releases a bank only after the guard in
    // sendWrite has found its lease expired. No GPU reader in this phase.
    bool copy = variant == 'C';
    unsigned i = copy ? 0 : pos;
    if (!copy && !validation && dest[pos]) assert([patches releaseSlot:i reader:nil]);
    id<MTLTexture> src = [patches acquire:r->q slot:i];
    assert(src);
    if (copy) {
        if (validation) {
            assert(!dmReplaceMappedViewport(src, src));
            memset(dest[pos].buffer.contents, 0x57, dest[pos].buffer.length);
        }
        assert(dmReplaceMappedViewport(src, dest[pos]));
        assert([patches releaseSlot:0 reader:nil]);
    } else {
        dest[pos] = src;
    }
    target = dest[pos];
    r->returned = CACurrentMediaTime();
    if (!validation) {
        assert(!caQueue);
        return;
    }
    // Outside the timed runs, check the actual bytes read by Metal.
    id<MTLCommandBuffer> cb = [caQueue commandBuffer];
    id<MTLBlitCommandEncoder> reader = [cb blitCommandEncoder];
    assert(cb && reader);
    [reader copyFromTexture:target toTexture:checkedView];
    [reader endEncoding];
    if (copy) {
        // Changing the source after return must not change the copy.
        assert([patches acquire:(r->q ^ 0xffffu) slot:0]);
        assert([patches releaseSlot:0 reader:nil]);
    } else {
        assert([patches releaseSlot:i reader:cb]);
        assert(![patches acquire:r->q slot:i]);
    }
    [cb commit];
    [cb waitUntilCompleted];
    assert(cb.status == MTLCommandBufferStatusCompleted);
    target = checkedView;
}
