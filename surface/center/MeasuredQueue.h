#pragma once
#import <Metal/Metal.h>
#include <assert.h>
#include <pthread.h>

// The offscreen host is the sole owner. CARenderer gets actual Metal
// commands from the same queue used by the foreground producer. A
// GPU event orders writes and reads through distinct IOSurface views.
@interface MeasuredQueue : NSObject <MTLCommandQueue> {
  @public
    id<MTLCommandQueue> delegate;
    id<MTLCommandBuffer> recorded;
    pthread_t owner;
    unsigned created;
    id<MTLEvent> ready;
    uint64_t sequence;
}
@end

@implementation MeasuredQueue
- (id<MTLDevice>)device {
    return delegate.device;
}
- (NSString *)label {
    return delegate.label;
}
- (void)setLabel:(NSString *)label {
    delegate.label = label;
}
- (id<MTLCommandBuffer>)capture:(id<MTLCommandBuffer>)cmd {
    assert(pthread_equal(owner, pthread_self()) && !recorded && !created && cmd);
    if (ready) {
        assert(sequence);
        [cmd encodeWaitForEvent:ready value:sequence];
    }
    recorded = cmd;
    ++created;
    return cmd;
}
- (id<MTLCommandBuffer>)commandBuffer {
    return [self capture:[delegate commandBuffer]];
}
- (id<MTLCommandBuffer>)commandBufferWithUnretainedReferences {
    return [self capture:[delegate commandBufferWithUnretainedReferences]];
}
- (id<MTLCommandBuffer>)commandBufferWithDescriptor:(MTLCommandBufferDescriptor *)descriptor {
    return [self capture:[delegate commandBufferWithDescriptor:descriptor]];
}
- (void)insertDebugCaptureBoundary {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    [delegate insertDebugCaptureBoundary];
#pragma clang diagnostic pop
}
- (void)addResidencySet:(id<MTLResidencySet>)s {
    [delegate addResidencySet:s];
}
- (void)addResidencySets:(const id<MTLResidencySet> __unsafe_unretained *)s count:(NSUInteger)n {
    [delegate addResidencySets:s count:n];
}
- (void)removeResidencySet:(id<MTLResidencySet>)s {
    [delegate removeResidencySet:s];
}
- (void)removeResidencySets:(const id<MTLResidencySet> __unsafe_unretained *)s count:(NSUInteger)n {
    [delegate removeResidencySets:s count:n];
}
@end
