#import "Counters.h"
#include <stdio.h>

// 4 timestamps per frame at 8 bytes each. The tested GPU allows 32 KiB
// in one sample buffer. Never recycle entries during a measurement.
enum { FramesPerBuffer = 1024 };

@implementation Counters
- (instancetype)initWithDevice:(id<MTLDevice>)device capacity:(unsigned)capacity {
    self = [super init];
    if (!self || ![device supportsCounterSampling:MTLCounterSamplingPointAtStageBoundary]) return nil;
    MTLCounterSampleBufferDescriptor *descriptor = [MTLCounterSampleBufferDescriptor new];
    for (id<MTLCounterSet> candidate in device.counterSets)
        if ([candidate.name isEqualToString:MTLCommonCounterSetTimestamp]) descriptor.counterSet = candidate;
    if (!descriptor.counterSet) return nil;
    descriptor.storageMode = MTLStorageModeShared;
    NSMutableArray<id<MTLCounterSampleBuffer>> *buffers = [NSMutableArray new];
    for (unsigned start = 0; start < capacity; start += FramesPerBuffer) {
        descriptor.sampleCount = 4 * MIN(FramesPerBuffer, capacity - start);
        NSError *error = nil;
        id<MTLCounterSampleBuffer> buffer = [device newCounterSampleBufferWithDescriptor:descriptor
                                                                                   error:&error];
        if (!buffer) {
            fprintf(stderr, "Counter allocation failed. %s\n", error.localizedDescription.UTF8String);
            return nil;
        }
        [buffers addObject:buffer];
    }
    sampleBuffers = [buffers copy];
    double a = CACurrentMediaTime();
    [device sampleTimestamps:&cpuA gpuTimestamp:&gpuA];
    hostA = (CACurrentMediaTime() + a) * 0.5;
    return self;
}
- (void)record:(MTLRenderPassDescriptor *)pass index:(unsigned)index {
    MTLRenderPassSampleBufferAttachmentDescriptor *a = pass.sampleBufferAttachments[0];
    a.sampleBuffer = sampleBuffers[index / FramesPerBuffer];
    index %= FramesPerBuffer;
    a.startOfVertexSampleIndex = index * 4;
    a.endOfVertexSampleIndex = index * 4 + 1;
    a.startOfFragmentSampleIndex = index * 4 + 2;
    a.endOfFragmentSampleIndex = index * 4 + 3;
}
- (void)resolve:(unsigned)count {
    if (!count) return;
    MTLTimestamp cpuB, gpuB;
    double b = CACurrentMediaTime();
    [sampleBuffers[0].device sampleTimestamps:&cpuB gpuTimestamp:&gpuB];
    double hostB = (CACurrentMediaTime() + b) * 0.5;
    if (!(cpuB > cpuA && gpuB > gpuA && hostB > hostA)) {
        fprintf(stderr, "Inconsistent clock calibration\n");
        exit(2);
    }
    _cpuNanosecondsPerSecond = (cpuB - cpuA) / (hostB - hostA);
    // Bracket the run in both clocks. Calibrate elapsed GPU ticks against
    // monotonic wall time so the raw CPU timebase is never assumed.
    _microsecondsPerTick = (hostB - hostA) * 1e6 / (gpuB - gpuA);
    NSMutableData *all = [NSMutableData dataWithCapacity:count * 4 * sizeof(MTLCounterResultTimestamp)];
    for (unsigned start = 0; start < count; start += FramesPerBuffer) {
        NSUInteger n = 4 * MIN(FramesPerBuffer, count - start);
        NSData *part = [sampleBuffers[start / FramesPerBuffer] resolveCounterRange:NSMakeRange(0, n)];
        if (part) [all appendData:part];
    }
    data = all;
    if (data.length != count * 4 * sizeof(MTLCounterResultTimestamp)) {
        fprintf(stderr, "Incomplete GPU counter samples\n");
        exit(2);
    }
}
- (void)write:(FILE *)file index:(unsigned)index {
    const MTLCounterResultTimestamp *set = (const MTLCounterResultTimestamp *)data.bytes;
    for (int j = 0; j < 4; ++j) {
        uint64_t t = set[index * 4 + j].timestamp;
        fprintf(file, ",%llu", (unsigned long long)(t == MTLCounterErrorValue ? 0 : t));
    }
}
@end
