#import "Metal4.h"

static inline size_t address(id obj) {
    return (size_t)(__bridge void *)obj;
}

@implementation MetalFour
- (id<MTL4CommandQueue>)newPresentationQueue {
    id<MTL4CommandQueue> q = [base->device newMTL4CommandQueue];
    [q addResidencySet:resources];
    if (surfaces) [q addResidencySet:surfaces];
    return q;
}
- (instancetype)initWithRenderer:(Renderer *)source layer:(CAMetalLayer *)layer {
    self = [super init];
    if (!self) return nil;
    base = source;
    id<MTLDevice> device = source->device;
    if (![device supportsFamily:MTLGPUFamilyMetal4]) return nil;
    MTLResidencySetDescriptor *d = [MTLResidencySetDescriptor new];
    NSError *err = nil;
    resources = [device newResidencySetWithDescriptor:d error:&err];
    uniforms = [device newBufferWithLength:256 * SLOTS options:MTLResourceStorageModeShared];
    if (!resources || !uniforms) return nil;
    [resources addAllocation:uniforms];
    if (base->sharedMap) [resources addAllocation:base->sharedMap];
    if (base->atlas.buffer)
        [resources addAllocation:base->atlas.buffer];
    else
        [resources addAllocation:base->atlas];
    for (unsigned i = 0; i < base->sceneCount; ++i)
        [resources addAllocation:base->scenes[i]];
    [resources commit];
    if (layer) surfaces = layer.residencySet;
    commands = [self newPresentationQueue];
    if (!commands) return nil;
    MTL4ArgumentTableDescriptor *a = [MTL4ArgumentTableDescriptor new];
    a.maxBufferBindCount = base->sharedMap ? 3 : 2;
    a.maxTextureBindCount = indexedScene(base->mode) ? 2 : 1;
    a.initializeBindings = YES;
    for (unsigned i = 0; i < SLOTS; ++i) {
        buffers[i] = [device newCommandBuffer];
        allocators[i] = [device newCommandAllocator];
        tables[i] = [device newArgumentTableWithDescriptor:a error:&err];
        if (!buffers[i] || !allocators[i] || !tables[i]) return nil;
        [tables[i] setAddress:uniforms.gpuAddress + 256 * i atIndex:0];
        [tables[i] setTexture:base->atlas.gpuResourceID atIndex:0];
        if (base->sharedMap) [tables[i] setAddress:base->sharedMap.gpuAddress atIndex:2];
        if (!indexedScene(base->mode)) {
            passes[i] = [MTL4RenderPassDescriptor new];
            passes[i].renderTargetWidth = base->width;
            passes[i].renderTargetHeight = base->height;
            passes[i].colorAttachments[0].loadAction = MTLLoadActionClear;
            passes[i].colorAttachments[0].storeAction = MTLStoreActionStore;
            passes[i].colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
        }
        options[i] = [MTL4CommitOptions new];
    }
    return self;
}
// Only eligible when both the resource and its clear color are
// immutable for the full lifetime of the three argument tables.
- (void)pinScene {
    if (base->sceneCount != 1) abort();
    for (unsigned i = 0; i < SLOTS; ++i) {
        [tables[i] setAddress:base->scenes[0].gpuAddress atIndex:1];
        if (passes[i] && foldBackground(base->mode))
            passes[i].colorAttachments[0].clearColor = base->background[0];
    }
    pinned = YES;
}
- (BOOL)encode:(id<MTLTexture>)target offset:(unsigned)y scene:(unsigned)scene slot:(unsigned)i {
    // The slot is exclusively owned until its previous feedback finished.
    [allocators[i] reset];
    [buffers[i] beginCommandBufferWithAllocator:allocators[i]];
    ScrollView v = {base->width, base->height, fractional(base->mode) ? y : y % PERIOD, COUNT};
    if (pinned && scene != 0) abort();
    if (!pinned && passes[i] && foldBackground(base->mode))
        passes[i].colorAttachments[0].clearColor = base->background[scene];
    configureViewport(base, base->mode, scene, &v);
    *(ScrollView *)((uint8_t *)uniforms.contents + 256 * i) = v;
    if (!pinned) [tables[i] setAddress:base->scenes[scene].gpuAddress atIndex:1];
    if (indexedScene(base->mode)) {
        // The layer's residency set covers its drawables. Only mutate a
        // table after exclusive acquisition of the corresponding slot.
        [tables[i] setTexture:target.gpuResourceID atIndex:1];
        id<MTL4ComputeCommandEncoder> compute = [buffers[i] computeCommandEncoder];
        if (compute)
            scroll_lookup4(address(compute), address(base->compute), address(tables[i]), v,
                           base->mode == GlidePair ? 2 : 1);
        [buffers[i] endCommandBuffer];
        return compute != nil;
    }
    MTLRenderPassColorAttachmentDescriptor *color = passes[i].colorAttachments[0];
    color.texture = target;
    id<MTL4RenderCommandEncoder> e = [buffers[i] renderCommandEncoderWithDescriptor:passes[i]];
    color.texture = nil;
    if (e && base->mode == GlideEmpty)
        [e endEncoding];
    else if (e && base->mode == GlideBatches)
        scroll_batches4(address(e), address(base->fills), address(base->glyphs), address(tables[i]), v);
    else if (e)
        scroll_encode4(address(e), address(base->glyphs), address(tables[i]), v);
    [buffers[i] endCommandBuffer];
    return e != nil;
}
- (void)submit:(id<CAMetalDrawable>)drawable trace:(Frame *)t {
    // waitForDrawable is an enqueued GPU dependency. It returns immediately.
    unsigned i = t->slot;
    id<MTL4CommandBuffer> list[] = {buffers[i]};
    // This runtime consumes the handler on each commit. Re-arm it every time.
    [options[i] addFeedbackHandler:feedback[i]];
    [commands waitForDrawable:drawable];
    t->commit = CACurrentMediaTime();
    [commands commit:list count:1 options:options[i]];
    t->returned = CACurrentMediaTime();
    [commands signalDrawable:drawable];
    t->present = CACurrentMediaTime();
    showDrawable(drawable, t);
    t->presentedCallEnd = CACurrentMediaTime();
    atomic_store_explicit(&t->called, true, memory_order_release);
}
- (BOOL)testInto:(id<MTLTexture>)t offset:(unsigned)y slot:(unsigned)i {
    // Only invoked in the offscreen pixel test.
    [resources addAllocation:t];
    [resources commit];
    if (![self encode:t offset:y scene:0 slot:i]) return NO;
    dispatch_semaphore_t finished = dispatch_semaphore_create(0);
    __block BOOL success = NO;
    MTL4CommitOptions *check = [MTL4CommitOptions new];
    [check addFeedbackHandler:^(id<MTL4CommitFeedback> result) {
        success = result.error == nil;
        dispatch_semaphore_signal(finished);
    }];
    id<MTL4CommandBuffer> list[] = {buffers[i]};
    [commands commit:list count:1 options:check];
    if (dispatch_semaphore_wait(finished, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC))) return NO;
    return success;
}
@end
