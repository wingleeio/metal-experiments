#pragma once
#import <Metal/Metal.h>
#include <stdatomic.h>

// Shared by the timed host and by the independent footprint probe. All
// functions except the feedback block belong to a single submission thread.
// The owner retains its texture, output, buffer and pipeline through drain.
extern void scroll_triangle4(size_t encoder, size_t pipeline, size_t table);
typedef struct {
    double start, end;
    atomic_bool ready;
} Stamp;
static Stamp stamps[N];
static bool reuse;
static dispatch_group_t drainGroup;
static id<MTLResidencySet> residentSet;
static id<MTL4CommandQueue> commands4;
static id<MTL4CommandAllocator> arenas[N];
static id<MTL4CommandBuffer> lists[N];
static id<MTL4ArgumentTable> arguments[N];
static MTL4RenderPassDescriptor *passes4[N];
static MTL4CommitFeedbackHandler onCompletion[N];
static MTL4CommitOptions *options4[N];
static id<MTLBuffer> views4;

static void prepareSlots(void) {
    assert([device supportsFamily:MTLGPUFamilyMetal4] && sheet && bindings && target);
    NSError *error = nil;
    drainGroup = dispatch_group_create();
    views4 = [device newBufferWithLength:256 * N options:MTLResourceStorageModeShared];
    residentSet = [device newResidencySetWithDescriptor:[MTLResidencySetDescriptor new] error:&error];
    commands4 = [device newMTL4CommandQueue];
    assert(residentSet && views4 && commands4 && drainGroup);
    [residentSet addAllocation:bindings];
    [residentSet addAllocation:views4];
    [residentSet addAllocation:target];
    if (sheet.buffer)
        [residentSet addAllocation:sheet.buffer];
    else
        [residentSet addAllocation:sheet];
    [residentSet commit];
    [commands4 addResidencySet:residentSet];
    MTL4ArgumentTableDescriptor *d = [MTL4ArgumentTableDescriptor new];
    d.maxBufferBindCount = 2;
    d.maxTextureBindCount = 1;
    d.initializeBindings = YES;
    for (unsigned k = 0; k < N; ++k) {
        atomic_init(&stamps[k].ready, false);
        arenas[k] = [device newCommandAllocator];
        lists[k] = [device newCommandBuffer];
        arguments[k] = [device newArgumentTableWithDescriptor:d error:&error];
        assert(arenas[k] && lists[k] && arguments[k]);
        [arguments[k] setAddress:views4.gpuAddress + 256 * k atIndex:0];
        [arguments[k] setAddress:bindings.gpuAddress atIndex:1];
        [arguments[k] setTexture:sheet.gpuResourceID atIndex:0];
        passes4[k] = [MTL4RenderPassDescriptor new];
        passes4[k].renderTargetWidth = W;
        passes4[k].renderTargetHeight = H;
        MTLRenderPassColorAttachmentDescriptor *color = passes4[k].colorAttachments[0];
        color.texture = target;
        color.loadAction = MTLLoadActionDontCare;
        color.storeAction = MTLStoreActionStore;
        options4[k] = [MTL4CommitOptions new];
        onCompletion[k] = ^(id<MTL4CommitFeedback> outcome) {
            Stamp *p = stamps + k;
            assert(!outcome.error);
            p->start = outcome.GPUStartTime;
            p->end = outcome.GPUEndTime;
            assert(p->start > 0 && p->end > p->start);
            atomic_store_explicit(&p->ready, true, memory_order_release);
            dispatch_group_leave(drainGroup);
        };
        assert(passes4[k] && color && options4[k] && onCompletion[k]);
    }
}

static void send4(Tick *r, unsigned k) {
    r->arrive = CACurrentMediaTime();
    assert(!pending[k] && !atomic_load_explicit(&stamps[k].ready, memory_order_relaxed));
    pending[k] = r;
    [arenas[k] reset];
    [lists[k] beginCommandBufferWithAllocator:arenas[k]];
    {
        *(ScrollView *)((uint8_t *)views4.contents + 256 * k) = (ScrollView){W, H, r->q, 0};
        id<MTL4RenderCommandEncoder> encoder = [lists[k] renderCommandEncoderWithDescriptor:passes4[k]];
        assert(encoder);
        scroll_triangle4(metalPointer(encoder), metalPointer(pipeline), metalPointer(arguments[k]));
    }
    [lists[k] endCommandBuffer];
    [options4[k] addFeedbackHandler:onCompletion[k]];
    id<MTL4CommandBuffer> batch[] = {lists[k]};
    dispatch_group_enter(drainGroup);
    [commands4 commit:batch count:1 options:options4[k]];
    r->returned = CACurrentMediaTime();
}

static bool retire4(unsigned k) {
    if (!pending[k]) return true;
    Stamp *p = stamps + k;
    if (!atomic_load_explicit(&p->ready, memory_order_acquire)) return false;
    pending[k]->caStart = p->start;
    pending[k]->caEnd = p->end;
    pending[k] = NULL;
    atomic_store_explicit(&p->ready, false, memory_order_relaxed);
    return true;
}

// Warmup, validation and teardown only. No timed attempt calls this.
static void finishOutput(unsigned k, Tick *r) {
    if (!reuse) {
        finishSlot(k, r);
        return;
    }
    if (r) {
        assert(validation && !pending[k]);
        return;
    }
    assert(!dispatch_group_wait(drainGroup, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC)));
    assert(retire4(k));
}

static void dropSlots(void) {
    if (!reuse) return;
    assert(!dispatch_group_wait(drainGroup, DISPATCH_TIME_NOW));
    [commands4 removeResidencySet:residentSet];
    for (unsigned k = 0; k < N; ++k) {
        assert(!pending[k]);
        arenas[k] = nil;
        lists[k] = nil;
        arguments[k] = nil;
        passes4[k] = nil;
        onCompletion[k] = nil;
        options4[k] = nil;
    }
    residentSet = nil;
    commands4 = nil;
    views4 = nil;
    drainGroup = nil;
}
