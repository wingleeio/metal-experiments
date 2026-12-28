#pragma once
#import "Renderer.h"
#import "Trace.h"

// Retained resources, one allocator per slot. GPU feedback releases a slot.
// Nothing waits for completion on the CPU during presentation.
API_AVAILABLE(macos(26.0))
@interface MetalFour : NSObject {
  @public
    id<MTL4CommandQueue> commands;
    id<MTL4CommandBuffer> buffers[SLOTS];
    id<MTL4CommandAllocator> allocators[SLOTS];
    MTL4CommitOptions *options[SLOTS];
    MTL4CommitFeedbackHandler feedback[SLOTS];
    id<MTL4ArgumentTable> tables[SLOTS];
    MTL4RenderPassDescriptor *passes[SLOTS];
    id<MTLResidencySet> resources, surfaces;
    id<MTLBuffer> uniforms;
    Renderer *base;
    BOOL pinned;
}
- (instancetype)initWithRenderer:(Renderer *)source layer:(CAMetalLayer *)layer;
- (id<MTL4CommandQueue>)newPresentationQueue;
- (void)pinScene;
- (BOOL)encode:(id<MTLTexture>)target offset:(unsigned)y scene:(unsigned)scene slot:(unsigned)i;
- (void)submit:(id<CAMetalDrawable>)drawable trace:(Frame *)t;
- (BOOL)testInto:(id<MTLTexture>)t offset:(unsigned)y slot:(unsigned)i;
@end
