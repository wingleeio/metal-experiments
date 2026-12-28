#pragma once
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>

// Diagnostic only. Record four GPU stage boundary samples per frame.
// Resolve on the main thread after rendering has stopped, never per callback.
@interface Counters : NSObject {
    NSArray<id<MTLCounterSampleBuffer>> *sampleBuffers;
    NSData *data;
    MTLTimestamp gpuA, cpuA;
    double hostA;
}
@property(nonatomic, readonly) double microsecondsPerTick;
@property(nonatomic, readonly) double cpuNanosecondsPerSecond;
- (instancetype)initWithDevice:(id<MTLDevice>)device capacity:(unsigned)capacity;
- (void)record:(MTLRenderPassDescriptor *)pass index:(unsigned)index;
- (void)resolve:(unsigned)count;
- (void)write:(FILE *)file index:(unsigned)index;
@end
